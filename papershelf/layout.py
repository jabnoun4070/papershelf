"""Read the text, fonts and drawings of one PDF page, with their positions.

All boxes are (x0, top, x1, bottom) in points, measured from the top-left
corner of the page as it is displayed (page rotation is already applied).
"""
from __future__ import annotations

import ctypes
import re
import statistics
import unicodedata
from dataclasses import dataclass, field

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from .arabic import RTL, is_rtl

LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl",
             "\u00ad": "-", "\u0002": "-", "\ufffe": "-", "\u00a0": " "}

# LaTeX files with bitmap fonts give the place of the letter in the font instead of the letter.
LATIN_FONT = {0x10: "“", 0x11: "”", 0x12: "„", 0x13: "«", 0x14: "»", 0x15: "–", 0x16: "—", 0x19: "ı", 0x1B: "ff", 0x1C: "fi", 0x1D: "fl", 0x1E: "ffi", 0x1F: "ffl",
              0x0B: "ff", 0x0C: "fi", 0x0E: "ffi", 0x0F: "ffl"}



def _right_to_left(words):
    out, run = [], []
    for a in sorted(words, key=lambda a: -a.x1):
        if RTL.search(a.text) or not re.search(r"[A-Za-z0-9]", a.text):
            out += reversed(run)
            run = []
            out.append(a)
        else:                               # Latin words and numbers inside keep their own order
            run.append(a)
    return out + run[::-1]


# Older LaTeX files store "é" as an accent followed by a letter.
ACCENTS = {"´": "\u0301", "`": "\u0300", "ˋ": "\u0300", "ˊ": "\u0301", "ˆ": "\u0302", "¨": "\u0308", "˜": "\u0303", "ˇ": "\u030c", "˘": "\u0306", "¯": "\u0304", "˚": "\u030a", "˙": "\u0307", "¸": "\u0327", "˝": "\u030b"}
MATH_FONT = re.compile(r"cmmi|cmsy|cmex|cmbsy|cmmib|msam|msbm|eufm|rsfs|euler|math|symbol|stix(?!.*text)|mtsy|mtmi|txsy|pxsy|txmi|pxmi|esint|wasy", re.I)
CODE_FONT = re.compile(r"courier|mono|consol|cmtt|typewriter|menlo|inconsolata|sourcecode|lucidacon|sftt|ectt|beramono|dejavusansm|firacode", re.I)
LABEL = re.compile(r"^(fig(ure)?\.?|tab(le|leau)?\.?)\s*[A-Z]?\d+[.:]?$", re.I)


@dataclass
class Word:
    text: str
    x0: float
    top: float
    x1: float
    bottom: float
    size: float
    bold: bool
    plain: str = ""              # text without superscript marks
    look: str = ""               # one letter for each character: n normal, i italic, m mathematics, c code, C perhaps code
    sure: float = 100            # how sure the recognition of a scan is
    level: str = ""              # one sign for each character: = on the line, ^ raised, _ lowered


@dataclass
class Line:
    words: list[Word]
    x0: float = 0
    top: float = 0
    x1: float = 0
    bottom: float = 0
    size: float = 0
    bold: bool = False
    text: str = ""
    col: int = 0

    def __post_init__(self):
        w = self.words
        self.x0, self.x1 = min(a.x0 for a in w), max(a.x1 for a in w)
        self.size = weighted_mode([(round(a.size, 1), len(a.text)) for a in w])
        main = [a for a in w if a.size >= 0.8 * self.size] or w
        self.top, self.bottom = min(a.top for a in main), max(a.bottom for a in main)
        n = sum(len(a.text) for a in w)
        self.bold = sum(len(a.text) for a in w if a.bold) > 0.6 * n
        # Arabic, Persian and Hebrew are read from right to left.
        rtl = is_rtl(" ".join(a.text for a in w))
        if rtl:
            self.words = w = _right_to_left(w)
        self.text = " ".join(a.text for a in w)

    @property
    def box(self):
        return (self.x0, self.top, self.x1, self.bottom)


