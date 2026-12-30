"""The address book that fills itself: who holds which post, where, and how to reach them.

It reads what people write about themselves: the signature under a mail, a box “for information, contact”, the mails inside a forwarded mail, the head and the foot of a letter, a CV, the column “in charge” of a table. French, English and Arabic.
Every line remembers the mail or the page where it was read. What the reader corrects stands above what was read, and stays.
A mail that looks like a trap teaches nothing here: a signature is easily invented. Everything stays on this computer, in contacts.json.
"""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
from pathlib import Path

from . import vault
from .people import AR, NOT, _flat, _key, alike, person

READ = 1                                        # raise it to have everything read again
FILE = "contacts.json"
LOCK, _SEEN, _MADE = threading.RLock(), {}, {}

# ---------- the words ----------
_AR = r"[\u0620-\u064a]"
POST = re.compile(r"\b(?:vice[ -]?)?(?:president|presidente|chancellor|rector|recteur|rectrice)\b(?! du jury)|\bsecretaires?\b(?: general\w*)?|\bsecretary(?: general)?\b|\b(?:co[ -]?)?(?:direct(?:eur|rice|or)|managing director)\b|\bdoyen(?:ne)?\b|\bdean\b|\bchef(?:fe)? (?:de|du|d)\b|\bhead of\b|\bresponsables?\b|\b(?:\w+ )?managers?\b"
                  r"|\bchief \w+(?: \w+)? officer\b|\b(?:ceo|cto|cfo|coo|cio)\b|\bprofesse?ure?\b(?! \w+ [A-Z])|\bprofessor\b|\bmaitre[ -](?:assistante?|de conferences)\b|\bassistante? (?:professor|contractuel\w*|technolog\w*|direct\w+)|\blecturer\b|\benseignante?(?:[ -]chercheur\w*)?\b|\bteacher\b|\bingenieure?\b|\bengineer\b|\bdoctorante?\b|\b(?:phd|doctoral) (?:student|candidate)\b"
                  r"|\bpost ?-?doc\w*\b|\bcherche(?:ur|use)\b|\bresearch(?:er| fellow| assistant| associate)\b|\bcoordinat(?:eur|rice|or)\b|\bcharge(?:e)? (?:de|d)\b|\bconseill(?:er|ere)\b|\b(?:\w+[ -])?editor(?:[ -]in[ -]chief)?\b|\b(?:general |program |programme |conference |technical |publication |local |publicity )?(?:co-?)?chairs?\b|\bavocate?\b|\blawyer\b|\bcomptable\b|\baccountant\b|\bgerante?\b"
                  r"|\badministrat(?:eur|rice|or)\b|\btechnicien(?:ne)?\b|\b(?:software |web )?developer\b|\bdeveloppeu(?:r|se)\b|\bconsultante?\b|\b(?:co-?)?found(?:er|ing)\b|\bcommercial\b|\bdocteur en\b|\bphysician\b|\bmedecin\b|\bpharmacien(?:ne)?\b|\barchitecte?\b|\bofficer\b|\btreasurer\b|\btresori(?:er|ere)\b"
                  rf"|(?<!{_AR})(?:ال)?(?:(?:كاتب|كاتبه) (?:ال)?عام[هة]?|مدير[هة]?(?: (?:ال)?عام[هة]?)?|(?:نايب|نايبه) (?:ال)?رييس[هة]?|رييس[هة]?|عميد[هة]?|منسق[هة]?|استاذ[هة]?|مهندس[هة]?|مسوول[هة]?|مستشار[هة]?|سكرتير[هة]?|باحث[هة]?)(?!{_AR})")
GRADE = re.compile(r"professe?ur|professor|maitre|assistante? (?:prof|contr|tech)|lecturer|enseignant|teacher|doctora|phd|docteur en|استاذ|باحث")      # a grade, beside which a post may stand
UNIT = re.compile(r"\b(?:service|departe?ment|division|direction|bureau|office|unite|unit|cellule|laboratoire|laboratory|lab|research group|equipe|team|ecole doctorale|doctoral school|secretariat|bibliotheque|library|decanat)\b"
                  rf"|(?<!{_AR})(?:ال)?(?:مصلحه|قسم|اداره|مكتب|مخبر|وحده|مدرسه الدكتوراه|كتابه)(?!{_AR})")
ORG = re.compile(r"\b(?:institut(?:es?|s|ions?)?|universit(?:e|es|y|ies|at|a)|univ|facult(?:e|es|y|ies)|ecole|school|college|academy|academie|minist(?:ere|ry)|societe|company|entreprise|hopital|hospital|clinique|clinic|chu|banque|bank|fondation|foundation|association|agence|agency|centre|center|polytechni\w+|lycee|commissariat|municipalite|cabinet|groupe|group|press|publishing|conference)\b"
                 r"|\b(?:sarl|suarl|s\.a\.?|sas|ltd|limited|llc|gmbh|kgaa|inc|corp|plc|b\.v|spa|srl|ag & co)\b\.?"
                 rf"|(?<!{_AR})(?:ال)?(?:معهد|جامعه|كليه|وزاره|مدرسه|شركه|مستشفي|بنك|مركز|جمعيه|بلديه|مندوبيه)(?!{_AR})")
LEGAL = re.compile(r"\b(?:sarl|suarl|sas|ltd|limited|llc|gmbh|kgaa|inc|corp|plc|b\.v|srl|ag)\b\.?")
STREET = re.compile(r"\b(?:avenue|av\.?|rue|route|boulevard|bd|street|st\.|road|rd\.?|\w*strasse|\w*straße|str\.|\w*platz|plaza|place|b ?\.? ?p ?\.? ?\d+|bp|p\.? ?o\.? ?box|cedex|zone industrielle|immeuble|campus|cite)\b(?=.*\d)|(?:شارع|نهج|ص ?\. ?ب|طريق)(?=.*\d)")
CLOSE = re.compile(r"^\W*(?:-- ?$|cordialement|bien (?:cordialement|a vous)|(?:tres )?cordialement|crd(?:l?t)?\b|sinceres? salutations|salutations|respectueusement|amicalement|merci|(?:best|kind|warm|with best|with kind) regards|regards|sincerely|yours|thanks|thank you|cheers|best,?$|mit freundlichen|veuillez agreer|مع (?:فايق )?(?:التقدير|الشكر|التحيه|خالص)|وتفضلوا|تحياتي|والسلام|شكرا)")
CALL = re.compile(r"pour (?:toute|plus d.?) ?(?:information|renseignement|question)|(?:please )?contact(?:er|ez)?\b|for (?:any |more |further )?(?:information|questions?|enquir)|للاستفسار|للاتصال|لمزيد")
SAID = set("best kind warm regards dear hello bonjour bonsoir cher chere salut hi forwarded message original reply forward unsubscribe privacy policy support portal update preferences important dates click here read more thank thanks cordialement merci objet object subject sujet sent envoye date copyright rights reserved view browser web version download app store google play new today tomorrow monday tuesday wednesday thursday friday saturday sunday lundi mardi mercredi jeudi vendredi samedi dimanche janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre january february march april june july august september october november december terms conditions help center newsletter follow facebook linkedin instagram twitter youtube tunisie tunisia france germany monastir tunis sousse sfax paris london berlin challenge session examen calendrier module year annee call papers paper special issue open access journal volume machine learning deep data artificial intelligence workshop congress symposium proceedings track keynote confirmation order account security".split())
SAID_AR = set("تفضلوا بقبول فايق عبارات التقدير الاحترام خلوا السيدات الساده السيد السيده روساء عمداء مديرو مديري الجامعات الموضوع المرجع المصاحيب تحيه طيبه وبعد شكرا الشكر الجزيل اللازم الاجراء بلاغ اعلام دعوه الدعوه ورشه برنامج البرنامج دوره الدوره مشروع النظام الاساسي الخاص السنه يوم الاثنين الثلاثاء الاربعاء الخميس الجمعه السبت الاحد جانفي فيفري مارس افريل ماي جوان جويليه اوت سبتمبر اكتوبر نوفمبر ديسمبر المنستير تونس الهاتف الفاكس العنوان البريد الموقع".split())
ROBOT = re.compile(r"^(?:no.?reply|ne.?pas.?repondre|do.?not.?reply|noreply|mailer|bounce|notification|notify|news|newsletter|info.?mail|alert|auto|system|marketing|updates?)\b|no.?reply|donotreply", re.I)
SHARED = re.compile(r"^(?:info|contact|secretariat|admin|office|support|service|scolarite|bureau|direction|rh|hr|help|sales|commercial|accueil|webmaster|editor\w*|conference|chairs?|program|submission|registration|\w*secretariat|um|enquir\w+)\b", re.I)
FREE = re.compile(r"^(?:gmail|googlemail|yahoo|ymail|hotmail|outlook|live|msn|icloud|me|mac|aol|gmx|web|proton|protonmail|orange|wanadoo|free|sfr|laposte|topnet|planet|gnet|yandex|mail)\.", re.I)
NOISE = set("de du des la le les l d et en a au aux of the and for in at to sur pour".split())

# ---------- numbers and addresses ----------
_LABEL = r"(?:t[ée]l[ée]?(?:phone)?s?|phone|mobile|mob|gsm|portable|port|cell(?:ulaire|ular)?|whats ?app|fax|t[ée]l[ée]copie|standard|direct|num[ée]ro|appel|call|هاتف|الهاتف|جوال|الجوال|المحمول|فاكس|الفاكس|واتساب|نقال)"
LABEL = re.compile(rf"(?<!\w)({_LABEL})\b(?:\s*(?:n°|no)\.?)?(?:\s*/\s*{_LABEL})?[\s.:：)\-–]*(?=[+(\d])", re.I)
NUMBER = re.compile(r"(?<![\w@./:#-])(\+|00)?\s?(\(?\+?\d{1,4}\)?(?:[ .\-–/]{0,3}\(?\d{1,4}\)?){1,7})(?![\w@]|[-/]\d|\.\d)")
EMAIL = re.compile(r"(?<![\w.+-])([\w.+-]{1,64}@[\w-]+(?:\.[\w-]+)+)(?<![.-])")
WEB = re.compile(r"(?<![\w@./])((?:https?://|www\.)[^\s<>()،,;]+)", re.I)
FLIP = re.compile(r"(?<!\d)(\d{3})[- ](\d{3})\s*(?:\(?(\d\d)\)?\s*\(?216\)?|\(?216\)?\s?\(?(\d\d)\)?|(7\d)(?=\W*$))(?!\d)")        # an Arabic line that was read from the wrong side: 462-907 73 (216)
FAX = re.compile(r"fax|copie|فاكس", re.I)


def number(raw: str) -> str:
    """A phone number, written the way it is compared: +216 73 500 278, 73 500 278. Nothing when these figures are no number of a phone."""
    d = re.sub(r"\D", "", raw)
    far = raw.lstrip(" (").startswith("+")
    if d.startswith("00"):
        d, far = d[2:], True
    if not 6 < len(d) < 16 or re.fullmatch(r"(?:19|20)\d\d(?:0[1-9]|1[0-2])(?:[0-3]\d)|(?:19|20)\d\d(?:19|20)\d\d|(\d)\1+", d):
        return ""
    if not far and d.startswith("216") and len(d) == 11:
        far = True
    if d.startswith("216") and len(d) == 11:
        return f"+216 {d[3:5]} {d[5:8]} {d[8:]}"
    if len(d) == 8:
        return f"{d[:2]} {d[2:5]} {d[5:]}"
    if d.startswith("33") and len(d) == 11:
        return "+33 " + d[2] + " " + " ".join(d[i:i + 2] for i in range(3, 11, 2))
    if len(d) == 10 and d[0] == "0":
        return " ".join(d[i:i + 2] for i in range(0, 10, 2))
    if far:
        return " ".join(re.sub(r"\D", " ", raw).split()).join(["+", ""]) if not raw.strip().startswith("00") else "+" + d
    return " ".join(re.sub(r"[^\d ]", " ", raw).split())


