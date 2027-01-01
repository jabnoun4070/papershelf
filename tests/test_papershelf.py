import http.client
import json
import re
import shutil
import threading
import time
import zipfile
from pathlib import Path

import numpy as np
import pikepdf
import pypdfium2 as pdfium
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from papershelf import ocr, refs, topics
from papershelf.binder import read_note
from papershelf.layout import read_page
from papershelf.library import bind, build, export, paper_file
from papershelf.search import Index
from papershelf.store import Store
from papershelf.server import make_server
from papershelf.structure import build_blocks
from papershelf.watch import Watcher, wait_idle

needs_ocr = pytest.mark.skipif(not {"eng", "osd"} <= ocr.languages(), reason="Tesseract is not installed")
W, H = A4
FILL = "The river stations record the water level every hour and send the values to a central archive. "


def paragraph(c, x, y, width, text, font="Times-Roman", size=10, lead=12):
    c.setFont(font, size)
    line = ""
    for w in text.split():
        if c.stringWidth(f"{line} {w}", font, size) > width:
            c.drawString(x, y, line)
            y -= lead
            line = w
        else:
            line = f"{line} {w}".strip()
    c.drawString(x, y, line)
    return y - lead


def make_paper(path, title="Hourly water levels in small rivers", columns=2):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Times-Bold", 17)
    c.drawCentredString(W / 2, H - 70, title)
    c.setFont("Times-Roman", 11)
    c.drawCentredString(W / 2, H - 95, "Amira Ben Salah, Louis Marchand and Petra Novak")
    c.drawCentredString(W / 2, H - 110, "Institute of Hydrology")
    cw = (W - 100 - 24) / 2 if columns == 2 else W - 100
    c.setFont("Times-Bold", 12)
    c.drawString(50, H - 140, "Abstract")
    y = paragraph(c, 50, H - 156, cw, "We describe a sensor network that measures floods in small rivers. " + FILL * 3)
    c.setFont("Times-Bold", 12)
    c.drawString(50, y - 8, "1 Introduction")
    y = paragraph(c, 50, y - 24, cw, FILL * 7)
    c.setFont("Times-Bold", 12)
    c.drawString(50, y - 8, "2 Turbidity calibration")
    paragraph(c, 50, y - 24, cw, "The turbidity probe is calibrated with formazine solutions before each season. " + FILL * 2)
    x = 50 + cw + 24 if columns == 2 else 50
    if columns == 1:
        c.showPage()
    top = H - 140 if columns == 2 else H - 60
    c.setFillColorRGB(.2, .5, .8)
    for i, v in enumerate((60, 90, 40, 75)):
        c.rect(x + 20 + i * 45, top - 110, 30, v, fill=1)
    c.setFillColorRGB(0, 0, 0)
    y = paragraph(c, x, top - 130, cw, "Figure 1: Water level at the four stations during the spring flood.", size=9)
    y = paragraph(c, x, y - 14, cw, FILL * 4)
    y = paragraph(c, x, y - 12, cw, "Table 1: Latency of each radio link.", size=9)
    left = x
    for r, row in enumerate((("Link", "Latency", "Loss"), ("Short", "12.5", "0.1"), ("Medium", "48.0", "0.7"), ("Long", "131.2", "2.4"))):
        for k, t in enumerate(row):
            c.drawString(left + k * 80, y - 14 - r * 13, t)
    for yy in (y - 3, y - 18, y - 58):
        c.line(left, yy, left + 200, yy)
    paragraph(c, x, y - 84, cw, FILL * 4)
    c.save()


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    root = tmp_path_factory.mktemp("w")
    src = root / "pdfs"
    (src / "floods").mkdir(parents=True)
    make_paper(src / "a.pdf")
    make_paper(src / "floods" / "b.pdf", "Radio links for remote gauges", columns=1)
    shutil.copy(src / "a.pdf", src / "floods" / "copy of a.pdf")
    (src / "broken.pdf").write_bytes(b"%PDF-1.4 this is not a real file")
    data = build(src, root / "library", use_ocr=False, jobs=2, log=lambda *_: None)
    return root, src, data


def paper(data, start):
    return next(p for p in data["papers"] if p["title"].startswith(start))


def test_details(lib):
    p = paper(lib[2], "Hourly")
    assert p["title"] == "Hourly water levels in small rivers"
    assert p["authors"] == ["Amira Ben Salah", "Louis Marchand", "Petra Novak"]
    assert p["abstract"].startswith("We describe a sensor network") and "Introduction" not in p["abstract"]
    assert [s["t"] for s in p["sections"]] == ["Abstract", "1 Introduction", "2 Turbidity calibration"]


@pytest.mark.parametrize("title", ["Hourly", "Radio"])
def test_figure_and_table(lib, title):
    p = paper(lib[2], title)
    fig, tab = [next(i for i in p["items"] if i["kind"] == k) for k in ("figure", "table")]
    assert fig["caption"].startswith("Figure 1: Water level")
    x0, t, x1, b = fig["box"]
    assert 150 < x1 - x0 < 200 and 80 < b - t < 105        # the bars, without text around them
    assert tab["rows"] == [["Link", "Latency", "Loss"], ["Short", "12.5", "0.1"], ["Medium", "48.0", "0.7"], ["Long", "131.2", "2.4"]]


def test_passage_position_is_the_printed_position(lib):
    root, src, data = lib
    pid = paper(data, "Hourly")["id"]
    text = json.loads((root / "library/papers" / pid / "text.json").read_text())
    line = next(x for t in text for x in t["l"] if "formazine" in x[4])
    with pdfium.PdfDocument(str(src / "a.pdf")) as pdf:
        a = np.asarray(pdf[0].render(scale=2).to_pil().convert("L"))
    x0, t, x1, b = (int(v * 2) for v in line[:4])
    assert (a[t:b, x0:x1] < 128).any()
    assert not (a[t:b, x0 - 8:x0 - 2] < 128).any()


