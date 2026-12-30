"""From a photo to a document: tables with straight lines and real cells, formulas that are set again, figures in one piece, and the places to check.

Works on what `remake` finds. A table is found by its cells: the holes in a net of ink. So it may be bent by the paper or cut by a shadow.
"""
from __future__ import annotations

import re

import numpy as np

SIGNS = re.compile(r"[\]\[(){}∞∈≤≥≠=+×·√]")

LIKE = re.compile(r"\blim\b|\b[a-zA-Z]\s?\([^)]{1,8}\)\s*[=<>≤≥]|[∫√∑∞]|\d\s*[a-z]\s*[²³]|\b[a-z]\s*[=<>≤≥]\s*-?\d")          # a page with formulas


# ---------- tables ----------
def _steps(v, tol) -> list[float]:
    """Places that belong to one line of the net: their middle."""
    v, out = sorted(v), []
    for x in v:
        if out and x - out[-1][-1] < tol:
            out[-1].append(x)
        else:
            out.append([x])
    return [float(np.mean(g)) for g in out]


def _near(v, x) -> int:
    return int(np.argmin([abs(a - x) for a in v]))


def ruling(I, size) -> np.ndarray:
    """The straight ruling lines of a page that a program made: level ones much longer than a word, and the upright ones that meet them. 1 where they are."""
    import cv2
    sharp = (I > 90).astype(np.uint8)
    flat_ = cv2.morphologyEx(sharp, cv2.MORPH_OPEN, np.ones((1, int(6 * size)), np.uint8))
    tall_ = cv2.morphologyEx(sharp, cv2.MORPH_OPEN, np.ones((int(1.25 * size), 1), np.uint8))
    _, tl, _, _ = cv2.connectedComponentsWithStats(tall_)
    both = flat_ | np.isin(tl, np.setdiff1d(np.unique(tl[cv2.dilate(flat_, np.ones((7, 7), np.uint8)) > 0]), [0])).astype(np.uint8)
    _, bl, st, _ = cv2.connectedComponentsWithStats(both)
    return np.isin(bl, [n for n in range(1, len(st)) if st[n][3] > 1.2 * size]).astype(np.uint8)      # an underline stands alone and stays


def rows_ruled(I, size) -> np.ndarray:
    """Only the ruling lines of tables with room for words in their cells: the net of a graph and its axes are none."""
    import cv2
    net = ruling(I, size)
    _, lab, st, _ = cv2.connectedComponentsWithStats(net)
    keep = []
    for n in range(1, len(st)):
        x, y, w, h, _ = st[n]
        one = (lab[y:y + h, x:x + w] == n).astype(np.uint8)
        _, hole, hs, _ = cv2.connectedComponentsWithStats(1 - one, connectivity=4)
        inside = [v for v in hs[1:] if v[0] > 0 and v[1] > 0 and v[0] + v[2] < w and v[1] + v[3] < h and v[4] > .3 * size ** 2]
        if len(inside) > 1 and sum(v[3] > 1.2 * size and v[2] > 4 * size for v in inside) > .7 * len(inside):
            keep.append(n)
    return np.isin(lab, keep).astype(np.uint8)


