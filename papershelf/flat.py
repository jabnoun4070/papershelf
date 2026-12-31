"""A photographed page made flat: turned the right way up, its lines straight and level, its light even."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageOps

from . import eyes


def screen(im: Image.Image) -> Image.Image:
    """The page alone, out of the screenshot of a phone: without its bars, and without the ends of the pages before and after it."""
    im = ImageOps.exif_transpose(im).convert("RGB")
    W, H = im.size
    if H < 1.75 * W or W < 400:
        return im
    a, e = np.asarray(im).astype(np.int16), max(6, int(.012 * W))
    side = np.stack([np.median(a[:, 2:e], axis=1), np.median(a[:, -e:-2], axis=1)], 1)        # the colour at the left and at the right of each row
    paper = np.median(side[int(.25 * H):int(.75 * H)].reshape(-1, 3), axis=0)
    page = np.abs(side - paper).max((1, 2)) <= 6
    if (np.abs(side - paper).max((1, 2))[page] <= 1).mean() < .5:       # paper before a camera is never one colour to the last bit: a photo keeps all it shows
        return im
    if page[:int(.03 * H)].mean() > .5:         # no bar at the top: a long page, not a screen
        return im
    runs, y, gap = [], 0, int(.012 * H)
    gone = np.abs(side - paper).max(2).min(1) > 6                              # both sides have another colour: not the page
    while y < H:
        if gone[y]:
            y += 1
            continue
        z = y
        while z < H and not gone[z:z + gap].all():
            z += 1
        runs.append((y, z))
        y = z + 1
    y0, y1 = max(runs, key=lambda r: r[1] - r[0], default=(0, H))
    return im.crop((0, y0, W, y1)) if y1 - y0 > .3 * H else im


def fair(im: Image.Image, most=14e6) -> Image.Image:
    """No larger than a page at 400 dots to the inch: more shows no letter better, and fills the memory."""
    k = (most / (im.width * im.height)) ** .5
    return im.convert("RGB").resize((round(im.width * k), round(im.height * k)), Image.LANCZOS) if k < 1 else im


def best(crops: list) -> list[tuple[str, float]]:
    """(what stands there, how sure): each line by the reader that knows its letters. To the other one it is as strange upside down as upright."""
    crops = [c.crop((0, 0, min(c.width, 14 * c.height), c.height)) for c in crops]              # the beginning of a line says enough
    out = [(r["text"], r["sure"]) for r in eyes.words(crops)]
    odd = [n for n, (_, s) in enumerate(out) if s < .93] if eyes.arabic_there() else []
    for n, (t, s) in zip(odd, eyes.arabic([crops[n] for n in odd]) if odd else []):
        if s > out[n][1] and any("\u0621" <= c <= "\u064a" for c in t):
            out[n] = (t, s)
    return out


def upright(im: Image.Image, told=False) -> tuple:
    """The picture turned so that its lines can be read, with the lines found in it. told: and how many quarter turns to the left it took."""
    import cv2
    im = ImageOps.exif_transpose(im).convert("RGB")
    q = eyes.find(im, 1280)
    if not q:
        return (im, q, 0) if told else (im, q)
    size = lambda x: (np.linalg.norm(x[0] - x[1]), np.linalg.norm(x[0] - x[3]))
    long = sorted(q, key=lambda x: -max(size(x)))[:7]
    tall = sum(1 if size(x)[1] > size(x)[0] else -1 for x in long) > 0
    a = np.asarray(im)

    def sure(turned):
        crops = []
        for x in long:
            w, h = size(x)
            k = 48 / max(1.0, min(w, h))
            W, H = max(4, int(w * k)), max(4, int(h * k))
            c = cv2.warpPerspective(a, cv2.getPerspectiveTransform(x, np.array([[0, 0], [W, 0], [W, H], [0, H]], np.float32)), (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            crops.append(Image.fromarray(np.rot90(c, turned).copy()))
        got = best(crops)
        n = sum(len(t) for t, _ in got)
        return sum(s ** 2 * min(20, len(t)) for t, s in got), n > 30 and sum(s * len(t) for t, s in got) > .93 * n
    ways = (1, 3) if tall else (0, 2)
    first, plain = sure(ways[0])                # letters on their head are never read so well: the other way is not tried
    marks = [first, 0 if plain else sure(ways[1])[0]]
    turn = ways[int(marks[1] > marks[0] * 1.05)]
    if turn and max(marks) < 12:                # a few single letters, as in a drawing: nothing is turned for them
        turn = 0
    if turn:
        im = im.transpose({1: Image.ROTATE_90, 2: Image.ROTATE_180, 3: Image.ROTATE_270}[turn])
        q = eyes.find(im, 1600)
    return (im, q, turn) if told else (im, q)


def grain(im: Image.Image) -> float:
    """How much every dot differs from its neighbours where nothing is written, in steps of light: under 5 for a scan or a photo by day, 15 and more for one taken in the dark."""
    import cv2
    g = np.asarray(im.convert("L")).astype(np.float32)
    if min(g.shape) < 80:
        return 0.0
    l = np.abs(cv2.filter2D(g, cv2.CV_32F, np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], np.float32))[4:-4, 4:-4])
    tiles = cv2.resize(l, (max(4, l.shape[1] // 16), max(4, l.shape[0] // 16)), interpolation=cv2.INTER_AREA)
    return float(np.percentile(tiles, 20)) / 6 / .8           # the quietest fifth of the page is paper, however dense the print


def calm(im: Image.Image) -> Image.Image:
    """The grain of a photo taken in the dark is smoothed, and the letters keep their edges. An even picture comes back as it is."""
    n = grain(im)
    if n < 9:
        return im
    import cv2
    return Image.fromarray(cv2.fastNlMeansDenoisingColored(np.asarray(im.convert("RGB")), None, 1.1 * min(n, 45), 1.1 * min(n, 45), 5, 15))


def lean(quads) -> float:
    """By how many degrees the lines of the page fall to the right. 0 when they do not agree."""
    l = [(np.degrees(np.arctan2(*(q[1] - q[0])[::-1])), np.linalg.norm(q[1] - q[0])) for q in quads if np.linalg.norm(q[1] - q[0]) > 3 * np.linalg.norm(q[3] - q[0])]
    if len(l) < 3:
        return 0.0
    v, w = np.array([x for x, _ in l]), np.array([x for _, x in l])
    o = np.argsort(v)
    mid = float(v[o][np.searchsorted(np.cumsum(w[o]), w.sum() / 2)])
    return mid if abs(mid) < 40 and (w * (np.abs(v - mid) < 1.5)).sum() > .6 * w.sum() else 0.0


def turned(im: Image.Image, angle: float, ground=(255, 255, 255)) -> Image.Image:
    """The page turned back by its lean. Around it lies more of its own ground."""
    return im.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=tuple(int(v) for v in ground))


def night(im: Image.Image) -> bool:
    """Light letters on a dark ground of one colour: a dark screen, a dark poster, a blackboard made by a program."""
    a = np.asarray(im.convert("RGB").resize((min(im.width, 600), max(1, round(im.height * min(im.width, 600) / im.width))), Image.NEAREST)).astype(np.int32)
    q = a // 16
    v, n = np.unique(q[:, :, 0] << 8 | q[:, :, 1] << 4 | q[:, :, 2], return_counts=True)
    c = int(v[n.argmax()])
    return bool(n.max() > .35 * q[:, :, 0].size and max(c >> 8, c >> 4 & 15, c & 15) <= 5 and (a.max(2) < 100).mean() > .5)


def light_letters(im: Image.Image, quads) -> bool:
    """Whether the words themselves stand on the dark ground. A white drawing with dark words can lie on black too."""
    g = np.asarray(im.convert("L"))
    v = [float(np.median(g[max(0, int(q[:, 1].min())):int(q[:, 1].max()) + 1, max(0, int(q[:, 0].min())):int(q[:, 0].max()) + 1])) for q in quads]
    return bool(v) and sum(x < 110 for x in v) > .6 * len(v)


def flip(im: Image.Image) -> Image.Image:
    """Light and dark changed, the colours kept."""
    import cv2
    h = cv2.cvtColor(np.asarray(im.convert("RGB")), cv2.COLOR_RGB2HLS)
    h[:, :, 1] = 255 - h[:, :, 1]
    return Image.fromarray(cv2.cvtColor(h, cv2.COLOR_HLS2RGB))


def day(im: Image.Image) -> Image.Image:
    """The same page with light and dark changed, and every colour kept."""
    import cv2
    h = cv2.cvtColor(np.asarray(im.convert("RGB")), cv2.COLOR_RGB2HLS)
    h[:, :, 1] = 255 - h[:, :, 1]
    low = int(np.percentile(h[:, :, 1], 60))     # the ground of a dark screen is seldom quite black: it becomes white
    h[:, :, 1] = np.clip(h[:, :, 1].astype(np.float32) * 255 / max(120, low), 0, 255).astype(np.uint8)
    return Image.fromarray(cv2.cvtColor(h, cv2.COLOR_HLS2RGB))


def _bases(a, quads) -> list:
    """Points on the foot of the letters of each line: [(x, y), …] for each line that is long enough."""
    import cv2
    g = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    out = []
    for q in quads:
        w, h = np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[0] - q[3])
        if w < 4 * h or h < 7:
            continue
        k = 40 / h
        W, H = int(w * k), 40
        M = cv2.getPerspectiveTransform(q, np.array([[0, 0], [W, 0], [W, H], [0, H]], np.float32))
        c = cv2.warpPerspective(g, M, (W, H), flags=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        ink = np.clip(np.percentile(c, 85) - c - 18, 0, None)
        n = max(2, min(12, round(W / 130)))
        pts = []
        for s in range(n):
            p = ink[:, W * s // n:W * (s + 1) // n].sum(1)
            if p.max() <= 0:
                continue
            p = np.convolve(p, [.25, .5, .25], "same")
            low = np.flatnonzero(p > .45 * p.max())
            if len(low) and p.sum() > .1 * ink.sum() / n:
                y = low[-1] + .5
                pts.append(((W * (s + .5) / n), y))
        if len(pts) >= 2:
            p = cv2.perspectiveTransform(np.array([pts], np.float32), np.linalg.inv(M))[0]
            f = np.polyfit(p[:, 0], p[:, 1], min(2, len(p) - 1))        # a foot far from its line is a "g" or a comma
            r = np.abs(np.polyval(f, p[:, 0]) - p[:, 1])
            p = p[r < max(1.2, 2.5 * np.median(r))]
            if len(p) >= 2:
                out.append(p)
    return out


def _bend(groups, w, h, along, terms, weight=.004) -> np.ndarray | None:
    """Coefficients of a smooth shift that makes each group of points level. along: the axis the lines follow."""
    size = sum(len(g) for g in groups)
    if len(groups) < 2 or size < 6:
        return None
    n = len(terms)
    A, b, r = np.zeros((size + n, n + len(groups))), np.zeros(size + n), 0
    for k, g in enumerate(groups):
        u, v = (g[:, 0] / w - .5, g[:, 1] / h - .5)
        s, t = (u, v) if along == 0 else (v, u)
        m = 1 / np.sqrt(len(g))
        for p in range(len(g)):
            for j, (i, l) in enumerate(terms):
                A[r, j] = m * s[p] ** i * t[p] ** l
            A[r, n + k] = m
            b[r] = m * (g[p, 1] if along == 0 else g[p, 0])
            r += 1
    for j, (i, l) in enumerate(terms):          # high bends only when the lines ask for them
        A[r, j] = weight * (i + l) ** 2
        r += 1
    for _ in range(3):
        x = np.linalg.lstsq(A, b, rcond=None)[0]
        e = np.abs(A[:size] @ x - b[:size])
        bad = e > max(4 * np.median(e), 1e-3)
        A[:size][bad] *= .3
        b[:size][bad] *= .3
    return x[:n]


def bent(im: Image.Image, quads) -> float:
    """How far the middle of a line lies beside its two ends, in heights of a line; what most lines agree on. A copied book has it, a page from a program does not."""
    out = []
    for p in _bases(np.asarray(im), [q for q in quads if np.linalg.norm(q[0] - q[1]) > .35 * im.width]):
        if len(p) > 4:
            x = (p[:, 0] - p[:, 0].mean()) / max(1, np.ptp(p[:, 0]))
            out.append(np.polyfit(x, p[:, 1], 2)[0] / 4)
    high = float(np.median([np.linalg.norm(q[0] - q[3]) for q in quads])) if len(quads) else 1.0
    return abs(float(np.median(out))) / max(1.0, high) if len(out) > 2 else 0.0


def rolled(im: Image.Image) -> Image.Image:
    """A page that is bent by more than a line, as in an open thick book: its strips are laid side by side again. The rows must stand out clearly better afterwards; if not, it comes back as it was."""
    import cv2
    k = min(1.0, 1100 / im.width)
    g = cv2.resize(cv2.cvtColor(np.asarray(im.convert("RGB")), cv2.COLOR_RGB2GRAY), None, fx=k, fy=k, interpolation=cv2.INTER_AREA).astype(np.float32)
    ink = np.clip(cv2.GaussianBlur(cv2.morphologyEx(g, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8)), (0, 0), 9) - g - 25, 0, 90)
    h, w = ink.shape
    n = 22
    rows = np.stack([np.convolve(ink[:, w * i // n:w * (i + 1) // n].mean(1), [.25, .5, .25], "same") for i in range(n)])
    full = np.flatnonzero(rows.std(1) > .3 * np.median(rows.std(1)))
    if len(full) < 8:
        return im
    far, at, y = max(6, h // 60), [], 0.0
    for a, b in zip(full, full[1:]):            # how far each strip lies below the one before
        p, q = rows[a] - rows[a].mean(), rows[b] - rows[b].mean()
        c = [float((p[far:-far] * q[far + d:h - far + d]).sum()) for d in range(-far, far + 1)]
        y += int(np.argmax(c)) - far
        at.append(y)
    x = (np.r_[full] + .5) / n - .5
    f = np.polyfit(x, np.r_[0, at], 4)
    f[-2] = f[-2] if abs(f[-2]) < .3 * h else 0
    line = np.polyval(f, (np.arange(w) + .5) / w - .5)
    line -= np.median(line)
    if np.ptp(line) < .006 * h:
        return im
    X, Y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    even = cv2.remap(ink, X, Y + line[None].astype(np.float32), cv2.INTER_LINEAR)
    if even.mean(1).std() < 1.25 * ink.mean(1).std():
        return im
    a = np.asarray(im.convert("RGB"))
    H, W = a.shape[:2]
    X, Y = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    much = np.interp(np.arange(W) * k, np.arange(w), line) / k
    return Image.fromarray(cv2.remap(a, X, Y + much[None].astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE))


def _shift(x, terms, s, t):
    return sum(c * s ** i * t ** l for c, (i, l) in zip(x, terms))


ROWS = [(1, 0), (1, 1), (1, 2), (2, 0), (2, 1), (3, 0)]
COLS = [(1, 0), (1, 1), (2, 0), (2, 1)]


def _edges(quads, h) -> list:
    """Lines of text that begin or end above each other: their edges should stand upright."""
    out = []
    for side in (0, 1):
        pts = sorted(((q[0] + q[3]) / 2 if side == 0 else (q[1] + q[2]) / 2 for q in quads), key=lambda p: p[1])
        used = set()
        for i, p in enumerate(pts):
            if i in used:
                continue
            run, last, lean = [p], p, 0.0
            for j in range(i + 1, len(pts)):
                d = pts[j] - last
                if j in used or d[1] < 4 or d[1] > .06 * h:
                    continue
                want = lean * d[1]
                if abs(d[0] - want) < 2.2 + .06 * d[1]:
                    run.append(pts[j])
                    used.add(j)
                    if len(run) > 2:
                        lean = np.polyfit([r[1] for r in run], [r[0] for r in run], 1)[0]
                    last = pts[j]
            if len(run) >= 4:
                out.append(np.array(run))
    return out


def straight(im: Image.Image, quads=None, tall=2200) -> Image.Image:
    """The page with level lines and upright edges, large enough to read small letters."""
    import cv2
    a = np.asarray(im)
    h, w = a.shape[:2]
    quads = eyes.find(im) if quads is None else quads
    rows = _bend(_bases(a, quads), w, h, 0, ROWS)
    cols = _bend(_edges(quads, h), w, h, 1, COLS)
    k = max(1.0, min(3.0, tall / max(h, w)))
    W, H = int(w * k), int(h * k)
    X, Y = np.meshgrid((np.arange(W) + .5) / k, (np.arange(H) + .5) / k)
    x, y = X.astype(np.float32), Y.astype(np.float32)
    for _ in range(7):
        u, v = x / w - .5, y / h - .5
        if rows is not None:
            y = (Y + _shift(rows, ROWS, u, v)).astype(np.float32)
        if cols is not None:
            x = (X + _shift(cols, COLS, v, u)).astype(np.float32)
    return Image.fromarray(cv2.remap(a, x - .5, y - .5, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE))


def drawn(im: Image.Image) -> tuple | None:
    """The colour of the ground when this was made by a program and not by a camera: a large part of it is one colour to the last bit. None for a photo or a scan."""
    a = np.asarray(im.convert("RGB").resize((min(im.width, 900), max(1, round(im.height * min(im.width, 900) / im.width))), Image.NEAREST)).astype(np.int64)
    c = (a[:, :, 0] << 16) | (a[:, :, 1] << 8) | a[:, :, 2]
    v, n = np.unique(c, return_counts=True)
    k = int(v[n.argmax()])
    rgb = (k >> 16, k >> 8 & 255, k & 255)
    return rgb if n.max() > .3 * c.size and min(rgb) > 200 else None


def plain(im: Image.Image) -> bool:
    """Drawn with a few colours, as a diagram is and a photo is not."""
    a = np.asarray(im.convert("RGB").resize((min(im.width, 500), max(1, round(im.height * min(im.width, 500) / im.width))), Image.NEAREST)).reshape(-1, 3) // 12
    n = np.sort(np.unique(a, axis=0, return_counts=True)[1])[::-1]
    return bool(n[:8].sum() > .82 * len(a))


def even(im: Image.Image, keep=(), ground=None) -> tuple[Image.Image, np.ndarray]:
    """The paper made white, shadows and coloured light removed. keep: boxes of pictures, whose light is taken from the paper around them. ground: the colour of the paper, when no light fell on it."""
    import cv2
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    h, w = a.shape[:2]
    if ground:
        big = np.broadcast_to(np.array(ground, np.float32), a.shape).copy()
        out = np.clip(a / big * 250 + .5, 0, 255).astype(np.uint8)
        out[out.min(2) >= 248] = 255
        return Image.fromarray(out), big
    k = 700 / max(h, w)
    s = cv2.resize(a, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA)
    m = np.ones(s.shape[:2], np.uint8)
    for x0, y0, x1, y1 in keep:
        m[max(0, int(y0 * k) - 3):int(y1 * k) + 4, max(0, int(x0 * k) - 3):int(x1 * k) + 4] = 0
    light = s.max(2)
    top = cv2.dilate(light, np.ones((13, 13), np.uint8))
    m &= (light > .9 * top).astype(np.uint8)    # paper: nearly as bright as its surroundings
    sat = s.max(2) - s.min(2)
    m &= (sat < np.median(sat[m > 0]) + 26).astype(np.uint8)                 # not a marker
    tone = s / np.maximum(light, 1)[:, :, None]                                # a pale marker is as bright as paper, but of another colour than the paper around it
    usual = np.median(tone[m > 0], axis=0)
    near = np.clip(np.where(m[:, :, None] > 0, tone, usual) * 255, 0, 255).astype(np.uint8)
    m &= (np.abs(tone * 255 - cv2.medianBlur(near, 101)).max(2) < 22).astype(np.uint8)
    bg = np.zeros_like(s)
    total = np.zeros(s.shape[:2], np.float32)
    for r, f in ((9, 1.0), (31, .05), (101, .003), (301, .0002)):       # near paper counts most; far paper fills the holes
        c = cv2.blur(m.astype(np.float32), (r, r)) * f
        for z in range(3):
            bg[:, :, z] += cv2.blur(s[:, :, z] * m, (r, r)) * f
        total += c
    none = total < 1e-5                         # no paper far and wide, as behind a large picture: its light is that of the rest of the page
    bg /= np.maximum(total, 1e-9)[:, :, None]
    bg[none] = np.median(s[m > 0], axis=0) if m.any() else 255
    bg = cv2.GaussianBlur(bg, (0, 0), 5)
    big = np.maximum(cv2.resize(bg, (w, h), interpolation=cv2.INTER_CUBIC), 30)
    return Image.fromarray(np.clip(a / big * 250 + .5, 0, 255).astype(np.uint8)), big


def paper(im: Image.Image) -> Image.Image:
    """The sheet cut out of the table it lies on, when its four corners can be seen."""
    import cv2
    a = np.asarray(im.convert("RGB"))
    k = 640 / max(a.shape[:2])
    s = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    h, w = s.shape[:2]
    lab = cv2.GaussianBlur(cv2.cvtColor(s, cv2.COLOR_RGB2LAB), (0, 0), 2)
    best = None
    for m in (cv2.threshold(lab[:, :, 0], 0, 255, cv2.THRESH_OTSU)[1], cv2.dilate(cv2.Canny(lab[:, :, 0], 30, 90), np.ones((3, 3), np.uint8)), 255 - cv2.threshold(cv2.absdiff(lab[:, :, 2], np.full((h, w), 128, np.uint8)), 0, 255, cv2.THRESH_OTSU)[1]):
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
        for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            hull = cv2.convexHull(c)
            area = cv2.contourArea(hull)
            if area < .2 * w * h:
                continue
            for e in (.015, .025, .04, .06):
                q = cv2.approxPolyDP(hull, e * cv2.arcLength(hull, True), True)
                if len(q) == 4:
                    q = q[:, 0].astype(np.float32)
                    fit = area / max(1.0, cv2.contourArea(q))
                    edge = sum(bool(x < 3 or y < 3 or x > w - 4 or y > h - 4) for x, y in q)
                    if .93 < fit < 1.07 and edge < 3 and (best is None or area > best[0]):
                        best = (area, q)
                    break
    if best is None or best[0] > .985 * w * h:
        return im
    q = best[1] / k
    q = q[np.argsort(np.arctan2(q[:, 1] - q[:, 1].mean(), q[:, 0] - q[:, 0].mean()))]          # top left, top right, bottom right, bottom left
    W, H = (int(max(np.linalg.norm(q[i] - q[i + 1]), np.linalg.norm(q[(i + 2) % 4] - q[(i + 3) % 4]))) for i in (0, 1))
    if min(W, H) < 200 or not .2 < W / H < 5:
        return im
    return Image.fromarray(cv2.warpPerspective(a, cv2.getPerspectiveTransform(q, np.float32([[0, 0], [W, 0], [W, H], [0, H]])), (W, H), flags=cv2.INTER_AREA if max(W, H) > 2600 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE))


def rim(im: Image.Image) -> Image.Image:
    """A curled sheet leaves slivers of the table along its edges: thin, long, and touching the border."""
    import cv2
    a = np.array(im.convert("RGB"))
    m = cv2.morphologyEx((cv2.cvtColor(a, cv2.COLOR_RGB2GRAY) < 238).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    for turn in range(4):                       # each edge in its turn, as if it were the top one
        b, n = np.rot90(a, turn), np.rot90(m, turn)
        deep = int(.06 * n.shape[0])
        count, lab, st, _ = cv2.connectedComponentsWithStats(np.ascontiguousarray(n[:deep]))
        bad = [k for k in range(1, count) if st[k][1] == 0 and st[k][2] > .12 * n.shape[1] and (lab[deep - 1] == k).sum() < .1 * st[k][2]]       # at a corner it may go on along the next edge
        if bad:
            b[:deep][cv2.dilate(np.isin(lab, bad).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0] = 252
    return Image.fromarray(a)


def scan(im: Image.Image) -> Image.Image:
    """A photo of paper as a scanner would give it. Without the engine of the eyes the photo stays as it is."""
    try:
        import cv2  # noqa: F401
    except ImportError:
        return im
    im = paper(im)
    if eyes.ready():
        im, quads = upright(im)
        im = straight(im, quads)
        W, H = im.size
        x, y = int(.01 * W), int(.01 * H)       # the last trace of the table at the edges
        im = im.crop((x, y, W - x, H - y))
        keep = [p["box"] for p in eyes.parts(im) if p["kind"] in ("image", "chart") and p["sure"] > .5]
        return rim(even(im, keep)[0])
    return rim(even(im)[0])


def watermark(im: Image.Image, high: float, keep=()) -> tuple[Image.Image, np.ndarray, int] | None:
    """Large grey letters that run across a page, behind its text: (the page without them, their share in each point from 0 to 1, their grey), or nothing.
    They are told by their even grey, their thick strokes, and by standing in one slanting row. high: the height of a line of text. keep: photographs, which are left alone."""
    import cv2
    a = np.asarray(im.convert("RGB")).astype(np.int16)
    g = a.mean(2)
    H, W = g.shape
    paper = float(np.percentile(g, 85))
    if paper < 200:
        return None
    free = np.ones((H, W), bool)
    for b in keep:
        free[max(0, int(b[1]) - 4):int(b[3]) + 4, max(0, int(b[0]) - 4):int(b[2]) + 4] = False
    grey = (a.max(2) - a.min(2) < 26) & free
    n = np.bincount(g[grey].astype(np.int32).clip(0, 255), minlength=256).astype(float)
    n = np.convolve(n, np.ones(9), "same")
    lo, hi = 95, int(min(paper - 22, 232))
    if hi <= lo:
        return None
    v = lo + int(n[lo:hi].argmax())
    if n[v] < .006 * H * W:
        return None
    band = (grey & (np.abs(g - v) < 20)).astype(np.uint8)
    r = max(3, int(.13 * high) * 2 + 1)
    core = cv2.morphologyEx(band, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r, r)))       # only strokes thicker than those of the text
    k, lab, st, mid = cv2.connectedComponentsWithStats(cv2.morphologyEx(core, cv2.MORPH_CLOSE, np.ones((r, r), np.uint8)))
    big = [i for i in range(1, k) if max(st[i, 2], st[i, 3]) > 1.6 * high and st[i, 4] > .5 * high * high and max(st[i, 2], st[i, 3]) < .6 * max(H, W)]
    if len(big) < 4:
        return None
    c = mid[big] - mid[big].mean(0)
    size, turn = np.linalg.eigh(c.T @ c)
    slope = abs(np.degrees(np.arctan2(turn[1, 1], turn[0, 1]))) % 180
    if size[0] > .02 * size[1] or not (12 < slope < 78 or 102 < slope < 168) or np.ptp(c @ turn[:, 1]) < .3 * min(H, W):
        return None
    off, along = turn[:, 0], (mid - mid[big].mean(0)) @ turn[:, 1]
    reach = max(abs((np.array([[st[i, 0], st[i, 1]], [st[i, 0] + st[i, 2], st[i, 1]], [st[i, 0], st[i, 1] + st[i, 3]], [st[i, 0] + st[i, 2], st[i, 1] + st[i, 3]]]) - mid[big].mean(0)) @ off).min() for i in big) + 1.2 * high
    ends = along[big].min() - 3.5 * high, along[big].max() + 3.5 * high
    big = [i for i in range(1, k) if i in big or ends[0] < along[i] < ends[1] and abs((mid[i] - mid[big].mean(0)) @ off) < reach and st[i, 4] > .05 * high * high]      # words cut its letters apart: every piece in the row belongs to it
    zone = cv2.dilate(np.isin(lab, big).astype(np.uint8), np.ones((2 * r + 1, 2 * r + 1), np.uint8)) > 0
    share = np.where(zone & (g > v - 26), np.clip((paper - g) / max(1.0, paper - v), 0, 1), 0).astype(np.float32)
    soft = cv2.dilate((np.isin(lab, big) & (band > 0)).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0        # letters and their soft edge, not the thin grey rim of a black word beside them
    share[~soft | (a.max(2) - a.min(2) > 40)] = 0
    out = a.astype(np.float32)
    out += share[..., None] * (paper - v)
    return Image.fromarray(out.clip(0, 255).astype(np.uint8)), share, v
