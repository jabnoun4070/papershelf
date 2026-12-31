"""What any file is and what it tells, also when nobody foresaw its form.

Nothing here knows one maker or one layout. Three questions are put to the lines of a page, in this order:
1. What can be told for sure, whatever the page is? Numbers, addresses, dates, amounts, hours, and every “label: value”.
2. What stands largest, and to whom do the numbers belong? The name nearest above them, in the same column.
3. Which of the everyday sorts has the most evidence? When no sort has enough, the page says so: the reader names it once, and the next ones that look like it get the same name.
A wrong answer never hides what was read: the first question does not depend on the third.
"""
from __future__ import annotations

import json
import math
import re
import statistics
import threading
import time
from collections import Counter
from pathlib import Path

from . import contacts as C, vault
from .spirit import _flat

READ = 3
SURE = .5                                        # below this it is a guess, and is called one
LOCK = threading.RLock()
LETTER = re.compile(r"[^\W\d_]")
# id: (its name, what nearly proves it, what only points to it). Written as _flat() leaves the words: no accents, ه for ة, ا for أ, ي for ى.
SORTS = {
    "contact": ("Contact", r"ajouter aux (?:contacts|favoris)|partager cette fiche|add to (?:contacts|favou?rites)|share contact|contact photo|affiche du contact|contacts? d.?urgence|block (?:caller|contact)|حفظ جهه الاتصال|اضافه الي جهات الاتصال", r"\b(?:telephone|appel|caller|mobile|portable|telecom|spam|block|favoris|recents?)\b|جهه الاتصال|العنوان"),
    "place": ("Shop or place", r"\b(?:open|ouvert|closed|ferme|closes?|opens?)\b.{0,6}(?:[·:]|\d{1,2} ?(?:am|pm|h)|24)|\b\d+ (?:google )?(?:reviews?|avis)\b|[★☆]{3}|(?:directions|itineraire)|plus de lieux|more places|مفتوح|مغلق", r"\b(?:website|menu|takeaway|delivery|livraison|dine-in|sur place|per person|reviews?|avis|horaires|maps?)\b|ساعات العمل|التوصيل"),
    "ad": ("Advertisement", r"\ba (?:louer|vendre)\b|\b(?:for (?:rent|sale)|sponsored|sponsorise|reservation immediate|offre (?:en serie )?limitee|limited offer|arrivage|soldes?|promo\w*|livraison gratuite|free delivery)\b|لل(?:كراء|بيع|حجز|طلب|ايجار)|تخفيض|عرض خاص|توصلك", r"\b(?:disponible|prix|price|offre|offer|reservation|reserver|whatsapp|contactez|commande[rz]?|new collection|nouvelle collection)\b|للاستفسار|اتصل|الثمن|السعر|راسل"),
    "post": ("Post on a network", r"write a comment|ecrire un commentaire|add a comment|\b(?:like comment share|j.aime commenter)\b|\bsee more\b|\bvoir plus\b|\ball activity\b|[·•] ?(?:1st|2nd|3rd|1er|2e|3e)\b|^\W*\+? ?(?:connect|se connecter)$|\bis (?:at|with|in|feeling)\b.{3,}|send message|envoyer un message prive|اكتب تعليق", r"\b(?:followers|sponsored|reels|stories|comments?|shares?|follow|like|\d+ ?(?:m|h|d|w|j|sem|mins?)\b ?[·•])|متابع|مشاركه|اعجبني"),
    "profile": ("Profile page", r"\b[\d.,]+[km]? (?:followers|abonnes|following|suivis|posts|publications)\b|\bfollowed by\b", r"^(?:followers|following|posts|abonnes|suivis|publications|follow|suivre|message)$|متابعون"),
    "chat": ("Conversation", r"\b(?:the )?(?:audio|video|voice) call ended|ask meta ai|appel (?:manque|vocal)|missed (?:voice|video) call|\btyping\b|est en train d.ecrire|you: |vous : ", r"\b(?:messenger|whatsapp|chats?|discussions?|online|en ligne|create story|message)\b|متصل الان"),
    "mail": ("Mail", r"^(?:reply|forward|repondre|transferer|repondre a tous|reply all)$|^(?:to me|a moi)\b|\b(?:translate to english|traduire en francais)\b|^(?:objet|subject|from|to|de|cc) ?: .{3,}", r"\b(?:cordialement|sincerely|best regards|bien a vous|bonjour|dear|madame|monsieur|inbox|sent|unsubscribe)\b|تحيه|السلام عليكم"),
    "mails": ("List of mails", r"\bsearch in mail\b|rechercher dans les (?:messages|mails)|\b(?:hide|show) filters\b", r"^(?:to|a) ?: |^(?:inbox|sent|compose|nouveau message|boite de reception|drafts?|brouillons?)$"),
    "bill": ("Bill or receipt", r"\b(?:facture|invoice|receipt|recu de|quittance|ticket de caisse|net a payer|montant (?:ttc|total|du)|total (?:ttc|due|a payer)|amount due|sous.?total|sub ?total)\b|فاتور[هة]|فواتير|المبلغ (?:الجملي|المطلوب|المدفوع)|وصل خلاص|مستحقات", r"\b(?:total|tva|vat|tax|qty|qte|quantite|prix|montant|cash|especes|carte|merci de votre visite|abonne|echeance|consommation)\b|المبلغ|الدوريه|الاشتراك"),
    "ticket": ("Ticket or booking", r"\b(?:boarding pass|carte d.embarquement|booking ref\w*|flight|vol n|e-?ticket|billet|numero de reservation|check-?in|check-?out|departure|baggage)\b|تذكره|رحله", r"\b(?:arrival|depart|arrivee|terminal|passenger|passager|train|bus|gare|gate|seat|siege|airport|aeroport|reservation|confirmed|nights?|nuits?|room|chambre|cinema|concert)\b|حجز|المطار"),
    "certificate": ("Certificate or diploma", r"\b(?:attestation|certificate|certificat|diplom[ea]|diplome national|awarded to|attribuee? a|certifies? that|decerne|has successfully)\b|الشهاده|شهاده|دبلوم|يشهد", r"\b(?:participation|formation|formateur|training|completed|mention|jury|participated|directeur|edition)\b|مناقشه|الوطنيه|بملاحظه"),
    "notice": ("Official notice", r"^\W*(?:communique|avis (?:au public|important)|public notice|note de service|announcement|annonce officielle|circulaire)\b|^\W*(?:بلاغ|اعلان|اعلام|منشور)\W*$|(?:تعلم|يعلم) (?:وزار|ال)", r"\b(?:ministere|republique|municipalite|commune|direction|appel a|concours|candidatures?)\b|وزاره|الجمهوريه|بلديه|الاداره|المترشح|ابتداء|بدايه من"),
    "call": ("Convocation", r"\bconvocations?\b|\bconvoque|avez ete (?:designe|convoque|nomme)|\bsummons\b|استدعاء", r"\b(?:session|examens?|surveillances?|reunion|horaire|convoquee?s?|mr|mme|salle)\b|الحضور|جلسه"),
    "contract": ("Contract", r"\b(?:contrat (?:de|d.|a|n)|entre les soussignes|lease agreement|this agreement is)\b|^\W*(?:contrat|contract)\W*$|^\W*عقد\b|بين الممضيين|الممضيين اسفله|الطرف (?:الاول|الثاني)", r"\b(?:soussigne\w*|parties|clause|article \d+)\b|الفصل|المتعاقد|الامضاء"),
    "deed": ("Property deed", r"\b(?:titre foncier|certificat de propriete|title deed|conservation fonciere)\b|شهاده ملكيه|الرسم العقاري|الملكيه العقاريه", r"\b(?:parcelle|lot|immatriculation|superficie|hectares?)\b|املاك الدوله|عقار|المساحه|مستخرج"),
    "decision": ("Decision", r"^\W*(?:decision|arrete)\b|\b(?:arrete ce qui suit|decide ce qui suit|article premier)\b|^\W*(?:مقرر|قرار)\b|قرر ?ما ?(?:ياتي|يلي)|^\W*مقـ*ر+\W*$", r"\b(?:vu (?:la|le|l.)|sur proposition)\b|بعد الاطلاع|وعلي القانون|وعلي الامر|وزير"),
    "minutes": ("Minutes of a meeting", r"\bproces.verbal\b|\bminutes of (?:the|a)\b|^\W*محضر (?:جلسه|اجتماع)", r"\b(?:ordre du jour|agenda|presents?|absents?|seance|reunion)\b|جدول الاعمال|الحاضر"),
    "list": ("List of people", r"\bliste (?:des|nominative|alphabetique|d.)|\bfeuille d(?:e|.) ?(?:presence|notes|emargement)\b|\b(?:class list|attendance sheet)\b|^\W*قايمه\b|\bident\b.{0,30}\bnom\b", r"\b(?:prenoms?|cin|ident|emargement|signature|inscription|etudiants?|nom)\b|^n[°\"'.]?$|الاسم|اللقب|الامضاء"),
    "health": ("Health record", r"\b(?:carnet de (?:sante|vaccination)|vaccin\w*|dossier medical|ordonnance|prescription|allergies|analyses? (?:medicales?|de sang)|hemoglobine?|glyc[ae]mi[ea]|blood (?:test|type)|groupe sanguin|patient(?:e)?)\b|وصفه طبيه|تلقيح|تحاليل", r"\b(?:poids|taille|medecin|docteur|dr|age|weight|height|clinique|hopital|laboratoire|comprime|mg|dose|sante)\b|طبيب|مستشفي|صيدليه"),
    "login": ("Sign-in page", r"^(?:login|log ?in|sign ?in|connexion|se connecter|s.identifier.*|creer un (?:compte|nouveau)|create (?:an )?account)$|(?:pas de compte|forgot(?:ten)? password|mot de passe oublie)", r"\b(?:password|mot de passe|email|identifiant|username|mode invite|guest|captcha)\b"),
    "timetable": ("Timetable", r"\b(?:emploi du temps|time ?table|calendrier|planning|horaire des)\b|جدول الاوقات|رزنامه", r"\b(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|monday|tuesday|wednesday|thursday|friday|saturday|\d{1,2}h\d{0,2})\b|الاثنين|الثلاثاء|الاربعاء|الخميس|الجمعه"),
    "menu": ("Menu", r"\b(?:entrees?|plats?|desserts?|boissons|starters|main courses?|drinks|nos pizzas|petit.?dejeuner|breakfast|a la carte)\b.*|قائمه الطعام|مشروبات", r"\b(?:pizza|salade|sandwich|burger|cafe|jus|fromage|poulet|thon|supplement|soupe|coffee|tea|juice|cheese|chicken)\b|سلطه|دجاج"),
    "recipe": ("Recipe", r"\b(?:ingredients?|preparation ?:|cuisson|preheat|prechauffer|serves \d|pour \d+ personnes)\b|المقادير|طريقه التحضير", r"\b(?:tbsp|tsp|cuilleres?|farine|sucre|oeufs?|beurre|flour|sugar|butter|eggs?|four|oven|melanger|stir)\b|دقيق|سكر"),
    "form": ("Form to fill in", r"\b(?:formulaire|application form|fiche (?:de renseignements|d.inscription)|please (?:fill|complete)|a remplir|cochez|tick)\b|استماره|مطبوعه|بطاقه ارشادات", r"_{4,}|\.{8,}|□|☐|\b(?:nom et prenom|signature|date et lieu|cachet)\b|الامضاء"),
    "product": ("Product with its price", r"\b\d+(?:[.,]\d+)? ?[x*×] ?\d+(?:[.,]\d+)?(?: ?[x*×] ?\d+)? ?(?:cm|mm|m)\b|\b(?:prix|price|السعر|الثمن) ?: ?\d|^\W*\d+(?:[.,]\d+)? ?(?:dt|tnd|€|eur|\$)\W*$", r"\b(?:promo|offer|offre|dim(?:ension)?s?|taille|size|couleur|colou?r|ref|code|new|gm|pm|xl|disponible|stock)\b"),
    "exercise": ("Exercise or exam", r"\b(?:exercices?|exercises?|devoir (?:de|surveille|maison)|epreuve|examen|exam|midterm|quiz|homework(?: \d+)?|worksheet|problem \d|question \d)\b|(?:ال)?تمرين|(?:ال)?فرض|امتحان|السؤال", r"\b(?:duree|bareme|points?|niveau|enseignant|note|classe|justifie[rz]?|calcule[rz]?|complete[rz]?|solve|prove|answer|marks)\b|احسب|بين ان|عملا موفقا|اكمل"),
    "invitation": ("Invitation", r"\b(?:request the pleasure|(?:you are|cordially) invited|invit(?:ation|e[esz]?)\b.{0,40}\b(?:to|a|au|cordialement)\b|faire.part|rsvp|wedding|mariage|vernissage|birthday party|anniversaire de)\b|يشرفنا|دعوه|حفل زفاف", r"\b(?:ceremony|ceremonie|reception|party|guest|together with|families|familles|soiree|at \d\d?[:h]|programme?)\b|بحضوركم|العايله"),
    "cv": ("CV", r"\bcurriculum vitae\b|^\W*(?:my |mon )?cv\b|السيره الذاتيه|^\W*(?:(?:work |professional |teaching )?experiences?|experiences? professionnelles?|education|formations?(?: academique)?|parcours(?: \w+)?|competences(?: \w+)?|(?:technical )?skills|langues|languages|cursus \w+|(?:selected )?publications|centres? d.interets?|hobbies|diplomes|الخبرات?|المهارات|اللغات|التكوين)\W*$", r"\b(?:stage|internship|licence|master|baccalaureat|bachelor|python|java|anglais|francais|english|french|permis|linkedin|github|since|depuis)\b"),
    "letter": ("Letter", r"^\W*(?:objet|subject|re|الموضوع) ?: ?.{3,}|\b(?:lettre (?:de (?:motivation|recommandation|demission)|d.(?:intention|admission|engagement))|(?:cover|recommendation|motivation) letter|letter of|to whom it may concern|a l.attention d\w+|veuillez agreer|je vous prie d.agreer|salutations distinguees|yours (?:sincerely|faithfully))\b|تفضلوا بقبول", r"\b(?:madame|monsieur|dear|sir|cordialement|sincerely|je soussigne\w*|candidature|application|poste|signature)\b|سيدي|تحيه"),
    "report": ("Report or thesis", r"\b(?:rapport (?:d.evaluation|de (?:stage|these|soutenance|projet)|preliminaire|annuel)|projet de fin d.etudes?|memoire (?:de|presente|mastere?)|these de (?:doctorat|3)|(?:master|phd|doctoral) thesis|dissertation|evaluation report|annual report)\b|مذكره|اطروحه|تقرير", r"\b(?:jury|encadre\w*|rapporteur\w*|examinateur\w*|supervis\w+|soutenue?|universite|faculte|annee universitaire|abstract|resume|introduction|conclusion)\b|اشراف"),
    "error": ("Error message", r"\b(?:error|erreur|exception|failed|echec|not found|introuvable|has stopped|a cesse de|traceback|denied|refuse)\b|خطا", r"\b(?:retry|reessayer|ok|cancel|annuler|close|details|code)\b"),
}
LEAD = {"bill": re.compile(r"\b(?:facture|invoice|receipt|recu|quittance|ticket|bon de|devis|releve)\b|فاتور|فواتير|وصل|مستحقات")}      # what such a page is called on itself
OFFICIAL = ("call", "timetable", "certificate", "contract", "deed", "decision", "minutes", "list")      # papers whose first lines are the letterhead of an office
OFFICE = re.compile(r"^\W*(?:(?:the )?(?:tunisian )?republi\w+|ministere|ministry|universite|university|institut|institute|faculte|faculty|direction|commune|gouvernorat|الجمهوريه|وزاره|جامعه|كليه|المعهد|بلديه|ولايه|اداره|الاداره)\b")
WHOM = re.compile(r"(?:السيده?|الطالبه?|الانسه|الاستاذه?|الدكتوره?|\b(?:mr|mme|mlle|monsieur|madame|mademoiselle|mrs|ms)\b\.?)\s*:?\s*((?:[^\W\d_]{2,}\s+){1,3}[^\W\d_]{2,})", re.I)
GIVEN = re.compile(r"تسند|اسند|يشهد|نشهد|الطالب|\b(?:attribue|decerne|awarded|certif\w+|atteste|soussigne|delivre|presented to)")      # the line that says to whom
CHIEF = re.compile(r"^(?:وزير|رييس|مدير|عميد|والي|كاتب|مهندس|(?:ministre|president|directeur|doyen|minister|director|dean)\b)")
BLANKS = {"timetable": ("Emploi du temps", "جدول الأوقات", "Timetable"), "list": ("Liste", "قائمة", "List"), "decision": ("Décision", "مقرر", "Decision"), "call": ("Convocation", "استدعاء", "Convocation"), "certificate": ("Attestation", "شهادة", "Certificate"), "contract": ("Contrat", "عقد", "Contract"), "deed": ("Titre de propriété", "شهادة ملكية", "Property deed"), "minutes": ("Procès-verbal", "محضر", "Minutes")}
FORM = re.compile(r"^[A-Z]{2,5}[ -]?(?:FOR|FRM|DOC|ENR|PR)[ -]?\d+$|^V ?\d+$")      # the number of a form
CODE = re.compile(r"\b(?:gst|vat|tva|rib|iban|matricule|rc|mf|siret|ref\w*|ticket|code|date|datum|kaufdatum|serien\w*|serial|index|compteur|id|reg|receipt|invoice|facture|cin|n°)\b[^:]{0,14}[:.n°]")
NEAR = re.compile(r"\s*[·•⋅]\s*(?:1st|2nd|3rd\+?|1er|2e|3e\+?|you|vous)\s*$", re.I)
AGE = re.compile(r"^\d{1,3} ?(?:mins?|m|hr?s?|h|days?|d|j|w|sem|mo|mois|yr?s?|ans?|y|س|ي|د)\b")
WHEN = re.compile(r"(?<!\d)\d{1,2}([-./])\d{1,2}\1(?:19|20)\d\d(?!\d)|(?<!\d)(?:19|20)\d\d([-./])\d{1,2}\2\d{1,2}(?!\d)")
HELLO = re.compile(r"^\W*(?:bonjour|bonsoir|salut|hello|dear|cher|chere|hi|good (?:morning|evening)|مساء|صباح|السلام|تحيه|envoye|sent|sujet|subject|objet)\b")
SHOP = ("place", "ad", "profile", "sign", "contact", "invitation")   # numbers on such a page belong to the name that stands above them
_RULE = {k: (re.compile(a), re.compile(b)) for k, (_, a, b) in SORTS.items()}
NAMES = {**{k: v[0] for k, v in SORTS.items()}, "sign": "Sign or poster", "logo": "Logo", "figure": "Figure", "photo": "Photo", "text": "Page of text"}
# words of buttons and menus: they never are the name of a thing
PART = re.compile(r"^(?:(?:\w+ )?(?:layers?|encoders?|decoders?|inputs?|outputs?|steps?|blocks?|diagram\w*|figure|fig|comparison|model|modele|loss|accuracy|epochs?|scores?(?: \w+)?|softmax|attention|embeddings?|entree|sortie|couche|etape|legend|axis))(?: [\dnt]+)?$")      # a word of a drawing, not of a logo
UI = re.compile(r"^(?:x|q|ok|open|save|share|call|directions|website|menu|more|all|photos?|reels|message|messages|send|send message|follow|following|followers|posts?|like|comment|reply|forward|reply all|compose|inbox|sent|search.*|login|sign ?in|connexion|home|back|next|cancel|edit|delete|done|chats?|stories|notifications?|view.*|see more|hide filters|date|to|from|attachment|places|open in maps|more places|menu highlights|create story|chat with us|active now|now|new"
                r"|modifier|enregistrer|partager|appel|appeler|video|envoyer.*|repondre.*|transferer|suivre|suivi|abonnes?|publications?|rechercher.*|accueil|retour|suivant|annuler|fermer|voir (?:plus|tout)|notes?|favoris|recents?|contacts?|clavier|messagerie|messenger|facebook|instagram|whatsapp|truecaller|gmail|linkedin|autres|write a comment.*|ajouter.*|add to.*|photo et .*|map data.*|terms|ask meta.*|bienvenue.*|welcome.*|e.?mail|tel(?:ephone)?|adresse|address|promo|sponsored.*"
                r"|تعديل|حفظ.*|مشاركه|رد|بحث.*|الرييسيه|المزيد|متابعه|اتصال|رساله)$")
