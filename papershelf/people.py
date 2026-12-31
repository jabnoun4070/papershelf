"""Who did what: the names on the cover of a thesis, a report, an evaluation or a CV, each with its role, in French, English and Arabic.

What is read here is only a proposal. Nothing is kept before the reader says yes, and two spellings become one person only after a yes.
Only covers are read: a dedication or a page of thanks names a family, and that is nobody's business. Of a CV only the name is taken here; how to reach somebody is read by contacts.py.
Everything stays on this computer, in people.json.
"""
from __future__ import annotations

import difflib
import re
import secrets
import time
from functools import lru_cache
from collections import Counter
from pathlib import Path

from . import vault
from .metadata import fold

READ = 1                                        # raise it to have the covers read again
FILE = "people.json"
AR = re.compile(r"[\u0620-\u064a]")

# ---------- the words of a cover, without accents ----------
_BY = r"(?: (?:et|and)(?: \w+)? (?:soutenue?|defended))?(?: publi\w+)?(?: le [\d/. ]+)?"
ROLES = [                                       # the first that fits is taken: the narrow ones stand first
    ("cosupervisor", r"co ?-? ?(?:encadr\w+|direct\w+|supervis\w+|tut\w+|advis\w+)(?: (?:de |of |du )?(?:la )?(?:these|memoire|thesis|stage|recherches?))?(?: par)?|(?:thesis|phd|dissertation) co ?-? ?(?:supervis\w+|advis\w+|direct\w+)|(?:ال)?مشرفه? (?:ال)?مساعده?|مساعد مشرف"),
    ("host", r"(?:encadr\w+|supervis\w+|tut\w+) ?-? ?(?:de l.|d.|a l.|en |in the |at the )?(?:entreprise|societe|industri\w+|professionnel\w*|company|externe?)|(?:tut(?:eur|rice)|maitre|encadr\w+|responsable) de stage|(?:company|industrial|external|internship) (?:supervis\w+|advis\w+|tutor)"),
    ("supervisor", r"encadr(?:ee?s?|eure?s?|euses?|antes?|ants?|ement)(?: (?:a|au|chez) (?:l.|la )?.{2,30}? par| par)?(?: ?(?:universitaire|academique|pedagogique))?|sous (?:la )?(?:direction|supervision|responsabilite)(?: scientifique)?(?: de| du)?(?: la| l.)?|(?:dirigee?s?|supervisee?s?) par|(?:thesis |phd |academic |university )?(?:supervis(?:ed by|ors?|ion)|advis[eo](?:d by|rs?))|under the (?:supervision|direction) of|(?:thesis |research )?directors?|direct(?:eur|rice|eurs|rices)(?: ?/ ?\w+)? (?:de|du) (?:la )?(?:these|memoire|recherches?|projet|travail)|(?:تحت )?(?:اشراف|تاطير)(?: (?:الاستاذه?|الدكتوره?|الاساتذه|من طرف))?|(?:ال)?(?:مشرفه?|موطره?)(?:ا)?"),
    ("president", r"(?:president|chair)(?:e|man|woman|person)?(?:\(e\))?(?: ?/ ?chair| of the (?:jury|committee))?(?: (?:du|de) jury)?|(?:ال)?رييسه?(?:ا)?(?: اللجنه| لجنه المناقشه)?"),
    ("reviewer", r"rapport(?:eure?s?|euses?|rices?)(?:\((?:e|se|trice)\))?(?: externe| interne)?|(?:external |internal )?(?:reviewer|referee|reader)s?(?: \d)?|(?:ال)?مقرره?(?:ا)?"),
    ("examiner", r"examinat(?:eur|rice|eurs|rices)(?:\((?:e|trice)\))?(?: externe| interne)?|(?:external |internal )?examiners?(?: \d)?|(?:ال)?(?:مناقشه?|ممتحنه?)(?:ا)?"),
    ("guest", r"(?:membre )?invitee?s?(?:\(e\))?|(?:invited|guest)(?: member)?|(?:ال)?مدعوه?(?:ا)?"),
    ("jury", r"(?:membre|member)s?(?: (?:du|de|of the) (?:jury|committee))?|(?:ال)?عضوه?(?:ا)?"),
    ("author", r"(?:presente|realise|elabore|prepare|redige|soutenu|effectue|ecrit)(?:e|s|es)?(?: \w+ment)?" + _BY + r" par(?: (?:l.etudiante?|les etudiante?s|le candidat|la candidate))?|(?:presented|prepared|submitted|written|realized|realised|defended|elaborated|made)" + _BY + r" by(?: the)?(?: students?| candidate)?|par|by|(?:name|nom)(?: et prenoms?)? (?:of the |de l.|du )?(?:phd |doctoral |master )?(?:student|etudiante?|candidate?|doctorante?)|(?:phd |doctoral |master )?(?:student|candidate)s?|etudiante?s?|doctorante?|candidate?|auteure?s?|authors?|(?:من )?(?:اعداد|انجاز|تقديم)(?: (?:و ?تقديم )?)?(?:(?:ال)?طالب(?:ه|ات|ين|تين|تان|ان)?|الطلبه|الباحثه?)?|(?:ال)?طالبه?(?: الدكتوراه)?|الباحثه?"),
]
ROLES = [(k, re.compile(rf"(?:{r})(?![\w\u0620-\u064a])")) for k, r in ROLES]
OTHER = re.compile(r"(?:theme|sujet|intitulee?|titre|title|thesis title|topic|specialite|option|discipline|filiere|classe|parcours|annee|a ?\. ?u|academic year|university year|departement|department|entreprise|organisme|etablissement|soutenue?|defended|devant|before|le jury|jury|date|code|n|numero|student signature|signature|universite|university|effectue au|(?:ال)?(?:موضوع|عنوان|تخصص|شعبه|سنه|موسم)|نوقشت|لجنه|امام)(?![\w\u0620-\u064a])")
TITLED = re.compile(r"(?:theme|sujet|intitulee?(?: de la these)?|titre(?: de la these| du memoire)?|(?:thesis |project |report )?title|topic|(?:ال)?موضوع|(?:ال)?عنوان|بعنوان)\s*[:\-–]?\s*")
JURY = re.compile(r"(?:devant|before|membres|composition|in front of|لجنه|امام|المناقشه).{0,40}(?:jury|committee|commission|لجنه|المناقشه|من)|jury(?: d.examen)? ?(?:compose|:)|composed of")
LETTERS_ = re.compile(r"dedica|dedicace|remerciement|acknowledg|thanks|اهداء|شكر")
# words that no name contains: schools, degrees, grades, places of work
NOT = set("""universite university universitaire faculte faculty ecole school institut institute institution departement department laboratoire laboratory lab unite unit centre center ministere ministry republique republic
 enseignement superieur recherche scientifique education science sciences technologie technologies technology informatique computer engineering ingenieur ingenierie genie physique mathematiques chimie biologie economie economique gestion management
 professeur professor docteur doctor maitre conferences conference assistant assistante lecturer mca mcb maa mac prof these thesis memoire master licence license mastere doctorat doctorate phd diplome degree projet project rapport report
 annee year academique academic universitaire soutenu soutenue defended jury committee president rapporteur examinateur encadreur directeur directrice supervisor supervisors reviewer reviewers examiner theme sujet titre title specialite option classe parcours discipline
 author authors corresponding submitting signature student students director page tel fax email mail adresse address code numero entreprise societe company service hopital hospital ministre delegue date place current job mobile phone name birth degrees research published etudes fin cycle pour obtention vue
 jour mois compose devant par sous direction the of and for in to du des les une dans sur avec cas etude analyse abstract resume introduction chapitre table contents academy militaire military national nationale
 profil professionnel professional experience experiences formation competences skills summary curriculum vitae profile personal information personnelles informations objectif langues languages interests references contact about
 جامعه الجامعه كليه الكليه معهد المعهد وزاره الجمهوريه قسم التعليم العالي البحث العلمي العلوم الاداب اللغات تخصص السنه الجامعيه الموسم الجامعي مذكره اطروحه رساله لنيل شهاده الماستر الدكتوراه الماجستير الاستاذ الاستاذه الدكتور الدكتوره
 المناقشه اللجنه اعضاء لجنه نوقشت اجيزت بتاريخ دراسه استاذ محاضر مساعد التعليم الطالب الطالبه الطلبه اعداد اشراف مشرفا مناقشا رييسا مقررا عضوا عنوان موضوع في من على الى""".split())
