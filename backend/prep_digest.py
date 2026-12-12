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

REGION_TERMS: dict[str, tuple[str, ...]] = {
    "Coalfields": COALFIELDS_TERMS,
    "Southeast": (
        "bluefield",
        "greenbrier",
        "greenbrier east",
        "greenbrier west",
        "james monroe",
        "mercer",
        "monroe",
        "mount view",
        "nicholas county",
        "pikeview",
        "princeton",
        "raleigh",
        "shady spring",
        "summers county",
        "woodrow wilson",
    ),
    "Southwest": (
        "boone",
        "cabell midland",
        "chapmanville",
        "charleston",
        "huntington",
        "kanawha",
        "lincoln county",
        "logan",
        "man",
        "mingo",
        "mingo central",
        "nitro",
        "poca",
        "scott",
        "south charleston",
        "st. albans",
        "tug valley",
        "wayne",
        "williamson",
    ),
    "Northwest": (
        "bridgeport",
        "clarksburg",
        "doddridge",
        "fairmont",
        "morgantown",
        "north marion",
        "parkersburg",
        "st. marys",
        "wheeling",
        "williamstown",
    ),
    "Northeast": (
        "berkeley springs",
        "east hardy",
        "elkins",
        "hampshire",
        "hedgesville",
        "jefferson",
        "martinsburg",
        "moorefield",
        "spring mills",
        "washington",
    ),
}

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
        "regions": list(REGION_TERMS.keys()),
        "items": items,
        "manual_checks": list(FACEBOOK_CHECKS),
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
        region_matches = _region_matches(haystack)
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
                "region_matches": region_matches,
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


def _region_matches(haystack: str) -> list[str]:
    matches = [
        region
        for region, terms in REGION_TERMS.items()
        if any(re.search(rf"\b{re.escape(term.lower())}\b", haystack) for term in terms)
    ]
    return matches or ["Statewide"]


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
