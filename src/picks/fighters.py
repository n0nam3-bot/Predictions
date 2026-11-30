"""Fight model: a win chance for a bout from the two fighters' official records, and nothing else.

This is a baseline, not an edge. A record shows results, not the quality of the opposition, and it says nothing about
styles, reach, age, layoffs or weight cuts. So:
  * each record is pulled toward 50% by `prior_fights` pseudo-fights (a 2-0 fighter is not treated as unbeatable);
  * the gap between the two strengths is scaled down (`logit_scale`);
  * the result is never more extreme than `max_prob`;
  * with a betting line the existing market blend applies (model.project), so the line stays in charge.
Every number here comes from the feed's records and config.yaml. Nothing is validated yet: the Status panel's
"Fight predictions" row counts how often the lean was right so the owner can judge it.
"""
import math
import re

REC_RE = re.compile(r"^\s*(\d+)\s*-\s*(\d+)(?:\s*-\s*(\d+))?")


def parse_record(text):
    """'20-5-0' -> (20, 5, 0); '12-3' -> (12, 3, 0); anything else (None, '', 'N/A') -> None. A trailing '(1 NC)' is ignored."""
    m = REC_RE.match(str(text or ""))
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)


def strength(rec, prior):
    """Log-odds of a fighter's smoothed win rate: (wins + draws/2 + prior/2) / (fights + prior)."""
    w, l, d = rec
    p = (w + d / 2 + prior / 2) / (w + l + d + prior)
    return math.log(p / (1 - p))


def assess(home_record, away_record, params):
    """The 'ratings' input for a bout, or None when either record is missing. Corner 1 is 'home'."""
    h, a = parse_record(home_record), parse_record(away_record)
    if h is None or a is None:
        return None
    prior = max(0.5, float(params.get("prior_fights", 3)))
    scale = float(params.get("logit_scale", 0.6))
    cap = float(params.get("max_prob", 0.75))
    sh, sa = strength(h, prior), strength(a, prior)
    p_home = 1 / (1 + math.exp(-scale * (sh - sa)))
    p_home = min(max(p_home, 1 - cap), cap)
    fights = lambda r: r[0] + r[1] + r[2]
    rate = lambda r: (r[0] + r[2] / 2) / fights(r) if fights(r) else 0.0
    return {"home_record": f"{h[0]}-{h[1]}-{h[2]}", "away_record": f"{a[0]}-{a[1]}-{a[2]}",
            "home_fights": fights(h), "away_fights": fights(a),
            "home_win_rate": round(rate(h), 4), "away_win_rate": round(rate(a), 4),
            "prior_fights": int(prior), "p_home": round(p_home, 4), "unit": "fights"}
