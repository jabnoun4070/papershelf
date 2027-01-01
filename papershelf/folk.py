"""The book of people: everybody that contacts.py found, one entry for each, with a date on every fact.

Nothing here is for ever. A number, a post, an institute has a first day and a last day on which it was seen. When the newest signature says something else, the old value becomes history; it is not lost.
A mail that looks like a trap, an unasked offer and a picture that has nothing to do with the rest are kept apart, with the reason, and teach nothing about anybody. A name that writes from a new address is not believed before the reader says so.
What the reader corrects stands above what was read, and stays. Everything is on this computer, in contacts.json.
"""
from __future__ import annotations

import datetime as dt
import difflib
import json
import re
import secrets
import threading
import time
from collections import Counter
from pathlib import Path

from . import bonds, terms, trades, vault
from . import contacts as C
from .contacts import AR, SHARED, _flat, _key, acronym, alike, number, same_house, tail

FILE = "contacts.json"
LOCK, _SEEN, _MADE = threading.RLock(), {}, {}
DAY = 86400
AGED = 540 * DAY                                # after this time a value is shown as not seen for long


# ---------- keeping ----------
def load(out) -> dict:
    d = vault.shaped(vault.load(Path(out) / FILE, {}), who=list, src=dict, mail=dict, file=dict, apart=list, ok=list, keep=list, dead=dict, told=list, logo=dict)
    d["who"] = [p for p in d["who"] if isinstance(p, dict) and p.get("id") and p.get("name")]
    d["src"] = {k: v for k, v in d["src"].items() if isinstance(v, dict) and isinstance(v.get("rows"), list)}
    return d


def _save(out, d) -> None:
    d["v"] = C.READ
    vault.save(Path(out) / FILE, d)


def pretty(name: str) -> str:
    """DARAVEL Côme and Côme DARAVEL are easier to read as Côme Daravel."""
    up = lambda w: "".join(x.capitalize() if len(x) > 1 else x for x in re.split(r"([-'’])", w)) if w.isupper() and len(w) > 1 and "." not in w else w
    l = name.split()
    if len(l) == 2 and l[0].isupper() and len(l[0]) > 1 and not l[1].isupper() and not AR.search(name):
        l.reverse()
    return " ".join(up(w) for w in l)


def calm(t: str) -> str:
    """Université De Monastir is written Université de Monastir."""
    return re.sub(r"(?<= )(?:De|Du|Des|Et|La|Le|Of|And|The)(?= )", lambda m: m[0].lower(), t)


class Index:
    """Finds the person of a row among those who are known."""

    def __init__(self, d, sent=()):
        self.d, self.sent, self.by, self.key, self.mail, self.word = d, sent, {}, {}, {}, {}
        for p in d["who"]:
            self.add(p)

    def add(self, p):
        self.by[p["id"]] = p
        for n in [p["name"], *p.get("also", [])]:
            l = self.key.setdefault(_key(n), [])
            if p not in l:
                l.append(p)
            for w in _key(n):
                self.word.setdefault(w, set()).add(p["id"])
        for m in p.get("mail", []):
            self.mail[m] = p

    def apart(self, p, name) -> bool:
        return [p["id"], _flat(name)] in self.d["apart"]

    def find(self, row):
        name, mails = row["name"], [m for m in row.get("mails", []) if not SHARED.search(m)]
        fits = lambda p: not self.apart(p, name) and max((alike(name, n) for n in [p["name"], *p.get("also", [])]), default=0)
        for m in mails:                         # the address tells who it is, also when two people share a name
            if (p := self.mail.get(m)) and (fits(p) or row.get("hd") and not self.apart(p, name) and not C.NETS.search(m)):
                return p                        # and when others write the name differently in their address books
        tails = {tail(x) for x in row.get("phones", [])}
        same = [p for p in self.key.get(_key(name), []) if not self.apart(p, name)]
        if same:
            return max(same, key=lambda p: (bool(tails & set(p.get("tel", []))), any(same_house(row["org"], o) for o in p.get("at", [])) if row.get("org") else False, not (mails and p.get("mail")), -self.d["who"].index(p) if len(same) > 1 else 0))
        for i in {i for w in _key(name) for i in self.word.get(w, ())}:
            if tails & set(self.by[i].get("tel", [])) and fits(self.by[i]):
                return self.by[i]
        return None

    def put(self, row) -> str:
        p, name = self.find(row), row["name"]
        if not p:
            p = {"id": "c" + secrets.token_hex(4), "name": pretty(name)}
            self.d["who"].append(p)
        elif _key(name) not in [_key(n) for n in [p["name"], *p.get("also", [])]]:
            p["also"] = [*p.get("also", []), pretty(name)][:12]
        elif row.get("own") and p["name"].isascii() and not name.isascii() and not AR.search(name):
            p["name"] = pretty(name)            # their own accents are right
        p["mail"] = list(dict.fromkeys([*p.get("mail", []), *(m for m in row.get("mails", []) if not SHARED.search(m))]))[:12]
        p["tel"] = list(dict.fromkeys([*p.get("tel", []), *map(tail, row.get("phones", []))]))[:12]
        if row.get("org") and row["org"] not in p.get("at", []):
            p["at"] = [*p.get("at", []), row["org"]][-8:]
        self.add(p)
        return p["id"]


def enter(d: dict, ix: Index, sid: str, about: dict, rows: list) -> None:
    keep = []
    for r in rows:
        r = {k: v for k, v in r.items() if v}
        if "name" in r and about.get("cls") not in ("trap", "cold", "net"):
            r["w"] = ix.put(r)
        keep.append(r)
    if keep:
        d["src"][sid] = {"first": about["at"], **about, "rows": keep}


def scripts(d: dict) -> None:
    """The Arabic and the Latin spelling of one name become one person, when each fits only the other."""
    far = [p for p in d["who"] if AR.search(p["name"]) and not p.get("gone")]
    if not far:
        return
    from .signoff import _ear
    ear = lambda n: {s for s in _ear(n) if len(s) > 1}
    near = [(p, [ear(n) for n in [p["name"], *p.get("also", [])] if not AR.search(n)]) for p in d["who"] if not AR.search(p["name"]) and not p.get("gone")]
    fits, signs, held, wrong = {}, {}, {}, set()
    for s in d["src"].values():
        for r in s["rows"]:
            if r.get("w") and r.get("post") and (g := rank(r["post"])[0]) in ("lead", "general", "head"):
                held.setdefault(r["w"], set()).add(g)
                if r.get("signed"):
                    signs.setdefault(r["w"], set()).add(g)
    for a in far:
        x = ear(a["name"])
        l = [p for p, k in near if len(x) > 1 and any(len(x & y) > 1 and (x <= y or y <= x) for y in k) and [p["id"], _flat(a["name"])] not in d["apart"]]
        if not l and a["id"] in signs:          # a letter of the name was read badly: somebody with nearly this name who holds the same post
            close = lambda y: len(x) == len(y) > 1 and x & y and all(difflib.SequenceMatcher(None, *w).ratio() > .74 for w in zip(sorted(x - y), sorted(y - x)))
            l = [p for p, k in near if any(close(y) for y in k) and signs[a["id"]] & held.get(p["id"], set())]
            wrong |= {a["id"]} if len(l) == 1 else set()
        if len(l) == 1:
            fits.setdefault(l[0]["id"], []).append(a)
    by = {p["id"]: p for p in d["who"]}
    for i, l in fits.items():
        if len(l) == 1:
            _join(d, by[i], l[0])
            if l[0]["id"] in wrong:             # its spelling is a mistake of the reader, not another way to write it
                by[i]["also"] = [n for n in by[i]["also"] if n != l[0]["name"]]


def _join(d: dict, a: dict, b: dict) -> None:
    a["also"] = [n for n in dict.fromkeys([*a.get("also", []), b["name"], *b.get("also", [])]) if n != a["name"]][:12]
    for k in ("mail", "tel", "hid", "at"):
        a[k] = list(dict.fromkeys([*a.get(k, []), *b.get(k, [])]))[:20]
    a["own"] = {**b.get("own", {}), **a.get("own", {})}
    for s in [*d["src"].values(), *(d.get("was") or {}).values()]:
        for r in s["rows"]:
            if r.get("w") == b["id"]:
                r["w"] = a["id"]
    d["who"] = [p for p in d["who"] if p is not b]


def _again(d: dict) -> None:
    if d.get("v") not in (None, C.READ):        # it reads better now: everything once more, for the same people
        d["was"] = {**d.get("was", {}), **d["src"]}      # it is shown until its turn has come, so that nobody is missing meanwhile
        d["src"], d["mail"], d["file"], d["dead"] = {}, {}, {}, {}
        for p in d["who"]:
            p.pop("at", None)
            if not p.get("own") and not p.get("gone"):      # a name that is not read any more shall not stay for ever
                p["mail"], p["tel"] = [], []


def _left(d: dict, mail=True) -> dict:
    """What was known before and was not read again yet."""
    last = int(d["mail"].get("last") or 0)
    return {k: s for k, s in (d.get("was") or {}).items() if (k[1:] not in d["file"] if k[0] == "f" else k[0] == "m" and mail and int(k[1:]) > last)}


def _done(out, d: dict, papers: dict) -> None:
    """Forgets the old reading when everything had its turn."""
    from . import post
    if d.get("was") and not any(k[0] == "m" or k[1:] in papers for k in _left(d, post.any_(out))):
        d.pop("was")


def _class(m: dict, sent) -> str:
    """What a mail is worth as a witness: ok, list (a company, a newsletter), cold (an unasked offer) or trap."""
    if m["kind"] == "doubt":
        return "trap"
    who = C.human(m["name"] or "", m["addr"] or "")
    if m["addr"] in sent and (who or m["kind"] not in ("subscription", "company", "alert", "bank")):
        return "ok"
    if C.NETS.search((m["addr"] or "").split("@")[-1]):
        name = C.shown(VIA_NET.sub("", m["name"] or ""))
        return "net" if C.named(name) and not C.label(m["addr"]) in _flat(name) else "list"
    if C.cold(m):
        return "cold"
    if m["kind"] in ("subscription", "company", "alert", "bank"):
        return "ok" if who and C.FREE.search(m["addr"].split("@")[-1]) else "list"      # a group of colleagues sends like a newsletter
    if C.ROBOT.search(m["addr"] or "") or m["kind"] == "normal" and not who and not re.match(r"(?:secretar|scolarite|direction|bureau|rh\b|decanat|departement|dept|registr)", m["addr"] or "") and len(C.cuts(m["text"] or "")) < 2:
        return "list"
    return "ok"


VIA_NET = re.compile(r"\s*(?:\(\w+\)|\(?(?:via|a través de|en|sur|on|von|über|من خلال|عبر)\s+\w+\)?)\s*$", re.I)      # Basile Quirou via LinkedIn


def _far(m: dict, cls: str) -> list:
    """What a platform or a company may say: who it is, and nothing about posts, numbers or places. An invitation names somebody and their headline."""
    name = " ".join((m["name"] or "").split())
    if cls == "net":
        name = C.shown(plain_ := VIA_NET.sub("", name))
        x = re.search(rf"^{re.escape(plain_)}[ \t]*\n\n?([^\n]{{3,140}})\n", m["text"] or "", re.M | re.I)
        return [{"name": C.named(name)[0], "post": x[1].strip() if x and not re.search(r"https?:|[?!]$|^\W+$", x[1]) else ""}]
    if C.FREE.search(m["addr"].split("@")[-1]):      # somebody without a whole name is no company
        return []
    name = re.sub(r"[^\w\s.,&'’|()+-]", "", name).strip(" .,|-")
    return [{"house": name if name and "@" not in name else C.label(m["addr"]).capitalize(), "mails": [m["addr"]]}]


def _print(rows: list) -> str:
    return json.dumps([{k: v for k, v in r.items() if k not in ("w", "p")} for r in rows if not r.get("cc")], ensure_ascii=False, sort_keys=True)


COLUMNS = "id, acc, at, name, addr, too, subj, text, kind, links"


def _mail(d, ix, m, own, sent, prints=None) -> None:
    m = {**dict(m), "too": json.loads(m["too"] or "[]"), "links": json.loads(m["links"] or "[]")}
    for a in C.dead(m):
        d["dead"][a] = max(d["dead"].get(a, [0, ""]), [m["at"], f"m{m['id']}"])
        while len(d["dead"]) > 800:
            d["dead"].pop(next(iter(d["dead"])))
    if C.BOUNCE.search(f"{m['addr']} {m['name']}"):
        return
    cls = _class(m, sent)
    rows = _far(m, cls) if cls in ("net", "list") else C.of_mail(m, own, trap=cls == "trap")
    if cls in ("trap", "cold") and not rows:
        rows = [{"house": m["name"] or m["addr"], "mails": [m["addr"]]}]
    if cls in ("trap", "cold"):
        rows = [r for r in rows if not r.get("cc") and not r.get("named")][:4]
    sid, about = f"m{m['id']}", {"at": m["at"], "t": (m["subj"] or "")[:120], "addr": m["addr"], "acc": m["acc"], **({"cls": cls} if cls != "ok" else {})}
    if cls == "trap":
        about["why"] = json.loads(m.get("why") or "[]")[:4] if isinstance(m.get("why"), str) else []
    if prints is not None and (old := prints.get(k := (m["addr"], cls, _print(rows)))):      # the same signature again: only its days are new
        s = d["src"].pop(old, None)
        if s:
            new = m["at"] >= s["at"]
            s.update(first=min(s.get("first", s["at"]), m["at"]), n=s.get("n", 1) + 1, **({"at": m["at"], "t": about["t"]} if new else {}))
            prints[k] = sid if new else old
            d["src"][prints[k]] = s
            return
    enter(d, ix, sid, about, rows)
    if prints is not None and sid in d["src"]:
        prints[k] = sid


