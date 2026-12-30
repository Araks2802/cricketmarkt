"""Stage 1, step 1: get men's T20 matches from Cricsheet into data/raw/matches/<match id>.json.

  python src/fetch.py full     # first run, or a full refresh: all_male_json.zip (about 130 MB), keep the T20s
  python src/fetch.py update   # daily: the 'recently added' zip (2, 7 or 30 days, picked from the last update date)

Only men's T20 matches are kept: match_type 'T20' (leagues and domestic) or 'IT20' (internationals).
A match file that changed upstream (Cricsheet corrects matches) replaces the old one. The register (people.csv,
names.csv: ids for every player, with their ESPNcricinfo ids) is downloaded on every run.
data/raw/manifest.csv lists every match kept, with a hash so changes can be spotted. data/raw/state.json has the
last update time. Source and licence: Cricsheet, Open Data Commons Attribution License (see data/NOTES.md).
"""
import hashlib, io, json, sys, time, zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from paths import ROOT, RAW, GENDER

MATCHES = RAW / 'matches'; DL = RAW / 'downloads'
BASE = 'https://cricsheet.org'
KEEP_TYPES = {'T20', 'IT20'}
UA = {'User-Agent': 'CricketMarkt data updater (personal, non-commercial; credits Cricsheet)'}


def get(url, tries=3):
    for k in range(tries):
        try:
            with urlopen(Request(url, headers=UA), timeout=600) as r:
                return r.read()
        except Exception as e:
            if k == tries - 1: raise
            print(f'  retry {url}: {e}'); time.sleep(10 * (k + 1))


def load_manifest():
    f = RAW / 'manifest.csv'
    return pd.read_csv(f, dtype={'match_id': str}).set_index('match_id') if f.exists() else pd.DataFrame(columns=['date', 'match_type', 'event', 'sha1', 'added']).rename_axis('match_id')


def take_zip(blob, man):
    """Keep the men's T20 matches in a Cricsheet zip. Returns (new, changed, skipped_other_formats)."""
    new = changed = other = 0
    now = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for n in z.namelist():
            if not n.endswith('.json'): continue
            b = z.read(n); info = json.loads(b)['info']
            if info.get('match_type') not in KEEP_TYPES or info.get('gender') != GENDER:
                other += 1; continue
            mid = Path(n).stem; h = hashlib.sha1(b).hexdigest()
            if mid in man.index and man.at[mid, 'sha1'] == h: continue
            if mid in man.index: changed += 1
            else: new += 1
            (MATCHES / f'{mid}.json').write_bytes(b)
            man.loc[mid] = dict(date=info['dates'][0], match_type=info['match_type'], event=info.get('event', {}).get('name', ''), sha1=h, added=now)
    return new, changed, other


def main(mode):
    MATCHES.mkdir(parents=True, exist_ok=True); DL.mkdir(parents=True, exist_ok=True); (RAW / 'register').mkdir(exist_ok=True)
    man = load_manifest()
    state_f = RAW / 'state.json'; state = json.loads(state_f.read_text()) if state_f.exists() else {}
    if mode == 'full' or not len(man):
        local = DL / f'all_{GENDER}_json.zip'
        if local.exists() and mode == 'full-local':
            blob = local.read_bytes()
        else:
            print(f'downloading all_{GENDER}_json.zip ...'); blob = get(f'{BASE}/downloads/all_{GENDER}_json.zip'); local.write_bytes(blob)
        src = f'all_{GENDER}_json.zip'
    else:
        last = datetime.fromisoformat(state['last_update'])
        days = (datetime.now(timezone.utc) - last).days
        if days > 25:                         # too long since the last run: the 30-day file might miss matches, take everything
            print(f'last update {days} days ago: doing a full refresh'); return main('full')
        win = 2 if days < 2 else 7 if days < 7 else 30
        src = f'recently_added_{win}_{GENDER}_json.zip'; print(f'downloading {src} (last update {days} days ago) ...')
        blob = get(f'{BASE}/downloads/{src}')
    new, changed, other = take_zip(blob, man)
    for f in ('people.csv', 'names.csv'):
        (RAW / 'register' / f).write_bytes(get(f'{BASE}/register/{f}'))
    man.sort_index().to_csv(RAW / 'manifest.csv')
    state.update(last_update=datetime.now(timezone.utc).isoformat(timespec='seconds'), last_source=src, last_new=new, last_changed=changed)
    state_f.write_text(json.dumps(state, indent=1))
    print(f'{src}: {new} new T20 matches, {changed} updated, {other} other formats skipped. Total kept: {len(man)}')
    return new + changed


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'update')
