"""A printed form that was photographed: its lines, its squares to tick, what a pen and a stamp have left on it, and the Word file that is made of it. The form is drawn here; nobody's papers are used."""
import io
import re
import zipfile

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from papershelf import fromphoto, kept, ruled, suits

FONT = "papershelf/fonts/DejaVuSans.ttf"


def font(size):
    from pathlib import Path
    f = Path(__file__).parent.parent / FONT
    return ImageFont.truetype(str(f if f.is_file() else next((Path(__file__).parent.parent / "papershelf" / "fonts").glob("*.ttf"))), size)


def form(bent=True, pen=True):
    """Two tables under each other, two squares, a signature over a line and a blue stamp."""
    im = Image.new("RGB", (1600, 1100), "#f4f2ee")
    d = ImageDraw.Draw(im)
    for y in (200, 270, 460):
        d.line([100, y, 1500, y], fill="#111", width=3)
    for x in (100, 800, 1500):
        d.line([x, 200, x, 460], fill="#111", width=3)
    for y in (540, 610, 900):
        d.line([100, y, 1500, y], fill="#111", width=3)
    for x in (100, 560, 1040, 1500):
        d.line([x, 540, x, 900], fill="#111", width=3)
    for x, y, t in ((300, 215, "OPINION ONE"), (1000, 215, "OPINION TWO"), (180, 555, "FIRST"), (640, 555, "SECOND"), (1120, 555, "THIRD"), (120, 60, "Did you ask for this before? Yes:"), (1000, 60, "No:")):
        d.text((x, y), t, fill="#111", font=font(36))
    for x in (780, 1080):
        d.rectangle([x, 62, x + 38, 100], outline="#111", width=3)
    if pen:
        d.line([(860, 440), (1000, 300), (1100, 420), (1250, 310), (1400, 500), (900, 490)], fill="#141414", width=6)
        d.ellipse([640, 640, 900, 890], outline="#1a4fa0", width=7)
        d.text((680, 740), "STAMP OF", fill="#1a4fa0", font=font(34))
    if bent:
        import cv2
        y, x = np.mgrid[0:1100, 0:1600].astype(np.float32)
        im = Image.fromarray(cv2.remap(np.asarray(im), x, y + 14 * np.sin(x / 1600 * 2.2) + .006 * x, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))
    return im


def ink(im):
    from papershelf.remake import ink as f
    return f(np.asarray(im))


@pytest.mark.parametrize("bent", [False, True])
def test_the_net_of_a_form_is_found_under_a_signature(bent):
    im = form(bent)
    a = np.asarray(im)
    t = ruled.tables(ink(im), ruled.coloured(a), 36)
    assert [(len(q["xs"]) - 1, len(q["ys"]) - 1, len(q["cells"])) for q in t] == [(2, 2, 4), (3, 2, 6)]
    way = ruled.bend(t, a.shape)
    assert (way is not None) == bent
    if bent:
        flat = ruled.straight(im, way)
        t = ruled.tables(ink(flat), ruled.coloured(np.asarray(flat)), 36)
        assert len(t) == 2 and all(max(abs(float(v) - y) for v in ruled._at(ln, np.linspace(ln["a"], ln["b"], 20))) < 3 for q in t for ln, y in q["rows"])


def test_the_lines_go_and_the_pen_stays():
    im = form(False)
    a, I = np.asarray(im), ink(im)
    pen = ruled.coloured(a)
    t = ruled.tables(I, pen, 36)
    b = ruled.without(a, I, pen, t)
    J = ink(Image.fromarray(b))
    assert J[268:273, 150:750].max() < 60 and J[300:430, 98:103].max() < 60      # two lines without anything on them
    assert (J[200:470, 850:1420] > 120).sum() > .8 * ((I[200:470, 850:1420] > 120).sum() - 3 * 1700)
    assert (ruled.coloured(b) & pen).sum() > .97 * pen.sum()
    hand = ruled.hands(J, pen, 36)
    assert hand[760, 760] and hand[400, 1100] and not hand[230, 400] and not hand[575, 250]
    assert [[round(v) for v in x[:2]] for x in ruled.ticks(I, pen, 36)] == [[780, 62], [1080, 62]]


def test_a_printed_frame_is_no_signature():
    im = form(False, False)
    d = ImageDraw.Draw(im)
    d.rectangle([60, 960, 900, 1070], outline="#111", width=4)
    d.text((100, 990), "Name and first name: OTTO DODO", fill="#111", font=font(34))
    a = np.asarray(im)
    assert not ruled.hands(ink(im), ruled.coloured(a), 36)[1000:1040, 100:800].any() and len(ruled.ticks(ink(im), ruled.coloured(a), 36)) == 2


