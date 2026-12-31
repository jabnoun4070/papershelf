"""A document in another language: only its words change."""
import re
import zipfile
from pathlib import Path

import pytest

from papershelf import tongues as T

FR = {"Exam in navigation": "Examen de navigation", "<1>Answer </1><2>all</2><3> questions, then use </3><4>int main</4><5>.</5>": "<1>Répondez à </1><2>toutes</2><3> les questions, puis utilisez </3><4>entier principal</4><5>.</5>",
      "Route": "Itinéraire", "Mark: 14.5": "Note : 15.5", "Harbour": "Port", "Island": "Île", "City": "Ville", "Price": "Prix"}


def mind(words, log=None):
    def ask(messages, most):
        out = []
        for l in messages[1]["content"].split("\n"):
            n, t = l.split("| ", 1)
            (log if log is not None else []).append(t)
            if t in words or words is FR and t not in ("Silent line",):
                out.append(f"{n}| {words.get(t, t)}")
        return "\n".join(out)
    return ask


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
BODY = f"""<w:document {W}><w:body>
<w:p><w:pPr><w:pStyle w:val="Heading1"/><w:jc w:val="center"/></w:pPr><w:r><w:rPr><w:b/><w:sz w:val="40"/></w:rPr><w:t>Exam in </w:t></w:r><w:r><w:rPr><w:b/><w:sz w:val="40"/></w:rPr><w:t>navigation</w:t></w:r></w:p>
<w:p><w:r><w:t xml:space="preserve">Answer </w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>all</w:t></w:r><w:r><w:t xml:space="preserve"> questions, then use </w:t></w:r><w:r><w:rPr><w:rFonts w:ascii="Consolas"/></w:rPr><w:t>int main</w:t></w:r><w:r><w:t>.</w:t></w:r></w:p>
<w:tbl><w:tblPr><w:tblStyle w:val="Grid"/><w:tblW w:w="0"/></w:tblPr><w:tr><w:tc><w:p><w:r><w:t>1.\tRoute</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Mark: 14.5</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
<w:p><w:r><w:rPr><w:rFonts w:ascii="Consolas"/></w:rPr><w:t>int n = 5;</w:t></w:r></w:p><w:p><w:r><w:t>Silent line</w:t></w:r></w:p>
</w:body></w:document>"""


def word(p: Path) -> Path:
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", BODY)
        z.writestr("word/header1.xml", f"<w:hdr {W}><w:p><w:r><w:t>Harbour</w:t></w:r></w:p></w:hdr>")
        z.writestr("word/media/logo.png", b"\x89PNG")
    return p


def inside(p, name="word/document.xml"):
    with zipfile.ZipFile(p) as z:
        return z.read(name).decode()


def test_a_word_file_keeps_everything_but_its_words(tmp_path):
    src, to = word(tmp_path / "a.docx"), tmp_path / "b.docx"
    r = T.same(src, to, T.Voice(mind(FR), "fr"))
    x = inside(to)
    said = re.findall(r"<w:t[^>]*>([^<]*)</w:t>", x)
    assert [s for s in said if s] == ["Examen de navigation", "Répondez à ", "toutes", " les questions, puis utilisez ", "int main", ".", "1.", "Itinéraire", "Note : 15.5", "int n = 5;", "Silent line"]
    assert "<w:b/></w:rPr><w:t xml:space=\"preserve\">toutes" in x and "<w:tab/>" in x and "bidi" not in x      # the bold word is bold again, and the direction is the same
    assert "Port" in inside(to, "word/header1.xml") and zipfile.ZipFile(to).namelist() == zipfile.ZipFile(src).namelist()
    assert r["left"] == ["Silent line"] and r["odd"] == [["Mark: 14.5", "Note : 15.5"]] and not r["loose"]
    assert "stay as they were" in " ".join(T.told(r)["say"])


def test_arabic_turns_the_page(tmp_path):
    AR = {"Exam in navigation": "امتحان في الملاحة", "Route": "الطريق", "Harbour": "الميناء", "Mark: 14.5": "العدد: 14.5"}
    to = tmp_path / "b.docx"
    T.same(word(tmp_path / "a.docx"), to, T.Voice(mind(AR), "ar"))
    x = inside(to)
    assert '<w:bidi/><w:jc w:val="center"/>' in x and '<w:b/><w:bCs/><w:sz w:val="40"/><w:szCs w:val="40"/><w:rtl/>' in x and "<w:bidiVisual/><w:tblW" in x
    back = tmp_path / "c.docx"
    T.same(to, back, T.Voice(mind({v: k for k, v in AR.items()}), "en"))
    assert "<w:rtl/>" not in inside(back) and "bidiVisual" not in inside(back) and "Exam in navigation" in inside(back)


