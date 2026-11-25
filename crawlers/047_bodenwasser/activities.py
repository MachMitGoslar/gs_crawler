"""Bodenwasser: Dürre-Karte des UFZ (pflanzenverfügbares Wasser) mit Goslar markiert."""
from io import BytesIO

from PIL import Image, ImageDraw, ImageSequence
from temporalio import activity

from activities import Fetch, get, write_binary

CRAWLER_ID = "047_bodenwasser"
GIF_URL = "https://files.ufz.de/~drought/PAW_0_25cm_daily_n14.gif"
GIF_FILE = "047_bodenwasser.gif"
CARD_FILE = "047_bodenwasser.json"
# The card shows a fixed teaser image; the marked GIF is published next to it
CARD = {
    "title": "Tagesaktueller Bodenwasserstand",
    "description": "Tagesaktueller Stand zum pflanzenverfügbaren Wasser im Boden.",
    "call_to_action_url": "https://www.ufz.de/index.php?de=37937",
    "image_url": "https://machmit.goslar.de/fileadmin/media-machmit/goslar-app/011-bodenwasser.gif",
}

GOSLAR_LAT, GOSLAR_LON = 51.9, 10.4
LAT_MIN, LAT_MAX = 47.0, 55.0    # map area of the GIF (Germany, roughly)
LON_MIN, LON_MAX = 5.0, 15.0
RADIUS, LINE_WIDTH = 50, 15


@activity.defn
def build_marked_gif() -> None:
    """Download the map, draw a circle around Goslar on every frame and write the GIF."""
    gif = Image.open(BytesIO(get(Fetch(GIF_URL, timeout_seconds=30)).content))
    width, height = gif.size
    x = int((GOSLAR_LON - LON_MIN) / (LON_MAX - LON_MIN) * width)
    y = int((LAT_MAX - GOSLAR_LAT) / (LAT_MAX - LAT_MIN) * height)

    frames = []
    for frame in ImageSequence.Iterator(gif):
        frame = frame.convert("RGB")
        ImageDraw.Draw(frame).ellipse((x - RADIUS, y - RADIUS, x + RADIUS, y + RADIUS), outline="black", width=LINE_WIDTH)
        frames.append(frame)
    buffer = BytesIO()
    frames[0].save(buffer, format="GIF", save_all=True, append_images=frames[1:], loop=0, duration=gif.info.get("duration", 500))
    write_binary(CRAWLER_ID, GIF_FILE, buffer.getvalue())
