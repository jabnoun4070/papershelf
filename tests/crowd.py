"""An invented mailbox with known answers, to measure how well the address book reads what it has never seen. No person, number or company in it exists."""
import random

FIRST = {"fr": "Orlane Tiphaine Basile Anselme Côme Yoris Maëlle Loïc Gwenaëlle Rémi Solène Aurèle Élodie Zéphyrine Jean-Loup Marie-Ange".split(), "tn": "Skander Wided Slim Emna Khalil Ines Hatem Rym Moncef Olfa Zied Hajer Faten Chokri Mehdi Yosra".split(),
         "en": "Harriet Desmond Fiona Callum Imogen Rupert Tessa Alistair Nigel Philippa".split(), "eu": "Łukasz Željka İpek Søren Jürgen Åsa Čedomir Şule José Zoë Đorđe Núria".split(), "as": "Wei Haruka Minh Thu Jisoo Arjun Priyanka Xiaoming".split()}
LAST = {"fr": "Vastel Morlou Quirou Daravel Ornant Belcourt Le Goallec d'Arvor de Kermadec Saint-Prix Thévenaud".replace("Le Goallec", "Le_Goallec").replace("de Kermadec", "de_Kermadec").split(), "tn": "Ben_Romdhani Belhouane Trabsi Gharsouni Ben_Slama_Mokni Hamroudi Zouarhi El_Kefi Mejbrouk Chaabouti Ayachou".split(),
        "en": "Fernleigh Oakhurst Thistlewood McAllardyce O'Shaunessy Pembrooke-Hale Wrenfield Ashdowne".split(), "eu": "Kowalczewski Horvatinčić Yıldızoğlu Sørbråten Müllerhoff Öststrand Dvořáček García-Lópeztegui Şahinbaş".split(), "as": "Zhangwei Tanakamura Nguyenthi Parkjun Subramanyan Liqiang".split()}
AR = [("سلوى بن رمانة", "Saloua"), ("نبيل الزهراوي", "Nabil"), ("هالة المرجاني", "Hela"), ("رضوان القلال", "Radhouane"), ("ألفة بن مراد", "Olfa"), ("شكري العبيدي", "Chokri")]
POSTS = {"fr": ["Directeur", "Directrice des études", "Secrétaire général", "Chef de service", "Maître assistant", "Professeur des universités", "Ingénieure de recherche", "Responsable commerciale", "Doctorante", "Cheffe de projet", "Assistante de direction", "Gérant", "Technicien de laboratoire", "Chargée de mission", "Comptable"],
         "en": ["Associate Professor", "Head of Marketing", "Senior Software Engineer", "Managing Director", "Research Fellow", "Editor-in-Chief", "PhD Candidate", "Project Manager", "Account Manager", "Lecturer in Botany", "Chief Technology Officer", "HR Business Partner", "Postdoctoral Researcher", "Partnerships Lead", "Data Scientist"],
         "ar": ["مدير", "رئيس مصلحة", "كاتب عام", "أستاذ محاضر", "منسق"]}
ORGS = {"fr": ["Institut Supérieur des Mousses de Belle Rive", "Faculté des Lichens de Port-Clair", "Université de Belle Rive", "École Nationale des Toits", "Verdex SARL", "Clinique du Val Fleuri", "Société des Eaux de Port-Clair", "Lycée des Tilleuls"], "en": ["University of Greenhaven", "Mossworks Ltd", "Oakhurst Press", "Fernleigh Institute of Technology", "Lantern Labs", "Greenhaven General Hospital", "Thistle & Sons LLC"], "ar": ["جامعة النخيل", "المعهد العالي للنخيل", "شركة الواحة"]}
rnd = random.Random(7)


def digits(n):
    return "".join(rnd.choice("0123456789") for _ in range(n))


