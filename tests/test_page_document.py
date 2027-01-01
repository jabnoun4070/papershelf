"""A photographed page as a document: words, formulas, tables, figures, the writing desk and FlowCraft. Everything is drawn or invented here; no model is needed."""
import base64
import importlib.util
import io
import json

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from papershelf import pen, remake, sheet, studio, together, typeset
from papershelf.library import build
from test_travel import world  # noqa: F401  (the other program, played by a small script)

needs_cv2 = pytest.mark.skipif(not importlib.util.find_spec("cv2"), reason="opencv comes with the eyes, which are optional")


# ---------- words of a line ----------
def drawn(words, gaps, h=34):
    """A line with these words and these gaps before each of them. Gives its ink and where each letter stands."""
    f = ImageFont.load_default(24)
    im = Image.new("L", (900, h), 0)
    d, x, at = ImageDraw.Draw(im), 0, []
    for w, g in zip(words, gaps):
        if at:
            at.append(x + g / 2)
        x += g
        for c in w:
            n = d.textlength(c, font=f)
            d.text((x, 3), c, 255, font=f)
            at.append(x + n / 2)
            x += n + 1
    W = int(x + 8)
    return np.asarray(im)[:, :W].astype(np.float32), " ".join(words), [a / W for a in at]


@pytest.mark.parametrize("gaps", [(8, 9, 22, 9), (8, 30, 7, 8), (8, 7, 7, 40), (8, 8, 8, 8)])
def test_no_word_of_a_line_is_lost(gaps):
    words = ["Time", ":", "2h", "only"]
    ink, t, at = drawn(words, gaps)
    got = remake._split(ink, t, at, [1.0] * len(t))
    assert [w.t for w in got] == words
    assert all(a.box[2] <= b.box[0] for a, b in zip(got, got[1:]))


def test_words_without_a_gap_are_kept():
    ink, t, at = drawn(["Time:2h"], (8,))
    got = remake._split(ink, "Time: 2h", [*at[:5], (at[4] + at[5]) / 2, *at[5:]], [1.0] * 8)
    assert " ".join(w.t for w in got) == "Time: 2h"


# ---------- tables ----------
def net(xs, ys, skip=(), bend=0.0, size=(900, 500)):
    im = Image.new("L", size, 0)
    d = ImageDraw.Draw(im)
    y_ = lambda x, y: y + bend * (x - xs[0])
    for r, y in enumerate(ys):
        for c in range(len(xs) - 1):
            if ("h", r, c) not in skip:
                d.line([xs[c], y_(xs[c], y), xs[c + 1], y_(xs[c + 1], y)], 255, 3)
    for c, x in enumerate(xs):
        for r in range(len(ys) - 1):
            if ("v", r, c) not in skip:
                d.line([x, y_(x, ys[r]), x, y_(x, ys[r + 1])], 255, 3)
    return np.asarray(im).astype(np.float32)