SMALL = {"de", "del", "della", "da", "di", "ben", "bin", "ibn", "bint", "el", "al", "la", "le", "les", "van", "von", "der", "den", "dos", "du", "bel", "abou", "abu", "d", "l", "y", "e", "née", "nee", "epouse", "épouse", "ep", "ép", "ould"}
TITLE = re.compile(r"^(?:(?:assoc(?:iate)?|assist(?:ant)?|full)\.? ?)?(?:professeure?|professor|prof|pr|docteure?|doctor|dr|mrs|mr|ms|miss|mmes|mme|melles?|mlles?|mm|monsieur|messieurs|madame|mademoiselle|ing|eng|m)(?:\.|\b)(?:\s*(?:dr|pr|ing|eng)\b\.?)?[\s.,:]*", re.I)
TITLE_AR = re.compile(r"^(?:(?:[اأ] ?\. ?)?د ?\.|[اأ] ?\. ?|(?:ال)?[اأ]ستاذ(?:[ةه](?![\u0620-\u064a])|)|(?:ال)?دكتور(?:[ةه](?![\u0620-\u064a])|)|(?:ال)?طالب(?:[ةه](?![\u0620-\u064a])|)|(?:ال)?سيد(?:[ةه](?![\u0620-\u064a])|)|(?:ال)?آنسة)\s*[:.]*\s*")
GRADE = re.compile(r"\b(?:professeure?|professor|docteure?|maitre|maitresse|mca|mcb|maa|mab|mc|ma|hdr|assistant\w*|lecturer|ingenieure?|engineer|phd|enseignante?)\b|(?:استاذ|محاضر)")
PLACE = re.compile(r"\b(?:universit\w+|faculte|faculty|ecole|school|institut\w*|academy|academie)\b|جامعه|كليه|معهد|المدرسه")
WORKS = [("phd", r"\b(?:these|thesis|doctorate?|ph\.? ?d|dissertation)\b|دكتوراه|اطروحه"), ("master", r"\bmasters?\b|\bmagister\b|الماستر|الماجستير|ماجستير|ماستر"), ("engineer", r"\bingenieure?s?\b|\bengineer(?:ing)? (?:degree|diploma)|مهندس"),
         ("licence", r"\blicen[cs]e\b|\bbachelor\b|الاجازه|الليسانس"), ("project", r"projet de fin|\bpf[ea]\b|end.of.studies|graduation project|مشروع"), ("report", r"\brapport\b|\breport\b|\bstage\b|internship|تقرير")]
WORKS = [(k, re.compile(r)) for k, r in WORKS]
JUDGED = re.compile(r"(?:rapport|report|avis|evaluation).{0,40}(?:sur|on|of|de|d.evaluation).{0,30}(?:these|memoire|thesis|dissertation|manuscri)|تقرير.{0,30}(?:اطروحه|رساله|مذكره)")
YEAR = re.compile(r"(?<!\d)((?:19|20)\d\d)\s?[-–/]\s?((?:19|20)\d\d)(?!\d)")


# ---------- the lines of a page with their places ----------
def _printed(page) -> list:
    """The lines of a page of a PDF: [x0, y0, x1, y1, text], cut where a wide gap stands between two columns."""
    t = page.get_textpage()
    H, n = page.get_height(), t.count_chars()
    s, rows, run = t.get_text_range(), [], []
    if len(s) != n:                             # signs outside the usual planes: asked one by one
        s = "".join((t.get_text_range(i, 1) or " ")[:1] for i in range(n))

    def close():
        text = " ".join("".join(c for c, *_ in run).split())
        ink = [b for c, *b in run if c.strip()]
        if text and ink:
            rows.append([min(b[0] for b in ink), min(b[1] for b in ink), max(b[2] for b in ink), max(b[3] for b in ink), text])
        run.clear()
    for i, c in enumerate(s):
        if c in "\r\n\x02\ufffe":
            close()
            continue
        x0, y0, x1, y1 = t.get_charbox(i, loose=True)
        b = [x0, H - y1, x1, H - y0]
        ink = next((r for r in reversed(run) if r[0].strip()), None)
        if ink and c.strip():
            h = max(4.0, ink[4] - ink[2])
            if b[0] - ink[3] > 1.4 * h or b[2] < ink[1] - h or abs((b[1] + b[3]) - (ink[2] + ink[4])) > 1.1 * h:
                close()
        run.append((c, *b))
    close()
    return rows


def _seen(im) -> list:
    """The lines of a picture, read by the eyes: Latin or Arabic, whichever reader knows the line."""
    from . import eyes
    quads = eyes.find(im)
    crops = [eyes.take(im, q) for q in quads]
    latin, out = eyes.words(crops), []
    arabic = eyes.arabic(crops) if eyes.arabic_there() else [("", 0.0)] * len(crops)
    for q, l, (a, p) in zip(quads, latin, arabic):
        many = len(AR.findall(a))
        text = a if many > 2 and (p > l["sure"] - .1 or len(re.findall(r"[A-Za-zÀ-ÿ]", l["text"])) < many / 2) else l["text"]
        if (p if text is a else l["sure"]) < .55 or re.search(r"[\u2e80-\u9fff]", text):
            continue
        if text is a and re.search(r"\d{4}", l["text"]) and Counter(re.findall(r"\d", l["text"])) - Counter(re.findall(r"\d", a)):          # numbers are better known by the other reader
            text += " " + " ".join(re.findall(r"[\d/.\-–]{4,}", l["text"]))
        out.append([float(q[:, 0].min()), float(q[:, 1].min()), float(q[:, 0].max()), float(q[:, 1].max()), " ".join(text.split())])
    return out