def tel(k):
    """(as it is written, its last figures)"""
    if k == "tn":
        d = rnd.choice("2579") + digits(7)
        return rnd.choice([d, f"{d[:2]} {d[2:5]} {d[5:]}", f"+216 {d[:2]} {d[2:5]} {d[5:]}", f"(+216) {d[:2]}.{d[2:5]}.{d[5:]}", f"00216{d}", f"+216{d}", f"{d[:2]}-{d[2:5]}-{d[5:]}", f"216 {d}"]), d
    if k == "fr":
        d = rnd.choice("1234567") + digits(8)
        g = f"{d[0]} {d[1:3]} {d[3:5]} {d[5:7]} {d[7:]}"
        return rnd.choice([f"0{d[0]}{d[1:]}", "0" + g, "+33 " + g, f"+33 (0){g}", "0" + g.replace(" ", ".")]), d[-8:]
    d = rnd.choice("23456789") + digits(9)
    return rnd.choice([f"+44 {d[:4]} {d[4:]}", f"+44 (0){d[:4]} {d[4:7]} {d[7:]}", f"+1 ({d[:3]}) {d[3:6]}-{d[6:]}", f"+1-{d[:3]}-{d[3:6]}-{d[6:]}", f"+49 {d[:3]} {d[3:]}"]), d[-8:]


def person(k=None):
    k = k or rnd.choice(["fr", "fr", "tn", "tn", "tn", "en", "en", "eu", "as"])
    a, b = rnd.choice(FIRST[k]), rnd.choice(LAST[k]).replace("_", " ")
    lang = "fr" if k in ("fr", "tn") else "en"
    p = {"first": a, "last": b, "name": f"{a} {b}", "lang": lang, "post": rnd.choice(POSTS[lang]), "org": rnd.choice(ORGS[lang])}
    p["tel"], p["tail"] = tel("tn" if k == "tn" else "fr" if k == "fr" else "en")
    import unicodedata
    plain = lambda s: "".join(c for c in unicodedata.normalize("NFKD", s.replace("Ł", "L").replace("ł", "l").replace("ø", "o").replace("Đ", "D").replace("đ", "d").replace("ı", "i")) if c.isascii() and c.isalnum()).lower()
    p["mail"] = f"{plain(a)}.{plain(b)}@{plain(p['org'])[:14]}.example"
    return p


