"""Tie files together: copies, versions, sources, projects."""
from __future__ import annotations

import difflib
import json
import re
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from .metadata import fold
from .store import NoMemo

DULL = re.compile(r"^(nouveau dossier|new folder|sans titre|untitled|download(s|ed)?|t[eé]l[eé]chargements?|desktop|bureau|documents?|divers|misc|temp|tmp|autres?|others?|files?|fichiers?|data|src|img|images?|pictures?|old|backup|archive|copie|copy|docs?|\d+)( ?\(?\d+\)?)?$", re.I)
MARK = re.compile(r"(?:[\s_.-]+|(?<=\d))(?:v(?:ersion)?[\s_.-]?\d+(?:\.\d+)*|final(?:e|_?version)?|vf|draft|brouillon|rev(?:ision)?\d*|copie?|copy|old|ancien|new|nouveau|corrected|corrig[eé]e?|updated?|bis|clean|last|latest|vrai|ok)(?=$|[\s_.-])|\s*\(\d+\)|\s-\s(?:copie|copy)(?:\s\(\d+\))?|[\s_-]*20\d\d[-_]?\d\d[-_]?\d\d(?:[-_]?\d{4,6})?", re.I)
ANSWER = re.compile(r"corrig|solution|answer|correction|reponse", re.I)
SUPPORT = {".sty", ".cls", ".bst", ".spl", ".aux", ".log", ".toc", ".out", ".bbl", ".blg", ".fls", ".synctex", ".eps", ".conf", ".ini", ".cfg", ".lock", ".gitignore", ".yml", ".yaml", ".toml", ".properties", ".env", ".map", ".class", ".pyc", ".o", ".editorconfig"}
IGNORE_WORDS = {"copy", "final", "file", "new", "the", "and", "for", "des", "les", "une", "png", "pdf", "test", "results", "data", "tp", "td", "cours", "version", "doc", "document", "image", "capture", "ecran", "screenshot", "whatsapp", "complet", "guide", "review", "paper", "article", "format"}


def stem(file: str) -> str:
    """The name of a file without its version marks."""
    t = Path(file).stem
    for _ in range(4):
        n = MARK.sub("", t)
        if n == t or not re.search(r"\w{2}", n):
            break
        t = n
    return re.sub(r"[\W_]+", " ", fold(t)).strip()


def name_words(file):
    t = re.sub(r"(?<=[a-zà-ÿ])(?=[A-Z])", " ", Path(file).stem)
    return [w for w in re.split(r"[\W_]+", fold(t)) if w]


def helpers(files: list[str], known) -> dict:
    """Small technical files that belong to another one: file -> its owner. known(file) gives its family."""
    by = defaultdict(list)
    for f in files:
        by[str(Path(f).parent)].append(f)
    out = {}
    for folder, fs in by.items():
        tex = [f for f in fs if known(f) == "latex"]
        code = [f for f in fs if known(f) in ("code", "notebook")]
        docs = [f for f in fs if known(f) in ("pdf", "word", "slides")]
        for f in fs:
            ext, low = Path(f).suffix.lower() or Path(f).name.lower(), Path(f).name.lower()
            owner = None
            if tex and f not in tex and (ext in SUPPORT or known(f) in ("postscript", "empty") or ext == ".pdf" and any(Path(g).stem == Path(f).stem and g != f and Path(g).suffix.lower() == ".eps" for g in fs) or re.match(r"readme|elsdoc|manifest", low)):
                owner = max(tex, key=lambda t: "documentclass" in t or 1)
            elif not tex and (ext in SUPPORT or low in (".env", "requirements.txt", "package-lock.json", "license", "makefile", "dockerfile")) and known(f) not in ("postscript",) and (docs or code):
                owner = next((d for d in docs if re.search(r"enonce|sujet|tp|readme", d, re.I)), None) or (docs + code)[0]
            if owner and owner != f:
                out[f] = owner
    return out


def shingles(text, n=4):
    """Every run of n words, as numbers that are the same in every session."""
    w = [x.encode("utf-8", "ignore") for x in re.findall(r"\w+", fold(text))]
    return {zlib.crc32(b" ".join(w[i:i + n])) for i in range(max(len(w) - n + 1, 1))} if w else set()


