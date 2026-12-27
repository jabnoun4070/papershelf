"""Cut a document into its exercises, and find the ones that repeat.

An exercise is kept as places on pages, so it can be shown and bound again exactly as it was printed.
"""
from __future__ import annotations

import re
from collections import Counter

from .layout import join_lines
from .metadata import fold

HEAD = re.compile(
    r"^(?P<word>exercices?|exercises?|exo|probl[eè]mes?|problems?|questions?|activit[eé]s?|activity|[eé]tude de cas|case study|manipulation)\s*"
    r"(?:n\s?[°ºo]\.?|#|num[eé]ro)?\s*(?P<num>\d{1,2}(?:\.\d{1,2})?|[IVX]{1,5}|[A-H])?(?![\w'’])\s*(?P<rest>.*)$", re.I)
STEP = re.compile(r"^(?P<num>\d{1,2}|[IVX]{1,4}|[A-H])\s?[.):\-–]\s*(?P<rest>[^\W\d_].*)$")
POINTS = re.compile(r"[\[(]?\s*(?:/\s*)?(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:pts?|points?)\b\.?\s*[\])]?", re.I)
ANSWER = re.compile(r"^(?:solutions?|corrig[eé]s?|corrections?|r[eé]ponses?|answers?|answer key|indications?|[eé]l[eé]ments de (?:r[eé]ponse|correction))\b", re.I)
QUESTION = re.compile(r"^\(?(?:\d{1,2}|[a-z])\s?[.)°]\s*(?=\S|$)")
NAME = re.compile(r"(?<![\w/])(?:[A-Za-z]\w*_\w+|[a-z]+[A-Z]\w*|[A-Z][a-z]+[A-Z]\w*|\w+\.(?:py|java|sql|csv|json|txt|js|cpp|h|xml|ttl))(?!\w)")
DECLARED = re.compile(r"\b(?i:classes?|interface|exception|table|collection|structure|fonction|function|m[eé]thode)\s+(?i:abstraite\s+|abstract\s+|d[eé]riv[eé]es?\s+)?([A-Z][A-Za-z]\w+)")
FUNCTION = re.compile(r"\b(?:fonctions?|function|def|proc[eé]dure|procedure|m[eé]thodes?)\s+(?:\w+\s+)?([a-z]\w{2,})\s*\(", re.I)
COMMON = {"javascript", "mongodb", "couchdb", "postgresql", "mysql", "github", "youtube", "main.py", "tostring", "println", "printf", "scanf", "nullpointerexception", "illegalargumentexception", "illegalstateexception", "arraylist", "hashmap",
          "node.js", "openai", "javafx", "dbpedia", "wikidata", "updateone", "updatemany", "insertone", "insertmany", "findone", "createindex", "deleteone"}


def find_exercises(pages, meta) -> list[dict]:
    """Every exercise with its number, title, points, text and places on the pages."""
    if meta["kind"] in ("Research paper", "Administrative"):
        return []
    heads = _heads(pages, HEAD, "named")
    parts = False
    if not heads and meta["kind"] == "Exercises and exams":
        heads = _steps(pages)
        parts = bool(heads)
    if not heads:
        return []
    beside = {id(a) for h in heads for a in _beside(pages, h)}
    marks = sorted(heads + [m for m in _stops(pages, heads)], key=lambda m: m["at"])
    lines = _ordered(pages)
    where = {id(a): n for n, (_, a) in enumerate(lines)}
    out = []
    for k, h in enumerate(marks):
        if h.get("stop"):
            continue
        start = where[id(h["line"])]
        end = where[id(marks[k + 1]["line"])] if k + 1 < len(marks) else len(lines)
        first = where[id(h["last"])] + (0 if h.get("joined") else 1)
        body = [x for x in lines[first:end] if id(x[1]) not in beside]
        if not body:
            continue
        out.append({"n": h["num"], "word": h["word"], "t": h["title"], "pts": h["pts"], "p": h["page"], **_content(pages, body), "head": [h["page"], round(h["line"].top, 1)], "_a": start, "_b": end})
    if not out:
        return []
    intro = _intro(pages, lines, where[id(heads[0]["line"])], meta)
    if parts:                                   # one problem told in several steps
        body = [x for e in out for x in lines[e["_a"]:e["_b"]]]
        whole = {"n": "", "word": "", "t": meta["title"], "pts": round(sum(e["pts"] or 0 for e in out), 2) or None, "p": out[0]["p"], **_content(pages, (lines[intro["_a"]:intro["_b"]] if intro else []) + body), "head": [out[0]["p"], 0], "whole": len(out), "_a": 0, "_b": 0}
        whole["q"] = len(out)
        out = [whole] + [{**e, "part": True} for e in out]
    elif intro:
        out.insert(0, {**intro, "intro": True})
    _needs(out)
    for i, e in enumerate(out):
        e["i"] = i
        e.pop("_a"), e.pop("_b")
    return out


