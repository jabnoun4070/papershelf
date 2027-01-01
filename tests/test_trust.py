"""The reader's own work is never lost, the library answers only its own windows, a report tells nothing private, and an update can go back."""
import hashlib
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pytest

import papershelf
from papershelf import gate, report, update, vault
from papershelf.library import build
from papershelf.server import make_server

HERE = Path(papershelf.__file__).parent


# ---------- the vault ----------
def test_damaged_notes_come_back(tmp_path):
    f = tmp_path / "user.json"
    notes = {f"{n:012x}": {"note": f"note {n}"} for n in range(50)}
    vault.save(f, notes)
    vault.save(f, {**notes, "f" * 12: {"star": True}})
    f.write_bytes(f.read_bytes()[:-40])         # the disk stopped in the middle
    got = vault.load(f, {})
    got["a" * 12] = {"note": "one more"}
    vault.save(f, got)
    assert len(json.loads(f.read_text())) == 51 and "note 49" in f.read_text()
    assert len(list((tmp_path / "copies" / "damaged").iterdir())) == 1
    assert "your notes and tags was damaged" in vault.told(tmp_path)[-1]["say"]


@pytest.mark.parametrize("raw", [b"", b"\x00" * 300, b"[]", b'{"a": "\xff"}', b"null"])
def test_every_kind_of_damage(tmp_path, raw):
    f = tmp_path / "user.json"
    vault.save(f, {"a" * 12: {"note": "kept"}})
    vault.copy(tmp_path)
    f.write_bytes(raw)
    assert vault.load(f, {}) == {"a" * 12: {"note": "kept"}}
    assert json.loads(f.read_text()) == {"a" * 12: {"note": "kept"}}


def test_the_newest_copy_is_taken(tmp_path):
    f = tmp_path / "user.json"
    for n in (1, 2):
        vault.save(f, {"n": n})
    os.utime(tmp_path / "user.json.last", (time.time() - 90,) * 2)
    vault.copy(tmp_path)
    f.write_text("{")
    assert vault.load(f, {}) == {"n": 2}


def test_a_locked_file_is_not_an_empty_one(tmp_path, monkeypatch):
    f = tmp_path / "user.json"
    vault.save(f, {"n": 1})
    read = Path.read_text

    def held(self, *a, **k):
        if self.name == "user.json":
            raise PermissionError(13, "held")
        return read(self, *a, **k)
    monkeypatch.setattr(vault.time, "sleep", lambda s: None)
    monkeypatch.setattr(Path, "read_text", held)
    with pytest.raises(vault.Busy):
        vault.load(f, {})
    monkeypatch.undo()
    assert vault.load(f, {}) == {"n": 1} and not list(tmp_path.glob("*.tmp"))


def test_a_full_disk_leaves_the_old_notes(tmp_path, monkeypatch):
    f = tmp_path / "user.json"
    vault.save(f, {"n": 1})
    monkeypatch.setattr(vault.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError(28, "full")))
    with pytest.raises(OSError):
        vault.save(f, {"n": 2})
    assert json.loads(f.read_text()) == {"n": 1} and not list(tmp_path.glob("*.tmp"))


def test_copies_are_thinned_and_taken_back(tmp_path):
    (tmp_path / "sheets").mkdir()
    vault.save(tmp_path / "user.json", {"n": 1})
    vault.save(tmp_path / "sheets" / "aaaaaaaa.json", {"items": [1]})
    name = vault.copy(tmp_path, "yours")
    assert not vault.due(tmp_path)
    vault.save(tmp_path / "user.json", {"n": 2})
    vault.save(tmp_path / "sheets" / "bbbbbbbb.json", {"items": [2]})
    vault.drop(tmp_path / "sheets" / "aaaaaaaa.json")
    assert vault.due(tmp_path) and vault.restore(tmp_path, name) == 2
    assert vault.load(tmp_path / "user.json", {}) == {"n": 1}
    assert sorted(p.stem for p in (tmp_path / "sheets").glob("*.json")) == ["aaaaaaaa", "bbbbbbbb"]
    before = next(r["name"] for r in vault.copies(tmp_path) if r["kind"] == "before")
    vault.restore(tmp_path, before)
    assert vault.load(tmp_path / "user.json", {}) == {"n": 2}
    for n in range(1, 420):                     # a year of days
        p = tmp_path / "copies" / f"{(date.today() - timedelta(days=n)).isoformat()}.zip"
        shutil.copyfile(tmp_path / "copies" / name, p)
        os.utime(p, (time.time() - n * 86400,) * 2)
    vault.copy(tmp_path)
    left = vault.copies(tmp_path)
    assert 25 <= sum(r["kind"] == "day" for r in left) <= 32 and any(r["kind"] == "yours" for r in left)
    for bad in ("../user.json", "x.zip", "2026-01-01.zip/../../user.json"):
        with pytest.raises(ValueError):
            vault.restore(tmp_path, bad)


