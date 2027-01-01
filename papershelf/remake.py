"""A photographed page drawn again: real letters, clean lines, frames, ornaments and pictures, each in its place and each one editable.

The page becomes a list of things: {w, h, items: [...], colours}. Sizes are in points, from the top left.
  text   {lines: [{x, y, w, runs: [{t, b, i, c, u} or {f: LaTeX, w, h: [above, below the line], s: how sure, d: as it was printed}], at}], font, size, stretch, lead, align, kind}
  table  {x, y, w, h, xs, ys, cells: [[row, column, to row, to column]], stroke, sw}      the words in it are texts with `cell`
  rect   {x, y, w, h, r: [4 corners], fill, stroke, sw}      line {x0, y0, x1, y1, stroke, sw}
  path   {d, fill}            a small drawing or an ornament, traced
  image  {x, y, w, h, src}    mark {x, y, w, h, fill}  a highlighter
Things with the same `g` belong together: a table with its words, a figure with its letters.
`layer` is "notes" for what a reader added by hand (writing, highlighter, underlining), so that it can be shown or left out.
"""
from __future__ import annotations

import base64
import io
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import cutout, eyes, flat, kept, pieces, sense, typeset

TYPES = Path(__file__).parent / "web" / "types"
DISPLAY = ("newsreader-display", "playfair-display", "gelasio", "tinos", "eb-garamond")
SERIF = ("newsreader", "tinos", "caladea", "eb-garamond", "gelasio", "playfair-display")
SANS = ("source-sans-3", "arimo", "carlito", "montserrat")
FAMILY = {"newsreader": "Newsreader", "newsreader-display": "Newsreader Display", "tinos": "Tinos", "caladea": "Caladea", "eb-garamond": "EB Garamond", "gelasio": "Gelasio", "playfair-display": "Playfair Display", "source-sans-3": "Source Sans 3", "arimo": "Arimo", "carlito": "Carlito", "montserrat": "Montserrat", "caveat": "Caveat"}
STYLES = ((0, 0), (0, 1), (1, 0), (1, 1))        # bold, italic
PICTURE = ("image", "chart", "header_image", "footer_image", "seal")


@lru_cache(maxsize=64)
def font(name: str, bold=0, italic=0, size=64):
    p = TYPES / f"{name}-{700 if bold else 400}-{'italic' if italic else 'normal'}.woff2"
    if not p.exists():
        p = TYPES / f"{name}-{700 if bold else 400}-normal.woff2"
    return ImageFont.truetype(str(p if p.exists() else TYPES / f"{name}-400-normal.woff2"), size)


@lru_cache(maxsize=20000)
def _print(name, bold, italic, text, apart=0):
    """The word as this font prints it at size 64: its picture without margins, and where the baseline is."""
    f = font(name, bold, italic)
    b = f.getbbox(text, anchor="ls")
    w, h = b[2] - b[0] + apart * (len(text) - 1), b[3] - b[1]
    if w < 2 or h < 2:
        return None
    im = Image.new("L", (w + 4, h + 4), 0)
    if apart:
        for i, c in enumerate(text):
            ImageDraw.Draw(im).text((2 - b[0] + f.getlength(text[:i]) + apart * i, 2 - b[1]), c, font=f, fill=255, anchor="ls")
    else:
        ImageDraw.Draw(im).text((2 - b[0], 2 - b[1]), text, font=f, fill=255, anchor="ls")
    a = np.asarray(im, np.float32)
    ys, xs = np.flatnonzero((a > 90).any(1)), np.flatnonzero((a > 90).any(0))
    if not len(ys):
        return None
    return a[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1], (-b[1] + 2) - ys[0]


def width(name, bold, italic, text) -> float:
    return font(name, bold, italic, 256).getlength(text) / 256


def ink(a: np.ndarray) -> np.ndarray:
    a = a.astype(np.float32)
    return np.clip(255 - .5 * a.max(2) - .5 * a.mean(2), 0, 255)


def _alike(c, name, style, text) -> tuple[float, float, float, float]:
    """How well a printed word fits this picture of a word: likeness, stretch, size, share of the height above the baseline."""
    import cv2
    got = _print(name, *style, text)
    if got is None:
        return -1.0, 1.0, 0.0, 1.0
    r, up = got
    h, w = c.shape
    if len(text) > 2 and text.upper() == text and (w / h) / (r.shape[1] / r.shape[0]) > 1.05:      # capitals set apart
        more = round(((w / h) * r.shape[0] - r.shape[1]) / (len(text) - 1))
        if 0 < more < 24:
            r, up = _print(name, *style, text, more)
    H, W = 30, max(6, int(30 * w / h))
    A, B = (cv2.GaussianBlur(cv2.resize(x, (W, H), interpolation=cv2.INTER_AREA), (0, 0), .9) for x in (c, r))
    A, B = A - A.mean(), B - B.mean()
    n = float((A * B).sum() / math.sqrt(float((A * A).sum() * (B * B).sum()) + 1e-6))
    return n, (w / h) / (r.shape[1] / r.shape[0]), 64 * h / r.shape[0], up / r.shape[0]


class Word:
    __slots__ = ("t", "box", "fit", "style", "sure", "at", "lean", "low")

    def __init__(self, t, box, sure=1.0):
        self.t, self.box, self.sure, self.fit, self.style = t, box, sure, {}, (0, 0)
        self.low = 0


class Line:
    """One printed line: its words, its place, its colour. `ink` is its own straight picture; `put` leads from there back to the page."""

    def __init__(self, t, box, words, sure, light=False):
        self.t, self.box, self.words, self.sure, self.light = t, box, words, sure, light
        self.base, self.size, self.colour, self.under, self.hand = box[3], box[3] - box[1], "#000000", [], False


FIRST = re.compile(r"^1[º°oèéeë][rf][º°oeéè]$")      # the small raised letters of "1ère"
SLIPS = re.compile(r"^(\W*)([dD])((?:asse[srz]?|assement|assique|assiques|ient|ients|imat|inique|ôture|avier|airement)\W*)$")      # "cl" seen as "d": none of these is a word with a d


def _lowered(L, w) -> int:
    """How many digits after the letters of a word are printed small and low, as in Z₁; 0 where none are."""
    q = re.fullmatch(r"([A-Za-zΑ-ω]{1,3})(\d{1,2})[=,;.:)]?", w.t)
    if not q or min(L[w.box[1]:w.box[3], w.box[0]:w.box[2]].shape) < 2:       # a word without a place of its own; OpenCV would not survive it
        return 0
    import cv2
    m = (L[w.box[1]:w.box[3], w.box[0]:w.box[2]] > 90).astype(np.uint8)
    _, _, st, _ = cv2.connectedComponentsWithStats(m)
    H = m.shape[0]
    runs = sorted((v for v in st[1:] if v[3] > .3 * H and v[4] > 6), key=lambda v: v[0])      # the letters, in order; dots and bars are none
    n = len(q[1]) + len(q[2])
    if not runs or len(runs) > n:
        return 0
    x0, x1 = min(v[0] for v in runs), max(v[0] + v[2] for v in runs)
    def rows(a, b):                             # from where to where the ink goes there: the letters may touch each other
        y = np.flatnonzero(m[:, int(a):max(int(a) + 1, int(b))].any(1))
        return (int(y[0]), int(y[-1]) + 1) if len(y) else (0, H)
    (t, b), (t1, b1) = rows(x0, x0 + .8 * (x1 - x0) / n), rows(x1 - .6 * (x1 - x0) / n, x1)
    return len(q[2]) if t1 > t + .25 * (b - t) and b1 > b + .05 * (b - t) and b1 - t1 < .85 * (b - t) else 0


def _split(L, t, at, each) -> list[Word]:
    """Cut a line into its words at the wide gaps nearest to the spaces that were read."""
    H, W = L.shape
    col = (L > 70).any(0)
    gaps, s = [], None
    for i in range(W + 1):
        full = i == W or col[i]
        if not full and s is None:
            s = i
        elif full and s is not None:
            gaps.append((s, i))
            s = None
    # each space gets a gap of its own, from left to right, so that all of them together fit best
    gaps = [g for g in gaps if g[0] > 0 and g[1] < W]
    spaces = [(i, (at[i - 1] + at[i + 1]) / 2 * W) for i, c in enumerate(t) if c == " " and 0 < i < len(t) - 1]
    best = {-1: (0.0, ())}                      # the last gap that was given away: (how well it fits, the cuts)
    for i, x in spaces:
        more = {}
        for last, (v, cuts) in best.items():
            for n, g in enumerate(gaps):
                far = abs((g[0] + g[1]) / 2 - x)
                if n > last and far < .8 * H:
                    w = v + H + (g[1] - g[0]) - .3 * far
                    if n not in more or w > more[n][0]:
                        more[n] = (w, (*cuts, (g, i)))
        for n, q in more.items():
            if n not in best or q[0] > best[n][0]:
                best[n] = q
    cuts = max(best.values(), key=lambda q: q[0])[1]
    out, a, k = [], 0, 0
    for g, i in [*cuts, ((W, W), len(t))]:
        m = L[:, a:g[0]] > 70
        if len(t) == 1 and m.any():             # a large first letter: only the letter, not the text beside it
            import cv2
            n, lab, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8))
            m = lab == 1 + int(st[1:, 4].argmax())
        xs, ys = np.flatnonzero(m.any(0)), np.flatnonzero(m.any(1))
        if len(xs) and t[k:i].strip():
            said, x0, x1, sure = t[k:i].strip(), a + int(xs[0]), a + int(xs[-1]) + 1, float(np.mean(each[k:i] or [1]))
            if " " not in said:
                left = k + len(t[k:i]) - len(t[k:i].lstrip())
                out += _apart(L, said, [v * W for v in at[left:left + len(said)]], x0, x1, sure)
                a, k = g[1], i + 1
                continue
            for q in re.finditer(r"\S+", said):  # printed without a gap that can be seen
                out.append(Word(q[0], [x0 + int((x1 - x0) * q.start() / len(said)), int(ys[0]), x0 + int((x1 - x0) * q.end() / len(said)), int(ys[-1]) + 1], sure))
        elif t[k:i].strip() and out:            # what was read is never lost
            out[-1].t += " " + t[k:i].strip() if len(t[k:i].strip()) > 1 else t[k:i].strip()
        a, k = g[1], i + 1
    return out


def _apart(L, t, mid, x0, x1, sure) -> list[Word]:
    """One word as it was read, in pieces where the paper shows a wide gap: "a-le" is "a- le", and a tick that stands beside a word is no part of it."""
    H = L.shape[0]
    ink = np.flatnonzero((L[:, x0:x1] > 70).any(0)) + x0
    runs = np.split(ink, np.flatnonzero(np.diff(ink) > .2 * H) + 1)      # between the letters of a word there is never so much
    def word(said, a, b):
        ys = np.flatnonzero((L[:, a:b] > 70).any(1))
        return Word(said, [a, int(ys[0]), b, int(ys[-1]) + 1], sure)
    if len(runs) < 2 or len(mid) != len(t) or len(t) < 2:
        return [word(t, x0, x1)]
    each = (mid[-1] - mid[0]) / max(1, len(t) - 1)
    while len(runs) > 1 and runs[-1][0] > mid[-1] + .75 * each and runs[-1][0] - runs[-2][-1] > .24 * H:
        runs.pop()
    while len(runs) > 1 and runs[0][-1] < mid[0] - .75 * each and runs[1][0] - runs[0][-1] > .24 * H:
        runs.pop(0)
    out, k = [], 0
    for r, q in zip(runs, runs[1:]):
        cut = (r[-1] + q[0]) / 2
        near = [n for n in range(k + 1, len(t)) if (t[n - 1] in ",;:.)✓✔√•" or t[n - 1] in "-–" and n > 1 and t[n - 2].isalnum() or t[n] == "(") and re.match(r"[\w(]", t[n]) and abs((mid[n - 1] + mid[n]) / 2 - cut) < 1.3 * each + .2 * H]
        if near and not re.fullmatch(r"[\d.,:/()-]+", t):
            n = min(near, key=lambda n: abs((mid[n - 1] + mid[n]) / 2 - cut))
            a = int(runs[0][0]) if not out else out[-1][2]
            out.append([t[k:n], a, int(q[0]), int(r[-1]) + 1])
            k = n
    if not out:
        return [word(t, int(runs[0][0]), int(runs[-1][-1]) + 1)]
    return [*(word(v[0], v[1], v[3]) for v in out), word(t[k:], out[-1][2], int(runs[-1][-1]) + 1)]


def _hex(c) -> str:
    return "#" + "".join(f"{int(np.clip(round(float(v)), 0, 255)):02x}" for v in c)


def _colour(a, I, box, light=False) -> str:
    x0, y0, x1, y1 = [int(v) for v in box]
    p, i = a[y0:y1, x0:x1].reshape(-1, 3), I[y0:y1, x0:x1].reshape(-1)
    if not len(i):
        return "#111111"
    if not (i > 60).any():
        return "#141414"
    c = np.median(p[i >= max(60, np.percentile(i, 96) * .93)], axis=0)
    if light and p.min(1).max() > 225:         # small white letters are mostly soft edge
        return "#ffffff"
    if not light:                               # the darkest dots of thin red letters are nearly black: the hue comes from all of them
        way = (255 - p[i > max(60, .5 * np.percentile(i, 96))].astype(float)).mean(0)
        if way.min() < .92 * way.max():
            part = way / way.max()
            c = 255 - (part ** 3 if part.min() > .7 else part) * (255 - c.min())
    return "#ffffff" if light and c.min() > 200 else _hex(c)


def _rgb(h) -> np.ndarray:
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)


def _settle(colours: Counter) -> dict:
    """The ink most used on the page is black, however the light tinted it; other inks keep their colour, and nearly equal ones become one."""
    tone = lambda c: float((255 - _rgb(c)).min() / max(1.0, (255 - _rgb(c)).max()))
    dark = [(c, n) for c, n in colours.items() if _rgb(c).min() < 200]
    tones = sorted((tone(c), n) for c, n in dark)
    half, usual = sum(n for _, n in tones) / 2, 1.0
    for t, n in tones:
        usual, half = t, half - n
        if half <= 0:
            break
    if usual < .5:                              # a page printed in a coloured ink
        usual = 1.0
    kept, out = [], {}
    for c, n in colours.most_common():
        if _rgb(c).min() > 215:
            out[c] = "#ffffff"
        elif tone(c) > (.87 if usual < .95 else .74 if n < 6 else .8) * usual:
            out[c] = "#161616"
        else:
            near = next((k for k in kept if np.abs(_rgb(k) - _rgb(c)).max() < 34), None)
            if near is None:
                kept.append(near := c)
            out[c] = near
    return out


