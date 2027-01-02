"""Numbers for the site pages, computed once from data/clean/ (about a minute). Used by site/build.py.

All figures are men's T20 (internationals and every league Cricsheet covers). Standard scorecard definitions (see data/NOTES.md).
Phases: powerplay = overs 1-6, middle = 7-15, death = 16-20; The Hundred: first 25 balls, middle 50, last 25.
"""
from pathlib import Path
import numpy as np
import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from paths import ROOT, CLEAN as C
NOT_BOWLER = {'run out', 'retired hurt', 'retired out', 'retired not out', 'obstructing the field', 'timed out', 'handled the ball'}


def load():
    M = pd.read_parquet(C / 'matches.parquet')
    PF = pd.read_parquet(C / 'performances.parquet')
    D = pd.read_csv(C / 'player_details.csv', dtype=str)
    F = pd.read_csv(C / 'ipl_fees.csv') if (C / 'ipl_fees.csv').exists() else pd.DataFrame(columns=[       # women: no fees yet
        'year', 'status', 'name', 'team', 'price_cr', 'price_usd', 'base_cr', 'base_usd', 'player_id', 'match', 'wiki_page', 'source', 'disputed'])
    return M, PF, D, F


def batting_table(pf, keys):
    """Batting totals grouped by `keys` (e.g. ['player', 'competition']): innings, runs, balls, average, strike rate, 50s, 100s, best."""
    b = pf[pf.batted]
    g = b.groupby(keys)
    t = pd.DataFrame({'inns': g.size(), 'runs': g.runs.sum(), 'balls': g.balls_faced.sum(), 'outs': g.how_out.count(),
                      'fours': g.fours.sum(), 'sixes': g.sixes.sum(),
                      'fifties': g.runs.apply(lambda s: int(((s >= 50) & (s < 100)).sum())), 'hundreds': g.runs.apply(lambda s: int((s >= 100).sum()))})
    t['avg'] = t.runs / t.outs.where(t.outs > 0)
    t['sr'] = 100 * t.runs / t.balls.where(t.balls > 0)
    best = b.assign(no=b.how_out.isna()).sort_values(['runs', 'no'], ascending=False).groupby(keys).head(1).set_index(keys)
    t['best'] = best.apply(lambda r: f"{int(r.runs)}{'*' if r.no else ''}", axis=1).reindex(t.index)
    return t


def bowling_table(pf, keys):
    """Bowling totals grouped by `keys`: balls, runs, wickets, economy, average, strike rate, best figures."""
    w = pf[pf.bowled & (pf.balls_bowled > 0)]
    g = w.groupby(keys)
    t = pd.DataFrame({'inns': g.size(), 'balls': g.balls_bowled.sum(), 'runs': g.runs_conceded.sum(), 'wkts': g.wickets.sum(), 'dots': g.dots.sum(),
                      'fourw': g.wickets.apply(lambda s: int((s >= 4).sum()))})
    t['overs'] = (t.balls // 6).astype(int).astype(str) + np.where(t.balls % 6, '.' + (t.balls % 6).astype(int).astype(str), '')
    t['econ'] = 6 * t.runs / t.balls.where(t.balls > 0)
    t['avg'] = t.runs / t.wkts.where(t.wkts > 0)
    t['bsr'] = t.balls / t.wkts.where(t.wkts > 0)
    best = w.sort_values(['wickets', 'runs_conceded'], ascending=[False, True]).groupby(keys).head(1).set_index(keys)
    t['best'] = (best.wickets.astype(int).astype(str) + '/' + best.runs_conceded.astype(int).astype(str)).reindex(t.index)
    return t


def phases(M):
    """Per player and phase, career and last 24 months: batting runs, balls, strike rate; bowling balls, runs, wickets, economy."""
    B = pd.read_parquet(C / 'balls.parquet', columns=['match_id', 'over', 'batter', 'bowler', 'runs_bat', 'wides', 'noballs', 'out_player', 'out_kind'])
    B = B.merge(M[['match_id', 'competition', 'date']], on='match_id')
    # T20: powerplay overs 1-6, middle 7-15, death 16-20. The Hundred (stored as 20 sets of 5 balls): its powerplay is the first
    # 25 balls (sets 1-5), death the last 25 (sets 16-20), middle the 50 in between.
    t20 = pd.cut(B.over, [-1, 5, 14, 19], labels=['Powerplay', 'Middle', 'Death'])
    hun = pd.cut(B.over, [-1, 4, 14, 19], labels=['Powerplay', 'Middle', 'Death'])
    B['phase'] = t20.where(B.competition != 'The Hundred', hun)
    today = pd.Timestamp.now(tz='UTC').normalize().tz_localize(None)
    recent = (today - pd.DateOffset(months=24)).strftime('%Y-%m-%d')
    out = {}
    for lab, x in (('career', B), ('recent', B[B.date >= recent])):
        bat = x[x.wides == 0].assign(out=lambda d: (d.out_player == d.batter).astype(int)) \
            .groupby(['batter', 'phase'], observed=True).agg(runs=('runs_bat', 'sum'), balls=('runs_bat', 'size'), outs=('out', 'sum'))
        bat['sr'] = 100 * bat.runs / bat.balls
        legal = (x.wides == 0) & (x.noballs == 0)
        bw = x.assign(lb=legal.astype(int), conc=x.runs_bat + x.wides + x.noballs, wk=(x.out_player.notna() & ~x.out_kind.isin(NOT_BOWLER)).astype(int)) \
            .groupby(['bowler', 'phase'], observed=True).agg(balls=('lb', 'sum'), runs=('conc', 'sum'), wkts=('wk', 'sum'))
        bw['econ'] = 6 * bw.runs / bw.balls.where(bw.balls > 0)
        out[lab] = (bat, bw)
    return out, recent