def _beside(pages, h):
    """The points printed at the right end of the title's own line."""
    a, out = h["line"], []
    for b in pages[h["page"] - 1].lines:
        t = b.text.strip()
        if b is not a and b.x0 > a.x1 - 1 and min(a.bottom, b.bottom) - max(a.top, b.top) > .5 * min(a.bottom - a.top, b.bottom - b.top) and (POINTS.fullmatch(t) or re.fullmatch(r"[\[(]?\s*/\s*\d{1,2}(?:[.,]\d+)?\s*[\])]?", t)):
            out.append(b)
            if h["pts"] is None:
                h["pts"] = float(re.search(r"\d+(?:[.,]\d+)?", t)[0].replace(",", "."))
    return out


def header_place(pages, meta):
    """The printed head of the first page, above its line, to use it again on a new sheet."""
    pg = pages[0]
    title = re.sub(r"\W", "", fold(meta["title"]))[:24]
    for d in sorted(pg.drawings, key=lambda d: d.top):
        if d.kind == "rule" and d.x1 - d.x0 > .6 * pg.width and .04 * pg.height < d.top < .25 * pg.height:
            above = [a for a in pg.lines if a.bottom < d.top + 2]
            if above and not any(re.sub(r"\W", "", fold(a.text)).startswith(title) for a in above):
                return [1, round(d.x0 - 2, 1), 0, round(d.x1 + 2, 1), round(d.bottom + 1.5, 1)]
    return None


def _ordered(pages):
    return [(pg, a) for pg in pages for b in pg.blocks for a in sorted(b.lines, key=lambda a: a.top)]


def _title(rest):
    m = POINTS.search(rest)
    pts = float(m[1].replace(",", ".")) if m else None
    rest = (rest[:m.start()] + rest[m.end():]) if m else rest
    rest = re.sub(r"\s+", " ", re.sub(r"\(\s*\)", "", rest)).strip(" :.-–—|")
    if rest.count("(") != rest.count(")"):
        rest = rest.strip("()")
    return rest, pts


def _heads(pages, pattern, style):
    out = []
    at = 0
    for pg in pages:
        for b in pg.blocks:
            lines = sorted(b.lines, key=lambda a: a.top)
            for n, a in enumerate(lines):
                at += 1
                m = pattern.match(a.text.strip())
                if not m or re.search(r"\.{4,}|…{2,}", a.text):         # not a line of the table of contents
                    continue
                num, rest = m["num"] or "", m["rest"].strip()
                word = m["word"].lower()
                strong = a.bold or a.size > 1.08 * pg.base or a.words[0].bold or a.text.isupper()
                if not num and not (strong and (not rest or rest[0] in ":.-–—(")):
                    continue
                if rest and rest[0].islower() and not strong:            # "Exercice 3 montre que …"
                    continue
                if not strong and not re.match(r"^$|^[:.\-–—(]", rest):
                    continue
                if word.startswith("question") and not strong:
                    continue
                left = min((x.x0 for x in pg.lines if x.col == a.col and len(x.text) > 12), default=a.x0)
                if a.x0 > left + 60 and not strong:
                    continue
                last = a
                if strong and n + 1 < len(lines) and lines[n + 1].bold and a.bold and lines[n + 1].size > .95 * a.size and not pattern.match(lines[n + 1].text) and b.kind == "heading":
                    last = lines[n + 1]
                    rest += " " + last.text
                title, pts = _title(rest)
                # "Question 1. Soit f …": the task starts on the same line, so the line belongs to it.
                joined = len(rest) > 25 and (a.words[0].bold and not a.words[-1].bold and not (rest[0] in ":–—" and len(rest) < 90) or not strong and len(rest) > 80)
                if joined:
                    title = ""
                out.append({"at": at, "line": a, "last": last, "joined": joined, "page": pg.number, "num": num, "word": m["word"].capitalize(), "title": title[:160], "pts": pts, "size": a.size, "strong": strong})
    if len({h["word"][:4].lower() for h in out}) > 1:                       # "Exercice" holds "Question", not the other way
        main = next((w for w in ("exer", "exo", "prob", "acti", "etud", "étud", "case", "mani") if any(h["word"].lower().startswith(w) for h in out)), None)
        if main:
            out = [h for h in out if not h["word"].lower().startswith("quest")]
    return out


