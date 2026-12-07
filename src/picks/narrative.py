"""Plain-language analysis. The template writes only from the facts packet; an LLM may rewrite it,
but every sentence must pass validator.check_narrative or the template is used instead."""
import json

from . import validator

SECTIONS = ["market", "matchup", "context", "projection", "risk"]
PERSONA = ("You explain sports betting analysis to someone who has never bet before. Use plain, everyday English and short sentences. "
           "Say 'the bookmaker's price' instead of 'moneyline' or 'odds', 'chance' instead of 'probability', 'team rating' instead of 'Elo', "
           "and use the word 'edge' only with a short explanation (our chance minus the bookmaker's). Be honest and specific with numbers. "
           "Use ONLY facts present in the JSON you are given. Never invent a number, name, injury or trend. "
           "If an input is listed as unavailable, say it is unavailable, using the word 'unavailable' in that sentence. "
           "Say there is no bet when there is no edge.")


def pct(x):
    return f"{x * 100:.1f}%"


def signed(x, nd=1):
    return f"{'+' if x > 0 else '\u2212' if x < 0 else ''}{abs(x):.{nd}f}"


def _name(packet, side):
    return packet["game"]["home" if side == "home" else "away"]


UNKNOWN = {
    "nhl": "The starting goalie is unavailable to us for this game, and the goalie is the biggest swing factor in hockey.",
    "nba": "Late scratches and rotation changes are not captured, and they can swing an NBA game.",
    "nfl": "Quarterback news and weather are not factored in.",
    "mlb": "We do not know the starting pitchers, and they matter a great deal in baseball.",
    "ncaaf": "Injury reports, quarterback status, transfers and opt-outs are unavailable here, and college games can change quickly with that news.",
    "ufc": "Fighter styles, reach, age, layoffs, weight cuts and camp news are unavailable, and a record shows results, not who the opponents were.",
    "dwcs": "Fighter styles, reach, age, layoffs, weight cuts and camp news are unavailable, and a record shows results, not who the opponents were.",
}
# What the model never sees, per sport, in a few words. The page shows it on the card and the text repeats it.
NOT_CHECKED = {"nhl": "starting goalies", "mlb": "starting pitchers", "nba": "late scratches", "nfl": "quarterback news and weather",
               "ncaaf": "who is hurt or out", "ufc": "styles, reach, age, layoffs and weight cuts", "dwcs": "styles, reach, age, layoffs and weight cuts"}


def _data_line(packet):
    """How much information we had, and the one thing for this sport that we never check."""
    dc, sport = packet.get("data_check") or {}, packet["game"]["sport"]
    out = f"We had {dc['available']} of the {dc['total']} kinds of data we collect for this game." if dc else ""
    if sport == "nhl" and "goalies" in packet["inputs"]:
        if packet["inputs"]["goalies"]["value"] is None:
            out += " The starting goalies are unavailable for this game."
    elif NOT_CHECKED.get(sport):
        out += f" We do not check {NOT_CHECKED[sport]}."
    return out.strip()


def _days(n):
    return "back-to-back" if n == 0 else f"{n} day{'s' if n != 1 else ''} off"


