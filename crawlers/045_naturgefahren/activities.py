"""Naturgefahren für Goslar: stärkste aktive DWD-/MoWaS-Warnung am Standort, sonst ein Bevölkerungsschutz-Artikel."""
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from temporalio import activity

from activities import Fetch, get

DWD_ALERTS_URL = "https://www.naturgefahrenportal.de/data/v2/alerts/dwd.json"
MOWAS_ALERTS_URL = "https://www.naturgefahrenportal.de/data/v2/alerts/mowas.json"
NATURGEFAHRENPORTAL_URL = "https://www.naturgefahrenportal.de/de/alerts"

INSIDES_URL = "https://insides.goslar-app.de/bevoelkerungsschutz"
FALLBACK_URL = "https://www.goslar.de/stadt-und-verwaltung/verwaltung/brand-und-katastrophenschutz/selbstschutz-und-notfallvorsorge"

ADRESSE = "Charley-Jacob-Str. 3, 38640 Goslar"
# Einmalig via Nominatim (OpenStreetMap) geokodiert. Die Adresse ist fix,
# daher wird hier nicht bei jedem Cron-Lauf erneut geokodiert.
ADRESSE_LAT = 51.9063874
ADRESSE_LON = 10.4301325
TIMEZONE = "Europe/Berlin"

SEVERITY_LABELS = {
    1: "Geringe Warnstufe",
    2: "Mäßige Warnstufe",
    3: "Hohe Warnstufe",
    4: "Extreme Warnstufe",
}

CARD_FILE = "045_naturgefahren_de.json"
IMAGE_URL = "https://crawler.goslar.app/crawler/045_naturgefahren/mowas.svg"


def point_in_ring(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def point_in_polygon(x, y, coordinates):
    if not point_in_ring(x, y, coordinates[0]):
        return False
    return not any(point_in_ring(x, y, hole) for hole in coordinates[1:])


def point_in_geometry(x, y, geometry):
    gtype = geometry.get("type")
    if gtype == "Polygon":
        return point_in_polygon(x, y, geometry["coordinates"])
    if gtype == "MultiPolygon":
        return any(point_in_polygon(x, y, polygon) for polygon in geometry["coordinates"])
    return False


def is_active(properties, now):
    if properties.get("status") != "Actual" or properties.get("msgType") == "Cancel":
        return False
    expires = properties.get("expires")
    if expires:
        try:
            # It is okay to check against UTC while the serve time is utc as well
            expires_at = datetime.fromisoformat(expires.replace("Z", "+00:00"))
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at < now:
                return False
        except (TypeError, ValueError):
            pass
    return True


@activity.defn
def find_strongest_warning() -> dict | None:
    """Loads both alert feeds and keeps only what applies to the address, in one step: during storms the
    feeds carry many large polygons, which must not go through the workflow history."""
    now = datetime.now(timezone.utc)
    matches = []
    for url in (DWD_ALERTS_URL, MOWAS_ALERTS_URL):
        for feature in get(Fetch(url, timeout_seconds=20)).json().get("features", []):
            properties = feature.get("properties", {})
            if is_active(properties, now) and point_in_geometry(ADRESSE_LON, ADRESSE_LAT, feature.get("geometry", {})):
                matches.append(properties)
    if not matches:
        return None
    matches.sort(key=lambda p: p.get("severity", 0), reverse=True)
    strongest = matches[0]
    # Only the fields the card needs
    return {key: strongest.get(key) for key in ("severity", "headline", "description", "web")}


@dataclass
class CardInput:
    warning: dict | None
    fallback_html: str | None   # insides.goslar-app.de/bevoelkerungsschutz, None if unreachable


def fallback_article(html: str | None) -> tuple[str, str] | None:
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    hauptbereich = soup.find("div", id="bevoelkerungsschutz")
    eintraege = hauptbereich.find_all("div", class_="block_textimage") if hauptbereich else []
    if not eintraege:
        activity.logger.warning("Keine Bevölkerungsschutz-Einträge auf insides.goslar-app.de gefunden")
        return None
    result = random.choice(eintraege)
    text_div = result.find("div", class_="wrap_text_left")
    p_tags = text_div.find_all("p") if text_div else []
    beschreibung = p_tags[0].get_text(strip=True) if p_tags else ""
    a_tag = p_tags[1].find("a") if len(p_tags) >= 2 else None
    link = a_tag["href"] if a_tag and a_tag.has_attr("href") else FALLBACK_URL
    return (beschreibung, link) if beschreibung else None


@activity.defn
def build_card(card: CardInput) -> dict:
    zeitstempel = datetime.now(ZoneInfo(TIMEZONE))
    zeitstempel_str = zeitstempel.strftime("%d.%m.%Y - %H:%M")
    if card.warning:
        warnstufe = SEVERITY_LABELS.get(card.warning.get("severity"), "Warnstufe")
        headline = (card.warning.get("headline") or {}).get("de", "").strip()
        erlaeuterung = (card.warning.get("description") or {}).get("de", "").strip()
        description = f"{zeitstempel_str}:\n{warnstufe}: {headline}\n{erlaeuterung}".strip()
        target_url = card.warning.get("web") or NATURGEFAHRENPORTAL_URL
    elif fallback := fallback_article(card.fallback_html):
        beschreibung, target_url = fallback
        description = f"{zeitstempel_str}: aktuell keine Warnung: \n" + beschreibung
    else:
        description = f"{zeitstempel_str}: Es liegen keine Warnungen für Goslar vor."
        target_url = FALLBACK_URL
    return {
        "title": "Naturgefahren",
        "description": description,
        "call_to_action_url": target_url,
        "image_url": IMAGE_URL,
        "published_at": zeitstempel.strftime("%Y-%m-%dT%H:%M:%S"),
    }
