"""Stage 1, step 3: player details from free sources, joined on the ESPNcricinfo id.

  python src/enrich.py            # looks up only players not in the cache (daily updates)
  python src/enrich.py refresh    # looks everyone up again (monthly)

Wikidata (CC0): item, date of birth, country they play for (P1532, else citizenship P27), photo (P18), English Wikipedia page.
Wikipedia (CC BY-SA): from the 'Infobox cricketer' on each page: batting hand, bowling style, role, and the published
T20I career figures (used only to check our numbers). Photos are links to Wikimedia Commons; each photo has its own licence.
Output: data/clean/player_details.csv. Caches: data/cache/wikidata.csv, data/cache/wikipedia.json.
"""
import json, re, sys, time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; C = ROOT / 'data' / 'clean'; CACHE = ROOT / 'data' / 'cache'
UA = {'User-Agent': 'CricketMarkt/0.1 (personal non-commercial cricket stats site; contact via github.com/Araks2802)'}


def get_json(url, params, tries=6):
    for k in range(tries):
        try:
            req = Request(url + '?' + urlencode(params), headers={**UA, 'Accept': 'application/json'})
            with urlopen(req, timeout=120) as r:
                out = json.load(r)
            if isinstance(out, dict) and 'error' in out:          # the API answered, but with a refusal (rate limit, lag): wait and retry
                raise RuntimeError(f"API error: {out['error'].get('code')} {out['error'].get('info', '')[:120]}")
            return out
        except Exception as e:
            if k == tries - 1: raise
            print(f'  retry ({e})'); time.sleep(min(300, 60 * 2 ** k) if ('429' in str(e) or 'busy' in str(e)) else 15 * (k + 1))   # refused: back off 1, 2, 4 min...


def wikidata(ids):
    """Wikidata facts for ESPNcricinfo ids (strings). One query for every cricketer with an ESPNcricinfo id (about 32,000),
    matched here: Wikidata's query service can limit callers to one query a minute, so one big query beats many small ones."""
    q = """SELECT ?cid ?item ?dob ?sport_country ?citizen ?img ?article WHERE {
      ?item wdt:P2697 ?cid .
      OPTIONAL { ?item wdt:P569 ?dob } OPTIONAL { ?item wdt:P1532 ?sc . ?sc rdfs:label ?sport_country FILTER(lang(?sport_country)='en') }
      OPTIONAL { ?item wdt:P27 ?ct . ?ct rdfs:label ?citizen FILTER(lang(?citizen)='en') } OPTIONAL { ?item wdt:P18 ?img }
      OPTIONAL { ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> } }"""
    print('  wikidata: one query for every cricketer with an ESPNcricinfo id ...')
    r = get_json('https://query.wikidata.org/sparql', {'query': q, 'format': 'json'}, tries=6)
    want = set(ids)
    rows = [{k_: v['value'] for k_, v in b.items()} for b in r['results']['bindings'] if b['cid']['value'] in want]
    print(f'  wikidata: {len(r["results"]["bindings"]):,} rows returned, {len({x["cid"] for x in rows}):,} of {len(want):,} of our players found')
    if not rows: return pd.DataFrame(columns=['cid', 'item', 'dob', 'country', 'img', 'article'])
    d = pd.DataFrame(rows)
    for c in ('dob', 'sport_country', 'citizen', 'img', 'article'):
        if c not in d: d[c] = None
    d['country'] = d.sport_country.fillna(d.citizen)
    # one row per id: the first value of each field (a person can have two citizenships or two photos)
    return d.groupby('cid').agg(item=('item', 'first'), dob=('dob', 'first'), country=('country', 'first'), img=('img', 'first'), article=('article', 'first')).reset_index()


