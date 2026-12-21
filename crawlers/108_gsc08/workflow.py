from datetime import timedelta

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from activities import Fetch, Outputs
    from workflows import steps
    from workflows.base import CrawlerContext
    from .activities import (
        DETAIL_FILE_PATTERN, MATCHES_URL, NEWS_URL, SQUAD_URL, build_gsc08, load_news, load_squad, parse_matches,
    )

# Kader und News laden ihre Detailseiten (Spielerprofile, Artikel) in der Activity: etwas mehr Zeit als ein Parse
DETAILS = steps.PARSE | {"start_to_close_timeout": timedelta(minutes=4)}


@workflow.defn
class Gsc08Workflow:
    """Spielplan, Kader und News der 1. Herren laden → Kachel (wechselnd), Übersicht und Detailseiten schreiben
    → verwaiste Detailseiten entfernen → prüfen."""

    @workflow.run
    async def run(self, ctx: CrawlerContext) -> int:
        started = steps.start()
        matches_page = await steps.fetch_text(Fetch(MATCHES_URL, timeout_seconds=30))
        matches = await workflow.execute_activity(parse_matches, matches_page, **steps.PARSE)
        squad_page = await steps.fetch_text(Fetch(SQUAD_URL, timeout_seconds=30))
        squad = await workflow.execute_activity(load_squad, squad_page, **DETAILS)
        news_page = await steps.fetch_text(Fetch(NEWS_URL, timeout_seconds=30))
        news = await workflow.execute_activity(load_news, news_page, **DETAILS)
        files = await workflow.execute_activity(build_gsc08, args=[matches, squad, news], **steps.PARSE)
        await steps.write(Outputs(ctx.crawler_id, json_files=files))
        await steps.cleanup(ctx, DETAIL_FILE_PATTERN, keep=list(files))
        await steps.finish(ctx, started)
        return len(matches)
