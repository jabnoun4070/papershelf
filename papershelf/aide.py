"""What the spirit of the library notices by herself: what is due, what lies around, and one thing the program can do that would help with these very files.

Everything here is counted from the library on this computer; no model is asked and nothing is sent. She says why she speaks, she speaks seldom, and what the reader sends away stays away.
"""
from __future__ import annotations

import datetime as dt
import re
import threading
import time
from collections import Counter
from pathlib import Path

from . import agenda, backup, careful, disk, hubs, mine, post, ready, remind, scholar, vault

LOCK = threading.Lock()
PAPERS = ("Research paper",)


def _load(out) -> dict:
    d = vault.shaped(vault.load(Path(out) / "aide.json", {}), used=dict, away=dict, shown=dict, said=dict, notes=list, set=dict)
    return {"used": d.get("used") or {}, "away": d.get("away") or {}, "shown": d.get("shown") or {}, "said": d.get("said") or {}, "notes": [n for n in d.get("notes") or [] if isinstance(n, dict)], "set": {"speak": True, "tips": True, **(d.get("set") or {})}}


def _save(out, d) -> None:
    vault.save(Path(out) / "aide.json", d)


def used(out, what: str) -> None:
    """A part of the program that the reader knows needs no suggestion any more."""
    if not re.fullmatch(r"[a-z][a-z-]{1,30}", what or ""):
        return
    with LOCK:
        d = _load(out)
        n, _ = d["used"].get(what, [0, ""])
        d["used"][what] = [n + 1, dt.date.today().isoformat()]
        _save(out, d)


def away(out, key: str, days: int) -> None:
    """Not now (some days), or never again (0)."""
    with LOCK:
        d = _load(out)
        d["away"][str(key)[:90]] = (dt.date.today() + dt.timedelta(days)).isoformat() if days else "9999"
        today = dt.date.today().isoformat()
        d["away"] = {k: v for k, v in list(d["away"].items())[-800:] if v >= today}
        _save(out, d)


def said(out, key: str, row=None) -> None:
    """She has shown this in a bubble. It is counted here, so that another window does not say it again."""
    with LOCK:
        d = _load(out)
        n = (d["said"].get(key) or [0])[0]
        d["said"].pop(key, None)
        d["said"][str(key)[:90]] = [n + 1, dt.date.today().isoformat()]
        if m := re.fullmatch(r"mail-(\d+)", key):      # everything up to this mail was announced
            d["shown"]["mail"] = max(int(m[1]), d["shown"].get("mail") or 0)
        d["said"] = dict(list(d["said"].items())[-400:])
        if row and isinstance(row.get("say"), str):      # kept, so that she can show it again when she is pressed
            act = [str(x)[:200] for x in (row.get("act") or [])[:2]]
            d["notes"] = [{"key": str(key)[:90], "at": int(time.time()), "say": row["say"][:240], "why": str(row.get("why") or "")[:240], "icon": str(row.get("icon") or "")[:20], "kind": str(row.get("kind") or "")[:12], "act": act if len(act) == 2 else []}, *[n for n in d["notes"] if n.get("key") != key]][:12]
        _save(out, d)


def settings(out, change: dict) -> dict:
    with LOCK:
        d = _load(out)
        for k in ("speak", "tips"):
            if isinstance(change.get(k), bool):
                d["set"][k] = change[k]
        if change.get("read") is True:          # the first page about files, privacy and warranty
            d["set"]["read"] = dt.date.today().isoformat()
        _save(out, d)
    return d["set"]


def forget(out) -> None:
    """Everything she noticed about how the program is used."""
    with LOCK:
        _save(out, {**_load(out), "used": {}, "away": {}, "shown": {}})


def _loose() -> tuple[str, int, int]:
    """New files that lie directly in the Downloads or on the Desktop: (folder, how many, how many of this week)."""
    best = ("", 0, 0)
    for top in disk.personal():
        if not re.search(r"download|t[ée]l[ée]charg|desktop|bureau|تنزيل|سطح", Path(top).name, re.I):
            continue
        try:
            import os
            n = new = 0
            with os.scandir(top) as it:
                for e in it:
                    if e.is_file() and not e.name.startswith((".", "~$")) and not e.name.lower().endswith((".lnk", ".ini", ".url", ".tmp", ".crdownload")):
                        n += 1
                        new += time.time() - e.stat().st_mtime < 7 * 86400
            if n > best[1]:
                best = (str(top), n, new)
        except OSError:
            continue
    return best


