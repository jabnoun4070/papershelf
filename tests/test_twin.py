"""A PDF as a Word file that looks like it. Every page here is drawn for the test, and every name is invented."""
import io
import re
import zipfile

import pypdfium2 as pdfium
import pytest
from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from papershelf import parts, twin

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def made(tmp_path, draw, pages=1, size=(595, 842), **k):
    """draw(canvas, page) with y from the top."""
    src, to = tmp_path / "a.pdf", tmp_path / "a.docx"
    c = Canvas(str(src), pagesize=size)
    c.t = lambda x, y, t, f="Times-Roman", s=11: (c.setFont(f, s), c.drawString(x, size[1] - y, t))
    for n in range(pages):
        draw(c, n)
        c.showPage()
    c.save()
    r = twin.docx(src, to, maths=False, **k)
    with zipfile.ZipFile(to) as z:
        x = {n: z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".xml")}
    from xml.etree import ElementTree as ET
    for v in x.values():
        ET.fromstring(v)
    return r, x["word/document.xml"], x


said = lambda x: re.sub(r"\s+", " ", " ".join("".join(re.findall(r"<w:t[^>]*>([^<]*)", p)) for p in x.split("</w:p>")))
LONG = ("The moss on the roof of the old house drinks the rain of the whole night and gives it back in the morning drop by drop while the cat of the baker looks at it from the window and thinks that nobody "
        "has ever seen such a patient plant in this street or in the next one where the lamps are lit before the sun goes down").split()


def flowing(c, x, y, wide, words=LONG, f="Times-Roman", s=11, step=14):
    line = []
    for w in [*words, None]:
        if w is None or c.stringWidth(" ".join([*line, w]), f, s) > wide:
            c.t(x, y, " ".join(line), f, s)
            y, line = y + step, []
        line.append(w)
    return y


def test_words_keep_their_look_and_lines_become_a_paragraph(tmp_path):
    def draw(c, n):
        c.t(200, 60, "The patient roof", "Helvetica-Bold", 18)
        flowing(c, 72, 110, 450)
        c.setFillColor(HexColor("#B00020"))
        c.t(72, 260, "Never in summer", "Times-Italic", 11)
        c.line(72, 842 - 262, 72 + c.stringWidth("Never in summer", "Times-Italic", 11), 842 - 262)
    r, x, _ = made(tmp_path, draw)
    assert r["words"][0] == r["words"][1] and r["pages"] == 1
    p = next(p for p in x.split("</w:p>") if "drinks the rain" in said(p))
    assert " ".join(LONG) in said(p).replace("  ", " ")      # one paragraph, although it is five lines
    top = next(p for p in x.split("</w:p>") if "patient roof" in said(p))
    assert 'w:ascii="Arial"' in top and "<w:b/>" in top and '<w:sz w:val="36"/>' in top
    red = next(p for p in x.split("</w:p>") if "Never in summer" in said(p))
    assert 'w:val="B00020"' in red and "<w:i/>" in red and '<w:u w:val="single"/>' in red


