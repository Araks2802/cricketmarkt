"""Stage 1, step 4 (replaces fees.py): IPL fees, retentions, drafts and replacement signings from Wikipedia's
'List of YEAR Indian Premier League personnel changes' pages (2009-2026), joined to Cricsheet players.

  python src/wiki_fees_fetch.py     # download the pages (cached in data/cache/wiki_fees/)
  python src/fees_wiki.py           # -> data/clean/ipl_fees.csv, data/clean/ipl_fees_unmatched.csv, data/clean/ipl_fees_report.txt

Prices: 2009-2013 auctions were in US dollars (kept as USD); from 2014 in rupees, stored in crore (1 crore = 100 lakh).
A row is kept only if its team is a known IPL franchise and, where a price column exists, the price can be read: anything
else is counted in the report, never guessed.
Matching to Cricsheet, in this order:
  1. the Wikipedia page the name links to (following redirects) = the player's Wikipedia page from Wikidata (exact);
  2. else the same strict name rules as before: exact known name, or initials within that team's IPL squad that season.
Credit: Wikipedia (CC BY-SA), one page per season; facts only.
"""
import json, re, sys, time
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from wiki_tables import tables, plain
from matching import norm, squad_match, FRANCHISE

ROOT = Path(__file__).resolve().parents[1]; C = ROOT / 'data' / 'clean'; CACHE = ROOT / 'data' / 'cache'
TEAMS = ['Chennai Super Kings', 'Mumbai Indians', 'Kolkata Knight Riders', 'Royal Challengers Bengaluru', 'Delhi Capitals', 'Punjab Kings',
         'Rajasthan Royals', 'Sunrisers Hyderabad', 'Deccan Chargers', 'Gujarat Titans', 'Lucknow Super Giants', 'Pune Warriors',
         'Kochi Tuskers Kerala', 'Gujarat Lions', 'Rising Pune Supergiant']
TEAM_ALIAS = {'royal challengers bangalore': 'Royal Challengers Bengaluru', 'delhi daredevils': 'Delhi Capitals', 'kings xi punjab': 'Punjab Kings',
              'pune warriors india': 'Pune Warriors', 'rising pune supergiants': 'Rising Pune Supergiant', 'kochi tuskers': 'Kochi Tuskers Kerala'}
KIND = [('sold players', 'sold'), ('retained players', 'retained'), ('player retention', 'retained'), ('re-signings', 'retained'),
        ('draft', 'drafted'), ('replacement signings', 'replacement'), ('pre-auction signings', 'signed'), ('post auction signings', 'signed'),
        ('signings', 'signed')]


def team_name(s):
    t = plain(s).lower()
    t = re.sub(r'^[^a-z]+', '', t)
    for k, v in TEAM_ALIAS.items():
        if k in t: return v
    for v in TEAMS:
        if v.lower() in t: return v
    return None


def link_target(cell):
    """The Wikipedia page a name cell links to: [[Page|shown]] -> Page; {{sortname|First|Last|Page|dab=x}} -> Page or 'First Last (x)'."""
    m = re.search(r'\{\{\s*sortname\s*\|([^}]*)\}\}', cell, flags=re.I)
    if m:
        parts = [p.strip() for p in m.group(1).split('|')]
        pos = [p for p in parts if '=' not in p]; kw = dict(p.split('=', 1) for p in parts if '=' in p)
        if kw.get('nolink'): return None
        if len(pos) >= 3 and pos[2]: return pos[2]
        base = ' '.join(pos[:2]).strip()
        return f"{base} ({kw['dab'].strip()})" if kw.get('dab') else base
    m = re.search(r'\[\[([^|\]#]+)', cell)
    return m.group(1).strip() if m else None


