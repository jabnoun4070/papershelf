"""Notebooks: the closed room, a Python of the computer, and what a code would do. All code here is invented."""
import functools
import hashlib
import http.client
import http.server
import io
import json
import re
import sys
import tarfile
import threading
import time
from pathlib import Path

import pytest

from papershelf import gate, lab, library, server, vault

WEB = Path(lab.__file__).parent / "web"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERSHELF_MODELS", str(tmp_path / "home"))


@pytest.fixture
def out(tmp_path):
    o = tmp_path / "lib"
    o.mkdir()
    return o


# ---------- the kernel ----------
@pytest.fixture
def cell(out):
    room = lab.Lab(out)
    i = lab.save(out, {"title": "Tides", "cells": []})["id"]
    k = room.kernel(i, sys.executable)

    def run(code, most=40):
        k.run(code, 1)
        end = time.monotonic() + most
        while k.news(0)["busy"]:
            assert time.monotonic() < end, "the cell did not end"
            time.sleep(.02)
        return k.news(0)["rows"]
    run.room, run.id, run.k = room, i, k
    yield run
    room.close()


def said(rows, k="out"):
    return "".join(r[k] for r in rows if k in r)


def test_a_cell_keeps_its_variables(cell):
    assert said(cell("x = 3\nprint('é ✓ مرحبا')")) == "é ✓ مرحبا\n"
    r = cell("print('first')\nx + 1")
    assert [k for q in r for k in q if k in ("out", "text")] == ["out", "text"] and said(r, "text") == "4"
    assert said(cell("x;"), "text") == "", "a semicolon keeps the value quiet"
    assert "from the shell" in said(cell("import os\nos.system('echo from the shell');"))


def test_errors_name_the_line(cell):
    r = cell("a = 1\n1/0")
    e = next(q for q in r if "error" in q)
    assert "line 2" in e["error"] and "ZeroDivisionError" in e["error"] and "lab_helper" not in e["error"]
    assert next(q for q in cell("import zorblax") if "error" in q)["missing"] == "zorblax"
    assert "SyntaxError" in next(q for q in cell("def f(:\n") if "error" in q)["error"]
    assert "input()" in next(q for q in cell("input('x')") if "error" in q)["error"]
    assert said(cell("1 + 1"), "text") == "2", "it goes on after an error"


def test_new_files_are_named(cell):
    r = cell("open('tide.csv', 'w').write('a,b\\n1,2\\n');")
    assert r[-1]["files"] == [{"name": "tide.csv", "size": 8 if sys.platform != "win32" else 10}]
    assert cell.room.file(cell.id, "tide.csv").is_file()
    for bad in ("../../code.json", "/etc/passwd", "nothing.txt"):
        with pytest.raises(ValueError):
            cell.room.file(cell.id, bad)


def test_much_text_is_cut(cell):
    r = cell("for _ in range(20000): print('x' * 60)")
    assert 390_000 < len(said(r)) < 500_000 and "more was printed" in said(r, "err")


def test_stop_ends_what_runs(cell):
    cell("y = 1")
    cell.k.run("while True: pass", 2)
    with pytest.raises(ValueError, match="still running"):
        cell.k.run("1", 3)
    p = cell.k.proc
    cell.room.stop(cell.id)
    assert p.poll() is not None
    time.sleep(.2)
    assert not cell.k.news(0)["busy"]
    k = cell.room.kernel(cell.id, sys.executable)
    assert k is not cell.k


def test_the_surroundings_stay_out(monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "/somewhere")
    monkeypatch.setenv("PAPERSHELF_KEY", "secret")
    e = lab._env()
    assert "PYTHONPATH" not in e and "PAPERSHELF_KEY" not in e and e["MPLBACKEND"] == "Agg"


def test_finds_a_python(out):
    rows = lab.pythons(out, extra=sys.executable)
    assert rows and all(re.match(r"3\.\d+\.\d+$", r["version"]) for r in rows)
    assert lab.pythons(out) == rows, "the second time it is read, not asked"
    assert lab.pythons(out, extra="/no/python/here") == rows


