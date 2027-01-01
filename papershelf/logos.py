"""Logos: found in pictures, PDFs, scans, Word and PowerPoint files, cleaned, named, and kept as real files in the folder "Logos and brands".

How they are found, without any model:
1. Panels: equal light or dark panels in rows, one logo in each. A line of words that stands at the same height in most panels is a caption and is cut off; it gives the name.
2. Groups: four or more marks of about the same size that stand apart from each other, such as "Our partners".
3. The head and the foot of a letter: compact marks that are not words. A PDF says itself where a picture was put: on a cover or in a letterhead such a small picture is a logo as a whole, with the words in it.
4. A picture that is nothing but one logo.
What is written in or under a logo gives its name; round seals are unrolled first. The models for pictures, when they are here, only suggest a name. The reader has the last word.

Every logo is kept twice: as it was found, and cleaned (background away, larger, sharper). The files belong to the reader; the marks belong to their owners.
"""
from __future__ import annotations

import base64
import hashlib
import io
import itertools
import json
import os
import re
import tempfile
import threading
import time
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

RULE = 4        # what counts as a logo; a new rule looks at the files again
SMALL = {"of", "the", "de", "du", "des", "la", "le", "les", "et", "and", "for", "d", "l", "in", "sa", "del", "di"}
NOISE = re.compile(r"^(www\.|https?:|@)|\.(com|org|net|gov|edu|tn|fr|ph)\b|^\W*$|^[\d\W]+[BMK%€$]?$", re.I)


# ---------------------------------------------------------------- words
def _reads() -> bool:
    from . import ocr
    return bool({"eng", "fra"} & set(ocr.languages()))


def _read(im: np.ndarray, psm="11", lang="") -> list[tuple[int, int, int, int, str, float]]:
    """Words with their places, by Tesseract: x, y, w, h, the word, how sure."""
    from . import ocr
    have = ocr.languages()
    use = "+".join(x for x in (lang.split("+") if lang else ("eng", "fra")) if x in have)
    if not use:
        return []
    with tempfile.TemporaryDirectory() as t:
        Image.fromarray(im).save(f"{t}/a.png", dpi=(200, 200))
        try:
            ocr._run(f"{t}/a.png", f"{t}/a", use, 200, psm, ("-c", "tessedit_create_tsv=1"))
            got = ocr._words(f"{t}/a.tsv")
        except (OSError, RuntimeError, ValueError):
            return []
    return [(int(w[0]), int(w[1]), int(w[2] - w[0]), int(w[3] - w[1]), w[4], float(w[5])) for w in got if w[5] > 40 and re.search(r"\w", w[4])]