@dataclass
class Block:
    lines: list[Line]
    kind: str = "text"          # text, body, heading, caption, margin
    x0: float = 0
    top: float = 0
    x1: float = 0
    bottom: float = 0
    size: float = 0
    bold: bool = False

    def __post_init__(self):
        self.refresh()

    def refresh(self):
        ls = self.lines
        self.x0, self.x1 = min(a.x0 for a in ls), max(a.x1 for a in ls)
        self.top, self.bottom = min(a.top for a in ls), max(a.bottom for a in ls)
        self.size = weighted_mode([(a.size, len(a.text)) for a in ls])
        self.bold = all(a.bold for a in ls)

    @property
    def box(self):
        return (self.x0, self.top, self.x1, self.bottom)

    @property
    def text(self):
        return join_lines(a.text for a in self.lines)


@dataclass
class Drawing:
    kind: str                   # image, form, path, rule
    x0: float
    top: float
    x1: float
    bottom: float

    @property
    def box(self):
        return (self.x0, self.top, self.x1, self.bottom)


@dataclass
class Page:
    number: int                 # 1-based
    width: float
    height: float
    lines: list[Line]
    drawings: list[Drawing]
    side_text: str = ""         # rotated text, such as the arXiv stamp
    gutter: float | None = None
    head: float = 0             # bottom of the running head, top of the footer
    foot: float = 1e9
    base: float = 10            # size of the running text
    blocks: list[Block] = field(default_factory=list)
    tilted: list = field(default_factory=list)      # the boxes of turned words


def weighted_mode(pairs):
    tot: dict = {}
    for v, n in pairs:
        tot[v] = tot.get(v, 0) + n
    return max(tot, key=lambda k: (tot[k], k)) if tot else 0


# Compound words seen inside a line of the current document. They tell a real
# hyphen ("high-quality") from one added at the end of a line ("lan-guage").
COMPOUNDS: set[str] = set()
KEEP_HYPHEN = {"high", "low", "self", "non", "end", "real", "open", "large", "small", "long", "short", "well", "state", "one",
               "two", "three", "full", "fine", "easy", "cross", "zero", "few"}


def learn_compounds(pages) -> None:
    COMPOUNDS.clear()
    for p in pages:
        for a in p.lines:
            COMPOUNDS.update(m.lower() for m in re.findall(r"[^\W\d_]+-[^\W\d_]+", a.text))


def join_lines(texts) -> str:
    """Join lines into running text and repair words split by a hyphen."""
    out = ""
    for t in texts:
        t = t.strip()
        if not t:
            continue
        if out.endswith("-") and len(out) > 1 and out[-2].isalpha() and t[0].islower():
            left = re.search(r"[^\W\d_]*$", out[:-1])[0]
            right = re.match(r"[^\W\d_]*", t)[0]
            real = f"{left}-{right}".lower() in COMPOUNDS or left.lower() in KEEP_HYPHEN or (len(left) > 1 and left.isupper())
            out = (out if real else out[:-1]) + t
        else:
            out = f"{out} {t}" if out else t
    if "://" in out or "http" in out:
        out = re.sub(r"(https?)\s*:\s*//\s*", r"\1://", out)
        out = re.sub(r"(https?://\S*?)\s*\.\s*(com|org|io|net|co|edu|ai)\b", r"\1.\2", out)
    return out


def read_page(pdf: pdfium.PdfDocument, index: int, given: list | None = None, extra: list = (), own=False) -> Page:
    """given: the words of this page as they were recognised, used in place of the stored ones. own: the stored ones are these very words. extra: words read in its pictures."""
    page = pdf[index]
    width, height = page.get_size()
    tp = page.get_textpage()
    words, side, tilted = _read_words(page, tp, width, height)
    if given is not None:                       # numbers and Latin words kept in the file are better than recognised ones
        kept = [w for w in words if not own and not RTL.search(w.text) and re.search(r"[A-Za-z]{2}|\d", w.text)]
        words, side = _recognised(given, kept), ""
    words += [w for w in _recognised(extra) if not any(min(w.x1, o.x1) - max(w.x0, o.x0) > 0 and min(w.bottom, o.bottom) - max(w.top, o.top) > .3 * (w.bottom - w.top) for o in words)]
    drawings = _read_drawings(page, width, height)
    lines = _make_lines(words) if given is None else _given_lines(words)
    tp.close()
    page.close()
    pg = Page(index + 1, width, height, lines, drawings, side)
    pg.tilted = tilted if given is None else []
    pg.gutter = _find_gutter(pg)
    return pg


