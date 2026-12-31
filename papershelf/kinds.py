"""Decide what a document is (paper, book, invoice...) and what it is about.

Both answers are suggestions made from word lists in English and French. They
can be changed in the library, and a change always wins.
"""
from __future__ import annotations

import json
import math
import re
import statistics
from pathlib import Path

from .arabic import RTL, is_rtl, root
from .metadata import STOP, fold

KINDS = ("Research paper", "Book", "Course", "Exercises and exams", "Slides", "Administrative", "Document")

ADMIN = re.compile(
    r"\b(invoice|facture|receipt|recu de paiement|rechnung|factuur|factura|devis|quotation|purchase order|bon de commande|"
    r"iban|bic|swift|vat|tva|btw|mwst|amount due|total due|montant (?:ht|ttc|total)|grand total|subtotal|sous-total|net a payer|"
    r"contrat|attestation|certificat de|bulletin de (?:paie|salaire)|payslip|bank statement|releve de compte|"
    r"assurance|police d'assurance|matricule|passport|permis de|avis d'imposition|loyer|quittance|due date|echeance|"
    r"customer (?:no|number|id)|numero client|n° client|order (?:no|number|id)|bill to|billing address|gstin|tax invoice)\b")
EXAM = re.compile(
    r"\b(examen|exam|devoir (?:surveille|maison)|ds ?\d|travaux (?:pratiques|diriges)|t[dp] ?n?° ?\d+|t[dp] ?\d+|exercices?|exercises?|"
    r"corrige|solutions? to exercise|quiz|bareme|worksheet|homework|assignment|problem set|serie d'exercices|enonce|answer key|"
    r"duree ?: ?\d|documents? (?:non )?autorises?|question \d+)\b")
COURSE = re.compile(
    r"\b(cours|course|chapitre|chapter|lecture|lecture notes|syllabus|semestre|semester|licence|mastere?|module|"
    r"objectifs? pedagogiques?|learning objectives|enseignant|support de cours|polycopie|skript|script)\b")
PAPER = re.compile(r"\b(arxiv|doi\.org|10\.\d{4,}/|journal of|proceedings|et al\.|conference|issn|preprint|elsevier|springer|ieee)\b")

# The same in Arabic, written as fold() leaves it: ه for ة, ا for أ and إ, ي for ى.
ADMIN_AR = re.compile("(منشور عدد|وزاره|الكاتب العام|شهاده (?:عمل|حضور|في|مدرسيه)|عقد|عقود|فاتوره|مطلب|قرار|بلاغ|المراجع? ?:|موضوع ?:|جدول الوثائق|روزنامه|عدد التسجيل|بطاقه التعريف|دينار|الاداء علي القيمه|المبلغ|المجموع|د\\.ت|التاريخ ?:|تونس في|المنستير في|رئيس الجامعه|المدير العام|يشهد|حررت هذه)")
EXAM_AR = re.compile("(تمرين|تمارين|السؤال|الاسئله|الضارب|المده ?:|فرض (?:مراقبه|تاليفي)|اجب عن|اختر الاجابه|سلم الاسناد)")
COURSE_AR = re.compile("(درس|دروس|محور|المحور|اهداف الدرس|الفصل الاول|الباب الاول|تمهيد|القاعده|استنتاج|امثله)")

