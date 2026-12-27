"""Read the inside of a table: columns, rows, titles over several columns, merged cells.

A table is kept as {"rows": [[text]], "head": number of title rows, "spans": [[row, column, rows, columns]], "confidence": 0..1}.
"""
from __future__ import annotations

import re
import statistics

from .layout import Page

NUM = re.compile(r"[-+−–±≈~<>]?\(?[-+−]?[\d٠-٩][\d٠-٩.,/:]*\)?[%†‡*§°a-c]{0,3}|[-–—✓✗×/]")
LONE = re.compile(r"[-+−]?\d+(?:[.,]\d+)?%?[*†‡↑↓]*$|^[-–—]$")


def _group(vals, tol):
    out = []
    for v in sorted(vals):
        if out and v - out[-1][-1] <= tol:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g) / len(g) for g in out]


def _segments(pg: Page, box):
    """Horizontal (x0, x1, y) and vertical (y0, y1, x) lines inside a box."""
    x0, t, x1, b = box
    across, down = [], []
    for d in pg.drawings:
        w, h = d.x1 - d.x0, d.bottom - d.top
        if d.x1 < x0 - 3 or d.x0 > x1 + 3 or d.bottom < t - 3 or d.top > b + 3:
            continue
        if h < 2.5 and w > 8:
            across.append((d.x0, d.x1, (d.top + d.bottom) / 2))
        elif w < 2.5 and h > 5:
            down.append((d.top, d.bottom, (d.x0 + d.x1) / 2))
        elif d.kind == "path" and w > 12 and h > 7 and w * h < .9 * (x1 - x0) * (b - t):       # the frame or the colour of a cell
            across += [(d.x0, d.x1, d.top), (d.x0, d.x1, d.bottom)]
            down += [(d.top, d.bottom, d.x0), (d.top, d.bottom, d.x1)]
    return across + list(getattr(pg, "seen", ([], []))[0]), down + list(getattr(pg, "seen", ([], []))[1])


def _covered(parts, lo, hi):
    """Share of lo..hi that the pieces cover."""
    at, got = lo, 0
    for a, b in sorted(parts):
        a, b = max(a, at), min(b, hi)
        if b > a:
            got += b - a
            at = b
    return got / max(hi - lo, .1)


def _longest(parts):
    """Length of the longest line made of pieces that touch."""
    best, at, end = 0, None, None
    for a, b in sorted(parts):
        if end is None or a - end > 3.5:
            at, end = a, b
        else:
            end = max(end, b)
        best = max(best, end - at)
    return best


def _phrases(row, gap):
    out = []
    for w in row:
        if out and w.x0 - out[-1][-1].x1 < gap:
            out[-1].append(w)
        else:
            out.append([w])
    return out


