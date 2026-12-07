"""Online-Dienstleistungen der Stadt Goslar: feste Card, Seiten und Bild werden veröffentlicht."""
from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from activities import Outputs
    from workflows import steps
    from workflows.base import CrawlerContext

CARD_FILE = "056-serviceportal.json"
CARD = {
    "title": "Online-Dienstleistungen der Stadt Goslar",
    "description": "Termine buchen, Anträge stellen und weitere Online Dienstleistungen - probier uns aus!",
    "image_url": "https://crawler.goslar.app/crawler/056_serviceportal/056_serviceportal_image.png",
    "call_to_action_url": "https://crawler.goslar.app/crawler/056_serviceportal/056_serviceportal_index.html",
}


@workflow.defn
class ServiceportalWorkflow:
    """Card with the current time → write → static files (assets in crawlers.yaml) and UI kit → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> None:
        started = steps.start()
        card = await steps.stamp(CARD)
        await steps.write(Outputs(ctx.crawler_id, json_files={CARD_FILE: card}))
        await steps.finish(ctx, started, ui_kit=True)