SUBJECTS = {
    "Computing": """neo4j cypher mongodb cassandra hbase couchdb redis sparql rdf nosql sql requete requetes query json html css php pointeur pointer algorithm algorithme software logiciel programming programmation python java javascript c++ database base de donnees
        sql nosql server serveur network reseau linux git compiler data structure class object api code function variable array pointer
        operating system cloud neural network deep learning machine learning artificial intelligence language model computer vision
        dataset classification transformer benchmark ocr web framework library cybersecurity encryption uml processor cpu gpu repository
        commit branch open-source robot fonction boucle tableau pointeur classe objet informatique programme langage compilation allocation memoire variable fichier requete""",
    "Mathematics": """theorem theoreme lemma lemme proof preuve demonstration equation algebra algebre topology topologie manifold geometry
        geometrie matrix matrice vector vecteur eigenvalue integral integrale derivative derivee probability probabilite polynomial
        polynome homeomorphism topologische beweis satz definition group theory number theory differential convex linear algebra
        conjecture cohomology isomorphism bounded finite subset mathematics mathematiques sequence serie""",
    "Physics and engineering": """energy energie particle particule quantum quantique photon electron gravitational relativity collider boson
        mechanics mecanique thermodynamics thermodynamique voltage tension circuit signal processing electromagnetic aircraft aeronef
        bearing torque nut bolt engine moteur steel acier fluid fluide material materiau electrode simulation optics optique
        telescope galaxy galaxies astronomy astrophysics solar cosmic stellar redshift superconductor lattice spin plasma laser atom wave onde manufacturing construction beton""",
    "Medicine and biology": """patient clinical clinique disease maladie treatment traitement cell cellule gene genome protein proteine
        dna rna cancer drug medicament hospital hopital diagnosis diagnostic symptom surgery medical health sante virus vaccine
        bacteria species espece bioinformatics phylogenetic mri tissue enzyme molecular microbial nucleotide biology biologie neuron brain cerveau therapy infection covid""",
    "Earth and environment": """climate climat geology geologie sediment sedimentary lithostratigraphic cretaceous soil sol river riviere water
        forest foret ocean pollution biodiversity biodiversite ecosystem emission carbon crop agriculture weather meteo energy
        prices ethanol corn farm transport actif cyclable amenagement urbanisme municipalite environnement environment""",
    "Economics, law and administration": """market marche price prix finance financial bank banque tax impot law loi regulation article
        court tribunal contract contrat federal agency policy politique budget company entreprise management gestion employee
        invoice facture payment paiement insurance assurance board meeting agenda compliance rule proposed notification
        layoff accounting investor equilibrium firm firms wage welfare income consumer econometric comptabilite trade amount total vat tva customer client juridique droit""",
    "History and society": """history histoire century siecle war guerre king roi empire society societe culture religion philosophy philosophie
        political revolution ancient medieval sociology sociologie anthropology archaeology civilization education school ecole
        population migration newspaper journalist""",
    "Literature and arts": """novel roman poem poeme poetry poesie chapter character love amour story histoire theatre play music musique
        painting peinture film cinema artist artiste melody verse literary litterature narrator tale conte""",
}
_TERMS = {s: {fold(t) for t in re.split(r"\s+", w) if len(t) > 2 and t not in {"open", "linear", "theory", "random", "black", "hole", "base", "data"}}
          for s, w in SUBJECTS.items()}
# Words that appear in every field today count less.
_WEAK = {fold(w) for w in """python package software library code function data class web model framework dataset benchmark server object variable array
         amount article price policy society education school energy water signal simulation material sequence vector matrix equation cell compliance
         chapter character story love definition proof convex story film""".split()}
# Arabic words, compared without "the" and their endings.
_ARABIC = {"Computing": "بيانات قاعدة خادم خوادم حاسوب برمجة برنامج برمجية خوارزمية شبكة معلومات إعلامية ذاكرة ملف تطبيق ذكاء اصطناعي رقمية استعلام",
           "Mathematics": "رياضيات معادلة جبر هندسة مصفوفة دالة تكامل احتمال احتمالات برهان مثلث زاوية متتالية مبرهنة",
           "Physics and engineering": "طاقة كهرباء حرارة قوة سرعة ميكانيك محرك ضوء موجة ذرة دارة فيزياء مغناطيس كتلة",
           "Medicine and biology": "مريض مرض أمراض علاج دواء أدوية صحة طبيب خلية خلايا مستشفى لقاح جراحة طبية أعراض",
           "Earth and environment": "مناخ بيئة تلوث مياه غابة غابات فلاحة زراعة تربة بحر محيط انبعاثات",
           "Economics, law and administration": "قانون عقد شركة مالية ضريبة بنك مصرف ميزانية محاسبة إدارة محكمة اقتصاد سوق تجارة فاتورة أجر حريف قرار منشور",
           "History and society": "تاريخ حرب مجتمع ثقافة حضارة دين فلسفة ثورة قرن مدرسة تعليم تربية جامعة طالب",
           "Literature and arts": "شعر قصيدة رواية أدب نحو إعراب بلاغة لغة مسرح قصة شاعر مبتدأ جملة فاعل"}
