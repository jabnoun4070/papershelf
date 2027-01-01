"""Questions about people, answered from the book alone. No mind is needed, and nothing is guessed: what the book does not hold is not said.

Who is it, how to reach them, who holds which post, who held it before, whose number this is, what links two people, what changed, who waits.
A question that fits nothing here goes on to the rest of Warqa: asked() then gives None.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import contacts as C
from . import bonds, folk, terms, trades
from .contacts import AR, _flat, _key, acronym, number, same_house, tail
from .folk import BIG, DAY, _day, _near, about, job, rank, tell, ties


ASKS = [("phones", r"\b(?:tele)?phones?\b|\btel\b|\bnumeros?\b|\bnumbers?\b|\bgsm\b|\bmobile\b|\bcall\b|\bappeler\b|\bappelle\b|رقم|ارقام|هاتف|جوال|نمره|نومرو"), ("fax", r"\bfax\b|فاكس"), ("mails", r"\be ?-?mails?\b(?! (?:from|about|sur)\b)|\bmails?\b(?! (?:from|de|du|about|sur)\b)|\bcourriel\b|\bemail address\b|ايميل|بريد"), ("street", r"\badd?ress?e?s?\b(?! mail| e ?mail)|\bwhere is\b|\bou (?:est|se trouve)\b|عنوان|اين (?:يقع|توجد)"),
          ("all", r"\bcontacts?\b|\breach\b|\bjoindre\b|\bcontacter\b|\bcoordonnees\b|اتصل|الاتصال|كيف اتواصل")]
ASKS = [(k, re.compile(r)) for k, r in ASKS]
SAME = [("secretaire", "secretary", "كاتب", "كاتبه", "sg"), ("general", "generale", "generaux", "generales", "عام"), ("directeur", "director", "directrice", "head", "chef", "مدير", "مديره", "boss"), ("president", "presidente", "رييس", "رييسه", "chancellor", "rector", "recteur"), ("vice", "نايب", "نايبه"), ("doyen", "dean", "doyenne", "عميد"),
        ("responsable", "charge", "responsible", "manager", "مسوول"), ("professeur", "professor", "teacher", "enseignant", "teaches", "teach", "enseigne", "prof", "استاذ", "يدرس", "تدرس"), ("ressources", "hr", "rh", "personnel", "contrat", "contrats", "contract", "contracts", "عقد", "عقود", "الموارد"), ("humaines", "human", "البشريه"), ("bureau", "office", "مكتب"), ("qualite", "quality", "الجوده"),
        ("informatique", "computer", "اعلاميه"), ("universite", "university", "جامعه"), ("faculte", "faculty", "كليه"), ("institut", "institute", "معهد"), ("departement", "department", "قسم"), ("doctorale", "doctoral", "دكتوراليه", "دكتوراه"), ("ecole", "school", "مدرسه"), ("editeur", "editor", "publisher"), ("chair", "chairs", "chairman"), ("ingenieur", "engineer", "مهندس"), ("assistant", "assistante", "مساعد"),
        ("coiffeur", "coiffeuse", "hairdresser", "hairstylist", "barbier", "barber", "visagiste", "حلاق", "حلاقه"), ("plombier", "plumber", "سباك"), ("electricien", "electrician", "كهربايي"), ("menuisier", "carpenter", "joiner", "نجار"), ("macon", "mason", "bricklayer", "بناء"), ("mecanicien", "mechanic", "ميكانيكي"), ("peintre", "painter", "دهان"), ("chauffeur", "driver", "سايق"),
        ("dentiste", "dentist", "اسنان"), ("medecin", "doctor", "physician", "docteur", "طبيب", "طبيبه"), ("batiment", "construction", "building", "builder", "travaux", "بناءات"), ("entreprise", "company", "societe", "firm", "شركه"), ("client", "cliente", "customer", "حريف", "زبون"), ("locataire", "tenant", "متسوغ"), ("proprietaire", "owner", "landlord", "مالك"), ("gerant", "gerante", "patron", "صاحب"), ("photographe", "photographer", "مصور"), ("couturiere", "couturier", "seamstress", "tailor", "tailleur", "خياط", "خياطه"), ("boulanger", "baker", "خباز")]
SAME = {w: l[0] for l in SAME for w in l}
FILL = set("""who whom whose what which where when how is are was the a an of at in for to and or do does did can could you i me my we our us give tell show find know please have has there about with it he she they him her his their s
 qui que quoi quel quelle quels quelles est sont le la les l un une des du de d au aux en et ou a ai je tu il elle me moi mon ma mes nous notre vous peux pouvez donne dis trouve cherche svp avec sur son sa ses c ce cette s occupe
 number numbers numero numeros phone telephone tel mail email e address adresse contact contacts reach joindre contacter coordonnees call appeler fax gsm mobile person people personne works work travaille handles handle deals
 من ما ماذا هو هي في على الى عن لي هل اعطني اعطيني رقم هاتف بريد ايميل عنوان الذي التي هذا كيف""".split())


def _stem(w: str) -> str:
    w = re.sub(r"^(?:و|ب|ل)?ال(?=\w{3})", "", w) if AR.search(w) else w
    bare = w[:-1] if len(w) > 4 and w.endswith("s") else w
    return SAME.get(w) or SAME.get(bare) or bare


def _terms(t: str) -> set:
    return {_stem(w) for w in re.findall(r"[\w\u0620-\u064a+#]+", _flat(t).replace("'", " ")) if w not in C.NOISE and w not in FILL and (len(w) > 1 or w in "cr")}


ME_TOO = re.compile(r"\b(?:i|me|my|we|us|our|je|j|m|moi|mon|ma|mes|nous|nos|notre)\b|(?:ني|ي)\b")
FOLK = r"(?:people|persons?|contacts?|colleagues?|posts?|positions?|jobs?|numbers?|address(?:es)?|address book|relations?|gens|personnes?|collegues?|postes?|fonctions?|numeros?|adresses?|carnet(?: d adresses)?|الناس|الاشخاص|جهات الاتصال|معارفي|الزملاء|المناصب|الارقام|العناوين)"
WHAT = [        # the questions that are not simply “who” or “which number”, the first that fits is taken
    ("clash", r"\b(?:clash(?:es)?|overlaps?|conflits?|chevauche(?:nt|ment)?|conflicts?)\b.*\b(?:my|i|mon|mes|j|me|calendar|calendrier|schedule|agenda|planning|exams?|examens?|surveillances?)\b|\b(?:my|i|mon|mes|j|me|calendar|calendrier|schedule|agenda)\b.*\b(?:clash(?:es)?|overlaps?|conflicts?|conflits?|chevauche(?:nt|ment)?)\b|\btwo (?:things|exams|places|meetings) at (?:the same time|once)\b|\bdeux (?:choses|examens|reunions|endroits) en meme temps\b|تعارض|في نفس الوقت"),
    ("waits", r"\bwho (?:is |are |still )*(?:wait(?:s|ing)?|expects?|expecting)\b.*\b(?:me|my|answer|reply)\b|\bwh?om? (?:do|should|must|did) i (?:still |have to |need to |not )*(?:answer|reply|write back)\b|\bqui (?:attend|attendent)\b.*\b(?:moi|ma|reponse)\b|\ba qui (?:dois|doit|devrais|n ai)\b.*\b(?:repondre|repondu)\b|من ينتظر(?: ردي| جوابي)?|على من (?:يجب ان )?ارد"),
    ("owes", r"\bwho (?:has |have |did |does )?(?:not|never|n t|hasn t|didn t|still)\b.*\b(?:answer(?:ed)?|repl(?:y|ied)|wr(?:o|i)t(?:e|ten) back)\b|\bqui ne m a (?:pas|jamais|toujours pas) (?:encore )?repondu\b|\bwho owes me (?:an answer|a reply)\b|من لم يرد"),
    ("quiet", r"\b(?:who|whom)\b.*\b(?:not |n t )?(?:heard? (?:of|from)|lost touch|lost contact|out of touch)\b.*|\b(?:de )?qui\b.*\b(?:pas|plus|aucune?)\b.*\bnouvelles\b|\bperdu (?:de vue|contact)\b|من لم اسمع"),
    ("nophone", rf"\b(?:who|which|whose|people|contacts?|qui|quels?|personnes?)\b.*\b(?:no|without|missing|not have|n a pas|n ont pas|sans|manque)\b.*\b(?:phones?|numbers?|numeros?|telephones?)\b|من ليس (?:له|لديه|عنده) رقم"),
    ("fresh", r"\b(?:who|which|what|show|list|any|qui|quels?|quelles?)\b.*\bnew (?:people|contacts?|names?|faces?)\b|^new (?:people|contacts?)\b|\bnouveaux? (?:contacts?|noms?|gens)\b|\bnouvelles personnes\b|(?:اشخاص|اسماء) (?:جدد|جديده)"),
    ("net", r"\b(?:linkedin|facebook|invit\w+|network|reseau)\b.*\b(?:linkedin|facebook|invit\w+)\b|\bwho\b.*\blinkedin\b|\bqui\b.*\blinkedin\b"),
    ("count", r"\bhow many (?:people|persons|contacts|names|phone numbers|colleagues|teachers|places)\b.*|\bcombien (?:de |d )(?:personnes|contacts|gens|noms|collegues|numeros|enseignants)\b.*|كم (?:شخصا|شخص|جهه|زميل|رقم)"),
    ("news", rf"^(?:so |and |et |alors )?(?:has |have |did |is |are |est ce que |hat )?(?:what|who|whose|which|any\w*|something|somebody|someone|qui|quoi|qu est ce qui|quels?|quelles?|quelqu un|du|ما|ماذا|من|هل)\b.*(?:\b(?:chang\w*|new|news|moved?|left|leaves?|promoted|appointed|nouveau(?:x|te)?|nouvelles?|neuf|quitte\w*|parti\w*|nommee?s?|muta?te?e?s?)\b|تغير|جديد|غادر|انتقل|عين)"),
]
WHAT = [(k, re.compile(r)) for k, r in WHAT]
LINK = re.compile(r"\bhow (?:do|did) (?:i|we) (?:know|meet|met)\b|\b(?:links?|relations?|relationship|connections?|connects?|lien|rapport|in common|en commun)\b.*\b(?:with|between|and|to|have|avec|entre|et|a|is|est)\b|\b(?:d ou|comment) (?:est ce que )?(?:je|nous) connai\w+|\bwhat do (?:i|we) share\b|\bqu est ce qui (?:me |nous )?lie\b|العلاقه|علاقتي|يربط|من اين اعرف|كيف اعرف")
HEARD = re.compile(r"\b(?:when|quand|last time|derniere fois|since when|how often|how many (?:mails|e ?mails|times)|combien de (?:mails|fois))\b.*\b(?:hear\w*|heard|wr[oi]te\w*|written|mails?|mailed|answer\w*|contact\w*|ecrit|nouvelles|repondu|talk\w*|spoke\w*)\b|متى (?:كتب|راسل|اتصل|سمعت)|اخر مره")
SINCE = re.compile(r"\bsince when\b|\bdepuis quand\b|\bhow long (?:has|have|is)\b|\bdepuis combien\b|\bwhen (?:did|was|has)\b.*\b(?:become|became|appointed|named|start\w*|begin|began|chang\w*|leave|left)\b|\bquand\b.*\b(?:devenue?|nommee?|change|quitte|commence)\b|منذ متى|متى (?:عين|اصبح|غادر)")
BEFORE = re.compile(r"\b(?:before|previous(?:ly)?|former(?:ly)?|old|earlier|predecessors?|used to|ex|avant|ancien(?:ne)?s?|precedent(?:e|s|es)?|autrefois|predecesseurs?|history|historique|was|were|etait|etaient)\b|سابق|السابقه|قبل|القديم|كان")
WORKS = re.compile(r"\b(?:who|whom|qui|people|persons|colleagues|contacts|gens|personnes|collegues)\b.*\b(?:works?|working|at|in|from|is|are|know|travaill\w+|est|sont|a|au|dans|de|chez|connais)\b|من (?:يعمل|في|يدرس)|زملاء|زملايي|\bmy colleagues\b|\bmes collegues\b")
MATES = re.compile(r"\b(?:colleagues?|collegues?|works? (?:with|together with|beside)|working with|travaill\w+ avec)\b|زملا|يعمل مع")
ABOUT = re.compile(r"^(?:(?:please|warqa|and|et|و) )*(?:tell me (?:more |everything |something )?about|what (?:do|can) (?:you|we|i) (?:know|tell me|have) (?:about|on|of)|what does|what is|what s|what are|que fait|que sais tu|qu est ce que tu sais|parle moi|dis moi (?:tout|en plus)|presente moi|sum up|summari[sz]e|resume moi|c est quoi|ou travaille|where does|where do|ماذا تعرف\w*|حدثيني|اين يعمل|ما هو منصب|ما منصب)\b")
LIST = re.compile(r"^(?:please )?(?:list|name|show(?: me)?|give me|which|liste|quels?|quelles?|montre(?: moi)?|donne(?: moi)?|اعطني|من هم)\b")
FILL |= set("""join get hold should must shall need want speak talk ask dois doit faut parler demander adresser list name all every everybody everyone show know knows knew known among else other others same together colleague colleagues before previous previously former formerly old earlier predecessor used ex was were been now today currently still
 since long become became last time ever tell more everything something about liste tous toutes tout toute connais connait autre autres meme ensemble collegue collegues avant ancien ancienne anciens precedent precedente etait etaient maintenant actuel actuelle actuellement depuis quand
 parle sais tell current present montre nom noms names comment used working travaillent sont يعمل يعملون كان سابق السابق قبل الان من هم زملاء""".split())
GROUP = [("client", {"client", "patient"}), ("owner", {"proprietaire", "locataire"}), ("student", {"etudiant", "etudiante", "student", "eleve", "طالب", "طلبة", "طلاب", "طلبه"}), ("doc", {"doctorant", "doctorante", "phd", "student", "doctoral"}), ("tech", {"ingenieur", "technicien", "technician"}), ("press", {"editeur", "redacteur"}), ("health", {"medecin", "doctor"}), ("law", {"avocat", "lawyer"})]
THING = {"professeur", "responsable", "module", "exam", "examen", "cour", "course"}


# ---------- finding who and where ----------
def _named(cards: list, bare: str) -> list:
    """The people whose names stand in the question: [(words that fit, those who fit), …], the surest first, each word used once."""
    left, out = set(re.findall(r"[\w\u0620-\u064a]+", bare)) - FILL, []
    while len(out) < 3:
        best, l, used = 0, [], set()
        for c in cards:
            for n in [c["name"], *c.get("also", [])]:
                hit = _key(n) & left
                if hit and (len(hit) > 1 or max(map(len, hit)) > 2) and (len(hit) > best or hit == used):
                    if len(hit) > best:
                        best, l, used = len(hit), [], hit
                    if c not in l:
                        l.append(c)
        if best < 2 and AR.search(bare) and not out:      # كريم الصالحي is Karim Salhi
            from .agenda import same
            if far := [c for c in cards if not AR.search(c["name"]) and same(c["name"], bare)]:
                return [(2, far)]
        if not l:
            break
        out.append((best, l))
        left -= used if best > 1 else {w for c in l for n in [c["name"], *c.get("also", [])] for w in _key(n)}
    return out


def _sure(groups: list, most=1) -> list:
    """One card for each name in the question; nothing when a name could be several people."""
    return [l[0] for n, l in groups[:most] if len(l) == 1]


def _houses(d: dict, words: set, want: set) -> tuple[list, set]:
    """(the places that are meant, the words that are left when they are taken out)."""
    l = [x for x in d["places"] if x.get("short") and _flat(x["short"]) in words or len(x["name"]) > 2 and _flat(x["name"]) in words or len(t := _terms(x["name"])) > 1 and len(t & want) >= .7 * len(t) or acronym(x["name"]) in {w.upper() for w in words if len(w) > 2}]
    return l, want - {w for x in l for w in _terms(f"{x['name']} {x.get('short', '')}")} - {_flat(acronym(x["name"])) for x in l}


def _whose(d: dict, text: str, bare: str) -> dict | None:
    """Whose number, whose address is this?"""
    mail = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text)
    tel = None if mail else re.search(r"\+?\d[\d\s().-]{6,18}\d", text)
    v = mail[0].lower().rstrip(".") if mail else tel[0].strip() if tel else ""
    rest = [w for w in re.findall(r"[^\W\d_]+", _flat(text.replace(mail[0] if mail else tel[0], " ") if v else "")) if w not in FILL]
    if not v or tel and (not 7 <= len(re.sub(r"\D", "", v)) <= 15 or re.fullmatch(r"(?:19|20)\d\d\s*[-.]\s*(?:19|20)?\d\d", v)) or not re.search(r"\b(?:who|whose|whom|qui|est ce|is this|know)\b|لمن|من ", bare) and rest:
        return None
    fits = (lambda x: x.lower() == v) if mail else (lambda x: tail(x) == tail(number(v) or v) or tail(x)[-8:] == re.sub(r"\D", "", v)[-8:])
    keys = ("mails",) if mail else ("phones", "fax")
    got = [(c, x) for c in d["cards"] for k in keys for x in c.get(k, []) if fits(x["v"])]
    away = [x for x in d["aside"] if x["kind"] != "pic" and (mail and x.get("addr", "").lower() == v or tel and any(fits(p) for p in x.get("phones", [])))]
    firm = [x for x in d["places"] for k in keys for y in x.get(k, []) if fits(y["v"])]
    return {"way": "whose", "v": v, "got": got, "aside": away, "houses": firm, "cards": [c for c, _ in got][:3], "field": "whose"}


def asked(out, text: str, flat: str) -> dict | None:
    """A question about people or places. Nothing when it is no such question, or when nobody fits."""
    if len(flat) > 160 or not (Path(out) / folk.FILE).exists():
        return None
    bare = " ".join(re.sub(r"[^\w\s+#-]+", " ", flat.replace("'", " ").replace("’", " ")).split())
    d = about(out)
    if got := _whose(d, text, bare):
        return got
    term, plain = terms.asked(text)
    if term and terms.TEACH.search(_flat(text)):      # “who teaches C++ in semester 2 of 2025/26”: the time stands apart from the subject
        bare = " ".join(re.sub(r"[^\w\s+#-]+", " ", plain.replace("'", " ").replace("’", " ")).split())
    cards, words = [c for c in d["cards"] if c["ring"] != "loose"], set(re.findall(r"[\w\u0620-\u064a]+", bare))
    if re.fullmatch(r"(?:who am i|qui suis je|c est qui moi|من انا)", bare) and (own := [c for c in cards if c.get("me")]):
        return {"field": "", "cards": own[:1], "way": "name", "out": out}
    names, want = _named(cards, bare), _terms(bare)
    if not names and AR.search(bare) and (b2 := re.sub(r"\b[بول](?=[\u0620-\u064a]{4})", "", bare)) != bare:      # بمنير, ولمنير
        names = _named(cards, b2)
    me = next((c for c in cards if c.get("me")), None)
    one = _sure([g for g in names if g[0] > 1 or len(g[1]) == 1], 2)
    of = {_stem(w) for _, l in names for c in l for n in [c["name"], *c.get("also", [])] for w in _key(n)}      # the words that are names
    told = {"field": "told", "book": d, "out": out}
    if me and not names and terms.TEACH.search(bare) and re.match(r"(?:what|which|qu|quoi|que|quels?|quelles?|ماذا|ما)\b.*\b(?:do i|will i|am i|did i|have i|i teach|j|je|mes|my)\b|ماذا ادرس|(?:my|mes) (?:subjects|courses|modules|matieres|cours)", bare):
        one = [me]
    who_ = one or ([c for c in names[0][1] if c.get("plan")] if names and terms.TEACH.search(bare) else [])      # two people are called Selma, and one of them teaches
    if got := terms.question(d, bare, who_ if len(who_) < 2 else one, want, _terms, term):
        return {"field": "told", "cards": [got["who"]] if got.get("who") else [g[0] for g in got["l"]], **got}
    if got := bonds.question(out, d, bare, [me, *one] if me and one and one[0] is not me and bonds.CITE.search(bare) and re.search(r"\b(?:my|mon|ma|mes|je|i)\b", bare) else one or ([me] if me and not AR.search(bare) and ME_TOO.search(bare) and not names and (bonds.CITE.search(bare) or bonds.WITH.search(bare)) else []), _houses(d, words, want)[0], want):
        return {"field": "told", "cards": [], **got, "bond": 1, "out": out}
    kind = next((k for k, r in WHAT if r.search(bare)), "")
    if kind == "news":                          # “what changed in version 2?” is not about people
        rest = [w for w in bare.split() if w not in FILL and not re.fullmatch(FOLK, w) and not re.fullmatch(r"(?:what|who|which|has|have|any\w*|some\w*|is|are|chang\w*|new|news|moved?|left|leaves?|promoted|appointed|nouveau\w*|nouvelles?|neuf|quoi|qui|quitte\w*|parti\w*|nommee?s?|recent(?:ly)?|lately|month|week|year|this|last|among|between|recemment|mois|semaine|annee|ces|derniers?|dernieres?|temps|depuis|since|place|service|تغير\w*|جهات|الاتصال|جديد|ماذا|هل|غادر|موخرا|الشهر|هذا)", w) and _stem(w) not in of]
        kinds = [k for k, r in (("left", r"left|leaves?|quitt|parti|غادر"), ("phone", r"numbers?|numero|phone|رقم"), ("mail", r"mail|address|adresse|عنوان"), ("post", r"posts?\b|jobs?\b|poste|fonction|position|promoted|appointed|nomme|منصب")) if re.search(rf"\b(?:{r})", bare)]
        if not rest and (re.search(rf"\b{FOLK}\b", bare) or one or re.fullmatch(r"(?:so |and |et )?(?:what (?:has |have |s )?(?:changed|new)|who (?:has |have )?(?:changed|moved|left)(?: (?:post|job|place|number|address)s?)?|qu est ce qui a change|qui (?:a change|est parti|a quitte)(?: de (?:poste|numero|place))?)(?: (?:lately|recently|recemment|this month|this week|ce mois|cette semaine))?", bare)):
            return {**told, "way": "news", "cards": one[:1], "kinds": kinds + ["dead"] * ("mail" in kinds)}
        kind = ""
    if kind and not (kind in ("clash",) and not d["days"] and not ME_TOO.search(bare)):
        if kind == "count" and (l := _houses(d, words, want)[0]):
            return {**told, "way": "house", "houses": l[:2], "cards": []}
        return {**told, "way": kind, "cards": []}
    if LINK.search(bare) and (len(one) == 2 or len(one) == 1 and me and one[0] is not me):
        return {**told, "way": "link", "cards": one if len(one) == 2 else [me, one[0]]}
    if LINK.search(bare) and len(one) == 1:     # without the reader's own card: all that is known of that person
        return {"field": "", "cards": one, "way": "name", "out": out}
    if one and len(one) == 1 and HEARD.search(bare):
        return {**told, "way": "heard", "cards": one}
    field = next((k for k, rule in ASKS if rule.search(bare)), "")
    who = bool(re.match(r"^(?:(?:and|et|please|tell me|dis moi|do you know|sais tu|و) )*(?:who|whom|qui|c est qui|من(?! (?:فضلك|اجل))|شكون|اشكون)\b", bare)) or bool((m := re.fullmatch(r"(?:my|our|mon|ma|notre) (.{3,30})", bare)) and (trades.CRAFT.search(m[1]) or re.search(r"dentist|doctor|medecin|landlord|proprietaire|client", m[1])))
    if re.search(r"\b(?:write|ecris|redige|send|envoie|draft|translate|traduis|remind|rappelle)\b|\b(?:last|latest|new|unread|dernier|derniers|nouveaux?|show|open|montre|ouvre|lis|sum up|summari[sz]e|resume)\b.*\bmails?\b|\b(?:wrote|cites?|cited|invented|won|painted)\b|اكتب|ارسل|ترجم", bare):
        return None
    past, tells, lists = bool(BEFORE.search(bare)), bool(ABOUT.search(bare)), bool(LIST.search(bare))
    if len(one) == 1 and (SINCE.search(bare) or past and not who and (field or tells or re.search(r"\b(?:posts?|jobs?|postes?|fonctions?|do|did|work\w*|fais\w*|travaill\w*|history|historique|numbers?)\b|يعمل|منصب", bare))):
        return {**told, "way": "past", "cards": one, "field": field or "told"}
    if MATES.search(bare) and not field and (one or me and ME_TOO.search(bare)):
        c = one[0] if one else me
        if l := [x for x in d["places"] if c["id"] in x.get("who", []) and not BIG.search(_flat(x["name"]))] or [x for x in d["places"] if c["id"] in x.get("who", [])]:
            return {**told, "way": "house", "houses": l[:1], "cards": [], "with": c}
    if not (field or who or tells or lists or past or WORKS.search(bare)):
        return None
    best, named_ = names[0] if names else (0, [])
    if named_ and best == 1:                    # one word of a name, and all else means nothing more
        rest = want - {_stem(w) for c in named_ for n in [c["name"], *c.get("also", [])] for w in _key(n)}
        if rest:
            named_ = [c for c in named_ if rest & _terms(" ".join(f"{q['post']} {q['unit']} {q['org']}" for q in c.get("posts", [])))]
        if tells and not who and not field and (rest or len(named_) > 1):
            named_ = []
    if named_ and len(named_) < 9 and (field or who or tells):
        return {"field": field, "cards": named_[:5], "way": "name", "out": out}
    if best < 2 and not field and (who or tells) and (l := [x for x in d["aside"] if len(_key(x["name"]) & words) > 1]):
        return {**told, "way": "aside", "aside": l[:2], "cards": []}
    if not want:
        return None
    places, left = _houses(d, words, want)
    if places and not left:
        if field:
            return {"field": field, "places": places[:3], "way": "place"}
        return {**told, "way": "house", "houses": places[:2], "cards": []} if who or tells or lists or WORKS.search(bare) else None
    if not left or tells and not who and not field:
        return None
    if field:                                   # the number of the quality office
        near = [x for x in d["places"] if left <= _terms(x["name"]) and (x.get(field) or field == "all" and (x.get("phones") or x.get("mails")))]
        if near:
            return {"field": field, "places": near[:2], "way": "place"}
    if not field and not who and rank(" ".join(left))[0] == "other":      # “show me the thesis” asks for a file
        return None
    inside = {i for x in places for i in [*x.get("who", []), *(x.get("was", []) if past else [])]}
    if left and (g := next((g for g, r in GROUP if left <= r), "")) and (l := [c for c in cards if (not places or c["id"] in inside) and any(q["g"] == g for q in _now(c.get("posts")))]):
        return {"field": field, "cards": l[:12], "does": {}, "way": "post", "out": out, "many": len(l)}      # all students, all teachers
    got, gone = [], []
    for c in cards:
        if places and c["id"] not in inside:
            continue
        for q in c.get("posts", []):
            t = _terms(f"{q['post']} {q['unit']} {q['org'] if not places else ''}")
            if left <= t and not q.get("ask") and (q["post"] or q["unit"]):
                extra = len(_terms(q["post"]) - left) + (3 if "vice" in _terms(q["post"]) and "vice" not in left else 0) + (1.5 if places and q["unit"] and q.get("g") == "lead" and not left & _terms(q["unit"]) else 0)      # the director of a department is not the one of the house
                if q.get("old"):
                    gone.append((extra, c, q, ""))
                    continue
                got.append((extra, c, q, ""))
                break
        else:
            does = [x for x in c.get("does", []) if left - THING <= _terms(x["t"])] if left - THING else []
            if does and not (re.search(r"\b(?:else|autres?)\b", bare) and c.get("me")):
                got.append((5, c, None, does))
    gone = [g for g in gone if g[0] <= min(x[0] for x in gone) + 1]
    if past and gone:                           # who was the director before
        return {**told, "way": "chair", "gone": sorted(gone, key=lambda g: -g[2]["last"])[:6], "got": sorted(got, key=lambda g: g[0])[:2], "cards": [g[1] for g in gone][:4]}
    if not got:
        x = next((x for x in d["places"] if field and left <= _terms(x["name"])), None)
        if gone and not x:
            return {**told, "way": "chair", "gone": sorted(gone, key=lambda g: -g[2]["last"])[:6], "got": [], "cards": [g[1] for g in gone][:4]}
        return {"field": field, "places": [x], "way": "place"} if x else None
    low = min(g[0] for g in got)
    if low == 0 and any(g[0] == 0 and g[2] and g[2].get("one") for g in got):
        got = [g for g in got if g[0] < 1]
    got = [g for g in got if g[0] <= (low + 1 if low < 5 else 5)][:12]
    return {"field": field, "cards": [g[1] for g in got], "does": {g[1]["id"]: g[3] for g in got if g[3]}, "posts": {g[1]["id"]: g[2] for g in got if g[2]}, "way": "post", "out": out}


# ---------- saying it ----------
def _now(l) -> list:
    return [x for x in l or [] if not x.get("old") and not x.get("ask")]


def line(c: dict, T, field="", does=(), post=None) -> str:
    """One person, or one place, in a sentence: only what holds now."""
    q = ([post] if post else []) + [x for x in _now(c.get("posts")) if x is not post][:1 if post else 2]
    said = "; ".join(job(x) for x in q)
    say = lambda k, n: [f"{n}: " + ", ".join(x["v"] for x in _now(c.get(k))[:4])] if _now(c.get(k)) else []
    ways = {"phones": say("phones", T("phone", "téléphone", "الهاتف")), "fax": say("fax", "fax" if T(1, 1, 0) else "الفاكس"), "mails": say("mails", T("e-mail", "e-mail", "البريد")), "street": say("street", T("address", "adresse", "العنوان"))}
    if field in ways and ways[field]:
        ways = {field: ways[field]}
    elif field in ways:
        gone = next((x for x in c.get(field, []) if x.get("old")), None)
        ways = {**ways, field: [T({"phones": "no phone number was found", "fax": "no fax was found", "mails": "no e-mail was found", "street": "no address was found"}[field], {"phones": "aucun numéro trouvé", "fax": "aucun fax trouvé", "mails": "aucun e-mail trouvé", "street": "aucune adresse trouvée"}[field], "لم أجد ذلك")
                               + (T(f" that still holds; the old one was {gone['v']}", f" qui soit encore valable ; l’ancien était {gone['v']}", f"، والقديم كان {gone['v']}") if gone else "")]}
    parts = [said, *[x for l in ways.values() for x in l]]
    if l := does or (not field and c.get("does")) or ():
        late = max((t[:2] for x in l for t in x.get("terms", [])), default=None)
        l = [x for x in l if not late or any(t[:2] == late for t in x.get("terms", []))]
        parts.insert(1, (terms.label(*late, T) + ", " if late else "") + T("in charge of ", "responsable de ", "مسؤول عن ") + ", ".join(x["t"] for x in l[:4]))
    if field in ("phones", "mails", "all", "") and any(x.get("ask") for x in c.get("mails", [])):
        parts.append(T("another address writes under this name; it is not confirmed", "une autre adresse écrit sous ce nom ; elle n’est pas confirmée", "عنوان آخر يكتب بهذا الاسم ولم يؤكد بعد"))
    return c["name"] + ": " + ". ".join(p for p in parts if p)


def _said(x: dict, T) -> str:
    """Until when an old value was seen."""
    return T(f"until {_day(x.get('last') or x['old'], T, False)}", f"jusqu’en {_day(x.get('last') or x['old'], T, False)}", f"حتى {_day(x.get('last') or x['old'], T, False)}")


def changes(news: list, T, most=10) -> list[str]:
    """What changed, one sentence for each person and day."""
    got: dict = {}
    for x in news:
        if x["k"] != "ask":
            got.setdefault((x["who"], x["at"] // (3 * DAY)), []).append(x)
    out = []
    for l in list(got.values())[:most]:
        parts = []
        for x in l:
            was = T(f" (before: {x['old']})", f" (avant : {x['old']})", f" (سابقا: {x['old']})") if x.get("old") else ""
            parts.append({"post": lambda: T(f"now {x['new']}{was}", f"maintenant {x['new']}{was}", f"الآن {x['new']}{was}"), "phone": lambda: T(f"new number {x['new']}{was}", f"nouveau numéro {x['new']}{was}", f"رقم جديد {x['new']}{was}"),
                          "mail": lambda: T(f"new address {x['new']}{was}", f"nouvelle adresse {x['new']}{was}", f"عنوان جديد {x['new']}{was}"), "dead": lambda: T(f"{x['old']} does not work any more", f"{x['old']} ne marche plus", f"{x['old']} لم يعد يعمل"), "left": lambda: T(f"left: {x['old']}", f"a quitté : {x['old']}", f"غادر: {x['old']}")}[x["k"]]())
        out.append(f"{l[0]['name']}: {'; '.join(parts)}. {_day(l[0]['at'], T)}.")
    return out


def brief(out, T) -> list[str]:
    """The whole book in a few sentences."""
    d = about(out)
    near = [c for c in d["cards"] if c["ring"] == "in" and not c.get("me")]
    if not near:
        return []
    homes, tel, mail, at = sum(bool(x.get("who")) for x in d["places"]), sum(bool(_now(c.get("phones"))) for c in near), sum(bool(_now(c.get("mails"))) for c in near), d["at"]
    n_ = lambda n, one, many: f"{n} {one if n == 1 else many}"
    l = [T(f"I know {n_(len(near), 'person', 'people')} in {n_(homes, 'place', 'places')}. For {tel} I have a phone number, for {mail} an e-mail address.", f"Je connais {n_(len(near), 'personne', 'personnes')} dans {n_(homes, 'lieu', 'lieux')}. Pour {tel} j’ai un numéro de téléphone, pour {mail} une adresse e-mail.", f"عدد الأشخاص: {len(near)}، والأماكن: {homes}. لدي رقم هاتف لـ {tel} منهم، وبريد لـ {mail}.")]
    late = [x for x in d["news"] if x["at"] > at - 31 * DAY]
    how = {k: len({x["who"] for x in late if x["k"] == k}) for k in ("post", "phone", "mail", "left", "dead", "ask")}
    say = {"post": ("a new post", "un nouveau poste", "منصب جديد"), "phone": ("a new number", "un nouveau numéro", "رقم جديد"), "mail": ("a new address", "une nouvelle adresse", "عنوان جديد"), "left": ("left their place", "ont quitté leur place", "غادر"), "dead": ("cannot be reached at the old address", "injoignables à l’ancienne adresse", "عنوان لم يعد يعمل")}
    if parts := [f"{T(*v)} ({how[k]})" for k, v in say.items() if how[k]]:
        l.append(T("In the last month: ", "Ce dernier mois : ", "في الشهر الأخير: ") + ", ".join(parts) + ".")
    if how["ask"]:
        l.append(T(f"{how['ask']} known {'name writes' if how['ask'] == 1 else 'names write'} from an address that I never saw.", f"{n_(how['ask'], 'nom connu écrit', 'noms connus écrivent')} depuis une adresse que je n’ai jamais vue.", f"أسماء معروفة تكتب من عنوان لم أره من قبل: {how['ask']}."))
    if n := sum("me" in c.get("wait", {}) for c in near):
        l.append(T(f"{n_(n, 'person waits', 'people wait')} for your answer.", f"{n_(n, 'personne attend', 'personnes attendent')} ta réponse.", f"ينتظرون ردك: {n}."))
    if d["days"]:
        l.append(T("You are asked to be at two places at the same time on ", "Tu es attendu à deux endroits en même temps le ", "مطلوب منك أن تكون في مكانين في الوقت نفسه يوم ") + ", ".join(dict.fromkeys(_date(x["day"], T) for x in d["days"])) + ".")
    return l


def _date(day: str, T) -> str:
    import time
    return _day(time.mktime(time.strptime(day + " 12", "%Y-%m-%d %H")), T)


def between(out, a: dict, b: dict, T) -> list[str]:
    """What links two people: every reason, the nearest first; when there is none, the one who knows both."""
    from .people import ROLE
    d, lang, l = about(out), T(0, 1, 2), []
    by = {c["id"]: c for c in d["cards"]}
    mine, x = a.get("me"), b
    n, m = (sum(x["beat"][k]) for k in ("in", "out")) if mine and x.get("beat") else (0, 0)
    if n or m:
        l.append(T(f"You write to each other: in the last year {n} from {x['name']}, {m} from you.", f"Vous vous écrivez : cette année {n} de {x['name']}, {m} de toi.", f"بينكما رسائل: في السنة الأخيرة {n} من {x['name']} و{m} منك."))
    first = ties(out, a["id"])["through"]
    you = T("You", "Toi", "أنت") if mine else a["name"]
    for t in first:
        if b["id"] not in t["who"]:
            continue
        k, name = t["kind"], t["name"]
        if k == "work":
            r = t.get("roles", {})
            l.append(f"“{name}”: " + ", ".join(f"{n} ({ROLE[r[i]][lang]})" for n, i in ((you, a["id"]), (b["name"], b["id"])) if i in r) + ".")
        else:
            l.append({"place": T(f"You both {'were' if t.get('old') else 'are'} at {name}." if mine else f"Both {'were' if t.get('old') else 'are'} at {name}.", f"{'Vous êtes tous deux' if mine else 'Tous deux sont'} liés à {name}.", f"كلاكما في {name}." if mine else f"كلاهما في {name}."),
                      "module": T(f"Both teach {name}." if not mine else f"You both teach {name}.", f"{'Vous enseignez' if mine else 'Ils enseignent'} tous deux {name}.", f"كلاهما يدرّس {name}."),
                      **{x: T(f"{'You wrote' if mine else 'They wrote'} “{name}” together.", f"{'Vous avez écrit' if mine else 'Ils ont écrit'} ensemble « {name} ».", f"كتبا معا «{name}».") for x in ("paper",)},
              "cites": T(f"“{name}” cites {b['name']}.", f"« {name} » cite {b['name']}.", f"«{name}» يستشهد بـ{b['name']}."), "cited": T(f"{a['name']} is cited in “{name}”.", f"{a['name']} est cité dans « {name} ».", f"{a['name']} مذكور في مراجع «{name}»."),
              "cv": T(f"Both stand in a list of publications: “{name}”.", f"Tous deux sont dans une liste de publications : « {name} ».", f"كلاهما في قائمة منشورات: «{name}»."),
              "mail": T(f"Both stand in the mail “{name}”.", f"Tous deux sont dans le mail « {name} ».", f"كلاهما في الرسالة «{name}»."), "file": T(f"Both are named in “{name}”.", f"Tous deux sont nommés dans « {name} ».", f"كلاهما مذكور في «{name}»."),
                      "next": T(f"{b['name']} followed as {name}.", f"{b['name']} a pris la suite : {name}.", f"{b['name']} خلفه في: {name}."), "prev": T(f"{b['name']} was {name} before.", f"{b['name']} était {name} avant.", f"{b['name']} كان قبل ذلك: {name}.")}[k])
    if l:
        return l[:6]
    far = ties(out, b["id"])["through"]
    for t in sorted(first, key=lambda t: len(t["who"])):
        for u in sorted(far, key=lambda t: len(t["who"])):
            if both := [i for i in t["who"] if i in u["who"] and i not in (a["id"], b["id"])]:
                z = by[both[0]]["name"]
                return [T(f"Nothing links them directly. {z} is linked to both: through “{t['name']}” with {a['name']}, through “{u['name']}” with {b['name']}.", f"Rien ne les relie directement. {z} est lié aux deux : par « {t['name']} » avec {a['name']}, par « {u['name']} » avec {b['name']}.", f"لا رابط مباشرا. {z} مرتبط بالاثنين: «{t['name']}» و«{u['name']}».")]
    return [T(f"Nothing that I read links {a['name']} and {b['name']}.", f"Rien de ce que j’ai lu ne relie {a['name']} et {b['name']}.", f"لم أقرأ شيئا يربط {a['name']} و{b['name']}.")]


def _house(d: dict, x: dict, T, me=None) -> list[str]:
    """One place in words: how to reach it, who holds the posts, and how many others."""
    by = {c["id"]: c for c in d["cards"]}
    l = [f"{x['name']}{' (' + x['short'] + ')' if x.get('short') else ''}: " + T(f"I know {len(x.get('who', []))} {'person' if len(x.get('who', [])) == 1 else 'people'} there.", f"j’y connais {len(x.get('who', []))} personne{'s' if len(x.get('who', [])) > 1 else ''}.", f"أعرف هناك {len(x.get('who', []))} من الأشخاص.")]
    if x.get("phones"):
        l[0] += " " + T("Phone: ", "Téléphone : ", "الهاتف: ") + ", ".join(y["v"] for y in x["phones"][:3]) + "."
    seats, rest = [], []
    for i in x.get("who", []):
        c = by[i]
        if me and i == me["id"]:
            continue
        q = next((q for q in _now(c.get("posts")) if (q["post"] or q["unit"]) and (not q["org"] or same_house(q["org"], x["name"]) or q["org"] == x.get("short"))), None)
        (seats if q else rest).append((q["o"] if q else 99, c["name"], ", ".join(v for v in (q["post"], q["unit"]) if v) if q else ""))
    seats.sort(key=lambda s: s[0])
    l += [f"{n}: {p}" for _, n, p in seats[:12]]
    if len(seats) > 12:
        l.append(T(f"and {len(seats) - 12} more with a post.", f"et {len(seats) - 12} autres avec un poste.", f"و{len(seats) - 12} آخرون لهم منصب."))
    if rest:
        l.append((T("Without a known post: ", "Sans poste connu : ", "دون منصب معروف: ") if seats else "") + ", ".join(n for _, n, _ in rest[:12]) + (T(f" and {len(rest) - 12} more", f" et {len(rest) - 12} autres", f" و{len(rest) - 12} آخرون") if len(rest) > 12 else "") + ".")
    if x.get("was"):
        l.append(T("Before: ", "Avant : ", "سابقا: ") + ", ".join(by[i]["name"] for i in x["was"][:6]) + ".")
    return l


ASIDE = {"trap": ("It looks like a cheat: do not call and do not answer.", "Cela ressemble à une arnaque : n’appelle pas et ne réponds pas.", "يبدو احتيالا: لا تتصل ولا ترد."), "cold": ("An offer that you never asked for.", "Une offre que tu n’as jamais demandée.", "عرض لم تطلبه."), "pic": ("I read this name in a picture that has nothing to do with your people.", "J’ai lu ce nom sur une image sans rapport avec tes contacts.", "قرأت هذا الاسم في صورة لا علاقة لها بمعارفك.")}


def _words(q: dict, T) -> tuple[list[str], list, str]:
    """(the sentences, the people to show below, the page to open) for all that is not simply one entry."""
    way, d = q["way"], q.get("book")
    if way == "whose":
        l = []
        for c, x in q["got"][:3]:
            tail_ = T(" It is an old one.", " C’est un ancien.", " وهو قديم.") if x.get("old") else T(" It is not confirmed that it is really this person.", " Il n’est pas confirmé que ce soit bien cette personne.", " ولم يؤكد أنه هو فعلا.") if x.get("ask") else ""
            l.append(T(f"{q['v']} belongs to {c['name']}", f"{q['v']} est à {c['name']}", f"{q['v']} لـ {c['name']}") + (f", {job(_now(c.get('posts'))[0])}" if _now(c.get("posts")) else "") + "." + tail_)
        l += [T(f"{q['v']} belongs to {x['name']}.", f"{q['v']} est à {x['name']}.", f"{q['v']} لـ {x['name']}.") for x in q["houses"][:2] if not q["got"]]
        l += [T(f"{q['v']} stands in a mail of “{x['name']}”: “{x['t']}”.", f"{q['v']} figure dans un mail de « {x['name']} » : « {x['t']} ».", f"{q['v']} في رسالة من «{x['name']}»: «{x['t']}».") + " " + T(*ASIDE[x["kind"]]) for x in q["aside"][:2]]
        return l or [T(f"I never saw {q['v']}, neither in your mails nor in your files.", f"Je n’ai jamais vu {q['v']}, ni dans tes mails ni dans tes fichiers.", f"لم أر {q['v']} لا في رسائلك ولا في ملفاتك.")], q["cards"], ""
    near = [c for c in d["cards"] if c["ring"] == "in" and not c.get("me")]
    none = lambda e, f, a: ([T(e, f, a)], [], "")
    if way == "news":
        c = q["cards"][0] if q["cards"] else None
        l = changes([x for x in d["news"] if (not c or x["who"] == c["id"]) and (not q["kinds"] or x["k"] in q["kinds"])], T)
        if c:
            return l or [T(f"Nothing new about {c['name']} in the last months.", f"Rien de nouveau pour {c['name']} ces derniers mois.", f"لا جديد عن {c['name']} في الأشهر الأخيرة.")], [c], ""
        return (l, [], "people") if l else none("Nobody changed a post, a number or an address in the last months.", "Personne n’a changé de poste, de numéro ou d’adresse ces derniers mois.", "لم يغير أحد منصبا أو رقما أو عنوانا في الأشهر الأخيرة.")
    if way == "clash":
        l = [f"{_date(x['day'], T)}: " + T(" and ", " et ", " و").join(f"“{y['t']}” ({y['from']}{'–' + y['to'] if y['to'] else ''})" for y in x["two"]) + "." + (T(f" The same for {len(x['also'])} of your colleagues.", f" Pareil pour {len(x['also'])} de tes collègues.", f" والأمر نفسه لـ {len(x['also'])} من زملائك.") if x.get("also") else "") for x in d["days"]]
        return (l, [], "people") if l else none("No. I found no two things at the same time.", "Non. Je n’ai pas trouvé deux choses en même temps.", "لا. لم أجد موعدين في الوقت نفسه.")
    if way in ("waits", "owes"):
        k = "me" if way == "waits" else "them"
        l = [c for c in near if k in c.get("wait", {})]
        return ([f"{c['name']}: “{c['wait'][k]['t']}”." for c in l[:10]], l[:6], "") if l else none(*(("Nobody waits for an answer of yours, as far as I see.", "Personne n’attend de réponse de toi, à ce que je vois.", "لا أحد ينتظر ردك على ما أرى.") if k == "me" else ("Everybody answered you, as far as I see.", "Tout le monde t’a répondu, à ce que je vois.", "الجميع ردوا عليك على ما أرى.")))
    if way == "quiet":
        l = sorted((c for c in near if c.get("heard") and c["heard"] < d["at"] - 60 * DAY and c.get("n", 0) > 1), key=lambda c: c["heard"])[-10:]
        return ([f"{c['name']}: {_day(c['heard'], T)}." for c in l], l[:6], "") if l else none("You heard from everybody in the last two months.", "Tu as eu des nouvelles de tous ces deux derniers mois.", "وصلك خبر من الجميع في الشهرين الأخيرين.")
    if way == "nophone":
        l = sorted((c for c in near if not _now(c.get("phones")) and (_now(c.get("mails")) or c.get("n", 0) > 1)), key=lambda c: -c.get("n", 0))
        return ([T(f"I have no phone number of {len(l)} people. Those you meet most: ", f"Je n’ai pas le numéro de {len(l)} personnes. Celles qui reviennent le plus : ", f"لا رقم هاتف عندي لـ {len(l)}. أكثرهم ظهورا: ") + ", ".join(c["name"] for c in l[:12]) + "."], [], "people/all") if l else none("I have a phone number of everybody who writes to you.", "J’ai le numéro de tous ceux qui t’écrivent.", "عندي رقم كل من يكتب لك.")
    if way == "net":
        l = [x for x in d["aside"] if x["kind"] == "net"]
        return ([T(f"{len(l)} people wrote or invited you through a network. The last ones: ", f"{len(l)} personnes t’ont écrit ou invité par un réseau. Les dernières : ", f"راسلك أو دعاك عبر الشبكات {len(l)}. آخرهم: "), *[x["name"] + (f": {x['post']}" if x.get("post") else "") for x in l[:10]]], [], "people/apart") if l else none("Nobody invited you through a network.", "Personne ne t’a invité par un réseau.", "لم يدعك أحد عبر الشبكات.")
    if way == "fresh":
        l = sorted((c for c in near if c.get("first", 0) > d["at"] - 45 * DAY and c.get("mails")), key=lambda c: -c["first"])
        return ([f"{c['name']}{': ' + job(_now(c.get('posts'))[0]) if _now(c.get('posts')) else ''}. {_day(c['first'], T)}." for c in l[:10]], l[:6], "people/time") if l else none("Nobody new wrote in the last weeks.", "Personne de nouveau n’a écrit ces dernières semaines.", "لم يكتب أحد جديد في الأسابيع الأخيرة.")
    if way == "count":
        return brief(q["out"], T) or [T("I know nobody yet.", "Je ne connais encore personne.", "لا أعرف أحدا بعد.")], [], "people/all"
    if way == "link":
        a, b = q["cards"]
        return between(q["out"], a, b, T), [b] if a.get("me") else [a, b], f"people/map?id={b['id'] if a.get('me') else a['id']}"
    if way == "heard":
        c = q["cards"][0]
        n, m = (sum(c["beat"][k]) for k in ("in", "out")) if c.get("beat") else (0, 0)
        l = [T(f"The last mail from {c['name']} came on {_day(c['heard'], T)}.", f"Le dernier mail de {c['name']} est arrivé le {_day(c['heard'], T)}.", f"وصلت آخر رسالة من {c['name']} في {_day(c['heard'], T)}.") if c.get("heard") else T(f"No mail from {c['name']} is known to me.", f"Je ne connais aucun mail de {c['name']}.", f"لا أعرف رسالة من {c['name']}.")]
        if n or m:
            l.append(T(f"In the last year: {n} from them, {m} from you.", f"Cette année : {n} de sa part, {m} de la tienne.", f"في السنة الأخيرة: {n} منه و{m} منك."))
        return l, [c], ""
    if way == "past":
        c, l = q["cards"][0], []
        keys = {"phones": ("phones",), "mails": ("mails",), "fax": ("fax",), "street": ("street",)}.get(q["field"], ("posts",))
        for k in keys:
            for x in c.get(k, []):
                if x.get("ask"):
                    continue
                v = job(x) if k == "posts" else x["v"]
                if x.get("old"):
                    l.append(f"{v}, {_said(x, T)}.")
                else:
                    since = T(f"since {x['since']}", f"depuis le {x['since']}", f"منذ {x['since']}") if x.get("since") else T(f"seen since {_day(x['first'], T, False)}", f"vu depuis {_day(x['first'], T, False)}", f"منذ {_day(x['first'], T, False)} على الأقل") if x.get("first") else ""
                    l.append(T("Now: ", "Maintenant : ", "الآن: ") + ", ".join(p for p in (v, since) if p) + ".")
        if not any(x.get("old") for k in keys for x in c.get(k, [])):
            l.append(T("I never saw another one before.", "Je n’en ai jamais vu d’autre avant.", "لم أر غيره من قبل."))
        return [f"{c['name']}. {l[0]}", *l[1:]], [c], ""
    if way == "chair":
        l = [f"{c['name']}: {job(x)}, {_said(x, T)}." for _, c, x, _ in q["gone"]]
        return l + [T("Now: ", "Maintenant : ", "الآن: ") + f"{c['name']}, {job(x)}." for _, c, x, _ in q["got"] if x], q["cards"], ""
    if way == "aside":
        return [f"{x['name']}{', ' + x['post'] if x.get('post') else ''}. " + T(*ASIDE[x["kind"]]) + (f" “{x['t']}”, {x['addr']}." if x.get("addr") else "") for x in q["aside"]], [], "people/apart"
    return [y for x in q["houses"] for y in _house(d, x, T, q.get("with"))], [], f"people/map?id=at{q['houses'][0]['i']}"


def answer(q: dict, T):
    """What Warqa says: the person and the way to reach them, then where it was read."""
    if q.get("bond"):
        yield from bonds.answer(q, T)
        return
    if q["way"] == "teach":
        yield {"say": "\n".join(terms.answer(q, T)), "folk": [{"id": c["id"], "name": c["name"], "phones": [x["v"] for x in _now(c.get("phones"))[:3]], "mails": [x["v"] for x in _now(c.get("mails"))[:3]]} for c in list({c["id"]: c for c in q["cards"]}.values())[:8]], "page": f"people/{q['who']['id']}" if q.get("who") else "people/places"}
        at = [a for r in q["who"]["plan"]["rows"] for a in r["at"]] if q.get("who") else [a for g in q["l"] for a in g[2]]
        if docs := {a[2]: a[3] for a in at if a[2][:1] == "f"}:
            t = {s["id"]: s["t"] for c in q["cards"] for s in c.get("src", [])}
            yield {"from": [{"id": i[1:], "title": t.get(i, "…"), "page": p, "text": ""} for i, p in list(docs.items())[:6]]}
        return
    show, go, src = q.get("cards", [])[:12], "", []
    if q["way"] == "place":
        l = [line({"name": x.get("short") and f"{x['name']} ({x['short']})" or x["name"], **{k: x[k] for k in ("phones", "fax", "mails", "street") if k in x}}, T, q["field"] if q["field"] != "all" else "") for x in q["places"]]
        src = [s for x in q["places"] for s in x.get("src", [])[:2]]
    elif q["way"] in ("name", "post"):
        if len(q["cards"]) == 1 and not q["field"] and q.get("out"):      # who is it: in sentences
            c = q["cards"][0]
            l = tell(q["out"], c, T)
            for k, e in (("phones", T("Phone: ", "Téléphone : ", "الهاتف: ")), ("mails", T("E-mail: ", "E-mail : ", "البريد: "))):
                if _now(c.get(k)):
                    l.append(e + ", ".join(x["v"] for x in _now(c[k])[:3]) + ".")
        else:
            l = [line(c, T, q["field"] if q["field"] != "all" else "", q.get("does", {}).get(c["id"], ()), q.get("posts", {}).get(c["id"])) for c in q["cards"]]
        src = [s for c in q["cards"] for s in c.get("src", [])[:1 if len(q["cards"]) > 2 else 2]] if len(q["cards"]) < 5 else []
        if q.get("many", 0) > len(q["cards"]):
            l.append(T(f"and {q['many'] - len(q['cards'])} more.", f"et {q['many'] - len(q['cards'])} autres.", f"و{q['many'] - len(q['cards'])} آخرون."))
    else:
        l, show, go = _words(q, T)
        src = [s for c in show[:1] for s in c.get("src", [])[:1]] if q["way"] in ("past", "chair", "heard", "whose") else []
    yield {"say": "\n".join(l), "folk": [{"id": c["id"], "name": c["name"], "phones": [x["v"] for x in _now(c.get("phones"))[:3]], "mails": [x["v"] for x in _now(c.get("mails"))[:3]]} for c in show], **({"page": go} if go else {})}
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
