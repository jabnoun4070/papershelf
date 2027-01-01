"""One clean structure for every kind of file: title, sections, paragraphs, tables, figures, equations, code and references.

A file is read once into a Doc. Every task of the quick panel works on it: converting, extracting, analysing, annotating.
A piece of the text is a run: {"t": text} with "b", "i", "code", "sup", "sub", "math" (LaTeX) or "href".
A part is {"k": "head" | "par" | "item" | "quote" | "table" | "figure" | "eq" | "code" | "note" | "break", ...}.
"""
from __future__ import annotations

import base64
import html
import io
import json
import posixpath
import re
import tempfile
import urllib.parse
import zipfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

import pypdfium2 as pdfium
from PIL import Image

from . import arabic, editions, ledger, maths, office, refs
from .editions import A_, W_, Unreadable, _core, clean_name
from .kinds import subject_of
from .metadata import fold, ngram_counts
from .sniff import identify, read_text

R_ = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
M_ = f"{{{maths.M}}}"
ABSTRACT = re.compile(r"^\W*(?:\d+\.?\s*)?(abstract|summary|r[eé]sum[eé]|ملخص|الملخص)\W*$", re.I)
KEYWORDS = re.compile(r"^\s*(?:key ?words(?: and phrases)?|index terms|mots[- ]cl[eé]s?|الكلمات المفاتيح|كلمات مفتاحية)\s*[:.—–-]\s*(.+)$", re.I | re.S)
LISTED = re.compile(r"^\W*(?:\d+\.?\s*)?(references|bibliography|works cited|r[eé]f[eé]rences(?: bibliographiques)?|bibliographie|literature cited|المراجع|قائمة المراجع|المصادر والمراجع)\W*$", re.I)
CAPTION = re.compile(r"^\s*(fig(?:ure)?s?|tab(?:le|leau)?|الشكل|شكل|الجدول|جدول)\.?\s*(\d+(?:\.\d+)*)\s*[:.|–—-]?\s*", re.I)


class Doc:
    def __init__(self, title="", **k):
        self.title, self.authors, self.abstract, self.keywords, self.year = title, [], "", [], None
        self.doi, self.arxiv, self.kind, self.subject, self.lang = "", "", "Document", "", ""
        self.parts: list[dict] = []
        self.refs: list[dict] = []
        self.images: dict[str, bytes] = {}
        self.lost: list[str] = []               # what could not be read, in words for people
        self.what, self.name, self.pages, self.pdf = "", "", 0, None
        self.bare = self.wide = self.land = False           # a letter: the title is only its name; wide: a certificate; land: pages on their side
        self.__dict__.update(k)

    def add(self, k, **d) -> dict:
        self.parts.append({"k": k, **d})
        return self.parts[-1]

    def picture(self, data: bytes) -> str:
        """Keep a picture and give its name. Formats that others cannot show become PNG."""
        kind = "png" if data[:4] == b"\x89PNG" else "jpg" if data[:3] == b"\xff\xd8\xff" else "gif" if data[:4] == b"GIF8" else ""
        if not kind:
            with Image.open(io.BytesIO(data)) as im:
                b = io.BytesIO()
                im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").save(b, "PNG")
            data, kind = b.getvalue(), "png"
        for n, d in self.images.items():
            if d == data:
                return n
        name = f"image-{len(self.images) + 1}.{kind}"
        self.images[name] = data
        return name

    def of(self, *k) -> list[dict]:
        return [p for p in self.parts if p["k"] in k]

    def text(self) -> str:
        """Everything that is written, as plain text."""
        out = [self.title, *([", ".join(self.authors)] if self.authors else []), self.abstract]
        for p in self.parts:
            out.append(plain(p["runs"]) if "runs" in p else "\n".join("\t".join(r) for r in p["rows"]) if p["k"] == "table" else p.get("text", ""))
            if p.get("caption"):
                out.append(p["caption"])
        return "\n".join(x for x in out + [r["x"] for r in self.refs] if x)

    def prose(self) -> str:
        return "\n".join(x for x in [self.abstract, *(plain(p["runs"]) for p in self.parts if p["k"] in ("par", "item", "quote"))] if x)


def run(t, **k) -> dict:
    return {"t": t, **{a: b for a, b in k.items() if b}}


def plain(runs) -> str:
    return "".join(maths.said(r["t"]) if r.get("math") else r["t"] for r in runs)


def tidy(runs) -> list[dict]:
    """Neighbours with the same look become one, and spaces are single."""
    out: list = []
    for r in runs:
        if not r["t"]:
            continue
        r = dict(r)
        if not r.get("math"):
            r["t"] = re.sub(r"[ \t\r\n]+", " ", r["t"])
        if out and r.get("math") and out[-1].get("math"):
            out[-1]["t"] += " " + r["t"]
            continue
        if out and not r.get("math") and not out[-1].get("math"):
            if {k: v for k, v in out[-1].items() if k != "t"} == {k: v for k, v in r.items() if k != "t"}:
                out[-1]["t"] = re.sub(r" {2,}", " ", out[-1]["t"] + r["t"])
                continue
            if out[-1]["t"].endswith(" ") and r["t"].startswith(" "):
                r["t"] = r["t"][1:]
        if r["t"]:
            out.append(r)
    if out and not out[0].get("math"):
        out[0]["t"] = out[0]["t"].lstrip()
    if out and not out[-1].get("math"):
        out[-1]["t"] = out[-1]["t"].rstrip()
    return [r for r in out if r["t"]]


# ---------------------------------------------------------------- the way in

def read(path, name="", lang="eng+fra", place: Path | None = None, tell=lambda t: None) -> Doc:
    """Read any file. place: an empty folder for the pages of a PDF or a scan, kept while the Doc is used."""
    path = Path(path)
    name = name or path.name
    k = identify(path)
    fn = {"pdf": _pdf, "picture": _pdf, "word": _word, "slides": _slides, "sheet": _sheet, "table": _table, "json": _json, "web": _web, "markup": _markdown, "text": _text,
          "latex": _latex, "ebook": _epub, "notebook": _notebook, "code": _code, "settings": _code, "mail": _mail, "references": _bib, "xml": _code}.get(k.family)
    place = Path(place) if place else Path(tempfile.mkdtemp(prefix="papershelf-"))
    if k.family == "apple":                     # its own print is read, when it has one
        with zipfile.ZipFile(path) as z:
            if "QuickLook/Preview.pdf" not in z.namelist():
                raise Unreadable(editions.APPLE)
    if k.family in ("empty", "archive", "media", "unknown", "refused"):
        raise Unreadable({"empty": "The file is empty.", "archive": "Open the archive first and drop the files that are inside.", "media": "Sound and video cannot be turned into a document."}.get(k.family, f"This kind of file ({k.what}) has no text to work with."))
    if fn:
        d = fn(path, k, name, lang, place, tell)
    else:                                       # databases, arrays and the rest: through the pages the library prints
        src = place / "printed.pdf"
        editions.make(path, k, src, name)
        d = _pdf(src, k, name, lang, place, tell)
        d.pdf = None
    d.what, d.name = k.what, name
    return finish(d)


def finish(d: Doc) -> Doc:
    """Take the title, abstract, keywords and references out of the running text, and name the subject."""
    if not d.title:
        heads = [p for p in d.parts[:6] if p["k"] == "head"]
        d.title = plain(heads[0]["runs"]) if heads and heads[0] is d.parts[0] else ""
        if d.title:
            d.parts.pop(0)
        else:
            d.title = clean_name(d.name)
    elif d.parts and d.parts[0]["k"] == "head" and fold(plain(d.parts[0]["runs"])) == fold(d.title):
        d.parts.pop(0)
    if not d.abstract:
        for i, p in enumerate(d.parts[:40]):
            if p["k"] == "head" and ABSTRACT.match(plain(p["runs"])):
                j = i + 1
                while j < len(d.parts) and d.parts[j]["k"] == "par" and not KEYWORDS.match(plain(d.parts[j]["runs"])):
                    j += 1
                if 1 < j - i <= 6:
                    d.abstract = " ".join(plain(q["runs"]) for q in d.parts[i + 1:j])
                    del d.parts[i:j]
                break
    if not d.keywords:
        for i, p in enumerate(d.parts[:30]):
            if p["k"] == "par" and (m := KEYWORDS.match(plain(p["runs"]))) and len(m[1]) < 400:
                d.keywords = [w.strip(" .") for w in re.split(r"[;,،·•]", m[1]) if w.strip(" .")][:20]
                del d.parts[i]
                break
    if not d.refs:
        for i, p in enumerate(d.parts):
            if p["k"] == "head" and LISTED.match(plain(p["runs"])):
                j = i + 1
                while j < len(d.parts) and d.parts[j]["k"] in ("par", "item", "note"):
                    j += 1
                found = []
                for q in (q for q in d.parts[i + 1:j] if q["k"] != "note"):
                    t = plain(q["runs"])
                    m = refs.BRACKET.match(t) or refs.NUMBER.match(t)
                    body = t[m.end():].strip() if m else t
                    found.append({"n": m[1] if m else re.sub(r"\D", "", q.get("mark", "")) or str(len(found) + 1), "x": body, **refs.parse(body)})
                if found:
                    d.refs = found
                    del d.parts[i:j]
                break
    words = d.prose()[:400_000]
    counts = ngram_counts(words)
    if not d.lang:
        d.lang = language(words or d.title)
    if not d.subject:
        d.subject = subject_of(d.title, d.kind, counts, [plain(p["runs"]) for p in d.of("head")], d.abstract)[0]
    d.counts = counts
    return d


def language(t: str) -> str:
    if arabic.is_rtl(t):
        return "ar"
    w = Counter(re.findall(r"[a-zà-ÿ]+", t[:60000].lower()))
    n = {k: sum(w[x] for x in v.split()) for k, v in {"en": "the and of is for with that this are in", "fr": "le les des une dans pour est que et du sur", "es": "el los una para con que por las del es", "de": "der die das und ist nicht ein eine mit den", "it": "il che di una per con sono della gli non"}.items()}
    best = max(n, key=n.get)
    return best if n[best] else "en"


# ---------------------------------------------------------------- PDF, scans and photos

def _pdf(path, kind, name, lang, place, tell):
    from .library import process, read_json
    here = place / "papers" / "000000000000"
    if not (here / "meta.json").exists():
        tell("Reading the pages")
        here.parent.mkdir(parents=True, exist_ok=True)
        (place / "data").mkdir(exist_ok=True)
        r = process((str(path), str(here), here.name, lang, True, name, [kind.family if kind.family in ("pdf", "picture") else "pdf", kind.what], True))
        if not r["ok"]:
            raise Unreadable(r["note"])
    meta = read_json(here / "meta.json", {})["meta"]
    if meta.get("refused") or meta.get("kind") == "Unreadable":
        raise Unreadable(meta.get("note") or "The file could not be read.")
    src = next((p for p in (here / "readable.pdf", here / "source.pdf") if p.exists()), path)
    return from_pages(src, meta, read_json(here / "refs.json", []), here)


