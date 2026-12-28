"""Build the CricketMarkt website into dist/ from data/clean/.

  python site/build.py            # everything (about 2-3 minutes)
  python site/build.py --sample   # 300 players only, for a quick look

Pages: /, /players/<slug>/, /teams/<slug>/, /leagues/<slug>/, /rankings/, /about/, plus /search.json for the search box.
Every page credits its sources in the footer (Cricsheet ODC-BY, Wikipedia CC BY-SA, Wikidata CC0, Commons per photo).
"""
import html, json, re, shutil, sys, unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import aggregate as AG
from matching import FRANCHISE

ROOT = Path(__file__).resolve().parents[1]; OUT = ROOT / 'dist'; SITE = Path(__file__).parent
SAMPLE = '--sample' in sys.argv
E = lambda s: html.escape(str(s)) if s is not None and not (isinstance(s, float) and np.isnan(s)) else ''


def slug(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-') or 'x'


def n0(v): return '' if v is None or pd.isna(v) else f'{int(round(v)):,}'
def n1(v): return '' if v is None or pd.isna(v) else f'{v:.1f}'
def n2(v): return '' if v is None or pd.isna(v) else f'{v:.2f}'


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
        '(<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA</a>). IPL fees: Wikipedia. Photos: Wikimedia Commons, credited on each photo. '
        'Men\'s T20 only. Matches involving Afghanistan are withheld by Cricsheet and are missing here. <a href="/about/">About the data</a>.')


def page(path, title, body, desc=''):
    """Write one page: path like 'players/virat-kohli-ba607b88' (folder with index.html) or '' for the home page."""
    upd = STAMP
    doc = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)} · CricketMarkt</title><meta name="description" content="{E(desc or title)}"><link rel="stylesheet" href="/style.css"></head><body>
