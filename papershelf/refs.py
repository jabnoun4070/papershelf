"""Read the reference list of a document, and compare the lists of a library."""
from __future__ import annotations

import json
import re
import statistics

from .layout import join_lines
from .metadata import DOI, fold
from .store import NoMemo
from .structure import APPENDIX, NUMBERED, REFERENCES

BRACKET = re.compile(r"^\[(\d{1,4}|[A-Za-z][A-Za-z+\-]{0,12}\+?\d{2,4}[a-z]?)\]\s*")
NUMBER = re.compile(r"^\(?(\d{1,3})[.)]?\s+(?=[^\W\d_a-zà-ÿ]|van |von |de |d')")
YEAR = re.compile(r"(?<![\d/.:\-])((?:1[5-9]|20)\d\d)(?=[a-z]?\b)(?!\d)(?![.\-/]\d)")
ARXIV = re.compile(r"(?:arxiv[:\s./]*(?:org/)?(?:abs/|pdf/|preprint)?[:\s]*(?:arxiv[:.\s]*)?|abs/)(\d{4}\.\d{4,5})", re.I)
QUOTED = re.compile(r"[“\"«„‘]\s*(.{12,300}?)[,.?!]?\s*[”\"»’](?=[\s,.;(]|$)")
VENUE = re.compile(r"^(?:in\b|arxiv|corr\b|proc|proceedings|advances|journal|ieee|acm|nature\b|science\b|pmlr|springer|url|https?:|doi|vol|pages|pp\b|\d|the \w+ journal|transactions|technical report|phd|master|"
                   r"retrieved|accessed|available|preprint|dans\b|actes|revue|éditions|université)", re.I)
INITIALS = re.compile(r"(?:^|[\s\-,&(])[^\W\d_]$|^(?:et al|jr|sr|dr|st|no|vol|eds?|pp|inc|vs|cf|al|ph)$", re.I)


def read_references(pages, boxes=()) -> list[dict]:
    """Every entry of the reference list with its printed text and what could be read from it."""
    lines, inside = [], False
    for pg in pages:
        for b in pg.blocks:
            t = b.text.strip()
            if REFERENCES.match(t):
                inside = True
                continue
            if not inside:
                continue
            if b.kind == "heading" and not BRACKET.match(t) and (APPENDIX.match(t) or NUMBERED.match(t) and not YEAR.search(t)) and len(t) < 120:
                inside = False
                continue
            if b.kind == "caption" or any(p == pg.number and x[0] - 2 <= (b.box[0] + b.box[2]) / 2 <= x[2] + 2 and x[1] - 2 <= (b.box[1] + b.box[3]) / 2 <= x[3] + 2 for p, x in boxes):
                continue
            lines += [(pg.number, a) for a in b.lines if a.text.strip()]
    out = []
    for page, y, parts in _split(lines):
        text = re.sub(r"\s+", " ", join_lines(parts)).strip()
        m = BRACKET.match(text) or NUMBER.match(text)
        body = text[m.end():].strip() if m else text
        if len(more := _burst(body)) > 1:       # the numbers stood in the margin and were lost: many entries came as one
            n = int(m[1]) if m and m[1].isdigit() else None
            out += [{"n": str(n + i) if n else "", "x": b[:4000], "p": page, "y": round(y), **parse(b)} for i, b in enumerate(more)]
            continue
        if len(body) < 20 or re.match(r"e-?mail address", body, re.I) or not re.search(r"[^\W\d_]{3}", body) or LIFE.search(body) or not (YEAR.search(body) or DOI.search(body) or ARXIV.search(body) or "http" in body or m):
            continue
        out.append({"n": m[1] if m else "", "x": body[:12000], "p": page, "y": round(y), **parse(body)})
    return out[:3000]


STOP = re.compile(r"(?:10\.\d{4,9}/\S*[^\s.]|https?://\S+|\(accessed [^)]{4,30}\)|n\.d\.|\b\d+[–-]\d+|\(\d{4}\)(?: \d+)?|, \d{4}|\d{4}: pp?\. ?\d+)\.\s+(?=(?:[^\W\d_a-z]\.[\- ]?){1,3} ?(?:(?:van|von|de|der|den|di|da|la|le|el|al) ){0,2}[^\W\d_a-z][\w'’\-]+(?: [^\W\d_a-z][\w'’\-]+)?(?:,| and ))")
LIFE = re.compile(r"\b(?:received (?:his|her|the|a) (?:\w+[.']?\w* ){0,3}(?:degree|ph\.?d|bachelor|master|b\.?\s?sc|m\.?\s?sc)|is (?:currently )?(?:a|an|the) (?:\w+ ){0,3}(?:lecturer|professor|student|researcher|engineer))\b", re.I)