T = {"fr": ("Tél", "Mob", "Fax", ["Cordialement,", "Bien cordialement", "Bien à vous,", "Respectueusement", "Merci d'avance,"]), "en": ("Phone", "M", "Fax", ["Best regards,", "Kind regards", "Thanks,", "Sincerely,", "Cheers,"])}
STYLES = {      # each gives the lines of a signature, and what a reader could know from it
    "stack": lambda p, t: ([p["name"], p["post"], p["org"], f"{t[0]}: {p['tel']}"], "npot"),
    "caps": lambda p, t: ([f"{p['first']} {p['last'].upper()}", p["post"], p["org"], f"{t[0]} : {p['tel']}"], "npot"),
    "all caps": lambda p, t: ([p["name"].upper(), p["post"], p["org"], p["tel"]], "npot"),
    "family first": lambda p, t: ([f"{p['last'].upper()} {p['first']}", p["post"], p["org"], f"{t[1]}. {p['tel']}"], "npot"),
    "bars": lambda p, t: ([f"{p['name']} | {p['post']} | {p['org']}", f"{t[0][0]}: {p['tel']} | {p['mail']}"], "npot"),
    "comma": lambda p, t: ([f"{p['name']}, {p['post']}", p["org"], f"{t[0]}. {p['tel']}"], "npot"),
    "post at place": lambda p, t: ([p["name"], f"{p['post']} {'à' if p['lang'] == 'fr' else 'at'} {p['org']}", f"{t[0]} {p['tel']}"], "npot"),
    "one post line": lambda p, t: ([p["name"], f"{p['post']}, {p['org']}", f"{t[0]}:{p['tel']}"], "npot"),
    "gaps": lambda p, t: ([p["name"], "", p["post"], "", p["org"], "", f"{t[0]} : {p['tel']}"], "npot"),
    "title": lambda p, t: ([("Pr. " if p["lang"] == "fr" else "Dr ") + p["name"], p["post"], p["org"], f"{t[0]}: {p['tel']}"], "npot"),
    "degree": lambda p, t: ([p["name"] + ", PhD", p["post"], p["org"], f"{t[0]}: {p['tel']}"], "npot"),
    "post above": lambda p, t: ([p["post"], p["name"], p["org"], f"{t[0]}: {p['tel']}"], "npot"),
    "place above": lambda p, t: ([p["org"], p["name"], p["post"], f"{t[0]}: {p['tel']}"], "npot"),
    "two numbers": lambda p, t: ([p["name"], p["post"], p["org"], f"{t[0]}: {p['tel']} / {t[2]}: {tel('tn')[0]}"], "npot"),
    "small": lambda p, t: ([p["name"].lower(), p["post"].lower(), f"{p['tel']}"], "npt"),
    "stars": lambda p, t: ([f"*{p['name']}*", f"*{p['post']}*", f"_{p['org']}_", f"*{t[0]}:* {p['tel']}"], "npot"),
    "motto": lambda p, t: ([p["name"], p["post"], p["org"], f"{t[0]}: {p['tel']}", "Think before you print this mail", "This message and its attachments may contain confidential information. If you are not the intended recipient, call 0800 111 222 333."], "npot"),
    "link": lambda p, t: ([p["name"], p["post"], p["org"], f"{t[0]}: {p['tel']}", f"https://www.linkedin.com/in/{p['mail'].split('@')[0].replace('.', '-')}", "www.example.org"], "npots"),
    "name only": lambda p, t: ([p["name"]], "n"),
    "first name": lambda p, t: ([p["first"]], "n"),
    "phone only": lambda p, t: ([p["first"], p["tel"]], "nt"),
}
BODIES = ["Bonjour,\nVeuillez trouver ci-joint le rapport du projet.\nLa réunion aura lieu le 12/05/2031 à 14h30, salle 204.", "Hello,\nThe order 48201377 left on 2031-05-12. Tracking: 1Z999AA10123456784.\nThe price is 1 250 000 TND.", "Dear all,\nJoin Zoom Meeting\nhttps://zoom.example/j/81234567890\nMeeting ID: 812 3456 7890\nPasscode: 482913\nOne tap mobile\n+16465588656,,81234567890# US",
          "Bonjour,\nRIB : 08 006 0123456789012 34\nIBAN TN59 0800 6012 3456 7890 1234\nMontant : 12 500,000 DT\nFacture n° 20310455", "Hi,\nISBN 978-3-16-148410-0, doi 10.1234/abcd.5678901.\nSee also arXiv 2103.08637.", "Bonjour Madame,\nLes étudiants convoqués : \nAhlem Trabouni 07654321\nSami Kefrouni 08765432\nMerci de confirmer.",
          "Hello,\nMary Fernwood told me that Peter Oakley is on leave.\nPlease Call The Office Tomorrow\nNew York City Marathon\nLe Petit Prince", "السلام عليكم\nيرجى الاطلاع على الوثيقة المصاحبة قبل يوم 12 ماي 2031."]
NOISE = [      # (sender, address, subject, text): nothing here is somebody worth keeping
    ("PayPaI Security", "alert@paypa1-secure.example", "Your account is suspended", "Your account has been suspended. Verify your account within 24 hours.\nJames Whitmore\nSecurity Manager\nPhone: +1 (888) 555-0199"),
    ("Dr. Lottery", "winner@free-prize.example", "You have won", "You have won 5 000 000 USD. Contact our agent\nBarrister Edmund Pike\nAttorney at Law\nWhatsApp: +44 7700 900999\nAct now, final notice"),
    ("Global Journal of Everything", "editor@gje-journals.example", "Call for papers: publish your paper in 7 days", "Dear Author,\nWe are pleased to invite you to submit your valuable manuscript. Low publication fee, 50% off this week.\nKate Winslowe\nManaging Editor\nGlobal Journal of Everything\nTel: +1 302 555 0147\nUnsubscribe"),
    ("SEO Boost", "sales@seo-boost.example", "Rank first on Google", "Hi there,\nWe offer SEO services, special price, 40% discount.\nMike Turnbull\nSales Executive\nSEO Boost LLC\nCall me: +1-202-555-0188"),
    ("Mega Shop", "news@megashop.example", "Soldes -50%", "Profitez de nos offres ! Livraison gratuite.\nService client : 71 000 111\nMega Shop SARL, 12 rue du Marché, 1001 Port-Clair\nSe désabonner"),
    ("LinkedIn", "messages-noreply@linkedin.example", "Rupert Ashdowne sent you a message", "Rupert Ashdowne\nCEO at Unknown Ventures\nView message\nUnsubscribe"),
    ("GitHub", "notifications@github.example", "[repo] Run failed", "Run failed: tests\nView workflow run\n12345678"),
]


