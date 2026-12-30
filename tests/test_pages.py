"""Rebuild this page: what photos of exam papers taught. Every page, name and number here is invented."""
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from papershelf import eyes, flat, kept, press, remake, typeset

F = lambda n, bold=False: ImageFont.truetype(str(press.FONTS / ("DejaVuSans-Bold.ttf" if bold and (press.FONTS / "DejaVuSans-Bold.ttf").exists() else "DejaVuSans.ttf")), n)
see = pytest.mark.skipif(not eyes.state().get("ready"), reason="needs the eyes")
AR = lambda x0, x1, t, p=95: [x0, 10, x1, 40, t, p, 0, 0, 0]              # a word of an Arabic line
LA = lambda x0, x1, t, p=95: [x0, 10, x1, 40, t, p, 0, 0, 0, 1]           # a Latin word, a number or a sign in it
Q = lambda x0, y0, x1, y1: np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], np.float32)


# ---------- Arabic with letters of geometry ----------
def test_a_formula_in_an_arabic_line_keeps_its_own_direction():
    row = [AR(500, 560, "البعد"), LA(300, 340, "cm"), LA(270, 290, "3"), LA(240, 260, "="), LA(200, 230, "AD"), AR(100, 160, "إذن")]
    row.sort(key=lambda w: -w[2])
    assert " ".join(kept.spoken(row)) == "البعد AD = 3 cm إذن"


def test_two_days_stand_in_the_order_in_which_the_line_reads_them():
    assert kept._dates("2031/02/09 - 2031/01/30") == "2031/01/30—2031/02/09"
    assert kept._dates("2031/01/30") == "2031/01/30"


def test_a_year_that_was_cut_is_taken_whole_from_the_other_reader_and_shown():
    more = [LA(100, 130, "20"), LA(140, 160, "3"), AR(300, 400, "ماي")]
    kept._numbers(more, [[98, 8, 172, 42, "2031", 90]])
    assert [w[4] for w in more] == ["2031", "ماي"] and more[0][5] < 62      # below 62 it is one of the places to check


def test_two_readers_that_differ_about_a_number_are_never_sure():
    w = LA(100, 160, "31", 97)
    kept._vote(w, [[100, 10, 160, 40, "81", 70]])
    assert w[4] == "31" and w[5] <= 61


def test_two_readers_that_agree_about_a_word_are_sure():
    w = AR(100, 160, "النقطة", 70)
    kept._vote(w, [[100, 10, 160, 40, "النقطة", 90]])
    assert w[5] >= 94


def test_the_answers_in_red_keep_their_colour_and_light_letters_stay_in_the_picture():
    im = Image.new("RGB", (900, 300), "white")
    q = ImageDraw.Draw(im)
    q.text((40, 20), "a black line here", font=F(40), fill="black")
    q.text((40, 110), "a red answer here", font=F(40), fill=(150, 30, 60))
    q.rectangle([20, 200, 600, 280], fill=(70, 20, 90))
    q.text((40, 215), "a light title", font=F(40), fill="white")
    got = kept._say([{"t": "x", "b": [.03, y / 300, .5, 50 / 300]} for y in (20, 110, 215)], im)["say"]
    assert "c" not in got[0] and "no" not in got[0] and got[2]["no"] == 1
    r, g, b = (int(got[1]["c"][n:n + 2], 16) for n in (1, 3, 5))
    assert r > g + 60 and r > b + 40


@pytest.mark.skipif(not eyes.arabic_there(), reason="needs the reader of Arabic")
def test_the_reader_of_arabic_travels_with_the_program():
    from papershelf import ocr
    im = Image.new("RGB", (420, 70), "white")
    ImageDraw.Draw(im).text((400, 35), "النقطة", font=F(40), fill="black", anchor="rm")
    assert ocr and kept._plain(eyes.arabic([im])[0][0]) == kept._plain("النقطة")


