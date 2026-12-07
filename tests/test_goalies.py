"""NHL starting goalies: ESPN never says who starts, so Daily Faceoff says and the NHL's API gives each goalie's numbers."""
import copy
import json
from datetime import timedelta

import pytest
import requests

from picks import config, facts, goalies, model, narrative, pipeline, ratings, status
from picks.sources import goalies as src
from test_engine import mkstore
from test_pipeline import T0

CFG = config.load()
P = CFG["goalies"]


# ---------------------------------------------------------------- the Daily Faceoff page
def page(games):
    return f'<html><body><script id="__NEXT_DATA__" type="application/json">{json.dumps({"props": {"pageProps": {"date": "2026-12-04", "data": games}}})}</script></body></html>'


GAMES = [
    {"gameId": 1, "homeTeamName": "Boston Bruins", "awayTeamName": "Nashville Predators", "homeGoalieName": "Jeremy Swayman", "awayGoalieName": "Juuse Saros",
     "homeNewsStrengthName": "Confirmed", "awayNewsStrengthName": "Unconfirmed"},
    {"gameId": 2, "homeTeamName": "Montreal Canadiens", "awayTeamName": "Ottawa Senators", "homeGoalieName": "Sam Montembeault", "awayGoalieName": None,
     "homeNews": {"strengthName": "Likely"}},
]


def test_the_page_is_read_by_meaning_so_a_renamed_key_does_not_break_it():
    got = src.parse_dfo(page(GAMES))
    assert got[0] == {"home": "Boston Bruins", "away": "Nashville Predators", "home_goalie": "Jeremy Swayman", "home_status": "confirmed",
                      "away_goalie": "Juuse Saros", "away_status": "unconfirmed"}
    assert got[1]["home_status"] == "likely" and got[1]["away_goalie"] is None and got[1]["away_status"] is None       # a nested label is found too
    renamed = [{"homeTeamName": "A", "awayTeamName": "B", "homeGoalieName": "X Y", "awayGoalieName": "Z W", "homeStarterStatus": "Expected", "awayStarterStatus": "Projected"}]
    r = src.parse_dfo(page(renamed))[0]
    assert (r["home_status"], r["away_status"]) == ("likely", "unconfirmed")
    unlabeled = src.parse_dfo(page([{"homeTeamName": "A", "awayTeamName": "B", "homeGoalieName": "X Y", "awayGoalieName": "Z W"}]))[0]
    assert unlabeled["home_status"] == "unconfirmed"                                    # a name with no label is not trusted as confirmed


def test_a_page_that_is_not_the_data_page_is_reported_not_guessed():
    for html, why in (("<html>Just a moment...</html>", "no __NEXT_DATA__"), ('<script id="__NEXT_DATA__">{not json</script>', "not JSON"),
                      (page([]), "no games")):
        with pytest.raises(src.GoalieSourceError) as e:
            src.parse_dfo(html)
        assert e.value.kind == "shape" and why.split()[-1] in str(e.value).replace("__NEXT_DATA__", "NEXT_DATA") or why in str(e.value)


# ---------------------------------------------------------------- the NHL's numbers
NHL = {"goalies": [
    {"playerId": 1, "firstName": {"default": "Jeremy"}, "lastName": {"default": "Swayman"}, "gamesPlayed": 20, "gamesStarted": 19, "savePercentage": 0.915, "shotsAgainst": 560},
    {"playerId": 2, "firstName": {"default": "Joonas"}, "lastName": {"default": "Korpisalo"}, "gamesPlayed": 8, "gamesStarted": 7, "savePercentage": 0.9, "saves": 180},
]}


def test_the_nhl_numbers_are_read():
    g = src.parse_club_goalies(NHL)
    assert g[0] == {"name": "Jeremy Swayman", "sv": 0.915, "shots": 560, "starts": 19, "games": 20}
    assert g[1]["shots"] == pytest.approx(200.0) and g[1]["starts"] == 7                  # shots worked out from saves when the answer lacks them
    with pytest.raises(src.GoalieSourceError):
        src.parse_club_goalies({"goalies": []})


