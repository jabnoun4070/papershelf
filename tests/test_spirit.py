"""Folders kept whole, exercise sheets, rebuilt pages, and the spirit of the library."""
import importlib.util
import http.server
import json
import re
import threading
import zipfile
import io
from pathlib import Path

import pytest
from PIL import Image

from papershelf import bundles, desk, eyes, geometry, library, pdftext, sheet, spirit, studio
from papershelf.search import Index

needs_cv2 = pytest.mark.skipif(not importlib.util.find_spec("cv2"), reason="opencv comes with the eyes, which are optional")


def put(p: Path, t="x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(t, encoding="utf-8")


# ---------- folders that are one thing ----------
@pytest.fixture
def mess(tmp_path):
    r = tmp_path / "mess"
    put(r / "notes.txt", "The cat sleeps on the roof of the school.")
    put(r / "alone.dll")
    for i in range(12):
        put(r / f"Tool/lib{i}.dll")
    put(r / "Tool/tool.exe")
    put(r / "Tool/data/readme.txt")
    put(r / "shop/package.json", '{"dependencies": {"react": "18"}}')
    put(r / "shop/README.md", "# Shop\n\nSells lamps.")
    put(r / "shop/report.tex", r"\documentclass{article}\begin{document}Lamps\end{document}")
    for i in range(90):
        put(r / f"shop/src/p{i % 7}/c{i}.tsx", f"export const a{i} = {i}")
        put(r / f"shop/dist/x{i}.js")
    put(r / "tp/pom.xml", "<project/>")
    put(r / "tp/src/Main.java", "class Main {}")
    for i in range(320):
        put(r / f"set/{1000 + i}_DFA_ANG.wav", "RIFF")
        put(r / f"phone/IMG_{i:04}.jpg")
    return r


def test_programs_apps_and_datasets(mess, tmp_path):
    packs = []
    got = {Path(p).relative_to(mess).as_posix() for p in bundles.look(mess, tmp_path / "out", None, packs)}
    kinds = {Path(p["path"]).name: p["kind"] for p in packs if p["path"]}
    assert kinds == {"Tool": "program", "shop": "project", "set": "set"}
    assert {"notes.txt", "shop/report.tex", "tp/src/Main.java", "tp/pom.xml"} <= got       # documents and small works stay
    assert sum(g.startswith("phone/") for g in got) == 320 and not any(g.endswith((".dll", ".tsx", ".wav")) for g in got)
    assert next(p for p in packs if p["kind"] == "loose")["files"] == 1


def test_the_reader_decides(mess, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    bundles.set_rule(out, str(mess / "shop"), "opened")
    bundles.set_rule(out, str(mess / "phone"), "shut")
    packs = []
    got = bundles.look(mess, out, bundles.rules(out), packs)
    assert sum(p.endswith(".tsx") for p in got) == 90 and not any("phone" in p for p in got)
    bundles.set_rule(out, str(mess / "shop"), "")
    assert not bundles.rules(out)["opened"] and bundles.rules(out)["shut"]


def test_one_book_for_an_app(mess, tmp_path):
    out = tmp_path / "out"
    lib = library.build(mess, out, use_ocr=False, jobs=2, log=lambda *_: None) if not (__import__("shutil").rmtree(mess / "phone")) else None
    names = {p["file"]: p for p in lib["papers"]}
    assert names["shop/shop.md"]["pack"] == "project" and "set/set.md" in names
    with Index(out) as ix:
        assert names["shop/shop.md"]["id"] in {r["id"] for r in ix.find("sells lamps react")}


# ---------- formulas and sheets ----------
@pytest.mark.parametrize("raw, want", [
    (r"\overline { { \mathrm { D A } } } \cdot \overline { { \mathrm { D E } } } = 3", r"\overrightarrow{DA}\cdot\overrightarrow{DE}=3"),
    (r"\operatorname* { l i m } _ { n \to + \infty } V _ { n }", r"\lim_{n\to+\infty}V_{n}"),
    (r"\mathrm { E B = 3 }", "EB=3")])
def test_formulas_are_written_plainly(raw, want):
    assert sheet.neat(raw).replace(" ", "") == want


def test_points_help_the_formulas():
    doubt = []
    assert sheet._points(r"$\frac{10}{1E}=\frac{DC}{BE}$", set("IDECB"), doubt) == r"$\frac{ID}{IE}=\frac{DC}{BE}$" and doubt
    assert sheet._points("$AB=10$", set("IDAB"), []) == "$AB=10$"
    assert sheet._same("$C1=2$", {"CI"}) == "$CI=2$"


def _row(t, y, x=100, x1=900, **k):
    return {"t": t, "x": x, "x1": x1, "y": y, "y1": y + 30, "alone": False, "bold": False, **k}


def test_exercises_are_cut_at_their_titles():
    got = sheet._exercises([_row("Exercice 2 : (7pts)", 10, x1=300), _row("Soit la suite définie par ce qui suit et qui", 50), _row("continue ici.", 90, x1=300), _row("1) Calculer $U_1$", 130), _row("a) Montrer que", 170), _row("Exercice 3 : Géométrie", 300, x1=400), _row("On donne $AB=3$", 340)], [], None, 30, [])
    assert [(e["n"], e["points"], e["title"]) for e in got] == [("2", "7", ""), ("3", "", "Géométrie")]
    assert got[0]["text"].split("\n") == ["Soit la suite définie par ce qui suit et qui continue ici.", "1) Calculer $U_1$", "\ta) Montrer que"]


@pytest.fixture
def one(tmp_path):
    b = io.BytesIO()
    Image.new("RGB", (60, 40), "white").save(b, "PNG")
    src = "data:image/png;base64," + __import__("base64").b64encode(b.getvalue()).decode()
    sid = sheet.save(tmp_path, {"head": {"title": "Devoir N°1 & co", "lang": "fr", "name": True}, "look": {}, "items": [{"word": "Exercice", "n": "1", "title": "", "points": "5", "text": "On donne $\\frac{1}{2}$ & 50 %\n1) Calculer\n\ta) Montrer que\n$x=1$", "figures": [{"src": src, "w": 60, "h": 40, "wide": .3}]}]})
    return tmp_path, sid


def test_a_sheet_is_kept_and_becomes_latex(one):
    out, sid = one
    assert sheet.load(out, sid)["head"]["title"] == "Devoir N°1 & co" and sheet.kept(out)[0]["n"] == 1
    name, raw = studio.tex(out, sid)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        t = z.read("sheet.tex").decode()
        assert z.read("figure-1-1.png")[:4] == b"\x89PNG"
    assert r"$\frac{1}{2}$ \& 50 \%" in t and r"\qq{a)}{Montrer que}" in t and r"\[x=1\]" in t and "/ 5" in t
    with pytest.raises(ValueError):
        sheet.load(out, "../../x")
    sheet.drop(out, sid)
    assert not sheet.kept(out)


@pytest.mark.skipif(not desk.browser(), reason="no browser to print with")
def test_the_browser_prints_both_kinds(one, tmp_path):
    import pypdfium2 as pdfium
    out, sid = one
    library.copy_web(out)
    studio.to_pdf(out, {"sheet": sheet.load(out, sid)}, out / "a.pdf", "A")
    page = {"w": 300, "h": 200, "items": [{"id": 1, "type": "text", "font": "newsreader", "size": 12, "stretch": 1, "lead": 14, "align": "left", "x": 20, "w": 90, "lines": [{"x": 20, "y": 40, "w": 90, "runs": [{"t": "Hello "}, {"t": "world </script>", "b": 1}]}]}, {"id": 2, "type": "rect", "x": 10, "y": 60, "w": 50, "h": 20, "fill": "#ff0000", "r": [3, 3, 3, 3]}]}
    studio.to_pdf(out, {"pages": [page, page], "notes": True}, out / "b.pdf")
    with pdfium.PdfDocument(str(out / "a.pdf")) as d:
        assert "DevoirN°1" in re.sub(r"\s", "", d[0].get_textpage().get_text_range())
    with pdfium.PdfDocument(str(out / "b.pdf")) as d:
        assert len(d) == 2 and [round(v) for v in d[0].get_size()] == [300, 200] and "world </script>" in d[0].get_textpage().get_text_range()
    assert not list(out.glob("print-*"))


@pytest.mark.skipif(not eyes.ready(), reason="the eyes are not on this computer")
def test_the_eyes_read_a_printed_line():
    from PIL import ImageDraw, ImageFont
    im = Image.new("RGB", (900, 120), "white")
    ImageDraw.Draw(im).text((20, 30), "La bibliothèque est ouverte", "black", ImageFont.truetype(str(Path(library.__file__).parent / "fonts" / "DejaVuSans.ttf"), 44))
    assert eyes.words([im])[0]["text"].strip() == "La bibliothèque est ouverte"


# ---------- the spirit ----------
@pytest.mark.parametrize("say, act, rest", [
    ("open the car insurance", "open", "car insurance"), ("où est mon passeport", "find", "passeport"), ("Résume ce livre", "summary", "ce livre"), ("translate into French: hello", "translate", "hello"),
    ("corrige les fautes : il sont là", "fix", "il sont là"), ("make a shelf of invoices from 2026", "shelf", "invoices from 2026"), ("ابحث عن الامتحان", "find", "الامتحان"), ("quand expire mon assurance ?", "ask", "quand expire mon assurance ?")])
def test_simple_wishes_need_no_model(say, act, rest):
    w = spirit.understand(say)
    assert (w["act"], w["text"]) == (act, rest)


def test_places_and_unclear_wishes():
    assert spirit.understand("go to files") == {"act": "go", "to": "files"} and spirit.understand("I am bored") is None


def test_a_correction_never_takes_words_away():
    f = spirit._mend
    assert f("Les etudiant doit rendre leur devoir avan vendredi.", "Les élèves doivent rendre leur devoir vendredi.") == "Les etudiant doivent rendre leur devoir avan vendredi."
    assert f("il serons noté 0", "ils seront notés zéro") == "ils seront notés 0"
    assert f("nobody answer", "no one answers the phone") == "nobody answers"


def test_invented_answers_are_noticed():
    got = [{"title": "Policy", "text": "The policy covers theft and fire. The premium is 740."}]
    assert spirit.supported("The policy covers theft [1].", got) and not spirit.supported("Your dentist appointment was cancelled yesterday.", got)


class Ollama(http.server.BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        self._go([{"models": [{"name": "qwen3.5:2b"}, {"name": "nomic-embed-text"}]}])

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.seen.append(d)
        self._go([{"message": {"content": c}} for c in ("The roof ", "of the school ", "[1].")] + [{"done": True}])

    def _go(self, rows):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"\n".join(json.dumps(r).encode() for r in rows))


def test_she_answers_from_the_books_with_ollama(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERSHELF_MODELS", str(tmp_path / "models"))
    src, out = tmp_path / "src", tmp_path / "out"
    put(src / "cat.txt", "The cat of the teacher sleeps on the roof of the school every morning.")
    library.build(src, out, use_ocr=False, jobs=1, log=lambda *_: None)
    sp = spirit.Spirit(out)
    assert not sp.about()["ready"]
    rows = list(spirit.respond(sp, out, {"text": "Where does the cat sleep?"}))
    assert any(r.get("mind") for r in rows) and any(r.get("from") for r in rows)           # without a mind: the pages, and an offer
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Ollama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(spirit, "OLLAMA", f"http://127.0.0.1:{srv.server_address[1]}")
    assert sp.ollama() == ["qwen3.5:2b"]
    sp.keep(ollama="qwen3.5:2b")
    rows = list(spirit.respond(sp, out, {"text": "Where does the cat sleep?"}))
    assert "".join(r.get("say", "") for r in rows) == "The roof of the school [1]." and next(r["cited"] for r in rows if "cited" in r) == [1] and rows[-1]["by"] == "qwen3.5:2b" and not rows[-1]["far"] and not any(r.get("unsure") for r in rows)
    assert "roof of the school" in Ollama.seen[-1]["messages"][-1]["content"] and Ollama.seen[-1]["think"] is False
    n = len(Ollama.seen)
    assert "nothing" in "".join(r.get("say", "") for r in spirit.respond(sp, out, {"text": "What is the price of petrol in my files?"})).lower() and len(Ollama.seen) == n
    rows = list(spirit.respond(sp, out, {"text": "What is the price of petrol?"}))          # no question for the books: her mind answers, it is marked, and no passage goes along
    assert any(r.get("own") for r in rows) and "roof" not in Ollama.seen[-1]["messages"][0]["content"] and not any(r.get("from") for r in rows)
    srv.shutdown()


def test_a_misspelled_word_still_finds_the_book(tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    put(src / "policy.txt", "Motor insurance policy. The policy covers theft and fire of the vehicle.")
    library.build(src, out, use_ocr=False, jobs=1, log=lambda *_: None)
    with Index(out) as ix:
        assert ix.find("insurence polcy")[0]["near"] and not ix.find("zzzxq")


def test_she_does_not_repeat_herself(tmp_path, monkeypatch):
    src, out = tmp_path / "src", tmp_path / "out"
    put(src / "p.txt", "Car insurance policy. It covers theft and fire. The premium is 740.")
    library.build(src, out, use_ocr=False, jobs=1, log=lambda *_: None)
    sp = spirit.Spirit(out)
    monkeypatch.setattr(sp, "choice", lambda: {"how": "own", "name": "x"})
    monkeypatch.setattr(sp, "say", lambda *a, **k: iter(re.findall(r"\S+\s*", "[1] It covers theft and fire. [1] It costs 740. [1] It covers theft and fire. [1] It covers theft and fire.")))
    got = "".join(r.get("say", "") for r in spirit.respond(sp, out, {"text": "What does the car insurance cover?"}))
    assert got.count("theft") == 1 and "740" in got


# ---------- figures from words ----------
TRIANGLE = "Sur la figure, MNP est un triangle rectangle en N tel que $NM=6$ et $NP=8$, S est le point de la demi-droite [NM) tel que $NS=9$ et T le point de [MP] tel que $PT=4$.\n1) Calculer MP.\n2) La perpendiculaire à (NP) passant par P coupe la droite (NT) au point D.\n3) Soit H le projeté orthogonal du point T sur la droite (PN)."


def test_a_figure_follows_its_text():
    import math
    f = geometry.propose(TRIANGLE)["pts"]
    assert set(f) == set("MNPST") and [round(math.dist(f[a], f[b]), 3) for a, b in ("NM", "NP", "NS", "PT", "MP")] == [6, 8, 9, 4, 10]
    w = geometry.propose(TRIANGLE, True)
    p = w["pts"]
    assert p["D"] == [8, 4] and p["H"] == [4.8, 0]
    assert ["D", "P", "N"] in w["right"] and geometry.wanted(TRIANGLE)


def test_other_figures():
    p = geometry.propose("MNPQ et MRST sont deux carrés. On donne $MN=\\sqrt{5}$ et R le point du segment [MN] tel que $MR=1$.")["pts"]
    assert len(p) == 7 and p["S"][1] < 0 < p["P"][1]                                         # the second square goes to the free side
    assert geometry.propose("ABC is a triangle right-angled at A with $AB=3$ and $BC=5$. M is the midpoint of [BC].")["pts"]["M"] == [2, 1.5]
    assert geometry.propose("Soit la suite définie par $U_0=6$") is None and not geometry.wanted("Calculer la limite.")


@needs_cv2
def test_a_cut_figure_is_asked_for_not_printed():
    im = Image.new("RGB", (1000, 800), "white")
    __import__("PIL.ImageDraw").ImageDraw.Draw(im).line((880, 100, 999, 600), "black", 6)
    e = sheet._exercises([_row("Exercice 1", 10, x1=300), _row("Dans la figure ci-contre, ABC est un triangle.", 50)], [{"box": [860, 90, 999, 620]}], im, 30, [])[0]
    assert e["figures"] == [] and e["missing"]["src"].startswith("data:image")
    e = sheet._exercises([_row("Exercice 1", 10, x1=300), _row("Calculer la somme.", 50)], [], im, 30, [])[0]
    assert "missing" not in e


# ---------- text that can be copied ----------
@pytest.mark.skipif(not desk.browser(), reason="no browser to print with")
def test_copied_text_and_clean_version(tmp_path):
    import pikepdf
    import pypdfium2 as pdfium
    library.copy_web(tmp_path)
    ln = lambda t, x, y, w: {"x": x, "y": y, "w": w, "runs": [{"t": t}], "at": [[x + k * w / len(t.split()), .2] for k in range(len(t.split()))]}
    base = {"type": "text", "kind": "text", "font": "newsreader", "size": 11, "stretch": .9, "lead": 14, "align": "justify"}
    page = {"w": 400, "h": 300, "items": [
        {"id": 9, "type": "mark", "layer": "notes", "x": 20, "y": 90, "w": 160, "h": 13, "fill": "#ffff99"},
        {"id": 8, "type": "path", "layer": "notes", "by": "hand", "t": "read again", "d": "M5 200L40 210Z", "fill": "#00f", "box": [5, 200, 40, 210]},
        {**base, "id": 1, "x": 20, "w": 160, "lines": [ln("the public intell-", 20, 100, 160), ln("ectual wrote a book.", 20, 114, 160)]},
        {**base, "id": 2, "x": 220, "w": 160, "lines": [ln("Another column stands", 220, 100, 160), ln("beside the first one.", 220, 114, 160)]}]}
    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    studio.to_pdf(tmp_path, {"pages": [page], "notes": {"mark": False, "hand": False}}, a)
    pdftext.lines(a)
    with pikepdf.open(a) as d:
        assert sum(str(o) == "TJ" for _, o in pikepdf.parse_content_stream(d.pages[0])) == 4            # one piece for each line
    with pdfium.PdfDocument(str(a)) as d:
        t = d[0].get_textpage().get_text_range()
        assert "ectual wrote a book." in t and t.index("wrote") < t.index("Another")
    studio.to_pdf(tmp_path, {"pages": [page], "notes": {"mark": True, "hand": False}, "clean": True}, b)
    with pdfium.PdfDocument(str(b)) as d:
        t = " ".join(d[0].get_textpage().get_text_range().split())
        assert "the public intellectual wrote a book." in t and "Another column stands beside the first one." in t and "read again" not in t
