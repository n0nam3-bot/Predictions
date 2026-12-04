"""Win-loss-void records from graded PLAY picks. Everything is rebuildable from rows."""
from collections import OrderedDict
from datetime import timedelta
from zoneinfo import ZoneInfo

from .market import profit_units
from .timing import parse_utc

GRADES = ("W", "L", "V")


def et_date(start_utc, tz="America/New_York"):
    return parse_utc(start_utc).astimezone(ZoneInfo(tz)).date()


def _blank():
    return {"w": 0, "l": 0, "v": 0, "pending": 0, "win_pct": None, "units": 0.0, "risked": 0.0, "roi": None,
            "clv": None, "clv_n": 0, "clv_beat": 0, "_clv": 0.0}


def _add(bucket, row):
    g = row.get("grade")
    if g in GRADES:
        bucket[g.lower()] += 1
        if g == "W":
            bucket["units"] += profit_units(row["odds"], row.get("units", 1))
        elif g == "L":
            bucket["units"] -= row.get("units", 1)
        if g in ("W", "L"):
            bucket["risked"] += row.get("units", 1)
            c = row.get("clv") if row.get("closed", True) else None   # only where the closing price was really captured
            if c is not None:                                   # closing-line value: the price we got against the closing price
                bucket["clv_n"] += 1
                bucket["_clv"] += c
                bucket["clv_beat"] += c > 0
    else:
        bucket["pending"] += 1


def _finish(bucket):
    decided = bucket["w"] + bucket["l"]
    bucket["win_pct"] = round(100 * bucket["w"] / decided, 1) if decided else None
    risked = bucket["risked"]
    bucket["roi"] = round(100 * bucket["units"] / risked, 1) if risked else None
    bucket["units"] = round(bucket["units"], 2)
    bucket["risked"] = round(risked, 2)            # units staked on decided (won or lost) plays; voids return the stake
    total = bucket.pop("_clv")
    bucket["clv"] = round(100 * total / bucket["clv_n"], 2) if bucket["clv_n"] else None   # average, in percentage points
    return bucket


def build_records(rows, now, tz="America/New_York", history_days=30):
    """rows: dicts with verdict, sport, grade, odds, units, top_pick, start_utc."""
    plays = [r for r in rows if r.get("verdict") == "PLAY"]
    today = parse_utc(now).astimezone(ZoneInfo(tz)).date()
    overall, today_b, top = _blank(), _blank(), _blank()
    by_sport = OrderedDict()
    daily = {}
    for r in sorted(plays, key=lambda r: r["start_utc"]):
        _add(overall, r)
        _add(by_sport.setdefault(r["sport"], _blank()), r)
        if r.get("top_pick"):
            _add(top, r)
        d = et_date(r["start_utc"], tz)
        if d == today:
            _add(today_b, r)
        day = daily.setdefault(d, {"w": 0, "l": 0, "v": 0, "pending": 0})
        key = r["grade"].lower() if r.get("grade") in GRADES else "pending"
        day[key] += 1
    history = []
    for i in range(history_days - 1, -1, -1):
        d = today - timedelta(days=i)
        history.append({"date": d.isoformat(), **daily.get(d, {"w": 0, "l": 0, "v": 0, "pending": 0})})
    decided = [r["grade"] for r in sorted(plays, key=lambda r: r["start_utc"]) if r.get("grade") in ("W", "L")]
    streak = None
    if decided:
        last, n = decided[-1], 0
        for g in reversed(decided):
            if g != last:
                break
            n += 1
        streak = f"{last}{n}"
    return {"today": _finish(today_b), "overall": _finish(overall), "top_picks": _finish(top),
            "by_sport": {k: _finish(v) for k, v in by_sport.items()},
            "history": history, "streak": streak}


def build_lean_summary(rows):
    """The model judged on every analysed game, not only the plays. rows come from lean_results: the model's probability for the
    home side, the posted and closing no-vig probabilities for the home side, the posted price on the model's side and
    whether home won. Returns {"all": bucket, "nba": bucket, ...}. clv is in percentage points (positive = the market moved
    toward the model's side after posting), flat_roi is percent per unit at the posted price, log losses are lower-is-better
    and ll_edge is market minus model (positive = the model scored better than the market)."""
    from math import log
    groups = {"all": list(rows)}
    for r in rows:
        groups.setdefault(r["sport"], []).append(r)
    out = {}
    for key, rs in groups.items():
        n = len(rs)
        if not n:
            continue
        side_won = [(r["home_won"] == 1) == (r["lean_side"] == "home") for r in rs]
        flat = [profit_units(r["posted_ml"], 1.0) if w else -1.0 for r, w in zip(rs, side_won)]
        moves = []
        for r in rs:
            if r["nv_close_home"] is None:
                continue
            d = r["nv_close_home"] - r["nv_post_home"]
            moves.append(100 * (d if r["lean_side"] == "home" else -d))
        def ll(p, home_won):
            p = min(max(p, 1e-6), 1 - 1e-6)
            return -log(p if home_won else 1 - p)
        llm = sum(ll(r["p_model_home"], r["home_won"] == 1) for r in rs) / n
        llk = sum(ll(r["nv_post_home"], r["home_won"] == 1) for r in rs) / n
        out[key] = {"n": n, "lean_won_pct": round(100 * sum(side_won) / n, 1), "flat_roi": round(100 * sum(flat) / n, 1),
                    "clv_n": len(moves), "clv": round(sum(moves) / len(moves), 2) if moves else None,
                    "clv_beat_pct": round(100 * sum(1 for m in moves if m > 0) / len(moves), 1) if moves else None,
                    "ll_model": round(llm, 4), "ll_market": round(llk, 4), "ll_edge": round(llk - llm, 4),
                    # the model should like the home team about as much as the bookmaker does: a gap means the home advantage is off
                    "home_bias": round(100 * sum(r["p_model_home"] - r["nv_post_home"] for r in rs) / n, 2),
                    "home_market_pct": round(100 * sum(r["nv_post_home"] for r in rs) / n, 1),
                    "home_won_pct": round(100 * sum(1 for r in rs if r["home_won"] == 1) / n, 1)}
    return out