def _context(packet, model):
    g, inputs = packet["game"], packet["inputs"]
    home, away = g["home"], g["away"]
    out = []
    gl = (inputs.get("goalies") or {}).get("value")
    if gl:
        def who(team, name, status, sv, starts):
            extra = f", {pct(sv)} saves over {starts} starts" if sv is not None and starts else ""
            return f"{team} {name or 'unknown'} ({status}{extra})"
        text = (f"Starting goalies: {who(home, gl['home_goalie'], gl['home_status'], gl['home_sv'], gl['home_starts'])} and "
                f"{who(away, gl['away_goalie'], gl['away_status'], gl['away_sv'], gl['away_starts'])}.")
        shift = (model or {}).get("goalie_shift")
        if shift:
            text += f" Compared with each team's usual goalie, this shifts the chance for {home} on ratings alone {'up' if shift > 0 else 'down'} by {abs(shift) * 100:.1f} points."
        out.append(text)
    sr = inputs["schedule_rest"]["value"]
    if sr:
        out.append(f"Rest: {home} {_days(sr['home_days_off'])}, {away} {_days(sr['away_days_off'])}. "
                   f"Games in the last 7 days including this one: {home} {sr['home_games_in_last_7_days']}, {away} {sr['away_games_in_last_7_days']}.")
    else:
        out.append(f"Rest and schedule are unavailable ({inputs['schedule_rest']['reason']}).")
    rf = inputs["recent_form"]["value"]
    unit = (inputs["ratings"]["value"] or {}).get("unit", "points")
    if rf:
        h, a = rf["home"], rf["away"]
        out.append(f"Recent form: {home} {h['w']}-{h['l']} over its last {h['games']} ({signed(h['diff'], 0)} {unit}); "
                   f"{away} {a['w']}-{a['l']} over its last {a['games']} ({signed(a['diff'], 0)} {unit}).")
    inj = inputs["injuries"]["value"]
    if inj:
        for side, name in (("home", home), ("away", away)):
            names = [f"{p['name']} ({p['status']})" for p in inj[side]]
            lt = inj[f"{side}_long_term"]
            if names:
                out.append(f"{name} out or doubtful: " + ", ".join(names) + (f", plus {lt} on long-term injured reserve (not listed)." if lt else "."))
            else:
                out.append(f"{name} has nobody listed out or doubtful" + (f" ({lt} on long-term injured reserve, not listed)." if lt else "."))
        out.append("The injury list shows who is out, not how important each player is, so we cannot measure how much these absences matter.")
    else:
        out.append(f"Injury data is unavailable ({inputs['injuries']['reason']}).")
    return " ".join(out)


def _bout_matchup(g, rat):
    home, away = g["home"], g["away"]
    return (f"Official records: {home} {rat['home_record']} ({rat['home_fights']} fights, {pct(rat['home_win_rate'])} won), "
            f"{away} {rat['away_record']} ({rat['away_fights']} fights, {pct(rat['away_win_rate'])} won). "
            f"To keep a short record from looking better than it is, we add {rat['prior_fights']} pretend fights, half won and half lost. "
            f"On the records alone, {home} has a {pct(rat['p_home'])} chance. A record shows results, not who the opponents were.")


def _bout_context(g):
    bits = [b for b in (g.get("weight_class"), f"{g['rounds']} rounds" if g.get("rounds") else None) if b]
    return ((", ".join(bits) + ". ") if bits else "") + "Recent fights, layoff, camp news and injuries are unavailable."


