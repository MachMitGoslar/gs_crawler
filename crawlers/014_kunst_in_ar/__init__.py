from .activities import crawl_artist, crawl_artists, save_artist
from .workflow import KunstInArrawlerWorkflow

WORKFLOW = KunstInArrawlerWorkflow
ACTIVITIES = [crawl_artists, crawl_artist, save_artist]
