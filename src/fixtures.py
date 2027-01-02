"""Upcoming T20 fixtures from Wikipedia: league season pages and the season's international cricket page (T20Is only).

  python src/fixtures.py      # -> data/cache/fixtures.json (data/cache_women/ for the women's site, CM_GENDER=female)

Leagues: each match on a season page is a {{Single-innings cricket match}} block (date, team1, team2, venue, result).
T20Is: "International cricket in 2026–27" has a section per tour ("Sri Lanka in New Zealand") with a "T20I series" table.
Only fixtures from 3 days ago to 60 days ahead are kept. Wikipedia (CC BY-SA): dates, teams and grounds only; each fixture links its page.
A Wikipedia hiccup is not fatal: the last saved fixtures are kept.
"""
import json, re, sys
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from paths import CACHE, WOMEN
from enrich import get_json

API = 'https://en.wikipedia.org/w/api.php'
MONTHS = {m: k + 1 for k, m in enumerate(['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'])}
TODAY = date.today()


def seasons():
    """Season labels worth looking at today: this year, next year and the split seasons around them ('2026–27')."""
    y = TODAY.year
    return [f'{y - 1}–{str(y)[2:]}', f'{y}–{str(y + 1)[2:]}', str(y - 1), str(y), str(y + 1)]


# (competition as named on CricketMarkt, Wikipedia title patterns; {s} = season label)
LEAGUES_M = [('Indian Premier League', ['{s} Indian Premier League']), ('Big Bash League', ['{s} Big Bash League season']),
             ('Pakistan Super League', ['{s} Pakistan Super League']), ('SA20', ['{s} SA20', '{s} SA20 season']),
             ('International League T20', ['{s} International League T20', '{s} ILT20 season']), ('Bangladesh Premier League', ['{s} Bangladesh Premier League']),
             ('Caribbean Premier League', ['{s} Caribbean Premier League']), ('Major League Cricket', ['{s} Major League Cricket season']),
             ('The Hundred', ['{s} The Hundred season', "{s} The Hundred (men's competition)"]), ('Lanka Premier League', ['{s} Lanka Premier League']),
             ('Super Smash', ['{s} Super Smash (men\'s cricket)', '{s} Men\'s Super Smash', '{s} Super Smash']), ('Nepal Premier League', ['{s} Nepal Premier League'])]
LEAGUES_W = [("Women's Big Bash League", ['{s} Women\'s Big Bash League season']), ("Women's Premier League", ['{s} Women\'s Premier League (cricket)', '{s} Women\'s Premier League']),
             ('The Hundred', ["{s} The Hundred (women's competition)", '{s} The Hundred season']), ("Women's Super Smash", ['{s} Women\'s Super Smash season', '{s} Women\'s Super Smash', '{s} Super Smash (women\'s cricket)'])]


def wikitext(titles):
    """{requested title: (real title, wikitext)} for pages that exist, 50 titles per request."""
    out = {}
    for k in range(0, len(titles), 50):
        chunk = titles[k:k + 50]
        r = get_json(API, {'action': 'query', 'prop': 'revisions', 'rvprop': 'content', 'rvslots': 'main', 'titles': '|'.join(chunk), 'redirects': 1, 'format': 'json', 'formatversion': 2})
        back = {}
        for n in r['query'].get('normalized', []) + r['query'].get('redirects', []): back[n['to']] = back.get(n['from'], n['from'])
        for pg in r['query']['pages']:
            if 'revisions' in pg: out[back.get(pg['title'], pg['title'])] = (pg['title'], pg['revisions'][0]['slots']['main']['content'])
    return out


def plain(v):
    v = re.sub(r'<ref[^>]*/>|<ref.*?</ref>', '', v or '', flags=re.S)
    v = re.sub(r'\{\{(?:cr|crw|cricon|flagicon)\|([A-Z]{2,4})[^}]*\}\}', r'@\1', v)
    v = re.sub(r'\{\{[^{}]*\}\}', '', v)
    v = re.sub(r'\[\[(?:[^|\]]*\|)?([^\]]*)\]\]', r'\1', v)
    v = re.sub(r'\[https?://\S+ ([^\]]*)\]', r'\1', v)
    v = re.sub(r"<[^>]+>|'''?", '', v)
    return re.sub(r'\s+', ' ', v).strip()


