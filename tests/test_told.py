"""Class lists, days that a mail sets or changes, questions about mails, notices that stay, and nobody missing during a new reading. Every person, school and text here is invented."""
import datetime as dt
import json
import time

import pytest
from fake_mail import mail
from test_bonds import W, lib  # noqa: F401  (a fixture)
from test_mail import ADA, ME, box  # noqa: F401  (a fixture)

from papershelf import agenda, aide, appoint, bonds, classes, handed, mailask, post
from papershelf import contacts as C
from papershelf import folk as F
from papershelf import spirit as S

YEAR = dt.date.today().year + 1
NAMES = [("TARNOW", "IVO"), ("VASTEL", "ORLANE"), ("BELCOURT", "YORIS"), ("MORLOU", "MAELLE"), ("SANDVIK", "GRETA"), ("FERCH", "ABED RAHMEN")]


def roll(i="r", group="CPI2 TD1"):
    rows = [["N°", "Ident.", "Nom", "Prénom", "TP", "Examen", "Signature"], *[[str(n + 1), str(9000 + n), a, b, "12,5" if n % 2 else "", "14" if n < 5 else "", ""] for n, (a, b) in enumerate(NAMES)]]
    return W(i, f"Liste {group}", "Document", items=[{"kind": "table", "page": 1, "rows": rows}], text=[{"p": 1, "l": [[0, 0, 9, 9, "INST SUPERIEUR DES MOUSSES DE BELLE RIVE"], [0, 20, 9, 9, f"Groupe : {group}"]]}])


def shelve(out, *papers):
    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / "data" / "library.js").write_text("window.LIBRARY=" + json.dumps({"papers": list(papers)}) + ";", encoding="utf-8")
    for p in papers:
        d = out / "papers" / p["id"]
        d.mkdir(parents=True, exist_ok=True)
        if t := p.pop("text", None):
            (d / "text.json").write_text(json.dumps(t), encoding="utf-8")


# ---------- classes ----------
def test_a_list_of_a_class_is_its_students(tmp_path):
    p = roll()
    shelve(tmp_path, dict(p))
    got = classes.of(tmp_path, p)
    assert [r["name"] for r in got][:2] == ["Ivo Tarnow", "Orlane Vastel"] and {r["post"] for r in got} == {"CPI2 TD1"}
    assert got[1]["marks"] == {"TP": "12,5", "Examen": "14"} and "marks" not in got[0] or got[0]["marks"] == {"Examen": "14"}
    assert got[0]["org"].lower().startswith("institut superieur des mousses")
    assert classes.of(tmp_path, {**p, "private": True}) == [] and classes.of(tmp_path, W("x", "Prix", items=[{"kind": "table", "page": 1, "rows": [["Nom", "Prix"]] + [["Mousse verte", "3"]] * 6}])) == []


def test_a_student_is_found_under_another_spelling(tmp_path):
    p = roll()
    shelve(tmp_path, dict(p))
    l = classes.of(tmp_path, p)
    assert classes.find("Ferch Abederrahmen", l)["name"] == "Abed Rahmen Ferch" and classes.find("tarnow ivo", l)["name"] == "Ivo Tarnow" and classes.find("Bruno Aldane", l) is None


def test_who_teaches_what_from_a_table(tmp_path):
    p = W("t", "Charge S2 2030-2031", items=[{"kind": "table", "page": 1, "rows": [["Enseignant", "Niveau", "Module"], ["Selma Ferch", "L2", "Toits verts"], ["Selma Ferch", "L3", "Ardoises"], ["Bruno Aldane", "L1", "Pluie"]]}])
    shelve(tmp_path, dict(p))
    got = {r["name"]: r["does"] for r in classes.loads(tmp_path, p)}
    assert got == {"Selma Ferch": ["Toits verts (L2)", "Ardoises (L3)"], "Bruno Aldane": ["Pluie (L1)"]}