# ---------------------------------------------------------------- where they are
def _panels(a: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Equal panels in rows, also those whose own border was not seen."""
    import cv2
    H, W = a.shape[:2]
    if min(H, W) < 160:
        return []
    k = min(1.0, 1400 / max(H, W))
    s = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else a
    h_, w_ = s.shape[:2]
    best: list = []
    for low in (12, 25):
        e = cv2.dilate(cv2.Canny(s, low, 3 * low), np.ones((3, 3), np.uint8))
        _, _, st, _ = cv2.connectedComponentsWithStats((e == 0).astype(np.uint8), connectivity=4)
        got = [tuple(int(v) for v in r[:4]) for r in st[1:] if .06 * w_ < r[2] < .5 * w_ and .04 * h_ < r[3] < .5 * h_ and r[4] > .3 * r[2] * r[3]]
        for q in got:
            t = [r for r in got if abs(r[2] - q[2]) < .06 * q[2] and abs(r[3] - q[3]) < .06 * q[3]]
            if len(t) > len(best):
                best = t
    if len(best) < 4:
        return []
    w, h = (int(np.median([r[i] for r in best])) for i in (2, 3))
    xs, ys = _steps([r[0] for r in best], .4 * w), _steps([r[1] for r in best], .4 * h)
    if len(xs) < 2 or len(best) < .4 * len(xs) * len(ys):
        return []
    out = []
    for y in ys:
        for x in xs:
            near = [r for r in best if abs(r[0] - x) < .3 * w and abs(r[1] - y) < .3 * h]
            q = near[0] if near else (x, y, w, h)
            c = s[max(0, q[1]):q[1] + q[3], max(0, q[0]):q[0] + q[2]]
            if near or c.size and c.std() > 12:
                out.append(tuple(int(round(v / k)) for v in q))
    return out


def _steps(v: list, gap: float) -> list[int]:
    v, out = sorted(v), []
    for x in v:
        if out and x - out[-1][-1] < gap:
            out[-1].append(x)
        else:
            out.append([x])
    return [int(np.median(g)) for g in out]


def _ink(c: np.ndarray, least=28) -> np.ndarray:
    edge = np.concatenate([c[0], c[-1], c[:, 0], c[:, -1]]).astype(float)
    return np.abs(c.astype(float) - np.median(edge, axis=0)).max(2) > least


def _tight(a: np.ndarray, box, foot=1.0, inset=.03) -> tuple | None:
    """The border of what stands in a panel, above the part `foot`."""
    x, y, w, h = box
    p = int(inset * min(w, h)) + 2
    c = a[max(0, y + p):y + h - p, max(0, x + p):x + w - p]
    if min(c.shape[:2]) < 12:
        return None
    m = _ink(c)
    m = m[:max(8, int(foot * h) - p)]
    r, k = np.flatnonzero(m.sum(1) > 1), np.flatnonzero(m.sum(0) > 1)
    if len(r) < 8 or len(k) < 8:
        return None
    return x + p + int(k[0]), y + p + int(r[0]), int(k[-1] - k[0]) + 1, int(r[-1] - r[0]) + 1


def _captions(a: np.ndarray, panels: list) -> tuple[float, list[str], list[list]]:
    """Where the captions begin (part of the height, 1 without captions), the name under each logo, and the words of each panel."""
    import cv2
    words = []
    for x, y, w, h in panels:
        c, z = a[max(0, y):y + h, max(0, x):x + w], 3 if w < 260 else 2
        words.append([(q[0] / z / w, q[1] / z / h, q[2] / z / w, q[3] / z / h, q[4]) for q in _read(cv2.resize(c, None, fx=z, fy=z, interpolation=cv2.INTER_CUBIC))])
    lines: list = []                                    # words of different panels at the same height
    for i, ws in enumerate(words):
        for q in ws:
            m = q[1] + q[3] / 2
            near = next((L for L in lines if abs(L["y"] - m) < .05), None)
            if near is None:
                lines.append(near := {"y": m, "all": [], "top": []})
            near["all"].append((i, q))
            near["top"].append(q[1])
            near["y"] = float(np.median([g[1][1] + g[1][3] / 2 for g in near["all"]]))
    low = [L for L in lines if L["y"] > .5 and len({i for i, _ in L["all"]}) >= .55 * len(panels) and np.std([q[3] for _, q in L["all"]]) < .06]
    if not low:
        return 1.0, [""] * len(panels), words
    low.sort(key=lambda L: L["y"])
    first = float(np.median(low[0]["top"])) - .02
    names = []
    for i in range(len(panels)):
        t = ""
        for L in low:
            t = _plain(" ".join(q[4] for _, q in sorted(((k, q) for k, q in L["all"] if k == i), key=lambda g: g[1][0])))
            if t:
                break
        names.append(t)
    return first, names, words


def _marks(a: np.ndarray, words: list, least=.028) -> list[tuple[int, int, int, int]]:
    """Things that stand apart on a calm background and are not words."""
    import cv2
    H, W = a.shape[:2]
    k = 1000 / max(H, W)
    s = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    small = cv2.medianBlur(cv2.resize(s, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA), 101)
    bg = cv2.resize(small, (s.shape[1], s.shape[0]))
    m = (np.abs(s.astype(int) - bg.astype(int)).max(2) > 38).astype(np.uint8)
    for x, y, w, h, t, sure in words:                   # lines of words are taken out first
        if sure > 70 and h * k < 60 and len(re.sub(r"\W", "", t)) > 1:
            m[max(0, int(y * k) - 1):int((y + h) * k) + 2, max(0, int(x * k) - 1):int((x + w) * k) + 2] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    _, _, st, _ = cv2.connectedComponentsWithStats(m)
    out = []
    for x, y, w, h, n in st[1:]:
        if min(w, h) >= least * 1000 and max(w, h) < .5 * max(s.shape[:2]) and n > .22 * w * h and w < 6 * h and h < 3 * w:
            out.append(tuple(int(v / k) for v in (x, y, w, h)))
    return out


def _group(marks: list) -> list:
    """Four or more marks of about one size, in rows."""
    best: list = []
    for q in marks:
        z = (q[2] * q[3]) ** .5
        t = [r for r in marks if .62 < (r[2] * r[3]) ** .5 / z < 1.6]
        if len(t) > len(best):
            best = t
    if len(best) < 4:
        return []
    rows = [sum(abs((r[1] + r[3] / 2) - (q[1] + q[3] / 2)) < .5 * q[3] for r in best) for q in best]
    return best if sum(n > 1 for n in rows) >= .7 * len(best) else []


def spots(im: Image.Image, page=False) -> list[dict]:
    """Every logo on a picture or a page: {box, name, how}. A page is a sheet with words, where only its head and foot carry marks of their own."""
    a = np.asarray(im.convert("RGB"))
    H, W = a.shape[:2]
    if min(H, W) < 40:
        return []
    out: list[dict] = []
    reads = _reads()
    panels = [] if page and H > W or not reads else _panels(a)      # without words, the cells of a table look like panels
    if panels and panels[0][2] < 2.6 * panels[0][3]:     # wide and low: buttons, or the cells of a table
        foot, names, words = _captions(a, panels)
        for p, name, ws in zip(panels, names, words):
            t = _tight(a, p, foot)
            if t and not _wordy(ws, foot):
                out.append({"box": t, "under": bool(name), "name": name or _plain(" ".join(q[4] for q in ws if q[1] < foot)), "how": "panel", "ws": [(p[0] + q[0] * p[2], p[1] + q[1] * p[3], q[2] * p[2], q[3] * p[3]) for q in ws]})
        inks = [c for o in out if (c := _cell(a, o["box"], o.pop("ws"))) is not None]      # a table or a diagram: only words in its panels, all in one ink
        cells = max((sum(np.abs(c - q).max() < 40 for q in inks) for c in inks), default=0)
        if len(out) >= 4 and len(out) >= .6 * len(panels) and cells <= .4 * len(out) and sum(_emblem(a, o["box"]) > .5 for o in out) >= .6 * len(out):
            return out
        out = []
    words = _read(a, "11" if not page else "3")
    marks = _marks(a, words)
    marks = [b for b in marks if _emblem(a, b) > .5 and _solid(a, b)]
    if min(H, W) > 250 and (g := _group(marks)) and (not page or all(b[2] < .3 * W and b[3] < .2 * H for b in g)):
        out += [{"box": b, "name": "", "how": "group"} for b in g]
    if page:
        put = im.info.get("put") or []
        out = [o for o in out if not any(_over(o["box"], b) for b in put)] + [{"box": b, "name": "", "how": "put"} for b in put]
        for b in marks:
            if any(_over(b, c) for c in put):
                continue
            if b not in [o["box"] for o in out] and (b[1] + b[3] < .24 * H or b[1] > .86 * H) and b[2] < .4 * W and b[3] < .2 * H:
                out.append({"box": b, "name": "", "how": "head"})
    if not out and not page and reads and _alone(a, words):
        x, y, w, h = _tight(a, (0, 0, W, H), inset=0) or (0, 0, W, H)
        out.append({"box": (x, y, w, h), "name": "", "how": "alone"})
    return out


def _over(a, b) -> bool:
    """Does one box lie on the other for the most part?"""
    u, v = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]), min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return u > 0 and v > 0 and u * v > .4 * min(a[2] * a[3], b[2] * b[3])


def _emblem(a: np.ndarray, box) -> float:
    """Few flat colours and solid shapes. A photo has too many colours, a curve or a drawing of thin lines too little that is solid."""
    import cv2
    x, y, w, h = box
    c = cv2.resize(a[max(0, y):y + h, max(0, x):x + w], (72, max(8, min(200, int(72 * h / w)))), interpolation=cv2.INTER_AREA)
    pad = max(2, int(.05 * max(w, h)))
    ring = a[max(0, y - pad):y + h + pad, max(0, x - pad):x + w + pad]
    bg = np.median(np.concatenate([ring[0], ring[-1], ring[:, 0], ring[:, -1]]).astype(float), axis=0)
    m = np.abs(c.astype(float) - bg).max(2) > 40
    if m.mean() < .16:
        return 0.0
    q = cv2.bilateralFilter(c, 5, 30, 3)[m].astype(int) // 36
    n = np.sort(np.unique(q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2], return_counts=True)[1])[::-1]
    return float(n[:10].sum() / n.sum())


def _solid(a: np.ndarray, box) -> bool:
    """One body, and not an empty frame or a block of words."""
    import cv2
    x, y, w, h = box
    m = _ink(np.pad(a[y:y + h, x:x + w], ((3, 3), (3, 3), (0, 0)), constant_values=int(np.median(a[max(0, y - 4):y + h + 4, max(0, x - 4):x + w + 4][[0, -1]]))), 40).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    st = cv2.connectedComponentsWithStats(m)[2]
    return m.mean() > .26 and len(st) > 1 and st[1:, 4].max() > .16 * m.size


def _cell(a: np.ndarray, box, ws: list) -> np.ndarray | None:
    """The ink, when there are only words in one ink: the cell of a table or a button."""
    x, y, w, h = box
    c = a[y:y + h, x:x + w].astype(int)
    m = _ink(np.pad(c.astype(np.uint8), ((3, 3), (3, 3), (0, 0)), mode="edge"))[3:-3, 3:-3]
    if not m.any():
        return np.zeros(3)
    seen = np.zeros(m.shape, bool)
    for q in ws:
        seen[max(0, int(q[1] - y) - 2):max(0, int(q[1] + q[3] - y)) + 2, max(0, int(q[0] - x) - 2):max(0, int(q[0] + q[2] - x)) + 2] = True
    p = c[m]
    d = np.abs(p - np.median(p, axis=0)).max(1)
    return np.percentile(p, 20, axis=0) if (m & seen).sum() > .85 * m.sum() and np.percentile(d, 60) < 60 and h < 40 else None


def _wordy(ws: list, foot: float) -> bool:
    """A panel full of sentences is a text, not a logo."""
    return sum(len(q[4]) > 1 for q in ws if q[1] < foot) > 9


def _alone(a: np.ndarray, words: list) -> bool:
    """Is the whole picture one logo: a plain ground, few colours, few words?"""
    import cv2
    H, W = a.shape[:2]
    edge = np.concatenate([a[:2].reshape(-1, 3), a[-2:].reshape(-1, 3), a[:, :2].reshape(-1, 3), a[:, -2:].reshape(-1, 3)]).astype(int)
    if (np.abs(edge - np.median(edge, axis=0)).max(1) < 20).mean() < .93 or len(words) > 8 or max(W / H, H / W) > 8:
        return False
    s = cv2.resize(a, (96, max(8, int(96 * H / W))), interpolation=cv2.INTER_AREA)
    m = _ink(s)
    if not .03 < m.mean() < .85:
        return False
    q = (s[m] // 32).astype(int)
    n = np.unique(q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2], return_counts=True)[1]
    full = m[np.ix_(m.any(1), m.any(0))].mean()         # a drawing of thin lines, such as a curve or a circuit, is not a logo
    return (np.sort(n)[::-1][:6].sum() / n.sum()) > .72 and full > .3


# ---------------------------------------------------------------- names
def _plain(t: str) -> str:
    """The words that can be a name: no price, no address, no crumbs."""
    ws = [re.sub(r"^[^\w]+|[^\w.!+&)]+$", "", w) for w in t.split()]
    ws = [w for w in ws if w and not NOISE.search(w) and (len(w) > 1 or w in "&+")]
    while ws and len(ws[-1]) < 3 and not ws[-1].isupper():
        ws.pop()
    out: list = []
    for w in ws:                                        # "Google Google" is said once
        if w.lower() not in (x.lower() for x in out):
            out.append(w)
    return " ".join(out)[:70].strip(" .-&")


def ring(cut: np.ndarray) -> str:
    """The words around a round seal: the ring is unrolled, once from the left over the top, once along the bottom the other way."""
    import cv2
    h, w = cut.shape[:2]
    if not .8 < w / h < 1.25 or min(h, w) < 70:
        return ""
    z = 900 / max(h, w)
    big = cv2.resize(cut, None, fx=z, fy=z, interpolation=cv2.INTER_CUBIC)
    c, R = (big.shape[1] / 2, big.shape[0] / 2), max(big.shape[:2]) / 2
    flat = cv2.warpPolar(big, (int(R), int(2 * np.pi * R)), c, R, cv2.INTER_CUBIC)     # rows: the angle, from the right, clockwise
    best = ("", 0.0)
    q = flat.shape[0] // 4
    over, under = np.roll(flat, -q, 0), np.roll(flat, q, 0)     # words over the top begin at the bottom and go round clockwise; words along the bottom begin at the top
    for a, b in ((.68, 1.0), (.74, .97), (.6, .9)):
        top = cv2.rotate(over[:, int(a * R):int(b * R)], cv2.ROTATE_90_COUNTERCLOCKWISE)
        low = cv2.rotate(under[:, int(a * R):int(b * R)], cv2.ROTATE_90_CLOCKWISE)
        t = _seal(top, .12) + _seal(low, .24)
        n = sum(len(x[0]) * x[1] for x in t)
        if n > best[1]:
            best = (" ".join(x[0] for x in t), n)
        if n > 24:
            break
    t = _plain(best[0])
    if t.isupper():
        t = " ".join(w if k and w.lower() not in SMALL or not k else w.lower() for k, w in enumerate(t.title().split()))
    return t


def inside(cut: np.ndarray) -> str:
    """The words written in a logo, also light words on a coloured ground. It is read in several ways, and the reading that comes back most and surest wins."""
    import cv2
    votes: dict = {}
    for z in (3, 2):
        z = min(z, 1000 / max(cut.shape[:2]))
        b = cv2.copyMakeBorder(cv2.resize(cut, None, fx=z, fy=z, interpolation=cv2.INTER_CUBIC), 30, 30, 30, 30, cv2.BORDER_REPLICATE)
        for v in (cv2.cvtColor(b, cv2.COLOR_RGB2GRAY), b.min(2), 255 - b.max(2)):
            for psm in ("7", "11"):
                ws = [q for q in _read(np.dstack([v] * 3), psm, "eng") if q[5] > 55 and q[3] > .07 * v.shape[0]]
                t = _plain(" ".join(q[4] for q in ws))
                k = re.sub(r"\W", "", t).lower()
                if len(k) > 1:
                    n = votes.setdefault(k, [0.0, t, 0.0])
                    sure = sum(q[5] for q in ws) / len(ws) / 100
                    n[0] += sure ** 2 * min(len(k), 24) ** .5
                    if sure > n[2]:
                        n[1:] = [t, sure]
    return max(votes.values(), key=lambda n: n[0])[1] if votes else ""


def written(cut: np.ndarray) -> str:
    """The words that are surely written in a picture. The lines of a drawing are read as letters too, but each reading then says something else: a word counts when it comes back at two sizes, surely."""
    import cv2
    seen: dict = {}
    for size in (3, 2):
        z = min(size, (1000 if size == 3 else 700) / max(cut.shape[:2]))
        b = cv2.copyMakeBorder(cv2.resize(cut, None, fx=z, fy=z, interpolation=cv2.INTER_CUBIC), 30, 30, 30, 30, cv2.BORDER_REPLICATE)
        for v in (cv2.cvtColor(b, cv2.COLOR_RGB2GRAY), 255 - b.max(2)):
            for psm in ("7", "11"):
                for q in _read(np.dstack([v] * 3), psm, "eng"):
                    t = _plain(q[4])
                    k = re.sub(r"\W", "", t).lower()
                    if q[5] > 80 and len(k) > 2 and k.isalpha() and q[3] > .07 * v.shape[0]:
                        e = seen.setdefault(k, [set(), 0, q[0] / v.shape[1], q[1] / v.shape[0], t])
                        e[0].add(size)
                        e[1] += 1
    good = [e for e in seen.values() if len(e[0]) > 1 and e[1] > 2]
    return _plain(" ".join(e[4] for e in sorted(good, key=lambda e: (round(e[3] * 6), e[2]))))


def read_(cut: np.ndarray) -> str:
    """The name in a logo as the eyes read it, when they are here: the line that names a house, else the largest words."""
    from . import eyes
    if not eyes.ready():
        return ""
    from .contacts import AR
    im = Image.fromarray(cut)
    k = max(1.0, 900 / max(im.size))
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    quads = eyes.find(im)
    crops = [eyes.take(im, q) for q in quads]
    far = eyes.arabic(crops) if crops and eyes.arabic_there() else [("", 0.0)] * len(crops)
    rows = []
    for q, l, (a, p) in zip(quads, eyes.words(crops) if crops else [], far):
        t, sure = (a, p) if len(AR.findall(a)) > 4 and p > .7 and p > l["sure"] - .1 else (l["text"], l["sure"])
        t = " ".join(t.split()).strip(" -–_,;:|«»\"'“”")
        if sure > (.64 if AR.search(t) and len(t) > 14 else .82) and len(re.findall(r"[^\W\d_]", t)) > 2:
            rows.append((float(q[:, 1].min()), float(q[:, 1].max() - q[:, 1].min()), t))
    rows.sort()
    t = ""
    for n, (_, _, x) in enumerate(rows):
        if HOUSE.match(x) and len(x.split()) > 1:
            t = x + (" " + rows[n + 1][2] if n + 1 < len(rows) and (AR.search(x) and AR.search(rows[n + 1][2]) or re.match(r"(?i)(?:et|de|du|des|of|and|for)\s", rows[n + 1][2])) else "")
            break
    if not t and rows:
        high = max(h for _, h, _ in rows)
        t = " ".join(x for _, h, x in rows if h > .55 * high and not AR.search(x)) or rows[0][2]
    if sum(c.isupper() for c in t) > .4 * sum(c.isalpha() for c in t) and len(t.split()) > 1:
        t = " ".join(w if len(w) < 5 and w.isupper() and w.lower() not in SMALL | {"on"} or "@" in w else w.lower() if n and w.lower() in SMALL | {"on"} else w.capitalize() for n, w in enumerate(t.split()))
    return t[:80].strip()


def under(cut: np.ndarray) -> str:
    """The small words along the foot of a logo, in Latin or in Arabic letters: much enlarged, and only what is read surely in two copies out of three."""
    import cv2
    from . import ocr
    have, best = ocr.languages(), ("", 0)
    H, W = cut.shape[:2]
    for part in (.72, .6):
        c = cut[int(part * H):]
        z = min(5.0, 1400 / W)
        b = cv2.copyMakeBorder(cv2.resize(c, None, fx=z, fy=z, interpolation=cv2.INTER_CUBIC), 30, 30, 30, 30, cv2.BORDER_REPLICATE)
        for lang, letters in (("eng+fra", r"[A-Za-zÀ-ÿ]"), ("ara", r"[\u0620-\u064a]")):
            if not set(lang.split("+")) & set(have):
                continue
            seen: dict = {}
            for n, v in enumerate((cv2.cvtColor(b, cv2.COLOR_RGB2GRAY), b.min(2), 255 - b.max(2))):
                for i, q in enumerate(_read(np.dstack([v] * 3), "6", lang)):
                    t = q[4].strip(" -–_,;:|«»\"'“”")
                    if q[5] > 80 and len(re.findall(letters, t)) > 1 and len(re.findall(letters, t)) > .6 * len(t.replace(".", "")):
                        e = seen.setdefault(re.sub(r"\W", "", t).lower(), [set(), 0, n * 100 + i, t])
                        e[0].add(n)
                        e[1] = max(e[1], q[5])
            got = sorted((e for e in seen.values() if len(e[0]) > 1), key=lambda e: e[2] % 100)
            n = sum(len(re.findall(letters, e[3])) for e in got)
            if any(len(re.findall(letters, e[3])) > 3 for e in got) and n > best[1]:
                best = (" ".join(e[3] for e in got), n)
    t = best[0]
    if t.isupper() and " " in t:
        t = " ".join(w if "." in w or len(w) < 4 and w.lower() not in SMALL | {"on"} else w.lower() if w.lower() in SMALL | {"on"} else w.capitalize() for w in t.split())
    return t[:80].strip()


def _seal(strip: np.ndarray, off: float) -> list[tuple[str, float]]:
    """The words of an unrolled ring. Near its two ends stand the words of the other half, upside down: they are left out."""
    import cv2
    g = cv2.cvtColor(strip, cv2.COLOR_RGB2GRAY)
    g = cv2.copyMakeBorder(g, 24, 24, 24, 24, cv2.BORDER_REPLICATE)
    out: list = []
    for v in (g, 255 - g):
        got = [(q[4], q[5] / 100) for q in _read(np.dstack([v] * 3), "7", "eng") if q[5] > 62 and len(re.sub(r"\W", "", q[4])) > 1 and off < (q[0] + q[2] / 2) / v.shape[1] < 1 - off]
        if sum(len(x[0]) * x[1] for x in got) > sum(len(x[0]) * x[1] for x in out):
            out = got
    return out


# ---------------------------------------------------------------- cleaned
def cut_out(im: Image.Image, box, room=.06) -> Image.Image:
    """The logo with a little of its ground around it."""
    x, y, w, h = box
    p = max(3, int(room * max(w, h)))
    return im.convert("RGB").crop((max(0, x - p), max(0, y - p), min(im.width, x + w + p), min(im.height, y + h + p)))


def clean(im: Image.Image, big=1200) -> Image.Image:
    """Background away, the grain of JPEG calmed, larger, with sharp edges, and nothing around it. The colours stay as they are."""
    import cv2
    from . import cutout
    a = np.asarray(im.convert("RGB"))
    rgb, alpha = _apart(a, cutout)
    z = max(1.0, min(4.0, big / max(a.shape[:2])))
    calm = cv2.bilateralFilter(rgb, 5, 14, 2)
    if z > 1.15:
        size = (round(a.shape[1] * z), round(a.shape[0] * z))
        w = np.maximum(alpha, .004)[:, :, None]          # colours are mixed by how much of them is there, so no pale border appears
        up = cv2.resize(calm.astype(np.float32) * w, size, interpolation=cv2.INTER_CUBIC)
        k = cv2.resize(w[:, :, 0], size, interpolation=cv2.INTER_CUBIC)
        rgb_ = np.clip(up / np.maximum(k, .004)[:, :, None], 0, 255)
        al = np.clip(k, 0, 1)
        n = int(z) | 1
        rgb_ = _crisp(rgb_, n)
        al = np.clip(_crisp(al[:, :, None] * 255, n)[:, :, 0] / 255, 0, 1)
    else:
        rgb_, al = calm.astype(np.float32), alpha
    al = np.where(al < .03, 0, al)
    out = Image.fromarray(np.dstack([rgb_, al * 255]).round().clip(0, 255).astype(np.uint8), "RGBA")
    edge = Image.fromarray(((al > .08) * 255).astype(np.uint8)).getbbox()
    return out.crop(edge) if edge else out


def _apart(a: np.ndarray, cutout) -> tuple[np.ndarray, np.ndarray]:
    """The logo without its ground. A point is as solid as it is different from the ground, compared with the strongest difference beside it: so soft borders,
    shadows and the grain of JPEG go, and each colour is the one it has without the ground. On the old ground the result looks as before."""
    import cv2
    f = a.astype(np.float32)
    c, share = cutout._paper(f)
    if share < .6:                                       # it stands on a picture or a pattern: left as it is
        return a, np.ones(a.shape[:2], np.float32)
    bg = cutout._field(f, np.abs(f - c).max(2) < 18)
    d = np.abs(f - bg).max(2)
    n = max(2, round(.012 * max(a.shape[:2])))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * n + 3, 2 * n + 3))
    most = np.maximum(cv2.dilate(cv2.GaussianBlur(d, (0, 0), .6), k), 30)
    al = np.clip((d / most - .16) / .72, 0, 1) * np.clip((d - 9) / 12, 0, 1)
    n, lab, st, _ = cv2.connectedComponentsWithStats((al > .12).astype(np.uint8))      # specks of dust and the feet of a caption
    body = st[1:, 4].max() if n > 1 else 0
    H, W = al.shape
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if area < max(5, .0035 * body) and (min(w, h) <= 2 or al[lab == i].max() < .55 or min(x, y, W - x - w, H - y - h) < .03 * max(H, W)):
            al[lab == i] = 0
    full = _filled(al)
    w = np.maximum(full, .08)[:, :, None]
    own = np.clip((f - bg * (1 - w)) / w, 0, 255)
    g = (full ** 4)[:, :, None] + 1e-4                   # a point that is half ground takes its colour from the solid ones beside it
    near = cv2.GaussianBlur(own * g, (0, 0), 1.6) / cv2.GaussianBlur(np.repeat(g, 3, 2), (0, 0), 1.6)
    own = own * full[:, :, None] ** 2 + near * (1 - full[:, :, None] ** 2)
    return own.round().astype(np.uint8), full.astype(np.float32)


def _crisp(x: np.ndarray, n: int) -> np.ndarray:
    """Each point goes to the nearer of the darkest and the lightest value around it: a soft edge becomes a sharp one, a gradient stays."""
    import cv2
    x = x.astype(np.float32)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n + 2, n + 2))
    for _ in range(2):
        up, low = cv2.dilate(x, k).reshape(x.shape), cv2.erode(x, k).reshape(x.shape)
        x = x + .75 * (np.where(up - x < x - low, up, low) - x) * np.clip((up - low - 14) / 40, 0, 1)
    return cv2.GaussianBlur(x, (0, 0), .7).reshape(x.shape)


def _filled(alpha: np.ndarray) -> np.ndarray:
    """A seal or an emblem keeps what is white inside it; the holes of letters and thin rings stay open."""
    import cv2
    H, W = alpha.shape
    r = max(1, round(.018 * max(H, W)))
    m = np.pad((alpha > .45).astype(np.uint8), 3 * r)
    shut = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(shut)
    out = alpha.copy()
    for i in range(1, n):
        x, y, w, h, _ = st[i]
        if w * h < .3 * H * W:
            continue
        one = np.pad((lab[y:y + h, x:x + w] == i).astype(np.uint8), 1)
        cv2.floodFill(one, None, (0, 0), 2)
        whole = (one != 2)[1:-1, 1:-1]                   # the part with its holes
        hull = np.zeros((h, w), np.uint8)
        cv2.fillConvexPoly(hull, cv2.convexHull(cv2.findNonZero(whole.astype(np.uint8))), 1)
        Y, X = np.mgrid[0:h, 0:w]
        oval = ((X - w / 2 + .5) / (w / 2)) ** 2 + ((Y - h / 2 + .5) / (h / 2)) ** 2 <= 1
        if round_ := (hull & oval).sum() / (hull | oval).sum() > .955:      # a disc, also when its white part touches the border
            whole = hull > 0
        ink, size = (m[y:y + h, x:x + w] & whole).sum() / whole.sum(), whole.mean()
        if round_ and ink > .2 or size > .5 and ink > .42 and .6 < w / h < 1.6 or size > .6 and ink > .5 and w < 2.6 * h or size > .86 and ink > .55:
            core = cv2.erode(np.pad(whole.astype(np.uint8), 1), np.ones((3, 3), np.uint8))[1:-1, 1:-1] > 0
            part = np.zeros_like(shut, bool)
            part[y:y + h, x:x + w] = core
            out[part[3 * r:-3 * r, 3 * r:-3 * r]] = 1
    return out


# ---------------------------------------------------------------- where the files are looked for
OFFICE = (".docx", ".pptx", ".xlsx", ".odt", ".odp", ".ods", ".docm", ".pptm")
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")


def views(f: Path):
    """(picture, page number, is it a page with words): what is worth looking at in one file."""
    end = f.suffix.lower()
    if end in PICTURES:
        with Image.open(f) as im:
            im = _flat_white(ImageOps.exif_transpose(im))
            im.thumbnail((2400, 2400))
            yield im, 1, False
    elif end in OFFICE:
        with zipfile.ZipFile(f) as z:
            n = 0
            for i in z.infolist():
                if "media/" in i.filename.lower() + "/" and i.filename.lower().endswith(PICTURES) and 400 < i.file_size < 30_000_000 or i.filename.startswith("Pictures/") and 400 < i.file_size < 30_000_000:
                    try:
                        im = _flat_white(Image.open(io.BytesIO(z.read(i))))
                    except (OSError, ValueError, Image.DecompressionBombError):
                        continue
                    im.thumbnail((2400, 2400))
                    n += 1
                    yield im, 0, False
                    if n >= 60:
                        return
    elif end == ".pdf":
        import pypdfium2 as pdfium
        import pypdfium2.raw as raw
        with pdfium.PdfDocument(str(f)) as pdf:
            k, first, more = len(pdf), [], []
            for i in range(min(k, 150)):
                if i in (0, 1, k - 1):
                    first.append(i)
                    continue
                try:
                    if sum(1 for _ in pdf[i].get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=2)) >= 4:       # "Our partners" stands somewhere inside
                        more.append(i)
                except pdfium.PdfiumError:
                    continue
            for i in first + more[:9]:
                w, h = pdf[i].get_size()
                k_ = min(2.6, 2400 / max(w, h, 1))
                im = pdf[i].render(scale=k_).to_pil().convert("RGB")
                im.info["put"] = _put(pdf[i], np.asarray(im), k_, i, w, h) if h > w else []
                yield im, i + 1, h > w or i not in more


def _put(page, a: np.ndarray, k: float, n: int, w: float, h: float) -> list[tuple[int, int, int, int]]:
    """The small pictures that were put on a cover, on a letterhead or at the foot of a page, as (x, y, width, height)."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw
    got: list = []
    try:
        if page.get_rotation():
            return []
        text = page.get_textpage().get_text_range() if n < 2 else ""
        words = len(text.split())
        cover = n == 0 and 12 < words < 330 or n == 1 and 12 < words < 200 and bool(COVER.search(text))
        deep = .46 if cover else .2 if n == 0 else .13
        for o in itertools.islice(page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE, raw.FPDF_PAGEOBJ_FORM], max_depth=1), 400):
            x0, y0, x1, y1 = o.get_bounds()
            x0, x1, y0, y1 = max(0, x0), min(w, x1), max(0, h - y1), min(h, h - y0)
            u, v = x1 - x0, y1 - y0
            if u > .55 * w and 20 < v < .2 * h and y1 < .26 * h and n == 0:      # the whole head is one picture: the logos stand in it
                x, y, p, q = (round(z * k) for z in (x0, y0, u, v))
                c = a[y:y + q, x:x + p]
                got += [(x + b[0], y + b[1], b[2], b[3]) for b in _marks(c, _read(c, "11")) if _emblem(c, b) > .5 and _solid(c, b) and b[2] < .4 * p] if min(c.shape[:2]) > 40 else []
                continue
            if u < 18 or v < 14 or u > .46 * w or v > .2 * h or not .22 < u / v < 7 or y1 > deep * h and y0 < .88 * h:
                continue
            got.append(tuple(round(q * k) for q in (x0, y0, u, v)))
    except (pdfium.PdfiumError, OSError, ValueError):
        return []
    for b in list(got):                             # a picture on a picture: the outer one counts
        if any(c != b and c[0] <= b[0] + 2 and c[1] <= b[1] + 2 and c[0] + c[2] >= b[0] + b[2] - 2 and c[1] + c[3] >= b[1] + b[3] - 2 for c in got):
            got.remove(b)
    got = [b for b in dict.fromkeys(got) if _drawn(a, b)]
    return got if len(got) < 9 else []


