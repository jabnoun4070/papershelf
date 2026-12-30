"""Who signed a letter, and as what: the name and the post that stand under a signature or inside a stamp.

A scan is hard to read there, because ink of another colour runs over the print. So the page is taken apart by its colours: once only the black print, once only the coloured ink, and each is read by itself. Several readings vote for the spelling of a name.
Only pages with such ink are looked at, and what was found is kept beside the document.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from . import contacts as C
from .contacts import AR, _flat

READ = 1                                        # raise it to have every signature read again
KINDS = ("Administrative", "Document", "Email", "Slides", "Unknown", "Exercises and exams")
FOR = re.compile(r"^\W*(?:p ?/|p\. ?o\b|pour (?:le|la|l.)|par (?:ordre|delegation)|on behalf|for the |عن |و?ب(?:اذن|تفويض)|و?باذن)")      # somebody else's post: the next line says the own one
SIGN = re.compile(r"^\W*(?:signature|visa|cachet|le signataire|ال?امضاء|الختم)\W*$")
NO = re.compile(r"\b(?:fait|tel|fax|e-?mail|site|www|adresse|page|date|visa)\b|@|\d{3}")
DAY = re.compile(r"(?<!\d)(?:(20\d\d)[/.-](\d{1,2})[/.-](\d{1,2})|(\d{1,2})[/.-](\d{1,2})[/.-](20\d\d))(?!\d)")


# ---------- the colours of a page ----------
def _split(im: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    a = im.astype(np.int16)
    return a.max(2) - a.min(2), a.mean(2)


def printed(im: np.ndarray) -> np.ndarray:
    """Only the black print: coloured ink goes, and so do the thin strokes of a black pen."""
    import cv2
    ch, lum = _split(im)
    ink = (ch > 28) & (lum < 245)
    dark = (lum < 150) & ~(ink & (lum > 85))
    n, l, s, _ = cv2.connectedComponentsWithStats(dark.astype(np.uint8), connectivity=8)
    deep = np.bincount(l[lum < 85], minlength=n)
    k = im.shape[1] / 2480                      # the sizes below are meant for 300 dots an inch
    w, h, a = s[:, 2], s[:, 3], s[:, 4]
    keep = (a >= 6 * k * k) & (deep >= .25 * a) & ~((np.maximum(w, h) > 60 * k) & (a < .07 * w * h)) & ~((w > 120 * k) & (h < 14 * k))
    keep[0] = False
    near = cv2.dilate(keep[l].astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    return np.where(near, lum, 255).clip(0, 255).astype(np.uint8)


def inked(im: np.ndarray, power=6.0, off=14) -> np.ndarray:
    """Only the coloured ink, as if it were black."""
    ch, _ = _split(im)
    return np.clip(255 - (ch - off) * power, 0, 255).astype(np.uint8)


def zones(im: np.ndarray) -> list[tuple]:
    """Where a coloured signature or a stamp stands: [x0, y0, x1, y1] as parts of the page. Areas of colour, such as photos and tables, are none."""
    import cv2
    ch, lum = _split(im)
    H, W = lum.shape
    m = cv2.morphologyEx(((ch > 40) & (lum < 225)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    if not 0 < m.mean() < .12:
        return []
    k = max(3, round(W / 95))
    n, _, s, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((k, k), np.uint8)))
    out = []
    for x, y, w, h, _ in s[1:]:
        if w > .07 * W and h > .018 * H and y + h / 2 > .2 * H and w < 12 * h and not (w > .4 * W and h < .06 * H) and m[y:y + h, x:x + w].mean() < .32:      # a coloured line at the foot is no signature
            out.append((x / W, y / H, (x + w) / W, (y + h) / H))
    return sorted(out, key=lambda z: -z[3])[:6]


# ---------- the lines, and what they say together ----------
def _seen(im: np.ndarray) -> list:
    """[text, how sure, x, y, height, width] of the lines of a picture, also when they lean."""
    from PIL import Image

    from . import eyes
    p = Image.fromarray(im).convert("RGB")
    q = eyes.find(p)
    crops = [eyes.take(p, x) for x in q]
    latin = eyes.words(crops) if crops else []
    arabic = eyes.arabic(crops) if crops and eyes.arabic_there() else [("", 0.0)] * len(crops)
    out = []
    for x, l, (a, s) in zip(q, latin, arabic):
        t, sure = (a, s) if len(AR.findall(a)) > 2 and (s > l["sure"] - .1 or len(l["text"]) < 3) else (l["text"], l["sure"])
        if t is a and re.search(r"\d{4}", l["text"]):
            t += " " + " ".join(re.findall(r"[\d/.\-–]{4,}", l["text"]))
        h, w = float(np.linalg.norm(x[0] - x[3])), float(np.linalg.norm(x[0] - x[1]))
        if sure > .6 and h > 4 and h < 1.5 * w:
            out.append([" ".join(t.split()), sure, float(x[:, 0].mean()), float(x[:, 1].mean()), h, w])
    return out


def _older(lines: list, png: np.ndarray, dpi: int) -> list:
    """The words of Tesseract, joined to lines: without the eyes, and as one more voice for Arabic names."""
    import tempfile

    from PIL import Image

    from . import ocr
    if not ocr.program():
        return lines
    out = list(lines)
    with tempfile.TemporaryDirectory() as tmp:
        Image.fromarray(png).save(f"{tmp}/a.png")
        try:
            ocr._run(f"{tmp}/a.png", f"{tmp}/a", "ara", dpi, "11")
        except (RuntimeError, OSError):
            return lines
        rows: list = []
        for x0, y0, x1, y1, t, sure, *_ in ocr._words(f"{tmp}/a.tsv"):
            if not AR.search(t):
                continue
            r = next((r for r in rows if abs((r[1] + r[3]) - (y0 + y1)) < .9 * (r[3] - r[1])), None)
            if r:
                r[0], r[1], r[2], r[3] = min(r[0], x0), min(r[1], y0), max(r[2], x1), max(r[3], y1)
                r[4].append((x1, t, sure))
            else:
                rows.append([x0, y0, x1, y1, [(x1, t, sure)]])
        for x0, y0, x1, y1, w in rows:
            w.sort(key=lambda v: -v[0])
            out.append([" ".join(v[1] for v in w), min(.9, sum(v[2] for v in w) / len(w) / 100), (x0 + x1) / 2, (y0 + y1) / 2, y1 - y0, x1 - x0])
    return out


def _post(t: str) -> dict:
    f = _flat(t)
    if len(t) > 90 or FOR.search(f) or SIGN.match(f) or NO.search(f):
        return {}
    k = C._cut(t)
    return k if k.get("post") and len(k["post"]) < 70 and C.POST.search(_flat(k["post"])) and C.POST.search(f).start() < 14 else {}


def pairs(lines: list) -> list[dict]:
    """A name, and the post that stands near it in the same block. What is written between them says where."""
    out = []
    for n, (t, sure, x, y, h, w) in enumerate(lines):
        t = re.sub(r"^(?=ل[أا]ستاذ)", "ا", t)      # the first letter is thin and gets lost
        who = C.named(re.sub(r"(?<=\w)\s*:\s*(?=[A-ZÀ-Þ])", " ", t)) if not NO.search(_flat(t)) else None
        if not who or len(who[0]) < 6 or _post(who[0]):
            continue
        near = sorted((l for m, l in enumerate(lines) if m != n and abs(l[2] - x) < .75 * max(w, l[5]) and abs(l[3] - y) < 7 * max(h, l[4] * .8)), key=lambda l: abs(l[3] - y))
        got, last = {}, y
        up = [l for l in near if l[3] < y]
        for l in up:                            # from the name upwards, until a gap or another name
            if last - l[3] > 3.4 * max(h, l[4]) or C.named(l[0]) and not C._cut(l[0]):
                break
            last, k = l[3], _post(l[0]) or ({x_: v for x_, v in C._cut(l[0]).items() if x_ != "post"} if not NO.search(_flat(l[0])) else {})
            for a, v in k.items():
                got.setdefault(a, v)
            if FOR.search(_flat(l[0])) and not got.get("post"):
                got = {}
                break                           # signed for somebody, without a word on who signs
        if not got.get("post"):
            low = next((k for l in near if y < l[3] < y + 2.6 * max(h, l[4]) and (k := _post(l[0]))), {})
            got = {**got, **low}
        if got.get("post") or who[1]:
            out.append({"name": who[0], "title": who[1], "sure": sure, **{k: got[k] for k in ("post", "unit", "org") if got.get(k)}})
    return out


def _ear(name: str) -> frozenset:
    from .agenda import sound
    return frozenset(s.replace("g", "k") for w in C._key(name) if (s := sound(w)))


def vote(found: list[dict]) -> list[dict]:
    """Several readings of the same signature: the spelling that most of them agree on."""
    groups: list = []
    for r in found:
        g = next((g for g in groups if _flat(g[0].get("post", "")) == _flat(r.get("post", "")) and (len(_ear(g[0]["name"]) & _ear(r["name"])) > 0 or C.alike(g[0]["name"], r["name"]))), None)
        g.append(r) if g else groups.append([r])
    out = []
    for g in groups:
        score: dict = {}
        for r in g:
            score[r["name"]] = score.get(r["name"], 0) + r["sure"] ** 2
        best = max(score, key=lambda n: (score[n], len(n)))
        if len(g) == 1 and g[0]["sure"] < .8:
            continue
        r = {"name": best}
        for k in ("title", "post", "unit", "org"):
            v = [x[k] for x in g if x.get(k)]
            if v:
                r[k] = max(set(v), key=lambda s: (v.count(s), len(s)))
        out.append(r)
    return out


# ---------- one document ----------
def _pages(out, m: dict):
    """(number of pages, a function that gives a page at a density)."""
    from . import studio
    from .library import paper_file
    f = paper_file(Path(out), m["id"])
    if f and "picture" not in (m.get("what") or "").lower():
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(f))
        return len(doc), lambda n, dpi: np.asarray(doc[n - 1].render(scale=min(dpi / 72, 4200 / max(doc[n - 1].get_size()))).to_pil().convert("RGB")), doc.close
    own = studio.picture(out, m["id"], 1).convert("RGB")

    def photo(_, dpi):
        w = round(dpi * 8.27)
        return np.asarray(own.resize((w, round(own.height * w / own.width)))) if own.width > w else np.asarray(own)
    return 1, photo, lambda: None


def page(im_at, n: int) -> tuple[list, str, str]:
    """(who signed this page, the house of its head, the day)."""
    from . import eyes
    small = im_at(n, 90)
    z = zones(small)
    if not z:
        return [], "", ""
    found, days, black = [], [], 0
    for dpi in (200, 300):
        im = im_at(n, dpi)
        H, W = im.shape[:2]
        for y0, y1 in _bands(z):
            c = im[int(max(0, y0 - .06) * H):int(min(1, y1 + .035) * H)]
            for n_, way in enumerate(("print", "ink", "ink")):
                if n_ == 2 and not any(AR.search(r["name"]) and r["ink"] for r in found):
                    continue                    # one more look at handwriting in Arabic only
                g = printed(c) if n_ == 0 else inked(c) if n_ == 1 else inked(c, 3.2, 18)
                l = _seen(g) if eyes.ready() else []
                if way == "print" and (not l or any(AR.search(t[0]) for t in l)):
                    more = _older([], g, dpi)
                    found += [{**r, "ink": 0} for r in pairs(more)]
                    l = l or more
                found += [{**r, "ink": int(way == "ink")} for r in pairs(l)]
                days += [t[0] for t in l if way == "print"]
        if dpi == 200 and not found:
            break
    if not found:
        return [], "", ""
    got = []
    for ink in (0, 1):
        for r in vote([r for r in found if r["ink"] == ink]):
            r["ink"] = ink
            if not any(C.alike(r["name"], g["name"]) == 2 or _ear(r["name"]) == _ear(g["name"]) for g in got if g.get("post") or not r.get("post")):
                got = [g for g in got if not (C.alike(r["name"], g["name"]) == 2 and not g.get("post"))] + [r]
    return got, _house(im_at, n), _day(days)


def _house(im_at, n: int) -> str:
    """The institute whose letter this is, from the head of the page."""
    from . import eyes
    orgs: dict = {}
    for dpi in (200, 300):
        im = im_at(n, dpi)
        top = im[:int(.17 * im.shape[0])]
        for t, sure, *_ in _seen(top) if eyes.ready() else _older([], printed(top), dpi):
            k = C._cut(t)
            if k.get("org") and not k.get("post") and sure > .75:
                orgs[k["org"]] = max(orgs.get(k["org"], 0), sure)
    return C.place(sorted(orgs, key=lambda o: (bool(AR.search(o)), -orgs[o])))


def _day(lines: list) -> str:
    """“Fait à Monastir, le 25/04/2025”, “المنستير في 2026/10/08”: a day that stands alone belongs to something else."""
    import datetime as dt
    for t in lines:
        q = DAY.search(t)
        if q and re.search(r"\b(?:le|on|fait|signed)\b|(?<!\w)في(?!\w)", _flat(t)):
            try:
                d = dt.date(int(q[1] or q[6]), int(q[2] or q[5]), int(q[3] or q[4]))
            except ValueError:
                continue
            if d <= dt.date.today() + dt.timedelta(1):
                return d.isoformat()
    return ""


def _bands(z: list) -> list:
    """The strips of the page to look at, over its whole width: light ink reaches farther than what was seen of it."""
    out: list = []
    for _, y0, _, y1 in sorted(z, key=lambda b: b[1]):
        if out and y0 < out[-1][1] + .05:
            out[-1][1] = max(out[-1][1], y1)
        else:
            out.append([y0, y1])
    return out[-3:]


def read(out, m: dict) -> list[dict]:
    """[{name, title, post, unit, org, p, day}] of one document. It is kept, because looking takes some seconds."""
    from .library import read_json, write_json
    if m.get("private") or m.get("kind") not in KINDS and "picture" not in (m.get("what") or "").lower():
        return []
    kept = Path(out) / "papers" / m["id"] / "signed.json"
    if (old := read_json(kept, None)) and old.get("v") == READ:
        return old["l"]
    got: list = []
    try:
        n, at, shut = _pages(out, m)
    except (OSError, ValueError, RuntimeError):
        return []
    try:
        seen = 0
        for p in sorted({*range(1, min(n, 3) + 1), *range(max(1, n - 1), n + 1)}):
            rows, house, day = page(at, p)
            seen = seen + 1 if rows and got and all(any(C.alike(r["name"], g["name"]) == 2 for g in got) for r in rows) else seen
            if seen:                            # the same letter for many people: one signature says it all
                break
            for r in rows:
                r = {k: v for k, v in r.items() if k != "ink"} | ({"org": house} if house and not r.get("org") and not r["ink"] else {}) | ({"day": day} if day else {}) | {"p": p}
                if r.get("org") and house and len(_flat(r["org"]).split()) == 1:      # “president of the university”: the head says of which one
                    r["org"] = house
                if not any(C.alike(r["name"], g["name"]) == 2 or _ear(r["name"]) == _ear(g["name"]) for g in got):
                    got.append(r)
    finally:
        shut()
    if kept.parent.is_dir():
        write_json(kept, {"v": READ, "l": got})
    return got
