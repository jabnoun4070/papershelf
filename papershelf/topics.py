"""Topic packs: labels read from the words of a document, and books that resemble each other.

A pack is a plain text file:

    # Name of the pack
    ## Name of a group
    Label: term, other term, terme en français

A line "Only for: Course, Slides" under the name keeps a pack to some kinds of document.
A label is given when one of its terms is in the title, abstract or keywords, or often enough in the text.
"""
from __future__ import annotations

import hashlib
import json
import re
import zlib
from pathlib import Path

import numpy as np

from . import vault
from .metadata import fold
from .store import NoMemo

PACKS = Path(__file__).parent / "packs"
LIMIT = 60_000


def parse_pack(text: str) -> dict:
    """Raises ValueError with a message for the reader when the text is not a pack."""
    name, groups, group, only = "", [], None, []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if line.startswith("##"):
            group = {"name": line[2:].strip()[:40], "labels": []}
            if not group["name"]:
                raise ValueError(f"Line {n}: write a name after ##.")
            groups.append(group)
        elif line.startswith("#"):
            name = name or line[1:].strip()[:60]
        else:
            label, sep, terms = line.partition(":")
            terms = [t.strip() for t in terms.split(",") if len(t.strip()) > 1]
            if not group and label.strip().lower() in ("only for", "seulement pour"):
                only = terms
                continue
            if not sep or not terms:
                raise ValueError(f"Line {n}: write a label, a colon, then its terms separated by commas.")
            if not group:
                raise ValueError(f"Line {n}: start a group first, for example “## Topic”.")
            group["labels"].append((label.strip()[:60], terms[:60]))
    if not name:
        raise ValueError("The first line must be “# Name of the pack”.")
    groups = [g for g in groups if g["labels"]]
    if not groups:
        raise ValueError("The pack has no labels yet.")
    return {"name": name, "groups": groups, "only": only}


def _pattern(terms):
    """Short capitals such as SQL keep their case; other terms accept any case, accents or a plural."""
    exact = [t for t in terms if len(t) <= 6 and t.upper() == t or re.search(r"[a-z][A-Z]", t)]
    free = [fold(t) for t in terms if t not in exact]

    def join(ts):
        return re.compile(r"(?<![\w+#])(?:" + "|".join(re.sub(r"(?:\\[ \-]|-| )+", r"[\\s\\-]+", re.escape(t)) for t in sorted(ts, key=len, reverse=True)) + r")(?:s|es)?(?![\w+#])") if ts else None
    return join(exact), join(free)


def _count(pats, raw, low):
    return sum(sum(1 for _ in p.finditer(t)) for p, t in zip(pats, (raw, low)) if p)


def read_packs(out: Path) -> list[dict]:
    """The packs of the program, then the reader's own; an own pack with the same file name replaces ours."""
    own, off = Path(out) / "topics", set()
    try:
        off = set((own / "off.txt").read_text(encoding="utf-8").splitlines())
    except OSError:
        pass
    files = {f.stem: (f, False) for f in sorted(PACKS.glob("*.txt"))}
    files |= {f.stem: (f, True) for f in sorted(own.glob("*.txt")) if f.name != "off.txt"}
    packs = []
    for stem, (f, mine) in files.items():
        text = f.read_text(encoding="utf-8", errors="replace")[:LIMIT]
        try:
            p = parse_pack(text)
            packs.append({**p, "file": stem, "text": text, "mine": mine, "on": stem not in off})
        except ValueError as e:
            packs.append({"name": stem, "groups": [], "file": stem, "text": text, "mine": mine, "on": False, "error": str(e)})
    return packs


def save_pack(out: Path, file: str, text=None, on=None, remove=False) -> str:
    own = Path(out) / "topics"
    own.mkdir(exist_ok=True)
    if text is not None:
        pack = parse_pack(text[:LIMIT])
        file = file or re.sub(r"[^\w \-]", " ", pack["name"]).strip() or "My topics"
        vault._write(own / f"{_safe(file)}.txt", text[:LIMIT])
    if remove:
        (own / f"{_safe(file)}.txt").unlink(missing_ok=True)
    if on is not None:
        off = own / "off.txt"
        names = set(off.read_text(encoding="utf-8").splitlines()) if off.exists() else set()
        names = names - {file} if on else names | {file}
        off.write_text("\n".join(sorted(names)), encoding="utf-8")
    return file


