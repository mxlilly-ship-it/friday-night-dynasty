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
