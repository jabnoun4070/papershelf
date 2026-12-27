"""Bind exercises from several documents into a new PDF.

The exercises keep their exact print. Everything around them is removed from the file, not only
hidden, so a solution on the same page cannot be copied out of the new sheet. The new PDF carries
the list of its sources.
"""
from __future__ import annotations

import io
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

import numpy as np
import pikepdf
import pypdfium2 as pdfium
from pikepdf import Array, Dictionary, Name, Operator

NOTE = "papershelf.json"            # the list of sources inside the PDF
PW, PH = 595.28, 841.89
LEFT, RIGHT, TOP, BOTTOM = 57.0, 57.0, 48.0, 58.0
WIDTH = PW - LEFT - RIGHT
WIDTHS = json.loads((Path(__file__).parent / "widths.json").read_text(encoding="utf-8"))
SWAP = {"\u2212": "-", "\u2010": "-", "\u2011": "-", "\u202f": "\xa0", "\u2009": " ", "→": "->", "≤": "<=", "≥": ">=", "≠": "!=", "\t": "    ", "∈": "in", "✓": "v"}


class Unsafe(Exception):
    """The text of this page cannot be separated safely; a picture is used instead."""


def ansi(t: str) -> bytes:
    return "".join(SWAP.get(c, c) for c in t).encode("cp1252", "replace")


def width(t: str, font="r", size=11.0) -> float:
    if font == "c":
        return len(ansi(t)) * .6 * size
    return sum(WIDTHS[font][b] for b in ansi(t)) * size / 1000


def literal(t: str) -> str:
    return "(" + "".join(chr(b) if 32 <= b < 127 and b not in b"()\\" else f"\\{b:03o}" for b in ansi(t)) + ")"


# -------------------------------------------------------------- cut a place out of a page

