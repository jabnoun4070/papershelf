"""The ruled lines of a printed form, also when a signature or a stamp lies over them.

typeset.tables finds a table by its empty cells; a pen that runs across three of them hides it. Here the lines themselves are looked for: long, thin and dark, meeting each other at their ends.
With them the page is made straight, the lines leave the picture, and a real table takes their place. What was written with a pen, or stamped, stays exactly as it is.
"""
from __future__ import annotations

import numpy as np


def coloured(page: np.ndarray) -> np.ndarray:
    """Where the ink is no black one: a pen or a stamp."""
    a = page.astype(np.float32)
    far, high = a.max(2) - a.min(2), a.max(2)
    return (far > 34) & (far > .2 * high) & (a.mean(2) < 225)


def _lines(m: np.ndarray, size: float, across: bool, pen=None) -> list[dict]:
    """Long thin strokes, as {at: where they stand for each step along them, a, b: from where to where, t: how thick}."""
    import cv2
    if not across:
        m, pen = m.T, None if pen is None else pen.T
    m = np.ascontiguousarray(m)
    H, W = m.shape
    n = max(9, int(.8 * size))
    long = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((1, n), np.uint8))
    fat = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((max(5, int(.2 * size)), 3), np.uint8))      # letters and thick strokes
    long[cv2.dilate(fat, np.ones((3, 3), np.uint8)) > 0] = 0
    join = cv2.dilate(long, np.ones((5, 3), np.uint8))
    join = cv2.morphologyEx(join, cv2.MORPH_CLOSE, np.ones((3, int(1.6 * size)), np.uint8))
    k, lab, st, _ = cv2.connectedComponentsWithStats(join)
    out = []
    for i in range(1, k):
        x, y, w, h, _ = (int(v) for v in st[i])
        if w < 2.2 * size or h > .28 * size + .045 * w:
            continue
        z = (lab[y:y + h, x:x + w] == i) & (long[y:y + h, x:x + w] > 0)
        cols = np.flatnonzero(z.any(0))
        if len(cols) < .45 * w:
            continue
        mid = (z * np.arange(h)[:, None]).sum(0)[cols] / z.sum(0)[cols] + y
        # a drawn line is smooth: a gentle curve explains it, a pen stroke is not explained
        deg = 3 if w > 12 * size else 1
        c = np.polyfit((cols + x) / W, mid, deg)
        rest = np.abs(np.polyval(c, (cols + x) / W) - mid)
        if np.percentile(rest, 90) > max(2.5, .05 * size):
            continue
        out.append({"a": x + int(cols[0]), "b": x + int(cols[-1]) + 1, "c": c, "W": W, "t": float(np.median(z.sum(0)[cols]))})
    seen = m > 0 if pen is None else (m > 0) | pen
    for ln in out:                              # where along its way there is ink: a gap parts two tables that stand under each other
        ln["seen"] = seen
    return out


def _inked(ln: dict, a: float, b: float) -> float:
    xs = np.arange(max(0, int(a)), min(ln["W"], int(b)))
    if not len(xs):
        return 0.0
    ys = np.round(_at(ln, xs)).astype(int)
    H = ln["seen"].shape[0]
    return float(np.any([ln["seen"][np.clip(ys + k, 0, H - 1), xs] for k in range(-3, 4)], 0).mean())


def _at(ln: dict, v) -> np.ndarray:
    return np.polyval(ln["c"], np.clip(np.asarray(v, float), ln["a"], ln["b"]) / ln["W"])


def _joined(l: list[dict], size: float) -> list[dict]:
    """Two halves of one line, cut by a stroke that covers it."""
    l = sorted(l, key=lambda x: x["a"])
    out: list = []
    for x in l:
        near = next((o for o in out if x["a"] - o["b"] < 6 * size and x["a"] > o["a"] and abs(float(_at(o, o["b"])) - float(_at(x, x["a"]))) < .12 * size + .02 * max(0, x["a"] - o["b"])), None)
        if near and x["b"] > near["b"]:
            p, q = np.linspace(near["a"], near["b"], 60), np.linspace(x["a"], x["b"], 60)
            near["c"] = np.polyfit(np.concatenate([p, q]) / x["W"], np.concatenate([_at(near, p), _at(x, q)]), 3)
            near["b"], near["t"] = x["b"], (near["t"] + x["t"]) / 2
        elif not near:
            out.append(x)
    return out


