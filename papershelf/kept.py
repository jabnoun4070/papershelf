"""What cannot be set in letters again stays as it looks. The reader of photographs knows no Arabic: it left words out, made Latin ones of signatures and mixed up the rows of tables.
So an Arabic line, or a table with Arabic in it, is kept as a clean picture; and when most of a page is Arabic, the whole page is kept in such pieces, each in its place.
What the reader for Arabic made of a piece goes with it: it can be searched and copied, and the reader of the page can have it set in letters. It never takes the place of the picture by itself, because one letter in sixty is wrong."""
from __future__ import annotations

import base64
import difflib
import io
import re
import tempfile
import unicodedata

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
            reads = [all_]
            if plain is not None and plain.size == page.size and script == "Arabic":
                reads.append(read(plain))
                all_ = max(reads, key=good)
            words = [w for w in all_ if LETTERS.search(w[4]) and w[5] > 55]
        except (OSError, RuntimeError, ValueError):
            return [], False
    if len(words) < 2 or script != "Arabic" and sum(w[5] > 75 and len(LETTERS.search(w[4])[0]) > 2 for w in words) < 2:
        return [], False
    out = []
    for n, (q, w) in enumerate(found):
        b = _box(q)
        on = sum(max(0, min(b[2], v[2]) - max(b[0], v[0])) for v in words if b[1] < (v[1] + v[3]) / 2 < b[3])
        if on > .3 * (b[2] - b[0]) and (w["sure"] < .93 or script == "Arabic") or script == "Arabic" and w["sure"] < .7:
            out.append(b)
    if heard is not None:
        from . import eyes
        more = []
        if out and eyes.arabic_there():         # read once more, word by word, with the reader that also knows the formulas between the words
            im = plain if plain is not None and plain.size == page.size else page
            more = mixed(im, [(q, None) for q in eyes.find(im)] if script == "Arabic" else [f for f in found if _box(f[0]) in out])
            _numbers(more, all_)
            for w in more:
                if LETTERS.search(w[4]) if len(w) < 10 else re.search(r"\d", w[4]):
                    _vote(w, [v for v in (words if len(w) < 10 else all_) if min(w[2], v[2]) - max(w[0], v[0]) > .6 * max(w[2] - w[0], v[2] - v[0]) and v[1] < (w[1] + w[3]) / 2 < v[3]])
            _printed_lines(more, reads)
        heard += more or all_
    return out, script == "Arabic" and len(out) > .25 * len(found) or len(out) > .5 * len(found)


def _printed_lines(more: list, reads: list) -> None:
    """Clean print is read best by the reader of whole lines. Where it was sure of every word of a line, and the line holds no Latin letters or formulas, its words stand."""
    rows: dict = {}
    for w in more:
        rows.setdefault(w[8], []).append(w)
    for n, row in rows.items():
        ar = [w for w in row if LETTERS.search(w[4])]
        comma = [w for w in row if re.fullmatch(r"[A-Za-z]", w[4]) and w[5] < 75]      # a comma between two words, taken for a letter
        if not ar or any(re.search(r"[A-Za-zÀ-ÿΔ=<>+×°]", w[4]) for w in row if w not in comma):
            continue
        x0, x1, h = min(w[0] for w in row), max(w[2] for w in row), float(np.median([w[3] - w[1] for w in ar]))
        y0, y1 = min(w[1] for w in ar), max(w[3] for w in ar)
        best, sure = None, 0.0
        for l in reads:
            own = [v for v in l if v[0] > x0 - .5 * h and v[2] < x1 + .5 * h and y0 < (v[1] + v[3]) / 2 < y1 and str(v[4]).strip()]
            words = [v for v in own if LETTERS.search(v[4])]
            if not words or len(words) < 2 and len(re.sub(r"\W", "", words[0][4])) < 4:
                continue
            least, far = min(v[5] for v in words), sorted((v[0], v[2]) for v in own)
            gaps = max([far[0][0] - min(w[0] for w in ar), max(w[2] for w in ar) - max(b for _, b in far), *(q[0] - p[1] for p, q in zip(far, far[1:]))])
            if least >= 84 and gaps < 1.3 * h and not any(v[5] < 60 and len(str(v[4]).strip()) > 1 for v in own) and least > sure:
                best, sure = own, least
        if best is None:
            continue
        a, b = (_plain(re.sub(r"[^\w]", "", "".join(v[4] for v in sorted(l, key=lambda v: -v[2])))) for l in (ar, [v for v in best if LETTERS.search(v[4])]))
        if difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() < .5:      # the two saw something quite different: that is no clean print
            continue
        for w in ar:
            more.remove(w)
        for w in [w for w in row if w not in ar and w not in comma]:      # a sign that was all the other reader saw of a word
            if any(LETTERS.search(v[4]) and min(v[2], w[2]) - max(v[0], w[0]) > .5 * (v[2] - v[0]) for v in best):
                more.remove(w)
        for w in comma:
            w[4], w[5] = "،", 90
            del w[9:]
        for v in best:
            if len(str(v[4]).strip()) == 1 and v[5] < 60:
                continue
            if LETTERS.search(v[4]) or not any(min(v[2], w[2]) - max(v[0], w[0]) > .5 * (v[2] - v[0]) for w in row if w not in ar):
                more.append([v[0], y0, v[2], y1, v[4], 96, y1 - y0, y1, n])


