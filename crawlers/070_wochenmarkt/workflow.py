from temporalio import workflow
from temporalio.exceptions import ActivityError, ApplicationError

with workflow.unsafe.imports_passed_through():
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import DETAIL_FILE_PATTERN, build_market, build_unavailable, fetch_market


@workflow.defn
class WochenmarktWorkflow:
    """Token + market day + stands (one step, the token stays inside) → card, index, details → write →
    stale stands → check. Without data an explicit 'not available' card is written."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> int:
        started = steps.start()
        failure = None
        try:
            data = await workflow.execute_activity(fetch_market, **steps.FETCH)
        except ActivityError as e:
            data, failure = None, e
        if data:
            outputs = await workflow.execute_activity(build_market, data, **steps.PARSE)
        else:
            message = ("Aktuell konnten keine frischen Wochenmarkt-Daten geladen werden." if failure
                       else "Aktuell sind keine kommenden Markttermine verfügbar.")
            outputs = await workflow.execute_activity(build_unavailable, message, **steps.PARSE)
        await steps.write(outputs)
        await steps.cleanup(ctx, DETAIL_FILE_PATTERN, keep=list(outputs.json_files))
        await steps.finish(ctx, started)
        if failure:
            # The fallback card is online, but the run must show that the API failed
            raise ApplicationError(f"Wochenmarkt-API nicht erreichbar: {failure.cause}", type="FetchFailed", non_retryable=True)
        return len(outputs.json_files) - 2
