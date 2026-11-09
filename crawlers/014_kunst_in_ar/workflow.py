from temporalio import workflow
from temporalio.exceptions import ApplicationError

with workflow.unsafe.imports_passed_through():
    from workflows import steps
    from workflows.base import ACTIVITY_RETRY, ACTIVITY_TIMEOUT, CrawlerContext
    from .activities import crawl_artists, crawl_artist, save_artist

@workflow.defn
class KunstInArrawlerWorkflow:
    @workflow.run
    async def run(self, ctx: CrawlerContext) -> None:
        started = steps.start()
        workflow.logger.info("🔍 Crawling artists")
        artists = await workflow.execute_activity(
            crawl_artists,
            start_to_close_timeout=ACTIVITY_TIMEOUT,
            retry_policy=ACTIVITY_RETRY,
        )

        if not artists:
            # Previously a silent green run; an empty list means the page changed
            raise ApplicationError("Keine Künstler gefunden", type="NoEntries")

        artist = workflow.random().choice(artists)
        artist_details = await workflow.execute_activity(
            crawl_artist,
            artist,
            start_to_close_timeout=ACTIVITY_TIMEOUT,
            retry_policy=ACTIVITY_RETRY,
        )

        await workflow.execute_activity(
            save_artist,
            artist_details,
            start_to_close_timeout=ACTIVITY_TIMEOUT,
            retry_policy=ACTIVITY_RETRY,
        )
        await steps.finish(ctx, started)
