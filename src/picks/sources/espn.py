"""ESPN's public (unofficial) JSON. Parsers are defensive. Proven live (2026-11-23): one scoreboard request per
day with moneylines and final scores for NBA, NHL, NFL and MLB, injuries for NBA, NHL and NFL, and 30-day date
ranges for MLB only (NFL, NBA and NHL answer a range with HTTP 400, so history is loaded day by day).
Not yet seen live: UFC odds, college football (groups=80) and the fields a finished bout carries. Contender Series events
are in the UFC feed (their event names start "Dana White's Contender Series"). The 'Source audit' task probes everything."""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import requests

BASE = "https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}"
UA = {"User-Agent": "picks-board/0.1 (+https://github.com)"}


def _short(url):
    """The part of an ESPN URL worth reading on a phone."""
    return url.split("/sports/", 1)[-1]


def _get(d, *path):
    for p in path:
        if isinstance(d, dict) and p in d:
            d = d[p]
        else:
            return None
    return d


def _num(x):
    if x is None:
        return None
    s = str(x).strip().lower().replace("+", "")
    if s in ("even", "ev", "pk", "pick"):
        return 100.0 if s in ("even", "ev") else 0.0
    s = s.lstrip("ou")
    try:
        return float(s)
    except ValueError:
        return None


def norm_status(status):
    t = (status or {}).get("type", {})
    name, state = (t.get("name") or "").upper(), (t.get("state") or "").lower()
    if t.get("completed") or name in ("STATUS_FINAL", "STATUS_FULL_TIME") or name.startswith("STATUS_FINAL"):
        return "final"
    if name == "STATUS_POSTPONED":
        return "postponed"
    if name in ("STATUS_CANCELED", "STATUS_CANCELLED"):
        return "cancelled"
    if name == "STATUS_SUSPENDED":
        return "suspended"
    if name == "STATUS_DELAYED":
        return "delayed"
    if state == "in" or name in ("STATUS_IN_PROGRESS", "STATUS_HALFTIME", "STATUS_END_PERIOD"):
        return "in_progress"
    return "scheduled"


def parse_odds(odds_list, home_abbr=None, away_abbr=None):
    """Accepts the newer nested shape (moneyline/pointSpread/total) and the older flat one."""
    if not odds_list:
        return None
    o = odds_list[0]
    home_ml = _num(_get(o, "moneyline", "home", "close", "odds"))
    away_ml = _num(_get(o, "moneyline", "away", "close", "odds"))
    if home_ml is None:
        home_ml = _num(_get(o, "homeTeamOdds", "moneyLine"))
    if away_ml is None:
        away_ml = _num(_get(o, "awayTeamOdds", "moneyLine"))
    if home_ml is None:                                    # fights: the odds object may name the fighters instead of the teams
        home_ml = _num(_get(o, "homeAthleteOdds", "moneyLine"))
    if away_ml is None:
        away_ml = _num(_get(o, "awayAthleteOdds", "moneyLine"))
    spread = _num(_get(o, "pointSpread", "home", "close", "line"))
    if spread is None and o.get("details") and home_abbr:
        parts = str(o["details"]).rsplit(" ", 1)
        if len(parts) == 2 and _num(parts[1]) is not None:
            fav, val = parts[0].strip(), _num(parts[1])
            spread = val if fav == home_abbr else -val if fav == away_abbr else None
    total = _num(o.get("overUnder"))
    over = _num(_get(o, "total", "over", "close", "odds")) or _num(o.get("overOdds"))
    under = _num(_get(o, "total", "under", "close", "odds")) or _num(o.get("underOdds"))
    if total is None:
        total = _num(_get(o, "total", "over", "close", "line"))
    if all(v is None for v in (home_ml, away_ml, spread, total)):
        return None
    return {"home_ml": home_ml, "away_ml": away_ml, "spread_home": spread, "total": total,
            "over_odds": over, "under_odds": under, "book": _get(o, "provider", "name"), "source": "espn"}


def _score(c, status):
    if status not in ("in_progress", "final"):
        return None
    try:
        return float(c.get("score"))
    except (TypeError, ValueError):
        return None


def _utc(s):
    """ESPN writes 2026-11-16T00:30Z (no seconds). Store every start as 2026-11-16T00:30:00Z."""
    s = str(s or "")
    return s.replace("Z", ":00Z") if len(s) == 17 and s.endswith("Z") else s


