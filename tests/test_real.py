"""What a real mailbox and a real shelf showed that the invented ones had not. Every person, number, school and company here is invented."""
import imaplib
from email.utils import formataddr

import pypdfium2 as pdfium
import pytest
from fake_mail import Server, mail
from test_contacts import ME, one, read

from papershelf import contacts as C
from papershelf import folk as F
from papershelf import folkask as Q
from papershelf import naming, post
from papershelf.spirit import _flat

E = lambda e, f, a=None: e


# ---------- mails ----------
def test_a_name_glued_to_the_signature():
    r = one(read("Bonjour,\nVoici le plan.\n\nOrlane VastelSecrétaire généraleInstitut Supérieur des Mousses de Belle Rive\nTél: 70111222", "vastel orlane", "vastel_orlane@yahoo.example"), "Orlane Vastel")
    assert (r["post"], r["org"], r["phones"]) == ("Secrétaire générale", "Institut Supérieur des Mousses de Belle Rive", ["70 111 222"])


def test_a_long_sentence_is_no_street_and_a_form_is_no_house():
    r = read("Bonjour,\n3. Un serveur sans place d'attente termine une tâche en 5 minutes en moyenne, avenue ou rue, quel est le taux 1200 ?\nPMQ-ZZ-01-02\n\nOrlane Vastel", "Orlane Vastel", "orlane.vastel@isbr.example")
    assert not [x for x in r if x.get("street") or "PMQ" in (x.get("house", "") + x.get("org", ""))]


def test_who_receives_a_letter_has_not_the_post_of_its_writer():
    r = read("Monsieur Bruno ALDANE,\nEn tant que directrice du Centre des Mousses et des Toits (CMT)\nà l'Université de Belle Rive, j'ai le plaisir de vous inviter.\n\nPr Selma FERCH\nDirectrice du Centre des Mousses et des Toits\nTél: 70111222", "Selma Ferch", "selma.ferch@cmt.example")
    assert not [x for x in r if "Aldane" in x.get("name", "").title() and x.get("post")] and one(r, "Selma FERCH")["post"].startswith("Directrice")


def test_a_class_is_the_post_of_a_student():
    r = one(read("Bonjour Madame,\nVoici mon devoir.\n\nCordialement,\nTimo Halme\nING3 INFO TD2", "Timo Halme", "timo.halme@gmail.example"), "Timo Halme")
    assert "ING3" in r["post"]


def test_houses_in_two_languages():
    assert C.same_house("University of Belle Rive", "Université de Belle Rive") and C.same_house("Université de Monastir", "جامعة المنستير")
    assert C.acronym("19th Asian Conference on Mosses and Roofs") == "ACMR"


@pytest.fixture
def lib(tmp_path, monkeypatch):
    s, out = Server(), tmp_path / "lib"
    monkeypatch.setattr(post, "_connect", lambda h, p: imaplib.IMAP4("127.0.0.1", s.server_address[1], timeout=20))
    (out / "data").mkdir(parents=True)
    put = lambda name, addr, text, subj="Dossier", days=3: s.put(mail(formataddr((name, addr)), ME, subj, text + "\n"), days=days)
    link = "invitations@linkedin.com"
    put("Selma Ferch", link, "Selma Ferch t'attend\nChef de projet chez Verdex\nAccepter : https://www.linkedin.com/comm/1", "Nora, ajoutez Selma Ferch à votre réseau")
    put("Bruno Aldane", link, "Bruno Aldane\nData analyst at Bluebell\nAccept: https://www.linkedin.com/comm/2", "I want to connect")
    for i, (n, a) in enumerate([("vastel orlane", "vastel.orlane@isbr.example"), ("Orlane VASTEL", "vastel.orlane@isbr.example"), ("O. Vastel", "vastel.orlane@isbr.example")]):
        put(n, a, "Bonjour,\nVoici la liste.\n\n--\nOrlane Vastel\nSecrétaire générale\nInstitut Supérieur des Mousses de Belle Rive (ISMBR)\nTél: 70111222", f"Liste {i}", 9 - i)
    put("Finance ISMBR", "finance.ismbr@gmail.com", "Bonjour,\nMerci de passer signer.\n", "Signature")
    put("Timo Halme", "timo.halme@gmail.com", "Bonjour Madame,\nVoici mon devoir.\n\nCordialement,\nTimo Halme\nING3 INFO TD2", "Devoir")
    put("Ines Korbi", "ines.korbi@gmail.com", "Bonjour Madame,\nVoici mon projet.\n\nCordialement,\nInes Korbi\nÉtudiante en génie logiciel", "Projet")
    put("Nora Vale", "nora@gmail.com", "Bonjour,\nVoici le sujet.\n\nNora Vale\nMaître assistante\nInstitut Supérieur des Mousses de Belle Rive (ISMBR)", "Sujet")
    post.add(out, "nora@gmail.com", "abcd efgh ijkl mnop")
    post.Post(out, lambda *a: None, lambda: None).look(post.state(out)["accounts"][0])
    yield out
    s.shutdown()


