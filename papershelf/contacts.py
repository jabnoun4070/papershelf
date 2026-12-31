"""Reading people out of mails and pages: who holds which post, where, and how to reach them. folk.py keeps what is found here.

It reads what people write about themselves: the signature under a mail, a box “for information, contact”, the mails inside a forwarded mail, the head and the foot of a letter, a CV, the column “in charge” of a table. French, English and Arabic.
A signature is read by its layout: the name, then what somebody does, then where. Known words help, but an unknown trade or company is read too, from the place where it stands.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .people import AR, NOT, SMALL, _flat, _key, alike, person

READ = 7                                        # raise it to have everything read again

# ---------- the words ----------
_AR = r"[\u0620-\u064a]"
POST = re.compile(r"\b(?:vice[ -]?)?(?:president|presidente|chancellor|rector|recteur|rectrice)\b(?! du jury)|\bsecretaires?\b(?: general\w*)?|\bsecretary(?: general)?\b|\b(?:co[ -]?)?(?:direct(?:eur|rice|or)|managing director)\b|\bdoyen(?:ne)?\b|\bdean\b|\bchef(?:fe)? (?:de|du|d)\b|\bhead of\b|\bresponsables?\b|\b(?:\w+ )?managers?\b"
                  r"|\bchief \w+(?: \w+)? officer\b|\b(?:ceo|cto|cfo|coo|cio)\b|\bprofesse?ure?\b(?! \w+ [A-Z])|\bprofessor\b|\bmaitre[ -](?:assistante?|de conferences)\b|\bassistante? (?:professor|contractuel\w*|technolog\w*|direct\w+)|\blecturer\b|\benseignante?(?:[ -]chercheur\w*)?\b|\bteacher\b|\bingenieure?\b|\bengineer\b|\bdoctorante?\b|\b(?:phd|doctoral) (?:student|candidate)\b"
                  r"|\bpost ?-?doc\w*\b|\bcherche(?:ur|use)\b|\bresearch(?:er| fellow| assistant| associate)\b|\bcoordinat(?:eur|rice|or)\b|\bcharge(?:e)? (?:de|d)\b|\bconseill(?:er|ere)\b|\b(?:\w+[ -])?editor(?:[ -]in[ -]chief)?\b|\b(?:general |program |programme |conference |technical |publication |local |publicity )?(?:co-?)?chairs?\b|\bavocate?\b|\blawyer\b|\bcomptable\b|\baccountant\b|\bgerante?\b"
                  r"|\badministrat(?:eur|rice|or)\b|\btechnicien(?:ne)?\b|\b(?:software |web )?developer\b|\bdeveloppeu(?:r|se)\b|\bconsultante?\b|\b(?:co-?)?found(?:er|ing)\b|\bcommercial\b|\bdocteur en\b|\bphysician\b|\bmedecin\b|\bpharmacien(?:ne)?\b|\barchitecte?\b|\bofficer\b|\bscientist\b|\bleade?r?\b(?! to\b)|\bpartner\b|\banalyste?\b|\bspecialiste?\b|\bassistante? (?:de|to|a la|du|of)\b|\bassistante?$|\brepresentative\b|\brepresentante?\b|\bstagiaire\b|\bintern\b|\bdesigner\b|\binfirmi(?:er|ere)\b|\bnurse\b|\blibrarian\b|\bbibliothecaire\b|\bjournaliste?\b|\btranslator\b|\btraduct(?:eur|rice)\b|\bacheteu(?:r|se)\b|\bbuyer\b|\bdeleguee?\b|\binspect(?:eur|rice|or)\b|\battachee?\b|\bnotaire\b|\bhuissier\b|\bformat(?:eur|rice)\b|\btrainer\b|\bproviseure?\b|\bheadmaster\b|\badvisor\b|\badviser\b|\bvp\b|\bexecutive\b|\bsupervis(?:or|eur)\b|\bstrategist\b|\bauditor\b|\bauditeur\b|\b(?:econom|statistic|biolog|physic|chem|psycholog)ist\b|\bsurgeon\b|\bchirurgien(?:ne)?\b|\bdentiste?\b|\bpsychologue\b|\bveterinaire\b|\badjointe?\b|\bchefs?\b|\bcurator\b|\btreasurer\b|\breader in\b|\btresori(?:er|ere)\b"
                  rf"|(?<!{_AR})(?:ال)?(?:(?:كاتب|كاتبه) (?:ال)?عام[هة]?|كاتبه|مدير[هة]?(?: (?:ال)?عام[هة]?)?|(?:نايب|نايبه) (?:ال)?رييس[هة]?|رييس[هة]?|عميد[هة]?|منسق[هة]?|استاذ[هة]?|مهندس[هة]?|مسوول[هة]?|مستشار[هة]?|سكرتير[هة]?|باحث[هة]?)(?!{_AR})")
GRADE = re.compile(r"professe?ur|professor|maitre|assistante? (?:prof|contr|tech)|lecturer|enseignant|teacher|doctora|phd|docteur en|استاذ|باحث")      # a grade, beside which a post may stand
UNIT = re.compile(r"\b(?:service|departe?ment|division|direction|bureau|office(?! (?:national|municipal|regional|central|for|of the))|unite|unit|dept?|cellule|laboratoire|laboratory|lab|research group|equipe|team|ecole doctorale|doctoral school|secretariat|bibliotheque|library|decanat)\b"
                  rf"|(?<!{_AR})(?:ال)?(?:مصلحه|قسم|اداره|مكتب|مخبر|وحده|مدرسه الدكتوراه|كتابه)(?!{_AR})")
ORG = re.compile(r"\b(?:institut(?:es?|s|ions?)?|universit(?:e|es|y|ies|at|a)|univ|facult(?:e|es|y|ies)|ecole|school|college|academy|academie|minist(?:ere|ry)|societe|company|entreprise|hopital|hospital|clinique|clinic|chu|banque|bank|fondation|foundation|association|agence|agency|centre|center|polytechni\w+|lycee|commissariat|municipalite|cabinet|groupe|group|press|publishing|labs|laboratories|technolog(?:y|ies)|systems|robotics|museum|musee|mairie|council|trust|pharmac(?:y|ie)|theatre|travel|syndicat|federation|cooperative|tribunal|rectorat|prefecture|observato(?:ry|ire)|software|industries|studios?|ventures|partners|consulting|solutions|holdings?|conference|office (?:national|municipal|regional|central)|chambre (?:de|d|des)|chamber of)\b"
                 r"|\b(?:sarl|suarl|s\.a\.?|sas|ltd|limited|llc|gmbh|kgaa|inc|corp|plc|b\.v|spa|srl|ag & co)\b\.?"
                 rf"|(?<!{_AR})(?:ال)?(?:معهد|جامعه|كليه|وزاره|مدرسه|شركه|مستشفي|بنك|مركز|جمعيه|بلديه|مندوبيه)(?!{_AR})")
LEGAL = re.compile(r"\b(?:sarl|suarl|sas|ltd|limited|llc|gmbh|kgaa|inc|corp|plc|b\.v|srl|ag|pbc|suarl|sprl|bv|oy|ab|spa|co\. ltd)\b\.?")
STREET = re.compile(r"\b(?:avenue|av\.?|rue|route|boulevard|bd|street|st\.|road|rd\.?|\w*strasse|\w*straße|str\.|\w*platz|plaza|place|b ?\.? ?p ?\.? ?\d+|bp|p\.? ?o\.? ?box|cedex|zone industrielle|immeuble|campus|cite)\b(?=.*\d)|(?:شارع|نهج|ص ?\. ?ب|طريق)(?=.*\d)")
CLOSE = re.compile(r"^\W*(?:-- ?$|cordialement|bien (?:cordialement|a vous)|(?:tres )?cordialement|crd(?:l?t)?\b|sinceres? salutations|salutations|respectueusement|amicalement|merci|(?:(?:very |with )?(?:best|kind|warm)(?:est)?(?: personal)?|with) regards|all the best|many thanks|bonne (?:journee|soiree|reception|continuation)|au plaisir|regards|sincerely|yours|thanks|thank you|cheers|best,?$|mit freundlichen|veuillez agreer|مع (?:فايق )?(?:التقدير|الشكر|التحيه|خالص)|وتفضلوا|تحياتي|والسلام|شكرا)")
CALL = re.compile(r"pour (?:toute|plus d.?) ?(?:information|renseignement|question)|(?:please )?contact(?:er|ez)?\b|for (?:any |more |further )?(?:information|questions?|enquir)|للاستفسار|للاتصال|لمزيد")
SAID = set("best kind warm regards dear hello bonjour bonsoir cher chere salut hi forwarded message original reply forward unsubscribe privacy policy support portal update preferences important dates click here read more thank thanks cordialement merci objet object subject sujet sent envoye date copyright rights reserved view browser web version download app store google play new today tomorrow monday tuesday wednesday thursday friday saturday sunday lundi mardi mercredi jeudi vendredi samedi dimanche janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre january february march april june july august september october november december terms conditions help center newsletter follow facebook linkedin instagram twitter youtube tunisie tunisia france germany monastir tunis sousse sfax paris london berlin challenge session examen calendrier module year annee call papers paper special issue open access journal volume machine learning deep data artificial intelligence workshop congress symposium proceedings track keynote confirmation order account security programmation algorithmique algorithme analyse algebre architecture logiciel logiciels reseau reseaux base bases donnees java python sql uml php html javascript css natural language processing understanding recognition vision computer science sciences theorie mathematiques physique probabilites statistiques receipt invoice facture".split())
SAID_AR = set("تفضلوا بقبول فايق عبارات التقدير الاحترام خلوا السيدات الساده السيد السيده روساء عمداء مديرو مديري الجامعات الموضوع المرجع المصاحيب تحيه طيبه وبعد شكرا الشكر الجزيل اللازم الاجراء بلاغ اعلام دعوه الدعوه ورشه برنامج البرنامج دوره الدوره مشروع النظام الاساسي الخاص السنه يوم الاثنين الثلاثاء الاربعاء الخميس الجمعه السبت الاحد جانفي فيفري مارس افريل ماي جوان جويليه اوت سبتمبر اكتوبر نوفمبر ديسمبر المنستير تونس الهاتف الفاكس العنوان البريد الموقع".split())
ROBOT = re.compile(r"^(?:no.?reply|ne.?pas.?repondre|do.?not.?reply|noreply|mailer|bounce|notification|notify|news|newsletter|info.?mail|alert|auto|system|marketing|updates?|invitations?|recommendations?|invoices?|billing|receipts?|statements?|orders?|payments?|membership|digest|report|daily|weekly|store)\b|\breports?@|no.?reply|donotreply", re.I)
SHARED = re.compile(r"^(?:info|contact|secretariat|admin|office|support|service|scolarite|bureau|direction|rh|hr|help|sales|commercial|accueil|webmaster|editor\w*|conference|chairs?|program|submission|registration|\w*secretariat|um|enquir\w+)\b", re.I)
FREE = re.compile(r"^(?:gmail|googlemail|yahoo|ymail|hotmail|outlook|live|msn|icloud|me|mac|aol|gmx|web|proton|protonmail|orange|wanadoo|free|sfr|laposte|topnet|planet|gnet|yandex|mail)\.", re.I)
NOISE = set("de du des la le les l d et en a au aux of the and for in on at to sur pour".split())

# ---------- numbers and addresses ----------
_LABEL = r"(?:t[ée]l[ée]?(?:phone)?s?|phone|mobile|mob|gsm|portable|port|cell(?:ulaire|ular)?|whats ?app|fax|t[ée]l[ée]copie|standard|direct|num[ée]ro|appel|call|service client|customer service|accueil|r[ée]ception|hotline|infos?|livraison|urgences?|r[ée]servations?|support|هاتف|الهاتف|جوال|الجوال|المحمول|فاكس|الفاكس|واتساب|نقال)"
LABEL = re.compile(rf"(?<!\w)({_LABEL})\b(?:\s*(?:n°|no)\.?)?(?:\s*/\s*{_LABEL})?[\s.:：)\-–]*(?=[+(\d])", re.I)
NUMBER = re.compile(r"(?<![\w@./#-])(?<!\d:)(\+|00)?\s?(\(?\+?\d{1,4}\)?(?:[ .\-–/]{0,3}\(?\d{1,4}\)?){1,7})(?![\w@]|[-/]\d|\.\d)")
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
    if not 6 < len(d) < 16 or re.fullmatch(r"(?:19|20)\d\d(?:0[1-9]|1[0-2])(?:[0-3]\d)|(?:19[5-9]|20[0-4])\d(?:19[5-9]|20[0-4])\d|(\d)\1+", d):
        return ""
    if not far and d.startswith("216") and len(d) == 11:
        far = True
    if d.startswith("216") and len(d) == 11:
        return f"+216 {d[3:5]} {d[5:8]} {d[8:]}"
    if len(d) == 8:
        return f"{d[:2]} {d[2:5]} {d[5:]}"
    if d.startswith("330") and len(d) == 12:       # +33 (0)7 …: the nought in brackets is not dialled
        d = "33" + d[3:]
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
    line = re.sub(r"(?<=\d)[ .-]?\(0\)[ .-]?", " ", line)      # +44 (0)20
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
            own = len(b := BAR.split(plain)) > 2 and re.search(r"[|/•·–-]\s*$", plain[:m.start()]) and re.match(r"\s*(?:$|[|/•·–-]\s)", plain[m.end():]) and named(b[0])      # “name / post / place / number” on one line
            if not (len(d) == 8 or raw.startswith(("+", "00", "(+")) or d.startswith("216") and len(d) == 11 or len(d) == 10 and (d[0] == "0" or re.fullmatch(r"\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}", raw))) or re.search(r"\d/\d{1,2}/\d", raw) or not own and (len(rest) > 34 or len(rest) > 3 and not re.search(r"[:：]\s*$", plain[:m.start()])) or len(d) == 8 and re.search(r"\b(?:cin|id|ref|n°|code|cnss|rib|iban|matricule)\b", _flat(line)):
                continue
        into = fax if sure and FAX.search(word[-1][1]) else tel
        for x in [n, *(number(re.sub(r"\D", "", n)[:-len(e)] + e) for e in more)]:
            if x and x not in into:
                into.append(("+" + x if n.startswith("+") and not x.startswith("+") else x))
    return tel[:6], fax[:3]


# ---------- one line ----------
def tidy(t: str) -> str:
    t = re.sub(r"[\u200e\u200f\ufeff\u202a-\u202e]", "", t)
    t = re.sub(r"\*{2,}|\*(?=[^\W\d_]{2})|(?<=[^\W\d_]{2})\*", " ", t)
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
        t = re.sub(r"(?<=[\u0620-\u0652])[“”\"'’‘«»`]+(?=[\u0620-\u0652])", "", t)      # what a scan puts inside a word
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
    return "".join(w[0] for w in re.findall(r"\b[a-z]+", _flat(name).replace("'", " ")) if w not in NOISE).upper()


WEAK = set("systems software labs laboratories robotics travel services solutions partners studio studios ventures consulting holding holdings industries technologies technology trust council conference press publishing group groupe cabinet".split())      # these name a house only with a capital
TAIL = re.compile(r"(?:[a-z&/-]+ ){0,4}(?:secretary|assistant|consultant|accountant|attendant|advis[eo]r|fellow|nurse|officer|curator|keeper|librarian|clerk|intern|trainee|student|candidate|coordinator|technician|designer|developer|engineer|specialist|analyst|manager|director|editor|producer|organi[sz]er|lecturer|tutor|scientist|surgeon|counsel|supervisor|programmer|architect|planner|inspector|translator|registrar|receptionist)")      # an English post ends with what somebody is
STUDY = re.compile(r"\b(?:ing|cpi|mp|mr|lp|lt|licence|master|mastere|bts|dut)[ -]?[1-5](?!\d)|\b(?:td|tp|groupe?)[ -]?\d\b|\b[1-5](?:ere|eme|e|er) annee\b|\betudiante? en\b")
JUNK = re.compile(r"©|\ball rights reserved\b|^(?:consulte[rz]?|clique[rz]?|voir|view|click|see|decouvr\w+|telecharge\w+|register|join|submit|inscri\w+|download|open|read|lire|aceptar|accepter|accept|cc|objet|subject|fwd|re|tr|ref) |\bview in (?:your )?browser\b|\b(?:your|my|votre|vos|notre|nos|our|ton|mon|tu|su) (?:supervision|direction|encadrement|respuesta|response|reponse|account|compte)\b|\bunder (?:the|your|my) supervision\b|https?:|www\.|\blogo\b|<|\bdue\b.*\d{4}|\bplease\b|\btaking place\b")
JUNK2 = re.compile(r"^\W*[\U0001F300-\U0001FAFF\u2600-\u27BF]|^\d+\)|(.)\1{4}")
CODE = re.compile(r"(?:[A-Z]{2,6}-){1,3}[A-Z\d-]*\d+[A-Z\d-]*|[A-Z\d]+\d{2,}[A-Z\d]*")      # PMQ-CA-01-02: the code of a form
VIA = re.compile(r"^\W*(?:ع ?/ ?ط|s ?/ ?c\b|sous couvert)")


def _cut(line: str) -> dict:
    """The post, the service and the house that a line names: “Secrétaire général à l’institut …”."""
    t = re.sub(r"\((?:s|es|e)\)", "s", tidy(line)).strip(" ,;.-–—")
    t = re.sub(r"^en tant que |^en (?:sa |ma )?qualité de |^as (?:the |a |an )?(?=[A-Z])", "", t, flags=re.I)
    if JUNK.search(_flat(t)) or JUNK2.search(t):
        return {}
    if len(t.split()) < 9 and STUDY.search(_flat(t)) and not POST.search(_flat(t)):      # ING3 INFO TD2: a student says the class
        return {"post": t}
    f, out = _flat(t), {}
    if len(f) != len(t):
        f = "".join(_flat(c) or c for c in t)
        f = f if len(f) == len(t) else t.lower()
    if TAIL.fullmatch(f):                       # Conference Secretary, Museum Curator: what stands before the trade says only of what
        return {"post": t}
    if (m := re.fullmatch(r"([^,|:]{4,60}?)\s(?:at|chez|à|@)\s(?:the )?(.{3,90})", t)) and (TAIL.fullmatch(_flat(m[1])) or POST.match(_flat(m[1]))) and m[2][0].isupper() and not (UNIT.match(_flat(m[2])) or "," in m[2]):      # Dean of Students at Moss University
        return {"post": m[1], "org": m[2].strip(" .")}
    p = POST.search(f)
    free = lambda m: not (m[0] in WEAK and not t[m.start()].isupper()) and not (p and p.start() <= m.start() < p.end()) and not (m[0] in ("universites", "universities") and re.search(r"\bdes $", f[:m.start()]))
    u, o = (next((m for m in rule.finditer(f) if free(m)), None) for rule in (UNIT, ORG))
    if p and u and u.start() >= p.end() and re.fullmatch(r"\s*(?:de |du |d.|de la |of |to )?\s*", f[p.end():u.start()]) and re.match(r"\s*(?:$|[,;:|(–-]|(?:a|au|at|chez|in|of|de|du) (?!\w+$))", f[u.end():]) and not re.fullmatch(r"\s*of (?:the )?", f[p.end():u.start()] if False else ""):      # Chef de service, Assistante de direction
        class _P:                               # the post is longer than its first word
            start, end = staticmethod(lambda a=p.start(): a), staticmethod(lambda b=u.end(): b)
        first = p[0]
        p, u = _P, next((m for m in UNIT.finditer(f, u.end())), None)
    else:
        first = p[0] if p else ""
    if o and LEGAL.fullmatch(o[0].strip()):     # Verdex SARL: the name stands before the word
        a = max([p.end() if p and p.end() <= o.start() else 0, *(x.end() for x in re.finditer(r"[,|:(]\s*|\s[-–—@]\s|\s(?:a|at|chez|with)\s", f[:o.start()]))])
        if re.search(r"\w", f[a:o.start()]):
            k = _cut(re.sub(r"[\s,|:(@–-]*(?:\s(?:à|a|at|chez|with))?\s*$", "", t[:a])) if a else {}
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
    if p and re.match(r"\s*of ", f[p.start():].replace(first, "", 1)) or p and first.endswith(" of"):      # Head of the Moss Lab: the lab is the Moss Lab
        x = next((m for m in (u, o) if m and m.start() > p.end()), None)
        gap = re.match(r"\s*(?:of )?(?:the )?((?:[\w-]+ ){1,3})$", f[p.end():x.start()]) if x else None
        if gap and gap[1] != "the " and " of " not in gap[1]:
            a = p.end() + gap.start(1)
            l = [x.strip(" ,;:|(-–/") for x in t[a:].split(",")]
            more = {k: v for y in l[1:] for k, v in _cut(y).items() if k != "post"}
            return {**more, "post": re.sub(r" of$", "", t[:p.end()].strip()), ("unit" if x is u else "org"): l[0]}
    back = lambda m: m.start() - len(q[0]) if m and (q := re.search(r"(?:(?<![^\s,;|(–-])[A-ZÀ-Þ][\w&'’.-]* )+$", t[p.end() if p else 0:m.start()])) and re.match(r"(?:press|labs|laboratories|studio|ventures|partners|consulting|solutions|holding|hospital|college|school|academy|bank|foundation|group|agency|center|centre|clinic|company|university|institute|lab|department|office|library|team|unit)\b", f[m.start():]) else m.start()      # Oakhurst Press, Greenhaven General Hospital
    marks = sorted([(back(m) if k != "post" else m.start(), k) for m, k in ((p, "post"), (u, "unit"), (o, "org")) if m and not (k == "org" and u and u.start() <= m.start() < u.end())])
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
            out[k] = re.sub(r"^the ", "", out[k])
    if "post" in out:
        if re.fullmatch(r"(?:les )?responsables?", _flat(out["post"])):
            out["post"] = "Responsable"
    return {k: v for k, v in out.items() if v and len(v) > 1}


def kind(line: str) -> dict:
    """What a line of a signature says: any of post, unit, org, phones, fax, mails, web, street."""
    t = tidy(line)
    if not t or len(t) > 190:
        return {}
    if named(t) or re.match(r"en tant que |en (?:sa|ma) qualite de ", _flat(t)):      # the beginning of a sentence: “En tant que directrice du centre, j’ai le plaisir …”
        return {}
    f, out = _flat(t), {}
    tel, fax = phones(t)
    mails, web = [m.lower() for m in EMAIL.findall(t)], [w.rstrip("./") for w in WEB.findall(t)]
    for k, v in (("phones", tel), ("fax", fax), ("mails", mails), ("web", web)):
        if v:
            out[k] = v
    if STREET.search(f) and not re.search(r"https?:|<", t) and (len(f.split()) < 10 or re.search(r"\b\d{4,6}\b|\b\d{1,4}(?: ?bis)?,? (?:rue|avenue|av|bd|boulevard|route|street|road)\b", f)) and not EMAIL.fullmatch(t.split(" ")[0]) and not re.match(r"^\W*\d{1,2}[.)] +[A-Z]", t):
        t = re.split("\ufffd", t)[0]
        t = re.sub(r"\s*[\u0600-\u06ff].*$", "", t) if re.match(r"[A-Za-z]", t) else t
        if AR.search(t) and re.search(r"[^\W\d_]\d|\d[^\W\d_]|[©%{}]", t):
            return out                          # a scan that was read badly
        out["street"] = re.sub(r"^\W*(?:adresse|address|العنوان)\s*[:：]\s*", "", t, flags=re.I).strip(" .-–:")
        if (m := LABEL.search(out["street"])) and m.start() > 8:
            out["street"] = out["street"][:m.start()].strip(" .,-–:|")
        if (o := ORG.search(f) or UNIT.search(f)) and re.search("[,،]", t) and o.start() < 60:      # Green Leaf Verlag GmbH, Lindenplatz 3, 14197 Berlin
            a, b = re.split("[,،]", t, maxsplit=1)
            if (ORG.search(_flat(a)) or UNIT.search(_flat(a))) and not STREET.search(_flat(a) + " 1"):
                out["org"], out["street"] = a.strip(), b.strip(" .")
        return out
    words = f.split()
    if len(words) > 9 and not (tel or fax) and re.search(r"\b(?:sent|send|envoye|adresse a|message|write|ecrire|vous|you|your|votre)\b", f):
        return {}
    if len(words) > 11 and re.search(r"\b(?:if|please|may|this|your|vous|votre|veuillez|si|contient|contains)\b", f):
        return {}                               # “if you are not the intended recipient, call …”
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
            if re.search(r"\S\s*[·•&]\s*[A-ZÀ-Þ]\w+$", out[-1]) and named(re.split(r"\s*[·•&]\s*", out[-1])[0]) and re.fullmatch(r"(?:[A-ZÀ-Þ][\w'’-]+\s?){1,3}", t):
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


_WROTE_AR = re.compile(r"^\W*(?:في|بتاريخ)\s.{6,60}?\s?كتبت?\s+([^<:]{3,60}?)\s*<?([\w.+-]+@[\w.-]+)?>?\s*:?\s*$")


def heads(v: str) -> list[tuple[str, str]]:
    """The people of “From: DARAVEL, Côme <x@y>, …”."""
    v = re.sub(r"\[mailto:|\]", " ", v)
    out = [(re.sub(r"^[\s,;\"'“”*]+|[\s,;\"'“”*]+$", "", a), b.lower()) for a, b in re.findall(r"([^<>;]*?)\s*<\s*([\w.+-]+@[\w.-]+)\s*>", v)]
    return out or [("", m.lower()) for m in EMAIL.findall(v)] or [(v.strip(" *\"'"), "")]


def cuts(text: str, who=("", "")) -> list[dict]:
    """The mails inside a mail: [{who: (name, address), lines, to}]. The newest comes first."""
    lines = [y for x in text.replace("\r", "").split("\n") for y in unglued(re.sub(r"^(?:\s*>)+\s?", "", x)).split("\n")]
    out = [{"who": who, "lines": [], "to": []}]
    n = 0
    while n < len(lines):
        x = lines[n].strip()
        nxt = lines[n + 1].strip() if n + 1 < len(lines) else ""
        two = f"{x} {nxt}"
        m = _WROTE.match(x) or (_WROTE.match(two) if re.match(r"^\W*(?:on|le)\b", x, re.I) and len(x) > 12 else None)
        m = m or _WROTE_AR.match(x)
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
    for s in out[1:]:                           # Gmail puts the signature of who forwards below the mail that is forwarded
        for j in [j for j, x in enumerate(s["lines"]) if x.strip() in ("--", "—")]:
            head = next((x for x in s["lines"][j + 1:j + 4] if x.strip()), "")
            w = named(head) or named(re.split(r"[,|–-]", tidy(head))[0])
            if w and named(who[0]) and alike(w[0], named(who[0])[0]) and not alike(w[0], (named(s["who"][0]) or ("",))[0] or "-"):
                out[0]["lines"] += ["", *s["lines"][j:]]
                s["lines"] = s["lines"][:j]
                break
    return out


GLUED = re.compile(r"(?<=[a-zà-ÿ])(?=(?:T[ée]l|Fax|Mob(?:ile)?|GSM|Portable|E-?mail|Phone)\s?[.:])")


def unglued(line: str) -> str:
    """Some mail programs lose the line breaks of a signature: “Orlane VastelSecrétaire générale à l’institutd’optiqueTél: 70111222”."""
    joints = len(re.findall(r"[a-zà-ÿ]{2}[A-ZÀ-Þ][a-zà-ÿ]{2}", line))
    if not GLUED.search(line) and not (joints > 1 and ORG.search(_flat(re.sub(r"(?<=[a-zà-ÿ])(?=[A-ZÀ-Þ])", " ", line)))) or len(line) > 400:
        return line
    line = GLUED.sub("\n", line)
    return re.sub(r"(?<=[a-zà-ÿ]{2})(?=[A-ZÀ-Þ][a-zà-ÿ]{2})", "\n", re.sub(r"(?<=[a-zà-ÿ]{3})(?=d['’][a-zà-ÿ]{4})", " ", line))


def _put(row: dict, k: dict) -> None:
    for x in ("phones", "fax", "mails", "web"):
        row[x] = [*row.get(x, []), *(v for v in k.get(x, []) if v not in row.get(x, []))][:6]
    for x in ("post", "unit", "org", "street"):
        if k.get(x):
            if not row.get(x):
                row[x] = k[x][:160]
            elif x == "post" and len(row["post"]) < 90 and _flat(k[x]) not in _flat(row[x]):
                row[x] += ", " + k[x][:90]


GLOSS = {"معهد": "institut", "عالي": "superieur", "اعلاميه": "informatique", "رياضيات": "mathematiques", "منستير": "monastir", "جامعه": "universite", "كليه": "faculte", "علوم": "sciences", "طب": "medecine", "وزاره": "ministere", "تعليم": "enseignement", "بحث": "recherche", "علمي": "scientifique", "مدرسه": "ecole", "وطنيه": "nationale", "مهندسين": "ingenieurs",
         "university": "universite", "faculty": "faculte", "institute": "institut", "higher": "superieur", "school": "ecole", "mathematics": "mathematiques", "mathematique": "mathematiques", "engineering": "ingenieurs", "engineers": "ingenieurs", "medicine": "medecine", "ministry": "ministere", "education": "enseignement", "research": "recherche", "national": "nationale", "science": "sciences", "technology": "technologie", "laboratory": "laboratoire",
         "تونس": "tunis", "سوسه": "sousse", "صفاقس": "sfax", "قابس": "gabes", "قيروان": "kairouan", "مهديه": "mahdia", "بنزرت": "bizerte", "تكنولوجيا": "technologie", "تكنولوجيه": "technologiques", "دراسات": "etudes", "اداب": "lettres", "حقوق": "droit", "اقتصاديه": "economiques", "تصرف": "gestion", "صيدله": "pharmacie", "تطبيقيه": "appliquees", "انسانيه": "humaines", "لغات": "langues", "فنون": "arts",
         "اتصال": "communication", "اتصالات": "communication", "تكنولوجيات": "technologie", "technologies": "technologie", "communications": "communication", "computer": "informatique", "مركز": "centre", "center": "centre", "مخبر": "laboratoire"}


def _words(name: str) -> set:
    """The words of a house that count, in French also when it is written in Arabic."""
    return set(_words_(name))


@lru_cache(20_000)
def _words_(name: str) -> frozenset:
    out = set()
    for w in re.findall(r"[\w\u0620-\u064a]+", _flat(name).replace("'", " ")):
        if AR.search(w):
            bare = next((x for x in (w, re.sub(r"^و?(?:ال|بال|لل)", "", w), re.sub(r"^[وبل]", "", w)) if x in GLOSS), w)
            w = GLOSS.get(bare, bare)
        w = GLOSS.get(w, w)
        if w not in NOISE and len(w) > 1:
            out.add(w)
    return frozenset(out)


@lru_cache(100_000)
def same_house(a: str, b: str) -> bool:
    x, y = _flat(a).strip(" .,"), _flat(b).strip(" .,")
    if not x or not y:
        return False
    if x == y or min(len(x), len(y)) > 19 and re.match(rf"{re.escape(min(x, y, key=len))}(?: ?[,;(–-]| (?:de|d|et|of|and)\b)", max(x, y, key=len)):
        return True
    for p, q in ((a, b), (b, a)):               # FSM is the Faculté des Sciences de Monastir, also when it is written behind it
        if re.fullmatch(r"[A-Z][A-Za-z]{2,9}", p.strip()) and sum(c.isupper() for c in p) > 2 and (p.strip().upper() == acronym(re.sub(r"\([^)]*\)", "", q)) or len(q) > 12 and re.search(rf"\({re.escape(p.strip())}\)|[-–] ?{re.escape(p.strip())}$", q)):
            return True
    u, v = _words_(a), _words_(b)
    if bool(AR.search(a)) != bool(AR.search(b)):
        return len(u) > 1 and u == v
    if u == v and len(u) > 1:                   # University of Monastir, Université de Monastir
        return True
    return len(u & v) > 2 and len(u & v) >= .8 * max(len(u), len(v))


def place(l: list) -> str:
    """The nearest house of a letterhead: the institute, not the university or the ministry above it."""
    l = [x for x in l if 3 < len(x) < 110 and not re.search(r"\)\w|\w\(\S*$|[©%{}]", x) and not (AR.search(x) and " " not in x.strip()) and not (AR.search(x) and (m := ORG.search(_flat(x))) and m.start() > 4) and not re.search(r"[:?!]|\b(?:annee|session|calendrier)\b", _flat(x)) and not re.match(r"[a-zà-ÿ]['’]?\w* .*\b(?:lance|organise)", x)]
    rank = lambda x: (2 if re.search(r"minist|وزاره", f := _flat(x)) else 1 if re.search(r"\buniversit|جامعه", f) and not re.search(r"institut|facult|ecole|معهد|كليه|مدرسه", f) else 0)
    return min(l, key=rank, default="")


# ---------- a signature, read by its layout ----------
DOES = re.compile(r"(?:(?<!i)eure?|euse|rice|iere?|iste|logue|ien|ienne|(?<!nd)aire|iatre)$")         # Greffière, Conservateur: the first word in French
AGENT = re.compile(r"(?:eure?|euse|rice|iere?|iste|logue|ien|ienne|(?<!nd)aire|ante?|iatre|or|er|ist|ian|ar|eer|sel|yst)$")
FIELD = re.compile(r"^\W*(?:(?P<name>nom(?: et pr[ée]nom)?|name|full name|الاسم)|(?P<post>fonction|title|job title|poste?|position|qualit[ée]|grade|r[ôo]le|الوظيفة|الصفة|الخطة)|(?P<org>[ée]tablissement|company|organi[sz]ation|soci[ée]t[ée]|entreprise|employer|institution|affiliation|المؤسسة)|(?P<unit>d[ée]partement|department|service|laboratoire|unit|القسم))\s*[:：]\s*(?P<say>.+)$", re.I)
BAR = re.compile(r"\s*[|•·~\t‖▪■◆►»]\s*|\s+[-–—/]\s+")
SKIP = re.compile(r"\b(?:envoye (?:de|depuis)|sent from|get outlook|telecharger outlook|unsubscribe|se desabonner|follow us|suivez|linkedin|facebook|twitter|instagram|youtube|website|site web|visit(?:ez)?|think before|avant d.imprimer|please consider|pensez a)\b|^\W*[“\"«].*[”\"»]\W*$")
LAND = re.compile(r"^[^,|:]{2,40}(?:, ?| [-–] ?)(?:tunisi[ea]|france|algeri[ea]|algerie|maroc|morocco|libya|libye|egypte?|germany|deutschland|allemagne|italy|italie|italia|spain|espagne|portugal|belgi(?:um|que)|suisse|switzerland|netherlands|pays-bas|turkey|turquie|turkiye|canada|quebec|usa|united states|uk|u\.k\.|united kingdom|england|scotland|ireland|india|china|japan|qatar|ksa|saudi arabia|uae|oman|kuwait|تونس|الجزاير|المغرب|ليبيا|مصر)\W*$")
DEGREE = re.compile(r"^(?:Ph\.?\s?D\.?|D\.?Sc\.?|M\.?Sc\.?|B\.?Sc\.?|MBA|M\.?D\.?|HDR|HdR)(?=\s*(?:$|,))|(?<=,)\s*(?:Ph\.?\s?D\.?|D\.?Sc\.?|M\.?Sc\.?|B\.?Sc\.?|MBA|HDR|HdR)\s*(?=$|,)")      # a degree is no post
CAPS = re.compile(r"[A-Z][A-Z\d&-]{2,10}")


def _agent(t: str) -> bool:
    """Does it sound like somebody who does something? Registrar, Greffière, Customer Success Manager."""
    w = re.findall(r"[^\W\d_]+", _flat(t))
    return bool(w) and len(w) < 9 and (len(w[0]) > 4 and bool(DOES.search(w[0])) or len(w[-1]) > 4 and bool(AGENT.search(w[-1])) or any(len(a) > 4 and AGENT.search(a) and b in ("of", "to", "for", "de", "du", "en") for a, b in zip(w, w[1:]))) and not CAPS.fullmatch(t.strip())


def _like(t: str, domain: str) -> int:
    """How much these words look like a house: 3 when the address of the sender says the same."""
    f, d = _flat(t), re.sub(r"[^a-z]", "", _flat(domain))
    if d and (len(a := acronym(t)) > 2 and d.startswith(a.lower()) or any(len(w) > 4 and w in d for w in re.findall(r"[a-z]+", f)) or CAPS.fullmatch(t.strip()) and t.strip().lower() in d):
        return 3
    if ORG.search(f) or LEGAL.search(f):
        return 3
    if CAPS.fullmatch(t.strip()):
        return 2
    if AR.search(t):
        return int(len(t.split()) > 1)
    w = [x for x in re.findall(r"[^\W\d_][\w'’.-]*", t) if x.lower() not in SMALL and _flat(x) not in NOISE]
    return int(bool(w) and all(x[0].isupper() for x in w))


def _generic(x: str) -> bool:
    """School and musée alone name no house."""
    w = [a for a in re.findall(r"[^\W\d_]+", x) if _flat(a) not in NOISE]
    return len(w) < 2 and not CAPS.fullmatch(x.strip())


def roles(pieces: list[str], domain="") -> dict:
    """Which piece is the post, which the service, which the house. Known words help; where there are none, the order decides."""
    out, open_ = {}, []

    def put(k, v):
        v = re.split(r"\s*[\U0001F300-\U0001FAFF\u2600-\u27BF]", v)[0].strip(" ,;:.|(-–/[")
        if v.count("(") > v.count(")"):
            v = v + ")" if len(v) - v.rindex("(") < 14 else v[:v.rindex("(")].strip()
        if not v or JUNK.search(_flat(v)) or JUNK2.search(v) or k != "post" and (CODE.fullmatch(v) or LAND.search(_flat(v)) and len(v.split()) < 4):
            return
        if k == "post" and out.get("post") and _flat(v) not in _flat(out["post"]) and len(out["post"]) < 70:
            out["post"] += ", " + v
        elif k == "unit" and out.get("unit") and _flat(v) not in _flat(out["unit"]) and len(out["unit"]) < 90:
            out["unit"] += "; " + v             # the school that somebody heads, and their laboratory
        else:
            out.setdefault(k, v)
    for n, x in enumerate(pieces):
        x = DEGREE.sub("", x).strip(" ,;-–")
        if not x:
            continue
        if (m := re.fullmatch(r"([^()]{4,60}?)\s*\(([^()]{3,80})\)", x.strip())) and not re.search(r"\d", m[2]) and not (CAPS.fullmatch(m[2]) and ORG.search(_flat(m[1]))) and (_cut(m[1]).get("post") or _agent(m[1]) or _like(m[2], domain) > 2):      # Pharmacienne (Hôpital …)
            x = f"{m[1]}, {m[2]}"
        bits = [b for b in re.split(r"\s*[,;]\s+", x) if b]
        for i, b in enumerate(bits):
            k = _cut(b)
            w = re.findall(r"[^\W\d_]+", _flat(b))
            if k and not k.get("post") and w and len(w) < 6 and (len(w[0]) > 5 and DOES.search(w[0]) and not UNIT.match(_flat(b)) and not ORG.match(_flat(b)) or len(w) < 4 and re.search(r"(?:er|or|ist|ian|eer)$", w[-1]) and w[-1] not in ("superior", "center", "tower", "water") and not ORG.search(w[-1])):
                k = {"post": b}                 # Conservateur de musée, Lab Technician
            for u in ("unit", "org"):           # Deputy Head of School, Conservateur de musée
                if k.get("post") and k.get(u) and _generic(k[u]) and _like(k[u], domain) < 4 and not (u == "org" and domain and _flat(k[u]) in _flat(domain)):
                    k = {"post": b}
            if k.get("org") and not k.get("post") and _agent(b.split()[0]) and _flat(b.split()[0]) not in _flat(domain) and re.search(r"\s(?:à|a|at|chez|@)\s", b):
                a, c = re.split(r"\s(?:à|a|at|chez|@)\s", b, maxsplit=1)
                k = {"post": a, "org": c}
            if (not k or set(k) == {"org"}) and (m := re.match(r"(.{4,60}?)\s(?:at|chez|@|à|a(?=\s[A-ZÀ-Þ]))\s(.{2,})$", b)) and not ORG.search(_flat(m[1])) and not UNIT.search(_flat(m[1])) and (m[2][:1].isupper() or m[2].startswith(("the ", "la ", "le ", "l'", "l’"))) and (not k or _like(m[2], domain)):
                k = {"post": m[1], "org": re.sub(r"^the ", "", m[2], flags=re.I) if k else m[2]}
            if not k and i and out.get("unit") and not out.get("org") and _like(b, domain) < 2 and (len(b.split()) > 2 or re.search(r"\d", b)):
                out["unit"] += ", " + b         # Laboratoire Lichens, Pierres et Applications LPLab
                continue
            if k:
                for a, v in k.items():
                    put(a, v)
            else:
                open_.append((n, i, b))
    for n, i, b in open_:
        like = _like(b, domain)
        if like > 2 and not out.get("org"):
            put("org", b)
        elif i and out.get("post") and (like < 1 or _generic(b) and like < 2 or out.get("org")):
            if len(b.split()) < 5:              # Vice President, Sales
                out["post"] += ", " + b
        elif _agent(b) or not out.get("post") and not out.get("org") and len(open_) > 1 and n < open_[-1][0] or not out.get("post") and out.get("org"):
            put("post", b)
        elif not out.get("org") and like:
            put("org", b)
        elif not out.get("post") and len(b.split()) < 7:
            put("post", b)
    return out


def signature(lines: list[str], sender=("", "")) -> tuple[dict, set] | None:
    """The signature of the one who writes: (its row, the lines it stands on)."""
    flat, last = [_flat(t) for t in lines], len(lines)
    who, addr = (named(sender[0]) or ("",))[0] if sender[0] else "", sender[1]
    house = bool(sender[0]) and not who or bool(addr) and bool(ROBOT.search(addr) or SHARED.search(addr) and not who)      # an office writes: whoever signs is taken by name
    known = {w for w in _key(who) if len(w) > 1} | ({w for w in re.findall(r"[a-z]{3,}", _flat(addr.split("@")[0]))} if not house else set())
    domain = addr.split("@")[-1] if "@" in addr and not FREE.search(addr.split("@")[-1]) else ""

    def me(t):
        """(name, title) when these words are the sender's own name, in any order, and in small letters too."""
        w = re.findall(r"[^\W\d_]+", t)
        if who and re.fullmatch(r"(?:[^\W\d_]\.? ?-?){1,2} ?[^\W\d_][\w'’ -]{2,40}", t) and len(w[0]) == 1 and [a for a in _key(t) if len(a) > 1] and all(a in _key(who) for a in _key(t) if len(a) > 1) and any(a[:1] == _flat(w[0]) for a in re.findall(r"\w+", _flat(who))):
            return who, ""                      # B. Marivaudin, when the mail says who that is
        if (n := named(t)):
            return n if who and alike(who, n[0]) or not who and known & {w for w in _key(n[0]) if len(w) > 2} else None
        w = re.findall(r"[^\W\d_]+", t)
        if 1 < len(w) < 7 and len(t) < 50 and not re.search(r"[@\d|/:]", t) and known and all(_flat(x) in known or len(x) < 4 and x.lower() in SMALL or any(_flat(x) in k for k in known if len(x) > 3) for x in w):
            return named(" ".join(x[:1].upper() + x[1:] for x in t.split()))
        return None

    def split(t):
        """The name at the start of a line, and what stands behind it."""
        t = tidy(t)
        if who and "," in t and me(t.split(",")[0]):       # the sender's own name, then a comma: what follows is no first name
            return me(t.split(",")[0]), t.split(",", 1)[1].strip()
        if m := FIELD.match(t):
            return (named(m["say"]) or me(m["say"]) if m["name"] else None), ""
        if n := me(t) or named(t):
            return n, ""
        for rule in (BAR, re.compile(r"\s*,\s+")):
            a = rule.split(t, maxsplit=1)
            if len(a) == 2 and (n := me(a[0]) or named(a[0])):
                return n, a[1]
        return None, t
    close = [j for j in range(last) if CLOSE.match(flat[j]) or lines[j].strip() in ("--", "—", "__")]
    start = None
    for j in reversed(close):
        after = [n for n in range(j + 1, min(last, j + 9)) if lines[n]]
        if after and not (len(after) == 1 and len(flat[after[0]].split()) > 9 and len(BAR.split(lines[after[0]])) < 3):
            start = j + 1
            break
    if start is None or not any(split(lines[n])[0] for n in [n for n in range(start, min(last, start + 9)) if lines[n]][:4]):
        own = [j for j in range(last) if lines[j] and me(split(lines[j])[0][0] if split(lines[j])[0] else lines[j])]
        ok = next((j for j in reversed(own) if any(kind(lines[n]).keys() & {"phones", "mails", "web", "street", "post", "org", "unit", "fax"} or FIELD.match(lines[n]) for n in range(j, min(last, j + 5)))), None)
        if ok is not None:
            start = ok - 1 if ok and lines[ok - 1] and len(flat[ok - 1].split()) < 9 and kind(lines[ok - 1]).keys() & {"post", "org", "unit"} else ok
    if start is None:
        return None
    region, gap = [], 0
    for j in range(start, min(last, start + 26)):
        t = lines[j]
        if not t:
            gap += 1
            if gap > 2 and region:
                break
            continue
        k = kind(t)
        if not region and re.fullmatch(r"\W{3,}", t):      # a line of strokes above the name
            continue
        if CLOSE.match(flat[j]) and not k or re.match(r"^\W*[-_=*]{3,}|^\W*(?:de|from)\s?:", t):
            break
        prose = len(flat[j].split()) > 11 and not k or re.search(r"\b(?:confidential\w*|disclaimer|intended recipient|destinataire|vie privee|privacy)\b", flat[j])
        if prose and region or region and gap and k.get("street") and k.get("org") and LEGAL.search(flat[j]):
            break
        if not prose:
            region.append(j)
        gap = 0
        if len(region) > 13:
            break
    if not region:
        return None
    # the name: the sender's own, or the first line that is a name
    spot = next(((j, *split(lines[j])) for j in region[:4] if (n := split(lines[j])[0]) and (me(n[0]) or not who and house)), None)
    if not spot and not who:
        spot = next(((j, *split(lines[j])) for j in region[:3] if split(lines[j])[0] and not _agent(lines[j]) and _like(split(lines[j])[0][0], domain) < 2), None)
    if spot and several(tidy(lines[spot[0]])):
        return None
    if not spot:
        first = region[0]
        if not who or named(lines[first]) and not alike(who, named(lines[first])[0]) and not any(x in known for x in _key(lines[first])) and len(region) > 1 and house:
            return None
        spot = (first, (who, ""), "") if all(_flat(w) in " ".join(known) for w in re.findall(r"[^\W\d_]+", lines[first])) and len(lines[first].split()) < 3 else (None, (who, ""), "")
        others = [j for j in region if j != spot[0]]
        if not others or spot[0] is None and not any(kind(lines[j]) for j in others) or spot[0] is None and named(lines[first]):
            return None
    row, pieces = {"name": spot[1][0], "title": spot[1][1]}, []
    if spot[0] is not None and spot[0] - (region[0]) > 3:
        region = [j for j in region if j >= spot[0]]
    for j in region:
        t = tidy(lines[j]) if j != spot[0] else spot[2]
        if not t:
            continue
        if (m := FIELD.match(t)) and not m["name"]:
            key = next(x for x in ("post", "org", "unit") if m[x])
            row[key] = m["say"].strip(" .")
            continue
        if j != spot[0] and named(t) and not _agent(t) and split(lines[j])[0] and j > spot[0] if spot[0] is not None else False:
            n = split(lines[j])[0][0]
            nxt = next((lines[x] for x in region if x > j), "")
            if not me(n) and _like(n, domain) < 2 and kind(nxt).get("post") and (row.get("phones") or pieces and kind(pieces[0]).get("post")):
                region = [x for x in region if x < j]
                break                           # somebody else signs too
        if LAND.search(_flat(t)) and len(t) < 60 and j != spot[0]:      # Port-Clair, Tunisie: where the house stands, not its name
            row.setdefault("street", t)
            continue
        k = kind(t)
        got = {x: k[x] for x in ("phones", "fax", "mails", "web", "street") if x in k}
        if k.get("street"):
            _put(row, got)
            if k.get("org"):
                pieces.append(k["org"])
            continue
        rest = WEB.sub(" ", EMAIL.sub(" ", t))
        if not got.get("phones") and not got.get("fax"):
            for x in BAR.split(rest):           # Harbourlight Foundation – +1 (618) 063-0414
                a, b = phones(x)
                if a or b:
                    _put(got, {"phones": a, "fax": b})
        _put(row, got)
        if got.get("phones") or got.get("fax"):
            rest = re.sub(r"(?:\+|00)?\s?\(?\+?\d[\d\s().\-–/]{5,}\d", " ", rest)
            rest = re.sub(rf"(?<!\w)(?:{_LABEL}|[tmfpcd])(?: bureau| office| mobile| fixe)?\s*[.:：]*(?=\s*$|\s*[|•·,/–]|\s)", " ", rest, flags=re.I)
        rest = re.sub(r"(?<!\w)(?:e-?mail|courriel|mail|web|site|البريد(?: الإلكتروني)?)\s*[:：]?\s*$|[☎✉📞📱🌐✆📧]", " ", rest, flags=re.I)
        for x in BAR.split(tidy(rest)):
            x = tidy(x).strip(" ,;:|-–/")
            if len(re.sub(r"[\W\d_]", "", x)) > 2 and not SKIP.search(_flat(x)) and len(x.split()) < 15:
                pieces.append(x)
    for a, v in roles(pieces, domain).items():
        row.setdefault(a, v[:160])
    row["told"] = False
    return row, set(region)


