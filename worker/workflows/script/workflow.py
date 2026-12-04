from datetime import timedelta

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from workflows.base import ACTIVITY_RETRY
    from .activities import ScriptInput, run_script


@workflow.defn
class ScriptCrawlerWorkflow:
    """Lift and shift: runs the script.py of an old crawler container; one schedule per crawler."""

    @workflow.run
    async def run(self, input: ScriptInput) -> None:
        await workflow.execute_activity(
            run_script,
            input,
            # A little above the script's own timeout so the activity can report it
            start_to_close_timeout=timedelta(seconds=input.timeout_seconds + 30),
            retry_policy=ACTIVITY_RETRY,
        )