def _safe(name):
    if not re.fullmatch(r"[\w \-]{1,60}", name) or name.strip() != name or name.lower() == "off":
        raise ValueError("Use only letters, digits, spaces and hyphens in the name of the pack.")
    return name


def label(papers: list[dict], text_of, packs: list[dict], memo=None) -> dict:
    """{"groups": [{name, pack, labels: [[label, number of documents]]}], "of": {id: {group: [labels]}}}"""
    groups: dict = {}
    for p in packs:
        if p["on"]:
            for g in p["groups"]:
                x = groups.setdefault(g["name"], {"pack": p["name"], "labels": []})

                x["labels"] += [(n, _pattern(t), {k.lower() for k in p["only"]}) for n, t in g["labels"]]
    of: dict = {}
    if not groups:
        return {"groups": [], "of": {}}
    memo = memo or NoMemo()
    have, new, rules = memo.recall("topics"), {}, json.dumps([[p["name"], p["groups"], p["only"]] for p in packs if p["on"]])
    for m in papers:
        head = " . ".join([m["title"], m["title"], m.get("abstract") or "", " ".join(m.get("keywords") or [])])
        mark = hashlib.md5(f"{rules}{head}{m['kind']}{len(m['pages'])}".encode("utf-8", "ignore")).hexdigest()
        if have.get(m["id"], "").startswith(mark):      # same words, same packs
            mine = json.loads(have[m["id"]][32:])
            if mine:
                of[m["id"]] = mine
            continue
        body = text_of(m["id"])
        lh, lb = fold(head), fold(body)
        need = max(3, .5 * len(m["pages"]))
        mine = {}
        for g, x in groups.items():
            found = {}
            for n, pats, only in x["labels"]:
                if only and m["kind"].lower() not in only:
                    continue
                h, b = _count(pats, head, lh), _count(pats, body, lb)
                if h or b >= need:
                    found[n] = 40 * bool(h) + min(b, 400) / max(1, len(m["pages"])) * 10 + h
            if found:
                best = max(found.values())
                mine[g] = [n for n in sorted(found, key=lambda n: -found[n]) if found[n] > .12 * best][:5]
        if mine:
            of[m["id"]] = mine
        new[m["id"]] = mark + json.dumps(mine)
    memo.keep("topics", new)
    out = []
    for g, x in groups.items():
        n: dict = {}
        for v in of.values():
            for t in v.get(g, []):
                n[t] = n.get(t, 0) + 1
        if n:
            out.append({"name": g, "pack": x["pack"], "labels": sorted(n.items(), key=lambda k: (-k[1], k[0]))})
    return {"groups": out, "of": of}


def _ideas(counts, ids):
    """Words that mean the same in another language count as one: "examen", "exam" and "امتحان" become the idea "#7". said: {id: {idea: its own word}}"""
    from .living import LOOSE
    from .meaning import _key, words
    known, memo, out, said, first = words(), {}, {}, {}, {}
    begins = {k.split(" ")[0] for k in known.at}
    for i in ids:
        c, mine = {}, {}
        for w, n in counts[i].items():
            k = memo.get(w)
            if k is None:
                a = w.split(" ", 1)[0]          # most words begin no line of the list: they are told apart by their first word
                go = first.get(a)
                if go is None:
                    go = first[a] = (_key(a).split(" ")[0] or None) in begins or not _key(a)
                at = known.at.get(_key(w)) if go and w not in LOOSE else None
                k = memo[w] = f"#{at[0]}" if at else w
            c[k] = c.get(k, 0) + n
            if k is not w and k[0] == "#":
                mine.setdefault(k, w)
        out[i], said[i] = c, mine
    return out, said


BEST, ALONE, LEAST = 120, 60, .05               # words kept of each document, those that no other one has yet, and the weakest likeness that is shown


def _number(w: str) -> int:
    """The same number for the same word in every session."""
    return int.from_bytes(hashlib.blake2b(w.encode("utf-8", "ignore"), digest_size=8).digest(), "little")


