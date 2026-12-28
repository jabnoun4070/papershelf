"""Figures that travel: to FlowCraft with their border, and back into texts and exercise sheets, linked to their drawing."""
import base64
import io
import json
import struct
import sys
import time
import zlib

import pypdfium2 as pdfium
import pytest
from PIL import Image
from reportlab.pdfgen import canvas

from papershelf import drafts, spells, together, write
from papershelf.library import build

ID = "11111111-2222-4333-8444-555555555555"


def png(colour, w=400, h=200, k=None, at=""):
    b = io.BytesIO()
    Image.new("RGB", (w, h), colour).save(b, "PNG")
    b = b.getvalue()
    c = lambda n, x: struct.pack(">I", len(x)) + n + x + struct.pack(">I", zlib.crc32(n + x))
    more = (c(b"pHYs", struct.pack(">IIB", k, k, 1)) if k else b"") + (c(b"tEXt", b"flowcraft\0" + at.encode()) if at else b"")
    return b[:33] + more + b[33:]


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("PAPERSHELF_MODELS", str(tmp_path / "local" / "Papershelf"))
    app, mine, f, out = tmp_path / "flowcraft", tmp_path / "Documents" / "FlowCraft", tmp_path / "files", tmp_path / "lib"
    for d in (app, mine, f):
        d.mkdir(parents=True)
    (app / "papershelf_plugin.py").write_text("NAME='x'", encoding="utf-8")
    (app / "start.py").write_text("import sys, json; open(sys.argv[0] + '.out', 'w', encoding='utf-8').write(json.dumps(sys.argv[1:]))", encoding="utf-8")

    def draw(colour="red", at="2026-01-01T10:00:00", title="Lamp plan", source=None, **k):
        m = {"id": ID, "tool": "pro", "title": title, "updated_at": at, **({"source": source} if source else {})}
        (mine / f"{title}.flowcraft").write_text(f'{{"flowcraft":1,"meta":{json.dumps(m)},\n"preview":{json.dumps(base64.b64encode(png(colour, **k)).decode() if colour else "")},\n"data":{{}}}}\n', encoding="utf-8")

    def card(**k):
        together._write(together._theirs(), {"program": "flowcraft", "version": "2.3.0", "together": 2, "does": ["figure", "code"], "start": [sys.executable, str(app / "start.py")], "projects": str(mine), "plugin": str(app / "papershelf_plugin.py"), **k})

    def told():
        for _ in range(80):
            p = app / "start.py.out"
            if p.is_file() and p.read_text(encoding="utf-8"):
                t = json.loads(p.read_text(encoding="utf-8"))
                p.unlink()
                return t
            time.sleep(.1)
    c = canvas.Canvas(str(f / "steps.pdf"), pagesize=(595, 842))
    c.setFont("Helvetica", 11)
    c.drawString(60, 780, "A paragraph above.")
    for i, t in enumerate(["Read", "Check", "Store"]):
        x = 80 + i * 150
        c.roundRect(x, 600, 100, 50, 8)
        c.drawCentredString(x + 50, 621, t)
        if i < 2:
            c.line(x + 100, 625, x + 150, 625)
    c.drawString(60, 570, "Figure 1: The three steps of the program.")
    c.save()
    (f / "sort.py").write_text("def sort(a):\n    return a\n", encoding="utf-8")
    build(f, out, log=lambda *_: None)
    t = (out / "data" / "library.js").read_text(encoding="utf-8")
    books = {p["file"]: p for p in json.loads(t[t.index("=") + 1:].rstrip().rstrip(";"))["papers"]}
    return out, f, mine, draw, card, told, books


def test_a_wide_figure_over_a_short_caption_is_whole(world):
    i = next(i for i in world[6]["steps.pdf"]["items"] if i["kind"] == "figure")
    assert i["box"][0] < 82 and i["box"][2] > 478


def test_a_figure_goes_to_flowcraft(world):
    out, f, mine, draw, card, told, books = world
    p = books["steps.pdf"]
    i = next(i for i in p["items"] if i["kind"] == "figure")
    with pytest.raises(ValueError, match="not found on this computer"):
        together.send(out, p["id"], 1, i["box"])
    card(does=None)
    with pytest.raises(ValueError, match="2.3"):
        together.send(out, p["id"], 1, i["box"])
    card()
    together.send(out, p["id"], i["page"], i["box"], "The  three\nsteps")
    a = told()
    assert a[0] == str((f / "steps.pdf").resolve()) and a[a.index("--page") + 1] == "1" and a[a.index("--title") + 1] == "The three steps"
    assert [float(x) for x in a[a.index("--box") + 1].split(",")] == pytest.approx(i["box"], abs=.1)
    assert json.loads(a[a.index("--source") + 1]) == {"file": p["id"], "title": p["title"], "page": 1}
    together.send(out, p["id"], 1, i["box"], turn=90)               # turned upright by the reader: as a picture
    assert told()[0].endswith(".webp")
    for page, box in ((9, i["box"]), (1, [5, 5, 6, 6]), (1, "x")):
        with pytest.raises(ValueError):
            together.send(out, p["id"], page, box)
    together.send_code(f / "sort.py")
    assert told()[0].endswith("sort.py")
    with pytest.raises(ValueError):
        together.send_code(f / "steps.pdf")