def _burst(body: str) -> list[str]:
    """Entries that run into each other: the end of one (its number, pages or address), then the initials and the name of the next author."""
    if len(body) < 420 or len(STOP.findall(body)) < 2:
        return [body]
    cuts = [0, *(m.end() for m in STOP.finditer(body)), len(body)]
    parts = [body[a:b].strip() for a, b in zip(cuts, cuts[1:])]
    for n, x in enumerate(parts):               # the lives of the authors follow the list
        if m := LIFE.search(x):
            parts[n] = x[:x.rfind(". ", 0, m.start()) + 1]
    return [x for x in parts if len(x) > 30 and (YEAR.search(x) or DOI.search(x) or ARXIV.search(x) or "http" in x)]


def again(rows: list[dict]) -> list[dict]:
    """A list that was read by an older version: entries that run into each other are cut apart, and their parts are read anew."""
    out = []
    for r in rows:
        more = _burst(str(r.get("x") or ""))
        if len(more) < 2 or r.get("fields"):
            out.append({**r, "year": parse(r["x"]).get("year", r["year"])} if (r.get("year") or 2000) < 1900 and r.get("x") else r)
            continue
        n = int(r["n"]) if str(r.get("n") or "").isdigit() else None
        out += [{**{k: r[k] for k in ("p", "y") if k in r}, "n": str(n + i) if n else "", "x": b[:4000], **parse(b)} for i, b in enumerate(more)]
    return out


def _split(lines):
    """Cut the list into entries, using numbers, hanging indents or spacing."""
    if not lines:
        return []
    marks = [i for i, (_, a) in enumerate(lines) if BRACKET.match(a.text)]
    if len(marks) >= 3 or marks and marks[0] == 0:
        return _cut(lines, marks)
    marks, want = [], None
    for i, (_, a) in enumerate(lines):
        m = NUMBER.match(a.text)
        if m and (want is None and int(m[1]) == 1 or want is not None and want <= int(m[1]) <= want + 2):
            marks.append(i)
            want = int(m[1]) + 1
    if len(marks) >= 3 and len(marks) > len(lines) / 14:
        return _cut(lines, marks)

    # The left edge of each column; a small offset means "continues the entry above".
    cols: dict = {}
    for i, (p, a) in enumerate(lines):
        cols.setdefault((p, a.col), []).append(i)
    edge = {k: min(lines[i][1].x0 for i in v) for k, v in cols.items()}
    offs = [lines[i][1].x0 - edge[k] for k, v in cols.items() for i in v]
    size = statistics.median(a.size for _, a in lines)
    deep = [o for o in offs if .4 * size < o < 5 * size]
    if len(deep) > .25 * len(offs):
        step = statistics.median(deep)
        for k, v in cols.items():               # a column that holds only continuation lines
            other = [edge[j] for j in edge if j[1] == k[1]]
            near = [e for e in other if abs(edge[k] - e - step) < 1.5]
            if near:
                edge[k] = near[0]
        return _cut(lines, [i for k, v in cols.items() for i in v if lines[i][1].x0 - edge[k] < .4 * step])
    gaps = [b.top - a.bottom for (p, a), (q, b) in zip(lines, lines[1:]) if p == q and a.col == b.col and b.top > a.top]
    usual = statistics.median(gaps) if gaps else 0
    marks, start = [0], 0
    for i in range(1, len(lines)):
        (p, a), (q, b) = lines[i - 1], lines[i]
        sofar = " ".join(x.text for _, x in lines[start:i])
        ended = bool(re.search(r"[.\d/)]$", a.text)) and bool(YEAR.search(sofar)) and bool(re.match(r"[^\W\d_a-zà-ÿ]", b.text))
        gap = b.top - a.bottom if p == q and a.col == b.col else None
        if gap is not None and gap > usual + .25 * size or ended and (gap is None or a.x1 < edge.get((p, a.col), 0) + .8 * (max(x.x1 for z, x in lines if z == p and x.col == a.col) - edge.get((p, a.col), 0))):
            marks.append(i)
            start = i
    return _cut(lines, marks)