def test_all_that_is_copied_comes_back(tmp_path):
    for d, kind in vault.FOLDERS.items():
        (tmp_path / d).mkdir()
        (tmp_path / d / f"one{kind[1:]}").write_text('{"a":1}')
    vault.save(tmp_path / "user.json", {"n": 1})
    name = vault.copy(tmp_path, "yours")
    for d in vault.FOLDERS:
        shutil.rmtree(tmp_path / d)
    vault.restore(tmp_path, name)
    assert [d for d, kind in vault.FOLDERS.items() if not (tmp_path / d / f"one{kind[1:]}").is_file()] == []


# ---------- the door ----------
@pytest.fixture(scope="module")
def shut(tmp_path_factory):
    root = tmp_path_factory.mktemp("trust")
    (root / "files").mkdir()
    (root / "files" / "zebra secret plan.txt").write_text("The harvest of the lighthouse is counted in the spring. " * 30)
    build(root / "files", root / "library", use_ocr=False, log=lambda *_: None)
    out = root / "library"
    srv = make_server(out, 0, key=gate.key(out))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv, out
    srv.shutdown()
    srv.server_close()


def ask(srv, path, method="GET", body=None, **h):
    port = srv.server_address[1]
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    h = {k.replace("_", "-"): v for k, v in h.items()}
    c.request(method, path, body, {"Host": f"127.0.0.1:{port}", **({"Content-Type": "application/json"} if body and "Content-Type" not in h else {}), **h})
    r = c.getresponse()
    return r.status, r.read(), r.headers


def test_nothing_without_the_key(shut):
    srv, out = shut
    for p in ("/data/library.js", "/api/care", "/api/search?q=harvest", "/data/user.js"):
        assert ask(srv, p)[0] == 401
    s, page, _ = ask(srv, "/")
    assert s == 401 and b"icon" in page
    assert ask(srv, "/api/user", "POST", b"{}")[0] == 401
    assert ask(srv, "/api/where")[0] == 200     # only which library, for a second start
    assert ask(srv, "/data/library.js", X_Papershelf_Key="0" * 64)[0] == 401
    assert ask(srv, "/data/library.js", Cookie=f"{srv.gate.name}=\u00e9")[0] == 401


def test_a_ticket_works_once_and_gives_a_cookie(shut):
    srv, out = shut
    k = gate.key(out)
    assert k == gate.key(out) and (os.name == "nt" or (out / "key.txt").stat().st_mode & 0o77 == 0)
    way = gate.address("", k, "list.html")
    s, _, h = ask(srv, "/" + way)
    assert s == 303 and h["Location"] == "/list.html" and "HttpOnly" in h["Set-Cookie"] and "SameSite=Lax" in h["Set-Cookie"] and k not in h["Set-Cookie"]
    cookie = h["Set-Cookie"].split(";")[0]
    assert ask(srv, "/data/library.js", Cookie=cookie)[0] == 200
    assert ask(srv, "/" + way)[0] == 401        # used
    assert ask(srv, "/" + way, Cookie=cookie)[0] == 303         # by the window that has the key already
    assert ask(srv, "/enter/" + gate.ticket(k, -5) + "/")[0] == 401
    assert ask(srv, "/enter/" + gate.ticket("1" * 64) + "/")[0] == 401
    assert ask(srv, "/enter/" + gate.ticket(k) + "//evil.example")[2]["Location"] == "/"


def test_other_pages_are_refused(shut):
    srv, out = shut
    k, port = gate.key(out), srv.server_address[1]
    ok = {"X_Papershelf_Key": k}
    assert ask(srv, "/data/library.js", Origin=f"http://127.0.0.1:{port}", Sec_Fetch_Site="same-origin", **ok)[0] == 200
    for bad in ({"Origin": f"http://127.0.0.1:{port + 1}"}, {"Origin": f"http://localhost:{port}"}, {"Origin": "https://evil.example"}, {"Origin": "null"}, {"Sec_Fetch_Site": "same-site", "Sec_Fetch_Mode": "no-cors"},
                {"Sec_Fetch_Site": "cross-site", "Sec_Fetch_Mode": "navigate", "Sec_Fetch_Dest": "iframe"}, {"Host": f"evil.example:{port}"}, {"Host": f"127.0.0.1:{port + 1}"}, {"Host": "127.0.0.1"}):
        assert ask(srv, "/data/library.js", **{**ok, **bad})[0] == 403, bad
    assert ask(srv, "/clip.html", Sec_Fetch_Site="cross-site", Sec_Fetch_Mode="navigate", Sec_Fetch_Dest="document", **ok)[0] == 200      # the button in the bookmarks
    assert ask(srv, "/api/user", "POST", b'{"id":"000000000000","change":{}}', Sec_Fetch_Site="cross-site", Sec_Fetch_Mode="navigate", Sec_Fetch_Dest="document", **ok)[0] == 403