def lines(out, m: dict, page: int, quick=False) -> list | None:
    """The lines of one page: from the text of a PDF, by the eyes for a picture, or from what the library read.
    quick: nothing, when only the eyes could tell: they take seconds for a page."""
    from . import eyes, seen
    from .library import paper_file, read_json
    got, pdf = [], paper_file(Path(out), m["id"])
    if pdf and "picture" not in (m.get("what") or "") and page not in (m.get("scanned") if isinstance(m.get("scanned"), list) else []) and not (m.get("scanned") is True):
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(pdf))
        try:
            got = _printed(doc[page - 1]) if page <= len(doc) else []
        finally:
            doc.close()
    text = " ".join(l[4] for l in got)
    if len(text) < 40 or len(AR.findall(text)) > .4 * len(text) or "\ufffd" in text and text.count("\ufffd") > 5:       # a scan, or Arabic whose letters stand in the wrong order
        if had := seen.of(out, m["id"], page):  # the library read it with the same eyes
            return had[0]
        if quick:
            return None
        if eyes.ready():
            from . import studio
            return _seen(studio.picture(out, m["id"], page).convert("RGB"))
    if got:
        return got
    return [[l[0], l[1], l[2], l[3], l[4]] for t in read_json(Path(out) / "papers" / m["id"] / "text.json", []) if t["p"] == page for l in t["l"]]


# ---------- names ----------
_FAR = str.maketrans("łŁøØđĐıħŧĸ", "llooddihtk")     # letters that have no accent to take off


def _flat(s: str) -> str:
    """The same names and houses are compared again and again: short words are remembered."""
    return _bare(s) if len(s) < 200 else _bare.__wrapped__(s)


@lru_cache(60_000)
def _bare(s: str) -> str:
    return " ".join(fold(s).translate(_FAR).replace("’", "'").replace("‐", "-").split())


def person(text: str) -> tuple[str, str] | None:
    """(the name as it is printed, what stood before it), or nothing when these words are no name."""
    t = " ".join(re.sub(r"^[\s\-–—•*·.:_،,]+|[\s\-–—•*·:;_،,/|(\[]+$", "", text.replace("\u0640", "")).split())
    before = ""
    for rule in (TITLE, TITLE_AR, TITLE, TITLE_AR):
        q = rule.match(t)
        if q and (rule is TITLE_AR or q[0][-1:] in " .:,;" or len(q[0]) > 1) and (q.end() == len(t) or rule is TITLE_AR or t[q.end()].isupper() or AR.match(t[q.end()])):
            before, t = (before + " " + q[0].strip(" .:,")).strip(), t[q.end():].strip()
    t = t.strip(" .,;:-–—")
    if not 4 <= len(t) <= 60 or re.search(r"[\d@/\\|=+<>{}\[\]!?%«»\"&]", t):
        return None
    parts = t.split()
    if AR.search(t):
        if not 2 <= len(parts) <= 7 or re.search(r"[A-Za-z]", t) or any(_flat(w) in NOT for w in parts) or max(len(w) for w in parts) < 3:
            return None
        return t, before
    if not 1 < len(parts) <= 7 or any(re.sub(r"^[dl]'|\W", "", _flat(w)) in NOT and not (w == "Du" and 0 < n < len(parts) - 1) for n, w in enumerate(parts)):      # Marc Du Plessis
        return None
    if sum(len(re.sub(r"\W", "", w)) > 2 for w in parts) < 1 or not all(w[0].isupper() or w[:2] in ("d'", "d’", "l'", "l’") and w[2:3].isupper() or w.lower().strip(".'’") in SMALL for w in parts):
        return None
    return (t, before) if any(w[0].isupper() and len(w) > 1 for w in parts) else None


def names(text: str) -> list[tuple[str, str, str]]:
    """The people in a piece of a line: [(name, title, what stands after it: a grade, a place)]."""
    text = " ".join(text.split())
    inner = re.search(r"[(\[]([^)\]]{2,60})[)\]]", text)
    if inner:
        text = (text[:inner.start()] + " , " + inner[1] + " , " + text[inner.end():])
    out = []
    for piece in re.split(r"\s*,\s*|\s*،\s*|\s*;\s*|\s+(?:&|et|and|و)\s+|\s+[-–—]\s+|\s{3,}", text):
        piece = piece.strip(" ,")
        if not piece:
            continue
        got = person(piece)
        if got and (not out or got[1] or not out[-1][2]):
            out.append([got[0], got[1], ""])
        elif out:
            out[-1][2] = (out[-1][2] + ", " + piece).strip(", ")
        elif not got:
            k = GRADE.search(_flat(piece))      # "Prof. Aya Selmi Professor": the grade follows without a comma
            if k and k.start() > 5 and (got := person(piece[:k.start()])):
                out.append([got[0], got[1], piece[k.start():]])
            else:
                return []
    return [tuple(x) for x in out]


def role(text: str) -> tuple[str, str, str, bool] | None:
    """(role, what stands after its word, the place named in it, was there a colon?) when a line begins with a role."""
    t = re.sub(r"^[\s\-–—•*·.=:]+", "", text)
    f = _flat(t)
    if len(f) != len(t):                        # letters that change their length: the words are counted instead
        t = f if AR.search(f) else " ".join(t.split())
    for k, rule in ROLES:
        q = rule.match(f)
        if not q:
            continue
        rest = t[q.end():] if len(t) == len(f) else f[q.end():]
        c = re.match(r"\s*[:：]\s*", rest)
        tail = rest[c.end():] if c else rest.strip()
        if k == "author" and q[0] in ("par", "by") and tail and not person(tail):
            return None
        where = re.search(r"encadr\w+ (?:a|au|chez) (?:l.|la )?(.{2,30}?) par$", q[0])
        place = t[q.start() + where.start(1):q.start() + where.end(1)] if where and len(t) == len(f) else ""
        return k, tail.strip(), place, bool(c)
    return None


# ---------- from lines to proposals ----------
def _row(a, b) -> bool:
    return min(a[3], b[3]) - max(a[1], b[1]) > .5 * min(a[3] - a[1], b[3] - b[1])


def _under(a, b) -> bool:
    return min(a[2], b[2]) - max(a[0], b[0]) > .25 * min(a[2] - a[0], b[2] - b[0])


