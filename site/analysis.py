"""Player analysis for the site: how a player compares with his peers, how he scores, how he gets out, matchups, form and roles.
Computed once for every player (under a minute) and used by site/build.py.

Peer comparison: two groups, all men's T20 competitions together.
  * last 24 months: every player with 300+ balls faced (batting) or bowled (bowling) in that time;
  * career: every player with 500+ balls.
A percentile of 85 means he is better than 85% of the group on that measure (for economy, dot balls faced and balls per wicket,
lower is better and the percentile is turned round so that higher is always better). Phase measures need 60+ balls in that phase.

Against par: each ball is compared with the average ball in the same competition, season and phase (all batters or bowlers there).
T20Is are split three ways for this: matches between two top-15 nations, top-15 v the rest, and the rest against each other.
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

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from paths import ROOT, CLEAN as C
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


GROUP_MIN = 25          # a peer group smaller than this is too small to rank in: those players are ranked against everyone


def _pct(df, measures):
    """Percentile (0-100, higher = better) of each qualified player on each measure, within his peer group (df.grp)."""
    out = pd.DataFrame(index=df.index, columns=[k for k, *_ in measures], dtype=float)
    for g, x in df.groupby('grp'):
        for key, _, better, *_ in measures:
            v = x[key]; ok = v.notna()
            if not ok.any(): continue
            r = (v[ok] * better).rank(pct=True, method='average')
            out.loc[r.index, key] = (100 * (r - 0.5 / ok.sum())).round()   # midpoint rank: the single best of 100 is 100, the worst 0
    return out


def _groups(df, role, labels, fallback):
    """Each player's peer group: his usual role, or everyone if that group is too small."""
    g = role.reindex(df.index).map(labels).fillna(fallback)
    n = g.value_counts()
    return g.where(g.map(n) >= GROUP_MIN, fallback)


BAT_GROUP = {'Openers': 'openers', 'Top and middle order': 'top and middle-order batters', 'Finishers': 'finishers'}
BOWL_GROUP = {'pace': 'pace bowlers', 'spin': 'spinners'}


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
    # batting peers: where he batted most often in this period
    usual = faced.groupby(['batter', 'posg']).size().reset_index(name='n').sort_values('n').drop_duplicates('batter', keep='last').set_index('batter').posg
    bat['grp'] = _groups(bat, usual, BAT_GROUP, 'batters')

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
    kind = B.drop_duplicates('bowler').set_index('bowler').btype.map(lambda t: 'pace' if t in PACE else ('spin' if t != 'Unknown' else None))
    bowl['grp'] = _groups(bowl, kind, BOWL_GROUP, 'bowlers')
    return bat, _pct(bat, BAT_MEASURES), bowl, _pct(bowl, BOWL_MEASURES)


FULL_MEMBERS = ['India', 'Australia', 'England', 'South Africa', 'New Zealand', 'Pakistan', 'Sri Lanka', 'West Indies', 'Bangladesh',
                'Afghanistan', 'Ireland', 'Zimbabwe']
FRANCHISE_LEAGUES = ['Indian Premier League', 'Big Bash League', 'Pakistan Super League', 'Caribbean Premier League', 'SA20', 'International League T20',
                     'Major League Cricket', 'Bangladesh Premier League', 'Lanka Premier League', 'The Hundred', 'Nepal Premier League',
                     'Global T20 Canada', 'Mzansi Super League',
                     "Women's Premier League", "Women's Big Bash League", "Women's Caribbean Premier League", 'FairBreak Invitational Tournament']
from paths import WOMEN
MAIN_LEAGUE = "Women's Premier League" if WOMEN else 'Indian Premier League'
SCOPES = [('all', 'All competitions', 1.0), ('ipl', 'WPL only' if WOMEN else 'IPL only', 0.5), ('fr', 'Franchise leagues', 0.7), ('intl', 'T20Is between top-15 nations', 0.5)]
PERIODS = [('12m', 'Last 12 months', 0.5), ('24m', 'Last 24 months', 1.0), ('career', 'Career', 3.0)]
PACE = ('Right-arm pace', 'Left-arm pace')
MIN_YEAR = 150


