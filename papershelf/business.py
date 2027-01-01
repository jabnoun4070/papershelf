"""The shop of the reader: its orders, its clients, its goods and its numbers, read from the order books that are already kept in Excel.

The books are only read; nothing is ever written into them. What is read stands in one file of its own on this computer, business.db. It is not in the search, not among the people, no mind and no service is asked, and it goes into the backup only when the reader says so.

A client is known by the phone number. The same name with a new number or a new address is still the same client: the newest is the one that holds, and the one before is kept with its days.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sqlite3
import statistics
import threading
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from . import market, towns, vault
from .contacts import _flat

FILE, STATE, READ, SENSE = "business.db", "business.json", 1, 2      # SENSE goes up when the same books are understood better: then everything is put together again
LOCK = threading.RLock()
ENDS = (".xlsx", ".xlsm", ".csv")
# what a column holds, by the words at its head. The first one that fits is taken; written as _flat() leaves them
HEADS = {"tel": r"t[ei]l\w*|phones?|gsm|mobile|portable|numero(?: de)? tel\w*|(?:ال)?هاتف|رقم الهاتف", "name": r"(?:nom (?:du |de la |de )?)?clien\w*|nom(?: et prenom| prenom|s)?|prenom(?: et)? nom|name|customer(?: name)?|destinataire|(?:ال)?(?:حريف|زبون|عميل|اسم)", "gov": r"gouvernorats?|region|wilaya|state/province|(?:ال)?ولايه",
         "street": r"adresses?|address(?:es)?|ville|city|lieu|(?:ال)?عنوان", "state": r"etats?|statuts?|status|state|situation|(?:ال)?حاله", "paid": r"decharges?|paiements?|payements?|payment|paye(?:e|s)?|paid|(?:ال)?خلاص", "cod": r"cod(?: value)?|total(?: a payer| ttc)?|a encaisser|net a payer|(?:ال)?(?:مجموع|جمله)",
         "price": r"valeurs?|prix(?: unitaire| de vente)?|prices?|montants?|amount|(?:ال)?(?:سعر|ثمن)", "what": r"commandes?|produits?|articles?|designations?|products?|items?|orders?|descriptions?|marchandises?|(?:ال)?(?:طلبيه|منتوج|منتج|بضاعه)",
         "ref": r"ref(?:erence)?s?(?: (?:du )?colis)?|n° colis|code (?:a barre|colis)|tracking(?: number)?|bordereau", "courier": r"livreurs?|transporteurs?|societe de livraison|courier|carrier", "alias": r"remarques?|facebook|page|compte|profil", "note": r"commentaires?|notes?|observations?|comments?|(?:ال)?ملاحظات?", "day": r"dates?(?: de)?(?: commande| livraison)?|jours?|days?|(?:ال)?تاريخ"}
_HEAD = {k: re.compile(rf"^(?:{r})\d?$") for k, r in HEADS.items()}
# id: (its name, the words that say it). open is what has no word yet
STATES = {"open": ("New", r""), "ok": ("Confirmed", r"confirm\w*|مؤكد\w*|موكد\w*"), "sent": ("Sent", r"envoy\w*|env|expedi\w*|sent|shipped|en cour?s?(?: de livraison)?|in transit|ارسل\w*"), "done": ("Delivered", r"livre\w*|delivered|recu\w*|termine\w*|تم التسليم|سلم\w*"),
          "back": ("Returned", r"ret(?:our\w*)?|returned|refuse\w*|رجع\w*|مرجع\w*"), "swap": ("Exchange", r"echange\w*|exchange"), "off": ("Cancelled", r"annul\w*|cancel\w*|الغ\w*"), "lack": ("Not in stock", r"non dispo\w*|rupture|indispo\w*|out of stock|غير متوفر\w*"), "held": ("Reserved", r"res[ae]r\w*|reserved|حجز\w*"), "later": ("Put off", r"report\w*|postponed|later|موجل\w*")}
_STATE = {k: re.compile(rf"^(?:{r})\b") for k, (_, r) in STATES.items() if r}
FAR = {"done": 5, "back": 5, "swap": 5, "off": 4, "lack": 4, "sent": 3, "later": 2, "ok": 2, "held": 2, "open": 0}      # how far an order is: when two books hold the same one, the further one is right
SOLD = ("done", "swap")
GOVS = {"Tunis": "تونس", "Ariana": "اريانه", "Ben Arous": "بن عروس", "Manouba": "منوبه", "Nabeul": "نابل", "Zaghouan": "زغوان", "Bizerte": "بنزرت", "Béja": "باجه", "Jendouba": "جندوبه", "Le Kef": "الكاف", "Siliana": "سليانه", "Sousse": "سوسه", "Monastir": "المنستير", "Mahdia": "المهديه", "Sfax": "صفاقس", "Kairouan": "القيروان",
        "Kasserine": "القصرين", "Sidi Bouzid": "سيدي بوزيد", "Gabès": "قابس", "Médenine": "مدنين", "Tataouine": "تطاوين", "Gafsa": "قفصه", "Tozeur": "توزر", "Kébili": "قبلي"}
_GOV = [(g, re.compile(rf"\b(?:{'|'.join(dict.fromkeys([_flat(g), _flat(g).replace('le ', ''), _flat(g).replace('ou', 'o'), _flat(g).replace('ss', 's')]))})\b|(?<![\u0620-\u064a])(?:ال)?{a.removeprefix('ال')}(?![\u0620-\u064a])")) for g, a in sorted(GOVS.items(), key=lambda x: -len(x[0]))]
SMALL = {"ep", "epouse", "ben", "bel", "bent", "el", "al", "de", "la", "le", "mme", "mr", "haj", "om", "mlle", "et", "بن", "ال", "ام", "حرم"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS src(id INTEGER PRIMARY KEY, path TEXT UNIQUE, size INT, time REAL, kind TEXT, n INT, first TEXT, last TEXT, say TEXT, v INT);
CREATE TABLE IF NOT EXISTS raw(src INT, line INT, d TEXT);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, key TEXT, client INT, day TEXT, name TEXT, alias TEXT, tel TEXT, street TEXT, gov TEXT, what TEXT, price REAL, cod REAL, state TEXT, paid INT, courier TEXT, ref TEXT, note TEXT, src INT, line INT, own INT);
CREATE TABLE IF NOT EXISTS item(ord INT, code TEXT, n INT);
CREATE TABLE IF NOT EXISTS spot(street TEXT, col TEXT, gov TEXT, town TEXT, place TEXT, sure REAL, PRIMARY KEY(street, col));
CREATE TABLE IF NOT EXISTS placed(street TEXT PRIMARY KEY, gov TEXT, town TEXT);
CREATE TABLE IF NOT EXISTS tie(a INT, b INT, why TEXT, what TEXT);
CREATE TABLE IF NOT EXISTS client(id INTEGER PRIMARY KEY, name TEXT, also TEXT, tel TEXT, street TEXT, gov TEXT, n INT, sold INT, back INT, off INT, sum REAL, first TEXT, last TEXT, flat TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS known(tel TEXT PRIMARY KEY, client INT);
CREATE TABLE IF NOT EXISTS own(client INT PRIMARY KEY, d TEXT);
CREATE TABLE IF NOT EXISTS same(a INT, b INT, yes INT, PRIMARY KEY(a, b));
CREATE TABLE IF NOT EXISTS hand(id INTEGER PRIMARY KEY, d TEXT);
CREATE TABLE IF NOT EXISTS mark(key TEXT PRIMARY KEY, state TEXT, paid INT, at INT);
CREATE TABLE IF NOT EXISTS good(code TEXT PRIMARY KEY, name TEXT, price REAL, pic TEXT, gone INT);
CREATE INDEX IF NOT EXISTS o_client ON orders(client); CREATE INDEX IF NOT EXISTS o_day ON orders(day); CREATE INDEX IF NOT EXISTS i_code ON item(code); CREATE INDEX IF NOT EXISTS i_ord ON item(ord); CREATE INDEX IF NOT EXISTS r_src ON raw(src); CREATE INDEX IF NOT EXISTS t_a ON tie(a); CREATE INDEX IF NOT EXISTS t_b ON tie(b);
"""
MORE = {"orders": ("town TEXT DEFAULT ''", "place TEXT DEFAULT ''", "sure REAL DEFAULT 0", "via TEXT DEFAULT ''"), "item": ("fam TEXT DEFAULT ''",), "client": ("town TEXT DEFAULT ''", "place TEXT DEFAULT ''", "via TEXT DEFAULT ''", "kind TEXT DEFAULT ''")}