CLOCK = re.compile(r"(?<!\d)([01]?\d|2[0-3])[:h]([0-5]\d)(?!\d)")
HOURS = re.compile(r"\b(?:open|ouvert|closes?|opens?|ferme)\b.*(?:\d|24)|\b(?:de|from|من)\b.{0,8}\d{1,2}[:h]\d{0,2}.{1,8}\b(?:a|to|au|الي)\b.{0,6}\d{1,2}|\d{1,2}(?:[:h]\d\d)? ?(?:am|pm|h)? ?[-–] ?\d{1,2}(?:[:h]\d\d)? ?(?:am|pm|h)\b|open 24 hours|24h?/24|7j?/7")
LABELS = re.compile(r"^(?:nom(?: (?:et|&) prenom)?|prenom|name|nom prenom|date(?: de naissance| of birth)?|age|poids|taille|weight|height|size|montant|total|prix|price|amount|adresse|address|telephone|tel|mobile|gsm|phone|e-?mail|reference|ref|numero|number|client|objet|subject|flight|vol|departure|depart|arrival|arrivee|duration|duree|seat|gate|room|booking ref|ticket|quantity|qte|matiere|classe|salle|groupe"
                    r"|الاسم|اللقب|العنوان|الهاتف|التاريخ|المبلغ.*|رقم.*|البريد الالكتروني|الموضوع|السعر|الثمن|الدوريه|الرتبه)$")
