from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from activities import Fetch, Outputs
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import CARD_FILE, URL, build_card


@workflow.defn
class HarzerPanoramaWorkflow:
    """Fetch the page → card → write → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> None:
        started = steps.start()
        html = await steps.fetch_text(Fetch(URL))
        card = await workflow.execute_activity(build_card, html, **steps.PARSE)
        await steps.write(Outputs(ctx.crawler_id, json_files={CARD_FILE: card}))
        await steps.finish(ctx, started)
