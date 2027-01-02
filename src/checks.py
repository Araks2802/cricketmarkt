"""Stage 1 checks. Run: python src/checks.py | tee data/checks.txt
Every check prints PASS or FAIL with the numbers behind it, so a daily update that breaks something is easy to spot."""
import sys
from pathlib import Path
import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).parent))
from paths import ROOT, CLEAN as C, WOMEN
fails = []


def check(name, ok, detail=''):
    print(('PASS  ' if ok else 'FAIL  ') + name + (f'   [{detail}]' if detail else ''))
    if not ok: fails.append(name)


M = pd.read_parquet(C / 'matches.parquet'); PF = pd.read_parquet(C / 'performances.parquet'); B = pd.read_parquet(C / 'balls.parquet')

# 1. match counts per competition against the counts on cricsheet.org/downloads (men, read 28 Dec 2026)
PUBLISHED = {'Indian Premier League': 1243, 'Big Bash League': 670, 'Pakistan Super League': 357, 'Caribbean Premier League': 445,
             'SA20': 130, 'International League T20': 168, 'Major League Cricket': 109, 'Bangladesh Premier League': 469,
             'Lanka Premier League': 143, 'Syed Mushtaq Ali Trophy': 828, 'Nepal Premier League': 94, 'Mzansi Super League': 56,
             'T20 Blast': 1570, 'CSA T20 Challenge': 314, 'Super Smash': 270, 'The Hundred': 201, 'T20 International': 3697}
cnt = M.competition.value_counts()
print('=== match counts against Cricsheet\'s published counts ===')
for comp, n in ({} if WOMEN else PUBLISHED).items():                       # women: counts are listed in data/checks_women.txt, checked by eye for now
    have = int(cnt.get(comp, 0))
    # at least the count published on 28 Dec 2026: new matches since then are fine, losing matches is not
    check(f'{comp}: {have} matches', have >= n, f'published {n} on 28-12-2026')
print('\nlargest competitions in the data:'); print(cnt.head(25).to_string())
print('\nby match type and team type:'); print(M.groupby(['match_type', 'team_type']).size().to_string())

# 2. internal consistency
print('\n=== consistency ===')
check('no duplicate match ids', not M.match_id.duplicated().any(), f'{len(M)} matches')
check('one row per player per match', not PF.duplicated(['match_id', 'player']).any(), f'{len(PF):,} rows')
inn = B.groupby(['match_id', 'innings']).runs_total.sum()
pfr = PF.groupby('match_id').runs.sum(); br = B.groupby('match_id').runs_bat.sum()
check('batting runs in performances = batter runs in balls, every match', (pfr.reindex(br.index).fillna(0) == br).all())
bw = PF.groupby('match_id').wickets.sum(); bb = B[B.out_player.notna() & ~B.out_kind.isin(['run out', 'retired hurt', 'retired out', 'retired not out', 'obstructing the field', 'timed out', 'handled the ball'])].groupby('match_id').size()
check('bowler wickets in performances = bowler dismissals in balls', (bw.reindex(bb.index).fillna(0) == bb).all())
check('every batter and bowler in the balls is in a team XI', B.batter.isin(PF.player).all() and B.bowler.isin(PF.player).all())
nx = PF.groupby(['match_id', 'team']).size()
check('teams have 11 to 13 players listed (substitutes, concussion and impact players)', nx.between(11, 13).mean() > 0.995, f'{(~nx.between(11, 13)).sum()} team-matches outside 11-13: {nx[~nx.between(11, 13)].value_counts().to_dict()}')
check('winner is one of the two teams', M[M.winner.notna()].apply(lambda r: r.winner in (r.team1, r.team2), axis=1).all())
# a club split over two names inside one season (Cricsheet called Warwickshire 'Birmingham Bears' in two 2026 Blast matches): a team with
# 1-2 matches in a season where the others have 8 or more, unless src/matching.py already merges the two names
from matching import team_name
lg = M[~M.competition.str.startswith('T20 International')]
tm = pd.concat([lg[['competition', 'season', 'team1']].rename(columns={'team1': 't'}), lg[['competition', 'season', 'team2']].rename(columns={'team2': 't'})])
tm['t'] = [team_name(c, x) for c, x in zip(tm.competition, tm.t)]
cnt = tm.groupby(['competition', 'season', 't']).size()
odd = [f'{c} {s}: {t}' for (c, s, t), n in cnt.items() if n <= 2 and cnt.loc[(c, s)].median() >= 8]
check('no club appears under a second name in a season', not odd, '; '.join(odd))
print('\nresults:', M.result.value_counts().to_dict())
print('players with an ESPNcricinfo id:', f"{PF.player.nunique():,} players,", 'checked in players.csv below')
pl = pd.read_csv(C / 'players.csv', dtype=str)
check('every player is in the Cricsheet register', pl.name.notna().all(), f'{pl.name.isna().sum()} not found')
print(f"   with an ESPNcricinfo id: {pl.key_cricinfo.notna().mean():.1%} of {len(pl):,}")
# 3. player details coverage (Wikidata, Wikipedia): all players, and active players in the main leagues
MAIN = ['T20 International', 'Indian Premier League', 'Big Bash League', 'Pakistan Super League', 'Caribbean Premier League', 'SA20',
        'International League T20', 'Major League Cricket', 'The Hundred', 'T20 Blast', 'Bangladesh Premier League', 'Lanka Premier League']
