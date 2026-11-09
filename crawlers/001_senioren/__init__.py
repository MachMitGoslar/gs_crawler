from .activities import crawl_senioren, save_senioren
from .workflow import SeniorenCrawlerWorkflow

WORKFLOW = SeniorenCrawlerWorkflow
ACTIVITIES = [crawl_senioren, save_senioren]