def _drawn(a: np.ndarray, box) -> bool:
    """A logo, and no portrait, no photo and no signature: flat colours, or a calm ground with something solid on it."""
    import cv2
    x, y, w, h = box
    c = a[y:y + h, x:x + w]
    if min(c.shape[:2]) < 20:
        return False
    edge = np.concatenate([c[:2].reshape(-1, 3), c[-2:].reshape(-1, 3), c[:, :2].reshape(-1, 3), c[:, -2:].reshape(-1, 3)]).astype(int)
    calm = max((np.abs(edge - np.median(edge, axis=0)).max(1) < 24).mean(), (edge.min(1) > 228).mean())
    if .6 < w / h < 1.2:                                # a portrait: skin in the upper middle
        r, g, b = (c[int(.08 * h):int(.6 * h), int(.25 * w):int(.75 * w), i].astype(int) for i in range(3))
        d = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
        if ((r > 95) & (g > 50) & (b > 40) & (r - g > 15) & (r - g < 80) & (r >= b) & (d > 15) & (d < 110) & (r < 250)).mean() > .45:
            return False
    s = cv2.resize(c, (72, max(8, min(200, int(72 * h / w)))), interpolation=cv2.INTER_AREA)
    m = _ink(s)
    if not .06 < m.mean() < .985 and calm > .9:         # nothing, or a pen
        return False
    q = cv2.bilateralFilter(s, 5, 30, 3).reshape(-1, 3).astype(int) // 36
    n = np.sort(np.unique(q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2], return_counts=True)[1])[::-1]
    flat = n[:8].sum() / n.sum()
    return bool(calm > .8 and flat > .5 or calm > .25 and flat > .7 or flat > .82)


