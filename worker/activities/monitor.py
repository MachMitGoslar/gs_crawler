"""Report a crawler run to Gatus (one external endpoint per crawler, infra/gatus/config.yaml)."""
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from temporalio import activity

from runtime.monitoring import URL_SAFE_KEY_CHARS

MAX_MESSAGE = 200   # ends up in the alert mail, keep it short


@dataclass(frozen=True)
class MonitorTarget:
    """Where a crawler reports to; built at worker start from crawlers.yaml."""
    gatus_key: str
    gatus_token: str


@dataclass
class StatusPush:
    crawler_id: str
    target: MonitorTarget
    up: bool
    msg: str
    duration_ms: int


def gatus_url() -> str:
    return os.getenv("GATUS_URL", "").strip()


@activity.defn
def push_status(push: StatusPush) -> bool:
    """Send the run's result to Gatus. Never raises: an unreachable Gatus must not turn a crawler red,
    and Gatus notices a missing heartbeat anyway. True if Gatus accepted the push."""
    query = {"success": "true" if push.up else "false", "duration": f"{push.duration_ms}ms"}
    if not push.up:
        query["error"] = push.msg[:MAX_MESSAGE]
    # Unencoded: Gatus does not decode the key (gatus_key only lets URL-safe characters through)
    key = urllib.parse.quote(push.target.gatus_key, safe=URL_SAFE_KEY_CHARS)
    url = f"{gatus_url().rstrip('/')}/api/v1/endpoints/{key}/external?{urllib.parse.urlencode(query)}"
    request = urllib.request.Request(url, method="POST", headers={"Authorization": f"Bearer {push.target.gatus_token}"})
    status = "up" if push.up else "down"
    try:
        with urllib.request.urlopen(request, timeout=10):
            pass
    except urllib.error.HTTPError as e:
        # 401 wrong token, 404 key not in infra/gatus/config.yaml (generate-all.sh not run?)
        activity.logger.warning(f"{push.crawler_id}: Gatus lehnt {status} ab ({e.code}): {e.read()[:200]!r}")
        return False
    except Exception as e:
        activity.logger.warning(f"{push.crawler_id}: Gatus nicht erreichbar ({status}): {e}")
        return False
    activity.logger.info(f"{push.crawler_id}: Gatus {status}")
    return True
