"""Stage 1, step 2: turn data/raw/matches/*.json into clean tables in data/clean/.

  python src/build.py

  matches.parquet       one row per match: date, season, competition, teams, venue, toss, winner, result
  balls.parquet         one row per delivery (super overs left out): batter, bowler, runs, extras, wicket
  performances.parquet  one row per player per match: batting, bowling and fielding, with team and opponent
  team_history.csv      every team a player has played for, by competition and season (the "moves" from the data)
  players.csv           one row per player who appears: Cricsheet id, name, ESPNcricinfo id, first and last match

Definitions (the same as the usual scorecard ones):
  balls faced = legal balls plus no-balls, not wides; runs conceded = batter runs + wides + no-balls (not byes or leg byes);
  bowler wickets leave out run outs, retired, obstructing the field and timed out.
Competition: the event name for club matches; 'T20 International' for full internationals (team type international,
match type T20); 'T20 International (non-official)' for match type IT20.
"""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / 'data' / 'raw', ROOT / 'data' / 'clean'
NOT_BOWLER = {'run out', 'retired hurt', 'retired out', 'retired not out', 'obstructing the field', 'timed out', 'handled the ball'}


# one name per league: sponsors rename them (each set adds up to Cricsheet's published count for that league)
ALIAS = {'NatWest T20 Blast': 'T20 Blast', 'Vitality Blast': 'T20 Blast', 'Vitality Blast Men': 'T20 Blast',
         'Ram Slam T20 Challenge': 'CSA T20 Challenge', 'MiWAY T20 Challenge': 'CSA T20 Challenge',
         'HRV Twenty20': 'Super Smash', 'HRV Cup': 'Super Smash', "The Hundred Men's Competition": 'The Hundred'}


def competition(i):
    if i.get('match_type') == 'IT20':
        return 'T20 International (non-official)'
    if i.get('team_type') == 'international':
        return 'T20 International'
    name = i.get('event', {}).get('name', 'Unknown')
    return ALIAS.get(name, name)


def season_of(i):
    s = str(i.get('season', i['dates'][0][:4]))
    return s.replace('/', '-')


def parse(path):
    j = json.load(open(path)); i = j['info']; mid = int(path.stem)
    reg = i.get('registry', {}).get('people', {})
    o = i.get('outcome', {}); teams = i['teams']
    winner = o.get('winner') or o.get('eliminator')
    result = 'won' if o.get('winner') else ('tie' if o.get('result') == 'tie' else o.get('result', 'unknown'))
    m = dict(match_id=mid, date=i['dates'][0], season=season_of(i), competition=competition(i), event=i.get('event', {}).get('name', ''), team_type=i.get('team_type'),
             match_type=i.get('match_type'), stage=i.get('event', {}).get('stage', ''), match_number=i.get('event', {}).get('match_number'),
             team1=teams[0], team2=teams[1], venue=i.get('venue'), city=i.get('city'),
             toss_winner=i.get('toss', {}).get('winner'), toss_decision=i.get('toss', {}).get('decision'),
             winner=winner, result=result, super_over=('eliminator' in o), dl=('method' in o),
             margin_runs=o.get('by', {}).get('runs'), margin_wickets=o.get('by', {}).get('wickets'), overs=i.get('overs'))
    balls = []
    for k, inn in enumerate(j.get('innings', []), 1):
        if inn.get('super_over'): continue
        bat_team = inn['team']; bowl_team = teams[1] if bat_team == teams[0] else teams[0]
        order = {}
        for ov in inn.get('overs', []):
            for b_i, d in enumerate(ov['deliveries']):
                for who in (d['batter'], d['non_striker']):
                    order.setdefault(who, len(order) + 1)
                ex = d.get('extras', {}); w = (d.get('wickets') or [None])[0]
                balls.append(dict(match_id=mid, innings=k, over=ov['over'], ball=b_i + 1, bat_team=bat_team, bowl_team=bowl_team,
                                  batter=reg.get(d['batter'], d['batter']), non_striker=reg.get(d['non_striker'], d['non_striker']),
                                  bowler=reg.get(d['bowler'], d['bowler']), bat_pos=order[d['batter']],
                                  runs_bat=d['runs']['batter'], runs_extra=d['runs']['extras'], runs_total=d['runs']['total'],
                                  wides=ex.get('wides', 0), noballs=ex.get('noballs', 0), byes=ex.get('byes', 0), legbyes=ex.get('legbyes', 0),
                                  out_player=reg.get(w['player_out'], w['player_out']) if w else None, out_kind=w['kind'] if w else None,
                                  fielders=';'.join(reg.get(f.get('name', ''), f.get('name', '')) for f in w.get('fielders', []) if f.get('name')) if w else ''))
    plays = [(reg.get(p, p), p, t) for t, ps in i.get('players', {}).items() for p in ps]
    return m, balls, plays


