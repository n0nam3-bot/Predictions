"""NHL starting goalies in the model.

ESPN never says who starts in goal, and in hockey that is the biggest single swing factor (the bookmaker prices it in, our results-only
ratings cannot). `sources/goalies.py` reads who is expected to start (Daily Faceoff) and each goalie's season numbers (the NHL's own API);
`pipeline.refresh_goalies` keeps them in snapshots; this module turns them into one input for the packet and one nudge for the model.

What the nudge means: a team's rating already reflects its usual goalie mix, so only the DIFFERENCE matters. If the usual number one is
resting and the backup plays, that team is worse than its rating says; if the number one plays, the nudge is about zero.
  quality of a goalie   = save percentage pulled toward the league average by `prior_shots` shots of average play (short samples shrink);
                          the page shows the real save percentage, the maths uses the pulled-in quality
  goals per game        = (tonight's quality - the team's usual quality) x shots per game
  swing                 = home goals per game - away goals per game, each weighted by how sure we are who starts
  nudge (logit)         = logit_per_goal x swing, never more than max_logit
The numbers in config.yaml `goalies` are starting points that have not been validated against results.
"""
import json
import re
import unicodedata
from zoneinfo import ZoneInfo

from .timing import parse_utc

ABBR = {
    "anaheimducks": "ANA", "bostonbruins": "BOS", "buffalosabres": "BUF", "calgaryflames": "CGY", "carolinahurricanes": "CAR",
    "chicagoblackhawks": "CHI", "coloradoavalanche": "COL", "columbusbluejackets": "CBJ", "dallasstars": "DAL", "detroitredwings": "DET",
    "edmontonoilers": "EDM", "floridapanthers": "FLA", "losangeleskings": "LAK", "minnesotawild": "MIN", "montrealcanadiens": "MTL",
    "nashvillepredators": "NSH", "newjerseydevils": "NJD", "newyorkislanders": "NYI", "newyorkrangers": "NYR", "ottawasenators": "OTT",
    "philadelphiaflyers": "PHI", "pittsburghpenguins": "PIT", "sanjosesharks": "SJS", "seattlekraken": "SEA", "stlouisblues": "STL",
    "tampabaylightning": "TBL", "torontomapleleafs": "TOR", "utahmammoth": "UTA", "utahhockeyclub": "UTA", "vancouvercanucks": "VAN",
    "vegasgoldenknights": "VGK", "washingtoncapitals": "WSH", "winnipegjets": "WPG",
}
STATUS_WEIGHT_KEYS = ("confirmed", "likely", "unconfirmed", "projected")


def plain(name):
    n = unicodedata.normalize("NFKD", str(name or ""))
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in n if not unicodedata.combining(c)).lower())


def team_abbr(name):
    return ABBR.get(plain(name))


def nickname(name):
    parts = str(name or "").split()
    return plain(parts[-1]) if parts else ""


def same_team(a, b):
    return plain(a) == plain(b) or (nickname(a) == nickname(b) and nickname(a) != "")


def person_key(name):
    toks = [t for t in re.split(r"[^a-z0-9]+", unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()) if t]
    toks = [t for t in toks if t not in ("jr", "sr", "ii", "iii")]
    return (toks[-1], toks[0][:1]) if toks else ("", "")


def day_key(start_utc, tz):
    return str(parse_utc(start_utc).astimezone(ZoneInfo(tz)).date())


def match(games, home, away):
    """The page's entry for this game, found by team names (full name first, then nickname), or None."""
    for g in games or []:
        if plain(g.get("home")) == plain(home) and plain(g.get("away")) == plain(away):
            return g
    for g in games or []:
        if same_team(g.get("home"), home) and same_team(g.get("away"), away):
            return g
    return None


def find(goalies, name):
    key = person_key(name)
    hits = [g for g in goalies or [] if person_key(g.get("name")) == key]
    return hits[0] if len(hits) == 1 else None


def starts_of(g):
    return g.get("starts") or g.get("games") or 0


def shots_of(g, params):
    return g.get("shots") or starts_of(g) * params["shots_per_game"]