def test_french_paper(tmp_path):
    src = tmp_path / "p"
    src.mkdir()
    c = canvas.Canvas(str(src / "f.pdf"), pagesize=A4)
    c.setFont("Times-Bold", 17)
    c.drawCentredString(W / 2, H - 70, "Mesure du niveau des petites rivières")
    c.setFont("Times-Roman", 11)
    c.drawCentredString(W / 2, H - 95, "Amira Ben Salah et Louis Marchand")
    c.setFont("Times-Bold", 12)
    c.drawString(50, H - 140, "Résumé")
    text = "Les stations mesurent le niveau de l'eau chaque heure et envoient les valeurs vers une archive centrale. "
    y = paragraph(c, 50, H - 156, W - 100, text * 3)
    y = paragraph(c, 50, y - 6, W - 100, "Mots-clés : hydrologie, capteurs, crues", "Times-Bold")
    y = paragraph(c, 50, y - 20, W - 100, "Tableau 1 : Latence des liaisons radio.", size=9)
    for r, row in enumerate((("Liaison", "Latence"), ("Courte", "12,5"), ("Longue", "131,2"))):
        for k, t in enumerate(row):
            c.drawString(50 + k * 90, y - 14 - r * 13, t)
    for yy in (y - 3, y - 18, y - 45):
        c.line(50, yy, 230, yy)
    c.save()
    p = build(src, tmp_path / "l", use_ocr=False, jobs=1, log=lambda *_: None)["papers"][0]
    assert p["title"] == "Mesure du niveau des petites rivières"
    assert p["authors"] == ["Amira Ben Salah", "Louis Marchand"]
    assert p["keywords"] == ["hydrologie", "capteurs", "crues"]
    assert p["abstract"].startswith("Les stations") and "Mots" not in p["abstract"]
    assert p["items"][0]["rows"][2] == ["Longue", "131,2"]


@pytest.mark.parametrize("change", ["inherited", "cropped", "rotated"])
def test_positions_with_unusual_page_boxes(tmp_path, change):
    import pikepdf
    make_paper(tmp_path / "a.pdf")
    with pikepdf.open(tmp_path / "a.pdf") as p:
        page = p.pages[0]
        if change == "inherited":
            p.Root.Pages.MediaBox = page.obj.MediaBox
            del page.obj["/MediaBox"]
        elif change == "cropped":
            page.obj.CropBox = pikepdf.Array([30, 40, 580, 820])
        else:
            page.obj.Rotate = 90
        p.save(tmp_path / "b.pdf")
    with pdfium.PdfDocument(str(tmp_path / "b.pdf")) as pdf:
        a = np.asarray(pdf[0].render(scale=2).to_pil().convert("L"))
        page = read_page(pdf, 0)
    if change == "rotated":                     # sideways text is kept apart from the running text
        assert "formazine" in page.side_text
        return
    x = next(q for q in page.lines if "formazine" in q.text)
    x0, t, x1, b = (int(v * 2) for v in x.box)
    assert (a[t:b, x0:x1] < 128).mean() > 0.05
    assert not (a[t:b, x0 - 8:x0 - 2] < 128).any()


def test_copies_folders_and_broken_files(lib):
    data = lib[2]
    assert len(data["papers"]) == 3                      # a broken file keeps a place, with the reason
    assert "damaged" in paper(data, "broken")["note"]
    assert paper(data, "Hourly")["copies"] == ["floods/copy of a.pdf"]
    assert paper(data, "Radio")["folder"] == "floods"
    assert [p["file"] for p in data["problems"]] == ["broken.pdf"]


def test_second_build_only_reads_new_files(lib, tmp_path):
    src, out, log = tmp_path / "p", tmp_path / "l", []
    src.mkdir()
    make_paper(src / "a.pdf")
    build(src, out, use_ocr=False, jobs=1, log=log.append)
    make_paper(src / "b.pdf", "A second paper about rivers")
    log.clear()
    assert len(build(src, out, use_ocr=False, jobs=1, log=log.append)["papers"]) == 2
    assert "1 already in the library, 1 to read" in log[0]
    (src / "a.pdf").unlink()
    data = build(src, out, use_ocr=False, jobs=1, log=log.append)
    assert [bool(p.get("missing")) for p in data["papers"]] == [False, True]      # its file is gone, what was read stays
    from papershelf import missing
    missing.forget(out, "all")
    data = build(src, out, use_ocr=False, jobs=1, log=log.append)
    assert [p["title"] for p in data["papers"]] == ["A second paper about rivers"]
    assert len(list((out / "papers").iterdir())) == 1


def scan(path, out, turn=0):
    with pdfium.PdfDocument(str(path)) as pdf:
        im = pdf[0].render(scale=200 / 72).to_pil().convert("RGB").rotate(turn, expand=True)
    im.save(out, dpi=(200, 200), quality=92)


@needs_ocr
@pytest.mark.parametrize("turn", [0, 90, 180])
def test_scan_keeps_its_look_and_gets_text(tmp_path, turn):
    make_paper(tmp_path / "a.pdf")
    scan(tmp_path / "a.pdf", tmp_path / "scan.jpg", turn)
    ocr.images_to_pdf([tmp_path / "scan.jpg"], tmp_path / "scan.pdf")
    ocr.add_text_layer(tmp_path / "scan.pdf", tmp_path / "r.pdf", lang="eng")
    with pdfium.PdfDocument(str(tmp_path / "a.pdf")) as a, pdfium.PdfDocument(str(tmp_path / "r.pdf")) as r, \
            pdfium.PdfDocument(str(tmp_path / "scan.pdf")) as s:
        before, after = s[0].render(scale=1).to_pil(), r[0].render(scale=1).to_pil()
        before = before.rotate(-turn, expand=True)
        assert before.size == after.size
        diff = np.abs(np.asarray(before, int) - np.asarray(after, int))
        assert diff.max() == 0 if turn == 0 else diff.mean() < 4      # a turned page is resampled
        want = next(x for x in read_page(a, 0).lines if "formazine" in x.text)
        got = next(x for x in read_page(r, 0).lines if "formazine" in x.text)
        assert abs(want.x0 - got.x0) < 4 and abs(want.bottom - got.bottom) < 4


