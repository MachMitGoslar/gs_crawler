from datetime import timedelta

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import export_portal


@workflow.defn
class KarriereWorkflow:
    """Export the portal in one activity (data > 2 MB) → jobs.css/jobs.js (assets) and UI kit → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> int:
        started = steps.start()
        # Dozens of API calls and logo downloads: more time than a single fetch
        jobs = await workflow.execute_activity(
            export_portal, start_to_close_timeout=timedelta(minutes=8), retry_policy=steps.FETCH["retry_policy"]
        )
        await steps.finish(ctx, started, ui_kit=True)
        return jobs
