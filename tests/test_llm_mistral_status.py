"""Mistral: the 402 on the owner's Status panel is the account (no plan), not the model name. New Status rows. AI time budget."""
import json
from datetime import timedelta

import pytest

from picks import config, llm, pipeline, status
from picks.timing import iso
from test_engine import mkstore
from test_pipeline import T0, Src, game

CFG = config.load()
CFG["llm"]["mistral"]["enabled"] = True        # the shipped config has it off (no free API any more); these tests exercise the provider
MODELS = CFG["llm"]["mistral"]["models"]


def items(out):
    return {i["name"]: i for i in out["items"]}


# ---------------------------------------------------------------- discovery
LISTING = {"data": [
    {"id": "mistral-large-latest", "capabilities": {"completion_chat": True}},
    {"id": "mistral-embed", "capabilities": {"completion_chat": False}},
    {"id": "mistral-small-latest", "capabilities": {"completion_chat": True}},
    {"id": "mistral-small-2603", "capabilities": {"completion_chat": True}},          # a dated name: the alias is used instead
    {"id": "codestral-latest", "capabilities": {"completion_chat": True}},
    {"id": "mistral-ocr-latest", "capabilities": {"completion_chat": False}},
    {"id": "magistral-medium-latest", "capabilities": {"completion_chat": True}},        # slow reasoning model: skipped
    {"id": "mistral-medium-latest", "capabilities": {"completion_chat": True}},
    {"id": "ministral-8b-latest", "capabilities": {"completion_chat": True}},
]}


def test_discovery_keeps_current_chat_aliases_small_first():
    assert llm.mistral_candidates(LISTING) == ["mistral-small-latest", "mistral-medium-latest", "ministral-8b-latest", "mistral-large-latest"]
    assert llm.mistral_candidates({}) == [] and llm.mistral_candidates({"message": "x"}) == [] and llm.mistral_candidates(None) == []


def test_config_lists_two_models_and_discovers_more():
    cfg = CFG["llm"]["mistral"]
    assert cfg["models"][0] == "mistral-small-latest" and len(cfg["models"]) >= 2 and cfg["discover"] is True
    assert llm.call_mistral.discover is llm.discover_mistral


class Script:
    def __init__(self, plan=None, listing=None):
        self.plan, self.calls, self.listing = plan or {}, [], listing

    def providers(self):
        def call(key, model, system, user):
            self.calls.append(("mistral", model))
            out = self.plan.get(("mistral", model), "{}")
            if isinstance(out, Exception):
                raise out
            return out

        if self.listing is not None:
            call.discover = lambda key: self.listing
        return [("mistral", "MISTRAL_API_KEY", call)]


def test_a_model_the_key_can_call_is_found_without_editing_config():
    s = mkstore()
    sc = Script(listing=["mistral-future-latest"])
    chain = llm.Chain(s, CFG, T0, {"MISTRAL_API_KEY": "k"}, sc.providers())
    assert chain.generate("s", "u")[1] == "mistral"
    assert sc.calls[0][1] == MODELS[0]                              # configured names first; discovery only adds to them


# ---------------------------------------------------------------- 402 is about the account
def test_no_plan_rests_every_model_of_the_provider_not_just_the_first():
    err = llm.LLMUnavailable("HTTP 402: You need a subscription to access this API.")
    s = mkstore()
    sc = Script({("mistral", MODELS[0]): err})
    with pytest.raises(llm.LLMUnavailable):
        llm.Chain(s, CFG, T0, {"MISTRAL_API_KEY": "k"}, sc.providers()).generate("s", "u")
    cool = json.loads(s.q("SELECT json FROM snapshots WHERE key = 'llm_cooldown'")[0]["json"])
    assert all(f"mistral/{m}" in cool and cool[f"mistral/{m}"]["until"] == iso(T0 + timedelta(minutes=30)) for m in MODELS)
    sc.calls.clear()
    with pytest.raises(llm.LLMUnavailable, match="cooling down"):
        llm.Chain(s, CFG, T0 + timedelta(minutes=10), {"MISTRAL_API_KEY": "k"}, sc.providers()).generate("s", "u")
    assert sc.calls == []                                           # no wasted call on the second model


def test_status_explains_that_mistral_ended_its_free_api():
    s = mkstore()
    env = {"MISTRAL_API_KEY": "k"}
    err = llm.LLMUnavailable("HTTP 402: You need a subscription to access this API.")
    sc = Script({("mistral", MODELS[0]): err})
    with pytest.raises(llm.LLMUnavailable):
        llm.Chain(s, CFG, T0, env, sc.providers()).generate("s", "u")
    d = items(status.compute(s, CFG, T0 + timedelta(minutes=1), env))["Mistral"]
    assert d["state"] == "bad" and "402" in d["detail"]
    assert "no longer includes API access on its free plan" in d["detail"] and "pay-as-you-go" in d["detail"] and "nothing is wrong with the key" in d["detail"].lower()
    assert "404" not in d["detail"] and "Experiment" not in d["detail"]


