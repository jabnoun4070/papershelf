"""Appointments that stand in the words of a mail: “Dates : 7 janvier, 22 janvier et 5 février 2027. Lieu : …. Horaire : de 9h00 à 14h00”.

New days go into the calendar. When a day stands there already, a newer mail about the same thing changes its hours and its place, and what was there before is kept, so that the reader can take the change back.
"""
from __future__ import annotations

import datetime as dt
import json
import re

from . import agenda
from .contacts import _flat
from .metadata import fold
from .sorter import fresh_part

L = r"^\W*"
DATES = re.compile(L + r"(?:dates?|jours?|journees?|days?|when|quand|التواريخ|التاريخ|المواعيد|الموعد|الايام)\s*:\s*(.+)$")
EACH = re.compile(L + r"((?:seminaire|seance|session|atelier|journee|workshop|partie|module|reunion|examen|cours|day|part|meeting|الورشه|الحصه|اليوم|الجلسه)\s*(?:n ?[°o]?\s*)?\w{0,8})\s*:\s*(.+)$")
WHERE = re.compile(L + r"(?:lieu|salle|endroit|place|venue|location|where|room|adresse|المكان|القاعه)\s*:\s*(.+)$")
HOUR = re.compile(L + r"(?:horaires?|heures?|time|hours?|creneau|a partir de|التوقيت|الساعه|الوقت)\s*:?\s*(.+)$")
OFF = re.compile(r"\b(?:annul\w*|cancel\w*|reporte\w*|postponed|ajourne\w*)\b|تاجيل|الغاء|مؤجل")
SMALL = set("de la le les des du et en au aux un une of the and in to for a an gentil rappel reminder fwd invitation groupe cohorte group mail annee universitaire universite monastir formation training".split())


def _words(t: str) -> set:
    return {w[:6] for w in re.findall(r"[^\W\d_]{4,}", _flat(t.replace("_", " "))) if w not in SMALL}


def read(subj: str, text: str, at: float) -> dict | None:
    """{say, days, time, end, where, names}, or nothing when no line says a day under its own name."""
    now = max(dt.date.fromtimestamp(at), dt.date.today())
    lines = [re.sub(r"[*_]{1,2}(?=\S)|(?<=\S)[*_]{1,2}", "", x).strip() for x in fresh_part(text or "")[:12_000].splitlines()]
    lines = [x for x in lines if x and len(x) < 240]
    if OFF.search(_flat(subj or "")):
        return None
    head = {k for n, x in enumerate(lines) if re.match(r"\W*(?:de|from|von|من|objet|subject|to|a|à|envoye|sent|cc)\s*:", _flat(x)) for k in range(n - 3, n + 4)}      # the head of a mail that was sent on has a date of its own
    years = [int(y) for y in re.findall(r"\b(20\d\d)\b", " ".join(lines))] or [now.year]
    days, names, where, hour = [], {}, "", ("", "")
    for n, x in enumerate(lines):
        if n in head:
            continue
        f = " ".join(fold(x).split())
        raw = lambda m: x.split(":", 1)[1].strip(" .;") if ":" in x else x
        if (m := WHERE.match(f)) and not where and ":" in x:
            where = raw(m)[:120]
        elif m := DATES.match(f):
            own = [int(y) for y in re.findall(r"\b(20\d\d)\b", x)]
            days += agenda.days(m[1], own[-1:] or years[:1])[0]
            hour = hour if hour[0] else agenda.hours(m[1])
        elif (m := EACH.match(f)) and (l := agenda.days(m[2], years[:1])[0]):
            days += l[:1]
            names[l[0].isoformat()] = x.split(":", 1)[0].strip(" -•·*")
            hour = hour if hour[0] else agenda.hours(m[2])
        elif (m := HOUR.match(f)) and not hour[0]:
            hour = agenda.hours(m[1])
    days = sorted({d for d in days if now <= d <= now + dt.timedelta(400)})
    if not days or not (hour[0] or where) or len(days) > 20:
        return None
    say = " ".join(re.sub(r"^(?:\s*(?:re|fwd?|tr|rv|gentil rappel|rappel|reminder|invitation)\s*:)+\s*", "", (subj or "").replace("_", " "), flags=re.I).split())
    return {"say": say[:160] or "…", "days": [d.isoformat() for d in days], "time": hour[0], "end": hour[1], "where": where, "names": names}


def _same(p: dict, events: list[dict]) -> dict:
    """{day: the event of the calendar that is meant}."""
    here = {d: [e for e in events if e["from"] == d == e.get("to", d)] for d in p["days"]}
    got: dict = {}
    sets: dict = {}
    for d, l in here.items():                   # several days of one row of dates are the same row
        for e in l:
            sets.setdefault(e.get("book") or e.get("set") or e.get("mail") or "", {}).setdefault(d, e)
    k = max(sets, key=lambda k: len(sets[k]), default=None)
    if k is not None and len(sets[k]) > 1 and len(sets[k]) >= .6 * len(p["days"]):
        got = sets[k]
    for d, l in here.items():
        if d not in got and (e := next((e for e in l if len(_words(p["say"]) & _words(f"{e['say']} {e.get('set', '')}")) > 1), None)):
            got[d] = e
    return got