def understand(rows: list, judged=False) -> dict:
    """What one page says: {rows: [{name, role, as, box}], title, place, when, work}."""
    rows = sorted(([*map(float, r[:4]), str(r[4])] for r in rows if str(r[4]).strip()), key=lambda r: (round(r[1] / 4), r[0]))
    flat = [_flat(r[4]) for r in rows]
    label = [role(r[4]) for r in rows]
    out, used = [], set()
    jury = next((r[1] for r, f in zip(rows, flat) if JURY.search(f)), None)

    def add(who, r, box, more="", place=""):
        name, before, after = who
        after = ", ".join(x for x in (after, more, place) if x)
        after = re.sub(r"\s+([,.])", r"\1", re.sub(r"(?:,\s*)+", ", ", after)).strip(" ,-–—:.")
        if len(_key(name)) < 2 and not AR.search(name):
            return
        if not any(_key(x["name"]) == _key(name) and x["role"] == r for x in out):
            out.append({"name": name, "role": r, "as": after[:90], "box": [round(v, 1) for v in box[:4]], **({"title": before} if before else {})})

    def beside(i):
        return [(j, r) for j, r in enumerate(rows) if j != i and _row(r, rows[i])]

    for i, (r, l) in enumerate(zip(rows, label)):
        if not l:
            continue
        k, rest, place, colon = l
        if rest and (got := names(rest)):       # the name stands after the word
            for w in got:
                add(w, k, r, place=place)
            used.add(i)
            if colon or not re.search(r"\w", rest):
                more = [j for j, _ in beside(i)]
                if not more:                    # a second name under the first one
                    _down(rows, label, flat, i, k, add, place, first=False)
            continue
        if rest and not re.fullmatch(r"\W*(?:\(.{2,40}\)|(?:de |du |a |au |- ?).{2,30})?\W*", rest) and not GRADE.search(_flat(rest)):
            continue                            # the word stands in a sentence
        note = re.sub(r"^\W+|\W+$", "", rest) if not person(rest) else ""
        same = [(j, x) for j, x in beside(i) if not label[j]]
        found = [(j, x, g) for j, x in same if (g := names(x[4]))]
        if found and not (k == "author" and not colon and len(rows) > 40):
            j, x, g = min(found, key=lambda v: abs((v[1][0] + v[1][2]) - (r[0] + r[2])) if colon else v[1][0] if not AR.search(v[1][4]) else -v[1][2])
            more = ", ".join(y[4] for n, y in sorted(same, key=lambda v: v[1][0]) if n != j and not any(g_[1] for g_ in names(y[4])))
            for w in g:
                add(w, k, x, ", ".join(v for v in (more, note) if v), place)
            used.update((i, j))
            continue
        used.add(i)
        _down(rows, label, flat, i, k, add, place)
    if jury is not None:                        # members of a jury whose role is not printed
        for i, r in enumerate(rows):
            if r[1] <= jury or i in used or label[i] or any(j in used and label[j] for j, _ in beside(i)):
                continue
            more = [x[4] for _, x in beside(i)]
            g = names(r[4])
            if g and (g[0][1] or any(GRADE.search(_flat(x)) for x in more)) and not any(label[j] for j, _ in beside(i)):
                add(g[0], "jury", r, ", ".join(more))
    head = " \n ".join(f for r, f in zip(rows, flat) if jury is None or r[1] < jury)
    got = {"rows": out, "title": _title(rows, flat, label) if len(head) < 1500 else "", "place": next((r[4] for r, f in zip(rows, flat) if PLACE.search(f) and re.search(r"universit|جامعه", f) and len(f) < 90 and not JURY.search(f)), ""), "when": _when(flat), "work": next((k for k, rule in WORKS if rule.search(head)), "")}
    if judged or JUDGED.search(" ".join(flat[:26])):
        got["work"] = "judged"
    return got


def _down(rows, label, flat, i, k, add, place, first=True):
    """The names under a word such as “Présenté par”, one below the other, as long as they are names."""
    r, last, n = rows[i], rows[i], 0
    high = r[3] - r[1]
    for j in sorted(range(len(rows)), key=lambda j: rows[j][1]):
        x = rows[j]
        if x[1] < last[1] + .4 * high or not (_under(r, x) or abs(x[0] - r[0]) < high):
            continue
        if x[1] - last[3] > (3.2 if not n else 2.2) * max(high, x[3] - x[1]) or label[j] or OTHER.match(flat[j].strip(" -:")):
            break
        g = names(x[4])
        if not g:
            break
        for w in g:
            add(w, k, x, place=place)
        last, n = x, n + 1
        if n > 7:
            break


def _when(flat: list) -> str:
    from .facts import DATE, day
    for f in flat:
        if re.search(r"soutenu|defended|defence|defense|presente|نوقشت|بتاريخ", f) and (m := DATE.search(f)) and (d := day(m)):
            return d
    for f in flat:
        if m := YEAR.search(f):
            a, b = sorted((m[1], m[2]))
            if int(b) - int(a) == 1:
                return f"{a}-{b}"
    for f in flat:
        if (m := re.search(r"(?:annee|year|le|du|on|سنه|^)\s*:?\s*(?:\d\d/\d\d/)?((?:19|20)\d\d)\s*$", f)):
            return m[1]
    return ""


PLAIN = re.compile(r"universit|facult|\becole\b|\bschool\b|institut|minist|republi|departe?ment|laborato|licen[cs]e|dipl[oa]m|obten|degree|annee|\byear\b|specialit|discipline|\boption\b|parcours|fulfil|requirement|submitted|soutenu|defended|jury|www|http|@|جامع|كليه|معهد|وزاره|الجمهوري|قسم|تخصص|شهاده|السنه|الموسم|نوقشت|dissertation|recherche scientifique|n° d|enterprise|^master|en vue|grade de|effectue")
KINDS = re.compile(r"^\W*(?:doctoral |phd |master'?s? |final |thesis )?(?:these|thesis|memoire|projet|rapport|report|project|dissertation)(?: (?:de|d.|of|report)?\s*(?:doctorat|master|projet|fin|stage|recherche|d.?annee|d.?etudes?|cycle|internship|ii?|2|report|l.?\w{0,3})\b)*\W*(?:\w{0,2})\W*$")


