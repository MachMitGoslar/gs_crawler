"""1. Freitag Goslar: ein Programmpunkt mit Bild vom nächsten Termin, sonst ein Standard-Eintrag."""
import random
from datetime import datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from temporalio import activity

URL = "https://insides.goslar-app.de/1-freitag-goslar"
CALL_TO_ACTION_URL = "https://www.meingoslar.de/erleben-und-geniessen/erster-freitag"
CARD_FILE = "027-erster-freitag.json"

# Termine pflegt die Stadt nicht maschinenlesbar; ohne zukünftigen Termin erscheint der Standard-Eintrag
TERMINE = ["2025-06-06T18:00", "2025-07-04T18:00", "2025-08-01T18:00", "2025-09-05T18:00", "2025-10-10T18:00", "2025-11-07T18:00"]

DEFAULT_CARD = {
    "title": "1. Freitag Goslar",
    "image_url": "https://www.meingoslar.de/fileadmin/_processed_/7/5/csm_csm_20250404_abendshopping_bettgefluester_032__img_9909__e099172733_e9af754d10.jpg",
    "description": "Der 1. Freitag in Goslar bietet Kunst, Kultur und Shopping bis in die Abendstunden.",
    "call_to_action_url": CALL_TO_ACTION_URL,
}


def default_card(reason: str) -> dict:
    activity.logger.info(f"{reason} Standard-Eintrag.")
    return DEFAULT_CARD | {"published_at": datetime.now().strftime("%d.%m.%Y %H:%M:%S")}


@activity.defn
def build_card(html: str | None) -> dict:
    """html: the insides page, None if it was unreachable."""
    jetzt = datetime.now()
    zukuenftige = [t for t in (datetime.strptime(t, "%Y-%m-%dT%H:%M") for t in TERMINE) if t > jetzt]
    if not zukuenftige:
        return default_card("Keine zukünftigen Termine.")
    naechster = min(zukuenftige)
    if not html:
        return default_card("Seite nicht erreichbar.")

    soup = BeautifulSoup(html, "html.parser")
    start_div = soup.find("div", id="1-freitag-goslar")
    if not start_div:
        return default_card("Start-Div '1-freitag-goslar' nicht gefunden.")

    eintraege = []
    current_div = start_div.find_next("div", class_="block_textimage")
    while current_div:
        img_tag = current_div.find("img")
        image_url = urljoin(URL, img_tag["src"]) if img_tag and img_tag.get("src") else None
        beschreibung_tag = current_div.find_next("p")
        beschreibung = beschreibung_tag.get_text(strip=True) if beschreibung_tag else None
        if image_url and beschreibung:
            eintraege.append({
                "title": "1. Freitag Goslar",
                "image_url": image_url,
                "description": beschreibung,
                "call_to_action_url": CALL_TO_ACTION_URL,
                "published_at": naechster.strftime("%Y-%m-%d %H:%M"),
            })
        current_div = current_div.find_next("div", class_="block_textimage")

    return random.choice(eintraege) if eintraege else default_card("Keine passenden Einträge.")
