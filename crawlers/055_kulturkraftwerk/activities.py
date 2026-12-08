"""Kulturkraftwerk HarzEnergie Goslar: ein zufälliges Event aus dem Spielplan als Card, dazu ein Index aus
Spielplan und Infoseiten (Verein, Fördermitgliedschaft, Kleinkunsttage, …), alle Links direkt auf die Website."""
import random
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from temporalio import activity
from temporalio.exceptions import ApplicationError

from activities import Outputs

CRAWLER_ID = "055_kulturkraftwerk"
CARD_FILE = "055_kulturkraftwerk.json"
ALLE_FILE = "055_kulturkraftwerk_alle.json"
BASE_URL = f"https://crawler.goslar.app/crawler/{CRAWLER_ID}"

SITE_URL = "https://www.kulturkraftwerk-harzenergie.de"
# Der Spielplan ist eine WordPress-Seite mit einem Akkordeon (Salient-Theme, div.toggle) pro Veranstaltung,
# es gibt weder Event-Plugin noch API. Die Toggle-IDs ändern sich bei jedem Aufruf, deshalb kein Deep Link.
SPIELPLAN_URL = f"{SITE_URL}/spielplan-kulturkraftwerk/"

LOCAL_TIMEZONE = ZoneInfo("Europe/Berlin")
TEASER_MAX_LENGTH = 240
CARD_TITLE = "Kulturkraftwerk HarzEnergie"

_IMG = "https://i0.wp.com/www.kulturkraftwerk-harzenergie.de/wp-content/uploads"
DEFAULT_IMAGE = f"{_IMG}/2026/10/Slider_06.webp?fit=1024%2C614&ssl=1"

# Infoseiten der Website: feste Kacheln, die Texte ändern sich kaum (Index ohne Detail, Link raus)
INFO_PAGES = [
    {
        "id": "gutscheine",
        "title": "Tickets & Gutscheine",
        "description": "Karten gibt es über Reservix und an der Tourist-Info Goslar (05321-78060). "
                       "Gutscheine im Wert von 15 € oder 20 € sind ein schönes Geschenk.",
        "image_url": f"{_IMG}/2026/10/Slider_03.webp?fit=1024%2C614&ssl=1",
        "call_to_action_url": f"{SITE_URL}/spielplan/#gutscheine",
    },
    {
        "id": "kleinkunsttage",
        "title": "Goslarer Tage der Kleinkunst",
        "description": "Das älteste Kleinkunstfestival Deutschlands: Kabarett, Comedy, Musik und Theater "
                       "an zehn Tagen im Kulturkraftwerk.",
        "image_url": f"{_IMG}/2025/03/Nulli-und-Priese-Beet-1-scaled.jpg?fit=2560%2C1702&ssl=1",
        "call_to_action_url": f"{SITE_URL}/goslarer-tage-der-kleinkunst/",
    },
    {
        "id": "kulturkraftwerk",
        "title": "Das Kulturkraftwerk",
        "description": "Früher unter Strom, heute elektrisierend: Im ehemaligen Kraftwerk von 1910 gibt es "
                       "Kleinkunst, Kabarett, Comedy, Musik und Familienprogramm.",
        "image_url": DEFAULT_IMAGE,
        "call_to_action_url": f"{SITE_URL}/kulturkraftwerk-goslar/#allgemeines",
    },
    {
        "id": "verein",
        "title": "Der Verein",
        "description": "Der Förderkreis Goslarer Kleinkunsttage e. V. organisiert ehrenamtlich das "
                       "Kulturkraftwerk und die Tage der Kleinkunst.",
        "image_url": f"{_IMG}/2026/10/Slider_04.webp?fit=1024%2C615&ssl=1",
        "call_to_action_url": f"{SITE_URL}/kulturkraftwerk-goslar/#verein",
    },
    {
        "id": "foerdermitgliedschaft",
        "title": "Fördermitglied werden",
        "description": "Kultur braucht Förderer: Mit einer Fördermitgliedschaft unterstützen Sie das "
                       "Kulturkraftwerk, ohne dem Verein beitreten zu müssen.",
        "image_url": f"{_IMG}/2026/10/Slider_02.webp?fit=1024%2C614&ssl=1",
        "call_to_action_url": f"{SITE_URL}/kulturkraftwerk-goslar/#mitgliedschaft",
    },
    {
        "id": "historie",
        "title": "Die Historie",
        "description": "Vom Gleichstromkraftwerk der Stadt Goslar zur Kleinkunstbühne: die Geschichte des "
                       "Gebäudes und der Kleinkunsttage seit 1980.",
        "image_url": f"{_IMG}/2026/10/Slider_08.webp?fit=1024%2C614&ssl=1",
        "call_to_action_url": f"{SITE_URL}/kulturkraftwerk-goslar/#historie",
    },
    {
        "id": "kontakt",
        "title": "Anfahrt + Kontakt",
        "description": "Kulturkraftwerk HarzEnergie, Hildesheimer Straße 21, 38640 Goslar.",
        "image_url": f"{_IMG}/2014/03/KKW-Logo-RGB-2.png?fit=1425%2C544&ssl=1",
        "call_to_action_url": f"{SITE_URL}/kontakt/",
    },
    {
        "id": "newsletter",
        "title": "Newsletter",
        "description": "Neuigkeiten und das aktuelle Programm des Kulturkraftwerks per E-Mail.",
        "image_url": f"{_IMG}/2014/03/KKW-Logo-RGB-2.png?fit=1425%2C544&ssl=1",
        "call_to_action_url": f"{SITE_URL}/newsletter/",
    },
]