MONTHS = "جانفي فيفري مارس أفريل ماي جوان جويلية أوت سبتمبر أكتوبر نوفمبر ديسمبر يناير فبراير أبريل مايو يونيو يوليو أغسطس".split()
SLIPS = {"قي": "في", "قى": "في", "عل": "على", "الي": "إلى", "الى": "إلى"}       # what the reader makes of the commonest words, and is no word itself


def _month(w: str) -> str:
    """A month with one letter read wrong: no other word looks like it."""
    if w in MONTHS or len(w) < 5:
        return w
    near = [m for m in MONTHS if len(m) == len(w) and sum(a != b for a, b in zip(m, w)) == 1]
    return near[0] if len(near) == 1 else w


# ---------- Arabic and Latin letters in one line ----------
SIGNS = str.maketrans({"△": "Δ", "∆": "Δ", "º": "°", "二": "=", "ニ": "=", "＝": "=", "﹦": "=", "ی": "ي", "ى": "ى", "ک": "ك", "﹣": "-", "，": ",", "：": ":"})
SMALL = {"الى": "إلى", "علي": "على", "على": "على", "هي": "هي", "هى": "هي", "في": "في", "فى": "في", "ف": "في", "ان": "أن", "لان": "لأن", "فان": "فإن", "ما": "ما", "هو": "هو", "من": "من", "و": "و", "او": "أو", "ثم": "ثم", "عن": "عن", "مع": "مع", "قد": "قد", "ب": "ب", "كل": "كل", "حيث": "حيث", "اذا": "إذا", "ابن": "ابن", "بين": "بين", "علل": "علل", "اذن": "إذن", "لدينا": "لدينا"}
UNITS = set("cm mm km dm m g kg mg l ml s h x y z n a b c d e f k v t u w hz".split())
WRONG = {"بت": "ب-", "االي": "إلى", "الموشط": "الموسط", "متلث": "مثلث", "المتلث": "المثلث", "ققته": "قمته", "ات": "أن", "بيت": "بين", "خاضيات": "خاصيات", "ندد": "عدد", "دد": "عدد", "واحة": "واحدة", "الزواي": "الزوايا"}      # no words, and what they are in an exercise
YA = {"مستوى", "المستوى", "الأولى", "الاولى", "الأعلى", "أعلى", "أدنى", "الأدنى", "حتى", "متى", "لدى", "مدى", "أخرى", "الأخرى", "كبرى", "الكبرى", "صغرى", "الصغرى", "منتدى", "المنتدى", "مبنى", "المبنى", "معنى", "المعنى", "أقصى", "الأقصى", "المسمى", "مسمى", "إحدى"}
_BARE = re.compile(r"[\u064b-\u0652\u0640]")


def _plain(w: str) -> str:
    return re.sub(r"[أإآ]", "ا", _BARE.sub("", w))


def _arabic_word(t: str, p: float) -> tuple[str, float]:
    """An Arabic word as it is written, and how sure: the commonest small words are known, and few words end in ى."""
    t = t.translate(SIGNS)
    if " " in t:
        l = [_arabic_word(x, p) for x in t.split()]
        return " ".join(x for x, _ in l), min(y for _, y in l)
    m = re.fullmatch(r"([^\w\u064b-\u0652]*)(.*?)([^\w\u064b-\u0652]*)", t, re.S)
    w = m[2]
    k = _plain(w)
    if re.fullmatch(r"ا+ل[يى]", k):
        return m[1] + "إلى" + m[3], max(p, .85)
    if k in WRONG:
        return m[1] + WRONG[k] + m[3], max(p, .85)
    for a in ("", "و", "ف"):                    # “and on”, “so in”
        if k.startswith(a) and k[len(a):] in SMALL and (len(k) > 1 or p > .5):
            return m[1] + a + SMALL[k[len(a):]] + m[3], max(p, .9 if len(k) > 1 else p)
    if w.endswith("ى") and len(k) > 3 and _BARE.sub("", w) not in YA and _BARE.sub("", w)[1:] not in YA:
        w = w[:-1] + "ي"
    return m[1] + _month(SLIPS.get(w, w)) + m[3], p


