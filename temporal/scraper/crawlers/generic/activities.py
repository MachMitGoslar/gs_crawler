from dataclasses import dataclass, field

from temporalio import activity, workflow
from temporalio.exceptions import ApplicationError

with workflow.unsafe.imports_passed_through():
    import requests

    # Engine of the old generic scraper container (base_images/generic_scraper), copied into the image
    # by the Dockerfile. Running from a checkout: PYTHONPATH=../../base_images/generic_scraper
    import scraper as engine
    from config_loader import load_config

# Retrying helps with timeouts, connection errors, 5xx and rate limits, but not with a wrong URL
RETRYABLE_STATUS = {408, 425, 429}


@dataclass
class ScrapeResult:
    entries: list[dict]
    single_entry: dict = field(default_factory=dict)


@activity.defn
def scrape_config(config_path: str) -> dict:
    """Load and validate the config YAML; read at run time so selector changes apply without a schedule update."""
    try:
        config = load_config(config_path)
        activity.logger.info(f"{config['id']}: {config['url']}")
        return config
    except (OSError, ValueError) as e:
        raise ApplicationError(f"Config unlesbar: {e}", type="InvalidConfig", non_retryable=True)

@activity.defn
def scrape_page(config: dict) -> ScrapeResult:
    """Fetch and parse the page; returns all entries and the post-processed single entry."""
    try:
        soup = engine.fetch_page(config["url"])
    except requests.HTTPError as e:
        status = e.response.status_code if e.response is not None else None
        if status and status < 500 and status not in RETRYABLE_STATUS:
            raise ApplicationError(f"HTTP {status} für {config['url']}", type="HttpClientError", non_retryable=True)
        raise

    # From here on errors come from the config or the page structure; a retry gives the same result
    try:
        if config.get("type") == "nested":
            entries = engine.scrape_nested(soup, config)
        else:
            entries = engine.scrape_simple(soup, config)
    except Exception as e:
        raise ApplicationError(f"Parsen fehlgeschlagen: {e}", type="ParseError", non_retryable=True)

    if not entries:
        # Old behaviour silently kept the previous files; now the run is red so a broken selector gets noticed.
        # Retried anyway: some sites now and then answer 200 with a page without the list (seen on 031)
        raise ApplicationError(
            f"{config['id']}: 0 Einträge, Selektor '{config['selectors'].get('container')}' prüfen",
            type="NoEntries",
        )

    single_entry = engine.select_single(entries, config)
    if single_entry:
        single_entry = engine.apply_post_processing(single_entry, entries, config)
    else:
        raise ApplicationError(f"{config['id']}: Konnte keinen einzelnen Eintrag auswählen", type="NoSingleEntry", non_retryable=True)

    return ScrapeResult(entries=entries, single_entry=single_entry)

@activity.defn
def save_output(entries: list[dict], single_entry: dict, config: dict) -> int:
    """Write the "all" and the single file into the crawler's output folder."""
    engine.save_output(entries, single_entry, config)
    activity.logger.info(f"{config['id']}: {len(entries)} Einträge gespeichert")
    return len(entries)
