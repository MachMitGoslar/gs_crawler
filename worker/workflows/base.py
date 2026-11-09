# workflows/base.py
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Callable, TypedDict

from temporalio.common import RetryPolicy

# Schedule, enabled state and worker group come from crawlers.yaml (runtime/registry.py)
class CrawlerEntry(TypedDict):
    workflow_class: type             # any @workflow.defn decorated class
    activities: list[Callable[..., Any]]


class ScheduledRun(TypedDict):
    """What a schedule starts: the crawler's code, the workflow arguments and whether to run once on creation."""
    entry: CrawlerEntry
    args: list[Any]
    run_on_start: bool

ACTIVITY_TIMEOUT = timedelta(seconds=60)
ACTIVITY_RETRY = RetryPolicy(
    maximum_attempts=3,
    initial_interval=timedelta(seconds=5),
    backoff_coefficient=2.0,
)


@dataclass
class CrawlerContext:
    """Input of every own workflow (crawlers/<id>/workflow.py), taken from crawlers.yaml when the schedule is set."""
    crawler_id: str
    expected_files: list[str] = field(default_factory=list)
    assets: list[str] = field(default_factory=list)
    secrets: list[str] = field(default_factory=list)   # names only, values stay in the worker