# ---------- the file ----------
class Book:
    def __init__(self, out):
        self.db = sqlite3.connect(Path(out) / FILE, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")      # the pages can be read while the books are put together
        self.db.executescript(SCHEMA)
        if "town" not in {r[1] for r in self.db.execute("PRAGMA table_info(orders)")}:      # a file of an earlier version: the new columns stay empty until the books are put together again
            for t, l in MORE.items():
                for c in l:
                    self.db.execute(f"ALTER TABLE {t} ADD COLUMN {c}")

    def __enter__(self):
        return self.db

    def __exit__(self, kind, *_):
        self.db.commit() if kind is None else self.db.rollback()
        self.db.close()


def state(out) -> dict:
    d = vault.shaped(vault.load(Path(out) / STATE, {}), folders=list)
    return {"on": bool(d.get("on")), "name": str(d.get("name") or "")[:60], "folders": [str(f) for f in d.get("folders") or []][:8], "backup": bool(d.get("backup")), "inside": [str(f) for f in d.get("inside") or []][:8], "fee": d.get("fee") if isinstance(d.get("fee"), (int, float)) else 0}


def _keep(out, d: dict) -> None:
    vault.save(Path(out) / STATE, d)


def _under(p, top) -> bool:
    a, b = os.path.normcase(os.path.abspath(p)), os.path.normcase(os.path.abspath(top))
    return a.startswith(b.rstrip("\\/") + os.sep)


def apart(out, tops: list) -> list[str]:
    """The folders of the shop that lie inside a folder of the library: the library does not read them. One that was moved in there is followed."""
    conf = state(out)
    if not conf["on"]:
        return []
    moved = False
    for n, f in enumerate(conf["folders"]):
        if not os.path.isdir(f):
            new = next((x for t in tops if os.path.isdir(x := os.path.join(str(t), re.split(r"[\\/]", f.rstrip("\\/"))[-1])) and x not in conf["folders"]), "")
            if new:
                conf["folders"][n], moved = new, True
    if moved:
        _keep(out, conf)
        _LOOKED.pop(str(out), None)
    return [f for f in conf["folders"] if f not in conf["inside"] and any(_under(f, t) for t in tops)]


def likely(out, tops: list, most=5.0) -> list[dict]:
    """Folders near the library that hold order books, so that nobody has to look for them."""
    end, home, got = time.time() + most, Path.home(), []
    roots = list(dict.fromkeys([*(str(Path(t).parent) for t in tops), *(str(home / n) for n in ("Downloads", "Documents", "Desktop"))]))
    skip = {os.path.normcase(os.path.abspath(x)) for x in [out, *tops]}
    for root in roots:
        try:
            l = sorted((e.path for e in os.scandir(root) if e.is_dir(follow_symlinks=False) and not e.name.startswith((".", "$"))), key=lambda p: -os.path.getmtime(p))
        except OSError:
            continue
        for top in l[:60]:
            if os.path.normcase(os.path.abspath(top)) in skip or any(g["path"] == top for g in got):
                continue
            files, seen = [], 0
            for d, dirs, names in os.walk(top):
                dirs[:] = [x for x in dirs if not x.startswith((".", "$")) and x not in ("node_modules", "site-packages")][:40] if d.count(os.sep) - top.count(os.sep) < 3 else []
                seen += len(names)
                files += [Path(d) / n for n in names if n.lower().endswith((".xlsx", ".csv")) and not n.startswith((".", "~$"))]
                if seen > 5000 or time.time() > end:
                    break
            n = 0
            for f in sorted(files, key=lambda f: -f.stat().st_mtime)[:6]:
                if time.time() > end or n > 4:
                    break
                try:
                    n = max(n, sum(len(table(s)) for s in sheets(f)) if f.stat().st_size < 4e6 else 0)
                except Exception:
                    continue
            if n > 4:
                got.append({"path": top, "files": len(files)})
            if time.time() > end:
                return got[:4]
    return got[:4]


# ---------- single things ----------
def phones(v) -> list[str]:
    """The numbers of one cell, digits alone, without the code of the country when it is the one of here."""
    if isinstance(v, float) and v == int(v):
        v = int(v)
    out = []
    for part in re.split(r"[\n;|]+|\s+/\s*|/\s*(?=\d{2})", str(v if v is not None else "")):
        d = re.sub(r"\D", "", part)
        d = re.sub(r"^(?:00)?216(?=\d{8}$)", "", d)
        for x in ([d[:8], d[8:]] if len(d) == 16 else [d]):
            if 8 <= len(x) <= 13 and x not in out and len(set(x)) > 1:
                out.append(x)
    return out[:4]


def shown(t: str) -> str:
    return f"{t[:2]} {t[2:5]} {t[5:]}" if len(t) == 8 else t


def number(v) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if abs(v) < 1e7 else None
    m = re.search(r"-?\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?", str(v))
    return float(re.sub(r"[ \u00a0\u202f]", "", m[0]).replace(",", ".")) if m else None


def day_of(v) -> str:
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d") if 2000 <= v.year <= 2100 else ""
    m = re.fullmatch(r"\s*(?:(\d{4})[-/.](\d\d?)[-/.](\d\d?)|(\d\d?)[-/.](\d\d?)[-/.](\d{4}|\d\d))(?:[ T].*)?", str(v or ""))
    if not m:
        return ""
    y, mo, d = (m[1], m[2], m[3]) if m[1] else (m[6] if len(m[6]) == 4 else "20" + m[6], m[5], m[4])
    try:
        return date(int(y), int(mo), int(d)).isoformat()
    except ValueError:
        return ""


def state_of(v, paid="") -> str:
    f, p = _flat(str(v or "")).strip(" .!*"), _flat(str(paid or "")).strip()
    s = next((k for k, r in _STATE.items() if r.match(f)), "open")
    if _STATE["back"].match(p):
        return "back"
    return "done" if s in ("sent", "open") and re.match(r"^(?:paye|paid|خالص|مدفوع)", p) else s


def goods(t) -> list[tuple[str, int]]:
    """What was ordered: [(code, how many)]. “2 x moss-01” is two; “3ps case” is one case of three pieces."""
    out: dict = {}
    for x in re.split(r"[\n;+]+|,(?!\d)", str(t if t is not None else "").lower()):
        x, n = " ".join(x.split()).strip(" .-_*"), 1
        if m := re.match(r"^(\d{1,2})\s*[x*×]\s*(?=[^\d\s])(.+)$|^(.+?)\s*[(\s][x*×]\s*(\d{1,2})\)?$", x):
            n, x = int(m[1] or m[4]), (m[2] or m[3]).strip()
        x = re.sub(r"\s*-\s*", "-", x)
        if x and re.search(r"\w", x):
            out[x[:80]] = out.get(x[:80], 0) + max(1, min(n, 99))
    return list(out.items())[:30]


def gov_of(*texts) -> str:
    for t in texts:
        f = _flat(str(t or ""))
        for g, r in _GOV if f else ():
            if r.search(f):
                return g
    return ""


def name_key(n: str) -> tuple:
    w = [x for x in re.findall(r"[^\W\d_]{2,}", _flat(n)) if x not in SMALL]
    return tuple(sorted(set(w)))


def _places(*t) -> set:
    return {w for x in t for w in re.findall(r"[^\W\d_]{4,}", _flat(str(x or ""))) if w not in ("route", "avenue", "cite", "pres", "devant", "ecole", "rond", "point", "maison", "centre", "ville", "tunisie", "derriere", "cote")}


# ---------- reading the books ----------
def _columns(rows: list) -> tuple[int, dict]:
    """Where the head of the table stands and what each column holds. A number without a head is found by what lies under it."""
    best = (0, -1, {})
    for n, r in enumerate(rows[:15]):
        got: dict = {}
        for c, v in enumerate(r):
            f = _flat(str(v or "")).strip(" :.*")
            k = next((k for k, x in _HEAD.items() if f and x.match(f) and k not in got), None)
            if k:
                got[k] = c
        if len(got) > best[0]:
            best = (len(got), n, got)
    n, at = best[1], best[2]
    if len(at) < 3:
        return -1, {}
    under = rows[n + 1:n + 400]
    if "tel" not in at or not any(phones(r[at["tel"]]) for r in under if len(r) > at["tel"]):
        share = [(sum(bool(phones(r[c])) for r in under if len(r) > c), c) for c in range(max(map(len, rows[:50]))) if c not in at.values() or c == at.get("tel")]
        top = max(share, default=(0, 0))
        at.pop("tel", None)
        if top[0] > .3 * len(under):
            at["tel"] = top[1]
    if "day" not in at:                          # a day that stands once, before the first order of that day
        days = Counter(c for r in rows[n + 1:] for c, v in enumerate(r) if c not in at.values() and isinstance(v, (datetime, date)))
        if days:
            at["day"] = days.most_common(1)[0][0]
    if "tel" not in at:                          # a copy of a book in which the numbers were lost: only when everything else says that it is one
        return (n, at) if {"name", "what", "street"} <= at.keys() and at.keys() & {"cod", "price"} and "state" in at else (-1, {})
    return (n, at) if "what" in at or "cod" in at or "price" in at else (-1, {})


def _mended(days: list[str]) -> list[str]:
    """Days in a book go forward. One with a wrong year or month, between two that fit each other, is put right; one that fits nowhere takes the day before it."""
    out = list(days)
    at = [n for n, d in enumerate(days) if d]
    good = [days[n] for n in at]
    ok = [sum((a <= b) if i < j else (a >= b) for j, b in enumerate(good) if abs(i - j) < 9) >= .5 * max(1, len([1 for j in range(len(good)) if abs(i - j) < 9])) for i, a in enumerate(good)]
    for i, n in enumerate(at):
        before = next((out[at[k]] for k in range(i - 1, -1, -1) if ok[k]), "")
        after = next((good[k] for k in range(i + 1, len(at)) if ok[k]), "")
        d = good[i]
        if ok[i] and (not before or not after or before > after or before <= d <= after):
            continue
        tries = [f"{y}{d[4:]}" for y in dict.fromkeys([before[:4], after[:4]]) if y] + [f"{d[:4]}-{d[8:]}-{d[5:7]}"]
        fit = [t for t in tries if day_of(t) and (not before or t >= before) and (not after or t <= after)]
        out[n] = fit[0] if fit else before or d
        ok[i] = True
    now = ""
    for n, d in enumerate(out):
        now = d or now
        out[n] = now
    return out


def table(rows: list) -> list[dict]:
    """The orders of one sheet, or nothing when it is no order book."""
    rows = [list(r) for r in rows]
    head, at = _columns(rows)
    if head < 0:
        return []
    got, days = [], []
    cell = lambda r, k: r[at[k]] if k in at and at[k] < len(r) else None
    text = lambda v: "" if v is None else str(int(v)) if isinstance(v, float) and v == int(v) else str(v).strip()
    for n, r in enumerate(rows[head + 1:], head + 2):
        tel, what, name = phones(cell(r, "tel")), text(cell(r, "what")), " ".join(text(cell(r, "name")).split())
        day = day_of(cell(r, "day"))
        if not tel and not name or not (what or number(cell(r, "cod")) or number(cell(r, "price"))):
            days.append(day)
            got.append(None)
            continue
        alias = " ".join(text(cell(r, "alias")).split())
        d = {"line": n, "name": name[:80], "tel": tel, "street": " ".join(text(cell(r, "street")).split())[:200], "gov": text(cell(r, "gov"))[:40], "what": what[:400], "price": number(cell(r, "price")), "cod": number(cell(r, "cod")), "state": state_of(cell(r, "state"), cell(r, "paid")),
             "paid": int(bool(re.match(r"^(?:paye|paid|خالص|مدفوع)", _flat(text(cell(r, "paid")))))), "courier": text(cell(r, "courier"))[:40], "ref": text(cell(r, "ref"))[:40], "note": text(cell(r, "note"))[:200], "alias": alias[:80] if re.search(r"[^\W\d_]{2}", alias) else ""}
        days.append(day)
        got.append({k: v for k, v in d.items() if v not in ("", None, [], 0)} | {"line": n, "state": d["state"]})
    for d, x in zip(_mended(days), got):
        if x and d:
            x["day"] = d
    return [x for x in got if x]


def sheets(path: Path):
    if path.suffix.lower() == ".csv":
        from .sniff import read_text
        t = read_text(path, 20_000_000)
        try:
            kind = csv.Sniffer().sniff(t[:5000], ";,\t|")
        except csv.Error:
            kind = csv.excel
        yield list(csv.reader(t.splitlines(), kind))
        return
    import warnings

    import openpyxl
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        w = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            for s in w.worksheets:
                yield [r[:40] for r in s.iter_rows(values_only=True, max_row=200_000)]
        finally:
            w.close()


SLIP = re.compile(r"bon de livraison|delivery note|bordereau|وصل تسليم", re.I)


def slips(path: Path) -> list[dict]:
    """Delivery receipts: one order on each page, with the name of the client, the number, the address, the goods and the price."""
    import pypdfium2 as pdfium

    from .people import _printed
    out = []
    with pdfium.PdfDocument(str(path)) as pdf:
        for n in range(min(len(pdf), 80)):
            r = slip(_printed(pdf[n]))
            if r:
                out.append({**r, "line": n + 1})
            elif n == 0:
                return []
    return out


def slip(rows: list) -> dict | None:
    rows = sorted(rows, key=lambda r: (round(r[1]), r[0]))
    flat = [_flat(r[4]).strip(" :") for r in rows]
    if not any(SLIP.search(f) for f in flat):
        return None

    def under(words, most=5):
        """The lines below a head, in its column."""
        k = next((k for k, f in enumerate(flat) if re.fullmatch(words, f)), None)
        if k is None:
            return None, []
        h, high = rows[k], max(6, rows[k][3] - rows[k][1])
        l, y = [], h[3]
        for r in rows[k + 1:]:
            if r[1] < h[3] - .3 * high or not (abs(r[0] - h[0]) < 3 * high or r[0] <= (h[0] + h[2]) / 2 <= r[2]):
                continue
            if r[1] - y > 6 * high or len(l) >= most:
                break
            l.append(r[4].strip())
            y = r[3]
        return h, l
    head, who = under(r"client|destinataire|receiver|consignee|(?:ال)?حريف")
    if not head:
        return None
    text = "\n".join(r[4] for r in rows)
    tel = next((phones(re.sub(r"[^\d+ .]", "", t)) for t in who if phones(re.sub(r"[^\d+ .]", "", t)) and len(re.sub(r"\D", "", t)) < 13), [])
    lines = [t for t in who if not re.search(r"\d{8}", re.sub(r"[ .]", "", t)) and not re.match(r"(?i)montant|tva|total|m\.?f|t[eé]l", t) and not t.endswith(":")]
    _, more = under(r"information additionnelle|additional information", 2)
    _, what = under(r"produit|description du produit|product", 2)
    price = re.search(r"total (?:en )?ttc\s*:?\s*([\d.,]+)", text, re.I) or re.search(r"prix\s*:?\s*([\d.,]+)", text, re.I) or next((re.search(r"([\d.,]+)\s*dt", rows[k + 1][4], re.I) for k, f in enumerate(flat[:-1]) if re.match(r"total (?:en )?ttc$", f)), None)
    day = re.search(r"\d\d/\d\d/\d{4}", text)
    ref = re.search(r"n[°o]\s*:?\s*(?:\d\d/\d\d/\d{4}\s*)?(\d[\w.-]{4,20})", text, re.I)
    addr = lines[1:3]
    if not addr:                                 # the address stands above, on the side of the client
        addr = [r[4].strip() for r, f in zip(rows, flat) if r[3] < head[1] and head[1] - r[3] < 130 and r[0] > head[0] - 40 and _letters(r[4]) > 3 and not SLIP.search(f) and f != "nid" and not f.startswith("centrale")][:3]
    second = [t for x in more for t in phones(re.sub(r"[^\d+ ]", "", x))]
    name = lines[0] if lines else ""
    goods_ = next((t for t in what if not re.match(r"(?i)prix|ch[eè]que", t)), "")
    if not (name or tel):
        return None
    first = [t for t in tel if t not in second]
    # a number that stands on many slips is the one of the sender: then the one written by hand below is the client's
    return {k: v for k, v in {"name": name[:80], "tel": list(dict.fromkeys([*second, *first])) if second else first, "street": ", ".join(addr)[:200], "what": goods_[:200], "cod": number(price[1]) if price else None, "state": "sent", "day": day_of(day[0]) if day else "", "ref": ref[1] if ref else "", "line": 1}.items() if v not in ("", None, [])}


def _letters(t: str) -> int:
    return len(re.findall(r"[^\W\d_]", t))


def books(folders: list[str]) -> list[Path]:
    got = []
    for top in folders:
        for d, dirs, names in os.walk(top):
            dirs[:] = [x for x in dirs if not x.startswith((".", "$"))]
            got += [Path(d) / n for n in sorted(names) if not n.startswith((".", "~$")) and n.lower().endswith((*ENDS, ".pdf"))]
    return got[:20_000]


def read(out, step=lambda *a: None, again=False) -> str:
    """Every book that is new or was changed. The others are not opened."""
    with LOCK, Book(out) as db:
        conf = state(out)
        old = {r["path"]: r for r in db.execute("SELECT * FROM src")}
        l = books(conf["folders"])
        reach = [f for f in conf["folders"] if Path(f).is_dir()]
        new = 0
        for n, f in enumerate(l):
            step(n, len(l), "books")
            try:
                st = f.stat()
            except OSError:
                continue
            o = old.pop(str(f), None)
            if o and not again and o["size"] == st.st_size and abs(o["time"] - st.st_mtime) < 1 and o["v"] == READ:
                continue
            say, rows, kind = "", [], "slip" if f.suffix.lower() == ".pdf" else "book"
            try:
                if kind == "slip":
                    rows = slips(f) if st.st_size < 30e6 else []
                else:
                    for s in sheets(f) if st.st_size else ():
                        part = table(s)
                        rows += [{**r, "line": r["line"] + 1_000_000 * k} for k, r in ((bool(rows), r) for r in part)]
            except Exception as e:                  # one odd book does not stop the others
                say = f"It could not be read ({type(e).__name__})."
            if o:
                db.execute("DELETE FROM raw WHERE src=?", (o["id"],))
                db.execute("DELETE FROM src WHERE id=?", (o["id"],))
            days = sorted(r["day"] for r in rows if r.get("day"))
            i = db.execute("INSERT INTO src(path,size,time,kind,n,first,last,say,v) VALUES(?,?,?,?,?,?,?,?,?)", (str(f), st.st_size, st.st_mtime, kind, len(rows), days[0] if days else "", days[-1] if days else "", say, READ)).lastrowid
            db.executemany("INSERT INTO raw VALUES(?,?,?)", [(i, r["line"], json.dumps(r, ensure_ascii=False)) for r in rows])
            new += 1
        for p, o in old.items():                    # taken away from a folder that is there; a disk that is out takes nothing with it
            if any(Path(p).is_relative_to(f) for f in reach) or not any(Path(p).is_relative_to(f) for f in conf["folders"]):
                db.execute("DELETE FROM raw WHERE src=?", (o["id"],))
                db.execute("DELETE FROM src WHERE id=?", (o["id"],))
                new += 1
        if new or again or db.execute("PRAGMA user_version").fetchone()[0] < SENSE:
            step(0, 0, "clients")
            settle(db)
        c = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    return f"{c} orders are here."


# ---------- orders and clients ----------
def _key(r: dict) -> str:
    return hashlib.sha1("|".join([(r.get("tel") or [_flat(r.get("name", ""))])[0], r.get("day", ""), ",".join(sorted(f"{c}*{n}" for c, n in goods(r.get("what")))), str(r.get("cod") or r.get("price") or "")]).encode()).hexdigest()[:20]


def settle(db) -> None:
    """The orders of all books without the copies, and the clients behind them. What the reader said stands above what was read."""
    many: dict = {}                              # the same order in several books: once. Twice in one book: twice
    kinds = {r["id"]: r["kind"] for r in db.execute("SELECT id, kind FROM src")}
    for src, d in db.execute("SELECT src, d FROM raw ORDER BY src, line"):
        r = json.loads(d)
        if kinds.get(src) == "slip" and r.get("ref"):      # one parcel, however often its slip was printed
            many.setdefault("ref:" + r["ref"], {})[src] = [r]
        else:
            many.setdefault(_key(r), {}).setdefault(src, []).append(r)
    slips_: dict = defaultdict(set)               # a number that stands on the slips of several people was only put there because one had to be
    for by in many.values():
        for src, l in by.items():
            for r in l if kinds.get(src) == "slip" else ():
                for t in r.get("tel", []):
                    slips_[t].add(name_key(r.get("name", "")))
    rows = []
    loose: dict = defaultdict(list)               # the orders of a number, so that a slip finds the one it belongs to
    for k, by in many.items():
        n = max(map(len, by.values()))
        for i in range(n):
            l = [(FAR[v[i]["state"]], src, v[i]) for src, v in by.items() if len(v) > i]
            _, src, r = max(l, key=lambda x: (x[0], x[1]))
            for _, _, q in l:                       # what one book lacks, such as the parcel, stands perhaps in the other
                r = {**{a: b for a, b in q.items() if b}, **r}
            if kinds.get(src) == "slip":
                r["tel"] = [t for t in r.get("tel", []) if len(slips_[t]) < 2]
            rows.append({**r, "key": f"{k}-{i}" if i else k, "src": src})
    whole: dict = defaultdict(list)
    for r in rows:
        if kinds.get(r["src"]) != "slip":
            for t in r.get("tel", []):
                loose[t].append(r)
            if r.get("tel"):
                whole[name_key(r.get("name", "")), tuple(sorted(goods(r.get("what"))))].append(r)
    copies = set()
    for n, r in enumerate(rows):                  # the same order in a copy without numbers
        if not r.get("tel") and kinds.get(r["src"]) == "book" and name_key(r.get("name", "")):
            q = next((q for q in whole.get((name_key(r["name"]), tuple(sorted(goods(r.get("what"))))), []) if not r.get("day") or not q.get("day") or abs((date.fromisoformat(q["day"]) - date.fromisoformat(r["day"])).days) < 8), None)
            if q:
                copies.add(n)
                if FAR[r["state"]] > FAR[q["state"]]:
                    q["state"], q["paid"] = r["state"], r.get("paid", 0)
    rows = [r for n, r in enumerate(rows) if n not in copies]
    left = []
    for r in rows:
        if kinds.get(r["src"]) == "slip" and r.get("day"):
            near = next((q for t in r.get("tel", []) for q in loose.get(t, []) if q.get("day") and abs((date.fromisoformat(q["day"]) - date.fromisoformat(r["day"])).days) < 15 and (not r.get("cod") or not q.get("cod") or abs(r["cod"] - q["cod"]) < 12)), None)
            if near:
                near.setdefault("ref", r.get("ref", ""))
                near.setdefault("street", r.get("street", ""))
                continue
        left.append(r)
    rows = left
    for i, d in db.execute("SELECT id, d FROM hand").fetchall():
        rows.append({**json.loads(d), "key": f"hand-{i}", "src": 0, "line": i, "own": 1})
    marks = {r["key"]: r for r in db.execute("SELECT * FROM mark")}
    for r in rows:
        if m := marks.get(r["key"]):
            r["state"], r["paid"] = m["state"] or r["state"], m["paid"] if m["paid"] is not None else r.get("paid", 0)
    _place(db, rows)
    of = _clients(db, rows)
    _lend(rows, of)
    shelf = market.Shelf(Counter(c for r in rows for c, _ in goods(r.get("what"))))
    for t in ("orders", "item", "tie"):
        db.execute(f"DELETE FROM {t}")
    db.executemany("INSERT INTO tie VALUES(?,?,?,?)", market.links(rows, of))
    for n, r in enumerate(rows, 1):
        db.execute(f"INSERT INTO orders({ROW}) VALUES({','.join('?' * 24)})", (n, r["key"], of[n - 1], r.get("day", ""), r.get("name", ""), r.get("alias", ""), json.dumps(r.get("tel", [])), r.get("street", ""), r["at"]["gov"], r.get("what", ""), r.get("price"), r.get("cod"), r["state"], int(bool(r.get("paid"))), r.get("courier", ""), r.get("ref", ""), r.get("note", ""), r["src"], r.get("line", 0), r.get("own", 0), r["at"]["town"], r["at"]["place"], r["at"]["sure"], market.via(r.get("alias", ""))[0]))
        db.executemany("INSERT INTO item(ord, code, n, fam) VALUES(?,?,?,?)", _wares(shelf, n, r.get("what")))
    for code, name, price, pic, gone in db.execute("SELECT * FROM good").fetchall():      # what was written about a product goes with its one spelling
        if (one := shelf.of(code)[0]) != code:
            db.execute("INSERT OR IGNORE INTO good VALUES(?,?,?,?,?)", (one, name, price, pic, gone))
    cards(db)
    db.execute(f"PRAGMA user_version={SENSE}")


ROW = "id,key,client,day,name,alias,tel,street,gov,what,price,cod,state,paid,courier,ref,note,src,line,own,town,place,sure,via"


def _wares(shelf, n: int, what) -> list[tuple]:
    got: dict = {}
    for c, k in goods(what):
        name, fam = shelf.of(c)
        got[name, fam] = got.get((name, fam), 0) + k
    return [(n, c, k, f) for (c, f), k in got.items()]


def _place(db, rows: list) -> None:
    """The governorate, the town and the quarter of every order. An address is understood once and kept; what no list knows is learnt from the sure ones."""
    have = {(r["street"], r["col"]): dict(r) for r in db.execute("SELECT * FROM spot")} if db.execute("PRAGMA user_version").fetchone()[0] >= SENSE else {}
    said = {r["street"]: r for r in db.execute("SELECT * FROM placed")}
    if not have:
        db.execute("DELETE FROM spot")
    new = {}
    for r in rows:
        k = (r.get("street", ""), r.get("gov", ""))
        if k not in have:
            have[k] = new[k] = market.where(*k, gov_of)
        r["at"] = {x: have[k][x] for x in ("gov", "town", "place", "sure")}
    db.executemany("INSERT OR REPLACE INTO spot VALUES(?,?,?,?,?,?)", [(*k, f["gov"], f["town"], f["place"], f["sure"]) for k, f in new.items()])
    learnt, seen = towns.Learnt(), set()
    for (street, _), f in have.items():
        if f["sure"] >= .85 and street not in seen:
            seen.add(street)
            learnt.see(street, f["gov"], f["town"])
    cache = {}
    for r in rows:
        t = r.get("street", "")
        if x := said.get(t) if t else None:       # the reader has said it
            r["at"] = {"gov": x["gov"], "town": x["town"], "place": "", "sure": 1.0}
        elif r["at"]["sure"] < .5:
            if t not in cache:
                cache[t] = learnt.guess(t)
            g, w, sure = cache[t]
            r["at"] = {"gov": g, "town": w, "place": "", "sure": .5} if g and sure > .85 else {"gov": "", "town": "", "place": "", "sure": 0.0}


def _lend(rows: list, of: list) -> None:
    """An order without a place takes the one of the same client, when all the others went to one governorate."""
    by: dict = defaultdict(list)
    for r, c in zip(rows, of):
        if r["at"]["gov"]:
            by[c].append(r["at"])
    for r, c in zip(rows, of):
        if not r["at"]["gov"] and len({x["gov"] for x in by.get(c, ())}) == 1:
            r["at"] = {**by[c][-1], "place": "", "sure": .5}
        elif r["at"]["gov"] and not r["at"]["town"]:
            t = {x["town"] for x in by[c] if x["gov"] == r["at"]["gov"]} - {""}
            if len(t) == 1 and r["at"]["sure"] < .7:
                r["at"] = {**r["at"], "town": t.pop()}


def _ident(r: dict) -> list[str]:
    """The numbers, or the whole name with its place when no number was written."""
    k = name_key(r.get("name", ""))
    return r.get("tel") or ([f"n:{'-'.join(k)}:{gov_of(r.get('gov'), r.get('street'))}"] if k else [])


def _clients(db, rows: list) -> list[int]:
    """Which client each order belongs to."""
    up = list(range(len(rows)))

    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    join = lambda a, b: up.__setitem__(root(a), root(b))
    first: dict = {}
    share = Counter(t for r in rows for t in {*r.get("tel", [])})
    names = defaultdict(set)
    for r in rows:
        for t in r.get("tel", []):
            names[t].add(name_key(r.get("name", "")))
    common = {t for t, n in share.items() if n > 40 and len(names[t]) > 20}      # a number with many names is no client, it is the one of a shop or a courier
    for i, r in enumerate(rows):
        for t in _ident(r):
            if t not in common:
                join(i, first.setdefault(t, i))
    known = {t: c for t, c in db.execute("SELECT tel, client FROM known")}
    apart = {tuple(sorted((a, b))) for a, b in db.execute("SELECT a, b FROM same WHERE yes=0")}
    id_of = lambda i: next((known[t] for t in _ident(rows[i]) if t in known), 0)
    for (d,) in db.execute("SELECT d FROM own"):  # the numbers that the reader wrote on one card
        l = [first[t] for t in json.loads(d).get("tel", []) if t in first]
        for i in l[1:]:
            join(l[0], i)
    # a whole name that comes back with another number: the same client when the number is only a slip, or the profile or the street is the same too. What is less sure is asked
    heads: dict = defaultdict(set)
    group: dict = defaultdict(list)
    for i in range(len(rows)):
        group[root(i)].append(i)
    for g, l in group.items():
        for i in l:
            k = name_key(rows[i].get("name", ""))
            if len(k) > 1 and sum(map(len, k)) > 7:
                heads[k].add(g)
    for k, gs in heads.items():
        gs = sorted(gs)
        if not 1 < len(gs) <= 12:
            continue
        tels = {g: {t for i in group[g] for t in rows[i].get("tel", [])} for g in gs}
        town = {g: {rows[i]["at"]["town"] for i in group[g]} - {""} for g in gs}
        street = {g: {towns.key(w) for w in _places(*(rows[i].get("street") for i in group[g]))} - {towns.key(w) for i in group[g] for x in ("gov", "town", "place") for w in towns.words(rows[i]["at"][x])} for g in gs}
        gov = {g: {rows[i]["at"]["gov"] for i in group[g]} - {""} for g in gs}
        face = {g: {x for i in group[g] if (p := market.via(rows[i].get("alias", ""))[1]) and len(x := name_key(p)) > 1 and market.heard(p) != market.heard(rows[i]["name"])} for g in gs}      # a profile that is called like the client says nothing new
        for n, a in enumerate(gs):
            for b in gs[n + 1:]:
                if tuple(sorted((id_of(group[a][0]), id_of(group[b][0])))) in apart:
                    continue
                near = town[a] & town[b] or gov[a] & gov[b] and not (town[a] and town[b]) or not gov[a] or not gov[b]
                if near and (any(_slip(x, y) for x in tels[a] for y in tels[b]) or face[a] & face[b]) or town[a] & town[b] and (street[a] & street[b] or sum(bool(gov[x] & gov[a]) for x in gs) == 2 and sum(map(len, k)) > 9):
                    join(a, b)
    of_id, told = {}, {x for r in db.execute("SELECT a, b FROM same WHERE yes=1") for x in r}
    for i in range(len(rows)):
        if c := id_of(i):
            j = of_id.setdefault(c, i)
            if c in told:                         # one card because the reader said so: all its numbers stay together
                join(j, i)
    for a, b in db.execute("SELECT a, b FROM same WHERE yes=1").fetchall():
        if a in of_id and b in of_id:
            join(of_id[a], of_id[b])
    ids, top, got = {}, max(known.values(), default=0), [0] * len(rows)
    want: dict = defaultdict(set)
    size = Counter(root(i) for i in range(len(rows)))
    for i in range(len(rows)):                    # who was known keeps the number of the card, also when the books are read again
        if c := id_of(i):
            want[c].add(root(i))
    mine = {c for (c,) in db.execute("SELECT client FROM own")}
    for c, gs in sorted(want.items(), key=lambda x: (x[0] not in mine, x[0])):            # one card for one client: when two were kept on one, the greater part keeps it
        g = max((g for g in gs if g not in ids), key=lambda g: size[g], default=None)
        if g is not None:
            ids[g] = c
    for i in range(len(rows)):
        g = root(i)
        if g not in ids:
            top += 1
            ids[g] = top
        got[i] = ids[g]
    db.executemany("INSERT OR REPLACE INTO known VALUES(?,?)", [(t, got[i]) for i, r in enumerate(rows) for t in _ident(r) if t not in common])
    return got


def _slip(a: str, b: str) -> bool:
    """Two numbers that differ in one figure, or in two that changed places."""
    if a == b or len(a) != len(b):
        return False
    d = [i for i in range(len(a)) if a[i] != b[i]]
    return len(d) == 1 or len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]]