SKETCH = 400


def sketch(sh: set) -> bytes:
    """The smallest numbers of a text: two texts share about as much of these as of the whole."""
    a = np.fromiter(sh, np.uint32, len(sh))
    return len(sh).to_bytes(4, "little") + (np.partition(a, SKETCH)[:SKETCH] if len(a) > SKETCH else a).tobytes()


def _about(a: bytes, b: bytes) -> float:
    """How much two texts share, from their sketches: exact for short texts, within a few hundredths for long ones."""
    x, y = np.frombuffer(a[4:], np.uint32), np.frombuffer(b[4:], np.uint32)
    both = np.union1d(x, y)
    if max(int.from_bytes(a[:4], "little"), int.from_bytes(b[:4], "little")) > SKETCH:
        both = both[:SKETCH]
    return float((np.isin(both, x) & np.isin(both, y)).mean())


class Texts:
    """The words of documents, read only when two of them have to be compared. Each pair is compared once."""

    def __init__(self, text, memo, sk):
        self.text, self.memo, self.sk, self.last = text, memo, sk, {}
        self.pair, self.diff, self.new, self.newdiff = memo.recall("pair"), memo.recall("diff"), {}, {}

    def grams(self, i):
        if i not in self.last:
            if len(self.last) > 60:
                self.last.pop(next(iter(self.last)))
            self.last[i] = shingles(self.text(i))
        return self.last[i]

    def score(self, a, b) -> float:
        k = f"{min(a, b)}|{max(a, b)}"
        if k not in self.pair:
            s = _about(self.sk[a], self.sk[b])
            if s > .3 and max(int.from_bytes(self.sk[i][:4], "little") for i in (a, b)) > SKETCH:
                s = compare(self.grams(a), self.grams(b))
            self.pair[k] = self.new[k] = round(s, 4)
        return self.pair[k]

    def changes(self, old, new) -> dict:
        k = f"{old}|{new}"
        if k not in self.diff:
            self.diff[k] = self.newdiff[k] = json.dumps(changes(self.text(old), self.text(new)))
        return json.loads(self.diff[k])

    def save(self):
        self.memo.keep("pair", self.new)
        self.memo.keep("diff", self.newdiff)


def _candidates(ids, sk) -> set:
    """Pairs of documents that share enough of their smallest numbers to be worth comparing."""
    arr = [np.frombuffer(sk[i][4:], np.uint32) for i in ids]
    size = np.array([len(a) for a in arr], np.int64)
    if not len(ids) or not size.sum():
        return set()
    h, d = np.concatenate(arr), np.repeat(np.arange(len(ids), dtype=np.int64), size)
    o = np.argsort(h, kind="stable")
    h, d = h[o], d[o]
    start = np.flatnonzero(np.r_[True, h[1:] != h[:-1]])
    count = np.diff(np.r_[start, len(h)])
    keep = np.repeat((count > 1) & (count < 60), count)     # what everybody writes says nothing
    h, d, found = h[keep], d[keep], []
    for k in range(1, int(count[(count > 1) & (count < 60)].max(initial=1))):
        same = h[k:] == h[:-k]
        if not same.any():
            break
        found.append(d[:-k][same] * len(ids) + d[k:][same])
    if not found:
        return set()
    key, n = np.unique(np.concatenate(found), return_counts=True)
    a, b = key // len(ids), key % len(ids)
    good = (a != b) & (n >= np.maximum(1, .06 * np.minimum(size[a], size[b])))
    return {(ids[x], ids[y]) for x, y in zip(a[good].tolist(), b[good].tolist())}


def compare(a, b):
    """How much two texts share, from 0 to 1."""
    return len(a & b) / len(a | b) if a and b else 0.0