<header class="top"><div class="in"><a class="logo" href="/">Cricket<b>Markt</b></a>
<nav><a href="/players/">Players</a><a href="/leagues/">Leagues</a><a href="/rankings/">Rankings</a><a href="/fees/">IPL fees</a><a href="/about/">About</a></nav>
<div class="search"><input type="search" placeholder="Search players, teams, leagues" aria-label="Search"></div></div></header>
<main>{body}</main><footer>{FOOT} Data updated {upd}.</footer><script src="/search.js" defer></script></body></html>'''
    d = OUT / path; d.mkdir(parents=True, exist_ok=True); (d / 'index.html').write_text(doc)


def table(cols, rows, cls=''):
    """cols: [(label, numeric?)]; rows: list of lists of html strings."""
    h = ''.join(f'<th class="{"n" if num else ""}">{E(c)}</th>' for c, num in cols)
    b = ''.join('<tr>' + ''.join(f'<td class="{"n" if cols[k][1] else ""}">{v}</td>' for k, v in enumerate(r)) + '</tr>' for r in rows)
    return f'<div class="scroll"><table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


# ------------------------------------------------------------------ load and prepare
M, PF, D, F = AG.load()
STAMP = datetime.now(timezone.utc).strftime('%d %b %Y')
TEAMFIX = lambda comp, t: FRANCHISE.get(t, t) if comp == 'Indian Premier League' else t        # one name per IPL franchise
PF['team_c'] = [TEAMFIX(c, t) for c, t in zip(PF.competition, PF.team)]
PF['opp_c'] = [TEAMFIX(c, t) for c, t in zip(PF.competition, PF.opponent)]
SEASON_ORDER = PF.groupby(['competition', 'season']).date.min()                                 # seasons sorted by their first match
COMP_N = M.competition.value_counts()


def display_name(r):
    t = r.get('title')
    if isinstance(t, str) and t: return re.sub(r'\s*\([^)]*\)\s*$', '', t)                      # 'Sarfaraz Khan (cricketer)' -> 'Sarfaraz Khan'
    return r.get('unique_name') if isinstance(r.get('unique_name'), str) else r['name']


D['display'] = D.apply(display_name, axis=1)
# country: the national side he has played most T20Is for; otherwise Wikidata's (which can be citizenship, e.g. 'United Kingdom')
_nat = PF[PF.competition == 'T20 International'].groupby(['player', 'team']).size().reset_index(name='n').sort_values('n').drop_duplicates('player', keep='last').set_index('player').team
D['country'] = [_nat.get(p, c) for p, c in zip(D.player_id, D.country)]
D = D.rename(columns={'item': 'wikidata'})                                      # 'item' clashes with a pandas method
D['slug'] = [f'{slug(n)}-{pid[:6]}' for n, pid in zip(D.display, D.player_id)]
URL = dict(zip(D.player_id, '/players/' + D.slug + '/'))
NAME = dict(zip(D.player_id, D.display))
DET = D.set_index('player_id')
team_slug = lambda comp, t: slug(t) + ('' if comp == 'T20 International' else '-' + slug(LEAGUE_SHORT.get(comp, comp)))
LEAGUE_SHORT = {'Indian Premier League': 'ipl', 'Big Bash League': 'bbl', 'Pakistan Super League': 'psl', 'Caribbean Premier League': 'cpl',
                'International League T20': 'ilt20', 'Major League Cricket': 'mlc', 'Bangladesh Premier League': 'bpl', 'Lanka Premier League': 'lpl',
                'Syed Mushtaq Ali Trophy': 'smat', 'Nepal Premier League': 'npl', 'T20 International (non-official)': 't20i-non-official'}
TURL = lambda comp, t: f'/teams/{team_slug(comp, t)}/'
LURL = lambda comp: f'/leagues/{slug(LEAGUE_SHORT.get(comp, comp))}/'
plink = lambda pid: f'<a href="{URL[pid]}">{E(NAME.get(pid, pid))}</a>' if pid in URL else E(pid)
tlink = lambda comp, t: f'<a href="{TURL(comp, t)}">{E(t)}</a>'
llink = lambda comp: f'<a href="{LURL(comp)}">{E(comp)}</a>'

print('aggregating ...', flush=True)
BAT_C = AG.batting_table(PF, ['player', 'competition']); BOWL_C = AG.bowling_table(PF, ['player', 'competition'])
BAT_ALL = AG.batting_table(PF, ['player']); BOWL_ALL = AG.bowling_table(PF, ['player'])
BAT_S = AG.batting_table(PF, ['player', 'competition', 'season']); BOWL_S = AG.bowling_table(PF, ['player', 'competition', 'season'])
APPS = PF.groupby('player').match_id.nunique()
PH, RECENT_FROM = AG.phases(M)
FEES = F[F.player_id.notna()].copy()
print('aggregated', flush=True)


# ------------------------------------------------------------------ player pages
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
            f'Last 24 months = since {RECENT_FROM}.</p></div>')


def player_page(pid, p):
    d = DET.loc[pid]; nm = d.display
    ba = BAT_ALL.loc[pid] if pid in BAT_ALL.index else None; bo = BOWL_ALL.loc[pid] if pid in BOWL_ALL.index else None
    age = ago(d.dob)
    photo = (f'<div><img src="{E(d.photo)}?width=240" alt="{E(nm)}" loading="lazy"><div class="credit">Photo: <a href="{E(d.photo.replace("Special:FilePath/", "File:"))}">Wikimedia Commons</a> (licence on the file page)</div></div>'
             if isinstance(d.photo, str) else f'<div class="ph">{E("".join(w[0] for w in nm.split()[:2]).upper())}</div>')
    facts = [('Born', (f'{E(d.dob)} (age {age})' if age is not None else '')), ('Country', E(d.country) if isinstance(d.country, str) else ''),
             ('Batting', E(d.batting) if isinstance(d.batting, str) else ''), ('Bowling', E(d.bowling) if isinstance(d.bowling, str) and d.bowling.lower() != 'none' else ''),
             ('Role', E(d.role) if isinstance(d.role, str) else ''), ('T20 career', f'{E(d.first_match)} to {E(d.last_match)}'),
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
            if isinstance(d.country, str) and 'afghan' in d.country.lower() else '')
    head = (f'<div class="card"><div class="hero">{photo}<div style="flex:1"><h1>{E(nm)}</h1><div class="sub">{E(d.country) if isinstance(d.country, str) else ""}'
            f'{" · " + E(d.role) if isinstance(d.role, str) else ""}</div><div class="facts">{facts_html}</div>'
            f'<p class="note" style="margin-top:10px">{" · ".join(links)}</p></div></div></div>{warn}<div class="card"><div class="kpis">{kpi_html}</div></div>')
    # career path
    path = ''.join(f'<div class="step"><div class="yr">{E(r["span"])}</div><div>{tlink(r["comp"], r["team"])} <div class="co">{llink(r["comp"])}</div></div>'
                   f'<div class="note">{r["m"]} match{"es" if r["m"] != 1 else ""}</div></div>' for r in career_path(p))
    path_html = f'<div class="card"><h2>Career path: every team</h2><div class="path">{path}</div></div>'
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
        rows.append([E(x.date), llink(x.competition), tlink(x.competition, x.team_c), tlink(x.competition, x.opp_c), E(bat), E(bowl), res])
    return '<div class="card"><h2>Latest matches</h2>' + table([('Date', False), ('Competition', False), ('For', False), ('Against', False), ('Batting', False), ('Bowling', False), ('Result', False)], rows) + '</div>'


def write_player(pid, p):
    head, path_html, fees = player_page(pid, p)
    body = head + '<div class="grid2"><div>' + path_html + '</div><div>' + (fees_block(fees) or '<div class="card"><h2>IPL fees</h2><p class="note">No IPL auction, retention or signing on record.</p></div>') + '</div></div>' \
        + comp_tables(pid) + phase_block(pid) + season_table(pid) + recent_block(p)
    d = DET.loc[pid]
    page(URL[pid].strip('/'), d.display, body, f'{d.display}: T20 career, every team, stats by league and season, IPL fees.')


# ------------------------------------------------------------------ team pages
import bisect
_TL = {k: (g.date.tolist(), g.team_c.tolist()) for k, g in PF.sort_values('date')[['player', 'competition', 'date', 'team_c']].groupby(['player', 'competition'])}


def next_club(pid, comp, after):
    """The team a player played for next in this competition, after a date (None if he did not play in it again)."""
    dates, teams = _TL.get((pid, comp), ([], []))
    k = bisect.bisect_right(dates, after)
    return teams[k] if k < len(teams) else None


def write_team(comp, team, t):
    """t = performances of this team in this competition."""
    seasons = sorted(t.season.unique(), key=lambda s: SEASON_ORDER.get((comp, s), ''))
    mt = t.drop_duplicates('match_id')
    rec = mt.groupby('season').agg(p=('match_id', 'size'), w=('won', lambda s: int((s == True).sum())), l=('won', lambda s: int((s == False).sum())))
    squads = t.groupby('season').player.agg(lambda s: set(s))
    apps = t.groupby(['season', 'player']).match_id.nunique()
    rows, moves = [], ''
    for k, s in enumerate(seasons):
        r = rec.loc[s]; rows.append([E(s), n0(r.p), n0(r.w), n0(r.l), n0(len(squads[s]))])
    for k in range(len(seasons) - 1, 0, -1):
        s, prev = seasons[k], seasons[k - 1]
        arr = sorted(squads[s] - squads[prev], key=lambda pid: -apps.get((s, pid), 0))
        dep = sorted(squads[prev] - squads[s], key=lambda pid: -apps.get((prev, pid), 0))
        cutoff = t[t.season == prev].date.max()
        dep_html = []
        for pid in dep:
            nxt = next_club(pid, comp, cutoff)                                    # his next team in this competition, if any
            dest = f' → {tlink(comp, nxt)}' if nxt and nxt != team else ('' if nxt else ' <span class="note">(no match in this competition since)</span>')
            dep_html.append(f'{plink(pid)}{dest}')
        moves += (f'<div class="card"><h2>{E(s)}: {len(arr)} in, {len(dep)} out</h2><div class="grid2">'
                  f'<div><b>Arrived</b><div class="list">{"".join(f"<div>{plink(pid)} <span class=note>{apps.get((s, pid), 0)} m</span></div>" for pid in arr) or "<p class=note>None</p>"}</div></div>'
                  f'<div><b>Left</b><div class="list">{"".join(f"<div>{x}</div>" for x in dep_html) or "<p class=note>None</p>"}</div></div></div></div>')
        if k < len(seasons) - 6: break                                            # last 6 seasons of moves; older ones get long
    last = seasons[-1]
    sq = sorted(squads[last], key=lambda pid: -apps.get((last, pid), 0))
    sq_rows = [[plink(pid), n0(apps.get((last, pid), 0)), E(DET.loc[pid].country) if pid in DET.index and isinstance(DET.loc[pid].country, str) else ''] for pid in sq]
    body = (f'<div class="card"><h1>{E(team)}</h1><div class="sub">{llink(comp)} · {len(seasons)} season{"s" if len(seasons) != 1 else ""} in the data · '
            f'{n0(len(mt))} matches</div></div><div class="grid2"><div class="card"><h2>Squad used in {E(last)}</h2>'
            + table([('Player', False), ('Matches', True), ('Country', False)], sq_rows) + '</div><div class="card"><h2>Season by season</h2>'
            + table([('Season', False), ('Played', True), ('Won', True), ('Lost', True), ('Players used', True)], rows[::-1]) + '</div></div>'
            + (f'<h2 style="margin:6px 0 10px">Arrivals and departures</h2><p class="note">Compared with the season before: players who played for {E(team)} in one season and not the other, from match line-ups.</p>' + moves if moves else ''))
    page(TURL(comp, team).strip('/'), f'{team} ({comp})', body, f'{team} in the {comp}: squads, results and player moves by season.')


# ------------------------------------------------------------------ league pages
def leaders(pf, n=5):
    b = pf[pf.batted].groupby('player').runs.sum().nlargest(n); w = pf.groupby('player').wickets.sum().nlargest(n)
    return ', '.join(f'{plink(p)} {v:,}' for p, v in b.items()), ', '.join(f'{plink(p)} {v}' for p, v in w.items() if v)


def write_league(comp, lp):
    seasons = sorted(lp.season.unique(), key=lambda s: SEASON_ORDER.get((comp, s), ''), reverse=True)
    lm = M[M.competition == comp]
    rows = []
    for s in seasons:
        sp = lp[lp.season == s]; sm = lm[lm.season == s]
        fin = sm[sm.stage.str.lower() == 'final']
        champ = tlink(comp, TEAMFIX(comp, fin.winner.iloc[0])) if len(fin) and isinstance(fin.winner.iloc[0], str) else ''
        top_b = sp[sp.batted].groupby('player').runs.sum(); top_w = sp.groupby('player').wickets.sum()
        rows.append([E(s), n0(len(sm)), champ, f'{plink(top_b.idxmax())} {top_b.max():,}' if len(top_b) else '', f'{plink(top_w.idxmax())} {top_w.max()}' if len(top_w) and top_w.max() else ''])
    teams = sorted(lp.team_c.unique())
    b, w = leaders(lp, 10)
    body = (f'<div class="card"><h1>{E(comp)}</h1><div class="sub">{n0(len(lm))} matches · {len(seasons)} seasons · {lp.player.nunique():,} players</div></div>'
            f'<div class="card"><h2>Teams</h2><div class="cols3 list">{"".join(f"<div>{tlink(comp, t_)}</div>" for t_ in teams)}</div></div>'
            f'<div class="card"><h2>All-time leaders</h2><p><b>Runs:</b> {b}</p><p><b>Wickets:</b> {w}</p></div>'
            f'<div class="card"><h2>Seasons</h2>' + table([('Season', False), ('Matches', True), ('Won the final', False), ('Most runs', False), ('Most wickets', False)], rows) + '</div>')
    page(LURL(comp).strip('/'), comp, body, f'{comp}: every season, team and leading player.')


def write_league_index():
    rows = [[llink(c), n0(n), E(M[M.competition == c].date.min()[:4]) + '-' + E(M[M.competition == c].date.max()[:4])] for c, n in COMP_N.items()]
    page('leagues', 'Leagues', '<div class="card"><h1>Leagues and competitions</h1><p class="sub">Men\'s T20: internationals and every league Cricsheet covers.</p>'
         + table([('Competition', False), ('Matches', True), ('Years', False)], rows) + '</div>', 'Every men\'s T20 competition on CricketMarkt.')


# ------------------------------------------------------------------ rankings, fees, about, home
def write_rankings():
    rec = PF[PF.date >= RECENT_FROM]
    rb = AG.batting_table(rec, ['player']); rw = AG.bowling_table(rec, ['player'])
    def tab(df, cols, n=25):
        return table([(c, k > 0) for k, (c, _) in enumerate(cols)], [[f(pid, r) for _, f in cols] for pid, r in df.head(n).iterrows()])
    parts = [('Most runs, career', BAT_ALL.sort_values('runs', ascending=False), [('Player', lambda p, r: plink(p)), ('Runs', lambda p, r: n0(r.runs)), ('SR', lambda p, r: n1(r.sr)), ('Avg', lambda p, r: n1(r.avg))]),
             ('Most wickets, career', BOWL_ALL.sort_values('wkts', ascending=False), [('Player', lambda p, r: plink(p)), ('Wkts', lambda p, r: n0(r.wkts)), ('Econ', lambda p, r: n2(r.econ)), ('Avg', lambda p, r: n1(r.avg))]),
             (f'Fastest scorers, last 24 months (500+ balls)', rb[rb.balls >= 500].sort_values('sr', ascending=False), [('Player', lambda p, r: plink(p)), ('SR', lambda p, r: n1(r.sr)), ('Runs', lambda p, r: n0(r.runs)), ('Balls', lambda p, r: n0(r.balls))]),
             (f'Most economical, last 24 months (300+ balls)', rw[rw.balls >= 300].sort_values('econ'), [('Player', lambda p, r: plink(p)), ('Econ', lambda p, r: n2(r.econ)), ('Wkts', lambda p, r: n0(r.wkts)), ('Overs', lambda p, r: E(r.overs))]),
             ('Most runs, last 24 months', rb.sort_values('runs', ascending=False), [('Player', lambda p, r: plink(p)), ('Runs', lambda p, r: n0(r.runs)), ('SR', lambda p, r: n1(r.sr))]),
             ('Most wickets, last 24 months', rw.sort_values('wkts', ascending=False), [('Player', lambda p, r: plink(p)), ('Wkts', lambda p, r: n0(r.wkts)), ('Econ', lambda p, r: n2(r.econ))])]
    body = '<div class="card"><h1>Rankings</h1><p class="sub">Men\'s T20, all competitions together. Last 24 months = since ' + E(RECENT_FROM) + '.</p></div><div class="grid2">' \
        + ''.join(f'<div class="card"><h2>{E(t)}</h2>{tab(df, cols)}</div>' for t, df, cols in parts) + '</div>'
    page('rankings', 'Rankings', body, 'T20 leaders: most runs and wickets, fastest scorers and most economical bowlers.')


def write_fees():
    f = F[F.price_cr.notna() & F.status.isin(['sold', 'retained'])].sort_values(['year', 'price_cr'], ascending=[False, False])
    parts = []
    for y, g in f.groupby('year', sort=False):
        rows = [[plink(r.player_id) if isinstance(r.player_id, str) else E(r.name), E(STATUS.get(r.status)), tlink('Indian Premier League', r.team), money(r.price_cr)] for r in g.head(15).itertuples()]
        parts.append(f'<div class="card"><h2>{int(y)}: highest fees</h2>' + table([('Player', False), ('Move', False), ('Team', False), ('Fee', True)], rows) + '</div>')
    page('fees', 'IPL fees', '<div class="card"><h1>IPL fees</h1><p class="sub">Highest auction prices and retention salaries each season, from Wikipedia\'s IPL personnel pages (2014 onwards in rupees).</p></div><div class="grid2">' + ''.join(parts) + '</div>',
         'The highest IPL auction prices and retention salaries every season.')


def write_about():
    body = f'''<div class="card"><h1>About the data</h1>
