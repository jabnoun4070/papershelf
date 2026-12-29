"""Reading exercises from photos, and the background of pictures. Everything here is drawn or invented for the test; no model is needed."""
import importlib.util
import numpy as np
import pytest
from PIL import Image, ImageDraw

from papershelf import cutout, remake, sheet

needs_cv2 = pytest.mark.skipif(not importlib.util.find_spec("cv2"), reason="opencv comes with the eyes, which are optional")


class Ln:
    def __init__(self, t, box, each=9):
        self.t, self.box, self.words, x = t, box, [], box[0]
        for w in t.split():
            self.words.append(sheet._Bit(w, [x, box[1], x + each * len(w), box[3]]))
            x += each * (len(w) + 1)


def bits(t):
    return [(b[0], b[1]) for b in sheet._segments(Ln(t, [0, 0, 900, 30]), None, None)]


# ---------- the background of a picture ----------
def logo(paper=(250, 250, 250), shade=0, size=(300, 160)):
    im = Image.new("RGB", size, paper)
    d = ImageDraw.Draw(im)
    d.ellipse([60, 30, 150, 120], fill="#d04010")
    d.ellipse([90, 60, 120, 90], fill=paper)
    d.line([170, 110, 260, 40], fill="#202040", width=5)
    if shade:
        a = np.asarray(im).astype(float) * np.linspace(1, 1 - shade, size[0])[None, :, None]
        im = Image.fromarray(a.astype(np.uint8))
    return im


@needs_cv2
@pytest.mark.parametrize("paper,shade", [((250, 250, 250), 0), ((238, 236, 230), 0), ((248, 248, 248), .06)])
def test_paper_around_a_logo_goes_away(paper, shade):
    r = cutout.clear(logo(paper, shade))
    a = np.asarray(r)
    assert r.mode == "RGBA" and a[5:20, :, 3].max() == a[70:80, 100:110, 3].max() == 0            # around it and inside the ring
    assert a[70, 75, 3] == 255 and np.abs(a[70, 75, :3].astype(int) - (208, 64, 16)).max() < 22      # its colour stays
    assert np.abs(np.asarray(cutout.white(r)).astype(int)[5:20] - 255).max() == 0