def blocks(lines: list[str], sender=("", ""), letter=False) -> list[dict]:
    """The people and houses that sign or are named with a way to reach them. letter: a page, where no sender is known."""
    lines = joined(lines)
    flat, kinds = [_flat(t) for t in lines], [kind(t) for t in lines]
    out, used, last = [], set(), len(lines)
    mine = (named(sender[0]) or ("",))[0] if sender[0] else ""
    hint = {w for w in re.findall(r"[a-z]{3,}", _flat(sender[1].split("@")[0]))}
    is_sender = lambda n: bool(mine and alike(mine, n)) or not mine and bool(hint & {w for w in _key(n) if len(w) > 2})
    signs = {i for i in range(last) if lines[i] and any(CLOSE.match(flat[j]) for j in range(max(0, i - 3), i))}
    pair = {i: who for i, t in enumerate(lines) if kinds[i].get("phones") and (m := re.match(r"^(.{5,70}?)\s*[:：–-]\s*(?=[+(\d])", t)) and (who := named(m[1]))}      # Dr. Côme DARAVEL : 70111666
    known = hint | {w for w in _key(sender[0]) if len(w) > 1}

    def self_(t):
        """The sender's own name, also in small letters."""
        w = re.findall(r"[^\W\d_]+", t)
        if 1 < len(w) < 6 and len(t) < 50 and not re.search(r"[@\d|/:]", t) and known and all(_flat(x) in known or len(x) < 4 and x.lower() in SMALL or any(_flat(x) in k for k in known if len(x) > 3) for x in w):
            return named(" ".join(x[:1].upper() + x[1:] for x in t.split()))
        return None
    if not letter and (sender[0] or sender[1]) and (sig := signature(lines, sender)):
        if len([v for a, v in sig[0].items() if v and a not in ("told", "title")]) > 1:
            out.append(sig[0])
            mine = mine or sig[0]["name"]
            if not named(sender[0]) and ROBOT.search(sender[1] or "") or sender[0] and not named(sender[0]):
                sig[0]["office"] = 1
        used |= sig[1]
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
        who, tailed = [w for w in [named(t) or self_(t)] if w] or several(t), ""
        if not who and len(parts) == 2 and (w := named(parts[0])) and (kind(parts[1]).keys() & {"post", "unit", "org", "phones", "mails"}):
            who, tailed = [w], parts[1]
        if not who:
            continue
        row, miss, end, score = {}, 0, i, 0
        own_ = len(who) == 1 and is_sender(who[0][0])
        if tailed:
            for x in re.split(r"\s*[|•·]\s*", tailed):
                _put(row, kind(x))
        for j in range(i + 1, min(last, i + 14)):
            if not lines[j]:
                miss += .5
                if miss > 1.5:
                    break
                continue
            if (mine_ := own_ or i in signs) and not row.get("org") and j not in used and j not in pair and (named(lines[j]) or re.fullmatch(r"[A-ZÀ-Þ][\w&’'.-]{2,}", lines[j])) and not kinds[j] and not self_(lines[j]) and not (kinds[j + 1].get("post") if j + 1 < last else False) and (row or j == i + 1) and any(kinds[n].keys() & {"phones", "mails", "web", "street"} for n in range(j + 1, min(last, j + 4))):
                row["org"], miss, end = lines[j], 0, j      # Lantern Labs, below a name and a post, is no second person
                continue
            if j in used or j in pair or named(lines[j]) and not kinds[j].keys() & {"post", "unit"} or several(lines[j]) or re.match(r"^\W*-{3,}|^\W*(?:de|from)\s?:", flat[j]):
                break
            if CLOSE.match(flat[j]) and not kinds[j]:
                break                           # nobody signs above “Best regards” and goes on below it
            k = kinds[j]
            if row and miss and k.get("org") and (k.get("street") or LEGAL.search(flat[j]) and row.get("org") and not same_house(row["org"], k["org"])):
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
        if above is not None and not row.get("org") and above not in used and above == i - 1 and (own_ or i in signs) and kinds[above].keys() <= {"org", "unit"} and kinds[above]:
            row.update({x: v for x, v in kinds[above].items() if not row.get(x)})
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
    return [{k: v for k, v in r.items() if v not in ("", [], None, False) and k not in ("tailed", "office")} for r in out]


