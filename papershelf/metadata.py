"""Find the title, authors, abstract, keywords and identifiers of a paper."""
from __future__ import annotations

import re
import statistics
import unicodedata
from datetime import date

from .arabic import is_rtl
from .arabic import title as arabic_title
from .layout import Page, join_lines
from .structure import KNOWN, REFERENCES

ARXIV = re.compile(r"arxiv:?\s*(\d{4}\.\d{4,5})(?:v\d+)?", re.I)
ARXIV_FILE = re.compile(r"(?<!\d)(\d{2}(?:0[1-9]|1[0-2])\.\d{4,5})(?:v\d+)?(?!\d)")
DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>,;]+[^\s\"<>,;.)\]]", re.I)
AFFIL = re.compile(
    r"\b(universit\w*|institut\w*|maison|politecnico|torino|nanosyst\w*|[ée]cole|polytechnique|f[ée]d[ée]rale|simulation|systèmes|departe?ment|département|laborator\w*|laboratoire|lab|labs|school|college|facult\w*|"
    r"research|inc|corp|ltd|gmbh|centre|center|academy|team|group|google|microsoft|ibm|meta|baidu|amazon|nvidia|openai|"
    r"huawei|tencent|alibaba|hospital|email|e-mail|equal|contribution|corresponding|author|authors|version|street|avenue|"
    r"usa|uk|china|france|germany|switzerland|india|japan|canada|tunisia|tunisie|sciences|science|engineering|technology|"
    r"technologies|computer|software|review|repository|archive|published|submitted|editor|reviewers|license|project|"
    r"code|data|models?|demo|for|of|and|the|with|city|york|program|graduate|bioinformatics|genome|physics|mathematics|informatique|california|washington|beijing|shanghai|paris|london|received|accepted|revised|january|february|march|april|june|july|august|september|october|november|december)\b", re.I)
PARTICLES = {"de", "da", "di", "van", "von", "der", "den", "la", "le", "el", "al", "bin", "ben", "dos", "du", "del", "ter", "y"}


# Marks that are left out when words are compared, and Arabic letters written in more than one way.
_SAME = {i: None for i in range(0x300, 0xFE30) if unicodedata.combining(chr(i))} | dict.fromkeys((0x640, 0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069, 0xFEFF))
_SAME |= {ord(a): b for a, b in zip("ٱىةیکہھ", "ايهيكهه")} | {0x660 + i: str(i) for i in range(10)} | {0x6F0 + i: str(i) for i in range(10)}


def fold(s: str) -> str:
    """Lower case, without accents or vowel signs, with the forms of alef, yeh and teh marbuta made equal."""
    return s.lower() if s.isascii() else unicodedata.normalize("NFKD", s).translate(_SAME).lower()


def tokens(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold(s))


def extract(pages: list[Page], info: dict, filename: str) -> dict:
    from .kinds import kind_of
    marked = any(re.match(r"\W*(abstract|résumé|a\s?b\s?s\s?t\s?r\s?a\s?c\s?t)\b", b.text, re.I) for p in pages[:3] for b in p.blocks)
    refs = any(REFERENCES.match(b.text) for p in pages[1:] for b in p.blocks if b.kind == "heading")
    kind = kind_of(pages, marked, refs, info, filename)
    out = _paper(pages, info, filename) if kind == "Research paper" else _general(pages, info, filename, kind)
    out["kind"] = kind
    if out["year"] and not 1400 < out["year"] <= date.today().year + 1:
        out["year"] = None
    return out


GENERIC = re.compile(r"^(invoice$|facture$|text$|subtitle$|\d+(\.\d+)*\.? |untitled|sans titre|document\d*|presentation\d*|présentation\d*|title|titre|slide \d+|microsoft \w+|page \d+|scan\w*|"
                     r"table of contents|contents|sommaire|table des mati[eè]res|heading level.*|copyright.*|all rights.*|chapter \d+|chapitre \d+)\b", re.I)