def _steps(pages):
    """Titles such as "1. Interface Inscrivable (1 pt)" that follow each other."""
    found, at = [], 0
    for pg in pages:
        for b in pg.blocks:
            for a in sorted(b.lines, key=lambda a: a.top):
                at += 1
                m = STEP.match(a.text.strip())
                if m and (a.bold or a.size > 1.08 * pg.base) and len(a.text) < 130:
                    title, pts = _title(m["rest"])
                    found.append({"at": at, "line": a, "last": a, "page": pg.number, "num": m["num"], "word": "", "title": title[:160], "pts": pts, "size": a.size, "strong": True})
    best: list = []
    for size in {round(f["size"], 1) for f in found}:
        run, want = [], 1
        for f in (f for f in found if abs(f["size"] - size) < .3):
            if f["num"] in (str(want), _roman(want), chr(64 + want)):
                run.append(f)
                want += 1
        if len(run) > 1 and (not best or (round(size), len(run)) > (round(best[0]["size"]), len(best))):
            best = run
    return best if len(best) >= 2 else []


def _roman(n):
    return ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"][n] if n < 13 else "?"


def _stops(pages, heads):
    """Places where an exercise ends without another one: a solution, or a larger title."""
    taken = {id(h["line"]) for h in heads} | {id(h["last"]) for h in heads}
    size = sorted(h["size"] for h in heads)[len(heads) // 2]
    out, at = [], 0
    for pg in pages:
        for b in pg.blocks:
            for a in sorted(b.lines, key=lambda a: a.top):
                at += 1
                if id(a) in taken:
                    continue
                t = a.text.strip()
                strong = a.bold or a.size > 1.08 * pg.base
                if strong and (ANSWER.match(t) and len(t) < 60 or b.kind == "heading" and a.size > size + .6 and len(t) > 3):
                    out.append({"at": at, "line": a, "stop": True})
    return out


def _content(pages, body) -> dict:
    """The text and the places of some lines, page by page and column by column."""
    places, order = {}, []
    for pg, a in body:
        k = (pg.number, a.col if pg.gutter and a.col else 0)
        if k not in places:
            places[k] = [a.x0, a.top, a.x1, a.bottom]
            order.append(k)
        q = places[k]
        q[0], q[1], q[2], q[3] = min(q[0], a.x0), min(q[1], a.top), max(q[2], a.x1), max(q[3], a.bottom)
    segs = []
    for k in order:
        pg, q = pages[k[0] - 1], places[k]
        inside = {id(a) for p, a in body if p is pg}
        others = [a for a in pg.lines if id(a) not in inside and (not k[1] or a.col in (0, k[1]))]
        top = max([a.bottom for a in others if a.bottom <= q[1] + 3] + [pg.head, 0])        # nothing of the neighbours is taken
        low = min([a.top for a in others if a.top >= q[3] - 3] + [pg.foot, pg.height])
        for _ in range(3):                      # frames and pictures that belong to these lines
            for d in pg.drawings:
                if d.x1 < q[0] - 12 or d.x0 > q[2] + 12 or d.kind == "rule" and d.top > q[3] + 14:
                    continue
                if d.top < q[3] + (10 if d.kind != "image" else 30) and d.bottom > q[1] - 8 and d.bottom - d.top < .8 * pg.height:
                    q[0], q[1], q[2], q[3] = min(q[0], d.x0), min(q[1], max(d.top, top)), max(q[2], d.x1), max(q[3], min(d.bottom, low))
        segs.append([k[0], round(max(0, q[0] - 3), 1), round(max(top, q[1] - 3), 1), round(min(pg.width, q[2] + 3), 1), round(min(low, q[3] + 4), 1)])
    paras, last = [], None
    for pg, a in body:
        if last is not None and a.top - last.bottom < .6 * a.size and a.top > last.top and not QUESTION.match(a.text):
            paras[-1].append(a.text)
        else:
            paras.append([a.text])
        last = a
    text = "\n".join(join_lines(p) for p in paras)
    left = sorted(a.x0 for _, a in body)[0]
    numbered = {m[0].strip(" .)(°") for _, a in body if a.x0 < left + 14 and (m := QUESTION.match(a.text))}
    return {"x": text[:9000], "seg": segs, "q": len(numbered)}


def _intro(pages, lines, end, meta):
    """The story or the instructions between the title of the document and its first exercise."""
    title = re.sub(r"\W", "", fold(meta["title"]))
    start = 0
    for n in range(end):
        t = re.sub(r"\W", "", fold(lines[n][1].text))
        if len(t) > 4 and (t in title or title in t) and lines[n][1].size > lines[n][0].base:
            start = n + 1
    if not start:
        return None
    while start < end and lines[start][1].bold and lines[start][1].size > 1.08 * lines[start][0].base:
        start += 1
    body = lines[start:end]
    if sum(len(a.text) for _, a in body) < 60:
        return None
    return {"n": "", "word": "", "t": "", "pts": None, "p": body[0][0].number, **_content(pages, body), "head": [body[0][0].number, round(body[0][1].top, 1)], "_a": start, "_b": end}


def names(text) -> set:
    """Names a program or a table gives to things."""
    t = re.sub(r"\s*([_.])\s*(?=\w)", r"\1", re.sub(r"https?:\S+", " ", text))
    return {n for n in NAME.findall(t) if fold(n) not in COMMON and len(n) > 3 and not n.startswith("_")} | set(DECLARED.findall(t)) | {n for n in FUNCTION.findall(t) if fold(n) not in COMMON and n not in ("main", "init", "print")}


def _needs(items):
    """Names used by an exercise that an earlier one introduced: {position of the earlier one: [names]}"""
    first: dict = {}
    for k, e in enumerate(items):
        if e.get("whole"):
            continue
        text = e["t"] + "\n" + e["x"]
        found = names(text)
        present = set(re.findall(r"\w+", text))
        found |= {n for n in first if n in present}
        need: dict = {}
        for n in sorted(found):
            if n in first:
                need.setdefault(first[n], []).append(n)
            else:
                first[n] = k
        if need:
            e["needs"] = [[j, v[:6]] for j, v in sorted(need.items())]


def editable(pdf, segs) -> str:
    """The text of an exercise in a form that can be changed: paragraphs, and code between ``` lines."""
    from .layout import read_page
    out, para, code = [], "", False

    def close():
        nonlocal para
        if para:
            out.append(para)
        para = ""
    for n, x0, t, x1, b in segs:
        words = [w for a in read_page(pdf, n - 1).lines for w in a.words if x0 <= (w.x0 + w.x1) / 2 <= x1 and t <= (w.top + w.bottom) / 2 <= b]
        rows: list = []
        for w in sorted(words, key=lambda w: ((w.top + w.bottom) / 2, w.x0)):
            mid = (w.top + w.bottom) / 2
            big = max(rows[-1], key=lambda q: q.size) if rows else None
            if big and big.top + .2 * big.size < mid < big.bottom - .1 * big.size:
                rows[-1].append(w)
            else:
                rows.append([w])
        last = None
        starts = []
        for r in rows:
            r.sort(key=lambda w: w.x0)
            size = max(w.size for w in r)
            n_all = sum(len(w.text) for w in r)
            mono = sum(w.look.count("c") + w.look.count("C") for w in r) > .8 * n_all
            line, end = "", None
            cw = .6 * size
            for w in r:
                gap = w.x0 - end if end is not None else 0
                n_space = min(40, round(gap / cw - .3)) if mono else 0 if gap < .16 * size else 1 if gap < 2 * size else min(40, round(gap / cw))
                line += (" " * max(0, n_space) if end is not None else "") + w.text
                end = w.x1
            starts.append(r[0].x0)
            if mono and (code or len(r) > 1 or r[0].x0 > x0 + 15):
                if not code:
                    close()
                    out.append("```")
                    code, left = True, r[0].x0
                    left = min(q[0].x0 for q in (sorted(z, key=lambda w: w.x0) for z in rows[rows.index(r):rows.index(r) + 12]) if q[0].look[:1] in "cC")
                out.append(" " * max(0, round((r[0].x0 - left) / cw)) + line)
                last = r[0]
                continue
            if code:
                out.append("```")
                code = False
            new = last is None or QUESTION.match(line) or r[0].bottom - last.bottom > 1.65 * size
            if new:
                close()
                para = line
            else:
                para = join_lines([para, line])
            last = r[0]
        close()
    close()
    if code:
        out.append("```")
    return re.sub(r"(?m)^(\(?\w{1,2}) ([.)])", r"\1\2", "\n".join(out))


# ------------------------------------------------------------------ repeats

def _bag(e):
    return re.findall(r"[a-z]+|\d+", fold(e["t"] + " " + e["x"]))


def _grams(w, n):
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def compare(items: list[dict], memo=None) -> dict:
    """{id: [[other id, "same" | "story" | "near", score]]}

    same: nearly the same words. story: the same task told with other names. near: the same subject.
    """
    import json

    import numpy as np

    from .store import NoMemo
    memo = memo or NoMemo()
    items = [e for e in items if not e.get("intro") and len(e["x"]) > 60]
    if len(items) < 2:
        return {}
    bags, new = memo.recall("bag"), {}          # the words of an exercise, counted once
    word, rows, terms, times, ids = {}, [], [], [], [e["id"] for e in items]
    for e in items:
        if e["id"] not in bags:
            w = _bag(e)
            bags[e["id"]] = new[e["id"]] = json.dumps([len(_grams(w, 3)), Counter(w)])
        c = {w: n for w, n in json.loads(bags[e["id"]])[1].items() if len(w) > 3 and not w.isdigit()}
        rows.append(len(c))
        terms += [word.setdefault(w, len(word)) for w in c]
        times += c.values()
    memo.keep("bag", new)
    size_of = {i: json.loads(bags[i])[0] for i in ids}
    n = len(items)
    # Words found in most exercises carry the shape of the task, the others its story.
    row, term = np.repeat(np.arange(n), rows), np.array(terms, np.int64)
    freq = np.bincount(term, minlength=len(word))
    val = (1 + np.log(np.array(times, float))) * np.log(1 + n / freq[term])
    s = np.sqrt(np.bincount(row, val ** 2, n))
    s[s == 0] = 1
    val = val / s[row]
    o = np.argsort(term, kind="stable")
    pd, pv = row[o], val[o]
    first = np.r_[0, np.cumsum(freq)]
    rare, ends = freq <= max(6, .5 * n), np.r_[0, np.cumsum(rows)]
    full = np.zeros(len(word))
    share_, newshare, text, grams = memo.recall("share"), {}, {e["id"]: e for e in items}, {}

    def share(a, b):
        k = f"{min(a, b)}|{max(a, b)}"
        if k not in share_:
            for i in (a, b):
                if i not in grams:
                    if len(grams) > 4000:
                        grams.clear()
                    grams[i] = _grams(_bag(text[i]), 3)
            share_[k] = newshare[k] = round(len(grams[a] & grams[b]) / (min(len(grams[a]), len(grams[b])) or 1), 4)
        return share_[k]
    out: dict = {}
    for x, a in enumerate(ids):
        k, v = term[ends[x]:ends[x + 1]], val[ends[x]:ends[x + 1]]
        r = rare[k]
        size = freq[k[r]]
        if not size.sum():
            continue
        at = np.repeat(first[k[r]] - np.r_[0, np.cumsum(size)[:-1]], size) + np.arange(size.sum())
        near = np.bincount(pd[at], pv[at] * np.repeat(v[r], size), n)
        near[x] = 0
        best = np.argpartition(-near, min(25, n - 1))[:25]
        best = best[np.argsort(-near[best], kind="stable")]
        full[k] = v
        A, got = items[x], []
        for y in best.tolist():
            if near[y] <= .02:
                break
            B, b = items[y], ids[y]
            if bool(A.get("whole")) != bool(B.get("whole")) and (A["doc"] == B["doc"] or A.get("part") or B.get("part")):
                continue
            small, large = min(size_of[a], size_of[b]) or 1, max(size_of[a], size_of[b]) or 1
            alike = share(a, b) if small > .35 * large else 0
            cos = float(full[term[ends[y]:ends[y + 1]]] @ val[ends[y]:ends[y + 1]])
            if alike > .55:
                got.append([b, "same", round(alike, 2)])
            elif A["doc"] != B["doc"] and alike > .15 and small > .5 * large:
                got.append([b, "story", round(alike, 2)])
            elif A["doc"] != B["doc"] and cos > .2:
                got.append([b, "near", round(cos, 2)])
        full[k] = 0
        got.sort(key=lambda r: ({"same": 0, "story": 1, "near": 2}[r[1]], -r[2]))
        if got:
            out[a] = got[:6]
    memo.keep("share", newshare)
    return out
