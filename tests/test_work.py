"""Tables, corrections by hand, pictures and equations of the workbench."""
import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

from papershelf import cells, fixes, formulas, grids, looks, sheets
from papershelf.library import build, read_json

import pypdfium2 as pdfium

from papershelf.layout import read_page

ROWS = [["Classifier", "Function", "By video", "By actor"], ["Forest", "Mean", "98.37", "74.71"], ["", "Max", "98.26", "75.86"], ["Linear", "Mean", "99.08", "67.59"], ["", "Max", "99.38", "73.65"], ["Total", "", "395.09", "291.81"]]


def sheet(path, rows=ROWS, style=(), lines=True, title="Table 1. Accuracy of the classifiers"):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(72, 780, "Results of the year")
    c.setFont("Helvetica", 10)
    for k in range(6):
        c.drawString(72, 750 - 13 * k, "Some words before the table, so that the page has a paragraph of plain text to read first.")
    if title:
        c.drawString(72, 640, title)
    t = Table(rows, style=TableStyle([("GRID", (0, 0), (-1, -1), .6, colors.black)] * lines + list(style)))
    t.wrapOn(c, 400, 400)
    t.drawOn(c, 72, 630 - t._height)
    c.save()
    return [72, 842 - 630, 72 + t._width, 842 - 630 + t._height]


def page(path):
    pdf = pdfium.PdfDocument(str(path))
    return pdf, read_page(pdf, 0)


def test_merged_cells(tmp_path):
    box = sheet(tmp_path / "a.pdf", style=[("SPAN", (0, 1), (0, 2)), ("SPAN", (0, 3), (0, 4)), ("SPAN", (0, 5), (1, 5))])
    t = cells.read_table(page(tmp_path / "a.pdf")[1], box)
    assert t["rows"][1][2:] == ["98.37", "74.71"] and t["head"] == 1
    assert sorted(t["spans"]) == [[1, 0, 2, 1], [3, 0, 2, 1], [5, 0, 1, 2]]


def test_columns_without_lines(tmp_path):
    rows = [["Model", "Acc", "F1"], ["Text only", "58.3%", "48.2%"], ["Audio only", "17.7%", "13.4%"], ["Equal averaging", "61.0%", "35.1%"], ["Cross attention", "65.1%", "40.0%"]]
    box = sheet(tmp_path / "a.pdf", rows, [("LINEABOVE", (0, 0), (-1, 0), 1, colors.black), ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black), ("LINEBELOW", (0, -1), (-1, -1), 1, colors.black)], lines=False)
    pg = page(tmp_path / "a.pdf")[1]
    assert cells.read_table(pg, box)["rows"] == rows
    given = cells.read_table(pg, box, cols=[box[0] + 90])            # the reader draws one border only
    assert [len(r) for r in given["rows"]] == [2] * 5


def test_table_without_caption_is_found(tmp_path):
    sheet(tmp_path / "a.pdf", title="")
    found = grids.find_grids(page(tmp_path / "a.pdf")[1], [])
    assert len(found) == 1 and found[0]["table"]["rows"][0] == ROWS[0]


@pytest.fixture
def library(tmp_path):
    src, out = tmp_path / "in", tmp_path / "out"
    src.mkdir()
    sheet(src / "bill 1.pdf")
    sheet(src / "bill 2.pdf", [[c.replace("98.37", "88.11") for c in r] for r in ROWS])
    build(src, out, use_ocr=False, jobs=1, log=lambda *_: None)
    raw = (out / "data" / "library.js").read_text(encoding="utf-8")
    papers = json.loads(raw[raw.index("=") + 1:-1])["papers"]
    return src, out, papers


def test_a_correction_survives_a_new_reading(library):
    src, out, papers = library
    m = next(m for m in papers if m["file"] == "bill 1.pdf")
    i = m["items"][0]
    name = fixes.key(i)
    b = i["box"]
    r = fixes.save(out, m["id"], name, {"box": [b[0], b[1], b[2], b[3] - 18], "rows": [["a", "b"], ["1", "2"]], "head": 1})
    assert r["item"]["mine"] and r["item"]["file"].startswith("cut/") and (out / "papers" / m["id"] / r["item"]["file"]).exists()
    same = fixes.alike(out, m["id"], name, papers)
    assert [s["title"] for s in same] == [next(p for p in papers if p["id"] != m["id"])["title"]]
    assert fixes.copy_to(out, m["id"], name, same) == 1
    other = fixes.of(out, same[0]["id"])[0]
    assert abs(other["box"][3] - (b[3] - 18)) < 1 and other["rows"][1][2] == "88.11"
    import shutil
    shutil.rmtree(out / "papers" / m["id"])
    build(src, out, use_ocr=False, jobs=1, log=lambda *_: None)
    raw = (out / "data" / "library.js").read_text(encoding="utf-8")
    again = next(p for p in json.loads(raw[raw.index("=") + 1:-1])["papers"] if p["id"] == m["id"])
    assert again["items"][0]["rows"] == [["a", "b"], ["1", "2"]]
    back = fixes.forget(out, m["id"], name)
    assert back["item"]["rows"][0] == ROWS[0]