def _flat_white(im: Image.Image) -> Image.Image:
    from . import cutout
    return cutout.white(im) if im.mode != "I;16" else im.convert("RGB")


# ---------------------------------------------------------------- what is kept
_L = threading.RLock()


def home() -> Path:
    """The folder of the reader: Documents, then Logos and brands."""
    if p := os.environ.get("PAPERSHELF_LOGOS"):
        return Path(p)
    from .disk import personal
    p = personal()
    return (Path(p[0]) if p else Path.home()) / "Logos and brands"


def _own(out) -> Path:
    return Path(out) / "logos"


_READ: dict = {}


def load(out) -> dict:
    """What is known about the logos. The file is read again only when it changed, and everybody gets a copy to write in."""
    from .library import read_json
    p = _own(out) / "logos.json"
    try:
        s = p.stat()
        mark = (str(p), s.st_mtime_ns, s.st_size, s.st_ino)
    except OSError:
        mark = None
    d = _READ.get("d") if mark and _READ.get("mark") == mark else None
    if d is None:
        d = read_json(p, {})
        _READ.update(mark=mark, d=d)
    return {"on": bool(d.get("on")), "seen": dict(d.get("seen") or {}) if d.get("rule", 0) == RULE else {}, "rule": RULE, "items": {k: {**i, "from": list(i.get("from") or [])} for k, i in (d.get("items") or {}).items()}, "no": list(d.get("no") or []), "folder": d.get("folder") or ""}


