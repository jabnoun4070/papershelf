"""Tables that nobody announced with a caption: they are found by their lines, in files and in scans.

In a scan every cell is cut out and read alone, because a page reader mixes the cells of a row.
"""
from __future__ import annotations

import re
import statistics
import tempfile

import numpy as np
from PIL import Image

from . import ocr
from .cells import _covered, _finish, _group, _squeeze, read_table

ARABIC = re.compile("[\u0621-\u064a]")


def _nets(across, down, tol=3.0):
    """Groups of lines that touch each other: (across, down) for each table."""
    lines = [("h", a) for a in across] + [("v", d) for d in down]
    up = list(range(len(lines)))

    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    vs = sorted(((d[2], len(across) + k) for k, d in enumerate(down)))
    xs = np.array([v[0] for v in vs]) if vs else np.zeros(0)
    for k, (a, b, y) in enumerate(across):
        for j in range(np.searchsorted(xs, a - tol), np.searchsorted(xs, b + tol)):
            i = vs[j][1]
            d = lines[i][1]
            if d[0] - tol <= y <= d[1] + tol:
                p, q = root(k), root(i)
                if p != q:
                    up[p] = q
    out: dict = {}
    for i, (k, s) in enumerate(lines):
        out.setdefault(root(i), ([], []))[k == "v"].append(s)
    return [(h, v) for h, v in out.values() if len(h) > 2 and len(v) > 2]


def _box(h, v):
    return min(min(a[0] for a in h), min(d[2] for d in v)), min(a[2] for a in h), max(max(a[1] for a in h), max(d[2] for d in v)), max(a[2] for a in h)


def find_grids(pg, taken) -> list[dict]:
    """Tables with a line around the cells and no caption."""
    if not 6 < len(pg.drawings) < 4000 or not pg.lines:
        return []
    across, down = [], []
    for d in pg.drawings:
        w, h = d.x1 - d.x0, d.bottom - d.top
        if h < 2.5 and w > 8:
            across.append((d.x0, d.x1, (d.top + d.bottom) / 2))
        elif w < 2.5 and h > 5:
            down.append((d.top, d.bottom, (d.x0 + d.x1) / 2))
        elif d.kind == "path" and w > 12 and h > 7 and w * h < .5 * pg.width * pg.height:
            across += [(d.x0, d.x1, d.top), (d.x0, d.x1, d.bottom)]
            down += [(d.top, d.bottom, d.x0), (d.top, d.bottom, d.x1)]
    if len(across) + len(down) > 6000:
        return []
    out, nets = [], []
    for h, v in sorted(_nets(across, down), key=lambda n: _box(*n)[1]):     # one table drawn in bands
        box = _box(h, v)
        old = next((n for n in nets if abs(n[0][0] - box[0]) < 4 and abs(n[0][2] - box[2]) < 4 and -2 < box[1] - n[0][3] < 15 * 1.6
                    and not any(n[0][3] + 1 < (a.top + a.bottom) / 2 < box[1] - 1 and len(a.text) > 60 for a in pg.lines)), None)
        if old and len(_group([d[2] for d in v], 2.5)) == len(_group([d[2] for d in old[2]], 2.5)):
            old[1] += h
            old[2] += v
            old[0] = _box(old[1], old[2])
        else:
            nets.append([box, h, v])
    for box, h, v in nets:
        if box[2] - box[0] < 70 or box[3] - box[1] < 18 or len(_group([a[2] for a in h], 2.5)) < 3 or len(_group([d[2] for d in v], 2.5)) < 3:
            continue
        if any(min(box[2], t[2]) - max(box[0], t[0]) > 5 and min(box[3], t[3]) - max(box[1], t[1]) > 5 for t in taken + [o["box"] for o in out]):
            continue
        t = read_table(pg, box)
        if _good(t):
            out.append({"page": pg.number, "box": tuple(round(x, 1) for x in box), "table": t})
    return sorted(out, key=lambda t: (t["box"][1], t["box"][0]))


