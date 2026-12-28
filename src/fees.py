"""Stage 1, step 4: IPL auction fees, retentions and trades (2008-2026), joined to Cricsheet players.

  python src/fees.py   -> data/clean/ipl_fees.csv, data/clean/ipl_fees_unmatched.csv

Source: auction_history.csv from the IPL Auction Watch project (Cricbuzz auction pages, 2008-2026). Fees are public facts;
the file is copied in, so this project does not depend on that folder. 2008-2017 hold only about 20 players a year.
Matching, strict on purpose (a loose match once gave Arshdeep Singh's numbers to three other Singhs):
  1. the auction name, normalised (accents, case, spaces and punctuation removed), must equal one of a player's known names:
     Cricsheet name and unique name, Cricsheet name variants (names.csv), their Wikipedia page title, or the full name in ids.csv;
  2. if two or more players share that name, the one who played an IPL match for the buying team that season (or the next,
     for an auction held before the season) wins; if that still leaves a tie, the row is left unmatched for a manual check.
"""
import re, shutil, unicodedata
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; C = ROOT / 'data' / 'clean'; RAW = ROOT / 'data' / 'raw'
SRC = ROOT.parent / 'IPL Auction Watch 2027' / 'data' / 'clean'
TEAM = {58: 'Chennai Super Kings', 59: 'Royal Challengers Bengaluru', 61: 'Delhi Capitals', 62: 'Mumbai Indians', 63: 'Kolkata Knight Riders',
        64: 'Rajasthan Royals', 65: 'Punjab Kings', 255: 'Sunrisers Hyderabad', 966: 'Lucknow Super Giants', 971: 'Gujarat Titans',
        60: 'Deccan Chargers', 183: 'Pune Warriors', 184: 'Kochi Tuskers Kerala', 345: 'Gujarat Lions', 346: 'Rising Pune Supergiant'}
# Cricsheet's franchise names over the years, as one name each (to compare with the buying team)
FRANCHISE = {'Delhi Daredevils': 'Delhi Capitals', 'Kings XI Punjab': 'Punjab Kings', 'Royal Challengers Bangalore': 'Royal Challengers Bengaluru',
             'Rising Pune Supergiants': 'Rising Pune Supergiant'}


def squad_match(auction_name, squad, D):
    """Fallback for a name with no exact match: look only inside the buying team's IPL squad that season. A player fits if his
    Cricsheet surname is one of the auction name's words and every one of his initials starts one of its words
    ('Ambati Rayudu' = 'AT Rayudu', 'Lokesh Rahul' = 'KL Rahul'), or his first and last words are both in it
    ('Gurkeerat Singh Mann' = 'Gurkeerat Singh'). Accepted only if exactly one squad player fits."""
    words = [norm(w) for w in re.split(r'[\s\-.]+', auction_name) if norm(w)]
    fits = []
    for pid in squad:
        nm = D.get(pid)
        if not nm: continue
        parts = [p for p in re.split(r'[\s\-]+', nm) if p]
        last, first = norm(parts[-1]), parts[0]
        if last not in words: continue
        others = [w for w in words if w != last]
        if first.isupper() and len(first) <= 3:                 # initials such as 'KL' or 'AT': each other word starts with one of them
            ok = len(others) > 0 and all(w[0] in first.lower() for w in others)
        else:
            ok = norm(first) in words
        if ok: fits.append(pid)
    return fits[0] if len(fits) == 1 else None


def norm(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z]', '', s.lower())


def main():
    for f in ('auction_history.csv', 'ids.csv'):                     # keep our own copy of the inputs
        shutil.copy(SRC / f, RAW / f)
    A = pd.read_csv(RAW / 'auction_history.csv')
    A['team'] = A.playsFor.map(lambda v: TEAM.get(int(v)) if pd.notna(v) else None)
    if (C / 'player_details.csv').exists():
        D = pd.read_csv(C / 'player_details.csv', dtype=str)
    else:                                                            # details not looked up yet: match without Wikipedia titles
        D = pd.read_csv(C / 'players.csv', dtype=str).assign(cid=lambda d: d.key_cricinfo.str.replace(r'\.0$', '', regex=True), title=None)
    names = pd.read_csv(RAW / 'register' / 'names.csv', dtype=str)
    ids = pd.read_csv(RAW / 'ids.csv'); ids['cid'] = ids.id.map(lambda v: str(int(v)) if pd.notna(v) else None)
    # every known name of every player -> player_id
    keys = pd.concat([D[['player_id', 'name']], D[['player_id', 'unique_name']].rename(columns={'unique_name': 'name'}),
                      D[['player_id', 'title']].rename(columns={'title': 'name'}),
                      names.rename(columns={'identifier': 'player_id'})[['player_id', 'name']],
                      ids.merge(D[['player_id', 'cid']], on='cid')[['player_id', 'name']]]).dropna()
    keys['key'] = keys.name.map(norm); keys = keys[keys.key != ''].drop_duplicates(['key', 'player_id'])
    # who played IPL for whom, by season (season = year of the matches)
    PF = pd.read_parquet(C / 'performances.parquet', columns=['player', 'competition', 'season', 'team'])
    ipl = PF[PF.competition == 'Indian Premier League'].assign(team=lambda d: d.team.replace(FRANCHISE), yr=lambda d: d.season.str[:4].astype(int))
    played = set(zip(ipl.player, ipl.team, ipl.yr))
    squads = ipl.groupby(['team', 'yr']).player.agg(set).to_dict()
    cs_name = D.set_index('player_id').name.to_dict()
    out = []
    for r in A.itertuples():
        cand = keys[keys.key == norm(r.playerName)].player_id.unique().tolist()
        how = 'name'
        if not cand and r.team:                                       # no exact name: try inside that team's squad only
            sq = squads.get((r.team, r.year), set()) | squads.get((r.team, r.year + 1), set())
            hit = squad_match(r.playerName, sq, cs_name)
            if hit: cand, how = [hit], 'initials within the team squad'
        if len(cand) > 1:
            fit = [c for c in cand if r.team and ((c, r.team, r.year) in played or (c, r.team, r.year + 1) in played)]
            cand, how = (fit, 'name + played for the team') if len(fit) == 1 else (cand, 'ambiguous')
        out.append(dict(year=r.year, auction_name=r.playerName, team=r.team, status=r.auctionStatus, base_cr=r.base_cr, price_cr=r.price_cr,
                        country=r.country, role=r.role, capped=r.cappedStatus, overseas=r.overseas,
                        player_id=cand[0] if len(cand) == 1 else None, match=how if len(cand) == 1 else ('ambiguous' if cand else 'no match')))
    F = pd.DataFrame(out)
    F.to_csv(C / 'ipl_fees.csv', index=False)
    bad = F[F.player_id.isna()]
    bad.to_csv(C / 'ipl_fees_unmatched.csv', index=False)
    print(F.match.value_counts().to_string())
    print(f'matched {F.player_id.notna().mean():.1%} of {len(F)} auction rows; unmatched by status:', bad.status.value_counts().to_dict())


if __name__ == '__main__':
    main()