def _cut(lines, marks):
    marks = sorted(set(marks))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1] if i + 1 < len(marks) else len(lines)
        out.append((lines[m][0], lines[m][1].top, [a.text for _, a in lines[m:min(end, m + 200)]]))
    return out


PERSON = re.compile(
    r"\s*(?:(?:and|&|et|,)\s*)*(?:"
    r"[^\W\d_a-z][\w'’\-]+(?: [^\W\d_a-z][\w'’\-]+)?,? (?:[^\W\d_a-z]\.[\- ]?){1,4}(?=[\s,;:&]|$|[^\W\d_a-z])"      # Smith, J. K.
    r"|(?:[^\W\d_a-z]\.[\- ]?){1,4} ?(?:(?:van|von|de|der|den|di|da|la|le|el) ){0,2}[^\W\d_a-z][\w'’\-]+(?: [^\W\d_a-z][\w'’\-]+)?(?=[,;:.]| and | & |$)"   # J. K. Smith
    r"|[^\W\d_a-z][\w'’\-]+(?: [^\W\d_a-z][\w'’\-.]*){1,3}(?=, | and [^\W\d_a-z])"             # John K. Smith
    r"|et al\.?|others)")


def _after_people(s):
    """Where the list of authors ends, for styles that write "A. Smith, B. Lee, Title, Venue"."""
    at = 0
    while (m := PERSON.match(s, at)) and m.end() > at:
        at = m.end()
    if at and (m := re.match(r"\s*,?\s*(?:and|&|et)\s+[^\W\d_a-z][\w'’\-]+(?: [^\W\d_][\w'’\-.]*){1,3}?(?=\.\s)", s[at:])):
        at += m.end()                           # "…, and Mary Jones. Title"
    return at


def parse(s: str) -> dict:
    """Title, first author, year and identifiers of one entry. A missing part is left out."""
    out = {}
    glued = re.sub(r"(?<=[/._\-])\s+(?=[\w(])(?![^\W\d_]\.)", "", s) if re.search(r"10\.\d{4,9}/|doi\.org", s) else s
    if m := DOI.search(glued):
        d = re.sub(r"(?<=\d)\.[a-z]{4,}$", "", m[0].rstrip(".)").lower())
        if "arxiv." not in d:
            out["doi"] = d
        elif a := re.search(r"\d{4}\.\d{4,5}", d):
            out["arxiv"] = a[0]
    if m := ARXIV.search(s):
        out["arxiv"] = m[1]
    years = [m[1] for m in YEAR.finditer(re.sub(r"https?://\S+|10\.\d{4,9}/\S+|\bpp?\.\s*\d+(?:\s*[–-]\s*\d+)?|\b(?:1[5-8]\d\d)\s*[–-]\s*\d+", " ", s)) if int(m[1]) <= 2035]
    if years:
        early = re.search(r"[.,]\s+((?:1[5-9]|20)\d\d)[a-z]?[.,]\s+[^\W\d_a-z“\"]", s[:int(.7 * len(s))])
        out["year"] = int(early[1]) if early else int(re.search(r"\(((?:1[5-9]|20)\d\d)[a-z]?[),]", s)[1]) if re.search(r"\(((?:1[5-9]|20)\d\d)[a-z]?[),]", s) else int(years[-1])
    if (t := _title(s)) and re.search(r"[^\W\d_]{3}", t) and not re.match(r"doi:|https?:", t):
        out["t"] = t
    s = re.sub(r"^\W*(?:[^\W\d_a-z]\.[\- ]?)+\s*", "", s)          # "J. K. Smith"
    m = re.match(r"\W*([^,.;(]{2,60})", s)
    if m:
        w = [x for x in m[1].split() if len(x.strip(".")) > 1 and x.lower() not in {"and", "et", "al"}]
        if w:
            out["a"] = w[0] if len(w) == 1 or len(w) < 4 and re.match(r"\W*[^,]+,\s*[^\W\d_a-z]\.", s) else w[-1] if len(w) < 5 else w[0]
    return out


