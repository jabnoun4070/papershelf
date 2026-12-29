"""What cannot be set in letters again stays as it looks. The reader of photographs knows no Arabic: it left words out, made Latin ones of signatures and mixed up the rows of tables.
So an Arabic line, or a table with Arabic in it, is kept as a clean picture; and when most of a page is Arabic, the whole page is kept in such pieces, each in its place.
What the reader for Arabic made of a piece goes with it: it can be searched and copied, and the reader of the page can have it set in letters. It never takes the place of the picture by itself, because one letter in sixty is wrong."""
from __future__ import annotations

import base64
import io
import re
import tempfile

import numpy as np
from PIL import Image

LETTERS = re.compile(r"[\u0620-\u064a]{2,}")


def _box(q) -> list[float]:
    return [float(q[:, 0].min()), float(q[:, 1].min()), float(q[:, 0].max()), float(q[:, 1].max())]


def arabic(page: Image.Image, found: list, heard: list | None = None, plain: Image.Image | None = None) -> tuple[list, bool]:
    """(boxes of the lines in Arabic letters, is it an Arabic page?). found: [(corners of a line, how it was read)]. heard: gets every word with its place, also numbers and Latin ones.
    plain: the same page before it was made light; pale letters are read better there."""
    from . import ocr
    if not found:
        return [], False
    weak = [n for n, (_, w) in enumerate(found) if w["sure"] < .86]
    if len(weak) < 2 or len(weak) < .04 * len(found):
        return [], False
    if not ocr.program():                       # nobody here can tell the script: a page that is mostly unreadable is not guessed
        bad = [n for n in weak if found[n][1]["sure"] < .7]
        return ([_box(found[n][0]) for n in bad], True) if len(bad) > .4 * len(found) else ([], False)
    with tempfile.TemporaryDirectory(prefix="papershelf-script-") as t:
        page.convert("RGB").save(f"{t}/p.png", dpi=(200, 200))
        try:
            script = ocr._orientation(f"{t}/p.png")[1]
            latin = "fra" if heard is not None and "fra" in ocr.languages() else ""
            read = lambda im: ocr._arabic(im.convert("RGB"), t, 200, latin)[0]
            good = lambda l: sum(w[5] > 80 and bool(LETTERS.search(w[4])) for w in l)
            all_ = read(page)
            if plain is not None and plain.size == page.size and script == "Arabic":
                all_ = max(all_, read(plain), key=good)
            words = [w for w in all_ if LETTERS.search(w[4]) and w[5] > 55]
        except (OSError, RuntimeError, ValueError):
            return [], False
    if len(words) < 2 or script != "Arabic" and sum(w[5] > 75 and len(LETTERS.search(w[4])[0]) > 2 for w in words) < 2:
        return [], False
    if heard is not None:
        heard += all_
    out = []
    for n, (q, w) in enumerate(found):
        b = _box(q)
        on = sum(max(0, min(b[2], v[2]) - max(b[0], v[0])) for v in words if b[1] < (v[1] + v[3]) / 2 < b[3])
        if on > .3 * (b[2] - b[0]) and (w["sure"] < .93 or script == "Arabic") or script == "Arabic" and w["sure"] < .7:
            out.append(b)
    return out, script == "Arabic" and len(out) > .25 * len(found) or len(out) > .5 * len(found)


MONTHS = "جانفي فيفري مارس أفريل ماي جوان جويلية أوت سبتمبر أكتوبر نوفمبر ديسمبر يناير فبراير أبريل مايو يونيو يوليو أغسطس".split()
SLIPS = {"قي": "في", "قى": "في", "عل": "على", "الي": "إلى", "الى": "إلى"}       # what the reader makes of the commonest words, and is no word itself


def _month(w: str) -> str:
    """A month with one letter read wrong: no other word looks like it."""
    if w in MONTHS or len(w) < 5:
        return w
    near = [m for m in MONTHS if len(m) == len(w) and sum(a != b for a, b in zip(m, w)) == 1]
    return near[0] if len(near) == 1 else w


def _number(t: str) -> bool:
    """Can this be a number that somebody printed? A date has a month and a day; rows of noughts are the edge of a table."""
    if re.search(r"(\d)\1{3}|\d{9}", t) or re.fullmatch(r"\W*0\d*\W*", t):
        return False
    return all(1 <= int(m) <= 12 and 1 <= int(d) <= 31 for m, d in re.findall(r"\d{4}/(\d\d?)/(\d\d?)", t))