def day(text, season=None):
    """'12 December 2026' or '26 January' (year from the season '2026–27': July-December = 2026) -> date, else None."""
    m = re.search(r'(\d{1,2})\s+([A-Z][a-z]+)(?:\s+(\d{4}))?', text or '')
    if not m or m.group(2) not in MONTHS: return None
    mo = MONTHS[m.group(2)]
    if m.group(3): y = int(m.group(3))
    elif season and '–' in season: y = int(season[:4]) + (0 if mo >= 7 else 1)
    elif season: y = int(season[:4])
    else: return None
    try: return date(y, mo, int(m.group(1)))
    except ValueError: return None


# some pages write teams as codes: {{cr-NZ|AH}} = Auckland Hearts, {{cr-IND|rcbw}} = RCB women. Mapped to the names in our match data.
TEAM_CODES = {
    'NZ': {'AA': 'Auckland', 'AH': 'Auckland', 'CK': 'Canterbury', 'CM': 'Canterbury', 'CS': 'Central Districts', 'CH': 'Central Districts',
           'NB': 'Northern Districts', 'NBw': 'Northern Districts', 'OV': 'Otago', 'OS': 'Otago', 'WF': 'Wellington', 'WB': 'Wellington'},
    'IND': {'csk': 'Chennai Super Kings', 'mi': 'Mumbai Indians', 'rcb': 'Royal Challengers Bengaluru', 'kkr': 'Kolkata Knight Riders', 'srh': 'Sunrisers Hyderabad',
            'rr': 'Rajasthan Royals', 'dc': 'Delhi Capitals', 'pbks': 'Punjab Kings', 'gt': 'Gujarat Titans', 'lsg': 'Lucknow Super Giants',
            'rcbw': 'Royal Challengers Bengaluru', 'miw': 'Mumbai Indians', 'dcw': 'Delhi Capitals', 'ggw': 'Gujarat Giants', 'upw': 'UP Warriorz'}}


def team_cell(v):
    m = re.search(r'\{\{\s*cr-([A-Z]{2,3})\s*\|\s*([A-Za-z]+)', v or '')
    if m and m.group(2) in TEAM_CODES.get(m.group(1), {}): return TEAM_CODES[m.group(1)][m.group(2)]
    return re.sub(r'\s*\((?:H|A|N)\)\s*$', '', plain(v))


def league_fixtures(comp, title, text, season=None):
    out = []
    for blk in re.findall(r'\{\{\s*Single-innings cricket match(.*?)\n\}\}', text, flags=re.S | re.I):
        f = {}
        for part in re.split(r'\n\s*\|', '\n' + blk):
            if '=' in part:
                k, v = part.split('=', 1); f[k.strip().lower()] = v.strip()
        d = day(plain(f.get('date', '')), season)          # '14 January': the year comes from the season ('2027', or '2026–27')
        t1 = team_cell(f.get('team1', '')); t2 = team_cell(f.get('team2', ''))
        if not d or not t1 or not t2: continue
        tbc = bool(re.search(r'placed|winner|loser|TBD|TBA|qualifier|eliminator|to be confirmed', t1 + t2, re.I))
        out.append(dict(date=d.isoformat(), time=plain(f.get('time', '')), comp=comp, team1=t1, team2=t2, venue=plain(f.get('venue', '')),
                        round=plain(f.get('round', '')), result=plain(f.get('result', '')), tbc=tbc, source=f'https://en.wikipedia.org/wiki/{title.replace(" ", "_")}'))
    return out


