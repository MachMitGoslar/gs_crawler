"""Goslarer SC 08, 1. Herren (www.gsc08.de, ClubShare): kommende Spiele, Kader und News.

Die Seite liefert alles serverseitig als HTML mit festen BEM-Klassen (match-row__*, player-column__*,
news-row-column__*); eine öffentliche JSON-API gibt es nicht. Die Spieldaten selbst stammen aus dem DFB-Datenservice,
den ClubShare einbindet.
"""
import re
from html import escape
from datetime import date, datetime
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from temporalio import activity
from temporalio.exceptions import ApplicationError

from activities import Fetch, get

CRAWLER_ID = "108_gsc08"
SITE_URL = "https://www.gsc08.de"
TEAM_URL = f"{SITE_URL}/herren/die-erste"
MATCHES_URL = f"{TEAM_URL}/team-spiele"
SQUAD_URL = f"{TEAM_URL}/team-kader"
NEWS_URL = f"{SITE_URL}/nachrichten/1-mannschaft"
BASE_URL = f"https://crawler.goslar.app/crawler/{CRAWLER_ID}"

# Die App hat drei JSON-Ansichten: Kachel → Index → Detailseite. Eine call_to_action_url auf ein JSON öffnet die
# nächste Ansicht, jede andere URL den Browser. Index → Index kann die App (noch) nicht, daher ist der Kader eine
# Detailseite. Kachel → Übersicht (Spiele, Kader, News) → je Eintrag eine Detailseite.
CARD_FILE = f"{CRAWLER_ID}.json"
INDEX_FILE = f"{CRAWLER_ID}_alle.json"
SQUAD_FILE = f"{CRAWLER_ID}_kader.json"
DETAIL_FILE = CRAWLER_ID + "_{id}.json"
DETAIL_FILE_PATTERN = f"{CRAWLER_ID}_[0-9]*.json"   # cleanup: Detailseiten, die es nicht mehr gibt
MATCHES_IN_INDEX = 5
# Die Kachel wechselt je 3-Stunden-Fenster (ein Lauf je Fenster, siehe schedule): nächstes Spiel, neueste News, Spieler

CLUB_NAME = "Goslarer SC 08"
OWN_CLUB = "goslarer"            # erkennt „Goslarer SC“ und „Goslarer Sport Club von 1908 e.V.“
NEWS_LIMIT = 12                  # neueste Artikel, für jeden wird die Artikelseite für den Teaser geladen
TEASER_MAX_LENGTH = 240
# Geburtsdaten stehen im Profil, gehen aber bewusst nicht in die App (Datensparsamkeit)
PROFILE_SKIP = {"geburtsdatum"}

LOCAL_TIMEZONE = ZoneInfo("Europe/Berlin")
MONTHS = {"jan": 1, "feb": 2, "mär": 3, "mar": 3, "apr": 4, "mai": 5, "jun": 6,
          "jul": 7, "aug": 8, "sep": 9, "okt": 10, "nov": 11, "dez": 12}


def clean(text):
    return " ".join((text or "").split())


def text_of(node, selector):
    found = node.select_one(selector) if node else None
    return clean(found.get_text(" ")) if found else ""


def absolute(url):
    return urljoin(SITE_URL, url) if url else ""


def truncate(text, limit=TEASER_MAX_LENGTH):
    text = clean(text)
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",.;:–-") + "…"


def now_local():
    return datetime.now(LOCAL_TIMEZONE)


# --- Spiele ---------------------------------------------------------------------------------------------------

def parse_match_date(text):
    """„29. Nov. 2026“, „02. März 2025“, „03. Juli 2026“ → date."""
    match = re.match(r"(\d{1,2})\.\s*([A-Za-zÄÖÜäöü]+)\.?\s*(\d{4})", clean(text))
    if not match:
        return None
    month = MONTHS.get(match.group(2)[:3].lower())
    if not month:
        return None
    try:
        return date(int(match.group(3)), month, int(match.group(1)))
    except ValueError:
        return None


def parse_time(text):
    match = re.search(r"(\d{1,2}):(\d{2})", text or "")
    return f"{int(match.group(1)):02d}:{match.group(2)}" if match else None


