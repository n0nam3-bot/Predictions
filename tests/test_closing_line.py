"""Closing-line value (CLV) compares the price we posted with the price at the start. On the owner's live data it read 0 for
six of seven graded plays because nothing refreshed the odds between posting (about 30 minutes before the start) and the
start. The tick now refreshes the odds of games that have a pick in the last minutes before the start."""
import json
from datetime import timedelta

import pytest

from picks import config, ledger, market, pipeline, records, status, store
from picks.timing import iso
from test_pipeline import Src, T0, game

CFG = config.load()


@pytest.fixture
def s():
    st = store.SqliteStore()
    store.migrate(st)
    return st


def pick_dict(gid, start, **kw):
    base = {"id": gid, "game_id": gid, "sport": "nba", "start_utc": iso(start), "published_utc": iso(start - timedelta(minutes=30)),
            "tag": "ON_TIME", "verdict": "PLAY", "market": "ML", "selection": "home", "line": None, "odds": -110.0, "fair_odds": -125.0,
            "model_prob": 0.55, "market_prob": 0.52, "edge": 0.03, "units": 1, "confidence": 5, "top_pick": 0, "rank_score": 0.1,
            "coverage": 1.0, "payload_json": "{}"}
    return {**base, **kw}


def moved(start, home_ml, away_ml, gid="g1"):
    return game(gid, start, odds={"home_ml": home_ml, "away_ml": away_ml, "book": "Demo", "source": "demo"})


def test_the_tick_refreshes_odds_in_the_last_minutes_so_the_closing_price_is_real(s):
    start = T0 + timedelta(hours=2)
    src = Src([game("g1", start)])                                           # -110 / -110 at posting
    pipeline.run_schedule(s, src, CFG, T0)
    assert pipeline.run_tick(s, src, CFG, start - timedelta(minutes=30))["published"] == 1
    assert pipeline.run_tick(s, src, CFG, start - timedelta(minutes=20))["closing"] == 0      # too early, nothing to do
    src.games = [moved(start, -125, 105)]                                    # the market moves toward the home side
    src.fetches.clear()
    assert pipeline.run_tick(s, src, CFG, start - timedelta(minutes=5))["closing"] == 1
    last = s.q("SELECT home_ml, away_ml, taken_utc FROM odds_snapshots WHERE game_id = 'g1' ORDER BY taken_utc, id")[-1]
    assert (last["home_ml"], last["away_ml"], last["taken_utc"]) == (-125, 105, iso(start - timedelta(minutes=5)))
    assert len(src.fetches) >= 1
    assert s.q("SELECT checked_utc FROM closing_checks WHERE game_id = 'g1'")[0]["checked_utc"] == iso(start - timedelta(minutes=5))
    close, clv = pipeline.closing_odds(s, pick_dict("g1", start, odds=-110.0))
    assert close == -125
    assert clv == pytest.approx(market.american_to_implied(-125) - market.american_to_implied(-110), abs=1e-4) and clv > 0.03


def test_an_unchanged_price_adds_no_snapshot_and_clv_is_honestly_zero(s):
    start = T0 + timedelta(hours=2)
    src = Src([game("g1", start)])
    pipeline.run_schedule(s, src, CFG, T0)
    pipeline.run_tick(s, src, CFG, start - timedelta(minutes=30))
    before = len(s.q("SELECT * FROM odds_snapshots WHERE game_id = 'g1'"))
    assert pipeline.run_tick(s, src, CFG, start - timedelta(minutes=5))["closing"] == 1
    assert len(s.q("SELECT * FROM odds_snapshots WHERE game_id = 'g1'")) == before
    assert pipeline.closing_odds(s, pick_dict("g1", start, odds=-110.0))[1] == 0


def test_only_games_with_a_pick_that_start_soon_are_refreshed_and_not_twice_in_two_minutes(s):
    start = T0 + timedelta(hours=2)
    soon, later, nopick = start, start + timedelta(minutes=40), start
    src = Src([game("g1", soon), game("g2", later, home="Other Home", away="Other Away"), game("g3", nopick, sport="nhl")])
    pipeline.run_schedule(s, src, CFG, T0)
    for gid, st_ in (("g1", soon), ("g2", later)):
        ledger.insert_pick(s, pick_dict(gid, st_))
    now = start - timedelta(minutes=5)
    src.fetches.clear()
    assert pipeline.capture_closing(s, src, CFG, now) == 1                   # g1 only: g2 starts in 45 minutes, g3 has no pick
    assert {f[0] for f in src.fetches} == {"nba"}
    src.fetches.clear()
    assert pipeline.capture_closing(s, src, CFG, now + timedelta(minutes=1)) == 0     # refreshed a minute ago
    assert src.fetches == []
    assert pipeline.capture_closing(s, src, CFG, now + timedelta(minutes=3)) == 1     # old enough again, still before the start
    assert pipeline.capture_closing(s, src, CFG, start + timedelta(minutes=1)) == 0   # never after the start