# ---------- a watermark ----------
def sheet(mark=True):
    im = Image.new("RGB", (1200, 1600), "white")
    if mark:
        m = Image.new("L", (1500, 200), 0)
        ImageDraw.Draw(m).text((750, 100), "INVENTED SCHOOL", font=F(140, True), fill=255, anchor="mm", stroke_width=4)
        m = m.rotate(50, expand=True)
        im.paste((178, 178, 178), (600 - m.width // 2, 800 - m.height // 2), m)
    q = ImageDraw.Draw(im)
    for n in range(26):
        q.text((80, 80 + 55 * n), "a plain line of an exam that nobody wrote", font=F(28), fill="black")
    return im


def test_a_watermark_is_lifted_off_the_words_and_can_be_put_back():
    im = sheet()
    out, share, grey = flat.watermark(im, 30)
    a, b, clean = (np.asarray(x.convert("L")).astype(int) for x in (im, out, sheet(False)))
    assert abs(grey - 178) < 6 and ((a > 160) & (a < 196)).sum() > 20 * ((b > 160) & (b < 196) & (clean > 250)).sum()
    assert (b[clean < 60] < 110).mean() > .97                              # the words are as black as they were


def test_a_page_without_a_watermark_is_not_touched():
    assert flat.watermark(sheet(False), 30) is None
    im = sheet(False)
    ImageDraw.Draw(im).rectangle([700, 300, 1100, 500], fill=(180, 180, 180))       # a grey field is none
    assert flat.watermark(im, 30) is None


# ---------- words, numbers and small print ----------
def ink_of(draw, w=700, h=60):
    im = Image.new("L", (w, h), 0)
    draw(ImageDraw.Draw(im))
    return np.asarray(im)


def place(t, x, size=30):
    return [x + F(size).getlength(t[:n]) + F(size).getlength(t[n]) / 2 for n in range(len(t))]


def test_a_letter_of_a_list_and_a_tick_are_no_part_of_the_word_beside_them():
    L = ink_of(lambda q: (q.text((10, 10), "a-", font=F(30), fill=255), q.text((80, 10), "leaf", font=F(30), fill=255)))
    got = remake._apart(L, "a-leaf", [*place("a-", 10), *place("leaf", 80)], 10, 150, .9)
    assert [w.t for w in got] == ["a-", "leaf"] and got[1].box[0] >= 78


def test_a_minus_sign_is_never_cut_from_its_number():
    L = ink_of(lambda q: (q.text((10, 10), "=-", font=F(30), fill=255), q.text((80, 10), "1", font=F(30), fill=255)))
    assert [w.t for w in remake._apart(L, "=-1", [*place("=-", 10), *place("1", 80)], 10, 100, .9)] == ["=-1"]


def test_a_small_low_number_after_a_letter_is_seen():
    low = ink_of(lambda q: (q.text((10, 5), "Z", font=F(34), fill=255), q.text((33, 24), "2", font=F(20), fill=255)))
    same = ink_of(lambda q: q.text((10, 5), "Z2", font=F(34), fill=255))
    word = lambda L: remake.Word("Z2", [8, int(np.flatnonzero(L.any(1))[0]), int(np.flatnonzero(L.any(0))[-1]) + 1, int(np.flatnonzero(L.any(1))[-1]) + 1])
    a, b = word(low), word(same)
    a.low, b.low = remake._lowered(low, a), remake._lowered(same, b)
    assert remake._low(a) == "Z₂" and remake._low(b) == "Z2"


def test_two_boxes_that_share_a_number_are_parted_in_the_gap():
    I = np.zeros((60, 400), np.uint8)
    I[15:45, 20:120] = I[15:45, 150:260] = 255
    a, b = Q(15, 12, 170, 48), Q(100, 12, 265, 48)
    remake._no_twice(I, [a, b])
    assert 120 < a[1, 0] < b[0, 0] < 150


def test_common_slips_of_the_eye_are_put_right_and_real_words_stay():
    fix = lambda t: remake.SLIPS.sub(lambda m: m[1] + {"d": "cl", "D": "Cl"}[m[2]] + m[3], remake.FIRST.sub("1ère", t))
    assert [fix(t) for t in ("dasse.", "Dasse", "1ºrº", "danse", "date", "dimanche")] == ["classe.", "Classe", "1ère", "danse", "date", "dimanche"]


# ---------- tables ----------
def ruled(cells=True):
    I = np.zeros((500, 900), np.uint8)
    if cells:
        for y in (50, 95, 140, 185):
            I[y:y + 3, 50:853] = 255
        for x in (50, 450, 850):
            I[50:188, x:x + 3] = 255
    else:                                       # the net of a graph
        for n in range(16):
            I[50 + 20 * n:52 + 20 * n, 50:352] = 255
            I[50:352, 50 + 20 * n:52 + 20 * n] = 255
    I[400:403, 300:560] = 255                   # an underline
    return I


def test_only_the_lines_of_a_table_are_taken_away_before_reading():
    got = typeset.rows_ruled(ruled(), 25)
    assert got[50:188].sum() > 3000 and not got[395:410].any()             # the underline is left where it is
    assert not typeset.rows_ruled(ruled(False), 25).any()


# ---------- the whole page ----------
@see
def test_a_logo_is_not_turned_into_a_letter_and_no_word_is_stretched():
    im = Image.new("RGB", (1200, 1500), "white")
    q = ImageDraw.Draw(im)
    for n, c in enumerate([(200, 30, 40), (30, 60, 160), (220, 160, 30)]):
        q.ellipse([500 + 14 * n, 60 + 14 * n, 660 - 14 * n, 220 - 14 * n], outline=c, width=9)
    q.polygon([(560, 180), (580, 95), (600, 180)], fill=(200, 30, 40))
    for n in range(18):
        q.text((90, 290 + 60 * n), f"{n + 1}) An invented question about nothing at all", font=F(28), fill="black")
    m = remake.make(im)
    assert any(i["type"] in ("image", "path") and i.get("y", 0) < 120 or i["type"] == "image" for i in m["items"])
    for i in m["items"]:
        if i["type"] == "text":
            said = " ".join(r.get("t", "") for l in i["lines"] for r in l["runs"]).strip()
            assert len(said) > 2 and all(v[1] <= .13 * i["size"] for l in i["lines"] for v in l["at"])