PAIR = re.compile(r"^\s*([^\d\W][^:：]{1,34}?)(?<!\d)\s*[:：]\s*(\S.{0,110})$")
WEB = re.compile(r"(?<![@\w.])(?:https?://\S+|(?:www\.)[\w-]+(?:\.[\w-]+)+(?:/\S*)?|[\w-]+\.(?:com|tn|fr|org|net|io|me|app|goo\.gl)(?:/\S*)?)(?![\w@])", re.I)
DAY = re.compile(r"(?<![\d/.-])(\d{1,2})(?:er|st|nd|rd|th)? ?([a-z\u0621-\u064a]{3,10})\b")
COST = re.compile(r"\b(?:tnd|dt|eur|usd|dinars?)\b ?\d|\d ?(?:tnd|dt|eur|usd|€|\$|د\.ت|دينار)|\bper person\b|\bpar personne\b")
ROAD = re.compile(r"\b(?:rue|avenue|av|ave|bd|blvd|boulevard|route|rte|impasse|place|cite|residence|immeuble|imm|km ?\d+|zone industrielle|street|road|lane|square)\b[ .].{3,}|(?<![\u0620-\u064a])(?:شارع|نهج|طريق|حي|عماره|اقامه)(?![\u0620-\u064a]).{3,}")
PLUS = re.compile(r"\b[23456789CFGHJMPQRVWX]{4}\+[23456789CFGHJMPQRVWX]{2,3}\b")
OFFICE = re.compile(r"\b(?:ministere|ministry|universite|university|institut|faculte|ecole|societe|company)\b|وزاره|جامعه|كليه|معهد|شركه")