def _general(pages, info, filename, kind) -> dict:
    """Books, courses, slides, invoices... Doubtful details are left out
    rather than guessed, and the file name is used when no title is clear."""
    near = pages[:4]
    text = " ".join(a.text for p in near for a in p.lines)
    seen, stem = set(re.findall(r"\w+", fold(text))), "".join(re.findall(r"\w+", fold(re.sub(r"\.\w+$", "", filename))))
    meta = re.sub(r"\s+", " ", re.sub(r"\\([0-3][0-7]{2})", lambda m: chr(int(m[1], 8)), info.get("Title") or "")).strip()
    if re.match(r"\(?microsoft (word|powerpoint|excel) ?- ?", meta, re.I):        # a printer wrote the name of the file there
        meta = ""
    meta = re.sub(r"^(microsoft (word|powerpoint|excel) ?- ?)|\.(docx?|pptx?|odt|odp|tex|indd|xlsx?|pdf)$", "", meta, flags=re.I)
    title = ""
    if 3 < len(meta) < 240 and not GENERIC.match(meta) and sum(c.isalpha() for c in meta) > .5 * len(meta) and "/" not in meta:
        tk = re.findall(r"\w+", fold(meta))
        if tk and (sum(t in seen for t in tk) / len(tk) >= .75 or " " in meta and len(tk) > 2):
            title = meta
    if not title and is_rtl(" ".join(a.text for a in pages[0].lines)):
        title = arabic_title(pages[0].lines)
    if not title and kind != "Administrative":
        size = statistics.median([a.size for p in near for a in p.lines] or [10])
        best = (0, "")
        for p in near:
            for b in p.blocks:
                t = re.sub(r"\s+", " ", b.text).strip(" .:-–")
                letters = sum(c.isalpha() for c in t)
                if not 4 <= len(t) <= 160 or letters < .6 * len(t.replace(" ", "")) or GENERIC.match(t) or re.search(r"@|https?:|www\.|\btrial version\b", t, re.I) \
                        or b.top > .75 * p.height or len(b.lines) > 4 or b.kind == "caption" or b.size < 1.2 * size and not (b.bold and p.number == 1 and b.top < .3 * p.height):
                    continue
                flat = "".join(re.findall(r"\w+", fold(t)))
                v = b.size / size - .35 * (p.number - 1) - .5 * b.top / p.height + (1.5 if len(flat) > 4 and (flat in stem or stem in flat and len(stem) > 5) else 0)
                if v > best[0]:
                    best = (v, t)
        title = best[1]
    author = re.sub(r"\s+", " ", info.get("Author") or "").strip()
    names = []
    if author and not re.search(r"\b(user|admin|utilisateur|owner|unknown|anonymous|windows|office|author|root|pc|hp|dell|acer|lenovo)\b|[@\\/]|\d{3}", author, re.I) and len(author) < 200:
        names = [n.strip() for n in re.split(r"[,;&]| and | et ", author) if len(n.strip()) > 2 and re.search(r"[^\W\d_]{2}", n)]
        if kind != "Administrative":
            names = [n for n in names if " " in n or len(names) > 1 or n[:1].isupper() and not n.isupper()]
    if not names:                               # "by Jane Doe", "Enseignant : Jane Doe"
        m = re.search(r"(?:^|\s)(?:by|par|auteurs?|authors?|prof(?:esseur)?\.?|enseignante?s?|written by)\s*:?\s+((?:[A-ZÀ-Ý][\w'’.\-]+[ \t]*){2,4})", "\n".join(a.text for p in near for a in p.lines)[:2500]) if kind != "Administrative" else None
        if m and not AFFIL.search(m[1]):
            names = [m[1].strip()]
    year = None
    m = re.search(r"(?:©|\(c\)|copyright|edition|édition|version|date)\D{0,40}((?:19|20)\d\d)", text, re.I)
    if m:
        year = int(m[1])
    else:
        ys = [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-4]\d)\b", " ".join(a.text for a in pages[0].lines)[:2500])]
        ys = [y for y in ys if y <= date.today().year]
        made = re.search(r"(19|20)\d\d", info.get("CreationDate") or "")
        year = max(ys) if ys else int(made[0]) if made else None
    abstract, block = _abstract(pages) if kind == "Research paper" else ("", None)
    if not abstract:
        for p in pages[:6]:
            for b in p.blocks:
                if (kind != "Administrative" or is_rtl(b.text)) and b.kind == "body" and len(b.text) > 180 and "...." not in b.text and ". . ." not in b.text \
                        and len(re.findall(r"\b\d+\.\d+\b", b.text)) < 3 and not re.search(r"copyright|all rights reserved|©|tous droits", b.text, re.I):
                    abstract = b.text[:900]
                    break
            if abstract:
                break
    return {"title": title or _from_filename(filename), "title_source": "document" if title else "file name", "authors": names[:20],
            "abstract": abstract, "keywords": [k.strip() for k in re.split(r"[,;]", info.get("Keywords") or "") if 2 < len(k.strip()) < 40][:10],
            "arxiv": "", "doi": "", "year": year}


