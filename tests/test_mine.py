"""What Warqa understands of the reader's own days, reminders and mail, also misspelt. Everything is invented."""
import datetime as dt

import pytest

from papershelf import agenda, aide, mine, spirit

DAY = dt.date(2026, 12, 28)                     # a Monday


def hear(q):
    return aide.understand(q, spirit._flat(q), "")


@pytest.mark.parametrize("q", ["what's on my calander", "what's on my calendar?", "whats in my calender", "what is on the calendar", "do i have anything on my agenda", "mon calandrier ?", "qu'est-ce qu'il y a dans mon calendrier ?",
                               "ما في تقويمي؟", "ماذا يوجد في تقويمي", "my schedule", "tell me what is in my calendar", "read me my calendar please", "calandar"])
def test_the_calendar_in_any_words(q):
    w = hear(q)
    assert w and (w["act"] == "days" and w["open"]) or w == {"act": "go", "to": "calendar"}, (q, w)


@pytest.mark.parametrize("q,a,b", [
    ("what is on my calander tommorow", "2026-12-29", "2026-12-29"), ("do i have something tommorow", "2026-12-29", "2026-12-29"), ("am I free on thursday", "2026-12-31", "2026-12-31"), ("what do i have on january", "2027-01-01", "2027-01-31"),
    ("anything next week?", "2027-01-04", "2027-01-10"), ("suis-je libre jeudi", "2026-12-31", "2026-12-31"), ("ai-je quelque chose cette semaine", "2026-12-28", "2027-01-03"), ("what is planned next month", "2027-01-01", "2027-01-31"),
    ("qu'est ce que j'ai le 7 janvier", "2027-01-07", "2027-01-07"), ("ماذا عندي غدا", "2026-12-29", "2026-12-29"), ("هل عندي شيء الاسبوع القادم", "2027-01-04", "2027-01-10"), ("my calendar for december", "2026-12-28", "2026-12-31"),
    ("what do i have the day after tomorrow", "2026-12-30", "2026-12-30"), ("do i have anything this weekend", "2027-01-02", "2027-01-03"), ("my agenda for march", "2027-03-01", "2027-03-31")])
def test_the_days_that_are_meant(q, a, b):
    w = mine.understand(" ".join("".join(c if c.isalnum() else " " for c in spirit._flat(q)).split()), DAY)
    assert w and (w["act"], w["from"], w["to"]) == ("days", a, b), (q, w)


@pytest.mark.parametrize("q,to", [("any new emial?", "mail"), ("how many mails do i have", "mail"), ("my unread emails", "mail"), ("combien de courriels ai-je", "mail"), ("show me my remiders", "reminders"), ("mes rappels", "reminders"), ("what are my reminders", "reminders")])
def test_mail_and_reminders(q, to):
    assert hear(q) == {"act": "go", "to": to}


@pytest.mark.parametrize("q", ["what is a calendar", "find the calendar of the university", "what is the research agenda of this paper", "what is the remainder of 7 by 3", "who wrote the paper of march 2020", "what happened in january 2021", "explain the scheduling of tasks",
                               "what is monday", "email address of the author", "how does the week number work", "what may cause noise", "which papers speak of today's models", "open the course", "summary of the calendar"])
def test_questions_for_the_books_stay_with_the_books(q):
    w = hear(q)
    assert not w or w["act"] not in ("days", "mark") and w.get("to") not in ("mail", "calendar", "reminders"), (q, w)


def test_mending_touches_only_its_few_words():
    assert mine.mend("the calander of tommorow") == "the calendar of tomorrow" and mine.mend("a remider by emial") == "a reminder by email"
    same = "the remainder of the lantern was marked in the calendars by monday people who mailed a march of weekly semantic augmented model"
    assert mine.mend(same) == same


def test_said_becomes_a_date(monkeypatch):
    e = agenda.said("put the lamp exam on my calander on 12 january at 9")
    assert (e["say"], e["from"][5:], e["time"]) == ("The lamp exam", "01-12", "09:00")
    e = agenda.said("ajoute la réunion du phare dans mon calendrier le 3 mars")
    assert (e["say"], e["from"][5:], e["time"]) == ("La réunion du phare", "03-03", "")
    e = agenda.said("Add 14 march 15:30 boat day to my calendar")
    assert (e["say"], e["from"][5:], e["time"]) == ("Boat day", "03-14", "15:30")
    assert agenda.said("put the exam on my calendar") is None and hear("put the exam on my calendar on 12 january")["act"] == "mark"


class Mind:
    def choice(self):
        return None


def test_she_answers(tmp_path):
    out = tmp_path
    (out / "data").mkdir()
    (out / "data" / "library.js").write_text('window.LIBRARY={"papers":[{"id":"aaaaaaaaaaaa","title":"Calendrier","added":"1","kind":"Administrative","file":"x.pdf"}]};', encoding="utf-8")
    (out / "data" / "facts.js").write_text('window.FACTS={"of":{"aaaaaaaaaaaa":{"agenda":{"n":4,"from":"2026-01-01","to":"2999-01-01"}}}};', encoding="utf-8")
    ask = lambda q: list(spirit.respond(Mind(), out, {"text": q}))
    r = ask("what's on my calander")
    assert "still empty" in r[0]["say"] and r[0]["cards"][0]["act"][1] == "calendar/from/aaaaaaaaaaaa", "an empty calendar, and one that waits among the files"
    r = ask("put the lamp test on my calendar tomorrow at 9")
    assert r[0]["marked"]["say"] == "The lamp test" and agenda.load(out)["events"][0]["time"] == "09:00"
    assert "already" in ask("put the lamp test on my calendar tomorrow at 9")[0]["say"]
    assert [e["say"] for e in ask("what's on my calander")[0]["days"]] == ["The lamp test"] == [e["say"] for e in ask("do i have a test tommorow?")[0]["days"]]
    assert "no such date" in ask("do i have a meeting tomorrow?")[0]["say"] and "none" in ask("do i have a meeting on 3 march?")[0]["say"] and "which day" in ask("put the boat on my calendar")[0]["say"]