def _pieces(c: Image.Image) -> list[tuple[int, int]]:
    """Where the words of a line stand: between the gaps that are wider than those inside an Arabic word."""
    g = np.asarray(c.convert("L")).astype(np.float32)
    mid, H = float(np.median(g)), g.shape[0]
    far = max(mid - float(np.percentile(g, 2)), float(np.percentile(g, 99)) - mid)
    if far < 24:
        return []
    col = np.concatenate(([0], (np.abs(g - mid) > .35 * far).any(0).astype(np.int8), [0]))
    e = np.flatnonzero(np.diff(col))
    out: list = []
    for a, b in zip(e[::2], e[1::2]):
        if out and a - out[-1][1] <= .17 * H:
            out[-1][1] = b
        else:
            out.append([a, b])
    faint = (np.abs(g - mid) > max(10.0, .17 * far)).sum(0) > 1
    more = []
    for (_, a), (b, _) in zip(out, out[1:]):    # a thin sign between two words, paler than they are
        if b - a > .5 * H:
            k = np.flatnonzero(faint[a + int(.1 * H):b - int(.1 * H)])
            if len(k) > .2 * H:
                more.append([a + int(.1 * H) + int(k[0]), a + int(.1 * H) + int(k[-1]) + 1])
    return [(max(0, int(a) - 4), min(c.width, int(b) + 4)) for a, b in sorted(out + more)]


def _numbers(more: list, other: list) -> None:
    """A number whose figures stand far apart was cut into pieces: the other reader saw it whole."""
    for v in other:
        if v[5] < 75 or not re.fullmatch(r"\W*\d{3,4}\W*", v[4]):
            continue
        in_ = [w for w in more if v[0] - 3 < (w[0] + w[2]) / 2 < v[2] + 3 and v[1] < (w[1] + w[3]) / 2 < v[3]]
        if len(in_) != 1 or not LETTERS.search(in_[0][4]):         # it stands close to a word, and was read as a part of it
            for w in more:
                if w[0] - 3 < v[0] and v[2] < w[2] + 3 and v[1] < (w[1] + w[3]) / 2 < v[3] and LETTERS.search(w[4]):
                    in_ = [w]
        if len(in_) == 1 and LETTERS.search(in_[0][4]):
            a, b = re.sub(r"\D", "", in_[0][4]), re.sub(r"\D", "", v[4])
            if a != b:
                in_[0][4], in_[0][5] = " ".join([*(re.sub(r"[\d.]+", "", in_[0][4]).split()), v[4].strip()]), 61
            continue
        if not in_ or any(not re.fullmatch(r"[\d.,□\sو]+", w[4]) for w in in_):
            continue
        have = re.sub(r"\D", "", "".join(w[4] for w in sorted(in_, key=lambda w: w[0])))
        if have != re.sub(r"\D", "", v[4]):
            w = in_[0]
            w[0], w[2], w[4], w[5] = min(x[0] for x in in_), max(x[2] for x in in_), v[4].strip(), 61
            for x in in_[1:]:
                more.remove(x)


def _vote(w: list, other: list) -> None:
    """Two readers of Arabic for one word. When they agree it is sure; when one of them left a letter out, the longer word stands if its reader was sure."""
    if len(other) != 1:
        return
    if len(w) > 9:                              # a number: two readings that differ are always shown
        a, b, sure = re.sub(r"\D", "", w[4]), re.sub(r"\D", "", other[0][4]), other[0][5]
        if a != b and b and not (b.startswith(a) and "°" in w[4]):
            if sure > 80 and len(b) > len(a) and re.fullmatch(r"\W*\d+\W*", w[4]):
                w[4] = re.sub(r"\d+", b, w[4])
            w[5] = min(w[5], 61)
        return
    t, sure = _arabic_word(other[0][4], other[0][5] / 100)
    a, b = _plain(re.sub(r"[^\w\u064b-\u0652]", "", w[4])), _plain(re.sub(r"[^\w\u064b-\u0652]", "", t))
    if a == b:
        w[5] = max(w[5], 94)
        return
    if not a or not b or a in SMALL:
        return
    near = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
    if near < .6:
        w[5] = min(w[5], 70 if sure > .85 else w[5])
        return
    if sure > .84 and (len(b) > len(a) or w[5] < 90):
        head, tail = re.match(r"[^\w]*", w[4])[0], re.search(r"[^\w\u064b-\u0652]*$", w[4])[0]
        w[4], w[5] = head + re.sub(r"^[^\w]+|[^\w\u064b-\u0652]+$", "", t) + tail, 86
    else:
        w[5] = min(w[5], 70)


