"""Lists of a class and tables of who teaches what: a register of students with their marks, and the load of a semester, also as a picture of a sheet.

Tables that the library has cut out are read here by the words over their columns. Nothing is guessed: without a column for names there is no list.
"""
from __future__ import annotations

import itertools
import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from . import contacts as C
from .contacts import _flat, _key

LAST, FIRST = re.compile(r"^(?:nom|nom de famille|last name|surname|family name|اللقب)$"), re.compile(r"^(?:prenoms?|first name|given name|الاسم)$")
WHOLE = re.compile(r"^(?:nom(?: et|,)? ?(?:&|et )?prenoms?|prenoms? et noms?|etudiante?s?|eleves?|students?(?: name)?|full name|name|الاسم واللقب|اسم الطالب|الطالب)$")
SIGNS = re.compile(r"\b(?:identif\w*|n ?[o°]? ?ins\w*|inscription|matricule|cin|presence|examen|ds|tp|td|moyenne|note|engagement|finale|absence|emargement|mark|grade|signature)\b|رقم|العدد")
GROUP = re.compile(r"^(?:groupes?|classes?|class|group|section|القسم|الفوج|المجموعه)\s*:\s*(.{2,40})$")
NOTE = re.compile(r"^\d{1,2}(?:[.,]\d{1,2})?$")
TEACH = re.compile(r"^(?:enseignant\w*|professeurs?|teacher|lecturer|intervenant|الاستاذ|المدرس)\b")
WHAT = re.compile(r"^(?:module|matiere|cours|subject|course|intitule|المادة|الماده)\b")
LEVEL = re.compile(r"^(?:nivea\w?|classe?|filiere|level|class|القسم)\b")
LOADED = ("Picture", "Data", "Administrative", "Document", "Slides", "Exercises and exams", "Unknown")
_MEMO: dict = {}


def _nice(t: str) -> str:
    return " ".join(w.capitalize() if len(w) > 1 and (w.isupper() or w.islower()) else w for w in t.split())


def _title(t: str) -> str:
    """INST SUPERIEUR D'INFORMATIQUE ET MATHEMATIQUES as a name in small letters."""
    if sum(c.isupper() for c in t) < .5 * sum(c.isalpha() for c in t):
        return t
    t = " ".join(w if w in ("et", "de", "des", "du", "la", "le", "les", "of", "and", "the") else re.sub(r"^([dl]['’])?(\w)", lambda m: (m[1] or "") + m[2].upper(), w) for w in t.lower().split())
    return t[:1].upper() + t[1:]


def _page_lines(out, p: dict, n: int) -> list[str]:
    """The lines of a page as they are read across it: “Groupe” and “: CPI2 TD1” stand on one."""
    from .library import paper_file, read_json
    from .people import _printed
    rows, f = [], paper_file(Path(out), p["id"])
    if f:
        import pypdfium2 as pdfium
        try:
            with pdfium.PdfDocument(str(f)) as d:
                rows = _printed(d[n - 1]) if n <= len(d) else []
        except pdfium.PdfiumError:
            rows = []
    rows = rows or [l for t in read_json(Path(out) / "papers" / p["id"] / "text.json", []) if t["p"] == n for l in t["l"]]
    got: list = []
    for r in sorted(rows, key=lambda r: (r[1], r[0])):
        if got and abs(got[-1][0] - r[1]) < 4:
            got[-1][1].append(r)
        else:
            got.append([r[1], [r]])
    return [" ".join(x[4] for x in sorted(l, key=lambda r: r[0])) for _, l in got]


def _house(lines: list[str]) -> str:
    """The institute in the head, whose name can run over two lines."""
    l = [re.sub(r"^inst\.? ", "Institut ", x, flags=re.I) for x in lines[:12]]
    both = [f"{a} {b}" for a, b in itertools.pairwise(l) if C.ORG.search(_flat(a)) and re.match(r"(?:et|de|des|d'|du|and|of)\b", _flat(b))]
    return C.place([_title(k["org"]) for x in both + l if (k := C._cut(x)).get("org") and not k.get("post") and not re.search(r"\bdiplome|cycle\b", _flat(x))])


