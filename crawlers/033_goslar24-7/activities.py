"""Goslar 24/7: Webcam-Bilder stündlich sammeln (SQLite im Volume) und als Zeitraffer-GIF der letzten Tage zeigen."""
import os
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont
from temporalio import activity
from temporalio.exceptions import ApplicationError

from activities import Fetch, get, write_binary

CRAWLER_ID = "033_goslar24-7"
URLS = ["https://webcams.goslar.de/schuhhof.jpg", "https://webcams.goslar.de/marktplatz-gmg.jpg"]
TARGET_SIZE = (600, 400)
KEEP_DAYS = 7          # images older than this are deleted
GIF_DAYS = 6           # the GIF shows the last days
IMG_URL_PATH = "https://crawler.goslar.app/crawler/033_goslar24-7/"
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def db_path() -> str:
    # The media worker mounts the volume gs_033_data at /data; tests set DATA_ROOT to a temporary folder
    return os.path.join(os.getenv("DATA_ROOT", "/data"), "webcam_images.db")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.execute("""
        CREATE TABLE IF NOT EXISTS webcam_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT NOT NULL,
            image BLOB NOT NULL,
            created_at TIMESTAMP NOT NULL
        )
    """)
    return conn


def slugify_url(url: str) -> str:
    return url.split("/")[-1].replace(".jpg", "").replace("-", "_")


@activity.defn
def capture_webcams() -> int:
    """Store the current image of every webcam and delete old ones; a single broken webcam does not stop the others."""
    stored, errors = 0, []
    with connect() as conn:
        for url in URLS:
            try:
                img = Image.open(BytesIO(get(Fetch(url, timeout_seconds=10)).content)).convert("RGB").resize(TARGET_SIZE, Image.LANCZOS)
            except Exception as e:   # network or broken image
                errors.append(f"{url}: {e}")
                continue
            buffer = BytesIO()
            img.save(buffer, format="JPEG")
            conn.execute("INSERT INTO webcam_images (url, image, created_at) VALUES (?, ?, ?)", (url, buffer.getvalue(), datetime.now()))
            stored += 1
        deleted = conn.execute("DELETE FROM webcam_images WHERE datetime(created_at) < ?", (datetime.now() - timedelta(days=KEEP_DAYS),)).rowcount
    activity.logger.info(f"{stored} Bilder gespeichert, {deleted} alte gelöscht")
    if errors and not stored:
        raise ApplicationError("Keine Webcam erreichbar: " + "; ".join(errors), type="FetchFailed")
    for error in errors:
        activity.logger.warning(error)
    return stored


def add_timestamp_overlay(img: Image.Image, timestamp: datetime) -> Image.Image:
    """Date stamp in the lower right corner (as before: small and very transparent)."""
    draw = ImageDraw.Draw(img, "RGBA")
    text = timestamp.astimezone(ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y")
    try:
        font = ImageFont.truetype(FONT_PATH, 4)
    except OSError:
        font = ImageFont.load_default()
    bbox = font.getbbox(text)
    draw.text((img.width - (bbox[2] - bbox[0]) - 6, img.height - (bbox[3] - bbox[1]) - 6), text, fill=(255, 255, 255, 10), font=font)
    return img


@activity.defn
def render_webcam_gifs() -> dict:
    """One GIF per webcam from the stored images; returns the cards {filename: JSON} for the shared write step."""
    with connect() as conn:
        rows = conn.execute(f"""
            SELECT url, image, created_at FROM webcam_images
            WHERE datetime(created_at) >= datetime('now', '-{GIF_DAYS} days')
            ORDER BY url, created_at
        """).fetchall()

    images_by_url = defaultdict(list)
    for url, image_data, created_at in rows:
        img = Image.open(BytesIO(image_data)).convert("RGB")
        images_by_url[url].append(add_timestamp_overlay(img, datetime.fromisoformat(str(created_at))))
    if not images_by_url:
        raise ApplicationError("Keine Webcam-Bilder in der Datenbank", type="NoEntries")

    cards = {}
    now = datetime.now().strftime("%Y-%m-%dT%H:%M")
    for url, images in images_by_url.items():
        slug = slugify_url(url)
        gif_file = f"033_gif_{slug}.gif"
        buffer = BytesIO()
        images[0].save(buffer, format="GIF", save_all=True, append_images=images[1:], duration=1000, loop=0, optimize=True)
        write_binary(CRAWLER_ID, gif_file, buffer.getvalue())
        cards[f"033_gif_{slug}.json"] = {
            "title": f"Webcam {slug.replace('_', ' ').capitalize()}",
            "description": f"Webcam-Ansicht für {slug}",
            "image_url": f"{IMG_URL_PATH}{gif_file}",
            "call_to_action_url": "https://www.meingoslar.de/erleben-und-geniessen/webcams#h5189",
            "published_at": now,
        }
    return cards