def guess(addr: str, lines=()) -> tuple | None:
    """The name behind an address that comes without one: as it is signed, or else basile.quirou@… is Basile Quirou."""
    w = [x for x in re.split(r"[._-]+|\d+", addr.split("@")[0]) if x]
    for t in lines:
        if (n := named(tidy(t))) and _key(n[0]) and not AR.search(t) and all(k in "".join(w) for k in map(lambda k: re.sub(r"[^a-z]", "", k), _key(n[0]))):
            return n
    return named(" ".join(x.capitalize() for x in w)) if len(w) in (2, 3) and all(len(x) > 2 and x.isascii() and x.isalpha() for x in w) else None


# ---------- what a mail tells about change ----------
BOUNCE = re.compile(r"mailer-daemon|postmaster|mail delivery", re.I)
LOST = re.compile(r"address not found|adresse introuvable|does not exist|doesn't exist|n.existe pas|no such user|user unknown|unknown user|mailbox (?:not found|unavailable)|utilisateur inconnu|couldn.t be found|introuvable|\b550\b|5\.1\.1|العنوان غير موجود", re.I)
MOVED = re.compile(r"(?:nouvelle? (?:adresse|mail|e-?mail|courriel|num[ée]ros?|coordonn[ée]es)|nouveau (?:num[ée]ro|mail|t[ée]l[ée]phone)|(?:adresse|num[ée]ro|mail) (?:a|ont) chang[ée]|chang(?:é|ement) (?:d.adresse|de num[ée]ro|de mail)|new (?:e-?mail(?: address)?|address|(?:phone |mobile |cell )?number|contact details)|(?:address|number|e-?mail) has changed|changed my (?:address|number|e-?mail)|(?:عنواني|رقمي|بريدي) الجديد)", re.I)
LEFT = re.compile(r"(?:je (?:ne suis plus|ne travaille plus|quitte|ai quitt[ée])|(?:a quitt[ée]|ne fait plus partie|n.est plus (?:employ|en poste|joignable))|i (?:have left|no longer work|am leaving|will be leaving)|(?:is|are) no longer (?:with|at|employed|working)|has left (?:the )?|my last day|mon dernier jour)", re.I)
_TO_POST = r"(?:au poste de |en qualit[ée] de |en tant que |comme |as |to (?:the )?(?:post|position|role) of |the |new |nouveau |nouvelle |à la t[êe]te de |le |la )*"
NAMED = re.compile(r"(?:(?:M\.|Mme|Mr|Mrs|Ms|Pr|Prof|Dr)\.? )?((?:[A-ZÀ-Þ][\w'’-]+\s+){1,4}[A-ZÀ-Þ][\w'’-]+)(?:, [^,.\n]{2,50},)?\s+(?:est|a [ée]t[ée]|vient d.[êe]tre|is|was|has been|will be|sera)\s+(?:officially |officiellement )?(?:nomm[ée]e?|[ée]lue?|d[ée]sign[ée]e?|promue?|appointed|named|elected|promoted)\s+" + _TO_POST + r"([^.;\n]{5,140})")
NAMED_AR = re.compile(r"(?:تم تعيين|عُيّن|عين|تعيين|تسمية|كُلّف|كلف)\s+((?:السيدة?|الأستاذة?|الدكتورة?)\s+(?:[\u0620-\u0652]+\s+){1,4}?)((?:ال)?(?:مدير|كاتب|رئيس|عميد|نائب|منسق)[^.\n]{0,90})")
SINCE = re.compile(r"(?:à compter du|à partir du|depuis le|as of|from|effective|starting|ابتداء من)\s+(\d{1,2}[ /.-][\wéû]+[ /.-]\d{4}|\d{4}-\d\d-\d\d)", re.I)


