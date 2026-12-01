# HANDOFF: read this first, in every new chat

This file is the single source of truth for how the project works, what is broken, and what comes next. Any chat that changes the project must update it in the same zip (section 12). If this file and the code disagree, the code wins: fix this file.

| | |
|---|---|
| Repo | https://github.com/n0nam3-bot/Predictions (public, branch `main`) |
| Code version | 0.4.1 (`src/picks/__init__.py` and `SITE_VERSION` in `site/app.js`; keep them equal by hand, no test enforces it) |
| Doc verified | 2026-11-30 against commit `bf314bc` (v0.3.8 applied, then a ledger export) plus the v0.4.0 and v0.4.1 changes shipped in the zips |
| Live site URL | https://predictions-beta.vercel.app/ |
| Owner | GitHub user `n0nam3-bot`, works from a phone |

Evidence tags used below: **[verified]** observed in the repo, the committed ledger or the test run on 2026-11-23. **[inferred]** concluded from reading code, not observed. **[owner]** stated by the owner in chat.

## 0. The 60-second briefing

**What it is.** A free, self-updating site that posts pre-game analysis for MLB, NFL, college football (NCAAF), NBA, NHL, UFC and Dana White's Contender Series (DWCS) about 30 minutes before each team game and 90 minutes before the first bout of a card, grades every PLAY W, L or V (void), shows the final score of every game that has been played, and keeps a public record. No visitor ever clicks "run".

**How it runs.** GitHub Actions is the clock (`Pipeline` workflow). Turso (free SQLite over HTTPS) is the database. Vercel serves `site/` and a read-only API in `api/`. Every change ships as one zip uploaded to the repo from a phone; the `Inbox` workflow unzips it, runs the tests and commits it.