def _room(c: Image.Image, a: int, b: int) -> Image.Image:
    """A word with paper on both sides: at the very edge a thin first letter is not seen."""
    m = round(.3 * c.height)
    g = np.asarray(c.convert("RGB"))
    out = Image.new("RGB", (b - a + 2 * m, c.height), tuple(int(v) for v in np.median(g.reshape(-1, 3), 0)))
    out.paste(c.crop((a, 0, b, c.height)), (m, 0))
    return out


def _dates(s: str) -> str:
    """Days in the order in which an Arabic line reads them. seen: from left to right."""
    m = re.fullmatch(r"(\d{4}/\d\d/\d\d)[9,و](\d\d)(?:[9,و](\d\d))?", s)
    if m:                                       # the letter و between two days looks like a nine
        return "و".join(x for x in (m[3], m[2], m[1]) if x)
    return "—".join(reversed([x for x in re.split(r"\s*[—–-]{1,2}\s*", s) if x])) if re.fullmatch(r"[-—–]?\d{4}/\d\d?/\d\d?\s*[—–-]{1,2}\s*\d{4}/\d\d?/\d\d?[-—–]?", s) else s


def _bars(cut: Image.Image) -> str:
    """"=" for two flat bars, "□" for other ink of the size of a letter, nothing for dust and dots."""
    g = np.asarray(cut.convert("L")).astype(np.float32)
    H = g.shape[0]
    m = g < np.median(g) - .4 * (np.median(g) - g.min())
    if np.median(g) - g.min() < 40 or m.sum() < .01 * H * H:
        return ""
    rows, cols = np.flatnonzero(m.any(1)), np.flatnonzero(m.any(0))
    h, w = rows[-1] - rows[0] + 1, cols[-1] - cols[0] + 1
    runs = np.split(rows, np.flatnonzero(np.diff(rows) > 1) + 1)
    if len(runs) == 2 and all(len(r) < .16 * H and m[r].any(0).sum() > .75 * w for r in runs) and .8 < w / h < 4:
        return "="
    return "□" if h > .3 * H and w > .12 * H else ""


