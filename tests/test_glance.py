"""A look at a file without opening it."""
import zipfile

import openpyxl
from PIL import Image
from reportlab.pdfgen import canvas

from papershelf import glance


def test_small_pictures_are_made_once(tmp_path):
    out, src = tmp_path / "lib", tmp_path / "files"
    out.mkdir()
    src.mkdir()
    Image.new("RGB", (2000, 1000), "red").save(src / "a.jpg")
    c = canvas.Canvas(str(src / "b.pdf"))
    c.drawString(100, 700, "A lamp")
    c.save()
    (src / "c.png").write_bytes(b"not a picture")
    a = glance.thumb(out, src / "a.jpg", 300)
    assert Image.open(a).size == (320, 160) and glance.thumb(out, src / "a.jpg", 320) == a
    assert max(Image.open(glance.thumb(out, src / "b.pdf", 1000)).size) in (1000, 1001)
    assert glance.thumb(out, src / "c.png", 320) is None and glance.thumb(out, src / "c.png", 320) is None
    (src / "d.exe").write_bytes(b"MZ")
    assert glance.thumb(out, src / "d.exe", 320) is None


def test_first_words(tmp_path):
    (tmp_path / "a.csv").write_text("name;lamps\nAda;3\nNoor;5\n", encoding="utf-8")
    assert glance.peek(tmp_path / "a.csv")["rows"][1] == ["Ada", "3"]
    (tmp_path / "b.py").write_bytes("# l’été\nprint(1)\n".encode("cp1252"))
    assert "l’été" in glance.peek(tmp_path / "b.py")["text"]
    b = openpyxl.Workbook()
    b.active.append(["tide", 4])
    b.save(tmp_path / "c.xlsx")
    assert glance.peek(tmp_path / "c.xlsx")["rows"] == [["tide", "4"]]
    with zipfile.ZipFile(tmp_path / "d.zip", "w") as z:
        z.writestr("in/x.txt", "x")
    assert glance.peek(tmp_path / "d.zip") == {"names": ["in/x.txt"], "n": 1}
    (tmp_path / "e.docx").write_bytes(b"broken")
    (tmp_path / "f.txt").write_bytes(b"\0\1\2")
    assert glance.peek(tmp_path / "e.docx") == {} == glance.peek(tmp_path / "f.txt") == glance.peek(tmp_path / "f.bin") if (tmp_path / "f.bin").write_bytes(b"1") else False