def told(words: list, box, strange=lambda t: set()) -> list[dict]:
    """The lines that were read inside a piece: [{t, b: [x, y, w, h] as parts of the piece, weak: [[word, x, w]]}]. A line that was mostly guessed is left out.
    strange: the words of a text that no dictionary knows."""
    x0, y0, x1, y1 = box
    W, H = max(1.0, x1 - x0), max(1.0, y1 - y0)
    own = sorted((w for w in words if x0 - 3 < (w[0] + w[2]) / 2 < x1 + 3 and y0 - 3 < (w[1] + w[3]) / 2 < y1 + 3 and str(w[4]).strip()), key=lambda w: (w[1] + w[3]) / 2)
    rows: list[list] = []
    for w in own:                               # words of one height are one line
        mid = (w[1] + w[3]) / 2
        if rows and min(v[1] for v in rows[-1][-3:]) < mid < max(v[3] for v in rows[-1][-3:]) and abs(mid - float(np.median([(v[1] + v[3]) / 2 for v in rows[-1]]))) < .6 * float(np.median([v[3] - v[1] for v in rows[-1]])):
            rows[-1].append(w)
        else:
            rows.append([w])
    out = []
    for r in rows:
        r.sort(key=lambda w: -w[2])             # from right to left, as it is read
        high = float(np.median([w[3] - w[1] for w in r]))
        parts = [[r[0]]]
        for a, b in zip(r, r[1:]):              # a wide gap: another column
            parts.append([b]) if a[0] - b[2] > 2.2 * high else parts[-1].append(b)
        for p in parts:
            letters = [w for w in p if LETTERS.search(w[4])]
            if not letters and not any(re.search(r"\d", w[4]) for w in p) or float(np.median([w[5] for w in p])) < 60 or sum(w[5] < 40 for w in p) > .34 * len(p):
                continue
            if any(re.search(r"\d", w[4]) and (w[5] < 70 or not _number(w[4])) for w in p) or not letters and min(w[5] for w in p) < 80:
                continue                        # a wrong date is worse than a picture of the right one
            line, latin = [], []
            for w in p:                         # Latin words inside an Arabic line go from left to right
                if re.search(r"[A-Za-zÀ-ÿ]", w[4]) and not LETTERS.search(w[4]):
                    latin.insert(0, w)
                    continue
                line += latin + [w]
                latin = []
            line += latin
            said = []
            for w in line:
                m = re.fullmatch(r"([^\w]*)(.*?)([^\w]*)", w[4], re.S)
                said.append(m[1] + _month(SLIPS.get(m[2], m[2])) + m[3])
            odd = strange(" ".join(said))
            weak = [[t, round((w[0] - x0) / W, 4), round((w[2] - w[0]) / W, 4)] for t, w in zip(said, line) if re.search(r"\d", t) and w[5] < 92 or LETTERS.search(t) and (w[5] < 80 or re.sub(r"[^\w\u064b-\u0652]", "", t) in odd)]
            a, b, c, d = min(w[0] for w in p), min(w[1] for w in p), max(w[2] for w in p), max(w[3] for w in p)
            out.append({"t": " ".join(said), "b": [round((a - x0) / W, 4), round((b - y0) / H, 4), round((c - a) / W, 4), round((d - b) / H, 4)], **({"weak": weak} if weak else {})})
    return out


def dictionary():
    """The words that the Arabic dictionary does not know, when it was fetched; nothing without it."""
    from . import pen

    def odd(t):
        try:
            return {t[e["a"]:e["b"]] for e in pen.arabic(t)} if pen.here("ar") else set()
        except (OSError, RuntimeError, ValueError, KeyError):
            return set()
    return odd


