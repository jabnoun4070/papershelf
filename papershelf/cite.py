"""References in the forms that writing programs understand: BibTeX, RIS and CSL-JSON."""
from __future__ import annotations

import re

from . import editions, refs

ENTRY = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,")
FIELD = re.compile(r"(\w[\w-]*)\s*=\s*(\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}|\"(?:[^\"{}]|\{[^{}]*\})*\"|[\w.]+)")
RIS = {"article": "JOUR", "inproceedings": "CPAPER", "conference": "CPAPER", "book": "BOOK", "incollection": "CHAP", "phdthesis": "THES", "mastersthesis": "THES", "techreport": "RPRT"}
CSL = {"article": "article-journal", "inproceedings": "paper-conference", "conference": "paper-conference", "book": "book", "incollection": "chapter", "phdthesis": "thesis", "mastersthesis": "thesis", "techreport": "report"}


def read_bib(text: str) -> list[dict]:
    """The entries of a .bib or .ris file, in the same form as the references read from a paper."""
    if re.search(r"^TY  -", text, re.M):
        return _read_ris(text)
    words = {m[1].lower(): m[2].strip('{}" ') for m in re.finditer(r"@string\s*[{(]\s*(\w+)\s*=\s*(\{[^{}]*\}|\"[^\"]*\")", text, re.I)}
    out = []
    for m in ENTRY.finditer(text):
        if m[1].lower() in ("comment", "string", "preamble"):
            continue
        d, k = 1, m.end()
        while k < len(text) and d:
            d += (text[k] == "{") - (text[k] == "}")
            k += 1
        f = {}
        for a, b in FIELD.findall(text[m.end():k]):
            v = b[1:-1] if b[0] in '{"' else words.get(b.lower(), b)
            f[a.lower()] = re.sub(r"\s+", " ", editions.detex(v)).strip()
        out.append(_entry(m[1].lower(), m[2], f, len(out) + 1))
    return out


def _entry(kind, key, f, n) -> dict:
    who = [_first_last(a) for a in re.split(r"\s+and\s+", f.get("author", "")) if a.strip()]
    r = {"n": str(n), "key": key, "type": kind, "fields": f, "authors": who, "t": f.get("title", ""), "x": ""}
    if who:
        r["a"] = who[0].split()[-1]
    if y := re.search(r"\d{4}", f.get("year") or f.get("date") or ""):
        r["year"] = int(y[0])
    if f.get("doi"):
        r["doi"] = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", f["doi"]).lower()
    if a := re.search(r"\d{4}\.\d{4,5}", f"{f.get('eprint', '')} {f.get('journal', '')} {f.get('url', '')}"):
        r["arxiv"] = a[0]
    r["x"] = said(r)
    return r


def _first_last(a: str) -> str:
    a = a.strip()
    last, _, first = a.partition(",")
    return f"{first.strip()} {last.strip()}".strip() if first else a


def said(r: dict) -> str:
    """One entry as a line of a reference list."""
    f, who = r.get("fields") or {}, r.get("authors") or []
    names = ", ".join(who[:-1]) + (" and " if len(who) > 1 else "") + who[-1] if who and len(who) < 9 else ", ".join(who[:6]) + " et al" if who else ""
    where = f.get("journal") or f.get("booktitle") or f.get("publisher") or f.get("school") or f.get("institution") or ""
    where += (f" {f['volume']}" if f.get("volume") else "") + (f"({f['number']})" if f.get("number") else "") + (f", pp. {f['pages'].replace('--', '–')}" if f.get("pages") else "")
    return ". ".join(x.rstrip(".") for x in (names, r.get("t") or "", where, str(r.get("year") or ""), f"doi:{r['doi']}" if r.get("doi") else f"arXiv:{r['arxiv']}" if r.get("arxiv") else f.get("url", "")) if x) + "."


