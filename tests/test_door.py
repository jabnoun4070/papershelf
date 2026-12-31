"""An old program that hangs, a crash, and what is remembered of both."""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from papershelf import door, faults, report, swap

HANG = "import socket,time\ns=socket.create_server(('127.0.0.1',0))\nprint(s.getsockname()[1],flush=True)\ntime.sleep(120)"
SPEAK = """import http.server,json,sys
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        b=json.dumps({"library":"x","version":"1.0.0"}).encode(); self.send_response(200); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self,*a): pass
s=http.server.HTTPServer(("127.0.0.1",0),H); print(s.server_address[1],flush=True); s.serve_forever()"""


def program(code, *words):
    p = subprocess.Popen([sys.executable, "-c", code, *words], stdout=subprocess.PIPE, text=True)
    return p, int(p.stdout.readline())


def test_a_program_of_ours_that_hangs_is_closed():
    p, port = program(HANG, "papershelf")
    said = []
    try:
        pid = door.holder(port)
        assert door.alive(pid) and door.image(pid) and door.answer(port, .5) is None
        assert door.free(port, 1, said.append) and "did not end by itself" in said[0]
        assert not door.taken(port) and p.wait(10) is not None and not door.alive(pid)
    finally:
        p.kill()


def test_other_programs_are_left_alone():
    p, port = program(HANG, "somebody else")
    q, busy = program(SPEAK, "papershelf")
    try:
        assert not door.free(port, 1) and p.poll() is None           # silent, but not ours
        assert not door.free(busy, 1) and q.poll() is None and door.answer(busy)["version"] == "1.0.0"      # ours, and it answers
        assert not door.ours(os.getpid())
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            assert door.free(s.getsockname()[1], 1)
    finally:
        p.kill(), q.kill()


def test_the_update_ends_an_old_program_that_only_became_silent():
    p, port = program(HANG)
    try:
        t = time.monotonic()
        assert swap.closed(port, p.pid, 30, 1.5) and time.monotonic() - t < 25
        assert p.wait(10) is not None
    finally:
        p.kill()


def test_the_new_version_is_found_at_the_next_door_too():
    p, port = program(SPEAK)
    try:
        assert swap.anywhere(port, "1.0.0", "x") and not swap.anywhere(port, "2.0.0", "x") and not swap.anywhere(port, "1.0.0", "another library")
        if port > 1025:
            assert swap.anywhere(port - 1, "1.0.0", "x")
    finally:
        p.kill()


@pytest.fixture
def memory(tmp_path, monkeypatch):
    monkeypatch.setenv(faults.PLACE, str(tmp_path))
    faults._last.clear()
    return tmp_path


def test_faults_are_remembered_and_the_report_holds_no_words(memory):
    for _ in range(3):
        try:
            {}["the secret name"]
        except KeyError:
            faults.caught("server")
    rows = faults.rows(memory)
    assert len(rows) == 1 and rows[0]["kind"] == "KeyError" and rows[0]["where"] == "server" and rows[0]["code"]
    faults.keep("tray", ValueError("C:/private/letter.pdf"))
    with open(memory / faults.FILE, "a") as f:
        f.write('{"at": 1, "kin')                                   # cut by a crash
    assert [r["kind"] for r in faults.told(memory)] == ["ValueError", "KeyError"]
    said = "\n".join(report.faults(memory))
    assert "KeyError" in said and "secret" not in said and "letter" not in said


def test_a_program_that_was_cut_is_noticed(memory):
    code = "import sys,ctypes; from papershelf import faults; faults.start(sys.argv[1]); faults.note(sys.argv[1], 5, ['Rebuilding a page']); ctypes.string_at(0)"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    p = subprocess.run([sys.executable, "-c", code, str(memory)], capture_output=True, env=env)
    assert p.returncode
    q = subprocess.run([sys.executable, "-c", "import sys,json; from papershelf import faults; print(json.dumps(faults.start(sys.argv[1]))); faults.close(sys.argv[1])", str(memory)], capture_output=True, text=True, env=env)
    cut = json.loads(q.stdout)
    assert cut["doing"] == ["Rebuilding a page"] and cut["crash"]
    last = faults.told(memory)[0]
    assert last["kind"] == "Crash" and not (memory / faults.RUN).exists()
    q = subprocess.run([sys.executable, "-c", "import sys,json; from papershelf import faults; print(json.dumps(faults.start(sys.argv[1])))", str(memory)], capture_output=True, text=True, env=env)
    assert json.loads(q.stdout) is None                              # the last one was closed as it should