MONATE = {name: i for i, name in enumerate(
    ["januar", "februar", "märz", "april", "mai", "juni", "juli", "august",
     "september", "oktober", "november", "dezember"], start=1)}
WOCHENTAGE = ["Mo.", "Di.", "Mi.", "Do.", "Fr.", "Sa.", "So."]

DATE_RE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")
TIME_RE = re.compile(r"um\s+(\d{1,2})[:.](\d{2})")
# "21. bis 31. Mai 2027" (Festival über mehrere Tage)
RANGE_RE = re.compile(r"(\d{1,2})\.\s*(?:bis|–|-)\s*(\d{1,2})\.\s*([A-Za-zÄÖÜäöü]+)\s+(\d{4})")
# Datum am Ende des Akkordeon-Titels: "… – 18.12.2026", "… - 21. bis 31. Mai 2027"
TITLE_DATE_SUFFIX_RE = re.compile(r"\s*[–-]?\s*(\d{1,2}\.\d{1,2}\.\d{4}|\d{1,2}\.\s*bis\s.*)$")
BG_URL_RE = re.compile(r"url\(['\"]?([^'\")]+)")


def clean(text):
    return " ".join((text or "").split())


def truncate(text, limit=TEASER_MAX_LENGTH):
    text = clean(text)
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",.;:–-") + "…"


def parse_dates(*texts):
    """(start, end, time) aus Überschriften; end nur bei Zeiträumen, sonst = start."""
    for text in texts:
        match = DATE_RE.search(text)
        if match:
            day, month, year = map(int, match.groups())
            start = date(year, month, day)
            time = TIME_RE.search(text[match.end():])
            return start, start, (f"{int(time.group(1)):02d}:{time.group(2)}" if time else None)
    for text in texts:
        match = RANGE_RE.search(text)
        if match and match.group(3).lower() in MONATE:
            month, year = MONATE[match.group(3).lower()], int(match.group(4))
            return date(year, month, int(match.group(1))), date(year, month, int(match.group(2))), None
    return None, None, None


def format_when(start, end, time):
    if end != start:
        return f"{start.strftime('%d.%m.')} bis {end.strftime('%d.%m.%Y')}"
    when = f"{WOCHENTAGE[start.weekday()]}, {start.strftime('%d.%m.%Y')}"
    return f"{when}, {time} Uhr" if time else when


