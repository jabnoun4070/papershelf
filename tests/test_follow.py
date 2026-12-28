"""An edited file is the same book: what the reader wrote about it stays with it."""
import json
import os
import shutil
import time

import pytest

from papershelf import follow, library, plugins, vault
from papershelf.library import build
from papershelf.search import Index

LAMP = "The brass lamp stands on the long table of the reading room. " * 4
WORDS = " ".join(f"{a}{b}" for a in ("lamp", "table", "window", "garden", "river", "stone") for b in ("light", "maker", "keeper", "song", "road", "house", "field", "night", "story", "bridge"))
OTHER = " ".join(f"{a}{b}" for a in ("tax", "invoice", "salary", "budget", "ledger", "credit") for b in ("form", "office", "number", "total", "clerk", "period", "region", "audit", "sheet", "stamp"))


def quiet(*_):
    pass


@pytest.fixture
def lib(tmp_path):
    f, out = tmp_path / "files", tmp_path / "lib"
    f.mkdir()
    return f, out, lambda: {p["file"]: p["id"] for p in _lib(build(f, out, log=quiet) and out)["papers"]}


def _lib(out):
    t = (out / "data" / "library.js").read_text(encoding="utf-8")
    return json.loads(t[t.index("=") + 1:].rstrip().rstrip(";"))


def _note(out, **ids):
    vault.save(out / "user.json", {i: {"note": n, "star": True} for n, i in ids.items()})


def _user(out):
    return json.loads((out / "user.json").read_text(encoding="utf-8"))


def test_notes_follow_an_edited_file(lib):
    f, out, read = lib
    (f / "a.txt").write_text(LAMP, encoding="utf-8")
    a = read()["a.txt"]
    _note(out, zebra=a)
    (out / "sheets").mkdir(exist_ok=True)
    (out / "sheets" / "s1.json").write_text(json.dumps({"head": {}, "items": [{"from": [a, 1]}]}), encoding="utf-8")
    vault.save(out / "reminders.json", {"list": [{"id": "r1", "book": a, "go": f"paper/{a}"}]})
    seen = [a]
    for n in range(3):
        (f / "a.txt").write_text(LAMP + "One more word. " * (n + 1), encoding="utf-8")
        seen.append(read()["a.txt"])
    b = seen[-1]
    assert len(set(seen)) == 4 and _user(out) == {b: {"note": "zebra", "star": True}}
    assert json.loads((out / "sheets" / "s1.json").read_text())["items"][0]["from"] == [b, 1]
    assert json.loads((out / "reminders.json").read_text())["list"][0]["go"] == f"paper/{b}"
    assert all(follow.now(out, i) == b for i in seen) and _lib(out)["now"][a] == b
    with Index(out) as ix:
        assert "zebra" in json.dumps(ix.db.execute("SELECT * FROM cards").fetchall()) or ix.search("zebra")
    (f / "a.txt").write_text(LAMP, encoding="utf-8")        # back to the first text: no ring
    assert read()["a.txt"] == a and _user(out)[a]["note"] == "zebra" and follow.now(out, b) == a


def test_a_new_document_under_an_old_name_starts_empty(lib):
    f, out, read = lib
    (f / "scan.txt").write_text(WORDS, encoding="utf-8")
    a = read()["scan.txt"]
    _note(out, old=a)
    (f / "scan.txt").write_text(OTHER, encoding="utf-8")
    b = read()["scan.txt"]
    assert b not in _user(out) and _user(out)[a]["note"] == "old"


def test_a_copy_keeps_its_notes_too(lib):
    f, out, read = lib
    (f / "a.txt").write_text(LAMP, encoding="utf-8")
    shutil.copy(f / "a.txt", f / "b.txt")
    a = read()["a.txt"]
    _note(out, both=a)
    (f / "a.txt").write_text(LAMP + "More.", encoding="utf-8")
    now = read()
    assert now["b.txt"] == a and {k: v["note"] for k, v in _user(out).items()} == {a: "both", now["a.txt"]: "both"}


def test_a_file_that_was_away_for_a_moment(lib):
    f, out, read = lib
    (f / "a.txt").write_text(LAMP, encoding="utf-8")
    (f / "z.txt").write_text(WORDS, encoding="utf-8")
    a = read()["a.txt"]
    _note(out, away=a)
    (f / "a.txt").unlink()
    read()
    (f / "a.txt").write_text(LAMP + "Back.", encoding="utf-8")
    b = read()["a.txt"]
    assert b != a and _user(out)[b]["note"] == "away"


