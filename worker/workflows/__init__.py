"""Which code runs a crawler, found by the files in crawlers/<id>/ (see crawlers/__init__.py)."""
import importlib

from temporalio.worker.workflow_sandbox import SandboxedWorkflowRunner, SandboxRestrictions

from activities import SHARED_ACTIVITIES
from runtime import crawler_import
from runtime.paths import crawlers_root
from runtime.registry import RegistryCrawler
from workflows.base import CrawlerContext, CrawlerEntry, ScheduledRun
from workflows.generic import GenericScraperWorkflow, load_generic_input, save_output, scrape_config, scrape_page
from workflows.script import ScriptCrawlerWorkflow, ScriptInput, run_script

# crawlers/<id>/workflow.py is imported as crawlers.c_<id> (see runtime/crawler_import.py)
crawler_import.install()

# The sandbox re-imports every workflow module (and its crawler package) per run. Libraries and the worker's own
# packages are passed through instead, so crawler code can import them at the top without
# `imports_passed_through()`; the crawler modules themselves stay sandboxed.
WORKFLOW_RUNNER = SandboxedWorkflowRunner(
    restrictions=SandboxRestrictions.default.with_passthrough_modules(
        "activities", "engine", "runtime",
        "requests", "urllib3", "certifi", "charset_normalizer", "idna",
        "bs4", "soupsieve", "lxml", "yaml", "croniter", "dateutil", "PIL", "imageio", "numpy",
    )
)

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
            module = importlib.import_module(crawler_import.module_name(crawler.id))
            # Own activities plus the shared ones (fetch, write, cleanup, assets, check) on the same queue
            activities = list(module.ACTIVITIES) + [a for a in SHARED_ACTIVITIES if a not in module.ACTIVITIES]
            context = CrawlerContext(crawler.id, crawler.expected_files, crawler.assets, crawler.secrets)
            return {"entry": {"workflow_class": module.WORKFLOW, "activities": activities}, "args": [context], "run_on_start": True}
        case "script":
            # Options (assets, env, secrets) come from crawlers.yaml
            script_input = ScriptInput(crawler.id, crawler.expected_files, crawler.assets, env=crawler.env, secrets=crawler.secrets)
            return {"entry": SCRIPT, "args": [script_input], "run_on_start": True}
    raise ValueError(f"{crawler.id}: kein Code in crawlers/{crawler.id}/")
