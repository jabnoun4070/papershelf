"""The writing desk: mistakes, Word files, texts, citations, and minds behind a key. All texts are invented."""
import functools
import http.server
import json
import threading
import zipfile
from pathlib import Path

import pytest
from fake_mind import Mind

from papershelf import cite, drafts, locker, minds, parts, pen, spirit, vault

PACKS = Path(__file__).parent.parent / "packs"
BIB = """@article{dupont2020, title={Deep lamps for harbours}, author={Dupont, Marie and van der Berg, Jan and Smith, John A.}, journal={Journal of Light}, volume={12}, number={3}, pages={1--9}, year={2020}, doi={10.1/x}}
@inproceedings{fern2021, title={A tide model}, author={Fern, Ada}, booktitle={Proc. Tides}, year={2021}}
@inproceedings{fern2021b, title={Beta tides}, author={Fern, Ada}, booktitle={Proc. Tides}, year={2021}}"""


@pytest.fixture(scope="module", autouse=True)
def place(tmp_path_factory):
    m = pytest.MonkeyPatch()
    m.setenv("PAPERSHELF_MODELS", str(tmp_path_factory.mktemp("models")))
    yield m
    for h in pen.HELP.values():
        h.stop()
    m.undo()


@pytest.fixture(scope="module")
def packs(place):
    """The checkers come the way they come to a reader: over the network, with their sum checked."""
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(type("Q", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None}), directory=str(PACKS)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    place.setattr(pen, "FROM", f"http://127.0.0.1:{srv.server_address[1]}/")
    steps = []
    assert pen.fetch(["en", "fr", "ar"], lambda *a: steps.append(a)) == "The checkers are ready." and steps
    assert all(pen.here(x) for x in pen.PACKS)
    srv.shutdown()


def look(out, t, **k):
    return pen.check(out, [{"t": t, **k}])[0]


def fixed(out, t, **k):
    for _ in range(4):
        l = [x for x in look(out, t, **k)["issues"] if x["sure"]]
        if not l:
            return t
        t = pen.apply(t, l)
    return t


@pytest.mark.parametrize("wrong, right", [
    ("The student have finish the work.", "The student has finished the work."),
    ("This datasets is used for training a models.", "These datasets are used for training a model."),
    ("Its results shows that it works.", "Its results show that it works."),
    ("We see that every days in this papers.", "We see that every day in these papers."),
    ("It depends of the data, in the other hand.", "It depends on the data, on the other hand."),
    ("He explained me the idea and said me why.", "He explained to me the idea and told me why."),
    ("The number of students are high.", "The number of students is high."),
    ("I know the the answer .", "I know the answer."),
    ("Despite of the rain, we could of gone.", "Despite the rain, we could have gone."),
])
def test_english_rules(tmp_path, wrong, right):
    assert fixed(tmp_path, wrong, lang="en") == right


@pytest.mark.parametrize("t", ["A systems approach is a means of success.", "That models are good is known.", "This works well, and this helps us.", "The rich have a series of news.", "The analysis is finished; the police are here.", "If the model were better, he would have gone.", "It was successfully and carefully tested.", "A number of students are absent.", "These people have data that is new.", "a) first b) second", "He had had enough, and that that was true.", "The class has a bus."])
def test_right_english_is_left_alone(tmp_path, t):
    assert look(tmp_path, t, lang="en")["issues"] == []


def test_what_is_no_prose_is_left_alone(tmp_path):
    t = "See `the the code` and $a  a$ in [@key2020] at https://the.the/a  and **bold** words [1, 2]."
    assert [x["from"] for x in look(tmp_path, t, lang="en")["issues"]] == []
    t = r"As \cite{a} shows, $x$ \textbf{the student have} the the \label{the the} 5\% of it."
    assert [x["from"] for x in look(tmp_path, t, lang="en", tex=True)["issues"]] == ["the the"]
    assert len(pen.masked(t, True)) == len(t)


def test_french(tmp_path, packs):
    assert fixed(tmp_path, "Les élève a fini leur exercices hier. Cette problème est difficile.") == "Les élèves ont fini leurs exercices hier. Ce problème est difficile."
    r = look(tmp_path, "Les enfants prennent leur exercices, et ils mange.")
    assert r["lang"] == "fr"
    twin = next(x for x in r["issues"] if x.get("or"))      # one mistake with two ways out is one issue
    assert twin["give"] and twin["or"]["give"]
    assert look(tmp_path, "Le chercheur Zblorfk présente ses résultats.")["issues"] == []       # a name is no mistake
    w = look(tmp_path, "Le zorblax est ici.")["issues"]
    assert [(x["kind"], x["sure"]) for x in w] == [("word", False)]
    pen.keep(tmp_path, words=["zorblax"])
    assert look(tmp_path, "Le Zorblax est ici.")["issues"] == []