def _count(out) -> dict:
    lib = remind._script(out, "library.js")
    papers = [p for p in lib.get("papers", []) if not p.get("edition_of")]
    open_ = [p for p in papers if not p.get("private")]
    facts = remind._script(out, "facts.js").get("of") or {}
    user = {k: v for k, v in vault.load(Path(out) / "user.json", {}).items() if isinstance(v, dict)}
    kinds = Counter(p["kind"] for p in open_)
    bills = [p["id"] for p in open_ if any(m[2] == "total" for m in facts.get(p["id"], {}).get("money", []))]
    pic = [p for p in open_ if p["kind"] == "Picture"]
    return {"papers": open_, "n": len(papers), "kinds": kinds, "bills": bills, "pictures": pic, "facts": facts, "user": user,
            "copies": sum(len(p.get("copies") or []) for p in papers), "waste": sum(len(p.get("copies") or []) * (p.get("stored") or 0) for p in papers),
            "unsorted": sum((user.get(p["id"], {}).get("subject") or p.get("subject")) == "Unsorted" for p in papers), "problems": len(lib.get("problems") or []),
            "data": [p for p in open_ if p["kind"] == "Data"], "code": sum(str(p.get("file")).lower().endswith((".py", ".ipynb")) for p in open_), "research": [p for p in open_ if p["kind"] in PAPERS], "exams": [p for p in open_ if p["kind"] == "Exercises and exams"],
            "long": [p for p in open_ if len(p.get("pages") or []) > 60], "langs": Counter(p.get("lang") for p in open_), "versions": sum(bool(p.get("editions")) for p in papers)}


def _tips(c, out, s) -> list[dict]:
    """The parts of the program that fit what is on the shelves, the most useful first. what: its name in the list of used parts."""
    t, n = [], len
    add = lambda what, icon, say, why, label, go: t.append({"key": f"tip-{what}", "what": what, "icon": icon, "say": say, "why": why, "act": [label, go], "kind": "tip"})
    if n(c["bills"]) > 2:
        add("total", "money", "I can add up your receipts and invoices.", f"{n(c['bills'])} of your papers hold a total.", "Add them up", "magic/total")
    if n(c["exams"]) > 1:
        add("sheet", "exam", "I can make versions A and B of an exam, with other numbers and the answers.", f"{n(c['exams'])} exams and exercise sheets are here.", "Open the sheets", "sheet")
    if n(c["pictures"]) > 2:
        add("remake", "camera", "A photo of a page can become a real page, with text you can change.", f"{n(c['pictures'])} pictures are on the shelves.", "Rebuild a scan", "quick?task=rebuild")
    if n(c["research"]) > 2:
        add("references", "book", "I can show which papers yours all cite and which one is missing here.", f"{n(c['research'])} research papers are here.", "See the references", "references")
        add("quick", "convert", "A paper can become Word, LaTeX or slides, and I count what was kept.", f"{n(c['research'])} research papers are here.", "Open the quick tasks", "quick")
    add("templates", "pen", "I can write a request, an attestation, a letter or an invoice with your details already in it.", "You give your name and address once.", "See the templates", "templates")
    add("reminders", "bell", "I can remind you, even when the window is closed.", "Say “remind me tomorrow at 9 to send the report”.", "New reminder", "reminders")
    if n(c["data"]) > 0:
        add("data", "chart", "Your tables have their own books, with charts and what stands out.", f"{n(c['data'])} data files are here.", "See them", "?kind=Data")
    if c["versions"]:
        add("compare", "compare", "I can show what changed between two versions of a file.", f"{c['versions']} files have an older version.", "Compare two files", "quick?task=compare")
    if c["langs"].get("ar") and (c["langs"].get("fr") or c["langs"].get("en")):
        add("meaning", "search", "Ask in one language and I also find the files in the others.", "Your files speak more than one language.", "Try a search", "search?q=" + "contract")
    add("writing", "pen", "I can find the mistakes in what you write, and show what is right.", "In English, French and Arabic. A Word file gets its corrections where Word shows them.", "Open the writing desk", "writing")
    if c["code"]:
        add("code", "code", "Your notebooks and scripts can run here, in a closed room.", "It has no internet and sees only the files you give it.", "Open the code page", "code")
    if not post.state(out)["accounts"]:
        add("mail", "mail", "I can read your mail and tell you what matters in it.", "Only on this computer, and only reading. Each account needs a key, which takes a minute.", "Connect the mail", "mail")
    add("phone", "phone", "Your phone can send photos here, and I can send files to it.", "Both on the same Wi-Fi, without any cable or account.", "Connect the phone", "phone")
    add("living", "shelf", "A shelf can fill itself: say “invoices of 2026” once.", "New files that fit come by themselves.", "Make a shelf", "shelf")
    if not s["disk"]:
        add("names", "search", "I can find any file name of this computer while you type.", "Only names, sizes and dates are read, never the content.", "Switch it on", "files?see=find")
    add("recall", "lamp", "When you do not remember what a file is called, I ask a few questions and find it with you.", "Nobody remembers file names.", "Try it", "recall")
    add("palace", "palace", "Every folder can be a building with rooms, so you remember where a file lives.", f"{c['n']} books are here.", "Enter the palace", "palace")
    if n(c["long"]):
        add("cards", "cards", "A course can become question cards.", f"{n(c['long'])} long books are here.", "Learn from a book", "play")
    add("share", "share", "Any file can go to a mail, WhatsApp, the printer or your phone from its page.", "Look for “Share”.", "See a book", "")
    return t