def club(container):
    """Ein Verein der mobilen Ansicht: kurzer und voller Name, Mannschaft, Logo."""
    logo = container.select_one("img.match-row__club-logo")
    short = text_of(container, ".club-name--mobile")
    full = text_of(container, ".club-name--default") or short
    logo_url = absolute(logo.get("src")) if logo else ""
    return {
        "name": full,
        "short_name": short or full,
        "team": text_of(container, ".match-row__club-team-name"),
        # Platzhalter-Logo von ClubShare zählt nicht als Bild
        "logo_url": "" if logo_url.endswith("default-club-logo.svg") else logo_url,
    }


def parse_match_row(row):
    desktop = row.select_one(".match-row__container:not(.match-row__container--mobile)")
    mobile = row.select_one(".match-row__container--mobile")
    if not desktop or not mobile:
        return None
    day = parse_match_date(text_of(mobile, ".match-row__date"))
    clubs = [club(c) for c in mobile.select(".match-row__clubs-result > .match-row__club-container")]
    if not day or len(clubs) != 2:
        return None
    home, away = clubs
    is_home = OWN_CLUB in (home["name"] + " " + home["short_name"]).lower()
    if not is_home and OWN_CLUB not in (away["name"] + " " + away["short_name"]).lower():
        return None
    time = parse_time(text_of(mobile, ".match-row__time"))
    note = text_of(mobile.select_one(".match-row__datetime"), ".text--small")   # z. B. „nicht terminiert“

    league = desktop.select_one(".match-row__league-place")
    competition = text_of(league, ".match-row__league")
    # Vor dem Wettbewerb steht bei Liga- und Pokalspielen der Spieltag bzw. die Runde
    round_name = ""
    if league:
        texts = [clean(div.get_text(" ")) for div in league.find_all("div", recursive=False)
                 if "match-row__league" not in (div.get("class") or []) and "match-row__place" not in (div.get("class") or [])]
        round_name = next((t for t in texts if t and t != competition), "")
    place_link = desktop.select_one(".match-row__place__link")
    venue = clean(place_link.get_text()) if place_link else text_of(desktop, ".match-row__place")
    address = ""
    if place_link and place_link.get("href"):
        address = clean(parse_qs(urlparse(place_link["href"]).query).get("q", [""])[0])
    result = text_of(mobile, ".match-row__result-main")
    detail = row.select_one("a.match-row__detail-link")
    opponent = away if is_home else home
    return {
        "date": day.isoformat(),
        "time": time,
        "note": note,
        "competition": competition,
        "round": round_name,
        "home": is_home,
        "opponent": opponent["name"],
        "opponent_short": opponent["short_name"],
        "opponent_team": opponent["team"],
        "opponent_logo_url": opponent["logo_url"],
        "home_team": home["short_name"],
        "away_team": away["short_name"],
        "venue": venue,
        "venue_address": address,
        "result": result if re.match(r"^\d+\s*:\s*\d+$", result) else "",
        "url": absolute(detail.get("href")) if detail else MATCHES_URL,
    }


@activity.defn
def parse_matches(html: str) -> list[dict[str, Any]]:
    """Spielplan → kommende Spiele (heute oder später, ohne Ergebnis), aufsteigend nach Termin."""
    rows = BeautifulSoup(html, "html.parser").select(".match-table .match-row")
    matches = [m for m in (parse_match_row(row) for row in rows) if m]
    if not matches:
        raise ApplicationError(f"{MATCHES_URL}: keine Spiele (.match-row), Seite umgebaut?", type="NoEntries")
    today = now_local().date().isoformat()
    upcoming = [m for m in matches if m["date"] >= today and not m["result"]]
    upcoming.sort(key=lambda m: (m["date"], m["time"] or "99:99"))
    activity.logger.info(f"{len(matches)} Spiele im Spielplan, {len(upcoming)} kommende")
    return upcoming


# --- Kader ----------------------------------------------------------------------------------------------------

