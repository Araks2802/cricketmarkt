"""Check the Wikipedia fees parser: rows per year and status, skipped rows and why, and sold counts against the old file."""
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import fees_wiki as W

ROOT = Path(__file__).resolve().parents[1]
allr = []
for f in sorted((ROOT / 'data' / 'cache' / 'wiki_fees').glob('*.txt')):
    rows, sk = W.parse_year(int(f.stem), f.read_text()); allr += rows
    d = pd.DataFrame(rows)
    print(f.stem, d.groupby('status').size().to_dict() if len(d) else {}, ' skipped:', sk)
A = pd.DataFrame(allr)
pd.set_option('display.width', 220)
print(A.sample(14, random_state=3)[['year', 'status', 'name', 'wiki_link', 'team', 'price', 'currency', 'base_price']].to_string(index=False))
old_f = ROOT / 'data' / 'raw' / 'auction_history.csv'
if old_f.exists():
    old = pd.read_csv(old_f); old = old[old.auctionStatus == 'sold'].groupby('year').size()
    new = A[A.status == 'sold'].groupby('year').size()
    print(pd.DataFrame({'wikipedia_sold': new, 'old_file_sold': old}).fillna(0).astype(int).to_string())
