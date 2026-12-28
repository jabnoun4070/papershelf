"""Print the library's own editions: text, code, tables and charts on A4 pages."""
from __future__ import annotations

import math
import re
from pathlib import Path
from xml.sax.saxutils import escape, unescape

from PIL import Image as Pic
from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus.doctemplate import LayoutError
from reportlab.platypus import BaseDocTemplate, Flowable, Frame, KeepTogether, LongTable, PageBreak, PageTemplate, Spacer, TableStyle
from reportlab.platypus import Paragraph as _Paragraph

from . import arabic

FONTS = Path(__file__).parent / "fonts"
INK, SOFT, RULE, WASH = HexColor("#1f1d1a"), HexColor("#6a655c"), HexColor("#d9d4c8"), HexColor("#f5f2ea")
SERIES = [HexColor(c) for c in ("#00856a", "#c98216", "#a63a6a", "#3b74c9")]      # checked for colour-blind readers
GREY = HexColor("#b4aea2")
W, H = A4
LEFT, TOP, BOTTOM = 62, 62, 60
WIDE = W - 2 * LEFT
_cover: dict = {}


def _fonts():
    if _cover:
        return
    for name, file in (("Body", "Literata-Regular"), ("Body-Bold", "Literata-Bold"), ("Sans", "DejaVuSans"), ("Mono", "DejaVuSansMono"), ("Mono-Bold", "DejaVuSansMono-Bold"), ("Arabic", "Amiri-Regular"), ("Arabic-Bold", "Amiri-Bold")):
        f = TTFont(name, str(FONTS / f"{file}.ttf"))
        pdfmetrics.registerFont(f)
        _cover[name] = set(f.face.charToGlyph)
    pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body", boldItalic="Body-Bold")
    pdfmetrics.registerFontFamily("Mono", normal="Mono", bold="Mono-Bold", italic="Mono", boldItalic="Mono-Bold")
    pdfmetrics.registerFontFamily("Arabic", normal="Arabic", bold="Arabic-Bold", italic="Arabic", boldItalic="Arabic-Bold")
    pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans", italic="Sans", boldItalic="Sans")


_fonts()