def _sent(db) -> dict:
    return {r[0]: r[1] for r in db.execute("SELECT addr, COUNT(*) FROM sent GROUP BY addr")}


def _own(out) -> set:
    from . import post
    s = post.state(out)
    return {a["address"].lower() for a in s["accounts"] + s["past"]}


def from_mail(out, stop=lambda: False) -> int:
    """Read the mails that came since the last time, some hundreds at once. Only what is already on this computer is looked at."""
    n = 0
    while not stop() and (k := _some(out, stop)):
        n += k
        time.sleep(.05)                         # others may write in the book between two rounds
    return n


def _some(out, stop) -> int:
    from . import post
    if not post.any_(out):
        return 0
    own, n = _own(out), 0
    with LOCK:
        d = load(out)
        _again(d)
        last = int(d["mail"].get("last") or 0)
        with post.store(out) as db:
            sent = _sent(db)
            ix = Index(d, sent)
            prints = {(s.get("addr"), s.get("cls", "ok"), _print(s["rows"])): sid for sid, s in d["src"].items() if sid[0] == "m"}
            for m in db.execute(f"SELECT {COLUMNS}, why FROM msg WHERE mine=0 AND id>? ORDER BY id LIMIT 300", (last,)).fetchall():
                if stop():
                    break
                last, n = m["id"], n + 1
                try:
                    _mail(d, ix, m, own, sent, prints)
                except Exception as e:          # one odd mail does not stop the others
                    print(f"The signature of a mail could not be read: {type(e).__name__}", flush=True)
        if n:
            d["mail"]["last"] = last
            scripts(d)
        if n or d.get("was"):
            had = bool(d.get("was"))
            _done(out, d, _papers(out))
            if n or had != bool(d.get("was")):
                _save(out, d)
    if not n:
        students(out)
    return n


def students(out) -> None:
    """Those who handed in an exam by mail, with their class when a list of it is here."""
    from . import classes, handed
    groups = handed.groups(out)
    lists = [r for l in classes.lists(out).values() for r in l] if groups else []
    want: dict = {}
    mine = next((r["org"] for s in load(out)["src"].values() for r in s["rows"] if r.get("org") and r.get("name") and alike(r["name"], _me(out)) == 2), "") if groups else ""
    for g in groups:
        td = g["tags"].get("td") or g["tags"].get("gr")
        near = [r for r in lists if not td or re.search(rf"\b(?:td|gr?|groupe) ?0?{td}\b", _flat(r["post"]))]
        for p in g["who"]:
            r = classes.find(p["name"], near)
            want[f"h{g['key']}-{p['mail']}"] = ({"at": p["at"], "t": g["title"]}, {"name": r["name"] if r else p["name"], "mails": p["all"], "post": r["post"] if r else "Étudiant" + (f", TD{td}" if td else ""), **({"org": o} if (o := (r or (near[0] if td and near else {})).get("org") or mine) else {}), "p": 1, "hand": 1}, p["name"])
    sign = json.dumps([[k, v[1]] for k, v in want.items()], sort_keys=True, ensure_ascii=False)
    with LOCK:
        d = load(out)
        if d.get("hand") == (sign := str(hash_(sign))):
            return
        d["src"] = {k: s for k, s in d["src"].items() if k[0] != "h"}
        for sid, (about, row, sender) in want.items():
            ix = Index(d)
            other = {id(p): p for m in row["mails"] if (p := ix.mail.get(m))}      # the same student under the name of the mails
            enter(d, ix, sid, about, [row])
            me = next((p for p in d["who"] if p["id"] == d["src"][sid]["rows"][0]["w"]), None)
            twin = next((p for p in ix.key.get(_key(row["name"]), []) if p is not me and [p["id"], _flat(sender)] not in d["apart"]), None)
            for p in [*other.values(), *([twin] if twin else [])]:
                if me and p is not me and p in d["who"] and not p.get("own"):
                    _join(d, me, p)
        d["hand"] = sign
        _save(out, d)


def hash_(t: str) -> str:
    import hashlib
    return hashlib.sha256(t.encode()).hexdigest()[:16]


def once_more(out, ids: list[int]) -> None:
    """The reader said that a mail is of another kind: a trap teaches nothing, and what is no trap is read."""
    from . import post
    with LOCK:
        d = load(out)
        with post.store(out) as db:
            sent = _sent(db)
            ix = Index(d, sent)
            for i in ids:
                m = db.execute(f"SELECT {COLUMNS}, why FROM msg WHERE mine=0 AND id=?", (i,)).fetchone()
                d["src"].pop(f"m{i}", None)
                if m:
                    _mail(d, ix, m, _own(out), sent)
        _save(out, d)


def forget_account(out, acc: str) -> None:
    with LOCK:
        d = load(out)
        for k in ("src", "was"):
            if k in d:
                d[k] = {i: s for i, s in d[k].items() if s.get("acc") != acc}
        _save(out, d)


def _papers(out) -> dict:
    from .remind import _script
    return {p["id"]: p for p in _script(Path(out), "library.js").get("papers", [])}


def _stamp(out, p: dict):
    """Which reading a file had. A picture has one of its own, so that the others are not read again when the eyes learn something."""
    from . import gist, posted
    return (gist.READ / 1000 if gist.known(out, p["id"]) else 0) + C.READ + posted.READ / 10 * ("picture" in (p.get("what") or "").lower()) + trades.READ / 100 * (p.get("kind") in C.trades_of)


def rows_apart(out, ids: list, step) -> dict:
    """What stands in these files, read in a process of its own. Nothing is written here."""
    papers, own, got = _papers(out), _own(out), {}
    for n, p in enumerate(papers[i] for i in ids if i in papers):
        step(n, len(ids), "contacts")
        got[p["id"]] = _said(out, p, own)
    return got


def _said(out, p: dict, own) -> list:
    try:
        return bonds.rows_of(out, p, C.of_file(out, p, own))
    except Exception as e:                      # one odd file does not stop the others
        print(f"The contacts of a file could not be read: {type(e).__name__}", flush=True)
        return []


def from_files(out, step=lambda *a: None, stop=lambda: False, helper=None) -> int:
    """Read the files that are new in the library."""
    try:
        now = (Path(out) / "data" / "library.js").stat().st_mtime_ns
    except OSError:
        return 0
    if _SEEN.get(str(out)) == now:              # nothing new on the shelves since the last look
        return 0
    papers = _papers(out)
    with LOCK:
        d = load(out)
        old = d.get("v") not in (None, C.READ)
        wait = [p for i, p in papers.items() if (old or d["file"].get(i) != _stamp(out, p)) and not p.get("private") and not p.get("edition_of")]
        if not wait:
            _SEEN[str(out)] = now
            return 0
    own, got, all_ = _own(out), {}, 0

    def keep() -> int:
        """What was read so far goes into the book of people: a program that is closed in the middle loses little."""
        if not got:
            return 0
        with LOCK:
            d = load(out)
            _again(d)
            ix = Index(d)
            for i, rows in got.items():
                p = papers[i]
                pic = "picture" in (p.get("what") or "").lower()
                enter(d, ix, "f" + i, {"at": int(p.get("changed") or time.time()), "t": (p.get("title") or p["file"])[:120], **({"cls": "pic"} if pic and not any(r.get("said") or r.get("work") or r.get("shown") for r in rows) else {"cls": "paper"} if rows and all(r.get("paper") for r in rows) else {})}, rows)
                d["file"][i] = _stamp(out, p)
            for k in [k for k in d.get("was") or {} if k[0] == "f" and k[1:] in got]:
                d["was"].pop(k)
            scripts(d)
            _done(out, d, papers)
            d.pop("hand", None)                     # a new list of a class may name those who sent something
            _save(out, d)
        n = len(got)
        got.clear()
        return n
    for n in range(0, len(wait), 40) if helper and len(wait) > 3 else ():      # many of them: apart, forty at a time, so that a stop loses little
        from . import apart
        from .keeper import Stopped

        def tell(k=0, _=0, __=None):
            if stop():
                raise Stopped
            step(n + k, len(wait), "contacts")
        try:
            got.update(helper.call("folk:rows_apart", str(out), [p["id"] for p in wait[n:n + 40]], step=tell))
        except Stopped:
            break
        except apart.Broke:                     # one of the forty broke the helper: each alone, and the bad one is left out
            for p in wait[n:n + 40]:
                try:
                    got.update(helper.call("folk:rows_apart", str(out), [p["id"]], step=tell))
                except Stopped:
                    break
                except apart.Broke:
                    got[p["id"]] = []
        if len(got) >= 200:
            all_ += keep()
    for n, p in enumerate(wait if not helper or len(wait) <= 3 else ()):
        if stop():
            break
        step(n, len(wait), "contacts")
        got[p["id"]] = _said(out, p, own)
    all_ += keep()
    if all_:
        students(out)
    return all_


def reread(out, pid: str) -> None:
    """The reader checked the names of a cover: what the book knows from it is worked out again."""
    p = _papers(out).get(pid)
    if not p:
        return
    rows = bonds.rows_of(out, p, C.of_file(out, p, _own(out)))
    with LOCK:
        d = load(out)
        old = d["src"].pop("f" + pid, {})
        enter(d, Index(d), "f" + pid, {**{k: v for k, v in old.items() if k not in ("rows", "first")}, "at": int(old.get("at") or p.get("changed") or time.time()), "t": (p.get("title") or p["file"])[:120]}, rows)
        d["file"][pid] = _stamp(out, p)
        _save(out, d)


# ---------- posts, by what they mean ----------
RANKS = [       # (group, order, one holder at a time?, words). The first that fits is taken
    ("client", 52, 0, r"^(?:client\w*|customer|buyer|patiente?|acheteu\w+|(?:ال)?(?:حريف|زبون|عميل|مشتري))$"),
    ("owner", 46, 0, r"^(?:proprietaire|bailleu\w+|owner|landlord|landlady|locataire|preneu\w+|tenant|(?:ال)?(?:مالك|موجر|متسوغ))$"),
    ("tech", 30, 0, r"^مهندس"),
    ("conf", 60, 0, r"\b(?:chairs?|chairman|chairwoman|program committee)\b"),
    ("press", 62, 0, r"\b(?:editor\w*|editeur|editrice|redact\w+|publish\w+|journalist\w*)\b"),
    ("doc", 45, 0, r"\b(?:doctorant\w*|phd (?:student|candidate|researcher)|doctoral (?:student|candidate|researcher)|stagiaire|intern)\b"),
    ("student", 70, 0, C.STUDY.pattern + r"|\b(?:etudiante?s?|student|eleve|undergraduate)\b(?! (?:recruit|affairs|service|success|union))"),
    ("lead", 2, 0, r"\bvice[ -]?(?:president|doyen|rect|dean|chancellor)\w*|\b(?:deputy|assistant|associate|adjoint\w*) (?:director|dean|head|directeur|directrice|president)\b|direct(?:eur|rice)(?: general\w*)? (?:adjoint|delegue|des etudes|des stages)\w*|نايب"),
    ("lead", 1, 0, r"^صاحب[هة]? (?:ال)?(?:محل|شركه|مطعم|ورشه|موسسه|مغازه)"),
    ("lead", 1, 1, r"\b(?:president\w*|rect(?:eur|or|rice)|chancellor|doyen(?:ne)?|dean|ministre|minister|maire|mayor|headmaster|proviseure?|principal(?! \w)|gerante?|ceo|chief executive|managing director|founder|director general|direct(?:eur|rice) general\w*)\b|رييس|عميد"),
    ("lead", 1, 1, r"^\W*(?:le |la |the )?(?:direct(?:eur|rice|or))\W*(?:$|,)|^(?:ال)?مدير[هة]?$|^(?:ال)?مدير (?:ال)?عام"),
    ("lead", 1, 0, r"\bdirect(?:eur|rice|or)\b|\bc[a-z]o\b|\bchief\b.*officer|مدير"),
    ("general", 5, 1, r"\bsecretaire general\w*|\bsecretary general\b|\bregistrar\b|(?:ال)?كاتب (?:ال)?عام"),
    ("head", 10, 0, r"\bchef(?:fe)?s? (?:de|du|d)\b|\bhead\b|\bresponsables?\b|\bmanager\b|\blead(?:er)?\b|\bsupervisor\b|\bcoordinat\w+|\bcharge\w* (?:de|des|du)\b|مسوول|منسق|رييس مصلحه"),
    ("teach", 20, 0, r"\bprofess\w+|\blecturer\b|\bmaitres?\b|\benseign\w+|\bteacher\b|\btutor\b|\bassistante? (?:professor|contract\w+|technolog\w+|hospital\w*)|\bpost ?-?doc\w*|\bcherche\w+|\bresearch\w*|\bscientist\b|\binvestigator\b|\bfellow\b|\bdoct(?:eur|or)\b|استاذ|باحث|محاضر"),
    ("craft", 44, 0, trades.CRAFT.pattern),
    ("tech", 30, 0, r"\bingenieu\w+|\bengineer\w*|\btechnicien\w*|\btechnician\b|\bdevelop\w+|\barchitect\w*|\bdata\b|\banalyst\w*|\bdesigner\b|مهندس|تقني"),
    ("health", 32, 0, r"\bmedecin\w*|\bphysician\b|\bsurgeon\b|\binfirmi\w+|\bnurse\b|\bpharmac\w+|\bpsycholog\w+|\bdentist\w*|طبيب"),
    ("law", 34, 0, r"\bavocat\w*|\blawyer\b|\battorney\b|\bcounsel\b|\bnotaire\b|\bhuissier\b|\bgreffi\w+|محام"),
    ("office", 40, 0, r"\bsecretaire\b|\bsecretary\b|\bassistante?\b|\badministrat\w+|\bcomptable\b|\baccountant\b|\bofficer\b|\bagent\b|\bressources humaines\b|\bhuman resources\b|\bhr\b|كاتب"),
    ("trade", 50, 0, r"\bcommercial\w*|\bsales\b|\baccount\b|\bmarketing\b|\bclient\w*|\bcustomer\b|\bvend\w+|\bacheteu\w+|\bbuyer\b"),
]
RANKS = [(g, n, u, re.compile(r)) for g, n, u, r in RANKS]


