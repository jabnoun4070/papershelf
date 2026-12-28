"""A file that was edited is still the same book. Its number is made from its content, so the number changes with every save;
what the reader wrote about the book (notes, stars, tags, the page where he stopped, reminders, citations, rebuilt pages) goes over to the new number.

A file under the same name that holds something else altogether (the next "scan.pdf") is a new book: nothing goes over.
"""
from __future__ import annotations

import re
import shutil
import time
from pathlib import Path

from . import vault

ID = re.compile(r"[0-9a-f]{12}")
NAME, MOST, WAIT = "moved.json", 3000, 86_400
OWN = ("reminders.json", "aide.json", "scholar.json", "shelves.json", "templates.json", "hubs.json", "talk.json")
SAME = ("rows", "text", "latex", "caption", "points", "kind", "num")


def _state(out: Path) -> dict:
    return vault.shaped(vault.load(Path(out) / NAME, {}), now=dict, gone=dict)


def now(out: Path, pid: str, state=None) -> str:
    """The number that a book has today."""
    s = (state or _state(out))["now"]
    for _ in range(MOST):
        if pid not in s or s[pid] == pid:
            break
        pid = s[pid]
    return pid


def recent(out: Path, most=400) -> dict:
    """{old number: the one of today}, for pages that are still open on an old one."""
    s = _state(out)
    return {k: now(out, k, s) for k in list(s["now"])[-most:]}


def changed(out: Path, before: dict, known: dict) -> dict:
    """{old number: new number} of the files whose content is another one now. before, known: {file: {id}}.
    A file that was away for less than a day (a program that deletes and writes again, a slow cloud folder) counts too."""
    s, t = _state(out), int(time.time())
    gone = {f: g for f, g in s["gone"].items() if isinstance(g, list) and len(g) == 2 and t - g[1] < WAIT}
    old = {**{f: g[0] for f, g in gone.items()}, **{f: k["id"] for f, k in before.items()}}
    got = {old[f]: known[f]["id"] for f in known if f in old and old[f] != known[f]["id"]}
    away = {f: gone.get(f) or [k["id"], t] for f, k in before.items() if f not in known} | {f: g for f, g in gone.items() if f not in known}
    if away != s["gone"]:
        vault.save(Path(out) / NAME, {**s, "gone": dict(list(away.items())[-MOST:])})
    return got


def _other(a: dict | None, b: dict | None) -> bool:
    """Whether two readings are surely two different documents: both have enough words, and share next to none."""
    a, b = (set((x or {}).get("counts") or {}) for x in (a, b))
    return min(len(a), len(b)) >= 40 and len(a & b) < .15 * min(len(a), len(b))


def _fixes(own: dict, a: dict | None, b: dict | None) -> dict:
    """Corrections of tables and equations go over only where the piece itself is as it was. Old numbers never cover new ones."""
    from . import fixes
    items = [(((x or {}).get("meta") or {}).get("items") or []) for x in (a, b)]
    of = [{fixes.key(i): i for i in it} for it in items]
    alike = lambda n: n in of[0] and n in of[1] and all(of[0][n].get(k) == of[1][n].get(k) for k in SAME)
    return {n: f for n, f in own.items() if alike(n)}


def carry(out: Path, moves: dict, entries, read) -> dict:
    """moves: {old: new}. entries: the numbers on the shelves now. read(number): what was read from that book. Gives what went over."""
    out = Path(out)
    moves = {a: b for a, b in moves.items() if a != b and ID.fullmatch(a) and ID.fullmatch(b)}
    moves = {a: b for a, b in moves.items() if not _other(read(a), read(b))}
    if not moves:
        return {}
    with vault.LOCK:
        f = out / "user.json"
        user = vault.load(f, {})
        if any(a in user for a in moves):
            for a, b in moves.items():
                if a in user:                   # when a copy of the old file is still there, it keeps its notes too
                    was = user[a] if a in entries else user.pop(a)
                    if isinstance(was, dict):
                        user[b] = {**was, **(user.get(b) or {})}
            vault.save(f, user)
        f = out / "fixes.json"
        own = vault.load(f, {})
        if any(a in own for a in moves):
            for a, b in moves.items():
                if a in own and b not in own and (keep := _fixes(own[a], read(a), read(b))):
                    own[b] = keep
            vault.save(f, own)
        whole = {a: b for a, b in moves.items() if a not in entries}
        if whole:
            _names(out, whole)
        s = _state(out)
        s["now"] = {k: v for k, v in s["now"].items() if k not in moves.values()}      # back to an earlier text: no ring
        for a, b in whole.items():
            s["now"].pop(a, None)
            s["now"][a] = b
        s["now"] = dict(list(s["now"].items())[-MOST:])
        vault.save(out / NAME, s)
    return moves


def mend(out: Path) -> None:
    """After an older copy came back: its notes name the books by the numbers of that day."""
    out, s = Path(out), _state(out)
    with vault.LOCK:
        f = out / "user.json"
        user = vault.load(f, {})
        moves = {a: b for a in s["now"] if (b := now(out, a, s)) != a}
        if any(a in user for a in moves):
            for a, b in moves.items():
                if isinstance(was := user.pop(a, None), dict):
                    user[b] = {**was, **(user.get(b) or {})}
            vault.save(f, user)
        if moves:
            _names(out, moves)


def _names(out: Path, moves: dict) -> None:
    """The number wherever else the reader's own files name the book."""
    find = re.compile(r"(?<![0-9a-zA-Z])(" + "|".join(moves) + r")(?![0-9a-zA-Z])")
    files = [out / n for n in OWN] + [p for d in ("sheets", "writing", "code") if (out / d).is_dir() for p in (out / d).glob("*.json")]

    def go(x):
        if isinstance(x, str):
            return find.sub(lambda m: moves[m[1]], x) if len(x) < 2000 else x
        if isinstance(x, list):
            return [go(v) for v in x]
        return {go(k): go(v) for k, v in x.items()} if isinstance(x, dict) else x
    for f in files:
        try:
            if f.is_file() and find.search(f.read_text(encoding="utf-8")) and (d := vault.load(f, None)) is not None:
                vault.save(f, go(d))
        except (OSError, UnicodeDecodeError):
            continue
    f = out / "calendar.json"
    if f.is_file() and (d := vault.load(f, {})) and isinstance(d.get("events"), list) and find.search(str(d["events"])):
        vault.save(f, {**d, "events": go(d["events"])})      # its dates are looked at again: they may be other ones now
    for a, b in moves.items():
        for p in (out / "remade").glob(f"{a}-*.*") if (out / "remade").is_dir() else ():
            t = p.with_name(b + p.name[len(a):])
            if not t.exists():
                try:
                    shutil.move(p, t)
                except OSError:
                    continue
