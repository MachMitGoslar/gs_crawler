#!/usr/bin/env python3
"""
Generate infra/gatus/config.yaml from crawlers.yaml.

Usage:
    python scripts/generate-gatus.py

For every enabled Temporal crawler (unless `monitor: false`), grouped by its category:
- "<id>": external endpoint the worker pushes each run to (worker/workflows/monitor.py); turns red on a failed
  run, or when no run arrived within the longest gap of the schedule plus a buffer
- "<id> · Ausgabe": Gatus fetches the crawler's main output from the public webserver
Plus the infrastructure (Temporal, Temporal UI, public webserver), mail alerts and the GS look of the status page
(infra/gatus/gs-theme.css). SMTP comes from the environment (GATUS_SMTP_*, see .env.example).
"""

import base64
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).parent.parent
REGISTRY_FILE = PROJECT_ROOT / "crawlers.yaml"
GATUS_DIR = PROJECT_ROOT / "infra" / "gatus"
OUTPUT = GATUS_DIR / "config.yaml"
THEME = GATUS_DIR / "gs-theme.css"

# Same key, group and interval rules as the worker
sys.path.insert(0, str(PROJECT_ROOT / "worker"))
from runtime.monitoring import crawler_group, go_duration, heartbeat_interval  # noqa: E402

INFRA_GROUP = "Infrastruktur"
OUTPUT_INTERVAL = "10m"

# A failed run is already final (Temporal gave up), so it alerts at once; polled checks wait for 3 misses
RUN_ALERT = {"type": "email", "failure-threshold": 1, "success-threshold": 1, "send-on-resolved": True,
             "description": "Crawler-Lauf fehlgeschlagen oder ausgeblieben"}
CHECK_ALERT = {"type": "email", "failure-threshold": 3, "success-threshold": 2, "send-on-resolved": True,
               "description": "Nicht erreichbar"}

# Mail settings from the environment, written as text: Gatus replaces ${...} before reading the YAML, so the
# port stays a number. Username and password are literal blocks, so quotes or backslashes in them neither
# break the YAML nor change the value. Without GATUS_SMTP_HOST Gatus cannot send; see docs/CONTRIBUTING.md.
ALERTING = """\
alerting:
  email:
    from: "${GATUS_SMTP_FROM}"
    username: |-
      ${GATUS_SMTP_USERNAME}
    password: |-
      ${GATUS_SMTP_PASSWORD}
    host: "${GATUS_SMTP_HOST}"
    port: ${GATUS_SMTP_PORT}
    to: "${GATUS_ALERT_TO}"
"""


class _Dumper(yaml.SafeDumper):
    """Multi-line strings (the theme CSS) as readable | blocks, no &anchors for the shared alert settings."""

    def ignore_aliases(self, data):
        return True


_Dumper.add_representer(str, lambda d, s: d.represent_scalar(
    "tag:yaml.org,2002:str", s, style="|" if "\n" in s else None))


def monitored(registry):
    return [
        c for c in registry["crawlers"]
        if c.get("runtime") == "temporal" and c.get("monitor", True) and c.get("enabled", True)
    ]


def main_output(crawler):
    """The first expected file that is the crawler's own data (not a copied UI kit file)."""
    files = [f for f in crawler.get("expected_files", []) if "/ui-kit/" not in f]
    return files[0] if files else None


def run_endpoint(crawler, group, token):
    crons = [e.strip() for e in str(crawler.get("schedule", "")).split(";") if e.strip()]
    if not crons:
        sys.exit(f"❌ {crawler['id']}: kein schedule (oder monitor: false)")
    return {
        "name": "GS-Crawler: "+crawler["id"],
        "group": group,
        # settings.monitoring.gatus_token; only used inside the Docker network
        "token": token,
        "heartbeat": {"interval": go_duration(heartbeat_interval(crons))},
        "alerts": [RUN_ALERT],
    }


def output_endpoint(crawler, group, base_url):
    path = main_output(crawler)
    if not path:
        return None
    return {
        "name": f"GS-Crawler: {crawler['id']} · Ausgabe",
        "group": group,
        "url": f"{base_url}/crawler/{path}",
        "interval": OUTPUT_INTERVAL,
        "conditions": ["[STATUS] == 200", "[RESPONSE_TIME] < 5000"],
        "alerts": [CHECK_ALERT],
    }


