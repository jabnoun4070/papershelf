"""The address book that fills itself. Every person, number, school and company here is invented."""
import imaplib
import json

import pytest
from fake_mail import Server, mail

from papershelf import contacts as C
from papershelf import folk as F, folkask as Q
from papershelf import post, vault
from papershelf.spirit import _flat

ME = "Nora Vale <nora@gmail.com>"
E = lambda e, f, a=None: e
one = lambda rows, name: next(r for r in rows if r.get("name") == name or r.get("house") == name)
read = lambda text, name="", addr="", kind="work", too=(): C.of_mail({"name": name, "addr": addr, "text": text, "kind": kind, "too": too}, {"nora@gmail.com"})


# ---------- numbers ----------
@pytest.mark.parametrize("line,tel,fax", [
    ("Tél: 70111222", ["70 111 222"], []), ("Tel : 00(216)70111222", ["+216 70 111 222"], []), ("21670111222", ["+216 70 111 222"], []), ("Tél. : 216 70 111.222/ 225 – Fax : 216 70 111.333", ["+216 70 111 222", "+216 70 111 225"], ["+216 70 111 333"]),
    ("T: +44 1632 960 000", ["+44 1632 960 000"], []), ("الهاتف : 70 111 222", ["70 111 222"], []), ("الهاتف: 111-222 70 (216)", ["+216 70 111 222"], []), ("Fax: 70 111 333", [], ["70 111 333"]), ("06 12 34 56 78", ["06 12 34 56 78"], []),
    ("Année universitaire 2030-2031", [], []), ("Le 12/05/2031", [], []), ("20310512", [], []), ("CIN 07123456", [], []), ("Grant 12345678 was given to the authors of this long sentence in spring", [], []), ("https://x.org/70111222", [], []), ("a70111222@x.org", [], [])])
def test_numbers(line, tel, fax):
    assert C.phones(line) == (tel, fax)


# ---------- mails ----------
def test_a_signature():
    r = one(read("Bonjour,\nVoici la liste.\n\n--\nOrlane Vastel\nSecrétaire générale à l'institut supérieur des mousses et des toits de Belle Rive\nTél: 70111222\nFax: 70111333", "vastel orlane", "o.vastel@gmail.com"), "Orlane Vastel")
    assert r["post"] == "Secrétaire générale" and r["org"].startswith("institut supérieur des mousses") and r["phones"] == ["70 111 222"] and r["fax"] == ["70 111 333"] and r["mails"] == ["o.vastel@gmail.com"] and r["own"]


def test_the_company_stands_only_at_the_foot():
    rows = read("We learned from it.\n\nYoris Belou\nChief Publishing Officer\n\nThis message was sent to nora@gmail.com due to your submission.\nGreen Leaf Verlag GmbH, Lindenplatz 3, 14197 Berlin, Germany\nPhone: +49 30 1234567", "Green Leaf", "noreply@greenleaf.example", "subscription")
    who = one(rows, "Yoris Belou")
    assert who["post"] == "Chief Publishing Officer" and who["org"] == "Green Leaf Verlag GmbH"
    h = one(rows, "Green Leaf Verlag GmbH")
    assert h["phones"] == ["+49 30 1234567"] and "14197 Berlin" in h["street"] and "nora@gmail.com" not in json.dumps(rows)


def test_two_people_share_one_title():
    rows = read("See you in spring.\n\nBest regards,\nYoris Van Belou · Tiphaine Morlou\nMOSS 2031 General Chairs", "MOSS", "moss@conf.example")
    assert {r["name"] for r in rows if r.get("post") == "MOSS 2031 General Chairs"} == {"Yoris Van Belou", "Tiphaine Morlou"}


FORWARD = """

---------- Forwarded message ---------
De: Anselme Ben Quirou <quirou@gmail.com>
à: secretariat.mo <secretariat.mo@belle-rive.example>
Envoyé: vendredi 11 mai 2031 00:10
Sujet : Fwd: Concours

Professeur Anselme Ben Quirou
Directeur de l'école doctorale Mousses et
Techniques des Toits EDMT
Laboratoire de Recherche Lichens, Pierres
et Applications LPLab LR99ES16
21670111444

---------- Forwarded message ---------
De : DARAVEL, Côme <come.daravel@pierre.example>
Date: jeu. 10 mai 2031, 11:04
Subject: Concours
To: Anselme Ben Quirou <quirou@gmail.com>

Bonjour,
Ci-joint le texte.
Crd,
Côme Daravel
"""


