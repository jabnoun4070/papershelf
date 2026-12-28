"""A photographed sheet written again as a clean one. Everything is drawn or invented here; no model is needed."""
import importlib.util
import re
import zipfile

import numpy as np
import pytest
from PIL import Image, ImageDraw

from papershelf import desk, flat, parts, pieces, remake, sense, sheet, studio, typeset, write
from papershelf.library import build

needs_cv2 = pytest.mark.skipif(not importlib.util.find_spec("cv2"), reason="opencv comes with the eyes, which are optional")
T, F = (lambda t: {"t": t}), (lambda f: {"f": f, "s": 1})


def line(*runs, x=60, y=60, step=30):
    n = sum(1 if "f" in r else len(r["t"].split()) for r in runs)
    return {"runs": list(runs), "at": [[x + step * k, 0, x + step * k + step - 4] for k in range(n)], "x": x, "y": y, "w": step * n}


def text(*lines, size=11, **more):
    return {"type": "text", "kind": "text", "size": size, "font": "tinos", "colour": "#161616", "lines": list(lines), "stretch": 1, **more}


# ---------- the page out of a screenshot ----------
def test_the_bars_of_a_phone_are_cut_off():
    im = Image.new("RGB", (1000, 2200), "#dfe4ee")
    im.paste("#ffffff", (0, 90, 1000, 260))              # the end of the page before
    im.paste("#ffffff", (0, 330, 1000, 1800))
    ImageDraw.Draw(im).rectangle([100, 700, 900, 720], fill="black")
    out = flat.screen(im)
    assert out.width == 1000 and abs(out.height - 1470) < 40


def test_a_long_page_is_no_screenshot():
    im = Image.new("RGB", (1000, 2200), "white")
    assert flat.screen(im).size == im.size


# ---------- pictures and lines to write on ----------
def test_a_page_of_a_computer_and_a_photo():
    I = np.zeros((400, 400), np.float32)
    even = np.full((400, 400, 3), 254, np.float32)
    shade = even - np.linspace(0, 90, 400)[None, :, None]
    assert pieces.screen(even, I) and not pieces.screen(shade.astype(np.float32), I)


@needs_cv2
def test_a_coloured_picture_is_cut_out_whole():
    im = Image.new("RGB", (900, 700), "white")
    d = ImageDraw.Draw(im)
    for k, c in enumerate(("#d33", "#3a3", "#33c", "#ea3", "#833")):
        d.ellipse([300 + 30 * k, 200 + 20 * k, 420 + 30 * k, 320 + 20 * k], fill=c)
    d.line([60, 600, 840, 600], "black", 3)              # a rule is no picture
    a = np.asarray(im)
    got = pieces.pictures(a, 255 - a.min(2).astype(np.float32), [], [], [], 22)
    assert len(got) == 1 and got[0][0] <= 300 and got[0][2] >= 540 and got[0][3] < 500


@needs_cv2
def test_a_line_of_dots():
    im = Image.new("L", (900, 200), 0)
    d = ImageDraw.Draw(im)
    for x in range(100, 700, 9):
        d.ellipse([x, 100, x + 3, 103], fill=255)
    got = pieces.dotted(np.asarray(im).astype(np.float32), 24)
    assert len(got) == 1 and abs(got[0][0] - 101) < 4 and got[0][2] > 680


# ---------- formulas ----------
@pytest.mark.parametrize("runs, said", [
    ([T("a. y = 2x +1")], "a. $y=2x+1$"),
    ([T("5x "), F("+y=7"), T(", so y is")], "$5x +y=7$, so y is"),
    ([F("x>0"), T(", or y "), F(">0")], "$x>0$, or $y >0$"),
    ([T("n(A "), F("\\times B)")], "$n(A \\times B)$"),
    ([T("Find (a) "), F("X"), T("and")], "Find (a) $X$ and"),
    ([T("Page 4 of 7")], "Page 4 of 7"),
    ([T("I am a man with 5 or 6 dogs")], "I am a man with 5 or 6 dogs"),
])
def test_words_that_are_a_formula(runs, said):
    ln = line(*runs)
    i = [text(ln)]
    sense._dots(i)
    sense._join(i)
    assert re.sub(r"\$ ?and", "$ and", sense._said(ln)) == said
    assert len(ln["at"]) == sum(1 if "f" in r else len(r["t"].split()) for r in ln["runs"])


