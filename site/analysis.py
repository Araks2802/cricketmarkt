"""Player analysis for the site: how a player compares with his peers, how he scores, how he gets out, matchups, form and roles.
Computed once for every player (under a minute) and used by site/build.py.

Peer comparison: two groups, all men's T20 competitions together.
  * last 24 months: every player with 300+ balls faced (batting) or bowled (bowling) in that time;
  * career: every player with 500+ balls.
A percentile of 85 means he is better than 85% of the group on that measure (for economy, dot balls faced and balls per wicket,
lower is better and the percentile is turned round so that higher is always better). Phase measures need 60+ balls in that phase.

Against par: each ball is compared with the average ball in the same competition, season and phase (all batters or bowlers there).
  * runs above par per 100 balls (batting): his runs minus what the average batter scored off the same number of balls in those spots;
  * dismissals vs par (batting): how much less often than par he gets out, in %;
  * runs saved per 4 overs and wickets above par per 4 overs (bowling), the same way.
This puts a run in a high-scoring league and a run in a low-scoring one on the same footing, which plain averages do not.

Bowling type comes from Wikidata/Wikipedia (about 79% of balls have a known bowler style); batting hand likewise (about 81%).
"""
import re
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; C = ROOT / 'data' / 'clean'
NOT_BOWLER = {'run out', 'retired hurt', 'retired out', 'retired not out', 'obstructing the field', 'timed out', 'handled the ball'}
NOT_OUT_KINDS = {'retired hurt', 'retired not out'}
MIN_BALLS, MIN_CAREER, MIN_PHASE = 300, 500, 60

# (key, label, better: +1 higher is better / -1 lower is better, strength text, weakness text)
BAT_MEASURES = [('sr', 'Strike rate', 1, 'Scores quickly', 'Scores slowly'),
                ('avg', 'Average', 1, 'Hard to get out', 'Gets out cheaply'),
                ('bnd', 'Boundary balls', 1, 'Finds the boundary often', 'Rarely finds the boundary'),
                ('dot', 'Dot balls', -1, 'Keeps the score moving: few dot balls', 'Faces a lot of dot balls'),
                ('pp_sr', 'Powerplay strike rate', 1, 'Fast starter in the powerplay', 'Slow in the powerplay'),
                ('death_sr', 'Death-overs strike rate', 1, 'Strong finisher at the death', 'Struggles to hit out at the death')]
BOWL_MEASURES = [('econ', 'Economy', -1, 'Hard to score off', 'Expensive'),
                 ('bpw', 'Balls per wicket', -1, 'Takes wickets often', 'Takes wickets rarely'),
                 ('dot', 'Dot balls', 1, 'Bowls a lot of dot balls', 'Bowls few dot balls'),
                 ('pp_econ', 'Powerplay economy', -1, 'Tight in the powerplay', 'Expensive in the powerplay'),
                 ('death_econ', 'Death-overs economy', -1, 'Tight at the death', 'Expensive at the death')]
FMT = {'sr': '{:.1f}', 'avg': '{:.1f}', 'bnd': '{:.1f}%', 'dot': '{:.1f}%', 'pp_sr': '{:.1f}', 'death_sr': '{:.1f}',
       'econ': '{:.2f}', 'bpw': '{:.1f}', 'pp_econ': '{:.2f}', 'death_econ': '{:.2f}'}

BOWL_TYPES = ['Right-arm pace', 'Left-arm pace', 'Off-spin', 'Leg-spin', 'Left-arm orthodox', 'Left-arm wrist spin', 'Unknown']
HANDS = ['Right-handed', 'Left-handed', 'Unknown']
PHASES = ['Powerplay', 'Middle', 'Death']
ROLE_MIN = 'minimum balls in the 24-month view; half that for 12 months, three times for a career'
ROLES_BAT = [('Openers', (1, 2), 300), ('Top and middle order', (3, 4, 5), 300), ('Finishers', (6, 7, 8), 200)]


def bowl_type(style):
    """'Right-arm fast-medium' -> 'Right-arm pace', 'slow left arm orthodox' -> 'Left-arm orthodox'. The first style named wins."""
    s = str(style).lower() if isinstance(style, str) else ''
    if not s or s == 'none': return 'Unknown'
    left = bool(re.search(r'left', s))
    found = []
    for pat, kind in ((r'wrist|unorthodox|chinaman', 'wrist'), (r'orthodox', 'orth'), (r'leg[ -]?(break|spin)|legbreak|googly', 'leg'),
                      (r'off[ -]?(break|spin)|offbreak', 'off'), (r'fast|medium|pace|seam|rapid|lightning', 'pace')):
        m = re.search(pat, s)
        if m: found.append((m.start(), kind))
    if not found:                                               # only a generic word: 'left-arm spin', 'slow left-arm'
        return 'Left-arm orthodox' if left and re.search(r'spin|slow', s) else 'Unknown'
    kind = min(found)[1]
    if kind == 'wrist': return 'Left-arm wrist spin' if left or 'leg' not in s else 'Leg-spin'
    if kind == 'orth': return 'Left-arm orthodox'
    if kind == 'leg': return 'Leg-spin'
    if kind == 'off': return 'Off-spin'
    if kind == 'pace': return 'Left-arm pace' if s.find('left') != -1 and s.find('left') < 12 else 'Right-arm pace'


