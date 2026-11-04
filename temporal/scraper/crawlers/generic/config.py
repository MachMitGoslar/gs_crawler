import logging
import os
import re
from pathlib import Path

from runtime.registry import RegistryCrawler

from .workflow import GenericScraperInput, RetrySettings

DURATION_PATTERN = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(s|m|h)?\s*$")
UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600}


def config_root() -> Path:
    # The container mounts crawler_configs read-only and sets CONFIG_ROOT; in a checkout it lies at the repo root
    return Path(os.getenv("CONFIG_ROOT") or Path(__file__).resolve().parents[4] / "crawler_configs")


def parse_duration(value, field: str) -> float:
    """Seconds from 30, "30s", "2m" or "1h"."""
    match = DURATION_PATTERN.match(str(value))
    if not match:
        raise ValueError(f"retry.{field}: '{value}' ist keine Dauer (z. B. 30s, 2m)")
    return float(match.group(1)) * UNIT_SECONDS[match.group(2) or "s"]


def load_generic_input(crawler: RegistryCrawler) -> tuple[GenericScraperInput, bool]:
    """Schedule input and run_on_start of a config crawler, read from its config YAML."""
    # Imported here so the workflow sandbox never sees the engine through this module
    from config_loader import load_config

    path = config_root() / (crawler.config_dir or "simple") / f"{crawler.id}.yaml"
    config = load_config(str(path))

    # crawlers.yaml is the source for times; the field in the config only serves the old container and tests
    if [config["schedule"]] != crawler.cron_expressions:
        logging.warning(f"{crawler.id}: schedule in {path.name} ({config['schedule']}) weicht von crawlers.yaml ab, "
                        f"es gilt crawlers.yaml ({'; '.join(crawler.cron_expressions)})")

    retry = config.get("retry") or {}
    defaults = RetrySettings()
    settings = RetrySettings(
        max_attempts=int(retry.get("max_attempts", defaults.max_attempts)),
        initial_interval_seconds=parse_duration(retry.get("initial_interval", defaults.initial_interval_seconds), "initial_interval"),
        timeout_seconds=parse_duration(retry.get("timeout", defaults.timeout_seconds), "timeout"),
    )
    # The worker that creates the schedule also runs it, so the path is the same at run time
    return GenericScraperInput(config_id=crawler.id, config_path=str(path), retry=settings), config["run_on_start"]
