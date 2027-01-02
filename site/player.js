// CricketMarkt player page: tabs, and the Matchups table (filters and splits the rows in #mud).
(function () {
  // ---- tabs: #overview, #matchups ... in the address bar, so a tab can be linked and Back works
  const tabs = [...document.querySelectorAll('.tabs a[data-t]')], panels = [...document.querySelectorAll('section.tp')];
  function show(t) {
    if (!panels.some(p => p.dataset.t === t)) t = panels.length ? panels[0].dataset.t : '';
    panels.forEach(p => p.classList.toggle('on', p.dataset.t === t));
    tabs.forEach(a => a.classList.toggle('on', a.dataset.t === t));
  }
  tabs.forEach(a => a.addEventListener('click', e => { e.preventDefault(); history.replaceState(null, '', '#' + a.dataset.t); show(a.dataset.t); }));
  window.addEventListener('hashchange', () => show(location.hash.slice(1)));
  show(location.hash.slice(1));

  // ---- matchups
  const el = document.getElementById('mud'); if (!el) return;
  const D = JSON.parse(el.textContent), F = document.getElementById('muf'), T = document.getElementById('mut');
  const roles = ['bat', 'bowl'].filter(k => D[k]);
  const st = { role: roles[0], year: '', comp: '', opp: '', phase: '', split: 'type' };
  const sel = (id, label, opts) => `<label>${label} <select data-k="${id}">${opts.map(([v, t]) => `<option value="${v}"${String(st[id]) === String(v) ? ' selected' : ''}>${t}</option>`).join('')}</select></label>`;
  function rowsNow() { return D[st.role]; }
  function controls() {
    const R = rowsNow();
    const years = [...new Set(R.map(r => r[1]))].sort((a, b) => b - a);
    const used = i => [...new Set(R.map(r => r[i]))];
    const comps = used(0).map(i => [i, D.c[i]]).sort((a, b) => a[1].localeCompare(b[1]));
    const opps = used(3).map(i => [i, D.o[i]]).sort((a, b) => a[1].localeCompare(b[1]));
    const other = st.role === 'bat' ? 'Bowling type' : 'Batter hand';
    F.innerHTML = (roles.length > 1 ? sel('role', 'Show', [['bat', 'Batting'], ['bowl', 'Bowling']]) : '')
      + sel('year', 'Years', [['', 'Career'], ['last2', `${D.y - 1} and ${D.y}`], ...years.map(y => [y, y])])
      + sel('comp', 'Competition', [['', 'All'], ...comps])
      + sel('opp', 'Against', [['', 'All teams'], ...opps])
      + sel('phase', 'Phase', [['', 'Whole innings'], ...D.p.map((p, i) => [i, p])])
      + sel('split', 'Split by', [['type', other], ['phase', 'Phase'], ['opp', 'Opponent'], ['comp', 'Competition'], ['year', 'Year']]);
    F.querySelectorAll('select').forEach(s => s.onchange = () => {
      st[s.dataset.k] = s.value;
      if (s.dataset.k === 'role') { st.comp = st.opp = ''; controls(); }
      draw();
    });
  }
  const f1 = v => v.toFixed(1), f2 = v => v.toFixed(2), n = v => v.toLocaleString();
  function draw() {
    const bat = st.role === 'bat';
    const ok = r => (!st.year || (st.year === 'last2' ? r[1] >= D.y - 1 : r[1] === +st.year)) && (st.comp === '' || r[0] === +st.comp)
      && (st.opp === '' || r[3] === +st.opp) && (st.phase === '' || r[2] === +st.phase);
    const keyOf = { type: r => r[4], phase: r => r[2], opp: r => r[3], comp: r => r[0], year: r => r[1] }[st.split];
    const nameOf = { type: k => (bat ? D.t : D.h)[k], phase: k => D.p[k], opp: k => D.o[k], comp: k => D.c[k], year: k => String(k) }[st.split];
    const g = new Map(), tot = [0, 0, 0, 0, 0, 0];
    for (const r of rowsNow()) {
      if (!ok(r)) continue;
      const k = keyOf(r); if (!g.has(k)) g.set(k, [0, 0, 0, 0, 0, 0]);
      const a = g.get(k); for (let i = 0; i < 6; i++) { a[i] += r[5 + i]; tot[i] += r[5 + i]; }
    }
    // batting a = [balls, runs, dots, 4s, 6s, outs]; bowling a = [balls, runs, wkts, dots, 4s, 6s]
    let list = [...g.entries()];
    if (st.split === 'year') list.sort((x, y) => y[0] - x[0]);
    else if (st.split === 'phase') list.sort((x, y) => x[0] - y[0]);
    else list.sort((x, y) => y[1][0] - x[1][0]);
    const head = bat ? ['', 'Balls', 'Runs', 'Outs', 'SR', 'Avg', 'Dot %', '4s', '6s', 'Bnd %', '']
                     : ['', 'Overs', 'Runs', 'Wkts', 'Econ', 'Avg', 'Balls/wkt', 'Dot %', '4s', '6s', ''];
    const best = list.length ? Math.max(...list.map(([, a]) => a[0] ? (bat ? 100 * a[1] / a[0] : 6 * a[1] / a[0]) : 0)) : 1;
    const line = (label, a, total) => {
      const b = a[0];
      const cells = bat
        ? [n(b), n(a[1]), n(a[5]), b ? f1(100 * a[1] / b) : '', a[5] ? f1(a[1] / a[5]) : '', b ? f1(100 * a[2] / b) : '', n(a[3]), n(a[4]), b ? f1(100 * (a[3] + a[4]) / b) : '']
        : [`${Math.floor(b / 6)}${b % 6 ? '.' + (b % 6) : ''}`, n(a[1]), n(a[2]), b ? f2(6 * a[1] / b) : '', a[2] ? f1(a[1] / a[2]) : '', a[2] ? f1(b / a[2]) : '', b ? f1(100 * a[3] / b) : '', n(a[4]), n(a[5])];
      const v = b ? (bat ? 100 * a[1] / b : 6 * a[1] / b) : 0;
      const bar = total ? '' : `<div class="mini"><i style="width:${Math.min(100, 100 * v / (best || 1)).toFixed(0)}%;background:${bat ? '#1a5fb4' : '#e0574f'}"></i></div>`;
      const few = !total && b < 30 ? ' class="few" title="fewer than 30 balls"' : '';
      return `<tr${total ? ' class="tot"' : few}><td>${label}</td>${cells.map(c => `<td class="n">${c}</td>`).join('')}<td>${bar}</td></tr>`;
    };
    T.innerHTML = `<thead><tr>${head.map((h, i) => `<th class="${i && i < head.length - 1 ? 'n' : ''}">${h}</th>`).join('')}</tr></thead><tbody>`
      + (list.length ? list.map(([k, a]) => line(nameOf(k), a, false)).join('') + line('Total', tot, true)
                     : `<tr><td colspan="${head.length}" class="note">No balls match these filters.</td></tr>`) + '</tbody>';
  }
  controls(); draw();
})();