def _title(rows, flat, label) -> str:
    """The title of the work: under the word “Thème”, or else the largest lines that name neither a school nor a degree."""
    ok = [not label[i] and not PLAIN.search(f) and not KINDS.match(f) and not JURY.search(f) and len(f) > 3 and not re.fullmatch(r"[\W\d]+", f) for i, f in enumerate(flat)]
    ok = [k and not (TITLED.fullmatch(f) or re.match(r"(?:classe|class)\b", f)) for k, f in zip(ok, flat)]
    high = [r[3] - r[1] for r in rows]
    who = [bool(person(r[4])) and len(r[4].split()) < 5 for r in rows]        # a name begins no title, but “ET APPLIQUES” may end one

    def on(i):
        got, last = [i], i
        while True:
            step = rows[got[1]][1] - rows[got[0]][1] if len(got) > 1 else 1e9
            nxt = [j for j in range(len(rows)) if j not in got and ok[j] and _under(rows[last], rows[j]) and 0 < rows[j][1] - rows[last][1] < min(2.4 * max(high[last], high[j]), 1.2 * step) and .72 < high[j] / max(1e-6, high[i]) < 1.38]
            if not nxt or len(got) > 6:
                return got
            last = min(nxt, key=lambda j: rows[j][1])
            got.append(last)
    for i, f in enumerate(flat):
        if (m := TITLED.match(f)) and (len(f) < 32 or ":" in m[0]):
            rest = rows[i][4][m.end():].strip(" :«»\"“”") if len(f) == len(rows[i][4]) else ""
            if len(rest) > 8:
                more = [j for j in range(len(rows)) if ok[j] and _under(rows[i], rows[j]) and 0 < rows[j][1] - rows[i][1] < 1.9 * high[i]]
                return " ".join([rest, *(rows[j][4] for j in more[:2])])[:300]
            below = [j for j in range(len(rows)) if ok[j] and _under(rows[i], rows[j]) and 0 < rows[j][1] - rows[i][3] + 2 < 6 * high[i]]
            if not below:
                below = [j for j in range(len(rows)) if ok[j] and 0 < rows[j][1] - rows[i][3] + 2 < 6 * high[i]]
            if below:
                return _neat(" ".join(rows[j][4] for j in on(min(below, key=lambda j: rows[j][1]))))
    best = ([], 0.0)
    for i in range(len(rows)):
        if ok[i] and not who[i]:
            g = on(i)
            v = sum((rows[j][2] - rows[j][0]) * high[j] ** 1.6 for j in g)
            if v > best[1] and len(" ".join(rows[j][4] for j in g).split()) > 2:
                best = (g, v)
    return _neat(" ".join(rows[j][4] for j in best[0]))


def _neat(t: str) -> str:
    if re.match(r"\W*\d+\W", t) and "," in t or len(t) > 280:      # an entry of a list, or a paragraph
        return ""
    return re.sub(r"\s+", " ", t).strip(" *:-–—«»\"“”|")[:300]


# ---------- one book ----------
def is_cv(m: dict, flat: list) -> bool:
    name, text = _flat(Path(m.get("file") or "").stem), " \n ".join(flat[:60])
    return bool(re.search(r"(?:^|[\W_])(?:cv|resume|curriculum)(?:[\W_]|$)", name) or re.search(r"curriculum vitae|السيره الذاتيه|^c\.?v\.?$", text, re.M)) and bool(re.search(r"experience|education|formation|diplome|degrees|competence|skills|research|recherche|profil|السيره", text))


def owner(rows: list) -> dict | None:
    """Whose CV it is: after “Name:”, or the largest name near its top."""
    top = sorted(rows, key=lambda r: r[1])[:14]
    for r in top:
        m = re.match(r"\s*(?:full |nom et pre)?(?:name|noms?(?: et prenoms?)?|(?:ال)?اسم(?: و ?اللقب)?)\s*:\s*", _flat(r[4]))
        if m and (g := person(r[4][m.end():] if len(_flat(r[4])) == len(r[4]) else _flat(r[4])[m.end():])):
            return {"name": g[0], "role": "cv", "as": "", "box": [round(v, 1) for v in r[:4]]}
    near = []
    for n, r in enumerate(top[:9]):
        t = re.sub(r"\s*[|·(—–].*$", "", r[4])
        t = " ".join(w.capitalize() if w.islower() and any(x.isupper() for x in t) else w for w in t.split())      # "VASTEL orlane"
        if (g := person(t)):
            near.append((r[3] - r[1] - .02 * n * (r[3] - r[1]), n, g, r))
    if not near:
        return None
    _, _, g, r = max(near, key=lambda v: (v[0], -v[1]))
    return {"name": g[0], "role": "cv", "as": "", "box": [round(v, 1) for v in r[:4]]}


def look(out, m: dict, again=False, quick=False) -> dict | None:
    """The proposals for one book, read once and then remembered beside it."""
    from .library import read_json, write_json
    if m.get("private"):
        return {"rows": [], "private": True}
    kept = Path(out) / "papers" / m["id"] / "cover.json"
    old = read_json(kept, None)
    if old and old.get("v") == READ and not again and not old.get("none"):
        return old
    many, best = len(m.get("pages") or [1]), None
    if "picture" in (m.get("what") or "").lower():      # a cover that was photographed
        from . import posted
        if best := posted.read(out, m).get("cover"):
            many = 0
        elif m.get("kind") == "Picture":
            return None
    for page in range(1, min(3, many) + 1):
        if page > 1 and "picture" in (m.get("what") or ""):
            break
        rows = lines(out, m, page, quick)
        if rows is None:
            if page == 1:
                return None
            break
        flat = [_flat(r[4]) for r in rows]
        if page > 1 and LETTERS_.search(" ".join(flat[:4])):      # thanks and dedications are not read
            continue
        if page == 1 and is_cv(m, flat):
            who = owner(rows)
            best = {"rows": [who] if who else [], "title": "", "place": "", "when": "", "work": "cv"}
        elif page > 1 and len(" ".join(flat)) > 1600:             # a full page of text is no cover
            continue
        else:
            best_ = understand(rows if len(rows) < 90 else rows[:40])
            if best_["work"] != "judged" and len(" ".join(flat)) > 2600:
                best_["rows"] = []
            best = best_ if best is None or len(best_["rows"]) > len(best["rows"]) else best
        if best and best["rows"]:
            best.setdefault("p", page)
            if len(best["rows"]) > 1 or best["work"] in ("cv", "judged"):
                break
    best = best or {"rows": [], "title": "", "place": "", "when": "", "work": ""}
    if best["work"] == "judged":                # a report about somebody's thesis: who is judged did not write it
        for r in best["rows"]:
            r["role"] = "judged" if r["role"] == "author" else r["role"]
        if not any(r["role"] == "reviewer" for r in best["rows"]):
            for a in (m.get("authors") or [])[:1]:
                if (g := person(a)) and not any(_key(g[0]) == _key(r["name"]) for r in best["rows"]):
                    best["rows"].append({"name": g[0], "role": "reviewer", "as": "", "file": 1})
        best["title"] = ""
    best["v"] = READ
    best.setdefault("p", 1)
    write_json(kept, best)
    return best


# ---------- one person, several spellings ----------
def _key(name: str) -> frozenset:
    """The words of a name in any order, without accents, titles and single letters."""
    t = re.split(r"\b(?:nee|epouse|ep)\b", _flat(name).replace("'", " "))[0]
    return frozenset(w for w in re.findall(r"[\w\u0620-\u064a]+", t) if len(w) > 1 and w not in SMALL or AR.search(w))


