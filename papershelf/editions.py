"""Give every file a readable edition: a PDF made for the library. The original is never changed."""
from __future__ import annotations

import email
import email.policy
import html
import io
import json
import math
import os
import re
import shutil
import sqlite3
import struct
import subprocess
import tarfile
import wave
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from . import ledger, ocr, office, press, scroll
from .press import Sheet, num
from .sniff import read_text

Image.MAX_IMAGE_PIXELS = 300_000_000
HUGE = 40_000_000               # points of a picture beyond which it is made smaller before it is looked at
try:                                            # iPhone pictures, when the package is installed
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pass


class Unreadable(ValueError):
    """The file cannot be shown, with a reason for the reader."""


def make(path: Path, kind, target: Path, name="") -> dict:
    """Write the edition of a file. Returns what is known about it."""
    name = name or path.name
    fn = READERS.get(kind.family, _mystery)
    if kind.family == "refused":                # reading failed before: say why
        why, kind.odd = kind.odd, ""
        fn = lambda *a: _mystery(*a, why)
    try:
        info = fn(path, kind, target, name) or {}
    except Unreadable as e:
        info = _mystery(path, kind, target, name, str(e))
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, UnicodeError, ET.ParseError, json.JSONDecodeError, sqlite3.Error, struct.error, KeyError, IndexError, OSError, RecursionError) as e:
        info = _mystery(path, kind, target, name, f"The file is damaged or incomplete ({type(e).__name__}).")
    info.setdefault("title", clean_name(name))
    info["made"] = True
    info["what"] = kind.what
    if kind.odd:
        info["odd"] = f"The name ends in {kind.odd}, but the content is: {kind.what}."
    return info


def clean_name(name: str) -> str:
    """A title from a file name."""
    t = re.sub(r"(\.tar)?\.[A-Za-z0-9]{1,10}$", "", name)
    t = re.sub(r"[_]+", " ", t)
    t = re.sub(r"\s+\(\d+\)$|(?<=\d)x(?=\s*$)|@\dx", "", t)
    t = re.sub(r"\s+", " ", t).strip(" .-")
    return (t[:1].upper() + t[1:]) if t and t.islower() else t or name


def _short(t, most):
    """The first sentences of a text."""
    if len(t) <= most:
        return t
    k = max(t.rfind(x, 0, most) for x in (". ", "? ", "! "))
    return t[:k + 1] if k > most * .4 else t[:most].rsplit(" ", 1)[0] + "…"


def _by(*parts):
    return ", ".join(p for p in parts if p)


def _size(n):
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{n / 1e3:.0f} KB" if n >= 1000 else f"{n} bytes"


# ---------- data ----------

def _data_sheet(name, by, tables, target, notes=()):
    title = clean_name(name)
    s = Sheet(title, by)
    for t in notes:
        s.li(t)
    for t in tables:
        if len(tables) > 1:
            s.h(t.name)
        t.print_on(s, 2 if len(tables) > 1 else 1, 6 if len(tables) == 1 else 3)
    s.save(target)
    facts = [x for t in tables for x in t.sentences(4 if len(tables) > 1 else 6)]
    words = Counter()
    for t in tables:
        words.update(t.words)
    big = max(tables, key=lambda t: t.n * len(t.cols)) if tables else None
    return {"title": title, "kind": "Data", "abstract": " ".join([by + "."] + facts[:5]) if by else " ".join(facts[:5]), "facts": facts,
            "words": dict(words.most_common(60)), "columns": [c.name for c in big.cols][:200] if big else []}


def _table(path, kind, target, name):
    t = ledger.Table(clean_name(name), ledger.read_table(read_text(path, 120_000_000)))
    if not t.cols:
        raise Unreadable("There is no table in this file.")
    more = " (the first 200,000)" if t.n >= ledger.MAX_ROWS else ""
    return _data_sheet(name, f"{t.n:,} rows{more} and {len(t.cols)} columns", [t], target)


def _workbook(path, kind, target, name):
    import openpyxl
    try:
        book = openpyxl.load_workbook(path, data_only=True)
        plain = openpyxl.load_workbook(path)
    except Exception as e:
        raise Unreadable(f"Excel files of this form cannot be read here ({type(e).__name__}). It may be protected by a password.") from e
    tables, notes, formulas = [], [], 0
    for ws in book.worksheets:
        rows = []
        for r in ws.iter_rows(values_only=True):
            rows.append(list(r))
            if len(rows) > ledger.MAX_ROWS:
                break
        while rows and not any(c not in (None, "") for c in rows[-1]):
            rows.pop()
        rows = [r for r in rows if any(c not in (None, "") for c in r)]
        if ws.sheet_state != "visible":
            notes.append(f"The sheet “{ws.title}” is hidden in Excel.")
        cells = [c for r in plain[ws.title].iter_rows() for c in r if isinstance(c.value, str) and c.value.startswith("=")]
        formulas += len(cells)
        bad = [f"{c.coordinate} ({ws[c.coordinate].value})" for c in cells if isinstance(ws[c.coordinate].value, str) and ws[c.coordinate].value.startswith("#")]
        if bad:
            notes.append(f"{len(bad)} formula{'s' if len(bad) > 1 else ''} in “{ws.title}” give{'' if len(bad) > 1 else 's'} an error: {', '.join(bad[:4])}.")
        if rows:
            tables.append(ledger.Table(ws.title, rows))
    if formulas:
        notes.append(f"{formulas:,} cell{'s are' if formulas > 1 else ' is'} calculated by a formula.")
    if not tables:
        raise Unreadable("Every sheet of this workbook is empty.")
    return _data_sheet(name, f"{len(tables)} sheet{'s' if len(tables) > 1 else ''}, {sum(t.n for t in tables):,} rows", tables, target, notes)


def _records(v):
    """Rows from a list of objects."""
    keys = list(dict.fromkeys(k for r in v[:5000] for k in r))
    flat = lambda x: x if isinstance(x, (str, int, float)) or x is None else json.dumps(x, ensure_ascii=False)[:200]
    return [keys] + [[flat(r.get(k)) if not isinstance(r.get(k), bool) else str(r.get(k)) for k in keys] for r in v[:ledger.MAX_ROWS]]


def _outline(v, depth=0, name="", out=None):
    out = [] if out is None else out
    if len(out) > 150:
        return out
    pad = "    " * depth
    if isinstance(v, dict):
        out.append(f"{pad}{name or 'object'}: {len(v)} entries")
        for k, x in list(v.items())[:30 if depth < 2 else 8]:
            _outline(x, depth + 1, str(k)[:60], out)
        if len(v) > (30 if depth < 2 else 8):
            out.append(f"{pad}    … and {len(v) - (30 if depth < 2 else 8)} more")
    elif isinstance(v, list):
        kinds = Counter(type(x).__name__ for x in v[:2000])
        what = {"dict": "objects", "str": "texts", "int": "numbers", "float": "numbers", "list": "lists", "bool": "yes or no values"}
        out.append(f"{pad}{name or 'list'}: {len(v):,} {what.get(kinds.most_common(1)[0][0], 'values') if kinds else 'values, empty'}")
        if v and isinstance(v[0], (dict, list)) and depth < 4:
            _outline(v[0], depth + 1, "the first", out)
    else:
        t = json.dumps(v, ensure_ascii=False)
        out.append(f"{pad}{name}: {t if len(t) < 90 else t[:88] + '…'}")
    return out