def test_a_failing_closing_refresh_cannot_break_the_tick(s, monkeypatch):
    start = T0 + timedelta(hours=2)
    src = Src([game("g1", start)])
    pipeline.run_schedule(s, src, CFG, T0)
    pipeline.run_tick(s, src, CFG, start - timedelta(minutes=30))
    monkeypatch.setattr(pipeline, "capture_closing", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    r = pipeline.run_tick(s, src, CFG, start - timedelta(minutes=5))
    assert r["closing"] == 0 and pipeline.get_snapshot(s, "sources")["closing"]["ok"] is False


def test_records_average_the_closing_line_value_of_decided_plays():
    now = "2026-11-15T18:00:00Z"
    rows = [{"verdict": "PLAY", "sport": "nba", "odds": -110, "units": 1, "start_utc": "2026-11-14T23:00:00Z", "grade": "W", "clv": 0.02},
            {"verdict": "PLAY", "sport": "nba", "odds": -110, "units": 1, "start_utc": "2026-11-14T23:30:00Z", "grade": "L", "clv": -0.01},
            {"verdict": "PLAY", "sport": "nhl", "odds": 120, "units": 2, "start_utc": "2026-11-14T23:45:00Z", "grade": "W", "clv": 0},
            {"verdict": "PLAY", "sport": "nhl", "odds": 120, "units": 2, "start_utc": "2026-11-14T23:50:00Z", "grade": "V", "clv": 0.05},    # voids are not counted
            {"verdict": "PLAY", "sport": "nhl", "odds": 120, "units": 2, "start_utc": "2026-11-15T23:50:00Z", "grade": None},
            {"verdict": "PLAY", "sport": "nba", "odds": -110, "units": 1, "start_utc": "2026-11-14T23:55:00Z", "grade": "W", "clv": None}]  # no closing price stored
    o = records.build_records(rows, now)["overall"]
    assert o["clv_n"] == 3 and o["clv_beat"] == 1
    assert o["clv"] == pytest.approx(100 * (0.02 - 0.01 + 0) / 3, abs=0.01)
    assert records.build_records([], now)["overall"]["clv"] is None


def seed_graded(s, specs, checked=True):
    for i, (grade, clv) in enumerate(specs):
        start = T0 - timedelta(days=1, minutes=i)
        ledger.insert_pick(s, pick_dict(f"c{i}", start))
        if checked:
            s.x("INSERT INTO closing_checks (game_id, checked_utc) VALUES (?, ?)", (f"c{i}", iso(start - timedelta(minutes=4))))
        s.x("INSERT INTO grades (pick_id, grade, reason, home_score, away_score, profit_units, closing_odds, clv, graded_utc, source) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)", (f"c{i}", grade, "", 100, 90, 0.9, -110, clv, iso(T0), "test"))


def test_status_summarises_closing_line_value(s):
    d = {i["name"]: i for i in status.compute(s, CFG, T0, {})["items"]}
    assert d["Closing line value"]["state"] == "idle" and "No graded plays with a captured closing price yet" in d["Closing line value"]["detail"]
    seed_graded(s, [("W", 0.02), ("L", 0.0), ("W", -0.005), ("V", 0.3)])
    d = {i["name"]: i for i in status.compute(s, CFG, T0, {})["items"]}
    detail = d["Closing line value"]["detail"]
    assert d["Closing line value"]["state"] == "info"
    assert detail.startswith("+0.50 points on average over 3 graded plays; 1 of 3 got a better price than the close, 1 saw no price move")
    assert "few hundred plays" in detail


def test_status_ignores_graded_plays_whose_closing_price_was_never_captured(s):
    seed_graded(s, [("W", 0.0), ("L", 0.0)], checked=False)                 # the zeros from before the closing refresh existed
    d = {i["name"]: i for i in status.compute(s, CFG, T0, {})["items"]}
    assert d["Closing line value"]["state"] == "idle"
    rows = [{"verdict": "PLAY", "sport": "nba", "odds": -110, "units": 1, "start_utc": "2026-11-14T23:00:00Z", "grade": "W", "clv": 0.0, "closed": False},
            {"verdict": "PLAY", "sport": "nba", "odds": -110, "units": 1, "start_utc": "2026-11-14T23:30:00Z", "grade": "W", "clv": 0.04, "closed": True}]
    o = records.build_records(rows, "2026-11-15T18:00:00Z")["overall"]
    assert o["clv_n"] == 1 and o["clv"] == pytest.approx(4.0, abs=0.01)


def lean_payload(home_ml=-110, away_ml=-110, side="home", p_home=0.62):
    return json.dumps({"market": {"home_ml": home_ml, "away_ml": away_ml}, "lean_side": side, "model": {"p_home": p_home}})


def finished(s, gid, start, home, away, winner="home", odds_close=None):
    pipeline.upsert_game(s, game(gid, start, home=home, away=away), start - timedelta(hours=1))                       # posted at -110 / -110
    if odds_close:
        pipeline.upsert_game(s, game(gid, start, home=home, away=away, odds=odds_close), start - timedelta(minutes=5))
    pipeline.upsert_game(s, game(gid, start, home=home, away=away, status="final", home_score=100, away_score=90, winner=winner), T0)


def test_every_finished_analysed_game_is_recorded_once_with_a_closing_price_only_if_it_was_checked(s):
    start = T0 - timedelta(hours=5)
    moved_close = {"home_ml": -140, "away_ml": 120, "book": "Demo", "source": "demo"}
    finished(s, "g1", start, "A", "B", odds_close=moved_close)
    finished(s, "g2", start, "C", "D")
    finished(s, "g3", start, "E", "F", winner="draw")                                                              # a tie has no side to judge
    s.x("INSERT INTO closing_checks (game_id, checked_utc) VALUES ('g1', ?)", (iso(start - timedelta(minutes=5)),))
    for gid in ("g1", "g2", "g3"):
        ledger.insert_pick(s, pick_dict(gid, start, verdict="PASS", selection=None, odds=None, payload_json=lean_payload()))
    ledger.insert_pick(s, pick_dict("g4", start, verdict="PASS", selection=None, odds=None, payload_json="{}"))       # no market or model in the payload
    assert pipeline.record_leans(s, T0) == 2
    rows = {r["pick_id"]: r for r in s.q("SELECT * FROM lean_results")}
    assert set(rows) == {"g1", "g2"} and rows["g1"]["home_won"] == 1 and rows["g1"]["posted_ml"] == -110
    assert rows["g1"]["nv_post_home"] == pytest.approx(0.5) and rows["g1"]["nv_close_home"] == pytest.approx(0.5621, abs=1e-3)
    assert rows["g2"]["nv_close_home"] is None                                                                     # never checked: not a closing price
    assert pipeline.record_leans(s, T0) == 0                                                                       # once per pick
    snap = pipeline.get_snapshot(s, "leans")["all"]
    assert snap["n"] == 2 and snap["clv_n"] == 1 and snap["clv"] == pytest.approx(6.21, abs=0.02)


def test_the_lean_summary_adds_up():
    rows = [{"sport": "nba", "lean_side": "home", "home_won": 1, "p_model_home": 0.6, "nv_post_home": 0.5, "nv_close_home": 0.55, "posted_ml": -110},
            {"sport": "nba", "lean_side": "away", "home_won": 1, "p_model_home": 0.4, "nv_post_home": 0.5, "nv_close_home": 0.55, "posted_ml": 120},
            {"sport": "nhl", "lean_side": "home", "home_won": 0, "p_model_home": 0.55, "nv_post_home": 0.5, "nv_close_home": None, "posted_ml": -110}]
    out = records.build_lean_summary(rows)
    a = out["all"]
    assert a["n"] == 3 and a["lean_won_pct"] == 33.3 and a["flat_roi"] == pytest.approx(-36.4, abs=0.1)
    assert a["clv_n"] == 2 and a["clv"] == 0.0 and a["clv_beat_pct"] == 50.0                                       # +5 toward the first lean, -5 toward the second
    assert a["ll_market"] == pytest.approx(0.6931, abs=1e-4) and a["ll_model"] == pytest.approx(0.7419, abs=1e-4)
    assert a["ll_edge"] == pytest.approx(-0.0488, abs=1e-3)                                                        # here the market scored better
    assert out["nba"]["n"] == 2 and out["nhl"]["clv"] is None and records.build_lean_summary([]) == {}


def test_status_shows_the_model_check_in_plain_words(s):
    d = {i["name"]: i for i in status.compute(s, CFG, T0, {})["items"]}
    assert "Model check, all analysed games" not in d
    pipeline.put_snapshot(s, "leans", {"all": {"n": 120, "lean_won_pct": 55.8, "flat_roi": 2.14, "clv_n": 80, "clv": 0.31, "clv_beat_pct": 58.0,
                                               "ll_model": 0.6811, "ll_market": 0.6832, "ll_edge": 0.0021}}, T0)
    detail = {i["name"]: i for i in status.compute(s, CFG, T0, {})["items"]}["Model check, all analysed games"]["detail"]
    assert "120 analysed games" in detail and "won 56%" in detail and "+2.1% ROI" in detail
    assert "Over 80 with a closing price the market moved +0.31 points toward the model's side on average (58% of games)" in detail
    assert "model 0.681, market 0.683" in detail and "several hundred games" in detail


def test_a_failed_refresh_is_not_recorded_as_a_closing_check(s):
    start = T0 + timedelta(hours=2)
    src = Src([game("g1", start)])
    pipeline.run_schedule(s, src, CFG, T0)
    ledger.insert_pick(s, pick_dict("g1", start))
    src.fetch_day = lambda sport, day: (_ for _ in ()).throw(RuntimeError("ESPN request failed: HTTP 503"))
    assert pipeline.capture_closing(s, src, CFG, start - timedelta(minutes=5)) == 0
    assert s.q("SELECT * FROM closing_checks") == []                                  # the old price would have been passed off as the close
    assert pipeline.get_snapshot(s, "sources")["scoreboard:nba"]["ok"] is False