def tail(n: str) -> str:
    """What two ways of writing one number have in common."""
    return re.sub(r"\D", "", n)[-8:]


def phones(line: str) -> tuple[list, list]:
    """(phones, faxes) of a line. A number without a word before it counts only when the line is little else."""
    line = FLIP.sub(lambda m: f"+216 {m[3] or m[4] or m[5]} {m[1]} {m[2]} ", re.sub(r"\(?\+?21[68]\)?\s?\(?(\d\d)\)?\s?-\s?(\d{3})[- ](\d{3})", r"+216 \1 \2 \3 ", line)) if AR.search(line) or "216)" in line or re.fullmatch(r"\W*\d{3}-\d{3} 7\d\W*", line) else line
    tel, fax, marks = [], [], list(LABEL.finditer(line))
    plain = WEB.sub(" ", EMAIL.sub(" ", line))
    for m in NUMBER.finditer(plain):
        raw = m[0].strip(" -–/.")
        word = [x for x in LABEL.finditer(plain) if x.end() <= m.start() + 3]
        more = []
        if q := re.search(r"((?:\s?/\s?\d{2,4})+)$", raw):       # 73 500 276 / 279 / 280
            base = raw[:q.start()]
            if len(re.sub(r"\D", "", base)) > 7:
                more, raw = re.findall(r"\d+", q[1]), base
        n = number(raw)
        if not n:
            continue
        sure = bool(marks and word)
        if not sure:
            rest = re.sub(r"[\W\d_]", "", plain[:m.start()] + plain[m.end():])
            d = re.sub(r"\D", "", raw)
            if not (len(d) == 8 or raw.startswith(("+", "00", "(+")) or d.startswith("216") and len(d) == 11 or len(d) == 10 and (d[0] == "0" or re.fullmatch(r"\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}", raw))) or re.search(r"\d/\d{1,2}/\d", raw) or len(rest) > 34 or len(rest) > 3 and not re.search(r"[:：]\s*$", plain[:m.start()]) or len(d) == 8 and re.search(r"\b(?:cin|id|ref|n°|code|cnss|rib|iban|matricule)\b", _flat(line)):
                continue
        into = fax if sure and FAX.search(word[-1][1]) else tel
        for x in [n, *(number(re.sub(r"\D", "", n)[:-len(e)] + e) for e in more)]:
            if x and x not in into:
                into.append(("+" + x if n.startswith("+") and not x.startswith("+") else x))
    return tel[:6], fax[:3]


# ---------- one line ----------
def tidy(t: str) -> str:
    t = re.sub(r"[\u200e\u200f\ufeff\u202a-\u202e]", "", t)
    return " ".join(re.sub(r"[*_]+(?=\s|$)|(?<=\s)[*_]+|^[*_>|•·\s]+|[*_|•·\s]+$", " ", t).split())


def named(t: str) -> tuple[str, str] | None:
    """A line that is a name and nothing else."""
    t = tidy(t).strip(" ,;:.-–—")
    t = re.sub(r"(?:,? \(?|, ?)(?:Ph\.?D\.?|M\.?Sc\.?|MBA|M\.?D\.?|HDR|HdR|Eng\.?|Ing\.?)\)?$", "", t)
    if len(t) > 60 or len(t.split()) > 7 or any(w in SAID for w in re.findall(r"\w+", _flat(t))) or ORG.search(_flat(t)):
        return None
    if re.fullmatch(r"[^,]+, [^,]+", t):        # DARAVEL, Côme
        a, b = t.split(", ")
        if len(b.split()) < 3 and not POST.search(_flat(b)) and person(f"{b} {a}"):
            return person(f"{b} {a}")
        return None
    if AR.search(t):
        t = re.sub(r"^\W*(?:إلى|الى|حضرة)\s*:?\s*(?=ال(?:سيد|[أا]ستاذ|دكتور|آنسة))", "", t)
        got = None if ":" in t else person(t)
        words = (got[0] if got else "").split()
        end = next((n for n, w in enumerate(words) if len(w) < 3 and w not in ("بن", "ام", "أم", "ال", "آل", "بو") or not AR.search(w)), len(words))      # what a scan adds behind a name
        got, words = (" ".join(words[:end]), got[1]) if got else None, words[:end]
        if not got or not 2 <= len(words) <= 6 or not got[1] and any(re.match(r"و?(?:ال|بال|لل)\S*(?:ية|ات|ين|ون)$|^و\S{4,}", w) for w in words) or any(_flat(w).lstrip("و") in SAID_AR for w in words) or POST.search(_flat(got[0])) or UNIT.search(_flat(got[0])):
            return None
        return got
    got = person(t)
    if not got or POST.search(_flat(got[0])) or UNIT.search(_flat(got[0])):
        return None
    words = got[0].split()
    if not AR.search(t) and (len(words) > 6 or not any(len(w) > 2 and not w.isupper() or w.isupper() and len(words) > 1 for w in words)):
        return None
    return got


def several(t: str) -> list:
    """The names of a line on which several people sign together."""
    l = [named(x) for x in re.split(r"\s*[·•]\s*|\s+[|&/]\s+|\s+(?:and|et|و)\s+|\s*;\s*", t)]
    return [x for x in l if x] if len(l) > 1 and all(l) else []


def acronym(name: str) -> str:
    return "".join(w[0] for w in re.findall(r"[a-z]+", _flat(name).replace("'", " ")) if w not in NOISE).upper()


VIA = re.compile(r"^\W*(?:ع ?/ ?ط|s ?/ ?c\b|sous couvert)")


def _cut(line: str) -> dict:
    """The post, the service and the house that a line names: “Secrétaire général à l’institut …”."""
    t = tidy(line).strip(" ,;.-–—")
    f, out = _flat(t), {}
    if len(f) != len(t):
        f = "".join(_flat(c) or c for c in t)
        f = f if len(f) == len(t) else t.lower()
    p = POST.search(f)
    free = lambda m: not (p and p.start() <= m.start() < p.end()) and not (m[0] in ("universites", "universities") and re.search(r"\bdes $", f[:m.start()]))
    u, o = (next((m for m in rule.finditer(f) if free(m)), None) for rule in (UNIT, ORG))
    if o and LEGAL.fullmatch(o[0].strip()):     # Verdex SARL: the name stands before the word
        a = max([p.end() if p and p.end() <= o.start() else 0, *(x.end() for x in re.finditer(r"[,|:(]\s*|\s[-–—]\s", f[:o.start()]))])
        if re.search(r"\w", f[a:o.start()]):
            k = _cut(t[:a]) if a else {}
            return {**{x: v for x, v in k.items() if x != "org"}, "org": re.split(r",\s", t[a:])[0].strip(" ,;:|(-–/")}
    if VIA.match(f):                            # sent by way of the director: neither a post nor the head of the letter
        k = _cut(t[p.end():]) if p else {}
        return {"via": k["org"]} if k.get("org") else {}
    if p and u and u.start() < p.start():
        p = None if not re.search(r"[,;:–-]\s*$", f[:p.start()]) else p
    if p and o and o.start() < p.start() and not re.search(r"[,;:–-]\s*$", f[:p.start()]):
        p = None
    if u and o and o.start() < u.start() and not (o[0].startswith(("ecole", "school")) and "doctora" in u[0]):
        u = None if not re.search(r"[,;:–-]\s*$", f[:u.start()]) else u
    if p and re.match(r"\s*of ", f[p.start():].replace(p[0], "", 1)) or p and p[0].endswith(" of"):      # Head of the Moss Lab: the lab is the Moss Lab
        x = next((m for m in (u, o) if m and m.start() > p.end()), None)
        gap = re.match(r"\s*(?:of )?(?:the )?((?:[\w-]+ ){1,3})$", f[p.end():x.start()]) if x else None
        if gap and gap[1] != "the " and " of " not in gap[1]:
            a = p.end() + gap.start(1)
            l = [x.strip(" ,;:|(-–/") for x in t[a:].split(",")]
            more = {k: v for y in l[1:] for k, v in _cut(y).items() if k != "post"}
            return {**more, "post": re.sub(r" of$", "", t[:p.end()].strip()), ("unit" if x is u else "org"): l[0]}
    marks = sorted([(m.start(), k) for m, k in ((p, "post"), (u, "unit"), (o, "org")) if m and not (k == "org" and u and u.start() <= m.start() < u.end())])
    if p and marks[0][1] == "post" and (left := t[:p.start()].strip(" ,;:-–")) and "post" in dict((k, 1) for _, k in marks):
        marks[0] = (0, "post")                  # “MOSS 2031 General Chairs”
    elif marks and marks[0][0] > 0:
        marks[0] = (0, marks[0][1])
    for n, (a, k) in enumerate(marks):
        piece = t[a:marks[n + 1][0] if n + 1 < len(marks) else len(t)]
        piece = re.sub(r"(?:[\s,;:|@(\-–]+|\s+(?:de|du|des|at|of|for|the|a|à|au|aux|la|le|les|chez|d|au sein (?:de|du)|في|ب)(?=\s|$|[dl]['’]))*(?:\s*\b[dl][’'])?\s*$", "", piece, flags=re.I) if n + 1 < len(marks) else piece
        out[k] = piece.strip(" ,;:|(-–/")
    if "post" in out and not re.search(r"\w{3}", out["post"]):
        out.pop("post")
    if "post" in out:
        if out.get("org") and len(two := re.split(r"\s[–—-]\s", out["org"], maxsplit=1)) == 2 and ORG.search(_flat(two[0])):
            out["org"] = two[0]
        out["post"] = re.sub(r"^(?:current (?:job|position)|poste?(?: actuel)?|fonction|titre|position|job title|grade|qualite)\s*:\s*", "", re.sub(r"\s*[—–]\s.*$|\s*[\[\]].*$", "", out["post"].strip(" []")), flags=re.I).strip()
    for k in ("org", "unit"):
        if k in out:
            out[k] = re.sub(r"^the ", "", out[k], flags=re.I)
    if "post" in out:
        if re.fullmatch(r"(?:les )?responsables?", _flat(out["post"])):
            out["post"] = "Responsable"
    return {k: v for k, v in out.items() if v and len(v) > 1}