def _json(path, kind, target, name):
    text = read_text(path, 200_000_000)
    try:
        v = json.loads(text)
    except ValueError:
        v = []
        for line in text.split("\n"):
            if line.strip():
                try:
                    v.append(json.loads(line))
                except ValueError as e:
                    if len(v) < 2:
                        raise Unreadable(f"This is not valid JSON: {e}.") from e
    if isinstance(v, dict) and v.get("type") == "FeatureCollection" and isinstance(v.get("features"), list):
        v = [{**(f.get("properties") or {}), "shape": (f.get("geometry") or {}).get("type")} for f in v["features"]]
    if isinstance(v, list) and len(v) > 1 and sum(isinstance(x, dict) for x in v) > .9 * len(v):
        t = ledger.Table(clean_name(name), _records([x for x in v if isinstance(x, dict)]))
        return _data_sheet(name, f"{t.n:,} records with {len(t.cols)} fields", [t], target)
    if isinstance(v, dict) and v and all(isinstance(x, list) and len(x) == len(next(iter(v.values()))) for x in v.values()) and len(next(iter(v.values()))) > 3 and len(v) > 1:
        keys = list(v)
        rows = [keys] + [[x if isinstance(x, (str, int, float)) or x is None else json.dumps(x)[:200] for x in r] for r in zip(*v.values())]
        t = ledger.Table(clean_name(name), rows)
        return _data_sheet(name, f"{t.n:,} rows and {len(t.cols)} columns", [t], target)
    tables, seen = [], []

    def look(x, where, depth=0):
        if depth > 4 or len(tables) > 5:
            return
        if isinstance(x, list) and len(x) > 2 and all(isinstance(q, dict) for q in x[:50]):
            tables.append(ledger.Table(where or "records", _records([q for q in x if isinstance(q, dict)])))
        elif isinstance(x, dict):
            for k, q in x.items():
                look(q, f"{where}.{k}" if where else str(k), depth + 1)
    look(v, "")
    s = Sheet(clean_name(name), f"{kind.what}, {_size(path.stat().st_size)}")
    s.h("What it holds")
    s.code("\n".join(_outline(v)), numbers=False)
    if isinstance(v, list) and v and all(isinstance(x, str) for x in v[:50]):
        n = [len(x.split()) for x in v]
        seen.append(f"{len(v):,} texts of {min(n)} to {max(n)} words.")
        s.h("The first texts")
        for x in v[:25]:
            s.li(x[:400])
    elif isinstance(v, dict) and v and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v.values()) and 2 < len(v) <= 40 and min(v.values()) >= 0:
        fn, h = press.bars(sorted(v.items(), key=lambda q: -q[1]))
        s.chart(fn, h, "The values in this file.")
    for t in tables:
        s.h(t.name)
        t.print_on(s, 2, 3)
    s.save(target)
    facts = seen + [x for t in tables for x in t.sentences(3)]
    top = ", ".join(list(v)[:12]) if isinstance(v, dict) else ""
    return {"kind": "Data", "abstract": " ".join([f"{kind.what}" + (f" with {top}." if top else f" with {len(v):,} entries." if isinstance(v, list) else ".")] + facts[:4]), "facts": facts, "columns": [str(k) for k in v][:200] if isinstance(v, dict) else []}


def _xml(path, kind, target, name):
    text = read_text(path, 60_000_000)
    if re.search(r"<!ENTITY", text[:20000]):
        raise Unreadable("This XML file defines its own entities, which can be unsafe to open. It is listed but not read.")
    root = ET.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", text))
    short = lambda t: re.sub(r"\{.*?\}", "", t) if isinstance(t, str) else "comment"
    n = Counter(short(e.tag) for e in root.iter())
    rep = [(t, k) for t, k in n.most_common(8) if k > 3]
    s = Sheet(clean_name(name), f"XML data, {_size(path.stat().st_size)}")
    fn, h = press.bars(n.most_common(18))
    s.chart(fn, h, "How often each element appears.")
    for t, _ in rep[:3]:
        rows = [{**{short(k): v for k, v in e.attrib.items()}, **{short(c.tag): (c.text or "").strip() for c in e if not len(c)}, **({"text": e.text.strip()} if (e.text or "").strip() and not len(e) else {})} for e in root.iter() if short(e.tag) == t]
        if any(len(r) > 1 for r in rows):
            s.h(t)
            ledger.Table(t, _records(rows)).print_on(s, 2, 2)
    s.save(target)
    return {"kind": "Data", "abstract": f"XML data. The main element is “{short(root.tag)}”, with {sum(n.values()):,} elements of {len(n)} kinds: {', '.join(t for t, _ in n.most_common(8))}."}


def _database(path, kind, target, name):
    con = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    try:
        con.text_factory = lambda b: b.decode("utf-8", "replace")
        names = [r[0] for r in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]
        q = lambda n: '"' + n.replace('"', '""') + '"'
        s = Sheet(clean_name(name), f"SQLite database, {len(names)} tables")
        size = {n: con.execute(f"select count(*) from {q(n)}").fetchone()[0] for n in names}
        keys = [(n, r[3], r[2], r[4]) for n in names for r in con.execute(f"pragma foreign_key_list({q(n)})")]
        if names:
            fn, h = press.bars(sorted(size.items(), key=lambda x: -x[1])[:25])
            s.chart(fn, h, "Number of rows in each table.")
        if len(keys) > 1:
            fn, h, _ = scroll.diagram(list(dict.fromkeys((a, c) for a, _, c, _ in keys)), {n: i for i, n in enumerate(names)})
            s.chart(fn, h, "An arrow goes from a table to the one it refers to.")
        if keys:
            s.table([["Table", "Column", "Refers to"]] + [[a, b, f"{c}.{d or 'key'}"] for a, b, c, d in keys], "Links between tables.")
        for n in sorted(names, key=lambda n: -size[n])[:12]:
            cur = con.execute(f"select * from {q(n)} limit 50000")
            head = [d[0] for d in cur.description]
            s.h(n)
            ledger.Table(n, [head] + [[("(binary)" if isinstance(v, bytes) else v) for v in r] for r in cur]).print_on(s, 2, 2)
        s.save(target)
    finally:
        con.close()
    return {"kind": "Data", "abstract": f"A database with {len(names)} tables: " + ", ".join(f"{n} ({size[n]:,} rows)" for n in names[:10]) + ".", "columns": names}


def _array(path, kind, target, name):
    with open(path, "rb") as f:
        one = f.read(6) == b"\x93NUMPY"
    try:
        z = {"array": np.load(path, allow_pickle=False)} if one else dict(np.load(path, allow_pickle=False).items())
    except ValueError as e:
        raise Unreadable("This array holds Python objects. Opening it could run code, so it is listed but not read.") from e
    s = Sheet(clean_name(name), f"{len(z)} array{'s' if len(z) > 1 else ''}")
    rows = [["Name", "Shape", "Type", "Lowest", "Highest", "Average"]]
    for k, a in z.items():
        ok = a.size and a.dtype.kind in "iufb"
        v = a.astype(float).ravel() if ok else None
        v = v[np.isfinite(v)] if ok else None
        rows.append([k, " × ".join(map(str, a.shape)) or "one value", str(a.dtype)] + ([num(float(v.min())), num(float(v.max())), num(float(v.mean()))] if ok and len(v) else ["", "", ""]))
    s.table(rows, "What the file holds.")
    for k, a in list(z.items())[:4]:
        if a.dtype.kind in "iuf" and a.size > 20:
            v = a.astype(float).ravel()
            v = v[np.isfinite(v)]
            if len(v) and v.min() < v.max():
                c, e = np.histogram(v, 24)
                fn, h = press.histogram(c.tolist(), e.tolist())
                s.chart(fn, h, f"Values of {k}.")
    s.save(target)
    return {"kind": "Data", "abstract": "NumPy data: " + ", ".join(f"{r[0]} ({r[1]})" for r in rows[1:9]) + "."}


def _parquet(path, kind, target, name):
    try:
        import pyarrow.parquet as pq
    except ImportError as e:
        raise Unreadable("Parquet tables need one more package. Install it with: pip install pyarrow") from e
    t = pq.read_table(path).slice(0, ledger.MAX_ROWS).to_pydict()
    T = ledger.Table(clean_name(name), [list(t)] + [list(r) for r in zip(*t.values())])
    return _data_sheet(name, f"{T.n:,} rows and {len(T.cols)} columns", [T], target)


