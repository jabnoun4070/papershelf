"""What a wish says about the reader's own days, reminders and mail, however it is worded or misspelt.

The small words are taken away. What is left tells what is meant: "what's on my calander next week" leaves
"calendar" and seven days.
"""
from __future__ import annotations

import datetime as dt
import difflib
import re

CAL = {"calendar", "calendars", "calendrier", "calendriers", "agenda", "schedule", "planning", "تقويم", "تقويمي", "التقويم", "روزنامه", "روزنامتي", "الروزنامه", "رزنامه", "رزنامتي", "الرزنامه"}
MAIL = {"mail", "mails", "email", "emails", "inbox", "courriel", "courriels", "بريد", "بريدي", "البريد", "ايميل", "ايميلات"}
BELL = {"reminder", "reminders", "rappel", "rappels", "تذكير", "تذكيراتي", "التذكيرات", "تذكيرات"}
TIME = {"today", "tomorrow", "tonight", "week", "month", "weekend", "aujourd", "demain", "semaine", "schedule",
        "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche",
        "january", "february", "march", "april", "june", "july", "august", "september", "october", "november", "december",
        "janvier", "fevrier", "avril", "juillet", "septembre", "octobre", "novembre", "decembre"}
GOOD = sorted({w for w in CAL | MAIL | BELL | TIME if w.isascii() and len(w) > 4})
FINE = {"remainder", "remainders", "calendula", "marche", "juillet", "planing", "plannings", "weeks", "months", "email", "week", "remind", "rappelle", "rappeler", "sundae", "augusta", "remained", "remaining"}
SMALL = set("""what whats which s is are was there do does did i have has got any anything something somethings some the a an my mine our me us you your on in at for of to and or this that these it all new
 show see tell give look open check read please can could will would up coming next now planned plan set marked mark mention many much how list whole full latest last recent unread about let know
 qu est ce que quoi qui y t il elle a ai ais as avons j je tu mes mon ma mes nos notre le la les l un une des du de d dans sur en au aux pour et ou moi montre voir affiche ouvre lis donne dis quel quelle quels quelles sont prevu prevus prevue nouveau nouveaux nouvelle nouvelles tout tous combien prochain prochaine prochains c
 ما ماذا من في على الي هل عندي لدي لي هو هي هناك يوجد كل جديد جديده يا شنو شنوه فما ثمه اشنوه وش ارني اعرض كم""".split())
HAVE = re.compile(r"^(?:(?:so |and |hey |hi |warqa |please |tell me |dis moi )*)(?:do i have|have i got|what do i have|what have i|what ve i|what (?:is|s) (?:on|up|planned|coming|happening|next|there)|am i|are we|is there (?:any|some)thing|any(?:thing| \w+)\b|when am i|(?:est ce que )?(?:j ai|ai je)|qu est ce que j ai|qu ai je|qu est ce qu il y a|(?:est ce que )?je suis|suis je|y a t il|هل (?:عندي|لدي|انا)|ما(?:ذا)? (?:عندي|لدي)|شنوه? عندي|اش عندي|عندي)\b")
FREE = {"busy", "free", "libre", "occupe", "occupee", "disponible", "available", "مشغول", "متفرغ", "فاضي"}


def mend(flat: str) -> str:
    """The few words that matter here, written right: calander, tommorow, remider, emial."""
    def one(m):
        w = m[0]
        if len(w) < 5 or w in GOOD or w in FINE or w in SMALL:
            return w
        for g in GOOD:
            if g[0] == w[0] and abs(len(g) - len(w)) < 3 and (sorted(g) == sorted(w) or difflib.SequenceMatcher(None, w, g, autojunk=False).ratio() >= (.86 if len(g) > 6 else .9)):
                return w if w in (g + "s", g + "es", g[:-1]) else g
        return w
    return re.sub(r"[a-z]+", one, flat)


