"""Is this photo worth a rebuild? A look of a second, before a minute of work: how large the letters are, how sharp, how much of the ink is print, and what else lies on the page."""
from __future__ import annotations

import numpy as np
from PIL import Image


def look(im: Image.Image) -> dict:
    """The look, and then a trial: some lines of the page are read at once. What counts is whether they could be read, and not what a photo should be like."""
    from . import eyes, flat
    p = flat.calm(flat.fair(im.convert("RGB")))
    r = _look(p)
    if not eyes.ready():
        return r
    if flat.night(p) and flat.light_letters(p, eyes.find(p, 1280)):
        p, r["dark"] = flat.day(p), True
        r = {**_look(p), "dark": True}
    p, q = flat.upright(p)
    even = flat.rolled(p)
    if even is not p:
        p, q = even, eyes.find(even, 1600)
    if not q:
        return {**r, "level": "poor", "say": ["I see no letters on this picture."], "lines": 0, "read": 0.0}
    long = sorted(q, key=lambda x: -np.linalg.norm(x[1] - x[0]))
    some = long[:: max(1, len(long) // 10)][:10]
    best = flat.best([eyes.take(p, x) for x in some])
    n = [max(1, len(t)) for t, _ in best]
    read = float(np.average([s for _, s in best], weights=n))
    why = [s for s in r["say"] if s.startswith(("The letters", "The photo"))]      # what a photo lacks is only told when it did harm
    more = [s for s in r["say"] if s.startswith(("There are", "Most of", "Nearly"))]
    few = len(q) < 3 or sum(len(t) for t, s in best if s > .7) < 25
    k = max(1.0, 2200 / max(p.size))            # the parts are looked for in the size in which the page is rebuilt
    parts = eyes.parts(p.resize((round(p.width * k), round(p.height * k)), Image.LANCZOS) if k > 1 else p)
    lies = lambda some: sum(any(b["box"][0] / k < x[:, 0].mean() < b["box"][2] / k and b["box"][1] / k < x[:, 1].mean() < b["box"][3] / k for b in some) for x in q) / len(q)
    inside = lies([b for b in parts if b["kind"] in ("image", "chart") and b["sure"] > (.4 if b["kind"] == "image" else .5)])
    written = lies([b for b in parts if b["kind"] not in ("image", "chart", "header_image", "footer_image", "seal") and b["sure"] > .3])
    if inside > .85 or written < .15 and len(q) > 4:           # words that stand nowhere in a text are labels of a drawing
        level, say = "poor", ["The words on it belong to a picture or a chart, and a picture stays as it is. Use it as it is, or draw it again in FlowCraft."]
    elif read < .62 or few and read < .8 or sum(len(t) for t, s in best if s > .7) < 12:
        level, say = "poor", why or ["There are only a few printed words on it. The rest stays a picture."] if few and read > .8 else why or ["I tried some lines, and could hardly read them. A rebuild is for pages with printed text."]
    elif read < .86 or r.get("sharp", 1) < .1:
        level, say = "fair", [*(why or ["I tried some lines, and not every word was clear. Compare the page with the photo afterwards."]), *more]
    elif few or more:
        level, say = "fair", more or ["There are only a few printed words on it. The rest stays a picture."]
    else:
        level, say = "good", ["I tried some lines, and could read them well."]
    if r.get("dark") and level != "poor":
        say.append("It has light letters on a dark ground. It is written again in dark letters on white.")
    return {**r, "level": level, "say": say, "lines": len(q), "read": round(read, 2)}


def _look(im: Image.Image) -> dict:
    """{level: "good", "fair" or "poor", say: [sentences], high: the height of a letter in dots}."""
    import cv2
    k = min(1.0, 2600 / max(im.size))
    im = im.convert("RGB").resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS) if k < 1 else im.convert("RGB")
    a = np.asarray(im)
    g = a.astype(np.float32).mean(2)
    H, W = g.shape
    r = max(15, min(H, W) // 24) | 1
    ground = cv2.medianBlur(cv2.dilate(cv2.resize(g, (max(8, W // 4), max(8, H // 4)), interpolation=cv2.INTER_AREA), np.ones((max(3, r // 6),) * 2)).astype(np.uint8), max(3, r // 4) | 1)
    ground = cv2.resize(ground, (W, H), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    dark = np.clip((ground - g) / np.maximum(40, ground), 0, 1)
    if (ground < 70).mean() > .6:               # light letters on a dark screen
        dark = np.clip((g - cv2.medianBlur(g.astype(np.uint8), 31)) / 160, 0, 1).astype(np.float32)
    m = (dark > .28).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return {"level": "poor", "say": ["I see no letters on this picture."], "high": 0}
    h, w, ar = st[1:, 3], st[1:, 2], st[1:, 4]
    ok = (h > 4) & (w > 2) & (h < H / 8) & (w < W / 4) & (ar > 8) & (ar < .85 * w * h)
    sizes = h[ok]
    if ok.sum() < 25:
        return {"level": "poor", "say": ["I see hardly any letters on this picture. A rebuild is for pages with printed text."], "high": 0}
    # the height that most letters share
    hist = np.convolve(np.bincount(sizes, weights=np.minimum(ar[ok], sizes ** 2), minlength=200)[:200], np.ones(5), "same")
    high = int(np.argmax(hist[5:]) + 5)
    # how quickly the ink begins at the edge of a letter, against how dark it is
    grad = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)) / 8
    letters = np.isin(lab, 1 + np.flatnonzero(ok & (h > .5 * high) & (h < 2.2 * high)))
    edge = cv2.dilate(letters.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    step = float(np.percentile((ground - g)[letters], 80)) if letters.any() else 1.0
    sharp = float(np.percentile(grad[edge], 92)) / max(12.0, abs(step)) if edge.any() else 0.0
    # what a pen or a stamp has left: ink in colour, or strokes much higher than the print
    far, top = a.astype(np.int16).max(2) - a.astype(np.int16).min(2), a.max(2)
    coloured = (far > 40) & (far > .28 * top) & (m > 0)
    tall = np.isin(lab, 1 + np.flatnonzero((h > 2.6 * high) & (w > 1.2 * high) & (ar < .3 * w * h) & ~((w > 12 * high) & (ar < .08 * w * h))))
    ink = max(1, int(m.sum()))
    flat = float((np.abs(g - float(np.bincount(g.astype(np.uint8).ravel(), minlength=256).argmax())) < 1.5).mean()) > .4      # made by a program, or a picture of a screen: its colours are no pen
    hand = 0.0 if flat else float((coloured | tall).sum()) / ink
    # a photograph on the page is dark over a wide area
    pics = float((cv2.morphologyEx((g < .62 * ground).astype(np.uint8), cv2.MORPH_OPEN, np.ones((max(3, 2 * high),) * 2, np.uint8)) > 0).mean())
    level, say = 0, []

    def add(n, t):
        nonlocal level
        level = max(level, n)
        say.append(t)
    if high < 8:
        add(2, f"The letters are only {high} dots high. From about 20 dots on they are read well: take the photo from nearer, or send the file itself instead of a copy from a chat.")
    elif high < (10 if flat else 13):
        add(1, f"The letters are small, {high} dots high. Some will be read wrong.")
    if sharp < .1:
        add(2, "The photo is blurred. Hold the phone still, touch the page on the screen so that it gets sharp, and take it again.")
    elif sharp < .17:
        add(1, "The photo is a little soft. Fine letters may be read wrong.")
    if hand > .75:
        add(2, "Nearly everything here is handwriting, stamps or a photograph. That is never set in letters: it stays a picture.")
    elif hand > .1:
        add(1, "There are signatures, stamps, notes or logos on it. They stay as they are, and the printed words around them are set in letters.")
    if pics > .35:
        add(1, "Most of it is a picture. The picture is kept, and only the words beside it are set in letters.")
    if not say:
        say = ["Clear printed letters: this one suits well."]
    return {"level": ("good", "fair", "poor")[level], "say": say, "high": high, "sharp": round(sharp, 3), "hand": round(hand, 2), "screen": flat, "pics": round(pics, 2)}