def kind(line: str) -> dict:
    """What a line of a signature says: any of post, unit, org, phones, fax, mails, web, street."""
    t = tidy(line)
    if not t or len(t) > 190:
        return {}
    if named(t):
        return {}
    f, out = _flat(t), {}
    tel, fax = phones(t)
    mails, web = [m.lower() for m in EMAIL.findall(t)], [w.rstrip("./") for w in WEB.findall(t)]
    for k, v in (("phones", tel), ("fax", fax), ("mails", mails), ("web", web)):
        if v:
            out[k] = v
    if STREET.search(f):
        t = re.split("\ufffd", t)[0]
        t = re.sub(r"\s*[\u0600-\u06ff].*$", "", t) if re.match(r"[A-Za-z]", t) else t
        if AR.search(t) and re.search(r"[^\W\d_]\d|\d[^\W\d_]|[©%{}]", t):
            return out                          # a scan that was read badly
        out["street"] = re.sub(r"^\W*(?:adresse|address|العنوان)\s*[:：]\s*", "", t, flags=re.I).strip(" .-–:")
        if (m := LABEL.search(out["street"])) and m.start() > 8:
            out["street"] = out["street"][:m.start()].strip(" .,-–:|")
        if (o := ORG.search(f)) and "," in t and o.start() < 60:      # Green Leaf Verlag GmbH, Lindenplatz 3, 14197 Berlin
            a, b = t.split(",", 1)
            if ORG.search(_flat(a)) and not STREET.search(_flat(a) + " 1"):
                out["org"], out["street"] = a.strip(), b.strip(" .")
        return out
    words = f.split()
    if len(words) > 9 and not (tel or fax) and re.search(r"\b(?:sent|send|envoye|adresse a|message|write|ecrire|vous|you|your|votre)\b", f):
        return {}
    if len(words) > 16 and ORG.search(f) and not POST.search(f):
        return out
    bare = EMAIL.sub(" ", WEB.sub(" ", LABEL.split(t)[0] if tel or fax else t)).strip(" :-–|<>()")
    if len(bare) > 2 and len(words) < 19 and not re.search(r"[.!?؟](?:\s|$)(?=.*\w{4})|\b(?:vous|nous|you|we|please|veuillez|merci|votre|your|our|notre|est|sont|is|are|was|will|have|contributions?)\b", f):
        for x in re.split(r"\s+\|\s+", bare):
            for a, b in _cut(x).items():
                out[a] = f"{out[a]}, {b}" if a == "post" and a in out else out.get(a) or b
        if not out and re.fullmatch(r"[A-Z][A-Z\d&-]{2,11}(?: [A-Z][a-z]+)?", bare) and not named(bare) and not re.fullmatch(r"[A-Z]+\d+|PDF|USA|FAQ|GTC|FYI|URL|CV|OK", bare):
            out["org"] = bare
    return out


CARRY = re.compile(r"^(?:et|and|de|du|des|d|of|la|le|l|en|for|و|في)\b|^[a-zà-ÿ]")
OPEN = re.compile(r"(?:\b(?:et|and|de|du|des|of|the|la|le|les|en|for|sur|à|و)|[,:–&-])\s*$", re.I)


def joined(lines: list[str]) -> list[str]:
    """Lines that were broken by a narrow window, put together again: “Directeur de l’école doctorale Sciences et” + “Techniques …”."""
    out = []
    for t in lines:
        t = tidy(t)
        if re.fullmatch(r"(?:[A-Z]{2,5}[ -]){1,3}\d{1,4}(?: V\d+)?|V\.? ?\d{1,2}", t):       # the code of a form
            continue
        if out and out[-1] and t and len(out[-1]) + len(t) < 180 and not EMAIL.search(t) and not phones(t)[0] and not CLOSE.match(_flat(t)) and not named(out[-1]):
            if re.search(r"\S\s*[·•&]\s*[A-ZÀ-Þ]\w+$", out[-1]) and re.fullmatch(r"(?:[A-ZÀ-Þ][\w'’-]+\s?){1,3}", t):
                out[-1] = f"{out[-1]} {t}"
                continue
            k = _cut(out[-1])
            if k and len(out[-1].split()) > 2 and not re.search(r"[.!?]\s*$", out[-1]) and not phones(out[-1])[0] and (OPEN.search(out[-1]) or CARRY.match(t) and not POST.match(_flat(t)) and not UNIT.match(_flat(t))):
                out[-1] = f"{out[-1]} {t}"
                continue
        out.append(t)
    return out


# ---------- a whole mail ----------
_FROM = re.compile(r"^\W*(?:de|from|von|من)\s?:\s*(.+)$", re.I)
_TO = re.compile(r"^\W*(?:à|a|to|cc|إلى|الى)\s?:\s*(.+)$", re.I)
_WROTE = re.compile(r"^\W*(?:on|le|am|el|في)\b.{6,90}?[,،\d]\s*(?:à \d+[:h]\d+,?\s*)?([^,،<]{3,60}?)\s*<?([\w.+-]+@[\w.-]+)?>?\s*(?:wrote|a [ée]crit|schrieb|كتب)\s*:?\s*$", re.I)


def heads(v: str) -> list[tuple[str, str]]:
    """The people of “From: DARAVEL, Côme <x@y>, …”."""
    v = re.sub(r"\[mailto:|\]", " ", v)
    out = [(re.sub(r"^[\s,;\"'“”*]+|[\s,;\"'“”*]+$", "", a), b.lower()) for a, b in re.findall(r"([^<>;]*?)\s*<\s*([\w.+-]+@[\w.-]+)\s*>", v)]
    return out or [("", m.lower()) for m in EMAIL.findall(v)] or [(v.strip(" *\"'"), "")]


def cuts(text: str, who=("", "")) -> list[dict]:
    """The mails inside a mail: [{who: (name, address), lines, to}]. The newest comes first."""
    lines = [re.sub(r"^(?:\s*>)+\s?", "", x) for x in text.replace("\r", "").split("\n")]
    out = [{"who": who, "lines": [], "to": []}]
    n = 0
    while n < len(lines):
        x = lines[n].strip()
        nxt = lines[n + 1].strip() if n + 1 < len(lines) else ""
        two = f"{x} {nxt}"
        m = _WROTE.match(x) or (_WROTE.match(two) if re.match(r"^\W*(?:on|le)\b", x, re.I) and len(x) > 12 else None)
        if m and (named(m[1]) or m[2]):
            n += 1 if _WROTE.match(x) else 2
            out.append({"who": (m[1].strip(), (m[2] or "").lower()), "lines": [], "to": []})
            continue
        m = _FROM.match(x)
        if m and any(re.match(r"^\W*(?:date|envoy[ée]|sent|to|à|a|subject|sujet|objet|cc|التاريخ|إلى|الموضوع)\s?:", y.strip(), re.I) for y in lines[n + 1:n + 5]):
            v = m[1] + (" " + nxt if nxt.startswith("<") else "")
            new = {"who": heads(v)[0], "lines": [], "to": []}
            n += 1
            while n < len(lines) and n < len(lines) and (y := lines[n].strip()) and (len(new["lines"]) < 1):
                if q := _TO.match(y):
                    more = lines[n + 1].strip() if n + 1 < len(lines) else ""
                    new["to"] += [h for h in heads(q[1] + (" " + more if more.startswith("<") else "")) if h[1]]
                n += 1
            out.append(new)
            continue
        out[-1]["lines"].append(lines[n])
        n += 1
    return out


def _put(row: dict, k: dict) -> None:
    for x in ("phones", "fax", "mails", "web"):
        row[x] = [*row.get(x, []), *(v for v in k.get(x, []) if v not in row.get(x, []))][:6]
    for x in ("post", "unit", "org", "street"):
        if k.get(x):
            if not row.get(x):
                row[x] = k[x][:160]
            elif x == "post" and len(row["post"]) < 90 and _flat(k[x]) not in _flat(row[x]):
                row[x] += ", " + k[x][:90]


def place(l: list) -> str:
    """The nearest house of a letterhead: the institute, not the university or the ministry above it."""
    l = [x for x in l if 3 < len(x) < 110 and not re.search(r"\)\w|\w\(\S*$|[©%{}]", x) and not (AR.search(x) and " " not in x.strip()) and not (AR.search(x) and (m := ORG.search(_flat(x))) and m.start() > 4) and not re.search(r"[:?!]|\b(?:annee|session|calendrier)\b", _flat(x)) and not re.match(r"[a-zà-ÿ]['’]?\w* .*\b(?:lance|organise)", x)]
    rank = lambda x: (2 if re.search(r"minist|وزاره", f := _flat(x)) else 1 if re.search(r"\buniversit|جامعه", f) and not re.search(r"institut|facult|ecole|معهد|كليه|مدرسه", f) else 0)
    return min(l, key=rank, default="")