def _mail(out) -> list[dict]:
    """What the mail has to say: a key that broke, what is important and new, who waits, days that could be reminders."""
    if not post.any_(out):
        return []
    rows = [{"key": f"key-{a['id']}-{a.get('last', 0) // 86400}", "kind": "due", "icon": "lock", "say": f"The mail of {a['address']} needs a new key.", "why": "The mail service does not accept the old one any more.", "act": ["Get a new key", "mail/accounts"]} for a in post.state(out)["accounts"] if a.get("state") == "key"]
    new = [m for m in post.listing(out, "big", n=30)["rows"] if not m["seen"] and not m["read"] and time.time() - m["at"] < 5 * 86400]
    who = lambda m: m["name"] or m["addr"]
    if new:
        late = [m for m in new if m["id"] > (_load(out)["shown"].get("mail") or 0)]      # those that were not announced yet
        top = (late or new)[0]
        rows.append({"key": f"mail-{max(m['id'] for m in new)}", "kind": "mail", "icon": "mail", "who": who(top)[:50] if len(late) == 1 else "", "n": len(late), "one": (top["subj"] or "")[:80] if len(late) == 1 else "", "go": f"mail/{top['id']}" if len(late) == 1 else "mail?see=big", "say": f"{who(new[0])[:50]} wrote: “{(new[0]['subj'] or '…')[:80]}”." if len(new) == 1 else f"{len(new)} important messages are new.", "why": new[0]["start"][:140] if len(new) == 1 else f"The newest is from {who(new[0])[:60]}.", "act": ["Read it", f"mail/{new[0]['id']}"] if len(new) == 1 else ["Read them", "mail?see=big"]})
    me = [m for m in post.waiting(out)["me"] if m["id"] not in [n["id"] for n in new]]
    if me:
        rows.append({"key": f"answer-{me[0]['id']}", "kind": "mail", "icon": "chat", "say": f"{who(me[0])[:50]} waits for your answer.", "why": (me[0]["subj"] or me[0]["start"])[:140], "act": ["Look", f"mail/{me[0]['id']}"]})
    from . import handed
    for g in handed.groups(out, 60)[:1]:
        if not g["here"]:
            rows.append({"key": f"handed-{g['key']}", "kind": "news", "icon": "exam", "say": f"{len(g['who'])} students handed in “{g['title']}”.", "why": "I can put each one in a folder, with a table of who sent what and when.", "act": ["See them", "mail/handed"]})
    h = post.hints(out)
    if h:
        rows.append({"key": f"hints-{h[0]['id']}", "kind": "mail", "icon": "clock", "say": "A day in your mail could become a reminder." if len(h) == 1 else f"{len(h)} days in your mail could become reminders.", "why": f"{h[0]['say'][:120]}", "act": ["See them", "mail/todo"]})
    return rows


def _nice(at: str) -> str:
    d = dt.datetime.fromisoformat(at)
    return f"{d.day} {d:%B %Y, %H:%M}"