def mixed(page: Image.Image, found: list) -> list:
    """Every word of the page with its place, read twice: by a reader for Arabic, and by one for Latin letters, numbers and signs. The one that knows the word is believed.
    The form is that of the reader for calendars; a tenth value says that a Latin word stands as it is seen, from left to right."""
    from . import eyes
    cuts, wide, places, out = [], [], [], []
    lines = [(n, q, eyes.take(page, q)) for n, q in enumerate(eyes.corners(q) for q, _ in found)]
    lines = [x for x in lines if x[2].height <= 1.3 * x[2].width]
    whole_ = eyes.arabic([c for _, _, c in lines])
    for (n, q, c), (s, p) in zip(lines, whole_):
        if p > .9 and re.fullmatch(r"[\d/\s—–\-و]+", s) and re.search(r"\d{4}/\d\d?/\d\d?", s):         # a line of dates is read best in one piece
            b = _box(q)
            if not LETTERS.search(s) and "و" not in s:
                s = _dates(re.sub(r"(?<=/\d\d)(?=\d{4}/)", "—", s.strip()))
            out.append([*b, " ".join(re.sub(r"\s*[—–-]{1,2}\s*", "—", re.sub(r"\s*و\s*", "و", s)).strip("—").split()), 100 * p, b[3] - b[1], b[3], n])
            continue
        for a, b in _pieces(c):
            cuts.append(c.crop((a, 0, b, c.height)))
            wide.append(_room(c, a, b))
            x = lambda t: (1 - t) * (q[0] + q[3]) / 2 + t * (q[1] + q[2]) / 2
            m, z = x(a / c.width), x(b / c.width)
            h = float(np.linalg.norm(q[3] - q[0])) / 2
            places.append([float(m[0]), float((m[1] + z[1]) / 2 - h), float(z[0]), float((m[1] + z[1]) / 2 + h), n])
    if not cuts:
        return out
    count = lambda s: len(re.findall(r"[\u0620-\u064a]", s))
    ar = [b if count(b[0]) > count(a[0]) and b[1] > .6 or count(b[0]) == count(a[0]) and b[1] > a[1] and count(a[0]) else a for a, b in zip(eyes.arabic(cuts), eyes.arabic(wide))]
    la = eyes.words(cuts)
    for cut, (x0, y0, x1, y1, n), (s, p), l in zip(cuts, places, ar, la):
        t, q = l["text"].strip().translate(SIGNS), l["sure"]
        if re.fullmatch(r"[.…·_\-–—\s]{4,}", t or s):      # a line to write on
            continue
        if not (t or s) or q < .3 and not s:    # ink that nobody can read: two bars are an equals sign, anything else is shown for a look
            k = _bars(cut)
            if k != "":
                out.append([x0, y0, x1, y1, k, 88 if k == "=" else 10, y1 - y0, y1, n, 1])
            continue
        if re.sub(r"\s", "", s) == "=" and p > .9 and len(t) < 2:
            out.append([x0, y0, x1, y1, "=", 100 * p, y1 - y0, y1, n, 1])
            continue
        if re.search(r"[\u2e80-\u9fff\uac00-\ud7af]", t) and not LETTERS.search(s) or s == "ال":      # a small drawing, or the corner of one
            if _bars(cut) == "=":
                out.append([x0, y0, x1, y1, "=", 88, y1 - y0, y1, n, 1])
            continue
        many = count(s)
        if t in ("1", "l", "|", "i", "I") and re.sub(r"\s", "", s) in ("I", "l", "|", "ا", "أ"):       # the point I, not the letter alif
            out.append([x0, y0, x1, y1, "I", 80, y1 - y0, y1, n, 1])
            continue
        if "؟" in s and many < 2:
            out.append([x0, y0, x1, y1, "؟", 95, y1 - y0, y1, n])
            continue
        if re.fullmatch(r"[a-zà-ÿ]{1,2}", t) and t not in UNITS:             # two small Latin letters between Arabic words are seldom any
            if many:
                t, sure = _arabic_word(s, p)
                out.append([x0, y0, x1, y1, t, min(70, 100 * sure), y1 - y0, y1, n])
                continue
            q = min(q, .5)
        if re.fullmatch(r"[أابجده]\s?[-–.)]", s) and q < .97 or _plain(s) in SMALL and many > 1 and p > .45:
            t, sure = _arabic_word(s, p)
            out.append([x0, y0, x1, y1, t.replace("ا-", "أ-"), 100 * max(sure, .8), y1 - y0, y1, n])
            continue
        if many > 1 and not (q > .93 and p < .75 and re.fullmatch(r"[\x20-\x7e°Δ]+", t) and len(t) >= len(s)) or many == 1 and p > .85 and q < .9:
            left, right = re.match(r"[.،,:]*\(", t), re.search(r"\)$", t)       # brackets, seen by the other reader
            if "(" in s or ")" in s or q < .62:
                left = right = None
            if right:
                s = "(" + (s[1:] if s[0] == "ا" and _plain(s[1:]) in SMALL else s)
            if left:
                s = s.rstrip(".،,:") + ")" + left[0][:-1][::-1]
            t, sure = _arabic_word(s, p)
            out.append([x0, y0, x1, y1, t, 100 * sure, y1 - y0, y1, n])
            continue
        flat = re.sub(r"\s", "", s).translate(SIGNS)
        if t in ("9", "g", "و", "q") and (flat in ("9", "g", "و", "")):      # the letter و alone looks like a nine
            out.append([x0, y0, x1, y1, "و", 90, y1 - y0, y1, n])
            continue
        if t in ("J", "j", "」") and x1 - x0 < .9 * (y1 - y0):
            out.append([x0, y0, x1, y1, "لـ", 85, y1 - y0, y1, n])
            continue
        if flat == "Δ" and len(t) < 2 or t == "Δ":
            t, q = "Δ", .9
        if flat == "=" and len(t) < 2:
            t, q = "=", max(q, p)
        if t in ("E", "e", "é", "è", "ê", "∈", "∉", "ϵ", "ε", "€") and flat in ("", "∈", "∉", "E", "e") and q < .9:
            t, q = "∉" if t in ("é", "è", "ê", "∉") else "∈", .6      # in or not in: always shown for a look
        d = unicodedata.normalize("NFD", t)
        if re.fullmatch(r"\W*[A-ZÂÊÎÔÛ]{3}\W*", t) or re.fullmatch(r"\W*[A-Z]{3}\W*", s):       # three letters under a hat: an angle
            core, other = re.sub(r"[^A-Z]", "", d), re.sub(r"[^A-Z]", "", s)
            up = page.crop((int(x0) - 2, max(0, int(y0 - .3 * (y1 - y0))), int(x1) + 2, int(y1)))
            if "\u0302" in d or "hat" in eyes.formula(up)[0]:
                k = other if "\u0302" in d and len(other) == 3 else core
                if len(k) == 3:
                    a, b = re.match(r"\W*", t)[0], re.search(r"\W*$", t)[0]
                    t, q = a + k[:2] + "\u0302" + k[2] + b, max(q, .85)
        out.append([x0, y0, x1, y1, t, 100 * (q if t else p), y1 - y0, y1, n, 1])
    return out