@needs_ocr
def test_page_already_rotated_in_the_file(tmp_path):
    import pikepdf
    make_paper(tmp_path / "a.pdf")
    scan(tmp_path / "a.pdf", tmp_path / "s.jpg", 90)
    ocr.images_to_pdf([tmp_path / "s.jpg"], tmp_path / "s.pdf")
    with pikepdf.open(tmp_path / "s.pdf", allow_overwriting_input=True) as p:
        p.pages[0].Rotate = 90
        p.save()
    assert ocr.add_text_layer(tmp_path / "s.pdf", tmp_path / "r.pdf", lang="eng")["turned"] == 0
    with pdfium.PdfDocument(str(tmp_path / "a.pdf")) as a, pdfium.PdfDocument(str(tmp_path / "r.pdf")) as r:
        want = next(x for x in read_page(a, 0).lines if "formazine" in x.text)
        got = next(x for x in read_page(r, 0).lines if "formazine" in x.text)
        assert abs(want.x0 - got.x0) < 4 and abs(want.bottom - got.bottom) < 4


def test_server(lib):
    root, _, data = lib
    pid = paper(data, "Hourly")["id"]
    srv = make_server(root / "library", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def ask(method, path, body=None, kind="application/json"):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1])
        c.request(method, path, body, {"Content-Type": kind} if body else {})
        r = c.getresponse()
        return r.status, r.read()
    assert ask("GET", "/")[0] == 200
    assert ask("GET", f"/papers/{pid}/pages/1.webp")[1][:4] == b"RIFF"
    assert ask("GET", f"/papers/{pid}/pages/99.webp")[0] == 404
    assert ask("GET", f"/pdf/{pid}")[1][:4] == b"%PDF"
    assert ask("GET", "/source.json")[0] == 404
    assert ask("GET", "/../pdfs/a.pdf")[0] == 404
    good = json.dumps({"id": pid, "change": {"tags": ["thesis"], "note": "</script><b>x"}})
    assert ask("POST", "/api/user", good, "text/plain")[0] == 404
    assert ask("POST", "/api/user", json.dumps({"id": "../x", "change": {}}))[0] == 400
    assert ask("POST", "/api/user", good)[0] == 200
    text = ask("GET", "/data/user.js")[1].decode()
    assert "thesis" in text and "</script>" not in text
    srv.shutdown()


def test_export(lib, tmp_path):
    root, _, data = lib
    export(root / "library", tmp_path / "docs", note="Made for a test.", log=lambda *_: None)
    pid = paper(data, "Radio")["id"]
    assert (tmp_path / "docs/papers" / pid / "pages/2.webp").exists()
    assert not list((tmp_path / "docs").rglob("*.pdf"))
    (tmp_path / "mine").mkdir()
    (tmp_path / "mine/keep.txt").write_text("x")
    with pytest.raises(SystemExit):
        export(root / "library", tmp_path / "mine", log=lambda *_: None)
    assert (tmp_path / "mine/keep.txt").exists()


def simple_pdf(path, blocks, pages=1, size=A4, outline=()):
    c = canvas.Canvas(str(path), pagesize=size)
    for n in range(pages):
        y = size[1] - 70
        for text, font, pt in (blocks if n == 0 else [(f"Page {n + 1}. " + FILL * 6, "Times-Roman", 11)]):
            y = paragraph(c, 50, y, size[0] - 100, text, font, pt, pt * 1.3) - 10
        for title, at in outline:
            if at == n:
                c.bookmarkPage(title)
                c.addOutlineEntry(title, title, 0)
        c.showPage()
    c.save()


@pytest.fixture(scope="module")
def mixed(tmp_path_factory):
    root = tmp_path_factory.mktemp("mixed")
    src = root / "p"
    src.mkdir()
    simple_pdf(src / "TP3_pointeurs.pdf", [
        ("Institut Supérieur d'Informatique", "Times-Roman", 11), ("Les pointeurs et l'allocation dynamique", "Times-Bold", 20),
        ("Travaux pratiques n° 3. Durée : 2 h", "Times-Roman", 11),
        ("Exercice 1. Écrire un programme en langage C++ qui déclare un tableau, puis une fonction qui parcourt le tableau avec un pointeur. "
         "Exercice 2. Compiler le programme et corriger la classe et chaque fonction du programme.", "Times-Roman", 11)])
    simple_pdf(src / "facture_eau_mars.pdf", [("Facture", "Times-Bold", 20), ("Numéro client 4471. Montant HT 40,00. TVA 7,60. Total TTC 47,60. Date d'échéance 12/04/2025.", "Times-Roman", 11)])
    simple_pdf(src / "rivers.pdf", [("The Book of Rivers", "Times-Bold", 26), ("by Petra Novak", "Times-Roman", 12), ("Copyright 2019", "Times-Roman", 10)], pages=95,
               outline=[("Sources", 1), ("Floods", 30), ("Deltas", 60)])
    simple_pdf(src / "slides.pdf", [("How floods begin", "Times-Bold", 30), ("Rain, soil and time", "Times-Roman", 18)], pages=4, size=(A4[1], A4[0]))
    data = build(src, root / "l", use_ocr=False, jobs=2, log=lambda *_: None)
    return root, {p["file"]: p for p in data["papers"]}


def test_kinds_and_titles(mixed):
    p = mixed[1]
    assert {k: v["kind"] for k, v in p.items()} == {"TP3_pointeurs.pdf": "Exercises and exams", "facture_eau_mars.pdf": "Administrative",
                                                    "rivers.pdf": "Book", "slides.pdf": "Slides"}
    assert p["TP3_pointeurs.pdf"]["title"] == "Les pointeurs et l'allocation dynamique"
    assert p["TP3_pointeurs.pdf"]["subject"] == "Computing"
    assert p["facture_eau_mars.pdf"]["title"] == "Facture eau mars" and p["facture_eau_mars.pdf"]["authors"] == []
    book = p["rivers.pdf"]
    assert (book["title"], book["authors"], book["year"]) == ("The Book of Rivers", ["Petra Novak"], 2019)
    assert [(s["t"], s["p"]) for s in book["sections"]] == [("Sources", 2), ("Floods", 31), ("Deltas", 61)]