def performances(B, P, M):
    """One row per player per match, from the balls and the XI lists."""
    legal_bat = B.wides == 0
    bat = B.assign(bf=legal_bat.astype(int), f4=(B.runs_bat == 4).astype(int), f6=(B.runs_bat == 6).astype(int)) \
        .groupby(['match_id', 'batter']).agg(runs=('runs_bat', 'sum'), balls_faced=('bf', 'sum'), fours=('f4', 'sum'), sixes=('f6', 'sum'),
                                              bat_pos=('bat_pos', 'first'))
    outs = B[B.out_player.notna()].groupby(['match_id', 'out_player']).out_kind.first().rename('how_out')
    legal_bowl = (B.wides == 0) & (B.noballs == 0)
    bw = B.assign(lb=legal_bowl.astype(int), conc=B.runs_bat + B.wides + B.noballs, dot=(legal_bowl & (B.runs_total == 0)).astype(int),
                  wk=(B.out_player.notna() & ~B.out_kind.isin(NOT_BOWLER)).astype(int)) \
        .groupby(['match_id', 'bowler']).agg(balls_bowled=('lb', 'sum'), runs_conceded=('conc', 'sum'), wickets=('wk', 'sum'), dots=('dot', 'sum'))
    fl = B[B.out_player.notna() & (B.fielders != '')].assign(f=B.fielders.str.split(';')).explode('f')
    catches = fl[fl.out_kind.isin(['caught', 'caught and bowled'])].groupby(['match_id', 'f']).size().rename('catches')
    cb = B[B.out_kind == 'caught and bowled'].groupby(['match_id', 'bowler']).size().rename('cab')      # caught and bowled: the bowler took the catch
    stump = fl[fl.out_kind == 'stumped'].groupby(['match_id', 'f']).size().rename('stumpings')
    ro = fl[fl.out_kind == 'run out'].groupby(['match_id', 'f']).size().rename('run_outs')
    base = P.rename(columns={'pid': 'player'}).set_index(['match_id', 'player'])
    pf = base.join(bat.rename_axis(['match_id', 'player']), how='left').join(outs.rename_axis(['match_id', 'player']), how='left') \
        .join(bw.rename_axis(['match_id', 'player']), how='left').join(catches.rename_axis(['match_id', 'player']), how='left') \
        .join(cb.rename_axis(['match_id', 'player']), how='left').join(stump.rename_axis(['match_id', 'player']), how='left') \
        .join(ro.rename_axis(['match_id', 'player']), how='left').reset_index()
    pf['batted'] = pf.balls_faced.notna() | pf.how_out.notna()
    pf['bowled'] = pf.balls_bowled.notna()
    pf['catches'] = pf.catches.fillna(0) + pf.cab.fillna(0)
    for c in ('runs', 'balls_faced', 'fours', 'sixes', 'balls_bowled', 'runs_conceded', 'wickets', 'dots', 'stumpings', 'run_outs'):
        pf[c] = pf[c].fillna(0).astype(int)
    pf['catches'] = pf.catches.astype(int)
    pf['not_out'] = pf.batted & pf.how_out.isna()
    mm = M.set_index('match_id')
    pf = pf.join(mm[['date', 'season', 'competition', 'team1', 'team2', 'winner', 'result']], on='match_id')
    pf['opponent'] = pf.team2.where(pf.team == pf.team1, pf.team1)
    pf['won'] = (pf.winner == pf.team).where(pf.result.isin(['won', 'tie']))
    return pf.drop(columns=['cab', 'team1', 'team2', 'winner'])


def main():
    files = sorted((RAW / 'matches').glob('*.json'))
    Ms, Bs, Ps = [], [], []
    for f in files:
        m, b, p = parse(f); Ms.append(m); Bs.extend(b)
        Ps.extend(dict(match_id=m['match_id'], pid=pid, name=nm, team=t) for pid, nm, t in p)
    M = pd.DataFrame(Ms).sort_values(['date', 'match_id']); B = pd.DataFrame(Bs); P = pd.DataFrame(Ps).drop_duplicates(['match_id', 'pid'])
    # a season played inside one calendar year is named by that year (Cricsheet calls IPL 2008 '2007-08' and IPL 2020 '2020-21');
    # seasons that cross New Year (BBL, Super Smash) keep their two-year name
    # Exception: a competition's latest season whose matches so far sit in the first of its two years is still running and will
    # cross New Year (BBL '2026-27' in December), so it keeps its two-year name.
    span = M.assign(y=M.date.str[:4]).groupby(['competition', 'season']).agg(n=('y', 'nunique'), y=('y', 'first'), d=('date', 'max'))
    latest = span.reset_index().sort_values('d').groupby('competition').season.last()
    def name(c, s):
        n, y = span.loc[(c, s), 'n'], span.loc[(c, s), 'y']
        if n != 1: return s
        if latest.get(c) == s and '-' in s and s.split('-')[0] == y: return s     # still running, will cross New Year
        return y
    names = {k: name(*k) for k in span.index}
    M['season'] = [names[(c, s)] for c, s in zip(M.competition, M.season)]
    PF = performances(B, P, M)
    OUT.mkdir(parents=True, exist_ok=True)
    M.to_parquet(OUT / 'matches.parquet', index=False); B.to_parquet(OUT / 'balls.parquet', index=False); PF.to_parquet(OUT / 'performances.parquet', index=False)
    TH = PF.groupby(['player', 'competition', 'season', 'team']).agg(matches=('match_id', 'nunique'), first=('date', 'min'), last=('date', 'max')).reset_index() \
        .sort_values(['player', 'first'])
    TH.to_csv(OUT / 'team_history.csv', index=False)
    reg = pd.read_csv(RAW / 'register' / 'people.csv', dtype=str)
    seen = PF.groupby('player').agg(matches=('match_id', 'nunique'), first_match=('date', 'min'), last_match=('date', 'max'),
                                    scorecard_name=('name', 'last'))
    pl = seen.join(reg.set_index('identifier')[['name', 'unique_name', 'key_cricinfo', 'key_cricinfo_2']], how='left').rename_axis('player_id').reset_index()
    pl.to_csv(OUT / 'players.csv', index=False)
    print(f'{len(M)} matches, {len(B):,} balls, {len(PF):,} player-matches, {len(pl):,} players, {len(TH):,} team-seasons')


if __name__ == '__main__':
    main()
