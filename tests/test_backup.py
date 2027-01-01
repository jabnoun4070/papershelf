"""The backup in another place: locked, only what is new, and whole again on another computer."""
import json
import os
import shutil
import sqlite3
import time
from pathlib import Path

import pytest

from papershelf import backup as B
from papershelf import keeper, locker, vault


def test_the_cipher_is_chacha20():
    key, nonce = bytes(range(32)), bytes.fromhex("000000000000004a00000000")
    text = b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, sunscreen would be it."      # RFC 8439, 2.4.2
    got = B.cipher(key, nonce, text, 1)
    assert got.hex().startswith("6e2e359a2568f98041ba0728dd0d6981e97e7aec1d4360c20a27afccfd9fae0b") and got.hex().endswith("5af90bbf74a35be6b40b8eedf2785e42874d")
    assert B.cipher(key, nonce, got, 1) == text and B.cipher(key, nonce, b"") == b""


@pytest.fixture
def lib(tmp_path, monkeypatch):
    out, top = tmp_path / "lib", tmp_path / "mine"
    (out / "data").mkdir(parents=True)
    (out / "papers" / ("a" * 12) / "pages").mkdir(parents=True)
    (out / "copies").mkdir()
    (top / "sub").mkdir(parents=True)
    w = lambda p, t: (out / p).write_bytes(t if isinstance(t, bytes) else t.encode())
    w("data/library.js", 'window.LIBRARY={"papers":[]};')
    w("list.html", "<p>the program</p>")
    w("folk.js", "the program")
    w("key.txt", "a secret")
    w("user.json", json.dumps({"a" * 12: {"note": "a note of mine"}}))
    w("journal.jsonl", "{}\n")
    w(f"papers/{'a' * 12}/text.json", json.dumps([{"p": 1, "l": [[0, 0, 1, 1, f"line {n} about roofs"] for n in range(4000)]}]))
    w(f"papers/{'a' * 12}/cover.webp", os.urandom(3000))
    w(f"papers/{'a' * 12}/figure-1.webp", os.urandom(9000))
    w(f"papers/{'a' * 12}/pages/1.webp", os.urandom(9000))
    w("copies/2030-01-01.zip", b"old")
    locker.put(out, "mail:nora", "secretsecretsecret")
    db = sqlite3.connect(out / "library.db")
    db.executescript("CREATE TABLE files(path TEXT, id TEXT, size INT, time REAL, kind TEXT); CREATE TABLE big(n INTEGER PRIMARY KEY, t TEXT);")
    db.executemany("INSERT INTO big VALUES(?,?)", [(n, f"row {n} " + "x" * 300) for n in range(9000)])
    db.executemany("INSERT INTO files VALUES(?,?,?,?,?)", [("sub/roof.txt", "b" * 12, 5, 1.0, '"x"')])
    db.commit()
    db.close()
    (top / "sub" / "roof.txt").write_text("roofs")
    w("source.json", json.dumps({"folder": str(top), "files": {}, "settings": {"name": "Nora"}}))
    monkeypatch.setattr(B, "_known", lambda o: ["sub/roof.txt"])
    monkeypatch.setattr(B, "places", lambda: [])
    return out


PASS = "moss on the roof"


def ready(lib, where, size="whole", **k):
    where.mkdir(exist_ok=True)
    B.do(lib, {"do": "begin", "path": str(where), "password": PASS, "size": size, **k}, keeper.Work())
    return B.root_of(where)


def test_the_first_is_whole_and_the_next_only_what_is_new(lib, tmp_path):
    r = ready(lib, tmp_path / "drive")
    B.copy_all(lib)
    first = B.state(lib)["places"][0]
    assert first["new"] > 12_000 and len(list((r / "lists").iterdir())) == 1
    B.copy_all(lib)
    assert B.state(lib)["places"][0]["new"] == 0 and len(list((r / "lists").iterdir())) == 1      # nothing changed: nothing is sent
    time.sleep(1.1)
    db = sqlite3.connect(lib / "library.db")
    db.execute("UPDATE big SET t='one row changed' WHERE n=4000")
    db.commit()
    db.close()
    vault.save(lib / "user.json", {"a" * 12: {"note": "another note"}})
    B.copy_all(lib)
    assert 0 < B.state(lib)["places"][0]["new"] < .5 * first["new"] and len(list((r / "lists").iterdir())) == 1      # one list a day