def _paper(pages, info, filename) -> dict:
    first = pages[0]
    top_text = " ".join(a.text for a in first.lines)
    title, tblock = _title(first, info, top_text)
    abstract, ablock = _abstract(pages)
    out = {
        "title": title or _from_filename(filename),
        "title_source": "document" if title else "file name",
        "authors": _authors(first, tblock, ablock),
        "abstract": abstract,
        "keywords": _keywords(pages),
        "arxiv": _arxiv(first, filename),
        "doi": _doi(top_text),
    }
    out["year"] = _year(out, first, info, top_text)
    return out


def _from_filename(name):
    stem = re.sub(r"\.(pdf|jpe?g|png|tiff?|bmp|webp)$", "", name, flags=re.I)
    t = re.sub(r"[_\s]+", " ", stem if " " in stem or "_" in stem else re.sub(r"(?<=[^\W\d])-(?=[^\W\d])", " ", stem)).strip()
    return t[:1].upper() + t[1:] if t else name


def _good_title(t: str) -> bool:
    t = t.strip()
    letters = sum(c.isalpha() for c in t)
    return 8 <= len(t) <= 320 and letters > 0.55 * len(t) and " " in t and not re.search(
        r"\.(docx?|tex|pdf|dvi|indd|pptx?)\b|^(microsoft word|untitled|paper|article|manuscript|document)\b", t, re.I)


def _title(pg: Page, info: dict, top_text: str):
    cands = []
    for b in pg.blocks:
        t = b.text
        if b.top > 0.55 * pg.height or not _good_title(t) or b.kind == "caption" or KNOWN.match(t):
            continue
        if re.match(r"(arxiv|proceedings|journal|vol\.|doi|https?:|published)", t, re.I):
            continue
        cands.append((round(b.size, 0), -b.top, b))
    block = max(cands, key=lambda c: c[:2])[2] if cands else None
    seen = set(tokens(top_text))
    meta = (info.get("Title") or "").strip()
    if _good_title(meta):
        tk = tokens(meta)
        hit = sum(t in seen for t in tk) / max(len(tk), 1)
        if hit > 0.8 or not block:
            for b in pg.blocks:
                if b.top < 0.55 * pg.height and len(set(tokens(b.text)) & set(tk)) > 0.5 * len(set(tk)):
                    return meta, b
            return meta, block
    if not block:
        return "", None
    lines = list(block.lines)
    for b in sorted(pg.blocks, key=lambda b: b.top):     # a title set with wide line spacing
        last = lines[-1]
        if b is not block and (abs(b.size - block.size) < 0.05 * block.size or b.text.isupper() and block.text.isupper() and b.size > 0.7 * block.size) and 0 <= b.top - last.bottom < 1.3 * block.size \
                and min(b.x1, last.x1) - max(b.x0, last.x0) > 0.5 * min(b.x1 - b.x0, last.x1 - last.x0) and b.size > 11.5 and b.kind != "caption" and not KNOWN.match(b.text):
            lines += b.lines
    block.lines = lines
    block.refresh()
    text = join_lines(" ".join(re.sub(r"(?<=\w)[*†‡∗⋆]+$", "", w.text) for w in a.words if w.size > 0.6 * a.size) for a in block.lines)
    return re.sub(r"\s+([,:;.])", r"\1", text), block


