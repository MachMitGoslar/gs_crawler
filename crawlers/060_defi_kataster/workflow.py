"""Defibrillatoren-Kataster: feste Card, Kartenansicht (HTML/JS/CSS) und Standorte (data.json) werden veröffentlicht."""
from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from activities import Outputs
    from workflows import steps
    from workflows.base import CrawlerContext

CARD_FILE = "060-defi-kataster.json"
CARD = {
    "title": "Defibrillatoren-Kataster Goslar",
    "description": (
        "Schnell den nächsten Defibrillator in Goslar finden: "
        "Standorte, Verfügbarkeit und Navigation in der Kartenansicht."
    ),
    "image_url": None,
    "call_to_action_url": "https://crawler.goslar.app/crawler/060_defi_kataster/index.html",
}


@workflow.defn
class DefiKatasterWorkflow:
    """Card with the current time → write → static files (assets in crawlers.yaml) and UI kit → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> None:
        started = steps.start()
        card = await steps.stamp(CARD)
        await steps.write(Outputs(ctx.crawler_id, json_files={CARD_FILE: card}))
        await steps.finish(ctx, started, ui_kit=True)