def _recognised(rows, kept=()) -> list[Word]:
    """Words from a scan: x0, top, x1, bottom, text, confidence, height of the line, top of the line, number of the line."""
    out = []
    for x0, t, x1, b, text, sure, tall, top, line in rows:
        if sure < 25 and not re.search("[\u0621-\u064a]{3}|\\w{4}", text):       # specks and parts of a stamp
            continue
        size = round(max(4.0, min(.62 * tall, 60)) * 2) / 2
        same = [k for k in kept if min(k.x1, x1) - max(k.x0, x0) > .5 * (x1 - x0) and min(k.bottom, b) - max(k.top, t) > .3 * (b - t)]
        if same and not re.search("[\u0621-\u064a]{2}", text):
            text, sure = " ".join(k.text for k in same), 100
        w = Word(text, x0, min(t, top), x1, max(b, min(top + tall, b + .5 * size)), size, False, text, "n" * len(text), sure, "=" * len(text))
        w.line = line
        out.append(w)
    return out


def _given_lines(words) -> list[Line]:
    """The lines a scan was read in, already in reading order."""
    rows: dict = {}
    for w in words:
        rows.setdefault(getattr(w, "line", id(w)), []).append(w)
    out = []
    for row in rows.values():
        a = Line(row)
        a.words, a.text = row, " ".join(w.text for w in row)
        out.append(a)
    return sorted(out, key=lambda a: (a.top, a.x0))


def _to_view(page, width, height):
    """Function that maps PDF user space to top-left display space."""
    rot = page.get_rotation()
    l, b, r, t = page.get_bbox()                # also right when the size is set once for the whole file

    def f(x0, y0, x1, y1):
        x0, x1, y0, y1 = x0 - l, x1 - l, y0 - b, y1 - b
        w, h = r - l, t - b
        if rot == 90:
            pts = (y0, x0, y1, x1)
        elif rot == 180:
            pts = (w - x1, y0, w - x0, y1)
        elif rot == 270:
            pts = (h - y1, w - x1, h - y0, w - x0)
        else:
            pts = (x0, h - y1, x1, h - y0)
        return pts
    return f