def blocks(lines: list[str], sender=("", ""), letter=False) -> list[dict]:
    """The people and houses that sign or are named with a way to reach them. letter: a page, where no sender is known."""
    lines = joined(lines)
    flat, kinds = [_flat(t) for t in lines], [kind(t) for t in lines]
    out, used, last = [], set(), len(lines)
    mine = (named(sender[0]) or ("",))[0] if sender[0] else ""
    hint = {w for w in re.findall(r"[a-z]{3,}", _flat(sender[1].split("@")[0]))}
    is_sender = lambda n: bool(mine and alike(mine, n)) or not mine and bool(hint & {w for w in _key(n) if len(w) > 2})
    pair = {i: who for i, t in enumerate(lines) if kinds[i].get("phones") and (m := re.match(r"^(.{5,70}?)\s*[:：–-]\s*(?=[+(\d])", t)) and (who := named(m[1]))}      # Dr. Côme DARAVEL : 70111666
    for i, t in enumerate(lines):
        if i in used or not t:
            continue
        if who := pair.get(i):
            near = " ".join(flat[max(0, i - 6):i])
            row = {"name": who[0], "title": who[1], **({"post": "Responsable"} if re.search(r"\bresponsables?\b", near) else {})}
            _put(row, {"phones": kinds[i]["phones"], "mails": kinds[i].get("mails", [])})
            row["told"] = not is_sender(who[0])
            end = next((j for j in range(i + 1, last) if CLOSE.match(flat[j])), None)
            if end is not None and row.get("post"):      # in charge of what the office below does
                k = next((kinds[j] for j in range(end + 1, min(last, end + 4)) if kinds[j].keys() & {"unit", "org"}), {})
                row.update({x: k[x] for x in ("unit", "org") if k.get(x)})
            out.append(row)
            used.add(i)
            continue
        parts = re.split(r"\s*(?:[|•·,]|\s[-–—]\s)\s*", t, maxsplit=1)
        who, tailed = [w for w in [named(t)] if w] or several(t), ""
        if not who and len(parts) == 2 and (w := named(parts[0])) and (kind(parts[1]).keys() & {"post", "unit", "org", "phones", "mails"}):
            who, tailed = [w], parts[1]
        if not who:
            continue
        row, miss, end, score = {}, 0, i, 0
        if tailed:
            for x in re.split(r"\s*[|•·]\s*", tailed):
                _put(row, kind(x))
        for j in range(i + 1, min(last, i + 14)):
            if not lines[j]:
                miss += .5
                if miss > 1.5:
                    break
                continue
            if j in used or j in pair or named(lines[j]) and not kinds[j].keys() & {"post", "unit"} or several(lines[j]) or re.match(r"^\W*-{3,}|^\W*(?:de|from)\s?:", flat[j]):
                break
            k = kinds[j]
            if row and miss and k.get("org") and LEGAL.search(flat[j]):
                break                           # the foot of the company, not of the person
            if not k or k.keys() == {"web"} and miss:
                miss += 1
                if miss > 1.5 or row and not lines[j - 1]:
                    break
                continue
            if letter and k.keys() <= {"org", "unit", "street"} and not row and not any(CLOSE.match(flat[n]) for n in range(max(0, i - 4), i)):
                break
            miss, end = 0, j
            _put(row, k)
        if tailed and not row.get("post") and i - 1 in used and out and out[-1].get("post") and out[-1].get("tailed"):      # one title above, several names below it
            row["post"] = out[-1]["post"]
        above = next((j for j in range(i - 1, max(-1, i - 4), -1) if lines[j]), None)
        if above is not None and not row.get("post") and above not in used and kinds[above].get("post") and len(flat[above].split()) < 9 and not named(lines[above]):
            row["post"] = kinds[above]["post"]
            for x in ("unit", "org"):
                if kinds[above].get(x) and not row.get(x):
                    row[x] = kinds[above][x]
        signed = above is not None and any(CLOSE.match(flat[j]) for j in range(max(0, i - 4), i))
        own = len(who) == 1 and is_sender(who[0][0])
        near = next((kinds[j] for j in range(i + 1, min(last, i + 2)) if lines[j]), {}).keys() & {"phones", "mails"}
        score = 2 * bool(row.get("post")) + 2 * bool(row.get("phones") or row.get("mails")) + bool(row.get("unit")) + bool(row.get("org")) + own + signed
        nxt = next((j for j in range(i + 1, min(last, i + 3)) if lines[j]), None)
        alone = nxt is not None and bool(kinds[nxt].get("post")) and len(flat[nxt].split()) < 9 and (i == 0 or not lines[i - 1] or len(who) > 1)
        if AR.search(t) and not (own or signed or any(w[1] for w in who) or above is not None and kinds[above].get("post")):
            continue
        if not row or score < (2 if own or signed or alone or letter or near else 3):
            continue
        used.update(range(i, end + 1))
        for w in who:
            out.append({"name": w[0], "title": w[1], **json.loads(json.dumps(row)), "told": not (own or signed or alone or letter), "tailed": bool(tailed)})
    if (sender[0] or sender[1]) and not any(not r.get("told") and "name" in r and is_sender(r["name"]) for r in out):      # signed without a name, or with a first name only
        at = next((j for j in range(last - 1, -1, -1) if CLOSE.match(flat[j]) or lines[j].strip() == "--"), None)
        row = {}
        for j in range(at + 1 if at is not None else last, min(last, (at or 0) + 11)):
            if j not in used and kinds[j].keys() & {"phones", "post", "unit", "org", "fax"}:
                _put(row, kinds[j])
                used.add(j)
        if row and mine:
            out.append({"name": mine, "title": "", **row, "told": False})
    house = {}
    for j, k in enumerate(kinds):               # what is left at the head or the foot belongs to the house
        if j in used or not k or not (j > last - 26 or letter and (j < 14 or j > last - 14)):
            continue
        if k.get("street") or (k.get("phones") or k.get("fax") or k.get("mails")) and (house or letter or k.get("org")) or k.get("org") and LEGAL.search(flat[j]):
            _put(house, k)
    if house.get("street") or house.get("phones") or house.get("mails"):
        house.pop("post", None)
        if not house.get("org"):
            house["org"] = place([k["org"] for j, k in enumerate(kinds) if k.get("org") and not k.get("post") and j not in used and len(k["org"]) > 4]) or next((r["org"] for r in out if r.get("org")), "")
        if house["org"]:
            out.append({"house": house.pop("org"), **{k: v for k, v in house.items() if v}})
    for r in out:
        if "name" in r and not r.get("org") and not r.get("unit") and (h := next((x["house"] for x in out if x.get("house")), "")) and not r.get("told"):
            r["org"] = h
    return [{k: v for k, v in r.items() if v not in ("", [], None, False) and k != "tailed"} for r in out]


def of_mail(m: dict, own=()) -> list[dict]:
    """The rows of one mail. m: name, addr, text, too, kind."""
    if m.get("kind") in ("doubt", "code"):
        return []
    out = []
    list_ = m.get("kind") in ("subscription", "company", "alert", "bank")
    for n, s in enumerate(cuts(m.get("text") or "", (m.get("name") or "", (m.get("addr") or "").lower()))[:12]):
        name, addr = s["who"]
        if " " in name and name == name.lower() and not AR.search(name):      # vastel orlane
            name = name.title()
        if addr in own:
            continue
        got = blocks(s["lines"], (name, addr))
        who = named(name)
        if addr and who and not ROBOT.search(addr):
            mine = next((r for r in got if "name" in r and not r.get("told") and alike(r["name"], who[0])), None)
            if mine is None:
                got.append(mine := {"name": who[0]})
            if addr not in mine.get("mails", []) and not (list_ and SHARED.search(addr)):
                mine["mails"] = [addr, *mine.get("mails", [])]
            if n == 0 and len(mine) > 2:
                mine["own"] = 1                 # written by this person, about this person
        elif addr and not ROBOT.search(addr) and not list_:      # “Bureau Qualité” writes too
            k = kind(name) if name else {}
            if k.get("unit") or k.get("org"):
                got.append({"house": k.get("unit") or k["org"], "mails": [addr], **({"org": k["org"]} if k.get("unit") and k.get("org") else {})})
        for a, b in s["to"] + ([(x[0].title() if x[0] == x[0].lower() else x[0], x[1].lower()) for x in m.get("too") or []] if n == 0 else []):
            if b and b not in own and not ROBOT.search(b) and (w := named(a)) and not any(b in r.get("mails", []) for r in got):
                got.append({"name": w[0], "mails": [b], "cc": 1})
        out += got
    for r in out:
        if any(x in own for x in r.get("mails", [])):
            r["mails"] = [x for x in r["mails"] if x not in own]
    return [{k: v for k, v in r.items() if v} for r in out if len([v for k, v in r.items() if v and k not in ("cc", "told", "own", "title")]) > 1]


# ---------- a file ----------
SWORN = re.compile(r"soussign[ée]\w*,?\s+(?:(?:Mr|Mme|M|Pr|Dr|Prof)\.?\s+)?([^,]{5,60}),\s*(.{5,170}?)(?:,| atteste| certifie|\.\s)", re.I)
HOUSE = re.compile(r"((?:Facult[ée]|Institut|Universit[ée]|[ÉE]cole|University|Faculty|Institute)\s[^,.;:()\n]{4,110}?)(?=[,.;:(\n]| atteste| certifie|$)")


def of_page(lines: list[str]) -> list[dict]:
    """The rows of a page: its head, its foot, who signed it."""
    text = " ".join(tidy(x) for x in lines)
    out = blocks(lines, letter=True)
    if (m := SWORN.search(text)) and (w := named(m[1])):
        k = _cut(m[2])
        if k.get("post"):
            old = next((r for r in out if r.get("name") and alike(r["name"], w[0])), None)
            if old is None:
                out.append(old := {"name": w[0]})
            for x, v in k.items():
                old[x] = v[:160]
    if not any(r.get("house") for r in out) and (h := HOUSE.search(text)):
        left = {}
        for t in lines:
            k = kind(t)
            if k.get("street"):
                _put(left, k)
            elif left and (k.get("phones") or k.get("fax")):
                _put(left, {x: k[x] for x in ("phones", "fax", "mails", "web") if x in k})
        if left:
            out.append({"house": h[1].strip(), **{k: v for k, v in left.items() if v}})
    return out


def _same(texts: list[str]) -> bool:
    """Are these pages the same form, filled for different people?"""
    l = [{x.strip() for x in t.splitlines() if len(x.strip()) > 8 and not re.search(r"\d\d:\d\d", x)} for t in texts]
    return min(map(len, l)) > 4 and len(set.intersection(*l)) > .6 * min(map(len, l)) and not l[0] == l[1] == l[2]


def _paged(out, m: dict) -> tuple[list, set]:
    """([(page, lines)], the pages that were read again): heads and feet too, which the text of the library leaves out."""
    from .library import paper_file, read_json
    from .people import _printed
    text = read_json(Path(out) / "papers" / m["id"] / "text.json", [])
    by, again = {}, set()
    for p in text:
        by.setdefault(p.get("p", 1), []).extend(p.get("l") or [])
    f = paper_file(Path(out), m["id"])
    if f and m.get("scanned") is not True and "picture" not in (m.get("what") or "").lower():
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(f))
        try:
            n = len(doc)
            want = [*range(min(3, n)), *([n - 1] if n > 3 and m.get("kind") != "Book" else [])]
            if m.get("kind") == "Administrative" or n > 3 and _same([doc[k].get_textpage().get_text_range() for k in range(3)]):
                want = range(min(n, 400))       # one letter for each person: every page counts
            for k in want:
                rows = _printed(doc[k])
                if rows and len(rows) < 400 and sum(len(r[4]) for r in rows) / len(rows) > 3:      # a page that lies on its side comes letter by letter
                    by[k + 1] = rows
                    again.add(k + 1)
        finally:
            doc.close()
    got = []
    for p in sorted(by):
        rows, lines, last = sorted(by[p], key=lambda r: (round(r[1] / 4), r[0])), [], None
        for r in rows:
            if last and r[1] - last[3] > 1.6 * max(4, r[3] - r[1]):
                lines.append("")
            lines.append(str(r[4]))
            last = r
        got.append((p, lines))
    return got, again


def _photo(out, m: dict) -> list[str]:
    from .library import read_json, write_json
    kept = Path(out) / "papers" / m["id"] / "lines.json"
    got = read_json(kept, None)
    if got is None:
        from . import people, studio
        rows, got, last = sorted(people._seen(studio.picture(out, m["id"], 1).convert("RGB")), key=lambda r: (round(r[1] / 8), r[0])), [], None
        for r in rows:
            if last and r[1] - last[3] > 1.4 * (r[3] - r[1]):
                got.append("")
            got.append(r[4])
            last = r
        write_json(kept, got)
    return got


