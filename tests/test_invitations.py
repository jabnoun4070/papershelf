"""Letters that invite: their days, hours and place, and whose letter it is in a file for many people. All names are invented."""
import datetime as dt
import json
import time

import pytest

from papershelf import agenda

SOON = dt.date.today() + dt.timedelta(20)
LATER = SOON + dt.timedelta(15)
FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
AR = ["جانفي", "فيفري", "مارس", "أفريل", "ماي", "جوان", "جويلية", "أوت", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
EN = "January February March April May June July August September October November December".split()


def text(*pages):
    return [{"p": n, "l": [[0, 100 + 20 * k, 500, 112 + 20 * k, x] for k, x in enumerate(p)]} for n, p in enumerate(pages, 1)]


def arabic(who):
    return ["الجمهورية التونسية", "جامعة المثال", f"إلى السيد {who} 2 1", "الموضوع: دعوة للمشاركة في الورشات التكوينية بعنوان السنة", "الجامعية 2027-2026", "تحية طيبة وبعد،",
            f"الورشة الأولى: يوم {SOON.day:02d} {AR[SOON.month - 1]} {SOON.year}", f"الورشة الثانية: يوم {LATER.day:02d} {AR[LATER.month - 1]} {LATER.year}", "من الساعة التاسعة صباحاً إلى الساعة الثالثة بعد الزوال في كلية العلوم"]


META = {"title": "دعوات", "kind": "Document", "scanned": [1], "changed": time.time()}


def test_a_letter_for_each_person_and_mine_among_them():
    a = agenda.read(META, text(arabic("كريم المثالي"), arabic("سامي بن يونس"), arabic("نزار الطرابلسي"), arabic("سلمى المثالي")))
    assert a["letters"] == 4 and len(a["events"]) == 8
    e = [a["events"][n] for n in agenda.of(a["events"], "Nizar Trabelsi")]
    assert [x["from"] for x in e] == [SOON.isoformat(), LATER.isoformat()] and {x["page"] for x in e} == {3}
    assert e[0]["time"] == "09:00" and e[0]["end"] == "15:00" and e[0]["where"] == "كلية العلوم" and e[0]["say"].startswith("الورشة الأولى: دعوة") and e[0]["who"] == "نزار الطرابلسي"
    assert {a["events"][n]["page"] for n in agenda.of(a["events"], "Sami Ben Younes")} == {2}
    assert not agenda.of(a["events"], "Ines Example") and not agenda.of(a["events"], "Nizar")


@pytest.mark.parametrize("latin, arabic_, same", [("Karim Methali", "كريم المثالي", True), ("Mohamed Gharbi", "محمد الغربي", True), ("Youssef Chaabane", "يوسف شعبان", True), ("Karim Methali", "سليم المثالي", False), ("Salma Trabelsi", "سالم الطرابلسي", True), ("Amira Haddad", "أميرة الحداد", True), ("Amira Haddad", "منيرة الحداد", False), ("Jamel Hannoun", "جمال حنون", True)])
def test_a_name_in_both_scripts(latin, arabic_, same):
    assert agenda.same(latin, arabic_) is same       # Salma and Salem sound the same without vowels: both are shown, the reader decides


def test_french_and_english_letters():
    a = agenda.read({**META, "title": "Convocation"}, text(["Université Exemple", "Le 3 mars 2020", "À Madame Ines Exemple", "Objet : Convocation à la réunion du conseil", f"Nous avons le plaisir de vous inviter à la réunion du jeudi {SOON.day} {FR[SOON.month - 1]} {SOON.year} à 14h30, salle 12 du bâtiment B.", "Cordialement"]))
    e = a["events"]
    assert len(e) == 1 and e[0]["from"] == SOON.isoformat() and e[0]["time"] == "14:30" and e[0]["who"].endswith("Ines Exemple") and "salle 12" in e[0]["where"] and "réunion du conseil" in e[0]["say"]
    a = agenda.read({**META, "title": "Workshop"}, text(["Dear Dr. Salma Example,", f"You are cordially invited to the workshop on {EN[SOON.month - 1]} {SOON.day}, {SOON.year} at 10:00 in room 4 of the library."]))
    assert a["events"][0]["from"] == SOON.isoformat() and a["events"][0]["time"] == "10:00"


@pytest.mark.parametrize("lines", [["Invoice 12", f"Pay before {EN[SOON.month - 1]} {SOON.day}, {SOON.year}, please."], ["Invitation", "You are invited to a party. The day is not fixed yet."], ["Convocation", "Vous êtes convoqué le 3 mars 2020 à 10h."], ["A story", "She was glad about the letter."]])
def test_what_is_no_invitation_to_come(lines):
    assert agenda.read({**META, "title": "x", "changed": time.time()}, text(lines)) is None


def test_warqa_tells_it_and_names_the_page(tmp_path):
    m = {**META, "id": "aaaaaaaaaaaa", "title": "دعوات"}
    s = agenda.short(m, text(arabic("كريم المثالي"), arabic("نزار الطرابلسي")))
    assert s["n"] == 4 and len(s["to_whom"]) == 2 and json.dumps(s)
    w = agenda.waiting(tmp_path, {"aaaaaaaaaaaa": {"agenda": dict(s)}}, {"aaaaaaaaaaaa": m})
    assert w[0]["letter"] == {"others": 2, "named": False} and "Tell me your name" in agenda.told(w[0])[1]
    from papershelf import forms
    forms.keep(tmp_path, {"name": "Nizar Trabelsi"})
    w = agenda.waiting(tmp_path, {"aaaaaaaaaaaa": {"agenda": dict(s)}}, {"aaaaaaaaaaaa": m})
    assert w[0]["letter"]["page"] == 2 and w[0]["letter"]["you"] and agenda.told(w[0])[0].startswith("An invitation for you")