def say(out, q):
    r = Q.asked(out, q, _flat(q))
    return "\n".join(e.get("say", "") for e in Q.answer(r, E)) if r else ""


def test_networks_stay_out_of_the_book(lib):
    b = F.about(lib)
    names = [c["name"] for c in b["cards"] if c["ring"] == "in"]
    assert not {"Selma Ferch", "Bruno Aldane"} & set(names) and names.count("Orlane Vastel") == 1
    assert {x["name"] for x in b["aside"] if x["kind"] == "net"} == {"Selma Ferch", "Bruno Aldane"}
    assert not [p for p in b["places"] if "inkedin" in p["name"]]
    assert "2" in (t := say(lib, "who invited me on LinkedIn?")) and "Selma Ferch" in t


def test_an_office_is_a_place(lib):
    b = F.about(lib)
    assert "Finance ISMBR" not in [c["name"] for c in b["cards"] if c["ring"] == "in"] and any("Finance" in p["name"] for p in b["places"])


def test_all_students(lib):
    for q in ("who are my students?", "liste des étudiants"):
        t = say(lib, q)
        assert "Timo Halme" in t and "Ines Korbi" in t and "Vastel" not in t


# ---------- a plan of exams that names only the university ----------
def test_a_plan_belongs_to_the_institute_of_its_teachers():
    s, m = {"id": "f1"}, {"id": "m1"}
    rows = {f"c{i}": [({"does": ["Calcul (L1)"], "org": "Université de Belle Rive"}, s)] + ([({"org": "Institut Supérieur des Mousses de Belle Rive"}, m)] if i < 4 else []) for i in range(10)}
    F._nearer(rows)
    assert {l[0][0]["org"] for l in rows.values()} == {"Institut Supérieur des Mousses de Belle Rive"}


def test_names_that_are_no_house():
    known = {F._key("Selma Ferch")}
    assert [F._sound(n, known) for n in ("PMQ-CA-01-02", "Selma Ferch", "University of Belle Rive \U0001F4E7 \U0001F517 LinkedIn", "Systems (RLANTS", "Mousses et Toits")] == ["", "", "University of Belle Rive", "", "Mousses et Toits"]


# ---------- titles ----------
P = lambda *l: [{"p": 1, "l": [[0, 0, 9, 9, x] for x in l]}]
M = lambda t, **k: {"title": t, "title_source": "document", "kind": "Document", "what": "PDF", "authors": [], "pages": [[1, 1]], **k}