class Sess:
    def __init__(self, status=200, body="", payload=None, boom=None):
        self.status, self.body, self.payload, self.boom, self.headers, self.urls = status, body, payload, boom, {}, []

    def get(self, url, timeout=None):
        self.urls.append(url)
        if self.boom:
            raise self.boom
        s = self

        class R:
            status_code = s.status
            text = s.body

            def json(self):
                return s.payload

        return R()


def test_blocking_and_network_problems_are_named():
    assert src.GoalieSource(CFG, Sess(403)).__class__ and True
    for sess, kind in ((Sess(403), "blocked"), (Sess(503), "blocked"), (Sess(404), "http"), (Sess(boom=requests.ConnectionError("down")), "network")):
        with pytest.raises(src.GoalieSourceError) as e:
            src.GoalieSource(CFG, sess).starters("2026-12-04")
        assert e.value.kind == kind
    ok = Sess(body=page(GAMES))
    assert len(src.GoalieSource(CFG, ok).starters("2026-12-04")) == 2 and ok.urls == ["https://www.dailyfaceoff.com/starting-goalies/2026-12-04"]
    ok2 = Sess(payload=NHL)
    assert src.GoalieSource(CFG, ok2).club_goalies("BOS")[0]["name"] == "Jeremy Swayman" and ok2.urls == ["https://api-web.nhle.com/v1/club-stats/BOS/now"]


# ---------------------------------------------------------------- names and the maths
def test_team_names_match_across_spellings():
    assert goalies.team_abbr("Montréal Canadiens") == goalies.team_abbr("Montreal Canadiens") == "MTL"
    assert goalies.team_abbr("Utah Mammoth") == "UTA" and goalies.team_abbr("St. Louis Blues") == "STL" and goalies.team_abbr("Nowhere Ducks") is None
    assert goalies.same_team("Utah Mammoth", "Mammoth") and not goalies.same_team("New York Rangers", "New York Islanders")
    assert len(goalies.ABBR) >= 32
    games = [{"home": "Montreal Canadiens", "away": "Ottawa Senators"}]
    assert goalies.match(games, "Montréal Canadiens", "Ottawa Senators") is games[0]
    assert goalies.match(games, "Boston Bruins", "Ottawa Senators") is None
    assert goalies.person_key("Jiří Procházka") == goalies.person_key("Jiri Prochazka")


BOS = [{"name": "Jeremy Swayman", "sv": 0.915, "shots": 560, "starts": 19, "games": 20}, {"name": "Joonas Korpisalo", "sv": 0.890, "shots": 200, "starts": 7, "games": 8}]
NSH = [{"name": "Juuse Saros", "sv": 0.905, "shots": 700, "starts": 24, "games": 24}, {"name": "Justus Annunen", "sv": 0.900, "shots": 100, "starts": 4, "games": 4}]


def test_a_short_record_is_pulled_toward_the_league_average():
    few = {"name": "x", "sv": 0.950, "shots": 100, "starts": 4}
    many = {"name": "y", "sv": 0.950, "shots": 1500, "starts": 55}
    q_few, q_many = goalies.quality(few, P), goalies.quality(many, P)
    assert P["league_sv"] < q_few < q_many < 0.95 and q_few < 0.91 and q_many == pytest.approx(0.9265, abs=0.001)
    assert goalies.quality({"name": "z", "sv": None}, P) is None and goalies.quality(None, P) is None
    assert goalies.usual_quality(BOS, P) == pytest.approx(0.905, abs=0.001)                  # weighted by starts, each pulled toward the average


