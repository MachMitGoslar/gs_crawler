from .activities import build_fleet_files
from .workflow import BusflotteWorkflow

WORKFLOW = BusflotteWorkflow
ACTIVITIES = [build_fleet_files]