def told(text: str, name="", addr="") -> list[dict]:
    """What the words of a mail or a letter say about change: a new number, a new address, somebody who left, somebody who was appointed."""
    out = []
    flat = " ".join(text.split("\n")[:90])
    for line in re.split(r"\n+|(?<=[.!?])\s+(?=[A-ZÀ-Þ])", text)[:200]:
        t = tidy(line)
        if not 12 < len(t) < 400:
            continue
        if name and MOVED.search(t):
            here = t if EMAIL.search(t) or re.search(r"\d[\d .()-]{6,}\d", t) else t + " " + flat[flat.find(t) + len(t):][:90] if t in flat else t
            mails = [m.lower() for m in EMAIL.findall(here) if m.lower() != addr.lower()]
            tel = [n for m in NUMBER.finditer(EMAIL.sub(" ", here)) if (n := number(m[0].strip(" -–/."))) and len(re.sub(r"\D", "", n)) > 7]
            if mails or tel:
                out.append({"name": name, **({"mails": mails[:1]} if mails else {}), **({"phones": tel[:2]} if tel and not mails or tel and re.search(r"num[ée]ro|number|t[ée]l|رقم", t, re.I) else {}), "moved": 1})
        elif name and LEFT.search(t) and not re.search(r"\b(?:office|bureau|room|salle|bus|train|today|aujourd)\b", t, re.I) and re.search(r"\b(?:company|soci[ée]t[ée]|entreprise|institut\w*|universit\w+|facult\w+|position|poste|fonctions?|team|[ée]quipe|organi\w+|minist\w+|[ée]cole|school|work|travaille|partie|with us|d[ée]partement)\b|[A-Z]{3,}", t, re.I):
            out.append({"name": name, "left": 1})
        for m in NAMED.finditer(t):
            who, k = named(m[1]), roles([re.split(r"\s+(?:à compter|à partir|depuis le|as of|effective|starting|from \d|en remplacement|en succession|replacing|succeeding)", m[2], maxsplit=1)[0]])
            if who and k.get("post"):
                out.append({"name": who[0], **k, "named": 1, **({"since": q[1]} if (q := SINCE.search(t)) else {})})
        for m in NAMED_AR.finditer(t):
            who, k = named(m[1]), _cut(re.sub(r"^((?:ال)?(?:مدير|كاتب|رئيس|عميد|نائب|منسق))ا(?=\s|$)", r"\1", m[2]))
            if who and k.get("post"):
                out.append({"name": who[0], **k, "named": 1})
    seen, l = set(), []
    for r in out:
        k = json.dumps(r, sort_keys=True, ensure_ascii=False)
        if k not in seen:
            seen.add(k)
            l.append(r)
    return l[:12]


