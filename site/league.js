// CricketMarkt league page: the season drop-down, and on the T20I page the top-15 / all nations switch.
(function () {
  document.querySelectorAll('.seasonpick').forEach(sel => sel.addEventListener('change', () => {
    sel.closest('.card').querySelectorAll('.season').forEach(b => b.hidden = b.dataset.s !== sel.value);
  }));
  const btns = document.querySelectorAll('.scopebtns button');
  btns.forEach(b => b.addEventListener('click', () => {
    btns.forEach(x => x.classList.toggle('on', x === b));
    document.querySelectorAll('.lscope, .fscope').forEach(s => s.hidden = s.dataset.scope !== b.dataset.scope);
  }));
})();
// form page: show the innings behind a row
document.querySelectorAll('button.more').forEach(b => b.addEventListener('click', () => {
  const d = b.closest('tr').nextElementSibling, open = d.hidden;
  d.hidden = !open; b.setAttribute('aria-expanded', open); b.textContent = b.textContent.replace(open ? '▾' : '▴', open ? '▴' : '▾');
}));
