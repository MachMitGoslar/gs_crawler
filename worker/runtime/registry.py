# runtime/registry.py
"""Reads crawlers.yaml, the single source of truth for schedules, enabled state and worker groups."""
from dataclasses import dataclass, field

import yaml

from runtime.paths import registry_file



@dataclass(frozen=True)
class RegistryCrawler:
    id: str
    temporal: bool
    worker: str | None
    enabled: bool
    cron_expressions: list[str]
    implementation: str          # "custom" (own code in crawlers/<id>/) or "config" (crawlers/<id>/config.yaml)
    expected_files: list[str]    # relative to httpdocs/crawler, checked after a script run
    # Script crawlers only: static files copied into the output folder, extra environment, secrets by name
    assets: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    secrets: list[str] = field(default_factory=list)
    kuma_token: str | None = None   # push monitor in Uptime Kuma, see workflows/monitor.py
    monitor: bool = True            # Gatus endpoint (infra/gatus/config.yaml), see workflows/monitor.py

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
    with open(path or registry_file(), encoding="utf-8") as f:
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
            expected_files=c.get("expected_files", []),
            kuma_token=c.get("kuma_token", None),
            assets=c.get("assets", []),
            env=c.get("env", {}),
            secrets=c.get("secrets", []),
            monitor=bool(c.get("monitor", True)),
        )
        for c in data["crawlers"]
    ]


def load_monitoring_settings(path: str | None = None) -> dict:
    """settings.monitoring in crawlers.yaml, e.g. gatus_token."""
    with open(path or registry_file(), encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return (data.get("settings") or {}).get("monitoring") or {}