def heard(out, m: dict) -> dict:
    """What one mail changes in the calendar: {new: n, changed: [ids]}. m: id, at, subj, text, name."""
    p = read(m["subj"], m["text"], m["at"])
    if not p:
        return {}
    with agenda.LOCK:
        d = agenda.load(out)
        no = set(d.get("no", []))
        same, new, changed = _same(p, d["events"]), [], []
        for day in p["days"]:
            e = same.get(day)
            if e is None:
                key = f"{day}|{' '.join(sorted(_words(p['say'])))}"
                if key not in no:
                    new.append({"id": agenda.secrets.token_hex(5), **agenda._clean({"say": (f"{p['names'][day]}: " if p["names"].get(day) else "") + p["say"], "from": day, "time": p["time"], "end": p["end"], "where": p["where"], "mail": m["id"], "heard": int(m["at"])})})
                continue
            if m["at"] <= (e.get("heard") or 0) or f"{e['id']}-{m['id']}" in no:
                continue
            now = {k: p[k] for k in ("time", "end", "where") if p[k] and p[k] != e.get(k, "")}
            if p["time"] and not p["end"] and p["time"] == e.get("time"):
                now.pop("end", None)
            if set(now) == {"where"} and e.get("where") and (_words(p["where"]) <= _words(e["where"]) or not p["time"] and len(e["where"]) >= len(p["where"])):      # it says less than what is known
                now = {}
            e["heard"] = int(m["at"])
            if len(_words(p["say"]) & _words(e["say"])) < 2:      # an invitation in Arabic and its reminder in French: found by both names
                e["also"] = p["say"][:120]
            if now:
                e["was"] = {**{k: e.get(k, "") for k in now}, "mail": m["id"], "at": int(m["at"])}
                e.update(now)
                e["mail"] = m["id"]
                changed.append(e["id"])
        if new and len(d["events"]) + len(new) <= agenda.MOST:
            d["events"] += new
        else:
            new = []
        if new or changed:
            t = f"{p['time']}–{p['end']}" if p["end"] else p["time"]
            old = next((e["was"] for e in d["events"] if e["id"] in changed), {})
            d["told"] = [{"mail": m["id"], "at": int(m["at"]), "say": p["say"][:110], "new": len(new), "changed": len(changed), "time": t, "old": f"{old.get('time') or (e_ := next(e for e in d['events'] if e['id'] in changed)).get('time', '')}–{old['end']}" if changed and old.get("end") else old.get("time", "") if changed else "", "where": p["where"], "day": p["days"][0]}, *d.get("told", [])][:20]
        agenda._save(out, d)
    return {"new": len(new), "changed": changed}


def back(out, i: str) -> dict:
    """The reader takes a change of a mail back, or takes out what a mail had put in."""
    with agenda.LOCK:
        d = agenda.load(out)
        e = next((e for e in d["events"] if e["id"] == i), None)
        if not e or not e.get("was"):
            raise ValueError("This date is no longer in the calendar.")
        w = e.pop("was")
        d["no"] = [*d.get("no", []), f"{i}-{w['mail']}"][-300:]
        for k in ("time", "end", "where"):
            if k in w:
                e[k] = w[k]
        agenda._save(out, d)
    return e


def look(out) -> int:
    """The mails that came since the last time. The first time those of two months are read, the oldest first, so that the newest word holds."""
    from . import post
    if not post.any_(out):
        return 0
    with agenda.LOCK:
        d = agenda.load(out)
    n, last = 0, int(d.get("mail") or 0)
    with post.store(out) as db:
        top = db.execute("SELECT max(id) FROM msg").fetchone()[0] or 0
        if top <= last:
            return 0
        rows = [dict(r) for r in db.execute("SELECT id, at, subj, name, addr, text, kind FROM msg WHERE mine=0 AND away=0 AND id>? AND kind IN ('work','personal') AND at>? ORDER BY at", (last, dt.datetime.now().timestamp() - 62 * 86400))]
        asked = {r[0] for r in db.execute("SELECT msg FROM hint WHERE meet=1")}
    for m in rows:
        if m["id"] in asked:                    # an invitation with a calendar file has its own way
            continue
        try:
            r = heard(out, m)
            n += r.get("new", 0) + len(r.get("changed", []))
        except (ValueError, KeyError, TypeError) as e:      # one odd mail does not stop the others
            print(f"The days of a mail could not be read: {type(e).__name__}", flush=True)
    with agenda.LOCK:
        d = agenda.load(out)
        d["mail"] = top
        agenda._save(out, d)
    return n


def news(out) -> list[dict]:
    """For Warqa: what the last mails changed in the calendar."""
    today, rows, seen = dt.date.today().isoformat(), [], set()
    for t in agenda.load(out).get("told", [])[:4]:
        if t["day"] < today or t["day"] in seen:
            continue
        seen.add(t["day"])
        n, one = t["changed"], t["changed"] == 1
        if not n and not t["new"]:
            continue
        if not n:
            what = "I put a day of a mail in your calendar." if t["new"] == 1 else f"I put {t['new']} days of a mail in your calendar."
        elif t["old"] and t["old"] != t["time"]:
            what = f"The hours of a day in your calendar changed: {t['time']} instead of {t['old']}." if one else f"The hours of {n} days in your calendar changed: {t['time']} instead of {t['old']}."
        else:
            what = f"A mail changed a day in your calendar: {t['time'] or t['where']}." if one else f"A mail changed {n} days in your calendar: {t['time'] or t['where']}."
        rows.append({"key": f"moved-{t['mail']}", "kind": "agenda", "icon": "calendar", "say": what, "why": ", ".join(x for x in (t["say"], t["where"]) if x), "act": ["Open the calendar", f"calendar?day={t['day']}"], "one": json.dumps(t["mail"])})
    return rows