def parse_squad_page(html):
    soup = BeautifulSoup(html, "html.parser")
    players = []
    for group in soup.select(".team-player-container"):
        heading = text_of(group, "h2")
        for card in group.select(".player-column"):
            first = text_of(card, ".player-column__firstname")
            last = text_of(card, ".player-column__surname")
            if not (first or last):
                continue
            image = card.select_one("img.player-column__image")
            link = card.select_one("a.player-column__stretched-link")
            number = text_of(card, ".player-column__number")
            players.append({
                "name": clean(f"{first} {last}"),
                "first_name": first,
                "last_name": last,
                "number": int(number) if number.isdigit() else None,
                # „Weitere Spieler“ ist keine Position
                "position": text_of(card, ".player-column__position") or ("" if heading == "Weitere Spieler" else heading),
                "image_url": absolute(image.get("src")) if image else "",
                "profile_url": absolute(link.get("href")) if link else "",
            })
    return players


def parse_profile(html):
    """Steckbrief eines Spielers als Liste {label, value}, ohne Geburtsdatum."""
    info = []
    for item in BeautifulSoup(html, "html.parser").select(".player-detail-profile-info__item"):
        parts = [clean(p.get_text(" ")) for p in item.find_all("p")]
        if len(parts) >= 2 and parts[0] and parts[1] and parts[0].lower() not in PROFILE_SKIP:
            info.append({"label": parts[0], "value": parts[1]})
    return info


@activity.defn
def load_squad(html: str) -> list[dict[str, Any]]:
    """Kaderseite → Spieler; die Profilseiten (Größe, Spitzname …) werden hier geladen und gleich reduziert."""
    players = parse_squad_page(html)
    if not players:
        raise ApplicationError(f"{SQUAD_URL}: kein Spieler (.player-column), Seite umgebaut?", type="NoEntries")
    for player in players:
        player["info"] = []
        if not player["profile_url"]:
            continue
        try:
            player["info"] = parse_profile(get(Fetch(player["profile_url"], timeout_seconds=20)).text)
        except ApplicationError as error:
            # Ein fehlendes Profil kostet nur die Zusatzangaben, nicht den Lauf
            activity.logger.warning(f"Profil {player['name']}: {error}")
    activity.logger.info(f"{len(players)} Spieler im Kader")
    return players


# --- News -----------------------------------------------------------------------------------------------------

def parse_news_page(html):
    articles = []
    for card in BeautifulSoup(html, "html.parser").select("a.news-row-column"):
        title = text_of(card, ".news-row-column__title") or clean(card.get("title"))
        try:
            published = datetime.strptime(text_of(card, ".news-row-column__createdAt"), "%d.%m.%Y").date()
        except ValueError:
            published = None
        image = card.select_one(".news-row-column__image img")
        href = absolute(card.get("href"))
        if title and href:
            articles.append({
                "title": title,
                "date": published.isoformat() if published else "",
                "category": text_of(card, ".news-row-column__category-text"),
                "image_url": absolute(image.get("src")) if image else "",
                "url": href,
            })
    return articles


def paragraph_html(node):
    """Absatz als HTML für die Detailseite: nur Text (escaped) und Zeilenumbrüche, kein Markup der Quelle."""
    lines = [clean(line) for line in node.get_text("\n").split("\n")]
    return "<br>".join(escape(line) for line in lines if line)


def parse_article(html):
    """Teaser, Artikeltext als einfaches HTML, Bilder und Autor."""
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one(".news-article-detail__components")
    for br in body.find_all("br") if body else []:
        br.replace_with("\n")
    blocks = [b for b in (body.find_all(["p", "li", "h2", "h3", "h4"]) if body else [])]
    paragraphs = [paragraph_html(b) for b in blocks]
    image = soup.select_one("meta[property='og:image']")
    images = [image.get("content", "")] if image and image.get("content") else []
    images += [absolute(img.get("src")) for img in (body.find_all("img") if body else []) if img.get("src")]
    return {
        "teaser": truncate(" ".join(clean(b.get_text(" ")) for b in blocks)),
        "body_html": "".join(f"<p>{p}</p>" for p in paragraphs if p),
        "author": text_of(soup, ".news-article-detail__author"),
        "images": list(dict.fromkeys(images)),
    }