def hand(bat):
    s = str(bat).lower() if isinstance(bat, str) else ''
    return 'Left-handed' if s.startswith('left') else ('Right-handed' if s.startswith('right') else 'Unknown')


def _phase(B):
    t20 = pd.cut(B.over, [-1, 5, 14, 19], labels=PHASES)
    hun = pd.cut(B.over, [-1, 4, 14, 19], labels=PHASES)
    return t20.where(B.competition != 'The Hundred', hun).astype(str)


def _pct(df, measures):
    """Percentile (0-100, higher = better) of each qualified player on each measure."""
    out = pd.DataFrame(index=df.index)
    for key, _, better, *_ in measures:
        v = df[key]; ok = v.notna()
        r = (v[ok] * better).rank(pct=True, method='average')
        out[key] = (100 * (r - 0.5 / max(ok.sum(), 1))).round()          # midpoint rank: the single best of 400 is 100, the worst 0
    return out


def _peers(B, minb):
    """Batting and bowling measures and percentiles for one set of balls."""
    faced = B[B.wides == 0]
    g = faced.groupby('batter')
    bat = pd.DataFrame({'balls': g.size(), 'runs': g.runs_bat.sum(), 'dots': g.is0.sum(), 'bnds': g.isb.sum()})
    o = B[B.out_player.notna() & ~B.out_kind.isin(NOT_OUT_KINDS)].groupby('out_player').size()
    bat['outs'] = o.reindex(bat.index).fillna(0)
    bat['sr'] = 100 * bat.runs / bat.balls
    bat['avg'] = bat.runs / bat.outs.where(bat.outs > 0)
    bat['bnd'] = 100 * bat.bnds / bat.balls
    bat['dot'] = 100 * bat.dots / bat.balls
    bat['par_runs'] = g.par_r.sum(); par_outs = B.groupby('batter').par_o.sum()
    bat['rap'] = 100 * (bat.runs - bat.par_runs) / bat.balls
    bat['opar'] = 100 * (par_outs.reindex(bat.index) - bat.outs) / par_outs.reindex(bat.index)
    ph = faced.groupby(['batter', 'phase']).agg(n=('runs_bat', 'size'), runs=('runs_bat', 'sum'))
    for p, k in (('Powerplay', 'pp'), ('Death', 'death')):
        x = ph.xs(p, level='phase')
        n = x.n.reindex(bat.index).fillna(0)
        bat[f'{k}_sr'] = (100 * x.runs / x.n).reindex(bat.index).where(n >= MIN_PHASE)
    bat = bat[bat.balls >= minb]

    g = B.groupby('bowler')
    bowl = pd.DataFrame({'balls': g.legal.sum(), 'runs': g.conc.sum(), 'wkts': g.bwk.sum(), 'dots': g.bdot.sum()})
    bowl['econ'] = 6 * bowl.runs / bowl.balls.where(bowl.balls > 0)
    bowl['bpw'] = bowl.balls / bowl.wkts.where(bowl.wkts > 0)
    bowl['dot'] = 100 * bowl.dots / bowl.balls.where(bowl.balls > 0)
    bowl['rsv'] = 24 * (g.par_c.sum() - bowl.runs) / bowl.balls.where(bowl.balls > 0)
    bowl['wap'] = 24 * (bowl.wkts - g.par_w.sum()) / bowl.balls.where(bowl.balls > 0)
    ph = B.groupby(['bowler', 'phase']).agg(n=('legal', 'sum'), runs=('conc', 'sum'))
    for p, k in (('Powerplay', 'pp'), ('Death', 'death')):
        x = ph.xs(p, level='phase')
        n = x.n.reindex(bowl.index).fillna(0)
        bowl[f'{k}_econ'] = (6 * x.runs / x.n.where(x.n > 0)).reindex(bowl.index).where(n >= MIN_PHASE)
    bowl = bowl[bowl.balls >= minb]
    return bat, _pct(bat, BAT_MEASURES), bowl, _pct(bowl, BOWL_MEASURES)


