"""A PDF as a Word file that looks like it: the same pages, letters, tables, colours and pictures, and all of it can be edited.

A page is read as things with a place: words with their font, lines, coloured fields, pictures. Lines that cross are tables. What stands
side by side without lines becomes columns, what stands on one line with gaps gets tab stops, the rest are paragraphs. Every distance is
written into the file, so Word puts each line where it was. What repeats on every page goes into the header and the footer.

All boxes are (x0, top, x1, bottom) in points from the top left corner. In the file: 20 twips are a point, and 12700 of the small units.
"""
from __future__ import annotations

import ctypes
import io
import re
import statistics
import zipfile
from collections import Counter
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw

from . import layout
from .arabic import RTL, is_rtl

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'
TOP = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CLEAN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
THIN, DPI = 2.6, 220
MATH = re.compile(layout.MATH_FONT.pattern + r"|katex|mathjax|cambria ?math", re.I)
BIG = re.compile(r"cmex|extension|esint|mt ?extra|(?:katex|mathjax)_?size", re.I)

# ---------- fonts ----------
KNOWN = {"arial": "Arial", "helvetica": "Arial", "liberationsans": "Arial", "arimo": "Arial", "nimbussans": "Arial", "nimbussanl": "Arial", "timesnewroman": "Times New Roman", "times": "Times New Roman", "liberationserif": "Times New Roman", "tinos": "Times New Roman", "nimbusrom": "Times New Roman", "termes": "Times New Roman",
         "calibri": "Calibri", "carlito": "Calibri", "cambria": "Cambria", "caladea": "Cambria", "georgia": "Georgia", "gelasio": "Georgia", "verdana": "Verdana", "dejavusans": "Verdana", "dejavuserif": "Georgia", "bitstreamvera": "Verdana", "newsreader": "Cambria", "playfair": "Georgia", "notosans": "Segoe UI", "notoserif": "Georgia", "tahoma": "Tahoma", "trebuchet": "Trebuchet MS", "garamond": "Garamond", "ebgaramond": "Garamond", "palatino": "Palatino Linotype", "bookantiqua": "Book Antiqua",
         "segoeui": "Segoe UI", "comicsans": "Comic Sans MS", "candara": "Candara", "constantia": "Constantia", "corbel": "Corbel", "consolas": "Consolas", "couriernew": "Courier New", "courier": "Courier New", "liberationmono": "Courier New", "centurygothic": "Century Gothic", "century": "Century Schoolbook", "franklingothic": "Franklin Gothic Book",
         "impact": "Impact", "bookmanoldstyle": "Bookman Old Style", "lucidaconsole": "Lucida Console", "lucidasans": "Lucida Sans Unicode", "aptos": "Aptos", "traditionalarabic": "Traditional Arabic", "simplifiedarabic": "Simplified Arabic", "sakkalmajalla": "Sakkal Majalla", "arabictypesetting": "Arabic Typesetting", "andalus": "Andalus",
         "amiri": "Traditional Arabic", "notonaskh": "Traditional Arabic", "cambriamath": "Cambria Math", "symbol": "Symbol", "gillsans": "Gill Sans MT", "rockwell": "Rockwell", "perpetua": "Perpetua", "baskerville": "Baskerville Old Face", "opensans": "Segoe UI", "roboto": "Arial", "lato": "Calibri", "sourcesans": "Calibri", "inter": "Arial", "montserrat": "Century Gothic"}
# Fonts that the program has a twin of, so that the width of a line can be worked out before Word sees it.
METRIC = {"Arial": "arimo", "Times New Roman": "tinos", "Calibri": "carlito", "Cambria": "caladea", "Georgia": "gelasio"}
# Signs of Symbol and Wingdings that stand before the points of a list.
SIGNS = {0xF0B7: "•", 0xF0A7: "▪", 0xF0D8: "➢", 0xF0FC: "✓", 0xF076: "❖", 0xF06F: "o", 0xF02D: "–", 0xF0A8: "□", 0xF06E: "■", 0xF071: "❑", 0xF0E0: "→", 0xF0F0: "⇨", 0xF0FE: "☑", 0xF0A3: "□", 0xF046: "☞", 0xF0B2: "◆", 0xF0A1: "○"}


@lru_cache(maxsize=512)
def family(name: str, flags=0) -> str:
    """The font of Windows for the one of the file."""
    n = re.sub(r"^[A-Z]{6}\+", "", name)
    k = re.sub(r"[^a-z]", "", re.split(r"[,-]", n)[0].lower())
    k = re.sub(r"(?:ps)?mt$|psmt$", "", k)
    if re.match(r"katex|mathjax|lmmath|cmmi|cmsy|cmex|msbm|msam", k):
        return "Times New Roman"
    if layout.CODE_FONT.search(n):
        return "Consolas" if "consol" in k else "Courier New"
    for x in sorted(KNOWN, key=len, reverse=True):
        if k.startswith(x) or len(x) > 5 and x in k:
            return KNOWN[x]
    if layout.CODE_FONT.search(n) or flags & 1:
        return "Courier New"
    if re.search(r"^(?:cm|sf|lm|ec|tc)[a-z]*ss|sans|gothic|grotesk|ui$", k):
        return "Arial"
    if re.match(r"(?:cm|sf|lm|ec|tc|nimbus|charter|utopia|minion|latinmodern)", k) or flags & 2:
        return "Times New Roman"
    return "Arial" if flags else "Times New Roman"


def wide(t: str, w, ink=False) -> float | None:
    """How wide Word will set these letters, or None for a font that nobody can measure here. ink: without the white beside the first and the last one."""
    from . import remake
    f = METRIC.get(w.font)
    if w.font in ("Courier New", "Consolas"):
        return (len(t) * (.6 if w.font == "Courier New" else .55) - .1 * ink) * w.size * (.65 if w.level else 1)
    if not f or RTL.search(t):
        return None
    try:
        if ink:
            a, _, b, _ = remake.font(f, int(w.bold), int(w.italic), 256).getbbox(t)
            return (b - a) / 256 * w.size * (.65 if w.level else 1)
        return remake.width(f, int(w.bold), int(w.italic), t) * w.size * (.65 if w.level else 1)
    except (OSError, ValueError):
        return None


# ---------- what a page holds ----------
class Word_:
    __slots__ = ("t", "x0", "top", "x1", "bottom", "base", "size", "font", "bold", "italic", "colour", "level", "under", "link", "math", "pic", "tex")

    def __init__(self, t, x0, top, x1, bottom, base, size, font="Arial", bold=False, italic=False, colour="000000", level="", under=False, link="", math=False):
        self.math, self.pic, self.tex = math, None, ""
        self.t, self.x0, self.top, self.x1, self.bottom, self.base, self.size, self.font, self.bold, self.italic, self.colour, self.level, self.under, self.link = t, x0, top, x1, bottom, base, size, font, bold, italic, colour, level, under, link

    @property
    def box(self):
        return (self.x0, self.top, self.x1, self.bottom)


class Line:
    """A straight line of the page. way: 'h' or 'v'; at: its place; a, b: from where to where."""
    __slots__ = ("way", "at", "a", "b", "w", "colour", "obj")

    def __init__(self, way, at, a, b, w, colour, obj=None):
        self.way, self.at, self.a, self.b, self.w, self.colour, self.obj = way, at, a, b, w, colour, obj

    @property
    def box(self):
        return (self.a, self.at, self.b, self.at) if self.way == "h" else (self.at, self.a, self.at, self.b)


class Thing:
    """kind: 'line' (words side by side), 'pic', 'rule', 'net' (a table with its cells)."""

    def __init__(self, kind, box, **k):
        self.kind, self.box = kind, tuple(box)
        self.x0, self.top, self.x1, self.bottom = self.box
        self.__dict__.update(k)


class Sheet:
    def __init__(self, n, w, h):
        self.n, self.w, self.h = n, w, h
        self.words, self.lines, self.fills, self.draws, self.pics = [], [], [], [], []
        self.items: list = []
        self.forms: list = []
        self.big: list = []                      # large signs of a formula that no word holds
        self.scan = False
        self.told: list = []                     # every word that was read, to count at the end what arrived
        self.drawn: list = []                    # the words that stand inside a picture or a formula


def _in(p, b, by=0.0) -> bool:
    return b[0] - by <= p[0] <= b[2] + by and b[1] - by <= p[1] <= b[3] + by


def _mid(b):
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def _area(b) -> float:
    return max(0, b[2] - b[0]) * max(0, b[3] - b[1])


def _both(a, b) -> float:
    return _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def _round(bs) -> tuple:
    bs = list(bs)
    return min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)


def _colour(o, fill=True) -> tuple[str, int]:
    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    ok = (raw.FPDFPageObj_GetFillColor if fill else raw.FPDFPageObj_GetStrokeColor)(o, r, g, b, a)
    if not ok:
        return "000000", 255
    see = [round(255 - (255 - v.value) * a.value / 255) for v in (r, g, b)] if 0 < a.value < 255 else [r.value, g.value, b.value]      # a colour one can see through, on white paper
    return "".join(f"{v:02X}" for v in see), a.value


def _objects(page, view, S: Sheet) -> list:
    """Lines, fields and drawings of the page, also those inside other objects. Gives the raw objects of the words that stand upright."""
    text = []

    def mul(a, b):
        return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])

    def matrix(o):
        m = raw.FS_MATRIX()
        raw.FPDFPageObj_GetMatrix(o, m)
        return m.a, m.b, m.c, m.d, m.e, m.f

    def path(o, up):
        m = mul(matrix(o), up)
        on = lambda x, y: view(*(q := (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])), *q)[:2]
        mode, stroke = ctypes.c_int(), ctypes.c_int()
        raw.FPDFPath_GetDrawMode(o, mode, stroke)
        x, y, w = ctypes.c_float(), ctypes.c_float(), ctypes.c_float()
        raw.FPDFPageObj_GetStrokeWidth(o, w)
        broad = w.value * abs(m[0] * m[3] - m[1] * m[2]) ** .5 or .5
        subs, bent = [], False
        for i in range(min(raw.FPDFPath_CountSegments(o), 4000)):
            s = raw.FPDFPath_GetPathSegment(o, i)
            kind = raw.FPDFPathSegment_GetType(s)
            raw.FPDFPathSegment_GetPoint(s, x, y)
            p = on(x.value, y.value)
            if kind == raw.FPDF_SEGMENT_MOVETO or not subs:
                subs.append([p])
            else:
                subs[-1].append(p)
            bent |= kind == raw.FPDF_SEGMENT_BEZIERTO
            if raw.FPDFPathSegment_GetClose(s) and len(subs[-1]) > 1 and subs[-1][0] != subs[-1][-1]:
                subs[-1].append(subs[-1][0])
        subs = [s for s in subs if len(s) > 1]
        if not subs:
            return
        fc, fa = _colour(o)
        sc, sa = _colour(o, False)
        box = _round((min(p[0] for p in s), min(p[1] for p in s), max(p[0] for p in s), max(p[1] for p in s)) for s in subs)
        if box[2] < 0 or box[3] < 0 or box[0] > S.w or box[1] > S.h:
            return
        straight = not bent and all(abs(a[0] - b[0]) < .6 or abs(a[1] - b[1]) < .6 for s in subs for a, b in zip(s, s[1:]))
        if not straight:
            if mode.value and fa > 8 or stroke.value and sa > 8:
                S.draws.append(Thing("draw", box, obj=o, white=(not mode.value or fc > "FAFAFA") and (not stroke.value or sc > "FAFAFA")))
            return
        if mode.value and fa > 8:
            for s in subs:
                b = (min(p[0] for p in s), min(p[1] for p in s), max(p[0] for p in s), max(p[1] for p in s))
                if b[3] - b[1] <= THIN < b[2] - b[0]:
                    if fc < "F8F8F8":
                        S.lines.append(Line("h", (b[1] + b[3]) / 2, b[0], b[2], max(b[3] - b[1], .25), fc, o))
                elif b[2] - b[0] <= THIN < b[3] - b[1]:
                    if fc < "F8F8F8":
                        S.lines.append(Line("v", (b[0] + b[2]) / 2, b[1], b[3], max(b[2] - b[0], .25), fc, o))
                elif _area(b) > 12 and len(s) in (4, 5):
                    S.fills.append(Thing("fill", b, colour=fc, alpha=fa, obj=o))
                elif _area(b) > 12:
                    S.draws.append(Thing("draw", b, obj=o, white=fc > "FAFAFA"))
        if stroke.value and sa > 8 and sc < "F8F8F8":
            for s in subs:
                for p, q in zip(s, s[1:]):
                    if abs(p[1] - q[1]) < .6 and abs(p[0] - q[0]) > 2:
                        S.lines.append(Line("h", (p[1] + q[1]) / 2, *sorted((p[0], q[0])), broad, sc, o))
                    elif abs(p[0] - q[0]) < .6 and abs(p[1] - q[1]) > 2:
                        S.lines.append(Line("v", (p[0] + q[0]) / 2, *sorted((p[1], q[1])), broad, sc, o))

    def add(o, up, deep):
        k = raw.FPDFPageObj_GetType(o)
        if k == raw.FPDF_PAGEOBJ_FORM:
            m = mul(matrix(o), up)
            for i in range(min(raw.FPDFFormObj_CountObjects(o), 20000)):
                if deep < 6:
                    add(raw.FPDFFormObj_GetObject(o, i), m, deep + 1)
        elif k == raw.FPDF_PAGEOBJ_TEXT:
            m = mul(matrix(o), up)
            p, q = view(0, 0, 0, 0)[:2], view(m[0], m[1], m[0], m[1])[:2]      # which way the letters run on the page as it is shown
            if abs(q[1] - p[1]) < .15 * (abs(q[0] - p[0]) or 1e-9):
                text.append(o)
            else:                                # words that stand on their side are kept as they look
                l, b, r, t = (ctypes.c_float() for _ in range(4))
                raw.FPDFPageObj_GetBounds(o, l, b, r, t)
                pts = [view(*(q := (up[0] * x + up[2] * y + up[4], up[1] * x + up[3] * y + up[5])), *q)[:2] for x in (l.value, r.value) for y in (b.value, t.value)]
                box = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
                if _area(box) > 1:
                    S.draws.append(Thing("draw", box, obj=o, white=False, turned=1))
        elif k == raw.FPDF_PAGEOBJ_PATH:
            path(o, up)
        elif k in (raw.FPDF_PAGEOBJ_IMAGE, raw.FPDF_PAGEOBJ_SHADING):
            if k == raw.FPDF_PAGEOBJ_IMAGE:
                m = mul(matrix(o), up)
                pts = [view(*(q := (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])), *q)[:2] for x in (0, 1) for y in (0, 1)]
            else:
                l, b, r, t = (ctypes.c_float() for _ in range(4))
                raw.FPDFPageObj_GetBounds(o, l, b, r, t)
                pts = [view(x, y, x, y)[:2] for x in (l.value, r.value) for y in (b.value, t.value)]
            box = (max(0, min(p[0] for p in pts)), max(0, min(p[1] for p in pts)), min(S.w, max(p[0] for p in pts)), min(S.h, max(p[1] for p in pts)))
            if box[2] - box[0] > 1 and box[3] - box[1] > 1:
                S.draws.append(Thing("draw", box, obj=o, white=False, image=k == raw.FPDF_PAGEOBJ_IMAGE))
    for i in range(raw.FPDFPage_CountObjects(page.raw)):
        add(raw.FPDFPage_GetObject(page.raw, i), (1, 0, 0, 1, 0, 0), 0)
    return text


