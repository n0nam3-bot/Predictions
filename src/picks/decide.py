"""Turn a facts packet + model output into a PLAY or PASS card. All thresholds come from config."""
from . import market


PAUSED = {"nhl": "We are not suggesting hockey bets for now, because we do not check the starting goalie. The analysis is still shown.",
          "mlb": "We are not suggesting baseball bets for now, because we do not check the starting pitchers. The analysis is still shown."}


def decide(packet, model, coverage, cfg):
    th = cfg["thresholds"]
    mk = packet["inputs"]["market"]["value"]
    base = {"verdict": "PASS", "market": None, "selection": None, "line": None, "odds": None, "fair_odds": None,
            "model_prob": None, "market_prob": None, "edge": None, "units": None, "confidence": None,
            "rank_score": None, "reason": None, "reason_code": None, "min_edge": th["play_min_edge"]}
    if model is None:
        return {**base, "reason_code": "no_market", "reason": "The betting price is unavailable for this game, so we have nothing to compare our number with."}
    if mk is None:                               # a fight with records but no line: a lean to show, never a bet
        side = "home" if model["p_home"] >= model["p_away"] else "away"
        p = model["p_home"] if side == "home" else model["p_away"]
        return {**base, "selection": side, "model_prob": p, "fair_odds": market.prob_to_american(p),
                "reason_code": "no_market",
                "reason": "The betting price is unavailable for this fight, so nothing can be compared. The pick comes from the fighters' "
                          "records only, and no bet is suggested."}
    if packet["game"]["kind"] == "bout":
        side = "home" if model["p_home"] >= model["p_away"] else "away"        # a fight pick is the predicted winner
    else:
        side = "home" if model["p_home"] - mk["no_vig_home"] >= model["p_away"] - mk["no_vig_away"] else "away"   # the side with value
    p = model["p_home"] if side == "home" else model["p_away"]
    p_mkt = mk["no_vig_home"] if side == "home" else mk["no_vig_away"]
    odds = mk["home_ml"] if side == "home" else mk["away_ml"]
    edge = p - p_mkt
    out = {**base, "market": "ML", "selection": side, "odds": odds, "model_prob": p, "market_prob": p_mkt,
           "edge": round(edge, 4), "fair_odds": market.prob_to_american(p)}
    ev = market.ev_per_unit(p, odds)
    sport = packet["game"]["sport"]
    if sport in (th.get("paused_sports") or []):                      # held back by the owner: shown as analysis, never as a bet
        return {**out, "reason_code": "paused", "reason": PAUSED.get(sport, f"We are not suggesting {sport.upper()} bets for now. The analysis is still shown.")}
    if coverage < th["play_min_coverage"]:
        return {**out, "reason_code": "coverage", "reason": f"We could check only {coverage:.0%} of the data we want for this game, "
                                                            f"and we need {th['play_min_coverage']:.0%} before we suggest a bet."}
    if edge > th["edge_error_cap"]:
        return {**out, "reason_code": "cap", "reason": "Our number is much further from the bookmaker's than it should be. That usually means "
                                                       "we are missing something, so we do not suggest a bet."}
    if edge < th["play_min_edge"]:
        return {**out, "reason_code": "edge", "reason": f"Our edge is only {edge:.1%}. We suggest a bet only when it is at least {th['play_min_edge']:.1%}."}
    if ev <= 0:
        return {**out, "reason_code": "price", "reason": "The bookmaker's price is worse than what our number says it should pay, so there is no edge."}
    units = market.units_for(edge, coverage, th["max_units"])
    return {**out, "verdict": "PLAY", "units": units, "confidence": market.confidence_for(edge, coverage),
            "rank_score": round(edge * coverage, 5), "ev": round(ev, 4), "reason": None}
