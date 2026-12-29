// CricketMarkt Players tab: a filterable, sortable list of every player, from /players.json.
// Row: [0 name, 1 url, 2 country, 3 matches, 4 runs, 5 SR, 6 wkts, 7 econ, 8 last match, 9 latest team, 10 its league, 11 leagues (|-separated),
//       12 latest IPL fee (crore), 13 fee year, 14 age, 15 role, 16 batting avg,
//       17 matches 12m, 18 runs 12m, 19 SR 12m, 20 avg 12m, 21 wkts 12m, 22 econ 12m, 23 balls faced 12m, 24 balls bowled 12m]
(function () {
  const $ = id => document.getElementById(id);
  const norm = s => (s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  let rows = [], view = [], page = 0, sortKey = 'm', sortDir = -1, quick = 'all';
  const PER = 50, MS = {};
  // a drop-down of tick boxes: pick as many as you like; 'picked' is the set of ticked values (empty = all)
  function multi(box, values) {
    const st = { picked: new Set() };
    box.innerHTML = `<button type="button" class="msb">${box.dataset.all}</button><div class="msp" hidden><input type="search" placeholder="Find">`
      + `<div class="msl">${values.map(v => `<label><input type="checkbox" value="${esc(v)}"> ${esc(v)}</label>`).join('')}</div>`
      + `<p><button type="button" class="msc">Clear</button></p></div>`;
    const btn = box.querySelector('.msb'), pan = box.querySelector('.msp');
    const label = () => { const n = st.picked.size; btn.textContent = !n ? box.dataset.all : n === 1 ? [...st.picked][0] : `${n} ${box.dataset.many}`; btn.classList.toggle('set', n > 0); };
    btn.onclick = () => { pan.hidden = !pan.hidden; if (!pan.hidden) pan.querySelector('input').focus(); };
    pan.querySelector('input[type=search]').oninput = e => { const q = norm(e.target.value); pan.querySelectorAll('.msl label').forEach(l => l.hidden = !norm(l.textContent).includes(q)); };
    pan.querySelectorAll('.msl input').forEach(cb => cb.onchange = () => { cb.checked ? st.picked.add(cb.value) : st.picked.delete(cb.value); label(); apply(); });
    pan.querySelector('.msc').onclick = () => { st.picked.clear(); pan.querySelectorAll('.msl input').forEach(cb => cb.checked = false); label(); apply(); };
    document.addEventListener('click', e => { if (!box.contains(e.target)) pan.hidden = true; });
    return st;
  }
  const yr = () => $('ps').value === 'y';
  // columns: [key, label, numeric?, value getter (career, 12 months)]
  const COLS = [
    ['name', 'Player', 0, r => r[0]], ['country', 'Country', 0, r => r[2]], ['role', 'Role', 0, r => r[15]], ['age', 'Age', 1, r => r[14]],
    ['team', 'Latest team', 0, r => r[9]],
    ['m', 'Matches', 1, r => yr() ? r[17] : r[3]], ['runs', 'Runs', 1, r => yr() ? r[18] : r[4]], ['avg', 'Avg', 1, r => yr() ? r[20] : r[16]],
    ['sr', 'SR', 1, r => yr() ? r[19] : r[5]], ['wkts', 'Wkts', 1, r => yr() ? r[21] : r[6]], ['econ', 'Econ', 1, r => yr() ? r[22] : r[7]],
    ['last', 'Last match', 0, r => r[8]], ['fee', 'Latest IPL fee', 1, r => r[12]]];
  const col = k => COLS.find(c => c[0] === k);
  const money = v => v < 1 ? '₹' + Math.round(v * 100) + ' lakh' : '₹' + v.toFixed(2).replace(/\.00$/, '') + ' cr';
  const QUICK = {
    all: () => ({ sort: 'm', dir: -1 }),
    runs12: () => ({ ps: 'y', sort: 'runs', dir: -1 }), wkts12: () => ({ ps: 'y', sort: 'wkts', dir: -1 }),
    sr12: () => ({ ps: 'y', sort: 'sr', dir: -1, test: r => r[23] >= 100 }), econ12: () => ({ ps: 'y', sort: 'econ', dir: 1, test: r => r[24] >= 120 }),
    young: () => ({ sort: 'm', dir: -1, pg: '23', pa: '730' }), fee: () => ({ sort: 'fee', dir: -1 })};
  let qtest = null;
  function setQuick(v) {
    quick = v; const q = QUICK[v]();
    $('ps').value = q.ps || 'c'; $('pg').value = q.pg || ''; $('pa').value = q.pa || ''; sortKey = q.sort; sortDir = q.dir; qtest = q.test || null;
    document.querySelectorAll('#pv button').forEach(b => b.classList.toggle('on', b.dataset.v === v));
    apply();
  }
  function apply() {
    const q = norm($('pq').value).trim(), c = MS.pc.picked, l = MS.pl.picked, a = $('pa').value, m = +$('pm').value || 0, role = $('pr').value, g = $('pg').value;
    const since = a ? new Date(Date.now() - (+a) * 864e5).toISOString().slice(0, 10) : '';
    const mi = yr() ? 17 : 3;
    view = rows.filter(r => (!q || norm(r[0]).includes(q)) && (!c.size || c.has(r[2])) && (!l.size || r[11].split('|').some(x => l.has(x)))
      && (!since || r[8] >= since) && r[mi] >= m && (!role || r[15] === role) && (!yr() || r[17] > 0)
      && (!g || (r[14] !== null && (g === '32+' ? r[14] >= 32 : r[14] <= +g))) && (!qtest || qtest(r)));
    const get = col(sortKey)[3], num = col(sortKey)[2];
    view.sort((x, y) => { const p = get(x), q2 = get(y); if (p === null || p === '' || p === undefined) return 1; if (q2 === null || q2 === '' || q2 === undefined) return -1;
      return (num ? p - q2 : String(p).localeCompare(String(q2))) * sortDir; });
    page = 0; draw();
  }
  function cell(c, r) {
    const v = c[3](r);
    if (c[0] === 'name') return `<a href="${r[1]}">${esc(r[0])}</a>`;
    if (c[0] === 'team') return r[9] ? `${esc(r[9])} <span class="note">${esc(r[10])}</span>` : '';
    if (c[0] === 'fee') return r[12] ? money(r[12]) + ` <span class="note">${r[13]}</span>` : '';
    if (v === null || v === undefined || v === '') return '';
    if (c[0] === 'sr' || c[0] === 'avg') return v.toFixed(1);
    if (c[0] === 'econ') return v.toFixed(2);
    return typeof v === 'number' ? v.toLocaleString() : esc(v);
  }
  function draw() {
    const head = COLS.map(c => `<th class="${c[2] ? 'n' : ''}" data-k="${c[0]}" style="cursor:pointer">${c[1]}${c[0] === sortKey ? (sortDir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('');
    const body = view.slice(page * PER, page * PER + PER).map((r, i) => `<tr><td class="n note">${page * PER + i + 1}</td>` + COLS.map(c => `<td class="${c[2] ? 'n' : ''}">${cell(c, r)}</td>`).join('') + '</tr>').join('');
    $('pt').innerHTML = `<thead><tr><th class="n">#</th>${head}</tr></thead><tbody>${body}</tbody>`;
    const pages = Math.max(1, Math.ceil(view.length / PER));
    $('pn').textContent = `${view.length.toLocaleString()} players · ${yr() ? 'stats for the last 12 months' : 'career stats'} · page ${page + 1} of ${pages}`;
    $('pp').disabled = page === 0; $('px').disabled = page >= pages - 1;
    $('pt').querySelectorAll('th[data-k]').forEach(th => th.onclick = () => { const k = th.dataset.k; sortDir = k === sortKey ? -sortDir : (col(k)[2] ? -1 : 1); sortKey = k; apply(); });
  }
  fetch('/players.json').then(r => r.json()).then(d => {
    rows = d;
    MS.pc = multi($('pc'), [...new Set(rows.map(r => r[2]).filter(Boolean))].sort());
    MS.pl = multi($('pl'), [...new Set(rows.flatMap(r => r[11].split('|')).filter(Boolean))].sort());
    ['pq', 'pa', 'pm', 'pr', 'pg', 'ps'].forEach(id => $(id).addEventListener('input', apply));
    document.querySelectorAll('#pv button').forEach(b => b.onclick = () => setQuick(b.dataset.v));
    $('pp').onclick = () => { page--; draw(); window.scrollTo(0, 0); }; $('px').onclick = () => { page++; draw(); window.scrollTo(0, 0); };
    apply();
  });
})();