def parse_team_event(ev, sport_key):
    comp = ev["competitions"][0]
    by = {c["homeAway"]: c for c in comp["competitors"]}
    home, away = by["home"], by["away"]
    status = norm_status(comp.get("status") or ev.get("status"))
    hs, as_ = _score(home, status), _score(away, status)
    winner = None
    if status == "final" and hs is not None and as_ is not None:
        winner = "home" if hs > as_ else "away" if as_ > hs else "draw"
    rec = lambda c: _get((c.get("records") or [{}])[0], "summary")
    return {"id": f"espn:{sport_key}:{ev['id']}", "sport": sport_key, "kind": "team", "event_id": f"espn:{ev['id']}",
            "event_name": ev.get("shortName") or ev.get("name"), "start_utc": _utc(ev["date"]),
            "home": home["team"]["displayName"], "away": away["team"]["displayName"],
            "venue": _get(comp, "venue", "fullName"), "status": status, "home_score": hs, "away_score": as_,
            "winner": winner, "method": None, "home_record": rec(home), "away_record": rec(away),
            "neutral": 1 if comp.get("neutralSite") else 0,        # a neutral site has no home edge (bowls, tournaments, title games)
            "odds": parse_odds(comp.get("odds"), home["team"].get("abbreviation"), away["team"].get("abbreviation"))}


def _corners(comp):
    """(corner A, corner B). If ESPN labels the fighters home and away, the odds object is written the same way, so follow
    that; otherwise corner 1 is A."""
    fighters = comp.get("competitors", [])
    if len(fighters) != 2:
        return None
    side = {f.get("homeAway"): f for f in fighters}
    if set(side) == {"home", "away"}:
        return side["home"], side["away"]
    a, b = sorted(fighters, key=lambda c: c.get("order", 0))
    return a, b


def _record(c):
    recs = c.get("records") or []
    for r in recs:
        if isinstance(r, dict) and (str(r.get("name")).lower() == "overall" or str(r.get("type")).lower() == "total"):
            return r.get("summary")
    return _get(recs[0], "summary") if recs and isinstance(recs[0], dict) else None


def _weight_class(comp):
    t = comp.get("type") if isinstance(comp.get("type"), dict) else {}
    for k in ("text", "abbreviation", "shortName", "name", "description"):
        v = t.get(k)
        if isinstance(v, str) and v.strip() and not v.strip().isdigit():
            return v.strip()
    return None


def _rounds(comp):
    for path in (("format", "regulation", "periods"), ("format", "periods")):
        try:
            n = int(_get(comp, *path))
        except (TypeError, ValueError):
            continue
        if 1 <= n <= 12:
            return n
    return None


def _result_text(comp):
    """How a finished bout ended, for the page: 'KO/TKO, round 2, 3:21' or 'Decision - Unanimous'. None if ESPN gives nothing."""
    st = comp.get("status") or {}
    res = st.get("result") if isinstance(st.get("result"), dict) else {}
    label = ""
    for k in ("description", "displayName", "shortDisplayName", "name"):
        v = res.get(k)
        if isinstance(v, str) and v.strip():
            label = v.strip().replace("_", " ")
            break
    if not label:
        return None
    if label == label.lower() and "-" in label:                 # 'decision-unanimous'
        label = label.replace("-", " ").title()
    low = label.lower()
    if "decision" in low or "draw" in low or "no contest" in low:
        return label
    parts = [label]
    try:
        rnd = int(st.get("period"))
    except (TypeError, ValueError):
        rnd = 0
    if rnd > 0:
        parts.append(f"round {rnd}")
        clock = st.get("displayClock")
        if isinstance(clock, str) and clock.strip():
            parts.append(clock.strip())
    return ", ".join(parts)


def parse_bouts(ev, sport_key):
    """Contender Series cards come through the UFC feed; label them by event name."""
    if sport_key == "ufc" and "contender series" in (ev.get("name") or "").lower():
        sport_key = "dwcs"
    out = []
    for comp in ev.get("competitions", []):
        try:                                           # one odd bout must not drop the rest of the card
            corners = _corners(comp)
            if not corners:
                continue
            a, b = corners
            status = norm_status(comp.get("status") or ev.get("status"))
            method = _result_text(comp) if status == "final" else None
            winner = "home" if a.get("winner") else "away" if b.get("winner") else None
            if status == "final" and winner is None:
                winner = "no_contest" if "no contest" in (method or "").lower() else "draw"
            meta = {k: v for k, v in (("weight_class", _weight_class(comp)), ("rounds", _rounds(comp))) if v}
            out.append({"id": f"espn:{sport_key}:{comp['id']}", "sport": sport_key, "kind": "bout",
                        "event_id": f"espn:{ev['id']}", "event_name": ev.get("name"),
                        "start_utc": _utc(comp.get("date") or ev["date"]),
                        "home": _get(a, "athlete", "displayName") or _get(a, "athlete", "fullName") or "TBD",
                        "away": _get(b, "athlete", "displayName") or _get(b, "athlete", "fullName") or "TBD",
                        "venue": _get(ev, "venue", "fullName"),
                        "status": status, "home_score": None, "away_score": None, "winner": winner,
                        "method": method, "home_record": _record(a), "away_record": _record(b),
                        "meta": meta or None, "odds": parse_odds(comp.get("odds"))})
        except (KeyError, IndexError, TypeError, AttributeError, ValueError):
            continue
    return out


