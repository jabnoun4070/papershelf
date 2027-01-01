"""The last look at a title: no blank of a template, no lone “Abstract”, no title that belongs to another file."""
from __future__ import annotations

import re
from pathlib import Path

RIGHT = 3               # raised when these rules change: every document gets one more look, without being read again
BLANK = re.compile(r"^\W*\[.{3,80}\]\W*$|\binsert (?:here|your|the title)\b|\b(?:title of (?:your|the) (?:paper|article|manuscript)|(?:type|enter|your) (?:the |your )?(?:paper |document )?title(?: here)?|(?:paper|manuscript) title (?:here|\()|click (?:here )?to (?:add|enter)|lorem ipsum|titre (?:du document|de votre \w+)|saisir (?:le|un) titre|cliquez (?:ici )?pour|intitule du (?:poste|cours|projet)|your name|votre nom|template|modele de document)\b")
ALONE = re.compile(r"\W*(?:abstract|resume|summary|introduction(?: generale)?|general introduction|contents|table of contents|table des matieres|sommaire|dedicaces?|dedications?|remerciements?|acknowledge?ments?|preface|foreword|avant propos|list of (?:figures|tables)|liste des (?:figures|tableaux)|references|bibliograph\w+|annexes?|appendix|page \d+|slide \d+|ملخص|الفهرس|اهداء|شكر وتقدير|مقدمه)\W*")
WORKS = re.compile(r"\W*(?:these|thesis|(?:ph\.? ?d|doctoral|master'?s?) (?:thesis|dissertation)|these de doctorat|thesis report|rapport de these|memoire(?: de (?:master|mastere|fin d.etudes|recherche))?|dissertation|rapport(?: de (?:stage|projet|pfe|fin d.etudes))?|projet de fin d.etudes|final report|internship report|اطروحه(?: دكتوراه)?|رساله (?:ماجستير|دكتوراه)|مذكره)(?: \w+){0,2}\W*")
EXAM = re.compile(r"\W*(?:corrige\w*\W+(?:de l.)?)?(?:examen|epreuve|devoir|ds|test|controle|partiel|rattrapage|exam|midterm|final exam|امتحان|اختبار|فرض)\b(?:\W|\b(?:du|de|des|la|le|et|ds|premier|deuxieme|second|1er|2eme|semestre|semester|session|principale|controle|rattrapage|surveille|synthese|final|finale|ecrit|tp|first|s ?[1-6]|n|\d{1,2})\b)*")
LABEL = re.compile(r"\b(filiere|niveau|classe|class|level|section|groupe|matiere|module|subject|course|duree|duration|date|enseignant\w*(?:\(e\))?|professeur|teacher|nombre de pages|annee universitaire|session|documents|calculatrice|bareme|coefficient)\s*:\s*")
BY = re.compile(r"@|\b(?:dept|department|departement|universit\w+|institut\w*|laborator\w+|laboratoire|faculty|faculte)\b")


MADE = re.compile(r"\b(?:un ?-?named|unknown|inconnu|user|utilisateur|admin\w*|microsoft|windows|adobe|atypon|elsevier|springer|latex|hp|acer|asus|dell|lenovo|toshiba|msi|pc|client|owner)\b")


def _flat(s: str) -> str:
    from .people import _flat as f
    return f(s)


def _words(s: str) -> set:
    return {w for w in re.findall(r"[^\W\d_]{3,}", _flat(s))}


def _bad(t: str) -> bool:
    f = _flat(t)
    return bool(BLANK.search(f) or re.search(r"^\W*\[.{3,80}\]\W*$", t) or ALONE.fullmatch(f))


def _calm(t: str) -> str:
    """EXAMEN DU PREMIER SEMESTRE, as a sentence."""
    return t[:1] + t[1:].lower() if t.isupper() else t


