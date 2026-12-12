from __future__ import annotations

import concurrent.futures
import html
import re
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx

CACHE_SECONDS = 10 * 60
WINDOW_DAYS = 12


@dataclass(frozen=True)
class PrepSource:
    name: str
    url: str
    homepage: str


PREP_NEWS_SOURCES: tuple[PrepSource, ...] = (
    PrepSource(
        "WV MetroNews High School Sports",
        "https://wvmetronews.com/category/sports/high-school-sports/feed/",
        "https://wvmetronews.com/category/sports/high-school-sports/",
    ),
    PrepSource(
        "WV Sports Now High School",
        "https://wvsportsnow.com/category/high-school/feed/",
        "https://wvsportsnow.com/category/high-school/",
    ),
    PrepSource(
        "Lootpress Sports",
        "https://www.lootpress.com/category/sports/feed/",
        "https://www.lootpress.com/category/sports/",
    ),
    PrepSource(
        "The Register-Herald Sports",
        "https://www.register-herald.com/search/?f=rss&t=article&c=sports&l=50&s=start_time&sd=desc",
        "https://www.register-herald.com/sports/",
    ),
    PrepSource(
        "Bluefield Daily Telegraph Sports",
        "https://www.bdtonline.com/search/?f=rss&t=article&c=sports&l=50&s=start_time&sd=desc",
        "https://www.bdtonline.com/sports/",
    ),
    PrepSource(
        "Charleston Gazette-Mail Sports",
        "https://www.wvgazettemail.com/search/?f=rss&t=article&c=sports&l=50&s=start_time&sd=desc",
        "https://www.wvgazettemail.com/sports/",
    ),
    PrepSource(
        "HD Media Prep Sports",
        "https://www.herald-dispatch.com/search/?f=rss&t=article&c=sports&l=50&s=start_time&sd=desc",
        "https://www.herald-dispatch.com/sports/",
    ),
    PrepSource(
        "WV News High School Sports",
        "https://www.wvnews.com/search/?f=rss&t=article&c=sports/high_school&l=50&s=start_time&sd=desc",
        "https://www.wvnews.com/sports/high_school/",
    ),
    PrepSource(
        "Times West Virginian Sports",
        "https://www.timeswv.com/search/?f=rss&t=article&c=sports&l=50&s=start_time&sd=desc",
        "https://www.timeswv.com/sports/",
    ),
    PrepSource(
        "Parkersburg News and Sentinel Sports",
        "https://www.newsandsentinel.com/sports/local-sports/feed/",
        "https://www.newsandsentinel.com/sports/local-sports/",
    ),
    PrepSource(
        "Wheeling Intelligencer Sports",
        "https://www.theintelligencer.net/sports/top-sports/feed/",
        "https://www.theintelligencer.net/sports/top-sports/",
    ),
    PrepSource(
        "Google News: WV high school basketball",
        "https://news.google.com/rss/search?q=%22West%20Virginia%22%20%22high%20school%20basketball%22%20OR%20WVSSAC%20basketball&hl=en-US&gl=US&ceid=US:en",
        "https://news.google.com/search?q=%22West%20Virginia%22%20%22high%20school%20basketball%22%20OR%20WVSSAC%20basketball",
    ),
    PrepSource(
        "Google News: WV prep sports",
        "https://news.google.com/rss/search?q=%22West%20Virginia%22%20%22high%20school%22%20sports%20OR%20%22WV%20prep%22&hl=en-US&gl=US&ceid=US:en",
        "https://news.google.com/search?q=%22West%20Virginia%22%20%22high%20school%22%20sports%20OR%20%22WV%20prep%22",
    ),
)

FACEBOOK_CHECKS: tuple[dict[str, str], ...] = (
    {"name": "WV MetroNews High School Sports", "url": "https://www.facebook.com/wvmetronews"},
    {"name": "Coalfields & Co.", "url": "https://www.facebook.com/coalfieldsco"},
    {"name": "The Register-Herald Sports", "url": "https://www.facebook.com/theregisterherald"},
    {"name": "Bluefield Daily Telegraph", "url": "https://www.facebook.com/BluefieldDailyTelegraph"},
    {"name": "Lootpress", "url": "https://www.facebook.com/Lootpress"},
    {"name": "Williamson Daily News", "url": "https://www.facebook.com/williamsondailynews"},
)