def template(packet, model, decision):
    g, inputs = packet["game"], packet["inputs"]
    home, away = g["home"], g["away"]
    mk, rat = inputs["market"]["value"], inputs["ratings"]["value"]
    bout = g["kind"] == "bout"
    sec = {}
    if mk:
        who = mk["book"] if mk.get("book") else "The bookmaker"
        line = (f"{who} has {home} at {mk['home_ml']:+.0f} and {away} at {mk['away_ml']:+.0f}. Once the bookmaker's built-in cut "
                f"({pct(mk['vig'])}) is taken out, those prices say {home} wins {pct(mk['no_vig_home'])} of the time and {away} {pct(mk['no_vig_away'])}.")
        op = mk.get("opening")
        if op and (op["home_ml"], op["away_ml"]) != (mk["home_ml"], mk["away_ml"]):
            line += f" The prices first showed at {op['home_ml']:+.0f} and {op['away_ml']:+.0f}."
        sec["market"] = line
    elif bout:
        sec["market"] = "The betting price is unavailable for this fight, so nothing can be compared."
    else:
        sec["market"] = "The betting price is unavailable for this game, so we have nothing to compare our number with."
    if rat and bout:
        sec["matchup"] = _bout_matchup(g, rat)
    elif rat:
        stronger = home if rat["home_elo"] >= rat["away_elo"] else away
        gap = f"{stronger} is rated stronger by {rat['elo_gap']} points." if rat["elo_gap"] else "The two teams are rated the same."
        place = (f"This game is at a neutral site, so neither team gets a home advantage, which gives {home} a {pct(rat['p_home'])} chance on ratings alone. "
                 if rat.get("neutral") else
                 f"Adding {rat['home_adv']} points for playing at home, that gives {home} a {pct(rat['p_home'])} chance on ratings alone. ")
        sec["matchup"] = (f"Our team ratings are built from past results. {home} is rated {rat['home_elo']} (from {rat['home_games']} games) and "
                          f"{away} {rat['away_elo']} (from {rat['away_games']} games). {gap} " + place +
                          f"Average winning margin per game: {home} {signed(rat['home_margin'], 2)} {rat['unit']} ({rat['home_record']}), "
                          f"{away} {signed(rat['away_margin'], 2)} ({rat['away_record']}).")
    elif bout:
        sec["matchup"] = ("Fighter statistics are not connected, so this fight has no matchup analysis beyond the price."
                          if mk else "Fighter statistics are not connected, so this fight has no matchup analysis.")
    else:
        sec["matchup"] = f"The team rating is unavailable: {inputs['ratings']['reason']}."
    sec["context"] = _context(packet, model) if not bout else _bout_context(g)
    if model and model.get("no_market") and decision.get("model_prob") is not None:
        sec["projection"] = (f"On the fighters' records alone, {home} has a {pct(model['p_home'])} chance and {away} {pct(model['p_away'])}. "
                             "With the betting price unavailable, we cannot measure an edge, so no bet is suggested.")
    elif model and decision.get("model_prob") is not None:
        sel = _name(packet, decision["selection"])
        if model["rated"]:
            head = (f"On ratings alone, {home} has a {pct(model['rating_home'])} chance. We trust the ratings {model['shrink'] * 100:.0f}% and the "
                    f"bookmaker's price the remainder, which gives {home} a {pct(model['p_home'])} chance. ")
        else:
            head = "The team rating is unavailable, so our number is simply the bookmaker's. "
        lead = f"Our pick is {sel}" if bout else f"The best price is on {sel}"
        sec["projection"] = (head + f"{lead}: we say {pct(decision['model_prob'])}, the price implies {pct(decision['market_prob'])}, "
                             f"an edge of {decision['edge'] * 100:.1f} points. At our number, {sel} should pay {decision['fair_odds']:+d}; "
                             f"the bookmaker pays {decision['odds']:+.0f}.")
    else:
        sec["projection"] = "No projection: we need a betting price to compare our number with."
    missing = [u["label"] for u in packet["unavailable"]]
    risk = UNKNOWN.get(g["sport"], "")
    if g["sport"] == "nhl" and (inputs.get("goalies") or {}).get("value"):
        risk = "Goalie news can change after we post, and a starter who is not confirmed may not play."
    if missing and not bout:
        risk += (" " if risk else "") + "Not available for this game: " + ", ".join(missing) + "."
    sec["risk"] = risk or "Late news can move the price after we post."
    noun = "fight" if bout else "game"
    code = decision.get("reason_code")
    if decision["verdict"] == "PLAY":
        sel = _name(packet, decision["selection"])
        headline = f"Our pick: {sel} to win at {decision['odds']:+.0f}"
        thesis = [f"We say {sel} wins {pct(decision['model_prob'])} of the time. The bookmaker's price implies {pct(decision['market_prob'])}. "
                  f"That {decision['edge'] * 100:.1f}-point gap is our edge.",
                  f"If our number is right, {sel} should pay {decision['fair_odds']:+d}. The bookmaker pays {decision['odds']:+.0f}, which is a better price.",
                  _data_line(packet)]
    elif bout and model and model.get("no_market") and decision.get("model_prob") is not None:
        lean = _name(packet, decision["selection"])
        headline = f"No bet. Our pick to win: {lean}"
        thesis = [f"Our pick is {lean}, with a {pct(decision['model_prob'])} chance, based only on the fighters' records.",
                  "The betting price is unavailable, so we cannot compare our number with it.",
                  "No bet is suggested for this fight."]
    else:
        headline = f"No bet on this {noun}"
        if decision.get("selection") and decision.get("edge") is not None:
            lean = _name(packet, decision["selection"])
            first = (f"We lean {lean}: we say {pct(decision['model_prob'])}, the bookmaker's price implies {pct(decision['market_prob'])}, "
                     f"a gap of {decision['edge'] * 100:.1f} points.")
        else:
            first = decision["reason"] or "We see no edge."
        no_model = decision.get("model_prob") is None
        second = UNKNOWN.get(g["sport"], "Not enough data to compare our number with the price.") if no_model else decision["reason"] or "We see no edge."
        thesis = [first, second, f"No bet is suggested for this {noun}. " + _data_line(packet)]
    return {**sec, "headline": headline, "thesis": thesis}