def _authors(pg: Page, tblock, ablock) -> list[str]:
    if not tblock:
        return []
    top = tblock.bottom
    bottom = ablock.top if ablock is not None and ablock.top > top else min(pg.height * 0.6, top + 170)
    names, seen = [], set()
    # Left to right, line by line; affiliations and e-mails are filtered out.
    for a in sorted(pg.lines, key=lambda a: (round(a.top / 4), a.x0)):
        if not (top - 1 <= a.top and a.bottom <= bottom + 1) or a.size > 0.95 * tblock.size and len(tblock.lines) < 3 and a.size > 15:
            continue
        if "@" in a.text or re.search(r"https?:|www\.|doi", a.text, re.I):
            continue
        # A superscript mark after a word ends a name.
        plain = " ".join((w.plain + ("," if w.plain != w.text else "")) if w.size >= 0.8 * a.size else "," for w in a.words)
        plain = re.sub(r"[\d*†‡§¶∗⋆♢♣♠♥⁎#^{}\[\]?¨´]+", " ", plain)
        plain = re.sub(r"\([^)]*\)", " ", plain)
        for part in re.split(r"[,;•·|]| and | et |&", plain):
            words = part.split()
            for name in _split_names(words):
                key = fold(name)
                if key not in seen:
                    seen.add(key)
                    names.append(name)
    return names[:60]


def _split_names(words: list[str]) -> list[str]:
    text = " ".join(words)
    if not 2 <= len(words) or AFFIL.search(text):
        return []
    if not all(re.match(r"^[A-ZÀ-ÖØ-ÝĀ-Ž][\w'’.\-À-ž]*$", w) or w.lower() in PARTICLES for w in words):
        return []
    if any(len(w) > 3 and w.isupper() for w in words) and not all(w.isupper() or len(w) < 3 for w in words[-1:]):
        return []
    if len(words) <= 4:
        return [text] if any(len(w.strip(".")) > 1 for w in words) else []
    # Several names on one line without commas: pair them, keeping initials.
    out, cur = [], []
    for w in words:
        cur.append(w)
        full = [c for c in cur if len(c.strip(".")) > 1 and c.lower() not in PARTICLES]
        if len(full) >= 2:
            out.append(" ".join(cur))
            cur = []
    if cur and out:
        out[-1] += " " + " ".join(cur)
    return out


def _abstract(pages):
    for pg in pages[:3]:
        bl = pg.blocks
        for i, b in enumerate(bl):
            m = re.match(r"^\s*(abstract|résumé|resume|summary|a\s?b\s?s\s?t\s?r\s?a\s?c\s?t)\b\s*[:.\-–—]*\s*", b.text, re.I)
            if not m or (b.kind != "heading" and len(b.text) < 40 and len(b.text) > 14) or \
                    (m[1].lower() == "summary" and b.kind != "heading"):
                continue
            inline = b.text[m.end():].strip()
            parts = [inline] if inline else []
            anchor, c0, last = b, b.size, b
            for c in bl[i + 1:]:
                t = c.text
                if c.kind in ("heading", "caption") or re.match(
                        r"^(keywords?|key words|index terms|mots[- ]cl[ée]s|ccs concepts|1\.?\s+introduction|introduction)\b", t, re.I):
                    if parts:
                        break
                    if c.kind == "caption" or len(t) < 60:
                        continue
                if len(" ".join(parts)) > 3500:
                    break
                same = not pg.gutter or c.lines[0].col == b.lines[0].col or c.lines[0].col == 0 or not parts
                if parts and c.size < 0.93 * c0:
                    continue
                if c.x1 < b.x0 and not pg.gutter:          # notes in the margin
                    continue
                if not same or (len(t) < 40 and c.kind != "body" and not parts):
                    continue
                if c.size < (0.55 if b.kind == "heading" else 0.75) * b.size or (parts and c.kind == "text" and c.top > 0.8 * pg.height):
                    continue
                if not parts:
                    c0 = c.size
                parts.append(t)
                last = c
            # The paragraph can go on at the top of the next page.
            if parts and last.bottom > 0.78 * pg.height and parts[-1][-1:].isalnum() and pg.number < len(pages):
                nxt = next((c for c in pages[pg.number].blocks if c.kind == "body"), None)
                if nxt is not None and nxt.text[:1].islower():
                    parts.append(nxt.text)
            text = join_lines(parts)
            if len(text) > 120:
                return text[:4000], anchor
    # No heading: some papers open with a long unlabelled paragraph.
    for b in pages[0].blocks:
        if b.kind == "body" and len(b.text) > 400 and b.top < 0.6 * pages[0].height and b.size > 0.93 * pages[0].base \
                and b.size < 1.15 * pages[0].base and len(AFFIL.findall(b.text)) < len(b.text) / 40:
            return b.text, b
    return "", None


