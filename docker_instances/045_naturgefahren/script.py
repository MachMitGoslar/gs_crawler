import json
import os
import random
import pytz
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup

# Naturgefahrenportal (DWD/BBK) stellt die Warndaten, die seine Karte anzeigt,
# selbst als offenes JSON bereit (dieselbe Quelle, die das Frontend lädt).
# Das ist stabiler als HTML/CSS zu parsen, das sich bei jedem Frontend-Deploy
# ändern kann.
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

REQUEST_HEADERS = {"User-Agent": "gs_crawler-045-naturgefahren/1.0 (+https://goslar-app.de)"}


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


def matching_warnings(alerts_url, lon, lat, now):
    response = requests.get(alerts_url, headers=REQUEST_HEADERS, timeout=20)
    response.raise_for_status()
    features = response.json().get("features", [])

    matches = []
    for feature in features:
        properties = feature.get("properties", {})
        if not is_active(properties, now):
            continue
        if point_in_geometry(lon, lat, feature.get("geometry", {})):
            matches.append(properties)
    return matches


def pick_strongest_warning(lon, lat):
    now = datetime.now(timezone.utc)
    matches = (
        matching_warnings(DWD_ALERTS_URL, lon, lat, now)
        + matching_warnings(MOWAS_ALERTS_URL, lon, lat, now)
    )
    if not matches:
        return None
    matches.sort(key=lambda p: p.get("severity", 0), reverse=True)
    return matches[0]


def fallback_bevoelkerungsschutz_artikel():
    try:
        response = requests.get(INSIDES_URL, headers=REQUEST_HEADERS, timeout=20)
        response.raise_for_status()
    except requests.RequestException as exc:
        print(f"⚠️  insides.goslar-app.de nicht erreichbar: {exc}")
        return None

    soup = BeautifulSoup(response.text, "html.parser")
    hauptbereich = soup.find("div", id="bevoelkerungsschutz")
    eintraege = hauptbereich.find_all("div", class_="block_textimage") if hauptbereich else []
    if not eintraege:
        print("⚠️  Keine Bevölkerungsschutz-Einträge auf insides.goslar-app.de gefunden")
        return None

    result = random.choice(eintraege)
    text_div = result.find("div", class_="wrap_text_left")
    p_tags = text_div.find_all("p") if text_div else []
    beschreibung = p_tags[0].get_text(strip=True) if p_tags else ""
    a_tag = p_tags[1].find("a") if len(p_tags) >= 2 else None
    link = a_tag["href"] if a_tag and a_tag.has_attr("href") else FALLBACK_URL

    if not beschreibung:
        return None
    return beschreibung, link


# Convert to choosen Timezone before displaying
zeitstempel = datetime.now(pytz.timezone(TIMEZONE))
zeitstempel_str = zeitstempel.strftime("%d.%m.%Y - %H:%M")
published_at = zeitstempel.strftime("%Y-%m-%dT%H:%M:%S")
warnung = pick_strongest_warning(ADRESSE_LON, ADRESSE_LAT)

if warnung:
    warnstufe = SEVERITY_LABELS.get(warnung.get("severity"), "Warnstufe")
    headline = (warnung.get("headline") or {}).get("de", "").strip()
    erlaeuterung = (warnung.get("description") or {}).get("de", "").strip()
    description = f"{zeitstempel_str}:\n{warnstufe}: {headline}\n{erlaeuterung}".strip()
    target_url = warnung.get("web") or NATURGEFAHRENPORTAL_URL
else:
    fallback = fallback_bevoelkerungsschutz_artikel()
    if fallback:
        beschreibung, target_url = fallback
        description = f"{zeitstempel_str}: aktuell keine Warnung: \n" + beschreibung
    else:
        description = f"{zeitstempel_str}: Es liegen keine Warnungen für Goslar vor."
        target_url = FALLBACK_URL

data = {
    "title": "Naturgefahren",
    "description": description,
    "call_to_action_url": target_url,
    "image_url": "https://crawler.goslar.app/crawler/045_naturgefahren/mowas.svg",
    "published_at": published_at
}

# OUTPUT_DIR setzt der Temporal-Worker; im alten Container bleibt es /app/output
output_dir = os.environ.get("OUTPUT_DIR") or ("/app/output" if os.path.exists("/app/output") else "output")
os.makedirs(output_dir, exist_ok=True)
output_file = os.path.join(output_dir, "045_naturgefahren_de.json")
with open(output_file, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"✅ Ergebnis gespeichert in '{output_file}'")
print(json.dumps(data, ensure_ascii=False, indent=2))
