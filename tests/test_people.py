"""Names and roles on covers. Every person, school and title here is invented."""
import json
from pathlib import Path

import pytest

from papershelf import people as P
from papershelf.spirit import _flat

A = "0a1b2c3d4e5f"
B, C, D = "1a1b2c3d4e5f", "2a1b2c3d4e5f", "3a1b2c3d4e5f"
L = lambda x, y, t, high=12: [x, y, x + .55 * high * len(t), y + high, t]
said = lambda got: {(r["role"], r["name"]) for r in got["rows"]}


# ---------- what a cover says ----------
def test_a_french_cover_with_a_jury_in_columns():
    got = P.understand([L(200, 50, "Université de Belle Rive"), L(180, 90, "Mémoire de fin d’étude pour l’obtention du diplôme de"), L(230, 110, "Master en Botanique"), L(260, 160, "Présenté par :"), L(250, 180, "Melle. Orlane Vastel"),
                        L(120, 240, "Les mousses des toits de la ville", 22), L(60, 400, "Devant le jury composé de :"), L(60, 430, "Mme. Tiphaine Morlou"), L(240, 430, "Docteur"), L(440, 430, "Président"), L(60, 450, "M.Anselme Quirou"), L(240, 450, "MCB. Université Belle Rive"), L(440, 450, "Examinateur"),
                        L(60, 470, "M.Côme Daravel"), L(240, 470, "MAA. Université Belle Rive"), L(440, 470, "Encadreur"), L(60, 560, "Année universitaire : 2030–2031")])
    assert said(got) == {("author", "Orlane Vastel"), ("president", "Tiphaine Morlou"), ("examiner", "Anselme Quirou"), ("supervisor", "Côme Daravel")}
    assert got["title"] == "Les mousses des toits de la ville" and got["work"] == "master" and got["when"] == "2030-2031" and got["place"] == "Université de Belle Rive"
    assert next(r for r in got["rows"] if r["role"] == "examiner")["as"] == "MCB. Université Belle Rive"


def test_two_students_two_supervisors_and_two_places():
    got = P.understand([L(60, 200, "Réalisé par :"), L(60, 220, "VASTEL Orlane"), L(60, 240, "AHMED BELOU Yoris"), L(60, 300, "Encadré à l’ESBR par :"), L(60, 318, "Prof. Côme El Daravel"), L(340, 300, "Encadré à VERDEX par :"), L(340, 318, "M. Anselme Quirou"),
                        L(60, 400, "Soutenu le 15/07/2031 devant le jury composé de :"), L(60, 430, "Pr. Tiphaine Morlou"), L(380, 430, "Président (ESBR)"), L(60, 450, "Pr. Basile Ornant"), L(380, 450, "Professeur (ESBR)")])
    assert said(got) == {("author", "VASTEL Orlane"), ("author", "AHMED BELOU Yoris"), ("supervisor", "Côme El Daravel"), ("supervisor", "Anselme Quirou"), ("president", "Tiphaine Morlou"), ("jury", "Basile Ornant")}
    assert {r["name"]: r["as"] for r in got["rows"]}["Anselme Quirou"] == "VERDEX" and got["when"] == "2031-07-15"


def test_one_line_with_the_role_the_name_and_the_grade():
    got = P.understand([L(40, 300, "Soutenu devant le jury composé de :"), L(40, 320, "Président du jury : Mr QUIROU Anselme, MCA à l’UBR"), L(40, 340, "Rapporteur : Mme MORLOU Tiphaine, MACA à l’UBR"), L(40, 100, "Realise par : Vastel Orlane & Belou Yoris")])
    assert said(got) == {("president", "QUIROU Anselme"), ("reviewer", "MORLOU Tiphaine"), ("author", "Vastel Orlane"), ("author", "Belou Yoris")}


