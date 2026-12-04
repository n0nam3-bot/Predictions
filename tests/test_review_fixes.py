"""The 2026-12-04 review: the model liked home teams too much (29 of 38 plays on the home side), hockey had no goalie, and nothing
showed it. A pause switch, a home-side check on the Status panel and a ledger report."""
import copy
import json
from datetime import timedelta

import ledger_report
import pytest

from picks import config, decide, model, ratings, records, status
from test_engine import mkstore, packet
from test_pipeline import T0

CFG = config.load()


# ---------------------------------------------------------------- the home advantage
def test_the_home_advantages_are_the_lowered_ones_and_still_favour_the_home_team():
    elo = CFG["model"]["elo"]
    assert (elo["nba"]["home"], elo["nhl"]["home"], elo["nfl"]["home"]) == (35, 22, 25)
    for sport in ("nba", "nhl", "nfl", "mlb", "ncaaf"):
        r = ratings.Ratings(elo[sport])
        assert 0.5 < r.p_home("A", "B") < 0.62                      # a real but modest edge for equal teams
    assert ratings.Ratings(elo["nba"]).p_home("A", "B") < 0.56      # it was 0.599 at 70 points


# ---------------------------------------------------------------- the pause switch
def play_packet():
    p = packet(p_elo=0.5)
    return p, {"p_home": 0.57, "p_away": 0.43, "adjustments": []}


def test_a_paused_sport_keeps_its_analysis_but_is_never_a_play():
    p, big = play_packet()
    assert decide.decide(p, big, 1.0, CFG)["verdict"] == "PLAY"                 # the same game, not paused
    paused = copy.deepcopy(CFG)
    paused["thresholds"]["paused_sports"] = [p["game"]["sport"]]
    d = decide.decide(p, big, 1.0, paused)
    assert d["verdict"] == "PASS" and d["reason_code"] == "paused" and d["units"] is None
    assert d["selection"] == "home" and d["model_prob"] == 0.57 and d["edge"] > 0.025          # the lean and the numbers are still shown
    assert "analysis is still shown" in d["reason"]


def test_the_pause_names_the_missing_goalie_or_pitcher():
    p, big = play_packet()
    for sport, word in (("nhl", "starting goalie"), ("mlb", "starting pitchers")):
        p["game"]["sport"] = sport
        cfg = copy.deepcopy(CFG)
        cfg["thresholds"]["paused_sports"] = [sport]
        assert word in decide.decide(p, big, 1.0, cfg)["reason"]
    p["game"]["sport"] = "nba"
    cfg = copy.deepcopy(CFG)
    cfg["thresholds"]["paused_sports"] = ["nba"]
    assert decide.decide(p, big, 1.0, cfg)["reason"].startswith("We are not suggesting NBA bets for now")
    assert CFG["thresholds"]["paused_sports"] == []                             # off until the owner decides


# ---------------------------------------------------------------- the home-side check
def lean(sport, n, bias, home_won=0.5, mkt=0.55):
    """n analysed games where the model gives the home team `bias` more than the bookmaker."""
    return [{"pick_id": f"{sport}{i}", "sport": sport, "verdict": "PASS", "lean_side": "home", "p_model_home": mkt + bias,
             "nv_post_home": mkt, "nv_close_home": None, "posted_ml": -110.0, "home_won": 1 if i < n * home_won else 0} for i in range(n)]


def test_the_lean_summary_reports_how_much_the_model_likes_home_teams():
    out = records.build_lean_summary(lean("nba", 60, 0.04, 0.55) + lean("nhl", 30, -0.01))
    assert out["nba"]["home_bias"] == pytest.approx(4.0, abs=0.01) and out["nba"]["home_won_pct"] == 55.0 and out["nba"]["home_market_pct"] == 55.0
    assert out["nhl"]["home_bias"] == pytest.approx(-1.0, abs=0.01) and out["all"]["home_bias"] == pytest.approx(2.33, abs=0.02)


def snapshot(s, rows):
    s.x("INSERT OR REPLACE INTO snapshots (key, json, updated_utc) VALUES ('leans', ?, ?)", (json.dumps(records.build_lean_summary(rows)), T0.isoformat()))


