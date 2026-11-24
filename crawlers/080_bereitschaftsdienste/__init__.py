from .activities import build_pages, current_dentist_service, current_doctor_practice, current_pharmacy
from .workflow import BereitschaftsdiensteWorkflow

WORKFLOW = BereitschaftsdiensteWorkflow
ACTIVITIES = [current_pharmacy, current_doctor_practice, current_dentist_service, build_pages]