def wanted(out) -> bool:
    """The reader wants logos to be looked for."""
    return load(out)["on"]


def _keep(out, d: dict) -> None:
    from .library import write_json
    _own(out).mkdir(parents=True, exist_ok=True)
    write_json(_own(out) / "logos.json", d, safe=True)


def _look(im: Image.Image) -> str:
    """A small picture of the logo on white, to know it again."""
    from . import cutout
    t = cutout.white(im).resize((20, 20), Image.LANCZOS)
    return f"{im.width / im.height:.3f}:" + base64.b64encode(t.tobytes()).decode()


def _same(a: str, b: str) -> float:
    """How much two logos are one: by their shapes, and by their colours when both have some. A grey copy is still the same logo."""
    (x, p), (y, q) = a.split(":"), b.split(":")
    if not .84 < float(x) / float(y) < 1.19:
        return 0.0
    p, q = (np.frombuffer(base64.b64decode(s), np.uint8).astype(np.float32).reshape(-1, 3) for s in (p, q))
    if min((v.max(1) - v.min(1)).max() for v in (p, q)) > 60 and np.abs(p - q).max(1).mean() > 22:
        return 0.0
    g, k = (v.mean(1) - v.mean() for v in (p, q))
    return float(g @ k / ((np.linalg.norm(g) * np.linalg.norm(k)) or 1))