def test_search_on_disk(lib):
    with Index(lib[0] / "library") as ix:
        assert ix.find("turbidity probes")[0]["kind"] in ("text", "paper")
        assert ix.find("latency")[0]["kind"] == "table"
        assert ix.find("PETRA nòvak")
        assert ix.find('"radio link"') and not ix.find('"link radio"')
        assert isinstance(ix.find('AND ( * " NEAR'), list)    # odd characters must not break it
        assert ix.find("") == []


def test_arabic_reading_order():
    from papershelf.layout import Line, Word
    x, words = 300, []
    for t in ("هذا", "كتاب", "عن", "Python", "3.12", "للطلاب"):
        words.append((t, x))
        x -= 45
    # Latin words keep their own direction inside the Arabic line.
    fix = {"Python": 120, "3.12": 165}
    line = Line([Word(t, fix.get(t, p), 0, fix.get(t, p) + 40, 10, 10, False) for t, p in words])
    assert line.text == "هذا كتاب عن Python 3.12 للطلاب"


def test_new_files_are_noticed_and_added(tmp_path):
    src, out = tmp_path / "p", tmp_path / "l"
    src.mkdir()
    build(src, out, use_ocr=False, log=lambda *_: None)
    w = Watcher(out, .2).start()
    srv = make_server(out, 0, watcher=w)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def send(name, data, kind="application/x-papershelf"):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1])
        c.request("POST", "/api/add", data, {"Content-Type": kind, "X-Name": name})
        r = c.getresponse()
        return r.status, r.read()
    make_paper(tmp_path / "x.pdf")
    pdf = (tmp_path / "x.pdf").read_bytes()
    assert send("a.pdf", b"")[0] == 400
    assert send("a.crdownload", pdf)[0] == 400
    assert send("a.pdf", pdf, "application/pdf")[0] == 404
    assert not list(src.iterdir())
    v = w.state["version"]
    assert send("..%2F..%2Frivers.pdf", pdf)[0] == 200
    assert (src / "rivers.pdf").read_bytes() == pdf
    assert wait_idle(w, v)
    assert len(json.loads((out / "source.json").read_text())["files"]) == 1
    v = w.state["version"]
    make_paper(src / "second.pdf", "Another paper about rivers")
    assert wait_idle(w, v)
    with Index(out) as ix:
        assert len({r["id"] for r in ix.find("rivers")}) == 2
    assert send("rivers.pdf", pdf)[0] == 200 and (src / "rivers (2).pdf").exists()     # never overwritten
    # A folder that disappears (unplugged disk) must not empty the library.
    for _ in range(100):                        # Windows does not rename a folder while a file in it is being read
        try:
            src.rename(tmp_path / "away")
            break
        except PermissionError:
            time.sleep(.2)
    assert not src.exists()
    v = w.state["version"]
    assert not wait_idle(w, v + 5, 1.5)
    assert len(json.loads((out / "source.json").read_text())["files"]) >= 2
    w.stop.set()
    srv.shutdown()


def test_shelves_are_complete(lib, tmp_path):
    """Every file the shelves load is in the library and in an exported copy, so they work offline."""
    lib = lib[0] / "library"
    export(lib, tmp_path / "site", log=lambda *_: None)
    for root in (lib, tmp_path / "site"):
        page = (root / "index.html").read_text(encoding="utf-8")
        names = [n.removeprefix("./") for n in re.findall(r'(?:src|href)="([^":#]+)"', page) + re.findall(r'"(\./vendor/[^"]+)"', page)]
        assert "shelves.js" in names and "list.html" in names and len([n for n in names if n.startswith("vendor/")]) == 1 and (root / "motion.js").exists()
        assert not [n for n in names if n != "data/user.js" and not (root / n).exists()]
        assert "https://" not in (root / "shelves.css").read_text(encoding="utf-8")


def test_older_library_gets_the_shelves(lib):
    lib = lib[0] / "library"
    (lib / "shelves.js").unlink()
    make_server(lib, 0).server_close()
    assert (lib / "shelves.js").exists()


