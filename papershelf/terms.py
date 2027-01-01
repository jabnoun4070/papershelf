"""Things that hold for one term only: who teaches what, in which semester of which academic year; the class of a student; the chairs of one conference.

A plan of exams of the first semester 2026/27 says nothing about the second one, and nothing about the year after. So every subject keeps the terms in which it was read.
What comes back each year is said once; the rest stands term by term.
"""
from __future__ import annotations

import datetime as dt
import re

from .contacts import AR, _flat

YEARS = re.compile(r"(?<!\d)(20\d\d)\s?[-–/\\]\s?(20\d\d|\d\d)(?!\d)")
FIRST = re.compile(r"\b(?:premier|1 ?er|first|1st) (?:semestre|semester|term)\b|\b(?:s|sem|semestre|semester)[ ._-]?(?:1|3|5|i)\b(?![./]\d)|(?:السداسي|السداسيه|الثلاثي|الفصل) (?:ال)?اول")
SECOND = re.compile(r"\b(?:deuxieme|second|seconde|2 ?eme|2 ?nd|2 ?e) (?:semestre|semester|term)\b|\b(?:s|sem|semestre|semester)[ ._-]?(?:2|4|6|ii)\b(?![./]\d)|(?:السداسي|السداسيه|الثلاثي|الفصل) (?:ال)?ثاني")


def at(day: dt.date, exam=False) -> tuple[int, int]:
    """The academic year (by its first year) and the semester of a day. Exams of the first semester go on into February."""
    y = day.year if day.month > 8 else day.year - 1
    return y, 1 if day.month > 8 or day.month < (3 if exam else 2) else 2


def today() -> tuple[int, int]:
    return at(dt.date.today())


def of(text: str, days=(), made: float = 0) -> list | None:
    """[year, semester] of a plan or of an exam: from its own words, else from its days. The semester is 0 when nothing says it."""
    f = _flat(text or "")
    a, b = bool(FIRST.search(f)), bool(SECOND.search(f))
    if re.search(r"\b(?:premier|1 ?er) ?[/|-] ?(?:deux|2)", f):      # a model with both, and nobody has chosen yet
        a = b = True
    s = 1 if a and not b else 2 if b and not a else 0
    y = 0
    if m := YEARS.search(f):
        n = int(m[2]) if len(m[2]) == 4 else int(m[1]) // 100 * 100 + int(m[2])
        y = int(m[1]) if n == int(m[1]) + 1 else 0
    first = next((d for x in days if (d := _day(x))), None)
    if first:
        ey, es = at(first, exam=True)
        y, s = y or ey, s or es
    if not y and made and s:
        y = at(dt.date.fromtimestamp(made))[0]
    return [y, s] if y else None


def _day(x) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(x)[:10])
    except ValueError:
        return None


def ends(post: str, more: str, last: float, student: bool) -> tuple[float, str]:
    """(the day on which a post ends by itself, the time that it names): ING3 INFO holds until the summer, “ACIIDS 2027 Chair” until the end of 2027."""
    if student and re.search(r"\d", post):
        y = at(dt.date.fromtimestamp(last))[0]
        return dt.datetime(y + 1, 9, 1).timestamp(), label(y)
    if (m := re.findall(r"(?<!\d)(20\d\d)(?!\d)", f"{post} {more}")) and re.search(r"\b(?:chairs?|chairman|chairwoman|chairperson|committee|comite|organi[sz]\w+)\b", _flat(f"{post} {more}")):
        return dt.datetime(int(max(m)) + 1, 1, 1).timestamp(), max(m)
    return 0, ""


def label(y: int, s: int = 0, T=None) -> str:
    """2026/27, semester 1."""
    t = f"{y}/{(y + 1) % 100:02d}"
    return t if not s else t + (T(f", semester {s}", f", semestre {s}", f"، السداسي {('الأول', 'الثاني')[s - 1]}") if T else f" S{s}")


# ---------- what somebody teaches ----------
def split(t: str) -> tuple[str, str]:
    """Programmation C++ (MP1_GL): the subject and the class."""
    m = re.match(r"(.*\S)\s*\(([^()]{2,24})\)$", t)
    return (m[1], m[2]) if m and re.search(r"\d|_", m[2]) else (t, "")


