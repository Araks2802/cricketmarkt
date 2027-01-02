"""Build the CricketMarkt website into dist/ from data/clean/.

  python site/build.py            # everything (about 2-3 minutes)
  python site/build.py --sample   # 300 players only, for a quick look

Pages: /, /players/<slug>/, /teams/<slug>/, /leagues/<slug>/, /roles/, /compare/, /news/, /about/, plus /search.json for the search box.
Every page credits its sources in the footer (Cricsheet ODC-BY, Wikipedia CC BY-SA, Wikidata CC0, Commons per photo).
"""
import html, json, re, shutil, sys, unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import aggregate as AG
import analysis as AN
from matching import FRANCHISE
from paths import WOMEN, BASE, CACHE as DCACHE, CLEAN as DCLEAN

ROOT = Path(__file__).resolve().parents[1]; OUT = ROOT / 'dist'; SITE = Path(__file__).parent
SOUT = OUT / 'women' if WOMEN else OUT            # the women's site lives in dist/women/, the men's in dist/ itself
HE = 'she' if WOMEN else 'he'; HIS = 'her' if WOMEN else 'his'; HIM = 'her' if WOMEN else 'him'
SAMPLE = '--sample' in sys.argv
E = lambda s: html.escape(str(s)) if s is not None and not (isinstance(s, float) and np.isnan(s)) else ''


def slug(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-') or 'x'


def n0(v): return '' if v is None or pd.isna(v) else f'{int(round(v)):,}'
def n1(v): return '' if v is None or pd.isna(v) else f'{v:.1f}'
def n2(v): return '' if v is None or pd.isna(v) else f'{v:.2f}'


def dmy(v):
    """'2026-05-31' -> '31-05-2026' (every date on the site is day-month-year)."""
    v = '' if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)[:10]
    return f'{v[8:10]}-{v[5:7]}-{v[:4]}' if re.fullmatch(r'\d{4}-\d\d-\d\d', v) else v


def money(cr=None, usd=None):
    if cr is not None and pd.notna(cr):
        return f'₹{cr * 100:,.0f} lakh' if cr < 1 else f'₹{cr:,.2f} cr'.replace('.00 cr', ' cr')
    if usd is not None and pd.notna(usd):
        return f'US${usd / 1e6:,.2f}m' if usd >= 1e6 else f'US${usd / 1e3:,.0f}k'
    return ''


def ago(dob):
    try:
        b = date.fromisoformat(str(dob)[:10]); t = date.today()
        return t.year - b.year - ((t.month, t.day) < (b.month, b.day))
    except Exception:
        return None


FOOT = ('Match data: <a href="https://cricsheet.org">Cricsheet</a> (<a href="https://opendatacommons.org/licenses/by/1-0/">ODC-BY</a>). '
        'Player facts: <a href="https://www.wikidata.org">Wikidata</a> (CC0) and <a href="https://en.wikipedia.org">Wikipedia</a> '
        '(<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA</a>). ' + ('' if WOMEN else 'IPL fees: Wikipedia. ') + 'Photos: Wikimedia Commons, with author and licence under each photo. '
        + ("Women's T20 only. " if WOMEN else "Men's T20 only. Matches involving Afghanistan are withheld by Cricsheet and are missing here. ") + '<a href="/about/">About the data</a>.')


def page(path, title, body, desc='', scripts=()):
    """Write one page: path like 'players/virat-kohli-ba607b88' (folder with index.html) or '' for the home page."""
    upd = STAMP
    extra = ''.join(f'<script src="/{s}" defer></script>' for s in scripts)
    doc = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)} · CricketMarkt</title><meta name="description" content="{E(desc or title)}"><link rel="stylesheet" href="/style.css">
