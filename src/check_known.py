"""Stage 1 accuracy check: our T20I totals for well-known players against the figures on their Wikipedia page.

  python src/check_known.py
Wikipedia's infobox is updated by hand, so small gaps for active players are expected; retired players should match exactly.
Afghanistan matches are withheld by Cricsheet, so Afghan players (and others' games against Afghanistan) come out short.
"""
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import enrich as E

ROOT = Path(__file__).resolve().parents[1]; C = ROOT / 'data' / 'clean'
# (Wikipedia title, Cricsheet name as on scorecards); retired from T20Is marked *
KNOWN = [('Virat Kohli', 'V Kohli', '*'), ('Rohit Sharma', 'RG Sharma', '*'), ('David Warner', 'DA Warner', '*'), ('Tim Southee', 'TG Southee', '*'),
         ('Babar Azam', 'Babar Azam', ''), ('Jos Buttler', 'JC Buttler', ''), ('Suryakumar Yadav', 'SA Yadav', ''), ('Shakib Al Hasan', 'Shakib Al Hasan', '*'),
         ('Mitchell Starc', 'MA Starc', '*'), ('Rashid Khan', 'Rashid Khan', ''), ('Mohammad Nabi', 'Mohammad Nabi', '')]

PF = pd.read_parquet(C / 'performances.parquet'); pl = pd.read_csv(C / 'players.csv', dtype=str)
t20i = PF[PF.competition == 'T20 International']
wp, _ = E.wikipedia([k[0] for k in KNOWN])
rows = []
for title, cs, ret in KNOWN:
    ids = pl[pl.name == cs].player_id.tolist()
    me = t20i[t20i.player.isin(ids)]
    w = wp.get(title, {})
    rows.append(dict(player=title + (' (retired from T20Is)' if ret else ''), ours_m=me.match_id.nunique(), wiki_m=w.get('t20i_matches'),
                     ours_runs=int(me.runs.sum()), wiki_runs=w.get('t20i_runs'), ours_wkts=int(me.wickets.sum()), wiki_wkts=w.get('t20i_wickets'),
                     batting=w.get('batting'), bowling=w.get('bowling')))
R = pd.DataFrame(rows)
pd.set_option('display.width', 250)
print(R.to_string(index=False))