def infra_endpoints(base_url):
    return [
        {"name": "GS-Crawler: Temporal-Server", "group": INFRA_GROUP, "url": "tcp://temporal:7233", "interval": "1m",
         "conditions": ["[CONNECTED] == true"], "alerts": [CHECK_ALERT]},
        {"name": "GS-Crawler: Temporal-UI", "group": INFRA_GROUP, "url": "http://temporal-ui:8080", "interval": "5m",
         "conditions": ["[STATUS] == 200"], "alerts": [CHECK_ALERT]},
        {"name": "[DEV]Webserver", "group": INFRA_GROUP, "url": f"{base_url}/", "interval": "5m",
         "conditions": ["[STATUS] == 200", "[CERTIFICATE_EXPIRATION] > 168h"], "alerts": [CHECK_ALERT]},
		{"name": "Goslar.de", "group": "Websites", "url": "https://goslar.de", "interval": "5m",
         "conditions": ["[STATUS] == 200", "[CERTIFICATE_EXPIRATION] > 168h"], "alerts": [CHECK_ALERT]},
		{"name": "MachMit!Website", "group": "Websites", "url": "https://machmit.goslar.de", "interval": "5m",
         "conditions": ["[STATUS] == 200", "[CERTIFICATE_EXPIRATION] > 168h"], "alerts": [CHECK_ALERT]},
    ]


def data_uri(png: Path) -> str:
    # Gatus serves no own files, so the icons travel inside the config
    return "data:image/png;base64," + base64.b64encode(png.read_bytes()).decode()


def ui(base_url, theme_css):
    return {
        "title": "Crawler-Status | GS-App",
        "description": "Status der Crawler, die Inhalte für die GS-App sammeln",
        "header": "Crawler-Status",
        "login-subtitle": "Goslar App",
        "dashboard-heading": "Crawler-Status",
        "dashboard-subheading": "Jeder Lauf meldet sich hier; dazu prüft Gatus die veröffentlichten Ausgaben.",
        "link": base_url,
        "buttons": [
            {"name": "Ausgaben", "link": f"{base_url}/"},
            {"name": "GitHub", "link": "https://github.com/MachMitGoslar/gs_crawler"},
        ],
        # The crowned G of the Goslar App (design system: app icon only, never inside the page)
        "favicon": {
            "default": data_uri(GATUS_DIR / "favicon-180.png"),
            "size16x16": data_uri(GATUS_DIR / "favicon-16.png"),
            "size32x32": data_uri(GATUS_DIR / "favicon-32.png"),
        },
        "dark-mode": False,
        "default-sort-by": "group",
        "custom-css": theme_css,
    }


def generate(registry):
    settings = (registry.get("settings") or {}).get("monitoring") or {}
    categories = registry.get("categories") or {}
    for key in ("gatus_token", "public_base_url"):
        if not settings.get(key):
            sys.exit(f"❌ settings.monitoring.{key} fehlt in crawlers.yaml")
    token, base_url = settings["gatus_token"], settings["public_base_url"].rstrip("/")

    endpoints, external = infra_endpoints(base_url), []
    for crawler in monitored(registry):
        group = crawler_group(crawler.get("category"), categories)
        external.append(run_endpoint(crawler, group, token))
        if check := output_endpoint(crawler, group, base_url):
            endpoints.append(check)

    config = {
        "storage": {"type": "sqlite", "path": "/data/data.db"},
        "ui": ui(base_url, THEME.read_text(encoding="utf-8")),
        "endpoints": endpoints,
        "external-endpoints": external,
    }
    # Optional: settings.monitoring.announcements (timestamp, type, message), shown above the endpoints
    if settings.get("announcements"):
        config["announcements"] = settings["announcements"]

    header = (
        "# =============================================================================\n"
        "# Gatus: Crawler-Läufe (Push), veröffentlichte Ausgaben und Infrastruktur\n"
        "# GENERATED FILE - Do not edit directly!\n"
        "# Edit crawlers.yaml or infra/gatus/gs-theme.css and run: ./scripts/generate-all.sh\n"
        "# =============================================================================\n"
    )
    body = yaml.dump(config, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=120)
    return header + ALERTING + body, external, endpoints


def main():
    with open(REGISTRY_FILE, encoding="utf-8") as f:
        registry = yaml.safe_load(f)
    content, external, endpoints = generate(registry)
    OUTPUT.write_text(content, encoding="utf-8")
    print(f"  -> {OUTPUT.relative_to(PROJECT_ROOT)} written "
          f"({len(external)} Crawler-Läufe, {len(endpoints)} Checks)")


if __name__ == "__main__":
    main()