def _high(r) -> float:
    return max(1.0, r[3] - r[1])


def _big(r) -> float:
    """How large the letters are: the box of a line is often drawn too high, so its width has a word in it too."""
    return (_high(r) * 2 * max(1.0, r[2] - r[0]) / max(3, len(r[4]))) ** .5


def _letters(t: str) -> int:
    return len(LETTER.findall(t))


def clear(rows: list, size) -> tuple[list, bool]:
    """The lines without the bar that a phone draws at the top, and whether there was one."""
    w, h = size
    rows = sorted(([*map(float, r[:4]), " ".join(str(r[4]).split())] for r in rows if str(r[4]).strip()), key=lambda r: (r[1], r[0]))
    top = [r for r in rows if r[1] < .045 * h]
    phone = h > 1.5 * w and any(CLOCK.search(r[4]) and len(r[4]) < 12 for r in top)
    if phone:
        rows = [r for r in rows if not (r[3] < .05 * h and _letters(r[4]) < 6)]
    out = []
    for r in rows:                               # an address that is cut at the edge: x@y.u- / sousse.tn
        a = next((x for x in out[-3:] if "@" in x[4] and x[4].endswith("-") and abs(x[0] - r[0]) < 2 * _high(r) and 0 <= r[1] - x[3] + .4 * _high(r) < 1.5 * _high(r) and re.fullmatch(r"[\w-]+(?:\.[\w-]+)+", r[4])), None)
        if a:
            a[4] += r[4]
        else:
            out.append(r)
    return out, phone


def _plain(r) -> bool:
    """Can this line be the name of something?"""
    t = r[4]
    f = _flat(t).strip(" .:·•…*-|<>+()\"'")
    n = _letters(t)
    if FORM.match(t.strip()):
        return False
    if any(C.AR.search(w) and re.search(r"[A-Za-z]", w) for w in t.split()):      # two alphabets in one word: badly read
        return False
    if len(re.findall(r"[^\W\d_]+", t)) > 2.6 / 3 * n / 1.5 and max(map(len, re.findall(r"[^\W\d_]+", t)), default=0) < 4 or COST.search(f) or PLUS.search(t) or ROAD.search(f) and re.search(r"\d|,", f) or re.match(r"^(?:to|a|de|from|من|الي) ?: ", f):
        return False
    return n >= 3 and n > .55 * len(t.replace(" ", "")) and not UI.match(f) and not LABELS.match(f) and not C.EMAIL.search(t) and not WEB.search(t) and not t.rstrip().endswith(":") and len(f.split()) <= 9 and not HOURS.search(f) and not re.match(r"^[★☆\d.,() ]+", t)


def head(rows: list, near=None, wide=False) -> tuple[str, list]:
    """The name that stands largest. near: a line that it must belong to, such as a number: the same column, and rather above it."""
    l = [r for r in rows if _plain(r)]
    if near:
        h = _high(near)
        col = [r for r in l if not wide or -7 * h < r[0] - near[0] < 9 * h]
        up = [r for r in col if r[3] <= near[1] + .5 * h]
        l = up or col
    if not l:
        return "", []
    big = max(_big(r) for r in l)
    best = [r for r in l if _big(r) > (.94 if near and wide else .86) * big]
    one = max(best, key=lambda r: r[1]) if near and near[1] > best[0][3] and len({_flat(r[4]) for r in best}) > 1 and wide else best[0]
    run = [one]                                  # a name in several lines, but not the first lines of a text
    text = len(l) > 6 and _big(one) < 1.2 * statistics.median(_big(r) for r in l)
    for r in [] if text else sorted((r for r in l if r[1] > one[1] + .3 * _high(one)), key=lambda r: r[1]):
        a = run[-1]
        if r[1] - a[3] < .75 * _high(a) and .74 < _big(r) / _big(a) < 1.35 and min(a[2], r[2]) - max(a[0], r[0]) > .3 * min(a[2] - a[0], r[2] - r[0]) and len(run) < (2 if len(l) > 8 else 4) and sum(len(x[4]) for x in run) < 90:
            run.append(r)
        elif r[1] > a[3] + 1.2 * _high(a):
            break
    return " ".join(r[4] for r in run).strip(" ·•|-–:"), run


def pairs(rows: list) -> list[list[str]]:
    """Every “label: value”, on one line, on two lines, or side by side."""
    out, used = [], set()
    for n, r in enumerate(rows):
        t, f = r[4], _flat(r[4]).strip(" .:·•*-")
        if n in used:
            continue
        m = PAIR.match(t)
        if m and len(m[1].split()) <= 5 and not re.search(r"https?$|\d$", m[1]) and not CLOCK.fullmatch(t.strip()):
            out.append([m[1].strip(" -•*"), m[2].strip()])
            continue
        if not (LABELS.match(f) or t.rstrip().endswith((":", "：")) and _letters(t) > 1 and len(f.split()) <= 5):
            continue
        h = _high(r)
        right = [(x[0] - r[2] if x[0] > r[0] else r[0] - x[2], k) for k, x in enumerate(rows) if k != n and k not in used and abs((x[1] + x[3]) - (r[1] + r[3])) < h and (x[0] >= r[2] - 2 or x[2] <= r[0] + 2 and C.AR.search(t))]
        below = [(x[1] - r[3], k) for k, x in enumerate(rows) if k != n and k not in used and 0 <= x[1] - r[3] + .3 * h < 1.8 * h and (abs(x[0] - r[0]) < 2 * h or abs(x[2] - r[2]) < 2 * h or abs(x[0] + x[2] - r[0] - r[2]) < 2 * h)]
        a, b = min(right, default=(1e9, None)), min(below, default=(1e9, None))
        got = a[1] if a[0] < 22 * h and (a[0] < 6 * h or b[1] is None) else b[1]
        if got is not None:
            v = rows[got][4]
            if not re.search(r"\d", t) and not LABELS.match(_flat(v).strip(" .:")) and not UI.match(_flat(v)) and not v.rstrip().endswith(":"):
                used.add(got)
                out.append([t.strip(" .:：-•*"), v])
    seen: dict = {}
    for a, b in out:
        seen.setdefault((_flat(a), _flat(b)), [a[:40], b[:110]])
    return list(seen.values())[:18]


def _town(f: str) -> bool:
    """Does a line end with a town, after a comma?"""
    global _TOWNS
    if _TOWNS is None:
        from . import facts as F
        _TOWNS = {_flat(k) for k in F.places()}
    l = [x.strip() for x in re.split(r"[,،]", f)]
    return len(l) > 1 and re.sub(r"\s*\d{4,5}$", "", l[-1]) in _TOWNS


_TOWNS = None


def _turned(t: str) -> str:
    """A number in the middle of Arabic is often drawn with its groups the wrong way round: 008 637 98 is 98 637 008."""
    t = re.sub(r"(?<!\d)(\d{3})[ .](\d{3})[ .](\d{2})(?![ .]?\d)", r"\3 \2 \1", t)
    return re.sub(r"(?<!\d)(0\d\d)(\d{3})([2-9]\d)(?!\d)", r"\3 \2 \1", t)