def test_nobody_reads_it_without_the_password(lib, tmp_path):
    r = ready(lib, tmp_path / "drive", "all")
    B.copy_all(lib)
    whole = b"".join(p.read_bytes() for p in r.rglob("*") if p.is_file())
    assert not any(w in whole for w in (b"roof.txt", b"about roofs", b"a note of mine", b"a secret", PASS.encode(), b"secretsecret"))
    with pytest.raises(ValueError, match="not the password"):
        B.look(tmp_path / "drive", "moss on the wall")
    names = {f[0] for f in B.Store(lib, tmp_path / "drive", B.unlock(tmp_path / "drive", PASS)).list(B.look(tmp_path / "drive", PASS)[0]["name"])["files"]}
    assert "library/user.json" in names and "files/sub/roof.txt" in names and not any(x in n for n in names for x in ("key.txt", "keys.json", "folk.js", "list.html", "copies", "/pages/"))


def test_everything_comes_back_on_another_computer(lib, tmp_path):
    ready(lib, tmp_path / "drive", "all")
    B.copy_all(lib)
    new = tmp_path / "other"
    (new / "data").mkdir(parents=True)
    (new / "data" / "library.js").write_text("window.LIBRARY={};")
    (new / "user.json").write_text('{"here": 1}')
    (new / "folk.js").write_text("a newer program")
    B.fetch(new, tmp_path / "drive", PASS, folder=tmp_path / "files here")
    assert json.loads((new / "user.json").read_text()) == {"here": 1}      # nothing changes before the next start
    assert B.land(new) and not B.land(new)
    assert "a note of mine" in (new / "user.json").read_text() and (new / "folk.js").read_text() == "a newer program"
    for p in (f"papers/{'a' * 12}/text.json", f"papers/{'a' * 12}/figure-1.webp", "data/library.js"):
        assert (new / p).read_bytes() == (lib / p).read_bytes() and (new / p).stat().st_mtime_ns == (lib / p).stat().st_mtime_ns
    assert sqlite3.connect(new / "library.db").execute("SELECT count(*), max(t) FROM big").fetchone()[0] == 9000
    assert (tmp_path / "files here" / "sub" / "roof.txt").read_text() == "roofs" and json.loads((new / "source.json").read_text())["folder"] == str(tmp_path / "files here")
    assert any("here" in p.read_text() for p in (new / "copies").rglob("user.json"))      # what was there lies beside it


def test_the_new_computer_goes_on_in_the_same_place(lib, tmp_path):
    ready(lib, tmp_path / "drive")
    B.copy_all(lib)
    new = tmp_path / "other"
    new.mkdir()
    B.fetch(new, tmp_path / "drive", PASS)
    B.land(new)
    r = ready(new, tmp_path / "drive")
    n = len(list((r / "packs").iterdir()))
    B.copy_all(new)
    assert B.state(new)["places"][0]["new"] < 3000 and len(list((r / "packs").iterdir())) <= n + 1      # its pieces are there already