@activity.defn
def load_news(html: str) -> list[dict[str, Any]]:
    """Newsliste der 1. Mannschaft → neueste Artikel mit Teaser (aus der Artikelseite)."""
    articles = parse_news_page(html)[:NEWS_LIMIT]
    if not articles:
        raise ApplicationError(f"{NEWS_URL}: keine Artikel (.news-row-column), Seite umgebaut?", type="NoEntries")
    for article in articles:
        article.update(teaser="", body_html="", author="", images=[])
        try:
            article.update(parse_article(get(Fetch(article["url"], timeout_seconds=20)).text))
        except ApplicationError as error:
            activity.logger.warning(f"Artikel {article['url']}: {error}")
    activity.logger.info(f"{len(articles)} Artikel, neuester vom {articles[0]['date']}")
    return articles


# --- Ausgaben -------------------------------------------------------------------------------------------------

def weekday_date(iso_date):
    day = date.fromisoformat(iso_date)
    weekday = ["Mo.", "Di.", "Mi.", "Do.", "Fr.", "Sa.", "So."][day.weekday()]
    return f"{weekday} {day:%d.%m.%Y}"


def match_title(match):
    return f"{match['home_team']} – {match['away_team']}"


def match_description(match):
    when = weekday_date(match["date"])
    when += f", {match['time']} Uhr" if match["time"] else f" ({match['note'] or 'Uhrzeit offen'})"
    parts = [when, match["competition"] + (f" · {match['round']}" if match["round"] else "")]
    parts.append(("Heimspiel" if match["home"] else "Auswärtsspiel") + (f" · {match['venue']}" if match["venue"] else ""))
    return " · ".join(p for p in parts if p)


def player_description(player):
    number = f"Nr. {player['number']} · " if player["number"] is not None else ""
    details = " · ".join(f"{i['label']}: {i['value']}" for i in player["info"])
    return number + (player["position"] or "Spieler") + (f" · {details}" if details else "")


def entry(title, description, image_url, url, published_at):
    """Kachel bzw. Index-Eintrag im Format der App."""
    return {"title": title, "description": description, "image_url": image_url or "",
            "call_to_action_url": url, "published_at": published_at}


def detail(number, title, summary, description_html, images, url, published_at):
    """Detailseite im Format der App. Sie wertet call_to_action_url hier nicht aus, daher steht der Link zur
    Website am Ende der description."""
    if url:
        description_html += f'<p><a href="{escape(url)}">Zur Website</a></p>'
    return {"id": number, "title": title, "summary": summary, "description": description_html,
            "images": [{"url": u} for u in images if u], "call_to_action_url": None,
            "published_at": published_at}


def match_detail(number, match, published_at):
    when = weekday_date(match["date"]) + (f", {match['time']} Uhr" if match["time"] else "")
    rows = [f"<p><strong>{escape(when)}</strong>" + (f" ({escape(match['note'])})" if match["note"] else "") + "</p>",
            f"<p>{escape(match['competition'])}" + (f" · {escape(match['round'])}" if match["round"] else "") + "</p>",
            f"<p>{'Heimspiel' if match['home'] else 'Auswärtsspiel'} gegen {escape(match['opponent'])}"
            + (f" ({escape(match['opponent_team'])})" if match["opponent_team"] else "") + "</p>"]
    if match["venue"]:
        rows.append(f"<p>Spielort: {escape(match['venue'])}"
                    + (f", {escape(match['venue_address'])}" if match["venue_address"] else "") + "</p>")
    rows.append("<p>Aufstellung, Liveticker und Ergebnis im Matchcenter auf gsc08.de.</p>")
    summary = " · ".join(p for p in [when, match["venue"]] if p)
    return detail(number, match_title(match), summary, "".join(rows), [match["opponent_logo_url"]], match["url"],
                  published_at)


def news_detail(number, article, published_at):
    byline = " · ".join(p for p in [article["date"] and date.fromisoformat(article["date"]).strftime("%d.%m.%Y"),
                                    article["author"]] if p)
    body = article["body_html"] or f"<p>{escape(article['teaser'])}</p>"
    return detail(number, article["title"], byline, body, article["images"] or [article["image_url"]], article["url"],
                  published_at)