OFF_SEASON_TYPES = (1, 4)       # ESPN season types: 1 preseason, 2 regular, 3 postseason, 4 off-season (NBA play-in is 5)


def out_of_season(ev):
    """Preseason, exhibition and off-season games are not real results. Counting them would distort the ratings
    (starters rest) and would post picks nobody can price. An event with no season info is kept."""
    season = ev.get("season") if isinstance(ev, dict) else None
    if not isinstance(season, dict):
        return False
    if str(season.get("slug") or "").lower() in ("preseason", "off-season", "offseason"):
        return True
    try:
        return int(season.get("type")) in OFF_SEASON_TYPES
    except (TypeError, ValueError):
        return False


def parse_scoreboard(raw, sport_key, kind):
    games = []
    for ev in raw.get("events", []):
        if kind != "bout" and out_of_season(ev):
            continue
        try:
            games.extend(parse_bouts(ev, sport_key) if kind == "bout" else [parse_team_event(ev, sport_key)])
        except (KeyError, IndexError, TypeError, AttributeError, ValueError):
            continue                          # one odd event must not sink the whole day
    return games


def parse_injuries(raw):
    out = {}
    for team in raw.get("injuries", []):
        rows = []
        for i in team.get("injuries", []):
            rows.append({"name": _get(i, "athlete", "displayName") or "Unknown",
                         "pos": _get(i, "athlete", "position", "abbreviation"), "status": i.get("status") or "Unknown"})
        out[team.get("displayName", "Unknown")] = rows
    return out


class ESPNSource:
    def __init__(self, cfg, session=None):
        self.cfg, self.http = cfg, session or requests.Session()

    def _get_json(self, url, attempts=3, timeout=20):
        last = None
        for attempt in range(attempts):
            try:
                r = self.http.get(url, headers=UA, timeout=timeout)
                if r.status_code == 200:
                    return r.json()
                last = f"HTTP {r.status_code}"
            except requests.RequestException as exc:
                last = str(exc)
            time.sleep(0.5 * (2 ** attempt))
        raise RuntimeError(f"ESPN request failed: {last} ({_short(url)})")

    def _base(self, sport_key):
        sport_key = self.cfg["sports"][sport_key].get("via", sport_key)
        sp, lg = self.cfg["sports"][sport_key]["espn"]
        return BASE.format(sport=sp, league=lg)

    def _groups(self, feed):
        """College scoreboards list only featured games unless a group is asked for (groups=80: every FBS game)."""
        g = self.cfg["sports"][feed].get("groups")
        return f"&groups={g}" if g else ""

    def fetch_day(self, sport_key, day):
        d = day if isinstance(day, date) else date.fromisoformat(str(day))
        feed = self.cfg["sports"][sport_key].get("via", sport_key)
        raw = self._get_json(f"{self._base(feed)}/scoreboard?dates={d:%Y%m%d}&limit=300{self._groups(feed)}")
        return parse_scoreboard(raw, feed, self.cfg["sports"][feed]["kind"])

    def fetch_range(self, sport_key, start, end):
        """Up to a few weeks of finished games in one request (ESPN accepts dates=YYYYMMDD-YYYYMMDD)."""
        feed = self.cfg["sports"][sport_key].get("via", sport_key)
        raw = self._get_json(f"{self._base(feed)}/scoreboard?dates={start:%Y%m%d}-{end:%Y%m%d}&limit=1000{self._groups(feed)}", attempts=2, timeout=30)
        return parse_scoreboard(raw, feed, self.cfg["sports"][feed]["kind"])

    def fetch_days(self, sport_key, days, workers=4):
        """One scoreboard request per day, a few at a time. This is the same call the schedule task makes every
        day, so it works where a date range does not (ESPN answers range requests for NFL, NBA and NHL with HTTP 400).
        Returns (games, problems); problems is empty only when every day loaded."""
        def one(day):
            try:
                return day, self.fetch_day(sport_key, day), None
            except Exception as exc:
                return day, [], str(exc)

        games, problems = [], []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for day, got, err in pool.map(one, days):
                games.extend(got)
                if err:
                    problems.append(f"{day}: {err}")
        return games, problems

    def fetch_injuries(self, sport_key):
        spec = self.cfg["sports"][sport_key]
        if spec["kind"] != "team" or spec.get("injuries") is False:        # ESPN has no injury report for college football
            return {}
        return parse_injuries(self._get_json(f"{self._base(sport_key)}/injuries"))
