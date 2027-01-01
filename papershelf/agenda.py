"""The reader's own calendar, and the dates that a file such as a school calendar or an exam plan holds.

A file is only read. Its dates enter the calendar when the reader says which ones.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import secrets
import threading
from pathlib import Path

from . import vault
from .metadata import fold

LOCK = threading.RLock()
MOST = 5000
MONTH = {m: n for n, names in enumerate((("janvier", "january", "janv", "jan", "جانفي", "يناير"), ("fevrier", "february", "fevr", "fev", "feb", "فيفري", "فبراير"), ("mars", "march", "mar", "مارس"), ("avril", "april", "avr", "apr", "افريل", "ابريل"),
         ("mai", "may", "ماي", "مايو"), ("juin", "june", "jun", "جوان", "يونيو"), ("juillet", "july", "juil", "jul", "جويليه", "يوليو"), ("aout", "august", "aug", "اوت", "اغسطس"), ("septembre", "september", "sept", "sep", "سبتمبر"),
         ("octobre", "october", "oct", "اكتوبر"), ("novembre", "november", "nov", "نوفمبر"), ("decembre", "december", "dec", "ديسمبر")), 1) for m in names}
DAY = {d: n for n, names in enumerate((("lundi", "monday", "lun", "mon", "الاثنين", "الاثنان"), ("mardi", "tuesday", "tue", "الثلاثاء"), ("mercredi", "wednesday", "mer", "wed", "الاربعاء"), ("jeudi", "thursday", "jeu", "thu", "الخميس"),
       ("vendredi", "friday", "ven", "fri", "الجمعه"), ("samedi", "saturday", "sam", "sat", "السبت"), ("dimanche", "sunday", "dim", "sun", "الاحد"))) for d in names}
_M = "|".join(sorted(map(re.escape, MONTH), key=len, reverse=True))
_D = "|".join(sorted(map(re.escape, DAY), key=len, reverse=True))
FULL = re.compile(rf"(?<![\d/.-])(?:(20\d\d)\s?[-/.]\s?(\d{{1,2}})\s?[-/.]\s?(\d{{1,2}})|(\d{{1,2}})\s?[-/.]\s?(\d{{1,2}})\s?[-/.]\s?(20\d\d)|(\d{{1,2}})(?:er|st|nd|rd|th)?\.? (?:of )?({_M})\b\.?,?(?: (20\d\d))?|({_M})\.? (\d{{1,2}})(?:st|nd|rd|th)?\b,?(?: (20\d\d))?)(?![\d/])")
TIME = re.compile(r"(?<![\d/:.,])([01]?\d|2[0-3])\s?(?:[:h]\s?([0-5]\d)|h)(?![\d/])")
ALONE = re.compile(r"(?<![\d/:.-])(\d{1,2})(?=\s*(?:,|و|et|and|&|-|au|to|الي)\s*(?:\d{1,2}\s*(?:,|و|et|and|&|-|au|to|الي)\s*)*(?:20\d\d|\d{1,2}\s?[/ ]))")
YEARS = re.compile(r"(?<!\d)(20\d\d)\s?[-/–]\s?(20\d\d)(?!\d)")
WORDS = re.compile(r"\b(calendrier|planning|emploi du temps|dates importantes|calendar|schedule|timetable|important dates|programme des)\b|روزنامه|رزنامه|جدول (?:الاوقات|الامتحانات|الاختبارات)|مواعيد")
WHAT = re.compile(r"^(module|matiere|objet|sujet|epreuve|evenement|activite|intitule|designation|subject|event|course|title|activity|topic|description|موضوع|الموضوع|الماده|المقياس|الحدث|النشاط|البيان)s?\b")
WHO = re.compile(r"^(responsable|enseignant|surveillant|professeur|prof|intervenant|teacher|speaker|supervisor|lecturer|الاستاذ|المسؤول|المراقب|المدرس)s?\b")
WHERE = re.compile(r"^(salle|lieu|local|amphi|room|place|location|venue|القاعه|المكان)s?\b")
NATURE = re.compile(r"^(nature|type|kind|session|النوع|الصنف)s?\b")
MONEY = re.compile(r"\b(debit|credit|solde|montant|balance|amount|prix|price|total|ttc)\b|المبلغ|الرصيد")


# ---------- the days in a few words ----------
def _date(y, m, d) -> dt.date | None:
    try:
        return dt.date(int(y), int(m), int(d))
    except (ValueError, TypeError):
        return None


def _full(m, years, weekday) -> dt.date | None:
    g = m.groups()
    if g[0]:
        return _date(g[0], g[1], g[2])
    if g[3]:
        return _date(g[5], g[4], g[3])
    d, mo, y = (g[6], MONTH[g[7]], g[8]) if g[6] else (g[10], MONTH[g[9]], g[11])
    if y:
        return _date(y, mo, d)
    if not years:
        return None
    first = _date(years[0] if mo >= 8 or len(years) == 1 else years[-1], mo, d)
    if weekday is not None and first and first.weekday() != weekday:        # the name of the day decides between the years
        return next((x for y in sorted({*years}) if (x := _date(y, mo, d)) and x.weekday() == weekday), first)
    return first


def days(text: str, years=()) -> tuple[list[dt.date], bool]:
    """(days, is it a stretch from the first to the last?)."""
    t = " ".join(fold(text).replace("—", "-").replace("–", "-").replace("ـ", "").split())
    dates, last = list(FULL.finditer(t)), 0
    got, spots = [], []
    for m in dates:                             # "du lundi 21 décembre au mardi 5 janvier": each name of a day belongs to the date right behind it
        w = re.search(rf"(?<!\w)({_D})\b[^\d]{{0,12}}$", t[last:m.start()]) or len(dates) == 1 and re.search(rf"^[^\d]{{0,12}}?(?<!\w)({_D})\b", t[m.end():])
        last = m.end()
        d = _full(m, years, DAY[w[1]] if w else None)
        if d:
            got.append(d)
            spots.append(m)
    if not got:
        return [], False
    if len(got) == 1:                           # 15 و 2027/01/16: the days before it are in the same month
        m, last = spots[0], got[0]
        head = t[:m.start()]
        before = re.search(r"((?:\d{1,2}\s*(?:,|و|et|and|&|-|au|to|الي)\s*)+)$", head)
        if before:
            span = bool(re.search(r"-|au|to|الي", before[1]))
            more = [x for n in re.findall(r"\d{1,2}", before[1]) if (x := _date(last.year, last.month, n)) and x < last]
            return sorted({*more, last}), span and len(more) == 1
        return got, False
    between = t[spots[0].end():spots[1].start()]
    span = len(got) == 2 and bool(re.fullmatch(r"[\s:]*(?:-+|au|to|until|till|jusqu.?au|الي|حتي|->|→)[\s:]*(?:le )?", between) or re.search(r"\b(du|from)\b|(?<!\w)من(?!\w)", t[:spots[0].start()]))
    return got if span else sorted(set(got)), span


def hours(text: str) -> tuple[str, str]:
    l = [f"{int(a):02d}:{b or '00'}" for a, b in TIME.findall(fold(text))]
    return (l[0], l[1]) if len(l) > 1 and l[1] > l[0] else (l[0], "") if l else ("", "")


# ---------- the dates of one file ----------
# Words that school calendars are made of. A word read from a scan that is one letter away from exactly one of them is that word.
KNOWN = """انتهاء انطلاق بداية نهاية اختتام افتتاح الدروس دروس درس الدرس السداسي السداسية الأول الأولى الثاني الثانية الثالث الثالثة امتحانات الامتحانات امتحان الاختبارات اختبارات فروض الفروض فرض المراقبة مراقبة التدارك دورة الدورة الرئيسية فترة الفترة المراجعة مراجعة
المداولات مداولات التصريح والتصريح التصريحات النتائج بالنتائج بنتائج نتائج الأقسام للأقسام أقسام النهائية نهائية النهائي السنوات للسنوات سنوات السنة سنة للسداسي للسداسية لامتحانات للامتحانات لدورة مناقشة المناقشة مناقشات مشاريع المشاريع مشروع ختم الختم الجامعية الجامعي عطلة العطلة الشتاء الربيع الصيف
الخريف المراحل للمراحل التحضيرية المندمجة وتكوين تكوين المهندسين إجازة وماجستير ماجستير الترسيم التسجيل إيداع آخر أجل ملفات الملفات المترشحين اجتماع مجلس""".split()
_flat = lambda w: re.sub("[أإآ]", "ا", w).replace("ى", "ي").replace("ـ", "")


def _near(a: str, b: str) -> bool:
    """One letter changed, missing or too many."""
    if abs(len(a) - len(b)) > 1 or a == b:
        return False
    n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[n + 1:] == b[n + 1:] or a[n:] == b[n + 1:] or a[n + 1:] == b[n:]


def mended(text: str) -> str:
    flat = {_flat(w): w for w in KNOWN}

    def one(m):
        w = _flat(m[0])
        if len(w) < 4 or w in flat:
            return flat.get(w, m[0])
        near = [k for k in flat if len(k) > 3 and _near(w, k)]
        return flat[near[0]] if len(near) == 1 else m[0]
    return re.sub(r"[\u0621-\u064a]+", one, text)


def _years(text: str, day=None) -> list[int]:
    m = YEARS.search(text or "")
    if m:
        a, b = sorted((int(m[1]), int(m[2])))
        if b - a <= 1:
            return [a, b]
    one = re.findall(r"(?<![\d/.-])(20\d\d)(?![\d/.-])", text or "")
    return [int(one[0])] if one else [day.year] if day else []


def _group(lines: list[str]) -> str:
    """What stands between the title of a page and its table, such as a class."""
    short = [x for x in lines if 2 <= len(x) <= 40 and not FULL.search(fold(x)) and re.search(r"\w", x)]
    return next((x for x in reversed(short) if re.fullmatch(r"[A-Z0-9][A-Z0-9 _.\-/]{1,24}", x)), "")


def _heads(row) -> dict:
    out = {}
    for n, c in enumerate(row):
        t = fold(c or "").strip(" :")
        for k, p in (("what", WHAT), ("who", WHO), ("where", WHERE), ("nature", NATURE)):
            if p.search(t):
                out.setdefault(k, n)
    return out


def read(meta: dict, passages: list, raw=None) -> dict | None:
    """The dates of a file that is a calendar, or of the invitations in it."""
    return _calendar(meta, passages, raw) or letters(meta, passages)


def _calendar(meta: dict, passages: list, raw=None) -> dict | None:
    """The dates of a file, when it is a calendar. passages: text.json of the book. raw(page): its lines as they stand in the PDF, for pages whose heading was left out as a repetition."""
    if meta.get("private") or meta.get("kind") in ("Research paper", "Book", "Code", "Notebook"):
        return None
    tables = [t for t in meta.get("items") or [] if t.get("kind") == "table" and t.get("rows")]
    by_page: dict = {}
    for p in passages:
        by_page.setdefault(p.get("p", 1), []).extend(x[4] for x in p.get("l") or [])
    everything = " ".join([meta.get("title") or "", *(x for l in by_page.values() for x in l[:12])])
    named = bool(WORDS.search(fold(f"{meta.get('title')} {meta.get('file')} {' '.join(by_page.get(1, [])[:10])}")))
    years, out, seen, heads = _years(everything, dt.date.today()), [], set(), {}

    def keep(text, when, clock, page, who="", where="", nature="", group=""):
        ds, span = days(when, years)
        if not ds or not re.search(r"\w{2}", text or ""):
            return
        a, b, odd = ds[0], ds[-1], ""
        if span and b < a or span and (b - a).days > 200:            # the first year of a stretch is often the slip of a hand
            x = _date(b.year, a.month, a.day)
            if x and x <= b and (b - x).days <= 200:
                a, odd = x, "The file says another year. The dates around it say this one."
            else:
                span, a = False, min(a, b)
                b = a
        t, e = hours(clock)
        text = " ".join(text.split())[:200]
        if meta.get("scanned"):
            text = mended(text)
        runs = [(a, b)]
        if not span and not odd:                # 15 and 16 January are one stretch, 3 and 9 January are two days
            runs = []
            for d in ds:
                if runs and (d - runs[-1][1]).days == 1:
                    runs[-1] = (runs[-1][0], d)
                else:
                    runs.append((d, d))
        for d in runs:
            k = (d[0], d[1], fold(text), t, group)
            if k not in seen:
                seen.add(k)
                out.append({"say": text, "from": d[0].isoformat(), "to": d[1].isoformat(), "time": t, "end": e, **{n: v for n, v in (("who", who), ("where", where), ("nature", nature), ("group", group), ("odd", odd)) if v}, "page": page})
    for t in tables:
        rows, group = t["rows"], _group(by_page.get(t.get("page")) or []) or _group(raw(t.get("page", 1)) if raw and by_page else [])
        first = _heads(rows[0])
        head = first or (heads.get(len(rows[0])) or {})
        if first:
            heads[len(rows[0])] = first
            if MONEY.search(fold(" ".join(c or "" for c in rows[0]))):
                continue
        last = ""
        for r in rows[1:] if first else rows:
            r = [c or "" for c in r]
            when = [n for n, c in enumerate(r) if days(c, years)[0] and len(re.sub(r"[\d\W]", "", c)) < 40]
            clock = next((c for n, c in enumerate(r) if hours(c)[0]), "")
            if not when and last and clock:     # a merged cell: the day stands in the row above
                when, day = [], last
            elif when:
                day = last = r[when[0]]
            else:
                continue
            get = lambda k: " ".join(r[head[k]].split()) if head.get(k, 99) < len(r) and head[k] not in when else ""
            rest = [c for n, c in enumerate(r) if n not in when and c != clock and n not in (head.get("who"), head.get("where"), head.get("nature")) and re.search(r"[^\W\d]{2}", c)]
            keep(get("what") or max(rest, key=len, default=""), day, clock, t.get("page", 1), get("who"), get("where"), get("nature"), group)
    if len(out) < 4:                            # a list without a table: one day and its words on a line
        for page, lines in by_page.items():
            for x in lines:
                f = fold(x)
                m = FULL.search(f)
                if m and len(x) < 200:
                    words = re.sub(r"\s+", " ", FULL.sub(" ", TIME.sub(" ", f)))
                    if len(re.sub(r"[\W\d]", "", words)) > 5:
                        a, b = m.span()
                        keep(re.sub(rf"^\W*(?:{_D})?\W+|\W+$", "", (x[:a] if a > len(x) - b else x[b:]) if len(f) == len(x) else words, flags=re.I) or words, x, x, page)
    if len(out) < 4 or not named and len(out) < 6:
        return None
    later = sum(e["to"] >= (dt.date.fromtimestamp(meta["changed"]) if meta.get("changed") else dt.date.today()).isoformat() for e in out)
    if not named and later < .6 * len(out):     # a list of days that are over is a record, not a calendar
        return None
    out.sort(key=lambda e: (e["from"], e["time"], e.get("group", "")))
    return {"events": out[:3000], "groups": sorted({e["group"] for e in out if e.get("group")}), "from": out[0]["from"], "to": max(e["to"] for e in out)}


# ---------- invitations: a letter, or a file with one letter for each person ----------
INVITE = re.compile(r"(?<!\w)(?:لل|ال|و)?دعوه(?!\w)|دعوتكم|ندعوكم|استدعاء|\b(?:invitations?|convocations?|convoque[es]*|(?:vous |de vous |to )(?:inviter?|convier)|invite you|(?:are|is|cordially) (?:hereby )?invited|vous (?:etes|sont) (?:cordialement )?(?:invite|convie)[es]*|(?:avez ete|etes|have been) (?:designe|nomme|affecte|charge|convoque|appointed|assigned)\w*)\b|تم (?:تعيينكم|تكليفكم)|تكليفكم ب")
TO = re.compile(r"^\W*(?:(?:الي|الى) (?:السيده?|الاستاذه?|الدكتوره?|الانسه)|(?:a |a l.attention de )?(?:monsieur|madame|mademoiselle|m\.|mr\.?|mme\.?|mlle\.?|dr\.?|pr\.?)(?:\s?[,/]\s?(?:monsieur|madame|mr\.?|mme\.?|mlle\.?|m\.))*(?= ?:| )|(?:dear|to:?) (?:mr\.?|mrs\.?|ms\.?|dr\.?|prof\.?|professor)?)\s*:?\s*(.{3,60})")
ABOUT = re.compile(r"^\W*(?:الموضوع|objet|subject|object|re)\s*:\s*(.{6,})")
SIGNED = re.compile(r"^\W*(?:[^\W\d]+[ '-]?){0,4}\W*(?:\b(?:le|on)|في)\b\W*\d{1,4}\W[^\W_]+\W\d{1,4}\W*$")      # “Tunis, le 3/2/2026”: the day it was written
PLACE = re.compile(r"(?<!\w)(?:في|ب)?\s?((?:كليه|المعهد|معهد|قاعه|مدرج|مقر|جامعه|نزل)\s[^.,،؛:]{3,60})|\b((?:salle|amphi(?:theatre)?|faculte|institut|siege|hotel|room|hall|faculty|institute|building)\b[^.,;:]{2,60})")
HOUR = {h: n for n, l in enumerate((("الواحده",), ("الثانيه",), ("الثالثه",), ("الرابعه",), ("الخامسه",), ("السادسه",), ("السابعه",), ("الثامنه",), ("التاسعه",), ("العاشره",), ("الحاديه عشره",), ("الثانيه عشره",)), 1) for h in l}
SAIDHOUR = re.compile(rf"(?:الساعه )?({'|'.join(sorted(HOUR, key=len, reverse=True))})(?: (والنصف|والربع))?\s*(صباحا|مساء|بعد الزوال|زوالا|ظهرا)")


def _clock(t: str) -> tuple[str, str]:
    """The hours of a letter, in figures or in Arabic words."""
    l = []
    for h, part, half in SAIDHOUR.findall(t):
        n = HOUR[h] + (12 if half in ("مساء", "بعد الزوال", "زوالا") and HOUR[h] < 12 else 0)
        l.append(f"{n:02d}:{ {'والنصف': '30', 'والربع': '15'}.get(part, '00')}")
    return (l[0], l[1] if len(l) > 1 and l[1] > l[0] else "") if l else hours(t)


def letters(meta: dict, passages: list) -> dict | None:
    if meta.get("private") or meta.get("kind") in ("Research paper", "Book", "Code", "Notebook", "Data", "Course", "Slides"):
        return None
    pages: dict = {}
    for x in meta.get("sections") or []:
        pages.setdefault(x.get("p", 1), []).append((x.get("y") or 0, x["t"]))
    for p in passages:
        for x in p.get("l") or []:
            pages.setdefault(p.get("p", 1), []).append((x[1], x[4]))
    tables: dict = {}
    for t in meta.get("items") or []:
        if t.get("kind") == "table" and t.get("rows"):
            tables.setdefault(t.get("page", 1), []).append(t["rows"])
    out, n, topics, clocks = [], 0, {}, {}
    sent = dt.date.fromtimestamp(meta["changed"]) if meta.get("changed") else dt.date.today()
    for page in sorted(pages):
        lines = list(dict.fromkeys(t for _, t in sorted(pages[page], key=lambda r: r[0])))
        flat = [" ".join(fold(t).replace("ـ", "").split()) for t in lines]
        if not any(INVITE.search(f) for f in flat):
            continue
        n += 1
        to = next((m for f in flat[:14] if (m := TO.search(f)) and re.search(r"[^\W\d]{2}", m[1])), None)
        to = to if to and not re.search(r"\b(?:honneur|informer|vous|plaisir|inform|pleased)\b", to[1]) else None
        raw = next((t for t, f in zip(lines, flat) if to and f == to.string), "")
        who = re.sub(r"^[\s\W_]+|[\s\d\W_]+$", "", " ".join(raw.split()[-len(to[1].split()):]))[:60] if raw else ""
        about = next((re.sub(r"^\W*[^:]{2,9}:\s*", "", t) for t, f in zip(lines, flat) if ABOUT.search(f)), "") or next((t for t, f in zip(lines, flat) if INVITE.search(f)), "")
        about = re.sub(r"\s*(?:بعنوان السنة.*|بعنوان$)", "", " ".join(about.split()))[:140]
        topics[about] = topics.get(about, 0) + 1
        clock = next((c for f in flat if (c := _clock(f))[0]), ("", ""))
        clocks[clock] = clocks.get(clock, 0) + 1
        spot = next((m for f in flat if _clock(f)[0] and (m := PLACE.search(f))), None) or next((m for f in flat if days(f)[0] and (m := PLACE.search(f))), None)
        where = ""
        if spot:
            t = lines[flat.index(spot.string)] if spot.string in flat else spot.string
            k = spot.start(1) if spot[1] else spot.start(2)
            a, z = len(spot.string[:k].split()), len((spot[1] or spot[2]).split())
            where = " ".join(t.replace("ـ", "").split()[a:a + z]).strip(" .,،؛:")
        got = []
        for k, (t, f) in enumerate(zip(lines, flat)):
            if k < 5 and not INVITE.search(f) or YEARS.search(f) or SIGNED.match(f):
                continue
            ds, span = days(f, [sent.year, sent.year + 1])
            ds = [d for d in ds if d >= sent and (d - sent).days < 500]
            if not ds:
                continue
            label = re.sub(r"^\W+|[\W]+$|\s*(?:يوم|le|on)\W*$", "", re.sub(r"\s*:.*$", "", t)) if ":" in t[:40] and FULL.search(f) and f.index(":") < FULL.search(f).start() else ""
            c = _clock(f) if _clock(f)[0] else clock
            for a, b in ([(ds[0], ds[-1])] if span else [(d, d) for d in ds]):
                got.append({"say": label if len(label) < 40 else "", "about": about, "from": a.isoformat(), "to": b.isoformat(), "time": c[0], "end": c[1], **({"who": who} if who else {}), **({"where": where} if where else {}), "page": page})
        if not got:                             # its days stand in a table: one line for each
            year = _years(" ".join(lines), sent)
            for r in (r for t in tables.get(page, ()) for r in t):
                r = [c or "" for c in r]
                ds = next((d for c in r if (d := days(c, year)[0])), [])
                if not ds or ds[0] < sent:
                    continue
                c = _clock(" ".join(x for x in r if not days(x, year)[0]))
                rest = next((x for x in r if re.search(r"[^\W\d_]{2}", x) and not days(x, year)[0] and not hours(x)[0]), "")
                got.append({"say": " ".join(rest.split())[:60], "about": about, "from": ds[0].isoformat(), "to": ds[-1].isoformat(), "time": c[0], "end": c[1], **({"who": who} if who else {}), **({"where": where} if where else {}), "page": page})
        have = {(e["from"], e.get("who"), e["time"]) for e in out}
        out += [e for e in got[:60] if (e["from"], e.get("who"), e["time"]) not in have]
    if not out or n < .5 * len(pages) and len(pages) > 3:
        return None
    most = max(topics, key=topics.get)           # the same letter for many people: the subject as most of them were read
    usual = max(clocks, key=clocks.get)
    for e in out:
        a = e.pop("about")
        a = most if topics[most] > 2 and len({*a.split()} & {*most.split()}) > .5 * len(most.split()) else a
        e["say"] = f"{e['say']}: {a}" if e["say"] else a
        if topics[most] > 2 and usual[1] and usual[1] == e["time"] and not e["end"]:      # the first hour was not read on this page
            e["time"], e["end"] = usual
    return {"events": sorted(out, key=lambda e: (e["page"], e["from"]))[:3000], "groups": [], "from": min(e["from"] for e in out), "to": max(e["to"] for e in out), "letters": n}


def short(meta: dict, passages: list, file=None) -> dict | None:
    """What the pages need to know without reading the file again."""
    a = read(meta, passages, _lines(file) if file else None)
    if not a:
        return None
    got = {"n": len(a["events"]), "from": a["from"], "to": a["to"]}
    if a.get("letters"):                        # to whom, on which page, and how many days
        to: dict = {}
        for e in a["events"]:
            to.setdefault((e.get("who", ""), e["page"], e["say"].split(": ")[-1][:110]), []).append(e["from"])
        got["to_whom"] = [[w, p, len(d), min(d), max(d), s] for (w, p, s), d in list(to.items())[:400]]
    return got


# ---------- whose lines are these ----------
SOUND = {**dict(zip("ابتثجحخدذرزسشصضطظعغفقكلمنهوي", ["", "b", "t", "t", "j", "h", "h", "d", "d", "r", "z", "s", "s", "s", "d", "t", "d", "", "g", "f", "k", "k", "l", "m", "n", "h", "", ""])), "ڨ": "g", "پ": "b", "ڤ": "v", "ة": "", "ء": "", "ئ": "", "ؤ": "", "ى": ""}
LATIN = [("ch", "s"), ("sh", "s"), ("kh", "h"), ("gh", "g"), ("dh", "d"), ("th", "t"), ("ou", ""), ("ph", "f"), ("dj", "j"), ("tch", "s"), ("q", "k"), ("c", "k"), ("x", "ks"), ("w", ""), ("y", ""), ("v", "f"), ("p", "b")]


def sound(w: str) -> str:
    """The consonants of a name, the same for its Arabic and its Latin spelling: Jabnoun and جبنون are jbnn."""
    w = fold(w)
    if re.search(r"[\u0621-\u064a]", w):
        w = "".join(SOUND.get(c, "") for c in re.sub(r"^ال(?=\w{3})", "", w))
    else:
        w = re.sub(r"(.)\1", r"\1", w)       # a doubled letter is written once in Arabic
        for a, b in LATIN:
            w = w.replace(a, b)
        w = re.sub(r"[aeiou\W\d]", "", w)
    return re.sub(r"(?<=\w\w)h$", "", w)


def same(name: str, text: str) -> bool:
    """Is this person named in the text? In any order, and across the Arabic and the Latin script. Two words of the name have to agree there."""
    want = [w for w in re.findall(r"\w+", fold(name or "")) if len(w) > 1]
    have = re.findall(r"\w+", fold(text or ""))
    if want and all(w in have for w in want):
        return True
    far = bool(re.search(r"[\u0621-\u064a]", name or "")) != bool(re.search(r"[\u0621-\u064a]", text or ""))
    a, b = [x for w in want if len(x := sound(w)) > 1], {x for w in have if len(x := sound(w)) > 1}
    return far and len(want) > 1 and len(a) > 1 and all(x in b for x in a)


def of(events: list[dict], name) -> list[int]:
    """The lines that carry this name, or one of these, in any order, with or without accents, and in either script."""
    for x in [name] if isinstance(name, str) else name:
        if got := [n for n, e in enumerate(events) if x and same(x, f"{e.get('who', '')} {e['say']}")]:
            return got
    return []


def mine(people: list[str], names: list[str]) -> list[int]:
    """Which of these people is the reader. When only his first name is known, it counts if a single one has it."""
    texts = people
    for name in names:
        if len(re.findall(r"\w+", name or "")) > 1 and (got := [n for n, t in enumerate(texts) if same(name, t)]):
            return got
    for name in names:
        w = re.findall(r"\w+", name or "")
        if len(w) == 1 and len(s := sound(w[0])) > 1:
            got = [n for n, t in enumerate(texts) if any(sound(x) == s and len(x) > 2 for x in re.findall(r"[^\W\d_]+", t))]
            if got and len({fold(texts[n]) for n in got}) == 1:
                return got
    return []


def names(out) -> list[str]:
    """What the reader is called: as he wrote it for forms, and as his mail addresses say it."""
    from . import forms, post
    d = forms.me(out)["facts"]
    l = [d.get("name") or "", " ".join(d.get(k) or "" for k in ("first", "last")).strip()]
    for a in post.state(out)["accounts"]:
        w = [x for x in re.split(r"[\W\d_]+", str(a.get("address") or "").split("@")[0]) if len(x) > 2]
        l.append(" ".join(w) if len(w) > 1 else "")
    return [x for x in dict.fromkeys(l) if x]


# ---------- the calendar of the reader ----------
def load(out) -> dict:
    d = vault.shaped(vault.load(Path(out) / "calendar.json", {}), events=list, said=dict)
    return {**{k: d[k] for k in ("mail", "told", "no") if k in d}, "events": [e for e in d.get("events", []) if isinstance(e, dict) and e.get("from")], "said": d.get("said", {})}


def _save(out, d) -> None:
    vault.save(Path(out) / "calendar.json", d)


def _clean(e: dict) -> dict:
    a, b = _iso(e.get("from")), _iso(e.get("to") or e.get("from"))
    say = " ".join(str(e.get("say") or "").split())[:200]
    if not a or not say:
        raise ValueError("Write what it is, and on which day.")
    b = b if b and b >= a else a
    t = lambda v: v if re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", str(v or "")) else ""
    more = {k: " ".join(str(e[k]).split())[:120] for k in ("who", "where", "nature", "group", "set", "also") if e.get(k)}
    if re.fullmatch(r"[0-9a-f]{12}", str(e.get("book") or "")):
        more["book"] = e["book"]
    if e.get("page"):
        more["page"] = int(e["page"])
    more |= {k: int(e[k]) for k in ("mail", "heard") if isinstance(e.get(k), int)}
    return {"say": say, "from": a, "to": b, "time": t(e.get("time")), "end": t(e.get("end")) if t(e.get("time")) else "", **more}


def _iso(v) -> str:
    try:
        return dt.date.fromisoformat(str(v)).isoformat()
    except ValueError:
        return ""


def _key(e) -> tuple:
    return e["from"], e["to"], e.get("time", ""), fold(e["say"]), e.get("group", "")


def add(out, events: list[dict]) -> int:
    """Puts events in the calendar. What is there already is not put twice. Returns how many are new."""
    new = [_clean(e) for e in events[:3000]]
    with LOCK:
        d = load(out)
        have = {_key(e) for e in d["events"]}
        fresh = []
        for e in new:
            if _key(e) not in have:
                have.add(_key(e))
                fresh.append({"id": secrets.token_hex(5), **e})
        if len(d["events"]) + len(fresh) > MOST:
            raise ValueError("The calendar is full. Take old dates out first.")
        d["events"] += fresh
        _save(out, d)
    return len(fresh)


def change(out, i: str, e: dict) -> None:
    e = _clean(e)
    with LOCK:
        d = load(out)
        if not any(x["id"] == i for x in d["events"]):
            raise ValueError("This date is no longer in the calendar.")
        d["events"] = [{"id": i, **{k: v for k, v in x.items() if k in ("book", "page", "set", "group", "who", "nature", "mail", "heard", "also")}, **e} if x["id"] == i else x for x in d["events"]]
        _save(out, d)


def drop(out, ids=(), book="") -> list[dict]:
    """Takes events out, and gives them back so that this can be undone."""
    with LOCK:
        d = load(out)
        gone = [e for e in d["events"] if e["id"] in ids or book and e.get("book") == book]
        if any(e.get("mail") and not e.get("book") for e in gone):      # taken out by the reader: the reminder of next week does not bring it back
            from .appoint import _words
            d["no"] = [*d.get("no", []), *(f"{e['from']}|{' '.join(sorted(_words(re.sub(r'^[^:]{3,30}: ', '', e['say']))))}" for e in gone if e.get("mail"))][-300:]
        d["events"] = [e for e in d["events"] if e not in gone]
        _save(out, d)
    return gone


def back(out, events: list[dict]) -> None:
    with LOCK:
        d = load(out)
        have = {e["id"] for e in d["events"]}
        d["events"] += [{"id": str(e["id"])[:20], **_clean(e)} for e in events[:3000] if e.get("id") and e["id"] not in have]
        _save(out, d)


def answer(out, book: str, say: str) -> None:
    """The reader looked at the dates of this file, or does not want them."""
    with LOCK:
        d = load(out)
        d["said"][book] = say
        _save(out, d)


# ---------- the dates of a book, for the page where they are chosen ----------
def _lines(file: Path | None):
    """The lines of one page of the PDF of a book."""
    import pypdfium2 as pdfium
    memo: dict = {}

    def get(n):
        if n not in memo:
            memo[n] = []
            try:
                with pdfium.PdfDocument(str(file)) as pdf:
                    memo.update({k + 1: [x.strip() for x in pdf[k].get_textpage().get_text_range().splitlines()][:14] for k in range(min(len(pdf), 200))})
            except Exception:                   # without them the class is not named, nothing else is lost
                pass
        return memo.get(n, [])
    return get


def of_book(out, pid: str, name="", file: Path | None = None) -> dict:
    folder = Path(out) / "papers" / pid
    try:
        m = json.loads((folder / "meta.json").read_text(encoding="utf-8"))["meta"]
        a = read(m, json.loads((folder / "text.json").read_text(encoding="utf-8")), _lines(file))
    except (OSError, ValueError, KeyError):
        a = None
    if not a:
        raise ValueError("No list of dates was found in this file.")
    have = {_key(e) for e in load(out)["events"]}
    for e in a["events"]:
        if _key(_clean(e)) in have:
            e["in"] = True
    who = [e.get("who", "") for e in a["events"]] if a.get("letters") else None
    for n in (own := mine(who, [name, *names(out)]) if who else of(a["events"], [name, *names(out)])):
        a["events"][n]["me"] = True
    return {**a, "mine": own, "name": name, "title": m["title"], "book": pid}


def waiting(out, facts: dict, papers: dict) -> list[dict]:
    """Calendars among the files whose dates were neither marked nor refused, and that still have days to come."""
    d, today = load(out), dt.date.today().isoformat()
    used = {e.get("book") for e in d["events"]}
    rows = [{"book": i, "title": papers[i]["title"], "added": papers[i].get("added") or "", **f["agenda"]} for i, f in facts.items() if f.get("agenda") and i in papers and i not in d["said"] and i not in used and f["agenda"]["to"] >= today and not papers[i].get("private")]
    if any("to_whom" in r for r in rows):
        me = names(out)
        for r in rows:
            if l := r.pop("to_whom", None):
                at = mine([x[0] for x in l], me)
                own = l[at[0]] if at else l[0] if len({x[0] for x in l}) == 1 else None
                r["letter"] = {"page": own[1], "n": own[2], "from": own[3], "about": own[5], "you": bool(at)} if own else {"others": len({x[1] for x in l}), "named": bool(me)}
        words = lambda t: {w for w in re.findall(r"[^\W\d_]{5,}", fold(t))}
        have = [(e["from"], words(f"{e['say']} {e.get('set', '')} {e.get('also', '')}"), e.get("set") or e.get("book")) for e in d["events"]]
        rows = [r for r in rows if not ((l := r.get("letter")) and l.get("from") and any(day == l["from"] and len(w & words(l["about"])) > 1 and sum(s == s2 for _, _, s2 in have) >= l["n"] for day, w, s in have))]      # the same invitation in another file: its days stand there already
    return sorted(rows, key=lambda r: str(r["added"]), reverse=True)


def told(w: dict) -> tuple[str, str]:
    """What waits, in one sentence, and what can be done with it."""
    l, t = w.get("letter"), w["title"][:80]
    if not l:
        return f"“{t}” is a calendar with {w['n']} dates.", "Shall I mark them in your calendar? You choose which ones."
    if l.get("others"):
        return f"“{t}” holds {l['others']} invitations for different people.", "Your name was not read in them. Look for yours." if l["named"] else "Tell me your name under “What she knows about you”, and I find yours."
    d = dt.date.fromisoformat(l["from"])
    when = f"{d.day}/{d.month}/{d.year}"
    return (f"An invitation for you: “{l['about'][:100]}”." if l["you"] else f"An invitation: “{l['about'][:100]}”."), f"{l['n']} dates, the first on {when}, page {l['page']}. Shall I mark them?" if l["n"] > 1 else f"On {when}, page {l['page']}. Shall I mark it?"


SAME = [{"training", "formation", "formations", "workshop", "workshops", "atelier", "ateliers", "seminaire", "seminaires", "seminar", "تكوين", "ورشه", "ورشات"}, {"exam", "exams", "examen", "examens", "test", "tests", "devoir", "epreuve", "epreuves", "امتحان", "امتحانات", "اختبار", "فرض", "فروض"}, {"holiday", "holidays", "vacation", "break", "vacances", "conge", "عطله"}, {"winter", "hiver", "الشتاء"},
        {"class", "classes", "course", "courses", "cours", "lesson", "lessons", "دروس", "الدروس"}, {"meeting", "reunion", "اجتماع"}, {"defense", "defence", "soutenance", "soutenances", "مناقشه"}, {"spring", "printemps", "الربيع"}]
IDLE = set("when is are s was quand est sont a c ce que qu متى متي the a an of in on for my our your next le la les l des du de d mon ma mes nos prochain prochaine prochains في من ال my start starts end begin begins finish commence finit".split())


def find(out, text: str) -> list[dict]:
    """The dates of the calendar that these words speak of, those to come first."""
    cut = lambda t: {w[2:] if re.match(r"ال[\u0600-\u06ff]{3}", w) else w for w in re.findall(r"[\w+#]+", fold(t))}
    want = [next(({x[2:] if x.startswith("ال") else x for x in s} for s in SAME if w in {x[2:] if x.startswith("ال") else x for x in s}), {w}) for w in cut(text) - IDLE]
    if not want:
        return []
    today, rows = dt.date.today().isoformat(), []
    for e in load(out)["events"]:
        have = cut(" ".join(str(e.get(k, "")) for k in ("say", "also", "nature", "group", "who", "set", "where")))
        hit = sum(any(x in have or len(x) > 4 and any(y.startswith(x) or x.startswith(y) and len(y) > 4 for y in have) for x in s) for s in want)
        if hit == len(want) or hit >= 2 and hit >= .66 * len(want):
            rows.append((-hit, e["to"] < today, e["from"], e.get("time", ""), e))
    return [r[4] for r in sorted(rows, key=lambda r: r[:4])][:12]


def kind(text: str) -> bool:
    """Whether these words name a thing that stands in calendars: an exam, a holiday, a meeting."""
    return any(set(re.findall(r"\w+", fold(text))) & s for s in SAME)


def said(text: str) -> dict | None:
    """ "Put the exam on my calendar on 12 January at 9" as an event; None without a day."""
    from . import mine, remind
    t = " ".join(str(text).replace("’", "'").strip(" .!?").split())
    t = re.sub(r"^(?:please |can you |could you |peux[- ]tu |s'il te pla[iî]t )?(?:add|put|mark|write|note|save|ajoute[rz]?|mets|mettre|marque[rz]?|inscris|note[rz]?|[أا]ضف|ضع|س[جّ]+ل)\s+", "", t, flags=re.I)
    words = t.split()
    k = next((i for i in range(len(words) - 1, 0, -1) if mine.mend(fold(words[i].split("'")[-1].strip(",.;"))) in mine.CAL), 0)
    if not k:
        return None
    j = k                                       # "on my calendar", "dans le calendrier", "في تقويمي"
    while j > 1 and fold(words[j - 1]) in {"my", "the", "our", "mon", "le", "notre", "to", "on", "in", "into", "dans", "sur", "a", "في", "الى", "على"}:
        j -= 1
    rest = " ".join(words[:j] + words[k + 1:])
    r = remind.understand("remind me to " + rest)
    if not r or not r["at"] or not r["say"] or not mine.span(" ".join(re.sub(r"[^\w\s/.]+", " ", fold(rest)).split())) and not re.search(r"\d[/.-]\d|\b(?:in|dans) \w+ (?:day|week|jour|semaine)|بعد", fold(rest)):
        return None
    hour = re.search(r"\d\s*(?:h\b|h\d|:\d|am\b|pm\b|heures?)|\b(?:at|a) \d|noon|midi|الساعه|morning|matin|evening|soir|afternoon|apres midi", fold(rest))
    return {"say": r["say"][:1].upper() + r["say"][1:], "from": r["at"][:10], "time": r["at"][11:16] if hour else ""}


def between(out, a: str, b: str) -> list[dict]:
    return sorted((e for e in load(out)["events"] if e["from"] <= b and e["to"] >= a), key=lambda e: (e["from"], e.get("time") or ""))


# ---------- for the calendar of a phone ----------
def ics(events: list[dict]) -> bytes:
    esc = lambda t: re.sub(r"([,;\\])", r"\\\1", str(t)).replace("\n", " ")
    now, out = f"{dt.datetime.now():%Y%m%dT%H%M%S}", ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Papershelf//EN"]
    for e in events:
        a, b = e["from"].replace("-", ""), dt.date.fromisoformat(e["to"])
        out += ["BEGIN:VEVENT", f"UID:{e['id']}@papershelf", f"DTSTAMP:{now}"]
        if e.get("time"):
            end = e.get("end") or f"{min(23, int(e['time'][:2]) + 1):02d}:{e['time'][3:]}"
            out += [f"DTSTART:{a}T{e['time'].replace(':', '')}00", f"DTEND:{b:%Y%m%d}T{end.replace(':', '')}00"]
        else:
            out += [f"DTSTART;VALUE=DATE:{a}", f"DTEND;VALUE=DATE:{b + dt.timedelta(1):%Y%m%d}"]
        more = ". ".join(str(e[k]) for k in ("nature", "group", "who") if e.get(k))
        out += [f"SUMMARY:{esc(e['say'])}", *([f"LOCATION:{esc(e['where'])}"] if e.get("where") else []), *([f"DESCRIPTION:{esc(more)}"] if more else []), "END:VEVENT"]
    lines = []
    for x in [*out, "END:VCALENDAR"]:           # the format allows 75 bytes a line
        b = x.encode()
        while len(b) > 73:
            k = 73
            while b[k] & 0xC0 == 0x80:
                k -= 1
            lines.append(b[:k])
            b = b" " + b[k:]
        lines.append(b)
    return b"\r\n".join(lines) + b"\r\n"
