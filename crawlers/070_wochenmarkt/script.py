import requests
import json
import os
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

# ── Config ─────────────────────────────────────────────────────────────────────
TOKEN_URL      = "https://backend.goslar-id.ceconsoft.de/connect/token"
CLIENT_ID      = os.environ["WOCHENMARKT_CLIENT_ID"]
CLIENT_SECRET  = os.environ["WOCHENMARKT_CLIENT_SECRET"]
SCOPE          = "markets.read"

EVENTS_URL      = "https://external-gateway.hsp.ceconsoft.de/api/external/market-events/upcoming"
ATTENDANCES_URL = "https://external-gateway.hsp.ceconsoft.de/api/external/market-events/{id}/attendances"

BASE_URL   = "https://crawler.goslar.app/crawler/070_wochenmarkt"
# OUTPUT_DIR/UI_KIT_DIR setzt der Temporal-Worker; im alten Container bleiben die bisherigen Pfade
OUTPUT_DIR = os.environ.get("OUTPUT_DIR", "/app/output")

DAYS   = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni",
          "Juli", "August", "September", "Oktober", "November", "Dezember"]
LOCAL_TIMEZONE = ZoneInfo("Europe/Berlin")


# ── Helpers ────────────────────────────────────────────────────────────────────
def get_token() -> str:
    print(f"Requesting token for client_id={CLIENT_ID!r} scope={SCOPE!r}")
    resp = requests.post(TOKEN_URL, data={
        "grant_type":    "client_credentials",
        "client_id":     CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "scope":         SCOPE,
    })
    if not resp.ok:
        print(f"Token request failed: HTTP {resp.status_code}")
        resp.raise_for_status()
    return resp.json()["access_token"]


def get_upcoming_events(token: str) -> list:
    resp = requests.get(EVENTS_URL, headers={"Authorization": f"Bearer {token}"})
    print(f"Upcoming events response: HTTP {resp.status_code}")
    resp.raise_for_status()
    events = resp.json()
    print(f"Upcoming events payload count: {len(events)}")
    return events


def get_attendances(token: str, event_id: str) -> list:
    url = ATTENDANCES_URL.replace("{id}", event_id)
    resp = requests.get(url, headers={"Authorization": f"Bearer {token}"})
    print(f"Attendances response for event {event_id}: HTTP {resp.status_code}")
    resp.raise_for_status()
    attendances = resp.json()
    print(f"Attendances payload for event {event_id}: {attendances}")
    print(f"Attendances payload count for event {event_id}: {len(attendances)}")
    return attendances


