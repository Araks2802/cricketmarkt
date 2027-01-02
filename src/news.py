"""Cricket news headlines from public RSS feeds, tagged with the players they mention.

  python src/news.py   -> data/cache/news.json (rolling 90-day archive), data/clean/news_players.csv (headline link -> player id)

Only the headline, a short plain-text summary (trimmed), the date, the source and the link are kept: the site shows the headline
and sends readers to the article. Feeds are the ones these sites publish for this use.
Player tags, strict on purpose (a wrong tag is worse than a missing one):
  * the player's full name appears in the headline or summary (whole words), or
  * his surname appears with a capital letter, is at least 5 letters, and no other player active in the last two years has it.
"""
import html, json, re, time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).parent))
from paths import ROOT, CLEAN as C, CACHE, WOMEN
UA = {'User-Agent': 'CricketMarkt/0.1 (personal non-commercial news headlines; github.com/Araks2802/cricketmarkt)'}
FEEDS = {'ESPNcricinfo': 'https://www.espncricinfo.com/rss/content/story/feeds/0.xml',
         'BBC Sport': 'https://feeds.bbci.co.uk/sport/cricket/rss.xml',
         'The Guardian': 'https://www.theguardian.com/sport/cricket/rss',
         'Sky Sports': 'https://www.skysports.com/rss/12123',
         'ABC Australia': 'https://www.abc.net.au/news/feed/45924/rss.xml',
         'The Hindu': 'https://www.thehindu.com/sport/cricket/feeder/default.rss',
         'Indian Express': 'https://indianexpress.com/section/sports/cricket/feed/'}
if WOMEN: FEEDS = {**FEEDS, 'BBC Sport (women)': 'https://feeds.bbci.co.uk/sport/cricket/womens/rss.xml'}   # the only women's cricket feed that answers
KEEP_DAYS = 90
# ABC's feed is all sport (AFL, tennis...): from it, keep only stories about cricket or naming a cricketer
MIXED = {'ABC Australia'}
CRICKET_RX = re.compile(r"\b(cricket\w*|cricketers?|T20\w*|Twenty20|BBL|WBBL|Big Bash|Sheffield Shield|Tests?|Ashes|ODIs?|wickets?|IPL|WPL|SA20|"
                        r"Baggy Green|ball-tampering|sandpaper|Boxing Day Test|MCG Test|SCG Test)\b")
# a story about women's cricket: the women's site keeps these (and any naming a woman player in full); surname-only tags
# are used only on the matching site's stories, so 'Perry' in a men's story is never tagged as Ellyse Perry
WOMEN_RX = re.compile(r"\b[Ww]omen'?s?\b|\bWPL\b|\bWBBL\b|\bWCPL\b|\bWT20\b")


def clean(s):
    s = html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))
    return re.sub(r'\s+', ' ', s).strip()


def read_feed(source, url):
    with urlopen(Request(url, headers=UA), timeout=30) as r:
        root = ET.fromstring(r.read())
    out = []
    for it in root.iter('item'):
        g = lambda t: (it.findtext(t) or '').strip()
        link = g('link'); title = clean(g('title'))
        if not link or not title: continue
        try: when = parsedate_to_datetime(g('pubDate')).astimezone(timezone.utc).isoformat(timespec='minutes')
        except Exception: when = datetime.now(timezone.utc).isoformat(timespec='minutes')
        summary = clean(g('description'))[:300]
        out.append(dict(link=link, title=title, summary=summary, source=source, date=when))
    return out


def tag_players(items):
    """[(link, player_id)] for every headline that names a player, by the strict rules above."""
    D = pd.read_csv(C / 'player_details.csv', dtype=str)
    pf = pd.read_parquet(C / 'performances.parquet', columns=['player', 'date'])
    since = (pd.Timestamp(pf.date.max()) - pd.DateOffset(years=2)).strftime('%Y-%m-%d')
    active = set(pf[pf.date >= since].player)
    D['full'] = D.title.fillna('').str.replace(r'\s*\([^)]*\)\s*$', '', regex=True)
    # surname alone is used only if no other player anywhere in the data has it (retired players count: 'Tendulkar'), it is
    # nobody's first or middle name ('Mitchell', 'Ravindra', 'Mohammad'), and it is not part of a team or country ('Lanka')
    names = pd.concat([D.full[D.full != ''], D.name.fillna('')]).str.split()
    lasts = names[names.str.len() > 0].str[-1]
    sur_n = pd.concat([D.full[D.full.str.count(' ') >= 1].str.split().str[-1]]).value_counts()
    first_mid = {w for ws in names for w in ws[:-1]}
    m = pd.read_parquet(C / 'matches.parquet', columns=['team1', 'team2', 'competition'])
    team_words = {w for t in pd.concat([m.team1, m.team2, m.competition]).unique() for w in str(t).split()}
    D = D[D.player_id.isin(active) & (D.full.str.count(' ') >= 1)].copy()
    D['sur'] = D.full.str.split().str[-1]
    rules = []
    for r in D.itertuples():
        rules.append((r.player_id, re.compile(r'\b' + re.escape(r.full) + r'\b', re.I), None))
        if len(r.sur) >= 5 and sur_n.get(r.sur, 0) == 1 and (lasts == r.sur).sum() <= 2 and r.sur not in first_mid and r.sur not in team_words:
            rules.append((r.player_id, None, re.compile(r'\b' + re.escape(r.sur) + r'\b')))   # case-sensitive: 'Starc', not 'starc'
    tags = set()
    for it in items:
        text = it['title'] + ' ' + it['summary']
        mine = bool(WOMEN_RX.search(text)) == WOMEN                     # a story for this site
        for pid, full, sur in rules:
            if (full and full.search(text)) or (sur and mine and sur.search(text)): tags.add((it['link'], pid))
    return sorted(tags)


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / 'news.json'
    arch = {x['link']: x for x in json.loads(f.read_text())} if f.exists() else {}
    for src, url in FEEDS.items():
        try:
            got = read_feed(src, url); new = sum(1 for x in got if x['link'] not in arch)
            for x in got: arch.setdefault(x['link'], x)
            print(f'{src}: {len(got)} items, {new} new')
        except Exception as e:
            print(f'{src}: skipped ({e})')                               # one feed down never stops the update
        time.sleep(1)
    cut = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).isoformat()
    items = sorted((x for x in arch.values() if x['date'] >= cut), key=lambda x: x['date'], reverse=True)
    f.write_text(json.dumps(items, ensure_ascii=False))
    tags = tag_players(items)
    tagged = {x[0] for x in tags}
    items = [x for x in items if x['source'] not in MIXED or CRICKET_RX.search(x['title'] + ' ' + x['summary'])]
    tags = [x for x in tags if x[0] in {i['link'] for i in items}]
    f.write_text(json.dumps(items, ensure_ascii=False))
    if WOMEN:                                                     # the women's site shows women's stories only
        tagged = {t[0] for t in tags}
        items = [x for x in items if WOMEN_RX.search(x['title'] + ' ' + x['summary']) or x['link'] in tagged]
        f.write_text(json.dumps(items, ensure_ascii=False))
    pd.DataFrame(tags, columns=['link', 'player_id']).to_csv(C / 'news_players.csv', index=False)
    print(f'{len(items)} headlines kept (last {KEEP_DAYS} days); {len(tags)} player tags on {len({t[0] for t in tags})} headlines')


if __name__ == '__main__':
    main()
