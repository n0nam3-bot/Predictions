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

  /* ---- the same card in plain English ---- */
  const fmtOdds = (o) => (Number(o) > 0 ? '+' : '\u2212') + Math.abs(Math.round(Number(o)));
  const pctN = (x) => (Number(x) * 100).toFixed(1) + '%';
  const betSize = (u) => (u >= 3 ? 'bigger' : u === 2 ? 'medium' : 'small');

  /* What the model never sees, per sport. The chip is shown on the card; the sentence goes in the plain summary. */
  const NOT_CHECKED = { nhl: 'starting goalies', mlb: 'starting pitchers', nba: 'late scratches', nfl: 'quarterback news and weather',
    ncaaf: 'who is hurt or out', ufc: 'styles, reach, age, layoffs and weight cuts', dwcs: 'styles, reach, age, layoffs and weight cuts' };
  const CHIP = { nhl: 'Goalie not checked', mlb: 'Pitcher not checked', ncaaf: 'Injuries not checked' };
  const goaliesKnown = (pick) => !!(pick && pick.inputs && pick.inputs.goalies && pick.inputs.goalies.available);
  const chipText = (sport, pick) => (sport === 'nhl' && goaliesKnown(pick) ? '' : CHIP[sport] || '');
  const confidenceWord = (c) => (Number(c) <= 3 ? 'low' : Number(c) <= 6 ? 'medium' : 'high');

  /* Short sentences built from the stored numbers, so they work on every card, old or new. */
  function plainSummary(g) {
    const p = g && g.pick;
    if (!p) return [];
    const out = [], mp = p.model_prob, kp = p.market_prob;
    if (g.kind === 'bout') {
      if (p.lean_name && mp != null) out.push('Our pick is ' + p.lean_name + ', with a ' + chance(mp) + ' chance. It comes only from the two fighters\u2019 records, so it is a rough guide.');
      if (kp != null) out.push('The bookmaker\u2019s price implies ' + chance(kp) + '.');
      out.push('We do not suggest bets on fights.');
      return out;
    }
    if (p.verdict === 'PLAY' && mp != null && kp != null && p.odds != null) {
      const gap = (p.edge != null ? p.edge : mp - kp) * 100, how = gap < 3 ? 'a little' : gap < 6 ? 'somewhat' : 'noticeably';
      out.push('The bookmaker\u2019s price on ' + p.selection_name + ' is ' + fmtOdds(p.odds) + '. After taking out the bookmaker\u2019s built-in cut, that means a ' + pctN(kp) + ' chance of winning.');
      out.push('We think the chance is ' + pctN(mp) + ', which is ' + gap.toFixed(1) + ' points higher, so the price is ' + how + ' better than it should be.');
      out.push('We suggest a ' + betSize(p.units) + ' bet: ' + p.units + ' unit' + (p.units === 1 ? '' : 's') + ' (a unit is your normal bet size). Confidence ' + p.confidence +
        ' of 10 (' + confidenceWord(p.confidence) + '). Even when our number is right, a bet like this loses about ' + Math.round((1 - mp) * 100) + ' times in 100.');
    } else if (p.lean_name && mp != null && kp != null) {
      out.push('No bet. We lean ' + p.lean_name + ': we think ' + pctN(mp) + ', and the bookmaker\u2019s price implies ' + pctN(kp) + '.');
      if (p.reason) out.push(p.reason);
    } else {
      out.push('No bet.' + (p.reason ? ' ' + p.reason : ''));
    }
    if (g.sport === 'nhl' && goaliesKnown(p)) out.push('We checked who is expected to start in goal, and counted it.');
    else if (NOT_CHECKED[g.sport]) out.push('We do not check ' + NOT_CHECKED[g.sport] + '.');
    return out;
  }

  /* After the game: what happened to a suggested bet, and whether the price moved after we posted. */
  function gradeSentences(g) {
    const gr = g && g.grade, p = g && g.pick;
    if (!gr || ['W', 'L', 'V'].indexOf(gr.grade) < 0) return [];
    const out = [];
    if (gr.grade === 'V') out.push('Result: void (a tie, a push or a cancelled game), so the bet is returned.');
    else {
      const u = Math.abs(Number(gr.profit_units || 0));
      out.push(gr.grade === 'W' ? 'Result: won. This bet made ' + plain(u) + ' unit' + (u === 1 ? '' : 's') + '.' : 'Result: lost. This bet lost ' + plain(u) + ' unit' + (u === 1 ? '' : 's') + '.');
    }
    if (gr.closing_odds != null && p && p.odds != null) {
      const a = Number(p.odds), c = Number(gr.closing_odds);
      out.push(a === c ? 'The bookmaker\u2019s price at game time was ' + fmtOdds(c) + ', the same as when we posted.'
        : a > c ? 'The price at game time was ' + fmtOdds(c) + '. We posted ' + fmtOdds(a) + ', which was the better price.'
        : 'The price at game time was ' + fmtOdds(c) + ', better than the ' + fmtOdds(a) + ' we posted.');
    }
    return out;
  }

  const api = { toWin: toWin, meter: meter, plain: plain, signed: signed, result: result, resultText: resultText, leanHit: leanHit, chance: chance,
    plainSummary: plainSummary, gradeSentences: gradeSentences, chipText: chipText, confidenceWord: confidenceWord, fmtOdds: fmtOdds };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.PicksLib = api;
})(typeof window !== 'undefined' ? window : globalThis);