def test_marks_that_get_lost_are_asked_again_and_then_told():
    log, put = [], []
    u = T.Unit([["Read ", put.append], ["this", put.append], [" now", put.append]])
    v = T.Voice(mind({u.text(): "Lisez ceci maintenant"}, log), "fr")
    v.lines([u.text()])
    assert len(log) == 2 and T._put([u], v)["loose"] == 1 and "Lisez ceci maintenant" in "".join(put)


def test_a_full_service_is_asked_again(monkeypatch):
    monkeypatch.setattr(T.time, "sleep", lambda s: None)
    n = []

    def ask(m, most):
        n.append(1)
        if len(n) < 3:
            raise ValueError("All your services are full or silent now.")
        return "1| Port"
    assert T.Voice(ask, "fr").lines(["Harbour"]) == {"Harbour": "Port"} and len(n) == 3
    with pytest.raises(ValueError, match="no mind"):
        T.Voice(lambda *a: (_ for _ in ()).throw(ValueError("there is no mind here")), "fr").lines(["Harbour"])


def test_web_pages_and_texts(tmp_path):
    (tmp_path / "a.html").write_text('<html lang="en"><body><p>City <b>Harbour</b> &amp; Island</p><script>Harbour()</script></body></html>')
    v = T.Voice(mind({"<1>City </1><2>Harbour</2><3> & Island</3>": "<1>المدينة </1><2>الميناء</2><3> & الجزيرة</3>"}), "ar")
    T.same(tmp_path / "a.html", tmp_path / "b.html", v)
    assert (tmp_path / "b.html").read_text(encoding="utf-8") == '<html lang="ar" dir="rtl"><body><p>المدينة <b>الميناء</b> &amp; الجزيرة</p><script>Harbour()</script></body></html>'
    (tmp_path / "a.md").write_text("# Harbour\n\n- Island\n\n| City | Price |\n|---|---|\n\n```\nHarbour\n```\n")
    T.same(tmp_path / "a.md", tmp_path / "b.md", T.Voice(mind(FR), "fr"))
    assert (tmp_path / "b.md").read_text(encoding="utf-8") == "# Port\n\n- Île\n\n| Ville | Prix |\n|---|---|\n\n```\nHarbour\n```\n"
    (tmp_path / "a.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nHarbour\n")
    T.same(tmp_path / "a.srt", tmp_path / "b.srt", T.Voice(mind(FR), "fr"))
    assert (tmp_path / "b.srt").read_text() == "1\n00:00:01,000 --> 00:00:02,000\nPort\n"


def test_a_workbook_keeps_the_heads_of_its_tables(tmp_path):
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    with zipfile.ZipFile(tmp_path / "a.xlsx", "w") as z:
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}><si><t>City</t></si><si><t>Price</t></si><si><t>Island</t></si></sst>")
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetViews><sheetView workbookViewId="0"/></sheetViews><sheetData><row><c><f>SUM(B2:B3)</f></c></row></sheetData></worksheet>')
        z.writestr("xl/tables/table1.xml", f'<table {ns}><tableColumns><tableColumn id="1" name="City"/><tableColumn id="2" name="Price"/></tableColumns></table>')
    T.same(tmp_path / "a.xlsx", tmp_path / "b.xlsx", T.Voice(mind(FR), "fr"))
    assert 'name="Ville"' in inside(tmp_path / "b.xlsx", "xl/tables/table1.xml") and "Île" in inside(tmp_path / "b.xlsx", "xl/sharedStrings.xml") and "SUM(B2:B3)" in inside(tmp_path / "b.xlsx", "xl/worksheets/sheet1.xml")
    T.same(tmp_path / "a.xlsx", tmp_path / "c.xlsx", T.Voice(mind({"City": "Lieu", "Price": "Lieu", "Island": "Île"}), "fr"))      # two equal heads would damage the table
    assert 'name="City"' in inside(tmp_path / "c.xlsx", "xl/tables/table1.xml") and ">City<" in inside(tmp_path / "c.xlsx", "xl/sharedStrings.xml")


def test_the_quick_task_translates_in_place_and_rebuilds_the_rest(tmp_path, monkeypatch):
    from papershelf import tray
    from papershelf.library import read_json, write_json
    monkeypatch.setattr(T, "voice", lambda out, to, tell, about="", books=True, by="": T.Voice(mind(FR), to))
    assert tray.checked([{"do": "translate", "lang": "fr", "to": ["same"]}, {"do": "convert", "to": ["html"], "lang": "xx"}]) == [{"do": "translate", "lang": "fr", "to": ["same"]}, {"do": "convert", "to": ["html"], "lang": ""}]
    with pytest.raises(ValueError):
        tray.checked([{"do": "translate", "to": ["same"]}])
    src = tmp_path / "Exam.md"
    src.write_text("# Harbour\n\nIsland\n")
    job = tmp_path / "quick" / "jobs" / "0123456789"
    (job / "files").mkdir(parents=True)
    write_json(job / "job.json", {"inputs": [{"path": str(src), "name": "Exam.md"}], "steps": [{"do": "translate", "lang": "fr", "to": ["same"]}, {"do": "convert", "lang": "fr", "to": ["html"]}], "items": [], "total": 1, "done": 0})
    tray.work(str(tmp_path), "0123456789", 0)
    item = read_json(job / "job.json", {})["items"][0]
    assert [f["name"] for f in item["files"]] == ["Exam (French).md", "Exam (French).html"], item
    assert (job / "files" / "Exam (French).md").read_text(encoding="utf-8") == "# Port\n\nÎle\n" and "Île" in (job / "files" / "Exam (French).html").read_text(encoding="utf-8")
    assert not list((job / "files").glob(".same*"))