def top_nations(M, n=15):
    """The 12 ICC full members plus the associates with most T20Is against them in the last five years."""
    t = M[M.competition == 'T20 International']
    t = t[t.date >= str(int(M.date.max()[:4]) - 5)]
    played = set(t.team1) | set(t.team2)
    fms = [c for c in FULL_MEMBERS if c in played]                 # Afghanistan's women do not play: their place goes to an associate
    fm = set(fms)
    vs = pd.concat([t.team1[t.team2.isin(fm)], t.team2[t.team1.isin(fm)]])
    assoc = vs[~vs.isin(fm)].value_counts()
    return fms + list(assoc.index[:n - len(fms)])


def compute(M, PF, D, teamfix):
    """teamfix(competition, team) -> the one display name of a team (IPL franchises renamed over the years)."""
    B = pd.read_parquet(C / 'balls.parquet', columns=['match_id', 'over', 'batter', 'bowler', 'bat_pos', 'bat_team', 'bowl_team',
                                                      'runs_bat', 'wides', 'noballs', 'out_player', 'out_kind'])
    B = B.merge(M[['match_id', 'competition', 'date', 'season']], on='match_id')
    B['phase'] = _phase(B)
    B['legal'] = ((B.wides == 0) & (B.noballs == 0)).astype(int)
    B['conc'] = B.runs_bat + B.wides + B.noballs
    B['bwk'] = (B.out_player.notna() & ~B.out_kind.isin(NOT_BOWLER)).astype(int)
    B['bdot'] = ((B.legal == 1) & (B.conc == 0)).astype(int)
    B['is0'] = (B.runs_bat == 0).astype(int); B['isb'] = B.runs_bat.isin([4, 6]).astype(int)
    B['is4'] = (B.runs_bat == 4).astype(int); B['is6'] = (B.runs_bat == 6).astype(int)
    B['outb'] = (B.out_player.notna() & ~B.out_kind.isin(NOT_OUT_KINDS)).astype(int)
    B['outme'] = ((B.outb == 1) & (B.out_player == B.batter)).astype(int)
    # par groups: competition, season and phase; T20Is are split three ways by who is playing, so Argentina v Brazil
    # does not set the par for India v Australia
    TOP = top_nations(M); top = set(TOP)
    intl = B.competition == 'T20 International'
    n_top = B.bat_team.isin(top).astype(int) + B.bowl_team.isin(top).astype(int)
    B['pkey'] = B.competition.where(~intl, n_top.map({2: 'T20I top v top', 1: 'T20I top v other', 0: 'T20I other v other'}))
    B['topintl'] = intl & (n_top == 2)
    keys = [B.pkey, B.season, B.phase]
    fb = (B.wides == 0).astype(int)
    B['par_r'] = (B.runs_bat * fb).groupby(keys).transform('sum') / fb.groupby(keys).transform('sum') * fb      # par for each ball he faced
    B['par_o'] = B.outb.groupby(keys).transform('sum') / fb.groupby(keys).transform('sum') * fb
    B['par_c'] = B.conc.groupby(keys).transform('sum') / B.legal.groupby(keys).transform('sum') * B.legal       # par for each legal ball bowled
    B['par_w'] = B.bwk.groupby(keys).transform('sum') / B.legal.groupby(keys).transform('sum') * B.legal
    last = pd.Timestamp(M.date.max())
    recent_from = (last - pd.DateOffset(months=24)).strftime('%Y-%m-%d')
    year_from = (last - pd.DateOffset(months=12)).strftime('%Y-%m-%d')
    R = B[B.date >= recent_from]; Y = B[B.date >= year_from]

    # ---- scoring breakdown (career): balls faced that were dots, 1s, 2s, 3s, 4s, 6s
    faced = B[B.wides == 0]
    scoring = faced.assign(k=faced.runs_bat.clip(upper=6).astype(str)).groupby(['batter', 'k']).size().unstack(fill_value=0)
    for k in '0123456':
        if k not in scoring: scoring[k] = 0
    outs = B[B.outb == 1].groupby(['out_player', 'out_kind']).size()
    wk = B[B.bwk == 1].groupby(['bowler', 'out_kind']).size()

    det = D.set_index('player_id')
    btype = det.bowling.map(bowl_type); bhand = det.batting.map(hand)
    B['btype'] = B.bowler.map(btype).fillna('Unknown'); B['bhand'] = B.batter.map(bhand).fillna('Unknown')
    B['pace'] = np.where(B.btype.isin(PACE), 'Against pace', np.where(B.btype == 'Unknown', '', 'Against spin'))
    posg = B.bat_pos.map({1: 'Openers', 2: 'Openers', 3: 'Top and middle order', 4: 'Top and middle order', 5: 'Top and middle order',
                          6: 'Finishers', 7: 'Finishers', 8: 'Finishers'}).fillna('Tail (9-11)')
    B['posg'] = posg
    R = B[B.date >= recent_from]; Y = B[B.date >= year_from]      # again, now with styles and positions
    bat, bat_pct, bowl, bowl_pct = _peers(R, MIN_BALLS)
    cbat, cbat_pct, cbowl, cbowl_pct = _peers(B, MIN_CAREER)
    ybat, ybat_pct, ybowl, ybowl_pct = _peers(Y, MIN_YEAR)

    # ---- form by calendar year
    pf = PF.assign(year=PF.date.str[:4])
    fyb = pf[pf.batted].groupby(['player', 'year']).agg(inns=('runs', 'size'), runs=('runs', 'sum'), balls=('balls_faced', 'sum'))
    fyw = pf[pf.bowled & (pf.balls_bowled > 0)].groupby(['player', 'year']).agg(balls=('balls_bowled', 'sum'), conc=('runs_conceded', 'sum'), wkts=('wickets', 'sum'))

    # ---- matchups: one row per competition, year, opponent, phase and bowling type (batting) or batting hand (bowling)
    B['year'] = B.date.str[:4].astype(int)
    pairs = B[['competition', 'bat_team', 'bowl_team']].drop_duplicates()
    fix = {(c, t): teamfix(c, t) for c, a, b_ in pairs.itertuples(index=False) for t in (a, b_)}
    B['opp_bat'] = [fix[(c, t)] for c, t in zip(B.competition, B.bowl_team)]      # the side he was batting against
    B['opp_bowl'] = [fix[(c, t)] for c, t in zip(B.competition, B.bat_team)]
    faced = B[B.wides == 0]
    mk = ['competition', 'year', 'phase']
    mb = faced.groupby(['batter', *mk, 'opp_bat', 'btype']).agg(balls=('is0', 'size'), runs=('runs_bat', 'sum'), dots=('is0', 'sum'),
                                                                 fours=('is4', 'sum'), sixes=('is6', 'sum'))
    ob = B[B.outme == 1].groupby(['batter', *mk, 'opp_bat', 'btype']).size().rename('outs')
    mb = mb.join(ob, how='outer').fillna(0).astype(int).reset_index()
    mw = B.groupby(['bowler', *mk, 'opp_bowl', 'bhand']).agg(balls=('legal', 'sum'), runs=('conc', 'sum'), wkts=('bwk', 'sum'),
                                                              dots=('bdot', 'sum'), fours=('is4', 'sum'), sixes=('is6', 'sum')).reset_index()
    mw = mw[(mw.balls > 0) | (mw.runs > 0)]

    # ---- splits for the compare page: by phase, against bowling type / batter hand, for each period
    splits = {}
    for per, x in (('12m', B[B.date >= year_from]), ('24m', B[B.date >= recent_from]), ('career', B)):
        f = x[x.wides == 0]
        bt = {}
        for col in ('phase', 'btype', 'pace'):
            g = f.groupby(['batter', col]).agg(balls=('is0', 'size'), runs=('runs_bat', 'sum'), dots=('is0', 'sum'), fours=('is4', 'sum'), sixes=('is6', 'sum'), par=('par_r', 'sum'))
            g['outs'] = x[x.outme == 1].groupby(['batter', col]).size().reindex(g.index).fillna(0)
            bt[col] = g
        bw = {}
        for col in ('phase', 'bhand', 'posg'):
            bw[col] = x.groupby(['bowler', col]).agg(balls=('legal', 'sum'), runs=('conc', 'sum'), wkts=('bwk', 'sum'), dots=('bdot', 'sum'),
                                                     fours=('is4', 'sum'), sixes=('is6', 'sum'), par=('par_c', 'sum'))
        splits[per] = (bt, bw)

    # ---- roles: for each period and competition scope, batting by position and against pace/spin, bowling by phase
    scope_mask = {'all': pd.Series(True, index=B.index), 'ipl': B.competition == MAIN_LEAGUE,
                  'fr': B.competition.isin(FRANCHISE_LEAGUES), 'intl': B.topintl}
    roles = {}
    for per, plab, pk in PERIODS:
        pm = B.date >= {'12m': year_from, '24m': recent_from, 'career': '0'}[per]
        for sc, slab, sk in SCOPES:
            x = B[pm & scope_mask[sc]]
            out = {}
            f = x[x.wides == 0]
            for col, labs, minb in (('posg', [(l, m) for l, _, m in ROLES_BAT], None), ('pace', [('Against pace', 300), ('Against spin', 200)], None)):
                g = f.groupby([col, 'batter']).agg(balls=('is0', 'size'), runs=('runs_bat', 'sum'), bnds=('isb', 'sum'), inns=('match_id', 'nunique'), par=('par_r', 'sum'))
                o = x[x.outme == 1].groupby([col, 'batter']).size()
                g['outs'] = o.reindex(g.index).fillna(0)
                g['sr'] = 100 * g.runs / g.balls; g['avg'] = g.runs / g.outs.where(g.outs > 0); g['rap'] = 100 * (g.runs - g.par) / g.balls
                g['bnd'] = 100 * g.bnds / g.balls
                for lab, m in labs:
                    if lab not in g.index.get_level_values(0): out[lab] = g.iloc[:0].droplevel(0); continue
                    t = g.xs(lab, level=0)
                    out[lab] = t[t.balls >= m * pk * sk].sort_values('runs', ascending=False)
            g = x.groupby(['phase', 'bowler']).agg(balls=('legal', 'sum'), runs=('conc', 'sum'), wkts=('bwk', 'sum'), dots=('bdot', 'sum'),
                                                   inns=('match_id', 'nunique'), pc=('par_c', 'sum'))
            g['econ'] = 6 * g.runs / g.balls.where(g.balls > 0); g['bpw'] = g.balls / g.wkts.where(g.wkts > 0)
            g['dot'] = 100 * g.dots / g.balls.where(g.balls > 0); g['rsv'] = 24 * (g.pc - g.runs) / g.balls.where(g.balls > 0)
            for p in PHASES:
                t = g.xs(p, level=0) if p in g.index.get_level_values(0) else g.iloc[:0].droplevel(0)
                out[f'{p} bowlers'] = t[t.balls >= (240 if p != 'Death' else 180) * pk * sk].sort_values(['wkts', 'econ'], ascending=[False, True])
            roles[(per, sc)] = out

    return dict(scoring=scoring, outs=outs, wk=wk, bat=bat, bat_pct=bat_pct, bowl=bowl, bowl_pct=bowl_pct,
                cbat=cbat, cbat_pct=cbat_pct, cbowl=cbowl, cbowl_pct=cbowl_pct, ybat=ybat, ybat_pct=ybat_pct, ybowl=ybowl, ybowl_pct=ybowl_pct,
                form_bat=fyb, form_bowl=fyw, splits=splits, top_nations=TOP, btype=btype, bhand=bhand,
                mbat=mb.set_index('batter').sort_index(), mbowl=mw.set_index('bowler').sort_index(), roles=roles,
                recent_from=recent_from, year_from=year_from, n_bat=len(bat), n_bowl=len(bowl), n_cbat=len(cbat), n_cbowl=len(cbowl), gsize={k: d.grp.value_counts().to_dict() for k, d in (('bat', bat), ('bowl', bowl), ('cbat', cbat), ('cbowl', cbowl), ('ybat', ybat), ('ybowl', ybowl))},
                n_ybat=len(ybat), n_ybowl=len(ybowl))


def strengths(A, pid):
    """Plain-language strengths and weaknesses: a measure in his peers' top 20% is a strength, bottom 20% a weakness."""
    good, bad = [], []
    for measures, df, pc in ((BAT_MEASURES, A['bat'], A['bat_pct']), (BOWL_MEASURES, A['bowl'], A['bowl_pct'])):
        if pid not in pc.index: continue
        noun = df.at[pid, 'grp']
        for key, label, better, s_txt, w_txt in measures:
            p = pc.at[pid, key]
            if pd.isna(p): continue
            val = FMT[key].format(df.at[pid, key])
            if p >= 80: good.append((p, f'{s_txt} ({label.lower()} {val}, better than {int(p)}% of {noun})'))
            elif p <= 20: bad.append((100 - p, f'{w_txt} ({label.lower()} {val}, ' + (f'better than only {int(p)}% of {noun})' if p >= 1 else f'among the lowest of all {noun})')))
    return [t for _, t in sorted(good, reverse=True)], [t for _, t in sorted(bad, reverse=True)]
