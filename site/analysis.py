"""Player analysis for the site: how a player compares with his peers, how he scores, how he gets out, his best days and his form.
Computed once for every player (about 20 seconds) and used by site/build.py.

Peer comparison: every player with at least 300 balls faced (batting) or bowled (bowling) in the last 24 months, all men's T20
competitions together. A percentile of 85 means he is better than 85% of that group on the measure (for economy, dot balls faced
and balls per wicket, lower is better and the percentile is turned round so that higher is always better).
Phase measures need at least 60 balls in that phase.
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; C = ROOT / 'data' / 'clean'
NOT_BOWLER = {'run out', 'retired hurt', 'retired out', 'retired not out', 'obstructing the field', 'timed out', 'handled the ball'}
NOT_OUT_KINDS = {'retired hurt', 'retired not out'}
MIN_BALLS, MIN_PHASE = 300, 60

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


def _phase(B):
    t20 = pd.cut(B.over, [-1, 5, 14, 19], labels=['pp', 'mid', 'death'])
    hun = pd.cut(B.over, [-1, 4, 14, 19], labels=['pp', 'mid', 'death'])
    return t20.where(B.competition != 'The Hundred', hun).astype(str)


def _pct(df, measures, minb):
    """Percentile (0-100, higher = better) of each qualified player on each measure."""
    out = pd.DataFrame(index=df.index)
    for key, _, better, *_ in measures:
        v = df[key]
        ok = v.notna() & (df[f'{key}_n'] >= minb if f'{key}_n' in df else True)
        r = (v[ok] * better).rank(pct=True, method='average')
        out[key] = (100 * (r - 0.5 / ok.sum())).round()            # midpoint rank: the single best of 400 is 100, the worst 0
    return out


def compute(M, PF):
    B = pd.read_parquet(C / 'balls.parquet', columns=['match_id', 'over', 'batter', 'bowler', 'runs_bat', 'wides', 'noballs', 'out_player', 'out_kind'])
    B = B.merge(M[['match_id', 'competition', 'date']], on='match_id')
    B['phase'] = _phase(B)
    faced = B[B.wides == 0]
    legal = (B.wides == 0) & (B.noballs == 0)
    B['conc'] = B.runs_bat + B.wides + B.noballs
    B['bwk'] = (B.out_player.notna() & ~B.out_kind.isin(NOT_BOWLER)).astype(int)
    recent_from = (pd.Timestamp(M.date.max()) - pd.DateOffset(months=24)).strftime('%Y-%m-%d')

    # ---- scoring breakdown (career): share of balls faced that were dots, 1s, 2s, 3s, 4s, 6s
    rb = faced.runs_bat.clip(upper=6).map({0: '0', 1: '1', 2: '2', 3: '3', 4: '4', 5: '5', 6: '6'})
    scoring = faced.assign(k=rb).groupby(['batter', 'k']).size().unstack(fill_value=0)
    for k in '0123456':
        if k not in scoring: scoring[k] = 0

    # ---- dismissals (career): how he gets out, and how his wickets come
    outs = B[B.out_player.notna() & ~B.out_kind.isin(NOT_OUT_KINDS)].groupby(['out_player', 'out_kind']).size()
    wk = B[B.bwk == 1].groupby(['bowler', 'out_kind']).size()

    # ---- peer comparison, last 24 months
    r = faced[faced.date >= recent_from]
    g = r.groupby('batter')
    bat = pd.DataFrame({'balls': g.size(), 'runs': g.runs_bat.sum(), 'dots': g.runs_bat.apply(lambda s: int((s == 0).sum())),
                        'bnds': g.runs_bat.apply(lambda s: int(s.isin([4, 6]).sum()))})
    o = B[(B.date >= recent_from) & B.out_player.notna() & ~B.out_kind.isin(NOT_OUT_KINDS)].groupby('out_player').size()
    bat['outs'] = o.reindex(bat.index).fillna(0)
    bat['sr'] = 100 * bat.runs / bat.balls
    bat['avg'] = bat.runs / bat.outs.where(bat.outs > 0)
    bat['bnd'] = 100 * bat.bnds / bat.balls
    bat['dot'] = 100 * bat.dots / bat.balls
    ph = r.groupby(['batter', 'phase']).agg(n=('runs_bat', 'size'), runs=('runs_bat', 'sum'))
    for p in ('pp', 'death'):
        x = ph.xs(p, level='phase') if p in ph.index.get_level_values('phase') else pd.DataFrame(columns=['n', 'runs'])
        bat[f'{p}_sr_n'] = x.n.reindex(bat.index).fillna(0)
        bat[f'{p}_sr'] = (100 * x.runs / x.n).reindex(bat.index).where(bat[f'{p}_sr_n'] >= MIN_PHASE)
    bat = bat[bat.balls >= MIN_BALLS]
    bat_pct = _pct(bat, BAT_MEASURES, MIN_PHASE)

    rw = B[(B.date >= recent_from)].assign(lb=legal.astype(int), dotb=(legal & (B.conc == 0)).astype(int))
    g = rw.groupby('bowler')
    bowl = pd.DataFrame({'balls': g.lb.sum(), 'runs': g.conc.sum(), 'wkts': g.bwk.sum(), 'dots': g.dotb.sum()})
    bowl['econ'] = 6 * bowl.runs / bowl.balls.where(bowl.balls > 0)
    bowl['bpw'] = bowl.balls / bowl.wkts.where(bowl.wkts > 0)
    bowl['dot'] = 100 * bowl.dots / bowl.balls.where(bowl.balls > 0)
    ph = rw.groupby(['bowler', 'phase']).agg(n=('lb', 'sum'), runs=('conc', 'sum'))
    for p in ('pp', 'death'):
        x = ph.xs(p, level='phase')
        bowl[f'{p}_econ_n'] = x.n.reindex(bowl.index).fillna(0)
        bowl[f'{p}_econ'] = (6 * x.runs / x.n.where(x.n > 0)).reindex(bowl.index).where(bowl[f'{p}_econ_n'] >= MIN_PHASE)
    bowl = bowl[bowl.balls >= MIN_BALLS]
    bowl_pct = _pct(bowl, BOWL_MEASURES, MIN_PHASE)

    # ---- form by calendar year (all competitions)
    pf = PF.assign(year=PF.date.str[:4])
    fb = pf[pf.batted].groupby(['player', 'year']).agg(inns=('runs', 'size'), runs=('runs', 'sum'), balls=('balls_faced', 'sum'))
    fw = pf[pf.bowled & (pf.balls_bowled > 0)].groupby(['player', 'year']).agg(balls=('balls_bowled', 'sum'), conc=('runs_conceded', 'sum'), wkts=('wickets', 'sum'))

    return dict(scoring=scoring, outs=outs, wk=wk, bat=bat, bat_pct=bat_pct, bowl=bowl, bowl_pct=bowl_pct, form_bat=fb, form_bowl=fw,
                recent_from=recent_from, n_bat=len(bat), n_bowl=len(bowl))


def strengths(A, pid):
    """Plain-language strengths and weaknesses: a measure in his peers' top 20% is a strength, bottom 20% a weakness."""
    good, bad = [], []
    for kind, measures, df, pc, noun in (('bat', BAT_MEASURES, A['bat'], A['bat_pct'], 'batters'), ('bowl', BOWL_MEASURES, A['bowl'], A['bowl_pct'], 'bowlers')):
        if pid not in pc.index: continue
        for key, label, better, s_txt, w_txt in measures:
            p = pc.at[pid, key]
            if pd.isna(p): continue
            val = FMT[key].format(df.at[pid, key])
            if p >= 80: good.append((p, f'{s_txt} ({label.lower()} {val}, better than {int(p)}% of {noun})'))
            elif p <= 20: bad.append((100 - p, f'{w_txt} ({label.lower()} {val}, ' + (f'better than only {int(p)}% of {noun})' if p >= 1 else f'among the lowest of all {noun})')))
    return [t for _, t in sorted(good, reverse=True)], [t for _, t in sorted(bad, reverse=True)]