def tables(ink: np.ndarray, pen: np.ndarray, size: float) -> list[dict]:
    """[{xs, ys, cells: [[r0, c0, r1, c1]], rows, cols: the lines, sw}] of every form with ruled cells."""
    m = ((ink > 60) & ~pen).astype(np.uint8)
    rows, cols = _joined(_lines(m, size, True, pen), size), _joined(_lines(m, size, False, pen), size)
    near = .55 * size
    for _ in range(4):                          # a line of a table ends at another line of it
        meets = lambda r, x, own: any(abs(float(_at(c, float(_at(r, x)))) - x) < near and c["a"] - near < float(_at(r, x)) < c["b"] + near for c in own)
        r2 = [r for r in rows if meets(r, r["a"], cols) and meets(r, r["b"], cols)]
        c2 = [c for c in cols if meets(c, c["a"], r2) and meets(c, c["b"], r2)]
        if len(r2) == len(rows) and len(c2) == len(cols):
            break
        rows, cols = r2, c2
    group = list(range(len(rows) + len(cols)))

    def root(i):
        while group[i] != i:
            i = group[i]
        return i
    for i, r in enumerate(rows):
        for j, c in enumerate(cols):
            x = float(_at(c, float(_at(r, (r["a"] + r["b"]) / 2))))
            y = float(_at(r, x))
            if r["a"] - near < x < r["b"] + near and c["a"] - near < y < c["b"] + near:
                group[root(i)] = root(len(rows) + j)
    out = []
    for g in {root(i) for i in range(len(rows))}:
        R = sorted((r for i, r in enumerate(rows) if root(i) == g), key=lambda r: float(_at(r, (r["a"] + r["b"]) / 2)))
        C = sorted((c for j, c in enumerate(cols) if root(len(rows) + j) == g), key=lambda c: float(_at(c, (c["a"] + c["b"]) / 2)))
        if len(R) < 2 or len(C) < 2:
            continue
        ys, xs = _places([float(np.mean(_at(r, np.linspace(r["a"], r["b"], 9)))) for r in R], near), _places([float(np.mean(_at(c, np.linspace(c["a"], c["b"], 9)))) for c in C], near)
        if len(xs) < 2 or len(ys) < 2:
            continue
        there = lambda l, of, k, a, b: any(of[n] == k and min(x["b"], b) - max(x["a"], a) > .7 * (b - a) and _inked(x, a + .1 * (b - a), b - .1 * (b - a)) > .5 for n, x in enumerate(l))
        ry = [int(np.argmin([abs(float(np.mean(_at(r, np.linspace(r["a"], r["b"], 9)))) - y) for y in ys])) for r in R]
        cx = [int(np.argmin([abs(float(np.mean(_at(c, np.linspace(c["a"], c["b"], 9)))) - x) for x in xs])) for c in C]
        # bands without lines at both sides are the paper between two tables
        whole = [there(C, cx, 0, ys[r], ys[r + 1]) and there(C, cx, len(xs) - 1, ys[r], ys[r + 1]) for r in range(len(ys) - 1)]
        runs, start = [], None
        for r, w in enumerate([*whole, False]):
            if w and start is None:
                start = r
            if not w and start is not None:
                runs.append((start, r))
                start = None
        for r0, r1 in runs:
            t = _grid(R, C, ry, cx, xs, ys, r0, r1, there)
            if t:
                out.append(t)
    return sorted(out, key=lambda t: t["ys"][0])