def _worth(cut: Image.Image) -> float:
    """The best copy: many points, sharp, and in colour."""
    a = np.asarray(cut.convert("RGB")).astype(np.float32)
    g = a.mean(2)
    sharp = float(np.abs(np.diff(g, axis=1)).max(1).mean()) / 255 if g.shape[1] > 2 else 0
    colour = float((a.max(2) - a.min(2) > 45).mean()) > .02
    return min(cut.width * cut.height, 1_500_000) ** .5 * (.4 + sharp) * (1.6 if colour else 1)


def file_name(t: str) -> str:
    t = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .")[:70]
    return t + "_" if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", t) else t


def _free(folder: Path, name: str, own="") -> str:
    base, n = file_name(name) or "Logo", 1
    while True:
        f = f"{base}{'' if n == 1 else f' {n}'}.png"
        if f == own or not (folder / f).exists():
            return f
        n += 1


def _write(folder: Path, name: str, im: Image.Image) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    t = folder / f".{name}.part"
    im.save(t, "PNG", dpi=(300, 300))
    os.replace(t, folder / name)


def folder_of(d: dict) -> Path:
    return Path(d["folder"]) if d.get("folder") else home()


def add(out, cut: Image.Image, name: str, sure: bool, where: dict) -> str:
    """One logo that was found. The same logo is kept once, by its best copy; the other places are written down. Gives its id, or "" when the reader said that it is no logo."""
    done = clean(cut)
    v = _look(done)
    with _L:
        d = load(out)
        if any(_same(v, n) > .93 for n in d["no"]):
            return ""
        near = max(((_same(v, i["look"]), k) for k, i in d["items"].items() if not (sure and i["sure"] and name.casefold() != i["name"].casefold())), default=(0, ""))       # two captions that differ are two logos
        folder = folder_of(d)
        if near[0] > .9:
            k = near[1]
            i = d["items"][k]
            if where not in i["from"]:
                i["from"] = [w for w in i["from"] if (w["pid"], w["page"]) != (where["pid"], where["page"])][-40:] + [where]
            if i.get("rule", 0) < RULE and not i["yours"] and not i["sure"] and name != i["name"]:      # a name from an older rule can be the crumbs of a drawing
                _rename(folder, i, name)
                i.update(sure=bool(name and sure), guess="")
            i["rule"] = RULE
            if name and not i["yours"] and (not i["name"] or sure and not i["sure"]):
                _rename(folder, i, name)
                i["sure"] = sure
            w = _worth(cut)
            if w > 1.12 * i["worth"] and not i["own"]:       # a better copy
                cut.save(_own(out) / f"{k}.png")
                _write(folder, i["file"], done)
                i.update(worth=w, look=v, w=done.width, h=done.height, px=[cut.width, cut.height])
        else:
            k = hashlib.sha1(np.asarray(cut).tobytes()).hexdigest()[:12]
            _own(out).mkdir(parents=True, exist_ok=True)
            cut.save(_own(out) / f"{k}.png")
            f = _free(folder, name or "Unnamed logo")
            _write(folder, f, done)
            d["items"][k] = {"name": name, "sure": bool(name and sure), "yours": False, "own": False, "guess": "", "file": f, "look": v, "worth": _worth(cut), "w": done.width, "h": done.height, "px": [cut.width, cut.height],
                             "from": [where], "at": int(time.time()), "plain": False, "rule": RULE}
        _keep(out, d)
        return k


def _rename(folder: Path, i: dict, name: str) -> None:
    f = _free(folder, name or "Unnamed logo", i["file"])
    if f != i["file"]:
        if (folder / i["file"]).is_file():
            os.replace(folder / i["file"], folder / f)
        i["file"] = f
    i["name"] = name


# ---------------------------------------------------------------- looking
def name_of(im: Image.Image, o: dict) -> tuple[str, bool]:
    """The name, and whether it is sure: a caption is, a round seal and few letters are not."""
    if o["name"] and o["how"] == "panel" and o.get("under"):
        return o["name"], True
    x, y, w, h = o["box"]
    a = np.asarray(im.convert("RGB"))[y:y + h, x:x + w]
    t = ring(a)
    if len([q for q in t.split() if len(q) > 2]) >= 2:
        return t, False
    t = inside(a) or t
    return t or o["name"], bool(o["name"]) and t.lower() == o["name"].lower() and len(t) > 3


WALL = re.compile(r"(?i)\b(partner|partenaire|sponsor|logo|brand|marque|index(?:ed|ing|ation)|abstracting|supported by|soutien|avec le soutien|client|trusted by|collaborat|organi[sz]|affiliat|member of|accredit)|شركا|شريك|برعاية|رعاة|شعار")


def proof(im: Image.Image, got: list, title="", few=False) -> list[tuple[dict, str, bool]]:
    """What is surely a logo, with its name. An icon, a sign or a drawing looks the same: flat colours and a solid shape. So a logo has to show something more:
    words that are surely written in it, words around a seal, a caption or a heading that says what stands there, or the head of a short letter."""
    a, out = np.asarray(im.convert("RGB")), []
    if not got:
        return out
    crowd = [o for o in got if o["how"] in ("panel", "group")]
    wall = bool(WALL.search(title.replace("_", " "))) or bool(crowd) and bool(WALL.search(" ".join(q[4] for q in _read(a, "11"))))
    for o in got:
        x, y, w, h = o["box"]
        cut = a[y:y + h, x:x + w]
        if o["name"] and o["how"] == "panel" and o.get("under"):
            out.append((o, o["name"], True, wall))
            continue
        t = ring(cut)
        t = t if len([q for q in t.split() if len(q) > 2]) >= 2 else (read_(cut) if o["how"] == "put" else "") or written(cut)
        if not t and wall and o in crowd:               # it stands among logos, so a less certain reading may be proposed
            t = inside(cut)
        if o["how"] == "head" and t.islower() and len(t) < 5:       # the crumbs of two titles printed over each other
            t = ""
        if o["how"] == "put" and (re.match(r"(?i)page \d", t) or not t and re.search(r"(?i)\bcv\b|curriculum|r[ée]sum[ée]", title)):
            continue
        ok = bool(t) or wall and (o in crowd or o["how"] == "alone") or few and o["how"] == "head" or o["how"] == "put"
        out.append((o, t, bool(o["name"]) and t.lower() == o["name"].lower() and len(t) > 3, ok))
    said = [t.casefold() for o, t, _, _ in out if o in crowd and o["how"] == "group" and t]
    if said and max(map(said.count, said)) > 2:         # LSTM, LSTM, LSTM: the boxes of a drawing
        out = [x for x in out if x[0] not in crowd]
        crowd = []
    most = crowd and sum(bool(t) and not o.get("under") for o, t, _, _ in out if o in crowd) >= .5 * len(crowd)       # most of a wall can be read: the others are logos too
    return [(o, t, sure) for o, t, sure, ok in out if ok or most and o in crowd]


