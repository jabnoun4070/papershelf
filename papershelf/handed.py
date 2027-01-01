"""Work that students hand in by mail: many short mails within an hour, with a file and hardly a word. They are gathered by exam, with who sent what and when, and can go into one folder for each student.

Only the words, the names of the files and the hours are looked at. A code that stands in the mail itself counts as handed in too.
"""
from __future__ import annotations

import datetime as dt
import re
import time
from collections import Counter
from pathlib import Path

from . import post
from .contacts import _flat, _key, alike

WORDS = re.compile(r"\b(?:exam\w*|exa[mp]en\w*|devoirs?|ds ?\d?|dc ?\d?|tp ?\[?n?\d*\]?|td ?\d+|projets?|projects?|homework|assignment|comptes? rendus?|cr ?tp|rapports?|exercices?|lab ?\d+|mini[ -]?projet)(?![a-z])|امتحان|فرض|واجب|تمرين|مشروع")
MARK = re.compile(r"(?:\bnotes?|\bmark|\bgrade|\bscore|العدد)\s*:?\s*(\d{1,3}(?:[.,]\d{1,2})?)\s*/\s*(\d{2,3})\b", re.I)
CODE = re.compile(r"[;{}]\s*(?:\n|$)|\b(?:public|class|def|import|include|select|return|void|int)\b.*[({;]")
TAG = re.compile(r"(?<![a-z])(td|tp|gr?|groupe)[ _.-]?\[?n?[ _]?(\d{1,2})\]?(?!\d)", re.I)
GAP, LEAST = 60 * 60, 5                         # an hour without a mail ends an exam; fewer students are no exam


def _bare(name: str) -> str:
    """The words of a file name: SandvikGreta_TD1_TP2.txt is Sandvik Greta TD1 TP2."""
    t = re.sub(r"(?:\.\w{2,5})+$", "", name)
    t = re.sub(r"(?<=[a-zà-ÿ])(?=[A-ZÀ-Þ][a-zà-ÿ]|T[DP]\d)", " ", t)
    return " ".join(re.sub(r"[_\[\](){}.,;+-]+", " ", t).split())


def _person(sender: str, addr: str, files: list) -> str:
    """The student: as the file says it, when it is the same person as the sender, for a file is often named more completely."""
    for f in files:
        w = [x for x in _bare(f).split() if not re.search(r"\d", x) and not WORDS.fullmatch(_flat(x)) and _flat(x) not in ("exam", "examen", "java", "python", "cpp", "sql", "tp", "td", "version", "final", "finale", "copie", "copy", "de", "du", "solution", "main")]
        if 1 < len(w) < 6 and (not sender or {_flat(x) for x in w} & {_flat(x) for x in sender.split()} or any(len(_flat(x)) > 3 and _flat(x) in _flat(addr) for x in w)):
            return " ".join(x if not (x.islower() or x.isupper()) else x.capitalize() for x in w)
    return " ".join(x if not (x.islower() or x.isupper()) else x.capitalize() for x in (sender or addr.split("@")[0]).split())


def _tags(*texts) -> dict:
    out: dict = {}
    for t in texts:
        for k, n in TAG.findall(_bare(t) if "." in t[-6:] else t):
            out.setdefault("gr" if k.lower().startswith("g") else k.lower(), int(n))
    return out


def _title(rows: list) -> str:
    n = Counter()
    shown: dict = {}
    for r in rows:
        t = re.sub(r"^(?:\s*(?:re|fwd?|tr)\s*:)+\s*", "", r["subj"] or "", flags=re.I)
        t = " ".join(re.sub(r"[\[\](){}]", " ", TAG.sub(" ", t)).split())
        if WORDS.search(_flat(t)):
            n[_flat(t)] += 1
            shown.setdefault(_flat(t), t)
    return shown[n.most_common(1)[0][0]][:60] if n else ""