def test_an_english_cover():
    got = P.understand([L(200, 60, "University of Greenhaven"), L(200, 90, "DOCTORAL THESIS", 16), L(100, 130, "Presented and publicly defended by: Orlane VASTEL"), L(100, 180, "Thesis Title:"), L(90, 200, "MOSSES ON THE ROOFS OF A TOWN", 18), L(90, 260, "Defended on 26 September 2031 before the following jury:"),
                        L(90, 290, "Prof. Tiphaine MORLOU"), L(260, 290, "Professor, IBG"), L(430, 290, "President / Chair"), L(90, 310, "Dr. Anselme QUIROU"), L(260, 310, "MC, FSG"), L(430, 310, "Thesis Co-Supervisor"), L(90, 330, "Prof. Côme DARAVEL"), L(260, 330, "Professor, FSG"), L(430, 330, "Thesis Supervisor")])
    assert said(got) == {("author", "Orlane VASTEL"), ("president", "Tiphaine MORLOU"), ("cosupervisor", "Anselme QUIROU"), ("supervisor", "Côme DARAVEL")}
    assert got["title"] == "MOSSES ON THE ROOFS OF A TOWN" and got["when"] == "2031-09-26" and got["work"] == "phd"


def test_an_arabic_cover():
    got = P.understand([[300, 60, 500, 80, "جامعة النخيل"], [420, 200, 520, 215, "إعداد الطالبة :"], [420, 222, 520, 240, "سلوى بن رمانة"], [100, 200, 200, 215, "إشراف الأستاذ :"], [100, 222, 200, 240, "- نبيل الزهراوي"], [120, 320, 520, 340, "نوقشت بتاريخ 2031/06/03 أمام اللجنة"],
                        [400, 360, 520, 378, "الدكتورة: هالة المرجاني"], [200, 360, 330, 378, "جامعة النخيل"], [80, 360, 120, 378, "رئيسا"]])
    assert said(got) == {("author", "سلوى بن رمانة"), ("supervisor", "نبيل الزهراوي"), ("president", "هالة المرجاني")}


@pytest.mark.parametrize("t", ["Faculté des Sciences", "Master en Architecture", "Professeur, Université Alger 1", "Année universitaire 2030/2031", "Corresponding Author", "Devant le jury", "Projet de fin", "وزارة التعليم العالي", "la petite maison", "12 rue des Lilas", "Docteur"])
def test_schools_grades_and_plain_words_are_no_names(t):
    assert P.person(t) is None


def test_a_role_word_inside_a_sentence_is_no_role():
    text = ["The proposed supervisor network reads each sentence by means of a graph", "supervised learning needs many examples of the same kind", "It was written by the committee of the town in one night", "par exemple dans une ville"]
    assert not P.understand([L(50, 100 + 20 * n, t) for n, t in enumerate(text)])["rows"]


# ---------- files ----------
def book(out, i, draw, **more):
    from reportlab.pdfgen import canvas
    f = out / "papers" / i
    f.mkdir(parents=True)
    c = canvas.Canvas(str(f / "source.pdf"), pagesize=(595, 842))
    for page in draw:
        for x, y, size, t in page:
            c.setFont("Helvetica", size)
            c.drawString(x, 842 - y, t)
        c.showPage()
    c.save()
    m = {"id": i, "title": "Untitled", "file": f"{i}.pdf", "kind": "Book", "what": "PDF", "pages": [[595, 842]] * len(draw), "scanned": [], "authors": [], **more}
    old = json.loads((out / "data" / "library.js").read_text()[15:-1])["papers"] if (out / "data" / "library.js").exists() else []
    (out / "data").mkdir(exist_ok=True)
    (out / "data" / "library.js").write_text("window.LIBRARY=" + json.dumps({"papers": [*old, m]}) + ";")
    return m


COVER = [(200, 60, 12, "University of Greenhaven"), (230, 100, 14, "Doctoral Thesis"), (240, 160, 11, "Prepared by:"), (240, 176, 11, "Orlane VASTEL"), (90, 240, 20, "Mosses on the roofs of a town"), (240, 320, 11, "Supervisors :"), (240, 336, 11, "Prof. Côme DARAVEL"), (240, 352, 11, "Dr. Tiphaine MORLOU"), (220, 500, 11, "University year : 2030/2031")]
FAMILY = [(60, 60, 16, "Dedicace"), (60, 100, 11, "A mon pere : Alaric VASTEL"), (60, 120, 11, "Presente par : Alaric VASTEL")]


