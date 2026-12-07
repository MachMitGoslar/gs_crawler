"""
Gatus monitoring of crawler runs: names and heartbeat intervals derived from crawlers.yaml.

Used by the worker (key to push to) and by scripts/generate-gatus.py (infra/gatus/config.yaml), so both always
agree on the key. Only needs croniter, no other worker code.
"""
from datetime import datetime, timedelta, timezone

# Group of crawlers whose category is missing in crawlers.yaml
FALLBACK_GROUP = "Sonstige"

# Gatus builds the key of an external endpoint as <group>_<name>, lowercased, with these characters replaced by '-'
GATUS_KEY_CHARS = " /_,.#+&"

# A run pushes at its end: allow for the schedule's jitter and a run up to RUN_TIMEOUT (runtime/scheduler.py)
HEARTBEAT_BUFFER = timedelta(minutes=90)
# Fixed start, so the generated config does not change with the day it is generated
_REFERENCE = datetime(2026, 1, 5, tzinfo=timezone.utc)
_HORIZON = timedelta(days=60)


def gatus_key(group: str, name: str) -> str:
    def clean(part: str) -> str:
        return "".join("-" if ch in GATUS_KEY_CHARS else ch for ch in part)
    key = f"{clean(group)}_{clean(name)}".lower()
    if not key.isascii():
        raise ValueError(f"Gatus-Schlüssel {key!r} enthält Nicht-ASCII-Zeichen, Push würde 404 liefern")
    return key


# Gatus v5.38 does not find an external endpoint whose key holds non-ASCII letters (push answers 404, encoded
# or not), so group names are written without umlauts
_ASCII = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


def crawler_group(category: str | None, categories: dict) -> str:
    """Gatus group of a crawler: the display name of its category in crawlers.yaml (categories.<key>.name)."""
    name = (categories.get(category or "") or {}).get("name") or FALLBACK_GROUP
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
