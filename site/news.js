// CricketMarkt news: headlines grouped by day, with competition chips, country, publisher and text/player filters, from /news.json.
// Item: [title, link, source, ISO date-time (UTC), summary, [competitions], [countries], [[player name, url], ...]]
(function () {
  const $ = id => document.getElementById(id);
  const norm = s => (s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const SRC = { 'ESPNcricinfo': '#0a5bd8', 'BBC Sport': '#b80000', 'The Guardian': '#052962', 'Sky Sports': '#d0021b', 'ABC Australia': '#111', 'The Hindu': '#1d3f8a', 'Indian Express': '#0b5e5c' };
  let items = [], view = [], shown = 40, chip = '';
  const p2 = n => String(n).padStart(2, '0');
  const day = iso => { const d = new Date(iso); return `${d.toLocaleDateString(undefined, { weekday: 'long' })} ${p2(d.getDate())}-${p2(d.getMonth() + 1)}-${d.getFullYear()}`; };
  function dayLabel(iso) {
    const d = new Date(iso), t = new Date(); const k = x => x.toDateString();
    if (k(d) === k(t)) return 'Today'; t.setDate(t.getDate() - 1); if (k(d) === k(t)) return 'Yesterday';
    return day(iso);
  }
  function apply() {
    const q = norm($('nq').value).trim(), n = $('nn').value, s = $('ns').value;
    view = items.filter(it => (!chip || it[5].includes(chip)) && (!n || it[6].includes(n)) && (!s || it[2] === s)
      && (!q || norm(it[0] + ' ' + it[4] + ' ' + it[7].map(p => p[0]).join(' ')).includes(q)));
    shown = 40; draw();
    const u = new URLSearchParams(); if (q) u.set('q', $('nq').value.trim()); if (chip) u.set('c', chip); if (n) u.set('n', n); if (s) u.set('s', s);
    history.replaceState(null, '', u.toString() ? '?' + u : location.pathname);
  }
  function draw() {
    let last = '', html = '';
    for (const it of view.slice(0, shown)) {
      const dl = dayLabel(it[3]);
      if (dl !== last) { html += `<h3 class="day">${esc(dl)}</h3>`; last = dl; }
      const sum = it[4] && it[4] !== it[0] ? (it[4].length > 200 ? it[4].slice(0, 200).replace(/\s+\S*$/, '') + '…' : it[4]) : '';
      const who = it[7].map(p => `<a class="pchip" href="${p[1]}">${esc(p[0])}</a>`).join('');
      const tags = it[5].map(t => `<span class="tag">${esc(t)}</span>`).join('');
      const time = new Date(it[3]).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
      html += `<div class="item"><div class="src" style="background:${SRC[it[2]] || '#5d6b7c'}">${esc(it[2])}</div><div>`
        + `<a class="hl" href="${esc(it[1])}" target="_blank" rel="nofollow noopener">${esc(it[0])} <span class="ext">↗</span></a>`
        + (sum ? `<p>${esc(sum)}</p>` : '') + `<div class="meta">${time} ${tags}${who ? '<span class="who">' + who + '</span>' : ''}</div></div></div>`;
    }
    $('nl').innerHTML = html || '<p class="note">No headlines match these filters.</p>';
    $('nk').textContent = `${view.length.toLocaleString()} headline${view.length === 1 ? '' : 's'}${chip || $('nn').value || $('ns').value || $('nq').value ? ' match' : ''}`;
    $('nm').hidden = view.length <= shown;
  }
  function chips(comps) {
    const cnt = {}; items.forEach(it => it[5].forEach(c => cnt[c] = (cnt[c] || 0) + 1));
    $('nchips').innerHTML = [['', 'All', items.length], ...comps.filter(c => cnt[c]).map(c => [c, c, cnt[c]])]
      .map(([v, l, n]) => `<button type="button" data-c="${esc(v)}" class="${v === chip ? 'on' : ''}">${esc(l)} <span>${n}</span></button>`).join('');
    $('nchips').querySelectorAll('button').forEach(b => b.onclick = () => { chip = b.dataset.c; $('nchips').querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b)); apply(); });
  }
  function topPlayers() {
    const since = new Date(Date.now() - 7 * 864e5).toISOString(), m = {};
    items.filter(it => it[3] >= since).forEach(it => it[7].forEach(([n, u]) => { m[u] = m[u] || [n, u, 0]; m[u][2]++; }));
    const top = Object.values(m).sort((a, b) => b[2] - a[2]).slice(0, 12);
    $('ntop').innerHTML = top.map(([n, u, c]) => `<div><a href="#" data-n="${esc(n)}">${esc(n)}</a> <span class="note">${c} headline${c === 1 ? '' : 's'}</span> <a class="note" href="${u}">profile →</a></div>`).join('')
      || '<p class="note">No player tags this week.</p>';
    $('ntop').querySelectorAll('a[data-n]').forEach(a => a.onclick = e => { e.preventDefault(); $('nq').value = a.dataset.n; apply(); window.scrollTo(0, 0); });
  }
  fetch((window.CMB || '') + '/news.json').then(r => r.json()).then(d => {
    items = d.items;
    const count = i => { const m = {}; items.forEach(it => [].concat(it[i]).forEach(v => m[v] = (m[v] || 0) + 1)); return m; };
    const nc = count(6), sc = count(2);
    $('nn').innerHTML += Object.keys(nc).sort().map(c => `<option value="${esc(c)}">${esc(c)} (${nc[c]})</option>`).join('');
    $('ns').innerHTML += Object.keys(sc).sort().map(c => `<option value="${esc(c)}">${esc(c)} (${sc[c]})</option>`).join('');
    const q = new URLSearchParams(location.search);
    if (q.get('q')) $('nq').value = q.get('q'); if (q.get('n')) $('nn').value = q.get('n'); if (q.get('s')) $('ns').value = q.get('s'); chip = q.get('c') || '';
    chips(d.comps); topPlayers();
    ['nq', 'nn', 'ns'].forEach(id => $(id).addEventListener('input', apply));
    $('nm').onclick = () => { shown += 40; draw(); };
    apply();
  });
})();