def tables(I, lines, size, taken=()) -> tuple[list[dict], np.ndarray]:
    """The tables with lines around their cells, and the ink without those lines.
    A table: {xs, ys, cells: [{r0, c0, r1, c1, box, top, low}], sw, box}. `top` and `low` are the bent edges, column by column."""
    import cv2
    H, W = I.shape
    m = (I > 52).astype(np.uint8)
    for b in taken:
        m[max(0, int(b[1])):int(b[3]) + 1, max(0, int(b[0])):int(b[2]) + 1] = 0
    g = max(3, int(.42 * size)) | 1
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)))
    out, bare = [], I
    for i in range(1, n):
        x, y, w, h, ar = [int(v) for v in st[i]]
        if w < 7 * size or h < 1.5 * size or ar > .5 * w * h:
            continue
        net = (lab[y:y + h, x:x + w] == i).astype(np.uint8)
        # what is not long is a letter that touches the line
        long = cv2.morphologyEx(net, cv2.MORPH_OPEN, np.ones((1, max(9, int(1.3 * size))), np.uint8)) | cv2.morphologyEx(net, cv2.MORPH_OPEN, np.ones((max(9, int(1.5 * size)), 1), np.uint8))
        # a line that the paper bends is short in every straight piece: long and thin pieces of what is left belong to the net
        k, rest, rs, _ = cv2.connectedComponentsWithStats(net & (1 - cv2.dilate(long, np.ones((3, 3), np.uint8))))
        for j in range(1, k):
            cw, ch, ca = int(rs[j][2]), int(rs[j][3]), int(rs[j][4])
            if max(cw, ch) > 1.1 * size and ca < .34 * max(cw, ch) * size * .6:
                long[rest == j] = 1
        def grid(ground, rules):
            shut = cv2.copyMakeBorder(ground | cv2.morphologyEx(rules, cv2.MORPH_CLOSE, np.ones((g, g), np.uint8)), 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
            k, holes, hs, _ = cv2.connectedComponentsWithStats(1 - shut, connectivity=4)
            cells = []
            for j in range(1, k):
                a, b, cw, ch, ca = [int(v) for v in hs[j]]
                if a == 0 or b == 0 or a + cw >= w + 2 or b + ch >= h + 2 or cw < .9 * size or ch < .8 * size or ca < .8 * size * size:
                    continue
                q = holes[b:b + ch, a:a + cw] == j
                cols, rows = np.flatnonzero(q.any(0)), np.flatnonzero(q.any(1))
                top, low = q.argmax(0).astype(float), ch - q[::-1].argmax(0).astype(float)
                left, right = q.argmax(1).astype(float), cw - q[:, ::-1].argmax(1).astype(float)
                mid = slice(len(cols) // 8, max(len(cols) // 8 + 1, len(cols) - len(cols) // 8))
                t, lo = float(np.median(top[mid])), float(np.median(low[mid]))
                mir = slice(len(rows) // 8, max(len(rows) // 8 + 1, len(rows) - len(rows) // 8))
                le, ri = float(np.median(left[mir])), float(np.median(right[mir]))
                if ri - le < .7 * size or lo - t < .6 * size:
                    continue
                fill = ca / max(1.0, (ri - le) * (lo - t))
                cells.append({"box": [x + a - 1 + le, y + b - 1 + t, x + a - 1 + ri, y + b - 1 + lo], "x": x + a - 1, "top": y + b - 1 + top, "low": y + b - 1 + low, "fill": fill})
            even = [c for c in cells if .78 < c["fill"] < 1.3]
            if len(even) > 4 and len(even) >= .6 * len(cells):       # a star or a stamp that hangs on a table is not one of its cells
                cells = even
            if len(cells) < 2 or np.mean([.78 < c["fill"] < 1.3 for c in cells]) < .8:
                return None
            said = sum(any(c["box"][0] - 4 < (ln.box[0] + ln.box[2]) / 2 < c["box"][2] + 4 and c["box"][1] - .3 * size < (ln.box[1] + ln.box[3]) / 2 < c["box"][3] + .3 * size for ln in lines) for c in cells)
            if said < .34 * len(cells) or said < 2 and len(cells) < 4:
                return None                            # a drawing, not a table
            wide, high = min(c["box"][2] - c["box"][0] for c in cells), min(c["box"][3] - c["box"][1] for c in cells)
            xs = _steps([v for c in cells for v in (c["box"][0], c["box"][2])], max(.55 * size, .3 * wide))
            ys = _steps([v for c in cells for v in (c["box"][1], c["box"][3])], max(.55 * size, .3 * high))
            for c in cells:
                c["c0"], c["c1"], c["r0"], c["r1"] = _near(xs, c["box"][0]), _near(xs, c["box"][2]), _near(ys, c["box"][1]), _near(ys, c["box"][3])
            used = {}
            good = all(c["c1"] > c["c0"] and c["r1"] > c["r0"] for c in cells)
            for c in cells if good else ():
                for r in range(c["r0"], c["r1"]):
                    for q in range(c["c0"], c["c1"]):
                        good = good and (r, q) not in used
                        used[r, q] = 1
            if not good or len(used) < .8 * (len(xs) - 1) * (len(ys) - 1):
                return None
            return cells, xs, ys, used

        first = long
        got = grid(net, long)
        if not got:                             # where words touch the lines of a low row, only lines much longer than a word are looked at
            rules = ruling(I[y:y + h, x:x + w], size)
            got = grid(np.zeros_like(net), rules)
            if got:
                long = rules
        if not got:
            continue
        cells, xs, ys, used = got
        # white words on a dark cell can look like a line across it: the part that is left over belongs to the cell under it, or above
        for c in cells:
            while c["r0"] and all((c["r0"] - 1, q) not in used for q in range(c["c0"], c["c1"])):
                c["r0"] -= 1
                used.update({(c["r0"], q): 1 for q in range(c["c0"], c["c1"])})
                c["box"][1] = ys[c["r0"]]
                c["top"] = np.minimum(c["top"], ys[c["r0"]])
        for c in cells:
            while c["r1"] < len(ys) - 1 and all((c["r1"], q) not in used for q in range(c["c0"], c["c1"])):
                used.update({(c["r1"], q): 1 for q in range(c["c0"], c["c1"])})
                c["r1"] += 1
                c["box"][3] = ys[c["r1"]]
                c["low"] = np.maximum(c["low"], ys[c["r1"]])
        for r in reversed(range(1, len(ys) - 1)):
            if not any(r in (c["r0"], c["r1"]) for c in cells):
                del ys[r]
                for c in cells:
                    c["r0"], c["r1"] = c["r0"] - (c["r0"] > r), c["r1"] - (c["r1"] > r)
        end = min(c["box"][3] for c in cells if c["r1"] == len(ys) - 1)     # nothing under the table is covered
        rows = [np.median([c["box"][3] - c["box"][1] for c in cells if c["r0"] == r and c["r1"] == r + 1] or [ys[r + 1] - ys[r]]) for r in range(len(ys) - 1)]
        for r in reversed(range(len(rows))) if long is first else ():
            ys[r + 1], end = float(end), end - rows[r]
            ys[0] = float(end)
        thick = .9 * float(long.sum()) / max(1.0, len(ys) * (xs[-1] - xs[0]) + len(xs) * (ys[-1] - ys[0]))
        if bare is I:
            bare = I.copy()
        zone = cv2.dilate(long, np.ones((5, 5), np.uint8)) > 0
        if long is not first:                   # lines beside the cells are drawn by themselves
            t = max(4, int(.3 * size))
            zone[:max(0, int(ys[0]) - y - t)] = zone[int(ys[-1]) - y + t:] = False
        bare[y:y + h, x:x + w][zone] = 0
        out.append({"xs": xs, "ys": ys, "cells": cells, "sw": float(max(1.0, min(thick, .22 * size))), "box": [x, y, x + w, y + h], "tone": float(np.percentile(I[y:y + h, x:x + w][long > 0], 70))})
    return out, bare


def cells_of(found, lines, size) -> None:
    """Each line inside a table learns its cell."""
    for n, t in enumerate(found):
        for ln in lines:
            cx, cy = (ln.box[0] + ln.box[2]) / 2, (ln.box[1] + ln.box[3]) / 2
            best = None
            for k, c in enumerate(t["cells"]):
                b = c["box"]
                col = int(np.clip(cx - c["x"], 0, len(c["top"]) - 1))
                if b[0] - .4 * size < cx < b[2] + .4 * size and c["top"][col] - .35 * size < cy < c["low"][col] + .35 * size:
                    d = abs(cx - (b[0] + b[2]) / 2) / (b[2] - b[0]) + abs(cy - (b[1] + b[3]) / 2) / (b[3] - b[1])
                    if best is None or d < best[0]:
                        best = (d, k)
            if best is not None:
                ln.cell = (n, best[1])


def straighten(found, lines) -> None:
    """The words of a table move as if it had always been straight."""
    for ln in lines:
        if not getattr(ln, "cell", None):
            continue
        t = found[ln.cell[0]]
        c = t["cells"][ln.cell[1]]
        X0, X1, Y0, Y1, b = t["xs"][c["c0"]], t["xs"][c["c1"]], t["ys"][c["r0"]], t["ys"][c["r1"]], c["box"]
        kx = min(1.03, (X1 - X0) / max(1.0, b[2] - b[0]))
        i = int(np.clip((ln.box[0] + ln.box[2]) / 2 - c["x"], 0, len(c["top"]) - 1))
        near = slice(max(0, i - 12), i + 13)
        a, z = float(np.median(c["top"][near])), float(np.median(c["low"][near]))
        if z - a < 4:
            a, z = b[1], b[3]
        base = Y0 + (ln.base - a) * min(1.04, (Y1 - Y0) / (z - a))
        px = lambda x: int(round(X0 + (x - b[0]) * kx))
        for w in ln.words:
            x0, y0, x1, y1 = w.at
            w.at = [px(x0), int(round(base - (ln.base - y0))), px(x1), int(round(base + (y1 - ln.base)))]
        ln.under = [[px(u[0]), int(round(base + u[1] - ln.base)), px(u[2]), int(round(base + u[3] - ln.base)), *u[4:]] for u in ln.under]
        ln.base = base


# ---------- formulas inside their lines ----------
def without_formulas(lines, forms) -> list:
    """The words that a formula says better leave their line. A word that holds the end of a word and the start of a formula is cut."""
    left = []
    for ln in lines:
        words = []
        for w in ln.words:
            x0, y0, x1, y1 = w.at
            hit = None
            for f in forms:
                b = f["box"]
                over = min(x1, b[2]) - max(x0, b[0])
                if over > 0 and min(y1, b[3]) - max(y0, b[1]) > .35 * (y1 - y0) and over > .3 * (x1 - x0):
                    hit = f
                    break
            if hit is None:
                words.append(w)
                continue
            m = SIGNS.search(w.t)
            if hit.get("said") and m and m.start() > 1 and re.search(r"[^\W\d_]{2}|[^\W\d_]$", w.t[:m.start()]) and x0 >= hit["box"][0] - 3:
                cut = int(x0 + (x1 - x0) * m.start() / len(w.t))
                w.t, w.at = w.t[:m.start()], [x0, y0, cut, y1]
                hit["box"] = [cut + 1, *hit["box"][1:]]
                words.append(w)
        ln.words = words
        if words:
            left.append(ln)
    return left


def _tokens(line, font_size) -> list[dict]:
    """The words of a finished line with their style and place."""
    out = []
    n = 0
    for r in line["runs"]:
        for t in r["t"].split():
            a = line["at"][n] if n < len(line["at"]) else [line["x"], 0, line["x"]]
            out.append({"t": t, "s": {k: r[k] for k in ("b", "i", "u") if r.get(k)}, "x0": a[0], "sp": a[1], "x1": a[2] if len(a) > 2 else a[0] + .5 * font_size * len(t)})
            n += 1
    return out


def _line(tokens, y, item=None) -> dict:
    runs, at = [], []
    if item:                                    # the words keep the width they were printed with, in the size of their new line
        from .remake import font
        for q in tokens:
            if "f" not in q and len(q["t"]) > 1:
                g = font(item["font"], q["s"].get("b", 0), q["s"].get("i", 0)).getbbox(q["t"], anchor="ls")
                more = ((q["x1"] - q["x0"]) / item["stretch"] - (g[2] - g[0]) * item["size"] / 64) / (len(q["t"]) - 1)
                q["sp"] = round(min(.12, max(-.06, more / item["size"])) * item["size"], 3)
    for q in tokens:
        if "f" in q:
            runs.append({k: q[k] for k in ("f", "w", "h", "s", "d", "c") if k in q})
        elif runs and "t" in runs[-1] and {k: v for k, v in runs[-1].items() if k != "t"} == q["s"]:
            runs[-1]["t"] += " " + q["t"]
        else:
            runs.append({"t": q["t"], **q["s"]})
        at.append([round(q["x0"], 2), q.get("sp", 0), round(q["x1"], 2)])
    for a, b in zip(runs, runs[1:]):            # a blank between two pieces, but none before a full stop
        if "t" in a and not ("t" in b and re.match(r"[.,;:)]", b["t"])):
            a["t"] += " "
    return {"x": round(tokens[0]["x0"], 2), "y": round(y, 2), "w": round(tokens[-1]["x1"] - tokens[0]["x0"], 2), "runs": runs, "at": at}


def join(items, forms, size, font, colour) -> None:
    """Formulas take their place between the words. forms: {tex, box (points), sure, d, end}."""
    texts = [i for i in items if i["type"] == "text" and i.get("layer") != "notes"]
    todo = []
    for f in forms:
        x0, y0, x1, y1 = f["box"]
        near = []
        for i in texts:
            for ln in i["lines"]:
                s = i["size"]
                gap = max(ln["x"] - x1, x0 - ln["x"] - ln["w"])
                if y0 - .2 * s < ln["y"] - .3 * s < y1 + .2 * s and gap < 2.4 * s:
                    tall = y1 - y0 > 2.2 * s
                    near.append((abs(ln["y"] - .3 * s - (y0 + y1) / 2) * (.4 if tall else 1) + max(0, gap) * .25, id(ln), ln, i))
        f["at"] = min(near, key=lambda v: v[:2])[2:] if near else None
        todo.append(f)
    # formulas in one row without words belong together
    rows = []
    for f in sorted(todo, key=lambda f: f["box"][0]):
        if f["at"]:
            y, s = f["at"][0]["y"], f["at"][1]["size"]
        else:
            y, s = None, size
        row = next((r for r in rows if (r["y"] is not None and y is not None and abs(r["y"] - y) < .45 * s or r["y"] is None and y is None and min(r["y1"], f["box"][3]) - max(r["y0"], f["box"][1]) > .5 * min(r["y1"] - r["y0"], f["box"][3] - f["box"][1])) and f["box"][0] - r["x1"] < 12 * s), None)
        if row:
            row["forms"].append(f)
            row.update(x1=max(row["x1"], f["box"][2]), y0=min(row["y0"], f["box"][1]), y1=max(row["y1"], f["box"][3]))
        else:
            rows.append({"y": y, "s": s, "forms": [f], "x1": f["box"][2], "y0": f["box"][1], "y1": f["box"][3]})
    for r in rows:
        s = r["s"]
        y = r["y"] if r["y"] is not None else (r["y0"] + r["y1"]) / 2 + .28 * s
        toks = [{"f": f["tex"], "w": round(f["box"][2] - f["box"][0], 2), "h": [round(y - f["box"][1], 2), round(f["box"][3] - y, 2)], "s": f["sure"], **({"d": f["d"]} if f.get("d") else {}), "x0": f["box"][0], "x1": f["box"][2], "src": None, "end": f.get("end"), **({"c": 1} if r["y"] is None else {})} for f in r["forms"]]
        if r["y"] is not None:
            for i in texts:
                for ln in i["lines"]:
                    if abs(ln["y"] - y) < .42 * s and "at" in ln and not any("f" in q for q in ln["runs"]):
                        toks += [{**q, "src": (i, ln)} for q in _tokens(ln, i["size"])]
        for f in r["forms"]:                    # the round point before it, if no word has it
            if (b := f.get("dot")) and not any("t" in q and q["x0"] < b[2] and q["x1"] > b[0] for q in toks):
                toks.append({"t": "•", "s": {}, "x0": b[0], "x1": b[2], "src": None})
        toks.sort(key=lambda q: q["x0"])
        parts = [[toks[0]]]
        for q in toks[1:]:
            p = parts[-1][-1]
            same = q["src"] is not None and p["src"] is not None and q["src"][1] is p["src"][1]
            (parts[-1].append(q) if same or q["x0"] - max(v["x1"] for v in parts[-1]) < 2.4 * s else parts.append([q]))
        for part in parts:
            if not any("f" in q for q in part):
                continue
            own = [q["src"] for q in part if q["src"]]
            done = []
            for q in part:                      # the full stop after a formula
                done.append(q)
                if "f" in q and q.get("end") and (e := q["end"].strip()):
                    k = part.index(q)
                    if not (k + 1 < len(part) and part[k + 1].get("t", "").startswith(e)):
                        done.append({"t": e, "s": {}, "x0": q["x1"], "x1": q["x1"] + .3 * s * len(e)})
            if own:
                i, ln = max(own, key=lambda v: sum(len(r["t"]) for r in v[1]["runs"]))
                new = _line(done, y, i)
                i["lines"][next(k for k, v in enumerate(i["lines"]) if v is ln)] = new
                for j, old in own:
                    if old is not ln:
                        j["lines"] = [v for v in j["lines"] if v is not old]
                x1 = max(v["x"] + v["w"] for v in i["lines"])
                i["w"] = round(max(i["w"], x1 - i["x"]), 2)
                i["x"] = min(i["x"], new["x"])
            else:
                new = _line(done, y)
                items.append({"type": "text", "kind": "formula", "font": font, "size": round(size, 2), "stretch": 1, "lead": 0, "align": "left", "colour": colour, "lines": [new], "x": new["x"], "w": new["w"]})
    items[:] = [i for i in items if i["type"] != "text" or i["lines"]]


def one_row(items) -> None:
    """Pieces of one printed line that the reader found apart, in one font and size, are one line again."""
    texts = [i for i in items if i["type"] == "text" and i.get("layer") != "notes" and len(i["lines"]) == 1 and "g" not in i]
    texts.sort(key=lambda i: i["lines"][0]["x"])
    gone = set()
    for a in texts:
        if id(a) in gone:
            continue
        for b in texts:
            if b is a or id(b) in gone:
                continue
            p, q, s = a["lines"][0], b["lines"][0], min(a["size"], b["size"])
            if abs(p["y"] - q["y"]) < .3 * s and -0.3 * s < q["x"] - p["x"] - p["w"] < .75 * s and max(a["size"], b["size"]) < 1.12 * s and a["font"] == b["font"] and a["colour"] == b["colour"] and "at" in p and "at" in q:
                m = _all(p, a["size"]) + _all(q, b["size"])
                a["lines"] = [_line(m, p["y"], a)]
                a["w"] = a["lines"][0]["w"]
                gone.add(id(b))
    items[:] = [i for i in items if id(i) not in gone]


def _all(line, size) -> list[dict]:
    """The words and formulas of a line."""
    out, n = [], 0
    for r in line["runs"]:
        for t in ([None] if "f" in r else r["t"].split()):
            a = line["at"][n]
            n += 1
            out.append({**r, "x0": a[0], "sp": 0, "x1": a[2]} if t is None else {"t": t, "s": {k: r[k] for k in ("b", "i", "u") if r.get(k)}, "x0": a[0], "sp": a[1], "x1": a[2] if len(a) > 2 else a[0] + .5 * size * len(t)})
    return out


# ---------- places to check ----------
def checks(items, doubt) -> list[dict]:
    """What was hard to read, with its place: {id, t, k, box, sure}. doubt: words that were not read surely."""
    out, words = [], list(doubt)
    for i in items:
        if i["type"] != "text" or i.get("layer") == "notes":
            continue
        s = i["size"]
        for ln in i["lines"]:
            for q in _all(ln, s) if "at" in ln else ():
                if "f" in q:
                    if q["s"] < .86:
                        out.append({"id": i["id"], "k": "formula", "t": q["f"], "sure": q["s"], "box": [q["x0"], round(ln["y"] - q["h"][0], 2), q["x1"], round(ln["y"] + q["h"][1], 2)]})
                elif q["t"] in words and re.search(r"\w", q["t"]):
                    words.remove(q["t"])
                    out.append({"id": i["id"], "k": "word", "t": q["t"], "box": [q["x0"], round(ln["y"] - .8 * s, 2), q["x1"], round(ln["y"] + .25 * s, 2)]})
    return sorted(out, key=lambda c: (round(c["box"][1] / 8), c["box"][0]))