def _marked(out) -> list:
    """The papers of the library that give one student a mark: [(words, tags, mark, book)]."""
    from . import folk
    l = []
    for i, p in folk._papers(out).items():
        text = f"{p.get('title') or ''} {(p.get('abstract') or '')[:700]}"
        if (m := MARK.search(text)) and not p.get("private") and not p.get("edition_of"):
            l.append((text, {**_tags(p.get("title") or ""), **_tags(Path(p.get("file") or "").name)}, f"{m[1]} / {m[2]}", i))
    return l


def _mark(p: dict, tags: dict, marked: list) -> None:
    """The mark that a paper of the library gives to this student for this exam: it names the file, or the student and the same group."""
    names = {_flat(f["name"]) for f in p["files"] if len(f["name"]) > 9}
    key = {"mohamed" if w in ("med", "mouhamed", "mohammed", "mohamed") else w for w in _key(p["name"])}
    for text, own, mark, book in marked:
        f = re.sub(r"\b(?:med|mouhamed|mohammed)\b", "mohamed", _flat(text))
        if any(n in f for n in names) or len(key) > 1 and len(own) > 1 and all(own.get(k) == v for k, v in tags.items()) and key <= set(re.findall(r"\w+", f)):
            p.update(mark=mark, book=book)
            return


def groups(out, days=400) -> list[dict]:
    """[{key, title, from, to, tags, who: [{name, addr, at, first, files, say, notes}]}], the newest first."""
    if not post.any_(out):
        return []
    with post.store(out) as db:
        rows = [dict(r) for r in db.execute("SELECT id, acc, at, name, addr, subj, substr(text,1,6000) AS text, kind FROM msg WHERE mine=0 AND kind IN ('normal','work','personal') AND at>? ORDER BY at", (time.time() - days * 86400,))]
        att: dict = {}
        for a in db.execute("SELECT id, msg, name, size, state, path FROM att"):
            att.setdefault(a["msg"], []).append(dict(a))
    kept: list = []
    for r in rows:
        if any(q["addr"] == r["addr"] and q["at"] == r["at"] and q["subj"] == r["subj"] and q["acc"] != r["acc"] for q in kept[-30:]):      # the same mail in the other mailbox
            continue
        kept.append(r)
        r["att"] = att.get(r["id"], [])
        code = len(CODE.findall(r["text"] or "")) > 3
        short = len(post.sorter.fresh_part(r["text"] or "")) < 400
        r["sure"] = bool(WORDS.search(_flat(r["subj"])) or any(WORDS.search(_flat(_bare(a["name"]))) for a in r["att"])) and bool(r["att"] and short or code)
        r["code"] = code
    rows, waves, now = kept, [], []
    for r in [r for r in rows if r["sure"]]:
        if now and r["at"] - now[-1]["at"] > GAP:
            waves.append(now)
            now = []
        now.append(r)
    waves.append(now)
    got = []
    for w in waves:
        if len({r["addr"] for r in w}) < LEAST:
            continue
        a, b, seen, who = w[0]["at"], w[-1]["at"], {r["id"] for r in w}, {r["addr"] for r in w}
        w = sorted(w + [r for r in rows if r["id"] not in seen and a - 1200 < r["at"] < b + GAP and (r["addr"] in who or r["code"]) and (r["att"] or r["code"])], key=lambda r: r["at"])
        got.append(_group(w))
    marked = _marked(out) if got else []
    from . import classes
    lists = classes.lists(out) if got else {}
    for g in got:
        td = g["tags"].get("td") or g["tags"].get("gr")
        g["class"] = next((k for k in lists if td and re.search(rf"\b(?:td|gr?|groupe) ?0?{td}\b", _flat(k)) and sum(bool(classes.find(p["name"], lists[k])) for p in g["who"]) >= .5 * len(g["who"])), "")
        for p in g["who"] if g["class"] else ():
            if (r := classes.find(p["name"], lists[g["class"]])):
                p["listed"] = r["name"]
                if r["marks"]:
                    k = next((k for k in r["marks"] if re.search(r"exam", _flat(k))), next(iter(r["marks"])))
                    p.update(mark=f"{r['marks'][k]} / 20", book=r["book"])
    for g in got:
        for p in g["who"]:
            if "mark" not in p:
                _mark(p, g["tags"], marked)
        if sum("mark" in p for p in g["who"]) >= .5 * len(g["who"]):      # most have a mark: the others may have been forgotten
            for p in g["who"]:
                if "mark" not in p:
                    p["notes"].insert(0, ["unmarked", 0])
    return sorted(got, key=lambda g: -g["from"])