def test_choosing_a_drawing(world):
    out, _, mine, draw, card, _, _ = world
    assert together.drawings() == {"here": False, "rows": [], "all": 0}
    card()
    draw(source={"file": "a", "title": "A book", "page": 3})
    (mine / "On my shelves").mkdir()
    (mine / "On my shelves" / "copy.flowcraft").write_text("{}", encoding="utf-8")
    (mine / "broken.flowcraft").write_text("{", encoding="utf-8")
    (mine / "empty.flowcraft").write_bytes(b"\xff\xfe")
    r = together.drawings("lamp")
    assert r["all"] == 1 and r["rows"][0]["ref"] == "flowcraft:" + ID and r["rows"][0]["seen"] and r["rows"][0]["from"] == {"title": "A book", "page": 3}
    assert together.drawings("other")["rows"] == []


def test_the_newest_state_and_the_sharp_picture(world):
    out, _, mine, draw, card, _, _ = world
    card()
    draw("red")
    a = together.picture(out, "flowcraft:" + ID)
    assert (a["w"], a["h"]) == (150, 75)                            # twice as sharp as the screen, when the size is not told
    assert json.loads((out / "together" / "uses.json").read_text())["projects"] == [ID]
    s = mine / ".flowcraft-more" / "figures" / f"{ID}.png"
    s.parent.mkdir(parents=True)
    s.write_bytes(png("red", 1200, 600, round(3 * 96 / .0254), "2026-01-01T10:00:00"))
    b = together.picture(out, "flowcraft:" + ID)
    assert Image.open(io.BytesIO(b["png"])).width == 1200 and (b["w"], b["h"]) == pytest.approx((300, 150), abs=.5) and b["at"] != a["at"]
    draw("blue", at="2026-01-01T11:00:00")                          # changed: the sharp picture shows an older state
    c = together.picture(out, "flowcraft:" + ID)
    assert Image.open(io.BytesIO(c["png"])).convert("RGB").getpixel((5, 5)) == (0, 0, 255)
    next(mine.glob("*.flowcraft")).unlink()                         # deleted: the last picture stays
    d = together.picture(out, "flowcraft:" + ID)
    assert d["png"] == c["png"] and d["lost"]
    with pytest.raises(ValueError):
        together.picture(out, "flowcraft:" + ID.replace("1", "9"))
    with pytest.raises(ValueError):
        together.edit("flowcraft:" + ID)
    for bad in ("flowcraft:../../x", "book:zz/1/1,2,3,4", "https://example.org/a.png", ""):
        with pytest.raises(ValueError):
            together.picture(out, bad)


def test_figures_in_a_text(world):
    out, _, mine, draw, card, _, books = world
    card()
    draw("red", w=800, h=400, k=round(2 * 96 / .0254))
    p = books["steps.pdf"]
    i = next(i for i in p["items"] if i["kind"] == "figure")
    book = f"book:{p['id']}/1/" + ",".join(str(round(v, 1)) for v in i["box"])
    text = f"# A report\n\nWords before.\n\n![The lamp (after A book, p. 3)](flowcraft:{ID})\n\n![Figure 2. The steps]({book})\n\n![Not there](flowcraft:{ID.replace('1', '9')})\n\n![From the net](https://example.org/a.png)\n\nWords after.\n"
    d = drafts.load(out, drafts.save(out, {"text": text, "lang": "en"})["id"])
    r = drafts.show(d, out)
    assert r["page"].count("data:image/webp") == 2 and "The lamp (after A book, p. 3)" in r["page"] and len(r["gone"]) == 1 and "example.org" not in r["page"]
    assert 'width="400" height="200"' in r["page"]                  # its true size, however sharp it is
    room = spells.Room(out)
    for to in ("pdf", "docx", "tex", "html", "md", "epub", "pptx", "txt"):
        assert drafts.make(room, d, to, own=True).stat().st_size > 100, to
    write._printed(drafts.doc(d, out=out), out / "made" / "plain.pdf")          # and by the writer that needs no browser
    for f in (out / "made").glob("*.pdf"):
        with pdfium.PdfDocument(str(f)) as pdf:
            wide = sorted(b[2] - b[0] for g in pdf for o in g.get_objects(max_depth=4) if o.type == 3 for b in [o.get_bounds() if hasattr(o, "get_bounds") else o.get_pos()])
            assert len(wide) == 2 and wide[0] == pytest.approx(300, abs=3), f.name


def test_figures_in_a_sheet(world):
    out, _, mine, draw, card, _, _ = world
    card()
    draw("red")
    f = together.as_figure(out, "flowcraft:" + ID)
    assert f["src"].startswith("data:image/png;base64,") and f["pt"] == 150 and f["title"] == "Lamp plan"
    assert together.picture(out, f["ref"])["at"] == f["at_"]
    draw("green", at="2026-01-02T10:00:00")
    assert together.picture(out, f["ref"])["at"] != f["at_"]