COALFIELDS_TERMS: tuple[str, ...] = (
    "bluefield",
    "boone",
    "cabell midland",
    "chapmanville",
    "coalfield",
    "coalfields",
    "greenbrier west",
    "independence",
    "james monroe",
    "liberty",
    "logan",
    "man",
    "mcDowell",
    "mercer",
    "mingo",
    "mingo central",
    "mount view",
    "nicholas county",
    "pikeview",
    "princeton",
    "raleigh",
    "river view",
    "shady spring",
    "summers county",
    "tug valley",
    "westside",
    "williamson",
    "woodrow wilson",
    "wyoming",
    "wyoming east",
)

PREP_TERMS: tuple[str, ...] = (
    "boys basketball",
    "girls basketball",
    "high school",
    "prep basketball",
    "prep football",
    "prep sports",
    "regional final",
    "sectional",
    "state tournament",
    "wvssac",
)

NON_PREP_TERMS: tuple[str, ...] = (
    "big 12",
    "college basketball",
    "college football",
    "draft",
    "heisman",
    "marshall",
    "mountaineers",
    "nba",
    "nfl",
    "wvu",
)

SCORE_CHECKS: tuple[dict[str, str], ...] = (
    {"name": "December boys basketball board", "url": "/december-boys-basketball"},
    {"name": "MaxPreps West Virginia basketball", "url": "https://www.maxpreps.com/wv/basketball/scores/"},
    {"name": "WVSSAC", "url": "https://www.wvssac.org/"},
)

_CACHE_LOCK = threading.Lock()
_CACHE: dict[str, Any] | None = None
_CACHE_EXPIRES_AT = 0.0


def get_prep_digest() -> dict[str, Any]:
    global _CACHE, _CACHE_EXPIRES_AT

    now = time.time()
    with _CACHE_LOCK:
        if _CACHE is not None and now < _CACHE_EXPIRES_AT:
            return {**_CACHE, "cache": {"status": "hit", "seconds": CACHE_SECONDS}}

    payload = _build_prep_digest()

    with _CACHE_LOCK:
        _CACHE = payload
        _CACHE_EXPIRES_AT = time.time() + CACHE_SECONDS

    return {**payload, "cache": {"status": "miss", "seconds": CACHE_SECONDS}}


def _build_prep_digest() -> dict[str, Any]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=WINDOW_DAYS)
    fetched: list[dict[str, Any]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(_fetch_source, source, cutoff) for source in PREP_NEWS_SOURCES]
        for future in concurrent.futures.as_completed(futures):
            fetched.append(future.result())

    items_by_url: dict[str, dict[str, Any]] = {}
    for source_result in fetched:
        for item in source_result.get("items", []):
            key = item["url"].split("#", 1)[0].rstrip("/")
            if key and key not in items_by_url:
                items_by_url[key] = item

    items = sorted(
        items_by_url.values(),
        key=lambda item: item.get("published_ts") or "",
        reverse=True,
    )
    for item in items:
        item.pop("published_ts", None)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "window_days": WINDOW_DAYS,
        "sources": [
            {
                "name": source.name,
                "url": source.homepage,
                "feed_url": source.url,
                "status": next((r["status"] for r in fetched if r["name"] == source.name), "unknown"),
                "items_found": next((r["items_found"] for r in fetched if r["name"] == source.name), 0),
                "error": next((r.get("error") for r in fetched if r["name"] == source.name), None),
            }
            for source in PREP_NEWS_SOURCES
        ],
        "coalfields_terms": sorted({term.title() for term in COALFIELDS_TERMS}),
        "items": items,
        "basketball": _basketball_digest(),
        "manual_checks": list(FACEBOOK_CHECKS),
    }


def _basketball_digest() -> dict[str, Any]:
    try:
        from backend import december_basketball

        scores_payload = december_basketball.december_scores()
        score_map = scores_payload.get("scores", {}) if isinstance(scores_payload, dict) else {}
        games = december_basketball.clean_games()
        eastern = datetime.now(timezone.utc).astimezone(ZoneInfo("America/New_York"))
        today = eastern.day if eastern.month == 12 and eastern.year == 2026 else 12

        window_games = [
            _basketball_game_row(game, score_map)
            for game in games
            if today - 2 <= int(game.get("d", 0) or 0) <= today + 1
        ]
        score_rows = [row for row in window_games if row.get("score")]
        spotlight_rows = [
            row
            for row in window_games
            if row["coalfields_matches"] or row["away_region"] in {"SE", "SW"} or row["home_region"] in {"SE", "SW"}
        ][:18]

        return {
            "status": "ok",
            "through": scores_payload.get("through"),
            "updated_at": scores_payload.get("updatedAt"),
            "checked": scores_payload.get("checked"),
            "note": scores_payload.get("note"),
            "scores_found": len(score_rows),
            "score_rows": score_rows[:24],
            "spotlight_rows": spotlight_rows,
            "manual_checks": list(SCORE_CHECKS),
        }
    except Exception as exc:
        return {
            "status": "error",
            "error": str(exc),
            "scores_found": 0,
            "score_rows": [],
            "spotlight_rows": [],
            "manual_checks": list(SCORE_CHECKS),
        }