def _good(t):
    r = t["rows"]
    if len(r) < 2 or len(r[0]) < 2 or len(r) * len(r[0]) < 6 or len(r[0]) > 40:
        return False
    said = [c for row in r for c in row if c]
    room = len(r) * len(r[0]) - sum(s[2] * s[3] - 1 for s in t["spans"])
    rows = sum(sum(bool(c) for c in row) > 1 for row in r)
    return len(said) >= .5 * room and rows >= .5 * len(r) and statistics.median(len(c) for c in said) < 70 and sum(len(c) > 260 for c in said) <= max(1, .1 * len(said))


def _runs(mask, least):
    """Straight strokes of a mask as (from, to, place), one for each thick line."""
    got: list[list] = []
    live: list[list] = []
    for y in np.flatnonzero(mask.any(1)):
        d = np.diff(np.pad(mask[y], 1).astype(np.int8))
        now = []
        for a, b in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)):
            if b - a < least:
                continue
            old = next((s for s in live if y - s[3] <= 3 and min(b, s[1]) - max(a, s[0]) > .5 * min(b - a, s[1] - s[0])), None)
            if old:
                old[0], old[1], old[3] = min(old[0], a), max(old[1], b), y
                now.append(old)
            else:
                s = [a, b, y, y]
                got.append(s)
                now.append(s)
        live = [s for s in live if y - s[3] <= 3 and s not in now] + now
    return [(int(a), int(b), (t + u) / 2) for a, b, t, u in got if u - t < 26]


def scan_grids(pdf, index, lang, only=None) -> list[dict]:
    """The tables of a scanned page, each cell read alone."""
    page = pdf[index]
    w, h = page.get_size()
    s = min(300 / 72, 3600 / max(w, h))
    im = page.render(scale=s).to_pil().convert("RGB")
    page.close()
    dark = Image.fromarray(np.asarray(im).min(2))
    if ocr._uneven(im):
        dark = ocr._even_light(dark)
    lean = ocr._tilt(dark)
    if lean:
        dark = dark.rotate(lean, resample=Image.BICUBIC, fillcolor=255)
    g = np.asarray(dark)
    ink = g < (190 if np.percentile(g, 40) > 225 else 160)      # lines are often lighter than letters
    long_h, long_v = ocr._long(ink, int(26 * s)), ocr._long(ink.T, int(17 * s))
    across, down = _runs(long_h, 26 * s), _runs(long_v, 17 * s)
    down = [(a, b, x) for a, b, x in down]
    if len(across) < 3 or len(down) < 3 or len(across) + len(down) > 3000:
        return []
    # Broken strokes on one line are one line.
    across, down = _mend(across, 14 * s), _mend(down, 14 * s)
    out = []
    for hs, vs in _nets(across, down, 3.2 * s):
        x0, t, x1, b = _box(hs, vs)
        if x1 - x0 < 70 * s or b - t < 18 * s:
            continue
        if only and (x0 / s < only[0] - 25 or x1 / s > only[2] + 25 or t / s < only[1] - 25 or b / s > only[3] + 25):
            continue
        cells = _layout(hs, vs, (x0, t, x1, b), s)
        if not cells or len(cells["at"]) > 1500 or len(cells["at"]) < 6:
            continue
        got = _read(dark, g, cells, s, lang)
        if got and _good(got):
            pts = [(x0, t), (x1, t), (x0, b), (x1, b)]
            if lean:
                a, cx, cy = np.radians(lean), g.shape[1] / 2, g.shape[0] / 2
                pts = [((x - cx) * np.cos(a) - (y - cy) * np.sin(a) + cx, (x - cx) * np.sin(a) + (y - cy) * np.cos(a) + cy) for x, y in pts]
            xs, ys = [p[0] / s for p in pts], [p[1] / s for p in pts]
            out.append({"page": index + 1, "box": (round(float(min(xs)), 1), round(float(min(ys)), 1), round(float(max(xs)), 1), round(float(max(ys)), 1)), "table": got})
    return sorted(out, key=lambda t: t["box"][1])


def _mend(lines, gap):
    out: list[list] = []
    for a, b, y in sorted(lines, key=lambda q: (round(q[2] / 6), q[0])):
        old = next((o for o in out if abs(o[2] - y) < 5 and a - o[1] < gap and o[0] - b < gap), None)
        if old:
            old[0], old[1] = min(old[0], a), max(old[1], b)
        else:
            out.append([a, b, y])
    return [tuple(o) for o in out]


