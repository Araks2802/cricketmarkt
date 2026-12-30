// CricketMarkt best by role: one role and period at a time, a scatter chart and a ranked table, from /roles.json.
// Batting row: [name, url, country, inns, runs, balls, SR, avg, boundary %, runs above par per 100 balls]
// Bowling row: [name, url, country, inns, balls, wkts, econ, balls per wkt, dot %, runs saved per 4 overs]
(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const norm = s => (s || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  // rank-by choices: [label, column, higher is better?]
  const RANK = { bat: [['Runs', 4, 1], ['Strike rate', 6, 1], ['Average', 7, 1], ['Runs above par', 9, 1]],
                 bowl: [['Wickets', 5, 1], ['Economy', 6, 0], ['Balls per wicket', 7, 0], ['Runs saved vs par', 9, 1]] };
  let META, DATA;
  const q = new URLSearchParams(location.search);

  function scatter(rows, kind, top, hl) {
    // batting: x = average, y = strike rate (top right best); bowling: x = economy, y = balls per wicket (bottom left best)
    const xi = kind === 'bat' ? 7 : 6, yi = kind === 'bat' ? 6 : 7;
    const pts = rows.filter(r => r[xi] !== null && r[yi] !== null);
    if (pts.length < 3) return '<p class="note">Too few players for a chart.</p>';
    const qs = (a, p) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor(p * (s.length - 1))]; };
    const xs = pts.map(r => r[xi]), ys = pts.map(r => r[yi]);
    let x0 = qs(xs, .01), x1 = qs(xs, .99), y0 = qs(ys, .01), y1 = qs(ys, .99);
    const px = (x1 - x0) * .08 || 1, py = (y1 - y0) * .08 || 1; x0 -= px; x1 += px; y0 -= py; y1 += py;
    const W = 900, H = 460, L = 56, R = 20, T = 16, B = 46;
    const X = v => L + (Math.min(Math.max(v, x0), x1) - x0) / (x1 - x0) * (W - L - R);
    const Y = v => H - B - (Math.min(Math.max(v, y0), y1) - y0) / (y1 - y0) * (H - T - B);
    const med = a => qs(a, .5);
    let o = `<svg class="chart scatter" viewBox="0 0 ${W} ${H}">`;
    for (let k = 0; k <= 4; k++) {
      const xv = x0 + (x1 - x0) * k / 4, yv = y0 + (y1 - y0) * k / 4;
      o += `<line x1="${X(xv)}" y1="${T}" x2="${X(xv)}" y2="${H - B}" stroke="#eef1f5"/><text x="${X(xv)}" y="${H - B + 16}" text-anchor="middle">${xv.toFixed(kind === 'bowl' ? 1 : 0)}</text>`;
      o += `<line x1="${L}" y1="${Y(yv)}" x2="${W - R}" y2="${Y(yv)}" stroke="#eef1f5"/><text x="${L - 6}" y="${Y(yv) + 4}" text-anchor="end">${yv.toFixed(0)}</text>`;
    }
    o += `<line x1="${X(med(xs))}" y1="${T}" x2="${X(med(xs))}" y2="${H - B}" stroke="#b8c2cf" stroke-dasharray="4 4"/><line x1="${L}" y1="${Y(med(ys))}" x2="${W - R}" y2="${Y(med(ys))}" stroke="#b8c2cf" stroke-dasharray="4 4"/>`;
    const xl = kind === 'bat' ? 'Average' : 'Economy (lower is better)', yl = kind === 'bat' ? 'Strike rate' : 'Balls per wicket (lower is better)';
    o += `<text x="${(L + W - R) / 2}" y="${H - 6}" text-anchor="middle" class="v">${xl}</text><text x="14" y="${(T + H - B) / 2}" text-anchor="middle" class="v" transform="rotate(-90 14 ${(T + H - B) / 2})">${yl}</text>`;
    const col = kind === 'bat' ? '#1a5fb4' : '#1db954';
    const topSet = new Set(top.map(r => r[1]));
    const hit = r => hl && norm(r[0]).includes(hl);
    const order = [...pts].sort((a, b) => (topSet.has(a[1]) || hit(a)) - (topSet.has(b[1]) || hit(b)));
    for (const r of order) {
      const on = topSet.has(r[1]), h = hit(r);
      o += `<a href="${r[1]}"><circle cx="${X(r[xi])}" cy="${Y(r[yi])}" r="${h ? 7 : on ? 5.5 : 3.5}" fill="${h ? '#e8590c' : on ? col : '#b8c2cf'}" fill-opacity="${on || h ? 1 : .7}"><title>${esc(r[0])}: ${xl.split(' (')[0]} ${r[xi]}, ${yl.split(' (')[0]} ${r[yi]}</title></circle></a>`;
    }
    // labels: skip one that would sit on top of a label already placed
    const placed = [];
    for (const r of order.filter(r => topSet.has(r[1]) || hit(r)).reverse()) {
      const x = X(r[xi]) + 8, y = Y(r[yi]) + 4;
      if (placed.some(([a, b]) => Math.abs(a - x) < 60 && Math.abs(b - y) < 12) && !hit(r)) continue;
      placed.push([x, y]);
      const right = x > W - 90;   // near the right edge: write the name to the left of the dot
      o += `<text x="${right ? x - 16 : x}" y="${y}" text-anchor="${right ? 'end' : 'start'}" class="v lab">${esc(r[0].split(' ').slice(-1)[0])}</text>`;
    }
    return o + '</svg>';
  }

  function draw() {
    const role = META.roles.find(r => r[0] === $('rr').value), kind = role[1], per = $('rp').value, sc = $('rs').value, hv = $('rh').value;
    const rk = RANK[kind][+$('rk').value || 0];
    const rows = (DATA[per][sc][role[0]] || []).filter(r => !hv || r[10] === hv).sort((a, b) => { const x = a[rk[1]], y = b[rk[1]]; if (x === null) return 1; if (y === null) return -1; return rk[2] ? y - x : x - y; });
    const hl = norm($('rq').value).trim();
    const top = rows.slice(0, 10);
    const perLab = META.periods.find(p => p[0] === per)[1];
    const scLab = META.scopes.find(s => s[0] === sc);
    $('rt').textContent = `${role[0]}${hv ? ' · ' + hv.toLowerCase() : ''} · ${perLab.split(' (')[0].toLowerCase()} · ${scLab[1]}, ranked by ${rk[0].toLowerCase()}`;
    $('rc').innerHTML = scatter(rows, kind, top, hl);
    const minb = Math.round(role[3] * META.periods.find(p => p[0] === per)[2] * scLab[2]);
    $('rn').textContent = `${rows.length} players with ${minb}+ balls (${role[2]}). The top 10 by ${rk[0].toLowerCase()} are coloured and named; `
      + (kind === 'bat' ? 'top right is best.' : 'bottom left is best.') + ' Dashed lines = the group\'s middle values.';
    const head = kind === 'bat' ? ['#', 'Player', 'Country', 'Inns', 'Runs', 'Balls', 'SR', 'Avg', 'Bnd %', 'Runs vs par /100b']
                                : ['#', 'Player', 'Country', 'Inns', 'Overs', 'Wkts', 'Econ', 'Balls/wkt', 'Dot %', 'Runs saved /4 ov'];
    const sgn = v => v === null ? '' : (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(kind === 'bat' ? 1 : 2);
    const DEC = kind === 'bat' ? { 6: 1, 7: 1, 8: 1 } : { 6: 2, 7: 1, 8: 1 };
    const cell = (r, i) => i === 4 && kind === 'bowl' ? Math.floor(r[4] / 6).toLocaleString() : i === 9 ? sgn(r[9]) : r[i] === null ? '' : i in DEC ? r[i].toFixed(DEC[i]) : typeof r[i] === 'number' ? r[i].toLocaleString() : esc(r[i]);
    $('rtab').innerHTML = `<thead><tr>${head.map((h, i) => `<th class="${i > 2 || i === 0 ? 'n' : ''}">${h}</th>`).join('')}</tr></thead><tbody>`
      + rows.slice(0, 25).map((r, k) => `<tr${hl && norm(r[0]).includes(hl) ? ' class="hl"' : ''}><td class="n">${k + 1}</td><td><a href="${r[1]}">${esc(r[0])}</a></td><td>${esc(r[2])}</td>`
        + [3, 4, 5, 6, 7, 8, 9].map(i => `<td class="n">${cell(r, i)}</td>`).join('') + '</tr>').join('') + '</tbody>';
    const u = new URLSearchParams({ role: role[0], p: per, s: sc, by: $('rk').value }); if (hv) u.set('h', hv); history.replaceState(null, '', '?' + u);
  }

  fetch((window.CMB || '') + '/roles.json').then(r => r.json()).then(d => {
    META = d.meta; DATA = d.data;
    $('rr').innerHTML = META.roles.map(r => `<option>${esc(r[0])}</option>`).join('');
    $('rp').innerHTML = META.periods.map(p => `<option value="${p[0]}">${esc(p[1])}</option>`).join('');
    $('rs').innerHTML = META.scopes.map(s => `<option value="${s[0]}">${esc(s[1])}</option>`).join('');
    if (q.get('role')) $('rr').value = q.get('role'); $('rp').value = q.get('p') || '24m'; $('rs').value = q.get('s') || 'all';
    const fillRank = () => {
      const kind = META.roles.find(r => r[0] === $('rr').value)[1];
      $('rk').innerHTML = RANK[kind].map((x, i) => `<option value="${i}">Rank by ${x[0].toLowerCase()}</option>`).join('');
      $('rh').innerHTML = (kind === 'bat' ? '<option value="">All batters</option>' + META.hands.map(h => `<option>${esc(h)}</option>`).join('')
                                         : '<option value="">All bowling types</option>' + META.types.map(h => `<option>${esc(h)}</option>`).join(''));
    };
    fillRank(); if (q.get('by')) $('rk').value = q.get('by'); if (q.get('h')) $('rh').value = q.get('h');
    $('rr').onchange = () => { fillRank(); draw(); };
    ['rp', 'rk', 'rs', 'rh'].forEach(id => $(id).onchange = draw); $('rq').oninput = draw;
    draw();
  });
})();