def _read_words(page, tp, width, height):
    n = tp.count_chars()
    view = _to_view(page, width, height)
    rot = page.get_rotation()
    h = tp.raw
    L, R, B, T = (ctypes.c_double() for _ in range(4))
    buf = ctypes.create_string_buffer(256)
    flags = ctypes.c_int()
    m = raw.FS_MATRIX()
    words: list[Word] = []
    side: list[str] = []
    tilted: list = []
    cur: list = []

    def flush():
        nonlocal cur
        if not cur:
            return
        for k in range(len(cur) - 1):           # the joined lam-alef is often stored backwards
            a, b = cur[k], cur[k + 1]
            if a[0] in "اأإآ" and b[0] == "ل" and abs(a[1] - b[1]) < .5 and abs(a[3] - b[3]) < .5:
                cur[k], cur[k + 1] = b, a
        k = 0
        while k < len(cur):                     # accent and letter printed on top of each other
            a = cur[k]
            for j in (k + 1, k - 1):
                if a[0] in ACCENTS and 0 <= j < len(cur) and (cur[j][0].isalpha() or cur[j][0] == "ı") and min(a[3], cur[j][3]) - max(a[1], cur[j][1]) > .35 * (a[3] - a[1]):
                    b = cur[j]
                    one = unicodedata.normalize("NFC", {"ı": "i"}.get(b[0], b[0]) + ACCENTS[a[0]])
                    if len(one) == 1:
                        cur[j] = (one,) + b[1:]
                        del cur[k]
                        k -= 1
                        break
            k += 1
        text = "".join(c[0] for c in cur)
        # Superscripts glued to a word must not change its size.
        size = max(round(c[5], 1) for c in cur if c[0].isalpha()) if any(c[0].isalpha() for c in cur) else \
            weighted_mode([(round(c[5], 1), 1) for c in cur])
        if b"GlyphLess" in name and b"Seen" not in name and not RTL.search(text):      # Tesseract counts the space after a word in its width
            last = cur[-1]
            cur[-1] = last[:3] + (last[3] + max(last[3] - last[1], 0),) + last[4:]
        # A word box is taller than its ink so that highlights cover the text.
        base = statistics.median(c[4] for c in cur if c[7]) if any(c[7] for c in cur) else max(c[4] for c in cur)
        if not any(c[7] for c in cur):          # signs that float above the line, or hang below it
            base += .22 * size if all(c[0] in "—–-−•·=+~∼" for c in cur) else -.13 * size if all(c[0] in ",;" for c in cur) else -.2 * size if all(c[0] in "(){}[]|/\\" for c in cur) else 0
        top = min(min(c[2] for c in cur), base - 0.72 * size)
        bot = max(max(c[4] for c in cur), base + 0.18 * size)
        if cur[0][8] == "?":                    # a font without a name: letters at equal distances mean program code
            mid = [(c[1] + c[3]) / 2 for c in cur]
            step = [b - a for a, b in zip(mid, mid[1:])]
            even = len(step) > 1 and max(step) - min(step) < .16 * statistics.mean(step)
            cur = [c[:8] + ("C" if even else "n",) for c in cur]
        words.append(Word(text, min(c[1] for c in cur), top, max(c[3] for c in cur), bot, size,
                          sum(c[6] for c in cur) * 2 > len(cur),
                          _without_marks(cur, text, size), "".join(c[8] * len(c[0]) for c in cur), 100,
                          "".join(("=" if c[5] > .86 * size or not c[0].isalnum() and c[0] not in "*†‡∗′+-−" else "^" if c[4] < base - .16 * size else "_" if c[4] > base + .03 * size else "=") * len(c[0]) for c in cur)))
        cur = []

    glyphs: list = []                           # every letter with its place, for pages read from right to left
    ox, oy = ctypes.c_double(), ctypes.c_double()
    fontcache: dict = {}
    name = b""
    high = 0
    for i in range(n):
        u = raw.FPDFText_GetUnicode(h, i)
        if 0xD800 <= u < 0xDC00:                # first half of a character such as an emoji
            high = u
            continue
        if 0xDC00 <= u < 0xE000:
            if not high:
                continue
            u, high = 0x10000 + ((high - 0xD800) << 10) + (u - 0xDC00), 0
        if u in (0, 13, 10, 32, 160, 9) or raw.FPDFText_IsGenerated(h, i) == 1:
            if u == 2 or raw.FPDFText_IsHyphen(h, i) == 1:
                if cur:
                    cur.append(("-",) + cur[-1][1:])
            elif raw.FPDFText_IsGenerated(h, i) != 1 and u in (32, 160) and raw.FPDFText_GetCharBox(h, i, L, R, B, T):
                x0, top, x1, bot = view(L.value, B.value, R.value, T.value)
                raw.FPDFText_GetCharOrigin(h, i, ox, oy)
                o = view(ox.value, oy.value, ox.value, oy.value)
                glyphs.append((" ", x0, top, x1, bot, o[3], None, o[0]))
            flush()
            continue
        ch = chr(u) if u < 0x110000 else ""
        ch = LIGATURES.get(ch, ch) if u > 31 or ch in LIGATURES else LATIN_FONT.get(u, "")
        if 0xFB50 <= u <= 0xFEFC:               # Arabic letters stored by shape
            ch = unicodedata.normalize("NFKC", ch)
        if 0x1D400 <= u <= 0x1D7FF:             # mathematical letters: plain ones can be searched
            ch = unicodedata.normalize("NFKC", ch)
        if not ch.strip() or 0xE000 <= u <= 0xF8FF:
            continue
        ang = round(raw.FPDFText_GetCharAngle(h, i) * 57.2958 + rot) % 360
        if 8 < ang < 352:
            side.append(ch)
            flush()
            if raw.FPDFText_GetCharBox(h, i, L, R, B, T):          # where turned words stand, such as the name of an axis
                b = view(L.value, B.value, R.value, T.value)
                if tilted and min(b[2], tilted[-1][2]) - max(b[0], tilted[-1][0]) > -3 and min(b[3], tilted[-1][3]) - max(b[1], tilted[-1][1]) > -9:
                    a = tilted[-1]
                    tilted[-1] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
                else:
                    tilted.append(b)
            continue
        raw.FPDFText_GetCharBox(h, i, L, R, B, T)
        x0, top, x1, bot = view(L.value, B.value, R.value, T.value)
        raw.FPDFText_GetMatrix(h, i, m)
        scale = (m.c ** 2 + m.d ** 2) ** 0.5 or 1
        size = raw.FPDFText_GetFontSize(h, i) * scale
        ln = raw.FPDFText_GetFontInfo(h, i, buf, 256, flags)
        name = buf.raw[:max(ln - 1, 0)]
        bold = fontcache.get(name)
        if bold is None:
            s = name.decode("utf8", "ignore")
            bold = bool(re.search(r"bold|black|heavy|semibold|medi(?!um)|cmbx|\bbx|-bd|demi", s, re.I))
            look = "c" if CODE_FONT.search(s) else "m" if MATH_FONT.search(s) else "i" if re.search(r"ital|obliq|cmti|cmsl|slant|-it\b|sfti", s, re.I) else "n" if s else "?"
            fontcache[name] = bold = (bold, look)
        if cur:
            p = cur[-1]
            gap = p[1] - x1 if RTL.match(ch) and RTL.match(p[0]) else x0 - p[3]
            if gap > (.52 if bold[1] == "c" else .37 if "1" in (ch, p[0]) and ch in "0123456789.,%" and p[0] in "0123456789.," else .25) * max(size, 4) or gap < -1.2 * max(size, 4) or abs(bot - p[4]) > 0.9 * max(size, 4):
                flush()
        cur.append((ch, x0, top, x1, bot, size, bold[0], ch.isalnum() and ch not in "gjpqyQJ", bold[1]))
        raw.FPDFText_GetCharOrigin(h, i, ox, oy)
        o = view(ox.value, oy.value, ox.value, oy.value)
        glyphs.append((ch, x0, top, x1, bot, o[3], cur[-1], o[0]))
    flush()
    rtl = sum(bool(RTL.match(g[0])) for g in glyphs)
    if rtl > 12 and rtl > .15 * len(glyphs) and b"GlyphLess" not in name:
        words.clear()
        for w in _by_place(glyphs):
            cur = w
            flush()
    ok = [w for w in words if w.x1 > 0 and w.x0 < width and w.bottom > 0 and w.top < height and w.size > 1]
    return ok, "".join(side), tilted