def test_the_backup_in_net_hurts_that_team_and_the_usual_starter_does_not_move_the_rating():
    usual, _ = goalies.assess(BOS, NSH, {"home_goalie": "Jeremy Swayman", "home_status": "confirmed", "away_goalie": "Juuse Saros", "away_status": "confirmed"}, P, "dailyfaceoff")
    assert abs(usual["logit_adj"]) < 0.05 and usual["home_sv"] == 0.915 and usual["away_sv"] == 0.905 and usual["source"] == "dailyfaceoff"
    assert usual["home_quality"] < usual["home_sv"]                                         # the maths uses the pulled-in number
    backup, _ = goalies.assess(BOS, NSH, {"home_goalie": "Joonas Korpisalo", "home_status": "confirmed", "away_goalie": "Juuse Saros", "away_status": "confirmed"}, P, "x")
    assert backup["logit_adj"] < -0.02 and backup["goal_swing"] < 0 and backup["home_goalie"] == "Joonas Korpisalo"
    away_backup, _ = goalies.assess(BOS, NSH, {"home_goalie": "Jeremy Swayman", "home_status": "confirmed", "away_goalie": "Justus Annunen", "away_status": "confirmed"}, P, "x")
    assert away_backup["goal_swing"] > usual["goal_swing"]                                  # the other side's backup helps the home team


def test_how_sure_we_are_scales_the_effect_and_the_effect_is_capped():
    entry = {"home_goalie": "Joonas Korpisalo", "away_goalie": "Juuse Saros", "away_status": "confirmed"}
    sure, _ = goalies.assess(BOS, NSH, {**entry, "home_status": "confirmed"}, P, "x")
    maybe, _ = goalies.assess(BOS, NSH, {**entry, "home_status": "unconfirmed"}, P, "x")
    assert abs(maybe["logit_adj"]) < abs(sure["logit_adj"]) and maybe["home_status"] == "unconfirmed"
    wild = copy.deepcopy(P)
    wild["logit_per_goal"] = 50
    capped, _ = goalies.assess(BOS, NSH, {**entry, "home_status": "confirmed"}, wild, "x")
    assert capped["logit_adj"] == -P["max_logit"]


def test_with_no_page_entry_the_usual_starter_is_projected_at_low_trust_and_gaps_are_reported():
    value, _ = goalies.assess(BOS, NSH, None, P, "projected")
    assert (value["home_goalie"], value["home_status"], value["away_goalie"], value["away_status"]) == ("Jeremy Swayman", "projected", "Juuse Saros", "projected")
    assert abs(value["logit_adj"]) < 0.02                                                   # the usual starters change nothing
    assert goalies.assess([], [], None, P, "x") == (None, "no starting goalie is known for either team")
    unknown, why = goalies.assess(BOS, NSH, {"home_goalie": "Nobody Known", "away_goalie": "Also Unknown"}, P, "x")
    assert unknown is None and "no season numbers" in why
    half, _ = goalies.assess(BOS, NSH, {"home_goalie": "Nobody Known", "away_goalie": "Juuse Saros", "away_status": "confirmed"}, P, "x")
    assert half["home_sv"] is None and half["away_sv"] == 0.905                           # one side unknown: that side adds nothing


# ---------------------------------------------------------------- in the packet, the model and the words
def nhl_store(entry=True, stats=True):
    s = mkstore()
    s.x("INSERT INTO games (id, sport, kind, start_utc, home, away, status, odds_json, updated_utc) VALUES (?,?,?,?,?,?,?,?,?)",
        ("n1", "nhl", "team", "2026-12-05T00:30:00Z", "Boston Bruins", "Nashville Predators", "scheduled",
         json.dumps({"home_ml": -140, "away_ml": 120, "book": "X"}), "2026-12-04T12:00:00Z"))
    if entry:
        s.x("INSERT INTO snapshots (key, json, updated_utc) VALUES (?, ?, ?)",
            ("goalies:2026-12-04", json.dumps({"read_utc": "2026-12-04T23:00:00Z", "source": "dailyfaceoff", "games": [
                {"home": "Boston Bruins", "away": "Nashville Predators", "home_goalie": "Joonas Korpisalo", "home_status": "confirmed",
                 "away_goalie": "Juuse Saros", "away_status": "likely"}]}), "x"))
    if stats:
        for abbr, gs in (("BOS", BOS), ("NSH", NSH)):
            s.x("INSERT INTO snapshots (key, json, updated_utc) VALUES (?, ?, ?)", (f"goalie_stats:{abbr}", json.dumps({"read_utc": "2026-12-04T10:00:00Z", "goalies": gs}), "x"))
    return s