def _title(s):
    if m := QUOTED.search(s):
        return _clean(m[1])
    m = re.search(r"\(\s*(?:1[5-9]|20)\d\d[a-z]?(?:,[^)]{0,20})?\s*\)[.,:]?\s+", s)
    if m and (m.start() < .6 * len(s) or INITIALS.search(s[:m.start()].rstrip(" .,"))) and len(s) - m.end() > 15:    # Author (2020). Title. Venue
        return _clean(_sentence(s[m.end():]))
    m = re.search(r"[.,]\s+(?:1[5-9]|20)\d\d[a-z]?\.\s+", s)
    if m and m.start() < .6 * len(s) and len(s) - m.end() > 15:    # Author. 2020. Title. Venue
        return _clean(_sentence(s[m.end():]))
    k = _after_people(s)
    if k and (s[:k].rstrip()[-1:] == "." or s[k:k + 1] in (",", ".")):                   # A. Smith, B. Lee, Title, Venue 3 (1999)
        t = re.sub(r"^[\s,.;:]+", "", s[k:])
        t = _sentence(t)
        if s[k:k + 1] == ",":
            t = re.split(r",\s+(?=[A-Z0-9][\w.]*(?:[ ,.]|$))", t)[0]
        if len(t) > 15 and not VENUE.match(t) and re.search(r"\b(?!and\b|the\b)[a-zà-ÿ]{3,}", t) and not re.match(r"(?:and|&|et) [^\W\d_a-z]|(?:1[5-9]|20)\d\d", t):
            return _clean(t)
    parts, rest = [], s
    while rest and len(parts) < 6:
        p = _sentence(rest)
        parts.append(p)
        rest = rest[len(p):].lstrip(" .?!")
    for i, p in enumerate(parts):
        if i == 0 and len(parts) > 1 and _names(p):
            continue
        if not VENUE.match(p) and len(p) > 11 and not _names(p) and not re.match(r"(?:and|&|et) [A-Z]", p):
            return _clean(p)
    if parts and ":" in parts[0]:                                    # Springer: Author, A., Author, B.: Title. Venue
        t = parts[0].split(":", 1)[1].strip()
        if len(t) > 11:
            return _clean(t)
    return ""


def _sentence(s):
    for m in re.finditer(r"[.?!](?=\s|$)", s):
        before = s[:m.start()]
        if s[m.start()] == "." and INITIALS.search(before.split(" ")[-1] if " " in before else before):
            continue
        if s[m.start()] == "." and re.match(r"\s+[a-z(]", s[m.end():]):
            continue
        head = s[:m.end()]
        return head
    return s


def _after_names(s):
    """Springer style, "Smith, J., Lee, K.: Title": where the title starts."""
    m = re.search(r"(?:\b[^\W\d_]\.|\bet al\.?)\s?:\s+", s)
    return m.end() if m else 0


def _names(p):
    """True for a list of authors."""
    if (c := _after_names(p)) and len(p) - c > 11:
        return False
    w = re.findall(r"[^\W\d_][\w'’\-]*\.?", p)
    if not w:
        return True
    small = [x for x in w if x[0].islower() and x.rstrip(".") not in {"and", "et", "al", "de", "van", "von", "der", "den", "da", "di", "la", "le", "el", "du", "dos", "bin", "ibn", "ten", "ter", "zu"}]
    commas = p.count(",") + len(re.findall(r"\b(?:and|et|&)\b", p))
    return not small and (commas > 0 or len(w) <= 4) and len(w) / (commas + 1) < 5.5


def _clean(t):
    if (c := _after_names(t)) and len(t) - c > 11:
        t = t[c:]
    t = re.sub(r"\s*\((?:version|v)[^)]*\)|\s*\[[^\]]{2,30}\]$", "", t, flags=re.I)
    t = re.split(r"[,.]? (?:In:|in:|In Proc|in Proc|In \d{4}|arXiv preprint|arXiv:|CoRR|https?:|URL |doi:|Retrieved |Accessed |Available )", t)[0]
    t = re.sub(r",\s*(?:1[5-9]|20)\d\d[a-z]?$", "", t.strip(" .,;"))
    return t.strip(" .,;:“”\"'")[:300]


