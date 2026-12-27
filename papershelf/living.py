"""Shelves that fill themselves: a sentence such as "invoices of 2026 over 500 DT" becomes a rule, and the rule finds its files again each time."""
from __future__ import annotations

import datetime as dt
import json
import re
import secrets
import threading
from pathlib import Path

from . import vault
from .arabic import RTL
from .meaning import _key, words
from .search import COMMON, Index, fold

LOCK = threading.Lock()
# Everyday papers: the name of the shelf, the ideas that name it (from words.txt), and words that betray one without naming it.
SORTS = {"Invoices": ("invoice receipt", "kwh|electricity statement|electricity bill|montant total|total ttc|net a payer|a payer|amount due|total due|to pay|المبلغ الجملي|للدفع"), "Contracts": ("contract", "le prestataire|les parties|the parties|convention de stage|الطرف الأول|الطرف الثاني"),
         "Insurance": ("insurance", "police n|policy number|prime annuelle|premium"), "Bank": ("bank", "iban|solde|virement|balance|transfer|الرصيد|تحويل"), "Taxes": ("tax", "declaration annuelle|retenue a la source|tax return"),
         "Salary": ("salary", "net imposable|gross pay|net pay|cnss|الأجر الصافي"), "Health": ("medical doctor hospital prescription", "patient|mg/dl|mmol|g/l|analyses medicales|blood|cholesterol|glyc|تحاليل طبية|المريض"), "Exams": ("exam makeup quiz", "duree|bareme|documents non autorises|answer all"),
         "Certificates": ("degree", "atteste que|certifie que|certify that|يشهد|نشهد"), "Travel": ("flight ticket hotel passport trip", "boarding|embarquement|check-in|gate|réservation"), "Housing": ("rent apartment", "le bailleur|le locataire|tenant|المتسوغ"),
         "Meetings": ("meeting", "ordre du jour|agenda|present|procès-verbal|محضر"), "Job applications": ("cv", "experience professionnelle|work experience|skills|competences"), "Timetables": ("timetable calendar", "lundi mardi|monday tuesday|الاثنين الثلاثاء")}
KINDS = {"Research paper": "paper papers article articles بحث بحوث مقال مقالات", "Book": "book books livre livres كتاب كتب", "Course": "course courses cours lecture lectures درس دروس", "Slides": "slides presentation presentations diapos diaporama عرض عروض",
         "Exercises and exams": "exercises exercices td tp تمارين", "Data": "data données spreadsheet spreadsheets tableur بيانات", "Code": "code program programs programmes script scripts notebook notebooks برنامج برامج", "Picture": "picture pictures photo photos image images صورة صور",
         "Web page": "webpage webpages", "Archive": "zip zips archive archives", "Email": "email emails mail mails courriel courriels رسائل"}
TYPES = {"pdf": "pdf pdfs", "docx doc odt rtf": "word docx", "xlsx xls ods csv": "excel xlsx csv", "pptx ppt odp": "powerpoint pptx", "txt md": "txt"}
MONEY = {"TND": "dt tnd dinar dinars دينار دنانير د.ت", "EUR": "€ eur euro euros أورو", "USD": "$ usd dollar dollars دولار"}
MONTHS = [set(x.split()) for x in ("january janvier جانفي يناير", "february fevrier فيفري فبراير", "march mars مارس", "april avril أفريل ابريل أبريل", "may mai ماي مايو", "june juin جوان يونيو", "july juillet جويلية يوليو", "august aout أوت أغسطس", "september septembre سبتمبر", "october octobre أكتوبر", "november novembre نوفمبر", "december decembre ديسمبر")]
OVER = r"(?:over|above|more than|at least|from|since|after|>=?|plus de|depuis|apres|a partir de|منذ|superieure?s? a|au moins|au dessus de|dépassant|اكثر من|أكثر من|فوق|تفوق)"
UNDER = r"(?:under|below|less than|at most|before|until|<=?|moins de|sous|avant|jusqu'a|قبل|inferieure?s? a|au plus|اقل من|أقل من|تحت)"
SMALL = set("about on concerning sur concernant au sujet عن حول to of in the a an and with from all my me show every that is are on for les des le la du de d l et avec dans tous toutes mes ma mon que qui sont en au aux un une files file documents document fichier fichiers في من على مع كل ملفات ملف وثائق وثيقة التي".split())


