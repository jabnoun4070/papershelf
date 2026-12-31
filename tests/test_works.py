"""Long work: all of it in one list, each of it can be stopped, and what a closing program cuts short goes on or is said."""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from papershelf import keeper, scholar, works


def until(f, s=8.0):
    end = time.monotonic() + s
    while not f():
        assert time.monotonic() < end, "it took too long"
        time.sleep(.02)


@pytest.fixture
def srv(tmp_path):
    return SimpleNamespace(updates=SimpleNamespace(out=tmp_path), study=keeper.Work(), till=keeper.Work("Reading the order books"), saver=SimpleNamespace(work=keeper.Work("Copying to the backup")), getter=SimpleNamespace(now="", at=[0, 0], end=False, stop=lambda: None), tray=SimpleNamespace(jobs=lambda: [], stops=set(), stop=lambda i: None))


ROWS = [{"n": str(n), "x": f"A. Bern, A long title about lamps and boats number {n}, 2020", "t": f"A long title about lamps and boats number {n}", "a": "Bern", "year": 2020} for n in range(1, 31)]


def slow(monkeypatch, wait=.02, seen=None):
    def check(out, r, memo):
        time.sleep(wait)
        if seen is not None:
            seen.append(r["n"])
        return {"state": "none"}
    monkeypatch.setattr(scholar, "check", check)


def test_a_work_is_stopped_and_says_so(srv):
    lib = keeper.Work()

    def count(step):
        for n in range(1000):
            step(n, 1000, "x")
            time.sleep(.01)
    srv.till.start(count)
    until(lambda: srv.till.state.get("done"))
    r = works.running(srv, lib, None)
    assert [(x["id"], x["what"], x["stop"], x["total"]) for x in r] == [("till", "Reading the order books", True, 1000)]
    with pytest.raises(ValueError, match="Reading the order books"):
        srv.till.start(count)
    works.stop(srv, lib, None, "till")
    until(lambda: not srv.till.state["busy"])
    assert srv.till.state["stopped"] and "Stopped" in srv.till.state["say"] and works.running(srv, lib, None) == []
    with pytest.raises(ValueError):
        works.stop(srv, lib, None, "till")


def test_a_check_of_references_goes_on_where_it_was(tmp_path, monkeypatch):
    where, about, seen = scholar.place(tmp_path, "a" * 12), {"id": "a" * 12, "title": "Lamps", "book": "a" * 12}, []
    slow(monkeypatch, seen=seen)
    w = keeper.Work()
    w.start(scholar.doctor, tmp_path, ROWS, where, about)
    until(lambda: w.state.get("done", 0) > 7)
    w.stop()
    until(lambda: not w.state["busy"])
    b = scholar.begun(tmp_path)[0]
    assert 6 < b["n"] < 30 and b["of"] == 30 and not b["going"] and not where.exists() and "are kept" in w.state["say"]
    time.sleep(.2)
    asked = len(seen)
    time.sleep(.2)
    assert len(seen) == asked < 30             # what still waited is not asked any more
    seen.clear()
    scholar.doctor(tmp_path, ROWS, where, about, lambda *a: None)
    d = json.loads(where.read_text(encoding="utf-8"))
    assert [r["n"] for r in d["rows"]] == [r["n"] for r in ROWS] and len(seen) == 30 - b["n"] and scholar.begun(tmp_path) == [] and d["on"] > 0


def test_closing_writes_down_what_was_cut_short(srv, tmp_path, monkeypatch):
    slow(monkeypatch)
    lib, about = keeper.Work(), {"id": "b" * 12, "title": "Lamps", "book": ""}

    def tidy(step):
        while True:
            step(1, 9)
            time.sleep(.01)
    def study(*a):
        return scholar.doctor(*a)
    srv.study.start(study, tmp_path, ROWS, scholar.place(tmp_path, "b" * 12), about)
    lib.start(tidy, about="page 3")
    until(lambda: srv.study.state.get("done", 0) > 6)
    works.pause(srv, lib, None)
    assert not lib.state["busy"] and not srv.study.state["busy"] and scholar.begun(tmp_path)[0]["going"]      # the check goes on by itself after the start
    assert works.left(tmp_path) == ([{"what": "Making a tidy copy", "about": "page 3"}], []) and works.left(tmp_path) == ([], [])