def white(cut: Image.Image) -> str:
    """The piece on white paper: only the last trace of the ground goes."""
    a = np.asarray(cut.convert("RGB")).astype(np.float32)
    b = io.BytesIO()
    Image.fromarray(np.clip(a * 255 / 247, 0, 255).astype(np.uint8)).save(b, "JPEG", quality=92, subsampling=0)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def blocks(I: np.ndarray, high: float) -> list[list[int]]:
    """Everything with ink on it, in pieces that stand apart. Only dust is left out."""
    import cv2
    m = (I > 26).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    dust = np.flatnonzero((st[:, 4] < max(5, .012 * high * high)) & (np.maximum(st[:, 2], st[:, 3]) < .2 * high))
    m[np.isin(lab, dust)] = 0
    st = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((max(3, int(.8 * high)), max(3, int(2 * high))), np.uint8)))[2][1:]
    H, W = I.shape
    out = []
    for x, y, w, h, _ in st:
        z = m[y:y + h, x:x + w]
        r, c = np.flatnonzero(z.any(1)), np.flatnonzero(z.any(0))
        if len(r) and len(c):
            out.append([max(0, x + int(c[0]) - 3), max(0, y + int(r[0]) - 3), min(W, x + int(c[-1]) + 4), min(H, y + int(r[-1]) + 4)])
    done = False
    while not done:                             # pieces that lie over each other are one
        done = True
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                a, b = out[i], out[j]
                if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                    out[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del out[j]
                    done = False
                    break
            if not done:
                break
    return sorted(out, key=lambda b: (b[1], b[0]))


def _say(lines: list) -> dict:
    return {"say": lines} if lines else {}


def whole(seen: dict) -> dict:
    """The model of a page that is kept as it looks."""
    I, page = seen["I"], seen["page"]
    high = float(np.median([b[3] - b[1] for b in seen["arabic"]] or [40]))
    got = blocks(I, high)
    if not got:
        raise ValueError("No printed text was found on this picture.")
    X0, Y0, X1, Y1 = min(b[0] for b in got), min(b[1] for b in got), max(b[2] for b in got), max(b[3] for b in got)
    m = .05 * (X1 - X0)
    X0, Y0, X1, Y1 = X0 - m, Y0 - m, X1 + m, Y1 + m
    k = (842.0 if X1 - X0 > 1.15 * (Y1 - Y0) else 595.0) / (X1 - X0)
    odd = dictionary()
    items = [{"type": "image", **_say(told(seen.get("heard") or [], b, odd)), "x": round((b[0] - X0) * k, 2), "y": round((b[1] - Y0) * k, 2), "w": round((b[2] - b[0]) * k, 2), "h": round((b[3] - b[1]) * k, 2), "src": white(page.crop(b)), "kept": 1, "id": n + 1} for n, b in enumerate(got)]
    return {"w": round((X1 - X0) * k, 1), "h": round((Y1 - Y0) * k, 1), "items": items, "fonts": [], "checks": [], "page": 1, "kept": "arabic", "view": [int(v) for v in (X0, Y0, X1, Y1)]}


def lost(found: list, items: list, P, inside) -> list[list[float]]:
    """Lines that were seen on the page and stand nowhere in the model. inside: the part of the page that is shown."""
    drawn = []
    for i in items:
        if i["type"] == "text":
            drawn += [[ln["x"], ln["y"] - .9 * i["size"], ln["x"] + max(ln["w"], .5 * i["size"]), ln["y"] + .35 * i["size"]] for ln in i["lines"] if ln["runs"]]
        elif i["type"] == "image":
            drawn.append([i["x"], i["y"], i["x"] + i["w"], i["y"] + i["h"]])
        elif i["type"] == "path" and i.get("box"):
            drawn.append(i["box"])
    out = []
    for q, w in found:
        b = _box(q)
        if len(re.findall(r"[^\W_]", w["text"])) < 3 or b[3] - b[1] > .9 * (b[2] - b[0]) or not (inside[0] < b[0] and b[2] < inside[2] and inside[1] < b[1] and b[3] < inside[3]):
            continue
        x0, y0, x1, y1 = *P(b[0], b[1]), *P(b[2], b[3])
        on = np.zeros(40, bool)                 # how much of its length has something drawn on it
        for d in drawn:
            if min(y1, d[3]) - max(y0, d[1]) > .35 * min(y1 - y0, d[3] - d[1]):
                on[max(0, int((d[0] - x0) / (x1 - x0) * 40)):max(0, int(np.ceil((d[2] - x0) / (x1 - x0) * 40)))] = True
        if on.mean() < .4:
            out.append(b)
    return out


def diagram(model: dict) -> bool:
    """Boxes with a few words each and lines between them: a drawing, not a page. It is changed in FlowCraft, where an arrow knows its boxes."""
    items = model["items"]
    boxes = [i for i in items if i["type"] == "rect"]
    rows = [(ln["x"] + ln["w"] / 2, ln["y"] - .3 * i["size"]) for i in items if i["type"] == "text" for ln in i["lines"] if ln["runs"]]
    if len(boxes) < 4 or len(rows) < 4 or any(i["type"] == "table" for i in items):
        return False
    inside: dict = {}
    for x, y in rows:
        own = min((b for b in boxes if b["x"] < x < b["x"] + b["w"] and b["y"] < y < b["y"] + b["h"]), key=lambda b: b["w"] * b["h"], default=None)
        if own is not None:
            inside.setdefault(id(own), []).append(y)
    few = [v for v in inside.values() if len(v) <= 5]
    ties = sum(i["type"] in ("line", "path") and i.get("layer") != "notes" for i in items)
    return len(few) >= 4 and sum(map(len, few)) >= (.32 if len(few) > 5 else .5) * len(rows) and ties >= 2


def drawing(im: Image.Image) -> dict:
    """The model of a diagram: one clean picture."""
    im = im.convert("RGB")
    k = min(1.0, 2400 / max(im.size))
    big = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS) if k < 1 else im
    b = io.BytesIO()
    big.save(b, "PNG", optimize=True)
    wide = im.width > 1.15 * im.height
    w = 842.0 if wide else 595.0
    m = .04 * w
    h = (w - 2 * m) * im.height / im.width
    return {"w": w, "h": round(h + 2 * m, 1), "items": [{"type": "image", "x": round(m, 2), "y": round(m, 2), "w": round(w - 2 * m, 2), "h": round(h, 2), "src": "data:image/png;base64," + base64.b64encode(b.getvalue()).decode(), "kept": 1, "id": 1}],
            "fonts": [], "checks": [], "page": 1, "kept": "diagram"}
