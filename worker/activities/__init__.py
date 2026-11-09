"""
Reusable activities for crawler workflows: fetch, write, clean up, publish assets, check.

A crawler workflow is fetch → parse (crawler-specific activity) → write → check; see workflows/steps.py
for the helpers that call these activities with sensible timeouts and retries.
"""
from .http import Fetch, fetch_json, fetch_text, get
from .output import Assets, Check, Cleanup, Outputs, check_outputs, cleanup_outputs, publish_assets, write_outputs

# Registered on every worker queue that runs an own workflow (crawlers/<id>/workflow.py)
SHARED_ACTIVITIES = [fetch_text, fetch_json, write_outputs, cleanup_outputs, publish_assets, check_outputs]

__all__ = [
    "Assets", "Check", "Cleanup", "Fetch", "Outputs", "SHARED_ACTIVITIES",
    "check_outputs", "cleanup_outputs", "fetch_json", "fetch_text", "get", "publish_assets", "write_outputs",
]