def test_move_to_another_subject(lib):
    lib = lib[0] / "library"
    server = make_server(lib, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    pid = next(iter(json.loads((lib / "source.json").read_text(encoding="utf-8"))["files"]))
    c = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
    try:
        for value in ("Rivers", None):
            c.request("POST", "/api/user", json.dumps({"id": pid, "change": {"subject": value}}), {"Content-Type": "application/json"})
            r = c.getresponse()
            r.read()
            assert r.status == 200
            saved = json.loads((lib / "user.json").read_text(encoding="utf-8")).get(pid, {})
            assert saved.get("subject") == value
    finally:
        server.shutdown()
        server.server_close()


# ------------------------------------------------------------- references, topics, LaTeX

@pytest.mark.parametrize("text, title, year, more", [
    ("Smith, J. K., & Lee, P. (2019). River levels at night. Journal of Water, 3(2), 1–9. https://doi.org/10.1000/abc.12", "River levels at night", 2019, {"doi": "10.1000/abc.12"}),
    ("Jacob Smith, Ann Lee, and Mary Jones. River levels at night. In Water Conference, 2019.", "River levels at night", 2019, {}),
    ("J. Smith, A. Lee, and M. Jones, “River levels at night,” in Proc. WC, 2019, pp. 1–9.", "River levels at night", 2019, {}),
    ("J. Smith and A. Lee, River levels at night, J. Water 12 (2019), 1–9. arXiv:1901.01234", "River levels at night", 2019, {"arxiv": "1901.01234"}),
    ("Smith, J., Lee, A.: River levels at night. In: Water Conference. pp. 1–9 (2019)", "River levels at night", 2019, {}),
])
def test_one_reference_in_five_styles(text, title, year, more):
    r = refs.parse(text)
    assert r["t"] == title and r["year"] == year and r["a"] == "Smith"
    assert {k: r.get(k) for k in more} == more


def test_shared_references():
    papers = [{"id": i, "title": t, "authors": ["A Smith"], "kind": "Research paper", "year": 2020, "doi": "", "arxiv": ""} for i, t in (("a", "A long title about river levels"), ("b", "Another paper on radio links"))]
    def r(x):
        return {"n": "1", "x": x, "p": 9, "y": 0, **refs.parse(x)}
    out = refs.compare(papers, {"b": [r("Smith, A. (2020). A long title about river levels. Water."), r("Doe, J. (2001). Common work on water gauges. Water.")], "a": [r("John Doe. Common work on water gauges. In Water, 2001.")]})
    inside = [w for w in out["works"] if w.get("in")]
    assert [(w["in"], w["by"]) for w in inside] == [("a", ["b"])]
    assert [w["by"] for w in out["works"] if not w.get("in")] == [["a", "b"]]


def test_topic_pack(tmp_path):
    pack = topics.parse_pack("# Eau\n## Sujet\nRivières: rivière, river\nBases: SQL, base de données\n")
    docs = [{"id": "1", "title": "Les rivieres du nord", "abstract": "", "pages": [1], "kind": "Course"}, {"id": "2", "title": "Driver updates", "abstract": "a squall", "pages": [1], "kind": "Course"},
            {"id": "3", "title": "TP 1", "abstract": "", "pages": [1], "kind": "Course"}]
    found = topics.label(docs, lambda i: "SQL et SQL puis SQL" if i == "3" else "", [{**pack, "on": True}])
    assert found["of"] == {"1": {"Sujet": ["Rivières"]}, "3": {"Sujet": ["Bases"]}}
    with pytest.raises(ValueError, match="Line 2"):
        topics.parse_pack("# Name\nLabel without a group: word\n")
    with pytest.raises(ValueError):
        topics.save_pack(tmp_path, "../bad", "# A\n## B\nC: dd\n")


def make_course(path):
    """A French exercise sheet with accents, a list, code and a table."""
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Times-Bold", 18)
    c.drawString(72, 770, "TP 3 : Requêtes et pointeurs")
    c.setFont("Times-Bold", 14)
    c.drawString(72, 730, "1 Objectifs")
    y = paragraph(c, 72, 708, 450, "À la fin de ce TP, l'étudiant est capable d'écrire des requêtes simples et de vérifier les résultats obtenus avec 100 % de réussite. " * 2)
    c.setFont("Times-Roman", 10)
    for k, t in enumerate(("Créer une base de données.", "Écrire une requête simple.", "Vérifier le résultat obtenu.")):
        c.drawString(84, y - 6 - 13 * k, f"{k + 1}. {t}")
    c.setFont("Times-Bold", 14)
    c.drawString(72, y - 76, "2 Exercice")
    c.setFont("Courier", 9)
    for k, t in enumerate(("int main() {", "    int t[3] = {1, 2, 3};", "    return t[0] & 1; // été", "}")):
        c.drawString(72, y - 100 - 11 * k, t)
    c.save()


def test_latex_export(tmp_path, lib):
    from papershelf import latex
    from papershelf.library import process
    make_course(tmp_path / "tp.pdf")
    assert process((str(tmp_path / "tp.pdf"), str(tmp_path / "d"), "0" * 12, "eng", False))["ok"]
    meta = json.loads((tmp_path / "d/meta.json").read_text(encoding="utf-8"))["meta"] | {"file": "tp.pdf"}
    info = latex.export_latex(tmp_path / "tp.pdf", meta, [], tmp_path / "tp.zip")
    with zipfile.ZipFile(tmp_path / "tp.zip") as z:
        tex = "\n".join(z.read(n).decode() for n in z.namelist() if n.endswith(".tex"))
    assert "\\section{Objectifs}" in tex and "\\section{Exercice}" in tex
    assert tex.count("\\item[") == 3 and "100 \\%" in tex and "vérifier" in tex
    code = tex[tex.index("\\begin{lstlisting}"):tex.index("\\end{lstlisting}")].split("\n")
    assert code[1:] == ["int main() {", "    int t[3] = {1, 2, 3};", "    return t[0] & 1; // été", "}", ""]
    assert info["words"] > .97
    if latex.engine():
        assert info["compiled"] and not info["error"]

    root, src, data = lib                       # a paper, with its figure and table
    m = paper(data, "Hourly")
    info = latex.export_latex(src / "a.pdf", m, json.loads((root / "library/papers" / m["id"] / "refs.json").read_text(encoding="utf-8")), tmp_path / "a.zip")
    assert info["figures"] == 1 and info["tables"] == 1
    assert info["words"] > .95, info["missing"]
    with zipfile.ZipFile(tmp_path / "a.zip") as z:      # the introduction begins with a sentence of the abstract, and stays all the same
        assert any("introduction" in n for n in z.namelist())
    with zipfile.ZipFile(tmp_path / "a.zip") as z:
        names = [n.split("/", 1)[1] for n in z.namelist()]
    assert {"main.tex", "report.txt", "figures/figure-1.pdf"} <= set(names)


def test_latex_special_characters():
    from papershelf.latex import esc
    assert esc(r"50% of A_1 & \input{x} $y$ #2 {z}") == r"50\% of A\_1 \& \textbackslash{}input\{x\} \$y\$ \#2 \{z\}"


def test_server_latex_and_topics(lib):
    lib = lib[0] / "library"
    server = make_server(lib, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def ask(method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=60)
        c.request(method, path, json.dumps(body) if body else None, {"Content-Type": "application/json"})
        r = c.getresponse()
        return r.status, r.read()
    pid = next(iter(json.loads((lib / "source.json").read_text(encoding="utf-8"))["files"]))
    try:
        assert json.loads(ask("GET", f"/api/latex/{pid}")[1]) == {"state": "none"}      # nothing is made in advance
        assert ask("POST", "/api/latex", {"id": "../../etc"})[0] == 404
        assert ask("POST", "/api/latex", {"id": pid})[0] == 200
        for _ in range(300):
            state = json.loads(ask("GET", f"/api/latex/{pid}")[1])
            if state["state"] != "busy":
                break
            time.sleep(.2)
        assert state["state"] == "ready", state
        assert ask("GET", f"/latex/{pid}")[1][:2] == b"PK"
        code, body = ask("POST", "/api/topics", {"text": "# Water\n## Place\nRivers: river, rivers\n"})
        assert code == 200 and "Place" in [g["name"] for g in json.loads(body)["topics"]["groups"]]
        assert ask("POST", "/api/topics", {"text": "nothing"})[0] == 400
        assert ask("POST", "/api/topics", {"file": "Water", "remove": True})[0] == 200
    finally:
        server.shutdown()
        server.server_close()


def test_hyphen_at_the_end_of_a_line(tmp_path):
    c = canvas.Canvas(str(tmp_path / "h.pdf"), pagesize=A4)
    c.setFont("Times-Roman", 10)
    for k, t in enumerate(("The water level was measured in this particu-", "lar river every hour and sent to the archive.")):
        c.drawString(72, 700 - 12 * k, t)
    c.save()
    with pdfium.PdfDocument(str(tmp_path / "h.pdf")) as d:
        pg = read_page(d, 0)
    build_blocks([pg])
    assert "this particular river" in pg.blocks[0].text


def test_start_opens_at_once_and_fills_up(tmp_path):
    from papershelf.library import start_library
    (tmp_path / "pdfs").mkdir()
    make_paper(tmp_path / "pdfs/a.pdf")
    start_library(tmp_path / "pdfs", tmp_path / "library")
    server = make_server(tmp_path / "library", 0)
    server.server_close()
    w = Watcher(tmp_path / "library", .2).start()
    try:
        assert wait_idle(w, 1)
        assert "Hourly water levels" in (tmp_path / "library/data/library.js").read_text(encoding="utf-8")
    finally:
        w.stop.set()


def test_version_is_the_same_everywhere():
    from pathlib import Path

    from papershelf import __version__
    root = Path(__file__).parent.parent
    assert f'version = "{__version__}"' in (root / "pyproject.toml").read_text(encoding="utf-8")
    assert (root / "Start Papershelf.bat").read_text(encoding="utf-8").count(__version__) >= 2


def make_sheet(path, title, people, solution=False):
    """A small exam: points at the right edge, code, and a solution that must never be given away."""
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Times-Bold", 16)
    c.drawCentredString(W / 2, H - 70, title)
    y = H - 110
    tasks = [("Exercise 1: Schema", "5", f"The town keeps one table for every {people} and one table for every loan. Explain the key of the table loan_{people} and draw the diagram with every link between the tables."),
             ("Exercise 2: Queries", "7,5", f"Write the query that lists every {people} without a loan in loan_{people}, sorted by name, and explain why a simple join is not enough here."),
             ("Exercise 3: Locks", "7.5", "Two clerks change the same row at the same second. Describe step by step what each of them sees on the screen.")]
    for head, pts, text in tasks:
        c.setFont("Times-Bold", 12)
        c.drawString(50, y, head)
        c.drawRightString(W - 50, y, f"({pts} points)")
        y = paragraph(c, 50, y - 18, W - 100, text, size=11, lead=14) - 12
        if solution:
            c.setFont("Times-Bold", 12)
            c.drawString(50, y, "Solution")
            y = paragraph(c, 50, y - 18, W - 100, "The hidden answer is tangerine and nobody should read it.", size=11, lead=14) - 14
    c.save()


@pytest.fixture()
def sheets(tmp_path):
    pdfs = tmp_path / "pdfs"
    pdfs.mkdir()
    make_sheet(pdfs / "a.pdf", "Databases Exam: The Library", "member", solution=True)
    make_sheet(pdfs / "b.pdf", "Databases Exam: The Bike Shop", "client")
    build(pdfs, tmp_path / "library", log=lambda *_: None)
    return pdfs, tmp_path / "library"


def script(path):
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index("=") + 1:].rstrip().rstrip(";"))


