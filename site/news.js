// CricketMarkt news: filter headlines by text or player, competition or format, country and source, from /news.json.
// Item: [title, link, source, date, summary, [competitions], [countries], [[player name, url], ...]]
(function () {
  const $ = id => document.getElementById(id);
  const norm = s => (s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  let items = [], view = [], shown = 50;
  function apply() {
    const q = norm($('nq').value).trim(), c = $('nc').value, n = $('nn').value, s = $('ns').value;
    view = items.filter(it => (!c || it[5].includes(c)) && (!n || it[6].includes(n)) && (!s || it[2] === s)
      && (!q || norm(it[0] + ' ' + it[4] + ' ' + it[7].map(p => p[0]).join(' ')).includes(q)));
    shown = 50; draw();
  }
  function draw() {
    $('nl').innerHTML = view.slice(0, shown).map(it => {
      const sum = it[4] && it[4] !== it[0] ? (it[4].length > 220 ? it[4].slice(0, 220).replace(/\s+\S*$/, '') + '…' : it[4]) : '';
      const who = it[7].map(p => `<a href="${p[1]}">${esc(p[0])}</a>`).join(', ');
      const tags = it[5].map(t => `<span class="tag">${esc(t)}</span>`).join('');
      return `<div><a href="${esc(it[1])}" target="_blank" rel="nofollow noopener">${esc(it[0])}</a>`
        + `<div class="meta">${esc(it[2])} · ${esc(it[3])}${who ? ' · ' + who : ''} ${tags}</div>${sum ? `<p>${esc(sum)}</p>` : ''}</div>`;
    }).join('') || '<p class="note">No headlines match these filters.</p>';
    $('nk').textContent = `${view.length.toLocaleString()} headline${view.length === 1 ? '' : 's'}`;
    $('nm').hidden = view.length <= shown;
  }
  fetch('/news.json').then(r => r.json()).then(d => {
    items = d.items;
    const count = (i) => { const m = {}; items.forEach(it => [].concat(it[i]).forEach(v => m[v] = (m[v] || 0) + 1)); return m; };
    const cc = count(5), nc = count(6), sc = count(2);
    $('nc').innerHTML += d.comps.filter(c => cc[c]).map(c => `<option value="${esc(c)}">${esc(c)} (${cc[c]})</option>`).join('');
    $('nn').innerHTML += Object.keys(nc).sort().map(c => `<option value="${esc(c)}">${esc(c)} (${nc[c]})</option>`).join('');
    $('ns').innerHTML += Object.keys(sc).sort().map(c => `<option value="${esc(c)}">${esc(c)} (${sc[c]})</option>`).join('');
    const q = new URLSearchParams(location.search); if (q.get('q')) $('nq').value = q.get('q');
    ['nq', 'nc', 'nn', 'ns'].forEach(id => $(id).addEventListener('input', apply));
    $('nm').onclick = () => { shown += 50; draw(); };
    apply();
  });
})();