def changes(old: str, new: str, most=10):
    """Lines that were added and removed."""
    def cut(t):
        out = []
        for x in re.split(r"(?<=[.!?:;])\s+|\n+", t):
            x = re.sub(r"\s+", " ", x).strip()
            if len(x) > 3:
                out.append(x)
        return out[:4000]
    a, b = cut(old), cut(new)
    key = lambda x: re.sub(r"\W", "", fold(x))
    ka, kb = Counter(map(key, a)), Counter(map(key, b))
    add = [x for x in b if key(x) and not ka[key(x)]]
    gone = [x for x in a if key(x) and not kb[key(x)]]
    pairs = []
    for x in add[:60]:
        m = difflib.get_close_matches(x, gone, 1, .72)
        if m:
            pairs.append([m[0][:240], x[:240]])
            gone.remove(m[0])
    changed = {p[1] for p in pairs}
    add = [x for x in add if x[:240] not in changed]
    return {"changed": pairs[:most], "added": [x[:240] for x in add[:most]], "removed": [x[:240] for x in gone[:most]], "n": [len(pairs), len(add), len(gone)]}


def look(path):
    """A small fingerprint of a picture. Nearly equal pictures have nearly equal ones."""
    from PIL import Image
    with Image.open(path) as im:
        g = im.convert("L").resize((9, 8), Image.BOX)
    p = list(g.getdata())
    return sum((p[r * 9 + c] > p[r * 9 + c + 1]) << (r * 8 + c) for r in range(8) for c in range(8))