def _bib(path, kind, target, name):
    text = read_text(path)
    items = []
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", text):
        if m[1].lower() in ("comment", "string", "preamble"):
            continue
        d, k = 1, m.end()
        while k < len(text) and d:
            d += (text[k] == "{") - (text[k] == "}")
            k += 1
        f = {a.lower(): re.sub(r"[{}]|\s+", lambda x: " " if x[0].isspace() else "", b).strip() for a, b in re.findall(r"(\w+)\s*=\s*(\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}|\"[^\"]*\"|\d+)", text[m.end():k])}
        items.append({"type": m[1].lower(), "key": m[2], **{a: b.strip('"') for a, b in f.items()}})
    if not items:
        raise Unreadable("No reference was found in this list.")
    s = Sheet(clean_name(name), f"{len(items)} references")
    years = Counter(i["year"][:4] for i in items if re.match(r"\d{4}", i.get("year", "")))
    facts = []
    same = [k for k, v in Counter(re.sub(r"\W", "", i.get("title", "").lower()) for i in items).items() if v > 1 and k]
    if same:
        facts.append(f"{len(same)} work{'s appear' if len(same) > 1 else ' appears'} twice.")
    need = [i["key"] for i in items if not i.get("title") or not i.get("author") or not i.get("year")]
    if need:
        facts.append(f"{len(need)} reference{'s lack' if len(need) > 1 else ' lacks'} a title, an author or a year: {', '.join(need[:5])}.")
    if facts:
        s.h("To check")
        for t in facts:
            s.li(t)
    if len(years) > 2:
        lo, hi = min(map(int, years)), max(map(int, years))
        if hi - lo < 60:
            fn, h = press.histogram([years.get(str(y), 0) for y in range(lo, hi + 1)], [y - .5 for y in range(lo, hi + 2)])
            s.chart(lambda c, w, q: _years(c, w, q, lo, hi, years), 160, "References by year.")
    s.table([["Key", "Authors", "Title", "Year", "Where"]] + [[i["key"], i.get("author", "").replace(" and ", "; ")[:120], i.get("title", ""), i.get("year", ""), i.get("journal") or i.get("booktitle") or i.get("publisher", "")] for i in items], "The references.", widths=[70, 110, 170, 30, press.WIDE - 380])
    s.save(target)
    return {"kind": "Data", "abstract": f"{len(items)} references" + (f" from {min(years)} to {max(years)}" if years else "") + ". " + " ".join(facts), "facts": facts, "subject": "Computing"}


def _years(c, w, h, lo, hi, by):
    n, top, x0 = hi - lo + 1, max(by.values()), 26
    bw = min(24, (w - x0 - 6) / n)
    for i, y in enumerate(range(lo, hi + 1)):
        v = by.get(str(y), 0)
        if v:
            c.setFillColor(press.SERIES[0])
            c.rect(x0 + i * bw + 1, 20, bw - 2, v / top * (h - 40), stroke=0, fill=1)
            if bw > 9:
                press.say(c, x0 + (i + .5) * bw, 23 + v / top * (h - 40), str(v), 7.4, press.SOFT, align="c")
        if n <= 12 or not (y - lo) % max(1, math.ceil(n / 12)):
            press.say(c, x0 + (i + .5) * bw, 8, str(y), 7.6, press.SOFT, align="c")


def _calendar(path, kind, target, name):
    text = re.sub(r"\n[ \t]", "", read_text(path))
    rows = []
    for b in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        f = {m[1]: m[2].strip().replace("\\,", ",").replace("\\n", " ").replace("\\;", ";") for m in re.finditer(r"^([A-Z-]+)(?:;[^:\n]*)?:(.*)$", b, re.M)}
        d = re.match(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d))?", f.get("DTSTART", ""))
        rows.append(["-".join(d.groups()[:3]) + (f" {d[4]}:{d[5]}" if d[4] else "") if d else "", f.get("SUMMARY", ""), f.get("LOCATION", "")])
    rows.sort()
    s = Sheet(clean_name(name), f"{len(rows)} events")
    s.table([["When", "What", "Where"]] + rows, "The events.")
    s.save(target)
    return {"kind": "Document", "abstract": f"A calendar with {len(rows)} event{'s' if len(rows) != 1 else ''}" + (f", from {rows[0][0][:10]} to {rows[-1][0][:10]}. The first is “{rows[0][1]}”." if rows else ".")}


def contacts_in(text: str) -> list[list[str]]:
    """[name, numbers, addresses, post, street] of every card in the address book of a phone."""
    import quopri
    text, rows = re.sub(r"=\r?\n(?==)", "", re.sub(r"\r?\n[ \t]", "", text)), []
    for b in re.findall(r"BEGIN:VCARD(.*?)END:VCARD", text, re.S | re.I):
        f: dict = {}
        for m in re.finditer(r"^(?:item\d+\.)?([A-Z-]+)((?:;[^:\n]*)?):(.*)$", b, re.M | re.I):
            v = m[3].strip()
            if "QUOTED-PRINTABLE" in m[2].upper():
                v = quopri.decodestring(v.encode("ascii", "ignore")).decode("utf-8", "replace")
            f.setdefault(m[1].upper(), []).append(re.sub(r"\\([,;:])", r"\1", v.replace("\\n", " ")))
        join = lambda k: ", ".join(dict.fromkeys(" ".join(x for x in v.split(";") if x) for v in f.get(k, [])))
        who = join("FN") or join("N")
        if who or f.get("TEL"):
            rows.append([who, join("TEL"), join("EMAIL").lower(), ", ".join(x for x in (join("TITLE"), join("ORG")) if x), join("ADR")])
    return sorted(rows, key=lambda r: r[0].casefold())


def _cards(path, kind, target, name):
    """The contacts of a phone or an address book: one line for each person."""
    rows, head = contacts_in(read_text(path, 5_000_000)), ("Name", "Phone", "E-mail", "Post", "Address")
    s = Sheet(clean_name(name), f"{len(rows)} contacts")
    if len(rows) == 1:
        for k, v in zip(head, rows[0]):
            if v:
                s.p(f"{k}: {v}")
    else:
        s.table([list(head)] + rows, "The contacts.")
    s.save(target)
    return {"kind": "Document", "title": rows[0][0] if len(rows) == 1 and rows[0][0] else clean_name(name), "abstract": f"{len(rows)} contact{'s' if len(rows) != 1 else ''}" + (f": {', '.join(r[0] for r in rows[:4] if r[0])}." if rows else ".")}


# ---------- code ----------

def _code(path, kind, target, name):
    text = read_text(path, 5_000_000)
    p = scroll.Program(text, kind.what)
    s = Sheet(name, f"{kind.what} code")
    said = p.about.replace("\n", " ") if p.about else ""
    s.p(p.summary())
    p.print_on(s)
    s.save(target)
    title = re.split(r"(?<=[.!?])\s|\s:\s*$", said)[0].strip(" .:") if said else ""
    return {"title": f"{name}: {title}" if 8 < len(title) <= 90 and not re.search(r"copyright|licen[cs]e|generated", title, re.I) else name, "kind": "Code", "subject": "Computing", "abstract": p.summary(), "uses": p.files, "lang": kind.what,
            "words": dict(Counter(w for w in re.findall(r"[a-zà-ÿ]{3,}", text.lower())).most_common(80)), "todo": len(p.todo), "defines": [f["n"] for f in p.funcs][:80]}


def _settings(path, kind, target, name):
    text = read_text(path, 2_000_000)
    s = Sheet(name, kind.what)
    s.code(text)
    s.save(target)
    n = text.count("\n") + 1
    return {"title": name, "kind": "Code", "subject": "Computing", "abstract": f"{kind.what}, {n:,} lines. " + " ".join(x.strip("# ") for x in text.split("\n")[:3] if x.startswith("#"))[:300], "lang": kind.what, "uses": scroll.Program(text, "").files}