_ARABIC = {s: {root(fold(w)) for w in v.split()} for s, v in _ARABIC.items()}
_COMMON: dict = {}
for _s in _TERMS.values():
    for _t in _s:
        _COMMON[_t] = _COMMON.get(_t, 0) + 1


CALL = re.compile(r"\b(?:convocations?|convoque\w*|designe\w*|avis|attestation|bulletin|releve|notification|invitation|facture|invoice|payslip|certificat)\b|دعوه|استدعاء|شهاده|تكليف|تعيين|بطاقه")


def repeated(pages) -> bool:
    """A file of letters: the same page again and again, with another name on each. Such a file is long, but it is no book."""
    return alike([" ".join(a.text for a in p.lines) for p in pages[:80]])


def alike(pages: list[str]) -> bool:
    if len(pages) < 4:
        return False
    words = [set(re.findall(r"[^\W\d_]{4,}", fold(t))) for t in pages]
    near = [len(a & b) / len(a | b) if a | b else 0 for a, b in zip(words, words[1:])]
    return statistics.median(map(len, words)) >= 10 and statistics.median(near) > .7


def kind_of(pages, abstract_heading: bool, has_references: bool, info: dict, filename: str) -> str:
    n = len(pages)
    text = fold(" ".join(a.text for p in pages[:3] for a in p.lines))
    name = fold(re.sub(r"[_\-.]+", " ", filename))
    wide = sum(p.width > 1.15 * p.height for p in pages) / n
    per_page = statistics.median(sum(len(a.words) for a in p.lines) for p in pages)
    paperish = len(set(PAPER.findall(text)))
    if CALL.search(text) and repeated(pages):
        return "Administrative"
    if 2 <= n <= 90 and (abstract_heading and (has_references or paperish) or has_references and paperish):
        return "Research paper"
    if is_rtl(text):
        a, e, c = (len(set(x.findall(text))) for x in (ADMIN_AR, EXAM_AR, COURSE_AR))
        kind = "Administrative" if n <= 14 and a >= 2 and a >= e else "Exercises and exams" if n <= 45 and e >= 2 else "Book" if n >= 90 else "Course" if c >= 3 else "Document"
        return kind
    admin, exam = len(set(ADMIN.findall(text))), len(set(EXAM.findall(text)))
    if n <= 12 and (admin >= 3 or admin >= 2 and exam == 0 or admin and re.search(r"\b(facture|invoice|contrat|attestation|recu|devis)\b", name)):
        return "Administrative"
    if n <= 45 and (exam >= 3 or exam >= 1 and re.search(r"\b(td|tp|ds|examen|exam|exercices?|serie|corrige|devoir)\s*\d*\b", name)):
        return "Exercises and exams"
    if wide > .7 and n >= 3 and per_page < 260 or re.search(r"powerpoint|impress|keynote|beamer", (info.get("Creator") or "") + (info.get("Producer") or ""), re.I) and wide > .7:
        return "Slides"
    if abstract_heading and n <= 60:
        return "Research paper"
    if n >= 90 or n >= 40 and re.search(r"\bisbn\b", text):
        return "Book"
    if len(set(COURSE.findall(text))) >= 2 or re.search(r"\b(cours|course|chapitre|chapter|lecture)\b", name):
        return "Course"
    return "Document"


_MODEL: dict = {}


