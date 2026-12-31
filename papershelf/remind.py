"""Reminders: the reader's own, and the dates that stand in the files. Windows shows them, at most one a day for the dates of the files, and none in the quiet hours."""
from __future__ import annotations

import datetime as dt
import json
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import vault
from .metadata import fold

LOCK = threading.Lock()
FIRST = {"on": True, "files": True, "days": True, "quiet": [21, 8], "ahead": 7}
AGAIN = {"": 0, "day": 1, "week": 7, "month": 30, "year": 365}


def load(out) -> dict:
    d = vault.shaped(vault.load(Path(out) / "reminders.json", {}), list=list, set=dict, told=dict, never=list)
    return {"list": [r for r in d.get("list", []) if isinstance(r, dict)], "set": {**FIRST, **(d.get("set") or {})}, "told": d.get("told") or {}, "never": d.get("never") or []}


def _save(out, d) -> None:
    vault.save(Path(out) / "reminders.json", d)


def _time(t: str) -> dt.datetime:
    return dt.datetime.fromisoformat(str(t)[:16])


def add(out, say: str, at: str, book="", again="", rid="") -> dict:
    say = " ".join(str(say or "").split())[:200]
    if not say:
        raise ValueError("Write what to remind you of.")
    try:
        when = _time(at)
    except ValueError:
        raise ValueError("Choose the day and the hour.") from None
    with LOCK:
        d = load(out)
        r = {"id": rid if re.fullmatch(r"[0-9a-f]{8}", rid or "") else secrets.token_hex(4), "say": say, "at": when.strftime("%Y-%m-%dT%H:%M"), "book": book if re.fullmatch(r"[0-9a-f]{12}", book or "") else "", "again": again if again in AGAIN else "", "on": when.day}
        d["list"] = [x for x in d["list"] if x["id"] != r["id"]] + [r]
        _save(out, d)
    return r


def _next(at: dt.datetime, again: str, on=0) -> dt.datetime:
    """The next time. on: the day of the month it was set for, which February may have cut."""
    if again in ("month", "year"):
        m = at.month + 1 if again == "month" else at.month
        y = at.year + (m > 12 or again == "year")
        m = (m - 1) % 12 + 1
        last = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(1)).day
        return at.replace(year=y, month=m, day=min(on or at.day, last))
    return at + dt.timedelta(AGAIN[again])


def done(out, rid: str, later="") -> None:
    """Finished, or not yet: it comes back after an hour, tomorrow or next week."""
    with LOCK:
        d, now = load(out), dt.datetime.now()
        for r in list(d["list"]):
            if r["id"] != rid:
                continue
            if later in ("hour", "day", "week"):
                at = now + dt.timedelta(hours=1) if later == "hour" else (now + dt.timedelta(1 if later == "day" else 7)).replace(hour=9, minute=0)
                r["at"] = at.strftime("%Y-%m-%dT%H:%M")
                r.pop("told", None)
            elif r["again"]:
                at = _next(_time(r["at"]), r["again"], r.get("on", 0))      # also when it is done before its day
                while at <= now:
                    at = _next(at, r["again"], r.get("on", 0))
                r["at"] = at.strftime("%Y-%m-%dT%H:%M")
                r.pop("told", None)
            else:
                d["list"].remove(r)
        _save(out, d)


def drop(out, rid: str) -> None:
    with LOCK:
        d = load(out)
        d["list"] = [r for r in d["list"] if r["id"] != rid]
        _save(out, d)


def never(out, key: str) -> None:
    """This date of this file is not worth a word again."""
    with LOCK:
        d = load(out)
        d["never"] = [*d["never"], str(key)[:80]][-2000:]
        _save(out, d)


def settings(out, change: dict) -> dict:
    with LOCK:
        d = load(out)
        for k in ("on", "files", "days"):
            if isinstance(change.get(k), bool):
                d["set"][k] = change[k]
        q = change.get("quiet")
        if isinstance(q, list) and len(q) == 2 and all(isinstance(x, int) and 0 <= x <= 23 for x in q):
            d["set"]["quiet"] = q
        if change.get("ahead") in (1, 3, 7, 14, 30):
            d["set"]["ahead"] = change["ahead"]
        _save(out, d)
    return d["set"]


