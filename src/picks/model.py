"""Rating model: Elo from stored final scores, small schedule nudges, then pulled toward the no-vig market.

The market already knows about goalies, lineups and late news; the rating only knows results. So the model
moves just a fraction of the gap between its rating and the market (anchor_shrink). It has NOT been
validated against closing lines; `python -m picks.cli backtest` reports how well the rating alone predicts winners.
"""
import math


def logit(p):
    return math.log(p / (1 - p))


def sigmoid(x):
    return 1 / (1 + math.exp(-x))


def project_bout(packet, cfg):
    """A fight: the records' win chance, pulled toward the line when there is one. Without a line the records stand alone
    (`no_market`), which is shown as a lean and never bet."""
    mk, rat, shrink = packet["inputs"]["market"]["value"], packet["inputs"]["ratings"]["value"], cfg["model"]["anchor_shrink"]
    if mk is None and rat is None:
        return None
    if mk is None:
        p = rat["p_home"]
        return {"p_home": round(p, 4), "p_away": round(1 - p, 4), "market_home": None, "rating_home": round(p, 4),
                "adjustments": [], "shrink": shrink, "rated": True, "no_market": True}
    p_mkt = mk["no_vig_home"]
    if rat is None:
        return {"p_home": round(p_mkt, 4), "p_away": round(1 - p_mkt, 4), "market_home": round(p_mkt, 4), "rating_home": None,
                "adjustments": [], "shrink": shrink, "rated": False}
    p = sigmoid(logit(p_mkt) + shrink * (logit(rat["p_home"]) - logit(p_mkt)))
    return {"p_home": round(p, 4), "p_away": round(1 - p, 4), "market_home": round(p_mkt, 4), "rating_home": round(rat["p_home"], 4),
            "adjustments": [], "shrink": shrink, "rated": True}


def project(packet, cfg):
    if packet["game"]["kind"] == "bout":
        return project_bout(packet, cfg)
    mk = packet["inputs"]["market"]["value"]
    if mk is None:
        return None
    w, shrink = cfg["model"]["logit_weights"], cfg["model"]["anchor_shrink"]
    p_mkt = mk["no_vig_home"]
    rat = packet["inputs"]["ratings"]["value"]
    if rat is None:
        return {"p_home": round(p_mkt, 4), "p_away": round(1 - p_mkt, 4), "market_home": round(p_mkt, 4), "rating_home": None,
                "adjustments": [], "shrink": shrink, "rated": False}
    nudge, notes = 0.0, []
    sr = packet["inputs"]["schedule_rest"]["value"]
    if sr:
        diff = max(-3, min(3, sr["home_days_off"] - sr["away_days_off"]))
        if diff:
            a = w["rest_day_diff"] * diff
            nudge += a
            notes.append({"name": "rest", "logit": round(a, 4),
                          "text": f"Days off: home {sr['home_days_off']}, away {sr['away_days_off']}"})
        b = (-w["back_to_back"] if sr["home_back_to_back"] else 0) + (w["back_to_back"] if sr["away_back_to_back"] else 0)
        if b:
            nudge += b
            side = "home" if sr["home_back_to_back"] and not sr["away_back_to_back"] else "away" if sr["away_back_to_back"] and not sr["home_back_to_back"] else "both"
            notes.append({"name": "back_to_back", "logit": round(b, 4),
                          "text": "Both sides are on a back-to-back" if side == "both" else f"The {side} side is on a back-to-back"})
    gl = (packet["inputs"].get("goalies") or {}).get("value")
    shift = None
    if gl and gl.get("logit_adj"):                         # who starts in goal, compared with each team's usual goalie
        before = sigmoid(logit(rat["p_home"]) + nudge)
        nudge += gl["logit_adj"]
        notes.append({"name": "goalies", "logit": round(gl["logit_adj"], 4),
                      "text": f"Goalies: {gl['home_goalie'] or 'unknown'} ({gl['home_status']}) at home, {gl['away_goalie'] or 'unknown'} ({gl['away_status']}) away"})
        shift = round(sigmoid(logit(rat["p_home"]) + nudge) - before, 4)
    rating_logit = logit(rat["p_home"]) + nudge
    p_home = sigmoid(logit(p_mkt) + shrink * (rating_logit - logit(p_mkt)))
    out = {"p_home": round(p_home, 4), "p_away": round(1 - p_home, 4), "market_home": round(p_mkt, 4),
           "rating_home": round(sigmoid(rating_logit), 4), "adjustments": notes, "shrink": shrink, "rated": True}
    if shift is not None:
        out["goalie_shift"] = shift
    return out
