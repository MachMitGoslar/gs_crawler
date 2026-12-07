from .activities import build_card, find_strongest_warning
from .workflow import NaturgefahrenWorkflow

WORKFLOW = NaturgefahrenWorkflow
ACTIVITIES = [find_strongest_warning, build_card]