def from_pages(src: Path, meta: dict, listed: list, folder: Path) -> Doc:
    """A Doc from the pages of a PDF and what the library already read in it."""
    from . import latex
    from .layout import join_lines, read_page
    from .reader import _inside
    from .structure import build_blocks
    d = Doc(meta["title"], authors=list(meta["authors"]), abstract=meta.get("abstract") or "", keywords=list(meta.get("keywords") or []), year=meta.get("year"), doi=meta.get("doi") or "", arxiv=meta.get("arxiv") or "",
            kind=meta["kind"], subject=meta.get("subject") or "", refs=[dict(r) for r in listed], pages=len(meta["pages"]), pdf=Path(src))
    d.sections = meta.get("sections") or []
    pdf = pdfium.PdfDocument(str(src))
    try:
        pages = [read_page(pdf, i) for i in range(len(pdf))]
        rtl = arabic.is_rtl(" ".join(a.text for p in pages[:5] for a in p.lines))
        build_blocks(pages)
        items = [i for i in meta["items"] if i["kind"] in ("figure", "table")]
        scanned = {n: True for n in meta.get("scanned") or []}
        bits = latex._pieces(pages, items, scanned, latex._flat(" ".join(r["n"] + r["x"] for r in listed)))
        ab, title = latex._flat(d.abstract), latex._flat(d.title)
        if meta["kind"] == "Research paper" and len(ab) > 80:
            x = latex.Exporter.__new__(latex.Exporter)
            x.meta = meta
            bits = x._front(bits)
            d.front = x.front
        else:
            d.abstract = "" if ab and any(ab[:60] in latex._flat(b.get("text", "")) or latex._flat(b.get("text", ""))[:60] in ab for b in bits if b["k"] == "par") else d.abstract
            bits = [b for n, b in enumerate(bits) if not (n < 12 and b["k"] in ("par", "head") and len(f := latex._flat(b["text"])) > 5 and f in title)]
        formulas = {(i["page"], *map(round, i["box"])): i["latex"] for i in meta.get("formulas") or []}
        outline = [s for s in d.sections if s.get("d") is not None]
        sizes = sorted({round(b["size"]) for b in bits if b["k"] == "head" and not latex._level(b["text"], outline, b["page"])[1]}, reverse=True)
        lost: Counter = Counter()

        def runs(lines, at):
            if rtl or arabic.is_rtl(join_lines(a.text for a in lines)):
                return tidy([run(join_lines(a.text for a in lines))])
            toks, flags = latex.marked(lines)
            whole = latex._share(lines, "m") < .9
            out, k = [], 0
            bold = all(t[4] for t in toks)
            while k < len(toks):
                t, look, level, space, b = toks[k]
                if space:
                    out.append(run(" "))
                if flags[k] and whole:
                    f, k = latex.formula(toks, flags, k, lost)
                    tail = re.search(r"[.,;:]+$", f)
                    if tail:
                        f = f[:tail.start()].strip()
                    try:
                        maths.tree(f)
                        out.append(run(f, math=1))
                    except maths.Unknown:
                        out.append(run(f))
                    out.append(run(tail[0] if tail else ""))
                    continue
                out.append(run(t, b=b and not bold, i=look == "i", code=look in "cC", sup=level == "^", sub=level == "_"))
                k += 1
            return _linked(tidy(out))

        def cut(page, box, wide=1600):
            p = pdf[page - 1]
            s = min(4.0, wide / max(1, box[2] - box[0]))
            w, h = p.get_size()
            im = p.render(scale=s).to_pil().convert("RGB").crop([max(0, int(box[0] * s)), max(0, int(box[1] * s)), min(int(w * s), int(box[2] * s) + 1), min(int(h * s), int(box[3] * s) + 1)])
            b = io.BytesIO()
            im.save(b, "PNG")
            return d.picture(b.getvalue())
        par = None
        for b in bits:
            at = b["page"]
            if b["k"] == "bit":
                d.loose = getattr(d, "loose", 0) + 1
                if par:
                    par["runs"].append(run(f" {b['text']} "))
                continue
            if b["k"] == "float":
                i = b["item"]
                m = CAPTION.match(i["caption"])
                cap = i["caption"][m.end():] if m else i["caption"]
                k = "table" if i["kind"] == "table" and i.get("rows") else "figure"
                p = d.add(k, caption=cap.strip(), num=str(i.get("num") or ""), page=i["page"], box=i["box"], image=cut(i["page"], i["box"]))
                p["name"] = "Table" if i["kind"] == "table" else "Figure"
                if k == "table":
                    p.update(rows=[[str(c) for c in r] for r in i["rows"]], head=i.get("head", 1), spans=i.get("spans") or [], sure=1.0 if i.get("mine") else i.get("confidence", 0))
                elif i["kind"] == "table":
                    d.lost.append(f"Table {i.get('num') or ''} on page {i['page']} stays a picture, because its cells could not be read.".replace("  ", " "))
                else:
                    p["seen"] = i.get("text", "")[:2000]
                continue
            if b["k"] == "eq":
                x = b["box"]
                f = next((v for (pg, *q), v in formulas.items() if pg == at and q[0] < x[2] and x[0] < q[2] and q[1] < x[3] and x[1] < q[3]), "")
                d.add("eq", latex=f, text=re.sub(r"\s+", " ", b["text"]), num=b["num"], page=at, box=[round(v, 1) for v in x], image=cut(at, [x[0] - 1, x[1] - 1, x[2] + 1, x[3] + 1], 1400))
                par = None
                continue
            if b["k"] == "code":
                rows: list = []
                for w in sorted(b["words"], key=lambda w: (w[2], w[0])):
                    if rows and abs(w[2] - rows[-1][0][2]) < .45 * b["size"]:
                        rows[-1].append(w)
                    else:
                        rows.append([w])
                left, cw = min(w[0] for w in b["words"]), sorted((w[1] - w[0]) / max(1, len(w[3])) for w in b["words"])[len(b["words"]) // 2] or 5
                d.add("code", text="\n".join(" " * min(40, round((min(w[0] for w in r) - left) / cw)) + " ".join(w[3] for w in sorted(r)) for r in rows), lang="", page=at)
                par = None
                continue
            if b["k"] == "head":
                lev, num = latex._level(b["text"], outline, at)
                if lev is None:
                    lev = min(2, sizes.index(round(b["size"])) if round(b["size"]) in sizes else 2)
                d.add("head", level=min(lev, 4) + 1, runs=runs(b["lines"], at), page=at)
                par = None
                continue
            t = b["text"]
            m = latex.BULLET.match(t) or latex.ITEM.match(t)
            if b["note"]:
                d.add("note", runs=runs(b["lines"], at), page=at)
                continue
            if par and not m and not re.search(r"[.!?:;…]['”’)\]]*$", par["last"]) and re.match(r"[a-zà-ÿ\u0621-\u064a(,;]|[-–]\s?[a-z]", t):
                more = runs(b["lines"], at)
                if par["last"].endswith("-") and par["runs"] and par["runs"][-1]["t"].endswith("-") and re.match(r"[a-zà-ÿ]", t):
                    par["runs"][-1]["t"] = par["runs"][-1]["t"][:-1]
                    par["runs"] = tidy(par["runs"] + more)
                else:
                    par["runs"] = tidy(par["runs"] + [run(" ")] + more)
                par["last"] = t
                continue
            r = runs(b["lines"], at)
            if m:
                mark = m[1]
                left = len(m[0])
                while r and left > 0:            # the sign in front of the item is written by the format itself
                    n = len(r[0]["t"])
                    if r[0].get("math") or n > left:
                        r[0] = r[0] if r[0].get("math") and n > left else dict(r[0], t=r[0]["t"][left:])
                        break
                    left -= n
                    r.pop(0)
                par = d.add("item", runs=tidy(r), ordered=not latex.BULLET.match(t), mark=mark, depth=0, page=at)
            else:
                par = d.add("par", runs=r, page=at)
            par["last"] = t
            par["box"] = [round(min(a.box[0] for a in b["lines"]), 1), round(min(a.box[1] for a in b["lines"]), 1), round(max(a.box[2] for a in b["lines"]), 1), round(max(a.box[3] for a in b["lines"]), 1)]
        d.links = _pdf_links(pdf)
        d.spoken = sum(len(re.findall(r"[^\W\d_]{2,}", a.text)) for p in pages for a in p.lines)
        d.given = " ".join(join_lines(a.text for a in b.lines) for pg in pages for b in pg.blocks if not any(_inside(b.box, i["box"]) for i in items if i["page"] == pg.number))
    finally:
        pdf.close()
    for p in d.parts:
        p.pop("last", None)
    if getattr(d, "loose", 0):
        d.lost.append(f"{d.loose} small part(s) of formulas inside sentences, such as fractions, are written in one line.")
    if lost:
        d.lost.append(f"{sum(lost.values())} unusual sign(s) of the formulas could not be written.")
    if scanned:
        d.lost.append(f"{len(scanned)} page(s) are scanned, so their words were recognised from the picture and can hold mistakes.")
    return d


URL = re.compile(r"https?://[^\s<>\"“”{}\\]+[^\s<>\"“”{}\\.,;:)\]]")


def _linked(runs):
    out = []
    for r in runs:
        if r.get("math") or r.get("href") or "http" not in r["t"]:
            out.append(r)
            continue
        at = 0
        for m in URL.finditer(r["t"]):
            out += [dict(r, t=r["t"][at:m.start()]), dict(r, t=m[0], href=m[0])]
            at = m.end()
        out.append(dict(r, t=r["t"][at:]))
    return [r for r in out if r["t"]]


def _pdf_links(pdf) -> list[str]:
    import ctypes

    import pypdfium2.raw as raw
    out: dict = {}
    for n in range(min(len(pdf), 400)):
        page = pdf[n]
        pos, link = ctypes.c_int(0), raw.FPDF_LINK()
        while raw.FPDFLink_Enumerate(page.raw, ctypes.byref(pos), ctypes.byref(link)):
            act = raw.FPDFLink_GetAction(link)
            if act and raw.FPDFAction_GetType(act) == raw.PDFACTION_URI:
                size = raw.FPDFAction_GetURIPath(pdf.raw, act, None, 0)
                buf = ctypes.create_string_buffer(size)
                raw.FPDFAction_GetURIPath(pdf.raw, act, buf, size)
                u = buf.value.decode("utf-8", "replace")
                if u:
                    out.setdefault(u, n + 1)
    return list(out)


# ---------------------------------------------------------------- web pages, e-books

class _Web(HTMLParser):
    """Keeps the look of the words, the tables, the pictures and the formulas of a page."""
    VOID = {"br", "hr", "img", "input", "meta", "link", "source", "wbr", "col"}
    LOOK = {"b": "b", "strong": "b", "i": "i", "em": "i", "cite": "i", "code": "code", "kbd": "code", "samp": "code", "tt": "code", "sup": "sup", "sub": "sub"}

    def __init__(self, d: Doc, find):
        super().__init__(convert_charrefs=True)
        self.d, self.find = d, find
        self.runs, self.look, self.skip, self.lists, self.kind = [], [], [], [], [("par", {})]
        self.table = self.row = self.cell = self.math = self.pre = self.cap = None
        self.title, self.meta, self.intitle, self.fig = "", {}, False, None

    def flush(self):
        r = tidy(self.runs)
        self.runs = []
        if self.cell is not None or self.cap is not None or not any(x["t"].strip() for x in r):
            return
        k, more = self.kind[-1]
        self.d.add(k, runs=r, **more)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.math is not None:
            self.math.append(f"<{tag}" + "".join(f' {k.replace(":", "-")}="{html.escape(v or "")}"' for k, v in attrs if not k.startswith("xmlns")) + ">")
            return
        if tag == "meta" and a.get("content"):
            self.meta[(a.get("name") or a.get("property") or "").lower()] = a["content"]
        if tag == "title":
            self.intitle = not self.title
        if tag in editions._Page.SKIP and tag != "head" or re.search(r"\b(cookie|consent|advert|ads|sidebar|breadcrumb|share|social|newsletter|popup|modal)\b", f"{a.get('class', '')} {a.get('id', '')} {a.get('role', '')}".lower()) and tag in ("div", "section", "ul", "aside"):
            self.skip.append(tag)
            return
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.append(tag)
            return
        if tag == "math":
            self.math = ["<math>"]
            self.block = a.get("display") == "block"
        elif tag == "img":
            self._image(a.get("src") or "", a.get("alt") or "")
        elif tag == "br":
            self.runs.append(run("\n" if self.pre is not None else " "))
        elif tag == "hr":
            self.flush()
        elif tag in self.LOOK and self.pre is None:
            self.look.append((tag, {self.LOOK[tag]: 1}))
        elif tag == "a" and re.match(r"https?:|mailto:", a.get("href") or ""):
            self.look.append((tag, {"href": a["href"]}))
        elif tag == "pre":
            self.flush()
            self.pre = re.sub(r".*?(?:language|lang)-(\w+).*|.*", r"\1", a.get("class") or "")
        elif tag == "table":
            self.flush()
            self.table = {"rows": [], "head": 0, "caption": "", "spans": [], "full": set()}
        elif tag == "tr" and self.table is not None:
            self.row, self.heads = [], 0
        elif tag in ("td", "th") and self.row is not None:
            self.runs, self.cell = [], (tag, _int(a.get("colspan")), _int(a.get("rowspan")))
        elif tag in ("caption", "figcaption"):
            self.flush()
            self.cap, self.runs = tag, []
        elif re.fullmatch(r"h[1-6]", tag):
            self.flush()
            self.kind.append(("head", {"level": int(tag[1])}))
        elif tag in ("ul", "ol"):
            self.flush()
            self.lists.append([tag, _int(a.get("start"), 1) - 1])
        elif tag == "li":
            self.flush()
            deep = max(0, len(self.lists) - 1)
            if self.lists:
                self.lists[-1][1] += 1
            o = bool(self.lists) and self.lists[-1][0] == "ol"
            self.kind.append(("item", {"ordered": o, "mark": f"{self.lists[-1][1]}." if o else "•", "depth": deep}))
        elif tag == "blockquote":
            self.flush()
            self.kind.append(("quote", {}))
        elif tag in editions._Page.BLOCK and self.table is None:
            self.flush()

    def _image(self, src, alt):
        try:
            data = base64.b64decode(src.partition(",")[2]) if src.startswith("data:image/") and ";base64" in src[:60] else None if src.startswith(("data:", "http:", "https:", "//")) else self.find(urllib.parse.unquote(re.sub(r"[?#].*", "", src)))
            name = self.d.picture(data) if data else ""
        except Exception:
            name = ""
        if not name:
            self.d.missing = getattr(self.d, "missing", 0) + 1
            return
        if self.cell is None:
            self.flush()
            self.fig = self.d.add("figure", image=name, caption="", num="", alt=alt, name="Figure")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID or self.math is not None:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.math is not None:
            self.math.append(f"</{tag}>")
            if tag == "math":
                try:
                    f = maths.from_mathml(ET.fromstring("".join(self.math).replace("&nbsp;", " ")))
                except ET.ParseError:
                    f = ""
                self.math = None
                if f and self.block and self.cell is None and not any(r["t"].strip() for r in self.runs):
                    self.runs = []
                    self.d.add("eq", latex=f, text=maths.said(f), num="", image="")
                elif f:
                    self.runs.append(run(f, math=1))
            return
        if tag == "title":
            self.intitle = False
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
            return
        if tag in ("td", "th") and self.cell:
            t, wide, tall = self.cell
            r, c = len(self.table["rows"]), len(self.row)
            while (r, c) in self.table["full"]:
                self.row.append("")
                c += 1
            self.row += [re.sub(r"\s+", " ", plain(tidy(self.runs))).strip()] + [""] * (wide - 1)
            self.heads += t == "th"
            if wide > 1 or tall > 1:
                self.table["spans"].append([r, c, tall, wide])
                self.table["full"] |= {(r + i, c + j) for i in range(1, tall) for j in range(wide)}
            self.cell, self.runs = None, []
        elif tag == "tr" and self.row is not None and self.table is not None:
            while (len(self.table["rows"]), len(self.row)) in self.table["full"]:
                self.row.append("")
            if self.row:
                if self.heads and self.heads >= .6 * sum(1 for x in self.row if x) and self.table["head"] == len(self.table["rows"]):
                    self.table["head"] += 1
                self.table["rows"].append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            t = self.table
            self.table, self.runs = None, []
            if any(any(r) for r in t["rows"]):
                w = max(map(len, t["rows"]))
                m = CAPTION.match(t["caption"])
                self.d.add("table", rows=[r + [""] * (w - len(r)) for r in t["rows"]], head=t["head"], spans=t["spans"], caption=t["caption"][m.end():] if m else t["caption"], num=m[2] if m else "", name="Table")
        elif tag == self.cap:
            t = plain(tidy(self.runs))
            self.cap, self.runs = None, []
            if self.table is not None:
                self.table["caption"] = t
            else:
                last = next((p for p in reversed(self.d.parts[-3:]) if p["k"] in ("figure", "table") and not p["caption"]), None)
                m = CAPTION.match(t)
                if last:
                    last.update(caption=t[m.end():] if m else t, num=m[2] if m else "")
                elif t:
                    self.d.add("par", runs=[run(t)])
        elif tag == "pre" and self.pre is not None:
            t = "".join(r["t"] for r in self.runs).strip("\n")
            if t.strip():
                self.d.add("code", text=t, lang=self.pre)
            self.pre, self.runs = None, []
        elif tag in self.LOOK or tag == "a":
            for i in range(len(self.look) - 1, -1, -1):
                if self.look[i][0] == tag:
                    del self.look[i]
                    break
        elif re.fullmatch(r"h[1-6]|li|blockquote", tag):
            self.flush()
            want = {"li": "item", "blockquote": "quote"}.get(tag, "head")
            if len(self.kind) > 1 and self.kind[-1][0] == want:
                self.kind.pop()
        elif tag in ("ul", "ol"):
            self.flush()
            if self.lists:
                self.lists.pop()
        elif tag in editions._Page.BLOCK and self.table is None:
            self.flush()

    def handle_data(self, t):
        if self.math is not None:
            self.math.append(html.escape(t))
        elif self.intitle:
            self.title += t
        elif not self.skip and self.lasttag not in ("style", "script"):
            look = {}
            for _, x in self.look:
                look |= x
            if self.pre is None and re.search(r"\\\(|\\\[|\$\$", t):    # pages that leave their formulas to a program
                for i, x in enumerate(re.split(r"\\\((.+?)\\\)|\\\[(.+?)\\\]|\$\$(.+?)\$\$", t, flags=re.S)):
                    if x:
                        self.runs.append(run(x.strip(), math=1) if i % 4 else run(x, **look))
            else:
                self.runs.append(run(t, **look))


def _int(v, default=1):
    return int(v) if str(v or "").isdigit() and int(v) < 1000 else default


def _hand(d: Doc, text: str, find) -> _Web:
    p = _Web(d, find)
    p.feed(text)
    p.close()
    p.flush()
    return p


def _near(path):
    """Pictures that lie beside the file, and nothing further up."""
    base = path.parent.resolve()

    def find(ref):
        q = (base / ref).resolve()
        return q.read_bytes() if base in q.parents and q.is_file() and q.stat().st_size < 40_000_000 else None
    return find


def _web(path, kind, name, lang, place, tell):
    d = Doc(kind="Web page")
    p = _hand(d, read_text(path, 30_000_000), _near(path))
    d.title = " ".join(p.title.split()) or p.meta.get("og:title", "")
    if p.meta.get("author") and len(p.meta["author"]) < 200:
        d.authors = [a.strip() for a in re.split(r"[;,]| and ", p.meta["author"]) if a.strip()]
    d.keywords = [w.strip() for w in p.meta.get("keywords", "").split(",") if w.strip()][:20]
    if getattr(d, "missing", 0):
        d.lost.append(f"{d.missing} picture(s) of the page are not in the file, only their address.")
    return d


def _epub(path, kind, name, lang, place, tell):
    d = Doc(kind="Book")
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("META-INF/container.xml"))
        opf = next(e.get("full-path") for e in root.iter() if e.tag.endswith("rootfile"))
        pkg, base = ET.fromstring(z.read(opf)), posixpath.dirname(opf)
        get = lambda t: [e.text.strip() for e in pkg.iter() if e.tag.endswith("}" + t) and e.text]
        d.title, d.authors = (get("title") or [""])[0], get("creator")
        y = re.search(r"\d{4}", " ".join(get("date")))
        d.year = int(y[0]) if y else None
        items, names = {e.get("id"): e for e in pkg.iter() if e.tag.endswith("}item")}, set(z.namelist())
        for e in [e for e in pkg.iter() if e.tag.endswith("}itemref")][:600]:
            it = items.get(e.get("idref"))
            if it is None or "nav" in (it.get("properties") or ""):
                continue
            href = posixpath.normpath(posixpath.join(base, urllib.parse.unquote(it.get("href"))))
            if href in names:
                here = posixpath.dirname(href)
                _hand(d, z.read(href).decode("utf-8", "replace"), lambda ref, here=here: z.read(q) if (q := posixpath.normpath(posixpath.join(here, ref))) in names else None)
    return d


