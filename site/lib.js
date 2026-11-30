/* Small pure helpers for the page, kept apart so they can be tested in Node. */
(function (root) {
  'use strict';

  /* Profit on a winning bet of `units` at American odds. The same formula as market.profit_units in Python. */
  function toWin(odds, units) {
    const o = Number(odds), u = Number(units);
    if (odds == null || !isFinite(o) || o === 0 || !isFinite(u)) return null;
    return o > 0 ? (u * o) / 100 : (u * 100) / Math.abs(o);
  }

  /* How many of the 3 risk bars to fill for a suggested stake of `units`. */
  function meter(units) {
    const n = Math.round(Number(units));
    return isFinite(n) ? Math.max(0, Math.min(3, n)) : 0;
  }

  /* Units without trailing zeros: 2 -> "2", 1.5 -> "1.5", 11.25 -> "11.25". */
  function plain(u) { return String(Math.round(Number(u) * 100) / 100); }

  /* Signed units with two decimals: +1.33u, -2.00u (true minus sign). */
  function signed(u) {
    const x = Number(u) || 0;
    return (x > 0 ? '+' : x < 0 ? '\u2212' : '') + Math.abs(x).toFixed(2) + 'u';
  }

  /* ---- what happened in a game that has started ---- */
  const whole = (x) => Math.round(Number(x));

  /* The result of a game, or null before it starts (or when the feed has no score).
     Team game: { state: 'final'|'live', kind: 'team', away: {name, pts}, home: {name, pts}, winner: 'home'|'away'|null }
     Fight:     { state, kind: 'bout', winner, winnerName, loserName, outcome: 'won'|'draw'|'no_contest'|'live', method } */
  function result(g) {
    if (!g) return null;
    const fin = g.status === 'final', live = g.status === 'in_progress';
    if (!fin && !live) return null;
    const state = fin ? 'final' : 'live';
    if (g.kind === 'bout') {
      if (live) return { state: state, kind: 'bout', winner: null, winnerName: '', loserName: '', outcome: 'live', method: '' };
      const w = g.winner === 'home' || g.winner === 'away' ? g.winner : null;
      return { state: state, kind: 'bout', winner: w, winnerName: w ? (w === 'home' ? g.home : g.away) : '', loserName: w ? (w === 'home' ? g.away : g.home) : '',
        outcome: w ? 'won' : g.winner === 'no_contest' ? 'no_contest' : 'draw', method: g.method || '' };
    }
    if (g.home_score == null || g.away_score == null) return null;
    const h = whole(g.home_score), a = whole(g.away_score);
    return { state: state, kind: 'team', home: { name: g.home, pts: h }, away: { name: g.away, pts: a }, winner: h > a ? 'home' : a > h ? 'away' : null };
  }

  /* The same result as one sentence for lists: "Final: Chicago Bulls 112, New York Knicks 105". */
  function resultText(g) {
    const r = result(g);
    if (!r) return '';
    const head = r.state === 'live' ? 'Live' : 'Final';
    if (r.kind === 'bout') {
      if (r.state === 'live') return 'Live: fight in progress';
      const how = r.method ? ' (' + r.method + ')' : '';
      return r.outcome === 'won' ? head + ': ' + r.winnerName + ' won' + how : head + ': ' + (r.outcome === 'no_contest' ? 'no contest' : 'draw') + how;
    }
    const order = r.winner === 'away' ? [r.away, r.home] : [r.home, r.away];
    return head + ': ' + order[0].name + ' ' + order[0].pts + ', ' + order[1].name + ' ' + order[1].pts + (r.winner ? '' : ' (tie)');
  }

  /* Was the model's lean right? true / false, or null while the game is open, drawn or has no lean. */
  function leanHit(g) {
    if (!g || !g.pick || (g.pick.lean_side !== 'home' && g.pick.lean_side !== 'away') || g.status !== 'final') return null;
    return g.winner === 'home' || g.winner === 'away' ? g.pick.lean_side === g.winner : null;
  }

  /* Win chance of the pick as a whole percent: 0.583 -> "58%". */
  function chance(p) { return p == null || !isFinite(Number(p)) ? '' : Math.round(Number(p) * 100) + '%'; }

  const api = { toWin: toWin, meter: meter, plain: plain, signed: signed, result: result, resultText: resultText, leanHit: leanHit, chance: chance };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.PicksLib = api;
})(typeof window !== 'undefined' ? window : globalThis);
