from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError

with workflow.unsafe.imports_passed_through():
    from activities import Fetch, Outputs, fetch_text
    from engine.models import CrawlerConfig
    from workflows import steps

    from .activities import ParsedPage, parse_page, read_config


@dataclass
class GenericScraperInput:
    config_id: str
    config_path: str


def _no_entries(error: ActivityError) -> bool:
    return isinstance(error.cause, ApplicationError) and error.cause.type == "NoEntries"


@workflow.defn
class GenericScraperWorkflow:
    """One workflow type for all config crawlers; each config has its own schedule with its own input.

    read config → fetch page → parse → write, each a step of its own: a failing fetch is retried without
    parsing again, and the UI shows which step went wrong.
    """

    @workflow.run
    async def run(self, input: GenericScraperInput) -> int:
        # Read on every run, so changes to selectors or the retry block apply without a schedule update
        config: CrawlerConfig = await workflow.execute_activity(read_config, input.config_path, **steps.LOCAL)

        retry = config.retry
        timeout = timedelta(seconds=retry.timeout)
        interval = timedelta(seconds=retry.initial_interval)
        fetch_policy = RetryPolicy(maximum_attempts=retry.max_attempts, initial_interval=interval, backoff_coefficient=2.0)
        # NoEntries is handled here by fetching again; anything else in parsing is not worth a retry
        parse_policy = RetryPolicy(maximum_attempts=2, initial_interval=timedelta(seconds=2), non_retryable_error_types=["NoEntries"])

        page: ParsedPage | None = None
        for attempt in range(1, retry.max_attempts + 1):
            html = await workflow.execute_activity(
                fetch_text, Fetch(config.url), start_to_close_timeout=timeout, retry_policy=fetch_policy
            )
            try:
                page = await workflow.execute_activity(
                    parse_page, args=[config, html], start_to_close_timeout=timeout, retry_policy=parse_policy
                )
                break
            except ActivityError as e:
                if not _no_entries(e) or attempt == retry.max_attempts:
                    raise
                workflow.logger.warning(f"{config.id}: Seite ohne Einträge, neuer Abruf ({attempt}/{retry.max_attempts})")
                await workflow.sleep(interval * 2 ** (attempt - 1))

        assert page is not None
        await steps.write(Outputs(config.id, json_files=page.files))
        workflow.logger.info(f"{config.id}: {page.count} Einträge gespeichert")
        return page.count
