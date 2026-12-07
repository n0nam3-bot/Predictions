"""Plain-language status of every connection, written to the 'integrations' snapshot after each run."""
import json
from datetime import timedelta

from . import __version__
from . import goalies as goalies_mod
from .timing import iso, parse_utc

LLM = [("gemini", "Gemini", "GEMINI_API_KEY"), ("mistral", "Mistral", "MISTRAL_API_KEY"),
       ("cloudflare", "Cloudflare Workers AI", "CLOUDFLARE_AI"), ("openrouter", "OpenRouter", "OPENROUTER_API_KEY")]


def _snap(store, key, default):
    rows = store.q("SELECT json FROM snapshots WHERE key = ?", (key,))
    return json.loads(rows[0]["json"]) if rows else default


def _ago(now, iso_s):
    m = int((now - parse_utc(iso_s)).total_seconds() // 60)
    return f"{m} min ago" if m < 120 else f"{m // 60} h ago" if m < 2880 else f"{m // 1440} days ago"


def _cooling(cool, name, now):
    """' Cooling down: model (back in 4 min).' for the provider's models that are on a cooldown."""
    t, out = iso(now), []
    for k, v in sorted(cool.items()):
        if k.startswith(name + "/") and v.get("until", "") > t:
            mins = max(1, round((parse_utc(v["until"]) - parse_utc(now)).total_seconds() / 60))
            out.append(f"{k.split('/', 1)[1]} (back in {mins} min)" if mins < 120 else f"{k.split('/', 1)[1]} (back in {mins // 60} h)")
    return (" Cooling down: " + ", ".join(out) + ".") if out else ""


LLM_OFF = {"mistral": "Switched off. Mistral ended free API access in November 2026: its API now answers HTTP 402 until pay-as-you-go billing "
                      "with prepaid credits is switched on, even with a valid key. The site does not need it. To use it, add billing at "
                      "console.mistral.ai and set enabled: true under llm: mistral in config.yaml."}


def _llm_hint(name, error, many):
    """What to do about a failed AI provider. A 402 or 403 is about the account or key, never about the model name."""
    e = error or ""
    if "HTTP 402" in e or "need a subscription" in e.lower():
        if name == "mistral":
            return ("Mistral no longer includes API access on its free plan (changed in November 2026): a valid key is still refused with "
                    "402 until pay-as-you-go billing with prepaid credits is on. Nothing is wrong with the key or the model name. "
                    "The site does not depend on Mistral: the other writers cover for it.")
        return "This is about the account, not the model name: the provider wants a plan or credit."
    if "HTTP 401" in e or "HTTP 403" in e:
        return "The provider refused the key. Check the GitHub secret for a typo or a revoked key."
    return ("It switches models by itself. If it says 404, a model name in config.yaml is out of date." if many
            else "If it says 404, the model name in config.yaml is out of date.")


def compute(store, cfg, now, env):
    now = parse_utc(now)
    items = []

    def add(group, name, state, detail):
        items.append({"group": group, "name": name, "state": state, "detail": detail})

    # --- updates
    last = store.q("SELECT MAX(at_utc) AS m FROM heartbeat WHERE kind = 'tick'")[0]["m"]
    if not last:
        add("Updates", "Updater", "bad", "Has never run. Run the Pipeline workflow with task tick, then set up the outside timer.")
    else:
        age = (now - parse_utc(last)).total_seconds() / 60
        add("Updates", "Updater", "ok" if age <= 15 else "warn" if age <= 60 else "bad",
            f"Last ran {_ago(now, last)}." + ("" if age <= 15 else " It should run every 5 minutes: check the outside timer."))
    pub = store.q("SELECT MAX(published_utc) AS m FROM picks")[0]["m"]
    add("Updates", "Last pick posted", "ok" if pub else "idle", _ago(now, pub) if pub else "No pick posted yet.")

    # --- odds
    lo, hi = iso(now - timedelta(hours=1)), iso(now + timedelta(hours=36))
    rows = store.q("SELECT odds_json FROM games WHERE kind = 'team' AND status = 'scheduled' AND start_utc BETWEEN ? AND ?", (lo, hi))
    with_ml = sum(1 for r in rows if r["odds_json"] and json.loads(r["odds_json"]).get("home_ml") is not None)
    key = (env.get("ODDS_API_KEY") or "").strip()
    if not rows:
        add("Odds", "ESPN odds", "idle", "No upcoming team games to check.")
    elif key and with_ml < len(rows):
        add("Odds", "ESPN odds", "ok" if with_ml else "warn",
            f"{with_ml} of {len(rows)} upcoming games have a moneyline. The Odds API fills in the rest when they come due.")
    else:
        add("Odds", "ESPN odds", "ok" if with_ml == len(rows) else "warn" if with_ml else "bad",
            f"{with_ml} of {len(rows)} upcoming games have a moneyline." + ("" if with_ml else " Add the ODDS_API_KEY secret for a fallback."))
    used = store.q("SELECT used, cap FROM quota WHERE key = ?", (f"oddsapi:{iso(now)[:7]}",))
    sources = _snap(store, "sources", {})
    odds_err = [f"{k.split(':')[1]}: {v['detail']}" for k, v in sources.items() if k.startswith("odds:") and not v["ok"]]
    if not key:
        add("Odds", "The Odds API", "off", "Not set up. Only needed if ESPN has no odds. Add the GitHub secret ODDS_API_KEY.")
    elif odds_err:
        add("Odds", "The Odds API", "bad", "Key is set but the last call failed: " + "; ".join(odds_err)[:140])
    elif not used:
        miss = len(rows) - with_ml
        add("Odds", "The Odds API", "idle", "Key is set. " + (f"{miss} upcoming games have no ESPN odds; they are filled from here when they come due." if miss else "Not needed so far because ESPN supplies the odds."))
    else:
        add("Odds", "The Odds API", "ok", f"Working. {used[0]['used']} of {used[0]['cap']} credits used this month.")

    bouts = store.q("SELECT odds_json FROM games WHERE kind = 'bout' AND status = 'scheduled' AND start_utc BETWEEN ? AND ?",
                    (lo, iso(now + timedelta(days=4))))
    if bouts:
        have_b = sum(1 for r in bouts if r["odds_json"] and json.loads(r["odds_json"]).get("home_ml") is not None)
        add("Odds", "Fight odds", "ok" if have_b == len(bouts) else "warn" if have_b else "idle",
            f"{have_b} of {len(bouts)} upcoming fights have a line. ESPN is read first and The Odds API fills gaps when the card comes due; "
            "a fight with no line still gets a records-only lean.")

    # --- AI text
    st = _snap(store, "llm_status", {})
    cool = _snap(store, "llm_cooldown", {})
    today = iso(now)[:10]
    quota = {r["key"].split(":")[1]: r for r in store.q("SELECT * FROM quota WHERE key LIKE ?", (f"llm:%:{today}",))}
    working = []
    answering = {n for n, i in st.items() if i.get("ok_utc") and i["ok_utc"] > i.get("error_utc", "")}      # providers whose last try worked
    on = lambda n: cfg.get("llm", {}).get(n, {}).get("enabled", True) is not False
    primary = next((n for n, _, k in LLM if (env.get(k) or "").strip() and on(n)), None)                 # the first writer in line
    for name, label, envkey in LLM:
        val = (env.get(envkey) or "").strip()
        if not on(name):
            add("AI text", label, "off", LLM_OFF.get(name, f"Switched off in config.yaml (llm: {name}: enabled)."))
            continue
        info, q = st.get(name, {}), quota.get(name)
        cap = cfg.get("llm", {}).get(name, {}).get("daily_cap", 0)
        if not val:
            add("AI text", label, "off", f"Not set up. Add the GitHub secret {envkey}.")
        elif name == "cloudflare" and ":" not in val:
            add("AI text", label, "bad", "The value must look like ACCOUNT_ID:API_TOKEN.")
        elif info.get("error_utc") and info["error_utc"] >= info.get("ok_utc", ""):
            conf = cfg.get("llm", {}).get(name, {})
            many = len(conf.get("models") or []) > 1 or conf.get("discover")
            covered = bool(answering - {name}) and name != primary   # a backup that fails while another writer answers is only a warning
            add("AI text", label, "warn" if covered else "bad",
                f"{'Backup not working' if covered else 'Not working'}. Last try {_ago(now, info['error_utc'])} failed: {info['error'][:120]}."
                f"{_cooling(cool, name, now)} " + _llm_hint(name, info["error"], many))
        elif info.get("ok_utc"):
            working.append(label)
            add("AI text", label, "ok", f"Working. {q['used'] if q else 0} of {cap} calls today, last success {_ago(now, info['ok_utc'])}"
                + (f" ({info['ok_model']})" if info.get("ok_model") else "") + f".{_cooling(cool, name, now)}")
        else:
            add("AI text", label, "idle", "Key is set. Not called yet: it is used when a pick is posted.")
    add("AI text", "Analysis text comes from", "ok" if working else "idle", working[0] if working else "The built-in template (no AI provider has succeeded yet).")

    # --- data
    live = {sp for sp, spec in cfg["sports"].items() if "via" not in spec}          # ignore feeds we no longer fetch
    feeds = {k: v for k, v in sources.items() if k.startswith("scoreboard:") and k.split(":")[1] in live}
    inj = {k: v for k, v in sources.items() if k.startswith("injuries:") and k.split(":")[1] in live}
    for label, grp in (("Game feeds", feeds), ("Injury feeds", inj)):
        if not grp:
            add("Data", label, "idle", "Not fetched yet.")
        else:
            bad = [k.split(":")[1] + " (" + v["detail"][:60] + ")" for k, v in grp.items() if not v["ok"]]
            add("Data", label, "ok" if not bad else "bad", f"{len(grp) - len(bad)} of {len(grp)} working." + (" Failing: " + "; ".join(bad) if bad else ""))
    counts = {r["sport"]: r["n"] for r in store.q("SELECT sport, COUNT(*) AS n FROM games WHERE status = 'final' GROUP BY sport")}
    rated = [f"{s.upper()} {counts.get(s, 0)}" for s in cfg["model"]["elo"]]
    need = cfg["model"].get("min_history", {})
    thin = [s for s, n in need.items() if counts.get(s, 0) < n]
    add("Data", "Finished games stored", "warn" if thin else "ok" if counts else "idle",
        ", ".join(rated) + (f". Too few for ratings in {', '.join(x.upper() for x in thin)}: the updater loads more history by itself, or run the backfill task." if thin else "."))
    stale = store.q("SELECT COUNT(*) AS n FROM games WHERE status IN ('scheduled','in_progress','delayed','suspended') "
                    "AND start_utc < ? AND start_utc > ?", (iso(now - timedelta(hours=8)), iso(now - timedelta(days=3))))[0]["n"]
    add("Data", "Final scores", "warn" if stale else "ok",
        f"{stale} games that started over 8 hours ago still show no result. Scores are refreshed every few minutes while games are on; "
        "if this stays, check the Game feeds row." if stale else "Every game that started more than 8 hours ago has a result.")
    gc = cfg.get("goalies") or {}
    if gc.get("enabled", True):
        nhl = store.q("SELECT * FROM games WHERE sport = 'nhl' AND status IN ('scheduled', 'delayed') AND start_utc > ? AND start_utc < ?",
                      (iso(now - timedelta(hours=1)), iso(now + timedelta(hours=30))))
        if nhl:
            page = sure = guessed = 0
            sample = None
            for g in nhl:
                entry, hg, ag, _day = goalies_mod.lookup(store, g, cfg)
                value, _why = goalies_mod.assess(hg, ag, entry, gc, "x") if (hg or ag) else (None, None)
                if value and value["home_goalie"] and value["away_goalie"]:
                    if "projected" in (value["home_status"], value["away_status"]):
                        guessed += 1
                    else:
                        page += 1
                        sure += value["home_status"] == value["away_status"] == "confirmed"
                        sample = sample or (f"{goalies_mod.team_abbr(g['home'])} {value['home_goalie']} ({value['home_status']}) vs "
                                            f"{goalies_mod.team_abbr(g['away'])} {value['away_goalie']} ({value['away_status']})")
            last = _snap(store, "goalies_last", {}) or {}
            errs = [d["error"] for d in (last.get("days") or {}).values() if not d.get("ok")] + ([last["stats"]["error"]] if (last.get("stats") or {}).get("error") else [])
            when = f" Last read {_ago(now, last['at'])}." if last.get("at") else " Not read yet."
            add("Data", "Starting goalies", "warn" if errs or not page else "ok",
                f"{page} of {len(nhl)} NHL games in the next day have both starting goalies from the page ({sure} confirmed)."
                + (f" {guessed} more only have a guess from the NHL's start counts." if guessed else "")
                + (f" For example {sample}." if sample else "") + when
                + (f" Problem: {errs[0]}. The NHL's own start counts are used where the page failed (a lower-trust guess)." if errs else ""))
    bf = {k.split(":")[1]: v for k, v in sources.items() if k.startswith("backfill:") and k.split(":")[1] in live}
    complete = _snap(store, "backfill_complete", None)
    badbf = [f"{k.upper()}: {v['detail']}" for k, v in bf.items() if not v["ok"]]
    okbf = [f"{k.upper()}: {v['detail']}" for k, v in bf.items() if v["ok"]]
    if complete:
        add("Data", "History load", "ok" if not badbf else "bad",
            f"Complete as of {_ago(now, complete['at'])} ({complete['days']} days)." + (" Problems: " + "; ".join(badbf)[:400] if badbf else ""))
    elif bf or _snap(store, "backfill_done", []):
        if badbf:
            add("Data", "History load", "bad", ("Problems: " + "; ".join(badbf) + (". Fine: " + "; ".join(okbf) if okbf else ""))[:500])
        else:
            add("Data", "History load", "warn", "In progress. " + ("; ".join(okbf)[:400] or f"{len(_snap(store, 'backfill_done', []))} chunks loaded") + ". It continues on every update.")
    else:
        add("Data", "History load", "idle", "Not started. It starts by itself on the next update, or run the backfill task.")
    clv = [r["clv"] for r in store.q("SELECT g.clv FROM grades g JOIN picks p ON p.id = g.pick_id "
                                       "JOIN closing_checks c ON c.game_id = p.game_id WHERE g.grade IN ('W', 'L') AND g.clv IS NOT NULL")]
    if clv:
        avg, beat, flat = 100 * sum(clv) / len(clv), sum(1 for c in clv if c > 0), sum(1 for c in clv if c == 0)
        sign = "+" if avg >= 0 else "\u2212"
        add("Data", "Closing line value", "info",
            f"{sign}{abs(avg):.2f} points on average over {len(clv)} graded plays; {beat} of {len(clv)} got a better price than the close"
            + (f", {flat} saw no price move" if flat else "") + ". It takes a few hundred plays to say whether the model has an edge.")
    else:
        add("Data", "Closing line value", "idle", "No graded plays with a captured closing price yet. The updater refreshes odds a few minutes before each start so the closing price is real.")
    lk = (_snap(store, "leans", {}) or {}).get("all")
    if lk:
        sign = lambda x: ("+" if x >= 0 else "\u2212") + f"{abs(x):.2f}"
        parts = [f"{lk['n']} analysed games with a result: the model's side won {lk['lean_won_pct']:.0f}% (flat 1 unit at the posted price: {lk['flat_roi']:+.1f}% ROI)."]
        if lk.get("clv_n"):
            parts.append(f"Over {lk['clv_n']} with a closing price the market moved {sign(lk['clv'])} points toward the model's side on average ({lk['clv_beat_pct']:.0f}% of games).")
        parts.append(f"Log loss: model {lk['ll_model']:.3f}, market {lk['ll_market']:.3f}, lower is better. Judge it over several hundred games, not dozens.")
        add("Data", "Model check, all analysed games", "info", " ".join(parts))
    lean_all = _snap(store, "leans", {}) or {}
    sides = {k: v for k, v in lean_all.items() if k != "all" and v.get("n", 0) >= 20 and v.get("home_bias") is not None}
    if sides:
        off = [k for k, v in sides.items() if v["n"] >= 50 and abs(v["home_bias"]) >= 1.5]
        txt = "; ".join(f"{k.upper()} {'+' if v['home_bias'] >= 0 else chr(8722)}{abs(v['home_bias']):.1f} points over {v['n']} games "
                        f"(home teams won {v['home_won_pct']:.0f}%, the bookmaker expected {v['home_market_pct']:.0f}%)" for k, v in sides.items())
        add("Data", "Home-side check", "warn" if off else "ok",
            f"How much more (+) or less (\u2212) the model likes the home team than the bookmaker does, on average: {txt}. It should be near zero. "
            + (f"{', '.join(k.upper() for k in off)} is off by 1.5 points or more, so its home advantage setting needs another look." if off
               else "Nothing is off by 1.5 points or more."))
    bt = _snap(store, "backtest", {})
    done = {k: v for k, v in bt.items() if v.get("games")}
    add("Data", "Rating check", "ok" if done else "idle",
        "; ".join(f"{k.upper()} {v['accuracy'] * 100:.1f}% of {v['games']} winners (naive log loss {v['baseline_log_loss']}, ours {v['log_loss']})" for k, v in done.items()) if done else "Not run yet. Run the backfill task.")

    called = n_called = 0
    for r in store.q("SELECT p.payload_json, g.winner FROM picks p JOIN games g ON g.id = p.game_id "
                     "WHERE g.kind = 'bout' AND g.status = 'final' AND g.winner IN ('home', 'away')"):
        side = json.loads(r["payload_json"]).get("lean_side")
        if side in ("home", "away"):
            n_called += 1
            called += side == r["winner"]
    if n_called:
        add("Data", "Fight predictions", "info", f"{called} of {n_called} winners called ({100 * called / n_called:.0f}%) from the official records alone. "
            "A coin gets about 50%. Judge it over a few hundred fights.")
    else:
        add("Data", "Fight predictions", "idle", "No fight with a prediction and a result yet. A card is posted 90 minutes before its first bout.")

    # --- system
    ledger = _snap(store, "ledger_check", {})
    add("System", "Ledger", "ok" if ledger.get("ok") else "bad" if ledger.get("ok") is False else "idle",
        "Clean." if ledger.get("ok") else "; ".join(ledger.get("problems", []))[:140] if ledger.get("ok") is False else "Not checked yet (runs daily).")
    n = store.q("SELECT (SELECT COUNT(*) FROM games) AS g, (SELECT COUNT(*) FROM picks) AS p")[0]
    add("System", "Database", "ok", f"Connected. {n['g']} games and {n['p']} picks stored.")
    add("System", "Pipeline version", "info", __version__)
    return {"version": __version__, "generated_utc": iso(now), "items": items}


def write(store, cfg, now, env):
    out = compute(store, cfg, now, env)
    store.x("INSERT INTO snapshots (key, json, updated_utc) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE SET "
            "json = excluded.json, updated_utc = excluded.updated_utc", ("integrations", json.dumps(out), iso(now)))
    return out
