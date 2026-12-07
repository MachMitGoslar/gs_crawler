"""Report a crawler run to the monitoring: Gatus (external endpoint) and/or Uptime Kuma (push monitor)."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from temporalio import activity

MAX_MESSAGE = 200   # ends up in notifications (mail, Telegram, ...), keep it short


@dataclass(frozen=True)
class MonitorTarget:
    """Where a crawler reports to; built at worker start from crawlers.yaml."""
    kuma_token: str | None = None
    gatus_key: str | None = None
    gatus_token: str | None = None


@dataclass
class StatusPush:
    crawler_id: str
    target: MonitorTarget
    up: bool
    msg: str
    duration_ms: int


def kuma_enabled() -> bool:
    return os.getenv("KUMA_LOGGING", "false").strip().lower() == "true"


def kuma_push_base() -> str:
    return os.getenv("KUMA_PUSH_BASE", "").strip()


def gatus_url() -> str:
    return os.getenv("GATUS_URL", "").strip()


def _request(crawler_id: str, system: str, request: urllib.request.Request) -> bytes | None:
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.read()
    except urllib.error.HTTPError as e:
        activity.logger.warning(f"{crawler_id}: {system} lehnt ab ({e.code}): {e.read()[:200]!r}")
    except Exception as e:
        activity.logger.warning(f"{crawler_id}: {system} nicht erreichbar: {e}")
    return None


def _push_kuma(push: StatusPush) -> bool:
    query = {"status": "up" if push.up else "down", "msg": push.msg[:MAX_MESSAGE], "ping": str(push.duration_ms)}
    url = f"{kuma_push_base().rstrip('/')}/{urllib.parse.quote(push.target.kuma_token)}?{urllib.parse.urlencode(query)}"
    body = _request(push.crawler_id, "Kuma", urllib.request.Request(url))
    if body is None:
        return False
    answer = json.loads(body or b"{}")
    if not answer.get("ok"):
        # Kuma answers {"ok": false} for a wrong token or a paused monitor
        activity.logger.warning(f"{push.crawler_id}: Kuma lehnt ab: {answer.get('msg')}")
        return False
    return True


def _push_gatus(push: StatusPush) -> bool:
    query = {"success": "true" if push.up else "false", "duration": f"{push.duration_ms}ms"}
    if not push.up:
        query["error"] = push.msg[:MAX_MESSAGE]
    url = f"{gatus_url().rstrip('/')}/api/v1/endpoints/{urllib.parse.quote(push.target.gatus_key)}/external?{urllib.parse.urlencode(query)}"
    request = urllib.request.Request(url, method="POST", headers={"Authorization": f"Bearer {push.target.gatus_token}"})
    return _request(push.crawler_id, "Gatus", request) is not None


@activity.defn
def push_status(push: StatusPush) -> bool:
    """Send the run's result to every configured system. Never raises: an unreachable monitoring must not turn
    a crawler red, and both systems notice a missing heartbeat anyway. True if every push was accepted."""
    results = {}
    if push.target.gatus_key and gatus_url():
        results["Gatus"] = _push_gatus(push)
    if push.target.kuma_token and kuma_enabled() and kuma_push_base():
        results["Kuma"] = _push_kuma(push)
    activity.logger.info(f"{push.crawler_id}: {'up' if push.up else 'down'} → "
                         + (", ".join(f"{k} {'ok' if v else 'FEHLER'}" for k, v in results.items()) or "kein Ziel"))
    return all(results.values())
