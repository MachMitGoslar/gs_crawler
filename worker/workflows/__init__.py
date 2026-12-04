"""Which code runs a crawler, found by the files in crawlers/<id>/ (see crawlers/__init__.py)."""
import importlib
from enum import StrEnum

from temporalio.worker.workflow_sandbox import SandboxedWorkflowRunner, SandboxRestrictions

from activities import SHARED_ACTIVITIES
from runtime import crawler_import
from runtime.paths import crawlers_root
from runtime.registry import RegistryCrawler
from workflows.base import CrawlerContext, CrawlerEntry, ScheduledRun
from activities import fetch_text, write_outputs
from workflows.generic import GenericScraperWorkflow, load_generic_input, parse_page, read_config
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
        "bs4", "soupsieve", "lxml", "yaml", "croniter", "dateutil", "PIL",
        "pydantic", "pydantic_core", "annotated_types", "typing_inspection",
    )
)

GENERIC: CrawlerEntry = {
    "workflow_class": GenericScraperWorkflow,
    "activities": [read_config, fetch_text, parse_page, write_outputs],
}

SCRIPT: CrawlerEntry = {
    "workflow_class": ScriptCrawlerWorkflow,
    "activities": [run_script],
}


def activity_name(fn) -> str:
    return getattr(fn, "__temporal_activity_definition").name


def merge_activities(owner: str, own: list, shared: list) -> list:
    """Own activities plus the shared ones on one queue. Temporal refuses two activities of the same name at
    worker start, which would stop the whole worker group; this names the crawler and the activity instead."""
    names: dict[str, object] = {}
    for fn in [*own, *shared]:
        name = activity_name(fn)
        if name in names and names[name] is not fn:
            raise ValueError(f"{owner}: zwei Activities heißen '{name}'; die eigene umbenennen "
                             f"(@activity.defn(name=...)), die gemeinsamen stehen in worker/activities/")
        names[name] = fn
    return list(names.values())


class Kind(StrEnum):
    CONFIG = "config"
    WORKFLOW = "workflow"
    SCRIPT = "script"


# The first of these files found in crawlers/<id>/ decides
KIND_FILES = {Kind.CONFIG: "config.yaml", Kind.WORKFLOW: "workflow.py", Kind.SCRIPT: "script.py"}


def kind(crawler: RegistryCrawler) -> Kind | None:
    folder = crawlers_root() / crawler.id
    for crawler_kind, filename in KIND_FILES.items():
        if (folder / filename).exists():
            return crawler_kind
    return None


def has_code(crawler: RegistryCrawler) -> bool:
    return kind(crawler) is not None


def scheduled_run(crawler: RegistryCrawler) -> ScheduledRun:
    match kind(crawler):
        case Kind.CONFIG:
            workflow_input, run_on_start = load_generic_input(crawler)
            return {"entry": GENERIC, "args": [workflow_input], "run_on_start": run_on_start}
        case Kind.WORKFLOW:
            module = importlib.import_module(crawler_import.module_name(crawler.id))
            # Own activities plus the shared ones (fetch, write, cleanup, assets, check) on the same queue
            activities = merge_activities(crawler.id, list(module.ACTIVITIES), SHARED_ACTIVITIES)
            context = CrawlerContext(crawler.id, crawler.expected_files, crawler.assets, crawler.secrets)
            return {"entry": {"workflow_class": module.WORKFLOW, "activities": activities}, "args": [context], "run_on_start": True}
        case Kind.SCRIPT:
            # Options (assets, env, secrets) come from crawlers.yaml
            script_input = ScriptInput(crawler.id, crawler.expected_files, crawler.assets, env=crawler.env, secrets=crawler.secrets)
            return {"entry": SCRIPT, "args": [script_input], "run_on_start": True}
    raise ValueError(f"{crawler.id}: kein Code in crawlers/{crawler.id}/")
