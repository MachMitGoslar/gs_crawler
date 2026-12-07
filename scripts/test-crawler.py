#!/usr/bin/env python3
"""
Run crawlers locally without Docker, through the same activities as the Temporal workers.

Usage:
    python scripts/test-crawler.py                    # List all crawlers
    python scripts/test-crawler.py 002_gz            # Test single crawler
    python scripts/test-crawler.py --all             # Test all crawlers
    python scripts/test-crawler.py --config          # Test only config-driven
    python scripts/test-crawler.py --custom          # Test only custom crawlers
    python scripts/test-crawler.py --category news   # Test by category
"""

import argparse
import os
import sys
import subprocess
import json
from pathlib import Path
from datetime import datetime

# Add colors for output
class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    RESET = '\033[0m'
    BOLD = '\033[1m'

try:
    import yaml
except ImportError:
    print("PyYAML not installed. Run: pip3 install pyyaml")
    sys.exit(1)

SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
REGISTRY_FILE = PROJECT_ROOT / "crawlers.yaml"
TEST_OUTPUT_DIR = PROJECT_ROOT / "test_output"


def load_registry():
    """Load the crawler registry."""
    with open(REGISTRY_FILE, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


WORKER_DIR = PROJECT_ROOT / "worker"
WORKER_VENV = WORKER_DIR / ".venv-test"

# Runs one crawler as in the worker (workflows on a local Temporal test server): same code, environment,
# secret handling and output checks as in production.
RUN_ACTIVITIES = """
import asyncio, sys, uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from temporalio.testing import ActivityEnvironment, WorkflowEnvironment
from temporalio.client import WorkflowFailureError
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.worker import Worker
from runtime.registry import load_registry
from workflows import WORKFLOW_RUNNER, Kind, kind, scheduled_run
crawler = next(c for c in load_registry() if c.id == sys.argv[1])
run, env = scheduled_run(crawler), ActivityEnvironment()

async def run_workflow():
    # Workflows (config crawlers and own ones) run for real, in Temporal's sandbox, on a local test server
    entry = run["entry"]
    async with await WorkflowEnvironment.start_time_skipping(data_converter=pydantic_data_converter) as wf_env:
        async with Worker(wf_env.client, task_queue="test", workflows=[entry["workflow_class"]],
                          activities=entry["activities"], activity_executor=ThreadPoolExecutor(4),
                          workflow_runner=WORKFLOW_RUNNER):
            return await wf_env.client.execute_workflow(entry["workflow_class"].run, *run["args"],
                                                        id=f"test-{uuid.uuid4()}", task_queue="test",
                                                        execution_timeout=timedelta(minutes=5))

if kind(crawler) in (Kind.CONFIG, Kind.WORKFLOW):
    try:
        print("Ergebnis:", asyncio.run(run_workflow()))
    except WorkflowFailureError as e:
        # The innermost cause is the ApplicationError of the activity (type and message)
        cause = e
        while getattr(cause, "cause", None) is not None:
            cause = cause.cause
        sys.exit(str(cause))
else:
    env.run(run["entry"]["activities"][0], *run["args"])
"""


def get_worker_python():
    """venv with the worker requirements (base and media), shared by all crawler tests."""
    python_path = WORKER_VENV / "bin" / "python"
    if not python_path.exists():
        print(f"{Colors.YELLOW}Creating venv for the worker code...{Colors.RESET}")
        subprocess.run([sys.executable, "-m", "venv", str(WORKER_VENV)], check=True)
        for requirements in ("requirements.txt", "requirements-media.txt"):
            subprocess.run([str(python_path), "-m", "pip", "install", "-q", "-r",
                            str(WORKER_DIR / requirements)], check=True)
    return python_path


def test_crawler(crawler):
    """Run a crawler once through the worker's activities and check its output."""
    crawler_id = crawler['id']
    if crawler.get('runtime') != 'temporal':
        return None, "Dienst ausserhalb von Temporal, kein Crawler-Lauf (skip)"
    TEST_OUTPUT_DIR.mkdir(exist_ok=True)
    (TEST_OUTPUT_DIR / crawler_id).mkdir(exist_ok=True)
    (TEST_OUTPUT_DIR / "_data").mkdir(exist_ok=True)
    env = os.environ.copy()
    env.update({
        "REGISTRY_FILE": str(REGISTRY_FILE),
        "CRAWLERS_ROOT": str(PROJECT_ROOT / "crawlers"),
        "OUTPUT_ROOT": str(TEST_OUTPUT_DIR),
        "OUTPUT_DIR": str(TEST_OUTPUT_DIR),          # generic engine: writes OUTPUT_DIR/<id>/
        "DATA_ROOT": str(TEST_OUTPUT_DIR / "_data"),
        "UI_KIT_DIR": str(WORKER_DIR / "ui-kit"),
        "SCRIPT_PYTHONPATH": str(WORKER_DIR / "lib"),
    })
    started = datetime.now().timestamp()
    try:
        result = subprocess.run(
            [str(get_worker_python()), "-c", RUN_ACTIVITIES, crawler_id],
            cwd=str(WORKER_DIR), env=env, capture_output=True, text=True, timeout=600,
        )
    except subprocess.TimeoutExpired:
        return False, "Timeout after 600 seconds"

    if result.returncode != 0:
        # The last line holds the ApplicationError of the activity (secrets already redacted)
        lines = (result.stderr or result.stdout).strip().splitlines()
        return False, lines[-1] if lines else f"exit code {result.returncode}"
    stale = [f for f in crawler.get('expected_files', [])
             if not (TEST_OUTPUT_DIR / f).exists() or (TEST_OUTPUT_DIR / f).stat().st_mtime < started]
    if stale:
        return False, f"Nicht geschrieben: {', '.join(stale)}"
    return True, "Success"


def list_crawlers(registry):
    """List all available crawlers."""
    crawlers = registry['crawlers']
    categories = registry['categories']

    print(f"\n{Colors.BOLD}Available Crawlers ({len(crawlers)} total){Colors.RESET}\n")

    # Group by category
    by_category = {}
    for crawler in crawlers:
        cat = crawler['category']
        if cat not in by_category:
            by_category[cat] = []
        by_category[cat].append(crawler)

    for cat_id, cat_info in categories.items():
        cat_crawlers = by_category.get(cat_id, [])
        if not cat_crawlers:
            continue

        print(f"{Colors.BLUE}{cat_info['name']}{Colors.RESET}")
        for crawler in cat_crawlers:
            impl = crawler.get('implementation', 'unknown')
            impl_badge = f"[config]" if impl == 'config' else f"[custom]"
            print(f"  {crawler['id']:30} {impl_badge:10} {crawler['name']}")
        print()


def run_tests(crawlers, registry, test_config=True, test_custom=True):
    """Run tests for the specified crawlers."""
    TEST_OUTPUT_DIR.mkdir(exist_ok=True)

    results = {
        'passed': [],
        'failed': [],
        'skipped': []
    }

    print(f"\n{Colors.BOLD}Testing {len(crawlers)} crawler(s){Colors.RESET}\n")

    for crawler in crawlers:
        crawler_id = crawler['id']
        impl = crawler.get('implementation', 'custom')

        print(f"{Colors.BOLD}Testing: {crawler_id}{Colors.RESET} ({crawler['name']})")

        if not crawler.get('enabled', True):
            reason = crawler.get('disabled_reason', 'enabled: false')
            results['skipped'].append((crawler_id, f"Disabled: {reason}"))
            print(f"  {Colors.YELLOW}SKIPPED{Colors.RESET}: disabled ({reason})\n")
            continue

        if (impl == 'config' and test_config) or (impl == 'custom' and test_custom):
            success, message = test_crawler(crawler)
        else:
            results['skipped'].append((crawler_id, "Filtered out"))
            print(f"  {Colors.YELLOW}SKIPPED{Colors.RESET}: Filtered out\n")
            continue

        if success is None:
            results['skipped'].append((crawler_id, message))
            print(f"  {Colors.YELLOW}SKIPPED{Colors.RESET}: {message}\n")
        elif success:
            results['passed'].append(crawler_id)
            print(f"  {Colors.GREEN}PASSED{Colors.RESET}\n")
        else:
            results['failed'].append((crawler_id, message))
            print(f"  {Colors.RED}FAILED{Colors.RESET}: {message[:200]}\n")

    return results


def print_summary(results):
    """Print test summary."""
    print(f"\n{Colors.BOLD}{'='*60}{Colors.RESET}")
    print(f"{Colors.BOLD}Test Summary{Colors.RESET}")
    print(f"{'='*60}")

    print(f"{Colors.GREEN}Passed:{Colors.RESET}  {len(results['passed'])}")
    print(f"{Colors.RED}Failed:{Colors.RESET}  {len(results['failed'])}")
    print(f"{Colors.YELLOW}Skipped:{Colors.RESET} {len(results['skipped'])}")

    if results['failed']:
        print(f"\n{Colors.RED}Failed crawlers:{Colors.RESET}")
        for crawler_id, error in results['failed']:
            print(f"  - {crawler_id}")

    if results['skipped']:
        print(f"\n{Colors.YELLOW}Skipped crawlers:{Colors.RESET}")
        for crawler_id, reason in results['skipped']:
            print(f"  - {crawler_id}: {reason}")

    print()
    return len(results['failed']) == 0


def main():
    parser = argparse.ArgumentParser(description='Test crawlers locally')
    parser.add_argument('crawler_id', nargs='?', help='Specific crawler ID to test')
    parser.add_argument('--all', '-a', action='store_true', help='Test all crawlers')
    parser.add_argument('--config', '-c', action='store_true', help='Test only config-driven crawlers')
    parser.add_argument('--custom', '-u', action='store_true', help='Test only custom crawlers')
    parser.add_argument('--category', '-t', help='Test crawlers in specific category')
    parser.add_argument('--list', '-l', action='store_true', help='List available crawlers')

    args = parser.parse_args()

    registry = load_registry()
    crawlers = registry['crawlers']

    # List mode
    if args.list or (not args.crawler_id and not args.all and not args.config
                     and not args.custom and not args.category):
        list_crawlers(registry)
        return

    # Filter crawlers
    test_crawlers = crawlers

    if args.crawler_id:
        test_crawlers = [c for c in crawlers if c['id'] == args.crawler_id]
        if not test_crawlers:
            print(f"Crawler not found: {args.crawler_id}")
            list_crawlers(registry)
            sys.exit(1)

    if args.category:
        test_crawlers = [c for c in test_crawlers if c['category'] == args.category]

    if args.config:
        test_crawlers = [c for c in test_crawlers if c.get('implementation') == 'config']

    if args.custom:
        test_crawlers = [c for c in test_crawlers if c.get('implementation') == 'custom']

    # Determine what to test
    test_config = not args.custom
    test_custom = not args.config

    # Run tests
    results = run_tests(test_crawlers, registry, test_config, test_custom)

    # Print summary
    success = print_summary(results)

    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
