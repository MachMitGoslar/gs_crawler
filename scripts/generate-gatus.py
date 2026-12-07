#!/usr/bin/env python3
"""
Generate infra/gatus/config.yaml from crawlers.yaml.

Usage:
    python scripts/generate-gatus.py

Every enabled Temporal crawler (unless `monitor: false`) becomes an external endpoint in Gatus:
- group = worker group, name = crawler id (the worker pushes to the same key, worker/runtime/monitoring.py)
- heartbeat = longest gap between two scheduled runs plus a buffer, so a missing run turns it red
The worker reports up/down after every run (worker/workflows/monitor.py); Gatus polls nothing itself.
"""

import sys
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).parent.parent
REGISTRY_FILE = PROJECT_ROOT / "crawlers.yaml"
OUTPUT = PROJECT_ROOT / "infra" / "gatus" / "config.yaml"

# Same key and interval rules as the worker
sys.path.insert(0, str(PROJECT_ROOT / "worker"))
from runtime.monitoring import gatus_key, go_duration, heartbeat_interval  # noqa: E402


def monitored(registry):
    return [
        c for c in registry["crawlers"]
        if c.get("runtime") == "temporal" and c.get("monitor", True) and c.get("enabled", True)
    ]


def endpoint(crawler, token):
    crons = [e.strip() for e in str(crawler.get("schedule", "")).split(";") if e.strip()]
    if not crons:
        sys.exit(f"❌ {crawler['id']}: monitor: true ohne schedule (oder monitor: false)")
    if not crawler.get("worker"):
        sys.exit(f"❌ {crawler['id']}: monitor: true ohne worker (oder monitor: false)")
    return {
        "name": crawler["id"],
        "group": crawler["worker"],
        # settings.monitoring.gatus_token; only used inside the Docker network
        "token": token,
        "heartbeat": {"interval": go_duration(heartbeat_interval(crons))},
    }


def generate(registry):
    token = ((registry.get("settings") or {}).get("monitoring") or {}).get("gatus_token")
    if not token:
        sys.exit("❌ settings.monitoring.gatus_token fehlt in crawlers.yaml")
    config = {
        "storage": {"type": "sqlite", "path": "/data/data.db"},
        # Gatus needs at least one endpoint it checks itself; Temporal is the one every crawler depends on
        "endpoints": [{
            "name": "temporal",
            "group": "infrastruktur",
            "url": "tcp://temporal:7233",
            "interval": "1m",
            "conditions": ["[CONNECTED] == true"],
        }],
        "external-endpoints": [endpoint(c, token) for c in monitored(registry)],
    }
    header = (
        "# =============================================================================\n"
        "# Gatus: ein External Endpoint pro aktivem Temporal-Crawler (außer monitor: false)\n"
        "# GENERATED FILE - Do not edit directly!\n"
        "# Edit crawlers.yaml and run: ./scripts/generate-all.sh\n"
        "# =============================================================================\n"
    )
    return header + yaml.safe_dump(config, sort_keys=False, allow_unicode=True)


def main():
    with open(REGISTRY_FILE, encoding="utf-8") as f:
        registry = yaml.safe_load(f)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(generate(registry), encoding="utf-8")
    keys = [gatus_key(c["worker"], c["id"]) for c in monitored(registry)]
    print(f"  -> {OUTPUT.relative_to(PROJECT_ROOT)} written ({len(keys)} Endpoints: {', '.join(keys)})")


if __name__ == "__main__":
    main()