def test_arabic(tmp_path, packs):
    assert fixed(tmp_path, "ذهب الطلاب الي المدرسه و الاستاذ لم يكون موجودا, لاكن الدرس بدأ.") == "ذهب الطلاب إلى المدرسة والأستاذ لم يكن موجودا، لكن الدرس بدأ."
    assert look(tmp_path, "بدأ الدرس في الوقت المحدد، وكتب الطلاب ما فهموه.")["issues"] == []


def test_harper_and_known_words(tmp_path):
    t = "The softmax of teh model."
    l = [{"a": 4, "b": 11, "give": ["soft max"], "type": "Typo", "say": ""}, {"a": 15, "b": 18, "give": ["the"], "type": "Spelling", "say": "Did you mean to spell `teh` this way?"}]
    got = pen.check(tmp_path, [{"t": t, "lang": "en", "harper": l}])[0]["issues"]
    assert [(x["from"], x["kind"], x["sure"]) for x in got] == [("softmax", "word", False), ("teh", "word", False)]
    got = pen.check(tmp_path, [{"t": t, "lang": "en", "harper": l}], known=lambda w: {"softmax"})[0]["issues"]
    assert [x["from"] for x in got] == ["teh"]
    assert pen.check(tmp_path, [{"t": t, "lang": "en", "harper": [{"a": "x"}, 5, {"a": 0, "b": 999, "give": []}]}])[0]["issues"] == []


def test_between_and_whole():
    a, b = "The cat sit on mat.", "The cat sits on the mat."
    assert pen.apply(a, pen.between(a, b)) == b
    assert pen.apply("ab cd", pen.between("ab cd", "cd")) == "cd"
    w = pen.whole("The data-set is new. Our dataset grows. A dataset helps. The CNN works. A CNN learns. The LSTM (LSTM) is old.")
    assert {"forms", "short"} <= {x["what"] for x in w} and next(x for x in w if x["what"] == "forms")["best"] == "dataset"


def word(p, texts):
    from docx import Document
    d = Document()
    for t in texts:
        q = d.add_paragraph()
        for i, piece in enumerate(t):
            q.add_run(piece).bold = i % 2 == 1
    d.save(p)


def test_word_file(tmp_path):
    pytest.importorskip("docx")
    f, g = tmp_path / "a.docx", tmp_path / "b.docx"
    word(f, [["The stu", "dent ha", "ve a plan."], ["Second."]])
    rows = pen.word_read(f)
    assert [r["t"] for r in rows] == ["The student have a plan.", "Second."]
    e = [{"p": rows[0]["p"], "a": 12, "b": 16, "from": "have", "to": "has"}, {"p": rows[0]["p"], "a": 4, "b": 11, "from": "WRONG", "to": "x"}, {"p": "9.9", "a": 0, "b": 1, "from": "S", "to": "x"}]
    assert pen.word_write(f, g, e, tracked=True) == 1
    x = zipfile.ZipFile(g).read("word/document.xml").decode()
    assert x.count("<w:del ") == 2 and x.count("<w:ins ") == 1 and "delText" in x
    assert [r["t"] for r in pen.word_read(g)] == ["The student has a plan.", "Second."]
    assert parts.read(g, "b.docx").text().count("has a plan") == 1
    assert pen.word_write(f, g, e, tracked=False) == 1 and "<w:ins" not in zipfile.ZipFile(g).read("word/document.xml").decode()
    (tmp_path / "c.docx").write_bytes(b"no")
    with pytest.raises(ValueError):
        pen.word_read(tmp_path / "c.docx")


def test_texts_and_their_past(tmp_path):
    i = drafts.save(tmp_path, {"text": "", "title": " A  title "})["id"]
    drafts.save(tmp_path, {"id": i, "text": "One."})
    drafts.save(tmp_path, {"id": i, "text": "One. " + "Two. " * 200})
    assert drafts.load(tmp_path, i)["title"] == "A title" and drafts.past(tmp_path, i)[0]["text"] == "One."
    assert drafts.everything(tmp_path)[0]["words"] == 201
    for bad in ("../x", "zz", "", "0" * 8):
        with pytest.raises(ValueError):
            drafts.load(tmp_path, bad)
    with pytest.raises(ValueError):
        drafts.save(tmp_path, {"id": "0" * 8, "text": "x"})
    drafts.drop(tmp_path, i)
    assert drafts.everything(tmp_path) == []
    assert "writing" in vault.FOLDERS and "pen.json" in vault.FILES


