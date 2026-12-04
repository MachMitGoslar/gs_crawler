"""Writing into a crawler's output folder httpdocs/crawler/<id>/ (in the worker: /app/output/<id>/)."""
import json
import os
import shutil
import time
from datetime import datetime
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from temporalio import activity
from temporalio.exceptions import ApplicationError

from runtime.paths import crawlers_root, output_root

UI_KIT_FILES = ("goslar-ui.css", "goslar-ui.js")


def crawler_dir(crawler_id: str) -> Path:
    return output_root() / crawler_id


def _inside(folder: Path, crawler_id: str, filename: str) -> Path:
    """A file inside the folder; anything leading outside of it (.., absolute paths, symlinks) is refused."""
    base = folder.resolve()
    path = (base / filename).resolve()
    if base not in path.parents:
        raise ApplicationError(f"{crawler_id}: '{filename}' liegt außerhalb von {folder}", type="InvalidPath", non_retryable=True)
    return path


def _target(crawler_id: str, filename: str) -> Path:
    return _inside(crawler_dir(crawler_id), crawler_id, filename)


def copy_asset(crawler_id: str, name: str) -> None:
    """Copy a static file from crawlers/<id>/ into the output folder; both ends are checked on their own."""
    source = _inside(crawlers_root() / crawler_id, crawler_id, name)
    target = _target(crawler_id, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)   # readers never see a half-written file


def write_binary(crawler_id: str, filename: str, data: bytes) -> None:
    """Binary output (GIF, PNG) written inside a crawler's own activity: images never go through the history."""
    _write_atomic(_target(crawler_id, filename), data)


@dataclass
class Outputs:
    crawler_id: str
    json_files: dict[str, Any] = field(default_factory=dict)   # filename -> JSON payload
    text_files: dict[str, str] = field(default_factory=dict)   # filename -> text (HTML, XML)


@activity.defn
def write_outputs(outputs: Outputs) -> list[str]:
    """Write all files atomically; returns the file names."""
    for name, payload in outputs.json_files.items():
        _write_atomic(_target(outputs.crawler_id, name), (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode())
    for name, text in outputs.text_files.items():
        _write_atomic(_target(outputs.crawler_id, name), text.encode())
    names = [*outputs.json_files, *outputs.text_files]
    activity.logger.info(f"{outputs.crawler_id}: {len(names)} Dateien geschrieben")
    return names


@activity.defn
def stamp(payload: dict) -> dict:
    """A fixed card with the current time as published_at (workflow code must not read the clock itself)."""
    return payload | {"published_at": datetime.now().strftime("%Y-%m-%dT%H:%M")}


@dataclass
class Cleanup:
    crawler_id: str
    pattern: str                 # e.g. 073_busflotte_*.json
    keep: list[str] = field(default_factory=list)


@activity.defn
def cleanup_outputs(cleanup: Cleanup) -> list[str]:
    """Remove files matching the pattern that are not in keep (e.g. details of vehicles no longer listed)."""
    removed = []
    folder = crawler_dir(cleanup.crawler_id)
    for path in folder.glob("*") if folder.is_dir() else []:
        if path.is_file() and fnmatch(path.name, cleanup.pattern) and path.name not in cleanup.keep:
            path.unlink()
            removed.append(path.name)
    if removed:
        activity.logger.info(f"{cleanup.crawler_id}: entfernt {', '.join(sorted(removed))}")
    return removed


@dataclass
class Assets:
    crawler_id: str
    files: list[str] = field(default_factory=list)   # static files in crawlers/<id>/, copied as they are
    ui_kit: bool = False                             # goslar-ui.css/js into <id>/ui-kit/


@activity.defn
def publish_assets(assets: Assets) -> None:
    for name in assets.files:
        copy_asset(assets.crawler_id, name)
    if assets.ui_kit:
        ui_kit = Path(os.getenv("UI_KIT_DIR") or Path(__file__).resolve().parents[1] / "ui-kit")
        for name in UI_KIT_FILES:
            target = _target(assets.crawler_id, f"ui-kit/{name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ui_kit / name, target)


@dataclass
class Check:
    crawler_id: str
    expected_files: list[str]    # as in crawlers.yaml: <id>/<file>
    since: float                 # run start (workflow.now().timestamp())


@activity.defn
def check_outputs(check: Check) -> None:
    """Every expected file must have been written in this run; otherwise the run is red."""
    root = output_root()
    stale = [f for f in check.expected_files if not (root / f).exists() or (root / f).stat().st_mtime < check.since - 1]
    if stale:
        raise ApplicationError(f"{check.crawler_id}: nicht geschrieben: {', '.join(stale)}", type="OutputMissing", non_retryable=True)
    activity.logger.info(f"{check.crawler_id}: {len(check.expected_files)} erwartete Dateien aktuell ({time.time() - check.since:.0f}s)")
