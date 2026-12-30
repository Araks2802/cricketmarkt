"""Author and licence of every player photo, from Wikimedia Commons, so each photo can be credited the way its licence asks.

  python src/photo_credits.py           # only photos not looked up yet (daily)
  python src/photo_credits.py refresh   # every photo again

Output: data/cache/photo_credits.json (data/cache_women/ for the women's site): {file name: {author, licence, licence_url, ok}}.
'ok' is False for a photo whose licence we cannot meet on the site (no licence found, or a non-free one); the site then shows initials instead.
"""
import html, json, re, sys, time
from pathlib import Path
from urllib.parse import unquote
import pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from paths import CLEAN as C, CACHE
from enrich import get_json

API = 'https://commons.wikimedia.org/w/api.php'
FREE = re.compile(r'^(CC0|CC BY(-SA)?( \d\.\d)?|Public domain|PD|PDM|Attribution|GFDL|FAL|GODL|OGL|Copyrighted free use)', re.I)


def file_name(url):
    return unquote(str(url).rsplit('/', 1)[-1]).replace('_', ' ')


def plain(v):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', v or ''))).strip()


def main(refresh=False):
    D = pd.read_csv(C / 'player_details.csv', dtype=str)
    names = sorted({file_name(u) for u in D.photo.dropna()})
    f = CACHE / 'photo_credits.json'
    got = json.loads(f.read_text()) if f.exists() and not refresh else {}
    todo = [n for n in names if n not in got]
    print(f'{len(names):,} photos, {len(todo):,} to look up')
    for k in range(0, len(todo), 50):
        chunk = todo[k:k + 50]
        try:
            r = get_json(API, {'action': 'query', 'titles': '|'.join('File:' + n for n in chunk), 'prop': 'imageinfo', 'iiprop': 'extmetadata',
                               'iiextmetadatafilter': 'Artist|Credit|LicenseShortName|LicenseUrl|UsageTerms', 'format': 'json', 'formatversion': 2})
        except Exception as e:
            print(f'  stopped at {k} ({e}); the rest next run'); break
        back = {x['to']: x['from'] for x in r['query'].get('normalized', [])}
        for pg in r['query']['pages']:
            name = back.get(pg['title'], pg['title']).split(':', 1)[-1]
            md = (pg.get('imageinfo') or [{}])[0].get('extmetadata', {})
            lic = plain(md.get('LicenseShortName', {}).get('value')) or plain(md.get('UsageTerms', {}).get('value'))
            author = plain(md.get('Artist', {}).get('value')) or plain(md.get('Credit', {}).get('value'))
            got[name] = dict(author=author[:120], licence=lic, licence_url=md.get('LicenseUrl', {}).get('value', ''), ok=bool(lic and FREE.search(lic)))
        for n in chunk: got.setdefault(n, dict(author='', licence='', licence_url='', ok=False))   # missing file: no photo
        f.write_text(json.dumps(got, ensure_ascii=False))
        time.sleep(1)
    ok = sum(1 for n in names if got.get(n, {}).get('ok'))
    print(f'credits known for {ok:,} of {len(names):,} photos; the rest show initials')


if __name__ == '__main__':
    main(refresh=len(sys.argv) > 1 and sys.argv[1] == 'refresh')
