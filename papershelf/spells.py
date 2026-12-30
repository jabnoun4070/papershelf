"""Spells: actions that make something new out of the books. The reader's own files are never changed."""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from collections import Counter
from datetime import date, datetime
from html import escape
from pathlib import Path

import numpy as np
import pikepdf
import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFilter

from . import facts, family, guard, ledger, press, vault
from .library import digest, original, paper_file, read_json
from .metadata import STOP, fold
from .search import Index, stem, words
from .sniff import read_text

SHELF = "Spellbook"                             # new books go to this folder inside the reader's own folder
ASK = set("everything all about my mine our me i know knowledge want book write give tell what which where is are the of on for and a an in to tout tous toutes sur mon ma mes le la les de du des un une et livre ce que je sais concernant anything files file documents document related".split())


def safe(name: str, most=90) -> str:
    n = re.sub(r"\s+", " ", re.sub(r'[\x00-\x1f<>:"/\\|?*]', " ", str(name))).strip(". ")[:most].strip() or "New book"
    return "_" + n if re.fullmatch(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", n) else n     # names that Windows keeps for itself


def fresh(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    p, n = folder / name, 2
    while p.exists():
        p, n = folder / f"{Path(name).stem} ({n}){Path(name).suffix}", n + 1
    return p


def clean(t: str) -> str:
    return re.sub(r"([a-zà-ÿ])- ([a-zà-ÿ])", r"\1\2", " ".join(t.split()))


class Room:
    """What a spell can use: the library, its folder and the places where results go."""

    def __init__(self, out: Path):
        self.out = Path(out)
        src = read_json(self.out / "source.json", {})
        self.folder, self.files = Path(src.get("folder", "")), src.get("files", {})
        try:
            raw = (self.out / "data" / "library.js").read_text(encoding="utf-8")
            papers = json.loads(raw[raw.index("=") + 1:-1])["papers"]
        except (OSError, ValueError, KeyError):         # damaged; the start of the program makes it again
            papers = []
        user = read_json(self.out / "user.json", {})
        self.all = [{**m, **{k: v for k, v in user.get(m["id"], {}).items() if k in ("title", "authors", "year", "kind", "subject") and v}} for m in papers]
        from . import fixes
        mine = fixes.load(self.out)
        for m in self.all:
            if m["id"] in mine:
                m["items"] = fixes.of(self.out, m["id"])
        self.of = {m["id"]: m for m in self.all}
        self.made = self.out / "made"
        self._t: dict = {}

    @property
    def books(self):
        return [m for m in self.all if not m.get("edition_of")]

    def get(self, pid) -> dict:
        if pid not in self.of:
            raise ValueError("This book is no longer in the library.")
        return self.of[pid]

    def open(self, pid) -> dict:
        """A book whose content may be used."""
        m = self.get(pid)
        if m.get("private"):
            raise ValueError("This book is private, so its content is not used by the spells.")
        return m

    def passages(self, pid) -> list:
        if pid not in self._t:
            self._t[pid] = [] if self.get(pid).get("private") else read_json(self.out / "papers" / pid / "text.json", [])
        return self._t[pid]

    def text(self, pid) -> str:
        b = self.out / "papers" / pid / "body.txt"
        return b.read_text(encoding="utf-8") if b.exists() else "\n".join(said(t) for t in self.passages(pid))

    def facts(self, pid) -> dict:
        return read_json(self.out / "papers" / pid / "facts.json", {})

    def picture(self, pid, item) -> Image.Image | None:
        p = self.out / "papers" / pid / item["file"]
        return Image.open(p).convert("RGB") if p.is_file() else None

    def shelve(self, name: str, spell: str, of: list, more=None, folder=SHELF) -> Path:
        """The place of a new book, remembered with what it was made from."""
        if not self.folder.is_dir():
            raise ValueError("Your folder was not found, so the new book has no place to go.")
        n = Path(re.sub(r"[/\\]", " ", str(name)))      # a title such as “Benchmarks: a review” would become a hidden part of a file in Windows
        p = fresh(self.folder / folder, safe(n.stem, 120) + n.suffix)
        self.note(p, spell, of, more)
        return p

    def note(self, p: Path, spell, of, more=None):
        known = vault.load(self.out / "spells.json", {})
        known[p.relative_to(self.folder).as_posix()] = {"spell": spell, "of": [self.files.get(i, "") for i in of], "on": facts.today(), **(more or {})}
        vault.save(self.out / "spells.json", known)

    def take(self, name: str) -> Path:
        """The place of a file to take away. It does not go on the shelves."""
        n = Path(re.sub(r"[/\\]", " ", str(name)))
        return fresh(self.made, safe(n.stem, 120) + n.suffix)

    def shelf(self, p: Path, say: str, **k) -> dict:
        rel = p.relative_to(self.folder).as_posix()
        known = vault.load(self.out / "spells.json", {})
        me = known.get(rel, {})
        for f, v in known.items():              # the same spell on the same books gives the same book
            q = self.folder / f
            if f != rel and v.get("spell") == me.get("spell") and v.get("of") == me.get("of") and q.is_file() and q.stat().st_size == p.stat().st_size and digest(q) == digest(p):
                p.unlink()
                known.pop(rel)
                vault.save(self.out / "spells.json", known)
                return {"shelf": f, "say": f"This book is already on the shelf: “{q.stem}”.", "old": True}
        return {"shelf": rel, "say": say, **k}

    def away(self, p: Path, say: str, **k) -> dict:
        return {"file": p.name, "size": p.stat().st_size, "say": say, **k}


def said(t) -> str:
    return clean(" ".join(x[4] for x in t["l"]))


# ---------- reading like a hurried person ----------
def sentences(room: Room, pid, most=400):
    """Sentences of the running text, with their page."""
    out = []
    for i, t in enumerate(room.passages(pid)):
        if t.get("r"):
            continue
        lines = [clean(x[4]) for x in t["l"]]
        loose = room.get(pid)["kind"] == "Slides"   # on a slide, each line stands alone
        for s in [x + ("" if x.endswith((".", "!", "?")) else ".") for x in lines] if loose else re.split(r"(?<=[.!?])[ \n]+(?=[A-ZÀ-Þ«“\"0-9])", re.sub(r"\b(Mr|Mrs|Ms|Mme|M|Dr|Pr|Prof|Fig|Eq|al|cf|vs|No|St|e\.g|i\.e)\. ", "\\1.\u00a0", said(t))):
            n = len(s.split())
            letters = sum(c.isalpha() for c in s)
            if 7 <= n <= 60 and letters > .62 * len(s) and s[0].isupper() | s[0].isdigit() and s.rstrip("”»\")").endswith((".", "!", "?")) and not re.search(r"[{};=<>]|https?:|@|\bdoi\b|et al\., \d{4}\).*et al\.", s):
                out.append((s, t["p"], i))
    return out[:most * 4]


def key_sentences(room: Room, pid, n=5, about=()) -> list:
    """The sentences that say most, in the order of the text. Nothing is rewritten."""
    ss = sentences(room, pid)
    if not ss:
        return []
    bags = [{stem(w) for w in words(s) if w not in STOP and len(w) > 2} for s, *_ in ss]
    df = Counter(w for b in bags for w in b)
    title = {stem(w) for w in words(room.get(pid)["title"]) if w not in STOP}
    ask = {stem(w) for w in about}
    score = []
    for i, b in enumerate(bags):
        v = sum(min(df[w], 12) for w in b) / (len(b) + 6) + 1.6 * len(b & title) + 5 * len(b & ask) + (2 if i < 6 else 0) + (1.5 if re.search(r"\b(we (?:propose|show|find)|results? show|conclu|en r[eé]sum[eé]|objectif|the aim|principe|est un|is an?)\b", ss[i][0], re.I) else 0)
        score.append(v)
    out: list = []
    for i in sorted(range(len(ss)), key=lambda i: -score[i]):
        if all(len(bags[i] & bags[j]) < .5 * min(len(bags[i]), len(bags[j])) for j in out):
            out.append(i)
        if len(out) >= n:
            break
    return [ss[i] for i in sorted(out)]


def main_figure(room, m):
    f = [i for i in m["items"] if i["kind"] == "figure" and .2 < i["size"][0] / max(i["size"][1], 1) < 5]
    return next((i for i in f if i["page"] <= 5), f[0] if f else None)


def cover(room, m, side=520) -> Image.Image | None:
    p = room.out / "papers" / m["id"] / "cover.webp"
    if not p.is_file():
        return None
    im = Image.open(p).convert("RGB")
    im.thumbnail((side, side * 1.5))
    return im


def about(m) -> str:
    return ", ".join(str(x) for x in (m["kind"], m["subject"] if m["subject"] != m["kind"] else "", ", ".join(m["authors"][:3]), m.get("year")) if x)


def join(parts, target, title, front=None):
    """Put whole PDFs one after the other, with a table of contents. parts: (path, name). front: pages printed first."""
    with pikepdf.new() as pdf:
        n = 0
        marks = []
        for path, name in ([(front, "Contents")] if front else []) + parts:
            with pikepdf.open(path) as src:
                marks.append((name, n))
                add_pages(pdf, src)
                n += len(src.pages)
        with pdf.open_outline() as o:
            for name, at in marks:
                o.root.append(pikepdf.OutlineItem(name[:110], at))
        pdf.docinfo["/Title"] = title
        pdf.docinfo["/Creator"] = "Papershelf"
        pdf.save(target)


def add_pages(pdf, src):
    """Whole pages; with a recent pikepdf the links and form fields are kept too."""
    pdf.add_pages_from(src) if hasattr(pdf, "add_pages_from") else pdf.pages.extend(src.pages)


def pages_in(path) -> int:
    with pikepdf.open(path) as p:
        return len(p.pages)


# ---------- the Wishing Book ----------
def wish_terms(text):
    w = [x for x in words(text) if x not in ASK and x not in STOP and len(x) > 1]
    return w or [x for x in words(text) if len(x) > 2]


def gather(room: Room, text: str, most=14) -> list:
    """The books that answer a wish, best first, each with its best passages."""
    terms = [stem(w) for w in wish_terms(text)]
    if not terms:
        raise ValueError("Write what the book should be about.")
    mine = {k for k, v in read_json(room.out / "spells.json", {}).items() if v.get("spell") in ("wish", "yearbook", "page", "report")}
    with Index(room.out) as ix:
        rows = ix.find(" ".join(terms), 400)
    got: dict = {}
    for r in rows:
        m = room.of.get(r["id"])
        if not m or m.get("private") or m.get("edition_of") or m["kind"] == "Magic book" or m["file"] in mine:
            continue
        have = {stem(w) for w in words(r["body"])}
        n = sum(any(h.startswith(t) for h in have) for t in terms)
        g = got.setdefault(r["id"], {"m": m, "score": 0, "hits": [], "cover": set()})
        g["cover"] |= {t for t in terms if any(h.startswith(t) for h in have)}
        g["score"] = max(g["score"], r["score"] * (n / len(terms)) * (1.6 if r["kind"] == "paper" else 1))
        if r["kind"] != "paper":
            g["hits"].append((r["score"] * (n / len(terms)) ** 2, r["kind"], r["i"], r["page"]))
    need = len(terms) if len(terms) < 3 else round(.6 * len(terms))
    out = [g for g in got.values() if len(g["cover"]) >= need] or list(got.values())
    out.sort(key=lambda g: -g["score"])
    if out:
        out = [g for g in out if g["score"] > .16 * out[0]["score"]][:most]
    for g in out:
        g["hits"] = sorted(g["hits"], key=lambda h: -h[0])
    return out


def write_wish(room: Room, text: str, found: list, target: Path):
    terms = wish_terms(text)
    s = press.Sheet(text[:1].upper() + text[1:], f"Written by your library from {len(found)} {'book' if len(found) == 1 else 'books'}. Every line comes from a file named at the end; the numbers in brackets show which one.")
    lead = []
    for k, g in enumerate(found[:6], 1):
        for t, p, _ in key_sentences(room, g["m"]["id"], 1 if len(found) > 3 else 2, terms):
            lead.append((t, k, p))
    if lead:
        s.h("In short")
        for t, k, p in lead[:7]:
            s.li(f"{t} [{k}, page {p}]")
    dates, money = [], []
    for k, g in enumerate(found, 1):
        m, f = g["m"], room.facts(g["m"]["id"])
        s.h(f"{k}. {m['title'][:120]}")
        s.p(about(m), "small")
        if m["kind"] == "Data":
            for x in m.get("facts", [])[:4]:
                s.li(x)
            for c in f.get("pop", [])[:2]:
                s.chart(*press.bars(list(zip(c["l"], c["v"])))[:2], c["t"])
        elif m["kind"] == "Code":
            s.p(m.get("abstract") or "")
        shown, used = 0, set()
        for _, kind, i, page in g["hits"]:
            if kind == "text" and shown < 3 and i < len(room.passages(m["id"])):
                q = said(room.passages(m["id"])[i])
                if len(q) < 60 or q[:80] in used or room.passages(m["id"])[i].get("r"):
                    continue
                used.add(q[:80])
                s.p(f"{cut(q, terms, 620)} (page {page})")
                shown += 1
        art = 0
        for _, kind, i, page in g["hits"]:
            if kind in ("figure", "table") and art < 2 and i < len(m["items"]):
                it = m["items"][i]
                if it.get("rows") and len(it["rows"]) < 30:
                    s.table(it["rows"], f"{it['caption'][:240]} [{k}, page {page}]")
                    art += 1
                elif im := room.picture(m["id"], it):
                    s.picture(im, f"{it['caption'][:240]} [{k}, page {page}]", 300)
                    art += 1
        if m["kind"] == "Picture" and (im := cover(room, m, 900)):
            s.picture(im, m["title"], 300)
        if not shown and not art and m.get("abstract") and m["kind"] not in ("Code", "Data"):
            s.p(cut(m["abstract"], terms, 520))
        if m["kind"] in ("Administrative", "Email", "Document"):
            dates += [(d[0], d[4], k, d[2]) for d in f.get("dates", [])[:12]]
            money += [(x[0], x[1], x[2], x[5], k, x[3]) for x in f.get("money", [])[:12] if x[2] or len(f["money"]) < 5]
    if dates:
        s.h("Dates")
        s.table([["Date", "What the file says", "Book"]] + [[nice_day(d), t[:170], f"{k}, page {p}"] for d, t, k, p in sorted(dates)[:40]], widths=[82, press.WIDE - 82 - 80, 80])
    if money:
        s.h("Amounts")
        s.table([["Amount", "What the file says", "Book"]] + [[f"{v:,.2f} {c}", t[:170], f"{k}, page {p}"] for v, c, _, t, k, p in money[:40]], widths=[92, press.WIDE - 92 - 80, 80])
    s.h("Where it comes from")
    for k, g in enumerate(found, 1):
        s.li(f"{g['m']['title'][:110]}: {g['m']['file']}", mark=f"{k}.")
    s.save(target)


def cut(t, terms, most):
    """The part of a passage that holds the words, from the start of a sentence."""
    if len(t) <= most:
        return t
    low = fold(t)
    at = min([low.find(stem(w)) for w in terms if stem(w) in low] or [0])
    a = max(0, max(t.rfind(". ", 0, at) + 2, at - most // 2) if at > most // 3 else 0)
    b = a + most
    e = t.rfind(". ", a + most // 2, b)
    return ("… " if a else "") + (t[a:e + 1] if e > 0 else t[a:t.rfind(" ", a, b)] + " …")


def nice_day(d):
    x = date.fromisoformat(d)
    return f"{x.day} {x:%B %Y}"


def _stamp(found):
    return [[g["m"]["file"], g["m"]["id"], sorted((h[1], h[2]) for h in g["hits"][:5])] for g in found]


def wish(room: Room, d) -> dict:
    """A book that writes itself about a subject, and gains pages when new files arrive."""
    text = " ".join(str(d.get("text") or "").split())[:120]
    found = gather(room, text)
    if not found:
        raise ValueError(f"Nothing in the library speaks about “{text}” yet. Try other words.")
    for k, v in read_json(room.out / "spells.json", {}).items():
        if v.get("spell") == "wish" and fold(v["wish"]) == fold(text) and (room.folder / k).exists():
            return room.shelf(room.folder / k, "This wishing book is already on the shelf. It keeps itself up to date.", old=True)
    p = room.shelve(safe(text[:1].upper() + text[1:]) + ".pdf", "wish", [g["m"]["id"] for g in found], {"wish": text, "stamp": _stamp(found)}, "Wishing books")
    write_wish(room, text, found, p)
    return room.shelf(p, f"The book wrote itself from {len(found)} {'book' if len(found) == 1 else 'books'}. It gains pages when new files arrive.", of=[g["m"]["id"] for g in found])


def tend(out: Path) -> list:
    """Rewrite the wishing books whose sources have changed. Runs after new files were read."""
    known = vault.load(Path(out) / "spells.json", {})
    old = {k: v for k, v in known.items() if v.get("spell") == "wish"}
    if not old:
        return []
    room, news = Room(out), []
    for k, v in old.items():
        p = room.folder / k
        if not p.exists():                      # the reader threw it away
            known.pop(k)
            continue
        try:
            found = gather(room, v["wish"])
        except ValueError:
            continue
        stamp = _stamp(found)
        if not found or json.loads(json.dumps(stamp)) == v.get("stamp"):
            continue
        part = p.with_name(f".{p.name}.part")
        write_wish(room, v["wish"], found, part)
        before = {x[0] for x in v.get("stamp", [])}
        part.replace(p)
        known[k] = {**v, "stamp": stamp, "of": [g["m"]["file"] for g in found], "on": facts.today()}
        news.append([k, [g["m"]["title"] for g in found if g["m"]["file"] not in before]])
    vault.save(Path(out) / "spells.json", known)
    return news


# ---------- putting books together ----------
def _tables(room, pid) -> ledger.Table | None:
    m, p = room.open(pid), original(room.out, pid)
    if m["kind"] != "Data" or not p:
        return None
    try:
        if p.suffix.lower() in (".csv", ".tsv", ".txt"):
            return ledger.Table(m["title"], ledger.read_table(read_text(p, 40_000_000)))
        if p.suffix.lower() in (".xlsx", ".xlsm"):
            import openpyxl
            wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
            best = max(wb, key=lambda w: (w.max_row or 0) * (w.max_column or 0))
            rows = [["" if v is None else str(v) for v in r] for r in best.iter_rows(values_only=True, max_row=100_000)]
            wb.close()
            return ledger.Table(m["title"], rows)
    except Exception:
        pass
    return None


def fuse_tables(a, b) -> tuple[list, str]:
    """Two tables as one: the same columns are stacked, a shared key joins them side by side."""
    na, nb = [c.name for c in a.cols], [c.name for c in b.cols]
    ka, kb = {fold(n.strip()): i for i, n in enumerate(na)}, {fold(n.strip()): i for i, n in enumerate(nb)}
    both = [k for k in ka if k in kb]
    if both and len(both) >= .8 * max(len(ka), len(kb)):
        cols = na + [n for n in nb if fold(n.strip()) not in ka]
        rows = [["source", *cols]]
        for t, k in ((a, ka), (b, kb)):
            rows += [[t.name, *(r[k[fold(c.strip())]] if fold(c.strip()) in k else "" for c in cols)] for r in t.body]
        return rows, f"The two tables have the same columns, so their rows were put together: {a.n:,} and {b.n:,} rows."
    val = lambda r, ks: tuple(str(r[k]).strip().lower() for k in ks)

    def join(a, b, left, right):
        """Rows of a, each with its one partner in b. None when a row of b could be chosen in two ways."""
        keys = [val(r, right) for r in b.body if any(val(r, right))]
        if len(set(keys)) != len(keys) or len(keys) < 2:
            return None
        have = set(keys)
        return sum(val(r, left) in have for r in a.body) / max(1, a.n)
    tries = []
    same = [k for k in both if a.cols[ka[k]].kind != "number"]
    sets = [[ka[k] for k in g] for g in ([same] if same else []) + [[k] for k in same]]
    pairs = [(x, [kb[fold(na[i].strip())] for i in x]) for x in sets]
    pairs += [([i], [j]) for i, x in enumerate(a.cols) for j, y in enumerate(b.cols) if x.kind not in ("number", "yes or no") and y.kind not in ("number", "yes or no") and len(y.count) > 1 and len(x.count) > 1]
    for left, right in pairs:
        named = all(fold(na[i].strip()) == fold(nb[j].strip()) for i, j in zip(left, right))
        for flip in (False, True):
            v = join(b, a, right, left) if flip else join(a, b, left, right)
            if v and v >= (.3 if named else .5):
                tries.append((v + (.5 if named else 0) + .1 * len(left) - (.01 if flip else 0), flip, left, right))
    if not tries:
        raise ValueError("These two tables cannot be joined safely: " + (f"they share “{', '.join(na[ka[k]] for k in same)}”, but the same value appears in several rows of both." if same else "no column holds the same names in both.") + " “Mixed report” can put both in one PDF.")
    _, flip, left, right = max(tries, key=lambda t: t[0])
    if flip:
        a, b, left, right, na, nb = b, a, right, left, nb, na
    partner = {val(r, right): r for r in b.body}
    rest = [k for k in range(len(nb)) if k not in right]
    names = [f"{nb[k]} ({b.name})" if nb[k] in na else nb[k] for k in rest]
    rows, hit, used = [na + names], 0, set()
    for r in a.body:
        o = partner.get(val(r, left))
        hit += o is not None
        used.add(val(r, left))
        rows.append([*r, *([o[x] for x in rest] if o else [""] * len(rest))])
    lone = [r for k, r in partner.items() if k not in used and any(k)]
    for r in lone:
        row = [""] * len(na)
        for i, j in zip(left, right):
            row[i] = r[j]
        rows.append(row + [r[x] for x in rest])
    return rows, f"Joined by “{', '.join(na[i] for i in left)}”: {hit:,} of {a.n:,} rows found their partner" + (f", and {len(lone):,} rows exist only in “{b.name}”." if lone else ".")


def fuse(room: Room, d) -> dict:
    """Two books become one."""
    a, b = (room.open(i) for i in (d["ids"] + [None, None])[:2])
    if a["id"] == b["id"]:
        raise ValueError("Choose two different books.")
    ta, tb = _tables(room, a["id"]), _tables(room, b["id"])
    if ta and tb:
        rows, how = fuse_tables(ta, tb)
        p = room.shelve(safe(f"{a['title'][:40]} + {b['title'][:40]}") + ".csv", "fusion", [a["id"], b["id"]])
        with open(p, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(rows)
        return room.shelf(p, how, of=[a["id"], b["id"]])
    return report(room, {"ids": [a["id"], b["id"]], "title": f"{a['title'][:46]} + {b['title'][:46]}", "spell": "fusion", "how": {}})


def report(room: Room, d) -> dict:
    """The mixed Bindery: charts from tables, sections from documents, slides and pictures in one PDF."""
    ids = list(dict.fromkeys(d.get("ids") or []))[:40]
    if not ids:
        raise ValueError("Choose at least one book.")
    ms, how = [room.open(i) for i in ids], d.get("how") or {}
    title = " ".join(str(d.get("title") or "").split())[:140] or ms[0]["title"]
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        parts, notes = [], []
        for n, m in enumerate(ms):
            way = how.get(m["id"], "whole")
            src = paper_file(room.out, m["id"])
            if way == "whole" and src:
                parts.append((src, m["title"]))
            else:
                p = Path(tmp) / f"{n}.pdf"
                s = press.Sheet(m["title"], about(m))
                chapter(room, m, s)
                s.save(p)
                parts.append((p, m["title"]))
            notes.append(way)
        front = Path(tmp) / "front.pdf"

        def cover_page(starts):
            s = press.Sheet(title, f"{d.get('author') or ''}{', ' if d.get('author') else ''}{nice_day(facts.today())}")
            if d.get("intro"):
                for x in str(d["intro"])[:6000].split("\n"):
                    s.p(x)
            s.table([["Part", "Kind", "Page"]] + [[m["title"][:120], m["kind"], str(at)] for m, at in zip(ms, starts)], widths=[press.WIDE - 170, 110, 60])
            if len(ms) > 1 and (link := shared(room, ms)):
                s.h("What they have in common")
                for x in link:
                    s.li(x)
            s.save(front)
        cover_page([0] * len(ms))
        for _ in range(2):                      # the page numbers can change the length of the contents
            at, starts = pages_in(front) + 1, []
            for path, _n in parts:
                starts.append(at)
                at += pages_in(path)
            cover_page(starts)
        p = room.shelve(safe(title) + ".pdf", d.get("spell") if d.get("spell") == "fusion" else "report", ids, {"title": title})
        join(parts, p, title, front)
    return room.shelf(p, f"{len(ms)} books are bound in one, with {at - 1} pages.", of=ids)


def chapter(room, m, s):
    """One book, told shortly."""
    f = room.facts(m["id"])
    if m["kind"] == "Data":
        t = _tables(room, m["id"])
        if t and t.cols:
            t.print_on(s, 1, 5)
            return
        for x in m.get("facts", []):
            s.li(x)
    if m["kind"] not in ("Data", "Code"):
        for t, p, _ in key_sentences(room, m["id"], 6):
            s.li(f"{t} (page {p})")
    elif m.get("abstract"):
        s.p(m["abstract"])
    for c in f.get("pop", [])[:3]:
        s.chart(*press.bars(list(zip(c["l"], c["v"])))[:2], c["t"])
    for it in [i for i in m["items"] if i["size"][0] / max(i["size"][1], 1) < 6][:3]:
        if im := room.picture(m["id"], it):
            s.picture(im, f"{it['caption'][:220]} (page {it['page']})", 300)
    if m["kind"] == "Picture" and (im := cover(room, m, 900)):
        s.picture(im, m["title"], 420)
    if m["sections"]:
        s.h("Its sections", 2)
        for x in [x for x in m["sections"] if not x.get("d")][:14]:
            s.li(f"{x['t'][:110]} (page {x['p']})")


def shared(room, ms) -> list:
    out, bags = [], [Counter(stem(w) for w in words(room.text(m["id"])[:60_000]) if w not in STOP and len(w) > 4 and not w.isdigit()) for m in ms]
    names, whole = [set(b) for b in bags], {}
    for m in ms:                                # the words as they are written, not their stems: après, and not apre
        for w in re.findall(r"[^\W\d_]{4,}", room.text(m["id"])[:60_000].lower()):
            for f in words(w)[:1]:
                whole.setdefault(stem(f), Counter())[w] += 1
    common = set.intersection(*names) if names else set()
    top = sorted(common, key=lambda w: -min(b[w] / (sum(b.values()) + 1) for b in bags))[:10]
    if top:
        out.append("Words they all use often: " + ", ".join(whole[w].most_common(1)[0][0] if w in whole else w for w in top) + ".")
    for key, say in (("subject", "Same subject: {}."), ("project", "Same project: {}.")):
        v = {m.get(key) for m in ms}
        if len(v) == 1 and (x := v.pop()):
            out.append(say.format(x))
    who = set.intersection(*(set(m["authors"]) for m in ms)) if ms else set()
    if who:
        out.append("Written by the same people: " + ", ".join(sorted(who)) + ".")
    return out


# ---------- two books side by side ----------
def duel(room: Room, d) -> dict:
    """What two books agree on, and where they contradict each other."""
    a, b = (room.open(i) for i in d["ids"][:2])
    out = {"a": a["id"], "b": b["id"], "rows": [], "clash": [], "only": [[], []], "say": ""}
    ta, tb = _tables(room, a["id"]), _tables(room, b["id"])
    fa, fb = room.facts(a["id"]), room.facts(b["id"])
    codes = {c[0] for c in fa.get("codes", [])} & {c[0] for c in fb.get("codes", [])}
    if codes:
        out["clash"].append(["Both carry the reference " + ", ".join(sorted(codes)[:3]), "", ""])
    if ta and tb:
        na, nb = {fold(c.name): c for c in ta.cols}, {fold(c.name): c for c in tb.cols}
        both = [k for k in na if k in nb]
        out["say"] = f"{ta.n:,} rows against {tb.n:,}. {len(both)} columns have the same name."
        out["only"] = [[c.name for k, c in na.items() if k not in nb], [c.name for k, c in nb.items() if k not in na]]
        for k in both[:40]:
            x, y = na[k].about(), nb[k].about()
            if x != y:
                out["clash"].append([na[k].name, x, y])
        ra, rb = Counter(tuple(map(str, r)) for r in ta.body), Counter(tuple(map(str, r)) for r in tb.body)
        out["same"] = sum((ra & rb).values())
        return out
    x, y = room.text(a["id"])[:300_000], room.text(b["id"])[:300_000]
    A, B = family.shingles(x), family.shingles(y)
    alike = len(A & B) / max(1, min(len(A), len(B)))
    out["alike"] = round(alike, 3)
    ma, mb = {(m[1], m[2]): m for m in fa.get("money", []) if m[2]}, {(m[1], m[2]): m for m in fb.get("money", []) if m[2]}
    for k in ma:
        if k in mb and ma[k][0] != mb[k][0]:
            out["clash"].append(["Total" + f" in {k[0]}", f"{ma[k][0]:,.2f}", f"{mb[k][0]:,.2f}"])
    if alike > .3:
        ch = family.changes(x, y, 24)
        out["rows"] = ch if isinstance(ch, dict) else {}
        out["say"] = f"{alike:.0%} of the wording is the same. The differences are below."
    else:
        out["say"] = "The two texts are written differently. Here is what each one says most." if alike < .08 else f"{alike:.0%} of the wording is the same."
        for side, m in ((0, a), (1, b)):
            out["only"][side] = [f"{t} (page {p})" for t, p, _ in key_sentences(room, m["id"], 5)]
        out["common"] = shared(room, [a, b])
    return out


# ---------- one book, another shape ----------
def page(room: Room, d) -> dict:
    """The whole book on one page."""
    m = room.open(d["id"])
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import Frame, Spacer, KeepInFrame

    from .press import Paragraph
    from reportlab.lib.styles import ParagraphStyle
    p = room.shelve(safe(f"One page: {m['title'][:70]}") + ".pdf", "page", [m["id"]], {"title": f"One page: {m['title']}"})
    c = Canvas(str(p), pagesize=(press.W, press.H), invariant=1)
    c.setTitle(press.shape(f"One page: {m['title']}"))
    flow = [Paragraph(press.rich(m["title"][:180], "Body-Bold"), press.S["title"]), Paragraph(press.rich(about(m)), press.S["by"])]
    f = room.facts(m["id"])
    if m["kind"] in ("Data", "Code", "Picture"):
        flow += [Paragraph(press.rich(x), press.S["li"], bulletText="•") for x in (m.get("facts") or [m.get("abstract") or ""])[:9] if x]
    else:
        for t, n, _ in key_sentences(room, m["id"], 7):
            flow.append(Paragraph(press.rich(f"{t} ") + f'<font color="#6a655c">(page {n})</font>', press.S["li"], bulletText="•"))
    fig = main_figure(room, m)
    im = room.picture(m["id"], fig) if fig else cover(room, m, 900) if m["kind"] == "Picture" else None
    if im:
        s = min(press.WIDE / im.width, 215 / im.height)
        flow += [Spacer(1, 6), press.Photo(press.flat(im), im.width * s, im.height * s)]
        if fig:
            flow.append(Paragraph(press.rich(fig["caption"][:200]), press.S["cap"]))
    elif f.get("pop"):
        ch = press.bars(list(zip(f["pop"][0]["l"], f["pop"][0]["v"])))
        flow += [Spacer(1, 8), press.Draw(ch[0], min(ch[1], 230)), Paragraph(press.rich(f["pop"][0]["t"]), press.S["cap"])]
    tops = [x["t"] for x in m["sections"] if not x.get("d") and len(x["t"]) > 3][:12]
    if tops and m["kind"] not in ("Data", "Code", "Picture"):
        flow += [Paragraph("What it covers", press.S["h2"]), Paragraph(press.rich("; ".join(tops)), press.S["p"])]
    marks = [f"{nice_day(x[0])}: {x[4][:90]}" for x in f.get("dates", [])[:5]] + [f"{x[0]:,.2f} {x[1]}: {x[5][:90]}" for x in f.get("money", []) if x[2]][:4]
    if marks and m["kind"] not in ("Exercises and exams", "Slides", "Course"):
        flow += [Paragraph("Dates and amounts", press.S["h2"])] + [Paragraph(press.rich(x), press.S["small"]) for x in marks]
    small = ParagraphStyle("f", parent=press.S["small"], spaceBefore=6)
    flow.append(Paragraph(press.rich(f"Sentences are taken as they are from {m['file']}"), small))
    fr = Frame(press.LEFT, 40, press.WIDE, press.H - 90, 0, 0, 0, 0)
    fr.addFromList([KeepInFrame(press.WIDE, press.H - 92, flow, mode="shrink")], c)
    c.save()
    return room.shelf(p, "The book fits on one page now.", of=[m["id"]])


def slides(room: Room, d) -> dict:
    """A document as slides: one per section, with its main sentences and figures."""
    m = room.open(d["id"])
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import Frame, KeepInFrame

    from .press import Paragraph
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.colors import HexColor, white
    W, H = 960, 540
    secs = [x for x in m["sections"] if not x.get("d") and len(x["t"]) > 2 and not re.match(r"\W*(references|bibliograph|abstract|résumé)", x["t"], re.I)]
    ss = sentences(room, m["id"])
    if not secs or len(secs) > 30:
        secs = [{"t": f"Page {n}", "p": n} for n in sorted({p for _, p, _ in ss})[:14]]
    if not ss and not m["items"]:
        raise ValueError("There is not enough running text in this book to make slides.")
    p = room.shelve(safe(f"Slides: {m['title'][:70]}") + ".pdf", "slides", [m["id"]], {"title": f"Slides: {m['title']}"})
    c = Canvas(str(p), pagesize=(W, H), invariant=1)
    c.setTitle(press.shape(m["title"]))
    dark, gold = HexColor("#2b1710"), HexColor("#c8953f")
    head = ParagraphStyle("h", fontName="Body-Bold", fontSize=38, leading=46, textColor=white)
    top = ParagraphStyle("t", fontName="Body-Bold", fontSize=27, leading=33, textColor=dark)
    body = ParagraphStyle("b", fontName="Body", fontSize=18, leading=25, textColor=press.INK, leftIndent=20, bulletIndent=2, bulletFontSize=18, spaceAfter=9)
    c.setFillColor(dark)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    Frame(80, 90, W - 160, 340, 0, 0, 0, 0).addFromList([KeepInFrame(W - 160, 338, [Paragraph(press.rich(m["title"][:160], "Body-Bold"), head)], mode="shrink")], c)
    press.say(c, 80, 60, about(m)[:110], 15, gold)
    c.showPage()
    n = 1
    order = secs + [{"t": "", "p": 10 ** 6}]
    figs = [i for i in m["items"] if i["size"][0] / max(i["size"][1], 1) < 5]
    done = set()
    texts = room.passages(m["id"])
    for x, nxt in zip(order, order[1:]):
        named = [t for t in ss if fold(texts[t[2]].get("s") or "") == fold(x["t"])]
        mine = named or [t for t in ss if x["p"] <= t[1] < max(nxt["p"], x["p"] + 1) and t[2] not in done]
        mine = sorted(sorted(mine, key=lambda t: abs(len(t[0]) - 130))[:4], key=lambda t: t[2])
        done |= {t[2] for t in mine}
        fig = next((i for i in figs if x["p"] <= i["page"] < max(nxt["p"], x["p"] + 1)), None)
        if fig:
            figs.remove(fig)
        if not mine and not fig:
            continue
        n += 1
        c.setFillColor(HexColor("#fbf7ee"))
        c.rect(0, 0, W, H, stroke=0, fill=1)
        c.setFillColor(gold)
        c.rect(0, H - 8, W, 8, stroke=0, fill=1)
        Frame(56, H - 100, W - 112, 76, 0, 0, 0, 0).addFromList([KeepInFrame(W - 112, 74, [Paragraph(press.rich(x["t"][:120], "Body-Bold"), top)], mode="shrink")], c)
        wide = W - 112
        if fig and (im := room.picture(m["id"], fig)):
            im = press.flat(im)
            box = (W - 112) * (.46 if mine else 1), 330
            k = min(box[0] / im.width, box[1] / im.height)
            from reportlab.lib.utils import ImageReader
            c.drawImage(ImageReader(im), W - 56 - box[0] + (box[0] - im.width * k) / 2, 70 + (box[1] - im.height * k) / 2, im.width * k, im.height * k)
            wide = (W - 112) * .5
        if mine:
            Frame(56, 54, wide, H - 172, 0, 0, 0, 0).addFromList([KeepInFrame(wide, H - 174, [Paragraph(press.rich(t[0]), body, bulletText="•") for t in mine], mode="shrink")], c)
        press.say(c, W - 56, 26, str(n), 12, press.SOFT, align="r")
        c.showPage()
    c.save()
    return room.shelf(p, f"{n} slides are on their way to the shelf.", of=[m["id"]])


def poster(room: Room, d) -> dict:
    """One big page to put on a wall."""
    m = room.open(d["id"])
    from reportlab.lib.colors import HexColor, white
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import Frame, KeepInFrame

    from .press import Paragraph
    W, H = 842, 1191
    p = room.take(safe(f"Poster {m['title'][:70]}") + ".pdf")
    c = Canvas(str(p), pagesize=(W, H), invariant=1)
    c.setTitle(press.shape(m["title"]))
    tone = HexColor(m["color"] if re.fullmatch(r"#[0-9a-f]{6}", m.get("color") or "") and sum(bytes.fromhex(m["color"][1:])) < 330 else "#3a1d14")
    c.setFillColor(HexColor("#fbf7ee"))
    c.rect(0, 0, W, H, stroke=0, fill=1)
    c.setFillColor(tone)
    c.rect(0, H - 300, W, 300, stroke=0, fill=1)
    put = lambda x, y, w, h, flow: Frame(x, y, w, h, 0, 0, 0, 0).addFromList([KeepInFrame(w, h - 2, flow, mode="shrink")], c)
    put(60, H - 262, W - 120, 210, [Paragraph(press.rich(m["title"][:170], "Body-Bold"), ParagraphStyle("t", fontName="Body-Bold", fontSize=46, leading=54, textColor=white))])
    press.say(c, 60, H - 280, about(m)[:100], 16, HexColor("#e9c37a"))
    y = H - 340
    figs = [im for i in m["items"] if i["size"][0] / max(i["size"][1], 1) < 5 for im in [room.picture(m["id"], i)] if im][:2] or [im for im in [cover(room, m, 1400) if m["kind"] == "Picture" else None] if im]
    if figs:
        w = (W - 120 - 24 * (len(figs) - 1)) / len(figs)
        hh = min(340, max(im.height * w / im.width for im in figs))
        for k, im in enumerate(figs):
            s = min(w / im.width, hh / im.height)
            c.drawImage(ImageReader(press.flat(im)), 60 + k * (w + 24) + (w - im.width * s) / 2, y - hh + (hh - im.height * s) / 2, im.width * s, im.height * s)
        y -= hh + 34
    elif pop := room.facts(m["id"]).get("pop"):
        ch = press.bars(list(zip(pop[0]["l"], pop[0]["v"])))
        c.saveState()
        c.translate(60, y - ch[1] * 1.45)
        c.scale(1.45, 1.45)
        ch[0](c, press.WIDE, ch[1])
        c.restoreState()
        y -= ch[1] * 1.45 + 40
    big = ParagraphStyle("b", fontName="Body", fontSize=19, leading=27, textColor=press.INK, leftIndent=22, bulletIndent=2, bulletFontSize=19, spaceAfter=12)
    say = m.get("facts") if m["kind"] == "Data" else [t for t, _, _ in key_sentences(room, m["id"], 6)] or [m.get("abstract") or ""]
    put(60, 70, W - 120, y - 80, [Paragraph(press.rich(t), big, bulletText="•") for t in say[:7] if t])
    c.save()
    return room.away(p, "The poster is ready. It is made for A3 paper.")


def restore(room: Room, d) -> dict:
    """An old scan with a white background and dark letters again."""
    m = room.open(d["id"])
    src = original(room.out, m["id"]) if m["what"] == "PDF" else paper_file(room.out, m["id"])
    im0 = None
    if m["kind"] == "Picture" or "picture" in m["what"].lower():
        im0 = Image.open(original(room.out, m["id"])).convert("RGB")
    p = room.shelve(safe(f"{m['title'][:70]} (restored)") + ".pdf", "restore", [m["id"]])
    pages = []
    with pdfium.PdfDocument(str(src)) as pdf:
        for n in range(1 if im0 else min(len(pdf), 300)):
            pages.append((im0 or pdf[n].render(scale=150 / 72 if len(pdf) > 60 else 200 / 72).to_pil().convert("RGB"), pdf[n].get_size() if not im0 else None))
            pages[-1] = (whiten(pages[-1][0]), pages[-1][1])
    _picture_pdf(pages, p, m["title"])
    return room.shelf(p, f"{len(pages)} {'page is' if len(pages) == 1 else 'pages are'} clean again. The old file is unchanged.", of=[m["id"]])


def whiten(im: Image.Image) -> Image.Image:
    """Remove shadows and yellowing: each area is compared with the paper around it."""
    im.thumbnail((2400, 3200))
    small = im.resize((max(1, im.width // 8), max(1, im.height // 8)), Image.BILINEAR)
    back = small.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(7)).resize(im.size, Image.BICUBIC)
    a, b = np.asarray(im, np.float32), np.maximum(np.asarray(back, np.float32), 40)
    x = np.clip(a / b, 0, 1)
    x = np.clip((x - .28) / (.93 - .28), 0, 1) ** 1.15
    return Image.fromarray((x * 255).astype(np.uint8))


def _picture_pdf(pages, target, title=""):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.utils import ImageReader
    c = Canvas(str(target), invariant=1)
    c.setTitle(press.shape(title))
    for im, size in pages:
        w, h = size or (595.3, 595.3 * im.height / im.width)
        c.setPageSize((w, h))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=84)
        b.seek(0)
        c.drawImage(ImageReader(b), 0, 0, w, h)
        c.showPage()
    c.save()


def cuts(room: Room, d) -> dict:
    """Where a pile of scanned papers probably changes from one document to the next."""
    m = room.open(d["id"])
    n = len(m["pages"])
    if n < 2:
        raise ValueError("This book has a single page.")
    first, starts, why = {}, {1}, {}
    for t in room.passages(m["id"]):
        first.setdefault(t["p"], []).append(said(t))
    blank = set()
    with pdfium.PdfDocument(str(paper_file(room.out, m["id"]))) as pdf:
        for i in range(min(n, 400)):
            g = np.asarray(pdf[i].render(scale=.35).to_pil().convert("L"))
            if (g < 170).mean() < .0015:
                blank.add(i + 1)
    for i in range(2, n + 1):
        t = " ".join(first.get(i, []))[:1500]
        if i - 1 in blank and i not in blank:
            starts.add(i)
            why[i] = "after a blank page"
        elif re.search(r"\b(?:page|p\.)\s*1\s*(?:of|sur|/|de)\s*\d+\b", t, re.I):
            starts.add(i)
            why[i] = "it says page 1"
        elif abs(m["pages"][i - 1][0] - m["pages"][i - 2][0]) > 12 or abs(m["pages"][i - 1][1] - m["pages"][i - 2][1]) > 12:
            starts.add(i)
            why[i] = "another paper size"
    s = sorted(starts)
    return {"ranges": ", ".join(f"{a}-{b - 1}" if b - 1 > a else str(a) for a, b in zip(s, s[1:] + [n + 1])), "why": [f"Page {k}: {v}" for k, v in sorted(why.items())][:20], "pages": n}


def split(room: Room, d) -> dict:
    m = room.open(d["id"])
    got = re.findall(r"(\d+)\s*(?:-\s*(\d+))?", str(d.get("ranges") or ""))
    n = len(m["pages"])
    rows = [(int(a), int(b or a)) for a, b in got]
    if not rows or any(not 1 <= a <= b <= n for a, b in rows):
        raise ValueError(f"Write the pages like this: 1-3, 4-6. The book has {n} pages.")
    names = []
    with pikepdf.open(paper_file(room.out, m["id"])) as src:
        for a, b in rows[:80]:
            with pikepdf.new() as pdf:
                pdf.pages.extend(src.pages[a - 1:b])
                p = room.shelve(safe(f"{m['title'][:60]}, pages {a}-{b}" if b > a else f"{m['title'][:60]}, page {a}") + ".pdf", "split", [m["id"]])
                pdf.save(p)
                names.append(p)
    return room.shelf(names[0], f"{len(names)} separate books are on their way.", of=[m["id"]])


def repair(room: Room, d) -> dict:
    """A damaged PDF saved again, or a text whose accents were scrambled."""
    m = room.get(d["id"])
    src = original(room.out, m["id"])
    if not src:
        raise ValueError("The file was not found in your folder.")
    if src.suffix.lower() == ".pdf":
        try:
            with pikepdf.open(src) as pdf:
                n = len(pdf.pages)
                if not n:
                    raise ValueError
                bad = pdf.check_pdf_syntax() if hasattr(pdf, "check_pdf_syntax") else pdf.check()
                p = room.shelve(safe(src.stem) + " (repaired).pdf", "repair", [m["id"]])
                pdf.save(p, linearize=False)
        except (pikepdf.PdfError, ValueError):
            raise ValueError("The damage is too deep: no page could be saved. A copy from a backup is needed.")
        return room.shelf(p, f"{n} pages were saved in a sound file." + (f" {len(bad)} faults were found on the way." if bad else " No fault was found in the old one."))
    raw = src.read_bytes()[:20_000_000]
    try:
        t = raw.decode("utf-8")
    except UnicodeDecodeError:
        t = raw.decode("cp1252", "replace")
    good = mend(t)
    if good == t and raw.isascii() | (raw.decode("utf-8", "ignore").encode() == raw):
        raise ValueError("The accents of this file are already right.")
    p = room.shelve(safe(src.stem) + f" (repaired){src.suffix}", "repair", [m["id"]])
    p.write_text(good, encoding="utf-8", newline="")
    return room.shelf(p, "The accents are right again, and the file is saved as UTF-8.")


def mend(t: str) -> str:
    """Ã© becomes é again, line by line."""
    out = []
    for line in t.split("\n"):
        for _ in range(2):
            if not re.search(r"Ã.|Â.|â€|Å“", line):
                break
            try:
                line = line.encode("cp1252").decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                line = re.sub(r"(?:[ÃÂÅ][\u0080-\u00ff\u0152-\u2122]|â€[\u0080-\u2122])", lambda m: _one(m[0]), line)
                break
        out.append(line)
    return "\n".join(out)


def _one(s):
    try:
        return s.encode("cp1252").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def booklet(room: Room, d) -> dict:
    """Pages arranged so that a pile printed on both sides folds into a booklet."""
    m = room.get(d["id"])
    p = room.take(safe(f"Booklet {m['title'][:70]}") + ".pdf")
    with pikepdf.open(paper_file(room.out, m["id"])) as src, pikepdf.new() as pdf:
        n = len(src.pages)
        if n > 200:
            raise ValueError("A folded booklet works up to about 200 pages. Split the book first.")
        total = (n + 3) // 4 * 4
        order = []
        for i in range(total // 4):
            order += [(total - 2 * i, 2 * i + 1), (2 * i + 2, total - 2 * i - 1)]
        W, H = 841.9, 595.3
        for a, b in order:
            pg = pdf.add_blank_page(page_size=(W, H))
            for x, k in ((0, a), (W / 2, b)):
                if k <= n:
                    pg.add_overlay(src.pages[k - 1], pikepdf.Rectangle(x + 14, 14, x + W / 2 - 14, H - 14))
        pdf.save(p)
    return room.away(p, f"{len(order)} sides, {len(order) // 2} sheets of A4. Print on both sides, flip on the short edge, fold in the middle.")


def lock(room: Room, d) -> dict:
    """A copy that opens only with a password."""
    m = room.get(d["id"])
    w = str(d.get("password") or "")
    if len(w) < 6:
        raise ValueError("Choose a password with at least 6 characters.")
    p = room.take(safe(f"{m['title'][:70]} (locked)") + ".pdf")
    with pikepdf.open(paper_file(room.out, m["id"])) as pdf:
        pdf.save(p, encryption=pikepdf.Encryption(user=w, owner=w, R=6))
    return room.away(p, "The copy is locked with AES-256. Without the password nobody can open it, and nobody can recover it for you.")


# ---------- sharing without telling too much ----------
HIDE = {"mail": facts.MAIL, "phone": facts.PHONE, "money": facts.MONEY, "date": facts.DATE,
        "number": re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}\b|(?<![\d.,])\d(?:[ -]?\d){7,18}(?![\d.,])")}


def ink(room: Room, d) -> dict:
    """A copy where chosen things are painted over. The pages become pictures, so nothing stays underneath."""
    m = room.get(d["id"])
    kinds = [k for k in d.get("hide") or [] if k in HIDE]
    names = [w.strip() for w in re.split(r"[,;\n]", str(d.get("words") or "")) if len(w.strip()) > 1][:60]
    if not kinds and not names:
        raise ValueError("Choose what to hide, or write the words.")
    pats = [HIDE[k] for k in kinds] + [re.compile(r"(?<!\w)" + re.escape(w) + r"(?!\w)", re.I) for w in names]
    pages, count, blind = [], 0, []
    with pdfium.PdfDocument(str(paper_file(room.out, m["id"]))) as pdf:
        for n in range(min(len(pdf), 200)):
            pg = pdf[n]
            s = 170 / 72
            im = pg.render(scale=s).to_pil().convert("RGB")
            tp, h = pg.get_textpage(), pg.get_height()
            text = "".join(tp.get_text_range(i, 1) or " " for i in range(tp.count_chars())) if tp.count_chars() < 30_000 else ""
            text = text if len(text) == tp.count_chars() else tp.get_text_range()
            if len(text.strip()) < 4:
                blind.append(n + 1)
            dr = ImageDraw.Draw(im)
            for q in pats:
                for x in q.finditer(text.replace("\r", " ").replace("\n", " ")):
                    count += 1
                    rows: list = []
                    for i in range(x.start(), min(x.end(), tp.count_chars())):
                        try:
                            l, b, r, t = tp.get_charbox(i, loose=True)
                        except Exception:
                            continue
                        if r <= l:
                            continue
                        if rows and abs(rows[-1][1] - b) < 4 and l > rows[-1][0] - 3:
                            rows[-1] = [rows[-1][0], min(b, rows[-1][1]), max(r, rows[-1][2]), max(t, rows[-1][3])]
                        else:
                            rows.append([l, b, r, t])
                    for l, b, r, t in rows:
                        dr.rectangle([(l - 1) * s, (h - t - 1) * s, (r + 1) * s, (h - b + 1) * s], fill="black")
            pages.append((im, pg.get_size()))
    if not count:
        raise ValueError("Nothing of that kind was found in the text, so no copy was made." + (" Some pages are pictures without readable text." if blind else ""))
    p = room.take(safe(f"{m['title'][:60] if not m.get('private') else 'Document'} (safe to share)") + ".pdf")
    _picture_pdf(pages, p)
    return room.away(p, f"{count} places are painted over. Look at every page before you send it" + (f": pages {', '.join(map(str, blind[:12]))} have no readable text, so nothing could be found there." if blind else "; handwriting and pictures are not checked."))


def xray(room: Room, d) -> dict:
    """What a file says about you without showing it, and what could be stolen from it."""
    m = room.get(d["id"])
    p = original(room.out, m["id"])
    if not p:
        raise ValueError("The file was not found in your folder.")
    rows, warn = hidden(p), []
    t = "" if m.get("private") else room.text(m["id"])
    for why, q in guard.KEYS:
        for x in q.finditer(t):
            warn.append(f"It holds {why}: {x[0][:8]}…")
            break
    f = room.facts(m["id"])
    for k, n in (("mail", "email address"), ("phone", "phone number")):
        v = [x[1] for x in f.get("people", []) if x[0] == k]
        if v:
            warn.append(f"{len(v)} {n}{'es' if n.endswith('s') and len(v) > 1 else 's' if len(v) > 1 else ''}: {', '.join(v[:4])}")
    if m.get("private"):
        warn.append(f"It looks like {m['private']}.")
    return {"rows": rows, "warn": warn, "can": p.suffix.lower() in (".pdf", ".docx", ".xlsx", ".pptx", ".jpg", ".jpeg", ".png", ".webp")}


def hidden(p: Path) -> list:
    out, low = [], p.suffix.lower()
    add = lambda k, v: out.append([k, str(v)[:160]]) if v not in (None, "", b"") else None
    try:
        if low == ".pdf":
            with pikepdf.open(p) as pdf:
                for k, n in (("/Author", "Author"), ("/Creator", "Made with"), ("/Producer", "Saved by"), ("/CreationDate", "Made on"), ("/ModDate", "Changed on"), ("/Keywords", "Keywords")):
                    add(n, pdf.docinfo.get(k))
                add("Attached files", len(pdf.attachments) or None)
                add("Older versions kept inside", (p.read_bytes().count(b"%%EOF") - 1) or None if p.stat().st_size < 30_000_000 else None)
        elif low in (".docx", ".xlsx", ".pptx"):
            with zipfile.ZipFile(p) as z:
                x = z.read("docProps/core.xml").decode("utf-8", "replace") if "docProps/core.xml" in z.namelist() else ""
                a = z.read("docProps/app.xml").decode("utf-8", "replace") if "docProps/app.xml" in z.namelist() else ""
                for tag, n in (("dc:creator", "Author"), ("cp:lastModifiedBy", "Last changed by"), ("dcterms:created", "Made on"), ("dcterms:modified", "Changed on"), ("cp:revision", "Times saved")):
                    if q := re.search(rf"<{tag}[^>]*>([^<]*)<", x):
                        add(n, q[1])
                for tag, n in (("Company", "Company"), ("TotalTime", "Minutes of editing")):
                    if q := re.search(rf"<{tag}>([^<]*)<", a):
                        add(n, q[1])
                add("Comments", sum("comments" in n for n in z.namelist()) or None)
                body = z.read("word/document.xml") if "word/document.xml" in z.namelist() else b""
                add("Tracked changes", (body.count(b"<w:ins ") + body.count(b"<w:del ")) or None)
        else:
            with Image.open(p) as im:
                e = im.getexif()
                for k, n in ((271, "Camera"), (272, "Model"), (305, "Program"), (306, "Taken on"), (315, "Author")):
                    add(n, e.get(k))
                g = e.get_ifd(0x8825)
                if 2 in g and 4 in g:
                    f = lambda v, r: round((float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600) * (-1 if r in ("S", "W") else 1), 5)
                    add("Place where it was taken", f"{f(g[2], g.get(1))}, {f(g[4], g.get(3))}")
                for k in ("Description", "Comment", "Software", "parameters"):
                    add(k, im.info.get(k) if isinstance(im.info.get(k), str) else None)
    except Exception:                           # not a file that can hold such details
        pass
    return out


def cleaned(p: Path, t: Path) -> None:
    """Write p to t without the details nobody sees: names, programs, dates and places."""
    low = p.suffix.lower()
    if low == ".pdf":
        with pikepdf.open(p) as pdf:
            for k in list(pdf.docinfo.keys()):
                del pdf.docinfo[k]
            if "/Metadata" in pdf.Root:
                del pdf.Root.Metadata
            pdf.save(t)
    elif low in (".docx", ".xlsx", ".pptx"):
        with zipfile.ZipFile(p) as z, zipfile.ZipFile(t, "w", zipfile.ZIP_DEFLATED) as o:
            for i in z.infolist():
                b = z.read(i)
                if i.filename == "docProps/core.xml":
                    b = re.sub(rb"(<(dc:creator|cp:lastModifiedBy|dc:description|cp:keywords)[^>]*>)[^<]*", rb"\1", b)
                elif i.filename == "docProps/app.xml":
                    b = re.sub(rb"(<(Company|Manager)>)[^<]*", rb"\1", b)
                o.writestr(i.filename, b)
    elif low in (".jpg", ".jpeg", ".png", ".webp"):
        from PIL import ImageOps
        with Image.open(p) as im:
            im2 = ImageOps.exif_transpose(im)
            new = Image.new(im2.mode, im2.size)
            if im2.mode == "P":
                new.putpalette(im2.getpalette())
            new.paste(im2)
            new.save(t, **({"quality": 95, "icc_profile": im.info.get("icc_profile")} if low in (".jpg", ".jpeg") else {}))
    else:
        raise ValueError("Only PDF, Office files and pictures keep such details.")


def scrub(room: Room, d) -> dict:
    """The same file without its hidden details."""
    m = room.get(d["id"])
    p = original(room.out, m["id"])
    t = room.take(safe(p.stem) + f" (clean){p.suffix}")
    cleaned(p, t)
    left = [x for x in hidden(t) if x[0] in ("Author", "Last changed by", "Company", "Place where it was taken", "Camera", "Model")]
    return room.away(t, "The hidden details are gone." if not left else f"Some details could not be removed: {', '.join(x[0] for x in left)}.")


# ---------- the drawer of papers ----------
SAME = [("passport", "passeport", "identity", "identite", "cin", "carte d identite", "id card"), ("cv", "resume", "curriculum"), ("diploma", "diplome", "degree", "attestation de reussite"), ("transcript", "releve", "notes", "grades"),
        ("letter", "lettre", "motivation", "cover"), ("invitation", "admission", "acceptance", "accueil"), ("receipt", "recu", "facture", "invoice", "payment", "paiement"), ("housing", "logement", "hebergement", "airbnb", "accommodation", "hotel", "loyer", "rent"),
        ("insurance", "assurance"), ("bank", "banque", "releve bancaire", "statement", "rib", "iban"), ("photo", "picture", "photo d identite"), ("ticket", "billet", "flight", "vol", "train"), ("grant", "bourse", "scholarship", "funding"),
        ("contract", "contrat", "convention"), ("certificate", "attestation", "certificat"), ("birth", "naissance"), ("exam", "examen"), ("course", "cours"), ("solution", "corrige")]


def match(room: Room, d) -> dict:
    """For every paper on a list: the files that may be it."""
    lines = [re.sub(r"^\s*(?:[-*•▪]|\d+[.)])\s*", "", l).strip() for l in re.split(r"[\n;]", str(d.get("text") or ""))]
    lines = [l for l in lines if len(l) > 1][:40]
    if not lines:
        raise ValueError("Write one paper on each line, for example: passport, diploma, proof of housing.")
    out = []
    bags = {}
    for m in room.books:
        f = Path(m["file"])
        bags[m["id"]] = {stem(w) for w in words(m["title"])}, {stem(w) for w in words(f.stem.replace("_", " "))}, {stem(w) for w in words((m.get("abstract") or "")[:700])}, " ".join(words(f"{m['title']} {f.stem.replace('_', ' ')} {(m.get('abstract') or '')[:700]}"))
    for l in lines:
        base = [stem(w) for w in words(l) if w not in STOP and w not in ASK]
        low = " ".join(words(l))
        more = {x for g in SAME if any(re.search(rf"\b{re.escape(x)}s?\b", low) for x in g) for x in g}
        got = []
        for m in room.books:
            t, f, a, whole = bags[m["id"]]
            v = sum(3 * (w in t) + 2.5 * (w in f) + .8 * (w in a) for w in base)
            v += sum((2.2 if " " in x else 1.6) for x in more if re.search(rf"\b{re.escape(x)}", whole)) if more else 0
            if m.get("private") and more & {"passport", "bank"} and ("identity" in m["private"]) == ("passport" in more):
                v += 6
            if v and m["kind"] in ("Administrative", "Private", "Picture"):
                v *= 1.5
            elif v and m["kind"] in ("Research paper", "Code", "Data"):
                v *= .45
            if v > 1.4:
                got.append((v, m))
        got.sort(key=lambda x: -x[0])
        out.append({"line": l, "options": [{"id": m["id"], "title": m["title"], "file": m["file"], "score": round(v, 1), "private": bool(m.get("private")), "pages": len(m["pages"])} for v, m in got[:6]], "sure": bool(got and got[0][0] >= 3.6)})
    return {"rows": out}


def dossier(room: Room, d) -> dict:
    """The papers of a list bound in one PDF, with the missing ones named on the first page."""
    title = " ".join(str(d.get("title") or "").split())[:120] or "Dossier"
    rows = [(str(r.get("line") or "")[:120], r.get("id")) for r in d.get("rows") or [] if r.get("line")][:60]
    if not any(i for _, i in rows):
        raise ValueError("Choose at least one file for the dossier.")
    have = [(l, room.get(i)) for l, i in rows if i]
    lost = [l for l, i in rows if not i]
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        front = Path(tmp) / "front.pdf"
        paths = [paper_file(room.out, m["id"]) for _, m in have]

        def first(at):
            s = press.Sheet(title, f"{len(have)} {'paper' if len(have) == 1 else 'papers'}, {nice_day(facts.today())}")
            s.table([["", "Paper", "File", "Page"]] + [[str(k), l, Path(m["file"]).name, str(n)] for k, ((l, m), n) in enumerate(zip(have, at), 1)], widths=[24, 190, press.WIDE - 24 - 190 - 46, 46])
            if lost and d.get("missing", True):
                s.h("Still missing")
                for l in lost:
                    s.li(l)
            s.save(front)
        first([0] * len(have))
        for _ in range(2):
            n, at = pages_in(front) + 1, []
            for x in paths:
                at.append(n)
                n += pages_in(x)
            first(at)
        p = room.take(safe(title) + ".pdf")
        join([(x, l) for x, (l, _) in zip(paths, have)], p, title, front)
    return room.away(p, f"{len(have)} papers in one PDF of {n - 1} pages." + (f" Still missing: {', '.join(lost)}." if lost else " Nothing is missing."))


def paid(room: Room, m) -> tuple | None:
    """What a receipt or invoice amounts to: (value, currency, date, page, words, references)."""
    f = room.facts(m["id"]) if isinstance(room, Room) else room
    money = f.get("money") or []
    if not money:
        return None
    top = [x for x in money if x[2]]
    x = max(top or money, key=lambda x: x[0])
    days = sorted(r[0] for r in f.get("dates", []) if r[0] <= facts.today())
    return x[0], x[1], (f.get("dates") or [[""]])[0][0] or (days[-1] if days else ""), x[3], x[5], [c[0] for c in f.get("codes", [])], bool(top)


def is_bill(m, f) -> bool:
    t = fold(m["title"] + " " + m["file"].rsplit("/", 1)[-1].replace("_", " "))
    return m["kind"] in ("Administrative", "Email", "Document") and bool(f.get("money")) and bool(re.search(r"\b(re[c]u|receipt|facture|invoice|quittance|ticket|bill|payment|paiement|order|commande|devis|note d honoraires|abonnement)|فاتور|وصل |ايصال|كشف حساب", t) or f.get("codes") and any(x[2] for x in f["money"]))


def expenses(room: Room, d=None) -> dict:
    """Every receipt and invoice as one table. The same receipt is counted once."""
    rows, seen, clash = [], {}, []
    for m in sorted(room.all, key=lambda m: bool(m.get("edition_of"))):
        f = room.facts(m["id"])
        if m.get("private") or m.get("spell") or not is_bill(m, f):
            continue
        v, cur, day, page_, words_, codes, sure = paid(room, m)
        guess = not day and bool(m.get("changed"))
        if guess:            # a bill without a full date counts for the year of its file
            day = date.fromtimestamp(m["changed"]).isoformat()
        r = {"id": m["id"], "title": m["title"], "file": m["file"], "value": v, "cur": cur, "day": day, "page": page_, "words": words_, "code": codes[0] if codes else "", "sure": sure, "twin": "", **({"by_file": 1} if guess else {})}
        for c in codes:
            if c in seen and seen[c]["cur"] == cur:
                r["twin"] = seen[c]["id"]           # another version of the same receipt
                if seen[c]["value"] != v:
                    clash.append([c, seen[c]["id"], seen[c]["value"], m["id"], v, cur])
                break
        for c in codes:
            seen.setdefault(c, r)
        rows.append(r)
    rows.sort(key=lambda r: r["day"], reverse=True)
    return {"rows": rows, "clash": clash}


def total(room: Room, d) -> dict:
    """An answer with its calculation: how much, for what, when."""
    q = str(d.get("text") or "")
    y = re.search(r"\b(20\d\d)\b", q)
    now = re.search(r"\b(?:(this year|cette annee|هذا العام|هذه السنة)|(last year|l an dernier|annee derniere|العام الماضي))", fold(q).replace("'", " "))
    year = y[1] if y else str(int(facts.today()[:4]) - bool(now[2])) if now else ""
    terms = [stem(w) for w in words(q) if w not in STOP and w not in ASK and w not in ("total", "how", "much", "many", "combien", "somme", "sum", "spent", "spend", "paid", "pay", "cost", "did", "depense", "paye", "coute", "ai", "j", "year", "annee", "receipt", "recu", "facture", "invoice", "invoices", "factures", "receipts", "recus", "bill", "bills", "expense", "depenses", "expenses", "en", "in", "my", "mes", "this", "cette", "last", "derniere", "dernier", "an") and not w.isdigit()]
    from .meaning import words as known
    more = [fold(x) for w in words(q) if stem(w) in terms for x in known(room.out).like(w) if len(x) > 3]       # the same thing in French, English or Arabic

    def about_it(r):
        t = fold(room.get(r["id"])["title"] + " " + r["file"].replace("_", " ") + " " + room.text(r["id"])[:20000])
        return any(x in {stem(w) for w in words(t)} for x in terms) or any(re.search(rf"(?<!\w)(?:ال)?{re.escape(x)}", t) for x in more)
    rows = [r for r in expenses(room)["rows"] if r["day"].startswith(year) and (not terms or about_it(r))]
    sums: dict = {}
    for r in rows:
        if not r["twin"]:
            sums[r["cur"]] = round(sums.get(r["cur"], 0) + r["value"], 3)
    return {"rows": rows, "sums": sums, "terms": terms, "year": year}


def expense_file(room: Room, d) -> dict:
    rows = expenses(room)["rows"]
    if not rows:
        raise ValueError("No receipt or invoice with an amount was found.")
    p = room.take("Expenses.csv")
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["date", "document", "amount", "currency", "reference", "counted", "file", "page"])
        w.writerows([[r["day"], r["title"], r["value"], r["cur"], r["code"], "no, same reference as another file" if r["twin"] else "yes", r["file"], r["page"]] for r in rows])
    return room.away(p, f"{len(rows)} receipts and invoices are in the table.")


def calendar(room: Room, d) -> dict:
    """The dates still to come, for the calendar of a phone or a computer."""
    today_, rows = facts.today(), []
    for m in room.books:
        if not m.get("private"):
            for x in room.facts(m["id"]).get("dates", []):
                if x[0] >= today_:
                    rows.append((x[0], m["title"], x[4], m["file"]))
    from . import agenda
    mine = [e for e in agenda.load(room.out)["events"] if e["to"] >= today_]      # what stands in the calendar of the library, with its hours
    if not rows and not mine:
        raise ValueError("No date in the future was found in your files.")
    seen = {e["from"] for e in mine}
    new = [{"id": f"{day}-{k}-{abs(hash((t, day))) % 10 ** 8}", "say": t[:90], "from": day, "to": day, "who": " ".join(f"{w}: {f}".split())[:200]} for k, (day, t, w, f) in enumerate(sorted(rows)[:400]) if day not in seen]
    p = room.take("Dates from my files.ics")
    p.write_bytes(agenda.ics(mine + new))
    n = len(mine) + len(new)
    return room.away(p, f"{n} dates are ready for your calendar. Open the file to add them." if n > 1 else "One date is ready for your calendar. Open the file to add it.")


# ---------- taking things out ----------
def harvest(room: Room, d) -> dict:
    """Every table, or every picture, of many books at once."""
    ids = d.get("ids") or [m["id"] for m in room.books]
    ms = [m for i in ids if (m := room.of.get(i)) and not m.get("private")]
    if d.get("what") == "pictures":
        p = room.take("Pictures from my books.zip")
        n = 0
        with zipfile.ZipFile(p, "w") as z:
            for m in ms:
                for i in m["items"]:
                    if i["kind"] == "figure" and (im := room.picture(m["id"], i)):
                        b = io.BytesIO()
                        im.save(b, "PNG")
                        z.writestr(f"{safe(m['title'], 50)}/{safe(i['kind'].title() + ' ' + str(i['num']) + ' ' + i['caption'][:50], 80)} p{i['page']}.png", b.getvalue())
                        n += 1
        if not n:
            p.unlink()
            raise ValueError("No picture with a caption was found.")
        return room.away(p, f"{n} pictures from {len({m['id'] for m in ms if m['items']})} books.")
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    ws0 = wb.active
    ws0.title = "Contents"
    ws0.append(["Sheet", "Table", "Book", "Page", "File"])
    n = 0
    for m in ms:
        for i in m["items"]:
            if i.get("rows") and n < 250:
                n += 1
                ws = wb.create_sheet(f"T{n}")
                for r in i["rows"]:
                    ws.append([cell(v) for v in r])
                for c in ws[1]:
                    c.font = Font(bold=True)
                ws0.append([f"T{n}", i["caption"][:200], m["title"], i["page"], m["file"]])
                ws0.cell(ws0.max_row, 1).hyperlink = f"#'T{n}'!A1"
    if not n:
        raise ValueError("No table with readable cells was found.")
    for c in ws0[1]:
        c.font = Font(bold=True)
    for k, w in zip("ABCDE", (8, 70, 50, 7, 60)):
        ws0.column_dimensions[k].width = w
    p = room.take("Tables from my books.xlsx")
    wb.save(p)
    return room.away(p, f"{n} tables in one workbook. They were read automatically, so check them against the pages before you use them.")


def cell(v):
    t = str(v).strip()
    if re.fullmatch(r"-?\d+(\.\d+)?", t) and not re.match(r"-?0\d", t) and len(t) < 16:
        return float(t) if "." in t else int(t)
    return "'" + t if t[:1] in "=+@" and len(t) > 1 else t      # never a formula


def cards(room: Room, d) -> dict:
    """Question cards from definitions and important sentences. The answer is a word taken out of the text."""
    m = room.open(d["id"])
    out, seen = [], set()
    ss = sentences(room, m["id"])
    count = Counter(stem(w) for s, *_ in ss for w in words(s) if w not in STOP and len(w) > 3 and not w.isdigit())
    title = {stem(w) for w in words(m["title"])}
    for s, p, i in ss:
        q = re.match(r"^(?:(?:An?|The|Une?|Le|La|Les|L['’])\s*)?([A-ZÀ-Þa-zà-ÿ][\w'’À-ÿ-]*(?: [\w'’À-ÿ-]+){0,4}?) (?:(?:is|are|est|sont) (?=an? |the |une? |des |les? |l['’])|(?:d[eé]signe|repr[eé]sente|means|refers to|consiste [aà]|permet(?:tent)? de) )(.{25,240}[.!?])$", s)
        if q and not re.match(r"(this|that|it|there|he|she|we|they|which|what|ce|c|il|elle|on|cette|ces|celui|ceci|cela|here|these|those|then|also|qui|que|dont|if|si)\b", fold(q[1])) and fold(q[1]) not in seen and not re.search(r"\b(this|these|above|below|ci-dessus|suivant|following)\b", s, re.I):
            seen.add(fold(q[1]))
            fr = bool(re.search(r"\b(est|sont|désigne|représente|consiste|permet)", s[len(q[1]):len(q[1]) + 20]))
            out.append({"q": (f"Qu'est-ce que : {q[1]} ?" if fr else f"What is this: {q[1]}?"), "a": s, "w": q[1], "p": p, "v": 10 + len(q[1].split())})
    for s, p, i in ss:
        if len(s) > 230:
            continue
        best = None
        for w in re.findall(r"[\w'’À-ÿ-]{4,}", s):
            k = stem(fold(w))
            if fold(w) in STOP or w.isdigit() or count[k] < 2:
                continue
            v = min(count[k], 9) + len(w) * .35 + (3 if k in title else 0) + (3 if w[0].isupper() and not s.startswith(w) else 0)
            if not best or v > best[0]:
                best = (v, w)
        if best and sum(o["w"] == best[1] for o in out) < 2:
            blank = re.sub(rf"(?<!\w){re.escape(best[1])}(?!\w)", "_____", s)
            out.append({"q": blank, "a": best[1], "w": best[1], "p": p, "v": best[0] * .5})
    out.sort(key=lambda o: -o["v"])
    pick = sorted(out[:int(d.get("most") or 40)], key=lambda o: o["p"])
    if len(pick) < 3:
        raise ValueError("There is not enough running text in this book to make cards.")
    return {"cards": [{k: o[k] for k in ("q", "a", "w", "p")} for o in pick], "id": m["id"]}


def deck(room: Room, d) -> dict:
    """The cards on paper: questions on one side, answers behind them."""
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import Frame, KeepInFrame

    from .press import Paragraph
    m = room.open(d["id"])
    cs = cards(room, {"id": d["id"], "most": 32})["cards"]
    p = room.take(safe(f"Cards {m['title'][:70]}") + ".pdf")
    c = Canvas(str(p), pagesize=(press.W, press.H), invariant=1)
    st = ParagraphStyle("c", fontName="Body", fontSize=12, leading=16.5, alignment=1, textColor=press.INK)
    w, h = press.W / 2, press.H / 4
    for a in range(0, len(cs), 8):
        for back in (0, 1):
            for k, x in enumerate(cs[a:a + 8]):
                col, row = k % 2, k // 2
                col = 1 - col if back else col
                X, Y = col * w, press.H - (row + 1) * h
                c.setStrokeColor(press.RULE)
                c.setDash(3, 3)
                c.rect(X, Y, w, h)
                fr = Frame(X + 18, Y + 24, w - 36, h - 44, 0, 0, 0, 0)
                fr.addFromList([KeepInFrame(w - 36, h - 46, [Paragraph(press.rich(x["a"] if back else x["q"]), st)], mode="shrink", vAlign="MIDDLE")], c)
                press.say(c, X + w / 2, Y + 11, f"page {x['p']}" if back else m["title"][:52], 7.5, press.SOFT, align="c")
            c.showPage()
    c.save()
    return room.away(p, f"{len(cs)} cards. Print on both sides, flip on the long edge, then cut.")


def labels(room: Room, d) -> dict:
    """Labels for real binders, with a code that a phone can read."""
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.pdfgen.canvas import Canvas
    groups: dict = {}
    key = d.get("by") if d.get("by") in ("subject", "project", "kind") else "subject"
    for m in room.books:
        if not m.get("private") and m.get(key):
            groups.setdefault(m[key], []).append(m)
    p = room.take(f"Labels by {key}.pdf")
    c = Canvas(str(p), pagesize=(press.W, press.H), invariant=1)
    w, h = press.W / 2, press.H / 5
    for k, (g, ms) in enumerate(sorted(groups.items())):
        if k and not k % 10:
            c.showPage()
        X, Y = k % 10 % 2 * w, press.H - (k % 10 // 2 + 1) * h
        c.setStrokeColor(press.RULE)
        c.rect(X + 8, Y + 8, w - 16, h - 16)
        t = f"{g}\n" + "\n".join("- " + m["title"][:44] for m in ms[:9])
        q = QrCodeWidget(t.encode("utf-8").decode("latin-1")[:560], barLevel="L")
        b = q.getBounds()
        s = 92
        dr = Drawing(s, s, transform=[s / (b[2] - b[0]), 0, 0, s / (b[3] - b[1]), 0, 0])
        dr.add(q)
        renderPDF.draw(dr, c, X + w - s - 20, Y + (h - s) / 2)
        press.say(c, X + 22, Y + h - 44, press.cut(g, w - s - 52, 15, "Body-Bold"), 15, press.INK, "Body-Bold")
        press.say(c, X + 22, Y + h - 62, f"{len(ms)} {'book' if len(ms) == 1 else 'books'}", 9.5, press.SOFT)
        for n, m in enumerate(ms[:5]):
            press.say(c, X + 22, Y + h - 80 - n * 12, press.cut(m["title"], w - s - 52, 8), 8)
    c.save()
    return room.away(p, f"{len(groups)} labels. The code on each one lists what is inside, and works without internet.")


def yearbook(room: Room, d) -> dict:
    """A year told by its files."""
    def when(m):
        return m.get("day") or datetime.fromtimestamp(m.get("changed") or 0).date().isoformat()
    ms = [m for m in room.books if not m.get("private")]
    years = Counter(when(m)[:4] for m in ms)
    y = str(d.get("year") or max(years, key=lambda k: (years[k], k)))
    ms = sorted((m for m in ms if when(m)[:4] == y and "spell" not in m), key=when)
    if not ms:
        raise ValueError(f"No file from {y} was found.")
    s = press.Sheet(f"The year {y}", f"{len(ms)} files, told by your library")
    kinds = Counter(m["kind"] for m in ms).most_common(9)
    s.chart(*press.bars(kinds)[:2], "What the files of this year are")
    by = Counter(int(when(m)[5:7]) for m in ms)
    s.chart(*press.bars([(date(2000, k, 1).strftime("%B"), by.get(k, 0)) for k in range(1, 13)])[:2], "How many files each month left behind")
    where = Counter()
    for m in ms:
        if m["kind"] != "Research paper":
            for k in room.facts(m["id"]).get("places", {}):
                where[k.split("|")[0]] += 1
    if where:
        s.p("Places named in your papers: " + ", ".join(f"{k} ({v})" for k, v in where.most_common(10)) + ".")
    for k in range(1, 13):
        mine = [m for m in ms if int(when(m)[5:7]) == k]
        if not mine:
            continue
        s.h(date(int(y), k, 1).strftime("%B"))
        for m in mine[:14]:
            s.li(f"{int(when(m)[8:10])}: {m['title'][:110]} ({m['kind']})")
        if len(mine) > 14:
            s.p(f"And {len(mine) - 14} more.", "small")
        pic = next((m for m in mine if m["kind"] == "Picture"), None) or next((m for m in mine if main_figure(room, m)), None)
        if pic:
            im = cover(room, pic, 900) if pic["kind"] == "Picture" else room.picture(pic["id"], main_figure(room, pic))
            if im:
                s.picture(im, pic["title"][:160], 230)
    p = room.shelve(f"The year {y}.pdf", "yearbook", [m["id"] for m in ms[:60]])
    s.save(p)
    return room.shelf(p, f"The yearbook of {y} is on its way.", of=[m["id"] for m in ms[:14]])


def template(room: Room, d) -> dict:
    """The same document with blanks where the dates, amounts and contacts were."""
    m = room.open(d["id"])
    src = original(room.out, m["id"])
    low = src.suffix.lower()
    subs = [(facts.MAIL, "[EMAIL]"), (facts.DATE, "[DATE]"), (facts.MONEY, "[AMOUNT]")]
    names = [a for a in m["authors"] if len(a) > 4]
    n = 0

    def blank(t):
        nonlocal n
        for q, w in subs:
            t, k = q.subn(w, t) if q is not facts.DATE else _dates(t)
            n += k
        for a in names:
            t, k = re.subn(re.escape(a), "[NAME]", t, flags=re.I)
            n += k
        return t
    p = room.take(safe(src.stem) + f" (template){src.suffix}")
    if low == ".docx":
        with zipfile.ZipFile(src) as z, zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as o:
            for i in z.infolist():
                b = z.read(i)
                if re.match(r"word/(document|header\d*|footer\d*)\.xml$", i.filename):
                    b = re.sub(r"(<w:t(?: [^>]*)?>)([^<]*)", lambda x: x[1] + escape(blank(_un(x[2])), False), b.decode("utf-8")).encode("utf-8")
                o.writestr(i.filename, b)
    elif low in (".txt", ".md", ".html", ".htm", ".tex"):
        p.write_text(blank(read_text(src, 4_000_000)), encoding="utf-8")
    else:
        raise ValueError("Templates can be made from Word, text, Markdown, LaTeX and web files.")
    if not n:
        p.unlink()
        raise ValueError("No date, amount, email or author name was found to blank out.")
    return room.away(p, f"{n} details became blanks such as [DATE] and [AMOUNT]." if n != 1 else "One detail became a blank such as [DATE] or [AMOUNT].")


def _dates(t):
    n, f = 0, fold(t)
    if len(f) != len(t):
        return facts.DATE.subn("[DATE]", t)
    out, at = [], 0
    for m in facts.DATE.finditer(f):
        out += [t[at:m.start()], "[DATE]"]
        at, n = m.end(), n + 1
    return "".join(out) + t[at:], n


def _un(t):
    return t.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'").replace("&amp;", "&")
