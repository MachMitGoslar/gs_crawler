from crawlers.seniorenzeitung import (
    SeniorenCrawlerWorkflow,
    save_senioren as senioren_save_senioren,
    crawl_senioren as senioren_crawl_senioren,
)
from crawlers.kunst_in_ar import (
    KunstInArrawlerWorkflow,
    crawl_artists as kunst_in_ar_crawl_artists,
    crawl_artist as kunst_in_ar_crawl_artist,
    save_artist as kunst_in_ar_save_artist,
)
from crawlers.generic import GenericScraperWorkflow, load_generic_input, save_output, scrape_config, scrape_page
from crawlers.script import ScriptCrawlerWorkflow, ScriptInput, run_script
from crawlers.base import CrawlerEntry, ScheduledRun
from runtime.registry import RegistryCrawler

# Temporal code per custom crawler, keyed by its id in crawlers.yaml
CRAWLERS: dict[str, CrawlerEntry] = {
    "001_senioren": {
        "workflow_class": SeniorenCrawlerWorkflow,
        "activities": [senioren_save_senioren, senioren_crawl_senioren],
    },
    "014_kunst_in_ar": {
        "workflow_class": KunstInArrawlerWorkflow,
        "activities": [kunst_in_ar_crawl_artists, kunst_in_ar_crawl_artist, kunst_in_ar_save_artist],
    },
}

# All config crawlers (implementation: config) share this code, each with its own config YAML
GENERIC: CrawlerEntry = {
    "workflow_class": GenericScraperWorkflow,
    "activities": [scrape_config, scrape_page, save_output],
}


# Custom crawlers moved without rewrite: their docker_instances/<id>/script.py runs unchanged in its own process.
# Value: static files next to script.py that belong into the output folder.
SCRIPT_CRAWLERS: dict[str, list[str]] = {
    "027_erster_freitag": [],
    "045_naturgefahren": ["mowas.svg"],
    "073_busflotte": [],
    # html group: these scripts copy their templates, images and the UI kit themselves
    "004_zufaellig-nix-vor": [],
    "046_bio_stadt_goslar": [],
    "056_serviceportal": [],
    "060_defi_kataster": [],
    "072_karriere": [],
    "080_bereitschaftsdienste": [],
}

SCRIPT: CrawlerEntry = {
    "workflow_class": ScriptCrawlerWorkflow,
    "activities": [run_script],
}


def has_code(crawler: RegistryCrawler) -> bool:
    return crawler.implementation == "config" or crawler.id in CRAWLERS or crawler.id in SCRIPT_CRAWLERS


def scheduled_run(crawler: RegistryCrawler) -> ScheduledRun:
    if crawler.implementation == "config":
        workflow_input, run_on_start = load_generic_input(crawler)
        return {"entry": GENERIC, "args": [workflow_input], "run_on_start": run_on_start}
    # Custom crawlers ran once on container start before (RUN_ON_START of the old scheduler.py)
    if crawler.id in SCRIPT_CRAWLERS:
        script_input = ScriptInput(crawler.id, crawler.expected_files, SCRIPT_CRAWLERS[crawler.id])
        return {"entry": SCRIPT, "args": [script_input], "run_on_start": True}
    return {"entry": CRAWLERS[crawler.id], "args": [], "run_on_start": True}
