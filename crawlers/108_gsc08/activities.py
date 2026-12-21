"""Goslarer SC 08, 1. Herren (www.gsc08.de, ClubShare): kommende Spiele, Kader und News.

Die Seite liefert alles serverseitig als HTML mit festen BEM-Klassen (match-row__*, player-column__*,
news-row-column__*); eine öffentliche JSON-API gibt es nicht. Die Spieldaten selbst stammen aus dem DFB-Datenservice,
den ClubShare einbindet.
"""
import re
from datetime import date, datetime
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from temporalio import activity
from temporalio.exceptions import ApplicationError

from activities import Fetch, Outputs, get

CRAWLER_ID = "108_gsc08"
SITE_URL = "https://www.gsc08.de"
TEAM_URL = f"{SITE_URL}/herren/die-erste"
MATCHES_URL = f"{TEAM_URL}/team-spiele"
SQUAD_URL = f"{TEAM_URL}/team-kader"
NEWS_URL = f"{SITE_URL}/nachrichten/1-mannschaft"
BASE_URL = f"https://crawler.goslar.app/crawler/{CRAWLER_ID}"

CARD_FILE = f"{CRAWLER_ID}.json"
MATCHES_FILE = f"{CRAWLER_ID}_spiele.json"
SQUAD_FILE = f"{CRAWLER_ID}_kader.json"
NEWS_FILE = f"{CRAWLER_ID}_news.json"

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


def published_stamp():
    return now_local().strftime("%Y-%m-%dT%H:%M")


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
                "captain": bool(card.select_one(".player-column__captain")),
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


def parse_article(html):
    """Teaser aus dem Artikeltext, Autor und großes Bild."""
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one(".news-article-detail__components")
    paragraphs = [clean(p.get_text(" ")) for p in body.find_all(["p", "li"])] if body else []
    image = soup.select_one("meta[property='og:image']")
    return {
        "teaser": truncate(" ".join(p for p in paragraphs if p)),
        "author": text_of(soup, ".news-article-detail__author"),
        "large_image_url": image.get("content", "") if image else "",
    }


@activity.defn
def load_news(html: str) -> list[dict[str, Any]]:
    """Newsliste der 1. Mannschaft → neueste Artikel mit Teaser (aus der Artikelseite)."""
    articles = parse_news_page(html)[:NEWS_LIMIT]
    if not articles:
        raise ApplicationError(f"{NEWS_URL}: keine Artikel (.news-row-column), Seite umgebaut?", type="NoEntries")
    for article in articles:
        article.update(teaser="", author="", large_image_url="")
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


def match_entry(match, published_at):
    return {
        "id": urlparse(match["url"]).path.rsplit("/", 1)[-1],
        "title": match_title(match),
        "description": match_description(match),
        "image_url": match["opponent_logo_url"],
        "call_to_action_url": match["url"],
        "published_at": published_at,
        "kickoff": f"{match['date']}T{match['time']}" if match["time"] else match["date"],
    } | match


def player_entry(player, published_at):
    number = f"#{player['number']} · " if player["number"] is not None else ""
    details = " · ".join(f"{i['label']}: {i['value']}" for i in player["info"])
    return {
        "id": urlparse(player["profile_url"]).path.rsplit("/", 1)[-1] or player["name"],
        "title": player["name"],
        "description": number + (player["position"] or "Spieler") + (f" – {details}" if details else ""),
        "call_to_action_url": player["profile_url"] or SQUAD_URL,
        "published_at": published_at,
    } | player


def news_entry(article, published_at):
    return {
        "id": urlparse(article["url"]).path.split("/")[3] if article["url"].count("/") >= 5 else article["url"],
        "title": article["title"],
        "description": article["teaser"],
        "image_url": article["image_url"],
        "call_to_action_url": article["url"],
        "published_at": f"{article['date']}T00:00" if article["date"] else published_at,
    } | article


def build_card(matches, published_at):
    if matches:
        nxt = matches[0]
        return {
            "title": f"Nächstes Spiel: {match_title(nxt)}",
            "description": match_description(nxt),
            "image_url": nxt["opponent_logo_url"],
            "call_to_action_url": f"{BASE_URL}/{MATCHES_FILE}",
            "published_at": published_at,
        }
    return {
        "title": f"{CLUB_NAME}: 1. Herren",
        "description": "Derzeit sind keine Spiele angesetzt. Spielplan und Ergebnisse auf gsc08.de.",
        "image_url": "",
        "call_to_action_url": MATCHES_URL,
        "published_at": published_at,
    }


@activity.defn
def build_gsc08(matches: list[dict[str, Any]], squad: list[dict[str, Any]], news: list[dict[str, Any]]) -> Outputs:
    published_at = published_stamp()
    return Outputs(CRAWLER_ID, json_files={
        CARD_FILE: build_card(matches, published_at),
        MATCHES_FILE: [match_entry(m, published_at) for m in matches],
        SQUAD_FILE: [player_entry(p, published_at) for p in squad],
        NEWS_FILE: [news_entry(a, published_at) for a in news],
    })