def sorts_of(title: str, text: str) -> list[str]:
    """What sorts of everyday paper this is. The title counts most; a word found once deep in the text is not enough."""
    first = next((x for x in text.splitlines() if len(x.strip()) > 3), "")[:90]
    title += " " + first if not re.search(r"[^\W\d_]{4}", title) else ""
    w, head, body = words(), " " + " ".join(re.findall(r"[^\W_]+", _plain(title))) + " ", " " + " ".join(re.findall(r"[^\W_]+", _plain(text[:2500]))) + " "
    got = {}
    for name, (ideas, signs) in SORTS.items():
        n = 0.0
        said = {x for i in ideas.split() for x in [i, *w.like(i)]}
        for s in said:
            s = " ".join(re.findall(r"[^\W_]+", _plain(s)))
            if len(s) < 3 and s not in ("cv",) or s in LOOSE:
                continue
            n += 4 * bool(_has(head, s)) + min(2, _has(body, s))
        n += sum(4 if _plain(s) in head else 2 for s in signs.split("|") if _plain(s) in head + body)
        if n >= 4:
            got[name] = n
    top = max(got.values(), default=0)
    return [k for k, v in sorted(got.items(), key=lambda x: -x[1]) if v >= .6 * top][:2]


LOOSE = {"note", "notes", "account", "compte", "حساب", "location", "traitement", "contrôle", "controle", "test", "convention", "accord", "examination", "agenda", "analyse", "analysis", "bill", "break", "session", "أداء", "ضمان", "أجر", "حل", "voyage", "resume"}


LIKE = {"Invoices": "it reads like an invoice", "Contracts": "it reads like a contract", "Taxes": "it is about taxes", "Exams": "it reads like an exam", "Certificates": "it reads like a certificate", "Meetings": "it reads like the notes of a meeting", "Job applications": "it reads like a CV", "Timetables": "it reads like a timetable"}


def _plain(s):
    return fold(s).lower()


def _has(where, s):
    n = where.count(f" {s} ") + where.count(f" {s}s ")
    return n + (where.count(f" ال{s} ") + where.count(f" و{s} ") + where.count(f" لل{s} ") if RTL.search(s) else 0)


