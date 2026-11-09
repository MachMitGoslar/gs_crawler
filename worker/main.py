# main.py
import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging
import os
import sys
from temporalio.client import Client
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from workflows import has_code, scheduled_run
from runtime.registry import load_registry
from runtime.health import HEALTH_CRON, HEALTH_SCHEDULE_ID, HEALTH_TASK_QUEUE, HealthCheckWorkflow, find_stale_outputs
from runtime.scheduler import ensure_health_schedule, ensure_schedule, remove_stale_schedules


def temporal_address() -> str:
    host = os.getenv("TEMPORAL_HOST", "localhost")
    if ":" not in host:
        host = f"{host}:{os.getenv('TEMPORAL_PORT', '7233')}"
    return host


async def main() -> None:
    address = temporal_address()
    namespace = os.getenv("TEMPORAL_NAMESPACE", "default")
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))

    # Each container runs one worker group from crawlers.yaml and only has the output folders of that group
    group = os.getenv("WORKER_GROUP")
    if not group:
        sys.exit("WORKER_GROUP fehlt (Gruppe aus settings.temporal_workers in crawlers.yaml)")

    if group == "health":
        await run_health_worker(address, namespace)
        return

    registry = load_registry()
    mine = [c for c in registry if c.temporal and c.worker == group]
    missing = [c.id for c in mine if not has_code(c)]
    if missing:
        sys.exit(f"Kein Temporal-Code für {', '.join(missing)} (crawlers/__init__.py)")
    active = [c for c in mine if c.enabled]
    if not active:
        sys.exit(f"Keine aktiven Crawler in Gruppe '{group}'")

    logging.info(f"Connecting to temporal instance at {address}")
    client = await Client.connect(address, namespace=namespace)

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
            activities=entry["activities"],
            activity_executor=executor,
            # Caps parallel requests per queue, e.g. when many configs start at the same minute
            max_concurrent_activities=int(os.getenv("MAX_CONCURRENT_ACTIVITIES", "4")),
            # Workflows from crawlers/<id>/ cannot be re-imported by the sandbox (see workflows/base.py)
            **({} if entry.get("sandboxed", True) else {"workflow_runner": UnsandboxedWorkflowRunner()}),
        )
        for task_queue, entry in entries.items()
    ]

    print(f"🚀 Worker group '{group}': {', '.join(c.id for c in active)}")
    await asyncio.gather(*(w.run() for w in workers))


async def run_health_worker(address: str, namespace: str) -> None:
    """The health group runs no crawler: it only checks all outputs (mounted read-only) on its own schedule."""
    client = await Client.connect(address, namespace=namespace)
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
