"""Geschäftslogik für Normalisierung, Filterung und Payload-Erzeugung."""

import json
from typing import Any
from urllib.parse import quote

from .config import (
    ALLOWED_BUNDESAPI_FILTERS,
    APP_BASE_PATH,
    DEFAULT_LOCATION,
    FIXED_RADIUS_KM,
    LANDKREIS_GOSLAR_LOCATION_TOKENS,
    LANDKREIS_GOSLAR_POSTAL_PREFIXES,
    OPEN_DATA_SOURCE_LABELS,
    SOURCE_CATEGORY_LABELS,
)
from .api_clients import fetch_jobs, fetch_studium


def app_path(path: str) -> str:
    """Builds an application-local URL below the configured public base path."""
    normalized_path = "/" + path.lstrip("/")
    return f"{APP_BASE_PATH}{normalized_path}" if APP_BASE_PATH else normalized_path


def normalize_external_url(url: Any) -> str | None:
    """Normalisiert externe Links aus der BA-API zu klickbaren HTTPS-URLs."""
    value = str(url or "").strip()
    if not value:
        return None
    if value.startswith(("http://", "https://")):
        return value
    return f"https://{value}"


def build_ba_job_url(refnr: str) -> str:
    """Erzeugt die konkrete öffentliche BA-Jobdetailseite für eine Referenznummer."""
    return f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{quote(refnr, safe='')}"


def normalize_bundesapi_job(job: dict[str, Any]) -> dict[str, Any]:
    """Normalisiert ein reguläres Jobsuche-Angebot in das gemeinsame Kartenformat."""
    work_location = job.get("arbeitsort") or {}
    logo_hash = job.get("kundennummerHash")
    detail_url = job.get("externeUrl")
    fallback_url = app_path(f"/job-detail.html?source=bundesapi&id={quote(str(job.get('refnr') or ''))}")
    return {
        "source": "bundesapi",
        "source_label": OPEN_DATA_SOURCE_LABELS["bundesapi"],
        "category": "jobs",
        "category_label": SOURCE_CATEGORY_LABELS["jobs"],
        "id": job.get("refnr"),
        "title": job.get("titel") or job.get("beruf") or job.get("studiengang"),
        "employer": job.get("arbeitgeber"),
        "published_at": job.get("aktuelleVeroeffentlichungsdatum"),
        "starts_at": job.get("eintrittsdatum"),
        "location": {
            "city": work_location.get("ort"),
            "postal_code": work_location.get("plz"),
            "street": work_location.get("strasse"),
            "region": work_location.get("region"),
            "country": work_location.get("land"),
        },
        "detail_url": detail_url,
        "click_url": fallback_url,
        "fallback_url": fallback_url,
        "logo_url": app_path(f"/logo?source=bundesapi&hash={quote(logo_hash)}") if logo_hash else None,
        "raw": job,
    }


def normalize_bundesapi_ausbildung(job: dict[str, Any]) -> dict[str, Any]:
    """Markiert ein Jobsuche-Angebot als Ausbildungsstelle."""
    normalized = normalize_bundesapi_job(job)
    normalized["source"] = "ausbildung"
    normalized["source_label"] = OPEN_DATA_SOURCE_LABELS["ausbildung"]
    normalized["category"] = "ausbildung"
    normalized["category_label"] = SOURCE_CATEGORY_LABELS["ausbildung"]
    return normalized


def normalize_bundesapi_studium_job(job: dict[str, Any]) -> dict[str, Any]:
    """Markiert ein Jobsuche-Angebot als studiennahes Angebot."""
    normalized = normalize_bundesapi_job(job)
    normalized["source"] = "studium"
    normalized["source_label"] = OPEN_DATA_SOURCE_LABELS["studium"]
    normalized["category"] = "studium"
    normalized["category_label"] = SOURCE_CATEGORY_LABELS["studium"]
    return normalized


def normalize_bundesapi_selbststaendigkeit(job: dict[str, Any]) -> dict[str, Any]:
    """Markiert ein Jobsuche-Angebot als Selbständigkeitsangebot."""
    normalized = normalize_bundesapi_job(job)
    normalized["source"] = "selbststaendigkeit"
    normalized["source_label"] = OPEN_DATA_SOURCE_LABELS["selbststaendigkeit"]
    normalized["category"] = "selbststaendigkeit"
    normalized["category_label"] = SOURCE_CATEGORY_LABELS["selbststaendigkeit"]
    return normalized


def normalize_bundesapi_praktikum(job: dict[str, Any]) -> dict[str, Any]:
    """Markiert ein Jobsuche-Angebot als Praktikum/Trainee/Werkstudent."""
    normalized = normalize_bundesapi_job(job)
    normalized["source"] = "praktikum"
    normalized["source_label"] = OPEN_DATA_SOURCE_LABELS["praktikum"]
    normalized["category"] = "praktikum"
    normalized["category_label"] = SOURCE_CATEGORY_LABELS["praktikum"]
    return normalized