def wikidata_api(ids):
    """Wikidata facts through its main API (not the query service), resumable: progress is saved after every batch in
    data/cache/wd_progress.json, so a refused request or a stopped run loses nothing and the next run carries on.
      1. search 50 ESPNcricinfo ids at a time (haswbstatement:P2697=a|P2697=b...) -> Wikidata item ids
      2. read those items 50 at a time: date of birth, country, photo, English Wikipedia page, and their ESPNcricinfo ids
      3. read the names of the countries
    Returns (facts for every id found so far, ids known not to be on Wikidata)."""
    API = 'https://www.wikidata.org/w/api.php'
    f = CACHE / 'wd_progress.json'
    pr = json.loads(f.read_text()) if f.exists() else {'searched': [], 'qids': [], 'items': {}, 'countries': {}}
    save = lambda: f.write_text(json.dumps(pr))
    done = set(pr['searched']); todo = [i for i in ids if i not in done]
    print(f'  wikidata: {len(done):,} ids searched before, {len(todo):,} to search, {len(pr["items"]):,} items read so far')
    for k in range(0, len(todo), 50):
        chunk = todo[k:k + 50]
        try:
            r = get_json(API, {'action': 'query', 'list': 'search', 'srsearch': 'haswbstatement:' + '|'.join(f'P2697={i}' for i in chunk),
                               'srlimit': 50, 'srnamespace': 0, 'format': 'json'})
        except Exception as e:
            print(f'  wikidata search paused at {k}/{len(todo)} ({e}); it carries on next run'); break
        pr['qids'] = sorted(set(pr['qids']) | {h['title'] for h in r['query']['search']}); pr['searched'] += chunk; save()
        if k % 1000 == 0: print(f'  wikidata search {min(k + 50, len(todo))}/{len(todo)}')
        time.sleep(2)
    val = lambda e, p_: [c['mainsnak'].get('datavalue', {}).get('value') for c in e.get('claims', {}).get(p_, []) if c['mainsnak'].get('datavalue')]
    unread = [q for q in pr['qids'] if q not in pr['items']]
    for k in range(0, len(unread), 50):
        try:
            r = get_json(API, {'action': 'wbgetentities', 'ids': '|'.join(unread[k:k + 50]), 'props': 'claims|sitelinks', 'sitefilter': 'enwiki', 'format': 'json'})
        except Exception as e:
            print(f'  wikidata read paused at {k}/{len(unread)} ({e}); it carries on next run'); break
        for q, e in r.get('entities', {}).items():
            sc = [v['id'] for v in val(e, 'P1532')]; ct = [v['id'] for v in val(e, 'P27')]
            dob = val(e, 'P569'); img = val(e, 'P18'); art = e.get('sitelinks', {}).get('enwiki', {}).get('title')
            pr['items'][q] = dict(cids=[str(c) for c in val(e, 'P2697')], dob=dob[0]['time'].lstrip('+')[:10] if dob else None,
                                  c=(sc or ct or [None])[0], img=img[0] if img else None, article=art)
        save()
        if k % 1000 == 0: print(f'  wikidata read {min(k + 50, len(unread))}/{len(unread)}')
        time.sleep(2)
    cl = sorted({it['c'] for it in pr['items'].values() if it['c']} - set(pr['countries']))
    for k in range(0, len(cl), 50):
        try:
            r = get_json(API, {'action': 'wbgetentities', 'ids': '|'.join(cl[k:k + 50]), 'props': 'labels', 'languages': 'en', 'format': 'json'})
        except Exception as e:
            print(f'  country names paused ({e})'); break
        for q, e in r.get('entities', {}).items(): pr['countries'][q] = e.get('labels', {}).get('en', {}).get('value')
        save(); time.sleep(2)
    rows = [dict(cid=c, item=f'http://www.wikidata.org/entity/{q}', dob=it['dob'], country=pr['countries'].get(it['c']),
                 img=f'http://commons.wikimedia.org/wiki/Special:FilePath/{it["img"].replace(" ", "_")}' if it['img'] else None,
                 article=f'https://en.wikipedia.org/wiki/{it["article"].replace(" ", "_")}' if it['article'] else None)
            for q, it in pr['items'].items() for c in it['cids']]
    d = pd.DataFrame(rows, columns=['cid', 'item', 'dob', 'country', 'img', 'article']).drop_duplicates('cid')
    found = set(d.cid)
    # not on Wikidata = searched, and every item the searches returned has been read, and none of them has this id
    none_ = sorted(set(pr['searched']) - found) if not [q for q in pr['qids'] if q not in pr['items']] else []
    print(f'  wikidata: {len(found & set(ids)):,} of {len(set(ids)):,} players found so far')
    return d[d.cid.isin(set(ids))], none_


def clean_wiki(v):
    """Wikitext value -> plain text: [[a|b]] -> b, drop refs, templates and markup."""
    v = re.sub(r'<ref[^>]*/>|<ref.*?</ref>', '', v, flags=re.S)
    v = re.sub(r'\{\{(?:nowrap|nobr)\|([^}]*)\}\}', r'\1', v, flags=re.I)
    v = re.sub(r'\{\{[^{}]*\}\}', '', v)
    v = re.sub(r'\[\[(?:[^|\]]*\|)?([^\]]*)\]\]', r'\1', v)
    v = re.sub(r"<[^>]+>|'''?", '', v)
    return re.sub(r'\s+', ' ', v).strip(' ,;')


