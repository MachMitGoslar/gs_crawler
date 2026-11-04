import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from temporalio import activity
from temporalio.exceptions import ApplicationError


@dataclass
class ScriptInput:
    crawler_id: str
    expected_files: list[str]               # relative to the output root, as in crawlers.yaml
    assets: list[str] = field(default_factory=list)  # static files next to script.py, copied into the output folder
    timeout_seconds: float = 540


def scripts_root() -> Path:
    # The image holds docker_instances/<id>/ under /app/scripts; in a checkout it is the repo's docker_instances
    return Path(os.getenv("SCRIPTS_ROOT") or Path(__file__).resolve().parents[4] / "docker_instances")


def output_root() -> Path:
    return Path(os.getenv("OUTPUT_ROOT") or Path(__file__).resolve().parents[4] / "httpdocs" / "crawler")


@activity.defn
def run_script(input: ScriptInput) -> None:
    """
    Run an unchanged crawler script.py from the old container in its own process.
    The process gets only a minimal environment (no secrets of other crawlers) and its own output folder.
    """
    source = scripts_root() / input.crawler_id
    output = output_root() / input.crawler_id

    for asset in input.assets:
        shutil.copyfile(source / asset, output / asset)

    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": "/tmp",
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "OUTPUT_DIR": str(output),
    }
    if os.getenv("UI_KIT_DIR"):
        env["UI_KIT_DIR"] = os.environ["UI_KIT_DIR"]
    started = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, str(source / "script.py")],
            cwd="/tmp" if Path("/tmp").is_dir() else None,
            env=env,
            capture_output=True,
            text=True,
            timeout=input.timeout_seconds,
        )
    except subprocess.TimeoutExpired:
        raise ApplicationError(f"{input.crawler_id}: script.py nach {input.timeout_seconds:.0f}s abgebrochen", type="ScriptTimeout")

    for line in proc.stdout.splitlines():
        activity.logger.info(f"{input.crawler_id}: {line}")
    for line in proc.stderr.splitlines():
        activity.logger.warning(f"{input.crawler_id}: {line}")

    if proc.returncode != 0:
        # Mostly network trouble in these scripts, so this one is retried
        tail = " | ".join(proc.stderr.strip().splitlines()[-3:])
        raise ApplicationError(f"{input.crawler_id}: script.py Exit-Code {proc.returncode}: {tail}", type="ScriptFailed")

    # Some scripts end with exit(0) without writing anything (e.g. table not found); that must not look green
    stale = [f for f in input.expected_files if not (output_root() / f).exists() or (output_root() / f).stat().st_mtime < started]
    if stale:
        raise ApplicationError(
            f"{input.crawler_id}: script.py lief durch, hat aber nicht geschrieben: {', '.join(stale)}",
            type="OutputMissing",
            non_retryable=True,
        )