def dead(m: dict) -> list[str]:
    """The addresses that a mail server could not reach for good."""
    if not (BOUNCE.search(f"{m.get('addr')} {m.get('name')}") and LOST.search((m.get("text") or "")[:6000])):
        return []
    t = m["text"][:6000]
    got = re.findall(r"(?:final-recipient:\s*rfc822;|original-recipient:\s*rfc822;|(?:delivered|remis|livr[ée]|envoy[ée]|sent)[^@\n]{0,40}?(?:to|à|a)\s*:?)\s*<?([\w.+-]+@[\w-]+(?:\.[\w-]+)+)", t, re.I) or EMAIL.findall(t)[:1]
    return list(dict.fromkeys(x.lower().rstrip(".") for x in got if not BOUNCE.search(x)))[:3]


PITCH = [re.compile(p) for p in (r"call for papers|submit your (?:valuable |esteemed )?(?:manuscript|paper|article|research)|publication (?:fee|charge)|article processing|impact factor|fast (?:publication|review)|indexed in|esteemed (?:author|professor|researcher)|soumettez votre",
         r"special (?:price|offer)|discount|\d{2} ?% off|- ?\d{2} ?%|promo(?:tion)?\b|soldes|offre (?:speciale|exceptionnelle|limitee)|free (?:quote|trial|demo|consultation)|devis gratuit|limited time|profitez", r"\bseo\b|backlinks?|guest post|rank (?:first|higher|on)|web(?:site)? (?:traffic|design)|lead generation|email list|outsourc|app development",
         r"our (?:services|products|solutions|catalog)|nos (?:services|produits|solutions|offres|formations)|we (?:offer|provide|are a leading|specialize)|nous (?:proposons|offrons|vous proposons)|notre catalogue", r"unsubscribe|se desabonner|opt.?out|ne plus recevoir|no longer wish", r"you (?:have won|are selected)|vous avez gagne|lottery|inheritance|heritage|investment opportunity|loan offer|crypto|bitcoin|million (?:usd|dollars|euros)|barrister",
         r"book a (?:call|demo|meeting)|quick call|15 minutes|schedule a (?:call|demo)|are you (?:interested|available for a)|just following up|webinar|boost your|grow your business")]


