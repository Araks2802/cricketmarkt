// CricketMarkt compare: two players, radar charts of their percentiles, from /compare.json.
// Player row: [name, slug, country, recent bat, recent bowl, career bat, career bowl]; each group is [[value, percentile], ..., balls] or null.
(function () {
  const $ = id => document.getElementById(id);
  const COL = ['#1a5fb4', '#e8590c'];
  let P = [], META, bySlug = {}, byLabel = {};
  const label = r => `${r[0]}${r[2] ? ' (' + r[2] + ')' : ''}`;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const fmt = (lab, v) => v === null ? '–' : /Economy|economy/.test(lab) ? v.toFixed(2) : /Boundary|Dot/.test(lab) ? v.toFixed(1) + '%' : v.toFixed(1);

  function radar(axes, series) {
    const W = 500, H = 360, cx = W / 2, cy = H / 2, R = 125, n = axes.length, c = cx;
    const pt = (i, v) => { const a = -Math.PI / 2 + 2 * Math.PI * i / n; return [cx + R * v / 100 * Math.cos(a), cy + R * v / 100 * Math.sin(a)]; };
    let o = `<svg class="chart radar" viewBox="0 0 ${W} ${H}">`;
    for (const ring of [25, 50, 75, 100]) o += `<polygon points="${axes.map((_, i) => pt(i, ring).join(',')).join(' ')}" fill="none" stroke="#e3e8ef"/>`;
    axes.forEach((a, i) => {
      const [x, y] = pt(i, 100), [lx, ly] = pt(i, 118);
      o += `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="#e3e8ef"/>`;
      const anchor = Math.abs(lx - c) < 8 ? 'middle' : lx > c ? 'start' : 'end';
      const words = a.split(' '), half = Math.ceil(words.length / 2);
      const lines = words.length > 2 ? [words.slice(0, half).join(' '), words.slice(half).join(' ')] : [a];
      o += `<text x="${lx}" y="${ly + (ly > cy ? 8 : 0)}" text-anchor="${anchor}" class="v">${lines.map((l, k) => `<tspan x="${lx}" dy="${k ? 13 : 0}">${esc(l)}</tspan>`).join('')}</text>`;
    });
    series.forEach(({ vals, color }) => {
      if (!vals) return;
      const pts = vals.map((v, i) => pt(i, v === null ? 0 : Math.max(v, 2)).join(',')).join(' ');
      o += `<polygon points="${pts}" fill="${color}" fill-opacity=".18" stroke="${color}" stroke-width="2"/>`;
      vals.forEach((v, i) => { if (v !== null) { const [x, y] = pt(i, Math.max(v, 2)); o += `<circle cx="${x}" cy="${y}" r="3" fill="${color}"/>`; } });
    });
    return o + '</svg>';
  }

  function block(title, axes, ga, gb, a, b, n) {
    if (!ga && !gb) return `<div class="card"><h2>${title}</h2><p class="note">Neither player has enough balls for this group.</p></div>`;
    const pc = g => g ? g.slice(0, axes.length).map(x => x[1]) : null;
    const rows = axes.map(([lab], i) => `<tr><td>${esc(lab)}</td>`
      + [ga, gb].map((g, k) => g ? `<td class="n">${fmt(lab, g[i][0])}</td><td class="n"><b style="color:${COL[k]}">${g[i][1] === null ? '–' : g[i][1]}</b></td>` : '<td class="n">–</td><td class="n">–</td>').join('') + '</tr>').join('');
    const who = [a, b].map((p, k) => `<th class="n" colspan="2" style="color:${COL[k]}">${p ? esc(p[0]) : ''}</th>`).join('');
    const balls = [ga, gb].map((g, k) => `<td class="n" colspan="2">${g ? g[g.length - 1].toLocaleString() + ' balls' : 'too few balls'}</td>`).join('');
    return `<div class="card"><h2>${title} <span class="note">vs ${n.toLocaleString()} players</span></h2><div class="grid2"><div>${radar(axes.map(x => x[0]), [{ vals: pc(ga), color: COL[0] }, { vals: pc(gb), color: COL[1] }])}</div>`
      + `<div><div class="scroll"><table><thead><tr><th></th>${who}</tr><tr><th></th><th class="n">Value</th><th class="n">Pctl</th><th class="n">Value</th><th class="n">Pctl</th></tr></thead>`
      + `<tbody>${rows}<tr class="tot"><td>Sample</td>${balls}</tr></tbody></table></div></div></div></div>`;
  }

  function draw() {
    const a = byLabel[$('ca').value], b = byLabel[$('cb').value], per = $('cp').value, off = per === 'r' ? 3 : 5;
    const q = new URLSearchParams(); if (a) q.set('a', a[1]); if (b) q.set('b', b[1]); if (per === 'c') q.set('p', 'c');
    history.replaceState(null, '', '?' + q.toString());
    if (!a && !b) { $('cout').innerHTML = '<div class="card"><p class="note">Type two player names above.</p></div>'; return; }
    const head = `<div class="card legendbar">${[a, b].map((p, k) => p ? `<a href="/players/${p[1]}/" style="color:${COL[k]}"><i style="background:${COL[k]}"></i>${esc(label(p))}</a>` : '').join('')}</div>`;
    const n = META.n[per];
    $('cout').innerHTML = head + block('Batting', META.bat, a && a[off], b && b[off], a, b, n[0]) + block('Bowling', META.bowl, a && a[off + 1], b && b[off + 1], a, b, n[1]);
  }

  fetch('/compare.json').then(r => r.json()).then(d => {
    META = d.meta; P = d.players;
    P.forEach(r => { bySlug[r[1]] = r; byLabel[label(r)] = r; });
    $('cl').innerHTML = P.map(r => `<option value="${esc(label(r))}">`).join('');
    const q = new URLSearchParams(location.search);
    if (q.get('a') && bySlug[q.get('a')]) $('ca').value = label(bySlug[q.get('a')]);
    if (q.get('b') && bySlug[q.get('b')]) $('cb').value = label(bySlug[q.get('b')]);
    if (q.get('p') === 'c') $('cp').value = 'c';
    ['ca', 'cb', 'cp'].forEach(id => $(id).addEventListener('change', draw));
    ['ca', 'cb'].forEach(id => $(id).addEventListener('input', () => { if (byLabel[$(id).value]) draw(); }));
    draw();
  });
})();