# ---------------------------------------------------------------- Word

def _word(path, kind, name, lang, place, tell):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            if "word/document.xml" in z.namelist():
                return _docx(z, path)
            if "content.xml" in z.namelist():
                return _odt(z)
    new = _office(path, place, "docx")
    if not new:
        raise Unreadable("Old Word and RTF files need Word or LibreOffice on this computer. Save the file as .docx and drop that one.")
    with zipfile.ZipFile(new) as z:
        return _docx(z, new)


def _office(path, place, to) -> Path | None:
    """An old office file in its new form, with LibreOffice when it is there."""
    import subprocess
    exe = office.libreoffice()
    if not exe:
        return None
    out = place / "new"
    out.mkdir(exist_ok=True)
    try:
        office.run([exe, f"-env:UserInstallation={(place / 'lo').as_uri()}", "--headless", "--convert-to", to, "--outdir", str(out), str(path)], 180)
    except (OSError, subprocess.SubprocessError):
        return None
    return next(out.glob(f"*.{to}"), None)


class _Usual:
    """A Word file of the strict kind says the same things under other names: they are read as the usual ones."""
    def __init__(self, z):
        self.z, self.namelist = z, z.namelist

    def read(self, name):
        raw = self.z.read(name)
        if name.endswith((".xml", ".rels")) and b"purl.oclc.org/ooxml" in raw:
            for a in (b"wordprocessingml", b"drawingml", b"spreadsheetml", b"presentationml"):
                raw = re.sub(rb"http://purl\.oclc\.org/ooxml/" + a + rb"/", b"http://schemas.openxmlformats.org/" + a + b"/2006/", raw)
            raw = re.sub(rb"http://purl\.oclc\.org/ooxml/officeDocument/", b"http://schemas.openxmlformats.org/officeDocument/2006/", raw)
        return raw