def compute(M, PF, D, teamfix):
    """teamfix(competition, team) -> the one display name of a team (IPL franchises renamed over the years)."""
    B = pd.read_parquet(C / 'balls.parquet', columns=['match_id', 'over', 'batter', 'bowler', 'bat_pos', 'bat_team', 'bowl_team',
                                                      'runs_bat', 'wides', 'noballs', 'out_player', 'out_kind'])
    B = B.merge(M[['match_id', 'competition', 'date']], on='match_id')
    B['phase'] = _phase(B)
    B['legal'] = ((B.wides == 0) & (B.noballs == 0)).astype(int)
    B['conc'] = B.runs_bat + B.wides + B.noballs
    B['bwk'] = (B.out_player.notna() & ~B.out_kind.isin(NOT_BOWLER)).astype(int)
    B['bdot'] = ((B.legal == 1) & (B.conc == 0)).astype(int)
    B['is0'] = (B.runs_bat == 0).astype(int); B['isb'] = B.runs_bat.isin([4, 6]).astype(int)
    B['is4'] = (B.runs_bat == 4).astype(int); B['is6'] = (B.runs_bat == 6).astype(int)
    B = B.merge(M[['match_id', 'season']], on='match_id')
    B['outb'] = (B.out_player.notna() & ~B.out_kind.isin(NOT_OUT_KINDS)).astype(int)
    grp = B.groupby(['competition', 'season', 'phase'])
    fb = (B.wides == 0).astype(int)
    par_r = (B.runs_bat * fb).groupby([B.competition, B.season, B.phase]).transform('sum') / fb.groupby([B.competition, B.season, B.phase]).transform('sum')
    par_o = B.outb.groupby([B.competition, B.season, B.phase]).transform('sum') / fb.groupby([B.competition, B.season, B.phase]).transform('sum')
    B['par_r'] = par_r * fb; B['par_o'] = par_o * fb                                       # par for each ball he faced
    par_c = grp.conc.transform('sum') / grp.legal.transform('sum'); par_w = grp.bwk.transform('sum') / grp.legal.transform('sum')
    B['par_c'] = par_c * B.legal; B['par_w'] = par_w * B.legal                            # par for each legal ball bowled
    last = pd.Timestamp(M.date.max())
    recent_from = (last - pd.DateOffset(months=24)).strftime('%Y-%m-%d')
    year_from = (last - pd.DateOffset(months=12)).strftime('%Y-%m-%d')
    R = B[B.date >= recent_from]

    # ---- scoring breakdown (career): balls faced that were dots, 1s, 2s, 3s, 4s, 6s
    faced = B[B.wides == 0]
    scoring = faced.assign(k=faced.runs_bat.clip(upper=6).astype(str)).groupby(['batter', 'k']).size().unstack(fill_value=0)
    for k in '0123456':
        if k not in scoring: scoring[k] = 0
    outs = B[B.out_player.notna() & ~B.out_kind.isin(NOT_OUT_KINDS)].groupby(['out_player', 'out_kind']).size()
    wk = B[B.bwk == 1].groupby(['bowler', 'out_kind']).size()

    bat, bat_pct, bowl, bowl_pct = _peers(R, MIN_BALLS)
    cbat, cbat_pct, cbowl, cbowl_pct = _peers(B, MIN_CAREER)

    # ---- form by calendar year
    pf = PF.assign(year=PF.date.str[:4])
    fb = pf[pf.batted].groupby(['player', 'year']).agg(inns=('runs', 'size'), runs=('runs', 'sum'), balls=('balls_faced', 'sum'))
    fw = pf[pf.bowled & (pf.balls_bowled > 0)].groupby(['player', 'year']).agg(balls=('balls_bowled', 'sum'), conc=('runs_conceded', 'sum'), wkts=('wickets', 'sum'))

    # ---- matchups: one row per competition, year, opponent, phase and bowling type (batting) or batting hand (bowling)
    det = D.set_index('player_id')
    btype = det.bowling.map(bowl_type); bhand = det.batting.map(hand)
    B['btype'] = B.bowler.map(btype).fillna('Unknown'); B['bhand'] = B.batter.map(bhand).fillna('Unknown')
    B['year'] = B.date.str[:4].astype(int)
    pairs = B[['competition', 'bat_team', 'bowl_team']].drop_duplicates()
    fix = {(c, t): teamfix(c, t) for c, a, b_ in pairs.itertuples(index=False) for t in (a, b_)}
    B['opp_bat'] = [fix[(c, t)] for c, t in zip(B.competition, B.bowl_team)]      # the side he was batting against
    B['opp_bowl'] = [fix[(c, t)] for c, t in zip(B.competition, B.bat_team)]
    faced = B[B.wides == 0]
    keys = ['competition', 'year', 'phase']
    mb = faced.groupby(['batter', *keys, 'opp_bat', 'btype']).agg(balls=('is0', 'size'), runs=('runs_bat', 'sum'), dots=('is0', 'sum'),
                                                                   fours=('is4', 'sum'), sixes=('is6', 'sum'))
    ob = B[B.out_player.notna() & ~B.out_kind.isin(NOT_OUT_KINDS) & (B.out_player == B.batter)] \
        .groupby(['batter', *keys, 'opp_bat', 'btype']).size().rename('outs')
    mb = mb.join(ob, how='outer').fillna(0).astype(int).reset_index()
    mw = B.groupby(['bowler', *keys, 'opp_bowl', 'bhand']).agg(balls=('legal', 'sum'), runs=('conc', 'sum'), wkts=('bwk', 'sum'),
                                                                dots=('bdot', 'sum'), fours=('is4', 'sum'), sixes=('is6', 'sum')).reset_index()
    mw = mw[(mw.balls > 0) | (mw.runs > 0)]

    # ---- roles: batting by position, bowling by phase, for three periods
    roles = {}
    for per, x0, k in (('12m', B[B.date >= year_from], 0.5), ('24m', R, 1), ('career', B, 3)):
        out = {}
        for lab, pos, minb in ROLES_BAT:
            x = x0[x0.bat_pos.isin(pos)]
            f = x[x.wides == 0]; g = f.groupby('batter')
            t = pd.DataFrame({'balls': g.size(), 'runs': g.runs_bat.sum(), 'bnds': g.isb.sum(), 'inns': g.match_id.nunique(), 'par': g.par_r.sum()})
            o = x[(x.outb == 1) & (x.out_player == x.batter)].groupby('batter').size()
            t['outs'] = o.reindex(t.index).fillna(0)
            t['sr'] = 100 * t.runs / t.balls; t['avg'] = t.runs / t.outs.where(t.outs > 0); t['rap'] = 100 * (t.runs - t.par) / t.balls
            t['bnd'] = 100 * t.bnds / t.balls
            out[lab] = t[t.balls >= minb * k].sort_values('runs', ascending=False)
        for p in PHASES:
            x = x0[x0.phase == p]; g = x.groupby('bowler')
            t = pd.DataFrame({'balls': g.legal.sum(), 'runs': g.conc.sum(), 'wkts': g.bwk.sum(), 'dots': g.bdot.sum(), 'inns': g.match_id.nunique(),
                              'pc': g.par_c.sum()})
            t['econ'] = 6 * t.runs / t.balls.where(t.balls > 0); t['bpw'] = t.balls / t.wkts.where(t.wkts > 0)
            t['dot'] = 100 * t.dots / t.balls.where(t.balls > 0); t['rsv'] = 24 * (t.pc - t.runs) / t.balls.where(t.balls > 0)
            out[f'{p} bowlers'] = t[t.balls >= (240 if p != 'Death' else 180) * k].sort_values(['wkts', 'econ'], ascending=[False, True])
        roles[per] = out

    return dict(scoring=scoring, outs=outs, wk=wk, bat=bat, bat_pct=bat_pct, bowl=bowl, bowl_pct=bowl_pct,
                cbat=cbat, cbat_pct=cbat_pct, cbowl=cbowl, cbowl_pct=cbowl_pct, form_bat=fb, form_bowl=fw,
                mbat=mb.set_index('batter').sort_index(), mbowl=mw.set_index('bowler').sort_index(), roles=roles, btype=btype,
                recent_from=recent_from, year_from=year_from, n_bat=len(bat), n_bowl=len(bowl), n_cbat=len(cbat), n_cbowl=len(cbowl))


def strengths(A, pid):
    """Plain-language strengths and weaknesses: a measure in his peers' top 20% is a strength, bottom 20% a weakness."""
    good, bad = [], []
    for measures, df, pc, noun in ((BAT_MEASURES, A['bat'], A['bat_pct'], 'batters'), (BOWL_MEASURES, A['bowl'], A['bowl_pct'], 'bowlers')):
        if pid not in pc.index: continue
        for key, label, better, s_txt, w_txt in measures:
            p = pc.at[pid, key]
            if pd.isna(p): continue
            val = FMT[key].format(df.at[pid, key])
            if p >= 80: good.append((p, f'{s_txt} ({label.lower()} {val}, better than {int(p)}% of {noun})'))
            elif p <= 20: bad.append((100 - p, f'{w_txt} ({label.lower()} {val}, ' + (f'better than only {int(p)}% of {noun})' if p >= 1 else f'among the lowest of all {noun})')))
    return [t for _, t in sorted(good, reverse=True)], [t for _, t in sorted(bad, reverse=True)]
