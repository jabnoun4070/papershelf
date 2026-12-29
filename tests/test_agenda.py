"""Calendars in files, and the calendar of the reader. All schools and people are invented."""
import datetime as dt
import json

import pytest

from papershelf import agenda, aide, remind, spirit, vault


def book(rows, title="Calendrier des examens 2026-2027", **k):
    return {"title": title, "file": "x.pdf", "kind": "Administrative", "items": [{"kind": "table", "page": 1, "rows": rows, **k}]}


EXAMS = [["Date", "Horaire", "Module", "Nature", "Responsables"], ["lundi 04 janvier", "08:30-10:00", "Marées 1", "Examen", "Ada FERN"], ["mardi 05 janvier", "10:30-12:00", "Lampes", "Examen", "Noor SELMI"], ["", "14:30-16:00", "Atelier C++", "Examen", "Ada FERN"], ["vendredi 13 novembre", "9h", "Projet", "Oral", "Zoé Müller"]]


def test_an_exam_plan():
    a = agenda.read(book(EXAMS), [{"p": 1, "l": [[0, 0, 0, 0, "Ecole du port"], [0, 0, 0, 0, "L1_LAMPS"]]}])
    e = a["events"]
    assert [(x["from"], x["time"], x["end"], x["say"]) for x in e] == [("2026-11-13", "09:00", "", "Projet"), ("2027-01-04", "08:30", "10:00", "Marées 1"), ("2027-01-05", "10:30", "12:00", "Lampes"), ("2027-01-05", "14:30", "16:00", "Atelier C++")]
    assert all(x["group"] == "L1_LAMPS" for x in e) and e[1]["who"] == "Ada FERN" and e[1]["nature"] == "Examen"
    assert agenda.of(e, "fern ada") == [1, 3] and agenda.of(e, "Zoe Muller") == [0] and agenda.of(e, "") == []


def test_a_school_year_in_arabic_with_a_slip():
    rows = [["الموضوع", "التواريخ"], ["انطلاق الدروس", "2026/09/01"], ["فروض المراقبة", "11 و 2026/12/12"], ["عطلة الشتاء", "2026/12/13 - 2026/12/28"], ["فترة المراجعة", "2026/01/17 - 2027/01/24"], ["المداولات", "03 و 2027/02/09"]]
    e = agenda.read(book(rows, "روزنامة الدروس 2027/2026"), [])["events"]
    assert [(x["from"], x["to"]) for x in e] == [("2026-09-01", "2026-09-01"), ("2026-12-11", "2026-12-12"), ("2026-12-13", "2026-12-28"), ("2027-01-17", "2027-01-24"), ("2027-02-03", "2027-02-03"), ("2027-02-09", "2027-02-09")]
    assert "odd" in e[3] and not any("odd" in x for x in e if x is not e[3])
    assert agenda.mended("إنتباء الدروس بنتائح الهائية فنرة") == "انتهاء الدروس بنتائج النهائية فترة" and agenda.mended("قهوة وشاي") == "قهوة وشاي"


def test_lists_that_are_no_calendar():
    bank = [["Date", "Libellé", "Débit", "Solde"]] + [[f"0{n}/03/2026", "Achat de lampes", "12,00", "400,00"] for n in range(1, 9)]
    assert agenda.read(book(bank, "Relevé de compte"), []) is None
    past = [["When", "What"]] + [[f"0{n}/03/2020", "The lamp was lit"] for n in range(1, 9)]
    assert agenda.read(book(past, "Log of the tower"), []) is None
    assert agenda.read({**book(EXAMS), "private": "x"}, []) is None and agenda.read(book(EXAMS[:3]), []) is None


def test_days_in_a_few_words():
    d = dt.date
    assert agenda.days("du 3 au 9 mars 2027") == ([d(2027, 3, 3), d(2027, 3, 9)], True)
    assert agenda.days("15, 16 et 20/01/2027")[0] == [d(2027, 1, 15), d(2027, 1, 16), d(2027, 1, 20)]
    assert agenda.days("Monday 5 October", [2026, 2027])[0] == [d(2026, 10, 5)] and agenda.days("12 h 30")[0] == []
    assert agenda.hours("de 08h30 à 10h00") == ("08:30", "10:00") and agenda.hours("2027-02-03") == ("", "")


@pytest.fixture
def out(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "library.js").write_text('window.LIBRARY={"papers":[{"id":"aaaaaaaaaaaa","title":"Calendrier","added":"1","kind":"Administrative","file":"x.pdf"}]};', encoding="utf-8")
    (tmp_path / "data" / "facts.js").write_text('window.FACTS=' + json.dumps({"of": {"a" * 12: {"agenda": {"n": 4, "from": "2026-01-01", "to": "2999-01-01"}}}}) + ";", encoding="utf-8")
    return tmp_path