def _docx(z, path):
    z = _Usual(z)
    root = ET.fromstring(z.read("word/document.xml"))
    for e in list(root.iter()):                 # text boxes are written twice, for old versions of Word
        for c in [c for c in e if c.tag.endswith("}Fallback")]:
            e.remove(c)
    names = set(z.namelist())
    rel = {e.get("Id"): e.get("Target") or "" for e in ET.fromstring(z.read("word/_rels/document.xml.rels"))} if "word/_rels/document.xml.rels" in names else {}
    styles, numbers, notes = {}, {}, {}
    if "word/styles.xml" in names:
        for s in ET.fromstring(z.read("word/styles.xml")).iter(W_ + "style"):
            n = s.find(W_ + "name")
            lv = s.find(f"{W_}pPr/{W_}outlineLvl")
            styles[s.get(W_ + "styleId")] = ((n.get(W_ + "val") if n is not None else "").lower(), _int(lv.get(W_ + "val"), 9) if lv is not None else None, s.find(f"{W_}pPr/{W_}numPr") is not None)
    if "word/numbering.xml" in names:
        t = ET.fromstring(z.read("word/numbering.xml"))
        kinds = {a.get(W_ + "abstractNumId"): {_int(l.get(W_ + "ilvl"), 0): (f.get(W_ + "val") if (f := l.find(W_ + "numFmt")) is not None else "decimal") for l in a.findall(W_ + "lvl")} for a in t.findall(W_ + "abstractNum")}
        numbers = {n.get(W_ + "numId"): kinds.get(n.find(W_ + "abstractNumId").get(W_ + "val"), {}) for n in t.findall(W_ + "num")}
    if "word/footnotes.xml" in names:
        for f in ET.fromstring(z.read("word/footnotes.xml")).findall(W_ + "footnote"):
            if f.get(W_ + "type") is None:
                notes[f.get(W_ + "id")] = "".join(x.text or "" for x in f.iter(W_ + "t")).strip()
    d, core, count = Doc(), _core(path), {}
    on = lambda pr, t: pr is not None and (e := pr.find(W_ + t)) is not None and e.get(W_ + "val") not in ("0", "false", "none")

    def runs(p, out, href=""):
        for e in p:
            t = e.tag
            if t == W_ + "r":
                pr = e.find(W_ + "rPr")
                va = pr.find(W_ + "vertAlign").get(W_ + "val") if pr is not None and pr.find(W_ + "vertAlign") is not None else ""
                font = pr.find(W_ + "rFonts").get(W_ + "ascii") or "" if pr is not None and pr.find(W_ + "rFonts") is not None else ""
                look = dict(b=on(pr, "b"), i=on(pr, "i"), sup=va == "superscript", sub=va == "subscript", code=bool(re.search(r"courier|consol|mono", font, re.I)), href=href)
                for x in e:
                    if x.tag == W_ + "t":
                        out.append(run(x.text or "", **look))
                    elif x.tag in (W_ + "tab", W_ + "br", W_ + "cr"):
                        out.append(run("\n" if look["code"] and x.tag != W_ + "tab" else " "))
                    elif x.tag == W_ + "noBreakHyphen":
                        out.append(run("-", **look))
                    elif x.tag == W_ + "footnoteReference":
                        out.append({"note": x.get(W_ + "id"), "t": ""})
                    else:
                        for b in x.iter(A_ + "blip"):
                            out.append({"pic": rel.get(b.get(R_ + "embed") or "", ""), "t": ""})
                        for b in x.iter("{urn:schemas-microsoft-com:vml}imagedata"):
                            out.append({"pic": rel.get(b.get(R_ + "id") or "", ""), "t": ""})
            elif t == W_ + "hyperlink":
                u = rel.get(e.get(R_ + "id") or "", "")
                runs(e, out, u if re.match(r"https?:|mailto:", u) else "")
            elif t == M_ + "oMath":
                out.append(run(maths.from_omml(e).strip(), math=1))
            elif t == M_ + "oMathPara":
                for x in e.findall(M_ + "oMath"):
                    out.append(run(maths.from_omml(x).strip(), math=2))
            elif t in (W_ + "ins", W_ + "smartTag", W_ + "sdt", W_ + "sdtContent", W_ + "fldSimple"):
                runs(e, out, href)
        return out

    def picture(target):
        try:
            return d.picture(z.read(posixpath.normpath(posixpath.join("word", target))) if target else b"")
        except Exception:
            d.missing = getattr(d, "missing", 0) + 1
            return ""

    def paragraph(p):
        pr = p.find(W_ + "pPr")
        sid = pr.find(W_ + "pStyle").get(W_ + "val") if pr is not None and pr.find(W_ + "pStyle") is not None else ""
        sname, slevel, slist = styles.get(sid, (sid.lower(), None, False))
        raw = runs(p, [])
        pics, foot = [picture(r["pic"]) for r in raw if "pic" in r], [notes.get(r["note"]) for r in raw if "note" in r]
        r = tidy([x for x in raw if "pic" not in x and "note" not in x]) if "code" not in sname and not (raw and all(x.get("code") for x in raw if x["t"].strip())) else [x for x in raw if "pic" not in x and "note" not in x]
        t = plain(r).strip()
        for n in pics:
            if n:
                d.add("figure", image=n, caption="", num="", name="Figure")
        if not t:
            return
        lv = pr.find(W_ + "outlineLvl") if pr is not None else None
        level = _int(lv.get(W_ + "val"), 9) if lv is not None else slevel
        m = re.match(r"(?:heading|titre|überschrift|título)\s?(\d)", sname)
        num = pr.find(W_ + "numPr") if pr is not None else None
        if sname in ("title", "titre") and not d.title:
            d.title = t
        elif sname in ("author", "authors", "auteur") and len(t) < 300:
            d.authors += [a.strip() for a in re.split(r"[,;]| and | et ", t) if a.strip()]
        elif sname in ("abstract", "résumé"):
            d.abstract = (d.abstract + " " + t).strip()
        elif m or level is not None and level < 9:
            d.add("head", level=int(m[1]) if m else level + 1, runs=[{k: v for k, v in x.items() if k != "b"} for x in r])
        elif re.match(r"caption|légende", sname) or CAPTION.match(t) and len(t) < 400 and d.parts and d.parts[-1]["k"] in ("figure", "table") and not d.parts[-1].get("caption"):
            c = CAPTION.match(t)
            last = next((q for q in reversed(d.parts[-2:]) if q["k"] in ("figure", "table") and not q.get("caption")), None)
            if last and not (c and c[1].lower().startswith("tab") and last["k"] == "figure"):
                last.update(caption=t[c.end():] if c else t, num=c[2] if c else "")
            else:
                d.cap = (t[c.end():] if c else t, c[2] if c else "", t)
        elif len(r) == 1 and r[0].get("math") == 2 or len(r) == 1 and r[0].get("math") and len(r[0]["t"]) > 6:
            d.add("eq", latex=r[0]["t"], text=maths.said(r[0]["t"]), num="", image="")
        elif len([x for x in r if x.get("math")]) == 1 and re.fullmatch(r"\W*\(?[A-Z]?[\d.]+[a-z]?\)?\W*", plain([x for x in r if not x.get("math")])):
            f = next(x["t"] for x in r if x.get("math"))
            d.add("eq", latex=f, text=maths.said(f), num=re.sub(r"[^\w.]", "", plain([x for x in r if not x.get("math")])), image="")
        elif "code" in sname or all(x.get("code") for x in r if x["t"].strip()) and len(t) > 3:
            t = "".join(x["t"] for x in r)
            if d.parts and d.parts[-1]["k"] == "code":
                d.parts[-1]["text"] += "\n" + t
            else:
                d.add("code", text=t, lang="")
        elif num is not None and num.find(W_ + "numId") is not None and num.find(W_ + "numId").get(W_ + "val") != "0" or slist or "list" in sname:
            nid = num.find(W_ + "numId").get(W_ + "val") if num is not None and num.find(W_ + "numId") is not None else sid
            deep = _int(num.find(W_ + "ilvl").get(W_ + "val"), 0) if num is not None and num.find(W_ + "ilvl") is not None else 0
            o = numbers.get(nid, {}).get(deep, "bullet" if "number" not in sname else "decimal") not in ("bullet", "none")
            count[nid, deep] = count.get((nid, deep), 0) + 1
            d.add("item", runs=r, ordered=o, mark=f"{count[nid, deep]}." if o else "•", depth=deep)
        else:
            d.add("quote" if "quote" in sname or "citation" in sname else "par", runs=[{**x, "math": 1} if x.get("math") else x for x in r])
        for n in foot:
            if n:
                d.add("note", runs=[run(n)])

    def table(e):
        rows, spans, open_ = [], [], {}
        head = 0
        for i, r in enumerate(e.findall(W_ + "tr")):
            row = []
            if r.find(f"{W_}trPr/{W_}tblHeader") is not None and head == i:
                head += 1
            for c in r.findall(W_ + "tc"):
                pr = c.find(W_ + "tcPr")
                w = _int(pr.find(W_ + "gridSpan").get(W_ + "val")) if pr is not None and pr.find(W_ + "gridSpan") is not None else 1
                v = pr.find(W_ + "vMerge") if pr is not None else None
                j = len(row)
                t = " ".join(x for q in c.iter(W_ + "p") if (x := plain(tidy([y for y in runs(q, []) if "pic" not in y and "note" not in y])).strip()))
                if v is not None and v.get(W_ + "val") != "restart" and j in open_:
                    open_[j][2] += 1
                    t = ""
                else:
                    s = [i, j, 1, w]
                    open_.pop(j, None)
                    if v is not None:
                        open_[j] = s
                    if w > 1 or v is not None:
                        spans.append(s)
                row += [t] + [""] * (w - 1)
            rows.append(row)
        w = max(map(len, rows), default=0)
        cap, num, whole = getattr(d, "cap", ("", "", ""))
        d.cap = ("", "", "")
        if w > 1 and any(any(r) for r in rows):
            d.add("table", rows=[r + [""] * (w - len(r)) for r in rows], head=head or 1, spans=[s for s in spans if s[2] * s[3] > 1], caption=cap, num=num, name="Table")
        else:                                   # a frame around a text
            for q in e.iter(W_ + "p"):
                paragraph(q)

    def walk(body):
        for e in body:
            if e.tag == W_ + "p":
                paragraph(e)
                if getattr(d, "cap", ("", "", ""))[2] and not CAPTION.match(plain(d.parts[-1].get("runs", [])) if d.parts else ""):
                    pass
            elif e.tag == W_ + "tbl":
                table(e)
            elif e.tag in (W_ + "sdt", W_ + "sdtContent"):
                walk(e)
    walk(root.find(W_ + "body"))
    if not d.title and core.get("title") and not re.search(r"^(document|nouveau document|new document|microsoft word|untitled|sans titre)", core["title"], re.I):
        d.title = core["title"]
    if not d.authors and " " in core.get("author", "").strip() and len(core["author"]) < 60:
        d.authors = [core["author"].strip()]
    y = re.match(r"(20\d\d|19\d\d)", core.get("date", ""))
    d.year = int(y[1]) if y else None
    if getattr(d, "missing", 0):
        d.lost.append(f"{d.missing} drawing(s) of the Word file could not be taken over.")
    return d