COVER = re.compile(r"(?i)\b(?:th[eè]se|thesis|dissertation|m[ée]moire|rapport|report|projet|project|universit|facult|institut|minist|pr[ée]sent[ée]|submitted|jury)|جامعة|وزارة|أطروحة|مذكرة")
HOUSE = re.compile(r"(?i)^\W*((?:universit[éey]|facult[éey]|institut|[ée]cole|centre|center|laborato|minist|academy|acad[ée]mie|college|coll[èe]ge|school|department of|société|association|fondation|foundation)\w*\b.*)|((?:جامعة|كلية|المعهد|معهد|المدرسة|وزارة|مركز|مخبر)\s.*)")


def _houses(out, pid: str, page: int) -> list[str]:
    """The institutions named in the head of a page, each on lines of its own."""
    from .library import read_json
    rows = [x for t in read_json(Path(out) / "papers" / pid / "text.json", []) if t.get("p") == page for x in t["l"]]
    if not rows:
        return []
    low, got = max(x[3] for x in rows) * .24, []
    for n, x in enumerate(rows):
        if x[1] > low or not (m := HOUSE.match(x[4])) or len(x[4]) > 90:
            continue
        t = (m[1] or m[2]).strip()
        if n + 1 < len(rows) and rows[n + 1][1] - x[3] < 1.2 * (x[3] - x[1]) and re.match(r"(et|de|du|des|of|and|for)\s", rows[n + 1][4]):       # the name goes on in the next line
            t += " " + rows[n + 1][4].strip()
        got.append(re.sub(r"\s+", " ", t).strip(" ,;:-+")[:80])
    return list(dict.fromkeys(got))


def _asked(out, got: dict) -> int:
    """Write the questions down, all at once."""
    n = 0
    with _L:
        d = load(out)
        for k, (known, t) in got.items():
            if k in d["items"] and not d["items"][k]["name"]:
                d["items"][k].update(asked=RULE, near=known, **({"guess": t} if t else {}))
                n += bool(t)
        if got:
            _keep(out, d)
    got.clear()
    return n


def propose(out, stop=lambda: False) -> int:
    """A question for every logo without a name: what a like one is called, what stands along its foot, or the only institution in the head of a page with only this logo. The reader says if it is right."""
    n = 0
    d = load(out)
    known = sum(bool(j["yours"] and j["name"]) for j in d["items"].values())
    alone, got, last = {}, {}, time.monotonic()
    for k, i in d["items"].items():
        for w in i["from"]:
            alone.setdefault((w["pid"], w["page"]), set()).add(k)
    for k, i in d["items"].items():
        if i["name"] or i["guess"] or i["own"]:
            continue
        if i.get("asked") == RULE and i.get("near") == known:      # asked before, and nothing new was named since: the file stays as it is
            continue
        near = max(((_same(i["look"], j["look"]), j["name"]) for j in d["items"].values() if j["yours"] and j["name"]), default=(0, ""))
        t = near[1] if near[0] > .75 else ""
        if not t and i.get("asked") != RULE and not stop() and (f := _own(out) / f"{k}.png").is_file():
            with Image.open(f) as im:
                t = under(np.asarray(im.convert("RGB")))
            if not t:
                t = next((h[0] for w in i["from"] if len(alone[w["pid"], w["page"]]) == 1 and len(h := _houses(out, w["pid"], w["page"])) == 1), "")
        got[k] = known, t
        if time.monotonic() - last > 10:
            n, last = n + _asked(out, got), time.monotonic()
    return n + _asked(out, got)


def found(f, title="", step=lambda *a: None) -> list[tuple]:
    """What can be cut out of one file: (picture, name, sure, page). It writes nothing, so that it can run in a process of its own."""
    got, f = [], Path(f)
    try:
        few = f.suffix.lower() == ".pdf" and _pages(f) <= 3
        for im, page, sheet in views(f):
            step(0, 0)
            for o, name, sure in proof(im, spots(im, sheet)[:60], f"{title} {f.stem}" if f.suffix.lower() in PICTURES or re.search(r"(?i)\bcv\b|curriculum", f"{title} {f.stem}".replace("_", " ")) else "", few):
                got.append((cut_out(im, o["box"]), name, sure, page))
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, Image.DecompressionBombError):
        pass                                             # a damaged file has no logos
    return got


def search(out, f: Path, pid: str, title="", stop=lambda: False, helper=None) -> int:
    from .keeper import Stopped

    def step(*_):
        if stop():
            raise Stopped
    try:
        got = helper.call("logos:found", str(f), title, step=step) if helper else found(f, title, step)
    except (Stopped, ValueError, RuntimeError):          # stopped, or this file broke the helper: it is not tried again
        return 0
    return sum(bool(add(out, cut, name, sure, {"pid": pid, "page": page, "title": title[:120]})) for cut, name, sure, page in got)


def _pages(f: Path) -> int:
    import pypdfium2 as pdfium
    try:
        with pdfium.PdfDocument(str(f)) as pdf:
            return len(pdf)
    except pdfium.PdfiumError:
        return 0


def _files(out, papers: list):
    from .library import original
    for m in papers:
        if m.get("private"):
            continue
        f = original(Path(out), m["id"])
        if f and f.suffix.lower() in (".pdf", *OFFICE, *PICTURES):
            try:
                yield m, f, f"{f.stat().st_size}.{int(f.stat().st_mtime)}"
            except OSError:
                continue


def waiting(out, papers: list) -> list:
    seen = load(out)["seen"]
    return [(m, f, s) for m, f, s in _files(out, papers) if seen.get(m["id"]) != s]


_ALL: dict = {}


def _count(out, papers: list, seen: dict) -> tuple[int, int]:
    """How many files wait and how many there are, for the page. The files themselves are looked up only when the shelves changed, or every five minutes."""
    from .library import origin
    mark = (str(out), id(papers), len(papers), id(origin(out)))
    if _ALL.get("mark") != mark or time.monotonic() - _ALL["at"] > 300:
        _ALL.update(mark=mark, at=time.monotonic(), files=[(m["id"], s) for m, _, s in _files(out, papers)], keep=papers)
    return sum(seen.get(i) != s for i, s in _ALL["files"]), len(_ALL["files"])


def look(out, papers: list, step=lambda *a: None, stop=lambda: False, helper=None) -> str:
    """All files that were not looked at yet. It can stop in between and go on later."""
    todo, n, done, last = waiting(out, papers), 0, {}, time.monotonic()

    def note():
        if done:
            with _L:
                d = load(out)
                d["seen"].update(done)
                _keep(out, d)
            done.clear()
    from . import sight
    with sight.Memory(out) as M:                         # identity papers are never opened for this
        never = {r[0] for r in M.db.execute("SELECT p.pid FROM places p JOIN pics q ON q.mark = p.mark WHERE q.kind = 'identity'")}
    for at, (m, f, s) in enumerate(todo, 1):
        if stop():
            break
        step(at, len(todo))
        if m["id"] not in never:
            n += search(out, f, m["id"], m.get("title") or f.name, stop, helper)
        if not stop():
            done[m["id"]] = s
        if time.monotonic() - last > 10:
            last = time.monotonic()
            note()
    note()
    if not stop():
        propose(out, stop)
    k = len(load(out)["items"])
    return f"{k} logos are in the folder." if k != 1 else "1 logo is in the folder."


