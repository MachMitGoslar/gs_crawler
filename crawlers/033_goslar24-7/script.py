import logging
import os
import time
from get_and_store_images import fetch_and_store_images, delete_old_images
from create_gif import create_gif_from_db_images

# define logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

def job():
    fetch_and_store_images()
    create_gif_from_db_images()
    delete_old_images()

logging.info("🕒 Initiale Ausführung")
job()

# Unter Temporal ist das ein einzelner Lauf, den Takt gibt der Schedule vor
if os.environ.get("RUN_ONCE"):
    raise SystemExit(0)

import schedule  # noqa: E402  (nur für den alten Dauerbetrieb im Container)

schedule.every().hour.at(":00").do(job)
logging.info("⏳ Warte auf nächste Ausführung ...")
while True:
    schedule.run_pending()
    time.sleep(60)
