"""Fundbüro der Stadt Goslar (fundbürodeutschland.de): der neueste Fund als Card, die letzten Funde und die
Online-Meldungen (Verlust, Fund) als Index, alle Links direkt ins Portal."""
from datetime import datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from temporalio import activity
from temporalio.exceptions import ApplicationError

from activities import Outputs

CRAWLER_ID = "107_fundsachen"
CARD_FILE = "107_fundsachen.json"
ALLE_FILE = "107_fundsachen_alle.json"
BASE_URL = f"https://crawler.goslar.app/crawler/{CRAWLER_ID}"

# fundbürodeutschland.de als Punycode, damit requests und die App nicht am Umlaut scheitern
PORTAL_URL = "https://www.xn--fundbrodeutschland-q6b.de/Portal/03153017"
FUNDSUCHE_URL = f"{PORTAL_URL}/Fundsuche"
VERLUSTANZEIGE_URL = f"{PORTAL_URL}/Verlustanzeige"
FUNDANZEIGE_URL = f"{PORTAL_URL}/Fundanzeige"

# Die Fundsuche zeigt 10 Funde je Seite; die ersten Seiten nach Funddatum, neueste zuerst
PAGES = 2
PAGE_PARAMS = [{"page": str(page), "field": "foundDate", "sort": "desc"} for page in range(1, PAGES + 1)]

LOCAL_TIMEZONE = ZoneInfo("Europe/Berlin")
CARD_TITLE = "Neuster Fund"
DESCRIPTION_MAX_LENGTH = 240

# Das Portal zeigt keine Bilder der Fundsachen; leer wie bei 092_lewerdaele
IMAGE_URL = ""

ONLINE_PAGES = [
    {
        "id": "verlustanzeige",
        "title": "Verlust online melden",
        "description": "Etwas verloren? Melden Sie den Verlust online beim Fundbüro der Stadt Goslar. "
                       "Passt eine Fundsache, meldet sich das Fundbüro bei Ihnen.",
        "call_to_action_url": VERLUSTANZEIGE_URL,
    },
    {
        "id": "fundanzeige",
        "title": "Fund online melden",
        "description": "Etwas gefunden? Zeigen Sie den Fund online beim Fundbüro der Stadt Goslar an.",
        "call_to_action_url": FUNDANZEIGE_URL,
    },
    {
        "id": "fundsuche",
        "title": "Alle Fundsachen durchsuchen",
        "description": "Die komplette Fundsuche des Fundbüros mit Filtern nach Kategorie, Fundort und Datum. "
                       "Bürgerbüro, Charley-Jacob-Straße 3, Telefon 05321 704-115.",
        "call_to_action_url": FUNDSUCHE_URL,
    },
]


def clean(text):
    return " ".join((text or "").split())


def truncate(text, limit=DESCRIPTION_MAX_LENGTH):
    text = clean(text)
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",.;:–-") + "…"


def lines(cell):
    """Zellentext zeilenweise (das Portal trennt Angaben mit Zeilenumbrüchen und <br>)."""
    return [clean(line) for line in cell.get_text("\n").split("\n") if clean(line)]


def parse_row(row):
    cells = row.find_all("td")
    uuid = row.get("data-item")
    if len(cells) < 4 or not uuid:
        return None
    small = cells[0].find("small")
    details = lines(small) if small else []
    if small:
        small.extract()
    title = clean(cells[0].get_text(" "))
    try:
        found = datetime.strptime(clean(cells[3].get_text()), "%d.%m.%Y").date()
    except ValueError:
        return None
    return {
        "uuid": uuid,
        "title": title,
        "details": details,
        "fundort": ", ".join(lines(cells[2])),
        "found": found,
    }


def parse_pages(pages):
    items, seen = [], set()
    for html in pages:
        table = BeautifulSoup(html, "html.parser").select_one("table.fbTable")
        for row in table.select("tr.fbTableBodyRow") if table else []:
            item = parse_row(row)
            if item and item["uuid"] not in seen:
                seen.add(item["uuid"])
                items.append(item)
    if not items:
        raise ApplicationError("Fundsuche ohne Fundsachen (table.fbTable), Portal umgebaut?", type="NoEntries")
    # Stabil nach Datum: innerhalb eines Tages bleibt die Reihenfolge des Portals
    return sorted(items, key=lambda item: item["found"], reverse=True)


def item_description(item):
    head = f"Gefunden am {item['found'].strftime('%d.%m.%Y')}"
    if item["fundort"]:
        head += f" · {item['fundort']}"
    return f"{head} – {truncate(' · '.join(item['details']))}" if item["details"] else head


def item_entry(item, published_at):
    return {
        "id": item["uuid"],
        "title": item["title"],
        "description": item_description(item),
        "image_url": IMAGE_URL,
        # Formular „Ich habe diese Fundsache verloren“ des Portals, mit der Fundsache vorausgewählt
        "call_to_action_url": f"{VERLUSTANZEIGE_URL}/{item['uuid']}",
        "published_at": published_at,
        "found_at": item["found"].isoformat(),
    }


def build_card(item, published_at):
    return {
        "title": CARD_TITLE,
        "description": f"{item['title']} – {item_description(item)}",
        "image_url": IMAGE_URL,
        "call_to_action_url": f"{BASE_URL}/{ALLE_FILE}",
        "published_at": published_at,
    }


@activity.defn
def build_fundsachen(pages: list[str]) -> Outputs:
    published_at = datetime.now(LOCAL_TIMEZONE).strftime("%Y-%m-%dT%H:%M")
    items = parse_pages(pages)
    alle = [item_entry(item, published_at) for item in items]
    alle += [page | {"image_url": IMAGE_URL, "published_at": published_at} for page in ONLINE_PAGES]
    activity.logger.info(f"{len(items)} Fundsachen, neueste vom {items[0]['found']:%d.%m.%Y}")
    return Outputs(CRAWLER_ID, json_files={CARD_FILE: build_card(items[0], published_at), ALLE_FILE: alle})
