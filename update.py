"""Keep CricketMarkt's data up to date, men's and women's. One command, safe to run as often as you like:

  python update.py           # daily: new Cricsheet matches -> rebuild tables -> details for new players -> fees (men) -> news -> checks
  python update.py full      # re-download everything from Cricsheet (also done automatically if the last run was 25+ days ago)
  python update.py refresh   # daily steps, plus look up every player's Wikidata/Wikipedia details again (monthly)

Each gender runs with CM_GENDER set (see src/paths.py): men's data in data/raw, data/clean, data/cache; women's in the same with _women.
If Cricsheet has nothing new, the rebuild is skipped (unless 'full' or 'refresh'). The checks run every time; a failed check
exits with code 1, so a scheduled run shows up as failed instead of quietly publishing bad numbers.
"""
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable


def run(gender, mode):
    env = {**os.environ, 'CM_GENDER': gender}
    sfx = '_women' if gender == 'female' else ''
    def step(*args, out=None):
        print(f'\n=== [{gender}] {" ".join(args)}', flush=True)
        return subprocess.run([PY, *args], cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT if out else None).returncode
    if step('src/fetch.py', 'full' if mode == 'full' else 'update'): sys.exit(f'{gender}: download failed')
    st = json.loads((ROOT / 'data' / f'raw{sfx}' / 'state.json').read_text())
    changed = st.get('last_new', 0) + st.get('last_changed', 0)
    if changed or mode in ('full', 'refresh') or not (ROOT / 'data' / f'clean{sfx}' / 'performances.parquet').exists():
        if step('src/build.py'): sys.exit(f'{gender}: build failed')
        if step('src/enrich.py', *(['refresh'] if mode == 'refresh' else [])): sys.exit(f'{gender}: enrich failed')
        if gender == 'male':                                                   # fees: IPL only for now
            step('src/wiki_fees_fetch.py', 'refresh' if mode == 'refresh' else 'recent')   # a Wikipedia hiccup is not fatal: cached pages are used
            if step('src/fees_wiki.py'): sys.exit('fees failed')
    else:
        print(f'\n[{gender}] no new or changed matches: tables left as they are')
    step('src/photo_credits.py')                                            # new photos get their author and licence (not fatal)
    step('src/fixtures.py')                                                 # upcoming matches from Wikipedia (not fatal)
    if step('src/news.py'): print(f'[{gender}] news feeds failed: keeping the headlines from the last run')   # never fatal
    f = ROOT / 'data' / f'checks{sfx}.txt'
    with open(f, 'w') as out:
        rc = step('src/checks.py', out=out)
    txt = f.read_text()
    print(f'\n[{gender}] ' + txt.splitlines()[-1])
    if rc or 'FAILED CHECKS: none' not in txt:
        sys.exit(f'{gender}: checks failed, see {f.relative_to(ROOT)}')


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'update'
    for g in ('male', 'female'):
        run(g, mode)