def _lines(l: list, value, same=lambda a, b: a == b) -> list[dict]:
    """What held when, the newest first: [{v, first, last, n}]."""
    out: list = []
    for r in l:
        for v in value(r):
            if not v:
                continue
            x = next((x for x in out if same(x["v"], v)), None)
            if not x:
                out.append(x := {"v": v, "first": r["day"], "last": r["day"], "n": 0, "at": r["id"]})
            x["n"] += 1
            x["at"] = r["id"]
            if r["day"]:
                x["first"], x["last"] = min(x["first"] or r["day"], r["day"]), max(x["last"], r["day"])
                if x["last"] == r["day"] and len(v) >= len(x["v"]):
                    x["v"] = v
    return sorted(out, key=lambda x: (x["last"], x["at"]), reverse=True)


def _near(a: str, b: str) -> bool:
    x, y = _places(a), _places(b)
    return _flat(a) == _flat(b) or bool(x and y) and len(x & y) >= .6 * min(len(x), len(y))


def card(db, i: int) -> dict | None:
    """Everything about one client."""
    l = [dict(r) for r in db.execute("SELECT * FROM orders WHERE client=? ORDER BY day, id", (i,))]
    own = db.execute("SELECT d FROM own WHERE client=?", (i,)).fetchone()
    own = json.loads(own[0]) if own else {}
    if not l and not own:
        return None
    names = _lines(l, lambda r: [r["name"], r["alias"] if name_key(r["alias"]) != name_key(r["name"]) else ""], lambda a, b: name_key(a) == name_key(b) or _flat(a) == _flat(b))
    real = _lines(l, lambda r: [r["name"]], lambda a, b: name_key(a) == name_key(b) or _flat(a) == _flat(b))
    tel, street = _lines(l, lambda r: json.loads(r["tel"])), _lines(l, lambda r: [r["street"]], _near)
    # the last order says which numbers hold now; before it, the others
    now = set(json.loads(next((r["tel"] for r in reversed(l) if r["tel"] != "[]"), "[]")))
    for x in tel:
        x["old"] = x["v"] not in now
    for n, x in enumerate(street):
        x["old"] = n > 0
    for k, had in (("tel", tel), ("street", street)):      # what the reader wrote holds, until an order says something newer
        newer = {x["v"] for x in had if not x["old"] and x["last"] > own.get("at", "")}
        for v in reversed(own.get(k) or []):
            had[:] = [x for x in had if x["v"] != v]
            if not newer:
                for x in had:
                    x["old"] = x["old"] or x["v"] not in own[k]
            had.insert(0, {"v": v, "first": own.get("at", ""), "last": own.get("at", ""), "n": 0, "old": bool(newer) and v not in newer, "own": 1})
    if own.get("name"):
        real = [{"v": own["name"], "first": "", "last": "", "n": 0, "own": 1}, *[x for x in real if x["v"] != own["name"]]]
    c = Counter(r["state"] for r in l)
    sold = [r for r in l if r["state"] in SOLD]
    name = own.get("name") or market.best_name(Counter(r["name"] for r in l if r["name"]), Counter(p for r in l if (p := market.via(r["alias"])[1]))) or (real or names or [{"v": ""}])[0]["v"]
    also = list({_flat(t): t for x in names if (t := market.tidy(x["v"]) if market.via(x["v"])[1] else "") and _flat(t) != _flat(name)}.values())[:6]
    at = next((r for r in reversed(l) if r["gov"]), None) or {"gov": "", "town": "", "place": ""}
    at = next((r for r in reversed(l) if r["gov"] == at["gov"] and r["town"]), at)      # “Sousse” alone says less than the order before it, which named the town
    who: list = []                                # how many people order with this number
    for r in l if len(l) > 7 else ():
        if r["name"] and not any(market.same_name(r["name"], x) for x in who):
            who.append(r["name"])
    ways = Counter(r["via"] for r in l if r["via"])
    return {"id": i, "name": name, "also": also, "town": at["town"], "place": at["place"], "via": ways.most_common(1)[0][0] if ways else "", "kind": "shop" if len(sold) > 7 else "many" if len(who) > 3 else "", "tel": tel, "street": street, "gov": at["gov"], "n": len(l), "sold": len(sold), "back": c["back"], "off": c["off"], "sum": round(sum(r["cod"] or r["price"] or 0 for r in sold), 3),
            "first": next((r["day"] for r in l if r["day"]), ""), "last": next((r["day"] for r in reversed(l) if r["day"]), ""), "note": own.get("note", ""), "orders": l[::-1]}


