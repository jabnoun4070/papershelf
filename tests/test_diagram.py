"""Pictures made by a program, such as a diagram of a paper: rebuilt with their colours, words and boxes, also one figure of a PDF."""
import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from papershelf import eyes, flat, press, remake, studio


def steps(size=(1300, 700)):
    im = Image.new("RGB", size, "white")
    q = ImageDraw.Draw(im)
    f = next((p for p in ("C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf") if os.path.isfile(p)), None)
    f = ImageFont.truetype(f, 26) if f else ImageFont.load_default(26)
    for x, y, t, c in ((60, 60, "Read the file", "#e8f3ec"), (480, 60, "Check the names", "#eef2fa"), (900, 60, "Write the report", "#f5f5f5"), (480, 400, "Ask the reader", "#eef2fa")):
        q.rounded_rectangle([x, y, x + 320, y + 140], 16, fill=c, outline="#245a7a", width=4)
        q.text((x + 40, y + 55), t, font=f, fill="#111111")
    q.line([380, 130, 476, 130], fill="#245a7a", width=4)
    return im


def test_a_drawing_is_told_from_a_photo():
    assert flat.drawn(steps()) == (255, 255, 255)
    a = np.random.default_rng(1).normal(225, 7, (500, 700, 3)).clip(0, 255).astype(np.uint8)
    assert flat.drawn(Image.fromarray(a)) is None


def test_a_picture_that_fills_the_page_does_not_burn_it_out():
    """The paper behind a large picture is unknown: it must not be taken for black, which made everything there white."""
    im = steps()
    page, light = flat.even(im, [(40, 0, 1300, 700)])
    a, b = np.asarray(im).astype(int), np.asarray(page).astype(int)
    assert light.min() > 200 and np.abs(a - b).mean() < 12
    page, _ = flat.even(im, [(40, 0, 1300, 700)], (255, 255, 255))
    assert np.asarray(page)[0, 0].tolist() == [255, 255, 255]


def test_what_is_see_through_stands_on_white(tmp_path, monkeypatch):
    im = Image.new("RGBA", (300, 200), (0, 0, 0, 0))
    im.save(tmp_path / "x.png")
    monkeypatch.setattr(studio, "paper_file", lambda *_: None)
    monkeypatch.setattr(studio, "original", lambda *_: tmp_path / "x.png")
    assert studio.picture(tmp_path, "a" * 12).getpixel((5, 5)) == (255, 255, 255)


@pytest.mark.skipif(not eyes.state().get("ready"), reason="needs the eyes")
def test_a_diagram_is_rebuilt_with_its_boxes_and_words():
    m = remake.make(steps())
    said = " ".join("".join(r.get("t", "") for r in ln["runs"]) for i in m["items"] if i["type"] == "text" for ln in i["lines"])
    assert all(w in said for w in ("Read the file", "Check the names", "Write the report", "Ask the reader"))
    fills = {i.get("fill") for i in m["items"] if i["type"] == "rect"}
    assert len([i for i in m["items"] if i["type"] == "rect" and i.get("fill")]) >= 4 and len(fills) >= 3
    assert not [i for i in m["items"] if i["type"] == "image" and i["w"] * i["h"] > .3 * m["w"] * m["h"]]


@pytest.mark.skipif(not eyes.state().get("ready"), reason="needs the eyes")
def test_dark_boxes_and_arrows_are_drawn_once():
    """Boxes in strong colours with arrows between them were cut out as one picture, and then drawn again over it."""
    im = Image.new("RGB", (1500, 900), "white")
    q = ImageDraw.Draw(im)
    f = ImageFont.truetype(str(press.FONTS / "DejaVuSans.ttf"), 22)
    names = ("Read", "Clean", "Sort", "Count", "Draw")
    for n, t in enumerate(names):
        x = 60 + 285 * n
        q.rectangle([x, 380, x + 220, 470], fill="#1d4ed8", outline="#1e3a8a", width=3)
        q.text((x + 110, 425), t, font=f, fill="white", anchor="mm")
        q.line([x + 110, 470, 750, 690], fill="#6b7280", width=2)
    q.rectangle([500, 690, 1000, 790], fill="#93c5fd", outline="#2563eb", width=3)
    q.text((750, 740), "One table for all", font=f, fill="#111111", anchor="mm")
    q.text((750, 200), "How a file becomes a table", font=f, fill="#111111", anchor="mm")
    m = remake.make(im)
    said = " ".join(r.get("t", "") for i in m["items"] if i["type"] == "text" for ln in i["lines"] for r in ln["runs"])
    assert "One table for all" in said and sum(t in said for t in names) >= 4
    assert sum(i["type"] == "rect" and bool(i.get("fill")) for i in m["items"]) >= 6
    big = [i for i in m["items"] if i["type"] == "image" and i["w"] * i["h"] > .05 * m["w"] * m["h"]]
    assert not big, "the boxes are drawn, so no picture of them stands under them"
    assert not any(i["type"] == "mark" for i in m["items"])


def test_how_much_lies_in_a_box():
    assert remake._lies([10, 10, 20, 20], [0, 0, 30, 30]) == 1 and remake._lies([0, 0, 30, 30], [10, 10, 20, 20]) < .2
    assert remake._lies([10, 15, 20, 15], [0, 0, 30, 30]) == 1 and remake._lies([40, 40, 50, 50], [0, 0, 30, 30]) == 0
