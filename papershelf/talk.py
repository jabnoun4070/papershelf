"""What was said with Warqa. It is kept here, on this computer, so that she can go on after a restart, and so that any mind can take over from another in the middle of a conversation.

A service gets only the last words and a few lines about what came before. What rests on books goes only to those that may see books, and what rests on mail goes to none.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import threading
from pathlib import Path

from . import vault

LOCK = threading.RLock()
KEEP, NEAR = 80, 6                              # rows that stay, rows that are sent


def _file(out) -> Path:
    return Path(out) / "talk.json"


def load(out) -> dict:
    d = vault.load(_file(out), {})
    d = vault.shaped(d, rows=list, gist=str, upto=int, said=dict)
    return {"rows": [r for r in d["rows"] if isinstance(r, dict) and r.get("at")], "gist": d.get("gist") or "", "upto": int(d.get("upto") or 0), "books": bool(d.get("books")), "said": d.get("said") or {}, "wait": d.get("wait") or None}


def _save(out, d) -> None:
    vault.save(_file(out), d)


def clear(out) -> None:
    with LOCK:
        vault.drop(_file(out))


def add(out, *rows: dict) -> None:
    """Rows are {t, me?, books?, mail?, draft?}."""
    with LOCK:
        d, now = load(out), dt.datetime.now().isoformat(timespec="seconds")
        d["rows"] += [{"at": now, **r, "t": str(r["t"])[:1500]} for r in rows if str(r.get("t") or "").strip()]
        cut = max(0, len(d["rows"]) - KEEP)
        d["rows"], d["upto"] = d["rows"][cut:], max(0, d["upto"] - cut)
        _save(out, d)


def recent(out, hours=24) -> list[dict]:
    since = (dt.datetime.now() - dt.timedelta(hours=hours)).isoformat()
    return [r for r in load(out)["rows"] if r["at"] >= since][-NEAR:]


def past(out, books=True) -> list[dict]:
    """The conversation as a mind gets it. books: whether that mind may see what rests on books."""
    d, got = load(out), []
    if d["gist"] and (books or not d["books"]):
        got.append({"role": "system", "content": "Earlier in this conversation: " + d["gist"]})
    for r in recent(out):
        if r.get("mail") or r.get("books") and not books:
            got.append({"role": "assistant" if r.get("me") else "user", "content": "(an answer from the books)" if r.get("books") else "(about a mail)"})
            continue
        got.append({"role": "assistant" if r.get("me") else "user", "content": r["t"][:400]})
    return got


def leans(text: str, flat: str) -> bool:
    """Whether a sentence cannot be understood without what was said before: "and in French?", "make it shorter"."""
    n = len(flat.split())
    return n <= 14 and bool(re.search(r"\b(?:it|this|that|them|these|those|he|she|they|him|her|his|their|same|instead|again|shorter|longer|more|ca|cela|celui|celle|il|elle|ils|elles|lui|leur|meme|encore|plutot|plus (?:court|long)\w*)\b|^(?:and|or|but|also|then|et|ou|mais|aussi|puis|alors|و|او|ثم|لكن)\b|هذا|هذه|ذلك|تلك|نفس|اقصر|اطول", flat)) or n <= 2


def draft(out) -> str:
    """The text that was written last in this conversation."""
    return next((r["draft"] for r in reversed(recent(out, 12)) if r.get("draft")), "")


# ---------- an answer that was given already ----------
def key(text, passages, speak) -> str:
    return hashlib.sha256("\x1f".join([" ".join(text.lower().split()).strip(" ?!."), speak, *(f"{p['id']}{p['page']}{p['text']}" for p in passages)]).encode()).hexdigest()[:20]


def known(out, k) -> dict | None:
    return load(out)["said"].get(k)


def learn(out, k, row: dict) -> None:
    with LOCK:
        d = load(out)
        d["said"] = dict([*((a, b) for a, b in d["said"].items() if a != k), (k, row)][-40:])
        _save(out, d)


# ---------- she waits for a word ----------
def wait(out, row: dict | None) -> None:
    with LOCK:
        d = load(out)
        d["wait"] = {**row, "at": dt.datetime.now().isoformat(timespec="seconds")} if row else None
        _save(out, d)


def waiting(out) -> dict | None:
    w = load(out)["wait"]
    return w if w and w["at"] > (dt.datetime.now() - dt.timedelta(minutes=15)).isoformat() else None


# ---------- a few lines about what came before ----------
def shorten(out, spirit) -> None:
    """When the conversation grows, its older part becomes a few lines. Done quietly, with a light mind, and only when there is much to gain."""
    d = load(out)
    old = d["rows"][d["upto"]:-NEAR]
    if len(old) < 12 or not spirit.settings().get("cloud"):
        return
    books = any(r.get("books") for r in old) or d["books"]
    said = "\n".join(f"{'Warqa' if r.get('me') else 'Reader'}: {r['t'][:300]}" for r in old if not r.get("mail"))
    try:
        got = spirit.whole([{"role": "system", "content": "Write in at most 90 words what matters from this conversation for going on with it: who the reader speaks of, what was decided, what was written, how they like it. Plain sentences, no list."}, {"role": "user", "content": (f"Before: {d['gist']}\n\n" if d["gist"] else "") + said[:6000]}], 200, need="light", books=books)
    except ValueError:
        return
    if got:
        with LOCK:
            now = load(out)
            _save(out, {**now, "gist": got[:900], "upto": max(0, len(d["rows"]) - NEAR), "books": books})