# ---------- drawings ----------
class Piece:
    """The ink in one box of a page, with a little room around it. It is asked with the places of the page, as the page itself, and needs a hundredth of its memory."""
    __slots__ = ("a", "x", "y", "shape")

    def __init__(self, page, box, room=8):
        self.shape, self.x, self.y = page.shape, max(0, int(box[0]) - room), max(0, int(box[1]) - room)
        self.a = np.array(page[self.y:int(box[3]) + room, self.x:int(box[2]) + room])

    def __getitem__(self, at):
        r, c = at
        return self.a[max(0, r.start - self.y):max(0, r.stop - self.y), max(0, c.start - self.x):max(0, c.stop - self.x)]


def trace(I, box, k, x0, y0, least=70) -> str:
    """The dark shapes in this box as one smooth outline (SVG path, in points)."""
    import cv2
    a, b, c, d = [int(v) for v in (max(0, box[0] - 3), max(0, box[1] - 3), min(I.shape[1], box[2] + 3), min(I.shape[0], box[3] + 3))]
    g = I[b:d, a:c]
    if not g.size or g.max() < least:
        return ""
    up = 3
    g = cv2.GaussianBlur(cv2.resize(g, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC), (0, 0), 1.1)
    lim = max(least * .8, .47 * np.percentile(g, 99.5))
    out = []
    for p in cv2.findContours((g > lim).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[0]:
        p = p[:, 0].astype(np.float32)
        if len(p) < 10:
            continue
        n = min(5, max(1, len(p) // 12))        # the steps of the pixels are smoothed away
        q = np.concatenate([p[-n:], p, p[:n]])
        ker = np.ones(2 * n + 1) / (2 * n + 1)
        p = np.stack([np.convolve(q[:, z], ker, "valid") for z in (0, 1)], 1)
        p = cv2.approxPolyDP(p[:, None].astype(np.float32), .45, True)[:, 0]
        if len(p) < 3:
            continue
        p = np.stack([((p[:, 0] + .5) / up + a - x0) * k, ((p[:, 1] + .5) / up + b - y0) * k], 1)
        m = len(p)
        s = f"M{p[0][0]:.2f} {p[0][1]:.2f}"
        for i in range(m):
            p0, p1, p2, p3 = p[i - 1], p[i], p[(i + 1) % m], p[(i + 2) % m]
            t1, t2 = p2 - p0, p3 - p1
            seg = np.linalg.norm(p2 - p1)
            f1, f2 = (min(1 / 6, .33 * seg / max(1e-6, np.linalg.norm(t))) for t in (t1, t2))
            c1, c2 = p1 + t1 * f1, p2 - t2 * f2
            s += f"C{c1[0]:.2f} {c1[1]:.2f} {c2[0]:.2f} {c2[1]:.2f} {p2[0]:.2f} {p2[1]:.2f}"
        out.append(s + "Z")
    return "".join(out)


def _corner(m, k) -> list[float]:
    """The radius of each corner of a filled shape: how far the ink starts from it."""
    h, w = m.shape
    r = []
    for sy, sx in ((0, 0), (0, 1), (1, 1), (1, 0)):
        q = m[::-1] if sy else m
        q = q[:, ::-1] if sx else q
        n = min(h, w) // 2
        d = next((i for i in range(n) if q[i, i]), 0)
        r.append(round(min(d / .293, n) * k, 1) if d > 1 else 0)
    return r


def read_lines(page: Image.Image, skip=(), found=None, was=None) -> tuple[np.ndarray, np.ndarray, list]:
    """Every printed or written line outside the boxes to skip: [(line, its picture, what was read)]."""
    import cv2
    a = np.asarray(page.convert("RGB"))
    I = ink(a)
    quads = [q for q in eyes.find(page) if not any(b[0] - 6 < q[:, 0].mean() < b[2] + 6 and b[1] - 6 < q[:, 1].mean() < b[3] + 6 for b in skip)]
    crops, light, bends = [], [], []
    high = [max(np.linalg.norm(q[0] - q[3]), np.linalg.norm(q[1] - q[2])) for q in quads]
    usual = float(np.median(high)) if high else 0
    more = _missed(a, I, quads, usual, skip) if len(quads) > 4 else []
    quads, high = [*quads, *more], [*high, *[q[3, 1] - q[0, 1] for q in more]]
    _no_twice(I, quads)
    for q, hq in zip(quads, high):
        bend = _bend(I, q, usual) if len(quads) > 5 and hq > 1.55 * usual and np.linalg.norm(q[0] - q[1]) > 9 * usual else None
        c = eyes.take(a, q) if bend is None else Image.fromarray(cv2.remap(a, bend["mx"], bend["my"], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))
        light.append(float(np.median(np.asarray(c.convert("L")))) < 125)
        crops.append(c)
        bends.append(bend)
    out = []
    read = eyes.words(crops)
    if was is not None:                         # some lines of tables were taken away, and with them the foot of a letter: where the words are clearer with them, that reading stands
        old, gone = np.asarray(was.convert("RGB")), np.abs(np.asarray(was.convert("L")).astype(int) - np.asarray(page.convert("L")).astype(int)) > 60
        near = [n for n, (q, b) in enumerate(zip(quads, bends)) if b is None and gone[max(0, int(q[:, 1].min())):int(q[:, 1].max()) + 1, max(0, int(q[:, 0].min())):int(q[:, 0].max()) + 1].any()]
        for n, w in zip(near, eyes.words([eyes.take(old, quads[n]) for n in near])):
            if w["sure"] > read[n]["sure"] and abs(len(w["text"]) - len(read[n]["text"])) < 3:
                read[n] = w
    if found is not None:
        found += zip(quads, read)
    for q, w, dark, bend in zip(quads, read, light, bends):
        if not w["text"].strip() or w["sure"] < .5:
            continue
        if bend is not None:
            x, y = q[:, 0], bend["mid"]
            q = np.array([[x.min(), y.min() - bend["h"] / 2], [x.max(), y.min() - bend["h"] / 2], [x.max(), y.max() + bend["h"] / 2], [x.min(), y.max() + bend["h"] / 2]], np.float32)
        W, H = int(round(max(np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[3] - q[2])))), int(round(max(np.linalg.norm(q[0] - q[3]), np.linalg.norm(q[1] - q[2]))))
        if W < 4 or H < 6 or H > 1.6 * W and len(w["text"].strip()) > 2:
            continue
        M = cv2.getPerspectiveTransform(q.astype(np.float32), np.array([[0, 0], [W, 0], [W, H], [0, H]], np.float32))
        L = cv2.warpPerspective(I, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) if bend is None else cv2.remap(I, bend["mx"], bend["my"], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        L = np.clip(255 - L - 40, 0, 255) if dark else L.copy()
        _alone(L)
        ln = Line(w["text"].strip(), [int(max(0, q[:, 0].min())), int(max(0, q[:, 1].min())), int(min(a.shape[1], q[:, 0].max())), int(min(a.shape[0], q[:, 1].max()))], [], w["sure"], dark)
        ln.back = np.linalg.inv(M)
        if bend is not None:
            ln.curve = (bend["x0"], bend["mid"], bend["h"])
        out.append((ln, L, w))
    return a, I, out


def _no_twice(I, quads) -> None:
    """Two boxes on one row that share a letter: the box ends move to the gap between the words, so no number is read twice."""
    for i, q in enumerate(quads):
        for r in quads[i + 1:]:
            l, g = (q, r) if q[:, 0].mean() < r[:, 0].mean() else (r, q)
            h = min(l[3, 1] - l[0, 1], g[3, 1] - g[0, 1])
            a, b = float(g[[0, 3], 0].mean()), float(l[[1, 2], 0].mean())
            if h < 6 or abs(l[[1, 2], 1].mean() - g[[0, 3], 1].mean()) > .35 * h or not .15 * h < b - a < min(2.5 * h, .6 * min(np.ptp(l[:, 0]), np.ptp(g[:, 0]))):
                continue
            y, x0, x1 = float(g[[0, 3], 1].mean()), int(max(0, a - .8 * h)), int(b + .8 * h)
            bare = np.flatnonzero((I[int(max(0, y - .3 * h)):int(y + .3 * h) + 1, x0:x1] < 70).all(0))
            if not len(bare):
                continue
            runs = np.split(bare, np.flatnonzero(np.diff(bare) > 1) + 1)
            best = max(runs, key=len)
            if len(best) < .22 * h:
                continue
            l[[1, 2], 0], g[[0, 3], 0] = x0 + best[0] + .3 * len(best), x0 + best[-1] - .3 * len(best)


def _missed(a, I, quads, usual, skip) -> list:
    """A number that stands alone before a question ("3.") is easily missed: small pieces of ink on the height of a line, read again."""
    import cv2
    m = (I > 70).astype(np.uint8)
    for q in quads:
        cv2.fillPoly(m, [cv2.convexHull((q + np.sign(q - q.mean(0)) * .12 * usual).astype(np.int32))], 0)
    for b in skip:
        m[max(0, int(b[1])):int(b[3]), max(0, int(b[0])):int(b[2])] = 0
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((3, max(3, int(.45 * usual))), np.uint8)))
    rows = [(q[:, 1].mean(), q[:, 0].min(), q[:, 0].max()) for q in quads]
    got = []
    for x, y, w, h, _ in st[1:]:
        if .35 * usual < h < 1.1 * usual and .3 * usual < w < 2.6 * usual and any(abs(y + h / 2 - r[0]) < .35 * usual for r in rows):
            c = [x - 3, y + h / 2 - .55 * usual, x + w + 3, y + h / 2 + .55 * usual]
            got.append(np.array([[c[0], c[1]], [c[2], c[1]], [c[2], c[3]], [c[0], c[3]]], np.float32))
    got = got[:60]
    if not got:
        return []
    said = eyes.words([eyes.take(a, q) for q in got])
    return [q for q, w in zip(got, said) if w["sure"] > .8 and re.fullmatch(r"\(?(?:\d{1,2}|[a-h])[.)]", w["text"].strip())]


def _bend(I, q, high):
    """A long line on paper that is not flat: the way its middle goes, as the maps that lay it straight."""
    import cv2
    x0, y0, x1, y1 = int(max(0, q[:, 0].min())), int(max(0, q[:, 1].min() - .3 * high)), int(min(I.shape[1], q[:, 0].max() + 1)), int(min(I.shape[0], q[:, 1].max() + .3 * high))
    m = (I[y0:y1, x0:x1] > 70).astype(np.uint8)
    m = cv2.morphologyEx(cv2.dilate(m, np.ones((3, 3), np.uint8)), cv2.MORPH_CLOSE, np.ones((max(3, int(.12 * high)), int(1.5 * high)), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return None
    i = 1 + int(np.argmax(st[1:, 2]))
    if st[i][2] < .6 * (x1 - x0) or st[i][4] > 1.5 * high * st[i][2]:
        return None                             # two lines in one box, or no line
    own = lab == i
    xs = np.flatnonzero(own.any(0))
    mid = np.array([np.average(np.arange(own.shape[0]), weights=own[:, x]) for x in xs])
    c = np.polyfit((xs - xs.mean()) / 1000, mid, 4)
    off = np.abs(np.polyval(c, (xs - xs.mean()) / 1000) - mid)
    if off.mean() > .3 * high:
        return None
    X = np.arange(x1 - x0)
    way = np.polyval(c, (np.clip(X, xs[0], xs[-1]) - xs.mean()) / 1000) + y0
    if np.ptp(way) < .35 * high:
        return None
    h = int(1.25 * high)
    mx = np.repeat((X + x0).astype(np.float32)[None], h, 0)
    my = (way[None] + np.arange(h)[:, None] - h / 2).astype(np.float32)
    return {"mx": mx, "my": my, "x0": x0, "mid": way, "h": h}


def _alone(L) -> None:
    """Pieces of the lines above and below are taken out of the picture of a line."""
    import cv2
    h, w = L.shape
    n, lab, st, _ = cv2.connectedComponentsWithStats((L > 60).astype(np.uint8))
    for i in range(1, n):
        x, y, cw, ch, _ = st[i]
        if (y == 0 and ch < .3 * h or y + ch == h and ch < .22 * h) and cw < 6 * h:
            L[lab == i] = 0


def _place(ln, box) -> list[int]:
    """A box in the picture of a line, as a box of the page."""
    import cv2
    x0, y0, x1, y1 = box
    if getattr(ln, "curve", None):              # a line that was laid straight
        a, mid, h = ln.curve
        y = float(mid[int(np.clip((x0 + x1) / 2, 0, len(mid) - 1))]) - h / 2
        return [int(round(v)) for v in (a + x0, y + y0, a + x1, y + y1)]
    p = cv2.perspectiveTransform(np.array([[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]], np.float32), ln.back)[0]
    return [int(round(v)) for v in (p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max())]


def _unline(L):
    """Take the underlining out of the picture of a line. Returns it with the rows and columns where it was."""
    import cv2
    h, w = L.shape
    m = (L > 60).astype(np.uint8)
    run = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((1, max(18, int(1.1 * h))), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(run, np.ones((3, 9), np.uint8)))
    foot = _foot(np.where(cv2.dilate(run, np.ones((3, 3), np.uint8)) > 0, 0, L)) if run.any() else 0
    out = []
    for i in range(1, n):
        x, y, cw, ch, _ = st[i]
        if y + ch / 2 > foot - 1 and ch < .22 * h + 5 and cw > 1.7 * h:
            zone = lab == i
            L[zone] = 0
            out.append([x, y, x + cw, y + ch])
    return out


def _foot(L) -> float:
    p = np.convolve((L * (L > 50)).sum(1), [.25, .5, .25], "same")
    if not p.any():
        return float(len(p))
    low = np.flatnonzero(p > .42 * p.max())
    return float(low[-1] + 1)


_PLAIN = re.compile(r"(?<![A-Za-zÀ-ÿ])(?!arc|cosh|sinh|tanh|card|grad|sinc)[A-Za-zÀ-ÿ]{4,}")


def _written(im, box) -> bool:
    """A framed table with text in it was taken for a picture."""
    c = im.crop([int(v) for v in box])
    q = [[p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()] for p in eyes.find(c)]
    return len(q) > 5 and sum((b[2] - b[0]) * (b[3] - b[1]) for b in q) > .3 * c.width * c.height


def see(im: Image.Image, tell=lambda *_: None) -> dict:
    """Everything the models find on a photo."""
    tell("Turning the page")
    whole = im.size
    if im.mode in ("RGBA", "LA", "P"):          # what is see-through stands on white
        im = im.convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im).convert("RGB")
    im = flat.fair(im)
    whole = im.size
    im = flat.screen(im)
    shot = im.size != whole                     # taken from the screen of a phone
    im = flat.calm(im)
    dark = im if flat.night(im) and flat.light_letters(im, eyes.find(im, 1280)) else None       # it is read, and written again, as dark letters on white
    if dark:
        im = flat.day(im)
    ground = flat.drawn(im)                     # made by a program: it is flat and evenly lit already
    im, quads = flat.upright(im)
    fall = flat.lean(quads)
    if abs(fall) > (.35 if ground else 3):      # a few degrees are straightened with the rest of a photo; more would tear its tables
        im = flat.turned(im, fall, ground or np.median(np.asarray(im)[:8].reshape(-1, 3), axis=0))
        quads = None
    flat_ = flat.rolled(im)
    if flat_ is not im:
        im, quads = flat_, None
    if ground and flat.bent(im, eyes.find(im, 1600) if quads is None else quads) > .05:      # a scan of an open book has an even paper, and is bent all the same
        im = flat.straight(im)
    if ground:
        k = 2200 / max(im.size) if max(im.size) < 2200 else 1
        s = im.convert("RGB").resize((round(im.width * k), round(im.height * k)), Image.LANCZOS) if k > 1 else im.convert("RGB")
    else:
        tell("Making it flat")
        s = flat.straight(im, quads)
    W, H = s.size
    tell("Looking at its parts")
    parts = eyes.parts(s)
    mark = flat.watermark(s, .018 * H, [p["box"] for p in parts if p["kind"] in PICTURE and p["sure"] > .4])
    if mark:                                    # large grey letters behind the text are lifted off before anything is read; in the end they lie behind it again
        s = mark[0]
        parts = eyes.parts(s)
    edge = lambda b: (b[0] < .012 * W) + (b[1] < .012 * H) + (b[2] > .988 * W) + (b[3] > .988 * H)
    pics = [p for p in parts if p["kind"] in PICTURE and p["sure"] > (.4 if p["kind"] == "image" else .5) and (p["box"][2] - p["box"][0]) * (p["box"][3] - p["box"][1]) > .012 * W * H]
    pics = [p for p in pics if p["kind"] == "chart" or not (edge(p["box"]) >= 2 and any(q["kind"] in ("text", "table", "doc_title") for q in parts))]
    pics = [p for p in pics if p["kind"] != "image" or p["sure"] > .6 or not _written(s, p["box"])]
    if ground:                                  # a diagram is no photo on a page: its words and shapes are what is wanted
        pics = [p for p in pics if p["kind"] == "chart" and (p["box"][2] - p["box"][0]) * (p["box"][3] - p["box"][1]) < .55 * W * H or not flat.plain(s.crop([int(v) for v in p["box"]]))]
    if dark:                                    # photographs on a dark page keep their own light
        a_ = np.asarray(s).copy()
        for p in pics:
            if p["kind"] == "image":
                x0, y0, x1, y1 = [max(0, int(v)) for v in p["box"]]
                if x1 - x0 > 4 and y1 - y0 > 4:
                    a_[y0:y1, x0:x1] = np.asarray(flat.flip(Image.fromarray(a_[y0:y1, x0:x1])))
        s = Image.fromarray(a_)
    page, light = flat.even(s, [p["box"] for p in pics], ground)
    for p in pics:
        if p["kind"] == "chart":
            p["box"] = _chart(ink(np.asarray(page)), p["box"])
    tell("Reading its words")
    maths = [p for p in parts if p["kind"] in ("inline_formula", "display_formula") and not any(eyes._over(p["box"], q["box"]) > .6 for q in pics)]
    if maths:                                   # a sentence with a sign in it, or two numbered answers side by side, is no formula
        said = eyes.words([page.crop([int(v) for v in p["box"]]) for p in maths])
        maths = [p for p, w in zip(maths, said) if not (w["sure"] > .85 and (_PLAIN.search(w["text"]) or re.search(r"(?:^|\s)\d\. .*\s\d\. |[,;] \([a-h]\) .*\([a-h]\)", w["text"])))]
    bare = np.asarray(page).copy()
    for p in maths:
        x0, y0, x1, y1 = [int(v) for v in p["box"]]
        bare[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2] = 250
    ruled = None
    if ground:                                  # in low rows the words touch the lines of their table: they are read without them
        import cv2
        lines_ = cv2.dilate(typeset.rows_ruled(ink(np.asarray(page)), .0105 * H), np.ones((5, 5), np.uint8)) > 0
        for p in pics:
            lines_[max(0, int(p["box"][1])):int(p["box"][3]) + 1, max(0, int(p["box"][0])):int(p["box"][2]) + 1] = False
        if .0004 < lines_.mean() < .06:
            ruled = Image.fromarray(bare.copy())
            bare[lines_] = 255
    found = []
    a, I, rows = read_lines(Image.fromarray(bare), [p["box"] for p in pics], found, ruled)
    a = np.asarray(page)
    I = ink(a)
    heard: list = []
    lines, all_ = kept.arabic(page, found, heard, s)
    if lines and not all_:                      # a few Arabic lines on another page: they stay as they look, and a table with one of them stays whole
        hold = [p["box"] for p in parts if p["kind"] == "table" and any(_lies(b, p["box"]) > .7 for b in lines)]
        hold += [[b[0] - 6, b[1] - 5, b[2] + 6, b[3] + 5] for b in lines if not any(_lies(b, h) > .7 for h in hold) and not any(_lies(b, p["box"]) > .7 for p in pics)]
        pics = [*[p for p in pics if not any(_lies(p["box"], h) > .7 for h in hold)], *[{"box": h, "kind": "image", "sure": 1.0, "kept": 1} for h in hold]]
        rows = [r for r in rows if not any(_lies(r[0].box, h) > .5 for h in hold)]
        maths = [p for p in maths if not any(_lies(p["box"], h) > .5 for h in hold)]
    return {"found": found, "veil": mark and mark[1:], "arabic": lines, "heard": heard, "kept": all_, "shot": shot, "maths": maths, "flat": s, "parts": parts, "pics": pics, "page": page, "light": light, "a": a, "I": I, "rows": rows, "ground": ground}


def make(im: Image.Image, tell=lambda *_: None) -> dict:
    """The whole way from a photo to a page model."""
    return build(see(im, tell), tell)


def build(seen: dict, tell=lambda *_: None) -> dict:
    if seen.get("kept"):
        return kept.whole(seen)
    parts, pics, page, light, a, I = (seen[k] for k in ("parts", "pics", "page", "light", "a", "I"))
    raw = np.asarray(seen["flat"].convert("RGB")).astype(np.float32)
    got, forms = None, []
    if seen.get("maths") or sum(bool(typeset.LIKE.search(w["text"])) for _, _, w in seen["rows"]) > 1:                       # a page with formulas is read line by line, as an exercise sheet is
        from . import sheet
        tell("Reading its formulas")
        got = sheet.rows_of(seen)
        forms = [f for r in got["texts"] for f in r["forms"]]
    lines = []
    for ln, L, w in seen["rows"]:
        L = L.copy()
        ln.strokes = _unline(L)
        ln.words = _split(L, w["text"], w["at"], w["each"])
        for wd in ln.words:
            wd.t = SLIPS.sub(lambda m: m[1] + {"d": "cl", "D": "Cl"}[m[2]] + m[3], FIRST.sub("1ère", wd.t))
            wd.low = _lowered(L, wd)
        if not ln.words:
            continue
        ln.foot, ln.ink = _foot(L), L
        if len(w["text"].strip()) < 4 and not re.search(r"[gjpqyQJ,;()]", w["text"]) and (L > 70).any():         # the foot of a 7 or a 4 is thin
            ln.foot = max(ln.foot, float(np.flatnonzero((L > 70).sum(1) > 1)[-1] + 1) if ((L > 70).sum(1) > 1).any() else ln.foot)
        for wd in ln.words:
            wd.at = _place(ln, wd.box)
        ln.under = [_place(ln, u) for u in ln.strokes]
        ln.base = _place(ln, [0, ln.foot, L.shape[1], ln.foot])
        ln.base = (ln.base[1] + ln.base[3]) / 2
        lines.append(ln)
    if not lines:
        raise ValueError("No printed text was found on this picture.")
    tell("Recognising its letters")
    lines = typeset.without_formulas(lines, forms)
    names = _fonts(lines, parts)
    high = float(np.median([ln.box[3] - ln.box[1] for ln in lines]))
    lines = [ln for ln in lines if len(ln.t) > 2 or ln.sure > .9 or ln.top > .3 or ln.box[3] - ln.box[1] < 2.2 * high] or lines      # a large "letter" that was read with doubt and looks like none is a logo: it stays a picture
    if got:                                     # a remark in pencil among formulas fits no rule of its own
        sheet._print(lines, I)
        for ln in lines:
            ln.hand = ln.hand and ln.dark < .9 * got["dark"] or ln.dark < .74 * got["dark"] and not sheet.WORDY.search(ln.t)
    tall = .7 * float(np.median([ln.box[3] - ln.box[1] for ln in lines if not ln.hand and len(ln.t) > 3] or [ln.box[3] - ln.box[1] for ln in lines]))
    seen_by_eye = pieces.screen(raw, I)         # made by a computer: nothing on it was written by hand
    if seen_by_eye:                             # but a scan in black and white has an even paper too: what is much larger than the print and like no font at all was signed there
        fits = float(np.median([ln.top for ln in lines]))
        for ln in lines:
            ln.hand = ln.hand and ln.top < min(.2, fits - .3) and ln.box[3] - ln.box[1] > 1.35 * high
    elif seen.get("shot") and sum(ln.hand for ln in lines) < .2 * len(lines):
        for ln in lines:
            ln.hand = ln.hand and ln.sure < .85
    elif not got:                               # a line in the middle of printed ones, read without any doubt, is printed too
        T = [p["box"] for p in parts if p["kind"] in ("text", "list_item", "content")]
        at = lambda ln: next((n for n, b in enumerate(T) if b[0] - 8 < (ln.box[0] + ln.box[2]) / 2 < b[2] + 8 and b[1] - 5 < (ln.box[1] + ln.box[3]) / 2 < b[3] + 5), None)
        with_ = {at(ln) for ln in lines if not ln.hand and len(ln.t) > 8} - {None}
        for ln in lines:
            if ln.hand and ln.sure > .97 and len(ln.t) > 8 and at(ln) in with_:
                ln.hand = False
    figures = [p["box"] for p in got["drawn"]] if got else []
    found, bare = typeset.tables(I, lines, tall, [p["box"] for p in pics])
    found = [t for t in found if not any(eyes._over(t["box"], b) > .5 and len(t["cells"]) > 3 * sum(b[0] < (ln.box[0] + ln.box[2]) / 2 < b[2] and b[1] < (ln.box[1] + ln.box[3]) / 2 < b[3] for ln in lines) for b in figures)]
    figures = [b for b in figures if not any(eyes._over(b, t["box"]) > .5 or eyes._over(t["box"], b) > .5 for t in found)]
    more = pieces.pictures(a, I, [ln for ln in lines if not ln.hand], [*[p["box"] for p in pics], *figures, *[p["box"] for p in [*seen.get("maths", []), *forms]]], found, tall / .7, seen_by_eye)
    if more and seen.get("ground"):             # coloured fields with words in them are the boxes of a diagram: they are drawn again, not cut out as one picture
        boxes = []
        _fields(raw, seen["ground"], boxes, float(np.median([ln.size for ln in lines] or [30])))
        boxes = [d["box"] for d in boxes if any(_lies(w.at, d["box"]) > .8 for ln in lines for w in ln.words)]
        more = [b for b in more if sum(_lies(d, b) > .8 for d in boxes) < 2 and not any(_lies(b, d) > .7 and any(_lies(w.at, b) > .6 for ln in lines for w in ln.words) for d in boxes)]
    if more:
        inside = lambda ln, b: b[0] - 2 < (ln.box[0] + ln.box[2]) / 2 < b[2] + 2 and b[1] - 2 < (ln.box[1] + ln.box[3]) / 2 < b[3] + 2
        pics = [*pics, *[{"box": b, "kind": "image", "sure": 1.0} for b in more]]
        lines = [ln for ln in lines if not any(inside(ln, b) for b in more)] or lines
    ends = [min(ln.box[0] for ln in lines) - 3 * tall, min(ln.box[1] for ln in lines), max(ln.box[2] for ln in lines) + 3 * tall, max(ln.box[3] for ln in lines) + 6 * tall]
    pale = lambda d: seen.get("ground") and np.percentile(I[max(0, int(d[1] - d[3])):int(d[1] + d[3]) + 2, int(d[0]):int(d[2])], 97) < 170       # the grey dashes of a frame are no line to write on
    dots = [d for d in pieces.dotted(I, tall / .7) if not pale(d) and (seen_by_eye or d[2] - d[0] > 8 * tall and ends[0] < d[0] and d[2] < ends[2] and ends[1] < d[1] < ends[3]) and not any(b[0] - 4 < d[0] and d[2] < b[2] + 4 and b[1] - 4 < d[1] < b[3] + 4 for b in [*[p["box"] for p in pics], *figures])]
    if dots:
        bare = bare.copy() if bare is I else bare
        for x0, y, x1, t in dots:
            bare[max(0, int(y - t)):int(y + t) + 2, max(0, int(x0 - t)):int(x1 + t) + 2] = 0
        for ln in lines:                        # the reader wrote them as full stops
            for w in ln.words:
                if pieces.DOTS.search(w.t) and any(d[0] < w.at[2] and w.at[0] < d[2] and w.at[1] < d[1] < w.at[3] for d in dots):
                    w.t = pieces.DOTS.sub("", w.t)
            ln.words = [w for w in ln.words if w.t.strip()]
        lines = [ln for ln in lines if ln.words]
    typeset.cells_of(found, lines, tall)
    if figures:
        bare = bare.copy() if bare is I else bare
        for b in figures:
            bare[max(0, int(b[1]) - 4):int(b[3]) + 5, max(0, int(b[0]) - 4):int(b[2]) + 5] = 0
    blocks = _blocks(lines, parts, names)
    # the page: everything that was found, with even margins
    good = [ln.box for ln in lines] + [p["box"] for p in [*pics, *seen.get("maths", []), *forms]] + [t["box"] for t in found] + figures
    X0, Y0, X1, Y1 = min(b[0] for b in good), min(b[1] for b in good), max(b[2] for b in good), max(b[3] for b in good)
    items, colours = [], Counter()
    tell("Drawing frames and ornaments")
    left = _drawings(a, bare, raw, light, lines, pics, (X0, Y0, X1, Y1), [p["box"] for p in [*seen.get("maths", []), *forms]] + [f["dot"] for f in forms if f.get("dot")], seen_by_eye)
    if seen.get("ground"):
        size = float(np.median([ln.size for ln in lines] or [30]))
        _fields(raw, seen["ground"], left, size)
        full = [d["box"] for d in left if d["type"] == "rect" and d.get("fill")]
        near = lambda b: any(ln.box[1] - .6 * size < (b[1] + b[3]) / 2 < ln.box[3] + .6 * size and ln.box[0] - 2 * size < (b[0] + b[2]) / 2 < ln.box[2] + 2 * size for ln in lines)
        left = [d for d in left if not (d["type"] == "mark" and any(_lies(d["box"], b) > .9 for b in full) or d.get("white") and d["box"][3] - d["box"][1] < 2.4 * size and near(d["box"]))]       # the ground of a word, and what is left of its letters
    left = [d for d in left if not any(_lies(d["box"], p["box"]) > .9 for p in pics)]          # what a picture shows is not drawn a second time
    left += [{"type": "line", "box": [x0, y, x1, y], "stroke": "#161616", "sw": t, "dots": 1} for x0, y, x1, t in dots]
    X0, Y0, X1, Y1 = min([X0, *(d["box"][0] for d in left)]), min([Y0, *(d["box"][1] for d in left)]), max([X1, *(d["box"][2] for d in left)]), max([Y1, *(d["box"][3] for d in left)])
    shown = (X0 - 2, Y0 - 2, X1 + 2, Y1 + 2)
    m = .065 * (X1 - X0)
    X0, Y0, X1, Y1 = X0 - m, Y0 - m, X1 + m, Y1 + m
    wide = X1 - X0 > 1.15 * (Y1 - Y0)
    k = (842.0 if wide else 595.0) / (X1 - X0)
    P = lambda x, y: (round((x - X0) * k, 2), round((y - Y0) * k, 2))
    for p in pics:
        if p.get("kept"):
            x0, y0, x1, y1 = max(0, int(p["box"][0])), max(0, int(p["box"][1])), min(page.width, int(p["box"][2]) + 1), min(page.height, int(p["box"][3]) + 1)
            px, py = P(x0, y0)
            items.append({"type": "image", "x": px, "y": py, "w": round((x1 - x0) * k, 2), "h": round((y1 - y0) * k, 2), "src": kept.white(page.crop((x0, y0, x1, y1))), "kept": 1, **kept._say(kept.told(seen.get("heard") or [], (x0, y0, x1, y1), kept.dictionary()), page.crop((x0, y0, x1, y1)))})
            continue
        x0, y0, x1, y1 = [int(round(v)) for v in _whole(I, _tight(I, p["box"]), [ln.box for ln in lines])]
        b = io.BytesIO()
        cut = page.crop((x0, y0, x1, y1))
        cut.save(b, "JPEG", quality=90, subsampling=0)
        bare = cutout.clear(cut)                # a logo or a stamp stands on the new paper, not on a piece of the old one
        px, py = P(x0, y0)
        items.append({"type": "image", "x": px, "y": py, "w": round((x1 - x0) * k, 2), "h": round((y1 - y0) * k, 2), "src": cutout.url(bare) if bare else ("data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()), **({"raw": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()} if bare else {})})
    dark_ = _print_ink(lines)
    for d in left:
        x0, y0, x1, y1 = d["box"]
        px, py = P(x0, y0)
        base = {"layer": d["layer"]} if d.get("layer") else {}
        if got and not seen_by_eye and not base and d["type"] in ("line", "path") and not d.get("white"):          # pencil on an exam sheet
            z = I[max(0, int(y0) - 2):int(y1) + 3, max(0, int(x0) - 2):int(x1) + 3]
            thin = d["type"] == "line" and d["sw"] < 2.5
            if _tone(z) < (.5 if thin else .74) * dark_ or d["type"] == "path" and max(x1 - x0, y1 - y0) < .3 * tall:
                base = {"layer": "notes", "by": "hand"}
        if d["type"] in ("rect", "mark"):
            it = {"type": d["type"], "x": px, "y": py, "w": round((x1 - x0) * k, 2), "h": round((y1 - y0) * k, 2), **base}
            for z in ("fill", "stroke"):
                if d.get(z):
                    it[z] = d[z]
            it["r"] = [round(v * k, 1) for v in d.get("r", [0] * 4)]
            if d.get("sw"):
                it["sw"] = round(max(.4, d["sw"] * k), 2)
        elif d["type"] == "line":
            it = {"type": "line", "x0": px, "y0": py, "x1": P(x1, y1)[0], "y1": P(x1, y1)[1], "stroke": d["stroke"], "sw": round(max(.4, d["sw"] * k), 2), **({"dots": 1} if d.get("dots") else {}), **base}
        else:
            src = np.clip(255 - I - 40, 0, 255) if d.get("white") else d["ink"]
            path = trace(src, d["box"], k, X0, Y0)
            if not path:
                continue
            it = {"type": "path", "d": path, "fill": d["fill"], "box": [px, py, *P(x1, y1)], **({"back": 1} if d.get("back") else {}), **base}
            if d.get("t"):
                it["t"] = d["t"]
        items.append(it)
    for p in seen.get("maths", []):             # what could not be set again stays as it was printed
        x0, y0, x1, y1 = p["box"]
        if any(eyes._over(p["box"], f["box"]) > .4 or eyes._over(f["box"], p["box"]) > .4 for f in forms) or any(eyes._over(p["box"], b) > .6 for b in figures):
            continue
        d = trace(I, p["box"], k, X0, Y0)
        if d:
            tone = _tone(I[int(y0):int(y1), int(x0):int(x1)])
            items.append({"type": "path", "d": d, "fill": "#161616", "box": [*P(x0, y0), *P(x1, y1)], **({"layer": "notes", "by": "hand"} if got and tone < .74 * _print_ink(lines) else {"kind": "formula"})})
    for n, t in enumerate(found):
        px, py = P(t["xs"][0], t["ys"][0])
        items.append({"type": "table", "x": px, "y": py, "w": round((t["xs"][-1] - t["xs"][0]) * k, 2), "h": round((t["ys"][-1] - t["ys"][0]) * k, 2), "xs": [round((v - t["xs"][0]) * k, 2) for v in t["xs"]], "ys": [round((v - t["ys"][0]) * k, 2) for v in t["ys"]],
                      "cells": [[c["r0"], c["c0"], c["r1"], c["c1"]] for c in t["cells"]], "stroke": "#161616", "sw": round(max(.5, t["sw"] * k), 2), "g": n + 1})
        tints = [_cell_tint(raw, c["box"], I) for c in t["cells"]]
        if any(tints):
            items[-1]["tints"] = tints
    for n, b in enumerate(figures):
        items += _figure(I, a, b, lines, k, X0, Y0, P, len(found) + n + 1, _print_ink(lines), tall)
    for b in blocks:
        for ln in b["lines"]:
            ln.colour = _colour(a, I if not ln.light else 255 - I, max(ln.words, key=lambda w: len(w.t)).at, ln.light)
            colours[ln.colour] += len(ln.t)
    same = _settle(colours)
    for i in items:
        for z in ("fill", "stroke"):
            if i["type"] in ("line", "path") and i.get(z) and i.get("layer") != "notes" and _rgb(i[z]).max() < 120:
                near = min(same.values(), key=lambda c: np.abs(_rgb(c) - _rgb(i[z])).max())
                i[z] = near if np.abs(_rgb(near) - _rgb(i[z])).max() < 60 else i[z]
    typeset.straighten(found, lines)
    for b in blocks:
        it = _text(b, P, k, same)
        cell = getattr(b["lines"][0], "cell", None)
        c = b["lines"][0].box
        if cell:
            it.update(g=cell[0] + 1, cell=cell[1], kind="table")
        elif all(ln.hand for ln in b["lines"]):
            it.update(layer="notes", by="hand")
        else:
            for n, f in enumerate(figures):
                if f[0] - 2 < (c[0] + c[2]) / 2 < f[2] + 2 and f[1] - 2 < (c[1] + c[3]) / 2 < f[3] + 2:
                    it.update(g=len(found) + n + 1, kind="figure_letter")
        items.append(it)
    plain = [i for i in items if i["type"] == "text" and "g" not in i and i.get("layer") != "notes"]
    if forms:
        for f in forms:
            b = f["box"]
            f.update(d=trace(I, b, k, b[0], b[1]), box=[*P(b[0], b[1]), *P(b[2], b[3])], **({"dot": [*P(*f["dot"][:2]), *P(*f["dot"][2:])]} if f.get("dot") else {}))
        most = Counter()
        for i in plain:
            most[i["font"], i["colour"]] += sum(len(r["t"]) for ln in i["lines"] for r in ln["runs"])
        f, c = most.most_common(1)[0][0] if most else ("tinos", "#161616")
        typeset.join(items, forms, float(np.median([i["size"] for i in plain] or [11])), f, c)
    typeset.one_row(items)
    for f in [i for i in items if i.get("kind") == "figure" and "g" in i]:       # a stroke inside a figure moves with it
        x0, y0, x1, y1 = f["box"]
        for i in [i for i in items if i["type"] == "text" and "g" not in i and i.get("layer") != "notes"]:
            for ln in i["lines"]:               # the letter of a corner that stands so near to a sentence that it was read with it
                r = ln["runs"][-1] if ln["runs"] and "at" in ln else {}
                m = re.search(r"(?:^|\s)([A-Z]['′]?)\s*$", r.get("t") or "")
                if not m or len(ln["at"]) < 3 or len(ln["at"][-1]) < 3:
                    continue
                p, q = ln["at"][-2:]
                if q[0] > x0 - 6 and q[2] < x1 and y0 < ln["y"] < y1 + 6 and q[0] - (p[2] if len(p) > 2 else p[0]) > .5 * i["size"] and p[0] < x0:
                    items.append({**i, "kind": "figure_letter", "g": f["g"], "x": q[0], "w": round(q[2] - q[0], 2), "lead": 0.0, "align": "left", "lines": [{"x": q[0], "y": ln["y"], "w": round(q[2] - q[0], 2), "runs": [{**r, "t": m[1]}], "at": [q]}]})
                    r["t"] = r["t"][:m.start()]
                    if not r["t"].strip():
                        ln["runs"].pop()
                    ln["at"].pop()
                    ln["w"] = round((p[2] if len(p) > 2 else p[0]) - ln["x"], 2)
        for i in items:
            if i["type"] in ("path", "line") and "g" not in i and i.get("layer") != "notes":
                b = i["box"] if i["type"] == "path" else [min(i["x0"], i["x1"]), min(i["y0"], i["y1"]), max(i["x0"], i["x1"]), max(i["y0"], i["y1"])]
                if b[0] > x0 - 3 and b[1] > y0 - 3 and b[2] < x1 + 3 and b[3] < y1 + 3:
                    i["g"] = f["g"]
    gone = kept.lost(seen.get("found") or [], items, P, shown)
    for x0, y0, x1, y1 in gone:                 # nothing of a page goes away in silence
        b = [max(0, int(x0) - 3), max(0, int(y0) - 3), min(page.width, int(x1) + 4), min(page.height, int(y1) + 4)]
        items.append({"type": "image", "x": P(b[0], b[1])[0], "y": P(b[0], b[1])[1], "w": round((b[2] - b[0]) * k, 2), "h": round((b[3] - b[1]) * k, 2), "src": kept.white(page.crop(b)), "kept": 1})
    order = {"rect": 0, "image": 1, "mark": 2, "line": 3, "path": 3, "table": 3, "text": 4}
    items.sort(key=lambda i: (0 if i.get("back") else order[i["type"]], -i["w"] * i["h"] if i["type"] == "rect" else 0))
    _added(items, seen_by_eye)
    if seen.get("veil"):
        items.insert(0, _veil(seen["veil"], P, k))
    for n, i in enumerate(items):
        i["id"] = n + 1
    model = {"w": round((X1 - X0) * k, 1), "h": round((Y1 - Y0) * k, 1), "items": items, "fonts": sorted({i["font"] for i in items if i["type"] == "text"}), "checks": typeset.checks(items, [w.t for ln in lines for w in ln.words if w.sure < .9 and not ln.hand]), "view": [int(v) for v in (X0, Y0, X1, Y1)]}
    if n := sum(bool(i.get("kept")) for i in items):
        model["kept"] = n
    sense.letters(items)
    sense.draw(items)
    sense.look(model)
    return model


def _veil(veil, P, k) -> dict:
    """What lay behind the text, as a picture that one can see through: it can be moved or deleted like any other."""
    share, grey = veil
    ys, xs = np.flatnonzero((share > .2).any(1)), np.flatnonzero((share > .2).any(0))
    y0, y1, x0, x1 = int(ys[0]), int(ys[-1]) + 1, int(xs[0]), int(xs[-1]) + 1
    a = np.full((y1 - y0, x1 - x0, 4), grey, np.uint8)
    a[..., 3] = (share[y0:y1, x0:x1] * 255).astype(np.uint8)
    b = io.BytesIO()
    Image.fromarray(a, "RGBA").save(b, "PNG", optimize=True)
    px, py = P(x0, y0)
    return {"type": "image", "back": 1, "x": px, "y": py, "w": round((x1 - x0) * k, 2), "h": round((y1 - y0) * k, 2), "src": "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()}


def _figure(I, a, box, lines, k, X0, Y0, P, g, dark, tall) -> list[dict]:
    """A printed drawing in one piece, and the pencil on it as a note."""
    import cv2
    x0, y0, x1, y1 = [int(v) for v in (max(0, box[0] - 3), max(0, box[1] - 3), min(I.shape[1], box[2] + 4), min(I.shape[0], box[3] + 4))]
    J = np.zeros_like(I)
    J[y0:y1, x0:x1] = I[y0:y1, x0:x1]
    for ln in lines:                            # its letters are words
        q = ln.box
        if not ln.hand and x0 < (q[0] + q[2]) / 2 < x1 and y0 < (q[1] + q[3]) / 2 < y1:
            for w in ln.words:
                J[max(0, w.at[1] - 2):w.at[3] + 3, max(0, w.at[0] - 2):w.at[2] + 3] = 0
    # along each stroke its darkest dots count: pencil never gets as dark as print
    top = cv2.dilate(J, np.ones((7, 7), np.uint8)).astype(np.float32)
    ink_ = (J > 60).astype(np.float32)
    near = cv2.boxFilter(top * ink_, -1, (31, 31), normalize=False) / np.maximum(1, cv2.boxFilter(ink_, -1, (31, 31), normalize=False)) * ink_
    near = np.minimum(near, 1.12 * top)         # the print beside it does not make a pencil darker
    # a thin printed line is pale too, but it goes on without a break; a pencil that is as pale is broad or comes in pieces
    broad = cv2.dilate(cv2.morphologyEx((J > np.maximum(40, .5 * top)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((4, 4), np.uint8)), np.ones((7, 7), np.uint8))
    seed = (near > .8 * dark).astype(np.uint8)
    pale = ((near > np.where(broad > 0, .74, .5) * dark) & (cv2.dilate(seed, np.ones((5, 5), np.uint8)) == 0)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(pale, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)))
    keep = np.maximum(st[:, 2], st[:, 3]) > 2.4 * tall
    keep[0] = False
    strong = cv2.dilate((seed > 0).astype(np.uint8) | (keep[lab] & (ink_ > 0)).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    n, lab, st, _ = cv2.connectedComponentsWithStats(strong.astype(np.uint8))
    crumb = np.maximum(st[:, 2], st[:, 3]) < .42 * tall
    pieces = [i for i in range(1, n) if np.maximum(st[i, 2], st[i, 3]) > .2 * tall]
    strong &= ~crumb[lab]
    strong |= _go_on(lab, st, pieces, J > 60, tall)
    even = np.clip(J * dark / np.maximum(top, 1), 0, 255).astype(J.dtype)                    # thin lines as clear as thick ones
    out = []
    for part, more in ((np.where(strong, even, 0), {"kind": "figure", "g": g}), (np.where(strong, 0, J), {"layer": "notes", "by": "hand", "over": True})):
        d = trace(part, [x0, y0, x1, y1], k, X0, Y0)
        if d:
            out.append({"type": "path", "d": d, "fill": "#161616" if "kind" in more else "#6b6b6b", "box": [*P(x0, y0), *P(x1, y1)], **more})
    return out


def _go_on(lab, st, pieces, ink_, tall) -> np.ndarray:
    """A thin printed line that a pencil crosses looks broken there. A straight piece goes on in its own direction as long as there is ink, when that leads to other print."""
    import cv2
    H, W = lab.shape
    out = np.zeros(lab.shape, np.uint8)
    for i in pieces:
        x, y, w, h = [int(v) for v in st[i][:4]]
        q = (np.argwhere(lab[y:y + h, x:x + w] == i)[:, ::-1] + [x, y]).astype(np.float32)
        if len(q) < 8 or np.hypot(w, h) < .4 * tall:
            continue
        m = q.mean(0)
        _, long, d = np.linalg.svd(q - m, full_matrices=False)
        d = d[0]
        if long[0] < 2 * long[1] or np.percentile(np.abs((q - m) @ np.array([-d[1], d[0]])), 95) > .11 * tall:
            continue                            # only what is straight
        far = (q - m) @ d
        for sign, end in ((1, float(far.max())), (-1, float(-far.min()))):
            p, u, side, miss, n, last = m + d * sign * end, d * sign, 0.0, 0, 0, None
            v = np.array([-u[1], u[0]])
            while n < 16 * tall:
                n += 1
                hit = None
                for r in (0, 1, -1, 2, -2, 3, -3):
                    c = np.rint(p + u * n + v * (side + r)).astype(int)
                    if not (0 <= c[0] < W and 0 <= c[1] < H):
                        break
                    if ink_[c[1], c[0]]:
                        hit = (r, c)
                        break
                if hit is None:
                    miss += 1
                    if miss > max(3, .12 * tall):
                        break
                    continue
                miss, last = 0, hit[1]
                side = float(np.clip(side + .12 * hit[0], -.02 * n - 2, .02 * n + 2))
                k = int(lab[last[1], last[0]])
                if n > 2 and k and k != i and max(st[k, 2], st[k, 3]) > .28 * tall:
                    cv2.line(out, [int(t) for t in np.rint(p - u * 2)], [int(t) for t in last], 1, max(5, int(.16 * tall)))
                    break
    return (out > 0) & ink_


def _added(items, screen=False) -> None:
    """What a reader put on the page by hand, sorted by kind: highlights, underlines, handwriting."""
    if screen:
        for i in items:
            i.pop("layer", None)
            i.pop("by", None)
        return
    words = [i for i in items if i["type"] == "text"]
    hand = [i["box"] for i in items if i.get("t")]
    for i in items:
        if i["type"] == "mark":
            i.update(layer="notes", by="mark")
        elif i.get("t"):
            i["by"] = "hand"
        elif i["type"] in ("line", "path"):
            x0, y0, x1, y1 = i.get("box") or [i["x0"], i["y0"], i["x1"], i["y1"]]
            flat = x1 - x0 > 5 * (y1 - y0)
            under = flat and any(ln["x"] - .4 * t["size"] <= x0 and x1 <= ln["x"] + ln["w"] + .4 * t["size"] and -.1 * t["size"] < (y0 + y1) / 2 - ln["y"] < .6 * t["size"] and not all(r.get("b") for r in ln["runs"]) and t["kind"] not in ("doc_title", "paragraph_title", "header", "footer", "number")
                                 for t in words for ln in t["lines"])
            if under:                           # a rule that starts and ends inside a printed line was drawn by the reader
                i.update(layer="notes", by="line")
            elif i.get("layer") == "notes":
                near = any(b[0] - 45 < (x0 + x1) / 2 < b[2] + 45 and b[1] - 30 < (y0 + y1) / 2 < b[3] + 30 for b in hand)
                i["by"] = "hand" if near or i.pop("over", None) else "line"


def _tone(L) -> float:
    """How black the strokes of a picture are. Pencil stays well under print."""
    p = L[L > 60]
    return float(np.median(p)) if len(p) else 0.0


def _print_ink(lines) -> float:
    use = [ln for ln in lines if len(ln.t) >= 20 and not ln.light] or [ln for ln in lines if not ln.light] or lines
    return float(np.median([_tone(ln.ink) for ln in use])) if use else 0.0


def _fonts(lines, parts) -> dict:
    """Which fonts this page seems to be printed in, and which lines are written by hand."""
    votes = SERIF + SANS
    for ln in lines:
        use = sorted((w for w in ln.words if len(re.findall(r"\w", w.t)) > 2), key=lambda w: -len(w.t))[:4] or sorted(ln.words, key=lambda w: -len(w.t))[:1]
        ln.marks = {}
        for w in use:
            x0, y0, x1, y1 = w.box
            L = ln.ink[y0:y1, x0:x1]
            if min(L.shape) < 4:
                continue
            for n in votes:
                got = []
                for st in STYLES:
                    v = _alike(L, n, st, w.t)
                    got.append((v[0] - .8 * abs(math.log(max(.2, v[1]))) - .02 * sum(st), v, st))
                    w.fit[n, st] = v
                ln.marks.setdefault(n, []).append(max(got)[0])
        ln.marks = {n: float(np.mean(v)) for n, v in ln.marks.items()}
        top = max(ln.marks.values(), default=0)
        ln.top = top
        ln.hand = top < .42 and ln.box[3] - ln.box[1] > 8 and not ln.light and len(ln.t) < 26 and len(use) > 0
        ln.sans = max((ln.marks.get(n, -9) for n in SANS), default=-9) > max((ln.marks.get(n, -9) for n in SERIF), default=-9)
    usual = float(np.median([ln.top for ln in lines])) if len(lines) > 7 else 0      # how well print fits its font on this page
    plain = not any("formula" in p["kind"] for p in parts)                       # formulas fit no font either
    for p in parts:                             # the lines of one note are all written by hand
        own = [ln for ln in lines if p["kind"] in ("text", "aside_text") and p["box"][0] - 8 < (ln.box[0] + ln.box[2]) / 2 < p["box"][2] + 8 and p["box"][1] - 5 < (ln.box[1] + ln.box[3]) / 2 < p["box"][3] + 5]
        if own and max(len(ln.t) for ln in own) < 26:
            half = sum(ln.hand for ln in own) >= .5 * len(own) or plain and np.mean([ln.top for ln in own]) < min(.6, usual - .25) and not any(ln.light for ln in own)
            for ln in own:
                ln.hand = half and ln.top < .72
        else:
            for ln in own:
                ln.hand = False
    dark = _print_ink(lines)
    for ln in lines:                            # a slanted bold line in a printed table fits no font of ours, yet it is as black as the print and was read without a doubt
        if ln.hand and ln.sure >= .9 and _tone(ln.ink) >= .78 * dark and any(p["kind"] in ("table", "doc_title", "paragraph_title", "header", "footer") and p["box"][0] - 8 < (ln.box[0] + ln.box[2]) / 2 < p["box"][2] + 8 and p["box"][1] - 5 < (ln.box[1] + ln.box[3]) / 2 < p["box"][3] + 5 for p in parts):
            ln.hand, ln.odd = False, True       # it has no say in the font of the page
    # a line alone is easily mistaken; one serif and one sans are chosen for the whole page
    pick = {}
    for kind, group in (("serif", SERIF), ("sans", SANS)):
        use = [ln for ln in lines if not ln.hand and not getattr(ln, "odd", False) and ln.sans == (kind == "sans")]
        said = sum(min(30, len(ln.t)) for ln in use)
        pick[kind] = max(group, key=lambda n: sum((ln.marks.get(n, 0) + (.03 if n in ("tinos", "arimo") and said < 60 else 0)) * min(30, len(ln.t)) for ln in use)) if use else group[0]      # a few letters say little: then it is the common one
    print_ = [ln for ln in lines if not ln.hand and not getattr(ln, "odd", False) and ln.marks]
    all_ = {k: sum(ln.marks.get(pick[k], 0) * min(60, len(ln.t)) for ln in print_) for k in pick}
    main = max(all_, key=all_.get)              # one page, one typeface: a line in the other kind must be clearly so
    for ln in lines:
        if ln.sans != (main == "sans") and len(re.findall(r"[^\W\d_]", ln.t)) < 3 or ln.sans != (main == "sans") and ln.marks.get(pick["sans" if ln.sans else "serif"], 0) < ln.marks.get(pick[main], 0) + .1:
            ln.sans = main == "sans"
    return pick


def _stroke(L) -> float:
    """How thick the letters are drawn, in pixels."""
    import cv2
    m = (cv2.resize(L, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC) > 95).astype(np.uint8)
    edge = sum(cv2.arcLength(c, True) for c in cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)[0])
    return float(m.sum()) / max(1.0, edge)


def _slope(L) -> float:
    """How far the letters lean, in degrees: the lean at which their stems fall into the fewest columns."""
    h, w = L.shape
    best = (-1.0, 0)
    for d in (-4, 0, 4, 8, 12, 16):
        t = np.tan(np.radians(d))
        p = np.zeros(w + int(abs(t) * h) + 2)
        for y in range(0, h, 1 if h < 40 else 2):
            o = max(0, int(round(t * y)) + (int(abs(t) * h) if t < 0 else 0))
            p[o:o + w] += L[y]
        v = float((p ** 2).sum())
        if v > best[0]:
            best = (v, d)
    return best[1]


def _style(ln, name, lean=np.array([0, -.02, -.05, -.12])) -> None:
    """Bold and italic word by word; a change costs something, so single doubtful words follow their neighbours."""
    cost, back = np.zeros(4), []
    if ln.t.upper() == ln.t:                    # capitals lean when the photo does: upright unless it is plain
        lean = lean - np.array([0, 1.6, 0, 1.6])
    for w in ln.words:
        x0, y0, x1, y1 = w.box
        L = ln.ink[y0:y1, x0:x1]
        n = len(re.findall(r"[^\W\d_]", w.t))
        gain = np.zeros(4)
        if min(L.shape) > 3 and re.search(r"\w", w.t):
            got = []
            for st in STYLES:
                v = w.fit.get((name, st)) or _alike(L, name, st, w.t)
                w.fit[name, st] = v
                got.append(v[0] - .35 * abs(math.log(max(.2, v[1] / ln.stretch))))
            gain = (np.array(got) - max(got)) * min(11, n + .5)
            if n > 3 and not w.t.isupper():
                w.lean = _slope(L) if getattr(w, "lean", None) is None else w.lean
                gain = gain + np.array([0, 1, 0, 1]) * (.45 if w.lean >= 8 else -2.4 if w.lean <= 0 else -.45 if w.lean <= 4 else 0)      # stems that stand upright are never italic, however well the shapes fit
        step = np.array([[0 if i == j else -.6 for j in range(4)] for i in range(4)])
        total = cost[:, None] + step
        back.append(total.argmax(0))
        cost = total.max(0) + gain + lean
    k = int(cost.argmax())
    for w, b in zip(reversed(ln.words), reversed(back)):
        w.style = STYLES[k]
        k = int(b[k])


def _two_weights(lines) -> bool:
    """Regular and bold as two groups. A photo makes every letter thicker by the same amount, and bold adds what the bold font adds: so there is a lower and an upper group, whichever of them is larger.
    False when the page has only one group: then nothing is known about it here."""
    rows = []
    for ln in lines:
        for i, w in enumerate(ln.words):
            x0, y0, x1, y1 = w.box
            n = len(re.findall(r"[^\W_]", w.t))
            if n and min(x1 - x0, y1 - y0) > 5:
                a, b = _print(ln.font, 0, w.style[1], w.t), _print(ln.font, 1, w.style[1], w.t)
                if a is not None and b is not None:
                    thin, more = _stroke(a[0]) * ln.size / 64, (_stroke(b[0]) - _stroke(a[0])) * ln.size / 64
                    if more > .25:
                        rows.append((ln, i, _stroke(ln.ink[y0:y1, x0:x1]) - thin, .85 * more, min(n, 10)))
    if sum(r[4] for r in rows) < 80:
        return False
    e, m, n = (np.array([r[k] for r in rows], float) for k in (2, 3, 4))
    err = lambda b: n * np.minimum((e - b) ** 2, (e - b - m) ** 2).clip(0, 1.5 * m ** 2)
    tries = np.arange(e.min() - .2, np.percentile(e, 80), .04)
    base = float(tries[int(np.argmin([err(b).sum() for b in tries]))])
    up = (e - base) > .5 * m
    one = float((n * ((e - np.average(e, weights=n)) ** 2).clip(0, 1.5 * m ** 2)).sum())
    low_, high_ = float(n[~up].sum()), float(n[up].sum())
    if min(low_, high_) < max(12, .03 * n.sum()) or min((~up).sum(), up.sum()) < 3 or err(base).sum() > .5 * one:
        return False
    by = {}
    for k, (ln, i, *_) in enumerate(rows):
        by.setdefault(id(ln), (ln, {}))[1][i] = float(np.clip((e[k] - base) / m[k] - .5, -1.2, 1.2)) * min(n[k], 6)
    for ln, z in by.values():                   # a change inside a line costs something: single doubtful words follow their neighbours
        cost, back = np.array([0, -.4]), []     # without a sign of it a line is regular
        for i in range(len(ln.words)):
            total = cost[:, None] + np.array([[0, -1.2], [-1.2, 0]])
            back.append(total.argmax(0))
            cost = total.max(0) + np.array([0, z.get(i, 0.0)])
        k = int(cost.argmax())
        for w, b in zip(reversed(ln.words), reversed(back)):
            w.style = (k, w.style[1])
            k = int(b[k])
    few = [ln for ln in lines if len(re.findall(r"[^\W_]", ln.t)) < 2 and ln.words]      # one letter says nothing about its weight: it is printed as what stands beside it
    for ln in few:
        h = ln.box[3] - ln.box[1]
        near = [(max(o.box[0] - ln.box[2], ln.box[0] - o.box[2]), o) for o in lines if o not in few and o.words and abs(o.box[1] + o.box[3] - ln.box[1] - ln.box[3]) < h]
        near = min([v for v in near if v[0] < 6 * h], key=lambda v: v[0], default=(0, None))[1]
        for w in ln.words:
            w.style = (near.words[0 if near.box[0] > ln.box[0] else -1].style[0] if near else 0, w.style[1])
    return True


def _weights(lines) -> None:
    """Bold is decided against the rest of the page: a photo makes all letters thicker."""
    if _two_weights(lines):
        return
    rows = []
    for ln in lines:
        for w in ln.words:
            x0, y0, x1, y1 = w.box
            n = len(re.findall(r"[^\W_]", w.t))
            if n and min(x1 - x0, y1 - y0) > 5:
                own = _print(ln.font, 0, w.style[1], w.t)
                if own is not None:             # against the same word in the regular font, so that wide letters do not count
                    rows.append((w, ln, _stroke(ln.ink[y0:y1, x0:x1]) / max(.05, _stroke(own[0]) * ln.size / 64), n))
    if not rows:
        return
    usual = lambda sans: float(np.average([r[2] for r in rows if r[1].sans == sans], weights=[r[3] for r in rows if r[1].sans == sans])) if any(r[1].sans == sans for r in rows) else None
    for sans in (False, True):
        some = [r for r in rows if r[1].sans == sans]
        if not some:
            continue
        v, n = np.array([r[2] for r in some]), np.array([r[3] for r in some])
        o = np.argsort(v)
        mid = float(v[o][np.searchsorted(np.cumsum(n[o]), .5 * n.sum())])
        lim, seen_ = 1.36, sorted(r[2] / mid for r in some if r[3] > 2)             # clean print falls into two heaps: the border lies between them
        gaps = [(b - a, (a + b) / 2) for a, b in zip(seen_, seen_[1:]) if a > .98 and 1.1 < (a + b) / 2 < 1.4]
        if len(seen_) > 24 and gaps and max(gaps)[0] >= .1:
            lim = max(gaps)[1]
        for ln in {id(r[1]): r[1] for r in some}.values():
            own = [(r[2] / mid, r[3], r[0]) for r in some if r[1] is ln]
            line = float(np.average([x[0] for x in own], weights=[x[1] for x in own]))
            total = sum(r[3] for r in some)
            few = total < 60                    # a font used only for some titles: judged by the font itself
            bold = [(sum(w.fit.get((ln.font, (1, i)), (0,))[0] for i in (0, 1)) > sum(w.fit.get((ln.font, (0, i)), (0,))[0] for i in (0, 1))) for _, _, w in own]
            even = line > 1.21 and min(x[0] for x in own if x[1] > 2 or len(own) == 1) > 1.17 if (getattr(ln, "cell", None) or ln.under) and any(x[1] > 2 for x in own) else False       # a title in a frame or underlined
            for (r, k, w), b in zip(own, bold):
                heavy = line > 1.3 or line > lim and r > (1 + lim) / 2 or even or r > lim and k > 2 or few and sum(bold) > .5 * len(bold)
                w.style = (int(heavy), w.style[1])
        for ln in {id(r[1]): r[1] for r in some}.values():
            for i, w in enumerate(ln.words):    # small words between two bold ones
                if 0 < i < len(ln.words) - 1 and len(w.t) < 4:
                    a, b = ln.words[i - 1].style, ln.words[i + 1].style
                    if a[0] == b[0]:
                        w.style = (a[0], w.style[1])
                if i and len(w.t) < 4 and ln.words[i - 1].style[0] and re.match(r"\d", w.t):      # "Exercise 1."
                    w.style = (1, w.style[1])

def _blocks(lines, parts, names) -> list[dict]:
    """Lines that belong together: same part of the page, same font, same size."""
    for ln in lines:
        ln.font = names["sans" if ln.sans else "serif"]
        k = [w.fit[ln.font, (0, 0)][1] for w in ln.words if (ln.font, (0, 0)) in w.fit]
        ln.stretch = float(np.clip(np.median(k), .7, 1.4)) if k else 1.0
    body = [ln for ln in lines if not ln.hand]
    usual = float(np.median([.7 * (ln.box[3] - ln.box[1]) for ln in body] or [20]))
    for ln in body:                             # large titles have fonts of their own
        if not ln.sans and .7 * (ln.box[3] - ln.box[1]) > 1.9 * usual and len(re.findall(r"\w", ln.t)) > 2:
            best = {}
            for n in DISPLAY:
                for st in STYLES:
                    v = [_alike(ln.ink[w.box[1]:w.box[3], w.box[0]:w.box[2]], n, st, w.t) for w in ln.words if len(w.t) > 2]
                    if v:
                        best[n] = max(best.get(n, -9), float(np.mean([x[0] - .5 * abs(math.log(max(.2, x[1]))) for x in v])))
            if best:
                ln.font = max(best, key=best.get)
    for ln in body:
        _style(ln, ln.font)
        for w in ln.words:
            ln.lean = np.array([.0, -.02, -.05, -.12]) + [.22 * (sum(len(v.t) for v in ln.words if v.style[1] == i % 2) > .62 * len(ln.t)) for i in range(4)]
        _style(ln, ln.font, ln.lean)
        z = [(w.fit[ln.font, w.style][2], w.fit[ln.font, w.style][1], len(w.t)) for w in ln.words if (ln.font, w.style) in w.fit and w.fit[ln.font, w.style][0] > .3 and re.search(r"\w", w.t)]
        if z:
            ln.size = float(np.average([v[0] for v in z], weights=[v[2] for v in z])) if len(z) < 3 else float(np.median([v[0] for v in z]))
            ln.stretch = float(np.clip(np.median([v[1] for v in z if v[2] > 2] or [z[0][1]]), .6, 1.5))
        else:
            tall = [(w.box[3] - w.box[1]) * 64 / max(1, q[3] - q[1]) for w in ln.words if not ln.under and re.search(r"[^\W_]{2}", w.t) for q in [font(ln.font, *w.style).getbbox(w.t, anchor="ls")]]
            box = ln.box[3] - ln.box[1]
            ln.size = float(np.clip(np.median(tall), .6 * box, 1.25 * box)) if tall else .72 * box      # the letters fit no font well, but their height is known
            ln.guess = True
    known = [ln.size for ln in body if not getattr(ln, "guess", 0) and len(ln.t) > 3]
    for ln in body:                             # near the usual size it is the usual size
        if getattr(ln, "guess", 0) and len(known) > 5 and .68 < ln.size / float(np.median(known)) < 1.45:
            ln.size = float(np.median(known))
    _weights(body)
    home = {}
    texts = [p for p in parts if p["kind"] not in PICTURE and "formula" not in p["kind"]]
    for ln in body:
        c = ((ln.box[0] + ln.box[2]) / 2, (ln.box[1] + ln.box[3]) / 2)
        fit = [i for i, p in enumerate(texts) if p["box"][0] - 8 < c[0] < p["box"][2] + 8 and p["box"][1] - 5 < c[1] < p["box"][3] + 5]
        ln.home = None if getattr(ln, "cell", None) else min(fit, key=lambda i: (texts[i]["box"][2] - texts[i]["box"][0]) * (texts[i]["box"][3] - texts[i]["box"][1])) if fit else None
        home.setdefault(ln.home if ln.home is not None else 10 ** 6 + 1000 * ln.cell[0] + ln.cell[1] if getattr(ln, "cell", None) else id(ln), []).append(ln)
    out = []
    for key, group in home.items():
        group.sort(key=lambda ln: ln.base)
        cur = []
        for ln in group:
            p = cur[-1] if cur else None
            if p and (abs(math.log(ln.size / p.size)) > .2 or ln.sans != p.sans or ln.light != p.light or ln.base - p.base > 2.3 * max(ln.size, p.size) or ln.base - p.base < .5 * ln.size
                      or min(ln.box[2], p.box[2]) - max(ln.box[0], p.box[0]) < .2 * min(ln.box[2] - ln.box[0], p.box[2] - p.box[0]) or _slant(ln) != _slant(p)):
                out.append({"lines": cur, "kind": texts[key]["kind"] if key < len(texts) and key == ln.home else "text"})
                cur = []
            cur.append(ln)
        out.append({"lines": cur, "kind": texts[key]["kind"] if isinstance(key, int) and key < len(texts) and group[0].home == key else "text"})
    # paragraphs of the same kind share one size
    sizes = []
    for b in out:
        n = sum(len(ln.t) for ln in b["lines"])
        b["size"] = float(np.average([ln.size for ln in b["lines"]], weights=[len(ln.t) for ln in b["lines"]]))
        b["stretch"] = float(np.average([ln.stretch for ln in b["lines"]], weights=[len(ln.t) for ln in b["lines"]]))
        sizes.append([b["size"], n, b])
    for v in sorted(sizes, key=lambda v: -v[1]):
        near = [u for u in sizes if u[2]["lines"][0].sans == v[2]["lines"][0].sans and abs(math.log(u[0] / v[0])) < .075 and "joined" not in u[2] and u[1] > 12]
        if len(near) > 1 and "joined" not in v[2]:
            z, st = (float(np.average([u[2][q] for u in near], weights=[u[1] for u in near])) for q in ("size", "stretch"))
            for u in near:
                u[2].update(size=z, stretch=st, joined=1)
    return out


def _slant(ln) -> bool:
    return sum(len(w.t) for w in ln.words if w.style[1]) > .8 * sum(len(w.t) for w in ln.words)


def _low(w) -> str:
    return re.sub(r"\d+", lambda m: m[0].translate({48 + d: 0x2080 + d for d in range(10)}), w.t) if w.low else w.t


def _text(b, P, k, same) -> dict:
    lines = b["lines"]
    n = len(lines)
    for ln in lines:                            # a number after a bold word leans as that word does
        for v, w in zip(ln.words, ln.words[1:]):
            if v.style[0] and w.style[0] and not re.search(r"[^\W\d_]", w.t):
                w.style = v.style
    real = [(w.at[2] - w.at[0]) / max(1, (g[2] - g[0]) * b["size"] / 64) for ln in lines for w in ln.words if len(w.t) > 3 for g in [font(ln.font, *w.style).getbbox(w.t, anchor="ls")]]
    if (len(real) > 3 or len(real) > 1 and max(real) < 1.2 * min(real)) and abs(float(np.median(real)) / b["stretch"] - 1) > .03:      # few words count when they agree
        b["stretch"] = float(np.clip(np.median(real), .6, 1.5))
    y = np.array([ln.base for ln in lines], float)
    lead = 0.0
    if n > 2:                                   # equal steps from line to line
        f = np.polyfit(range(n), y, 1)
        if np.abs(np.polyval(f, range(n)) - y).max() < .22 * b["size"]:
            y, lead = np.polyval(f, range(n)), float(f[0])
    elif n == 2:
        lead = float(y[1] - y[0])
    x0, x1 = np.array([ln.words[0].at[0] for ln in lines], float), np.array([ln.words[-1].at[2] for ln in lines], float)
    tol = .55 * b["size"]
    L, R = float(np.median(x0)), float(np.median(x1)) if n < 3 else float(np.percentile(x1, 70))
    mid = (x0 + x1) / 2
    align = "left"
    if n > 1:
        if np.ptp(mid) < tol and np.ptp(x0) > tol:
            align = "center"
        elif n > 2 and (np.abs(x1[:-1] - R) < tol).mean() > .74:
            align = "justify"
    L = float(np.min(x0)) if align != "center" and n > 2 and np.abs(x0 - x0.min()).min() < tol and (np.abs(x0 - x0.min()) < tol).mean() >= .4 else L
    out = []
    for i, ln in enumerate(lines):
        a, z = x0[i], x1[i]
        if align == "center":
            c = float(np.median(mid))
            a, z = c - (z - a) / 2, c + (z - a) / 2
        else:
            if abs(a - L) < tol:
                a = L
            if align == "justify" and abs(z - R) < tol:
                z = R
        first, last = ln.words[0], ln.words[-1]
        z64 = b["size"] * b["stretch"] / 64
        a -= font(ln.font, *first.style).getbbox(first.t[0], anchor="ls")[0] * z64
        g = font(ln.font, *last.style)
        z += (g.getlength(last.t[-1]) - g.getbbox(last.t[-1], anchor="ls")[2]) * z64
        runs = []
        for w in ln.words:
            under = any(min(u[2], w.at[2]) - max(u[0], w.at[0]) > .5 * (w.at[2] - w.at[0]) for u in ln.under if u[-1] != "hand")
            st = (*w.style, under)
            if runs and runs[-1][0] == st:
                runs[-1][1] += " " + _low(w)
            else:
                runs.append([st, _low(w)])
        r = []
        for j, (st, t) in enumerate(runs):
            t = _quotes(t)
            r.append({"t": t + (" " if j < len(runs) - 1 else ""), **({"b": 1} if st[0] else {}), **({"i": 1} if st[1] else {}), **({"u": 1} if st[2] else {})})
        px, py = P(a, y[i])
        at = []
        for w in ln.words:                      # where each word stands, until the line is edited
            q = font(ln.font, *w.style).getbbox(w.t, anchor="ls")
            more = ((w.at[2] - w.at[0]) / b["stretch"] - (q[2] - q[0]) * b["size"] / 64) / (len(w.t) - 1) if len(w.t) > 1 and not w.low else 0
            at.append([round(P(w.at[0] - q[0] * z64, 0)[0], 2), round(min(.5, max(-.075, more / b["size"])) * b["size"] * k, 3), round(P(w.at[2], 0)[0], 2)])
        if at and align != "center":
            at[0][0] = px
        out.append({"x": px, "y": py, "w": round((z - a) * k, 2), "runs": r, "at": at})
    size = b["size"] * k
    for l in out:                               # letters are set apart only where the whole line is; else one word took too wide a box
        said = " ".join(r["t"].strip() for r in l["runs"]).split()
        wide = [v[1] for v, t in zip(l["at"], said) if re.search(r"[^\W\d_]{3}", t)]
        if len(l["at"]) > 1 and (not wide or float(np.median(wide)) < .12 * size):
            for v in l["at"]:
                v[1] = min(v[1], round(.1 * size, 3))
    return {"type": "text", "kind": b["kind"], "font": lines[0].font, "size": round(size, 2), "stretch": round(b["stretch"], 3), "lead": round(lead * k, 2), "align": align, "colour": same[Counter({ln.colour: len(ln.t) for ln in lines}).most_common(1)[0][0]], "lines": out,
            "x": round(P(L, 0)[0], 2), "w": round((max(R, float(x1.max()) if align != "justify" else R) - L) * k, 2)}


def _quotes(t) -> str:
    t = re.sub(r'(^|[\s(\[—–-])"', r"\1“", t).replace('"', "”")
    return re.sub(r"(?<=\w)'(?=\w|\s|$)", "’", re.sub(r"(^|[\s(])'(?=\w)", r"\1‘", t))


def _tight(I, box):
    """A picture ends where its ink ends."""
    x0, y0, x1, y1 = [int(v) for v in (max(0, box[0] - 5), max(0, box[1] - 5), min(I.shape[1], box[2] + 5), min(I.shape[0], box[3] + 5))]
    m = I[y0:y1, x0:x1] > 55
    xs, ys = np.flatnonzero(m.mean(0) > .012), np.flatnonzero(m.mean(1) > .012)
    return (x0 + xs[0], y0 + ys[0], x0 + xs[-1] + 1, y0 + ys[-1] + 1) if len(xs) and len(ys) else box


def _chart(I, box) -> list:
    """A drawing without the lines of text that the box takes in below or above it."""
    import cv2
    x0, y0, x1, y1 = [int(v) for v in (max(0, box[0]), max(0, box[1]), min(I.shape[1], box[2]), min(I.shape[0], box[3]))]
    m = (I[y0:y1, x0:x1] > 70).astype(np.uint8)
    d = max(9, int(.016 * I.shape[1])) | 1
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((d, d), np.uint8)))
    if n < 2:
        return box
    i = 1 + int(np.argmax(st[1:, 2] * st[1:, 3]))
    x, y, w, h = [int(v) for v in st[i][:4]]
    if w * h < .3 * m.size:
        return box
    a, b, c, e = x, y, x + w, y + h
    for j in range(1, n):                       # numbers and names at its edge
        u, v, p, q = [int(z) for z in st[j][:4]]
        if j != i and v + q > y - .03 * h and v < y + h + .03 * h and u + p > x - .08 * w and u < x + w + .08 * w and p * q > 30:
            a, b, c, e = min(a, u), min(b, v), max(c, u + p), max(e, v + q)
    return [float(v) for v in (x0 + a - 4, y0 + b - 4, x0 + c + 4, y0 + e + 4)]


def _whole(I, box, words) -> tuple:
    """The end of a signature or the edge of a stamp that the box cuts through belongs to the picture."""
    import cv2
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    d = int(.12 * max(x1 - x0, y1 - y0))
    X0, Y0, X1, Y1 = max(0, x0 - d), max(0, y0 - d), min(I.shape[1], x1 + d), min(I.shape[0], y1 + d)
    m = (I[Y0:Y1, X0:X1] > 45).astype(np.uint8)
    for b in words:
        m[max(0, int(b[1]) - Y0):max(0, int(b[3]) - Y0), max(0, int(b[0]) - X0):max(0, int(b[2]) - X0)] = 0
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    inside = np.bincount(lab[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0].ravel(), minlength=n)
    for i in range(1, n):
        x, y, w, h, ar = st[i]
        if inside[i] > .4 * ar and ar > 20 and not (x == 0 or y == 0 or x + w == m.shape[1] or y + h == m.shape[0]):
            x0, y0, x1, y1 = min(x0, X0 + x), min(y0, Y0 + y), max(x1, X0 + x + w), max(y1, Y0 + y + h)
    return x0, y0, x1, y1


def _drawings(a, I, raw, light, lines, pics, area, maths=(), screen=False) -> list[dict]:
    """What is neither printed text nor a picture: frames, rules, ornaments, bullets, and what a reader added."""
    import cv2
    h, w = I.shape
    out = []
    size = float(np.median([ln.size for ln in lines if not ln.hand] or [30]))
    pad = .035 * (area[2] - area[0])
    zone = np.zeros((h, w), np.uint8)
    zx0, zy0, zx1, zy1 = int(max(0, area[0] - pad)), int(max(0, area[1] - pad)), int(min(w, area[2] + pad)), int(min(h, area[3] + pad))
    if screen:
        zx0, zy0, zx1, zy1 = 0, 0, w, h
    zone[zy0:zy1, zx0:zx1] = 1
    for p in pics:
        x0, y0, x1, y1 = p["box"]
        zone[max(0, int(y0) - 8):int(y1) + 9, max(0, int(x0) - 8):int(x1) + 9] = 0
    f = a.astype(np.float32)
    top, low = f.max(2), f.min(2)
    # 1. highlighters: bright and coloured
    mark = ((top - low > 24) & (top > 185) & (zone > 0)).astype(np.uint8)
    sure = ((top - low > 31) & (top > 190) & (zone > 0))
    mark = cv2.morphologyEx(cv2.morphologyEx(mark, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)), cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(mark)
    for i in range(1, n):
        x, y, cw, ch, area_ = st[i]
        if area_ < 1.2 * size * size or sure[y:y + ch, x:x + cw][lab[y:y + ch, x:x + cw] == i].mean() < .25:
            continue
        for ln in lines:
            t = [ln.box[0], int(ln.base - .95 * ln.size), ln.box[2], int(ln.base + .32 * ln.size)]
            band = (lab[max(0, t[1]):t[3], max(0, t[0] - 6):t[2] + 6] == i)
            if not band.size or band.mean() < .02:
                continue
            xs = np.flatnonzero(band.mean(0) > .35)
            if len(xs) < .8 * size:
                continue
            bx = [max(0, t[0] - 6) + int(xs[0]), t[1], max(0, t[0] - 6) + int(xs[-1]) + 1, t[3]]
            pix = f[bx[1]:bx[3], bx[0]:bx[2]][(lab[bx[1]:bx[3], bx[0]:bx[2]] == i) & (I[bx[1]:bx[3], bx[0]:bx[2]] < 60)]
            if len(pix):
                out.append({"type": "mark", "box": bx, "fill": _hex(np.median(pix, axis=0) * 255 / 250), "r": [3] * 4, **({} if screen else {"layer": "notes"})})
    faint = ((I > 34) & (zone > 0)).astype(np.uint8)           # thin grey lines count when a part of them is clear
    n, lab, st, _ = cv2.connectedComponentsWithStats(faint)
    clear = np.bincount(lab[I > 62], minlength=n) > 6
    clear[0] = False
    m = (clear[lab] & (I > 46)).astype(np.uint8)
    # 2. filled shapes, with light words or signs in them
    solid = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(1 - solid)
    for i in range(1, n):                       # light words and signs are holes in the shape
        if st[i][2] < 3 * size and st[i][3] < 1.6 * size and st[i][4] > .3 * st[i][2] * st[i][3] * .3:
            x, y, cw, ch = st[i][:4]
            ring = solid[max(0, y - 6):y + ch + 6, max(0, x - 6):x + cw + 6]
            if ring.mean() > .35:
                solid[y:y + ch, x:x + cw][lab[y:y + ch, x:x + cw] == i] = 1
    solid = cv2.morphologyEx(solid, cv2.MORPH_OPEN, np.ones((int(.62 * size),) * 2, np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(solid)
    boxes = []
    for i in range(1, n):
        x, y, cw, ch, ar = st[i]
        if ar < 4 * size * size or cw < 1.5 * size or ar < .6 * cw * ch:
            continue
        if cw < 5 * size and m[lab == i].mean() < .7:
            continue                            # a large letter, not a filled box
        if x <= zx0 + 2 or y <= zy0 + 2 or x + cw >= zx1 - 2 or y + ch >= zy1 - 2:
            m[lab == i] = 0                     # the table under the book, the edge of the page
            continue
        full = m[y:y + ch, x:x + cw]
        pix = f[y:y + ch, x:x + cw][(I[y:y + ch, x:x + cw] > .8 * np.percentile(I[y:y + ch, x:x + cw], 90))]
        tone = np.median(pix, axis=0)
        like = np.abs(f[y:y + ch, x:x + cw] - tone).max(2) < 60
        own = [ln for ln in lines if x < (ln.box[0] + ln.box[2]) / 2 < x + cw and y < (ln.box[1] + ln.box[3]) / 2 < y + ch]
        for ln in own:
            like[max(0, ln.box[1] - y):max(0, ln.box[3] - y), max(0, ln.box[0] - x):max(0, ln.box[2] - x)] |= ln.light
        if like.mean() < .62 or own and not any(ln.light for ln in own):
            continue                            # heavy letters close together, not a filled box
        if like.mean() < .93:                   # not a rectangle: its own outline
            shape = np.where(cv2.morphologyEx((lab == i).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)) > 0, 255, 0).astype(I.dtype)
            out.append({"type": "path", "ink": Piece(shape, [x, y, x + cw, y + ch]), "box": [x, y, x + cw, y + ch], "fill": _hex(tone), "back": 1})
        else:
            out.append({"type": "rect", "box": [x, y, x + cw, y + ch], "fill": _hex(tone), "r": _corner(full > 0, 1)})
        boxes.append((x, y, x + cw, y + ch))
        hole = ((255 - I[y:y + ch, x:x + cw]) > 130).astype(np.uint8)
        for ln in lines:
            if ln.light:
                hole[max(0, ln.box[1] - y - 2):max(0, ln.box[3] - y + 2), max(0, ln.box[0] - x - 2):max(0, ln.box[2] - x + 2)] = 0
        cv2.rectangle(hole, (0, 0), (cw - 1, ch - 1), 0, 5)
        k2, l2, s2, _ = cv2.connectedComponentsWithStats(cv2.dilate(hole, np.ones((9, 9), np.uint8)))
        for j in range(1, k2):
            qx, qy, qw, qh, qa = s2[j]
            if qa > .15 * size * size and qx > 3 and qy > 3 and qx + qw < cw - 3 and qy + qh < ch - 3:
                out.append({"type": "path", "white": 1, "box": [x + qx, y + qy, x + qx + qw, y + qy + qh], "fill": "#ffffff"})
        m[max(0, y - 2):y + ch + 2, max(0, x - 2):x + cw + 2] = 0
    # 3. what was written by hand
    J = I.copy()
    for ln in lines:
        if ln.hand:
            x0, y0, x1, y1 = ln.box
            cut = np.zeros_like(I[y0:y1, x0:x1])
            cut[:] = I[y0:y1, x0:x1]
            out.append({"type": "path", "ink": I, "box": ln.box, "fill": _colour(a, I, ln.box), "layer": "notes", "t": ln.t})
            m[y0:y1, x0:x1] = 0
    # 4. underlining: straight ones are printed, the others were drawn
    for ln in lines:
        if ln.hand:
            continue
        keep = []
        for u in ln.under:
            zone_ = I[int(u[1]):int(u[3]) + 1, int(u[0]):int(u[2])]
            ys = np.array([np.average(np.arange(len(c)), weights=c + 1e-3) for c in (zone_ * (zone_ > 60)).T[::3]])
            f1 = np.polyfit(range(len(ys)), ys, 1) if len(ys) > 3 else [0, 0]
            wave = float(np.abs(np.polyval(f1, range(len(ys))) - ys).mean()) if len(ys) > 3 else 0
            bold = sum(w.style[0] for w in ln.words) > .5 * len(ln.words)
            if bold or wave < .35 and ln.size > 1.15 * size:
                keep.append(u)
            else:
                u.append("hand")
                c = _colour(a, I, u[:4])
                only = np.zeros_like(I)
                q = [max(0, int(v)) for v in (u[0] - 2, u[1] - 3, u[2] + 2, u[3] + 4)]
                z = I[q[1]:q[3], q[0]:q[2]]
                run = cv2.morphologyEx((z > 50).astype(np.uint8), cv2.MORPH_OPEN, np.ones((1, max(9, int(.8 * size))), np.uint8))
                only[q[1]:q[3], q[0]:q[2]] = np.where(cv2.dilate(run, np.ones((3, 5), np.uint8)) > 0, z, 0)
                out.append({"type": "path", "ink": Piece(only, [u[0], u[1] - 2, u[2], u[3] + 3]), "box": [u[0], u[1] - 2, u[2], u[3] + 3], "fill": c, "layer": "notes"})
            m[int(u[1]) - 3:int(u[3]) + 4, int(u[0]) - 3:int(u[2]) + 3] = 0
        ln.under = [*keep, *[u for u in ln.under if u[-1] == "hand"]]
    for b in maths:
        m[max(0, int(b[1]) - 3):int(b[3]) + 4, max(0, int(b[0]) - 3):int(b[2]) + 4] = 0
    # 5. the printed words are taken away, but not a rule that runs close under them
    thin = cv2.bitwise_and(((I > 30) & (zone > 0)).astype(np.uint8), cv2.dilate(m, np.ones((3, 3), np.uint8)) | faint)
    run = cv2.morphologyEx(cv2.morphologyEx(thin, cv2.MORPH_CLOSE, np.ones((1, 9), np.uint8)), cv2.MORPH_OPEN, np.ones((1, max(30, int(4 * size))), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(run)
    rule = np.zeros_like(m)
    for i in range(1, n):
        x, y, cw, ch, ar = st[i]
        over = m[max(0, y - 6):max(0, y - 2), x:x + cw].mean() if y > 6 else 0
        if ch < max(6, .3 * size) and over < .12 and m[y + ch + 2:y + ch + 5, x:x + cw].mean() < .12:
            words_ = any(not ln.hand and x < ln.box[2] and x + cw > ln.box[0] and abs(y + ch / 2 - ln.base) < 1.1 * ln.size for ln in lines)
            rule[(lab == i) & (thin > 0)] = words_
    for ln in lines:
        if ln.hand:
            continue
        for wd in ln.words:
            x0, y0, x1, y1 = wd.at
            y0, y1 = min(y0, int(ln.base - .8 * ln.size)), max(y1, int(ln.base + .28 * ln.size))
            m[max(0, y0 - 3):y1 + 4, max(0, x0 - 3):x1 + 4] = 0
    m |= rule
    # 6. the rest: rules, frames, ornaments
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)))
    small = []
    for i in range(1, n):
        x, y, cw, ch, ar = [int(v) for v in st[i]]
        own = lab[y:y + ch, x:x + cw] == i
        if ar < max(14, .035 * size * size) or x <= zx0 + 1 or y <= zy0 + 1 or x + cw >= zx1 - 1 or y + ch >= zy1 - 1:
            continue
        only = np.where(cv2.dilate((lab == i).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0, I, 0) if cw > 2 * size or ch > 2 * size else None
        colour = _hex(np.median(f[y:y + ch, x:x + cw][own & (I[y:y + ch, x:x + cw] >= np.percentile(I[y:y + ch, x:x + cw][own], 60))], axis=0))
        thick = float(np.median(own.sum(0)[own.sum(0) > 0]))
        if cw > 2.2 * size and ch < max(9, .5 * size) and own.any(0).mean() > .9 and thick < .3 * size:      # a rule
            cy = y + float(np.average(np.arange(ch), weights=own.sum(1)))
            soft = float((I[y:y + ch, x:x + cw] * own).sum() / max(1, cw) / 230)
            out.append({"type": "line", "box": [x, cy, x + cw, cy], "stroke": colour, "sw": min(thick, max(1.0, soft))})
            continue
        if ch > 2.2 * size and cw < max(9, .5 * size) and own.any(1).mean() > .9 and cw < float(np.median(own.sum(1)[own.sum(1) > 0])) + .16 * size:
            cx = x + float(np.average(np.arange(cw), weights=own.sum(0)))
            out.append({"type": "line", "box": [cx, y, cx, y + ch], "stroke": colour, "sw": float(np.median(own.sum(1)[own.sum(1) > 0]))})
            continue
        if (cw > 6 * size and ch > 2.5 * size or cw > 2.5 * size and ch > 1.3 * size and min(own[:5].any(0).mean(), own[-5:].any(0).mean(), own[:, :5].any(1).mean(), own[:, -5:].any(1).mean()) > .9) and ar < .3 * cw * ch:                                         # a frame
            t = max(5, min(int(.3 * size), int(.2 * ch)))
            side = [own[:t].any(0).mean(), own[-t:].any(0).mean(), own[:, :t].any(1).mean(), own[:, -t:].any(1).mean()]
            hid = [b for b in boxes if b[0] < x + cw and b[2] > x and b[1] < y + ch and b[3] > y - 6]
            if sum(v > .8 for v in side) >= 3 or sum(v > .55 for v in side) == 4 or hid and sum(v > .55 for v in side) >= 3:
                fr, box = own[t:-t, t:-t], [x, y, x + cw, y + ch]
                for b in hid:                    # a filled title sits on the frame
                    box = [min(box[0], b[0]) if abs(box[0] - b[0]) < size else box[0], box[1], box[2], box[3]]
                fill = _tint(raw, light, box, lines, I)
                sw = float(np.median(own[:, cw // 3:2 * cw // 3].sum(0)) / 2)
                out.append({"type": "rect", "box": box, "stroke": colour, "sw": max(1.0, min(sw, 6)), "r": [min(v, 1.2 * size) for v in _round(own)], **({"fill": fill} if fill else {})})
                continue
        small.append({"box": [x, y, x + cw, y + ch], "fill": colour, "ink": None if only is None else Piece(only, [x, y, x + cw, y + ch]), "ar": ar})
    _level(out, size)
    tinted = [d["box"] for d in out if d["type"] == "rect" and d.get("fill")]
    out[:] = [d for d in out if d["type"] != "mark" or not any(b[0] - 3 < d["box"][0] and d["box"][2] < b[2] + 3 and b[1] - 6 < d["box"][1] and d["box"][3] < b[3] + 6 for b in tinted)]
    dark = _print_ink(lines)
    # pieces of one ornament are drawn together
    for d in _together(small, .45 * size):
        x0, y0, x1, y1 = d["box"]
        if max(x1 - x0, y1 - y0) < .22 * size:
            continue
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        by_hand = any(ln.hand and ln.box[0] - 3 * size < cx < ln.box[2] + 3 * size and ln.box[1] - 1.5 * size < cy < ln.box[3] + 1.8 * size for ln in lines)
        clean = Piece(I, d["box"]) if d["ink"] is None else d["ink"]
        if by_hand and min(x1 - x0, y1 - y0) > 4 * size and d["ink"] is not None:       # a printed figure with writing beside or in it stays; the pencil on it goes
            strong = cv2.dilate(((clean.a > .62 * dark).astype(np.uint8)), np.ones((7, 7), np.uint8)) > 0
            z = clean.a > 60
            if z.any() and strong[z].mean() > .5:
                by_hand, clean.a = False, np.where(strong, clean.a, 0)
        if d["ink"] is None:
            for ln in lines:                    # the words nearby are no part of it
                for wd in ln.words if not ln.hand else []:
                    q = wd.at
                    if q[0] < x1 + 4 and q[2] > x0 - 4 and q[1] < y1 + 4 and q[3] > y0 - 4:
                        clean[max(0, q[1] - 2):q[3] + 2, max(0, q[0] - 2):q[2] + 2][:] = 0
        out.append({"type": "path", "ink": clean, "box": d["box"], "fill": d["fill"], **({"layer": "notes"} if by_hand else {})})
    return out


def _fields(raw, ground, out, size) -> None:
    """The coloured fields of a diagram that a program drew: each is one colour, so it is found even when arrows tie its frame to others."""
    import cv2
    soft = cv2.medianBlur(np.clip(raw, 0, 255).astype(np.uint8), 5).astype(np.int16)
    few = soft[::3, ::3].reshape(-1, 3)
    v, back, n = np.unique(few // 5, axis=0, return_inverse=True, return_counts=True)
    v = [np.median(few[back.ravel() == i], axis=0) for i in np.argsort(-n)[:16] if n[i] > .002 * len(few)]
    kept = []
    both = lambda a, b: max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1])) / max(1, (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1])))
    for k in v:
        if np.abs(k - np.array(ground)).max() < 5 or any(np.abs(k - q).max() < 6 for q in kept):
            continue
        kept.append(k)
        m = cv2.morphologyEx((np.abs(soft - k).max(2) <= 4).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        _, _, st, _ = cv2.connectedComponentsWithStats(m)
        for x, y, w, h, area in st[1:]:
            box = [int(x), int(y), int(x + w), int(y + h)]
            if min(w, h) < 1.6 * size or area < .45 * w * h:          # the words in it are holes
                continue
            edge = m[y:y + h, x:x + w]
            if min(edge[:, w // 2 - 2:w // 2 + 2].max(), edge[2:6, w // 5:-w // 5].mean() > .55, edge[-6:-2, w // 5:-w // 5].mean() > .55, edge[h // 5:-h // 5, 2:6].mean() > .55, edge[h // 5:-h // 5, -6:-2].mean() > .55) == 0:
                continue
            old = next((d for d in out if d["type"] == "rect" and both(d["box"], box) > .75), None)
            tone = _hex(np.clip(k / np.array(ground) * 255, 0, 255))
            if old:
                old.setdefault("fill", tone)
            else:
                out.insert(0, {"type": "rect", "box": box, "fill": tone, "r": [.35 * size] * 4})


def _level(out, size) -> None:
    """Pieces of one rule, cut by an ornament or by dust, get the same height; close ones are joined."""
    rules = sorted((d for d in out if d["type"] == "line" and d["box"][1] == d["box"][3]), key=lambda d: d["box"][0])
    for i, d in enumerate(rules):
        group = [d]
        for e in rules[i + 1:]:
            if abs(e["box"][1] - group[-1]["box"][1]) < .75 * size and -4 < e["box"][0] - group[-1]["box"][2] < 3.2 * size:
                group.append(e)
        if len(group) > 1:
            n = [e["box"][2] - e["box"][0] for e in group]
            y = float(np.average([e["box"][1] for e in group], weights=n))
            sw, ink_ = max(e["sw"] for e in group), max(group, key=lambda e: e["box"][2] - e["box"][0])["stroke"]
            for e in group:
                e["box"][1] = e["box"][3] = y
                e["sw"], e["stroke"] = sw, ink_
            for a, b in zip(group, group[1:]):
                if b["box"][0] - a["box"][2] < .7 * size:
                    b["box"][0] = a["box"][0]
                    a["gone"] = 1
    out[:] = [d for d in out if not d.get("gone")]


def _round(m) -> list[float]:
    """The radius of the corners of a frame, from where its sides begin."""
    h, w = m.shape
    r = []
    for sy, sx in ((0, 0), (0, 1), (1, 1), (1, 0)):
        q = m[::-1] if sy else m
        q = q[:, ::-1] if sx else q
        n = min(h, w) // 2
        first = np.flatnonzero(q[:4, :n].any(0))
        r.append(float(first[0]) if len(first) else 0.0)
    v = float(max(r))
    return [v] * 4


def _tint(raw, light, box, lines, I) -> str:
    """The colour of the paper inside a frame, when it differs from the paper around it."""
    x0, y0, x1, y1 = [int(v) for v in box]
    d = max(16, int(.12 * (y1 - y0)))
    around = np.zeros(I.shape, bool)
    around[max(0, y0 - d):y1 + d, max(0, x0 - d):x1 + d] = True
    around[max(0, y0 - 5):y1 + 5, max(0, x0 - 5):x1 + 5] = False
    p, q = raw[y0 + 8:y1 - 8, x0 + 8:x1 - 8].reshape(-1, 3), raw[around & (I < 25)]
    if len(p) < 50 or len(q) < 50:
        return ""
    c = np.clip(_usual(p) / np.maximum(np.median(q, axis=0), 1) * 255, 0, 255)
    return _hex(c) if 255 - c.min() > 9 else ""


def _cell_tint(raw, box, I) -> str:
    """The colour of a cell, beside the colour of the paper of the whole page."""
    x0, y0, x1, y1 = [int(v) for v in box]
    p, q = raw[y0 + 3:y1 - 3, x0 + 3:x1 - 3].reshape(-1, 3), raw[::9, ::9][I[::9, ::9] < 10]
    if len(p) < 30 or len(q) < 30:
        return ""
    c = np.clip(_usual(p) / np.maximum(np.median(q, axis=0), 1) * 255, 0, 255)
    return _hex(c) if 255 - c.min() > 9 else ""


def _usual(p) -> np.ndarray:
    """The colour that most of these dots have: the paper, not the words on it."""
    q = (p // 12).astype(np.int64)
    key = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
    v, n = np.unique(key, return_counts=True)
    return np.median(p[np.abs(p - p[key == v[n.argmax()]].mean(0)).max(1) < 14], axis=0)


def _lies(a, b) -> float:
    """How much of a lies in b. A rule has no height, so one point is lent to it."""
    w, h = max(1, a[2] - a[0]), max(1, a[3] - a[1])
    return max(0, min(a[0] + w, b[2]) - max(a[0], b[0])) * max(0, min(a[1] + h, b[3]) - max(a[1], b[1])) / (w * h)


def _together(parts, gap) -> list[dict]:
    parts = [dict(p) for p in parts]
    moved = True
    while moved:
        moved = False
        for i in range(len(parts)):
            for j in range(i + 1, len(parts)):
                a, b = parts[i], parts[j]
                if a["ink"] is None and b["ink"] is None and a["box"][0] - gap < b["box"][2] and b["box"][0] - gap < a["box"][2] and a["box"][1] - gap < b["box"][3] and b["box"][1] - gap < a["box"][3]:
                    big = a if a["ar"] >= b["ar"] else b
                    parts[i] = {"box": [min(a["box"][0], b["box"][0]), min(a["box"][1], b["box"][1]), max(a["box"][2], b["box"][2]), max(a["box"][3], b["box"][3])], "fill": big["fill"], "ink": None, "ar": a["ar"] + b["ar"]}
                    del parts[j]
                    moved = True
                    break
            if moved:
                break
    return parts


# ---------- drawing ----------