def test_a_speck_over_a_letter_and_a_real_derivative():
    a, b = line(F("\\dot{A}\\times B")), line(T("la vitesse "), F("\\dot{x}"))
    sense._dots([text(a)])
    sense._dots([text(b)])
    assert a["runs"][0]["f"].strip() == "A\\times B" and b["runs"][1]["f"] == "\\dot{x}"


def test_the_names_of_a_frame():
    a, b = line(T("dans un repère (o, I, D)")), line(T("le point (o, I, D)"))
    sense._frame([text(a), text(b)])
    assert a["runs"][0]["t"].endswith("(o, I, J)") and b["runs"][0]["t"].endswith("(o, I, D)")


def test_a_word_is_no_formula():
    a = line(T("weeks"), F("\\operatorname{since}"), T("he came"))
    sense._dots([text(a)])
    assert sense._said(a).split() == ["weeks", "since", "he", "came"] or "since" in sense._said(a) and "$" not in sense._said(a)


def test_the_minus_before_a_fraction():
    def fraction(minus):
        im = Image.new("L", (80, 90), 255)
        d = ImageDraw.Draw(im)
        d.rectangle([38, 44, 66, 46], fill=0)
        d.rectangle([48, 14, 56, 34], fill=0)
        d.rectangle([47, 56, 57, 76], fill=0)
        if minus:
            d.rectangle([20, 45, 36, 47], fill=0)
        return np.asarray(im)
    assert sheet._minus(fraction(True)) and not sheet._minus(fraction(False))


