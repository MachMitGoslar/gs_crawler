"""Biostadt Goslar: Infos rund um Bio (Teaser der Unterseiten) und der Bio-Einkaufsführer mit Detail-JSON je Ort."""
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from temporalio import activity
from temporalio.exceptions import ApplicationError

from activities import Outputs, render_template

CRAWLER_ID = "046_bio_stadt_goslar"
CARD_FILE = "046_bio_stadt_goslar_card.json"
ALLE_FILE = "046_bio_stadt_goslar_alle.json"
STANDORTE_FILE = "046_bio_stadt_goslar_standorte.json"
INDEX_HTML_FILE = "046_bio_stadt_goslar_index.html"
DETAIL_HTML_FILE = "046_bio_stadt_goslar_detail.html"

# JSON-Routing wie bei 070_wochenmarkt: card.json verlinkt auf alle.json,
# jeder Einkaufsführer-Eintrag in alle.json verlinkt auf eine eigene
# Detail-JSON-Datei (statt auf die HTML-Seiten unten).
BASE_URL = "https://crawler.goslar.app/crawler/046_bio_stadt_goslar"

# HTML-Index/Detail bleiben vorerst in der Hinterhand: werden weiterhin
# gebaut und aktuell gehalten, aber (noch) nicht verlinkt.
INDEX_HTML_URL = f"{BASE_URL}/{INDEX_HTML_FILE}"

SOURCE_URL = (
    "https://www.goslar.de/wirtschafts-und-zukunftsort/"
    "klima-umwelt-gewaesserschutz/umweltschutz/biostadt-goslar"
)

# Die 4 Unterseiten der Biostadt-Goslar-Seite: nur Teaser + Link raus,
# kein eigenes Detailelement (siehe Absprache).
ARTICLE_SLUGS = [
    "warum-bio",
    "wie-erkenne-ich-bio",
    "warum-sind-bio-lebensmittel-teurer",
    "veranstaltungen",
]

# Der auf der Seite verlinkte PDF-Bio-Einkaufsführer basiert auf dieser
# ArcGIS-Karte ("Bio Einkaufsführer"). Der FeatureServer ist öffentlich
# abfragbar und liefert strukturierte Daten statt PDF-Parsing.
ARCGIS_QUERY_URL = (
    "https://services3.arcgis.com/X0EQlGp2g40JN62M/arcgis/rest/services/"
    "Bio_Einkaufsführer_WFL1/FeatureServer/0/query"
)

TEASER_MAX_LENGTH = 260
ARCGIS_PARAMS = {"where": "1=1", "outFields": "*", "returnGeometry": "false", "f": "json"}
DETAIL_FILE_PATTERN = "046_bio_stadt_goslar_*.json"   # cleanup: Orte, die nicht mehr im Einkaufsführer stehen


def truncate_teaser(text):
    text = " ".join(text.split())
    if len(text) <= TEASER_MAX_LENGTH:
        return text
    cut = text[:TEASER_MAX_LENGTH].rsplit(" ", 1)[0]
    return cut.rstrip(",.;:") + "…"


def first_content_paragraph(main):
    for p in main.find_all("p"):
        text = " ".join(p.get_text(strip=True).split())
        if len(text) > 40:
            return text
    return ""


def first_content_image(main, page_url):
    img = main.find("img")
    if img and img.get("src"):
        return urljoin(page_url, img["src"])
    return None


def parse_hub(html):
    """Haupt-Seite Biostadt Goslar: Intro-Text + Banner-Bild."""
    soup = BeautifulSoup(html, "html.parser")
    main = soup.find("main") or soup
    return first_content_paragraph(main), first_content_image(main, SOURCE_URL)


def parse_articles(pages):
    """Die 4 Unterseiten als kurze Teaser-Kacheln mit Link zur Originalseite (nicht erreichbare fehlen)."""
    articles = []
    for index, slug in enumerate(ARTICLE_SLUGS, start=1):
        html = pages.get(slug)
        if not html:
            continue
        url = f"{SOURCE_URL}/{slug}"
        soup = BeautifulSoup(html, "html.parser")
        main = soup.find("main") or soup
        articles.append({
            "id": index,
            "slug": slug,
            "title": soup.title.get_text(strip=True) if soup.title else slug,
            "teaser": truncate_teaser(first_content_paragraph(main)),
            "image_url": first_content_image(main, url),
            "call_to_action_url": url,
        })
    return articles


def parse_einkaufsfuehrer(payload):
    """Bio-Einkaufsführer: Standorte aus der öffentlichen ArcGIS-Karte."""
    features = payload.get("features", [])

    items = []
    for feature in features:
        attrs = feature.get("attributes", {})
        name = (attrs.get("Name") or "").strip()
        if not name:
            continue

        category = (attrs.get("Kategorie") or "").strip()
        address = (attrs.get("Adresse") or "").strip() or None
        opening_hours = (attrs.get("Öffnungszeiten") or "").strip() or None
        website = (attrs.get("Website") or "").strip() or None
        image_url = (attrs.get("Foto") or "").strip() or None

        item_id = int(attrs.get("ID") or attrs.get("OBJECTID"))
        description = " · ".join(part for part in [category, address] if part)

        items.append(
            {
                "id": item_id,
                "title": name,
                "category": category or None,
                "address": address,
                "opening_hours": opening_hours,
                "website": website,
                "image_url": image_url,
                "description": description,
                # Für die HTML-Reserve-Ansicht (?id=...), siehe write_html().
                "call_to_action_url": f"{DETAIL_HTML_FILE}?id={item_id}",
            }
        )

    items.sort(key=lambda item: item["title"].lower())
    return items