def quality(g, params):
    """Save percentage pulled toward the league average: few shots count for little."""
    if not g or g.get("sv") is None:
        return None
    shots = shots_of(g, params)
    return (g["sv"] * shots + params["league_sv"] * params["prior_shots"]) / (shots + params["prior_shots"])


def usual_quality(goalies, params):
    """The team's usual level: its goalies' quality weighted by how often each starts."""
    num = den = 0.0
    for g in goalies or []:
        q, n = quality(g, params), starts_of(g)
        if q is not None and n:
            num += q * n
            den += n
    return num / den if den else None


def projected_starter(goalies):
    best = max((g for g in goalies or [] if starts_of(g)), key=starts_of, default=None)
    return best


def side(goalies, name, status, params):
    usual = usual_quality(goalies, params)
    if name:
        g, st = find(goalies, name), (status if status in STATUS_WEIGHT_KEYS else "unconfirmed")
        shown = name
    else:
        g, st = projected_starter(goalies), "projected"
        shown = g["name"] if g else None
    q = quality(g, params)
    delta = (q - usual) * params["shots_per_game"] if q is not None and usual is not None else None
    return {"name": shown, "status": st, "raw": g.get("sv") if g else None, "quality": None if q is None else round(q, 4),
            "starts": starts_of(g) if g else None, "usual": None if usual is None else round(usual, 4), "delta": delta,
            "weight": params["weights"][st]}


def assess(home_goalies, away_goalies, entry, params, source):
    """(value, reason): the 'goalies' input for the packet, or None with the reason it is missing."""
    h = side(home_goalies, (entry or {}).get("home_goalie"), (entry or {}).get("home_status"), params)
    a = side(away_goalies, (entry or {}).get("away_goalie"), (entry or {}).get("away_status"), params)
    if not h["name"] and not a["name"]:
        return None, "no starting goalie is known for either team"
    if h["delta"] is None and a["delta"] is None:
        return None, "the starters are known but the NHL has no season numbers for them yet"
    swing = (h["delta"] or 0.0) * h["weight"] - (a["delta"] or 0.0) * a["weight"]
    adj = max(-params["max_logit"], min(params["max_logit"], params["logit_per_goal"] * swing))
    value = {"home_goalie": h["name"], "home_status": h["status"], "home_sv": h["raw"], "home_quality": h["quality"], "home_starts": h["starts"],
             "home_usual": h["usual"],
             "away_goalie": a["name"], "away_status": a["status"], "away_sv": a["raw"], "away_quality": a["quality"], "away_starts": a["starts"],
             "away_usual": a["usual"],
             "goal_swing": round(swing, 3), "logit_adj": round(adj, 4), "max_logit": params["max_logit"],
             "shots_per_game": params["shots_per_game"], "source": source}
    return value, None


def snap(store, key):
    rows = store.q("SELECT json FROM snapshots WHERE key = ?", (key,))
    return json.loads(rows[0]["json"]) if rows else None


def lookup(store, game, cfg):
    """Everything stored about this game's goalies: (page entry, home goalies, away goalies, the day's read info)."""
    day = snap(store, f"goalies:{day_key(game['start_utc'], cfg['timezone'])}") or {}
    entry = match(day.get("games"), game["home"], game["away"])
    hs, as_ = snap(store, f"goalie_stats:{team_abbr(game['home'])}") or {}, snap(store, f"goalie_stats:{team_abbr(game['away'])}") or {}
    return entry, hs.get("goalies", []), as_.get("goalies", []), day


def packet_input(store, game, cfg):
    """(value, source, fetched_at, reason) for facts.build_packet."""
    params = cfg["goalies"]
    entry, hg, ag, day = lookup(store, game, cfg)
    if not hg and not ag:
        return None, "nhl stats", None, "the NHL's goalie numbers have not been read yet" if team_abbr(game["home"]) else "the team is not in the NHL team list"
    value, reason = assess(hg, ag, entry, params, day.get("source") if entry else "projected from the NHL's own start counts")
    if value is None and not entry:
        reason = "the starting-goalie page has no entry for this game and the NHL has no start counts for the teams"
    return value, (day.get("source") if entry else "nhl stats"), day.get("read_utc"), reason
