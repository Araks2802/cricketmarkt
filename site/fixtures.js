// CricketMarkt fixtures: a month calendar (or a list of days on phones), coloured by competition, from the JSON in #fxdata.
(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const D = JSON.parse($('fxdata').textContent), off = new Set();
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  const DOW = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const dmy = s => `${s.slice(8, 10)}-${s.slice(5, 7)}-${s.slice(0, 4)}`;
  const today = new Date(D.today + 'T00:00:00');
  let cur = new Date(today.getFullYear(), today.getMonth(), 1);
  const shown = () => D.items.filter(x => !off.has(x.c));
  const byDay = () => { const m = {}; shown().forEach((x, i) => (m[x.d] = m[x.d] || []).push(x)); return m; };
  // play-offs whose teams are not known yet: '<round>: teams TBC', drawn hollow
  const who = x => x.tb ? `${esc(x.r || 'Play-off')}: teams TBC` : `${esc(x.t1)} v ${esc(x.t2)}`;
  const tag = x => `<button type="button" class="fxm${x.res ? ' done' : ''}${x.tb ? ' tbc' : ''}" style="${x.tb ? `border:2px dashed ${x.k};color:${x.k}` : `background:${x.k}`}" data-i="${D.items.indexOf(x)}" title="${esc(x.c)}: ${who(x)}"><b>${esc(x.s)}</b>${who(x)}</button>`;

  function key() {
    $('fxkey').innerHTML = D.comps.map(([c, s, k]) => `<button type="button" data-c="${esc(c)}" class="${off.has(c) ? 'off' : ''}"><i style="background:${k}"></i>${esc(c)} <span class="note">${D.items.filter(x => x.c === c).length}</span></button>`).join('')
      || '<span class="note">No fixtures at the moment.</span>';
    $('fxkey').querySelectorAll('button').forEach(b => b.onclick = () => {
      const c = b.dataset.c, all = D.comps.map(x => x[0]);
      const onlyThis = off.size === all.length - 1 && !off.has(c);
      off.clear();
      if (!onlyThis) all.forEach(x => { if (x !== c) off.add(x); });     // show only this one; click it again to show all
      key(); draw();
    });
  }
  function draw() {
    const m = byDay(), y = cur.getFullYear(), mo = cur.getMonth();
    $('fxmonth').textContent = `${MONTHS[mo]} ${y}`;
    const first = new Date(y, mo, 1), start = new Date(first); start.setDate(1 - ((first.getDay() + 6) % 7));
    let h = DOW.map(d => `<div class="dow">${d}</div>`).join('');
    for (let k = 0; k < 42; k++) {
      const d = new Date(start); d.setDate(start.getDate() + k);
      if (k >= 35 && d.getMonth() !== mo) break;
      const s = iso(d), ms = m[s] || [];
      h += `<div class="day${d.getMonth() !== mo ? ' out' : ''}${s === D.today ? ' today' : ''}"><span class="dn">${d.getDate()}</span>${ms.map(tag).join('')}</div>`;
    }
    $('fxcal').innerHTML = h;
    // phones: a list of the days that have matches
    const days = Object.keys(m).sort();
    $('fxlist').innerHTML = days.map(s => `<h3 class="day">${s === D.today ? 'Today · ' : ''}${esc(new Date(s + 'T00:00:00').toLocaleDateString(undefined, { weekday: 'long' }))} ${dmy(s)}</h3>${m[s].map(tag).join('')}`).join('')
      || '<p class="note">No fixtures for these competitions.</p>';
    document.querySelectorAll('.fxm').forEach(b => b.onclick = () => open(D.items[+b.dataset.i]));
    const months = D.items.map(x => x.d.slice(0, 7)).sort();
    $('fxprev').disabled = !months.length || `${y}-${String(mo + 1).padStart(2, '0')}` <= months[0];
    $('fxnext').disabled = !months.length || `${y}-${String(mo + 1).padStart(2, '0')}` >= months[months.length - 1];
  }
  function open(x) {
    const p = $('fxpop');
    p.innerHTML = `<button type="button" class="x" aria-label="Close">×</button><div class="note"><i style="display:inline-block;width:10px;height:10px;border-radius:3px;background:${x.k}"></i> `
      + `${x.cl ? `<a href="${x.cl}">${esc(x.c)}</a>` : esc(x.c)}${x.r ? ' · ' + esc(x.r) : ''}</div><h3>${esc(x.t1)} v ${esc(x.t2)}</h3>`
      + (x.tb ? '<p class="note">Teams not decided yet: they fill in once the league stage ends.</p>' : '')
      + `<div>${esc(new Date(x.d + 'T00:00:00').toLocaleDateString(undefined, { weekday: 'long' }))} ${dmy(x.d)}${x.tm ? ' · ' + esc(x.tm) : ''}</div>`
      + (x.v ? `<div class="note">${esc(x.v)}</div>` : '')
      + (x.res ? `<p><b>${esc(x.res)}</b></p>` : '')
      + (x.sc.length ? `<div class="sbtns">${x.sc.map(([u, o]) => `<a href="${u}">Scout ${esc(o)}</a>`).join('')}</div>` : '')
      + `<p class="note" style="margin-top:12px"><a href="${x.src}" target="_blank" rel="noopener">Wikipedia page ↗</a></p>`;
    p.hidden = false;
    p.querySelector('.x').onclick = () => p.hidden = true;
  }
  document.addEventListener('keydown', e => { if (e.key === 'Escape') $('fxpop').hidden = true; });
  document.addEventListener('click', e => { const p = $('fxpop'); if (!p.hidden && !p.contains(e.target) && !e.target.closest('.fxm')) p.hidden = true; });
  $('fxprev').onclick = () => { cur = new Date(cur.getFullYear(), cur.getMonth() - 1, 1); draw(); };
  $('fxnext').onclick = () => { cur = new Date(cur.getFullYear(), cur.getMonth() + 1, 1); draw(); };
  $('fxtoday').onclick = () => { cur = new Date(today.getFullYear(), today.getMonth(), 1); draw(); };
  key(); draw();
})();