def sign(p, style):
    t = T[p["lang"]]
    lines, knows = STYLES[style](p, t)
    return "\n".join([rnd.choice(BODIES), "", rnd.choice(t[3]), *([""] if rnd.random() < .5 else []), *lines]), knows


# ---------- a second crowd: other trades, places, languages and ways to sign. It measures whether the logic holds, not whether it was fitted ----------
FIRST2 = {"fr": "Capucine Thibault Océane Gaspard Noémie Fulbert Sidonie Ambroise".split(), "tn": "Aymen Sirine Wassim Dorsaf Ghazi Nesrine Lotfi Manel Abdelhak Fatma_Zohra".split(), "en": "Winifred Barnaby Georgina Leopold Millicent Jasper".split(), "de": "Annegret Wolfram Heidrun Lorenz Friederike".split(), "es": "Íñigo Begoña Ximena Gonzalo Rocío".split(), "it": "Fiammetta Ludovico Ottavia Gianluigi".split()}
LAST2 = {"fr": "Roquebrune Lamarzelle Pontgibaud Desfontaines L'Hermite".split(), "tn": "Boughattas Jlassi Mzoughi Ben_Haj_Yahia Khadhraoui Abdelmoula Sassi_Triki Zghal".split(), "en": "Copperfield Hollingbury Marchbanks Trevithick Whitcombe".split(), "de": "Baumgärtel Schwarzkopff Lindqvist-Maier von_Hagenau Großkreutz".split(), "es": "Echeverría Montalbán_Ruiz Villalobos Zubizarreta".split(), "it": "Castagnola Bentivoglio De_Santis D'Angelantonio".split()}
POSTS2 = {"fr": ["Avocat au barreau de Port-Clair", "Infirmière cadre", "Vice-doyenne chargée de la recherche", "Administrateur des ventes", "Agent comptable", "Coordinatrice pédagogique", "Adjoint au maire", "Conservateur de musée", "Directeur général délégué", "Chargé de clientèle", "Conseillère d'orientation", "Médecin généraliste", "Maître de conférences HDR", "Délégué régional", "Greffière"],
          "en": ["Deputy Head of School", "Finance Officer", "Principal Investigator", "Vice President, Sales", "Customer Success Manager", "Legal Counsel", "Registrar", "Student Recruitment Coordinator", "Co-founder & CEO", "Visiting Professor", "Lab Technician", "Admissions Tutor", "Executive Assistant to the Dean", "Warehouse Supervisor", "Clinical Psychologist"]}
ORGS2 = {"fr": ["Cabinet Roquebrune & Associés", "Hôpital Sainte-Aldegonde", "Mairie de Port-Clair", "ISTB", "Musée des Beaux Lichens", "Groupe Tramontane", "Faculté de Médecine de Haute-Rive", "Agence Bleu Nuit", "Pharmacie du Port", "Banque Mutuelle du Levant"], "en": ["Whitcombe Grammar School", "Harbourlight Foundation", "Quillfeather Inc.", "Royal Institute of Tides", "Bluebell Clinic", "Northmoor City Council", "Kestrel Robotics", "The Marchbanks Trust", "Zubi Travel", "Department of Oceanography, Eastmere College"]}


