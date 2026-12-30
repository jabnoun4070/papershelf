"""What holds for one semester or one year only. Every person, class and school here is invented."""
import datetime as dt
import sqlite3

import pytest

from papershelf import folk as F
from papershelf import folkask as Q
from papershelf import terms as T
from papershelf.spirit import _flat

E = lambda e, f, a=None: e


@pytest.mark.parametrize("text,days,want", [
    ("Calendrier des épreuves (Année universitaire 2030-2031) Session Examen (Exm S1 Session principale)", (), [2030, 1]), ("EXAMEN DU DEUXIÈME SEMESTRE 2030 - 2031", (), [2030, 2]), ("Planning L2 S4 2030/31", (), [2030, 2]),
    ("EXAMEN / DS DU PREMIER / DEUXIÈME SEMESTRE 2030-2031", (), [2030, 0]), ("جدول امتحانات السداسي الثاني 2030-2031", (), [2030, 2]), ("Plan", ("2031-01-04",), [2030, 1]), ("Plan", ("2031-02-10",), [2030, 1]), ("Plan", ("2031-05-20",), [2030, 2]), ("Plan", (), None)])
def test_the_term_of_a_plan(text, days, want):
    assert T.of(text, days) == want


def test_a_day_has_its_term():
    assert [T.at(dt.date(*d)) for d in ((2030, 9, 2), (2030, 12, 30), (2031, 1, 20), (2031, 2, 3), (2031, 8, 1))] == [(2030, 1), (2030, 1), (2030, 1), (2030, 2), (2030, 2)]


does = lambda *l: [{"t": t, "terms": [[*x, "f1", 1] for x in at]} for t, at in l]


def test_a_few_terms_stand_one_by_one():
    p = T.plan(does(("Toits 1 (L1_MO)", [(2030, 1)]), ("Mousses (L2_MO)", [(2029, 2)])), (2030, 1))
    l = T.told(p, E)
    assert l[0] == "In 2030/31, semester 1 (now), in charge of: Toits 1 (L1_MO)." and l[1] == "In 2029/30, semester 2: Mousses (L2_MO)." and "Semester 2 of 2030/31: nothing was read yet" in l[2]
    assert T.told(T.plan(does(("Toits 1 (L1_MO)", [(2028, 1)])), (2030, 1)), E)[-1] == "Nothing was read yet for 2030/31."


def test_many_years_say_what_comes_back():
    p = T.plan(does(("Toits 1 (L1_MO)", [(y, 1) for y in (2027, 2028, 2029, 2030)]), ("Ardoises (L3_MO)", [(2027, 1), (2029, 1)]), ("Mousses (L2_MO)", [(2028, 2), (2029, 2)]), ("Vent et pluie (M1)", [(2030, 1)]), ("Lichens (L2_MO)", [(2029, 2)])), (2030, 1))
    assert [(k[0], k[1], k[2]) for k in p["keep"]] == [("Toits 1", 1, 2027), ("Mousses", 2, 2028)] and [k[0] for k in p["new"]] == ["Vent et pluie"] and [(k[0], k[2]) for k in p["gone"]] == [("Ardoises", 2029)]
    t = " ".join(T.told(p, E))
    assert "Every year since at least 2028/29: in semester 1 Toits 1; in semester 2 Mousses." in t and "New this time: Vent et pluie." in t and "Not any more: Ardoises (last in 2029/30)." in t and "in 2029/30 it was" in t


def test_one_subject_in_two_languages():
    assert T.alike("System Modeling & Simulation", "Modélisation et simulation de systèmes") and T.alike("Programmation des toits", "programmation des Toits")
    assert not T.alike("Analyse 1", "Analyse 2") and not T.alike("Toits et pluie", "Toits et vent") and not T.alike("Algorithme", "Algorithme avancé")
    p = T.plan(does(("System Modeling & Simulation (L2_MO)", [(2030, 1)]), ("Modélisation et simulation de systèmes (L2_MO)", [(2030, 1)])), (2030, 1))
    assert len(p["rows"]) == 1 and len(p["rows"][0]["at"]) == 1


def test_posts_that_end_by_themselves():
    day = dt.datetime(2030, 11, 5).timestamp()
    end, year = T.ends("ING3 INFO TD2", "", day, True)
    assert year == "2030/31" and dt.date.fromtimestamp(end) == dt.date(2031, 9, 1)
    assert T.ends("ACR 2031 General Chairs", "", day, False)[1] == "2031" and T.ends("Directeur", "Bureau 2031", day, False) == (0, "")


@pytest.mark.parametrize("q,want,left", [("what does Selma teach in semester 2?", (None, 2), "what does selma teach ?"), ("qui enseignait les toits en 2029/30 ?", (2029, 0), "qui enseignait les toits ?"), ("who teaches roofs?", None, "who teaches roofs?")])
def test_the_time_of_a_question(q, want, left):
    got, plain = T.asked(q)
    assert got == want and plain == left


def test_questions_with_a_time(tmp_path):
    out = tmp_path / "lib"
    (out / "data").mkdir(parents=True)
    (out / "data" / "library.js").write_text("window.LIBRARY=" + '{"papers": [' + ",".join('{"id": "%s", "title": "Plan %s", "file": "%s.pdf", "kind": "Administrative"}' % (i * 12, i, i) for i in "abc") + "]};", encoding="utf-8")
    y = T.today()[0]
    d = F.load(out)
    ix = F.Index(d)
    for i, term, name, l in (("a", [y, 1], "Selma Ferch", ["Toits 1 (L1_MO)"]), ("b", [y - 1, 2], "Selma Ferch", ["Mousses (L2_MO)"]), ("c", [y - 1, 1], "Bruno Aldane", ["Toits 1 (L1_MO)"])):
        F.enter(d, ix, "f" + i * 12, {"at": 1700000000, "t": "Plan"}, [{"name": name, "does": l, "term": term, "p": 1}])
    d["v"] = F.C.READ
    F._save(out, d)

    def say(q):
        r = Q.asked(out, q, _flat(q))
        return "\n".join(e.get("say", "") for e in Q.answer(r, E)) if r else ""
    assert "Selma Ferch" in (t := say("who teaches Toits?")) and "Bruno" not in t
    assert "Bruno Aldane" in (t := say("who taught Toits last year?")) and "Selma" not in t
    assert "Mousses" in (t := say("what does Selma Ferch teach in semester 2?")) and "Toits" not in t and "nothing was read yet" in t
    assert "I have not read" in say("what does Selma Ferch teach next year?")


def test_the_mail_that_may_hold_the_next_semester():
    db = sqlite3.connect(":memory:")
    db.executescript("CREATE TABLE msg(id, subj, text, at, name, mine, kind); CREATE TABLE att(msg);")
    at = dt.datetime(2030, 12, 17).timestamp()
    for i, subj, k in ((1, "Charge S2", "personal"), (2, "Calendrier DS S1", "work"), (3, "Emploi du temps S2", "subscription"), (4, "S2 et salles", "work"), (5, "Charge S2 corrigée", "personal")):
        db.execute("INSERT INTO msg VALUES(?,?,?,?,?,0,?)", (i, subj, "", at + i, "selma ferch", k))
        if i != 5:
            db.execute("INSERT INTO att VALUES(?)", (i,))
    assert [x[0] for x in T.letters(db, 2030, 2)] == [1] and T.letters(db, 2030, 2)[0][3] == "Selma Ferch" and [x[0] for x in T.letters(db, 2030, 1)] == [2]
