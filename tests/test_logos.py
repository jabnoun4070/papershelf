"""Logos: found, cleaned, named and kept. Every logo here is invented."""
import io
import json
import zipfile

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from papershelf import logos, ocr, press, together

F = lambda n, b=True: ImageFont.truetype(str(press.FONTS / ("DejaVuSans-Bold.ttf" if b else "DejaVuSans.ttf")), n)
NAMES = ["Norvila", "Tekora", "Bluefin", "Ostrava", "Quantis", "Marlowe", "Zephyra", "Kobalt"]
COL = ["#d1382c", "#1b6fd1", "#0a7d46", "#7a2fb0", "#e08a00", "#0f7f8c", "#b01d5a", "#34495e"]
eng = pytest.mark.skipif("eng" not in ocr.languages(), reason="Tesseract is not here")


def mark(d, k, x, y, s):
    c = COL[k % 8]
    if k % 4 == 0:
        d.ellipse((x, y, x + s, y + s), fill=c)
        d.rectangle((x + s * .42, y + s * .2, x + s * .58, y + s * .8), fill="white")
    elif k % 4 == 1:
        d.polygon([(x + s / 2, y), (x + s, y + s), (x, y + s)], fill=c)
    elif k % 4 == 2:
        d.rounded_rectangle((x, y, x + s, y + s), s // 5, fill=c)
        d.ellipse((x + s * .3, y + s * .3, x + s * .7, y + s * .7), fill="#ffd84d")
    else:
        d.rectangle((x, y, x + s * .45, y + s), fill=c)
        d.rectangle((x + s * .55, y + s * .3, x + s, y + s), fill="#222")


def wall(captions=True, ground="#efe6d6", head="Our partners"):
    im = Image.new("RGB", (1000, 640), ground)
    d = ImageDraw.Draw(im)
    d.text((280, 30), head, fill="#222", font=F(40))
    for k in range(8):
        x, y = 40 + (k % 4) * 240, 130 + (k // 4) * 240
        d.rounded_rectangle((x, y, x + 200, y + 200), 12, fill="white", outline="#cfc6b6")
        mark(d, k, x + 55, y + 22, 90)
        if captions:
            d.text((x + 100 - d.textlength(NAMES[k], font=F(24, False)) / 2, y + 140), NAMES[k], fill="#111", font=F(24, False))
    return im


def letter():
    im = Image.new("RGB", (1190, 1680), "white")
    d = ImageDraw.Draw(im)
    mark(d, 2, 80, 60, 130)
    mark(d, 0, 540, 60, 120)
    for k in range(26):
        d.text((90, 420 + 40 * k), "The meeting of the council takes place on Monday in the large room of the house.", fill="#111", font=F(20, False))
    return im


@eng
def test_a_wall_of_logos_with_captions():
    s = logos.spots(wall())
    assert [o["name"] for o in s] == NAMES and all(o["how"] == "panel" and o["under"] for o in s)
    for k, o in enumerate(s):                   # the caption is cut off
        x, y, w, h = o["box"]
        assert abs(x - (95 + (k % 4) * 240)) < 5 and abs(y - (152 + (k // 4) * 240)) < 5 and abs(w - 90) < 6 and abs(h - 90) < 6


def test_without_panels_and_a_letter():
    im = Image.new("RGB", (1000, 700), "#f3f6fb")
    d = ImageDraw.Draw(im)
    for k in range(8):
        mark(d, [0, 2][k % 2], 60 + (k % 4) * 240, 90 + (k // 4) * 260, 150)
    assert len(logos.spots(im)) == 8
    got = logos.spots(letter(), page=True)
    assert len(got) == 2 and all(o["how"] == "head" for o in got)


def test_what_is_no_logo():
    t = Image.new("RGB", (900, 600), "white")   # a table
    d = ImageDraw.Draw(t)
    for r in range(6):
        for c in range(4):
            d.rectangle((30 + c * 200, 30 + r * 80, 230 + c * 200, 110 + r * 80), outline="black", width=2)
            d.text((60 + c * 200, 55 + r * 80), f"Value {r}{c}", fill="black", font=F(22, False))
    c = Image.new("RGB", (900, 600), "white")   # a curve
    d = ImageDraw.Draw(c)
    d.line((80, 520, 860, 520), fill="black", width=3)
    d.line((80, 40, 80, 520), fill="black", width=3)
    d.line([(80 + i, 300 - 180 * np.sin(i / 90)) for i in range(760)], fill="#1b6fd1", width=4)
    n = Image.fromarray(np.random.default_rng(1).integers(0, 255, (500, 700, 3), np.uint8))
    b = Image.new("RGB", (900, 500), "white")   # boxes of a diagram
    d = ImageDraw.Draw(b)
    for k in range(6):
        d.rounded_rectangle((40 + (k % 3) * 290, 60 + (k // 3) * 210, 240 + (k % 3) * 290, 180 + (k // 3) * 210), 14, outline="#5b2fb0", width=4)
        d.text((70 + (k % 3) * 290, 100 + (k // 3) * 210), "Step two", fill="#5b2fb0", font=F(24, False))
    for im in (t, c, n, b, Image.new("RGB", (400, 300), "white")):
        assert logos.spots(im) == [] and logos.spots(im, page=True) == []


def test_cleaned():
    im = Image.new("RGB", (120, 110), "#efe6d6")
    d = ImageDraw.Draw(im)
    mark(d, 0, 20, 12, 80)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=70)
    c = logos.clean(Image.open(b))
    a = np.asarray(c)
    assert c.mode == "RGBA" and min(c.size) > 250                       # larger
    assert a[2, 2, 3] == 0 and a[-3, -3, 3] == 0                        # the ground is gone
    y, x = a.shape[0] // 2, a.shape[1] // 2
    assert a[y, x, 3] == 255 and a[y, x, :3].min() > 225                # the white bar inside stays
    assert abs(a[y, x // 3, :3].astype(int) - [0xd1, 0x38, 0x2c]).max() < 14
    rim = a[(a[:, :, 3] > 200)][:, :3].astype(int)                      # no pale border
    assert ((abs(rim - [0xef, 0xe6, 0xd6]).max(1) < 16).mean()) < .01


@pytest.fixture
def kept(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERSHELF_LOGOS", str(tmp_path / "Logos and brands"))
    src = tmp_path / "src"
    src.mkdir()
    wall().save(src / "friends.png")
    letter().save(src / "letter.pdf", resolution=144)
    with zipfile.ZipFile(src / "slides.pptx", "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        small = wall().resize((600, 384), Image.LANCZOS)
        b = io.BytesIO()
        small.save(b, "PNG")
        z.writestr("ppt/media/image1.png", b.getvalue())
    out = tmp_path / "out"
    out.mkdir()
    papers = [{"id": f"{i:012x}", "title": n, "kind": "Picture"} for i, n in enumerate(("friends.png", "letter.pdf", "slides.pptx"), 1)]
    monkeypatch.setattr(logos, "_files", lambda o, p: [(m, src / m["title"], str((src / m["title"]).stat().st_size)) for m in p])
    return out, papers, tmp_path / "Logos and brands"


@eng
def test_the_folder(kept):
    out, papers, folder = kept
    logos.look(out, papers)
    a = logos.about(out, papers)
    assert a["waiting"] == 0 and {f"{n}.png" for n in NAMES} <= {f.name for f in folder.glob("*.png")}
    by = {r["name"]: r for r in a["rows"]}
    assert {w["title"] for w in by["Tekora"]["from"]} == {"friends.png", "slides.pptx"}         # the same logo is kept once
    assert by["Tekora"]["px"][0] > 90 and by["Tekora"]["sure"] and 8 <= len(a["rows"]) <= 10
    k = by["Norvila"]["id"]
    logos.do(out, {"do": "name", "id": k, "name": 'Norvila: the "best"/one'})
    assert (folder / "Norvila the best one.png").is_file() and not (folder / "Norvila.png").exists()
    assert Image.open(folder / "Tekora.png").mode == "RGBA"
    logos.do(out, {"do": "plain", "id": by["Tekora"]["id"], "plain": True})
    assert Image.open(folder / "Tekora.png").mode == "RGB"
    # in a text of the writing desk
    p = together.picture(out, "logo:" + k)
    assert p["png"][:4] == b"\x89PNG" and max(p["w"], p["h"]) <= 131 and p["title"].startswith("Norvila")
    with pytest.raises(ValueError):
        together.picture(out, "logo:" + "0" * 12)


@eng
def test_no_logo_and_the_readers_own_files(kept, monkeypatch):
    out, papers, folder = kept
    gone = []
    monkeypatch.setattr("papershelf.moves.to_bin", lambda p: gone.append(p.name) or p.unlink())
    logos.look(out, papers)
    k = next(r["id"] for r in logos.about(out, papers)["rows"] if r["name"] == "Bluefin")
    logos.do(out, {"do": "no", "id": k})
    d = logos.load(out)
    d["seen"] = {}
    logos._keep(out, d)
    logos.look(out, papers)                     # looked at once more: it does not come back
    assert gone == ["Bluefin.png"] and "Bluefin" not in {r["name"] for r in logos.about(out, papers)["rows"]}
    (folder / "Kobalt.png").rename(folder / "Kobalt Steel.png")         # renamed in Windows
    own = Image.new("RGB", (200, 80), "white")
    mark(ImageDraw.Draw(own), 1, 60, 5, 70)
    own.save(folder / "My club.jpg")
    rows = {r["name"]: r for r in logos.about(out, papers)["rows"]}
    assert "Kobalt Steel" in rows and "Kobalt" not in rows and rows["My club"]["file"] == "My club.jpg"
    json.dumps(list(rows.values()))


def test_names():
    assert logos._plain("Apple $470.9B") == "Apple" and logos._plain("www.um.rnu.tn 73 462") == "" and logos._plain("Google Google") == "Google"
    assert logos.file_name('CON') == "CON_" and logos.file_name('a/b:c?') == "a b c"


def icon(k):
    """The drawings of a course: flat colours, thick black lines, no words."""
    im = Image.new("RGB", (420, 420), "white")
    d = ImageDraw.Draw(im)
    if k == 0:
        d.ellipse((200, 50, 370, 220), fill="#f4aa41", outline="black", width=14)
        d.ellipse((270, 95, 325, 150), fill="#e27022", outline="black", width=11)
        d.polygon([(225, 185), (252, 212), (120, 355), (65, 355), (65, 320)], fill="#f4aa41", outline="black", width=11)
    elif k == 1:
        d.regular_polygon((210, 210, 165), 12, fill="#9b9b9a", outline="black", width=14)
        d.ellipse((150, 150, 270, 270), fill="white", outline="black", width=12)
    elif k == 2:
        d.rectangle((60, 60, 360, 360), outline="black", width=15)
        for x, y, c in ((100, 220, "#b1cc33"), (180, 115, "#d22f27"), (265, 260, "#92d3f5")):
            d.rectangle((x, y, x + 55, 355), fill=c, outline="black", width=10)
    else:
        for x in (130, 285):
            d.ellipse((x - 48, 55, x + 48, 185), fill="#d0cfce", outline="black", width=14)
            d.pieslice((x - 78, 210, x + 78, 520), 180, 360, fill="#d0cfce", outline="black", width=14)
    return im


@eng
def test_icons_are_no_logos(tmp_path):
    for k in range(4):
        for z in (420, 128):
            im = icon(k).resize((z, z), Image.LANCZOS)
            assert logos.proof(im, logos.spots(im)) == [], (k, z)
    im = wall(head="Four steps of the course")               # signs with a word below, on a slide
    assert logos.proof(im, logos.spots(im)) == []
    im = wall()
    assert [n for _, n, sure in logos.proof(im, logos.spots(im)) if sure] == NAMES


@eng
def test_what_an_older_rule_kept(kept):
    out, papers, folder = kept
    logos.look(out, papers)
    logos.add(out, icon(0), "Dn", False, {"pid": papers[0]["id"], "page": 1, "title": "course"})
    logos.add(out, icon(1), "Mine", False, {"pid": papers[0]["id"], "page": 1, "title": "course"})
    d = logos.load(out)
    for i in d["items"].values():
        i.pop("rule")
        i["yours"] = i["name"] == "Mine"
    d.pop("rule")
    from papershelf.library import write_json
    write_json(out / "logos" / "logos.json", d)
    assert logos.about(out, papers)["waiting"] == 3, "the files are looked at again"
    logos.look(out, papers)
    a = logos.about(out, papers)
    names = {r["name"] for r in a["rows"]}
    assert a["doubt"] == 1 and "Dn" not in names and {"Mine", *NAMES} <= names
    assert (folder / "Dn.png").is_file(), "no file goes away by itself"


@eng
def test_a_question_for_each_logo_without_a_name(kept):
    """The words along its foot, the one institution in the head of the page, or the name of a like one: asked, never decided."""
    out = kept[0]
    from papershelf.library import write_json
    def one(n, words=""):
        im = Image.new("RGB", (190, 180), "white")
        q = ImageDraw.Draw(im)
        q.ellipse([50, 10, 140, 100], fill=(30, 90, 160)) if n else q.polygon([(95, 8), (150, 110), (40, 110)], fill=(200, 60, 30))
        q.rectangle([86, 40, 104, 120], fill=(240, 170, 20))
        if words:
            q.text((8, 150), words, font=F(11), fill=(30, 60, 120))
        return im
    a = logos.add(out, one(0, "NORVILA RESEARCH CENTER"), "", False, {"pid": "f" * 12, "page": 1, "title": "x"})
    b = logos.add(out, one(1), "", False, {"pid": "e" * 12, "page": 1, "title": "y"})
    (out / "papers" / ("e" * 12)).mkdir(parents=True)
    write_json(out / "papers" / ("e" * 12) / "text.json", [{"p": 1, "l": [[50, 40, 300, 52, "Institut Supérieur de Norvila"], [50, 54, 300, 66, "et de Kobalt"], [50, 90, 300, 102, "Année universitaire 2026"], [50, 700, 300, 712, "the end"]]}])
    assert logos.propose(out) == 2
    i = logos.load(out)["items"]
    assert i[a]["guess"] == "Norvila Research Center" and i[b]["guess"] == "Institut Supérieur de Norvila et de Kobalt"
    assert not i[a]["name"] and not i[a]["sure"]                            # a question is no name
    assert logos.propose(out) == 0
