"""A page is made even before it is read: upright, level, light, and what is no letter is left alone."""
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from papershelf import eyes, flat, remake, suits

pytestmark = pytest.mark.skipif(not eyes.ready(), reason="the eyes are not here")
LINES = ["The keeper of the lighthouse climbed the steps", "Ships far out at sea counted the seconds", "On quiet nights he wrote in a small green book", "the wind, the height of the water and the boats", "and in the morning he put out the great lamp"]
ARABIC = ["كان الحارس يصعد كل مساء تسعين درجة", "وكانت السفن البعيدة تعد الثواني بين ومضتين", "وفي الليالي الهادئة كان يكتب في دفتر أخضر", "الريح وارتفاع الماء وأسماء القوارب التي مرت"]


def font(size, *names):
    for f in names:
        for d in ("/usr/share/fonts", "C:/Windows/Fonts", "/System/Library/Fonts"):
            for p in Path(d).rglob(f) if Path(d).exists() else ():
                return ImageFont.truetype(str(p), size)
    pytest.skip("no font for it")


def page(lines=LINES, f=None, ink="#111", ground="white", right=False):
    im = Image.new("RGB", (1400, 760), ground)
    d = ImageDraw.Draw(im)
    f = f or font(44, "DejaVuSans.ttf", "arial.ttf", "Arial.ttf")
    for n, t in enumerate(lines):
        d.text((1300 if right else 100, 100 + 110 * n), t, fill=ink, font=f, anchor="ra" if right else "la")
    return im


def text(im):
    return " ".join(t for t, _ in flat.best([eyes.take(im, q) for q in flat.upright(im)[1]]))


@pytest.mark.parametrize("angle", [90, 180, 270])
def test_a_turned_page_is_put_upright(angle):
    up, _ = flat.upright(page().rotate(angle, expand=True))
    assert up.size == (1400, 760) and np.abs(np.asarray(up).astype(int) - np.asarray(page())).mean() < 2


def test_an_arabic_page_is_not_turned_upside_down():
    if not eyes.arabic_there():
        pytest.skip("no reader of Arabic here")
    from PIL import features
    if not features.check("raqm"):
        pytest.skip("Arabic letters cannot be joined here")
    im = page(ARABIC, font(54, "Amiri-Regular.ttf", "NotoNaskhArabic-Regular.ttf", "arial.ttf", "DejaVuSans.ttf"), right=True)
    grain = Image.fromarray((np.asarray(im) * np.linspace(1, .5, im.width)[None, :, None] + np.random.default_rng(1).normal(0, 18, (im.height, im.width, 3))).clip(0, 255).astype(np.uint8))
    for p in (im, grain):
        up, _ = flat.upright(p)
        assert np.array_equal(np.asarray(up), np.asarray(p))
        back, _ = flat.upright(p.rotate(180))
        assert np.array_equal(np.asarray(back), np.asarray(p))


def test_the_lean_of_a_page_is_measured_and_undone():
    q = eyes.find(page().rotate(-7, expand=True, fillcolor="white"), 1600)
    assert abs(flat.lean(q) - 7) < .6
    even = flat.turned(page().rotate(-7, expand=True, fillcolor="white"), flat.lean(q))
    assert abs(flat.lean(eyes.find(even, 1600))) < .5
    assert flat.lean(eyes.find(page(), 1600)) == pytest.approx(0, abs=.3) and flat.lean([]) == 0


def test_a_dark_page_becomes_light_and_a_drawing_on_black_does_not():
    dark = page(ink="#e8e8e8", ground="#10202a")
    assert flat.night(dark) and not flat.night(page()) and flat.light_letters(dark, eyes.find(dark, 1280))
    a = np.asarray(flat.day(dark).convert("L"))
    assert np.median(a) > 245 and a.min() < 60 and "lighthouse" in text(flat.day(dark))
    im = Image.new("RGB", (900, 700), "black")
    d = ImageDraw.Draw(im)
    d.polygon([(100, 600), (450, 60), (800, 600)], fill="white")
    f = font(60, "DejaVuSans.ttf", "arial.ttf")
    for x, y, t in ((250, 480, "side b"), (480, 480, "side a")):
        d.text((x, y), t, fill="black", font=f)
    assert flat.night(im) and not flat.light_letters(im, eyes.find(im, 1280))


def test_a_dark_page_is_written_again():
    m = remake.make(page(ink="#e8e8e8", ground="#10202a"))
    assert "lighthouse" in str(m["items"]) and "great lamp" in str(m["items"])


def test_the_verdict_comes_from_a_trial():
    good = suits.look(page())
    assert good["level"] == "good" and good["read"] > .9
    assert suits.look(page().rotate(180))["level"] == "good"
    assert suits.look(page(ink="#eeeeee", ground="#101820"))["say"][-1].startswith("It has light letters")
    small = page().resize((240, 130), Image.LANCZOS)              # letters of five dots: it is not the size that counts, but whether they can be read
    assert suits.look(small)["level"] == "good" and "lighthouse" in str(remake.make(small)["items"])
    assert suits.look(page().filter(ImageFilter.GaussianBlur(16)))["level"] == "poor"


def test_a_word_without_a_place_does_no_harm():
    from types import SimpleNamespace
    L = np.zeros((40, 40), np.uint8)
    assert remake._lowered(L, SimpleNamespace(t="Z1", box=(10, 10, 10, 30))) == 0
    assert remake._lowered(L, SimpleNamespace(t="Z1", box=(10, 10, 11, 30))) == 0


def test_a_bent_page_is_laid_flat_and_a_flat_one_is_left():
    import cv2
    im = page()
    y, x = np.mgrid[0:im.height, 0:im.width].astype(np.float32)
    bent = Image.fromarray(cv2.remap(np.asarray(im), x, y + 55 * np.sin(x / im.width * 3.1), cv2.INTER_LINEAR, borderValue=(255, 255, 255)))
    even = flat.rolled(bent)
    assert even is not bent and flat.bent(even, eyes.find(even, 1600)) < .08 and "keeper of the lighthouse" in text(even)
    assert flat.rolled(im) is im


def test_the_grain_of_a_dark_photo_is_smoothed():
    im = page()
    noisy = Image.fromarray((np.asarray(im) * .7 + np.random.default_rng(3).normal(0, 40, (im.height, im.width, 3))).clip(0, 255).astype(np.uint8))
    assert flat.grain(im) < 1 and flat.grain(noisy) > 15 and flat.calm(im) is im
    assert flat.grain(flat.calm(noisy)) < 6 and "lighthouse" in text(flat.calm(noisy))