def test_lines_that_cross_are_a_table_with_joined_cells(tmp_path):
    def draw(c, n):
        y = lambda v: 842 - v
        c.setFillColor(HexColor("#E0F0E8"))
        c.rect(72, y(130), 300, 30, stroke=0, fill=1)
        c.setFillColor(HexColor("#000000"))
        for v in (100, 130, 160, 190):
            c.line(72, y(v), 372, y(v))
        c.line(72, y(100), 72, y(190)), c.line(372, y(100), 372, y(190)), c.line(172, y(130), 172, y(190)), c.line(272, y(130), 272, y(190))
        c.t(150, 119, "Rain on the roofs", "Helvetica-Bold", 11)
        for k, t in enumerate(("March", "12", "wet", "April", "30", "wetter")):
            c.t(80 + 100 * (k % 3), 149 + 30 * (k // 3), t)
    r, x, _ = made(tmp_path, draw)
    assert r["tables"] == 1 and '<w:gridSpan w:val="3"/>' in x and 'w:fill="E0F0E8"' in x and x.count("<w:tr>") == 3 and x.count("<w:gridCol") == 3
    d = parts.read(tmp_path / "a.docx", "a.docx", place=tmp_path)
    assert [t["rows"][1] for t in d.of("table")] == [["March", "12", "wet"]]


def test_two_columns_are_read_one_after_the_other(tmp_path):
    def draw(c, n):
        flowing(c, 60, 100, 220)
        flowing(c, 315, 100, 220, [w.upper() for w in LONG], s=9)
    _, x, _ = made(tmp_path, draw)
    t = said(x)
    assert t.index("goes down") < t.index("THE MOSS")


def test_what_repeats_goes_into_header_and_footer(tmp_path):
    def draw(c, n):
        c.t(60, 40, "Roof and Moss, yearly report")
        c.t(60, 100, f"Chapter {('one', 'two', 'three', 'four')[n]}")
        c.t(280, 810, f"{n + 1} / 4")
    _, x, all_ = made(tmp_path, draw, 4)
    assert "yearly report" in said(all_["word/header1.xml"]) and "yearly report" not in said(x) and " PAGE " in all_["word/footer1.xml"] and "/ 4" in said(all_["word/footer1.xml"])
    assert x.count("<w:pageBreakBefore/>") == 3 and "Chapter three" in said(x)


def test_a_line_that_changes_is_no_header(tmp_path):
    def draw(c, n):
        c.t(60, 40, "Roof and Moss")
        c.t(60, 60, f"Group {(1, 1, 2, 2)[n]}")
        c.t(60, 100, "Some words")
    _, x, all_ = made(tmp_path, draw, 4)
    assert "Group" not in said(all_["word/header1.xml"]) and said(x).count("Group 2") == 2


def test_pictures_drawings_and_words_on_their_side(tmp_path):
    im = Image.effect_noise((160, 90), 90).convert("RGB")
    b = io.BytesIO()
    im.save(b, "PNG")

    def draw(c, n):
        from reportlab.lib.utils import ImageReader
        c.drawImage(ImageReader(b), 200, 600, 160, 90)
        c.circle(120, 400, 30)
        c.saveState()
        c.translate(40, 300)
        c.rotate(90)
        c.drawString(0, 0, "along the edge")
        c.restoreState()
        c.t(200, 500, "Under the picture")
    r, x, _ = made(tmp_path, draw)
    assert r["pictures"] == 3 and "Under the picture" in said(x)


def test_a_fraction_stays_one_piece(tmp_path):
    def draw(c, n):
        c.t(60, 100, "Find")
        c.t(90, 94, "3")
        c.t(90, 108, "4")
        c.line(88, 842 - 97, 98, 842 - 97)
        c.t(104, 100, "of the roof")
        c.t(60, 200, "An underlined word")
        c.line(75, 842 - 202, 125, 842 - 202)
        c.t(60, 213, "stands above another line")
    r, x, _ = made(tmp_path, draw)
    assert r["formulas"] == [1, 0] and r["words"][0] == r["words"][1] and "stands above another line" in said(x) and "An underlined word" in said(x)


def test_a_photographed_page(tmp_path, monkeypatch):
    im = Image.new("RGB", (595, 842), "white")
    src = tmp_path / "scan.pdf"
    im.save(src, "PDF")
    monkeypatch.setattr("papershelf.eyes.ready", lambda: False)
    r = twin.docx(src, tmp_path / "a.docx")
    assert r["scans"] == [0] and r["pictures"] == 1      # nobody can read it, so the photo itself stands on the page
    line = lambda y, *t, **k: {"x": 60, "y": y, "w": 200, "runs": [{"t": a, **k} for a in t]}
    model = {"w": 595, "h": 842, "items": [{"type": "text", "font": "tinos", "size": 11, "colour": "#112233", "lines": [line(100, "Moss drinks the rain"), line(114, "of the whole night", b=1)]},
             {"type": "table", "x": 60, "y": 200, "xs": [0, 50, 100], "ys": [0, 20], "cells": [[0, 0, 1, 1], [0, 1, 1, 2]], "stroke": "#000000", "sw": .8},
             {"type": "path", "d": "M300 300L340 300L340 340L300 340Z", "fill": "#ff0000", "box": [300, 300, 340, 340]}]}
    monkeypatch.setattr("papershelf.eyes.ready", lambda: True)
    monkeypatch.setattr("papershelf.remake.make", lambda im, tell=None: model)
    r = twin.docx(src, tmp_path / "b.docx", maths=False)
    x = zipfile.ZipFile(tmp_path / "b.docx").read("word/document.xml").decode()
    assert r["scans"] == [] and "Moss drinks the rain" in said(x) and "<w:b/>" in x and x.count("<w:gridCol") == 2 and r["pictures"] == 1


def test_a_pdf_in_another_language_keeps_its_look(tmp_path):
    from papershelf import tongues as T

    def ask(messages, most):
        return "\n".join(l.replace("Moss", "Mousse").replace("roof", "toit") for l in messages[1]["content"].split("\n"))

    def draw(c, n):
        c.t(60, 100, "Moss on the roof", "Helvetica-Bold", 14)
        flowing(c, 72, 140, 450)
    _, x, _ = made(tmp_path, draw, plain=True)
    assert '<w:spacing w:val=' not in x          # no letters are drawn together in a text that will change
    T.same(tmp_path / "a.docx", tmp_path / "fr.docx", T.Voice(ask, "fr"))
    y = zipfile.ZipFile(tmp_path / "fr.docx").read("word/document.xml").decode()
    assert "Mousse on the toit" in said(y) and "<w:b/>" in y


def test_quick_tasks_ask_for_the_look(tmp_path):
    from papershelf import tray
    assert tray.checked([{"do": "convert", "to": ["docx"], "look": "clean"}])[0]["look"] == "clean" and "look" not in tray.checked([{"do": "convert", "to": ["docx"], "look": "same"}])[0]


@pytest.mark.parametrize("name,want", [("ABCDEF+TimesNewRomanPS-BoldMT", "Times New Roman"), ("Calibri-Light", "Calibri"), ("CMR10", "Times New Roman"), ("DejaVuSansMono", "Courier New"), ("DejaVuSerif", "Georgia"), ("LMSans10", "Arial"), ("NimbusRomNo9L-Regu", "Times New Roman")])
def test_fonts_of_windows(name, want):
    assert twin.family(name, 4) == want