def test_marking_changing_and_taking_back(out):
    e = [{"say": "Lamp test", "from": "2030-01-04", "time": "08:30", "end": "10:00", "book": "a" * 12, "set": "Plan"}, {"say": "Holiday", "from": "2030-02-01", "to": "2030-02-09"}]
    assert agenda.add(out, e) == 2 and agenda.add(out, e) == 0, "the same date is not marked twice"
    l = agenda.load(out)["events"]
    agenda.change(out, l[0]["id"], {"say": "Lamp exam", "from": "2030-01-05", "to": "2030-01-01"})
    x = agenda.load(out)["events"][0]
    assert x["say"] == "Lamp exam" and x["from"] == x["to"] == "2030-01-05" and x["set"] == "Plan" and x["book"] == "a" * 12
    gone = agenda.drop(out, {l[0]["id"]})
    assert len(agenda.load(out)["events"]) == 1
    agenda.back(out, gone)
    agenda.back(out, gone)
    assert len(agenda.load(out)["events"]) == 2
    for bad in ({"say": "", "from": "2030-01-01"}, {"say": "x", "from": "soon"}):
        with pytest.raises(ValueError):
            agenda.add(out, [bad])
    assert "calendar.json" in vault.FILES, "it is in the daily copies"
    t = agenda.ics(agenda.load(out)["events"]).decode()
    assert t.startswith("BEGIN:VCALENDAR") and "DTEND;VALUE=DATE:20300210" in t and all(len(x.encode()) <= 75 for x in t.split("\r\n"))


def test_she_proposes_once_and_tells_the_evening_before(out):
    assert [r["act"][1] for r in aide.brief(out)["rows"] if r["kind"] == "agenda"] == ["calendar/from/" + "a" * 12]
    remind.settings(out, {"quiet": [0, 0]})
    first = remind.due(out)
    assert [r["go"] for r in first if r["kind"] == "calendar"] == ["calendar/from/" + "a" * 12] and not [r for r in remind.due(out) if r["kind"] == "calendar"]
    agenda.answer(out, "a" * 12, "no")
    assert not [r for r in aide.brief(out)["rows"] if r["kind"] == "agenda"]
    day = dt.datetime.now().replace(hour=18, minute=0) + dt.timedelta(1)
    agenda.add(out, [{"say": "Lamp test", "from": day.date().isoformat(), "time": "20:30"}])
    remind.settings(out, {"quiet": [23, 5], "files": False})
    eve = remind.due(out, day - dt.timedelta(1))
    assert len(eve) == 1 and "Tomorrow" in eve[0]["title"] and "20:30 Lamp test" in eve[0]["text"] and remind.due(out, day - dt.timedelta(1)) == []
    agenda.add(out, [{"say": "Late idea", "from": day.date().isoformat()}])
    assert [r["text"] for r in remind.due(out, day - dt.timedelta(1))] == ["Late idea"]
    assert "Today" in remind.due(out, day.replace(hour=8))[0]["title"]
    remind.settings(out, {"days": False})
    agenda.add(out, [{"say": "Second", "from": (day.date() + dt.timedelta(5)).isoformat()}])
    assert remind.due(out, day + dt.timedelta(5)) == []


def test_she_answers_from_the_calendar(out):
    t = dt.date.today()
    agenda.add(out, [{"say": "Atelier C++", "nature": "Examen", "from": (t + dt.timedelta(1)).isoformat(), "time": "08:30"}, {"say": "عطلة الشتاء", "from": (t + dt.timedelta(40)).isoformat()}])

    class Mind:
        def choice(self):
            return None
    say = lambda q: [e for r in spirit.respond(Mind(), out, {"text": q}) for e in r.get("days", [])]
    assert [e["say"] for e in say("quand est l'examen de C++ ?")] == ["Atelier C++"] == [e["say"] for e in say("when is my c++ exam?")]
    assert [e["say"] for e in say("what do I have tomorrow?")] == ["Atelier C++"] and [e["say"] for e in say("متى عطلة الشتاء")] == ["عطلة الشتاء"]
    assert say("when is the lighthouse party?") == []


def test_each_day_has_its_own_name():
    """The name of the first day says nothing about the year of the last one."""
    d = lambda t: [x.isoformat() for x in agenda.days(t, [2026, 2027])[0]]
    assert d("du lundi 21 décembre au mardi 5 janvier") == ["2026-12-21", "2027-01-05"]
    assert d("من الاثنين 21 ديسمبر إلى الثلاثاء 5 جانفي") == ["2026-12-21", "2027-01-05"]
    assert d("mardi 5 janvier et mercredi 6 janvier") == ["2027-01-05", "2027-01-06"]
    assert d("du lundi 4 au 5 janvier") == ["2027-01-04", "2027-01-05"]
    assert d("lundi 5 janvier") == ["2026-01-05"] and d("5 janvier, lundi") == ["2026-01-05"]          # alone, the name still decides between the years