def rolls(out, got: list) -> list[dict]:
    """Each class of a list against what came by mail: [{name, n, sent, unmarked, paper (a mark, but no mail), none (neither)}]."""
    from . import classes
    lists, l = classes.lists(out), []
    for k in dict.fromkeys(g["class"] for g in got if g.get("class")):
        sent = {p["listed"]: p for g in got if g.get("class") == k for p in g["who"] if p.get("listed")}
        rest = [r for r in lists[k] if r["name"] not in sent]
        l.append({"name": k, "n": len(lists[k]), "sent": len(sent), "unmarked": [n for n, p in sent.items() if "mark" not in p], "paper": [r["name"] for r in rest if r["marks"]], "none": [r["name"] for r in rest if not r["marks"]]})
    return l


def _group(rows: list) -> dict:
    who: list = []
    for r in rows:
        name = _person(r["name"], r["addr"], [a["name"] for a in r["att"]])
        p = next((p for p in who if r["addr"] in p["addr"] or alike(p["name"], name) == 2), None)
        if not p:
            p = {"name": name, "addr": [], "mails": []}
            who.append(p)
        elif len(_key(name)) > len(_key(p["name"])) and r["att"]:
            p["name"] = name
        if r["addr"] not in p["addr"]:
            p["addr"].append(r["addr"])
        p["mails"].append(r)
    count: dict = {}
    for p in who:
        for k, n in _tags(*(m["subj"] or "" for m in p["mails"]), *(a["name"] for m in p["mails"] for a in m["att"])).items():
            count.setdefault(k, Counter())[n] += 1
    tags = {k: c.most_common(1)[0][0] for k, c in count.items() if c.most_common(1)[0][1] >= .5 * len(who)}
    a, b = rows[0]["at"], rows[-1]["at"]
    label = " ".join(f"{k.upper()}{n}" for k, n in sorted(tags.items()))
    title = " ".join(x for x in (_title(rows) or "Work handed in", label) if x)
    out = []
    for p in who:
        last = next((m for m in reversed(p["mails"]) if m["att"]), None) or p["mails"][-1]
        files = [{"id": f["id"], "name": f["name"], "size": f["size"], "state": f["state"], "path": f["path"]} for f in last["att"]]
        notes, own = [], [(k, n) for m in p["mails"] for t in (m["subj"] or "", *(f["name"] for f in m["att"])) for k, n in _tags(t).items()]
        if len(p["mails"]) > 1:
            notes.append(["times", len(p["mails"])])
        if not files:
            notes.append(["text", 0])
        elif last is not p["mails"][-1] and p["mails"][-1]["code"]:
            notes.append(["later", 0])          # a version in the words of a later mail
        if odd := sorted({f"{k.upper()}{n}" for k, n in own if k in tags and n != tags[k]}):
            notes.append(["other", ", ".join(odd)])
        if any(f["size"] < 700 and not f["name"].lower().endswith((".jpg", ".jpeg", ".png")) for f in files):
            notes.append(["small", min(f["size"] for f in files)])
        out.append({"name": p["name"], "addr": p["addr"][0], "all": p["addr"], "at": p["mails"][-1]["at"], "first": p["mails"][0]["at"], "mail": last["id"], "mails": [m["id"] for m in p["mails"]], "files": files, "notes": notes})
    out.sort(key=lambda p: _flat(p["name"]))
    return {"key": f"{rows[0]['acc']}-{rows[0]['id']}", "title": title, "tags": tags, "from": a, "to": b, "day": dt.date.fromtimestamp(a).isoformat(), "who": out, "n": sum(len(p["files"]) for p in out), "here": sum(f["state"] == "here" for p in out for f in p["files"])}