def _words(pdf, page, i: int, view, S: Sheet) -> bool:
    """The words with their fonts and colours. True when they are printed, False for the hidden words behind a scan."""
    pg = layout.read_page(pdf, i)
    tp = page.get_textpage()
    h, n = tp.raw, tp.count_chars()
    L, R, B, T, ox, oy = (ctypes.c_double() for _ in range(6))
    buf, flags = ctypes.create_string_buffer(256), ctypes.c_int()
    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    at, told, extra, hidden, fonts = [], [], [], 0, {}
    ow = ctypes.c_float()

    def named(obj) -> str:
        """Files of “Print to PDF” hide the name of the font. The font itself still knows it."""
        f = raw.FPDFTextObj_GetFont(obj)
        key = ctypes.cast(f, ctypes.c_void_p).value if f else None
        if key not in fonts:
            fonts[key] = ""
            try:
                size_ = ctypes.c_size_t()
                raw.FPDFFont_GetFontData(f, None, 0, size_)
                if 0 < size_.value < 30_000_000:
                    b_ = (ctypes.c_uint8 * size_.value)()
                    raw.FPDFFont_GetFontData(f, b_, size_.value, size_)
                    from PIL import ImageFont
                    fonts[key] = " ".join(x for x in ImageFont.truetype(io.BytesIO(bytes(b_)), 20).getname() if x)
            except (OSError, ValueError, TypeError):
                pass
        return fonts[key]
    for k in range(n):
        u = raw.FPDFText_GetUnicode(h, k)
        if (u < 32 or 0xE000 <= u <= 0xF8FF) and raw.FPDFText_GetCharBox(h, k, L, R, B, T):      # a large bracket without a name
            ln = raw.FPDFText_GetFontInfo(h, k, buf, 256, flags)
            if BIG.search(buf.raw[:max(ln - 1, 0)].decode("utf8", "ignore")):
                S.big.append(view(L.value, B.value, R.value, T.value))
        if u in (0, 9, 10, 13, 32, 160) or raw.FPDFText_IsGenerated(h, k) == 1 or not raw.FPDFText_GetCharBox(h, k, L, R, B, T):
            continue
        box = view(L.value, B.value, R.value, T.value)
        raw.FPDFText_GetCharOrigin(h, k, ox, oy)
        o = view(ox.value, oy.value, ox.value, oy.value)
        ln = raw.FPDFText_GetFontInfo(h, k, buf, 256, flags)
        name = buf.raw[:max(ln - 1, 0)].decode("utf8", "ignore")
        ok = raw.FPDFText_GetFillColor(h, k, r, g, b, a)
        c = f"{r.value:02X}{g.value:02X}{b.value:02X}" if ok else "000000"
        obj = raw.FPDFText_GetTextObject(h, k)
        how = raw.FPDFTextObj_GetTextRenderMode(obj) if obj else 0
        ghost, bold = how == 3, None
        if obj and re.fullmatch(r"(?:CIDFont\+?F?\d*|F\d+|T\d+|)", re.sub(r"^[A-Z]{6}\+", "", name)):
            name = named(obj) or name
            bold = bool(re.search(r"bold|black|heavy", name, re.I))
        if how == 2 and raw.FPDFPageObj_GetStrokeWidth(obj, ow) and ow.value > .15:
            bold = True
        hidden += ghost
        fam = family(name, flags.value)
        lean = bool(flags.value & 64) or bool(re.search(r"ital|obliq|cmti|cmsl|slant|-it\b|sfti", name, re.I))
        at.append(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
        told.append((fam, c, round(o[1], 2), lean, name, bold, box, chr(u) if u < 0x110000 else ""))
        if u in SIGNS or 0xF000 <= u <= 0xF0FF and re.search(r"wingdings|symbol", name, re.I):
            m = raw.FS_MATRIX()
            raw.FPDFText_GetMatrix(h, k, m)
            size = raw.FPDFText_GetFontSize(h, k) * ((m.c ** 2 + m.d ** 2) ** .5 or 1)
            extra.append(Word_(SIGNS.get(u, "•"), box[0], o[1] - .72 * size, max(box[2], box[0] + .3 * size), o[1] + .18 * size, o[1], size, "Segoe UI Symbol" if SIGNS.get(u, "•") not in "•▪–o" else "Arial", colour=c))
    P = np.array(at) if at else np.zeros((0, 2))
    links = _links(page, tp, view)
    def whole():
        for w in (w for l in pg.lines for w in l.words):
            if re.match("[\u239b-\u23ae]", w.text) and len(w.text) > 1:      # a piece of a tall brace, and the letter behind it
                m = min(w.x1, w.x0 + .45 * w.size)
                yield replace(w, text=w.text[0], x1=m, level="")
                yield replace(w, text=w.text[1:], x0=m, level="")
            else:
                yield w
    for w in whole():
        inside = np.flatnonzero((P[:, 0] > w.x0 - .5) & (P[:, 0] < w.x1 + .5) & (P[:, 1] > w.top - .15 * w.size) & (P[:, 1] < w.bottom + .15 * w.size)) if len(P) else []
        mine = [told[k] for k in inside]
        mine = [m for m in mine if m[7] in w.text] or mine
        top = lambda j, d: Counter(m[j] for m in mine).most_common(1)[0][0] if mine else d
        base = statistics.median(m[2] for m in mine) if mine else w.bottom - .18 * w.size
        level = w.level[:1] if w.level and len(set(w.level)) == 1 and w.level[0] in "^_" else ""
        heavy = top(5, None)
        W = Word_(w.text, w.x0, w.top, w.x1, w.bottom, base, w.size, top(0, "Arial"), w.bold if heavy is None else heavy, top(3, False), top(1, "000000"), level, link=next((l for b_, l in links if _in(_mid(w.box if hasattr(w, "box") else (w.x0, w.top, w.x1, w.bottom)), b_, 1)), ""))
        W.math = any(MATH.search(m[4]) for m in mine)
        W.tex = "big" if any(BIG.search(m[4]) for m in mine) else ""
        t = re.fullmatch(r"(.*\w.*?)([.,;:)\]»]+)", w.text)      # a comma behind a bold word is seldom bold itself
        if t and len(mine) > 1 and not RTL.search(w.text):
            how_ = lambda m: (m[0], bool(re.search(r"bold|black|heavy|-bd|cmbx", m[4], re.I)) or bool(m[5]))
            tail = max((m for m in mine if m[7] == w.text[-1]), key=lambda m: m[6][0], default=None)
            if tail and how_(tail) != (W.font, W.bold) and sum(how_(m) == how_(tail) for m in mine) <= len(t[2]):
                cut = min(m[6][0] for m in mine if m[7] in t[2] and how_(m) == how_(tail))
                D = Word_(t[2], cut, W.top, W.x1, W.bottom, W.base, W.size, how_(tail)[0], how_(tail)[1], tail[3], tail[1], link=W.link, math=W.math)
                D.pic = tail[6]
                S.words.append(D)
                W.t, W.x1 = t[1], cut - .05
                w = replace(w, text=t[1], level=w.level[:len(t[1])])
        if mine:
            W.pic = _round([m[6] for m in mine if abs(m[2] - base) < .08 * w.size] or [m[6] for m in mine])      # the ink, for formulas
        S.words += _parted(W, w.level)
    S.words += [e for e in extra if not any(_in(_mid(e.box), w.box) for w in S.words)]
    tp.close()
    return hidden < .5 * max(1, n) or n < 5


def _parted(W: Word_, level: str) -> list:
    """“1er” with a raised “er” is two pieces."""
    if W.level or not level or len(level) != len(W.t) or not re.search(r"[\^_]", level) or RTL.search(W.t):
        return [W]
    out, x, step = [], W.x0, (W.x1 - W.x0) / len(W.t)
    for m in re.finditer(r"(.)\1*", level):
        w = Word_(W.t[m.start():m.end()], x, W.top, x + step * len(m[0]), W.bottom, W.base, W.size, W.font, W.bold, W.italic, W.colour, m[1] if m[1] in "^_" else "", link=W.link)
        x = w.x1
        out.append(w)
    return out


def _links(page, tp, view) -> list:
    out, pos, link = [], ctypes.c_int(0), raw.FPDF_LINK()
    while len(out) < 400 and raw.FPDFLink_Enumerate(page.raw, pos, link):
        act = raw.FPDFLink_GetAction(link)
        if not act or raw.FPDFAction_GetType(act) != raw.PDFACTION_URI:
            continue
        n = raw.FPDFAction_GetURIPath(page.pdf.raw, act, None, 0)
        b = ctypes.create_string_buffer(n)
        raw.FPDFAction_GetURIPath(page.pdf.raw, act, b, n)
        r = raw.FS_RECTF()
        if raw.FPDFLink_GetAnnotRect(link, r) and re.match(rb"(?:https?|mailto):", b.value):
            out.append((view(r.left, r.bottom, r.right, r.top), b.value.decode("utf8", "ignore")))
    return out


def _flat(page) -> bool:
    """Notes, stamps and filled-in forms lie above the page. They are pressed into it, so that they are read like the rest."""
    n = raw.FPDFPage_GetAnnotCount(page.raw)
    for k in range(min(n, 300)):
        a = raw.FPDFPage_GetAnnot(page.raw, k)
        kind = raw.FPDFAnnot_GetSubtype(a)
        raw.FPDFPage_CloseAnnot(a)
        if kind not in (raw.FPDF_ANNOT_LINK, raw.FPDF_ANNOT_POPUP):
            return raw.FPDFPage_Flatten(page.raw, raw.FLAT_NORMALDISPLAY) == raw.FLATTEN_SUCCESS
    return False


def read(pdf, i: int) -> Sheet:
    page = pdf[i]
    if _flat(page):
        page.close()
        page = pdf[i]
    w, h = page.get_size()
    S, view = Sheet(i, w, h), layout._to_view(page, w, h)
    text = _objects(page, view, S)
    shown = _words(pdf, page, i, view, S)
    S.told = [w.t for w in S.words]
    S.scan = any(_area(d.box) > .6 * w * h for d in S.draws if getattr(d, "image", False)) and (not shown or len(S.words) < 4)
    if not S.scan:
        _arrange(page, S, text)
    page.close()
    if max(w, h) > 1580:                         # Word knows no paper longer than 22 inches
        _scaled(S, 1190 / max(w, h))
    return S


def _scaled(S: Sheet, k: float) -> None:
    seen = set()

    def go(i):
        if id(i) in seen:
            return
        seen.add(id(i))
        if isinstance(i, Word_):
            i.x0, i.top, i.x1, i.bottom, i.base, i.size = (k * v for v in (i.x0, i.top, i.x1, i.bottom, i.base, i.size))
            if isinstance(i.pic, Thing):
                go(i.pic)
            return
        i.box = tuple(k * v for v in i.box)
        i.x0, i.top, i.x1, i.bottom = i.box
        if hasattr(i, "w"):
            i.w = k * i.w
        for n in ("xs", "ys"):
            if hasattr(i, n):
                setattr(i, n, [k * v for v in getattr(i, n)])
        for c in getattr(i, "cells", []):
            c.edge = {n: (k * e[0], e[1]) if e else None for n, e in c.edge.items()}
            go(c)
        for x in getattr(i, "items", []):
            go(x)
    for i in S.items:
        go(i)
    S.w, S.h = k * S.w, k * S.h


# ---------- a photographed page ----------
def _traced(items: list, box, k=DPI / 72):
    """Small drawings that were traced, as a picture with nothing behind it."""
    from PIL import Image, ImageDraw
    w, h, up = max(1, round((box[2] - box[0]) * k)), max(1, round((box[3] - box[1]) * k)), 3
    im = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    for i in items:
        mask = np.zeros((h * up, w * up), bool)
        for sub in re.findall(r"M[^M]+", i["d"]):
            pts, at = [], None
            for c, v in re.findall(r"([MLCZz])([^MLCZz]*)", sub):
                n = [float(x) for x in re.findall(r"-?\d+\.?\d*", v)]
                q = list(zip(n[::2], n[1::2]))
                if c == "C":
                    for a, b, d in zip(q[::3], q[1::3], q[2::3]):
                        pts += [tuple((1 - t) ** 3 * at[j] + 3 * (1 - t) ** 2 * t * a[j] + 3 * (1 - t) * t * t * b[j] + t ** 3 * d[j] for j in (0, 1)) for t in (.2, .4, .6, .8, 1)]
                        at = d
                elif q:
                    pts += q
                    at = q[-1]
            if len(pts) > 2:
                one = Image.new("1", (w * up, h * up))
                ImageDraw.Draw(one).polygon([((x - box[0]) * k * up, (y - box[1]) * k * up) for x, y in pts], fill=1)
                mask ^= np.asarray(one)
        soft = Image.fromarray((mask * 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)
        im.paste(Image.new("RGBA", (w, h), i.get("fill") or "#000000"), (0, 0), soft)
    return im


def from_photo(S: Sheet, im, model: dict) -> bool:
    """A page that the eyes have rebuilt, as the same things that a printed page has. False when they saw only one picture."""
    import base64
    items = [i for i in model["items"] if i.get("layer") != "notes"]
    texts = [i for i in items if i["type"] == "text"]
    if sum(len(r.get("t", "")) for i in texts for l in i["lines"] for r in l["runs"]) < 20:
        return False
    k = min(S.w / model["w"], S.h / model["h"])
    dx = (S.w - k * model["w"]) / 2
    X, Y = lambda v: dx + k * v, lambda v: k * v
    colour = lambda c, d="000000": (c or "#" + d).lstrip("#").upper()[:6]
    for i in texts:
        for l in i["lines"]:
            bits = []                            # words with their look; a formula is one word
            for r in l["runs"]:
                bits += [(None, r)] if "f" in r else [(t, r) for t in r["t"].split()]
            if not bits:
                continue
            at = l.get("at") or []
            if len(at) != len(bits):             # the places are not known: the words share the line by their length
                long = [len(t) + 1 if t else 6 for t, _ in bits]
                x, at = l["x"], []
                for n in long:
                    step = l["w"] * n / sum(long)
                    at.append([x, 0, x + step * n / (n + .5)])
                    x += step
            size = i["size"] * k
            for (t, r), a in zip(bits, at):
                base = Y(l["y"])
                w = Word_(t or "\ufffc", X(a[0]), base - .72 * size, X(a[2]), base + .18 * size, base, size, family(i.get("font", "")), bool(r.get("b")), bool(r.get("i")), colour(r.get("c") or i.get("colour")), under=bool(r.get("u")))
                if t is None:
                    up, low = (r.get("h") or [size, .3 * size])[:2]
                    w.top, w.bottom, w.tex = base - k * up, base + k * abs(low), (r["f"], r.get("s", 1))
                    f = im.width / model["w"]
                    w.pic = Thing("pic", w.box, whole=True, objs=[], under=False)
                    crop = im.crop((int(a[0] * f), int((l["y"] - up) * f), max(int(a[0] * f) + 2, int(a[2] * f)), max(int((l["y"] - up) * f) + 2, int((l["y"] + abs(low)) * f))))
                    b = io.BytesIO()
                    crop.convert("RGB").save(b, "PNG")
                    w.pic.data = b.getvalue()
                    S.forms.append(w)
                S.words.append(w)
    for i in items:
        if i["type"] == "table":
            c, sw = colour(i.get("stroke")), max(.5, k * i.get("sw", .8))
            xs, ys = [X(i["x"] + v) for v in i["xs"]], [Y(i["y"] + v) for v in i["ys"]]
            for r0, c0, r1, c1 in i["cells"]:
                S.lines += [Line("h", ys[r], xs[c0], xs[c1], sw, c) for r in (r0, r1)] + [Line("v", xs[q], ys[r0], ys[r1], sw, c) for q in (c0, c1)]
        elif i["type"] == "rect":
            b = (X(i["x"]), Y(i["y"]), X(i["x"] + i["w"]), Y(i["y"] + i["h"]))
            if i.get("fill"):
                S.fills.append(Thing("fill", b, colour=colour(i["fill"]), alpha=255, obj=None))
            if i.get("stroke"):
                c, sw = colour(i["stroke"]), max(.5, k * i.get("sw", .8))
                S.lines += [Line("h", b[1], b[0], b[2], sw, c), Line("h", b[3], b[0], b[2], sw, c), Line("v", b[0], b[1], b[3], sw, c), Line("v", b[2], b[1], b[3], sw, c)]
        elif i["type"] == "line":
            way = "h" if abs(i["y1"] - i["y0"]) < abs(i["x1"] - i["x0"]) else "v"
            a, b = (X(i["x0"]), X(i["x1"])) if way == "h" else (Y(i["y0"]), Y(i["y1"]))
            S.lines.append(Line(way, Y(i["y0"]) if way == "h" else X(i["x0"]), min(a, b), max(a, b), max(.4, k * i.get("sw", .8)), colour(i.get("stroke"))))
    drawn = [i for i in items if i["type"] == "path" and i.get("box")]
    for g in _groups([i["box"] for i in drawn], 2.5):
        box = _round(drawn[j]["box"] for j in g)
        b = io.BytesIO()
        _traced([drawn[j] for j in g], box).save(b, "PNG")
        S.pics.append(Thing("pic", (X(box[0]), Y(box[1]), X(box[2]), Y(box[3])), under=False, whole=False, data=b.getvalue()))
    for i in items:
        if i["type"] == "image" and "," in str(i.get("src")):
            b = (X(i["x"]), Y(i["y"]), X(i["x"] + i["w"]), Y(i["y"] + i["h"]))
            S.pics.append(Thing("pic", b, under=any(_in(_mid(w.box), b) for w in S.words), whole=False, data=_png(base64.b64decode(i["src"].split(",", 1)[1]))))
    _lines_only(S)
    S.scan = False
    return True


def _png(data: bytes) -> bytes:
    """Word takes PNG and JPEG for sure."""
    if data[:2] == b"\xff\xd8" or data[:4] == b"\x89PNG":
        return data
    from PIL import Image
    b = io.BytesIO()
    Image.open(io.BytesIO(data)).save(b, "PNG")
    return b.getvalue()


def _lines_only(S: Sheet) -> None:
    """Tables, fields and rules of a page whose pictures are cut out already."""
    lines, used, nets = _join(S.lines), set(), []
    for g in _nets(lines):
        if t := _table(g, S.fills):
            if len(t.cells) == 1 and not any(_in(_mid(w.box), t.box, -4) for w in S.words) and any(_both(p.box, t.box) for p in S.pics):      # a figure of geometry
                used.update(id(l) for l in g)
                S.pics += [Thing("pic", (l.a, l.at - l.w / 2, l.b, l.at + l.w / 2) if l.way == "h" else (l.at - l.w / 2, l.a, l.at + l.w / 2, l.b), whole=False, under=False, loose=1, data=_plain(l.colour)) for l in g]
                continue
            nets.append(t)
            used.update(id(l) for l in g)
    nets += [_field(f) for f in S.fills if not any(_both(f.box, t.box) > .85 * _area(f.box) for t in nets)]
    rules = _rules(S, [l for l in lines if id(l) not in used])
    for p in S.pics:
        if not hasattr(p, "data"):
            p.data = _plain(p.colour)
    S.items = _nest([*S.pics, *rules], S.words, nets)


def _plain(colour: str) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (4, 4), "#" + colour).save(b, "PNG")
    return b.getvalue()


# ---------- tables, pictures and rules ----------
def _nets(lines: list) -> list:
    """Lines that touch each other, as groups."""
    H, V = [l for l in lines if l.way == "h"], [l for l in lines if l.way == "v"]
    up = list(range(len(H) + len(V)))

    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    for i, h in enumerate(H):
        for j, v in enumerate(V):
            if h.a - 2.5 <= v.at <= h.b + 2.5 and v.a - 2.5 <= h.at <= v.b + 2.5:
                up[root(i)] = root(len(H) + j)
    groups: dict = {}
    for i, l in enumerate(H + V):
        groups.setdefault(root(i), []).append(l)
    return list(groups.values())


def _near(vals, gap=2.2) -> list[float]:
    out: list = []
    for v in sorted(vals):
        if out and v - out[-1][-1] <= gap:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g) / len(g) for g in out]


