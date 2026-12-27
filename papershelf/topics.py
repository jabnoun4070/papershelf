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
import math
import re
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
    known, memo, out, said = words(), {}, {}, {}
    for i in ids:
        c, mine = {}, {}
        for w, n in counts[i].items():
            k = memo.get(w)
            if k is None:
                at = known.at.get(_key(w)) if w not in LOOSE else None
                k = memo[w] = f"#{at[0]}" if at else w
            c[k] = c.get(k, 0) + n
            if k is not w and k[0] == "#":
                mine.setdefault(k, w)
        out[i], said[i] = c, mine
    return out, said


def similar(papers: list[dict], counts: dict, limit=6) -> dict:
    """For each document, the ones that share its rarest words: {id: [[id, score, [shared words]]]}"""
    ids = [m["id"] for m in papers if m["id"] in counts]
    if len(ids) < 2:
        return {}
    counts, said = _ideas(counts, ids)
    word, rows, terms, times = {}, [], [], []   # every term gets a number
    for n, i in enumerate(ids):
        c = counts[i]
        rows.append(len(c))
        terms += [word.setdefault(k, len(word)) for k in c]
        times += c.values()
    names = list(word)
    row, term = np.repeat(np.arange(len(ids)), rows), np.array(terms, np.int64)
    freq = np.bincount(term, minlength=len(names))
    raw = (1 + np.log(np.array(times, float))) * np.log(1 + len(ids) / freq[term])
    norm = np.sqrt(np.bincount(row, raw ** 2, len(ids)))
    norm[norm == 0] = 1
    kind = {m["id"]: m for m in papers}
    ok = (freq[term] > 1) & (freq[term] <= max(3, .4 * len(ids)))
    vec, ends = [], np.r_[0, np.cumsum(rows)]
    for n, i in enumerate(ids):                 # the 120 words that say most about each document
        a, b = ends[n], ends[n + 1]
        head, k, v = fold(kind[i]["title"]), term[a:b][ok[a:b]], raw[a:b][ok[a:b]] / norm[n]
        v = v * np.array([1.8 if said[i].get(names[j], names[j]) in head else 1 for j in k.tolist()]) if len(k) else v
        best = np.argsort(-v, kind="stable")[:120]
        vec.append((k[best], v[best]))
    pt = np.concatenate([k for k, _ in vec])
    pd, pv = np.repeat(np.arange(len(ids)), [len(k) for k, _ in vec]), np.concatenate([v for _, v in vec])
    o = np.argsort(pt, kind="stable")
    pt, pd, pv = pt[o], pd[o], pv[o]
    first, last = np.searchsorted(pt, np.arange(len(names))), np.searchsorted(pt, np.arange(len(names)), "right")
    place, out = {i: n for n, i in enumerate(ids)}, {}
    for n, i in enumerate(ids):
        k, v = vec[n]
        if not len(k):
            continue
        size = last[k] - first[k]
        at = np.repeat(first[k] - np.r_[0, np.cumsum(size)[:-1]], size) + np.arange(size.sum())
        who, part, of = pd[at], pv[at] * np.repeat(v, size), np.repeat(np.arange(len(k)), size)
        score, many = np.bincount(who, part, len(ids)), np.bincount(who, minlength=len(ids))
        score[many < 3] = 0
        score[[place[s] for s in {*(kind[i].get("same") or ()), i} if s in place]] = 0
        rows_ = []
        for j in np.argsort(-score, kind="stable")[:limit].tolist():
            if score[j] < .05:
                break
            mine = who == j
            shared: list = []
            for w in k[of[mine][np.argsort(-part[mine], kind="stable")]].tolist():
                a, b = said[i].get(names[w], names[w]), said[ids[j]].get(names[w], names[w])
                if not any(a in s or s in a for s in shared):
                    shared.append(a if a == b or a[:4] == b[:4] else f"{a} = {b}")
                if len(shared) == 4:
                    break
            rows_.append([ids[j], round(float(score[j]), 3), shared])
        if rows_:
            out[i] = rows_
    return out
