// CricketMarkt compare: up to four players side by side, plus radar charts of their percentiles, from /compare.json.
// Player row: [name, slug, country, role, recent bat, recent bowl, career bat, career bowl, stats, par]
//   radar groups: [[value, percentile], ..., balls] or null
//   stats: [matches, bat inns, runs, avg, SR, 50s, 100s, best, 4s, 6s, bowl inns, overs, wkts, econ, avg, SR, best, 4w,
//           24m matches, 24m runs, 24m avg, 24m SR, 24m wkts, 24m econ]
//   par: [24m runs vs par /100 balls, 24m runs saved /4 overs, career runs vs par, career runs saved]
(function () {
  const $ = id => document.getElementById(id);
  const COL = ['#1a5fb4', '#e8590c', '#2b8a3e', '#9c36b5'];
  let META, bySlug = {}, byLabel = {};
  const label = r => `${r[0]}${r[2] ? ' (' + r[2] + ')' : ''}`;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const fmt = (lab, v) => v === null ? '–' : /conomy/.test(lab) ? v.toFixed(2) : /Boundary|Dot/.test(lab) ? v.toFixed(1) + '%' : v.toFixed(1);

  function radar(axes, series) {
    const W = 500, H = 360, cx = W / 2, cy = H / 2, R = 125, n = axes.length;
    const pt = (i, v) => { const a = -Math.PI / 2 + 2 * Math.PI * i / n; return [cx + R * v / 100 * Math.cos(a), cy + R * v / 100 * Math.sin(a)]; };
    let o = `<svg class="chart radar" viewBox="0 0 ${W} ${H}">`;
    for (const ring of [25, 50, 75, 100]) o += `<polygon points="${axes.map((_, i) => pt(i, ring).join(',')).join(' ')}" fill="none" stroke="#e3e8ef"/>`;
    axes.forEach((a, i) => {
      const [x, y] = pt(i, 100), [lx, ly] = pt(i, 118);
      o += `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="#e3e8ef"/>`;
      const anchor = Math.abs(lx - cx) < 8 ? 'middle' : lx > cx ? 'start' : 'end';
      const words = a.split(' '), half = Math.ceil(words.length / 2);
      const lines = words.length > 2 ? [words.slice(0, half).join(' '), words.slice(half).join(' ')] : [a];
      o += `<text x="${lx}" y="${ly + (ly > cy ? 8 : 0)}" text-anchor="${anchor}" class="v">${lines.map((l, k) => `<tspan x="${lx}" dy="${k ? 13 : 0}">${esc(l)}</tspan>`).join('')}</text>`;
    });
    series.forEach(({ vals, color }) => {
      if (!vals) return;
      o += `<polygon points="${vals.map((v, i) => pt(i, v === null ? 0 : Math.max(v, 2)).join(',')).join(' ')}" fill="${color}" fill-opacity=".14" stroke="${color}" stroke-width="2"/>`;
      vals.forEach((v, i) => { if (v !== null) { const [x, y] = pt(i, Math.max(v, 2)); o += `<circle cx="${x}" cy="${y}" r="3" fill="${color}"/>`; } });
    });
    return o + '</svg>';
  }

  function radarBlock(title, axes, idx, ps, n) {
    const gs = ps.map(p => p[idx]);
    if (!gs.some(Boolean)) return `<div class="card"><h2>${title}</h2><p class="note">None of these players has enough balls for this chart.</p></div>`;
    const rows = axes.map(([lab], i) => `<tr><td>${esc(lab)}</td>` + gs.map((g, k) => g ? `<td class="n">${fmt(lab, g[i][0])} <b style="color:${COL[k]}">${g[i][1] === null ? '' : g[i][1]}</b></td>` : '<td class="n">–</td>').join('') + '</tr>').join('');
    return `<div class="card"><h2>${title} <span class="note">percentiles vs ${n.toLocaleString()} players</span></h2><div class="${ps.length > 2 ? 'stack1' : 'grid2'}"><div>`
      + radar(axes.map(x => x[0]), gs.map((g, k) => ({ vals: g ? g.slice(0, axes.length).map(x => x[1]) : null, color: COL[k] }))) + '</div>'
      + `<div class="scroll"><table><thead><tr><th></th>${ps.map((p, k) => `<th class="n" style="color:${COL[k]}">${esc(p[0])}</th>`).join('')}</tr></thead><tbody>${rows}`
      + `<tr class="tot"><td>Balls</td>${gs.map(g => `<td class="n">${g ? g[g.length - 1].toLocaleString() : 'too few'}</td>`).join('')}</tr></tbody></table></div>`
      + '<p class="note">Each cell: his figure, then his percentile in colour.</p></div></div>';
  }

  // side-by-side table: [label, getter, best: 1 high / -1 low / 0 none, decimals]
  const S = (i) => p => p[8][i], P = (i) => p => p[9][i];
  const ROWS = [
    ['Career', null],
    ['Matches', S(0), 1, 0],
    ['Batting', null, 'sub'], ['Innings', S(1), 1, 0], ['Runs', S(2), 1, 0], ['Average', S(3), 1, 1], ['Strike rate', S(4), 1, 1], ['50s', S(5), 1, 0], ['100s', S(6), 1, 0],
    ['Highest score', S(7), 0], ['4s', S(8), 1, 0], ['6s', S(9), 1, 0],
    ['Bowling', null, 'sub'], ['Innings', S(10), 1, 0], ['Overs', S(11), 0], ['Wickets', S(12), 1, 0], ['Economy', S(13), -1, 2], ['Average', S(14), -1, 1],
    ['Strike rate', S(15), -1, 1], ['Best', S(16), 0], ['4+ wickets', S(17), 1, 0],
    ['Runs vs par per 100 balls', P(2), 1, 1, 1], ['Runs saved per 4 overs vs par', P(3), 1, 2, 1],
    ['Last 24 months', null],
    ['Matches', S(18), 1, 0], ['Runs', S(19), 1, 0], ['Average', S(20), 1, 1], ['Strike rate', S(21), 1, 1], ['Wickets', S(22), 1, 0], ['Economy', S(23), -1, 2],
    ['Runs vs par per 100 balls', P(0), 1, 1, 1], ['Runs saved per 4 overs vs par', P(1), 1, 2, 1],
  ];
  function sideBySide(ps) {
    const head = `<tr><th></th>${ps.map((p, k) => `<th class="n"><a href="/players/${p[1]}/" style="color:${COL[k]}">${esc(p[0])}</a><div class="note" style="text-transform:none;font-weight:400">${esc(p[3] || p[2])}</div></th>`).join('')}</tr>`;
    const body = ROWS.map(([lab, get, best, dec, signed]) => {
      if (!get) return best === 'sub' ? `<tr class="sub"><td colspan="${ps.length + 1}">${lab}</td></tr>` : `<tr class="sec"><td colspan="${ps.length + 1}">${lab}</td></tr>`;
      const vals = ps.map(get);
      const nums = vals.filter(v => typeof v === 'number' && v !== null);
      const isNum = best !== 0 && nums.length > 1;
      const top = isNum ? (best > 0 ? Math.max(...nums) : Math.min(...nums)) : null;
      const show = v => v === null || v === '' || v === undefined ? '–' : typeof v === 'number' ? (signed ? (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(dec) : dec ? v.toFixed(dec) : v.toLocaleString()) : esc(v);
      // ignore zero 'best' values for counts (a batter with 0 wickets is not the 'best' economy)
      return `<tr><td>${lab}</td>${vals.map(v => `<td class="n">${isNum && v === top && v !== 0 ? `<b>${show(v)}</b>` : show(v)}</td>`).join('')}</tr>`;
    }).join('');
    return `<div class="card"><h2>Side by side</h2><div class="scroll"><table class="sbs"><thead>${head}</thead><tbody>${body}</tbody></table></div></div>`;
  }

  function picked() { return [0, 1, 2, 3].map(k => byLabel[$('c' + k).value]).filter(Boolean); }
  function draw() {
    const ps = picked(), per = $('cp').value, off = per === 'r' ? 4 : 6;
    const u = new URLSearchParams(); if (ps.length) u.set('p', ps.map(p => p[1]).join(',')); if (per === 'c') u.set('r', 'c');
    history.replaceState(null, '', '?' + u.toString());
    [0, 1, 2, 3].forEach(k => $('c' + k).style.borderColor = byLabel[$('c' + k).value] ? COL[ps.indexOf(byLabel[$('c' + k).value])] : '');
    if (!ps.length) { $('cout').innerHTML = '<div class="card"><p class="note">Type up to four player names above.</p></div>'; return; }
    const n = META.n[per];
    $('cout').innerHTML = sideBySide(ps) + radarBlock('Batting', META.bat, off, ps, n[0]) + radarBlock('Bowling', META.bowl, off + 1, ps, n[1]);
  }

  fetch('/compare.json').then(r => r.json()).then(d => {
    META = d.meta;
    d.players.forEach(r => { bySlug[r[1]] = r; byLabel[label(r)] = r; });
    $('cl').innerHTML = d.players.map(r => `<option value="${esc(label(r))}">`).join('');
    const q = new URLSearchParams(location.search);
    const list = (q.get('p') || [q.get('a'), q.get('b')].filter(Boolean).join(',')).split(',').filter(s => bySlug[s]).slice(0, 4);
    list.forEach((s, k) => $('c' + k).value = label(bySlug[s]));
    if (q.get('r') === 'c' || q.get('p') === 'c') $('cp').value = 'c';
    [0, 1, 2, 3].forEach(k => { $('c' + k).addEventListener('change', draw); $('c' + k).addEventListener('input', () => { const v = $('c' + k).value; if (!v || byLabel[v]) draw(); }); });
    $('cp').addEventListener('change', draw);
    draw();
  });
})();