def _by_place(glyphs):
    """Words of a page with Arabic, put together from where the letters stand. The order in the file is often not the reading order."""
    wide = [g for g in glyphs if g[6] is None and g[3] - g[1] > .5]
    if len(wide) > .6 * sum(g[6] is None for g in glyphs):       # real spaces have a width here, so the others were only guessed
        glyphs = [g for g in glyphs if g[6] or g[3] - g[1] > .5]
    lines: list[list] = []
    for g in sorted(glyphs, key=lambda g: g[5]):
        size = g[6][5] if g[6] else 10
        if lines and abs(lines[-1][0][5] - g[5]) < .4 * size:
            lines[-1].append(g)
        else:
            lines.append([g])
    for line in lines:
        base = statistics.median(g[5] for g in line)            # letters that hang low do not make a new line
        line = [g if g[6] is None else (*g[:6], (g[6][0], g[6][1], base - .74 * g[6][5], g[6][3], base, *g[6][5:]), g[7]) for g in line]
        signs = [g for g in line if g[6] and unicodedata.combining(g[0])]
        line = sorted((g for g in line if not (g[6] and unicodedata.combining(g[0]))), key=lambda g: (g[7], g[6] is not None))    # where each letter starts: its ink may reach under the next
        ink = [g for g in line if g[6]]
        line = [g for g in line if g[6] or not any(o[1] + .15 * o[6][5] < g[7] < o[3] - .15 * o[6][5] for o in ink if abs(o[7] - g[7]) < 3 * o[6][5])]
        cur, last = [], None
        for g in [*line, None]:
            space = g is None or g[6] is None
            if cur and not space and g[0] == last[0] and (abs(g[7] - last[7]) < .1 * g[6][5] or g[1] >= last[1] - .5 and g[3] <= last[3] + .5 or last[1] >= g[1] - .5 and last[3] <= g[3] + .5):
                continue                        # printed twice, to look bold
            if cur and (space or g[1] - last[3] > .3 * g[6][5]):
                yield _in_order(cur, signs)
                cur = []
            if not space:
                cur.append(g[6])
                last = g if not cur[:-1] or g[3] > last[3] else last


