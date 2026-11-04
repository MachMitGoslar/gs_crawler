# runtime/health.py
"""
Freshness check of all crawler outputs; replaces the old health monitor container.

A crawler's run can be green while nothing new reaches the docroot (worker down, schedule stuck,
a run that keeps getting skipped). This workflow looks at the files themselves: every expected file
of an active Temporal crawler must be younger than twice its schedule interval plus a margin.
Stale files turn the run red, so they show up next to the crawler runs in the Temporal UI.
"""
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from temporalio import activity, workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError

with workflow.unsafe.imports_passed_through():
    from croniter import croniter

    from runtime.registry import load_registry

HEALTH_SCHEDULE_ID = "health-check"  # not schedule-*, so remove_stale_schedules leaves it alone
HEALTH_TASK_QUEUE = "health"
HEALTH_CRON = "15 * * * *"
MARGIN = timedelta(minutes=30)


@dataclass
class StaleFile:
    crawler_id: str
    path: str
    age_minutes: int | None  # None: file missing
    allowed_minutes: int


def allowed_age(cron_expressions: list[str], now: datetime) -> timedelta:
    """Twice the longest gap between the last two runs of any of the crawler's cron expressions, plus margin."""
    gaps = []
    for expr in cron_expressions:
        it = croniter(expr, now)
        last = it.get_prev(datetime)
        gaps.append(last - it.get_prev(datetime))
    return 2 * max(gaps) + MARGIN


@activity.defn
def find_stale_outputs() -> list[StaleFile]:
    root = Path(os.getenv("OUTPUT_ROOT") or Path(__file__).resolve().parents[3] / "httpdocs" / "crawler")
    now = datetime.now(timezone.utc)
    stale = []
    for crawler in load_registry():
        # Paused crawlers (enabled: false) and remaining containers are not this check's business
        if not (crawler.temporal and crawler.enabled and crawler.cron_expressions):
            continue
        allowed = allowed_age(crawler.cron_expressions, now)
        for relative in crawler.expected_files:
            path = root / relative
            if not path.exists():
                stale.append(StaleFile(crawler.id, relative, None, int(allowed.total_seconds() // 60)))
                continue
            age = time.time() - path.stat().st_mtime
            if age > allowed.total_seconds():
                stale.append(StaleFile(crawler.id, relative, int(age // 60), int(allowed.total_seconds() // 60)))
    return stale


@workflow.defn
class HealthCheckWorkflow:
    @workflow.run
    async def run(self) -> int:
        stale = await workflow.execute_activity(
            find_stale_outputs,
            start_to_close_timeout=timedelta(minutes=2),
            retry_policy=RetryPolicy(maximum_attempts=3),
        )
        if stale:
            lines = [
                f"{s.crawler_id}: {s.path} " + ("fehlt" if s.age_minutes is None else f"{s.age_minutes} min alt")
                + f" (erlaubt {s.allowed_minutes} min)"
                for s in stale
            ]
            raise ApplicationError(f"{len(stale)} veraltete Ausgaben:\n" + "\n".join(lines), type="StaleOutput", non_retryable=True)
        return 0