def price(cell, header):
    """(amount, currency) from a price cell: USD as dollars, rupees in crore. Header units: lakh/lac, crore, USD."""
    conv = re.search(r'\{\{\s*INRConvert\s*\|\s*([\d.,]+)\s*\|\s*([a-z]+)', cell or '', flags=re.I)   # {{INRConvert|15|c}} = 15 crore
    if conv:
        v = float(conv.group(1).replace(',', '')); u = conv.group(2).lower()
        if u.startswith('c'): return v, 'INR'
        if u.startswith('l'): return v / 100, 'INR'
        if u.startswith('m'): return v / 10, 'INR'                   # million rupees: 10 million = 1 crore
    t = plain(cell).replace(',', '').lower(); h = plain(header).lower()
    num = re.search(r'(\d+(?:\.\d+)?)', t)
    if not num: return None, None
    v = float(num.group(1))
    if '$' in t or 'usd' in h or '$' in h: return v * (1_000_000 if re.search(r'\d\s*(m|million)\b', t) else 1), 'USD'
    if 'crore' in t or re.search(r'\bcr\b', t): return v, 'INR'
    if 'lakh' in t or 'lac' in t: return v / 100, 'INR'
    if 'crore' in h: return v, 'INR'
    if 'lakh' in h or 'lac' in h: return v / 100, 'INR'
    return None, None


def pick(headers, year):
    """Column numbers for name, team, price and base price (None if the table has no such column)."""
    H = [plain(h).lower() for h in headers]
    name = next((k for k, h in enumerate(H) if re.search(r'\b(name|player)\b', h) and not re.search(r'replace|replaced|staff', h)), None)
    teams = [k for k, h in enumerate(H) if re.search(r'team|franchise', h) and not re.search(r'team\(s\)|previous|replace', h)]
    yr = [k for k in teams if str(year) in H[k]]
    team = yr[0] if yr else next((k for k in teams if not re.search(r'20\d\d', H[k])), None)
    pr = next((k for k, h in enumerate(H) if re.search(r'auctioned|winning|sold price|salary|price|fee', h)
               and not re.search(r'base|reserve|replacement|deduction|cap|purse', h)), None)
    base = next((k for k, h in enumerate(H) if re.search(r'base|reserve', h)), None)
    return name, team, pr, base


def parse_year(year, text):
    rows, skipped = [], {}
    def skip(why): skipped[why] = skipped.get(why, 0) + 1
    for t in tables(text):
        sec = t['section'].lower()
        kind = next((v for k, v in KIND if k in sec), None)
        if not kind or not t['headers']: continue
        name, team_col, pr, base = pick(t['headers'], year)
        if name is None: continue                                   # summaries, set lists and the like
        group = team_name(t['caption']) if t['caption'] else None
        width = len(t['headers'])
        for r in t['rows']:
            if len(r) == 1 and r[0][0]:                              # '! colspan=3 | Chennai Super Kings': the team for the rows below
                group = team_name(r[0][1]) or group; continue
            cells = [c[1] for c in r]
            if len(cells) < width:                                   # a cell shared with the row above (rowspan): cannot be placed safely
                skip('short row (shared cell)'); continue
            raw_name = cells[name]
            if not plain(raw_name): continue
            team = team_name(cells[team_col]) if team_col is not None else group
            unsold_team = team_col is not None and re.search(r'unsold|^\s*[-–—]?\s*$', plain(cells[team_col]).lower())
            if not team and not unsold_team: skip('team not recognised'); continue
            amount = cur = base_amt = None
            status = kind
            if pr is not None:
                amount, cur = price(cells[pr], t['headers'][pr])
                if amount is None:
                    if kind == 'sold' and re.search(r'unsold|^\s*[-–—]?\s*$|n/?a', plain(cells[pr]).lower()):
                        status = 'unsold'                            # listed in the auction sheet, no bid
                    else:
                        skip('price not readable'); continue
            if base is not None: base_amt, _ = price(cells[base], t['headers'][base])
            if unsold_team and kind == 'sold': status = 'unsold'
            rows.append(dict(year=year, status=status, name=plain(raw_name), wiki_link=link_target(raw_name), team=team,
                             price=amount, currency=cur, base_price=base_amt, section=t['section']))
    return rows, skipped