def cards(db, only=None) -> None:
    """The short line of every client, for the list and the search."""
    ids = only or [r[0] for r in db.execute("SELECT DISTINCT client FROM orders UNION SELECT client FROM own")]
    db.execute("DELETE FROM client") if not only else db.executemany("DELETE FROM client WHERE id=?", [(i,) for i in only])
    for i in ids:
        if c := card(db, i):
            t = [x["v"] for x in c["tel"]]
            db.execute("INSERT INTO client(id,name,also,tel,street,gov,n,sold,back,off,sum,first,last,flat,note,town,place,via,kind) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (i, c["name"], json.dumps(c["also"], ensure_ascii=False), json.dumps([x["v"] for x in c["tel"] if not x["old"]]), next((x["v"] for x in c["street"] if not x["old"]), ""), c["gov"], c["n"], c["sold"], c["back"], c["off"], c["sum"], c["first"], c["last"],
                       " ".join([_flat(" ".join([c["name"], *c["also"], *(x["v"] for x in c["street"]), c["gov"], c["town"], c["place"], c["note"]])), *t]), c["note"], c["town"], c["place"], c["via"], c["kind"]))


# ---------- what the pages ask ----------
PAGE = 50


def _words(q: str) -> tuple[list, str]:
    """The words of a search, and the digits when it is a number."""
    d = re.sub(r"\D", "", q)
    if len(d) > 3 and not re.search(r"[^\W\d_]", q):
        return [], re.sub(r"^(?:00)?216(?=\d{4,8}$)", "", d)
    return _flat(q).split(), ""


