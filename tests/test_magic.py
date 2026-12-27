"""The spells, the facts and the doors to the outside."""
import csv
import io
import json
import shutil
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pikepdf
import pypdfium2 as pdfium
import pytest
from PIL import Image

from papershelf import facts, keeper, mcp, press, spells, stage
from papershelf.facts import amount, look
from papershelf.library import build, read_json, write_json
from papershelf.server import make_server
from papershelf.spells import Room, tend
from papershelf.watch import Watcher


def pdf(path, title, lines):
    s = press.Sheet(title)
    for x in lines:
        s.p(x)
    s.save(path)


@pytest.fixture(scope="module")
def shop(tmp_path_factory):
    d = tmp_path_factory.mktemp("shop") / "files"
    d.mkdir()
    pdf(d / "Receipt lamp A.pdf", "Receipt", ["Receipt no: LAMP-2041X", "Paris, 12 March 2026", "Desk lamp, delivered to Lyon.", "Total paid: 1 250,00 €", "Write to help@lampshop.example or call Tel: +33 6 12 34 56 78."])
    pdf(d / "Receipt lamp B.pdf", "Receipt second copy", ["Receipt no: LAMP-2041X", "Paris, 12 March 2026", "Desk lamp, delivered to Lyon.", "Total paid: 1 150,00 €"])
    pdf(d / "Lamp guarantee.pdf", "Certificate of guarantee", ["This guarantee is valid until 30 June 2031.", "The buyer must keep the receipt. The lamp works with a brass switch and a warm bulb.", "See prices_2026.xlsx for the spare parts of the lamp."])
    (d / "Lamp notes.md").write_text("# Lamp notes\n\nThe brass lamp is a small desk lamp with a warm bulb. A lampshade is the part of a lamp that softens its light. The switch is a round button made of brass.\n\n1. Switch off the lamp.\n2. Wait 5 minutes for the bulb.\n3. Change the bulb slowly.\n", encoding="utf-8")
    (d / "sales.csv").write_text("shop,year,lamps\nParis,2025,40\nParis,2026,55\nLyon,2025,31\nLyon,2026,20\n")
    (d / "rent.csv").write_text("shop,year,rent\nParis,2025,900\nParis,2026,950\nLyon,2025,610\nLyon,2026,640\nTours,2026,500\n")
    (d / "staff.csv").write_text("shop,person\nParis,Ana\nParis,Ben\nLyon,Chloe\nLyon,Dan\n")
    (d / "broken accents.txt").write_text("Le résumé de l’été est arrivé à la bibliothèque.\nUne deuxième ligne très claire.\n".encode("utf-8").decode("cp1252", "replace").replace("\ufffd", ""), encoding="utf-8")
    (d / "keys.txt").write_text("password = 'correct-horse-77-battery'\n")
    out = d.parent / "lib"
    build(d, out, use_ocr=False, jobs=2, log=lambda *_: None)
    return d, out


def find(out, name):
    return next(m for m in Room(out).all if m["file"].endswith(name))["id"]


@pytest.mark.parametrize("text,cur,value", [("1 250,00", "EUR", 1250), ("1,250.00", "USD", 1250), ("125,500", "TND", 125.5), ("1.250,500", "TND", 1250.5), ("1.250", "EUR", 1250), ("45", "TND", 45)])
def test_amounts_in_every_style(text, cur, value):
    assert amount(text, cur) == value


def test_facts_come_with_their_page(shop):
    d, out = shop
    f = Room(out).facts(find(out, "Receipt lamp A.pdf"))
    assert [x[:3] for x in f["money"]] == [[1250.0, "EUR", "total"]] and f["money"][0][3] == 1
    assert f["dates"][0][0] == "2026-03-12"
    assert ["mail", "help@lampshop.example"] in [x[:2] for x in f["people"]] and any(x[0] == "phone" for x in f["people"])
    assert {k.split("|")[0] for k in f["places"]} == {"Paris", "Lyon"}
    g = Room(out).facts(find(out, "Lamp guarantee.pdf"))
    assert ["2031-06-30", "ends"] in [x[:2] for x in g["dates"]]