def shop_detail_filename(item_id):
    return f"046_bio_stadt_goslar_{item_id}.json"


def build_top_index_entries(articles, shop_count, banner_image_url, published_at):
    """Flache Liste für alle.json: Artikel-Teaser (Link raus) + eine Kachel
    'Bio-Einkaufsführer', die auf die eigene Standorte-Index-Datei verlinkt."""
    entries = []

    for article in articles:
        entries.append(
            {
                "id": f"artikel-{article['slug']}",
                "title": article["title"],
                "description": article["teaser"],
                "image_url": article["image_url"],
                "call_to_action_url": article["call_to_action_url"],
                "published_at": published_at,
            }
        )

    entries.append(
        {
            "id": "einkaufsfuehrer",
            "title": "Bio-Einkaufsführer",
            "description": f"{shop_count} Orte in und um Goslar, an denen Sie Bio-Lebensmittel kaufen können.",
            "image_url": banner_image_url,
            "call_to_action_url": "https://goslar.maps.arcgis.com/apps/instant/sidebar/index.html?appid=17912453a9f34f748f28252602e41d15&center=10.4386;51.915&level=10",
            # Preparation for Stacked Index View
            # "call_to_action_url": f"{BASE_URL}/{STANDORTE_FILE}",
            "published_at": published_at,
        }
    )

    return entries


def build_standorte_index(shops, published_at):
    """Eigene Index-Datei nur für die Bio-Einkaufsführer-Standorte, jeweils
    mit Link auf ihre eigene Detail-JSON-Datei — Routing wie bei 070_wochenmarkt."""
    return [
        {
            "id": shop["id"],
            "title": shop["title"],
            "description": shop["description"],
            "image_url": shop["image_url"],
            "call_to_action_url": f"{BASE_URL}/{shop_detail_filename(shop['id'])}",
            "published_at": published_at,
        }
        for shop in shops
    ]


def build_shop_detail(shop, published_at):
    parts = [
        f"<p>{shop['title']} ist Teil des Bio-Einkaufsführers Goslar"
        + (f" ({shop['category']})" if shop["category"] else "")
        + ".</p>"
    ]
    if shop["address"]:
        parts.append(f"<p>Adresse: {shop['address']}</p>")
    if shop["opening_hours"]:
        parts.append(f"<p>Öffnungszeiten: {shop['opening_hours']}</p>")

    images = [{"url": shop["image_url"]}] if shop["image_url"] else []

    return {
        "id": shop["id"],
        "title": shop["title"],
        "summary": shop["description"],
        "description": "".join(parts),
        "images": images,
        "call_to_action_url": shop["website"],
        "published_at": published_at,
    }


def build_html_bundle(intro, banner_image_url, articles, shops, shop_count, published_at):
    """Datenstruktur für die HTML-Reserve-Ansicht (Index+Detail mit UI-Kit)."""
    map_text = (
        f"Aktuell listet der Bio-Einkaufsführer {shop_count} Orte in und um Goslar, "
        "an denen Sie Bio-Lebensmittel kaufen können."
    )
    return {
        "title": "Biostadt Goslar",
        "intro": intro,
        "image_url": banner_image_url,
        "source_url": SOURCE_URL,
        "artikel": articles,
        "einkaufsfuehrer": {
            "count": shop_count,
            "map_text": map_text,
            "items": shops,
        },
        "published_at": published_at,
    }


@dataclass
class Sources:
    hub_html: str
    article_pages: dict[str, str | None] = field(default_factory=dict)   # slug -> HTML, None if unreachable
    einkaufsfuehrer: dict = field(default_factory=dict)                  # ArcGIS query result


@activity.defn
def build_biostadt(sources: Sources) -> Outputs:
    intro, banner_image_url = parse_hub(sources.hub_html)
    articles = parse_articles(sources.article_pages)
    shops = parse_einkaufsfuehrer(sources.einkaufsfuehrer)
    if not shops:
        # Previously a silent stop; retried, then red without overwriting the previous files
        raise ApplicationError("ArcGIS lieferte keine Einkaufsführer-Einträge", type="NoEntries")

    shop_count = len(shops)
    published_at = datetime.now().strftime("%Y-%m-%dT%H:%M")
    # JSON-Routing wie 070_wochenmarkt: card -> alle -> standorte -> Detail je Ort
    json_files = {
        CARD_FILE: {
            "title": "Biostadt Goslar",
            "description": f"Bio-Einkaufsführer mit aktuell {shop_count} Orten sowie Infos rund um Bio in Goslar.",
            "image_url": banner_image_url,
            "call_to_action_url": f"{BASE_URL}/{ALLE_FILE}",
            "published_at": published_at,
        },
        ALLE_FILE: build_top_index_entries(articles, shop_count, banner_image_url, published_at),
        STANDORTE_FILE: build_standorte_index(shops, published_at),
    }
    json_files |= {shop_detail_filename(shop["id"]): build_shop_detail(shop, published_at) for shop in shops}

    # HTML-Ansicht in der Hinterhand (nicht verlinkt, aber aktuell)
    bundle = build_html_bundle(intro, banner_image_url, articles, shops, shop_count, published_at)
    text_files = {name: render_template(CRAWLER_ID, name, {"BIOSTADT_JSON": bundle}) for name in (INDEX_HTML_FILE, DETAIL_HTML_FILE)}
    activity.logger.info(f"{len(articles)} Artikel, {shop_count} Orte")
    return Outputs(CRAWLER_ID, json_files=json_files, text_files=text_files)