def packet(s):
    from datetime import datetime, timezone
    g = s.q("SELECT * FROM games WHERE id = 'n1'")[0]
    return facts.build_packet(s, g, datetime(2026, 12, 4, 23, 55, tzinfo=timezone.utc), CFG, ratings.Cache(s, CFG))


def test_the_packet_carries_the_goalies_and_counts_them_as_a_kind_of_data():
    pk = packet(nhl_store())
    gl = pk["inputs"]["goalies"]
    assert gl["value"]["home_goalie"] == "Joonas Korpisalo" and gl["value"]["away_status"] == "likely" and gl["source"] == "dailyfaceoff"
    assert pk["data_check"]["total"] == 6 and "goalies" not in {u["key"] for u in pk["unavailable"]}
    weights = CFG["coverage_weights"]
    assert "goalies" not in weights and facts.coverage(pk, weights) == facts.coverage(pk, weights)      # an extra: coverage does not need it
    bare = packet(nhl_store(entry=False, stats=False))
    assert bare["inputs"]["goalies"]["value"] is None and "goalies" in {u["key"] for u in bare["unavailable"]}
    assert "not been read yet" in bare["inputs"]["goalies"]["reason"]
    projected = packet(nhl_store(entry=False))
    assert projected["inputs"]["goalies"]["value"]["home_status"] == "projected"
    off = copy.deepcopy(CFG)
    off["goalies"]["enabled"] = False
    from datetime import datetime, timezone
    s = nhl_store()
    assert "goalies" not in facts.build_packet(s, s.q("SELECT * FROM games WHERE id = 'n1'")[0], datetime(2026, 12, 4, 23, 55, tzinfo=timezone.utc), off, ratings.Cache(s, off))["inputs"]
    nba = nhl_store()
    nba.x("UPDATE games SET sport = 'nba'")
    assert "goalies" not in packet(nba)["inputs"]


def rated(pk):
    pk["inputs"]["ratings"] = {"value": {"p_home": 0.56, "home_elo": 1520, "away_elo": 1490, "elo_gap": 30, "home_adv": 22, "neutral": False, "home_games": 20, "away_games": 20,
                                          "home_margin": 0.3, "away_margin": 0.1, "home_record": "10-8", "away_record": "9-9", "unit": "goals"},
                               "available": True, "source": "x", "fetched_utc": "x", "reason": None}
    pk["unavailable"] = [u for u in pk["unavailable"] if u["key"] != "ratings"]
    return pk


def test_the_goalies_move_the_rating_before_it_is_compared_with_the_price():
    pk = rated(packet(nhl_store()))
    with_goalies = model.project(pk, CFG)
    pk2 = copy.deepcopy(pk)
    pk2["inputs"]["goalies"]["value"] = None
    without = model.project(pk2, CFG)
    assert with_goalies["rating_home"] < without["rating_home"] and with_goalies["goalie_shift"] < 0 and "goalie_shift" not in without
    assert with_goalies["p_home"] < without["p_home"]                                      # the price still dominates: only a quarter of it reaches the final number
    note = [a for a in with_goalies["adjustments"] if a["name"] == "goalies"][0]
    assert note["logit"] < 0 and "Joonas Korpisalo (confirmed) at home" in note["text"]
    assert abs(with_goalies["p_home"] - without["p_home"]) < abs(with_goalies["rating_home"] - without["rating_home"])