# ---------- what a code would do ----------
@pytest.mark.parametrize("code, what, line", [
    ("import requests", "net", 1), ("import os\nos.remove('x')", "gone", 2), ("import shutil\nshutil.rmtree(p)", "gone", 2), ("from pathlib import Path\nPath('x').unlink()", "gone", 2),
    ("x = 1\n!rm -rf .", "runs", 2), ("import subprocess", "runs", 1), ("import os\nos.system('dir')", "runs", 2), ("exec(t)", "hidden", 1), ("import pickle\npickle.load(f)", "hidden", 2),
    ("import torch\ntorch.load('m.pt')", "hidden", 2), ("open('a', 'w')", "puts", 1), ("open(p, mode='ab')", "puts", 1), ("open('C:/Users/x/a.txt')", "away", 1), ("open('../a.txt')", "away", 1), ("pd.read_csv('https://x/y.csv')", "net", 1),
])
def test_scan_sees(code, what, line):
    got = lab.scan(code)
    assert what in got and got[what][0][0] == line, got


@pytest.mark.parametrize("code", ["l.remove(3)", "s.replace('a', 'b')", "d.copy()", "open('a.txt')", "import pandas as pd\npd.read_csv('a.csv')", "print('delete me')", "import urllib.parse", "x = 'http://a.b'", "%matplotlib inline\nx = 1"])
def test_scan_is_quiet(code):
    assert lab.scan(code) == {}


def test_scan_does_not_run_and_does_not_break(tmp_path):
    f = tmp_path / "made"
    lab.scan(f"open({str(f)!r}, 'w')")
    assert not f.exists()
    assert "unread" in lab.scan("def f(:") and "unread" in lab.scan("print 'old'")
    lab.scan("(" * 5000)


# ---------- notebooks ----------
NB = {"cells": [{"cell_type": "markdown", "source": ["# Tide\n", "words"]}, {"cell_type": "code", "source": "x = 1\nx", "outputs": []}], "metadata": {"kernelspec": {"language": "python"}}, "nbformat": 4, "nbformat_minor": 4}


def test_begin(tmp_path):
    f = tmp_path / "a"
    f.write_text(json.dumps(NB))
    assert lab.begin(f, "tide.ipynb") == {"title": "tide", "cells": [{"k": "text", "src": "# Tide\nwords"}, {"k": "code", "src": "x = 1\nx"}]}
    f.write_text(json.dumps({**NB, "metadata": {"kernelspec": {"language": "R"}}}))
    with pytest.raises(ValueError, match="Only Python"):
        lab.begin(f, "tide.ipynb")
    for bad in ("{", "[]", '{"cells": 3}', '{"cells": [3]}', '{"cells": [], "metadata": []}'):
        f.write_text(bad)
        with pytest.raises(ValueError):
            lab.begin(f, "tide.ipynb")
    f.write_text("# %%\nx = 1\n\n# %% [markdown]\n# Words\n\n# %%\nx\n")
    assert lab.begin(f, "a.py")["cells"] == [{"k": "code", "src": "x = 1"}, {"k": "text", "src": "Words"}, {"k": "code", "src": "x"}]
    f.write_text("Say this:\n\n```python\nprint(1)\n```\n\nand that.")
    assert [c["k"] for c in lab.begin(f, "a.md")["cells"]] == ["text", "code", "text"]


def test_kept_and_dropped(out):
    i = lab.save(out, {"title": " A  b ", "cells": [{"k": "code", "src": "x"}, 7, {"k": "odd", "src": 3}], "strange": True, "from": "b.ipynb"})["id"]
    d = lab.load(out, i)
    assert d["title"] == "A b" and d["strange"] and d["cells"] == [{"k": "code", "src": "x"}, {"k": "code", "src": "3"}]
    lab.save(out, {"id": i, "cells": [{"k": "text", "src": "w"}]})
    assert lab.load(out, i)["title"] == "A b" and lab.load(out, i)["strange"], "saving a cell does not forget that the code came from elsewhere"
    lab.drop(out, i)
    assert lab.everything(out) == []
    for bad in ("", "../x", "zzzzzzzz", "00000000"):
        with pytest.raises(ValueError):
            lab.load(out, bad)
    with pytest.raises(ValueError, match="too large"):
        lab.save(out, {"cells": [{"k": "code", "src": "x" * (lab.MOST + 1)}]})


PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="