<p>CricketMarkt covers <b>men's T20 cricket</b>: T20 internationals and every men's T20 league and domestic competition in Cricsheet's data,
{len(M):,} matches and {len(D):,} players. It updates every day.</p>
<h2>Sources</h2><ul>
<li><b>Matches, ball by ball:</b> <a href="https://cricsheet.org">Cricsheet</a>, under the Open Data Commons Attribution License.</li>
<li><b>Player facts</b> (date of birth, country, batting and bowling style): <a href="https://www.wikidata.org">Wikidata</a> (CC0) and the infoboxes of
<a href="https://en.wikipedia.org">Wikipedia</a> (CC BY-SA), matched by ESPNcricinfo id.</li>
<li><b>IPL fees:</b> Wikipedia's "List of YEAR Indian Premier League personnel changes" pages. Each fee links to the page revision it came from.</li>
<li><b>Photos:</b> Wikimedia Commons; each photo links to its file page with its author and licence.</li></ul>
<h2>Known gaps</h2><ul>
<li><b>Afghanistan:</b> Cricsheet withholds every match involving Afghanistan, so those matches are missing, including other teams' games against them.</li>
<li><b>IPL fees:</b> the 2008 auction is not covered; 2009-2013 prices are in US dollars, as the auctions were; retentions are listed only for some years.
Where another public source gives a different figure, the fee is marked <span class="tag w">disputed</span>.</li>
<li>Fees from other leagues are not included yet.</li>
<li>Batting and bowling style, date of birth and photos only appear where Wikidata or Wikipedia has them.</li></ul>
<h2>Definitions</h2><p class="note">Balls faced exclude wides. Runs conceded = runs off the bat + wides + no-balls. Bowlers are not credited with run outs.
Super overs are not counted. Phases: powerplay overs 1-6, middle 7-15, death 16-20; in The Hundred, the first 25 balls (its powerplay), the middle 50 and the last 25.</p></div>'''
    page('about', 'About the data', body, 'Where CricketMarkt\'s data comes from, and what is missing.')


def write_home():
    top = BAT_ALL.join(APPS.rename('m')).sort_values('runs', ascending=False).head(8)
    latest = M.sort_values('date', ascending=False).head(8)
    fees = F[F.price_cr.notna() & (F.status == 'sold')].sort_values(['year', 'price_cr'], ascending=[False, False]).head(8)
    body = (f'<div class="card"><h1>Every T20 cricketer, every team, every fee</h1><p class="sub">{len(D):,} players · {len(M):,} matches · '
            f'{M.competition.nunique()} competitions · updated daily</p><div class="search big-search"><input type="search" placeholder="Try Mitchell Starc, Rashid Khan, Mumbai Indians..." aria-label="Search"></div></div>'
            '<div class="grid2"><div class="card"><h2>Latest matches</h2>'
            + table([('Date', False), ('Competition', False), ('Match', False)], [[E(r.date), llink(r.competition), f'{tlink(r.competition, TEAMFIX(r.competition, r.team1))} v {tlink(r.competition, TEAMFIX(r.competition, r.team2))}'] for r in latest.itertuples()])
            + '</div><div class="card"><h2>Biggest buys, latest IPL auction</h2>'
            + table([('Player', False), ('Team', False), ('Fee', True)], [[plink(r.player_id) if isinstance(r.player_id, str) else E(r.name), tlink('Indian Premier League', r.team), money(r.price_cr)] for r in fees.itertuples()])
            + '</div></div><div class="grid2"><div class="card"><h2>Leagues</h2><div class="list">'
            + ''.join(f'<div>{llink(c)} <span class="note">{n:,} matches</span></div>' for c, n in COMP_N.head(14).items())
            + '<div><a href="/leagues/">All competitions →</a></div></div></div><div class="card"><h2>Most T20 runs</h2>'
            + table([('Player', False), ('Matches', True), ('Runs', True), ('SR', True)], [[plink(p), n0(r.m), n0(r.runs), n1(r.sr)] for p, r in top.iterrows()])
            + '<p><a href="/rankings/">All rankings →</a></p></div></div>')
    page('', 'Every T20 cricketer, every team, every fee', body, 'CricketMarkt: T20 cricketers, their teams, stats and IPL fees.')


def write_players():
    """The Players tab: /players.json (one compact row per player) and the page that filters and sorts it in the browser."""
    last = PF.sort_values('date').groupby('player').tail(1).set_index('player')
    comps = PF.groupby('player').competition.agg(lambda s: '|'.join(sorted(set(s))))
    fee = F[F.player_id.notna() & F.price_cr.notna() & F.status.isin(['sold', 'retained'])].sort_values('year').groupby('player_id').tail(1).set_index('player_id')
    rows = []
    for r in D.itertuples():
        pid = r.player_id
        if pid not in last.index: continue
        b = BAT_ALL.loc[pid] if pid in BAT_ALL.index else None; w = BOWL_ALL.loc[pid] if pid in BOWL_ALL.index else None
        lt = last.loc[pid]
        rnd = lambda v, k: None if v is None or pd.isna(v) else round(float(v), k)
        rows.append([r.display, URL[pid], r.country if isinstance(r.country, str) else '', int(APPS.get(pid, 0)),
                     int(b.runs) if b is not None else 0, rnd(b.sr, 1) if b is not None else None,
                     int(w.wkts) if w is not None else 0, rnd(w.econ, 2) if w is not None else None, lt.date, lt.team_c,
                     LEAGUE_SHORT.get(lt.competition, lt.competition).upper() if lt.competition in LEAGUE_SHORT else lt.competition,
                     comps.get(pid, ''), rnd(fee.price_cr[pid], 2) if pid in fee.index else None, int(fee.year[pid]) if pid in fee.index else None])
    (OUT / 'players.json').write_text(json.dumps(rows, separators=(',', ':'), ensure_ascii=False))
    body = '''<div class="card"><h1>Players</h1><p class="sub">Every men's T20 player in the data. Filter, then click a column to sort.</p>