def _basketball_game_row(game: dict[str, Any], score_map: dict[str, Any]) -> dict[str, Any]:
    key = f"{game.get('d')}|{game.get('t')}|{game.get('a')}|{game.get('h')}"
    score = score_map.get(key) or {}
    away_score = score.get("away")
    home_score = score.get("home")
    label = None
    if away_score is not None or home_score is not None:
        label = f"{away_score if away_score is not None else '-'}-{home_score if home_score is not None else '-'}"

    text = f"{game.get('a', '')} {game.get('h', '')}".lower()
    matches = sorted({term.title() for term in COALFIELDS_TERMS if re.search(rf"\b{re.escape(term.lower())}\b", text)})
    return {
        "date": f"2026-12-{int(game.get('d', 0) or 0):02d}",
        "time": game.get("t"),
        "away": game.get("a"),
        "home": game.get("h"),
        "away_region": game.get("ra"),
        "home_region": game.get("rh"),
        "score": label,
        "box_score": score.get("boxScore"),
        "forfeit": bool(score.get("forfeit")),
        "coalfields_matches": matches,
    }


def _fetch_source(source: PrepSource, cutoff: datetime) -> dict[str, Any]:
    try:
        with httpx.Client(
            timeout=httpx.Timeout(8.0, connect=4.0),
            follow_redirects=True,
            headers={
                "User-Agent": "FridayNightDynastyPrepDigest/1.0 (+https://www.fridaynightdynasty.com/digest)",
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.7",
            },
        ) as client:
            response = client.get(source.url)
            response.raise_for_status()
        items = _parse_feed(response.text, source, cutoff)
        return {"name": source.name, "status": "ok", "items_found": len(items), "items": items}
    except Exception as exc:
        return {
            "name": source.name,
            "status": "error",
            "items_found": 0,
            "items": [],
            "error": str(exc),
        }


def _parse_feed(raw: str, source: PrepSource, cutoff: datetime) -> list[dict[str, Any]]:
    root = ET.fromstring(raw.strip())
    entries = list(root.findall(".//item"))
    if not entries:
        entries = list(root.findall(".//{http://www.w3.org/2005/Atom}entry"))

    items: list[dict[str, Any]] = []
    for entry in entries:
        title = _text(entry, "title")
        url = _link(entry)
        published = _published(entry)
        if not title or not url or published is None or published < cutoff:
            continue
        summary = _clean_summary(_text(entry, "description") or _text(entry, "summary") or _text(entry, "content"))
        haystack = f"{title} {summary}".lower()
        if not _is_prep_item(haystack, source):
            continue
        matches = sorted({term.title() for term in COALFIELDS_TERMS if re.search(rf"\b{re.escape(term.lower())}\b", haystack)})
        items.append(
            {
                "title": html.unescape(title.strip()),
                "url": url,
                "source": source.name,
                "published": published.isoformat(),
                "published_ts": published.isoformat(),
                "summary": summary,
                "is_coalfields": bool(matches),
                "coalfields_matches": matches,
            }
        )
    return items


def _is_prep_item(haystack: str, source: PrepSource) -> bool:
    if any(re.search(rf"\b{re.escape(term.lower())}\b", haystack) for term in NON_PREP_TERMS):
        return False
    if "high school" in source.name.lower():
        return True
    terms = COALFIELDS_TERMS + PREP_TERMS
    return any(re.search(rf"\b{re.escape(term.lower())}\b", haystack) for term in terms)


def _text(entry: ET.Element, tag: str) -> str:
    found = entry.find(tag)
    if found is None:
        found = entry.find(f"{{http://www.w3.org/2005/Atom}}{tag}")
    return "".join(found.itertext()).strip() if found is not None else ""


def _link(entry: ET.Element) -> str:
    link = _text(entry, "link")
    if link:
        return link.strip()
    found = entry.find("{http://www.w3.org/2005/Atom}link")
    if found is not None:
        return str(found.attrib.get("href") or "").strip()
    return ""


def _published(entry: ET.Element) -> datetime | None:
    value = (
        _text(entry, "pubDate")
        or _text(entry, "published")
        or _text(entry, "updated")
        or _text(entry, "dc:date")
    )
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _clean_summary(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > 220:
        return text[:217].rstrip() + "..."
    return text
