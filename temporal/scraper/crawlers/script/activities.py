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
    script: str = "script.py"                         # some old containers renamed their file to script.py
    env: dict[str, str] = field(default_factory=dict) # extra variables only this crawler gets, e.g. DB_PATH
    # Names of secrets taken from the worker's environment. Only the names travel through Temporal;
    # the values never enter the workflow input or history.
    secrets: list[str] = field(default_factory=list)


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
        # Scripts with their own loop (033) run once; the schedule sets the pace
        "RUN_ONCE": "1",
    }
    # UI kit and helpers.py of the old base image python_basic_crawler
    for name, target in (("UI_KIT_DIR", "UI_KIT_DIR"), ("SCRIPT_PYTHONPATH", "PYTHONPATH")):
        if os.getenv(name):
            env[target] = os.environ[name]
    # {data_root}: volume for crawler state (/data in the media worker, a test folder locally)
    env.update({name: value.format(data_root=os.getenv("DATA_ROOT", "/data")) for name, value in input.env.items()})
    missing = [name for name in input.secrets if not os.getenv(name)]
    if missing:
        raise ApplicationError(f"{input.crawler_id}: Secret fehlt im Worker: {', '.join(missing)}", type="SecretMissing", non_retryable=True)
    secret_values = [os.environ[name] for name in input.secrets]
    env.update({name: os.environ[name] for name in input.secrets})

    def redact(text: str) -> str:
        # Scripts print URLs and tracebacks; a key in a query string (042) must not reach logs or the history
        for value in secret_values:
            if len(value) >= 4:
                text = text.replace(value, "***")
        return text

    started = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, str(source / input.script)],
            cwd="/tmp" if Path("/tmp").is_dir() else None,
            env=env,
            capture_output=True,
            text=True,
            timeout=input.timeout_seconds,
        )
    except subprocess.TimeoutExpired:
        raise ApplicationError(f"{input.crawler_id}: {input.script} nach {input.timeout_seconds:.0f}s abgebrochen", type="ScriptTimeout")

    stdout, stderr = redact(proc.stdout), redact(proc.stderr)
    for line in stdout.splitlines():
        activity.logger.info(f"{input.crawler_id}: {line}")
    for line in stderr.splitlines():
        activity.logger.warning(f"{input.crawler_id}: {line}")

    if proc.returncode != 0:
        # Mostly network trouble in these scripts, so this one is retried
        tail = " | ".join(stderr.strip().splitlines()[-3:])
        raise ApplicationError(f"{input.crawler_id}: {input.script} Exit-Code {proc.returncode}: {tail}", type="ScriptFailed")

    # Some scripts end with exit(0) without writing anything (e.g. table not found); that must not look green
    stale = [f for f in input.expected_files if not (output_root() / f).exists() or (output_root() / f).stat().st_mtime < started]
    if stale:
        raise ApplicationError(
            f"{input.crawler_id}: {input.script} lief durch, hat aber nicht geschrieben: {', '.join(stale)}",
            type="OutputMissing",
            non_retryable=True,
        )
