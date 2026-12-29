"""Every file name of the computer, and moving, renaming and deleting with a way back."""
import os
from pathlib import Path

import pytest

from papershelf import moves
from papershelf.disk import Disk
from papershelf.moves import Hands, Refused, open_file


@pytest.fixture
def place(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    top = tmp_path / "home"
    for f, n in {"Cours/Redis/TP1 énoncé.pdf": 900, "Cours/Redis/notes.txt": 20, "Cours/عقد العمل.docx": 500, "Photos/2026/IMG_001.jpg": 40_000, "Photos/2026/IMG_002.jpg": 50_000, "video.mp4": 900_000, "setup.exe": 10, "node_modules/redis/index.js": 5, ".hidden/secret.txt": 5}.items():
        p = top / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(os.urandom(n))
    d = Disk(tmp_path / "lib")
    d._put(d.look([str(top)]))
    return top, d, Hands(tmp_path / "lib", lambda: [str(top)])


def names(d, q, **k):
    return [r["name"] for r in d.find(q, **k)["rows"]]


def test_names_are_found_while_typing(place):
    top, d, _ = place
    assert names(d, "enonce") == ["TP1 énoncé.pdf"] and names(d, "redis tp1") == ["TP1 énoncé.pdf"]
    assert names(d, "عقد") == ["عقد العمل.docx"]
    assert set(names(d, "redis")) == {"TP1 énoncé.pdf", "notes.txt", "index.js"} and names(d, "redis")[-1] == "index.js"
    assert set(names(d, ".jpg")) == {"IMG_001.jpg", "IMG_002.jpg"} and names(d, ">500k") == ["video.mp4"] and names(d, "img images") == names(d, "img")
    assert names(d, "secret") == [] and names(d, "nothing like this") == []
    assert names(d, "", folder=str(top / "Cours" / "Redis")) and set(names(d, "", folder=str(top / "Cours" / "Redis"))) == {"TP1 énoncé.pdf", "notes.txt"}


def test_kept_between_two_starts(place, tmp_path):
    top, d, _ = place
    d.home.mkdir(parents=True)
    d._save()
    e = Disk(tmp_path / "lib")
    e._load()
    assert names(e, "enonce") == ["TP1 énoncé.pdf"] and e.space(str(top))["size"] == d.space(str(top))["size"]


def test_space(place):
    top, d, _ = place
    s = d.space(str(top))
    assert s["folders"][0]["name"] == "Photos" and s["folders"][0]["size"] == 90_000 and s["files"][0]["name"] == "video.mp4"
    assert d.heavy(1)[0]["name"] == "video.mp4"


def test_twins(place):
    top, d, _ = place
    (top / "Copy").mkdir()
    (top / "Copy" / "film.mp4").write_bytes((top / "video.mp4").read_bytes())
    d._put(d.look([str(top)]))
    g = d.twins()
    assert len(g) == 1 and {Path(p).name for p in g[0]["paths"]} == {"film.mp4", "video.mp4"}


def test_move_and_back(place):
    top, d, h = place
    (top / "Sorted").mkdir()
    (top / "Sorted" / "notes.txt").write_text("another one")
    e = h.move([str(top / "Cours/Redis/notes.txt"), str(top / "video.mp4")], str(top / "Sorted"))
    assert (top / "Sorted" / "notes (2).txt").exists() and (top / "Sorted" / "notes.txt").read_text() == "another one" and not e["bad"]
    d.touch(top, top / "Sorted", top / "Cours/Redis")
    assert d.find("video")["rows"][0]["dir"].endswith("Sorted") and d.find("video")["n"] == 1
    u = h.undo(e["id"])
    assert u["state"] == "undone" and (top / "video.mp4").exists() and (top / "Cours/Redis/notes.txt").exists()
    with pytest.raises(Refused):
        h.undo(e["id"])


def test_new_folders_go_again_with_undo(place):
    top, _, h = place
    e = h.spread([{"from": str(top / "video.mp4"), "to": str(top / "Films" / "2026")}, {"from": str(top / "setup.exe"), "to": str(top / "Installers")}])
    assert (top / "Films/2026/video.mp4").exists()
    h.undo(e["id"])
    assert not (top / "Films").exists() and not (top / "Installers").exists()      # the new folders go too, parents included
    assert (top / "video.mp4").exists() and not (top / "Installers").exists()


def test_rename(place):
    top, _, h = place
    e = h.rename(str(top / "video.mp4"), 'Holiday: "2026"')
    assert (top / "Holiday   2026.mp4").exists()
    h.undo(e["id"])
    assert (top / "video.mp4").exists()
    for bad in ("", "...", "con", "x" * 300):
        with pytest.raises(Refused):
            h.rename(str(top / "video.mp4"), bad)


def test_delete_goes_to_the_bin(place, tmp_path):
    top, _, h = place
    data = (top / "Photos/2026/IMG_001.jpg").read_bytes()
    e = h.delete([str(top / "Photos/2026/IMG_001.jpg")])
    assert not (top / "Photos/2026/IMG_001.jpg").exists()
    if os.name != "nt":                         # Windows has its own bin; the undo below looks into it
        assert (tmp_path / "share/Trash/files/IMG_001.jpg").exists()
    h.undo(e["id"])
    assert (top / "Photos/2026/IMG_001.jpg").read_bytes() == data
    assert [j["do"] for j in h.journal()] == ["delete"] and h.journal()[0]["state"] == "undone"


def test_nothing_outside_is_touched(place, tmp_path):
    top, _, h = place
    (tmp_path / "other.txt").write_text("x")
    (tmp_path / "lib").mkdir(exist_ok=True)
    (tmp_path / "lib" / "user.json").write_text("{}")
    try:
        (top / "link").symlink_to(tmp_path)
    except OSError:                             # Windows asks for a special right
        (top / "link").mkdir()
    for p in (str(tmp_path / "other.txt"), str(top / ".." / "other.txt"), str(top / "link" / "other.txt"), "video.mp4", "", None, str(tmp_path / "lib" / "user.json"), str(top / "Windows" / "x")):
        with pytest.raises(Refused):
            h.delete([p])
    with pytest.raises(Refused):
        h.move([str(top / "video.mp4")], str(tmp_path / "elsewhere"))
    with pytest.raises(Refused):
        h.move([str(top / "Cours")], str(top / "Cours" / "Redis"))
    with pytest.raises(Refused):
        open_file(top / "setup.exe")
    assert (tmp_path / "other.txt").exists()


def test_a_move_that_was_cut_off_can_be_undone(place, monkeypatch):
    """The program or the computer stopped in the middle: what had moved comes back, what had not stays."""
    top, _, h = place
    before = sorted(str(p) for p in top.rglob("*") if p.is_file())
    files = [str(top / f) for f in ("video.mp4", "setup.exe", "Cours/Redis/notes.txt")]
    (top / "New").mkdir()
    (top / "New" / "setup.exe").write_text("another one")
    carry, n = moves._carry, []

    def stop(a, b):
        n.append(a)
        if len(n) > 2:
            raise KeyboardInterrupt
        carry(a, b)
    monkeypatch.setattr(moves, "_carry", stop)
    with pytest.raises(KeyboardInterrupt):
        h.move(files, str(top / "New"))
    monkeypatch.setattr(moves, "_carry", carry)
    e = h.journal(1)[0]
    assert e["state"] == "begun" and (top / "New" / "setup (2).exe").exists() and not (top / "video.mp4").exists()
    u = h.undo(e["id"])
    assert u["state"] == "undone" and not u["bad"]
    assert sorted(str(p) for p in top.rglob("*") if p.is_file()) == sorted([*before, str(top / "New" / "setup.exe")]) and (top / "New" / "setup.exe").read_text() == "another one"


def test_a_delete_that_was_cut_off_can_be_undone(place, monkeypatch):
    if os.name == "nt":
        pytest.skip("Windows has its own bin")
    top, _, h = place
    real, n = moves.to_bin, []

    def stop(p):
        n.append(p)
        if len(n) > 1:
            raise KeyboardInterrupt
        return real(p)
    monkeypatch.setattr(moves, "to_bin", stop)
    with pytest.raises(KeyboardInterrupt):
        h.delete([str(top / "Cours/Redis/TP1 énoncé.pdf"), str(top / "video.mp4")])
    assert not (top / "Cours/Redis/TP1 énoncé.pdf").exists()
    assert h.undo(h.journal(1)[0]["id"])["state"] == "undone" and (top / "Cours/Redis/TP1 énoncé.pdf").stat().st_size == 900 and (top / "video.mp4").exists()


def test_an_undo_in_part_can_go_on(place):
    top, _, h = place
    e = h.move([str(top / "video.mp4"), str(top / "setup.exe")], str(top / "Away"))
    os.rename(top / "Away" / "video.mp4", top / "elsewhere.mp4")
    assert h.undo(e["id"])["state"] == "partly undone" and (top / "setup.exe").exists()
    (top / "Away").mkdir(exist_ok=True)         # it was empty, so it went too
    os.rename(top / "elsewhere.mp4", top / "Away" / "video.mp4")
    assert h.undo(e["id"])["state"] == "undone" and (top / "video.mp4").exists() and not (top / "setup (2).exe").exists()