def plain(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", t.replace("ß", "ss")) if c.isascii() and (c.isalnum() or c in "@.-"))


def person2():
    k = rnd.choice(["fr", "tn", "tn", "en", "de", "es", "it"])
    a, b = rnd.choice(FIRST2[k]).replace("_", " "), rnd.choice(LAST2[k]).replace("_", " ")
    lang = "fr" if k in ("fr", "tn") else "en"
    p = {"first": a, "last": b, "name": f"{a} {b}", "lang": lang, "post": rnd.choice(POSTS2[lang]), "org": rnd.choice(ORGS2[lang])}
    p["tel"], p["tail"] = tel("tn" if k == "tn" else "fr" if k == "fr" else "en")
    p["mail"] = rnd.choice([a[0].lower() + b.split()[-1].lower() + "@gmail.com", "contact@kestrel.example", f"{b.split()[-1].lower()}@{'work'}.example"]).replace("'", "")
    p["mail"] = plain(p["mail"])
    return p


F2 = lambda p, fr, en: fr if p["lang"] == "fr" else en
STYLES2 = {
    "labelled": lambda p: ([f"{F2(p, 'Nom', 'Name')} : {p['name']}", f"{F2(p, 'Fonction', 'Title')} : {p['post']}", f"{F2(p, 'Établissement', 'Company')} : {p['org']}", f"{F2(p, 'GSM', 'Cell')} : {p['tel']}"], "npot"),
    "dots": lambda p: ([p["name"], f"{p['post']} • {p['org']}", f"{p['tel']} • {p['mail']}"], "npot"),
    "dash": lambda p: ([f"{p['name']} – {p['post']}", f"{p['org']} – {p['tel']}"], "npot"),
    "with address": lambda p: ([p["name"], p["post"], p["org"], F2(p, "14, rue des Lichens, 5000 Port-Clair", "14 Lichen Street, Eastmere EM1 4QT"), f"{F2(p, 'Tél. bureau', 'Direct')} : {p['tel']}", "www.example.org"], "npot"),
    "mail first": lambda p: ([p["name"], p["mail"], p["tel"], p["post"], p["org"]], "npot"),
    "two posts": lambda p: ([p["name"], p["post"], F2(p, "Membre du comité de rédaction", "Member of the Editorial Board"), p["org"], f"{F2(p, 'Portable', 'Mobile')} {p['tel']}"], "npot"),
    "mrs": lambda p: ([F2(p, "Mme ", "Mrs. ") + p["name"], p["post"], p["org"], f"☎ {p['tel']}", "✉ " + p["mail"]], "npot"),
    "table": lambda p: ([f"<table><tr><td><img src='x'></td><td><b>{p['name']}</b><br><i>{p['post']}</i><br>{p['org'].replace('&', '&amp;')}</td></tr><tr><td colspan=2>T. {p['tel']} &nbsp;|&nbsp; <a href='https://www.linkedin.com/in/x-y'>LinkedIn</a></td></tr></table>"], "npot"),
    "spans": lambda p: ([f"<div><span>{p['name']}</span></div><div><span>{p['post']},</span> <span>{p['org'].replace('&', '&amp;')}</span></div><div>{F2(p, 'Tél', 'Tel')}: <a href='tel:1'>{p['tel']}</a></div>"], "npot"),
    "iphone": lambda p: ([p["name"], F2(p, "Envoyé de mon iPhone", "Sent from my iPhone")], "n"),
    "quote": lambda p: ([p["name"], p["post"], p["org"], p["tel"], "“" + F2(p, "Le savoir est la seule matière qui s'accroît quand on la partage.", "The best way to predict the future is to invent it.") + "”"], "npot"),
}


def sign2(p, style):
    lines, knows = STYLES2[style](p)
    if "<" in lines[0]:
        from papershelf import sorter
        return sorter.words_of("<p>" + rnd.choice(BODIES).replace("\n", "<br>") + f"</p><p>{rnd.choice(T[p['lang']][3])}</p>" + lines[0])[0], knows
    return "\n".join([rnd.choice(BODIES), "", rnd.choice(T[p["lang"]][3]), "", *lines]), knows


# ---------- a third crowd, written when the reading was finished and measured before anything was changed for it ----------
FIRST3 = {"fr": "Hippolyte Clémence Augustin Bérénice Théophile Garance Marc-Antoine Éloïse".split(), "tn": "Bilel Ghofrane Nizar Sameh Houcine Rahma Tarek Cyrine Mohamed_Amine Hayet".split(), "en": "Beatrix Cornelius Dorothy Everett Francesca Humphrey Isolde".split(), "nl": "Willemijn Joost Saskia Pieter-Jan".split(), "pt": "Inês Gonçalo Beatriz Tomás".split(), "tr": "Çağla Gökhan Ümit Büşra".split(), "in": "Ananya Raghav Kavitha Suresh".split()}
LAST3 = {"fr": "Chantereau Du_Plessis Marivaudin Saint-Amour Delafontaine Ravenel".split(), "tn": "Ben_Achour_Trabelsi Ouertani Chelbi El_Mokhtar Riahi Bouzaiene Hadj_Kacem Mhiri".split(), "en": "Applegarth Butterworth Cavendish-Lowe Drinkwater Fairweather Greaves".split(), "nl": "van_der_Meulen de_Vriesman Hoogenboom".split(), "pt": "Carvalhal Figueiredo_Lopes Teixeirense".split(), "tr": "Karadağlı Özdemirci Yılmazer".split(), "in": "Venkataraghavan Chatterjea Mukhopadhya".split()}
POSTS3 = {"fr": ["Vétérinaire", "Chargé de communication", "Directrice du département Informatique", "Responsable qualité et environnement", "Architecte DPLG", "Pharmacien", "Coordinateur du master recherche", "Assistante sociale", "Gestionnaire de scolarité", "Commissaire aux comptes", "Rédactrice en chef", "Notaire", "Traductrice assermentée", "Psychomotricienne", "Attaché de presse", "Kinésithérapeute", "Chef du département Mathématiques", "Bibliothécaire"],
          "en": ["Reader in Medieval History", "Senior Lecturer", "Chief Operating Officer", "Procurement Specialist", "Veterinary Surgeon", "Programme Manager", "Assistant Professor of Physics", "Head Librarian", "Recruitment Consultant", "Structural Engineer", "Policy Adviser", "Graduate Teaching Assistant", "Museum Curator", "UX Designer", "Quality Assurance Lead", "Conference Secretary"]}
ORGS3 = {"fr": ["Office National des Fontaines", "Polyclinique Les Oliviers Bleus", "Institut Préparatoire aux Études Marines de Haute-Rive", "Laboratoire LARIM", "Imprimerie du Phare", "Chambre de Commerce de Port-Clair", "Étude Chantereau-Ravenel", "ENSIT Belle Rive", "Hôtel des Trois Lunes", "Association Mer et Mémoire"], "en": ["Drinkwater College", "The Old Mill Theatre", "Fairweather Logistics GmbH", "Norland Museum of Clocks", "City of Westmarsh", "Institute for Tidal Studies", "Bramble & Finch", "Centre for Applied Lichenology, University of Westmarsh", "Silverbirch Software", "Eastmere Veterinary Practice"]}
AR3 = [("منى الشلبي", "أستاذة مساعدة", "كلية العلوم بالنخيل"), ("بلال الرياحي", "رئيس قسم الإعلامية", "المعهد العالي للدراسات البحرية"), ("حياة المهيري", "كاتبة", "بلدية الواحة"), ("طارق الورتاني", "مدير الدراسات", "المدرسة الوطنية للمراكب"), ("رحمة بن عاشور", "مهندسة", "ديوان العيون")]


def person3():
    k = rnd.choice(["fr", "fr", "tn", "tn", "tn", "en", "en", "nl", "pt", "tr", "in", "ar"])
    if k == "ar":
        name, post, org = rnd.choice(AR3)
        p = {"first": name.split()[0], "last": " ".join(name.split()[1:]), "name": name, "lang": "ar", "post": post, "org": org, "mail": f"u{digits(4)}@{rnd.choice(['gmail.com', 'nakhil.example'])}"}
    else:
        a, b = rnd.choice(FIRST3[k]).replace("_", " "), rnd.choice(LAST3[k]).replace("_", " ")
        lang = "fr" if k in ("fr", "tn") else "en"
        p = {"first": a, "last": b, "name": f"{a} {b}", "lang": lang, "post": rnd.choice(POSTS3[lang]), "org": rnd.choice(ORGS3[lang])}
        x, y = plain(a.replace("ı", "i").replace(" ", "")).lower(), plain(b.replace("ı", "i").replace(" ", "")).lower()
        p["mail"] = rnd.choice([f"{x}.{y}@{plain(p['org'].replace(' ', ''))[:12].lower()}.example", f"{y}{digits(2)}@gmail.com", f"{x[0]}{y}@yahoo.example"])
    p["tel"], p["tail"] = tel("tn" if k in ("tn", "ar") else "fr" if k == "fr" else "en")
    return p


L3 = lambda p, fr, en, ar: {"fr": fr, "en": en, "ar": ar}[p["lang"]]
STYLES3 = {
    "plain": lambda p: ([p["name"], p["post"], p["org"], p["tel"]], "npot"),
    "of the place": lambda p: ([p["name"], L3(p, f"{p['post']} - {p['org']}", f"{p['post']} - {p['org']}", f"{p['post']} - {p['org']}"), L3(p, "Tel ", "Tel ", "الهاتف ") + p["tel"]], "npot"),
    "post, comma, place in brackets": lambda p: ([p["name"], f"{p['post']} ({p['org']})", f"{L3(p, 'Tél.', 'Tel.', 'هاتف')}: {p['tel']}"], "npot"),
    "whatsapp": lambda p: ([p["name"], p["post"], p["org"], f"{L3(p, 'Tél/WhatsApp', 'Phone/WhatsApp', 'هاتف/واتساب')} : {p['tel']}"], "npot"),
    "extension": lambda p: ([p["name"], p["post"], p["org"], f"{L3(p, 'Standard', 'Switchboard', 'الهاتف')} : {p['tel']} ({L3(p, 'poste', 'ext.', 'فرع')} 214)"], "npot"),
    "stars and lines": lambda p: (["-- ", "=" * 24, p["name"], p["post"], p["org"], f"Mob.: {p['tel']}", "=" * 24], "npot"),
    "slashes": lambda p: ([f"{p['name']} / {p['post']} / {p['org']} / {p['tel']}"], "npot"),
    "place, then the town": lambda p: ([p["name"], p["post"], p["org"], L3(p, "Port-Clair, Tunisie", "Westmarsh, UK", "النخيل"), f"{L3(p, 'Portable', 'Cell phone', 'الجوال')} : {p['tel']}"], "npot"),
    "a wish below": lambda p: ([p["name"], p["post"], p["org"], f"T {p['tel']}", L3(p, "Joyeuses fêtes et bonne année 2031 !", "Season's greetings and a happy new year!", "كل عام وأنتم بخير")], "npot"),
    "an answer above an older mail": lambda p: ([p["name"], p["post"], p["org"], p["tel"], "", L3(p, "Le lun. 5 mai 2031 à 10:02, Paul Vermeersch <paul@vermeersch.example> a écrit :", "On Mon, 5 May 2031 at 10:02, Paul Vermeersch <paul@vermeersch.example> wrote:", "في الاثنين، 5 مايو 2031 كتب Paul Vermeersch <paul@vermeersch.example>:"), "> Bonjour", "> Paul Vermeersch", "> Directeur commercial", "> Tel: +32 470 11 22 33"], "npot"),
    "initial": lambda p: ([f"{p['first'][0]}. {p['last']}", p["post"], p["org"], p["tel"]], "pot"),
    "nothing": lambda p: ([], "n"),
}


def sign3(p, style):
    lines, knows = STYLES3[style](p)
    bye = {"fr": ["Cordialement.", "Bonne journée,", "Salutations distinguées", "Amicalement,", "Très cordialement"], "en": ["Best,", "Many thanks", "Warm regards,", "All the best,", "Yours sincerely,"], "ar": ["مع التحية", "تحياتي", "والسلام", "مع فائق الاحترام والتقدير"]}[p["lang"]]
    return "\n".join([rnd.choice(BODIES), "", rnd.choice(bye), *([""] if rnd.random() < .5 else []), *lines]), knows


# ---------- a fourth crowd: only new names, trades and houses, in all the ways of signing above. Its first measure, before any repair: names 98.3, numbers 98.6, posts 97.5, places 97.8 in a hundred ----------
PEOPLE4 = {"fr": ("Firmin Ondine Achille Philomène Cyprien Apolline".split(), "Barjavelle Montferrand Le_Bihannic d'Estournel Quénard Vauquelin".split()), "tn": ("Seifeddine Mayssa Oussama Khaoula Ridha Abir Mohamed_Ali Sonia".split(), "Ferjani Ben_Youssef_Karoui Dridi Louati El_Ghoul Mansouri Belhaj_Salah Tlili".split()),
           "en": ("Prudence Alasdair Gwendolyn Mortimer Rosalind".split(), "Birtwistle Ogilvie-Grant Featherstone Penhaligon Sowerby".split()), "pl": ("Agnieszka Zbigniew Małgorzata".split(), "Wiśniowiecki Brzęczyszczyk Szczepańska".split()), "sv": ("Björn Astrid Håkan".split(), "Söderlundh Ekström-Berg".split()), "kr": ("Minjun Seo-yeon Jihoon".split(), "Kangsoo Paekmin".split())}
POSTS4 = {"fr": ["Opticien", "Directeur des ressources humaines", "Maître de conférences", "Chef de cuisine", "Conducteur de travaux", "Secrétaire médicale", "Ingénieur d'affaires", "Présidente", "Chargée de recrutement", "Post-doctorant", "Magasinier", "Archiviste", "Orthophoniste", "Vice-président", "Cardiologue", "Animatrice"],
          "en": ["Senior Research Associate", "Payroll Clerk", "Dean of Students", "Marketing Intern", "Chief Financial Officer", "Civil Engineer", "Associate Editor", "Tour Guide", "Emeritus Professor", "Network Administrator", "Events Coordinator", "Teaching Fellow", "Solicitor", "Product Owner", "Head Nurse"]}
ORGS4 = {"fr": ["École Supérieure des Sables", "Cabinet Vauquelin", "Institut National des Marées", "Centre Hospitalier du Cap Bleu", "Les Jardins de Sélène", "Société Nationale des Phares", "Faculté des Lettres de Belle Rive", "Brasserie du Vieux Pont", "SOTUMAR", "Université des Deux Rives"], "en": ["Penhaligon University", "Sowerby Institute", "Harrow Hill Primary School", "Northern Lights Energy Ltd", "Featherstone & Partners", "Kelpie Games", "Royal Lichen Society", "Greywater Bank", "International Moss Union", "Tidewater Press"]}


def person4():
    k = rnd.choice(["fr", "tn", "tn", "tn", "en", "en", "pl", "sv", "kr"])
    a, b = (rnd.choice(x).replace("_", " ") for x in PEOPLE4[k])
    lang = "fr" if k in ("fr", "tn") else "en"
    p = {"first": a, "last": b, "name": f"{a} {b}", "lang": lang, "post": rnd.choice(POSTS4[lang]), "org": rnd.choice(ORGS4[lang])}
    x, y = (plain(z.replace("ł", "l").replace(" ", "")).lower() for z in (a, b))
    p["mail"] = rnd.choice([f"{x}.{y}@{plain(p['org'].replace(' ', ''))[:12].lower()}.example", f"{y}{digits(2)}@gmail.com", f"{x[0]}{y}@yahoo.example"])
    p["tel"], p["tail"] = tel("tn" if k == "tn" else "fr" if k == "fr" else "en")
    return p


def sign4(p, style):
    return next(f for s, f in ((STYLES, sign), (STYLES2, sign2), (STYLES3, sign3)) if style in s)(p, style)
