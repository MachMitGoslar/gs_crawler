"""Wochenmarkt Goslar: nächster Markttermin mit den angemeldeten Ständen (HSP-Markets-API, OAuth client credentials)."""
from datetime import UTC, datetime
from html import escape
from zoneinfo import ZoneInfo

from temporalio import activity

from activities import Fetch, Outputs, get

CRAWLER_ID = "070_wochenmarkt"
TOKEN_URL = "https://backend.goslar-id.ceconsoft.de/connect/token"
SCOPE = "markets.read"
EVENTS_URL = "https://external-gateway.hsp.ceconsoft.de/api/external/market-events/upcoming"
ATTENDANCES_URL = "https://external-gateway.hsp.ceconsoft.de/api/external/market-events/{id}/attendances"

BASE_URL = "https://crawler.goslar.app/crawler/070_wochenmarkt"
CARD_FILE = "070_wochenmarkt_card.json"
ALLE_FILE = "070_wochenmarkt_alle.json"
DETAIL_FILE_PATTERN = "070_wochenmarkt_*.json"   # cleanup: stands of earlier market days

DAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni",
          "Juli", "August", "September", "Oktober", "November", "Dezember"]
LOCAL_TIMEZONE = ZoneInfo("Europe/Berlin")


@activity.defn
def fetch_market() -> dict | None:
    """Token, next market day and its stands in one step: the OAuth token is a secret and must not leave
    this activity. Returns None if no market day is planned."""
    token = get(Fetch(
        TOKEN_URL,
        method="POST",
        form_body={"grant_type": "client_credentials", "scope": SCOPE},
        secret_form={"client_id": "WOCHENMARKT_CLIENT_ID", "client_secret": "WOCHENMARKT_CLIENT_SECRET"},
        timeout_seconds=20,
    )).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}

    events = get(Fetch(EVENTS_URL, headers=auth, timeout_seconds=20)).json()
    if not events:
        return None
    event = events[0]   # the API sorts ascending: the next market day
    attendances = get(Fetch(ATTENDANCES_URL.replace("{id}", str(event["id"])), headers=auth, timeout_seconds=20)).json()
    activity.logger.info(f"Markttermin {event.get('start')}: {len(attendances)} Stände")
    return {"event": event, "attendances": attendances}


def parse_dt(iso_str: str) -> datetime:
    """Parse an API UTC datetime and convert it to German local time."""
    dt = datetime.fromisoformat(iso_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(LOCAL_TIMEZONE)


def german_date(dt: datetime) -> str:
    return f"{DAYS[dt.weekday()]}, {dt.day}. {MONTHS[dt.month - 1]} {dt.year}"


def vendor_address(vendor: dict) -> tuple[str, str]:
    street = " ".join(p for p in [vendor.get("street", ""), vendor.get("houseNumber", "")] if p).strip()
    city = " ".join(p for p in [vendor.get("zip", ""), vendor.get("city", "")] if p).strip()
    return street, city


def vendor_offer_description(vendor: dict) -> str:
    # Previously crashed the whole run as soon as one stand had no description
    return (vendor.get("offerDescription") or "").strip()


def vendor_image_url(vendor: dict, market_image: str | None) -> str | None:
    return vendor.get("marketStallImageUrl") or vendor.get("logoFileUrl") or market_image


@activity.defn
def build_unavailable(description: str) -> Outputs:
    """Explicit 'no data' state instead of outdated stands."""
    now_str = datetime.now().isoformat(sep="T", timespec="minutes")
    card = {"title": "Wochenmarkt Goslar", "description": description, "image_url": None,
            "call_to_action_url": None, "published_at": now_str}
    return Outputs(CRAWLER_ID, json_files={CARD_FILE: card, ALLE_FILE: []})


@activity.defn
def build_market(data: dict) -> Outputs:
    now_str = datetime.now().isoformat(sep="T", timespec="minutes")
    event, attendances = data["event"], data["attendances"]
    market = event.get("market") or {}
    start_dt, end_dt = parse_dt(event["start"]), parse_dt(event["end"])
    market_name = market.get("name") or "Wochenmarkt Goslar"
    market_image = market.get("imageFileUrl")
    market_loc = market.get("location") or "Goslar"
    date_label = german_date(start_dt)
    time_range = f"{start_dt.strftime('%H:%M')}–{end_dt.strftime('%H:%M')} Uhr"

    card_desc = f"{market_name} am {date_label}, {time_range} auf dem {market_loc}."
    if attendances:
        card_desc += f" {len(attendances)} Stände erwarten euch."
    files = {CARD_FILE: {
        "title": f"{market_name} – {date_label}",
        "description": card_desc,
        "image_url": market_image,
        "call_to_action_url": f"{BASE_URL}/{ALLE_FILE}",
        "published_at": now_str,
    }}

    index = []
    for i, vendor in enumerate(attendances, start=1):
        vendor_id = vendor["id"]
        vendor_name = vendor.get("name") or "Unbekannter Stand"
        street, city = vendor_address(vendor)
        full_address = ", ".join(p for p in [street, city] if p)
        offer_description = vendor_offer_description(vendor)
        index.append({
            "id": i,
            "title": vendor_name,
            "description": ". ".join(p for p in [
                f"Wir haben für euch: {offer_description}" if offer_description else "",
                full_address or market_loc,
            ] if p),
            "image_url": vendor_image_url(vendor, market_image),
            "call_to_action_url": f"{BASE_URL}/070_wochenmarkt_{vendor_id}.json",
            "published_at": now_str,
        })

        # The detail description is HTML; everything the stands enter themselves is escaped
        desc = f"<p>{escape(vendor_name)} ist beim {escape(market_name)} am {date_label} in {escape(market_loc)} dabei.</p>"
        if offer_description:
            desc += f"<p>Entdecken, genießen, mitnehmen: {escape(offer_description)}</p>"
        if full_address:
            desc += f"<p>Adresse: {escape(full_address)}</p>"
        if vendor.get("contactEmailAddress"):
            email = escape(vendor["contactEmailAddress"], quote=True)
            desc += f'<p><a href="mailto:{email}">{email}</a></p>'
        images = [{"url": vendor[key]} for key in ("marketStallImageUrl", "logoFileUrl") if vendor.get(key)]
        if not images and market_image:
            images.append({"url": market_image})
        files[f"070_wochenmarkt_{vendor_id}.json"] = {
            "id": i,
            "title": vendor_name,
            "summary": full_address or f"Stand auf dem {market_name}",
            "description": desc,
            "images": images,
            "call_to_action_url": None,
            "published_at": now_str,
        }
    files[ALLE_FILE] = index
    return Outputs(CRAWLER_ID, json_files=files)