**Where it stands (owner's Status panel and records, 2026-11-26 to 2026-11-29).**
- The machine works [verified]: the updater runs every few minutes, picks post on time, the hash chain is intact ("Ledger clean"), ESPN game feeds work 5 of 5 and injury feeds 4 of 4, and the database holds 4,275 games and 158 picks.
- **It produces PLAYs and grades them [verified in the ledger through 2026-11-28]:** 188 picks, 15 PLAY, all 15 graded: 10 won, 5 lost, +7.37u on 29u risked (ROI +25.4%); 173 PASS. Stakes 1u to 3u; every profit figure matches its price and stake. That is a small sample: it says the machinery works, not that the model has an edge.
- **History is loaded [verified, Status]:** finished games NBA 478, NHL 624, NFL 163, MLB 2,478; History load "Complete (240 days)". The rating check shows real skill over a naive guess: NBA log loss 0.6412 against 0.6997 naive, NFL 0.5972 against 0.7294, NHL 0.6796 against 0.6983, MLB only 0.6898 against 0.6934. (That beats a coin, not the market.)
- **AI text works [verified]:** over all picks the ledger shows template 150, gemini 27, openrouter 11, so Gemini does answer now and then. The Status panel on 2026-11-26 showed Gemini failing with HTTP 429, Mistral with HTTP 402 (its free plan must be activated in Mistral's console) and OpenRouter carrying the load (its free allowance is 50 calls a day). v0.3.6 added model failover and fixed the "last 7 days" validator bug; v0.3.7 raised OpenRouter's budget to 50 and rests a provider for 6 h on HTTP 402. See P0-2.
- **v0.3.7 redesigns the page** at the owner's request ("more appealing and easier to read", with the suggested risk units shown): plays are cards with Risk, To win and Edge tiles; graded plays show what was risked next to the result; the record is three numbers (record, profit with units risked, ROI) with a short "How units work" note; Passed is folded when there are plays. See 4.10.
- **v0.3.8 makes the model testable:** a few minutes before each analysed game starts the updater refreshes its odds (closing price), and every analysed game with a result is recorded once with the model's probability, the posted and closing no-vig prices and who won (`lean_results`). Status shows "Closing line value" for plays and "Model check, all analysed games" (the model's side won %, flat-stake ROI, how far the market moved toward the model's side, log loss against the market). Closing-line value had read 0 for six of seven graded plays because no price was stored after posting.
- **v0.4.0 (this zip) answers the owner's 2026-11-29 requests** [owner]: (1) every game that has been played shows its final score on the page, on cards, rows and in the detail (a fight shows the winner and how it ended), refreshed within minutes by `refresh_live` instead of at the next 3-hourly schedule run; (2) college football (NCAAF) is added: all FBS games (`groups=80`), neutral sites handled, analysed but never a PLAY because ESPN has no college injury report (coverage tops out at 0.80); (3) UFC and DWCS cards: every bout gets a pick (the predicted winner and its win chance from the two fighters' official records, blended toward the line when one exists), all posted together at T-90 before the card's first bout (the config was T-95), with the result shown after each bout; fights are never bets (coverage tops out at 0.60); (4) Mistral: the HTTP 402 on the Status panel is the account (no plan on it yet), not an outdated model name. The Status row now says so with the steps, the model list is `mistral-small-latest` and `mistral-medium-latest` plus a discovery of what the key can call, and a 402 rests every Mistral model, not only the first. Everything new that depends on ESPN fields is **unproven on live data** (P1-8, P1-3): read the new Status rows after the first college Saturday and the next UFC card.
- DWCS has no card in the off-season [inferred from a third-party sample of ESPN's UFC feed: season 10 ran through at least week 7 on 2026-09-22]. The next cards should appear with the 2027 season (about June); they arrive in the UFC feed and are labelled by event name. The Odds API key is set and fills missing ESPN lines when a card comes due.
- **v0.4.1 answers the owner's 2026-11-30 feedback** [owner]: (1) "I don't know what most of this means or if it is calculating correctly": the written analysis, the AI prompt, the decision reasons and the page labels are rewritten in plain English; every card gets an "In plain English" box built from the stored numbers (so it also fixes cards locked before the change), a "How to read this page" glossary, plain section names (The price, The matchup, Rest form and injuries, Our number, What we cannot see), a "Data check" footer instead of "Coverage", and a warning chip ("Goalie not checked", "Pitcher not checked", "Injuries not checked"). The example that prompted it, a lost NHL play (Predators +120, model 46.4%, market 43.6%, edge 2.7%, 1 unit, confidence 3), was recomputed by hand: every number was right; a 46.4% chance loses 54 times in 100, so one loss means nothing, and the real weaknesses are the missing starting goalie and "coverage 100%" overstating how complete the data is [verified]. (2) The owner had already started Mistral's free plan, yet the Status row still said 402: Mistral is the second writer in line and is only called when Gemini fails, so its row kept showing an old failure and v0.4.0's hint wrongly told the owner to start the plan. v0.4.1 adds `Chain.probe` (a tiny check of any key whose provider has not answered for 12 hours, run by the tick after the picks), rests a 402 for 30 minutes instead of 6 hours, and shows a failing backup as "Check" (yellow) with when it last tried.

**First moves in a new chat.** Do section 1. Ask for the Status panel (Pipeline and Website version 0.4.1; the rows new in v0.4.0: Final scores, Fight odds, Fight predictions; the Mistral row, which should now say Working or give a fresh error) and what the owner sees for college football and the next UFC card. Then read the newest `data/ledger/*.ndjson`: PLAY picks, grades, `narrative_source`. Judge the model with the Model check row (several hundred games), not with the win-loss record: one 2% edge needs thousands of bets to show in wins and losses. Next task unless the owner picks one: verify v0.4.0 and v0.4.1 on live data (P1-3, P1-8), then roadmap R1.2 (real predictive inputs such as starting goalies) or R1.5 (validate and tune with the Model check).

## 1. Start-up protocol for Claude

1. Read this whole file.
2. `git clone https://github.com/n0nam3-bot/Predictions.git` in the sandbox. github.com is reachable from bash, while `web_fetch` often refuses GitHub URLs, so clone instead. Compare `git log -5` with the "Doc verified" commit above: anything newer is not reflected here.
3. Run `bash scripts/ci.sh`. Expect `ci ok`. If it fails at HEAD, report that first.
4. The only live data visible from the sandbox is `data/ledger/*.ndjson` (picks and grades, exported daily at about 03:35 New York time, so it lags by up to a day). Turso, Vercel, Actions logs and Issues are not reachable, and GitHub's REST API returned HTTP 403 (rate limit) from the sandbox on 2026-11-23. For live state ask the owner to paste the Status panel, the latest Pipeline run summary, or the newest `Inbox log` comment (section 10.7). Never ask for browser-console output.
5. Read sections 9 (lessons) and 10 (recipes) before editing anything.
6. Before the chat ends: update sections 5, 6, 7 and 12 of this file and ship it in the same zip as the code.

## 2. The owner's working constraints (treat as requirements)

- **Phone only.** No laptop, no browser console. Every manual step must be doable in a mobile browser and be given as exact taps and copy-paste text. All changes ship as ONE zip (section 10.1).
- **On-screen debugging.** Anything that needs diagnosing must show up in the Status panel, the Inbox log issue, or an Actions run summary.
- **$0, free tiers only.** No paid service, no card on file. Vercel Hobby is non-commercial: no ads, no monetization.
- **No Groq** as an LLM provider [owner]. GitHub Models is retired (July 2026).
- **Production-ready over prototype.** Prefer boring, tested, verifiable.
- **Public repo.** Never commit secrets or personal information. The inbox rejects zips that contain secret-looking strings.
- **Truthfulness first.** Numbers come from code, never from an LLM. An unavailable input is stated as unavailable. PASS when there is no edge is a feature: never tune thresholds just to manufacture PLAYs.
- Gambling-adjacent: keep the footer disclaimers ("Informational only, not betting advice. 21+. 1-800-GAMBLER.").

## 3. Requirements the owner stated, and where each stands

| # | Requirement [owner] | Status | Notes |
|---|---|---|---|
| R1 | Public repo that auto-pulls free data and shows analytics and predictions to every visitor, no click-to-run | Met | Actions, Turso, Vercel. The site polls `/api/latest` every 60 s. |
| R2 | The whole project costs $0 | Met, watch | Vercel Hobby (non-commercial), Turso free limits (unverified), Odds API 500 credits a month (key is set, never called yet). |
| R3 | Team-game analysis posted within 30 minutes of start | Met [verified] | 43 of 43 picks since v0.3.2 posted 29.5 to 29.7 minutes before start. None LATE. |
| R4 | MMA analysis posted 1h30m before the first bout [owner, 2026-11-29: predictions for all events, 90 minutes before the event start] | Met in v0.4.0, unproven live | `due_minutes: 90`: the whole card posts together at T-90 of its first bout (the event start), a pick for every bout from the official records (the line is blended in when one exists), the result after each bout. Never a PLAY. The 2026-11-21 card (v0.3.x) posted at T-94.7 with empty rows. |
| R5 | Highlight top-rated predictions | Met | Top Pick: edge at least 4%, coverage at least 95%, max 5 per ET day; gold badge on the card, listed first. |
| R6 | Daily win-loss-void record plus overall record since release | Met | Owner reports 5 won, 2 lost. The hero shows the day's line and the record, profit, units risked and ROI. |
| R7 | Sport filter, default all | Met | Tabs; last choice remembered in `localStorage`; deep link `#s=nba`. |
| R8 | Extremely accurate analysis that reflects the actual truth: styles, matchups, past faceoffs, streaks, injuries, schedules, travel and rest, anything else worth considering | **Partial** | Have: market, Elo ratings (need history), rest and back-to-back, last-5 form, injury lists without player impact. Missing: starting goalies and pitchers, quarterback status, lineups, travel, head-to-head, styles, weather, every fighter input. |
| R9 | Sports: MLB, NFL, NBA, NHL, UFC, DWCS (the owner added college football and "etc." on 2026-11-29) | Partial | NBA, NHL, NFL live. NCAAF added in v0.4.0, unproven live. MLB off-season. UFC cards get records-based picks (v0.4.0). DWCS: no card in the off-season; it arrives in the UFC feed by event name. Not added: college basketball, other promotions (R2.5, R2.6). |
| R10 | Analyst logic: no-vig edge, PASS when no edge | Met | Proportional de-vig; edge = model minus no-vig market. |
| R11 | Zip uploaded from a phone is unzipped into the right folders by an Action | Met | 9 zips applied, 2 failed (fixed by v0.3.2), 1 duplicate skipped. |
| R12 | Free LLM providers only | Met | Gemini works (14 of 400 calls on 2026-11-29), OpenRouter works (50 a day). Mistral: HTTP 402 means the account has no plan yet (its free "Experiment" plan needs a phone number), not an outdated model. Cloudflare not set up. |
| R13 | When games are over the page says the final score [owner, 2026-11-29] | Met in v0.4.0 | Both names and both scores on cards, rows and the detail (winner in bold); a fight shows the winner and how it ended; refreshed within about 8 minutes of the end. Status row "Final scores" warns when a game that started over 8 hours ago still has no result. |
| R14 | The cards must be readable by someone who does not know betting terms [owner, 2026-11-30] | Met in v0.4.1 | Plain-English wording and AI prompt for new picks; every card (old or new) gets an "In plain English" box, a glossary, plain labels and a warning chip for what is never checked. Locked picks keep their old text; the page adds the plain box above it. |

## 4. How everything works

### 4.1 The pieces

| Piece | Where | Role |
|---|---|---|
| `Pipeline` workflow | `.github/workflows/pipeline.yml` (hand-installed) | The clock. Cron plus manual tasks. |
| `Inbox` workflow | `.github/workflows/inbox.yml` (generated) | Applies zip uploads. |
| Python package `picks` | `src/picks/` | All logic. Python 3.12. Deps: requests, pyyaml, pytest. |
| Turso | external, free | System of record. Reached by plain HTTPS (`/v2/pipeline`), no driver. |
| Vercel | `vercel.json`, `site/`, `api/` | Static site and read-only serverless API (Hobby). |
| cron-job.org | the owner's account, see `docs/RELIABLE_CLOCK.md` | Dispatches `Pipeline` task `tick` on a timer because GitHub's own cron skips runs. Uses a fine-grained token limited to Actions on this repo. |
| ESPN public JSON | `site.api.espn.com` | Schedules, scores, moneylines, injuries, UFC events, college football (FBS). Unofficial. |
| The Odds API | optional `ODDS_API_KEY` | Fallback moneylines only for games ESPN has none for; at most once per sport per 20 min; stops at 85% of 500 credits a month. Fights are matched by (last name, first initial) in a 14-hour window; `dwcs` uses the same MMA list as `ufc`; `ncaaf` is `americanfootball_ncaaf`. |
| LLM chain | optional keys | Gemini, Mistral, Cloudflare Workers AI, OpenRouter, then the template. |

### 4.2 The runtime loop (`Pipeline`)

All tasks run `python -m picks.cli <task>` with `PYTHONPATH=src`, then write a summary to the run page. Every function takes the clock as an argument so `simulate_now` can replay any moment.

- **`tick`** (GitHub cron `2-59/5 * * * *` plus the external timer): heartbeat; housekeeping (run `schedule` if the last one is over 3 h old; remember to grade if the last grade is over 15 min old); find due items; for each, refresh that day's ESPN scoreboard and the injuries, fill missing moneylines from the Odds API, build the facts packet, model, decide, write the narrative, insert the locked pick; then `refresh_live` (refresh the scoreboard of every game that has started but is not final, one request per sport and day, a game at most every 8 minutes, so scores and results reach the page within minutes); then `capture_closing` (refresh the day's odds for games that already have a pick and start within 7 minutes, at most once per 2 minutes per game, and mark each in `closing_checks`); then grade if due; then `maybe_backfill` (up to 3 minutes, only while stored history is below `model.min_history`); then write the Status snapshot and rebuild the site snapshots.
- **`schedule`** (cron `7 */3 * * *`): upsert every feed sport's games for ET today minus 7 days to plus 2 days; refresh injuries.
- **`grade`** (cron `17,47 * * * *`): grade PLAY picks whose game is final; then `record_leans`: for every analysed team game that now has a result and a lean, store the model's probability, the posted and (if a closing check ran) closing no-vig prices, the posted price on the model's side and who won in `lean_results` (once per pick), and rebuild snapshot `leans`.
- **`ledger`** (cron `35 8 * * *`, 08:35 UTC, about 03:35 ET): export yesterday's and today's (ET) picks and grades to `data/ledger/YYYY-MM-DD.ndjson`, verify chain and files, store the result in snapshot `ledger_check`, and commit `ledger: daily export` as the repo owner.
- **`backfill`** (manual, `days` default 240; the tick also runs it for up to 3 minutes while stored history is below `model.min_history`): loads finished games in 30-day chunks, newest first, for each feed sport (config order: nfl, nba, nhl, mlb, ncaaf, ufc). Per chunk it tries one date-range request; if ESPN refuses it (HTTP 400, which it does for NFL, NBA and NHL) it asks one day at a time, four requests at once, and stays in that mode for the sport's remaining chunks. A chunk counts as loaded only when every day loaded; failed chunks are retried on the next run; a sport whose every day fails is skipped for the run so it cannot hold up the others. It stops after a 10-minute budget, remembers finished chunks (`backfill_done`), writes one Status note per sport (`backfill:<sport>`: chunks loaded, mode, first error), sets `backfill_complete` (with the list of sports it covered; a configured sport missing from that list starts the load again, so a sport added later loads by itself) only when nothing failed, then runs `backtest`.
- **`backtest`** (manual): walk-forward Elo check per sport (accuracy, log loss, Brier vs a naive home-rate baseline) into snapshot `backtest`. Shown as "Rating check".
- **`verify`**: hash chain plus database vs ledger files. **`audit`**: probes every free source from Actions and uploads the `audit-samples` artifact. **`setup-check`**: lists missing secrets and the age of the last tick. **`demo`**: rebuilds fictional demo JSON in the runner's temp dir (not committed).
- **Concurrency:** group `pipeline-<schedule | task | manual>`, `cancel-in-progress: false`, 15-minute timeout. See P1-7.

### 4.3 Timing (`src/picks/timing.py`, `config.yaml: timing`)

- Team game: DUE at or under T-30 minutes, LATE under T-10, MISSED once the scheduled start has passed. Candidate window: status scheduled or delayed, start between now minus 30 min and now plus 4 h.
- MMA: the whole card is judged by its first bout (the event start). DUE at or under T-90 (v0.4.0; it was T-95), LATE under T-60; every bout of the card is published in the same tick. Candidate window: events with a bout starting between now minus 12 h and now plus 6 h.
- Once the start has passed nothing is posted; the game is flagged `missed = 1` and excluded from every record.
- Observed [verified]: team picks post 29.5 to 29.7 min before start (ticks run far more often than every 5 minutes at game times); the UFC card posted 94.7 min before the first bout under the old T-95 setting. `timing.publish_target` reads the lead time from `config.yaml`, so the page and the pipeline agree (the old T-90 vs T-95 mismatch, P2-7, is gone).

### 4.4 The facts packet and coverage (`facts.py`)

Each game gets five inputs. Every one carries `value`, `source`, `fetched_at`, or a `reason` it is missing.

| Input | Weight | Source and rule |
|---|---|---|
| market | 0.35 | ESPN moneyline (or Odds API). No-vig by the proportional method. Opening line = first stored snapshot. |
| ratings | 0.25 | Teams: Elo from stored final scores; needs `min_rated_games` (8) stored games for BOTH teams; a neutral-site game (ESPN `neutralSite`, stored in `games.neutral`) has no home edge. Fights: the two fighters' official records, both must parse (4.5). |
| schedule_rest | 0.10 | Days off (0 = played yesterday), games in the last 7 days. Needs earlier stored games for both teams. |
| recent_form | 0.10 | Last 5 stored results with scores and goal or point difference. |
| injuries | 0.20 | ESPN list filtered to Out, Doubtful, Questionable, Day-To-Day (top 6 per team). Long-term injured reserve is counted, not listed. No player value, so the size of an absence is not measured. |

`coverage` = sum of the weights of available inputs. **Fights:** ratings = the two official records; rest and form are unavailable ("fighter data ... is not connected yet") and so are injuries, so coverage tops out at 0.60 and a fight can never be a PLAY. **College football:** ESPN publishes no college injury report (`injuries: false` in config, and the injuries input says so), so coverage tops out at 0.80 and a college game is never a PLAY until an injury source exists or the owner lowers the bar for it (section 11).

**Ignored games.** Events whose ESPN season type is 1 (preseason) or 4 (off-season), or whose season slug says so, are dropped when a scoreboard is parsed: no row, no pick, no rating input (starters rest, so their scores would distort the ratings). Events with no season information are kept. Decided in v0.3.5; the owner may veto.

### 4.5 Model (`ratings.py`, `model.py`)

1. Elo from every stored final, all teams start at 1500, rebuilt each run (no season-to-season reversion). Per-sport K and home advantage in `config.yaml` (NBA 20/70, NHL 8/35, NFL 20/48, MLB 6/25). Margin-of-victory multiplier `(1 + ln(1 + margin)) * 2.2 / (0.001 * winnerEloDiff + 2.2)`.
2. Schedule nudges in logit points: days-off difference (clamped to +/-3) times 0.02; back-to-back 0.05.
3. Blend with the market: `p = sigmoid(logit(market) + 0.25 * (ratingLogit - logit(market)))`. If ratings are unavailable, the model equals the market and the edge is exactly 0.
4. **College football** uses the same Elo (K 20, home advantage 65), with the home edge removed at neutral sites (bowls, title games, neutral openers). **Fights** (`fighters.py`, config `model.mma`): each record gets `prior_fights` (3) pseudo-fights, half won and half lost, so a short record is not over-read; a fighter's strength is the log-odds of that smoothed win rate; the records' win chance is `sigmoid(logit_scale (0.6) x strength gap)`, never beyond `max_prob` (0.75). With a line the usual market blend applies (step 3, with the records' win chance as the rating); without one the records stand alone and the pick is shown with no edge. The values 3, 0.6 and 0.75 are **unvalidated starting points**: the Status row "Fight predictions" counts how often the pick won. A record shows results, not opposition quality, styles, reach, age, layoffs or weight cuts.

### 4.6 Decision (`decide.py`)

The candidate is the side with the larger edge (model minus no-vig market). PASS reasons are checked in this order: no market or model; coverage under 0.85; edge above 0.10 (treated as a data error); edge under 0.025; expected value at the quoted price not positive. Otherwise PLAY with `units = clamp(round(edge / 0.02 * coverage), 1, 3)` and `confidence = clamp(round(10 * coverage * min(edge / 0.08, 1)), 1, 10)`. Top Pick: PLAY with edge at least 0.04 and coverage at least 0.95, at most 5 per ET day, decided at publish and locked. Every non-PLAY decision carries a `reason_code` (`no_market`, `coverage`, `cap`, `edge`, `price`) next to its plain-English `reason`; code that needs to know why must use the code, not the text. **Fights:** the candidate is the predicted winner (higher model probability), not the value side; a fight with records but no line returns PASS with that side as the lean, no edge and no odds. **Moneyline picks only**; spread and total grading exists in `grading.py` but nothing generates those picks.

### 4.7 Grading and records (`grading.py`, `records.py`)

W, L or V. Void: cancelled, no contest, withdrawn, replaced; tie or draw on a moneyline; postponed, suspended or delayed and not completed within 48 h. A final without a score or winner becomes `PENDING_REVIEW` and is retried. Profit is in units at the posted price; closing-line value compares the posted price with the last odds snapshot at or before the start. A graded pick cannot change (database trigger). Records count PLAY picks only: today (ET date of the scheduled start), overall, per sport, top picks, 30-day history, current streak. Win % excludes voids. Every bucket also reports closing-line value (`clv` average in percentage points, `clv_n`, `clv_beat`; only games with a closing check count) and `risked` (units staked on won or lost plays; a void returns the stake) and `roi` (profit divided by risked, in percent). PASS never counts.

### 4.8 Analysis text (`narrative.py`, `llm.py`, `validator.py`)

A template always writes the five sections (market, matchup, context, projection, risk) plus a three-line thesis from the packet. If any provider key is set, the chain is asked to reword it, in config order: gemini, mistral, cloudflare, openrouter. Inside a provider the chain tries its models in order (`models:` in `config.yaml`; Gemini: `gemini-flash-latest`, `gemini-flash-lite-latest`, then any Flash model Google's model list says the key can call, cached 12 hours in snapshot `llm_models`; Mistral: `mistral-small-latest`, `mistral-medium-latest`, then any chat `-latest` alias the key's `/v1/models` list shows, small before medium before the rest, cached the same way).

- **Cooldown.** A model that fails is skipped for a while, remembered between runs in snapshot `llm_cooldown`: 60 s for 429 and 503 (longer if Google says "retry in Ns"), 120 s for timeouts, doubling on repeated failures up to 6 h; 24 h for 404 (retired model); 6 h for HTTP 400; a bad key (401, 403) stops the provider for the call and rests the model for an hour; HTTP 402 (the account needs a plan, which is what Mistral answers until its free plan is activated) rests it for 30 minutes (v0.4.1; it was 6 hours: the owner can fix it any minute and a refused call is free), and since v0.4.0 a 401, 402 or 403 rests **every model of that provider**, not only the one that failed (before, each model cost one wasted call per 6 h). The Status row says what a 402 or a refused key means; it is never about the model name (a missing model answers 404). A success clears the cooldown.
- **Time cap.** One pick waits at most `llm.max_seconds` (45) for AI text; each HTTP call is limited to 25 s. Then the template is used.
- **Run budget (v0.4.0).** One run (a tick) spends at most `llm.tick_seconds` (420) waiting for AI text in total; after that every remaining pick uses the template, so a Saturday with dozens of college games cannot run into the workflow's 15-minute limit.
- **Provider check (v0.4.1).** `Chain.probe()` runs from the tick after the picks are published. For each provider that has a key, did not answer successfully in the last 12 hours and is not resting, it makes one tiny call ("reply with {ok: true}"), counts it against the daily budget and records the result like a normal call. Without it a fallback's Status row shows its last real call, which can be days old (Mistral is second in line behind Gemini and was never called while Gemini worked). The Status row now says when the last try was and shows a failing backup as "Check"; the first writer in line failing is still "Failing".
- **Budget.** `quota` counts successful calls per provider per UTC day; a provider is skipped past 85% of its `daily_cap`.
- **Validator.** It rejects any number or name not in the packet and any claim about an unavailable input; the packet therefore carries `window_days: 7` so "last 7 days" is data. A validation failure is retried up to 2 more times with the same chain; a provider error falls through to the next model or provider.
- `narrative_source` (the provider that wrote the text, or `template`) and `validator_problems` are stored with the pick. Status shows "Working" with the model that last answered and "Cooling down" for models resting. A provider can be Working while a given pick still uses the template if its text failed the validator.

### 4.9 Integrity

Picks are insert-only (database triggers). Each row's SHA-256 covers 21 columns plus the previous hash. The daily NDJSON export in git lets anyone re-verify. Checked offline on 2026-11-23 [verified]: 112 picks, one unbroken chain from genesis, no forks, no duplicate games.

### 4.10 Site and API

- `site/` (vanilla JS, no build; `lib.js` holds the pure helpers, tested in Node): a hero with the day in words ("6 plays today", "3 won, 1 lost, 1 to settle, 3 passed, +3.33u") and the record in three tiles (Record with win %, Profit with units risked, ROI) for the selected sport, plus a collapsed "How units work" note; sport pills; date control (previous, next, Today, date picker). **Plays are cards**: sport, time, Top pick badge, the pick and its price, then Risk (suggested units 1 to 3 with a three-bar meter), To win (profit at the posted price, computed in `lib.js` with the same formula as `market.profit_units`) and Edge; after grading the tiles read Risked, Result (+1.23u, -3.00u, Void) and Edge, and a WON, LOST or VOID pill appears. Under the tiles: win chance (our model against the market) and Confidence n of 10. Tap a card for the full analysis. Other groups sit in one card per group: Passed (folded when there are plays, open when there are none), "without odds or enough data" (folded), Waiting for analysis, Not analysed. Folds remember whether the visitor opened them across the 30-second refreshes. Status panel; banner when offline or when the last tick is over 30 minutes old. Polls every 60 s. Deep links `#d=YYYY-MM-DD&s=nba`. `?demo=1` loads fictional `site/demo/latest.json` (regenerate with `python -m picks.cli demo`). Design tokens (spacing, type scale, one accent plus green, red and gold) are at the top of `site/styles.css`; light and dark follow the phone.
- **Final scores and fights (v0.4.0).** Every game that has started shows its result: play cards get a score box (FINAL or LIVE, both full names and scores, the winner in bold); rows get a line "Final: Chicago Bulls 112, New York Knicks 105" and the detail starts with it; PASS rows add a check or a cross for the lean (information only: the W-L-V record still counts PLAY picks only). Fights get one section per card ("predictions only, no bets"; grouped by event name, because the snapshot has no event id): each row shows the weight class, the pick with its win chance, the two records and, once over, the winner and how it ended ("KO/TKO, round 2, 3:21"). `site/lib.js` holds the pure helpers `result`, `resultText`, `leanHit` and `chance` (Node tests). NCAAF has its own tab.
- **Plain English (v0.4.1).** `lib.js` `plainSummary` and `gradeSentences` turn the stored numbers (`odds`, `model_prob`, `market_prob`, `edge`, `units`, `confidence`, `reason`, the grade and the closing odds) into 3 to 5 short sentences, shown first in every card's detail; `chipText` gives the warning chip (NHL, MLB, NCAAF) and `NOT_CHECKED` the sentence for every sport. The glossary replaces the old "How units work" box. The written analysis (`narrative.template`, `PERSONA`, the rewrite instruction) avoids "Elo", "no-vig", "moneyline", "coverage" and "pseudo"; `tests/test_narrative_llm.py` checks that. `packet["data_check"]` (available and total kinds of data) feeds the "We had 5 of the 5 kinds of data" line. The thesis bullets are no longer shown on the page (the plain box says the same); they stay in the ledger.
- `api/` (Vercel functions, read-only token, GET and HEAD only): `/api/latest` (snapshot: games from now minus 26 h to now plus 36 h, records, health, top picks), `/api/record`, `/api/day?date=YYYY-MM-DD` (one ET day, today minus 400 to plus 14), `/api/game?id=`, `/api/health` (deployed commit, database ok, snapshot age). CDN cache: 20 s plus 300 s stale-while-revalidate, one hour for days older than 2. Rows carry `method`, `neutral`, `weight_class` and `rounds` since v0.4.0; `selectGames` retries with the older column list while a database has not yet been given `neutral` and `meta_json` (the pipeline adds them on its next run, which can be a few minutes after a deploy).
- Vercel builds only when `site/`, `api/`, `vercel.json` or `package.json` changed.

### 4.11 The inbox (zip) system

Triggers on a push by the repo owner that touches `inbox/*.zip` or a root `*.zip`; also manual (`zip`, `revert_sha`). `scripts/apply_inbox.py` (stdlib only, embedded in `inbox.yml`):
- Allowlist: dirs `site api src db tests docs scripts fixtures`; root files `config.yaml vercel.json package.json package-lock.json requirements.txt README.md .gitignore`; `inbox.manifest.json` (`version`, `notes`, `delete[]`, `move{}`); `.github/workflows/*.yml`. Anything else rejects the WHOLE zip. Also rejected: path escapes, symlinks, encrypted entries, `.env*`, secret-looking content, more than 2000 files, over 10 MB a file or 100 MB total.
- Workflow files are applied only if the `INBOX_PAT` secret exists; otherwise they are quarantined to `inbox/needs-manual/<zip>/...`.
- Same sha256 as an applied zip: skipped. Otherwise apply, run `bash scripts/ci.sh`; on failure the tree is restored, the zip moves to `inbox/failed/`, and the tail of the test output goes to the `Inbox log` issue. On success: commit `inbox: apply <zip> (N files)` as the repo owner (Vercel Hobby blocks other authors), update `inbox/applied.json`, push, and if `SITE_URL` is set wait up to 10 minutes for `/api/health` to report the new commit.

### 4.12 Database (`db/schema.sql`, idempotent, statements split by `-- split`)

`games`, `odds_snapshots`, `facts`, `picks` (insert-only, hash chain), `grades`, `snapshots` (key/json), `quota`, `heartbeat`, `closing_checks` (game_id, checked_utc: a closing refresh ran), `lean_results` (one row per analysed game with a result: model and market probabilities, posted price, who won), `inbox_log` (unused). Snapshot keys: `latest`, `record`, `health`, `sources`, `injuries:<sport>`, `integrations` (Status), `ledger_check`, `backtest`, `backfill_done`, `backfill_complete`, `llm_status`, `llm_cooldown`, `llm_models`, `leans` (summary of `lean_results`: all and per sport), `oddsapi_last:<sport>`. Quota keys: `llm:<provider>:<UTC date>`, `oddsapi:<YYYY-MM>`. Heartbeat kinds: tick, schedule, grade, backfill (last 300 kept). `games.method` holds a finished bout's result text, `games.neutral` marks a neutral site and `games.meta_json` holds a bout's weight class and rounds. `store.migrate` runs on every CLI call and then `store.ensure_columns` adds the columns in `NEW_COLUMNS` (v0.4.0: `games.neutral`, `games.meta_json`) to a database that predates them (`PRAGMA table_info`, tolerant of "duplicate column"); add any future column to both `db/schema.sql` and `NEW_COLUMNS`. There is no general migration framework (P2-6).

### 4.13 Configuration (`config.yaml`, change by zip, no code edits)

Current values: timezone America/New_York; timing team 30/10, mma 90/60; thresholds `play_min_edge` 0.025, `play_min_coverage` 0.85, `edge_error_cap` 0.10, `top_min_edge` 0.04, `top_min_coverage` 0.95, `top_per_day` 5, `max_units` 3; model `anchor_shrink` 0.25, `min_rated_games` 8, `min_history` nfl 100 / nba 150 / nhl 150 / ncaaf 200, Elo `ncaaf` K 20 and home 65, `mma` `prior_fights` 3, `logit_scale` 0.6, `max_prob` 0.75, `logit_weights` rest 0.02 and back-to-back 0.05; LLM `max_seconds` 45, `tick_seconds` 420, daily caps of successful calls gemini 400, mistral 300, cloudflare 100, openrouter 50; Gemini `models` `gemini-flash-latest` and `gemini-flash-lite-latest` with `discover: true`; Mistral `models` `mistral-small-latest` and `mistral-medium-latest` with `discover: true`. A sport entry may carry `groups` (ESPN scoreboard group; NCAAF 80) and `injuries: false`.

### 4.14 Secrets and variables (names only, never values)

- GitHub Actions secrets: `TURSO_URL`, `TURSO_WRITE_TOKEN` (required); `INBOX_PAT` (fine-grained, this repo, Contents and Workflows read/write; probably unset [inferred]); `GEMINI_API_KEY` (set, failing before v0.3.6); `MISTRAL_API_KEY` and `OPENROUTER_API_KEY` (set by the owner after v0.3.5, Status "Waiting"); `ODDS_API_KEY` (set; 5 upcoming games had no ESPN odds on 11-24 and it fills them when due); `CLOUDFLARE_AI` (`ACCOUNT_ID:API_TOKEN`, not set up). Variable: `SITE_URL`.
- Vercel environment: `TURSO_URL`, `TURSO_READ_TOKEN` (read-only token).
- The external timer has its own token (Actions read and write on this repo only).

### 4.15 File map

```
.github/workflows/pipeline.yml   the clock (hand-installed)
.github/workflows/inbox.yml      generated: scripts/inbox.yml.tmpl + scripts/apply_inbox.py
api/                             Vercel read-only functions (_lib/db.js, http.js, shape.js; latest, record, day, game, health)
config.yaml                      every tunable number
data/ledger/YYYY-MM-DD.ndjson    daily audit export (bot-written, never zipped)
db/schema.sql                    schema
docs/                            DATA_SOURCES, METHODOLOGY, RELIABLE_CLOCK, RUNBOOK, SETUP_PHONE, HANDOFF (this file)
fixtures/                        synthetic ESPN samples used by tests
inbox/                           applied.json, failed/, needs-manual/ (bot-written)
scripts/                         apply_inbox, build_inbox_yml, inbox.yml.tmpl, make_zip, setup_check, source_audit, ci.sh,
                                 preview_site.py + preview_dom.js (render the page to PNG without a browser)
site/                            index.html, app.js, lib.js (pure helpers), styles.css, demo/latest.json (fictional)
src/picks/                       cli, pipeline, store, ledger, timing, facts, ratings, fighters, model, decide, market,
                                 grading, records, narrative, llm, validator, status, backtest, demo, config,
                                 sources/espn.py, sources/oddsapi.py
tests/                           19 pytest files (229 tests), tests/api and tests/site *.test.mjs (32 Node tests), fake_turso.py
vercel.json, package.json        deploy config (package.json version 0.1.0 is stale, P2-1)
```

## 5. Current state (evidence as of 2026-11-26)

- **Code:** v0.4.0 (zip delivered 2026-11-29). v0.3.8 was applied at commit `1fd8a6c` (the deployed commit on the owner's 2026-11-29 Status panel), v0.3.7 at `fc62339`, v0.3.6 at `4ae64a3`, v0.3.5 at `2672006`. `scripts/ci.sh` passes: 229 pytest and 32 Node tests [verified]. v0.4.1 (zip delivered 2026-11-30) adds the provider check and the plain-English layer. The committed `inbox.yml` is byte-identical to the generator's output [verified at v0.3.5]. The live `pipeline.yml` is the v0.3 version; the copies in `inbox/needs-manual/` are obsolete [verified].
- **Status panel 2026-11-29 [owner-pasted, v0.3.8]:** Updater working (last ran 0 min ago, last pick 3 h ago). ESPN odds working (22 of 23 upcoming games have a moneyline); The Odds API waiting (key set; 1 upcoming game had no ESPN odds). AI text: Gemini working (14 of 400 calls, `gemini-flash-lite-latest`), **Mistral failing: `mistral-small-latest: HTTP 402: You need a subscription to access this API`**, Cloudflare not set up, OpenRouter working (0 of 50 today, last success 36 h ago, `openrouter/free`); analysis text comes from Gemini. Game feeds 5 of 5, injury feeds 4 of 4. Finished games NBA 497, NHL 654, NFL 168, MLB 2,478 (no UFC line: fights are not rated). History load complete (240 days). Closing line value waiting (no graded play with a captured closing price yet). Rating check: NBA 66.0% of 353 winners (log loss 0.6412 vs 0.6997 naive), NHL 56.9% of 489 (0.6796 vs 0.6983), NFL 71.0% of 31 (0.5972 vs 0.7294), MLB 54.0% of 2,353 (0.6898 vs 0.6934). Ledger clean. Database 4,346 games and 206 picks. Pipeline and website 0.3.8, deployed commit `1fd8a6c`. The owner's requests that day: Mistral "probably outdated"; college football, UFC and DWCS missing; combat predictions 90 minutes before the event start; final scores on finished games.
- **ESPN UFC feed shape [inferred from a third-party scraper's sample of the feed, 2026-11-29]:** a Contender Series card ("Dana White's Contender Series: Season 10, Week 7", 2026-09-22 23:00Z) is listed in the UFC league feed, with each fighter's record (for example 8-0-0), the weight class, the scheduled rounds and, for finished bouts, the winner, the ending round and the clock; odds were null until published. v0.4.0's parser reads these fields and every other new field defensively (a missing one only removes that detail). College football `groups=80` comes from developer documentation, not from this repo's runs.
- **Inbox history [verified]:** applied v0.1, v0.1.1-vercel-fix, v0.2.0 to v0.2.3, v0.3.2, v0.3.3, v0.3.4, and the docs zip that added this file (2026-11-24 03:37Z). Failed v0.3.0 and v0.3.1 (lesson 1). One duplicate skipped.
- **Status panel before v0.3.5 [verified, the owner's copy]:** Updater working, last ran 0 min ago; last pick 64 min ago. ESPN odds working (8 of 8 upcoming games had a moneyline). The Odds API: key set, never called. Gemini failing (HTTP 503); Mistral, Cloudflare and OpenRouter not set up. Game feeds 5 of 5, injury feeds 4 of 4. **Finished games stored: NBA 104, NHL 96, NFL 27, MLB 2,457. History load failing: HTTP 400 on the NFL range URL `.../football/nfl/scoreboard?dates=20260328-20260426&limit=1000`, and NBA the same.** Rating check: MLB 53.9% of 2,332 winners, log loss 0.6902 against 0.6933 naive (a results-only rating barely beats the home-win rate, so it is not a market-beating signal). Ledger clean. Database: 3,221 games and 130 picks. Pipeline and website 0.3.4, deployed commit `eb3cd5b`.
- **Status panel after v0.3.6 [verified, the owner's copy, 2026-11-26]:** Updater working, last pick 2 h ago. ESPN odds working (3 of 3 upcoming games had a moneyline); The Odds API waiting (key set, not needed so far). AI text: Gemini failing (HTTP 429 quota exceeded; "It switches models by itself"), Mistral failing (HTTP 402 subscription needed), Cloudflare not set up, OpenRouter working (34 of 40 calls today, last success 2 h ago); analysis text comes from OpenRouter. Game feeds 5 of 5, injury feeds 4 of 4. Finished games NBA 478, NHL 624, NFL 163, MLB 2,478. History load complete (240 days). Rating check: NBA 66.0% of 353 winners (log loss 0.6412 vs 0.6997 naive), NHL 56.9% of 489 (0.6796 vs 0.6983), NFL 71.0% of 31 (0.5972 vs 0.7294), MLB 54.0% of 2,353 (0.6898 vs 0.6934). Ledger clean. Database 4,275 games and 158 picks. Pipeline and website 0.3.6, deployed commit `4ae64a3`.
- **Ledger through 2026-11-27 [verified]:** 164 picks (8 PLAY, 156 PASS); grades W 5, L 2. Plays: Chicago Bulls +151 (2u, won +3.02u), Carolina Hurricanes -115 (1u, +0.87u), St. Louis Blues +114 (1u, -1u), New York Knicks -180 (3u, +1.67u), Minnesota Timberwolves +114 (2u, +2.28u), Memphis Grizzlies -269 (3u, +1.12u), Minnesota Wild -148 (2u, -2u), Nashville Predators -102 (2u, pending). Edges 2.7% to 6.7%, coverage 1.00 on all. Text sources over all picks: template 150, openrouter 11, gemini 3 (so Gemini does succeed sometimes). The profits differ because stakes differ (1 to 3 units) and profit also depends on the price; the old page showed the stake before grading but not after, which prompted the v0.3.7 page.
- **Closing-line value before v0.3.8 [verified]:** `clv` was 0 for six of seven graded plays (0.0106 for the seventh) because the only odds snapshots were taken at posting, about 30 minutes before the start. Fixed in v0.3.8; plays graded before it have no closing check and are ignored by the CLV figures.
- **Lean coverage in the ledger [verified, 2026-11-28]:** 91 of 176 team picks have a lean (`lean_side`). The earlier 85 were posted while ratings were missing, so the model equalled the market and had no lean; they cannot be judged. From the history load on, every team pick has one, about 20 a day.
- **Owner's report after v0.3.5 [owner-reported]:** all Status checks good except Gemini failing. ESPN odds "Check": 20 of 25 upcoming games have a moneyline. The Odds API "Waiting": key set, 5 upcoming games have no ESPN odds and are filled from it when they come due. Mistral and OpenRouter keys added, both "Waiting".
- **First pick after v0.3.5 [verified from the ledger]:** NBA, 2026-11-25T02:30:31Z, PASS, coverage 1.00 (market, ratings, rest, form and injuries all available), model 70.7% home, edge +0.12% ("under the 2.5% minimum"). Its text is `template` with `validator_problems: ["number not in the data: 7"]`: a provider answered and the validator rejected the reply because of the "last 7 days" sentence (fixed in v0.3.6). Only one post-v0.3.5 pick had been exported when this was checked.
- **Gemini errors in the ledger [verified]:** besides 404, 503 and timeouts, two picks on 2026-11-24 logged HTTP 429 "exceeded your current quota", so the free quota is also being hit (bursts of 4 picks in the same second, one model).
- **Picks 2026-11-17 to 2026-11-22 [verified from the ledger]:** 112 total: NHL 45, NBA 43, NFL 12, UFC 12 (one card on 11-21), MLB 0, DWCS 0. All PASS, all ON_TIME. 0 grades, 0 top picks.
  - 57 picks (11-17 to 11-20, old model, coverage 1.00): PASS because edge was under 2.5%. Edges ranged from -0.83% to +1.54%, median 0.12%.
  - 43 team picks since v0.3.2: PASS because coverage was 0.75 (39) or 0.55 (4); ratings unavailable; model equals market, edge exactly 0.
  - 12 UFC picks: coverage 0.00, no moneyline in the feed.
- **Proven in production [verified]:** ESPN scoreboards (one request per day), moneylines and injuries for NBA, NHL, NFL; ESPN date ranges for MLB; T-30 timing; hash-chain export; daily ledger commits; Vercel serving. **Refused by ESPN:** date ranges for NFL, NBA, NHL (HTTP 400). **Never observed:** DWCS, UFC odds, any grade, any PLAY, any top pick, a successful LLM call, a call to The Odds API.
- **Simulated, not live [verified in a sandbox]:** against a local stand-in that refuses ranges for NFL, NBA and NHL and sends occasional 503s, the v0.3.5 history load finished in seconds, retried the 503s, ignored preseason and summer-league games, and the next picks showed coverage 1.00 with non-zero edges. Before the load the same stand-in gave coverage 0.75, 0.75 and 0.55, exactly what production showed. Real ESPN may still differ.
- **Not visible from the sandbox (ask the owner when needed):** the live Status panel, Actions failures, the cron-job.org schedule.

## 6. Known issues

### P0: blockers

**P0-2. AI text depends on one provider's free allowance** [verified, Status; v0.3.6 and v0.3.7 shipped]
- State: OpenRouter works and carries all AI text; its free allowance is 50 requests a day (budget 85% of the cap: 42 from v0.3.7, it was 34). Once spent, the rest of the UTC day uses the template. Gemini answers HTTP 429 (free-tier quota, per model, and bursts of picks in the same second make it worse); Mistral answers HTTP 402 "You need a subscription to access this API"; Cloudflare is not set up. On 2026-11-29 the Status panel showed Gemini working again (14 of 400 calls, `gemini-flash-lite-latest`) and OpenRouter idle (0 of 50).
- History: Gemini returned 404 (`gemini-2.5-flash` retired), then 503, 429 and timeouts; a validator bug (the template's "last 7 days" sentence, rejected as "number not in the data: 7") made AI replies fail at random; both fixed in v0.3.6 with model lists, a persistent cooldown, discovery of the models a Gemini key can call, a 45 s cap per pick and successful-call budgets. Tests: `tests/test_llm_failover.py`, `tests/test_narrative_llm.py`.
- Owner steps that would add capacity at $0: Mistral: the owner started the free plan on 2026-11-30 [owner], so the 402 on the Status panel was an old failure that nothing had retried (see v0.4.1). If the row still shows a fresh 402 about an hour after deploying v0.4.1, check Admin, Subscription shows the plan as active, then make a new API key in the same workspace and replace the `MISTRAL_API_KEY` secret [inferred: keys can belong to a workspace without the plan]; The 402 is the account, not an outdated model name (a missing model would say 404); v0.4.0 says so on the Status row, lists `mistral-small-latest` and `mistral-medium-latest`, discovers what the key can call, and rests every Mistral model on a 402; optionally add a Cloudflare Workers AI key (`CLOUDFLARE_AI` = `ACCOUNT_ID:API_TOKEN`). Gemini's quota may be zero for the account's free tier on those models; the discovery list tries others.
- Possible code follow-ups: gap between calls to the same model to avoid 429 bursts; a Gemma fallback (separate quota, but no system instruction or JSON mode); retry a different model when text fails the validator (today the same model is retried).
- Confirm any time: ledger `narrative_source` and `validator_problems` per pick, and the Status "AI text" rows.

### P1: correctness and risk

**P1-3. Fight predictions are a baseline and unproven on live data** [verified code, inferred behaviour]
- v0.4.0 gives every bout a pick: the predicted winner and win chance from the two official records (`fighters.py`), blended toward a line when ESPN or The Odds API has one (fighter-name match in a 14-hour window). Coverage tops out at 0.60, so a fight is never a PLAY and never counts in a record. Records show results, not opposition quality; the numbers in `model.mma` are unvalidated, so judge the picks with the Status row "Fight predictions" over a few hundred fights. A real fighter source (UFCStats, after reading its terms, or ESPN athlete statistics) is R2.2. Unproven on live data: ESPN's `competitors[].records`, `type`, `format`, `status.result`, the athlete-style odds keys (`homeAthleteOdds`) and whether ESPN labels fighters home and away. Verify on the next card with the Status rows "Fight odds" and "Fight predictions" and the `audit` task (v0.4.0 probes the current card and last Saturday's card and reports how many bouts have both records, a weight class and result text; the `audit-samples` artifact keeps the raw JSON, which should become real fixtures, P2-3). The one card seen before v0.4.0 (2026-11-21, 12 bouts) posted empty rows with coverage 0.00.

**P1-4. PLAY handling is new on live data** [owner-reported 5-2, not yet in the committed ledger when checked]
- Grading, records, top picks, units and the Plays group now run live. Check the first ledger export with grades: `profit_units` against the price and stake, the new `risked` and `roi` in the records, and that `grades` match the ESPN finals. v0.3.7 adds `risked` to every record bucket; the page falls back gracefully when an older snapshot lacks it.

**P1-5. The model has no real edge source** [verified numbers, inferred conclusion]
- v0.3.x blends only 25% of a results-only Elo rating toward a market that already knows goalies, lineups and news. Under the old model, 57 full-coverage picks never reached the 2.5% edge. The Status "Rating check" (2026-11-26) shows real but modest skill over a naive guess: NBA log loss 0.6412 vs 0.6997, NFL 0.5972 vs 0.7294, NHL 0.6796 vs 0.6983, MLB 0.6898 vs 0.6934 (almost none). A market-implied probability usually scores better than a results-only rating, so edges stay small. Even with history loaded, PLAYs will be rare to nonexistent. That is by design, but it does not meet the owner's goal of accurate, highlighted picks. See R0.3 and Phase 1.

**P1-6. Stale data can look fresh** [inferred]
- `facts.build_packet` stamps `fetched_at` with the current time for market and injuries, but the values can be older: the injuries snapshot is only replaced when the feed returns data (a failed or empty fetch keeps the old list), and odds persist via `COALESCE(excluded.odds_json, games.odds_json)`. A pick can be priced on old odds or injuries while claiming full coverage. Fix: store each input's true timestamp, set max ages (for example odds under 15 minutes, injuries under 6 hours at publish), and treat older data as unavailable.

**P1-7. Overlapping writers can race** [inferred, never observed]
- The GitHub-cron tick and an external-timer tick fall in different concurrency groups, so two ticks can run at once. `ledger.insert_pick` reads the last hash and then inserts without a transaction, so two simultaneous picks for different games could fork the chain. Two grade runs could trip the `grades_final_is_final` trigger and fail the run. Offline check on 2026-11-23: no fork in 112 picks. Fix: one shared concurrency group for all database-writing tasks and/or an atomic insert.

**P1-8. College football is unproven on live data** [inferred]
- `groups=80` (every FBS game) comes from developer documentation of ESPN's API, not from this repo's runs; so do `competitions[].neutralSite` and the college event names. The first college Saturday after v0.4.0 shows it: Status "Game feeds" (ncaaf), the NCAAF tab, "Finished games stored" for NCAAF (the tick loads 240 days of history by itself because the `backfill_complete` note does not list the sport yet) and the Rating check. Run the `audit` task: v0.4.0 probes the college scoreboard with and without `groups=80` and reports the difference and how many games are at a neutral site. If ESPN lists only some games, try another `groups` value; if a neutral-site game shows a home edge, check the `neutral` column.

**P1-9. College football can never PLAY** [decision made in the build, owner may veto]
- ESPN has no college injury report, so the injuries input is unavailable and coverage tops out at 0.80, under the 0.85 needed. College games are analysed and show a lean and their final score, never a bet. Options (section 11): keep it; lower `play_min_coverage` for NCAAF only (a code change, and then every college PLAY is made without injury data); or find an injury source. Lesson 5 applies.

### P2: backlog

- P2-1 `package.json` says 0.1.0 while the code is 0.3.4; README says "v0.3". Keep version strings in one place.
- P2-2 `docs/DATA_SOURCES.md` still says every feed is unverified. ESPN scoreboards, moneylines and injuries for NBA, NHL, NFL are proven in production; UFC odds, college football and the fighter fields are not (v0.4.0 notes them as unverified).
- P2-3 `fixtures/` are synthetic ("Demo Fight Night"). Add sanitized real samples from the `audit-samples` artifact.
- P2-4 `inbox/failed/*.zip` (v0.3.0, v0.3.1) and `inbox/needs-manual/*` (v0.1 to v0.2.3 `pipeline.yml` copies) are obsolete. `inbox/` is outside the zip allowlist, so delete them by hand in the GitHub web UI.
- P2-5 Table `inbox_log` exists but no code uses it.
- P2-6 Schema changes: `store.ensure_columns` adds listed columns to an existing database (v0.4.0), but there is no general migration framework and nothing alters or drops existing columns.
- P2-8 A tick that runs a 3-minute backfill plus slow LLM calls can delay the next tick (same concurrency group) [inferred].
- P2-9 ESPN is unofficial and may change or block, with no second source for scores. Turso free-tier limits are not monitored beyond the Status panel.
- P2-10 `scripts/build_inbox_yml.py` ignores its arguments and always overwrites `.github/workflows/inbox.yml`, even with `--help`.

## 7. Roadmap

Order is a proposal unless marked [owner]; the owner decides priorities. Each item has a "done when".

### Phase 0: unblock the first real PLAY
- **R0.1 Get history loading and prove it.** Done in v0.3.5 and confirmed 2026-11-26: Status shows History load Complete (240 days), finished games NBA 478, NHL 624, NFL 163, and the owner reports PLAYs.
- **R0.2 Show backfill failures on-screen.** Shipped in v0.3.5: the Status "History load" lists each sport's chunks loaded, mode and first error; the Actions summary prints the same per-sport data.
- **R0.3 Shadow-grade every PASS lean.** Shipped in v0.3.8 as `lean_results` and the Status row "Model check, all analysed games" (never touches the official W-L-V). Next: show it on the page once there are a few hundred games, and add calibration buckets.
- **R0.4 Make AI text work** (P0-2). Shipped in v0.3.6: model failover with cooldown, discovery, 45 s cap, validator fix; the owner added Mistral and OpenRouter keys. Done when: ledger picks mostly show a provider as `narrative_source`. Possible follow-up: retry a different model when the text fails the validator (today the same model is retried).

### Phase 1: make picks meaningful [owner: "extremely accurate, reflecting actual truth"]
- R1.1 Freshness guards (P1-6) and one-writer concurrency (P1-7).
- R1.2 Real predictive inputs, each a new packet input with its own coverage weight and an honest "unavailable" path: NHL starting goalies (NHL web API), MLB probable pitchers (MLB Stats API, season returns around late March 2027), NFL quarterback status and weather (nflverse, NWS or Open-Meteo), NBA late scratches and rotation, confirmed lineups.
- R1.3 Travel and rest distance, head-to-head history ("past faceoffs") and streaks from stored games.
- R1.4 Injury impact by player role or value, not just names (needs a data source; ESPN's feed has none).
- R1.5 Validate before trusting (use the v0.3.8 Model check and Closing line value rows): calibration and closing-line value over hundreds of graded plays; only then retune `anchor_shrink`, thresholds and Elo parameters, and record the evidence in `docs/METHODOLOGY.md`.
- R1.6 Spread and total picks (grading already supports them; needs line capture and a model).
- R1.7 Closing-line capture. Shipped in v0.3.8 (`capture_closing`, `closing_checks`). Still to do: tune the 7-minute window if ESPN shows stale lines, and use the Odds API for games ESPN has no line for.

### Phase 2: MMA [owner: UFC and DWCS in scope]
- R2.1 Odds for bouts. v0.4.0 reads ESPN's athlete-style odds keys and falls back to The Odds API (`mma_mixed_martial_arts`, also for DWCS) with a fighter-name match. Done when: the Status row "Fight odds" shows lines for a real card.
- R2.2 A fighter data source and a better bout model (UFCStats: read its terms first; ESPN's athlete overview endpoints are another candidate): recent fights, layoff, finishing rates, reach, age, weight-class moves. Replace the records-only strength, then re-check `model.mma` with the "Fight predictions" row.
- R2.3 Shipped in v0.4.0: every bout gets a pick at T-90 of its card's first bout and a result afterwards (no empty rows).
- R2.4 College football: verify on live data (P1-8), settle the PLAY question (P1-9), then consider an injury source.
- R2.5 College basketball (NCAAB, `groups=50`): left out of v0.4.0 on purpose. Ratings would be thin until mid-December (4 to 7 games a team by late November, `min_rated_games` is 8), there is no season-to-season rating reset, and it adds about 100 picks a day (ledger size, tick time, AI budget). Add it with recipe 10.6 once college football is confirmed.
- R2.6 Other combat promotions (PFL, boxing): ESPN's league slugs are unknown here; probe with the `audit` task first, then add them to `sports` and `SPORT_KEYS`.
- R2.7 Plain-English follow-ups: show the owner's own questions as the guide (does the glossary answer them?), consider shortening the detail further, and decide whether NHL and MLB plays should be held back without a goalie or pitcher source (section 11, question 9).

### Phase 3: product and hygiene
- R3.1 Page readability. Shipped in v0.3.7: play cards with suggested risk, to win and result, the record in three numbers, the units explainer, Passed folded. Still open: a record history view, per-sport windows, an optional "my unit in dollars" setting kept in the browser (so a card can read "Risk 2u = $20, to win $13.33"), and an at-a-glance "Top picks" strip.
- R3.2 Failure alerts beyond the site banner (for example an issue opened when the last tick is over 60 minutes old).
- R3.3 Real captured fixtures and parser tests; clear the P2 backlog; schema migrations.
- R3.4 Season handling: MLB returns around late March 2027, NFL ends in February.

## 8. Decisions and who made them

- [owner] Public repo, $0, no click-to-run, phone-only workflow, zip uploads applied by an Action, Vercel and a free database floated, analyst logic = no-vig edge with PASS when there is no edge, no Groq.
- Chosen in the build: Vercel + Turso + GitHub Actions; Turso over plain HTTPS so Actions and Vercel need no extra packages.
- Picks are insert-only rows with a SHA-256 hash chain, exported daily to git. **The ledger format is frozen:** do not change `HASHED_COLUMNS`, `canonical` or `_norm` in `src/picks/ledger.py`; that would break `verify` for every existing row.
- A locked pick is never edited. If one is wrong, leave it and say so in the changelog; there is no override path by design.
- Numbers come from code only; an LLM may reword the template and the validator gates it.
- Moneyline picks only. PASS rows are stored (they show the analysis) but never count in a record.
- Nothing is posted after the scheduled start; such games are flagged missed and excluded.
- Day boundaries and "today" use America/New_York.
- Workflow files change only by manual paste unless `INBOX_PAT` is set.
- History loads one request per day (four at once) wherever ESPN refuses date ranges (v0.3.5).
- Preseason and off-season games are ignored: no row, no pick, no rating input (v0.3.5; the owner may veto).
- The model is judged on every analysed game, not only plays: closing price = the last stored odds snapshot at or before the start, valid only if a closing check ran; closing-line value is in no-vig percentage points for the model's side; log loss of the model against the posted no-vig market is the main scoring rule (v0.3.8).
- AI providers have model lists with a remembered cooldown; the daily budget counts successful calls only; one pick never waits more than 45 s for text (v0.3.6).
- The page shows the stake as "Risk 2u" with "To win" before grading and "Risked" with the result after, defines a unit as a standard bet size (many use 1% of a bankroll), and folds Passed when there are plays (v0.3.7; the owner asked for readable suggested risk units).
- A fight's pick is the predicted winner (higher model probability), never the value side; fights are predictions with no bet; every bout of a card is posted together at T-90 before the card's first bout, taken as the event start (v0.4.0; owner: "90 mins before the event start time").
- Neutral-site games have no home edge in the rating model (v0.4.0).
- College football is analysed (lean, final score) but not bet while its injuries are unavailable; college basketball is deferred (v0.4.0; the owner may veto either).
- Scores come from the same ESPN scoreboards: games that have started are refreshed at most every 8 minutes, grading runs every 15 minutes, and AI text gets at most 420 s per run (v0.4.0).
- Cards are written for someone who has never bet: plain words, short sentences, every term explained once in the glossary, and what the model does not check is stated on the card (v0.4.1; owner: "I don't know what most of this means").
- A failing backup AI writer is a warning, not a failure, and an account problem (HTTP 402) is retried every 30 minutes (v0.4.1).

## 9. Lessons learned (do not repeat)

1. **Tests must never read real repo data.** v0.3.0 and v0.3.1 failed the inbox tests because `test_cli_commands_against_sqlite` ran `verify` against the real `data/ledger/` (the build sandbox had none, so it passed there). Fixed in v0.3.2 with `PICKS_LEDGER_DIR` and temp dirs. Any test touching `data/`, `inbox/` or a database path must use `tmp_path`.
2. **Test in a copy of the real repo.** `make_zip.py` excludes `data/` and `inbox/`, so a sandbox build is not the real tree. Clone the repo and dry-run the zip (section 10.1) before handing it over.
3. **One path outside the allowlist rejects the whole zip.** For example a root `HANDOFF.md`; that is why this file lives in `docs/`. The same applies to anything that looks like a secret.
4. **Parsers written without live data are unproven.** `docs/DATA_SOURCES.md` was written when the build sandbox had no internet. Use the `audit` task and the committed ledger as ground truth, not fixtures.
5. **A threshold or weight change can silently remove every PLAY.** v0.3.2 added the ratings input (weight 0.25) and raised the coverage bar from 0.80 to 0.85; with no history loaded, coverage fell from 1.00 to 0.75. Before changing `coverage_weights`, `play_min_coverage` or an input requirement, check what production data can actually supply.
6. **GitHub's own cron is unreliable;** the external timer is required (`docs/RELIABLE_CLOCK.md`). It works: since v0.3.2, 43 of 43 team picks posted within 0.5 minutes of T-30.
7. **Never run `scripts/build_inbox_yml.py` casually, not even with `--help`:** it overwrites `inbox.yml`. Restore with `git checkout -- .github/workflows/inbox.yml` if that happens by accident.
8. **The owner cannot open a console:** every failure needs on-screen text (Status panel, Inbox log, run summary).
9. **Do not assume one league's endpoint behaviour holds for another.** ESPN's date-range scoreboard works for MLB but returns HTTP 400 for NFL, NBA and NHL; synthetic fixtures could not show that. After any new request shape, read the Status panel and the `audit` artifact league by league.
10. **A local stand-in server is the next best thing to live data.** `tests/test_espn_http.py` runs the real `requests` stack against a local server that refuses ranges and sends 503s the way production did. Extend it whenever production surprises you.
11. **Patching `time.sleep` on the shared `time` module recurses forever if the original is not captured first.** In tests use pytest's `monkeypatch`.
12. **A provider that is "Working" does not prove AI text is used.** The validator can still reject the text, and it did so systematically for the template's own "last 7 days" sentence. Check `narrative_source` and `validator_problems` in the ledger, not only the Status panel. Simulate the whole path (real chain, fake provider) before trusting it.
13. **Free-tier model names and limits change without notice:** Google retired `gemini-2.5-flash` (404), and the "latest" alias is often busy (503) or out of quota (429). Never rely on a single model; keep lists, cooldowns and discovery.
15. **A number can look fine and mean nothing.** Closing-line value read 0 because nothing captured a closing price, so "no movement" and "never measured" were indistinguishable. Before trusting a metric, check what it is built from; v0.3.8 records that a closing check ran.
14. **Look at the page before shipping it.** `python3 scripts/preview_site.py` renders the real `app.js` with the demo data to a phone-width PNG without a browser (it needs `pip install weasyprint pymupdf pillow numpy`). It caught a CSS class collision (`.v` for void results turned the new value text grey) and block elements inside `<button>`. It is WeasyPrint, not a browser: folds look open and nav icons are missing.
16. **A template sentence that contains an unavailable input's keyword must also say "unavailable".** The validator checks every sentence for the keywords of each unavailable input (rest, schedule, line, price, recent, form, injur...) and wants "unavailable", "not connected", "missing" or similar in the same sentence. "The market at the rest", "3 scheduled rounds" and "No betting line was found" would each have made every AI rewrite of a fight or a short-history game fail and fall back to the template. v0.4.0 words them differently and `tests/test_college_fights.py` runs `narrative.validate_all` on the fight template.
17. **HTTP 401, 402 and 403 are about the account or key, never the model name.** Mistral's 402 ("You need a subscription") was read as an outdated model. Rest the whole provider, say what to do on the Status row, and leave model names alone unless the error is a 404.
18. **ESPN college scoreboards list only featured games unless a group is passed** (`groups=80` for FBS, `groups=50` for Division I basketball) [developer documentation, not yet seen in this repo's runs]. Pass it in every request, ranges included.
19. **Check what the snapshot and the API really carry before grouping on it.** The page grouped fights by `event_id`, which neither the snapshot nor `/api/day` includes, so every bout became its own section. Group on `event_name`, and look at the rendered page (lesson 14).
20. **A new column needs a guarded ALTER, and every reader must survive its absence for a few minutes.** Vercel redeploys when the zip lands, but the database is only migrated on the pipeline's next run. `store.ensure_columns` adds the column; `api/_lib/shape.js` `selectGames` falls back to the old column list.
21. **`scripts/apply_inbox.py` deletes the zip it applies, even with `--no-git`.** In v0.4.0 the delivery zip kept vanishing from `/mnt/user-data/outputs/` after the dry-run, and `present_files` then reported it missing. Dry-run a copy and `cp` the original into the outputs folder afterwards (recipe 10.1, step 5).
22. **A fallback's Status row is stale by design unless something checks it.** The chain only calls a backup when the provider before it fails, so the row showed an old failure for days after the owner had fixed the account, and the hint told them to do what they had already done. `Chain.probe` checks idle providers. Ask what the owner has already done before telling them what to do.
23. **The validator's keywords match substrings.** "information" contains "form", "interest" contains "rest", "below" contains "elo", "priced" contains "price", "lineup" contains "line". A template or prompt sentence with one of those words while the matching input is unavailable is rejected unless it also says "unavailable". Run `narrative.validate_all` on any new template wording (`tests/test_college_fights.py` and `tests/test_narrative_llm.py` do).
24. **Explain the numbers, not just the verdict.** The owner could not tell whether a lost play meant the maths was wrong. A one-paragraph recomputation of the card (price, chance without the bookmaker's cut, our chance, edge, expected value, how often it loses) answered it. The page now does that on every card from the stored numbers, which also works on picks locked before the change.

## 10. Recipes

### 10.1 Ship a change (the only normal path)
1. Clone the real repo and edit there, never in a stale copy.
2. Change code and tests together. Bump `__version__` in `src/picks/__init__.py` and `SITE_VERSION` in `site/app.js` (equal). Update this file (sections 5 to 7 and 12).
3. `bash scripts/ci.sh` must print `ci ok` in the clone (pytest, `node --check` on the site and API JS, Node API tests).
4. Build a zip of only the changed files plus `inbox.manifest.json` (`{"version": "...", "notes": "...", "delete": [], "move": {}}`), using only allowlisted paths (section 4.11). Never include `data/`, `inbox/` or secrets. `python3 scripts/make_zip.py <name>.zip "<notes>"` zips the whole project; hand-built partial zips are fine.
5. Dry-run on a fresh clone: `python3 scripts/apply_inbox.py --repo <fresh clone> --no-git --zip <zip>`. It applies the zip and runs the same tests the workflow will. Expect `applied`. **Run it on a COPY of the zip: the script deletes the zip it applies, even with `--no-git`** (lesson 21). Build the zip in `/home/claude`, dry-run a copy, then `cp` the original into `/mnt/user-data/outputs/`, check it with `ls` and `present_files` it.
6. Give the owner phone steps: github.com, the repo, Add file, Upload files, choose the zip, Commit directly to `main`. The `Inbox` workflow runs and reports in the `Inbox log` issue; Vercel redeploys if `site/`, `api/`, `vercel.json` or `package.json` changed.
7. After the deploy, the Status panel's "Website version" and the updater version must match.

### 10.2 Change a workflow file
`.github/workflows/*.yml` arrives in `inbox/needs-manual/` unless `INBOX_PAT` is set. Manual paste: GitHub, open the file, pencil icon, paste, Commit. Or add `INBOX_PAT` (fine-grained token, this repo only, Contents and Workflows read/write) as an Actions secret so zips can update workflows. After editing `scripts/apply_inbox.py` or `scripts/inbox.yml.tmpl`, regenerate `inbox.yml` with `python3 scripts/build_inbox_yml.py` (no arguments) and install it the same manual way; the workflow prefers the repo's `scripts/apply_inbox.py` when it compiles, else the embedded copy.

### 10.3 A zip failed
Main is untouched and the zip is in `inbox/failed/`. Read the newest comment on the `Inbox log` issue (it prints the last test lines), or Actions, Inbox, the failed run, step "Apply zips". Reproduce with the dry-run in 10.1 on a clone of the real repo, fix, and upload a new zip.

### 10.4 Roll back
Actions, Inbox, Run workflow, paste the commit SHA into `revert_sha`.

### 10.5 Run a task or replay a moment
Actions, Pipeline, Run workflow, choose the task (`tick`, `schedule`, `grade`, `ledger`, `verify`, `backfill`, `backtest`, `audit`, `setup-check`, `demo`). `days` applies to `backfill`. `simulate_now` (UTC, for example `2026-11-15T23:55:00Z`) pretends it is that time.

### 10.6 Add a sport or data source
Add it to `config.yaml`: `sports` (`kind`, `espn: [sport, league]`, optional `groups` for a college scoreboard, `injuries: false` when ESPN has no injury report), `model.elo` (K and home advantage) and `model.min_history` (so the tick loads its history by itself); then `SPORT_KEYS` in `sources/oddsapi.py`, `SPORT_ORDER` in `pipeline.py`, `UNIT` in `ratings.py`, `UNKNOWN` in `narrative.py` and `SPORTS` in `site/app.js`. Add parser tests, run the `audit` task and record the result in `docs/DATA_SOURCES.md`. Check what coverage the sport can reach before expecting a PLAY (lesson 5). `tests/test_college_fights.py` shows the shape of the tests: request URL, parser, packet, a full card.

### 10.7 Read production state from a phone
- Site, Status panel (groups: Updates, Odds, AI text, Data, System, Website). The Data group holds the model's report card: Rating check, Closing line value, Model check.
- https://predictions-beta.vercel.app/api/health (deployed commit, database ok, snapshot age) and /api/latest.
- Actions, Pipeline, newest run, Summary (JSON result of the task).
- Issues, `Inbox log`.
- `data/ledger/*.ndjson` in the repo (picks and grades, one day behind).
- Settings, Secrets and variables, Actions (names only); the `setup-check` task lists what is missing.

### 10.8 Keep this file true
Never paste secrets. Do not copy this file into Claude Project knowledge: a copy goes stale, so always clone the repo and read `docs/HANDOFF.md` from it.

### 10.9 Test against ESPN behaviour without ESPN
The sandbox cannot reach espn.com. To reproduce a production behaviour, add it to the local server in `tests/test_espn_http.py` (it serves day and range requests, refuses ranges for NBA, labels preseason games and sends occasional 503s) or to the fake sources in `tests/test_backfill_fallback.py`, then run `bash scripts/ci.sh`.

### 10.10 Check that AI text is really used
Read `data/ledger/*.ndjson` (clone the repo): for each pick line, `json.loads(payload_json)["narrative_source"]` should be a provider name for most picks, and `validator_problems` should be empty. Then the Status panel: each AI provider row says Working (with the model), Waiting (key set, not yet called), Failing (with the error and any "Cooling down" models) or Not set up.

### 10.11 Look at the site design without a browser
`pip install --break-system-packages weasyprint pymupdf pillow numpy`, then `python3 scripts/preview_site.py [--dark] [--open] --out /tmp/pv` and open the PNG with the image viewer; crop tall images into screen-sized pieces with Pillow before looking. Edit `site/demo/latest.json` (or regenerate it with `python -m picks.cli demo`) to preview other data, such as a 5-2 record.

## 11. Open questions for the owner

1. How does the new page read on the phone (v0.3.7)? What would make a pick clearer still (bigger risk, dollars for a chosen unit, a Top picks strip, the Model check on the page)?
2. Mistral: you started the free plan; v0.4.1 checks it every 30 minutes by itself. Does the Mistral row now say Working? If it still shows a 402 an hour after deploying, make a new API key in the same workspace and replace the `MISTRAL_API_KEY` secret. Also add a Cloudflare key, so AI text does not depend on one provider?
3. Is `INBOX_PAT` set? Is the cron-job.org timer still active? (`setup-check` shows secrets and tick age.)
4. Fights: are records-only predictions (a baseline, never a bet) what you want for now, or should a fighter-stats source come first (R2.2)?
5. Preseason and off-season games are ignored (no pick, no rating input). Is that what you want?
6. Which phase should come first? (Proposed: R0.3 shadow grading, then R1.2 goalies.)
7. College football is analysed but never a PLAY (no college injury report, so coverage is 0.80 against the 0.85 needed). Keep it that way, or allow college PLAYs at 0.80?
8. Add college basketball (NCAAB) and other promotions (PFL, boxing)? NCAAB is deferred because ratings are thin until mid-December and it adds about 100 picks a day.
9. Hockey and baseball plays are made without the starting goalie or pitcher (the card now says so). Keep them as plays with the warning chip, or hold them back as analysis-only until a goalie or pitcher source exists (R1.2)?

## 12. Keeping this file alive, and the changelog

At the end of every session that changes anything: bump "Doc verified" (date and commit), refresh section 5, add or close issues in section 6, reorder the roadmap, and add a changelog row. Delete resolved issues from section 6 and record them below instead. Keep it short and true.

| Date | Version | What changed |
|---|---|---|
| 2026-11-15 | none | `inbox.yml` created by hand. |
| 2026-11-16 | v0.1, v0.1.1 | First full build (64 files): inbox, store, hash-chained ledger, timing, grading, records, validator, ESPN parsers, API, site, docs. v0.1.1 fixed the Vercel ignored-build step. |
| 2026-11-17 | v0.2.0 to v0.2.3 | Date picker and `/api/day`, Odds API fallback, day-by-day `backfill` task, external-timer doc, tick housekeeping (schedule every 3 h, grade every 40 min). |
| 2026-11-19 to 11-20 | v0.3.0, v0.3.1 | FAILED the inbox tests (lesson 1). Moved to `inbox/failed/`. |
| 2026-11-21 | v0.3.2 | Elo ratings from stored scores (`ratings.py`), value-side edge, sport-specific text, T-30 posting (was T-35), 240-day range backfill, rating check, thresholds: coverage 0.85 (was 0.80), top coverage 0.95 (was 0.90), `anchor_shrink` 0.25 (was 0.5); test isolation fix; Status panel. |
| 2026-11-21 | v0.3.3 | `vercel.json` ignored-build-step tweak. |
| 2026-11-22 | v0.3.4 | Gemini model alias, LLM error text, history auto-load when thin (`min_history`), `lean_side`, Status additions. |
| 2026-11-23 | docs only | Added this handoff file and a pointer in `README.md`. |
| 2026-11-23 | v0.3.5 | History now loads one day at a time (four at once) when ESPN refuses date ranges, which it does for NFL, NBA and NHL (found from the owner's Status panel: HTTP 400). Status "History load" shows per-sport progress and the first error. Preseason and off-season games are ignored. Shorter ESPN error text. 9 new tests including an HTTP-level one. Docs corrected (DATA_SOURCES, METHODOLOGY, SETUP_PHONE, RUNBOOK). Live site URL recorded. |
| 2026-11-25 | v0.3.6 | AI text: every provider can list several models and the chain switches by itself with a cooldown remembered between runs (60 s, doubling; a day for 404); Gemini's models are also discovered from Google's list (`gemini-flash-latest`, `gemini-flash-lite-latest` first); one pick waits at most 45 s; the daily budget counts successful calls; Status shows the working model and models cooling down. Fixed a validator bug: the template's "last 7 days" sentence was rejected because 7 was not data (`window_days` added to the packet). ESPN odds row is OK when The Odds API will fill the gaps. 15 new tests (model failover, cooldowns, discovery, the 7-day validator fix, the ESPN odds row). |
| 2026-11-26 | v0.3.7 | Page redesign for readability: play cards with Risk (suggested units with a meter), To win, Edge, win chance and confidence; after grading Risked next to the Result; hero with the day in words and the record as Record, Profit (units risked) and ROI; a "How units work" note; pill sport filter; Passed folded when there are plays and folds that survive refreshes; dark mode tuned. Records report `risked`. `site/lib.js` holds the payout maths with Node tests (`tests/site`). HTTP 402 rests a provider for 6 h; OpenRouter cap 50. `scripts/preview_site.py` renders the page to PNG without a browser. 2 new Python tests, 4 Node tests. |
| 2026-11-28 | v0.3.8 | Closing prices: a few minutes before each analysed game starts, the tick refreshes its odds and records a closing check (`closing_checks`), so closing-line value means something; CLV figures count only checked games. Model check: every analysed team game with a result is recorded once in `lean_results` (model probability, posted and closing no-vig prices, who won) and summarised in snapshot `leans`; Status shows "Closing line value" and "Model check, all analysed games". Two new tables. A failed odds refresh is never recorded as a closing check. 11 new tests. |

| 2026-11-29 | v0.4.0 | **Final scores:** `refresh_live` refreshes started-but-unfinished games every few minutes, grading runs every 15 minutes, the page shows both names and scores on cards, rows and the detail, and a fight's winner and how it ended; PASS leans get a check or a cross. **College football (NCAAF):** all FBS games (`groups=80`), neutral-site handling (`games.neutral`), no injury feed, never a PLAY. **Combat sports:** due at T-90 (was T-95; the page and the config now agree, P2-7 closed); a fight model from the official records (`fighters.py`, `model.mma`) gives every bout a pick; fighter-name matching for The Odds API; `dwcs` key; one section per card on the page; ESPN athlete-style odds keys and bout result text read. **Mistral:** the Status row explains a 402 (account, not model name), models `mistral-small-latest` and `mistral-medium-latest` plus discovery, a 401, 402 or 403 rests every model of the provider, `llm.tick_seconds` budget per run. **Database:** `store.ensure_columns` (guarded ALTER), `games.neutral`, `games.meta_json`; `/api/day` tolerates a database without them. New Status rows: Fight odds, Fight predictions, Final scores. The `audit` task now probes college scoreboards with and without `groups` and the current and last-Saturday UFC cards. Template wording: "remainder" instead of "rest" so AI rewrites validate. 44 new tests (220 Python, 27 Node). |
| 2026-11-30 | v0.4.1 | **Mistral:** `Chain.probe` checks any provider with a key that has not answered for 12 hours (the tick runs it after the picks), a 402 rests 30 minutes (was 6 h), the Status row says when the last try was and shows a failing backup as "Check"; the hint no longer tells the owner to start a plan they have already started. **Plain English:** new wording for the written analysis, the AI prompt, the decision reasons (with `reason_code`) and the signals; `packet["data_check"]`; page: "In plain English" box on every card (`plainSummary`, `gradeSentences`), glossary "How to read this page", plain labels (Suggested bets, No bet, Bet, Our edge, Explain this pick, The price, The matchup, Our number, What we cannot see), "Data check" footer, warning chip for NHL, MLB and NCAAF, confidence words. 9 new Python tests and 5 new Node tests (229 Python, 32 Node); tests that encoded the old wording were updated. |