def _keywords(pages) -> list[str]:
    for pg in pages[:2]:
        for i, b in enumerate(pg.blocks):
            m = re.match(r"^\s*(keywords?|key\s?words(?: and phrases)?|index terms|mots[- ]cl[ée]s)\b\s*[:.\-–—]*\s*", b.text, re.I)
            if not m:
                continue
            rest = b.text[m.end():].strip()
            if len(rest) < 5 and i + 1 < len(pg.blocks):
                rest = pg.blocks[i + 1].text
            ks = [k.strip(" .") for k in re.split(r"[;,•·|]| - | – ", rest[:500])]
            ks = [k for k in ks if 2 < len(k) < 60 and len(k.split()) <= 6]
            if ks:
                return ks[:12]
    return []


def _arxiv(pg, filename):
    m = ARXIV.search(pg.side_text) or ARXIV_FILE.search(filename) or ARXIV.search(" ".join(a.text for a in pg.lines[:8]))
    return m[1] if m else ""


def _doi(text):
    m = DOI.search(text)
    return m[0].lower() if m else ""


def _year(meta, pg, info, text):
    if meta["arxiv"]:
        return 2000 + int(meta["arxiv"][:2])
    edge = " ".join(a.text for a in pg.lines if a.top < 0.12 * pg.height or a.top > 0.85 * pg.height or a.x1 < 0.27 * pg.width)
    for src in (edge, text[:1500]):
        ys = [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-4]\d)\b", src)]
        if ys:
            return max(ys)
    m = re.search(r"(19|20)\d\d", info.get("CreationDate") or "")
    return int(m[0]) if m else None


# ------------------------------------------------------------- keywords

STOP = set("""a an the of in on at to for from by with without and or but nor so as is are was were be been being this that these
those it its we our us they their he she his her you your i which who whom whose what when where why how than then there here
not no can could may might must shall should will would do does did done has have had having into over under between among
during through across per via such same other another each every any all both few more most many much some several one two three
also only very however thus therefore while whereas if else because since about above below up down out off again further once
achieves achieve leads outperforms demonstrates demonstrate enables provides provide improves reaches novel existing prior unified
et al fig figure table section eq equation using used use based show shows shown propose proposed present presents paper work
approach method methods model models results result different new well high low large small first second following including
respectively given see e.g i.e etc le la les un une des du de et ou en dans sur pour par avec sans est sont été ce cette ces
qui que dont où nous notre nos leur leurs il elle ils elles aux au plus moins comme ainsi entre chaque figure tableau page
arxiv preprint conference proceedings international pages vol doi https http www com org github their these data set sets
""".split())


def ngram_counts(text: str) -> dict:
    counts: dict = {}
    for chunk in re.split(r"[^\w\s\-/']|\d+", text.lower()):
        w = [t.strip("-/'") for t in chunk.split()]
        w = [t for t in w if t]
        for n in (1, 2, 3):
            for i in range(len(w) - n + 1):
                g = w[i:i + n]
                if any(t in STOP for t in g) or min(len(t) for t in g) < 3 or (n == 1 and len(g[0]) < 5):
                    continue
                k = " ".join(g)
                counts[k] = counts.get(k, 0) + 1
    return counts


def suggest_keywords(title, abstract, counts, doc_freq, n_docs, limit=6) -> list[str]:
    import math
    head = set(ngram_counts(f"{title}. {abstract}"))
    scored = []
    for k, c in counts.items():
        if c < 3 or k not in head:
            continue
        n = len(k.split())
        idf = math.log((n_docs + 1) / (doc_freq.get(k, 0) + 0.5)) + 0.6
        scored.append((math.log(1 + c) * (1, 1.9, 2.2)[n - 1] * idf * (1.4 if k in fold(title) else 1), k))
    out: list[str] = []
    for _, k in sorted(scored, reverse=True):
        stem = k.rstrip("s")
        if any(stem in o or o.rstrip("s") in k or set(k.split()) & set(o.split()) and len(k.split()) > 1 and len(o.split()) > 1
               for o in out):
            continue
        out.append(k)
        if len(out) == limit:
            break
    return out
