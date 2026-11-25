"""Harzer Panorama: Titelbild und Link der aktuellen E-Paper-Ausgabe."""
from datetime import datetime

from bs4 import BeautifulSoup
from temporalio import activity
from temporalio.exceptions import ApplicationError

URL = "https://www.panorama-am-sonntag.de/"
CARD_FILE = "040_hp.json"
FALLBACK_IMAGE = "https://machmit.goslar.de/fileadmin/media-machmit/goslar-app/leider_keine_bild_720x720.png"


@activity.defn
def build_card(html: str) -> dict:
    epaper_div = BeautifulSoup(html, "html.parser").find("div", class_="epaper")
    link_tag = epaper_div.find("a", href=True) if epaper_div else None
    if not link_tag:
        # Previously only a log line and a green run; the page changed
        raise ApplicationError("Kein E-Paper-Link auf der Panorama-Seite", type="NoEntries")
    img_tag = link_tag.find("img")
    image_url = f"https://www.panorama-am-sonntag.de/{img_tag['src']}" if img_tag and img_tag.has_attr("src") else None
    return {
        "title": "Harzer Panorama",
        "description": "Aktuelle Ausgabe des Harzer Panorama",
        "image_url": image_url or FALLBACK_IMAGE,
        "call_to_action_url": link_tag["href"],
        "published_at": datetime.now().strftime("%Y-%m-%dT%H:%M"),
    }
