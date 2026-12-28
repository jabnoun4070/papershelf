"""Several services behind keys: which model for what, going on when one is full, what each may see, and what is remembered. All texts and people are invented."""
import datetime as dt
import json
import time

import pytest
from fake_mind import Mind

from papershelf import library, locker, minds, spirit, talk, wishes

MODELS = {
    "gemini": "gemini-3.8-flash gemini-3.7-flash gemini-2.5-flash antigravity-preview-latest gemini-2.5-pro gemini-3.1-flash-lite gemini-3.5-flash-lite gemini-3.1-pro-preview gemini-4-argon gemini-4-hydrogen gemini-decision-1 gemini-flash-latest gemini-nano-banana-3 gemini-omni-1.1-flash gemma-4-31b-it genie-4".split(),
    "groq": "openai/gpt-oss-120b qwen/qwen3.8-27b allam-2-7b canopylabs/orpheus-v1-english openai/gpt-oss-20b".split(),
    "openrouter": "z-ai/glm-5.3:free google/gemma-4-31b-it:free google/gemma-4-26b-a4b-it:free nvidia/nemotron-3-ultra-550b-a55b:free nvidia/nemotron-3.5-super-vl:free liquid/lfm-3-1.7b:free ~z-ai/glm-latest:free scaledown/toolcall:free aion-labs/aion-2.0 anthropic/claude-opus-5 anthropic/claude-haiku-5.5:batch".split(),
    "mistral": "mistral-medium-latest mistral-large-latest mistral-small-latest codestral-latest".split()}
KEYS = {"gemini": "AI" + "a" * 30, "groq": "gsk_" + "b" * 30, "openrouter": "sk-or-" + "c" * 30, "mistral": "d" * 32}


