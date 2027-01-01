"""What cannot be set in letters again stays as it looks: Arabic, diagrams, and every line that was seen but not drawn. All pages here are invented."""
import base64
import io

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from papershelf import eyes, flat, kept, ocr, press, remake, studio

F = lambda n: ImageFont.truetype(str(press.FONTS / "DejaVuSans.ttf"), n)
Q = lambda x0, y0, x1, y1: np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], np.float32)
see = pytest.mark.skipif(not eyes.state().get("ready"), reason="needs the eyes")
AR = ["روزنامة الامتحانات", "انطلاق الدروس", "فروض المراقبة", "عطلة الشتاء", "امتحانات السداسي الأول"]
DAYS = ["2030/09/01", "2030/09/12", "2030/11/09", "2030/12/13", "2031/01/04"]


def calendar():
    im = Image.new("RGB", (1300, 900), "white")
    q = ImageDraw.Draw(im)
    for n, (t, d) in enumerate(zip(AR, DAYS)):
        q.rectangle([100, 120 + 110 * n, 1200, 230 + 110 * n], outline="black", width=3)
        q.text((1150, 175 + 110 * n), t, font=F(40), fill="black", anchor="rm")
        q.text((160, 175 + 110 * n), d, font=F(36), fill="black", anchor="lm")
    q.line([500, 120, 500, 670], fill="black", width=3)
    return im


# ---------- Arabic ----------
def lines(ar=5, la=0):
    found = [(Q(700, 150 + 110 * n, 1150, 200 + 110 * n), {"sure": .6, "text": "cliill"}) for n in range(ar)]
    return found + [(Q(100, 1000 + 60 * n, 700, 1040 + 60 * n), {"sure": .97, "text": "a plain line"}) for n in range(la)]


def reader(monkeypatch, script, words):
    monkeypatch.setattr(ocr, "program", lambda: "tesseract")
    monkeypatch.setattr(ocr, "_orientation", lambda p: (0, script))
    monkeypatch.setattr(ocr, "_arabic", lambda *a: ([[*w, 90, 0, 0, 0] for w in words], 0.0))


def test_a_page_that_is_mostly_arabic_is_told(monkeypatch):
    reader(monkeypatch, "Arabic", [(710, 155 + 110 * n, 1140, 195 + 110 * n, "الدروس") for n in range(5)])
    boxes, all_ = kept.arabic(Image.new("RGB", (1300, 900), "white"), lines(5, 2))
    assert all_ and len(boxes) == 5


def test_two_arabic_lines_on_a_french_page_are_told_alone(monkeypatch):
    reader(monkeypatch, "Latin", [(710, 155 + 110 * n, 1140, 195 + 110 * n, "الجامعة") for n in range(2)])
    boxes, all_ = kept.arabic(Image.new("RGB", (1300, 3000), "white"), lines(2, 30))
    assert not all_ and len(boxes) == 2


def test_a_page_without_arabic_is_left_to_the_reader(monkeypatch):
    called = []
    monkeypatch.setattr(ocr, "_arabic", lambda *a: called.append(1) or ([], 0.0))
    assert kept.arabic(Image.new("RGB", (50, 50)), lines(0, 20)) == ([], False) and not called       # and nothing is asked: it costs no time
    reader(monkeypatch, "Latin", [])
    assert kept.arabic(Image.new("RGB", (50, 50)), lines(4, 10)) == ([], False)                      # unsure, but no Arabic: handwriting, small print


def test_every_mark_of_a_kept_page_is_in_one_of_its_pieces():
    im = calendar()
    I = remake.ink(np.asarray(im))
    m = kept.whole({"I": I, "page": im, "arabic": [[700, 150, 1150, 200]]})
    x0, y0 = m["view"][:2]
    k = m["w"] / (m["view"][2] - m["view"][0])
    left = I > 60
    for i in m["items"]:
        a, b = i["x"] / k + x0, i["y"] / k + y0
        e = 1 + round(i.get("sw", 0) / k)               # a line of the table is as wide outside as inside
        left[max(0, int(b) - e):int(b + i["h"] / k) + e + 1, max(0, int(a) - e):int(a + i["w"] / k) + e + 1] = False
    t = [i for i in m["items"] if i["type"] == "table"]
    assert not left.any() and m["kept"] == "arabic" and all(i["type"] in ("image", "table") for i in m["items"])
    assert len(t) == 1 and len(t[0]["cells"]) == 10     # the lines are drawn again, five rows with two cells


@see
@pytest.mark.skipif(not ocr.program(), reason="needs Tesseract")
def test_an_arabic_calendar_keeps_each_text_beside_its_date():
    """It was rebuilt with Latin letters, and its texts stood one row too high."""
    m = remake.make(calendar())
    assert m.get("kept") == "arabic" and not [i for i in m["items"] if i["type"] == "text"]
    t = next(i for i in m["items"] if i["type"] == "table")
    rows = [t["y"] + (a + b) / 2 for a, b in zip(t["ys"], t["ys"][1:])]
    at = [[i for i in m["items"] if i["type"] == "image" and abs(i["y"] + i["h"] / 2 - y) < 12] for y in rows]
    assert all(len(r) == 2 and max(i["x"] for i in r) > t["x"] + t["xs"][1] > min(i["x"] for i in r) for r in at)