if (C / 'player_details.csv').exists():
    D = pd.read_csv(C / 'player_details.csv', dtype=str)
    act = PF[(PF.date >= '2024-01-01') & PF.competition.isin(MAIN)].groupby('player').match_id.nunique()
    act = set(act[act >= 5].index)
    print('\n=== player details coverage ===')
    for lab, d in (('all players', D), (f'active in the main leagues since 2024 (5+ matches): {len(act):,}', D[D.player_id.isin(act)])):
        cov = {c: d[c].notna().mean() for c in ('dob', 'country', 'title', 'batting', 'bowling', 'photo') if c in d}
        print(f'  {lab}: ' + ', '.join(f'{c} {v:.0%}' for c, v in cov.items()))
    check('details file has one row per player', not D.player_id.duplicated().any() and len(D) == len(pl), f'{len(D):,} rows')

# 4. IPL fees: how many auction rows found their player
if (C / 'ipl_fees.csv').exists():
    F = pd.read_csv(C / 'ipl_fees.csv')
    paid = F[F.status.isin(['sold', 'retained', 'traded', 'rtm', 'replacement', 'drafted'])]
    rate = paid.player_id.notna().mean()
    print('\n=== IPL fees ===')
    print(f'  {len(F):,} auction rows; players bought, retained or traded matched to Cricsheet: {rate:.1%} of {len(paid):,}')
    check('at least 85% of bought, retained or traded players matched', rate >= 0.85, f'{rate:.1%}')
    check('every matched fee points to a real player', F.player_id.dropna().isin(pl.player_id).all())
    # every auction table row against the page's own cited sentences about the big buys (Wikipedia tables have been wrong before)
    sys.path.insert(0, str(ROOT / 'src')); import fees_wiki as FW
    bad = []
    for txt_f in sorted((ROOT / 'data' / 'cache' / 'wiki_fees').glob('*.txt')):
        for who, team, cr in FW.prose_claims(txt_f.read_text()):
            row = F[(F.year == int(txt_f.stem)) & (F.status == 'sold') & (F.wiki_page.fillna('') == who) | (F.year == int(txt_f.stem)) & (F.status == 'sold') & (F.name == who)]
            if not len(row) or abs(row.price_cr.iloc[0] - cr) > 0.001 or row.team.iloc[0] != team: bad.append(f'{txt_f.stem} {who}')
    check("big buys named in the page text match the fees table", not bad, ', '.join(bad))

print('\nFAILED CHECKS:', fails if fails else 'none')