def test_a_refused_key_is_called_a_key_problem():
    assert "refused the key" in status._llm_hint("gemini", "HTTP 403: nope", True)
    assert "404" in status._llm_hint("gemini", "HTTP 404: model", True) and "wants a plan" in status._llm_hint("openrouter", "HTTP 402", False)


# ---------------------------------------------------------------- one run never waits for AI text for ever
def test_a_busy_run_stops_asking_for_ai_text_after_its_time_budget():
    s = mkstore()
    clock = {"t": 0.0}
    sc = Script()
    chain = llm.Chain(s, CFG, T0, {"MISTRAL_API_KEY": "k"}, sc.providers(), clock=lambda: clock["t"])
    chain.generate("s", "u")
    clock["t"] = CFG["llm"]["tick_seconds"] + 1
    with pytest.raises(llm.LLMUnavailable, match="used its AI text time"):
        chain.generate("s", "u")
    assert len(sc.calls) == 1


# ---------------------------------------------------------------- Status rows for fights, scores and fight predictions
def test_final_scores_row_flags_games_that_never_got_a_result():
    s = mkstore()
    start = T0 - timedelta(hours=12)
    src = Src([game("g1", start)])
    pipeline.run_schedule(s, src, CFG, start - timedelta(hours=1))
    d = items(status.compute(s, CFG, T0, {}))["Final scores"]
    assert d["state"] == "warn" and "1 games" in d["detail"]
    s.x("UPDATE games SET status = 'final', home_score = 1, away_score = 0, winner = 'home'")
    assert items(status.compute(s, CFG, T0, {}))["Final scores"]["state"] == "ok"


def test_fight_odds_and_fight_prediction_rows():
    s = mkstore()
    first = T0 + timedelta(hours=30)
    bouts = [game(f"b{i}", first + timedelta(hours=i), sport="ufc", kind="bout", event_id="E", event_name="Card", home=f"A{i}", away=f"B{i}",
                  home_record="10-2-0", away_record="8-3-0", odds=({"home_ml": -150, "away_ml": 130, "book": "X", "source": "demo"} if i == 0 else None))
             for i in range(3)]
    pipeline.run_schedule(s, Src(bouts), CFG, T0)
    d = items(status.compute(s, CFG, T0, {}))
    assert d["Fight odds"]["state"] == "warn" and d["Fight odds"]["detail"].startswith("1 of 3 upcoming fights have a line")
    assert d["Fight predictions"]["state"] == "idle"
    src = Src(bouts)
    pipeline.run_tick(s, src, CFG, first - timedelta(minutes=90))
    src.games = [dict(b, status="final", winner="home", method="Decision - Unanimous") for b in bouts]
    pipeline.run_tick(s, src, CFG, first + timedelta(hours=5))
    out = items(status.compute(s, CFG, first + timedelta(hours=5), {}))["Fight predictions"]
    assert out["state"] == "info" and out["detail"].startswith("3 of 3 winners called")           # corner 1 has the better record in each


# ---------------------------------------------------------------- a backup nobody calls is checked by itself
class Multi:
    """Gemini first, Mistral second: the order the chain really uses."""

    def __init__(self, plan=None):
        self.plan, self.calls = plan or {}, []

    def providers(self):
        def make(name):
            def call(key, model, system, user):
                self.calls.append((name, model, system))
                out = self.plan.get((name, model), self.plan.get(name, '{"ok": true}'))
                if isinstance(out, Exception):
                    raise out
                return out
            return call
        return [("gemini", "GEMINI_API_KEY", make("gemini")), ("mistral", "MISTRAL_API_KEY", make("mistral"))]


ENV2 = {"GEMINI_API_KEY": "g", "MISTRAL_API_KEY": "m"}
NO_PLAN = llm.LLMUnavailable("HTTP 402: You need a subscription to access this API.")


def stale_failure(s):
    """Five days ago Gemini failed once and Mistral was asked and refused; since then Gemini has answered every pick."""
    old = llm.Chain(s, CFG, T0 - timedelta(days=5), ENV2, Multi().providers())
    old._record("mistral", False, f"{MODELS[0]}: HTTP 402: You need a subscription to access this API.")
    recent = llm.Chain(s, CFG, T0 - timedelta(hours=1), ENV2, Multi().providers())
    recent._record("gemini", True, model="gemini-flash-lite-latest")


def test_a_backup_with_an_old_failure_is_a_warning_that_says_when_it_last_tried():
    s = mkstore()
    stale_failure(s)
    d = items(status.compute(s, CFG, T0, ENV2))
    assert d["Mistral"]["state"] == "warn"
    assert d["Mistral"]["detail"].startswith("Backup not working. Last try 5 days ago failed")
    assert d["Gemini"]["state"] == "ok"


