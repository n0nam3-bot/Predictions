"""Where NHL starting goalies come from (ESPN never says who starts).

* Daily Faceoff's starting-goalies page: https://www.dailyfaceoff.com/starting-goalies/YYYY-MM-DD. It is a Next.js page whose data sits in a
  <script id="__NEXT_DATA__"> block: props.pageProps.data is a list of games with homeTeamName, awayTeamName, homeGoalieName,
  awayGoalieName and a label for each side (Confirmed, Likely, Unconfirmed). The key names for the labels are not known for certain, so the
  parser looks for them by meaning rather than by exact name. Other projects report that Daily Faceoff answers HTTP 403 to some cloud
  servers; that is reported as "blocked", and the pipeline then falls back to the NHL's own start counts.
* The NHL's API (https://api-web.nhle.com/v1/club-stats/{TEAM}/now): every goalie's games, starts, shots against and save percentage.

NOT YET SEEN LIVE from this repo's runs: the 'audit' task probes both and saves the raw responses so these parsers can be checked.
"""
import json
import re

import requests

DFO_URL = "https://www.dailyfaceoff.com/starting-goalies/{day}"
NHL_URL = "https://api-web.nhle.com/v1/club-stats/{abbr}/now"
UA = "Mozilla/5.0 (compatible; picks-board/0.4; +https://github.com/n0nam3-bot/Predictions)"
STATUS = {"confirmed": "confirmed", "likely": "likely", "expected": "likely", "probable": "likely", "unconfirmed": "unconfirmed",
          "projected": "unconfirmed"}
NEXT_DATA = re.compile(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


class GoalieSourceError(Exception):
    def __init__(self, kind, detail):
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail = kind, detail


def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _status_of(v):
    return STATUS.get(v.strip().lower()) if isinstance(v, str) else None


def _side(d, side):
    """Team, goalie and label for 'home' or 'away' from a game dict whose keys start with the side. Found by meaning, not exact key."""
    team = goalie = label = None
    for k, v in d.items():
        kl = k.lower()
        if not kl.startswith(side):
            continue
        if isinstance(v, str) and kl.endswith("teamname"):
            team = team or v
        elif isinstance(v, str) and "goalie" in kl and kl.endswith("name"):
            goalie = goalie or v
        elif _status_of(v):
            label = label or _status_of(v)
        elif isinstance(v, dict):                                       # a nested block such as homeNewsDetails: {strengthName: Confirmed}
            for inner in v.values():
                label = label or _status_of(inner)
    return team, goalie, label


def parse_dfo(html):
    """Games from a Daily Faceoff starting-goalies page: [{home, away, home_goalie, home_status, away_goalie, away_status}]."""
    m = NEXT_DATA.search(html or "")
    if not m:
        raise GoalieSourceError("shape", "the page has no __NEXT_DATA__ block (it may be a bot-protection page)")
    try:
        data = json.loads(m.group(1))
    except ValueError as exc:
        raise GoalieSourceError("shape", f"__NEXT_DATA__ is not JSON ({exc})")
    out, seen = [], set()
    for d in _walk(data):
        ht, hg, hl = _side(d, "home")
        at, ag, al = _side(d, "away")
        if not (ht and at) or (ht, at) in seen:
            continue
        seen.add((ht, at))
        out.append({"home": ht, "away": at, "home_goalie": hg, "home_status": hl or ("unconfirmed" if hg else None),
                    "away_goalie": ag, "away_status": al or ("unconfirmed" if ag else None)})
    if not out:
        raise GoalieSourceError("shape", "no games with home and away team names were found in the page data")
    return out


def _nm(x):
    return (x.get("default") if isinstance(x, dict) else x) or ""


def parse_club_goalies(raw):
    """Goalies from an NHL club-stats answer: [{name, sv, shots, starts, games}]."""
    out = []
    for g in (raw or {}).get("goalies", []):
        name = f"{_nm(g.get('firstName'))} {_nm(g.get('lastName'))}".strip()
        sv = g.get("savePercentage")
        shots = g.get("shotsAgainst")
        if shots is None and g.get("saves") and sv:
            shots = g["saves"] / sv
        if name:
            out.append({"name": name, "sv": sv, "shots": shots, "starts": g.get("gamesStarted"), "games": g.get("gamesPlayed")})
    if not out:
        raise GoalieSourceError("shape", "no goalies in the NHL club-stats answer")
    return out


class GoalieSource:
    def __init__(self, cfg, session=None):
        self.cfg = cfg
        self.s = session or requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept": "text/html,application/json;q=0.9"})

    def _get(self, url, as_json=False, timeout=12):
        try:
            r = self.s.get(url, timeout=timeout)
        except requests.RequestException as exc:
            raise GoalieSourceError("network", str(exc)[:120])
        if r.status_code in (401, 403, 429, 503):
            raise GoalieSourceError("blocked", f"HTTP {r.status_code}: the site refused the request (bot protection often blocks cloud servers)")
        if r.status_code >= 400:
            raise GoalieSourceError("http", f"HTTP {r.status_code}")
        try:
            return r.json() if as_json else r.text
        except ValueError:
            raise GoalieSourceError("shape", "the answer was not JSON")

    def starters(self, day):
        return parse_dfo(self._get(DFO_URL.format(day=day)))

    def club_goalies(self, abbr):
        return parse_club_goalies(self._get(NHL_URL.format(abbr=abbr), as_json=True))