def alike(a: str, b: str) -> bool:
    """System Modeling & Simulation is Modélisation et simulation de systèmes; Analyse 1 is not Analyse 2."""
    x, y = _flat(a), _flat(b)
    if x == y:
        return True
    if sorted(re.findall(r"\d+|\b(?:i|ii|iii|iv)\b", x)) != sorted(re.findall(r"\d+|\b(?:i|ii|iii|iv)\b", y)):
        return False
    small = {"et", "de", "des", "du", "la", "le", "les", "en", "a", "au", "aux", "of", "the", "and", "for", "in", "to", "l", "d"}
    p, q = ([w[:5] for w in re.findall(r"[\w+#]+", t) if w not in small and not w.isdigit()] for t in (x, y))
    p, q = sorted((p, q), key=len)
    return bool(p) and len(p) == len(q) and len({*p} & {*q}) >= max(1, len(set(p)) - (len(p) > 3))


def plan(does: list, now=None) -> dict:
    """What one person teaches, term by term: {terms, rows, keep, new, gone, cur}. does: [{t, terms: [[year, semester, source, page]]}]."""
    cur, rows = now or today(), []
    for x in does:
        t, k = split(x["t"])
        r = next((r for r in rows if alike(r["t"], t)), None)
        if not r:
            rows.append(r := {"t": t, "at": []})
        for y, s, src, p in x.get("terms", []):
            if not any(a[:2] == [y, s] and a[4] == k for a in r["at"]):
                r["at"].append([y, s, src, p, k])
    for r in rows:
        r["at"].sort(key=lambda a: (-a[0], -a[1], a[4]))
    terms = sorted({(a[0], a[1]) for r in rows for a in r["at"]}, reverse=True)
    out = {"cur": list(cur), "terms": [list(t) for t in terms], "rows": [r for r in rows if r["at"]], "keep": [], "new": [], "gone": []}
    for s in (1, 2, 0):
        ys = sorted({y for y, q in terms if q == s}, reverse=True)
        if len(ys) < 2:
            continue
        for r in out["rows"]:
            mine = [y for y in ys if any(a[0] == y and a[1] == s for a in r["at"])]
            if len(mine) > 1 and mine[0] == ys[0]:          # without a gap from the newest year back
                n = next((i for i, y in enumerate(ys) if i >= len(mine) or mine[i] != y), len(ys))
                if n > 1:
                    out["keep"].append([r["t"], s, ys[n - 1]])
                    continue
            if mine == [ys[0]] and (ys[0], s) == terms[0]:
                out["new"].append([r["t"], s, ys[0]])
            elif mine and mine[0] != ys[0]:
                out["gone"].append([r["t"], s, mine[0]])
    return out


def _of(p: dict, y: int, s: int) -> list[str]:
    """The subjects of one term, each with its classes."""
    out = []
    for r in p["rows"]:
        if k := [a[4] for a in r["at"] if a[0] == y and a[1] == s]:
            c = ", ".join(x for x in k if x)
            out.append(r["t"] + (f" ({c})" if c else ""))
    return out


def _few(l: list, T, most=6) -> str:
    return ", ".join(l[:most]) + (T(f" and {len(l) - most} more", f" et {len(l) - most} autres", f" و{len(l) - most} أخرى") if len(l) > most else "")


def when(y: int, s: int, cur, T) -> str:
    tail = T(" (now)", " (en ce moment)", " (الآن)") if [y, s] == list(cur) else T(" (to come)", " (à venir)", " (قادم)") if (y, s or 1) > tuple(cur) else ""
    return label(y, s, T) + tail


LOAD = re.compile(r"\b(?:charges?|emplois? du temps|repartition|planning|calendrier|timetable|schedule|teaching load|voeux)\b|جدول|توزيع|روزنامه")


def letters(db, y: int, s: int) -> list:
    """The mails with a file that may say what the reader teaches in a term that nobody has read yet: [[id, subject, day, sender]], the newest first."""
    a, b = dt.datetime(y, 7, 1).timestamp(), dt.datetime(y + 1, 8, 31).timestamp()
    got = []
    for i, subj, text, day, name in db.execute("SELECT id, subj, text, at, name FROM msg WHERE mine=0 AND at>? AND at<? AND kind NOT IN ('subscription','alert','doubt') AND id IN (SELECT msg FROM att) ORDER BY at DESC", (a, b)):
        f = _flat(f"{subj or ''} {(text or '')[:500]}")
        one, two = bool(FIRST.search(f)), bool(SECOND.search(f))
        if LOAD.search(_flat(subj or "")) and (two if s == 2 else one) and one != two:
            got.append([i, (subj or "")[:90], day, (name or "")[:60].title() if (name or "").islower() else (name or "")[:60]])
    return got[:3]