def _mul(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def _has_text(form, depth=0) -> bool:
    if depth > 4:
        return True
    if any(str(op) in ("Tj", "TJ", "'", '"') for _, op in pikepdf.parse_content_stream(form)):
        return True
    res = form.get("/Resources", {}).get("/XObject", {})
    return any(x.get("/Subtype") == "/Form" and _has_text(x, depth + 1) for x in res.values())


def _keep(page, rect):
    """The drawing orders of a page without the text and pictures outside the rectangle (in PDF units)."""
    x0, y0, x1, y1 = rect
    res = page.obj.get("/Resources") or Dictionary()
    xo = res.get("/XObject", {})
    unit = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    ctm, stack, tm, line, lead, used, out = unit, [], unit, unit, 0.0, set(), []

    def shown():
        m = _mul(tm, ctm)
        return y0 <= m[5] <= y1 and x0 - 6 <= m[4] <= x1 + 6

    def down(tx, ty):
        nonlocal tm, line
        line = _mul((1, 0, 0, 1, tx, ty), line)
        tm = line
    for args, op in pikepdf.parse_content_stream(page):
        o = str(op)
        if o in ("BDC", "BMC", "EMC", "MP", "DP"):          # these can carry a hidden copy of the text
            continue
        if o == "q":
            stack.append((ctm, lead))
        elif o == "Q":
            if stack:
                ctm, lead = stack.pop()
        elif o == "cm":
            ctm = _mul(tuple(float(v) for v in args), ctm)
        elif o == "BT":
            tm = line = unit
        elif o == "TL":
            lead = float(args[0])
        elif o in ("Td", "TD"):
            if o == "TD":
                lead = -float(args[1])
            down(float(args[0]), float(args[1]))
        elif o == "Tm":
            tm = line = tuple(float(v) for v in args)
        elif o == "T*":
            down(0, -lead)
        elif o in ("Tj", "TJ", "'", '"'):
            if o in "'\"":
                down(0, -lead)
            if not shown():
                if o in "'\"":
                    if o == '"':
                        out += [([args[0]], Operator("Tw")), ([args[1]], Operator("Tc"))]
                    out.append(([], Operator("T*")))
                continue
        elif o == "Do":
            x = xo.get(str(args[0]))
            if x is None:
                continue
            if x.get("/Subtype") == "/Form":
                if _has_text(x):
                    raise Unsafe("text inside a form")
            else:
                pts = [_mul((1, 0, 0, 1, a, b), ctm)[4:] for a in (0, 1) for b in (0, 1)]
                if max(p[1] for p in pts) < y0 or min(p[1] for p in pts) > y1 or max(p[0] for p in pts) < x0 or min(p[0] for p in pts) > x1:
                    continue
            used.add(str(args[0]))
        elif o == "INLINE IMAGE" or o == "BI":
            p = _mul((1, 0, 0, 1, .5, .5), ctm)
            if not (y0 <= p[5] <= y1 and x0 <= p[4] <= x1):
                continue
        out.append((args, op))
    return pikepdf.unparse_content_stream(out), used


class Source:
    """One PDF that exercises are taken from."""

    def __init__(self, path, into: pikepdf.Pdf, scanned=()):
        self.path, self.into, self.scanned = path, into, set(scanned)
        self.pike, self.fium = pikepdf.open(path), pdfium.PdfDocument(str(path))
        self.res: dict = {}

    def close(self):
        self.pike.close()
        self.fium.close()

    def rect(self, seg):
        """From the top-left of the shown page to PDF units."""
        n, x0, t, x1, b = seg
        l, _, _, up = self.fium[n - 1].get_bbox()
        return l + x0, up - b, l + x1, up - t

    def breaks(self, seg):
        """Heights where the print can be cut between two lines, never through a frame."""
        n, x0, t, x1, b = seg
        s = 2
        im = np.asarray(self.fium[n - 1].render(scale=s, grayscale=True).to_pil())[int(t * s):int(b * s), int(x0 * s):int(x1 * s)]
        blank = (im > 236).all(axis=1) if im.size else np.zeros(0, bool)
        out, start, self.gaps = [], None, []
        for y, v in enumerate(list(blank) + [False]):
            if v and start is None:
                start = y
            elif not v and start is not None:
                if y - start >= 2 * s:
                    out.append(t + (start + y) / 2 / s)
                    self.gaps.append(y - start)
                start = None
        return out

    def ink(self, seg):
        """The place without its empty borders."""
        n, x0, t, x1, b = seg
        s = 2
        im = np.asarray(self.fium[n - 1].render(scale=s, grayscale=True).to_pil())[int(t * s):int(b * s), int(x0 * s):int(x1 * s)]
        ys = np.where((im < 236).any(axis=1))[0] if im.size else []
        if not len(ys):
            return None
        return [n, x0, float(max(t, t + ys[0] / s - 1.5)), x1, float(min(b, t + ys[-1] / s + 2.5))]

    def cut(self, seg):
        """A form with only this part of the page. Returns (form, width, height)."""
        n = seg[0]
        w, h = seg[3] - seg[1], seg[4] - seg[2]
        page = self.fium[n - 1]
        if n not in self.scanned and not page.get_rotation():
            try:
                r = self.rect(seg)
                data, used = _keep(self.pike.pages[n - 1], r)
                f = self.into.make_stream(data)
                f.Type, f.Subtype = Name.XObject, Name.Form
                f.BBox = Array([round(v, 2) for v in r])
                f.Matrix = Array([1, 0, 0, 1, -round(r[0], 2), -round(r[1], 2)])
                f.Resources = self._resources(n, used)
                if self._right(f, seg, w, h):
                    return f, w, h
            except (Unsafe, pikepdf.PdfError, ValueError, KeyError, TypeError, IndexError):
                pass
        return self._picture(seg, w, h), w, h

    def _resources(self, n, used):
        if n not in self.res:
            src = self.pike.pages[n - 1].obj.get("/Resources") or Dictionary()
            self.res[n] = self.into.copy_foreign(self.pike.make_indirect(Dictionary({k: v for k, v in src.items() if k in ("/Font", "/ColorSpace", "/ExtGState", "/Pattern", "/Shading")})))
            self.res[n, "x"] = {}
        out = Dictionary({k: v for k, v in self.res[n].items()})
        if used:
            src, mine = self.pike.pages[n - 1].obj.Resources.XObject, self.res[n, "x"]
            for k in used:
                if k not in mine:
                    mine[k] = self.into.copy_foreign(src[k])
            out.XObject = Dictionary({k: mine[k] for k in used})
        return out

    def _text(self, seg):
        tp = self.fium[seg[0] - 1].get_textpage()
        r = self.rect(seg)
        t = tp.get_text_bounded(r[0], r[1], r[2], r[3])
        tp.close()
        return t

    def _right(self, form, seg, w, h):
        """The new piece must hold the same letters as the place it comes from, no less and no more."""
        with pikepdf.new() as one:
            pg = one.add_blank_page(page_size=(max(w, 10), max(h, 10)))
            f = one.copy_foreign(form) if self.into is not one else form
            pg.obj.Resources = Dictionary(XObject=Dictionary(X=f))
            pg.obj.Contents = one.make_stream(b"/X Do")
            b = io.BytesIO()
            one.save(b)
        with pdfium.PdfDocument(b.getvalue()) as d:
            tp = d[0].get_textpage()
            got = tp.get_text_range()
            tp.close()

        def letters(t):
            return Counter(c for c in t if c.isalnum())
        a, b = letters(self._text(seg)), letters(got)
        n = max(1, sum(a.values()))
        return sum((a - b).values()) <= max(2, .015 * n) and sum((b - a).values()) <= max(2, .015 * n)

    def _picture(self, seg, w, h):
        s = 220 / 72
        im = self.fium[seg[0] - 1].render(scale=s).to_pil().convert("RGB").crop([int(seg[1] * s), int(seg[2] * s), int(seg[3] * s), int(seg[4] * s)])
        a = np.asarray(im).astype(int)
        if a.size and (a.max(axis=2) - a.min(axis=2)).mean() < 3:
            im = im.convert("L")
        b = io.BytesIO()
        im.save(b, "JPEG", quality=88)
        x = self.into.make_stream(b.getvalue())
        x.Type, x.Subtype, x.Width, x.Height = Name.XObject, Name.Image, im.width, im.height
        x.ColorSpace, x.BitsPerComponent, x.Filter = Name.DeviceGray if im.mode == "L" else Name.DeviceRGB, 8, Name.DCTDecode
        lines = [t.strip() for t in self._text(seg).splitlines() if t.strip()]     # invisible, for search
        step = h / (len(lines) + 1)
        text = "BT 3 Tr /F1 6 Tf " + " ".join(f"1 0 0 1 2 {h - step * (k + 1):.1f} Tm {literal(t)} Tj" for k, t in enumerate(lines)) + " ET"
        f = self.into.make_stream(f"q {w:.2f} 0 0 {h:.2f} 0 0 cm /I Do Q {text}".encode("latin-1"))
        f.Type, f.Subtype, f.BBox = Name.XObject, Name.Form, Array([0, 0, round(w, 2), round(h, 2)])
        f.Resources = Dictionary(XObject=Dictionary(I=x), Font=Dictionary(F1=_font("Times-Roman")))
        return f


def _font(name):
    return Dictionary(Type=Name.Font, Subtype=Name.Type1, BaseFont=Name("/" + name), Encoding=Name.WinAnsiEncoding)


# -------------------------------------------------------------- the sheet

class Sheet:
    def __init__(self, pdf):
        self.pdf, self.pages, self.y = pdf, [], 0
        self.fonts = {"r": "F1", "b": "F2", "i": "F3", "c": "F4"}
        self.forms: list = []
        self.new_page()

    def new_page(self):
        self.pages.append(([], {}))
        self.y = PH - TOP

    @property
    def room(self):
        return self.y - BOTTOM

    def put(self, s):
        self.pages[-1][0].append(s)

    def text(self, x, y, t, font="r", size=11.0):
        self.put(f"BT /{self.fonts[font]} {size:g} Tf 1 0 0 1 {x:.2f} {y:.2f} Tm {literal(t)} Tj ET")

    def form(self, f, x, y, s=1.0):
        k = f"X{len(self.forms)}"
        self.forms.append(f)
        self.pages[-1][1][k] = f
        self.put(f"q {s:.4f} 0 0 {s:.4f} {x:.2f} {y:.2f} cm /{k} Do Q")

    def line(self, y, x0=LEFT, x1=PW - RIGHT, w=.7):
        self.put(f"{w} w {x0:.2f} {y:.2f} m {x1:.2f} {y:.2f} l S")

    def finish(self):
        font = {v: self.pdf.make_indirect(_font(n)) for v, n in (("F1", "Times-Roman"), ("F2", "Times-Bold"), ("F3", "Times-Italic"), ("F4", "Courier"))}
        for n, (ops, forms) in enumerate(self.pages, 1):
            t = str(n)
            ops.append(f"BT /F1 10 Tf 1 0 0 1 {(PW - width(t, 'r', 10)) / 2:.2f} 30 Tm ({t}) Tj ET")
            pg = self.pdf.add_blank_page(page_size=(PW, PH))
            pg.obj.Resources = Dictionary(Font=Dictionary(**font), XObject=Dictionary({"/" + k: v for k, v in forms.items()}))
            pg.obj.Contents = self.pdf.make_stream("\n".join(ops).encode("latin-1"))

    # ---------------- typed text

    def wrap(self, t, font, size, room):
        return ["".join(x for x, _ in r) for r in self.rows([(t, font)], size, room)]

    def rows(self, runs, size, room):
        """Break styled text into rows of (text, font)."""
        words, glue = [], False
        for t, f in runs:
            for w in re.findall(r"\s+|\S+", t):
                if w.isspace():
                    glue = False
                elif glue:
                    words[-1].append((w, f))
                    glue = True
                else:
                    words.append([(w, f)])
                    glue = True

        def size_of(w):
            return sum(width(t, f, size * .92 if f == "c" else size) for t, f in w)
        out, cur, used = [], [], 0.0
        for w in words:
            n = size_of(w)
            if cur and used + width(" ", "r", size) + n > room:
                out.append(cur)
                cur, used = [], 0.0
            while n > room and len(w) == 1 and len(w[0][0]) > 1:        # one very long word
                k = len(w[0][0])
                while k > 1 and size_of([(w[0][0][:k], w[0][1])]) > room:
                    k -= 1
                out.append([(w[0][0][:k], w[0][1])])
                w = [(w[0][0][k:], w[0][1])]
                n = size_of(w)
            if cur:
                cur.append((" ", w[0][1] if cur[-1][1] == w[0][1] else "r"))
                used += width(" ", "r", size)
            cur += w
            used += n
        if cur:
            out.append(cur)
        merged = []
        for row in out:
            m: list = []
            for t, f in row:
                if m and m[-1][1] == f:
                    m[-1] = (m[-1][0] + t, f)
                else:
                    m.append((t, f))
            merged.append(m)
        return merged

    def typed(self, text, size=11.5):
        """Plain text: paragraphs, numbered lines with their indent, `code`, **bold**, and code between ``` lines."""
        code: list | None = None
        for raw in text.replace("\r", "").split("\n") + ["\0"]:
            if raw.strip().startswith("```") or raw == "\0" and code is not None:
                if code is None:
                    code = []
                else:
                    self.code(code)
                    code = None
                continue
            if raw == "\0":
                break
            if code is not None:
                code.append(raw)
                continue
            if not raw.strip():
                self.y -= 5
                continue
            m = re.match(r"\s*(\(?(?:\d{1,2}|[a-zA-Z])[.)]|[-•])\s+(.*)$", raw)
            x, body = (LEFT + 20, m[2]) if m else (LEFT, raw.strip())
            runs = [(p[1:-1], "c") if len(p) > 2 and p[0] == p[-1] == "`" else (p[2:-2], "b") if p.startswith("**") and len(p) > 4 else (p, "r") for p in re.split(r"(`[^`]+`|\*\*[^*]+\*\*)", body) if p]
            for k, row in enumerate(self.rows(runs, size, PW - RIGHT - x)):
                if self.room < 1.3 * size:
                    self.new_page()
                self.y -= 1.27 * size
                if m and not k:
                    self.text(LEFT + 1, self.y, m[1], "r", size)
                at = x
                for t, f in row:
                    z = size * .92 if f == "c" else size
                    self.text(at, self.y, t, f, z)
                    at += width(t, f, z)
            self.y -= 3

    def code(self, lines, size=9.0):
        lines = [t.replace("\t", "    ").rstrip() for t in lines]
        most = int((WIDTH - 32) / (.6 * size))
        lines = [t[i:i + most] for t in lines for i in range(0, max(1, len(t)), most)]
        while lines:
            fit = max(1, int((self.room - 16) / (1.25 * size)))
            if fit < min(len(lines), 4):
                self.new_page()
                continue
            part, lines = lines[:fit], lines[fit:]
            h = len(part) * 1.25 * size + 9
            self.y -= 4
            self.put(f".6 w {LEFT + 18:.2f} {self.y - h:.2f} {WIDTH - 18:.2f} {h:.2f} re S")
            for k, t in enumerate(part):
                self.text(LEFT + 24, self.y - 1.25 * size * (k + 1) - .5, t, "c", size)
            self.y -= h + 6


def _number(v):
    return f"{v:g}".replace(".", ",")


def _label(k, it, fr):
    pts = it.get("pts")
    t = (it.get("t") or "").strip()
    out = f"{'Exercice' if fr else 'Exercise'} {k}" + (f" : {t}" if fr and t else f": {t}" if t else "")
    return out + (f" ({_number(pts)} {('point' if pts <= 1 else 'points') if fr else ('point' if pts == 1 else 'points')})" if pts else "")


def bind(target: Path, head: dict, items: list[dict], open_source) -> dict:
    """Write the new PDF.

    items: {"seg", "src"} for an exercise kept as printed, or {"text"} for one typed by the reader;
    "t" and "pts" are its new title and points, "plain" leaves out the heading (a shared story).
    open_source(id) gives (path, scanned pages).
    """
    fr = head.get("lang", "fr") == "fr"
    pdf = pikepdf.new()
    sources: dict = {}

    def source(pid):
        if pid not in sources:
            sources[pid] = Source(*open_source(pid)[:1], pdf, open_source(pid)[1])
        return sources[pid]
    sh = Sheet(pdf)
    pictures = 0
    try:
        _heading(sh, head, items, source, fr)
        k = 0
        for it in items:
            rows = []
            if not it.get("plain"):
                k += 1
                rows = sh.wrap(_label(k, it, fr), "b", 13, WIDTH)
            places = [(source(q["src"]), seg) for q in it.get("lead", ()) for seg in q["seg"]]
            if it.get("text") is None:
                places += [(source(it["src"]), seg) for seg in it["seg"]]
            space = 17 * len(rows) + 18
            if sh.y < PH - TOP - 5 and (sh.room - space < _first(places[0], sh.room - space) if places else sh.room < space + 50):
                sh.new_page()
            elif sh.y < PH - TOP - 5:
                sh.y -= 10
            for t in rows:
                sh.y -= 16
                sh.text(LEFT, sh.y, t, "b", 13)
            sh.y -= 7 if rows else 0
            for src, seg in places:
                pictures += _place(sh, src, seg)
            if it.get("text") is not None:
                sh.typed(it["text"])
                sh.y -= 4
        sh.finish()
        with pdf.open_metadata(set_pikepdf_as_editor=False) as m:
            m["dc:title"] = head["title"]
            if head.get("teacher"):
                m["dc:creator"] = [head["teacher"]]
        pdf.docinfo["/Title"] = head["title"]
        if head.get("teacher"):
            pdf.docinfo["/Author"] = head["teacher"]
        pdf.docinfo["/Producer"] = "Papershelf"
        note = {"title": head["title"], "date": date.today().isoformat(), "items": [{x: it[x] for x in ("t", "pts", "from", "plain") if it.get(x)} | ({"with": [q["from"] for q in it["lead"] if q.get("from")]} if it.get("lead") else {}) for it in items]}
        pdf.attachments[NOTE] = pikepdf.AttachedFileSpec(pdf, json.dumps(note, ensure_ascii=False).encode(), filename=NOTE, mime_type="application/json", description="Where each exercise comes from")
        part = target.with_name(f".{target.stem}.part")
        pdf.save(part, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
        part.replace(target)
        return {"pages": len(sh.pages), "pictures": pictures, "file": target.name}
    finally:
        for s in sources.values():
            s.close()
        pdf.close()


def _first(place, room):
    """The room needed by the first piece that can stand alone under a title."""
    src, seg = place
    seg = src.ink(seg)
    if not seg:
        return 0
    s = min(1.0, WIDTH / (seg[3] - seg[1]))
    h = (seg[4] - seg[2]) * s
    good = [(y - seg[2]) * s for y in src.breaks(seg) if (y - seg[2]) * s > 45]
    return min([h, *good[:1]])


def _place(sh, src, seg, x=LEFT, room=WIDTH):
    """Set one printed place on the sheet, over several pages when it is long."""
    seg = src.ink(seg)
    if not seg:
        return 0
    s = min(1.0, room / (seg[3] - seg[1]))
    pictures = 0
    marks = src.breaks(seg)
    while True:
        h = (seg[4] - seg[2]) * s
        rest = None
        if h > sh.room:
            fit = [y for y in marks if seg[2] + 14 < y <= seg[2] + sh.room / s]
            good = [y for y in fit if (seg[4] - y) * s > 30]             # no lonely last line on the next page
            if good:
                gaps = dict(zip(marks, src.gaps))
                best = max(gaps[y] for y in good if y > good[-1] - 90 / s)
                fit = [y for y in good if y > good[-1] - 90 / s and gaps[y] >= .75 * best]     # between two questions rather than between two lines
            if fit and ((fit[-1] - seg[2]) * s > 30 or (seg[4] - fit[-1]) * s < 30):
                rest = [*seg[:2], fit[-1], *seg[3:]]
                seg = [*seg[:4], fit[-1]]
            elif sh.room < PH - TOP - BOTTOM - 40:
                sh.new_page()
                continue
            else:                               # higher than a page without any gap: make it smaller
                s *= sh.room / h * .99
            h = (seg[4] - seg[2]) * s
        f, _, _ = src.cut(seg)
        pictures += "/I" in f.Resources.get("/XObject", {})
        sh.y -= h
        sh.form(f, x, sh.y, s)
        sh.y -= 3
        if rest is None:
            return pictures
        sh.new_page()
        seg = src.ink(rest)
        if not seg:
            return pictures
        marks = src.breaks(seg)


def _heading(sh, head, items, source, fr):
    copy = head.get("copy")
    if copy:
        src = source(copy["src"])
        seg = copy["seg"]
        f, w, h = src.cut(seg)
        s = min(1.0, WIDTH / w)
        sh.y += 14
        sh.y -= h * s
        sh.form(f, LEFT + (WIDTH - w * s) / 2, sh.y, s)
        sh.y -= 6
    else:
        left = [(head.get("school"), "b"), (head.get("course"), "r"), (head.get("teacher"), "r")]
        right = [head.get("level"), head.get("year"), head.get("date")]
        left, right = [x for x in left if x[0]], [x for x in right if x]
        for k in range(max(len(left), len(right))):
            sh.y -= 14
            if k < len(left):
                sh.text(LEFT, sh.y, left[k][0], left[k][1], 11)
            if k < len(right):
                sh.text(PW - RIGHT - width(right[k], "r", 11), sh.y, right[k], "r", 11)
        if left or right:
            sh.y -= 8
            sh.line(sh.y)
    sh.y -= 12
    for t in sh.wrap(head["title"], "b", 16, WIDTH):
        sh.y -= 19
        sh.text(LEFT + (WIDTH - width(t, "b", 16)) / 2, sh.y, t, "b", 16)
    total = sum(i.get("pts") or 0 for i in items)
    info = [f"{'Durée' if fr else 'Time'}{' :' if fr else ':'} {head['duration']}" if head.get("duration") else "", head.get("rules") or "", (f"Total : {_number(total)} points" if fr else f"Total: {_number(total)} points") if total else ""]
    info = [t for t in info if t]
    if info:
        t = "      ".join(info)
        for r in [t] if width(t) < WIDTH else sh.wrap(t, "r", 11, WIDTH):
            sh.y -= 16
            sh.text(LEFT + (WIDTH - width(r, "r", 11)) / 2, sh.y, r, "r", 11)
    if head.get("name"):
        sh.y -= 24
        a, b = ("Nom et prénom :", "Groupe :") if fr else ("Name:", "Group:")
        sh.text(LEFT, sh.y, a, "r", 11)
        sh.line(sh.y - 2, LEFT + width(a, "r", 11) + 5, LEFT + 330, .4)
        sh.text(LEFT + 345, sh.y, b, "r", 11)
        sh.line(sh.y - 2, LEFT + 345 + width(b, "r", 11) + 5, PW - RIGHT, .4)
    sh.y -= 10


def read_note(path) -> dict | None:
    """The sources written in a PDF made by the binder."""
    try:
        with pikepdf.open(path) as pdf:
            if NOTE not in pdf.attachments:
                return None
            d = json.loads(pdf.attachments[NOTE].get_file().read_bytes())
        return d if isinstance(d, dict) and isinstance(d.get("items"), list) else None
    except Exception:
        return None