def of_file(out, m: dict, own=()) -> list[dict]:
    """The rows of one file of the library, each with its page."""
    from . import agenda, people
    from .library import paper_file, read_json
    if m.get("private") or m.get("kind") in ("Code", "Notebook", "Data", "Magic book", "Diagram", "Archive", "Slides"):
        return []
    rows, folder = [], Path(out) / "papers" / m["id"]
    pages, heads_ = _paged(out, m)
    if "picture" in (m.get("what") or "").lower() and pages and len(pages[0][1]) < 4 and re.search(r"@|cordialement|\bt[ée]l\b|regards|(?:07|r)eply|التقدير|\b\d\d[ .]?\d{3}[ .]?\d{3}\b", " ".join(pages[0][1]), re.I) or "picture" in (m.get("what") or "").lower() and pages and len(pages[0][1]) < 4 and UNIT.search(_flat(" ".join(pages[0][1]))):
        from . import eyes                      # a screenshot of a mail, whose lines ran into one
        if eyes.ready() and (l := _photo(out, m)):
            pages = [(1, l)]
    first = [t for p, l in pages[:1] for t in l]
    flat = [_flat(t) for t in first]
    if people.is_cv(m, flat):                   # one person, and every number on the first page is theirs
        cover = people.look(out, m, quick=True) or {}
        who = next((r["name"] for r in cover.get("rows", []) if r["role"] == "cv"), "")
        if who:
            row = {"name": who}
            for t in first[:40]:
                k = kind(t)
                _put(row, {x: k[x] for x in ("phones", "fax", "mails", "web", "street") if x in k})
            for t in joined(first[:9]):
                if not named(t) and (k := _cut(t)).get("post") and len(t) < 110:
                    _put(row, k)
                    break
            row["web"] = [w for w in row.get("web", []) if re.search(r"linkedin|orcid|scholar|github|researchgate|\.(?:tn|fr|com|org|io)/?$", w)][:3]
            return [{**{k: v for k, v in row.items() if v}, "p": 1}]
        return []
    if m.get("kind") == "Research paper":       # the authors whose address is on the first page
        text = " ".join(first)
        for a in (m.get("authors") or [])[:12]:
            keys = [w for w in _key(a) if len(w) > 3]
            if (e := next((e.lower() for e in EMAIL.findall(text) if any(w in _flat(e.split("@")[0]) for w in keys)), None)) and named(a):
                rows.append({"name": a, "mails": [e], "paper": 1, "p": 1})
        return rows
    if m.get("kind") == "Book" and len(m.get("pages") or []) > 60:
        if not all(p in heads_ for p, _ in pages[3:7]) or len(pages) < 4:      # 98 letters are no book
            return []
    if sum(bool(_FROM.match(t) or _TO.match(t)) and "@" in " ".join(l[n:n + 2]) for _, l in pages[:3] for n, t in enumerate(l)):      # a mail that was printed or photographed
        return [{**r, "p": 1} for r in of_mail({"text": "\n".join(t for _, l in pages[:8] for t in l), "kind": "work"}, own)]
    seen, house = set(), ""
    of = {p: of_page(l) for p, l in pages}
    if len(pages) > 3:                          # a head that stands on many pages is read best by the most of them
        count: dict = {}
        for l in of.values():
            for r in l:
                for x in ("phones", "fax", "mails", "street", "house"):
                    for v in [r[x]] if isinstance(r.get(x), str) else r.get(x, []):
                        if "house" in r:
                            count[x, v] = count.get((x, v), 0) + 1
        if sum("house" in r for l in of.values() for r in l) > 3:
            best = {x: sorted([v for (y, v), n in count.items() if y == x and n > max(2, .12 * len(pages))], key=lambda v: -count[x, v]) for x in ("phones", "fax", "mails", "street", "house")}
            for p in of:
                of[p] = [r for r in of[p] if "house" not in r]
            near = place([*best["house"][:2], *(r["org"] for l in of.values() for r in l if r.get("org"))])      # the university that signs, not the ministry above it
            best["house"] = [near] if near else best["house"]
            if best["house"]:
                rows.append({"house": best["house"][0], "p": 1, **{x: best[x][:4] for x in ("phones", "fax", "mails") if best[x]}, **({"street": best["street"][0]} if best["street"] else {})})
                house = best["house"][0]
    for p, _ in pages:
        for r in of[p]:
            k = json.dumps({x: v for x, v in r.items() if x != "p"}, sort_keys=True, ensure_ascii=False)
            if k not in seen:
                seen.add(k)
                rows.append({**r, "p": p})
            house = house or r.get("house", "")
    if not house:
        house = place([re.sub(r"^R[ée]publique \w+\s+", "", k["org"]) for t in joined(first)[:14] + joined(agenda._lines(paper_file(Path(out), m["id"]))(1)) if (k := kind(t)).get("org") and not k.get("post")])
    vias = [k["via"] for _, l in pages for t in l[:20] if (k := kind(t)).get("via")]
    house = max(set(vias), key=vias.count) if vias else house
    try:
        a = agenda.read(m, read_json(folder / "text.json", []), agenda._lines(paper_file(Path(out), m["id"])))
    except (ValueError, KeyError, IndexError, TypeError):
        a = None
    did: dict = {}
    for e in (a or {}).get("events", []):       # who is in charge of what
        for n in re.split(r"\s*[;/\n]\s*|\s+(?:et|&|و)\s+|,\s", e.get("who") or ""):
            if (w := named(n)):
                x = did.setdefault(w[0], {"name": w[0], "does": [], "p": e["page"]})
                t = (re.sub(r"^[^:]{3,30}: ", "", e["say"]) if a.get("letters") else e["say"])[:120] + (f" ({e['group']})" if e.get("group") and not a.get("letters") else "")
                if t not in x["does"] and len(x["does"]) < 30:
                    x["does"].append(t)
    for x in did.values():
        rows.append({**x, **({"org": house} if house else {}), **({"asked": 1} if a.get("letters") else {})})
    to = re.compile(r"^\W*(?:a|à|to|attn)\s+(?:(?:mme|mrs|mr|ms|m)\b\.?[\s,/]*){0,3}:?\s*(?=(?-i:[A-ZÀ-Þ]))", re.I)
    if not did and len(pages) > 3:              # the same letter for many people
        got = [(p, w[0]) for p, l in pages for t in l[:16] if (q := to.match(t)) and ":" in t[:16] and (w := named(t[q.end():]))]
        if len(got) > .5 * len(pages):
            title = next((tidy(t) for t in first[:14] if re.search(r"convocation|invitation|دعوة", t, re.I)), m.get("title") or "")
            rows += [{"name": n, "does": [title[:120]], "p": p, "asked": 1, **({"org": house} if house else {})} for p, n in got]
    return rows


# ---------- the book ----------
def load(out) -> dict:
    d = vault.shaped(vault.load(Path(out) / FILE, {}), who=list, src=dict, mail=dict, file=dict, apart=list)
    d["who"] = [p for p in d["who"] if isinstance(p, dict) and p.get("id") and p.get("name")]
    d["src"] = {k: v for k, v in d["src"].items() if isinstance(v, dict) and isinstance(v.get("rows"), list)}
    return d


def _save(out, d) -> None:
    d["v"] = READ
    vault.save(Path(out) / FILE, d)


def pretty(name: str) -> str:
    """DARAVEL Côme and Côme DARAVEL are easier to read as Côme Daravel."""
    up = lambda w: "".join(x.capitalize() if len(x) > 1 else x for x in re.split(r"([-'’])", w)) if w.isupper() and len(w) > 1 and "." not in w else w
    l = name.split()
    if len(l) == 2 and l[0].isupper() and len(l[0]) > 1 and not l[1].isupper() and not AR.search(name):
        l.reverse()
    return " ".join(up(w) for w in l)


class _Index:
    """Finds the person of a row among those who are known."""

    def __init__(self, d):
        self.d, self.by, self.key, self.mail, self.word = d, {}, {}, {}, {}
        for p in d["who"]:
            self.add(p)

    def add(self, p):
        self.by[p["id"]] = p
        for n in [p["name"], *p.get("also", [])]:
            self.key.setdefault(_key(n), p)
            for w in _key(n):
                self.word.setdefault(w, set()).add(p["id"])
        for m in p.get("mail", []):
            self.mail[m] = p

    def apart(self, p, name) -> bool:
        return [p["id"], _flat(name)] in self.d["apart"]

    def find(self, row):
        name, mails = row["name"], [m for m in row.get("mails", []) if not SHARED.search(m)]
        for m in mails:
            p = self.mail.get(m)
            if p and not self.apart(p, name) and max(alike(name, n) for n in [p["name"], *p.get("also", [])]):
                return p
        p = self.key.get(_key(name))
        if p and not self.apart(p, name):
            return p
        near = {i for w in _key(name) for i in self.word.get(w, ())}
        tails = {tail(x) for x in row.get("phones", [])}
        for i in near:
            p = self.by[i]
            if tails & set(p.get("tel", [])) and not self.apart(p, name) and any(alike(name, n) for n in [p["name"], *p.get("also", [])]):
                return p
        return None

    def put(self, row) -> str:
        p, name = self.find(row), row["name"]
        if not p:
            p = {"id": "c" + secrets.token_hex(4), "name": pretty(name)}
            self.d["who"].append(p)
        elif _key(name) not in [_key(n) for n in [p["name"], *p.get("also", [])]]:
            p["also"] = [*p.get("also", []), pretty(name)][:12]
        p["mail"] = list(dict.fromkeys([*p.get("mail", []), *(m for m in row.get("mails", []) if not SHARED.search(m))]))[:12]
        p["tel"] = list(dict.fromkeys([*p.get("tel", []), *map(tail, row.get("phones", []))]))[:12]
        self.add(p)
        return p["id"]


def _enter(d: dict, ix: _Index, sid: str, about: dict, rows: list) -> None:
    keep = []
    for r in rows:
        r = {k: v for k, v in r.items() if v}
        if "name" in r:
            r["w"] = ix.put(r)
        keep.append(r)
    if keep:
        d["src"][sid] = {**about, "rows": keep}


def scripts(d: dict) -> None:
    """The Arabic and the Latin spelling of one name become one person, when each fits only the other."""
    far = [p for p in d["who"] if AR.search(p["name"]) and not p.get("gone")]
    if not far:
        return
    from .agenda import sound
    ear = lambda n: {s for w in _key(n) if len(s := sound(w)) > 1}
    near = [(p, [ear(n) for n in [p["name"], *p.get("also", [])] if not AR.search(n)]) for p in d["who"] if not AR.search(p["name"]) and not p.get("gone")]
    fits: dict = {}
    for a in far:
        x = ear(a["name"])
        l = [p for p, k in near if len(x) > 1 and any(len(x & y) > 1 and (x <= y or y <= x) for y in k) and [p["id"], _flat(a["name"])] not in d["apart"]]
        if len(l) == 1:
            fits.setdefault(l[0]["id"], []).append(a)
    by = {p["id"]: p for p in d["who"]}
    for i, l in fits.items():
        if len(l) == 1:
            _join(d, by[i], l[0])


def _join(d: dict, a: dict, b: dict) -> None:
    a["also"] = [n for n in dict.fromkeys([*a.get("also", []), b["name"], *b.get("also", [])]) if n != a["name"]][:12]
    for k in ("mail", "tel", "hid"):
        a[k] = list(dict.fromkeys([*a.get(k, []), *b.get(k, [])]))[:20]
    a["own"] = {**b.get("own", {}), **a.get("own", {})}
    for s in d["src"].values():
        for r in s["rows"]:
            if r.get("w") == b["id"]:
                r["w"] = a["id"]
    d["who"] = [p for p in d["who"] if p is not b]


def _me(out) -> str:
    from . import forms
    try:
        return (forms.me(out)["facts"].get("name") or "").strip()
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def _again(d: dict) -> None:
    if d.get("v") not in (None, READ):          # it reads better now: everything once more, for the same people
        d["src"], d["mail"], d["file"] = {}, {}, {}


def from_mail(out, stop=lambda: False) -> int:
    """Read the mails that came since the last time, some hundreds at once. Only what is already on this computer is looked at."""
    n = 0
    while not stop() and (k := _some(out, stop)):
        n += k
        time.sleep(.05)                         # others may write in the book between two rounds
    return n