def rank(post: str, unit="") -> tuple[str, int, bool]:
    """(the group of a post, its place in the house, whether only one can hold it)."""
    f = _flat(post)
    if not f:
        return ("office", 41, False) if re.search(r"ressources humaines|human resources|scolarite|secretariat", _flat(unit)) else ("other", 90, False)
    return next(((g, n, bool(u) and not unit) for g, n, u, rule in RANKS if rule.search(f)), ("other", 80, False))


# What a letter in Arabic calls a post, in the words that the same people use in French
SAME = [(r"نايب(?:ه)? رييس (?:ال)?جامعه", "Vice-président de l’université"), (r"رييس(?:ه)? (?:ال)?جامعه", "Président de l’université"), (r"(?:ال)?كاتب(?:ه)? (?:ال)?عام(?:ه)?", "Secrétaire général"), (r"(?:ال)?مدير(?:ه)? (?:ال)?عام(?:ه)?", "Directeur général"), (r"(?:ال)?مدير(?:ه)?", "Directeur"),
        (r"(?:ال)?عميد(?:ه)?", "Doyen"), (r"نايب(?:ه)? (?:ال)?رييس(?:ه)?", "Vice-président"), (r"رييس(?:ه)? (?:ال)?(?:قسم|مصلحه)", "Chef de service"), (r"(?:ال)?رييس(?:ه)?", "Président"), (r"مدير (?:ال)?دراسات", "Directeur des études")]


def french(post: str, she=False) -> str:
    t = next((f for r, f in SAME if re.fullmatch(r, _flat(post))), post)
    return re.sub(r"^Directeur", "Directrice", re.sub(r"^(Vice-président|Président|Secrétaire général|Doyen(?=$)|Chef(?= ))", lambda m: m[1] + {"Doyen": "ne", "Chef": "fe"}.get(m[1], "e"), t)) if she and t != post else t


def _spelled(rows: dict) -> None:
    """The head of a scan is read with a wrong letter here and there: the house is written as others write it."""
    far = [r["org"] for l in rows.values() for r, _ in l if r.get("org") and not AR.search(r["org"]) and len(r["org"]) > 9]
    best, plain = Counter(o for o in far if not o.isascii()), {}
    for i, l in rows.items():                   # INST SUPERIEUR of a form is the Institut Supérieur of everybody else
        for n, (r, s) in enumerate(l):
            if (o := r.get("org") or "") and o.isascii() and len(o) > 24:
                if o not in plain:
                    plain[o] = max((x for x in best if same_house(x, o) and len(x) > 24), key=lambda x: (x[0].isupper(), best[x]), default="")
                if plain[o]:
                    l[n] = ({**r, "org": plain[o]}, s)
    far = [r["org"] for l in rows.values() for r, _ in l if r.get("org") and not AR.search(r["org"]) and len(r["org"]) > 9]
    clean = {r["org"] for l in rows.values() for r, _ in l if r.get("org") and AR.search(r["org"]) and not r.get("signed")}
    for i, l in rows.items():
        for n, (r, s) in enumerate(l):
            if r.get("signed") and AR.search(r.get("org") or "") and r["org"] not in clean:
                near = max(clean, key=lambda o: difflib.SequenceMatcher(None, _flat(o)[:len(r["org"]) + 6], _flat(r["org"])).ratio(), default="")
                if near and difflib.SequenceMatcher(None, _flat(near)[:len(r["org"]) + 6], _flat(r["org"])).ratio() > .82:
                    r = {**r, "org": near}
                    l[n] = (r, s)
            if r.get("signed") and AR.search(r.get("org") or "") and not AR.search(r["name"] if len(l) == 1 else next((x["name"] for x, _ in l if x.get("name") and not AR.search(x["name"])), r["name"])):
                if same := [o for o in far if same_house(o, r["org"])]:      # they write their name in Latin letters: their house too
                    l[n] = ({**r, "org": max(set(same), key=lambda o: (same.count(o), o[:1].isupper()))}, s)


# ---------- one person ----------
def doubted(p: dict, rows: list, d: dict, sent) -> set:
    """The addresses from which this name writes, but which nothing confirms. Perhaps a new address, perhaps a namesake, perhaps a cheat.
    Believed are: the first address that was seen, every address that the reader writes to or said yes to, one of the same house, one that signs with a number already known, and one that a believed address announces or that others use."""
    by: dict = {}
    for r, s in rows:
        if r.get("own") and s.get("addr") and not SHARED.search(s["addr"]):
            by.setdefault(s["addr"], []).append((r, s))
    if len(by) < 2:
        return set()
    house = lambda a: "" if C.FREE.search(a.split("@")[-1]) else a.split("@")[-1]
    ok = {a for a in by if a in sent or [p["id"], a] in d["ok"]} or {min(by, key=lambda a: min(s["first"] for _, s in by[a]))}
    grown = True
    while grown:
        grown = False
        tel = {tail(x) for a in ok for r, _ in by[a] for x in r.get("phones", [])}
        said = {m for r, s in rows if s.get("addr") in ok or s.get("addr") not in by for m in r.get("mails", [])}      # announced, or named by somebody else
        for a, l in by.items():
            if a not in ok and (house(a) and house(a) in {house(x) for x in ok} or a in said or tel & {tail(x) for r, _ in l for x in r.get("phones", [])}):
                ok.add(a)
                grown = True
    return set(by) - ok


BIG = re.compile(r"\buniversit|minist|جامعه|وزاره")
FIELDS = ("phones", "fax", "mails", "web", "street", "social")


def _facts(rows: list, k: str, odd: set) -> list:
    """Every value of one kind with its days: [{v, first, last, n, s, own, told, ask, moved}]."""
    got: dict = {}
    for r, s in rows:
        for v in [r[k]] if isinstance(r.get(k), str) else r.get(k, []):
            t = tail(v) if k in ("phones", "fax") else v.lower() if k != "street" else _flat(v)
            ask = s.get("addr") in odd
            x = got.get(t)
            if not x:
                x = got[t] = {"v": v, "first": s["first"], "last": s["at"], "n": 0, "s": s["id"], "p": r.get("p", 1), "ask": ask}
            x["ask"] = x["ask"] and ask
            x["n"] += s.get("n", 1)
            x["first"] = min(x["first"], s["first"])
            if s["at"] >= x["last"]:
                x.update(last=s["at"], s=s["id"], p=r.get("p", 1))
            if k == "phones" and v.startswith("+") and not x["v"].startswith("+"):
                x["v"] = v
            for f in ("own", "moved", "card"):
                if r.get(f):
                    x[f] = max(x.get(f, 0), s["at"])
    return list(got.values())


def _retire(l: list, now: float) -> None:
    """A value is history when the same person signs with another one later, and it was not seen since."""
    for x in l:
        for y in l:
            if y is x or y["ask"] or x.get("old"):
                continue
            if y.get("moved") and x["last"] <= y["moved"] and x is not y and not x.get("moved", 0) > y["moved"] or y.get("own") and x.get("own") and y["first"] > x["last"]:
                x["old"] = y["first"]
        if not x.get("old") and x["last"] < now - AGED:
            x["aged"] = 1


def card(p: dict, rows: list, d: dict, now: float, sent=()) -> dict:
    """One person: what holds now, what held before, and what waits for a word of the reader."""
    own, hid = p.get("own", {}), {_flat(str(x)) for x in p.get("hid", [])}
    out = {"id": p["id"], "name": p["name"], "also": p.get("also", [])}
    odd = doubted(p, rows, d, sent)
    left = max((s["at"] for r, s in rows if r.get("left") and s.get("addr") not in odd), default=0)
    for k in FIELDS:
        l = _facts(rows, k, odd)
        _retire(l, now)
        for x in l:
            if k == "mails" and x["v"] in d["dead"] and d["dead"][x["v"]][0] >= x["last"]:
                x["dead"], x["old"] = 1, x.get("old") or d["dead"][x["v"]][0]
        mine = [{"v": v, "mine": 1, "last": own.get("day", 0)} for v in own.get(k, [])]
        have = {tail(x["v"]) if k in ("phones", "fax") else x["v"].lower() for x in mine}
        l = [x for x in l if _flat(x["v"]) not in hid and (tail(x["v"]) if k in ("phones", "fax") else x["v"].lower()) not in have]
        l.sort(key=lambda x: (bool(x.get("old")), x["ask"], -bool(x.get("own")), -x["last"]))
        out[k] = mine + [{a: b for a, b in x.items() if b or a in ("v",)} for x in l][:12]
    out["posts"] = _posts(p, rows, odd, hid, own, left, now)
    for k in ("does", "asked"):
        seen = {}
        for r, s in sorted(rows, key=lambda x: -x[1]["at"]):
            if bool(r.get("asked")) == (k == "asked"):
                when = r.get("term") or (terms.of("", [x[0] for x in r.get("days", [])][:1]) if k == "does" else None)
                for t in r.get("does", []):
                    x = seen.setdefault(_flat(t), {"t": t, "s": s["id"], "p": r.get("p", 1), "at": s["at"]})
                    if when and [*when, s["id"], r.get("p", 1)] not in x.setdefault("terms", []):
                        x["terms"].append([*when, s["id"], r.get("p", 1)])
        out[k] = sorted(seen.values(), key=lambda x: [-v for v in max((t[:2] for t in x.get("terms", [])), default=[0, 0])])[:80]
    if (plan := terms.plan(out["does"], terms.at(dt.date.fromtimestamp(now))))["terms"]:
        out["plan"] = plan
    out["title"] = next((r["title"] for r, _ in rows if r.get("title")), "")
    out["marks"] = [{"t": k, "v": v, "s": s["id"], "p": r.get("p", 1), "b": s["t"]} for r, s in sorted(rows, key=lambda x: -x[1]["at"]) for k, v in (r.get("marks") or {}).items()][:12]
    seen = {}
    for r, s in sorted(rows, key=lambda x: -x[1]["at"]):
        if s["id"] not in seen and not (r.get("cc") and seen):
            seen[s["id"]] = {"id": s["id"], "t": s["t"], "at": s["at"], "p": r.get("p", 1), "n": s.get("n", 1)}
    out["n"], out["src"] = sum(x["n"] for x in seen.values()), list(seen.values())[:12]
    out["last"], out["first"] = max((s["at"] for _, s in rows), default=0), min((s["first"] for _, s in rows), default=0)
    out["note"], out["left"] = own.get("note", ""), left
    out["ring"] = _ring(p, rows, d)
    return {k: v for k, v in out.items() if v not in ([], "", 0, None)}


LADDER = ("assist", "ma", "mc", "prof")


def step_(x: dict) -> int:
    """The place of a grade on the ladder of a university, 0 when it stands on none."""
    k = bonds.sub(x["post"], "", rank(x["post"])[0]) if x["post"] else ""
    return LADDER.index(k) + 1 if k in LADDER else 0