def _in_order(cur, signs):
    """The letters of one word as they are read."""
    if any(RTL.match(c[0]) for c in cur):
        units: list[list] = []
        for c in cur:                           # letters printed as one sign keep their own order
            if units and abs(units[-1][0][1] - c[1]) < .3 and abs(units[-1][0][3] - c[3]) < .3:
                units[-1].append(c)
            else:
                units.append([c])
        out, run = [], []
        for u in reversed(units):
            if u[0][0].isalnum() and not RTL.match(u[0][0]) or run and re.match(r"[.,/:%@_-]", u[0][0]):
                run.append(u)                   # numbers and Latin letters go from left to right
            else:
                tail = 0                        # a full stop after a number belongs to the sentence
                while tail < len(run) and not run[-1 - tail][0][0].isalnum():
                    tail += 1
                out += run[:len(run) - tail][::-1] + run[len(run) - tail:]
                run = []
                out.append(u)
        cur = [c for u in out + run[::-1] for c in u]
    elif len(cur) > 1 and cur[0][0] in ".):-،" and all(c[0].isdigit() for c in cur[1:]):
        cur = cur[1:] + cur[:1]                 # the number of a list: "1."
    for s in signs:                             # a vowel sign follows the letter under it
        mid = (s[1] + s[3]) / 2
        near = [k for k, c in enumerate(cur) if c[1] - .5 <= mid <= c[3] + .5 and not unicodedata.combining(c[0])]
        if near:
            k = near[-1]
            cur.insert(k + 1, (s[0],) + cur[k][1:6] + (cur[k][6], False, cur[k][8]))
    return cur


def _without_marks(cur, text, size):
    letters = [c for c in cur if c[0].isalpha()]
    small = sum(c[5] < 0.82 * size for c in letters)
    if small and len(letters) > 2 and all(c[0].isupper() for c in letters) and letters[0][5] >= 0.82 * size:
        return re.sub(r"[\d*†‡∗,]+$", "", text)        # small capitals, not superscripts
    return "".join(c[0] for c in cur if c[5] >= 0.82 * size)