def _labels(lines: list) -> dict:
    """Matière : Programmation C++, Niveau : MP1_GL: what the head of an exam says about itself."""
    got = {}
    for l in lines[:24]:
        f = _flat(l)
        if len(f) != len(l):
            f = l.lower()
        m = list(LABEL.finditer(f))
        for a, b in zip(m, [*m[1:], None]):
            v = l[a.end():b.start() if b else len(l)].strip(" ,;:|–-…._")
            if 1 < len(v) < 60:
                got.setdefault(a[1], v)
    return got


def _cut(t: str) -> str:
    """A title that ran on into the names and addresses under it."""
    if len(t) < 130 or not BY.search(_flat(t)):
        return t
    w, n = t.split(), 0
    while n < len(w) and not re.search(r"[a-zà-ÿ]", w[n]):
        n += 1
    if n > 3:                                   # A TITLE IN CAPITALS, then names
        return " ".join(w[:n]).strip(" ,;:")
    m = re.search(r"\s(?:[A-ZÀ-Þ][\w'’.-]+ ){1,3}[A-ZÀ-Þ][\w'’-]*[a-zà-ÿ][\d*†‡∗]", t)
    return t[:m.start()].strip(" ,;:") if m and m.start() > 20 else t


def _printed(pdf) -> set:
    """The words that the first pages really show, titles included."""
    import pypdfium2 as pdfium
    try:
        with pdfium.PdfDocument(str(pdf)) as d:
            return _words(" ".join(d[i].get_textpage().get_text_range() for i in range(min(3, len(d)))))
    except Exception:
        return set()


def _text(pdf) -> str:
    import pypdfium2 as pdfium
    try:
        with pdfium.PdfDocument(str(pdf)) as d:
            return d[0].get_textpage().get_text_range()[:6000]
    except Exception:
        return ""


def _head(pdf) -> list:
    """The lines of the first page, each cell of a table alone."""
    import pypdfium2 as pdfium

    from . import people
    try:
        with pdfium.PdfDocument(str(pdf)) as d:
            return [r[4] for r in people._printed(d[0])[:40]]
    except Exception:
        return []


def _cover(pdf) -> dict:
    """What the first page of a thesis says about itself."""
    import pypdfium2 as pdfium

    from . import people
    try:
        with pdfium.PdfDocument(str(pdf)) as d:
            rows = people._printed(d[0])
        got = people.understand(rows if len(rows) < 90 else rows[:40])
    except Exception:
        return {}
    who = next((r["name"] for r in got["rows"] if r["role"] == "author"), "")
    return {"title": re.sub(r"(?<=\w)[*†‡]", "", got.get("title") or ""), "who": who}


RANKS = re.compile(r"\b(?:member|fellow|student member|senior|ieee|acm|editor|corresponding|author|department|university|avenue|ave|street|road|jalan|inc|ltd|gmbh|research|laborator\w+|institute|school|college|campus)\b")
WHERE = r"(?:USA|U\.S\.A|UK|U\.K|China|Russia|Japan|Korea|India|France|Germany|Italy|Spain|Canada|Australia|Switzerland|Malaysia|Singapore|Netherlands|Belgium|Portugal|Brazil|Mexico|Turkey|Iran|Tunisia|Tunisie|Algeria|Algérie|Morocco|Maroc|Egypt|Poland|Austria|Greece|Sweden|Norway|Denmark|Finland|Ireland|Scotland|England|Taiwan|Vietnam|Thailand|Pakistan|Saudi Arabia|[A-Z]{2}[ ,]+\d{4,})"