def words_of(path):
    with pdfium.PdfDocument(str(path)) as pdf:
        return " ".join(pdf[i].get_textpage().get_text_range() for i in range(len(pdf)))


def test_exercises_are_cut_and_compared(sheets):
    data = script(sheets[1] / "data/exercises.js")
    assert len(data["items"]) == 6
    first = [e for e in data["items"] if "member" in e["x"]]
    assert [(e["n"], e["t"], e["pts"]) for e in first] == [("1", "Schema", 5), ("2", "Queries", 7.5)]
    assert not any("tangerine" in e["x"] or "points" in e["x"] for e in data["items"])
    assert first[1]["needs"] == [[0, ["loan_member"]]]
    assert data["near"][first[0]["id"]][0][1] in ("same", "story")          # the same task with another story
    locks = [e for e in data["items"] if e["t"] == "Locks"]
    assert data["near"][locks[0]["id"]][0][:2] == [locks[1]["id"], "same"]


def test_binding_keeps_the_print_and_hides_the_rest(sheets):
    pdfs, lib = sheets
    before = (pdfs / "a.pdf").read_bytes()
    items = [e for e in script(lib / "data/exercises.js")["items"] if "member" in e["x"]]
    r = bind(lib, {"title": "New sheet", "lang": "en"}, [{"id": items[1]["id"], "t": "Queries", "pts": 12}, {"text": "Write the class `Cart`.\n1. add\n```\nCart c;\n```", "t": "Typed", "pts": 8}], lib / "new.pdf")
    text = words_of(lib / "new.pdf")
    assert r["pages"] == 1 and r["pictures"] == 0
    assert "without a loan" in text and "Total: 20" in text and "Cart c;" in text
    assert "tangerine" not in text and "Two clerks" not in text and "7,5" not in text
    raw = b"".join(o.read_bytes() for o in pikepdf.open(lib / "new.pdf").objects if isinstance(o, pikepdf.Stream))
    assert b"tangerine" not in raw                       # not even inside the file
    assert (pdfs / "a.pdf").read_bytes() == before
    note = read_note(lib / "new.pdf")
    assert note["items"][0]["from"][0]["n"] == "2" if isinstance(note["items"][0]["from"], list) else note["items"][0]["from"]["n"] == "2"
    with pytest.raises(ValueError):
        bind(lib, {}, [{"id": "../../etc:0"}], lib / "x.pdf")
    with pytest.raises(ValueError):
        bind(lib, {}, [{"id": items[0]["id"].split(":")[0] + ":99"}], lib / "x.pdf")