def _some(out, stop) -> int:
    from . import post
    if not post.any_(out):
        return 0
    own, n = {a["address"].lower() for a in post.state(out)["accounts"] + post.state(out)["past"]}, 0
    with LOCK:
        d = load(out)
        _again(d)
        last = int(d["mail"].get("last") or 0)
        ix, twins = _Index(d), {}
        for sid, s in d["src"].items():
            if sid[0] == "m":
                twins[s.get("addr"), _print(s["rows"])] = sid
        with post.store(out) as db:
            for m in db.execute("SELECT id, acc, at, name, addr, too, subj, text, kind FROM msg WHERE mine=0 AND id>? ORDER BY id LIMIT 300", (last,)).fetchall():
                if stop():
                    break
                last, n = m["id"], n + 1
                rows = of_mail({**dict(m), "too": json.loads(m["too"] or "[]")}, own)
                about = {"at": m["at"], "t": (m["subj"] or "")[:120], "addr": m["addr"], "acc": m["acc"]}
                k = (m["addr"], _print(rows))
                if old := twins.get(k):         # the same signature again: only its day is new
                    s = d["src"].get(old)
                    if s and s["at"] < m["at"]:
                        d["src"].pop(old)
                        d["src"][f"m{m['id']}"] = {**s, **about, "n": s.get("n", 1) + 1}
                        twins[k] = f"m{m['id']}"
                    elif s:
                        s["n"] = s.get("n", 1) + 1
                    continue
                _enter(d, ix, f"m{m['id']}", about, rows)
                twins[k] = f"m{m['id']}"
        if n:
            d["mail"]["last"] = last
            scripts(d)
            _save(out, d)
    return n


def _print(rows: list) -> str:
    return json.dumps([{k: v for k, v in r.items() if k not in ("w", "p")} for r in rows if not r.get("cc")], ensure_ascii=False, sort_keys=True)


def once_more(out, ids: list[int]) -> None:
    """The reader said that a mail is of another kind: a trap teaches nothing, and what is no trap is read."""
    from . import post
    with LOCK:
        d = load(out)
        ix, own = _Index(d), {a["address"].lower() for a in post.state(out)["accounts"]}
        with post.store(out) as db:
            for i in ids:
                m = db.execute("SELECT id, acc, at, name, addr, too, subj, text, kind FROM msg WHERE mine=0 AND id=?", (i,)).fetchone()
                d["src"].pop(f"m{i}", None)
                if m:
                    _enter(d, ix, f"m{i}", {"at": m["at"], "t": (m["subj"] or "")[:120], "addr": m["addr"], "acc": m["acc"]}, of_mail({**dict(m), "too": json.loads(m["too"] or "[]")}, own))
        _save(out, d)


def forget_account(out, acc: str) -> None:
    with LOCK:
        d = load(out)
        d["src"] = {k: s for k, s in d["src"].items() if s.get("acc") != acc}
        _save(out, d)


def _papers(out) -> dict:
    from .remind import _script
    return {p["id"]: p for p in _script(Path(out), "library.js").get("papers", [])}


def from_files(out, step=lambda *a: None, stop=lambda: False) -> int:
    """Read the files that are new in the library."""
    from . import post
    try:
        now = (Path(out) / "data" / "library.js").stat().st_mtime_ns
    except OSError:
        return 0
    if _SEEN.get(str(out)) == now:              # nothing new on the shelves since the last look
        return 0
    papers = _papers(out)
    with LOCK:
        d = load(out)
        old = d.get("v") not in (None, READ)
        wait = [p for i, p in papers.items() if (old or d["file"].get(i) != READ) and not p.get("private") and not p.get("edition_of")]
        if not wait:
            _SEEN[str(out)] = now
            return 0
    own = {a["address"].lower() for a in post.state(out)["accounts"]}
    got = {}
    for n, p in enumerate(wait):
        if stop():
            break
        step(n, len(wait), "contacts")
        try:
            got[p["id"]] = of_file(out, p, own)
        except Exception as e:                  # one odd file does not stop the others
            print(f"The contacts of a file could not be read: {type(e).__name__}", flush=True)
            got[p["id"]] = []
    with LOCK:
        d = load(out)
        _again(d)
        ix = _Index(d)
        for i, rows in got.items():
            p = papers[i]
            _enter(d, ix, "f" + i, {"at": int(p.get("changed") or time.time()), "t": (p.get("title") or p["file"])[:120]}, rows)
            d["file"][i] = READ
        scripts(d)
        _save(out, d)
    return len(got)


# ---------- what the pages show ----------
GLOSS = {"معهد": "institut", "عالي": "superieur", "اعلاميه": "informatique", "رياضيات": "mathematiques", "منستير": "monastir", "جامعه": "universite", "كليه": "faculte", "علوم": "sciences", "طب": "medecine", "وزاره": "ministere", "تعليم": "enseignement", "بحث": "recherche", "علمي": "scientifique", "مدرسه": "ecole", "وطنيه": "nationale", "مهندسين": "ingenieurs",
         "تونس": "tunis", "سوسه": "sousse", "صفاقس": "sfax", "قابس": "gabes", "قيروان": "kairouan", "مهديه": "mahdia", "بنزرت": "bizerte", "تكنولوجيا": "technologie", "تكنولوجيه": "technologiques", "دراسات": "etudes", "اداب": "lettres", "حقوق": "droit", "اقتصاديه": "economiques", "تصرف": "gestion", "صيدله": "pharmacie", "تطبيقيه": "appliquees", "انسانيه": "humaines", "لغات": "langues", "فنون": "arts"}


def _words(name: str) -> set:
    """The words of a house that count, in French also when it is written in Arabic."""
    out = set()
    for w in re.findall(r"[\w\u0620-\u064a]+", _flat(name).replace("'", " ")):
        if AR.search(w):
            bare = next((x for x in (w, re.sub(r"^و?(?:ال|بال|لل)", "", w), re.sub(r"^[وبل]", "", w)) if x in GLOSS), w)
            w = GLOSS.get(bare, bare)
        if w not in NOISE and len(w) > 1:
            out.add(w)
    return out


def same_house(a: str, b: str) -> bool:
    x, y = _flat(a).strip(" .,"), _flat(b).strip(" .,")
    if not x or not y:
        return False
    if x == y or min(len(x), len(y)) > 19 and re.match(rf"{re.escape(min(x, y, key=len))}(?: ?[,;(–-]| (?:de|d|et|of|and)\b)", max(x, y, key=len)):
        return True
    for p, q in ((a, b), (b, a)):               # FSM is the Faculté des Sciences de Monastir
        if re.fullmatch(r"[A-Z][A-Za-z]{2,9}", p.strip()) and sum(c.isupper() for c in p) > 2 and p.strip().upper() == acronym(q):
            return True
    u, v = _words(a), _words(b)
    if bool(AR.search(a)) != bool(AR.search(b)):
        return len(u) > 1 and u == v
    return len(u & v) > 2 and len(u & v) >= .8 * max(len(u), len(v))


BIG = re.compile(r"\buniversit|minist|جامعه|وزاره")


def _card(p: dict, rows: list) -> dict:
    """One person: what was read, the newest and the surest first, with what the reader wrote above it."""
    own, hid = p.get("own", {}), {_flat(str(x)) for x in p.get("hid", [])}
    rows = sorted(rows, key=lambda x: (-bool(x[0].get("own")), -x[1]["at"]))
    out = {"id": p["id"], "name": p["name"], "also": p.get("also", []), "phones": [], "fax": [], "mails": [], "web": [], "street": [], "posts": [], "does": [], "asked": [], "src": []}
    for k in ("phones", "fax", "mails", "web", "street"):
        seen = set()
        for v in own.get(k, []):
            out[k].append({"v": v, "mine": 1})
            seen.add(tail(v) if k in ("phones", "fax") else v.lower())
        for r, s in rows:
            for v in [r[k]] if isinstance(r.get(k), str) else r.get(k, []):
                t = tail(v) if k in ("phones", "fax") else _flat(v)
                if t in seen:                   # the longer way to write the same number
                    x = next((x for x in out[k] if k == "phones" and tail(x["v"]) == t and not x.get("mine")), None)
                    if x and v.startswith("+") and not x["v"].startswith("+"):
                        x["v"] = v
                    continue
                seen.add(t)
                if _flat(v) not in hid and v not in own.get(k, []):
                    out[k].append({"v": v, "s": s["id"]})
    posts, alone = [], []
    for r, s in rows:
        post, unit, org = (r.get(k, "") for k in ("post", "unit", "org"))
        if not (post or unit or org):
            continue
        if not post and not unit:
            if not any(x["org"] and same_house(org, x["org"]) for x in posts):
                alone.append({"post": "", "unit": "", "org": org, "at": s["at"], "s": s["id"]})
            continue
        x = next((x for x in posts if (not post or not x["post"] or _flat(post) in _flat(x["post"]) or _flat(x["post"]) in _flat(post)) and (not org or not x["org"] or same_house(org, x["org"]) or not post and BIG.search(_flat(org))) and (not unit or not x["unit"] or _flat(unit)[:20] == _flat(x["unit"])[:20])), None)
        if x and (post or not x["post"] or not org or same_house(org, x["org"] or org) or BIG.search(_flat(org))):
            for k, v in (("post", post), ("unit", unit), ("org", org)):
                if v and (not x[k] or len(v) > len(x[k]) and not (k == "org" and BIG.search(_flat(v)))):
                    x[k] = v
            x["at"] = max(x["at"], s["at"])
        else:
            posts.append({"post": post, "unit": unit, "org": org, "at": s["at"], "s": s["id"], **({"own": 1} if r.get("own") else {})})
    for x in alone:                             # only a house, without a post
        if not any(y["org"] and same_house(x["org"], y["org"]) for y in posts):
            posts.append(x)
    if any(x["org"] and not BIG.search(_flat(x["org"])) for x in posts):      # “at the university” says nothing beside an institute of it
        posts = [x for x in posts if x["post"] or x["unit"] or not BIG.search(_flat(x["org"]))]
    posts = [x if AR.search(p["name"]) else {**x, "org": next((r["org"] for r, _ in rows if r.get("org") and not AR.search(r["org"]) and same_house(r["org"], x["org"])), x["org"]) if AR.search(x["org"]) else x["org"]} for x in posts]
    new = max((x["at"] for x in posts if x.get("own") and x["post"]), default=0)
    for x in posts:
        if x.get("own") and x["post"] and x["at"] < new - 40 * 86400:
            x["old"] = 1                        # their own signature says something else now
    if any(own.get(k) is not None for k in ("post", "unit", "org")):
        first = {"post": "", "unit": "", "org": "", **{k: posts[0][k] for k in ("post", "unit", "org") if posts}, **{k: own[k] for k in ("post", "unit", "org") if own.get(k) is not None}, "at": int(time.time()), "mine": 1}
        posts = [first, *posts[1:]]
    out["posts"] = [x for x in posts if (x["post"] or x["unit"] or x["org"]) and _flat(f"{x['post']}|{x['org']}") not in hid][:8]
    out["posts"].sort(key=lambda x: (bool(x.get("old")), not x.get("mine"), not x["post"]))
    for k in ("does", "asked"):
        seen = {}
        for r, s in rows:
            if bool(r.get("asked")) == (k == "asked"):
                for t in r.get("does", []):
                    if _flat(t) not in seen:
                        seen[_flat(t)] = 1
                        out[k].append({"t": t, "s": s["id"], "p": r.get("p", 1)})
    out["title"] = next((r["title"] for r, _ in rows if r.get("title")), "")
    seen = {}
    for r, s in sorted(rows, key=lambda x: -x[1]["at"]):
        if s["id"] not in seen and not (r.get("cc") and seen):
            seen[s["id"]] = 1
            out["src"].append({"id": s["id"], "t": s["t"], "at": s["at"], "p": r.get("p", 1)})
    out["n"], out["src"] = len(out["src"]), out["src"][:12]
    out["last"] = max((s["at"] for _, s in rows), default=0)
    out["note"] = own.get("note", "")
    out["far"] = int(bool(rows) and all(r.get("paper") for r, _ in rows))
    return {k: v for k, v in out.items() if v not in ([], "", 0)}


