"""Nothing stands still: large lists are read once, long work runs beside the pages, and one odd file does not end the work for all the others. Every name here is invented."""
import json
import re
import sqlite3
import threading
import time
import urllib.request
from pathlib import Path

import pytest
from PIL import Image

from papershelf import apart, backup, folk, gist, keeper, library, logos, order, people, remind, server, sight, spells, watch

WEB = Path(library.__file__).parent / "web"
quiet = lambda *a: None


@pytest.fixture
def lib(tmp_path):
    src, out = tmp_path / "files", tmp_path / "lib"
    src.mkdir()
    for n in range(6):
        (src / f"note {n}.txt").write_text(f"The lamp of the river, part {n}\n\nWritten by Orlane Vastel\nVerdal Works, 71 555 01{n}, orlane{n}@verdal.example\n" + "water stone lamp field " * 60, encoding="utf-8")
    Image.new("RGB", (300, 200), "white").save(src / "plain.png")
    library.build(src, out, log=quiet)
    return out


def papers(out):
    return remind._script(out, "library.js")["papers"]


def counted(monkeypatch, name="source.json"):
    n, read = [0], Path.read_text

    def text(self, *a, **k):
        n[0] += self.name == name
        return read(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", text)
    return n


def test_the_list_of_files_is_read_once_for_all_of_them(lib, monkeypatch):
    n = counted(monkeypatch)
    for _ in range(50):
        for p in papers(lib):
            assert library.original(lib, p["id"]).is_file()
    assert n[0] <= 1
    s = library.read_json(lib / "source.json", {})
    i = next(iter(s["files"]))
    library.write_source(lib, {**s, "files": {**s["files"], i: "gone.txt"}})
    assert library.original(lib, i) is None                 # a change is seen at once


def test_the_page_of_logos_does_not_look_up_every_file_each_time(lib, tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERSHELF_LOGOS", str(tmp_path / "logos"))
    P = papers(lib)
    for k, c in enumerate(("red", "blue", "green")):
        im = Image.new("RGB", (200, 120), "white")
        im.paste(c, (40 + 20 * k, 20, 100 + 20 * k, 90 + 9 * k))
        logos.add(lib, im, "", False, {"pid": P[k]["id"], "page": 1, "title": "x"})
    first = logos.about(lib, P)
    assert len(first["rows"]) == 3 and first["all"] == 1 and first["waiting"] == 1 and all(r["here"] for r in first["rows"])
    looked, real = [], library.original
    monkeypatch.setattr(library, "original", lambda o, i: looked.append(i) or real(o, i))
    k = first["rows"][0]["id"]
    logos.do(lib, {"do": "name", "id": k, "name": "Verdal"})
    now = logos.about(lib, P)
    assert next(r for r in now["rows"] if r["id"] == k)["name"] == "Verdal" and not looked
    logos.do(lib, {"do": "no", "id": k})
    assert len(logos.about(lib, P)["rows"]) == 2
    s = logos.small(lib, now["rows"][-1]["id"])
    with Image.open(s) as im:
        assert max(im.size) <= 480
    Image.new("RGB", (90, 90), "purple").save(tmp_path / "logos" / "Mine.png")     # a picture that the reader puts there is found
    assert {"Mine"} <= {r["name"] for r in logos.about(lib, P)["rows"]}


def test_logos_of_a_file_are_looked_for_in_a_helper_and_a_broken_one_is_left_out(lib, tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERSHELF_LOGOS", str(tmp_path / "logos"))

    class Breaks:
        def call(self, *a, step=None):
            raise apart.Broke(apart.BROKE)
    P = papers(lib)
    logos.look(lib, P, helper=Breaks())
    assert logos.about(lib, P)["waiting"] == 0              # it is not tried for ever


def test_one_odd_cover_does_not_end_the_reading_of_all(tmp_path, monkeypatch):
    out, ids = tmp_path, [f"{n:012x}" for n in range(1, 5)]
    (out / "data").mkdir()
    for i in ids:
        (out / "papers" / i).mkdir(parents=True)
    P = [{"id": i, "title": f"Book {i}", "file": f"{i}.pdf", "kind": "Picture" if n == 0 else "Book", "what": "JPEG picture" if n == 0 else "PDF", "pages": [[1, 1]]} for n, i in enumerate(ids)]
    (out / "data" / "library.js").write_text("window.LIBRARY=" + json.dumps({"papers": P}) + ";", encoding="utf-8")
    (out / "data" / "facts.js").write_text("window.FACTS=" + json.dumps({"of": {i: {"cover": 3} for i in ids}}) + ";", encoding="utf-8")
    from papershelf import posted
    monkeypatch.setattr(posted, "read", lambda *a: {})      # a photo without a cover

    def lines(o, m, page, quick=False):
        if m["id"] == ids[1]:
            raise TypeError("an odd file")
        if m["id"] == ids[2]:
            return None                                     # nothing can be read
        return [[50, 100, 300, 112, "Realise par : Vastel Orlane & Belou Yoris"]]
    monkeypatch.setattr(people, "lines", lines)
    monkeypatch.setattr(folk, "reread", quiet)
    w = keeper.Work()
    w.start(people.look_all, out)
    end = time.monotonic() + 10
    while w.state["busy"] and time.monotonic() < end:
        time.sleep(.02)
    assert w.state["ok"] and w.state["say"] == "covers"
    assert {r["name"] for r in library.read_json(out / "papers" / ids[3] / "cover.json", {})["rows"]} == {"Vastel Orlane", "Belou Yoris"}
    assert people.waiting(out) == [ids[1], ids[3]]          # the empty ones do not come back after every run


def test_contacts_and_kinds_are_the_same_from_a_helper(lib, monkeypatch):
    names = lambda: sorted((p["name"], *p.get("mail", [])) for p in folk.load(lib)["who"])
    assert folk.from_files(lib) == 7
    here = names()
    assert here
    (lib / folk.FILE).unlink()
    folk._SEEN.clear()
    steps = []
    with apart.Helper() as h:
        assert folk.from_files(lib, lambda n, a, _: steps.append((n, a)), helper=h) == 7
        assert names() == here and steps
        for f in lib.glob("papers/*/gist.json"):
            f.unlink()
        gist._NOT.clear()
        n = gist.look(lib, papers(lib), helper=h)
    assert n == sum(gist.of(lib, p["id"]) is not None for p in papers(lib))


def test_a_stop_reaches_the_helper(lib):
    with apart.Helper() as h:
        assert folk.from_files(lib, stop=lambda: True, helper=h) == 0
        gist._NOT.clear()
        for f in lib.glob("papers/*/gist.json"):
            f.unlink()
        assert gist.look(lib, papers(lib), stop=lambda: True, helper=h) == 0


def test_the_quiet_worker_rests_when_nothing_is_new(lib, monkeypatch):
    w = sight.Looker(lib, None, lambda: papers(lib))
    n = []
    monkeypatch.setattr(w, "_quiet", lambda P: n.append(1))
    monkeypatch.setattr(sight.power, "must_wait", lambda *a: False)
    w.turn(True)
    w.turn(False)
    w.turn(False)
    assert len(n) == 1
    (lib / "data" / "library.js").write_text((lib / "data" / "library.js").read_text(encoding="utf-8") + " ", encoding="utf-8")
    w.turn(False)
    w.turn(True)
    assert len(n) == 3


def test_a_change_is_kept_at_once_while_new_files_are_written(lib):
    srv = server.make_server(lib, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    ask = lambda p, b=None: json.loads(urllib.request.urlopen(urllib.request.Request(url + p, json.dumps(b).encode() if b else None, {"Content-Type": "application/json", "Origin": url} if b else {}), timeout=60).read())
    pid = papers(lib)[0]["id"]
    db = sqlite3.connect(lib / "library.db")
    try:
        db.execute("BEGIN IMMEDIATE")                       # as while new files go into the library
        t = time.monotonic()
        assert ask("/api/user", {"id": pid, "change": {"note": "zanzibar"}})["ok"] and time.monotonic() - t < 2
        assert library.read_json(lib / "user.json", {})[pid]["note"] == "zanzibar"
        db.rollback()
        end = time.monotonic() + 20
        while not ask("/api/search?q=zanzibar") and time.monotonic() < end:
            time.sleep(.1)
        assert ask("/api/search?q=zanzibar")[0]["id"] == pid        # the search learns it as soon as it can
        b = ask("/api/backup")
        assert b["sizes"] is None and ask("/api/backup?sizes=1")["sizes"]["small"] > 0 and ask("/api/backup")["sizes"]      # the page does not wait for the sizes
    finally:
        db.close()
        srv.shutdown()
        srv.server_close()


def test_a_list_that_cannot_be_read_is_no_empty_library(lib):
    look, _, _ = server._looks(lib, None, None)
    assert look()
    (lib / "data" / "library.js").write_text("", encoding="utf-8")
    with pytest.raises(OSError):
        look()


def test_put_in_order_gives_a_plan(lib):
    assert isinstance(order.plan(spells.Room(lib), str(Path(library.origin(lib)["folder"]))), list)


def test_what_the_pages_ask_of_each_other_is_there():
    """Buttons were dead because a page called a function that the other page does not give away."""
    for name, f in (("Work", "work.js"), ("Works", "works.js")):
        t = (WEB / f).read_text(encoding="utf-8")
        given = set(re.findall(r"[A-Za-z_]+", " ".join(re.findall(r"^return \{(.+)\};$|window\." + name + r" = \{(.+)\};", t, re.M)[-1])))
        for p in WEB.glob("*.js"):
            for x in re.findall(rf"window\.{name}\??\.([A-Za-z_]+)", p.read_text(encoding="utf-8")):
                assert x in given, f"{p.name} asks window.{name}.{x}"


def test_the_watcher_still_changes_the_folder(lib, tmp_path):
    (tmp_path / "files").rename(tmp_path / "moved")
    w = watch.Watcher(lib)
    w.home(tmp_path / "moved")
    assert library.origin(lib)["folder"] == str(tmp_path / "moved") and all(library.original(lib, p["id"]) for p in papers(lib))


def test_who_cites_whom_is_worked_out_only_for_what_changed(lib, monkeypatch):
    from papershelf import bonds
    P = {p["id"]: p for p in papers(lib) if p["kind"] != "Picture"}
    for i in P:
        library.write_json(lib / "papers" / i / "refs.json", [{"n": 1, "x": "O. Vastel, “Mosses on the roofs of a town”, Journal of Lamps, 2030", "t": "Mosses", "p": 1}])
    who = [{"id": "a", "name": "Orlane Vastel", "ring": "in", "works": [{"b": "x", "role": "author"}]}]
    n, real = [], bonds._cited
    monkeypatch.setattr(bonds, "_cited", lambda o, i, *a: n.append(i) or real(o, i, *a))
    first = bonds.cited(lib, who, P)
    assert {x["from"] for x in first} == set(P) and len(n) == len(P)
    assert bonds.cited(lib, who, P) == first and len(n) == len(P)
    i = next(iter(P))
    library.write_json(lib / "papers" / i / "refs.json", [])
    assert {x["from"] for x in bonds.cited(lib, who, P)} == set(P) - {i} and n[len(P):] == [i]
    bonds.cited(lib, [{**who[0], "name": "Selma Ferch"}], P)
    assert len(n) == 2 * len(P) + 1             # with other people everything is looked at again


def test_the_people_stay_when_only_the_list_was_written_again(lib, monkeypatch):
    folk.from_files(lib)
    n, real = [], folk._about
    monkeypatch.setattr(folk, "_about", lambda o: n.append(1) or real(o))
    folk.about(lib)
    f = lib / "data" / "library.js"
    f.write_text(f.read_text(encoding="utf-8") + " ", encoding="utf-8")
    folk.about(lib)
    assert len(n) == 1
    f.write_text(f.read_text(encoding="utf-8").replace("The lamp of the river, part 1", "A new title"), encoding="utf-8")
    folk.about(lib)
    assert len(n) == 2


def test_sizes_are_kept_for_a_while(lib, monkeypatch):
    k = backup.Keeper(lib, keeper.Work())
    n = []
    monkeypatch.setattr(backup, "measure", lambda o: n.append(1) or {"small": 1, "whole": 2, "all": 3})
    assert k.size() == k.size() == {"small": 1, "whole": 2, "all": 3} and len(n) == 1
