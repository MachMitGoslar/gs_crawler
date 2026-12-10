"""
Gatus monitoring of crawler runs: names and heartbeat intervals derived from crawlers.yaml.

Used by the worker (key to push to) and by scripts/generate-gatus.py (infra/gatus/configs/crawler.yaml), so
both always agree on the key. Gatus finds a push only by that key, which it derives from group and name: any
name or group changed in the generated file by hand, and not in crawlers.yaml, makes every push answer 404.
Only needs croniter, no other worker code.
"""
from datetime import datetime, timedelta, timezone

# Group of crawlers whose category is missing in crawlers.yaml
FALLBACK_GROUP = "Sonstige"

# Gatus builds the key of an external endpoint as <group>_<name>, trimmed, lowercased, with these characters
# replaced by '-' (config/key/key.go)
GATUS_KEY_CHARS = " /_,.#+&"
# Gatus compares the key in the push URL without decoding it, so the key goes into the URL as it is and may
# only hold characters allowed there unencoded (RFC 3986 pchar)
URL_SAFE_KEY_CHARS = "!$'()*+,;=:@~"
_URL_SAFE = set("abcdefghijklmnopqrstuvwxyz0123456789-_.") | set(URL_SAFE_KEY_CHARS)

# A run pushes at its end: allow for the schedule's jitter and a run up to RUN_TIMEOUT (runtime/scheduler.py)
HEARTBEAT_BUFFER = timedelta(minutes=90)
# Fixed start, so the generated config does not change with the day it is generated
_REFERENCE = datetime(2026, 1, 5, tzinfo=timezone.utc)
_HORIZON = timedelta(days=60)


def gatus_key(group: str, name: str) -> str:
    def clean(part: str) -> str:
        return "".join("-" if ch in GATUS_KEY_CHARS else ch for ch in part.strip().lower())
    key = f"{clean(group)}_{clean(name)}"
    if bad := sorted(set(key) - _URL_SAFE):
        raise ValueError(f"Gatus-Schlüssel {key!r} enthält {''.join(bad)!r}, Push würde 404 liefern")
    return key


def run_name(crawler_id: str, settings: dict) -> str:
    """Gatus name of a crawler's run endpoint: settings.monitoring.name_prefix + crawler id."""
    return f"{settings.get('name_prefix') or ''}{crawler_id}"


# Gatus v5.38 does not find an external endpoint whose key holds non-ASCII letters (push answers 404, encoded
# or not), so group names are written without umlauts
_ASCII = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


def crawler_group(category: str | None, categories: dict) -> str:
    """Gatus group of a crawler: categories.<key>.monitor_group in crawlers.yaml, else the category's name."""
    entry = categories.get(category or "") or {}
    name = entry.get("monitor_group") or entry.get("name") or FALLBACK_GROUP
    return name.translate(_ASCII)


def heartbeat_interval(cron_expressions: list[str]) -> timedelta:
    """Longest gap between two scheduled runs (all expressions together, UTC) plus HEARTBEAT_BUFFER."""
    from croniter import croniter

    runs: set[datetime] = set()
    for expression in cron_expressions:
        it = croniter(expression, _REFERENCE)
        while (run := it.get_next(datetime)) < _REFERENCE + _HORIZON:
            runs.add(run)
    ordered = sorted(runs)
    if len(ordered) < 2:
        raise ValueError(f"Schedule {cron_expressions} läuft seltener als alle {_HORIZON.days} Tage")
    return max(b - a for a, b in zip(ordered, ordered[1:])) + HEARTBEAT_BUFFER


def go_duration(value: timedelta) -> str:
    """timedelta as Go duration (25h30m), the format Gatus reads."""
    minutes = int(value.total_seconds() // 60)
    hours, minutes = divmod(minutes, 60)
    return (f"{hours}h" if hours else "") + (f"{minutes}m" if minutes or not hours else "")
