from temporalio import workflow
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from activities import Fetch
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import ARCGIS_PARAMS, ARCGIS_QUERY_URL, ARTICLE_SLUGS, DETAIL_FILE_PATTERN, SOURCE_URL, Sources, build_biostadt


@workflow.defn
class BiostadtWorkflow:
    """Hub, articles (optional) and shops → card, indexes, details, HTML → write → stale details → UI kit → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> int:
        started = steps.start()
        hub_html = await steps.fetch_text(Fetch(SOURCE_URL, timeout_seconds=20))
        article_pages = {}
        for slug in ARTICLE_SLUGS:
            try:
                article_pages[slug] = await steps.fetch_text(Fetch(f"{SOURCE_URL}/{slug}", timeout_seconds=20), attempts=2)
            except ActivityError as e:
                workflow.logger.warning(f"Unterseite {slug} nicht erreichbar: {e.cause}")
                article_pages[slug] = None
        einkaufsfuehrer = await steps.fetch_json(Fetch(ARCGIS_QUERY_URL, params=ARCGIS_PARAMS, timeout_seconds=20))

        outputs = await workflow.execute_activity(build_biostadt, Sources(hub_html, article_pages, einkaufsfuehrer), **steps.PARSE)
        await steps.write(outputs)
        await steps.cleanup(ctx, DETAIL_FILE_PATTERN, keep=list(outputs.json_files))
        await steps.finish(ctx, started, ui_kit=True)
        return len(outputs.json_files)