def _odt(z):
    d = Doc()
    T, TB, X = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}", "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}", "{http://www.w3.org/1999/xlink}"

    def runs(e, out, href=""):
        if e.text:
            out.append(run(e.text, href=href))
        for c in e:
            if c.tag in (T + "s", T + "tab", T + "line-break"):
                out.append(run(" "))
            elif c.tag == T + "note":
                pass
            elif c.tag.endswith("}image"):
                try:
                    d.add("figure", image=d.picture(z.read(c.get(X + "href"))), caption="", num="", name="Figure")
                except Exception:
                    d.missing = getattr(d, "missing", 0) + 1
            else:
                runs(c, out, c.get(X + "href") or href if c.tag == T + "a" else href)
            if c.tail:
                out.append(run(c.tail, href=href))
        return out

    def walk(e, deep=0, item=False):
        for c in e:
            if c.tag == T + "h":
                d.add("head", level=_int(c.get(T + "outline-level")), runs=tidy(runs(c, [])))
            elif c.tag == T + "p":
                r = tidy(runs(c, []))
                if r:
                    d.add("item", runs=r, ordered=False, mark="•", depth=deep - 1) if item else d.add("par", runs=r)
            elif c.tag == T + "list":
                walk(c, deep + 1)
            elif c.tag == T + "list-item":
                walk(c, deep, True)
            elif c.tag == TB + "table":
                rows = [[t for x in r if x.tag == TB + "table-cell" for t in [" ".join(plain(tidy(runs(p, []))) for p in x.iter(T + "p"))] * _int(x.get(TB + "number-columns-repeated"))] for r in c.iter(TB + "table-row")]
                w = max(map(len, rows), default=0)
                if w:
                    d.add("table", rows=[r + [""] * (w - len(r)) for r in rows], head=1, spans=[], caption="", num="", name="Table")
            else:
                walk(c, deep, item)
    walk(ET.fromstring(z.read("content.xml")))
    return d


# ---------------------------------------------------------------- PowerPoint

def _slides(path, kind, name, lang, place, tell):
    src = path
    if not zipfile.is_zipfile(path) or "ppt/presentation.xml" not in zipfile.ZipFile(path).namelist():
        src = _office(path, place, "pptx")
        if not src:
            raise Unreadable("This kind of presentation needs LibreOffice on this computer. Save it as .pptx and drop that one.")
    d, core = Doc(kind="Slides"), _core(src)
    P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
    with zipfile.ZipFile(src) as z:
        names = set(z.namelist())
        rels = lambda n: {e.get("Id"): posixpath.normpath(posixpath.join(posixpath.dirname(n), e.get("Target") or "")) if e.get("TargetMode") != "External" else e.get("Target") for e in ET.fromstring(z.read(r))} if (r := f"{posixpath.dirname(n)}/_rels/{posixpath.basename(n)}.rels") in names else {}
        top = rels("ppt/presentation.xml")
        order = [top.get(e.get(R_ + "id")) for e in ET.fromstring(z.read("ppt/presentation.xml")).iter(P + "sldId")]
        order = [n for n in order if n in names]
        d.pages = len(order)

        def runs(p, rel):
            out = []
            for e in p:
                if e.tag in (A_ + "r", A_ + "fld"):
                    pr = e.find(A_ + "rPr")
                    base = _int((pr.get("baseline") or "").lstrip("-"), 0) if pr is not None else 0
                    link = pr.find(A_ + "hlinkClick") if pr is not None else None
                    u = rel.get(link.get(R_ + "id") or "", "") if link is not None else ""
                    out.append(run("".join(x.text or "" for x in e.iter(A_ + "t")), b=pr is not None and pr.get("b") == "1", i=pr is not None and pr.get("i") == "1", sup=base and not (pr.get("baseline") or "").startswith("-"), sub=(pr.get("baseline") or "").startswith("-") if pr is not None else 0, href=u if re.match(r"https?:", u or "") else ""))
                elif e.tag == A_ + "br":
                    out.append(run(" "))
                else:
                    out += [run(maths.from_omml(m).strip(), math=1) for m in e.iter(M_ + "oMath")]
            return tidy(out)
        for n, s in enumerate(order, 1):
            root, rel = ET.fromstring(z.read(s)), rels(s)
            for e in list(root.iter()):
                for c in [c for c in e if c.tag.endswith("}Fallback")]:
                    e.remove(c)
            body, title = [], []
            for sh in root.iter():
                if sh.tag == P + "sp":
                    ph = next(sh.iter(P + "ph"), None)
                    kind_ = ph.get("type") or "body" if ph is not None else ""
                    if kind_ in ("sldNum", "dt", "ftr"):
                        continue
                    ps = [(q, runs(q, rel)) for q in sh.iter(A_ + "p")]
                    if kind_ in ("title", "ctrTitle"):
                        title += [x for _, r in ps for x in r + [run(" ")]]
                        continue
                    if ps and all("consol" in (f.get("typeface") or "").lower() or "courier" in (f.get("typeface") or "").lower() for q, _ in ps for f in q.iter(A_ + "latin")) and any(True for q, _ in ps for _ in q.iter(A_ + "latin")):
                        body.append(("code", dict(text="\n".join("".join(x.text or "" for x in q.iter(A_ + "t")) for q, _ in ps), lang="")))
                        continue
                    for q, r in ps:
                        if sum(bool(x.get("math")) for x in r) == 1 and re.fullmatch(r"\W*\(?[A-Z]?[\d.]*[a-z]?\)?\W*", plain([x for x in r if not x.get("math")])):
                            f = next(x["t"] for x in r if x.get("math"))
                            body.append(("eq", dict(latex=f, text=maths.said(f), num=re.sub(r"[^\w.]", "", plain([x for x in r if not x.get("math")])), image="")))
                        elif r:
                            pr = q.find(A_ + "pPr")
                            o = pr is not None and pr.find(A_ + "buAutoNum") is not None
                            free = kind_ in ("", "subTitle") and (pr is None or pr.find(A_ + "buChar") is None and not o) or pr is not None and pr.find(A_ + "buNone") is not None
                            body.append(("par", dict(runs=r)) if free else ("item", dict(runs=r, ordered=o, mark="1." if o else "•", depth=_int(pr.get("lvl"), 0) if pr is not None else 0)))
                elif sh.tag == A_ + "tbl":
                    rows = [[" ".join(plain(runs(q, rel)) for q in c.iter(A_ + "p")).strip() for c in r.findall(A_ + "tc")] for r in sh.findall(A_ + "tr")]
                    if rows:
                        body.append(("table", dict(rows=rows, head=1, spans=[[i, j, _int(c.get("rowSpan")), _int(c.get("gridSpan"))] for i, r in enumerate(sh.findall(A_ + "tr")) for j, c in enumerate(r.findall(A_ + "tc")) if _int(c.get("rowSpan")) * _int(c.get("gridSpan")) > 1], caption="", num="", name="Table")))
                elif sh.tag == P + "pic":
                    b = next(sh.iter(A_ + "blip"), None)
                    try:
                        body.append(("figure", dict(image=d.picture(z.read(rel[b.get(R_ + "embed")])), caption="", num="", name="Figure")))
                    except Exception:
                        d.missing = getattr(d, "missing", 0) + 1
            title = tidy(title)
            if n == 1 and title:
                d.title = plain(title)
            same = title and any(p["k"] == "head" for p in d.parts) and plain(d.of("head")[-1]["runs"]) == plain(title)
            if not same:                        # a subject that goes on over several slides
                d.add("head", level=2, runs=title or [run(f"Slide {n}")], page=n)
            for k, x in body:
                d.add(k, page=n, **x)
            for q in rel.values():
                if q and "notesSlide" in q and q in names:
                    for sh in ET.fromstring(z.read(q)).iter(P + "sp"):
                        ph = next(sh.iter(P + "ph"), None)
                        if ph is not None and ph.get("type") == "body" and (t := " ".join("".join(x.text or "" for x in p.iter(A_ + "t")) for p in sh.iter(A_ + "p")).strip()):
                            d.add("note", runs=[run(t)], page=n)
    if core.get("author") and " " in core["author"].strip():
        d.authors = [core["author"].strip()]
    if getattr(d, "missing", 0):
        d.lost.append(f"{d.missing} drawing(s) of the slides could not be taken over.")
    return d


# ---------------------------------------------------------------- tables and data

MOST = 20_000


def _grid(d, rows, name="", head=1):
    rows = [["" if v is None else (v.isoformat(" ")[:16].removesuffix(" 00:00") if hasattr(v, "isoformat") and not isinstance(v, str) else f"{v:g}" if isinstance(v, float) and abs(v) < 1e15 and len(f"{v!r}") > 14 else str(v)).strip() for v in r] for r in rows]
    while rows and not any(rows[-1]):
        rows.pop()
    w = max((i + 1 for r in rows for i, v in enumerate(r) if v), default=0)
    if not w:
        return
    if len(rows) > MOST:
        d.lost.append(f"Only the first {MOST:,} of {len(rows):,} rows were taken.")
    d.add("table", rows=[(r + [""] * w)[:w] for r in rows[:MOST]], head=head, spans=[], caption=name, num="", name="Table")


def _sheet(path, kind, name, lang, place, tell):
    from openpyxl import load_workbook
    d = Doc(clean_name(name), kind="Data")
    wb = load_workbook(path, data_only=True, read_only=True)
    for ws in wb.worksheets:
        rows = [list(r) for _, r in zip(range(MOST + 5), ws.iter_rows(values_only=True))]
        above, head, body = ledger.split_header([r for r in rows if any(v not in (None, "") for v in r)])
        for r in above:
            d.add("par", runs=[run(" ".join(str(v) for v in r if v not in (None, "")))])
        _grid(d, [head, *body] if head else body, ws.title if len(wb.worksheets) > 1 else "")
    wb.close()
    return d


def _table(path, kind, name, lang, place, tell):
    d = Doc(clean_name(name), kind="Data")
    _grid(d, ledger.read_table(read_text(path, 60_000_000)))
    return d


def _json(path, kind, name, lang, place, tell):
    text = read_text(path, 60_000_000)
    try:
        v = json.loads(text)
    except ValueError:
        v = [json.loads(l) for l in text.splitlines() if l.strip().startswith("{")]
    if isinstance(v, dict) and v.get("format") == "papershelf-document":
        return from_json(v)
    d = Doc(clean_name(name), kind="Data")
    if isinstance(v, list) and v and all(isinstance(r, dict) for r in v):
        _grid(d, editions._records(v))
    else:
        d.add("code", text=json.dumps(v, ensure_ascii=False, indent=2)[:2_000_000], lang="json")
    return d


def from_json(v: dict) -> Doc:
    """A document that was annotated before comes back whole."""
    d = Doc(str(v.get("title") or ""), authors=[str(a) for a in v.get("authors") or []], abstract=str(v.get("abstract") or ""), keywords=[str(a) for a in v.get("keywords") or []], year=v.get("year"), doi=str(v.get("doi") or ""), kind=str(v.get("kind") or "Document"), subject=str(v.get("subject") or ""), lang=str(v.get("language") or ""))
    d.images = {str(k): base64.b64decode(x) for k, x in (v.get("images") or {}).items()}
    d.parts = [p for p in v.get("content") or [] if isinstance(p, dict) and p.get("k")]
    d.refs = [{"n": str(r.get("n") or i), "x": str(r.get("text") or ""), **{b: r[a] for a, b in (("title", "t"), ("author", "a"), ("year", "year"), ("doi", "doi"), ("arxiv", "arxiv")) if r.get(a)}} for i, r in enumerate(v.get("references") or [], 1)]
    return d


def _bib(path, kind, name, lang, place, tell):
    from .cite import read_bib
    d = Doc(clean_name(name), kind="Data")
    d.refs = read_bib(read_text(path))
    return d


# ---------------------------------------------------------------- text, Markdown, LaTeX, code

def _text(path, kind, name, lang, place, tell):
    d = Doc()
    text = read_text(path).replace("\r\n", "\n").replace("\f", "\n\n")
    lines = text.split("\n")
    if sum(bool(re.search(r"\S {3,}\S|\t", l)) for l in lines) > .3 * len(lines):
        d.add("code", text=text.strip("\n"), lang="")
        return d
    for n, p in enumerate(re.split(r"\n\s*\n", text)):
        rows = [l.strip() for l in p.split("\n") if l.strip()]
        if not rows:
            continue
        m = re.match(r"^((?:\d+(?:\.\d+)*)\.?)\s+\S", rows[0])
        if len(rows) == 1 and len(rows[0]) < 90 and not re.search(r"[.!?;:,]$", rows[0]) and (m or n == 0 or rows[0].isupper() or ABSTRACT.match(rows[0]) or LISTED.match(rows[0])):
            d.add("head", level=1 + (m[1].rstrip(".").count(".") if m else 0), runs=[run(rows[0])])
        elif all(re.match(r"[-*•–]\s+", l) for l in rows):
            for l in rows:
                d.add("item", runs=_linked([run(re.sub(r"^[-*•–]\s+", "", l))]), ordered=False, mark="•", depth=0)
        else:
            joined = rows if sum(len(l) for l in rows) / len(rows) < 45 and len(rows) > 1 else [" ".join(rows)]
            for l in joined:
                d.add("par", runs=_linked([run(l)]))
    return d


def md_runs(t: str) -> list[dict]:
    """The inside of a line of Markdown."""
    out, at = [], 0
    pat = re.compile(r"(?P<code>(`+)(?P<c>.+?)\2(?!`))|(?P<math>\$\$?(?P<m>(?=\S)[^$\n]+?(?<=\S))\$\$?(?!\d))|(?P<pic>!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)[^)]*\))|(?P<link>\[(?P<txt>[^\]]+)\]\((?P<url>[^)\s]+)[^)]*\))|<(?P<auto>https?://[^>\s]+)>|(?P<bold>\*\*(?=\S)(?P<b>.+?)(?<=\S)\*\*|__(?=\S)(?P<b2>.+?)(?<=\S)__)|(?P<it>\*(?=\S)(?P<i>[^*]+?)(?<=\S)\*|(?<!\w)_(?=\S)(?P<i2>[^_]+?)(?<=\S)_(?!\w))|<(?P<ss>sup|sub)>(?P<s>.*?)</(?P=ss)>|(?P<bs>\\(?P<e>[\\`*_{}\[\]()#+.!$|<>~-]))|(?P<br><br\s*/?>)|\[\^(?P<foot>[^\]]+)\]")
    for m in pat.finditer(t):
        out.append(run(html.unescape(t[at:m.start()])))
        at = m.end()
        if m["code"]:
            out.append(run(m["c"].strip(), code=1))
        elif m["math"]:
            out.append(run(m["m"], math=1))
        elif m["pic"]:
            out.append({"t": "", "src": m["src"], "alt": m["alt"]})
        elif m["link"]:
            out += [dict(r, href=m["url"]) if re.match(r"https?:|mailto:", m["url"]) else r for r in md_runs(m["txt"])]
        elif m["auto"]:
            out.append(run(m["auto"], href=m["auto"]))
        elif m["bold"]:
            out += [dict(r, b=1) if not r.get("math") else r for r in md_runs(m["b"] or m["b2"])]
        elif m["it"]:
            out += [dict(r, i=1) if not r.get("math") else r for r in md_runs(m["i"] or m["i2"])]
        elif m["ss"]:
            out.append(run(m["s"], **{m["ss"]: 1}))
        elif m["bs"]:
            out.append(run(m["e"]))
        elif m["foot"]:
            out.append(run(m["foot"], sup=1))
        else:
            out.append(run(" "))
    out.append(run(html.unescape(t[at:])))
    return out


def _markdown(path, kind, name, lang, place, tell):
    d = Doc()
    from_markdown(d, read_text(path), _near(path))
    if getattr(d, "missing", 0):
        d.lost.append(f"{d.missing} picture(s) named in the text were not found beside the file.")
    return d


def from_markdown(d: Doc, text: str, find=lambda r: None) -> None:
    lines, k = text.replace("\r\n", "\n").split("\n"), 0
    if lines and lines[0].strip() == "---" and "---" in [l.strip() for l in lines[1:60]]:       # facts written at the top
        end = next(i for i in range(1, 60) if lines[i].strip() == "---")
        for l in lines[1:end]:
            m = re.match(r"(title|author|authors|date|abstract|keywords|doi)\s*:\s*(.+)", l, re.I)
            if m:
                a, v = m[1].lower(), m[2].strip().strip("\"'")
                many = [x.strip().strip("\"'") for x in re.split(r"[,;]", v.strip("[]")) if x.strip()]
                if a == "title":
                    d.title = v
                elif a in ("author", "authors"):
                    d.authors = many
                elif a == "keywords":
                    d.keywords = many
                elif a == "date":
                    d.year = int(y[0]) if (y := re.search(r"\d{4}", v)) else None
                else:
                    setattr(d, a, v)
        k = end + 1
    buf: list = []

    def runs(t):
        r = []
        for x in md_runs(t):
            if "src" in x:
                try:
                    data = find(urllib.parse.unquote(x["src"])) if not x["src"].startswith("data:") else base64.b64decode(x["src"].partition(",")[2])
                    p = d.add("figure", image=d.picture(data), caption=x["alt"], num="", name="Figure") if data else None
                except Exception:
                    p = None
                if p:
                    m = CAPTION.match(x["alt"])
                    p.update(caption=x["alt"][m.end():] if m else x["alt"], num=m[2] if m else "")
                else:
                    d.missing = getattr(d, "missing", 0) + 1
            else:
                r.append(x)
        return _linked(tidy(r))

    def flush():
        if buf:
            t = " ".join(buf)
            buf.clear()
            m = re.fullmatch(r"\s*\*{0,2}((?:Table|Figure|Tableau)\s+[\d.]+)[:.]?\*{0,2}\s*(.*)", t)
            last = d.parts[-1] if d.parts else {}
            if m and last.get("k") in ("table", "figure") and not last.get("caption"):
                last.update(caption=plain(md_runs(m[2])), num=re.search(r"[\d.]+", m[1])[0].strip("."))
                return
            r = runs(t)
            if r:
                d.add("par", runs=r)
    cells = lambda l: [plain(tidy(md_runs(c.replace("\\|", "|").strip()))) for c in re.split(r"(?<!\\)\|", l.strip().removeprefix("|").removesuffix("|"))]
    while k < len(lines):
        l = lines[k]
        if m := re.match(r"\s*(```+|~~~+)\s*([\w+#-]*)", l):
            flush()
            end = next((i for i in range(k + 1, len(lines)) if lines[i].strip().startswith(m[1])), len(lines))
            d.add("code", text="\n".join(lines[k + 1:end]), lang=m[2]) if m[2] != "math" else d.add("eq", latex="\n".join(lines[k + 1:end]), text=maths.said("\n".join(lines[k + 1:end])), num="", image="")
            k = end + 1
            continue
        if re.match(r"\s*(\$\$|\\\[)", l):
            flush()
            close = "$$" if "$$" in l else "\\]"
            first = l.strip()[2:]
            body = [first]
            while close not in body[-1] and k + 1 < len(lines):
                k += 1
                body.append(lines[k])
            f, _, rest = "\n".join(body).partition(close)
            num = re.search(r"\\tag\{([^}]*)\}|\(([\d.]+)\)\s*$", f + rest)
            f = re.sub(r"\\tag\{[^}]*\}", "", f).strip()
            d.add("eq", latex=f, text=maths.said(f), num=(num[1] or num[2]) if num else "", image="")
            k += 1
            continue
        if m := re.match(r"(#{1,6})\s+(.+?)\s*#*$", l):
            flush()
            d.add("head", level=len(m[1]), runs=runs(m[2]))
        elif k + 1 < len(lines) and "|" in l and re.fullmatch(r"\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*", lines[k + 1]) and "-" in lines[k + 1]:
            flush()
            rows, k = [cells(l)], k + 2
            while k < len(lines) and "|" in lines[k] and lines[k].strip():
                rows.append(cells(lines[k]))
                k += 1
            w = max(map(len, rows))
            cap = d.parts.pop() if d.parts and d.parts[-1]["k"] == "par" and (c := CAPTION.match(plain(d.parts[-1]["runs"]))) and len(plain(d.parts[-1]["runs"])) < 400 else None
            t = plain(cap["runs"]) if cap else ""
            d.add("table", rows=[r + [""] * (w - len(r)) for r in rows], head=1, spans=[], caption=t[c.end():] if cap else "", num=c[2] if cap else "", name="Table")
            continue
        elif m := re.match(r"(\s*)([-*+]|\d{1,3}[.)])\s+(.*)", l):
            flush()
            body = [m[3]]
            while k + 1 < len(lines) and re.match(r"\s{2,}\S", lines[k + 1]) and not re.match(r"\s*([-*+]|\d{1,3}[.)])\s", lines[k + 1]):
                k += 1
                body.append(lines[k].strip())
            r = runs(" ".join(body))
            if r:
                own = not m[2][0].isdigit() and re.match(r"\(?(?:[a-hA-H]|[ivx]{1,4})[.)]\s+", r[0].get("t") or "") and "b" not in r[0] and re.match(r"(\S+)\s+(.*)", r[0]["t"], re.S)     # "- a) …" keeps its own letter
                if own:
                    r = [*([{**r[0], "t": own[2]}] if own[2] else []), *r[1:]]
                d.add("item", runs=r, ordered=bool(own) or m[2][0].isdigit(), mark=own[1] if own else m[2] if m[2][0].isdigit() else "•", depth=len(m[1].expandtabs(4)) // 2)
        elif l.lstrip().startswith(">"):
            flush()
            body = []
            while k < len(lines) and lines[k].lstrip().startswith(">"):
                body.append(lines[k].lstrip()[1:].strip())
                k += 1
            r = runs(" ".join(body))
            if r:
                d.add("quote", runs=r)
            continue
        elif m := re.match(r"\[\^([^\]]+)\]:\s*(.*)", l):
            flush()
            d.add("note", runs=runs(m[2]))
        elif re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", l):
            flush()
        elif not l.strip():
            flush()
        elif re.match(r"\s*<(table|figure|div|p|h\d|ul|ol|details|img)\b", l, re.I):       # a page of HTML inside the text
            flush()
            body = [l]
            while k + 1 < len(lines) and lines[k + 1].strip():
                k += 1
                body.append(lines[k])
            _hand(d, "\n".join(body), find)
        elif k + 1 < len(lines) and buf == [] and re.fullmatch(r"=+|-{3,}", lines[k + 1].strip()):
            d.add("head", level=1 if lines[k + 1].strip()[0] == "=" else 2, runs=runs(l.strip()))
            k += 1
        else:
            buf.append(l.strip())
        k += 1
    flush()


def _code(path, kind, name, lang, place, tell):
    d = Doc(clean_name(name), kind="Code")
    ext = path.suffix.lower().lstrip(".") or Path(name).suffix.lower().lstrip(".")
    d.add("code", text=read_text(path, 5_000_000).rstrip(), lang={"py": "python", "js": "javascript", "ts": "typescript", "rb": "ruby", "sh": "bash", "yml": "yaml", "h": "c", "hpp": "cpp", "cs": "csharp"}.get(ext, ext))
    return d


def _notebook(path, kind, name, lang, place, tell):
    d, v = Doc(), json.loads(read_text(path, 80_000_000))
    speaks = ((v.get("metadata") or {}).get("kernelspec") or {}).get("language") or "python"
    whole = lambda x: x if isinstance(x, str) else "".join(x or [])
    for c in v.get("cells", []):
        src = whole(c.get("source"))
        if c.get("cell_type") == "markdown":
            att = {k: base64.b64decode(next(iter(x.values()))) for k, x in (c.get("attachments") or {}).items()}
            from_markdown(d, src, lambda r, att=att: att.get(r.removeprefix("attachment:")) or _near(path)(r))
        elif src.strip():
            d.add("code", text=src, lang=speaks)
            for o in c.get("outputs") or []:
                data = o.get("data") or {}
                pic = data.get("image/png") or data.get("image/jpeg")
                if pic:
                    d.add("figure", image=d.picture(base64.b64decode(whole(pic))), caption="", num="", name="Figure")
                elif data.get("text/html") and "<table" in whole(data["text/html"]):
                    _hand(d, whole(data["text/html"]), lambda r: None)
                elif t := re.sub(r"\x1b\[[\d;]*m", "", whole(o.get("text") or data.get("text/plain") or "\n".join(o.get("traceback") or []))).strip():
                    d.add("code", text=t[:20000], lang="", out=1)
    return d


def _mail(path, kind, name, lang, place, tell):
    import email
    import email.policy
    m = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
    d = Doc(str(m["subject"] or ""), kind="Email")
    d.add("table", rows=[[k, str(m[k])] for k in ("From", "To", "Cc", "Date") if m[k]], head=0, spans=[], caption="", num="", name="Table")
    b = m.get_body(preferencelist=("html", "plain"))
    if b and b.get_content_type() == "text/html":
        _hand(d, b.get_content(), lambda r: None)
    elif b:
        for t in re.split(r"\n\s*\n", b.get_content()):
            if t.strip():
                d.add("par", runs=_linked([run(" ".join(t.split()))]))
    if files := [a.get_filename() for a in m.iter_attachments() if a.get_filename()]:
        d.lost.append("The attached files are not included: " + ", ".join(files) + ".")
    return d


# ---------- LaTeX

GROUP = r"\{((?:[^{}]|\\[{}]|\{(?:[^{}]|\\[{}]|\{(?:[^{}]|\\[{}]|\{[^{}]*\})*\})*\})*)\}"


def tex_runs(t: str, cites=None) -> list[dict]:
    """The words of a LaTeX paragraph with their look."""
    out, at = [], 0
    pat = re.compile(r"(?<!\\)\$(?P<m>(?:[^$\\]|\\.)+)\$|\\\((?P<m2>.+?)\\\)|\\(?P<cmd>textbf|emph|textit|texttt|textsuperscript|textsubscript|underline|textsc|textsf|textrm|url|path|mbox|text)\s*" + GROUP + r"|\\href\s*" + GROUP + r"\s*" + GROUP + r"|\\(?P<cite>[a-zA-Z]*cite[a-zA-Z]*)\*?(?:\[[^\]]*\])*\s*\{(?P<keys>[^}]*)\}|\\(?P<note>footnote|thanks)\s*" + GROUP + r"|\\verb(?P<q>[^\w\s*])(?P<v>.*?)(?P=q)", re.S)
    for m in pat.finditer(t):
        out.append(run(_said(t[at:m.start()])))
        at = m.end()
        g = [x for x in m.groups()]
        if m["m"] or m["m2"]:
            out.append(run((m["m"] or m["m2"]).strip(), math=1))
        elif m["cmd"]:
            inner, c = g[3], m["cmd"]
            look = {"textbf": "b", "emph": "i", "textit": "i", "texttt": "code", "textsuperscript": "sup", "textsubscript": "sub"}.get(c)
            if c in ("url", "path"):
                u = inner.replace("\\", "")
                out.append(run(u, href=u if c == "url" else "", code=c == "path"))
            else:
                out += [dict(r, **({look: 1} if look else {})) if not r.get("math") else r for r in tex_runs(inner, cites)]
        elif m["cite"]:
            keys = [k.strip() for k in m["keys"].split(",")]
            out.append(run("[" + ", ".join((cites or {}).get(k, k) for k in keys) + "]"))
        elif m["note"]:
            out.append({"t": "", "foot": g[g.index(m["note"]) + 1]})
        elif m["q"]:
            out.append(run(m["v"], code=1))
        else:
            out += [dict(r, href=g[4].replace("\\", "")) for r in tex_runs(g[5], cites)]
    out.append(run(_said(t[at:])))
    return out


def _said(t: str) -> str:
    """editions.detex without trimming the ends."""
    a, b = re.match(r"\s*", t)[0], re.search(r"\s*$", t)[0]
    if not t.strip():
        return " " if t else ""
    t = re.sub(r"\\(?:ref|eqref|autoref|cref|Cref)\*?\{([^}]*)\}", lambda m: f"\x01{m[1]}\x02", t)
    return (" " if a else "") + editions.detex(t) + (" " if b else "")


def _latex(path, kind, name, lang, place, tell):
    base = path.parent.resolve()

    def pull(t, deep=0):
        def one(m):
            for q in (m[1], m[1] + ".tex"):
                p = (base / q).resolve()
                if base in p.parents and p.is_file() and deep < 5:
                    return pull(re.sub(r"(?<!\\)%.*", "", read_text(p)), deep + 1)
            return ""
        return re.sub(r"\\(?:input|include|subfile)\s*\{([^}]+)\}", one, t)
    body = pull(re.sub(r"(?<!\\)%.*", "", read_text(path)))
    d = Doc()
    arg = lambda c, t=body: (m[1] if (m := re.search(r"\\" + c + r"\*?\s*(?:\[[^\]]*\]\s*)?" + GROUP, t, re.S)) else "")
    short = {}                                  # the author's own shorthands
    for m in re.finditer(r"\\(?:re)?newcommand\*?\s*\{?\\([A-Za-z]+)\}?\s*(?:\[(\d)\])?\s*" + GROUP + r"|\\def\s*\\([A-Za-z]+)\s*" + GROUP + r"|\\DeclareMathOperator\*?\s*\{\\([A-Za-z]+)\}\s*" + GROUP, body):
        if m[1]:
            short[m[1]] = (int(m[2] or 0), m[3])
        elif m[4]:
            short[m[4]] = (0, m[5])
        else:
            short[m[6]] = (0, f"\\operatorname{{{m[7]}}}")
    start = body.find("\\begin{document}")
    main = body[start + 16:].split("\\end{document}")[0] if start >= 0 else body
    head = body
    for _ in range(3):
        for k, (n, v) in short.items():
            if k in ("input", "include"):
                continue
            pat = r"\\" + k + r"(?![A-Za-z])" + (r"\s*" + GROUP) * n
            f = lambda m, v=v, n=n: re.sub(r"#(\d)", lambda x: m[int(x[1])] if int(x[1]) <= n else "", v) if n else v
            main, head = re.sub(pat, f, main), re.sub(pat, f, head)
    d.title = plain(tidy(tex_runs(re.sub(r"\\\\", " ", arg("title", head)))))
    d.authors = [a for a in (re.sub(r"\s*[\d*†]+$", "", editions.detex(x)).strip(" ,") for m in re.findall(r"\\author(?:\[[^\]]*\])?\s*" + GROUP, head, re.S) for x in re.split(r"\\and\b|\\\\", re.sub(r"\\(?:thanks|inst|orcidID|email)\s*" + GROUP, "", m))) if 3 < len(a) < 60 and "@" not in a][:30]
    m = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", main, re.S) or re.search(r"\\abstract\s*" + GROUP, main, re.S)
    if m:
        d.abstract = " ".join(plain(tidy(tex_runs(m[1]))).split())
        main = main.replace(m[0], "")
    m = re.search(r"\\begin\{keywords?\}(.*?)\\end\{keywords?\}|\\keywords\s*" + GROUP, main, re.S)
    if m:
        d.keywords = [w.strip(" .") for w in re.split(r"[;,]|\\and\b|\\sep\b", editions.detex((m[1] or m[2]).replace("\\and", ";").replace("\\sep", ";"))) if w.strip(" .")]
        main = main.replace(m[0], "")
    cites: dict = {}
    m = re.search(r"\\begin\{thebibliography\}\s*\{[^}]*\}(.*?)\\end\{thebibliography\}", main, re.S)
    if m:
        for k, t in re.findall(r"\\bibitem(?:\[[^\]]*\])?\s*\{([^}]*)\}(.*?)(?=\\bibitem|$)", m[1], re.S):
            x = " ".join(plain(tidy(tex_runs(t.replace("\\newblock", " ")))).split())
            cites[k.strip()] = str(len(d.refs) + 1)
            d.refs.append({"n": cites[k.strip()], "x": x, **refs.parse(x)})
        main = main.replace(m[0], "")
    else:
        from .cite import read_bib
        order = [k.strip() for m in re.finditer(r"\\[a-zA-Z]*cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\s*\{([^}]*)\}", main) for k in m[1].split(",")]
        for f in re.findall(r"\\(?:bibliography|addbibresource)\s*\{([^}]+)\}", body):
            for n in f.split(","):
                p = (base / (n.strip().removesuffix(".bib") + ".bib")).resolve()
                if base in p.parents and p.is_file():
                    known = {r["key"]: r for r in read_bib(read_text(p))}
                    for k in dict.fromkeys(order):
                        if k in known and k not in cites:
                            cites[k] = str(len(d.refs) + 1)
                            d.refs.append({**known[k], "n": cites[k]})
    count = {"figure": 0, "table": 0, "eq": 0, "sec": [0, 0, 0]}
    plainly = bool(re.search(r"\\setcounter\{secnumdepth\}\{(?:0|-\d)\}", body))
    labels: dict = {}
    find = _near(path)
    places = [""] + re.findall(r"\{([^{}]+)\}", arg("graphicspath") or (m[0] if (m := re.search(r"\\graphicspath\s*\{(?:\{[^}]*\})+\}", body)) else ""))

    def pic(ref):
        for g in places:
            for e in ("", ".png", ".jpg", ".jpeg", ".pdf"):
                data = find((g + ref + e).replace("\\", "/"))
                if data:
                    if data[:5] == b"%PDF-":
                        with pdfium.PdfDocument(data) as pdf:
                            im = pdf[0].render(scale=min(4, 1600 / max(1, pdf[0].get_width()))).to_pil().convert("RGB")
                        b = io.BytesIO()
                        im.save(b, "PNG")
                        data = b.getvalue()
                    try:
                        return d.picture(data)
                    except Exception:
                        return ""
        return ""

    def label(t, v):
        for x in re.findall(r"\\label\s*\{([^}]*)\}", t):
            labels[x] = v

    def paras(t, kind="par", **more):
        for p in re.split(r"\n\s*\n|\\par\b", t):
            r = tex_runs(re.sub(r"\\label\s*\{[^}]*\}|\\(?:centering|noindent|maketitle|tableofcontents|newpage|clearpage|bigskip|medskip|smallskip|hfill|appendix|sloppy|small|footnotesize)\b", "", p).strip(), cites)
            foot = [x["foot"] for x in r if "foot" in x]
            r = tidy([x for x in r if "foot" not in x])
            if any(x["t"].strip(" .") for x in r):
                d.add(kind, runs=r, **more)
                kind, more = ("par", {}) if kind == "item" else (kind, more)
            for f in foot:
                d.add("note", runs=tidy(tex_runs(f, cites)))

    def items(t, o, deep):
        bits = _outer(t, r"\\item\b\s*(?:\[([^\]]*)\])?")
        for n, (m, x) in enumerate(bits, 1):
            own = editions.detex(m[1]) if m[1] else ""
            if own and not o:
                x = f"\\textbf{{{m[1]}}} " + x
            lead, *rest = re.split(r"(?=\\begin\{)", x, maxsplit=1)
            paras(lead.strip(), "item", ordered=o, mark=own or f"{n}." if o else "•", depth=deep)
            for q in rest:
                block(q, deep + 1)

    def block(t, deep=0):
        at = 0
        while m := re.compile(r"\\begin\s*\{([a-zA-Z]+\*?)\}|\\\[|(?<!\\)\$\$|\\(part|chapter|section|subsection|subsubsection|paragraph)(\*?)\s*(?:\[[^\]]*\])?\s*(?=\{)|\\includegraphics\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}").search(t, at):
            paras(t[at:m.start()])
            if m[2]:
                g = re.compile(GROUP, re.S).match(t, m.end())
                if not g:
                    at = m.end()
                    continue
                lv = {"part": 1, "chapter": 1, "section": 1, "subsection": 2, "subsubsection": 3, "paragraph": 4}[m[2]]
                num = ""
                if not m[3] and lv < 4 and not plainly:
                    s = count["sec"]
                    s[lv - 1] += 1
                    s[lv:] = [0] * (3 - lv)
                    num = ".".join(map(str, s[:lv]))
                d.add("head", level=lv, runs=tidy(([run(num + " ")] if num else []) + tex_runs(g[1], cites)))
                at = g.end()
                label(t[at:at + 200].split("\n\n")[0], num)
                continue
            if m[4]:
                n = pic(m[4])
                if n:
                    d.add("figure", image=n, caption="", num="", name="Figure")
                else:
                    d.missing = getattr(d, "missing", 0) + 1
                at = m.end()
                continue
            env = m[1]
            if not env:
                end = t.find("\\]" if m[0] == "\\[" else "$$", m.end())
                end = len(t) if end < 0 else end
                equation(t[m.end():end], False)
                at = end + 2
                continue
            end, d_ = None, 0
            for x in re.finditer(r"\\(begin|end)\s*\{" + re.escape(env) + r"\}", t[m.start():]):
                d_ += 1 if x[1] == "begin" else -1
                if not d_:
                    end = x
                    break
            inner = t[m.end():m.start() + end.start()] if end else t[m.end():]
            at = m.start() + end.end() if end else len(t)
            e = env.rstrip("*")
            if e in ("equation", "align", "gather", "multline", "eqnarray", "displaymath", "math", "flalign", "alignat"):
                equation(inner, not env.endswith("*") and e not in ("displaymath", "math"), e)
            elif e in ("itemize", "enumerate", "description", "compactitem", "compactenum"):
                items(re.sub(r"^\s*\[[^\]]*\]", "", inner), "enum" in e, deep)
            elif e in ("lstlisting", "verbatim", "minted", "Verbatim", "algorithmic", "alltt"):
                x = re.sub(r"^\s*(?:\[([^\]]*)\])?(?:\{(\w+)\})?", "", inner, count=1) if e != "verbatim" else inner
                sp = re.search(r"language=(\w+)", inner[:200])
                d.add("code", text=x.strip("\n"), lang=(sp[1] if sp else (re.match(r"\s*(?:\[[^\]]*\])?\{(\w+)\}", inner) or [0, ""])[1] if e == "minted" else "").lower())
            elif e in ("tabular", "tabularx", "longtable", "tabulary"):
                grid(m[0] + inner, "", "")
            elif e in ("table", "figure", "wrapfigure", "wraptable", "SCfigure", "sidewaystable"):
                k = "table" if "table" in e else "figure"
                count[k] += 1
                n = str(count[k])
                c = re.search(r"\\caption\s*(?:\[[^\]]*\])?\s*" + GROUP, inner, re.S)
                cap = plain(tidy(tex_runs(c[1], cites))) if c else ""
                label(inner, n)
                if (tb := re.search(r"\\begin\{(tabular\w*|longtable)\}.*?\\end\{\1\}", inner, re.S)):
                    grid(tb[0].rsplit("\\end", 1)[0], cap, n)
                else:
                    got = [q for g in re.findall(r"\\includegraphics\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}", inner) for q in [pic(g)] if q or d.__dict__.update(missing=getattr(d, "missing", 0) + 1)]
                    for i, q in enumerate(got):
                        d.add("figure", image=q, caption=cap if i == len(got) - 1 else "", num=n, name="Figure" if k == "figure" else "Table")
                    if not got and cap:
                        d.add("par", runs=[run(f"[{'Figure' if k == 'figure' else 'Table'} {n}: {cap}]", i=1)])
            elif e in ("quote", "quotation", "verse"):
                paras(inner, "quote")
            elif e in ("tikzpicture", "pgfpicture", "axis"):
                d.missing = getattr(d, "missing", 0) + 1
            elif e in ("theorem", "lemma", "definition", "proof", "corollary", "proposition", "remark", "example", "proposition"):
                o = re.match(r"\s*\[([^\]]*)\]", inner)
                block(f"\\textbf{{{e.capitalize()}{f' ({o[1]})' if o else ''}.}} " + (inner[o.end():] if o else inner).strip(), deep)
            else:
                block(re.sub(r"^(?:\s*(?:\[[^\]]*\]|\{[^{}]*\}))+", "", inner) if e in ("minipage", "adjustbox", "multicols", "subfigure") else inner, deep)
        paras(t[at:])

    def equation(f, numbered, env=""):
        tag = re.search(r"\\tag\*?\{([^}]*)\}", f)
        num = tag[1] if tag else ""
        if numbered and not tag and "\\nonumber" not in f and "\\notag" not in f:
            count["eq"] += 1
            num = str(count["eq"])
        label(f, num)
        f = re.sub(r"\\label\s*\{[^}]*\}|\\tag\*?\{[^}]*\}", "", f).strip()
        if env in ("align", "eqnarray", "gather", "multline", "flalign", "alignat") and "\\\\" in f:
            f = "\\begin{" + ("aligned" if "&" in f else "gathered") + "}" + f + "\\end{" + ("aligned" if "&" in f else "gathered") + "}"
        if f.strip():
            d.add("eq", latex=re.sub(r"\n\s*", "\n", f), text=maths.said(f), num=num, image="")

    def grid(t, cap, num):
        b = re.sub(r"^\\begin\{[^}]*\}(?:\s*(?:\[[^\]]*\]|" + GROUP + r"))+", "", t.strip(), count=1)
        rules = [m.start() for m in re.finditer(r"\\midrule|\\hline", b)]
        b2 = re.sub(r"\\(?:toprule|midrule|bottomrule|hline|endhead|endfirsthead|cmidrule(?:\([^)]*\))?\{[^}]*\}|cline\{[^}]*\}|addlinespace)(?:\[[^\]]*\])?", lambda m: "\x03" if m[0].startswith("\\midrule") else "", b)
        rows, spans, head, left = [], [], 0, {}
        for r in re.split(r"\\\\(?:\s*\[[^\]]*\])?|\\tabularnewline", b2):
            if "\x03" in r and not head:
                head = len(rows)
            r = r.replace("\x03", "")
            if not r.strip():
                continue
            row = []
            for c in re.split(r"(?<!\\)&", r):
                w, tall = 1, 1
                if m := re.match(r"\s*\\multicolumn\s*\{(\d+)\}\s*\{[^}]*\}\s*" + GROUP, c, re.S):
                    w, c = int(m[1]), m[2]
                if m := re.match(r"\s*\\multirow\s*(?:\[[^\]]*\])?\s*\{(-?\d+)\}\s*\{[^}]*\}\s*" + GROUP, c, re.S):
                    tall, c = abs(int(m[1])), m[2]
                if w > 1 or tall > 1:
                    spans.append([len(rows), len(row), tall, w])
                row += [re.sub(r"\s+", " ", plain(tidy([x for x in tex_runs(c, cites) if "foot" not in x])))] + [""] * (w - 1)
            rows.append(row)
        w = max(map(len, rows), default=0)
        if w:
            d.add("table", rows=[r + [""] * (w - len(r)) for r in rows], head=head or (1 if rules else 0), spans=spans, caption=cap, num=num, name="Table")
    block(main)
    for p in d.parts:                           # "see Figure \ref{x}" gets its number
        for r in p.get("runs", []):
            r["t"] = re.sub("\x01([^\x02]*)\x02", lambda m: labels.get(m[1]) or "?", r["t"])
        if "caption" in p:
            p["caption"] = re.sub("\x01([^\x02]*)\x02", lambda m: labels.get(m[1]) or "?", p["caption"])
    d.abstract = re.sub("\x01([^\x02]*)\x02", lambda m: labels.get(m[1]) or "?", d.abstract)
    if getattr(d, "missing", 0):
        d.lost.append(f"{d.missing} picture(s) or drawing(s) of the LaTeX source were not found beside the file.")
    return d


def _outer(t, pat):
    """Pieces that start with a mark, without looking inside blocks of the same kind."""
    out, deep = [], 0
    for m in re.finditer(r"\\begin\s*\{[^}]*\}|\\end\s*\{[^}]*\}|" + pat, t):
        if m[0].startswith("\\begin"):
            deep += 1
        elif m[0].startswith("\\end"):
            deep -= 1
        elif not deep:
            out.append(m)
    return [(m, t[m.end():n.start() if n else len(t)]) for m, n in zip(out, out[1:] + [None])]
