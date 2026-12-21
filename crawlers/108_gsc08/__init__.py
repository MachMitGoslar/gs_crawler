from .activities import build_gsc08, load_news, load_squad, parse_matches
from .workflow import Gsc08Workflow

WORKFLOW = Gsc08Workflow
ACTIVITIES = [parse_matches, load_squad, load_news, build_gsc08]
