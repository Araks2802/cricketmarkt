"""Keep CricketMarkt's data up to date. One command, safe to run as often as you like:

  python update.py           # daily: new Cricsheet matches -> rebuild tables -> details for new players -> fees -> checks
  python update.py full      # re-download everything from Cricsheet (also done automatically if the last run was 25+ days ago)
  python update.py refresh   # daily steps, plus look up every player's Wikidata/Wikipedia details again (monthly)

If Cricsheet has nothing new, the rebuild is skipped (unless 'full' or 'refresh'). The checks run every time; a failed check
exits with code 1, so a scheduled run shows up as failed instead of quietly publishing bad numbers.
"""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable


def step(*args):
    print(f'\n=== {" ".join(args)}', flush=True)
    return subprocess.run([PY, *args], cwd=ROOT).returncode


def main(mode):
    sys.path.insert(0, str(ROOT / 'src'))
    import fetch
    changed = fetch.main('full' if mode == 'full' else 'update')
    if changed or mode in ('full', 'refresh') or not (ROOT / 'data' / 'clean' / 'performances.parquet').exists():
        if step('src/build.py'): sys.exit('build failed')
        if step('src/enrich.py', *(['refresh'] if mode == 'refresh' else [])): sys.exit('enrich failed')
        step('src/wiki_fees_fetch.py', 'refresh' if mode == 'refresh' else 'recent')   # a Wikipedia hiccup is not fatal: cached pages are used
        if step('src/fees_wiki.py'): sys.exit('fees failed')
    else:
        print('\nno new or changed matches: tables left as they are')
    if step('src/news.py'): print('news feeds failed: keeping the headlines from the last run')   # never fatal
    with open(ROOT / 'data' / 'checks.txt', 'w') as out:
        rc = subprocess.run([PY, 'src/checks.py'], cwd=ROOT, stdout=out, stderr=subprocess.STDOUT).returncode
    txt = (ROOT / 'data' / 'checks.txt').read_text()
    print('\n' + txt.splitlines()[-1])
    if rc or 'FAILED CHECKS: none' not in txt:
        sys.exit('checks failed: see data/checks.txt')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'update')