def cold(m: dict) -> bool:
    """An offer from somebody the reader never wrote to: two different signs of a sales mail."""
    t = _flat(f"{m.get('subj') or ''} \n {(m.get('text') or '')[:9000]}")
    return sum(bool(p.search(t)) for p in PITCH) > 1


SOCIAL = [("linkedin", r"linkedin\.com/(?:in|pub)/[\w%.-]+"), ("orcid", r"orcid\.org/\d{4}-\d{4}-\d{4}-\d{3}[\dX]"), ("scholar", r"scholar\.google\.[\w.]+/citations\?[\w=&;-]*user=[\w-]+"), ("researchgate", r"researchgate\.net/profile/[\w%.-]+"), ("github", r"github\.com/[\w-]+(?=/?$|\?)"), ("whatsapp", r"(?:wa\.me/|api\.whatsapp\.com/send\?phone=)\+?\d+"),
          ("telegram", r"\bt\.me/\w+"), ("x", r"(?:twitter|\bx)\.com/\w+(?=/?$|\?)"), ("facebook", r"facebook\.com/(?!sharer|share|pages/?$)[\w.-]+(?=/?$|\?)|facebook\.com/profile\.php\?id=\d+"), ("instagram", r"instagram\.com/[\w.]+(?=/?$|\?)"), ("youtube", r"youtube\.com/(?:@|c/|channel/|user/)[\w-]+"), ("company", r"linkedin\.com/(?:company|school)/[\w%.-]+")]
