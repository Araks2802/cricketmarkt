// CricketMarkt Players tab: a filterable, sortable list of every player, from /players.json.
// Row: [name, url, country, matches, runs, strike rate, wickets, economy, last match, latest team, latest team's league, leagues (|-separated), latest IPL fee (crore), fee year]
(function () {
  const $ = id => document.getElementById(id);
  const norm = s => (s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  let rows = [], view = [], page = 0, sortCol = 3, sortDir = -1;
  const PER = 50, MS = {};
  // a drop-down of tick boxes: pick as many as you like; 'picked' is the set of ticked values (empty = all)
  function multi(box, values) {
    const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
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
  const cols = [['Player', 0, 's'], ['Country', 2, 's'], ['Latest team', 9, 's'], ['Matches', 3, 'n'], ['Runs', 4, 'n'], ['SR', 5, 'n'],
                ['Wkts', 6, 'n'], ['Econ', 7, 'n'], ['Last match', 8, 's'], ['Latest IPL fee', 12, 'n']];
  const fmt = (v, k) => v === null || v === undefined || v === '' ? '' : (k === 5 ? v.toFixed(1) : k === 7 ? v.toFixed(2) : k === 12 ? (v < 1 ? '₹' + Math.round(v * 100) + ' lakh' : '₹' + v.toFixed(2).replace(/\.00$/, '') + ' cr') : (typeof v === 'number' ? v.toLocaleString() : v));
  function apply() {
    const q = norm($('pq').value).trim(), c = MS.pc.picked, l = MS.pl.picked, a = $('pa').value, m = +$('pm').value || 0;
    const since = a ? new Date(Date.now() - (+a) * 864e5).toISOString().slice(0, 10) : '';
    view = rows.filter(r => (!q || norm(r[0]).includes(q)) && (!c.size || c.has(r[2])) && (!l.size || r[11].split('|').some(x => l.has(x))) && (!since || r[8] >= since) && r[3] >= m);
    const k = cols[sortCol][1], num = cols[sortCol][2] === 'n';
    view.sort((x, y) => { const p = x[k], q2 = y[k]; if (p === null || p === '') return 1; if (q2 === null || q2 === '') return -1; return (num ? p - q2 : String(p).localeCompare(String(q2))) * sortDir; });
    page = 0; draw();
  }
  function draw() {
    const head = cols.map((c, i) => `<th class="${c[2] === 'n' ? 'n' : ''}" data-i="${i}" style="cursor:pointer">${c[0]}${i === sortCol ? (sortDir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('');
    const body = view.slice(page * PER, page * PER + PER).map(r => '<tr>' + cols.map((c, i) => {
      const v = c[1] === 0 ? `<a href="${r[1]}">${r[0]}</a>` : c[1] === 9 ? (r[9] ? `${r[9]} <span class="note">${r[10]}</span>` : '') : c[1] === 12 ? (r[12] ? fmt(r[12], 12) + ` <span class="note">${r[13]}</span>` : '') : fmt(r[c[1]], c[1]);
      return `<td class="${c[2] === 'n' ? 'n' : ''}">${v}</td>`; }).join('') + '</tr>').join('');
    $('pt').innerHTML = `<thead><tr>${head}</tr></thead><tbody>${body}</tbody>`;
    const pages = Math.max(1, Math.ceil(view.length / PER));
    $('pn').textContent = `${view.length.toLocaleString()} players · page ${page + 1} of ${pages}`;
    $('pp').disabled = page === 0; $('px').disabled = page >= pages - 1;
    $('pt').querySelectorAll('th').forEach(th => th.onclick = () => { const i = +th.dataset.i; sortDir = i === sortCol ? -sortDir : (cols[i][2] === 'n' ? -1 : 1); sortCol = i; apply(); });
  }
  fetch('/players.json').then(r => r.json()).then(d => {
    rows = d;
    MS.pc = multi($('pc'), [...new Set(rows.map(r => r[2]).filter(Boolean))].sort());
    MS.pl = multi($('pl'), [...new Set(rows.flatMap(r => r[11].split('|')).filter(Boolean))].sort());
    ['pq', 'pa', 'pm'].forEach(id => $(id).addEventListener('input', apply));
    $('pp').onclick = () => { page--; draw(); window.scrollTo(0, 0); }; $('px').onclick = () => { page++; draw(); window.scrollTo(0, 0); };
    apply();
  });
})();