def _posts(p, rows, odd, hid, own, left, now) -> list:
    posts, alone = [], []
    shut = lambda t: t.rsplit("(", 1)[0].strip(" ,-–") if t.count("(") > t.count(")") and len(t.rsplit("(", 1)[0]) > 8 else t      # a line that was cut in a bracket
    fuller = lambda a, b: a if len(a) >= len(b) else b
    same = lambda e: {w for w in re.findall(r"[\w\u0620-\u064a]+", _flat(f"{e['post']} {e['unit']} {e['org']}")) if w not in C.NOISE and w not in ("chez", "phd", "hdr", "msc")}
    clear = lambda e: bool(e["post"] and e["org"]) * 2 + (not set(_flat(e["org"]).split()) & set(_flat(e["post"]).split()) - C.NOISE) - (("," in e["post"]) + (" at " in e["post"])) / 4
    for r, s in sorted(rows, key=lambda x: (-bool(x[0].get("own")), -x[1]["at"])):
        post, unit, org = (shut(r.get(k, "")) for k in ("post", "unit", "org"))
        if not (post or unit or org) or r.get("left"):
            continue
        if r.get("signed"):
            post = re.sub(r"^(?:[Ll][ea] |[Ll]['’])", "", post)
            post = post if AR.search(p["name"]) else french(post, bool(re.search(r"ة$", r.get("title") or "")))
        if re.search(r"(?i)\bchairs\b", post):
            post = re.sub(r"(?i)[,;]?\s*\b(?:dr|pr|prof)\.? [\w' -]+$", "", post)      # the chairs themselves stand behind their title
        if (m := re.match(r"(.{6,}), ([A-Z][A-Za-z]{2,9})$", post)) and sum(x.isupper() for x in m[2]) > 2 and (not org or BIG.search(_flat(org))) and acronym(unit) != m[2]:
            post, org = m[1], m[2]              # Maître de conférences, ISITCom
        ask = s.get("addr") in odd
        e = {"post": post[:1].upper() + post[1:], "unit": unit, "org": calm(org), "first": s["first"], "last": s["at"], "s": s["id"], "p": r.get("p", 1), "n": s.get("n", 1), "ask": ask, **{f: s["at"] for f in ("own", "named", "said") if r.get(f)}, **({"since": r["since"]} if r.get("since") else {})}
        if not post and not unit:
            alone.append(e)
            continue
        a, w = _flat(post), same(e)
        if re.fullmatch(r"(?:co-?)?chairs?|responsables?|members?|membres?", a) and not unit and not org:
            continue                            # says nothing without its place
        x = next((x for x in posts if x["ask"] == ask and post and x["post"] and (len(w) > 1 and same(x) == w or min(len(w), len(same(x))) > 6 and len(w & same(x)) > .7 * min(len(w), len(same(x))))), None)
        if x:                                   # the same words in another order, or “at” instead of a comma: one post, and the clearer writing stays
            x.update(first=min(x["first"], e["first"]), last=max(x["last"], e["last"]), n=x["n"] + e["n"], **{f: max(x.get(f, 0), e[f]) for f in ("own", "named", "said") if e.get(f)})
            if clear(e) > clear(x) or clear(e) == clear(x) and len(w) > len(same(x)):
                x.update(post=e["post"], unit=unit, org=e["org"])
            continue
        kind = bonds.sub(post, "", rank(post)[0]) if post and org else ""
        if kind in ("prof", "mc", "ma", "assist", "teach", "doc") and (x := next((x for x in posts if x["ask"] == ask and x["post"] and x["org"] and same_house(org, x["org"]) and any(q["s"] == kind for q in bonds.pieces(x, rank))), None)):
            x.update(first=min(x["first"], e["first"]), last=max(x["last"], e["last"]), n=x["n"] + e["n"])      # Professor and Professeur des universités at one faculty: the same post in two languages
            continue
        x = next((x for x in posts if x["ask"] == ask and (not a or not x["post"] or a in _flat(x["post"]) or _flat(x["post"]) in a) and (not org or not x["org"] or same_house(org, x["org"]) or BIG.search(_flat(org)) and not BIG.search(_flat(x["org"]))) and (not unit or not x["unit"] or _flat(unit)[:20] == _flat(x["unit"])[:20])), None)
        if x:
            x.update(first=min(x["first"], e["first"]), last=max(x["last"], e["last"]), n=x["n"] + e["n"], post=fuller(x["post"], e["post"]), unit=fuller(x["unit"], unit))
            if org and (not x["org"] or BIG.search(_flat(x["org"])) and not BIG.search(_flat(org))):
                x["org"] = org
            for f in ("own", "named", "said"):
                if e.get(f):
                    x[f] = max(x.get(f, 0), e[f])
        else:
            posts.append(e)
    strong = [y for y in posts if (y.get("own") or y.get("named")) and y["post"] and not y["ask"]]
    for x in posts:                             # what was signed later stands above what was signed before
        for y in strong:
            if y is not x and x["last"] < y["first"] and (x.get("own") or x.get("named") or x["last"] < y["first"] - 180 * DAY):
                x["old"] = min(x.get("old") or y["first"], y["first"])
        if left and x["last"] <= left:
            x["old"] = min(x.get("old") or left, left)
        up = [y for y in posts if y.get("said") and not y["ask"] and 0 < step_(x) < step_(y) and not (x.get("own") and x["own"] > y["last"])]
        if up:                                  # “my promotion to full professor”: the grade before it is history, whatever day its file was copied
            x["old"] = min(y["first"] for y in up)
            for y in up:
                y["org"] = y["org"] or x["org"]
        if not x.get("old") and x["last"] < now - AGED:
            x["aged"] = 1
    for x in sorted(alone, key=lambda e: -e["last"]):      # only a house, without a post
        if y := next((y for y in posts if y["org"] and same_house(x["org"], y["org"])), None):
            y.update(first=min(y["first"], x["first"]), last=max(y["last"], x["last"]) if not y.get("old") else y["last"], n=y["n"] + x["n"])
        else:
            posts.append(x)
    if any(x["org"] and not BIG.search(_flat(x["org"])) for x in posts):      # “at the university” says nothing beside an institute of it
        posts = [x for x in posts if x["post"] or x["unit"] or not BIG.search(_flat(x["org"]))]
    if not AR.search(p["name"]):                # one language for one place
        for x in posts:
            if AR.search(x["org"]):
                x["org"] = next((r["org"] for r, _ in rows if r.get("org") and not AR.search(r["org"]) and same_house(r["org"], x["org"])), x["org"])
    if any(own.get(k) is not None for k in ("post", "unit", "org")):
        now_ = [x for x in posts if not x.get("old")]
        first = {"post": "", "unit": "", "org": "", **{k: now_[0][k] for k in ("post", "unit", "org") if now_}, **{k: own[k] for k in ("post", "unit", "org") if own.get(k) is not None}, "last": own.get("day") or int(now), "first": own.get("day") or int(now), "mine": 1}
        day = own.get("day") or 0
        newer = [x for x in posts if x.get("own") and day and x["first"] > day and _flat(x["post"]) != _flat(first["post"])]      # they sign with something new since then
        if newer:
            first["old"] = min(x["first"] for x in newer)
            posts = [*newer, first, *[x for x in posts if x not in newer and x not in now_[:1]]]
        else:
            posts = [first, *[x for x in posts if x is not (now_[0] if now_ else None)]]
    posts = [x for x in posts if (x["post"] or x["unit"] or x["org"]) and _flat(f"{x['post']}|{x['org']}") not in hid]
    for x in posts:
        x["g"], x["o"], x["one"] = rank(x["post"], x["unit"])
        end, year = terms.ends(x["post"], f"{x['unit']} {x['org']}", x.get("last") or now, x["g"] == "student") if not x.get("mine") else (0, "")
        if year:                                # ING3 and “ACIIDS 2027 Chair” end by themselves
            x["year"] = year
            if now > end and not x.get("old"):
                x["old"] = int(end)
    posts.sort(key=lambda x: (bool(x.get("old")), bool(x.get("ask")), not x.get("mine"), not x["post"], x["o"], -x["last"]))
    return [{a: b for a, b in x.items() if b or a in ("post", "unit", "org", "g", "o")} for x in posts][:10]


def _ring(p: dict, rows: list, d: dict) -> str:
    """How near somebody stands: in (people of the reader), list (companies and newsletters), far (authors of papers), loose (a picture that is linked to nothing)."""
    if p.get("own") or p["id"] in d["keep"]:
        return "in"
    kinds = {s.get("cls", "ok") if not r.get("card") else "ok" for r, s in rows}
    return "in" if "ok" in kinds else "list" if "list" in kinds else "loose" if "pic" in kinds else "far"


# ---------- everybody ----------
def _me(out) -> str:
    from . import forms
    try:
        return (forms.me(out)["facts"].get("name") or "").strip()
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def _names(who: list, rows: dict) -> None:
    """The best way to write each name: whole, the first name before the family name, as they write it themselves."""
    first, last = {}, {}
    raw = {i: [(r["name"], (6 if r.get("own") else 4 if r.get("hd") and not r.get("cc") else 1 if r.get("cc") else 3) * min(s["n"], 4)) for r, s in l if r.get("name")] for i, l in rows.items()}
    small = lambda w: w.lower().strip(".'’") in C.SMALL
    for l in raw.values():
        for n, k in l:                          # Côme DARAVEL and Côme Ben Quirou say which one is the family name
            w = n.split()
            if AR.search(n) or not 1 < len(w) < 6:
                continue
            up = [len(x) > 2 and x.isupper() for x in w]
            if any(up) and not all(up):
                for x, u in zip(w, up):
                    if not small(x):
                        (last if u else first)[_flat(x)] = (last if u else first).get(_flat(x), 0) + 1
            elif len(w) > 2 and small(w[1]) and not small(w[0]):
                first[_flat(w[0])] = first.get(_flat(w[0]), 0) + 1
    known = lambda w: first.get(_flat(w), 0) - last.get(_flat(w), 0)
    for p in who:
        l = raw.get(p["id"], [])
        if p.get("own", {}).get("name") or not l:
            continue
        votes: dict = {}
        for n, k in l:
            if bool(AR.search(n)) == bool(AR.search(p["name"])):
                v = votes.setdefault(_key(n), {"k": 0, "l": {}})
                v["k"] += k
                v["l"][n] = v["l"].get(n, 0) + k
        if not votes:
            continue
        whole = lambda key: sum(len(w) > 2 for w in key)
        key = max(votes, key=lambda k: (min(whole(k), 2), votes[k]["k"] + whole(k)))
        order = lambda n: (lambda w: (5 if any(x.isupper() and len(x) > 2 for x in w[1:]) and not w[0].isupper() else -5 if w[0].isupper() and len(w[0]) > 2 and not w[-1].isupper() else 0) + (known(w[0]) > known(w[-1])) * 2 - (known(w[0]) < known(w[-1])) * 2)(n.split())
        best = max(votes[key]["l"], key=lambda n: (order(n), sum(not c.isascii() for c in n), votes[key]["l"][n]))
        w = best.split()
        if len(w) == 2 and not AR.search(best) and order(best) < 0:
            best = " ".join(reversed(w)) if known(w[-1]) > known(w[0]) or w[0].isupper() else best
        best = pretty(" ".join(x if not x.isupper() or len(x) < 3 else x.capitalize() if "-" not in x and "'" not in x and "’" not in x else x for x in best.split()))
        p["also"] = [n for n in dict.fromkeys([*p.get("also", []), p["name"]]) if n != best and _key(n) != _key(best)]
        p["name"] = best[:1].upper() + best[1:]


def _offices(d: dict, own: set) -> set:
    """The short names of houses that stand behind an @ of several people: fsm in x@fsm.example. A “name” made of them is an office."""
    seen: dict = {}
    for s in d["src"].values():
        for a in [s.get("addr") or "", *(m for r in s["rows"] if isinstance(r, dict) for m in r.get("mails", []))]:
            if "@" in a and not C.FREE.search(a.split("@")[-1]):
                for w in a.split("@")[-1].split(".")[:-1]:
                    if 1 < len(w) < 8:
                        seen.setdefault(w, set()).add(a.split("@")[0])
    return {w for w, l in seen.items() if len(l) > 1 and not any(w in (t := re.split(r"[\W\d_]+", x)) and len(t) > 1 for x in l)} - {"com", "net", "org", "edu", "mail", "co", "ac"}


OFFICE = set("finance admin administration service scolarite bureau secretariat contact info support team committee committees editorial office department departement wallet store shop news stage stages rectorat decanat examens examen direction".split())


def _sound(name: str, known: set) -> str:
    """A house by its name alone: no sign, no code of a form, no half bracket, and not the name of a person."""
    n = re.split(r"\s*[\U0001F000-\U0001FAFF\u2600-\u27BF]", name)[0].strip(" -–|,;")
    n = n.rsplit("(", 1)[0].strip() if n.count("(") > n.count(")") else n
    if len(n) < 2 or C.CODE.fullmatch(n) or (k := _key(n)) and len(k) > 1 and k in known or n.split()[-1] in C.WEAK or n.lower() in C.WEAK:
        return ""
    return n


