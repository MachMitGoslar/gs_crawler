"""
Monitoring of every crawler run, as a worker interceptor around all workflows (config, own, script).

    success                      → up, "OK, <n> Einträge", run time
    failure (Temporal gave up)   → down, "<Fehlertyp>: <Meldung>" of the step that failed
    no run / run never ends      → nothing; Gatus and Kuma notice the missing heartbeat

A down is sent only for the run's final failure, never for single attempts that a retry may still fix.
Targets come from crawlers.yaml (`monitor: true` → Gatus, `kuma_token` → Kuma); other crawlers run as before.
"""
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError, CancelledError, ChildWorkflowError, FailureError
from temporalio.worker import ExecuteWorkflowInput, Interceptor, WorkflowInboundInterceptor, WorkflowInterceptorClassInput

with workflow.unsafe.imports_passed_through():
    from activities.monitor import MonitorTarget, StatusPush, push_status

# push_status never raises; the retry only covers a worker dying mid-push
PUSH = {
    "start_to_close_timeout": timedelta(seconds=30),
    "retry_policy": RetryPolicy(maximum_attempts=2, initial_interval=timedelta(seconds=2)),
}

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
            try:
                await workflow.execute_activity(push_status, push, **PUSH)
            except ActivityError as e:
                # Monitoring must never change the run's result
                workflow.logger.warning(f"{push.crawler_id}: Monitoring-Push fehlgeschlagen: {describe(e)}")

    class MonitorInterceptor(Interceptor):
        def workflow_interceptor_class(self, input: WorkflowInterceptorClassInput) -> type[WorkflowInboundInterceptor]:
            return MonitorInbound

    return MonitorInterceptor()