def _strips(rows, x0, x1, size, allow, hint=()):
    """Places where no row, or few rows, have ink: the gaps between columns."""
    n = int(x1 - x0) + 2

    def count(rs):
        cross = [0] * n
        for row in rs:
            for p in _phrases(row, .42 * size):
                for i in range(max(0, int(p[0].x0 - x0)), min(n, int(p[-1].x1 - x0) + 1)):
                    cross[i] += 1
        return cross
    cross, more = count(rows), count(hint)
    first = next((i for i in range(n) if cross[i]), 0)
    last = next((i for i in range(n - 1, 0, -1) if cross[i]), n)

    def runs(most):
        i = first
        while i < last:
            if cross[i] <= most:
                j = i
                while j + 1 < last and cross[j + 1] <= most:
                    j += 1
                if i > first and j < last - 1 and j - i >= 2:
                    yield i, j
                i = j + 1
            else:
                i += 1
    cuts = []
    for i, j in runs(0):
        low = min(more[i:j + 1])
        best = [k for k in range(i, j + 1) if more[k] == low]
        cuts.append(best[len(best) // 2])
    if allow:
        for i, j in runs(allow):
            if not any(i - 1 <= c <= j + 1 for c in cuts):
                low = min(cross[k] + more[k] for k in range(i, j + 1))
                best = [k for k in range(i, j + 1) if cross[k] + more[k] == low]
                cuts.append(best[len(best) // 2])
    return sorted(x0 + c for c in cuts)


JOINER = re.compile(r"(?:of|to|and|vs\.?|x|by|de|à|sur|et|[×/+±=:(<>≤≥&,-]|.*[(/=×,:])$", re.I)


def _number_columns(rows, cuts, size):
    """Numbers printed under each other are a column, even when a long name nearly touches them."""
    lone = [(w.x0, w.x1, i, k) for i, r in enumerate(rows) for k, w in enumerate(r) if LONE.match(w.text)]
    new = list(cuts)
    for side in (1, 0):
        groups: list[list] = []
        for w in sorted(lone, key=lambda w: w[side]):
            if groups and w[side] - groups[-1][0][side] < .28 * size:
                groups[-1].append(w)
            else:
                groups.append([w])
        for g in groups:
            if len({w[2] for w in g}) < max(3, .55 * len(rows)):
                continue
            left = min(w[0] for w in g)
            before = [rows[i][k - 1] for _, _, i, k in g if k]
            if not before or sum(bool(JOINER.search(w.text)) for w in before) > .2 * len(before):
                continue
            words = [w.text for w in before if not LONE.match(w.text)]
            if len(words) > 2 and len(set(words)) == 1 and max(rows[i][k].x0 - rows[i][k - 1].x1 for _, _, i, k in g if k) < .42 * size:
                continue                        # "Session 1", "Session 2"
            right = max(w.x1 for w in before)
            if right > left + .6 or any(right - 1 <= c <= left + 1 for c in new):
                continue
            new.append((right + left) / 2)
        for g in groups:                        # a column of words that starts right after a number
            if len({w[2] for w in g}) < max(3, .55 * len(rows)):
                continue
            next_ = [rows[i][k + 1] for _, _, i, k in g if k + 1 < len(rows[i])]
            if len(next_) < .55 * len(rows) or any(LONE.match(w.text) or JOINER.match(w.text) or w.text[0] in "(±[/" for w in next_):
                continue
            far, near = max(w[1] for w in g), min(w.x0 for w in next_)
            if near < far - .6 or max(rows[i][k + 1].x0 - rows[i][k].x1 for _, _, i, k in g if k + 1 < len(rows[i])) < 1.5 * size or any(far - 1 <= c <= near + 1 for c in new):
                continue
            new.append((far + near) / 2)
    return sorted(new)


def read_table(pg: Page, box, rtl=None, part=False, cols=None) -> dict:
    empty = {"rows": [], "head": 0, "spans": [], "confidence": 0}
    x0, t, x1, b = box
    words = [w for a in pg.lines for w in a.words if t - 1 <= (w.top + w.bottom) / 2 <= b + 1 and x0 - 3 <= (w.x0 + w.x1) / 2 <= x1 + 3 and w.text not in "´`ˆ¨˜"]
    if len(words) < 3:
        return empty
    size = statistics.median(w.size for w in words) or 8
    lines: list[list] = []
    for w in sorted(words, key=lambda a: (a.top + a.bottom) / 2):
        mid = (w.top + w.bottom) / 2
        if lines and mid - statistics.mean((a.top + a.bottom) / 2 for a in lines[-1]) < .55 * size:
            lines[-1].append(w)
        else:
            lines.append([w])
    # A small line glued under or over numbers ("±0.011") belongs to the line beside it.
    for r in lines:
        r.sort(key=lambda a: a.x0)
    mids = [statistics.median((a.top + a.bottom) / 2 for a in r) for r in lines]
    across, down = _segments(pg, box)
    xs = [x for x in _group([d[2] for d in down], 2.5) if x0 + 4 < x < x1 - 4 and _covered([(d[0], d[1]) for d in down if abs(d[2] - x) < 3], t, b) > .3]
    ys = [y for y in _group([a[2] for a in across], 1.8) if t + 3 < y < b - 3]
    full = [y for y in ys if _longest([(a[0], a[1]) for a in across if abs(a[2] - y) < 2]) > .8 * (x1 - x0)]

    if cols:                                    # the reader drew the borders of the columns
        return _finish(_open(lines, mids, [], ys, full, across, down, box, size, 1, sorted(cols)) or empty, rtl)
    lattice = bool(xs) and len(ys) >= 2 and _is_lattice(lines, mids, xs, ys, x0, x1, t, b)
    if lattice:
        got = _lattice(pg, words, xs, ys, across, down, box, size)
        if got:
            return _finish(got, rtl)
    return _finish(_open(lines, mids, xs, ys, full, across, down, box, size, 1 if part else 2) or empty, rtl)


def _is_lattice(lines, mids, xs, ys, x0, x1, t, b):
    """True when lines close every row: no row of cells holds two lines of numbers under each other."""
    edges = [t - 2, *ys, b + 2]
    many = 0
    for lo, hi in zip(edges, edges[1:]):
        inside = [r for r, m in zip(lines, mids) if lo < m < hi]
        if len(inside) < 2:
            continue
        cols = [x0 - 9, *xs, x1 + 9]
        per = [sum(any(a < (w.x0 + w.x1) / 2 < c for w in r) for r in inside) for a, c in zip(cols, cols[1:])]
        digits = [sum(any(a < (w.x0 + w.x1) / 2 < c and LONE.match(w.text) for w in r) for r in inside) for a, c in zip(cols, cols[1:])]
        if max(digits) > 1 or min((p for p in per if p), default=0) > 2:
            many += len(inside) - 1
    return many <= .12 * len(lines)


def _lattice(pg, words, xs, ys, across, down, box, size):
    x0, t, x1, b = box
    X, Y = [x0 - 3, *xs, x1 + 3], [t - 3, *ys, b + 3]
    R, C = len(Y) - 1, len(X) - 1
    inside = [[[] for _ in range(C)] for _ in range(R)]
    for w in words:
        r = sum((w.top + w.bottom) / 2 > y for y in ys)
        c = sum((w.x0 + w.x1) / 2 > x for x in xs)
        inside[r][c].append(w)
    own = [[(r, c) for c in range(C)] for r in range(R)]

    def right(r, c):                            # is there a line between this cell and the next one?
        return _covered([(d[0], d[1]) for d in down if abs(d[2] - X[c + 1]) < 3], Y[r] + (3 if r == 0 else 1), Y[r + 1] - (3 if r == R - 1 else 1)) > .5

    def below(r, c):
        return _covered([(a[0], a[1]) for a in across if abs(a[2] - Y[r + 1]) < 2.5], X[c] + (4 if c == 0 else 1), X[c + 1] - (4 if c == C - 1 else 1)) > .5
    for c in range(C):                          # several numbers side by side: more columns than lines
        rows = [_phrases(sorted(inside[r][c], key=lambda w: w.x0), .8 * size) for r in range(R) if inside[r][c]]
        flat = [p for p in rows if len(p) > 1 and max(w.top for q in p for w in q) - min(w.top for q in p for w in q) < .5 * size]
        if len(flat) > max(1, .3 * len(rows)):
            return None
    side = [[c + 1 < C and not right(r, c) for c in range(C)] for r in range(R)]
    down_ = [[r + 1 < R and not below(r, c) for c in range(C)] for r in range(R)]
    seen, spans, grid = set(), [], [["" for _ in range(C)] for _ in range(R)]
    for r in range(R):
        for c in range(C):
            if (r, c) in seen:
                continue
            c2, r2 = c, r
            while c2 + 1 < C and side[r][c2] and (r, c2 + 1) not in seen:
                a, z = inside[r][c2], inside[r][c2 + 1]
                if a and z and min(w.x0 for w in z) - max(w.x1 for w in a) > .8 * size:
                    break
                c2 += 1
            while r2 + 1 < R and all(down_[r2][k] for k in range(c, c2 + 1)) and (r2 + 1, c) not in seen:
                r2 += 1
            got = [w for i in range(r, r2 + 1) for k in range(c, c2 + 1) for w in inside[i][k]]
            for i in range(r, r2 + 1):
                for k in range(c, c2 + 1):
                    seen.add((i, k))
            grid[r][c] = _text(got, size)
            if r2 > r or c2 > c:
                spans.append([r, c, r2 - r + 1, c2 - c + 1])
    # Two lines drawn close together leave empty rows and columns.
    grid, spans = _squeeze(grid, spans)
    if len(grid) < 1 or len(grid[0]) < 2 or len(grid) * len(grid[0]) < 3:
        return None
    filled = sum(bool(v) for r in grid for v in r) + sum((s[2] * s[3] - 1) for s in spans)
    head = next((i for i, row in enumerate(grid) if any(LONE.match(v) for v in row[1:])), 1)
    return {"rows": grid, "head": head if 0 < head < min(5, len(grid)) else 1, "spans": spans, "cols": [round(x, 1) for x in xs], "confidence": round(min(1, .55 + .45 * filled / (len(grid) * len(grid[0]))), 2), "lines": True}


def _squeeze(grid, spans):
    R, C = len(grid), len(grid[0])
    hold = [[bool(v) for v in r] for r in grid]
    for r, c, h, w in spans:
        for i in range(r, r + h):
            for k in range(c, c + w):
                hold[i][k] = hold[i][k] or bool(grid[r][c])
    rows = [i for i in range(R) if any(hold[i])]
    cols = [k for k in range(C) if any(hold[i][k] for i in range(R))]
    # A row that exists only as the inside of merged cells is no row.
    rows = [i for i in rows if any(grid[i]) or not all(any(s[0] < i < s[0] + s[2] and s[1] <= k < s[1] + s[3] for s in spans) for k in cols)]
    cols = [k for k in cols if any(grid[i][k] for i in range(R)) or not all(any(s[1] < k < s[1] + s[3] and s[0] <= i < s[0] + s[2] for s in spans) for i in rows)]
    out = [[grid[i][k] for k in cols] for i in rows]
    new = []
    for r, c, h, w in spans:
        a, b = [n for n, i in enumerate(rows) if r <= i < r + h], [n for n, k in enumerate(cols) if c <= k < c + w]
        if a and b and (len(a) > 1 or len(b) > 1):
            new.append([a[0], b[0], len(a), len(b)])
            v = grid[r][c]
            if v and not out[a[0]][b[0]]:
                out[a[0]][b[0]] = v
    return out, new


def _text(words, size):
    rows = []
    for w in sorted(words, key=lambda a: (a.top + a.bottom) / 2):
        if rows and abs((w.top + w.bottom) / 2 - rows[-1][0]) < .55 * size:
            rows[-1][1].append(w)
        else:
            rows.append(((w.top + w.bottom) / 2, [w]))
    from .layout import RTL, _right_to_left
    said = []
    for _, r in rows:
        r = _right_to_left(r) if any(RTL.search(w.text) for w in r) else sorted(r, key=lambda a: a.x0)
        said.append(" ".join(w.text for w in r))
    return _glue(said)


def _glue(parts):
    out = ""
    for p in parts:
        p = p.strip()
        if out.endswith("-") and p[:1].islower() and len(out) > 2 and out[-2].isalpha():
            out = (out if re.search(r"\w- \w", out) else out[:-1]) + p
        else:
            out = f"{out} {p}".strip()
    return out


def _open(lines, mids, xs, ys, full, across, down, box, size, least=2, given=None):
    """A table without a line around each cell: the empty strips make the columns."""
    x0, t, x1, b = box
    n = len(lines)
    if n < 2:
        return None
    top = [y for y in full if any(m < y for m in mids)]
    head = sum(m < top[0] for m in mids) if top else 1
    plain = not any(LONE.match(w.text) for r in lines[:head] for w in r)
    if head < 1 or head >= n or head > 14 or head > .5 * n and not (plain and n - head > 1) or head > 7 and not plain:
        head = 1
    body = lines[head:] if n - head >= 3 else lines
    def broken(r):
        y = sum((w.top + w.bottom) / 2 for w in r) / len(r)
        bars = [d[2] for d in down if d[0] - 1 < y < d[1] + 1]
        loose = all(q.x0 - p.x1 < .8 * size for p, q in zip(r, r[1:])) and sum(bool(LONE.match(w.text)) for w in r) < .4 * len(r)
        return [q for p in ([r] if loose and len(r) > 1 and not _names(r, lines, size) else _phrases(r, .42 * size)) for q in _cut_at(p, bars)]
    if head and len(broken(lines[0])) == 1 and head < n - 2:       # "(a) First part" stands above the real titles
        k = head
        while k < n - 1 and sum(bool(LONE.match(w.text)) for w in lines[k]) < 2 and k < 6:
            k += 1
        if k < 6 and k > head and any(mids[k - 1] < y < mids[k] for y in full):
            head = k
            body = lines[head:] if n - head >= 3 else lines
    long = lambda r: len(broken(r)) == 1        # a title across the table is no proof about columns
    proof = [r for r in body if not long(r)] or body
    figures = [r for r in proof if any(LONE.match(w.text) for w in r)]
    if len(figures) >= max(3, .6 * len(proof)):
        proof = figures
    cuts = _strips(proof, x0, x1, size, int(.12 * len(proof)), lines)
    if cuts:                                    # names printed halfway between two rows also show a column
        names = [[w for w in r if w.x1 < cuts[0] + 1] for r in lines]
        names = [r for r in names if r]
        cuts += [c for c in _strips(names, x0, cuts[0], size, 0) if c < cuts[0] - size]
    if not cuts:
        cuts = _strips(lines, x0, x1, size, int(.18 * n))
    for x in xs:                                # a vertical line is always a border
        near = [c for c in cuts if abs(c - x) < 1.6 * size and not any(min(c, x) < (w.x0 + w.x1) / 2 < max(c, x) for r in proof for w in r)]
        cuts = [c for c in cuts if c not in near] + [x]
    numbers = _number_columns(proof, sorted(cuts), size)
    sure = [c for c in numbers if c not in cuts]
    cuts = _real(numbers, lines, proof, head, sure + xs, size)
    if given:
        cuts = sure = given
    if not cuts:
        return None
    edges = [x0 - 9, *cuts, x1 + 9]
    C = len(edges) - 1
    where = lambda x: sum(x > c for c in cuts)
    mid = lambda w: (w.x0 + w.x1) / 2
    ink = [(min((w.x0 for r in proof for w in r if where(mid(w)) == c), default=edges[c]), max((w.x1 for r in proof for w in r if where(mid(w)) == c), default=edges[c + 1])) for c in range(C)]
    grid, spans, crossed = [], [], 0
    for i, r in enumerate(lines):
        row, sp = [""] * C, []
        parts = broken(r)
        if i < head:                            # titles over several columns, printed with wide spaces
            wide = []
            for p in parts:
                if wide and p[0].x0 - wide[-1][-1].x1 < 1.1 * size and not any(wide[-1][-1].x1 - 1 < x < p[0].x0 + 1 for x in xs) and len({where((q[0].x0 + q[-1].x1) / 2) for k in range(i + 1, head) for q in broken(lines[k]) if wide[-1][0].x0 - size < (q[0].x0 + q[-1].x1) / 2 < p[-1].x1 + size}) > 1 and not any(a_[0] - 2 < p[0].x0 < a_[1] and a_[0] > wide[-1][-1].x1 - 2 and 0 < a_[2] - mids[i] < 1.6 * size for a_ in across):
                    wide[-1] = wide[-1] + p
                else:
                    wide.append(p)
            parts = wide
        for p in parts:
            a, z = p[0].x0, p[-1].x1
            hit = [c for c in range(C) if min(z, ink[c][1]) - max(a, ink[c][0]) > min(3, .3 * (ink[c][1] - ink[c][0]))]
            if i < head and xs:                 # a title between two vertical lines covers all the columns between them
                bars = [x0 - 4] + [d[2] for d in down if d[0] - 1 < mids[i] < d[1] + 1] + [x1 + 4]
                lo, hi = max(v for v in bars if v < (a + z) / 2), min(v for v in bars if v > (a + z) / 2)
                band = [c for c in range(C) if lo - 2 < (ink[c][0] + ink[c][1]) / 2 < hi + 2]
                lone = sum(lo < (q[0].x0 + q[-1].x1) / 2 < hi for q in parts) == 1
                if len(band) > 1 and lone and any(sum(lo < (q[0].x0 + q[-1].x1) / 2 < hi for q in broken(lines[k])) > 1 for k in range(i + 1, head)) and not any(row[c] for c in band):
                    row[band[0]] = " ".join(w.text for w in p)
                    sp.append([band[0], len(band)])
                    continue
            if len(parts) == 1 and i >= head and C > 1 and n > 3:
                inside = where(a + 1) == where(z - 1)
                centred = abs((a + z) / 2 - (x0 + x1) / 2) < .06 * (x1 - x0) and a > ink[0][0] + size
                if centred or not inside and len(hit) > 1:
                    row[0] = " ".join(w.text for w in p)
                    sp.append([0, C])
                    continue
            if i < head and len(parts) == 1 and i + 1 < n and not row[0] and a > ink[0][0] + size and abs((a + z) / 2 - (x0 + x1) / 2) < .06 * (x1 - x0):
                row[0] = " ".join(w.text for w in p)
                sp.append([0, C])
                continue
            if len(hit) > 1 and i < head:
                under = [a_ for a_ in across if 0 < a_[2] - mids[i] < 1.6 * size and a_[0] - 3 < (a + z) / 2 < a_[1] + 3 and a_[1] - a_[0] < .93 * (x1 - x0)]
                later = [q for k in range(i + 1, head) for q in broken(lines[k]) if where((q[0].x0 + q[-1].x1) / 2) in hit]
                if under:
                    got = [k for k in range(C) if min(under[0][1], ink[k][1]) - max(under[0][0], ink[k][0]) > .5 * (ink[k][1] - ink[k][0])]
                    hit = got if len(got) > 1 else hit
                if under or len(later) > 1 or len(p) == 1 or len(p) < len(hit):
                    if not any(row[c] for c in hit):
                        row[hit[0]] = " ".join(w.text for w in p)
                        sp.append([hit[0], hit[-1] - hit[0] + 1])
                        continue
            if i >= head and len(hit) > 1 and len(p) > 2 and not any(LONE.match(w.text) for w in p) and not any(row[c] for c in hit) and len(parts) < C:
                row[hit[0]] = " ".join(w.text for w in p)
                sp.append([hit[0], hit[-1] - hit[0] + 1])
                continue
            crossed += i >= head and any(p[k].x1 - 1 < c < p[k + 1].x0 + 1 for k in range(len(p) - 1) for c in cuts if c not in sure)
            for w in p:
                c = where(mid(w))
                if i < head:                    # a title belongs to the column it stands over
                    over = [min(w.x1, ink[k][1]) - max(w.x0, ink[k][0]) for k in range(C)]
                    if max(over) > 0 and over[c] <= 0:
                        c = over.index(max(over))
                row[c] = f"{row[c]} {w.text}".strip()
        # A short line under a title says which columns it covers.
        if i < head:
            for c in range(C):
                if row[c] and not any(s[0] == c for s in sp):
                    p = next((p for p in parts if where((p[0].x0 + p[-1].x1) / 2) == c), None)
                    under = p and next((a for a in across if 0 < a[2] - mids[i] < 1.5 * size and a[0] - 2 < (p[0].x0 + p[-1].x1) / 2 < a[1] + 2 and a[1] - a[0] < .9 * (x1 - x0)), None)
                    if under:
                        hit = [k for k in range(C) if min(under[1], ink[k][1]) - max(under[0], ink[k][0]) > .5 * (ink[k][1] - ink[k][0])]
                        if len(hit) > 1 and hit[0] <= c <= hit[-1] and not any(row[k] for k in hit if k != c):
                            v, row[c] = row[c], ""
                            row[hit[0]] = v
                            sp.append([hit[0], len(hit)])
        grid.append(row)
        spans.append(sp)
    grid, spans, mids, lines, head = _bands(grid, spans, mids, lines, 0 if least == 1 else head, full, t, b)
    grid, spans, head = _join(grid, spans, head, mids, full, size, lines, ys, xs)
    held_by = lambda c: any(s[0] < c < s[0] + s[1] and s[1] < C for sp in spans for s in sp)
    keep = [c for c in range(C) if any(r[c] and not any(s[0] == c for s in sp) for r, sp in zip(grid, spans)) or held_by(c) and any(r[c] for r in grid)]
    if given:
        keep = list(range(C))
    if len(keep) < 2 or len(grid) < least:
        return None
    pos = {c: k for k, c in enumerate(keep)}
    out = [[r[c] for c in keep] for r in grid]
    sp2 = []
    for i, sp in enumerate(spans):
        for c, w in sp:
            got = [pos[k] for k in range(c, c + w) if k in pos]
            if got:
                if c not in pos or got[0] != pos[c]:
                    out[i][got[0]] = out[i][got[0]] or grid[i][c]
                if len(got) > 1:
                    sp2.append([i, got[0], 1, len(got)])
    held = sum(s[3] - 1 for s in sp2)
    filled = (sum(bool(c) for r in out for c in r) + held) / (len(out) * len(keep))
    return {"rows": out, "head": head, "spans": sp2, "cols": [round(c, 1) for c in cuts], "confidence": round(max(0, min(1, .25 + .75 * filled - .8 * crossed / n)), 2)}


def _names(r, lines, size):
    """True when a tight line is a row of short column names, not a sentence."""
    k = next(i for i, q in enumerate(lines) if q is r)
    mine = _phrases(r, .42 * size)
    rows = [q for q in lines[k + 1:k + 6] if any(LONE.match(w.text) for w in q)]
    if len(mine) < 3 or not rows:
        return False
    row = max(rows, key=lambda q: len(_phrases(q, .42 * size)))
    spots = [(p[0].x0, p[-1].x1) for p in _phrases(row, .42 * size)]
    return sum(any(abs((p[0].x0 + p[-1].x1) / 2 - (a + z) / 2) < 1.3 * size or abs(p[-1].x1 - z) < .4 * size or abs(p[0].x0 - a) < .4 * size for a, z in spots) for p in mine) >= .75 * len(mine)


def _cut_at(p, xs):
    """A vertical line ends a phrase."""
    out = [[p[0]]]
    for a, b in zip(p, p[1:]):
        if any(a.x1 - 1 < x < b.x0 + 1 for x in xs):
            out.append([b])
        else:
            out[-1].append(b)
    return out


def _real(cuts, lines, proof, head, sure, size):
    """Drop borders that only cut a phrase in two."""
    out = list(cuts)
    for c in list(cuts):
        if c in sure:
            continue
        k = out.index(c)
        lo, hi = out[k - 1] if k else -1e9, out[k + 1] if k + 1 < len(out) else 1e9
        gaps, alone, right = [], 0, 0
        for r in proof:
            left = [w for w in r if lo < (w.x0 + w.x1) / 2 < c]
            after = [w for w in r if c < (w.x0 + w.x1) / 2 < hi]
            right += bool(after)
            if left and after:
                gaps.append((after[0].x0 - left[-1].x1, LONE.match(after[0].text) or LONE.match(left[-1].text)))
            elif after:
                alone += 1
        own = any(c < (p[0].x0 + p[-1].x1) / 2 < hi and p[0].x0 > c - 1 for r in lines[:head] for p in _phrases(r, .42 * size))
        tight = gaps and all(g < .45 * size and not num for g, num in gaps)
        near = gaps and all(g < .95 * size and not num for g, num in gaps)
        if right and not alone and (tight and (not own or right < .5 * len(proof)) or near and not own):
            out.remove(c)
    return out


def _bands(grid, spans, mids, lines, head, full, t, b):
    """Rows closed by lines: a name on three lines beside one number is one row."""
    C = len(grid[0])
    edges = [y for y in full if y > (mids[head - 1] if head else 0)]
    edges = sorted({*([mids[head - 1] + 1] if head else [t - 5]), *edges, b + 5})
    G, S, M, L = grid[:head], spans[:head], mids[:head], lines[:head]
    for lo, hi in zip(edges, edges[1:]):
        k = [i for i in range(head, len(grid)) if lo < mids[i] < hi]
        if not k:
            continue
        per = [[grid[i][c] for i in k if grid[i][c]] for c in range(C)]
        most = [len(p) for p in per if p]
        numbers = max(sum(bool(LONE.match(v)) for v in p) for p in per)
        spot = [sum((w.top + w.bottom) / 2 for w in lines[i] if LONE.match(w.text)) / sum(bool(LONE.match(w.text)) for w in lines[i]) for i in k if any(LONE.match(w.text) for w in lines[i])]
        ends = [(w.top + w.bottom) / 2 for i in k for w in lines[i]]
        centred = not spot or abs(spot[0] - (min(ends) + max(ends)) / 2) < .22 * (max(ends) - min(ends))
        if 1 < len(k) < 7 and centred and not any(spans[i] for i in k) and numbers <= 1 and (numbers == 1 or len(edges) > 3) and len(most) > 1 and min(most) == 1 and max(most) > 1:
            G.append([_glue(p) for p in per])
            S.append([])
            M.append(sum(mids[i] for i in k) / len(k))
            L.append([w for i in k for w in lines[i]])
        else:
            for i in k:
                G.append(grid[i]); S.append(spans[i]); M.append(mids[i]); L.append(lines[i])
    return (G, S, M, L, head) if sum(map(len, L)) == sum(map(len, lines)) else (grid, spans, mids, lines, head)


def _join(grid, spans, head, mids, full, size, lines, ys, xs):
    """Put lines of one cell back together."""
    C = len(grid[0])
    gaps = [b - a for a, b in zip(mids, mids[1:])]
    tight = min((g for g in gaps if g > .6 * size), default=size)
    ruled = lambda i: any(mids[i - 1] < y < mids[i] for y in ys)
    out, sp = [], []
    # titles: every line without a title over several columns joins the one before
    h = 0
    for i in range(head):
        wide = spans[i] or (out and sp[-1])
        if out and not wide and not (ruled(i) and any(mids[i - 1] < y < mids[i] for y in full)):
            out[-1] = [_glue([a, c]) for a, c in zip(out[-1], grid[i])]
        elif out and not spans[i] and sp[-1] and all(not (grid[i][c] and out[-1][c]) for c in range(C)) and not ruled(i) and gaps[i - 1] < .9 * size:
            out[-1] = [a or c for a, c in zip(out[-1], grid[i])]      # titles set half a line lower
        else:
            out.append(grid[i][:])
            sp.append(spans[i][:])
            h += 1
    even = statistics.median(gaps[head:]) if len(gaps) > head else tight
    apart = max(gaps[head:], default=0) > 1.18 * tight
    for i in range(head, len(grid)):
        row, prev = grid[i], out[-1] if len(out) > h else None
        has = [c for c in range(C) if row[c]]
        join = False
        if prev and has and not spans[i] and not sp[-1] and not ruled(i):
            up = [c for c in range(C) if prev[c]]
            gap = gaps[i - 1]
            words_only = not any(LONE.match(row[c]) or c and re.match(r"[\[(]?[-+−]?[.\d]", row[c]) for c in has)
            inside = set(has) <= set(up) or len(has) < .7 * C and gap < 1.05 * tight
            after = gaps[i] if i < len(gaps) else 99
            low = all(re.match(r"[a-zà-ÿ(\[&+/,;]|[\d.]+\)", row[c]) or row[c][:1].isdigit() is False and prev[c][-1:] in ",-–/&+(:;" for c in has)
            small = max(w.size for w in lines[i]) < .8 * size and gap < .95 * size
            half = has[0] == 0 and up == [0] and len(has) > 1 and _between(lines[i - 1], lines[i], size)
            if small or half:
                join = True
            elif words_only and inside and gap < 1.08 * tight and (0 not in has or has == [0]) and not re.match(r"\(?[\dA-Za-z][.)] ", row[has[0]] + " "):
                join = low and len(has) < C or apart and len(has) < C and (gap < .88 * even or after > 1.18 * gap or gap < .9 * max(gaps[head:]))
        if join:
            out[-1] = [_glue([a, c]) for a, c in zip(out[-1], row)]
        else:
            out.append(row[:])
            sp.append(spans[i][:])
    # A name set in the middle of its rows, with the first rows empty beside it, stays where it is printed.
    return out, sp, h


def _between(above, line, size):
    """True when the numbers of a row stand halfway between the two lines of its name."""
    m = lambda ws: sum((w.top + w.bottom) / 2 for w in ws) / len(ws)
    numbers = [w for w in line if LONE.match(w.text) or re.match(r"[\d.–-]+/[\d.]+$", w.text)]
    name = [w for w in line if w not in numbers and w.x0 < min((q.x0 for q in numbers), default=0)]
    return bool(numbers and name) and m(name) - m(numbers) > .2 * size and abs((m(above) + m(name)) / 2 - m(numbers)) < .2 * size


def _finish(t, rtl):
    if t["rows"] and (rtl if rtl is not None else sum(bool(re.search("[\u0600-\u06ff]", c)) for r in t["rows"] for c in r) > .4 * sum(bool(c) for r in t["rows"] for c in r)):
        n = len(t["rows"][0])                   # Arabic tables are read from the right
        t["rows"] = [r[::-1] for r in t["rows"]]
        t["spans"] = [[r, n - c - w, h, w] for r, c, h, w in t["spans"]]
        for r, c, h, w in t["spans"]:           # the text of a merged cell sits in its first column
            row = t["rows"][r]
            v = next((row[k] for k in range(c, c + w) if row[k]), "")
            for k in range(c, c + w):
                row[k] = ""
            row[c] = v
        t["rtl"] = True
    t.pop("lines", None)
    return t


def after(first: dict, more: dict) -> dict:
    """Add the second page of a table to the first one."""
    a, b = first["rows"], more["rows"]
    if not a or not b or len(a[0]) != len(b[0]):
        return first
    skip = 0
    while skip < min(first["head"], len(b)) and a[skip] == b[skip]:
        skip += 1
    n = len(a) - skip
    return {**first, "rows": a + b[skip:], "spans": first["spans"] + [[r + n, c, h, w] for r, c, h, w in more["spans"] if r >= skip], "confidence": min(first["confidence"], more["confidence"])}