def test_citations(tmp_path):
    refs = {r["key"]: r for r in cite.read_bib(BIB)}
    d = {"title": "T", "lang": "en", "refs": refs, "text": "As shown [@fern2021; @dupont2020], and by Fern [-@fern2021b] too [@nobody].\n\n## References\n"}
    t, rows, lost = drafts.cited({**d, "style": "ieee"})
    assert "[1, 2]" in t and lost == ["nobody"] and rows[1]["x"] == "M. Dupont, J. van der Berg, and J. A. Smith, “Deep lamps for harbours,” Journal of Light, vol. 12, no. 3, pp. 1–9, 2020, doi: 10.1/x."
    t, rows, _ = drafts.cited({**d, "style": "apa"})
    assert "(Fern, 2021a; Dupont et al., 2020)" in t and "Fern (2021b)" in t
    assert rows[0]["x"] == "Dupont, M., van der Berg, J., & Smith, J. A. (2020). Deep lamps for harbours. Journal of Light, 12(3), 1–9. https://doi.org/10.1/x"
    x = drafts.doc({**d, "style": "apa"})
    assert len(x.refs) == 3 and not [p for p in x.parts if p["k"] == "head"]      # the list brings its own heading


def test_files_from_a_text(tmp_path):
    class Room:
        out, folder = tmp_path, tmp_path / "f"

        def take(self, n):
            (tmp_path / "made").mkdir(exist_ok=True)
            return tmp_path / "made" / n
    refs = {r["key"]: r for r in cite.read_bib(BIB)}
    d = {"title": "Lamps", "text": "# First\n\nGood **words** [@fern2021] and $x^2$.\n", "refs": refs, "style": "ieee", "form": "md", "authors": "Ada Fern", "lang": "en"}
    for to in ("docx", "tex", "html", "md", "txt", "epub"):
        p = drafts.make(Room(), d, to, own=True)
        assert p.stat().st_size > 60 and ".." not in p.name, to
    z = zipfile.ZipFile(tmp_path / "made" / "Lamps.zip")
    assert any("\\cite{" in z.read(n).decode() for n in z.namelist() if n.endswith(".tex"))
    b = drafts.begin(Room(), path=tmp_path / "made" / "Lamps.docx", name="Lamps.docx")
    assert "Good **words**" in b["text"] and b["refs"] and "[@" in b["text"]
    with pytest.raises(ValueError):
        drafts.make(Room(), {**d, "text": " "}, "docx")


def test_mind_behind_a_key(tmp_path, place):
    m = Mind(answer=lambda t: "Shorter ⟦0⟧ now." if "⟦0⟧" in t else "Shorter now.")
    sp = spirit.Spirit(tmp_path)
    with pytest.raises(ValueError, match="does not accept"):
        minds.add(tmp_path, sp, "own", "wrong", m.url)
    with pytest.raises(ValueError, match="key of Groq"):
        minds.add(tmp_path, sp, "gemini", "gsk_" + "a" * 30)
    with pytest.raises(ValueError):
        minds.add(tmp_path, sp, "own", "x", "file:///etc")
    assert not sp.settings().get("cloud")
    got = minds.add(tmp_path, sp, "own", "sk-test", m.url)
    assert "text-embedding-3" not in got["models"] and sp.choice()["how"] == "key"
    assert "sk-test" not in json.dumps(sp.about(True)) and "sk-test" not in sp.file.read_text()
    assert sp.whole([{"role": "user", "content": "hello"}]) == "Shorter now."               # its thinking is not shown
    assert drafts.help_with(sp, "A long text with $x^2$ inside.", "short", "en") == "Shorter $x^2$ now."
    m.answer = lambda t: "It is gone."
    with pytest.raises(ValueError, match="was lost"):
        drafts.help_with(sp, "A long text with $x^2$ inside.", "short", "en")
    m.picky = True
    assert sp.whole([{"role": "user", "content": "hello"}]) == "It is gone."                  # asked again without what the place does not know
    m.picky, m.fail = False, 429
    with pytest.raises(ValueError, match="limit"):
        sp.whole([{"role": "user", "content": "hello"}])
    minds.drop(tmp_path, sp, "own")
    assert locker.get(tmp_path, "mind-own") in ("", None) and not (sp.choice() or {}).get("how") == "key"
    m.shutdown()


def test_language_tool_only_when_switched_on(tmp_path, monkeypatch):
    asked = []

    def door(req, timeout=0):
        import io
        asked.append(req.data.decode())
        return io.BytesIO(json.dumps({"matches": [{"offset": 3, "length": 2, "message": "no", "replacements": [{"value": "is"}], "rule": {"issueType": "grammar"}}]}).encode())
    monkeypatch.setattr(pen.urllib.request, "urlopen", door)
    look(tmp_path, "He be here.", lang="en")
    assert not asked
    pen.keep(tmp_path, online=True)
    assert [x["give"] for x in look(tmp_path, "He be here.", lang="en")["issues"]] == [["is"]] and len(asked) == 1
    assert pen.check(tmp_path, [{"t": "He be here.", "lang": "en"}], online=False)[0]["issues"] == []