def _hint(h: list, T) -> str:
    return T(f"This mail may say it: “{h[1]}”, from {h[3]}.", f"Ce mail le dit peut-être : « {h[1]} », de {h[3]}.", f"ربما تقوله هذه الرسالة: «{h[1]}»، من {h[3]}.")


def told(p: dict, T, long=3) -> list[str]:
    """The plan in sentences. A few terms: one sentence for each. Many: what comes back every year, what is new, what stopped."""
    terms, cur = p["terms"], p["cur"]
    if not terms:
        return []
    charge = T(", in charge of: ", ", responsable de : ", "، مسؤول عن: ")
    line = lambda y, s, sep="": f"{T('In ', 'En ', 'في ')}{when(y, s, cur, T)}{sep or T(': ', ' : ', ': ')}{_few(_of(p, y, s), T)}."
    if len(terms) <= long:
        l = [line(*t, charge if not n else "") for n, t in enumerate(terms)]
    else:
        l = [line(*terms[0], charge)]
        if p["keep"]:
            parts, since = [], max(k[2] for k in p["keep"])
            for s in (1, 2, 0):
                if x := [k for k in p["keep"] if k[1] == s]:
                    parts.append((T(f"in semester {s} ", f"au semestre {s} ", f"في السداسي {('الأول', 'الثاني')[s - 1]} ") if s else "") + _few([k[0] for k in x], T, 5))
            l.append(T("Every year since at least ", "Chaque année depuis au moins ", "كل سنة منذ ") + label(since) + T(": ", " : ", ": ") + "; ".join(parts) + ".")
        if p["new"]:
            l.append(T("New this time: ", "Nouveau cette fois : ", "جديد هذه المرة: ") + _few([k[0] for k in p["new"]], T, 4) + ".")
        if p["gone"]:
            l.append(T("Not any more: ", "Ne l’enseigne plus : ", "لم يعد يدرّس: ") + "; ".join(f"{t} ({T('last in', 'dernière fois en', 'آخر مرة')} {label(y)})" for t, s, y in p["gone"][:4]) + ".")
    y, s = cur
    if [y, 1] in terms and [y, 2] not in terms:                 # the other half of this year
        old = next((t for t in terms if t[1] == 2), None)
        l.append(T(f"Semester 2 of {label(y)}: nothing was read yet", f"Semestre 2 de {label(y)} : rien n’a encore été lu", f"السداسي الثاني من {label(y)}: لم يُقرأ شيء بعد") + (T("; in ", " ; en ", "؛ في ") + label(old[0]) + T(" it was ", " c’était ", " كان ") + _few(_of(p, *old), T, 4) if old and len(terms) > long else T(", and it can be different from last year", ", et cela peut différer de l’an dernier", "، وقد يختلف عن العام الماضي") if old else "") + ".")
        if h := p.get("mail"):
            l.append(_hint(h[0], T))
    elif terms[0][0] < y:
        l.append(T(f"Nothing was read yet for {label(y)}.", f"Rien n’a encore été lu pour {label(y)}.", f"لم يُقرأ شيء بعد عن {label(y)}."))
    return l


# ---------- questions ----------
TEACH = re.compile(r"\b(?:teach(?:es|ing|er|ers)?|taught|enseign\w*|subjects?|matieres?|modules?|in charge of|courses?|cours)\b|يدرس|تدرس|درس|مواد|ماده")
YEAR = [(0, r"\b(?:this|the current|current) (?:academic |school )?year\b|\bcette annee(?: universitaire)?\b|(?:هذه|هذا) (?:السنه|العام)"), (-1, r"\b(?:the )?(?:last|previous) (?:academic |school )?year\b|\bl? ?annee (?:derniere|passee|precedente)\b|(?:السنه|العام) (?:الماضيه?|الفارطه?)"),
        (1, r"\b(?:the )?next (?:academic |school )?year\b|\bl? ?annee prochaine\b|(?:السنه|العام) (?:القادمه?|المقبله?)")]
YEAR = [(n, re.compile(r)) for n, r in YEAR]
NOW = re.compile(r"\b(?:now|this semester|this term|ce semestre|en ce moment|actuellement|maintenant)\b|(?:هذا السداسي|الان)")