def alike(a: str, b: str) -> int:
    """2: the same name. 1: perhaps the same person, which only the reader can say. 0: no."""
    x, y = _key(a), _key(b)
    if not x or not y:
        return 0
    if x == y:
        return 2
    both = x & y
    if len(both) > 1 and (x < y or y < x):      # one more surname
        return 1
    if bool(AR.search(a)) != bool(AR.search(b)):
        from .agenda import sound
        p, q = ({s.replace("g", "k") for w in k if len(s := sound(w)) > 1} for k in (x, y))      # قرمود is Garmoud
        return int(len(p & q) > 1 and (p <= q or q <= p))
    if len(x) == len(y) and len(x) > 1 or len(both) > 1:
        left, right = sorted(x - y), sorted(y - x)
        if left and len(left) == len(right) == 1 and both and difflib.SequenceMatcher(None, left[0], right[0]).ratio() > .72:
            return 1                            # Khaoula and Khawla
    return 0


# ---------- what the reader said yes to ----------
def load(out) -> dict:
    d = vault.shaped(vault.load(Path(out) / FILE, {}), who=list, books=dict, no=list, apart=list)
    return {"who": [p for p in d.get("who", []) if isinstance(p, dict) and p.get("id") and p.get("name")], "books": {k: v for k, v in d.get("books", {}).items() if isinstance(v, dict)}, "no": d.get("no", []), "apart": d.get("apart", [])}


def _save(out, d) -> None:
    used = {r["who"] for b in d["books"].values() for r in b.get("rows", [])}
    d["who"] = [p for p in d["who"] if p["id"] in used]
    vault.save(Path(out) / FILE, d)


def _known(d: dict, name: str) -> tuple[dict | None, list]:
    """(the person of this name, those whose name is near)."""
    exact, near = None, []
    for p in d["who"]:
        k = max(alike(name, n) for n in [p["name"], *p.get("also", [])])
        if k == 2:
            exact = exact or p
        elif k == 1:
            near.append(p)
    return exact, near


def propose(out, m: dict, again=False) -> dict:
    """What the card of a book shows: what was kept, or what was read and waits for a yes."""
    d = load(out)
    by = {p["id"]: p for p in d["who"]}
    mine = d["books"].get(m["id"])
    if mine and not again:
        return {"state": "kept", **{k: mine.get(k) or "" for k in ("title", "place", "when", "work")}, "rows": [{**r, "name": by[r["who"]]["name"]} for r in mine.get("rows", []) if r["who"] in by]}
    got = look(out, m, again)
    rows = []
    for r in got["rows"]:
        exact, near = _known(d, r["name"])
        near = [p for p in near if [p["id"], _flat(r["name"])] not in d["apart"]]
        rows.append({**r, **({"known": {"id": exact["id"], "name": exact["name"], "n": _count(d, exact["id"])}} if exact else {"near": [{"id": p["id"], "name": p["name"], "n": _count(d, p["id"])} for p in near[:2]]} if near else {})})
    if mine:                                    # asked again: what was kept stands, and what is new is shown with it
        have = {(r["who"], r["role"]) for r in mine.get("rows", [])}
        rows = [{**r, "name": by[r["who"]]["name"], "known": {"id": r["who"], "name": by[r["who"]]["name"], "n": _count(d, r["who"])}} for r in mine["rows"] if r["who"] in by] + [r for r in rows if (r.get("known", {}).get("id"), r["role"]) not in have]
    return {**{k: got.get(k) or "" for k in ("title", "place", "when", "work")}, "p": got.get("p", 1), "rows": rows, "state": "no" if m["id"] in d["no"] else "asks", "private": bool(got.get("private"))}


def _count(d, who) -> int:
    return sum(any(r["who"] == who for r in b.get("rows", [])) for b in d["books"].values())


ALL = [k for k, _ in ROLES] + ["cv", "judged"]


def keep(out, bid: str, rows: list, more: dict) -> dict:
    """The reader said yes to these rows. Each has a name and a role; “as_” is the person that the reader chose for it, “apart” those that it is not."""
    with vault.LOCK:
        d = load(out)
        by, new = {p["id"]: p for p in d["who"]}, []
        for r in rows[:40]:
            name = " ".join(str(r.get("name") or "").split())[:90]
            if len(name) < 2 or r.get("role") not in ALL:
                continue
            p = by.get(str(r.get("who") or "")) or _known(d, name)[0]
            if not p:
                p = {"id": "p" + secrets.token_hex(4), "name": name}
                d["who"].append(p)
                by[p["id"]] = p
            elif _key(name) not in [_key(n) for n in [p["name"], *p.get("also", [])]]:
                p["also"] = [*p.get("also", []), name][:12]
            for x in r.get("apart") or []:
                if [x, _flat(name)] not in d["apart"]:
                    d["apart"].append([str(x), _flat(name)])
            row = {"who": p["id"], "role": r["role"], **({"as": str(r["as"])[:90]} if r.get("as") else {}), "p": int(r.get("p") or 1)}
            if not any(x["who"] == row["who"] and x["role"] == row["role"] for x in new):
                new.append(row)
        if not new:
            raise ValueError("Keep at least one name, or press “None of them”.")
        d["books"][bid] = {"rows": new, "at": int(time.time()), **{k: str(more.get(k) or "")[:300] for k in ("title", "place", "when", "work") if more.get(k)}}
        d["no"] = [b for b in d["no"] if b != bid]
        _save(out, d)
    return d


def do(out, b: dict) -> None:
    """The small changes: none of them, forget, one person, another name."""
    with vault.LOCK:
        d, what = load(out), b.get("do")
        by = {p["id"]: p for p in d["who"]}
        if what == "no":
            d["books"].pop(str(b["id"]), None)
            d["no"] = [*[x for x in d["no"] if x != b["id"]], str(b["id"])][-5000:]
        elif what == "open":                    # ask me about this book again
            d["no"] = [x for x in d["no"] if x != b["id"]]
        elif what == "name":
            name = " ".join(str(b.get("name") or "").split())[:90]
            if len(name) < 2:
                raise ValueError("Write a name.")
            p = by[str(b["who"])]
            p["also"] = [n for n in dict.fromkeys([*p.get("also", []), p["name"]]) if _key(n) != _key(name)][:12]
            p["name"] = name
        elif what == "join":                    # two spellings, one person
            a, c = by[str(b["who"])], by[str(b["with"])]
            if a is c:
                return
            a["also"] = [n for n in dict.fromkeys([*a.get("also", []), c["name"], *c.get("also", [])]) if n != a["name"]][:12]
            for x in d["books"].values():
                seen = []
                for r in x.get("rows", []):
                    r["who"] = a["id"] if r["who"] == c["id"] else r["who"]
                    if not any(s["who"] == r["who"] and s["role"] == r["role"] for s in seen):
                        seen.append(r)
                x["rows"] = seen
        elif what == "apart":
            d["apart"].append([str(b["who"]), _flat(by[str(b["with"])]["name"])])
        elif what == "forget":                  # a person with everything that was kept about them
            for k, x in list(d["books"].items()):
                x["rows"] = [r for r in x.get("rows", []) if r["who"] != b["who"]]
                if not x["rows"]:
                    d["books"].pop(k)
                    d["no"].append(k)
        else:
            raise ValueError("This is not known here.")
        _save(out, d)