@pytest.mark.parametrize("meta,lines,name,want", [
    (M("[Intitulé du poste postulé]", kind="Course"), ["Selma Ferch"], "FERCH selma CV.pdf", {"title": "FERCH selma CV", "kind": "Administrative"}),
    (M("Selma Ferch", kind="Course"), ["Selma Ferch"], "Selma_Ferch_CV.pdf", {"title": "CV: Selma Ferch", "kind": "Administrative"}),
    (M("Insert here, the title of your paper, Capitalize first letter"), ["x"], "Mosses and roofs.pdf", {"title": "Mosses and roofs"}),
    (M("Abstract"), ["x"], "Mosses.pdf", {"title": "Mosses"}),
    (M("MOSSES ON OLD ROOFS OF THE COAST Selma Ferch1, Bruno Aldane2 1Dept. of Roofs, Belle Rive National University, Belle Rive {selma, bruno}@brnu.example"), ["x"], "a.pdf", {"title": "MOSSES ON OLD ROOFS OF THE COAST"}),
    (M("EXAMEN DU PREMIER SEMESTRE", kind="Exercises and exams", what="Word document"), ["EXAMEN DU PREMIER SEMESTRE", "Filière : LP Niveau : L2_MO Date : Matière : Étude des mousses Durée : 1h30"], "Examen_Mousses_Proposition_2.docx", {"title": "Examen du premier semestre : Étude des mousses (L2_MO), proposition 2"}),
    (M("Modèle d'examen ISBR", kind="Exercises and exams", what="Word document"), ["EXAMEN DU PREMIER SEMESTRE", "Matière : Étude des toits"], "Examen_Toits.docx", {"title": "Examen du premier semestre : Étude des toits"}),
    (M("Modèle d'examen ISBR", kind="Exercises and exams", what="Word document"), ["EXAMEN DU PREMIER SEMESTRE", "Matière :"], "Modele_Examen.docx", {}),
    (M("DS1 Programmation des toits", kind="Exercises and exams"), ["Matière : Toits"], "DS1.pdf", {}),
    (M("A survey of the introduction of mosses in schools"), ["x"], "b.pdf", {}),
    (M("Picture: M go lgh M A ca, BC 3 so le, J hi A B", what="PNG picture", kind="Picture"), [], "note 12.png", {"title": "Note 12"}),
])
def test_titles(meta, lines, name, want):
    got = naming.right(meta, P(*lines), name)
    assert {k: v for k, v in got.items() if k in ("title", "kind")} == want


def test_a_thesis_takes_its_title_from_its_cover(tmp_path, monkeypatch):
    from papershelf import people
    row = lambda y, h, t: [60, y, 60 + 7 * len(t), y + h, t]
    monkeypatch.setattr(naming, "_printed", lambda f: naming._words("mosses roofs coast selma ferch thesis university " + " ".join(f"word{chr(97 + i % 26)}{chr(97 + i // 26)}x" for i in range(40))))
    monkeypatch.setattr(people, "_printed", lambda p: [row(40, 12, "Université de Belle Rive"), row(120, 14, "THÈSE DE DOCTORAT"), row(200, 22, "Mosses on the roofs of the coast"), row(300, 12, "Présentée par : Selma Ferch")])
    f = tmp_path / "t.pdf"
    d = pdfium.PdfDocument.new()
    d.new_page(600, 800)
    d.save(str(f))
    for t, a in (("Thèse de doctorat", ["Ferchpc"]), ("Forming cold steel tubes", ["Owner Oftemplate"])):
        got = naming.right(M(t, kind="Book", authors=a, pages=[[1, 1]] * 90), [], "Final_v2.pdf", f)
        assert got["title"] == "Mosses on the roofs of the coast" and got["authors"] == ["Selma Ferch"]


def test_the_calendar_file_holds_the_exams(tmp_path):
    from papershelf import agenda, spells
    out = tmp_path / "lib"
    (out / "data").mkdir(parents=True)
    room = spells.Room(out)
    with pytest.raises(ValueError):
        spells.calendar(room, {})
    agenda.add(out, [{"say": "Étude des mousses", "from": "2999-01-04", "time": "08:30", "end": "10:00", "who": "Selma Ferch"}])
    r = spells.calendar(room, {})
    assert r["say"].startswith("One date") and b"DTSTART:29990104T083000" in (room.made / r["file"]).read_bytes()


def test_old_books_get_their_title_without_being_read_again(tmp_path):
    import json

    from reportlab.pdfgen.canvas import Canvas

    from papershelf import library
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    c = Canvas(str(src / "Mosses_and_roofs.pdf"))
    c.setTitle("Insert here, the title of your paper")
    for i, t in enumerate(["Insert here, the title of your paper", *["Mosses grow slowly on the old roofs of the coast."] * 5]):
        c.setFont("Helvetica", 20 if not i else 11)
        c.drawString(60, 760 - 30 * i, t)
    c.save()
    library.build(src, out, use_ocr=False, jobs=1, log=lambda *a: None)
    f = next((out / "papers").glob("*/meta.json"))
    d = json.loads(f.read_text(encoding="utf-8"))
    assert d["meta"]["title"] == "Mosses and roofs"
    d["meta"].update(title="Insert here, the title of your paper", right=0)
    f.write_text(json.dumps(d), encoding="utf-8")
    library.build(src, out, use_ocr=False, jobs=1, log=lambda *a: None)
    assert json.loads(f.read_text(encoding="utf-8"))["meta"]["title"] == "Mosses and roofs" and json.loads(f.read_text(encoding="utf-8"))["read"] == d["read"]