def _layout(hs, vs, box, s):
    x0, t, x1, b = box
    X, Y = _group([d[2] for d in vs], 3 * s), _group([a[2] for a in hs], 2.4 * s)
    X, Y = [x for x in X], [y for y in Y]
    R, C = len(Y) - 1, len(X) - 1
    if R < 2 or C < 1 or R > 200 or C > 40:
        return None
    wall = lambda x, lo, hi: _covered([(d[0], d[1]) for d in vs if abs(d[2] - x) < 3.4 * s], lo + 1.5 * s, hi - 1.5 * s) > .5
    floor = lambda y, lo, hi: _covered([(a[0], a[1]) for a in hs if abs(a[2] - y) < 2.8 * s], lo + 1.5 * s, hi - 1.5 * s) > .5
    seen, at = set(), []
    for r in range(R):
        for c in range(C):
            if (r, c) in seen:
                continue
            c2, r2 = c, r
            while c2 + 1 < C and not wall(X[c2 + 1], Y[r], Y[r + 1]) and (r, c2 + 1) not in seen:
                c2 += 1
            while r2 + 1 < R and all(not floor(Y[r2 + 1], X[k], X[k + 1]) for k in range(c, c2 + 1)) and (r2 + 1, c) not in seen:
                r2 += 1
            seen |= {(i, k) for i in range(r, r2 + 1) for k in range(c, c2 + 1)}
            at.append((r, c, r2 - r + 1, c2 - c + 1, X[c], Y[r], X[c2 + 1], Y[r2 + 1]))
    return {"at": at, "R": R, "C": C}


FULL = r"\d{4}/\d\d/\d\d"


def _days(v):
    """Dates of an Arabic page: from the first to the last, and the short days before the full date."""
    m = re.fullmatch(f"({FULL}) - ({FULL})", v)
    if m:
        return v if m[1] <= m[2] else f"{m[2]} - {m[1]}"
    m = re.fullmatch(rf"({FULL})((?:[ ,]*\d?[ ,]*\d\d)+)", v)
    if m:                                       # "15 and 16": the Arabic "and" looks like a 5 or a comma
        return " و ".join(re.findall(r"(\d\d)(?![\d])", m[2])[::-1] + [m[1]])
    return v


