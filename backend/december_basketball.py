"""MaxPreps scores and regular-season schedules for the December boys page.

School links come from the allowlist in december_teams.json. Nothing in a
request is turned into a URL.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx

ORIGIN = "https://www.maxpreps.com"
USER_AGENT = "maxpreps-mcp/1.0 (+https://github.com/chrischall/maxpreps-mcp)"
EMPTY_TOURNAMENT = "00000000-0000-0000-0000-000000000000"
PLACEHOLDER = {"Non Varsity Opponent", "Tournament Opponent", "Varsity Opponent"}
REPEAT = {
    ("MACHS", "Cornerstone Christian"),
    ("Ignite Athletics", "Heritage Christian Prep"),
}

CONTEST_KEYS = (
    "teams",
    "contestId",
    "createdOn",
    "isDeleted",
    "hasResult",
    "location",
    "details",
    "state",
    "city",
    "name",
    "dateCode",
    "date",
    "tournamentBracketId",
    "tournamentId",
    "sportSeasonId",
    "contestState",
    "allowEditContestResults",
    "hasContestPage",
    "canonicalUrl",
    "isDateTba",
    "isTimeTba",
    "contestAlias",
    "isLiveGameInProgress",
    "overtimePeriodsPlayed",
    "overtimeShortAlias",
    "currentLivePeriod",
    "currentScorerUserId",
    "rolesWhoCanEnterScores",
    "reasonWhyCannotEnterScores",
    "description",
    "isLiveScoringEnabled",
    "isGameChangerConnected",
    "hasGameChangerImportedStats",
    "bracketGameIndex",
    "bracketGamesInMatchup",
    "goFanUrl",
    "nfhsStreamUrl",
    "currentTeam",
    "opponentTeam",
    "bracketMatchupId",
    "bracketIsPublished",
)

TEAM_KEYS = (
    "id",
    "teamId",
    "sportSeasonId",
    "resultString",
    "index",
    "result",
    "score",
    "isTeamTBA",
    "isForfeit",
    "isDeleted",
    "hasStats",
    "homeAwayType",
    "contestType",
    "teamCanonicalUrl",
    "name",
    "city",
    "state",
    "address",
    "zipCode",
    "formattedName",
    "mascotUrl",
    "mascot",
    "color1",
    "color2",
    "schoolNameAcronym",
    "teamId",
    "contestId",
    "sportSeasonId",
    "teamId",
    "calculatedTeamContestResult",
    "currentLiveScore",
    "resultString",
)

_ROOT = Path(__file__).resolve().parents[1]
_TEAMS_PATH = Path(__file__).with_name("december_teams.json")
_lock = threading.Lock()
_pace_at = 0.0
_build_cache: tuple[str, float] | None = None
_schedule_cache: dict[str, dict] = {}
_schedule_wait: dict[str, threading.Event] = {}
_scores_cache: tuple[str, dict] | None = None
_scores_box: dict | None = None
_games: list[dict] | None = None
_teams: list[dict] | None = None
_by_slug: dict[str, dict] = {}
_by_name: dict[str, dict] = {}


class MissingSchedule(Exception):
    pass


def score_through(now: datetime | None = None) -> str:
    """Last night whose finals are in. Before 2:00 a.m. Eastern, that is two days back."""
    current = now or datetime.now(timezone.utc)
    eastern = current.astimezone(ZoneInfo("America/New_York"))
    day = eastern.date()
    shift = 2 if eastern.hour < 2 else 1
    from datetime import timedelta

    through = day - timedelta(days=shift)
    return through.isoformat()


def _slate_html() -> Path:
    public = _ROOT / "frontend" / "public" / "december-boys-basketball" / "index.html"
    dist = _ROOT / "frontend" / "dist" / "december-boys-basketball" / "index.html"
    if public.is_file():
        return public
    if dist.is_file():
        return dist
    raise FileNotFoundError("December boys page is not in this checkout.")


def clean_games() -> list[dict]:
    global _games
    if _games is not None:
        return _games
    html = _slate_html().read_text(encoding="utf-8")
    marker = "const GAMES = "
    start = html.find(marker)
    if start < 0:
        raise RuntimeError("December slate is missing its game list.")
    start += len(marker)
    games, _end = json.JSONDecoder().raw_decode(html, start)
    seen: set[tuple[str, str]] = set()
    clean: list[dict] = []
    for game in games:
        key = (game["a"], game["h"])
        if key in REPEAT:
            if key in seen:
                continue
            seen.add(key)
        clean.append(game)
    _games = clean
    return clean


def _load_teams() -> list[dict]:
    global _teams
    if _teams is not None:
        return _teams
    raw = json.loads(_TEAMS_PATH.read_text(encoding="utf-8"))
    kept = []
    for team in raw:
        url = team.get("schoolUrl")
        if url is not None and not _maxpreps_url(url):
            url = None
        kept.append(
            {
                "name": team["name"],
                "slug": team["slug"],
                "city": team.get("city"),
                "state": team.get("state"),
                "schoolUrl": url,
                "teamId": team.get("teamId") if _uuid(team.get("teamId")) else None,
                "sportSeasonId": team.get("sportSeasonId") if _uuid(team.get("sportSeasonId")) else None,
            }
        )
    _teams = kept
    _by_slug.clear()
    _by_name.clear()
    for team in kept:
        _by_slug[team["slug"]] = team
        _by_name[team["name"]] = team
    return kept


def list_teams() -> list[dict]:
    return [
        {
            "name": team["name"],
            "slug": team["slug"],
            "city": team["city"],
            "state": team["state"],
            "matched": bool(team["schoolUrl"]),
        }
        for team in _load_teams()
    ]


_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
SCHEDULE_API = "https://production.api.maxpreps.com/gatewayweb/react/schedule-calculated/v1"


def _uuid(value: object) -> str | None:
    if isinstance(value, str) and _UUID.fullmatch(value):
        return value
    return None


def _maxpreps_url(value: str) -> str | None:
    try:
        parsed = httpx.URL(value)
    except Exception:
        return None
    if parsed.scheme != "https" or parsed.host != "www.maxpreps.com":
        return None
    return str(parsed)


def _pace() -> None:
    global _pace_at
    with _lock:
        wait = _pace_at - time.monotonic()
        _pace_at = max(_pace_at, time.monotonic()) + 0.16
    if wait > 0:
        time.sleep(wait)


def _client() -> httpx.Client:
    return httpx.Client(
        timeout=20,
        follow_redirects=False,
        headers={"User-Agent": USER_AGENT},
        limits=httpx.Limits(max_connections=12, max_keepalive_connections=12),
    )


def _scores_path() -> Path:
    raw = os.environ.get("FND_DATA_DIR", "").strip()
    root = Path(raw) if raw else Path(__file__).resolve().parent.parent
    return root / "december-scores.json"


def _read_saved_scores() -> dict | None:
    seed = Path(__file__).resolve().parent.parent / "december-scores.json"
    paths = [_scores_path()]
    if seed not in paths:
        paths.append(seed)
    for path in paths:
        try:
            data = json.loads(path.read_text())
        except Exception:
            continue
        scores = data.get("scores") if isinstance(data, dict) else None
        if isinstance(scores, dict) and scores and isinstance(data.get("through"), str):
            return data
    return None


def _write_saved_scores(value: dict) -> None:
    path = _scores_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(value))
        temporary.replace(path)
    except Exception:
        logging.warning("Could not save the December scoreboard", exc_info=True)


def _build_id(client: httpx.Client, force: bool = False) -> str:
    global _build_cache
    with _lock:
        cached = _build_cache
    if not force and cached and time.time() - cached[1] < 6 * 60 * 60:
        return cached[0]
    _pace()
    response = client.get(ORIGIN + "/", headers={"Accept": "text/html"}, follow_redirects=True)
    if response.status_code >= 400:
        raise RuntimeError("MaxPreps did not answer.")
    match = re.search(r'"buildId":"([^"]+)"', response.text)
    if not match:
        raise RuntimeError("MaxPreps changed its page.")
    build = json.loads(f'"{match.group(1)}"').strip()
    if not re.fullmatch(r"[\w-]+", build):
        raise RuntimeError("MaxPreps changed its page.")
    with _lock:
        _build_cache = (build, time.time())
    return build


def _page(client: httpx.Client, path: str, retried: bool = False) -> dict:
    build = _build_id(client)
    _pace()
    url = f"{ORIGIN}/_next/data/{quote(build, safe='')}/{path}.json"
    response = client.get(url, headers={"Accept": "application/json"})
    if response.status_code >= 300 and response.status_code != 404:
        raise RuntimeError("MaxPreps did not answer.")
    if response.status_code == 404 and not retried:
        _build_id(client, force=True)
        return _page(client, path, retried=True)
    if response.status_code == 404:
        raise MissingSchedule()
    if response.status_code >= 400:
        raise RuntimeError("MaxPreps did not answer.")
    payload = response.json()
    props = payload.get("pageProps") if isinstance(payload, dict) else None
    if not isinstance(props, dict):
        raise RuntimeError("MaxPreps did not return a schedule.")
    return props


def _row(keys: tuple[str, ...], row: object) -> dict | None:
    if not isinstance(row, list):
        return None
    if len(row) != len(keys):
        raise RuntimeError("MaxPreps changed the schedule format.")
    return dict(zip(keys, row))


def _text(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _number(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _box_score(value: object, has_result: bool) -> str | None:
    if not has_result:
        return None
    href = _text(value)
    if not href:
        return None
    return _maxpreps_url(href)


def _split_opponent(formatted: str | None) -> tuple[str, str | None]:
    if not formatted:
        return "Opponent TBA", None
    match = re.match(r"^(.*?)\s+\(([^)]+)\)\s*$", formatted)
    if not match:
        return formatted, None
    return match.group(1).strip(), match.group(2).strip()


def _side(value: object) -> str:
    if value == 0:
        return "home"
    if value == 1:
        return "away"
    return "neutral"


def _clock(iso: str | None, time_tba: bool) -> str:
    if time_tba or not iso or "T" not in iso:
        return "Time TBA"
    hour_text, minute = iso[11:16].split(":")
    hour = int(hour_text)
    suffix = "p.m." if hour >= 12 else "a.m."
    hour = hour % 12 or 12
    return f"{hour}:{minute} {suffix}"


def _decode(props: dict) -> list[dict]:
    rows = props.get("contests")
    if not isinstance(rows, list):
        rows = []
    games = []
    for row in rows:
        contest = _row(CONTEST_KEYS, row)
        if not contest or contest.get("isDeleted") is True:
            continue
        mine = _row(TEAM_KEYS, contest.get("currentTeam"))
        theirs = _row(TEAM_KEYS, contest.get("opponentTeam"))
        if not mine or not theirs:
            continue
        opponent, place = _split_opponent(_text(theirs.get("formattedName")) or _text(theirs.get("name")))
        has_result = contest.get("hasResult") is True
        tournament_id = _text(contest.get("tournamentId"))
        games.append(
            {
                "date": (_text(contest.get("date")) or "")[:10] or None,
                "time": _clock(_text(contest.get("date")), contest.get("isTimeTba") is True),
                "opponent": opponent,
                "place": place,
                "side": _side(mine.get("homeAwayType")),
                "league": mine.get("contestType") == 0,
                "tournament": bool(tournament_id and tournament_id != EMPTY_TOURNAMENT),
                "teamScore": _number(mine.get("score")),
                "opponentScore": _number(theirs.get("score")),
                "result": _text(mine.get("result")),
                "forfeit": mine.get("isForfeit") is True or theirs.get("isForfeit") is True,
                "boxScore": _box_score(contest.get("canonicalUrl"), has_result),
            }
        )
    return games


def _schedule_path(school_url: str) -> str:
    parsed = httpx.URL(school_url)
    if parsed.host not in {"www.maxpreps.com", "maxpreps.com"}:
        raise RuntimeError("School link is not on MaxPreps.")
    path = parsed.path.strip("/")
    if not path or ".." in path:
        raise RuntimeError("School link is not usable.")
    return f"{path}/basketball/schedule"


def _record(games: list[dict]) -> str:
    wins = losses = ties = 0
    for game in games:
        if game["result"] == "W":
            wins += 1
        elif game["result"] == "L":
            losses += 1
        elif game["result"] == "T":
            ties += 1
    if ties:
        return f"{wins}-{losses}-{ties}"
    return f"{wins}-{losses}"


def _ids_from_schedule_html(html: str, school_url: str) -> tuple[str, str] | None:
    path = httpx.URL(school_url).path.strip("/")
    if not path or ".." in path:
        return None
    needle = f"https://www.maxpreps.com/{path}/basketball/"
    marker = '\\"canonicalUrl\\":\\"' + needle + '\\",\\"teamId\\":\\"'
    idx = html.find(marker)
    if idx < 0:
        return None
    rest = html[idx + len(marker) : idx + len(marker) + 160]
    match = re.match(
        r"(" + _UUID.pattern[1:-1] + r")\\\",\\\"sportSeasonId\\\":\\\"(" + _UUID.pattern[1:-1] + r")",
        rest,
    )
    if not match:
        return None
    return match.group(1), match.group(2)


def _team_ids(client: httpx.Client, team: dict) -> tuple[str, str]:
    team_id = _uuid(team.get("teamId"))
    season_id = _uuid(team.get("sportSeasonId"))
    if team_id and season_id:
        return team_id, season_id
    _pace()
    response = client.get(
        team["schoolUrl"].rstrip("/") + "/basketball/schedule/",
        headers={"Accept": "text/html"},
        follow_redirects=True,
    )
    if response.status_code == 404:
        raise MissingSchedule()
    if response.status_code >= 400:
        raise RuntimeError("MaxPreps did not answer.")
    found = _ids_from_schedule_html(response.text, team["schoolUrl"])
    if not found:
        raise MissingSchedule()
    return found


def _decode_api(payload: dict, team_id: str) -> list[dict]:
    rows = payload.get("data")
    if not isinstance(rows, list):
        raise RuntimeError("MaxPreps did not return a schedule.")
    games = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        contest = row.get("contest")
        if not isinstance(contest, dict) or contest.get("isDeleted") is True:
            continue
        sides = contest.get("teams")
        if not isinstance(sides, list):
            continue
        mine = next((side for side in sides if isinstance(side, dict) and side.get("teamId") == team_id), None)
        theirs = next((side for side in sides if isinstance(side, dict) and side.get("teamId") != team_id), None)
        if not mine or not theirs:
            continue
        calculated = row.get("calculatedFields")
        if not isinstance(calculated, dict):
            calculated = {}
        opponent, place = _split_opponent(_text(theirs.get("formattedName")) or _text(theirs.get("name")))
        has_result = contest.get("hasResult") is True
        tournament_id = _text(contest.get("tournamentId"))
        games.append(
            {
                "date": (_text(contest.get("date")) or "")[:10] or None,
                "time": _clock(_text(contest.get("date")), calculated.get("isTimeTba") is True),
                "opponent": opponent,
                "place": place,
                "side": _side(mine.get("homeAwayType")),
                "league": mine.get("contestType") == 0,
                "tournament": bool(tournament_id and tournament_id != EMPTY_TOURNAMENT),
                "teamScore": _number(mine.get("score")),
                "opponentScore": _number(theirs.get("score")),
                "result": _text(mine.get("result")),
                "forfeit": mine.get("isForfeit") is True or theirs.get("isForfeit") is True,
                "boxScore": _box_score(calculated.get("canonicalUrl"), has_result),
            }
        )
    return games


def _fetch_schedule(client: httpx.Client, team: dict, paced: bool = True) -> list[dict]:
    team_id, season_id = _team_ids(client, team)
    if paced:
        _pace()
    response = client.get(
        SCHEDULE_API,
        params={"teamId": team_id, "sportSeasonId": season_id},
        headers={"Accept": "application/json"},
    )
    if response.status_code >= 300:
        raise RuntimeError("MaxPreps did not answer.")
    try:
        payload = response.json()
    except json.JSONDecodeError as exc:
        raise RuntimeError("MaxPreps did not return a schedule.") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("MaxPreps did not return a schedule.")
    return _decode_api(payload, team_id)


def _load_schedule(client: httpx.Client, team: dict, through: str, paced: bool = True) -> dict:
    slug = team["slug"]
    with _lock:
        hit = _schedule_cache.get(slug)
        if hit and hit["through"] == through:
            return hit
        waiting = _schedule_wait.get(slug)
        if waiting is None:
            event = threading.Event()
            _schedule_wait[slug] = event
            owner = True
        else:
            event = waiting
            owner = False
    if not owner:
        event.wait(180)
        with _lock:
            hit = _schedule_cache.get(slug)
        if hit and hit["through"] == through:
            return hit
        raise RuntimeError("MaxPreps did not answer.")
    try:
        if not team.get("schoolUrl"):
            stored = {
                "through": through,
                "updatedAt": datetime.now(timezone.utc).isoformat(),
                "games": [],
                "note": "No MaxPreps boys page is matched to this school.",
            }
        else:
            try:
                stored = {
                    "through": through,
                    "updatedAt": datetime.now(timezone.utc).isoformat(),
                    "games": _fetch_schedule(client, team, paced=paced),
                    "note": None,
                }
            except MissingSchedule:
                stored = {
                    "through": through,
                    "updatedAt": datetime.now(timezone.utc).isoformat(),
                    "games": [],
                    "note": "MaxPreps does not have a boys schedule posted for this school.",
                }
        with _lock:
            _schedule_cache[slug] = stored
        return stored
    finally:
        with _lock:
            _schedule_wait.pop(slug, None)
        event.set()


def team_schedule(slug: str) -> dict | None:
    _load_teams()
    team = _by_slug.get(slug)
    if team is None:
        return None
    through = score_through()
    with _client() as client:
        loaded = _load_schedule(client, team, through)
    schedule_url = None
    if team.get("schoolUrl"):
        schedule_url = team["schoolUrl"].rstrip("/") + "/basketball/schedule/"
        schedule_url = _maxpreps_url(schedule_url)
    return {
        "team": {
            "name": team["name"],
            "slug": team["slug"],
            "city": team["city"],
            "state": team["state"],
            "matched": bool(team.get("schoolUrl")),
        },
        "scheduleUrl": schedule_url,
        "record": _record(loaded["games"]),
        "through": through,
        "updatedAt": loaded["updatedAt"],
        "games": loaded["games"],
        "note": loaded["note"],
    }


def _norm(value: str) -> str:
    cleaned = value.lower().replace("&", " and ").replace(".", "")
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned)
    cleaned = re.sub(r"\bst\b", "saint", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if cleaned.startswith("the "):
        cleaned = cleaned[4:]
    if cleaned in {"linsly school", "linsly"}:
        return "linsly"
    if cleaned == "wheeling central":
        return "wheeling central catholic"
    if cleaned == "greater beckley":
        return "greater beckley christian"
    return cleaned


def _same(left: str, right: str) -> bool:
    return _norm(left) == _norm(right)


def _minutes(label: str) -> int | None:
    match = re.match(r"^(\d{1,2}):(\d{2})\s*(a\.m\.|p\.m\.|am|pm)?", label.strip().lower())
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    suffix = match.group(3)
    if suffix and suffix.startswith("a"):
        hour = 0 if hour == 12 else hour
    elif suffix and suffix.startswith("p"):
        hour = 12 if hour == 12 else hour + 12
    elif hour < 8:
        hour += 12
    return hour * 60 + minute


def _game_key(game: dict) -> str:
    return f"{game['d']}|{game['t']}|{game['a']}|{game['h']}"


def _game_date(game: dict) -> str:
    return f"2026-12-{int(game['d']):02d}"


def _attach(scores: dict, game: dict, away, home, box_score, forfeit) -> None:
    if away is None and home is None and not forfeit and not box_score:
        return
    scores[_game_key(game)] = {
        "away": away,
        "home": home,
        "boxScore": box_score,
        "forfeit": forfeit,
    }


def _compute_scores(through: str) -> dict:
    played = [
        game
        for game in clean_games()
        if _game_date(game) <= through and game["a"] not in PLACEHOLDER and game["h"] not in PLACEHOLDER
    ]
    chosen: dict[str, dict] = {}
    _load_teams()
    for game in played:
        home = _by_name.get(game["h"])
        away = _by_name.get(game["a"])
        pick = home if home and home.get("schoolUrl") else away if away and away.get("schoolUrl") else None
        if pick:
            chosen[pick["slug"]] = pick
    loaded = []
    failed = 0

    def pull(team: dict):
        try:
            return team, _load_schedule(client, team, through, paced=False), None
        except Exception as exc:
            return team, None, exc

    with _client() as client:
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(pull, list(chosen.values())))
    for team, schedule, exc in results:
        if exc is not None or schedule is None:
            failed += 1
            if failed == 1:
                logging.warning("December schedule failed for %s: %s", team["slug"], exc)
            continue
        loaded.append((team, schedule))
    scores: dict[str, dict] = {}
    for team, schedule in loaded:
        for contest in schedule["games"]:
            if not contest["date"] or contest["date"] > through:
                continue
            if not contest["result"] and contest["teamScore"] is None and not contest["forfeit"]:
                continue
            same_day = [game for game in played if _game_date(game) == contest["date"]]
            fits = []
            for game in same_day:
                if contest["side"] == "home":
                    ok = _same(team["name"], game["h"]) and _same(contest["opponent"], game["a"])
                elif contest["side"] == "away":
                    ok = _same(team["name"], game["a"]) and _same(contest["opponent"], game["h"])
                else:
                    team_home = _same(team["name"], game["h"])
                    team_away = _same(team["name"], game["a"])
                    foe_home = _same(contest["opponent"], game["h"])
                    foe_away = _same(contest["opponent"], game["a"])
                    ok = (team_home and foe_away) or (team_away and foe_home)
                if ok:
                    fits.append(game)
            tip = None if contest["time"] == "Time TBA" else _minutes(contest["time"].replace("a.m.", "am").replace("p.m.", "pm"))
            timed = fits if tip is None else [game for game in fits if _minutes(game["t"]) == tip]
            pool = timed if len(timed) == 1 else fits
            if len(pool) != 1:
                continue
            match = pool[0]
            if contest["side"] == "home" or (
                contest["side"] == "neutral" and _same(team["name"], match["h"])
            ):
                _attach(scores, match, contest["opponentScore"], contest["teamScore"], contest["boxScore"], contest["forfeit"])
            else:
                _attach(scores, match, contest["teamScore"], contest["opponentScore"], contest["boxScore"], contest["forfeit"])
    stamp = datetime.fromisoformat(through + "T12:00:00+00:00").astimezone(ZoneInfo("America/New_York"))
    month_day = f"{stamp.strftime('%b')} {stamp.day}"
    note = f"Final scores through {month_day}. The board reads MaxPreps after 2:00 a.m. Eastern, once that night's games are in."
    if failed and not scores:
        note = "MaxPreps did not return finals just now. The posted slate is still here."
    return {
        "through": through,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "checked": len(chosen),
        "failed": failed,
        "scores": scores,
        "note": note,
    }


def _keep_scores(value: dict) -> dict:
    global _scores_cache
    if value.get("failed") and not value.get("scores"):
        saved = _read_saved_scores()
        if saved:
            kept = dict(saved)
            kept["note"] = "Showing the last scores that loaded. MaxPreps did not return a new board just now."
            return kept
        return value
    with _lock:
        _scores_cache = (value["through"], value)
    _write_saved_scores(value)
    return value


def december_scores() -> dict:
    global _scores_cache, _scores_box
    through = score_through()
    with _lock:
        if _scores_cache and _scores_cache[0] == through:
            return _scores_cache[1]
        box = _scores_box
        if box and box.get("through") == through:
            owner = False
        else:
            box = {"through": through, "ready": threading.Event(), "value": None, "error": None}
            _scores_box = box
            owner = True
    if not owner:
        box["ready"].wait(180)
        if box["error"]:
            raise box["error"]
        if box["value"] is None:
            raise RuntimeError("MaxPreps did not answer.")
        return box["value"]
    saved = _read_saved_scores()
    if saved and saved.get("through") == through:
        with _lock:
            _scores_cache = (through, saved)
        box["value"] = saved
        box["ready"].set()
        with _lock:
            if _scores_box is box:
                _scores_box = None
        return saved
    try:
        value = _keep_scores(_compute_scores(through))
        box["value"] = value
        return value
    except Exception as exc:
        saved = _read_saved_scores()
        if saved:
            kept = dict(saved)
            kept["note"] = "Showing the last scores that loaded. MaxPreps did not return a new board just now."
            box["value"] = kept
            return kept
        box["error"] = exc
        raise
    finally:
        box["ready"].set()
        with _lock:
            if _scores_box is box:
                _scores_box = None


def warm_scores() -> None:
    try:
        december_scores()
    except Exception:
        logging.exception("December score warm-up failed")
