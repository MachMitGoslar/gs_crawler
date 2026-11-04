from dataclasses import dataclass, field
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from .activities import save_output, scrape_config, scrape_page


@dataclass
class RetrySettings:
    """Optional `retry:` block of a config YAML; read when the schedule is created or updated."""
    max_attempts: int = 3
    initial_interval_seconds: float = 5
    timeout_seconds: float = 60


@dataclass
class GenericScraperInput:
    config_id: str
    config_path: str
    retry: RetrySettings = field(default_factory=RetrySettings)


@workflow.defn
class GenericScraperWorkflow:
    """One workflow type for all config crawlers; each config has its own schedule with its own input."""

    @workflow.run
    async def run(self, input: GenericScraperInput) -> int:
        timeout = timedelta(seconds=input.retry.timeout_seconds)
        retry = RetryPolicy(
            maximum_attempts=input.retry.max_attempts,
            initial_interval=timedelta(seconds=input.retry.initial_interval_seconds),
            backoff_coefficient=2.0,
        )

        # Selectors are loaded at run time, so config changes apply without a schedule update
        config = await workflow.execute_activity(
            scrape_config, input.config_path, start_to_close_timeout=timeout, retry_policy=retry
        )
        result = await workflow.execute_activity(
            scrape_page, config, start_to_close_timeout=timeout, retry_policy=retry
        )
        # Several arguments go through args=, execute_activity takes only one positional argument
        count = await workflow.execute_activity(
            save_output,
            args=[result.entries, result.single_entry, config],
            start_to_close_timeout=timeout,
            retry_policy=retry,
        )
        workflow.logger.info(f"{input.config_id}: Workflow completed. {count} entries saved.")
        return count