def writers(l: list, text: str) -> list:
    """The authors of a paper, without the cities, streets and grades that stand among their names."""
    page = [" ".join(x.split()) for x in re.split(r"[\r\n]+", text) if x.strip()][:60]
    whole, out = " ".join(page), []
    names = [" ".join(re.sub(r"[^\w\s.'’-]|[ÆæØ](?= |$)|\d", " ", a).split()).strip(" .-") + ("." if re.search(r"\b[A-Z]\.\W*$", a) else "") for a in l]
    here = lambda a: next((x for x in page if a in x), "")
    found = sum(bool(here(a)) for a in names)
    for a in names:
        w = a.split()
        if len(w) < 2 or RANKS.search(_flat(a)) or a in out or any(b != a and b.startswith(a) for b in names):
            continue
        line = here(a)
        if not line and found > .5 * len(names) and (page and not all(x in whole for x in w) or any(x.isupper() and len(x) < 4 and "." not in x for x in w)):
            continue                            # “Glasgow G XJ” is what a postcode leaves
        if line and (re.search(rf"{re.escape(a)}\W+{WHERE}\b", whole) or re.search(rf"(?:^|\D)\d{{2,}} {re.escape(a)}", line) or re.search(r"\b(?:universit\w+|institute|laborator\w+|academy|inc|gmbh|technolog\w+)\b.*" + re.escape(_flat(a)), _flat(line))):
            continue
        out.append(a)
    return out


def _letters(pdf) -> bool:
    """A long file that is one letter for many people."""
    import pypdfium2 as pdfium

    from .kinds import CALL, alike
    from .metadata import fold
    try:
        with pdfium.PdfDocument(str(pdf)) as d:
            pages = [d[i].get_textpage().get_text_range() for i in range(min(40, len(d)))]
    except Exception:
        return False
    return alike(pages) and bool(CALL.search(fold(" ".join(pages[:3]))))