def test_only_the_cover_is_read_and_never_the_page_of_thanks(tmp_path):
    m = book(tmp_path, A, [[(200, 60, 12, "Mosses on the roofs of a town, an essay")], FAMILY])
    assert P.look(tmp_path, m)["rows"] == [] and P.cover(tmp_path, m, []) == 0
    m = book(tmp_path, B, [COVER, FAMILY])
    got = P.look(tmp_path, m)
    assert said(got) == {("author", "Orlane VASTEL"), ("supervisor", "Côme DARAVEL"), ("supervisor", "Tiphaine MORLOU")} and "Alaric" not in json.dumps(got)
    assert P.cover(tmp_path, m, []) == 2


def test_of_a_cv_only_the_name_is_kept(tmp_path):
    m = book(tmp_path, A, [[(60, 60, 18, "VASTEL orlane"), (60, 90, 10, "Nee le : 16/09/2001"), (60, 104, 10, "Titulaire de la CIN : 01234567"), (60, 118, 10, "Tel : +216 00 000 000"), (60, 132, 10, "o.vastel@example.org"), (60, 170, 12, "Formation"), (60, 190, 10, "Master en Botanique"), (60, 220, 12, "Experience")]], file="CV Vastel.pdf", kind="Administrative")
    got = P.look(tmp_path, m)
    assert [(r["role"], P._key(r["name"])) for r in got["rows"]] == [("cv", frozenset({"vastel", "orlane"}))]
    assert not any(x in json.dumps(got) for x in ("01234567", "216", "2001", "example.org"))


def test_a_report_about_a_thesis_does_not_make_the_student_its_author(tmp_path):
    m = book(tmp_path, A, [[(60, 60, 14, "Rapport d'evaluation de la these de Doctorat"), (60, 90, 11, "Presente par : Mme Orlane VASTEL"), (60, 110, 11, "Rapporteur : Pr. Basile ORNANT (Professeur, Faculte des Sciences)")]], kind="Document")
    assert said(P.look(tmp_path, m)) == {("judged", "Orlane VASTEL"), ("reviewer", "Basile ORNANT")}


def test_a_private_file_is_not_read(tmp_path):
    m = book(tmp_path, A, [COVER], private="an identity card")
    assert P.look(tmp_path, m)["rows"] == [] and P.cover(tmp_path, m, []) == 0 and P.waiting(tmp_path) == []


# ---------- yes, no, the same ----------
def test_spellings():
    assert P.alike("Orlane VASTEL", "Vastel Orlane") == 2 and P.alike("MORLOU Tiphaine Née BERGAN", "Tiphaine Morlou") == 2
    assert P.alike("Tiphaine MORLOU", "Tiphaine MORLOU-BERGAN") == 1 and P.alike("Khaoula Belou", "Khawla Belou") == 1
    assert P.alike("Nabil Zahrawi", "نبيل الزهراوي") == 1 and P.alike("Orlane VASTEL", "Alaric VASTEL") == 0 and P.alike("Ali Belou", "Sami Belou") == 0


def test_nothing_is_kept_before_a_yes_and_no_is_remembered(tmp_path):
    m = book(tmp_path, A, [COVER])
    (tmp_path / "data" / "facts.js").write_text('window.FACTS={"of":{"%s":{"cover":2}},"ghosts":[]};' % A)
    got = P.propose(tmp_path, m)
    assert got["state"] == "asks" and len(got["rows"]) == 3 and not (tmp_path / P.FILE).exists() and P.waiting(tmp_path) == [A]
    P.do(tmp_path, {"do": "no", "id": A})
    assert P.waiting(tmp_path) == [] and P.load(tmp_path)["who"] == [] and P.propose(tmp_path, m)["state"] == "no"
    with pytest.raises(ValueError):
        P.keep(tmp_path, A, [{"name": "", "role": "author"}], {})


