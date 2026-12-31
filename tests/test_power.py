"""Papershelf works as hard as the computer allows, and the reader decides."""
import json
import os
import time
from pathlib import Path

import pytest

from papershelf import power
from papershelf.library import build
from papershelf.watch import Watcher, wait_idle

PLUG = {"has": True, "plugged": True, "left": 80}
OFF = {"has": True, "plugged": False, "left": 60}
DESK = {"has": False, "plugged": True, "left": None}


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A computer that can be invented."""
    monkeypatch.setattr(power, "file", lambda: tmp_path / "home" / "power.json")
    monkeypatch.setattr(power, "now", False)

    def make(cores=8, memory=24, free=14, battery=DESK, speed=40.0):
        monkeypatch.setattr(power, "cores", lambda: cores)
        monkeypatch.setattr(power, "memory", lambda: (memory, free))
        monkeypatch.setattr(power, "battery", lambda: battery)
        monkeypatch.setattr(power, "speed", lambda: speed)
        return power.plan()
    return make


def test_each_part_has_its_own_level(pc):
    p = pc()                                    # many cores and much memory, whatever the graphics chip is
    assert (p["reading"]["level"], p["reading"]["jobs"], p["mind"]["level"]) == ("balanced", 4, "balanced")      # half of the cores: “full” is hot, and only when the reader says so
    p = pc(cores=2, memory=4, free=1.5, speed=20)
    assert (p["reading"]["level"], p["reading"]["jobs"], p["mind"]["level"]) == ("light", 1, "light")
    p = pc(cores=16, memory=64, free=50, speed=90)
    assert (p["reading"]["jobs"], p["mind"]["level"], p["mind"]["threads"]) == (8, "full", 12)
    p = pc(cores=8, memory=16, speed=6)         # many slow cores
    assert (p["reading"]["level"], p["mind"]["level"]) == ("balanced", "light")
    assert pc(battery=OFF)["reading"]["jobs"] == 1
    assert pc(free=2.0)["reading"] == {"choice": "auto", "level": "balanced", "why": pc(free=2.0)["reading"]["why"], "jobs": 2 if not power._eyes() else 1, "tight": True, "side": 2 if not power._eyes() else 4}
    p = pc(cores=16, memory=32, free=20, battery=PLUG)["reading"]      # a laptop stays cool: a quarter of its cores
    assert (p["level"], p["jobs"], p["side"]) == ("balanced", 4, 1)


def test_the_choice_of_the_reader_wins(pc):
    pc()
    power.choose("reading", "light")
    p = pc()["reading"]
    assert (p["level"], p["jobs"], p["choice"], p["why"]) == ("light", 1, "light", "You chose this.")
    power.choose("reading", "auto")
    assert pc()["reading"]["jobs"] == 4
    for bad in (("reading", "fast"), ("disk", "light"), ("battery", "full"), (None, None)):
        with pytest.raises(ValueError):
            power.choose(*bad)
    power.file().write_text("{broken")
    assert pc()["reading"]["choice"] == "auto"


def test_long_work_waits_for_the_plug(pc):
    pc(battery=OFF)
    assert power.must_wait(30, False) and power.must_wait(1, True) and not power.must_wait(3, False)
    power.choose("battery", "go")
    assert not power.must_wait(30, False)
    power.choose("battery", "auto")
    pc(battery=PLUG)
    assert not power.must_wait(30, True)


def test_the_speed_is_measured_once(tmp_path, monkeypatch):
    monkeypatch.setattr(power, "file", lambda: tmp_path / "power.json")
    assert power.speed() is None and power.measure() > 1
    was = json.loads(power.file().read_text())["speed"]
    assert power.measure() == was["pages"]
    monkeypatch.setattr(power, "name", lambda: "another computer")
    assert power.speed() is None
    total, free = power.memory()
    assert 0 < free <= total and power.cores() >= 1 and set(power.battery()) == {"has", "plugged", "left"}


def crash(t):
    if t == "bad":
        os._exit(3)
    return f"read {t}"


def test_one_bad_file_does_not_take_the_others_with_it(pc):
    pc(cores=2, free=4)
    got = {t: (r, f) for t, r, f in power.read(["a", "bad", "b", "c", "d"], crash, False)}
    assert got.pop("bad") == (None, "BrokenProcessPool")
    assert got == {t: (f"read {t}", "") for t in "abcd"}
    assert power.READERS.pool is None


def test_the_readers_stay_for_the_next_file(pc):
    pc(cores=4)
    list(power.read(["a", "b"], crash, True))
    first = power.READERS.pool
    assert first is not None
    t = time.monotonic()
    assert [x[1] for x in power.read(["c"], crash, True)] == ["read c"] and time.monotonic() - t < 5
    power.READERS.close()
    assert power.READERS.pool is None


def test_new_files_wait_and_the_reader_can_say_no(pc, tmp_path):
    files, out = tmp_path / "files", tmp_path / "library"
    files.mkdir()
    (files / "first.txt").write_text("The first lamp. " * 20)
    pc(battery=OFF)
    build(files, out, use_ocr=False, log=lambda *_: None)
    w = Watcher(out, every=.3).start()
    try:
        time.sleep(1.5)
        for n in range(14):
            (files / f"lamp {n}.txt").write_text(f"The lamp {n} of the harbour. " * 20)
        end = time.monotonic() + 15
        while not w.state.get("waiting") and time.monotonic() < end:
            time.sleep(.1)
        assert w.state["waiting"] == 14 and not w.state["busy"]
        v = w.state["version"]
        power.now = True                        # "Read now"
        w.wake.set()
        assert wait_idle(w, v, 60)
        end = time.monotonic() + 40
        while time.monotonic() < end and (Path(out / "data" / "library.js").read_text(encoding="utf-8").count('"abstract"') < 15 or w.state["busy"]):
            time.sleep(.2)
        assert Path(out / "data" / "library.js").read_text(encoding="utf-8").count('"abstract"') == 15
        assert w.state["waiting"] == 0
    finally:
        w.stop.set()
        w.wake.set()
        power.READERS.close()