def _join(lines: list) -> list:
    """Pieces of one line that follow each other, and lines that lie on top of each other, are one."""
    out: list = []
    for l in sorted(lines, key=lambda l: (l.way, round(l.at, 0), l.a)):
        p = next((p for p in out[-12:] if p.way == l.way and abs(p.at - l.at) < 1.1 and l.a <= p.b + 1.5 and l.b >= p.a - 1.5 and p.colour == l.colour), None)
        if p:
            p.a, p.b, p.w = min(p.a, l.a), max(p.b, l.b), max(p.w, l.w)
            p.obj = [*p.obj, l.obj]
        else:
            out.append(Line(l.way, l.at, l.a, l.b, l.w, l.colour, [l.obj]))
    return out


def _table(g: list, fills: list) -> Thing | None:
    """A net of lines as a table: its columns, its rows, and the cells that are joined."""
    xs, ys = _near([l.at for l in g if l.way == "v"]), _near([l.at for l in g if l.way == "h"])
    if len(xs) < 2 or len(ys) < 2 or len(xs) > 62 or min(b - a for a, b in zip(xs, xs[1:])) < 3 or min(b - a for a, b in zip(ys, ys[1:])) < 3:
        return None
    H, V = [l for l in g if l.way == "h"], [l for l in g if l.way == "v"]
    # the line between two cells, or nothing
    side = lambda r, x: next((l for l in V if abs(l.at - xs[x]) < 2.3 and l.a <= (ys[r] + ys[r + 1]) / 2 <= l.b), None)
    over = lambda y, c: next((l for l in H if abs(l.at - ys[y]) < 2.3 and l.a <= (xs[c] + xs[c + 1]) / 2 <= l.b), None)
    R, C = len(ys) - 1, len(xs) - 1
    own, cells = [[-1] * C for _ in range(R)], []
    for r in range(R):
        for c in range(C):
            if own[r][c] >= 0:
                continue
            c1 = c
            while c1 + 1 < C and own[r][c1 + 1] < 0 and not side(r, c1 + 1):
                c1 += 1
            r1 = r
            while r1 + 1 < R and not any(over(r1 + 1, k) for k in range(c, c1 + 1)) and all(own[r1 + 1][k] < 0 for k in range(c, c1 + 1)) and not any(side(r1 + 1, k) for k in range(c + 1, c1 + 1)):
                r1 += 1
            for a in range(r, r1 + 1):
                for b in range(c, c1 + 1):
                    own[a][b] = len(cells)
            box = (xs[c], ys[r], xs[c1 + 1], ys[r1 + 1])
            edge = {"top": over(r, c), "bottom": over(r1 + 1, c), "left": side(r, c), "right": side(r, c1 + 1)}
            tint = next((f for f in reversed(fills) if _both(f.box, box) > .7 * _area(box)), None)
            cells.append(Thing("cell", box, r=r, c=c, r1=r1, c1=c1, edge={k: (l.w, l.colour) if l else None for k, l in edge.items()}, fill=tint.colour if tint else "", items=[]))
    return Thing("net", (xs[0], ys[0], xs[-1], ys[-1]), xs=xs, ys=ys, cells=cells, lines=g)


def _groups(boxes: list, gap=3.0) -> list[list[int]]:
    """Boxes that touch, together."""
    left, out = list(range(len(boxes))), []
    while left:
        g, todo = [], [left.pop(0)]
        while todo:
            i = todo.pop()
            g.append(i)
            a = boxes[i]
            near = [j for j in left if a[0] - gap <= boxes[j][2] and boxes[j][0] <= a[2] + gap and a[1] - gap <= boxes[j][3] and boxes[j][1] <= a[3] + gap]
            for j in near:
                left.remove(j)
            todo += near
        out.append(g)
    return out


def _arrange(page, S: Sheet, text: list) -> None:
    fills = []
    for n, f in enumerate(S.fills):
        if f.colour >= "FAFAFA" or _area(f.box) >= .8 * S.w * S.h:
            continue
        over = next((w for w in S.fills[n + 1:] if w.colour >= "FAFAFA" and _both(w.box, f.box) > .5 * _area(f.box)), None)
        if over:                                 # a white field lies on it: only its edge is seen
            if _both(over.box, f.box) < .995 * _area(f.box):
                S.pics.append(Thing("pic", f.box, whole=False, objs=[f.obj, over.obj], under=True))
            continue
        fills.append(f)
    lines = _join(S.lines)
    used, nets = set(), []
    bent = [d for d in S.draws if not getattr(d, "image", False)]
    for g in _nets(lines):
        box = _round(l.box for l in g)
        mess = [d for d in bent if _both(d.box, box) > .8 * max(_area(d.box), 1)]
        if len(mess) > 5 and sum(_in(_mid(w.box), box) for w in S.words) < 4 * len(g):      # the frame and the scale of a chart
            continue
        t = _table(g, fills)
        if t and len(t.cells) == 1 and not any(_in(_mid(w.box), box, -4) for w in S.words) and any(_both(d.box, (box[0] - 3, box[1] - 3, box[2] + 3, box[3] + 3)) for d in bent if not d.white):
            continue                             # a figure of geometry
        if t and (len(t.cells) > 1 or box[3] - box[1] > 9 and box[2] - box[0] > 9):
            nets.append(t)
            used.update(id(l) for l in g)
    # boxes that slanting lines or arrows join are a diagram, and stay one drawing
    small = [t for t in nets if len(t.cells) < 5]
    joins = [d for d in bent if not d.white]
    sets = _groups([t.box for t in small] + [d.box for d in joins], 3.5)
    for g in sets:
        inside = [small[k] for k in g if k < len(small)]
        if len(inside) > 1 and any(k >= len(small) for k in g):
            box = _round([t.box for t in inside] + [joins[k - len(small)].box for k in g if k >= len(small)])
            box = (box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1)
            gone = [w for w in S.words if _in(_mid(w.box), box)]
            S.drawn += [w.t for w in gone]
            S.words = [w for w in S.words if w not in gone]
            S.pics.append(Thing("pic", box, whole=True, objs=[], under=False))
            nets = [t for t in nets if not (_both(t.box, box) > .9 * _area(t.box))]
            for l in lines:
                if _in(_mid(l.box), box):
                    used.add(id(l))
            S.draws = [d for d in S.draws if not _both(d.box, box) > .9 * max(_area(d.box), .01)]
            fills = [f for f in fills if not _both(f.box, box) > .9 * _area(f.box)]
    rest = [l for l in lines if id(l) not in used]
    # drawings, with the straight lines that touch them
    draws = [d for d in S.draws if not d.white]
    if len(draws) > 1500:
        draws = [Thing("draw", _round(d.box for d in draws), obj=None, white=False)]
    boxes = [d.box for d in draws] + [l.box for l in rest]
    for g in _groups(boxes, 1.5):
        if not any(k < len(draws) for k in g):
            continue
        box = _round(boxes[k] for k in g)
        box = (max(0, box[0] - .6), max(0, box[1] - .6), min(S.w, box[2] + .6), min(S.h, box[3] + .6))
        real = [draws[k] for k in g if k < len(draws)]
        strokes = [k for k in g if k >= len(draws)]
        used.update(id(rest[k - len(draws)]) for k in strokes)
        if len(real) + len(strokes) > 3 and not any(getattr(d, "image", False) for d in real) and _area(box) < .4 * S.w * S.h:      # the names of its points
            near = [w for w in S.words if len(w.t) < 3 and (w.italic or w.math or w.t.isupper()) and _in(_mid(w.box), box, 15) and not _in(_mid(w.box), box)]
            box = _round([box, *(w.box for w in near)])
        inside = [w for w in S.words if _in(_mid(w.box), box)]
        photo = any(getattr(d, "image", False) for d in real)
        ground = _area(box) > .45 * S.w * S.h                                   # what lies under the whole page
        full = sum(_area(w.box) for w in inside) / max(1, _area(box))
        whole = bool(inside) and not ground and any(getattr(d, "turned", 0) for d in real) or bool(inside) and not ground and (len(real) + len(strokes) > 6 and full < .45 or photo and full < .3)      # a chart, a logo: its words belong to it
        S.pics.append(Thing("pic", box, whole=whole, objs=[d.obj for d in real if d.obj] + [o for k in strokes for o in rest[k - len(draws)].obj], under=bool(inside) and not whole or ground))
        if whole:
            gone = {id(w) for w in inside}
            S.drawn += [w.t for w in inside]
            S.words = [w for w in S.words if id(w) not in gone]
    # two pictures that lie on each other are one, unless one is the ground of the page
    # a coloured field that is no cell is a small table of its own, with one cell
    for f in sorted(fills, key=lambda f: -_area(f.box)):
        if any(_both(f.box, t.box) > .85 * _area(f.box) and (any(_both(f.box, c.box) > .7 * _area(c.box) for c in t.cells) or _area(f.box) < 40) for t in nets) or any(_both(f.box, p.box) > .9 * _area(f.box) and p.whole for p in S.pics):
            continue
        if f.bottom - f.top < 4 or f.x1 - f.x0 < 4:                             # a short thick bar
            S.pics.append(Thing("pic", f.box, whole=False, objs=[f.obj], under=False))
            continue
        nets.append(_field(f))
    lines = _formulas(S, lines, used)
    _unread(S)
    # lines under words, and rules on their own
    rules = _rules(S, [l for l in lines if id(l) not in used])
    _cut(page, S, text, nets)
    S.items = _nest([*S.pics, *rules], S.words, nets)


