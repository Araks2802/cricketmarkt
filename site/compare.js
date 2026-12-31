// CricketMarkt compare: two players, one period, from /compare.json (index) and /cmp/<shard>.json (each player's numbers).
// Per period: s = stats [matches, bat inns, runs, avg, SR, 50s, 100s, best, 4s, 6s, bowl inns, overs, wkts, econ, avg, SR, best, 4w]
//   x = splits {b_phase, b_btype, b_pace, w_phase, w_bhand}: rows [label index, balls, runs, outs|wkts, dots, 4s, 6s, par]
//   r = radar [batting, bowling]: [[value, percentile], ..., balls] or null
(function () {
  const $ = id => document.getElementById(id);
  const COL = ['#1a5fb4', '#e8590c'];
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  let META, bySlug = {}, byLabel = {}, cache = {}, view = 'b_phase';
  const label = r => `${r[0]}${r[2] ? ' (' + r[2] + ')' : ''}`;
  const shard = k => cache[k] || (cache[k] = fetch(`${window.CMB || ''}/cmp/${k}.json`).then(r => r.json()));
  const sgn = (v, d) => v === null || v === undefined ? '–' : (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(d);
  const num = d => v => v === null || v === undefined || v === '' ? '–' : typeof v === 'number' ? (d ? v.toFixed(d) : v.toLocaleString()) : esc(v);

  function radar(axes, series) {
    const W = 520, H = 300, cx = W / 2, cy = H / 2, R = 100, n = axes.length;
    const pt = (i, v) => { const a = -Math.PI / 2 + 2 * Math.PI * i / n; return [cx + R * v / 100 * Math.cos(a), cy + R * v / 100 * Math.sin(a)]; };
    let o = `<svg class="chart radar" viewBox="0 0 ${W} ${H}">`;
    for (const ring of [25, 50, 75, 100]) o += `<polygon points="${axes.map((_, i) => pt(i, ring).join(',')).join(' ')}" fill="none" stroke="#e3e8ef"/>`;
    axes.forEach((a, i) => {
      const [x, y] = pt(i, 100), [lx, ly] = pt(i, 120);
      o += `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="#e3e8ef"/>`;
      const anchor = Math.abs(lx - cx) < 8 ? 'middle' : lx > cx ? 'start' : 'end';
      const w = a.split(' '), h = Math.ceil(w.length / 2), lines = w.length > 2 ? [w.slice(0, h).join(' '), w.slice(h).join(' ')] : [a];
      o += `<text x="${lx}" y="${ly + (ly > cy ? 8 : 0)}" text-anchor="${anchor}" class="v">${lines.map((l, k) => `<tspan x="${lx}" dy="${k ? 13 : 0}">${esc(l)}</tspan>`).join('')}</text>`;
    });
    series.forEach(({ vals, color }) => {
      if (!vals) return;
      o += `<polygon points="${vals.map((v, i) => pt(i, v === null ? 0 : Math.max(v, 2)).join(',')).join(' ')}" fill="${color}" fill-opacity=".16" stroke="${color}" stroke-width="2"/>`;
      vals.forEach((v, i) => { if (v !== null) { const [x, y] = pt(i, Math.max(v, 2)); o += `<circle cx="${x}" cy="${y}" r="3" fill="${color}"><title>${esc(axes[i])}: ${v}</title></circle>`; } });
    });
    return o + '</svg>';
  }

  // bold = the better of the two; best: 1 higher is better, -1 lower, 0 not compared
  function pairRow(lab, a, b, best, show) {
    const top = best && typeof a === 'number' && typeof b === 'number' && a !== b ? (best > 0 ? Math.max(a, b) : Math.min(a, b)) : null;
    return `<tr><td>${lab}</td>${[a, b].map(v => `<td class="n">${v === top ? '<b>' + show(v) + '</b>' : show(v)}</td>`).join('')}</tr>`;
  }
  // par for the period, from the phase splits: runs vs par per 100 balls (batting), runs saved per 4 overs (bowling)
  function par(p) {
    const sum = rows => (rows || []).reduce((a, r) => [a[0] + r[1], a[1] + r[2], a[2] + r[7]], [0, 0, 0]);
    const b = sum(p && p.x.b_phase), w = sum(p && p.x.w_phase);
    return [b[0] >= 30 ? 100 * (b[1] - b[2]) / b[0] : null, w[0] >= 30 ? 24 * (w[2] - w[1]) / w[0] : null];
  }
  function statsTable(ps, ds, part) {
    const g = i => ds.map(d => d ? d.s[i] : null), pr = ds.map(par);
    const R = [['sec', 'Batting'], ['Matches', 0, 1, 0], ['Innings', 1, 1, 0], ['Runs', 2, 1, 0], ['Average', 3, 1, 1], ['Strike rate', 4, 1, 1], ['50s', 5, 1, 0], ['100s', 6, 1, 0],
      ['Highest score', 7, 0, 0], ['4s', 8, 1, 0], ['6s', 9, 1, 0], ['par', 'Runs vs par per 100 balls', 0, 1, 1],
      ['sec', 'Bowling'], ['Innings', 10, 1, 0], ['Overs', 11, 0, 0], ['Wickets', 12, 1, 0], ['Economy', 13, -1, 2], ['Average', 14, -1, 1], ['Strike rate', 15, -1, 1],
      ['Best', 16, 0, 0], ['4+ wickets', 17, 1, 0], ['par', 'Runs saved per 4 overs vs par', 1, 1, 2]];
    const head = `<tr><th></th>${ps.map((p, k) => `<th class="n"><a href="${window.CMB || ''}/players/${p[1]}/" style="color:${COL[k]}">${esc(p[0])}</a><div class="note" style="text-transform:none;font-weight:400">${esc(p[3] || p[2])}</div></th>`).join('')}</tr>`;
    const cut = R.findIndex((x, i) => i > 0 && x[0] === 'sec'), rows = part === 0 ? R.slice(1, cut) : R.slice(cut + 1);
    const body = rows.map(r => r[0] === 'sec' ? `<tr class="sub"><td colspan="3">${r[1]}</td></tr>`
      : r[0] === 'par' ? pairRow(r[1], pr[0][r[2]], pr[1][r[2]], r[3], v => sgn(v, r[4]))
      : pairRow(r[0], ...g(r[1]), r[2], num(r[3]))).join('');
    return `<div class="scroll"><table class="sbs"><thead>${head}</thead><tbody>${body}</tbody></table></div>`;
  }
  function radars(ds, per, only) {
    let o = '';
    [['Batting', META.bat, 0], ['Bowling', META.bowl, 1]].filter(x => x[2] === only).forEach(([t, axes, i]) => {
      const g = ds.map(d => d && d.r[i]);
      if (!g.some(Boolean)) return;
      const few = g.map((x, k) => x ? '' : `<span style="color:${COL[k]}">${esc(PS[k][0])}: too few balls</span>`).filter(Boolean);
      const grp = g.filter(Boolean).map((x, k) => x.length > axes.length + 1 ? `${x[axes.length + 2].toLocaleString()} ${x[axes.length + 1]}` : '');
      const same = new Set(grp).size === 1;
      o += `<div class="rad"><span class="note">Percentile within ${same ? grp[0] : grp.join(' and ')} (100 = best)${same ? '' : '. Different groups: read the numbers, not just the shapes'}</span> ${few.join(' ')}`
        + radar(axes.map(a => a[0]), g.map((x, k) => ({ vals: x ? x.slice(0, axes.length).map(v => v[1]) : null, color: COL[k] }))) + '</div>';
    });
    return o || `<p class="note" style="margin-top:12px">No radar: neither player has ${META.min[per]}+ balls ${only ? 'bowled' : 'faced'} in this period.</p>`;
  }
  const VIEWS = [['b_phase', 'Batting by phase', 'phase'], ['b_pace', 'Batting against pace and spin', 'pace'], ['b_btype', 'Batting against each bowling type', 'btype'],
                 ['w_phase', 'Bowling by phase', 'phase'], ['w_bhand', 'Bowling to right- and left-handers', 'bhand'],
                 ['w_posg', 'Bowling to openers, middle order and finishers', 'posg']];
  function splits(ps, ds) {
    const [sb, sw] = shows(ds), avail = VIEWS.filter(x => x[0][0] === 'b' ? sb : sw);
    if (!avail.length) return '';
    if (!avail.some(x => x[0] === view)) view = avail[0][0];
    const v = VIEWS.find(x => x[0] === view), labs = META.labels[v[2]], bat = view[0] === 'b';
    const A = ds.map(d => { const m = {}; ((d && d.x[view]) || []).forEach(r => m[r[0]] = r); return m; });
    // [heading, value, better (1 high / -1 low / 0), decimals, signed?]
    const cols = bat ? [['Balls', r => r[1], 0, 0], ['Runs', r => r[2], 0, 0], ['SR', r => 100 * r[2] / r[1], 1, 1], ['Avg', r => r[3] ? r[2] / r[3] : null, 1, 1],
                        ['Dot %', r => 100 * r[4] / r[1], -1, 1], ['vs par /100b', r => 100 * (r[2] - r[7]) / r[1], 1, 1, 1]]
                     : [['Overs', r => r[1], 0, 0], ['Wkts', r => r[3], 0, 0], ['Econ', r => 6 * r[2] / r[1], -1, 2], ['Balls/wkt', r => r[3] ? r[1] / r[3] : null, -1, 1],
                        ['Dot %', r => 100 * r[4] / r[1], 1, 1], ['Saved /4 ov', r => 24 * (r[7] - r[2]) / r[1], 1, 2, 1]];
    const val = (c, r) => r && r[1] > 0 ? c[1](r) : null;
    const show = (c, x) => x === null ? '–' : c[4] ? sgn(x, c[3]) : c[0] === 'Overs' ? `${Math.floor(x / 6)}${x % 6 ? '.' + (x % 6) : ''}` : c[3] ? x.toFixed(c[3]) : x.toLocaleString();
    // one column per stat, the two players next to each other under it: read across a row to compare
    const ini = p => p[0].split(' ').map(w => w[0]).join('').slice(0, 3);
    const head = `<tr><th></th>${cols.map(c => `<th class="n sg" colspan="2">${c[0]}</th>`).join('')}</tr>`
      + `<tr><th></th>${cols.map(() => ps.map((p, k) => `<th class="n pk${k}" title="${esc(p[0])}">${esc(ini(p))}</th>`).join('')).join('')}</tr>`;
    const order = labs.map((_, i) => i).filter(i => A.some(m => m[i]));
    const body = order.map(i => `<tr><td>${esc(labs[i])}</td>` + cols.map(c => {
      const v = A.map(m => val(c, m[i])), few = A.map(m => m[i] && m[i][1] < 30);
      const win = c[2] && v[0] !== null && v[1] !== null && v[0] !== v[1] && !few[0] && !few[1] ? ((c[2] > 0) === (v[0] > v[1]) ? 0 : 1) : -1;
      return v.map((x, k) => `<td class="n pk${k}${few[k] ? ' few' : ''}${win === k ? ' win' : ''}">${show(c, x)}</td>`).join('');
    }).join('') + '</tr>').join('');
    const legend = ps.map((p, k) => `<span class="pk${k}"><b>${esc(ini(p))}</b> = ${esc(p[0])}</span>`).join(' · ');
    return `<div class="card"><h2>Splits <select id="cv" class="seasonpick">${avail.map(x => `<option value="${x[0]}"${x[0] === view ? ' selected' : ''}>${x[1]}</option>`).join('')}</select></h2>`
      + (order.length ? `<p class="note">${legend}. The better figure in each pair is highlighted.</p><div class="scroll"><table class="splits"><thead>${head}</thead><tbody>${body}</tbody></table></div><p class="note">Grey = fewer than 30 balls, too few to read much into. `
        + `${bat ? 'Balls faced exclude wides.' : 'Overs count legal balls; runs include wides and no-balls.'}</p>`
        : '<p class="note">Neither player has balls of this kind in this period.</p>') + '</div>';
  }
  // show batting or bowling only if one of the two players has done enough of it in this period (two batters: no bowling card)
  const balls = (d, k) => ((d && d.x[k]) || []).reduce((a, r) => a + r[1], 0);
  const MIN_SHOW = 60;
  const shows = ds => [ds.some(d => balls(d, 'b_phase') >= MIN_SHOW), ds.some(d => balls(d, 'w_phase') >= MIN_SHOW)];
  function cards(ps, ds, per) {
    const [bat, bowl] = shows(ds);
    const c = [bat && `<div class="card"><h2>Batting</h2>${statsTable(ps, ds, 0)}${radars(ds, per, 0)}</div>`,
               bowl && `<div class="card"><h2>Bowling</h2>${statsTable(ps, ds, 1)}${radars(ds, per, 1)}</div>`].filter(Boolean);
    if (!c.length) return '<div class="card"><p class="note">Neither player has 60+ balls in this period.</p></div>';
    return c.length === 2 ? `<div class="cmpgrid">${c.join('')}</div>` : `<div class="cmp1">${c[0]}</div>`;
  }
  let token = 0, PS = [];
  async function draw() {
    const ps = [0, 1].map(k => byLabel[$('c' + k).value]).filter(Boolean), per = $('cp').value, my = ++token;
    const u = new URLSearchParams(); if (ps.length) u.set('p', ps.map(p => p[1]).join(',')); if (per !== 'career') u.set('r', per);
    history.replaceState(null, '', '?' + u.toString());
    [0, 1].forEach(k => $('c' + k).style.borderColor = byLabel[$('c' + k).value] ? COL[k] : '');
    if (ps.length < 2) { $('cout').innerHTML = `<div class="card"><p class="note">${ps.length ? 'Now pick a second player.' : 'Type two player names above.'}</p></div>`; return; }
    const ds = await Promise.all(ps.map(p => shard(p[4]).then(s => (s[p[1]] || {})[per] || null)));
    if (my !== token) return;
    PS = ps;
    const none = ps.filter((p, k) => !ds[k]).map(p => esc(p[0]));
    $('cout').innerHTML = (none.length ? `<div class="warn">${none.join(' and ')} did not play in this period.</div>` : '')
      + cards(ps, ds, per) + splits(ps, ds);
    $('cv').onchange = e => { view = e.target.value; draw(); };
  }

  fetch((window.CMB || '') + '/compare.json').then(r => r.json()).then(d => {
    META = d.meta;
    d.players.forEach(r => { bySlug[r[1]] = r; byLabel[label(r)] = r; });
    $('cl').innerHTML = d.players.map(r => `<option value="${esc(label(r))}">`).join('');
    $('cp').innerHTML = META.periods.map(p => `<option value="${p[0]}">${esc(p[1])}</option>`).join('');
    const q = new URLSearchParams(location.search);
    (q.get('p') || '').split(',').filter(s => bySlug[s]).slice(0, 2).forEach((s, k) => $('c' + k).value = label(bySlug[s]));
    if (q.get('r') && META.periods.some(p => p[0] === q.get('r'))) $('cp').value = q.get('r');
    [0, 1].forEach(k => { $('c' + k).addEventListener('change', draw); $('c' + k).addEventListener('input', () => { const v = $('c' + k).value; if (!v || byLabel[v]) draw(); }); });
    $('cp').addEventListener('change', draw);
    draw();
  });
})();