def right(meta: dict, passages: list, name: str, pdf=None) -> dict:
    """What has to change in the title, the authors, the kind and the excerpt. Nothing is guessed: it is printed on the page, or it is the name of the file."""
    from . import people
    from .editions import clean_name
    from .library import RTL
    if meta.get("private") or meta.get("bound") or not meta.get("title") or meta.get("kind") in ("Data", "Code", "Archive", "Diagram", "Magic book", "Private", "Web page"):
        return {}
    t, file, out = meta["title"], clean_name(name), {}
    lines = [" ".join(str(x[4]).split()) for p in passages[:14] if p["p"] == 1 for x in p["l"]]
    many, paper = len(meta.get("pages") or []), meta.get("what") == "PDF" and not meta.get("scanned")
    seen = _printed(pdf) if pdf and paper else set()
    if meta["kind"] == "Book" and pdf and paper and _letters(pdf):      # read before 2.27 knew it
        out.update(kind="Administrative", subject="Economics, law and administration", subject_sure=.9)
    ff = re.sub(r"[_\W]+", " ", _flat(Path(name).stem))
    if re.search(r"\b(?:cv|curriculum|resume)\b", ff) and many <= 14 and meta["kind"] in ("Course", "Document", "Slides", "Exercises and exams", "Research paper", "Administrative") and "picture" not in str(meta.get("what")):
        if meta["kind"] != "Administrative":
            out.update(kind="Administrative", subject="Economics, law and administration", subject_sure=.9)
        if _bad(t) or not re.search(r"\bcv\b|curriculum|resume|السيره", _flat(t)):
            out["title"] = file if not (g := people.person(t)) else f"CV: {g[0]}"
    elif (long := _cut(t)) != t:
        out["title"] = long
        if meta["kind"] == "Research paper" and not meta.get("authors"):      # the names stood in the title
            rest = re.split(r"(?i)\s?\d?\s?\b(?:dept|department|universit\w+|institut\w*|laborator\w+|faculty)\b", t[len(long):])[0]
            l = [x.strip(" .*†") for x in re.split(r"[,;\d]+|\band\b|\bet\b", rest)]
            out["authors"] = [x for x in l if 1 < len(x.split()) < 5 and all(w[:1].isupper() or w in ("de", "van", "von", "ben", "el") for w in x.split())][:20]
    else:
        tw = _words(t)
        lent = paper and meta.get("title_source") == "document" and len(tw) > 2 and len(seen) > 30 and not RTL.search(t) and len(tw & seen) < .5 * len(tw) and not tw & _words(file)      # the title of the template, still in the properties of the file
        dull = bool(WORKS.fullmatch(_flat(t))) or many > 30 and bool(people.person(t))
        if _bad(t) or lent or dull:
            c = _cover(pdf) if pdf and paper and many > 14 else {}      # only a thesis or a report has a cover
            best = c.get("title", "")
            if len(best) < 9 or _bad(best) or len(_words(best)) < 2:
                best = "" if dull and not (_bad(t) or lent) or not re.search(r"[^\W\d_]{3}", file) or re.search(r"[\da-f-]{20,}", file) and not _bad(t) else file
            if best:
                out["title"] = _calm(best) if len(best) > 40 else best
            if c.get("who"):
                out["authors"] = [c["who"]]
    if not out.get("title") and paper and many > 14 and pdf and len(t) > 11 and (best := _cover(pdf).get("title", "")) and len(best) > len(t) + 6 and _flat(best).startswith(_flat(t)):
        out["title"] = best                     # only its first line was taken
    model = re.compile(r"\b(?:modele|template|canevas|gabarit)\b")
    if meta["kind"] == "Exercises and exams" and (EXAM.fullmatch(_flat(t)) or model.search(_flat(t)) and not model.search(ff)):
        head = _head(pdf) or lines
        if not EXAM.fullmatch(_flat(t)):        # made from a model, which left its own title in the properties
            t = next((l for l in head[:8] if len(l) > 7 and EXAM.fullmatch(_flat(l))), t)
            if t != meta["title"]:
                out["title"] = _calm(t)
        k = _labels(head)
        what, level = next((k[x] for x in ("matiere", "module", "subject", "course") if k.get(x)), ""), next((k[x] for x in ("niveau", "classe", "class", "level") if k.get(x)), "")
        if what and _flat(what) not in _flat(t):
            out["title"] = f"{_calm(t)}{' : ' if re.search(r'semestre|epreuve|devoir|examen|controle', _flat(t)) else ': '}{what}" + (f" ({level})" if level and len(level) < 24 else "")
        n = re.search(r"\b(proposition|sujet|version|variante|copie) (\d{1,2}|[a-c])$", ff)
        if n and out.get("title"):
            out["title"] += f", {n[1]} {n[2]}"
    if paper and len(a := meta.get("authors") or []) == 1 and "authors" not in out and len(seen) > 30 and not _words(a[0]) & (seen | _words(file)) and (len(a[0].split()) == 1 or MADE.search(_flat(a[0]))):      # the owner of the template, or “SmartOne”
        c = _cover(pdf) if pdf and many > 30 else {}
        out["authors"] = [c["who"]] if c.get("who") else []
    if paper and meta["kind"] == "Research paper" and pdf:
        first = _text(pdf)
        if m := re.search(r"To cite this article:\s*(?P<by>[^()]{4,300}?)\s*\((?P<y>\d{4})\)\s*(?P<t>.{8,250}?),\s*(?P<j>[^,]{4,90}),\s*\d+[:(,]", " ".join(first.split())):      # a publisher's own sheet in front says it all
            out.update(title=m["t"], year=int(m["y"]))
        if a := out.get("authors", meta.get("authors") or []):
            out["authors"] = writers(a, first)
    if paper and many > 14 and len(l := [x for x in meta.get("sections") or [] if x.get("p") == 1]) > 3 and len(l) < len(meta["sections"]):
        out["sections"] = [x for x in meta["sections"] if x.get("p") != 1]      # the lines of a cover are no chapters
    if "picture" in str(meta.get("what", "")).lower() or meta.get("scanned"):
        ab = meta.get("abstract") or ""
        w = re.findall(r"\S+", ab[:300])
        if len(w) > 7 and sum(len(re.sub(r"[\W\d_]", "", x)) > 2 for x in w) < .45 * len(w) and "Words in it" not in ab:
            out["abstract"] = ""                # signs and single letters are no excerpt
        if (m := re.match(r"(Picture|Screenshot): (.+)", t)) and len(w := re.findall(r"\w+", m[2])) > 5 and sum(len(x) > 3 for x in w) < .5 * len(w):
            out["title"] = file                 # handwriting, badly read
    return {k: v for k, v in out.items() if v != meta.get(k)}
