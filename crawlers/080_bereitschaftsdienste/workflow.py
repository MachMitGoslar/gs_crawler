from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import build_pages, current_dentist_service, current_doctor_practice, current_pharmacy


@workflow.defn
class BereitschaftsdiensteWorkflow:
    """Pharmacy, doctor practice, dentist (each with its cache as fallback) → card and medical page → write →
    static pages, card image and UI kit (assets in crawlers.yaml) → check."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> None:
        started = steps.start()
        services = []
        for service in (current_pharmacy, current_doctor_practice, current_dentist_service):
            services.append(await workflow.execute_activity(service, **steps.FETCH))
        outputs = await workflow.execute_activity(build_pages, services, **steps.PARSE)
        await steps.write(outputs)
        await steps.finish(ctx, started, ui_kit=True)