def _notebook(path, kind, target, name):
    try:
        cells, lang = scroll.notebook(read_text(path, 200_000_000))
    except (ValueError, AttributeError, TypeError) as e:
        raise Unreadable("This notebook is not valid.") from e
    code = "\n\n".join(t for k, t, _ in cells if k == "code")
    p = scroll.Program(code, lang)
    first = next((t for k, t, _ in cells if k == "markdown" and t.strip()), "")
    m = re.search(r"^#{1,3}\s+(.+)$", first, re.M)
    title = re.sub(r"[*_`#]+", "", m[1]).strip() if m else clean_name(name)
    outs = [o for _, _, r in cells for o in r]
    s = Sheet(title, f"{lang} notebook, {len(cells)} cells" + ("" if outs else ", saved without results"))
    p.about = ""
    s.h("At a glance")
    s.p(p.summary())
    wrong = [t for k, t in outs if k == "error"]
    if wrong:
        s.p(f"It stopped with an error: {wrong[0][:300]}")
    p.print_on(s, listing=False)
    s.h("The notebook")
    n = 0
    for k, t, res in cells:
        if k == "markdown":
            scroll.markdown(s, t, 2, title)
        elif t.strip():
            n += 1
            s.p(f"Cell {n}", "small")
            s.code(t if t.count("\n") < 600 else "\n".join(t.split("\n")[:600]) + "\n…")
        for what, o in res:
            if what == "image":
                s.picture(o, f"Result of cell {n}.", most=330)
            else:
                rows = o.split("\n")
                s.code("\n".join(rows[:40]) + (f"\n… {len(rows) - 40} more lines" if len(rows) > 40 else ""), numbers=False)
    s.save(target)
    text = re.sub(r"^#.*$|[*_`#>]+|!?\[([^\]]*)\]\([^)]*\)", lambda q: q[1] or "", first, flags=re.M)
    lead = _short(" ".join(text.split()), 420)
    return {"title": title, "kind": "Code", "subject": "Computing", "abstract": f"{lead} {p.summary()}".strip(), "uses": p.files, "lang": f"{lang} notebook", "todo": len(p.todo),
            "words": dict(Counter(re.findall(r"[a-zà-ÿ]{3,}", (code + first).lower())).most_common(80))}


# ---------- text ----------

def _markdown(path, kind, target, name):
    text = read_text(path)
    m = re.search(r"^#\s+(.+?)\s*#*$", text, re.M)
    title = re.sub(r"[*_`]+|<[^>]+>", "", m[1]).strip() if m else clean_name(name)

    def find(ref):
        q = (path.parent / re.sub(r"[?#].*", "", ref))
        try:
            return Image.open(q) if q.is_file() and path.parent.resolve() in q.resolve().parents else None
        except OSError:
            return None
    s = Sheet(title)
    scroll.markdown(s, text, 1, title, find)
    s.save(target)
    return {"title": title, "uses": scroll.Program(text, "").files}


def _plain(path, kind, target, name):
    text = read_text(path)
    lines = text.split("\n")
    table = sum(bool(re.search(r"\S {3,}\S|\t", l)) for l in lines) > .15 * len(lines)
    head = next((l.strip() for l in lines if l.strip()), "")
    title = head if 4 < len(head) < 100 and not head.endswith((",", ";")) and re.search(r"[A-Za-zÀ-ÿ\u0621-\u064a]{3}", head) else clean_name(name)
    s = Sheet(title.capitalize() if title.isupper() and len(title) > 40 else title)
    if table or max(map(len, lines), default=0) < 130 and sum(1 for l in lines if l.strip()) > 1.4 * len(re.split(r"\n\s*\n", text)):
        s.code("\n".join(lines[:4000]), numbers=False, fit=True)      # the author placed the words by hand
    else:
        room = 3_000_000                        # about a thousand pages; the search still knows the rest of the file by its name only
        for p in re.split(r"\n\s*\n", text)[:3000]:
            s.p(p.strip()[:room])
            room -= len(p)
            if room <= 0:
                break
    s.save(target)
    return {"title": title, "uses": scroll.Program(text, "").files}


def _latex(path, kind, target, name):
    text = read_text(path)
    body = re.sub(r"(?<!\\)%.*", "", text)

    def arg(cmd):
        m = re.search(r"\\" + cmd + r"\*?\s*(?:\[[^\]]*\]\s*)?\{", body)
        if not m:
            return ""
        d, k = 1, m.end()
        while k < len(body) and d:
            d += (body[k] == "{") - (body[k] == "}")
            k += 1
        return body[m.end():k - 1]
    title = detex(arg("title")) or clean_name(name)
    authors = [a for a in (re.sub(r"\s*[\d*†]+$", "", detex(x)).strip(" ,") for m in re.findall(r"\\author(?:\[[^\]]*\])?\s*\{((?:[^{}]|\{[^{}]*\})*)\}", body) for x in re.split(r"\\and\b|\\\\", m)) if 3 < len(a) < 60 and "@" not in a][:12]
    s = Sheet(title, ", ".join(authors))
    m = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", body, re.S)
    abstract = " ".join(detex(m[1]).split()) if m else ""
    if abstract:
        s.h("Abstract")
        s.p(abstract)
    main = body[body.find("\\begin{document}") + 16:] if "\\begin{document}" in body else body
    main = re.sub(r"\\begin\{(abstract|frontmatter|keyword)\}.*?\\end\{\1\}", "", main, flags=re.S)
    main = re.sub(r"\\begin\{(tikzpicture|pgfpicture)\}.*?\\end\{\1\}", "", main, flags=re.S)
    parts = re.split(r"\\(part|chapter|section|subsection|subsubsection|paragraph)\*?\s*(?:\[[^\]]*\])?\{((?:[^{}]|\{[^{}]*\})*)\}", main)
    level = {"part": 1, "chapter": 1, "section": 1, "subsection": 2, "subsubsection": 3, "paragraph": 3}
    _tex_block(s, parts[0] if len(parts) == 1 else "")
    for k in range(1, len(parts), 3):
        s.h(detex(parts[k + 1]), level[parts[k]])
        _tex_block(s, parts[k + 2])
    s.save(target)
    used = [Path(u).name for u in re.findall(r"\\(?:includegraphics|input|include|bibliography|addbibresource|lstinputlisting)\s*(?:\[[^\]]*\])?\{([^}]+)\}", body) for u in u.split(",")]
    return {"title": title, "authors": authors, "abstract": " ".join(abstract.split()) or None, "uses": used, "lang": "LaTeX source"}


def detex(t: str) -> str:
    t = re.sub(r"\\(?:label|cite[a-z]*|ref|eqref|vspace|hspace|corref|fnref|thanks|footnote|footnotemark|url)\*?(?:\[[^\]]*\])*\{(?:[^{}]|\{[^{}]*\})*\}", "", t)
    for a, b in (("---", "—"), ("--", "–"), ("``", "“"), ("''", "”"), ("~", " "), ("\\&", "&"), ("\\%", "%"), ("\\_", "_"), ("\\$", "$"), ("\\#", "#"), ("\\\\", " "), ("\\ldots", "…"), ("\\dots", "…"), ("\\item", "\n• ")):
        t = t.replace(a, b)
    acc = {"'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303", "c": "\u0327"}
    import unicodedata
    t = re.sub(r"\\(['`^\"~])\s*\{?\\?([A-Za-z])\}?|\\c\s*\{([A-Za-z])\}", lambda m: unicodedata.normalize("NFC", (m[2] or m[3]) + acc[m[1] or "c"]), t)
    t = re.sub(r"\\(?:begin|end)\{[^}]*\}(?:\[[^\]]*\])?", " ", t)
    for _ in range(4):
        t = re.sub(r"\\[A-Za-z]+\*?(?:\[[^\]]*\])?\{([^{}]*)\}", r"\1", t)
    t = re.sub(r"\\[A-Za-z]+\*?", "", t)
    return re.sub(r"[ \t]+", " ", re.sub(r"[{}$]", "", t)).strip()