OPENS, SHUTS = "([{«", ")]}»"


def spoken(row: list) -> list[str]:
    """The words of a line, from right to left, as they are written one after the other: Latin words and formulas between Arabic ones keep their own direction, and a bracket or a full stop at their edge goes back to the sentence."""
    out, run = [], []

    def flush():
        if not run:
            return
        t = _dates(" ".join(run))               # as it is seen, from left to right
        head = tail = ""
        while t:
            if t[0] in ".،,:;؟?!" or t[0] in OPENS and t.count(t[0]) > t.count(SHUTS[OPENS.index(t[0])]) or t[0] in SHUTS:
                tail, t = t[0].translate(TURNED) + tail, t[1:].lstrip()
            elif t[-1] in ".،,:;؟?!" and not re.search(r"\w\.$", t) or t[-1] in SHUTS and t.count(t[-1]) > t.count(OPENS[SHUTS.index(t[-1])]) or t[-1] in OPENS:
                head, t = head + t[-1].translate(TURNED), t[:-1].rstrip()
            else:
                break
        out.append(head + t + tail)
        run.clear()
    for w in row:
        if len(w) > 9 and re.fullmatch(r"\(\s?\d{1,2}", w[4]):       # 2) at the start of a question
            flush()
            out.append(w[4][1:].strip() + ")")
        elif len(w) > 9:
            if run and (re.search(r"[A-Za-zΔ=<>+×∈∉]", w[4] + run[0])) and not re.fullmatch(r"\W", w[4]) and not re.fullmatch(r"[^\w=+×°∈∉<>\-–]+", run[0]) or re.fullmatch(r"[=+×÷∈∉<>≤≥≠⊥∥∩∪−\-–—]", w[4]):
                run.insert(0, w[4])
            else:
                flush()
                run.append(w[4])
        else:
            flush()
            out.append(w[4])
    flush()
    return out


TURNED = str.maketrans("()[]{}«»", ")(][}{»«")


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
            new = any(len(w) > 9 for w in p)
            if any(re.search(r"\d", w[4]) and (w[5] < 70 and not (new and letters) or not _number(w[4])) for w in p if not new or re.search(r"\d{4}", w[4])) or not letters and (min(w[5] for w in p) < 80 or new and any(re.search(r"[A-Za-zΔ°=]", w[4]) for w in p)):
                continue                        # a wrong date is worse than a picture of the right one
            if new:
                a, b, c, d = min(w[0] for w in p), min(w[1] for w in p), max(w[2] for w in p), max(w[3] for w in p)
                p = _hats([w for w in p if not (w[5] < 60 and len(re.sub(r"\W", "", w[4])) < 1)])
                t = re.sub(r" +([،؛.؟!])", r"\1", " ".join(spoken(p)))
                t = _brackets(t)
                odd = strange(t)
                weak = [[k, round((w[0] - x0) / W, 4), round((w[2] - w[0]) / W, 4)] for w in p for k in _edge(w[4]).split() if (w[5] < (72 if LETTERS.search(w[4]) else 62) or k in odd) and k]
                if not p or len(weak) >= .5 * len(p) and len(p) < 5:
                    continue
                out.append({"t": t, "b": [round((a - x0) / W, 4), round((b - y0) / H, 4), round((c - a) / W, 4), round((d - b) / H, 4)], **({"weak": weak} if weak else {})})
                continue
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


def _brackets(t: str) -> str:
    """A second bracket that opens while one is open is the one that closes: “(all of them (itself” is “(all of them itself)”. A closing one too many goes."""
    out, deep = [], 0
    for w in t.replace("]]", "])").split(" "):
        if w.startswith("(") and deep and not re.search(r"[A-Za-z0-9]", w):
            m = re.fullmatch(r"\((.*?)\)?([^\w)\u064b-\u0652]*)", w)
            w = m[1] + ")" + m[2]
        a = deep + w.count("(") - w.count(")")
        if a < 0 and not re.match(r"\w{1,2}\)", w):
            w, a = w.replace(")", "", 1), 0
        deep = max(0, a)
        out.append(w)
    return " ".join(out)


def _hats(p: list) -> list:
    """After the word angle, three capital letters are an angle, also when its hat was too thin to be read; it is shown for a look."""
    for a, b in zip(p, p[1:]):
        if len(b) > 9 and "زاوي" in a[4] and (m := re.fullmatch(r"(\W*)([A-Z]{2})([A-Z])(\W*)", b[4])):
            b[4], b[5] = f"{m[1]}{m[2]}\u0302{m[3]}{m[4]}", min(b[5], 61)
    return p


