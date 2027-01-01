"""Citations that need a second look: withdrawn works, works that nobody knows, numbers that belong to something else, and journals with few marks of trust.

The check itself is in scholar.py. Here it is done without being asked for every paper that comes in or is opened, once the reader has said yes to that, and what is found is weighed:
a book, a thesis or a website that Crossref does not know is ordinary, an article with a journal and pages that nobody knows is not.
No list of “bad” journals is used, because no free one is both current and fair. What is said about a journal are facts that anybody can look up, and never a verdict.
Only titles and numbers of the references go out. A private file is left alone.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from . import refs, scholar, vault
from .library import original, read_json

LOCK, BUSY = threading.Lock(), threading.Lock()
LEAST = 4                                       # a page with three links is no list of references
OLD = 45 * 86400                                # a retraction can come later: papers in use are looked at again
ARTICLE = re.compile(r"\b(?:journal|j\.|transactions|trans\.|proc(?:eedings|\.)?|conf(?:erence|\.)?|symposium|workshop|letters|revue|annals|bulletin|int\.|international|ieee|acm|elsevier|springer|mdpi|vol(?:ume|\.)?|no\.|pp?\.)\b|\b\d+\s?\(\d+\)|\d+\s?[–-]\s?\d+", re.I)
OTHER = re.compile(r"\b(?:thesis|dissertation|m[ée]moire|th[èe]se|rapport|report|manual|handbook|website|blog|github|dataset|patent|standard|iso|rfc|norme|loi|decree|press|edition|éd\.|ed\.|chapter|isbn|book|unpublished|submitted|in press|to appear|preprint|slides|cours|lecture)\b|https?://|www\.", re.I)
SAY = {"bad": 0, "doubt": 1, "look": 2}


def _file(out) -> Path:
    return Path(out) / "careful.json"


def state(out) -> dict:
    """auto: None until the reader was asked. done: {book: {on, title, bad, doubt, look, n}}."""
    d = vault.shaped(vault.load(_file(out), {}), done=dict, journals=dict)
    return {"auto": d.get("auto") if isinstance(d.get("auto"), bool) else None, "done": d.get("done") or {}, "journals": d.get("journals") or {}, "rest": d.get("rest") if isinstance(d.get("rest"), (int, float)) else 0}


def _keep(out, change) -> None:
    with LOCK:
        d = state(out)
        change(d)
        vault.save(_file(out), d)


def auto(out, on: bool) -> None:
    _keep(out, lambda d: d.update(auto=bool(on)))


# ---------- what a finding means ----------
def solid(r: dict) -> bool:
    """Was the entry read well enough to say that nobody knows it? Half a line proves nothing."""
    t = r.get("t") or ""
    return bool(r.get("a") and r.get("year")) and len(t) > 24 and len(re.findall(r"[^\W\d_]{3,}", t)) > 3 and len(r.get("x") or "") < 700 and not re.match(r"(?:doi|https?|in\b|proc|pp?\b|\d)", t, re.I) and not re.search(r"[\u0600-\u06ff]", t)


def weigh(r: dict) -> dict | None:
    """{level, why, said} for a row of the check, or nothing. bad: do not rely on it. doubt: it may not exist. look: signs around the journal."""
    s, w, x = r.get("state"), r.get("work") or {}, re.sub(r"https?://(?:dx\.)?(?:doi|arxiv)\.org\S*", "", r.get("x") or "")
    if s == "bad":
        what = (w.get("bad") or {}).get("what", "retracted")
        return {"level": "doubt" if what in ("under doubt", "partly retracted") else "bad", "why": what}
    if s == "off" and r.get("other") and not w and solid(r):
        return {"level": "doubt", "why": "number"}
    if s == "off" and r.get("wrong") and not w and solid(r) and not OTHER.search(x):
        return {"level": "doubt", "why": "neither"}
    if s == "none" and solid(r) and ARTICLE.search(x) and not OTHER.search(x):
        return {"level": "doubt", "why": "unknown"}
    if len(r.get("signs") or []) > 1:
        return {"level": "look", "why": "journal", "signs": r["signs"]}
    return None


# ---------- the journal ----------
def journal(out, issn: str, memo: dict) -> list[str]:
    """Facts about a journal that a careful reader would want to know: [] when it is well known, or when nobody could be asked."""
    if not re.fullmatch(r"\d{4}-\d{3}[\dX]", issn or ""):
        return []
    if issn in memo and time.time() - memo[issn]["on"] < 90 * 86400:
        return memo[issn]["signs"]
    try:
        j = scholar._alex(out, f"sources/issn:{issn}")
    except LookupError:
        j = {}
    except scholar.Away:
        return []                               # no answer is never a verdict
    signs, n, h = [], int(j.get("works_count") or 0), int((j.get("summary_stats") or {}).get("h_index") or 0)
    if not j:
        signs = ["unlisted"]
    elif not (j.get("is_core") or j.get("is_in_doaj")):
        signs.append("core")                    # not among the journals that the Leiden ranking counts
        if j.get("is_oa"):
            signs.append("doaj")                # open access, and yet not in the directory of open access journals
        if n > 300 and h < 12:
            signs.append("cited")               # many papers, hardly ever cited
    memo[issn] = {"on": int(time.time()), "signs": signs, "name": str(j.get("display_name") or "")[:120]}
    return signs


def study(out, rows: list[dict], where: Path, about: dict, step) -> str:
    """The whole check of one list, with what it means. The result is kept beside the others."""
    from . import scholar as s
    rows = refs.again(rows)
    said = s.doctor(out, rows, where, about, step)
    d = read_json(where, {})
    memo, asked = dict(state(out)["journals"]), 0
    for r in d.get("rows") or []:
        w = r.get("work") or {}
        if r["state"] in ("good", "add", "off") and w.get("issn") and not r.get("other") and asked < 40:
            asked += w["issn"][0] not in memo
            if signs := journal(out, w["issn"][0], memo):
                r["signs"] = signs
        if v := weigh(r):
            r["sus"] = v
    count = {k: sum((r.get("sus") or {}).get("level") == k for r in d.get("rows") or []) for k in SAY}
    d["sus"] = count
    vault._write(where, json.dumps(d, ensure_ascii=False))
    if about.get("book"):
        _keep(out, lambda q: (q["done"].__setitem__(about["book"], {"on": int(time.time()), "title": about["title"][:160], "n": len(rows), "away": d["count"].get("away", 0), **count}), q.update(journals=dict(sorted({**q["journals"], **memo}.items(), key=lambda v: -v[1]["on"])[:3000]))))
    else:
        _keep(out, lambda q: q.update(journals={**q["journals"], **memo}))
    return said


# ---------- without being asked ----------
def lists(out, pid: str) -> list[dict]:
    p = original(Path(out), pid)
    if p and p.suffix.lower() in (".bib", ".ris"):
        from . import cite
        return cite.read_bib(p.read_text(encoding="utf-8", errors="replace"))
    return read_json(Path(out) / "papers" / pid / "refs.json", [])


_long: dict = {}                                # how long the list of a paper is; read again when the file changed


def many(out, pid: str) -> int:
    f = Path(out) / "papers" / pid / "refs.json"
    try:
        at = f.stat().st_mtime_ns
    except OSError:
        return 0
    if _long.get((str(out), pid), (0,))[0] != at:
        _long[str(out), pid] = (at, len(refs.again(read_json(f, []))))
    return _long[str(out), pid][1]


def _papers(out) -> list[dict]:
    from .remind import _script
    return [p for p in _script(Path(out), "library.js").get("papers", []) if not p.get("private")]


def turn(out) -> dict | None:
    """The next paper whose list was not looked at: the one that was opened last, then the newest."""
    d, user, now, best = state(out), read_json(Path(out) / "user.json", {}), time.time(), None
    for p in _papers(out):
        u, was = user.get(p["id"]) if isinstance(user.get(p["id"]), dict) else {}, d["done"].get(p["id"])
        opened = str((u or {}).get("last") or "")
        if was and not (opened and now - was["on"] > OLD) and not (was.get("away", 0) > .5 * max(1, was["n"]) and now - was["on"] > 6 * 3600):
            continue
        key = (opened, str(p.get("added") or ""))
        if (best is None or key > best[0]) and many(out, p["id"]) >= LEAST:
            best = (key, p)
    return best[1] if best else None


def rest(out, hours=20) -> None:
    """The reader stopped the check that runs by itself: not again today."""
    _keep(out, lambda q: q.update(rest=int(time.time() + hours * 3600)))


def go(out, step=lambda *a: None) -> str:
    """One paper, when it has its turn. It is called from time to time, and does nothing without the reader's yes."""
    if (s := state(out))["auto"] is not True or time.time() < s["rest"] or not BUSY.acquire(blocking=False):
        return ""
    try:
        p = turn(out)
        if not p:
            return ""
        study(Path(out), lists(out, p["id"]), scholar.place(out, p["id"]), {"id": p["id"], "title": p["title"], "book": p["id"]}, step)
        return p["id"]
    finally:
        BUSY.release()


