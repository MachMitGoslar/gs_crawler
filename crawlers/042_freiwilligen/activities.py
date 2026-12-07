"""Freiwilligenagentur Goslar: aktive Angebote aus Freinet als Card, Liste und HTML-Seiten."""
import random
import re
from datetime import datetime
from html import unescape

from bs4 import BeautifulSoup
from temporalio import activity
from temporalio.exceptions import ApplicationError

from activities import Outputs, render_template

CRAWLER_ID = "042_freiwilligen"
PORTAL_ID = "114"
AGENCY_ID = "25"
MATCHING_URL = "https://www.freinet-online.de/query/api/portal/v1/MatchingServiceEndpoint.php"
# The API key goes as query parameter accessKey; the workflow only names the variable (see workflow.py)
API_KEY_ENV = "FREIWILLIGEN_AGENTUR_API_KEY"
DETAIL_URL_TEMPLATE = (
    "https://www.freinet-online.de/query/iframe/print.php"
    f"?agid={AGENCY_ID}&styleid=2&frametyp=2&do=go&submit=Suchen&hideund=1&detail={{angebot_id}}"
)
INDEX_HTML_FILE = "042_freiwilligenagentur_index.html"
DETAIL_HTML_FILE = "042_freiwilligenagentur_detail.html"
INDEX_HTML_URL = f"https://crawler.goslar.app/crawler/042_freiwilligen/{INDEX_HTML_FILE}"
CARD_FILE = "042-freiwilligenagentur.json"
ALLE_FILE = "042-freiwilligenagentur-alle.json"


def get_tag_text(node, tag_name):
    tag = node.find(tag_name)
    if tag is None:
        return ""
    return " ".join(tag.stripped_strings).strip()


def normalize_whitespace(value):
    return " ".join(value.split()).strip()


def normalize_description(value):
    value = re.sub(r"<[^>]+>", " ", unescape(value or ""))
    return normalize_whitespace(value)


def unix_to_iso8601(timestamp_text, fallback):
    timestamp_text = (timestamp_text or "").strip()
    if not timestamp_text:
        return fallback

    try:
        timestamp = int(timestamp_text)
    except ValueError:
        return fallback

    if timestamp <= 0:
        return fallback

    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%dT%H:%M")


def build_offer_entry(offer, fallback_timestamp):
    offer_id = offer.get("angebotsid") or offer.get("angebotsId")
    if not offer_id:
        return None

    title = normalize_whitespace(get_tag_text(offer, "angebotsname"))
    if not title:
        return None

    short_description = normalize_description(get_tag_text(offer, "kurz_beschreibung"))
    full_description = normalize_description(get_tag_text(offer, "beschreibung"))
    description = short_description or full_description

    organization = normalize_whitespace(get_tag_text(offer, "einrichtungsname"))
    place_parts = [
        normalize_whitespace(get_tag_text(offer, "plz")),
        normalize_whitespace(get_tag_text(offer, "ort")),
    ]
    location = " ".join(part for part in place_parts if part).strip()

    if organization and location:
        description = f"{description} ({organization}, {location})" if description else f"{organization}, {location}"
    elif organization:
        description = f"{description} ({organization})" if description else organization
    elif location:
        description = f"{description} ({location})" if description else location

    description = normalize_description(description)

    avatar = normalize_whitespace(get_tag_text(offer, "avatar"))
    published_at = unix_to_iso8601(get_tag_text(offer, "bearbeitet"), fallback_timestamp)
    if published_at == fallback_timestamp:
        published_at = unix_to_iso8601(get_tag_text(offer, "erstellt"), fallback_timestamp)

    print_url = DETAIL_URL_TEMPLATE.format(angebot_id=offer_id)

    return {
        "id": int(offer_id),
        "title": title,
        "description": description,
        "short_description": short_description,
        "full_description": full_description,
        "organization": organization or None,
        "location": location or None,
        "image_url": avatar or None,
        "call_to_action_url": f"{DETAIL_HTML_FILE}?id={offer_id}",
        "print_url": print_url,
        "published_at": published_at,
    }


def parse_offers(xml_text):
    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M")
    soup = BeautifulSoup(xml_text, "xml")
    offers = []
    offer_ids = []

    for offer in soup.find_all("angebot"):
        entry = build_offer_entry(offer, now_iso)
        if entry is None:
            continue
        offers.append(entry)
        offer_ids.append(entry["id"])

    return offers, offer_ids


def format_offer_count(offer_count):
    if offer_count == 1:
        return "1 Angebot zur ehrenamtlichen Unterstützung"
    return f"{offer_count} Angebote zur ehrenamtlichen Unterstützung"


def build_card(offer_count, published_at):
    return {
        "title": "Freiwilligenagentur",
        "description": format_offer_count(offer_count),
        "image_url": None,
        "call_to_action_url": INDEX_HTML_URL,
        "published_at": published_at,
        "widget_type": None,
    }


@activity.defn
def build_offers(xml_text: str) -> Outputs:
    offers, offer_ids = parse_offers(xml_text)
    if not offer_ids:
        # Retried, then red without overwriting the previous files
        raise ApplicationError("Freinet lieferte keine Angebote", type="NoEntries")

    featured_offer = random.choice(offers)
    ordered_index = [featured_offer] + [offer for offer in offers if offer["id"] != featured_offer["id"]]
    latest_published_at = max(offer["published_at"] for offer in offers)
    activity.logger.info(f"{len(offers)} aktive Freinet-Angebote")
    return Outputs(
        CRAWLER_ID,
        json_files={CARD_FILE: build_card(len(offers), latest_published_at), ALLE_FILE: ordered_index},
        text_files={name: render_template(CRAWLER_ID, name, {"OFFERS_JSON": ordered_index})
                    for name in (INDEX_HTML_FILE, DETAIL_HTML_FILE)},
    )