READ: dict = {}


def _script(out, name):
    """A list of the library, read again only when it changed. It is looked at, never changed."""
    p = Path(out) / "data" / name
    old = READ.get(str(p))
    try:
        s = p.stat()
        mark = (s.st_mtime_ns, s.st_size)
        if old and old[0] == mark:
            return old[1]
        t = p.read_text(encoding="utf-8")
        d = json.loads(t[t.index("=") + 1:].rstrip().rstrip(";"))
    except PermissionError:                     # Windows does not let it be read in the moment it is replaced: the one before is good for that long
        return old[1] if old else {}
    except (OSError, ValueError):
        return {}
    READ.pop(str(p), None)
    READ[str(p)] = (mark, d)
    while len(READ) > 4:                        # one library is open at a time
        READ.pop(next(iter(READ)))
    return d


def dates(out, back=3, ahead=400) -> list[dict]:
    """The dates of the files that are an end or a limit, and the ones the reader set on a book."""
    today, rows, seen = dt.date.today(), [], set()
    low, high = (today - dt.timedelta(back)).isoformat(), (today + dt.timedelta(ahead)).isoformat()
    papers = {p["id"]: p for p in _script(out, "library.js").get("papers", [])}
    user = vault.load(Path(out) / "user.json", {})
    skip = set(load(out)["never"])
    for pid, p in papers.items():
        if p.get("private") or p.get("edition_of"):
            continue
        until = user.get(pid, {}).get("until")
        if until and low <= until <= high:
            rows.append({"day": until, "book": pid, "title": user[pid].get("title") or p["title"], "say": "", "own": True, "page": 1})
    for pid, f in (_script(out, "facts.js").get("of") or {}).items():
        p = papers.get(pid)
        if not p or p.get("private") or p.get("edition_of"):
            continue
        for d in f.get("dates", []):
            if d[1] == "ends" and low <= d[0] <= high:
                rows.append({"day": d[0], "book": pid, "title": user.get(pid, {}).get("title") or p["title"], "say": d[4], "own": False, "page": d[2]})
    from . import agenda
    words, held = (lambda t: {w for w in re.findall(r"[^\W\d_]{5,}", agenda.fold(t))}), {}
    for e in agenda.load(out)["events"]:
        held.setdefault(e["from"], []).append((e.get("book"), words(f"{e['say']} {e.get('set', '')} {e.get('also', '')}")))
    rows = [r for r in rows if r["own"] or not any(b == r["book"] or len(w & words(r["title"])) > 1 for b, w in held.get(r["day"], []))]      # it stands in the calendar already
    out_ = []
    for r in sorted(rows, key=lambda r: (r["day"], not r["own"])):
        r["key"] = f"{r['book']}:{r['day']}"
        if r["key"] not in seen and r["key"] not in skip:
            seen.add(r["key"])
            out_.append(r)
    return out_


def state(out) -> dict:
    d = load(out)
    now = dt.datetime.now().strftime("%Y-%m-%dT%H:%M")
    return {"list": sorted(d["list"], key=lambda r: r["at"]), "set": d["set"], "dates": dates(out), "due": [r["id"] for r in d["list"] if r["at"] <= now]}