def news(out) -> list[dict]:
    """What Warqa has to say about it."""
    d, now = state(out), time.time()
    out_ = []
    for pid, r in sorted(d["done"].items(), key=lambda v: (-v[1].get("bad", 0), -v[1]["on"])):
        k = r.get("bad", 0) + r.get("doubt", 0)
        if k and now - r["on"] < 30 * 86400:
            why = [f"{r['bad']} withdrawn or retracted" if r["bad"] else "", f"{r['doubt']} that may not exist" if r["doubt"] else "", f"{r['look']} from a journal with few marks of trust" if r["look"] else ""]
            out_.append({"key": f"refs-{pid}-{r['bad']}-{r['doubt']}", "kind": "cite", "icon": "warn", "say": f"{k} references of “{r['title'][:80]}” look doubtful." if k > 1 else f"1 reference of “{r['title'][:80]}” looks doubtful.", "why": ", ".join(x for x in why if x) + ".", "act": ["See them", f"research/check/{pid}"], "book": pid})
    out_ = out_[:3]
    if d["auto"] is None and any(many(out, p["id"]) >= LEAST for p in _papers(out)):
        out_.append({"key": "refs-ask", "kind": "news", "icon": "check", "say": "Shall I check the references of your papers by myself?", "why": "I tell you when one was retracted, or when nobody knows it. Only their titles and numbers are sent, to Crossref, arXiv, DBLP and OpenAlex.", "act": ["Yes, check them", "research/check?auto=1"]})
    return out_
