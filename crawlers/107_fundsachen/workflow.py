from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from activities import Fetch
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import FUNDSUCHE_URL, PAGE_PARAMS, build_fundsachen


@workflow.defn
class FundsachenWorkflow:
    """Fetch the newest pages of the Fundsuche → newest find as card, finds + online reports as index → write → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> int:
        started = steps.start()
        pages = [await steps.fetch_text(Fetch(FUNDSUCHE_URL, params=params, timeout_seconds=20)) for params in PAGE_PARAMS]
        outputs = await workflow.execute_activity(build_fundsachen, pages, **steps.PARSE)
        await steps.write(outputs)
        await steps.finish(ctx, started)
        return len(outputs.json_files)
