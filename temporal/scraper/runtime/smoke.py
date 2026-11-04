# runtime/smoke.py
"""
Smoke test for CI: after `compose up` every new schedule triggers its crawler once (run_on_start).
Waits until each active Temporal crawler has a finished run and fails if one of them did not succeed.

    docker compose -f compose.temporal.yaml exec -T health_worker python -m runtime.smoke
"""
import asyncio
import os
import sys
import time

from temporalio.client import Client

from runtime.registry import load_registry

TIMEOUT_SECONDS = int(os.getenv("SMOKE_TIMEOUT", "900"))


async def main() -> int:
    host = os.getenv("TEMPORAL_HOST", "localhost")
    address = host if ":" in host else f"{host}:{os.getenv('TEMPORAL_PORT', '7233')}"
    client = await Client.connect(address, namespace=os.getenv("TEMPORAL_NAMESPACE", "default"))
    crawlers = [c for c in load_registry() if c.temporal and c.enabled]

    started = time.time()
    finished = {}
    while time.time() - started < TIMEOUT_SECONDS and len(finished) < len(crawlers):
        for crawler in crawlers:
            if crawler.id in finished:
                continue
            async for run in client.list_workflows(f'WorkflowId STARTS_WITH "{crawler.id}-scheduled-run" AND ExecutionStatus != "Running"'):
                finished[crawler.id] = run
                break
        await asyncio.sleep(10)

    failed = 0
    for crawler in crawlers:
        run = finished.get(crawler.id)
        if run is None:
            print(f"❌ {crawler.id:32} kein abgeschlossener Lauf nach {TIMEOUT_SECONDS}s")
            failed += 1
        elif run.status.name != "COMPLETED":
            try:
                await client.get_workflow_handle(run.id, run_id=run.run_id).result()
            except Exception as e:
                cause = getattr(e, "cause", None)
                cause = getattr(cause, "cause", None) or cause or e
                print(f"❌ {crawler.id:32} {run.status.name}: {str(cause)[:300]}")
            failed += 1
        else:
            print(f"✅ {crawler.id:32} {(run.close_time - run.start_time).total_seconds():.0f}s")
    print(f"\n{len(crawlers) - failed}/{len(crawlers)} Crawler erfolgreich")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