def _edge(t: str) -> str:
    return re.sub(r"^[^\w°=∈∉□]+|[^\w°=∈∉□\u064b-\u0652\u0302]+$", "", t)


def _say(lines: list, cut: Image.Image | None = None) -> dict:
    """The lines with the colour of their letters. Light letters on a dark ground stay in the picture."""
    if cut is not None and lines:
        a = np.asarray(cut.convert("RGB")).astype(np.float32)
        H, W = a.shape[:2]
        inks = []
        for ln in lines:
            x, y, w, h = ln["b"]
            z = a[max(0, int(y * H)):int((y + h) * H) + 1, max(0, int(x * W)):int((x + w) * W) + 1].reshape(-1, 3)
            if not len(z):
                continue
            g = z.mean(1)
            if np.median(g) < 128:
                ln["no"] = 1
                continue
            dark = z[g <= np.percentile(g, 10)]
            far = dark.max(1) - dark.min(1)
            red = (far > 25) & (far > .22 * dark.max(1))
            if red.mean() > .3:                 # not black: the answers in red
                z = z[g <= np.percentile(g, 20)]
                far = z.max(1) - z.min(1)
                c = z[far >= np.percentile(far, 90)].mean(0)
                near = next((k for k in inks if np.abs(k - c).max() < 40), None)
                if near is None:
                    inks.append(near := c)
                ln["c"] = "#" + "".join(f"{int(v):02x}" for v in near)       # one ink, one colour
    return {"say": lines} if lines else {}


def _edge_off(I: np.ndarray, raw: np.ndarray) -> np.ndarray:
    """The dark table beside the sheet, seen at the edge of the photo, is no part of the page."""
    import cv2
    H, W = I.shape
    m = ((I > 60) & (raw.mean(2) < 110)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)))
    I = I.copy()
    for i in range(1, n):
        x, y, w, h, a = (int(v) for v in st[i])
        at = (y <= 2 or y + h >= H - 2) and w > .3 * W and h < .12 * H, (x <= 2 or x + w >= W - 2) and h > .3 * H and w < .12 * W
        if any(at) and a > .3 * w * h:
            z = slice(max(0, y - 14), y + h + 14), slice(max(0, x - 14), x + w + 14)
            I[z][cv2.dilate((lab[z] == i).astype(np.uint8), np.ones((27, 27), np.uint8)) > 0] = 0
    return I


def form(seen: dict) -> tuple:
    """The page made straight along its ruled lines: (page, ink, the words that were read, its tables, its squares to tick, what a hand wrote or stamped)."""
    from . import ruled
    from .remake import ink
    page, heard = seen["page"].convert("RGB"), [list(w) for w in seen.get("heard") or []]
    size = .64 * float(np.median([b[3] - b[1] for b in seen["arabic"]] or [60]))
    a, I = np.asarray(page), seen["I"]
    try:
        found = ruled.tables(I, ruled.coloured(a), size)
        way = ruled.bend(found, I.shape) if found else None
        if way:
            flat = ruled.straight(page, way)
            b = np.asarray(flat)
            again = ruled.tables(ink(b), ruled.coloured(b), size)
            if len(again) == len(found) and all(len(x["cells"]) == len(y["cells"]) for x, y in zip(again, found)):
                page, a, I, found = flat, b, ink(b), again
                for w in heard:
                    w[:4] = ruled.moved(w[:4], way)
        pen = ruled.coloured(a)
        if found:
            a = ruled.without(a, I, pen, found)
            I = ink(a)
    except (ValueError, IndexError, np.linalg.LinAlgError):      # lines that fit no net: the page stays as it is
        found, pen = [], ruled.coloured(a)
    I = _edge_off(I, a)
    a, I = a.copy(), I.copy()
    boxes = ruled.ticks(I, pen, size)
    for b in boxes:                             # they are drawn again, and no word reaches into them
        z = slice(max(0, b[1] - 3), b[3] + 3), slice(max(0, b[0] - 3), b[2] + 3)
        a[z], I[z] = 255, 0
        for w in list(heard):
            if w[1] < (b[1] + b[3]) / 2 < w[3] and min(w[2], b[2]) - max(w[0], b[0]) > 0:
                left, right = b[0] - w[0], w[2] - b[2]
                if max(left, right) < .25 * (b[2] - b[0]) or str(w[4]).strip() in ("□", "[", "]", "[]", "ا", "O", "0"):
                    heard.remove(w)
                elif right > left:
                    w[0] = b[2] + 3
                else:
                    w[2] = b[0] - 3
    a[(I < 14) & ~pen] = 255                    # the paper is white, not nearly
    return Image.fromarray(a), I, heard, found, boxes, ruled.hands(I, pen, size)