def _nearer(rows: dict) -> None:
    """A plan of exams that names only the university: when most of its teachers whose institute is known are of one institute, it is the plan of that one."""
    plans, homes = {}, {}
    for i, l in rows.items():
        for r, s in l:
            if r.get("does") and r.get("org") and BIG.search(_flat(r["org"])):
                plans.setdefault(s["id"], []).append(i)
            elif (o := " ".join(x for x in (r.get("unit"), r.get("org")) if x)) and not r.get("asked"):
                homes.setdefault(i, set()).update(x for x in [r.get("org", ""), *re.findall(r"\b[A-Z]{4,8}\b", o)] if x and not BIG.search(_flat(x)))
    for sid, ids in plans.items():
        votes: list = []
        for i in {i for i in ids if homes.get(i)}:
            for o in homes[i]:
                if v := next((v for v in votes if same_house(v[0], o)), None):
                    v[1].add(i)
                    v[0] = max(v[0], o, key=len)
                else:
                    votes.append([o, {i}])
        known = len({i for i in ids if homes.get(i)})
        if len(set(ids)) > 7 and votes and len((top := max(votes, key=lambda v: len(v[1])))[1]) > 2 and len(top[1]) > .5 * known:
            for i in set(ids):
                rows[i] = [({**r, "org": top[0]} if s["id"] == sid and r.get("does") else r, s) for r, s in rows[i]]


def _apart(p: dict, short: set) -> str | None:
    """None for a person; else the name without the words of an office, or nothing when no person is left."""
    w = p["name"].split()
    if AR.search(p["name"]):
        return None
    odd = [x for x in w if _flat(x) in short or _flat(x) in OFFICE or len(x) > 3 and not re.search(r"[aeiouy]", _flat(x))]
    if not odd:
        return None
    left = [x for x in w if x not in odd]
    return " ".join(left) if sum(len(x) > 2 for x in left) > 1 else ""


_LOGOS: dict = {}


def _logos(out) -> int:
    """What the logos say about names. Their file changes with every page that is looked at, and that is no reason to make everything again."""
    from . import logos
    try:
        s = (Path(out) / "logos" / "logos.json").stat()
    except OSError:
        return 0
    now = (str(out), s.st_mtime_ns, s.st_size)
    if _LOGOS.get("at") != now:
        _LOGOS.update(at=now, sign=hash(str([(k, i["name"], i["guess"], i["yours"], i["own"]) for k, i in logos.load(out)["items"].items()])))
    return _LOGOS["sign"]


def _shelves(out) -> int:
    """What the page takes from the books. The list is written again every few minutes while files are read, and mostly nothing of this is new."""
    f = Path(out) / "data" / "library.js"
    try:
        s = f.stat()
    except OSError:
        return 0
    at = s.st_mtime_ns, s.st_size, s.st_ino     # the clock of Windows alone is too coarse for two changes in a row
    if _LIST.get("at") != (str(f), at):
        _LIST.update(at=(str(f), at), sign=hash(str([(i, p.get("title"), p.get("kind"), p.get("file"), p.get("year"), p.get("authors"), p.get("private"), p.get("edition_of"), "missing" in p, p.get("kind") != "Picture" and p.get("added")) for i, p in _papers(out).items()])))
    return _LIST["sign"]


_LIST: dict = {}