def of(out, p: dict) -> list[dict]:
    """The students of a list: [{name, post (the class), org, p, marks}]."""
    if p.get("private") or not p.get("items"):
        return []
    key = (p["id"], p.get("changed"), len(p["items"]))
    if key in _MEMO:
        return _MEMO[key]
    got: list = []
    for t in p["items"]:
        rows = t.get("rows") if t.get("kind") == "table" else None
        if not rows or len(rows) < 4:
            continue
        head = [_flat(str(c)) for c in rows[0]]
        a, b, w = (next((n for n, c in enumerate(head) if r.search(c)), None) for r in (LAST, FIRST, WHOLE))
        if (a is None or b is None) and w is None or sum(bool(SIGNS.search(c)) for c in head) < 1:
            continue
        lines = _page_lines(out, p, t["page"])
        group = next((m[1].strip() for x in lines if (m := GROUP.match(_flat(x)))), "")
        real = next((x.split(":", 1)[1].strip() for x in lines if GROUP.match(_flat(x)) and ":" in x), group)
        title = p.get("title") or ""
        label = real or next(iter(re.findall(r"\b[A-Z]{1,5}\d?(?:_[A-Z]+)?(?: (?:TD|G|GR) ?\d)?\b(?=.*\d)", title)), "")
        if not C.STUDY.search(_flat(label)):
            label = f"Étudiant, {label}" if label else "Étudiant"
        house = _house(lines)
        first = b if b is not None else w
        for r in rows[1:]:
            c = [" ".join(str(x).split()) for x in r] + [""] * len(head)
            name = f"{c[b]} {c[a]}" if a is not None and b is not None else c[w]
            if len(name.split()) < 2 or re.search(r"\d|total|moyenne", _flat(name)) or not C.named(_nice(name)):
                continue
            marks = {str(rows[0][n]).strip(): c[n] for n in range(first + 1, len(head)) if head[n] and NOTE.match(c[n]) and float(c[n].replace(",", ".")) <= 20 and not re.search(r"ordre|identif|ins\b", head[n])}
            got.append({"name": _nice(name), "post": label, "p": t["page"], **({"org": house} if house else {}), **({"marks": marks} if marks else {})})
    if len(got) < 4:
        got = []
    if len(_MEMO) > 200:
        _MEMO.clear()
    _MEMO[key] = got
    return got


# ---------- one student, written by different hands ----------
@lru_cache(100_000)
def close(a: str, b: str) -> float:
    """How much two names are the same, whatever the order and the spelling: Tarnnow Abderrazek and TARNOW ABED RAZEK."""
    if C.alike(a, b) == 2:
        return 1.0
    x, y = (["".join(re.sub(r"(.)\1", r"\1", w)) for w in _flat(n).replace("-", " ").split() if len(w) > 1][:4] for n in (a, b))
    if not x or not y:
        return 0.0
    whole = "".join(sorted(y))
    best = max(SequenceMatcher(None, "".join(q), "".join(r)).ratio() for q in itertools.permutations(x) for r in ((y, y[::-1], y[1:] + y[:1])))
    small, big = sorted((set(x), set(y)), key=len)
    return max(best, .9 if len(small) > 1 and small < big else 0, SequenceMatcher(None, "".join(sorted(x)), whole).ratio())


def find(name: str, rows: list[dict]) -> dict | None:
    """The student of a list who is meant, or nothing when two could be."""
    l = sorted(((close(name, r["name"]), n) for n, r in enumerate(rows)), reverse=True)
    if not l or l[0][0] < .78 or len(l) > 1 and l[1][0] > l[0][0] - .06 and _key(rows[l[0][1]]["name"]) != _key(rows[l[1][1]]["name"]):
        return None
    return rows[l[0][1]]


def lists(out) -> dict:
    """{class: [students]} of the whole library."""
    from . import folk
    got: dict = {}
    for i, p in folk._papers(out).items():
        if p.get("edition_of"):
            continue
        for r in of(out, p):
            l = got.setdefault(r["post"], [])
            old = next((x for x in l if _key(x["name"]) == _key(r["name"])), None)
            if old:
                old["marks"] = {**r.get("marks", {}), **old.get("marks", {})}
            else:
                l.append({**r, "book": i, "marks": dict(r.get("marks", {}))})
    return got