def span(bare: str, today: dt.date | None = None):
    """The days that a sentence speaks of: (from, to, the sentence without them), or None."""
    from .remind import DAYS, MONTH
    t = today or dt.date.today()
    monday, one = t - dt.timedelta(t.weekday()), dt.timedelta(1)
    first = t.replace(day=1)
    after = (first + dt.timedelta(32)).replace(day=1)
    year = lambda mo, d=1: next(y for y in (t.year, t.year + 1) if _day(y, mo, d) is None or _day(y, mo, d if d > 1 else 28) >= t)
    for rule, make in (
            (r"day after tomorrow|apres demain|بعد غد(?:وه)?", lambda m: (t + 2 * one,) * 2),
            (r"today|tonight|aujourd hui|ce soir|اليوم|الليله", lambda m: (t, t)),
            (r"tomorrow|demain|غدا|غدوه", lambda m: (t + one,) * 2),
            (r"(?:this |the )?weekend|(?:ce |le )?week end|(?:ce )?weekend|نهايه الاسبوع", lambda m: (max(t, monday + 5 * one), monday + 6 * one)),
            (r"(?:the )?next week|(?:la )?semaine prochaine|الاسبوع (?:القادم|الجاي|المقبل)", lambda m: (monday + 7 * one, monday + 13 * one)),
            (r"(?:this |the )week|cette semaine|(?:هذا )?الاسبوع(?: هذا)?", lambda m: (t, monday + 6 * one)),
            (r"(?:the )?next month|(?:le )?mois prochain|الشهر (?:القادم|الجاي|المقبل)", lambda m: (after, (after + dt.timedelta(32)).replace(day=1) - one)),
            (r"(?:this |the )month|ce mois(?: ci)?|(?:هذا )?الشهر(?: هذا)?", lambda m: (t, after - one)),
            (rf"(?:the |le |يوم )?(\d{{1,2}})(?:st|nd|rd|th|er)? (?:of )?({'|'.join(MONTH)})(?: (\d{{4}}))?", lambda m: (_day(int(m[3] or year(MONTH[m[2]], int(m[1]))), MONTH[m[2]], int(m[1])),) * 2),
            (rf"(?:the month of |the |le mois de |شهر )?({'|'.join(w for w in MONTH if len(w) > 3 or not w.isascii() or w in ('mai', 'may'))})(?: (\d{{4}}))?", lambda m: _month(int(m[2] or year(MONTH[m[1]])), MONTH[m[1]], t if not m[2] else None)),
            (rf"(?:next |this |le |ce |يوم )?({'|'.join(DAYS)})(?: prochain)?", lambda m: (t + dt.timedelta((DAYS[m[1]] - t.weekday()) % 7),) * 2)):
        m = re.search(rf"(?:\b(?:on|in|for|en|pour|au|في) )?\b(?:{rule})\b", bare)
        if m:
            a, b = make(m)
            if a and b and a <= b:
                return a.isoformat(), b.isoformat(), " ".join((bare[:m.start()] + " " + bare[m.end():]).split())
    return None


def _day(y, mo, d):
    try:
        return dt.date(y, mo, d)
    except ValueError:
        return None


def _month(y, mo, t=None):
    a = dt.date(y, mo, 1)
    b = (a + dt.timedelta(32)).replace(day=1) - dt.timedelta(1)
    return (max(a, t) if t and t <= b else a), b


PUT = re.compile(r"^(?:please |can you |could you |peux tu |s il te plait )?(?:add|put|mark|write|note|save|ajoute[rz]?|mets|mettre|marque[rz]?|inscris|note[rz]?|اضف|ضع|سجل) (.{2,160}?) (?:to|on|in|into|dans|sur|a|الي|في|على) (?:my |the |our |mon |le |l |notre )?(\w+)(?: (.{2,60}))?$")


def understand(bare: str, today: dt.date | None = None) -> dict | None:
    """bare: without accents, capitals and signs."""
    bare = mend(bare)
    if len(bare.split()) > 16:
        return None
    m = PUT.match(bare)
    if m and (m[2] in CAL or bare.split()[-1] in CAL and re.search(r" (?:to|on|in|into|dans|sur|a|au|الي|في|على) (?:my |the |our |mon |le |l |notre )?\w+$", bare)):
        return {"act": "mark"}
    when = span(bare, today)
    left = [w for w in (when[2] if when else bare).split() if w not in SMALL]
    core, have = set(left), bool(HAVE.match(bare))
    if core and core <= MAIL and not re.search(r"\b(?:this|that|ce|cet|cette)\b|هذا|هذه", bare):
        return {"act": "go", "to": "mail"}
    if core and core <= BELL:
        return {"act": "go", "to": "reminders"}
    if core & CAL and core <= CAL | FREE and (bare in CAL or re.search(r"\b(?:my|our|me|mon|notre|mes|i|j|the|ma|le|l)\b|[؀-ۿ]", bare) or when):
        return {"act": "days", **_when(when, today)}
    if when and (core <= FREE and (have or core) or have and len(core - FREE) < 3):
        what = " ".join(w for w in left if w not in FREE)
        return {"act": "days", **_when(when, today), **({"what": what} if what else {})}
    m = re.match(r"^(?:the |my |our |all |all my |les |mes |toutes les )*(.{3,60}?) (?:dates?|days?)$|^(?:(?:what|which) are )?(?:the |my |les |quelles sont les )*(?:dates?|days?) (?:of|for|de|du|des|d) (?:the |my |our |les |mes |l |la |le )*(.{3,60})$|^(?:ما هي )?(?:مواعيد|تواريخ|موعد|تاريخ) (.{3,60})$|^(?:on )?(?:what|which) (?:day|date|time) (?:is|are|s) (?:the |my |our )?(.{3,60})$|^(?:quel jour|quelle date|a quelle heure) (?:est|sont|a lieu|commence) (?:le |la |les |l |mon |ma |mes )?(.{3,60})$", bare)
    if m:
        return {"act": "when", "text": next(x for x in m.groups() if x)}
    return None


def _when(w, today=None) -> dict:
    t = today or dt.date.today()
    return {"from": w[0], "to": w[1]} if w else {"from": t.isoformat(), "to": (t + dt.timedelta(400)).isoformat(), "open": True}