# ---------- nothing is lost in silence ----------
def test_a_line_that_was_seen_and_not_drawn_is_found():
    P = lambda x, y: (x / 2, y / 2)
    items = [{"type": "text", "size": 12, "lines": [{"x": 50, "y": 60, "w": 200, "runs": [{"t": "here"}]}]}, {"type": "rect", "x": 0, "y": 0, "w": 600, "h": 800}]
    found = [(Q(100, 95, 500, 125), {"text": "here", "sure": .9}), (Q(100, 395, 500, 425), {"text": "not here", "sure": .9}), (Q(100, 595, 130, 625), {"text": "·", "sure": .5})]
    assert kept.lost(found, items, P, (0, 0, 1200, 1600)) == [[100, 395, 500, 425]]


def test_a_photo_is_not_cut_like_a_screenshot():
    """Paper before a camera is lighter here and darker there. The lower half of a tall photo was cut away."""
    a = np.full((2400, 1200, 3), 205, np.float32) + np.linspace(-34, 30, 2400)[:, None, None] + np.random.default_rng(2).normal(0, 2, (2400, 1200, 3))
    a[:260] = 120                                       # the table behind the sheet
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    assert flat.screen(im).size == im.size


# ---------- diagrams ----------
def boxes(n, lines_=1, ties=3):
    B = [{"type": "rect", "x": 20 + 130 * i, "y": 50, "w": 100, "h": 60} for i in range(n)]
    T = [{"type": "text", "size": 10, "lines": [{"x": 40 + 130 * i, "y": 66 + 9 * k, "w": 50, "runs": [{"t": "word"}]} for k in range(lines_)]} for i in range(n)]
    return {"items": [*B, *T, *[{"type": "line"}] * ties]}


def test_what_is_a_diagram():
    assert kept.diagram(boxes(5)) and kept.diagram(boxes(6, 3))
    assert not kept.diagram(boxes(3)) and not kept.diagram(boxes(5, 9)) and not kept.diagram(boxes(5, 1, 0))       # a few frames, panels full of text, a form without lines
    page = boxes(4)
    page["items"].append({"type": "text", "size": 10, "lines": [{"x": 20, "y": 300 + 14 * k, "w": 500, "runs": [{"t": "a sentence"}]} for k in range(20)]})
    assert not kept.diagram(page)


def test_a_diagram_stays_one_sharp_picture():
    im = Image.new("RGB", (1860, 1000), "#ffffff")
    ImageDraw.Draw(im).rectangle([100, 100, 500, 300], fill="#1d4ed8")
    m = kept.drawing(im)
    i, = m["items"]
    with Image.open(io.BytesIO(base64.b64decode(i["src"].split(",")[1]))) as got:
        assert got.size == im.size and got.convert("RGB").getpixel((300, 200)) == (29, 78, 216)
    assert m["kept"] == "diagram" and abs(i["w"] / i["h"] - 1.86) < .01


def test_a_figure_is_taken_as_it_lies_in_the_pdf(tmp_path):
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    im = Image.new("RGB", (1600, 800), "white")
    ImageDraw.Draw(im).rectangle([200, 200, 800, 600], fill="#1d4ed8")
    f = tmp_path / "a.pdf"
    c = canvas.Canvas(str(f), pagesize=(600, 800))
    c.drawString(60, 760, "6   A. Writer")
    c.drawImage(ImageReader(im), 100, 500, 400, 200)
    c.showPage()
    c.drawImage(ImageReader(im), 100, 500, 400, 200)
    c.drawString(200, 600, "a word laid over it")
    c.save()
    got = studio._inside(f, 1, [95, 40, 505, 305])      # the border took in the line above
    assert got and abs(got.width - 1600) < 3 and got.getpixel((400, 400)) == (29, 78, 216)
    assert studio._inside(f, 2, [95, 95, 505, 305]) is None      # then the page itself is looked at
    assert studio._inside(f, 1, [95, 400, 505, 700]) is None


def heard(rows):
    """Words as the Arabic reader gives them: each row from right to left, [(word, how sure)]."""
    out = []
    for n, r in enumerate(rows):
        x = 900
        for t, sure in r:
            out.append([x - 14 * len(t), 40 + 60 * n, x, 70 + 60 * n, t, sure, 30, 0, n])
            x -= 14 * len(t) + 10
    return out


def test_the_words_of_an_arabic_piece_go_with_it():
    got = kept.told(heard([[("بريد", 95), ("في", 93), ("28", 97), ("أكتوير", 90), ("2031", 95)], [("قي", 88), ("آجال", 60), ("العمل", 95)]]), (0, 0, 1000, 300))
    assert [x["t"] for x in got] == ["بريد في 28 أكتوبر 2031", "في آجال العمل"]       # a month with one wrong letter, and a word that is none
    assert [w[0] for w in got[1]["weak"]] == ["آجال"]                                     # it is shown for checking
    x, y, w, h = got[0]["b"]
    assert .85 < x + w <= .91 and .1 < y < .2 and .05 < h < .15


@pytest.mark.parametrize("row,left", [
    ([("0202020002", 91)], True), ([("2031/14/03", 95)], True), ([("2031/11/03", 95)], False), ([("2031/11/03", 65)], True), ([("ام", 10), ("سلم", 20), ("لعي", 12)], True), ([("العطلة", 92), ("00000", 90)], True)])
def test_a_doubtful_number_stays_a_picture(row, left):
    assert (kept.told(heard([row]), (0, 0, 1000, 300)) == []) == left


def test_columns_of_an_arabic_table_are_not_one_sentence():
    a, b = heard([[("انطلاق", 95), ("الدروس", 95)]]), heard([[("2031/09/12", 96)]])
    for w in b:
        w[0] -= 500
        w[2] -= 500
    assert sorted(x["t"] for x in kept.told(a + b, (0, 0, 1000, 300))) == ["2031/09/12", "انطلاق الدروس"]