def signals(packet, model):
    """Up to three short facts that explain a row at a glance. 'Home' and 'Away' follow the 'Away at Home' row title."""
    inp = packet["inputs"]
    side = lambda is_home: "Home" if is_home else "Away"
    out = []
    gl = (inp.get("goalies") or {}).get("value")
    if gl and abs(gl["logit_adj"]) >= 0.05:
        out.append(f"Goalies: {gl['home_goalie'] or 'unknown'} vs {gl['away_goalie'] or 'unknown'}")
    rat = inp["ratings"]["value"]
    if rat and packet["game"]["kind"] == "bout":
        out.append(f"Records {rat['home_record']} vs {rat['away_record']}")
    elif rat and rat["elo_gap"] >= 40:
        out.append(f"{side(rat['home_elo'] >= rat['away_elo'])} team rated stronger by {rat['elo_gap']} points")
    sr = inp["schedule_rest"]["value"]
    if sr and sr["home_back_to_back"] != sr["away_back_to_back"]:
        out.append(f"{side(sr['home_back_to_back'])} team plays a second day in a row")
    inj = inp["injuries"]["value"]
    if inj:
        n_home, n_away = len(inj["home"]), len(inj["away"])
        if max(n_home, n_away):
            out.append(f"{side(n_home >= n_away)} team: {max(n_home, n_away)} out or doubtful")
    rf = inp["recent_form"]["value"]
    if rf and rf["home"]["games"] >= 3 and rf["away"]["games"] >= 3:
        hr, ar = rf["home"]["w"] / rf["home"]["games"], rf["away"]["w"] / rf["away"]["games"]
        if abs(hr - ar) >= 0.4:
            t = rf["home"] if hr > ar else rf["away"]
            out.append(f"{side(hr > ar)} team {t['w']}-{t['l']} in its last {t['games']}")
    return out[:3]


def validate_all(narr, packet, model, decision):
    text = "\n".join([narr[k] for k in SECTIONS] + list(narr["thesis"]))
    return validator.check_narrative(text, packet, {"model": model, "decision": decision})


def llm_prompt(packet, model, decision, base):
    schema = {k: "string" for k in SECTIONS}
    schema["thesis"] = ["string", "string", "string"]
    user = ("Rewrite the analysis below in plain, friendly language for a beginner. Keep every number exactly as given, add no facts and no "
            "new numbers, and keep each section to one to three short sentences.\n"
            "Return ONLY JSON with keys " + json.dumps(schema) + ".\n"
            "FACTS: " + json.dumps({"packet": packet, "model": model, "decision": decision}, default=str) + "\n"
            "DRAFT: " + json.dumps({k: base[k] for k in SECTIONS + ["thesis"]}))
    return PERSONA, user


def narrate(packet, model, decision, chain=None, retries=2):
    """Return (narrative, source, problems). Falls back to the template whenever the LLM text fails validation."""
    base = template(packet, model, decision)
    if chain is None:
        return base, "template", []
    system, user = llm_prompt(packet, model, decision, base)
    problems = []
    for _ in range(retries + 1):
        try:
            text, provider = chain.generate(system, user)
            data = json.loads(text[text.index("{"): text.rindex("}") + 1])
            cand = {**base, **{k: str(data[k]) for k in SECTIONS}, "thesis": [str(t) for t in data["thesis"]][:3]}
        except Exception as exc:                   # provider down, quota, bad JSON: use the template
            problems = [f"llm unavailable: {exc}"]
            break
        problems = validate_all(cand, packet, model, decision)
        if not problems and len(cand["thesis"]) == 3:
            return cand, provider, []
    return base, "template", problems
