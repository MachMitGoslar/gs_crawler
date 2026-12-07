from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import build_pages, load_suggestions


@workflow.defn
class ZufaelligNixVorWorkflow:
    """Load the list and check embedding → card, list and HTML pages → write → UI kit → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> int:
        started = steps.start()
        entries = await workflow.execute_activity(load_suggestions, **steps.FETCH)
        outputs = await workflow.execute_activity(build_pages, entries, **steps.PARSE)
        await steps.write(outputs)
        await steps.finish(ctx, started, ui_kit=True)
        return len(entries)