def test_birth_dates_are_left_alone():
    m = {"kind": "Administrative", "what": "PDF"}
    f = look(m, [{"p": 1, "s": "", "l": [[0, 0, 9, 9, "Mme Durand, née le 4 mai 1990, est invitée le 3 juin 2026."]]}])
    assert [x[0] for x in f["dates"]] == ["2026-06-03"]


def test_missing_files_become_ghosts(shop):
    raw = (shop[1] / "data" / "facts.js").read_text(encoding="utf-8")
    assert [g["name"] for g in json.loads(raw[raw.index("=") + 1:-1])["ghosts"]] == ["prices_2026.xlsx"]


def test_same_reference_two_amounts(shop):
    r = spells.expenses(Room(shop[1]))
    assert len(r["clash"]) == 1 and {r["clash"][0][2], r["clash"][0][4]} == {1250.0, 1150.0}
    t = spells.total(Room(shop[1]), {"text": "total lamp 2026"})
    assert t["sums"] in ({"EUR": 1250.0}, {"EUR": 1150.0}) and sum(bool(x["twin"]) for x in t["rows"]) == 1


def test_bills_in_three_languages_answer_one_question(tmp_path):
    d, out = tmp_path / "bills", tmp_path / "lib"
    d.mkdir()
    (d / "facture mars.txt").write_text("Facture STEG\nConsommation d'électricité du trimestre : 380 kWh. Montant à payer : 121,500 dinars avant le 18 avril.", encoding="utf-8")
    (d / "فاتورة الكهرباء.txt").write_text("فاتورة استهلاك الكهرباء\nالكمية المستهلكة خلال الثلاثية 395 كيلوواط ساعة. المبلغ المطلوب 128 دينارا.", encoding="utf-8")
    (d / "facture lampe.txt").write_text("Facture de la boutique\nLe 12 mars 2025. Une lampe de bureau. Total à payer : 80,000 dinars.", encoding="utf-8")
    build(d, out, use_ocr=False, jobs=1, log=lambda *_: None)
    room, year = Room(out), facts.today()[:4]
    ask = lambda t: spells.total(room, {"text": t})["sums"]
    assert ask("How much did I spend on electricity?") == {"TND": 249.5} == ask(f"electricity {year}")
    assert ask("How much did I pay this year?") == {"TND": 249.5} and ask("How much did I pay in 2025?") == {"TND": 80.0}
    assert ask("How much are my invoices?") == {"TND": 329.5}


def test_fusion_joins_only_when_it_is_safe(shop):
    d, out = shop
    r = spells.fuse(Room(out), {"ids": [find(out, "sales.csv"), find(out, "rent.csv")]})
    rows = list(csv.reader(io.StringIO((d / r["shelf"]).read_text(encoding="utf-8-sig"))))
    assert rows[0] == ["shop", "year", "lamps", "rent"] and ["Paris", "2026", "55", "950"] in rows and ["Tours", "2026", "", "500"] in rows and len(rows) == 6
    again = spells.fuse(Room(out), {"ids": [find(out, "sales.csv"), find(out, "rent.csv")]})
    assert again["old"] and again["shelf"] == r["shelf"]
    with pytest.raises(ValueError, match="several rows"):
        spells.fuse(Room(out), {"ids": [find(out, "sales.csv"), find(out, "staff.csv")]})


def test_wishing_book_grows(shop, tmp_path):
    d, out = tmp_path / "files", tmp_path / "lib"
    shutil.copytree(shop[0], d)
    build(d, out, use_ocr=False, jobs=2, log=lambda *_: None)
    r = spells.wish(Room(out), {"text": "everything about brass"})
    book = d / r["shelf"]
    first = book.read_bytes()
    build(d, out, use_ocr=False, jobs=2, log=lambda *_: None)
    m = next(m for m in Room(out).all if m["file"] == r["shelf"])
    assert m["kind"] == "Magic book" and m["wish"] == "everything about brass"
    assert tend(out) == [] and book.read_bytes() == first          # nothing new, nothing rewritten
    (d / "Brass polish.md").write_text("# Brass polish\n\nBrass needs polish twice a year. Brass turns green when it is wet.\n")
    build(d, out, use_ocr=False, jobs=2, log=lambda *_: None)
    news = tend(out)
    assert news[0][0] == r["shelf"] and "Brass polish" in news[0][1]
    text = "".join(p.get_textpage().get_text_range() for p in pdfium.PdfDocument(str(book)))
    assert "twice a year" in text and "Brass polish.md" in text


