"""Everyday papers and everyday questions, all invented, with what a person would expect of them. Used by the kit and on its own: python everyday.py"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

T0 = dt.date.today()
D = lambda n: T0 + dt.timedelta(n)
FR = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
EN = "January February March April May June July August September October November December".split()
AR = "جانفي فيفري مارس أفريل ماي جوان جويلية أوت سبتمبر أكتوبر نوفمبر ديسمبر".split()
fr = lambda d: f"{d.day} {FR[d.month - 1]} {d.year}"
en = lambda d: f"{EN[d.month - 1]} {d.day}, {d.year}"
ar = lambda d: f"{d.day:02d} {AR[d.month - 1]} {d.year}"
n_ = lambda d: f"{d.day:02d}/{d.month:02d}/{d.year}"
# name, text, the days that have to be told (in days from today), what it is, a word of the title
DOCS = [
    ("STEG 0312", f"Société Exemple d'Électricité\nFACTURE N° 20817\nDate : {n_(D(-6))}\nClient : Nizar Trabelsi\nConsommation : 212 kWh\nMontant à payer : 84,500 TND\nÀ payer avant le {fr(D(9))}\n", [9], "Administrative", "facture"),
    ("invoice-77", f"Blue Lamp Ltd.\nINVOICE 77\nInvoice date: {en(D(-3))}\nBill to: Nizar Trabelsi\nDesk lamp 2 x 30.00 = 60.00 EUR\nTotal: 60.00 EUR\nPayment due: {en(D(12))}\n", [12], "Administrative", "invoice"),
    ("scan001", f"Hôpital Exemple\nService d'ophtalmologie\nMonsieur Nizar Trabelsi,\nVotre rendez-vous est fixé au {fr(D(11))} à 10h15 avec le Dr. Exemple.\nMerci d'apporter vos anciennes ordonnances.\n", [11], None, None),
    ("ticket", f"TRAIN TICKET\nPassenger: Nizar Trabelsi\nFrom Exampletown to Sampleville\nDeparture: {en(D(8))}, 07:40, platform 3\nSeat 24, coach 5\n", [8], None, None),
    ("lettre bourse", f"Ministère de l'Exemple\nObjet : Appel à candidatures, bourse d'alternance\nLes dossiers doivent être déposés au plus tard le {fr(D(13))}.\nAucun dossier ne sera accepté après cette date.\n", [13], None, None),
    ("cfp", f"Call for Papers\nThe 5th Workshop on Example Systems\nPaper submission deadline: {en(D(10))}\nNotification: {en(D(40))}\nCamera ready: {en(D(60))}\nWorkshop: {en(D(90))}\n", [10], None, None),
    ("إعلام", f"وزارة المثال\nإعلام\nآخر أجل لإيداع الملفات يوم {ar(D(12))}.\nلا تقبل الملفات بعد هذا التاريخ.\n", [12], None, None),
    ("دعوة", f"جامعة المثال\nإلى السيد نزار الطرابلسي\nالموضوع: دعوة لحضور اجتماع المجلس العلمي\nيشرفنا دعوتكم لحضور اجتماع المجلس العلمي يوم {ar(D(7))} على الساعة العاشرة صباحا بقاعة الاجتماعات.\n", [7], None, None),
    ("convocation", f"Institut Exemple\nÀ Monsieur Nizar Trabelsi\nObjet : Convocation\nVous êtes convoqué à la surveillance de l'examen le {fr(D(6))} à 8h30, salle 12.\n", [6], None, None),
    ("contrat", f"CONTRAT DE LOCATION\nEntre Mme Ines Exemple, bailleur, et M. Nizar Trabelsi, locataire.\nLe présent contrat prend fin le {fr(D(14))}. Il est renouvelé sauf préavis.\nLoyer mensuel : 600,000 TND\n", [14], "Administrative", "contrat"),
    ("garantie", f"BON DE GARANTIE\nArticle : perceuse modèle X20\nDate d'achat : {n_(D(-300))}\nGarantie jusqu'au {n_(D(13))}\n", [13], None, None),
    ("minutes", f"Minutes of the meeting\nPresent: Salma, Karim, Ines.\nKarim sends the report by {en(D(5))}.\nNext meeting: {en(D(9))} at 14:00 in room 2.\n", [5, 9], None, "minutes"),
    ("exam plan", "Planning des examens\n" + "".join(f"{n_(D(20 + i))} 09:00 {m} salle {i + 1}\n" for i, m in enumerate(["Algèbre", "Analyse", "Réseaux", "Compilation", "Probabilités", "Anglais"])), "calendar", None, "examens"),
    ("old letter", "Dear colleague,\nthe meeting of 3 March 2019 was a success. Thank you for coming.\n", [], None, None),
    ("recipe", "Lentil soup\nIngredients: 200 g lentils, 1 onion, 2 carrots, cumin.\nCook for 35 minutes. Serve with lemon.\n", [], None, "lentil"),
    ("cv", "Curriculum vitae\nSalma Example\nEducation: Master in Physics, 2018-2020\nExperience: Teacher, 2020-2024\nLanguages: Arabic, French, English\nSkills: Python, LaTeX\n", [], "Administrative", None),
    ("certificate", "ATTESTATION DE TRAVAIL\nNous soussignés, Société Exemple, attestons que Madame Ines Exemple travaille chez nous depuis le 1er mars 2021 en qualité d'ingénieure.\nFait à Exempleville, le 5 mai 2024.\n", [], None, "attestation"),
    ("bank", "RELEVÉ DE COMPTE\nBanque Exemple\nDate Libellé Débit Crédit\n02/03/2024 Retrait 100,000\n05/03/2024 Virement 1500,000\n09/03/2024 Carte 45,300\n11/03/2024 Carte 12,000\n12/03/2024 Carte 9,000\n", [], None, None),
    ("maths", "Série d'exercices n° 3\nExercice 1\nRésoudre dans R l'équation x² - 5x + 6 = 0.\nExercice 2\nCalculer la dérivée de f(x) = 3x² + 2x.\n", [], None, None),
    ("story", "The lighthouse\nOnce there was a keeper who counted the ships. He wrote their names in a blue book, every evening.\n", [], None, "lighthouse"),
    ("doc1", f"Université Exemple\nService des ressources humaines\nObjet : Réunion de coordination\nMadame, Monsieur,\nNous vous informons que la réunion de coordination aura lieu le {fr(D(8))} à 15h dans la salle du conseil.\nVotre présence est indispensable.\n", [8], "Administrative", "coordination"),
    ("invitation soutenance", f"Faculté Exemple\nVous êtes cordialement invités à la soutenance de thèse de Mme Ines Exemple\nle samedi {fr(D(11))} à 10h, amphi 3.\n", [11], None, None),
    ("wedding", f"Salma and Karim\nrequest the pleasure of your company\nat their wedding on {en(D(13))} at 6 pm\nExample Hall, Sampleville\n", [13], None, None),
    ("phone bill", f"Example Telecom\nMonthly statement\nAccount 5512\nAmount due: 35.500 TND\nPlease pay by {en(D(10))}\n", [10], None, None),
    ("assurance", f"ATTESTATION D'ASSURANCE AUTOMOBILE\nAssuré : Nizar Trabelsi\nVéhicule : modèle exemple\nValable du {n_(D(-350))} au {n_(D(14))}\n", [14], None, "assurance"),
    ("visite", f"CARNET DE VISITE TECHNIQUE\nProchaine visite : {n_(D(9))}\n", [9], None, None),
    ("library card", f"Municipal library\nBooks on loan: The blue lamp\nReturn date: {en(D(7))}\n", [7], None, None),
    ("hotel", f"Booking confirmation\nExample Hotel\nCheck-in: {en(D(6))} from 14:00\nCheck-out: {en(D(9))} before 11:00\nGuest: Nizar Trabelsi\n", [6, 9], None, None),
    ("موعد", f"مستشفى المثال\nموعدكم مع الطبيب يوم {ar(D(5))} على الساعة التاسعة صباحا\n", [5], None, None),
    ("devoir", f"Lycée Exemple\nDevoir maison n° 2 de mathématiques\nÀ rendre le {fr(D(6))}\nExercice 1\nRésoudre x² = 9.\nExercice 2\nCalculer 3/4 + 1/8.\n", [6], None, None),
    ("webinar", f"You are invited to our free webinar\nExample tools for teachers\n{en(D(12))}, 16:00\nJoin from any browser.\n", [12], None, None),
    ("history", f"The town was founded in 1881. On 12 May 1920 the bridge was opened. The museum opened on {en(D(-900))}.\n", [], None, None),
    ("paper note", "Call the plumber. Buy lemons, bread and olive oil.\n", [], None, None),
]
# what a person says to Warqa, and what has to happen: act, or act:part of the target
ASKS = [
    ("find the electricity bill", "find|ask|total"), ("où est ma facture d'électricité ?", "find|ask"), ("أين فاتورة الكهرباء؟", "find|ask"), ("open the train ticket", "open|find"), ("ouvre le contrat de location", "open|find"),
    ("what do I have to do this week?", "."), ("qu'est-ce que j'ai à faire demain ?", "."), ("ماذا عندي غدا؟", "."), ("what is on my calendar", "."), ("when is the exam of algebra", "."), ("quand est mon rendez-vous à l'hôpital ?", "."),
    ("remind me tomorrow at 9 to call the bank", "remind"), ("rappelle-moi dans 2 heures de sortir le pain", "remind"), ("ذكرني غدا على الساعة التاسعة بالاتصال بالبنك", "remind"), ("remind me on Friday to send the report", "remind"), ("rappelle moi vendredi prochain à 14h la réunion", "remind"), ("remind me every Monday to water the plants", "remind"),
    ("add the meeting on 12 May 2027 at 10 to my calendar", "."), ("ajoute la réunion du 12 mai 2027 à 10h au calendrier", "."), ("أضف اجتماع يوم 12 ماي 2027 إلى التقويم", "."),
    ("write an email to Karim about the delay", "email"), ("écris une lettre de motivation pour un poste d'enseignant", "."), ("اكتب رسالة إلى المدير لطلب يوم عطلة", "."), ("check this text: I has two dog", "."), ("corrige ce texte : les enfant joue", "."), ("translate this to French: good morning", "."), ("traduis en arabe : bonjour à tous", "."),
    ("summarise the contract", "."), ("résume le contrat de location", "."), ("لخص العقد", "."), ("make a quiz from the course", "."), ("fais un quiz sur la série d'exercices", "."),
    ("how much did I pay for electricity", "total|ask"), ("combien j'ai dépensé en 2024 ?", "total|ask"), ("كم دفعت للكهرباء؟", "total|ask"),
    ("draw an automaton for words ending with ab", "go:figure"), ("dessine un circuit avec une pile de 9 V et une lampe", "go:figure"), ("ارسم شجرة بحث بالقيم 5 3 8", "go:figure"),
    ("how do I make version B of an exam", "how"), ("comment faire une copie de sauvegarde", "how"), ("كيف أضيف مجلدا إلى المكتبة", "how"), ("how do I connect Gmail", "how"), ("comment enlever le fond d'une photo", "how"), ("how do I print the answers", "how"),
    ("convert the contract to Word", "."), ("convertis la facture en pdf", "."), ("change the language to French", "."), ("mets l'interface en arabe", "."), ("غير اللغة إلى الفرنسية", "."), ("show me the photos", "."), ("open the settings", "go"), ("ouvre le calendrier", "go"), ("افتح التقويم", "go"), ("go to mail", "go"),
    ("find duplicates", "."), ("trouve les doublons", "."), ("what fills my disk", "."), ("find files from last week", "."), ("les fichiers d'hier", "."), ("find papers about graph neural networks", "."), ("cherche des articles sur la détection de fraude", "."),
    ("hello", "hello"), ("bonjour", "hello"), ("مرحبا", "hello"), ("thank you", "."), ("merci", "."), ("شكرا", "."), ("what can you do?", "."), ("que sais-tu faire ?", "."), ("ماذا تستطيعين أن تفعلي؟", "."), ("what time is it", "."), ("quel jour sommes-nous", "."), ("undo", "."), ("annule", "."),
    ("whats on my calander", "."), ("remid me tomorow to pay the bill", "remind"), ("rapel moi demain 8h le dentiste", "remind"), ("i need the lamp invoice", "find|ask"), ("je cherche mon attestation de travail", "find"), ("أريد عقد الكراء", "find|ask|open"), ("any mail from Karim?", "."), ("ai-je reçu un mail de la banque ?", "."), ("do I have unread mails", "."),
    ("what does the contract say about the notice", "ask"), ("when does the contract end?", "ask|."), ("quand expire la garantie ?", "ask|."), ("متى تنتهي الضمانة؟", "."), ("who is present in the meeting", "ask"), ("explain Ohm's law", "ask"), ("explique la loi d'Ohm", "ask"), ("اشرح قانون أوم", "ask"),
    ("make it shorter", "."), ("plus court", "."), ("translate it to English", "."), ("make a powerpoint about circuits", "."), ("fais une présentation sur les automates", "."), ("merge the two pdfs", "."), ("fusionne ces deux pdf", "."), ("split this pdf", "."), ("compress the pdf", "."), ("scan a document", "."), ("take the tables out of the report", "."), ("extrais les tableaux du rapport", "."),
    ("delete the old letter", "."), ("supprime la vieille lettre", "."), ("rename this file", "."), ("move it to documents", "."), ("where did my file go", "."), ("back up my notes", "."), ("sauvegarde mes notes", "."), ("make the text bigger", "."), ("dark mode", "."), ("mode sombre", "."), ("turn on your voice", "."), ("parle", "."), ("stop talking", "."),
    ("open flowcraft", "go"), ("ouvre flowcraft", "go"), ("make a stencil", "."), ("fais un pochoir du logo", "."), ("draw a flowchart of a login", "."), ("dessine un organigramme", "."), ("remove the background of this photo", "."), ("read this photo", "."), ("lis cette image", "."), ("make a certificate for Ines", "."), ("fais une attestation pour Ines", "."), ("اعمل شهادة حضور", "."),
    ("next meeting?", "."), ("prochain examen", "."), ("am I free on Friday", "."), ("suis-je libre vendredi ?", "."), ("هل أنا متفرغ يوم الجمعة؟", "."), ("cancel the reminder", "."), ("supprime le rappel", "."), ("snooze", "."), ("good night", "."), ("bonne nuit", "."), ("help", "."), ("aide-moi", "."), ("ساعديني", "."), ("why is it slow", "."), ("pourquoi c'est lent", "."), ("update the program", "."), ("mets à jour", "."),
]


def write(folder: Path):
    for name, text, *_ in DOCS:
        (folder / f"{name}.txt").write_text(text, encoding="utf-8")


def papers(lib: Path) -> list[dict]:
    return json.loads((lib / "data/library.js").read_text(encoding="utf-8").split("=", 1)[1][:-1])["papers"]


def judge(lib: Path) -> tuple[int, int, list[str]]:
    """How many expectations hold: every date told that should be, no other one, the kind and the title."""
    from papershelf import agenda, remind
    of = json.loads((lib / "data/facts.js").read_text(encoding="utf-8").split("=", 1)[1][:-1])["of"]
    P = {p["file"][:-4]: p for p in papers(lib)}
    told = {}
    for r in remind.dates(lib):
        told.setdefault(r["book"], set()).add(r["day"])
    wait = {w["book"]: w for w in agenda.waiting(lib, of, {p["id"]: p for p in P.values()})}
    good, all_, miss = 0, 0, []

    def ok(c, t):
        nonlocal good, all_
        all_ += 1
        good += bool(c)
        if not c:
            miss.append(t)
    for name, text, days, kind, title in DOCS:
        p = P.get(name)
        ok(p, f"{name}: no book")
        if not p:
            continue
        a, got = wait.get(p["id"]), set(told.get(p["id"], ()))
        if a:
            got |= {e["from"] for e in agenda.of_book(lib, p["id"], "")["events"]}
        if days == "calendar":
            ok(a and a["n"] == 6, f"{name}: no calendar proposed")
        else:
            want = {D(x).isoformat() for x in days}
            ok(want <= got, f"{name}: not told {sorted(want - got)}, found in the text: {[x[:2] for x in of.get(p['id'], {}).get('dates', [])]}")
            ok(not {x for x in got - want if x >= T0.isoformat()} or name == "cfp", f"{name}: told too much {sorted(got - want)}")
        if kind:
            ok(p["kind"] == kind, f"{name}: kind {p['kind']} instead of {kind}")
        if title:
            ok(title.lower() in p["title"].lower(), f"{name}: title “{p['title']}”")
    return good, all_, miss


def ask() -> tuple[int, int, list[str]]:
    from papershelf import spirit
    good, miss = 0, []
    for say, want in ASKS:
        w = spirit.understand(say)
        got = (w or {}).get("act")
        a, _, to = want.partition(":")
        c = bool(got) if a == "." else got in a.split("|") and (not to or str((w or {}).get("to", "")).startswith(to))
        good += c
        if not c:
            miss.append(f"“{say}” → {str(w)[:110]}")
    return good, len(ASKS), miss


if __name__ == "__main__":
    import subprocess
    import tempfile
    t = Path(tempfile.mkdtemp())
    (t / "d").mkdir()
    write(t / "d")
    subprocess.run([sys.executable, "-m", "papershelf", "build", str(t / "d"), "-o", str(t / "l")], check=True, stdout=subprocess.DEVNULL)
    for f in (lambda: judge(t / "l"), ask):
        g, a, m = f()
        print(g, "of", a)
        for x in m:
            print("  ", x)
    if "kinds" in sys.argv:
        for p in papers(t / "l"):
            print(p["file"], "|", p["kind"], "|", p["title"][:60], "|", p.get("subject"))
