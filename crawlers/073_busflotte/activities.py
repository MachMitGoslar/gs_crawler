"""Busflotte der Stadtbus Goslar GmbH: aus der GöBUS-API Card, Index und Detail-JSON je Fahrzeug bauen."""
import random
import re
from datetime import datetime
from html import escape
from typing import Any
from urllib.parse import urljoin

from temporalio import activity
from temporalio.exceptions import ApplicationError

API_URL = "https://www.goebus.de/unternehmen/api.php"
COMPANY_ID = 27  # Stadtbus Goslar GmbH
COMPANY_URL = "https://www.goebus.de/unternehmen/stadtbus-goslar"
IMAGE_BASE_URL = "https://www.goebus.de/unternehmen/"
SOURCE_LABEL = "GöBUS – Das Omnibusportal"

BASE_URL = "https://crawler.goslar.app/crawler/073_busflotte"
CARD_FILE = "073_busflotte_card.json"
INDEX_FILE = "073_busflotte_alle.json"
DETAIL_FILE_TEMPLATE = "073_busflotte_{vehicle_number}.json"
DETAIL_FILE_PATTERN = "073_busflotte_*.json"   # cleanup: details of vehicles no longer listed


def clean(value):
    return " ".join(str(value or "").split()).strip()


def absolute_image_url(path):
    path = clean(path)
    if not path:
        return None
    return urljoin(IMAGE_BASE_URL, path)


def drivetrain(manufacturer):
    """Antrieb aus dem Modellnamen ableiten - die API hat kein eigenes Feld."""
    model = clean(manufacturer)
    if re.search(r"\bElectric\b|\bE\b", model, flags=re.IGNORECASE):
        return "Elektro"
    return "Diesel"


def short_model(manufacturer):
    """Typbezeichnung in Klammern fuer Titel und Statistik weglassen."""
    return clean(re.sub(r"\s*\([^)]*\)", "", clean(manufacturer)))


def iso_timestamp(value, fallback):
    value = clean(value)
    for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, pattern).strftime("%Y-%m-%dT%H:%M")
        except ValueError:
            continue
    return fallback


def vehicle_title(vehicle):
    model = short_model(vehicle.get("manufacturer")) or "Bus"
    number = clean(vehicle.get("vehicle_number"))
    return f"Wagen {number} · {model}" if number else model


def vehicle_summary(vehicle):
    parts = [
        clean(vehicle.get("license_plate")),
        f"Baujahr {clean(vehicle.get('build_year'))}" if clean(vehicle.get("build_year")) else "",
        drivetrain(vehicle.get("manufacturer")),
    ]
    return " · ".join(part for part in parts if part)


def vehicle_images(vehicle):
    urls = []
    for key in ("image_small", "image_large"):
        url = absolute_image_url(vehicle.get(key))
        if url and url not in urls:
            urls.append(url)
    return urls


def detail_filename(vehicle):
    number = clean(vehicle.get("vehicle_number")) or clean(vehicle.get("id"))
    safe_number = "".join(ch if ch.isalnum() else "-" for ch in number).strip("-")
    return DETAIL_FILE_TEMPLATE.format(vehicle_number=safe_number)


def build_index_entry(vehicle, fallback_timestamp):
    images = vehicle_images(vehicle)
    return {
        "id": int(vehicle["id"]),
        "title": vehicle_title(vehicle),
        "description": vehicle_summary(vehicle),
        "image_url": images[0] if images else None,
        "call_to_action_url": f"{BASE_URL}/{detail_filename(vehicle)}",
        "published_at": iso_timestamp(vehicle.get("last_update"), fallback_timestamp),
    }


def build_detail(vehicle, fallback_timestamp):
    rows = [
        ("Wagennummer", clean(vehicle.get("vehicle_number"))),
        ("Kennzeichen", clean(vehicle.get("license_plate"))),
        ("Hersteller / Modell", clean(vehicle.get("manufacturer"))),
        ("Baujahr", clean(vehicle.get("build_year"))),
        ("Erstzulassung", clean(vehicle.get("first_registration"))),
        ("Antrieb", drivetrain(vehicle.get("manufacturer"))),
        ("Zeitraum", clean(vehicle.get("period"))),
        ("Historie", clean(vehicle.get("history"))),
        ("Anmerkung", clean(vehicle.get("notes"))),
    ]
    definitions = "".join(
        f"<dt>{escape(label)}</dt><dd>{escape(value)}</dd>" for label, value in rows if value
    )
    description = f"<dl>{definitions}</dl><p>Quelle: {escape(SOURCE_LABEL)}</p>"

    return {
        "id": int(vehicle["id"]),
        "title": vehicle_title(vehicle),
        "summary": vehicle_summary(vehicle),
        "description": description,
        "images": [{"url": url} for url in vehicle_images(vehicle)],
        "call_to_action_url": COMPANY_URL,
        "published_at": iso_timestamp(vehicle.get("last_update"), fallback_timestamp),
    }


def build_card_description(vehicles):
    electric = sum(1 for vehicle in vehicles if drivetrain(vehicle.get("manufacturer")) == "Elektro")
    years = sorted(clean(vehicle.get("build_year")) for vehicle in vehicles if clean(vehicle.get("build_year")).isdigit())
    brands = sorted({short_model(vehicle.get("manufacturer")).split(" ")[0] for vehicle in vehicles} - {""})

    sentences = [f"{len(vehicles)} Busse im Linienverkehr"]
    if electric:
        sentences[0] += f", davon {electric} mit Elektroantrieb"
    sentences[0] += "."
    if years:
        sentences.append(f"Baujahre {years[0]} bis {years[-1]}.")
    if brands:
        sentences.append(f"Fahrzeuge von {', '.join(brands)}.")
    sentences.append("Alle Fahrzeuge des Stadtbus Goslar im Überblick.")

    return " ".join(sentences)


def build_card(vehicles, featured_vehicle, fallback_timestamp):
    images = vehicle_images(featured_vehicle)
    return {
        "title": "Die Busflotte des Stadtbus Goslar",
        "description": build_card_description(vehicles),
        "image_url": images[0] if images else None,
        "call_to_action_url": f"{BASE_URL}/{INDEX_FILE}",
        "published_at": fallback_timestamp,
    }


@activity.defn
def build_fleet_files(payload: Any) -> dict[str, Any]:
    """All output files as {filename: JSON}; the workflow writes them and removes stale detail files."""
    if isinstance(payload, dict):
        payload = payload.get("data") or []
    vehicles = [vehicle for vehicle in payload if isinstance(vehicle, dict) and vehicle.get("id")]
    if not vehicles:
        # Retried; afterwards red without overwriting the previous files
        raise ApplicationError("GöBUS-API lieferte keine Fahrzeuge", type="NoEntries")

    vehicles.sort(key=lambda vehicle: (len(clean(vehicle.get("vehicle_number"))), clean(vehicle.get("vehicle_number"))))
    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M")

    files = {detail_filename(vehicle): build_detail(vehicle, now_iso) for vehicle in vehicles}
    files[INDEX_FILE] = [build_index_entry(vehicle, now_iso) for vehicle in vehicles]
    files[CARD_FILE] = build_card(vehicles, random.choice(vehicles), now_iso)
    activity.logger.info(f"{len(vehicles)} aktive Fahrzeuge der Stadtbus Goslar GmbH")
    return files