def test_private_books_are_never_used(shop):
    out = shop[1]
    pid = find(out, "keys.txt")
    assert Room(out).get(pid)["private"]
    for f in (spells.page, spells.slides, spells.cards):
        with pytest.raises(ValueError, match="private"):
            f(Room(out), {"id": pid})
    assert "error" not in mcp.call(out, "list_books", {}) and pid not in mcp.call(out, "list_books", {}) and pid not in mcp.call(out, "search_library", {"query": "password horse"})


def test_painted_words_are_really_gone(shop):
    out = shop[1]
    r = spells.ink(Room(out), {"id": find(out, "Receipt lamp A.pdf"), "hide": ["mail", "phone", "money"], "words": "Lyon"})
    p = pdfium.PdfDocument(str(out / "made" / r["file"]))
    assert p[0].get_textpage().get_text_range() == ""
    black = lambda q: sum(v[1] for v in p[0].render(scale=1).to_pil().convert("L").getcolors(256) if v[1] < 40 for v in [(0, v[0])]) if q else 0
    assert black(True) > 500


def test_lock_split_and_booklet(shop):
    out = shop[1]
    r = spells.lock(Room(out), {"id": find(out, "sales.csv"), "password": "warm-bulb"})
    with pytest.raises(pikepdf.PasswordError):
        pikepdf.open(out / "made" / r["file"])
    assert len(pikepdf.open(out / "made" / r["file"], password="warm-bulb").pages) > 0
    rep = spells.report(Room(out), {"ids": [find(out, "Lamp guarantee.pdf"), find(out, "sales.csv"), find(out, "Lamp notes.md")], "title": "All about lamps"})
    f = shop[0] / rep["shelf"]
    n = len(pikepdf.open(f).pages)
    assert n >= 4
    shutil.copy(f, out / "x.pdf")
    b = spells.booklet(Room(out), {"id": find(out, "Lamp guarantee.pdf")})
    assert len(pikepdf.open(out / "made" / b["file"]).pages) == 2
    with pytest.raises(ValueError, match="1-3"):
        spells.split(Room(out), {"id": find(out, "Lamp guarantee.pdf"), "ranges": "4-9"})


def test_accents_are_mended(shop):
    d, out = shop
    r = spells.repair(Room(out), {"id": find(out, "broken accents.txt")})
    assert "Une deuxième ligne très claire." in (d / r["shelf"]).read_text(encoding="utf-8")
    assert spells.mend("Café déjà bien écrit") == "Café déjà bien écrit"


def test_dossier_names_what_is_missing(shop):
    out = shop[1]
    r = spells.match(Room(out), {"text": "- Receipt\n- Guarantee certificate\n- Passport"})["rows"]
    assert r[0]["options"] and "guarantee" in r[1]["options"][0]["title"].lower() and not r[2]["sure"]
    x = spells.dossier(Room(out), {"title": "Return", "rows": [{"line": y["line"], "id": y["options"][0]["id"] if y["sure"] else None} for y in r]})
    text = pdfium.PdfDocument(str(out / "made" / x["file"]))[0].get_textpage().get_text_range()
    assert "Still missing" in text and "Passport" in text


def test_cards_steps_and_clean_copy(shop, tmp_path):
    out = shop[1]
    pid = find(out, "Lamp notes.md")
    c = spells.cards(Room(out), {"id": pid})["cards"]
    assert any("lampshade" in x["q"].lower() for x in c)
    assert [x[0] for x in Room(out).facts(pid)["steps"]] == [1, 2, 3]
    im = Image.new("RGB", (40, 30), "red")
    e = Image.Exif()
    e[271], e[306] = "Lampcam", "2026:01:02 03:04:05"
    im.save(tmp_path / "a.jpg", exif=e)
    assert ["Camera", "Lampcam"] in spells.hidden(tmp_path / "a.jpg")