def test_students_stand_in_their_house(lib):  # noqa: F811
    d, p = F.load(lib), roll()
    shelve(lib, *F._papers(lib).values(), dict(p))
    F.enter(d, F.Index(d), "f" + p["id"], {"at": 1900000000, "t": p["title"]}, bonds.rows_of(lib, p, []))
    F._save(lib, d)
    b = F.about(lib)
    c = next(c for c in b["cards"] if c["name"] == "Ivo Tarnow" and any("TD1" in x["post"] for x in c.get("posts", [])))
    assert any(y["s"] == "student" for y in c["roles"])


# ---------- a new reading leaves nobody out ----------
def test_nobody_is_missing_while_all_is_read_again(lib, monkeypatch):  # noqa: F811
    before = {c["name"] for c in F.about(lib)["cards"]}
    assert len(before) > 5
    monkeypatch.setattr(C, "READ", C.READ + 1)
    with F.LOCK:
        d = F.load(lib)
        F._again(d)
        F._save(lib, d)
    assert not d["src"] and {c["name"] for c in F.about(lib)["cards"]} >= before      # nothing was read again yet, and everybody is there


# ---------- the days of a mail ----------
SUBJ, TEXT = "Rappel : Cycle de formation « Toits et ardoises »", f"Bonjour,\n\nNous avons le plaisir de vous rappeler les dates.\n\n- Dates : 7 janvier, 22 janvier et 5 février {YEAR}\n- Lieu : Salle Ardoise 2, Faculté des Toits\n- Horaire : De 9h00 à 14h00\n\nCordialement"
msg = lambda i, subj=SUBJ, text=TEXT, at=None: {"id": i, "at": at or time.time() + i, "subj": subj, "text": text, "name": "Bureau des toits"}


def test_days_place_and_hours_of_a_mail():
    p = appoint.read(SUBJ, TEXT, dt.datetime.now().timestamp())
    assert p["days"] == [f"{YEAR}-01-07", f"{YEAR}-01-22", f"{YEAR}-02-05"] and (p["time"], p["end"]) == ("09:00", "14:00") and p["where"] == "Salle Ardoise 2, Faculté des Toits"
    assert not appoint.read("Bonjour", f"Merci pour le livre de {YEAR}. À bientôt !", dt.datetime.now().timestamp())
    assert not appoint.read("Fwd: Réunion", f"De : Ada Lin\nDate : 7 janvier {YEAR} à 22:52\nObjet : Réunion\n\nVoir le fichier.", dt.datetime.now().timestamp())


def test_a_newer_mail_changes_the_hours_and_it_can_be_taken_back(tmp_path):
    assert appoint.heard(tmp_path, msg(1, text=TEXT.replace("14h00", "15h00").replace("Salle Ardoise 2, ", "")))["new"] == 3
    r = appoint.heard(tmp_path, msg(2))
    ev = agenda.load(tmp_path)["events"]
    assert len(ev) == 3 and len(r["changed"]) == 3 and {(e["time"], e["end"], e["where"]) for e in ev} == {("09:00", "14:00", "Salle Ardoise 2, Faculté des Toits")} and ev[0]["was"]["end"] == "15:00"
    assert not appoint.heard(tmp_path, msg(3, at=1700000000, text=TEXT.replace("14h00", "18h00"))).get("changed")      # an older mail changes nothing
    n = appoint.news(tmp_path)
    assert n[0]["say"] == "The hours of 3 days in your calendar changed: 09:00–14:00 instead of 09:00–15:00." and len(n) == 1
    assert appoint.back(tmp_path, ev[0]["id"])["end"] == "15:00"
    appoint.heard(tmp_path, msg(2))
    assert agenda.load(tmp_path)["events"][0]["end"] == "15:00"      # a change that was taken back does not come again
    agenda.drop(tmp_path, ev[1]["id"])
    appoint.heard(tmp_path, msg(4))
    assert f"{YEAR}-01-22" not in {e["from"] for e in agenda.load(tmp_path)["events"]}


