"""What the reader may mean while they type: people, places, books, subjects and senders, before the word is finished.

The list is made once from what the library knows already and stays in memory. A name is also found in the other script (garmoud finds قرمود), and with one wrong letter.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

from .contacts import AR, _flat

LOCK = threading.Lock()
_MADE: dict = {}
MOST = 6000                                     # senders and subjects of mails that are looked at


def _ear(w: str) -> str:
    from .agenda import sound
    return sound(w).replace("g", "k")


def _entry(kind, text, say="", go="", weight=0.0, more=(), **k) -> dict:
    words = {w for t in (text, *more) for w in _flat(t).replace("'", " ").replace("-", " ").split() if w}
    ears = {e for w in words if len(e := _ear(w)) > 1} if kind in ("person", "sender") else set()
    return {"k": kind, "t": text, "s": say, "go": go, "_w": weight, "_l": words, "_e": ears, "_f": _flat(text), "_ar": any(AR.search(w) for w in words), **k}


def _library(out) -> list:
    from . import folk
    papers, l, n = folk._papers(out), [], {}
    for i, p in papers.items():
        if p.get("edition_of"):
            continue
        l.append(_entry("book", p["title"], p.get("kind") or "", f"paper/{i}", 1.0, [Path(p.get("file") or "").stem] if not p.get("private") else []))
        if not p.get("private"):
            for w in [*(p.get("keywords") or []), *(p.get("tags") or []), *([p["subject"]] if p.get("subject") not in (None, "Unsorted") else [])]:
                e = n.setdefault(_flat(w), [w, 0])
                e[1] += 1
    l += [_entry("word", w, "", "", .4 + min(c, 10) / 20) for w, c in n.values() if 2 < len(w) < 60]
    return l


def _folk(out) -> list:
    from . import folk
    a, l = folk.about(out), []
    for c in a["cards"]:
        if c["ring"] == "loose":
            continue
        post = next((x for x in c.get("posts", []) if not x.get("old") and not x.get("ask")), {})
        say = ", ".join(x for x in (post.get("post"), post.get("org") or post.get("unit")) if x)
        l.append(_entry("person", c["name"], say, "people/" + c["id"], {"in": 3.0, "list": 2.4}.get(c["ring"], 1.2) + min(c.get("sent", 0), 20) / 20, c.get("also", []), mails=[m["v"] for m in c.get("mails", [])]))
    for x in a["places"]:
        if x.get("ring") == "in":
            l.append(_entry("place", x["name"], x.get("short", ""), "people/at?n=" + x["name"], 1.2 + min(len(x.get("who", [])), 40) / 16, [x.get("short", ""), *x.get("also", [])]))
    return l


def _mail(out, people: list) -> list:
    from . import post
    if not post.any_(out):
        return []
    with post.store(out) as db:
        rows = db.execute("SELECT addr, max(name) AS name, count(*) AS n, max(at) AS at, kind FROM msg WHERE mine=0 AND away=0 AND kind NOT IN ('doubt','code') GROUP BY addr ORDER BY max(at) DESC LIMIT ?", (MOST,)).fetchall()
        subj = db.execute("SELECT subj, count(*) AS n, max(at) AS at FROM msg WHERE mine=0 AND away=0 AND kind NOT IN ('doubt','code','subscription','alert','company') AND subj!='' GROUP BY subj ORDER BY max(at) DESC LIMIT 1500").fetchall()
    count, l, of = {r["addr"]: r["n"] for r in rows}, [], set()
    for p in people:
        got = [m for m in p.get("mails", []) if m in count]
        if p["k"] == "person" and got:
            best = max(got, key=lambda m: count[m])
            of |= set(got)
            l.append({**p, "k": "sender", "s": best, "go": "mail?addr=" + best, "_w": p["_w"] + 1})
    l += [_entry("sender", r["name"] or r["addr"], r["addr"], "mail?addr=" + r["addr"], (.6 if r["kind"] in ("subscription", "alert", "company") else 1.6) + min(r["n"], 20) / 40, [r["addr"].split("@")[0].replace(".", " ")]) for r in rows if r["addr"] not in of]
    return l + [_entry("subject", r["subj"][:110], "", "", .8) for r in subj]


def _all(out) -> dict:
    """{all, mail}: made again when the shelves, the book of people or the mail changed, and at most twice a minute."""
    key = []
    for f in ("data/library.js", "contacts.json", "mail/mail.db"):
        try:
            key.append((Path(out) / f).stat().st_mtime_ns)
        except OSError:
            key.append(0)
    with LOCK:
        old = _MADE.get(str(out))
        if old and (old[0] == key or time.time() - old[1] < 30):
            return old[2]
        people = _folk(out)
        got = {"all": people + _library(out), "mail": _mail(out, people)}
        _MADE.clear()
        _MADE[str(out)] = (key, time.time(), got)
        return got


def _near(a: str, b: str) -> bool:
    """One letter wrong, missing, too many, or two that changed places. b may go on."""
    if a[0] != b[0] and a[1:3] != b[1:3]:
        return False
    for t in {b[:len(a)], b[:len(a) + 1], b[:len(a) - 1]}:
        if abs(len(a) - len(t)) > 1:
            continue
        i = 0
        while i < min(len(a), len(t)) and a[i] == t[i]:
            i += 1
        if a[i + 1:] == t[i + 1:] or a[i:] == t[i + 1:] or a[i + 1:] == t[i:] or a[i:i + 2] == t[i:i + 2][::-1] and a[i + 2:] == t[i + 2:]:
            return True
    return False


def _fit(e: dict, want: list, ears: list, far: bool) -> float:
    """How well an entry fits, or 0."""
    v = 0.0
    for w, s in zip(want, ears):
        if any(x.startswith(w) for x in e["_l"]):
            v += 1 + .4 * (w in e["_l"])
        elif e["_ar"] != bool(AR.search(w)) and len(s) > 1 and any(x.startswith(s) for x in e["_e"]):
            v += .8
        elif far and len(w) > 3 and any(len(x) > 3 and _near(w, x) for x in e["_l"]):
            v += .5
        else:
            return 0
    return v / len(want)


def ask(out, q: str, where="all", most=8) -> list[dict]:
    want = [w for w in _flat(q or "").replace("'", " ").replace("-", " ").split() if w][:8]
    if not want or len("".join(want)) < 2 and not AR.search(q):
        return []
    l, ears, whole = _all(Path(out)).get(where) or [], [_ear(w) for w in want], " ".join(want)
    got = []
    for far in (False, True):
        for e in l:
            if v := _fit(e, want, ears, far):
                got.append((v * 2 + e["_w"] + 1.5 * e["_f"].startswith(whole), e))
        if got:
            break
    got.sort(key=lambda x: (-x[0], len(x[1]["t"])))
    out_, n, seen = [], {}, set()
    for _, e in got:
        if e["_f"] + e["k"] in seen and e["k"] != "person":
            continue
        seen.add(e["_f"] + e["k"])
        n[e["k"]] = n.get(e["k"], 0) + 1
        if n[e["k"]] <= (4 if len({x[1]["k"] for x in got[:40]}) > 1 else most):
            out_.append({k: v for k, v in e.items() if k[0] != "_" and k != "mails" and v})
        if len(out_) >= most:
            break
    return out_
