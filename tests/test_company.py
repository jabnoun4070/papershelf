"""Warqa as company: small talk, questions that are not for the books, mails told in short, and a conversation that stays. All names and mails are invented."""
import json
import time

import pytest

from papershelf import company, post, spirit, talk
from test_minds import four  # noqa: F401  (the library with one book and four services)

SAID = lambda rows: "".join("" if r.get("over") else r.get("say", "") for r in rows)


def ask(sp, out, q, **k):
    return list(spirit.respond(sp, out, {"text": q, **k}))


@pytest.mark.parametrize("q,about", [("what's your name?", "name"), ("Comment tu t'appelles ?", "name"), ("ما اسمك؟", "name"), ("how are you?", "how"), ("ça va ?", "how"), ("كيف حالك؟", "how"), ("are you asleep?", "sleep"), ("réveille-toi", "sleep"), ("tell me a joke", "joke"), ("what time is it?", "now"), ("Quelle heure est-il ?", "now"), ("I'm tired", "low"), ("good morning Warqa", "day")])
def test_small_talk_is_no_search(four, q, about):
    sp, out, there = four
    assert spirit.understand(q) == {"act": "me", "about": about}
    n = sum(len(m.asked) for m in there.values())
    rows = ask(sp, out, q)
    assert SAID(rows) and not any(r.get("from") or r.get("books") for r in rows), "no pages for a word between friends"
    assert sum(len(m.asked) for m in there.values()) == n, "and no service was asked"


def test_her_name_is_the_one_she_was_given(four):
    sp, out, _ = four
    sp.keep(name="Safa")
    assert "Safa" in SAID(ask(sp, out, "What is your name?"))


@pytest.mark.parametrize("q", ["what is your name for this function in my code?", "how are the marks of my students?", "what time is the exam?", "tell me a joke from this book", "read the last chapter", "what does the author say?", "summarize the chapter on message queues", "what did Knuth write about sorting?"])
def test_real_questions_are_not_small_talk(q):
    assert company.understand(q, spirit._flat(q)) is None


def test_a_question_that_the_books_do_not_answer_is_answered(four):
    sp, out, there = four

    def mind(t, d):
        return "NOTHING" if "numbered passages" in d["messages"][0]["content"] else "Usually 8 to 15 dinars. I cannot see today's price."
    for m in there.values():
        m.answer = mind
    rows = ask(sp, out, "how much for a cat pizza?")           # “cat” stands in the book, so there are pages that come close
    assert SAID(rows[[n for n, r in enumerate(rows) if r.get("over")][-1]:]).startswith("Usually 8 to 15 dinars")
    assert any(r.get("own") for r in rows) and any(r.get("drop") for r in rows), "it is marked as her own, and the pages are gone"
    assert "come close" not in json.dumps(rows)
    last = talk.load(out)["rows"][-1]
    assert last["t"].startswith("Usually") and not last.get("see")


def test_what_is_not_in_the_own_files_is_not_made_up(four):
    sp, out, there = four
    for m in there.values():
        m.answer = lambda t: "NOTHING"
    rows = ask(sp, out, "What does my file say about the price of the cat?")
    assert "not in them" in SAID(rows) and not any(r.get("own") for r in rows)


def test_no_passage_goes_along_when_she_only_talks(four):
    sp, out, there = four
    for m in there.values():
        m.answer = lambda t, d: "NOTHING" if "numbered passages" in d["messages"][0]["content"] else "Tokyo."
    ask(sp, out, "What is the capital of Japan, dear cat?")
    free = [d for m in there.values() for d in m.asked if "small fairy" in d["messages"][0]["content"]]
    assert free and "roof" not in json.dumps(free)


def test_the_conversation_can_be_opened_again(four):
    sp, out, there = four
    there["groq"].answer = lambda t: "On the roof [1]."
    ask(sp, out, "Where does the cat sleep?")
    me, she = talk.load(out)["rows"][-2:]
    assert me["t"] == "Where does the cat sleep?" and she["me"] and she["t"] == "On the roof [1]."
    assert she["see"][0][1] and she["see"][0][2] == 1 and she["cited"] == [1], "the pages can be opened from it"


# ---------- mails ----------
def mail(i, name, subj, text, kind="work", big=1, **k):
    return {"id": i, "name": name, "addr": f"{name.lower()}@example.org", "subj": subj, "at": time.time() - 60 * i, "kind": kind, "big": big, "seen": 0, "read": 0, "text": text, "now": text, "hints": [], **k}


@pytest.fixture
def letters(monkeypatch):
    M = [mail(1, "Ada", "The meeting", "The meeting of the lamp club moves to the 3rd of March at ten. Please say by Friday whether you can come. " * 3, hints=[{"id": 5, "say": "meeting", "day": "2999-03-03", "time": "10:00", "state": "new"}]),
         mail(2, "Bank", "Your code", "Your code is 123456", kind="code"), mail(3, "Prize", "You won", "Press here at once. " * 30, kind="doubt")]
    monkeypatch.setattr(post, "any_", lambda out: True)
    monkeypatch.setattr(post, "listing", lambda out, kind="", n=60, addr="", q="", **k: {"rows": [m for m in M if (not addr or m["addr"] == addr) and (not q or q in m["name"].lower())][:n]})
    monkeypatch.setattr(post, "one", lambda out, i, look=True: next(m for m in M if m["id"] == i))
    monkeypatch.setattr("papershelf.wishes.person", lambda out, who: next(({"addr": m["addr"], "name": m["name"]} for m in M if m["name"].lower() in who.lower()), None))
    return M


def test_a_mail_is_told_in_short_with_its_days(four, letters):
    sp, out, there = four
    there["groq"].answer = lambda t: "The meeting moves to 3 March; Ada wants an answer by Friday."
    rows = ask(sp, out, "Sum up the last mail from Ada")
    assert "Ada" in SAID(rows) and "wants an answer by Friday" in SAID(rows)
    r = next(r for r in rows if r.get("mail"))
    assert r["mail"]["id"] == 1 and r["hints"][0]["day"] == "2999-03-03"
    assert not [k for k in ("gemini", "openrouter", "mistral") if "lamp club" in json.dumps(there[k].asked)], "only a mind that may see the books gets a mail"


def test_codes_and_traps_go_to_no_mind(four, letters):
    sp, out, there = four
    rows = ask(sp, out, "sum up my 3 last mails")
    everything = json.dumps([m.asked for m in there.values()])
    assert "123456" not in everything and "Press here" not in everything and "123456" not in SAID(rows)
    assert "trap" in SAID(rows) and "code to sign in" in SAID(rows)


def test_without_a_mind_the_first_lines_are_read(four, letters, monkeypatch):
    sp, out, _ = four
    monkeypatch.setattr(sp, "choice", lambda: None)
    assert "moves to the 3rd of March" in SAID(ask(sp, out, "read me the last email"))