<script>document.documentElement.className='js';window.CMB='{BASE}'</script></head><body>
<header class="top"><div class="in"><a class="logo" href="/">Cricket<b>Markt</b></a><div class="gtog" role="group" aria-label="Men or women">@@TOGGLE@@</div>
<nav><a href="/players/">Players</a><a href="/leagues/">Leagues</a><a href="/roles/">Roles</a><a href="/compare/">Compare</a><a href="/ask/">Ask</a><a href="/fixtures/">Fixtures</a><a href="/scout/">Scout</a><a href="/news/">News</a><a href="/about/">About</a></nav>
<div class="search"><input type="search" placeholder="Search players, teams, leagues" aria-label="Search"></div></div></header>
<main>{body}</main><footer>{FOOT} Data updated {upd}.</footer><script src="/search.js" defer></script>{extra}</body></html>'''
    if WOMEN:
        doc = re.sub(r'(href|src)="/(?!women/|/)', rf'\1="{BASE}/', doc)               # every address on the women's site starts /women/
        doc = gender_text(doc)
        path = re.sub(r'^women/?', '', path)
    doc = doc.replace('@@TOGGLE@@', f'<a href="/" data-g="" class="{"" if WOMEN else "on"}">Men</a><a href="/women/" data-g="/women" class="{"on" if WOMEN else ""}">Women</a>')
    d = SOUT / path; d.mkdir(parents=True, exist_ok=True); (d / 'index.html').write_text(doc)


_PRON = [(r'\bhe\b', 'she'), (r'\bHe\b', 'She'), (r'\bhim\b', 'her'), (r'\bhis\b', 'her'), (r'\bHis\b', 'Her'), (r'\bhimself\b', 'herself'), (r"\b([Mm])en's", lambda m: ('W' if m.group(1) == 'M' else 'w') + "omen's")]


def gender_text(doc):
    """Women's site: 'he/his/him' -> 'she/her' and "men's" -> "women's" in CricketMarkt's own words. Headlines and summaries from news
    feeds (links that open in a new tab, and their summaries) and anything inside <script> are left exactly as published."""
    parts = re.split(r'(<a [^>]*target="_blank"[^>]*>.*?</a>|<script.*?</script>|<p class="nsum">.*?</p>)', doc, flags=re.S)
    for k in range(0, len(parts), 2):
        for pat, sub in _PRON: parts[k] = re.sub(pat, sub, parts[k])
    return ''.join(parts)


def table(cols, rows, cls=''):
    """cols: [(label, numeric?)]; rows: list of lists of html strings."""
    h = ''.join(f'<th class="{"n" if num else ""}">{E(c)}</th>' for c, num in cols)
    b = ''.join('<tr>' + ''.join(f'<td class="{"n" if cols[k][1] else ""}">{v}</td>' for k, v in enumerate(r)) + '</tr>' for r in rows)
    return f'<div class="scroll"><table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


# ------------------------------------------------------------------ load and prepare
M, PF, D, F = AG.load()
# T20 internationals have no seasons of their own: Cricsheet labels them '2025-26' or '2025' by where they were played, which splits
# one year into two rows. On the site they go by calendar year.
INTL = lambda comp: str(comp).startswith('T20 International')
for _x in (M, PF): _x.loc[_x.competition.map(INTL), 'season'] = _x.date.str[:4]
STAMP = datetime.now(timezone.utc).strftime('%d-%m-%Y')
from matching import team_name
TEAMFIX = team_name                     # one name per club: IPL franchise renames, Birmingham Bears = Warwickshire, The Hundred's 2026 names...
PF['team_c'] = [TEAMFIX(c, t) for c, t in zip(PF.competition, PF.team)]
PF['opp_c'] = [TEAMFIX(c, t) for c, t in zip(PF.competition, PF.opponent)]
SEASON_ORDER = PF.groupby(['competition', 'season']).date.min()                                 # seasons sorted by their first match
COMP_N = M.competition.value_counts()


def display_name(r):
    t = r.get('title')
    if isinstance(t, str) and t: return re.sub(r'\s*\([^)]*\)\s*$', '', t)                      # 'Sarfaraz Khan (cricketer)' -> 'Sarfaraz Khan'
    return r.get('unique_name') if isinstance(r.get('unique_name'), str) else r['name']


D['display'] = D.apply(display_name, axis=1)
_age_debut = (pd.to_datetime(D.first_match, errors='coerce') - pd.to_datetime(D.dob, errors='coerce')).dt.days / 365.25
BAD_DOB = int((_age_debut.notna() & ~_age_debut.between(14, 45)).sum())
D.loc[_age_debut.notna() & ~_age_debut.between(14, 45), 'dob'] = np.nan
# country: the national side he has played most T20Is for; otherwise Wikidata's (which can be citizenship, e.g. 'United Kingdom')
_nat = PF[(PF.competition == 'T20 International') & ~PF.team.str.contains('World XI')].groupby(['player', 'team']).size().reset_index(name='n').sort_values('n').drop_duplicates('player', keep='last').set_index('player').team
D['country'] = [_nat.get(p, c) for p, c in zip(D.player_id, D.country)]
D = D.rename(columns={'item': 'wikidata'})                                      # 'item' clashes with a pandas method
D['slug'] = [f'{slug(n)}-{pid[:6]}' for n, pid in zip(D.display, D.player_id)]
URL = dict(zip(D.player_id, BASE + '/players/' + D.slug + '/'))
NAME = dict(zip(D.player_id, D.display))
DET = D.set_index('player_id')
team_slug = lambda comp, t: slug(t) + ('' if comp == 'T20 International' else '-' + slug(LEAGUE_SHORT.get(comp, comp)))
LEAGUE_SHORT = {'Indian Premier League': 'ipl', 'Big Bash League': 'bbl', 'Pakistan Super League': 'psl', 'Caribbean Premier League': 'cpl',
                'International League T20': 'ilt20', 'Major League Cricket': 'mlc', 'Bangladesh Premier League': 'bpl', 'Lanka Premier League': 'lpl',
                'Syed Mushtaq Ali Trophy': 'smat', 'Nepal Premier League': 'npl', 'T20 International (non-official)': 't20i-non-official',
                "Women's Premier League": 'wpl', "Women's Big Bash League": 'wbbl', "Women's Caribbean Premier League": 'wcpl'}
TURL = lambda comp, t: f'{BASE}/teams/{team_slug(comp, t)}/'
LURL = lambda comp: f'{BASE}/leagues/{slug(LEAGUE_SHORT.get(comp, comp))}/'
plink = lambda pid: f'<a href="{URL[pid]}">{E(NAME.get(pid, pid))}</a>' if pid in URL else E(pid)
tlink = lambda comp, t: f'<a href="{TURL(comp, t)}">{E(t)}</a>'
llink = lambda comp: f'<a href="{LURL(comp)}">{E(comp)}</a>'

print('aggregating ...', flush=True)
BAT_C = AG.batting_table(PF, ['player', 'competition']); BOWL_C = AG.bowling_table(PF, ['player', 'competition'])
BAT_ALL = AG.batting_table(PF, ['player']); BOWL_ALL = AG.bowling_table(PF, ['player'])
BAT_S = AG.batting_table(PF, ['player', 'competition', 'season']); BOWL_S = AG.bowling_table(PF, ['player', 'competition', 'season'])
APPS = PF.groupby('player').match_id.nunique()
PH, RECENT_FROM = AG.phases(M)
# innings totals for the results lists: runs/wickets (overs) per match and batting side
_BI = pd.read_parquet(AG.C / 'balls.parquet', columns=['match_id', 'innings', 'bat_team', 'runs_total', 'wides', 'noballs', 'out_player', 'out_kind'])
_BI['legal'] = ((_BI.wides == 0) & (_BI.noballs == 0)).astype(int)
_BI['wk'] = (_BI.out_player.notna() & ~_BI.out_kind.isin(['retired hurt', 'retired not out'])).astype(int)
INN = _BI.groupby(['match_id', 'innings']).agg(team=('bat_team', 'first'), runs=('runs_total', 'sum'), wkts=('wk', 'sum'), balls=('legal', 'sum')).reset_index()
INN_BY = {m: g.sort_values('innings').values.tolist() for m, g in INN.groupby('match_id')}
del _BI
_pfb = PF[PF.batted].sort_values(['runs', 'balls_faced'], ascending=[False, True]).drop_duplicates('match_id').set_index('match_id')
_pfw = PF[PF.bowled & (PF.wickets > 0)].sort_values(['wickets', 'runs_conceded'], ascending=[False, True]).drop_duplicates('match_id').set_index('match_id')
TOP_BAT = {m: (r.player, r.runs, r.balls_faced, r.not_out) for m, r in _pfb.iterrows()}
TOP_BOWL = {m: (r.player, r.wickets, r.runs_conceded) for m, r in _pfw.iterrows()}
FEES = F[F.player_id.notna()].copy()
KEEP_DAYS_NEWS = 90
A = AN.compute(M, PF, D, TEAMFIX)
H2H_IDS = set(A['h2h'].batter) | set(A['h2h'].bowler)
CMP_IDS = set(A['bat_pct'].index) | set(A['bowl_pct'].index) | set(A['cbat_pct'].index) | set(A['cbowl_pct'].index)
# news: headlines from public RSS feeds (src/news.py), newest first, with the players each one names
from urllib.parse import unquote as _unq
photo_file = lambda u: _unq(str(u).rsplit('/', 1)[-1]).replace('_', ' ')
_pc = DCACHE / 'photo_credits.json'; PHOTO_CREDIT = json.loads(_pc.read_text()) if _pc.exists() else {}
_nf = DCACHE / 'news.json'; _nt = DCLEAN / 'news_players.csv'
NEWS = json.loads(_nf.read_text()) if _nf.exists() else []
_tags = pd.read_csv(_nt, dtype=str) if _nt.exists() else pd.DataFrame(columns=['link', 'player_id'])
NEWS_TAGS = _tags.groupby('link').player_id.agg(list).to_dict()
NEWS_BY_PLAYER = {}
for _it in NEWS:
    for _pid in NEWS_TAGS.get(_it['link'], []): NEWS_BY_PLAYER.setdefault(_pid, []).append(_it)
print('aggregated', flush=True)


# ------------------------------------------------------------------ player pages
TL_COLS = ['#1a5fb4', '#e8590c', '#2b8a3e', '#9c36b5', '#c2255c', '#0c8599', '#e67700', '#5f3dc4', '#364fc7', '#a61e4d', '#087f5b', '#862e9c']


def stints(p):
    """His spells at each team, per competition, in date order: a new spell starts when he plays for a different team
    (so leaving and coming back is two spells)."""
    x = p.sort_values('date')[['competition', 'team_c', 'date', 'match_id']]
    out = []
    for comp, g in x.groupby('competition', sort=False):
        cur = None
        for r in g.itertuples():
            if cur is None or r.team_c != cur['team']:
                cur = dict(comp=comp, team=r.team_c, first=r.date, last=r.date, m=0); out.append(cur)
            cur['last'] = r.date; cur['m'] += 1
    return out


def career_timeline(p):
    """Timeline of every team he has played for: one row per competition, a bar for each spell, then every move in date order."""
    st = stints(p)
    if not st: return ''
    y0 = int(min(s['first'] for s in st)[:4]); y1 = max(int(max(s['last'] for s in st)[:4]), y0)
    span = y1 - y0 + 1
    pos = lambda d, end=False: 100 * ((int(d[:4]) - y0) + (int(d[5:7]) - (0 if end else 1)) / 12) / span
    comps = sorted({s['comp'] for s in st}, key=lambda c: -sum(s['m'] for s in st if s['comp'] == c))
    colour = {}
    for s in st: colour.setdefault((s['comp'], s['team']), TL_COLS[len(colour) % len(TL_COLS)])
    ticks = ''.join(f'<span style="left:{100 * (y - y0) / span:.2f}%">{y}</span>' for y in range(y0, y1 + 1) if span <= 12 or (y - y0) % 2 == 0)
    grid = ''.join(f'<i style="left:{100 * (y - y0) / span:.2f}%"></i>' for y in range(y0, y1 + 2))
    rows = ''
    for c in comps:
        bars = ''
        for s in (s for s in st if s['comp'] == c):
            l = pos(s['first']); w = max(pos(s['last'], True) - l, 100 / span / 12)
            lab = E(s['team']) if w > 9 else ''
            bars += (f'<a class="bar" href="{TURL(c, s["team"])}" style="left:{l:.2f}%;width:{w:.2f}%;background:{colour[(c, s["team"])]}" '
                     f'title="{E(s["team"])}: {dmy(s["first"])} to {dmy(s["last"])}, {s["m"]} match{"es" if s["m"] != 1 else ""}">{lab}</a>')
        short = LEAGUE_SHORT.get(c, c).upper() if c in LEAGUE_SHORT else c
        rows += f'<div class="tlr"><div class="tll"><a href="{LURL(c)}" title="{E(c)}">{E(short)}</a></div><div class="tlt">{grid}{bars}</div></div>'
    # every move, newest first: first team in a competition, then each change of team
    moves = []
    by = {}
    for s in st: by.setdefault(s['comp'], []).append(s)
    for c, ss in by.items():
        for k, s in enumerate(ss):
            prev = ss[k - 1] if k else None
            moves.append((s['first'], c, prev, s))
    moves.sort(key=lambda m: m[0])                  # oldest first: read it as a story
    items = ''
    for d, c, prev, s in moves:
        dot = colour[(c, s['team'])]
        what = (f'{tlink(c, prev["team"])} <span class="arr">→</span> {tlink(c, s["team"])}' if prev else f'Debut for {tlink(c, s["team"])}')
        stay = f'{s["m"]} match{"es" if s["m"] != 1 else ""}, to {dmy(s["last"])}'
        li = (f'<li><span class="dot" style="background:{dot}"></span><div class="tld">{E(dmy(d))}</div>'
              f'<div><div>{what}</div><div class="note">{llink(c)} · {stay}</div></div></li>')
        items += li
    teams = len({(s['comp'], s['team']) for s in st})
    return (f'<div class="card"><h2>Career timeline</h2><p class="note">Every team {"she" if WOMEN else "he"} has played for, in order: '
            f'{teams} teams in {len(by)} competition{"s" if len(by) != 1 else ""}. From match line-ups, so each date is the first match for the new team; '
            'a move may be a transfer, a draft, an auction or a loan.</p>'
            f'<div class="{"tlscroll" if len(moves) > 14 else ""}"><ul class="moves">{items}</ul></div></div>')


def career_path(p):
    """Every team he has played for, as runs of seasons: newest first."""
    x = p.groupby(['competition', 'team_c', 'season']).agg(m=('match_id', 'nunique'), first=('date', 'min'), last=('date', 'max')).reset_index()
    x = x.sort_values('first')
    out = []
    for (comp, team), g in x.groupby(['competition', 'team_c'], sort=False):
        seasons = g.season.tolist()
        span = seasons[0] if len(seasons) == 1 else f'{seasons[0]} to {seasons[-1]}'
        out.append(dict(comp=comp, team=team, span=span, n_seasons=len(seasons), m=int(g.m.sum()), first=g['first'].min(), last=g['last'].max()))
    return sorted(out, key=lambda r: r['last'], reverse=True)


def phase_block(pid):
    rows_b, rows_w = [], []
    for lab, key in (('Career', 'career'), (f'Last 24 months', 'recent')):
        bat, bw = PH[key]
        for ph in ('Powerplay', 'Middle', 'Death'):
            b = bat.loc[(pid, ph)] if (pid, ph) in bat.index else None
            w = bw.loc[(pid, ph)] if (pid, ph) in bw.index else None
            if b is not None and b.balls >= 30: rows_b.append([lab, ph, n0(b.runs), n0(b.balls), n1(b.sr), n0(b.outs)])
            if w is not None and w.balls >= 30: rows_w.append([lab, ph, f'{int(w.balls // 6)}.{int(w.balls % 6)}' if w.balls % 6 else str(int(w.balls // 6)), n0(w.wkts), n2(w.econ)])
    if not rows_b and not rows_w: return ''
    bt = table([('', False), ('Phase', False), ('Runs', True), ('Balls', True), ('SR', True), ('Outs', True)], rows_b) if rows_b else '<p class="note">Fewer than 30 balls faced in each phase.</p>'
    wt = table([('', False), ('Phase', False), ('Overs', True), ('Wkts', True), ('Econ', True)], rows_w) if rows_w else '<p class="note">Fewer than 5 overs in each phase.</p>'
    return (f'<div class="card"><h2>By phase of the innings</h2><div class="grid2"><div><b>Batting</b>{bt}</div><div><b>Bowling</b>{wt}</div></div>'
            f'<p class="note">Powerplay = overs 1-6, middle = 7-15, death = 16-20; in The Hundred, the first 25 balls, the middle 50 and the last 25. At least 30 balls per row. '
            f'Last 24 months = since {dmy(RECENT_FROM)}.</p></div>')


def player_page(pid, p):
    d = DET.loc[pid]; nm = d.display
    ba = BAT_ALL.loc[pid] if pid in BAT_ALL.index else None; bo = BOWL_ALL.loc[pid] if pid in BOWL_ALL.index else None
    age = ago(d.dob)
    cr = PHOTO_CREDIT.get(photo_file(d.photo)) if isinstance(d.photo, str) else None
    if cr and cr.get('ok'):                     # credited the way its licence asks: author, licence (linked), and the file page
        lic = f'<a href="{E(cr["licence_url"])}">{E(cr["licence"])}</a>' if cr.get('licence_url') else E(cr['licence'])
        photo = (f'<div><img src="{E(d.photo)}?width=240" alt="{E(nm)}" loading="lazy"><div class="credit">Photo: {E(cr["author"]) or "unknown author"}, {lic}, '
                 f'via <a href="{E(d.photo.replace("Special:FilePath/", "File:"))}">Wikimedia Commons</a></div></div>')
    else:                                        # no photo, or one whose licence we could not confirm: initials instead
        photo = f'<div class="ph">{E("".join(w[0] for w in nm.split()[:2]).upper())}</div>'
    facts = [('Born', (f'{E(dmy(d.dob))} (age {age})' if age is not None else '')), ('Country', E(d.country) if isinstance(d.country, str) else ''),
             ('Batting', E(d.batting) if isinstance(d.batting, str) else ''), ('Bowling', E(d.bowling) if isinstance(d.bowling, str) and d.bowling.lower() != 'none' else ''),
             ('Role', E(d.role) if isinstance(d.role, str) else ''), ('T20 career', f'{E(dmy(d.first_match))} to {E(dmy(d.last_match))}'),
             ('Full name', E(d.fullname) if isinstance(d.get('fullname'), str) else '')]
    facts_html = ''.join(f'<div><span>{k}</span>{v}</div>' for k, v in facts if v)
    fees = FEES[FEES.player_id == pid].sort_values('year', ascending=False)
    last_fee = fees[fees.status.isin(['sold', 'retained']) & (fees.price_cr.notna() | fees.price_usd.notna())].head(1)
    kpis = [('T20 matches', n0(APPS.get(pid))), ('Runs', n0(ba.runs) if ba is not None else '0'), ('Strike rate', n1(ba.sr) if ba is not None else ''),
            ('Wickets', n0(bo.wkts) if bo is not None else '0'), ('Economy', n2(bo.econ) if bo is not None else ''),
            ('Latest IPL fee', money(last_fee.price_cr.iloc[0], last_fee.price_usd.iloc[0]) + f'<span> {int(last_fee.year.iloc[0])}</span>' if len(last_fee) else '')]
    kpi_html = ''.join(f'<div class="kpi"><b>{v}</b><span>{k}</span></div>' for k, v in kpis if v)
    links = []
    if isinstance(d.title, str): links.append(f'<a href="https://en.wikipedia.org/wiki/{E(d.title.replace(" ", "_"))}">Wikipedia</a>')
    if isinstance(d.cid, str): links.append(f'<a href="https://www.espncricinfo.com/ci/content/player/{E(d.cid)}.html">ESPNcricinfo profile</a>')
    if isinstance(d.wikidata, str): links.append(f'<a href="{E(d.wikidata)}">Wikidata</a>')
    warn = ('<div class="warn">Cricsheet withholds matches involving Afghanistan, so his T20I record here is incomplete. His league matches are all included.</div>'
            if not WOMEN and isinstance(d.country, str) and 'afghan' in d.country.lower() else '')
    head = (f'<div class="card"><div class="hero">{photo}<div style="flex:1"><h1>{E(nm)}</h1><div class="sub">{E(d.country) if isinstance(d.country, str) else ""}'
            f'{" · " + E(d.role) if isinstance(d.role, str) else ""}</div><div class="facts">{facts_html}</div>'
            f'<p class="note" style="margin-top:10px">{" · ".join(links)}</p></div></div></div>{warn}<div class="card"><div class="kpis">{kpi_html}</div></div>')
    # career path
    path_html = career_timeline(p)
    return head, path_html, fees


STATUS = {'sold': 'Bought at auction', 'retained': 'Retained', 'drafted': 'Drafted', 'replacement': 'Replacement signing', 'signed': 'Signed', 'unsold': 'Unsold'}


def fees_block(fees):
    if not len(fees): return ''
    rows = [[str(int(r.year)), E(STATUS.get(r.status, r.status)), tlink('Indian Premier League', r.team) if isinstance(r.team, str) else '',
             money(r.price_cr, r.price_usd) + (' <span class="tag w" title="another public source gives a different figure">disputed</span>' if r.disputed else ''),
             money(r.base_cr, r.base_usd), f'<a href="{E(r.source)}">Wikipedia</a>'] for r in fees.itertuples()]
    return (f'<div class="card"><h2>IPL fees and contracts</h2>' + table([('Year', False), ('Move', False), ('Team', False), ('Fee', True), ('Base price', True), ('Source', False)], rows)
            + '<p class="note">Auction prices 2009-2013 were in US dollars. "Retained" is the salary for that season. 2008 is not covered.</p></div>')


def comp_tables(pid):
    out = ''
    if pid in BAT_C.index.get_level_values(0):
        b = BAT_C.loc[pid].sort_values('runs', ascending=False)
        rows = [[llink(c), n0(r.inns), n0(r.runs), n1(r.avg), n1(r.sr), n0(r.fifties), n0(r.hundreds), E(r.best), n0(r.sixes)] for c, r in b.iterrows()]
        out += '<div class="card"><h2>Batting by competition</h2>' + table([('Competition', False), ('Inns', True), ('Runs', True), ('Avg', True), ('SR', True), ('50s', True), ('100s', True), ('Best', True), ('6s', True)], rows) + '</div>'
    if pid in BOWL_C.index.get_level_values(0):
        w = BOWL_C.loc[pid].sort_values('wkts', ascending=False)
        rows = [[llink(c), n0(r.inns), E(r.overs), n0(r.wkts), n2(r.econ), n1(r.avg), n1(r.bsr), E(r.best)] for c, r in w.iterrows()]
        out += '<div class="card"><h2>Bowling by competition</h2>' + table([('Competition', False), ('Inns', True), ('Overs', True), ('Wkts', True), ('Econ', True), ('Avg', True), ('SR', True), ('Best', True)], rows) + '</div>'
    return out


def season_table(pid):
    if pid not in BAT_S.index.get_level_values(0) and pid not in BOWL_S.index.get_level_values(0): return ''
    keys = sorted(set(BAT_S.loc[pid].index if pid in BAT_S.index.get_level_values(0) else []) | set(BOWL_S.loc[pid].index if pid in BOWL_S.index.get_level_values(0) else []),
                  key=lambda k: SEASON_ORDER.get(k, ''), reverse=True)
    rows = []
    for comp, season in keys:
        b = BAT_S.loc[(pid, comp, season)] if (pid, comp, season) in BAT_S.index else None
        w = BOWL_S.loc[(pid, comp, season)] if (pid, comp, season) in BOWL_S.index else None
        rows.append([E(season), llink(comp), n0(b.runs) if b is not None else '', n1(b.sr) if b is not None else '', n0(w.wkts) if w is not None else '', n2(w.econ) if w is not None else ''])
    return (f'<div class="card"><details{" open" if len(rows) <= 12 else ""}><summary><h2 style="display:inline">Season by season ({len(rows)})</h2></summary>'
            + table([('Season', False), ('Competition', False), ('Runs', True), ('SR', True), ('Wkts', True), ('Econ', True)], rows) + '</details></div>')


def recent_block(p):
    r = p.sort_values('date', ascending=False).head(10)
    rows = []
    for x in r.itertuples():
        bat = (f'{x.runs}{"*" if x.not_out else ""} ({x.balls_faced})' if x.batted else 'did not bat')
        bowl = (f'{x.wickets}/{x.runs_conceded} ({x.balls_bowled // 6}.{x.balls_bowled % 6} ov)' if x.bowled and x.balls_bowled else '')
        res = 'Won' if x.won == True else ('Lost' if x.won == False else 'No result')
        rows.append([E(dmy(x.date)), llink(x.competition), tlink(x.competition, x.team_c), tlink(x.competition, x.opp_c), E(bat), E(bowl), res])
    return '<div class="card"><h2>Latest matches</h2>' + table([('Date', False), ('Competition', False), ('For', False), ('Against', False), ('Batting', False), ('Bowling', False), ('Result', False)], rows) + '</div>'


# ------------------------------------------------------------------ player analysis
def compare_block(pid):
    """Percentile bars against peers over the last 24 months, and the strengths and weaknesses they point to."""
    def bars(measures, df, pc):
        out = ''
        for key, label, *_ in measures:
            p = pc.at[pid, key]
            if pd.isna(p):
                out += f'<div class="pc na"><span>{E(label)}</span><div class="bar"></div><b></b><em title="fewer than 60 balls in this phase">–</em></div>'; continue
            cls = 'hi' if p >= 80 else ('lo' if p <= 20 else '')
            out += (f'<div class="pc" title="better than {int(p)}% of the group"><span>{E(label)}</span><div class="bar"><i class="{cls}" style="width:{max(p, 2):.0f}%"></i></div>'
                    f'<b>{int(p)}</b><em>{AN.FMT[key].format(df.at[pid, key])}</em></div>')
        return out
    parts = []
    if pid in A['bat_pct'].index:
        g = A['bat'].at[pid, 'grp']
        parts.append(f'<div><b>Batting</b> <span class="note">vs {A["gsize"]["bat"][g]:,} {E(g)}</span>{bars(AN.BAT_MEASURES, A["bat"], A["bat_pct"])}</div>')
    if pid in A['bowl_pct'].index:
        g = A['bowl'].at[pid, 'grp']
        parts.append(f'<div><b>Bowling</b> <span class="note">vs {A["gsize"]["bowl"][g]:,} {E(g)}</span>{bars(AN.BOWL_MEASURES, A["bowl"], A["bowl_pct"])}</div>')
    if not parts:
        return ''
    good, bad = AN.strengths(A, pid)
    sw = ''
    if good: sw += '<div class="good"><h3>Strengths</h3><ul class="sw">' + ''.join(f'<li>{E(t)}</li>' for t in good) + '</ul></div>'
    if bad: sw += '<div class="bad"><h3>Weaknesses</h3><ul class="sw">' + ''.join(f'<li>{E(t)}</li>' for t in bad) + '</ul></div>'
    if not sw: sw = '<p class="note" style="margin-top:10px">No measure in the top or bottom 20% of his group: close to average on all of them.</p>'
    inner = f'<div class="grid2">{"".join(parts)}</div>{sw}' if len(parts) == 2 else f'<div class="grid2">{parts[0]}<div>{sw}</div></div>'
    inner += par_line(pid)
    return (f'<div class="card"><h2>How he compares, last 24 months</h2>{inner}'
            f'<p class="note">Each bar is a percentile: 85 means better than 85% of the group (for economy, balls per wicket and dot balls faced, lower counts as better). '
            f'He is ranked against players in the same role with {AN.MIN_BALLS}+ balls faced or bowled since {E(dmy(A["recent_from"]))}: batters by where they '
            f'usually bat (openers, 3-5, finishers 6-8), bowlers by pace or spin. All men\'s T20 competitions together. Powerplay and death measures need {AN.MIN_PHASE}+ balls in that phase. '
            f'Green = top 20%, red = bottom 20%.</p></div>')


def par_line(pid):
    """Against par: his runs and wickets next to the average player's in the same competitions, seasons and phases."""
    out = []
    sgn = lambda v, k=1: ('+' if v >= 0 else '−') + f'{abs(v):.{k}f}'
    if pid in A['bat'].index:
        b = A['bat'].loc[pid]
        out.append(f'<div class="par"><b>{sgn(b.rap)}</b><span>runs per 100 balls against par</span></div>')
        if pd.notna(b.opar): out.append(f'<div class="par"><b>{abs(b.opar):.0f}% {"less" if b.opar >= 0 else "more"}</b><span>often out than par</span></div>')
    if pid in A['bowl'].index:
        w = A['bowl'].loc[pid]
        out.append(f'<div class="par"><b>{sgn(w.rsv, 1)}</b><span>runs saved per 4 overs against par</span></div>')
        out.append(f'<div class="par"><b>{sgn(w.wap, 2)}</b><span>wickets per 4 overs against par</span></div>')
    if not out: return ''
    return ('<h3 style="font-size:14px;margin:14px 0 6px">Against par</h3><div class="pars">' + ''.join(out) + '</div>'
            '<p class="note">Par = what the average batter or bowler did on the same balls: same competition, season and phase of the innings. '
            'A plain strike rate rewards playing in high-scoring leagues; this does not.</p>')


SCORE_COLS = [('0', 'Dots', '#b8c2cf'), ('1', '1s', '#8aa0b8'), ('23', '2s and 3s', '#5d7fa6'), ('4', '4s', '#1a5fb4'), ('6', '6s', '#1db954')]
OUT_LABEL = {'caught': 'Caught', 'bowled': 'Bowled', 'lbw': 'LBW', 'run out': 'Run out', 'stumped': 'Stumped', 'caught and bowled': 'Caught and bowled',
             'hit wicket': 'Hit wicket', 'retired out': 'Retired out', 'obstructing the field': 'Obstructing the field', 'hit the ball twice': 'Hit the ball twice',
             'handled the ball': 'Handled the ball', 'timed out': 'Timed out'}


def scoring_block(pid):
    sc = A['scoring']
    left = right = ''
    if pid in sc.index and sc.loc[pid].sum() >= 60:
        s = sc.loc[pid]; n = s.sum()
        vals = {'0': s['0'], '1': s['1'], '23': s['2'] + s['3'] + s['5'], '4': s['4'], '6': s['6']}
        seg = ''.join(f'<div style="width:{100 * vals[k] / n:.2f}%;background:{c}" title="{E(lab)}: {100 * vals[k] / n:.1f}%">{f"{100 * vals[k] / n:.0f}%" if vals[k] / n >= .06 else ""}</div>' for k, lab, c in SCORE_COLS)
        leg = ''.join(f'<span><i style="background:{c}"></i>{E(lab)} {100 * vals[k] / n:.1f}%</span>' for k, lab, c in SCORE_COLS)
        runs = s['1'] + 2 * s['2'] + 3 * s['3'] + 4 * s['4'] + 5 * s['5'] + 6 * s['6']
        bnd = (4 * s['4'] + 6 * s['6']) / runs * 100 if runs else 0
        left += (f'<div><b>Every ball he has faced</b> <span class="note">{n:,} balls, career</span><div class="stack">{seg}</div><div class="legend">{leg}</div>'
                  f'<p class="note">{bnd:.0f}% of his runs come in boundaries.</p></div>')
    outs = A['outs']
    if pid in outs.index.get_level_values(0):
        o = outs.loc[pid].sort_values(ascending=False); n = o.sum()
        right += ('<div><b>How he gets out</b> <span class="note">' + f'{n:,} dismissals, career</span>'
                  + table([('Dismissal', False), ('Times', True), ('Share', True)], [[E(OUT_LABEL.get(k, k)), n0(v), f'{100 * v / n:.0f}%'] for k, v in o.items()]) + '</div>')
    wk = A['wk']
    if pid in wk.index.get_level_values(0):
        w = wk.loc[pid].sort_values(ascending=False); n = w.sum()
        left += ('<div style="margin-top:14px"><b>How his wickets come</b> <span class="note">' + f'{n:,} wickets, career</span>'
                  + table([('Dismissal', False), ('Wickets', True), ('Share', True)], [[E(OUT_LABEL.get(k, k)), n0(v), f'{100 * v / n:.0f}%'] for k, v in w.items()]) + '</div>')
    if not left and not right: return ''
    return f'<div class="card"><h2>How he scores, how he gets out</h2><div class="grid2"><div>{left}</div><div>{right}</div></div><p class="note">Balls faced exclude wides. Retired hurt is not counted as a dismissal.</p></div>'


def best_block(p):
    bi = p[p.batted & (p.runs > 0)].sort_values(['runs', 'balls_faced'], ascending=[False, True]).head(5)
    bs = p[p.bowled & (p.balls_bowled > 0) & (p.wickets > 0)].sort_values(['wickets', 'runs_conceded', 'balls_bowled'], ascending=[False, True, False]).head(5)
    if not len(bi) and not len(bs): return ''
    ov = lambda b: f'{b // 6}.{b % 6}' if b % 6 else str(b // 6)
    left = table([('Runs', True), ('Balls', True), ('SR', True), ('Against', False), ('Competition', False), ('Date', False)],
                 [[f'{x.runs}{"*" if x.not_out else ""}', n0(x.balls_faced), n1(100 * x.runs / x.balls_faced) if x.balls_faced else '', tlink(x.competition, x.opp_c), llink(x.competition), E(dmy(x.date))] for x in bi.itertuples()]) if len(bi) else '<p class="note">No innings with a run yet.</p>'
    right = table([('Figures', True), ('Overs', True), ('Econ', True), ('Against', False), ('Competition', False), ('Date', False)],
                  [[f'{x.wickets}/{x.runs_conceded}', ov(x.balls_bowled), n2(6 * x.runs_conceded / x.balls_bowled), tlink(x.competition, x.opp_c), llink(x.competition), E(dmy(x.date))] for x in bs.itertuples()]) if len(bs) else '<p class="note">No wickets yet.</p>'
    return f'<div class="card"><h2>Best days</h2><div class="grid2"><div><b>Top innings</b>{left}</div><div><b>Best bowling</b>{right}</div></div></div>'


def opponents_block(p):
    g = p.groupby('opp_c')
    t = pd.DataFrame({'m': g.match_id.nunique(), 'comp': g.competition.agg(lambda s: s.value_counts().index[0])})
    b = p[p.batted].groupby('opp_c').agg(runs=('runs', 'sum'), balls=('balls_faced', 'sum'), outs=('not_out', lambda s: int((~s).sum())))
    w = p[p.bowled & (p.balls_bowled > 0)].groupby('opp_c').agg(wb=('balls_bowled', 'sum'), conc=('runs_conceded', 'sum'), wkts=('wickets', 'sum'))
    t = t.join(b).join(w)
    t = t[t.m >= 3].sort_values('m', ascending=False).head(12)
    if len(t) < 2: return ''
    rows = [[tlink(r.comp, o), n0(r.m), n0(r.runs) if pd.notna(r.runs) else '', n1(r.runs / r.outs) if pd.notna(r.runs) and r.outs else '',
             n1(100 * r.runs / r.balls) if pd.notna(r.balls) and r.balls else '', n0(r.wkts) if pd.notna(r.wkts) else '',
             n2(6 * r.conc / r.wb) if pd.notna(r.wb) and r.wb else ''] for o, r in t.iterrows()]
    return ('<div class="card"><details><summary><h2 style="display:inline">Record against each opponent</h2></summary>'
            + table([('Opponent', False), ('Matches', True), ('Runs', True), ('Avg', True), ('SR', True), ('Wkts', True), ('Econ', True)], rows)
            + '<p class="note">Opponents he has played at least 3 times, most-played first, all competitions together.</p></details></div>')


def year_chart(years, vals, sub, color, unit):
    """Inline SVG bar chart: one bar per year, the value above it and a second figure (strike rate or economy) under the year."""
    n = len(years); bw = 46; W = max(n * bw + 10, 200); H = 170; top = max(vals) or 1
    out = [f'<svg class="chart" viewBox="0 0 {W} {H}" style="max-width:{W}px" role="img" aria-label="{E(unit)} by year">']
    for k, (y, v, s) in enumerate(zip(years, vals, sub)):
        x = 8 + k * bw; h = 100 * v / top; yb = 122 - h
        out.append(f'<rect x="{x + 6}" y="{yb:.1f}" width="{bw - 14}" height="{max(h, 1):.1f}" rx="3" fill="{color}"><title>{y}: {v:,} {unit}, {s}</title></rect>')
        out.append(f'<text class="v" x="{x + bw / 2 - 1}" y="{yb - 4:.1f}" text-anchor="middle">{v:,}</text>')
        out.append(f'<text x="{x + bw / 2 - 1}" y="138" text-anchor="middle">{y}</text><text x="{x + bw / 2 - 1}" y="154" text-anchor="middle">{E(s)}</text>')
    return ''.join(out) + '</svg>'


def form_block(pid):
    fb, fw = A['form_bat'], A['form_bowl']
    parts = []
    if pid in fb.index.get_level_values(0):
        x = fb.loc[pid].tail(12)
        if x.runs.sum() >= 50:
            parts.append('<div><b>Runs per year</b> <span class="note">strike rate underneath</span>' + year_chart(
                list(x.index), [int(v) for v in x.runs], [f'{100 * r / b:.0f}' if b else '' for r, b in zip(x.runs, x.balls)], '#1a5fb4', 'runs') + '</div>')
    if pid in fw.index.get_level_values(0):
        x = fw.loc[pid].tail(12)
        if x.wkts.sum() >= 10:
            parts.append('<div><b>Wickets per year</b> <span class="note">economy underneath</span>' + year_chart(
                list(x.index), [int(v) for v in x.wkts], [f'{6 * c / b:.1f}' if b else '' for c, b in zip(x.conc, x.balls)], '#1db954', 'wickets') + '</div>')
    if not parts: return ''
    return f'<div class="card"><h2>Form by year</h2><div class="grid2">{"".join(parts)}</div><p class="note">All T20 competitions, by calendar year; the last 12 years he played.</p></div>'


def news_when(s):
    try: return datetime.fromisoformat(s).strftime('%d-%m-%Y')
    except Exception: return ''


def news_block(pid):
    items = NEWS_BY_PLAYER.get(pid, [])[:6]
    if not items: return ''
    rows = ''.join(f'<div><a href="{E(it["link"])}" target="_blank" rel="nofollow noopener">{E(it["title"])}</a><div class="meta">{E(it["source"])} · {news_when(it["date"])}</div></div>' for it in items)
    return (f'<div class="card"><h2>In the news</h2><div class="news">{rows}</div><p class="note">Headlines from the publishers\' public news feeds that name him; '
            f'each links to the original article. Matched by name, so the odd one may be about someone else. <a href="/news/?q={E(quote(NAME[pid]))}">All news about him →</a></p></div>')


def matchup_data(pid):
    """Compact rows for the Matchups tab, filtered and grouped in the browser by player.js."""
    out, comps, opps = {}, [], []
    ci = lambda c: comps.index(c) if c in comps else (comps.append(c) or len(comps) - 1)
    oi = lambda o: opps.index(o) if o in opps else (opps.append(o) or len(opps) - 1)
    ph = {p: k for k, p in enumerate(AN.PHASES)}
    for key, df, kind, cols in (('bat', A['mbat'], AN.BOWL_TYPES, ['balls', 'runs', 'dots', 'fours', 'sixes', 'outs']),
                                ('bowl', A['mbowl'], AN.HANDS, ['balls', 'runs', 'wkts', 'dots', 'fours', 'sixes'])):
        if pid not in df.index: continue
        x = df.loc[[pid]]
        if x.balls.sum() < 30: continue
        other = 'btype' if key == 'bat' else 'bhand'; opp = 'opp_bat' if key == 'bat' else 'opp_bowl'
        out[key] = [[ci(r.competition), int(r.year), ph[r.phase], oi(getattr(r, opp)), kind.index(getattr(r, other)), *[int(getattr(r, c)) for c in cols], int(r.rb)]
                    for r in x.itertuples()]
    if not out: return None
    out.update(c=comps, o=opps, t=AN.BOWL_TYPES, h=AN.HANDS, p=AN.PHASES, y=int(AN.TODAY.year))
    return out


def matchup_block(pid):
    d = matchup_data(pid)
    if not d: return '', False
    js = json.dumps(d, separators=(',', ':'), ensure_ascii=False).replace('</', '<\\/')
    return (f'<div class="card"><h2>Matchups</h2><p class="note">Pick a filter, then choose how to split the numbers. Every ball he has faced or bowled, from ball-by-ball data.</p>'
            f'<div class="filters" id="muf"></div><div class="scroll"><table id="mut"></table></div>'
            f'<p class="note">Bowling type and batting hand come from Wikidata and Wikipedia; "Unknown" is a bowler or batter whose style is not recorded there. '
            f'Balls faced exclude wides; a bowler\'s balls exclude wides and no-balls, and his runs include them. Run outs at the non-striker\'s end are not in the batting outs. '
            f'Powerplay = overs 1-6, middle = 7-15, death = 16-20 (The Hundred: first 25 balls, middle 50, last 25).</p>'
            f'<script type="application/json" id="mud">{js}</script></div>'), True


TABS = [('overview', 'Overview'), ('matchups', 'Matchups'), ('h2h', 'Head to head'), ('analysis', 'How he plays'), ('stats', 'Stats'), ('career', 'Career' if WOMEN else 'Career and fees')]


def write_player(pid, p):
    head, path_html, fees = player_page(pid, p)
    mu, has_mu = matchup_block(pid)
    d = DET.loc[pid]
    in_cmp = pid in CMP_IDS
    panels = {
        'overview': compare_block(pid) + news_block(pid) + form_block(pid) + recent_block(p),
        'matchups': mu,
        'h2h': h2h_block(pid) if pid in H2H_IDS else '',
        'analysis': scoring_block(pid) + phase_block(pid) + best_block(p),
        'stats': comp_tables(pid) + season_table(pid) + opponents_block(p),
        'career': path_html if WOMEN else path_html + (fees_block(fees) or '<div class="card"><h2>IPL fees</h2><p class="note">No IPL auction, retention or signing on record.</p></div>'),
    }
    tabs = [(k, lab) for k, lab in TABS if panels[k]]
    bar = '<div class="tabs" role="tablist">' + ''.join(f'<a href="#{k}" data-t="{k}" role="tab">{E(lab)}</a>' for k, lab in tabs) \
        + (f'<a class="cmp" href="/compare/?p={E(d.slug)}">Compare →</a>' if APPS.get(pid, 0) >= 5 else '') + '</div>'
    body = head + bar + ''.join(f'<section class="tp" id="t-{k}" data-t="{k}">{panels[k]}</section>' for k, _ in tabs)
    page(URL[pid].strip('/'), d.display, body, f'{d.display}: T20 career, every team, stats by league and season, matchups, IPL fees.', scripts=('player.js',))


# ------------------------------------------------------------------ team pages
def leaders_tables(pf, n=10, recent=None):
    """Top n run-scorers and wicket-takers in a set of performances, as two html tables."""
    m = pf.groupby('player').match_id.nunique().rename('m')
    lb = AG.batting_table(pf, ['player']).join(m).sort_values('runs', ascending=False).head(n)
    lw = AG.bowling_table(pf, ['player']).join(m).sort_values(['wkts', 'econ'], ascending=[False, True]).head(n)
    lw = lw[lw.wkts > 0]
    bat_t = table([('#', True), ('Player', False), ('Matches', True), ('Runs', True), ('Avg', True), ('SR', True), ('100s', True), ('50s', True), ('Best', True)],
                  [[str(k + 1), plink(p), n0(r.m), n0(r.runs), n1(r.avg), n1(r.sr), n0(r.hundreds), n0(r.fifties), E(r.best)] for k, (p, r) in enumerate(lb.iterrows())])
    bowl_t = table([('#', True), ('Player', False), ('Matches', True), ('Wkts', True), ('Econ', True), ('Avg', True), ('SR', True), ('Best', True)],
                   [[str(k + 1), plink(p), n0(r.m), n0(r.wkts), n2(r.econ), n1(r.avg), n1(r.bsr), E(r.best)] for k, (p, r) in enumerate(lw.iterrows())]) if len(lw) else '<p class="note">No wickets.</p>'
    return bat_t, bowl_t


def write_team(comp, team, t):
    """t = performances of this team in this competition."""
    seasons = sorted(t.season.unique(), key=lambda s: SEASON_ORDER.get((comp, s), ''))
    mt = t.drop_duplicates('match_id')
    rec = mt.groupby('season').agg(p=('match_id', 'size'), w=('won', lambda s: int((s == True).sum())), l=('won', lambda s: int((s == False).sum())))
    squads = t.groupby('season').player.agg(lambda s: set(s))
    apps = t.groupby(['season', 'player']).match_id.nunique()
    lm = M[M.competition == comp]
    fin = lm[lm.stage.str.lower() == 'final']
    titles = [s_ for s_, w in zip(fin.season, fin.winner) if isinstance(w, str) and TEAMFIX(comp, w) == team]
    rows = [[E(s), n0(rec.loc[s].p), n0(rec.loc[s].w), n0(rec.loc[s].l), (f'{100 * rec.loc[s].w / max(rec.loc[s].w + rec.loc[s].l, 1):.0f}%'),
             n0(len(squads[s])), '<span class="tag g">Champions</span>' if s in titles else ''] for s in seasons]
    last = seasons[-1]
    sq = sorted(squads[last], key=lambda pid: -apps.get((last, pid), 0))
    sq_rows = [[plink(pid), n0(apps.get((last, pid), 0)), E(DET.loc[pid].country) if pid in DET.index and isinstance(DET.loc[pid].country, str) else ''] for pid in sq]
    bat_t, bowl_t = leaders_tables(t)
    w_all = int((mt.won == True).sum()); l_all = int((mt.won == False).sum())
    kpis = [('Matches', n0(len(mt))), ('Won', n0(w_all)), ('Lost', n0(l_all)), ('Win %', f'{100 * w_all / max(w_all + l_all, 1):.0f}%'), ('Seasons', str(len(seasons)))]
    if not INTL(comp): kpis.append(('Titles', str(len(titles))))
    body = (f'<div class="card"><h1>{E(team)}</h1><div class="sub">{llink(comp)} · {E(seasons[0])} to {E(last)}</div>'
            f'<div class="kpis" style="margin-top:12px">{"".join(f"<div class=kpi><b>{v}</b><span>{k}</span></div>" for k, v in kpis)}</div></div>'
            f'<div class="grid2"><div class="card"><h2>Top 10 run-scorers</h2>{bat_t}</div><div class="card"><h2>Top 10 wicket-takers</h2>{bowl_t}</div></div>'
            f'<div class="grid2"><div class="card"><h2>Squad used in {E(last)}</h2>'
            + table([('Player', False), ('Matches', True), ('Country', False)], sq_rows) + '</div><div class="card"><h2>Season by season</h2>'
            + table([('Season', False), ('Played', True), ('Won', True), ('Lost', True), ('Win %', True), ('Players used', True), ('', False)], rows[::-1]) + '</div></div>')
    page(TURL(comp, team).strip('/'), f'{team} ({comp})', body, f'{team} in the {comp}: top players, squads and results by season.')


# ------------------------------------------------------------------ league pages
PLAYOFF = re.compile(r'final|qualifier|eliminator|playoff|knockout|challenger|semi|quarter', re.I)


def champions(comp):
    """{season: winning team} from the final of each season."""
    if INTL(comp): return {}                                     # internationals have no single final: a 'final' is any tournament's
    lm = M[(M.competition == comp) & (M.stage.str.lower() == 'final')]
    return {s_: TEAMFIX(comp, w) for s_, w in zip(lm.season, lm.winner) if isinstance(w, str)}


def standings(comp, season):
    """League-stage results of one season: played, won, lost, no result, win %. Play-off matches are left out."""
    sm = M[(M.competition == comp) & (M.season == season) & ~M.stage.fillna('').str.contains(PLAYOFF)]
    rows = {}
    for r in sm.itertuples():
        for t in (r.team1, r.team2):
            t_ = TEAMFIX(comp, t); x = rows.setdefault(t_, [0, 0, 0, 0])
            x[0] += 1
            if r.result in ('won', 'tie') and isinstance(r.winner, str): x[1 if TEAMFIX(comp, r.winner) == t_ else 2] += 1
            else: x[3] += 1
    return sorted(rows.items(), key=lambda kv: (-kv[1][1], kv[1][2]))


def final_line(comp, season):
    fm = M[(M.competition == comp) & (M.season == season) & (M.stage.str.lower() == 'final')]
    if INTL(comp) or not len(fm): return ''
    r = fm.sort_values('date').iloc[-1]
    if not isinstance(r.winner, str): return f'<p>Final, {E(dmy(r.date))}: {tlink(comp, TEAMFIX(comp, r.team1))} v {tlink(comp, TEAMFIX(comp, r.team2))}, no result.</p>'
    w = TEAMFIX(comp, r.winner); l = TEAMFIX(comp, r.team2 if r.winner == r.team1 else r.team1)
    by = f' by {int(r.margin_runs)} runs' if pd.notna(r.margin_runs) else (f' by {int(r.margin_wickets)} wickets' if pd.notna(r.margin_wickets) else '')
    return f'<p><b>Final, {E(dmy(r.date))}:</b> {tlink(comp, w)} beat {tlink(comp, l)}{by}.</p>'


def result_line(r, comp):
    """'Mumbai Indians won by 12 runs' (or tie, no result), from the match row."""
    if r.result == 'no result' or not isinstance(r.winner, str):
        return 'Tied' if r.result == 'tie' else 'No result'
    w = TEAMFIX(comp, r.winner)
    if r.super_over: return f'{E(w)} won the super over'
    by = f' by {int(r.margin_runs)} run{"s" if r.margin_runs != 1 else ""}' if pd.notna(r.margin_runs) else (
         f' by {int(r.margin_wickets)} wicket{"s" if r.margin_wickets != 1 else ""}' if pd.notna(r.margin_wickets) else '')
    return f'{E(w)} won{by}' + (' (DLS)' if r.dl else '')


def results_list(comp, sm):
    """Every match in a set, newest first, with both scores, the result and the top performers."""
    ov = lambda b_: f'{b_ // 6}.{b_ % 6}' if b_ % 6 else str(b_ // 6)
    out = []
    for r in sm.sort_values(['date', 'match_id'], ascending=False).itertuples():
        inns = INN_BY.get(r.match_id, [])
        # both teams, in batting order; a side that never batted (rain) says so
        batted = [x[2] for x in inns[:2]]
        order = batted + [t_ for t_ in (r.team1, r.team2) if t_ not in batted]
        by = {x[2]: x for x in inns[:2]}
        def score(t_):
            if t_ not in by: return '<small>did not bat</small>'
            x = by[t_]
            return f'<b>{int(x[3])}/{int(x[4])}</b> <small>({ov(int(x[5]))})</small>'
        sc = ''.join(f'<div class="sc"><span>{tlink(comp, TEAMFIX(comp, t_))}</span>{score(t_)}</div>' for t_ in order[:2])
        stars = []
        if r.match_id in TOP_BAT:
            p, runs, balls, no = TOP_BAT[r.match_id]; stars.append(f'{plink(p)} {runs}{"*" if no else ""} ({balls})')
        if r.match_id in TOP_BOWL:
            p, w, c = TOP_BOWL[r.match_id]; stars.append(f'{plink(p)} {w}/{c}')
        stage = f'<span class="tag">{E(r.stage)}</span> ' if isinstance(r.stage, str) and r.stage and r.stage.lower() != 'league' else ''
        out.append(f'<div class="res"><div class="rm">{E(dmy(r.date))}<br>{stage}<small>{E(r.city if isinstance(r.city, str) else "")}</small></div>'
                   f'<div class="rs">{sc}</div><div class="rr"><b>{result_line(r, comp)}</b><small>{" · ".join(stars)}</small></div></div>')
    return f'<div class="reslist">{"".join(out)}</div>'


def compact_leaders(sp, n=5):
    """Top run-scorers and wicket-takers as short lists: player, the number, one supporting figure."""
    m = sp.groupby('player').match_id.nunique()
    lb = AG.batting_table(sp, ['player']).sort_values('runs', ascending=False).head(n)
    lw = AG.bowling_table(sp, ['player']).sort_values(['wkts', 'econ'], ascending=[False, True]).head(n)
    lw = lw[lw.wkts > 0]
    bat = table([('#', True), ('Player', False), ('Runs', True), ('SR', True)], [[str(k + 1), plink(p), n0(r.runs), n1(r.sr)] for k, (p, r) in enumerate(lb.iterrows())])
    bowl = table([('#', True), ('Player', False), ('Wkts', True), ('Econ', True)], [[str(k + 1), plink(p), n0(r.wkts), n2(r.econ)] for k, (p, r) in enumerate(lw.iterrows())]) if len(lw) else '<p class="note">No wickets.</p>'
    return bat, bowl


def league_view(comp, lp, lm, teams_note=''):
    """Everything on a league page for one set of matches (the T20I page has two: top nations, and all)."""
    seasons = sorted(lp.season.unique(), key=lambda s: SEASON_ORDER.get((comp, s), ''), reverse=True)
    champ = champions(comp)
    intl = INTL(comp)
    # one block per season, picked from a drop-down (league.js); the newest is shown first
    blocks = ''
    for k, s in enumerate(seasons):
        sp = lp[lp.season == s]; sm = lm[lm.season == s]
        st = standings(comp, s) if not intl else []
        st_t = table([('#', True), ('Team', False), ('P', True), ('W', True), ('L', True), ('NR', True), ('Win %', True)],
                     [[str(j + 1), tlink(comp, t_) + (' <span class="tag g">Champions</span>' if champ.get(s) == t_ else ''), str(x[0]), str(x[1]), str(x[2]), str(x[3]),
                       f'{100 * x[1] / max(x[1] + x[2], 1):.0f}%'] for j, (t_, x) in enumerate(st)]) if st else ''
        bat_t, bowl_t = leaders_tables(sp, n=10)
        stiles = [('Matches', n0(len(sm))), ('Dates', f'{dmy(sm.date.min())[:5]} to {dmy(sm.date.max())}'), ('Players', n0(sp.player.nunique())),
                  ('Runs per over', n2(6 * sp.runs.sum() / max(sp.balls_faced.sum(), 1)))]
        if s in champ: stiles.append(('Champions', tlink(comp, champ[s])))
        info = '<div class="stiles">' + ''.join(f'<div><b>{v}</b><span>{k}</span></div>' for k, v in stiles) + '</div>'
        res = results_list(comp, sm)
        if st_t:
            tall = len(st) > 12
            top = (f'<div class="tabres"><div><h3 class="rh">League table <span class="note">league stage{", ranked by wins across all groups" if tall else ""}</span></h3>'
                   f'<div class="{"tall" if tall else ""}">{st_t}</div></div><div class="resside"><h3 class="rh">Results <span class="note">newest first</span></h3>{res}</div></div>')
        else:
            top = f'<h3 class="rh">Results <span class="note">newest first</span></h3>{res}'
        lead = (f'<div class="grid2 slead"><div><h3 class="rh">Most runs, {E(s)}</h3>{bat_t}</div><div><h3 class="rh">Most wickets, {E(s)}</h3>{bowl_t}</div></div>')
        blocks += f'<div class="season" data-s="{E(s)}"{"" if k == 0 else " hidden"}>{info}{final_line(comp, s)}{top}{lead}</div>'
    pick = '<select class="seasonpick">' + ''.join(f'<option>{E(s)}</option>' for s in seasons) + '</select>'
    teams = lp.groupby('team_c').agg(m=('match_id', 'nunique'), last=('date', 'max'), first=('date', 'min'))
    kpis = [('matches', n0(len(lm))), ('seasons' if not intl else 'years', str(len(seasons))), ('players', n0(lp.player.nunique())), ('teams', str(len(teams))),
            ('runs per over', n2(6 * lp.runs.sum() / max(lp.balls_faced.sum(), 1)))]
    alltiles = '<div class="atiles2">' + ''.join(f'<div><b>{v}</b><span>{k}</span></div>' for k, v in kpis) + '</div>'
    season_card = (f'<div class="card"><h2 class="sh">{"Year" if intl else "Season"} {pick}</h2>{blocks}</div>')
    bat_t, bowl_t = leaders_tables(lp)
    rows = []
    for s in seasons:
        sp = lp[lp.season == s]
        top_b = sp[sp.batted].groupby('player').runs.sum(); top_w = sp.groupby('player').wickets.sum()
        rows.append([E(s), n0(lm[lm.season == s].match_id.nunique()), *([tlink(comp, champ[s]) if s in champ else ''] if not intl else []),
                     f'{plink(top_b.idxmax())} {top_b.max():,}' if len(top_b) else '', f'{plink(top_w.idxmax())} {top_w.max()}' if len(top_w) and top_w.max() else ''])
    # one teams table: matches, seasons played, titles
    recent_cut = str(int(lm.date.max()[:4]) - 1)
    won = {}
    for s_, w in champ.items(): won.setdefault(w, []).append(s_)
    trows = []
    for t_, r in teams.sort_values(['last', 'm'], ascending=False).iterrows():
        active = r['last'] >= recent_cut
        trows.append((0 if active else 1, -len(won.get(t_, [])), -r.m,
                      [tlink(comp, t_) + ('' if active else ' <span class="note">(no longer plays)</span>'), n0(r.m), f'{r["first"][:4]}-{r["last"][:4]}',
                       *([str(len(won.get(t_, []))) if won.get(t_) else '', E(', '.join(won.get(t_, [])))] if not intl else [])]))
    trows.sort(key=lambda x: x[:3])
    team_t = table([('Team', False), ('Matches', True), ('Years', False), *([('Titles', True), ('Won in', False)] if not intl else [])], [x[3] for x in trows])
    main_ = (season_card
            + f'<div class="grid2"><div class="card"><h2>Most runs, all time</h2>{bat_t}</div><div class="card"><h2>Most wickets, all time</h2>{bowl_t}</div></div>'
            + f'<div class="card"><h2>Teams</h2>{teams_note}<div class="tall">{team_t}</div></div>'
            + '<div class="card"><h2>Season by season</h2>'
            + table([('Season' if not intl else 'Year', False), ('Matches', True), *([('Champions', False)] if not intl else []), ('Most runs', False), ('Most wickets', False)], rows) + '</div>')
    return alltiles, main_, alltiles


def scoped(v):
    """T20I page: each view (top nations, all) has its own all-time tiles, in a card above its season card."""
    tiles, main_, _ = v
    return f'<div class="card">{tiles}</div>' + main_


def write_league(comp, lp):
    lm = M[M.competition == comp]
    head = f'<div class="card"><h1>{E(comp)}</h1><div class="sub">{E(lm.date.min()[:4])} to {E(lm.date.max()[:4])}</div>'
    if comp == 'T20 International':
        top = set(A['top_nations'])
        tm = lm[lm.team1.isin(top) & lm.team2.isin(top)]
        tp = lp[lp.match_id.isin(tm.match_id)]
        nfm = sum(1 for c in A['top_nations'] if c in AN.FULL_MEMBERS)
        NT = AN.N_TOP
        note = (f'<p class="note">Top {NT} = the established top eight of women\'s cricket, the sides every T20 World Cup has been built around '
                f'({", ".join(map(E, A["top_nations"]))}).</p>' if WOMEN else
                f'<p class="note">Top {NT} = the {nfm} ICC full members who play T20Is, plus the {NT - nfm} associates who have played them most in the last five years '
                f'({", ".join(map(E, A["top_nations"][nfm:]))}).</p>')
        body = (head + f'<div class="chips scopebtns"><button type="button" data-scope="top" class="on">Top {AN.N_TOP} nations</button>'
                '<button type="button" data-scope="all">All nations</button></div>' + note + '</div>'
                f'<div class="lscope" data-scope="top">{scoped(league_view(comp, tp, tm, f"<p class=note>Matches between two top-{AN.N_TOP} nations only.</p>"))}</div>'
                f'<div class="lscope" data-scope="all" hidden>{scoped(league_view(comp, lp, lm, " "))}</div>')
    else:
        _, main_, tiles_ = league_view(comp, lp, lm)
        body = head + tiles_ + '</div>' + main_
    page(LURL(comp).strip('/'), comp, body, f'{comp}: every season, team, champion and leading player.', scripts=('league.js',))


LEAGUE_GROUPS = [('Internationals', lambda c: INTL(c)),
                 ('Franchise leagues', lambda c: c in AN.FRANCHISE_LEAGUES or c in ('Indian Premier League', 'Big Bash League', 'Pakistan Super League', 'Caribbean Premier League', 'SA20',
                                                       'International League T20', 'Major League Cricket', 'Bangladesh Premier League', 'Lanka Premier League',
                                                       'The Hundred', 'Nepal Premier League', 'Global T20 Canada', 'Mzansi Super League')),
                 ('Domestic competitions', lambda c: True)]


def write_league_index():
    champ_all = {c: champions(c) for c in COMP_N.index}
    done, parts = set(), []
    for lab, test in LEAGUE_GROUPS:
        cs = [c for c in COMP_N.index if c not in done and test(c)]
        done |= set(cs)
        cards = ''
        for c in cs:
            lm = M[M.competition == c]
            latest = lm.sort_values('date').season.iloc[-1]
            ch = champ_all[c]
            last_champ = next((f'{E(s_)} champions: {tlink(c, w)}' for s_, w in sorted(ch.items(), key=lambda kv: SEASON_ORDER.get((c, kv[0]), ''), reverse=True)), '')
            cards += (f'<div class="lcard"><a class="ln" href="{LURL(c)}">{E(c)}</a><div class="note">{COMP_N[c]:,} matches · {E(lm.date.min()[:4]) + ("-" + E(lm.date.max()[:4]) if lm.date.min()[:4] != lm.date.max()[:4] else "")} · '
                      f'latest season {E(latest)}</div><div class="note">{last_champ}</div></div>')
        if cards: parts.append(f'<h2 style="margin:6px 0 10px">{E(lab)}</h2><div class="lgrid">{cards}</div>')
    page('leagues', 'Leagues', '<div class="card"><h1>Leagues and competitions</h1><p class="sub">Men\'s T20: internationals and every league Cricsheet covers.</p></div>'
         + ''.join(parts), 'Every men\'s T20 competition on CricketMarkt.')


# ------------------------------------------------------------------ rankings, fees, about, home
def write_redirects():
    """Old addresses that moved: a tiny page that forwards the browser."""
    for old, new in (('rankings', '/roles/'), ('fees', '/players/'), ('form', '/')):     # Form: off for now, to be rebuilt
        d = SOUT / old; d.mkdir(parents=True, exist_ok=True); new = BASE + new
        (d / 'index.html').write_text(f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url={new}"><link rel="canonical" href="{new}">'
                                      f'<p>This page moved to <a href="{new}">{new}</a>.</p>')


def write_about():
    body = f'''<div class="card"><h1>About the data</h1>
