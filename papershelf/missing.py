"""Books whose file is gone. It was deleted, or moved to a folder that is not read: what was read from it is kept, with the reader's notes, until he says "forget it".

missing.json: {number of the book: {file, size, time, what, since}}. When the same content turns up anywhere in the folders of the library, the book is whole again by itself.
Files that Papershelf itself put in the recycle bin, and small technical files, are not kept.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from . import vault

FILE, MOST = "missing.json", 5000
SMALL = {"code", "notebook", "settings", "json", "xml", "unknown", "empty", "archive", "refused", "references", "database", "array", "parquet", "calendar", "cards"}
ID = re.compile(r"[0-9a-f]{12}")
BLANK = {"title": "", "authors": [], "abstract": "", "keywords": [], "items": [], "pages": [], "sections": [], "scanned": [], "equations": [], "kind": "Document", "subject": "Unsorted", "subject_sure": 0, "doi": "", "arxiv": "", "year": None, "what": "PDF", "color": "#8a6a3a"}


def load(out) -> dict:
    d = vault.load(Path(out) / FILE, {})
    return {k: v for k, v in d.items() if ID.fullmatch(str(k)) and isinstance(v, dict) and isinstance(v.get("file"), str)}


def _journal(out) -> list:
    rows: dict = {}
    try:
        for line in (Path(out) / "journal.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict) and "id" in e:
                rows.setdefault(e["id"], {}).update(e)
    except (OSError, UnicodeDecodeError):
        return []
    return [e for _, e in sorted(rows.items(), key=lambda x: str(x[0]).zfill(20)) if e.get("state") != "undone"]


def _went(out) -> dict:
    """{old path: new path, or "" for the recycle bin} of what was moved from here."""
    to: dict = {}
    for e in _journal(out):
        for s in e.get("steps") or []:
            if e.get("do") == "delete":
                to[os.path.normcase(s.get("from", ""))] = ""
            elif e.get("do") in ("move", "rename", "spread") and s.get("to"):
                to[os.path.normcase(s.get("from", ""))] = s["to"]
    return to


def look(out, before: dict, known: dict, source, more, moves: dict, meant=False) -> dict:
    """What is missing now. before, known: the files of the last time and of now. moves: books that go on under another number. meant: the reader knows that they are gone, so none is kept."""
    out, d = Path(out), load(out)
    was, here = dict(d), {k["id"] for k in known.values()}
    tops = [os.path.normcase(str(t)).rstrip("\\/") + os.sep for t in more or []]
    d = {i: x for i, x in d.items() if i not in here and i not in moves}
    gone = {f: k for f, k in before.items() if f not in known and k["id"] not in here and k["id"] not in moves and k["id"] not in d}
    if gone and not meant:
        user, went = vault.load(out / "user.json", {}), _went(out)
        for f, k in gone.items():
            p = Path(f) if Path(f).is_absolute() else Path(source) / f
            if Path(f).is_absolute() and not any(os.path.normcase(str(p)).startswith(t) for t in tops):
                continue                        # the reader no longer wants this folder
            if (k.get("kind") or ["unknown"])[0] in SMALL and not user.get(k["id"]) or went.get(os.path.normcase(str(p))) == "" or os.path.lexists(p):
                continue                        # still there, but left out by a choice
            if (out / "papers" / k["id"] / "meta.json").is_file():
                d[k["id"]] = {"file": f, "size": k["size"], "time": k["time"], "what": (k.get("kind") or ["", ""])[1], "since": int(time.time())}
    d = dict(sorted(d.items(), key=lambda x: -x[1].get("since", 0))[:MOST])
    if d != was:
        vault.save(out / FILE, d)
    return {i: x for i, x in d.items() if (out / "papers" / i / "meta.json").is_file()}


def whole(meta: dict) -> dict:
    """A reading of an older version, with the places that newer pages ask for."""
    return {**{k: (list(v) if isinstance(v, list) else v) for k, v in BLANK.items()}, **meta}


def forget(out, ids) -> int:
    with vault.LOCK:
        d = load(out)
        n = len(d)
        d = {} if ids == "all" else {i: x for i, x in d.items() if i not in set(ids)}
        vault.save(Path(out) / FILE, d)
        return n - len(d)


def where(out, pid: str, disk=None, source="") -> list[dict]:
    """Files that could be the lost one: where it was moved from here, then those of its name or its size among the names of the computer. Only these few are opened."""
    from . import cloud
    from .library import digest
    x = load(out).get(pid)
    if not x:
        return []
    old = Path(x["file"]) if Path(x["file"]).is_absolute() else Path(source) / x["file"]
    l, went, p = [], _went(out), str(old)
    for _ in range(20):
        p = went.get(os.path.normcase(p))
        if not p:
            break
        l.append(p)
    if disk is not None and getattr(disk, "ready", False):
        stem = " ".join(re.findall(r"\w+", old.stem))[:80]
        rows = [r for q in (f"{stem} {old.suffix}", ) for r in disk.find(q, 60)["rows"]] if stem else []
        rows += disk.sized(x["size"])
        l += [os.path.join(r["dir"], r["name"]) for r in rows if r["size"] == x["size"] or r["name"].lower() == old.name.lower()]
    out_, seen = [], set()
    for p in l:
        k = os.path.normcase(p)
        if k in seen or len(out_) >= 8:
            continue
        seen.add(k)
        try:
            s = os.stat(p)
            if cloud.only(s):
                out_.append({"path": p, "same": s.st_size == x["size"], "cloud": 1})
            elif s.st_size == x["size"] and s.st_size < 2_000_000_000 and digest(Path(p)) == pid:
                out_.append({"path": p, "same": True})
            elif Path(p).name.lower() == old.name.lower():
                out_.append({"path": p, "same": False})
        except OSError:
            continue
    return sorted(out_, key=lambda r: (not r["same"], len(r["path"])))


def words(out, pid: str, most=60_000) -> list[dict]:
    """What was read from it, page by page."""
    from .library import read_json
    pages: dict = {}
    n = 0
    for t in read_json(Path(out) / "papers" / pid / "text.json", []):
        s = "\n".join(str(l[4]) for l in t.get("l") or [])
        n += len(s)
        if n > most:
            break
        pages.setdefault(t.get("p", 1), []).append(((t.get("s") + "\n") if t.get("s") and not pages.get(t.get("p", 1)) else "") + s)
    return [{"p": p, "text": "\n\n".join(l)} for p, l in sorted(pages.items())]
