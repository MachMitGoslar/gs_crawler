# runtime/registry.py
"""Reads crawlers.yaml, the single source of truth for schedules, enabled state and worker groups."""
import os
from dataclasses import dataclass
from pathlib import Path

import yaml



@dataclass(frozen=True)
class RegistryCrawler:
    id: str
    temporal: bool
    worker: str | None
    enabled: bool
    cron_expressions: list[str]
    implementation: str          # "custom" (own code in crawlers/) or "config" (generic scraper + YAML)
    config_dir: str | None
    expected_files: list[str]    # relative to httpdocs/crawler, checked after a script run

    @property
    def schedule_id(self) -> str:
        return f"schedule-{self.id}"

    @property
    def task_queue(self) -> str:
        # Config crawlers share one queue, so the worker's concurrency limit covers all of them (e.g. 12 at 09:00)
        if self.implementation == "config":
            return "crawler-generic"
        return f"crawler-{self.id}"


def load_registry(path: str | None = None) -> list[RegistryCrawler]:
    # The container mounts the file and sets REGISTRY_FILE; in a checkout it lies at the repo root
    path = path or os.getenv("REGISTRY_FILE") or Path(__file__).resolve().parents[3] / "crawlers.yaml"
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    return [
        RegistryCrawler(
            id=c["id"],
            temporal=c.get("runtime") == "temporal",
            worker=c.get("worker"),
            enabled=c.get("enabled", True),
            # Several cron expressions are separated by ';' like in the old scheduler.py
            cron_expressions=[e.strip() for e in str(c.get("schedule", "")).split(";") if e.strip()],
            implementation=c.get("implementation", "custom"),
            config_dir=c.get("config_dir"),
            expected_files=c.get("expected_files", []),
        )
        for c in data["crawlers"]
    ]