def pairs(d: dict) -> list:
    """Two people of the list who may be one."""
    out = []
    for i, a in enumerate(d["who"]):
        for b in d["who"][i + 1:]:
            if any(alike(x, y) for x in [a["name"], *a.get("also", [])] for y in [b["name"], *b.get("also", [])]) and [a["id"], _flat(b["name"])] not in d["apart"] and [b["id"], _flat(a["name"])] not in d["apart"]:
                out.append([a["id"], b["id"]])
    return out[:40]


SCHOOL = re.compile(r"universit|facult|\becole\b|\bschool\b|\binstitut|ministe?r|جامع|كليه|معهد|وزاره")
PIECE = re.compile(r"\bthese\b|\bthesis\b|memoire|projet de fin|\bpf[ea]\b|diplome|dissertation|graduation|internship report|rapport de stage|مذكره|اطروحه|لنيل|شهاده|تخرج")


def cover(out, m: dict, passages: list) -> int:
    """2 when a cover is there that names people, or a picture that looks like one and that the eyes should read. Cheap: it is asked for every file of the library."""
    if m.get("private") or m.get("kind") in ("Code", "Data", "Email", "Exercises and exams", "Magic book"):
        return 0
    try:
        got = look(out, m, quick=True)
    except (OSError, RuntimeError, ValueError, KeyError):
        got = None
    if got:
        return 2 * bool(got["rows"])
    flat = [_flat(l[4]) for t in passages if t["p"] == 1 for l in t["l"]]
    text = " \n ".join(flat)
    n = sum(bool(JURY.search(f)) or bool((r := role(f)) and (r[3] or not r[1])) for f in flat) + len(set(re.findall(r"(?:realise|presente|prepare|elabore)e?s? par|encadre?\w* par|devant le jury|sous la direction|supervised by|اعداد|اشراف", text)))
    return 2 if n > 1 or len(text) < 2600 and SCHOOL.search(text) and (n or PIECE.search(text)) else 0


# ---------- for the page of people ----------
def _library(out) -> tuple[dict, dict]:
    from .remind import _script
    facts = _script(Path(out), "facts.js").get("of") or {}
    return {p["id"]: p for p in _script(Path(out), "library.js").get("papers", [])}, facts


def waiting(out, papers=None, facts=None, d=None) -> list[str]:
    """The books whose cover names somebody and that the reader has not decided yet."""
    from .library import read_json
    if papers is None:
        papers, facts = _library(out)
    d = d or load(out)
    done, l = {*d["books"], *d["no"]}, []
    for i, p in papers.items():
        if i in done or p.get("private") or p.get("edition_of") or (facts.get(i) or {}).get("cover", 0) < 2:
            continue
        got = read_json(Path(out) / "papers" / i / "cover.json", None)
        if not got or got.get("v") != READ or got["rows"]:
            l.append(i)
    return l


def about(out) -> dict:
    papers, facts = _library(out)
    user = {k: v for k, v in vault.load(Path(out) / "user.json", {}).items() if isinstance(v, dict)}
    d = load(out)
    who = {p["id"]: {**p, "rows": []} for p in d["who"]}
    for i, b in d["books"].items():
        if i not in papers:                     # its file is away: what was kept waits for it
            continue
        t = user.get(i, {}).get("title") or b.get("title") or papers[i]["title"]
        for r in b.get("rows", []):
            if r["who"] in who:
                who[r["who"]]["rows"].append({"book": i, "title": t, "role": r["role"], "as": r.get("as", ""), "when": b.get("when", ""), "work": b.get("work", ""), "p": r.get("p", 1)})
    l = sorted((p for p in who.values() if p["rows"]), key=lambda p: (-len({r["book"] for r in p["rows"]}), _flat(p["name"])))
    here = {p["id"] for p in l}
    wait = waiting(out, papers, facts, d)
    return {"who": l, "pairs": [x for x in pairs(d) if x[0] in here and x[1] in here], "waiting": [{"id": i, "title": user.get(i, {}).get("title") or papers[i]["title"], "file": papers[i]["file"]} for i in wait]}


def look_all(out, step) -> str:
    """Read every cover that waits, one after the other."""
    from . import folk, keeper
    from .library import write_json
    papers, facts = _library(out)
    l, n = waiting(out, papers, facts), 0
    for k, i in enumerate(l):
        step(k, len(l), "covers")
        try:
            got = look(out, papers[i])
            if got is None:                     # no line of it can be read. It is written down, or the same file would wait again after every run
                write_json(Path(out) / "papers" / i / "cover.json", {"v": READ, "none": 1, "rows": [], "title": "", "place": "", "when": "", "work": "", "p": 1})
            elif got["rows"]:
                n += 1
                folk.reread(out, i)             # the book of people learns it at once
        except keeper.Stopped:
            raise
        except Exception as e:                  # one odd file never ends the work for all the others
            print(f"A cover could not be read: {type(e).__name__}", flush=True)
    step(len(l), len(l), "covers")
    return "covers"


# ---------- questions ----------
SAY = {"author": ("wrote", "a écrit", "كتب"), "supervisor": ("supervised", "a encadré", "أشرف على"), "cosupervisor": ("co-supervised", "a co-encadré", "شارك في الإشراف على"), "host": ("supervised in the company", "a encadré en entreprise", "أشرف في المؤسسة على"),
       "president": ("chaired the jury of", "a présidé le jury de", "ترأس لجنة"), "reviewer": ("reviewed", "a été rapporteur de", "كان مقررا لـ"), "examiner": ("examined", "a été examinateur de", "ناقش"), "guest": ("was invited to the jury of", "a été invité au jury de", "كان مدعوا في لجنة"),
       "jury": ("was in the jury of", "a fait partie du jury de", "كان عضوا في لجنة"), "cv": ("is the person of the CV", "est la personne du CV", "هو صاحب السيرة الذاتية"), "judged": ("is the author judged in", "est l’auteur évalué dans", "هو صاحب العمل المقيَّم في")}
ASKS = [("cosupervisor", r"co ?-?(?:encadr|supervis|direct|direc)"), ("supervisor", r"encadr|supervis|directeur|directrice|dirige|advis|اشرف|مشرف|موطر|اطر"), ("president", r"\bpreside|president|chaired|chair\b|تراس|رييس"), ("reviewer", r"rapporteur|review|referee|evalue|مقرر"),
        ("examiner", r"examinat|examin|ناقش|مناقش"), ("jury", r"\bjury\b|committee|commission|لجنه"), ("author", r"\b(?:wrote|written|author|ecrit|auteur|redige|presente|theses? (?:of|by|de))\b|كتب|مولف|صاحب")]