def test_files_of_it(out):
    from papershelf import spells
    made(out)
    d = {"title": "Tide: a/b", "cells": [{"k": "text", "src": "# Head\n\nSome **words**."}, {"k": "code", "src": "x = 1\nx"}]}
    outs = [[], [{"out": "hello\n"}, {"text": "1"}, {"png": PNG}, {"table": {"head": ["", "a"], "rows": [[0, 1.5], [1, None]], "n": 2, "wide": 1}}, {"latex": r"\frac{1}{2}"}, {"error": "Traceback\nE: x", "name": "E", "says": "x"}]]
    room = spells.Room(out)
    for to in ("ipynb", "py", "pdf", "docx", "html"):
        p = lab.make(room, d, outs, to, own=True)
        assert p.suffix == "." + to and p.stat().st_size > 40
    nb = json.loads(lab.ipynb(d, outs))
    assert [o["output_type"] for o in nb["cells"][1]["outputs"]] == ["stream", "display_data", "display_data", "display_data", "error"]
    assert "x = 1" not in lab.report(d, outs, code=False).prose()
    with pytest.raises(ValueError):
        lab.make(room, d, outs, "exe")


def test_help_from_the_mind():
    class S:
        def whole(self, m, n, heat, **k):
            self.asked = m[0]["content"]
            return "Here:\n```python\nx = 2\n```\nDone."
    s = S()
    assert lab.help_with(s, "fix", "x = {code}", "E {lang}") == "x = 2" and "x = {code}" in s.asked
    assert "Arabic" in (lab.help_with(s, "explain", "x", "e", "ar"), s.asked)[1]
    with pytest.raises(ValueError):
        lab.help_with(s, "sing", "", "")


# ---------- the closed room ----------
@pytest.fixture
def makers(tmp_path, monkeypatch):
    """The two places the room comes from, with small stand-ins."""
    d = tmp_path / "net"
    d.mkdir()
    wheels = {f"{n}-1.whl": f"wheel of {n}".encode() for n in ("numpy", "pandas", "matplotlib", "scipy")}
    lock = {"packages": {n: {"name": n, "version": "1", "file_name": f"{n}-1.whl", "sha256": hashlib.sha256(wheels[f"{n}-1.whl"]).hexdigest(), "depends": [] if n == "numpy" else ["numpy"], "imports": [n]} for n in ("numpy", "pandas", "matplotlib", "scipy")}}
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:gz") as z:
        for n in [*lab.NEED, "LICENSE", "../../evil.js"]:
            t = json.dumps(lock).encode() if n.endswith("lock.json") else b"part"
            i = tarfile.TarInfo("package/" + n)
            i.size = len(t)
            z.addfile(i, io.BytesIO(t))
    (d / "core.tgz").write_bytes(b.getvalue())
    for n, t in wheels.items():
        (d / n).write_bytes(t)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(type("Q", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None}), directory=str(d)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    import base64
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    monkeypatch.setattr(lab, "CORE", (url + "core.tgz", len(b.getvalue()), base64.b64encode(hashlib.sha512(b.getvalue()).digest()).decode()))
    monkeypatch.setattr(lab, "WHEELS", url)
    yield d
    srv.shutdown()


def test_the_room_is_fetched_and_checked(makers):
    assert not lab.ready()
    assert lab.bring([], lambda *a: None) == "The room is ready." and lab.ready()
    have = {p.name for p in lab.room().iterdir()}
    assert "scipy-1.whl" not in have and "numpy-1.whl" in have and "evil.js" not in have and not (lab.room().parent.parent / "evil.js").exists()
    lab.bring(["scipy", "no such thing"], lambda *a: None)
    assert (lab.room() / "scipy-1.whl").is_file()
    (lab.room() / "scipy-1.whl").unlink()
    (makers / "scipy-1.whl").write_bytes(b"something else")
    with pytest.raises((ValueError, OSError)):
        lab.bring(["scipy"], lambda *a: None)
    assert not (lab.room() / "scipy-1.whl").exists(), "a changed package never stays"


def made(out):
    f = out.parent / "files"
    f.mkdir()
    (f / "tide.txt").write_text("A tide comes twice a day. The lamp of the harbour shows it.")
    library.build(f, out, use_ocr=False, log=lambda *_: None)