def shape(t: str) -> str:
    """Characters the PDF can hold, on one line."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff\ufffe\uffff\u200d\ufe0f]|[\U0001f000-\U0001faff]", "", t.replace("\t", "    "))


_AR = "[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufefc]+"


def rich(t: str, font="Body") -> str:
    """Escaped text. Letters missing from the main font are set in one that has them."""
    t = shape(t)
    if arabic.RTL.search(t):                    # Arabic words stay together, in reading order; Paragraph gives them their shape
        return "".join(f'<font name="Arabic">{escape(x)}</font>' if arabic.RTL.search(x) else rich(x, font) for x in re.split(f"({_AR}(?:[ ،؛؟!.:]*{_AR})*)", t) if x)
    out, have, odd = [], _cover[font], ""
    for c in t:
        if ord(c) in have or c == "\n":
            if odd:
                out.append(f'<font name="Sans">{escape(odd)}</font>')
                odd = ""
            out.append(escape(c))
        else:
            odd += c if ord(c) in _cover["Sans"] else "\u25a1" if c.strip() else " "
    if odd:
        out.append(f'<font name="Sans">{escape(odd)}</font>')
    return "".join(out)


def _s(name, font, size, lead, before=0, after=0, color=INK, **k):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=lead, spaceBefore=before, spaceAfter=after, textColor=color, alignment=TA_LEFT, **k)


S = {"title": _s("title", "Body-Bold", 21, 26, 0, 6), "by": _s("by", "Body", 10.5, 14, 0, 14, SOFT),
     "h1": _s("h1", "Body-Bold", 14.5, 18, 16, 6, keepWithNext=1), "h2": _s("h2", "Body-Bold", 11.5, 15, 11, 4, keepWithNext=1), "h3": _s("h3", "Body-Bold", 10.3, 14, 8, 3, keepWithNext=1),
     "p": _s("p", "Body", 10.3, 14.6, 0, 6), "li": _s("li", "Body", 10.3, 14.6, 0, 3, leftIndent=14, bulletIndent=2), "small": _s("small", "Body", 8.7, 11.6, 0, 6, SOFT),
     "cap": _s("cap", "Body", 9.2, 12.4, 5, 12), "tcap": _s("tcap", "Body", 9.2, 12.4, 8, 4, keepWithNext=1), "cell": _s("cell", "Body", 8.3, 10.6), "head": _s("head", "Body-Bold", 8.3, 10.6), "quote": _s("quote", "Body", 10, 14.2, 2, 6, SOFT, leftIndent=14)}


def pieces(line, font, size, right=True):
    """One line cut in (text, font, size) from left to right, with Arabic letters joined and in the order they are drawn."""
    out = []
    bold = font.endswith("Bold")
    for ar, t in arabic.runs(line) if right else [(bool(arabic.RTL.search(x)), x) for x in re.split(f"({_AR}(?:[ ،؛؟]*{_AR})*)", line) if x]:
        if ar and not right:
            t = "".join(x for _, x in arabic.runs(t))
        for c in t:
            k = ord(c)
            f = ("Arabic-Bold" if bold else "Arabic") if ar and k in _cover["Arabic"] else font if k in _cover[font] else "Sans"
            c = c if k in _cover[f] else "\u25a1" if c.strip() else " "
            s = size * 1.18 if f.startswith("Arabic") else size
            if out and out[-1][1] == f:
                out[-1][0] += c
            else:
                out.append([c, f, s])
    return out


def pieces_width(ps):
    return sum(pdfmetrics.stringWidth(arabic.MARK.sub("", t), f, s) for t, f, s in ps)


def put(c, x, y, ps):
    """Draw the pieces of a line. Vowel signs stand over the middle of their letter."""
    for t, f, s in ps:
        c.setFont(f, s)
        if arabic.MARK.search(t):
            for u in re.findall("[^\u064b-\u065f\u0670][\u064b-\u065f\u0670]*", t):
                w = pdfmetrics.stringWidth(u[0], f, s)
                c.drawString(x, y, u[0])
                for m in u[1:]:
                    c.drawString(x + w / 2 - .1 * s, y, m)
                x += w
        else:
            c.drawString(x, y, t)
            x += pdfmetrics.stringWidth(t, f, s)
    return x


class Right(Flowable):
    """A paragraph that is read from right to left."""

    def __init__(self, text, style, bullet=None):
        super().__init__()
        self.text, self.style, self.bullet, self.lines = text, style, bullet, None
        self.keepWithNext = getattr(style, "keepWithNext", 0)
        self.spaceBefore, self.spaceAfter = style.spaceBefore, style.spaceAfter

    def getSpaceBefore(self):
        return self.style.spaceBefore

    def getSpaceAfter(self):
        return self.style.spaceAfter

    def wrap(self, aw, ah):
        s, room = self.style, aw - self.style.leftIndent - self.style.rightIndent
        if self.lines is None or self.room != room:
            self.room, self.lines = room, []
            for part in self.text.split("\n"):
                line, wide, gap = [], 0, pdfmetrics.stringWidth(" ", "Arabic", s.fontSize * 1.18)
                for w in part.split():
                    n = pieces_width(pieces(w, s.fontName, s.fontSize))
                    if line and wide + gap + n > room:
                        self.lines.append(" ".join(line))
                        line, wide = [], 0
                    line.append(w)
                    wide += n + (gap if len(line) > 1 else 0)
                self.lines.append(" ".join(line))
        self.width, self.height = aw, len(self.lines) * s.leading * 1.12
        return aw, self.height

    def split(self, aw, ah):
        self.wrap(aw, ah)
        n = int(ah / (self.style.leading * 1.12))
        if n >= len(self.lines):
            return [self]
        if n < 1:
            return []
        a, b = Right("\n".join(self.lines[:n]), self.style, self.bullet), Right("\n".join(self.lines[n:]), self.style)
        return [a, b]

    def draw(self):
        c, s = self.canv, self.style
        c.setFillColor(s.textColor)
        y = self.height - s.fontSize * 1.1
        for k, line in enumerate(self.lines):
            ps = pieces(line, s.fontName, s.fontSize)
            put(c, self.width - s.leftIndent - pieces_width(ps), y, ps)
            if self.bullet and not k:
                b = pieces(self.bullet, s.fontName, s.fontSize)
                put(c, self.width - s.bulletIndent - pieces_width(b), y, b)
            y -= s.leading * 1.12


def Paragraph(markup, style, bulletText=None):
    """A paragraph of any language."""
    if arabic.RTL.search(markup):
        plain = unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", markup)))
        if arabic.is_rtl(plain, .7):
            return Right(plain, style, bulletText)
        markup = re.sub(r'<font name="Arabic">(.*?)</font>', lambda m: '<font name="Arabic">' + escape("".join(x for _, x in arabic.runs(unescape(m[1])))) + "</font>", markup)
    return _Paragraph(markup, style, bulletText=bulletText)


class Mark(Flowable):
    """An entry of the table of contents."""
    width = height = 0

    def __init__(self, text, level):
        super().__init__()
        self.text, self.level, self.keepWithNext = text, level, 1

    def wrap(self, *_):
        return 0, 0

    def draw(self):
        doc = self.canv
        key = f"s{id(self)}"
        doc.bookmarkHorizontal(key, 0, 14)
        last = getattr(doc, "_deep", -1)
        level = min(self.level, last + 1)
        doc._deep = level
        doc.addOutlineEntry(shape(self.text)[:110], key, level, closed=level > 0)


class Code(Flowable):
    """Program text with line numbers. Long lines continue under themselves."""
    SIZE, LEAD = 7.7, 10.2

    def __init__(self, text, start=1, numbers=True, marks=None, fit=False):
        super().__init__()
        self.rows = []
        if fit:                                 # keep a layout made with spaces
            long = sorted(len(l) for l in text.split("\n"))[-1:]
            self.SIZE = max(5.4, min(self.SIZE, (WIDE - 18) / (long[0] or 1) / .602))
            self.LEAD = self.SIZE * 1.33
        self.gut = 30 if numbers else 8
        w = pdfmetrics.stringWidth("0", "Mono", self.SIZE)
        most = int((WIDE - self.gut - 8) / w)
        for n, line in enumerate(text.split("\n"), start):
            line = shape(line).rstrip()
            pad = len(line) - len(line.lstrip())
            first, extra = True, " " * min(pad + 4, most // 2)
            while True:
                piece, line = line[:most], line[most:]
                self.rows.append((n if first and numbers else None, piece, bool(marks and n in marks)))
                if not line:
                    break
                first, line = False, extra + line

    def wrap(self, aw, ah):
        return WIDE, len(self.rows) * self.LEAD + 12

    def split(self, aw, ah):
        n = int((ah - 12) / self.LEAD)
        if n < 3 or n >= len(self.rows):
            return [] if n < 3 else [self]
        a, b = Code.__new__(Code), Code.__new__(Code)
        for part, rows in ((a, self.rows[:n]), (b, self.rows[n:])):
            Flowable.__init__(part)
            part.rows, part.gut, part.SIZE, part.LEAD = rows, self.gut, self.SIZE, self.LEAD
        return [a, b]

    def draw(self):
        c, h = self.canv, len(self.rows) * self.LEAD + 8
        c.setFillColor(WASH)
        c.rect(0, 2, WIDE, h, stroke=0, fill=1)
        y = h - 8
        for n, t, bold in self.rows:
            if n:
                c.setFont("Mono", 6.2)
                c.setFillColor(GREY)
                c.drawRightString(self.gut - 8, y, str(n))
            c.setFont("Mono-Bold" if bold else "Mono", self.SIZE)
            c.setFillColor(INK)
            if arabic.is_rtl(t):
                ps = pieces(t, "Mono", self.SIZE)
                put(c, WIDE - 8 - pieces_width(ps), y, ps)
            elif arabic.RTL.search(t):
                put(c, self.gut, y, pieces(t, "Mono", self.SIZE, False))
            else:
                c.drawString(self.gut, y, "".join(k if ord(k) in _cover["Mono"] else "\u25a1" for k in t))
            y -= self.LEAD


class Draw(Flowable):
    """A chart: a function that draws in a box of a given height."""

    def __init__(self, fn, height, width=WIDE):
        super().__init__()
        self.fn, self.w, self.h = fn, width, height

    def wrap(self, *_):
        return self.w, self.h

    def draw(self):
        self.canv.saveState()
        self.fn(self.canv, self.w, self.h)
        self.canv.restoreState()


class Photo(Flowable):
    def __init__(self, im, width, height, border=False):
        super().__init__()
        self.im, self.w, self.h, self.border = im, width, height, border

    def wrap(self, *_):
        return self.w, self.h

    def draw(self):
        self.canv.drawImage(ImageReader(self.im), 0, 0, self.w, self.h, mask="auto")
        if self.border:
            self.canv.setStrokeColor(RULE)
            self.canv.setLineWidth(.6)
            self.canv.rect(0, 0, self.w, self.h)


def text_width(t, size, font="Body"):
    if arabic.RTL.search(t):
        return pieces_width(pieces(t, font, size))
    return pdfmetrics.stringWidth(t, font, size)


def cut(t, room, size, font="Body"):
    t = shape(str(t)).replace("\n", " ")
    if text_width(t, size, font) <= room:
        return t
    while t and text_width(t + "…", size, font) > room:
        t = t[:-1]
    return t.rstrip() + "…"


def say(c, x, y, t, size=8.4, color=INK, font="Body", align="l"):
    """Draw one line of text, whatever its letters."""
    t = shape(str(t))
    if arabic.RTL.search(t):
        ps = pieces(t, font, size, arabic.is_rtl(t))
        c.setFillColor(color)
        return put(c, x - {"l": 0, "r": 1, "c": .5}[align] * pieces_width(ps), y, ps)
    if any(ord(k) not in _cover[font] for k in t):
        font = "Sans" if font != "Mono" else font
        t = "".join(k if ord(k) in _cover[font] else "\u25a1" for k in t)
    c.setFont(font, size)
    c.setFillColor(color)
    {"l": c.drawString, "r": c.drawRightString, "c": c.drawCentredString}[align](x, y, t)


class Sheet:
    """Collects the content, then prints it."""

    def __init__(self, title, by="", landscape=False):
        self.title, self.flow, self.figures, self.tables = title, [], 0, 0
        self.flow += [Paragraph(rich(title, "Body-Bold"), S["title"])]
        if by:
            self.flow.append(Paragraph(rich(by), S["by"]))

    def h(self, text, level=1):
        self.flow += [Mark(text, level - 1), Paragraph(rich(text, "Body-Bold"), S[f"h{min(level, 3)}"])]

    def p(self, text, style="p", raw=False, to=None, tight=False, big=False):
        if to or tight:                         # a line of a letter
            from reportlab.lib.styles import ParagraphStyle
            side = {"end": 0 if arabic.is_rtl(text) else 2, "middle": 1, "both": 4}.get(to, 2 if arabic.is_rtl(text) else 0)
            base = S[style]
            st = ParagraphStyle(f"{style}-{to}-{tight}-{big}-{side}", parent=base, alignment=side, **({"fontSize": 16, "leading": 21, "spaceBefore": 14, "spaceAfter": 16} if big else {"spaceAfter": 1} if tight else {}))
            self.flow.append(Paragraph(rich(text, "Body-Bold" if big else "Body"), st))
        elif len(text) > 9000 and not raw:      # one paragraph without end would take minutes to break into lines
            for piece in re.findall(r"(?s).{1,6000}(?:\s|$)|.{1,6000}", text):
                self.p(piece, style)
        elif text.strip():
            self.flow.append(Paragraph(text if raw else rich(text).replace("\n", "<br/>"), S[style]))

    def li(self, text, raw=False, mark="•"):
        self.flow.append(Paragraph(text if raw else rich(text), S["li"], bulletText=mark))

    def code(self, text, start=1, numbers=True, marks=None, fit=False):
        self.flow += [Spacer(1, 2), Code(text.strip("\n") if not numbers else text.rstrip(), start, numbers, marks, fit), Spacer(1, 8)]

    def figure(self, thing, caption):
        self.figures += 1
        self.flow.append(KeepTogether([Spacer(1, 6), thing, Paragraph(f"Figure {self.figures}: " + rich(caption), S["cap"])]))

    def chart(self, fn, height, caption):
        self.figure(Draw(fn, height), caption)

    def picture(self, im, caption="", most=560, border=False, wide=0):
        """im: a Pillow picture. It is never drawn larger than it is worth. wide: its true width in points, when it is known."""
        im = flat(im)
        s = min(WIDE / im.width, most / im.height, wide / im.width if wide else .75)
        ph = Photo(im, im.width * s, im.height * s, border)
        if caption:
            self.figure(ph, caption)
        else:
            self.flow += [ph, Spacer(1, 8)]

    def table(self, rows, caption="", head=True, widths=None, plain=False):
        rows = [[("" if v is None else str(v)) for v in r] for r in rows]
        n = max((len(r) for r in rows), default=0)
        if not n:
            return
        rows = [r + [""] * (n - len(r)) for r in rows]
        side = "LEFT"
        if arabic.is_rtl(" ".join(rows[0])):    # the first column of an Arabic table is on the right
            rows, widths, side = [r[::-1] for r in rows], widths and widths[::-1], "RIGHT"
        if not widths:
            want = [min(max([text_width(shape(r[k])[:60], 8.3, "Body-Bold" if head and not i else "Body") for i, r in enumerate(rows[:60])] + [14]), 190) + 12 for k in range(n)]
            room = WIDE
            if sum(want) > room:                # wide columns give way first
                small = room / n
                spare = sum(max(small - w, 0) for w in want)
                big = sum(w for w in want if w > small)
                over = room - sum(w for w in want if w <= small)
                want = [w if w <= small else max(small * .8, w / big * over) for w in want]
                want = [w * room / sum(want) for w in want]
            widths = want
        num = [head and any(r[k].strip() for r in rows[1:]) and all(re.fullmatch(r"\s*[-+−]?[\d\s.,]*\d\s?%?|—|", r[k]) for r in rows[1:]) for k in range(n)]
        data = []
        for i, r in enumerate(rows):
            st = S["head"] if head and not i else S["cell"]
            r = [_fold(v, widths[k] - 10, st) for k, v in enumerate(r)]
            data.append([Paragraph(rich(v[:600], st.fontName).replace("\n", "<br/>"), ParagraphStyle("r", parent=st, alignment=2) if num[k] and n > 1 else st) for k, v in enumerate(r)])
        t = LongTable(data, colWidths=widths, repeatRows=1 if head else 0, hAlign=side, splitInRow=1)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), .4, RULE), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                               ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)] + ([("LINEABOVE", (0, 0), (-1, 0), .9, INK), ("LINEBELOW", (0, 0), (-1, 0), .7, INK)] if head else [])))
        t.plain = rows
        if caption:
            self.tables += 1
            self.flow.append(Paragraph(f"Table {self.tables}: " + rich(caption), S["tcap"]))
        self.flow += [t, Spacer(1, 10)]

    def space(self, h=8):
        self.flow.append(Spacer(1, h))

    def new_page(self):
        self.flow.append(PageBreak())

    def save(self, path, author=""):
        def foot(c, doc):
            c.saveState()
            say(c, W / 2, 32, str(doc.page), 8.5, SOFT, align="c")
            c.restoreState()
        def build(flow):
            doc = BaseDocTemplate(str(path), pagesize=A4, title=shape(self.title), author=shape(author), creator="Papershelf", invariant=1)
            doc.addPageTemplates([PageTemplate("p", [Frame(LEFT, BOTTOM, WIDE, H - TOP - BOTTOM, 0, 0, 0, 0)], onPage=foot)])
            doc.build(flow)
        safe = list(self.flow)
        try:
            build(self.flow)
        except LayoutError:                     # a cell taller than a page: print the tables as text
            flow = []
            for x in safe:
                for r in getattr(x, "plain", [None]):
                    flow.append(x if r is None else Paragraph(rich("  |  ".join(c for c in r if c.strip())[:9000]) or "&nbsp;", S["p"]))
            build(flow)


def _fold(v, room, style):
    """Break names such as fusion_simple_average where a reader would."""
    out = []
    for w in v.split(" "):
        if len(w) > 8 and text_width(shape(w), style.fontSize, style.fontName) > room:
            line, rows = "", []
            for part in re.split(r"(?<=[_./:\\-])|(?<=[a-z])(?=[A-Z])", w):
                if line and text_width(shape(line + part), style.fontSize, style.fontName) > room:
                    rows.append(line)
                    line = ""
                line += part
            w = "\n".join(rows + [line])
        out.append(w)
    return " ".join(out)


def flat(im):
    """No transparency, and no more pixels than a printed page can show."""
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        im = im.convert("RGBA")
        back = Pic.new("RGB", im.size, "white")
        back.paste(im, mask=im.getchannel("A"))
        im = back
    elif im.mode != "RGB":
        im = im.convert("RGB")
    if max(im.size) > 2600:
        im = im.copy()
        im.thumbnail((2600, 2600))
    return im


# ---------- charts ----------

def nice(lo, hi, n=5):
    """Round axis marks."""
    if hi <= lo:
        hi = lo + (abs(lo) or 1)
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw * .999)
    a = math.floor(lo / step + 1e-9) * step
    out = []
    while a <= hi + step * .999:
        out.append(round(a, 12))
        if a >= hi - 1e-12 * step:
            break
        a += step
    return out


def num(v, digits=3):
    """A number as people write it."""
    if v is None or isinstance(v, float) and not math.isfinite(v):
        return "—"
    if isinstance(v, int) or float(v).is_integer() and abs(v) < 1e15:
        return f"{int(v):,}"
    a = abs(v)
    if a >= 1000:
        return f"{v:,.0f}"
    if a and a < 10 ** -(digits + 1):
        return f"{v:.1e}"
    return f"{v:.{max(0, digits - max(0, math.floor(math.log10(a)) + 1)) if a >= 1 else digits}f}".rstrip("0").rstrip(".") or "0"


def bars(items, unit="", total=None, color=0, most=None):
    """Horizontal bars. items: (label, value[, True to highlight])."""
    room = 17
    h = len(items) * room + 6

    def fn(c, w, height):
        name = min(190, max(text_width(str(i[0])[:44], 8.6) for i in items) + 10)
        top = most or max(i[1] for i in items) or 1
        end = w - name - 62
        for k, it in enumerate(items):
            y = height - (k + 1) * room + 2
            say(c, name - 8, y + 3.2, cut(it[0], name - 9, 8.6), 8.6, align="r")
            c.setFillColor(GREY if len(it) > 2 and not it[2] else SERIES[color])
            bw = max(1.2, it[1] / top * end)
            r = min(2.4, bw / 2)
            p = c.beginPath()
            p.moveTo(name, y)
            p.lineTo(name + bw - r, y)
            p.curveTo(name + bw - r * .45, y, name + bw, y + r * .45, name + bw, y + r)
            p.lineTo(name + bw, y + 11 - r)
            p.curveTo(name + bw, y + 11 - r * .45, name + bw - r * .45, y + 11, name + bw - r, y + 11)
            p.lineTo(name, y + 11)
            p.close()
            c.drawPath(p, stroke=0, fill=1)
            say(c, name + bw + 5, y + 3.2, (num(it[1]) + unit) if total is None else f"{num(it[1])} ({it[1] / total:.0%})", 8.4, SOFT)
    return fn, h


def histogram(counts, edges, unit="", mark=None):
    def fn(c, w, h):
        x0, y0, pw, ph = 40, 24, w - 52, h - 36
        ticks = nice(0, max(counts))
        for t in ticks:
            y = y0 + t / ticks[-1] * ph
            c.setStrokeColor(RULE if t else SOFT)
            c.setLineWidth(.5)
            c.line(x0, y, x0 + pw, y)
            say(c, x0 - 5, y - 3, num(t), 7.8, SOFT, align="r")
        n, bw = len(counts), pw / len(counts)
        for k, v in enumerate(counts):
            if v:
                c.setFillColor(SERIES[0])
                c.rect(x0 + k * bw + .6, y0, max(bw - 1.2, .8), v / ticks[-1] * ph, stroke=0, fill=1)
        lo, hi = edges[0], edges[-1]
        for t in nice(lo, hi, 6):
            if lo - 1e-9 <= t <= hi + 1e-9:
                say(c, x0 + (t - lo) / ((hi - lo) or 1) * pw, y0 - 11, num(t) + unit, 7.8, SOFT, align="c")
        if mark is not None and lo <= mark[0] <= hi:
            x = x0 + (mark[0] - lo) / ((hi - lo) or 1) * pw
            c.setStrokeColor(SOFT)
            c.setLineWidth(1)
            c.setDash(5, 3)
            c.line(x, y0, x, y0 + ph + 2)
            c.setDash()
            say(c, x + (4 if x < x0 + pw * .75 else -4), y0 + ph + 2, mark[1], 8, INK, align="l" if x < x0 + pw * .75 else "r")
    return fn, 168


def line(xs, series, label=str, ticks=None):
    """One to four lines over the same x. series: (name, values)."""
    def fn(c, w, h):
        many = len(series) > 1
        x0, y0, pw, ph = 46, 24, w - 60, h - (52 if many else 36)
        vals = [v for _, s in series for v in s if v is not None]
        lo, hi = min(vals), max(vals)
        t = nice(min(lo, 0) if lo >= 0 and lo < .6 * hi else lo, hi)
        a, b = t[0], t[-1]
        for v in t:
            y = y0 + (v - a) / (b - a) * ph
            c.setStrokeColor(RULE)
            c.setLineWidth(.5)
            c.line(x0, y, x0 + pw, y)
            say(c, x0 - 5, y - 3, num(v), 7.8, SOFT, align="r")
        n = len(xs)
        fx = lambda k: x0 + (k / (n - 1) if n > 1 else .5) * pw
        step = max(1, math.ceil(n / 7))
        for k in range(0, n, step):
            say(c, fx(k), y0 - 11, cut(label(xs[k]), pw / 6, 7.8), 7.8, SOFT, align="c" if 0 < k < n - 1 else "l" if not k else "r")
        for q, (name, s) in enumerate(series[:4]):
            c.setStrokeColor(SERIES[q])
            c.setLineWidth(1.6)
            c.setLineJoin(1)
            p, pen = c.beginPath(), False
            for k, v in enumerate(s):
                if v is None:
                    pen = False
                    continue
                y = y0 + (v - a) / (b - a) * ph
                (p.lineTo if pen else p.moveTo)(fx(k), y)
                pen = True
            c.drawPath(p)
            if many:
                c.setFillColor(SERIES[q])
                x = x0 + q * pw / 4
                c.rect(x, h - 12, 9, 3, stroke=0, fill=1)
                say(c, x + 13, h - 14, cut(name, pw / 4 - 18, 8.2), 8.2)
    return fn, 190


def scatter(x, y, xn, yn):
    def fn(c, w, h):
        x0, y0, pw, ph = 50, 36, w - 64, h - 46
        tx, ty = nice(min(x), max(x)), nice(min(y), max(y))
        fx, fy = (lambda v: x0 + (v - tx[0]) / (tx[-1] - tx[0]) * pw), (lambda v: y0 + (v - ty[0]) / (ty[-1] - ty[0]) * ph)
        c.setLineWidth(.5)
        for v in ty:
            c.setStrokeColor(RULE)
            c.line(x0, fy(v), x0 + pw, fy(v))
            say(c, x0 - 5, fy(v) - 3, num(v), 7.8, SOFT, align="r")
        for v in tx:
            say(c, fx(v), y0 - 11, num(v), 7.8, SOFT, align="c")
        c.setFillColor(SERIES[0])
        c.setFillAlpha(.35 if len(x) > 200 else .6)
        r = 1.6 if len(x) > 600 else 2.4
        for a, b in zip(x, y):
            c.circle(fx(a), fy(b), r, stroke=0, fill=1)
        c.setFillAlpha(1)
        say(c, x0 + pw / 2, y0 - 25, cut(xn, pw, 8.6), 8.6, align="c")
        c.saveState()
        c.translate(11, y0 + ph / 2)
        c.rotate(90)
        say(c, 0, 0, cut(yn, ph, 8.6), 8.6, align="c")
        c.restoreState()
    return fn, 240


def _tone(v):
    """Pale to deep green."""
    a, b = (0xf3, 0xf6, 0xf1), (0x00, 0x5c, 0x4a)
    v = min(max(v, 0), 1)
    return HexColor("#%02x%02x%02x" % tuple(int(p + (q - p) * v) for p, q in zip(a, b)))


def grid(rows, cols, values, fmt=num, top=None, left="", above=""):
    """A table of shaded cells."""
    n, m = len(rows), len(cols)

    def size():
        name = min(150, max(text_width(str(r), 8.2) for r in rows) + 12)
        cw = min(54, (WIDE - name) / m)
        return name, cw, max(17, min(24, cw * .6))
    name, cw, ch = size()
    slant = max(text_width(str(c), 8) for c in cols) > cw - 4
    head = min(74, max(text_width(str(c), 8) for c in cols) * .72 + 12) if slant else 16

    def fn(c, w, h):
        y = h - (12 if above else 0) - head
        if above:
            say(c, name, h - 8, above, 8, SOFT)
        most = top or max((v for r in values for v in r if v is not None), default=1) or 1
        for k, t in enumerate(cols):
            c.saveState()
            c.translate(name + k * cw + cw / 2, y + 4)
            if slant:
                c.rotate(42)
            say(c, 0, 0, cut(t, 96 if slant else cw, 8), 8, align="l" if slant else "c")
            c.restoreState()
        for i, r in enumerate(values):
            yy = y - (i + 1) * ch
            say(c, name - 7, yy + ch / 2 - 3, cut(rows[i], name - 9, 8.2), 8.2, align="r")
            for k, v in enumerate(r):
                if v is None:
                    continue
                q = abs(v) / most
                c.setFillColor(_tone(q))
                c.rect(name + k * cw + .7, yy + .7, cw - 1.4, ch - 1.4, stroke=0, fill=1)
                if cw > 22:
                    say(c, name + k * cw + cw / 2, yy + ch / 2 - 2.8, fmt(v), 7.4, white if q > .55 else INK, align="c")
    return fn, n * ch + head + (14 if above else 2)