def about(out) -> dict:
    """Everybody, and every house, as the page shows them. Made again only when the book, the shelves or the reader's name changed."""
    key = []
    for f in (FILE, "data/library.js", "me.json", "mail.json"):
        try:
            key.append((s := (Path(out) / f).stat()).st_mtime_ns + s.st_size)
        except OSError:
            key.append(0)
    old = _MADE.get(str(out))
    if not old or old[0] != key:
        _MADE.clear()
        old = _MADE[str(out)] = (key, _about(out))
    return old[1]


def _about(out) -> dict:
    d, papers, me = load(out), _papers(out), _me(out)
    from . import post
    own = {a["address"].lower() for a in post.state(out)["accounts"] + post.state(out)["past"]}
    rows: dict = {}
    houses: list = []
    for sid, s in d["src"].items():
        if sid[0] == "f" and (sid[1:] not in papers or papers[sid[1:]].get("private")):
            continue                            # its file is away
        s = {"id": sid, "at": s.get("at", 0), "t": s.get("t", "")}
        for r in s_rows(d, sid):
            r = {**r, "mails": [m for m in r["mails"] if m not in own]} if own & set(r.get("mails", [])) else r
            if r.get("w"):
                rows.setdefault(r["w"], []).append((r, s))
            elif r.get("house"):
                houses.append((r, s))
    who = [_card(p, rows.get(p["id"], [])) for p in d["who"] if not p.get("gone") and (rows.get(p["id"]) or p.get("own"))]
    sent = {}
    if post.any_(out):
        with post.store(out) as db:
            sent = {r[0]: r[1] for r in db.execute("SELECT addr, COUNT(*) FROM sent GROUP BY addr")}
    for c in who:
        c["sent"] = sum(sent.get(m["v"], 0) for m in c.get("mails", []))
        if me and alike(me, c["name"]) == 2 or any(alike(me, n) == 2 for n in c.get("also", []) if me):
            c["me"] = 1
    who.sort(key=lambda c: (c.get("me", 0), c.get("far", 0), -min(c["sent"], 20), -(2 * bool(c.get("phones")) + bool(c.get("posts") and c["posts"][0].get("post"))), _flat(c["name"])))
    mail = post.state(out)
    return {"mail": {"on": bool(mail["accounts"]), "days": mail["set"]["days"]}, "cards": who, "places": _places(who, houses), "twins": twins(d, {c["id"] for c in who}), "gone": [{"id": p["id"], "name": p["name"]} for p in d["who"] if p.get("gone")][-30:]}


def beside(out, i: int, addr: str) -> list[dict]:
    """Who signs or is named in one mail: shown under its heading."""
    a = about(out)
    d = load(out)["src"]
    ids = [r["w"] for r in d.get(f"m{i}", {}).get("rows", []) if r.get("w") and not r.get("cc")]
    ids += [c["id"] for c in a["cards"] if any(m["v"] == addr for m in c.get("mails", []))]
    by = {c["id"]: c for c in a["cards"]}
    return [{k: by[i][k] for k in ("id", "name", "posts", "phones", "mails") if k in by[i]} for i in dict.fromkeys(ids) if i in by and not by[i].get("me")][:6]


def s_rows(d: dict, sid: str) -> list:
    return [r for r in d["src"][sid]["rows"] if isinstance(r, dict)]


def _places(who: list, houses: list) -> list:
    out: list = []

    def of(name, make=True):
        x = next((x for x in out if any(same_house(name, n) for n in x["names"])), None)
        if not x and make:
            out.append(x := {"names": [], "who": [], "phones": [], "fax": [], "mails": [], "web": [], "street": [], "src": []})
        if x and name not in x["names"]:
            x["names"].append(name)
        return x
    for r, s in sorted(houses, key=lambda h: -h[1]["at"]):
        x = of(r["house"])
        for k in ("phones", "fax", "mails", "web", "street"):
            for v in [r[k]] if isinstance(r.get(k), str) else r.get(k, []):
                if k == "street" and (y := next((y for y in x[k] if _flat(v).startswith(_flat(y["v"])) or _flat(y["v"]).startswith(_flat(v))), None)):
                    y["v"] = max(v, y["v"], key=len)
                elif not any(tail(v) == tail(y["v"]) if k in ("phones", "fax") else _flat(v) == _flat(y["v"]) for y in x[k]):
                    x[k].append({"v": v, "s": s["id"]})
        if len(x["src"]) < 6 and not any(y["id"] == s["id"] for y in x["src"]):
            x["src"].append({**s, "p": r.get("p", 1)})
    for c in who:
        for q in c.get("posts", []):
            if q["org"] and not q.get("old") and (x := of(q["org"])) and c["id"] not in x["who"]:
                x["who"].append(c["id"])
    for x in out:
        l = sorted(x.pop("names"), key=lambda n: (bool(AR.search(n)), -len(n), n))
        x["also"] = [n for n in l if AR.search(n)][:1] if not AR.search(l[0]) else []
        short = next((n for n in l if re.fullmatch(r"[A-Z][A-Za-z]{2,9}", n) and sum(c.isupper() for c in n) > 2), "")
        x["name"], x["short"] = next((pretty(n) if n.isupper() and len(n) > 12 else n for n in l if n != short), short), short
        x["name"] = re.sub(r"(?<= )(?:De|Du|Des|Et|La|Of|And|The)(?= )", lambda m: m[0].lower(), x["name"][:1].upper() + x["name"][1:])
    out.sort(key=lambda x: (-len(x["who"]), -len(x["phones"]), _flat(x["name"])))
    return [{k: v for k, v in x.items() if v} | {"i": n} for n, x in enumerate(out) if x["who"] or x["phones"] or x["mails"] or x["street"]]


def twins(d: dict, here: set) -> list:
    """Two entries that may be one person."""
    l, word, out = [p for p in d["who"] if p["id"] in here], {}, []
    for p in l:
        for n in [p["name"], *p.get("also", [])]:
            for w in _key(n):
                word.setdefault(w, {})[p["id"]] = p
    done = set()
    for p in l:
        for w in _key(p["name"]):
            for i, q in word.get(w, {}).items():
                k = tuple(sorted((p["id"], i)))
                if i == p["id"] or k in done:
                    continue
                done.add(k)
                if alike(p["name"], q["name"]) and [p["id"], _flat(q["name"])] not in d["apart"] and [i, _flat(p["name"])] not in d["apart"]:
                    out.append([p["id"], i])
    return out[:40]


# ---------- what the reader changes ----------
def do(out, b: dict) -> dict:
    with LOCK, vault.LOCK:
        d, what = load(out), b.get("do")
        by = {p["id"]: p for p in d["who"]}
        clean = lambda v, n=160: " ".join(str(v or "").split())[:n]
        if what == "edit":
            p = by.get(str(b.get("who") or ""))
            name = clean(b.get("name"), 90)
            if len(name) < 2:
                raise ValueError("Write a name.")
            if not p:
                p = {"id": "c" + secrets.token_hex(4), "name": name}
                d["who"].append(p)
            elif name != p["name"]:
                p["also"] = [n for n in dict.fromkeys([*p.get("also", []), p["name"]]) if n != name][:12]
                p["name"] = name
            now = next((c for c in about(out)["cards"] if c["id"] == p["id"]), {})
            own, hid = p.setdefault("own", {}), p.setdefault("hid", [])
            for k in ("phones", "fax", "mails", "web", "street"):
                if k not in b:
                    continue
                want = [clean(x) for x in (b[k] if isinstance(b[k], list) else str(b[k]).split("\n")) if clean(x)]
                if k in ("phones", "fax"):
                    want = [number(x) or x for x in want]
                shown = [x["v"] for x in now.get(k, [])]
                hid += [x for x in shown if x not in want and x not in hid]
                p["hid"] = hid = [x for x in hid if x not in want]
                own[k] = [x for x in want if x not in shown or x in own.get(k, [])]
            top = (now.get("posts") or [{}])[0]
            for k in ("post", "unit", "org"):
                if k in b and clean(b[k]) != top.get(k, ""):
                    own[k] = clean(b[k])
            if "note" in b:
                own["note"] = str(b["note"] or "").strip()[:2000]
            p["own"] = {k: v for k, v in own.items() if v or k in ("post", "unit", "org")}
            p["mail"] = list(dict.fromkeys([*p.get("mail", []), *(m.lower() for m in own.get("mails", []))]))[:12]
        elif what == "forget":
            by[str(b["who"])]["gone"] = 1
        elif what == "back":
            by[str(b["who"])].pop("gone", None)
        elif what == "join":
            a, c = by[str(b["who"])], by[str(b["with"])]
            if a is not c:
                _join(d, a, c)
        elif what == "apart":
            d["apart"].append([str(b["who"]), _flat(by[str(b["with"])]["name"])])
        elif what == "split":                   # this other spelling is somebody else
            p, name = by[str(b["who"])], clean(b.get("name"), 90)
            new = {"id": "c" + secrets.token_hex(4), "name": name}
            d["who"].append(new)
            d["apart"] += [[p["id"], _flat(name)], [new["id"], _flat(p["name"])]]
            p["also"] = [n for n in p.get("also", []) if _key(n) != _key(name)]
            taken = []
            for s in d["src"].values():
                for r in s["rows"]:
                    if r.get("w") == p["id"] and _key(r["name"]) == _key(name):
                        r["w"] = new["id"]
                        taken += [*r.get("mails", []), *map(tail, r.get("phones", []))]
            new["mail"], new["tel"] = [x for x in taken if "@" in x][:12], [x for x in taken if "@" not in x][:12]
            p["mail"], p["tel"] = [x for x in p.get("mail", []) if x not in taken], [x for x in p.get("tel", []) if x not in taken]
        else:
            raise ValueError("This is not known here.")
        _save(out, d)
    return about(out)


def cards(out, ids=None) -> bytes:
    """The contacts as a file that a phone understands (vCard 3)."""
    esc = lambda t: str(t).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")
    text = []
    for c in about(out)["cards"]:
        if ids is not None and c["id"] not in ids or c.get("me") or not (c.get("phones") or c.get("mails")):
            continue
        q, w = next((x for x in c.get("posts", []) if not x.get("old")), {}), c["name"].split()
        l = ["BEGIN:VCARD", "VERSION:3.0", f"N:{esc(' '.join(w[1:]))};{esc(w[0])};;;", f"FN:{esc(c['name'])}"]
        l += [f"TITLE:{esc(q['post'])}"] if q.get("post") else []
        l += [f"ORG:{esc(q.get('org', ''))}" + (f";{esc(q['unit'])}" if q.get("unit") else "")] if q.get("org") or q.get("unit") else []
        l += [f"TEL;TYPE=VOICE:{re.sub(r'[^+0-9]', '', x['v'])}" for x in c.get("phones", [])] + [f"TEL;TYPE=FAX:{re.sub(r'[^+0-9]', '', x['v'])}" for x in c.get("fax", [])]
        l += [f"EMAIL:{x['v']}" for x in c.get("mails", [])] + [f"ADR:;;{esc(x['v'])};;;;" for x in c.get("street", [])] + ([f"NOTE:{esc(c['note'])}"] if c.get("note") else [])
        text.append("\r\n".join([*l, "END:VCARD"]))
    return ("\r\n".join(text) + "\r\n").encode("utf-8")