# ---------- who teaches what in a semester ----------
def _cells(out, p: dict) -> list[list[tuple]]:
    """The rows of a table in a picture: [[(x of its middle, text)]]."""
    from . import eyes, people, studio
    if not eyes.ready():
        return []
    im = studio.picture(out, p["id"], 1).convert("RGB")
    seen = people._seen(im)
    if im.width > 1700:                         # small letters of a screenshot: the half of the page that holds the table, once more and larger
        heads = [r for r in seen if TEACH.match(_flat(r[4]))]
        if heads:
            y = int(max(0, min(r[1] for r in heads if r[1] > .05 * im.height or len(heads) == 1) - 12))
            low = im.crop((0, y, im.width, min(im.height, y + int(.45 * im.height))))
            z = 1.6
            part = people._seen(low.resize((int(low.width * z), int(low.height * z))))
            seen = [[r[0] / z, r[1] / z + y, r[2] / z, r[3] / z + y, r[4]] for r in part] or seen
    rows: list = []
    for r in sorted(seen, key=lambda r: r[1] + r[3]):
        m, h = (r[1] + r[3]) / 2, r[3] - r[1]
        if rows and abs(rows[-1][0] - m) < .55 * max(10, h):
            rows[-1][1].append(r)
        else:
            rows.append([m, [r]])
    return [sorted(((x[0] + x[2]) / 2, x[4]) for x in l) for _, l in rows]


def _whole(t: str, words: dict) -> str:
    """“Fondements de l'Intelligence Artifi”: a cell that was too narrow is ended with a word that the library knows."""
    w = re.search(r"([^\W\d_]{4,})$", t)
    if not w or _flat(w[1]) in words:
        return t
    more = [(n, x) for x, n in words.items() if x.startswith(_flat(w[1])) and len(x) > len(w[1])]
    return t[:w.start()] + max(more)[1] if more else t + "…"


def known(out) -> dict:
    """{word: how often} in the titles, the keywords and the subjects of the library."""
    from . import folk
    n: dict = {}
    for p in folk._papers(out).values():
        if not p.get("private"):
            for w in set(re.findall(r"[^\W\d_]{4,}", _flat(" ".join([p.get("title") or "", *(p.get("keywords") or []), (p.get("abstract") or "")[:600]])))):
                n[w] = n.get(w, 0) + 1
    return n


def loads(out, p: dict, words=None) -> list[dict]:
    """[{name, does, term, p}] of a table with a column for teachers and one for subjects."""
    from . import terms
    from .library import read_json
    if p.get("private"):
        return []
    pic = "picture" in (p.get("what") or "").lower()
    text = " ".join(l[4] for t in read_json(Path(out) / "papers" / p["id"] / "text.json", [])[:4] for l in t["l"])
    tables: list = []
    if pic:
        f = _flat(text + " " + (p.get("abstract") or ""))
        if not (re.search(r"enseignant|professeur|teacher|استاذ", f) and re.search(r"module|matiere|subject|charge|مادة|ماده", f)):
            return []
        rows = _cells(out, p)
        at = next((n for n, r in enumerate(rows) if any(TEACH.match(_flat(t)) for _, t in r) and any(WHAT.match(_flat(t)) for _, t in r)), None)
        if at is None:
            return []
        head = rows[at]
        grid = [[t for _, t in head]]
        for r in rows[at + 1:]:
            c = [""] * len(head)
            for x, t in r:
                n = min(range(len(head)), key=lambda k: abs(head[k][0] - x))
                c[n] = (c[n] + " " + t).strip()
            grid.append(c)
        tables = [(1, grid)]
        text = " ".join(t for r in rows for _, t in r) + " " + text
    else:
        tables = [(t["page"], t["rows"]) for t in p.get("items") or [] if t.get("kind") == "table" and t.get("rows")]
    out_: dict = {}
    for page, rows in tables:
        head = [_flat(str(c)) for c in rows[0]]
        a, b, c = (next((n for n, h in enumerate(head) if r.match(h)), None) for r in (TEACH, WHAT, LEVEL))
        if a is None or b is None or any(re.search(r"\b(?:date|jour|heure|horaire|seance|salle)\b", h) for h in head):      # with days it is a timetable, which is read elsewhere
            continue
        for r in rows[1:]:
            r = [" ".join(str(x).split()) for x in r] + [""] * len(head)
            who = C.named(r[a]) if len(r[a].split()) > 1 else None
            if not who or len(r[b]) < 3:
                continue
            what = _whole(r[b], words) if pic and words is not None else r[b]
            level = r[c] if c is not None and re.search(r"\w{2}", r[c]) else ""
            t = what + (f" ({level})" if level else "")
            x = out_.setdefault(who[0], {"name": who[0], "does": [], "p": page})
            if t not in x["does"] and len(x["does"]) < 40:
                x["does"].append(t)
    if not out_:
        return []
    term = terms.of(f"{p.get('title') or ''} {Path(p.get('file') or '').stem}", (), p.get("changed") or 0) or terms.of(text, (), p.get("changed") or 0)
    return [{**x, **({"term": term} if term else {})} for x in out_.values()]