def sorted_(out) -> int:
    """These mails are work, not “others”."""
    ids = [i for g in groups(out, 120) for p in g["who"] for i in p["mails"]]
    if not ids:
        return 0
    with post.store(out) as db:
        rules = post.state(out)["rules"]
        n = 0
        for i in ids:
            r = db.execute("SELECT addr, kind FROM msg WHERE id=?", (i,)).fetchone()
            if r and r["kind"] == "normal" and r["addr"] not in rules:
                db.execute("UPDATE msg SET kind='work', why=? WHERE id=?", ('["Work that students handed in"]', i))
                n += 1
        return n


def take(out, folder, key: str, step=lambda *a: None) -> dict:
    """One folder for the exam, one folder in it for each student, and a table of who handed in what."""
    from . import bundles
    from .spells import safe
    g = next((g for g in groups(out) if g["key"] == key), None)
    if not g:
        raise ValueError("These mails are no longer here.")
    if not folder or not Path(folder).is_dir():
        raise ValueError("Your folder was not found, so the files have no place to go.")
    home = Path(folder) / "Handed in"
    top = home / safe(f"{g['title']}, {g['day']}", 100)
    if not home.exists():
        bundles.set_rule(out, str(home), "shut")      # fifty answers of students are no books of the library
    top.mkdir(parents=True, exist_ok=True)
    place = {f["id"]: top / safe(p["name"], 60) for p in g["who"] for f in p["files"]}
    say = post.fetch(out, folder, list(place), step, own=True, place=place) if place else ""
    with post.store(out) as db:
        for p in g["who"]:
            for i in p["mails"]:
                r = db.execute("SELECT text, at FROM msg WHERE id=?", (i,)).fetchone()
                if r and len(CODE.findall(r["text"] or "")) > 3:
                    d = top / safe(p["name"], 60)
                    d.mkdir(exist_ok=True)
                    (d / f"In the mail of {dt.datetime.fromtimestamp(r['at']):%H.%M}.txt").write_text(r["text"], encoding="utf-8")
    g = next((x for x in groups(out) if x["key"] == key), g)
    _equal(Path(folder), g)
    _table(top / "Who handed in.xlsx", g)
    return {"folder": str(top), "say": say}


def _equal(folder: Path, g: dict) -> None:
    """Two students with the same text, spaces aside: only said, never judged."""
    same: dict = {}
    for p in g["who"]:
        for f in p["files"]:
            if f["path"].lower().endswith((".txt", ".java", ".py", ".c", ".cpp", ".sql")):
                try:
                    t = re.sub(rb"\s+", b"", (folder / f["path"]).read_bytes())
                except OSError:
                    continue
                if len(t) > 200:
                    same.setdefault(t, []).append(p)
    for l in same.values():
        for p in l:
            if other := [q["name"] for q in l if q is not p]:
                p["notes"].append(["same", ", ".join(dict.fromkeys(other))])


def _table(f: Path, g: dict) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    b = Workbook()
    s = b.active
    s.title = "Handed in"
    s.append(["Name", "Mail", "Day", "Hour", "Files", "Remark", "Mark"])
    for p in g["who"]:
        t = dt.datetime.fromtimestamp(p["at"])
        s.append([_safe(x) for x in (p["name"], p["addr"], f"{t:%Y-%m-%d}", f"{t:%H:%M}", ", ".join(x["name"] for x in p["files"]), "; ".join(told(n) for n in p["notes"]), p.get("mark"))])
    for c in s[1]:
        c.font = Font(bold=True)
    for k, w in zip("ABCDEFG", (28, 34, 12, 8, 44, 40, 10)):
        s.column_dimensions[k].width = w
    s.freeze_panes = "A2"
    b.save(f)


def _safe(x):
    """A text of somebody else is never a formula."""
    return "'" + x if isinstance(x, str) and x[:1] in "=+-@" else x


def told(n: list) -> str:
    k, v = n
    return {"unmarked": "No mark was found for this one", "times": f"Sent {v} times, the last one counts", "text": "The answer stands in the mail itself", "later": "A later version stands in a mail", "other": f"Says {v}", "small": f"Almost empty, {v} bytes", "same": f"The same text as {v}"}[k]
