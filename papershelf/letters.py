"""Letters, attestations, certificates and invoices made from a template.

A template is plain text. {{Full name}} is a place to fill; when its words ask for something known (see forms.ASKS), the reader's own details come by themselves.
    {{Reason|long}}      a longer text        {{Day|date}}     a date
    {{Phone?}}           may stay empty: its line then disappears
    {{City = Tunis}}     a first value        {{Lines|rows}}   the lines of an invoice, with their sums
    >> to the end of the line     || in the middle     # a large title     . an empty line     **bold**
The texts of the program are in letters/*.txt, those of the reader in templates.json. Nothing leaves the computer.
"""
from __future__ import annotations

import datetime as dt
import re
import secrets
import threading
from pathlib import Path

from . import forms, vault
from .arabic import RTL
from .parts import Doc, run

HERE = Path(__file__).parent / "letters"
LOCK = threading.Lock()
PLACE = re.compile(r"\{\{\s*(?P<label>[^{}|=?][^{}|=]*?)?\s*(?:\|\s*(?P<kind>long|date|rows))?\s*(?P<free>\?)?\s*(?:=\s*(?P<value>[^{}]*?))?\s*\}\}")
MOST = 60_000
WORDS = {
    "fr": {"what": "Désignation", "n": "Qté", "price": "Prix unitaire", "sum": "Montant", "net": "Total HT", "tax": "TVA", "stamp": "Timbre fiscal", "all": "Total TTC", "only": "Total"},
    "en": {"what": "Description", "n": "Quantity", "price": "Unit price", "sum": "Amount", "net": "Subtotal", "tax": "Tax", "stamp": "Stamp duty", "all": "Total due", "only": "Total"},
    "ar": {"what": "البيان", "n": "الكمية", "price": "سعر الوحدة", "sum": "المبلغ", "net": "المجموع دون أداء", "tax": "الأداء", "stamp": "الطابع الجبائي", "all": "المجموع الجملي", "only": "المجموع"},
}
SHEETS = [
    {"id": "sheet-control", "lang": "fr", "title": "Devoir de contrôle", "head": {"title": "Devoir de contrôle N°1", "time": "1 h", "name": True}, "n": 3},
    {"id": "sheet-synthese", "lang": "fr", "title": "Devoir de synthèse", "head": {"title": "Devoir de synthèse N°1", "time": "2 h", "name": True}, "n": 4},
    {"id": "sheet-examen", "lang": "fr", "title": "Examen", "head": {"title": "Examen, session principale", "time": "1 h 30", "name": True}, "n": 4},
    {"id": "sheet-serie", "lang": "fr", "title": "Série d’exercices", "head": {"title": "Série d’exercices N°1"}, "n": 5},
    {"id": "sheet-tp", "lang": "fr", "title": "Travaux pratiques", "head": {"title": "TP N°1", "time": "1 h 30"}, "n": 4, "word": "Partie"},
    {"id": "sheet-exam-en", "lang": "en", "title": "Exam", "head": {"title": "Final exam", "time": "2 h", "name": True}, "n": 4},
    {"id": "sheet-series-en", "lang": "en", "title": "Exercise series", "head": {"title": "Exercise series 1"}, "n": 5},
    {"id": "sheet-imtihan", "lang": "ar", "title": "اختبار", "head": {"title": "اختبار عدد 1", "time": "ساعة", "name": True}, "n": 3},
    {"id": "sheet-tamarin", "lang": "ar", "title": "سلسلة تمارين", "head": {"title": "سلسلة تمارين عدد 1"}, "n": 5},
]


