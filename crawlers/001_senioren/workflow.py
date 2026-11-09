from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from workflows.base import ACTIVITY_RETRY, ACTIVITY_TIMEOUT
    from .activities import crawl_senioren, save_senioren

@workflow.defn
class SeniorenCrawlerWorkflow:
    @workflow.run
    async def run(self):
        result = await workflow.execute_activity(
            crawl_senioren,
            start_to_close_timeout=ACTIVITY_TIMEOUT,
            retry_policy=ACTIVITY_RETRY,
        )

        return await workflow.execute_activity(
            save_senioren,
            result,
            start_to_close_timeout=ACTIVITY_TIMEOUT,
            retry_policy=ACTIVITY_RETRY,
        )