def understand(say: str, today: dt.date | None = None) -> dict:
    """The sentence as a rule. What was understood is said back in `chips`; the words that are left are searched for."""
    today = today or dt.date.today()
    say = say.strip()[:200]
    s = " " + _plain(say).replace("’", "'") + " "
    r: dict = {"say": say, "chips": []}

    def take(pat, group=0):
        nonlocal s
        m = re.search(pat, s)
        if m:
            s = s[:m.start()] + " " + s[m.end():]
        return m
    if m := take(r"\b(?:from|between|de|entre|من|بين)\s+((?:19|20)\d\d)\s+(?:to|and|a|et|الى|و)\s*((?:19|20)\d\d)\b"):
        r["since"], r["until"] = f"{m[1]}-01-01", f"{m[2]}-12-31"
        r["chips"].append(f"{m[1]} to {m[2]}")
    # an amount
    num = r"(\d[\d ., ]*\d|\d)"
    cur = "|".join(re.escape(_plain(x)) for v in MONEY.values() for x in sorted(v.split(), key=len, reverse=True))
    for k, pat in (("low", OVER), ("high", UNDER)):
        m = take(rf"{_plain(pat)}\s*({cur})?\s*{num}\s*({cur})?(?![\w])")
        if not m:
            continue
        v, c = _number(m[2]), m[1] or m[3] or ""
        if 1950 < v < 2100 and not c and v == int(v):               # "from 2024": a year, not an amount
            r["since" if k == "low" else "until"] = f"{int(v)}-01-01" if k == "low" else f"{int(v) - 1}-12-31"
            r["chips"].append(f"{'since' if k == 'low' else 'before'} {int(v)}")
            continue
        r[k] = v
        r["money"] = next((x for x, y in MONEY.items() if c and c in _plain(y).split()), r.get("money", ""))
        r["chips"].append(f"{'over' if k == 'low' else 'under'} {v:g} {r['money']}".strip())
    # a time
    m = take(r"\b(?:last|past|derniers?|dernieres?|اخر)\s+(\d+)\s+(days?|jours|weeks?|semaines|months?|mois|years?|ans|ايام|اشهر)\b")
    if m:
        days = int(m[1]) * {"d": 1, "j": 1, "w": 7, "s": 7, "m": 30, "y": 365, "a": 365}.get(m[2][0], 30)
        r["since"] = (today - dt.timedelta(days)).isoformat()
        r["recent"] = days
        r["chips"].append(f"last {days} days")
    for pat, days, name in ((r"\b(?:this week|cette semaine|هذا الاسبوع)\b", 7, "this week"), (r"\b(?:this month|ce mois(?:-ci)?|هذا الشهر)\b", 31, "this month"), (r"\b(?:today|aujourd'hui|اليوم)\b", 1, "today")):
        if take(pat):
            r["since"], r["recent"] = (today - dt.timedelta(days)).isoformat(), days
            r["chips"].append(name)
    if take(r"\b(?:this year|cette annee|هذه السنة|هذا العام)\b"):
        r["since"], r["until"] = f"{today.year}-01-01", f"{today.year}-12-31"
        r["chips"].append(str(today.year))
    if take(r"\b(?:last year|l'annee derniere|السنة الماضية)\b"):
        r["since"], r["until"] = f"{today.year - 1}-01-01", f"{today.year - 1}-12-31"
        r["chips"].append(str(today.year - 1))
    month = next((n for w in re.findall(r"[^\W\d_]+", s) for n, x in enumerate(MONTHS, 1) if w in {_plain(y) for y in x}), 0)
    years = sorted({int(y) for y in re.findall(r"(?<!\d)((?:19|20)\d\d)(?!\d)", s)})
    if years and "since" not in r and "until" not in r:
        r["since"], r["until"] = f"{years[0]}-01-01", f"{years[-1]}-12-31"
        r["chips"].append(f"{years[0]} to {years[-1]}" if len(years) > 1 else str(years[0]))
        s = re.sub(r"(?<!\d)(?:19|20)\d\d(?!\d)", " ", s)
    if month and len(years) < 2:
        y = years[0] if years else today.year if month <= today.month else today.year - 1
        end = dt.date(y + month // 12, month % 12 + 1, 1) - dt.timedelta(1)
        r["since"], r["until"] = f"{y}-{month:02}-01", end.isoformat()
        r["chips"] = [c for c in r["chips"] if c != str(y)] + [f"{dt.date(y, month, 1):%B} {y}"]
        s = re.sub("|".join(rf"\b{_plain(x)}\b" for x in MONTHS[month - 1]), " ", s)
    # a language
    for code, pat, name in (("ar", r"\b(?:in arabic|arabic|en arabe|arabes?|بالعربية|عربية|عربي)\b", "in Arabic"),):
        if take(pat):
            r["lang"] = code
            r["chips"].append(name)
    if m := take(r"\b(?:in|dans|في)\s+(?:the\s+|le\s+)?(?:folder|dossier|مجلد)\s+([^\s,]+)"):
        r["folder"] = m[1]
        r["chips"].append(f"folder {m[1]}")
    # a sort, a kind, a type of file, then what is left
    w, left = words(), []
    for i in w.ideas(s):
        k = _plain(i["say"])
        one = _key(i["say"])
        hit = next((n for n, (ideas, _) in SORTS.items() if any(one == _key(x) or one == _key(re.sub(r"^ال", "", x)) for idea in ideas.split() for x in [idea, *w.like(idea)])), None)
        kind = next((n for n, x in KINDS.items() if k in {_plain(y) for y in x.split()}), None)
        kind = kind or next((n for n in KINDS if _plain(n) == k), None)
        typ = next((t for t, x in TYPES.items() if k in x.split()), None)
        if hit and hit not in r.get("sorts", []) and not r.get("kinds"):
            r.setdefault("sorts", []).append(hit)
            r["chips"].insert(0, hit.lower())
        elif kind:
            r.setdefault("kinds", []).append(kind)
            r["chips"].insert(0, kind.lower())
        elif typ:
            r.setdefault("types", []).extend(typ.split())
            r["chips"].append(k.upper() if len(k) < 5 else k.capitalize())
        elif k not in SMALL and k not in COMMON and (len(k) > 1 or RTL.search(k)):
            left.append(i["say"])
    r["words"] = " ".join(left)
    if left:
        r["chips"].append(f"about “{r['words']}”")
    return r


def _number(s: str) -> float:
    s = re.sub(r"[\s ]", "", s)
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", s):
        return float(re.sub(r"[.,]", "", s))
    return float(re.sub(r"[.,](?=.*[.,])", "", s).replace(",", ".") or 0)


def fill(out: Path, rule: dict, papers: list, facts: dict) -> list[dict]:
    """[{id, why}] of the books that follow the rule, newest first."""
    near = None
    if rule.get("words"):
        with Index(out) as ix:
            rows = [r for r in ix.find(rule["words"]) if not r.get("some") and not r.get("near")]
            near = {r["id"]: "" for r in rows}
            for r in ix.meaning(rule["words"], set(near), out):
                near[r["id"]] = ", ".join(f"“{a}” is “{b}”" for a, b in r["why"])
    if rule.get("recent"):
        rule = {**rule, "since": (dt.date.today() - dt.timedelta(rule["recent"])).isoformat()}
    got = []
    for p in papers:
        if p.get("private") or p.get("edition_of") or near is not None and p["id"] not in near:
            continue
        f, why = facts.get(p["id"]) or {}, []
        if rule.get("sorts"):
            if not set(rule["sorts"]) & set(f.get("sorts") or []):
                continue
        if rule.get("kinds") and p["kind"] not in rule["kinds"] or rule.get("types") and p["file"].rsplit(".", 1)[-1].lower() not in rule["types"]:
            continue
        if rule.get("lang") == "ar" and not RTL.search(p["title"] + (p.get("abstract") or "")[:300]) or rule.get("folder") and rule["folder"] not in _plain(p["file"].rsplit("/", 1)[0]):
            continue
        day, how = when(p, f)
        if rule.get("recent"):
            day, how = max(day, (p.get("added") or "")[:10]), "came in"
        if rule.get("since") and day < rule["since"] or rule.get("until") and day > rule["until"]:
            continue
        if rule.get("low") is not None or rule.get("high") is not None:
            cash = [m for m in f.get("money") or [] if not rule.get("money") or m[1] == rule["money"]]
            cash = [m for m in cash if m[2]] or cash                     # the total counts, not each line of the invoice
            m = max(cash, key=lambda m: m[0], default=None)
            if not m or not rule.get("low", 0) <= m[0] <= rule.get("high", 1e18):
                continue
            why.append(f"{m[0]:,.2f} {m[1]}")
        if rule.get("since") or rule.get("until"):
            why.append(f"{how} {day}")
        if near and near[p["id"]]:
            why.append(near[p["id"]])
        got.append({"id": p["id"], "day": day, "why": ", ".join(why)})
    return sorted(got, key=lambda x: x["day"], reverse=True)


def when(p: dict, f: dict) -> tuple[str, str]:
    """The day a file speaks of: its own first date for everyday papers, its year, or the day it was changed."""
    if p.get("day"):
        return p["day"], "taken"
    days = [d for d in f.get("dates") or [] if not d[1]] or f.get("dates") or []
    if days and (f.get("sorts") or p["kind"] in ("Administrative", "Email")):
        return days[0][0], "dated"
    if p.get("year"):
        return f"{p['year']}-06-30", "of"
    return dt.date.fromtimestamp(p.get("changed") or 0).isoformat(), "changed"


class Living:
    """The shelves the reader keeps, in shelves.json."""

    def __init__(self, out: Path):
        self.out = Path(out)
        self.file = self.out / "shelves.json"
        self.seen = ("", {}, [])

    def _data(self):
        mark = tuple((self.out / "data" / n).stat().st_mtime_ns if (self.out / "data" / n).exists() else 0 for n in ("library.js", "facts.js")) + ((self.out / "user.json").stat().st_mtime_ns if (self.out / "user.json").exists() else 0,)
        if self.seen[0] != mark:
            from .spells import Room
            raw = (self.out / "data" / "facts.js").read_text(encoding="utf-8")
            self.seen = (mark, json.loads(raw[raw.index("=") + 1:].rstrip().rstrip(";"))["of"], Room(self.out).all)
        return self.seen[2], self.seen[1]

    def look(self, say: str) -> dict:
        rule = understand(say)
        useful = {k for k in rule if k not in ("say", "chips", "words")} or rule["words"]
        return {"rule": rule, "books": fill(self.out, rule, *self._data()) if useful else []}

    def all(self) -> list[dict]:
        papers, facts = self._data()
        return [{**s, "chips": (rule := understand(s["say"]))["chips"], "books": fill(self.out, rule, papers, facts)} for s in vault.load(self.file, [])]

    def keep(self, say: str, name: str = "") -> list:
        say = str(say).strip()[:200]
        if not say:
            raise ValueError("Say what the shelf should hold.")
        with LOCK:
            have = vault.load(self.file, [])
            if not any(s["say"] == say for s in have):
                have.append({"id": secrets.token_hex(4), "name": (str(name).strip() or say[:1].upper() + say[1:])[:80], "say": say})
            vault.save(self.file, have[:60])
        return self.all()

    def drop(self, sid: str) -> list:
        with LOCK:
            vault.save(self.file, [s for s in vault.load(self.file, []) if s["id"] != sid])
        return self.all()