def _field(f) -> Thing:
    return Thing("net", f.box, xs=[f.x0, f.x1], ys=[f.top, f.bottom], lines=[], cells=[Thing("cell", f.box, r=0, c=0, r1=0, c1=0, edge=dict.fromkeys(("top", "bottom", "left", "right")), fill=f.colour, items=[])])


def _rules(S: Sheet, lines: list) -> list:
    """A line right under words underlines them. The others stand on their own."""
    rules = []
    for l in lines:
        if l.way == "v":
            S.pics.append(Thing("pic", (l.at - max(l.w, .6), l.a, l.at + max(l.w, .6), l.b), whole=False, objs=l.obj, under=False, colour=l.colour))
            continue
        on = [w for w in S.words if w.x0 >= l.a - 2.5 and w.x1 <= l.b + 2.5 and -.05 * w.size <= l.at - w.base <= .3 * w.size]
        if not on:                               # drawn lower, but just as long as the words
            on = [w for w in S.words if w.x0 >= l.a - 1.5 and w.x1 <= l.b + 1.5 and 0 <= l.at - w.base <= .95 * w.size]
            on = on if on and abs(min(w.x0 for w in on) - l.a) < 2 and abs(max(w.x1 for w in on) - l.b) < 2 else []
        if on and sum(w.x1 - w.x0 for w in on) > .55 * (l.b - l.a):
            for w in on:
                w.under = True
        else:
            rules.append(Thing("rule", (l.a, l.at - l.w / 2, l.b, l.at + l.w / 2), w=l.w, colour=l.colour))
    return rules


MATHY = re.compile(r"[\d.,;:=+\-−–×÷±/|()\[\]{}<>≤≥≠∈∞→·•*′'!^_~∼√∑∫∏∂∇∀∃⇒⇔]+|lim|sup|inf|max|min|log|ln|sin|cos|tan|exp|det|dx|dt")


def _formulas(S: Sheet, lines: list, used: set) -> list:
    """Fractions, roots, big brackets and arrows over letters: what is built in two storeys cannot be written as a line of letters. It is taken as one piece."""
    ink = lambda w: w.pic if isinstance(w.pic, tuple) else w.box
    seeds: list = []
    for l in lines:
        if l.way != "h" or id(l) in used or l.b - l.a > 260:
            continue
        near = [w for w in S.words if w.x0 > l.a - 4 and w.x1 < l.b + 4 and l.a - 1 < (w.x0 + w.x1) / 2 < l.b + 1]
        up, low = [w for w in near if 0 < l.at - w.base < 1.1 * w.size], [w for w in near if .45 * w.size < w.base - l.at < 1.6 * w.size]
        going = lambda part: any(o not in near and abs(o.base - w.base) < 1 and max(o.x0 - w.x1, w.x0 - o.x1) < .5 * w.size for w in part for o in S.words)      # a line of text that goes on beside it
        if up and low and not going(up) and not going(low) and len(up) + len(low) < 40 and max(w.x1 for w in up + low) - min(w.x0 for w in up + low) > .4 * (l.b - l.a) and all(w.base - l.at > .3 * w.size or w in up for w in near if abs(w.base - l.at) < w.size):
            seeds.append((_round([l.box, *map(ink, up), *map(ink, low)]), [l]))
    for w in S.words:
        if w.tex == "big":
            seeds.append((ink(w), []))
            continue
        a = ink(w)
        same = lambda o: o is not w and min(a[2], ink(o)[2]) - max(a[0], ink(o)[0]) > .4 * min(a[2] - a[0], ink(o)[2] - ink(o)[0])
        if w.math and a[3] - a[1] < .58 * w.size and re.fullmatch(r"[→←↔⇀⃗−¯‾ˆ^~˜˙¨ˇ˘_\\-]+", w.t):      # an arrow or a hat over letters
            under = [o for o in S.words if same(o) and -.3 * o.size < ink(o)[1] - a[3] < .45 * o.size]
            if under:
                seeds.append((_round([a, *map(ink, under)]), []))
        elif re.fullmatch(r"lim|max|min|sup|inf|arg ?max|arg ?min|[∑∏⋃⋂]", w.t):       # what stands under “lim”
            low = [o for o in S.words if o.size < .9 * w.size and .3 * w.size < o.base - w.base < 1.3 * w.size and o.x1 > a[0] - w.size and o.x0 < a[2] + w.size]
            if low:
                seeds.append((_round([a, *map(ink, low)]), []))
    seeds += [(b, []) for b in S.big]
    for p in S.pics[:]:                          # a root drawn over its letters
        on = [w for w in S.words if _in(_mid(ink(w)), p.box, 1)]
        if not p.whole and p.bottom - p.top < 60 and p.x1 - p.x0 < 300 and on and all(w.math or MATHY.fullmatch(w.t) for w in on):
            seeds.append((_round([p.box, *map(ink, on)]), []))
            S.pics.remove(p)
    if not seeds:
        for w in S.words:
            w.tex = ""
        return lines
    boxes = [b for b, _ in seeds]
    for w in S.words:                            # a tall brace is printed in pieces
        if re.fullmatch(r"[\u239b-\u23ae]+", w.t):
            boxes += [_round([ink(w), ink(o)]) for o in S.words if o is not w and re.fullmatch(r"[\u239b-\u23ae]+", o.t) and abs(ink(o)[0] - ink(w)[0]) < 3 and 0 <= ink(o)[1] - ink(w)[1] < 40]
    size = statistics.median(w.size for w in S.words)
    while True:
        broad = [(b[0] - .42 * size, b[1], b[2] + .42 * size, b[3]) for b in boxes]
        boxes = [_round(boxes[k] for k in g) for g in _groups(broad, .8)]
        grown = False
        for n, b in enumerate(boxes):
            for w in S.words:
                i = ink(w)
                if i[0] >= b[0] - .3 and i[2] <= b[2] + .3 and i[1] >= b[1] - .3 and i[3] <= b[3] + .3 or b[2] - b[0] > 420:
                    continue
                over = min(b[3], i[3]) - max(b[1], i[1])
                side = max(b[0] - i[2], i[0] - b[2])
                if over > .35 * (i[3] - i[1]) and side < .62 * size and (w.math or MATHY.fullmatch(w.t) or w.italic and len(w.t) < 4 or side < .1 * size and len(w.t) < 3 or side < -1 and over > .9 * (i[3] - i[1])):
                    boxes[n] = b = _round([b, i])
                    grown = True
        if not grown:
            break
    gone, bars = set(), set()
    for b in boxes:
        mine = [w for w in S.words if _in(_mid(ink(w)), b, .4)]
        if not mine or b[3] - b[1] < 2:
            continue
        whole = (b[0] - .8, b[1] - .8, b[2] + .8, b[3] + .8)
        beside = [w for w in S.words if w not in mine and b[1] < w.base < b[3] + 2 and max(b[0] - w.x1, w.x0 - b[2]) < 45 and abs(w.size - size) < 2]
        base = min(beside, key=lambda w: max(b[0] - w.x1, w.x0 - b[2])).base if beside else next((w.base for w in mine if "=" in w.t), (b[1] + b[3]) / 2 + .25 * size)
        F = Word_("\ufffc", whole[0], whole[1], whole[2], whole[3], base, size, mine[0].font, colour="000000")
        F.pic = Thing("pic", whole, whole=True, objs=[], under=False)
        F.tex = " ".join(w.t for w in mine)
        gone |= {id(w) for w in mine}
        S.drawn += [w.t for w in mine]
        bars |= {id(l) for l in lines if l.way == "h" and _in(_mid(l.box), whole)}
        S.words.append(F)
        S.forms.append(F)
    S.words = [w for w in S.words if id(w) not in gone]
    for w in S.words:
        if w not in S.forms:
            w.tex, w.pic = "", None
    return [l for l in lines if id(l) not in bars]


def _unread(S: Sheet) -> None:
    """Some files do not say which letters they show. Such words stay what they look like: a small picture in the line."""
    bad = [w for w in S.words if "\ufffd" in w.t]
    while bad:
        w = bad[0]
        run = [w]
        while more := [o for o in S.words if o not in run and o.t != "\ufffc" and abs(o.base - w.base) < .3 * w.size and (RTL.search(o.t) or not re.search(r"\w", o.t) or "\ufffd" in o.t) and min(max(o.x0 - q.x1, q.x0 - o.x1) for q in run) < .8 * w.size]:
            run += more
        b = _round(o.box for o in run)
        F = Word_("\ufffc", b[0] - .4, b[1] - 1, b[2] + .4, b[3] + 2, w.base, w.size, w.font)
        F.pic, F.tex = Thing("pic", F.box, whole=True, objs=[], under=False), "\ufffd"
        S.words = [o for o in S.words if o not in run] + [F]
        S.drawn += [o.t for o in run]
        S.forms.append(F)
        bad = [o for o in bad if o not in run]


def _cut(page, S: Sheet, text: list, nets: list) -> None:
    """The pictures of the page, without the words and lines that are written into the file themselves."""
    S.pics += [w.pic for w in S.forms]
    if not S.pics:
        return
    keep = {ctypes.cast(o, ctypes.c_void_p).value for p in S.pics for o in p.objs if o}
    key = lambda o: ctypes.cast(o, ctypes.c_void_p).value
    off = [o for o in [*(o for l in S.lines for o in [l.obj]), *(f.obj for f in S.fills), *text] if o and key(o) not in keep]
    can = hasattr(raw, "FPDFPageObj_SetIsActive")
    k = DPI / 72
    shot = lambda: page.render(scale=k, draw_annots=False).to_pil().convert("RGB")
    full = shot() if any(p.whole for p in S.pics) or not can else None
    if can:
        for o in off:
            raw.FPDFPageObj_SetIsActive(o, False)
    bare = shot() if can else full
    if can:
        for o in off:
            raw.FPDFPageObj_SetIsActive(o, True)
    for p in S.pics:
        im = (full if p.whole else bare).crop((int(p.x0 * k), int(p.top * k), max(int(p.x0 * k) + 1, round(p.x1 * k)), max(int(p.top * k) + 1, round(p.bottom * k))))
        a = np.asarray(im)
        p.blank = a.min() > 250
        out = io.BytesIO()
        many = len(np.unique(a.reshape(-1, 3)[::17], axis=0)) if a.size else 0
        if many > 900 and im.width * im.height > 60_000:
            im.save(out, "JPEG", quality=88)
        else:
            (im.quantize(256) if many < 200 else im).save(out, "PNG", optimize=True)
        p.data, p.image = out.getvalue(), im
    forms = {id(w.pic) for w in S.forms}
    S.pics = [p for p in S.pics if not p.blank and id(p) not in forms]


def _nest(loose: list, words: list, nets: list) -> list:
    """Each thing goes into the smallest cell that holds it."""
    cells = sorted(((c, t) for t in nets for c in t.cells), key=lambda x: _area(x[0].box))
    top: list = []

    def home(b, me=None):
        m = _mid(b)
        return next((c.items for c, t in cells if t is not me and _in(m, c.box, .3) and _area(c.box) > .98 * _area(b) and (me is None or _area(t.box) > _area(me.box) or t.box != me.box and _both(t.box, me.box) > .98 * _area(me.box))), top)
    for w in words:
        home(w.box).append(w)
    for p in loose:
        home(p.box).append(p)
    for t in nets:
        home(t.box, t).append(t)
    return top


