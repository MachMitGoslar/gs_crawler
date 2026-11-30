import logging

from runtime.paths import crawlers_root
from runtime.registry import RegistryCrawler

from .workflow import GenericScraperInput


def load_generic_input(crawler: RegistryCrawler) -> tuple[GenericScraperInput, bool]:
    """Schedule input and run_on_start of a config crawler.

    A broken config must not stop the other config crawlers of the worker: it is logged, its schedule is kept,
    and its run fails with InvalidConfig, visible in the UI.
    """
    # Imported here so the workflow sandbox never sees the engine through this module
    from engine.config_loader import InvalidConfig, load_model

    path = crawlers_root() / crawler.id / "config.yaml"
    workflow_input = GenericScraperInput(config_id=crawler.id, config_path=str(path))
    try:
        config = load_model(str(path))
    except (OSError, InvalidConfig) as e:
        logging.error(f"{crawler.id}: {e}")
        return workflow_input, True

    # crawlers.yaml is the source for times; the field in the config is only read for this hint
    if config.schedule and [config.schedule] != crawler.cron_expressions:
        logging.warning(f"{crawler.id}: schedule in {path.name} ({config.schedule}) weicht von crawlers.yaml ab, "
                        f"es gilt crawlers.yaml ({'; '.join(crawler.cron_expressions)})")
    return workflow_input, config.run_on_start