def kept(tmp_path):
    a, b = book(tmp_path, A, [COVER]), book(tmp_path, B, [[(200, 60, 12, "Doctoral Thesis"), (240, 160, 11, "Prepared by:"), (240, 176, 11, "Yoris BELOU"), (240, 320, 11, "Supervisor : Prof. Tiphaine MORLOU BERGAN"), (240, 340, 11, "Reviewer : Prof. Côme DARAVEL")]])
    got = P.propose(tmp_path, a)
    P.keep(tmp_path, A, got["rows"], got)
    return a, b


def test_another_spelling_is_asked_about_and_joined_only_after_a_yes(tmp_path):
    _, b = kept(tmp_path)
    got = P.propose(tmp_path, b)
    by = {r["name"]: r for r in got["rows"]}
    assert by["Côme DARAVEL"]["known"]["n"] == 1 and by["Tiphaine MORLOU BERGAN"]["near"][0]["name"] == "Tiphaine MORLOU" and "known" not in by["Yoris BELOU"]
    P.keep(tmp_path, B, got["rows"], got)
    d = P.load(tmp_path)
    assert len(d["who"]) == 5 and len(P.pairs(d)) == 1                     # two people until the reader says something else
    x, y = P.pairs(d)[0]
    P.do(tmp_path, {"do": "join", "who": x, "with": y})
    d = P.load(tmp_path)
    assert len(d["who"]) == 4 and P._count(d, x) == 2 and next(p for p in d["who"] if p["id"] == x)["also"] == ["Tiphaine MORLOU BERGAN"] and P.pairs(d) == []


def test_two_people_stay_two_and_are_not_asked_about_again(tmp_path):
    _, b = kept(tmp_path)
    got = P.propose(tmp_path, b)
    near = next(r for r in got["rows"] if r.get("near"))
    near["apart"] = [near["near"][0]["id"]]
    P.keep(tmp_path, B, got["rows"], got)
    assert P.pairs(P.load(tmp_path)) == []


def test_a_forgotten_person_is_gone_everywhere(tmp_path):
    kept(tmp_path)
    who = next(p for p in P.load(tmp_path)["who"] if p["name"] == "Côme DARAVEL")
    P.do(tmp_path, {"do": "forget", "who": who["id"]})
    assert "DARAVEL" not in (tmp_path / P.FILE).read_text(encoding="utf-8")


# ---------- questions ----------
def ask(out, t, lang=0):
    q = P.asked(out, t, _flat(t))
    return " ".join(x.get("say", "") for x in P.answer(q, lambda *a: a[min(lang, len(a) - 1)])) if q else None


def test_she_answers_only_from_what_was_confirmed(tmp_path):
    _, b = kept(tmp_path)
    assert ask(tmp_path, "Who supervised Yoris Belou?") is None             # it was not confirmed yet: she does not know this person
    P.keep(tmp_path, B, P.propose(tmp_path, b)["rows"], {"title": "Ferns by the river"})
    assert "Tiphaine MORLOU BERGAN (supervisor)" in ask(tmp_path, "Who supervised Yoris Belou?")
    assert "Côme DARAVEL (encadrant)" in ask(tmp_path, "Qui a encadré Orlane Vastel ?", 1)
    assert "Mosses on the roofs" in ask(tmp_path, "What did Come Daravel supervise?") and "Ferns" not in ask(tmp_path, "What did Come Daravel supervise?")
    assert "nothing like that" in ask(tmp_path, "What did Yoris Belou supervise?")
    for t in ("Who is the president of the moon?", "what is attention", "who wrote about mosses", "thank you"):
        assert ask(tmp_path, t) is None


def test_the_page_of_people(tmp_path):
    kept(tmp_path)
    (tmp_path / "data" / "facts.js").write_text('window.FACTS={"of":{"%s":{"cover":2},"%s":{"cover":2}},"ghosts":[]};' % (A, B))
    got = P.about(tmp_path)
    assert [w["id"] for w in got["waiting"]] == [B] and {p["name"] for p in got["who"]} == {"Orlane VASTEL", "Côme DARAVEL", "Tiphaine MORLOU"}
    assert P.look_all(tmp_path, lambda *a: None) == "covers" and Path(tmp_path / "papers" / B / "cover.json").exists()