def test_a_refusal_is_heard(shut):
    """What came with it is taken first. Otherwise Windows cuts the line, and the answer is lost."""
    srv, out = shut
    for more, code in (({}, 401), ({"X_Papershelf_Key": gate.key(out), "Origin": "https://evil.example"}, 403)):
        assert ask(srv, "/api/user", "POST", b"x" * 900_000, **more)[0] == code


def test_only_what_the_pages_need_is_given(shut):
    srv, out = shut
    ok = {"X_Papershelf_Key": gate.key(out)}
    pid = json.loads((out / "data" / "library.js").read_text(encoding="utf-8").split("=", 1)[1][:-1])["papers"][0]["id"]
    vault.copy(out)
    for p in ("/", "/index.html", "/list.html", "/care.js", "/vendor/katex/katex.min.js", "/data/library.js", "/data/user.js", f"/papers/{pid}/cover.webp", f"/papers/{pid}/text.json"):
        s, _, h = ask(srv, p, **ok)
        assert s == 200, p
        assert ("Content-Security-Policy" in h) == (p == "/" or p.endswith(".html"))
    for p in ("/library.db", "/library.DB", "/library.db.", "/library.db%20", "/library.db::$DATA", "/user.json", "/user.JSON", "/user.json.last", "/source.json", "/source.Json", "/key.txt", "/KEY.txt", "/key.txt.", "/papershelf.log", "/copies/told.json",
              "/copies/..%2Fkey.txt", "/copies/%2e%2e/key.txt", "/data/", "/papers/", f"/papers/{pid}/meta.json", f"/papers/{pid}/TEXT.json", f"/papers/{pid}/cut/..%5c..%5ckey.txt", "/web/../key.txt", "/./key.txt", "//key.txt", "/%6bey.txt", "/INDEX.html", "/updates.json", "/list.html/", "/bench/preview.pdf"):
        assert ask(srv, p, **ok)[0] == 404, p
    assert ask(srv, "/list.html", "HEAD", **ok)[:2] == (200, b"")


def test_scripts_of_the_pages_are_named_in_the_rule(shut):
    srv, _ = shut
    rule = srv.gate.rule
    for f in ("index.html", "clip.html"):
        assert all(h in rule for h in gate._hashes((HERE / "web" / f).read_text(encoding="utf-8")))
    assert "'unsafe-inline'" not in rule.split("script-src")[1].split(";")[0]


def test_the_page_of_copies(shut):
    srv, out = shut
    ok = {"X_Papershelf_Key": gate.key(out)}
    pid = json.loads((out / "data" / "library.js").read_text(encoding="utf-8").split("=", 1)[1][:-1])["papers"][0]["id"]
    say = lambda path, **d: json.loads(ask(srv, path, "POST", json.dumps(d).encode(), **ok)[1])
    say("/api/user", id=pid, change={"note": "about marmalade"})
    name = say("/api/care", do="copy")["copies"][0]["name"]
    say("/api/user", id=pid, change={"note": "about granite"})
    assert "error" not in say("/api/care", do="restore", name=name)
    assert json.loads((out / "user.json").read_text())[pid]["note"] == "about marmalade"
    assert json.loads(ask(srv, "/api/search?q=marmalade", **ok)[1]) and not json.loads(ask(srv, "/api/search?q=granite", **ok)[1])
    s, raw, _ = ask(srv, "/copies/" + name.replace(" ", "%20"), **ok)
    assert s == 200 and raw[:2] == b"PK"
    assert "error" in say("/api/care", do="restore", name="../key.txt") and "error" in say("/api/care", do="apply")