def test_the_check_turns_a_stale_failure_green_once_the_plan_works():
    s = mkstore()
    stale_failure(s)
    m = Multi()                                                              # the free plan is active now: Mistral answers
    out = llm.Chain(s, CFG, T0, ENV2, m.providers()).probe()
    assert out == {"mistral": "ok"}                                          # Gemini answered an hour ago, so it is left alone
    assert [c[:2] for c in m.calls] == [("mistral", MODELS[0])] and "JSON" in m.calls[0][2]
    d = items(status.compute(s, CFG, T0 + timedelta(minutes=1), ENV2))
    assert d["Mistral"]["state"] == "ok" and "Working" in d["Mistral"]["detail"] and "1 of 300 calls today" in d["Mistral"]["detail"]
    assert llm.Chain(s, CFG, T0 + timedelta(minutes=5), ENV2, Multi().providers()).probe() == {}        # and it is not asked again for hours


def test_the_check_keeps_a_refusal_visible_and_rests_every_model_for_half_an_hour():
    s = mkstore()
    stale_failure(s)
    m = Multi({"mistral": NO_PLAN})
    assert llm.Chain(s, CFG, T0, ENV2, m.providers()).probe() == {"mistral": "auth"}
    cool = json.loads(s.q("SELECT json FROM snapshots WHERE key = 'llm_cooldown'")[0]["json"])
    assert all(cool[f"mistral/{x}"]["until"] == iso(T0 + timedelta(minutes=30)) for x in MODELS)
    d = items(status.compute(s, CFG, T0 + timedelta(minutes=1), ENV2))["Mistral"]
    assert d["state"] == "warn" and "Last try 1 min ago failed" in d["detail"] and "Cooling down" in d["detail"]
    m.calls.clear()
    assert llm.Chain(s, CFG, T0 + timedelta(minutes=10), ENV2, m.providers()).probe() == {} and m.calls == []        # resting: no call
    m.plan.clear()
    assert llm.Chain(s, CFG, T0 + timedelta(minutes=31), ENV2, m.providers()).probe() == {"mistral": "ok"}          # looked at again after the rest


def test_the_check_never_spends_more_than_the_daily_budget():
    s = mkstore()
    stale_failure(s)
    for _ in range(int(CFG["llm"]["mistral"]["daily_cap"] * 0.85)):
        s.x("INSERT INTO quota (key, used, cap, updated_utc) VALUES (?, 1, 1, ?) ON CONFLICT(key) DO UPDATE SET used = used + 1",
            (f"llm:mistral:{iso(T0)[:10]}", iso(T0)))
    m = Multi()
    assert llm.Chain(s, CFG, T0, ENV2, m.providers()).probe() == {} and m.calls == []


def test_the_main_writer_failing_is_still_a_failure_even_when_a_backup_answers():
    s = mkstore()
    chain = llm.Chain(s, CFG, T0, ENV2, Multi({"gemini": llm.LLMUnavailable("HTTP 404")}).providers())
    assert chain.generate("s", "u")[1] == "mistral"
    d = items(status.compute(s, CFG, T0 + timedelta(minutes=1), ENV2))
    assert d["Gemini"]["state"] == "bad" and d["Mistral"]["state"] == "ok"


# ---------------------------------------------------------------- the real tick does it, after the picks
def test_the_tick_checks_a_backup_that_has_never_been_asked(tmp_path, monkeypatch):
    from picks import cli, store

    class Resp:
        def __init__(self, body):
            self.status_code, self._body, self.text = 200, body, ""

        def json(self):
            return self._body

    def fake_post(url, headers=None, json=None, timeout=None):
        if "generativelanguage" in url:
            return Resp({"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]})
        return Resp({"choices": [{"message": {"content": '{"ok": true}'}}]})

    monkeypatch.setattr(llm.requests, "post", fake_post)
    monkeypatch.setattr(llm.requests, "get", lambda *a, **k: Resp({"models": [], "data": []}))
    env = {"PICKS_DB": str(tmp_path / "p.db"), "PICKS_LEDGER_DIR": str(tmp_path / "ledger"), "GEMINI_API_KEY": "g", "OPENROUTER_API_KEY": "o"}
    assert cli.main(["tick", "--now", T0.isoformat()], source=Src([]), env=env) == 0
    st = store.connect(env)
    seen = json.loads(st.q("SELECT json FROM snapshots WHERE key = 'llm_status'")[0]["json"])
    assert seen["openrouter"].get("ok_utc") and seen["gemini"].get("ok_utc")
    assert items(status.compute(st, CFG, T0 + timedelta(minutes=1), env))["OpenRouter"]["state"] == "ok"


def test_mistral_is_off_in_the_shipped_config_and_the_status_row_says_why():
    shipped = config.load()
    assert shipped["llm"]["mistral"]["enabled"] is False
    s = mkstore()
    d = items(status.compute(s, shipped, T0, {"MISTRAL_API_KEY": "k", "GEMINI_API_KEY": "g"}))
    assert d["Mistral"]["state"] == "off" and "ended free API access in November 2026" in d["Mistral"]["detail"]
    chain = llm.Chain(s, shipped, T0, {"MISTRAL_API_KEY": "k"}, Multi().providers())
    assert chain.available() == [] and chain.probe() == {}                          # never asked, never probed
    assert items(status.compute(s, shipped, T0, {"GEMINI_API_KEY": "g", "MISTRAL_API_KEY": "k"}))["Gemini"]["state"] != "warn"