# ---------------------------------------------------------------- for the page and for FlowCraft
def _adopt(out) -> None:
    """The folder belongs to the reader: a file that was renamed there keeps its place here, and a picture that was put there is a logo too."""
    with _L:
        d = load(out)
        folder = folder_of(d)
        try:
            mark = (str(out), str(folder), folder.stat().st_mtime_ns, sorted(i["file"] for i in d["items"].values()))
        except OSError:
            return
        if _ALL.get("folder") == mark:                  # nothing came, went or was renamed there
            return
        known = {i["file"] for i in d["items"].values()}
        new = [f for f in sorted(folder.glob("*")) if f.suffix.lower() in PICTURES and f.name not in known and not f.name.startswith(".")][:200] if folder.is_dir() else []
        lost = {k: i for k, i in d["items"].items() if not (folder / i["file"]).is_file()} if new else {}
        for f in new:
            try:
                with Image.open(f) as im:
                    im = im.convert("RGBA")
            except (OSError, ValueError, Image.DecompressionBombError):
                continue
            v = _look(im)
            k = next((k for k, i in lost.items() if _same(v, i["look"]) > .985), None)
            if k:
                lost.pop(k)
                d["items"][k].update(file=f.name, name=f.stem, sure=True, yours=True)
            else:
                k = hashlib.sha1(f.read_bytes()).hexdigest()[:12]
                _own(out).mkdir(parents=True, exist_ok=True)
                im.save(_own(out) / f"{k}.png")
                d["items"][k] = {"name": f.stem, "sure": True, "yours": True, "own": True, "guess": "", "file": f.name, "look": v, "worth": 1e9, "w": im.width, "h": im.height, "px": None, "from": [], "at": int(time.time()), "plain": False}
        if new:
            _keep(out, d)
            mark = (*mark[:3], sorted(i["file"] for i in d["items"].values()))
        _ALL["folder"] = mark


def doubt(i: dict) -> bool:
    return i.get("rule", 0) < RULE and not i["yours"] and not i["own"] and not i["sure"]


def about(out, papers: list) -> dict:
    _adopt(out)
    d = load(out)
    folder, titles = folder_of(d), {m["id"]: m.get("title") or "" for m in papers if not m.get("private")}
    left, all_ = _count(out, papers, d["seen"])
    rows, here = [], {f.name for f in folder.iterdir()} if folder.is_dir() else set()
    for k, i in d["items"].items():
        if not left and doubt(i):                       # an older rule took it for a logo, and the new one did not find it again
            continue
        rows.append({"id": k, **{x: i[x] for x in ("name", "sure", "yours", "guess", "file", "w", "h", "px", "plain")}, "here": i["file"] in here,
                     "from": [{**w, "title": titles.get(w["pid"], w["title"]), "gone": w["pid"] not in titles} for w in i["from"]][::-1][:12]})
    rows.sort(key=lambda r: (not r["name"], r["name"].casefold()))
    return {"on": d["on"], "folder": str(folder), "rows": rows, "waiting": left, "doubt": 0 if left else sum(doubt(i) for i in d["items"].values()), "all": all_, "no": len(d["no"])}


def file(out, k: str, found=False) -> Path | None:
    d = load(out)
    i = d["items"].get(k)
    if not i:
        return None
    f = _own(out) / f"{k}.png" if found else folder_of(d) / i["file"]
    return f if f.is_file() else _own(out) / f"{k}.png" if (_own(out) / f"{k}.png").is_file() else None


def small(out, k: str) -> Path | None:
    """The picture for the page, which shows it a few centimetres wide: made once, and again when the logo changed."""
    f = file(out, k)
    if not f:
        return None
    t = _own(out) / "small" / f"{k}.webp"
    try:
        if t.is_file() and t.stat().st_mtime >= f.stat().st_mtime:
            return t
        with Image.open(f) as im:
            im = im.convert("RGBA")
        im.thumbnail((480, 480), Image.LANCZOS)
        t.parent.mkdir(parents=True, exist_ok=True)
        part = t.with_name(f"{k}.{threading.get_ident()}.part")
        im.save(part, "WEBP", quality=88, method=2)
        os.replace(part, t)
        return t
    except (OSError, ValueError):                        # it is shown as it is
        return f


def do(out, b: dict) -> dict:
    """What the reader decides about one logo."""
    what, k = b.get("do"), str(b.get("id") or "")
    with _L:
        d = load(out)
        folder, i = folder_of(d), d["items"].get(k)
        if what == "on":
            d["on"] = bool(b.get("on"))
        elif not i:
            raise ValueError("This logo was not found.")
        elif what == "name":
            t = " ".join(str(b.get("name") or "").split())[:80]
            if not t:
                raise ValueError("Write a name first.")
            _rename(folder, i, t)
            i.update(sure=True, yours=True, guess="")
            for j in d["items"].values():               # another copy of it, in grey or badly scanned, is asked about with the same name
                if j is not i and not j["yours"] and not j["name"] and _same(i["look"], j["look"]) > .75:
                    j["guess"] = t
        elif what == "plain":                           # as it was found, or cleaned
            i["plain"] = bool(b.get("plain"))
            with Image.open(_own(out) / f"{k}.png") as im:
                im = im.convert("RGB") if i["plain"] else clean(im)
            _write(folder, i["file"], im)
            i.update(w=im.width, h=im.height, own=i["plain"])
        elif what == "no":                              # not a logo: its file goes to the recycle bin and it does not come back
            if (folder / i["file"]).is_file():
                from .moves import to_bin
                to_bin(folder / i["file"])
            d["no"] = (d["no"] + [i["look"]])[-3000:]
            del d["items"][k]
        else:
            raise ValueError("The request could not be read.")
        _keep(out, d)
    return {}


ASK = {"type": "object", "properties": {"name": {"type": "string", "maxLength": 80}}, "required": ["name"]}


def guess(out, sp, k: str, halt=lambda: False) -> str:
    """The model that sees says whose logo it is. It is only a proposal: the reader confirms it."""
    from . import sight
    w, f = sight.seer(sp), file(out, k, True)
    if not w or not f:
        raise ValueError("The describer is not here yet. Fetch it first.")
    with Image.open(f) as im:
        im = im.convert("RGB")
    im = im.resize((round(im.width * 512 / max(im.size)), round(im.height * 512 / max(im.size))), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=90)
    say = 'This is a logo or an emblem. Which company, brand, institution or country does it belong to? Read the words on it first. Answer with its short name only. If you are not sure, answer with an empty name.'
    msg = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()}}, {"type": "text", "text": say}]}]
    with sight._ONE:
        raw = sp.see(w, msg, ASK, halt)
    try:
        t = " ".join(str(json.loads(raw).get("name") or "").split())[:80]
    except (ValueError, AttributeError):
        t = ""
    if re.fullmatch(r"(?i)(unknown|not sure|none|n/?a|empty|logo|emblem|brand|company)?\W*", t):
        t = ""
    with _L:
        d = load(out)
        if k in d["items"]:
            d["items"][k]["guess"] = t or "?"
            _keep(out, d)
    return t


def guess_all(out, sp, step) -> str:
    """Names for all that have none, one after the other."""
    todo = [k for k, i in load(out)["items"].items() if not i["yours"] and not i["sure"] and not i["guess"]]
    n = 0
    for at, k in enumerate(todo, 1):
        step(at, len(todo))
        n += bool(guess(out, sp, k))
    return f"{n} names proposed. Look at each one, then press Yes." if n else "No name could be proposed."
