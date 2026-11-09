"""Which code runs a crawler, found by the files in crawlers/<id>/ (see crawlers/__init__.py)."""
import importlib
import sys

from runtime.paths import crawlers_root
from runtime.registry import RegistryCrawler
from workflows.base import CrawlerEntry, ScheduledRun
from workflows.generic import GenericScraperWorkflow, load_generic_input, save_output, scrape_config, scrape_page
from workflows.script import ScriptCrawlerWorkflow, ScriptInput, run_script

# crawlers/<id>/workflow.py is imported as crawlers.<id>; the repo root (or /app in the image) must be on the path
if str(crawlers_root().parent) not in sys.path:
    sys.path.append(str(crawlers_root().parent))

GENERIC: CrawlerEntry = {
    "workflow_class": GenericScraperWorkflow,
    "activities": [scrape_config, scrape_page, save_output],
}

SCRIPT: CrawlerEntry = {
    "workflow_class": ScriptCrawlerWorkflow,
    "activities": [run_script],
}


def kind(crawler: RegistryCrawler) -> str | None:
    folder = crawlers_root() / crawler.id
    for name, filename in (("config", "config.yaml"), ("workflow", "workflow.py"), ("script", "script.py")):
        if (folder / filename).exists():
            return name
    return None


def has_code(crawler: RegistryCrawler) -> bool:
    return kind(crawler) is not None


def scheduled_run(crawler: RegistryCrawler) -> ScheduledRun:
    match kind(crawler):
        case "config":
            workflow_input, run_on_start = load_generic_input(crawler)
            return {"entry": GENERIC, "args": [workflow_input], "run_on_start": run_on_start}
        case "workflow":
            module = importlib.import_module(f"crawlers.{crawler.id}")
            entry: CrawlerEntry = {"workflow_class": module.WORKFLOW, "activities": module.ACTIVITIES, "sandboxed": False}
            return {"entry": entry, "args": [], "run_on_start": True}
        case "script":
            # Options (assets, env, secrets) come from crawlers.yaml
            script_input = ScriptInput(crawler.id, crawler.expected_files, crawler.assets, env=crawler.env, secrets=crawler.secrets)
            return {"entry": SCRIPT, "args": [script_input], "run_on_start": True}
    raise ValueError(f"{crawler.id}: kein Code in crawlers/{crawler.id}/")