def parse_dt(iso_str: str) -> datetime:
    """Parse an API UTC datetime and convert it to German local time."""
    dt = datetime.fromisoformat(iso_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(LOCAL_TIMEZONE)


def german_date(dt: datetime) -> str:
    return f"{DAYS[dt.weekday()]}, {dt.day}. {MONTHS[dt.month - 1]} {dt.year}"


def write_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Written: {path}")


def cleanup_vendor_detail_files() -> None:
    """Remove vendor detail JSON files from previous runs."""
    if not os.path.isdir(OUTPUT_DIR):
        return

    for filename in os.listdir(OUTPUT_DIR):
        if not filename.startswith("070_wochenmarkt_") or not filename.endswith(".json"):
            continue
        if filename in {"070_wochenmarkt_card.json", "070_wochenmarkt_alle.json"}:
            continue

        path = os.path.join(OUTPUT_DIR, filename)
        if os.path.isfile(path):
            os.remove(path)
            print(f"Removed stale file: {path}")


def write_unavailable_fallback(now_str: str, description: str) -> None:
    """Replace existing output with an explicit unavailable state."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    cleanup_vendor_detail_files()
    write_json(os.path.join(OUTPUT_DIR, "070_wochenmarkt_card.json"), {
        "title": "Wochenmarkt Goslar",
        "description": description,
        "image_url": None,
        "call_to_action_url": None,
        "published_at": now_str,
    })
    write_json(os.path.join(OUTPUT_DIR, "070_wochenmarkt_alle.json"), [])


def vendor_address(vendor: dict) -> tuple[str, str]:
    """Return (street_line, city_line) for a vendor dict."""
    street = " ".join(p for p in [vendor.get("street", ""), vendor.get("houseNumber", "")] if p).strip()
    city   = " ".join(p for p in [vendor.get("zip", ""),    vendor.get("city", "")]          if p).strip()
    return street, city


def vendor_offer_description(vendor: dict) -> str:
    """Return the vendor's offer description if the API provides one."""
    return (
        vendor.get("offerDescription")
    ).strip()


def vendor_image_url(vendor: dict, market_image: str | None) -> str | None:
    """Prefer vendor-specific images and fall back to the market image."""
    return vendor.get("marketStallImageUrl") or vendor.get("logoFileUrl") or market_image


# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    now_str = datetime.now().isoformat(sep="T", timespec="minutes")
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    try:
        print("Fetching OAuth token...")
        token = get_token()

        print("Fetching upcoming market events...")
        events = get_upcoming_events(token)

        if not events:
            print("No upcoming events — writing empty fallback.")
            write_unavailable_fallback(
                now_str,
                "Aktuell sind keine kommenden Markttermine verfügbar.",
            )
            return

        # Take the nearest upcoming event (API returns them sorted ascending)
        event = events[0]
        event_id = event["id"]
        market = event.get("market") or {}
        start_dt = parse_dt(event["start"])
        end_dt = parse_dt(event["end"])

        market_name = market.get("name") or "Wochenmarkt Goslar"
        market_image = market.get("imageFileUrl")
        market_loc = market.get("location") or "Goslar"

        date_label = german_date(start_dt)
        time_range = f"{start_dt.strftime('%H:%M')}–{end_dt.strftime('%H:%M')} Uhr"

        print(f"Fetching attendances for event {event_id}...")
        attendances = get_attendances(token, event_id)
        vendor_count = len(attendances)
    except Exception as exc:
        print(f"Failed to refresh market data: {exc}")
        write_unavailable_fallback(
            now_str,
            "Aktuell konnten keine frischen Wochenmarkt-Daten geladen werden.",
        )
        return

    # ── Card ───────────────────────────────────────────────────────────────────
    card_desc = f"{market_name} am {date_label}, {time_range} auf dem {market_loc}."
    if vendor_count:
        card_desc += f" {vendor_count} Stände erwarten euch."

    cleanup_vendor_detail_files()

    write_json(os.path.join(OUTPUT_DIR, "070_wochenmarkt_card.json"), {
        "title":              f"{market_name} – {date_label}",
        "description":        card_desc,
        "image_url":          market_image,
        "call_to_action_url": f"{BASE_URL}/070_wochenmarkt_alle.json",
        "published_at":       now_str,
    })

    # ── Index ──────────────────────────────────────────────────────────────────
    index = []
    for i, vendor in enumerate(attendances, start=1):
        vendor_id   = vendor["id"]
        vendor_name = vendor.get("name") or "Unbekannter Stand"
        street, city = vendor_address(vendor)
        offer_description = vendor_offer_description(vendor)
        address_description = ", ".join(p for p in [street, city] if p) or market_loc
        description = ". ".join(
            p for p in [
                f"Wir haben für euch: {offer_description}" if offer_description else "",
                address_description,
            ]
            if p
        )

        index.append({
            "id":                 i,
            "title":              vendor_name,
            "description":        description,
            "image_url":          vendor_image_url(vendor, market_image),
            "call_to_action_url": f"{BASE_URL}/070_wochenmarkt_{vendor_id}.json",
            "published_at":       now_str,
        })

    write_json(os.path.join(OUTPUT_DIR, "070_wochenmarkt_alle.json"), index)

    # ── Detail files (one per vendor) ─────────────────────────────────────────
    for i, vendor in enumerate(attendances, start=1):
        vendor_id   = vendor["id"]
        vendor_name = vendor.get("name") or "Unbekannter Stand"
        street, city = vendor_address(vendor)
        full_address = ", ".join(p for p in [street, city] if p)
        summary      = full_address or f"Stand auf dem {market_name}"
        offer_description = vendor_offer_description(vendor)

        desc = f"<p>{vendor_name} ist beim {market_name} am {date_label} in {market_loc} dabei.</p>"
        if offer_description:
            desc += f"<p>Entdecken, genießen, mitnehmen: {offer_description}</p>"
        if full_address:
            desc += f"<p>Adresse: {full_address}</p>"
        if vendor.get("contactEmailAddress"):
            email = vendor["contactEmailAddress"]
            desc += f'<p><a href="mailto:{email}">{email}</a></p>'

        images = []
        if vendor.get("marketStallImageUrl"):
            images.append({"url": vendor["marketStallImageUrl"]})
        if vendor.get("logoFileUrl"):
            images.append({"url": vendor["logoFileUrl"]})
        if not images and market_image:
            images.append({"url": market_image})

        write_json(os.path.join(OUTPUT_DIR, f"070_wochenmarkt_{vendor_id}.json"), {
            "id":                 i,
            "title":              vendor_name,
            "summary":            summary,
            "description":        desc,
            "images":             images,
            "call_to_action_url": None,
            "published_at":       now_str,
        })

    print(f"Done. {vendor_count} vendors written for '{market_name}' on {date_label}.")


if __name__ == "__main__":
    main()
