// CricketMarkt search: loads /search.json once ([name, url, detail, extra names]) and filters as you type.
(function () {
  let index = null, loading = null;
  const norm = s => (s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9 ]/g, '');
  function load() {
    if (index) return Promise.resolve(index);
    if (!loading) loading = fetch((window.CMB || '') + '/search.json').then(r => r.json()).then(d => (index = d.map(x => [x, norm(x[0] + ' ' + (x[3] || ''))])));
    return loading;
  }
  function find(q) {
    const words = norm(q).split(' ').filter(Boolean);
    if (!words.length) return [];
    const hit = [];
    for (const [x, key] of index) {
      if (words.every(w => key.includes(w))) {
        const starts = norm(x[0]).startsWith(words[0]) ? 0 : 1;   // names that start with what you typed come first
        hit.push([starts, x]);
        if (hit.length > 400) break;
      }
    }
    return hit.sort((a, b) => a[0] - b[0]).slice(0, 12).map(h => h[1]);
  }
  document.querySelectorAll('.search input').forEach(inp => {
    const box = document.createElement('div'); box.className = 'results'; box.hidden = true; inp.parentNode.appendChild(box);
    let sel = -1;
    const draw = () => load().then(() => {
      const r = find(inp.value); sel = -1;
      box.innerHTML = r.map(x => `<a href="${x[1]}"><span>${x[0]}</span><small>${x[2] || ''}</small></a>`).join('');
      box.hidden = !r.length;
    });
    inp.addEventListener('focus', load);
    inp.addEventListener('input', draw);
    inp.addEventListener('keydown', e => {
      const a = [...box.querySelectorAll('a')];
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault(); sel = (sel + (e.key === 'ArrowDown' ? 1 : -1) + a.length) % a.length;
        a.forEach((x, i) => x.classList.toggle('on', i === sel));
      } else if (e.key === 'Enter') {
        const t = a[sel >= 0 ? sel : 0]; if (t) location.href = t.getAttribute('href');
      } else if (e.key === 'Escape') { box.hidden = true; }
    });
    document.addEventListener('click', e => { if (!inp.parentNode.contains(e.target)) box.hidden = true; });
  });
})();
// Men / Women switch in the header: stay on the same kind of page (Players, Roles, Compare...) where the other site has it, else its home page
document.querySelectorAll('.gtog a').forEach(a => a.addEventListener('click', e => {
  const here = location.pathname.replace(/^\/women/, '') || '/';
  const keep = /^\/(players|leagues|roles|compare|news|about)\/$/.test(here) ? here : '/';
  e.preventDefault(); location.href = a.dataset.g + keep;
}));
