from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from activities import Outputs
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import capture_webcams, render_webcam_gifs


@workflow.defn
class Goslar247Workflow:
    """Store the current webcam images (SQLite) → time-lapse GIFs → cards → write → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> int:
        started = steps.start()
        stored = await workflow.execute_activity(capture_webcams, **steps.FETCH)
        cards = await workflow.execute_activity(render_webcam_gifs, **steps.PARSE)
        await steps.write(Outputs(ctx.crawler_id, json_files=cards))
        await steps.finish(ctx, started)
        return stored