# ---------- the report ----------
def test_the_report_tells_nothing_private(shut):
    srv, out = shut
    (out / "papershelf.log").write_text('Library open at http://127.0.0.1:8765/\nTraceback (most recent call last):\n  File "C:\\Users\\Zebra\\AppData\\Local\\Programs\\Papershelf\\app\\papershelf\\server.py", line 12, in _spell\n    r = fn("secret plan")\n'
                                        '  File "C:\\Users\\Zebra\\Papershelf\\plugins\\zebra bank.py", line 3, in claim\nPermissionError: [WinError 32] used by another process: \'C:\\\\Users\\\\Zebra\\\\zebra secret plan.txt\'\nzebra said something\n', encoding="utf-8")
    page = {"gpu": "ANGLE (Intel, Intel(R) UHD Graphics)", "screen": "1920 x 1080", "errors": [{"kind": "TypeError", "say": "Cannot read properties of undefined (reading 'id')", "at": "http://127.0.0.1/app.js:12:3"},
                                                                                              {"kind": "Error", "say": "zebra secret plan", "at": "zebra plan.txt"}, {"kind": "zebra plan", "say": 7}, "zebra"]}
    t = report.build(out, page, {"took": 2.5, "read": 3, "file": "zebra secret plan.txt"})
    assert "zebra" not in t.lower() and "secret" not in t and "lighthouse" not in t and str(out) not in t and "Users" not in t
    assert "PermissionError [WinError 32] at another file < papershelf/server.py:12 _spell" in t
    assert "Cannot read properties of undefined (reading 'id') at app.js:12:3" in t and "Intel(R) UHD" in t and "1 files, 1 books" in t


# ---------- updates ----------
def program(to: Path, version: str, broken=False) -> Path:
    """The program with another number, as a new version would be."""
    shutil.copytree(HERE, to, ignore=shutil.ignore_patterns("__pycache__"))
    f = to / "__init__.py"
    f.write_text(f.read_text(encoding="utf-8").replace(f'"{papershelf.__version__}"', f'"{version}"') + ("\nraise RuntimeError('it does not start')\n" if broken else ""), encoding="utf-8")
    return to


def test_only_a_whole_and_newer_update_is_taken(tmp_path):
    good = update.pack(program(tmp_path / "new", "9.0.0"), tmp_path / "good.zip", "9.0.0")
    assert update.look(good)["version"] == "9.0.0"
    with pytest.raises(ValueError, match="already have"):
        update.look(update.pack(HERE, tmp_path / "same.zip"))
    with pytest.raises(ValueError, match="full installer"):
        update.look(update.pack(tmp_path / "new", tmp_path / "engine.zip", "9.0.0", papershelf.ENGINE + 1))
    with pytest.raises(ValueError, match="not an update"):
        update.look(update.pack(tmp_path / "new", tmp_path / "lie.zip", "9.0.1"))

    def change(name, extra=None, swap=None):
        with zipfile.ZipFile(good) as z, zipfile.ZipFile(tmp_path / name, "w") as t:
            about = json.loads(z.read("update.json"))
            for n in z.namelist():
                if n != "update.json":
                    t.writestr(n, swap[1] if swap and swap[0] == n else z.read(n))
            if extra:
                t.writestr(extra, b"x")
                about["files"][extra] = hashlib.sha256(b"x").hexdigest()
            t.writestr("update.json", json.dumps(about))
        return tmp_path / name
    for n in ("papershelf/../../evil.py", "evil.py", "/papershelf/evil.py", "papershelf/a:b.py", "papershelf/evil.py.", "python/python.exe"):
        with pytest.raises(ValueError, match="not an update"):
            update.look(change("bad.zip", n))
    with pytest.raises(ValueError, match="damaged"):
        update.look(change("bad.zip", swap=("papershelf/cli.py", b"import os")))
    (tmp_path / "text.zip").write_text("hello")
    with pytest.raises(ValueError, match="not an update"):
        update.look(tmp_path / "text.zip")


