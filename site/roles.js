// CricketMarkt best by role. /roles.json has the players and competitions; /roles_<period>.json the rows, added up here for whatever
// competitions are picked.
//   batting row: [player, comp, position, innings, then for pace / spin / unknown bowling: balls, runs, outs, dots, 4s, 6s, par]
//   bowling row: [player, comp, phase, balls, runs, wickets, dots, 4s, 6s, par];  innings row: [player, comp, bowling innings]
(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const norm = s => (s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const CMB = window.CMB || '';
  let META, DATA = {}, kind = 'bat', MS, touchedMin = false;
  const q0 = new URLSearchParams(location.search);

  // ---- a drop-down of tick boxes (same as the Players tab)
  function multi(box, values, onChange) {
    const st = { picked: new Set() };
    box.innerHTML = `<button type="button" class="msb">${box.dataset.all}</button><div class="msp" hidden><input type="search" placeholder="Find">`
      + `<div class="msl">${values.map(v => `<label><input type="checkbox" value="${esc(v)}"> ${esc(v)}</label>`).join('')}</div>`
      + `<p><button type="button" class="msc">Clear</button></p></div>`;
    const btn = box.querySelector('.msb'), pan = box.querySelector('.msp');
    st.label = () => { const n = st.picked.size; btn.textContent = !n ? box.dataset.all : n === 1 ? [...st.picked][0] : `${n} ${box.dataset.many}`; btn.classList.toggle('set', n > 0); };
    st.set = vals => { st.picked = new Set(vals); pan.querySelectorAll('.msl input').forEach(cb => cb.checked = st.picked.has(cb.value)); st.label(); };
    btn.onclick = () => { pan.hidden = !pan.hidden; if (!pan.hidden) pan.querySelector('input').focus(); };
    pan.querySelector('input[type=search]').oninput = e => { const q = norm(e.target.value); pan.querySelectorAll('.msl label').forEach(l => l.hidden = !norm(l.textContent).includes(q)); };
    pan.querySelectorAll('.msl input').forEach(cb => cb.onchange = () => { cb.checked ? st.picked.add(cb.value) : st.picked.delete(cb.value); st.label(); onChange(); });
    pan.querySelector('.msc').onclick = () => { st.set([]); onChange(); };
    document.addEventListener('click', e => { if (!box.contains(e.target)) pan.hidden = true; });
    return st;
  }

  // ---- what can be ranked: [label, value from totals, higher is better?, decimals]
  const BAT_RANK = [['Runs', t => t.r, 1, 0], ['Strike rate', t => 100 * t.r / t.b, 1, 1], ['Average', t => t.o ? t.r / t.o : null, 1, 1],
    ['Runs vs par per 100 balls', t => 100 * (t.r - t.p) / t.b, 1, 1], ['Sixes', t => t.s6, 1, 0], ['Balls per six', t => t.s6 ? t.b / t.s6 : null, 0, 1],
    ['Dot balls %', t => 100 * t.d / t.b, 0, 1], ['Boundary %', t => 100 * (t.f4 + t.s6) / t.b, 1, 1]];
  const BOWL_RANK = [['Wickets', t => t.w, 1, 0], ['Economy', t => 6 * t.r / t.b, 0, 2], ['Balls per wicket', t => t.w ? t.b / t.w : null, 0, 1],
    ['Dot balls %', t => 100 * t.d / t.b, 1, 1], ['Runs saved vs par per 4 overs', t => 24 * (t.p - t.r) / t.b, 1, 2], ['Boundary % conceded', t => 100 * (t.f4 + t.s6) / t.b, 0, 1]];
  const QUICK = {
    bat: [['All batters', { rank: '0' }], ['Openers', { pos: '0', rank: '0' }], ['Middle order', { pos: '1', rank: '0' }], ['Finishers', { pos: '2', rank: '1' }],
          ['Against pace', { vs: '0', rank: '3' }], ['Against spin', { vs: '1', rank: '3' }], ['Six hitters', { rank: '5' }], ['Fewest dot balls', { rank: '6' }]],
    bowl: [['All bowlers', { rank: '0' }], ['Powerplay', { ph: '0', rank: '0' }], ['Middle overs', { ph: '1', rank: '0' }], ['Death overs', { ph: '2', rank: '0' }],
           ['Right-arm pace', { ty: 't0', rank: '0' }], ['Left-arm pace', { ty: 't1', rank: '0' }], ['Off-spin', { ty: 't2', rank: '0' }],
           ['Leg-spin', { ty: 't3', rank: '0' }], ['Left-arm spin', { ty: 'lspin', rank: '0' }], ['All spin', { ty: 'spin', rank: '0' }]]};

  function extraControls() {
    const sel = (id, opts) => `<select id="${id}" title="${esc(opts[0][1])}">${opts.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join('')}</select>`;
    $('rx').innerHTML = kind === 'bat'
      ? sel('rpos', [['', 'Any batting position'], ...META.pos.slice(0, 3).map((p, i) => [String(i), p === 'Openers' ? 'Openers (1-2)' : p === 'Finishers' ? 'Finishers (6-8)' : 'Middle order (3-5)'])])
        + sel('rvs', [['', 'Against all bowling'], ['0', 'Against pace'], ['1', 'Against spin']])
        + sel('rh', [['', 'Right and left-handers'], ['0', 'Right-handers'], ['1', 'Left-handers']])
      : sel('rph', [['', 'Every phase'], ...META.phases.map((p, i) => [String(i), p === 'Middle' ? 'Middle overs' : p === 'Death' ? 'Death overs' : 'Powerplay'])])
        + sel('rty', [['', 'Every bowling type'], ['pace', 'All pace'], ['spin', 'All spin'], ['lspin', 'Left-arm spin (both kinds)'],
                      ...META.types.slice(0, -1).map((t, i) => ['t' + i, t])]);
    $('rk').innerHTML = (kind === 'bat' ? BAT_RANK : BOWL_RANK).map((r, i) => `<option value="${i}">${r[0]}</option>`).join('');
    $('rx').querySelectorAll('select').forEach(s => s.onchange = () => { $('rquick').querySelectorAll('button').forEach(x => x.classList.remove('on')); if (!touchedMin) setMin(); draw(); });
    $('rquick').innerHTML = QUICK[kind].map(([l], i) => `<button type="button" data-i="${i}"${i === 0 ? ' class="on"' : ''}>${esc(l)}</button>`).join('');
    $('rquick').querySelectorAll('button').forEach(b => b.onclick = () => {
      $('rquick').querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b));
      const v = QUICK[kind][+b.dataset.i][1];
      $('rx').querySelectorAll('select').forEach(s => s.value = '');
      if (v.pos !== undefined) $('rpos').value = v.pos; if (v.vs !== undefined) $('rvs').value = v.vs;
      if (v.ph !== undefined) $('rph').value = v.ph; if (v.ty !== undefined) $('rty').value = v.ty;
      $('rk').value = v.rank; touchedMin = false; setMin(); draw();
    });
  }
  // a sensible minimum number of balls: lower for 12 months, a single position or phase, or a few competitions
  function setMin() {
    const per = $('rp').value, narrow = kind === 'bat' ? ($('rpos').value || $('rvs').value) : $('rph').value;
    let m = { '12m': 150, '24m': 300, career: 900 }[per] * (narrow ? 0.6 : 1) * (kind === 'bowl' ? 0.8 : 1);
    if (MS.picked.size && MS.picked.size <= 2) m *= 0.6;
    const opts = [30, 60, 90, 120, 180, 240, 300, 500, 750, 1000, 1500];
    const best = opts.reduce((a, b) => Math.abs(b - m) < Math.abs(a - m) ? b : a);
    $('rm').innerHTML = opts.map(o => `<option value="${o}"${o === best ? ' selected' : ''}>${o}+ balls</option>`).join('');
  }

  function totals() {
    const d = DATA[$('rp').value]; if (!d) return [];
    const picked = MS.picked.size ? new Set([...MS.picked].map(c => META.comps.indexOf(c))) : null;
    const T = new Map(), get = i => T.get(i) || (T.set(i, { b: 0, r: 0, o: 0, d: 0, f4: 0, s6: 0, p: 0, w: 0, inns: 0 }), T.get(i));
    if (kind === 'bat') {
      const pos = $('rpos').value, vs = $('rvs').value, h = $('rh').value;
      for (const r of d.bat) {
        if (picked && !picked.has(r[1])) continue;
        if (pos !== '' && r[2] !== +pos) continue;
        if (h !== '' && META.players[r[0]][3] !== +h) continue;
        const t = get(r[0]); t.inns += r[3];
        for (let k = 0; k < 3; k++) {
          if (vs !== '' && k !== +vs) continue;
          const o = 4 + 7 * k; t.b += r[o]; t.r += r[o + 1]; t.o += r[o + 2]; t.d += r[o + 3]; t.f4 += r[o + 4]; t.s6 += r[o + 5]; t.p += r[o + 6];
        }
      }
    } else {
      const ph = $('rph').value, ty = $('rty').value;
      const typeOk = t => ty === '' || (ty === 'pace' ? t <= 1 : ty === 'spin' ? t >= 2 && t <= 5 : ty === 'lspin' ? t === 4 || t === 5 : t === +ty.slice(1));
      for (const r of d.bowl) {
        if (picked && !picked.has(r[1])) continue;
        if (ph !== '' && r[2] !== +ph) continue;
        if (!typeOk(META.players[r[0]][4])) continue;
        const t = get(r[0]); t.b += r[3]; t.r += r[4]; t.w += r[5]; t.d += r[6]; t.f4 += r[7]; t.s6 += r[8]; t.p += r[9];
      }
      for (const r of d.inns) if (T.has(r[0]) && (!picked || picked.has(r[1]))) T.get(r[0]).inns += r[2];
    }
    const min = +$('rm').value || 0;
    return [...T.entries()].filter(([, t]) => t.b >= min).map(([i, t]) => ({ i, ...t }));
  }

  function scatter(rows, top, hl) {
    const bat = kind === 'bat';
    const X = t => bat ? (t.o ? t.r / t.o : null) : 6 * t.r / t.b, Y = t => bat ? 100 * t.r / t.b : (t.w ? t.b / t.w : null);
    const pts = rows.filter(t => X(t) !== null && Y(t) !== null);
    if (pts.length < 3) return '<p class="note">Too few players for a chart. Try a lower minimum or more competitions.</p>';
    const qs = (a, p) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor(p * (s.length - 1))]; };
    const xs = pts.map(X), ys = pts.map(Y);
    let x0 = qs(xs, .01), x1 = qs(xs, .99), y0 = qs(ys, .01), y1 = qs(ys, .99);
    const px = (x1 - x0) * .08 || 1, py = (y1 - y0) * .08 || 1; x0 -= px; x1 += px; y0 -= py; y1 += py;
    const W = 900, H = 440, L = 56, R = 20, T = 16, B = 46;
    const sx = v => L + (Math.min(Math.max(v, x0), x1) - x0) / (x1 - x0) * (W - L - R), sy = v => H - B - (Math.min(Math.max(v, y0), y1) - y0) / (y1 - y0) * (H - T - B);
    let o = `<svg class="chart scatter" viewBox="0 0 ${W} ${H}">`;
    for (let k = 0; k <= 4; k++) {
      const xv = x0 + (x1 - x0) * k / 4, yv = y0 + (y1 - y0) * k / 4;
      o += `<line x1="${sx(xv)}" y1="${T}" x2="${sx(xv)}" y2="${H - B}" stroke="#eef1f5"/><text x="${sx(xv)}" y="${H - B + 16}" text-anchor="middle">${xv.toFixed(bat ? 0 : 1)}</text>`;
      o += `<line x1="${L}" y1="${sy(yv)}" x2="${W - R}" y2="${sy(yv)}" stroke="#eef1f5"/><text x="${L - 6}" y="${sy(yv) + 4}" text-anchor="end">${yv.toFixed(0)}</text>`;
    }
    o += `<line x1="${sx(qs(xs, .5))}" y1="${T}" x2="${sx(qs(xs, .5))}" y2="${H - B}" stroke="#b8c2cf" stroke-dasharray="4 4"/><line x1="${L}" y1="${sy(qs(ys, .5))}" x2="${W - R}" y2="${sy(qs(ys, .5))}" stroke="#b8c2cf" stroke-dasharray="4 4"/>`;
    const xl = bat ? 'Average' : 'Economy (lower is better)', yl = bat ? 'Strike rate' : 'Balls per wicket (lower is better)';
    o += `<text x="${(L + W - R) / 2}" y="${H - 6}" text-anchor="middle" class="v">${xl}</text><text x="14" y="${(T + H - B) / 2}" text-anchor="middle" class="v" transform="rotate(-90 14 ${(T + H - B) / 2})">${yl}</text>`;
    const col = bat ? '#1a5fb4' : '#1db954', topSet = new Set(top.map(t => t.i));
    const P = META.players, hit = t => hl && norm(P[t.i][0]).includes(hl);
    const order = [...pts].sort((a, b) => (topSet.has(a.i) || hit(a)) - (topSet.has(b.i) || hit(b)));
    for (const t of order) {
      const on = topSet.has(t.i), h = hit(t);
      o += `<a href="${P[t.i][1]}"><circle cx="${sx(X(t))}" cy="${sy(Y(t))}" r="${h ? 7 : on ? 5.5 : 3.5}" fill="${h ? '#e8590c' : on ? col : '#b8c2cf'}" fill-opacity="${on || h ? 1 : .7}"><title>${esc(P[t.i][0])}: ${xl.split(' (')[0]} ${X(t).toFixed(bat ? 1 : 2)}, ${yl.split(' (')[0]} ${Y(t).toFixed(1)}</title></circle></a>`;
    }
    const placed = [];
    for (const t of order.filter(t => topSet.has(t.i) || hit(t)).reverse()) {
      let x = sx(X(t)) + 8; const y = sy(Y(t)) + 4, right = x > W - 90;
      if (placed.some(([a, b]) => Math.abs(a - x) < 60 && Math.abs(b - y) < 12) && !hit(t)) continue;
      placed.push([x, y]);
      o += `<text x="${right ? x - 16 : x}" y="${y}" text-anchor="${right ? 'end' : 'start'}" class="v lab">${esc(P[t.i][0].split(' ').slice(-1)[0])}</text>`;
    }
    return o + '</svg>';
  }

  function draw() {
    if (!DATA[$('rp').value]) { load($('rp').value).then(draw); $('rn').textContent = 'Loading...'; return; }
    const RK = kind === 'bat' ? BAT_RANK : BOWL_RANK, rk = RK[+$('rk').value || 0];
    const rows = totals().map(t => ({ ...t, v: rk[1](t) })).filter(t => t.v !== null && isFinite(t.v)).sort((a, b) => rk[2] ? b.v - a.v : a.v - b.v);
    const hl = norm($('rq').value).trim(), top = rows.slice(0, 10), P = META.players;
    // title in words
    const bits = [];
    if (kind === 'bat') {
      const pos = $('rpos'), vs = $('rvs'), h = $('rh');
      bits.push(pos.value ? pos.selectedOptions[0].text.toLowerCase() : 'batters');
      if (vs.value) bits.push(vs.selectedOptions[0].text.toLowerCase()); if (h.value) bits.push(h.selectedOptions[0].text.toLowerCase());
    } else {
      const ty = $('rty'), ph = $('rph');
      bits.push(ty.value ? ty.selectedOptions[0].text.toLowerCase() + ' bowlers' : 'bowlers'); if (ph.value) bits.push('in the ' + ph.selectedOptions[0].text.toLowerCase());
    }
    const comps = MS.picked.size ? (MS.picked.size <= 2 ? [...MS.picked].join(' + ') : `${MS.picked.size} competitions`) : 'all competitions';
    $('rt').textContent = `Best ${bits.join(', ')}`;
    $('rn').dataset.sub = `${$('rp').selectedOptions[0].text.split(' (')[0]} · ${comps}`;
    $('rc2').innerHTML = scatter(rows, top, hl);
    $('rn').textContent = `${$('rn').dataset.sub} · ${rows.length} players with ${$('rm').value}+ balls. The top 10 are coloured and named; ` + (kind === 'bat' ? 'top right is best.' : 'bottom left is best.') + " Dashed lines = the group's middle values.";
    const f1 = v => v === null || !isFinite(v) ? '' : v.toFixed(1), f2 = v => v === null || !isFinite(v) ? '' : v.toFixed(2), sg = (v, d) => (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(d);
    let head, line;
    if (kind === 'bat') {
      head = ['#', 'Player', 'Country', 'Inns', 'Runs', 'Balls', 'SR', 'Avg', '6s', 'Balls/6', 'Dot %', 'vs par /100b'];
      line = t => [t.inns, t.r.toLocaleString(), t.b.toLocaleString(), f1(100 * t.r / t.b), t.o ? f1(t.r / t.o) : '', t.s6, t.s6 ? f1(t.b / t.s6) : '', f1(100 * t.d / t.b), sg(100 * (t.r - t.p) / t.b, 1)];
    } else {
      head = ['#', 'Player', 'Country', 'Type', 'Inns', 'Overs', 'Wkts', 'Econ', 'Balls/wkt', 'Dot %', 'Saved /4 ov'];
      line = t => [esc(META.types[P[t.i][4]]), t.inns, Math.floor(t.b / 6), t.w, f2(6 * t.r / t.b), t.w ? f1(t.b / t.w) : '', f1(100 * t.d / t.b), sg(24 * (t.p - t.r) / t.b, 2)];
    }
    $('rtab').innerHTML = `<thead><tr>${head.map((h, i) => `<th class="${i > 2 || i === 0 ? 'n' : ''}">${h}</th>`).join('')}</tr></thead><tbody>`
      + rows.slice(0, 30).map((t, k) => `<tr${hl && norm(P[t.i][0]).includes(hl) ? ' class="hl"' : ''}><td class="n">${k + 1}</td><td><a href="${P[t.i][1]}">${esc(P[t.i][0])}</a></td><td>${esc(P[t.i][2])}</td>`
        + line(t).map((c, j) => `<td class="${kind === 'bowl' && j === 0 ? '' : 'n'}">${c}</td>`).join('') + '</tr>').join('')
      + (rows.length ? '' : `<tr><td colspan="${head.length}" class="note">No players match. Try a lower minimum, a longer period or more competitions.</td></tr>`) + '</tbody>';
    const u = new URLSearchParams({ k: kind, p: $('rp').value, by: $('rk').value }); if (MS.picked.size) u.set('c', [...MS.picked].join('|'));
    $('rx').querySelectorAll('select').forEach(s => { if (s.value) u.set(s.id.slice(1), s.value); });
    history.replaceState(null, '', '?' + u);
  }
  const load = per => DATA[per] ? Promise.resolve() : fetch(`${CMB}/roles_${per}.json`).then(r => r.json()).then(d => { DATA[per] = d; });

  fetch(CMB + '/roles.json').then(r => r.json()).then(m => {
    META = m;
    $('rp').innerHTML = META.periods.map(p => `<option value="${p[0]}">${esc(p[1])}</option>`).join('');
    $('rp').value = q0.get('p') || '24m';
    MS = multi($('rc'), META.comps, () => { if (!touchedMin) setMin(); draw(); });
    const pan = $('rc').querySelector('.msp'), pre = document.createElement('div'); pre.className = 'mspre';
    pre.innerHTML = '<span class="note">Quick sets:</span>' + META.presets.map(([l], i) => `<button type="button" data-i="${i}">${esc(l)}</button>`).join('');
    pan.insertBefore(pre, pan.firstChild);
    pre.querySelectorAll('button').forEach(b => b.onclick = () => { MS.set(META.presets[+b.dataset.i][1]); if (!touchedMin) setMin(); draw(); });
    const setKind = k => { kind = k; document.querySelectorAll('#rkind button').forEach(b => b.classList.toggle('on', b.dataset.k === k)); extraControls(); touchedMin = false; setMin(); };
    document.querySelectorAll('#rkind button').forEach(b => b.onclick = () => { setKind(b.dataset.k); draw(); });
    setKind(q0.get('k') === 'bowl' ? 'bowl' : 'bat');
    if (q0.get('c')) MS.set(q0.get('c').split('|').filter(c => META.comps.includes(c)));
    ['pos', 'vs', 'h', 'ph', 'ty'].forEach(k => { if (q0.get(k) && $('r' + k)) $('r' + k).value = q0.get(k); });
    if (q0.get('by')) $('rk').value = q0.get('by');
    setMin();
    $('rp').onchange = () => { if (!touchedMin) setMin(); draw(); };
    $('rk').onchange = draw; $('rm').onchange = () => { touchedMin = true; draw(); }; $('rq').oninput = draw;
    draw();
  });
})();
