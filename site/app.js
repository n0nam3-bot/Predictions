(function () {
  'use strict';
  const L = window.PicksLib;
  const SPORTS = { nfl: 'NFL', ncaaf: 'NCAAF', nba: 'NBA', nhl: 'NHL', mlb: 'MLB', ufc: 'UFC', dwcs: 'DWCS' };
  const SITE_VERSION = '0.4.3';
  const params = new URLSearchParams(location.search);
  const localHost = ['localhost', '127.0.0.1', ''].includes(location.hostname);
  const state = { tz: 'America/New_York', date: null, filter: 'all', latest: null, days: {}, loading: true, error: '', open: new Set(),
    offset: 0, statusOpen: false, health: null, demo: false, animate: true, banner: '', loadError: '', sec: {} };

  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const now = () => Date.now() + state.offset;
  const odds = (n) => (n == null ? '' : n > 0 ? '+' + Math.round(n) : '\u2212' + Math.abs(Math.round(n)));
  const pct = (x) => (x * 100).toFixed(1) + '%';
  const units = (u) => L.signed(u);
  const dash = '\u2013';
  const wlv = (b) => b.w + dash + b.l + dash + b.v;
  const etKey = (ms) => new Intl.DateTimeFormat('en-CA', { timeZone: state.tz, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(ms));
  const today = () => etKey(now());
  const addDays = (k, n) => new Date(Date.UTC(+k.slice(0, 4), +k.slice(5, 7) - 1, +k.slice(8, 10) + n)).toISOString().slice(0, 10);
  const validKey = (k) => /^\d{4}-\d{2}-\d{2}$/.test(k || '') && addDays(k, 0) === k;
  const clock = (iso) => new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' }).format(new Date(iso));
  const fmtDay = (k, o) => new Intl.DateTimeFormat(undefined, Object.assign({ timeZone: 'UTC' }, o)).format(new Date(k + 'T12:00:00Z'));
  const shortDay = (k) => (k === today() ? 'Today' : k === addDays(today(), -1) ? 'Yesterday' : k === addDays(today(), 1) ? 'Tomorrow' : fmtDay(k, { weekday: 'short', month: 'short', day: 'numeric' }));
  const longDay = (k) => fmtDay(k, { weekday: 'long', month: 'short', day: 'numeric' });
  const when = (k) => (k === today() ? 'today' : k === addDays(today(), -1) ? 'yesterday' : 'on ' + longDay(k));
  const mins = (iso) => Math.round((Date.parse(iso) - now()) / 60000);
  const away = (g) => (g.kind === 'bout' ? g.home + ' vs ' + g.away : g.away + ' at ' + g.home);
  const typo = (s) => String(s == null ? '' : s).replace(/(^|[\s(])-(?=\d)/g, '$1\u2212');
  const sum = (a, f) => a.reduce((t, x) => t + f(x), 0);

  /* ---------- data ---------- */
  async function fetchJson(url) {
    const r = await fetch(url, { cache: 'no-store' });
    if (!r.ok) {
      let why = '';
      try { const b = await r.json(); why = b.detail || b.error || ''; } catch (e) { /* not JSON */ }
      throw new Error(why || 'HTTP ' + r.status);
    }
    return r.json();
  }
  function hint(msg) {
    if (/is not set/i.test(msg)) return 'A variable is missing in Vercel. Open the project, Settings, Environment Variables, add it for all environments, then Redeploy.';
    if (/401|403|unauthori[sz]ed|forbidden/i.test(msg)) return 'Turso rejected the token. Create a new read-only token, update TURSO_READ_TOKEN in Vercel, then Redeploy.';
    if (/no such table/i.test(msg)) return 'The database exists but is empty. In GitHub, run the Pipeline workflow with task schedule.';
    if (/404|fetch failed|ENOTFOUND|abort/i.test(msg)) return 'Vercel could not reach the database. Check that TURSO_URL looks like libsql://name-org.turso.io.';
    return 'Open /api/health on this site for details.';
  }
  function setLatest(d) {
    state.latest = d;
    state.tz = d.timezone || state.tz;
    state.demo = d.source === 'demo';
    state.offset = state.demo ? Date.parse(d.generated_utc) - Date.now() : 0;
  }
  async function loadLatest() {
    try {
      if (params.has('demo')) throw new Error('demo');
      setLatest(await fetchJson('/api/latest'));
      state.banner = '';
    } catch (e) {
      state.loadError = e.message;
      if (!state.latest && (params.has('demo') || (localHost && !params.has('live')))) {
        try { setLatest(await fetchJson('demo/latest.json')); state.banner = ''; } catch (e2) { state.error = 'Could not load picks.'; }
      } else if (state.latest) state.banner = 'Offline or delayed. Showing the last data received.';
      else state.error = 'Could not load picks: ' + e.message + '. ' + hint(e.message);
    }
  }
  async function loadDay(date, force) {
    if (date === today() || !state.latest && !state.error) return;
    const cached = state.days[date];
    if (cached && !force && Date.now() - cached.at < (date < addDays(today(), -2) ? 3600000 : 60000)) return;
    state.loading = !cached; state.error = '';
    try {
      if (state.demo) state.days[date] = { at: Date.now(), games: state.latest.games.filter((g) => etKey(Date.parse(g.start_utc)) === date) };
      else state.days[date] = { at: Date.now(), games: (await fetchJson('/api/day?date=' + date)).games };
    } catch (e) { if (!cached) state.error = 'Could not load ' + longDay(date) + '.'; }
    state.loading = false;
  }
  function dayGames() {
    if (state.date === today()) return state.latest ? state.latest.games.filter((g) => etKey(Date.parse(g.start_utc)) === state.date) : null;
    return state.days[state.date] ? state.days[state.date].games : null;
  }

  /* ---------- views ---------- */
  function renderNav() {
    const isToday = state.date === today();
    $('#dateLabel').textContent = fmtDay(state.date, { weekday: 'short', month: 'short', day: 'numeric' });
    const input = $('#dateInput'); input.value = state.date;
    const r = state.latest && state.latest.date_range;
    input.min = r && r.min ? r.min : ''; input.max = addDays(today(), 14);
    $('#prev').disabled = !!(r && r.min && state.date <= r.min);
    $('#next').disabled = state.date >= addDays(today(), 14);
    $('#todayBtn').hidden = isToday;
  }

  function dayRecord(games) {
    const b = { w: 0, l: 0, v: 0, units: 0, pending: 0 };
    games.forEach((g) => {
      if (!g.pick || g.pick.verdict !== 'PLAY') return;
      if (g.grade && ['W', 'L', 'V'].includes(g.grade.grade)) { b[g.grade.grade.toLowerCase()] += 1; b.units += g.grade.profit_units || 0; } else b.pending += 1;
    });
    return b;
  }

  function stat(k, v, s, cls) {
    return '<div class="stat"><span class="k">' + k + '</span><span class="val' + (cls ? ' ' + cls : '') + '">' + v + '</span><span class="s">' + (s || '&nbsp;') + '</span></div>';
  }

  function recordPanel(ov) {
    if (!ov) return '';
    const decided = ov.w + ov.l;
    const profit = decided ? stat('Profit', units(ov.units), ov.risked ? 'on ' + L.plain(ov.risked) + 'u risked' : '', ov.units >= 0 ? 'pos' : 'neg') : stat('Profit', '0.00u', 'no graded plays yet');
    const roi = ov.roi != null ? stat('ROI', (ov.roi > 0 ? '+' : ov.roi < 0 ? '\u2212' : '') + Math.abs(ov.roi).toFixed(0) + '%', 'profit per unit risked', ov.roi >= 0 ? 'pos' : 'neg') : stat('ROI', '\u2014', 'profit per unit risked');
    return '<p class="hero-cap">' + (state.filter === 'all' ? 'All sports' : SPORTS[state.filter]) + ' record since launch</p><div class="stats">' +
      stat('Record', wlv(ov), ov.win_pct != null ? ov.win_pct + '% won' : 'won\u2013lost\u2013void') + profit + roi + '</div>';
  }

  function unitsNote() {
    const item = (k, v) => '<li><b>' + k + '</b> ' + v + '</li>';
    return '<details class="units-note" data-sec="units"' + (state.sec.units ? ' open' : '') + '><summary>How to read this page</summary><ul class="help">' +
      item('Suggested bet.', 'A game where our numbers say the bookmaker\u2019s price is better than it should be. <b>No bet</b> means we did not see a good enough price.') +
      item('The price (+120, \u2212150).', 'What the bookmaker pays. +120 means a $100 bet wins $120. \u2212150 means you risk $150 to win $100.') +
      item('Chance.', 'How often we think a team wins. A price hides a chance: we take out the bookmaker\u2019s built-in cut to read it.') +
      item('Edge.', 'Our chance minus the bookmaker\u2019s chance. A bigger edge means a better price.') +
      item('Unit (1u, 2u, 3u).', 'A bet size: one unit is your normal bet. We suggest 1 to 3 units, more when the edge is bigger.') +
      item('Confidence (1 to 10).', 'How big the edge is and how much data we had. Even high confidence loses often.') +
      item('Won, Lost, Void.', 'Void means a tie, a push or a cancelled game: the bet is returned.') +
      item('Final.', 'The final score, shown for every finished game.') +
      item('Not checked.', 'Something our numbers cannot see, such as the starting goalie. Take those picks with extra care.') +
      item('Locked.', 'Each pick is saved with a fingerprint when it is posted and cannot be changed afterwards.') +
      '</ul><p>Profit is counted in units, and ROI is profit divided by the units risked. This is an experiment, not advice: only risk what you can afford to lose.</p></details>';
  }

  function renderSummary(all, games) {
    const el = $('#summary');
    if (!all) { el.innerHTML = '<div class="hero"><h1>&nbsp;</h1></div>'; return; }
    const plays = games.filter((g) => g.pick && g.pick.verdict === 'PLAY');
    const analysed = games.filter((g) => g.pick).length;
    const passedN = games.filter((g) => g.pick && g.pick.verdict !== 'PLAY').length;
    const rec = dayRecord(games);
    const label = state.filter === 'all' ? '' : SPORTS[state.filter] + ' ';
    let h, sub;
    if (!games.length) {
      h = 'No ' + label + 'games ' + when(state.date);
      sub = esc(state.date > today() ? 'The schedule for this day has not been published yet.' : 'Nothing is stored for this day. Leagues in their off-season simply have no games.');
    } else if (plays.length) {
      h = plays.length + ' ' + label + (plays.length === 1 ? 'suggested bet ' : 'suggested bets ') + when(state.date);
      const bits = [];
      if (rec.w + rec.l + rec.v) { bits.push(rec.w + ' won', rec.l + ' lost'); if (rec.v) bits.push(rec.v + ' void'); }
      if (rec.pending) bits.push(rec.pending + ' to settle');
      if (passedN) bits.push(passedN + ' with no bet');
      sub = esc(bits.join(' \u00b7 ')) + (rec.w + rec.l ? ' \u00b7 <span class="' + (rec.units >= 0 ? 'pos' : 'neg') + '">' + units(rec.units) + '</span>' : '');
    } else if (analysed) {
      h = 'No ' + label + 'bets suggested ' + when(state.date);
      const fightsN = games.filter((g) => g.kind === 'bout' && g.pick).length;
      const noun = games.every((g) => g.kind === 'bout') ? 'fights' : 'games';
      let s = analysed + ' of ' + games.length + ' ' + noun + ' analysed' + (fightsN === analysed ? ', each with a pick and no bet. Fights are predicted from the official records, which is a baseline, not an edge.' : ', and none had a good enough price.');
      const best = games.filter((g) => g.kind !== 'bout' && g.pick && g.pick.edge != null && g.pick.lean_name).sort((a, b) => b.pick.edge - a.pick.edge)[0];
      const min = state.latest && state.latest.thresholds ? state.latest.thresholds.play_min_edge : 0.025;
      if (best) s += ' Closest to a bet: ' + best.pick.lean_name + ', with an edge of ' + (best.pick.edge >= 0 ? '+' : '\u2212') + Math.abs(best.pick.edge * 100).toFixed(1) + ' points. We need at least ' + (min * 100).toFixed(1) + '.';
      sub = esc(s);
    } else {
      h = games.length + ' ' + label + (games.length === 1 ? 'game ' : 'games ') + when(state.date);
      sub = esc('Analysis posts about 30 minutes before each game and 90 minutes before the first fight on a card.');
    }
    const ov = state.latest && state.latest.records && (state.filter === 'all' ? state.latest.records.overall : (state.latest.records.by_sport || {})[state.filter]);
    el.innerHTML = '<div class="hero"><h1>' + esc(h) + '</h1><p class="hero-sub">' + sub + '</p>' + recordPanel(ov) + unitsNote() + '</div>';
  }

  function renderTabs(all) {
    const present = new Set((all || []).map((g) => g.sport)); present.add(state.filter === 'all' ? 'all' : state.filter);
    const keys = ['all'].concat(Object.keys(SPORTS).filter((k) => present.has(k)));
    $('#tabs').innerHTML = keys.map((k) => '<button class="tab" data-sport="' + k + '" aria-pressed="' + (state.filter === k) + '">' + (k === 'all' ? 'All' : SPORTS[k]) + '</button>').join('');
  }

  const SECTIONS = { team: [['market', 'The price'], ['matchup', 'The matchup'], ['context', 'Rest, form and injuries'], ['projection', 'Our number'], ['risk', 'What we cannot see']],
    bout: [['market', 'The price'], ['matchup', 'The fighters'], ['context', 'The fight'], ['projection', 'Our number'], ['risk', 'What we cannot see']] };
  const INPUT_NAMES = { market: 'prices', ratings: 'team ratings', schedule_rest: 'rest', recent_form: 'recent form', injuries: 'injuries', goalies: 'starting goalies' };

  function detail(g) {
    const p = g.pick, n = p.narrative || {};
    const rows = SECTIONS[g.kind === 'bout' ? 'bout' : 'team'].filter((r) => n[r[0]]).map((r) => '<dt>' + r[1] + '</dt><dd>' + esc(typo(n[r[0]])) + '</dd>').join('');
    const sum = L.plainSummary(g).concat(L.gradeSentences(g));
    const plain = sum.length ? '<div class="plain"><b>In plain English</b>' + sum.map((s) => '<p>' + esc(typo(s)) + '</p>').join('') + '</div>' : '';
    const entries = Object.entries(p.inputs || {});
    const name = (k) => INPUT_NAMES[k] || k.replace('_', ' ');
    const have = entries.filter((e) => e[1].available).map((e) => name(e[0])), lack = entries.filter((e) => !e[1].available).map((e) => name(e[0]));
    const rt = L.resultText(g);
    return (rt ? '<p class="res-line">' + esc(rt) + '</p>' : '') + plain + '<dl>' + rows + '</dl>' +
      '<p class="fine">Data check: ' + have.length + ' of ' + entries.length + ' kinds of data were available' + (have.length ? ' (' + esc(have.join(', ')) + ')' : '') +
      (lack.length ? '; not available: ' + esc(lack.join(', ')) : '') + '. Posted ' + esc(clock(p.published_utc)) + (p.tag === 'LATE' ? ' (late)' : '') +
      '. Locked so it cannot be changed later (ID <code>' + esc(p.hash) + '</code>).</p>';
  }

  /* The scoreboard on a play card: two lines for a team game, the winner and how it ended for a fight. */
  function scoreBox(g) {
    const r = L.result(g); if (!r) return '';
    const label = '<span class="s-label' + (r.state === 'live' ? ' live' : '') + '">' + (r.state === 'live' ? 'Live' : 'Final') + '</span>';
    if (r.kind === 'bout') {
      const text = r.state === 'live' ? 'Fight in progress' : r.outcome === 'won' ? esc(r.winnerName) + ' won' : r.outcome === 'no_contest' ? 'No contest' : 'Draw';
      return '<span class="score">' + label + '<span class="s-row win"><span class="s-name">' + text + '</span></span>' + (r.method ? '<span class="s-note">' + esc(r.method) + '</span>' : '') + '</span>';
    }
    const line = (side, o) => '<span class="s-row' + (r.winner === side ? ' win' : '') + '"><span class="s-name">' + esc(o.name) + '</span><span class="s-pts">' + o.pts + '</span></span>';
    return '<span class="score">' + label + line('away', r.away) + line('home', r.home) + '</span>';
  }

  function playCard(g) {
    const p = g.pick, open = state.open.has(g.id);
    const gr = g.grade && ['W', 'L', 'V'].includes(g.grade.grade) ? g.grade : null;
    const cls = gr ? { W: 'won', L: 'lost', V: 'void' }[gr.grade] : 'pend';
    const vs = g.kind === 'bout' ? 'vs ' + esc(p.selection === 'home' ? g.away : g.home) : p.selection === 'home' ? 'vs ' + esc(g.away) : 'at ' + esc(g.home);
    const stateChip = gr ? '<span class="c-result ' + cls + '">' + { W: 'WON', L: 'LOST', V: 'VOID' }[gr.grade] + '</span>'
      : g.status === 'in_progress' ? '<span class="chip live push">Live</span>' : g.status === 'final' ? '<span class="chip live push">Checking</span>' : '';
    const bars = [1, 2, 3].map((i) => '<i' + (i <= L.meter(p.units) ? ' class="on"' : '') + '></i>').join('');
    const win = L.toWin(p.odds, p.units);
    const second = gr
      ? '<span class="tile"><span class="k">Result</span><span class="val ' + (gr.grade === 'W' ? 'pos' : gr.grade === 'L' ? 'neg' : '') + '">' + (gr.grade === 'V' ? 'Void' : units(gr.profit_units || 0)) + '</span></span>'
      : '<span class="tile"><span class="k">To win</span><span class="val">' + (win == null ? '\u2014' : L.plain(win) + 'u') + '</span></span>';
    const edge = p.edge != null ? '<span class="tile"><span class="k">Our edge</span><span class="val">' + (p.edge >= 0 ? '+' : '\u2212') + Math.abs(p.edge * 100).toFixed(1) + '%</span></span>' : '';
    const why = p.model_prob != null && p.market_prob != null ? '<span class="c-why">We say ' + pct(p.model_prob) + ' to win. The bookmaker\u2019s price implies ' + pct(p.market_prob) + '.</span>' : '';
    return '<article class="card ' + cls + '"><button type="button" class="card-btn" data-id="' + esc(g.id) + '" aria-expanded="' + open + '">' +
      '<span class="c-meta"><span class="chip">' + esc(SPORTS[g.sport]) + '</span><span class="c-time">' + esc(clock(g.start_utc)) + '</span>' + (p.top_pick ? '<span class="chip top">\u2605 Top pick</span>' : '') + (L.chipText(g.sport, g.pick) ? '<span class="chip warn">' + esc(L.chipText(g.sport, g.pick)) + '</span>' : '') + stateChip + '</span>' +
      '<span class="c-pick"><span class="c-name">' + esc(p.selection_name) + '</span><span class="c-odds">' + odds(p.odds) + '</span></span><span class="c-vs">' + vs + '</span>' + scoreBox(g) +
      '<span class="tiles"><span class="tile risk"><span class="k">Bet</span><span class="val">' + L.plain(p.units) + 'u</span><span class="meter">' + bars + '</span></span>' + second + edge + '</span>' + why +
      '<span class="c-foot"><span>Confidence ' + esc(p.confidence) + ' of 10 (' + L.confidenceWord(p.confidence) + ')</span><span class="c-more"><span class="mo-closed">Explain this pick \u25BE</span><span class="mo-open">Hide \u25B4</span></span></span></button>' +
      '<div class="panel" data-open="' + open + '"><div><div class="detail">' + detail(g) + '</div></div></div></article>';
  }

  function row(g, kind) {
    const p = g.pick; const open = state.open.has(g.id);
    let l1, l2 = '', out = '';
    if (kind === 'passed') {
      const sig = (p.signals || []).join(', ');
      l1 = esc(away(g));
      l2 = p.lean_name ? 'Leans ' + esc(p.lean_name) + (p.lean_side ? ' (' + p.lean_side + ' team)' : '') + (sig ? ', ' + esc(sig) : '') : esc(p.reason || 'No edge');
      const edge = p.edge != null && p.lean_name ? '<span class="big q">' + (p.edge >= 0 ? '+' : '\u2212') + Math.abs(p.edge * 100).toFixed(1) + '%</span>' : '';
      const tail = g.status === 'in_progress' ? 'Live' : edge ? 'our edge' : '';
      out = edge + (tail ? '<span class="sub">' + tail + '</span>' : '');
    } else if (kind === 'fight') {
      const chance = L.chance(p.model_prob), recs = (p.signals || []).join(', ');
      l1 = esc(g.home + ' vs ' + g.away);
      l2 = [g.weight_class ? esc(g.weight_class) : '', p.lean_name ? 'Pick: ' + esc(p.lean_name) + (chance ? ', ' + chance : '') : esc(p.reason || 'No pick'), recs ? esc(recs) : ''].filter(Boolean).join(' \u00b7 ');
      out = chance ? '<span class="big">' + chance + '</span><span class="sub">win chance</span>' : '';
    } else if (kind === 'waiting') {
      const m = mins(g.publish_at_utc);
      l1 = esc(away(g)); l2 = 'Analysis posts ' + esc(clock(g.publish_at_utc)) + (m > 0 ? ', in ' + (m >= 60 ? Math.floor(m / 60) + ' h ' + (m % 60) + ' min' : m + ' min') : ', due now');
    } else {
      l1 = esc(away(g));
      l2 = (g.missed ? 'Posting window missed, so it is not recorded' : ['cancelled', 'postponed'].includes(g.status) ? g.status[0].toUpperCase() + g.status.slice(1) : 'Not analysed');
    }
    const rt = L.resultText(g), hit = p ? L.leanHit(g) : null;
    const l3 = rt ? '<span class="l3' + (g.status === 'in_progress' ? ' live' : '') + '">' + esc(rt) +
      (hit === true ? ' <b class="w" title="The pick was right">\u2713</b>' : hit === false ? ' <b class="l" title="The pick was wrong">\u2717</b>' : '') + '</span>' : '';
    const inner = '<span class="when">' + esc(clock(g.start_utc)) + '<small>' + esc(SPORTS[g.sport]) + '</small></span><span class="what"><span class="l1">' + l1 + '</span><span class="l2">' + l2 + '</span>' + l3 + '</span><span class="out">' + out + '</span>';
    if (!p) return '<div class="row"><div class="row-btn">' + inner + '</div></div>';
    return '<div class="row"><button type="button" class="row-btn" data-id="' + esc(g.id) + '" aria-expanded="' + open + '">' + inner + '</button>' +
      '<div class="panel" data-open="' + open + '"><div><div class="detail">' + detail(g) + '</div></div></div></div>';
  }

  function renderList(games) {
    const el = $('#list'); el.setAttribute('aria-busy', String(state.loading));
    if (games == null) {
      el.innerHTML = state.error ? '<p class="empty">' + esc(state.error) + '<button class="retry" id="retry">Try again</button></p>' : '<div class="sk"></div>'.repeat(5);
      return;
    }
    const f = games.filter((g) => state.filter === 'all' || g.sport === state.filter).sort((a, b) => (a.start_utc < b.start_utc ? -1 : a.start_utc > b.start_utc ? 1 : a.id < b.id ? -1 : 1));
    const plays = f.filter((g) => g.pick && g.pick.verdict === 'PLAY').sort((a, b) => (b.pick.top_pick - a.pick.top_pick) || (a.start_utc < b.start_utc ? -1 : 1));
    const allPassed = f.filter((g) => g.pick && g.pick.verdict !== 'PLAY');
    const fights = allPassed.filter((g) => g.kind === 'bout' && g.pick.model_prob != null);
    const rest = allPassed.filter((g) => !(g.kind === 'bout' && g.pick.model_prob != null));
    const bare = rest.filter((g) => g.pick.model_prob == null);
    const passed = rest.filter((g) => g.pick.model_prob != null).sort((a, b) => ((b.pick.edge == null ? -9 : b.pick.edge) - (a.pick.edge == null ? -9 : a.pick.edge)) || (a.start_utc < b.start_utc ? -1 : 1));
    const waiting = f.filter((g) => !g.pick && !g.missed && g.status === 'scheduled');
    const other = f.filter((g) => !g.pick && !(!g.missed && g.status === 'scheduled'));
    const rows = (list, kind) => '<div class="group-card">' + list.map((g) => row(g, kind)).join('') + '</div>';
    const section = (title, count, body, note) => '<section class="group"><h2>' + title + ' <span class="count">' + count + '</span>' + (note ? '<span class="note">' + note + '</span>' : '') + '</h2>' + body + '</section>';
    const fold = (sec, title, count, body, note, dflt) => '<details class="fold" data-sec="' + sec + '"' + ((state.sec[sec] == null ? dflt : state.sec[sec]) ? ' open' : '') + '><summary><span>' + title + '</span>' +
      (count !== '' ? ' <span class="count">' + count + '</span>' : '') + (note ? '<span class="note">' + note + '</span>' : '') + '</summary>' + body + '</details>';
    const cards = {}; fights.forEach((g) => { const k = g.event_name || g.id; (cards[k] = cards[k] || []).push(g); });
    const fightSections = Object.keys(cards).map((k) => section(esc(cards[k][0].event_name || 'Fight card'), cards[k].length, rows(cards[k], 'fight'), 'predictions only, no bets')).join('');
    el.innerHTML = '<div class="' + (state.animate ? 'enter' : '') + '">' +
      (plays.length ? section('Suggested bets', plays.length, plays.map(playCard).join(''), 'suggested bet size on each') : '') + fightSections +
      (passed.length ? fold('passed', 'No bet', passed.length, rows(passed, 'passed'), 'no good price found', !plays.length) : '') +
      (bare.length ? fold('bare', bare.length + (bare.length === 1 ? ' game' : ' games') + ' with no price or not enough data', '', rows(bare, 'passed'), '', false) : '') +
      (waiting.length ? section('Waiting for analysis', waiting.length, rows(waiting, 'waiting')) : '') +
      (other.length ? section('Not analysed', other.length, rows(other, 'other')) : '') + '</div>';
    if (!f.length) el.innerHTML = '';
  }

  function backtestText(b) {
    const rows = Object.entries(b || {}).filter(([, v]) => v.games);
    if (!rows.length) return 'Not run yet. Run the backfill task.';
    return rows.map(([k, v]) => SPORTS[k] + ' ' + (v.accuracy * 100).toFixed(1) + '% of ' + v.games + ' winners, log loss ' + v.log_loss + ' vs ' + v.baseline_log_loss + ' naive').join('; ');
  }

  function staleNote() {
    const d = state.latest;
    if (!d || d.source !== 'live' || !d.health || !d.health.last_tick_utc) return '';
    const gap = (now() - Date.parse(d.health.last_tick_utc)) / 60000;
    if (gap <= 30) return '';
    return 'New picks are delayed: the updater last ran ' + (gap >= 120 ? Math.round(gap / 60) + ' hours' : Math.round(gap) + ' minutes') + ' ago.';
  }

  const TAG = { ok: 'Working', warn: 'Check', bad: 'Failing', off: 'Not set up', idle: 'Waiting', info: '' };
  function renderStatus() {
    const el = $('#status'); el.hidden = !state.statusOpen;
    if (!state.statusOpen) return;
    const d = state.latest || {}; const h = d.health || {}; const api = state.health;
    const items = (h.integrations && h.integrations.items) || [];
    const groups = ['Updates', 'Odds', 'AI text', 'Data', 'System'];
    const row = (i) => '<div class="st-row"><span class="dot ' + i.state + '"></span><div><b>' + esc(i.name) + '</b>' + (TAG[i.state] ? ' <span class="tag ' + i.state + '">' + TAG[i.state] + '</span>' : '') + '<span class="st-detail">' + esc(i.detail) + '</span></div></div>';
    let html = '<h2>Status</h2>';
    if (!items.length) html += '<p class="empty">' + (state.loadError ? esc(state.loadError) : 'No status has been written yet. It appears after the first updater run.') + '</p>';
    html += groups.map((g) => { const rows = items.filter((i) => i.group === g); return rows.length ? '<section class="st-group"><h3>' + g + '</h3>' + rows.map(row).join('') + '</section>' : ''; }).join('');
    const site = [{ name: 'Website version', state: 'info', detail: SITE_VERSION + (h.integrations && h.integrations.version && h.integrations.version !== SITE_VERSION ? ', but the updater is on ' + h.integrations.version + '. One of them has not been upgraded.' : '.') },
      { name: 'Deployed commit', state: api ? (api.ok ? 'info' : 'bad') : 'idle', detail: api ? (api.commit || 'unknown').slice(0, 7) + (api.ok ? '' : ', database error: ' + (api.error || '')) : 'Checking.' }];
    html += '<section class="st-group"><h3>Website</h3>' + site.map(row).join('') + '</section>';
    el.innerHTML = html;
  }

  function render() {
    const all = dayGames();
    const games = (all || []).filter((g) => state.filter === 'all' || g.sport === state.filter);
    renderNav(); renderSummary(all, games); renderTabs(all); renderList(all);
    const b = $('#banner'); const msg = [state.banner, state.latest && state.latest.demo_note, staleNote()].filter(Boolean).join(' '); b.hidden = !msg; b.textContent = msg;
    renderStatus(); state.animate = false;
  }

  /* ---------- actions ---------- */
  function writeHash() {
    const p = [];
    if (state.date !== today()) p.push('d=' + state.date);
    if (state.filter !== 'all') p.push('s=' + state.filter);
    history.replaceState(null, '', p.length ? '#' + p.join('&') : location.pathname + location.search);
  }
  async function setDate(k) {
    if (!validKey(k) || k === state.date) return;
    state.date = k; state.animate = true; state.error = ''; writeHash(); render();
    await loadDay(k, false); state.animate = true; render();
  }
  function setFilter(k) { state.filter = k; state.animate = true; try { localStorage.setItem('picks.filter', k); } catch (e) { /* storage may be blocked */ } writeHash(); render(); }
  function readHash() {
    const h = location.hash.replace('#', ''); const out = {};
    if (SPORTS[h]) out.s = h; else new URLSearchParams(h).forEach((v, k) => { out[k] = v; });
    return out;
  }

  async function init() {
    const h = readHash(); let saved = null; try { saved = localStorage.getItem('picks.filter'); } catch (e) { /* ignore */ }
    state.filter = SPORTS[h.s] ? h.s : SPORTS[saved] ? saved : 'all';
    state.date = validKey(h.d) ? h.d : today();
    render();
    await loadLatest();
    if (!validKey(h.d)) state.date = today();
    await loadDay(state.date, true);
    state.animate = true; render();

    $('#prev').addEventListener('click', () => setDate(addDays(state.date, -1)));
    $('#next').addEventListener('click', () => setDate(addDays(state.date, 1)));
    $('#todayBtn').addEventListener('click', () => setDate(today()));
    $('#dateInput').addEventListener('change', (e) => setDate(e.target.value));
    $('#statusBtn').addEventListener('click', async () => {
      state.statusOpen = !state.statusOpen; $('#statusBtn').setAttribute('aria-expanded', String(state.statusOpen)); renderStatus();
      if (state.statusOpen && !state.demo) { try { state.health = await fetchJson('/api/health'); } catch (e) { state.health = { ok: false, commit: null }; } renderStatus(); }
    });
    document.addEventListener('click', (e) => {
      const tab = e.target.closest('.tab'); if (tab) return setFilter(tab.dataset.sport);
      if (e.target.closest('#retry')) { state.error = ''; state.loading = true; render(); loadDay(state.date, true).then(render); return; }
      const btn = e.target.closest('.row-btn[data-id], .card-btn[data-id]'); if (!btn) return;
      const id = btn.dataset.id; const panel = btn.nextElementSibling; const open = !state.open.has(id);
      open ? state.open.add(id) : state.open.delete(id);
      btn.setAttribute('aria-expanded', String(open)); panel.dataset.open = String(open);
    });
    document.addEventListener('toggle', (e) => { const d = e.target; if (d && d.dataset && d.dataset.sec) state.sec[d.dataset.sec] = d.open; }, true);
    window.addEventListener('hashchange', () => { const x = readHash(); if (validKey(x.d)) setDate(x.d); else if (!x.d && state.date !== today()) setDate(today()); if (x.s && SPORTS[x.s] && x.s !== state.filter) setFilter(x.s); });
    const refresh = async () => { if (document.hidden) return; await loadLatest(); if (state.date > addDays(today(), -1) && state.date !== today()) await loadDay(state.date, true); render(); };
    document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
    setInterval(refresh, 60000);
    setInterval(() => { if (!document.hidden) render(); }, 30000);
  }
  init();
})();
