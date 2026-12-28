# CricketMarkt: data notes (Stage 1)

Men's T20 cricket only for now: T20 internationals and every men's T20 league and domestic competition Cricsheet covers.
Started 28 Dec 2026. Update with `python update.py` (see the top of that file).

## Sources (free only) and what we owe them

| Source | What we take | Licence and what it asks |
|---|---|---|
| Cricsheet (cricsheet.org) | Ball-by-ball match files; the people register (ids, ESPNcricinfo ids, name variants) | Open Data Commons Attribution License. Credit Cricsheet on the site and say the data is under ODC-BY. |
| Wikidata | Date of birth, country, photo file, English Wikipedia page, matched by ESPNcricinfo id (property P2697) | CC0, no conditions. |
| Wikipedia (English) | From 'Infobox cricketer': batting hand, bowling style, role; T20I figures used only to check ours | CC BY-SA. Credit Wikipedia and link to the page. Plain facts shown, no article text copied. |
| Wikimedia Commons | Player photos (links only) | Each photo has its own licence: credit the author and licence next to every photo. |
| Wikipedia, 'List of YEAR Indian Premier League personnel changes' (2009-2026) | IPL auction fees, base prices, retentions, drafts, replacement signings | CC BY-SA. Facts only; each row keeps a link to the exact page revision it came from. |

Not used: ESPNcricinfo, Cricbuzz and official league sites (their terms do not allow copying data automatically).

## How updates work

- `fetch.py`: the first run takes `all_male_json.zip` and keeps men's T20 (match type T20 or IT20). Later runs take Cricsheet's
  'recently added' zip for 2, 7 or 30 days, depending on the last update; after 25+ days it does a full refresh. A match file
  that Cricsheet corrected replaces the old one (spotted by its hash in `data/raw/manifest.csv`).
- `build.py` rebuilds every table from the match files (about 15 seconds), so a corrected match is always fixed everywhere.
- `enrich.py` looks up only players it has not seen before. Wikidata or Wikipedia being down never breaks an update:
  what was read is kept, the rest waits for the next run, and nobody is marked 'not found' after a failed request.
- `checks.py` runs every time; `update.py` exits with an error if any check fails.

## Decisions

- Competition: one name per league (sponsor names merged, the original kept in `event`): T20 Blast (NatWest, Vitality,
  Vitality Men), CSA T20 Challenge (Ram Slam, MiWAY), Super Smash (HRV Twenty20, HRV Cup), The Hundred. Each set adds up to
  Cricsheet's published count. 'T20 International' = team type international and match type T20; 'non-official' = IT20.
- Season: Cricsheet's season label ('2025/26' becomes '2025-26').
- Scorecard rules: balls faced exclude wides; runs conceded = batter runs + wides + no-balls; bowler wickets leave out run outs,
  retirements, obstructing the field, timed out and handled the ball. Super overs are left out of all figures.
- Fees matching is exact on known names (never 'same surname and initial'); two players with one name are split by who played
  for the buying team that season. Anything still unclear is listed in `ipl_fees_unmatched.csv`.

## Known gaps (say these on the site)

- **Afghanistan**: Cricsheet withholds every match involving Afghanistan and the Afghanistan Premier League (388 matches in
  all formats). T20I figures for Afghan players are nearly empty, and other players' T20I totals miss their games against
  Afghanistan. Checked: Virat Kohli is 225 T20I runs short, exactly his five innings against Afghanistan (50, 122*, 29, 0, 24).
  Their franchise league matches (IPL, BBL and others) are all there.
- Cricsheet does not cover every league or every season (for example, some smaller domestic T20s).
- IPL fees: 2008 has no Wikipedia page, so it is missing. 2009-2013 prices are in US dollars, as the auctions were. Retentions are
  tabulated on Wikipedia only for some years (2009, 2011, 2014, 2018-2026). 20 rows where another public source gives a different
  figure are flagged `disputed` (data/checked/fees_disputed.csv) and kept out of the market value model. Checked against an
  independent auction file for 2018-2026: same team for 100% of 1,850 player-years, same price for about 99%.
- Fees for other leagues are not in yet (Stage 3).
- Batting hand and bowling style exist only for players with a Wikipedia infobox.