def words_in(xs, ys):
    """A word in the middle of each cell: lines around nothing are a drawing."""
    return [remake.Line("word", [(a + b) // 2 - 20, (c + d) // 2 - 10, (a + b) // 2 + 20, (c + d) // 2 + 10], [], 1.0) for a, b in zip(xs, xs[1:]) for c, d in zip(ys, ys[1:])]


@needs_cv2
@pytest.mark.parametrize("bend", [0, .03])
def test_the_cells_of_a_table(bend):
    T, _ = typeset.tables(net([100, 300, 500, 700], [100, 150, 200, 250], bend=bend), words_in([100, 300, 500, 700], [100, 150, 200, 250]), 24)
    assert len(T) == 1 and len(T[0]["xs"]) == 4 and len(T[0]["ys"]) == 4 and len(T[0]["cells"]) == 9
    assert {(c["r0"], c["c0"], c["r1"], c["c1"]) for c in T[0]["cells"]} == {(r, c, r + 1, c + 1) for r in range(3) for c in range(3)}


@needs_cv2
def test_joined_cells_stay_joined():
    T, _ = typeset.tables(net([100, 300, 500, 700], [100, 150, 200], skip={("v", 0, 1), ("v", 0, 2)}), words_in([100, 300, 500, 700], [100, 150, 200]), 24)
    assert (0, 0, 1, 3) in {(c["r0"], c["c0"], c["r1"], c["c1"]) for c in T[0]["cells"]} and len(T[0]["cells"]) == 4


@needs_cv2
def test_an_empty_net_is_no_table():
    assert not typeset.tables(net([100, 300, 500, 700], [100, 150, 200, 250]), [], 24)[0]


@needs_cv2
def test_a_drawing_is_no_table():
    im = Image.new("L", (600, 400), 0)
    ImageDraw.Draw(im).polygon([(100, 300), (500, 300), (300, 80)], outline=255, width=3)
    assert not [t for t in typeset.tables(np.asarray(im).astype(np.float32), [], 24)[0] if len(t["cells"]) > 1]


# ---------- formulas ----------
@pytest.mark.parametrize("got,said", [
    (r"A=(\begin{array}{ll}{2}&1\\ 0&3\\ \end{array})", r"\begin{pmatrix}2&1\\ 0&3\end{pmatrix}"),
    (r"\mathsf{det}(A)=6", r"\det(A)=6"), (r"\textstyle\int_{2}^{5}f(x)", r"\int_{2}^{5}f(x)")])
def test_a_formula_as_a_person_writes_it(got, said):
    assert said.replace(" ", "") in sheet.neat(got).replace(" ", "") and "textstyle" not in sheet.neat(got)


def test_the_point_of_a_list_is_no_part_of_its_formula():
    im = Image.new("L", (400, 60), 0)
    d = ImageDraw.Draw(im)
    d.ellipse([40, 24, 50, 34], fill=255)
    d.rectangle([70, 14, 74, 46], fill=255)
    d.rectangle([80, 14, 140, 20], fill=255)
    I = np.asarray(im).astype(np.float32)
    assert sheet._bullet(I, [36, 8, 200, 52], 40)[0] == 40
    d.rectangle([36, 27, 62, 30], fill=255)                                    # a minus sign is none
    im2 = Image.new("L", (400, 60), 0)
    e = ImageDraw.Draw(im2)
    e.rectangle([40, 28, 60, 31], fill=255)
    e.rectangle([74, 14, 78, 46], fill=255)
    assert sheet._bullet(np.asarray(im2).astype(np.float32), [36, 8, 200, 52], 40) is None


def line(x, y, *words):
    at, runs = [], []
    for t in words:
        runs.append(t)
        at.append([x, 0, x + 7 * len(t)])
        x += 7 * len(t) + 4
    return {"x": at[0][0], "y": y, "w": at[-1][2] - at[0][0], "runs": [{"t": " ".join(runs)}], "at": at}


def test_a_formula_takes_its_place_between_the_words():
    ln = line(60, 100, "Let")
    more = line(150, 100, "be", "given")
    ln = {**ln, "w": more["x"] + more["w"] - 60, "runs": [{"t": "Let be given"}], "at": ln["at"] + more["at"]}
    i = {"id": 1, "type": "text", "font": "tinos", "size": 11, "stretch": 1, "lead": 0, "align": "left", "colour": "#111111", "lines": [ln], "x": 60, "w": ln["w"]}
    items = [i]
    typeset.join(items, [{"tex": "x^{2}", "sure": .7, "end": ",", "box": [90, 90, 130, 103], "dot": None}], 11, "tinos", "#111111")
    r = items[0]["lines"][0]["runs"]
    assert [q.get("t", q.get("f")).strip() for q in r][:2] == ["Let", "x^{2}"] and "given" in r[-1]["t"]
    items[0]["id"] = 1
    c = typeset.checks(items, ["given"])
    assert {(q["k"], q["t"]) for q in c} == {("formula", "x^{2}"), ("word", "given")}


def test_the_point_before_a_formula_is_kept():
    items = []
    typeset.join(items, [{"tex": "f(1)=2", "sure": .9, "end": "", "box": [90, 90, 130, 103], "dot": [78, 95, 82, 99]}], 11, "tinos", "#111111")
    assert [q.get("t", q.get("f")).strip() for q in items[0]["lines"][0]["runs"]] == ["•", "f(1)=2"]


# ---------- what becomes of the page ----------
@pytest.fixture
def shelf(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    f, out = tmp_path / "files", tmp_path / "lib"
    f.mkdir()
    Image.new("RGB", (900, 1200), "#f2efe8").save(f / "sheet.jpg")
    build(f, out, log=lambda *_: None)
    s = (out / "data" / "library.js").read_text(encoding="utf-8")
    pid = json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))["papers"][0]["id"]
    return out, pid


def test_a_page_goes_to_the_writing_desk_with_its_figure(shelf):
    out, pid = shelf
    page = {"w": 595, "h": 842, "items": [{"id": 4, "type": "path", "kind": "figure", "d": "M0 0L9 0L9 9Z", "fill": "#111111", "box": [0, 0, 9, 9]}]}
    with pytest.raises(ValueError):
        studio.to_desk(out, pid, 1, {"text": "x"})
    studio.place(out, pid, 1).parent.mkdir(exist_ok=True)
    studio.place(out, pid, 1).write_text(json.dumps(page), encoding="utf-8")
    b = io.BytesIO()
    Image.new("RGB", (400, 200), "red").save(b, "PNG")
    src = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
    d = studio.to_desk(out, pid, 1, {"title": "Sheet", "text": f"## Exercise 1\n\nLet $x^{{2}}=4$.\n\n![](page:{pid}/1/4)\n", "figures": {"4": {"src": src, "w": 100}, "../x": {"src": src}, "5": {"src": "http://a"}}})
    assert d["id"]
    assert studio.figure_file(out, pid, 1, 4).is_file() and not studio.figure_file(out, pid, 1, 5).exists()
    with Image.open(io.BytesIO(together.picture(out, f"page:{pid}/1/4")["png"])) as im:
        assert im.size == (400, 200) and abs(im.info["dpi"][0] - 288) < 2


def test_words_and_formulas_are_found_by_the_search(shelf, monkeypatch):
    out, pid = shelf
    model = {"w": 595, "h": 842, "view": (0, 0, 50, 50), "items": [{"id": 1, "type": "text", "lines": [{"runs": [{"t": "Solve "}, {"f": "x^{2}=4"}, {"t": " quickly"}]}]}], "checks": []}
    monkeypatch.setattr(remake, "see", lambda im, tell=None: {"flat": Image.new("RGB", (60, 60))})
    monkeypatch.setattr(remake, "build", lambda seen, tell=None: dict(model))
    monkeypatch.setattr(studio, "_need", lambda: None)
    monkeypatch.setattr("papershelf.apart.HERE", True)
    heard = []
    monkeypatch.setattr(studio, "said", lambda o, p, n, t: heard.append(t))
    assert studio.rebuild(out, pid, 1, lambda *a: None) == "The page is rebuilt."
    assert heard[0].split() == ["Solve", "x^{2}=4", "quickly"]


def test_a_page_goes_to_flowcraft(world):  # noqa: F811
    out, _, _, _, card, told, books = world
    pid = books["steps.pdf"]["id"]
    studio.place(out, pid, 1).parent.mkdir(exist_ok=True)
    studio.place(out, pid, 1).write_text(json.dumps({"w": 595, "h": 842, "view": 1, "items": [{"id": 1, "type": "line"}]}), encoding="utf-8")
    card()
    with pytest.raises(ValueError, match="2.4"):
        together.send_page(out, pid, 1, "A page")
    card(does=["figure", "code", "page"])
    together.send_page(out, pid, 1, "A  page", {"hand": False, "mark": True})
    a = told()
    q = json.loads(open(a[0], encoding="utf-8").read())
    assert "".join(open(a[0], encoding="utf-8").read(40).split()).startswith('{"papershelf":"page"') and q["page"]["items"] == [{"id": 1, "type": "line"}] and q["show"] == {"mark": True, "line": True, "hand": False}
    assert a[1:3] == ["--title", "A page"] and json.loads(a[4])["page"] == 1


def test_a_numbered_line_is_no_mistake():
    assert not [e for e in pen.own("1\\) Solve the equation.\n\na\\) Draw it.", "en") if "bracket" in e.get("why", "")]


@needs_cv2
def test_a_thin_line_under_a_pencil_goes_on():
    import cv2
    ink = np.zeros((300, 300), np.uint8)
    cv2.line(ink, (20, 20), (280, 280), 255, 2)                                # printed, from corner to corner
    cv2.line(ink, (20, 250), (240, 60), 255, 2)                                # the pencil across it
    print_ = np.zeros_like(ink)
    cv2.rectangle(print_, (5, 5), (22, 22), 255, -1)
    cv2.rectangle(print_, (278, 278), (296, 296), 255, -1)
    cv2.line(print_, (200, 200), (225, 225), 255, 2)                           # all that was surely print
    ink |= print_
    n, lab, st, _ = cv2.connectedComponentsWithStats((print_ > 0).astype(np.uint8))
    got = remake._go_on(lab, st, list(range(1, n)), ink > 0, 28) | (print_ > 0)
    assert all(got[max(0, i - 1):i + 2, max(0, i - 1):i + 2].any() for i in range(24, 278, 6))
    assert not got[200:250, 20:70].any() and not got[60:100, 200:240].any()    # and nothing of the pencil
