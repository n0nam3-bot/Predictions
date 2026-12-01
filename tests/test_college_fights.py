"""College football, neutral sites, fights (parsing, model, cards at T-90) and final scores that arrive minutes after the end."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from picks import config, decide, facts, fighters, model, narrative, pipeline, ratings, store
from picks.sources import espn, oddsapi
from picks.timing import iso
from test_engine import add_game, mkstore
from test_pipeline import Src, game

CFG = config.load()
T0 = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------- ESPN: college football and the new fields
def source_with(urls, body=None):
    src = espn.ESPNSource(CFG)
    src._get_json = lambda url, attempts=3, timeout=20: (urls.append(url) or (body or {"events": []}))
    return src


def test_college_football_asks_for_every_fbs_game_and_makes_no_injury_request():
    urls = []
    src = source_with(urls)
    src.fetch_day("ncaaf", date(2026, 11, 28))
    src.fetch_day("nfl", date(2026, 11, 29))
    assert urls[0].endswith("/football/college-football/scoreboard?dates=20261128&limit=300&groups=80")
    assert "groups" not in urls[1]
    assert src.fetch_injuries("ncaaf") == {} and len(urls) == 2                  # ESPN has no college injury report: no request at all


def team_event(neutral=None, **kw):
    comp = {"status": {"type": {"name": "STATUS_SCHEDULED", "state": "pre", "completed": False}},
            "competitors": [{"homeAway": "home", "team": {"displayName": "Redwood Stags"}},
                            {"homeAway": "away", "team": {"displayName": "Cedar Falls Hawks"}}]}
    if neutral is not None:
        comp["neutralSite"] = neutral
    return {"id": "9100", "date": "2026-12-05T01:00Z", "name": "Hawks at Stags", "season": {"year": 2026, "type": 2}, "competitions": [comp], **kw}


def test_neutral_site_flag_is_read_from_the_feed():
    assert espn.parse_team_event(team_event(neutral=True), "ncaaf")["neutral"] == 1
    assert espn.parse_team_event(team_event(neutral=False), "ncaaf")["neutral"] == 0
    assert espn.parse_team_event(team_event(), "ncaaf")["neutral"] == 0
    assert espn.parse_team_event(team_event(), "ncaaf")["start_utc"] == "2026-12-05T01:00:00Z"


# ---------------------------------------------------------------- ESPN: fights
def corner(name, record, order, winner=None, **kw):
    c = {"order": order, "athlete": {"displayName": name}, "records": [{"name": "overall", "summary": record}], **kw}
    if winner is not None:
        c["winner"] = winner
    return c


def bout(status="final", result=None, period=2, clock="3:21", winner_order=1, odds=None, **over):
    comp = {"id": "7001", "date": "2026-11-21T23:00Z", "type": {"id": "7", "abbreviation": "Lightweight"},
            "format": {"regulation": {"periods": 5}},
            "status": {"type": {"name": "STATUS_FINAL" if status == "final" else "STATUS_SCHEDULED",
                                "state": "post" if status == "final" else "pre", "completed": status == "final"},
                       "period": period, "displayClock": clock,
                       "result": result or {"name": "ko-tko", "description": "KO/TKO"}},
            "competitors": [corner("Ivo Brandt", "13-6-0", 2, winner_order == 2), corner("Tomas Reyes-Hale", "11-1-0", 1, winner_order == 1)]}
    if odds:
        comp["odds"] = odds
    comp.update(over)
    return {"events": [{"id": "5001", "date": "2026-11-21T22:00Z", "name": "UFC Fight Night: Test", "season": {"year": 2026, "type": 2},
                        "competitions": [comp]}]}


def parse_one(raw, sport="ufc"):
    return espn.parse_scoreboard(raw, sport, "bout")[0]


def test_a_finished_bout_carries_its_winner_records_weight_class_and_how_it_ended():
    b = parse_one(bout())
    assert (b["home"], b["away"], b["winner"], b["status"]) == ("Tomas Reyes-Hale", "Ivo Brandt", "home", "final")
    assert (b["home_record"], b["away_record"]) == ("11-1-0", "13-6-0")
    assert b["method"] == "KO/TKO, round 2, 3:21" and b["meta"] == {"weight_class": "Lightweight", "rounds": 5}
    assert b["start_utc"] == "2026-11-21T23:00:00Z" and b["home_score"] is None


def test_decisions_draws_and_no_contests():
    dec = parse_one(bout(result={"name": "decision-unanimous"}, period=3, clock="5:00", winner_order=2))
    assert dec["method"] == "Decision Unanimous" and dec["winner"] == "away"             # no round or clock after a decision
    nc = parse_one(bout(result={"description": "No Contest"}, winner_order=0))
    assert nc["winner"] == "no_contest"
    draw = parse_one(bout(result={"description": "Draw - Majority"}, winner_order=0))
    assert draw["winner"] == "draw"
    open_ = parse_one(bout(status="scheduled", winner_order=0))
    assert open_["winner"] is None and open_["method"] is None


def test_bout_odds_in_the_athlete_shape_are_read():
    odds = [{"provider": {"name": "DraftKings"}, "homeAthleteOdds": {"moneyLine": -250}, "awayAthleteOdds": {"moneyLine": 210}}]
    b = parse_one(bout(status="scheduled", odds=odds, winner_order=0))
    assert (b["odds"]["home_ml"], b["odds"]["away_ml"]) == (-250, 210)


def test_when_espn_labels_home_and_away_the_odds_follow_that_label():
    raw = bout(status="scheduled", winner_order=0)
    comps = raw["events"][0]["competitions"][0]["competitors"]
    comps[0]["homeAway"], comps[1]["homeAway"] = "home", "away"          # order 2 (Ivo Brandt) is the labelled home fighter
    b = parse_one(raw)
    assert (b["home"], b["away"]) == ("Ivo Brandt", "Tomas Reyes-Hale")


def test_contender_series_cards_come_through_the_ufc_feed_by_name():
    raw = bout(status="scheduled", winner_order=0)
    raw["events"][0]["name"] = "Dana White's Contender Series: Season 10, Week 7"
    b = parse_one(raw)
    assert b["sport"] == "dwcs" and b["id"].startswith("espn:dwcs:")


def test_one_odd_bout_does_not_drop_the_rest_of_the_card():
    raw = bout(status="scheduled", winner_order=0)
    good = raw["events"][0]["competitions"][0]
    bad = {**good, "id": "7002", "status": "not a dict", "competitors": [corner("A", "1-0-0", 1), corner("B", "2-0-0", 2)]}
    raw["events"][0]["competitions"] = [bad, good, {"date": "2026-11-21T23:00Z", "competitors": []}]            # a broken one, a good one, an empty one
    got = espn.parse_scoreboard(raw, "ufc", "bout")
    assert [g["id"] for g in got] == ["espn:ufc:7001"]


def test_a_bout_with_no_result_block_still_parses():
    raw = bout(winner_order=1)
    raw["events"][0]["competitions"][0]["status"].pop("result")
    assert parse_one(raw)["method"] is None


# ---------------------------------------------------------------- the fight model
P = CFG["model"]["mma"]


def test_records_parse():
    assert fighters.parse_record("20-5-0") == (20, 5, 0) and fighters.parse_record("12-3") == (12, 3, 0)
    assert fighters.parse_record("10-2-1 (1 NC)") == (10, 2, 1)
    assert fighters.parse_record("N/A") is None and fighters.parse_record(None) is None and fighters.parse_record("") is None


def test_fight_model_is_symmetric_shrunk_and_capped():
    a, b = fighters.assess("8-0-0", "11-4-0", P), fighters.assess("11-4-0", "8-0-0", P)
    assert a["p_home"] == pytest.approx(1 - b["p_home"], abs=1e-3) and 0.5 < a["p_home"] < P["max_prob"]
    assert fighters.assess("15-5-0", "15-5-0", P)["p_home"] == 0.5
    assert fighters.assess("30-0-0", "0-3-0", P)["p_home"] == P["max_prob"]                       # never more sure than the cap
    short, long_ = fighters.assess("2-0-0", "0-0-0", P)["p_home"], fighters.assess("20-0-0", "0-0-0", P)["p_home"]
    assert 0.5 < short < long_                                                                     # a short record counts for less
    assert fighters.assess("12-3-0", "N/A", P) is None
    assert a["home_fights"] == 8 and a["away_fights"] == 15 and a["prior_fights"] == P["prior_fights"]


# ---------------------------------------------------------------- neutral sites in the ratings
def test_a_neutral_site_has_no_home_edge():
    r = ratings.Ratings(CFG["model"]["elo"]["ncaaf"])
    assert r.p_home("A", "B") > 0.5 and r.p_home("A", "B", neutral=True) == 0.5
    home_edge = ratings.Ratings(CFG["model"]["elo"]["ncaaf"])
    neutral = ratings.Ratings(CFG["model"]["elo"]["ncaaf"])
    home_edge.update("A", "B", 31, 24)
    neutral.update("A", "B", 31, 24, neutral=True)
    assert neutral.elo["A"] > home_edge.elo["A"]                    # beating an equal team away from home is worth more than at home


def test_the_rating_build_reads_the_neutral_column():
    s = mkstore()
    for i in range(10):
        add_game(s, f"c{i}", "Redwood Stags", f"Opp {i}", f"2026-10-{i + 1:02d}T18:00:00Z", "final", "home", sport="ncaaf", hs=30, as_=20)
    s.x("UPDATE games SET neutral = 1 WHERE id IN ('c0','c1','c2','c3','c4')")
    neutral_run = ratings.build(s, "ncaaf", CFG, "2026-11-01T00:00:00Z")
    s.x("UPDATE games SET neutral = 0")
    home_run = ratings.build(s, "ncaaf", CFG, "2026-11-01T00:00:00Z")
    assert neutral_run.elo["Redwood Stags"] != home_run.elo["Redwood Stags"]


def test_college_football_has_no_injury_input_and_says_why():
    s = mkstore()
    add_game(s, "n1", "Redwood Stags", "Cedar Falls Hawks", "2026-11-22T18:00:00Z", odds={"home_ml": -200, "away_ml": 170, "book": "x"}, sport="ncaaf")
    g = s.q("SELECT * FROM games WHERE id = 'n1'")[0]
    pk = facts.build_packet(s, g, datetime(2026, 11, 22, 17, 30, tzinfo=timezone.utc), CFG, ratings.Cache(s, CFG))
    assert pk["inputs"]["injuries"]["value"] is None and "no injury report" in pk["inputs"]["injuries"]["reason"]
    assert pk["game"]["neutral"] is False and "injuries" in {u["key"] for u in pk["unavailable"]}


# ---------------------------------------------------------------- a fight, from the packet to the words
def add_bout(s, gid, a, b, ra, rb, odds=None, meta=None, start="2026-11-21T23:00:00Z"):
    s.x("INSERT INTO games (id, sport, kind, event_id, event_name, start_utc, home, away, status, home_record, away_record, odds_json, meta_json, updated_utc) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (gid, "ufc", "bout", "espn:5001", "UFC Fight Night: Test", start, a, b, "scheduled", ra, rb, json.dumps(odds) if odds else None,
         json.dumps(meta) if meta else None, start))
    return s.q("SELECT * FROM games WHERE id = ?", (gid,))[0]


NOW = datetime(2026, 11, 21, 21, 30, tzinfo=timezone.utc)


def judge(g, s):
    pk = facts.build_packet(s, g, NOW, CFG, ratings.Cache(s, CFG))
    m = model.project(pk, CFG)
    cov = facts.coverage(pk, CFG["coverage_weights"])
    return pk, m, decide.decide(pk, m, cov, CFG)


def test_a_fight_without_a_line_gets_a_records_only_lean_and_no_bet():
    s = mkstore()
    g = add_bout(s, "b1", "Tomas Reyes-Hale", "Ivo Brandt", "11-1-0", "13-6-0", meta={"weight_class": "Lightweight", "rounds": 3})
    pk, m, d = judge(g, s)
    assert m["no_market"] and m["p_home"] > 0.5
    assert d["verdict"] == "PASS" and d["selection"] == "home" and d["model_prob"] == m["p_home"] and d["edge"] is None
    assert pk["game"]["weight_class"] == "Lightweight" and pk["inputs"]["ratings"]["value"]["home_record"] == "11-1-0"
    text = narrative.template(pk, m, d)
    assert text["headline"] == "No bet. Our pick to win: Tomas Reyes-Hale"
    assert "betting price is unavailable" in text["thesis"][1] and "11-1-0" in text["matchup"]
    assert "Lightweight, 3 rounds" in text["context"]
    assert narrative.validate_all(text, pk, m, d) == []                # the template passes the same checks as AI text


def test_a_fight_with_a_line_blends_the_records_toward_the_market_and_still_passes():
    s = mkstore()
    g = add_bout(s, "b2", "Tomas Reyes-Hale", "Ivo Brandt", "11-1-0", "13-6-0", odds={"home_ml": -250, "away_ml": 210, "book": "X", "source": "the-odds-api"})
    pk, m, d = judge(g, s)
    assert not m.get("no_market") and m["market_home"] > 0.6
    assert min(m["rating_home"], m["market_home"]) <= m["p_home"] <= max(m["rating_home"], m["market_home"])
    cov = facts.coverage(pk, CFG["coverage_weights"])
    assert d["verdict"] == "PASS" and cov < CFG["thresholds"]["play_min_coverage"] and d["selection"] == "home"
    assert d["reason_code"] == "coverage"
    assert narrative.validate_all(narrative.template(pk, m, d), pk, m, d) == []


def test_a_fight_with_no_records_and_no_line_has_nothing_to_say():
    s = mkstore()
    g = add_bout(s, "b3", "Tomas Reyes-Hale", "Ivo Brandt", None, None)
    pk, m, d = judge(g, s)
    assert m is None and d["verdict"] == "PASS" and d["selection"] is None and "ratings" in {u["key"] for u in pk["unavailable"]}


def test_the_underdog_is_never_the_pick_just_for_price():
    s = mkstore()
    g = add_bout(s, "b4", "Marcus Vale", "Bruno Keane", "20-4-0", "17-5-0", odds={"home_ml": -400, "away_ml": 330, "book": "X"})
    _, m, d = judge(g, s)
    assert m["p_home"] > m["p_away"] and d["selection"] == "home"       # a fight pick is the predicted winner


# ---------------------------------------------------------------- a card, end to end
@pytest.fixture
def s():
    st = store.SqliteStore()
    store.migrate(st)
    return st


def bouts_of(first, n=4, **over):
    return [game(f"b{i}", first + timedelta(hours=i), sport="ufc", home=f"Fighter A{i}", away=f"Fighter B{i}", kind="bout", event_id="E1",
                 event_name="UFC Test Night", odds=None, home_record="10-2-0", away_record="8-3-0", meta={"weight_class": "Welterweight", "rounds": 3}, **over)
            for i in range(n)]


class FakeOdds:
    def __init__(self, events):
        self.events, self.calls = events, []

    def fetch(self, sport):
        self.calls.append(sport)
        return self.events


def test_the_whole_card_is_posted_at_t90_with_a_pick_for_every_fight(s):
    first = T0 + timedelta(hours=6)
    src = Src(bouts_of(first))
    pipeline.run_schedule(s, src, CFG, T0)
    assert pipeline.run_tick(s, src, CFG, first - timedelta(minutes=91))["published"] == 0
    assert pipeline.run_tick(s, src, CFG, first - timedelta(minutes=90))["published"] == 4
    rows = s.q("SELECT * FROM picks")
    assert len(rows) == 4 and {r["verdict"] for r in rows} == {"PASS"} and {r["tag"] for r in rows} == {"ON_TIME"}
    assert {r["published_utc"] for r in rows} == {iso(first - timedelta(minutes=90))}
    latest = pipeline.get_snapshot(s, "latest")
    for g in latest["games"]:
        assert g["pick"]["lean_name"] and g["pick"]["model_prob"] > 0.5 and g["weight_class"] == "Welterweight" and g["rounds"] == 3
        assert g["publish_at_utc"] == iso(first - timedelta(minutes=90))


def test_the_odds_api_fills_a_fight_line_by_fighter_name(s):
    first = T0 + timedelta(hours=6)
    src = Src(bouts_of(first, n=2))
    raw = [{"id": "x", "commence_time": iso(first), "home_team": "Fighter B0", "away_team": "Fighter A0",
            "bookmakers": [{"key": "draftkings", "title": "DraftKings", "markets": [{"key": "h2h", "outcomes": [
                {"name": "Fighter B0", "price": 140}, {"name": "Fighter A0", "price": -165}]}]}]}]
    odds = FakeOdds(oddsapi.parse_events(raw))
    pipeline.run_schedule(s, src, CFG, T0)
    pipeline.run_tick(s, src, CFG, first - timedelta(minutes=90), odds_source=odds)
    assert odds.calls == ["ufc"]
    p0 = s.q("SELECT p.* FROM picks p WHERE p.game_id = 'b0'")[0]
    assert p0["market_prob"] is not None and p0["odds"] is None or p0["market_prob"] is not None
    p1 = s.q("SELECT * FROM picks WHERE game_id = 'b1'")[0]
    assert p1["market_prob"] is None                                                # no line for that fight: records only
    g0 = s.q("SELECT odds_json FROM games WHERE id = 'b0'")[0]
    assert json.loads(g0["odds_json"])["home_ml"] == -165                           # oriented to our corner 1


def test_the_result_of_a_fight_reaches_the_page_data(s):
    first = T0 + timedelta(hours=6)
    games = bouts_of(first, n=2)
    src = Src(games)
    pipeline.run_schedule(s, src, CFG, T0)
    pipeline.run_tick(s, src, CFG, first - timedelta(minutes=90))
    done = [dict(g) for g in games]
    done[0].update(status="final", winner="home", method="KO/TKO, round 2, 3:21")
    src.games = done
    later = first + timedelta(hours=1)
    pipeline.run_tick(s, src, CFG, later)                                           # the live refresh picks the result up
    latest = pipeline.get_snapshot(s, "latest")
    g0 = [g for g in latest["games"] if g["id"] == "b0"][0]
    assert g0["status"] == "final" and g0["winner"] == "home" and g0["method"] == "KO/TKO, round 2, 3:21"


# ---------------------------------------------------------------- final scores arrive minutes after the end
def test_scores_of_games_in_play_are_refreshed_every_few_minutes_and_only_those(s):
    start = T0
    ended = game("g1", start, home="Ridge Bears", away="Iron Coast Smiths")
    later = game("g2", start + timedelta(hours=8), home="Westfield Foxes", away="Pine Valley Rams")
    src = Src([ended, later])
    pipeline.run_schedule(s, src, CFG, start - timedelta(hours=1))
    src.fetches.clear()
    assert pipeline.refresh_live(s, src, CFG, start - timedelta(minutes=5)) == 0            # nothing has started: no request
    assert src.fetches == []
    src.games = [dict(ended, status="final", home_score=101, away_score=96, winner="home"), later]
    now = start + timedelta(hours=3)
    assert pipeline.refresh_live(s, src, CFG, now) == 1 and len(src.fetches) == 1
    row = s.q("SELECT status, home_score, away_score FROM games WHERE id = 'g1'")[0]
    assert (row["status"], row["home_score"], row["away_score"]) == ("final", 101, 96)
    assert pipeline.refresh_live(s, src, CFG, now + timedelta(minutes=30)) == 0             # final games are left alone
    assert len(src.fetches) == 1


def test_refreshes_are_spaced_by_the_gap(s):
    start = T0
    src = Src([game("g1", start, status="in_progress")])
    pipeline.run_schedule(s, src, CFG, start - timedelta(hours=1))
    now = start + timedelta(hours=1)
    assert pipeline.refresh_live(s, src, CFG, now) == 1
    assert pipeline.refresh_live(s, src, CFG, now + timedelta(minutes=3)) == 0              # asked 3 minutes ago
    assert pipeline.refresh_live(s, src, CFG, now + timedelta(minutes=9)) == 1


def test_the_tick_reports_the_live_refresh_and_the_page_shows_the_final(s):
    start = T0
    src = Src([game("g1", start)])
    pipeline.run_schedule(s, src, CFG, start - timedelta(hours=3))
    src.games = [game("g1", start, status="final", home_score=110, away_score=104, winner="home")]
    stats = pipeline.run_tick(s, src, CFG, start + timedelta(hours=3))
    assert stats["live"] == 1
    g = [g for g in pipeline.get_snapshot(s, "latest")["games"] if g["id"] == "g1"][0]
    assert (g["status"], g["home_score"], g["away_score"]) == ("final", 110, 104)


# ---------------------------------------------------------------- the database learns the new columns
def test_an_old_database_gets_the_new_columns_once():
    s = store.SqliteStore()
    s.x("CREATE TABLE games (id TEXT PRIMARY KEY, sport TEXT NOT NULL, kind TEXT NOT NULL, event_id TEXT, event_name TEXT, "
        "start_utc TEXT NOT NULL, home TEXT NOT NULL, away TEXT NOT NULL, venue TEXT, status TEXT NOT NULL, home_score REAL, "
        "away_score REAL, winner TEXT, method TEXT, home_record TEXT, away_record TEXT, odds_json TEXT, "
        "missed INTEGER NOT NULL DEFAULT 0, updated_utc TEXT NOT NULL)")
    s.x("INSERT INTO games (id, sport, kind, start_utc, home, away, status, updated_utc) VALUES ('old','nba','team','2026-11-01T00:00:00Z','a','b','final','x')")
    store.migrate(s)
    cols = {r["name"] for r in s.q("PRAGMA table_info(games)")}
    assert {"neutral", "meta_json"} <= cols
    assert s.q("SELECT neutral, meta_json FROM games WHERE id = 'old'")[0] == {"neutral": 0, "meta_json": None}
    assert store.ensure_columns(s) == []                      # nothing left to add the second time
    store.migrate(s)                                          # and a repeat run is harmless


def test_neutral_flag_and_weight_class_survive_an_upsert_and_a_later_refresh_without_them(s):
    first = T0 + timedelta(hours=6)
    g = game("c1", first, sport="ncaaf", home="Redwood Stags", away="Cedar Falls Hawks", neutral=1, meta={"weight_class": "x"})
    pipeline.upsert_game(s, g, T0)
    row = s.q("SELECT neutral, meta_json FROM games WHERE id = 'c1'")[0]
    assert row["neutral"] == 1 and json.loads(row["meta_json"]) == {"weight_class": "x"}
    pipeline.upsert_game(s, {k: v for k, v in g.items() if k != "meta"}, T0 + timedelta(minutes=5))
    assert s.q("SELECT meta_json FROM games WHERE id = 'c1'")[0]["meta_json"] is not None      # a feed without the field does not erase it


def test_a_college_game_is_scheduled_and_the_history_load_covers_it(s):
    assert "ncaaf" in pipeline.feeds(CFG) and CFG["model"]["min_history"]["ncaaf"] >= 100
    s.x("INSERT INTO snapshots (key, json, updated_utc) VALUES ('backfill_complete', ?, ?)",
        (json.dumps({"at": iso(T0), "days": 240}), iso(T0)))                 # an older 'complete' note that does not list the new sport
    from picks import cli
    class Boom(Src):
        def fetch_range(self, *a, **k):
            raise RuntimeError("range not supported")
    assert cli.maybe_backfill(s, Boom([]), CFG, T0 + timedelta(hours=1)) is not False          # it starts again because ncaaf is thin