def test_bound_book_joins_the_library_and_is_remembered(sheets):
    pdfs, lib = sheets
    first = script(lib / "data/exercises.js")["items"][0]["id"]
    watcher = Watcher(lib, .2).start()
    server = make_server(lib, 0, watcher=watcher)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def ask(method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=60)
        c.request(method, path, json.dumps(body) if body else None, {"Content-Type": "application/json"})
        r = c.getresponse()
        return r.status, r.read()
    try:
        order = {"head": {"title": "Test: A/B?", "lang": "en"}, "items": [{"id": first, "t": "One", "pts": 4}]}
        assert ask("POST", "/api/bind", {**order, "preview": True})[0] == 200
        assert ask("GET", "/preview/1.webp")[1][:4] == b"RIFF"
        assert not (pdfs / "Bindery").exists()           # a preview adds nothing to the folder
        assert ask("GET", f"/papers/{first.replace(':', '/ex/')}.webp")[1][:4] == b"RIFF"
        assert json.loads(ask("GET", f"/api/exercise/{first}")[1])["text"]
        assert ask("GET", "/api/exercise/nothing:0")[0] == 404
        assert ask("POST", "/api/bind", {"head": 1, "items": []})[0] == 400
        assert json.loads(ask("POST", "/api/bind", order)[1])["file"] == "Bindery/Test A B.pdf"
        assert json.loads(ask("POST", "/api/bind", {**order, "items": [{"id": first, "t": "Two", "pts": 6}]})[1])["file"] == "Bindery/Test A B (2).pdf"
        for _ in range(150):
            data = script(lib / "data/exercises.js")
            if len(data["bound"]) == 2:
                break
            time.sleep(.2)
        assert len(data["bound"]) == 2 and len(data["used"][first]) == 2
        assert len(data["items"]) == 6                   # a copy is not counted as a new exercise
    finally:
        server.shutdown()
        server.server_close()
        watcher.stop.set()


# ---------- any kind of file ----------

SALES = "Month;Sales;Clients\nJanvier;12 450,50;120\nFévrier;11 800,00;115\nMars;9 650,25;98\nAvril;13 200,00;130\nMai;;150\nJuin;17 250,00;171\n"
FAKE_KEY = "hf_" + "aBcDeFgHiJkLmNoPqRsTuVwXyZaBcDeFgH"


@pytest.fixture(scope="module")
def mess(tmp_path_factory):
    root = tmp_path_factory.mktemp("mess")
    src = root / "stuff"
    (src / "Shop" / "New folder").mkdir(parents=True)
    w = lambda n, t: (src / n).write_bytes(t if isinstance(t, bytes) else t.encode())
    w("Shop/sales.csv", SALES)
    w("Shop/plot_sales.py", '"""Draws the sales of the shop."""\nimport csv\n\ndef load(path):\n    return list(csv.reader(open(path)))\n\ndef draw(rows):\n    print(rows)  # TODO colours\n\ndef main():\n    draw(load("sales.csv"))\n\nmain()\n')
    w("Shop/config.yml", "a: 1\n")
    w("Shop/Shop report v1.md", "# Yearly report\n\n" + "The shop opened in spring and sold lamps in every city. " * 3 + "\n\nThe total is 100 lamps.\n")
    w("Shop/Shop report final.md", "# Yearly report\n\n" + "The shop opened in spring and sold lamps in every city. " * 3 + "\n\nThe total is 140 lamps.\n\nChairs come next year.\n")
    w("answers.csv", "id,truth,model,other\n" + "".join(f"{i},{'ABC'[i % 3]},{'ABC'[i % 3 if i % 5 else 0]},A\n" for i in range(60)))
    w("wrongly_named.pdf", "Only text.\nWith two lines.\n")
    w("mystery.xyz", bytes(range(256)) * 4)
    w("empty.csv", "")
    w("secret.py", f'TOKEN = "{FAKE_KEY}"\n')
    w("page.html", "<html><head><title>Growing basil</title></head><body><nav>Menu here</nav><script>alert(1)</script><h1>Growing basil</h1><p>" + "Basil likes light and water. " * 12 + "</p></body></html>")
    w("lab.ipynb", json.dumps({"nbformat": 4, "metadata": {}, "cells": [{"cell_type": "markdown", "source": ["# Measuring rain\n", "A short test."]}, {"cell_type": "code", "source": ["import shutil\n", "shutil.make_archive('rain_results', 'zip')"], "outputs": [{"output_type": "stream", "text": ["done 42\n"]}]}]}))
    with zipfile.ZipFile(src / "rain_results.zip", "w") as z:
        z.writestr("rain/levels.csv", "day,level\n" + "".join(f"{i},{i * i}\n" for i in range(20)))
        z.writestr("../../escape.txt", "no")
    data = build(src, root / "library", log=lambda *_: None)
    return src, root / "library", {Path(m["file"]).name: m for m in data["papers"]}, data


def test_every_file_gets_a_place(mess):
    src, lib, m, data = mess
    assert not {p.name for p in src.rglob("*") if p.is_file()} - set(m) - {"config.yml"}
    assert [x["file"] for x in m["Shop report final.md"].get("parts", []) + m["plot_sales.py"]["parts"]] == ["Shop/config.yml"]
    assert m["wrongly_named.pdf"]["odd"] and m["mystery.xyz"]["kind"] == "Unknown" and m["page.html"]["title"] == "Growing basil"
    assert all(paper_file(lib, x["id"]) for x in m.values())
    assert not list(lib.parent.rglob("escape*"))