def _read_ris(text):
    out = []
    for block in re.split(r"^ER  -.*$", text, flags=re.M):
        rows = re.findall(r"^([A-Z][A-Z0-9])  - ?(.*)$", block, re.M)
        if not rows:
            continue
        get = lambda *t: next((v.strip() for t_ in t for k, v in rows if k == t_ and v.strip()), "")
        a, b = get("SP"), get("EP")
        f = {"author": " and ".join(v.strip() for k, v in rows if k in ("AU", "A1") and v.strip()), "title": get("TI", "T1"), "journal": get("JO", "JF", "T2", "BT"), "year": get("PY", "Y1", "DA"), "doi": get("DO"), "volume": get("VL"), "number": get("IS"),
             "pages": f"{a}-{b}" if a and b else a, "publisher": get("PB"), "url": get("UR")}
        kind = {v: k for k, v in reversed(list(RIS.items()))}.get(get("TY"), "misc")
        out.append(_entry(kind, _key({"a": re.split(r"[ ,]", f["author"])[0], "year": f["year"][:4], "t": f["title"]}, set()), {k: v for k, v in f.items() if v}, len(out) + 1))
    return out


def _key(r, used) -> str:
    from .metadata import STOP, fold
    who = re.sub(r"[^a-z]", "", fold(r.get("a") or "")) or "ref"
    word = next((w for w in re.findall(r"[a-z]{3,}", fold(r.get("t") or "")) if w not in STOP), "")
    k = base = f"{who}{r.get('year') or ''}{word}"
    n = 0
    while k in used:
        n += 1
        k = f"{base}{chr(96 + n) if n < 27 else n}"
    used.add(k)
    return k


def _fields(r) -> dict:
    """What is known about an entry. Nothing is made up: what was only printed goes to the note."""
    if r.get("fields"):
        return dict(r["fields"])
    who = authors(r)
    f = {"title": r.get("t") or "", "author": " and ".join(who), "year": str(r.get("year") or ""), "doi": r.get("doi") or "", "eprint": r.get("arxiv") or ""}
    if f["eprint"]:
        f["archiveprefix"] = "arXiv"
    where = venue(r)
    if where:
        f["journal" if not re.search(r"\b(?:proceedings|proc|conference|conf|workshop|symposium|meeting|in:|cvpr|icml|neurips|iclr|acl|emnlp)\b", where, re.I) else "booktitle"] = where
    f["note"] = r.get("x") or ""
    return {k: v for k, v in f.items() if v}


def authors(r) -> list[str]:
    """The names in front of the title, when they are written clearly."""
    if r.get("authors"):
        return r["authors"]
    x = r.get("x") or ""
    title = r.get("t") or ""
    end = x.index(title[:25]) if title and title[:25] in x else refs._after_people(x)
    if not 0 < end < 1200:
        return [r["a"]] if r.get("a") else []
    head = re.sub(r"\(?\b(?:1[5-9]|20)\d\d[a-z]?\)?|[“\"].*", "", x[:end]).strip(" .,:;")
    head = re.sub(r"\bet al\.?", ", others", head)
    parts = [p.strip(" .,;") for p in re.split(r";|\s+(?:and|et|&)\s+|,\s*(?:and|et|&)\s+", head) if p.strip(" .,;")]
    out = []
    for p in parts:
        bits = [b.strip() for b in p.split(",") if b.strip()]
        i = 0
        while i < len(bits):
            if i + 1 < len(bits) and re.fullmatch(r"(?:[^\W\d_]\.?[ -]?){1,4}", bits[i + 1]) and not re.fullmatch(r"(?:[^\W\d_]\.[ -]?)+.*", bits[i]):
                out.append(f"{bits[i + 1]} {bits[i]}")         # Smith, J. K.
                i += 2
            else:
                out.append(bits[i])
                i += 1
    return [re.sub(r"\s+", " ", a) for a in out if len(a) > 1][:60] or ([r["a"]] if r.get("a") else [])