def _read_drawings(page, width, height):
    view = _to_view(page, width, height)
    kinds = {raw.FPDF_PAGEOBJ_IMAGE: "image", raw.FPDF_PAGEOBJ_FORM: "form",
             raw.FPDF_PAGEOBJ_PATH: "path", raw.FPDF_PAGEOBJ_SHADING: "path"}
    out = []

    def add(o, inside, depth):
        k = kinds.get(o.type)
        if not k:
            return
        try:
            l, bt, r, tp = o.get_bounds()
            if inside:                          # an object inside another one: move its corners to the page
                pts = [inside.on_point(x, y) for x in (l, r) for y in (bt, tp)]
                l, r = min(p[0] for p in pts), max(p[0] for p in pts)
                bt, tp = min(p[1] for p in pts), max(p[1] for p in pts)
            x0, t, x1, b = view(l, bt, r, tp)
        except pdfium.PdfiumError:
            return
        x0, t, x1, b = max(x0, 0), max(t, 0), min(x1, width), min(b, height)
        w, h = x1 - x0, b - t
        if k == "form" and w * h > .4 * width * height and depth < 4:
            # Some files wrap the whole page in one object: what counts is inside it.
            try:
                own = o.get_matrix()
                own = own.multiply(inside) if inside else own
                n = raw.FPDFFormObj_CountObjects(o.raw)
                if 0 < n < 20000:
                    for i in range(n):
                        add(pdfium.PdfObject(raw.FPDFFormObj_GetObject(o.raw, i), page=o.page, pdf=o.pdf, level=depth), own, depth + 1)
                    return
            except (pdfium.PdfiumError, AttributeError, TypeError, ValueError):
                pass
        if w < 0 or h < 0 or (w < 1 and h < 1) or w * h > 0.85 * width * height:
            return
        if k in ("path", "image") and h < 2.5 and w > 25:
            k = "rule"
        out.append(Drawing(k, x0, t, x1, b))

    for o in page.get_objects(max_depth=1):
        add(o, None, 1)
    return out


def _make_lines(words: list[Word]) -> list[Line]:
    rows: list[list[Word]] = []
    for w in sorted(words, key=lambda a: ((a.top + a.bottom) / 2, a.x0)):
        mid = (w.top + w.bottom) / 2
        best = None
        for row in reversed(rows[-14:]):
            r = max(row, key=lambda a: a.size)
            if r.top < mid < r.bottom or w.top < (r.top + r.bottom) / 2 < w.bottom:
                best = row
                break
        (best.append(w) if best is not None else rows.append([w]))
    lines = []
    for row in rows:
        row.sort(key=lambda a: a.x0)
        seg = [row[0]]
        for k, w in enumerate(row[1:], 1):
            em = max(min(w.size, seg[-1].size), 6)
            label = len(seg) <= 2 and LABEL.match(" ".join(q.text for q in seg))
            number = len(seg) == 1 and re.match(r"^(\d{1,2}(\.\d+)*|[A-H](\.\d+)*)\.?$", seg[0].text) and w.text[:1].isupper() \
                and len(w.text) > 2 and seg[0].bold == w.bold
            twin = k + 1 < len(row) and LABEL.match(f"{w.text} {row[k + 1].text}") and row[k + 1].text[-1] in ".:"
            alone = re.fullmatch(r"[;:!?»]+", w.text) and seg[-1].text[-1:].isalnum()      # French puts a space before these
            code = w.look[:1] in ("c", "C") and seg[-1].look[-1:] == w.look[:1]
            if w.x0 - seg[-1].x1 > (3 if alone or label or number else 0.6 if twin else 1.7 if code else 0.95) * em:
                lines.append(Line(seg))
                seg = [w]
            else:
                seg.append(w)
        lines.append(Line(seg))
    return lines


def _find_gutter(pg: Page) -> float | None:
    """x position of the gap between two text columns, or None."""
    long = [a for a in pg.lines if len(a.text) > 18]
    if len(long) < 12:
        return None
    best = None
    for f in range(40, 61):
        x = pg.width * f / 100
        cross = sum(a.x0 < x < a.x1 for a in long)
        left = sum(a.x1 <= x for a in long)
        right = sum(a.x0 >= x for a in long)
        if min(left, right) >= 6 and cross <= 0.3 * len(long):
            key = (cross, abs(f - 50))
            if best is None or key < best[0]:
                best = (key, x)
    return best[1] if best else None