SOCIAL = [(k, re.compile(r, re.I)) for k, r in SOCIAL]


def social(url: str) -> tuple[str, str] | None:
    """(which network, the short address) of a link to somebody's page. The way round through a mail filter is taken off."""
    from urllib.parse import unquote
    u = unquote(url)
    if m := re.search(r"[?&](?:url|q|u|target)=(https?://[^&]+)", u):
        u = unquote(m[1])
    for k, rule in SOCIAL:
        if m := rule.search(u):
            return k, m[0]
    return None


NETS = re.compile(r"(?:^|\.)(?:linkedin|facebookmail|facebook|twitter|x|instagram|researchgate|academia|academia-mail|tiktok|pinterest|discord|discordapp|quora|medium|reddit|redditmail|xing|viadeo|snapchat|meetup|classroom\.google)\.(?:com|net|org|fr|edu)$", re.I)


def label(addr: str) -> str:
    """The word that a domain is known by: press in x@mail.press.example."""
    p = addr.split("@")[-1].lower().split(".")
    return p[-3] if len(p) > 2 and p[-2] in ("co", "com", "ac", "org", "edu", "gov", "rnu", "net") else p[-2] if len(p) > 1 else p[0]


def shown(name: str) -> str:
    """The name of a sender with capitals, however it was typed: “vastel orlane”, “orlane Vastel”."""
    name = " ".join((name or "").split())
    return " ".join(w[:1].upper() + w[1:] if w[:1].islower() and w not in SMALL else w for w in name.split()) if 1 < len(name.split()) < 7 else name


