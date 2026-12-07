# Methodology (version 0.4)

This is a transparent rating model, not a proven edge. Read the **Rating check** row on the site’s Status panel for how well it actually predicts winners, and judge the record by closing-line value over hundreds of graded plays.

## Timing
- Team games: the analysis posts at the first tick at or under 30 minutes before the scheduled start. A tick that runs after T-10 counts as `LATE`.
- MMA (UFC and Contender Series): every bout of a card posts together at the first tick at or under 90 minutes before the card’s first bout, which is taken as the event start (`LATE` after T-60).
- Once a game (or a card’s first bout) has started, nothing is posted. It is flagged missed and excluded from every record.
- GitHub’s own cron skips runs, so use the outside timer in `docs/RELIABLE_CLOCK.md`.

## Inputs (the facts packet)
Every input records its source and fetch time, or the reason it is missing.
- **Market:** the moneyline from ESPN (or the fallback odds source), with our own snapshots for line movement. No-vig probabilities use the proportional method.
- **Ratings:** Elo from final scores stored in the database (`backfill` loads them). Margin of victory counts; each sport has its own K and home advantage in `config.yaml`. A team needs 8 stored games before it is rated. A neutral-site game (a bowl, a title game, a neutral opener) has no home advantage. The home advantage is a rating-point setting per sport (NBA 35, NHL 22, NFL 25, MLB 25, college football 65). It was larger until 2026-12-04, when a ledger review showed the model rating home teams 3.9 points above the bookmaker; the Status row “Home-side check” now watches for that. Preseason and off-season games are ignored (ESPN season types 1 and 4): starters rest, so those scores would distort the ratings.
- **Rest and schedule:** calendar days off since each team’s last game (0 = back-to-back) and games in the last 7 days.
- **Recent form:** the last 5 results with scores and goal or point difference. “Last N” uses the games actually stored.
- **Injuries:** ESPN’s list, filtered to Out, Doubtful, Questionable and Day-To-Day. Long-term injured reserve is counted but not listed. The feed has no player value, so the size of an absence is **not measured**. ESPN publishes no injury report for college football or for fights, so those say the input is unavailable.
- **Starting goalies (hockey):** ESPN does not say who starts, so Daily Faceoff’s starting-goalies page is read for who is expected in goal and how sure that is, and the NHL’s own API gives each goalie’s games, starts, shots and save percentage. A goalie’s save percentage is pulled toward the league average (1,500 shots of average play are added) so a short run does not look elite or awful. Only the difference from each team’s usual goalie counts, because the team rating already contains its usual goalie: if the usual number one plays the change is about zero, if the backup plays that team is worse than its rating says. The difference is turned into goals per game (27.5 shots), weighted by how sure the label is (confirmed 1.0, likely 0.7, unconfirmed 0.4, only a guess from start counts 0.3), converted at 0.7 per goal and capped, and added to the rating before it is compared with the price. These numbers are starting points that have not been validated. If the page cannot be read the game says the goalies are unavailable.
- **Fights:** the two fighters’ official records from the feed. Each record is pulled toward an even split by 3 pseudo-fights, so a 2-0 fighter is not treated as unbeatable; the gap between the two smoothed win rates is scaled by 0.6 and the result never goes beyond 75%. Nothing else is used: not styles, reach, age, layoffs, weight cuts or the quality of the opposition. These three numbers (`model.mma` in `config.yaml`) are starting points that have not been validated; the Status row “Fight predictions” counts how often the pick won.

## Model
1. Rating probability for the home side from the Elo gap plus home advantage.
2. Small schedule nudges in logit points (`logit_weights`): days-off difference and back-to-backs.
3. Blend with the market: the model takes `anchor_shrink` (25%) of the gap between its rating and the no-vig market. The market already knows goalies, lineups and news; the rating only knows results.
4. Edge for each side = model probability minus no-vig market probability. The side with the larger edge is the candidate. For a fight the candidate is the predicted winner instead, and a fight with no betting line shows the records-only pick with no edge.

`python -m picks.cli backtest` (also run by `backfill`) replays every stored game in order, predicting each before learning from it, and reports accuracy, log loss and Brier score against a naive home-win-rate baseline. It checks the rating alone, not profit.