def is_studium_job(job: dict[str, Any]) -> bool:
    """Erkennt studiennahe Jobsuche-Treffer heuristisch über Titel und Rohdaten."""
    text = " ".join(
        [
            str(job.get("titel", "")),
            str(job.get("beruf", "")),
            str(job.get("arbeitgeber", "")),
            json.dumps(job, ensure_ascii=False),
        ]
    ).casefold()
    markers = (
        "duales studium",
        "dual stud",
        "bachelor",
        "master",
        "hochschule",
        "studiengang",
        "student ",
        "studentin",
        "diplom",
    )
    return any(marker in text for marker in markers)


def normalize_studium_offer(offer: dict[str, Any]) -> dict[str, Any]:
    """Normalisiert ein Studiensuche-Angebot in das gemeinsame Kartenformat."""
    provider = offer.get("studienanbieter") or {}
    logo = provider.get("logo") or {}
    location = offer.get("studienort") or {}
    external_links = offer.get("externalLinks") or []
    return {
        "source": "studium",
        "source_label": OPEN_DATA_SOURCE_LABELS["studium"],
        "category": "studium",
        "category_label": SOURCE_CATEGORY_LABELS["studium"],
        "id": offer.get("id"),
        "title": offer.get("studiBezeichnung") or offer.get("titel") or offer.get("bezeichnung") or "Studienangebot",
        "employer": provider.get("name"),
        "published_at": None,
        "starts_at": offer.get("studiBeginn"),
        "location": {
            "city": location.get("ort"),
            "postal_code": location.get("postleitzahl"),
            "street": location.get("strasse"),
            "region": location.get("bundesland"),
            "country": location.get("staat"),
        },
        "detail_url": external_links[0] if external_links else None,
        "click_url": external_links[0] if external_links else None,
        "logo_url": logo.get("externalURL"),
        "raw": offer,
    }


def build_location_label(job: dict[str, Any]) -> str:
    """Erzeugt ein kompaktes Standortlabel aus den normalisierten Ortsdaten."""
    location = job.get("location") or {}
    parts = [str(part) for part in (location.get("postal_code"), location.get("city"), location.get("region")) if part]
    return " · ".join(parts)


def build_jobs_payload(filters: dict[str, str]) -> dict[str, Any]:
    """Aggregiert alle aktiven Kategorien in einen API-Response für `/jobs`."""
    sources: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    combined_jobs: list[dict[str, Any]] = []
    location = filters.get("wo") or filters.get("location") or DEFAULT_LOCATION
    requested_categories = {
        item.strip()
        for item in (filters.get("categories") or "").split(";")
        if item.strip()
    }

    should_load_jobs = not requested_categories or "jobs" in requested_categories
    should_load_ausbildung = not requested_categories or "ausbildung" in requested_categories
    should_load_studium = not requested_categories or "studium" in requested_categories
    should_load_selbststaendigkeit = not requested_categories or "selbststaendigkeit" in requested_categories
    should_load_praktikum = not requested_categories or "praktikum" in requested_categories

    if should_load_jobs:
        try:
            bundesapi_jobs = fetch_jobs(filters)
            normalized_bundesapi_jobs = [normalize_bundesapi_job(job) for job in bundesapi_jobs]
            normalized_bundesapi_jobs = filter_jobs_to_landkreis_goslar(normalized_bundesapi_jobs)
            combined_jobs.extend(normalized_bundesapi_jobs)
            sources.append({"name": "bundesapi", "count": len(normalized_bundesapi_jobs)})
        except Exception as exc:
            errors.append({"source": "bundesapi", "message": str(exc)})

    if should_load_ausbildung or should_load_studium:
        try:
            ausbildung_jobs = fetch_jobs(dict(filters), offer_type="4")
            studium_jobs = [job for job in ausbildung_jobs if is_studium_job(job)]
            klassische_ausbildung_jobs = [job for job in ausbildung_jobs if not is_studium_job(job)]

            if should_load_ausbildung:
                normalized_ausbildung_jobs = [normalize_bundesapi_ausbildung(job) for job in klassische_ausbildung_jobs]
                normalized_ausbildung_jobs = filter_jobs_to_landkreis_goslar(normalized_ausbildung_jobs)
                normalized_ausbildung_jobs = filter_normalized_jobs(normalized_ausbildung_jobs, filters)
                combined_jobs.extend(normalized_ausbildung_jobs)
                sources.append({"name": "ausbildung", "count": len(normalized_ausbildung_jobs)})

            if should_load_studium:
                normalized_studium_jobs = [normalize_bundesapi_studium_job(job) for job in studium_jobs]
                normalized_studium_jobs = filter_jobs_to_landkreis_goslar(normalized_studium_jobs)
                normalized_studium_jobs = filter_normalized_jobs(normalized_studium_jobs, filters)
                combined_jobs.extend(normalized_studium_jobs)
                sources.append({"name": "studium_jobs", "count": len(normalized_studium_jobs)})
        except Exception as exc:
            source_name = "studium/ausbildung" if should_load_ausbildung and should_load_studium else ("ausbildung" if should_load_ausbildung else "studium")
            errors.append({"source": source_name, "message": str(exc)})

    if should_load_selbststaendigkeit:
        try:
            jobs = fetch_jobs(dict(filters), offer_type="2")
            normalized_jobs = [normalize_bundesapi_selbststaendigkeit(job) for job in jobs]
            normalized_jobs = filter_jobs_to_landkreis_goslar(normalized_jobs)
            normalized_jobs = filter_normalized_jobs(normalized_jobs, filters)
            combined_jobs.extend(normalized_jobs)
            sources.append({"name": "selbststaendigkeit", "count": len(normalized_jobs)})
        except Exception as exc:
            errors.append({"source": "selbststaendigkeit", "message": str(exc)})

    if should_load_praktikum:
        try:
            jobs = fetch_jobs(dict(filters), offer_type="34")
            normalized_jobs = [normalize_bundesapi_praktikum(job) for job in jobs]
            normalized_jobs = filter_jobs_to_landkreis_goslar(normalized_jobs)
            normalized_jobs = filter_normalized_jobs(normalized_jobs, filters)
            combined_jobs.extend(normalized_jobs)
            sources.append({"name": "praktikum", "count": len(normalized_jobs)})
        except Exception as exc:
            errors.append({"source": "praktikum", "message": str(exc)})

    if should_load_studium:
        try:
            raw_studium_offers = fetch_studium(filters)
            normalized_studium_offers = [normalize_studium_offer(item) for item in raw_studium_offers]
            normalized_studium_offers = filter_jobs_to_landkreis_goslar(normalized_studium_offers)
            normalized_studium_offers = filter_normalized_jobs(normalized_studium_offers, filters)
            combined_jobs.extend(normalized_studium_offers)
            sources.append({"name": "studium_api", "count": len(normalized_studium_offers)})
        except Exception as exc:
            errors.append({"source": "studium_api", "message": str(exc)})

    return {
        "location": location,
        "total_results": len(combined_jobs),
        "sources": sources,
        "errors": errors,
        "filters": filters,
        "results": combined_jobs,
    }


