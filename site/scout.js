// CricketMarkt opposition scout: /scout/index.json (competitions, teams, grounds) and /scout/<competition>.json, written into a report here.
// Player figures: bat/bowl groups are [balls, runs, outs or wickets, dots, 4s, 6s] for the last 2 years, all T20s.
(function () {
  const $ = id => document.getElementById(id);
  const CMB = window.CMB || '';
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const q0 = new URLSearchParams(location.search);
  let IDX, D, cur = null;
  const SPIN = ['Off-spin', 'Leg-spin', 'Left-arm orthodox', 'Left-arm wrist spin'], PACE = ['Right-arm pace', 'Left-arm pace'];
  const sr = a => a && a[0] ? 100 * a[1] / a[0] : null, avg = a => a && a[2] ? a[1] / a[2] : null, bpd = a => a && a[2] ? a[0] / a[2] : null;
  const econ = a => a && a[0] ? 6 * a[1] / a[0] : null, f1 = v => v == null ? '–' : v.toFixed(1), f2 = v => v == null ? '–' : v.toFixed(2);
  const ov = b => `${Math.floor(b / 6)}${b % 6 ? '.' + (b % 6) : ''}`;
  const link = p => `<a href="${p.u}">${esc(p.n)}</a>`;
  // the women's site: our own sentences say she/her (names and links are left alone: only whole words outside tags change)
  const WOMEN = CMB === '/women';
  const gen = h => !WOMEN ? h : h.split(/(<[^>]+>)/).map(x => x.startsWith('<') ? x : x.replace(/\bhe\b/g, 'she').replace(/\bHe\b/g, 'She').replace(/\bhis\b/g, 'her').replace(/\bHis\b/g, 'Her').replace(/\bhim\b/g, 'her')).join('');

  // ---- reading a batter: where he is weaker or stronger than his own normal
  function batNotes(p) {
    const a = p.bat.all; if (!a || a[0] < 60) return { watch: [], good: [] };
    const s0 = sr(a), d0 = bpd(a) || a[0];
    const watch = [], good = [];
    for (const [k, lab] of [['pace', 'against pace'], ['spin', 'against spin'], ['pp', 'in the powerplay'], ['mid', 'in the middle overs'], ['death', 'at the death']]) {
      const x = p.bat[k]; if (!x || x[0] < 30) continue;
      const s = sr(x), d = bpd(x) || x[0] * 2;
      const slow = s < 0.85 * s0, outs = d < 0.67 * d0;
      if (slow && outs) watch.push({ k, txt: `scores slower and gets out more often ${lab}: SR ${s.toFixed(0)} (usual ${s0.toFixed(0)}), out every ${d.toFixed(0)} balls (usual ${d0.toFixed(0)})`, n: x[0] });
      else if (slow) watch.push({ k, txt: `scores slower ${lab}: SR ${s.toFixed(0)} (usual ${s0.toFixed(0)})`, n: x[0] });
      else if (outs) watch.push({ k, txt: `gets out more often ${lab}: every ${d.toFixed(0)} balls (usual ${d0.toFixed(0)}), though he scores at ${s.toFixed(0)}`, n: x[0] });
      else if (s > 1.15 * s0 && d >= d0) good.push({ k, txt: `scores faster ${lab}: SR ${s.toFixed(0)} (usual ${s0.toFixed(0)})`, n: x[0] });
    }
    return { watch, good };
  }
  function bowlUse(p) {
    const a = p.bowl.all; if (!a || a[0] < 60) return null;
    const share = k => p.bowl[k] ? 100 * p.bowl[k][0] / a[0] : 0;
    const top = ['pp', 'mid', 'death'].sort((x, y) => share(y) - share(x))[0];
    return { top, share: share(top), lab: { pp: 'powerplay', mid: 'middle overs', death: 'death' }[top] };
  }
  const h2hOf = (bat, bowl) => D.h2h.find(r => r[0] === bat && r[1] === bowl);

  function draw() {
    const A = $('sa').value, B = $('sb').value, V = $('sv').value;
    const u = new URLSearchParams({ c: cur, a: A, b: B }); if (V) u.set('v', V); history.replaceState(null, '', '?' + u);
    if (!A || !B || A === B) { $('sout').innerHTML = '<div class="card"><p class="note">Pick two different teams.</p></div>'; return; }
    const ta = D.teams[A], tb = D.teams[B], P = D.players;
    const opp = (tb.xi.length ? tb.xi : tb.squad).filter(p => P[p]), mine = ta.squad.filter(p => P[p]);
    const oppBat = [...opp].sort((x, y) => (P[x].pos || 12) - (P[y].pos || 12)).filter(p => P[p].bat.all && P[p].bat.all[0] >= 30);
    const oppBowl = opp.filter(p => P[p].bowl.all && P[p].bowl.all[0] >= 60).sort((x, y) => P[y].bowl.all[0] - P[x].bowl.all[0]);
    const myBowl = mine.filter(p => P[p].bowl.all && P[p].bowl.all[0] >= 60), myBat = mine.filter(p => P[p].bat.all && P[p].bat.all[0] >= 60);
    const kindOf = p => PACE.includes(P[p].t) ? 'pace' : SPIN.includes(P[p].t) ? 'spin' : null;
    const bestMine = kind => myBowl.filter(p => kindOf(p) === kind).sort((x, y) => (P[y].bowl.all[2] / P[y].bowl.all[0]) - (P[x].bowl.all[2] / P[x].bowl.all[0])).slice(0, 2);

    // ---- game plan in plain words
    const plan = [];
    for (const p of oppBat.slice(0, 7)) {
      const n = batNotes(P[p]);
      for (const w of n.watch.slice(0, 1)) {
        const who = (w.k === 'pace' || w.k === 'spin') ? bestMine(w.k) : [];
        plan.push(`${link(P[p])} ${esc(w.txt)}.` + (who.length ? ` Your options: ${who.map(x => link(P[x])).join(', ')}.` : ''));
      }
    }
    for (const p of oppBowl.slice(0, 4)) {
      const u2 = bowlUse(P[p]); if (!u2) continue;
      const ph = P[p].bowl[u2.top], vs = myBat.map(b => [b, h2hOf(b, p)]).filter(x => x[1] && x[1][2] >= 8).sort((x, y) => y[1][2] - x[1][2]);
      const bestV = vs.filter(x => x[1][2] / x[1][2] && 100 * x[1][3] / x[1][2] >= 140).slice(0, 2), worstV = vs.filter(x => x[1][4] >= 2).slice(0, 2);
      plan.push(`${link(P[p])} (${esc(P[p].t)}) bowls ${u2.share.toFixed(0)}% of his overs in the ${u2.lab}, economy ${f2(econ(ph))} there.`
        + (bestV.length ? ` Has gone for plenty against ${bestV.map(x => `${link(P[x[0]])} (${x[1][3]} off ${x[1][2]})`).join(', ')}.` : '')
        + (worstV.length ? ` Has dismissed ${worstV.map(x => `${link(P[x[0]])} ${x[1][4]} times in ${x[1][2]} balls`).join(', ')}.` : ''));
    }

    // ---- ground
    const g = V && D.grounds[V];
    const ground = g ? `<div class="card"><h2>The ground: ${esc(V)} <small>${g.n} T20s in the last 5 years</small></h2><div class="kpis">`
      + [['Average 1st-innings score', g.first ?? '–'], ['Highest 1st innings', g.hi ?? '–'], ['Won batting first', g.bat1 != null ? g.bat1 + '%' : '–'],
         ['Toss winners who bat', g.tbat != null ? g.tbat + '%' : '–'], ['Toss winner won', g.tw != null ? g.tw + '%' : '–'],
         ['Pace: economy, balls/wkt', g.pace ? `${f2(econ(g.pace))}, ${g.pace[2] ? (g.pace[0] / g.pace[2]).toFixed(0) : '–'}` : '–'],
         ['Spin: economy, balls/wkt', g.spin ? `${f2(econ(g.spin))}, ${g.spin[2] ? (g.spin[0] / g.spin[2]).toFixed(0) : '–'}` : '–']]
        .map(([k, v]) => `<div class="kpi"><b>${v}</b><span>${k}</span></div>`).join('') + '</div>'
      + (g.pace && g.spin ? `<p class="note">${g.spin[2] / Math.max(g.spin[0], 1) > g.pace[2] / Math.max(g.pace[0], 1) ? 'Spinners take wickets more often than pace here.' : 'Pace takes wickets more often than spin here.'} `
        + `${econ(g.spin) < econ(g.pace) ? 'Spin is also cheaper.' : 'Pace is also cheaper.'}</p>` : '') + '</div>' : '';

    const form = (t, name) => `<div><b>${esc(name)}</b> <span class="form5">${t.res.map(r => `<span class="${r[2]}" title="${esc(r[0])} v ${esc(r[1])}: ${esc(r[3])}">${r[2]}</span>`).join('')}</span>`
      + `<div class="note">${t.res.slice(0, 3).map(r => `${esc(r[0].slice(8, 10) + '-' + r[0].slice(5, 7))} v ${esc(r[1])}: ${esc(r[3])}`).join('<br>')}</div></div>`;

    // ---- their batters
    const batRows = oppBat.map(p => {
      const x = P[p], n = batNotes(x), a = x.bat.all;
      const threats = myBowl.map(b => [b, h2hOf(p, b)]).filter(y => y[1]).sort((y, z) => (z[1][4] - y[1][4]) || (y[1][3] / y[1][2] - z[1][3] / z[1][2])).slice(0, 2);
      return `<tr><td class="n">${x.pos || ''}</td><td>${link(x)}<div class="chipsm">${esc(x.h)}</div><div class="chipsm">${x.ri.join(', ')}</div></td>`
        + `<td class="n">${f1(sr(a))}<div class="chipsm">avg ${f1(avg(a))}</div></td>`
        + ['pace', 'spin', 'pp', 'mid', 'death'].map(k => `<td class="n">${x.bat[k] && x.bat[k][0] >= 20 ? f1(sr(x.bat[k])) + `<div class="chipsm">${x.bat[k][2] ? 'out/' + (x.bat[k][0] / x.bat[k][2]).toFixed(0) + 'b' : 'not out'}</div>` : '–'}</td>`).join('')
        + `<td>${n.watch.map(w => `<div class="watch">${esc(w.txt[0].toUpperCase() + w.txt.slice(1))}</div>`).join('')}${n.good.map(w => `<div class="good2">${esc(w.txt[0].toUpperCase() + w.txt.slice(1))}</div>`).join('')}`
        + `${threats.length ? `<div class="chipsm">v your bowlers: ${threats.map(y => `${esc(P[y[0]].n)} ${y[1][3]} off ${y[1][2]}, out ${y[1][4]}`).join('; ')}</div>` : ''}</td></tr>`;
    }).join('');
    // ---- their bowlers
    const bowlRows = oppBowl.map(p => {
      const x = P[p], a = x.bowl.all, u2 = bowlUse(x);
      const share = k => x.bowl[k] ? (100 * x.bowl[k][0] / a[0]).toFixed(0) + '%' : '0%';
      const vs = myBat.map(b => [b, h2hOf(b, p)]).filter(y => y[1]).sort((y, z) => z[1][2] - y[1][2]).slice(0, 3);
      return `<tr><td>${link(x)}<div class="chipsm">${esc(x.t)}</div><div class="chipsm">${x.rs.join(', ')}</div></td>`
        + `<td class="n">${ov(a[0])}<div class="chipsm">${a[2]} wkts</div></td><td class="n">${f2(econ(a))}</td>`
        + ['pp', 'mid', 'death'].map(k => `<td class="n">${share(k)}<div class="chipsm">econ ${f2(econ(x.bowl[k]))}</div></td>`).join('')
        + `<td class="n">${f2(econ(x.bowl.rhb))}</td><td class="n">${f2(econ(x.bowl.lhb))}</td>`
        + `<td>${vs.map(y => `<div class="chipsm">${esc(P[y[0]].n)}: ${y[1][3]} off ${y[1][2]}, out ${y[1][4]}</div>`).join('') || '<span class="chipsm">No meetings with your batters.</span>'}</td></tr>`;
    }).join('');

    $('sout').innerHTML = gen(`<div class="card scard"><h2>Scouting ${esc(B)} for ${esc(A)} <small>${esc(D.comp)}</small></h2>`
      + `<div class="grid2">${form(ta, A)}${form(tb, B)}</div>`
      + `<p class="note">Players: ${esc(B)} from ${esc(tb.src)}${tb.src.includes('squad') ? ', last season\'s XI first' : ''}; ${esc(A)} from ${esc(ta.src)}.</p></div>`
      + (plan.length ? `<div class="card"><h2>Game plan: what the numbers say</h2><ul class="plan">${plan.map(x => `<li>${x}</li>`).join('')}</ul>`
        + '<p class="note">Built from the tables below: weaknesses are against his own usual level; options are your bowlers of that type with the best wicket rate.</p></div>' : '')
      + ground
      + `<div class="card"><h2>${esc(B)} batting <small>in batting order</small></h2><div class="scroll"><table class="scout"><thead><tr><th class="n">Pos</th><th>Batter, recent scores</th><th class="n">SR</th>`
      + `<th class="n">v pace</th><th class="n">v spin</th><th class="n">Powerplay</th><th class="n">Middle</th><th class="n">Death</th><th>Watch</th></tr></thead><tbody>${batRows}</tbody></table></div>`
      + '<p class="note">Strike rates for the last 2 years, all T20s; "out/20b" = out once every 20 balls.</p></div>'
      + `<div class="card"><h2>${esc(B)} bowling</h2><div class="scroll"><table class="scout"><thead><tr><th>Bowler, recent spells</th><th class="n">Overs</th><th class="n">Econ</th>`
      + `<th class="n">Powerplay</th><th class="n">Middle</th><th class="n">Death</th><th class="n">Econ v RHB</th><th class="n">Econ v LHB</th><th>Your batters against him</th></tr></thead><tbody>${bowlRows}</tbody></table></div>`
      + '<p class="note">Powerplay / middle / death = the share of his balls bowled in each phase, and his economy there.</p></div>');
  }

  function loadComp(key) {
    cur = key;
    return fetch(`${CMB}/scout/${key}.json`).then(r => r.json()).then(d => {
      D = d; const ix = IDX.find(x => x[1] === key), teams = ix[2], grounds = ix[3];
      $('sa').innerHTML = teams.map(t => `<option>${esc(t)}</option>`).join(''); $('sb').innerHTML = $('sa').innerHTML;
      $('sv').innerHTML = '<option value="">(no ground)</option>' + grounds.map(g => `<option>${esc(g)}</option>`).join('');
      $('sb').selectedIndex = Math.min(1, teams.length - 1);
    });
  }
  fetch(CMB + '/scout/index.json').then(r => r.json()).then(async idx => {
    IDX = idx;
    $('sc').innerHTML = idx.map(x => `<option value="${esc(x[1])}">${esc(x[0])}</option>`).join('');
    const c = q0.get('c') && idx.some(x => x[1] === q0.get('c')) ? q0.get('c') : idx[0][1];
    $('sc').value = c; await loadComp(c);
    const opt = (sel, v) => { if (v && [...sel.options].some(o => o.value === v || o.text === v)) sel.value = v; };
    opt($('sa'), q0.get('a')); opt($('sb'), q0.get('b'));
    const v = q0.get('v'), home = D.teams[$('sa').value] && D.teams[$('sa').value].home;
    if (v && D.grounds[v]) $('sv').value = v; else if (home && D.grounds[home]) $('sv').value = home;
    $('sc').onchange = () => loadComp($('sc').value).then(draw);
    ['sa', 'sb', 'sv'].forEach(id => $(id).onchange = draw);
    draw();
  });
})();