def brief(out, on_disk=False) -> dict:
    """What there is to say today: first what cannot wait, then what lies around, then one thing to try."""
    d, c, today, rows = _load(out), _count(out), dt.date.today().isoformat(), []
    gone = lambda k: d["away"].get(k, "") >= today
    r = remind.state(out)
    for x in r["list"]:
        if x["id"] in r["due"]:
            rows.append({"key": f"due-{x['id']}", "kind": "due", "icon": "bell", "say": x["say"], "why": "Your reminder of " + _nice(x["at"]), "act": ["Look", f"reminders/{x['id']}"], "rid": x["id"], "book": x["book"]})
    for x in r["dates"]:
        n = remind._away(x["day"], today)
        if n <= 14:
            rows.append({"key": f"date-{x['key']}", "kind": "date", "icon": "clock", "say": ("Today" if n == 0 else "Tomorrow" if n == 1 else f"In {n} days" if n > 0 else f"{-n} days ago") + f": {x['title'][:90]}", "why": x["say"][:160] or "Your own date for this book", "act": ["Open", f"read/{x['book']}/{x['page']}"], "date": x["key"], "book": x["book"]})
    rows = rows[:8]
    soon = [e for e in sorted(agenda.load(out)["events"], key=lambda e: (e["from"], e.get("time") or "")) if today <= e["from"] and remind._away(e["from"], today) <= 7]
    for e in soon[:3]:
        n = remind._away(e["from"], today)
        rows.append({"key": f"cal-{e['id']}-{0 if n == 0 else 1 if n == 1 else 7}", "kind": "date", "icon": "calendar", "say": ("Today" if n == 0 else "Tomorrow" if n == 1 else f"In {n} days") + (f", {e['time']}" if e.get("time") else "") + f": {e['say'][:90]}", "why": e.get("group") or "From your calendar", "act": ["Open the calendar", f"calendar?day={e['from']}"], "date": ""})
    for x in agenda.waiting(out, c["facts"], {p["id"]: p for p in c["papers"]})[:2]:
        rows.append({"key": f"agenda-{x['book']}", "kind": "agenda", "icon": "calendar", "say": agenda.told(x)[0], "why": agenda.told(x)[1], "act": ["Look at the dates", f"calendar/from/{x['book']}"], "book": x["book"]})
    from . import people
    covers = people.waiting(out, {p["id"]: p for p in c["papers"]}, c["facts"])
    if covers:
        rows.append({"key": f"covers-{covers[0]}-{len(covers) // 5}", "kind": "news", "icon": "people", "say": "A cover in your library names people." if len(covers) == 1 else f"{len(covers)} covers in your library name people.", "why": "Author, supervisor, jury: I read them, and you say what is right.", "act": ["Look at the names", f"paper/{covers[0]}" if len(covers) == 1 else "people"]})
    from . import appoint
    rows += appoint.news(out)
    rows += backup.news(out) + _mail(out) + careful.news(out) + ready.news(out)
    news = [f for f in scholar.state(out)["follow"] if f["new"] and f.get("news")]
    if news:
        k = sum(f["news"] for f in news)
        rows.append({"key": f"papers-{news[0]['id']}-{news[0]['new'][0]['key'][:40]}", "kind": "news", "icon": "globe", "say": f"{k} new papers on “{news[0]['say'][:60]}”." if len(news) == 1 else f"{k} new papers on {len(news)} subjects you follow.", "why": news[0]["new"][0]["title"][:140], "act": ["See the papers", "research/follow"]})
    for name, r in sorted(hubs.state(out)["repos"].items()):
        if r.get("new"):
            rows.append({"key": f"repo-{name}-{r['new']}"[:120], "kind": "news", "icon": "code", "say": f"There is a new version of {name}: {r['new']}.", "why": "You follow this program on GitHub.", "act": ["Look at it", f"code/github?repo={_quote(name)}"]})
    top, n, new = _loose()
    if new >= 5 or n >= 25:
        rows.append({"key": f"loose-{Path(top).name}-{n // 20}", "kind": "mess", "icon": "folder", "say": f"{n} files lie loose in “{Path(top).name}”.", "why": "I can propose a place for each one. Nothing moves before you agree.", "act": ["Put in order", f"files?path={_quote(top)}"]})
    if c["waste"] > 50e6:
        rows.append({"key": f"copies-{c['copies'] // 10}", "kind": "mess", "icon": "copy", "say": f"{c['copies']} identical copies take {c['waste'] / 1e6:.0f} MB.", "why": "Their content is the same, letter by letter.", "act": ["Look at them", "files?see=copies"]})
    if c["problems"]:
        rows.append({"key": f"problems-{c['problems']}", "kind": "mess", "icon": "warn", "say": f"{c['problems']} files could not be read completely.", "why": "The list says what was wrong with each.", "act": ["See the list", ""]})
    reading = sorted((v.get("last", ""), k) for k, v in c["user"].items() if v.get("page") and v.get("last"))
    by = {p["id"]: p for p in c["papers"]}
    if reading and reading[-1][1] in by and c["user"][reading[-1][1]]["page"] < len(by[reading[-1][1]].get("pages") or []):
        i = reading[-1][1]
        page = c["user"][i]["page"]
        rows.append({"key": f"read-{i}-{page}", "kind": "read", "icon": "book", "say": f"You stopped at page {page} of “{by[i]['title'][:80]}”.", "why": "It is still open at that page.", "act": ["Go on reading", f"read/{i}/{page}"], "book": i})
    rows = [{**x, "said": d["said"].get(x["key"], [0, ""])} for x in rows if not gone(x["key"])]
    tips = [x for x in _tips(c, out, {"disk": on_disk}) if x["what"] not in d["used"] and not gone(x["key"])] if d["set"]["tips"] else []
    if tips:                                    # one a day, and the same one all day
        first = next((x for x in tips if d["shown"].get("tip") == [today, x["key"]]), None)
        if not first:
            first = tips[0]
            with LOCK:
                e = _load(out)
                e["shown"]["tip"] = [today, first["key"]]
                _save(out, e)
        rows.append(first)
    kinds = [f"{n} {k}" for k, n in c["kinds"].most_common(4)]
    return {"name": called(out), "notes": d["notes"], "rows": rows, "tips": [x for x in tips][:12], "have": {"n": c["n"], "kinds": [[k, n] for k, n in c["kinds"].most_common(8)]}, "said": ", ".join(kinds), "set": d["set"], "waiting": sum(x["kind"] in ("due", "date") for x in rows), "knows": {"used": len(d["used"]), "away": len(d["away"])}}