def group(papers: list, text, memo=None) -> dict:
    """Find versions, links and projects. text(id) gives the words of a document.

    Changes the papers: edition_of, editions, project. Returns the links between them.
    """
    P = {m["id"]: m for m in papers}
    memo = memo or NoMemo()
    sk = memo.recall("sketch")
    fresh = {i: sketch(shingles(text(i))) for i in P if i not in sk}
    memo.keep("sketch", fresh)
    sk |= fresh
    texts = Texts(text, memo, sk)
    size = {i: int.from_bytes(sk[i][:4], "little") for i in P}
    when = lambda m: (m.get("changed") or 0)
    for m in papers:
        m.pop("edition_of", None), m.pop("editions", None)
    # ---- versions: one document under several names
    pairs = []
    ids = [m["id"] for m in papers if not m.get("private")]
    names, titles = {i: stem(P[i]["file"]) for i in ids}, {i: fold(P[i]["title"]) for i in ids}
    share = _candidates(ids, sk)
    for by in (names, titles):                  # and those with the same name or title
        some = defaultdict(list)
        for i in ids:
            some[by[i]].append(i)
        share |= {(a, b) for g in some.values() if 1 < len(g) < 60 for k, a in enumerate(g) for b in g[:k]}
    order = {i: n for n, i in enumerate(ids)}
    for a, b in sorted({(a, b) if order[a] > order[b] else (b, a) for a, b in share if a != b}, key=lambda p: (order[p[0]], order[p[1]])):
        A, B = P[a], P[b]
        if A["kind"] == B["kind"] == "Picture" or bool(ANSWER.search(A["file"])) != bool(ANSWER.search(B["file"])) or A.get("bound") or B.get("bound"):
            continue                            # a corrected exam is not a version of the exam
        la, lb = size[a], size[b]
        if min(la, lb) < 12 or min(la, lb) < .3 * max(la, lb):
            continue
        s = texts.score(a, b)
        same = names[a] == names[b] and len(names[a]) > 3
        title = titles[a] == titles[b] and len(A["title"]) > 14
        digits = re.findall(r"\d+", names[a]) != re.findall(r"\d+", names[b])
        if s > .9 or (same or title and not digits) and s > .4 or s > .75 and not digits:
            pairs.append((a, b, s))
    pairs += _alike([P[i] for i in ids if P[i]["kind"] == "Picture" and P[i].get("look") is not None and P[i].get("size")])
    lead = {i: i for i in P}

    def root(i):
        while lead[i] != i:
            i = lead[i]
        return i
    for a, b, _ in sorted(pairs, key=lambda p: -p[2]):
        ra, rb = root(a), root(b)
        if ra != rb:
            lead[ra] = rb
    sets = defaultdict(list)
    for i in P:
        sets[root(i)].append(i)
    order = {"pdf": 0}
    for g in sets.values():
        if len(g) < 2:
            continue
        g.sort(key=lambda i: ("missing" in P[i], -(P[i].get("size") or [0])[0], -_rank(P[i]["file"]), -when(P[i]), order.get(Path(P[i]["file"]).suffix.lower()[1:], 1), len(P[i]["file"])))
        first = g[0]
        P[first]["editions"] = []
        for o in g[1:]:
            P[o]["edition_of"] = first
            s = texts.score(first, o) if P[first]["kind"] != "Picture" else 1
            P[first]["editions"].append({"id": o, "file": P[o]["file"], "alike": round(s, 3), "what": P[o].get("what", "PDF"), "diff": texts.changes(o, first) if s < .995 else None})
    texts.save()
    # ---- links: a file that names another one
    byname = defaultdict(list)
    for m in papers:
        n = Path(m["file"]).name.lower()
        byname[n].append(m["id"])
        byname["~" + Path(n).stem].append(m["id"])
    links = {}

    def tie(a, b, why, power):
        a, b = P[a].get("edition_of", a), P[b].get("edition_of", b)
        if a != b and P[a] and (a, b) not in links and (b, a) not in links:
            links[a, b] = (why, power)
    for m in papers:
        here = str(Path(m["file"]).parent)
        for u in m.get("uses") or []:
            got = byname.get(u.lower()) or (byname.get("~" + u.lower()) if "." not in u and len(u) > 5 else None) or []
            got = [g for g in got if g != m["id"]]
            if len(got) > 1:                    # the nearest one
                named = {x.lower() for x in m["uses"]}
                chest = lambda g: P[g].get("inside") in P and bool({Path(P[P[g]["inside"]]["file"]).name.lower(), Path(P[P[g]["inside"]]["file"]).stem.lower()} & named)
                got.sort(key=lambda g: (not chest(g), str(Path(P[g]["file"]).parent) != here, -len(_common(P[g]["file"], m["file"]))))
            if got:
                tie(m["id"], got[0], "uses", 3)
        if m.get("inside"):
            tie(m["id"], m["inside"], "inside", 4)
    solid = [m for m in papers if not m.get("edition_of")]
    # ---- an exercise and its answer
    words = {m["id"]: name_words(m["file"]) for m in solid}
    where = defaultdict(dict)                   # word of a name -> the files that have it, in order
    for n, o in enumerate(solid):
        if not ANSWER.search(Path(o["file"]).name):
            for w in words[o["id"]]:
                if w not in ("enonce", "sujet", "exam"):
                    where[w][n] = True
    for m in solid:
        if ANSWER.search(Path(m["file"]).name):
            base = [w for w in words[m["id"]] if not ANSWER.search(w)]
            if len("".join(base)) < 3 or len(set(base)) != len(base):
                continue
            both = sorted(set.intersection(*(set(where.get(w, ())) for w in base)))
            best = max((o for o in (solid[n] for n in both) if Path(o["file"]).suffix == Path(m["file"]).suffix), key=lambda o: (len(_common(o["file"], m["file"])), -len(words[o["id"]])), default=None)
            if best:
                tie(m["id"], best["id"], "answers", 3)
    # ---- projects: a named folder, the links, and names that match
    for m in papers:
        o = P[m["inside"]] if m.get("inside") in P else m
        parts = list(Path(o.get("folder") or "").parts) if Path(o["file"]).is_absolute() else list(Path(o["file"]).parts[:-1])      # from another folder: its name and what lies in it, not the disk
        m["project"] = next((p for p in parts if not DULL.match(p)), "")
    rare = Counter(w for m in solid for w in set(words[m["id"]]))
    homes = defaultdict(list)
    for m in solid:
        if m["project"]:
            homes[m["project"]].append(m)
    inside, called, place = defaultdict(set), defaultdict(set), {}     # word -> files of a project, word -> projects
    for n, (h, ms) in enumerate(homes.items()):
        for w in name_words(h + ".x"):
            called[w].add(h)
        for o in ms:
            place[o["id"]] = h
            for w in words[o["id"]]:
                inside[w].add(o["id"])
    turn = {h: n for n, h in enumerate(homes)}
    for m in solid:
        if m["project"] or m.get("private") or m["kind"] == "Picture":
            continue
        mine = {w: 1 + (bool(re.search(r"\d", w)) and bool(re.search(r"[a-z]", w)) and len(w) > 3) for w in words[m["id"]]
                if w not in IGNORE_WORDS and len(w) > 2 and rare[w] < .25 * len(solid) + 2 and not re.fullmatch(r"(19|20)?\d+", w)}
        score = Counter()                       # each file of a project, and the project by its name alone
        for w, v in mine.items():
            for o in inside.get(w, ()):
                score[o] += v
            for h in called.get(w, ()):
                score["~" + h] += v
                for o in homes[h]:
                    if o["id"] not in inside.get(w, ()):
                        score[o["id"]] += v
        best = max(((s, -turn[place[o] if o in place else o[1:]]) for o, s in score.items()), default=(0, 0))
        if best[0] >= 2:
            m["project"], m["placed"] = list(homes)[-best[1]], True
    par = {m["id"]: m["id"] for m in solid}

    def top(i):
        while par[i] != i:
            i = par[i]
        return i
    for (a, b), (_, power) in links.items():
        if a in par and b in par and power >= 3:
            if P[a]["project"] and not P[b]["project"]:
                P[b]["project"] = P[a]["project"]
            elif P[b]["project"] and not P[a]["project"]:
                P[a]["project"] = P[b]["project"]
            elif not P[a]["project"]:
                par[top(a)] = top(b)
    code = defaultdict(list)                    # names that share a mark of their own, such as tier2_form and tier2_rows
    for m in solid:
        if not m["project"] and not m.get("inside") and not m.get("private"):
            for w in set(words[m["id"]]):
                if re.fullmatch(r"(?=.*\d)(?=.*[a-z]{2})\w{4,}", w) and not re.fullmatch(r"[0-9a-f]{6,}|v\d+", w):
                    code[w].append(m["id"])
    for ids_ in code.values():
        for a in ids_[1:] if len(ids_) < 9 else []:
            par[top(a)] = top(ids_[0])
    loose = defaultdict(list)
    for m in solid:
        if not m["project"]:
            loose[top(m["id"])].append(m)
    for ms in loose.values():
        if len(ms) > 1:
            head = max(ms, key=lambda m: (2 * m.get("lang", "").endswith("notebook") + (m["kind"] in ("Research paper", "Document", "Archive")) - 3 * bool(m.get("inside")), len(m.get("abstract") or "")))
            for m in ms:
                m["project"] = head["title"] if len(head["title"]) < 48 else head["title"][:46].rsplit(" ", 1)[0] + "…"
    size = Counter(m["project"] for m in solid if m["project"])
    for m in papers:
        if m["project"] and size[m["project"]] < 2:
            m["project"] = ""
        elif not m["project"] or "_" in m["project"]:
            m["project"] = m["project"].replace("_", " ")
    return {"ties": [[a, b, why] for (a, b), (why, _) in links.items()]}


