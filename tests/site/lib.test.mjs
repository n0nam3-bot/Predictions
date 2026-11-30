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