@pytest.fixture
def site(out):
    made(out)
    srv = server.make_server(out, 0, key="ab" * 32)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def ask(path, body=None, host=None, **heads):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=20)
        c.request("POST" if body is not None else "GET", path, json.dumps(body) if body is not None else None, {"Host": host or f"127.0.0.1:{srv.server_address[1]}", **({"Content-Type": "application/json"} if body is not None else {}), **heads})
        r = c.getresponse()
        return r.status, dict(r.getheaders()), r.read()
    yield ask
    srv.shutdown()
    srv.server_close()


def test_only_its_own_files_leave_without_a_key(site, makers):
    lab.bring([], lambda *a: None)
    s, h, b = site("/room/numpy-1.whl")
    assert s == 200 and b == b"wheel of numpy" and h["Access-Control-Allow-Origin"] == "*"
    for bad in ("/room/LICENSE", "/room/../code.json", "/room/..%2f..%2fcode.json", "/room/core.tgz", "/room/", "/room/x.whl"):
        assert site(bad)[0] in (401, 403, 404), bad
    assert site("/room/numpy-1.whl", host="evil.example")[0] == 404
    assert site("/api/code")[0] == 401, "the notebooks need the key"
    assert site("/api/code", {"do": "save", "cells": []})[0] in (401, 403)


def test_the_rules_of_the_room():
    g = gate.Gate(Path("."), "ab" * 32)
    r = g.closed({"Host": "127.0.0.1:8765"})
    d = {x.split()[0]: x.split()[1:] for x in r.split("; ")}
    assert d["sandbox"] == ["allow-scripts"], "without an origin of its own there is no key and no library"
    assert d["connect-src"] == ["http://127.0.0.1:8765/room/"] and d["default-src"] == ["'none'"] and d["form-action"] == ["'none'"]
    assert "'unsafe-inline'" not in r and "*" not in r
    assert ";" not in g.closed({"Host": "a; script-src *"}).split("connect-src ")[1].split(";")[0]
    js = (WEB / "lab.js").read_text(encoding="utf-8")
    assert re.search(r'sandbox: "allow-scripts"', js) and "allow-same-origin" not in js


# ---------- the doors of the page ----------
@pytest.fixture
def talk(out):
    made(out)
    srv = server.make_server(out, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def ask(body, path="/api/code"):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=30)
        c.request("POST" if body else "GET", path, json.dumps(body) if body else None, {"Content-Type": "application/json"})
        r = c.getresponse()
        return r.status, json.loads(r.read())
    yield ask
    srv.lab.close()
    srv.shutdown()
    srv.server_close()


def test_your_python_is_off_until_you_switch_it_on(talk, out):
    s, d = talk(None)
    assert s == 200 and not d["own"] and d["books"] == []
    i = talk({"do": "save", "title": "a", "cells": []})[1]["id"]
    s, d = talk({"do": "run", "id": i, "code": "1"})
    assert s == 400 and "switched off" in d["error"]
    vault.save(out / "pythons.json", {"rows": [{"exe": sys.executable, "version": "3", "place": "", "has": []}]})
    assert talk({"do": "set", "own": True, "exe": sys.executable})[1]["own"]
    assert talk({"do": "set", "exe": "/bin/sh"})[0] == 400, "only a Python that was found"
    assert talk({"do": "run", "id": i, "code": "6 * 7", "n": 1})[0] == 200
    end, r = time.monotonic() + 30, {"busy": True}
    while r["busy"] and time.monotonic() < end:
        r = talk({"do": "news", "id": i, "after": 0})[1]
        time.sleep(.05)
    assert any(x.get("text") == "42" for x in r["rows"])
    assert not talk({"do": "set", "own": False})[1]["own"]
    assert talk({"do": "news", "id": i})[1]["rows"][0]["gone"], "switching it off ends what runs"
    assert talk({"do": "nonsense"})[0] == 400 and talk({"do": "run"})[0] == 400 and talk({"do": "load", "id": "../../x"})[0] == 400


def test_words_are_only_words(talk):
    p = talk({"do": "words", "text": "# A\n\n<img src=x onerror=alert(1)> [x](javascript:alert(1)) <script>1</script>"})[1]["page"]
    assert "<script" not in p and "<img" not in p and "href" not in p