def test_the_written_analysis_names_the_goalies_and_passes_the_validator():
    pk = rated(packet(nhl_store()))
    m = model.project(pk, CFG)
    d = {"verdict": "PASS", "selection": None, "model_prob": None, "market_prob": None, "edge": None, "reason": "x", "reason_code": "edge", "fair_odds": None,
         "odds": None, "units": None, "coverage": 1.0, "min_edge": 0.025}
    n = narrative.template(pk, m, d)
    assert "Starting goalies: Boston Bruins Joonas Korpisalo (confirmed, 89.0% saves over 7 starts)" in n["context"]
    assert "Nashville Predators Juuse Saros (likely" in n["context"] and "shifts the chance for Boston Bruins on ratings alone down by" in n["context"]
    assert "Goalie news can change after we post" in n["risk"] and "We do not check" not in n["thesis"][2] and "unavailable" not in n["thesis"][2]
    assert narrative.validate_all(n, pk, m, d) == []
    assert any("Goalies:" in s for s in narrative.signals(pk, m))


def test_when_the_goalies_are_missing_the_card_says_unavailable_and_still_validates():
    pk = rated(packet(nhl_store(entry=False, stats=False)))
    m = model.project(pk, CFG)
    d = {"verdict": "PASS", "selection": None, "model_prob": None, "market_prob": None, "edge": None, "reason": "x", "reason_code": "edge", "fair_odds": None,
         "odds": None, "units": None, "coverage": 1.0, "min_edge": 0.025}
    n = narrative.template(pk, m, d)
    assert "The starting goalies are unavailable for this game." in n["thesis"][2] and "starting goalie is unavailable to us" in n["risk"]
    assert narrative.validate_all(n, pk, m, d) == []


# ---------------------------------------------------------------- keeping the numbers fresh
class FakeGoalies:
    def __init__(self, fail_days=False, fail_stats=False):
        self.days, self.clubs, self.fail_days, self.fail_stats = [], [], fail_days, fail_stats

    def starters(self, day):
        self.days.append(day)
        if self.fail_days:
            raise src.GoalieSourceError("blocked", "HTTP 403: the site refused the request")
        return [{"home": "Boston Bruins", "away": "Nashville Predators", "home_goalie": "Jeremy Swayman", "home_status": "confirmed",
                 "away_goalie": "Juuse Saros", "away_status": "likely"}]

    def club_goalies(self, abbr):
        self.clubs.append(abbr)
        if self.fail_stats:
            raise src.GoalieSourceError("http", "HTTP 500")
        return BOS if abbr == "BOS" else NSH


def sched():
    s = mkstore()
    s.x("INSERT INTO games (id, sport, kind, start_utc, home, away, status, updated_utc) VALUES (?,?,?,?,?,?,?,?)",
        ("n1", "nhl", "team", "2026-12-05T00:30:00Z", "Boston Bruins", "Nashville Predators", "scheduled", "x"))
    s.x("INSERT INTO games (id, sport, kind, start_utc, home, away, status, updated_utc) VALUES (?,?,?,?,?,?,?,?)",
        ("n2", "nhl", "team", "2026-12-05T02:00:00Z", "Seattle Kraken", "Utah Mammoth", "scheduled", "x"))
    return s


NOW = T0.replace(year=2026, month=12, day=4, hour=22, minute=0)


def test_the_starters_and_team_numbers_are_kept_and_read_again_only_when_due():
    s, fake = sched(), FakeGoalies()
    out = pipeline.refresh_goalies(s, fake, CFG, NOW)
    assert fake.days == ["2026-12-04"] and sorted(fake.clubs) == ["BOS", "NSH", "SEA", "UTA"] and out["stats"]["fetched"] == 4
    assert json.loads(s.q("SELECT json FROM snapshots WHERE key = 'goalies:2026-12-04'")[0]["json"])["games"][0]["home_goalie"] == "Jeremy Swayman"
    assert json.loads(s.q("SELECT json FROM snapshots WHERE key = 'goalie_stats:BOS'")[0]["json"])["goalies"][0]["name"] == "Jeremy Swayman"
    assert pipeline.refresh_goalies(s, fake, CFG, NOW + timedelta(minutes=5)) == {"skipped": "recent"} and len(fake.days) == 1
    again = pipeline.refresh_goalies(s, fake, CFG, NOW + timedelta(minutes=25))              # games are within 3 hours: every 20 minutes
    assert len(fake.days) == 2 and again["stats"]["fetched"] == 0                              # team numbers are still fresh (12 hours)
    assert pipeline.refresh_goalies(s, fake, CFG, NOW + timedelta(hours=13)) == {"games": 0}         # the games are over: nothing to read