GROUPS = {"loyal": "sold>1", "asleep": "sold>1 AND last<>'' AND last<(SELECT date(MAX(day),'-365 days') FROM orders WHERE own=0 OR own IS NULL)", "new": "first<>'' AND first>(SELECT date(MAX(day),'-90 days') FROM orders)", "risk": "(back>1 AND back>=.3*n OR back>0 AND sold=0)", "shop": "kind='shop'", "tied": "id IN (SELECT a FROM tie UNION SELECT b FROM tie)"}


def clients(db, q="", sort="last", page=0, gov="", town="", group="") -> dict:
    w, d = _words(q)
    where, a = " AND ".join(["1"] + ["flat LIKE ?"] * (len(w) + bool(d))), [f"%{x}%" for x in [*w, *([d] if d else [])]]
    if sort == "risk":
        where += " AND back>1"
    if group in GROUPS:
        where += f" AND {GROUPS[group]}"
    for k, v in (("gov", gov), ("town", town)):
        if v:
            where += f" AND {k}=?"
            a.append("" if v == "-" else v)
    by = {"last": "last DESC, id DESC", "many": "sold DESC, sum DESC", "sum": "sum DESC", "risk": "back*1.0/n DESC, back DESC", "name": "flat"}.get(sort, "last DESC")
    n = db.execute(f"SELECT COUNT(*) FROM client WHERE {where}", a).fetchone()[0]
    return {"n": n, "rows": [_client(r) for r in db.execute(f"SELECT * FROM client WHERE {where} ORDER BY {by} LIMIT {PAGE} OFFSET ?", (*a, max(0, page) * PAGE))]}


