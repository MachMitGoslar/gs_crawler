# workflows/base.py
from datetime import timedelta
from typing import Any, Callable, TypedDict

from temporalio.common import RetryPolicy

# Schedule, enabled state and worker group come from crawlers.yaml (runtime/registry.py)
class CrawlerEntry(TypedDict, total=False):
    workflow_class: type             # any @workflow.defn decorated class
    activities: list[Callable[..., Any]]
    # False for workflows in crawlers/<id>/: Temporal's sandbox re-imports a workflow with
    # `from <module> import ...`, and crawlers.001_senioren is no valid module name there.
    # Such workflow code must stay deterministic on its own (all I/O in activities).
    sandboxed: bool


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