def _tex_block(s, t):
    bits = re.split(r"\\begin\{(table\*?|figure\*?|equation\*?|align\*?|lstlisting|verbatim|thebibliography)\}(.*?)\\end\{\1\}", t, flags=re.S)
    for k in range(0, len(bits), 3):
        for p in re.split(r"\n\s*\n", bits[k]):
            p = detex(p)
            for q in re.split(r"\n\s*(?=• )", p):
                q = re.sub(r"\s*\n\s*", " ", q).strip()
                if q.startswith("• "):
                    s.li(q[2:])
                elif len(q) > 2:
                    s.p(q)
        if k + 2 < len(bits):
            env, inner = bits[k + 1].rstrip("*"), bits[k + 2]
            cap = re.search(r"\\caption(?:\[[^\]]*\])?\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}", inner)
            cap = detex(cap[1]) if cap else ""
            if env == "table":
                m = re.search(r"\\begin\{(tabular\w*|tabularx)\}(.*?)\\end\{\1\}", inner, re.S)
                rows = []
                if m:
                    b = re.sub(r"^(?:\s*(?:\[[^\]]*\]|\{(?:[^{}]|\{[^{}]*\})*\}))+", "", m[2])
                    b = re.sub(r"\\(?:toprule|midrule|bottomrule|hline|cmidrule(?:\([^)]*\))?\{[^}]*\}|cline\{[^}]*\}|addlinespace)(?:\[[^\]]*\])?", "", b)
                    b = re.sub(r"\\multi(?:column|row)\{[^}]*\}\{[^}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}", r"\1", b)
                    rows = [[detex(c) for c in re.split(r"(?<!\\)&", r)] for r in re.split(r"\\\\(?:\[[^\]]*\])?", b) if r.strip()]
                rows = [r for r in rows if any(r)]
                if rows:
                    s.table(rows, cap or "A table of the source.")
            elif env in ("lstlisting", "verbatim"):
                s.code(re.sub(r"^\[[^\]]*\]", "", inner).strip("\n"), numbers=False)
            elif env in ("equation", "align"):
                s.code(re.sub(r"\\label\{[^}]*\}", "", inner).strip(), numbers=False)
            elif env == "figure" and cap:
                s.p(f"[Figure in the source] {cap}", "small")


# ---------- web pages ----------

