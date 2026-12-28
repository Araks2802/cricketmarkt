"""Spot-check the news tags: random headlines with the players they were tagged with, and which rule fired."""
import json, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; C = ROOT / 'data' / 'clean'
items = {x['link']: x for x in json.loads((ROOT / 'data' / 'cache' / 'news.json').read_text())}
T = pd.read_csv(C / 'news_players.csv'); D = pd.read_csv(C / 'player_details.csv', dtype=str).set_index('player_id')
n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
for r in T.sample(min(n, len(T)), random_state=7).itertuples():
    it = items[r.link]; full = str(D.title.get(r.player_id, '')).split(' (')[0]
    rule = 'full name' if full.lower() in (it['title'] + ' ' + it['summary']).lower() else 'surname'
    print(f"[{rule:9s}] {full:24s} <- {it['title'][:110]}")
print('\ntags per headline:', T.groupby('link').size().value_counts().sort_index().to_dict())