@needs_cv2
def test_a_photograph_keeps_its_background():
    x, y = np.meshgrid(np.arange(300), np.arange(200))
    im = Image.fromarray(np.stack([80 + x // 3, 60 + y // 2, 120 + 0 * x], -1).astype(np.uint8))
    assert cutout.clear(im) is None
    assert cutout.clear(logo((90, 140, 90))) is None                                             # a coloured ground only goes when asked
    assert np.asarray(cutout.clear(logo((90, 140, 90)), .3))[5:20, :, 3].max() == 0


def test_a_picture_is_opened_only_from_a_picture():
    im = logo()
    assert cutout.opened(cutout.url(im)).size == im.size
    for bad in ("http://example.org/a.png", "data:image/png;base64,AAAA", "data:text/html;base64,AAAA"):
        with pytest.raises(ValueError):
            cutout.opened(bad)


# ---------- words and signs ----------
def test_intervals_and_sets_are_taken_from_the_words():
    assert ("k", r"$]0\,;\,+\infty[$") in bits("la fonction h sur ]0 ; +∞[ est positive")
    assert ("k", r"$[2\,;\,5]$") in bits("sur [2;5] on trace la courbe")
    b = bits("un minimum sur ]1 ; 3[, justifier")
    assert ("k", r"$]1\,;\,3[$,") in b and ("t", "justifier") in b
    assert ("k", r"$n\in\mathbb{N}$") in bits("Pour tout neN la suite est positive")
    assert all(k == "t" for k, _ in bits("une phrase en français sans aucun signe"))


@pytest.mark.parametrize("a,b", [
    (r"\cdot\ W_{o}=7", "W_{0}=7"), (r"\overline{RST}", r"\widehat{RST}"), (r"\therefore]0\;;\;+\infty[", r"]0\;;\;+\infty["), (r"x\in]0\;;\;1[", r"x\in]0\;;\;1["),
    (r"\mathrm{IR^{*}}", r"\mathbb{R}^{*}"), (r"\lim_{n\rightarrow+\infty}W_{n}", r"\lim_{n\to+\infty}W_{n}"), (r"RST=\frac{\pi}{4}", r"\widehat{RST}=\frac{\pi}{4}")])
def test_formulas_as_they_are_printed(a, b):
    assert sheet.neat(a).replace(" ", "") == b.replace(" ", "")


@pytest.mark.parametrize("a,b", [
    ("1- Calculer la somme", "1) Calculer la somme"), ("2)- On pose", "2) On pose"), ("a/ Donner", "a) Donner"), ("-3 est un nombre", "-3 est un nombre"), ("Soit gla fonction", "Soit gla fonction"), ("Soit fla fonction", "Soit f la fonction"),
    ("un repère (o, I, D)", "un repère (o, I, J)"), ("définie sur N par", r"définie sur $\mathbb{N}$ par"), (r"Calculer $\overrightarrow{RS},\overrightarrow{RT}$", r"Calculer $\overrightarrow{RS}\cdot\overrightarrow{RT}$"),
    (r"on a $\left\{\begin{aligned}a\end{aligned}\right.$", r"on a $\left\{\begin{aligned}a\end{aligned}\right.$"), (r"si $x=6.$ On trace", r"si $x=6$. On trace")])
def test_lines_are_tidied(a, b):
    assert sheet._tidy_line(a) == b


def test_terms_of_sequences():
    rows = [{"t": r"$W_{n}=\begin{cases}{W_{n}=3}\\ {W_{n+1}=2W_{n}+1}\end{cases}$"}, {"t": "Exprimer $w_{n}$ puis $(w,)$ et $x$"}]
    sheet._terms(rows, doubt := [])
    assert "{W_{0}=3}" in rows[0]["t"] and rows[1]["t"] == "Exprimer $W_{n}$ puis $(W_{n})$ et $x$" and doubt        # and the reader is asked to look


def test_readings_that_cannot_be():
    assert not sheet._wrong(r"\frac{a}{b}=\left(1-\frac{3}{4}\right)^{n}")
    for f in (r"\frac{a}{b", r"\begin{array}{l}a", r"{\cal D}{\cal E}", r"\newcommand{\R}{\mathbb R}", r"\left(a"):
        assert sheet._wrong(f) > .1


# ---------- the page ----------
def page(draw):
    im = Image.new("RGB", (1000, 1400), (250, 250, 250))
    draw(ImageDraw.Draw(im))
    return im, remake.ink(np.asarray(im))


@needs_cv2
def test_a_figure_is_found_and_the_pencil_is_not():
    def draw(d):
        d.line([500, 300, 850, 300, 850, 500, 500, 500, 500, 300], fill="#303030", width=5)      # printed
        d.line([500, 500, 850, 300], fill="#c4c4c4", width=5)                                       # pencil
        d.text((468, 275), "R", fill="#303030")
        d.rectangle([40, 30, 960, 130], outline="#303030", width=5)                                 # the header
    im, I = page(draw)
    lines = [Ln("Collège du Phare", [60, 50, 300, 80]), Ln("Devoir de maison", [400, 50, 700, 80]), Ln("Soit RSTU un rectangle", [40, 300, 420, 330]), Ln("R", [465, 270, 485, 292])]
    figs, names = sheet._shapes(im, I, lines, [], 32, 205)
    assert len(figs) == 1 and [ln.t for ln in names] == ["R"]
    x0, y0, x1, y1 = figs[0]["box"]
    assert 440 < x0 < 500 and 255 < y0 < 300 and 848 < x1 < 870 and 498 < y1 < 520
    f = sheet.figure(im, figs[0]["box"], 205)
    a, raw = (np.asarray(cutout.opened(f[k]).convert("L")).astype(int) for k in ("src", "raw"))
    mid = (slice(int(400 - y0) - 4, int(400 - y0) + 16), slice(int(675 - x0) - 8, int(675 - x0) + 20))
    assert raw[mid].min() < 235 and a[mid].min() > 244 and a.min() < 40


def test_lines_cut_by_the_edge_are_left_out():
    def draw(d):
        for y in (100, 200, 300):
            for x in range(0 if y == 100 else 60, 500, 12):
                d.rectangle([x, y, x + 7, y + 24], fill="#303030")
    im, I = page(draw)
    a, b, c, d = Ln("reste de la phrase", [0, 95, 510, 130]), Ln("Une phrase entière", [55, 195, 510, 230]), Ln("= 4", [8, 295, 60, 330]), Ln("Une autre", [70, 295, 510, 330])
    good, cut = sheet._whole_lines([a, b, c, d], I)
    assert cut and good == [b, d]


@needs_cv2
def test_a_graph_without_the_sentence_under_it():
    def draw(d):
        d.line([200, 300, 800, 300], fill="black", width=4)
        d.line([500, 100, 500, 520], fill="black", width=4)
        d.arc([300, 180, 700, 460], 0, 200, fill="black", width=6)
        for x in range(120, 880, 14):
            d.rectangle([x, 620, x + 8, 644], fill="black")
    im, I = page(draw)
    b = remake._chart(I, [90, 80, 910, 660])
    assert b[1] < 110 and 515 < b[3] < 600


@pytest.mark.parametrize("t,yes", [("Collège du Phare", True), ("Durée : 1 h", True), ("2031/2032", True), ("Mathématiques", True), ("3e Sc. exp", True), ("Soit un triangle RST", False), ("Calculer la longueur RS", False)])
def test_headers(t, yes):
    assert bool(sheet.HEAD.search(t)) == yes


# ---------- the letters of a rebuilt page ----------
def printed(name, style, text, size=40):
    a, _ = remake._print(name, *style, text)
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    return np.asarray(im.resize((round(im.width * size / 64), round(im.height * size / 64)), Image.LANCZOS)).astype(np.float32) / 255


class Row:
    def __init__(self, words):
        self.ink, self.words, self.stretch, self.font, self.sans, self.size, x = np.zeros((90, 1600), np.float32), [], 1.0, "gelasio", False, 40, 10
        for t, style, other in words:
            a = printed(other, style, t)
            y = 60 - a.shape[0]
            self.ink[y:y + a.shape[0], x:x + a.shape[1]] = a
            self.words.append(remake.Word(t, [x, y, x + a.shape[1], y + a.shape[0]]))
            self.words[-1].fit = {}
            x += a.shape[1] + 14
        self.t = " ".join(w[0] for w in words)


@needs_cv2
def test_upright_words_are_not_made_italic_when_the_font_is_another():
    # another font than the one the page is set in: its round letters can look like the italic ones
    ln = Row([(t, (0, 0), "tinos") for t in "transmet un message explicatif aux places getCode(), getPrix()".split()])
    for w in ln.words:                          # as if the shapes spoke for italic
        w.fit = {("gelasio", st): (.72 + .06 * st[1], 1.0, 40, 1) for st in remake.STYLES}
    remake._style(ln, "gelasio")
    assert not [w.t for w in ln.words if len(w.t) > 4 and w.style[1]]


@needs_cv2
def test_italic_words_stay_italic():
    ln = Row([(t, (0, 1), "tinos") for t in "les encadrements précédents".split()])
    remake._style(ln, "tinos")
    assert all(w.style[1] for w in ln.words)