def _alike(pics) -> list:
    """Pictures that look the same: their fingerprints differ by two signs at most."""
    if len(pics) < 2:
        return []
    look = np.array([m["look"] for m in pics], np.uint64)
    bits = np.unpackbits(np.arange(256, dtype=np.uint8)[:, None], axis=1).sum(1).astype(np.uint8)
    out = []
    for k in range(1, len(pics)):
        n = bits[(look[:k] ^ look[k]).view(np.uint8).reshape(-1, 8)].sum(1)
        for j in np.flatnonzero(n <= 2).tolist():
            A, B = pics[k], pics[j]
            if abs(A["size"][0] / A["size"][1] - B["size"][0] / B["size"][1]) < .03 and len(set(bin(A["look"]))) > 2:
                out.append((A["id"], B["id"], 1.0))
    return out


def _rank(file):
    """Later versions come first."""
    n = Path(file).stem
    v = re.search(r"(?:^|[\s_.-])v(?:ersion)?[\s_.-]?(\d+(?:\.\d+)?)", n, re.I)
    return (float(v[1]) if v else 0) + (50 if re.search(r"final|vf\b", n, re.I) else 0) - (100 if re.search(r"\bold\b|ancien|draft|brouillon", n.replace("_", " "), re.I) else 0) - (.5 if re.search(r"\(\d+\)|copie|copy", n, re.I) else 0)


def _shared(a, b):
    b = set(b)
    return [w for w in dict.fromkeys(a) if w in b]