def _learned(title: str, abstract: str, counts: dict, sections) -> tuple[dict, float]:
    """Score from word weights learned on public arXiv abstracts (see tools/)."""
    if not _MODEL:
        _MODEL.update(json.loads((Path(__file__).parent / "subjects.json").read_text(encoding="utf-8")))
    names, weights, known, total = _MODEL["subjects"], _MODEL["words"], 0, 0
    score = [0.0] * len(names)
    n: dict = {}
    for t in re.findall(r"[a-z]{3,}", fold(f"{title} {title} {title} {abstract} {abstract} {' '.join(sections[:40])}")):
        n[t] = n.get(t, 0) + 1
    for t, c in counts.items():
        if " " not in t:
            n[t] = n.get(t, 0) + .35 * c
    for t, c in n.items():
        if t in STOP:
            continue
        total += 1
        w = weights.get(t)
        if w:
            known += 1
            for k, v in enumerate(w):
                score[k] += math.log1p(c) * v
    return dict(zip(names, score)), known / max(total, 1)


def subject_of(title: str, kind: str, counts: dict, sections: list[str], abstract: str = "") -> tuple[str, float]:
    """Best subject and how sure it is, from 0 to 1."""
    if kind == "Administrative":
        return "Economics, law and administration", .9
    if is_rtl(title) or RTL.search(" ".join(list(counts)[:60])) and is_rtl(" ".join(counts)):
        return _arabic_subject(title, counts)
    counts = {fold(k): v for k, v in counts.items()}        # word lists are written without accents
    lists, clear = _from_lists(title, counts, sections)
    size = len(counts) + len(abstract.split())
    if size < 25:
        return lists, clear
    learned, known = _learned(title, abstract, counts, sections)
    order = sorted(learned, key=learned.get, reverse=True)
    gap = (learned[order[0]] - learned[order[1]]) / math.sqrt(size)
    # The model knows English science. Other languages, history and literature rely on the word lists.
    if known < .3 or lists in ("History and society", "Literature and arts") and clear > .35 and gap < 2:
        return lists, clear
    # Books and everyday documents are not written like abstracts.
    if lists != "Unsorted" and (kind != "Research paper" and clear >= .5 and gap < 2 or clear >= .8 and gap < .3):
        return lists, clear
    if gap < .12:
        return (lists, clear) if lists in order[:2] else ("Unsorted", 0)
    return order[0], round(min(1, .4 + gap), 2)


def _arabic_subject(title: str, counts: dict) -> tuple[str, float]:
    n: dict = {}
    for w, c in [*((w, 4) for w in title.split()), *((k, c) for k, c in counts.items() if " " not in k)]:
        r = root(re.sub(r"\W", "", fold(w)))
        n[r] = n.get(r, 0) + c
    score = {s: (sum(min(n.get(w, 0), 6) for w in words), sum(w in n for w in words)) for s, words in _ARABIC.items()}
    order = sorted(score, key=score.get, reverse=True)
    (a, kinds), (b, _) = score[order[0]], score[order[1]]
    return (order[0], round(min(1, .4 + (a - b) / a / 2), 2)) if a >= 6 and kinds >= 2 and a >= 1.2 * b else ("Unsorted", 0)


def _from_lists(title: str, counts: dict, sections: list[str]) -> tuple[str, float]:
    head = fold(f"{title} {' '.join(sections[:40])}")
    words = set(re.findall(r"[a-z+]{3,}", head))
    total = sum(c for k, c in counts.items() if " " not in k) or 1
    if total < 10 and len(words) < 12:
        return "Unsorted", 0
    score, kinds = {}, {}
    for s, terms in _TERMS.items():
        v = 0.0
        for t in terms:
            c = counts.get(t, 0) + counts.get(t + "s", 0)
            kinds[s] = kinds.get(s, 0) + bool(c or t in words)
            w = (.35 if t in _WEAK else 1) / _COMMON[t]
            v += w * min(c / total * 1000, 6)
            if t in words or t + "s" in words:
                v += 2.5 * w
        score[s] = v
    order = sorted(score, key=score.get, reverse=True)
    a, b = score[order[0]], score[order[1]]
    if a < 6 or a < 1.12 * b or kinds[order[0]] < 3:
        return "Unsorted", 0
    return order[0], round(min(1, (a - b) / a + a / 60), 2)