ASKS = [(k, re.compile(r)) for k, r in ASKS]
WHO = re.compile(r"^(?:tell me |dis moi |do you know |sais tu |and |et )?(?:who|whom|whose|qui|quels? (?:est|sont|encadr|rapport|examin|membre)|by whom|par qui|من(?! (?:فضلك|اجل))|هل تعرف)\b")


def _whole(out) -> dict:
    """Who did what, from the covers: what the reader confirmed, and what was read and nobody has checked yet."""
    from . import folk
    d = load(out)
    who, books = {p["id"]: p for p in d["who"]}, dict(d["books"])
    if (Path(out) / folk.FILE).exists():
        for c in folk.about(out)["cards"]:
            for w in c.get("works", []):
                if w["work"] != "paper" and w["b"] not in d["books"] and w["b"] not in d["no"]:
                    who[c["id"]] = {"id": c["id"], "name": c["name"], "also": c.get("also", [])}
                    books.setdefault(w["b"], {"rows": [], "work": w["work"], "title": "", "read": 1})["rows"].append({"who": c["id"], "role": w["role"], "as": "", "p": w["p"]})
    return {**d, "who": list(who.values()), "books": books}


def asked(out, text: str, flat: str) -> dict | None:
    """A question about who did what, answered from the covers. Nothing when it is no such question."""
    d = _whole(out)
    if not d["books"] or len(flat) > 200:
        return None
    bare = " ".join(re.sub(r"[^\w\s-]+", " ", flat.replace("'", " ")).split())
    words = set(re.findall(r"\w+", bare))
    papers = _library(out)[0]
    who = [(len(k & words), p) for p in d["who"] for k in [_key(n) for n in [p["name"], *p.get("also", [])]]]
    top = max((n for n, _ in who), default=0)
    named = list({p["id"]: p for n, p in who if n == top}.values()) if top else []
    if len(named) > 3 or top == 1 and (len(named) > 2 or len(bare.split()) > 7):      # one common word is not enough to be sure who is meant
        named = []
    kind = next((k for k, rule in ASKS if rule.search(bare)), None)
    asks = bool(WHO.match(bare))
    if not named or not kind and not asks and not re.search(r"^(?:what do (?:i|you|we) (?:have|know)|show me everything|que sais tu|qu est ce que (?:j ai|tu sais)|ماذا (?:تعرفين|لدينا))", bare):
        return None
    ids, rows = {p["id"] for p in named}, []
    by = {p["id"]: p["name"] for p in d["who"]}
    jury = ("president", "reviewer", "examiner", "jury", "guest")
    fits = lambda r: not kind or r == kind or kind == "jury" and r in jury or kind == "supervisor" and r in ("cosupervisor", "host") or kind == "author" and r in ("author", "judged")
    if asks and kind and kind != "author":      # who supervised the thesis of ...
        for i, b in d["books"].items():
            if i in papers and any(r["who"] in ids and r["role"] in ("author", "judged") for r in b["rows"]):
                rows += [(r["role"], by[r["who"]], i, r.get("p", 1), b.get("title") or papers[i]["title"], r.get("as", "")) for r in b["rows"] if fits(r["role"]) and r["who"] in by]
        if rows:
            return {"act": "who", "way": "of", "names": [p["name"] for p in named], "rows": rows[:24]}
    for i, b in d["books"].items():             # what did this person supervise, who is this person
        if i in papers:
            rows += [(r["role"], by[r["who"]], i, r.get("p", 1), b.get("title") or papers[i]["title"], ", ".join(by[x["who"]] for x in b["rows"] if x["role"] in ("author", "judged") and x["who"] != r["who"] and x["who"] in by)) for r in b["rows"] if r["who"] in ids and fits(r["role"])]
    if not rows and not kind:
        return None
    first = {(r[0], r[1], r[5]) for r in rows if d["books"][r[2]].get("work") != "judged"}
    rows = [r for r in rows if d["books"][r[2]].get("work") != "judged" or r[0] in ("judged", "reviewer") or (r[0], r[1], r[5]) not in first]      # a report about a thesis repeats its names
    return {"act": "who", "way": "by", "names": [p["name"] for p in named], "rows": rows[:24], "kind": kind}


def answer(q: dict, T):
    """What Warqa says to it: the names first, then the pages where they stand."""
    lang = T(0, 1, 2)
    seen, l = set(), []
    for r, name, book, page, title, more in q["rows"]:
        if q["way"] == "of":
            if (r, _key(name)) not in seen:
                seen.add((r, _key(name)))
                l.append(f"{name} ({ROLE[r][lang]})")
        elif (name, r, book) not in seen:
            seen.add((name, r, book))
            l.append(f"{name} {SAY[r][lang]} “{title[:90]}”" + (f" ({more})" if more else ""))
    if not l:
        yield {"say": T(f"On the covers that I read, I find nothing like that for {', '.join(q['names'])}.", f"Sur les couvertures que j’ai lues, je ne trouve rien de tel pour {', '.join(q['names'])}.", f"في الأغلفة التي قرأتها لا أجد شيئا كهذا عن {'، '.join(q['names'])}.")}
        return
    yield {"say": T(", ".join(l) if q["way"] == "of" else "; ".join(l), ", ".join(l) if q["way"] == "of" else " ; ".join(l), "، ".join(l) if q["way"] == "of" else "؛ ".join(l)) + T(". It stands on the covers.", ". C’est écrit sur les couvertures.", ". هذا مكتوب على الأغلفة.")}
    pages = {}
    for r, name, book, page, title, more in q["rows"]:
        pages.setdefault(book, {"id": book, "title": title, "page": page, "text": f"{name}: {ROLE[r][lang]}"})
    yield {"from": list(pages.values())[:8]}


ROLE = {"author": ("author", "auteur", "المؤلف"), "supervisor": ("supervisor", "encadrant", "المشرف"), "cosupervisor": ("co-supervisor", "co-encadrant", "المشرف المساعد"), "host": ("supervisor in the company", "encadrant en entreprise", "المشرف في المؤسسة"), "president": ("president of the jury", "président du jury", "رئيس اللجنة"),
        "reviewer": ("reviewer", "rapporteur", "المقرر"), "examiner": ("examiner", "examinateur", "المناقش"), "guest": ("guest", "invité", "مدعو"), "jury": ("member of the jury", "membre du jury", "عضو اللجنة"), "cv": ("CV", "CV", "سيرة ذاتية"), "judged": ("author who is judged", "auteur évalué", "صاحب العمل المقيَّم")}
