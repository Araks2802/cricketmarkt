# CricketMarkt: plan

## The vision
A free website that does for T20 cricketers what Transfermarkt does for footballers. Every men's T20 player who appears in
Cricsheet's data gets a page: who he is, every team he has played for, his numbers by league and season, his IPL fees and
an estimated market value. It updates itself every day. Free sources only, each one credited.

## Is it realistic?
Yes, with honest limits. What we have already proven in Stage 1:
- **Stats:** 11,273 men's T20 matches and 9,282 players, matching Cricsheet's published counts exactly, all checks passing.
- **Daily updates:** one command already fetches new matches, rebuilds everything in about 15 seconds and runs the checks.
- **Fees:** 91% of IPL auction rows matched to the right player, checked by hand.
- **Profiles:** birth date for 5,314 players and a Wikipedia page for 5,018 (Wikidata, done).

What will not be as good as Transfermarkt, and has to be said on the site:
- **Afghanistan:** Cricsheet withholds all Afghanistan matches, so Afghan players' T20I records (and everyone's games against
  Afghanistan) are missing. Their franchise league matches are all there.
- **Fees outside the IPL:** many leagues do not publish them (BBL, PSL, The Hundred use drafts or salary bands).
- **Profiles:** batting hand and bowling style only where Wikipedia has them; photos for about 1,000 players.
- **Market value:** an estimate from a model, not expert judgement. It goes live only if it predicts real auction prices
  well, and the site shows how accurate it is.
- **No contracts, injuries or agents:** no free source has them.

The hardest part is the market value model. Everything else is building and care, not research risk.

## Step by step

| # | Step | Who | Status |
|---|---|---|---|
| 1 | Stage 1 data: Cricsheet T20, player register, checks | Me | Done |
| 2 | Player details from Wikidata | Me | Done |
| 3 | Batting hand and bowling style from Wikipedia | Me | Done (4,056 batting, 3,589 bowling) |
| 4 | IPL fees rebuilt from Wikipedia's auction pages (2009-2026) | Me | Done (2,668 rows, 98% matched) |
| 5 | Check coverage and fees, write up the gaps; you review | Me, then you | Report sent, waiting for you |
| 6 | Create an empty GitHub repo `cricketmarkt` (github.com/new, owner Araks2802) | **You** | Done |
| 7 | Build the site locally: player, team, league, search pages | Me | After 5 |
| 8 | You look at it locally and say what to change | You | After 7 |
| 9 | Push to the repo; connect Cloudflare to it like Pranav Analysis | Me (push), **you** (Cloudflare, one time) | After 8 |
| 10 | Daily update job on GitHub: new matches, rebuild, checks, publish | Me | After 9 |
| 11 | "From the web" on player pages: Wikipedia summary, links, news headlines | Me | After 10 |
| 12 | Market value model: build, test on past auctions, show accuracy | Me, then you decide if it goes live | After 10 |
| 13 | Market value on the site: values, history, rankings | Me | After 12 |
| 14 | Later: more leagues' fees, women's cricket, other formats, an AI summary per player | Both | Later |

## Rules we keep to
- Free sources only, credited on every page that uses them (Cricsheet ODC-BY, Wikipedia CC BY-SA, Commons per photo).
- No copying from ESPNcricinfo, Cricbuzz or league sites; links to them are fine.
- Every update runs the checks; a failed check means nothing is published.
- Anything we estimate is labelled as an estimate, with how it was made.