def _read(dark, g, cells, s, lang):
    """Put the cells under each other in one tall picture and read that once in each language."""
    pad, room = int(1.6 * s), int(9 * s)
    parts, y = [], room
    for k, (r, c, h, w, x0, t, x1, b) in enumerate(cells["at"]):
        box = [int(x0) + pad, int(t) + pad, int(x1) - pad, int(b) - pad]
        if box[2] - box[0] < 4 * s or box[3] - box[1] < 4 * s:
            continue
        a = g[box[1]:box[3], box[0]:box[2]] < 150
        # what is left of the lines at the edge of the cell
        rows, cols = a.mean(1), a.mean(0)
        e = int(2.2 * s)
        top = next((i for i in range(e, 0, -1) if rows[i - 1] > .6), 0)
        low = next((i for i in range(e, 0, -1) if rows[-i] > .6), 0)
        left = next((i for i in range(e, 0, -1) if cols[i - 1] > .6), 0)
        right = next((i for i in range(e, 0, -1) if cols[-i] > .6), 0)
        box = [box[0] + left, box[1] + top, box[2] - right, box[3] - low]
        a = g[box[1]:box[3], box[0]:box[2]] < 150
        if a.sum() < 1.6 * s * s:
            continue
        ys, xs = np.flatnonzero(a.sum(1) > 1), np.flatnonzero(a.sum(0) > 1)
        if not len(ys) or not len(xs):
            continue
        box = [box[0] + max(xs[0] - 4, 0), box[1] + max(ys[0] - 4, 0), box[0] + xs[-1] + 5, box[1] + ys[-1] + 5]
        parts.append((k, box, y))
        y += box[3] - box[1] + room
    if not parts:
        return None
    wide = max(b[2] - b[0] for _, b, _ in parts) + 2 * room
    tall = Image.new("L", (wide, y), 255)
    arabic = "ara" in lang.split("+")
    for _, b, top in parts:
        tall.paste(dark.crop(b), (wide - room - (b[2] - b[0]) if arabic else room, top))
    said: dict = {}
    dpi = int(72 * s)
    latin = "+".join(x for x in lang.split("+") if x != "ara")
    with tempfile.TemporaryDirectory() as tmp:
        tall.save(f"{tmp}/c.png", dpi=(dpi, dpi))

        def go(name, use, *more):
            ocr._run(f"{tmp}/c.png", f"{tmp}/{name}", use, dpi, "6", ("-c", "tessedit_create_tsv=1", *more))
            got: dict = {}
            for w in ocr._words(f"{tmp}/{name}.tsv"):
                mid = (w[1] + w[3]) / 2
                k = next((k for k, b, top in parts if top - room / 2 < mid < top + b[3] - b[1] + room / 2), None)
                if k is not None and re.search(r"\w|[%+×✓✗—–-]", w[4]):
                    got.setdefault(k, []).append(w)
            return got
        first = go("a", "ara" if arabic else latin or "eng")
        numbers = go("n", "eng", "-c", "tessedit_char_whitelist=0123456789/-.,:%()+ ") if "eng" in ocr.languages() else {}
        second = go("l", latin) if arabic and latin else {}
    text = lambda ws: " ".join(w[4] for w in sorted(ws, key=lambda w: (w[8], -w[2] if ARABIC.search("".join(q[4] for q in ws)) else w[0])))
    sure = lambda ws: sum(w[5] * len(w[4]) for w in ws) / max(1, sum(len(w[4]) for w in ws)) if ws else 0
    doubt, figures = set(), {}
    for k, _, _ in parts:                       # a column of numbers: there, "{2" is a 12
        figures.setdefault(cells["at"][k][1], []).append(bool(re.fullmatch(r"[\d\s.,/%+-]+", text(first.get(k, [])) or "-")) and k in first)
    for k, b, top in parts:
        a, n, l = first.get(k, []), numbers.get(k, []), second.get(k, [])
        pick = a
        letters = len(re.findall(r"[^\W\d_]", text(a)))
        num = text(n)
        if arabic:
            if l and (sure(l) > max(80, sure(a) + 12)) and len(re.findall("[A-Za-zÀ-ÿ]", text(l))) > 2:
                pick, letters = l, 9
            elif letters < 4 and n:
                pick = n
        elif letters < 2 and n and (sure(n) > sure(a) - 5 or sum(figures[cells["at"][k][1]]) > 1 and re.search(r"[^\d\s.,/%+-]", text(a))):
            pick = n
        v = text(pick)
        if pick is n:
            v = re.sub(r"\s*([/:-])\s*", r"\1", num).strip(" .,:-")
            v = re.sub(r"(\d{4}/\d\d/\d\d|\d\d/\d\d/\d{4})-?\s*(?=\d\d(?:\d\d)?/\d\d)", r"\1 - ", v)      # "from - to": the dash is often lost
            if arabic:
                v = _days(v)
        said[k] = re.sub(r"\s+", " ", v).strip(" |_~")
        if v and sure(pick) < 60 or not v:
            doubt.add(k)
    grid = [["" for _ in range(cells["C"])] for _ in range(cells["R"])]
    spans, low = [], []
    for k, (r, c, h, w, *_rest) in enumerate(cells["at"]):
        grid[r][c] = said.get(k, "")
        if h > 1 or w > 1:
            spans.append([r, c, h, w])
        if k in doubt:
            low.append("\u0001")
            grid[r][c] += "\u0001"              # travels with the cell while rows and columns are put in order
    grid, spans = _squeeze(grid, spans)
    if len(grid) < 2 or len(grid[0]) < 2:
        return None
    head = next((i for i, row in enumerate(grid) if any(re.match(r"[\d/.,:%-]+$", v.strip("\u0001")) for v in row)), 1)
    t = _finish({"rows": grid, "head": head if 0 < head < 4 else 1, "spans": spans, "confidence": .7}, None)
    t["doubt"] = [[r, c] for r, row in enumerate(t["rows"]) for c, v in enumerate(row) if "\u0001" in v]
    t["rows"] = [[v.replace("\u0001", "") for v in row] for row in t["rows"]]
    n = sum(bool(v) for row in t["rows"] for v in row)
    t["confidence"] = round(max(0, 1 - len(t["doubt"]) / max(1, n)), 2)
    return t