def facts(rows: list) -> dict:
    """What is sure whatever the page is, each with the line where it stands."""
    from . import facts as F
    arabic = sum(bool(C.AR.search(r[4])) for r in rows) > 2
    got = {"phones": [], "mails": [], "web": [], "street": [], "hours": [], "days": [], "money": []}
    where: dict = {}

    def put(k, v, r):
        if v and v not in got[k] and len(got[k]) < 12:
            got[k].append(v)
            where[k, v] = r
    for r in rows:
        t, f = r[4], _flat(r[4])
        x = WHEN.sub(" ", _turned(t) if arabic else t)      # 14.02.2026 is a day, not a number to call
        tel, _ = C.phones(re.sub(r"(?<=[^\W\d_])(?=\d{8})", " ", x))
        tel += [v for y in re.findall(r"(?<![\d.,/+-])(?<!\d )[2-9]\d ?\d{3} \d{3}(?![ .,/-]?\d| ?(?:dt|tnd|km|kwh|€|eur|\$))", x, re.I) for v in C.phones(y)[0] if v not in tel and not any(re.sub(r"\D", "", v) in re.sub(r"\D", "", w) for w in tel)]
        if C.AR.search(t):
            tel += [v for x in re.findall(r"(?<![\d+])[2-9]\d{7}(?!\d)", t) for v in C.phones(x)[0]]
        if not CODE.search(f) or re.search(r"\b(?:tel|phone|gsm|mobile|whatsapp|call)\b|هاتف", f):
            for v in tel:
                put("phones", v, r)
        for v in C.EMAIL.findall(t):
            put("mails", v.lower(), r)
        for v in WEB.findall(C.EMAIL.sub(" ", t)):
            if len(v) > 5:
                put("web", v.rstrip(".,;)"), r)
        if HOURS.search(f) and len(f) < 90:
            put("hours", t, r)
        bare = re.sub(r"^\W*(?:(?:adresse|address|العنوان)\b\s*[:：]?|[^\W\d_]{2,12}\s*[:：])\s*", "", t, flags=re.I).strip(" ,.-")
        if (C.STREET.search(f) or PLUS.search(t) or ROAD.search(f) or _town(f)) and not HOURS.search(f) and len(f.split()) < 16 and _letters(t) > 3 and not C.EMAIL.search(t) and not re.search(r"\.{2,}\s*$|…\s*$", t):
            put("street", bare, r)
        low = f if len(f) == len(t) else t.lower()
        for m in F.DATE.finditer(low):
            put("days", F.day(m), r)
        for m in F.MONEY.finditer(t):
            if not re.match(r"\s*[-–]+\s*\d", t[m.end():]):      # “10-20 a head” is no amount
                put("money", " ".join(m[0].split()), r)
    if len(got["street"]) == 1 and (r := where["street", got["street"][0]]) and not re.search(r"\d{4}$", got["street"][0]):      # an address in two lines
        x = next((x for x in rows if 0 < x[1] - r[1] < 2 * _high(r) and abs(x[0] - r[0]) < 1.5 * _high(r) and (re.search(r"\d{4}$", x[4]) or _town(_flat(x[4])) or re.fullmatch(r"\d{4,5}", x[4]))), None)
        if x and len(x[4]) < 60:
            got["street"] = [got["street"][0] + " " + x[4]]
            where["street", got["street"][0]] = r
    if got["days"]:                              # a day without its year has the one of the page
        first = min(got["days"])
        for r in rows:
            for m in DAY.finditer(_flat(r[4])):
                n = F.MONTHS.get(m[2])
                for y in (int(first[:4]), int(first[:4]) + 1) if n and 0 < int(m[1]) < 32 else ():
                    v = f"{y}-{n:02d}-{int(m[1]):02d}"
                    if v >= first[:8] + "00":
                        put("days", v, r)
                        break
    return {**{k: v for k, v in got.items() if v}, "_": where}


def sort(rows: list, phone: bool, got: dict, size) -> tuple[str, float, dict]:
    """The sort with the most evidence, how sure it is, and what every sort had."""
    flat = [_flat(r[4]).strip(" \"'·•") for r in rows]
    words = sum(len(f.split()) for f in flat)
    score: dict = {}
    for k, (a, b) in _RULE.items():
        strong = sum(min(3, len(a.findall(f))) for f in flat)
        weak = len({m if isinstance(m, str) else m[0] for f in flat for m in b.findall(f)})
        if strong or weak > 1 and k not in ("cv", "letter", "report"):      # a thesis is spoken of in many places
            score[k] = min(3, strong) + .3 * min(5, weak)
    more = lambda k, n: score.__setitem__(k, score.get(k, 0) + n)
    if phone and any(r[1] < .14 * size[1] and re.search(r"[^\W\d_]{3}.*\s\d{1,2} ?(?:h|m|min|d|j|w|sem|ي|س)$", _flat(r[4])) for r in rows):
        more("post", .9)                         # a story: a name and its age at the top
    if phone:
        for k in ("bill", "certificate", "notice", "timetable", "form", "recipe", "menu"):
            if k in score:
                score[k] *= .75                  # what a phone shows is more often a page of an app than a paper
    else:
        for k in ("post", "profile", "chat", "login", "mails"):
            if k in score:
                score[k] *= .7
    for k in ("exercise", "report", "letter", "cv"):      # a line of its own at the top says what the page is
        if k in score and any(len(f.split()) < 6 and _RULE[k][0].search(f) for f in flat[:8]):
            more(k, .7)
    if got.get("phones") and words < 60 and not phone and not score.get("bill") and not score.get("invitation") and len(pairs(rows)) < 3:
        more("sign", 1.4)
    if "mails" in score and any(_RULE["mails"][0].search(f) for f in flat):
        more("mails", 1.5)
        score["mail"] = score.get("mail", 0) / 3
    if got.get("phones") and "contact" in score:
        more("contact", .8)
    if "product" in score and (words > 30 or not got.get("money")):
        score["product"] *= .3
    if len(got.get("money", [])) > 3 and "bill" in score:
        more("bill", .8)
    if not score:
        return "", 0.0, {}
    l = sorted(score.items(), key=lambda x: -x[1])
    first, second = l[0][1], l[1][1] if len(l) > 1 else 0
    return l[0][0], round(min(1.0, first / 2.2) * (first / (first + .6 * second)), 2), {k: round(v, 1) for k, v in l[:4]}


def _sentence(rows: list, but="", most=90) -> str:
    """The first words that say something: a line that runs on."""
    h = statistics.median([_high(r) for r in rows]) if rows else 1
    for n, r in enumerate(rows):
        if len(r[4].split()) >= 4 and _letters(r[4]) > 16 and r[4] != but and "·" not in r[4] and not HOURS.search(_flat(r[4])) and not C.EMAIL.search(r[4]):
            t, a = r[4], r
            for x in rows[n + 1:n + 4]:
                if len(t) > most or x[1] - a[3] > 1.4 * h or not .7 < _high(x) / _high(r) < 1.4:
                    break
                t, a = t + " " + x[4], x
            return t[:most].rsplit(" ", 1)[0] + "…" if len(t) > most else t
    return ""