class _Vector:
    """The words that say most about one document: their numbers, their weights and how they are written in it."""
    __slots__ = ("mark", "k", "v", "names")

    def __init__(self, mark, k, v, names):
        self.mark, self.k, self.v, self.names = mark, k, v, names

    def pack(self) -> bytes:
        return self.mark.encode() + len(self.k).to_bytes(2, "little") + self.k.tobytes() + self.v.tobytes() + "\n".join(self.names).encode("utf-8", "ignore")

    @classmethod
    def of(cls, b: bytes):
        n = int.from_bytes(b[8:10], "little")
        return cls(b[:8].decode(), np.frombuffer(b, np.uint64, n, 10), np.frombuffer(b, np.float32, n, 10 + 8 * n), b[10 + 12 * n:])

    def said(self) -> list:
        if isinstance(self.names, bytes):
            self.names = self.names.decode("utf-8", "replace").split("\n")
        return self.names


def _mark(m: dict) -> str:
    return hashlib.md5(m["title"].encode("utf-8", "ignore")).hexdigest()[:8]


def _weigh(papers: list, counts: dict, freq: dict, size: int) -> dict:
    """The vector of each of these documents. freq: in how many documents of the library an idea stands."""
    counts, said = _ideas(counts, [m["id"] for m in papers])
    out = {}
    for m in papers:
        i, c = m["id"], counts[m["id"]]
        names = list(c)
        seen = np.array([freq.get(w, 1) for w in names], float)
        raw = (1 + np.log(np.array(list(c.values()), float))) * np.log(1 + size / seen) if names else np.zeros(0)
        ok = np.flatnonzero(seen <= max(3, .4 * size))
        v, head = raw[ok] / (np.sqrt((raw ** 2).sum()) or 1), fold(m["title"])
        own = [said[i].get(names[j], names[j]) for j in ok.tolist()]
        if len(v):
            v = v * np.array([1.8 if w in head else 1 for w in own])
        o = np.argsort(-v, kind="stable")
        one = seen[ok][o] == 1                  # nobody shares it today, a file of tomorrow may
        best = [*o[~one][:BEST].tolist(), *o[one][:ALONE].tolist()]
        out[i] = _Vector(_mark(m), np.array([_number(names[ok[j]]) for j in best], np.uint64), v[best].astype(np.float32), [own[j] for j in best])
    return out


class _Near:
    """All vectors together, sorted by word, so that the documents that share a word stand side by side."""

    def __init__(self, papers: list, vec: dict):
        self.ids = [m["id"] for m in papers]
        self.place, self.vec = {i: n for n, i in enumerate(self.ids)}, vec
        self.same = {m["id"]: {*(m.get("same") or ())} for m in papers}
        k = np.concatenate([vec[i].k for i in self.ids])
        d = np.repeat(np.arange(len(self.ids)), [len(vec[i].k) for i in self.ids])
        o = np.argsort(k, kind="stable")
        self.k, self.d, self.v = k[o], d[o], np.concatenate([vec[i].v for i in self.ids]).astype(float)[o]

    def score(self, i: str):
        """How near every document is to this one, and which words did it."""
        x = self.vec[i]
        first, last = np.searchsorted(self.k, x.k), np.searchsorted(self.k, x.k, "right")
        size = last - first
        at = np.repeat(first - np.r_[0, np.cumsum(size)[:-1]], size) + np.arange(size.sum()) if len(x.k) else np.zeros(0, int)
        who, part, of = self.d[at], self.v[at] * np.repeat(x.v.astype(float), size), np.repeat(np.arange(len(x.k)), size)
        score, many = np.bincount(who, part, len(self.ids)), np.bincount(who, minlength=len(self.ids))
        score[many < 3] = 0
        score[[self.place[s] for s in {*self.same[i], i} if s in self.place]] = 0
        return score, who, part, of

    def row(self, i: str, j: int, got) -> list:
        score, who, part, of = got
        mine, x, y, shared = who == j, self.vec[i], self.vec[self.ids[j]], []
        there = {k: n for n, k in enumerate(y.k.tolist())}
        for n in of[mine][np.argsort(-part[mine], kind="stable")].tolist():
            a, b = x.said()[n], y.said()[there[int(x.k[n])]]
            if not any(a in s or s in a for s in shared):
                shared.append(a if a == b or a[:4] == b[:4] else f"{a} = {b}")
            if len(shared) == 4:
                break
        return [self.ids[j], round(float(score[j]), 3), shared]

    def best(self, i: str, limit: int, got=None) -> list:
        got = got or self.score(i)
        return [self.row(i, j, got) for j in np.argsort(-got[0], kind="stable")[:limit].tolist() if got[0][j] >= LEAST]


