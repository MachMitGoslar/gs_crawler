"""HTTP-nahe API-Clients für Jobsuche, Studiensuche und Logo-Fetches."""

import json
from base64 import b64encode
from typing import Any
from urllib.parse import quote, urlencode

import requests

from config import (
    ALLOWED_BUNDESAPI_FILTERS,
    ARBEITGEBERLOGO_BASE_URL,
    BUNDESAPI_BASE_URL,
    BUNDESAPI_JOBDETAILS_BASE_URL,
    BUNDESAPI_KEY,
    DEFAULT_PAGE_SIZE,
    DEFAULT_TIMEOUT_SECONDS,
    LANDKREIS_GOSLAR_SEARCH_LOCATIONS,
    LANDKREIS_GOSLAR_SEARCH_PLACES,
    OPEN_DATA_BUNDESLAND_CODE_STUDIUM,
    STUDIUM_API_KEY,
    STUDIUM_API_URL,
)


# Immer mit Zertifikatsprüfung: Die Logos landen im Docroot, ein Abruf ohne TLS-Prüfung
# würde fremden Inhalt unter unserer Domain ausliefern. Kein curl mehr (zog libbrotli ins Image).
def http_get(url: str, headers: dict[str, str], timeout: int = DEFAULT_TIMEOUT_SECONDS) -> requests.Response:
    response = requests.get(url, headers=headers, timeout=timeout)
    if response.status_code != 200:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
    return response


def fetch_json(url: str, headers: dict[str, str]) -> dict[str, Any]:
    response = http_get(url, headers)
    try:
        return response.json()
    except ValueError as exc:
        raise RuntimeError(f"invalid JSON from {url}: {response.text[:400]}") from exc


def fetch_bytes(url: str, headers: dict[str, str], timeout: int = DEFAULT_TIMEOUT_SECONDS) -> tuple[bytes, str]:
    """Lädt Binärdaten von einer URL und gibt Body plus Content-Type zurück."""
    response = http_get(url, headers, timeout)
    return response.content, response.headers.get("Content-Type", "application/octet-stream")


def fetch_jobs(filters: dict[str, str], offer_type: str | None = None) -> list[dict[str, Any]]:
    """Lädt Jobtreffer aus der BA-Jobsuche für alle Landkreis-Goslar-Orte."""
    page = max(int(filters.get("page", "1") or "1"), 1)
    size = max(int(filters.get("size", str(DEFAULT_PAGE_SIZE)) or DEFAULT_PAGE_SIZE), 1)
    jobs_by_refnr: dict[str, dict[str, Any]] = {}

    for search_location in LANDKREIS_GOSLAR_SEARCH_LOCATIONS:
        query_params = build_job_query(filters, search_location, offer_type=offer_type)
        query_params["page"] = page
        query_params["size"] = size
        payload = fetch_bundesapi_json(f"{BUNDESAPI_BASE_URL}?{urlencode(query_params)}")
        for raw_job in payload.get("ergebnisliste", []):
            job = normalize_v6_job(raw_job)
            refnr = str(job.get("refnr") or "")
            if refnr and refnr not in jobs_by_refnr:
                jobs_by_refnr[refnr] = job

    return list(jobs_by_refnr.values())


def normalize_v6_job(job: dict[str, Any]) -> dict[str, Any]:
    """Überführt einen v6-Suchtreffer in das intern verwendete v4-Feldformat."""
    locations = job.get("stellenlokationen") or []
    first_location = locations[0] if locations else {}
    address = first_location.get("adresse") or {}
    entry_period = job.get("eintrittszeitraum") or {}
    publication_period = job.get("veroeffentlichungszeitraum") or {}

    normalized = dict(job)
    normalized.update(
        {
            "refnr": job.get("referenznummer"),
            "titel": job.get("stellenangebotsTitel"),
            "beruf": job.get("hauptberuf"),
            "arbeitgeber": job.get("firma"),
            "aktuelleVeroeffentlichungsdatum": (
                job.get("datumErsteVeroeffentlichung") or publication_period.get("von")
            ),
            "eintrittsdatum": entry_period.get("von"),
            "arbeitsort": {
                "ort": address.get("ort"),
                "plz": address.get("postleitzahl") or address.get("plz"),
                "strasse": address.get("strasse"),
                "region": address.get("region"),
                "land": address.get("land"),
            },
            "externeUrl": job.get("externeURL") or job.get("externeUrl"),
            "kundennummerHash": (
                job.get("arbeitgeberKundennummerHash") or job.get("kundennummerHash")
            ),
        }
    )
    return normalized