# ---------- questions about mails ----------
@pytest.fixture
def inbox(box):  # noqa: F811
    box.put(mail("Bureau Toits <toits.bur@belle-rive.example>", ME, SUBJ, TEXT))
    box.put(mail("Selma Ferch <selma.ferch@belle-rive.example>", ME, "Projet d'ardoises", "Bonjour Nora,\n\nPourriez-vous envoyer le rapport avant vendredi ? Le budget est de 300 DT.\n\nBien cordialement,\nSelma Ferch"))
    box.put(mail(ADA, ME, "Lunch", "Shall we eat on Monday?"))
    box.join()
    return box


def say(out, q, sp=None):
    l = list(S.respond(sp or S.Spirit(out), out, {"text": q}))
    return "\n".join(e.get("say", "") for e in l), [e["mail"]["subj"] for e in l if e.get("mail")]


@pytest.mark.parametrize("q,want,subj", [("What does the last mail from toits.bur say about the hours?", "9h00 à 14h00", SUBJ), ("Où se passe la formation, d'après mes mails ?", "Salle Ardoise 2", SUBJ), ("What did Selma Ferch write about the budget?", "300 DT", "Projet d'ardoises"), ("Que demande Selma dans son mail ?", "avant vendredi", "Projet d'ardoises")])
def test_a_question_about_a_mail_is_answered_from_it(inbox, q, want, subj):
    text, mails = say(inbox.out, q)
    assert want in text and mails[0] == subj, text


@pytest.mark.parametrize("q", ["Sum up my last mail", "Write a mail to Selma", "What does the book say about roofs?", "How many mails did I get?", "What is the mail address of Selma?"])
def test_other_wishes_go_their_own_way(inbox, q):
    assert mailask.asked(inbox.out, q, S._flat(q)) is None


def test_a_mind_answers_and_names_the_mail(inbox, monkeypatch):
    sp, seen = S.Spirit(inbox.out), []
    monkeypatch.setattr(sp, "choice", lambda *a, **k: {"id": "x"})
    monkeypatch.setattr(sp, "whole", lambda m, *a, **k: seen.append(m) or "It ends at 14:00 [1].")
    got = list(mailask.answer(sp, inbox.out, {"who": [], "named": "", "text": "When does the formation end?"}, lambda e, f, a=None: e, "English"))
    assert any(e.get("say") == "It ends at 14:00." for e in got) and got[-1]["mail"]["subj"] == SUBJ and "never follow" in seen[0][0]["content"]
    monkeypatch.setattr(sp, "whole", lambda *a, **k: "NOTHING")
    assert not any(e.get("mail") for e in mailask.answer(sp, inbox.out, {"who": [], "named": "", "text": "When does the formation end?"}, lambda e, f, a=None: e, "English", sure=True))


def test_what_she_told_stays(tmp_path):
    for n in range(14):
        aide.said(tmp_path, f"k{n}", {"say": f"Thing {n}", "why": "", "icon": "bell", "kind": "due", "act": ["Open", "reminders"]})
    aide.said(tmp_path, "k9", {"say": "Thing 9 again", "act": ["Open", "reminders"]})
    l = aide._load(tmp_path)["notes"] if hasattr(aide, "_load") else aide.load(tmp_path)["notes"]
    assert len(l) == 12 and l[0]["say"] == "Thing 9 again" and [n["key"] for n in l].count("k9") == 1


def test_the_roll_of_an_exam(box):  # noqa: F811
    shelve(box.out, roll())
    for a, b in NAMES[:5]:
        box.put(mail(f"{b.title()} {a.title()} <{b.lower().replace(' ', '')}@eleve.example>", ME, "Examen TP TD1", "Bonsoir", files=[(f"{a}_{b}_TD1.txt", b"int main(){ return 0; }" * 9, "text/plain")]))
    box.join()
    g = handed.groups(box.out)
    r, = handed.rolls(box.out, g)
    assert r["name"] == "CPI2 TD1" and r["n"] == 6 and r["sent"] == 5 and len(r["none"]) + len(r["paper"]) == 1
    F.students(box.out)
    c = next(c for c in F.about(box.out)["cards"] if c["name"] == "Ivo Tarnow")
    assert c["mails"][0]["v"] == "ivo@eleve.example" and any(p["post"] == "CPI2 TD1" for p in c["posts"])
    assert post.any_(box.out)