def asked(text: str) -> tuple[tuple | None, str]:
    """((year or None, semester or 0), the question without these words), or (None, the question)."""
    y, s, cur = None, 0, today()
    f = _flat(text)
    if m := re.search(r"(?<!\d)(20)?(\d\d)\s?[-–/ ]\s?(20)?(\d\d)(?!\d)", f):
        if int(m[4]) == (int(m[2]) + 1) % 100:
            y, f = 2000 + int(m[2]), f[:m.start()] + " " + f[m.end():]
    for n, r in YEAR:
        if y is None and r.search(f):
            y, f = cur[0] + n, r.sub(" ", f)
    if NOW.search(f):
        y, s, f = cur[0], cur[1], NOW.sub(" ", f)
    if y is None and (m := re.search(r"\b(?:in|en|for|pour|since|depuis|في|سنه) (20\d\d)\b", f)):
        y, f = int(m[1]), f[:m.start()] + " " + f[m.end():]
    a, b = FIRST.search(f), SECOND.search(f)
    if bool(a) != bool(b):
        s = 1 if a else 2
        f = (FIRST if a else SECOND).sub(" ", f)
    f = re.sub(r"\b(?:in|en|for|pour|during|pendant|au|the|le|of|de|academic year|annee universitaire)\s*(?=[?.]?\s*$)", " ", " ".join(f.split()))
    return ((y, s) if y is not None or s else None), " ".join(f.split())


def question(d: dict, bare: str, one: list, want: set, terms_of, term) -> dict | None:
    """What somebody teaches, and who teaches something, in the term that is asked for."""
    if not TEACH.search(bare) and not (term and one):
        return None
    if one:
        c = one[0]
        return {"way": "teach", "who": c, "term": term} if c.get("plan") and len(one) == 1 and (TEACH.search(bare) or term) else None
    left = {w for w in want if not TEACH.search(w) and w not in ("professeur", "responsable")}
    if not left or not re.search(r"\b(?:who|whom|qui|which|quels?|quelles?)\b|من", bare):
        return None
    got = []
    for c in d["cards"]:
        for r in (c.get("plan") or {}).get("rows", []):
            near = [a for a in r["at"] if left <= terms_of(f"{r['t']} {a[4]}") and (not term or (term[0] is None or a[0] == term[0]) and (not term[1] or a[1] == term[1]))]
            if near:
                y = max(a[0] for a in near)
                got.append((c, r["t"], [a for a in near if a[0] == y]))
    if re.search(r"\b(?:else|autres?)\b", bare):
        got = [g for g in got if not g[0].get("me")]
    if not got:
        return None
    if not term:                                # without a term: the newest year that is known, and it is said
        top = max(g[2][0][0] for g in got)
        got = [g for g in got if g[2][0][0] == top]
    return {"way": "teach", "l": sorted(got, key=lambda g: (g[1], g[0]["name"]))[:24], "term": term}


def answer(q: dict, T) -> list[str]:
    if c := q.get("who"):
        p, term = c["plan"], q["term"]
        if not term:
            return [f"{c['name']}: " + told(p, T)[0], *told(p, T)[1:]]
        l = [t for t in p["terms"] if (term[0] is None or t[0] == term[0]) and (not term[1] or t[1] == term[1])]
        if term[0] is None and l:               # “in semester 2”: the newest one
            l = l[:1]
        said = label(term[0], term[1], T) if term[0] is not None else T(f"semester {term[1]}", f"le semestre {term[1]}", f"السداسي {('الأول', 'الثاني')[term[1] - 1]}")
        if not l:
            old = next((t for t in p["terms"] if not term[1] or t[1] == term[1]), p["terms"][0])
            hint = [_hint(p["mail"][0], T)] if p.get("mail") and term[0] in (None, p["cur"][0]) and term[1] == 2 else []
            return [T(f"For {said}, I have not read what {c['name']} teaches. In {label(*old, T)}: ", f"Pour {said}, je n’ai pas lu ce qu’enseigne {c['name']}. En {label(*old, T)} : ", f"لم أقرأ ما يدرّسه {c['name']} في {said}. في {label(*old, T)}: ") + _few(_of(p, *old), T) + ".", *hint]
        y = p["cur"][0]
        return [f"{c['name']}, {when(*t, p['cur'], T)}{T(': ', ' : ', ': ')}{_few(_of(p, *t), T, 12)}." for t in l] + ([T(f"For {label(y, term[1], T)}, nothing was read yet.", f"Pour {label(y, term[1], T)}, rien n’a encore été lu.", f"لم يُقرأ شيء بعد عن {label(y, term[1], T)}.")] if term[0] is None and l[0][0] < y else [])
    out = []
    for c, t, a in q["l"]:
        k = ", ".join(dict.fromkeys(x[4] for x in a if x[4]))
        s = {x[1] for x in a}
        out.append(f"{c['name']}: {t}" + (f" ({k})" if k else "") + ", " + label(a[0][0], a[0][1] if len(s) == 1 else 0, T))
    return out