def understand(rows: list, size, like=None, even=True) -> dict:
    """{k, sure, name, title, facts, pairs} of one page. like: what the reader taught, asked when the evidence is thin. even: is the ground of the picture of one colour?"""
    rows, phone = clear(rows, size)
    wide = size[0] > 1.15 * size[1]
    if sum(_letters(r[4]) for r in rows) < 4:
        return {"k": "" if even else "photo", "sure": 0.0 if even else .6, "name": "", "title": "", "facts": {}, "pairs": [], "words": 0}
    got = facts(rows)
    where = got.pop("_")
    k, sure, why = sort(rows, phone, got, size)
    words = sum(len(r[4].split()) for r in rows)
    ink = sum((r[2] - r[0]) * _high(r) for r in rows) / (size[0] * size[1])
    mark = like(rows) if like else None
    if mark:
        k, sure = mark["k"], max(sure, mark["sure"])
    if not k and words <= 14 and not got and head(rows)[0]:
        k, sure = ("figure", .5) if any(PART.match(_flat(r[4]).strip(" .:")) for r in rows) else ("logo", .5) if even and ink > .01 else ("photo", .5) if ink < .05 else ("sign", .5)
    if not k and words > 60:
        k, sure = "text", .5
    tel = next((where[x, v] for x in ("phones", "mails") for v in got.get(x, [])[:1]), None)
    big, _ = head(rows)
    name, at = head(rows, tel, wide) if tel and k in SHOP else (big, [])
    if phone and k in ("profile", "ad", "post") and (k == "profile" or why.get("post", 0) >= 1) and (top := head([r for r in rows if r[1] < .24 * size[1]])[0]):
        name = top                               # the page of somebody: the name is in its head, not in the picture that they show
    if k == "contact" and at and C.named(at[0][4]):
        name = at[0][4]
    if tel and wide and k in SHOP and at:        # beside a list of others: only what stands in the same column counts
        h = _high(tel)
        mine = facts([r for r in rows if -7 * h < r[0] - tel[0] < 9 * h and r[1] >= at[0][1] - h])
        mine.pop("_")
        got = mine
    two = pairs(rows)
    whose = next((v for l, v in two if re.match(r"^(?:nom\b|name|prenom|الاسم|passenger|passager|patient|client|full name)", _flat(l)) and _letters(v) > 4), "")
    big = re.sub(r"\s+\d{1,2} ?(?:h|min|m|d|j|w)(?=\s|$)", "", big) if phone else big
    if k in SHOP and len(name.split()) > 7:      # the first lines of a text, not a name: its first line, or what stands before a dash
        name = next((r[4] for r in at or rows if name.startswith(r[4])), name)
        name = name if len(name.split()) < 8 else re.split(r"\s+[-–|:]\s+", name)[0]
    title = name
    if k in ("post", "mail"):
        who = _writer(rows)
        at = next((n for n, r in enumerate(rows) if who and r[4].startswith(who) and (n + 1 == len(rows) or rows[n + 1][1] < r[3] + 6 * _high(r))), -1)
        if who and (m := next((n for n, r in enumerate(rows[:14]) if r[4].startswith(who) and re.search(r"[·•]|\d[:h]\d\d|\bis (?:at|with)\b", r[4])), None)) is not None:
            at = m
        low = rows[at + 1:] if at >= 0 else rows
        low = low[next((n + 1 for n, r in enumerate(low[:4]) if AGE.match(_flat(r[4])) and len(r[4]) < 14), 0):]
        say = _sentence([r for r in low if not UI.match(_flat(r[4])) and not re.match(r"^(?:to me|a moi)\b|.*\b(?:message is in|translate to|traduire)\b", _flat(r[4]))], who)
        name, title = who or "", f"{who}: {say}" if who and say else say or big
    elif k in ("chat", "mails"):
        l = [m[1].strip(" .…,") for r in rows if (m := re.match(r"\s*(?:to|à|a|من|الى) ?: ?(.{3,40})$", r[4], re.I))] if k == "mails" else [n for r in rows if (n := _who(r[4]))]
        name, title = "", ", ".join(list(dict.fromkeys(l))[:4]) or big
    elif k in OFFICIAL:
        title = _paper(k, rows, size, whose) if sure >= SURE else big
    elif k in ("notice", "bill", "ticket", "health", "login", "error"):
        a = _RULE[k][0]
        a = LEAD.get(k, a)
        lead = next((r[4] for r in sorted(rows, key=lambda r: -_big(r)) if (f := _flat(r[4])) and a.search(f) and len(f.split()) < 9 and _letters(f) > 4 and not re.search(r"[:：]|\d{3}", f)), "") or big
        rest = whose or next((r[4] for r in rows if r[4].startswith(("\"", "“", "«")) and len(r[4].split()) > 3), "") or (_sentence(rows, lead) if k in ("notice", "error") else "") or ("" if k in ("login", "ticket") else next((r[4] for r in rows if _who(r[4]) and re.fullmatch(r"(?:[A-ZÀ-Þ][\w'’.-]*\s*){2,5}", r[4]) and not any(x.search(_flat(r[4])) for l in _RULE.values() for x in l)), "")) or (big if big != lead else "")
        rest = rest.strip("\"“”«» .")
        title = f"{lead}: {rest}" if rest and _flat(rest) not in _flat(lead) else lead
        if sure < SURE:                          # only a guess: it is not called so
            title = big
    elif k in ("", "text", "exercise", "report") and not whose and _letters(title) < 8:      # one loud word says less than the line that names the page
        l = [r for r in rows if len(r[4].split()) > 2 and _letters(r[4]) > 12 and r[1] < .5 * size[1] and _plain(r) and not OFFICE.match(_flat(r[4]))]
        title = max(l, key=lambda r: (round(_big(r) / 4), -r[1]))[4] if l else title
    elif whose and k not in SHOP:
        title = f"{big}: {whose}" if big and _flat(whose) not in _flat(big) else whose
    title = re.sub(r"^\W*(?:الموضوع|objet|object|subject)\s*:?\s+(?=.{10})", "", title, flags=re.I)
    out = {"k": k if sure >= .3 or mark else "", "sure": sure, "name": (whose if whose and k not in SHOP else name)[:90], "title": " ".join(title.split())[:130], "facts": got, "pairs": two, "words": words}
    if why:
        out["why"] = why
    if mark and mark.get("of"):
        out["like"] = mark["of"]
    return out


def _paper(k: str, rows: list, size, whose="") -> str:
    """The title of a paper of an office: what it calls itself, and for whom or of what it is. The name of the office above it is not its title."""
    a = LEAD.get(k, _RULE[k][0])
    own = [r for r in rows if (f := _flat(r[4])) and a.search(f) and len(f.split()) < 10 and _letters(f) > 3 and not OFFICE.match(f) and not re.search(r"\d{4}", f) and not re.match(r"^\W*(?:objet|object|subject|الموضوع)\b", f)]
    if k == "decision":
        own = [r for r in own if re.match(r"^\W*(?:decision|arrete|مقرر|قرار)\b", _flat(r[4]))]
    lead = max(own, key=lambda r: (_big(r), -r[1]))[4].strip(" .:،") if own else ""
    text = " ".join(_flat(r[4]) for r in rows)
    if not lead:
        lead = BLANKS[k][1 if len(C.AR.findall(text)) > .4 * max(1, _letters(text)) else 0 if len(re.findall(r"\b(?:de|du|des|et|la|le|universite|annee)\b", text)) > 2 else 2]
    for r in rows if not whose and k in ("certificate", "contract", "decision", "call") else ():
        t = re.sub("[\u0640\u064b-\u0652]", "", r[4])
        if (GIVEN.search(_flat(t)) or k in ("contract", "call")) and (m := WHOM.search(t)) and not CHIEF.match(_flat(m[1])) and _letters(m[1]) > 6 and not re.search(r"\b(?:honneur|vous|informer|avons)\b", _flat(m[1])):
            whose = re.split(r"\s(?:تحت|عدد|رقم|من|المولود|صاحبه?|في|sous|ne|nee|titulaire|born)\s", f" {' '.join(m[1].split()[:4])} ")[0].strip()
            break
    if k == "list":                             # “Nom : …” is the first of the names, not whose list it is
        whose = ""
    if not whose:
        two = [v for l, v in pairs(rows) if re.match(r"^(?:enseignant|professeur|teacher|classe|groupe|class|section|niveau|filiere|module|matiere|الاستاذ|القسم|الفوج)", _flat(l)) and _letters(v) > 2]
        whose = two[0] if two else ""
    if not whose and k in ("list", "timetable"):      # what stands above the first row says of what it is
        top = [r for r in rows if r[1] < .3 * size[1] and _letters(r[4]) > 4 and r[4] != lead and not OFFICE.match(f := _flat(r[4])) and not re.match(r"^(?:page|annee|inst|n|nom|prenom|ident)\b", f) and not FORM.match(r[4])]
        whose = ", ".join(r[4] for r in sorted(sorted(top, key=lambda r: -_big(r))[:3], key=lambda r: r[1]))
    return f"{lead}: {whose}" if whose and _flat(whose) not in _flat(lead) else lead