def test_corrections_of_a_table_do_not_cover_a_changed_table():
    i = {"kind": "table", "num": "1", "page": 1, "box": [0, 0, 9, 9], "rows": [["a", "1"]]}
    read = lambda *rows: {"meta": {"items": [{**i, "rows": [list(r) for r in rows]}]}}
    own = {"table:1": {"rows": [["a", "one"]]}}
    assert follow._fixes(own, read(("a", "1")), read(("a", "1"))) == own
    assert follow._fixes(own, read(("a", "1")), read(("a", "2"))) == {}


def test_an_older_copy_finds_its_books(lib):
    f, out, read = lib
    (f / "a.txt").write_text(LAMP, encoding="utf-8")
    a = read()["a.txt"]
    _note(out, first=a)
    name = vault.copy(out, "yours")
    (f / "a.txt").write_text(LAMP + "More.", encoding="utf-8")
    b = read()["a.txt"]
    vault.restore(out, name)
    follow.mend(out)
    assert _user(out) == {b: {"note": "first", "star": True}}


def test_a_plugin_that_comes_later_and_is_renewed(lib):
    f, out, read = lib
    (f / "game.pgnx").write_text('{"moves": "e4 e5"}', encoding="utf-8")
    a = read()["game.pgnx"]
    kind = lambda: next(p["kind"] for p in _lib(out)["papers"])
    before = kind()
    (out / "plugins").mkdir()
    p = out / "plugins" / "chess.py"
    text = 'NAME = "Chess"\nVERSION = "1"\nENDS = (".pgnx",)\ndef read(path, sheet):\n    sheet.p("moves")\n    return {"title": "Game", "kind": "Chess 1"}\n'
    p.write_text(text, encoding="utf-8")
    assert read()["game.pgnx"] == a and before != "Chess 1" == kind()
    p.write_text(text.replace('"1"', '"2"').replace("Chess 1", "Chess 2"), encoding="utf-8")
    os.utime(p, (time.time() + 5, time.time() + 5))
    read()
    assert kind() == "Chess 2"
    p.unlink()
    read()
    assert kind() == before and not plugins.load(out)


def test_a_printed_figure_beside_handwriting_is_print():
    """Black strokes near a note in pencil are not taken for writing."""
    import numpy as np
    from papershelf import remake
    ink = np.zeros((900, 900), np.uint8)
    ink[300:304, 200:600] = ink[600:604, 200:600] = ink[300:604, 200:204] = ink[300:604, 596:600] = 150
    page = np.repeat((255 - ink)[:, :, None], 3, 2)
    text = remake.Line("The lamp stands on the long table", [100, 100, 700, 130], [], .99)
    note = remake.Line("lamp?", [380, 640, 460, 670], [], .9)
    note.hand = True
    for ln in (text, note):
        ln.ink = np.full((30, 200), 150 if ln is text else 70, np.uint8)
        ln.size, ln.base, ln.under = 28, ln.box[3] - 6, []
    got = remake._drawings(page, ink, page.astype(np.float32), None, [text, note], [], (0, 0, 899, 899))
    figure = [d for d in got if d["type"] == "path" and d["box"][2] - d["box"][0] > 300 or d["type"] == "rect"]
    assert figure and not any(d.get("layer") == "notes" for d in figure)


def test_an_open_page_can_read_what_changed(tmp_path):
    """The pages take USER and FIXED out of data/user.js, whatever stands after them."""
    import re
    import threading
    import urllib.request
    from pathlib import Path
    from papershelf.server import make_server
    f, out = tmp_path / "files", tmp_path / "lib"
    f.mkdir()
    (f / "a.txt").write_text(LAMP, encoding="utf-8")
    build(f, out, log=quiet)
    vault.save(out / "look.json", {"lang": "fr"})
    srv = make_server(out, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        t = urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/data/user.js", timeout=10).read().decode()
    finally:
        srv.shutdown()
        srv.server_close()
    parts = dict(p.split("=", 1) for p in re.split(r"(?:^|;)window\.", t.rstrip(";")) if p)
    assert json.loads(parts["USER"]) == {} and json.loads(parts["FIXED"]) == {} and json.loads(parts["LOOK"])["lang"] == "fr"
    web = Path(library.WEB)
    assert all("given" in (web / n).read_text(encoding="utf-8") and "window.CAN_SAVE\")" not in (web / n).read_text(encoding="utf-8") for n in ("app.js", "shelves.js"))