# ---------- the translator ----------
WORDS = {"The red lamp costs 40 dinars.": "La lampe rouge coûte 40 dinars.", "Bring your card on 3 March.": "Apportez votre carte le 3 mars.", "The boat leaves tomorrow morning from the harbour.": "Le bateau part demain matin du port.", "The <1>boat</1> is blue.": "Le <1>bateau</1> est bleu."}


def helper(asked, spoil=lambda t: t):
    def ask(messages, most):
        assert len(messages) == 1 and "into French" in messages[0]["content"]
        text = messages[0]["content"].split("\n\n", 1)[1]
        asked.append(text)
        return spoil("\n".join(WORDS.get(x, x) for x in text.split("\n")))
    return ask


def test_the_translator_gets_a_few_lines_at_a_time():
    asked = []
    got = T.Interpreter(helper(asked), "fr").lines(list(WORDS))
    assert got == WORDS and len(asked) == 2 and asked[0].count("\n") == 2 and "<1>" in asked[1]


def test_lines_that_do_not_fit_are_asked_one_by_one():
    asked = []
    lost = T.Interpreter(helper(asked, lambda t: t.replace("\n", " ")), "fr").lines(list(WORDS)[:3])      # it made one line of three
    assert lost == {k: WORDS[k] for k in list(WORDS)[:3]} and len(asked) == 4
    wrong = T.Interpreter(helper([], lambda t: t.replace("40", "14") if "\n" in t else t), "fr").lines(list(WORDS)[:2])      # a number changed
    assert wrong["The red lamp costs 40 dinars."].endswith("40 dinars.")
    marks = T.Interpreter(helper([], lambda t: t.replace("<1>", "").replace("</1>", "")), "fr").lines(["The <1>boat</1> is blue."])
    assert marks["The <1>boat</1> is blue."]     # without its mark, but not lost


def test_what_can_be_a_translation():
    assert T._sound("The rent is 400 dinars.", "Le loyer est de 400 dinars.", "fr") and T._sound("The rent is 400 dinars.", "الإيجار ٤٠٠ دينار.", "ar")
    assert not T._sound("The rent is 400 dinars.", "Le loyer est de 40 dinars.", "fr") and not T._sound("The boat leaves tomorrow from the harbour.", "Le bateau part demain du port.", "ar")
    assert not T._sound("The boat leaves tomorrow morning from the harbour", "The boat leaves tomorrow morning from the harbour", "fr")


def test_the_trial_measures_and_keeps(tmp_path, monkeypatch):
    assert T.near("Le loyer est payé.", "Le loyer est payé.") == 100 and T.near("xyz", "Le loyer est payé.") < 5
    a = T.near("Le locataire est tenu de payer le loyer avant le cinquième jour du mois.", T.TRIAL[6][1])
    assert 50 < a < 95 and T.near(T.TRIAL[0][1], T.TRIAL[1][1]) < 35
    right = {t[a_]: t[b] for t in T.TRIAL for a_ in range(3) for b in range(3) if a_ != b}
    to = {"en": 0, "fr": 1, "ar": 2}

    def voice(out, lang, by=""):
        v = T.Voice(None, lang)
        v.lines = lambda l: {x: next(t for t in T.TRIAL if x in t)[to[lang]] for x in l}
        return v
    monkeypatch.setattr(T, "voice", voice)
    steps = []
    T.trial(tmp_path, "tongue", lambda *a: steps.append(a))
    d = T.tried(tmp_path)["tongue"]
    assert right and d["score"] == 100 and set(d["ways"]) == set(T.WAYS) and len(steps) == 6 and len(d["texts"]["en-ar"]) == 12


def test_who_translates(tmp_path, monkeypatch):
    from papershelf import spirit
    monkeypatch.setattr(spirit, "home", lambda: tmp_path / "s")
    monkeypatch.setattr(spirit.Spirit, "server", lambda self: Path("engine"))
    assert type(T.voice(tmp_path, "fr")) is T.Voice
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / f"{spirit.TONGUE['file']}.gguf").write_bytes(b"x")
    assert type(T.voice(tmp_path, "fr")) is T.Interpreter and type(T.voice(tmp_path, "fr", by="mind")) is T.Voice
