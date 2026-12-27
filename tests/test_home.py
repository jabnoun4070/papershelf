"""A folder that was moved, deleted or emptied: nothing of the reader's work is lost, and the folder is found again."""
import shutil
import time

import pytest

from papershelf.library import build, read_json
from papershelf.watch import Watcher, find_again, wait_idle


@pytest.fixture
def lib(tmp_path):
    src, out = tmp_path / "home" / "Documents" / "lamps", tmp_path / "library"
    (src / "old").mkdir(parents=True)
    for n in range(14):
        (src / ("old" if n % 3 else ".") / f"lamp {n}.txt").write_text(f"The lamp number {n} of the harbour is lit in the evening. " * (4 + n), encoding="utf-8")
    build(src, out, log=lambda *_: None)
    w = Watcher(out, every=.2).start()
    end = time.monotonic() + 20
    while w.seen is None and time.monotonic() < end:
        time.sleep(.05)
    yield src, out, w
    w.stop.set()


def until(fn, most=15):
    end = time.monotonic() + most
    while time.monotonic() < end:
        if fn():
            return True
        time.sleep(.05)
    return False


def books(out):
    import json
    return {p["id"]: p["file"] for p in json.loads((out / "data" / "library.js").read_text(encoding="utf-8").split("=", 1)[1].rstrip()[:-1])["papers"]}


def test_a_moved_folder_is_found_again(lib, tmp_path):
    src, out, w = lib
    before = books(out)
    new = tmp_path / "home" / "Desktop" / "my old lamps"
    new.parent.mkdir()
    shutil.move(src, new)
    w.wake.set()
    assert until(lambda: w.state.get("lost") == str(src)) and books(out) == before, "the shelves stay as they are"
    from papershelf.library import opened
    with opened(out) as db:
        known = db.files()
    got = find_again(src, known, [tmp_path / "home"])
    assert got and got[0]["path"] == str(new) and got[0]["n"] == got[0]["of"]
    w.home(new)
    assert until(lambda: not w.state["lost"]) and read_json(out / "source.json", {})["folder"] == str(new)
    v = w.state["version"]
    (new / "a new lamp.txt").write_text("A new lamp stands at the end of the pier, and nobody knows who lit it. " * 5, encoding="utf-8")
    w.wake.set()
    assert wait_idle(w, v, 30) and until(lambda: len(books(out)) == len(before) + 1)
    assert set(before) < set(books(out)), "the same books with the same numbers, so their notes hold"


def test_a_folder_that_comes_back(lib, tmp_path):
    src, out, w = lib
    shutil.move(src, tmp_path / "away")
    w.wake.set()
    assert until(lambda: w.state.get("lost"))
    shutil.move(tmp_path / "away", src)
    w.wake.set()
    assert until(lambda: not w.state["lost"]) and len(books(out)) == 14


def test_many_files_gone_at_once_wait_for_a_word(lib):
    src, out, w = lib
    keep = [p for p in src.rglob("*.txt")][:2]
    for p in src.rglob("*.txt"):
        if p not in keep:
            p.unlink()
    w.wake.set()
    assert until(lambda: w.state.get("fewer") == [12, 14]) and len(books(out)) == 14
    w.agreed = True
    w.wake.set()
    assert until(lambda: len(books(out)) == 2) and until(lambda: not w.state["fewer"])


def test_a_new_order_of_the_same_files_asks_nothing(lib):
    src, out, w = lib
    (src / "sorted").mkdir()
    for p in [*src.glob("*.txt"), *(src / "old").glob("*.txt")]:
        p.rename(src / "sorted" / p.name)
    w.wake.set()
    assert until(lambda: all(f.startswith("sorted/") for f in books(out).values()), 30) and len(books(out)) == 14 and not w.state.get("fewer")
