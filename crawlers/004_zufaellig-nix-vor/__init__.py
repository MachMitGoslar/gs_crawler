from .activities import build_pages, load_suggestions
from .workflow import ZufaelligNixVorWorkflow

WORKFLOW = ZufaelligNixVorWorkflow
ACTIVITIES = [load_suggestions, build_pages]
