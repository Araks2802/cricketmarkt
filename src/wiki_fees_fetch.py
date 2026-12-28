"""Download the wikitext of Wikipedia's 'List of YEAR Indian Premier League personnel changes' pages (2009-2026) and the 2008
auction article into data/cache/wiki_fees/<year>.txt, with the revision id, so the parser can be built and rerun offline.

  python src/wiki_fees_fetch.py          # only years not cached yet
  python src/wiki_fees_fetch.py refresh  # all years again (a page may have been corrected)
Wikipedia text is CC BY-SA: we keep the facts (who, which team, how much) and credit the pages.
"""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from enrich import get_json

ROOT = Path(__file__).resolve().parents[1]; OUT = ROOT / 'data' / 'cache' / 'wiki_fees'
from datetime import date as _date
# every season from 2009 to next year's (the auction for next season is held in December); a page that does not exist yet is skipped
TITLES = {y: f'List of {y} Indian Premier League personnel changes' for y in range(2009, _date.today().year + 2)}
TITLES[2008] = '2008 Indian Premier League player auction'


def main(mode='missing'):
    """mode: 'missing' = only uncached years; 'recent' = also the two latest seasons (still being edited); 'refresh' = all."""
    from datetime import date
    OUT.mkdir(parents=True, exist_ok=True)
    recent = {date.today().year, date.today().year + 1, date.today().year - 1}
    for y, t in sorted(TITLES.items()):
        f = OUT / f'{y}.txt'
        if f.exists() and not (mode == 'refresh' or (mode == 'recent' and y in recent)): continue
        r = get_json('https://en.wikipedia.org/w/api.php', {'action': 'query', 'prop': 'revisions', 'rvprop': 'content|ids|timestamp', 'rvslots': 'main',
                                                            'titles': t, 'redirects': 1, 'format': 'json', 'formatversion': 2})
        pg = r['query']['pages'][0]
        if pg.get('missing'):
            print(f'{y}: no page "{t}"'); continue
        rev = pg['revisions'][0]
        f.write_text(rev['slots']['main']['content'])
        (OUT / f'{y}.json').write_text(json.dumps(dict(title=pg['title'], revid=rev['revid'], timestamp=rev['timestamp'])))
        print(f'{y}: {pg["title"]} (revision {rev["revid"]}, {len(rev["slots"]["main"]["content"]):,} characters)')
        time.sleep(3)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'missing')
