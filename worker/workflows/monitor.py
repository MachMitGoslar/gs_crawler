"""
Monitoring of every crawler run, as a worker interceptor around all workflows (config, own, script).

    success                      → up, "OK, <n> Einträge", run time
    failure (Temporal gave up)   → down, "<Fehlertyp>: <Meldung>" of the step that failed
    no run / run never ends      → nothing; Gatus notices the missing heartbeat

A down is sent only for the run's final failure, never for single attempts that a retry may still fix.
Every Temporal crawler reports to Gatus unless crawlers.yaml says `monitor: false`.
"""
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError, CancelledError, ChildWorkflowError, FailureError
from temporalio.worker import ExecuteWorkflowInput, Interceptor, WorkflowInboundInterceptor, WorkflowInterceptorClassInput

with workflow.unsafe.imports_passed_through():
    from activities.monitor import MonitorTarget, StatusPush, push_status

# push_status never raises (HTTP timeout 10 s); the retry only covers a worker dying mid-push
PUSH_ATTEMPT = timedelta(seconds=15)
PUSH_RETRY = RetryPolicy(maximum_attempts=2, initial_interval=timedelta(seconds=2))
# The push counts against the run's timeout (runtime/scheduler.py); it gets at most this much, minus a
# reserve for completing the workflow, so a slow Gatus can never time out a successful run
PUSH_BUDGET = timedelta(seconds=35)
PUSH_RESERVE = timedelta(seconds=5)
PUSH_MINIMUM = timedelta(seconds=5)

# Workflow id of a scheduled run: <crawler id>-scheduled-run-<time> (runtime/scheduler.py)
RUN_SUFFIX = "-scheduled-run"


def crawler_id(workflow_id: str) -> str:
    return workflow_id.split(RUN_SUFFIX, 1)[0]


def root_cause(error: BaseException) -> BaseException:
    """ActivityError/ChildWorkflowError only say which step failed, their cause says why."""
    while isinstance(error, (ActivityError, ChildWorkflowError)) and error.cause:
        error = error.cause
    return error


def describe(error: BaseException) -> str:
    """The reason behind the failed step."""
    error = root_cause(error)
    kind = error.type if isinstance(error, ApplicationError) and error.type else type(error).__name__
    text = error.message if isinstance(error, FailureError) else str(error)
    return f"{kind}: {text}"


def time_left() -> timedelta | None:
    """Until the earliest of the run's execution and run timeout; None if it has neither."""
    info = workflow.info()
    deadlines = []
    if info.execution_timeout and info.workflow_start_time:
        deadlines.append(info.workflow_start_time + info.execution_timeout)
    if info.run_timeout and info.start_time:
        deadlines.append(info.start_time + info.run_timeout)
    return min(deadlines) - workflow.now() if deadlines else None


def success(result: Any) -> str:
    # Config and most own workflows return the number of entries; script crawlers return nothing
    return f"OK, {result} Einträge" if isinstance(result, int) and not isinstance(result, bool) else "OK"


def monitor_interceptor(targets: dict[str, MonitorTarget]) -> Interceptor:
    """targets: crawler id → where it reports, built once at worker start from crawlers.yaml."""

    class MonitorInbound(WorkflowInboundInterceptor):
        async def execute_workflow(self, input: ExecuteWorkflowInput) -> Any:
            crawler = crawler_id(workflow.info().workflow_id)
            target = targets.get(crawler)
            if not target:
                return await super().execute_workflow(input)

            started = workflow.now()
            try:
                result = await super().execute_workflow(input)
            except CancelledError:
                raise   # cancelled in the UI: no verdict on the crawler
            except FailureError as e:
                # Only FailureError fails the run; anything else is a workflow task failure that Temporal retries
                if isinstance(root_cause(e), CancelledError):
                    raise   # cancelled while a step was running: arrives wrapped in ActivityError
                await self._push(StatusPush(crawler, target, False, describe(e), self._ms(started)))
                raise
            await self._push(StatusPush(crawler, target, True, success(result), self._ms(started)))
            return result

        @staticmethod
        def _ms(started) -> int:
            return int((workflow.now() - started).total_seconds() * 1000)

        @staticmethod
        async def _push(push: StatusPush) -> None:
            budget = PUSH_BUDGET
            left = time_left()
            if left is not None:
                budget = min(budget, left - PUSH_RESERVE)
                if budget < PUSH_MINIMUM:
                    # Gatus turns the card red once the heartbeat runs out
                    workflow.logger.warning(f"{push.crawler_id}: Monitoring-Push ausgelassen, Lauf-Timeout zu nah")
                    return
            try:
                # schedule_to_close bounds waiting in the queue and all attempts together
                await workflow.execute_activity(
                    push_status, push,
                    schedule_to_close_timeout=budget,
                    start_to_close_timeout=min(PUSH_ATTEMPT, budget),
                    retry_policy=PUSH_RETRY,
                )
            except ActivityError as e:
                # Monitoring must never change the run's result
                workflow.logger.warning(f"{push.crawler_id}: Monitoring-Push fehlgeschlagen: {describe(e)}")

    class MonitorInterceptor(Interceptor):
        def workflow_interceptor_class(self, input: WorkflowInterceptorClassInput) -> type[WorkflowInboundInterceptor]:
            return MonitorInbound

    return MonitorInterceptor()