def _writer(rows: list) -> str:
    """Who wrote it: the line that also has “Follow”, “2h” or the hour, or that stands just above such a line."""
    from .posted import PRESS
    cut = lambda t: re.split(r"\s+(?:is (?:at|with|feeling)\b|est (?:à|avec)\b)|\s*[·•⋅]|\s+(?:follow|suivre|متابعة)\b|\s+\d{1,2}[:h]\d\d\s*$", t, flags=re.I)[0].strip(" ·•.…")
    for n, r in enumerate(rows):
        t, f = r[4], _flat(r[4])
        if _letters(t) > 4 and not PRESS.match(t) and _plain(r) and (NEAR.search(t) or any(PRESS.match(x[4]) and x[0] > r[0] and abs(x[1] - r[1]) < 1.2 * _high(r) for x in rows)):
            return cut(NEAR.sub("", t))
        if HELLO.match(f) or PAIR.match(t):
            continue
        if re.search(r"[·•⋅]\s*(?:follow|suivre|متابع)|\bis (?:at|with|feeling)\b| est (?:a|avec) |.{5,}\s\d{1,2}[:h]\d\d$", f) and 3 < len(cut(t)) < 60 and _letters(cut(t)) > 3:
            return cut(t)
        if n and (AGE.match(f) and len(f) < 14 or re.match(r"^sponsor", f)):
            up = next((x for x in reversed(rows[:n]) if 0 < r[1] - x[1] < 3.6 * _high(r) and _plain(x)), None)
            if up:
                return cut(up[4])
    return next((n for r in rows[:14] if (n := _who(r[4]))), "")


def _who(t: str) -> str:
    """The name at the head of a post or a mail, without the hour or what the person does."""
    t = re.split(r"\s+(?:is (?:at|with|feeling)|est (?:à|avec|a)|\d{1,2}[:h]\d\d|·|•)", t)[0].strip(" ·•")
    n = C.named(t)
    return n[0] if n and not UI.match(_flat(t)) and not HELLO.match(_flat(t)) and not OFFICE.search(_flat(t)) and len(t.split()) < 6 else ""


# ---------- what the reader taught ----------
def _words(rows: list) -> list[str]:
    return sorted({w for r in rows for w in re.findall(r"[^\W\d_]{3,}", _flat(r[4]))})[:160]


def load(out) -> dict:
    d = vault.load(Path(out) / "gist.json", {}) or {}
    return d if isinstance(d, dict) and isinstance(d.get("taught"), list) else {"taught": []}


def liker(out, but=""):
    """A question put to every new page: does it look like one that the reader named?"""
    taught = [t for t in load(out)["taught"] if t.get("id") != but]
    if not taught:
        return None
    often = Counter(w for t in taught for w in t["w"])

    def like(rows):
        mine, best = set(_words(rows)), None
        for t in taught:
            both, all_ = mine & set(t["w"]), set(t["w"])
            weigh = lambda s: sum(1 / (1 + math.log(1 + often[w])) for w in s)
            s = weigh(both) / max(.1, weigh(all_))
            if len(both) >= 4 and s > .45 and len(both) > .2 * len(mine) and (not best or s > best[0]):
                best = (s, t)
        return {"k": best[1]["k"], "sure": round(min(.95, .5 + best[0] / 2), 2), "of": best[1]["id"]} if best else None
    return like


def teach(out, pid: str, k: str) -> dict:
    """The reader says what a file is. The others that look like it are asked again, and no eye has to read them again."""
    from .library import read_json, write_json
    k = " ".join(str(k).split())[:40]
    with LOCK:
        d = load(out)
        d["taught"] = [t for t in d["taught"] if t.get("id") != pid][-400:]
        g = read_json(_file(out, pid), None) or {}
        if k and g.get("rows"):
            d["taught"].append({"id": pid, "k": k, "w": _words(clear(g["rows"], g["size"])[0]), "at": int(time.time())})
        vault.save(Path(out) / "gist.json", d)
        n = 0
        for f in (Path(out) / "papers").glob("*/gist.json"):
            x = read_json(f, None)
            if not x or not x.get("rows"):
                continue
            i = f.parent.name
            new = understand(x["rows"], x["size"], liker(out, i), x.get("even", True))
            if i == pid and k:
                new.update(k=k, sure=1.0, own=1)
            elif x.get("gist", {}).get("own") and i != pid:
                continue
            if new != x.get("gist"):
                n += i != pid
                write_json(f, {**x, "gist": new})
        return {"also": n}


# ---------- reading ----------
def _file(out, pid: str) -> Path:
    return Path(out) / "papers" / pid / "gist.json"


def _wanted(m: dict) -> bool:
    if m.get("private") or m.get("kind") in ("Code", "Data", "Email", "Magic book", "Archive", "Research paper", "Book", "Slides", "Exercises and exams"):
        return False
    return "picture" in (m.get("what") or "").lower() or m.get("kind") in ("Administrative", "Document", "Unknown") and 0 < len(m.get("pages") or []) <= 3


def _even(im) -> bool:
    """Is most of the picture of one colour, like a logo or a screen, and not like a photo?"""
    small = im.convert("RGB").resize((64, 64))
    count = Counter((a >> 4, b >> 4, c >> 4) for a, b, c in small.getdata())
    return sum(n for _, n in count.most_common(3)) > .4 * 4096


def of(out, pid: str) -> dict | None:
    """What is known of a file already, or nothing."""
    from .library import read_json
    g = read_json(_file(out, pid), None)
    return g if g and g.get("v") == READ else None


def read(out, m: dict) -> dict | None:
    """The lines of the first page and what they mean. The eyes take seconds for a picture, so it is done once."""
    from . import eyes, people, seen, studio
    from .library import read_json, write_json
    if g := of(out, m["id"]):
        return g
    if not _wanted(m):
        return None
    had = read_json(_file(out, m["id"]), None)
    if isinstance(had, dict) and had.get("rows") and had.get("size"):      # read by an earlier version: only the meaning is asked again, not the eyes
        g = {**had, "v": READ, "gist": understand(had["rows"], had["size"], liker(out, m["id"]), had.get("even", True)) if not had.get("gist", {}).get("own") else had["gist"]}
        write_json(_file(out, m["id"]), g)
        return g
    if "picture" in (m.get("what") or "").lower():
        had = seen.of(out, m["id"])             # the library read it with the same eyes
        if not had and not eyes.ready():
            return None
        im = studio.picture(out, m["id"], 1).convert("RGB")
        (rows, size), even = had or (people._seen(im), list(im.size)), _even(im)
    else:
        even = True
        rows, size = people.lines(out, m, 1, quick=True), [round(x) for x in (m.get("pages") or [[595, 842]])[0]]
        if rows is None:
            return None
    rows = [[*(round(float(x), 1) for x in r[:4]), r[4]] for r in rows][:400]
    g = {"v": READ, "size": size, "even": even, "rows": rows, "gist": understand(rows, size, liker(out, m["id"]), even)}
    if mine := next((t for t in load(out)["taught"] if t["id"] == m["id"]), None):      # what the reader said about it stays
        g["gist"].update(k=mine["k"], sure=1.0, own=1)
    if _file(out, m["id"]).parent.is_dir():
        if "picture" in (m.get("what") or "").lower() and rows and not seen.of(out, m["id"]):
            _words_of(out, m, rows, size)
        write_json(_file(out, m["id"]), g)
    return g