def home_row(s):
    return {i["name"]: i for i in status.compute(s, CFG, T0 + timedelta(minutes=1), {})["items"]}.get("Home-side check")


def test_the_status_panel_warns_when_a_sport_is_off_by_one_and_a_half_points():
    s = mkstore()
    snapshot(s, lean("nba", 60, 0.04, 0.55) + lean("nhl", 60, 0.004))
    row = home_row(s)
    assert row["state"] == "warn" and "NBA +4.0 points over 60 games" in row["detail"] and "NHL +0.4 points" in row["detail"]
    assert "NBA is off by 1.5 points or more" in row["detail"] and "home teams won 55%" in row["detail"]


def test_the_home_side_check_is_quiet_when_all_is_well_or_the_sample_is_small():
    s = mkstore()
    snapshot(s, lean("nba", 80, 0.006) + lean("nhl", 70, -0.004))
    row = home_row(s)
    assert row["state"] == "ok" and "Nothing is off by 1.5 points or more." in row["detail"]
    s2 = mkstore()
    snapshot(s2, lean("nba", 15, 0.08))                                          # under 20 games: not shown at all
    assert home_row(s2) is None
    s3 = mkstore()
    snapshot(s3, lean("nba", 30, 0.08))                                          # 20 to 49 games: shown, but too few to call it off
    assert home_row(s3)["state"] == "ok"


# ---------------------------------------------------------------- the ledger report
def pick(i, sport, side, verdict="PLAY", units=1, odds=110, model_p=0.52, mkt_p=0.48, rating=None, close=None, grade=None, profit=None):
    pj = {"lean_side": side, "model": {"rated": rating is not None, "rating_home": rating, "p_home": 0.5}, "market": {"no_vig_home": 0.5}}
    p = {"type": "pick", "id": f"g{i}", "game_id": f"g{i}", "sport": sport, "verdict": verdict, "selection": side, "units": units, "odds": odds,
         "model_prob": model_p, "market_prob": mkt_p, "edge": round(model_p - mkt_p, 4), "payload_json": json.dumps(pj)}
    g = None if grade is None else {"type": "grade", "pick_id": f"g{i}", "grade": grade, "profit_units": profit, "closing_odds": close}
    return p, g


def write_ledger(tmp_path, items):
    lines = []
    for p, g in items:
        lines.append(json.dumps(p))
        if g:
            lines.append(json.dumps(g))
    (tmp_path / "2026-12-01.ndjson").write_text("\n".join(lines) + "\n")
    return str(tmp_path)


def test_the_ledger_report_shows_the_home_skew_and_the_luck_check(tmp_path):
    items = [pick(i, "nba", "home", grade="L", profit=-1.0, close=110) for i in range(5)] + \
            [pick(5, "nhl", "home", grade="W", profit=1.1, close=100), pick(6, "nba", "away", grade="W", profit=1.1, close=110),
             pick(7, "nba", "away", grade="W", profit=1.1, close=105)] + \
            [pick(10 + i, "nba", "home", verdict="PASS", rating=0.66) for i in range(4)]
    picks, grades = ledger_report.load(write_ledger(tmp_path, items))
    text = "\n".join(ledger_report.report(picks, grades))
    assert "12 picks in the ledger, 8 plays, 8 graded" in text
    assert "home team                    1W   5L" in text and "away team                    2W   0L" in text
    assert "nhl                          1W   0L" in text
    assert "closing price identical to the posted price: 6 of 8" in text
    assert "plays on the home team" not in text                                  # none of the rated games were plays
    assert f"{'nba':5s} {4:4d} games: ratings alone +16.0 points" in text
    assert "if the bookmaker were exactly right" in text and "log loss (lower is better)" in text


def test_the_ledger_report_survives_an_empty_or_play_free_ledger(tmp_path):
    assert ledger_report.report({}, {}) == ["0 picks in the ledger, 0 plays, 0 graded", ""]
    only_pass = [pick(1, "nba", "home", verdict="PASS", rating=0.6)]
    picks, grades = ledger_report.load(write_ledger(tmp_path, only_pass))
    assert "0 plays, 0 graded" in ledger_report.report(picks, grades)[0]