def venue(r) -> str:
    """The journal or conference printed after the title."""
    x, t = r.get("x") or "", r.get("t") or ""
    k = x.find(t[-25:]) if len(t) > 24 else -1
    if k < 0:
        return ""
    rest = x[k + 25:].lstrip(" .,”\"?!")
    rest = re.split(r"\s(?:doi|https?:|arxiv)|,?\s*(?:vol\b|pp?\.|pages|no\.)|\(?\b(?:1[5-9]|20)\d\d\b|\s\d+\s*[(:,]", rest, maxsplit=1, flags=re.I)[0]
    rest = re.sub(r"^In:?\s+", "", rest).strip(" .,;:(")
    return rest if 3 < len(rest) < 160 and re.search(r"[A-Za-z]{3}", rest) and "10." not in rest else ""


def _bt(v: str) -> str:
    for a, b in (("\\", r"\textbackslash "), ("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("_", r"\_"), ("$", r"\$")):
        v = v.replace(a, b)
    return v.replace("{", "").replace("}", "")


def bibtex(rows: list[dict]) -> str:
    used, out = set(), []
    for r in rows:
        f = _fields(r)
        kind = r.get("type") or ("article" if f.get("journal") else "inproceedings" if f.get("booktitle") else "misc")
        k = r.get("key") if r.get("key") and r["key"] not in used else _key(r, used)
        used.add(k)
        out.append(f"@{kind}{{{k},\n" + ",\n".join(f"  {a} = {{{'{' * (a == 'title')}{_bt(str(v)) if a not in ('url', 'doi', 'eprint') else v}{'}' * (a == 'title')}}}" for a, v in f.items()) + "\n}\n")
    return "\n".join(out)


def ris(rows: list[dict]) -> str:
    out = []
    for r in rows:
        f = _fields(r)
        kind = r.get("type") or ("article" if f.get("journal") else "inproceedings" if f.get("booktitle") else "misc")
        a, _, b = re.sub(r"[–—]|--", "-", f.get("pages", "")).partition("-")
        rowed = [("TY", RIS.get(kind, "GEN")), *(("AU", _last_first(w)) for w in authors(r) if w.lower() != "others"), ("TI", f.get("title")), ("T2", f.get("journal") or f.get("booktitle")), ("PY", r.get("year")), ("VL", f.get("volume")), ("IS", f.get("number")), ("SP", a), ("EP", b), ("DO", r.get("doi")), ("UR", f.get("url") or (f"https://arxiv.org/abs/{r['arxiv']}" if r.get("arxiv") else "")), ("N1", f.get("note"))]
        out.append("\n".join(f"{k}  - {v}" for k, v in rowed if v) + "\nER  - \n")
    return "\n".join(out)


def _last_first(w: str) -> str:
    p = w.split()
    return f"{p[-1]}, {' '.join(p[:-1])}" if len(p) > 1 else w


def csl(rows: list[dict]) -> list[dict]:
    used, out = set(), []
    for r in rows:
        f = _fields(r)
        kind = r.get("type") or ("article" if f.get("journal") else "inproceedings" if f.get("booktitle") else "misc")
        v = {"id": r.get("key") or _key(r, used), "type": CSL.get(kind, "document"), "title": f.get("title"), "author": [{"family": w.split()[-1], "given": " ".join(w.split()[:-1])} if " " in w else {"literal": w} for w in authors(r)],
             "container-title": f.get("journal") or f.get("booktitle"), "issued": {"date-parts": [[r["year"]]]} if r.get("year") else None, "volume": f.get("volume"), "issue": f.get("number"), "page": f.get("pages"), "DOI": r.get("doi"), "URL": f.get("url") or (f"https://arxiv.org/abs/{r['arxiv']}" if r.get("arxiv") else None), "note": f.get("note")}
        out.append({k: x for k, x in v.items() if x})
    return out