def similar(papers: list[dict], counts, limit=6, memo=None) -> dict:
    """For each document, the ones that share its rarest words: {id: [[id, score, [shared words]]]}

    counts: the words of each document, or a question that gives them for some documents. With a memo only new documents are compared with the
    others: how rare a word is changes slowly, so everything is weighed again when the library has grown or shrunk by a tenth."""
    memo = memo or NoMemo()
    ask = counts if callable(counts) else lambda ids=None: counts
    old = memo.recall("ideas").get("*")
    base = json.loads(zlib.decompress(old)) if old else {}
    here = {m["id"] for m in papers}
    vec = {i: _Vector.of(b) for i, b in memo.recall("vec").items() if i in here} if base else {}
    late = [m for m in papers if m["id"] not in vec or vec[m["id"]].mark != _mark(m)]
    size = len(papers)
    if not base or not .9 * base["n"] <= size <= 1.1 * base["n"] or len(late) > max(3, .1 * size):
        return _all(papers, ask(), limit, memo)
    words = ask([m["id"] for m in late]) if late else {}
    vec |= (new := _weigh([m for m in late if m["id"] in words], words, base["freq"], base["n"]))
    papers = [m for m in papers if m["id"] in vec]
    if len(papers) < 2:
        return {}
    rows = {i: json.loads(v) for i, v in memo.recall("near").items() if i in vec}
    gone = lambda i: i not in vec or i in new
    todo = {*new, *(i for i, r in rows.items() if any(gone(x[0]) for x in r)), *(i for i in vec if i not in rows)}
    if not todo:
        return {i: r for i, r in rows.items() if r}
    near, fresh = _Near(papers, vec), {}
    for i in todo:
        got = near.score(i)
        fresh[i] = near.best(i, limit, got)
        for j in np.flatnonzero(got[0] >= LEAST).tolist() if i in new else ():      # the others learn about the new one
            o = near.ids[j]
            r = fresh.get(o, rows.get(o))
            if o in todo or r is None or i in near.same[o] or len(r) >= limit and r[-1][1] >= got[0][j]:
                continue
            fresh[o] = sorted([*r, near.row(o, near.place[i], near.score(o))], key=lambda x: -x[1])[:limit]
    memo.keep("vec", {i: v.pack() for i, v in new.items()})
    memo.keep("near", {i: json.dumps(r, ensure_ascii=False) for i, r in fresh.items()})
    return {i: r for m in papers if (r := fresh.get(i := m["id"], rows.get(i)))}


def _all(papers: list, counts: dict, limit: int, memo) -> dict:
    papers = [m for m in papers if m["id"] in counts]
    if len(papers) < 2:
        return {}
    freq: dict = {}
    for c in _ideas(counts, [m["id"] for m in papers])[0].values():
        for w in c:
            freq[w] = freq.get(w, 0) + 1
    freq = {w: n for w, n in freq.items() if n > 1}
    vec = _weigh(papers, counts, freq, len(papers))
    near = _Near(papers, vec)
    out = {i: near.best(i, limit) for i in near.ids}
    memo.keep("ideas", {"*": zlib.compress(json.dumps({"n": len(papers), "freq": freq}, ensure_ascii=False).encode("utf-8", "ignore"), 1)})
    memo.keep("vec", {i: v.pack() for i, v in vec.items()})
    memo.keep("near", {i: json.dumps(r, ensure_ascii=False) for i, r in out.items()})
    return {i: r for i, r in out.items() if r}