def build_job_query(filters: dict[str, str], search_location: str, offer_type: str | None = None) -> dict[str, Any]:
    """Baut die Query-Parameter für einen Jobsuche-Request auf."""
    query: dict[str, Any] = {"angebotsart": offer_type or filters.get("angebotsart", "1")}
    for key in ALLOWED_BUNDESAPI_FILTERS:
        value = filters.get(key)
        if value not in (None, ""):
            query[key] = value
    query["wo"] = search_location
    return query


def fetch_job_detail(refnr: str) -> dict[str, Any]:
    """Lädt die Detaildaten eines Stellenangebots anhand der Referenznummer."""
    encoded_refnr = b64encode(refnr.encode("utf-8")).decode("ascii")
    return fetch_bundesapi_json(f"{BUNDESAPI_JOBDETAILS_BASE_URL}/{quote(encoded_refnr, safe='')}")


def fetch_bundesapi_json(url: str) -> dict[str, Any]:
    """Ruft einen JSON-Endpunkt der BA-Jobsuche auf."""
    return fetch_json(url, {"X-API-Key": BUNDESAPI_KEY, "Accept": "application/json"})


def fetch_logo(logo_hash: str) -> tuple[bytes, str]:
    """Lädt ein Arbeitgeberlogo aus dem BA-Logo-Service."""
    return fetch_bytes(
        f"{ARBEITGEBERLOGO_BASE_URL}/{quote(logo_hash, safe='')}",
        headers={"X-API-Key": BUNDESAPI_KEY, "Accept": "image/webp,image/png,*/*"},
    )


def fetch_studium(filters: dict[str, str]) -> list[dict[str, Any]]:
    """Lädt Studienangebote aus der Studiensuche für den Landkreis Goslar."""
    study_items: dict[str, dict[str, Any]] = {}
    search_word = filters.get("was", "").strip()

    for place in LANDKREIS_GOSLAR_SEARCH_PLACES:
        query = {
            "pg": 1,
            "orte": build_studium_place(place),
            "uk": "25",
            "re": OPEN_DATA_BUNDESLAND_CODE_STUDIUM,
        }
        if search_word:
            query["sw"] = search_word
        else:
            query["smo"] = 5

        payload = fetch_open_data_json(STUDIUM_API_URL, STUDIUM_API_KEY, query)
        for item in payload.get("items", []):
            offer = item.get("studienangebot") or {}
            offer_id = str(offer.get("id") or build_dedupe_key(offer))
            if offer_id and offer_id not in study_items:
                study_items[offer_id] = offer

    return list(study_items.values())


def build_studium_place(place: dict[str, str]) -> str:
    """Formatiert einen Ort in das von der Studiensuche erwartete Ortsformat."""
    return f"{place['city']}_{place['postal_code']}_{place['lon']}_{place['lat']}"


def build_dedupe_key(item: dict[str, Any]) -> str:
    """Erzeugt einen kurzen stabilen Fallback-Schlüssel für Deduplizierung."""
    return json.dumps(item, ensure_ascii=False, sort_keys=True)[:400]


def fetch_open_data_json(url: str, api_key: str, query: dict[str, Any]) -> dict[str, Any]:
    """Ruft einen JSON-Endpunkt der BundesAPI-Open-Data-Schnittstellen ab."""
    return fetch_json(
        f"{url}?{urlencode(query)}",
        {"X-API-Key": api_key, "Accept": "application/json, application/hal+json;q=0.9, */*;q=0.8"},
    )