@pytest.mark.parametrize("broken", [False, True])
def test_the_change_and_the_way_back(tmp_path, broken):
    """A real program in a folder like the one of the installer, open, changed to a newer one, or back when that one does not start."""
    out, app, files = tmp_path / "library", tmp_path / "Papershelf" / "app", tmp_path / "files"
    files.mkdir()
    (files / "a.txt").write_text("hello " * 50)
    program(app / "papershelf", papershelf.__version__)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "PYTHONPATH": str(app), "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}
    start = [sys.executable, "-m", "papershelf", "app", str(files), "-o", str(out), "--port", str(port), "--hidden"]
    from papershelf import swap

    def until(v, seconds=60):
        end = time.monotonic() + seconds
        while time.monotonic() < end and swap.version(port) != v:
            time.sleep(.2)
        return swap.version(port)
    first = subprocess.Popen(start, env=env, cwd=tmp_path, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert until(papershelf.__version__) == papershelf.__version__
        up = update.Updates(out)
        up.take(update.pack(program(tmp_path / "new", "9.0.0", broken), tmp_path / "u.zip", "9.0.0"))
        old = os.environ.get("PYTHONPATH"), os.environ.get("HOME")
        os.environ.update(PYTHONPATH=str(app), HOME=str(tmp_path))
        try:
            assert up.apply(port, lambda: subprocess.run([*start[:3], "quit", "--port", str(port)], env=env, timeout=60), root=app.parent, start=start, pid=first.pid) == "9.0.0"
        finally:
            for k, v in zip(("PYTHONPATH", "HOME"), old):
                os.environ.pop(k, None) if v is None else os.environ.update({k: v})
        result, end = app.parent / update.RESULT, time.monotonic() + 90
        while not result.exists() and time.monotonic() < end:
            time.sleep(.2)
        r = json.loads(result.read_text())
        want = papershelf.__version__ if broken else "9.0.0"
        assert r["ok"] is not broken and until(want) == want
        assert first.wait(20) == 0
        end = time.monotonic() + 20             # the old folder goes last, and a slow disk needs a moment
        while len(list(app.iterdir())) > 1 and time.monotonic() < end:
            time.sleep(.2)
        assert sorted(p.name for p in app.iterdir()) == ["papershelf"]
        assert any(c["kind"] == "before" for c in vault.copies(out))
    finally:
        subprocess.run([*start[:3], "quit", "--port", str(port)], env=env, timeout=60)
        if first.poll() is None:
            first.kill()


def test_the_button_takes_only_what_was_published(tmp_path, monkeypatch):
    import io
    good = update.pack(program(tmp_path / "new", "9.0.0"), tmp_path / "good.zip", "9.0.0").read_bytes()
    url = f"https://github.com/{update.REPO}/releases/download/v9.0.0/x.zip"
    asset = {"name": f"Papershelf-Update-9.0.0-parts{papershelf.ENGINE}.zip", "size": len(good), "digest": "sha256:" + hashlib.sha256(good).hexdigest(), "browser_download_url": url}
    release, asked, sent = {"tag_name": "v9.0.0", "body": "Faster.", "assets": [asset]}, [], [good]

    def web(q, timeout=0):
        asked.append(q.full_url)
        return io.BytesIO(json.dumps(release).encode() if q.full_url == update.LATEST else sent[0])
    monkeypatch.setattr(update.urllib.request, "urlopen", web)
    up = update.Updates(tmp_path)
    up.now_and_then()
    assert up.about()["found"] is None and not asked             # nothing is asked by itself
    assert up.ask()["found"]["small"]["size"] == len(good)
    assert up.fetch() == "Version 9.0.0 is here." and up.about()["ready"]["version"] == "9.0.0" and asked == [update.LATEST, url]
    up.ready, sent[0] = None, good[:-1] + b"x"
    with pytest.raises(ValueError, match="thrown away"):
        up.fetch()
    assert up.ready is None
    for bad in ({"browser_download_url": "https://evil.example/x.zip"}, {"digest": None}, {"name": f"Papershelf-Update-9.0.0-parts{papershelf.ENGINE + 1}.zip"}, {"size": 10 ** 9}):
        release["assets"] = [{**asset, **bad}]
        assert up.ask()["found"]["small"] is None                # the installer is offered instead
    release["tag_name"] = "v" + papershelf.__version__
    assert up.ask()["found"] is None


def test_a_closed_window_is_not_a_fault(shut, capfd):
    srv, out = shut
    import struct
    for _ in range(5):
        s = socket.create_connection(srv.server_address)
        s.sendall(f"GET /data/library.js HTTP/1.1\r\nHost: 127.0.0.1:{srv.server_address[1]}\r\nX-Papershelf-Key: {gate.key(out)}\r\n\r\n".encode())
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        s.close()
    time.sleep(.6)
    got = capfd.readouterr()
    assert "Traceback" not in got.err + got.out and ask(srv, "/api/where")[0] == 200


def test_an_answer_cut_short_does_not_stop_the_update():
    """The program that closes can break off in the middle of its last answer."""
    import socket
    from papershelf import swap
    s = socket.create_server(("127.0.0.1", 0))

    def cut():
        c, _ = s.accept()
        c.recv(2000)
        c.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 400\r\n\r\n{"version": "1')
        c.close()
    t = threading.Thread(target=cut, daemon=True)
    t.start()
    assert swap.version(s.getsockname()[1]) == ""
    t.join(5)
    s.close()