def test_a_letter_without_tables_has_no_net():
    im = Image.new("RGB", (1200, 900), "white")
    d = ImageDraw.Draw(im)
    for n in range(12):
        d.text((90, 60 + 60 * n), "The tenant pays the rent before the fifth day of each month", fill="#111", font=font(30))
    d.line([90, 800, 700, 800], fill="#111", width=3)
    assert ruled.tables(ink(im), ruled.coloured(np.asarray(im)), 30) == []


def test_what_can_be_expected_of_a_photo():
    good = form(False, False)
    assert suits.look(good)["level"] == "good"
    paper = Image.fromarray(np.clip(np.asarray(form(False)).astype(int) + np.random.default_rng(2).integers(-9, 10, (1100, 1600, 1)), 0, 255).astype(np.uint8))      # paper is never one colour
    r = suits.look(paper)
    assert r["level"] == "fair" and any("signatures" in t for t in r["say"]), r
    small = good.resize((300, 206))
    assert suits.look(small)["level"] == "poor"
    from PIL import ImageFilter
    noise = Image.fromarray(np.clip(np.asarray(good.filter(ImageFilter.GaussianBlur(9))).astype(int) + np.random.default_rng(1).integers(-5, 6, (1100, 1600, 3)), 0, 255).astype(np.uint8))
    assert suits.look(noise)["level"] == "poor" and suits.look(Image.new("RGB", (500, 500), "white"))["level"] == "poor"


def words(*rows):
    """(x0, x1, y, text, sure, line) as the readers give them."""
    return [[a, y, b, y + 60, t, s, 60, y + 60, n] for a, b, y, t, s, n in rows]


def test_a_line_that_the_reader_of_print_was_sure_of_stands():
    one = words((900, 1100, 10, "ترفق", 94, 0), (300, 880, 10, "هذه الطبعة في كال", 77, 0)) + words((900, 1100, 200, "محمد", 80, 1))
    two = [[930, 20, 1090, 60, "ترفق", 93], [760, 20, 900, 60, "هذه", 93], [500, 20, 740, 60, "المطبوعة", 92], [310, 20, 480, 60, "بملف", 90], [900, 210, 1100, 250, "سسس", 41]]
    kept._printed_lines(one, [two])
    assert " ".join(w[4] for w in sorted((w for w in one if w[8] == 0), key=lambda w: -w[2])) == "ترفق هذه المطبوعة بملف" and [w[4] for w in one if w[8] == 1] == ["محمد"]
    latin = words((900, 1100, 10, "ترفق", 94, 0), (300, 880, 10, "هذه الطبعة", 77, 0)) + [[100, 10, 280, 70, "DOI", 95, 60, 70, 0, 1]]
    kept._printed_lines(latin, [two])
    assert any(w[4] == "هذه الطبعة" for w in latin)      # a line with Latin words is read by the reader that knows both


def page():
    im = Image.new("RGB", (400, 200), "white")
    d = ImageDraw.Draw(im)
    d.ellipse([240, 60, 360, 180], outline="#1a4fa0", width=6)
    d.line([40, 80, 160, 160], fill="#111", width=5)
    b = io.BytesIO()
    im.save(b, "PNG")
    import base64
    src = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
    text = lambda t, x, y, w, b=0: {"type": "text", "size": 14, "colour": "#161616", "lines": [{"x": x, "y": y, "w": w, "runs": [{"t": t, **({"b": 1} if b else {})}]}]}
    return {"w": 595.0, "h": 420.0, "items": [{"type": "image", "x": 100, "y": 120, "w": 400, "h": 200, "src": src}, {"type": "table", "x": 100, "y": 100, "w": 400, "h": 230, "xs": [0, 200, 400], "ys": [0, 30, 230], "cells": [[0, 0, 1, 1], [0, 1, 1, 2], [1, 0, 2, 1], [1, 1, 2, 2]]},
            {"type": "rect", "x": 150, "y": 40, "w": 14, "h": 14}, text("هل تقدمت بمطلب سابق؟ نعم:", 170, 52, 330, 1), text("رأي المدير", 360, 120, 80), text("رأي اللجنة", 160, 120, 80)]}


def test_an_arabic_page_becomes_a_word_file(tmp_path):
    m = page()
    assert fromphoto.arabic(m)
    f = fromphoto.docx(m, tmp_path / "a.docx", "Form")
    z = zipfile.ZipFile(f)
    x = z.read("word/document.xml").decode()
    assert x.count("<w:tbl>") == 1 and x.count("<w:tc>") == 4 and "<w:bidiVisual/>" in x and "☐" in x and "<w:b/>" in x and "هل تقدمت بمطلب سابق؟ نعم:" in x
    cells = re.findall(r"<w:tc>.*?</w:tc>", x, re.S)
    assert "رأي المدير" in cells[0] and "رأي اللجنة" in cells[1] and all("<w:drawing>" in c for c in cells[2:]) and len([n for n in z.namelist() if n.startswith("word/media/")]) == 2      # from the right; the stamp and the stroke each in its cell