@pytest.fixture
def four(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERSHELF_MODELS", str(tmp_path / "models"))
    monkeypatch.setattr(spirit, "OLLAMA", "http://127.0.0.1:9")
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    (src / "cat.txt").write_text("The cat of the teacher sleeps on the roof of the school every morning.", encoding="utf-8")
    library.build(src, out, use_ocr=False, jobs=1, log=lambda *_: None)
    sp = spirit.Spirit(out)
    there = {}
    for k in KEYS:
        there[k] = Mind(KEYS[k], (lambda n: lambda t: f"{n} says it [1].")(k), MODELS[k])
        monkeypatch.setitem(minds.PLACES, k, {**minds.PLACES[k], "url": there[k].url})
        minds.add(out, sp, k, KEYS[k])
    yield sp, out, there
    for m in there.values():
        m.shutdown()


ASK = [{"role": "user", "content": "hello"}]


def test_the_right_model_for_the_work(four):
    sp, out, there = four
    line = lambda *a: [(c["place"], c["model"].split("/")[-1]) for c in minds.line(out, sp, *a)]
    assert line("strong", True)[:3] == [("groq", "gpt-oss-120b"), ("groq", "qwen3.8-27b"), ("groq", "gpt-oss-20b")] and len(line("strong", True)) == 3, "books go only to the one that does not learn"
    assert line("light", False)[0] == ("gemini", "gemini-3.5-flash-lite"), "the one with the largest allowance does the small things"
    assert {p for p, _ in line("strong", False)} == set(KEYS) and not [m for _, m in line("strong", False) if any(x in m for x in ("pro", "argon", "omni", "banana", "genie", "opus", "orpheus", "batch", "vl", "lfm", "decision", "toolcall"))]
    a = {r["id"]: r for r in minds.about(out, sp)}
    assert "anthropic/claude-opus-5" in a["openrouter"]["paid"] and not any("orpheus" in m for m in a["groq"]["models"]) and a["groq"]["place"] == 1 and a["mistral"]["see"] == "words"


def test_it_goes_on_when_one_is_full_and_comes_back(four):
    sp, out, there = four
    assert sp.whole(ASK) == "groq says it [1]." and sp.by["name"] == "gpt-oss-120b (Groq)"
    there["groq"].full = {"openai/gpt-oss-120b": 429}
    there["groq"].why = b'{"error": {"message": "Rate limit reached on requests per day (RPD): Limit 100"}}'
    there["groq"].head = {"retry-after": "900"}
    n = len(there["groq"].asked)
    assert sp.whole(ASK, books=False) == "gemini says it [1]." and sp.whole(ASK, books=True) == "groq says it [1]." and sp.by["name"].startswith("qwen3.8"), "words go to the next place, books to another model of the same place"
    assert len(there["groq"].asked) == n + 2, "a full model is not asked again and again"
    use = next(r for r in minds.about(out, sp) if r["id"] == "groq")["use"]
    assert use[0]["kind"] == "full" and 800 < use[0]["until"] - time.time() <= 901
    there["groq"].full, there["groq"].head = {}, {"x-ratelimit-remaining-requests": "41", "x-ratelimit-limit-requests": "100"}
    minds._note(sp, lambda d: d["rest"].update({"groq|openai/gpt-oss-120b": [time.time() - 1, "full", ""]}))
    assert sp.whole(ASK) == "groq says it [1]."
    use = next(r for r in minds.about(out, sp) if r["id"] == "groq")["use"][0]
    assert use["left"] == 41 and use["day"] == 100 and use["n"] == 2 and not use["until"]


def test_broken_off_refused_silent(four):
    sp, out, there = four
    there["groq"].breaks = True
    words = list(sp.say(ASK, books=False))
    assert spirit.AGAIN in [w for w in words if w is spirit.AGAIN] and "".join(words[words.index(next(w for w in words if w is spirit.AGAIN)):]) == "gemini says it [1]."
    there["groq"].breaks = False
    minds._forget(sp, "groq")
    there["groq"].fail = 401
    assert sp.whole(ASK, books=False).startswith("gemini")
    a = next(r for r in minds.about(out, sp) if r["id"] == "groq")["use"]
    assert all(u["kind"] == "key" for u in a), "a refused key stops the whole place"
    there["gemini"].shutdown()
    there["gemini"].server_close()
    assert sp.whole(ASK, books=False).startswith("openrouter")
    for k in ("openrouter", "mistral"):
        there[k].fail, there[k].why = 429, b'{"error": {"message": "free-models-per-day"}}'
    with pytest.raises(ValueError, match="All your services"):
        sp.whole(ASK, books=False)
    with pytest.raises(ValueError):
        sp.whole(ASK, books=True)


def test_a_moment_is_waited_for(four, monkeypatch):
    sp, out, there = four
    slept = []
    monkeypatch.setattr(spirit.time, "sleep", lambda s: (slept.append(s), minds._forget(sp, "groq"), there["groq"].full.clear()))
    there["groq"].full = {m: 429 for m in MODELS["groq"]}
    there["groq"].head = {"retry-after": "3"}
    assert sp.whole(ASK, books=True).startswith("groq") and slept and slept[0] < 4


def test_pauses():
    assert minds._seconds("2m59.56s") == pytest.approx(179.56) and minds._seconds("7.66s") == 7.66 and minds._seconds("120") == 120 and minds._seconds("1h2m") == 3720 and minds._seconds("80ms") == pytest.approx(.08) and minds._seconds("") == 0 and minds._seconds("soon") == 0
    assert minds._pause({"retry-after": "12"}, "") == 12 and minds._pause({}, "") == 45
    assert minds._pause({}, '{"quotaId": "GenerateRequestsPerDayPerProject", "retryDelay": "20s"}') > 60, "a limit of the day is not over in twenty seconds"
    assert 50 < minds._pause({"x-ratelimit-reset": str(int((time.time() + 60) * 1000))}, "") <= 60


def test_answers_from_books_and_what_is_said_when_all_are_full(four):
    sp, out, there = four
    ask = lambda q, **k: list(spirit.respond(sp, out, {"text": q, **k}))
    rows = ask("Where does the cat sleep?")
    assert "".join(r.get("say", "") for r in rows) == "groq says it [1]." and rows[-1]["by"].endswith("(Groq)")
    n = len(there["groq"].asked)
    rows = ask("where does the cat sleep")
    assert any(r.get("kept") for r in rows) and len(there["groq"].asked) == n, "the same question on the same pages is not asked twice"
    there["groq"].breaks = True
    there["groq"].full = {}
    rows = ask("Where does the cat of the teacher sleep in the morning?")
    assert any(r.get("over") for r in rows) and any(r.get("note") for r in rows) and any((r.get("from") or [{}])[0].get("title") for r in rows), "the pages stay when no mind may finish"
    assert not [k for k in ("gemini", "openrouter", "mistral") if "roof" in json.dumps(there[k].asked)], "no passage went to one that learns"
    minds.drop(out, sp, "groq")
    rows = ask("Where does the old cat sleep?")
    assert {x["id"] for r in rows for x in r.get("allow", [])} == {"gemini", "openrouter", "mistral"} and "roof" not in json.dumps(there["gemini"].asked)


def test_older_arrangement_is_tuned_once(four):
    sp, out, there = four
    s = sp.settings()
    sp.keep(tuned=0, order=None, cloud="mistral", places={k: {"url": "", "model": MODELS[k][0], "models": MODELS[k]} for k in ("mistral", "gemini", "groq", "openrouter")})
    assert minds.tune(out, sp) and not minds.tune(out, sp)
    s = sp.settings()
    assert s["cloud"] == "groq" and s["order"][0] == "groq" and all(v["model"] == "" for v in s["places"].values()) and s["places"]["gemini"]["see"] == "words" and s["places"]["groq"]["see"] == "books"
    sp.keep(tuned=0, cloud="", places=s["places"])
    minds.tune(out, sp)
    assert sp.settings()["cloud"] == "" and minds.line(out, sp) == [], "who keeps everything on this computer stays there"
    for k in ("groq", "openrouter", "mistral"):
        locker.put(out, "mind-" + k, "")
    sp.keep(tuned=0, cloud="gemini", places={"gemini": {"model": "gemini-3.7-flash", "models": MODELS["gemini"]}})
    minds.tune(out, sp)
    assert sp.settings()["places"]["gemini"]["see"] == "books" and sp.settings()["places"]["gemini"]["model"] == "gemini-3.7-flash", "the only mind does not fall silent, and a chosen model stays"


# ---------- wishes ----------
@pytest.mark.parametrize("q,act", [("write an email to Sami to say the meeting moved to Monday", "email"), ("écris un mail à mon collègue pour le remercier", "email"), ("اكتب رسالة الى المدير لطلب اجازة", "email"), ("reply to the last email from Ada", "reply"),
                                   ("verify this email in the writing tool", "check"), ("can you check the grammar of my text", "check"), ("make it shorter", "change"), ("translate this page to french", "translate"), ("switch to french", "speak"), ("ترجمها الى الفرنسية", "translate"), ("اختصرها", "change"), ("raccourcis-le", "change"), ("what files did i add this week", "recent"),
                                   ("make a quiz from the c++ course", "quiz"), ("thank you!", "thanks"), ("who are you", "who"), ("rename this file", "name"), ("write a cover letter", "template"), ("send this by email", "share"), ("remind me to write an email tomorrow", "remind"), ("find the email of the bank", "go")])
def test_wishes_without_a_mind(q, act):
    assert (spirit.understand(q) or {}).get("act") == act


def test_the_answer_of_a_mind_is_read_with_care():
    assert wishes.read('Sure!\n```json\n{"steps": [{"act": "email", "to": "Ada", "text": "x"}, {"act": "format the disk", "to": "", "text": ""}], "question": ""}\n```')["steps"] == [{"act": "email", "to": "Ada", "text": "x"}]
    assert wishes.read("no json here") == {"steps": [], "question": ""} and wishes.read('{"act": "talk", "to": "", "text": "Hi"}')["steps"][0]["act"] == "talk" and wishes.read('{"steps": [{"act": "go"') == {"steps": [], "question": ""}
    assert [s["act"] for s in wishes.steps_of({"steps": [{"act": "summary", "to": "", "text": "cat"}, {"act": "convert", "to": "docx", "text": ""}, {"act": "go", "to": "the moon", "text": ""}]}, "x")] == ["summary", "convert"]


def test_emails_are_written_here_and_sent_by_nobody(four):
    sp, out, there = four
    from papershelf import drafts, forms
    forms.keep(out, {"name": "Mira Fern"})
    ask = lambda q, **k: list(spirit.respond(sp, out, {"text": q, **k}))
    there["groq"].answer = lambda t: "Subject: New day for the meeting\n\nHello Sami,\n\nThe meeting moved to Monday.\n\nBest regards,\n[Your name]"
    rows = ask("write an email to Sami to say the meeting moved to Monday")
    d = next(r["draft"] for r in rows if r.get("draft"))
    assert d["title"] == "New day for the meeting" and d["text"].endswith("Best regards,\nMira Fern") and d["mail"] and drafts.load(out, d["id"])["text"].strip() == d["text"]
    assert "Mira" not in json.dumps(there["groq"].asked), "her name is put under the letter here"
    there["groq"].answer = lambda t: "Hello Sami,\n\nMonday it is.\n\nBest regards,\nMira Fern" if t.startswith("What to change") else "?"
    e = next(r["draft"] for r in ask("make it shorter") if r.get("draft"))
    assert e["id"] == d["id"] and "Monday it is" in e["text"] and len(drafts.past(out, d["id"])) == 1, "the same text, and its earlier form is kept"
    rows = ask("check this email")
    assert any(r.get("go") == f"writing/{d['id']}" for r in rows) and any(r.get("go") == f"writing/{d['id']}" for r in ask("check my email")) and spirit.understand("check my email")["to"] == "mail"
    rows = ask("write an email to the director")
    assert "What must it say" in rows[0]["say"] and talk.waiting(out)
    there["groq"].answer = lambda t: "Subject: Absence\n\nI am ill." if "I am ill" in t and "director" in t else "?"
    assert next(r["draft"]["title"] for r in ask("I am ill until Friday, I am sorry") if r.get("draft")) == "Absence" and not talk.waiting(out)
    for m in there.values():
        m.fail = 503
    rows = ask("write an email to Sami to say the lamp is broken")
    d = next(r["draft"] for r in rows if r.get("draft"))
    assert any(r.get("note") for r in rows) and "The lamp is broken." in d["text"] and d["text"].startswith("Hello Sami")


def test_a_mind_chooses_the_steps(four):
    sp, out, there = four
    ask = lambda q, **k: list(spirit.respond(sp, out, {"text": q, **k}))
    there["gemini"].answer = lambda t: json.dumps({"steps": [{"act": "summary", "to": "", "text": "cat"}, {"act": "convert", "to": "docx", "text": ""}], "question": ""})
    there["groq"].answer = lambda t: "The cat sleeps on the roof."
    rows = ask("sum up the text about the cat and make it a word file")
    assert next(r["made"] for r in rows if r.get("made")).endswith(".docx") and "The cat sleeps on the roof." in "".join(r.get("say", "") for r in rows)
    assert "roof" not in json.dumps(there["gemini"].asked), "the one that plans sees the wish, not the book"
    there["gemini"].answer = lambda t: '{"steps": [], "question": "Which file do you mean?"}'
    assert ask("do the thing with the blue one")[1]["say"] == "Which file do you mean?"
    there["gemini"].answer = lambda t: '{"steps": [{"act": "talk", "to": "", "text": "I am fine."}], "question": ""}'
    assert "I am fine." in "".join(r.get("say", "") for r in ask("tell me how your evening goes"))
    for m in there.values():
        m.fail = 503
    rows = ask("the cat on the roof")
    assert any(r.get("note") for r in rows) and any(r.get("books") for r in rows), "no mind answers: she looks among the books"


# ---------- memory ----------
def test_the_conversation_goes_with_her(four):
    sp, out, there = four
    list(spirit.respond(sp, out, {"text": "Where does the cat sleep?"}))
    seen = []

    def plan(t, d):
        seen.append(d["messages"])
        return '{"steps": [{"act": "talk", "to": "", "text": "Yes."}], "question": ""}'
    there["gemini"].answer = plan
    list(spirit.respond(spirit.Spirit(out), out, {"text": "and the dog too"}))
    said = json.dumps(seen[0])
    assert "Where does the cat sleep?" in said and "groq says it" not in said, "after a restart another mind knows what was asked, but not what the books said"
    assert "groq says it" in json.dumps(talk.past(out, True))
    talk.add(out, {"t": "secret of the mail", "mail": True})
    assert "secret" not in json.dumps(talk.past(out, True))
    for n in range(20):
        talk.add(out, {"t": f"word {n}"})
    there["groq"].answer = lambda t: "They spoke of a cat."
    talk.shorten(out, sp)
    d = talk.load(out)
    assert d["gist"] == "They spoke of a cat." and talk.past(out, True)[0]["content"].endswith("They spoke of a cat.") and not [m for m in talk.past(out, False) if "spoke of a cat" in m["content"]], "a sum of what books said is kept from those that learn"
    talk.clear(out)
    assert not talk.load(out)["rows"] and not (out / "talk.json").exists()


def test_what_leans_on_what_was_said():
    f = spirit._flat
    assert all(talk.leans(q, f(q)) for q in ("and in French?", "make it shorter", "et lui ?", "why?", "وماذا عن هذا")) and not any(talk.leans(q, f(q)) for q in ("Where does the cat of the teacher sleep?", "what is the price of the lamp in the invoice"))


def test_old_words_leave(tmp_path):
    for n in range(100):
        talk.add(tmp_path, {"t": f"w{n}"})
    d = talk.load(tmp_path)
    assert len(d["rows"]) == talk.KEEP and d["rows"][-1]["t"] == "w99"
    old = (dt.datetime.now() - dt.timedelta(days=3)).isoformat(timespec="seconds")
    from papershelf import vault
    vault.save(tmp_path / "talk.json", {**d, "rows": [{**r, "at": old} for r in d["rows"]]})
    assert talk.recent(tmp_path) == []