def _grid(R, C, ry, cx, xs, ys, r0, r1, there) -> dict | None:
    """One table: the rows r0 to r1 of the net, with only the columns that go through them."""
    use = [q for q in range(len(xs)) if q in (0, len(xs) - 1) or any(there(C, cx, q, ys[r], ys[r + 1]) for r in range(r0, r1))]
    back = {q: n for n, q in enumerate(use)}
    xs, ys = [xs[q] for q in use], ys[r0:r1 + 1]
    nr, nc = r1 - r0, len(use) - 1
    if nr * nc < 2 or nr * nc > 400:
        return None
    cx, ry = [back.get(q, -1) for q in cx], [r - r0 for r in ry]
    if not all(there(R, ry, k, xs[q], xs[q + 1]) for k in (0, nr) for q in range(nc)) or not all(there(C, cx, k, ys[q], ys[q + 1]) for k in (0, nc) for q in range(nr)):
        return None                         # the frame is not closed
    own = {(r, q): (r, q) for r in range(nr) for q in range(nc)}

    def top(z):
        while own[z] != z:
            z = own[z]
        return z
    for r in range(nr):
        for q in range(nc):
            if q + 1 < nc and not there(C, cx, q + 1, ys[r], ys[r + 1]):
                own[top((r, q + 1))] = top((r, q))
            if r + 1 < nr and not there(R, ry, r + 1, xs[q], xs[q + 1]):
                own[top((r + 1, q))] = top((r, q))
    parts: dict = {}
    for z in own:
        parts.setdefault(top(z), []).append(z)
    cells = [[min(r for r, _ in p), min(q for _, q in p), max(r for r, _ in p) + 1, max(q for _, q in p) + 1] for p in parts.values()]
    if any((c[2] - c[0]) * (c[3] - c[1]) != len(p) for c, p in zip(cells, parts.values())):
        return None                         # no rectangles: the lines were not all seen
    return {"xs": xs, "ys": ys, "cells": sorted(cells), "rows": [(r, ys[k]) for r, k in zip(R, ry) if 0 <= k <= nr], "cols": [(c, xs[k]) for c, k in zip(C, cx) if k >= 0], "sw": float(np.median([x["t"] for x in [*R, *C]]))}


def _places(v: list[float], near: float) -> list[float]:
    out: list = []
    for x in sorted(v):
        if out and x - out[-1][-1] < near:
            out[-1].append(x)
        else:
            out.append([x])
    return [float(np.mean(g)) for g in out]


def bend(found: list, shape) -> tuple | None:
    """How far every place of the page has to move so that the lines of its tables are straight: (dx, dy), or nothing when they are."""
    import cv2
    H, W = shape[:2]
    ways = []
    for key, n, m in (("rows", W, H), ("cols", H, W)):      # for rows: along x, displaced in y
        at = np.linspace(0, n - 1, 60)
        l = sorted(((ln, to) for t in found for ln, to in t[key]), key=lambda x: x[1])
        if not l:
            return None
        off = np.stack([_at(ln, at) - to for ln, to in l])          # where it is, less where it should be
        pos = np.array([to for _, to in l])
        field = np.stack([np.interp(np.linspace(0, m - 1, 80), pos, off[:, j]) for j in range(60)], 1)      # beyond the last line the same as at it
        ways.append(field.astype(np.float32))
    if max(float(np.abs(w).max()) for w in ways) < 1.5 or float(np.abs(ways[0]).max()) > .04 * H or float(np.abs(ways[1]).max()) > .04 * W:
        return None
    dy = cv2.resize(ways[0], (W, H), interpolation=cv2.INTER_LINEAR)
    dx = cv2.resize(ways[1], (H, W), interpolation=cv2.INTER_LINEAR).T
    return dx, dy


def straight(im, way):
    """The page with the bend taken out."""
    import cv2
    from PIL import Image
    dx, dy = way
    H, W = dx.shape
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    return Image.fromarray(cv2.remap(np.asarray(im.convert("RGB")), x + dx, y + dy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE))


def moved(box, way) -> list[float]:
    """Where a box of the bent page lies on the straight one."""
    dx, dy = way
    H, W = dx.shape
    x, y = min(W - 1, max(0, int((box[0] + box[2]) / 2))), min(H - 1, max(0, int((box[1] + box[3]) / 2)))
    a, b = float(dx[y, x]), float(dy[y, x])
    return [box[0] - a, box[1] - b, box[2] - a, box[3] - b]