class _Page(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg", "iframe", "nav", "footer", "aside", "head"}
    NAMED = {"h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote"}
    BLOCK = {"p", "div", "section", "article", "main", "header", "li", "blockquote", "figcaption", "dt", "dd", "form", "label", "button", "ul", "ol", "figure", "br", "hr", "center", "address", "details", "summary", "fieldset"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.buf, self.skip, self.stack = [], "", [], []
        self.title, self.meta, self.fields, self.table, self.scripts, self.pre, self.row, self.links = "", {}, [], None, 0, 0, None, 0

    def flush(self, kind="p"):
        t = self.buf if self.pre else re.sub(r"\s+", " ", self.buf).strip()
        if t.strip():
            self.out.append((kind, t))
        self.buf = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and a.get("content"):
            self.meta[(a.get("name") or a.get("property") or "").lower()] = a["content"]
        if tag == "script":
            self.scripts += 1
        if tag in self.SKIP or re.search(r"\b(cookie|consent|advert|ads|sidebar|breadcrumb|share|social|newsletter|popup|modal)\b", f"{a.get('class', '')} {a.get('id', '')} {a.get('role', '')}".lower()) and tag in ("div", "section", "ul", "aside"):
            self.skip.append(tag)
            return
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.append(tag)
            return
        if tag in ("input", "select", "textarea") and a.get("type") not in ("hidden", "submit", "button"):
            self.fields.append(a.get("placeholder") or a.get("aria-label") or a.get("name") or a.get("id") or a.get("type") or tag)
        if tag == "a":
            self.links += 1
        if tag == "table":
            self.flush()
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.buf = ""
        elif tag == "pre":
            self.flush()
            self.pre += 1
        elif re.fullmatch(r"h[1-6]", tag) or tag in self.BLOCK and self.table is None:
            self.flush(self.kind())
            self.stack.append(tag) if tag not in ("br", "hr") and len(self.stack) < 300 else None

    def kind(self):
        for t in reversed(self.stack):
            if t in self.NAMED:
                return t
        return "p"

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
            return
        if tag in ("td", "th") and self.row is not None:
            self.row.append(re.sub(r"\s+", " ", self.buf).strip())
            self.buf = ""
        elif tag == "tr" and self.row is not None and self.table is not None:
            if any(self.row):
                self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            if self.table:
                self.out.append(("table", self.table))
            self.table, self.buf = None, ""
        elif tag == "pre" and self.pre:
            self.flush("pre")
            self.pre -= 1
        elif tag in self.stack:
            self.flush(self.kind())
            while self.stack and self.stack.pop() != tag:
                pass

    def handle_data(self, d):
        if self.lasttag == "title" and not self.title and self.skip:
            self.title = d.strip()
        if not self.skip:
            self.buf += d


def _html_on(s, parts, title="", shift=0):
    for k, t in parts:
        if k == "table":
            s.table(t)
        elif k == "pre":
            s.code(t.strip("\n"), numbers=False)
        elif k.startswith("h"):
            if t != title:
                s.h(t, min(3, max(1, int(k[1]) - 1 + shift)))
        elif k == "li":
            s.li(t)
        else:
            s.p(t, "quote" if k == "blockquote" else "p")


def _web(path, kind, target, name):
    p = _Page()
    text = read_text(path, 30_000_000)
    title = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
    p.feed(text)
    p.close()
    p.flush()
    title = re.sub(r"\s+", " ", html.unescape(title[1])).strip() if title else clean_name(name)
    s = Sheet(title or clean_name(name), _by("Web page", p.meta.get("author", ""), p.meta.get("og:site_name", "")))
    words = sum(len(t.split()) for k, t in p.out if isinstance(t, str))
    about = p.meta.get("description") or p.meta.get("og:description") or ""
    if about:
        s.p(about)
    app = words < 150 and p.fields or words < 40 and p.scripts
    if p.fields:
        s.p("It asks for: " + ", ".join(dict.fromkeys(p.fields[:15])) + ".")
    _html_on(s, p.out[:5000], title)
    if app:
        css = sum(len(m) for m in re.findall(r"<style[^>]*>(.*?)</style>", text, re.S | re.I))
        code = "\n\n".join(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", text, re.S | re.I)).strip()
        if code:
            q = scroll.Program(code, "JavaScript")
            q.print_on(s, listing=code.count("\n") < 1500)
    s.save(target)
    lead = " ".join(t for k, t in p.out if k == "p")[:500]
    return {"title": title, "kind": "Web page", "authors": [p.meta["author"]] if p.meta.get("author") and len(p.meta["author"]) < 60 else [], "abstract": about or (("An interactive page. " if app else "") + lead),
            **({"subject": "Computing"} if app else {}), "uses": [Path(u).name for u in re.findall(r"""(?:src|href)=["'](?!https?:|#|data:|mailto:)([^"'?#]+)""", text)][:60]}


def _epub(path, kind, target, name):
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("META-INF/container.xml"))
        opf = next(e.get("full-path") for e in root.iter() if e.tag.endswith("rootfile"))
        pkg, base = ET.fromstring(z.read(opf)), opf.rpartition("/")[0]
        get = lambda t: [e.text.strip() for e in pkg.iter() if e.tag.endswith("}" + t) and e.text]
        items = {e.get("id"): e.get("href") for e in pkg.iter() if e.tag.endswith("}item")}
        title, authors = (get("title") or [clean_name(name)])[0], get("creator")
        s = Sheet(title, ", ".join(authors))
        import posixpath
        import urllib.parse
        for e in [e for e in pkg.iter() if e.tag.endswith("}itemref")][:400]:
            href = posixpath.normpath(posixpath.join(base, urllib.parse.unquote(items.get(e.get("idref"), ""))))
            if href not in z.namelist():
                continue
            p = _Page()
            p.feed(z.read(href).decode("utf-8", "replace"))
            p.close()
            p.flush()
            _html_on(s, p.out, title)
        s.save(target)
        y = re.search(r"\d{4}", " ".join(get("date")))
    return {"title": title, "authors": authors, "kind": "Book", "year": int(y[0]) if y else None, "abstract": re.sub(r"<[^>]+>", "", html.unescape((get("description") or [""])[0]))[:1500] or None}


def _mail(path, kind, target, name):
    m = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
    s = Sheet(str(m["subject"] or clean_name(name)))
    s.table([[k, str(m[k])] for k in ("From", "To", "Cc", "Date") if m[k]], head=False, widths=[50, press.WIDE - 50])
    b = m.get_body(preferencelist=("plain", "html"))
    text = b.get_content() if b else ""
    if b and b.get_content_type() == "text/html":
        p = _Page()
        p.feed(text)
        p.close()
        p.flush()
        _html_on(s, p.out)
        text = " ".join(t for k, t in p.out if isinstance(t, str))
    else:
        for t in re.split(r"\n\s*\n", text):
            s.p(t.strip())
    files = [a.get_filename() for a in m.iter_attachments() if a.get_filename()]
    if files:
        s.p("Attached: " + ", ".join(files), "small")
    s.save(target)
    try:
        y = m["date"].datetime.year
    except (AttributeError, TypeError):
        y = None
    who = re.sub(r"\s*<.*", "", str(m["from"] or "")).strip('" ')
    return {"title": str(m["subject"] or clean_name(name)), "authors": [who] if who else [], "year": y, "kind": "Email", "abstract": " ".join(text.split())[:600], "uses": files}


# ---------- Word and PowerPoint ----------

W_ = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A_ = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _core(path):
    """Title, author and date written in an office file."""
    try:
        with zipfile.ZipFile(path) as z:
            t = z.read("docProps/core.xml").decode("utf-8", "replace") if "docProps/core.xml" in z.namelist() else z.read("meta.xml").decode("utf-8", "replace")
    except (KeyError, OSError, zipfile.BadZipFile):
        return {}
    get = lambda n: html.unescape(m[1]).strip() if (m := re.search(rf"<(?:\w+:)?{n}\b[^>]*>([^<]*)<", t)) else ""
    return {"title": get("title"), "author": get("creator"), "date": get("modified") or get("created") or get("date")}


def _word(path, kind, target, name):
    core, used = _core(path), office.to_pdf(path, target)
    if not used:
        if not zipfile.is_zipfile(path) or path.suffix.lower() == ".odt":
            raise Unreadable("Install LibreOffice (free) to read this kind of document.")
        _docx(path, target, name)
    odd = re.search(r"^(document|nouveau document|new document|microsoft word|untitled|sans titre)", core.get("title", ""), re.I)
    return {"title": None, "maybe": core["title"] if core.get("title") and not odd and len(core["title"]) > 5 else "", "author": core.get("author", ""), "date": core.get("date", ""), "with": used or "Papershelf", "pages": True}


def _docx(path, target, name):
    """Text, tables and pictures of a Word file, without its exact layout."""
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
        for e in list(root.iter()):             # text boxes are written twice, for old versions of Word
            for c in [c for c in e if c.tag.endswith("}Fallback")]:
                e.remove(c)
        rel = {}
        if "word/_rels/document.xml.rels" in z.namelist():
            rel = {e.get("Id"): e.get("Target") for e in ET.fromstring(z.read("word/_rels/document.xml.rels"))}
        words = lambda e: "".join(x.text or "" if x.tag == W_ + "t" else "\t" if x.tag == W_ + "tab" else "\n" if x.tag == W_ + "br" else "" for x in e.iter())
        s = Sheet(clean_name(name))
        for e in root.find(W_ + "body"):
            if e.tag == W_ + "tbl":
                cells = [["\n".join(t for q in c.iter(W_ + "p") if (t := words(q).strip())) for c in r.findall(W_ + "tc")] for r in e.findall(W_ + "tr")]
                if len(cells) > 1 and max((len(c) for r in cells for c in r), default=0) < 500:
                    s.table(cells)
                else:                           # a table used to place text on the page
                    for t in "\n".join(c for r in cells for c in r).split("\n"):
                        s.p(t)
            elif e.tag == W_ + "p":
                st = next((x.get(W_ + "val", "") for x in e.iter(W_ + "pStyle")), "")
                t = words(e).strip()
                m = re.match(r"(?:heading|titre|berschrift)\s?(\d)", st, re.I)
                if t:
                    s.h(t, int(m[1])) if m else s.li(t) if e.find(f"{W_}pPr/{W_}numPr") is not None else s.p(t)
                for b in e.iter(A_ + "blip"):
                    src = rel.get(next((v for k, v in b.attrib.items() if k.endswith("}embed")), ""))
                    try:
                        s.picture(Image.open(io.BytesIO(z.read("word/" + src))), most=330)
                    except (KeyError, OSError, TypeError):
                        pass
        s.save(target)


def _slides(path, kind, target, name):
    core, used = _core(path), office.to_pdf(path, target, True)
    info = {"title": None, "maybe": core["title"] if core.get("title") and not re.search(r"^(pr[eé]sentation|powerpoint|slide)", core["title"], re.I) else "", "author": core.get("author", ""), "date": core.get("date", ""), "with": used or "Papershelf", "pages": True, "kind": "Slides"}
    if not used:
        if not zipfile.is_zipfile(path) or path.suffix.lower() == ".odp":
            raise Unreadable("Install LibreOffice (free) to read this kind of presentation.")
        _pptx(path, target, name)
    return info


def _pptx(path, target, name):
    """Text and pictures of each slide, without its exact layout."""
    with zipfile.ZipFile(path) as z:
        names = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.search(r"\d+", n)[0]))
        s = Sheet(clean_name(name), f"{len(names)} slides")
        for k, n in enumerate(names, 1):
            root = ET.fromstring(z.read(n))
            paras = [t for t in ("".join(x.text or "" for x in p.iter(A_ + "t")).strip() for p in root.iter(A_ + "p")) if t]
            s.h(f"{k}. {paras[0][:110]}" if paras else f"Slide {k}")
            for t in paras[1:]:
                s.li(t)
            r = n.replace("slides/", "slides/_rels/") + ".rels"
            if r in z.namelist():
                for e in ET.fromstring(z.read(r)):
                    t = e.get("Target", "")
                    if "/media/" in t:
                        try:
                            s.picture(Image.open(io.BytesIO(z.read("ppt/" + t.replace("../", "")))), most=200)
                        except (KeyError, OSError):
                            pass
        s.save(target)


def _office_table(path, kind, target, name):
    used = office.to_pdf(path, target)
    if not used:
        raise Unreadable("Install LibreOffice (free) to read this kind of workbook.")
    return {"kind": "Data", "with": used, "pages": True}


# ---------- pictures ----------

GOOD = re.compile(r"^(?=.*[aeiouyàâéèêëîïôöùûü])[A-Za-zÀ-ÿ]{3,}$|^\W?[\u0621-\u0652]{3,}\W?$|^(?:de|du|la|le|et|to|of|in|is|un|en|au|à)$", re.I)