# ---------- from things to paragraphs ----------
def _segments(items: list) -> list:
    """Words that stand close together on one line."""
    words = [i for i in items if isinstance(i, Word_)]
    by, caps = {}, []
    if words:
        usual = statistics.median(w.size for w in words)
        for w in [w for w in words if w.size > 1.8 * usual and len(w.t) < 3 and w.t.isalpha()]:      # a first letter as tall as two lines
            if len({round(o.base) for o in words if o is not w and o.size < .6 * w.size and w.top - usual < o.base <= w.base + .3 * usual and 0 < o.x0 - w.x1 < 200}) > 1:
                caps.append(w)
        words = [w for w in words if w not in caps]
    on = {}                                      # a raised letter belongs to the line of the word before it, also when it stands nearer to the line above
    if words:
        big = [w for w in words if w.size > .85 * usual]
        for w in sorted((w for w in words if w.size < .82 * usual), key=lambda w: w.x0):
            near = [p for p in [*big, *(q for q in words if id(q) in on)] if p is not w and -.3 * usual < w.x0 - p.x1 < .35 * usual and .04 * usual < abs(on.get(id(p), p.base) - w.base) < .9 * usual]
            if near:
                p = min(near, key=lambda p: (abs(on.get(id(p), p.base) - w.base) // (.5 * usual), abs(w.x0 - p.x1)))
                on[id(w)] = on.get(id(p), p.base)
    for w in words:
        base = on.get(id(w), w.base)
        q = layout.Word(w.t, w.x0, base - .72 * w.size, w.x1, base + .2 * w.size, w.size, w.bold)      # as tall as its letters, also when it is a formula
        by[id(q)] = w
        by.setdefault("l", []).append(q)
    out = [Thing("line", (w.x0, w.base - .74 * w.size, w.x1, w.base + .2 * w.size), words=[w], base=w.base, size=w.size, rtl=False, tall=[], cap=1) for w in caps]
    for l in layout._make_lines(by.get("l", [])):
        ws = [by[id(q)] for q in l.words]
        if not is_rtl(" ".join(w.t for w in ws)):      # Arabic words inside a French line are read from the right
            k = 0
            while k < len(ws):
                e = k
                while e < len(ws) and (RTL.search(ws[e].t) or e > k and not re.search(r"[A-Za-zÀ-ÿ0-9]", ws[e].t) and e + 1 < len(ws) and RTL.search(ws[e + 1].t)):
                    e += 1
                ws[k:e] = ws[k:e][::-1]
                k = max(e, k + 1)
        main = [w for w in ws if not w.level and w.size > .8 * l.size and w.t != "\ufffc"] or ws
        base = statistics.median(w.base for w in main)
        for n, w in enumerate(ws):               # small letters above or below the line belong to the word beside them
            if not w.level and len(ws) > 1 and w.t != "\ufffc" and abs(w.base - base) > .07 * l.size and (w.size < .84 * l.size or abs(w.base - base) > .2 * l.size and len(w.t) < 4):
                w.level = "^" if w.base < base else "_"
                w.size = l.size
        tall = [w for w in ws if w.t == "\ufffc"]
        out.append(Thing("line", (l.x0, min([base - .74 * l.size, *(w.top for w in tall)]), l.x1, max([base + .2 * l.size, *(w.bottom for w in tall)])), words=ws, base=base, size=l.size, rtl=is_rtl(" ".join(w.t for w in ws)), tall=tall))
    return out


class Maker:
    """Writes the paragraphs, tables and pictures of the file, and remembers its pictures and links."""

    def __init__(self):
        self.media, self.rels, self.count = {}, {}, 0
        self.pegs: list = []
        self.each = None
        self.less: list = []
        self.page = None
        self.loose = False                       # for a text that will change: no letters are drawn together

    def link(self, kind, to, out=False) -> str:
        return self.rels.setdefault((kind, to, out), f"rId{len(self.rels) + 20}")

    # -- pieces --
    def picture(self, p, at=None) -> str:
        self.count += 1
        n, end = self.count, "jpeg" if p.data[:2] == b"\xff\xd8" else "png"
        name = next((k for k, v in self.media.items() if v == p.data), None) or f"image{len(self.media) + 1}.{end}"
        self.media[name] = p.data
        i, cx, cy = self.link("image", f"media/{name}"), max(1, int((p.x1 - p.x0) * 12700)), max(1, int((p.bottom - p.top) * 12700))
        g = f'<wp:docPr id="{n}" name="Picture {n}"/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="{n}" name="{name}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="{i}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
        if at is None:
            return f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>{g}</wp:inline></w:drawing></w:r>'
        return (f'<w:r><w:drawing><wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="{n + 10}" behindDoc="{int(p.under)}" locked="0" layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/><wp:positionH relativeFrom="page"><wp:posOffset>{int(p.x0 * 12700)}</wp:posOffset></wp:positionH>'
                f'<wp:positionV relativeFrom="page"><wp:posOffset>{int(p.top * 12700)}</wp:posOffset></wp:positionV><wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>{g.replace("<a:graphic>", "<wp:cNvGraphicFramePr/><a:graphic>", 1)}</wp:anchor></w:drawing></w:r>')

    def formula(self, w: Word_, t: str) -> str:
        a, b = (f'<w:r><w:rPr><w:sz w:val="{round(2 * w.size)}"/></w:rPr><w:t xml:space="preserve"> </w:t></w:r>' if x else "" for x in (t.startswith(" "), t.endswith(" ")))
        if isinstance(w.tex, tuple):             # read well enough to be a real equation
            from . import maths
            try:
                half = round(2 * w.size)
                return a + maths.omml(w.tex[0]).replace('w:hAnsi="Cambria Math"/>', f'w:hAnsi="Cambria Math"/><w:sz w:val="{half}"/><w:szCs w:val="{half}"/>') + b
            except maths.Unknown:
                pass
        low = round(2 * (w.base - w.bottom))
        return a + self.picture(w.pic).replace("<w:r>", f'<w:r><w:rPr><w:position w:val="{low}"/></w:rPr>', 1) + b

    def run(self, w: Word_, t: str, squeeze=(100, 0), rtl=None) -> str:
        if "\ufffc" in t:
            return self.formula(w, t)
        rtl = bool(RTL.search(t)) if rtl is None else rtl
        half = max(2, round(2 * w.size))
        pr = (f'<w:rFonts w:ascii="{w.font}" w:hAnsi="{w.font}" w:cs="{w.font}" w:eastAsia="{w.font}"/>' + ("<w:b/><w:bCs/>" if w.bold else "") + ("<w:i/><w:iCs/>" if w.italic else "") + (f'<w:color w:val="{w.colour}"/>' if w.colour != "000000" else "")
              + (f'<w:spacing w:val="{squeeze[1]}"/>' if squeeze[1] else "") + (f'<w:w w:val="{squeeze[0]}"/>' if squeeze[0] != 100 else "") + f'<w:sz w:val="{half}"/><w:szCs w:val="{half}"/>' + ('<w:u w:val="single"/>' if w.under else "") + (f'<w:vertAlign w:val="{"superscript" if w.level == "^" else "subscript"}"/>' if w.level else "") + ("<w:rtl/>" if rtl else ""))
        if self.page and w is self.page[0]:
            m, more = self.page[1], t.index(w.t)
            bit = lambda s: f'<w:r><w:rPr>{pr}</w:rPr><w:t xml:space="preserve">{escape(s)}</w:t></w:r>' if s else ""
            return bit(t[:more + m.start()]) + FIELD.format(pr=f"<w:rPr>{pr}</w:rPr>", n=m[0]) + bit(t[more + m.end():])
        x = f'<w:r><w:rPr>{pr}</w:rPr><w:t xml:space="preserve">{escape(CLEAN.sub("", t))}</w:t></w:r>'
        return f'<w:hyperlink r:id="{self.link("hyperlink", w.link, True)}">{x}</w:hyperlink>' if w.link else x

    def runs(self, words: list, squeeze=(100, 0), glue=None, each=None) -> str:
        """Words that look the same are one run. glue: indexes of words that follow without a space."""
        way = lambda w: (each or {}).get(id(w), squeeze)
        look = lambda w: (id(w) if w.t == "\ufffc" or self.page and w is self.page[0] else 0, way(w), w.font, w.bold, w.italic, w.colour, round(2 * w.size), w.under, w.level, w.link, bool(RTL.search(w.t)))
        out, cur, first = [], "", None
        for n, w in enumerate(words):
            tight = n == 0 or n in (glue or ())
            if first is not None and look(w) != look(first):
                a, b = (cur + ("" if tight else " "), "") if not first.under or w.under else (cur, "" if tight else " ")
                out.append(self.run(first, a, way(first)))
                cur, first = b + w.t, w
            else:
                cur, first = cur + ("" if tight else " ") + w.t, first or w
        return "".join([*out, self.run(first, cur, way(first))]) if first else ""

    def tiny(self, high=1.0, inner="", more="") -> str:
        """A paragraph that is only a distance."""
        tw = max(20, round(20 * high))
        return f'<w:p><w:pPr>{more}<w:spacing w:before="0" w:after="0" w:line="{tw}" w:lineRule="exact"/><w:rPr><w:sz w:val="2"/><w:szCs w:val="2"/></w:rPr></w:pPr>{inner}</w:p>'

    # -- a region: a page, a column, a cell --
    def lay(self, items: list, x0: float, x1: float, y: float, deep=0) -> tuple[str, float]:
        """The paragraphs and tables of these things, one below the other, from y on. Gives also where they end."""
        segs = _segments(items)
        other = sorted((i for i in items if not isinstance(i, Word_)), key=lambda t: t.top)
        cols = _columns(segs, other, x0, x1)
        if cols:
            a, b, xs = cols
            up, mid, low = [], [], []
            for i in items:
                box = i.box
                (up if box[3] <= a + 1 else low if box[1] >= b - 1 else mid).append(i)
            out, y = self.lay(up, x0, x1, y, deep) if up else ("", y)
            t, y = self.side_by_side(mid, xs, x0, x1, y, deep)
            rest, y = self.lay(low, x0, x1, y, deep) if low else ("", y)
            return out + t + rest, y
        # a table beside another one, or beside words
        around = [*segs, *(t for t in other if not (t.kind == "pic" and t.under))]
        for a in [t for t in other if t.kind == "net"] if deep < 6 else []:
            level = [i for i in around if i is not a and min(a.bottom, i.bottom) - max(a.top, i.top) > 2]
            for cut in [(a.x1 + min(l)) / 2 if (l := [i.x0 for i in level if i.x0 >= a.x1 - .5]) else None, (a.x0 + max(l)) / 2 if (l := [i.x1 for i in level if i.x1 <= a.x0 + .5]) else None]:
                if cut is not None:
                    t0, t1 = a.top, a.bottom
                    while True:
                        mid = [i for i in items if i.box[1] < t1 - .5 and i.box[3] > t0 + .5 and not (isinstance(i, Thing) and i.kind == "pic" and i.under)]
                        n0, n1 = min(i.box[1] for i in mid), max(i.box[3] for i in mid)
                        if n0 >= t0 - .1 and n1 <= t1 + .1:
                            break
                        t0, t1 = min(t0, n0), max(t1, n1)
                    if any(i.box[0] < cut - 1 and i.box[2] > cut + 1 for i in mid):
                        continue
                    ids = {id(i) for i in mid}
                    up, low = [i for i in items if id(i) not in ids and i.box[1] < t0 + .5], [i for i in items if id(i) not in ids and i.box[1] >= t0 + .5]
                    out, y = self.lay(up, x0, x1, y, deep) if up else ("", y)
                    t, y = self.side_by_side(mid, [cut], x0, x1, y, deep)
                    rest, y = self.lay(low, x0, x1, y, deep) if low else ("", y)
                    return out + t + rest, y
        flow = self.rows(segs, other, x0, x1)
        out = []
        for f in flow:
            if f.kind == "net":
                gap = f.top - y
                out.append(self.tiny(max(1, gap)) if gap > .9 or not out or out[-1].endswith("</w:tbl>") else "")
                y = max(y + (max(1, gap) if out[-1] else 0), f.top)
                x, y = self.table(f, x0, deep)
                out.append(x)
            elif f.kind == "rule":
                gap = max(1, f.top - y)
                line = f'<w:pBdr><w:bottom w:val="single" w:sz="{max(2, min(96, round(8 * f.w)))}" w:space="0" w:color="{f.colour}"/></w:pBdr>'
                out.append(f'<w:p><w:pPr>{line}<w:spacing w:before="0" w:after="0" w:line="{round(20 * gap)}" w:lineRule="exact"/><w:ind w:left="{round(20 * (f.x0 - x0))}" w:right="{round(20 * max(0, x1 - f.x1))}"/><w:rPr><w:sz w:val="2"/></w:rPr></w:pPr></w:p>')
                y += gap + f.w
            elif f.kind == "pic":
                before, mid = max(0, f.top - y), (f.x0 + f.x1) / 2 - (x0 + x1) / 2
                place = '<w:jc w:val="center"/>' if abs(mid) < 4 and f.x0 - x0 > 6 else f'<w:ind w:left="{round(20 * (f.x0 - x0))}" w:right="{round(20 * min(0, x1 - f.x1))}"/>'
                out.append(f'<w:p><w:pPr><w:spacing w:before="{round(20 * before)}" w:after="0" w:line="240" w:lineRule="auto"/>{place}<w:rPr><w:sz w:val="2"/><w:szCs w:val="2"/></w:rPr></w:pPr>{self.picture(f)}</w:p>')
                y = max(y, f.top) + (f.bottom - f.top) + .4
            else:
                x, y = self.par(f, x0, x1, y, deep)
                out.append(x)
        return "".join(out), y

    def rows(self, segs, other, x0, x1) -> list:
        """Pieces on one line become a row, rows that go on become a paragraph. Pictures beside words float, pictures alone stand in the text."""
        rows: list = []
        caps, segs = [s for s in segs if s.__dict__.get("cap")], [s for s in segs if not s.__dict__.get("cap")]
        for s in sorted(segs, key=lambda s: (s.base, s.x0)):
            r = rows[-1] if rows else None
            if r and abs(r.base - s.base) < .3 * min(s.size, r.size):
                r.segs.append(s)
                r.top, r.bottom, r.size = min(r.top, s.top), max(r.bottom, s.bottom), max(r.size, s.size)
            else:
                rows.append(Thing("row", s.box, segs=[s], base=s.base, size=s.size))
        for r in rows:
            r.segs.sort(key=lambda s: s.x0)
            r.x0, r.x1 = min(s.x0 for s in r.segs), max(s.x1 for s in r.segs)
            r.rtl = is_rtl(" ".join(w.t for s in r.segs for w in s.words))
            r.tall = [w for s in r.segs for w in s.tall]
        for r in rows:
            f = r.segs[0] if not r.rtl else None
            if f and len(r.segs) > 1 and len(f.words) > 1 and BULLET.match(f.words[0].t) and f.words[1].x0 - f.words[0].x1 > .3 * r.size:
                r.segs[0:1] = [Thing("line", (l[0].x0, f.top, l[-1].x1, f.bottom), words=l, base=f.base, size=f.size, rtl=False, tall=[w for w in l if w.t == "\ufffc"]) for l in (f.words[:1], f.words[1:])]
        for k, r in enumerate(rows):             # a justified line has wide gaps, and they are no columns
            if len(r.segs) > 1:
                gaps = [b.x0 - a.x1 for a, b in zip(r.segs, r.segs[1:])]
                code = r.segs[0].words[0].font in ("Courier New", "Consolas")
                inner = [b.x0 - a.x1 for s in r.segs for a, b in zip(*(lambda l: (l, l[1:]))(sorted(s.words, key=lambda w: w.x0)))]
                about = [q for q in (rows[k - 1] if k else None, rows[k + 1] if k + 1 < len(rows) else None) if q and abs(q.base - r.base) < 2.2 * r.size and abs(q.size - r.size) < .7]
                full = any(abs(q.x1 - r.x1) < 2.5 for q in about) and all(q.x1 < r.x1 + 2.5 for q in about)
                if code and max(gaps) < 9 * r.size or full and max(gaps) < 2.6 * r.size and (not inner or statistics.median(inner) > .3 * r.size or sum(len(s.words) for s in r.segs) > 6):
                    ws = [w for s in r.segs for w in s.words]
                    r.segs = [Thing("line", r.box, words=ws, base=r.base, size=r.size, rtl=r.rtl, tall=r.tall)]
        for r in rows:                           # program code: every letter has its place, so the spaces can be counted
            r.code = all(w.font in ("Courier New", "Consolas") for s in r.segs for w in s.words)
            if r.code and len(r.segs) == 1:
                step, ws = r.size * (.6 if r.segs[0].words[0].font == "Courier New" else .55), r.segs[0].words
                at = [int((w.x0 - r.x0) / step + .4) for w in ws]
                r.segs[0].words = [_more(w, at[n + 1] - at[n] - len(w.t) - 1) if n + 1 < len(ws) else w for n, w in enumerate(ws)]
        drops = []                               # a first letter as tall as two or three lines
        for f in caps:
            low = [q for q in rows if f.top - .4 * q.size < q.base <= f.base + .35 * q.size and -1 < q.x0 - f.x1 < 200]
            for q in low:
                q.drop, q.x0 = q.x0 - f.x0, f.x0
            if low:
                drops.append((min(low, key=lambda q: q.base), f.words[0], len(low)))
        flow, solid = [], []
        for t in other:
            if t.kind == "rule" and any(r.top + .5 < (t.top + t.bottom) / 2 < r.bottom + (.2 if t.x1 - t.x0 < .5 * (x1 - x0) and r.x1 - r.x0 > 1.3 * (t.x1 - t.x0) else -.3) * r.size for r in rows):      # a line beside words
                t = Thing("pic", (t.x0, t.top, t.x1, max(t.bottom, t.top + .4)), under=False, data=_plain(t.colour))
                self.pegs.append(t)
                continue
            if t.kind == "pic" and (t.under or t.__dict__.get("loose") or any(min(t.bottom, r.bottom) - max(t.top, r.top) > 1 for r in [*rows, *(o for o in other if o is not t and not (o.kind == "pic" and o.under))])):
                self.pegs.append(t)
            else:
                solid.append(t)
        flow = _paragraphs(rows, solid, x0, x1)
        for row, w, n in drops:
            for p in flow:
                if row in p.rows:
                    p.cap = (w, n)
        flow += solid
        return sorted(flow, key=lambda f: (f.top, f.x0))

    def par(self, p, x0, x1, y, deep=0) -> tuple[str, float]:
        """One paragraph at its place. A row with gaps gets tab stops."""
        rtl, size, high = p.rtl, p.size, p.high
        first = p.rows[0]
        tall, rule = first.tall if len(p.rows) == 1 else [], "exact"
        before = first.base - .8 * high - y
        if tall and max(w.bottom for w in tall) - min(w.top for w in tall) > high:
            rule, up = "atLeast", max(.8 * high, first.base - min(w.top for w in tall))
            before, high = max(0, first.base - up - y), up + max(.2 * high, max(w.bottom for w in tall) - first.base)
        elif before < 0:                           # lines that stand closer than their letters are tall
            high = max(.75 * size, high + before / .8) if len(p.rows) == 1 else high
            before = max(0, first.base - .8 * high - y)
        bidi = "<w:bidi/>" if rtl else ""
        lead = lambda a, b: (x1 - b, a - x0) if rtl else (a - x0, x1 - b)      # the room before and after, as the text is read
        tabs, jc, left, right, hang = "", "", 0.0, 0.0, 0.0
        words, glue, inner = [], set(), ""
        squeeze = (100, 0)
        if len(p.rows) == 1 and len(first.segs) > 1:
            segs = sorted(first.segs, key=lambda s: -s.x1) if rtl else first.segs
            left = lead(segs[0].x0, segs[0].x1)[0]
            stops, bits, skip = [], [], None
            for n, s in enumerate(segs):
                if n:
                    a, b = lead(s.x0, s.x1)
                    dots = bits and re.fullmatch(r"[.…·\s]{4,}", " ".join(w.t for w in segs[n - 1].words)) and n > 1
                    end = n == len(segs) - 1 and b < 3
                    stops.append(f'<w:tab w:val="{"right" if end else "left"}"{" w:leader=" + chr(34) + "dot" + chr(34) if dots else ""} w:pos="{round(20 * (x1 - x0 - b if end else a))}"/>')
                    if dots:
                        stops.pop(-2)
                        bits.pop()
                    bits.append("<w:r><w:tab/></w:r>" + self.runs(s.words, self.fit([s.words], s.x1 - s.x0)))
                else:
                    bits.append(self.runs(s.words, self.fit([s.words], s.x1 - s.x0)))
            tabs, inner = f"<w:tabs>{''.join(stops)}</w:tabs>", "".join(bits)
        else:
            lines = [[w for s in (reversed(r.segs) if rtl else r.segs) for w in s.words] for r in p.rows]
            a0, a1 = min(r.x0 for r in (p.rows if p.jc == "center" else p.rows[1:] or p.rows)), max(r.x1 for r in p.rows)
            jc, (left, right) = p.jc, lead(a0, a1)
            if jc == "center":
                m = (a0 + a1) / 2 - (x0 + x1) / 2
                left, right = (max(0, 2 * m), max(0, -2 * m)) if not rtl else (max(0, -2 * m), max(0, 2 * m))
                k = min(0, (x1 - x0 - left - right - (a1 - a0)) / 2 - 4)
                left, right = left + k, right + k
            else:
                hang = (first.x0 - a0 if not rtl else a1 - first.x1) if len(p.rows) > 1 else 0
                right = max(0, right - 1.2) if len(p.rows) > 1 or jc == "right" else min(0, right - 2.5 * size) if deep == 0 else -3
                if jc == "right":
                    left = 0
            mark = lines[0][0] if len(lines[0]) > 1 and BULLET.match(lines[0][0].t) else None
            if mark is not None:                 # the sign of a list stands before the edge of its text
                second = lines[0][1]
                text = second.x0 - x0 if not rtl else x1 - second.x1
                here = first.x0 - x0 if not rtl else x1 - first.x1
                if text - here < 60 and (len(p.rows) == 1 or abs(left - text) < 4):
                    left, hang = text, here - text
                    tabs = f'<w:tabs><w:tab w:val="left" w:pos="{round(20 * text)}"/></w:tabs>'
                    inner = self.runs([mark]) + "<w:r><w:tab/></w:r>"
                    lines[0] = lines[0][1:]
            self.each = None
            if p.wrapped and jc != "center":     # a word that was cut at the end of a line stays one word, which may be cut there
                for a, b in zip(lines, lines[1:]):
                    if a and b and re.search(r"[^\W\d_]-$", a[-1].t) and re.match(r"[a-zà-ÿ]", b[0].t) and not RTL.search(b[0].t) and _whole(a[-1].t[:-1], b[0].t):
                        a[-1].t = a[-1].t[:-1] + "\u00ad"
            self.less = [getattr(r, "drop", 0) for r in p.rows]
            squeeze = self.fit(lines, x1 - x0 - left - right, wrapped=p.wrapped and jc != "center", first=hang, both=jc == "both")
            each = {}
            if jc == "center" and len(lines) > 1:     # a title is broken where its writer wanted it
                inner += "<w:r><w:br/></w:r>".join(self.runs(l, squeeze) for l in lines)
                lines = []
            for n, l in enumerate(lines):
                if words and words[-1].t.endswith("\u00ad"):
                    glue.add(len(words))
                for k, w in enumerate(l):
                    if k and not rtl and (l[k - 1].x0 - w.x1 if RTL.search(w.t) and RTL.search(l[k - 1].t) else w.x0 - l[k - 1].x1 if not RTL.search(w.t + l[k - 1].t) else 9) < .12 * w.size:
                        glue.add(len(words))
                    if self.each:
                        each[id(w)] = (squeeze[0], self.each[n])
                    words.append(w)
            inner += self.runs(words, squeeze, glue, each)
        n = len(p.rows)
        pr = (bidi + tabs + f'<w:spacing w:before="{round(20 * before)}" w:after="0" w:line="{round(20 * (high if rule == "exact" else 1.15 * size))}" w:lineRule="{rule}"/>'
              + f'<w:ind w:left="{round(20 * left)}" w:right="{round(20 * right)}"' + (f' w:firstLine="{round(20 * hang)}"' if hang > .4 else f' w:hanging="{round(-20 * hang)}"' if hang < -.4 else "") + "/>" + (f'<w:jc w:val="{jc}"/>' if jc else ""))
        # the order of the marks is fixed by the format: tabs before bidi
        pr = tabs + bidi + pr[len(bidi + tabs):]
        cap = ""
        if p.__dict__.get("cap"):
            w, deep_ = p.cap
            cap = (f'<w:p><w:pPr><w:keepNext/><w:framePr w:dropCap="drop" w:lines="{deep_}" w:hSpace="{round(20 * max(0, .1 * size))}" w:wrap="around" w:vAnchor="text" w:hAnchor="text"/><w:spacing w:before="0" w:after="0" w:line="{round(20 * deep_ * high)}" w:lineRule="exact"/></w:pPr>{self.run(w, w.t)}</w:p>')
        return f"{cap}<w:p><w:pPr>{pr}</w:pPr>{inner}</w:p>", y + before + n * high

    def fit(self, lines: list, room=0.0, wrapped=False, first=0.0, both=False) -> tuple[int, int]:
        """How much narrower or wider the letters are than those of the font in Word: (percent, twentieths of a point for each letter)."""
        self.each = None
        if self.loose:
            return 100, 0
        real = est = 0.0
        sure, per = 0, []
        for l in lines:
            nat = 0.0
            for w in l:
                if w.t == "\ufffc":
                    continue
                e = wide(w.t, w, True)
                if e is None:
                    return 100, 0
                if w.font in ("Courier New", "Consolas"):      # every letter is as wide as the others, whatever its ink
                    nat += wide(w.t, w)
                    continue
                real, est, sure = real + (w.x1 - w.x0), est + e, sure + len(w.t)
                nat += e
            per.append((nat, sum(len(w.t) for w in l), (wide(" ", l[0]) or 0) * (len(l) - 1) if l else 0))
        if sure < 3 or est <= 0:
            self.each = _steady(lines, room, first, 100, 0, both, self.less) if wrapped and room else None
            return 100, 0
        k = real / est
        if len(lines) == 1 and len(lines[0]) > 1 and not wrapped and not any(w.t == "\ufffc" or w.font in ("Courier New", "Consolas") for w in lines[0]):      # a line of its own: its spaces count too
            full = (max(w.x1 for w in lines[0]) - min(w.x0 for w in lines[0])) / (est + per[0][2] + .08 * lines[0][0].size * (len(lines[0]) - 1))
            k = full if abs(full - k) < .12 else k
        pct = 100 if .94 < k < 1.07 else max(50, min(160, round(100 * k)))
        step = max(-60, min(60, round(20 * est * (k - pct / 100) / sure)))
        if abs(k - 1) < .012:
            pct, step = 100, 0
        self.each = _steady(lines, room, first, pct, step, both, self.less) if wrapped and room else None
        return pct, step

    # -- things side by side --
    def side_by_side(self, items, xs, x0, x1, y, deep) -> tuple[str, float]:
        """Columns without lines: a table that nobody sees."""
        edges = [x0, *xs, x1]
        parts = [[i for i in items if edges[n] - .5 <= _mid(i.box)[0] < edges[n + 1] + .5 and (n == 0 or _mid(i.box)[0] >= edges[n])] for n in range(len(edges) - 1)]
        top = min(i.box[1] for i in items)
        gap = top - y
        out = self.tiny(max(1, gap)) if gap > .9 or deep == 0 else ""
        y = y + max(1, gap) if out else y
        tds, end = "", y
        for n, l in enumerate(parts):
            a, b = edges[n], edges[n + 1]
            ink = _round(i.box for i in l) if l else (a, y, b, y)
            inner, e = self.lay(l, max(a, min(ink[0], b)) if n else a, min(b, ink[2] + 1.5) if n < len(parts) - 1 else b, y, deep + 1) if l else ("", y)
            pad = max(0, min(ink[0], b) - a) if n and l else 0
            more = max(0, b - min(b, ink[2] + 1.5)) if n < len(parts) - 1 and l else 0
            end = max(end, e)
            tds += f'<w:tc><w:tcPr><w:tcW w:w="{round(20 * (b - a))}" w:type="dxa"/><w:tcMar><w:left w:w="{round(20 * pad)}" w:type="dxa"/><w:right w:w="{round(20 * more)}" w:type="dxa"/></w:tcMar></w:tcPr>{inner}{"" if inner.endswith("</w:p>") else self.tiny()}</w:tc>'
        grid = "".join(f'<w:gridCol w:w="{round(20 * (b - a))}"/>' for a, b in zip(edges, edges[1:]))
        return out + f'<w:tbl><w:tblPr><w:tblW w:w="{round(20 * (x1 - x0))}" w:type="dxa"/><w:tblInd w:w="0" w:type="dxa"/><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>{grid}</w:tblGrid><w:tr>{tds}</w:tr></w:tbl>', end

    def table(self, t, x0, deep) -> tuple[str, float]:
        xs, ys, R, C = t.xs, t.ys, len(t.ys) - 1, len(t.xs) - 1
        line = lambda k, e: f'<w:{k} w:val="single" w:sz="{max(2, min(96, round(8 * e[0])))}" w:space="0" w:color="{e[1]}"/>' if e else f'<w:{k} w:val="nil"/>'
        grid = "".join(f'<w:gridCol w:w="{round(20 * (b - a))}"/>' for a, b in zip(xs, xs[1:]))
        out = f'<w:tbl><w:tblPr><w:tblW w:w="{round(20 * (xs[-1] - xs[0]))}" w:type="dxa"/><w:tblInd w:w="{round(20 * (xs[0] - x0))}" w:type="dxa"/><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>{grid}</w:tblGrid>'
        end, over = ys[0], 0.0
        for r in range(R):
            row, c = "", 0
            high = ys[r + 1] - ys[r]
            while c < C:
                q = next(x for x in t.cells if x.r <= r <= x.r1 and x.c <= c <= x.c1)
                span = q.c1 - q.c + 1
                pr = f'<w:tcW w:w="{round(20 * (q.x1 - q.x0))}" w:type="dxa"/>' + (f'<w:gridSpan w:val="{span}"/>' if span > 1 else "") + (("<w:vMerge w:val=\"restart\"/>" if q.r == r else "<w:vMerge/>") if q.r1 > q.r else "")
                pr += "<w:tcBorders>" + "".join(line(k, q.edge[k]) for k in ("top", "left", "bottom", "right")) + "</w:tcBorders>" + (f'<w:shd w:val="clear" w:color="auto" w:fill="{q.fill}"/>' if q.fill else "")
                inner = self.tiny()
                if q.r == r and q.items:
                    ink = _round(i.box for i in q.items)
                    pad = max(0, min(5.4, ink[0] - q.x0, q.x1 - ink[2]))
                    one = self.middle(q, ink)
                    inner, e = self.lay(q.items, q.x0 + pad, q.x1 - pad, max(q.top, ink[1] - 1) if one else q.top, deep + 1)
                    if inner.endswith("</w:tbl>"):
                        inner += self.tiny()
                    if not inner:
                        inner = self.tiny()
                    pr += f'<w:tcMar><w:left w:w="{round(20 * pad)}" w:type="dxa"/><w:right w:w="{round(20 * pad)}" w:type="dxa"/></w:tcMar>' + ('<w:vAlign w:val="center"/>' if one else "")
                row += f"<w:tc><w:tcPr>{pr}</w:tcPr>{inner}</w:tc>"
                c = q.c1 + 1
            out += f'<w:tr><w:trPr><w:cantSplit/><w:trHeight w:val="{round(20 * high)}" w:hRule="{"exact" if high < 9 else "atLeast"}"/></w:trPr>{row}</w:tr>'
        return out + "</w:tbl>", ys[-1]

    @staticmethod
    def middle(q, ink) -> bool:
        """Words in the middle between the upper and the lower edge are written so, and stay there when somebody changes them."""
        if any(not isinstance(i, Word_) for i in q.items):
            return False
        a, b = min(w.base - .72 * w.size for w in q.items), max(w.base for w in q.items)
        return abs((a + b) / 2 - (q.top + q.bottom) / 2) < max(2.2, .06 * (q.bottom - q.top))


def _more(w, n):
    """The word with spaces after it, as program code needs them."""
    if n < 1:
        return w
    return Word_(w.t + "\u00a0" * n, w.x0, w.top, w.x1 + n * .6 * w.size, w.bottom, w.base, w.size, w.font, w.bold, w.italic, w.colour, w.level, w.under, w.link)


BULLET = re.compile(r"^(?:[•▪■□◦○●–—\-*➢✓❖❑o§→⇨◆☞]|\(?(?:\d{1,2}|[a-zA-Z]|[ivx]{1,4})[.)]|\d{1,2}°\)?)$")


def _steady(lines, room, first, pct, step, both, less_) -> list[int]:
    """For each line how far its letters stand apart, in twentieths of a point, so that Word breaks the lines where they were broken.

    Most lines need nothing. One that is a little too long is drawn together, and one that would take the next word with it is stretched, by less than an eye can see."""
    out, q = [], pct / 100
    for n, l in enumerate(lines):
        rest = room - (first if n == 0 else 0) - (less_[n] if n < len(less_) else 0)
        signs = sum(len(w.t) for w in l) + len(l) - 1
        gap = wide(" ", l[0]) or .25 * l[0].size
        long = sum(wide(w.t, w) or 0 for w in l) * q + (len(l) - 1) * gap * q
        t = step
        if long + signs * t / 20 > rest - .4:
            t = int(np.floor(20 * (rest - .4 - long) / max(1, signs)))
        elif n < len(lines) - 1:
            w = lines[n + 1][0]
            cut = re.search(r"\u00ad$", l[-1].t)
            more = (0 if cut else gap * q) + (wide(re.split(r"(?<=[-\u00ad])", w.t)[0], w) or 0) * q
            less = .3 * gap * q * len(l) if both else 0        # a justified line also takes a word that fits when its spaces shrink
            if long + signs * t / 20 + more - less < rest + .6:
                t = min(int(np.ceil(20 * (rest + .6 + less - more - long) / max(1, signs))), int(np.floor(20 * (rest - .4 - long) / max(1, signs))), step + 14)
        out.append(max(-60, min(60, t)))
    return out


def _whole(a: str, b: str) -> bool:
    """Was this word cut by the end of the line, or does the hyphen belong to it?"""
    first = re.split(r"[^\w]", a)[-1].lower()
    return first not in layout.KEEP_HYPHEN and f"{a}-{b}".lower() not in {c.lower() for c in layout.COMPOUNDS}


def _paragraphs(rows: list, solid: list, x0, x1) -> list:
    """Rows of the same letters that follow each other at the same distance, as long as each runs to the edge."""
    out: list = []
    edges, k = {}, 0
    while k < len(rows):                         # the edges of each block of text, and not those of the page
        e = k + 1
        while e < len(rows) and rows[e].base - rows[e - 1].base < 2.1 * rows[e].size and abs(rows[e].size - rows[e - 1].size) < 1.2:
            e += 1
        for r in rows[k:e]:
            edges[id(r)] = (min(q.x0 for q in rows[k:e]), max(q.x1 for q in rows[k:e]))
        k = e
    for r in rows:
        p = out[-1] if out else None
        edge0, edge1 = edges[id(r)]
        if p and not r.tall and not p.rows[-1].tall and not r.code and not p.rows[-1].code and len(r.segs) == 1 and len(p.rows[-1].segs) == 1 and p.rtl == r.rtl and abs(p.size - r.size) < .7:
            q = p.rows[-1]
            step, usual = r.base - q.base, p.step
            same = abs(step - usual) < .09 * r.size + .4 if usual else .9 * r.size < step < 2.1 * r.size
            between = any(q.bottom - 1 < (s.top + s.bottom) / 2 < r.top + 1 for s in solid)
            word = r.segs[0].words[0]
            next_ = word.x1 - word.x0 + .3 * r.size
            start = r.x0 if not r.rtl else -r.x1
            mine = min((k.x0 if not r.rtl else -k.x1) for k in p.rows[1:] or p.rows)
            mids = abs((r.x0 + r.x1) / 2 - (q.x0 + q.x1) / 2) < 2.5 and abs(r.x0 - q.x0) > 3
            full = (q.x1 + next_ > edge1 - 1.5) if not r.rtl else (q.x0 - next_ < edge0 + 1.5)
            first = len(p.rows) == 1
            level = abs(start - mine) < 1.6 or first and -45 < start - mine < 1.6 or first and BULLET.match(q.segs[0].words[0].t) and abs(start - (q.segs[0].words[min(1, len(q.segs[0].words) - 1)].x0 if not r.rtl else -q.segs[0].words[min(1, len(q.segs[0].words) - 1)].x1)) < 4
            mark = BULLET.match(word.t) and len(r.segs[0].words) > 1 and word.t not in ("a", "A", "I", "y", "o", "à")
            bold = _bold(q) == _bold(r)
            if same and not between and full and (level or mids) and not mark and bold:
                p.rows.append(r)
                p.step = usual or step
                p.bottom, p.x0, p.x1 = r.bottom, min(p.x0, r.x0), max(p.x1, r.x1)
                continue
        out.append(Thing("par", r.box, rows=[r], size=r.size, rtl=r.rtl, step=0.0))
        out[-1].x0, out[-1].x1 = r.x0, r.x1
    mid = (x0 + x1) / 2
    for p in out:
        p.wrapped = len(p.rows) > 1
        p.high = p.step or 1.2 * p.size
        p.top = p.rows[0].base - .8 * p.high
        a, b = min(r.x0 for r in p.rows), max(r.x1 for r in p.rows)
        room = (a - x0, x1 - b) if not p.rtl else (x1 - b, a - x0)
        middles = [(r.x0 + r.x1) / 2 for r in p.rows]
        p.jc = ""
        if p.wrapped:
            ends = [(r.x1 if not p.rtl else -r.x0) for r in p.rows[:-1]]
            starts = [(r.x0 if not p.rtl else -r.x1) for r in p.rows[1:]]
            if max(middles) - min(middles) < 2.5 and max(r.x0 for r in p.rows) - min(r.x0 for r in p.rows) > 3:
                p.jc = "center"
            elif len(ends) > 1 and max(ends) - min(ends) < 1.5 or len(ends) == 1 and abs(ends[0] - (x1 if not p.rtl else -x0)) < 2 and abs(starts[0] - (x0 if not p.rtl else -x1)) < 2:
                p.jc = "both"
        elif abs((a + b) / 2 - mid) < 3 and min(room) > 12 and (min(room) > .06 * (x1 - x0) or b - a < .5 * (x1 - x0)):
            p.jc = "center"
        elif room[1] < 2.5 and room[0] > .35 * (x1 - x0):
            p.jc = "right"
    return out


def _bold(r) -> bool:
    ws = [w for s in r.segs for w in s.words]
    return sum(len(w.t) for w in ws if w.bold) > .6 * sum(len(w.t) for w in ws)


def _columns(segs: list, other: list, x0, x1):
    """Text that runs in columns: (from, to, where they are cut), or None. Words on one line with gaps are no columns."""
    if len(segs) < 4:
        return None
    walls = [t for t in other if not (t.kind == "pic" and t.under)]
    best = None
    cand = sorted({round((a.x1 + b.x0) / 2) for a in segs for b in segs if b.x0 - a.x1 > 7 and b.x0 - a.x1 < 160 and abs(a.base - b.base) < 60})
    for x in cand[:240]:
        block = sorted([(s.top, s.bottom) for s in segs if s.x0 < x - 2.5 and s.x1 > x + 2.5] + [(t.top, t.bottom) for t in walls if t.x0 < x - 1 and t.x1 > x + 1])
        cuts, y = [], -1e9
        for a, b in block:
            if a > y:
                cuts.append((y, a))
            y = max(y, b)
        cuts.append((y, 1e9))
        for a, b in cuts:
            L = [s for s in segs if s.top >= a - 1 and s.bottom <= b + 1 and s.x1 <= x + 2.5]
            R = [s for s in segs if s.top >= a - 1 and s.bottom <= b + 1 and s.x0 >= x - 2.5]
            if len(L) < 2 or len(R) < 2:
                continue
            # only the part where both sides stand
            top, end = max(min(s.top for s in L), min(s.top for s in R)), min(max(s.bottom for s in L), max(s.bottom for s in R))
            if end - top < 14:
                continue
            l_, r_ = [s for s in L if s.bottom > top and s.top < end], [s for s in R if s.bottom > top and s.top < end]
            odd = sum(not any(abs(s.base - q.base) < 1.6 for q in l_) for s in r_) / max(1, len(r_))
            odd2 = sum(not any(abs(s.base - q.base) < 1.6 for q in r_) for s in l_) / max(1, len(l_))
            wl, wr = max(s.x1 for s in L) - min(s.x0 for s in L), max(s.x1 for s in R) - min(s.x0 for s in R)
            text = len(L) > 3 and len(R) > 3 and statistics.mean(s.x1 - s.x0 for s in L) > .6 * wl > 60 and statistics.mean(s.x1 - s.x0 for s in R) > .6 * wr > 60 and min(sum(len(s.words) for s in L) / len(L), sum(len(s.words) for s in R) / len(R)) > 3.5
            if not (text or min(odd, odd2) > .3 and max(odd, odd2) > .5):
                continue
            white = min(s.x0 for s in R) - max(s.x1 for s in L)
            t0, t1 = min(s.top for s in L + R), max(s.bottom for s in L + R)
            score = (t1 - t0) * min(white, 40) * (2 if text else 1)
            if white > 4 and (not best or score > best[0]):
                best = (score, t0, t1, [(min(s.x0 for s in R) + max(s.x1 for s in L)) / 2])
    if not best:
        return None
    _, a, b, xs = best
    pull = [t for t in walls if t.top < b and t.bottom > a]
    return min([a, *(t.top for t in pull)]), max([b, *(t.bottom for t in pull)]), xs


# ---------- what repeats on every page ----------
def _key(i) -> tuple:
    if isinstance(i, Thing) and i.kind == "net":
        return "net", round(i.x0 / 3), round(i.top / 3), re.sub(r"\d+", "#", " ".join(w.t for c in i.cells for w in c.items if isinstance(w, Word_)))
    if i.kind == "line":
        return "line", round(i.base / 3), re.sub(r"\d+", "#", " ".join(w.t for w in i.words))
    return i.kind, round(i.x0 / 3), round(i.top / 3), round(i.x1 / 3)


def repeated(sheets: list) -> tuple[dict, dict]:
    """What stands at the top and at the bottom of every page: {page: things}, for the header and for the footer. The first page may be without it."""
    if len(sheets) < 2 or len({(round(s.w), round(s.h)) for s in sheets}) > 1:
        return {}, {}
    H, W = sheets[0].h, sheets[0].w
    per = []
    for s in sheets:
        if s.scan:
            return {}, {}
        l = [Thing("line", x.box, words=x.words, base=x.base) for x in _segments(s.items)] + [i for i in s.items if isinstance(i, Thing)]
        per.append([(_key(i), i) for i in l])
    rest = per[1:] if len(per) > 2 else per
    common = set.intersection(*({k for k, _ in p} for p in rest))
    said = lambda i: " ".join(w.t for w in i.words) if i.kind == "line" else " ".join(w.t for c in i.cells for w in c.items if isinstance(w, Word_)) if i.kind == "net" else ""
    for k in list(common):                       # “Group 1” and “Group 2” are not the same line: only a number that counts the pages may differ
        nums = [[int(x) for x in re.findall(r"\d+", said(next(i for q, i in p if q == k)))] for p in rest]
        if len({len(r) for r in nums}) > 1 or any(len({r[j] for r in nums}) > 1 and len({r[j] - n for n, r in enumerate(nums)}) > 1 for j in range(len(nums[0]))):
            common.discard(k)
    out: list = [{}, {}]
    for low in (0, 1):
        for n, p in enumerate(per):
            # from the edge inwards, until the first thing that is of this page alone
            l = sorted(p, key=lambda x: x[1].top if not low else -x[1].bottom)
            got = []
            for k, i in l:
                here = (i.bottom < .3 * H) if not low else (i.top > .8 * H)
                if k not in common:
                    if k[0] == "pic" and i.under:
                        continue
                    break
                if not here:
                    break
                got.append(i)
            if got:
                out[low][n] = got
        # a whole page of the same words is no header, and it stands on all pages but perhaps the first
        need = set(range(1 if len(per) > 2 else 0, len(per)))
        if not need <= set(out[low]):
            out[low] = {}
            continue
        most = min(len(out[low][n]) for n in need)
        same = set.intersection(*({_key(i) for i in out[low][n]} for n in need)) if most else set()
        out[low] = {n: [i for i in v if _key(i) in same] for n, v in out[low].items()}
        if not same:
            out[low] = {}
        elif 0 in out[low] and {_key(i) for i in out[low][0]} != same:
            out[low].pop(0)
    return out[0], out[1]


def _numbered(things: dict, sheets: list) -> tuple[int, int] | None:
    """Which number in the footer counts the pages: (which one of its numbers, the number of the first page)."""
    rows = {n: [int(m[0]) for _, m in _numbers(l)] for n, l in things.items()}
    if len(rows) < 2 or len({len(r) for r in rows.values()}) != 1:
        return None
    for k in range(len(next(iter(rows.values())))):
        off = {r[k] - n for n, r in rows.items()}
        if len(off) == 1:
            return k, off.pop()
    return None


def _numbers(things: list) -> list:
    """The numbers of these lines, from the top: (word, where in it)."""
    return [(w, m) for i in sorted(things, key=lambda i: (round(i.top), i.x0)) if i.kind == "line" for w in sorted(i.words, key=lambda w: w.x0) for m in re.finditer(r"\d+", w.t) if len(m[0]) < 5]


FIELD = '<w:r>{pr}<w:fldChar w:fldCharType="begin"/></w:r><w:r>{pr}<w:instrText xml:space="preserve"> PAGE </w:instrText></w:r><w:r>{pr}<w:fldChar w:fldCharType="separate"/></w:r><w:r>{pr}<w:t>{n}</w:t></w:r><w:r>{pr}<w:fldChar w:fldCharType="end"/></w:r>'


# ---------- the file ----------
def _things(sheet, gone: list) -> list:
    """The items of the page without those of the header and the footer."""
    out = {id(w) for i in gone if i.kind == "line" for w in i.words} | {id(i) for i in gone}
    return [i for i in sheet.items if id(i) not in out]


def write(sheets: list, target: Path, title="", lang="fr", plain=False) -> dict:
    M = Maker()
    M.loose = plain
    head, foot = repeated(sheets)
    body: list = []
    flat = lambda l: [w for i in l for w in (i.words if i.kind == "line" else [i])]
    pages = [_things(s, [*head.get(n, []), *foot.get(n, [])]) for n, s in enumerate(sheets)]

    def ink(items, s):
        b = [i.box for i in items if not (isinstance(i, Thing) and i.kind == "pic" and i.under)]
        return _round(b) if b else (.1 * s.w, .1 * s.h, .9 * s.w, .2 * s.h)
    first_off = len(sheets) > 1 and any(t and 0 not in t for t in (head, foot))
    # pages of one size share a section
    parts: list = []
    for n, s in enumerate(sheets):
        k = (round(s.w), round(s.h))
        if n == 1 and first_off:                 # the first page has no header, or another one
            k = (*k, 1)
        elif n > 1 and first_off:
            k = (*k, *parts[-1][0][2:])
        if parts and parts[-1][0] == k:
            parts[-1][1].append(n)
        else:
            parts.append((k, [n]))
    made: dict = {}
    for name, things in (("header", head), ("footer", foot)):
        if things:
            n = min(k for k in things if k or len(sheets) == 1 or 0 in things)
            n = max(things) if n == 0 and 1 not in things else 1 if 1 in things else n
            made[name] = (n, things[n])
    xmls = {}
    count = _numbered(foot, sheets) or None
    count_h = _numbered(head, sheets) or None
    told: set = set()
    begin = int(first_off)                       # the section with which the header starts
    for p_, (_, ns) in enumerate(parts):
        with_ = made if p_ >= begin else {k: v for k, v in made.items() if 0 in (head if k == "header" else foot)}
        W, H = sheets[ns[0]].w, sheets[ns[0]].h
        inks = [ink(pages[n], sheets[n]) for n in ns]
        x0, x1 = max(0, min(i[0] for i in inks)), min(W, max(i[2] for i in inks))
        for name, (n, things) in with_.items():
            b = _round(i.box for i in things)
            x0, x1 = min(x0, max(0, b[0])), max(x1, min(W, b[2]))
        # equal edges left and right make “in the middle” the middle of the paper
        side = min(x0, W - x1)
        if abs(x0 - (W - x1)) < 60 and side > 8:
            x0, x1 = side, W - side
        x0, x1 = max(4, x0), min(W - 4, x1)
        top = max(3, min(i[1] for i in inks) - 1)
        low = max(i[3] for i in inks)
        if "header" in with_:
            top = max(top, _round(i.box for i in with_["header"][1])[3] + 2) if min(i[1] for i in inks) >= _round(i.box for i in with_["header"][1])[3] else top
        foot_top = _round(i.box for i in made["footer"][1])[1] if "footer" in with_ else H - 6
        bottom = max(6, H - max(low + 4, foot_top - 1)) if foot_top > low and "footer" in with_ else max(6, H - low - 30)      # some room for what somebody adds
        bottom = min(bottom, H - low - 2) if H - low - 2 > 6 else bottom
        for name, (n, things) in with_.items():
            if name in xmls:
                continue
            M.pegs = []
            y = _round(i.box for i in things)[1]
            c = count if name == "footer" else count_h
            M.page = _numbers(things)[c[0]] if c else None      # this number counts the pages
            lay, _ = M.lay(flat(things), x0, x1, y)
            peg = M.tiny(1, "".join(M.picture(q, 1) for q in M.pegs)) if M.pegs else ""
            lay += "" if lay.endswith("</w:p>") else M.tiny()
            M.page = None
            xmls[name] = (peg + lay, y, _round(i.box for i in things)[3])
        for j, n in enumerate(ns):
            M.pegs = []
            lay, _ = M.lay(pages[n], x0, x1, top + 1)
            brk = "<w:pageBreakBefore/>" if j else ""
            body.append(M.tiny(1, "".join(M.picture(q, 1) for q in M.pegs), brk) + lay)
        if body[-1].endswith("</w:tbl>"):
            body.append(M.tiny())
        tw = lambda v: round(20 * v)
        refs = "".join(f'<w:{k}Reference w:type="default" r:id="{M.link(k, k + "1.xml")}"/>' for k in xmls if k not in told)
        told |= set(xmls)
        start = f'<w:pgNumType w:start="{(count or count_h)[1]}"/>' if p_ == 0 and (count or count_h) and (count or count_h)[1] != 1 else ""
        sect = (f'<w:sectPr>{refs}<w:pgSz w:w="{tw(W)}" w:h="{tw(H)}"{" w:orient=" + chr(34) + "landscape" + chr(34) if W > H else ""}/><w:pgMar w:top="{tw(top)}" w:right="{tw(W - x1)}" w:bottom="{tw(bottom)}" w:left="{tw(x0)}" w:header="{tw(max(0, xmls["header"][1] - (1 if "header" in xmls else 0))) if "header" in xmls else 200}" '
                f'w:footer="{tw(max(0, H - xmls["footer"][2] - 3)) if "footer" in xmls else 200}" w:gutter="0"/>{start}</w:sectPr>')
        if p_ < len(parts) - 1:
            body.append(f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/>{sect}</w:pPr></w:p>')
        else:
            body.append(sect)
    _zip(M, "".join(body), xmls, Path(target), title, lang)
    return {"pages": len(sheets), "tables": sum(x.count("<w:tbl>") for x in body), "pictures": len(M.media), "header": bool(xmls)}


def _zip(M: Maker, body: str, xmls: dict, target: Path, title: str, lang: str) -> None:
    code = {"fr": "fr-FR", "ar": "ar-TN", "en": "en-US"}.get(lang, "fr-FR")
    parts = {**{f"{k}1.xml": v[0] for k, v in xmls.items()}}
    styles = (TOP + f'<w:styles {W_NS}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman" w:eastAsia="Times New Roman"/><w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="{code}" w:bidi="ar-TN"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:widowControl w:val="0"/></w:pPr></w:pPrDefault></w:docDefaults>'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style><w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:uiPriority w:val="99"/><w:semiHidden/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/></w:tblPr></w:style></w:styles>')
    rel = lambda only=None: TOP + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + ('<Relationship Id="rId1" Type="%s/styles" Target="styles.xml"/><Relationship Id="rId2" Type="%s/settings" Target="settings.xml"/>' % (REL, REL) if only is None else "") + "".join(f'<Relationship Id="{i}" Type="{REL}/{k}" Target={quoteattr(CLEAN.sub("", t))}{" TargetMode=" + chr(34) + "External" + chr(34) if o else ""}/>' for (k, t, o), i in M.rels.items() if only is None or k in only) + "</Relationships>"
    kind = lambda n: "header" if n.startswith("header") else "footer"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", TOP + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Default Extension="jpeg" ContentType="image/jpeg"/>'
                   + "".join(f'<Override PartName="/word/{n}" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{t}+xml"/>' for n, t in [("document.xml", "document.main"), ("styles.xml", "styles"), ("settings.xml", "settings"), *((n, kind(n)) for n in parts)]) + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
        z.writestr("_rels/.rels", TOP + f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
        z.writestr("docProps/core.xml", TOP + f'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{escape(CLEAN.sub("", title))}</dc:title></cp:coreProperties>')
        z.writestr("word/styles.xml", styles)
        z.writestr("word/settings.xml", TOP + f'<w:settings {W_NS}><w:zoom w:percent="100"/><w:defaultTabStop w:val="720"/><w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>')
        z.writestr("word/document.xml", TOP + f"<w:document {W_NS}><w:body>{body}</w:body></w:document>")
        z.writestr("word/_rels/document.xml.rels", rel())
        for n, x in parts.items():
            z.writestr(f"word/{n}", TOP + f'<w:{"hdr" if kind(n) == "header" else "ftr"} {W_NS}>{x}</w:{"hdr" if kind(n) == "header" else "ftr"}>')
            z.writestr(f"word/_rels/{n}.rels", rel(("image", "hyperlink")))
        for n, b in M.media.items():
            z.writestr(f"word/media/{n}", b)


def equations(sheets: list, tell=lambda *_: None, most=150) -> int:
    """Formulas that the eyes read without a doubt become real equations of Word. The others stay pictures, and look the same."""
    from . import eyes, formulas, maths
    if not eyes.ready():
        return 0
    good, todo = 0, [w for s in sheets for w in s.forms if hasattr(w.pic, "image") and isinstance(w.tex, str) and w.tex != "\ufffd"][:most]
    for n, w in enumerate(todo):
        tell(n, len(todo))
        try:
            tex, sure = formulas._best(w.pic.image, DPI / 72, formulas._letters(w.tex if isinstance(w.tex, str) else ""))
            maths.omml(tex)
        except Exception:                        # it stays a picture
            continue
        if re.search(r"\\c?d?frac|\\sqrt|\\sum|\\overrightarrow", tex) and tex.count("(") == tex.count(")") and "\\left" not in tex:
            tex = re.sub(r"\\(?:big|Big|bigg|Bigg)[lr]?(?=[()])", "", tex).replace("(", "\\left(").replace(")", "\\right)")      # brackets as tall as what they hold
        if sure >= .93 and not re.search(r"\\(?:text|mbox)\{[^}]{12,}|\\begin\{array", tex):
            w.tex, good = (tex, sure), good + 1
    return good


def photos(pdf, sheets: list, tell=lambda *_: None, most=12) -> list[int]:
    """Pages that are only a photo: the eyes rebuild the first ones, and where they cannot the photo itself stands on the page."""
    from . import eyes, remake
    left, n = [], 0
    for k, S in enumerate(s for s in sheets if s.scan):
        im = pdf[S.n].render(scale=200 / 72).to_pil().convert("RGB")
        ok = False
        if n < most and eyes.ready():
            tell(k, sum(s.scan for s in sheets))
            try:
                ok = from_photo(S, im, remake.make(im))
            except Exception as e:               # one odd page does not stop the others
                print(f"A page could not be rebuilt: {type(e).__name__}", flush=True)
            n += 1
        if not ok:
            S.words, S.lines, S.fills, S.pics, S.forms = [], [], [], [], []
            b = io.BytesIO()
            im.save(b, "JPEG", quality=85)
            p = Thing("pic", (0, 0, S.w, S.h), under=True, whole=False, data=b.getvalue())
            S.items = [p]
            left.append(S.n)
    return left


def arrived(sheets: list, target: Path) -> tuple[list[int], list[str]]:
    """The words of the pages against those of the finished file: [arrived, there were], and which ones are missing."""
    solid = lambda l: Counter(x for t in l for x in re.findall(r"\w+", t.replace("\u00ad", "").lower()))
    with zipfile.ZipFile(target) as z:
        parts = [z.read(n).decode("utf-8") for n in z.namelist() if re.fullmatch(r"word/(?:document|header\d|footer\d)\.xml", n)]
    text = " ".join(" ".join("".join(re.findall(r"<w:t[ >][^<]*|<w:tab/>|<w:br/>|<w:t>[^<]*", p)) for p in x.split("</w:p>")) for x in parts)
    whole = re.sub(r"\s|\u00ad", "", re.sub(r"<[^>]*>|&\w+;", "", re.sub(r"<w:(?:tab|br)/>", " ", text))).lower()
    want = solid(t for s in sheets if s.told and s.words for t in s.told)
    drawn = solid(t for s in sheets for t in s.drawn)
    lost = [w for w in want if w not in whole and w not in drawn and not (w.isdigit() and " PAGE " in "".join(parts))]
    n = sum(want.values())
    return [n - sum(want[w] for w in lost), n], lost[:12]


def docx(src, target, tell=lambda *_: None, most=400, maths=True, plain=False) -> dict:
    """The Word file of a PDF. Pages that are only a photo are left to the caller: `scans` says which."""
    pdf = pdfium.PdfDocument(str(src))
    try:
        n = min(len(pdf), most)
        sheets = []
        for i in range(n):
            tell(i, n)
            sheets.append(read(pdf, i))
        meta = pdf.get_metadata_dict()
        left = photos(pdf, sheets, tell)
        good = equations(sheets) if maths else 0
    finally:
        pdf.close()
    r = write(sheets, Path(target), meta.get("Title") or Path(src).stem, plain=plain)
    r["scans"] = left
    forms = [w for s in sheets for w in s.forms if w.tex != "\ufffd"]
    r["formulas"] = [len(forms), sum(isinstance(w.tex, tuple) for w in forms)]
    r["unread"] = sum(len(s.forms) for s in sheets) - len(forms)
    r["words"], r["missing"] = arrived(sheets, Path(target))
    return r
