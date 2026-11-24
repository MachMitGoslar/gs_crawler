"""
Building blocks for crawler workflows: call the shared activities with sensible timeouts and retries.

    @workflow.defn
    class MyCrawler:
        @workflow.run
        async def run(self, ctx: CrawlerContext) -> int:
            started = steps.start()
            page = await steps.fetch_text(Fetch("https://example.org/news"))
            files = await workflow.execute_activity(parse, page, **steps.PARSE)
            await steps.write(Outputs(ctx.crawler_id, json_files=files))
            await steps.finish(ctx, started)
            return len(files)

Workflow code must stay deterministic (it runs in Temporal's sandbox): no network, files, datetime.now()
or random here; that all happens in activities.
"""
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from activities import (
        Assets, Check, Cleanup, Fetch, Outputs,
        check_outputs, cleanup_outputs, fetch_json as _fetch_json, fetch_text as _fetch_text,
        publish_assets, stamp as _stamp, write_outputs,
    )
    from workflows.base import CrawlerContext

# Network: a few attempts with growing pauses (the activities decide what is not worth retrying)
FETCH = {
    "start_to_close_timeout": timedelta(seconds=90),
    "retry_policy": RetryPolicy(maximum_attempts=4, initial_interval=timedelta(seconds=10), backoff_coefficient=2.0),
}
# Parsing in a crawler's own activity: errors there are bugs or changed pages, retrying rarely helps
PARSE = {
    "start_to_close_timeout": timedelta(seconds=60),
    "retry_policy": RetryPolicy(maximum_attempts=2, initial_interval=timedelta(seconds=5)),
}
# Local files: quick, retried a little in case of a short hiccup
LOCAL = {
    "start_to_close_timeout": timedelta(seconds=30),
    "retry_policy": RetryPolicy(maximum_attempts=3, initial_interval=timedelta(seconds=2)),
}


def start() -> float:
    """Run start as timestamp, for finish(); deterministic (workflow time)."""
    return workflow.now().timestamp()


def _fetch_options(attempts: int | None) -> dict:
    # Fewer attempts for optional sources the crawler can do without (see 045, 027)
    if attempts is None:
        return FETCH
    policy = FETCH["retry_policy"]
    return FETCH | {"retry_policy": RetryPolicy(maximum_attempts=attempts, initial_interval=policy.initial_interval,
                                                 backoff_coefficient=policy.backoff_coefficient)}


async def fetch_text(request: Fetch, attempts: int | None = None) -> str:
    return await workflow.execute_activity(_fetch_text, request, **_fetch_options(attempts))


async def fetch_json(request: Fetch, attempts: int | None = None) -> Any:
    return await workflow.execute_activity(_fetch_json, request, **_fetch_options(attempts))


async def stamp(card: dict) -> dict:
    """Fixed card plus published_at = now."""
    return await workflow.execute_activity(_stamp, card, **LOCAL)


async def write(outputs: Outputs) -> list[str]:
    return await workflow.execute_activity(write_outputs, outputs, **LOCAL)


async def cleanup(ctx: CrawlerContext, pattern: str, keep: list[str]) -> list[str]:
    return await workflow.execute_activity(cleanup_outputs, Cleanup(ctx.crawler_id, pattern, keep), **LOCAL)


async def finish(ctx: CrawlerContext, started: float, ui_kit: bool = False) -> None:
    """Publish the assets from crawlers.yaml (and the UI kit), then check that every expected file is fresh."""
    if ctx.assets or ui_kit:
        await workflow.execute_activity(publish_assets, Assets(ctx.crawler_id, ctx.assets, ui_kit), **LOCAL)
    await workflow.execute_activity(check_outputs, Check(ctx.crawler_id, ctx.expected_files, started), **LOCAL)
