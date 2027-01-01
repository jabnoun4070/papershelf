"""Files that are seldom met: each is read, or refused in words that help."""
import io
import json
import zipfile

import pytest
from PIL import Image

from papershelf import editions, parts
from papershelf.sniff import identify


def test_json_that_is_no_table_and_json_that_is_one(tmp_path):
    a = tmp_path / "a.json"
    a.write_text(json.dumps({"name": "lamp", "sizes": [1, 2], "in": {"use": True}}))
    assert "lamp" in str(parts.read(a).parts)
    a.write_text(json.dumps([{"name": "lamp", "price": 4}, {"name": "vase", "tags": ["blue"]}]))
    d = parts.read(a)
    assert any(p["k"] == "table" for p in d.parts) and "vase" in str(d.parts) and "blue" in str(d.parts)


def test_a_strict_word_file_is_read(tmp_path):
    f = tmp_path / "strict.docx"
    w = "http://purl.oclc.org/ooxml/wordprocessingml/main"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>The lamp is lit.</w:t></w:r></w:p></w:body></w:document>')
    assert "The lamp is lit." in str(parts.read(f).parts)


@pytest.mark.parametrize("name", ["a.pages", "a.numbers", "a.key"])
def test_an_apple_file_is_no_archive(tmp_path, name):
    f, b = tmp_path / name, io.BytesIO()
    Image.new("RGB", (120, 160), "white").save(b, "JPEG")
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("Index/Document.iwa", b"\0\1")
        z.writestr("preview.jpg", b.getvalue())
    k = identify(f)
    assert k.family == "apple" and not k.odd
    with pytest.raises(editions.Unreadable, match="Export"):
        parts.read(f)
    got = editions.READERS["apple"](f, k, tmp_path / "out.pdf", name)
    assert "Export" in got["note"] and (tmp_path / "out.pdf").read_bytes()[:5] == b"%PDF-"