def human(name: str, addr: str) -> bool:
    """Does a person write from here, and not a shop, a machine or a platform?"""
    if not addr or ROBOT.search(addr) or NETS.search(addr.split("@")[-1]):
        return False
    w = named(shown(name)) or guess(addr)
    if not w:
        return False
    keys, local, house = {k for k in _key(w[0]) if len(k) > 2}, re.sub(r"[^a-z]", "", _flat(addr.split("@")[0])), label(addr)
    if FREE.search(addr.split("@")[-1]):
        return True
    return not any(len(k) > 3 and k in house for k in keys) and (not keys or any(k[:4] in local for k in keys) or bool(AR.search(name)))


def of_mail(m: dict, own=(), trap=False) -> list[dict]:
    """The rows of one mail. m: name, addr, text, too, kind, links. trap: what a suspicious mail pretends is read too, to be shown apart."""
    if m.get("kind") == "code" or m.get("kind") == "doubt" and not trap:
        return []
    out = []
    list_ = m.get("kind") in ("subscription", "company", "alert", "bank")
    for n, s in enumerate(cuts(m.get("text") or "", (m.get("name") or "", (m.get("addr") or "").lower()))[:12]):
        name, addr = s["who"]
        if n == 0 and " " in name and not AR.search(name):
            name = shown(name)
        if addr in own:
            continue
        if (not name or "@" in name) and addr and not ROBOT.search(addr) and not SHARED.search(addr) and (n_ := guess(addr, s["lines"])):
            name = n_[0]
        got = blocks(s["lines"], (name, addr))
        who = named(name) or (("" if ROBOT.search(addr) or SHARED.search(addr) else guess(addr, s["lines"])) if not name or "@" in name else None)
        if addr and who and not ROBOT.search(addr):
            mine = next((r for r in got if "name" in r and not r.get("told") and alike(r["name"], who[0])), None)
            if mine is None:
                got.append(mine := {"name": who[0]})
            if addr not in mine.get("mails", []) and not (list_ and SHARED.search(addr)):
                mine["mails"] = [addr, *mine.get("mails", [])]
            if n == 0:
                mine["hd"] = 1                  # the name and the address stand together in the head of the mail
            if n == 0 and len(mine) > 3:
                mine["own"] = 1                 # written by this person, about this person
            if n == 0 and not list_:
                got += told("\n".join(s["lines"]), who[0], addr)
                pages = {}
                for _, u in (m.get("links") or [])[-40:]:
                    if (q := social(u)) and q[0] != "company":
                        pages.setdefault(q[0], q[1])
                if pages and len(pages) < 7:
                    mine["social"] = [f"{k}:{v}" for k, v in pages.items()]
        elif n == 0 and addr and not who and (mine := next((r for r in got if "name" in r and not r.get("told") and any(len(k) > 2 and k in re.split(r"[\W\d_]+", addr.split("@")[0]) for k in _key(r["name"]))), None)):
            mine.update(mails=list(dict.fromkeys([addr, *mine.get("mails", [])])), hd=1, own=1)      # jenny@press.example is signed Jenny Fern
        elif addr and not ROBOT.search(addr) and not list_:      # “Bureau Qualité” writes too
            k = kind(name) if name else {}
            if k.get("unit") or k.get("org"):
                got.append({"house": k.get("unit") or k["org"], "mails": [addr], **({"org": k["org"]} if k.get("unit") and k.get("org") else {})})
        for a, b in s["to"] + ([(x[0].title() if x[0] == x[0].lower() else x[0], x[1].lower()) for x in m.get("too") or []] if n == 0 else []):
            if b and b not in own and not ROBOT.search(b) and (w := named(a)) and not any(b in r.get("mails", []) for r in got):
                got.append({"name": w[0], "mails": [b], "cc": 1, "hd": 1})
        out += got
    if not trap and not human(m.get("name") or "", m.get("addr") or "") and m.get("addr") and not m.get("known"):      # the committee named in a call is nobody that the reader deals with
        out = [r for r in out if not r.get("told") or r.get("house") or r.get("phones") or r.get("mails") or r.get("named")]
    for r in out:
        for w in list(r.get("web", [])):
            if (q := social(w)) and q[0] != "company" and "name" in r:
                r["web"].remove(w)
                r["social"] = list(dict.fromkeys([*r.get("social", []), f"{q[0]}:{q[1]}"]))
        if any(x in own for x in r.get("mails", [])):
            r["mails"] = [x for x in r["mails"] if x not in own]
    return [{k: v for k, v in r.items() if v} for r in out if len([v for k, v in r.items() if v and k not in ("cc", "hd", "told", "own", "title", "moved")]) > 1]


# ---------- a file ----------
SWORN = re.compile(r"soussign[ée]\w*,?\s+(?:(?:Mr|Mme|M|Pr|Dr|Prof)\.?\s+)?([^,]{5,60}),\s*(.{5,170}?)(?:,| atteste| certifie|\.\s)", re.I)
HOUSE = re.compile(r"((?:Facult[ée]|Institut|Universit[ée]|[ÉE]cole|University|Faculty|Institute)\s[^,.;:()\n]{4,110}?)(?=[,.;:(\n]| atteste| certifie|$)")


def of_page(lines: list[str]) -> list[dict]:
    """The rows of a page: its head, its foot, who signed it."""
    lines = [re.sub(r"^(?:By|Par) (?=[A-ZÀ-Þ])", "", x) for x in lines]
    text = " ".join(tidy(x) for x in lines)
    out = blocks(lines, letter=True)
    if len([x for x in lines if x.strip()]) < 15 and len(out) == 1 and out[0].get("name") and not out[0].get("org"):      # a business card: the house stands anywhere on it
        if h := place([k["org"] for t in lines if (k := kind(t)).get("org") and not k.get("post")]):
            out[0]["org"] = h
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
        from . import people, seen, studio
        rows, got, last = sorted((seen.of(out, m["id"]) or [None])[0] or people._seen(studio.picture(out, m["id"], 1).convert("RGB")), key=lambda r: (round(r[1] / 8), r[0])), [], None
        for r in rows:
            if last and r[1] - last[3] > 1.4 * (r[3] - r[1]):
                got.append("")
            got.append(r[4])
            last = r
        write_json(kept, got)
    return got


trades_of = ("Document", "Administrative", "Invoice", "Unknown", "Picture", "Email", "Slides")


def of_file(out, m: dict, own=()) -> list[dict]:
    """The rows of one file of the library, each with its page."""
    from . import agenda, people
    from .library import paper_file, read_json
    if m.get("private") or m.get("kind") in ("Code", "Notebook", "Data", "Magic book", "Diagram", "Archive"):
        return []
    if m.get("kind") == "Slides":               # an exam plan on wide pages looks like slides; it says who is in charge of what
        if m.get("what") != "PDF" or not re.search(r"calendrier|planning|emploi du temps|examens?\b|epreuves|surveillan|timetable|schedule|روزنامه|جدول|امتحان", _flat(m.get("title") or "")):
            return []
        m = {**m, "kind": "Administrative"}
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
    from . import trades
    of = {p: trades.better(of_page(l), l) if m.get("kind") in trades_of and n < 3 else of_page(l) for n, (p, l) in enumerate(pages)}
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
    if len(pages) > 3:                          # the same letter for many: a number that one page only shows was read badly
        times: dict = {}
        for r in rows:
            for x in ("phones", "fax", "mails"):
                for v in r.get(x, []):
                    times.setdefault((tuple(sorted(_key(r["name"]))) if r.get("name") else "", x), {}).setdefault(v, set()).add(r.get("p"))
        for r in rows:
            for x in ("phones", "fax", "mails"):
                t = times.get((tuple(sorted(_key(r["name"]))) if r.get("name") else "", x), {})
                if t and max(map(len, t.values())) > 2:
                    r[x] = [v for v in r.get(x, []) if len(t.get(v, ())) > 1]
        rows = [{k: v for k, v in r.items() if v} for r in rows]
    if m.get("kind") in ("Administrative", "Document", "Email") and len(pages) < 40:
        for p, l in pages[:12]:
            rows += [{**r, "p": p} for r in told("\n".join(l))]
    if "picture" in (m.get("what") or "").lower():     # a business card is little else than a name and the ways to reach it
        many = len(re.findall(r"\w+", " ".join(first)))
        for r in rows:
            if r.get("name") and (r.get("phones") or r.get("mails")) and many < 60:
                r["card"] = 1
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
                if e.get("time") and len(x.setdefault("days", [])) < 30:
                    x["days"].append([e["from"], e["time"], e.get("end") or "", t])
    from . import terms
    head = " ".join([m.get("title") or "", Path(m.get("file") or "").stem, *first[:30]])
    term = terms.of(head, sorted(e["from"] for e in (a or {}).get("events", []))[:1], m.get("changed") or 0) if did and not a.get("letters") else None
    for x in did.values():
        rows.append({**x, **({"term": term} if term else {}), **({"org": house} if house else {}), **({"asked": 1} if a.get("letters") else {})})
    to = re.compile(r"^\W*(?:a|à|to|attn)\s+(?:(?:mme|mrs|mr|ms|m)\b\.?[\s,/]*){0,3}:?\s*(?=(?-i:[A-ZÀ-Þ]))", re.I)
    if not did and len(pages) > 3:              # the same letter for many people
        got = [(p, w[0]) for p, l in pages for t in l[:16] if (q := to.match(t)) and ":" in t[:16] and (w := named(t[q.end():]))]
        if len(got) > .5 * len(pages):
            title = next((tidy(t) for t in first[:14] if re.search(r"convocation|invitation|دعوة", t, re.I)), m.get("title") or "")
            rows += [{"name": n, "does": [title[:120]], "p": p, "asked": 1, **({"org": house} if house else {})} for p, n in got]
    return rows