def test_the_mails_inside_a_forwarded_mail():
    rows = read(FORWARD, "secretariat.mo", "secretariat.mo@belle-rive.example")
    q = one(rows, "Anselme Ben Quirou")
    assert q["post"] == "Directeur" and q["unit"] == "école doctorale Mousses et Techniques des Toits EDMT; Laboratoire de Recherche Lichens, Pierres et Applications LPLab LR99ES16" and q["phones"] == ["+216 70 111 444"] and q["mails"] == ["quirou@gmail.com"]
    assert one(rows, "Côme DARAVEL")["mails"] == ["come.daravel@pierre.example"]


def test_a_service_in_an_arabic_mail_and_a_box_for_information():
    r = one(read("مساء الخير\nمع فائق التقدير\n\n\nTiphaine BEN MORLOU ORNANT\nService des ressources humaines:cadre enseignant et personnel\nISMT", "Tiphaine Morlou", "t.morlou@ismt.example"), "Tiphaine BEN MORLOU ORNANT")
    assert r["org"] == "ISMT" and r["unit"].startswith("Service des ressources humaines") and r["mails"] == ["t.morlou@ismt.example"]
    rows = read("Pour toute information, vous pouvez contacter les responsables :\nProf. Basile ORNANT : 70111555\nDr. Côme DARAVEL : 70111666\n\nCordialement,\nBureau Qualité ISMT", "Bureau Qualité ISMT", "qualite@ismt.example")
    assert one(rows, "Basile ORNANT")["phones"] == ["70 111 555"] and one(rows, "Côme DARAVEL")["unit"] == "Bureau Qualité ISMT" and one(rows, "Côme DARAVEL")["post"] == "Responsable"
    assert one(rows, "Bureau Qualité ISMT")["mails"] == ["qualite@ismt.example"]


def test_a_line_with_bars_in_an_answer_and_no_invented_names():
    rows = read("Merci, je confirme.\nBest Regards\nYoris\n+216 70 111 777\n\nOn Mon, 4 Jan 2031 at 10:00, Sarah Leaf <sarah@press.example> wrote:\n> Dear Yoris,\n> Sarah Leaf | Senior Editor | Oxbow University Press\n> T: +44 1632 960 000", "Yoris Belou", "yoris@x.example", too=[["Orlane Vastel", "orlane@x.example"]])
    assert one(rows, "Yoris Belou")["phones"] == ["+216 70 111 777"] and one(rows, "Sarah Leaf")["post"] == "Senior Editor" and one(rows, "Sarah Leaf")["org"] == "Oxbow University Press" and one(rows, "Orlane Vastel")["cc"]
    assert {r.get("name") for r in rows} == {"Yoris Belou", "Sarah Leaf", "Orlane Vastel"}
    assert [r.get("name") for r in read("Dear All,\nPlease Find The Agenda\nMonday Morning Session\nKind Regards\nThe Team", "Yoris Belou", "yoris@x.example")] == ["Yoris Belou"]
    assert read("Orlane Vastel\nDirectrice\nTél: 70111222", "Bank", "x@y.example", "doubt") == [] and read("Tél: 70111222\nnora", "Nora Vale", "nora@gmail.com") == []


# ---------- pages ----------
def test_a_letter_with_its_head_its_foot_and_an_oath():
    rows = C.of_page(["Pr Anselme QUIROU", "Tel : 00(216)70111222", "E-mail : a.quirou@fbr.example", "", "Je soussigné, Anselme QUIROU, Professeur des universités à la Faculté des Mousses de", "Belle Rive, atteste que Mme Orlane Vastel est présente.", "", "Adresse : Avenue des Toits 5019 Belle Rive", "Tél. : 216 70 111.900 – Fax : 216 70 111.901"])
    q = one(rows, "Anselme QUIROU")
    assert q["post"] == "Professeur des universités" and q["org"] == "Faculté des Mousses de Belle Rive" and q["phones"] == ["+216 70 111 222"] and q["mails"] == ["a.quirou@fbr.example"]
    assert one(rows, "Faculté des Mousses de Belle Rive")["street"] == "Avenue des Toits 5019 Belle Rive"


def test_the_place_is_the_nearest_house():
    assert C.place(["Ministère de l'enseignement", "Université de Belle Rive", "Institut des Mousses"]) == "Institut des Mousses" and C.place(["Calendrier des écoles : session"]) == ""
    assert C.same_house("ISMT", "Institut Supérieur des Mousses et des Toits") and C.same_house("جامعة سوسة", "Université de Sousse") and not C.same_house("Institut des Mousses", "Institut des Pierres")


# ---------- the book ----------
@pytest.fixture
def box(tmp_path, monkeypatch):
    s = Server()
    monkeypatch.setattr(post, "_connect", lambda h, p: imaplib.IMAP4("127.0.0.1", s.server_address[1], timeout=10))
    s.out = tmp_path / "lib"
    (s.out / "data").mkdir(parents=True)
    s.post = post.Post(s.out, lambda *a: None, lambda: None)
    s.look = lambda: s.post.look(post.state(s.out)["accounts"][0])
    s.join = lambda: (post.add(s.out, "nora@gmail.com", "abcd efgh ijkl mnop"), s.look())
    s.card = lambda n: next(c for c in F.about(s.out)["cards"] if n in [c["name"], *c.get("also", [])])
    s.ask = lambda t: "".join(e.get("say", "") for e in Q.answer(q, E)) if (q := Q.asked(s.out, t, _flat(t))) else ""
    yield s
    s.shutdown()