def _client(r) -> dict:
    return {**{k: r[k] for k in ("id", "name", "street", "gov", "town", "place", "via", "kind", "n", "sold", "back", "off", "sum", "first", "last", "note")}, "also": json.loads(r["also"]), "tel": json.loads(r["tel"])}


def orders(db, q="", st="", since="", until="", code="", page=0, gov="", town="", fam="", way="") -> dict:
    where, a = ["1"], []
    w, d = _words(q)
    if d:
        where.append("(o.tel LIKE ? OR o.ref LIKE ?)")
        a += [f"%{d}%"] * 2
    for x in w:
        where.append("(c.flat LIKE ? OR lower(o.what) LIKE ?)")
        a += [f"%{x}%"] * 2
    if st in STATES:
        where.append("o.state=?")
        a.append(st)
    for k, v in ((">=", since), ("<=", until)):
        if day_of(v):
            where.append(f"o.day{k}? AND o.day<>''")
            a.append(v)
    if code:
        where.append("o.id IN (SELECT ord FROM item WHERE code=?)")
        a.append(code)
    if fam:
        where.append("o.id IN (SELECT ord FROM item WHERE fam=?)")
        a.append(fam)
    for k, v in (("gov", gov), ("town", town), ("via", way)):
        if v:
            where.append(f"o.{k}=?")
            a.append("" if v == "-" else v)
    base = f"FROM orders o LEFT JOIN client c ON c.id=o.client WHERE {' AND '.join(where)}"
    n, cod = db.execute(f"SELECT COUNT(*), SUM(CASE WHEN o.state IN ('done','swap') THEN COALESCE(o.cod, o.price, 0) END) {base}", a).fetchone()
    rows = db.execute(f"SELECT o.*, c.name AS who, c.back AS backs, c.n AS all_ {base} ORDER BY o.day DESC, o.own DESC, o.src DESC, o.line DESC LIMIT {PAGE} OFFSET ?", (*a, max(0, page) * PAGE))
    return {"n": n, "sum": round(cod or 0, 3), "rows": [{**dict(r), "tel": json.loads(r["tel"])} for r in rows]}


def goods_(db, q="", sort="sold", page=0, fam="") -> dict:
    where, a = ("i.fam=?", [fam]) if fam else ("1", [])
    for x in _flat(q).split():
        where += " AND i.code LIKE ?"
        a.append(f"%{x}%")
    by = {"sold": "sold DESC", "last": "last DESC", "back": "back*1.0/MAX(1, sold+back) DESC", "name": "code"}.get(sort, "sold DESC")
    base = f"FROM item i JOIN orders o ON o.id=i.ord LEFT JOIN good g ON g.code=i.code WHERE {where} GROUP BY i.code" + (" HAVING sold+back>9" if sort == "back" else "")
    n = db.execute(f"SELECT COUNT(*) FROM (SELECT SUM(CASE WHEN o.state IN ('done','swap') THEN i.n ELSE 0 END) AS sold, SUM(CASE WHEN o.state='back' THEN i.n ELSE 0 END) AS back {base})", a).fetchone()[0]
    rows = [dict(r) for r in db.execute(f"SELECT i.code, MAX(i.fam) AS fam, SUM(CASE WHEN o.state IN ('done','swap') THEN i.n ELSE 0 END) AS sold, SUM(CASE WHEN o.state='back' THEN i.n ELSE 0 END) AS back, COUNT(*) AS n, MAX(o.day) AS last, g.price AS own, g.pic, g.name {base} ORDER BY {by}, n DESC LIMIT {PAGE} OFFSET ?", (*a, max(0, page) * PAGE))]
    for r in rows:
        r["price"] = r.pop("own") or price_of(db, r["code"])
        r["pic"] = bool(r["pic"])
    return {"n": n, "rows": rows}


def price_of(db, code: str) -> float | None:
    """What it cost the last times it was ordered alone."""
    l = [r[0] for r in db.execute("SELECT o.price FROM item i JOIN orders o ON o.id=i.ord WHERE i.code=? AND i.n=1 AND o.price>0 AND (SELECT COUNT(*) FROM item j WHERE j.ord=o.id)=1 ORDER BY o.day DESC LIMIT 9", (code,))]
    return statistics.mode(l) if l else None


def numbers(db, year="") -> dict:
    """Month by month, and what stands out."""
    w, a = ("day LIKE ?", (f"{year}%",)) if re.fullmatch(r"\d{4}", str(year)) else ("1", ())
    months = [dict(r) for r in db.execute(f"SELECT substr(day,1,7) AS m, COUNT(*) AS n, SUM(state IN ('done','swap')) AS sold, SUM(state='back') AS back, SUM(state IN ('off','lack')) AS off, SUM(CASE WHEN state IN ('done','swap') THEN COALESCE(cod, price, 0) ELSE 0 END) AS sum FROM orders WHERE day<>'' AND {w} GROUP BY m ORDER BY m", a)]
    all_ = dict(db.execute(f"SELECT COUNT(*) AS n, COALESCE(SUM(state IN ('done','swap')),0) AS sold, COALESCE(SUM(state='back'),0) AS back, COALESCE(SUM(state IN ('off','lack')),0) AS off, COALESCE(SUM(state='sent'),0) AS sent, COALESCE(SUM(CASE WHEN state IN ('done','swap') THEN COALESCE(cod, price, 0) END),0) AS sum FROM orders WHERE {w}", a).fetchone())
    gov = [dict(r) for r in db.execute(f"SELECT gov AS k, COUNT(*) AS n, SUM(state IN ('done','swap')) AS sold, SUM(state='back') AS back FROM orders WHERE gov<>'' AND {w} GROUP BY gov ORDER BY n DESC", a)]
    top = [dict(r) for r in db.execute(f"SELECT i.code AS k, SUM(i.n) AS sold FROM item i JOIN orders o ON o.id=i.ord WHERE o.state IN ('done','swap') AND {w} GROUP BY i.code ORDER BY sold DESC LIMIT 10", a)]
    years = [r[0] for r in db.execute("SELECT DISTINCT substr(day,1,4) AS y FROM orders WHERE day<>'' ORDER BY y DESC")]
    c = db.execute("SELECT COUNT(*), COALESCE(SUM(sold>1),0), COALESCE(SUM(back>1),0) FROM client").fetchone()
    late = db.execute("SELECT COUNT(*) FROM orders WHERE state='sent' AND day<>'' AND day<? AND day>?", ((date.today() - timedelta(10)).isoformat(), (date.today() - timedelta(120)).isoformat())).fetchone()[0]
    return {"all": all_, "months": months, "gov": gov, "top": top, "years": years, "clients": c[0], "loyal": c[1], "risk": c[2], "late": late, "undated": db.execute("SELECT COUNT(*) FROM orders WHERE day=''").fetchone()[0]}


def known_as(db, tel: str) -> dict | None:
    """While a number is typed into a new order: whose it is, and how the orders before it ended."""
    t = phones(tel)
    r = t and db.execute("SELECT client FROM known WHERE tel=?", (t[0],)).fetchone()
    c = r and db.execute("SELECT * FROM client WHERE id=?", (r[0],)).fetchone()
    return _client(c) if c else None


def perhaps(db, i: int) -> list[dict]:
    """Others with the same name and another number, in another place: only the reader knows."""
    me = db.execute("SELECT * FROM client WHERE id=?", (i,)).fetchone()
    k = name_key(me["name"]) if me else ()
    if len(k) < 2:
        return []
    said = {(a if b == i else b) for a, b in db.execute("SELECT a, b FROM same WHERE a=? OR b=?", (i, i))}
    w = " AND ".join(["flat LIKE ?"] * len(k))
    return [_client(r) for r in db.execute(f"SELECT * FROM client WHERE id<>? AND {w} LIMIT 30", (i, *(f"%{x}%" for x in k))) if name_key(r["name"]) == k and r["id"] not in said][:6]


# ---------- pictures of the goods ----------
def _stem(n: str) -> str:
    return re.sub(r"[\s_]+", "", re.sub(r"\(\d+\)\s*$", "", n.rsplit(".", 1)[0]).strip().lower())


def pictures(out) -> int:
    """A picture that is called like a code is the picture of it."""
    conf, found = state(out), {}
    for top in conf["folders"]:
        for d, dirs, names in os.walk(top):
            dirs[:] = [x for x in dirs if not x.startswith((".", "$"))]
            for n in names:
                if n.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) and len(_stem(n)) > 2:
                    found.setdefault(_stem(n), os.path.join(d, n))
    with LOCK, Book(out) as db:
        n = 0
        for (c,) in db.execute("SELECT DISTINCT code FROM item").fetchall():
            if p := found.get(re.sub(r"[\s_]+", "", c)):
                db.execute("INSERT INTO good(code, pic) VALUES(?,?) ON CONFLICT(code) DO UPDATE SET pic=excluded.pic", (c, p))
                n += 1
    return n


def picture(out, code: str) -> bytes | None:
    import io

    from PIL import Image, ImageOps
    with Book(out) as db:
        r = db.execute("SELECT pic FROM good WHERE code=?", (code,)).fetchone()
    p = Path(r[0]) if r and r[0] else None
    if not p or not p.is_file() or not any(p.is_relative_to(f) for f in state(out)["folders"]):
        return None
    with Image.open(p) as im:
        im.draft("RGB", (420, 420))
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((360, 360))
        b = io.BytesIO()
        im.save(b, "WEBP", quality=78)
    return b.getvalue()


