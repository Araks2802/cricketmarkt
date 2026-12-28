"""A small wikitext table reader for Wikipedia's IPL personnel-change pages.

tables(text) yields one dict per {| ... |} table: section heading, caption, header cells and data rows. Each row is a list of
(is_header_cell, raw_text, colspan). Headers are either marked (! scope="col") or the first row made only of '!' cells.
A row with a single '!' cell spanning the table (e.g. '! colspan="3" | [[Chennai Super Kings]]') is kept as a 'group' row:
retention tables use it to say which team the players below belong to.
Run on its own to print a survey:  python src/wiki_tables.py [year ...]
"""
import re
from pathlib import Path

ATTR = re.compile(r'^\s*((?:scope|style|rowspan|colspan|class|align|data-sort-value|width|bgcolor)\s*=\s*("[^"]*"|\S+)\s*)+\|(?!\|)')


def _cells(line):
    """Split one wikitext table line into cells: [(is_header, text, colspan)]."""
    head = line.startswith('!')
    body = line[1:]
    parts = re.split(r'\s*!!\s*' if head else r'\s*\|\|\s*', body)
    if head and len(parts) == 1 and '||' in body: parts = re.split(r'\s*\|\|\s*', body)      # '! a || b' is used too
    out = []
    for p in parts:
        m = ATTR.match(p); attrs = p[:m.end()] if m else ''
        cs = re.search(r'colspan\s*=\s*"?(\d+)', attrs); rs = re.search(r'rowspan\s*=\s*"?(\d+)', attrs)
        out.append((head, (p[m.end():] if m else p).strip(), int(cs.group(1)) if cs else 1, int(rs.group(1)) if rs else 1))
    return out


def _expand(rows):
    """Fill in cells that span several rows (rowspan) and columns (colspan), so every row lines up with the headers."""
    out, pending = [], {}                       # column -> [cell, rows still to fill]
    for r in rows:
        line, col, cells = [], 0, list(r)
        while cells or any(c >= col for c in pending):
            if col in pending:
                cell, left = pending[col]; line.append(cell)
                if left <= 1: del pending[col]
                else: pending[col] = [cell, left - 1]
                col += 1; continue
            if not cells: break
            hd, txt, cs, rs = cells.pop(0)
            for _ in range(cs):
                line.append((hd, txt, 1, 1))
                if rs > 1: pending[col] = [(hd, txt, 1, 1), rs - 1]
                col += 1
        out.append(line)
    return out


def tables(text):
    section = ''; lines = text.split('\n'); i = 0
    while i < len(lines):
        h = re.match(r'^(=+)\s*(.*?)\s*\1\s*$', lines[i])
        if h: section = re.sub(r'<[^>]+>|\[\[|\]\]', '', h.group(2)).strip()
        if lines[i].lstrip().startswith('{|'):
            cap, rows, cur = '', [], []
            i += 1
            while i < len(lines) and not lines[i].lstrip().startswith('|}'):
                t = lines[i].strip()
                if t.startswith('|+'): cap = t[2:].strip()
                elif t.startswith('|-'):
                    if cur: rows.append(cur)
                    cur = []
                elif t.startswith('!') or (t.startswith('|') and not t.startswith('|}')):
                    cur += _cells(t)
                elif cur and t:
                    hd, txt, cs_, rs_ = cur[-1]; cur[-1] = (hd, txt + ' ' + t, cs_, rs_)      # a cell continued on the next line
                i += 1
            if cur: rows.append(cur)
            headers, data = [], []
            # group rows ('! colspan=3 | Chennai Super Kings') keep their shape; every other row is lined up with the headers
            is_group = [len(r) == 1 and r[0][0] and r[0][2] > 1 for r in rows]
            body = iter(_expand([r for r, g in zip(rows, is_group) if not g]))
            rows = [r if g else next(body) for r, g in zip(rows, is_group)]
            for r in rows:
                if not headers and not data and all(c[0] for c in r) and len(r) > 1:
                    headers = [c[1] for c in r]; continue
                data.append(r)
            yield dict(section=section, caption=cap, headers=headers, rows=data)
        i += 1


def plain(s):
    """Wikitext -> plain text (links to their shown text, templates dropped except sortname)."""
    s = re.sub(r'<ref[^>]*/>|<ref.*?</ref>|<br\s*/?>', ' ', s or '', flags=re.S)
    s = re.sub(r'\{\{\s*sortname\s*\|([^|}]*)\|([^|}]*)[^}]*\}\}', r'\1 \2', s, flags=re.I)
    s = re.sub(r'\{\{[^{}]*\}\}', '', s)
    s = re.sub(r'\[\[(?:[^|\]]*\|)?([^\]]*)\]\]', r'\1', s)
    return re.sub(r"'''?|<[^>]+>|\s+", ' ', s).strip()


if __name__ == '__main__':
    import sys
    D = Path(__file__).resolve().parents[1] / 'data' / 'cache' / 'wiki_fees'
    for f in sorted(D.glob('*.txt')):
        if len(sys.argv) > 1 and f.stem not in sys.argv[1:]: continue
        print(f'===== {f.stem}')
        for t in tables(f.read_text()):
            groups = sum(1 for r in t['rows'] if len(r) == 1 and r[0][0])
            print(f"  [{t['section'][:26]}] cap={plain(t['caption'])[:30]!r} rows={len(t['rows'])} groups={groups} head={[plain(h)[:24] for h in t['headers']]}")
