# CricketMarkt

A Transfermarkt-style database of men's T20 cricketers: every team they have played for, their numbers by league and season,
IPL fees and (coming) an estimated market value. Built only from free data, updated every day.

Status and roadmap: [PLAN.md](PLAN.md). Data notes, decisions and known gaps: [data/NOTES.md](data/NOTES.md).

## Run it

```
pip install pandas pyarrow
python update.py full    # first time: downloads Cricsheet (about 130 MB) and builds everything
python update.py         # after that: only what is new
```

## Data and credits

- Match data: [Cricsheet](https://cricsheet.org), under the [Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1-0/).
- Player facts: [Wikidata](https://www.wikidata.org) (CC0) and [Wikipedia](https://en.wikipedia.org) (CC BY-SA).
- Photos: [Wikimedia Commons](https://commons.wikimedia.org), each under its own licence, credited where shown.

Cricsheet withholds matches involving Afghanistan, so those games are missing here too.