def about(out) -> dict:
    """Everybody, and every house, as the page shows them. Made again only when the book, the shelves, the mail or the day changed."""
    key = [int(time.time() // 21600)]
    key.append(_logos(out))
    key.append(_shelves(out))
    for f in (FILE, "me.json", "mail.json", "people.json", "calendar.json"):
        try:
            key.append((s := (Path(out) / f).stat()).st_mtime_ns + s.st_size)
        except OSError:
            key.append(0)
    old = _MADE.get(str(out))
    if not old or old[0] != key:
        _MADE.clear()
        old = _MADE[str(out)] = (key, _about(out))
    return old[1]


def _rows(d: dict, papers: dict, own: set) -> tuple[dict, list, list]:
    """(the rows of each person, the rows of the houses, what stands apart)."""
    rows, houses, apart = {}, [], []
    for sid, s in [*_left(d).items(), *d["src"].items()]:
        if sid[0] == "f" and (sid[1:] not in papers or papers[sid[1:]].get("private")):
            continue                            # its file is away
        b = {"id": "m" + sid.rsplit("-", 1)[1] if sid[0] == "h" else sid, "at": s.get("at", 0), "first": s.get("first", s.get("at", 0)), "t": papers[sid[1:]]["title"][:160] if sid[0] == "f" else s.get("t", ""), "n": s.get("n", 1), "cls": s.get("cls", "ok"), "addr": s.get("addr", ""), "why": s.get("why", [])}
        for r in s["rows"]:
            if not isinstance(r, dict):
                continue
            if own & set(r.get("mails", [])):
                r = {**r, "mails": [m for m in r["mails"] if m not in own]}
            if b["cls"] in ("trap", "cold", "net"):
                apart.append((r, b))
            elif r.get("w"):
                rows.setdefault(r["w"], []).append((r, {**b, "at": r["on"], "first": r["on"]} if r.get("on") else b))      # a jury sat on its own day, not on the day of the file
            elif r.get("house"):
                houses.append((r, b))
    return rows, houses, apart


def _about(out) -> dict:
    from . import logos, post
    now, d, papers, me, own = time.time(), load(out), _papers(out), _me(out), _own(out)
    rows, houses, apart = _rows(d, papers, own)
    beat, sent = _beat(out, now)
    _nearer(rows)
    _spelled(rows)
    known = {_key(p["name"]) for p in d["who"]}
    houses = [({**r, "house": h}, s) for r, s in houses if (h := _sound(r["house"], known))]
    chairs = lambda r: r.get("post") and re.search(r"(?i)\bchairs\b", r["post"]) and not C.ORG.search(_flat(r["org"]))      # “General Chairs” and then the names of the chairs
    rows = {i: [({**r, "org": "" if chairs(r) else _sound(r["org"], known)} if r.get("org") else r, s) for r, s in l] for i, l in rows.items()}
    people, short, offices = [json.loads(json.dumps(p)) for p in d["who"]], _offices(d, own), []      # the names are chosen for the page; the book stays as it was read
    _names(people, rows)
    for p in people:
        made = {acronym(r[k]).lower() for r, _ in rows.get(p["id"], []) for k in ("post", "unit") if len((r.get(k) or "").split()) > 3}      # CPIDC, which signs as “… Pédagogie Innovante et Développement des Compétences”
        if (n := _apart(p, short | {w for w in map(_flat, p["name"].split()) if len(w) > 3 and any(w in a or w[1:] in a or a in w for a in made if len(a) > 2)})) is not None and not p.get("own"):
            if n:
                p["name"] = n
            else:                               # “Finance ISMT” is an office with an address
                offices.append(p)
                for r, s in rows.pop(p["id"], []):
                    houses.append(({"house": r.get("name") or p["name"], **{k: r[k] for k in ("phones", "mails", "fax", "street") if r.get(k)}}, s))
    mine = {w for a in own for w in re.findall(r"[a-z]{3,}", a.split("@")[0])}
    who = [card(p, rows.get(p["id"], []), d, now, sent) for p in people if not p.get("gone") and (rows.get(p["id"]) or p.get("own"))]
    for c in who:
        if l := bonds.works(rows.get(c["id"], []), papers):
            c["works"] = l
    for c in who:
        l = [m["v"] for m in c.get("mails", []) if not m.get("ask")]
        c["sent"] = sum(sent.get(m, 0) for m in l)
        if c["sent"]:
            c["ring"] = "in"
        if b := [beat[m] for m in l if m in beat]:
            c["beat"] = {k: [sum(x[k][i] for x in b) for i in range(12)] for k in ("in", "out")}
            c["heard"], c["wrote"] = max(x["heard"] for x in b), max(x["wrote"] for x in b)
        if me and (alike(me, c["name"]) == 2 or any(alike(me, n) == 2 for n in c.get("also", []))):
            c["me"] = 1
    if not any(c.get("me") for c in who) and (l := [c for c in who if len(k := _key(c["name"])) > 1 and k <= mine]):      # the own address says the name too
        l[0]["me"] = 1
    own_ = next((k for c in who if c.get("me") if len(k := _key(c["name"])) > 1), ())
    here = {m["v"] for c in who if c.get("me") for m in c.get("mails", [])} | {m for r, _ in houses for m in r.get("mails", []) if own_ and all(w in m.split("@")[0] for w in own_)}      # the reader's own address is not the address of the institute
    houses = [({**r, "mails": [m for m in r["mails"] if m not in here]} if here & set(r.get("mails", [])) else r, s) for r, s in houses]
    _linked(who, houses)
    _follow(who, now)
    if post.any_(out):
        w = post.waiting(out)
        by = {m["v"]: c for c in who for m in c.get("mails", [])}
        for k in ("me", "them"):
            for m in w[k]:
                if m["addr"] in by:
                    by[m["addr"]].setdefault("wait", {}).setdefault(k, {"id": m["id"], "at": m["at"], "t": m["subj"] or ""})
    mine = {w["b"] for c in who if c.get("me") for w in c.get("works", []) if w["role"] == "author"}
    for c in who:                               # who wrote a paper with the reader is no stranger
        if c["ring"] == "far" and any(w["b"] in mine and w["role"] == "author" for w in c.get("works", [])):
            c["ring"] = "in"
    sends = bonds.senders(who, papers)
    for c in who:
        if c["id"] in sends:
            c["files"] = sends[c["id"]][:40]
        c["roles"] = bonds.roles(c, rank)
    for c in who:                               # the reader's own next semester: perhaps a mail holds it, in a picture that was not taken
        if c.get("me") and (p := c.get("plan")) and post.any_(out) and [p["cur"][0], 1] in p["terms"] and [p["cur"][0], 2] not in p["terms"]:
            with post.store(out) as db:
                if h := terms.letters(db, p["cur"][0], 2):
                    p["mail"] = h
    near = [c for c in who if c["ring"] in ("in", "list")]
    who.sort(key=lambda c: (c.get("me", 0), ("in", "list", "loose", "far").index(c["ring"]), -min(c["sent"], 20), -(2 * any(not x.get("old") for x in c.get("phones", [])) + bool(c.get("posts") and c["posts"][0].get("post"))), _flat(c["name"])))
    s = post.state(out)
    here = {c["id"] for c in near}
    names = {_key(n): c for c in who for n in [c["name"], *c.get("also", [])]}
    places, items, said = _places(near, houses), logos.load(out)["items"], bonds.longs(out, papers)
    for x in places:
        n = [x["name"], x.get("short", ""), *x.get("also", [])]
        if l := [y for k in (x["name"], x.get("short", "")) for y in said.get(k, [])[:4]]:
            n += l
            if len(x["name"].split()) == 1:     # ISMBR, and what it stands for
                x["long"] = min(l, key=lambda t: (t.isupper(), len(t)))
        if (k := next((d["logo"][_flat(m)] for m in n if m and _flat(m) in d["logo"]), None)) is not None:      # the reader chose it, or said that there is none
            x["logo"] = k if k in items else ""
        else:
            x["logo"] = bonds.logo_for(n, items, C._words)
    of: dict = {}
    for c in who:
        for w in c.get("works", []):
            of.setdefault(w["b"], []).append(c["id"])
    links = bonds.together(of, places)
    for x in places:
        if x["i"] in links:
            x["with"] = links[x["i"]]
    return {"cites": bonds.cited(out, who, papers), "cvs": bonds.in_cv(out, who, papers), "mail": {"on": bool(s["accounts"]), "days": s["set"]["days"]}, "cards": who, "places": places, "twins": twins(d, here), "linked": _linked_in(apart, who, names), "aside": _aside(apart, names, who, d), "news": [x for x in _news([c for c in near if c["ring"] == "in"], now) if x["key"] not in d["told"]], "days": _clash(who, rows, out),
            "gone": [{"id": p["id"], "name": p["name"]} for p in d["who"] if p.get("gone")][-30:], "at": int(now)}


def _beat(out, now: float) -> tuple[dict, dict]:
    """Mails from and to every address in the last twelve months."""
    from . import post
    got: dict = {}
    if not post.any_(out):
        return {}, {}
    slot = lambda at: 11 - int((now - at) // (30.44 * DAY))
    with post.store(out) as db:
        for k, sql in (("in", "SELECT addr, at FROM msg WHERE mine=0"), ("out", "SELECT addr, at FROM sent")):
            for a, at in db.execute(sql):
                x = got.setdefault(a, {"in": [0] * 12, "out": [0] * 12, "heard": 0, "wrote": 0})
                if 0 <= (i := slot(at or 0)) < 12:
                    x[k][i] += 1
                x["heard" if k == "in" else "wrote"] = max(x["heard" if k == "in" else "wrote"], at or 0)
        return got, _sent(db)


def _linked(who: list, houses: list) -> None:
    """Somebody from a picture belongs to the reader's people when the same place is known from elsewhere."""
    known = [x["org"] for c in who if c["ring"] == "in" for x in c.get("posts", []) if x.get("org")] + [r["house"] for r, s in houses if s["cls"] == "ok"]
    known = list(dict.fromkeys(known))
    for c in who:
        if c["ring"] == "loose" and any(same_house(x.get("org") or x.get("unit") or "", o) or x.get("unit") and any(len(w) > 2 and w.isupper() and w in {acronym(o), o} for w in re.findall(r"\w+", x["unit"])) for x in c.get("posts", []) for o in known):
            c["ring"] = "in"


def _follow(who: list, now: float) -> None:
    """One chair, one person: when somebody new holds it, the one before held it until then."""
    seats: list = []
    for c in who:
        for x in c.get("posts", []):
            if x.get("one") and x.get("org") and not x.get("ask") and x.get("post"):
                key = _flat(x["post"]).split()[0][:6]
                s = next((s for s in seats if s["k"] == key and same_house(s["org"], x["org"])), None)
                if not s:
                    seats.append(s := {"k": key, "org": x["org"], "l": []})
                s["l"].append((x, c))
    for s in seats:
        l = sorted((v for v in s["l"] if not v[0].get("old")), key=lambda v: v[0]["first"])
        for (x, c), (y, e) in zip(l, l[1:]):
            if c["id"] == e["id"]:
                continue
            if y["first"] > x["last"] and (y.get("own") or y.get("named") or y.get("mine")):
                x["old"], x["next"], y["prev"] = y["first"], e["id"], c["id"]
            else:
                x["two"], y["two"] = e["id"], c["id"]          # both are signed at the same time: only the reader knows
    for c in who:
        if c.get("posts"):
            c["posts"].sort(key=lambda x: (bool(x.get("old")), bool(x.get("ask")), not x.get("mine"), not x["post"], x["o"], -x.get("last", 0)))


def _places(who: list, houses: list) -> list:
    out: list = []

    def of(name):
        x = next((x for x in out if any(same_house(name, n) for n in x["names"])), None)
        if not x:
            out.append(x := {"names": [], "n": {}, "who": [], "was": [], "phones": [], "fax": [], "mails": [], "web": [], "street": [], "src": [], "ring": "list"})
        if name not in x["names"]:
            x["names"].append(name)
        x["n"][name] = x["n"].get(name, 0) + 1
        return x
    firms: dict = {}
    shops = {r["house"] for r, _ in houses if r.get("shown")}      # “La Rosa” is the whole name of a shop
    for r, s in sorted(houses, key=lambda h: -h[1]["at"]):
        k = C.label(r["mails"][0]) if s["cls"] == "list" and r.get("mails") else ""
        x = firms.get(k) or of(r["house"])      # one company, however many addresses it writes from
        if k:
            firms[k], x["firm"] = x, k
        if s["cls"] == "ok":
            x["ring"] = "in"
        for k in ("phones", "fax", "mails", "web", "street"):
            for v in [r[k]] if isinstance(r.get(k), str) else r.get(k, []):
                if k == "street" and (y := next((y for y in x[k] if _flat(v).startswith(_flat(y["v"])) or _flat(y["v"]).startswith(_flat(v))), None)):
                    y["v"] = max(v, y["v"], key=len)
                elif not any(tail(v) == tail(y["v"]) if k in ("phones", "fax") else _flat(v) == _flat(y["v"]) for y in x[k]):
                    x[k].append({"v": v, "s": s["id"], "last": s["at"]})
        if len(x["src"]) < 6 and not any(y["id"] == s["id"] for y in x["src"]):
            x["src"].append({"id": s["id"], "t": s["t"], "at": s["at"], "p": r.get("p", 1)})
    sites: dict = {}
    for c in who:
        for q in c.get("posts", []):
            if q["org"] and not q.get("ask"):
                x = of(q["org"])
                l = x["was"] if q.get("old") else x["who"]
                if c["id"] not in l:
                    l.append(c["id"])
                if c["ring"] == "in":
                    x["ring"] = "in"
                if q.get("own") and not q.get("old"):
                    for m in c.get("mails", []):
                        if (h := m["v"].split("@")[-1]) and not C.FREE.search(h) and not m.get("old"):
                            sites.setdefault(h, []).append(id(x))
    for h, l in sites.items():                  # isimm.example is the address of the institute when its people write from there
        top = max(set(l), key=l.count)
        x = next(x for x in out if id(x) == top)
        x.setdefault("site", h)
    for x in out:
        x["was"] = [i for i in x["was"] if i not in x["who"]]
        n_ = x.pop("n")
        ugly = lambda n: bool(re.search(r"\d|[:=<>@{}|]|[a-zà-ÿ][A-ZÀ-Þ]|\S{26}", n)) * 3 + (not n[:1].isupper()) + bool(re.match(r"(?:l['’]|la |le |les |the )", n, re.I)) + bool(re.search(r"\(", n)) + n.isupper()
        l = sorted(x.pop("names"), key=lambda n: (bool(AR.search(n)), len(n) < 12, ugly(n), -n_.get(n, 0), -len(n), n))
        if k := x.pop("firm", ""):              # GitHub, and not the name of who writes through it
            l.sort(key=lambda n: (k not in re.sub(r"\W", "", _flat(n)), len(n)))
        x["also"] = [n for n in l if AR.search(n)][:1] if not AR.search(l[0]) else []
        short = next((n for n in l if re.fullmatch(r"[A-Z][A-Za-z]{2,9}", n) and sum(c.isupper() for c in n) > 2), "")
        x["alt"] = l                            # every way to write it, so that the page finds the house of each post
        x["name"], x["short"] = next((pretty(n) if n.isupper() and len(n) > 12 else n for n in l if n != short), short), short
        x["name"] = re.sub(r"^(?:l['’]\s?|la |le |les |the )(?=\w{4})", "", x["name"], flags=re.I) if not re.match(r"the \w+$", x["name"], re.I) and x["name"] not in shops else x["name"]
        x["name"] = calm(x["name"][:1].upper() + x["name"][1:])
        x["alt"] = [n for n in x["alt"] if n not in (x["name"], x["short"], *x["also"])]
        if x["name"] == x["short"]:
            x["short"] = ""
    out.sort(key=lambda x: (x["ring"] != "in", -len(x["who"]), -len(x["phones"]), _flat(x["name"])))
    return [{k: v for k, v in x.items() if v} | {"i": n} for n, x in enumerate(x for x in out if x["who"] or x["was"] or x["phones"] or x["mails"] or x["street"])]


def twins(d: dict, here: set) -> list:
    """Two entries that may be one person."""
    l, word, out = [p for p in d["who"] if p["id"] in here], {}, []
    for p in l:
        for n in [p["name"], *p.get("also", [])]:
            for w in _key(n):
                word.setdefault(w, {})[p["id"]] = p
    done = set()
    for p in l:
        for w in _key(p["name"]):
            for i, q in word.get(w, {}).items():
                k = tuple(sorted((p["id"], i)))
                if i == p["id"] or k in done:
                    continue
                done.add(k)
                if alike(p["name"], q["name"]) and [p["id"], _flat(q["name"])] not in d["apart"] and [i, _flat(p["name"])] not in d["apart"] and [p["id"], i] not in d["apart"] and [i, p["id"]] not in d["apart"]:
                    out.append([p["id"], i])
    return out[:40]


# ---------- what stands apart ----------
def _aside(apart: list, names: dict, who: list, d: dict) -> list:
    """Traps, unasked offers, loose pictures: shown in a corner of their own, each with the reason."""
    out = []
    for r, s in sorted(apart, key=lambda x: -x[1]["at"]):
        name = r.get("name") or r.get("house") or s["addr"]
        x = {"kind": s["cls"], "name": pretty(name), "s": s["id"], "t": s["t"], "at": s["at"], "n": s["n"], "addr": s["addr"], **{k: r[k] for k in ("post", "org", "phones") if r.get(k)}, "why": s["why"]}
        if s["cls"] == "trap" and r.get("name") and (c := names.get(_key(r["name"]))):
            x["as"] = c["id"]                   # somebody uses the name of a person that the reader knows
        y = next((y for y in out if x["addr"] and y["addr"] == x["addr"] and (x["kind"] != "net" or y["name"] == x["name"]) or y["s"] == x["s"] and y["name"] == x["name"]), None)
        if not y:
            out.append(x)
        elif x.get("post") and not y.get("post"):      # one sender, once with the name of the firm, once with a person
            y.update({k: x[k] for k in ("name", "post", "org", "phones", "as") if k in x})
    for c in who:
        if c["ring"] == "loose":
            q = (c.get("posts") or [{}])[0]
            out.append({"kind": "pic", "name": c["name"], "id": c["id"], "s": c["src"][0]["id"] if c.get("src") else "", "t": c["src"][0]["t"] if c.get("src") else "", "at": c.get("last", 0), "n": 1, **{k: q[k] for k in ("post", "org") if q.get(k)}, "phones": [x["v"] for x in c.get("phones", [])], "why": []})
    return out[:300]


JOINED = re.compile(r"accept|acept|accett|angenommen|now connected|is your (?:new )?(?:contact|connection)|(?:desormais|maintenant) en relation|es tu (?:nuevo )?contacto|(?<![\u0620-\u064a])(?:قبل|قبلت|وافق)(?![\u0620-\u064a])")


def _linked_in(apart: list, who: list, names: dict) -> list:
    """Who asked to connect on LinkedIn, and who is connected, from the mails that LinkedIn sent. The people of the book get a mark; everybody stands in the list."""
    got: dict = {}
    for r, s in sorted(apart, key=lambda x: x[1]["at"]):
        box, _, house = (s["addr"] or "").partition("@")
        if s["cls"] != "net" or not r.get("name") or not re.search(r"(?:^|\.)linkedin\.", house):
            continue
        k = "joined" if JOINED.search(_flat(s["t"])) or box.startswith("messag") and "digest" in box else "asked" if box.startswith("invit") else ""
        if not k:                               # a comment, an advert: nothing about a link
            continue
        x = got.setdefault(_key(r["name"]), {"name": pretty(r["name"]), "k": k, "at": s["at"], "s": s["id"]})
        x.update({"at": s["at"], "s": s["id"], **({"k": k} if k == "joined" else {}), **({"post": r["post"]} if r.get("post") else {})})
    for key, x in got.items():
        c = names.get(key)
        if not c:
            l = [c for c in who if alike(c["name"], x["name"]) == 2]
            c = l[0] if len(l) == 1 else None
        if c and not c.get("me"):
            x["id"] = c["id"]
            if c.get("net", {}).get("k") != "joined":
                c["net"] = {q: x[q] for q in ("k", "at", "s")}
    return sorted(got.values(), key=lambda x: (x["k"] != "joined", -x["at"]))[:600]


# ---------- what changed ----------
def _news(who: list, now: float, days=120) -> list:
    """What is worth a word: somebody has a new post, a new number, a new address; an address is dead; a name writes from elsewhere."""
    out, since = [], now - days * DAY

    def add(k, c, at, s="", **more):
        if at >= since:
            out.append({"k": k, "who": c["id"], "name": c["name"], "at": int(at), "s": s, "key": f"{k}:{c['id']}:{_flat(str(more.get('new') or more.get('old') or ''))[:60]}", **more})
    say = lambda x: ", ".join(v for v in (x["post"], x["unit"], x["org"]) if v)
    for c in who:
        if c.get("me"):
            continue
        l = c.get("posts", [])
        for x in l:
            if not x.get("old") and not x.get("ask") and (x.get("own") or x.get("named")) and x["post"]:
                was = next((y for y in l if y.get("old") and y["last"] <= x["first"] and y["post"] and y is not x), None)
                if was or x.get("named") or x.get("prev"):
                    add("post", c, x["first"], x.get("s", ""), new=say(x), old=say(was) if was else "", **({"prev": x["prev"]} if x.get("prev") else {}))
        for f, k in (("phones", "phone"), ("mails", "mail")):
            v = c.get(f, [])
            for x in v:
                if x.get("ask"):
                    if f == "mails":
                        add("ask", c, x["first"], x.get("s", ""), new=x["v"])
                elif not x.get("old") and any(y.get("old") and not y.get("dead") and y["last"] <= x.get("first", 0) for y in v):
                    add(k, c, x.get("first", 0), x.get("s", ""), new=x["v"], old=next(y["v"] for y in v if y.get("old")))
                if x.get("dead"):
                    add("dead", c, x["old"], x.get("s", ""), old=x["v"])
        if c.get("left"):
            add("left", c, c["left"], old=say(next((y for y in l if y.get("old")), {"post": "", "unit": "", "org": ""})))
    return sorted(out, key=lambda x: -x["at"])[:60]


# ---------- two things at the same time ----------
def _clash(who: list, rows: dict, out) -> list:
    """Days on which somebody is asked to be at two places. The reader's own come first; of the others only how many share the same clash."""
    from . import agenda
    mins = lambda t: int(t[:2]) * 60 + int(t[3:5])
    alike_ = lambda a, b: len(set(_flat(a).split()) & set(_flat(b).split())) >= .5 * min(len(set(_flat(a).split())), len(set(_flat(b).split())))
    today, found = time.strftime("%Y-%m-%d"), {}
    for c in who:
        l = [(day, t, e, say, s["id"], r.get("p", 1)) for r, s in rows.get(c["id"], []) for day, t, e, say in r.get("days", []) if day >= today and t]
        if c.get("me"):
            cal = {(e["from"], "f" + e["book"]) for e in agenda.load(out)["events"] if e.get("book")}      # the calendar knows the hours better: a mail may have changed them
            l = [x for x in l if (x[0], x[4]) not in cal]
            l += [(e["from"], e["time"], e.get("end") or "", e["say"], "calendar", 1) for e in agenda.load(out)["events"] if e.get("time") and e["from"] >= today and e.get("to", e["from"]) == e["from"]]
        l.sort(key=lambda x: (x[0], x[1]))
        for i, a in enumerate(l):
            for b in l[i + 1:]:
                if b[0] != a[0]:
                    break
                ea = mins(a[2]) if a[2] else mins(a[1]) + 60
                if mins(b[1]) < ea and not alike_(re.sub(r"\(.*?\)$", "", a[3]), re.sub(r"\(.*?\)$", "", b[3])):
                    k = (a[0], c["id"], *sorted((a[3], b[3])))
                    found.setdefault(k, {"day": a[0], "who": c["id"], "me": c.get("me", 0), "two": [{"t": x[3], "from": x[1], "to": x[2], "s": x[4], "p": x[5]} for x in (a, b)]})
    l = list(found.values())
    mine, once = [], set()
    for x in l:                                 # an invitation can say the same meeting twice
        k = (x["day"], *sorted((y["from"], y["to"]) for y in x["two"]))
        if x["me"] and k not in once:
            once.add(k)
            mine.append(x)
    for x in mine:                              # who else is asked to both
        docs = {y["s"] for y in x["two"]}
        x["also"] = sorted({y["who"] for y in l if not y["me"] and y["day"] == x["day"] and {z["s"] for z in y["two"]} == docs and len(docs) > 1})
    return mine[:20]


# ---------- relations ----------
def ties(out, i: str) -> dict:
    """What links one person, or one place, to others: through places, files, mails and theses. Each link names its reason."""
    a = about(out)
    by, d = {c["id"]: c for c in a["cards"]}, load(out)
    through: list = []

    def add(kind, name, ids, **more):
        ids = [x for x in dict.fromkeys(ids) if x != i and x in by and by[x]["ring"] != "loose"]
        if ids:
            through.append({"kind": kind, "name": name, "who": ids, **more})
    if (x := next((x for x in a["places"] if str(x["i"]) == i[2:]), None)) if i.startswith("at") else None:
        groups: dict = {}
        for p in x.get("who", []):
            q = next((q for q in by[p]["posts"] if not q.get("old") and q["org"] and same_house(q["org"], x["name"]) or q["org"] in (x.get("short"), *x.get("also", []))), by[p]["posts"][0])
            groups.setdefault(q["g"] if q["post"] or q["unit"] else "none", []).append((q["o"], p))
        for g, l in sorted(groups.items(), key=lambda v: min(o for o, _ in v[1])):
            add("group", g, [p for _, p in sorted(l)])
        if x.get("was"):
            add("was", "before", x["was"])
        return {"me": {"id": i, "name": x["name"], "short": x.get("short", ""), "place": 1}, "through": through}
    if i not in by:
        raise ValueError("This person is not in the book.")
    me = by[i]
    for x in a["places"]:
        if i in x.get("who", []) or i in x.get("was", []):
            add("place", x.get("short") or x["name"], [*x.get("who", []), *x.get("was", [])], i=x["i"], **({"old": 1} if i in x.get("was", []) else {}))
    works: dict = {}
    for c in a["cards"]:
        for w in c.get("works", []):
            works.setdefault(w["b"], {"t": w["t"], "work": w["work"], "l": []})["l"].append((c["id"], w["role"]))
    for b, w in works.items():
        if any(x == i for x, _ in w["l"]):
            add("paper" if all(r == "author" for _, r in w["l"]) and w["work"] in ("", "paper") else "work", w["t"], [x for x, _ in w["l"]], s="f" + b, roles={x: r for x, r in w["l"]})
    wrote = {w["b"] for w in me.get("works", []) if w["role"] == "author"}
    for b in sorted(wrote):
        add("cites", works[b]["t"], [x["who"] for x in a["cites"] if x["from"] == b], s="f" + b)
    for x in a["cites"]:
        if x["who"] == i and not x.get("own") and x["from"] in works:
            add("cited", works[x["from"]]["t"], [c for c, r in works[x["from"]]["l"] if r == "author"], s="f" + x["from"])
    for x in a["cvs"]:
        if i in (x["of"], x["who"]):
            add("cv", x["t"] or by[x["of"]]["name"], [x["of"], x["who"]], s="f" + x["cv"])
    papers = _papers(out)
    for sid, s in d["src"].items():
        l = [r["w"] for r in s["rows"] if r.get("w")]
        if sid[0] == "h" or i not in l or len(set(l)) < 2 or sid[0] == "f" and (sid[1:] not in papers or sid[1:] in works and any(x == i for x, _ in works[sid[1:]]["l"])):
            continue
        if len(set(l)) > 60:                    # a list of the whole house: nearer are those who share the same line
            mine = {_flat(re.sub(r"\s*\(.*?\)$", "", t)) for r in s["rows"] if r.get("w") == i and not r.get("asked") for t in r.get("does", [])}
            for t in sorted(mine):
                add("module", next(re.sub(r"\s*\(.*?\)$", "", x) for r in s["rows"] if r.get("w") == i for x in r.get("does", []) if _flat(re.sub(r"\s*\(.*?\)$", "", x)) == t), [r["w"] for r in s["rows"] if r.get("w") and any(_near(t, _flat(re.sub(r"\s*\(.*?\)$", "", x))) for x in r.get("does", []))], s=sid)
            continue
        add("mail" if sid[0] == "m" else "file", s.get("t") or "…", l, s=sid, at=s.get("at", 0))
    seen, l = set(), []
    for x in sorted(through, key=lambda x: ({"work": 0, "paper": 0, "cites": 1, "cited": 1, "cv": 1, "place": 2, "module": 3, "mail": 4, "file": 5}[x["kind"]], len(x["who"]))):
        k = (x["kind"] if x["kind"] in ("place", "cites", "cited") else "", _flat(x["name"]))
        if k not in seen:
            seen.add(k)
            l.append(x)
    for q in me.get("posts", []):               # who sat in the same chair
        for f in ("next", "prev"):
            if q.get(f) in by:
                l.insert(0, {"kind": f, "name": ", ".join(v for v in (q["post"], q["org"]) if v), "who": [q[f]]})
    return {"me": {"id": i, "name": me["name"]}, "through": l[:16]}


def of_doc(out, pid: str) -> dict:
    """Who has to do with one document: who made it, who is named in it, whom it cites, and the houses behind them."""
    a = about(out)
    by, l, seen = {c["id"]: c for c in a["cards"]}, [], set()
    for c in a["cards"]:
        for w in c.get("works", []):
            if w["b"] == pid:
                l.append({"id": c["id"], "name": c["name"], "role": w["role"], "p": w["p"]})
                seen.add(c["id"])
    for r in load(out)["src"].get("f" + pid, {}).get("rows", []):
        if r.get("w") in by and r["w"] not in seen:
            seen.add(r["w"])
            l.append({"id": r["w"], "name": by[r["w"]]["name"], "role": "", "p": r.get("p", 1)})
    sent = [{"id": c["id"], "name": c["name"], "role": "sent", "p": 1} for c in a["cards"] if any(f["b"] == pid for f in c.get("files", []))]
    main = {x["id"] for x in l if x["role"]} or {x["id"] for x in l[:3]}
    return {"who": sent + l, "cites": [{"id": x["who"], "name": by[x["who"]]["name"], "n": len(x["l"]), "p": x["l"][0]["p"]} for x in a["cites"] if x["from"] == pid and not x.get("own")],
            "places": [{"name": x["name"], "short": x.get("short", ""), "logo": x.get("logo", "")} for x in a["places"] if main & set(x.get("who", []))][:6]}


def _near(a: str, b: str) -> bool:
    """Is it the same subject? Programmation C++ and Atelier C++ are, Algèbre 1 and Analyse 1 are not."""
    small = {"et", "de", "des", "la", "le", "les", "a", "au", "d", "l", "1", "2", "3", "i", "ii", "of", "the", "and", "in", "to", "programmation", "atelier", "introduction", "techniques", "systemes", "developpement", "avance", "avancee"}
    x, y = (set(re.findall(r"[\w+#]+", t)) - small for t in (a, b))
    return bool(x) and bool(y) and len(x & y) >= max(1, .6 * min(len(x), len(y)))


# ---------- what the reader changes ----------
def beside(out, i: int, addr: str) -> list[dict]:
    """Who signs or is named in one mail: shown under its heading."""
    a, src = about(out), load(out)["src"]
    ids = [r["w"] for r in src.get(f"m{i}", {}).get("rows", []) if r.get("w") and not r.get("cc")]
    ids += [c["id"] for c in a["cards"] if any(m["v"] == addr for m in c.get("mails", []))]
    by = {c["id"]: c for c in a["cards"]}
    return [{k: by[i][k] for k in ("id", "name", "posts", "phones", "mails") if k in by[i]} for i in dict.fromkeys(ids) if i in by and not by[i].get("me")][:6]


def do(out, b: dict) -> dict:
    with LOCK, vault.LOCK:
        d, what = load(out), b.get("do")
        by = {p["id"]: p for p in d["who"]}
        clean = lambda v, n=160: " ".join(str(v or "").split())[:n]
        if what == "edit":
            p = by.get(str(b.get("who") or ""))
            name = clean(b.get("name"), 90)
            if len(name) < 2:
                raise ValueError("Write a name.")
            if not p:
                p = {"id": "c" + secrets.token_hex(4), "name": name}
                d["who"].append(p)
            elif name != p["name"]:
                p["also"] = [n for n in dict.fromkeys([*p.get("also", []), p["name"]]) if n != name][:12]
                p["name"] = name
            now = next((c for c in about(out)["cards"] if c["id"] == p["id"]), {})
            own, hid = p.setdefault("own", {}), p.setdefault("hid", [])
            for k in FIELDS:
                if k not in b:
                    continue
                want = [clean(x) for x in (b[k] if isinstance(b[k], list) else str(b[k]).split("\n")) if clean(x)]
                if k in ("phones", "fax"):
                    want = [number(x) or x for x in want]
                if k == "social":
                    want = [f"{q[0]}:{q[1]}" if (q := C.social(x)) else x for x in want]
                shown = [x["v"] for x in now.get(k, []) if not x.get("old")]
                hid += [x for x in shown if x not in want and x not in hid]
                p["hid"] = hid = [x for x in hid if x not in want]
                own[k] = [x for x in want if x not in shown or x in own.get(k, [])]
            top = next((x for x in now.get("posts", []) if not x.get("old")), {})
            for k in ("post", "unit", "org"):
                if k in b and clean(b[k]) != top.get(k, ""):
                    own[k], own["day"] = clean(b[k]), int(time.time())
            if "note" in b:
                own["note"] = str(b["note"] or "").strip()[:2000]
            p["own"] = {k: v for k, v in own.items() if v or k in ("post", "unit", "org")}
            p["mail"] = list(dict.fromkeys([*p.get("mail", []), *(m.lower() for m in own.get("mails", []))]))[:12]
        elif what == "forget":
            by[str(b["who"])]["gone"] = 1
        elif what == "back":
            by[str(b["who"])].pop("gone", None)
        elif what == "join":
            a, c = by[str(b["who"])], by[str(b["with"])]
            if a is not c:
                _join(d, a, c)
        elif what == "apart":
            d["apart"].append([str(b["who"]), _flat(by[str(b["with"])]["name"])])
        elif what == "ok":                      # yes, this new address is theirs
            p, m = by[str(b["who"])], str(b["mail"]).lower()
            d["ok"].append([p["id"], m])
            p["mail"] = list(dict.fromkeys([*p.get("mail", []), m]))[:12]
        elif what == "other":                   # no, somebody else has the same name
            p, m = by[str(b["who"])], str(b["mail"]).lower()
            new = {"id": "c" + secrets.token_hex(4), "name": p["name"], "mail": [m]}
            d["who"].append(new)
            d["apart"].append([p["id"], new["id"]])
            for s in d["src"].values():
                for r in s["rows"]:
                    if r.get("w") == p["id"] and (s.get("addr") == m or m in r.get("mails", [])):
                        r["w"] = new["id"]
            p["mail"] = [x for x in p.get("mail", []) if x != m]
        elif what == "bring":                   # it is no advert, no trap and no loose picture
            if b.get("who"):
                d["keep"].append(str(b["who"]))
            else:
                s = d["src"][str(b["s"])]
                s.pop("cls", None)
                enter(d, Index(d), str(b["s"]), {k: v for k, v in s.items() if k != "rows"}, s["rows"])
        elif what == "logo":                    # this is the logo of that house, or it has none
            d["logo"][_flat(clean(b.get("place")))] = str(b.get("logo") or "") if re.fullmatch(r"[0-9a-f]{12}|", str(b.get("logo") or "")) else ""
        elif what == "told":                    # seen: this piece of news need not come again
            d["told"] = [*d["told"], *[str(k) for k in (b.get("keys") or [])]][-3000:]
        elif what == "split":                   # this other spelling is somebody else
            p, name = by[str(b["who"])], clean(b.get("name"), 90)
            new = {"id": "c" + secrets.token_hex(4), "name": name}
            d["who"].append(new)
            d["apart"] += [[p["id"], _flat(name)], [new["id"], _flat(p["name"])]]
            p["also"] = [n for n in p.get("also", []) if _key(n) != _key(name)]
            taken = []
            for s in d["src"].values():
                for r in s["rows"]:
                    if r.get("w") == p["id"] and _key(r["name"]) == _key(name):
                        r["w"] = new["id"]
                        taken += [*r.get("mails", []), *map(tail, r.get("phones", []))]
            new["mail"], new["tel"] = [x for x in taken if "@" in x][:12], [x for x in taken if "@" not in x][:12]
            p["mail"], p["tel"] = [x for x in p.get("mail", []) if x not in taken], [x for x in p.get("tel", []) if x not in taken]
        else:
            raise ValueError("This is not known here.")
        _save(out, d)
    return about(out)


def cards(out, ids=None) -> bytes:
    """The contacts as a file that a phone understands (vCard 3). Only what holds now."""
    esc = lambda t: str(t).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")
    text = []
    for c in about(out)["cards"]:
        now = {k: [x for x in c.get(k, []) if not x.get("old") and not x.get("ask")] for k in FIELDS}
        if ids is not None and c["id"] not in ids or ids is None and c["ring"] != "in" or c.get("me") or not (now["phones"] or now["mails"]):
            continue
        q, w = next((x for x in c.get("posts", []) if not x.get("old") and not x.get("ask")), {}), c["name"].split()
        l = ["BEGIN:VCARD", "VERSION:3.0", f"N:{esc(' '.join(w[1:]))};{esc(w[0])};;;", f"FN:{esc(c['name'])}"]
        l += [f"TITLE:{esc(q['post'])}"] if q.get("post") else []
        l += [f"ORG:{esc(q.get('org', ''))}" + (f";{esc(q['unit'])}" if q.get("unit") else "")] if q.get("org") or q.get("unit") else []
        l += [f"TEL;TYPE=VOICE:{re.sub(r'[^+0-9]', '', x['v'])}" for x in now["phones"]] + [f"TEL;TYPE=FAX:{re.sub(r'[^+0-9]', '', x['v'])}" for x in now["fax"]]
        l += [f"EMAIL:{x['v']}" for x in now["mails"]] + [f"ADR:;;{esc(x['v'])};;;;" for x in now["street"]] + [f"URL:https://{x['v'].split(':', 1)[1]}" for x in now["social"]] + ([f"NOTE:{esc(c['note'])}"] if c.get("note") else [])
        text.append("\r\n".join([*l, "END:VCARD"]))
    return ("\r\n".join(text) + "\r\n").encode("utf-8")


# ---------- in words ----------
def tongued(lang: str):
    """T(english, french, arabic) for one language."""
    n = {"fr": 1, "ar": 2}.get(lang, 0)
    return lambda e, f, a=None: (e, f, a if a is not None else e)[n]


def _day(at, T, whole=True) -> str:
    from .letters import MONTHS
    d, lang = time.localtime(at), T("en", "fr", "ar")
    m = MONTHS.get(lang, MONTHS["en"])[d.tm_mon - 1]
    return f"{d.tm_mday} {m} {d.tm_year}" if whole else f"{m} {d.tm_year}"


def job(x: dict) -> str:
    return ", ".join(v for v in (x.get("post"), x.get("unit"), x.get("org")) if v)


def tell(out, c: dict, T) -> list[str]:
    """What is worth saying about one person, in a few sentences: what they do, since when, what was before, how you two stand, and what is missing."""
    a, now, l = about(out), time.time(), []
    by = {x["id"]: x for x in a["cards"]}
    say, name = l.append, " ".join(x for x in (c.get("title"), c["name"]) if x)
    posts = [x for x in c.get("posts", []) if not x.get("ask")]
    cur, old = [x for x in posts if not x.get("old")], [x for x in posts if x.get("old") and (x["post"] or x["unit"])]
    if cur:
        x = cur[0]
        since = T(f", since {x['since']}", f", depuis le {x['since']}", f"، منذ {x['since']}") if x.get("since") else T(f", seen since {_day(x['first'], T, False)}", f", vu depuis {_day(x['first'], T, False)}", f"، منذ {_day(x['first'], T, False)} على الأقل") if x.get("first") and x["first"] < now - 60 * DAY else ""
        say(f"{name}: {job(x)}{since}.")
        for y in cur[1:3]:
            say(T(f"Also: {job(y)}.", f"Aussi : {job(y)}.", f"وأيضا: {job(y)}."))
        if x.get("prev") in by:
            say(T(f"{by[x['prev']]['name']} held this post before.", f"{by[x['prev']]['name']} occupait ce poste avant.", f"كان {by[x['prev']]['name']} في هذا المنصب قبل ذلك."))
        if x.get("two") in by:
            say(T(f"{by[x['two']]['name']} signs with the same post. One of the two may be out of date.", f"{by[x['two']]['name']} signe avec la même fonction. L’une des deux est peut-être ancienne.", f"{by[x['two']]['name']} يوقع بالمنصب نفسه. قد يكون أحدهما قديما."))
    else:
        say(f"{name}.")
    for x in old[:2]:
        say(T(f"Before: {job(x)}, until {_day(x.get('last') or x['old'], T, False)}.", f"Avant : {job(x)}, jusqu’en {_day(x.get('last') or x['old'], T, False)}.", f"سابقا: {job(x)}، حتى {_day(x.get('last') or x['old'], T, False)}."))
        if x.get("next") in by:
            say(T(f"{by[x['next']]['name']} followed.", f"{by[x['next']]['name']} a pris la suite.", f"خلفه {by[x['next']]['name']}."))
    if c.get("plan"):
        l += (told := terms.told(c["plan"], T))[:2 if len(c["plan"]["terms"]) > 3 else 9]
        if len(c["plan"]["terms"]) > 3 and len(told) > 2:
            say(T(f"I know {len(c['plan']['terms'])} semesters. Ask me what they teach, or look at them term by term on their page.", f"Je connais {len(c['plan']['terms'])} semestres. Demande-moi ce qui est enseigné, ou regarde le détail sur la page.", f"أعرف {len(c['plan']['terms'])} سداسيات. اسألني ماذا يدرّس، أو انظر التفاصيل في صفحته."))
    elif d := c.get("does"):
        more = T(f" and {len(d) - 4} more", f" et {len(d) - 4} autres", f" و{len(d) - 4} أخرى") if len(d) > 4 else ""
        say(T("In charge of ", "Responsable de : ", "مسؤول عن: ") + ", ".join(x["t"] for x in d[:4]) + more + ".")
    n, m = (sum(c["beat"][k]) for k in ("in", "out")) if c.get("beat") else (0, 0)
    if n or m:
        mails = lambda k, e: e if k == 1 else e + "s"
        none = lambda k, w: w if not k else str(k)
        say(T(f"In the last year: {n} {mails(n, 'mail')} from them, {none(m, 'none')} from you. The last one came on {_day(c['heard'], T)}." if c.get("heard") else f"In the last year you wrote {m} {mails(m, 'mail')}, and none came back.", f"Cette année : {n} {mails(n, 'mail')} de sa part, {none(m, 'aucun')} de la tienne. Le dernier est arrivé le {_day(c['heard'], T)}." if c.get("heard") else f"Cette année tu as écrit {m} {mails(m, 'mail')}, sans réponse.", f"في السنة الأخيرة: {n} رسالة منه و{m} منك. وصلت آخرها في {_day(c['heard'], T)}." if c.get("heard") else f"كتبتَ {m} رسالة هذه السنة دون رد."))
    w = c.get("wait", {})
    if "me" in w:
        say(T(f"An answer of yours is awaited: “{w['me']['t']}”.", f"Ta réponse est attendue : « {w['me']['t']} ».", f"يُنتظر ردك: «{w['me']['t']}»."))
    elif "them" in w:
        say(T(f"You wait for an answer: “{w['them']['t']}”.", f"Tu attends une réponse : « {w['them']['t']} ».", f"أنت تنتظر ردا: «{w['them']['t']}»."))
    if not c.get("me") and (me := next((x for x in a["cards"] if x.get("me")), None)):
        near = [x["org"] for x in me.get("posts", []) if x["org"] and not x.get("old") and any(same_house(x["org"], y["org"]) for y in cur if y["org"]) and not BIG.search(_flat(x["org"]))]
        subj = lambda t: re.sub(r"\s*\(.*?\)$", "", t)
        both = [subj(x["t"]) for x in me.get("does", []) if any(_near(_flat(subj(x["t"])), _flat(subj(y["t"]))) for y in c.get("does", []))]
        if near or both:
            home = next((x.get("short") or x["name"] for x in a["places"] if c["id"] in x.get("who", []) and me["id"] in x.get("who", []) and not BIG.search(_flat(x["name"]))), near[0] if near else "")
            parts = [home] if near else []
            parts += [T(f"both of you teach {both[0]}", f"vous enseignez tous deux {both[0]}", f"كلاكما يدرّس {both[0]}")] if both else []
            say(T("What you share: ", "Ce que vous partagez : ", "ما يجمعكما: ") + ", ".join(parts) + ".")
    works = c.get("works", [])
    me = next((x for x in a["cards"] if x.get("me")), None) if not c.get("me") else None
    if me and works:
        mine = {w["b"]: w["role"] for w in me.get("works", [])}
        both = [w for w in works if w["role"] == "author" and mine.get(w["b"]) == "author"]
        if both:
            say(T(f"You wrote together: “{both[0]['t']}”" + (f" and {len(both) - 1} more." if len(both) > 1 else "."), f"Vous avez écrit ensemble : « {both[0]['t']} »" + (f" et {len(both) - 1} autres." if len(both) > 1 else "."), f"كتبتما معا: «{both[0]['t']}»" + (f" و{len(both) - 1} غيرها." if len(both) > 1 else ".")))
        for w in works:
            if w["role"] != "author" and mine.get(w["b"]) in ("author", "judged"):
                from .people import ROLE
                role = ROLE[w["role"]][T(0, 1, 2)]
                say(T(f"In your thesis “{w['t']}”: {role}.", f"Dans ta thèse « {w['t']} » : {role}.", f"في أطروحتك «{w['t']}»: {role}."))
                break
    n = len({x["from"] for x in a["cites"] if x["who"] == c["id"] and not x.get("own")})
    if n:
        say(T(f"{n} {'work' if n == 1 else 'works'} of your library {'cites' if n == 1 else 'cite'} them.", f"{n} {'travail' if n == 1 else 'travaux'} de ta bibliothèque {'le cite' if n == 1 else 'le citent'}.", f"يُستشهد به في {n} من أعمال مكتبتك."))
    if any(x.get("dead") for x in c.get("mails", [])):
        say(T("One of the addresses does not work any more.", "Une des adresses ne marche plus.", "أحد العناوين لم يعد يعمل."))
    if any(x.get("ask") for x in c.get("mails", [])):
        say(T("Somebody with this name writes from an address that I do not know. Say whether it is the same person before you trust it.", "Quelqu’un qui porte ce nom écrit depuis une adresse que je ne connais pas. Dis si c’est la même personne avant de t’y fier.", "شخص بهذا الاسم يكتب من عنوان لا أعرفه. قل هل هو الشخص نفسه قبل أن تثق به."))
    if not any(not x.get("old") for x in c.get("phones", [])) and not c.get("me"):
        say(T("No phone number is known.", "Aucun numéro de téléphone connu.", "لا يوجد رقم هاتف معروف."))
    elif all(x.get("aged") for x in c.get("phones", []) if not x.get("old")) and c.get("phones"):
        say(T("The number was not seen for long; it may have changed.", "Le numéro n’a pas été vu depuis longtemps ; il a peut-être changé.", "لم يظهر الرقم منذ مدة طويلة وربما تغير."))
    return l
