"""Compare the Wikipedia fees with the old Cricbuzz-based file (kept locally only), player by player, for sold and retained."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; C = ROOT / 'data' / 'clean'
W = pd.read_csv(C / 'ipl_fees.csv'); O = pd.read_csv(C / 'ipl_fees_old.csv') if (C / 'ipl_fees_old.csv').exists() else None
if O is None:
    raise SystemExit('run fees.py first and save its output as data/clean/ipl_fees_old.csv')
O = O.rename(columns={'status': 'status_old', 'team': 'team_old', 'price_cr': 'price_old'})
for st in ('sold', 'retained'):
    w = W[(W.status == st) & W.player_id.notna()][['year', 'player_id', 'name', 'team', 'price_cr', 'price_usd']]
    o = O[(O.status_old == st) & O.player_id.notna()][['year', 'player_id', 'team_old', 'price_old']]
    j = w.merge(o, on=['year', 'player_id'], how='inner')
    j['team_ok'] = j.team == j.team_old
    j['price_ok'] = (j.price_cr - j.price_old).abs() < 0.011
    print(f'\n{st}: {len(j)} player-years in both | same team {j.team_ok.mean():.1%} | same price {j[j.price_cr.notna()].price_ok.mean():.1%} (rupee years)')
    bad = j[~j.team_ok | (j.price_cr.notna() & ~j.price_ok)]
    pd.set_option('display.width', 220)
    print(bad.head(25)[['year', 'name', 'team', 'team_old', 'price_cr', 'price_old']].to_string(index=False))
    only_old = o.merge(w[['year', 'player_id']], on=['year', 'player_id'], how='left', indicator=True)
    print(f'  in the old file but not on Wikipedia: {(only_old._merge == "left_only").sum()} (by year {only_old[only_old._merge == "left_only"].groupby("year").size().to_dict()})')
