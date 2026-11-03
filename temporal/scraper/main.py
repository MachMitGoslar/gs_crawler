# main.py
import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging
import os
import sys
from temporalio.client import Client
from temporalio.worker import Worker

from crawlers import CRAWLERS
from runtime.registry import load_registry
from runtime.scheduler import ensure_schedule, remove_stale_schedules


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

    registry = load_registry()
    mine = [c for c in registry if c.temporal and c.worker == group]
    missing = [c.id for c in mine if c.id not in CRAWLERS]
    if missing:
        sys.exit(f"Kein Temporal-Code für {', '.join(missing)} (crawlers/__init__.py)")
    active = [c for c in mine if c.enabled]
    if not active:
        sys.exit(f"Keine aktiven Crawler in Gruppe '{group}'")

    logging.info(f"Connecting to temporal instance at {address}")
    client = await Client.connect(address, namespace=namespace)

    # Schedules follow crawlers.yaml on every start: create, update, pause/resume, delete
    await remove_stale_schedules(client, registry)
    for crawler in mine:
        await ensure_schedule(client, crawler, CRAWLERS[crawler.id]["workflow_class"])

    # Activities are sync (requests); run them in threads so the event loop is never blocked
    executor = ThreadPoolExecutor(max_workers=int(os.getenv("ACTIVITY_THREADS", "16")))

    # One Worker per crawler task queue, all inside this group's process
    workers = [
        Worker(
            client,
            task_queue=crawler.task_queue,
            workflows=[CRAWLERS[crawler.id]["workflow_class"]],
            activities=CRAWLERS[crawler.id]["activities"],
            activity_executor=executor,
        )
        for crawler in active
    ]

    print(f"🚀 Worker group '{group}': {', '.join(c.id for c in active)}")
    await asyncio.gather(*(w.run() for w in workers))


if __name__ == "__main__":
    asyncio.run(main())