def called(out) -> str:
    """How she calls the reader: the first name alone."""
    from .folk import _me
    w = [x for x in _me(out).split() if len(x) > 1 and not x.endswith(".")]
    first = [x for x in w if not (x.isupper() and x.upper() != x.lower())] or w      # DARAVEL Côme
    return first[0].capitalize() if first and first[0].isupper() else first[0] if first else ""


def _quote(t):
    import urllib.parse
    return urllib.parse.quote(t, safe="")


# ---------- wishes that are done, not answered ----------
KIND = {"fr": {"demande": "fr-demande", "conge": "fr-conge", "attestation de travail": "fr-travail", "attestation de stage": "fr-stage", "attestation de presence": "fr-presence", "attestation": "fr-travail", "certificat": "fr-participation", "recommandation": "fr-recommandation", "motivation": "fr-motivation", "reclamation": "fr-reclamation", "resiliation": "fr-resiliation", "procuration": "fr-procuration", "facture": "fr-facture", "devis": "fr-devis", "recu": "fr-recu", "compte rendu": "fr-reunion", "convocation": "fr-convocation", "examen": "sheet-examen", "devoir": "sheet-control", "serie": "sheet-serie"},
        "en": {"recommendation": "en-recommendation", "cover letter for a paper": "en-submission", "response to reviewers": "en-reviewers", "cover letter": "en-cover", "certificate of employment": "en-employment", "certificate": "en-participation", "invoice": "en-invoice", "meeting notes": "en-minutes", "minutes": "en-minutes", "exam": "sheet-exam-en", "exercise series": "sheet-series-en", "request": "fr-demande"},
        "ar": {"مطلب اجازه": "ar-ijaza", "مطلب": "ar-matlab", "شهاده عمل": "ar-amal", "شهاده حضور": "ar-hudhur", "شهاده مشاركه": "ar-musharaka", "توصيه": "ar-tawsiya", "فاتوره": "ar-fatura", "اختبار": "sheet-imtihan", "تمارين": "sheet-tamarin"}}
MAKE = re.compile(r"^(?:please |can you |could you |i need |i want |peux tu |s il te plait |il me faut |je veux |j ai besoin d |j ai besoin de |اريد )?(?:to )?(?:write|make|prepare|create|draft|new|a new|fais|faire|ecris|ecrire|prepare[rz]?|redige[rz]?|cree[rz]?|nouvelle|nouveau|اكتب|حضر|اعمل|جديد)?(?: me| moi| لي)?\s*(?:an? |une? |some |des )?(?:lettre de |lettre d |letter of |modele de |template for )?")
TO = {"word": "docx", "docx": "docx", "pdf": "pdf", "latex": "tex", "tex": "tex", "powerpoint": "pptx", "pptx": "pptx", "slides": "pptx", "diapositives": "pptx", "markdown": "md", "excel": "xlsx", "text": "txt", "texte": "txt", "html": "html", "epub": "epub", "json": "json"}


FILLER = re.compile(r"\b(?:please|can|could|you|this|that|it|the|an?|my|me|to|by|on|in|into|as|with|via|from|for|file|book|document|page|here|s il te plait|ce|cet|cette|ca|le|la|les|l|un|une|mon|ma|mes|moi|au|aux|a|par|sur|en|vers|avec|dans|fichier|livre|son|send|share|print|convert|turn|change|envoie[rsz]?|envoyer|partage[rz]?|imprime[rz]?|transforme[rz]?|converti[rst]*|phone|telephone|whatsapp|e ?mail|mail|هذا|هذه|الى|على|عبر|في|من|الملف|الكتاب|ارسل|اطبع|حول|الهاتف|واتساب)\b")


