#!/usr/bin/env python3
"""Where do the plays win and lose? Reads only the public ledger (data/ledger/*.ndjson), so it needs no database and no network.

    python3 scripts/ledger_report.py [--ledger data/ledger]

It prints: the record by sport, side, price, edge size and bet size; whether the model's chances beat the bookmaker's on the
graded plays; whether the model likes the home team more than the bookmaker does across EVERY analysed game; how often the
closing price equals the posted price; and how likely the result is by luck alone. Written after the 2026-12-04 review, which found
29 of 38 plays on the home team. Run it again after any change to the model and compare.
"""
import argparse
import glob
import json
import math
import os
import random
import statistics as st
from collections import defaultdict


def load(ledger_dir):
    picks, grades = {}, {}
    for f in sorted(glob.glob(os.path.join(ledger_dir, "*.ndjson"))):
        with open(f) as fh:
            for line in fh:
                r = json.loads(line)
                if r.get("type") == "grade":
                    grades[r["pick_id"]] = r
                else:
                    picks[r["id"]] = r
    return picks, grades


def payload(p):
    pj = p.get("payload_json")
    return json.loads(pj) if isinstance(pj, str) else (pj or {})


def pay(odds):
    return odds / 100 if odds > 0 else 100 / -odds


def graded_plays(picks, grades):
    out = []
    for p in picks.values():
        g = grades.get(p["id"])
        if p["verdict"] == "PLAY" and g:
            out.append({**p, "grade": g["grade"], "profit": g["profit_units"], "closing": g.get("closing_odds"),
                        "side": payload(p).get("lean_side") or p.get("selection")})
    return out


def line(rs, label):
    w, l, v = (sum(1 for r in rs if r["grade"] == x) for x in ("W", "L", "V"))
    risked = sum(r["units"] for r in rs if r["grade"] in ("W", "L"))
    profit = sum(r["profit"] for r in rs)
    wr = 100 * w / (w + l) if w + l else 0
    roi = 100 * profit / risked if risked else 0
    return f"{label:26s} {w:3d}W {l:3d}L {v}V  win {wr:5.1f}%  risked {risked:6.1f}u  profit {profit:+7.2f}u  ROI {roi:+6.1f}%"


def breakdown(rs):
    out = ["RECORD", line(rs, "all graded plays")]
    out += [line([r for r in rs if r["sport"] == s], s) for s in sorted({r["sport"] for r in rs})]
    out.append("")
    out += [line([r for r in rs if r["side"] == s], f"{s} team") for s in ("home", "away") if any(r["side"] == s for r in rs)]
    out += [line([r for r in rs if (r["odds"] > 0) == dog], "underdogs" if dog else "favourites") for dog in (True, False) if any((r["odds"] > 0) == dog for r in rs)]
    out.append("")
    for lo, hi in ((0.0, 0.03), (0.03, 0.04), (0.04, 0.06), (0.06, 1.0)):
        sub = [r for r in rs if lo <= r["edge"] < hi]
        if sub:
            out.append(line(sub, f"claimed edge {lo * 100:.0f}-{min(hi, 1) * 100:.0f}%"))
    out += [line([r for r in rs if r["units"] == u], f"{u:g} unit bets") for u in sorted({r["units"] for r in rs})]
    return out


def calibration(rs):
    dec = [r for r in rs if r["grade"] in ("W", "L")]
    if not dec:
        return []
    ys = [1 if r["grade"] == "W" else 0 for r in dec]

    def ll(p, y):
        p = min(max(p, 1e-6), 1 - 1e-6)
        return -(y * math.log(p) + (1 - y) * math.log(1 - p))

    exp_market = sum(r["units"] * (r["market_prob"] * pay(r["odds"]) - (1 - r["market_prob"])) for r in dec)
    exp_model = sum(r["units"] * (r["model_prob"] * pay(r["odds"]) - (1 - r["model_prob"])) for r in dec)
    random.seed(1)
    sims = [sum(r["units"] * pay(r["odds"]) if random.random() < r["market_prob"] else -r["units"] for r in dec) for _ in range(5000)]
    actual = sum(r["profit"] for r in dec)
    same = sum(1 for r in rs if r["closing"] is not None and r["closing"] == r["odds"])
    return ["", "ARE THE CHANCES BETTER THAN THE BOOKMAKER'S? (decided plays only)",
            f"average chance: model {st.mean(r['model_prob'] for r in dec):.3f}, bookmaker {st.mean(r['market_prob'] for r in dec):.3f}, "
            f"actual win rate {sum(ys) / len(ys):.3f}",
            f"log loss (lower is better): model {st.mean(ll(r['model_prob'], y) for r, y in zip(dec, ys)):.4f}, "
            f"bookmaker {st.mean(ll(r['market_prob'], y) for r, y in zip(dec, ys)):.4f}, coin flip {math.log(2):.4f}",
            f"profit: actual {actual:+.2f}u; expected if the bookmaker is right {exp_market:+.2f}u; expected if the model is right {exp_model:+.2f}u",
            f"if the bookmaker were exactly right, doing this badly or worse would happen {sum(1 for s in sims if s <= actual) / len(sims):.0%} of the time "
            f"(typical swing +/-{st.pstdev(sims):.1f}u)",
            f"closing price identical to the posted price: {same} of {len(rs)} (a high share means the closing price is not being refreshed)"]


def home_side(picks):
    by = defaultdict(list)
    for p in picks.values():
        pj = payload(p)
        m, mk = pj.get("model") or {}, pj.get("market") or {}
        if m.get("rated") and m.get("rating_home") is not None and mk.get("no_vig_home") is not None:
            by[p["sport"]].append((m["rating_home"], m["p_home"], mk["no_vig_home"], p["verdict"], p.get("selection")))
    if not by:
        return []
    out = ["", "DOES THE MODEL LIKE THE HOME TEAM MORE THAN THE BOOKMAKER DOES? (every analysed game; should be near 0)"]
    allrows = []
    for sp in sorted(by):
        rs = by[sp]
        allrows += rs
        d = [r[0] - r[2] for r in rs]
        se = st.stdev(d) / math.sqrt(len(d)) if len(d) > 1 else 0.0
        out.append(f"{sp:5s} {len(rs):4d} games: ratings alone {100 * st.mean(d):+5.1f} points (+/-{100 * se:.1f}), after blending with the price "
                   f"{100 * st.mean(r[1] - r[2] for r in rs):+5.1f} points")
    plays = [r for r in allrows if r[3] == "PLAY"]
    if plays:
        out.append(f"plays on the home team: {sum(1 for r in plays if r[4] == 'home')} of {len(plays)} (about half is expected)")
    return out


def report(picks, grades):
    rs = graded_plays(picks, grades)
    lines = [f"{len(picks)} picks in the ledger, {sum(1 for p in picks.values() if p['verdict'] == 'PLAY')} plays, {len(rs)} graded", ""]
    if rs:
        lines += breakdown(rs) + calibration(rs)
    return lines + home_side(picks)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "ledger"))
    picks, grades = load(ap.parse_args(argv).ledger)
    print("\n".join(report(picks, grades)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
