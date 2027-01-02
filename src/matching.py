"""Name matching shared by the fees step: one spelling per IPL franchise, a name normaliser, and the strict squad fallback.
Matching is exact on purpose: a loose "same surname and initial" match once gave Arshdeep Singh's numbers to three other Singhs.
"""
import re, unicodedata


def norm(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z]', '', s.lower())


# Cricsheet's franchise names over the years, as one name each (to compare with the buying team)
FRANCHISE = {'Delhi Daredevils': 'Delhi Capitals', 'Kings XI Punjab': 'Punjab Kings', 'Royal Challengers Bangalore': 'Royal Challengers Bengaluru',
             'Rising Pune Supergiants': 'Rising Pune Supergiant'}
# the same club under a new name, by competition: one name on the site, the one it uses now
TEAM_ALIAS = {'Indian Premier League': FRANCHISE, "Women's Premier League": {'Royal Challengers Bangalore': 'Royal Challengers Bengaluru'},
              'T20 Blast': {'Birmingham Bears': 'Warwickshire'},
              'Syed Mushtaq Ali Trophy': {'Kerala': 'Keralam'},
              'The Hundred': {'Oval Invincibles': 'MI London', 'Manchester Originals': 'Manchester Super Giants', 'Northern Superchargers': 'Sunrisers Leeds'}}


def team_name(comp, team):
    return TEAM_ALIAS.get(comp, {}).get(team, team)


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
