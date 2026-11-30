"""Activities of the Generic Scraper; fetching and writing come from the shared activities (activities/)."""
from dataclasses import dataclass, field
from typing import Any

from temporalio import activity, workflow
from temporalio.exceptions import ApplicationError

with workflow.unsafe.imports_passed_through():
    from bs4 import BeautifulSoup

    from engine import scraper as engine
    from engine.config_loader import InvalidConfig, load_model
    from engine.models import CrawlerConfig


@dataclass
class ParsedPage:
    count: int
    files: dict[str, Any] = field(default_factory=dict)   # filename -> JSON payload, for write_outputs


@activity.defn
def read_config(config_path: str) -> CrawlerConfig:
    """Load and validate the config YAML; read on every run, so changes apply without a schedule update."""
    try:
        config = load_model(config_path)
    except (OSError, InvalidConfig) as e:
        raise ApplicationError(f"Config ungültig: {e}", type="InvalidConfig", non_retryable=True)
    activity.logger.info(f"{config.id}: {config.url}")
    return config


@activity.defn
def parse_page(config: CrawlerConfig, html: str) -> ParsedPage:
    """Entries from the page, the single card picked and post-processed, both as the files to write."""
    settings = config.engine_dict()
    # Errors from here on come from the config or the page structure; a retry gives the same result
    try:
        soup = BeautifulSoup(html, "html.parser")
        if config.type == "nested":
            entries = engine.scrape_nested(soup, settings)
        else:
            entries = engine.scrape_simple(soup, settings)
    except Exception as e:
        raise ApplicationError(f"Parsen fehlgeschlagen: {e}", type="ParseError", non_retryable=True)

    if not entries:
        # The run is red so a broken selector gets noticed; the workflow fetches the page again first,
        # because some sites now and then answer 200 with a page without the list (seen on 031)
        raise ApplicationError(
            f"{config.id}: 0 Einträge, Selektor '{config.selectors.container}' prüfen", type="NoEntries"
        )

    single = engine.select_single(entries, settings)
    if not single:
        raise ApplicationError(f"{config.id}: Konnte keinen einzelnen Eintrag auswählen", type="NoSingleEntry", non_retryable=True)
    single = engine.apply_post_processing(single, entries, settings)

    files: dict[str, Any] = {}
    if config.output.all.enabled:
        files[config.all_filename] = entries
    if config.output.single.enabled:
        files[config.single_filename] = single
    activity.logger.info(f"{config.id}: {len(entries)} Einträge")
    return ParsedPage(count=len(entries), files=files)