def _which(flat: str, drop="") -> str:
    """The words of a wish that name the file: "send my electricity bill by mail" speaks of "electricity bill"."""
    return " ".join(FILLER.sub(" ", re.sub(rf"\b{re.escape(drop)}\b", " ", flat) if drop else flat).split())


WHEN = re.compile(r"^(?:what (?:do i have|have i got|is|s)(?: planned| on| in my calendar)?|(?:qu est ce que j ai|qu ai je|j ai quoi|quoi)(?: de prevu)?|(?:ماذا|شنوه?|ما) (?:عندي|لدي))(?: for| on| pour| في)? (?:(today|aujourd hui|اليوم)|(tomorrow|demain|غدا|غدوه)|(this week|cette semaine|هذا الاسبوع)|(next week|la semaine prochaine|semaine prochaine|الاسبوع القادم|الاسبوع الجاي)|(this month|ce mois(?: ci)?|هذا الشهر))$")


def _day_of(m) -> dict | None:
    t = dt.date.today()
    monday = t - dt.timedelta(t.weekday())
    a, b = [(t, t), (t + dt.timedelta(1),) * 2, (t, monday + dt.timedelta(6)), (monday + dt.timedelta(7), monday + dt.timedelta(13)), (t, (t.replace(day=1) + dt.timedelta(32)).replace(day=1) - dt.timedelta(1))][next(n for n, g in enumerate(m.groups()) if g)]
    return {"from": a.isoformat(), "to": b.isoformat()}