def _by_hand(lines: list, box, hand: np.ndarray, I: np.ndarray) -> None:
    """Words that lie under a stamp or a signature, or are one, are never set in letters: they stay in the picture."""
    x0, y0, x1, y1 = box
    for ln in lines:
        x, y, w, h = ln["b"]
        z = slice(max(0, int(y0 + y * (y1 - y0))), int(y0 + (y + h) * (y1 - y0)) + 1), slice(max(0, int(x0 + x * (x1 - x0))), int(x0 + (x + w) * (x1 - x0)) + 1)
        dark = I[z] > 40
        if dark.any() and (hand[z] & dark).sum() > .2 * dark.sum():
            ln["no"] = 1


def _bold(said: list, got: list, I: np.ndarray) -> None:
    """The lines in bold letters, when a page has both: their strokes are thicker than those of the others."""
    import cv2
    all_ = []
    for lines, (x0, y0, x1, y1) in zip(said, got):
        for ln in lines:
            if ln.get("no") or len(re.findall(r"\w", ln["t"])) < 3:
                continue
            x, y, w, h = ln["b"][0] * (x1 - x0) + x0, ln["b"][1] * (y1 - y0) + y0, ln["b"][2] * (x1 - x0), ln["b"][3] * (y1 - y0)
            m = (I[int(y):int(y + h) + 1, int(x):int(x + w) + 1] > 110).astype(np.uint8)
            if m.sum() > 50:
                d = cv2.distanceTransform(m, cv2.DIST_L2, 5)
                all_.append((ln, float(np.percentile(d[m > 0], 85)), h))
    if len(all_) < 2:
        return
    usual = float(np.median([h for *_, h in all_]))
    thick = [t / min(1.6, max(.8, h / usual)) for _, t, h in all_]
    thin = min(thick)
    for (ln, *_), t in zip(all_, thick):
        if t > 1.13 * thin:
            ln["f"] = 1


def whole(seen: dict) -> dict:
    """The model of a page that is kept as it looks."""
    page, I, heard, tables, boxes, hand = form(seen)
    high = float(np.median([b[3] - b[1] for b in seen["arabic"]] or [40]))
    got = blocks(I, high)
    if not got:
        raise ValueError("No printed text was found on this picture.")
    all_ = [*got, *boxes, *([t["xs"][0], t["ys"][0], t["xs"][-1], t["ys"][-1]] for t in tables)]
    X0, Y0, X1, Y1 = min(b[0] for b in all_), min(b[1] for b in all_), max(b[2] for b in all_), max(b[3] for b in all_)
    m = .05 * (X1 - X0)
    X0, Y0, X1, Y1 = X0 - m, Y0 - m, X1 + m, Y1 + m
    k = (842.0 if X1 - X0 > 1.15 * (Y1 - Y0) else 595.0) / (X1 - X0)
    odd, said = dictionary(), []
    for b in got:
        said.append(told(heard, b, odd))
        _by_hand(said[-1], b, hand, I)
    _bold(said, got, I)
    items = [{"type": "image", **_say(said[n], page.crop(b)), "x": round((b[0] - X0) * k, 2), "y": round((b[1] - Y0) * k, 2), "w": round((b[2] - b[0]) * k, 2), "h": round((b[3] - b[1]) * k, 2), "src": white(page.crop(b)), "kept": 1, "id": n + 1} for n, b in enumerate(got)]
    for b in boxes:
        items.append({"type": "rect", "x": round((b[0] - X0) * k, 2), "y": round((b[1] - Y0) * k, 2), "w": round((b[2] - b[0]) * k, 2), "h": round((b[3] - b[1]) * k, 2), "stroke": "#161616", "sw": round(max(.5, b[4] * k), 2), "r": [0, 0, 0, 0], "id": len(items) + 1})
    for n, t in enumerate(tables):              # its lines are real ones now
        items.append({"type": "table", "x": round((t["xs"][0] - X0) * k, 2), "y": round((t["ys"][0] - Y0) * k, 2), "w": round((t["xs"][-1] - t["xs"][0]) * k, 2), "h": round((t["ys"][-1] - t["ys"][0]) * k, 2), "xs": [round((v - t["xs"][0]) * k, 2) for v in t["xs"]], "ys": [round((v - t["ys"][0]) * k, 2) for v in t["ys"]],
                      "cells": t["cells"], "stroke": "#161616", "sw": round(max(.5, t["sw"] * k), 2), "id": len(items) + 1})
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
