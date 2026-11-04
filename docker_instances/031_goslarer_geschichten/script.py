"""Neueste Ausgabe der "Stadtgeschichten" des Geschichtsvereins Goslar als Card-JSON.

Das frühere Forum auf goslarer-geschichten.de ist offline (forum.php liefert 404),
die Mitgliederzeitschrift erscheint auf geschichtsvereingoslar.de.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

url = "https://geschichtsvereingoslar.de/Stadtgeschichten/"
image_url = "https://machmit.goslar.de/fileadmin/media-machmit/goslar-app/einmarsch.gif"
export_jsonfile = "031-goslarer_geschichten.json"
headers = {"User-Agent": "Mozilla/5.0 (compatible; GS-Crawler/1.0; +https://goslar.app)"}

# OUTPUT_DIR setzt der Temporal-Worker; im alten Container bleibt es output/
output_dir = os.environ.get("OUTPUT_DIR", "output/")


def pdf_link(href):
    """Link zum PDF, das im Browser öffnet: ohne cdp=a (erzwingt den Download)."""
    parts = urlsplit(urljoin(url, href))
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "cdp"]
    return urlunsplit(parts._replace(query=urlencode(query)))


def upload_time(href):
    """Die CMS-Links tragen den Upload-Zeitpunkt als Hex-Millisekunden im Parameter _=."""
    stamp = dict(parse_qsl(urlsplit(href).query)).get("_")
    try:
        return datetime.fromtimestamp(int(stamp, 16) / 1000, timezone.utc).astimezone()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


response = requests.get(url, headers=headers, timeout=30)
response.raise_for_status()
soup = BeautifulSoup(response.text, "html.parser")

# Jede Ausgabe steht doppelt im Download-Widget (breite und schmale Variante), die schmale reicht
ausgaben = {}
for widget in soup.select("div.cm-download-widget.widget-small"):
    titel = widget.find("b")
    link = widget.find("a", href=re.compile(r"\.pdf", re.I))
    match = re.search(r"Nr\.\s*(\d+)", titel.get_text()) if titel else None
    if not (match and link):
        continue
    ausgabe = re.search(r"Ausgabe\s+\d+/\d{4}", widget.get_text(" "))
    ausgaben[int(match.group(1))] = {
        "titel": titel.get_text(strip=True),
        "ausgabe": ausgabe.group(0) if ausgabe else "",
        "href": link["href"],
    }

if not ausgaben:
    # Seitenstruktur hat sich geändert: Fehler statt alter Datei, damit der Lauf rot wird
    sys.exit("❌ Keine Ausgaben gefunden (div.cm-download-widget.widget-small)")

nr = max(ausgaben)
neueste = ausgaben[nr]
published = upload_time(neueste["href"]) or datetime.now()

eintrag = {
    "title": neueste["titel"],
    "description": " – ".join(filter(None, [neueste["ausgabe"], "Mitgliederzeitschrift des Geschichtsvereins Goslar"])),
    "image_url": image_url,
    "call_to_action_url": pdf_link(neueste["href"]),
    "published_at": published.strftime("%Y-%m-%dT%H:%M"),
}

os.makedirs(output_dir, exist_ok=True)
with open(os.path.join(output_dir, export_jsonfile), "w", encoding="utf-8") as f:
    json.dump(eintrag, f, ensure_ascii=False, indent=2)

print(f"✅ Neueste von {len(ausgaben)} Ausgaben gespeichert:")
print(json.dumps(eintrag, ensure_ascii=False, indent=2))