SIGN = "Bonjour,\nMerci.\n\nCordialement,\nOrlane Vastel\n{}, Institut Supérieur des Mousses et des Toits\nTél: {}"
FROM = "Orlane Vastel <o.vastel@ismt.example>"


def test_the_mail_fills_the_book(box):
    box.put(mail(FROM, ME, "Liste", SIGN.format("Secrétaire générale", "70111222")), days=60)
    box.put(mail("secretariat.mo <secretariat.mo@belle-rive.example>", ME, "Fwd: Concours", FORWARD), days=50)
    box.join()
    c = box.card("Orlane Vastel")
    assert c["phones"][0]["v"] == "70 111 222" and c["posts"][0]["post"] == "Secrétaire générale" and c["phones"][0]["s"][0] == "m"
    assert "70 111 222" in box.ask("What is the phone number of Orlane Vastel?") and "Orlane Vastel" in box.ask("qui est la secrétaire générale de l'ISMT ?") and "Anselme Ben Quirou" in box.ask("who is the director of the école doctorale")
    assert not box.ask("what is the number of layers in this model?") and not box.ask("who wrote the first book?") and not box.ask("show me the last mail of Orlane Vastel")
    # the same signature again adds nothing; a new post makes the old one history
    box.put(mail(FROM, ME, "Encore", SIGN.format("Secrétaire générale", "70111222")), days=59)
    box.look()
    assert len(box.card("Orlane Vastel")["src"]) == 1 and box.card("Orlane Vastel")["n"] == 2
    box.put(mail(FROM, ME, "Nouveau", SIGN.format("Directrice", "70111888")), days=0)
    box.look()
    c = box.card("Orlane Vastel")
    assert [(p["post"], bool(p.get("old"))) for p in c["posts"]] == [("Directrice", False), ("Secrétaire générale", True)] and [x["v"] for x in c["phones"]] == ["70 111 888", "70 111 222"]
    assert "until" in box.ask("who is the secretary general of ISMT?") and box.ask("who is the director of ISMT?").split("\n")[0].count("Directrice") == 1 and "Secrétaire générale" in box.ask("what was the old post of Orlane Vastel?")
    assert "contacts.json" in vault.FILES
    m = next(m for m in post.listing(box.out)["rows"] if m["subj"] == "Nouveau")
    assert F.beside(box.out, m["id"], m["addr"])[0]["name"] == "Orlane Vastel"


def test_what_the_reader_corrects_stays(box):
    box.put(mail(FROM, ME, "Liste", SIGN.format("Secrétaire générale", "70111222")), days=60)
    box.join()
    c = box.card("Orlane Vastel")
    F.do(box.out, {"do": "edit", "who": c["id"], "name": "Orlane Vastel", "post": "Doyenne", "unit": "", "org": c["posts"][0]["org"], "phones": "70999888", "mails": "o.vastel@ismt.example", "note": "Call after ten"})
    box.put(mail(FROM, ME, "Encore", SIGN.format("Secrétaire générale", "70111222") + "\nFax: 70111333"), days=1)
    box.look()
    c = box.card("Orlane Vastel")
    assert [x["v"] for x in c["phones"]] == ["70 999 888"] and c["posts"][0]["post"] == "Doyenne" and c["note"] == "Call after ten" and c["fax"][0]["v"] == "70 111 333"
    F.do(box.out, {"do": "forget", "who": c["id"]})
    assert not F.about(box.out)["cards"] and F.about(box.out)["gone"][0]["name"] == "Orlane Vastel"
    F.do(box.out, {"do": "back", "who": c["id"]})
    a = F.do(box.out, {"do": "edit", "who": "", "name": "Basile Ornant", "phones": "+33 6 12 34 56 78\n70111000"})
    assert [x["v"] for x in next(c for c in a["cards"] if c["name"] == "Basile Ornant")["phones"]] == ["+33 6 12 34 56 78", "70 111 000"]
    card = F.cards(box.out).decode()
    assert card.count("BEGIN:VCARD") == 2 and "TEL;TYPE=VOICE:+33612345678" in card and "TITLE:Doyenne" in card and card.endswith("END:VCARD\r\n")
    with pytest.raises(ValueError):
        F.do(box.out, {"do": "edit", "who": "", "name": ""})