def _common(a, b):
    out = []
    for x, y in zip(Path(a).parts[:-1], Path(b).parts[:-1]):
        if x != y:
            break
        out.append(x)
    return out


def settle(papers, ties):
    """Give a subject to data, pictures and archives from the documents they belong to."""
    P = {m["id"]: m for m in papers}
    near = defaultdict(list)
    for a, b, _ in ties:
        near[a].append(b)
        near[b].append(a)
    by = defaultdict(Counter)
    for m in papers:
        if m.get("project") and m["subject"] not in ("Unsorted", "Private"):
            by[m["project"]][m["subject"]] += 1
    for m in papers:
        if m["subject"] == "Unsorted" or m["kind"] in ("Data", "Archive") and m.get("subject_sure", 0) < .5:
            around = Counter(P[i]["subject"] for i in near[m["id"]] if i in P and P[i]["subject"] not in ("Unsorted", "Private")) or by.get(m.get("project") or "?")
            if around:
                m["subject"] = around.most_common(1)[0][0]


def report(papers, total, spare, odd=None) -> dict:
    """What the library noticed, for the page of the librarian."""
    pdfs = {str(Path(m["file"]).with_suffix("")): m for m in reversed(papers) if m.get("what") == "PDF" and Path(m["file"]).suffix}
    books = [m for m in papers if not m.get("edition_of")]
    notes = []

    def add(kind, text, ids=()):
        notes.append({"k": kind, "t": text, "ids": list(ids)})
    for m in books:
        if m.get("private"):
            add("private", f"{Path(m['file']).name} looks like {m['private']}. It is on the private shelf, its content is not in the search, and it is never published.", [m["id"]])
    for m in papers:
        for text, page, _ in (odd or {}).get(m["id"], ()):
            add("check", f"{m['title'][:80]}, page {page}: {text}", [m["id"]])
        if m.get("odd"):
            add("check", f"{Path(m['file']).name}: {m['odd']}", [m["id"]])
        if (m.get("what") == "LaTeX source"):   # the source and the PDF beside it should tell the same story
            q = pdfs.get(str(Path(m["file"]).with_suffix("")))
            if q and q["id"] != m.get("edition_of") and m["id"] != q.get("edition_of") and fold(q["title"])[:30] != fold(m["title"])[:30]:
                add("check", f"{Path(q['file']).name} was not made from {Path(m['file']).name}: the PDF is titled “{q['title'][:80]}”, the source “{m['title'][:80]}”.", [q["id"], m["id"]])
        if m.get("kind") == "Unknown" and m.get("abstract", "").startswith("This file is empty"):
            add("check", f"{m['file']} is empty.", [m["id"]])
    same = [m for m in papers if m.get("copies")]
    if same:
        n, size = sum(len(m["copies"]) for m in same), sum(len(m["copies"]) * m.get("stored", 0) for m in same)
        add("copies", f"{n} file{'s are exact copies' if n > 1 else ' is an exact copy'} of another one, {size / 1e6:.1f} MB in all. They share one book.", [m["id"] for m in same])
    vers = [m for m in books if m.get("editions")]
    if vers:
        n = sum(len(m["editions"]) for m in vers)
        add("versions", f"{n} other version{'s' if n > 1 else ''} of {len(vers)} document{'s' if len(vers) > 1 else ''}. Each book shows what changed.", [m["id"] for m in vers])
    moved = [m for m in books if m.get("placed")]
    if moved:
        add("placed", f"{len(moved)} loose file{'s' if len(moved) > 1 else ''} joined the project {'they belong' if len(moved) > 1 else 'it belongs'} to.", [m["id"] for m in moved])
    todo = [m for m in books if m.get("todo")]
    if todo:
        add("todo", f"{len(todo)} program{'s have' if len(todo) > 1 else ' has'} parts marked as still to complete.", [m["id"] for m in todo])
    return {"files": total, "books": len(books), "copies": sum(len(m.get("copies", [])) for m in papers), "versions": sum(len(m.get("editions", [])) for m in books), "parts": len(spare),
            "inside": sum(bool(m.get("inside")) for m in papers), "projects": len({m["project"] for m in books if m.get("project")}), "private": sum(bool(m.get("private")) for m in books), "notes": notes}
