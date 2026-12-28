"""What stands on a page beside its words: pictures and dotted lines.

One rule for pictures: what is coloured, or drawn in several tones, is cut out as it is. It is never drawn again, so nothing of it gets lost.
"""
from __future__ import annotations

import re

import numpy as np


def screen(raw, I) -> bool:
    """Was this picture made by a computer, not by a camera? Its paper has one even colour."""
    p = raw[::7, ::7][I[::7, ::7] < 6]
    if len(p) < 200:
        return False
    lo, hi = np.percentile(p, [6, 94], axis=0)
    if (hi - lo).max() < 9:
        return True
    q = (p // 4).astype(np.int32)               # a drawing saved small: soft shadows, but more than half of the paper is exactly one white
    c = np.bincount(q[:, 0] * 4096 + q[:, 1] * 64 + q[:, 2])
    return bool(c.max() > .55 * len(p) and np.median(p, axis=0).min() > 249 and lo.min() > 232)


def pictures(a, I, lines, known, tables, size, made=True) -> list[list[int]]:
    """The boxes of the pictures that the first look did not find."""
    import cv2
    f = a.astype(np.int16)
    sat = f.max(2) - f.min(2)
    m = ((I > 34) | (sat > 34)).astype(np.uint8)
    for b in known:                             # those are cut out already
        m[max(0, int(b[1]) - 4):int(b[3]) + 5, max(0, int(b[0]) - 4):int(b[2]) + 5] = 0
    letters = np.zeros_like(m)
    for ln in lines:
        for w in ln.words:
            letters[max(0, w.at[1] - 3):w.at[3] + 4, max(0, w.at[0] - 3):w.at[2] + 4] = 1
    # rules and the sides of frames are drawn as lines, not cut out
    n = max(15, int(2.2 * size))
    thin = max(3, int(.2 * size))
    for k, t in (((1, n), (thin + 2, 1)), ((n, 1), (1, thin + 2))):
        run = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones(k, np.uint8))
        thick = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones(t, np.uint8))
        m[cv2.dilate(run & (1 - cv2.dilate(thick, np.ones((3, 3), np.uint8))), np.ones((3, 3), np.uint8)) > 0] = 0
    for t in tables:
        for c in t["cells"]:                    # the tint of a cell is no picture
            x0, y0, x1, y1 = [int(v) for v in c["box"]]
            z = m[y0:y1, x0:x1]
            if z.size and z.mean() > .85 and not _tones(a[y0:y1, x0:x1], z, letters[y0:y1, x0:x1]) > 2:
                z[:] = 0
    m &= 1 - letters
    g = max(3, int(.45 * size)) | 1
    k, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((g, g), np.uint8)))
    out = []
    for i in range(1, k):
        x, y, w, h, _ = [int(v) for v in st[i]]
        if min(w, h) < .85 * size or max(w, h) < 1.1 * size:
            continue
        own = (lab[y:y + h, x:x + w] == i) & (m[y:y + h, x:x + w] > 0)
        if own.sum() < .3 * size * size or own.sum() < .02 * w * h:
            continue
        tones, colour = _tones(a[y:y + h, x:x + w], own, None), float(np.percentile(sat[y:y + h, x:x + w][own], 60))
        if any(t["box"][0] - 4 <= x and x + w <= t["box"][2] + 4 and t["box"][1] - 4 <= y and y + h <= t["box"][3] + 4 for t in tables) and not (tones >= 5 or tones >= 3 and colour > 45):
            continue                            # tinted cells
        if colour < 45 and any(_of_table([x, y, x + w, y + h], t, size) for t in tables):
            continue
        if not made:                            # on a photo the table under the paper, a shadow and a pencil have many tones as well
            lo, hi = min(ln.box[1] for ln in lines), max(ln.box[3] for ln in lines)
            if colour < 60 or min(w, h) < 2.5 * size or x < 3 or y < 3 or x + w > a.shape[1] - 3 or y + h > a.shape[0] - 3 or y > hi or y + h < lo:
                continue
        if tones >= 4 or tones >= 3 and colour > 45 or tones >= 2 and colour > 90 and own.sum() < .8 * w * h:
            out.append([x, y, x + w, y + h])
    # what overlaps is one picture
    moved = True
    while moved:
        moved = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                p, q = out[i], out[j]
                if p[0] - .5 * size < q[2] and q[0] - .5 * size < p[2] and p[1] - .5 * size < q[3] and q[1] - .5 * size < p[3]:
                    out[i] = [min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]), max(p[3], q[3])]
                    del out[j]
                    moved = True
                    break
            if moved:
                break
    return [[max(0, b[0] - 2), max(0, b[1] - 2), min(a.shape[1], b[2] + 2), min(a.shape[0], b[3] + 2)] for b in out]


def _of_table(b, t, size) -> bool:
    """Grey cells that hang together, or a corner of one: it covers several cells, or leans on the sides of its own."""
    whole = 0
    for c in t["cells"]:
        q = [float(v) for v in c["box"]]
        w, h = min(b[2], q[2]) - max(b[0], q[0]), min(b[3], q[3]) - max(b[1], q[1])
        if w <= 0 or h <= 0:
            continue
        whole += w * h > .5 * (q[2] - q[0]) * (q[3] - q[1])
        if w * h > .8 * (b[2] - b[0]) * (b[3] - b[1]) and sum(abs(b[k] - q[k]) < .35 * size for k in range(4)) > 1:
            return True
    return whole > 1


def _tones(a, own, letters) -> int:
    """How many clearly different colours a piece has. The soft edges of a line are none of their own."""
    use = own.astype(bool) if letters is None else own.astype(bool) & (letters == 0)
    p = a[use]
    if len(p) < 30:
        return 0
    q = (p // 43).astype(np.int32)
    c = np.bincount(q[:, 0] * 36 + q[:, 1] * 6 + q[:, 2], minlength=216)
    return int((c > .045 * len(p)).sum())


def dotted(I, size) -> list[list[float]]:
    """Lines of dots to write on: [x0, y, x1, thickness]."""
    import cv2
    k, lab, st, mid = cv2.connectedComponentsWithStats((I > 60).astype(np.uint8))
    top = max(3.0, .3 * size)
    dots = sorted((float(mid[i][1]), float(mid[i][0]), float(max(st[i][2], st[i][3]))) for i in range(1, k) if st[i][2] <= top and st[i][3] <= top and st[i][4] >= 3)
    rows = []
    for y, x, d in dots:
        r = next((r for r in reversed(rows[-60:]) if abs(r[0] - y) < max(1.6, .07 * size)), None)
        if r is None:
            rows.append([y, [(x, d)]])
        else:
            r[1].append((x, d))
    out = []
    for y, p in rows:
        p.sort()
        run = [p[0]]
        for q in [*p[1:], (1e9, 0)]:
            if q[0] - run[-1][0] < .75 * size:
                run.append(q)
                continue
            if len(run) > 7:
                gap = np.diff([v[0] for v in run])
                if np.percentile(gap, 80) < 1.7 * np.median(gap):
                    out.append([run[0][0], y, run[-1][0], float(np.median([v[1] for v in run]))])
            run = [q]
    return out


DOTS = re.compile(r"[.…·_]{3,}")