def test_one_person_in_two_scripts_and_two_that_only_look_alike(tmp_path):
    d = F.load(tmp_path)
    ix = F.Index(d)
    F.enter(d, ix, "f1", {"at": 1, "t": "a"}, [{"name": "Karim SALHI", "phones": ["70 111 222"], "org": "Université de Sousse"}, {"name": "Orlane VASTEL"}, {"name": "Raik ABELOU"}])
    F.enter(d, ix, "f2", {"at": 2, "t": "b"}, [{"name": "كريم الصالحي", "org": "جامعة سوسة"}, {"name": "Orlane VASTEL BELOU"}, {"name": "Rafik BELOU"}])
    F.scripts(d)
    k = next(p for p in d["who"] if p["name"] == "Karim Salhi")
    assert k["also"] == ["كريم الصالحي"] and len(d["who"]) == 5 and {r["w"] for s in d["src"].values() for r in s["rows"] if "alhi" in r["name"] or C.AR.search(r["name"])} == {k["id"]}
    t = F.twins(d, {p["id"] for p in d["who"]})
    assert len(t) == 1 and {next(p["name"] for p in d["who"] if p["id"] == i) for i in t[0]} == {"Orlane Vastel", "Orlane Vastel Belou"}
    F._save(tmp_path, d)
    F.do(tmp_path, {"do": "split", "who": k["id"], "name": "كريم الصالحي"})
    d = F.load(tmp_path)
    F.scripts(d)
    assert len(d["who"]) == 6                   # and they are not joined again


def test_a_trap_teaches_nothing(box):
    box.put(mail(FROM, ME, "Liste", SIGN.format("Secrétaire générale", "70111222")), days=3)
    box.join()
    i = post.listing(box.out)["rows"][0]["id"]
    post.teach(box.out, i, "doubt")
    F.once_more(box.out, [i])
    assert not F.about(box.out)["cards"]
    post.teach(box.out, i, "work")
    F.once_more(box.out, [i])
    assert box.card("Orlane Vastel")["phones"]


def test_who_teaches_what(tmp_path):
    d = F.load(tmp_path)
    F.enter(d, F.Index(d), "m1", {"at": 1, "t": "Timetable"}, [{"name": "Yoris Belou", "does": ["Programmation C++ (M1)"], "phones": ["70 111 222"]}, {"name": "Orlane Vastel", "does": ["Algèbre 1 (L1)"]}])
    F._save(tmp_path, d)
    said = "".join(e.get("say", "") for e in Q.answer(Q.asked(tmp_path, "Who teaches C++?", _flat("Who teaches C++?")), E))
    assert "Yoris Belou" in said and "Programmation C++ (M1)" in said and "Orlane" not in said


@pytest.mark.parametrize("text,want", [
    ("Associate Professor | Head of the Moss Lab", {"post": "Associate Professor, Head", "unit": "Moss Lab"}), ("Responsable commerciale - Verdex SARL", {"post": "Responsable commerciale", "org": "Verdex SARL"}), ("Dean of the Faculty of Science", {"post": "Dean", "org": "Faculty of Science"}),
    ("Directeur des études de l'Institut des Mousses", {"post": "Directeur des études", "org": "Institut des Mousses"}), ("Directeur du laboratoire LPLab", {"post": "Directeur", "unit": "laboratoire LPLab"}), ("Head of Human Resources", {"post": "Head of Human Resources"}), ("We are happy to welcome you at our school", {})])
def test_a_post_and_its_place(text, want):
    assert C.kind(text) == want


def test_other_ways_to_sign():
    r = read("Hi\n\nKind regards,\n\nDr. Yoris Belou, PhD\n\nAssociate Professor\n\nDepartment of Botany, University of Greenhaven\n\nT +44 20 7946 0958 | M +44 7700 900123", "Belou, Yoris", "y@g.example")
    assert len(r) == 1 and r[0]["name"] == "Yoris Belou" and r[0]["phones"] == ["+44 20 7946 0958", "+44 7700 900123"] and r[0]["unit"] == "Department of Botany" and r[0]["org"] == "University of Greenhaven"
    r = read("Merci.\n\n-- \n*Orlane Vastel*\n*Secrétaire générale **à l'institut supérieur\ndes mousses et des toits*\n*Tél: 70111222*\n*Fax: *70111333", "orlane vastel", "o@x.example")[0]
    assert r["org"] == "institut supérieur des mousses et des toits" and r["fax"] == ["70 111 333"] and r["own"]
    r = one(read("السلام عليكم\n\nالأستاذة سلوى بن رمانة\nمديرة قسم الإعلامية\nكلية العلوم بسوسة\nالهاتف: 73 111 222"), "سلوى بن رمانة")
    assert r["post"] == "مديرة" and r["phones"] == ["73 111 222"] and r["org"] == "كلية العلوم بسوسة"