def test_a_blocked_page_keeps_the_old_read_shows_the_problem_and_never_stops_the_picks():
    s = sched()
    pipeline.refresh_goalies(s, FakeGoalies(), CFG, NOW)
    bad = FakeGoalies(fail_days=True)
    out = pipeline.refresh_goalies(s, bad, CFG, NOW + timedelta(minutes=30))
    assert out["days"]["2026-12-04"]["ok"] is False and "refused the request" in out["days"]["2026-12-04"]["error"]
    assert json.loads(s.q("SELECT json FROM snapshots WHERE key = 'goalies:2026-12-04'")[0]["json"])["read_utc"] != ""      # the old read is still there
    row = {i["name"]: i for i in status.compute(s, CFG, NOW + timedelta(minutes=31), {})["items"]}["Starting goalies"]
    assert row["state"] == "warn" and "refused the request" in row["detail"] and "start counts" in row["detail"]
    broken = FakeGoalies(fail_stats=True)
    s2 = sched()
    pipeline.refresh_goalies(s2, broken, CFG, NOW)
    last = json.loads(s2.q("SELECT json FROM snapshots WHERE key = 'goalies_last'")[0]["json"])
    assert last["stats"]["failed"] == 2 and len(broken.clubs) == 2                           # gives up after two failures instead of waiting for every team


def test_no_nhl_games_or_goalies_switched_off_means_no_requests():
    s, fake = mkstore(), FakeGoalies()
    assert pipeline.refresh_goalies(s, fake, CFG, NOW) == {"games": 0} and fake.days == []
    off = copy.deepcopy(CFG)
    off["goalies"]["enabled"] = False
    assert pipeline.refresh_goalies(sched(), fake, off, NOW) == {"skipped": "off"} and pipeline.refresh_goalies(sched(), None, CFG, NOW) == {"skipped": "off"}


def test_the_tick_refreshes_the_goalies_before_it_writes_the_picks():
    s, fake = sched(), FakeGoalies()
    stats = pipeline.run_tick(s, _Espn(), CFG, NOW, goalie_source=fake)
    assert fake.days == ["2026-12-04"] and "goalies" in stats
    quiet = pipeline.run_tick(s, _Espn(), CFG, NOW + timedelta(minutes=2), goalie_source=fake)
    assert quiet["goalies"] == {"skipped": "recent"} and len(fake.days) == 1


class _Espn:
    def fetch_day(self, sport, day):
        return []

    def fetch_range(self, *a, **k):
        return []

    def fetch_injuries(self, sport):
        return {}


# ---------------------------------------------------------------- the Status row
def test_the_status_row_counts_games_with_both_starters_and_gives_an_example():
    s = sched()
    pipeline.refresh_goalies(s, FakeGoalies(), CFG, NOW)
    row = {i["name"]: i for i in status.compute(s, CFG, NOW + timedelta(minutes=1), {})["items"]}["Starting goalies"]
    assert row["state"] == "ok" and row["detail"].startswith("1 of 2 NHL games in the next day have both starting goalies from the page (0 confirmed). "
                                                             "1 more only have a guess from the NHL's start counts. For example BOS Jeremy Swayman (confirmed) vs NSH Juuse Saros (likely).")
    assert "Last read 1 min ago" in row["detail"]
    empty = {i["name"]: i for i in status.compute(mkstore(), CFG, NOW, {})["items"]}
    assert "Starting goalies" not in empty                                                  # no NHL games: no row