def test_museum_page_and_readme_are_safe(shop):
    out = shop[1]
    m = stage.museum(Room(out), {"ids": [find(out, "Lamp guarantee.pdf"), find(out, "sales.csv")], "title": "<script>alert(1)</script>"})
    html = (out / "made" / m["file"]).read_text(encoding="utf-8")
    assert "<script>alert(1)" not in html and html.count("data:image/jpeg") == 2 and "{{" not in html


def test_tidy_copy_and_backup_leave_the_folder_alone(shop, tmp_path):
    d, out = shop
    before = {p: p.read_bytes() for p in d.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="outside"):
        keeper.tidy(out, str(d / "in"), lambda *_: None)
    keeper.tidy(out, str(tmp_path / "tidy"), lambda *_: None)
    assert (tmp_path / "tidy" / "Where everything came from.csv").exists() and list((tmp_path / "tidy" / "Private").iterdir())
    say = keeper.backup(out, str(tmp_path), lambda *_: None)
    assert "identical" in say and before == {p: p.read_bytes() for p in d.rglob("*") if p.is_file()}


def test_server_guards_the_new_doors(shop):
    srv = make_server(shop[1], 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    u = f"http://127.0.0.1:{srv.server_address[1]}"

    def ask(path, data=None, kind="application/json"):
        try:
            with urllib.request.urlopen(urllib.request.Request(u + path, data=data, headers={"Content-Type": kind} if data else {})) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
    try:
        assert ask("/api/spell", b'{"spell":"Room"}')[0] == 404 and ask("/api/spell", b'{"spell":"page"}')[0] == 400
        assert ask("/api/spell", b'{"spell":"expenses"}', "text/plain")[0] == 404
        assert ask("/spells.json")[0] == ask("/made/..%2fuser.json")[0] == ask("/plugins/x.py")[0] == 404
        assert ask("/api/show", b'{"id":"000000000000"}')[1].startswith(b'{"error"')
        assert json.loads(ask("/api/spell", json.dumps({"spell": "expenses"}).encode())[1])["clash"]
        assert ask("/api/phone", b'{"do":"code"}')[0] == 409       # no folder is watched here
    finally:
        srv.shutdown()


def test_plugin_adds_a_kind_of_book(tmp_path):
    d, out = tmp_path / "files", tmp_path / "lib"
    d.mkdir()
    (out / "plugins").mkdir(parents=True)
    (out / "plugins" / "chess.py").write_text('NAME = "Chess game"\nENDS = (".pgn",)\n\ndef read(path, sheet):\n    sheet.p(path.read_text())\n    return {"title": "Friday game", "kind": "Chess"}\n')
    (out / "plugins" / "bad.py").write_text("this is not python")
    (d / "a.pgn").write_text("1. e4 e5 2. Nf3")
    m = build(d, out, use_ocr=False, jobs=1, log=lambda *_: None)["papers"]
    assert m[0]["title"] == "Friday game" and m[0]["kind"] == "Chess"


def test_old_library_gets_its_facts(shop, tmp_path):
    out = tmp_path / "lib"
    shutil.copytree(shop[1], out)
    w = Watcher(out)
    assert not w._old_facts()
    f = next((out / "papers").glob("*/facts.json"))
    for f in (out / "papers").glob("*/facts.json"):
        write_json(f, {**read_json(f, {}), "v": facts.FACTS - 1})
    assert w._old_facts()


def test_first_opening_has_everything(shop):
    raw = (shop[1] / "data" / "facts.js").read_text(encoding="utf-8")
    of = json.loads(raw[raw.index("=") + 1:-1])["of"]
    assert of[find(shop[1], "sales.csv")]["pop"] and of[find(shop[1], "Receipt lamp A.pdf")]["money"]
