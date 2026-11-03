# main.py
import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging
import os
from temporalio.client import Client
from temporalio.worker import Worker

from crawlers import CRAWLERS
from runtime.scheduler import ensure_schedules


def temporal_address() -> str:
    host = os.getenv("TEMPORAL_HOST", "localhost")
    if ":" not in host:
        host = f"{host}:{os.getenv('TEMPORAL_PORT', '7233')}"
    return host


async def main() -> None:
    address = temporal_address()
    namespace = os.getenv("TEMPORAL_NAMESPACE", "default")
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))

    # Optional: restrict this process to some task queues (comma separated) to scale workers apart
    only_queues = {q.strip() for q in os.getenv("TASK_QUEUES", "").split(",") if q.strip()}
    crawlers = [
        c for c in CRAWLERS
        if not only_queues or c["config"]["task_queue"] in only_queues
    ]

    logging.info(f"Connecting to temporal instance at {address}")
    client = await Client.connect(address, namespace=namespace)

    # Ensure schedules exist (safe on every restart)
    await ensure_schedules(client, crawlers)

    # Activities are sync (requests); run them in threads so the event loop is never blocked
    executor = ThreadPoolExecutor(max_workers=int(os.getenv("ACTIVITY_THREADS", "16")))

    # One Worker per task queue, all inside a single process
    workers = [
        Worker(
            client,
            task_queue=crawler["config"]["task_queue"],
            workflows=[crawler["workflow_class"]],
            activities=crawler["activities"],
            activity_executor=executor,
        )
        for crawler in crawlers
    ]

    print(f"🚀 Starting {len(workers)} worker(s) for {len(crawlers)} crawler(s)")
    await asyncio.gather(*(w.run() for w in workers))


if __name__ == "__main__":
    asyncio.run(main())