// ---- head to head: loads when the tab is first opened
(function () {
  const box = document.getElementById('h2h'); if (!box) return;
  const CMB = window.CMB || '';
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const norm = s => (s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  let loaded = false, N, D, side, sort = 'b';
  // row: [opponent, balls, runs, outs, dots, 4s, 6s, last year]
  const SORTS = { b: ['Most balls', r => r[1], 1], r: ['Most runs', r => r[2], 1], o: ['Most dismissals', r => r[3], 1],
                  hi: ['Highest strike rate (12+ balls)', r => r[1] >= 12 ? r[2] / r[1] : null, 1], lo: ['Lowest strike rate (12+ balls)', r => r[1] >= 12 ? r[2] / r[1] : null, 0],
                  rec: ['Most recent', r => r[7] * 1e4 + r[1], 1] };
  function card(r) {
    const sr = r[1] ? (100 * r[2] / r[1]).toFixed(1) : '–', avg = r[3] ? (r[2] / r[3]).toFixed(1) : '–';
    const bpd = r[3] ? Math.round(r[1] / r[3]) : null;
    const k = [['Balls', r[1]], ['Runs', r[2]], ['Out', r[3]], ['Strike rate', sr], ['Average', avg], ['Dot %', r[1] ? (100 * r[4] / r[1]).toFixed(0) + '%' : '–'], ['4s', r[5]], ['6s', r[6]]];
    const who = side === 'bat' ? `against ${esc(N[r[0]][0])}` : `bowling to ${esc(N[r[0]][0])}`;
    return `<div class="h2hcard"><b>${who}</b> <a class="note" href="${N[r[0]][1]}">profile →</a> <span class="note">· last met ${r[7]}${bpd ? ` · a dismissal every ${bpd} balls` : ''}</span>`
      + `<div class="kpis">${k.map(([l, v]) => `<div class="kpi"><b>${v}</b><span>${l}</span></div>`).join('')}</div></div>`;
  }
  function draw() {
    const rows = D[side] || [], q = norm(box.querySelector('#hq').value).trim();
    const hit = q ? rows.filter(r => norm(N[r[0]][0]).includes(q)).sort((a, b) => b[1] - a[1]) : [];
    const [, f, desc] = SORTS[sort];
    const list = rows.filter(r => f(r) !== null).sort((a, b) => desc ? f(b) - f(a) : f(a) - f(b)).slice(0, 25);
    const opp = side === 'bat' ? 'Bowler' : 'Batter';
    const table = `<div class="scroll"><table><thead><tr><th>${opp}</th><th class="n">Balls</th><th class="n">Runs</th><th class="n">Out</th><th class="n">SR</th><th class="n">Dot %</th><th class="n">4s</th><th class="n">6s</th><th class="n">Last met</th></tr></thead><tbody>`
      + list.map(r => `<tr><td><a href="${N[r[0]][1]}">${esc(N[r[0]][0])}</a></td><td class="n">${r[1]}</td><td class="n">${r[2]}</td><td class="n">${r[3]}</td><td class="n">${(100 * r[2] / r[1]).toFixed(1)}</td><td class="n">${(100 * r[4] / r[1]).toFixed(0)}</td><td class="n">${r[5]}</td><td class="n">${r[6]}</td><td class="n">${r[7]}</td></tr>`).join('')
      + '</tbody></table></div>';
    box.querySelector('#hout').innerHTML = (q ? (hit.length ? hit.slice(0, 3).map(card).join('') : '<p class="note">No matchup with that name.</p>') : '')
      + `<p class="note">${rows.length.toLocaleString()} ${side === 'bat' ? 'bowlers faced' : 'batters bowled to'}. Showing ${SORTS[sort][0].toLowerCase()}.</p>` + table;
  }
  function start() {
    if (loaded) return; loaded = true;
    Promise.all([fetch(`${CMB}/h2h/names.json`).then(r => r.json()), fetch(`${CMB}/h2h/${box.dataset.shard}.json`).then(r => r.json())]).then(([n, s]) => {
      N = n; D = s[box.dataset.slug] || {};
      side = (D.bat || []).length >= (D.bowl || []).length ? 'bat' : 'bowl';
      const sides = ['bat', 'bowl'].filter(k => (D[k] || []).length);
      box.innerHTML = '<div class="filters">'
        + (sides.length > 1 ? `<select id="hs"><option value="bat">Batting: against bowlers</option><option value="bowl">Bowling: against batters</option></select>` : '')
        + `<input id="hq" type="search" placeholder="Type a ${side === 'bat' ? 'bowler' : 'player'}'s name, e.g. ${side === 'bat' ? 'Bumrah' : 'Kohli'}"><select id="ho">${Object.entries(SORTS).map(([k, v]) => `<option value="${k}">${v[0]}</option>`).join('')}</select></div><div id="hout"></div>`;
      const hs = box.querySelector('#hs'); if (hs) { hs.value = side; hs.onchange = () => { side = hs.value; draw(); }; }
      box.querySelector('#hq').oninput = draw; box.querySelector('#ho').onchange = e => { sort = e.target.value; draw(); };
      draw();
    });
  }
  const sec = box.closest('section.tp');
  const check = () => { if (!sec || sec.classList.contains('on')) start(); };
  document.querySelectorAll('.tabs a[data-t]').forEach(a => a.addEventListener('click', () => setTimeout(check, 0)));
  window.addEventListener('hashchange', () => setTimeout(check, 0)); check();
})();