def due(out, now: dt.datetime | None = None) -> list[dict]:
    """What has to be said now: [{title, text, go}]. What is returned is not returned again."""
    now = now or dt.datetime.now()
    with LOCK:
        d = load(out)
        s, rows, change = d["set"], [], False
        if not s["on"]:
            return []
        a, b = s["quiet"]
        quiet = a != b and (a <= now.hour < b if a < b else now.hour >= a or now.hour < b)
        for r in d["list"]:                     # the reader chose this hour, so it counts more than the quiet hours
            if r["at"] <= now.strftime("%Y-%m-%dT%H:%M") and r.get("told") != r["at"]:
                r["told"], change = r["at"], True
                late = now - _time(r["at"]) > dt.timedelta(hours=1)
                rows.append({"title": r["say"][:60], "text": ("While Papershelf was closed: " if late else "") + r["say"], "go": f"reminders/{r['id']}", "kind": "own", "late": late})
        today = now.date().isoformat()
        if s["files"] and not quiet and d["told"].get("day") != today:
            soon = [x for x in dates(out, 0, s["ahead"]) if d["told"].get(x["key"]) != _step(x["day"], today)]
            if soon:
                for x in soon:
                    d["told"][x["key"]] = _step(x["day"], today)
                d["told"]["day"], change = today, True
                first = soon[0]
                rows.append({"title": "A date in your files", "text": f"{first['title'][:90]}: {_when(first['day'], today)}" + (f", and {len(soon) - 1} more" if len(soon) > 1 else ""), "go": "reminders", "kind": "files"})
        if s["files"] and not quiet:            # a calendar that came, by mail or into a folder: said once
            from . import agenda
            papers = {p["id"]: p for p in _script(out, "library.js").get("papers", [])}
            new = next((w for w in agenda.waiting(out, _script(out, "facts.js").get("of") or {}, papers) if f"agenda-{w['book']}" not in d["told"]), None)
            if new:
                d["told"][f"agenda-{new['book']}"], change = today, True
                own = new.get("letter")
                rows.append({"title": "An invitation came" if own else "This file is a calendar", "text": (f"“{own['about'][:90]}”, {'/'.join(str(int(x)) for x in own['from'].split('-')[::-1])}{f', +{own[chr(110)] - 1}' if own['n'] > 1 else ''}" if own.get("about") else f"{new['title'][:90]} ({own['others']})") if own else f"{new['title'][:90]}: {new['n']} dates. Shall I mark them?", "go": f"calendar/from/{new['book']}", "kind": "calendar"})
        if s["days"] and not quiet:             # the calendar: in the evening before, and in the morning of the day
            from . import agenda
            for part, day, word in (("eve", (now.date() + dt.timedelta(1)).isoformat(), "Tomorrow") if now.hour >= 17 else ("morning", today, "Today"),):
                told = d["told"].get(f"calendar-{part}")
                said_ = told["ids"] if isinstance(told, dict) and told.get("day") == day else []
                l = sorted((e for e in agenda.load(out)["events"] if e["from"] == day and e["id"] not in said_), key=lambda e: e.get("time") or "")
                if part == "morning":           # what is already over is not announced
                    l = [e for e in l if not e.get("time") or e["time"] >= now.strftime("%H:%M")]
                if l:                           # a date that is marked later the same evening is told too
                    d["told"][f"calendar-{part}"], change = {"day": day, "ids": [*said_, *(e["id"] for e in l)]}, True
                    rows.append({"title": f"{word} in your calendar", "text": "; ".join(f"{e['time'] + ' ' if e.get('time') else ''}{e['say']}" for e in l[:3])[:180] + (f", and {len(l) - 3} more" if len(l) > 3 else ""), "go": f"calendar?day={day}", "kind": "calendar"})
        if change:
            keep = {k: v for k, v in d["told"].items() if k == "day" or k.startswith(("calendar-", "agenda-")) or k.rsplit(":", 1)[-1] >= (now.date() - dt.timedelta(30)).isoformat()}
            _save(out, {**d, "told": keep})
    return rows


def _away(day: str, today: str) -> int:
    return (dt.date.fromisoformat(day) - dt.date.fromisoformat(today)).days


def _step(day, today) -> str:
    """Said once when it comes near, and once more the day before."""
    return "last" if _away(day, today) <= 1 else "near"


def _when(day, today) -> str:
    n = _away(day, today)
    return "today" if n <= 0 else "tomorrow" if n == 1 else f"in {n} days"


# ---------- "remind me tomorrow at 9 to send the report" ----------
DAYS = {w: i for i, ws in enumerate(("monday lundi الاثنين", "tuesday mardi الثلاثاء", "wednesday mercredi الاربعاء", "thursday jeudi الخميس", "friday vendredi الجمعه", "saturday samedi السبت", "sunday dimanche الاحد")) for w in ws.split()}
MONTH = {w: i for i, ws in enumerate(("january janvier jan janv جانفي", "february fevrier feb fev فيفري", "march mars mar مارس", "april avril apr avr افريل", "may mai ماي", "june juin jun جوان", "july juillet jul juil جويليه", "august aout aug اوت", "september septembre sep sept سبتمبر", "october octobre oct اكتوبر", "november novembre nov نوفمبر", "december decembre dec ديسمبر"), 1) for w in ws.split()}
ASK = re.compile(r"^(?:please |can you |could you |s'?il te plait |peux[- ]tu |stp )?(?:remind me|rappelle[- ]?(?:moi|le moi)?|rappel|fais[- ]moi penser|n'?oublie pas de|ذكرني|فكرني)\b[\s,:]*")