def test_damage_is_seen(lib, tmp_path):
    r = ready(lib, tmp_path / "drive")
    B.copy_all(lib)
    p = max((r / "packs").iterdir(), key=lambda p: p.stat().st_size)
    b = bytearray(p.read_bytes())
    b[len(b) // 2] ^= 1
    p.write_bytes(bytes(b))
    new = tmp_path / "other"
    new.mkdir()
    with pytest.raises(ValueError, match="damaged"):
        B.fetch(new, tmp_path / "drive", PASS)
    assert not (new / "incoming.json").exists() and not B.land(new)


def test_old_copies_go_and_what_they_alone_needed(lib, tmp_path, monkeypatch):
    r = ready(lib, tmp_path / "drive")
    big = lib / "papers" / ("a" * 12) / "figure-2.webp"
    big.write_bytes(os.urandom(400_000))
    B.copy_all(lib)
    big.unlink()
    f = next((r / "lists").iterdir())
    f.rename(f.with_name("2030-01-01 10.00.00" + f.name[19:]))
    f = next((r / "lists").iterdir())
    f.with_name("2030-01-01 11.00.00" + f.name[19:]).write_bytes(f.read_bytes())
    for p in (r / "packs").iterdir():
        os.utime(p, (time.time() - 9 * 86400,) * 2)

    class Later(B.date):
        @classmethod
        def today(cls):
            return cls(2030, 1, 1)
    monkeypatch.setattr(B, "date", Later)
    B.copy_all(lib)
    left = [x["name"][:19] for x in B.Store(lib, tmp_path / "drive", B.unlock(tmp_path / "drive", PASS)).lists()]
    assert "2030-01-01 10.00.00" not in left
    new = tmp_path / "other"
    new.mkdir()
    B.fetch(new, tmp_path / "drive", PASS)


def test_two_places_one_password_and_a_folder_that_is_away(lib, tmp_path):
    ready(lib, tmp_path / "drive")
    ready(lib, tmp_path / "usb")
    B.copy_all(lib)
    assert len(B.look(tmp_path / "drive", PASS)) == len(B.look(tmp_path / "usb", PASS)) == 1
    (tmp_path / "usb").rename(tmp_path / "gone")
    B.copy_all(lib)
    assert B.Keeper(lib, keeper.Work()).due() is False
    d = B.state(lib)
    d["places"][0]["at"] -= 3 * 86400
    B._keep(lib, d)
    assert B.Keeper(lib, keeper.Work()).due() is True


@pytest.mark.parametrize("b,why", [({"do": "begin", "path": "", "password": PASS}, "not found"), ({"do": "begin", "password": "short"}, "at least 8"), ({"do": "x"}, "could not be read")])
def test_what_is_refused(lib, tmp_path, b, why):
    (tmp_path / "drive").mkdir()
    with pytest.raises(ValueError, match=why):
        B.do(lib, {"path": str(tmp_path / "drive"), **b}, keeper.Work())
    with pytest.raises(ValueError, match="outside"):
        B.do(lib, {"do": "begin", "path": str(lib / "data"), "password": PASS}, keeper.Work())


@pytest.mark.parametrize("rel", ["../x", "a/../../x", "/etc/x", "C:/x"])
def test_no_file_leaves_its_folder(tmp_path, rel):
    with pytest.raises(ValueError):
        B._safe(Path(tmp_path), rel)


# ---------- a backup outlives the version that made it ----------
OLD = sorted((Path(__file__).parent / "old").glob("backup *"))


@pytest.mark.parametrize("old", OLD, ids=lambda p: p.name)
def test_a_backup_of_an_earlier_version_comes_back(old, tmp_path):
    """The folders in tests/old were written by those versions and are never written again. A change that cannot read them has to be made in another way."""
    from papershelf import folk, library
    place, out = tmp_path / "drive", tmp_path / "lib"
    shutil.copytree(old, place)
    out.mkdir()
    assert B.look(place, PASS)[0]["app"] == old.name.split()[1]
    r = B.fetch(out, place, PASS, folder=tmp_path / "mine")
    assert r["originals"] == 2 and B.land(out)
    assert (tmp_path / "mine" / "moss.csv").read_text().startswith("name,moss")
    library.build(tmp_path / "mine", out, jobs=1, log=lambda *a: None)       # what this version does with a library of an older one
    raw = (out / "data" / "library.js").read_text(encoding="utf-8")
    papers = json.loads(raw[raw.index("=") + 1:-1])["papers"]
    assert {p["file"] for p in papers} == {"moss.csv", "Letter about the roof.txt"}
    notes = json.loads((out / "user.json").read_text())
    assert [v["note"] for v in notes.values()] == ["Ask Emil about the gutter"] and set(notes) <= {p["id"] for p in papers}
    folk.from_files(out)
    assert any(c["name"] == "Emil Harrow" and c["phones"][0]["v"].endswith("71 222 333") for c in folk.about(out)["cards"])


def test_a_backup_of_a_later_version_waits_for_the_update(lib, tmp_path, monkeypatch):
    ready(lib, tmp_path / "drive")
    keys = B.unlock(tmp_path / "drive", PASS)
    monkeypatch.setattr("papershelf.__version__", "99.0.0")
    B.run(lib, tmp_path / "drive", keys)
    monkeypatch.undo()
    (tmp_path / "other").mkdir()
    with pytest.raises(ValueError, match="99.0.0.*Update this one first"):
        B.fetch(tmp_path / "other", tmp_path / "drive", PASS)


# ---------- another account, another letter, another disk ----------
def place_of(d, path):
    return next(p for p in d["places"] if p["path"] == str(path))


def finish(w):
    for _ in range(400):
        if not w.state.get("busy"):
            return w.state
        time.sleep(.02)


def test_another_account_in_the_same_drive_gets_nothing_until_asked(lib, tmp_path):
    drive, away = tmp_path / "My Drive", tmp_path / "account one"
    ready(lib, drive)
    B.copy_all(lib)
    whole = B.state(lib)["places"][0]["all"]
    os.rename(drive, away)                      # another account is signed in: the same folder, with other things in it
    drive.mkdir()
    (drive / "holiday.jpg").write_bytes(b"x")
    k = B.Keeper(lib, keeper.Work())
    assert place_of(k.about(), drive)["now"] == "gone" and not k.due()
    with pytest.raises(ValueError, match="not in this folder any more"):
        B.copy_all(lib)
    assert [p.name for p in drive.iterdir()] == ["holiday.jpg"]
    n = B.news(lib)
    assert n and n[0]["kind"] == "due" and "Another account" in n[0]["why"]
    w = keeper.Work()
    B.do(lib, {"do": "renew", "path": str(drive)}, w)
    assert finish(w)["ok"], w.state
    p = B.state(lib)["places"][0]
    assert p["new"] > .9 * whole and B.look(drive, PASS)[0]["n"] == B.look(away, PASS)[0]["n"]      # the whole library, not only the last part, and the same password
    assert "keeps" not in p and (away / "Papershelf backup" / "lock.json").is_file() and B.news(lib) == []
    os.rename(drive, tmp_path / "account two")
    os.rename(away, drive)                      # and back to the first account: only what is new goes there
    assert place_of(k.about(), drive)["now"] == "here"
    B.copy_all(lib)
    assert B.state(lib)["places"][0]["new"] < .3 * whole


def test_the_same_drive_with_another_letter_is_found(lib, tmp_path, monkeypatch):
    ready(lib, tmp_path / "G")
    B.copy_all(lib)
    os.rename(tmp_path / "G", tmp_path / "H")
    monkeypatch.setattr(B, "places", lambda: [{"kind": "drive", "path": str(tmp_path / "H")}])
    B._FOUND.clear()
    d = B.Keeper(lib, keeper.Work()).about()
    assert [(p["path"], p["now"]) for p in d["places"]] == [(str(tmp_path / "H"), "here")] and B.state(lib)["places"][0]["path"].endswith("H")
    B._FOUND.clear()


def test_the_backup_of_somebody_else_is_not_touched(lib, tmp_path):
    ready(lib, tmp_path / "drive")
    B.copy_all(lib)
    strange = tmp_path / "strange"
    strange.mkdir()
    B.begin(strange, "another password")
    os.rename(tmp_path / "drive", tmp_path / "old")
    os.rename(strange, tmp_path / "drive")
    assert B.Keeper(lib, keeper.Work()).about()["places"][0]["now"] == "other"
    with pytest.raises(ValueError, match="another key"):
        B.copy_all(lib)
    with pytest.raises(ValueError):
        B.do(lib, {"do": "renew", "path": str(tmp_path / "drive")}, keeper.Work())
    assert not (tmp_path / "drive" / "Papershelf backup" / "packs").exists()


def test_a_new_place_takes_over_when_it_is_complete(lib, tmp_path):
    ready(lib, tmp_path / "one")
    B.copy_all(lib)
    (tmp_path / "two").mkdir()
    with pytest.raises(ValueError, match="not the password"):
        B.do(lib, {"do": "begin", "path": str(tmp_path / "two"), "password": "a wrong password", "instead": str(tmp_path / "one")}, keeper.Work())
    B.do(lib, {"do": "begin", "path": str(tmp_path / "two"), "password": PASS, "instead": str(tmp_path / "one")}, keeper.Work())
    assert len(B.state(lib)["places"]) == 2
    B.copy_all(lib)
    assert [p["path"] for p in B.state(lib)["places"]] == [str(tmp_path / "two")] and B.look(tmp_path / "one", PASS)


def test_no_room_and_no_drive_for_days(lib, tmp_path, monkeypatch):
    ready(lib, tmp_path / "drive")
    monkeypatch.setattr(B.shutil, "disk_usage", lambda p: type("U", (), {"free": 5000})())
    with pytest.raises(ValueError, match="not enough room"):
        B.copy_all(lib)
    monkeypatch.undo()
    monkeypatch.setattr(B, "places", lambda: [])
    d = B.state(lib)
    d["places"][0].update(at=int(time.time()) - 9 * 86400, why="")
    B._keep(lib, d)
    os.rename(tmp_path / "drive", tmp_path / "x")
    assert "9 days" in B.news(lib)[0]["say"]