# ---------- to a file again ----------
def export(out, target: Path, which: dict) -> int:
    """The orders as an Excel book with the usual columns, in the order of their days."""
    import openpyxl
    from openpyxl.styles import Font
    with Book(out) as db:
        rows, page = [], 0
        while l := orders(db, which.get("q", ""), which.get("state", ""), which.get("from", ""), which.get("to", ""), which.get("code", ""), page, which.get("gov", ""), which.get("town", ""), which.get("fam", ""), which.get("way", ""))["rows"]:
            rows += l
            page += 1
    w = openpyxl.Workbook(write_only=True)
    s = w.create_sheet("Commandes")
    from openpyxl.cell import WriteOnlyCell
    s.append([(lambda c: (setattr(c, "font", Font(bold=True)), c)[1])(WriteOnlyCell(s, t)) for t in ("Date", "Client", "Tel", "Adresse", "Gouvernorat", "Commande", "Valeur", "COD value", "État", "Remarque", "Livreur", "Référence colis", "Commentaire", "Décharge")])
    said = {"open": "", "ok": "Confirmé", "sent": "Envoyé", "done": "Livré", "back": "Retour", "swap": "Échange", "off": "Annulation", "lack": "Non dispo", "held": "Réservation", "later": "Reporté"}
    safe = lambda t: "'" + t if t[:1] in "=+@" else t      # a cell that begins like a formula is none
    for r in reversed(rows):
        s.append([date.fromisoformat(r["day"]) if r["day"] else None, safe(r["name"] or r["who"] or ""), "\n".join(r["tel"]), safe(r["street"]), r["gov"], safe(r["what"]), r["price"], r["cod"], said[r["state"]], safe(r["alias"]), r["courier"], r["ref"], safe(r["note"]), "Payé" if r["paid"] else ""])
    w.save(target)
    return len(rows)


def export_clients(out, target: Path, which: dict) -> int:
    """The chosen clients with their numbers and places, for a message or a courier."""
    import openpyxl
    with Book(out) as db:
        rows, page = [], 0
        while l := clients(db, which.get("q", ""), which.get("sort", "last"), page, which.get("gov", ""), which.get("town", ""), which.get("group", ""))["rows"]:
            rows += l
            page += 1
    w = openpyxl.Workbook(write_only=True)
    s = w.create_sheet("Clients")
    s.append(["Client", "Tel", "Tel 2", "Adresse", "Ville", "Gouvernorat", "Commandes", "Livrées", "Retours", "Total DT", "Première commande", "Dernière commande"])
    safe = lambda t: "'" + t if t[:1] in "=+@" else t
    for r in rows:
        s.append([safe(r["name"]), *(r["tel"] + ["", ""])[:2], safe(r["street"]), r["town"], r["gov"], r["n"], r["sold"], r["back"], r["sum"], *(date.fromisoformat(r[k]) if r[k] else None for k in ("first", "last"))])
    w.save(target)
    return len(rows)


# ---------- what the reader does ----------
_LOOKED: dict = {}
_TRIED: set = set()


def about(out, work=None) -> dict:
    conf, old = state(out), False
    if conf["on"] and (Path(out) / FILE).is_file():
        with Book(out) as db:
            old = db.execute("PRAGMA user_version").fetchone()[0] < SENSE and db.execute("SELECT 1 FROM raw LIMIT 1").fetchone() is not None
    if conf["on"] and work is not None and not work.state.get("busy") and (time.time() - _LOOKED.get(str(out), 0) > 900 or old and str(out) not in _TRIED):      # a book that was saved in Excel meanwhile
        _LOOKED[str(out)] = time.time()
        _TRIED.add(str(out))
        try:
            work.start(lambda step: read(out, step))
        except ValueError:
            pass
    work = work.state if work is not None else None
    if not conf["on"]:
        return {**conf, "states": {k: v[0] for k, v in STATES.items()}, "work": work or {}}
    with Book(out) as db:
        src = [dict(r) for r in db.execute("SELECT path, kind, n, first, last, say FROM src WHERE n>0 OR say<>'' ORDER BY kind, last DESC")]
        n = db.execute("SELECT (SELECT COUNT(*) FROM orders), (SELECT COUNT(*) FROM client), (SELECT COUNT(DISTINCT code) FROM item), (SELECT COALESCE(SUM(n),0) FROM src)").fetchone()
        years = [r[0] for r in db.execute("SELECT DISTINCT substr(day,1,4) AS y FROM orders WHERE day<>'' ORDER BY y DESC")]
        couriers = [r[0] for r in db.execute("SELECT courier FROM orders WHERE courier<>'' GROUP BY courier COLLATE NOCASE ORDER BY COUNT(*) DESC LIMIT 12")]
    return {**conf, "years": years, "states": {k: v[0] for k, v in STATES.items()}, "govs": list(GOVS), "towns": towns_(), "ar": arabic_(), "ways": {k: t for k, t, _ in market.VIA}, "old": old, "couriers": couriers, "src": src, "gone": [f for f in conf["folders"] if not Path(f).is_dir()], "orders": n[0], "clients": n[1], "goods": n[2], "read": n[3], "work": work or {}}


def arabic_() -> dict:
    """The Arabic name of every governorate and town that the page can show."""
    return {p[0]: p[1] for p in reversed(towns.book()["place"]) if p[1] and p[4] in "gd"}


def towns_() -> dict:
    B = towns.book()
    return {g[0]: sorted(x[0] for x in B["del"] if x[2] == n) for n, g in enumerate(B["gov"])}


def _add(db, d: dict, hid: int) -> int:
    """One order that was written here, put in its place without going through all the others."""
    at = market.where(d["street"], d["gov"], gov_of)
    of = {c for t in d["tel"] for (c,) in db.execute("SELECT client FROM known WHERE tel=?", (t,))}
    if not of and len(k := name_key(d["name"])) > 1 and sum(map(len, k)) > 7:      # the same name in the same place with a new number: the same client
        same = [r for r in db.execute(f"SELECT * FROM client WHERE {' AND '.join(['flat LIKE ?'] * len(k))} LIMIT 30", tuple(f"%{x}%" for x in k)) if name_key(r["name"]) == k and at["gov"] and (at["gov"], at["town"]) == (r["gov"], r["town"])]
        of = {same[0]["id"]} if len(same) == 1 else set()
    if len(of) > 1:                                 # two cards were one person all along
        a, *more = sorted(of)
        db.executemany("INSERT OR REPLACE INTO same VALUES(?,?,1)", [(a, c) for c in more])
        for c in more:
            _one(db, a, c)
        of = {a}
    i = next(iter(of), 0) or 1 + max(db.execute("SELECT COALESCE(MAX(client),0) FROM known").fetchone()[0], db.execute("SELECT COALESCE(MAX(id),0) FROM client").fetchone()[0])
    db.executemany("INSERT OR IGNORE INTO known VALUES(?,?)", [(t, i) for t in d["tel"]])
    n = db.execute("INSERT INTO orders(key,client,day,name,alias,tel,street,gov,what,price,cod,state,paid,courier,ref,note,src,line,own,town,place,sure) VALUES(?,?,?,?,'',?,?,?,?,?,?,?,?,?,?,?,0,?,1,?,?,?)", (f"hand-{hid}", i, d["day"], d["name"], json.dumps(d["tel"]), d["street"], at["gov"], d["what"], d["price"], d["cod"], d["state"], d["paid"], d["courier"], d["ref"], d["note"], hid, at["town"], at["place"], at["sure"])).lastrowid
    fam = lambda c: (db.execute("SELECT fam FROM item WHERE code=? AND fam<>'' LIMIT 1", (c,)).fetchone() or [""])[0]
    db.executemany("INSERT INTO item(ord, code, n, fam) VALUES(?,?,?,?)", [(n, c, k, fam(c)) for c, k in goods(d["what"])])
    cards(db, [i])
    return i


def _one(db, a: int, c: int) -> None:
    """Two cards become one, without reading all the others again."""
    db.execute("UPDATE orders SET client=? WHERE client=?", (a, c))
    db.execute("UPDATE known SET client=? WHERE client=?", (a, c))
    db.execute("DELETE FROM own WHERE client=?", (c,))
    db.execute("DELETE FROM client WHERE id=?", (c,))
    db.execute("DELETE FROM tie WHERE (a=? AND b=?) OR (a=? AND b=?)", (a, c, c, a))
    db.execute("UPDATE tie SET a=? WHERE a=?", (a, c))
    db.execute("UPDATE tie SET b=? WHERE b=?", (a, c))
    cards(db, [a])


def _gone(db, key: str) -> None:
    for r in db.execute("SELECT id, client FROM orders WHERE key=? AND own=1", (key,)).fetchall():
        db.execute("DELETE FROM item WHERE ord=?", (r["id"],))
        db.execute("DELETE FROM orders WHERE id=?", (r["id"],))
        cards(db, [r["client"]])


def _order(b: dict) -> dict:
    tel = phones(b.get("tel"))
    d = {"name": " ".join(str(b.get("name") or "").split())[:80], "tel": tel, "street": " ".join(str(b.get("street") or "").split())[:200], "gov": str(b.get("gov") or "")[:40], "what": str(b.get("what") or "").strip()[:400], "price": number(b.get("price")), "cod": number(b.get("cod")), "state": b.get("state") if b.get("state") in STATES else "open", "paid": int(bool(b.get("paid"))),
         "courier": str(b.get("courier") or "")[:40], "ref": str(b.get("ref") or "")[:40], "note": str(b.get("note") or "")[:200], "day": day_of(b.get("day")) or date.today().isoformat()}
    if not tel:
        raise ValueError("Write the phone number: a client is known by it.")
    if not d["what"]:
        raise ValueError("Write what was ordered.")
    return d


