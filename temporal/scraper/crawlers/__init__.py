from crawlers.seniorenzeitung import (
    SeniorenCrawlerWorkflow,
    save_senioren as senioren_save_senioren,
    crawl_senioren as senioren_crawl_senioren,
)
from crawlers.kunst_in_ar import (
    KunstInArrawlerWorkflow,
    crawl_artists as kunst_in_ar_crawl_artists,
    crawl_artist as kunst_in_ar_crawl_artist,
    save_artist as kunst_in_ar_save_artist,
)
from crawlers.base import CrawlerEntry

# Temporal code per crawler, keyed by its id in crawlers.yaml
CRAWLERS: dict[str, CrawlerEntry] = {
    "001_senioren": {
        "workflow_class": SeniorenCrawlerWorkflow,
        "activities": [senioren_save_senioren, senioren_crawl_senioren],
    },
    "014_kunst_in_ar": {
        "workflow_class": KunstInArrawlerWorkflow,
        "activities": [kunst_in_ar_crawl_artists, kunst_in_ar_crawl_artist, kunst_in_ar_save_artist],
    },
}
