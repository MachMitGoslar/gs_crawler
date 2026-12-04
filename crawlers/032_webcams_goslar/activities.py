"""Webcams Goslar: die aktuellen Bilder zweier Webcams als GIF."""
from io import BytesIO

from PIL import Image
from temporalio import activity

from activities import Fetch, get, write_binary

CRAWLER_ID = "032_webcams_goslar"
URLS = ["https://webcams.goslar.de/schuhhof.jpg", "https://webcams.goslar.de/marktplatz-gmg.jpg"]
TARGET_SIZE = (600, 400)
GIF_FILE = "032_webcams.gif"
CARD_FILE = "032_webcams_goslar.json"
CARD = {
    "title": "Webcams Goslar",
    "description": "Webcam Views aus Goslar",
    "image_url": f"https://crawler.goslar.app/crawler/032_webcams_goslar/{GIF_FILE}",
    "call_to_action_url": "https://www.meingoslar.de/erleben-und-geniessen/webcams#h5189",
}


@activity.defn
def build_webcam_gif() -> None:
    """Download, decode and resize the images and write the GIF in one step (images stay out of the history)."""
    images = []
    for url in URLS:
        content = get(Fetch(url, timeout_seconds=20)).content
        images.append(Image.open(BytesIO(content)).convert("RGB").resize(TARGET_SIZE, Image.LANCZOS))
    buffer = BytesIO()
    images[0].save(buffer, format="GIF", save_all=True, append_images=images[1:], duration=5000, loop=0, optimize=True)
    write_binary(CRAWLER_ID, GIF_FILE, buffer.getvalue())