def squad_detail(number, squad, published_at):
    """Der ganze Kader auf einer Detailseite, nach Position gruppiert; Fotos als Bildergalerie."""
    groups = {}
    for player in squad:
        groups.setdefault(player["position"] or "Weitere Spieler", []).append(player)
    html = []
    for position, players in groups.items():
        html.append(f"<h3>{escape(position)}</h3>")
        for p in players:
            number_text = f"{p['number']} · " if p["number"] is not None else ""
            details = ", ".join(f"{i['label']} {i['value']}" for i in p["info"])
            html.append(f"<p><strong>{escape(number_text + p['name'])}</strong>"
                        + (f"<br>{escape(details)}" if details else "") + "</p>")
    summary = f"{len(squad)} Spieler der 1. Herren"
    return detail(number, "Der Kader der 1. Herren", summary, "".join(html), [p["image_url"] for p in squad],
                  SQUAD_URL, published_at)


def build_files(matches, squad, news, now):
    """Kachel, Übersicht und Detailseiten. Reihenfolge der Übersicht: kommende Spiele, Kader, News."""
    published_at = now.strftime("%Y-%m-%dT%H:%M")
    index, details = [], {}

    def add(item, page, detail_file=None):
        number = len(index) + 1
        name = detail_file or DETAIL_FILE.format(id=number)
        details[name] = page(number)
        index.append({"id": number} | item | {"call_to_action_url": f"{BASE_URL}/{name}"})

    for m in matches[:MATCHES_IN_INDEX]:
        add(entry(match_title(m), match_description(m), m["opponent_logo_url"], "", published_at),
            lambda n, m=m: match_detail(n, m, published_at))
    if not matches:
        index.append({"id": 1} | entry("Derzeit keine Spiele angesetzt",
                                       "Spielplan und Ergebnisse der 1. Herren auf gsc08.de.", "", MATCHES_URL,
                                       published_at))
    positions = list(dict.fromkeys(p["position"] for p in squad if p["position"]))
    add(entry("Der Kader der 1. Herren", f"{len(squad)} Spieler: {', '.join(positions)}",
              next((p["image_url"] for p in squad if p["image_url"]), ""), "", published_at),
        lambda n: squad_detail(n, squad, published_at), SQUAD_FILE)
    for a in news:
        a_published = f"{a['date']}T00:00" if a["date"] else published_at
        add(entry(a["title"], a["teaser"], a["image_url"], "", a_published),
            lambda n, a=a, ap=a_published: news_detail(n, a, ap))
    return {CARD_FILE: build_card(matches, squad, news, now), INDEX_FILE: index} | details


def build_card(matches, squad, news, now):
    """Kachel: wechselt je 3-Stunden-Fenster zwischen nächstem Spiel, neuester News und einem Spieler.
    Text + Bild: der Titel ist nur die inhaltliche Markierung, die eigentliche Überschrift steht in der description."""
    published_at = now.strftime("%Y-%m-%dT%H:%M")
    index_url = f"{BASE_URL}/{INDEX_FILE}"
    options = []
    if matches:
        m = matches[0]
        options.append(entry("Nächstes Spiel", f"{match_title(m)}: {match_description(m)}", m["opponent_logo_url"],
                             index_url, published_at))
    if news:
        a = news[0]
        teaser = f"{a['title']}: {a['teaser']}" if a["teaser"] else a["title"]
        options.append(entry("Neues von der 1. Herren", teaser, a["image_url"], index_url, published_at))
    with_photo = [p for p in squad if p["image_url"]]
    if with_photo:
        # Ein Spieler pro Tag, damit die Kachel nicht bei jedem Lauf einen anderen zeigt
        p = with_photo[now.timetuple().tm_yday % len(with_photo)]
        options.append(entry("Im Kader", f"{p['name']}: {player_description(p)}", p["image_url"], index_url,
                             published_at))
    entry_item = options[(now.hour // 3) % len(options)]
    entry_item["title"] = "GSC-Fancard: " + entry_item["title"]
    return entry_item


@activity.defn
def build_gsc08(matches: list[dict[str, Any]], squad: list[dict[str, Any]], news: list[dict[str, Any]]) -> dict[str, Any]:
    return build_files(matches, squad, news, now_local())
