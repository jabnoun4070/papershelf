"""What ties people together beyond their mails: theses and their juries, papers written together, papers that cite one another, lists of publications, files that somebody sent.

Everything comes from what the library has already read: the covers, the authors, the lists of references, the logos. Nothing is asked of the internet, and nothing here is kept: it is worked out again when the shelves change.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
from functools import lru_cache
from pathlib import Path

from .contacts import AR, _flat, _key, acronym, alike, same_house

BIG_ = re.compile(r"\buniversit|minist|جامعه|وزاره")

# ---------- posts, sorted twice: the family, and the kind inside it ----------
TREE = {"run": ("lead", "general", "head", "office"), "teach": ("prof", "mc", "ma", "assist", "teach", "res"), "study": ("doc", "intern", "student"), "tech": ("tech",), "care": ("health", "law"), "world": ("press", "conf", "trade"), "life": ("craft", "owner", "client"), "none": ("other",)}
HOME = {s: c for c, l in TREE.items() for s in l}
_G = "head lead general office press conf trade health law tech craft owner client".split()
SUB = [         # inside teaching and studies, the first that fits
    ("intern", r"\bstagiaire|\bintern\b|\binternship\b"),
    ("doc", r"\bdoctorante?\b|\bphd (?:student|candidate|researcher)|\bdoctoral (?:student|candidate|researcher)|طالب[هة]? دكتوراه"),
    ("mc", r"\bmaitres? de conf\w*|\bmcf?\b|\bmc[ab]\b|\bassociate prof\w*|\bsenior lecturer|\breader in\b|استاذ محاضر"),
    ("ma", r"\bmaitres? assistante?s?|\bmaitre assist\w*|\bma[ab]?\b|\bassistant prof\w*|\blecturer\b(?<!assistant lecturer)|استاذ مساعد"),
    ("assist", r"\bassistante? (?:contract\w+|technolog\w+|lecturer|universit\w+)|\bcontractuel\w*|\bvacataire|\battachee? d.enseignement|\bater\b|^assistante?$|\bteaching assistant|مساعد متعاقد|متعاقد"),
    ("prof", r"\bprofesseure?s?\b(?! (?:de |d.)?(?:lycee|college|ecole|secondaire|principal))|\bfull prof\w*|\bprofessor\b|\bpr\b|استاذ تعليم عال|استاذ جامعي"),
    ("res", r"\bcherche\w+|\bresearch\w*|\bpost ?-?doc\w*|\bscientist\b|\binvestigator\b|\bfellow\b|باحث"),
    ("teach", r"\benseign\w+|\bteacher\b|\btutor\b|\binstruct\w+|\bprofess\w+|\bformat(?:eur|rice)|استاذ|مدرس|معلم"),
]
SUB = [(k, re.compile(r)) for k, r in SUB]
SHORT = {"mc": "Maître de conférences", "mcf": "Maître de conférences", "mca": "Maître de conférences A", "mcb": "Maître de conférences B", "ma": "Maître assistant", "maa": "Maître assistant A", "mab": "Maître assistant B", "pr": "Professeur", "prof": "Professeur"}


def sub(post: str, unit="", g="") -> str:
    """The kind of a post: a professor is no assistant, and a doctoral student is no student."""
    if g in ("doc", "teach", "student", "other", "") or not g:
        f = _flat(post)
        for k, r in SUB:
            if r.search(f):
                return k
    return {"doc": "doc", "teach": "teach"}.get(g, g if g in HOME else "other")


def pieces(x: dict, rank) -> list:
    """“Professeur, Directeur du département, Coordinateur du mastère” are three posts."""
    post = x["post"]
    l = [p.strip(" .-–") for p in re.split(r"\s*[,;|،]\s*|\s+[/–]\s+|\s+et (?=(?:chef|direct|respons|coordin|enseign|profess))|\s+and (?=(?:head|direct|coordin|profess|lectur))", post) if len(p.strip()) > 1]
    out: list = []
    for p in l:
        g = rank(p)[0]
        k = sub(p, "", g)
        if out and (k == "other" or k == out[-1]["s"] and k not in ("head", "lead")) or out and p[:1].islower():      # “…, de la Coopération” goes on with the post before it
            out[-1]["t"] += ", " + p
        else:
            out.append({"t": p, "s": k})
    return out if len(out) > 1 else [{"t": post, "s": sub(post, x.get("unit", ""), x.get("g", ""))}] if post or x.get("unit") else []


def roles(c: dict, rank) -> list:
    """Everything that somebody is at the same time, each in its family: a lecturer who also runs a department stands in both."""
    out: list = []

    def add(s, t, **more):
        big = lambda o: bool(BIG_.search(_flat(o)))
        old = next((r for r in out if r["s"] == s and (not r.get("org") or not more.get("org") or same_house(r["org"], more["org"]) or s not in ("head", "lead") and big(r["org"]) != big(more["org"])) and (s not in ("head", "lead", "conf") or _flat(r["t"]) == _flat(t))), None)
        if old:
            for k, v in more.items():
                if v and (not old.get(k) or k == "org" and big(old[k]) and not big(v)):
                    old[k] = v
            if len(t) > len(old["t"]) and not more.get("hint"):
                old["t"] = t
        else:
            out.append({"c": HOME[s], "s": s, "t": t, **{k: v for k, v in more.items() if v}})
    now = [x for x in c.get("posts", []) if not x.get("old") and not x.get("ask")]
    for x in now:
        if not x.get("post") and (not x.get("unit") or x.get("g") == "other"):      # only a place, or a service without a word on what they do there
            continue
        l = pieces(x, rank)
        for n, p in enumerate(l):
            add(p["s"], p["t"], o=rank(p["t"])[1], unit=x.get("unit", "") if n == 0 or p["s"] in ("head", "lead", "office") or not any(q["s"] in ("head", "lead", "office") for q in l) else "", org=x.get("org", ""), src=x.get("s", ""))
    late = (c.get("plan") or {}).get("terms") or []
    if c.get("does") and (not late or late[0][0] >= c["plan"]["cur"][0] - 1) and not any(r["c"] == "teach" for r in out):      # an exam plan names them as the teacher of a subject
        add("teach", "", hint="does", src=c["does"][0]["s"])
    if not any(r["c"] in ("teach", "run") for r in out) and (w := next((w for w in c.get("works", []) if w["role"] in ("supervisor", "cosupervisor", "president", "reviewer", "examiner")), None)):
        add("teach", "", hint="jury", src="f" + w["b"])
    if not out and (w := next((w for w in c.get("works", []) if w["role"] == "author" and w.get("work") == "phd"), None)):
        add("doc", "", hint="thesis", src="f" + w["b"])
    order = [s for l in TREE.values() for s in l]
    first = out[0]["s"] if out else ""
    return sorted(out, key=lambda r: (r["s"] != first, order.index(r["s"])))


# ---------- the people that a cover or the head of a paper names ----------
def _when(t: str) -> int:
    """2026-09-26, 2025-2026 or 2025, as a day."""
    m = re.match(r"(\d{4})(?:-(\d\d)-(\d\d))?(?:-(\d{4}))?$", str(t or ""))
    if not m:
        return 0
    y, mo, d = (int(m[1]), int(m[2]), int(m[3])) if m[2] else (int(m[4] or m[1]), 6, 30)
    try:
        return int(min(time.mktime((y, mo, d, 12, 0, 0, 0, 0, -1)), time.time()))
    except (ValueError, OverflowError):
        return 0


def grade(t: str) -> dict:
    """“MA HDR, FSM” is a post and a house."""
    from .people import GRADE
    l = [x.strip() for x in re.split(r"[,;،]", t or "") if x.strip()]
    if not l:
        return {}
    out, w = {}, _flat(l[0]).split()
    if GRADE.search(_flat(l[0])) or w and w[0] in SHORT:
        out["post"] = SHORT.get(w[0], l[0].split()[0]) + (", HDR" if "hdr" in w[1:] else "") if w[0] in SHORT and len(w) < 3 else l[0]
        l = l[1:]
    l = [x for x in l if len(x) > 2 and not re.search(r"\b(?:de|d'|du|of|et|and)$", x)]
    if l:
        out["org"] = min(l, key=lambda x: (bool(BIG_.search(_flat(x))), l.index(x)))[:110]
    return out


def _exam(out, p: dict) -> dict | None:
    """Matière, Niveau, Enseignant: the head of an exam says who teaches what, and in which semester."""
    from . import naming, terms
    from .library import paper_file
    from .people import person
    f = paper_file(Path(out), p["id"])
    head = naming._head(f) if f else []
    k = naming._labels(head)
    what, who = k.get("matiere") or k.get("module") or k.get("subject") or "", next((v for a, v in k.items() if a.startswith("enseignant") or a in ("teacher", "professeur")), "")
    w = person(re.sub(r"\s*[,;/&].*$", "", who)) if who else None
    if not what or not w:
        return None
    level = k.get("niveau") or k.get("classe") or ""
    made = p.get("changed") or 0
    term = terms.of(" ".join([p.get("title") or "", *head[:30]]), (), made)
    return {"name": w[0], "does": [what + (f" ({level})" if level and len(level) < 24 else "")], "p": 1, **({"term": term} if term else {})}


def rows_of(out, p: dict, was: list) -> list:
    """The rows of one file for the book of people: who wrote it, who supervised it, who sat in the jury."""
    from . import classes, gist, people, posted, signoff
    from .library import read_json
    if p.get("private") or p.get("kind") in ("Code", "Data", "Email", "Magic book", "Archive"):
        return was
    if p.get("what") == "Contacts":              # the address book of a phone: nothing has to be guessed
        from . import contacts as C, editions
        from .library import original
        from .sniff import read_text
        src = original(Path(out), p["id"])
        l = [(C.named(r[0]), r) for r in editions.contacts_in(read_text(src, 5_000_000))] if src else []
        split = lambda t: [x for x in re.split(r",\s*", t) if x][:5]
        return [{k: v for k, v in {"name": n[0], "phones": [y for x in split(r[1]) for y in C.phones(x)[0] or [x]], "mails": split(r[2]), "post": r[3], "street": r[4], "p": 1, "named": 1}.items() if v} for n, r in l if n]
    kept = people.load(out)
    if p["id"] in kept["no"]:                   # the reader said that this is no cover
        return was
    got, by = None, {x["id"]: x["name"] for x in kept["who"]}
    if b := kept["books"].get(p["id"]):         # the reader has checked the names
        got = {**b, "rows": [{**r, "name": by[r["who"]]} for r in b.get("rows", []) if r["who"] in by]}
    elif (f := read_json(Path(out) / "papers" / p["id"] / "cover.json", None)) and f.get("v") == people.READ:
        got = f
    elif p.get("kind") in ("Book", "Research paper", "Document", "Course", "Administrative", "Slides", "Picture"):
        try:
            got = people.look(out, p, quick=True)
        except (OSError, RuntimeError, ValueError, KeyError):
            got = None
    new, day = [], _when((got or {}).get("when")) if got else 0
    for r in (got or {}).get("rows", []):
        if r["role"] == "cv" and (own := next((x for x in was if x.get("name")), None)):      # the CV was read already, with its numbers: the same person
            r = {**r, "name": own["name"]}
        new.append({"name": r["name"], "title": r.get("title", ""), "role": r["role"], "p": r.get("p") or (got or {}).get("p", 1), "work": (got or {}).get("work", ""), "on": day, **grade(r.get("as", ""))})
    if p.get("kind") == "Exercises and exams" and (x := _exam(out, p)):
        new.append(x)
    for x in signoff.read(out, p):              # who signed it, and as what
        new.append({k: x[k] for k in ("name", "title", "post", "unit", "org", "p") if x.get(k)} | {"signed": 1, "on": _when(x.get("day"))})
    new += posted.rows(out, p)                  # a post on a phone: “my promotion to …”
    new += classes.of(out, p)                   # a list of a class: students, their class and their marks
    if p.get("kind") in classes.LOADED:
        new += classes.loads(out, p, classes.known(out))
    if p.get("kind") == "Research paper":
        new += [{"name": a, "role": "author", "p": 1, "paper": 1} for a in (p.get("authors") or [])[:30] if len(a.split()) > 1 and not any(alike(a, r["name"]) for r in new)]
    if shown := gist.rows(out, p):              # a card, a poster, the page of a shop: one name and the ways to reach it, and nobody else on it
        was = [r for r in was if r.get("name") and shown[0].get("name") and alike(r["name"], shown[0]["name"]) == 2]
        new = [*shown, *[r for r in new if r.get("said") or r.get("work")]]
    out_ = [dict(r) for r in was]
    for r in new:
        old = next((x for x in out_ if x.get("name") and r.get("name") and not x.get("role") and alike(x["name"], r["name"]) == 2), None)
        if old and not (r.get("signed") and r.get("post") and old.get("post") and _flat(old["post"]) != _flat(r["post"])):      # a professor who signs as the director is both
            old.update({k: v for k, v in r.items() if v and not old.get(k)})
        else:
            out_.append({k: v for k, v in r.items() if v})
    return out_


def works(rows: list, papers: dict) -> list:
    """The theses, papers and CVs of one person, the newest first."""
    got: dict = {}
    for r, s in rows:
        if r.get("role") and s["id"][0] == "f" and (m := papers.get(s["id"][1:])):
            got.setdefault((m["id"], r["role"]), {"b": m["id"], "role": r["role"], "t": m["title"], "p": r.get("p", 1), "y": time.localtime(r["on"]).tm_year if r.get("on") else (m.get("year") or 0) if m["kind"] in ("Book", "Research paper") else 0, "work": r.get("work", "") or ("paper" if m["kind"] == "Research paper" else "")})
    return sorted(got.values(), key=lambda w: (-(w["y"] or 0), w["t"]))[:60]


# ---------- who cites whom ----------
def _low(t: str) -> str:
    """Without accents, and as long as before, so that a place in it is a place in the text."""
    return _low_(t) if len(t) < 120 else _low_.__wrapped__(t)


@lru_cache(30_000)
def _low_(t: str) -> str:
    return "".join((unicodedata.normalize("NFKD", c)[:1] or c).lower()[:1] or c for c in t)


SMALL_ = ("ben", "bel", "el", "al", "de", "la", "van", "von", "der", "haj", "abu", "abou")


def _spots(low: str, name: str, given=()):
    """Where a list of references writes this name: S. Ferch, Ferch, S., Selma Ferch. given: words that are first names here, and never stand alone as a family name."""
    all_ = re.findall(r"[^\W\d_]+", _low(name))
    w = [x for x in all_ if len(x) > 1 and x not in SMALL_]
    if len(w) < 2:
        return
    for f, l in ((w[0], w[1:]), (w[-1], w[:-1])):
        for last in l:
            if len(last) < 5 or last in given or last not in low or f in SMALL_:
                continue
            n = all_.index(last)
            part = rf"{all_[n - 1]}[ -]?" if n and all_[n - 1] in SMALL_ else ""      # Ben Ahmed is not Ahmed
            if m := re.search(rf"(?<!\w)(?:(?P<whole>{f})|{f[0]}\.?)(?:[ -]\w\.?)? ?{part}{last}(?!\w)|(?<!\w)(?<!ben )(?<!el )(?<!bel ){part}{last},? (?:(?P<full>{f})|{f[0]})(?![\w'])", low):
                yield m
                return


def _given(cards: list) -> set:
    """The words that begin several names: Mohamed, Ahmed, Asma."""
    n: dict = {}
    for c in cards:
        if w := re.findall(r"[^\W\d_]+", _low(c["name"])):
            n.setdefault(w[0], set()).add(c["id"])
    return {w for w, l in n.items() if len(l) > 1}


_KEPT: dict = {}


def _once(what: str, out, cards: list, books: list, files: str, make) -> list:
    """Worked out again only for the files that changed, and for all when the people or their works did. It is the slow part of the page."""
    from .library import read_json, write_json
    who = hashlib.sha1(str([(c["id"], c["ring"], c["name"], *c.get("also", []), *[(w["b"], w["role"]) for w in c.get("works", [])], *[(r["c"], r["s"]) for r in c.get("roles", [])]) for c in cards]).encode("utf-8", "surrogatepass")).hexdigest()
    kept = Path(out) / f"{what}.json"           # so that the first look of a day does not begin with nothing
    old = _KEPT.get((what, str(out))) or read_json(kept, None)
    had, now, got, new = old[1] if old and old[0] == who else {}, {}, [], 0
    for i in books:
        try:
            at = (Path(out) / "papers" / i / files).stat().st_mtime_ns
        except OSError:
            continue
        if i not in had or had[i][0] != at:
            new += 1
        now[i] = had[i] if i in had and had[i][0] == at else [at, make(i)]
        got += now[i][1]
    if len(_KEPT) > 8:
        _KEPT.clear()
    _KEPT[what, str(out)] = (who, now)
    if new > 20:
        try:
            write_json(kept, [who, now])
        except OSError:
            pass
    return json.loads(json.dumps(got))


def cited(out, cards: list, papers: dict) -> list:
    """[{from: a book here, who: a person, t: what is cited}]: each work of the library that cites somebody of the book."""
    near, given = [c for c in cards if c["ring"] == "in" and not AR.search(c["name"])], _given(cards)
    books = [i for i, m in papers.items() if not (m.get("private") or m.get("edition_of") or m.get("kind") in ("Data", "Code", "Picture", "Archive"))]
    return _once("cited", out, cards, books, "refs.json", lambda i: _cited(out, i, near, given))


def in_cv(out, cards: list, papers: dict) -> list:
    """Who is named with somebody in their list of publications: a co-author, even when the paper itself is not here."""
    near, given = [c for c in cards if c["ring"] == "in" and not AR.search(c["name"])], _given(cards)
    books = list(dict.fromkeys(w["b"] for c in near for w in c.get("works", []) if w["role"] == "cv" and w["b"] in papers))
    return _once("in_cv", out, cards, books, "text.json", lambda i: _in_cv(out, i, near, given))


def _cited(out, i: str, near: list, given: set) -> list:
    from .library import read_json
    got: list = []
    for refs in [read_json(Path(out) / "papers" / i / "refs.json", [])]:
        if not refs:
            continue
        rows = [(r, x, _low(x)) for r in refs if (x := " ".join(str(r.get("x") or "").split()))]
        whole = " ".join(l for _, _, l in rows)
        mine = {c["id"] for c in near if any(w["b"] == i and w["role"] in ("author", "cv") for w in c.get("works", []))}
        close = {c["id"] for c in near if any(w["b"] == i for w in c.get("works", []))}
        spots: dict = {}
        for c in near:
            names = [c["name"], *[n for n in c.get("also", []) if not AR.search(n)]]
            if not any(w in whole for n in names for w in re.findall(r"[^\W\d_]{5,}", _low(n))):
                continue
            for n_, (r, x, low) in enumerate(rows):
                for n in names[:4]:
                    if k := next(_spots(low, n, given), None):
                        q = re.search(r"[“\"«]\s*([^”\"»]{12,220})", x[k.start():]) or re.search(r"\(\d{4}\w?\)\.? ?([^.]{12,220})\.", x[k.start():])
                        t = (q[1] if q else r.get("t") or x[k.start():k.start() + 120]).strip(" ,.;")
                        t = "" if re.match(r"https?:|doi\b", t) else t
                        spots.setdefault((n_, k.end()), []).append((c["id"], bool(k["whole"] or k["full"]), {"t": t, "p": r.get("p", 1)}))
                        break
        hits: dict = {}
        firm = {c["id"] for c in near if c["id"] in close or any(r["c"] in ("teach", "run", "world") or r["s"] == "doc" for r in c.get("roles", [])) or c.get("works")}
        for l in spots.values():                # A. Abdallah can be two people of the book: the one written in full, or the one who has to do with this work, else nobody
            l = [v for v in l if v[1] or v[0] in firm]      # an initial says little about somebody who is not known to write
            for test in (lambda v: v[1], lambda v: v[0] in close, lambda v: True):
                if len(m_ := [v for v in l if test(v)]) == 1:
                    hits.setdefault(m_[0][0], {}).setdefault(_flat(m_[0][2]["t"])[:60], m_[0][2])
                    break
                if m_:
                    break
        got += [{"from": i, "who": w, "l": list(h.values())[:12], **({"own": 1} if w in mine else {})} for w, h in hits.items()]
    return got


def _in_cv(out, i: str, near: list, given: set) -> list:
    from .library import read_json
    got: list = []
    for c in near:
        for w in c.get("works", []):
            if w["role"] != "cv" or w["b"] != i:
                continue
            text = " ".join(" ".join(x[4] for x in t["l"]) for t in read_json(Path(out) / "papers" / w["b"] / "text.json", []))[:60_000]
            low = _low(text)
            tight = re.sub(r"\W", "", low)      # some files print “Essal mi”
            for q in near:
                if q is c or alike(q["name"], c["name"]):
                    continue
                k, whole = next(_spots(low, q["name"], given), None), re.sub(r"\W", "", _low(q["name"]))
                if k or len(whole) > 9 and whole in tight:
                    t = re.search(r"[“\"«]\s*([^”\"»]{12,200})", text[k.start():k.start() + 500]) if k else None
                    got.append({"cv": w["b"], "of": c["id"], "who": q["id"], "t": t[1].strip(" ,.;") if t else "", "p": w["p"]})
    return got


def senders(cards: list, papers: dict) -> dict:
    """{person: the files of the library that came with their mails}."""
    keys = {k: c["id"] for c in cards for n in [c["name"], *c.get("also", [])] if len(k := _key(n)) > 1}
    got: dict = {}
    for i, m in papers.items():
        d = re.match(r"(?:From mail|De (?:mes|la) mails?)/([^/]+)/", m.get("file") or "")
        if d and (w := keys.get(_key(d[1]))):
            got.setdefault(w, []).append({"b": i, "t": m["title"]})
    return got


# ---------- the logo of a house ----------
def logo_for(names: list, items: dict, words) -> str:
    """The logo that carries the name of a house, or its short name. One that the reader named comes first."""
    best = (0, "")
    want = [(n, words(n)) for n in names if n]
    for k, i in items.items():
        t = i.get("name") or i.get("guess") or ""
        if len(t) < 2 or i.get("own") and not i.get("name"):
            continue
        t_ = re.sub(r"(?<=\w)\.(?=\w|$)", "", t)
        w, v = words(t_.replace("-", " ")), 0
        for n, x in want:
            if _flat(n) == _flat(t_) or same_house(n, t_) or t_.isupper() and " " not in t_ and t_ in (acronym(n), n):
                v = max(v, 3)
            elif len(x) > 1 and x <= w and len(w) <= len(x) + 2:      # a word of the picture was read with the name
                v = max(v, 2)
        if v:
            v = v * 10 + 6 * bool(i.get("yours")) + 3 * bool(i.get("sure")) + 2 * bool(i.get("name")) + min(max(i.get("px") or [0]), 400) / 400 - bool(i.get("plain"))
            best = max(best, (v, k))
    return best[1]


_LONG = re.compile(r"((?:Institut|Facult[ée]|[ÉE]cole|Universit[ée]|Laborato\w+|Centre|Center|Higher|Faculty|School|College|Department|D[ée]partement|Agence|Office|Soci[ée]t[ée]|Association)\b[^()\[\]:;|]{8,110}?)\s?\(\s?([A-Z][A-Za-z]{2,9})\s?\)")
_SAID: dict = {}


def longs(out, papers: dict) -> dict:
    """{ISMBR: [Institut Supérieur des Mousses de Belle Rive]}: what a short name stands for, where a text of the library says it."""
    from .library import read_json
    got: dict = {}
    for i, m in papers.items():
        if m.get("private"):
            continue
        f = Path(out) / "papers" / i / "text.json"
        try:
            at = f.stat().st_mtime_ns
        except OSError:
            continue
        if _SAID.get(str(f), (0,))[0] != at:
            text = " ".join(l[4] for t in read_json(f, [])[:6] for l in t["l"])[:40_000]
            l = []
            for q in _LONG.finditer(text):
                long, short = " ".join(q[1].split()).strip(" ,-–"), q[2]
                long = next((x for x in re.split(r"\s[-–]\s|, ", long)[::-1] if len(x.split()) > 2), long)      # Université …, Institut … (ISMBR)
                up, n = [c for c in short if c.isupper()], 0
                for w in re.findall(r"\w+", _low(long)):      # its capitals stand at the beginnings of the words, in this order
                    n += n < len(up) and w[0] == up[n].lower()
                if len(up) > 2 and n >= len(up) - 1:
                    l.append((short, long))
            _SAID[str(f)] = (at, l)
        for short, long in _SAID[str(f)][1]:
            if long not in got.setdefault(short, []):
                got[short].append(long)
    return got


def together(works_: dict, places: list) -> dict:
    """{house: [[other house, how many works, one of them]]}: houses whose people sat in one jury or wrote one paper."""
    home: dict = {}
    for x in places:
        for i in x.get("who", []):
            home.setdefault(i, set()).add(x["i"])
    got: dict = {}
    for b, l in works_.items():
        here = {n for i in l for n in home.get(i, ())}
        for a in here:
            for c in here - {a}:
                e = got.setdefault(a, {}).setdefault(c, [])
                if b not in e:
                    e.append(b)
    return {a: sorted(([c, len(l), l[0]] for c, l in d.items()), key=lambda e: -e[1])[:12] for a, d in got.items()}


# ---------- questions ----------
CITE = re.compile(r"\b(?:cit(?:es?|ed|ing|ee?s?|ent|ations?))\b|يستشهد|استشهد")
WITH = re.compile(r"\bco ?-?(?:authors?|auteurs?|wrote|written)\b|\b(?:wr(?:ote|itten|ites?)|publish\w*|publi\w*|ecri\w*|papers?|articles?)\b.*\b(?:with|together|avec|ensemble)\b|\b(?:with|avec)\b.*\b(?:wr(?:ote|itten|ites?)|publish\w*|publi\w*|ecri\w*)\b|(?:كتب|نشر).* مع")
TOPIC = re.compile(r"\b(?:who|whom|qui|which (?:people|colleagues?|teachers?)|anybody|anyone|somebody|someone|quelqu un|personnes?)\b.*?\b(?:(?:works?|working|writes?|wrote|researche?s?|specialised|specialized|specialist|expert|experts|knows? (?:about|something)|knowledge|travaill\w*|ecri\w*|specialistes?|s y connait|connait|chercheu\w*|publi\w*|teach\w*|enseigne\w*)\s+(?:(?:is|a|an|the|about|on|in|of|with|something|for|sur|en|dans|de|du|des|la|le|les|l|d|un|une) )+)(?P<t>.+)$|من (?:يعمل|يبحث|كتب|متخصص) (?:على|في|حول|عن) (?P<ar>.+)$")
GRADES = [("prof", r"\bprofesseurs?\b|\bprofessors?\b|\bfull professors?\b"), ("mc", r"\bmaitres? de conf\w*|\bmcf?s?\b|\bsenior lecturers?\b|\bassociate professors?\b"), ("ma", r"\bmaitres? assistante?s?\b|\bassistant professors?\b"), ("assist", r"\bcontractuel\w*|\bvacataires?\b"), ("doc", r"\bdoctorante?s?\b|\bphd students?\b|\bdoctoral students?\b"), ("student", r"\betudiante?s?\b|\bstudents?\b"), ("head", r"\bresponsables\b|\bheads of\b|\bcoordinat(?:ors|eurs)\b"), ("lead", r"\bdirect(?:ors|eurs)\b"), ("tech", r"\bengineers\b|\bingenieurs\b|\btechnicians\b|\btechniciens\b")]
GRADES = [(k, re.compile(r)) for k, r in GRADES]
FILL = set("who whom which what is are the a an of at in from work works working do we have there list show me all qui quels quelles sont est les le la des du de d l au aux a dans liste montre moi tous toutes quel give name names my our mes nos mon notre donne names nom noms and et how many combien".split())


def question(out, d: dict, bare: str, one: list, places: list, left: set) -> dict | None:
    """Who cites whom, who wrote with whom, who works on something, and the people of one grade."""
    by = {c["id"]: c for c in d["cards"]}
    if CITE.search(bare) and one and len(bare.split()) < 16:
        a = one[0]
        if len(one) > 1 or re.search(r"\b(?:does|did|do|has|have|est ce que)\b.*\bcit(?:e|ed|es)\b(?! by)|\bwhom? (?:does|did|has)\b|\bqui (?:est ce qu il|est ce que|cite t il)\b|\b(?:il|elle|he|she) cit|\bcit(?:ed|ee?s?) (?:in|by|dans|par) (?:my|mon|ma|mes|his|her|the|sa|son|la) ", bare) and not re.search(r"\b(?:who|what|which|how often) (?:is|was|are) (?:\w+ ){1,4}cited by\b", bare):
            wrote = {w["b"] for w in a.get("works", []) if w["role"] == "author"}
            l = [x for x in d["cites"] if x["from"] in wrote and x["who"] != a["id"] and (len(one) < 2 or x["who"] == one[1]["id"])]
            if len(one) > 1 and not l:          # the other way round
                back = {w["b"] for w in one[1].get("works", []) if w["role"] == "author"}
                if l := [x for x in d["cites"] if x["from"] in back and x["who"] == a["id"]]:
                    return {"way": "cites", "how": "of", "who": a, "l": l, "by": by}
            return {"way": "cites", "how": "by", "who": a, "l": l, "by": by}
        return {"way": "cites", "how": "of", "who": a, "l": [x for x in d["cites"] if x["who"] == a["id"] and not x.get("own")], "by": by}
    if CITE.search(bare) and not one and re.match(r"(?:(?:and|et) )?(?:who|whom|which|what|how many|show|list|qui|quels?|quelles?|combien|montre|من|ما|اي)\b", bare) and (want := {w for w in re.findall(r"[\w+-]+", bare) if w not in FILL and len(w) > 2 and not CITE.search(w) and w not in ("papers", "paper", "articles", "article", "works", "travaux", "books", "livres", "theses", "library", "bibliotheque")}):
        from .remind import _script
        l = [w for w in _script(Path(out), "links.js").get("works", []) if want <= set(re.findall(r"[\w+-]+", _flat(f"{w['t']} {w.get('a', '')} {w.get('year', '')}")))]
        if l and len(l) < 6:                    # one paper, and not a whole subject
            return {"way": "citework", "l": sorted(l, key=lambda w: -len(w["by"]))[:3], "by": by}
    if WITH.search(bare) and one:
        a, b = one[0], one[1] if len(one) > 1 else None
        got = [(w, [c for c in d["cards"] if c is not a and any(v["b"] == w["b"] and v["role"] == "author" for v in c.get("works", []))]) for w in a.get("works", []) if w["role"] == "author"]
        got = [(w, [c for c in l if not b or c is b]) for w, l in got]
        cv = [x for x in d["cvs"] if a["id"] in (x["of"], x["who"]) and (not b or b["id"] in (x["of"], x["who"]))]
        return {"way": "coauthor", "who": a, "and": b, "l": [g for g in got if g[1]], "cv": cv, "by": by}
    if not one and (m := TOPIC.search(bare)):
        want = {w for w in re.findall(r"[\w\u0620-\u064a+#]+", m["t"] or m["ar"]) if (len(w) > 2 or w in ("ai", "ia", "c", "nlp", "tal")) and w not in FILL}
        if want and not places:
            got = experts(out, d["cards"], want)
            if got:
                return {"way": "expert", "topic": m["t"] or m["ar"], "l": got, "by": by}
    if not one and (g := next((k for k, r in GRADES if r.search(bare)), "")) and (rest := {w for w in re.sub(next(r for k, r in GRADES if k == g), " ", bare).split() if w not in FILL and len(w) > 1}) <= {w for x in places for w in re.findall(r"\w+", _flat(f"{x['name']} {x.get('short', '')}"))}:
        inside = {i for x in places for i in x.get("who", [])}
        l = [(c, r) for c in d["cards"] if c["ring"] == "in" and (not places or c["id"] in inside) for r in c.get("roles", []) if r["s"] == g and (r["t"] or r.get("hint"))]
        if l and (places or not rest):
            return {"way": "grade", "l": l, "places": places, "by": by}
    return None


ALSO = {}
for l_ in ("traduction translation ترجمه", "automatique machine automatic", "reconnaissance recognition", "parole speech voix voice", "apprentissage learning", "profond deep", "langue language langage langages languages", "traitement processing", "donnees data", "reseaux networks reseau network", "sante health", "medical medicale medicine medecine",
           "emotions emotion emotional", "images image imagerie imaging", "recommandation recommendation recommender", "jeu game gamification ludification", "securite security", "bases databases database", "tumeur tumor gliome glioma gliomes gliomas"):
    for w_ in l_.split():
        ALSO[w_] = tuple(x for x in l_.split() if x != w_)


def experts(out, cards: list, want: set) -> list:
    """[(points, person, what shows it)]: by what they wrote, supervised, teach and sign."""
    from .folk import _papers
    papers, near, got = _papers(out), [{s[:max(4, len(s) - 2)] for s in (w, *ALSO.get(w, ()))} for w in want], []
    hit = lambda t: (lambda l: sum(any(x.startswith(s) if len(s) > 3 else x == s for x in l for s in g) for g in near))(re.findall(r"[\w\u0620-\u064a+#]+", _flat(t)))
    for c in cards:
        if c["ring"] not in ("in", "far"):
            continue
        n, why = 0, []
        for w in c.get("works", []):
            m = papers.get(w["b"], {})
            if hit(w["t"]) == len(near) or hit(f"{w['t']} {' '.join(m.get('keywords') or [])} {(m.get('abstract') or '')[:900]}") == len(near):
                n += {"author": 4, "supervisor": 3, "cosupervisor": 3, "judged": 4}.get(w["role"], 1)
                why.append(("work", w))
        for x in c.get("does", []):
            if hit(x["t"]) == len(near):
                n += 2
                why.append(("does", x))
        for x in c.get("posts", []):
            if not x.get("old") and hit(f"{x['post']} {x['unit']}") == len(near):
                n += 2
                why.append(("post", x))
        if n:
            got.append((n + 3 * (c["ring"] == "in"), c, why))
    return sorted(got, key=lambda g: (-g[0], g[1]["name"]))[:8]


def answer(q: dict, T):
    """What Warqa says to it, and the pages where it stands."""
    by, way, pages, name = q["by"], q["way"], {}, (q.get("who") or {}).get("name", "")
    title = lambda b: next((w["t"] for c in by.values() for w in c.get("works", []) if w["b"] == b), "")
    page = lambda b, t, p=1, x="": pages.setdefault(b, {"id": b, "title": t, "page": p, "text": x})
    l: list = []
    if way == "cites":
        if q["how"] == "by":                    # one line for each person
            each: dict = {}
            for x in q["l"]:
                e = each.setdefault(x["who"], {"t": [], "from": []})
                e["t"] += [y["t"] for y in x["l"] if y["t"] and _flat(y["t"]) not in map(_flat, e["t"])]
                e["from"].append(x["from"])
                page(x["from"], title(x["from"]), x["l"][0]["p"], by[x["who"]]["name"])
            for w, e in sorted(each.items(), key=lambda v: -len(v[1]["t"])):
                l.append(f"{by[w]['name']} ({len(e['t'])}): " + "; ".join(f"“{t}”" for t in e["t"][:3]))
        for x in q["l"][:12] if q["how"] == "of" else ():
            authors = [c["name"] for c in by.values() if any(w["b"] == x["from"] and w["role"] == "author" for w in c.get("works", []))][:3]
            what, t = "; ".join(f"“{y['t']}”" for y in x["l"][:3] if y["t"]), title(x["from"])
            page(x["from"], t, x["l"][0]["p"], what)
            l.append(f"“{t}”" + (f" ({', '.join(authors)})" if authors else "") + (T(" cites ", " cite ", " يستشهد بـ") + what if what else ""))
        head = T(f"Works in your library that cite {name}:", f"Les travaux de ta bibliothèque qui citent {name} :", f"أعمال في مكتبتك تستشهد بـ{name}:") if q["how"] == "of" else T(f"People of your book whom {name} cites:", f"Les personnes de ton carnet que cite {name} :", f"أشخاص من دفترك يستشهد بهم {name}:")
        none = T(f"I found no work here that cites {name}.", f"Je n’ai trouvé ici aucun travail qui cite {name}.", f"لم أجد هنا عملا يستشهد بـ{name}.") if q["how"] == "of" else T(f"I found nobody of your book in the references of {name}.", f"Je n’ai trouvé personne de ton carnet dans les références de {name}.", f"لم أجد أحدا من دفترك في مراجع {name}.")
    elif way == "citework":
        from .folk import _papers
        papers = _papers(q["out"])
        for w in q["l"]:
            here = [papers[b] for b in w["by"] if b in papers]
            for m in here:
                page(m["id"], m["title"], 1, w["t"])
            l.append(T(f"“{w['t']}”" + (f" ({w['a']}, {w['year']})" if w.get("a") and w.get("year") else "") + f": cited in {len(here)} of your documents: ", f"« {w['t']} » : cité dans {len(here)} de tes documents : ", f"«{w['t']}»: مذكور في {len(here)} من وثائقك: ") + "; ".join(f"“{m['title'][:90]}”" for m in here[:8]))
        head, none = "", ""
    elif way == "coauthor":
        for w, c in q["l"][:10]:
            page(w["b"], w["t"], w["p"], ", ".join(x["name"] for x in c[:6]))
            l.append(f"“{w['t']}”: " + ", ".join(x["name"] for x in c[:8]))
        for x in q["cv"][:8]:
            o = by[x["who"] if x["of"] == q["who"]["id"] else x["of"]]
            page(x["cv"], title(x["cv"]) or "CV", x.get("p", 1), x["t"])
            l.append(o["name"] + (f": “{x['t']}”" if x["t"] else "") + T(", in a list of publications", ", dans une liste de publications", "، في قائمة منشورات"))
        both = q["and"]["name"] if q["and"] else ""
        head = T(f"What {name} wrote with {both or 'others'}:", f"Ce que {name} a écrit avec {both or 'd’autres'} :", f"ما كتبه {name} مع {both or 'آخرين'}:")
        none = T(f"I found no work that {name} wrote with {both or 'somebody of your book'}.", f"Je n’ai trouvé aucun travail de {name} avec {both or 'quelqu’un de ton carnet'}.", f"لم أجد عملا كتبه {name} مع {both or 'أحد من دفترك'}.")
    elif way == "expert":
        for _, c, why in q["l"]:
            k, x = why[0]
            if k == "work":
                page(x["b"], x["t"], x["p"], c["name"])
            did = {"work": {"author": T("wrote ", "a écrit ", "كتب "), "supervisor": T("supervised ", "a encadré ", "أشرف على "), "cosupervisor": T("co-supervised ", "a co-encadré ", "شارك في الإشراف على ")}.get(x.get("role"), T("was in the jury of ", "était dans le jury de ", "كان في لجنة ")) + f"“{x.get('t', '')}”", "does": T("teaches ", "enseigne ", "يدرّس ") + str(x.get("t", "")), "post": ", ".join(v for v in (x.get("post"), x.get("unit")) if v)}[k]
            l.append(f"{c['name']}: {did}" + (T(f", and {len(why) - 1} more", f", et {len(why) - 1} autres", f"، و{len(why) - 1} غيرها") if len(why) > 1 else ""))
        head, none = T(f"On “{q['topic']}”, these people:", f"Sur « {q['topic']} », ces personnes :", f"حول «{q['topic']}»، هؤلاء:"), ""
    else:
        for c, r in q["l"][:40]:
            l.append(c["name"] + (f": {r['t']}" if r["t"] else "") + (f", {r['org']}" if r.get("org") and not q["places"] else ""))
        where = q["places"][0].get("short") or q["places"][0]["name"] if q["places"] else ""
        head, none = T(f"{len(q['l'])} at {where}:", f"{len(q['l'])} à {where} :", f"{len(q['l'])} في {where}:") if where else T(f"{len(q['l'])} people:", f"{len(q['l'])} personnes :", f"{len(q['l'])} أشخاص:"), ""
    show = [] if way == "citework" else [q["who"]] if q.get("who") else [g[1] for g in q["l"][:6]] if way == "expert" else [g[0] for g in q["l"][:6]]
    ways = lambda c, k: [x["v"] for x in c.get(k, []) if not x.get("old") and not x.get("ask")][:3]
    yield {"say": "\n".join([*([head] if head else []), *l]) if l else none, "folk": [{"id": c["id"], "name": c["name"], "phones": ways(c, "phones"), "mails": ways(c, "mails")} for c in show], "page": "people/" + (q["who"]["id"] if q.get("who") else "places")}
    if pages:
        yield {"from": list(pages.values())[:8]}