def parse_event(toggle):
    heading = clean(toggle.select_one(".toggle-title").get_text(" ", strip=True)) if toggle.select_one(".toggle-title") else ""
    h1 = clean(toggle.find("h1").get_text(" ", strip=True)) if toggle.find("h1") else ""
    h2 = clean(toggle.find("h2").get_text(" ", strip=True)) if toggle.find("h2") else ""
    start, end, time = parse_dates(h1, heading, h2)
    if not start:
        return None

    title = TITLE_DATE_SUFFIX_RE.sub("", heading or h1).replace(" - ", " – ").strip(" –-")
    price = h2 if "€" in h2 else None
    teaser = next((clean(p.get_text(" ", strip=True)) for p in toggle.find_all("p")
                   if len(p.get_text(strip=True)) > 40), "")
    box = toggle.select_one(".box-bg")
    image = BG_URL_RE.search(box.get("style", "")) if box else None

    return {
        "title": title,
        "start": start,
        "end": end,
        "time": time,
        "when": format_when(start, end, time),
        "price": price,
        "teaser": teaser,
        "image_url": image.group(1) if image else DEFAULT_IMAGE,
    }


def repair_encoding(html):
    """Der Server schickt ohne Browser-User-Agent `text/html` ohne charset, requests dekodiert dann als Latin-1.
    Die Seite ist UTF-8: zurückwandeln; gelingt das nicht, war der Text schon richtig dekodiert."""
    try:
        return html.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return html


def parse_spielplan(html):
    soup = BeautifulSoup(repair_encoding(html), "html.parser")
    toggles = soup.select("div.toggle")
    if not toggles:
        raise ApplicationError("Spielplan ohne Einträge (div.toggle), Seite umgebaut?", type="NoEntries")
    events = [event for event in map(parse_event, toggles) if event]
    if not events:
        raise ApplicationError(f"{len(toggles)} Spielplan-Einträge, aber in keinem ein Datum", type="NoEntries")
    return events


def event_entry(index, event, published_at):
    details = " · ".join(part for part in [event["when"], event["price"]] if part)
    return {
        "id": f"event-{index}",
        "title": event["title"],
        "description": f"{details} – {truncate(event['teaser'])}" if event["teaser"] else details,
        "image_url": event["image_url"],
        "call_to_action_url": SPIELPLAN_URL,
        "published_at": published_at,
        "event_start": f"{event['start'].isoformat()}T{event['time'] or '00:00'}",
    }


def build_card(event, published_at):
    if not event:
        return {
            "title": CARD_TITLE,
            "description": "Kleinkunst, Kabarett, Comedy und Musik im Industriedenkmal: Spielplan, Tickets und "
                           "alles rund um das Kulturkraftwerk Goslar.",
            "image_url": DEFAULT_IMAGE,
            "call_to_action_url": f"{BASE_URL}/{ALLE_FILE}",
            "published_at": published_at,
        }
    return {
        "title": CARD_TITLE,
        "description": f"Tipp: {event['title']} {'vom' if event['end'] != event['start'] else 'am'} {event['when']}"
                       f" – {truncate(event['teaser'], 180)}",
        "image_url": event["image_url"],
        "call_to_action_url": f"{BASE_URL}/{ALLE_FILE}",
        "published_at": published_at,
    }


@activity.defn
def build_kulturkraftwerk(html: str) -> Outputs:
    now = datetime.now(LOCAL_TIMEZONE)
    published_at = now.strftime("%Y-%m-%dT%H:%M")
    events = parse_spielplan(html)
    upcoming = sorted((e for e in events if e["end"] >= now.date()), key=lambda e: (e["start"], e["time"] or ""))

    suggestion = random.choice(upcoming) if upcoming else None
    alle = [event_entry(i, event, published_at) for i, event in enumerate(upcoming, start=1)]
    alle += [page | {"published_at": published_at} for page in INFO_PAGES]

    activity.logger.info(f"{len(upcoming)} kommende von {len(events)} Veranstaltungen, "
                         f"Vorschlag: {suggestion['title'] if suggestion else '-'}")
    return Outputs(CRAWLER_ID, json_files={CARD_FILE: build_card(suggestion, published_at), ALLE_FILE: alle})
