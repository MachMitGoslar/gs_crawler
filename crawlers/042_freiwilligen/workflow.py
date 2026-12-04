from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from activities import Fetch
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import ALLE_FILE, API_KEY_ENV, MATCHING_URL, PORTAL_ID, build_offers


@workflow.defn
class FreiwilligenWorkflow:
    """Fetch the offers (API key by name only) → card, list, pages → write → UI kit → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> int:
        started = steps.start()
        xml_text = await steps.fetch_text(Fetch(
            MATCHING_URL,
            params={"portalId": PORTAL_ID, "limit": "10000"},
            secret_params={"accessKey": API_KEY_ENV},
            timeout_seconds=60,
        ))
        outputs = await workflow.execute_activity(build_offers, xml_text, **steps.PARSE)
        await steps.write(outputs)
        await steps.finish(ctx, started, ui_kit=True)
        return len(outputs.json_files[ALLE_FILE])