def _read(f: Path) -> list[dict]:
    out = []
    for block in re.split(r"^=== ", f.read_text(encoding="utf-8"), flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        i, group, icon, title = (x.strip() for x in head.split("|", 3))
        out.append({"id": f"{f.stem}-{i}", "lang": f.stem, "group": group, "icon": icon, "title": title, "body": body.strip("\n")})
    return out


def shipped() -> list[dict]:
    return [t for f in sorted(HERE.glob("*.txt")) for t in _read(f)]


def _own(out) -> dict:
    return vault.load(Path(out) / "templates.json", {})


def everything(out) -> dict:
    d = _own(out)
    short = lambda t, **k: {x: t.get(x) for x in ("id", "lang", "group", "icon", "title")} | k
    return {"letters": [short(t) for t in shipped()], "mine": [short(t, mine=True, icon=t.get("icon") or "pen", group="mine") for t in d.get("list", [])],
            "sheets": [{"id": s["id"], "lang": s["lang"], "title": s["title"], "group": "exams", "icon": "exam"} for s in SHEETS] + [{"id": s["id"], "lang": s["head"].get("lang", "fr"), "title": s["title"], "group": "exams", "icon": "exam", "mine": True} for s in d.get("sheets", [])]}


def get(out, i: str) -> dict:
    t = next((t for t in [*_own(out).get("list", []), *shipped()] if t["id"] == i), None)
    if not t:
        raise ValueError("This template was not found.")
    return t


def fields(body: str, me: dict) -> list[dict]:
    """The places of a template in their order, with what is known already."""
    seen, rows = set(), []
    for m in PLACE.finditer(body):
        label = m["label"]
        if not label or label in seen:
            continue
        seen.add(label)
        kind, asked = m["kind"] or "text", forms.ask_of(label)
        # A letter names other people too: only a question about the reader is answered with the reader's details.
        key = next((k for k, pat in MINE.items() if re.fullmatch(pat, label.strip(), re.I)), "" if asked in MINE else asked)
        value = m["value"] or ""
        if kind == "date":
            key, value = "", dt.date.today().isoformat() if re.fullmatch(r"date|التاريخ", label.strip(), re.I) else ""
        elif key and not value:
            value = forms.value(me, {"key": key, "label": label})
        rows.append({"label": label, "kind": kind, "free": bool(m["free"]), "key": key, "value": value, "first": m["value"] or ""})
    return rows


MINE = {
    "name": r"nom et prénom|full name|name|الاسم واللقب|nom complet|votre nom ou société|your name or company|اسمك أو شركتك", "first": r"prénom|first name|الاسم", "last": r"nom|last name|اللقب",
    "id": r"n° cin|cin|identity card number|رقم بطاقة التعريف", "role": r"fonction|position|الخطة|function|grade", "address": r"adresse|address|العنوان|votre adresse|your address|عنوانك",
    "phone": r"téléphone|phone|رقم الهاتف|votre téléphone|your phone|tél", "email": r"e-?mail|البريد الإلكتروني", "birth_date": r"date de naissance|date of birth|تاريخ الولادة", "birth_place": r"lieu de naissance|place of birth|مكان الولادة",
    "bank": r"compte bancaire|bank account|rib|الحساب البنكي", "institution": r"institution|établissement|المؤسسة|organisateur|organiser|الجهة المنظمة", "city": r"ville|city|المدينة",
}
MONTHS = {"fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(), "en": "January February March April May June July August September October November December".split(),
          "ar": "جانفي فيفري مارس أفريل ماي جوان جويلية أوت سبتمبر أكتوبر نوفمبر ديسمبر".split()}


def day(iso: str, lang: str) -> str:
    try:
        d = dt.date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{d.day}{'er' if lang == 'fr' and d.day == 1 else ''} {MONTHS.get(lang, MONTHS['en'])[d.month - 1]} {d.year}"


def number(v) -> float:
    t = re.sub(r"[\s\u202f\u00a0]", "", str(v or "")).replace(",", ".")
    t = t if t.count(".") < 2 else t.replace(".", "", t.count(".") - 1)
    try:
        return max(-1e12, min(1e12, float(t)))
    except ValueError:
        return 0.0


def bill(d: dict) -> dict:
    """The sums of an invoice. Each line is rounded, then added, as on paper."""
    cur = str(d.get("cur") or "DT").strip()[:8]
    dec = 3 if cur.upper() in ("DT", "TND", "د.ت", "دينار") else 2
    r = lambda x: round(x + (1e-9 if x >= 0 else -1e-9), dec)
    rows = [{"what": str(x.get("what") or "")[:300], "n": number(x.get("n") or 1), "price": number(x.get("price"))} for x in (d.get("rows") or [])[:200] if isinstance(x, dict) and (x.get("what") or x.get("price"))]
    for x in rows:
        x["sum"] = r(x["n"] * x["price"])
    net, rate, stamp = r(sum(x["sum"] for x in rows)), number(d.get("tax")), number(d.get("stamp"))
    tax = r(net * rate / 100)
    return {"rows": rows, "cur": cur, "dec": dec, "net": net, "rate": rate, "tax": tax, "stamp": stamp, "all": r(net + tax + stamp)}


def _n(v: float, dec: int, lang: str) -> str:
    t = f"{v:,.{dec}f}"
    return t.replace(",", "\u202f").replace(".", ",") if lang == "fr" else t


ONES = "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf".split()
TENS = ["", "", "vingt", "trente", "quarante", "cinquante", "soixante", "soixante", "quatre-vingt", "quatre-vingt"]


def spelled(n: int, last=True) -> str:
    """A whole number in French words. last: nothing follows, so "cents" and "quatre-vingts" take their s."""
    if n < 20:
        return ONES[n]
    if n < 100:
        t, u = divmod(n, 10)
        if t in (7, 9):
            return f"{TENS[t]} et onze" if n == 71 else f"{TENS[t]}-{ONES[10 + u]}"
        return TENS[t] + ("s" if t == 8 and last else "") if not u else f"{TENS[t]} et un" if u == 1 and t < 8 else f"{TENS[t]}-{ONES[u]}"
    if n < 1000:
        h, u = divmod(n, 100)
        return ("cent" if h == 1 else f"{ONES[h]} cent") + ("s" if h > 1 and not u and last else "") + (f" {spelled(u, last)}" if u else "")
    for size, name in ((10 ** 9, "milliard"), (10 ** 6, "million")):
        if n >= size:
            h, u = divmod(n, size)
            return f"{spelled(h)} {name}{'s' if h > 1 else ''}" + (f" {spelled(u, last)}" if u else "")
    h, u = divmod(n, 1000)
    return ("mille" if h == 1 else f"{spelled(h, False)} mille") + (f" {spelled(u, last)}" if u else "")


def in_words(b: dict) -> str:
    whole, part = divmod(round(b["all"] * 10 ** b["dec"]), 10 ** b["dec"])
    big, small = {"DT": ("dinar", "millime"), "TND": ("dinar", "millime"), "EUR": ("euro", "centime"), "€": ("euro", "centime"), "MAD": ("dirham", "centime"), "DA": ("dinar", "centime"), "USD": ("dollar", "cent"), "$": ("dollar", "cent")}.get(b["cur"].upper(), (b["cur"], ""))
    s = lambda n, w: f"{spelled(n)} {'de ' if n >= 10 ** 6 and n % 10 ** 6 == 0 and w else ''}{w}{'s' if n > 1 and w.isalpha() and w.islower() else ''}".strip()
    return s(whole, big) + (f" et {s(part, small)}" if part and small else f" et {part}/{10 ** b['dec']}" if part else "")


def _runs(t: str) -> list:
    out = []
    for i, x in enumerate(re.split(r"\*\*(.+?)\*\*", t)):
        for j, y in enumerate(re.split(r"(?<!\*)\*([^*\n]+)\*(?!\*)", x)):
            if y:
                out.append(run(y, b=1 if i % 2 else 0, i=1 if j % 2 else 0))
    return out


DOTS = "……………………"


def doc(t: dict, values: dict) -> Doc:
    """The letter, ready for every format of write.py."""
    lang = t.get("lang") if t.get("lang") in WORDS else "ar" if RTL.search(t["body"][:400]) else "fr"
    W, bills = WORDS[lang], {k: bill(v) for k, v in values.items() if isinstance(v, dict)}
    d = Doc(t["title"], lang=lang, bare=True, wide=t.get("icon") == "award", kind="Document")

    def put(m):
        if not m["label"]:
            return m[0]
        v = values.get(m["label"])
        v = "" if isinstance(v, dict) or v is None else str(v)
        v = day(v, lang) if m["kind"] == "date" else v.strip()
        return v.replace("*", "\u2217") or ("\0" if m["free"] else DOTS)

    def money(b):
        cur = b["cur"]
        rows = [[W["what"], W["n"], f"{W['price']} ({cur})", f"{W['sum']} ({cur})"]] + [[x["what"], f"{x['n']:g}", _n(x["price"], b["dec"], lang), _n(x["sum"], b["dec"], lang)] for x in b["rows"] or [{"what": DOTS, "n": 1, "price": 0, "sum": 0}]]
        more = b["rate"] or b["stamp"]
        tail = [(W["net"] if more else W["only"], b["net"])] + ([(f"{W['tax']} {b['rate']:g}%", b["tax"])] if b["rate"] else []) + ([(W["stamp"], b["stamp"])] if b["stamp"] else []) + ([(W["all"], b["all"])] if more else [])
        d.add("table", rows=rows + [[a, "", "", _n(v, b["dec"], lang)] for a, v in tail], head=1, caption="")
    lines = t["body"].replace("\r", "").split("\n")
    for k, raw in enumerate(lines):
        line = raw.strip()
        if not line:
            continue
        if line == ".":
            d.add("par", runs=[], tight=1, to="start")
            continue
        m = PLACE.fullmatch(line)
        if m and m["kind"] == "rows":
            money(bills.get(m["label"]) or bill({}))
            continue
        side = "end" if line.startswith(">>") else "middle" if line.startswith("||") else ""
        text = line[2:].strip() if side else line
        big = text.startswith("# ")
        text = text[2:] if big else text
        text = re.sub(r"\{\{=words\}\}", lambda _: in_words(next(iter(bills.values()))) if bills else DOTS, text)
        said = PLACE.sub(put, text)
        if "\0" in said and (not PLACE.sub("", text).strip(" .,;:،*") or m or re.fullmatch(r"\**[^{}]{0,40}\**\s*\{\{[^{}]*\}\}[.\s]*", text) or len(PLACE.findall(text)) == 1):
            continue                            # nothing was given for this line
        said = said.replace("\0", "").strip()
        after = lines[k + 1].strip() if k + 1 < len(lines) else ""
        rows = said.split("\n")
        for i, x in enumerate(rows):            # a long answer keeps its own lines
            x = x.strip()
            if re.match(r"[-•] ", x):
                d.add("item", runs=_runs(x[2:]), mark="•", ordered=False, depth=0)
            elif x or len(rows) > 1:
                d.add("par", runs=_runs(x), to=side or ("both" if len(x) > 110 else "start"), **({"big": 1} if big else {}), **({"tight": 1} if after or i < len(rows) - 1 else {}))
    return d


def show(out, d: dict) -> dict:
    """The letter as it stands, for the page beside the questions."""
    from . import write
    t = {**(get(out, d["id"]) if d.get("id") else {"id": "", "lang": "", "title": "Letter"}), **({"body": str(d["body"])[:MOST]} if isinstance(d.get("body"), str) else {}), **({"lang": d["lang"]} if d.get("lang") in WORDS else {})}
    me = forms.me(out)
    rows = fields(t["body"], me)
    values = {**{f["label"]: f["value"] for f in rows}, **(d.get("values") if isinstance(d.get("values"), dict) else {})}
    x = doc(t, values)
    return {"id": t["id"], "title": t["title"], "lang": x.lang, "body": t["body"], "mine": any(m["id"] == t["id"] for m in _own(out).get("list", [])), "fields": rows, "page": write.html_body(x, lambda n: "")[0], "wide": x.wide, "bills": {k: bill(v) for k, v in values.items() if isinstance(v, dict)}}


def make(room, d: dict, to: str) -> Path:
    """The letter as a file on the shelf, in the folder “My letters”."""
    from . import write
    out = room.out
    t = {**(get(out, d["id"]) if d.get("id") else {"lang": "", "title": "Letter"}), **({"body": str(d["body"])[:MOST]} if isinstance(d.get("body"), str) else {}), **({"lang": d["lang"]} if d.get("lang") in WORDS else {})}
    if to not in ("pdf", "docx"):
        raise ValueError("Choose at least one format.")
    values = d.get("values") if isinstance(d.get("values"), dict) else {}
    if d.get("remember"):
        forms.keep(out, {f["key"]: values[f["label"]] for f in fields(t["body"], forms.me(out)) if f["key"] and isinstance(values.get(f["label"]), str) and values[f["label"]].strip()})
    x = doc(t, values)
    from .spells import safe
    x.title = " ".join(str(d.get("name") or t["title"]).split())[:90]
    p = room.shelve(f"{safe(x.title)}.{to}", "letter", [], folder="My letters")
    p.parent.mkdir(parents=True, exist_ok=True)
    (write.pdf if to == "pdf" else write.docx)(x, p)
    return p


def keep(out, d: dict) -> dict:
    title, body = " ".join(str(d.get("title") or "").split())[:80], str(d.get("body") or "")[:MOST]
    if not title or not body.strip():
        raise ValueError("Give the template a name and a text.")
    with LOCK:
        all_ = _own(out)
        rows = [t for t in all_.get("list", []) if t["id"] != d.get("id")]
        old = next((t for t in all_.get("list", []) if t["id"] == d.get("id")), None)
        t = {"id": old["id"] if old else "own-" + secrets.token_hex(4), "lang": d.get("lang") if d.get("lang") in WORDS else "ar" if len(RTL.findall(body)) > .3 * len(body) else "fr", "icon": (old or d).get("icon") or "pen", "title": title, "body": body}
        vault.save(Path(out) / "templates.json", {**all_, "list": [*rows, t][-300:]})
    return t


def drop(out, i: str) -> None:
    with LOCK:
        d = _own(out)
        vault.save(Path(out) / "templates.json", {**d, **{k: [t for t in d.get(k, []) if t["id"] != i] for k in ("list", "sheets")}})


def from_book(room, pid: str) -> dict:
    """The text of a letter the reader wrote before, to make a template of it. Dates and amounts become places to fill."""
    from . import facts, parts
    m = room.open(pid)
    lines = [" ".join(x.split()) for x in room.text(pid).split("\n")]
    body = "\n".join(x for x in lines if x)[:MOST].replace("{{", "{ {")
    if not body.strip():
        raise ValueError("This file has no text to make a template of.")
    n = 0

    def spot(_):
        nonlocal n
        n += 1
        return f"{{{{Date {n}|date}}}}"
    body = facts.DATE.sub(spot, body) if len(facts.DATE.findall(body)) < 30 else body
    lang = parts.language(body)
    return {"title": m["title"], "body": body, "lang": {"ara": "ar", "fra": "fr", "eng": "en"}.get(lang, lang if lang in WORDS else "fr")}


# ---------- exams and exercise series ----------
def keep_sheet(out, sid: str, title: str) -> dict:
    """The header, the look and the number of exercises of a sheet, to begin the next one with."""
    from . import sheet
    d = sheet.load(out, sid)
    title = " ".join(str(title or d["head"].get("title") or "").split())[:80] or "Sheet"
    t = {"id": "sheet-" + secrets.token_hex(4), "title": title, "head": d["head"], "look": d["look"], "marks": [{k: e.get(k, "") for k in ("word", "points")} for e in d["items"]][:40]}
    with LOCK:
        all_ = _own(out)
        vault.save(Path(out) / "templates.json", {**all_, "sheets": [*all_.get("sheets", []), t][-100:]})
    return t


def new_sheet(out, i: str) -> str:
    from . import sheet
    s = next((s for s in [*_own(out).get("sheets", []), *SHEETS] if s["id"] == i), None)
    if not s:
        raise ValueError("This template was not found.")
    f = forms.me(out)["facts"]
    head = {**({"school": f["institution"]} if f.get("institution") else {}), **({"teacher": f["name"]} if f.get("name") else {}), **s["head"], "lang": s.get("lang") or s["head"].get("lang", "fr")}
    marks = s.get("marks") or [{"word": s.get("word", ""), "points": ""}] * s.get("n", 3)
    return sheet.save(out, {"head": head, "look": s.get("look") or {}, "items": [{"word": m["word"], "n": k, "title": "", "points": m["points"], "text": "", "figures": []} for k, m in enumerate(marks, 1)]})
