import { createRequire } from 'node:module';
import test from 'node:test';
import assert from 'node:assert/strict';

const L = createRequire(import.meta.url)('../../site/lib.js');
const near = (a, b) => Math.abs(a - b) < 1e-9;

test('to win is the profit at the posted price, the same numbers as the Python profit_units', () => {
  assert.ok(near(L.toWin(-150, 2), 1.3333333333333333));   // risk 2 to win 1.33
  assert.ok(near(L.toWin(-110, 1), 0.9090909090909091));
  assert.ok(near(L.toWin(130, 1), 1.3));
  assert.ok(near(L.toWin(+150, 2), 3));
  assert.ok(near(L.toWin(-243, 3), 1.2345679012345678));   // the demo's Summit Ravens play
});

test('to win says nothing rather than guess when the price or stake is missing', () => {
  assert.equal(L.toWin(null, 1), null);
  assert.equal(L.toWin(undefined, 1), null);
  assert.equal(L.toWin(0, 1), null);
  assert.equal(L.toWin('abc', 1), null);
  assert.equal(L.toWin(-110, 'x'), null);
});

test('the risk meter fills 1 to 3 bars and never more', () => {
  assert.deepEqual([1, 2, 3, 4, 0, null, 'x'].map(L.meter), [1, 2, 3, 3, 0, 0, 0]);
});

test('units print without noise', () => {
  assert.equal(L.plain(2), '2');
  assert.equal(L.plain(1.5), '1.5');
  assert.equal(L.plain(11.254), '11.25');
  assert.equal(L.signed(1.3333), '+1.33u');
  assert.equal(L.signed(-2), '\u22122.00u');
  assert.equal(L.signed(0), '0.00u');
});

const team = { kind: 'team', status: 'final', home: 'Chicago Bulls', away: 'New York Knicks', home_score: 112, away_score: 105 };

test('a final team game reads winner first, with both full names and scores', () => {
  assert.equal(L.resultText(team), 'Final: Chicago Bulls 112, New York Knicks 105');
  assert.equal(L.resultText({ ...team, home_score: 99.0, away_score: 104.4 }), 'Final: New York Knicks 104, Chicago Bulls 99');
  const r = L.result(team);
  assert.deepEqual([r.state, r.winner, r.home.pts, r.away.pts], ['final', 'home', 112, 105]);
  assert.equal(L.resultText({ ...team, home_score: 3, away_score: 3 }), 'Final: Chicago Bulls 3, New York Knicks 3 (tie)');
});

test('a game in play says Live, and a game that has not started or has no score says nothing', () => {
  assert.equal(L.resultText({ ...team, status: 'in_progress', home_score: 50, away_score: 48 }), 'Live: Chicago Bulls 50, New York Knicks 48');
  assert.equal(L.resultText({ ...team, status: 'scheduled', home_score: null, away_score: null }), '');
  assert.equal(L.result({ ...team, home_score: null }), null);
  assert.equal(L.result(null), null);
  assert.equal(L.resultText({ ...team, status: 'postponed' }), '');
});

test('a finished fight names the winner and how it ended; draws and no contests are said plainly', () => {
  const bout = { kind: 'bout', status: 'final', home: 'Tomas Reyes-Hale', away: 'Ivo Brandt', winner: 'away', method: 'KO/TKO, round 2, 3:21' };
  assert.equal(L.resultText(bout), 'Final: Ivo Brandt won (KO/TKO, round 2, 3:21)');
  assert.equal(L.result(bout).loserName, 'Tomas Reyes-Hale');
  assert.equal(L.resultText({ ...bout, winner: 'home', method: '' }), 'Final: Tomas Reyes-Hale won');
  assert.equal(L.resultText({ ...bout, winner: 'draw', method: 'Draw - Majority' }), 'Final: draw (Draw - Majority)');
  assert.equal(L.resultText({ ...bout, winner: 'no_contest', method: null }), 'Final: no contest');
  assert.equal(L.resultText({ ...bout, status: 'in_progress', winner: null }), 'Live: fight in progress');
  assert.equal(L.resultText({ ...bout, status: 'scheduled', winner: null }), '');
});

test('the lean is marked right or wrong only once there is a winner', () => {
  const g = { status: 'final', winner: 'home', pick: { lean_side: 'home' } };
  assert.equal(L.leanHit(g), true);
  assert.equal(L.leanHit({ ...g, winner: 'away' }), false);
  assert.equal(L.leanHit({ ...g, winner: 'draw' }), null);
  assert.equal(L.leanHit({ ...g, status: 'in_progress' }), null);
  assert.equal(L.leanHit({ ...g, pick: { lean_side: null } }), null);
  assert.equal(L.leanHit({ status: 'final', winner: 'home', pick: null }), null);
});

test('win chance prints as a whole percent', () => {
  assert.equal(L.chance(0.583), '58%');
  assert.equal(L.chance(0.5), '50%');
  assert.equal(L.chance(null), '');
  assert.equal(L.chance(undefined), '');
  assert.equal(L.chance('x'), '');
});

const nash = {
  kind: 'team', sport: 'nhl', status: 'final', home: 'Nashville Predators', away: 'Ottawa Senators', home_score: 2, away_score: 3, winner: 'away',
  pick: { verdict: 'PLAY', selection_name: 'Nashville Predators', odds: 120, model_prob: 0.464, market_prob: 0.436, edge: 0.0272, units: 1, confidence: 3 },
  grade: { grade: 'L', profit_units: -1, closing_odds: 120 },
};