def words_in(im, lang="eng+fra", mode="11"):
    """Words that Tesseract is sure about, with their height."""
    exe = ocr.program()
    if not exe or not ocr.languages() & set(lang.split("+")):
        return []
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        g = press.flat(im)
        if max(g.size) < 1400:
            k = min(3, 1800 / max(g.size))
            g = g.resize((int(g.width * k), int(g.height * k)), Image.LANCZOS)
        g.convert("L").save(Path(d) / "p.png")
        r = subprocess.run([exe, str(Path(d) / "p.png"), "-", "-l", ocr.pick_languages(lang), "--psm", mode, "tsv"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=ocr._env())
        out = []
        for l in r.stdout.split("\n")[1:]:
            c = l.split("\t")
            if len(c) == 12 and c[11].strip() and float(c[10]) > 55:
                out.append((c[11].strip(), int(c[9]), (c[2], c[3], c[4])))
        few = sum(bool(GOOD.match(w)) for w, _, _ in out)
        if few < 30:
            turn, script = ocr._orientation(str(Path(d) / "p.png"))
            if script == "Arabic" and not turn or few < 6 and script in ("", "Latin") and min(im.size) > 350:
                got = ocr._arabic(g, d, 300, "eng" if "eng" in ocr.languages() else "")[0]
                real = [w for w in got if w[5] > 60 and re.search("[\u0621-\u064a]{3}", w[4])]
                if script == "Arabic" or len(real) > 5 and len(real) > .4 * len(got):
                    return [(w[4], w[3] - w[1], w[8]) for w in got if w[5] > 55]
    return out


def _picture(path, kind, target, name):
    try:
        with Image.open(path) as im:
            whole, big = im.size, im.width * im.height > HUGE
            if big:                             # a phone with 200 megapixels: read small at once, or it would fill the memory
                s = (HUGE / (im.width * im.height)) ** .5
                im.draft("RGB", (round(im.width * s), round(im.height * s)))
            im.load()
            exif = im.getexif()
            taken = str(exif.get(36867) or exif.get(306) or "")
            frames = getattr(im, "n_frames", 1)
            if big and im.width * im.height > HUGE:
                im = (im if im.mode in ("L", "RGB") else im.convert("L" if im.mode == "1" else "RGB")).reduce(math.ceil((im.width * im.height / HUGE) ** .5))
            tall = im.size
            im = ImageOps.exif_transpose(im)
            size = whole if im.size == tall else whole[::-1]
            shown = im.copy()
    except Image.DecompressionBombError as e:
        raise Unreadable("This picture is far too large to be opened here.") from e
    except Exception as e:
        if kind.what.startswith("HEIC"):
            raise Unreadable("iPhone pictures (HEIC) need one more package. Install it with: pip install pillow-heif") from e
        raise Unreadable("This picture is damaged and cannot be opened.") from e
    from . import seen
    eyed = seen.page(shown) if seen.ready() and min(shown.size) > 60 else None      # the eyes read a photo as it is, also turned, in poor light, or Arabic
    if eyed:
        words, turn = [(r[4], r[6], r[8]) for r in seen.rows(eyed["lines"]) if r[5] > 55], -eyed["turn"]
    else:
        words, turn = words_in(shown), 0
    good = sum(bool(GOOD.match(w)) for w, _, _ in words)
    if not eyed and good < 6 and min(size) > 350:            # a page photographed sideways looks empty
        best = good
        for a in (90, 270):
            w2 = words_in(shown.rotate(a, expand=True))
            g2 = sum(bool(GOOD.match(w)) for w, _, _ in w2)
            if g2 > best + 3 and g2 > 1.6 * best:
                words, turn, best = w2, a, g2
        good = best
    file = path
    if turn or big or kind.what.split()[0] not in ("PNG", "JPEG"):
        file = target.with_name("turned.png")
        press.flat(shown.rotate(turn, expand=True) if turn else shown).save(file)
    ocr.images_to_pdf([file], target)
    if file != path:
        file.unlink(missing_ok=True)
    d = _date_in(name) or (datetime.strptime(taken[:10], "%Y:%m:%d") if re.match(r"\d{4}:\d\d:\d\d", taken) and taken[:4] != "0000" else None)
    text = " ".join(w for w, _, _ in words)
    row = Counter(k for w, _, k in words if GOOD.match(w))
    page = good >= 30 and sum(n >= 5 for n in row.values()) >= 3        # lines of text, not the labels of a chart
    info = {**({"eyed": eyed} if eyed else {}), "seen": text[:6000], "date": d.isoformat() if d else "", "size": list(size), "year": d.year if d else None, "scan": page}
    if not eyed and not ocr.languages() & {"eng", "fra"}:      # read again when Tesseract is there
        info["later"] = "This picture was not read, because Tesseract is not installed."
    if page:
        return info                             # a page of text: read it like any scan
    shot = re.search(r"capture|screenshot|screen shot", name, re.I)
    if words:                                   # the largest words say what it shows
        lines: dict = {}
        for w, h, k in words:
            lines.setdefault(k, []).append((w, h))
        lines = {k: [x for x in l if re.fullmatch(r"[^\W_][\w'’.,:%-]*", x[0])] for k, l in lines.items() if any(GOOD.match(w) and len(w) > 3 for w, _ in l)}      # with its short words, or it reads like a telegram
        top = sorted((l for l in lines.values() if l), key=lambda l: -max(h for _, h in l))
        said = list(dict.fromkeys(" ".join(w for w, _ in l) for l in top))[:5]
    else:
        said = []
    base = clean_name(name)
    dull = shot or re.search(r"^(img|dsc|image|photo|whatsapp|pic|picture|sans titre|untitled|\d+)\b", base, re.I) or re.fullmatch(r"[\da-f -]{12,}", base, re.I)
    when = f"{d.day} {d:%B %Y}" if d else ""
    if dull:
        what = "Screenshot" if shot else "Picture"
        few = said[:3]
        while len(few) > 1 and len(", ".join(few)) > 90:      # whole lines, never half of one
            few.pop()
        title = f"{what}: {', '.join(few)}" if said else f"{what} of {when}" if when else base
        base = title[:110]
    note = f"{'Screenshot' if shot else kind.what}, {size[0]} × {size[1]} pixels" + (f", {when}" if when else "") + (f", {frames} frames" if frames > 1 else "")
    return {**info, "title": base, "kind": "Picture", "abstract": note + "." + (f" Words in it: {', '.join(said)}." if said else ""), "subject": None}


def _date_in(name):
    m = re.search(r"(20\d\d)[-_.]?(0[1-9]|1[0-2])[-_.]?([0-2]\d|3[01])(?!\d)", name)
    try:
        return datetime(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError:
        return None


def _vector(path, kind, target, name):
    if office.to_pdf(path, target):
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", " ".join(re.findall(r"<text\b.*?</text>", read_text(path), re.S)))).split())
        return {"kind": "Picture", "abstract": f"{kind.what}." + (f" Words in it: {text[:300]}." if text else "")}
    raise Unreadable("Install LibreOffice (free) to see this drawing.")


# ---------- archives, sound and the rest ----------

APPLE = "Only Apple's own programs open this file. In them, choose File, then Export, and save it as PDF, Word or Excel."


def _apple(path, kind, target, name):
    """Pages, Numbers and Keynote: the print that Apple's program put inside, when there is one; else its picture and what to do."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        if "QuickLook/Preview.pdf" in names:
            Path(target).write_bytes(z.read("QuickLook/Preview.pdf"))
            return {"title": clean_name(name), "kind": "Document", "subject": None}
        s = Sheet(clean_name(name), f"{kind.what}, {_size(path.stat().st_size)}")
        s.p(APPLE)
        shot = next((n for n in ("preview.jpg", "QuickLook/Thumbnail.jpg", "preview-web.jpg") if n in names), None)
        if shot:
            with Image.open(io.BytesIO(z.read(shot))) as im:
                s.picture(im.convert("RGB"), "Its first page.", border=True)
        s.save(target)
    return {"title": clean_name(name), "kind": "Document", "abstract": f"{kind.what}. {APPLE}", "note": APPLE, "subject": None}


def _archive(path, kind, target, name):
    """A chest: what is inside, without unpacking it here."""
    items = listing(path)
    s = Sheet(clean_name(name), f"{kind.what}, {_size(path.stat().st_size)}")
    if items is None:
        with open(path, "rb") as f:
            if f.read(2) == b"PK":
                raise Unreadable("The file is damaged or incomplete.")
        raise Unreadable("This archive needs 7-Zip (free) to be opened. It is kept closed.")
    files = [i for i in items if not i[0].endswith("/")]
    ext = Counter((Path(n).suffix.lower() or "no extension") for n, _ in files)
    s.p(f"{len(files):,} files, {_size(sum(z for _, z in files))} when unpacked.")
    if len(ext) > 1:
        fn, h = press.bars(ext.most_common(14), total=len(files))
        s.chart(fn, h, "Files by type.")
    readme = next((n for n, _ in sorted(files, key=lambda f: f[0].count("/")) if re.fullmatch(r"(?i)readme(\.md|\.txt)?", n.rsplit("/", 1)[-1])), None)
    text = ""
    if readme and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            text = z.read(readme)[:400_000].decode("utf-8", "replace")
        s.h("Its introduction")
        scroll.markdown(s, text, 2)
    s.h("What is inside")
    s.code("\n".join(tree(files)), numbers=False)
    s.save(target)
    m = re.search(r"^#\s+(.+)$", text, re.M)
    lead = next((p for p in re.split(r"\n\s*\n", text) if re.match(r"\w", p.strip()) and len(p) > 40), "")
    lead = re.sub(r"[*_`]+|!?\[([^\]]*)\]\([^)]*\)|<[^>]+>", lambda q: q[1] or "", " ".join(lead.split()))
    return {"title": re.sub(r"[*_`]+|<[^>]+>", "", m[1]).strip() if m else clean_name(name), "kind": "Archive", "abstract": (f"{lead[:500]} " if lead else "") + f"{len(files):,} files: " + ", ".join(f"{v} {k}" for k, v in ext.most_common(6)) + ".",
            "holds": [n for n, _ in files][:400]}


def listing(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            return [(i.filename if i.flag_bits & 0x800 else _old_name(i.filename), i.file_size) for i in z.infolist()]
    try:
        with tarfile.open(path) as t:
            return [(m.name + ("/" if m.isdir() else ""), m.size) for m in t]
    except (tarfile.TarError, EOFError, OSError):
        pass
    if path.suffix.lower() in (".gz", ".bz2", ".xz"):
        return [(path.stem, path.stat().st_size)]
    seven = shutil.which("7z") or shutil.which("7zz") or next((p for r in ("PROGRAMFILES", "PROGRAMFILES(X86)") if (p := os.path.join(os.environ.get(r, "?"), "7-Zip", "7z.exe")) and os.path.exists(p)), None)
    if seven:
        r = subprocess.run([seven, "l", "-ba", "-slt", "-p", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = [(m[1].replace("\\", "/") + ("/" if "D" in (m[3] or "")[:1] else ""), int(m[2] or 0)) for m in re.finditer(r"Path = (.+)\n(?:Folder = .\n)?Size = (\d*)\n(?:.*\n)*?Attributes = (.*)", r.stdout)]
        return out or None
    tar = shutil.which("bsdtar") or (shutil.which("tar") if os.name == "nt" else None)
    if tar:
        r = subprocess.run([tar, "-tf", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode == 0:
            return [(l, 0) for l in r.stdout.split("\n") if l]
    return None


def _old_name(n):
    try:
        return n.encode("cp437").decode("utf-8")
    except UnicodeError:
        return n


def tree(files, most=220):
    """Folders and files as an indented list. Long folders are shortened."""
    root: dict = {}
    for n, z in files:
        d = root
        *dirs, last = [p for p in n.split("/") if p] or [n]
        for p in dirs:
            d = d.setdefault(p + "/", {})
        d[last] = z
    out = []

    def show(d, pad):
        names = sorted(d, key=lambda k: (not k.endswith("/"), k.lower()))
        fs = [n for n in names if not isinstance(d[n], dict)]
        cutoff = set(fs[8:]) if len(fs) > 12 else set()
        for n in names:
            if len(out) > most:
                return
            if isinstance(d[n], dict):
                out.append(f"{pad}{n}")
                show(d[n], pad + "    ")
            elif n not in cutoff:
                out.append(f"{pad}{n}" + (f"  ({_size(d[n])})" if d[n] else ""))
        if cutoff:
            out.append(f"{pad}… {len(cutoff)} more files")
    show(root, "")
    return out


def _media(path, kind, target, name):
    sec = _length(path)
    long = str(timedelta(seconds=round(sec))) if sec else ""
    s = Sheet(clean_name(name), _by(kind.what, long, _size(path.stat().st_size)))
    s.p("The library lists this file but does not listen to it or watch it. Open the original to play it.")
    s.save(target)
    return {"kind": "Sound and video", "abstract": _by(kind.what, long, _size(path.stat().st_size)) + ".", "subject": None}


def _length(path):
    exe = shutil.which("ffprobe")
    if exe:
        r = subprocess.run([exe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
        try:
            return float(r.stdout.strip())
        except ValueError:
            pass
    try:
        with wave.open(str(path)) as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, EOFError, ZeroDivisionError):
        pass
    with open(path, "rb") as f:                 # MP4 and MOV keep their length in one box
        size = path.stat().st_size
        ends = f.read(3_000_000)
        if size > 3_000_000:
            f.seek(max(0, size - 6_000_000))
            ends += f.read()
    k = ends.find(b"mvhd")
    if k > 0:
        v = ends[k + 4]
        scale, dur = struct.unpack(">IQ", ends[k + 24:k + 36]) if v else struct.unpack(">II", ends[k + 16:k + 24])
        return dur / scale if scale else 0
    return 0


def _empty(path, kind, target, name):
    s = Sheet(name, "Empty file")
    s.p("There is nothing inside this file.")
    s.save(target)
    return {"title": name, "kind": "Unknown", "abstract": "This file is empty.", "subject": None, "shelve": False}


def _mystery(path, kind, target, name, why=""):
    size = path.stat().st_size
    s = Sheet(name, f"{kind.what}, {_size(size)}")
    s.p(why or "The library does not know how to read this file yet. It is kept here so that you can find it.")
    with open(path, "rb") as f:
        raw = f.read(600_000)
    found = list(dict.fromkeys(t.decode() for t in re.findall(rb"[A-Za-z][\x20-\x7e]{7,}", raw) if len(set(t)) > 5 and re.search(rb"[a-z]{3}", t)))[:40]
    if found and kind.family == "unknown":
        s.h("Readable words inside")
        s.code("\n".join(t[:110] for t in found), numbers=False)
    s.save(target)
    fam = {"picture": "Picture", "vector": "Picture", "postscript": "Picture", "archive": "Archive", "sheet": "Data", "table": "Data", "json": "Data", "xml": "Data", "database": "Data", "array": "Data", "parquet": "Data", "notebook": "Code"}.get(kind.family, "Document" if kind.what == "PDF" else "Unknown")
    return {"title": name, "kind": fam, "abstract": f"{kind.what}, {_size(size)}. {why}".strip(), "note": why, "subject": None}


READERS = {"table": _table, "sheet": _workbook, "json": _json, "xml": _xml, "database": _database, "array": _array, "parquet": _parquet, "references": _bib, "calendar": _calendar, "cards": _cards,
           "code": _code, "settings": _settings, "notebook": _notebook, "markup": _markdown, "text": _plain, "latex": _latex, "web": _web, "ebook": _epub, "mail": _mail,
           "word": _word, "slides": _slides, "oldsheet": _office_table, "opensheet": _office_table, "picture": _picture, "vector": _vector, "postscript": _vector, "archive": _archive, "apple": _apple, "media": _media, "empty": _empty}