def key(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", fold(t))


def compare(papers: list[dict], lists: dict, memo=None) -> dict:
    """Which works are cited by several documents, which are in the library, and which are missing.

    Returns {"refs": {id: [[text, work number, page], …]}, "works": [{t, a, year, doi, arxiv, by: [ids], in: id}]}.
    """
    works: list[dict] = []
    find: dict = {}
    parent: list[int] = []

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def add(keys, w):
        same = sorted({root(find[k]) for k in keys if k in find})
        if same:
            i = same[0]
            for j in same[1:]:
                a, b = works[i], works[j]
                a["by"] |= b["by"]
                a["in"] = a["in"] or b["in"]
                for f in ("t", "a", "year", "doi", "arxiv"):
                    a[f] = a.get(f) or b.get(f)
                parent[j] = i
            for f in ("t", "a", "year", "doi", "arxiv"):
                works[i][f] = works[i].get(f) or w.get(f)
        else:
            i = len(works)
            works.append({**w, "by": set(), "in": None})
            parent.append(i)
        for k in keys:
            find[k] = i
        return i

    long = []
    for p in papers:                            # the documents themselves come first, with their good titles
        k = key(p["title"])
        keys = [f"d:{p['doi'].lower()}"] * bool(p.get("doi")) + [f"a:{p['arxiv']}"] * bool(p.get("arxiv")) + [f"t:{k}"] * (len(k) >= 16)
        if not keys or p["kind"] not in ("Research paper", "Book"):
            continue
        i = add(keys, {"t": p["title"], "a": p["authors"][0].split()[-1] if p["authors"] else "", "year": p.get("year"), "doi": p.get("doi"), "arxiv": p.get("arxiv")})
        works[root(i)]["in"] = works[root(i)]["in"] or p["id"]
        if len(k) >= 22:
            long.append((k, i))
    raw: dict = {}
    keys_of, cited = _known(lists, [t for t, _ in long], memo or NoMemo())
    long = {t: i for t, i in reversed(long)}
    for pid, refs in lists.items():
        seen = raw[pid] = []
        for n, r in enumerate(refs):
            k = keys_of[pid][n]
            keys = [f"d:{r.get('doi')}"] * ("doi" in r) + [f"a:{r.get('arxiv')}"] * ("arxiv" in r)
            if len(k) >= 16:
                keys.append(f"t:{k}")
            keys += [f"t:{t}" for t in cited[pid].get(str(n), []) if t in long][:1]
            i = add(keys, {f: r.get(f) for f in ("t", "a", "year", "doi", "arxiv")}) if keys else None
            seen.append((r, i))
    for pid, seen in raw.items():
        for r, i in seen:
            if i is not None and works[root(i)]["in"] != pid:
                works[root(i)]["by"].add(pid)
    number, out = {}, []
    for i, w in enumerate(works):               # only works that connect something are listed
        if root(i) == i and (len(w["by"]) > 1 or w["in"] and w["by"]):
            number[i] = len(out)
            out.append({**{k: v for k, v in w.items() if v and k not in ("by", "in")}, "by": sorted(w["by"]), **({"in": w["in"]} if w["in"] else {})})
    return {"works": out, "refs": {pid: [[(f"[{r['n']}] " if r["n"] else "") + r["x"][:380] + ("…" if len(r["x"]) > 380 else ""), number.get(root(i), -1) if i is not None else -1, r["p"]]
                                         for r, i in seen] for pid, seen in raw.items() if seen}}


def _known(lists: dict, titles: list, memo) -> tuple[dict, dict]:
    """The title of each reference as a key, and the documents of the library named inside it. Only new files and new titles are looked at."""
    have, done = memo.recall("cites"), set(json.loads(memo.recall("titles").get("all", "[]")))
    new, now, keys, cited = [t for t in titles if t not in done], {}, {}, {}
    heads: dict = {}
    for t in titles:
        heads.setdefault(t[:22], []).append(t)
    for pid, refs in lists.items():
        d = json.loads(have[pid]) if pid in have else None
        if d is None or len(d["k"]) != len(refs):
            whole = [key(r["x"]) for r in refs]
            d = {"k": [key(r.get("t", "")) for r in refs], "w": "\n".join(whole), "in": {}}
            for n, w in enumerate(whole):
                got = [t for i in range(len(w) - 21) if (h := heads.get(w[i:i + 22])) for t in h if w.startswith(t, i)]
                if got:
                    d["in"][str(n)] = got
            now[pid] = json.dumps(d)
        elif new:
            grown = False
            for t in new:
                at = d["w"].find(t)
                while at >= 0:
                    n = str(d["w"].count("\n", 0, at))
                    if t not in d["in"].setdefault(n, []):
                        d["in"][n].append(t)
                        grown = True
                    at = d["w"].find(t, at + 1)
            if grown:
                now[pid] = json.dumps(d)
        keys[pid], cited[pid] = d["k"], d["in"]
    memo.keep("cites", now)
    if done != set(titles):
        memo.keep("titles", {"all": json.dumps(sorted(set(titles)))})
    return keys, cited