<p>CricketMarkt covers <b>men's T20 cricket</b>: T20 internationals and every men's T20 league and domestic competition in Cricsheet's data,
{len(M):,} matches and {len(D):,} players. It updates every day.</p>
<h2>Sources</h2><ul>
<li><b>Matches, ball by ball:</b> <a href="https://cricsheet.org">Cricsheet</a>, under the Open Data Commons Attribution License.</li>
<li><b>Player facts</b> (date of birth, country, batting and bowling style): <a href="https://www.wikidata.org">Wikidata</a> (CC0) and the infoboxes of
<a href="https://en.wikipedia.org">Wikipedia</a> (CC BY-SA), matched by ESPNcricinfo id.</li>
<li><b>IPL fees:</b> Wikipedia's "List of YEAR Indian Premier League personnel changes" pages. Each fee links to the page revision it came from.</li>
<li><b>Photos:</b> Wikimedia Commons; each photo links to its file page with its author and licence.</li>
<li><b>News:</b> headlines from the public RSS feeds of ESPNcricinfo, BBC Sport, The Guardian, Sky Sports, ABC Australia, The Hindu and the Indian Express.
Only the headline, a short summary and a link to the article are shown. A headline is linked to a player when it names him in full, or by a surname no other player has.</li></ul>
<h2>Player analysis</h2><p class="note">"How he compares" ranks a player against everyone with 300+ balls faced or bowled in the last 24 months, all competitions
together, as a percentile (higher is always better). A measure in the top 20% is listed as a strength, the bottom 20% as a weakness. Because a domestic
league and a World Cup count the same, read it as a description of his numbers, not a rating of his quality.</p>
<h2>Known gaps</h2><ul>
{"" if WOMEN else '''<li><b>Afghanistan:</b> Cricsheet withholds every match involving Afghanistan, so those matches are missing, including other teams' games against them.</li>'''}
{"<li><b>Fees:</b> WPL and other league fees are not included yet.</li>" if WOMEN else '''<li><b>IPL fees:</b> the 2008 auction is not covered; 2009-2013 prices are in US dollars, as the auctions were; retentions are listed only for some years.
Where another public source gives a different figure, the fee is marked <span class="tag w">disputed</span>.</li>
<li>Fees from other leagues are not included yet.</li>'''}
<li>Batting and bowling style, date of birth and photos only appear where Wikidata or Wikipedia has them.</li></ul>
<h2>Definitions</h2><p class="note">Balls faced exclude wides. Runs conceded = runs off the bat + wides + no-balls. Bowlers are not credited with run outs.
Super overs are not counted. Phases: powerplay overs 1-6, middle 7-15, death 16-20; in The Hundred, the first 25 balls (its powerplay), the middle 50 and the last 25.</p></div>'''
    page('about', 'About the data', body, 'Where CricketMarkt\'s data comes from, and what is missing.')


def write_home():
    top = BAT_ALL.join(APPS.rename('m')).sort_values('runs', ascending=False).head(8)
    latest = M.sort_values('date', ascending=False).head(8)
    fees = F[F.price_cr.notna() & (F.status == 'sold')].sort_values(['year', 'price_cr'], ascending=[False, False]).head(8)
    topw = BOWL_ALL.join(APPS.rename('m')).sort_values('wkts', ascending=False).head(8)
    card2 = ('<div class="card"><h2>Most T20 wickets</h2>' + table([('Player', False), ('Matches', True), ('Wkts', True), ('Econ', True)],
             [[plink(p), n0(r.m), n0(r.wkts), n2(r.econ)] for p, r in topw.iterrows()]) + '</div>') if WOMEN else (
             '<div class="card"><h2>Biggest buys, latest IPL auction</h2>'
             + table([('Player', False), ('Team', False), ('Fee', True)], [[plink(r.player_id) if isinstance(r.player_id, str) else E(r.name), tlink('Indian Premier League', r.team), money(r.price_cr)] for r in fees.itertuples()]) + '</div>')
    title = 'Every women\'s T20 cricketer, every team' if WOMEN else 'Every T20 cricketer, every team, every fee'
    hint = 'Try Smriti Mandhana, Ellyse Perry, Mumbai Indians...' if WOMEN else 'Try Mitchell Starc, Rashid Khan, Mumbai Indians...'
    body = (f'<div class="card"><h1>{title}</h1><p class="sub">{len(D):,} players · {len(M):,} matches · '
            f'{M.competition.nunique()} competitions · updated daily</p><div class="search big-search"><input type="search" placeholder="{hint}" aria-label="Search"></div>'
            '</div>'
            '<div class="grid2"><div class="card"><h2>Latest matches</h2>'
            + table([('Date', False), ('Competition', False), ('Match', False)], [[E(dmy(r.date)), llink(r.competition), f'{tlink(r.competition, TEAMFIX(r.competition, r.team1))} v {tlink(r.competition, TEAMFIX(r.competition, r.team2))}'] for r in latest.itertuples()])
            + '</div>' + card2 + '</div><div class="grid2"><div class="card"><h2>Leagues</h2><div class="list">'
            + ''.join(f'<div>{llink(c)} <span class="note">{n:,} matches</span></div>' for c, n in COMP_N.head(14).items())
            + '<div><a href="/leagues/">All competitions →</a></div></div></div><div class="card"><h2>Most T20 runs</h2>'
            + table([('Player', False), ('Matches', True), ('Runs', True), ('SR', True)], [[plink(p), n0(r.m), n0(r.runs), n1(r.sr)] for p, r in top.iterrows()])
            + '<p><a href="/roles/">Best by role →</a> · <a href="/players/">All players →</a></p></div></div>'
            + (f'<div class="card"><h2>Latest news</h2><div class="news">{news_rows(NEWS[:8], summary=False)}</div><p><a href="/news/">All cricket news →</a></p></div>' if NEWS else ''))
    page('', title, body, 'CricketMarkt: T20 cricketers, their teams, stats' + ('' if WOMEN else ' and IPL fees') + '.')


def news_rows(items, summary=True):
    out = ''
    for it in items:
        who = [plink(p) for p in NEWS_TAGS.get(it['link'], []) if p in URL]
        s = it.get('summary') or ''
        s = s if len(s) <= 220 else s[:220].rsplit(' ', 1)[0] + '…'
        out += (f'<div><a href="{E(it["link"])}" target="_blank" rel="nofollow noopener">{E(it["title"])}</a>'
                f'<div class="meta">{E(it["source"])} · {news_when(it["date"])}{" · " + ", ".join(who) if who else ""}</div>'
                + (f'<p class="nsum">{E(s)}</p>' if summary and s and s != it['title'] else '') + '</div>')
    return out


def write_news():
    items = NEWS[:40]
    srcs = sorted({it['source'] for it in NEWS})
    body = (f'<div class="card"><h1>Cricket news</h1><p class="sub">Headlines from the last {KEEP_DAYS_NEWS} days ({len(NEWS)}) from {len(srcs)} publishers. '
            'Click a headline to read the full story on the publisher\'s site (it opens in a new tab). Click a player to open his CricketMarkt page.</p>'
            '<div class="filters"><input id="nq" type="search" placeholder="Search headlines or a player"><select id="nn"><option value="">All countries</option></select>'
            '<select id="ns"><option value="">All publishers</option></select></div><div class="chips" id="nchips"></div></div>'
            '<div class="newsgrid"><div class="card"><p class="note" id="nk"></p>'
            f'<div class="news" id="nl">{news_rows(items) or "<p class=note>No headlines at the moment.</p>"}</div><p><button id="nm" hidden>Show more</button></p></div>'
            '<aside><div class="card"><h2>Most in the news, last 7 days</h2><div class="list" id="ntop"></div></div>'
            '<div class="card"><h2>About these headlines</h2><p class="note">Taken from each publisher\'s public news feed: the headline, a short summary and a link, '
            'never the article itself. All formats of cricket, not only T20. Players are matched by name, so the odd tag can be wrong. '
            'Competition and country tags come from the words in the headline and summary; a story naming a player also counts for his country.</p>'
            f'<p class="note">Publishers: {", ".join(map(E, srcs))}.</p></div></aside></div>')
    page('news', 'Cricket news', body, 'The latest cricket headlines, linked to the T20 players they mention.', scripts=('news.js',))


def player_type(role, b, w, apps, stumpings):
    """Batter / Bowler / All-rounder / Wicket-keeper: Wikipedia's role where it has one, otherwise from his numbers."""
    r = role.lower() if isinstance(role, str) else ''
    if 'keep' in r: return 'Wicket-keeper'
    if 'all' in r: return 'All-rounder'
    if 'bowl' in r: return 'Bowler'
    if 'bat' in r: return 'Batter'
    if stumpings >= 2: return 'Wicket-keeper'
    bpm = (w.balls / apps) if w is not None and apps else 0
    rpi = (b.runs / b.inns) if b is not None and b.inns else 0
    if bpm >= 12: return 'All-rounder' if rpi >= 15 else 'Bowler'
    return 'Batter'


def period_stats(pid, bt, wt, mt, rnd):
    x = bt.loc[pid] if pid in bt.index else None; y = wt.loc[pid] if pid in wt.index else None
    return [int(mt.get(pid, 0)), int(x.runs) if x is not None else 0, rnd(x.sr, 1) if x is not None else None, rnd(x.avg, 1) if x is not None else None,
            int(y.wkts) if y is not None else 0, rnd(y.econ, 2) if y is not None else None, int(x.balls) if x is not None else 0, int(y.balls) if y is not None else 0]


def write_players():
    """The Players tab: /players.json (one compact row per player) and the page that filters and sorts it in the browser."""
    last = PF.sort_values('date').groupby('player').tail(1).set_index('player')
    comps = PF.groupby('player').competition.agg(lambda s: '|'.join(sorted(set(s))))
    fee = F[F.player_id.notna() & F.price_cr.notna() & F.status.isin(['sold', 'retained'])].sort_values('year').groupby('player_id').tail(1).set_index('player_id')
    y12 = PF[PF.date >= A['year_from']]
    b12 = AG.batting_table(y12, ['player']); w12 = AG.bowling_table(y12, ['player']); m12 = y12.groupby('player').match_id.nunique()
    y24 = PF[PF.date >= A['recent_from']]
    b24 = AG.batting_table(y24, ['player']); w24 = AG.bowling_table(y24, ['player']); m24 = y24.groupby('player').match_id.nunique()
    st = PF.groupby('player').stumpings.sum()
    rnd = lambda v, k: None if v is None or pd.isna(v) else round(float(v), k)
    rows = []
    for r in D.itertuples():
        pid = r.player_id
        if pid not in last.index: continue
        b = BAT_ALL.loc[pid] if pid in BAT_ALL.index else None; w = BOWL_ALL.loc[pid] if pid in BOWL_ALL.index else None
        x = b12.loc[pid] if pid in b12.index else None; y = w12.loc[pid] if pid in w12.index else None
        lt = last.loc[pid]
        rows.append([r.display, URL[pid], r.country if isinstance(r.country, str) else '', int(APPS.get(pid, 0)),
                     int(b.runs) if b is not None else 0, rnd(b.sr, 1) if b is not None else None,
                     int(w.wkts) if w is not None else 0, rnd(w.econ, 2) if w is not None else None, lt.date, lt.team_c,
                     LEAGUE_SHORT.get(lt.competition, lt.competition).upper() if lt.competition in LEAGUE_SHORT else lt.competition,
                     comps.get(pid, ''), rnd(fee.price_cr[pid], 2) if pid in fee.index else None, int(fee.year[pid]) if pid in fee.index else None,
                     ago(r.dob), player_type(r.role, b, w, APPS.get(pid, 0), st.get(pid, 0)), rnd(b.avg, 1) if b is not None else None,
                     int(m12.get(pid, 0)), int(x.runs) if x is not None else 0, rnd(x.sr, 1) if x is not None else None, rnd(x.avg, 1) if x is not None else None,
                     int(y.wkts) if y is not None else 0, rnd(y.econ, 2) if y is not None else None,
                     int(x.balls) if x is not None else 0, int(y.balls) if y is not None else 0,
                     *period_stats(pid, b24, w24, m24, rnd)])
    (SOUT / 'players.json').write_text(json.dumps(rows, separators=(',', ':'), ensure_ascii=False))
    body = f"""<div class="card"><h1>Players</h1><p class="sub">Every men's T20 player in the data: {len(rows):,}. Pick a quick view or set your own filters, then click a column to sort. The period sets both who is listed (players who played in it) and the stats shown.</p>
<div class="chips" id="pv"><button type="button" data-v="all" class="on">Everyone</button><button type="button" data-v="runs12">Most runs, last 12 months</button>
<button type="button" data-v="wkts12">Most wickets, last 12 months</button><button type="button" data-v="sr12">Fastest scorers, last 12 months</button>
<button type="button" data-v="econ12">Most economical, last 12 months</button><button type="button" data-v="young">Young players (23 or under)</button>
{"" if WOMEN else '<button type="button" data-v="fee">Highest IPL fees</button>'}</div>
<div class="filters"><input id="pq" type="search" placeholder="Name"><div class="ms" id="pc" data-all="All countries" data-many="countries"></div>
<div class="ms" id="pl" data-all="All competitions" data-many="competitions"></div>
<select id="pr"><option value="">All roles</option><option>Batter</option><option>Bowler</option><option>All-rounder</option><option>Wicket-keeper</option></select>
<select id="pm"><option value="0">Any number of matches</option><option value="10">10+ matches</option><option value="50">50+ matches</option><option value="100">100+ matches</option></select>
<select id="pg"><option value="">Any age</option><option value="23">23 or under</option><option value="27">27 or under</option><option value="31">31 or under</option><option value="32+">32 or over</option></select>
<select id="ps"><option value="c">Period: career</option><option value="y">Period: last 12 months</option><option value="2">Period: last 2 years</option></select></div>
<p class="note" id="pn">Loading...</p><div class="scroll"><table id="pt"></table></div>
<p><button id="pp">← Previous</button> <button id="px">Next →</button></p>
<p class="note">Role comes from Wikipedia where it gives one; otherwise from his numbers (2+ overs a match = bowler, plus 15+ runs an innings = all-rounder; 2+ stumpings = wicket-keeper).
Last 12 months = since {E(dmy(A['year_from']))}; last 2 years = since {E(dmy(A['recent_from']))}. Age is shown only where the date of birth is known. Fastest scorers need 100+ balls and most economical 120+ balls in the last 12 months.</p></div>"""
    page('players', 'Players', body, 'Every men\'s T20 player: filter by country, competition, role, age and recent form, and sort by runs, wickets and IPL fee.', scripts=('players.js',))


def write_search(team_keys):
    idx = []
    for r in D.itertuples():
        alt = ' '.join(x for x in (r.name, r.unique_name, r.title if isinstance(r.title, str) else '') if isinstance(x, str))
        idx.append([r.display, URL[r.player_id], r.country if isinstance(r.country, str) else '', alt])
    for comp, team in team_keys: idx.append([team, TURL(comp, team), LEAGUE_SHORT.get(comp, comp).upper() if comp in LEAGUE_SHORT else comp, comp])
    for c in COMP_N.index: idx.append([c, LURL(c), 'competition', LEAGUE_SHORT.get(c, '')])
    (SOUT / 'search.json').write_text(json.dumps(idx, separators=(',', ':')))


# ------------------------------------------------------------------ head to head (batter v bowler)
H_SHARDS = 40
h2h_shard = lambda pid: int(pid[:6], 16) % H_SHARDS


def write_h2h():
    """/h2h/names.json (every player in a pairing: name, address) and /h2h/<n>.json: per player, his record against every bowler he faced
    (bat) and every batter he bowled to (bowl): [opponent, balls, runs, outs, dots, 4s, 6s, last year]."""
    h = A['h2h']
    h = h[h.batter.isin(URL) & h.bowler.isin(URL)]
    ids = sorted(set(h.batter) | set(h.bowler)); ix = {p: k for k, p in enumerate(ids)}
    (SOUT / 'h2h').mkdir(exist_ok=True)
    (SOUT / 'h2h' / 'names.json').write_text(json.dumps([[NAME[p], URL[p]] for p in ids], separators=(',', ':'), ensure_ascii=False))
    shards = [dict() for _ in range(H_SHARDS)]
    row = lambda opp, r: [ix[opp], int(r.b), int(r.r), int(r.o), int(r.d), int(r.f4), int(r.s6), int(r.last[:4])]
    for side, me, opp in (('bat', 'batter', 'bowler'), ('bowl', 'bowler', 'batter')):
        for pid, g in h.groupby(me):
            shards[h2h_shard(pid)].setdefault(DET.loc[pid].slug, {})[side] = [row(o, r) for o, r in zip(g[opp], g.itertuples())]
    for k, sd in enumerate(shards): (SOUT / 'h2h' / f'{k}.json').write_text(json.dumps(sd, separators=(',', ':'), ensure_ascii=False))


def h2h_block(pid):
    return (f'<div class="card"><h2>Head to head</h2><p class="note">{E(NAME[pid])}\'s record against every bowler he has faced and every batter he has bowled to, '
            'ball by ball, all T20 competitions. Type a name to see one matchup, or sort the list.</p>'
            f'<div id="h2h" data-slug="{E(DET.loc[pid].slug)}" data-shard="{h2h_shard(pid)}"><p class="note">Loading...</p></div>'
            '<p class="note">Balls exclude wides. "Out" counts only dismissals credited to the bowler (not run outs). Strike rate = runs per 100 balls.</p></div>')


# ------------------------------------------------------------------ form: risers and fallers
def spark(trend, w=120, h=28, col=None):
    """Small line of a player's monthly figure over the last 12 months; the dashed line is zero (par)."""
    if not isinstance(trend, list) or len(trend) < 2: return ''
    vs = [v for _, v in trend]; lo, hi = min(vs + [0]), max(vs + [0]); rng = (hi - lo) or 1
    x = lambda k: 2 + k * (w - 4) / (len(vs) - 1); y = lambda v: h - 3 - (v - lo) / rng * (h - 6)
    pts = ' '.join(f'{x(k):.1f},{y(v):.1f}' for k, v in enumerate(vs))
    col = col or ('#1db954' if vs[-1] >= vs[0] else '#e0574f')
    tip = ', '.join(f'{m[5:]}/{m[2:4]}: {v:+.0f}' for m, v in trend)
    return (f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}"><title>{E(tip)}</title><line x1="0" y1="{y(0):.1f}" x2="{w}" y2="{y(0):.1f}" stroke="#c9d1dc" stroke-dasharray="3 3"/>'
            f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2"/><circle cx="{x(len(vs) - 1):.1f}" cy="{y(vs[-1]):.1f}" r="2.5" fill="{col}"/></svg>')


LAST_TEAM = None


def form_innings(pid, kind):
    """His innings (or spells) in the last 3 months, newest first: what the form figure is made of."""
    f0 = A['form_dates'][0]
    p = PF[(PF.player == pid) & (PF.date >= f0)].sort_values('date', ascending=False)
    p = p[p.batted] if kind == 'bat' else p[p.bowled & (p.balls_bowled > 0)]
    ov = lambda b_: f'{b_ // 6}.{b_ % 6}' if b_ % 6 else str(b_ // 6)
    cells = []
    for x in p.itertuples():
        fig = (f'{x.runs}{"*" if x.not_out else ""} ({x.balls_faced})' if kind == 'bat' else f'{x.wickets}/{x.runs_conceded} ({ov(x.balls_bowled)})')
        cells.append(f'<span class="inn"><b>{E(fig)}</b> v {E(x.opp_c)}<small>{E(dmy(x.date))} · {E(LEAGUE_SHORT.get(x.competition, x.competition).upper() if x.competition in LEAGUE_SHORT else x.competition)}</small></span>')
    return ''.join(cells)


def form_table(kind, rising, scope, n=15):
    t = A['form'][(kind, scope)].sort_values('change', ascending=not rising).head(n)
    t = t[t.change > 0] if rising else t[t.change < 0]
    if not len(t): return '<p class="note">Nobody qualifies yet.</p>'
    lt = LAST_TEAM
    sg = lambda v, d=0: ('+' if v >= 0 else '−') + f'{abs(v):.{d}f}'
    if kind == 'bat':
        head = ['#', 'Player', 'Latest team', 'Inns', 'Runs', 'Avg', 'SR', 'Usual avg', 'Usual SR', 'Form change', '']
        cells = lambda r: [n0(r.inns_now), n0(r.runs_now), n1(r.runs_now / r.outs_now) if r.outs_now else f'{n0(r.runs_now)}*', n1(100 * r.runs_now / r.balls_now),
                           n1(r.runs_base / r.outs_base) if r.outs_base else '', n1(100 * r.runs_base / r.balls_base)]
    else:
        head = ['#', 'Player', 'Latest team', 'Inns', 'Wkts', 'Econ', 'Avg', 'Usual econ', 'Usual avg', 'Form change', '']
        cells = lambda r: [n0(r.inns_now), n0(r.wkts_now), n2(6 * r.runs_now / r.balls_now), n1(r.runs_now / r.wkts_now) if r.wkts_now else '–',
                           n2(6 * r.runs_base / r.balls_base), n1(r.runs_base / r.wkts_base) if r.wkts_base else '–']
    col = '#1db954' if rising else '#e0574f'
    rows = ''
    for k, (p, r) in enumerate(t.iterrows()):
        if p not in URL: continue
        team = tlink(lt.competition[p], lt.team_c[p]) if p in lt.index else ''
        vals = [str(k + 1), plink(p) + (f' <span class="note">{E(DET.loc[p].country)}</span>' if isinstance(DET.loc[p].country, str) else ''), team, *cells(r),
                f'<b class="{"up" if r.change > 0 else "down"}">{sg(r.change)}</b>',
                f'<button type="button" class="more" aria-expanded="false">{"Innings" if kind == "bat" else "Spells"} ▾</button>']
        rows += '<tr>' + ''.join(f'<td class="{"n" if 2 < j < 10 or j == 0 else ""}">{v}</td>' for j, v in enumerate(vals)) + '</tr>'
        rows += f'<tr class="det" hidden><td></td><td colspan="{len(head) - 1}"><div class="inns">{form_innings(p, kind)}</div></td></tr>'
    th = ''.join(f'<th class="{"n" if 2 < j < 10 or j == 0 else ""}">{h}</th>' for j, h in enumerate(head))
    return f'<div class="scroll"><table class="formt"><thead><tr>{th}</tr></thead><tbody>{rows}</tbody></table></div>'


def write_form():
    global LAST_TEAM
    LAST_TEAM = PF.sort_values('date').groupby('player').tail(1).set_index('player')
    f0, b0 = A['form_dates']; mb, mw = AN.MIN_FORM['bat'], AN.MIN_FORM['bowl']
    tb = A['form'][('bat', 'main')].sort_values('change', ascending=False)
    ex = ''
    if len(tb) and tb.index[0] in NAME:
        r = tb.iloc[0]; nm = NAME[tb.index[0]]
        ex = (f'<p><b>Example:</b> {E(nm)} has {n0(r.runs_now)} runs in {n0(r.inns_now)} innings in the last 3 months, out {n0(r.outs_now)} times, '
              f'at a strike rate of {n1(100 * r.runs_now / r.balls_now)}. Over the two years before that, his average was '
              f'{n1(r.runs_base / r.outs_base) if r.outs_base else "–"} and his strike rate {n1(100 * r.runs_base / r.balls_base)}. That jump is why he is near the top. '
              'Click "Innings" on any row to see the scores behind it.</p>')
    tabs = ''.join(f'<div class="fscope" data-scope="{sc}"{"" if sc == "main" else " hidden"}>'
                   + ''.join(f'<div class="card"><h2>{lab}</h2>{form_table(k, up, sc)}</div>'
                             for k, up, lab in (('bat', True, 'Batters in form'), ('bat', False, 'Batters out of form'), ('bowl', True, 'Bowlers in form'), ('bowl', False, 'Bowlers out of form')))
                   + '</div>' for sc in ('main', 'all'))
    body = (f'<div class="card"><h1>Form: who is hot, who is not</h1><p class="sub">Players doing much better, or much worse, than usual. The last 3 months (since {dmy(f0)}) '
            f'against the two years before them ({dmy(b0)} to {dmy(f0)}).</p>'
            '<div class="chips scopebtns"><button type="button" data-scope="main" class="on">Main competitions</button><button type="button" data-scope="all">Every competition</button></div>'
            f'<details class="how"><summary>How it works</summary>'
            '<p><b>Form change = how much more (or less) he is helping his team than usual, in runs per 100 balls.</b> '
            '+40 means that over the last 3 months he has been worth about 40 more runs every 100 balls than he usually is. −40 means 40 fewer.</p>'
            '<ol><li><b>Each ball is judged against an average player on the same ball:</b> same competition, season and phase of the innings. '
            'Scoring more runs than an average batter would have counts as a plus. Getting out counts as a minus, worth the runs an average batter '
            'makes per wicket there (about 20-30), because a wicket costs the team those runs.</li>'
            '<li>Add that up over the last 3 months, and again over the two years before, both per 100 balls. <b>Form change is the difference.</b></li>'
            '<li><b>Bowlers:</b> fewer runs than an average bowler would give away is a plus, and so is each wicket, per 4 overs. '
            'For bowlers, +10 means about 10 runs a game better than usual.</li>'
            '<li><b>Why not just compare averages or strike rates?</b> Each tells half the story: a high strike rate means little if he keeps getting out, '
            'and 40 off 20 balls in a low-scoring league is worth more than the same in a high-scoring one. Form change counts both, fairly.</li></ol>'
            f'<p class="note">To be listed, a batter needs {mb[0]}+ balls in the last 3 months and {mb[1]}+ in the two years before; a bowler {mw[0]}+ and {mw[1]}+. '
            f'Main competitions = the franchise leagues, the main domestic T20 competitions, and T20Is between the top {AN.N_TOP} nations. '
            'Three months is a short time: a big change is worth a look, not proof.</p></details>'
            + ex + '</div>' + tabs)
    page('form', 'Form: risers and fallers', body, 'T20 players in and out of form: the last three months against their usual level.', scripts=('league.js',))


def form_home():
    t = A['form'][('bat', 'main')].sort_values('change', ascending=False).head(5); w = A['form'][('bowl', 'main')].sort_values('change', ascending=False).head(5)
    li = lambda df, d: ''.join(f'<div>{plink(p)} <b class="up">{r.change:+.0f}</b></div>' for p, r in df.iterrows() if p in URL)
    return (f'<div class="card"><h2>In form</h2><div class="grid2"><div><b>Batters</b> <span class="note">form change</span><div class="list">{li(t, 1)}</div></div>'
            f'<div><b>Bowlers</b> <span class="note">form change</span><div class="list">{li(w, 2)}</div></div></div><p><a href="/form/">Risers and fallers →</a></p></div>')


# ------------------------------------------------------------------ ask a question
ASK_EX_M = ['How many runs has Virat Kohli scored in the middle overs against left-arm spinners in the last 2 years?', 'Jasprit Bumrah at the death in the IPL',
            'Which bowler has troubled Virat Kohli the most?', 'Which batter has dominated Sunil Narine?', "Virat Kohli's favourite opponents", 'Rohit Sharma in the powerplay in the last 5 years', 'Kohli vs Bumrah']
ASK_EX_W = ['How many runs has Smriti Mandhana scored against left-arm spin in the last 2 years?', 'Sophie Ecclestone in the powerplay', 'Ellyse Perry against India',
            'Which bowler has troubled Smriti Mandhana the most?', 'Which batter has dominated Sophie Ecclestone?', 'Mandhana vs Ecclestone']


def write_ask():
    ex = ASK_EX_W if WOMEN else ASK_EX_M
    meta = json.dumps(dict(recent=dmy(A['recent_from']), year=dmy(A['year_from'])))
    body = (f'<div class="card"><h1>Ask</h1><p class="sub">Ask for any player\'s numbers in plain words: a phase, a bowling type, left- or right-handers, a competition, '
            'an opponent, a period, or another player. The answer is looked up from the ball-by-ball data, and the page shows how it read your question.</p>'
            '<form id="af" class="askf"><input id="aq" type="search" autocomplete="off" placeholder="e.g. Kohli in the middle overs against left-arm spin in the last 2 years">'
            '<button type="submit">Ask</button></form>'
            '<div class="aex"><span class="note">Try:</span>' + ''.join(f'<button type="button">{E(x)}</button>' for x in ex) + '</div></div>'
            '<div id="aout"></div>'
            '<div class="card"><h2>What it understands</h2><ul class="note">'
            '<li><b>Players:</b> full names, surnames or first names (Kohli, Virat, SKY). If a name is shared, it picks the player with most matches and offers the others.</li>'
            '<li><b>Phases:</b> powerplay, middle overs, death overs.</li>'
            '<li><b>Bowling types</b> (for a batter): pace, spin, left-arm or right-arm pace, off-spin, leg-spin, left-arm spin, left-arm orthodox, wrist spin.</li>'
            '<li><b>Batters</b> (for a bowler): left-handers or right-handers. Words like wickets, economy or bowling switch to his bowling.</li>'
            '<li><b>Competitions:</b> IPL, BBL, PSL, CPL, SA20, ILT20, MLC, BPL, LPL, The Hundred, Blast, SMAT, T20Is, WPL, WBBL. <b>Opponents:</b> any team he has played against.</li>'
            '<li><b>Periods:</b> last 12 months, last 2 years, last 5 years (any number), in 2025, since 2023, between 2019 and 2022; otherwise the whole career.</li>'
            '<li><b>Favourite opponents:</b> "Kohli\'s favourite opponents", "which team does Kohli struggle against".</li>'
            '<li><b>Two players</b> with "vs" or "against" between them: their head-to-head.</li>'
            '<li><b>Rankings from head to heads:</b> which bowler has troubled a batter most, which batter has dominated a bowler, '
            'who a bowler has dismissed most, who scores fastest against a bowler.</li></ul>'
            '<p class="note">It reads the question with fixed rules rather than AI, so the numbers are always exact, and it says what it understood. '
            'If it reads something wrong, rephrase with the words above.</p></div>'
            f'<script type="application/json" id="ameta">{meta}</script>')
    page('ask', 'Ask', body, 'Ask for any T20 player\'s numbers in plain words: by phase, bowling type, opponent, competition and period.', scripts=('ask.js',))


# ------------------------------------------------------------------ opposition scout and fixtures
VKEY = lambda v: str(v).split(',')[0].strip() if isinstance(v, str) else ''


def scout_player(pid, ST, rec):
    """Everything the scout report needs about one player: last 2 years, all T20 competitions."""
    bt, bw = A['splits']['24m']
    d = DET.loc[pid]
    def g(df, key):
        if (pid, key) not in df.index: return None
        r = df.loc[(pid, key)]; return [int(r.balls), int(r.runs), int(r.get('outs', r.get('wkts', 0))), int(r.dots), int(r.fours), int(r.sixes)]
    bat = {k: g(bt['pace'], v) for k, v in (('pace', 'Against pace'), ('spin', 'Against spin'))}
    bat.update({k: g(bt['phase'], v) for k, v in (('pp', 'Powerplay'), ('mid', 'Middle'), ('death', 'Death'))})
    bowl = {k: g(bw['phase'], v) for k, v in (('pp', 'Powerplay'), ('mid', 'Middle'), ('death', 'Death'))}
    bowl.update({k: g(bw['bhand'], v) for k, v in (('rhb', 'Right-handed'), ('lhb', 'Left-handed'))})
    tot = lambda dd, keys: [sum(x[i] for x in (dd[k] for k in keys) if x) for i in range(6)] if any(dd[k] for k in keys) else None
    bat['all'] = tot(bat, ('pp', 'mid', 'death')); bowl['all'] = tot(bowl, ('pp', 'mid', 'death'))
    fb = A['form'][('bat', 'all')]; fw = A['form'][('bowl', 'all')]
    p = rec.get(pid)
    ov = lambda b_: f'{b_ // 6}.{b_ % 6}' if b_ % 6 else str(b_ // 6)
    inns = [f'{x.runs}{"*" if x.not_out else ""}({x.balls_faced})' for x in p[p.batted].head(6).itertuples()] if p is not None else []
    spells = [f'{x.wickets}/{x.runs_conceded}({ov(x.balls_bowled)})' for x in p[p.bowled & (p.balls_bowled > 0)].head(6).itertuples()] if p is not None else []
    return dict(n=NAME[pid], u=URL[pid], c=d.country if isinstance(d.country, str) else '', h=A['bhand'].get(pid, 'Unknown'), t=A['btype'].get(pid, 'Unknown'),
                pos=ST.get(pid), bat=bat, bowl=bowl, fb=round(float(fb.change[pid])) if pid in fb.index else None,
                fw=round(float(fw.change[pid]), 1) if pid in fw.index else None, ri=inns, rs=spells)


def write_scout_soon():
    body = ('<div class="card soon"><h1>Opposition scouting reports</h1><p class="sub">Coming soon: we are still building this.</p>'
            '<p>For every upcoming fixture, a full report on the opponent: how they bat and bowl in each phase, every key player\'s strengths and weaknesses '
            'against pace and spin, batter-against-bowler matchups, the ground, and a game plan for the coaching staff.</p>'
            '<p class="note">In the meantime, the <a href="/fixtures/">Fixtures</a> calendar, <a href="/ask/">Ask</a>, <a href="/compare/">Compare</a> and '
            'each player\'s Matchups and Head to head tabs have most of the numbers.</p></div>')
    page('scout', 'Opposition scout: coming soon', body, 'Opposition scouting reports for every upcoming T20 fixture: coming soon.')


def write_scout():
    if not SCOUT_LIVE: return write_scout_soon()
    """/scout/<competition>.json for every competition played in the last 2 years (teams, squads, likely XIs, results, grounds,
    player profiles and head to heads between the squads), and the page that writes the report in the browser (scout.js)."""
    since = A['recent_from']; y1 = A['year_from']
    recm = M[M.date >= since]
    comps = [c for c, n in recm.competition.value_counts().items() if n >= 20 and c != 'T20 International (non-official)']
    # usual batting position, last 2 years
    pos = PF[(PF.date >= since) & PF.batted & PF.bat_pos.notna()].groupby('player').bat_pos.median().round().astype(int).to_dict()
    rec = {p: g for p, g in PF[PF.date >= since].sort_values('date', ascending=False).groupby('player')}
    fees = F[F.player_id.notna() & F.status.isin(['sold', 'retained'])] if len(F) else F
    fee_year = int(fees.year.max()) if len(fees) else None
    h2h = A['h2h'][A['h2h'].b >= 6]
    (SOUT / 'scout').mkdir(exist_ok=True)
    index = []
    for comp in comps:
        cm = M[M.competition == comp]; cp = PF[PF.competition == comp]
        r2 = cm[cm.date >= since]
        teams = sorted({TEAMFIX(comp, x) for x in pd.concat([r2.team1, r2.team2])})
        if comp == 'T20 International':
            top = set(A['top_nations']); teams = [x for x in teams if x in top]
        T = {}
        for tm in teams:
            tp = cp[(cp.team_c == tm)].sort_values('date')
            if not len(tp): continue
            last = tp[tp.match_id == tp.match_id.iloc[-1]].sort_values('bat_pos')
            xi = [p for p in last.player if p in URL]
            squad_src = 'recent line-ups'
            recent = tp[tp.date >= y1] if (tp.date >= y1).any() else tp[tp.season == tp.season.iloc[-1]]
            squad = [p for p in recent.groupby('player').match_id.nunique().sort_values(ascending=False).index if p in URL]
            if comp == 'Indian Premier League' and fee_year:
                fs = fees[(fees.year == fee_year) & (fees.team == tm)].player_id.tolist()
                if fs: squad = [p for p in fs if p in URL]; squad_src = f'{fee_year} squad (auction and retentions)'; xi = [p for p in xi if p in set(squad)] + [p for p in squad if p not in xi]
            tm_matches = cm[(cm.team1.map(lambda x: TEAMFIX(comp, x)) == tm) | (cm.team2.map(lambda x: TEAMFIX(comp, x)) == tm)].sort_values('date')
            res = []
            for r in tm_matches.tail(6).itertuples():
                opp = TEAMFIX(comp, r.team2 if TEAMFIX(comp, r.team1) == tm else r.team1)
                w = 'W' if isinstance(r.winner, str) and TEAMFIX(comp, r.winner) == tm else ('L' if isinstance(r.winner, str) else '–')
                res.append([r.date, opp, w, result_line(r, comp)])
            home = VKEY(tm_matches.tail(20).venue.mode().iloc[0]) if len(tm_matches) else ''
            T[tm] = dict(xi=xi[:12], squad=squad[:25], src=squad_src, res=res[::-1], home=home)
        if len(T) < 2: continue
        ids = sorted({p for x in T.values() for p in x['squad'] + x['xi']})
        players = {p: scout_player(p, pos, rec) for p in ids}
        idset = set(ids)
        hh = h2h[h2h.batter.isin(idset) & h2h.bowler.isin(idset)]
        pairs = [[r.batter, r.bowler, int(r.b), int(r.r), int(r.o)] for r in hh.itertuples()]
        # grounds this competition has used in the last 3 years: results there in all T20s of this gender, last 5 years
        vk_c = cm[cm.date >= (AN.TODAY - pd.DateOffset(years=3)).strftime('%Y-%m-%d')].venue.map(VKEY).value_counts()
        m5 = M[M.date >= (AN.TODAY - pd.DateOffset(years=5)).strftime('%Y-%m-%d')].assign(vk=lambda d: d.venue.map(VKEY))
        grounds = {}
        for vk in vk_c.index[:20]:
            gm = m5[m5.vk == vk]
            if len(gm) < 3: continue
            first = [INN_BY[m][0] for m in gm.match_id if m in INN_BY and len(INN_BY[m]) >= 1]
            res_m = gm[gm.winner.notna() & gm.match_id.isin(INN_BY)]
            bat1 = sum(1 for r in res_m.itertuples() if INN_BY[r.match_id][0][2] == r.winner)
            toss = gm[gm.toss_decision.notna()]
            ps = A['venue_ps']
            pace = ps.loc[(vk, 'Against pace')] if (vk, 'Against pace') in ps.index else None; spin = ps.loc[(vk, 'Against spin')] if (vk, 'Against spin') in ps.index else None
            grounds[vk] = dict(n=int(len(gm)), first=round(float(np.mean([x[3] for x in first])), 0) if first else None,
                               hi=int(max(x[3] for x in first)) if first else None, bat1=round(100 * bat1 / len(res_m)) if len(res_m) else None,
                               tbat=round(100 * (toss.toss_decision == 'bat').mean()) if len(toss) else None,
                               tw=round(100 * (toss.toss_winner == toss.winner).mean()) if len(toss) else None,
                               pace=[int(pace.balls), int(pace.runs), int(pace.wkts)] if pace is not None else None,
                               spin=[int(spin.balls), int(spin.runs), int(spin.wkts)] if spin is not None else None)
        key = slug(LEAGUE_SHORT.get(comp, comp))
        (SOUT / 'scout' / f'{key}.json').write_text(json.dumps(dict(comp=comp, teams=T, players=players, h2h=pairs, grounds=grounds, since=dmy(since)),
                                                              separators=(',', ':'), ensure_ascii=False, default=lambda o: int(o) if hasattr(o, 'item') else str(o)))
        index.append([comp, key, sorted(T), sorted(grounds, key=lambda g: -grounds[g]['n'])])
    (SOUT / 'scout' / 'index.json').write_text(json.dumps(index, separators=(',', ':'), ensure_ascii=False))
    SCOUT_KEYS.update({c: k for c, k, *_ in index})
    body = ('<div class="card"><h1>Opposition scout</h1><p class="sub">Pick your team and the opponent: their likely XI, how each batter scores and gets out against pace, '
            'spin and in each phase, how their bowlers are used, how your players have done against theirs, recent form, and the ground.</p>'
            '<div class="filters"><select id="sc"></select><label class="note">Your team <select id="sa"></select></label><label class="note">Opponent <select id="sb"></select></label>'
            '<label class="note">Ground <select id="sv"></select></label></div></div><div id="sout"><p class="note">Loading...</p></div>'
            f'<div class="card"><p class="note">Player figures: the last 2 years (since {dmy(since)}), all T20 competitions, from ball-by-ball data. Head to heads: whole careers, '
            '6+ balls. A "watch" note appears when a batter scores at least 15% slower against something than usual, or gets out at least a third more often; '
            'at least 30 balls. Grounds: all T20s there in the last 5 years. Bowling type and batting hand come from Wikidata and Wikipedia. '
            'Ball-by-ball data has no shot direction or pitch maps, so there are no wagon wheels.</p></div>')
    page('scout', 'Opposition scout', body, 'Scout any T20 opponent: likely XI, weaknesses against pace and spin, bowling plans, head to heads and the ground.', scripts=('scout.js',))


SCOUT_KEYS = {}
SCOUT_LIVE = False          # the scouting report is being rebuilt: until then /scout/ says so and fixtures have no scout buttons
UPCOMING = []


FX_COLOURS = ['#e8590c', '#1a5fb4', '#2b8a3e', '#9c36b5', '#c2255c', '#0c8599', '#e67700', '#5f3dc4', '#364fc7', '#087f5b', '#a61e4d', '#495057']


def write_fixtures():
    """A month calendar of fixtures (fixtures.js shows one month at a time, filters by competition and opens a match)."""
    f = DCACHE / 'fixtures.json'
    meta = json.loads(f.read_text()) if f.exists() else {'fixtures': [], 'made': ''}
    fx = meta['fixtures']
    comps = sorted({x['comp'] for x in fx}, key=lambda c: -sum(1 for x in fx if x['comp'] == c))
    col = {c: FX_COLOURS[k % len(FX_COLOURS)] for k, c in enumerate(comps)}
    short = lambda c: (LEAGUE_SHORT.get(c, c).upper() if c in LEAGUE_SHORT else c.replace('T20 International', 'T20I'))
    items = []
    for x in fx:
        k = SCOUT_KEYS.get(x['comp']); v = VKEY(x['venue'])
        sc = [[f'/scout/?c={quote(k)}&a={quote(me)}&b={quote(op)}&v={quote(v)}', op] for me, op in ((x['team1'], x['team2']), (x['team2'], x['team1']))] if SCOUT_LIVE and k and not x['result'] and not x.get('tbc') else []
        items.append(dict(d=x['date'], c=x['comp'], s=short(x['comp']), k=col[x['comp']], t1=x['team1'], t2=x['team2'], v=x['venue'], r=x['round'], tm=x['time'], res=x['result'],
                          sc=[[BASE + u, o] for u, o in sc], tb=bool(x.get('tbc')), src=x['source'], cl=LURL(x['comp']) if x['comp'] in COMP_N.index else ''))
    data = json.dumps(dict(items=items, today=AN.TODAY.strftime('%Y-%m-%d'), comps=[[c, short(c), col[c]] for c in comps]), ensure_ascii=False).replace('</', '<\\/')
    body = ('<div class="card"><h1>Fixtures</h1><p class="sub">T20 matches coming up, and the last few days. Each colour is a competition: click one in the key to show only that. '
            'Click a match for the details.</p><div class="fxkey" id="fxkey"></div></div>'
            '<div class="card"><div class="calhead"><button type="button" id="fxprev" aria-label="Previous month">←</button><h2 id="fxmonth"></h2>'
            '<button type="button" id="fxnext" aria-label="Next month">→</button><button type="button" id="fxtoday">Today</button></div>'
            '<div class="cal" id="fxcal"></div><div class="fxlist" id="fxlist"></div></div>'
            '<div class="fxpop" id="fxpop" hidden></div>'
            f'<div class="card"><p class="note">Dates, teams and grounds from each competition\'s Wikipedia page (CC BY-SA), read every day; last read {E(dmy(meta.get("made", "")))}. '
            'Results appear once Wikipedia has them. Some competitions do not list fixtures on Wikipedia, so this is not every T20 match. Times are as listed there; check with the organisers.</p></div>'
            f'<script type="application/json" id="fxdata">{data}</script>')
    page('fixtures', 'Fixtures', body, 'Upcoming T20 fixtures on a calendar, with an opposition scout for every match.', scripts=('fixtures.js',))
    return [x for x in fx if x['date'] >= AN.TODAY.strftime('%Y-%m-%d')][:6]


def fixtures_home(up):
    if not up: return ''
    rows = ''.join(f'<div><b>{E(pd.Timestamp(x["date"]).strftime("%a %d-%m"))}</b> {E(x["team1"])} v {E(x["team2"])} <span class="note">{E(x["comp"])}</span></div>' for x in up)
    return f'<div class="card"><h2>Coming up</h2><div class="list">{rows}</div><p><a href="/fixtures/">All fixtures and scout reports →</a></p></div>'


# ------------------------------------------------------------------ compare players
N_SHARDS = 40


def write_compare():
    """/compare.json (who can be picked) and /cmp/<n>.json (each player's numbers for three periods), drawn by compare.js."""
    rnd = lambda v, k=2: None if v is None or pd.isna(v) else round(float(v), k)
    per_pf = {'12m': PF[PF.date >= A['year_from']], '24m': PF[PF.date >= A['recent_from']], 'career': PF}
    tabs = {p: (AG.batting_table(x, ['player']), AG.bowling_table(x, ['player']), x.groupby('player').match_id.nunique()) for p, x in per_pf.items()}
    peers = {'12m': ('ybat', 'ybowl'), '24m': ('bat', 'bowl'), 'career': ('cbat', 'cbowl')}
    labels = dict(phase=AN.PHASES, btype=AN.BOWL_TYPES, pace=['Against pace', 'Against spin'], bhand=AN.HANDS,
                  posg=['Openers', 'Top and middle order', 'Finishers', 'Tail (9-11)'])
    # splits re-indexed by player for fast lookup
    SP = {p: ({c: g for c, g in bt.items()}, {c: g for c, g in bw.items()}) for p, (bt, bw) in A['splits'].items()}
    idx, shards = [], [dict() for _ in range(N_SHARDS)]
    for pid in APPS[APPS >= 5].index:
        if pid not in URL: continue
        d = DET.loc[pid]; sh = int(pid[:6], 16) % N_SHARDS
        idx.append([NAME[pid], d.slug, d.country if isinstance(d.country, str) else '', d.role if isinstance(d.role, str) else '', sh])
        out = {}
        for p in ('12m', '24m', 'career'):
            bt, bw, mt = tabs[p]
            b = bt.loc[pid] if pid in bt.index else None; w = bw.loc[pid] if pid in bw.index else None
            if not mt.get(pid, 0): out[p] = None; continue
            st = [int(mt[pid]),
                  *([int(b.inns), int(b.runs), rnd(b.avg, 1), rnd(b.sr, 1), int(b.fifties), int(b.hundreds), b.best, int(b.fours), int(b.sixes)] if b is not None else [0, 0, None, None, 0, 0, '', 0, 0]),
                  *([int(w.inns), w.overs, int(w.wkts), rnd(w.econ), rnd(w.avg, 1), rnd(w.bsr, 1), w.best, int(w.fourw)] if w is not None else [0, '', 0, None, None, None, '', 0])]
            sb, sw = SP[p]
            spl = {}
            for c, g in sb.items():
                if pid in g.index.get_level_values(0):
                    x = g.loc[pid]
                    spl['b_' + c] = [[labels[c].index(k), int(r.balls), int(r.runs), int(r.outs), int(r.dots), int(r.fours), int(r.sixes), round(float(r.par), 1)]
                                     for k, r in x.iterrows() if k in labels[c]]
            for c, g in sw.items():
                if pid in g.index.get_level_values(0):
                    x = g.loc[pid]
                    spl['w_' + c] = [[labels[c].index(k), int(r.balls), int(r.runs), int(r.wkts), int(r.dots), int(r.fours), int(r.sixes), round(float(r.par), 1)]
                                     for k, r in x.iterrows() if k in labels[c] and (r.balls or r.runs)]
            radar = []
            for key, ms in zip(peers[p], (AN.BAT_MEASURES, AN.BOWL_MEASURES)):
                df, pc = A[key], A[key + '_pct']
                gk = df.at[pid, 'grp'] if pid in pc.index else None
                radar.append([[rnd(df.at[pid, k]), rnd(pc.at[pid, k])] for k, *_ in ms] + [int(df.at[pid, 'balls']), gk, int(A['gsize'][key][gk])] if pid in pc.index else None)
            out[p] = dict(s=st, x=spl, r=radar)
        shards[sh][d.slug] = out
    (SOUT / 'cmp').mkdir(exist_ok=True)
    for k, sd in enumerate(shards): (SOUT / 'cmp' / f'{k}.json').write_text(json.dumps(sd, separators=(',', ':'), ensure_ascii=False))
    idx.sort(key=lambda r: r[0])
    meta = dict(bat=[[lab, b] for _, lab, b, *_ in AN.BAT_MEASURES], bowl=[[lab, b] for _, lab, b, *_ in AN.BOWL_MEASURES], labels=labels,
                n={'12m': [A['n_ybat'], A['n_ybowl']], '24m': [A['n_bat'], A['n_bowl']], 'career': [A['n_cbat'], A['n_cbowl']]},
                min={'12m': AN.MIN_YEAR, '24m': AN.MIN_BALLS, 'career': AN.MIN_CAREER},
                periods=[['career', 'Career'], ['24m', f'Last 2 years (since {dmy(A["recent_from"])})'], ['12m', f'Last 12 months (since {dmy(A["year_from"])})']])
    (SOUT / 'compare.json').write_text(json.dumps(dict(meta=meta, players=idx), separators=(',', ':'), ensure_ascii=False))
    body = (f'<div class="card"><h1>Compare two players</h1><p class="sub">Pick two players and a period. Every number on the page is for that period. '
            f'{len(idx):,} players with 5+ matches.</p><div class="filters"><input id="c0" list="cl" placeholder="First player"><input id="c1" list="cl" placeholder="Second player">'
            '<select id="cp"></select></div><datalist id="cl"></datalist></div>'
            '<div id="cout"><p class="note">Loading...</p></div>'
            '<div class="card"><p class="note">Radar: each axis is his percentile among players with enough balls in the same period '
            f'({AN.MIN_YEAR}+ for 12 months, {AN.MIN_BALLS}+ for 2 years, {AN.MIN_CAREER}+ for a career), all men\'s T20 competitions together; 100 = best. '
            'For economy, balls per wicket and dot balls faced, lower counts as better. "vs par" compares each ball with the average ball in the same competition, '
            'season and phase (T20Is between top nations have their own par). Bowling type and batting hand come from Wikidata and Wikipedia. '
            'The better figure in each row is in bold.</p></div>')
    page('compare', 'Compare players', body, 'Compare two T20 players: stats side by side, radar charts and splits by phase, bowling type and batter hand.', scripts=('compare.js',))


# ------------------------------------------------------------------ best by role (filters added up in the browser)
def write_roles():
    """/roles.json (players, competitions, labels) and /roles_<period>.json (rows per player, competition and position or phase).
    roles.js adds up the rows for the competitions picked, so any mix of leagues works."""
    pids = sorted({r[0] for d in A['roles'].values() for k in ('bat', 'bowl') for r in d[k]} & set(URL))
    pix = {p: k for k, p in enumerate(pids)}
    comps = sorted({r[1] for d in A['roles'].values() for k in ('bat', 'bowl') for r in d[k]}, key=lambda c: -int(COMP_N.get(c.split(' (')[0], 0)))
    cix = {c: k for k, c in enumerate(comps)}
    ctry = lambda p: DET.loc[p].country if isinstance(DET.loc[p].country, str) else ''
    players = [[NAME[p], URL[p], ctry(p), AN.HANDS.index(A['bhand'].get(p, 'Unknown')) if A['bhand'].get(p, 'Unknown') in AN.HANDS else 2,
                AN.BOWL_TYPES.index(A['btype'].get(p, 'Unknown'))] for p in pids]
    for per, d in A['roles'].items():
        bat = [[pix[r[0]], cix[r[1]], *r[2:]] for r in d['bat'] if r[0] in pix]
        bowl = [[pix[r[0]], cix[r[1]], *r[2:]] for r in d['bowl'] if r[0] in pix]
        inns = [[pix[p], cix[c], int(n)] for (p, c), n in d['binns'].items() if p in pix]
        (SOUT / f'roles_{per}.json').write_text(json.dumps(dict(bat=bat, bowl=bowl, inns=inns), separators=(',', ':'), ensure_ascii=False))
    fr = [c for c in comps if c in AN.FRANCHISE_LEAGUES]
    main = AN.MAIN_LEAGUE
    top = f'T20 International (top {AN.N_TOP} v top {AN.N_TOP})'
    meta = dict(players=players, comps=comps, pos=AN.POS, phases=AN.PHASES, hands=AN.HANDS, types=AN.BOWL_TYPES,
                periods=[['12m', f'Last 12 months (since {dmy(A["year_from"])})'], ['24m', f'Last 2 years (since {dmy(A["recent_from"])})'], ['career', 'Career']],
                presets=[['All competitions', []], ['WPL' if WOMEN else 'IPL', [main]], ['Franchise leagues', fr], [f'T20Is between top {AN.N_TOP} nations', [top]],
                         [('WPL' if WOMEN else 'IPL') + f' + top-{AN.N_TOP} T20Is', [main, top]]])
    (SOUT / 'roles.json').write_text(json.dumps(meta, separators=(',', ':'), ensure_ascii=False))
    body = ('<div class="card"><h1>Best by role</h1><p class="sub">Pick batters or bowlers, a period and any mix of competitions, then narrow it down. '
            'Hover a dot for the player; click it to open the profile.</p>'
            '<div class="rstep"><span class="rnum">1</span><div class="seg" id="rkind"><button type="button" data-k="bat" class="on">Batters</button><button type="button" data-k="bowl">Bowlers</button></div></div>'
            '<div class="rstep"><span class="rnum">2</span><div><div class="rlab">Show me</div><div class="chips" id="rquick"></div></div></div>'
            '<div class="rstep"><span class="rnum">3</span><div><div class="rlab">Period and competitions</div><div class="filters"><select id="rp"></select>'
            '<div class="ms" id="rc" data-all="All competitions" data-many="competitions"></div></div></div></div>'
            '<details class="rmore"><summary>More filters</summary><div class="filters"><span id="rx"></span><select id="rm"></select>'
            '<input id="rq" type="search" placeholder="Highlight a player"></div></details></div>'
            '<div class="card"><div class="rhead"><h2 id="rt"></h2><label class="note">Rank by <select id="rk"></select></label></div><div id="rc2"></div><p class="note" id="rn"></p></div>'
            '<div class="card"><div class="scroll"><table id="rtab"></table></div></div>'
            '<div class="card"><p class="note">Position is where the player came in (1 and 2 = openers, 3-5, finishers 6-8). Phases: powerplay overs 1-6, middle 7-15, death 16-20 '
            '(The Hundred: first 25 balls, middle 50, last 25). "vs par" compares each ball with the average ball in the same competition, season and phase. '
            f'Top {AN.N_TOP} nations: {", ".join(map(E, A["top_nations"]))}. Batting hand and bowling type come from Wikidata and Wikipedia; '
            'players with no style recorded only show when that filter is on "All".</p></div>')
    page('roles', 'Best by role', body, 'The best T20 openers, finishers, six hitters, players against pace and spin, and bowlers of every type and phase.', scripts=('roles.js',))


# ------------------------------------------------------------------ news data for the filters
NEWS_COMPS = [('IPL', r'\bIPL\b|Indian Premier League'), ('T20 World Cup', r'T20 World Cup|World T20'), ('Big Bash', r'\bBBL\b|Big Bash'),
              ('PSL', r'\bPSL\b|Pakistan Super League'), ('SA20', r'\bSA20\b'), ('The Hundred', r'The Hundred'), ('CPL', r'\bCPL\b|Caribbean Premier League'),
              ('ILT20', r'\bILT20\b|International League T20'), ('MLC', r'\bMLC\b|Major League Cricket'), ('BPL', r'\bBPL\b|Bangladesh Premier League'),
              ('T20 Blast', r'T20 Blast|Vitality Blast'), ('Syed Mushtaq Ali', r'Mushtaq Ali|\bSMAT\b'), ('T20Is', r'\bT20Is?\b'),
              ('Tests', r'\bTests?\b|Ashes|Boxing Day|\bWTC\b'), ('ODIs', r'\bODIs?\b|One-Day|one-day|Champions Trophy'),
              ('Indian domestic', r'Ranji|Vijay Hazare|Duleep|Irani'), ("Women's cricket", r"\b[Ww]omen'?s?\b|\bWPL\b|\bWBBL\b")]
NEWS_COUNTRIES = ['India', 'Australia', 'England', 'South Africa', 'New Zealand', 'Pakistan', 'Sri Lanka', 'West Indies', 'Bangladesh', 'Afghanistan',
                  'Ireland', 'Zimbabwe', 'Scotland', 'Netherlands', 'Nepal', 'USA', 'United Arab Emirates', 'Oman', 'Namibia', 'Canada']
_NC = {c: re.compile(r'\b' + re.escape(c) + r'\b' + (r'|\bUAE\b' if c == 'United Arab Emirates' else r'|United States' if c == 'USA' else '')) for c in NEWS_COUNTRIES}


# a franchise's name also places a story in its league ('Sixers' -> Big Bash). County names are left out: they play every format.
_LEAGUE_OF = {'Indian Premier League': 'IPL', 'Big Bash League': 'Big Bash', 'Pakistan Super League': 'PSL', 'SA20': 'SA20', 'Caribbean Premier League': 'CPL',
              'International League T20': 'ILT20', 'Major League Cricket': 'MLC', 'Bangladesh Premier League': 'BPL', 'The Hundred': 'The Hundred'}
_recent_teams = M[M.date >= str(int(M.date.max()[:4]) - 3)]
_TEAM_RX = {lab: re.compile(r'\b(' + '|'.join(sorted({re.escape(TEAMFIX(c, t)) for c in [comp] for t in pd.concat([g.team1, g.team2]).unique()}, key=len, reverse=True)) + r')\b')
            for comp, lab in _LEAGUE_OF.items() for g in [_recent_teams[_recent_teams.competition == comp]] if len(g)}
_TEAM_RX['Big Bash'] = re.compile(_TEAM_RX.get('Big Bash', re.compile('x^')).pattern + r'|\b(Sixers|Thunder|Renegades|Scorchers|Strikers|Hurricanes)\b')


def news_topics(it):
    text = it['title'] + ' ' + (it.get('summary') or '')
    comps = [lab for lab, rx in NEWS_COMPS if re.search(rx, text) or (lab in _TEAM_RX and _TEAM_RX[lab].search(text))]
    who = [p for p in NEWS_TAGS.get(it['link'], []) if p in URL]
    countries = {c for c, rx in _NC.items() if rx.search(text)}
    countries |= {DET.loc[p].country for p in who if DET.loc[p].country in _NC}      # a story about Kohli is India news too
    return comps, sorted(countries), who


def write_news_json():
    rows = []
    for it in NEWS:
        comps, countries, who = news_topics(it)
        rows.append([it['title'], it['link'], it['source'], it['date'], it.get('summary') or '', comps, countries, [[NAME[p], URL[p]] for p in who]])
    (SOUT / 'news.json').write_text(json.dumps(dict(comps=[c for c, _ in NEWS_COMPS], items=rows), separators=(',', ':'), ensure_ascii=False))


# ------------------------------------------------------------------ main
if __name__ == '__main__':
    # each build replaces only its own site: the men's build keeps dist/women/, the women's build touches nothing else
    if WOMEN:
        if SOUT.exists(): shutil.rmtree(SOUT)
    elif OUT.exists():
        for x in OUT.iterdir():
            if x.name == 'women': continue
            shutil.rmtree(x) if x.is_dir() else x.unlink()
    SOUT.mkdir(parents=True, exist_ok=True)
    for f in ('style.css', 'search.js', 'players.js', 'player.js', 'compare.js', 'news.js', 'roles.js', 'league.js', 'ask.js', 'scout.js', 'fixtures.js'): shutil.copy(SITE / f, SOUT / f)
    players = D.player_id.tolist()
    if SAMPLE:                                                              # the best-known players first, for a quick look
        players = APPS.sort_values(ascending=False).index[:300].tolist()
    groups = dict(tuple(PF.groupby('player')))
    for k, pid in enumerate(players):
        if pid in groups: write_player(pid, groups[pid])
        if k % 1000 == 0: print(f'  players {k}/{len(players)}', flush=True)
    tgroups = dict(tuple(PF.groupby(['competition', 'team_c'])))
    team_keys = sorted(tgroups)
    for comp, team in team_keys:
        write_team(comp, team, tgroups[(comp, team)])
    print(f'  teams {len(team_keys)}', flush=True)
    for comp, lp in PF.groupby('competition'): write_league(comp, lp)
    write_league_index(); write_players(); write_news(); write_news_json(); write_compare(); write_h2h(); write_roles(); write_ask(); write_scout(); UPCOMING.extend(write_fixtures()); write_redirects(); write_about(); write_home(); write_search(team_keys)
    if not WOMEN: (OUT / '404.html').write_text((OUT / 'about' / 'index.html').read_text().replace('<h1>About the data</h1>', '<h1>Page not found</h1><p>Try the search box above.</p><h2>About the data</h2>', 1))
    n = sum(1 for p in SOUT.rglob('index.html') if WOMEN or 'women' not in p.relative_to(OUT).parts[:1])
    print(f'built {n:,} pages into {SOUT}')