def test_new_piece_and_taking_one_off(library):
    _, out, papers = library
    pid = papers[0]["id"]
    n = len(papers[0]["items"])
    r = fixes.save(out, pid, None, {"kind": "figure", "page": 1, "box": [60, 50, 300, 120]})
    assert r["index"] == n and r["item"]["size"][0] > 200
    fixes.save(out, pid, fixes.key(papers[0]["items"][0]), {"gone": True})
    now = fixes.of(out, pid)
    assert now[0]["kind"] == "gone" and len(now) == n + 1        # the places in the list do not move
    for bad in ({"box": [1, 2, 3, 4]}, {"box": "x"}, {"nonsense": 1}):
        with pytest.raises(ValueError):
            fixes.save(out, pid, r["key"], bad)
    assert fixes.cut(out, pid, "../../../etc/passwd") is None


def test_excel_keeps_numbers_and_merged_cells(library):
    from openpyxl import load_workbook
    _, out, papers = library
    f = sheets.workbook(out, papers[0]["id"], {"tables": [{"name": "Table 1", "rows": [["a", "b", ""], ["12.50", "7%", "=1+1"], ["1 234,5", "02", "x"]], "head": 1, "spans": [[0, 1, 1, 2]], "file": papers[0]["items"][0]["file"]}]})
    ws = load_workbook(out / "made" / f).active
    assert ws["A5"].value == 12.5 and ws["A5"].number_format == "0.00" and ws["B5"].value == .07 and ws["C5"].data_type == "s" and ws["C5"].value == "=1+1"
    assert ws["A6"].value == 1234.5 and ws["B6"].value == "02" and [str(r) for r in ws.merged_cells.ranges] == ["B4:C4"] and len(ws._images) == 1


def test_the_same_picture_at_another_size():
    a = Image.new("RGB", (600, 400), "white")
    d = ImageDraw.Draw(a)
    d.ellipse((60, 60, 260, 300), fill="#cc3322")
    d.rectangle((330, 120, 560, 340), fill="#2255aa")
    b = Image.new("RGB", (800, 560), "white")
    b.paste(a.resize((450, 300)), (170, 90))
    c = a.transpose(Image.FLIP_LEFT_RIGHT)
    assert looks.far(looks.look(a), looks.look(b)) < 20 and looks.far(looks.look(a), looks.look(c)) > 34


def test_letters_check_a_formula():
    assert formulas._letters(r"\hat{F}_{i}^{(T)}=\gamma \mathrm{sim}") == "FiT=γsim"
    assert formulas.agree("FiT=γsim", "FiT=γsim") == 1 and formulas.agree("FiT=γsim", "abc") == 0
    assert formulas.tidy(r"s i m _ { i n t r a } = \alpha x") == r"sim_{intra}=\alpha x"


def test_scanned_table_is_read_cell_by_cell(tmp_path):
    from papershelf import ocr
    if "eng" not in ocr.languages():
        pytest.skip("Tesseract is not installed")
    sheet(tmp_path / "a.pdf", [["Month", "Paid", "Left"], ["January", "120.50", "80"], ["February", "75.25", "64"], ["March", "310.00", "12"], ["April", "42.75", "7"]], [("FONTSIZE", (0, 0), (-1, -1), 13), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)])
    im = pdfium.PdfDocument(str(tmp_path / "a.pdf"))[0].render(scale=3).to_pil().convert("L").rotate(.8, fillcolor=255)
    im.save(tmp_path / "s.png")
    ocr.images_to_pdf([tmp_path / "s.png"], tmp_path / "s.pdf")
    got = grids.scan_grids(pdfium.PdfDocument(str(tmp_path / "s.pdf")), 0, "eng")
    assert len(got) == 1
    rows = got[0]["table"]["rows"]
    assert rows[1:] == [["January", "120.50", "80"], ["February", "75.25", "64"], ["March", "310.00", "12"], ["April", "42.75", "7"]]