# ---------- questions ----------
FIELDS = [("phones", r"\b(?:tele)?phones?\b|\btel\b|\bnumeros?\b|\bnumbers?\b|\bgsm\b|\bmobile\b|\bcall\b|\bappeler\b|\bappelle\b|رقم|ارقام|هاتف|جوال|نمره|نومرو"), ("fax", r"\bfax\b|فاكس"), ("mails", r"\be ?-?mails?\b(?! (?:from|about|sur)\b)|\bmails?\b(?! (?:from|de|du|about|sur)\b)|\bcourriel\b|\bemail address\b|ايميل|بريد"), ("street", r"\badress?e?\b(?! mail| e ?mail)|\bwhere is\b|\bou (?:est|se trouve)\b|عنوان|اين (?:يقع|توجد)"),
          ("all", r"\bcontacts?\b|\breach\b|\bjoindre\b|\bcontacter\b|\bcoordonnees\b|اتصل|الاتصال|كيف اتواصل")]
FIELDS = [(k, re.compile(r)) for k, r in FIELDS]
SAME = [("secretaire", "secretary", "كاتب", "كاتبه", "sg"), ("general", "generale", "عام"), ("directeur", "director", "directrice", "head", "chef", "مدير", "مديره", "boss"), ("president", "presidente", "رييس", "رييسه", "chancellor", "rector", "recteur"), ("vice", "نايب", "نايبه"), ("doyen", "dean", "doyenne", "عميد"),
        ("responsable", "charge", "responsible", "manager", "مسوول"), ("professeur", "professor", "teacher", "enseignant", "teaches", "teach", "enseigne", "prof", "استاذ", "يدرس", "تدرس"), ("ressources", "hr", "rh", "personnel", "contrat", "contrats", "contract", "contracts", "عقد", "عقود", "الموارد"), ("humaines", "human", "البشريه"), ("bureau", "office", "مكتب"), ("qualite", "quality", "الجوده"),
        ("informatique", "computer", "اعلاميه"), ("universite", "university", "جامعه"), ("faculte", "faculty", "كليه"), ("institut", "institute", "معهد"), ("departement", "department", "قسم"), ("doctorale", "doctoral", "دكتوراليه", "دكتوراه"), ("ecole", "school", "مدرسه"), ("editeur", "editor", "publisher"), ("chair", "chairs", "chairman"), ("ingenieur", "engineer", "مهندس"), ("assistant", "assistante", "مساعد")]
SAME = {w: l[0] for l in SAME for w in l}
FILL = set("""who whom whose what which where when how is are was the a an of at in for to and or do does did can could you i me my we our us give tell show find know please have has there about with it he she they him her his their s
 qui que quoi quel quelle quels quelles est sont le la les l un une des du de d au aux en et ou a ai je tu il elle me moi mon ma mes nous notre vous peux pouvez donne dis trouve cherche svp avec sur son sa ses c ce cette s occupe
 number numbers numero numeros phone telephone tel mail email e address adresse contact contacts reach joindre contacter coordonnees call appeler fax gsm mobile person people personne works work travaille handles handle deals
 من ما ماذا هو هي في على الى عن لي هل اعطني اعطيني رقم هاتف بريد ايميل عنوان الذي التي هذا كيف""".split())


def _stem(w: str) -> str:
    w = re.sub(r"^(?:و|ب|ل)?ال(?=\w{3})", "", w) if AR.search(w) else w
    w = SAME.get(w, w)
    return w[:-1] if len(w) > 4 and w.endswith("s") else w


def _terms(t: str) -> set:
    return {_stem(w) for w in re.findall(r"[\w\u0620-\u064a+#]+", _flat(t).replace("'", " ")) if w not in NOISE and w not in FILL and (len(w) > 1 or w in "cr")}


def asked(out, text: str, flat: str) -> dict | None:
    """A question about somebody: the number, the address, the post, or who does something. Nothing when it is no such question, or when nobody fits."""
    if len(flat) > 160 or not (Path(out) / FILE).exists():
        return None
    bare = " ".join(re.sub(r"[^\w\s+#-]+", " ", flat.replace("'", " ")).split())
    field = next((k for k, rule in FIELDS if rule.search(bare)), "")
    who = bool(re.match(r"^(?:(?:and|et|please|tell me|dis moi|do you know|sais tu|و) )*(?:who|whom|qui|c est qui|من(?! (?:فضلك|اجل))|شكون|اشكون)\b", bare))
    if not field and not who or re.search(r"\b(?:write|ecris|redige|send|envoie|draft|translate|traduis|summari[sz]e|resume|remind|rappelle)\b|\b(?:last|latest|new|unread|dernier|derniers|nouveaux?|show|open|montre|ouvre|lis)\b.*\bmails?\b|\b(?:wrote|cites?|cited|invented|won|painted)\b|اكتب|ارسل|ترجم", bare):
        return None
    d = about(out)
    words = set(re.findall(r"[\w\u0620-\u064a]+", bare))
    named_, best = [], 0
    for c in d["cards"]:
        for n in [c["name"], *c.get("also", [])]:
            k = _key(n)
            hit = len(k & words)
            if hit and (hit > 1 or max(len(w) for w in k & words) > 2):
                if hit > best:
                    named_, best = [], hit
                if hit == best and c not in named_:
                    named_.append(c)
    if best < 2 and AR.search(bare):            # كريم الصالحي is Karim Salhi
        from .agenda import same
        far = [c for c in d["cards"] if not AR.search(c["name"]) and same(c["name"], bare)]
        named_, best = (far, 2) if far else (named_, best)
    want = _terms(bare)
    if named_ and best == 1:                    # one word of a name, and all else means nothing more
        rest = want - {_stem(w) for c in named_ for n in [c["name"], *c.get("also", [])] for w in _key(n)}
        if rest:
            named_ = [c for c in named_ if rest & _terms(" ".join(f"{q['post']} {q['unit']} {q['org']}" for q in c.get("posts", [])))]
    if named_ and len(named_) < 9:
        return {"field": field, "cards": named_[:5], "way": "name"}
    if not want:
        return None
    places = [x for x in d["places"] if x.get("short") and _flat(x["short"]) in words or len(t := _terms(x["name"])) > 1 and len(t & want) >= .7 * len(t) or acronym(x["name"]) in {w.upper() for w in words if len(w) > 2}]
    inside = {i for x in places for i in x.get("who", [])}
    left = want - {w for x in places for w in _terms(f"{x['name']} {x.get('short', '')}")} - {_flat(acronym(x["name"])) for x in places}
    if field and places and not left:
        return {"field": field, "places": places[:3], "way": "place"}
    if not left:
        return None
    if field:                                   # the number of the quality office
        near = [x for x in d["places"] if left <= _terms(x["name"]) and (x.get(field) or field == "all" and (x.get("phones") or x.get("mails")))]
        if near:
            return {"field": field, "places": near[:2], "way": "place"}
    got = []
    for c in d["cards"]:
        if places and c["id"] not in inside:
            continue
        for q in c.get("posts", []):
            t = _terms(f"{q['post']} {q['unit']} {q['org'] if not places else ''}")
            if left <= t and not q.get("old") and (q["post"] or q["unit"]):
                extra = len(_terms(q["post"]) - left) + (3 if "vice" in _terms(q["post"]) and "vice" not in left else 0)
                got.append((extra, c, q, ""))
                break
        else:
            does = [x for x in c.get("does", []) if left - {"professeur", "responsable", "module", "exam", "examen", "cour", "course"} and left - {"professeur", "responsable", "module", "exam", "examen", "cour", "course"} <= _terms(x["t"])]
            if does:
                got.append((5, c, None, does))
    if not got:
        x = next((x for x in d["places"] if field and left <= _terms(x["name"])), None)
        return {"field": field, "places": [x], "way": "place"} if x else None
    low = min(g[0] for g in got)
    got = [g for g in got if g[0] <= (low + 1 if low < 5 else 5)][:12]
    return {"field": field, "cards": [g[1] for g in got], "does": {g[1]["id"]: g[3] for g in got if g[3]}, "way": "post"}


def line(c: dict, T, field="", does=()) -> str:
    """One person in a sentence."""
    q = [x for x in c.get("posts", []) if not x.get("old")][:2]
    post = "; ".join(", ".join(v for v in (x["post"], x["unit"], x["org"]) if v) for x in q)
    say = lambda k, n: [f"{n}: " + ", ".join(x["v"] for x in c[k])] if c.get(k) else []
    ways = {"phones": say("phones", T("phone", "téléphone", "الهاتف")), "fax": say("fax", "fax" if T(1, 1, 0) else "الفاكس"), "mails": say("mails", T("e-mail", "e-mail", "البريد")), "street": say("street", T("address", "adresse", "العنوان"))}
    if field in ways and ways[field]:
        ways = {field: ways[field]}
    elif field in ways:
        ways = {**ways, field: [T({"phones": "no phone number was found", "fax": "no fax was found", "mails": "no e-mail was found", "street": "no address was found"}[field], {"phones": "aucun numéro trouvé", "fax": "aucun fax trouvé", "mails": "aucun e-mail trouvé", "street": "aucune adresse trouvée"}[field], "لم أجد ذلك")]}
    parts = [post, *[x for l in ways.values() for x in l]]
    if does:
        parts.insert(1, T("in charge of ", "responsable de ", "مسؤول عن ") + ", ".join(x["t"] for x in does[:4]))
    elif not field and c.get("does"):
        parts.insert(1, T("in charge of ", "responsable de ", "مسؤول عن ") + ", ".join(x["t"] for x in c["does"][:3]))
    return c["name"] + ": " + ". ".join(p for p in parts if p)


def answer(q: dict, T):
    """What Warqa says: the person and the way to reach them, then where it was read."""
    if q["way"] == "place":
        l = [line({"name": x.get("short") and f"{x['name']} ({x['short']})" or x["name"], **{k: x[k] for k in ("phones", "fax", "mails", "street") if k in x}}, T, q["field"] if q["field"] != "all" else "") for x in q["places"]]
        src = [s for x in q["places"] for s in x.get("src", [])[:2]]
    else:
        l = [line(c, T, q["field"] if q["field"] != "all" else "", q.get("does", {}).get(c["id"], ())) for c in q["cards"]]
        src = [s for c in q["cards"] for s in c.get("src", [])[:1 if len(q["cards"]) > 2 else 2]]
    yield {"say": "\n".join(l), "folk": [{"id": c["id"], "name": c["name"], "phones": [x["v"] for x in c.get("phones", [])], "mails": [x["v"] for x in c.get("mails", [])]} for c in q.get("cards", [])[:12]]}
    seen = set()
    books = []
    for s in src:
        if s["id"] in seen:
            continue
        seen.add(s["id"])
        if s["id"][0] == "m":
            yield {"mail": {"id": int(s["id"][1:]), "subj": s["t"], "name": T("Where I read it", "Où je l’ai lu", "حيث قرأته"), "read": True}}
        else:
            books.append({"id": s["id"][1:], "title": s["t"], "page": s.get("p", 1), "text": ""})
    if books:
        yield {"from": books[:6]}
