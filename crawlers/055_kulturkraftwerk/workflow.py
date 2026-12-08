from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from activities import Fetch
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import SPIELPLAN_URL, build_kulturkraftwerk


@workflow.defn
class KulturkraftwerkWorkflow:
    """Fetch the Spielplan → random upcoming event as card, events + info pages as index → write → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> int:
        started = steps.start()
        html = await steps.fetch_text(Fetch(SPIELPLAN_URL, timeout_seconds=20))
        outputs = await workflow.execute_activity(build_kulturkraftwerk, html, **steps.PARSE)
        await steps.write(outputs)
        await steps.finish(ctx, started)
        return len(outputs.json_files)