def do(out, b: dict, work, on_shelves=None) -> dict:
    what = b.get("do")
    if what == "set":
        conf = state(out)
        if isinstance(b.get("name"), str):
            conf["name"] = " ".join(b["name"].split())[:60]
        if isinstance(b.get("folders"), list):
            l = [str(f).strip().strip('"') for f in b["folders"] if str(f).strip()][:8]
            for f in l:
                if not Path(f).is_dir() and f not in conf["folders"]:
                    raise ValueError(f"This folder was not found: {f}")
                if Path(f).resolve().is_relative_to(Path(out).resolve()) or Path(out).resolve().is_relative_to(Path(f).resolve()):
                    raise ValueError("Choose a folder outside of the library.")
            old, conf["folders"] = conf["folders"], list(dict.fromkeys(l))
            # files of the library that lie in there already stay on the shelves until the reader says otherwise
            conf["inside"] = [f for f in conf["folders"] if f in conf["inside"] or f not in old and on_shelves is not None and on_shelves(f)]
        if isinstance(b.get("apart"), dict):
            f, yes = str(b["apart"].get("folder")), bool(b["apart"].get("yes"))
            conf["inside"] = [x for x in conf["inside"] if x != f] + ([f] if f in conf["folders"] and not yes else [])
        if isinstance(b.get("backup"), bool):
            conf["backup"] = b["backup"]
        conf["on"] = True
        _keep(out, conf)
        if "folders" in b:
            _LOOKED[str(out)] = time.time()
            work.start(lambda step: (read(out, step), pictures(out))[0])
        return {"ok": True}
    if what == "read":
        work.start(lambda step: (read(out, step, bool(b.get("again"))), pictures(out))[0])
        return {"ok": True}
    if what == "forget":                          # the books stay where they are
        with LOCK:
            for f in (FILE, FILE + "-wal", FILE + "-shm", STATE):
                (Path(out) / f).unlink(missing_ok=True)
        return {"ok": True}
    with LOCK, Book(out) as db:
        if what == "order":
            d, i = _order(b), b.get("id")
            if i:                                    # an order written here is changed as a whole
                r = db.execute("SELECT key FROM orders WHERE id=? AND own=1", (int(i),)).fetchone()
                if not r:
                    raise ValueError("Only the orders that were written here can be changed. The others stand in your book.")
                db.execute("UPDATE hand SET d=? WHERE id=?", (json.dumps(d, ensure_ascii=False), int(r[0][5:])))
                db.execute("DELETE FROM mark WHERE key=?", (r[0],))
                _gone(db, r[0])
                return {"client": _add(db, d, int(r[0][5:]))}
            return {"client": _add(db, d, db.execute("INSERT INTO hand(d) VALUES(?)", (json.dumps(d, ensure_ascii=False),)).lastrowid)}
        if what == "state":
            r = db.execute("SELECT * FROM orders WHERE id=? AND key=?", (int(b["id"]), str(b.get("key")))).fetchone()
            if not r or b.get("state") not in STATES:
                raise ValueError("This order was not found. Load the page again.")
            paid = int(bool(b["paid"])) if isinstance(b.get("paid"), bool) else r["paid"]
            db.execute("INSERT OR REPLACE INTO mark VALUES(?,?,?,?)", (r["key"], b["state"], paid, int(time.time())))
            db.execute("UPDATE orders SET state=?, paid=? WHERE id=?", (b["state"], paid, r["id"]))
            cards(db, [r["client"]])
            return {"ok": True}
        if what == "drop":
            r = db.execute("SELECT key FROM orders WHERE id=? AND own=1", (int(b["id"]),)).fetchone()
            if not r:
                raise ValueError("Only the orders that were written here can be changed. The others stand in your book.")
            db.execute("DELETE FROM hand WHERE id=?", (int(r[0][5:]),))
            _gone(db, r[0])
            return {"ok": True}
        if what == "client":
            i = int(b["id"])
            if not card(db, i):
                raise ValueError("This client was not found.")
            l = lambda v: [x.strip() for x in str(v or "").split("\n") if x.strip()]
            d = {"name": " ".join(str(b.get("name") or "").split())[:80], "tel": [t for x in l(b.get("tel")) for t in phones(x)][:4], "street": [x[:200] for x in l(b.get("street"))][:1], "note": str(b.get("note") or "").strip()[:500], "at": date.today().isoformat()}
            db.execute("INSERT OR REPLACE INTO own VALUES(?,?)", (i, json.dumps(d, ensure_ascii=False)))
            db.executemany("INSERT OR IGNORE INTO known VALUES(?,?)", [(t, i) for t in d["tel"]])
            cards(db, [i])
            return {"ok": True}
        if what in ("join", "apart"):
            a, c = sorted((int(b["id"]), int(b["with"])))
            db.execute("INSERT OR REPLACE INTO same VALUES(?,?,?)", (a, c, int(what == "join")))
            if what == "join":
                for r in db.execute("SELECT d FROM own WHERE client=?", (c,)).fetchall():
                    db.execute("INSERT OR IGNORE INTO own VALUES(?,?)", (a, r[0]))
                _one(db, a, c)
            return {"id": a}
        if what == "placed":                      # an address that the reader explains holds for every order that has it
            t, g, w = str(b.get("street") or "")[:200], str(b.get("gov") or ""), str(b.get("town") or "")
            if not t or g not in GOVS or w and w not in towns_()[g]:
                raise ValueError("Choose a governorate.")
            db.execute("INSERT OR REPLACE INTO placed VALUES(?,?,?)", (t, g, w))
            db.execute("UPDATE orders SET gov=?, town=?, place='', sure=1 WHERE street=?", (g, w, t))
            cards(db, [r[0] for r in db.execute("SELECT DISTINCT client FROM orders WHERE street=?", (t,)).fetchall()])
            return {"ok": True}
        if what == "old":                         # many old orders that were sent and have no result: one word for all, and it can be taken back
            if b.get("undo"):
                l = db.execute("SELECT o.id, o.client FROM mark m JOIN orders o ON o.key=m.key WHERE m.at=?", (int(b["undo"]),)).fetchall()
                db.executemany("UPDATE orders SET state='sent' WHERE id=?", [(r["id"],) for r in l])
                db.execute("DELETE FROM mark WHERE at=?", (int(b["undo"]),))
                cards(db, list({r["client"] for r in l}))
                return {"ok": True}
            until, to = day_of(b.get("until")), b.get("state")
            if not until or to not in ("done", "back", "off"):
                raise ValueError("Choose a day and a result.")
            now = int(time.time())
            l = db.execute("SELECT id, key, client, paid FROM orders WHERE state='sent' AND (day<=? AND day<>'' OR day='' AND ?)", (until, int(bool(b.get("undated"))))).fetchall()
            db.executemany("INSERT OR REPLACE INTO mark VALUES(?,?,?,?)", [(r["key"], to, r["paid"], now) for r in l])
            db.executemany("UPDATE orders SET state=? WHERE id=?", [(to, r["id"]) for r in l])
            cards(db, list({r["client"] for r in l}))
            return {"n": len(l), "undo": now}
        if what == "good":
            db.execute("INSERT INTO good(code, name, price) VALUES(?,?,?) ON CONFLICT(code) DO UPDATE SET name=excluded.name, price=excluded.price", (str(b["code"])[:80], str(b.get("name") or "")[:80], number(b.get("price"))))
            return {"ok": True}
    raise ValueError("The request could not be read.")


def ask(out, d: dict) -> dict:
    """The pages, as they are asked for: clients, client, orders, goods, numbers, who."""
    k, page = d.get("see"), int(d["page"]) if str(d.get("page") or "").isdigit() else 0
    with Book(out) as db:
        if k == "clients":
            return clients(db, d.get("q", ""), d.get("sort", "last"), page, d.get("gov", ""), d.get("town", ""), d.get("group", ""))
        if k == "client":
            c = card(db, int(d["id"])) if str(d.get("id") or "").isdigit() else None
            if not c:
                raise ValueError("This client was not found.")
            for r in c["orders"]:
                r["tel"] = json.loads(r["tel"])
            return {**c, "perhaps": perhaps(db, c["id"]), "tied": [{**_client(r), "why": r["why"], "what": r["what"]} for r in db.execute("SELECT c.*, t.why, t.what FROM tie t JOIN client c ON c.id=CASE WHEN t.a=? THEN t.b ELSE t.a END WHERE t.a=? OR t.b=? LIMIT 12", (c["id"],) * 3)]}
        if k == "orders":
            return orders(db, d.get("q", ""), d.get("state", ""), d.get("from", ""), d.get("to", ""), d.get("code", ""), page, d.get("gov", ""), d.get("town", ""), d.get("fam", ""), d.get("way", ""))
        if k == "goods":
            return goods_(db, d.get("q", ""), d.get("sort", "sold"), page, d.get("fam", ""))
        if k == "numbers":
            m = numbers(db, d.get("year", ""))
            s = db.execute("SELECT COUNT(*), COALESCE(SUM(sum),0) FROM client WHERE kind='shop'").fetchone()
            return {**m, "years_": m["years"], **market.overview(db, d.get("year", "")), "shops": {"n": s[0], "sum": s[1]}}
        if k == "places":
            return market.places(db, d.get("year", ""))
        if k == "check":
            old = [dict(r) for r in db.execute("SELECT substr(day,1,4) AS k, COUNT(*) AS n, SUM(COALESCE(cod, price, 0)) AS sum FROM orders WHERE state='sent' GROUP BY k ORDER BY k")]
            return {**market.doubts(db, page), "old": {"n": sum(r["n"] for r in old), "sum": sum(r["sum"] or 0 for r in old), "years": old, "until": (date.today() - timedelta(45)).isoformat()}}
        if k == "who":
            return {"client": known_as(db, d.get("tel", ""))}
    raise ValueError("The request could not be read.")