## Decision
PLAY needs all of: coverage at least 85% (so injuries must be present); edge at least 2.5%; edge not above 10% (larger is treated as a probable data error); positive expected value at the quoted price after the vig. Otherwise PASS, with the side it leaned toward and the numbers. Units scale with edge and coverage (1 to 3); confidence is edge and coverage scaled to 1 to 10. The page shows the units as the suggested risk ("Risk 2u"), the profit the bet would make at the posted price ("To win"), and after grading what was risked and the result in units. A unit is a standard bet size (many bettors use 1% of their bankroll); the number is information, not advice.

Expect mostly PASS. A rating built from scores will rarely disagree with a market by more than a few points, and it should not.

**Fights and college football are never bets for now.** Coverage is the share of the five inputs that are available: a fight has the market and the records at most (60%), college football has everything except injuries (80%), and 85% is needed. They are still analysed: each shows its pick or lean, the numbers behind it and, after the game, the final score.

## What it cannot see yet
Starting goalies (hockey), starting pitchers (baseball), quarterback and weather (football), lineup confirmations, travel distance, officials, player-level impact, injuries for college football, and for fighters everything except the official records. The text says so for each sport instead of guessing.

## Top picks
A PLAY with edge at least 4% and coverage at least 95% is marked Top Pick when posted, up to five per ET day. The mark is part of the locked pick.

## Reading a card in plain English
Take a lost hockey pick: the bookmaker priced Nashville at +120 and Ottawa at −142. Those prices add up to 104.1%, the extra 4.1% being the bookmaker’s built-in cut, so the chance behind +120 is 45.5 / 104.1 = 43.6%. Our team ratings gave Nashville 54.6% (a rating gap of −3 plus 35 points for playing at home). We trust the ratings 25% and the price the remainder, which gives 46.4%. The gap, 2.7 points, is the edge. At 46.4% the fair price is +116, and +120 pays a little more, so the bet is worth about +2.1% of the stake if our number is right. It is also right to expect it to lose 54 times in 100: over 100 such bets the typical swing is about 11 units either way, so wins and losses alone need thousands of bets to show a 2% edge. That is why the project tracks the model check and closing line value as well. The page shows all of this as an “In plain English” box on every card.

## Final scores
Every game that has started is refreshed from the scoreboard every few minutes until it is final; the page then shows both names and scores (a fight shows the winner and how it ended). A final score is shown for every game, not only for PLAY picks. Only PLAY picks are graded and counted.

## Grading
Graded at the posted price as W, L or V. Void: spread or total lands on the number; tie or draw on a moneyline; cancelled, no contest, withdrawal; postponed or suspended and not completed within 48 hours. Overtime and shootouts count. Inconsistent results become `PENDING_REVIEW` and are retried. Win % leaves out voids; profit is in units at the posted price; ROI is profit divided by the units risked on decided (won or lost) plays, and a void returns the stake. Closing-line value compares the posted price with the last pre-game odds snapshot.

## Records
Graded PLAY picks only: today (New York date of the scheduled start), since launch, per sport, top picks, and the current streak. PASS never counts.

## Checking the model
Wins and losses on a few dozen plays are mostly luck, so the Status panel also tracks measures that need fewer games.
1. **Closing-line value.** A few minutes before each analysed game starts, the updater refreshes the odds once more, so the last stored price is the closing price. For a play, the value is the closing implied probability of the side we picked minus the implied probability of the price we posted: positive means we got a better price than the close. It is shown only where the closing price was really captured.
2. **Model check, all analysed games.** Every analysed game with a result, passes included, is recorded once with the model's probability, the posted and closing no-vig prices and who won. The Status row shows how often the model's side won, the flat-stake (1 unit) ROI at the posted price, how far the market moved toward the model's side (percentage points), and the log loss of the model against the market (lower is better).
A model with a real edge shows closing-line value above zero and a lower log loss than the market over several hundred games. Until then, treat every pick as unproven.

## Integrity
Picks are insert-only in the database as a hash chain, exported daily to `data/ledger/*.ndjson`; `verify` checks the chain and the database against those files.