def without(page: np.ndarray, ink: np.ndarray, pen: np.ndarray, found: list) -> np.ndarray:
    """The page with the ruled lines wiped out. A stroke that crosses a line is thicker than the line there, and stays."""
    out = page.copy()
    H, W = ink.shape
    dark = (ink > 26) | pen
    for t in found:
        for key, across in (("rows", True), ("cols", False)):
            D, P = (dark, pen) if across else (dark.T, pen.T)
            O = out if across else out.transpose(1, 0, 2)
            n = D.shape[0]
            for ln, _ in t[key]:
                r = int(np.ceil(ln["t"] / 2)) + 3
                xs = np.arange(max(0, ln["a"] - r), min(D.shape[1], ln["b"] + r))
                ys = np.round(_at(ln, xs)).astype(int)
                k = np.arange(-r - 4, r + 5)
                col = D[np.clip(ys[:, None] + k, 0, n - 1), xs[:, None]]       # the ink above, on and under the line
                over = col[:, :3].all(1) | col[:, -3:].all(1) | P[np.clip(ys[:, None] + k, 0, n - 1), xs[:, None]].sum(1) > r + 1
                over = np.convolve(over, np.ones(3), "same") > 0
                for q, x in enumerate(xs):
                    if not over[q]:
                        a, b = max(0, ys[q] - r), min(n, ys[q] + r + 1)
                        O[a:b, x] = 255
    return out


def ticks(ink: np.ndarray, pen: np.ndarray, size: float) -> list[list[float]]:
    """The small empty squares of a form that are there to be ticked: [x0, y0, x1, y1, thickness]. One with a cross in it is no empty square, and stays a picture."""
    import cv2
    m = ((ink > 70) & ~pen).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    out = []
    for i in range(1, n):
        x, y, w, h, a = (int(v) for v in st[i])
        if not (.45 * size < w < 1.7 * size and .45 * size < h < 1.7 * size and .72 < w / h < 1.4 and a < .5 * w * h):
            continue
        z = lab[y:y + h, x:x + w] == i
        t = max(1.0, a / (2.0 * (w + h)))
        k = int(np.ceil(1.6 * t)) + 2
        sides = z[:k].any(0).mean(), z[-k:].any(0).mean(), z[:, :k].any(1).mean(), z[:, -k:].any(1).mean()
        c = max(2, int(1.2 * t) + 1)
        corners = all(q.mean() > .3 for q in (z[:c, :c], z[:c, -c:], z[-c:, :c], z[-c:, -c:]))      # the letters O and D have round ones
        if min(sides) > .85 and corners and m[y + k:y + h - k, x + k:x + w - k].mean() < .03:
            out.append([x, y, x + w, y + h, t])
    return out


def hands(ink: np.ndarray, pen: np.ndarray, size: float) -> np.ndarray:
    """What a hand has written or stamped, as a map: ink in colour that hangs together over more than a word, and black strokes much higher than the print."""
    import cv2
    H, W = ink.shape
    out = np.zeros((H, W), np.uint8)
    m = cv2.morphologyEx((pen & (ink > 26)).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    for z, least in ((m, 1.35), (((ink > 60) & ~pen).astype(np.uint8), 1.75)):
        n, lab, st, _ = cv2.connectedComponentsWithStats(z)
        for i in range(1, n):
            x, y, w, h, a = (int(v) for v in st[i])
            if h > least * size and w > .3 * size and a < .55 * w * h:
                hull = (lab[y:y + h, x:x + w] == i).astype(np.uint8)
                if w > .5 * W and h > .3 * H:       # the frame of a page is no signature
                    continue
                fat = cv2.dilate(hull, np.ones((3, 3), np.uint8))
                n_ = max(7, int(.9 * size))
                long = cv2.morphologyEx(fat, cv2.MORPH_OPEN, np.ones((1, n_), np.uint8)) | cv2.morphologyEx(fat, cv2.MORPH_OPEN, np.ones((n_, 1), np.uint8))
                if (long & hull).sum() > .72 * a:   # nor is a box or a rule: they are straight from end to end
                    continue
                pts = cv2.findNonZero(hull)
                cv2.fillConvexPoly(out[y:y + h, x:x + w], cv2.convexHull(pts), 1)
    return out > 0