def test_table_is_analysed(mess):
    from papershelf import ledger
    t = ledger.Table("Sales", ledger.read_table(SALES))
    assert [c.kind for c in t.cols][1:] == ["number", "number"] and t.cols[1].ok()[0] == 12450.5
    said = " ".join(t.sentences(20))
    assert "highest at Juin (17,250)" in said and "lowest at Mars (9,650)" in said and "1 of 6 rows (17%)" in said
    said = " ".join(mess[2]["answers.csv"]["facts"])
    assert "best column is “model”: 86.7%" in said                     # 52 of 60, counted by hand
    assert any(i["kind"] == "figure" for i in mess[2]["sales.csv"]["items"])


def test_versions_links_and_projects(mess):
    _, lib, m, data = mess
    new, old = m["Shop report final.md"], m["Shop report v1.md"]
    assert old["edition_of"] == new["id"]
    d = new["editions"][0]["diff"]
    assert d["changed"] == [["The total is 100 lamps.", "The total is 140 lamps."]] and d["added"] == ["Chairs come next year."]
    ties = {(a, b): w for a, b, w in script(lib / "data/links.js")["ties"]}
    assert ties[m["plot_sales.py"]["id"], m["sales.csv"]["id"]] == "uses"
    assert ties[m["lab.ipynb"]["id"], m["rain_results.zip"]["id"]] == "uses"
    assert ties[m["levels.csv"]["id"], m["rain_results.zip"]["id"]] == "inside"
    assert m["sales.csv"]["project"] == "Shop" and m["lab.ipynb"]["project"] == m["levels.csv"]["project"] == "Measuring rain"
    assert data["report"]["files"] == 13 and m["plot_sales.py"]["todo"] == 1


def test_private_file_stays_private(mess, tmp_path):
    _, lib, m, _ = mess
    p = m["secret.py"]
    assert p["private"] and "TOKEN" not in json.dumps(p)
    with Index(lib) as ix:
        assert not [h for h in ix.find("token") if h["id"] == p["id"]]
    assert FAKE_KEY not in "".join(f.read_text(encoding="utf-8") for f in (lib / "data").glob("*.js"))
    export(lib, tmp_path / "docs", log=lambda *_: None)
    assert not (tmp_path / "docs/papers" / p["id"]).exists()
    assert p["id"] not in (tmp_path / "docs/data/library.js").read_text(encoding="utf-8")


def test_original_is_a_download(mess):
    _, lib, m, _ = mess
    server = make_server(lib, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def ask(path):
        c = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
        c.request("GET", path)
        r = c.getresponse()
        return r.status, r.getheader("Content-Disposition"), r.read()
    try:
        code, how, body = ask(f"/original/{m['page.html']['id']}")
        assert code == 200 and how.startswith("attachment") and b"alert(1)" in body
        assert ask(f"/original/{m['levels.csv']['id']}")[2].startswith(b"day,level")
        assert ask(f"/chests/{m['rain_results.zip']['id']}/rain/levels.csv")[0] == 404
        assert ask("/bench.js")[0] == 200
    finally:
        server.shutdown()
        server.server_close()


def test_word_without_an_office_program(tmp_path, monkeypatch):
    from papershelf import editions, office
    from papershelf.sniff import identify
    monkeypatch.setattr(office, "to_pdf", lambda *a, **k: "")
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    with zipfile.ZipFile(tmp_path / "a.docx", "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f'<w:document {ns}><w:body><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>First part</w:t></w:r></w:p><w:p><w:r><w:t>Some words.</w:t></w:r></w:p></w:body></w:document>')
    editions.make(tmp_path / "a.docx", identify(tmp_path / "a.docx"), tmp_path / "a.pdf")
    assert "First part" in words_of(tmp_path / "a.pdf") and "Some words" in words_of(tmp_path / "a.pdf")


def test_table_with_a_cell_taller_than_a_page(tmp_path):
    from papershelf.press import Sheet
    s = Sheet("Tall")
    s.table([["a", "b"], ["x\n" * 290, "last word"], ["c", "end"]], widths=[60, 60])
    s.save(tmp_path / "t.pdf")
    assert "last word" in words_of(tmp_path / "t.pdf") and "end" in words_of(tmp_path / "t.pdf")


def test_pictures_are_read_once_tesseract_is_installed(tmp_path, monkeypatch):
    import sys

    from PIL import Image
    src, lib = tmp_path / "s", tmp_path / "l"
    src.mkdir()
    Image.new("RGB", (400, 300), "white").save(src / "a.png")
    build(src, lib, log=lambda *_: None)
    f = next((lib / "papers").glob("*/meta.json"))
    d = json.loads(f.read_text(encoding="utf-8"))
    d["meta"]["unread"] = [0]                           # as written when Tesseract was missing
    f.write_text(json.dumps(d), encoding="utf-8")
    watch = sys.modules["papershelf.watch"]
    with Store(lib) as db:
        known = db.files()
    monkeypatch.setattr(watch, "languages", lambda: set())
    assert not Watcher(lib)._stale(known)
    monkeypatch.setattr(watch, "languages", lambda: {"eng"})
    assert Watcher(lib)._stale(known)
    d["version"] -= 1                                   # and after an update of the program
    d["meta"]["unread"] = []
    f.write_text(json.dumps(d), encoding="utf-8")
    assert Watcher(lib)._stale(known)


def test_start_file_does_not_find_the_unzipped_folder():
    bat = (Path(__file__).parents[1] / "Start Papershelf.bat").read_bytes()
    assert bat.count(b"\r\n") == bat.count(b"\n")
    for line in bat.decode("ascii").splitlines():
        if "import sys,papershelf" in line or "-m papershelf" in line:
            assert '"%RUN%" -I ' in line or '"%RUNW%" -I ' in line            # without -I, Python imports the folder beside it and nothing gets installed