def test_the_server_tells_and_an_update_asks_first(tmp_path):
    from test_assistant import ask as asked

    from papershelf.library import build
    from papershelf.server import make_server
    (tmp_path / "f").mkdir()
    (tmp_path / "f" / "lamp.txt").write_text("The lease of the lamp shop ends in March. " * 20)
    build(tmp_path / "f", tmp_path / "lib", use_ocr=False, log=lambda *_: None)
    s = make_server(tmp_path / "lib", 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def ask(path, b=None):
        code, body, _ = asked(s, "/api/" + path, "POST", json.dumps(b)) if b else asked(s, "/api/" + path)
        assert code == 200, body
        return json.loads(body)
    go = threading.Event()

    def look_all(step):
        while not go.is_set():
            step(2, 5)
            time.sleep(.01)
    s.desk = SimpleNamespace(quit=lambda: None, notify=lambda *a: None)
    try:
        s.study.start(look_all)
        assert [r["what"] for r in ask("works")["rows"]] == ["Looking for people"]
        assert [r["id"] for r in ask("care", {"do": "apply"})["running"]] == ["study"] and s.study.state["busy"]      # nothing was stopped without a word
        ask("works", {"do": "stop", "id": "study"})
        until(lambda: not s.study.state["busy"])
        assert ask("works")["rows"] == []
    finally:
        go.set()
        s.shutdown()
        s.server_close()


def test_the_program_ends_although_questions_still_wait():
    """Python waits for every task in a pool before it ends. An update stood behind that for minutes."""
    code = "import concurrent.futures as c, time, threading\nfrom papershelf import cli\np = c.ThreadPoolExecutor(2)\n[p.submit(time.sleep, 3) for _ in range(20)]\ncli._leave()"
    t = time.monotonic()
    assert subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parent.parent, env={**os.environ}, timeout=25).returncode == 0 and time.monotonic() - t < 12


# ---------- one manager for all ----------
def test_a_second_task_waits_for_its_turn_and_each_has_its_own_end(srv):
    lib, go = keeper.Work(line=True), threading.Event()

    def first(step):
        while not go.is_set():
            step(1, 2, "busy")
            time.sleep(.01)
        return "one"

    def second(x, step):
        return "two " + x

    def third(step):
        raise ValueError("no")
    a, b = lib.start(first)["run"], lib.start(second, "lamps", about="Lamps")["run"]
    c, d = lib.start(third)["run"], lib.start(second, "tides")["run"]
    with pytest.raises(ValueError, match="already"):
        lib.start(second, "tides")
    assert lib.of(b)["waiting"] == 1 and "It waits for" in lib.of(b)["say"] and lib.of(d)["waiting"] == 3
    rows = works.running(srv, lib, None)
    assert [(r["id"], bool(r.get("waiting"))) for r in rows] == [("lib", False), (f"lib:{b}", True), (f"lib:{c}", True), (f"lib:{d}", True)]
    works.stop(srv, lib, None, f"lib:{d}")
    go.set()
    until(lambda: not lib.state["busy"])
    assert [lib.of(x)["say"] for x in (a, b, c, d)] == ["one", "two lamps", "no", "Stopped before it began."] and lib.of(d)["stopped"]


def test_what_the_program_does_by_itself_is_seen_and_stopped(srv, tmp_path):
    seen = []

    def quietly(x, step):
        for n in range(1000):
            step(n, 1000, x)
            seen.append(n)
            time.sleep(.01)
    works.aside(tmp_path, "Looking for new papers", quietly, "lamps", about="Lamps")
    works.aside(tmp_path, "Looking for new papers", quietly, "twice")             # the first one is not finished
    until(lambda: seen)
    r, = works.running(srv, keeper.Work(), None)
    assert r["own"] and r["say"] == "lamps" and r["stop"]
    works.stop(srv, keeper.Work(), None, r["id"])
    until(lambda: not works.running(srv, keeper.Work(), None))
    n = len(seen)
    time.sleep(.1)
    assert len(seen) == n < 1000


