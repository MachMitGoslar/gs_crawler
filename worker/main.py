# main.py
import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging
import os
import sys
from temporalio.worker import Worker

from activities.monitor import MonitorTarget, gatus_url, kuma_enabled, kuma_push_base, push_status
from workflows import WORKFLOW_RUNNER, has_code, merge_activities, scheduled_run
from workflows.monitor import monitor_interceptor
from runtime.connection import connect, temporal_address
from runtime.monitoring import gatus_key
from runtime.registry import RegistryCrawler, load_monitoring_settings, load_registry
from runtime.health import HEALTH_CRON, HEALTH_SCHEDULE_ID, HEALTH_TASK_QUEUE, HealthCheckWorkflow, find_stale_outputs
from runtime.scheduler import ensure_health_schedule, ensure_schedule, remove_stale_schedules


async def main() -> None:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))

    # Each container runs one worker group from crawlers.yaml and only has the output folders of that group
    group = os.getenv("WORKER_GROUP")
    if not group:
        sys.exit("WORKER_GROUP fehlt (Gruppe aus settings.temporal_workers in crawlers.yaml)")

    if group == "health":
        await run_health_worker()
        return

    registry = load_registry()
    mine = [c for c in registry if c.temporal and c.worker == group]
    missing = [c.id for c in mine if not has_code(c)]
    if missing:
        sys.exit(f"Kein Temporal-Code für {', '.join(missing)} (crawlers/__init__.py)")
    active = [c for c in mine if c.enabled]
    if not active:
        sys.exit(f"Keine aktiven Crawler in Gruppe '{group}'")

    # Monitoring: every run reports up/down to Gatus (unless monitor: false) and Kuma (kuma_token), workflows/monitor.py
    targets = monitor_targets(active)
    interceptors = [monitor_interceptor(targets)] if targets else []

    logging.info(f"Connecting to temporal instance at {temporal_address()}")
    client = await connect()

    # Schedules follow crawlers.yaml on every start: create, update, pause/resume, delete
    await remove_stale_schedules(client, registry)
    runs = {crawler.id: scheduled_run(crawler) for crawler in mine}
    for crawler in mine:
        await ensure_schedule(client, crawler, runs[crawler.id])

    # Activities are sync (requests); run them in threads so the event loop is never blocked
    executor = ThreadPoolExecutor(max_workers=int(os.getenv("ACTIVITY_THREADS", "16")))

    # One Worker per task queue, all inside this group's process; config crawlers share one queue
    entries = {crawler.task_queue: runs[crawler.id]["entry"] for crawler in active}
    workers = [
        Worker(
            client,
            task_queue=task_queue,
            workflows=[entry["workflow_class"]],
            activities=merge_activities(task_queue, entry["activities"], [push_status] if targets else []),
            activity_executor=executor,
            workflow_runner=WORKFLOW_RUNNER,
            interceptors=interceptors,
            # Caps parallel requests per queue, e.g. when many configs start at the same minute
            max_concurrent_activities=int(os.getenv("MAX_CONCURRENT_ACTIVITIES", "4")),
        )
        for task_queue, entry in entries.items()
    ]

    print(f"🚀 Worker group '{group}': {', '.join(c.id for c in active)}")
    for crawler, target in targets.items():
        print(f"📟 {crawler}: " + ", ".join(n for n, on in (("Gatus", target.gatus_key), ("Kuma", target.kuma_token)) if on))
    await asyncio.gather(*(w.run() for w in workers))


def monitor_targets(active: list[RegistryCrawler]) -> dict[str, MonitorTarget]:
    """Crawler id → where its runs are reported. A crawler that should report but cannot stops the worker,
    so a missing variable shows at start instead of as silent monitoring."""
    gatus_token = load_monitoring_settings().get("gatus_token")
    if any(c.monitor for c in active):
        if not gatus_url():
            sys.exit("GATUS_URL fehlt, obwohl Crawler dieser Gruppe überwacht werden (monitor ist Standard)")
        if not gatus_token:
            sys.exit("settings.monitoring.gatus_token fehlt in crawlers.yaml")
    if kuma_enabled() and not kuma_push_base():
        sys.exit("KUMA_PUSH_BASE fehlt, obwohl KUMA_LOGGING=true ist")

    targets = {}
    for c in active:
        target = MonitorTarget(
            kuma_token=c.kuma_token if kuma_enabled() else None,
            gatus_key=gatus_key(c.worker, c.id) if c.monitor else None,
            gatus_token=gatus_token if c.monitor else None,
        )
        if target.kuma_token or target.gatus_key:
            targets[c.id] = target
    return targets


async def run_health_worker() -> None:
    """The health group runs no crawler: it only checks all outputs (mounted read-only) on its own schedule."""
    client = await connect()
    await ensure_health_schedule(client, HealthCheckWorkflow, HEALTH_SCHEDULE_ID, HEALTH_TASK_QUEUE, HEALTH_CRON)
    worker = Worker(
        client,
        task_queue=HEALTH_TASK_QUEUE,
        workflows=[HealthCheckWorkflow],
        activities=[find_stale_outputs],
        activity_executor=ThreadPoolExecutor(max_workers=2),
    )
    print(f"🩺 Health check: {HEALTH_CRON} (UTC)")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