def filter_normalized_jobs(jobs: list[dict[str, Any]], filters: dict[str, str]) -> list[dict[str, Any]]:
    """Filtert bereits normalisierte Angebote anhand der aktiven Suchparameter."""
    text = (filters.get("was") or "").casefold()
    employer = (filters.get("arbeitgeber") or "").casefold()
    arbeitszeit = (filters.get("arbeitszeit") or "").casefold()
    befristung = (filters.get("befristung") or "").casefold()

    filtered: list[dict[str, Any]] = []
    for job in jobs:
        haystack = " ".join(
            [
                str(job.get("title", "")),
                str(job.get("employer", "")),
                str(job.get("category_label", "")),
                str(job.get("source_label", "")),
                build_location_label(job),
                json.dumps(job.get("raw", {}), ensure_ascii=False),
            ]
        ).casefold()
        if text and text not in haystack:
            continue
        if employer and employer not in str(job.get("employer", "")).casefold():
            continue
        if arbeitszeit and arbeitszeit not in haystack:
            continue
        if befristung and befristung not in haystack:
            continue
        filtered.append(job)
    return filtered


def filter_jobs_to_landkreis_goslar(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Beschränkt Angebote auf Orte und Postleitzahlen im Landkreis Goslar."""
    filtered: list[dict[str, Any]] = []
    for job in jobs:
        location = job.get("location") or {}
        postal_code = str(location.get("postal_code", "")).strip()
        search_blob = " ".join(
            [
                str(location.get("city", "")),
                str(location.get("region", "")),
                str(location.get("street", "")),
                json.dumps(job.get("raw", {}), ensure_ascii=False),
            ]
        ).casefold()
        if postal_code.startswith(LANDKREIS_GOSLAR_POSTAL_PREFIXES):
            filtered.append(job)
            continue
        if any(token in search_blob for token in LANDKREIS_GOSLAR_LOCATION_TOKENS):
            filtered.append(job)
    return filtered


def normalize_entry_period(entry_period: Any, *published_values: Any) -> Any:
    """Gibt fuer Sofort-Beginne einen lesbaren Wert statt eines Datums zurueck."""
    if not isinstance(entry_period, dict):
        return entry_period

    for key, value in entry_period.items():
        normalized_key = str(key).casefold()
        normalized_value = str(value).casefold()
        if "sofort" in normalized_key and value:
            return "ab sofort"
        if "sofort" in normalized_value:
            return "ab sofort"

    starts_at = entry_period.get("von")
    start_date = date_token(starts_at)
    published_dates = {date_token(value) for value in published_values if date_token(value)}
    if start_date and start_date in published_dates:
        return "ab sofort"

    return starts_at


def date_token(value: Any) -> str:
    """Normalisiert ISO- und deutsche Datumswerte auf yyyy-mm-dd."""
    text = str(value or "").strip()
    if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-":
        return text[:10]
    if len(text) >= 10 and text[2:3] == "." and text[5:6] == ".":
        return f"{text[6:10]}-{text[3:5]}-{text[0:2]}"
    return ""