def _words_of(out, m: dict, rows: list, size) -> None:
    """What the eyes read is what the search and the facts know of a picture, when they read more than the first reader did."""
    from .library import read_json, write_json
    f = Path(out) / "papers" / m["id"] / "text.json"
    old = read_json(f, [])
    good = lambda l: sum(len(w) for t in l for w in re.findall(r"[^\W\d_]{3,}|\d{4,}", t))
    if good(r[4] for r in rows) < .8 * good(x[4] for t in old for x in t["l"]):
        return
    s = (m.get("pages") or [[595, 842]])[0][0] / max(1, size[0])
    write_json(f, [{"p": 1, "s": "", "l": [[*(round(v * s, 1) for v in r[:4]), r[4]] for r in part]} for part in _parts(rows)])


def _parts(rows: list) -> list:
    """Lines that stand together, so that an answer shows the part it comes from and not the whole picture."""
    out: list = []
    for r in sorted(rows, key=lambda r: (r[1], r[0])):
        if out and r[1] - max(x[3] for x in out[-1]) < .9 * _high(r) and len(out[-1]) < 14:
            out[-1].append(r)
        else:
            out.append([r])
    return out


def look_apart(out, ids: list, step) -> tuple:
    """The same in a process of its own: thousands of files after an update would make every page wait."""
    from .remind import _script
    want = set(ids)
    return look(out, [m for m in _script(out, "library.js").get("papers", []) if m["id"] in want], step), sorted(_NOT)


def look(out, papers: list, step=lambda *a: None, stop=lambda: False, helper=None) -> int:
    """Read what is new on the shelves, one after the other."""
    l = [m for m in papers if _wanted(m) and not m.get("edition_of") and not of(out, m["id"]) and m["id"] not in _NOT]
    n = 0
    if helper and len(l) > 3:
        from .keeper import Stopped

        def tell(k=0, whole=0, _=None):
            if stop():
                raise Stopped
            step(k, whole or len(l))
        try:
            for some in ([m["id"] for m in l], *([m["id"]] for m in l)):      # all at once. When one of them breaks the helper, the rest one by one
                if some := [i for i in some if not of(out, i) and i not in _NOT]:
                    try:
                        _NOT.update(helper.call("gist:look_apart", str(out), some, step=tell)[1])
                    except (ValueError, RuntimeError):
                        if len(some) == 1:
                            _NOT.add(some[0])
        except Stopped:
            pass
        return sum(bool(of(out, m["id"])) for m in l)
    for k, m in enumerate(l):
        if stop():
            break
        step(k, len(l))
        try:
            n += read(out, m) is not None
        except Exception as e:                   # one odd file does not stop the others
            print(f"A file could not be understood: {type(e).__name__}", flush=True)
        if not of(out, m["id"]):
            _NOT.add(m["id"])                    # not again before the next start
    return n


_NOT: set = set()
CHANGED: set = set()                             # the reader taught something: the shelves are written again


def first(out, folder: Path, m: dict, rows: list, size, even: bool) -> None:
    """For a photo that was read a moment ago: what it is, before it stands on the shelf. folder: where the new book is being made."""
    from .library import write_json
    rows = [[*(round(float(x), 1) for x in r[:4]), r[4]] for r in rows][:400]
    if not m.get("private") and _wanted({**m, "kind": "Picture"}):
        write_json(Path(folder) / "gist.json", {"v": READ, "size": list(size), "even": even, "rows": rows, "gist": understand(rows, size, liker(out, m["id"]), even)})


def known(out, pid: str) -> bool:
    return _file(out, pid).is_file()


# ---------- what the rest of the library learns from it ----------
DULL = re.compile(r"\W*(?:(?:\d+[ _.-]*)?(?:img|image|dsc|dcim|photo|pic|picture|whatsapp|screenshot|screen shot|capture|scan|scanned|document|doc|sans titre|untitled|fb|received|snapchat|messenger|inshot|téléchargement|download)(?![^\W\d_])|[\d_ .()-]+$|[\da-f_-]{14,}$)", re.I)
PAPER = ("invitation", "bill", "ticket", "certificate", "notice", "health", "form", *(k for k in OFFICIAL if k != "certificate"))


def rows(out, m: dict) -> list[dict]:
    """The one that a card, a poster or the page of a shop speaks about, with the ways to reach it."""
    g = (of(out, m["id"]) or {}).get("gist")
    if not g or g["k"] not in SHOP or g["sure"] < .4:
        return []
    f, name = g["facts"], " ".join(g["name"].split())
    if not (f.get("phones") or f.get("mails")) or _letters(name) < 3 or len(name.split()) > 8:
        return []
    row = {"phones": f.get("phones", [])[:3], "mails": f.get("mails", [])[:2], "p": 1, "shown": 1}
    if g["k"] == "contact" and (n := C.named(name)):
        row["name"], row["card"] = n[0], 1
    else:
        row["house"] = name
        row["web"] = [w for w in f.get("web", []) if not re.search(r"maps?\.|goo\.gl|glovo|truecaller", w)][:2]
    row["street"] = (f.get("street") or [""])[0]
    return [{k: v for k, v in row.items() if v}]


def settle(out, papers: list) -> int:
    """A picture is called by what it says, and every file that was understood has its sort. Gives how many changed."""
    n = 0
    for m in papers:
        if m.get("private") or not (x := of(out, m["id"])):
            continue
        g, was = x["gist"], (m.get("title"), m.get("kind"), m.get("is"), m.get("unsure"))
        pic = "picture" in (m.get("what") or "").lower()
        sort_ = g["k"] if g["sure"] >= SURE or g.get("own") else ""
        m["is"], m["unsure"] = sort_, int(pic and not sort_ and g["words"] > 5 or 0 < g["sure"] < SURE)
        for k in ("is", "unsure"):
            if not m[k]:
                m.pop(k)
        if sort_:
            said = NAMES.get(sort_, sort_)
            m["suggested"] = [said, *[k for k in m.get("suggested") or [] if k != said]][:8]
        if pic:
            dull = DULL.match(m.get("title") or "") or DULL.match(Path(m.get("file") or "").stem)      # a file that somebody gave a name keeps it
            if g["title"] and _letters(g["title"]) > 3 and dull and (m.get("title_source") == "file name" or sort_ not in ("", "text", "photo")):
                m["title"] = g["title"]
            if sort_ in PAPER:
                m["kind"] = "Administrative"
            elif sort_ == "exercise":
                m["kind"] = "Exercises and exams"
            elif sort_ in NAMES and sort_ != "text":
                m["kind"] = "Picture"
        n += was != (m.get("title"), m.get("kind"), m.get("is"), m.get("unsure"))
    return n


def do(out, b: dict) -> dict:
    """What the page of a file asks and says."""
    pid = str(b.get("id") or "")
    if not re.fullmatch(r"[0-9a-f]{6,40}", pid):
        raise ValueError("This book was not found.")
    also = teach(out, pid, b["k"])["also"] if b.get("do") == "teach" else 0
    return {**about(out, pid), "also": also}


def about(out, pid: str) -> dict:
    g = (of(out, pid) or {}).get("gist")
    mine = sorted({t["k"] for t in load(out)["taught"]} - set(NAMES))
    return {"gist": {k: v for k, v in g.items() if k != "why"} if g else None, "sorts": NAMES, "mine": mine}