# ---------- the table ----------
@needs_cv2
def test_a_cell_cut_in_two_is_one_cell():
    """White words on a dark cell make a line across it; the small part above is no cell of its own."""
    im = Image.new("L", (900, 420), 0)
    d = ImageDraw.Draw(im)
    xs, ys = [60, 360, 600, 840], [60, 140, 240, 340]
    for y in ys:
        d.line([xs[0], y, xs[-1], y], 255, 3)
    for x in xs:
        d.line([x, ys[0], x, ys[-1]], 255, 3)
    d.line([xs[1], 90, xs[2], 90], 255, 3)
    d.rectangle([xs[1] + 4, 62, xs[2] - 4, 88], fill=255)              # nothing can be a hole here
    words = [remake.Line("word", [(a + b) // 2 - 20, (c + e) // 2 - 6, (a + b) // 2 + 20, (c + e) // 2 + 12], [], 1.0) for a, b in zip(xs, xs[1:]) for c, e in zip(ys, ys[1:])]
    found, _ = typeset.tables(np.asarray(im).astype(np.float32), words, 24)
    assert len(found) == 1 and len(found[0]["cells"]) == 9 and len(found[0]["ys"]) == 4


# ---------- which view, and the figure ----------
def exam():
    P = {"D": (300, 100), "E": (380, 100), "C": (460, 100), "A": (300, 180), "F": (380, 180), "B": (460, 180)}
    rows = [text(line(T("Exercise 1 (4 points)"), y=40), size=12, bold=1), text(line(T("On considère un rectangle"), F("ABCD"), T("tel que"), F("AB=4"), T("et"), F("BC=2"), y=70, step=24)),
            text(line(T("Soit"), F("F"), T("le milieu de"), F("[AB]"), T("et"), F("E"), T("le milieu de"), F("[CD]"), y=90, step=20)), text(line(T("1) Calculer"), F("AC"), y=120)), text(line(T("2) a) Tracer la figure."), y=140)), text(line(T("b) Conclure."), y=160))]
    fig = [{"type": "path", "kind": "figure", "g": 1, "box": [300, 100, 460, 180], "d": "M300 100H460V180H300Z", "fill": "#161616"}] + [text(line(T(n), x=x, y=y), kind="figure_letter", g=1) for n, (x, y) in P.items()]
    items = [{**i, "id": n + 1} for n, i in enumerate([*rows, *fig])]
    return {"w": 595, "h": 842, "items": items, "fonts": ["tinos"], "checks": []}


def test_the_figure_is_drawn_from_the_text():
    m = exam()
    sense.draw(m["items"])
    g = next(i for i in m["items"] if i.get("kind") == "figure")["geo"]
    assert set(g["pts"]) == set("ABCDEF")
    (ax, ay), (bx, by), (dx, dy) = (g["pts"][n] for n in "ABD")
    assert by == pytest.approx(ay) and dx == pytest.approx(ax) and dy > ay and bx > ax and bx - ax == pytest.approx(2 * (dy - ay))


def test_a_sheet_and_a_worksheet():
    m = exam()
    sense.look(m)
    assert m.get("sheet") and not m.get("page")
    w = {"w": 595, "h": 842, "items": [{"type": "image", "x": 40, "y": 90 * k, "w": 120, "h": 80} for k in range(8)] + [text(line(T("SWING")))]}
    sense.look(w)
    assert w.get("page")


@pytest.mark.skipif(not desk.browser(), reason="no browser to print with")
def test_the_clean_page(tmp_path):
    f = tmp_path / "f"
    f.mkdir()
    (f / "a.txt").write_text("A small text about tides and the moon, long enough to be a book of its own.")
    out = tmp_path / "lib"
    build(f, out)
    m = exam()
    sense.letters(m["items"])
    sense.draw(m["items"])
    sense.look(m)
    p = tmp_path / "x.pdf"
    studio.to_pdf(out, {"pages": [m], "notes": {"hand": False, "line": True, "mark": True}, "clean": True}, p, "x")
    import pypdfium2
    d = pypdfium2.PdfDocument(p)
    t = d[0].get_textpage().get_text_range()
    assert len(d) == 1 and "Exercise 1" in t and "(4 points)" in t and "1)" in t and "b)" in t
    assert b"LatinModern" in p.read_bytes().replace(b" ", b"") or b"LMRoman" in p.read_bytes()


# ---------- the document ----------
MD = "# Sheet\n\n1) One\n2) Two\n   - a) first\n   - b) second\n4) Four\n"


def test_letters_and_numbers_stay_as_they_are_on_the_page(tmp_path):
    f = tmp_path / "s.md"
    f.write_text(MD)
    d = parts.read(f)
    assert [(p["mark"], p["depth"]) for p in d.parts if p["k"] == "item"] == [("1)", 0), ("2)", 0), ("a)", 1), ("b)", 1), ("4)", 0)]
    h = write.html_body(d, lambda *a: "")[0]
    assert 'value="4"' in h and "a) first" in h and "list-style:none" in h
    write.docx(d, tmp_path / "s.docx")
    x = zipfile.ZipFile(tmp_path / "s.docx").read("word/document.xml").decode()
    assert "<w:t xml:space=\"preserve\">a)</w:t></w:r><w:r><w:tab/></w:r>" in x
    n = zipfile.ZipFile(tmp_path / "s.docx").read("word/numbering.xml").decode()
    assert '<w:startOverride w:val="4"/>' in n


def test_a_list_of_ones_counts_on(tmp_path):
    f = tmp_path / "s.md"
    f.write_text("# L\n\n1. a\n1. b\n1. c\n")
    d = parts.read(f)
    assert "value" not in write.html_body(d, lambda *a: "")[0]
    write.docx(d, tmp_path / "s.docx")
    x = zipfile.ZipFile(tmp_path / "s.docx").read("word/document.xml").decode()
    assert len(set(re.findall(r'<w:numId w:val="(\d+)"/>', x))) == 1
