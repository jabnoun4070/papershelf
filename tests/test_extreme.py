"""Files and input made to hurt: damaged, endless, hostile. The library must go on. Everything here is invented."""
import io
import re
import subprocess
import sys
import time
import zipfile

import pytest

from papershelf import chest, library, office, power, press, pulse, sniff, sorter
from papershelf.editions import _Page
from papershelf.search import Index


def stuck(task):
    """A reader that never ends, inside a pattern that keeps Python locked."""
    from pathlib import Path
    note = Path(task[0])
    if pulse.ended(note):
        return "ended"
    pulse.start(note, 1)
    try:
        if task[1]:
            re.match(r"(a+)+$", "a" * 60 + "b")
        return "read"
    finally:
        pulse.stop()


def test_a_reader_that_never_ends_is_ended(tmp_path):
    t = time.monotonic()
    got = {task[0]: r for task, r, _ in power.read([(str(tmp_path / "a"), False), (str(tmp_path / "b"), True), (str(tmp_path / "c"), False)], stuck, False, 1)}
    assert [got[str(tmp_path / k)] for k in "abc"] == ["read", "ended", "read"] and time.monotonic() - t < 40 and not list(tmp_path.iterdir())


def test_the_program_itself_is_never_ended(tmp_path):
    pulse.start(tmp_path / "x", 1)
    time.sleep(1.3)
    pulse.stop()
    assert not (tmp_path / "x").exists()


def test_damaged_archives(tmp_path):
    x = io.BytesIO()
    with zipfile.ZipFile(x, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("a.txt", "The lamp of the harbour. " * 400)
        z.writestr("b.txt", "The boat in the winter. " * 400)
        z.writestr("../../out.txt", "I got out of the box")
        z.writestr("/out.txt", "I got out of the box")
    b = bytearray(x.getvalue())
    at = b.index(b"a.txt") + 9
    b[at:at + 12] = b"\xff" * 12
    p = tmp_path / "bad.zip"
    p.write_bytes(bytes(b))
    got = [n for _, n in chest.unpack(p, tmp_path / "in" / "box")]
    assert got == ["b.txt"] and not (tmp_path / "out.txt").exists() and sorted(f.name for f in (tmp_path / "in" / "box").iterdir()) == [".done", "b.txt"]


def test_one_bad_file_does_not_stop_the_library(tmp_path, monkeypatch):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    (src / "good.txt").write_text("The lamp of the harbour shines over the water.", encoding="utf-8")
    (src / "odd.txt").write_text("This one breaks the look at its first letters.", encoding="utf-8")
    true = sniff.identify

    def look(p):
        if p.name == "odd.txt":
            raise RecursionError("too deep")
        return true(p)
    monkeypatch.setattr(library, "identify", look)
    library.build(src, out, use_ocr=False, jobs=1, log=lambda *_: None)
    with Index(out) as ix:
        assert ix.find("harbour")


def test_pages_and_mails_without_bottom():
    for reader in (_Page(), sorter._Page()):
        t = time.monotonic()
        reader.feed("<div>" * 60_000 + "the lamp" + "</div>" * 60_000)
        reader.close()
        assert time.monotonic() - t < 12


def test_what_a_hanging_program_started_ends_with_it(tmp_path):
    f = tmp_path / "alive"
    child = f"import time,pathlib\nfor n in range(80):\n    pathlib.Path({str(f)!r}).write_text(str(n)); time.sleep(.1)"
    with pytest.raises(subprocess.TimeoutExpired):
        office.run([sys.executable, "-c", f"import subprocess,sys; subprocess.run([sys.executable, '-c', {child!r}])"], 2)
    time.sleep(.4)
    was = f.read_text()
    time.sleep(.8)
    assert was and f.read_text() == was, "nothing goes on unseen"


def test_a_paragraph_without_end(tmp_path):
    t = time.monotonic()
    s = press.Sheet("Lamp", "Text")
    s.p("lamp " * 60_000)
    s.p("lamp" * 20_000)
    s.save(tmp_path / "a.pdf")
    assert time.monotonic() - t < 25 and (tmp_path / "a.pdf").stat().st_size > 10_000


@pytest.mark.parametrize("body", [b"null", b"5", b"[]", b'"x"', b"{", b"\xff\xfe", b"[" * 5000, b'{"do":[]}', b'{"do":"complete","ids":5,"id":{}}'])
def test_every_door_answers_nonsense(tmp_path_factory, body, served):
    call, doors = served
    for d in doors:
        st, b = call(d, body)
        assert st in (200, 400, 404, 409, 413, 500) and b[:1] in (b"{", b"["), (d, st, b[:80])


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    import http.client
    import threading
    from pathlib import Path

    from papershelf import server
    d = tmp_path_factory.mktemp("doors")
    (d / "src").mkdir()
    (d / "src" / "a.txt").write_text("The lamp of the harbour shines.", encoding="utf-8")
    library.build(d / "src", d / "out", use_ocr=False, jobs=1, log=lambda *_: None)
    srv = server.make_server(d / "out", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def call(path, body):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=20)
        c.request("POST", path, body, {"Content-Type": "application/json"})
        r = c.getresponse()
        return r.status, r.read()
    text = Path(server.__file__).read_text(encoding="utf-8")
    yield call, sorted(set(re.findall(r'"(/api/[a-z-]+)"', text)) - {"/api/quit"})
    srv.shutdown()


def test_a_book_left_empty_by_a_power_cut_comes_back(tmp_path):
    """Its last good copy is read instead."""
    from papershelf import library
    d = tmp_path / "books" / "abc"
    d.mkdir(parents=True)
    f = d / "source.json"
    library.write_json(f, {"id": "abc", "title": "The lamp"})
    (d / "source.json.last").write_bytes(f.read_bytes())
    f.write_bytes(b"\0" * 400)
    assert library.read_json(f, {})["title"] == "The lamp"