CODES = {'IND': 'India', 'AUS': 'Australia', 'ENG': 'England', 'SA': 'South Africa', 'NZ': 'New Zealand', 'PAK': 'Pakistan', 'SL': 'Sri Lanka', 'WIN': 'West Indies',
         'BAN': 'Bangladesh', 'AFG': 'Afghanistan', 'IRE': 'Ireland', 'ZIM': 'Zimbabwe', 'NED': 'Netherlands', 'SCO': 'Scotland', 'NAM': 'Namibia', 'UAE': 'United Arab Emirates',
         'USA': 'United States of America', 'NEP': 'Nepal', 'OMA': 'Oman', 'CAN': 'Canada'}


def team(s):
    s = re.sub(r'^the ', '', s.strip()); return {'USA': 'United States of America', 'UAE': 'United Arab Emirates'}.get(s, s)


def intl_fixtures(title, text, season):
    out = []
    for m in re.finditer(r'\n=+\s*([^=\n]+?)\s*=+\n', text):
        head = m.group(1).strip()
        mm = re.match(r'(.+?)(?: women)? (?:in|against) (.+?)(?: in .+)?$', head)
        if not mm: continue
        women = ' women ' in f' {head} '
        if women != WOMEN: continue
        a, b = team(mm.group(1)), team(mm.group(2))
        body = text[m.end():text.find('\n==', m.end()) if text.find('\n==', m.end()) != -1 else len(text)]
        # the T20I series tables inside the section: rows after a "T20I series" header, until the next header row
        for tm in re.finditer(r'!\s*colspan="?\d"?\s*\|[^\n]*T20I[^\n]*series[^\n]*\n(.*?)(?=\n!\s*colspan|\n\|\})', body, flags=re.S | re.I):
            for row in re.findall(r'\n\|\s*(\[.*?T20I.*?)\s*(?=\n\|-|\n\|\}|$)', tm.group(1), flags=re.S):
                cells = [c.strip() for c in row.split('||')]
                if len(cells) < 3: continue
                d = day(plain(cells[1]), season)
                if not d: continue
                res = plain(cells[3]) if len(cells) > 3 else ''
                res = re.sub(r'@([A-Z]{2,4})', lambda x: CODES.get(x.group(1), x.group(1)), res)
                out.append(dict(date=d.isoformat(), time='', comp='T20 International', team1=b, team2=a, venue=plain(cells[2]), round=plain(cells[0]),
                                result=res, source=f'https://en.wikipedia.org/wiki/{title.replace(" ", "_")}'))
    return out


def main():
    CACHE.mkdir(parents=True, exist_ok=True); f = CACHE / 'fixtures.json'
    want = {}
    for comp, pats in (LEAGUES_W if WOMEN else LEAGUES_M):
        for s in seasons():
            for p in pats: want[p.format(s=s)] = (comp, s)
    intl = {f'International cricket in {s}': s for s in seasons() if '–' in s}
    try:
        pages = wikitext(sorted(want) + sorted(intl))
    except Exception as e:
        print(f'fixtures: Wikipedia did not answer ({e}); keeping the last saved fixtures'); return
    fx = []
    for req, (title, text) in pages.items():
        if req in intl: fx += intl_fixtures(title, text, intl[req])
        else: fx += league_fixtures(want[req][0], title, text, want[req][1])
    lo, hi = (TODAY - timedelta(days=3)).isoformat(), (TODAY + timedelta(days=60)).isoformat()
    seen, keep = set(), []
    for x in sorted(fx, key=lambda x: (x['date'], x['comp'], x['team1'])):
        k = (x['date'], x['comp'], x['team1'], x['team2'])
        if lo <= x['date'] <= hi and k not in seen: seen.add(k); keep.append(x)
    f.write_text(json.dumps(dict(made=TODAY.isoformat(), pages=sorted(t for t, _ in pages.values()), fixtures=keep), ensure_ascii=False, indent=0))
    by = {}
    for x in keep: by[x['comp']] = by.get(x['comp'], 0) + 1
    print(f'fixtures: {len(keep)} from {len(pages)} Wikipedia pages, {lo} to {hi}: {by}')


if __name__ == '__main__':
    main()
