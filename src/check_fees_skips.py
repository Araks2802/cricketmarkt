"""Show examples of rows the fees parser rejects for an unreadable price, by year and section."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import fees_wiki as W
from wiki_tables import tables, plain

ROOT = Path(__file__).resolve().parents[1]
for y in sys.argv[1:] or ['2019', '2024', '2026', '2020']:
    text = (ROOT / 'data' / 'cache' / 'wiki_fees' / f'{y}.txt').read_text()
    for t in tables(text):
        kind = next((v for k, v in W.KIND if k in t['section'].lower()), None)
        if not kind or not t['headers']: continue
        name, team, pr, base = W.pick(t['headers'], int(y))
        if name is None or pr is None: continue
        bad = [r for r in t['rows'] if not (len(r) == 1 and r[0][0]) and len(r) >= len(t['headers']) and W.price(r[pr][1], t['headers'][pr])[0] is None]
        if bad:
            print(f"{y} [{t['section']}] price column = {plain(t['headers'][pr])!r}, team column = {plain(t['headers'][team]) if team is not None else None!r}; {len(bad)} rejected, e.g.:")
            for r in bad[:3]: print('    name', plain(r[name][1])[:30], '| price cell', repr(r[pr][1][:60]), '| team cell', repr(r[team][1][:40]) if team is not None else '')