def understand(text: str, now: dt.datetime | None = None) -> dict | None:
    """A sentence in English, French or Arabic as a reminder: {say, at, again}. None when it is not one."""
    now = now or dt.datetime.now()
    raw = " ".join(str(text).replace("’", "'").split())
    f = fold(raw)
    if len(f) != len(raw):                      # the words are cut out of the same places
        raw = raw.replace("œ", "oe").replace("æ", "ae")
        f = fold(raw)
    m = ASK.match(f)
    if not m:
        return None
    cut = [(0, m.end())]
    day, hour, again = None, None, ""

    def look(pat, at=0):
        x = re.compile(pat).search(f, m.end())
        if x:
            cut.append(x.span())
        return x
    n = {"one": 1, "a": 1, "an": 1, "une": 1, "un": 1, "two": 2, "deux": 2, "three": 3, "trois": 3}
    if x := look(r"\b(?:every|each|chaque|tous les|toutes les|كل)\s+(day|days|jours?|يوم|weeks?|semaines?|اسبوع|months?|mois|شهر|years?|ans?|annees?|سنه|عام)\b"):
        w = x[1]
        again = "day" if w in ("day", "days", "jour", "jours", "يوم") else "week" if w[:4] in ("week", "sema", "اسبو") else "month" if w[:4] in ("mont", "mois", "شهر") else "year"
        day = now.date()
    if x := look(rf"\b(?:every|each|chaque|tous les|كل)\s+({'|'.join(DAYS)})s?\b"):
        again, day = "week", now.date() + dt.timedelta((DAYS[x[1]] - now.weekday()) % 7)
    if x := look(r"(?:\bin|\bdans|بعد)\s+(\d+|one|an?|une?|two|deux|three|trois)\s*(minutes?|min|hours?|heures?|h|days?|jours?|weeks?|semaines?|months?|mois|دقيقه|دقائق|ساعه|ساعات|ايام|يوم|اسابيع|اسبوع|شهر)\b"):
        k, w = n.get(x[1]) or int(x[1]), x[2]
        if w[:3] in ("min", "دقي", "دقا"):
            return {"say": _rest(raw, cut), "at": (now + dt.timedelta(minutes=k)).strftime("%Y-%m-%dT%H:%M"), "again": ""}
        if w[0] == "h" or w[:3] == "ساع":
            return {"say": _rest(raw, cut), "at": (now + dt.timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M"), "again": ""}
        day = now.date() + dt.timedelta(k * (7 if w[:4] in ("week", "sema", "اسبو", "اساب") else 30 if w[:3] in ("mon", "moi", "شهر") else 1))
    elif x := look(r"\bday after tomorrow\b|\bapres[- ]demain\b|بعد غد"):
        day = now.date() + dt.timedelta(2)
    elif x := look(r"\btomorrow\b|\bdemain\b|غدا"):
        day = now.date() + dt.timedelta(1)
    elif x := look(r"\btoday\b|\baujourd'?hui\b|\btonight\b|\bce soir\b|اليوم|الليله"):
        day = now.date()
        hour = (20, 0) if x[0] in ("tonight", "ce soir", "الليله") else hour
    elif x := look(r"\bnext week\b|\bla semaine prochaine\b|الاسبوع القادم"):
        day = now.date() + dt.timedelta(7 - now.weekday())
    elif x := look(r"\b(\d{4})-(\d\d)-(\d\d)\b|\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2,4}))?\b"):
        y, mo, d = (int(x[1]), int(x[2]), int(x[3])) if x[1] else (int(x[6]) if x[6] else 0, int(x[5]), int(x[4]))
        day = _date(y + 2000 if 0 < y < 100 else y, mo, d, now)
    elif x := look(rf"(?:\ble |\bon |يوم )?(\d{{1,2}})(?:st|nd|rd|th|er)? (?:of )?({'|'.join(MONTH)})\b(?: (\d{{4}}))?"):
        day = _date(int(x[3] or 0), MONTH[x[2]], int(x[1]), now)
    elif x := look(rf"\b({'|'.join(sorted((w for w in MONTH if w.isascii()), key=len, reverse=True))}) (\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? (\d{{4}}))?"):
        day = _date(int(x[3] or 0), MONTH[x[1]], int(x[2]), now)
    elif not again and (x := look(rf"(?:\bon |\bnext |\bce |\ble |يوم )?({'|'.join(DAYS)})(?: prochain)?\b")):
        day = now.date() + dt.timedelta((DAYS[x[1]] - now.weekday()) % 7 or 7)
    if x := look(r"(?:\bat|\ba|@|الساعه|على)\s*(\d{1,2})(?:\s*[:h]\s*(\d{2})?)?\s*(am|pm|heures?|h|صباحا|مساء)?(?![\d/])|\b(\d{1,2})\s*(?:h|:)\s*(\d{2})?(?![\d/])|\b(\d{1,2})\s*(am|pm)\b"):
        hh, mm, part = int(x[1] or x[4] or x[6]), int(x[2] or x[5] or 0), x[3] or x[7] or ""
        hh += 12 if part in ("pm", "مساء") and hh < 12 else -12 if part == "am" and hh == 12 else 0
        if hh < 24 and mm < 60:
            hour = (hh, mm)
    elif x := look(r"\b(?:in the )?morning\b|\b(?:le |au )?matin\b|صباحا|\bnoon\b|\bmidi\b|\b(?:in the )?evening\b|\ble soir\b|مساء|\bafternoon\b|\bl?'?apres[- ]midi\b"):
        hour = (12, 0) if x[0] in ("noon", "midi") else (19, 0) if re.search("even|soir|مساء", x[0]) else (15, 0) if re.search("after|apres", x[0]) else (9, 0)
    if day is None and hour is None:
        return {"say": _rest(raw, cut), "at": "", "again": again}
    h = hour or (9, 0)
    at = dt.datetime.combine(day or now.date(), dt.time(*h))
    if at <= now:
        at = _next(at, again) if again else at + dt.timedelta(1) if day is None else dt.datetime.combine(at.date(), dt.time(min(23, now.hour + 1))) if hour is None and at.date() == now.date() else at
    return {"say": _rest(raw, cut), "at": at.strftime("%Y-%m-%dT%H:%M"), "again": again}


def _date(y, m, d, now) -> dt.date | None:
    try:
        day = dt.date(y or now.year, m, d)
    except ValueError:
        return None
    return day.replace(year=day.year + 1) if not y and day < now.date() and not (m == 2 and d == 29) else day


def _rest(raw, cut) -> str:
    out, at = "", 0
    for a, b in sorted(cut):
        out += " " + raw[at:max(at, a)]
        at = max(at, b)
    t = " ".join((out + " " + raw[at:]).split())
    t = re.sub(r"^(?:(?:to|that|about|of|de|d'|que|qu'|a|pour|au sujet de|ان|على|في|عند|بـ?|ب)\s+|d'|qu'|ب(?=ال|إ))+", "", t, flags=re.I)
    t = re.sub(r"\s+(?:at|on|in|le|la|à|a|dans|في)$", "", t.strip(" ,.;:-"), flags=re.I).strip(" ,.;:-")
    return t[:1].upper() + t[1:]


# ---------- the watch ----------
SAID = {"fr": {"A date in your files": "Une date dans vos fichiers", "Tomorrow in your calendar": "Demain dans votre calendrier", "Today in your calendar": "Aujourd’hui dans votre calendrier", "This file is a calendar": "Ce fichier est un calendrier", "An invitation came": "Une invitation est arrivée", ": {} dates. Shall I mark them?": " : {} dates. Je les note ?", "While Papershelf was closed: ": "Pendant que Papershelf était fermé : ", ": today": " : aujourd’hui", ": tomorrow": " : demain", ": in {} days": " : dans {} jours", ", and {} more": ", et {} autres", "This is how a reminder looks.": "Voici à quoi ressemble un rappel.", "A mail account needs a new key": "Un compte mail a besoin d’une nouvelle clé"},
        "ar": {"A date in your files": "تاريخ في ملفاتك", "Tomorrow in your calendar": "غدا في تقويمك", "Today in your calendar": "اليوم في تقويمك", "This file is a calendar": "هذا الملف رزنامة", "An invitation came": "وصلت دعوة", ": {} dates. Shall I mark them?": ": {} موعدًا. هل أسجّلها؟", "While Papershelf was closed: ": "عندما كان Papershelf مغلقا: ", ": today": ": اليوم", ": tomorrow": ": غدا", ": in {} days": ": بعد {} يوم", "This is how a reminder looks.": "هكذا يبدو التذكير.", "A mail account needs a new key": "حساب بريد يحتاج إلى مفتاح جديد"}}


def tongue(out) -> str:
    """The language that was chosen for the pages, or else the one of the computer."""
    import locale
    of = vault.load(Path(out) / "look.json", {}).get("lang")
    here = (locale.getlocale()[0] or "").lower()
    return of or next((c for c, names in (("fr", ("fr",)), ("ar", ("ar",))) if here.startswith(names)), "en")


def said(r: dict, lang: str) -> dict:
    """The same words in the language of the pages, for the notification of Windows. The pages translate their own."""
    of = SAID.get(lang)
    if not of:
        return r
    title, text = of.get(r["title"], r["title"]), r["text"]
    for a, b in of.items():
        at = re.escape(a).replace(re.escape("{}"), r"(\d+)")
        at = "^" + at if a[0].isalpha() else at + r"(?=$|, and \d)" if a[0] == ":" else at + "$"
        text = re.sub(at, lambda m: b.replace("{}", m[1]) if "{}" in b else b, text)
    return {**r, "title": title, "text": text}


class Bell:
    """Looks twice a minute whether something has to be said."""

    def __init__(self, out, tell, busy=lambda: False):
        self.busy = busy
        self.out, self.tell, self.end, self.fresh = Path(out), tell, threading.Event(), []
        self.asked = self.listed = 0

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def papers(self):
        """Once an hour: whether a followed subject has its turn. Each is asked for once a week."""
        if time.time() - self.asked < 3600:
            return
        self.asked = time.time()
        from . import scholar, works
        s = scholar.state(self.out)
        if s["weekly"] and s["follow"]:
            works.aside(self.out, "Looking for new papers", lambda step: scholar.ask(self.out))
        from . import hubs
        if hubs.state(self.out)["repos"]:       # programs whose new versions were asked for
            works.aside(self.out, "Looking for new versions of programs", lambda step: hubs.look(self.out))

    def references(self):
        """The list of references of one paper, the one that is being read first. It stops when nothing is left to look at."""
        if time.time() - self.listed < 60 or self.busy():       # what the reader asked for goes first
            return
        self.listed = time.time()
        from . import careful, works
        s = careful.state(self.out)
        if s["auto"] and time.time() > s["rest"] and (p := careful.turn(self.out)):
            works.aside(self.out, "Checking references", careful.go, self.out, about=p["title"])

    def _run(self):
        self.end.wait(8)                        # the start of the program comes first
        while not self.end.wait(25):
            try:
                rows = due(self.out)
            except Exception as e:              # a reminder must never stop the library
                print(f"The reminders could not be read: {type(e).__name__}: {e}", flush=True)
                self.end.wait(300)
                continue
            self.papers()
            self.references()
            for r in rows:
                self.fresh = [*self.fresh, {**r, "id": f"{time.time():.3f}"}][-20:]
                self.tell(r)


def shout(r: dict) -> None:
    """On a computer without the icon beside the clock."""
    if sys.platform.startswith("linux"):
        try:
            subprocess.Popen(["notify-send", "-a", "Papershelf", r["title"], r["text"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
    elif sys.platform == "darwin":
        q = lambda s: json.dumps(s, ensure_ascii=False)
        try:
            subprocess.Popen(["osascript", "-e", f"display notification {q(r['text'])} with title {q(r['title'])}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
