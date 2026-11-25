from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from activities import Outputs
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import CARD, CARD_FILE, build_webcam_gif


@workflow.defn
class WebcamsGoslarWorkflow:
    """Build the webcam GIF → card → write → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> None:
        started = steps.start()
        await workflow.execute_activity(build_webcam_gif, **steps.FETCH)
        card = await steps.stamp(CARD)
        await steps.write(Outputs(ctx.crawler_id, json_files={CARD_FILE: card}))
        await steps.finish(ctx, started)
