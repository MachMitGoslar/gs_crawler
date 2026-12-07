from temporalio import workflow
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from activities import Fetch, Outputs
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import CARD_FILE, URL, build_card


@workflow.defn
class ErsterFreitagWorkflow:
    """Fetch the programme (optional) → card → write → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> None:
        started = steps.start()
        try:
            html = await steps.fetch_text(Fetch(URL), attempts=2)
        except ActivityError as e:
            # Without the page the default card is written, as before
            workflow.logger.warning(f"{URL} nicht erreichbar: {e.cause}")
            html = None
        card = await workflow.execute_activity(build_card, html, **steps.PARSE)
        await steps.write(Outputs(ctx.crawler_id, json_files={CARD_FILE: card}))
        await steps.finish(ctx, started)
