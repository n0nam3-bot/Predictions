"""Mistral: the 402 on the owner's Status panel is the account (no plan), not the model name. New Status rows. AI time budget."""
import json
from datetime import timedelta

import pytest

from picks import config, llm, pipeline, status
from picks.timing import iso
from test_engine import mkstore
from test_pipeline import T0, Src, game

CFG = config.load()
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
    assert all(f"mistral/{m}" in cool and cool[f"mistral/{m}"]["until"] == iso(T0 + timedelta(hours=6)) for m in MODELS)
    sc.calls.clear()
    with pytest.raises(llm.LLMUnavailable, match="cooling down"):
        llm.Chain(s, CFG, T0 + timedelta(hours=1), {"MISTRAL_API_KEY": "k"}, sc.providers()).generate("s", "u")
    assert sc.calls == []                                           # no wasted call on the second model


def test_status_says_the_account_needs_a_plan_not_a_new_model_name():
    s = mkstore()
    env = {"MISTRAL_API_KEY": "k"}
    err = llm.LLMUnavailable("HTTP 402: You need a subscription to access this API.")
    sc = Script({("mistral", MODELS[0]): err})
    with pytest.raises(llm.LLMUnavailable):
        llm.Chain(s, CFG, T0, env, sc.providers()).generate("s", "u")
    d = items(status.compute(s, CFG, T0 + timedelta(minutes=1), env))["Mistral"]
    assert d["state"] == "bad" and "402" in d["detail"]
    assert "not the model name" in d["detail"] and "Experiment" in d["detail"] and "console.mistral.ai" in d["detail"]
    assert "404" not in d["detail"]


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