def resolve_redirects(titles):
    """Wikipedia page each title ends up at (redirects followed), cached in data/cache/wiki_redirects.json."""
    from enrich import get_json
    f = CACHE / 'wiki_redirects.json'
    known = json.loads(f.read_text()) if f.exists() else {}
    todo = sorted({t for t in titles if t and t not in known})
    for k in range(0, len(todo), 50):
        chunk = todo[k:k + 50]
        try:
            r = get_json('https://en.wikipedia.org/w/api.php', {'action': 'query', 'titles': '|'.join(chunk), 'redirects': 1, 'format': 'json', 'formatversion': 2})
        except Exception as e:
            print(f'  redirects paused ({e}); the rest next run'); break
        q = r['query']; step = {}
        for x in q.get('normalized', []) + q.get('redirects', []): step[x['from']] = x['to']
        for t in chunk:
            end = t
            for _ in range(4): end = step.get(end, end)
            missing = any(p.get('missing') and p['title'] == end for p in q['pages'])
            known[t] = None if missing else end
        f.write_text(json.dumps(known)); time.sleep(2)
    return known


# the page's own sentences about the biggest buys ("... [[Siddharth Joon]] ... was bought by [[Lucknow Super Giants]] for {{INRConvert|19.75|c}}"),
# each cited to ESPNcricinfo. A table row that disagrees with one of these is wrong somewhere: the sentence wins and the fee is marked disputed.
PROSE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\][^\[\]{}]{0,160}?bought by \[\[([^\]|]+)(?:\|[^\]]*)?\]\][^\[\]{}]{0,20}?for \{\{INRConvert\|([\d.]+)\|c")


def prose_claims(text):
    return [(p.strip(), t.strip(), float(v)) for p, t, v in PROSE.findall(text)]


# a row whose team is a link to one team shown as another ("[[Sunrisers Hyderabad|Mumbai Indians]]") has been tampered with or
# mistyped: we cannot tell which is right, so the fee is kept but marked disputed
PIPED = re.compile(r"sortname\|([^|}]+)\|([^|}]+)\}\}[^\n]*\n\|[^\n]*?\[\[([^\]|]+)\|([^\]]+)\]\]")


def apply_prose(rows, text, year, report):
    teams = set(TEAMS) | set(FRANCHISE)
    piped = {f'{a.strip()} {b.strip()}' for a, b, t1, t2 in PIPED.findall(text) if t1 in teams and t2 in teams and t1 != t2}
    for r in rows:
        if r['name'] in piped:
            r['prose_fix'] = True
            report.append(f'  {year} {r["name"]}: the table links one team but shows another: kept as shown ({r.get("team")}), marked disputed')
    claims = {p: (t, v) for p, t, v in prose_claims(text)}
    for r in rows:
        c = claims.get(r.get('wiki_link')) if r['status'] == 'sold' else None
        if not c: continue
        team, cr = c
        if r.get('currency') == 'INR' and abs((r.get('price') or 0) - cr) < 0.001 and r.get('team') == team: continue
        report.append(f'  {year} {r["name"]}: table says {r.get("team")} {r.get("price")} cr, the page text says {team} {cr} cr (cited): using the text, marked disputed')
        r.update(team=team, price=cr, currency='INR', prose_fix=True)
    return rows


def main():
    rows, report = [], []
    for f in sorted((CACHE / 'wiki_fees').glob('*.txt')):
        meta = json.loads((CACHE / 'wiki_fees' / f'{f.stem}.json').read_text())
        txt = f.read_text(); r, sk = parse_year(int(f.stem), txt)
        r = apply_prose(r, txt, int(f.stem), report)
        for x in r: x['source'] = f"https://en.wikipedia.org/w/index.php?title={meta['title'].replace(' ', '_')}&oldid={meta['revid']}"
        rows += r; report.append(f'{f.stem}: {len(r)} rows ' + str(pd.DataFrame(r).groupby("status").size().to_dict() if r else {}) + (f' skipped {sk}' if sk else ''))
    F = pd.DataFrame(rows)
    D = pd.read_csv(C / 'player_details.csv', dtype=str)
    by_title = D.dropna(subset=['title']).drop_duplicates('title').set_index('title').player_id.to_dict()
    red = resolve_redirects(F.wiki_link.dropna().unique())
    F['wiki_page'] = F.wiki_link.map(lambda t: red.get(t, t) if isinstance(t, str) else None)
    F['player_id'] = F.wiki_page.map(by_title); F['match'] = F.player_id.notna().map({True: 'Wikipedia page', False: None})
    # fallback for names whose page is not linked to a Cricsheet player: the strict name rules (exact names, then initials in the squad)
    names = pd.read_csv(ROOT / 'data' / 'raw' / 'register' / 'names.csv', dtype=str)
    keys = pd.concat([D[['player_id', 'name']], D[['player_id', 'unique_name']].rename(columns={'unique_name': 'name'}),
                      D[['player_id', 'title']].rename(columns={'title': 'name'}), names.rename(columns={'identifier': 'player_id'})[['player_id', 'name']]]).dropna()
    keys['key'] = keys.name.map(norm); key_ids = keys.groupby('key').player_id.agg(lambda s: sorted(set(s))).to_dict()
    PF = pd.read_parquet(C / 'performances.parquet', columns=['player', 'competition', 'date', 'team'])
    ipl = PF[PF.competition == 'Indian Premier League'].assign(team=lambda d: d.team.replace(FRANCHISE), yr=lambda d: d.date.str[:4].astype(int))   # IPL is played inside one year; Cricsheet labels some seasons '2009-10'
    played = set(zip(ipl.player, ipl.team, ipl.yr)); squads = ipl.groupby(['team', 'yr']).player.agg(set).to_dict()
    cs_name = D.set_index('player_id').name.to_dict()
    for k in F.index[F.player_id.isna()]:
        r = F.loc[k]; cand = key_ids.get(norm(r['name']), []); how = 'name'
        if len(cand) > 1:
            fit = [c for c in cand if (c, r.team, r.year) in played or (c, r.team, r.year + 1) in played]
            cand, how = (fit, 'name + played for the team') if len(fit) == 1 else ([], None)
        if not cand and isinstance(r.team, str):
            hit = squad_match(r['name'], squads.get((r.team, r.year), set()) | squads.get((r.team, r.year + 1), set()), cs_name)
            cand, how = ([hit], 'initials within the team squad') if hit else ([], None)
        if len(cand) == 1: F.loc[k, ['player_id', 'match']] = [cand[0], how]
    F['match'] = F.match.fillna('no match')
    F['price_cr'] = F.price.where(F.currency == 'INR'); F['price_usd'] = F.price.where(F.currency == 'USD')
    F['base_cr'] = F.base_price.where(F.currency == 'INR'); F['base_usd'] = F.base_price.where(F.currency == 'USD')
    F['prose_fix'] = F.get('prose_fix', pd.Series(False, index=F.index)).fillna(False).astype(bool)
    out = F[['year', 'status', 'name', 'team', 'price_cr', 'price_usd', 'base_cr', 'base_usd', 'player_id', 'match', 'wiki_page', 'source', 'prose_fix']]
    out = out.drop_duplicates(['year', 'status', 'name', 'team'])
    disp = ROOT / 'data' / 'checked' / 'fees_disputed.csv'          # rows where another public source gives a different figure
    flag = set(map(tuple, pd.read_csv(disp)[['year', 'status', 'player_id']].astype(str).values)) if disp.exists() else set()
    out['disputed'] = [(str(y), s_, str(p_)) in flag or pf for y, s_, p_, pf in zip(out.year, out.status, out.player_id, out.prose_fix)]
    out = out.drop(columns=['prose_fix'])
    out.to_csv(C / 'ipl_fees.csv', index=False)
    out[out.player_id.isna()].to_csv(C / 'ipl_fees_unmatched.csv', index=False)
    rate = out.player_id.notna().mean()
    report += ['', out.match.value_counts().to_string(), f'matched {rate:.1%} of {len(out)} rows (sold, retained, drafted, signed, replacement)',
               'unmatched by status: ' + str(out[out.player_id.isna()].status.value_counts().to_dict())]
    (C / 'ipl_fees_report.txt').write_text('\n'.join(report) + '\n')
    print('\n'.join(report))


if __name__ == '__main__':
    main()
