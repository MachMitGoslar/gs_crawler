from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from activities import Fetch, Outputs
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import API_URL, COMPANY_ID, DETAIL_FILE_PATTERN, build_fleet_files


@workflow.defn
class BusflotteWorkflow:
    """Fetch the fleet → build card, index and details → write → remove stale details → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> int:
        started = steps.start()
        payload = await steps.fetch_json(Fetch(API_URL, params={"cid": str(COMPANY_ID), "cat": "fleet"}, timeout_seconds=60))
        files = await workflow.execute_activity(build_fleet_files, payload, **steps.PARSE)
        await steps.write(Outputs(ctx.crawler_id, json_files=files))
        await steps.cleanup(ctx, DETAIL_FILE_PATTERN, keep=list(files))
        await steps.finish(ctx, started)
        return len(files)
