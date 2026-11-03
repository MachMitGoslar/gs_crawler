# crawlers/base.py
from datetime import timedelta
from typing import Any, Callable, TypedDict

from temporalio.common import RetryPolicy

# Schedule, enabled state and worker group come from crawlers.yaml (runtime/registry.py)
class CrawlerEntry(TypedDict):
    workflow_class: type             # any @workflow.defn decorated class
    activities: list[Callable[..., Any]]

ACTIVITY_TIMEOUT = timedelta(seconds=60)
ACTIVITY_RETRY = RetryPolicy(
    maximum_attempts=3,
    initial_interval=timedelta(seconds=5),
    backoff_coefficient=2.0,
)