def test_a_cut_task_is_started_again(srv, tmp_path, monkeypatch):
    lib, go = keeper.Work(line=True), threading.Event()

    def rebuild(out, pid, page, step):
        while not go.is_set():
            step(0, 1)
            time.sleep(.01)
    rebuild.__module__ = "papershelf.studio"
    lib.start(rebuild, tmp_path, "a" * 12, 1, about="A page")
    lib.start(rebuild, tmp_path, "b" * 12, "all")
    assert works.pause(srv, lib, None) == []
    left, again = works.left(tmp_path)
    assert left == [] and [g["a"] for g in again] == [["a" * 12, 1], ["b" * 12, "all"]]
    did = []
    monkeypatch.setattr("papershelf.studio.rebuild", lambda out, pid, page, step: did.append((pid, page)))
    new = keeper.Work(line=True)
    srv.spirit = None
    works.go_on(srv, new, [*again, {"work": "lib", "name": "rmtree", "of": "studio", "a": ["x"]}])
    until(lambda: len(did) == 2 and not new.state["busy"])
    assert did == [("a" * 12, 1), ("b" * 12, "all")]


def test_quick_tasks_go_on_after_a_cut(tmp_path):
    from papershelf import tray
    t = tray.Tray(tmp_path)
    (tmp_path / "a.md").write_text("# Lamps\n\nA text about lamps.")
    j = t.start([{"file": t.point([str(tmp_path / "a.md")])[0]["file"]}], [{"do": "convert", "to": ["txt"]}])
    t.end_now()
    f = tmp_path / "quick" / "jobs" / j["id"] / "job.json"
    d = json.loads(f.read_text())
    f.write_text(json.dumps({**d, "state": "busy", "items": [], "done": 0}))
    u = tray.Tray(tmp_path)
    assert u.queue == [j["id"]]
    u.go_on()
    until(lambda: u.job(j["id"])["state"] == "done", 60)
    assert u.job(j["id"])["items"][0]["files"]
    f.write_text(json.dumps({**d, "state": "busy", "again": 2}))
    assert tray.Tray(tmp_path).queue == [] and json.loads(f.read_text())["state"] == "stopped"
    u.end_now()


# ---------- a helper beside the program ----------
def test_a_page_that_breaks_the_reader_does_not_break_the_library(tmp_path, monkeypatch):
    from papershelf import apart, faults
    monkeypatch.setenv(faults.PLACE, str(tmp_path))
    with apart.Helper() as h:
        assert h.call("cli:_break", "fine") == "fine"
        with pytest.raises(apart.Broke, match="left out"):
            h.call("cli:_break", "crash")
        assert h.call("cli:_break", "fine")                                       # the next one gets a new helper
        with pytest.raises(RuntimeError, match="ZeroDivisionError"):
            h.call("cli:_break", "fault")
        first = threading.Event()

        def step(*a):
            if first.is_set():
                raise works.Stopped
            first.set()
        t = time.monotonic()
        with pytest.raises(works.Stopped):                                        # also when the helper says nothing
            h.call("cli:_break", "sleep", step=step)
        assert time.monotonic() - t < 15
    kinds = [r["kind"] for r in faults.rows(tmp_path)]
    assert "Crash" in kinds and "ZeroDivisionError" in kinds


def test_two_writers_of_one_file_do_not_tear_it(tmp_path):
    from papershelf.library import write_json
    f, wrong = tmp_path / "job.json", []

    def go(n):
        try:
            for k in range(150):
                write_json(f, {"n": n, "k": k, "fill": "x" * (100 * n)})
        except OSError as e:
            wrong.append(e)
    l = [threading.Thread(target=go, args=(n,)) for n in range(1, 5)]
    [t.start() for t in l]
    [t.join() for t in l]
    assert not wrong and json.loads(f.read_text())["k"] == 149 and not list(tmp_path.glob("*.tmp"))