def infobox(text):
    """Fields of the 'Infobox cricketer' as a dict of plain text."""
    m = re.search(r'\{\{\s*Infobox cricketer', text, flags=re.I)
    if not m: return {}
    depth, k = 0, m.start()
    while k < len(text) - 1:                      # find the end of the template, allowing nested {{ }}
        if text.startswith('{{', k): depth += 1; k += 2; continue
        if text.startswith('}}', k):
            depth -= 1; k += 2
            if depth == 0: break
            continue
        k += 1
    body = text[m.end():k - 2]
    out = {}
    for part in re.split(r'\n\s*\|', '\n' + body):
        if '=' in part:
            key, val = part.split('=', 1); out[key.strip().lower()] = clean_wiki(val)
    return out


def t20i_figures(ib):
    """The T20I column of the infobox career table: matches, runs, wickets (None if absent)."""
    for n in range(1, 5):
        if 'T20I' in ib.get(f'column{n}', '') or 'Twenty20 International' in ib.get(f'column{n}', ''):
            num = lambda s: int(re.sub(r'[^\d]', '', s)) if re.search(r'\d', s or '') else None
            return dict(t20i_matches=num(ib.get(f'matches{n}')), t20i_runs=num(ib.get(f'runs{n}')), t20i_wickets=num(ib.get(f'wickets{n}')))
    return {}


def wikipedia(titles):
    """Infobox facts for English Wikipedia titles, 50 per request. Returns {title: {...}}."""
    out = {}; done = []
    for k in range(0, len(titles), 50):
        chunk = titles[k:k + 50]
        try:
            r = get_json('https://en.wikipedia.org/w/api.php', {'action': 'query', 'prop': 'revisions', 'rvprop': 'content', 'rvslots': 'main',
                                                                'titles': '|'.join(chunk), 'redirects': 1, 'format': 'json', 'formatversion': 2})
        except Exception as e:
            print(f'  wikipedia stopped at {k}/{len(titles)} ({e}); the rest is read next run'); break
        done += chunk
        back = {}
        for nm in r['query'].get('normalized', []) + r['query'].get('redirects', []): back[nm['to']] = back.get(nm['from'], nm['from'])
        for pg in r['query']['pages']:
            if 'revisions' not in pg: continue
            ib = infobox(pg['revisions'][0]['slots']['main']['content'])
            rec = dict(batting=ib.get('batting'), bowling=ib.get('bowling'), role=ib.get('role'), fullname=ib.get('fullname'),
                       height=ib.get('height'), **t20i_figures(ib))
            out[back.get(pg['title'], pg['title'])] = rec
        if k % 1000 == 0: print(f'  wikipedia {min(k + 50, len(titles))}/{len(titles)}')
        time.sleep(1)
    return out, done


def main(refresh=False):
    from urllib.parse import unquote
    CACHE.mkdir(parents=True, exist_ok=True)
    pl = pd.read_csv(C / 'players.csv', dtype=str)
    pl['cid'] = pl.key_cricinfo.str.replace(r'\.0$', '', regex=True)
    if refresh and (CACHE / 'wd_progress.json').exists(): (CACHE / 'wd_progress.json').unlink()
    wd, _none = wikidata_api(sorted(set(pl.cid.dropna())))
    for c in ('item', 'dob', 'country', 'img', 'article'):
        if c not in wd: wd[c] = None
    wd['title'] = wd.article.dropna().map(lambda u: unquote(u.rsplit('/wiki/', 1)[-1]).replace('_', ' ')).reindex(wd.index)
    wp_f = CACHE / 'wikipedia.json'
    wp = json.loads(wp_f.read_text()) if wp_f.exists() and not refresh else {}
    todo = sorted(set(wd.title.dropna()) - set(wp))
    if todo: print(f'wikipedia: reading {len(todo)} infoboxes')
    for k in range(0, len(todo), 500):                        # saved every 500 pages, so a stopped run loses little
        got, done = wikipedia(todo[k:k + 500]); wp.update(got)
        for t in done: wp.setdefault(t, {})                   # read, but no infobox: remember, so it is not asked again
        wp_f.write_text(json.dumps(wp))
        if len(done) < len(todo[k:k + 500]): break            # Wikipedia refused part of it: the rest waits for the next run
    W = pd.DataFrame.from_dict(wp, orient='index').rename_axis('title').reset_index()
    D = pl[['player_id', 'name', 'unique_name', 'cid', 'matches', 'first_match', 'last_match']].merge(wd, on='cid', how='left').merge(W, on='title', how='left')
    D['photo'] = D.img                                        # Wikimedia Commons file URL (licence per photo)
    D.drop(columns=['img']).to_csv(C / 'player_details.csv', index=False)
    print(f'player_details.csv: {len(D):,} players')


if __name__ == '__main__':
    main(refresh=len(sys.argv) > 1 and sys.argv[1] == 'refresh')