test('a suggested bet is explained in four plain sentences with no betting jargon', () => {
  const s = L.plainSummary(nash);
  assert.equal(s.length, 4);
  assert.match(s[0], /price on Nashville Predators is \+120.*43\.6% chance of winning/);
  assert.match(s[1], /46\.4%.*2\.7 points higher.*a little better than it should be/);
  assert.match(s[2], /small bet: 1 unit \(a unit is your normal bet size\)\. Confidence 3 of 10 \(low\).*loses about 54 times in 100/);
  assert.equal(s[3], 'We do not check starting goalies.');
  assert.doesNotMatch(s.join(' '), /Elo|no-vig|moneyline|coverage|vig\b/i);
});

test('the size of the suggested bet and the gap decide the words', () => {
  const big = { ...nash, sport: 'nba', pick: { ...nash.pick, odds: -243, model_prob: 0.749, market_prob: 0.682, edge: 0.067, units: 3, confidence: 8 } };
  const s = L.plainSummary(big);
  assert.match(s[0], /is \u2212243/);
  assert.match(s[1], /noticeably better/);
  assert.match(s[2], /bigger bet: 3 units.*\(high\)/);
  assert.match(s[3], /late scratches/);
  assert.match(L.plainSummary({ ...nash, pick: { ...nash.pick, units: 2, edge: 0.045 } })[2], /medium bet: 2 units/);
});

test('a pass says there is no bet and why; a fight says it is only a rough guide', () => {
  const pass = { kind: 'team', sport: 'nba', pick: { verdict: 'PASS', lean_name: 'Bulls', model_prob: 0.52, market_prob: 0.5, edge: 0.02, reason: 'Our edge is only 2.0%.' } };
  assert.deepEqual(L.plainSummary(pass), ['No bet. We lean Bulls: we think 52.0%, and the bookmaker\u2019s price implies 50.0%.', 'Our edge is only 2.0%.', 'We do not check late scratches.']);
  assert.deepEqual(L.plainSummary({ kind: 'team', sport: 'mlb', pick: { verdict: 'PASS', lean_name: null } }), ['No bet.', 'We do not check starting pitchers.']);
  const fight = { kind: 'bout', sport: 'ufc', pick: { verdict: 'PASS', lean_name: 'Ivo Brandt', model_prob: 0.639, market_prob: null } };
  const f = L.plainSummary(fight);
  assert.match(f[0], /Our pick is Ivo Brandt, with a 64% chance.*only from the two fighters.*rough guide/);
  assert.equal(f[f.length - 1], 'We do not suggest bets on fights.');
  assert.deepEqual(L.plainSummary({ kind: 'team', pick: null }), []);
});

test('after the game, a bet says what it made or lost and whether the price moved', () => {
  assert.deepEqual(L.gradeSentences(nash), ['Result: lost. This bet lost 1 unit.', 'The bookmaker\u2019s price at game time was +120, the same as when we posted.']);
  const won = { ...nash, grade: { grade: 'W', profit_units: 2.24, closing_odds: 110 } };
  assert.deepEqual(L.gradeSentences(won), ['Result: won. This bet made 2.24 units.', 'The price at game time was +110. We posted +120, which was the better price.']);
  assert.match(L.gradeSentences({ ...nash, grade: { grade: 'W', profit_units: 1, closing_odds: 135 } })[1], /better than the \+120 we posted/);
  assert.deepEqual(L.gradeSentences({ ...nash, grade: { grade: 'V', profit_units: 0 } }), ['Result: void (a tie, a push or a cancelled game), so the bet is returned.']);
  assert.deepEqual(L.gradeSentences({ ...nash, grade: null }), []);
});

test('hockey and baseball cards carry a warning chip; confidence has a word', () => {
  assert.equal(L.chipText('nhl'), 'Goalie not checked');
  assert.equal(L.chipText('mlb'), 'Pitcher not checked');
  assert.equal(L.chipText('ncaaf'), 'Injuries not checked');
  assert.equal(L.chipText('nba'), '');
  assert.deepEqual([1, 3, 4, 6, 7, 10].map(L.confidenceWord), ['low', 'low', 'medium', 'medium', 'high', 'high']);
  assert.equal(L.fmtOdds(-243), '\u2212243');
  assert.equal(L.fmtOdds(120.4), '+120');
});

test('a hockey card loses its warning once the starting goalies were read', () => {
  const withGoalies = { ...nash, pick: { ...nash.pick, inputs: { goalies: { available: true } } } };
  const without = { ...nash, pick: { ...nash.pick, inputs: { goalies: { available: false } } } };
  assert.equal(L.chipText('nhl', withGoalies.pick), '');
  assert.equal(L.chipText('nhl', without.pick), 'Goalie not checked');
  assert.equal(L.chipText('nhl', nash.pick), 'Goalie not checked');          // a pick made before goalies were read
  assert.equal(L.chipText('nhl'), 'Goalie not checked');
  assert.equal(L.chipText('mlb', withGoalies.pick), 'Pitcher not checked');  // only hockey has the goalie input
  const s = L.plainSummary(withGoalies);
  assert.equal(s[s.length - 1], 'We checked who is expected to start in goal, and counted it.');
  assert.doesNotMatch(s.join(' '), /We do not check starting goalies/);
  assert.equal(L.plainSummary(without).pop(), 'We do not check starting goalies.');
});
