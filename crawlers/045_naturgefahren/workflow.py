from temporalio import workflow
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from activities import Fetch, Outputs
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import CARD_FILE, INSIDES_URL, CardInput, build_card, find_strongest_warning


@workflow.defn
class NaturgefahrenWorkflow:
    """Warnings at the address → (no warning: fallback article) → card → write → mowas.svg → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> bool:
        started = steps.start()
        warning = await workflow.execute_activity(find_strongest_warning, **steps.FETCH)
        fallback_html = None
        if not warning:
            try:
                fallback_html = await steps.fetch_text(Fetch(INSIDES_URL, timeout_seconds=20), attempts=2)
            except ActivityError as e:
                # The card works without the article, an unreachable insides page must not make the run red
                workflow.logger.warning(f"Bevölkerungsschutz-Artikel nicht erreichbar: {e.cause}")
        card = await workflow.execute_activity(build_card, CardInput(warning, fallback_html), **steps.PARSE)
        await steps.write(Outputs(ctx.crawler_id, json_files={CARD_FILE: card}))
        await steps.finish(ctx, started)   # copies mowas.svg (assets in crawlers.yaml)
        return warning is not None
