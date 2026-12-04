from .activities import build_market, build_unavailable, fetch_market
from .workflow import WochenmarktWorkflow

WORKFLOW = WochenmarktWorkflow
ACTIVITIES = [fetch_market, build_market, build_unavailable]