def understand(text: str, flat: str, here: str) -> dict | None:
    """A wish that is a thing to do. flat: without accents and capitals."""
    r = remind.understand(text)
    if r:
        return {"act": "remind", **r}
    if re.search(r"^(?:(?:open |ouvre )?(?:the |my |le |mon )?(?:writing desk|bureau d.ecriture)|(?:i want to |je veux |let me )?(?:write|ecrire) (?:a |an |un |une )?(?:new |nouveau )?(?:text|texte|paper|article|essay)|(?:correct|check|corrige|verifie) (?:my |a |mon |un )?(?:text|texte|paper|article|word file|fichier word)|مكتب الكتابه?|صحح نصي|اكتب نصا)\W*$", flat):
        return {"act": "go", "to": "writing"}
    bare = " ".join(re.sub(r"[^\w\s@]+", " ", flat).split())
    if re.search(r"^(?:(?:do i have|is there|any|check|read|show|open)? ?(?:me )?(?:my |the |any )?(?:new )?(?:(?:e ?)?mails?|inbox|messages)|(?:ai je|est ce que j ai|voir|ouvre|lis|y a t il)? ?(?:de |des |mes |les )?(?:nouveaux? )?(?:(?:e ?)?mails?|messages|courriels?)|بريدي|هل (?:عندي|لدي|وصل) (?:بريد|رسا\w+)(?: جديد\w*)?)$", bare):
        return {"act": "go", "to": "mail"}
    if re.search(r"^(?:who (?:is waiting|waits) for (?:my|an) (?:answer|reply)|who do i (?:have to|need to) answer|a qui dois je repondre|qui attend (?:ma|une) reponse|من ينتظر رد\w*)$", bare):
        return {"act": "go", "to": "mail/todo"}
    m = re.search(r"^(?:show|find|open|read)(?: me)? (?:the |my |all )?(?:(?:e ?)?mails?|messages) (?:from|of|about|on|by) (.{2,60})$|^what did (.{2,50}) (?:write|send)(?: me| to me)?$|^(?:montre|cherche|trouve|lis)(?: moi)? (?:les |mes )?(?:(?:e ?)?mails?|messages|courriels?) (?:de|sur) (.{2,60})$|^(?:اعرض |ابحث عن )?رسا\w+ (?:من|حول|عن) (.{2,60})$", bare)
    if m:
        return {"act": "go", "to": "mail?q=" + _quote(next(x for x in m.groups() if x))}
    w = WHEN.search(bare)
    if w and (day := _day_of(w)):
        return {"act": "days", **day}
    if re.search(r"^(?:(?:open |show |see |look at |ouvre |montre |voir )?(?:me |moi )?(?:my |the |mon |le )?(?:calendar|calendrier|agenda)|(?:افتح |ارني )?(?:تقويمي|التقويم|الروزنامه|روزنامتي))$", bare):
        return {"act": "go", "to": "calendar"}
    m = re.search(r"^(?:when (?:is|are|s)(?: the| my| our)?|quand (?:est|sont|a lieu|ont lieu|commence\w*|finit)(?: le| la| les| l| mes| mon| ma)?|(?:c est )?quand (?:le|la|les|mes|mon|ma|l)|متي) (.{3,80})$", bare)
    if m:
        return {"act": "when", "text": text}
    if not re.search(r"\b(?:to do|a faire)\b", bare) and (own := mine.understand(bare)):
        return {**own, "text": text} if own["act"] in ("mark", "days") else own
    if re.search(r"^(?:what (?:do i have|have i got|should i do|is due|must i do)|what s (?:new|due|up)|anything (?:new|due)|brief me|my day|quoi de neuf|qu est ce que j ai|que dois je faire|qu ai je a faire|ما الجديد|ماذا عندي|شنوه عندي|شنو عندي)", flat):
        return {"act": "brief"}
    if re.search(r"^(?:is (?:everything|all) ready|(?:is )?(?:something|anything) missing|what is missing|(?:check|test) (?:the |my |all )?(?:keys?|everything)|(?:est ce que )?tout est pret|que manque t il|(?:verifie|teste) (?:mes |les )?cles?|هل كل شيء جاهز|ماذا ينقص|تحقق من المفاتيح)$", bare):
        return {"act": "go", "to": "ready"}
    if re.search(r"^(?:(?:please )?(?:show|walk|guide) me (?:around|through)?(?: (?:the|this) (?:app|library|program))?|(?:start |give me )?(?:the |a )?(?:tour|guide)|how do i (?:start|begin)|fais moi visiter|(?:la )?visite(?: guidee)?|comment (?:commencer|je commence)|guide moi|ارني المكتبه|جوله|كيف ابدا)$", bare):
        return {"act": "go", "to": "tour"}
    if re.search(r"^(?:what(?: is| s)? (?:new|has changed)(?: in (?:papershelf|this version|the app))|what changed|quoi de neuf dans (?:papershelf|cette version)|ما الجديد في (?:papershelf|هذه النسخه))$", bare):
        return {"act": "go", "to": "news"}
    if re.search(r"^(?:what can you do|what can (?:i|papershelf) do|help(?: me)?$|how do(?:es)? (?:this|it) work|que (?:peux|sais) tu faire|aide(?: moi)?$|comment ca marche|ماذا تستطيعين|ماذا يمكنك|مساعده$|ساعديني$)", flat):
        return {"act": "tour"}
    if re.search(r"^(?:who made (?:you|this|papershelf)|what is papershelf|(?:which|what) version|about papershelf|qui (?:t )?a (?:cree|fait)|quelle version|c est quoi papershelf|من صنع|ما هو papershelf|اي نسخه)", flat):
        return {"act": "go", "to": "about"}
    if re.search(r"(?:do not|don t|can t|cannot) (?:know|remember|recall) (?:what|the name|where|which)|^i forgot (?:the name|what|where)|(?:ne sais|me souviens|me rappelle) (?:plus|pas) (?:du nom|le nom|ou|quoi|comment|ce que)|j ai oublie (?:le nom|ou)|لا اتذكر|نسيت اسم", flat):
        return {"act": "recall"}
    m = re.match(r"(?:please )?(?:(?:find|search|look for|get|show)(?: me)? (?:(?:some|new|recent|the latest|more) )?(?:papers?|articles?|publications?|studies)|(?:cherche|trouve)(?:[rz]| moi)? (?:des |les |de nouveaux )?(?:articles?|publications?|etudes)|ابحث عن مقالات|اعثر على مقالات) (?:about|on|sur|de|d|for|حول|عن) (.{3,120})$", flat)
    if m and not re.search(r"\b(?:my|mes|on my shelves|sur mes etageres|here|ici)\b", flat):
        return {"act": "go", "to": "research?q=" + _quote(m[1])}
    if here and re.match(r"(?:please )?(?:check|verify|verifie[rz]?|controle[rz]?|تحقق من)(?: the| its| these| les| ses)? (?:references?|citations?|bibliograph\w+|المراجع)", flat):
        return {"act": "go", "to": f"research/check/{here}?go=1"}
    if re.match(r"(?:please )?(?:check|verify|verifie[rz]?|controle[rz]?|تحقق من)(?: the| my| these| les| mes| des)? (?:references?|citations?|bibliograph\w+|المراجع)", flat):
        return {"act": "go", "to": "research/check"}
    if here and re.search(r"^(?:please )?(?:run|execute|open|try|lance[rz]?|execute[rz]?|شغل\w*|نفذ\w*) (?:(?:this|the|its|ce|cet|le|son|هذا|هذه) )?(?:code|notebook|script|program|programme|carnet|الكود|البرنامج|الدفتر|الشيفره)$", bare):
        return {"act": "go", "to": f"code/open?book={here}"}
    if here and re.search(r"^(?:please )?(?:find|show|get|cherche|trouve)(?:[rz]| me| moi)? (?:the |its |le |son |me the )?code (?:of|for|de|du|pour) (?:this|the|ce|cet|cette|le|la|l) ?(?:paper|article|book|one|papier|livre)?$|^(?:ابحث عن|اعثر على) (?:ال)?(?:كود|شيفره|برنامج) (?:هذا |هذه )?المقال\w*$", bare):
        return {"act": "go", "to": f"code/paper?id={here}"}
    if re.search(r"^(?:please )?(?:open |new |start |ouvre |nouveau |i want to |je veux )?(?:a |an |un |une |the |le |my )?(?:new |nouveau )?(?:(?:python )?notebook|carnet(?: python)?|code page|run (?:some )?(?:code|python)|(?:executer|lancer) du (?:code|python)|دفتر(?: (?:جديد|بايثون))?|تشغيل كود)$", bare):
        return {"act": "go", "to": "code"}
    m = re.search(r"^(?:please )?(?:find|search|look for|cherche|trouve)(?:[rz]| me| moi)?(?: for)? (?:an? |some |the |un |une |des |le |les )?(code|programs?|programmes?|repo(?:sitory|sitories|s)?|depots?|models?|modeles?|data ?sets?|jeux? de donnees|donnees) (?:about|on|for|of|to|that|sur|de|pour|qui) (.{2,100})$|^(?:ابحث عن|اعثر على) (كود|برنامج|نموذج|نماذج|بيانات|مجموعه بيانات) (?:حول|عن|ل|في) ?(.{2,100})$", bare)
    if m and not re.search(r"\b(?:my|mes|mon|on my shelves|sur mes etageres|here|ici)\b", bare):
        what, text = m[1] or m[3], _quote(re.sub(r"^(?:the|la|le|les|l) ", "", m[2] or m[4]))
        if re.match(r"(?:model|نم)", what):
            return {"act": "go", "to": f"code/hub?q={text}"}
        if re.match(r"(?:data|jeu|donnees|بيانات|مجموعه)", what):
            return {"act": "go", "to": f"code/hub?kind=datasets&q={text}"}
        return {"act": "go", "to": f"code/github?q={text}"}
    m = re.search(r"^(?:do i (?:still )?have|have i got|is there|est ce que j ai|ai je|y a t il|هل عندي|هل لدي)\s+(?:an? |the |any |un |une |des |le |la |les )?(.+?)(?: on (?:my |this )?(?:pc|computer|disk)| sur (?:mon|cet|ce) (?:pc|ordi\w*|disque))?\s*\??$", flat)
    if m and len(m[1].split()) < 8:
        return {"act": "have", "text": m[1]}
    m = re.search(r"^(?:please )?(?:convert|turn|change|transforme[rz]?|converti[rst]*|حول)\b.*?\b(?:to|into|in|en|vers|الى)\s+(?:an? |un )?(\w+)\b", flat)
    if m and m[1] in TO:
        return {"act": "convert", "to": TO[m[1]], "which": _which(flat, m[1])}
    m = re.search(r"^(?:please )?(?:send|share|envoie[rsz]?|envoyer|partage[rz]?|ارسل)\b.*?\b(phone|telephone|whatsapp|mail|email|e mail|الهاتف|واتساب)", flat)
    if m:
        return {"act": "share", "how": "phone" if m[1] in ("phone", "telephone", "الهاتف") else "whatsapp" if m[1] in ("whatsapp", "واتساب") else "mail", "which": _which(flat)}
    if re.match(r"^(?:print|imprime[rz]?|اطبع)\b", flat):
        return {"act": "share", "how": "print", "which": _which(flat)}
    m = MAKE.match(flat)
    rest = flat[m.end():] if m else ""
    if m and m[0].strip() and not re.match(r"(?:shelf|etagere)", rest):
        for names in KIND.values():
            for k in sorted(names, key=len, reverse=True):
                if re.match(rf"{re.escape(k)}s?\b(?! (?:of|from|de|du|over|sur) (?:\d|20))", rest):
                    return {"act": "template", "id": names[k]}
    return None