<div class="filters"><input id="pq" type="search" placeholder="Name"><select id="pc"><option value="">All countries</option></select>
<select id="pl"><option value="">All competitions</option></select>
<select id="pa"><option value="">Any time</option><option value="365">Played in the last 12 months</option><option value="730">Last 2 years</option></select>
<select id="pm"><option value="0">Any number of matches</option><option value="10">10+ matches</option><option value="50">50+ matches</option><option value="100">100+ matches</option></select></div>
<p class="note" id="pn">Loading...</p><div class="scroll"><table id="pt"></table></div>
<p><button id="pp">← Previous</button> <button id="px">Next →</button></p></div><script src="/players.js" defer></script>'''
    page('players', 'Players', body, 'Every men\'s T20 player: filter by country, competition and recent form, and sort by runs, wickets and IPL fee.')


def write_search(team_keys):
    idx = []
    for r in D.itertuples():
        alt = ' '.join(x for x in (r.name, r.unique_name, r.title if isinstance(r.title, str) else '') if isinstance(x, str))
        idx.append([r.display, URL[r.player_id], r.country if isinstance(r.country, str) else '', alt])
    for comp, team in team_keys: idx.append([team, TURL(comp, team), LEAGUE_SHORT.get(comp, comp).upper() if comp in LEAGUE_SHORT else comp, comp])
    for c in COMP_N.index: idx.append([c, LURL(c), 'competition', LEAGUE_SHORT.get(c, '')])
    (OUT / 'search.json').write_text(json.dumps(idx, separators=(',', ':')))


# ------------------------------------------------------------------ main
if __name__ == '__main__':
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    for f in ('style.css', 'search.js', 'players.js'): shutil.copy(SITE / f, OUT / f)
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
    write_league_index(); write_players(); write_rankings(); write_fees(); write_about(); write_home(); write_search(team_keys)
    (OUT / '404.html').write_text((OUT / 'about' / 'index.html').read_text().replace('<h1>About the data</h1>', '<h1>Page not found</h1><p>Try the search box above.</p><h2>About the data</h2>', 1))
    n = sum(1 for _ in OUT.rglob('index.html'))
    print(f'built {n:,} pages into {OUT}')
