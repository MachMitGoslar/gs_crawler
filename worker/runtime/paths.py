# runtime/paths.py
"""Where things are: in the image set by environment variables, in a checkout relative to the repo."""
import os
from pathlib import Path


def _repo() -> Path:
    return Path(__file__).resolve().parents[2]


def registry_file() -> Path:
    return Path(os.getenv("REGISTRY_FILE") or _repo() / "crawlers.yaml")


def crawlers_root() -> Path:
    """crawlers/<id>/ with config.yaml, workflow.py or script.py plus assets."""
    return Path(os.getenv("CRAWLERS_ROOT") or _repo() / "crawlers")


def output_root() -> Path:
    return Path(os.getenv("OUTPUT_ROOT") or _repo() / "httpdocs" / "crawler")
