// CricketMarkt "Ask": a question in plain words -> the numbers, looked up from ball-by-ball data in the browser. No AI, no server:
// it recognises players, teams, competitions, phases, bowling types, batting hands and periods, then adds up the player's
// matchup rows (the same data as the Matchups tab). It says what it understood, so a wrong reading is easy to spot.
(function () {
  const $ = id => document.getElementById(id);
  const CMB = window.CMB || '';
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const norm = s => ' ' + (s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim() + ' ';
  const has = (q, ...ws) => ws.some(w => q.includes(' ' + w + ' '));
  let PL = null;
  function edits(a, b) {                       // edit distance, where swapping two neighbouring letters counts as one ("mumabi")
    if (Math.abs(a.length - b.length) > 2) return 3;
    const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
    for (let j = 1; j <= b.length; j++) d[0][j] = j;
    for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++) {
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
    }
    return d[a.length][b.length];
  }
  const near = (w, v) => w === v || (v.length >= 5 && edits(w, v) <= (v.length >= 8 ? 2 : 1));
  // the question with every word that is a near-miss of one of these names replaced by the name itself ("mumabi" -> "mumbai")
  function fixTypos(q, names) {
    const vocab = new Set(); names.forEach(n => norm(n).trim().split(' ').forEach(w => { if (w.length >= 5 && !STOP.has(w)) vocab.add(w); }));
    return ' ' + q.trim().split(' ').map(w => vocab.has(w) || w.length < 5 || STOP.has(w) ? w : ([...vocab].find(v => near(w, v)) || w)).join(' ') + ' ';
  }
  const NICK = { 'sky': 'Suryakumar Yadav', 'abd': 'AB de Villiers', 'msd': 'MS Dhoni', 'mahi': 'MS Dhoni', 'hitman': 'Rohit Sharma', 'king kohli': 'Virat Kohli',
                 'boom boom': 'Shahid Afridi', 'universe boss': 'Chris Gayle', 'jaddu': 'Ravindra Jadeja', 'bhuvi': 'Bhuvneshwar Kumar', 'dk': 'Dinesh Karthik' };
  // words that are filters, never part of a name
  const STOP = new Set('the a an in of for and or vs v against versus by with at on to from since last past year years month months career all time how many much what is are was were his her their did does has have runs run strike rate average avg wickets wicket economy sixes six fours four dots dot balls ball times out dismissed dismissals middle overs over death powerplay power play left right arm spin spinners spinner pace pacers seam seamers fast quicks bowlers bowler bowling batting batter batters off leg orthodox wrist handers handed lefties righties ipl bbl psl cpl t20i t20is internationals international t20 hundred blast smat wpl wbbl this career score scored scoring taken take took conceded concede against'.split(' '));
  const COMPS = [['ipl', 'Indian Premier League'], ['indian premier league', 'Indian Premier League'], ['bbl', 'Big Bash League'], ['big bash', 'Big Bash League'],
    ['psl', 'Pakistan Super League'], ['cpl', 'Caribbean Premier League'], ['sa20', 'SA20'], ['ilt20', 'International League T20'], ['mlc', 'Major League Cricket'],
    ['bpl', 'Bangladesh Premier League'], ['lpl', 'Lanka Premier League'], ['hundred', 'The Hundred'], ['blast', 'T20 Blast'], ['smat', 'Syed Mushtaq Ali Trophy'],
    ['mushtaq ali', 'Syed Mushtaq Ali Trophy'], ['t20is', 'T20 International'], ['t20i', 'T20 International'], ['internationals', 'T20 International'],
    ['wpl', "Women's Premier League"], ['wbbl', "Women's Big Bash League"], ['super smash', 'Super Smash']];
  const TEAM_SHORT = { mi: 'Mumbai Indians', csk: 'Chennai Super Kings', rcb: 'Royal Challengers Bengaluru', kkr: 'Kolkata Knight Riders', srh: 'Sunrisers Hyderabad',
    rr: 'Rajasthan Royals', dc: 'Delhi Capitals', pbks: 'Punjab Kings', gt: 'Gujarat Titans', lsg: 'Lucknow Super Giants' };

  function findPlayers(q) {
    const out = [];
    for (const [k, v] of Object.entries(NICK)) if (q.includes(' ' + k + ' ')) { const p = PL.find(r => r[0] === v); if (p) out.push({ p, score: 100, words: k.split(' ') }); }
    const best = new Map();
    for (const r of PL) {
      const ws = norm(r[0]).trim().split(' '); if (!ws[0]) continue;
      const last = ws[ws.length - 1], first = ws[0];
      let score = 0, words = [];
      if (ws.length > 1 && q.includes(' ' + ws.join(' ') + ' ')) { score = 100; words = ws; }
      else if (ws.length > 1 && last.length >= 3 && !STOP.has(last) && q.includes(' ' + last + ' ') && q.includes(' ' + first + ' ')) { score = 90; words = [first, last]; }
      else if (last.length >= 4 && !STOP.has(last) && q.includes(' ' + last + ' ')) { score = 50; words = [last]; }
      else if (first.length >= 4 && !STOP.has(first) && ws.length > 1 && q.includes(' ' + first + ' ')) { score = 30; words = [first]; }
      if (!score) continue;
      const key = words.join(' '), s = score + Math.min(r[3], 999) / 1000;      // ties go to the player with most matches
      const cur = best.get(key);
      if (!cur || s > cur.s) best.set(key, { p: r, s, score, words, alts: cur ? [cur.p, ...(cur.alts || [])] : [] });
      else cur.alts = [...(cur.alts || []), r];
    }
    const cands = [...best.values()].sort((a, b) => b.s - a.s);
    for (const c of cands) if (!out.some(o => o.words.some(w => c.words.includes(w)) || o.p[1] === c.p[1])) out.push(c);
    return out.filter(c => c.score >= 30).slice(0, 2);
  }

  function understand(q, d) {
    const f = { role: null, phase: null, types: null, hand: null, comp: null, opp: null, period: null, year: null, since: null, until: null, labels: [] };
    const L = (k, v) => f.labels.push([k, v]);
    if (has(q, 'wickets', 'wicket', 'economy', 'conceded', 'concede', 'bowling', 'bowled', 'bowl', 'spells', 'taken', 'took') || has(q, 'left handers', 'right handers', 'lefties', 'righties', 'left handed batters', 'right handed batters')) f.role = 'bowl';
    if (has(q, 'batting', 'runs', 'scored', 'score', 'strike rate', 'sixes', 'fours') && !has(q, 'conceded', 'concede')) f.role = f.role === 'bowl' && has(q, 'wickets', 'economy') ? 'bowl' : 'bat';
    if (has(q, 'powerplay', 'power play', 'pp', 'first six overs', 'first 6 overs')) { f.phase = 0; L('Phase', 'Powerplay'); }
    else if (has(q, 'middle overs', 'middle', 'overs 7 15')) { f.phase = 1; L('Phase', 'Middle overs'); }
    else if (has(q, 'death', 'death overs', 'last four overs', 'last 4 overs', 'final overs', 'slog')) { f.phase = 2; L('Phase', 'Death overs'); }
    const T = (ix, lab) => { f.types = ix; L('Against', lab); };
    if (has(q, 'left arm spin', 'left arm spinners', 'left arm spinner', 'slow left arm', 'left arm spinners')) T([4, 5], 'Left-arm spin');
    else if (has(q, 'left arm orthodox', 'orthodox')) T([4], 'Left-arm orthodox');
    else if (has(q, 'wrist spin', 'wrist spinners', 'chinaman', 'left arm wrist spin')) T([5], 'Left-arm wrist spin');
    else if (has(q, 'off spin', 'off spinners', 'off spinner', 'offies', 'off break')) T([2], 'Off-spin');
    else if (has(q, 'leg spin', 'leg spinners', 'leg spinner', 'leggies', 'leg break')) T([3], 'Leg-spin');
    else if (has(q, 'left arm pace', 'left arm seam', 'left arm seamers', 'left arm fast', 'left arm quicks', 'left arm pacers', 'left armers')) T([1], 'Left-arm pace');
    else if (has(q, 'right arm pace', 'right arm seam', 'right arm fast', 'right arm quicks', 'right arm pacers', 'right arm seamers')) T([0], 'Right-arm pace');
    else if (has(q, 'spin', 'spinners', 'spinner', 'slow bowlers', 'slow bowling')) T([2, 3, 4, 5], 'Spin');
    else if (has(q, 'pace', 'pacers', 'seam', 'seamers', 'fast bowlers', 'quicks', 'fast bowling', 'pace bowling')) T([0, 1], 'Pace');
    if (has(q, 'left handers', 'left handed', 'lefties', 'left hand', 'left handed batters')) { f.hand = 1; L('Batters', 'Left-handers'); f.role = 'bowl'; }
    else if (has(q, 'right handers', 'right handed', 'righties', 'right hand', 'right handed batters')) { f.hand = 0; L('Batters', 'Right-handers'); f.role = 'bowl'; }
    for (const [k, v] of COMPS) if (has(q, k) && d.c.includes(v)) { f.comp = v; L('Competition', v); break; }
    // opponent: any team he has played against, named in full, by its last word (e.g. "Australia", "Titans"), or an IPL short name
    const opps = d.o.map((o, i) => [norm(o).trim(), i]).sort((a, b) => b[0].length - a[0].length);
    for (const [o, i] of opps) if (o.length > 2 && q.includes(' ' + o + ' ')) { f.opp = i; break; }
    if (f.opp === null) for (const [k, v] of Object.entries(TEAM_SHORT)) if (has(q, k) && d.o.includes(v)) { f.opp = d.o.indexOf(v); break; }
    if (f.opp !== null) L('Against team', d.o[f.opp]);
    const m2 = q.match(/ (?:in|during) (20\d\d) /), ms = q.match(/ (?:since|from) (20\d\d) /), y1 = q.match(/ (20\d\d) /);
    const WORDN = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
    const ln = q.match(/ (?:last|past) (\d+|one|two|three|four|five|six|seven|eight|nine|ten) (years?|seasons?) /);
    const bw = q.match(/ (?:between|from) (20\d\d) (?:and|to) (20\d\d) /);
    const nY = ln ? (WORDN[ln[1]] || +ln[1]) : null;
    if (bw) { f.since = Math.min(+bw[1], +bw[2]); f.until = Math.max(+bw[1], +bw[2]); L('Period', `${f.since} to ${f.until}`); }
    else if (has(q, 'last 12 months', 'last year', 'past year', 'past 12 months', 'last one year', 'last 1 year') || nY === 1) { f.period = 0; L('Period', 'Last 12 months'); }
    else if (has(q, 'last 2 years', 'last two years', 'past 2 years', 'past two years', 'recent', 'recently') || nY === 2) { f.period = 1; L('Period', 'Last 2 years'); }
    else if (nY) { f.since = d.y - nY; L('Period', `Last ${nY} years (${f.since} onwards)`); }
    else if (ms) { f.since = +ms[1]; L('Period', 'Since ' + ms[1]); }
    else if (m2 || y1) { f.year = +(m2 || y1)[1]; L('Period', 'In ' + f.year); }
    else L('Period', 'Whole career');
    return f;
  }

  function total(rows, f, bat) {
    const t = [0, 0, 0, 0, 0, 0], byComp = new Map(), byYear = new Map();
    for (const r of rows) {
      if (f.comp !== null && r[0] !== f._ci) continue;
      if (f.phase !== null && r[2] !== f.phase) continue;
      if (f.opp !== null && r[3] !== f.opp) continue;
      if (bat && f.types && !f.types.includes(r[4])) continue;
      if (!bat && f.hand !== null && r[4] !== f.hand) continue;
      const rb = r.length > 11 ? r[11] : 2;
      if (f.period !== null && rb > f.period) continue;
      if (f.year !== null && r[1] !== f.year) continue;
      if (f.since !== null && r[1] < f.since) continue;
      if (f.until !== null && r[1] > f.until) continue;
      for (let i = 0; i < 6; i++) t[i] += r[5 + i];
      for (const [m, k] of [[byComp, r[0]], [byYear, r[1]]]) { if (!m.has(k)) m.set(k, [0, 0, 0, 0, 0, 0]); const a = m.get(k); for (let i = 0; i < 6; i++) a[i] += r[5 + i]; }
    }
    return { t, byComp, byYear };
  }
  const ov = b => `${Math.floor(b / 6)}${b % 6 ? '.' + (b % 6) : ''}`;
  function tiles(bat, t) {
    // bat: [balls, runs, dots, 4s, 6s, outs]; bowl: [balls, runs, wkts, dots, 4s, 6s]
    if (!t[0]) return null;
    if (bat) {
      const [b, r, d, f4, s6, o] = t;
      return { tiles: [['Runs', r.toLocaleString()], ['Balls', b.toLocaleString()], ['Strike rate', (100 * r / b).toFixed(1)], ['Average', o ? (r / o).toFixed(1) : '–'], ['Dismissals', o], ['4s / 6s', `${f4} / ${s6}`]],
               line: `Scores ${(100 * r / b).toFixed(0)} runs per 100 balls` + (o ? ` and is out once every ${Math.round(b / o)} balls` : ' and has not been dismissed') + `. ${(100 * d / b).toFixed(0)}% of balls are dots; ${(100 * (f4 + s6) / b).toFixed(0)}% go for four or six.` };
    }
    const [b, r, w, d, f4, s6] = t;
    return { tiles: [['Wickets', w], ['Overs', ov(b)], ['Economy', (6 * r / b).toFixed(2)], ['Average', w ? (r / w).toFixed(1) : '–'], ['Balls per wicket', w ? Math.round(b / w) : '–'], ['Dot balls', (100 * d / b).toFixed(0) + '%']],
             line: `Gives away ${(6 * r / b).toFixed(1)} runs an over` + (w ? ` and takes a wicket every ${Math.round(b / w)} balls` : ' without taking a wicket') + `. ${(100 * d / b).toFixed(0)}% dot balls; ${(100 * (f4 + s6) / b).toFixed(0)}% of balls go for four or six.` };
  }
  const tileHtml = t => `<div class="atiles">${t.map(([k, v]) => `<div><b>${v}</b><span>${esc(k)}</span></div>`).join('')}</div>`;
  const searched = labels => `<div class="asearched"><span class="note">I searched for:</span> ${labels.map(([k, v]) => `<span class="achip"><small>${esc(k)}</small>${esc(v)}</span>`).join('')}</div>`;
  function table(m, names, bat, head) {
    const rows = [...m.entries()].filter(([, a]) => a[0]).sort((a, b) => typeof a[0] === 'number' && head === 'Year' ? b[0] - a[0] : b[1][0] - a[1][0]);
    if (rows.length < 2) return '';
    const cols = bat ? ['Balls', 'Runs', 'Out', 'SR', 'Avg'] : ['Overs', 'Wkts', 'Runs', 'Econ', 'Avg'];
    const line = a => bat ? [a[0], a[1], a[5], (100 * a[1] / a[0]).toFixed(1), a[5] ? (a[1] / a[5]).toFixed(1) : '–'] : [ov(a[0]), a[2], a[1], (6 * a[1] / a[0]).toFixed(2), a[2] ? (a[1] / a[2]).toFixed(1) : '–'];
    return `<div><b>By ${head.toLowerCase()}</b><div class="scroll"><table><thead><tr><th>${head}</th>${cols.map(c => `<th class="n">${c}</th>`).join('')}</tr></thead><tbody>`
      + rows.map(([k, a]) => `<tr><td>${esc(names ? names[k] : k)}</td>${line(a).map(v => `<td class="n">${v}</td>`).join('')}</tr>`).join('') + '</tbody></table></div></div>';
  }

  async function answer(raw) {
    const out = $('aout'); let q = norm(raw);
    if (!q.trim()) { out.innerHTML = ''; return; }
    if (!PL) PL = await fetch(CMB + '/players.json').then(r => r.json());
    let ps = findPlayers(q);
    if (!ps.length) { const q2 = fixTypos(q, PL.filter(r => r[3] >= 20).map(r => r[0])); if (q2 !== q) { q = q2; ps = findPlayers(q); } }
    if (!ps.length) { out.innerHTML = '<div class="card"><p>I could not find a player in that question. Try a full name, like <i>Virat Kohli</i> or <i>Smriti Mandhana</i>.</p></div>'; return; }
    const alts = (ps[0].alts || []).slice(0, 4);
    const altHtml = alts.length ? `<p class="note">Not the right player? ${alts.map(a => `<a href="#" data-n="${esc(a[0])}">${esc(a[0])}</a>`).join(' · ')}</p>` : '';
    // two players named, with vs / against between them: head to head
    const intent = rankIntent(q);
    if (intent && ps.length === 1) return rankAnswer(ps[0].p, intent);
    if (ps.length === 2 && ps[1].score >= 50 && /\b(vs|v|versus|against|facing|faced|to)\b/.test(q)) return h2h(ps[0].p, ps[1].p, altHtml);
    const p = ps[0].p;
    out.innerHTML = '<div class="card"><p class="note">Looking it up...</p></div>';
    const html = await fetch(p[1]).then(r => r.text());
    const m = html.match(/<script type="application\/json" id="mud">([\s\S]*?)<\/script>/);
    if (!m) { out.innerHTML = `<div class="card"><p>No ball-by-ball record for <a href="${p[1]}">${esc(p[0])}</a> yet.</p></div>`; return; }
    const d = JSON.parse(m[1]);
    q = fixTypos(q, d.o);
    const f = understand(q, d);
    f._ci = f.comp !== null ? d.c.indexOf(f.comp) : null;
    // no 'runs' or 'wickets' in the question: look at what he mostly does (more balls bowled than faced = a bowler)
    const nb = k => (d[k] || []).reduce((a, r) => a + r[5], 0);
    let bat = f.role === null ? nb('bat') >= nb('bowl') : f.role !== 'bowl'; if (bat && !d.bat) bat = false; if (!bat && !d.bowl) bat = true;
    if (!bat && f.types) f.labels = f.labels.filter(l => l[0] !== 'Against');          // bowling: "against spin" does not apply
    const rows = (bat ? d.bat : d.bowl) || [];
    const { t, byComp, byYear } = total(rows, f, bat);
    if (/\b(fav(?:ou?rite)?|best|worst|toughest|struggles?|struggled|hardest|enjoys?|loves?) (?:\w+ ){0,3}(?:opponents?|teams?|oppositions?|sides?)\b|\bopponents?\b.*\b(best|most|worst)\b|\bwhich (?:team|side|opponent)/.test(q))
      return oppAnswer(p, d, f, bat, /\b(worst|toughest|struggles?|struggled|hardest)\b/.test(q));
    const T = tiles(bat, t);
    const bits = [bat ? 'batting' : 'bowling', ...f.labels.filter(l => l[0] !== 'Period' || l[1] !== 'Whole career').map(l => (l[0] === 'Against' ? 'v ' : l[0] === 'Against team' ? 'v ' : l[0] === 'Batters' ? 'to ' : '') + l[1])];
    const head = `<h2 class="ahead"><a href="${p[1]}">${esc(p[0])}</a> <span>${esc(bits.join(' · '))}${f.labels.some(l => l[1] === 'Whole career') ? ' · career' : ''}</span></h2>`;
    const brk = T ? `<details class="abrk"><summary>Show breakdown by competition and year</summary><div class="grid2">${table(byComp, d.c, bat, 'Competition') || '<p class="note">One competition only.</p>'}${table(byYear, null, bat, 'Year') || ''}</div></details>` : '';
    out.innerHTML = `<div class="card acard">${head}`
      + (T ? tileHtml(T.tiles) + `<p class="aline">${T.line}</p>` : '<p class="aline">No balls match all of that. Try a longer period or fewer filters.</p>')
      + searched([['Player', p[0]], ['Looking at', bat ? 'Batting' : 'Bowling'], ...f.labels]) + altHtml + brk
      + `<p class="note">Last 2 years = since ${esc(META.recent)}; last 12 months = since ${esc(META.year)}. Balls faced exclude wides; a bowler's runs include wides and no-balls. `
      + `<a href="${p[1]}#matchups">Open the Matchups tab →</a></p></div>`;
    out.querySelectorAll('a[data-n]').forEach(a => a.onclick = e => { e.preventDefault(); $('aq').value = raw.replace(new RegExp(ps[0].words.join(' '), 'i'), a.dataset.n); go(); });
  }

  function oppAnswer(p, d, f, bat, worst) {
    const rows = (bat ? d.bat : d.bowl) || [], g = new Map();
    const f2 = { ...f, opp: null };
    for (const r of rows) {
      if (f2.comp !== null && r[0] !== f._ci) continue;
      if (f2.phase !== null && r[2] !== f2.phase) continue;
      const rb = r.length > 11 ? r[11] : 2;
      if (f2.period !== null && rb > f2.period) continue;
      if (f2.since !== null && r[1] < f2.since) continue; if (f2.until !== null && r[1] > f2.until) continue; if (f2.year !== null && r[1] !== f2.year) continue;
      if (!g.has(r[3])) g.set(r[3], [0, 0, 0, 0, 0, 0]); const a = g.get(r[3]); for (let i = 0; i < 6; i++) a[i] += r[5 + i];
    }
    const min = bat ? 60 : 60;
    // batting: [balls, runs, dots, 4s, 6s, outs]  bowling: [balls, runs, wkts, dots, 4s, 6s]
    const score = a => bat ? (a[5] ? a[1] / a[5] : a[1]) * (100 * a[1] / a[0]) / 100 : (a[2] ? a[0] / a[2] : 999) + 6 * a[1] / a[0];
    let list = [...g.entries()].filter(([, a]) => a[0] >= min);
    list.sort((x, y) => bat ? (worst ? score(x[1]) - score(y[1]) : score(y[1]) - score(x[1])) : (worst ? score(y[1]) - score(x[1]) : score(x[1]) - score(y[1])));
    list = list.slice(0, 5);
    const why = a => bat ? `${a[1]} runs off ${a[0]} balls · average ${a[5] ? (a[1] / a[5]).toFixed(1) : '–'} · strike rate ${(100 * a[1] / a[0]).toFixed(0)}`
      : `${a[2]} wickets in ${ov(a[0])} overs · economy ${(6 * a[1] / a[0]).toFixed(2)} · a wicket every ${a[2] ? Math.round(a[0] / a[2]) : '–'} balls`;
    const title = `${worst ? 'Teams' : 'Favourite opponents:'} ${worst ? `${p[0]} finds hardest ${bat ? 'to score against' : 'to bowl at'}` : `teams ${p[0]} ${bat ? 'scores most freely against' : 'bowls best against'}`}`;
    $('aout').innerHTML = `<div class="card acard"><h2 class="ahead">${esc(title)} <span>· ${esc(f.labels.filter(l => l[0] !== 'Against team').map(l => l[1]).join(' · ') || 'career')}</span></h2>`
      + (list.length ? `<ol class="alist">${list.map(([o, a]) => `<li>${esc(d.o[o])}<span>${why(a)}</span></li>`).join('')}</ol>` : '<p class="aline">Not enough balls against any one team yet.</p>')
      + `<p class="note">Teams he has ${bat ? 'faced' : 'bowled at'} for ${min}+ balls. ${bat ? 'Ranked by average × strike rate, so it rewards both scoring and staying in.' : 'Ranked by balls per wicket plus economy.'} `
      + `<a href="${p[1]}#matchups">Open the Matchups tab to split by team →</a></p></div>`;
  }

  async function h2h(a, b, altHtml) {
    const out = $('aout');
    const shard = s => parseInt(s.split('/').filter(Boolean).pop().slice(-6), 16) % 40;
    const slug = u => u.split('/').filter(Boolean).pop();
    const [N, S] = await Promise.all([fetch(CMB + '/h2h/names.json').then(r => r.json()), fetch(`${CMB}/h2h/${shard(a[1])}.json`).then(r => r.json())]);
    const me = S[slug(a[1])] || {}, bi = N.findIndex(n => n[1] === b[1]);
    const asBat = (me.bat || []).find(r => r[0] === bi), asBowl = (me.bowl || []).find(r => r[0] === bi);
    const card = (r, batName, bowlName) => `<h3 class="asub">${esc(batName)} batting against ${esc(bowlName)}</h3>`
      + tileHtml([['Runs', r[2]], ['Balls', r[1]], ['Strike rate', (100 * r[2] / r[1]).toFixed(1)], ['Dismissals', r[3]], ['Dot balls', (100 * r[4] / r[1]).toFixed(0) + '%'], ['4s / 6s', `${r[5]} / ${r[6]}`]])
      + `<p class="aline">${r[3] ? `Out once every ${Math.round(r[1] / r[3])} balls` : 'Never dismissed by him'}; last met in ${r[7]}.${r[1] < 18 ? ' <b>Small sample:</b> fewer than 18 balls, read with care.' : ''}</p>`;
    out.innerHTML = `<div class="card acard"><h2 class="ahead">${esc(a[0])} <span>v</span> ${esc(b[0])} <span>· head to head, career</span></h2>`
      + (asBat ? card(asBat, a[0], b[0]) : '') + (asBowl ? card(asBowl, b[0], a[0]) : '')
      + (!asBat && !asBowl ? `<p class="aline">${esc(a[0])} and ${esc(b[0])} have not faced each other in the data.</p>` : '')
      + altHtml + `<p class="note">All T20 competitions. Dismissals count only those credited to the bowler (not run outs). <a href="${a[1]}#h2h">Full head-to-head list for ${esc(a[0])} →</a></p></div>`;
  }

  // ---- "which bowler has troubled Kohli most", "which batter has dominated Narine", "who has Bumrah dismissed most", "who scores fastest against Rashid"
  const RANKQ = [
    [/\b(troubled|trouble|toughest|struggled|struggles|nemesis|got him out|dismissed him|gets him out|bothered|problems?)\b/, 'bat', 'outs'],
    [/\bwho (?:has )?(?:\w+ ){0,3}(?:dismissed|got out|removed) (?:the )?most\b|\bdismissed most\b|\bfavourite (?:bunny|victim)\b|\bbunny\b/, 'bowl', 'outs'],
    [/\b(dominated|dominates|destroyed|taken apart|took apart|attacked|punished|tonked|best against|scored most (?:runs )?against|most runs against)\b/, 'bowl', 'runs'],
    [/\b(fastest against|quickest against|highest strike rate against|scores fastest)\b/, 'bowl', 'sr']];
  function rankIntent(q) { for (const [rx, side, by] of RANKQ) if (rx.test(q)) return { side, by }; return null; }
  async function rankAnswer(p, intent) {
    const out = $('aout');
    const shard = s => parseInt(s.split('/').filter(Boolean).pop().slice(-6), 16) % 40, slug = u => u.split('/').filter(Boolean).pop();
    const [N, S] = await Promise.all([fetch(CMB + '/h2h/names.json').then(r => r.json()), fetch(`${CMB}/h2h/${shard(p[1])}.json`).then(r => r.json())]);
    const me = S[slug(p[1])] || {};
    // side 'bat' = bowlers he faced (who troubled him); side 'bowl' = batters he bowled to (who dominated him / whom he dismissed)
    let side = intent.side;
    if (intent.by === 'outs' && side === 'bat' && !(me.bat || []).length) side = 'bowl';
    if (side === 'bowl' && !(me.bowl || []).length) side = 'bat';
    const rows = me[side] || [], min = intent.by === 'sr' ? 30 : 18;
    let list = rows.filter(r => r[1] >= min);
    const sr = r => 100 * r[2] / r[1];
    const youTroubled = side === 'bat' && intent.by === 'outs', youDismissed = side === 'bowl' && intent.by === 'outs';
    if (intent.by === 'outs') list.sort((x, y) => (y[3] - x[3]) || (youTroubled ? sr(x) - sr(y) : sr(y) - sr(x)));
    else if (intent.by === 'runs') list = list.filter(r => sr(r) >= 120).sort((x, y) => (y[2] - x[2]) || (x[3] - y[3]));
    else list.sort((x, y) => sr(y) - sr(x));
    list = list.slice(0, 5);
    const title = youTroubled ? `Bowlers who have troubled ${p[0]} most` : youDismissed ? `Batters ${p[0]} has dismissed most`
      : side === 'bowl' && intent.by === 'runs' ? `Batters who have dominated ${p[0]}` : side === 'bowl' ? `Batters who score fastest against ${p[0]}`
      : intent.by === 'runs' ? `Bowlers ${p[0]} has scored most against` : `Bowlers ${p[0]} scores fastest against`;
    const why = r => `${r[3]} dismissal${r[3] === 1 ? '' : 's'} in ${r[1]} balls · ${r[2]} runs at a strike rate of ${sr(r).toFixed(0)}`;
    out.innerHTML = `<div class="card acard"><h2 class="ahead">${esc(title)} <span>· career, all T20s</span></h2>`
      + (list.length ? `<ol class="alist">${list.map(r => `<li><a href="${N[r[0]][1]}">${esc(N[r[0]][0])}</a><span>${why(r)}</span></li>`).join('')}</ol>`
        : '<p class="aline">Not enough meetings to rank anyone yet.</p>')
      + `<p class="note">At least ${min} balls between them${intent.by === 'runs' ? ' and a strike rate of 120 or more' : ''}. `
      + `${intent.by === 'outs' ? 'Ranked by dismissals, then strike rate.' : intent.by === 'runs' ? 'Ranked by runs, then fewest dismissals.' : 'Ranked by strike rate.'} `
      + `Dismissals count only those credited to the bowler. <a href="${p[1]}#h2h">Full head-to-head list for ${esc(p[0])} →</a></p></div>`;
  }

  let META = {};
  function go() {
    const v = $('aq').value; history.replaceState(null, '', v ? '?q=' + encodeURIComponent(v) : location.pathname);
    answer(v).catch(() => { $('aout').innerHTML = '<div class="card"><p>Something went wrong looking that up. Try again.</p></div>'; });
  }
  META = { recent: document.body.dataset.recent || '', year: document.body.dataset.year || '' };
  const el = document.getElementById('ameta'); if (el) META = JSON.parse(el.textContent);
  $('af').onsubmit = e => { e.preventDefault(); go(); };
  document.querySelectorAll('.aex button').forEach(b => b.onclick = () => { $('aq').value = b.textContent; go(); });
  const q0 = new URLSearchParams(location.search).get('q'); if (q0) { $('aq').value = q0; go(); }
})();