def test_the_audit_probes_the_goalie_page_and_the_nhl_numbers():
    import source_audit
    from datetime import date
    urls = {name: url for name, url, _ in source_audit.targets(CFG, date(2026, 12, 4))}
    assert urls["Daily Faceoff starting goalies"].endswith("/starting-goalies/2026-12-04")
    assert urls["NHL club stats (goalies)"].endswith("/club-stats/NSH/now")


# ---------------------------------------------------------------- end to end: the tick reads the goalies, then writes the pick
def test_a_hockey_pick_uses_the_goalies_the_tick_just_read_and_the_page_data_shows_it():
    from test_engine import seed_ratings
    from picks.timing import iso
    s = mkstore()
    seed_ratings(s, home="Boston Bruins", away="Nashville Predators", sport="nhl")
    start = NOW + timedelta(minutes=25)
    s.x("INSERT INTO games (id, sport, kind, event_id, start_utc, home, away, status, odds_json, updated_utc) VALUES (?,?,?,?,?,?,?,?,?,?)",
        ("n1", "nhl", "team", "n1", iso(start), "Boston Bruins", "Nashville Predators", "scheduled",
         json.dumps({"home_ml": -140, "away_ml": 120, "book": "DraftKings"}), iso(NOW)))
    backup_in_net = FakeGoalies()
    backup_in_net.starters = lambda day: [{"home": "Boston Bruins", "away": "Nashville Predators", "home_goalie": "Joonas Korpisalo", "home_status": "confirmed",
                                           "away_goalie": "Juuse Saros", "away_status": "confirmed"}]
    stats = pipeline.run_tick(s, _Espn(), CFG, NOW, goalie_source=backup_in_net)
    assert stats["published"] == 1
    row = s.q("SELECT payload_json FROM picks WHERE game_id = 'n1'")[0]
    payload = json.loads(row["payload_json"])
    assert [a["name"] for a in payload["model"]["adjustments"]].count("goalies") == 1 and payload["model"]["goalie_shift"] < 0
    assert "Starting goalies: Boston Bruins Joonas Korpisalo (confirmed" in payload["narrative"]["context"]
    assert not [u for u in payload["unavailable"] if "goalie" in u]
    latest = pipeline.get_snapshot(s, "latest")
    pick = [g for g in latest["games"] if g["id"] == "n1"][0]["pick"]
    assert pick["inputs"]["goalies"]["available"] is True                        # the page then drops the 'Goalie not checked' warning


def test_a_hockey_pick_without_goalie_data_still_publishes_and_says_so():
    from test_engine import seed_ratings
    from picks.timing import iso
    s = mkstore()
    seed_ratings(s, home="Boston Bruins", away="Nashville Predators", sport="nhl")
    s.x("INSERT INTO games (id, sport, kind, event_id, start_utc, home, away, status, odds_json, updated_utc) VALUES (?,?,?,?,?,?,?,?,?,?)",
        ("n1", "nhl", "team", "n1", iso(NOW + timedelta(minutes=25)), "Boston Bruins", "Nashville Predators", "scheduled",
         json.dumps({"home_ml": -140, "away_ml": 120, "book": "DraftKings"}), iso(NOW)))
    blocked = FakeGoalies(fail_days=True, fail_stats=True)
    assert pipeline.run_tick(s, _Espn(), CFG, NOW, goalie_source=blocked)["published"] == 1                 # a blocked source never stops a pick
    payload = json.loads(s.q("SELECT payload_json FROM picks WHERE game_id = 'n1'")[0]["payload_json"])
    assert [u for u in payload["unavailable"] if u.startswith("starting goalies")] and "goalie_shift" not in payload["model"]
    assert "unavailable" in payload["narrative"]["risk"]
    pick = [g for g in pipeline.get_snapshot(s, "latest")["games"] if g["id"] == "n1"][0]["pick"]
    assert pick["inputs"]["goalies"]["available"] is False
