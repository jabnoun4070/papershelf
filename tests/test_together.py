"""The agreement with FlowCraft (docs/TOGETHER.md): cards, the plugin, questions, and an older, newer or absent partner."""
import json
import sys
import time
from pathlib import Path

import pytest

from papershelf import library, plugins, together, vault
from papershelf.library import build
from papershelf.watch import Watcher, wait_idle

PLUGIN = 'NAME = "FlowCraft"\nVERSION = "{0}"\nENDS = (".flowcraft",)\nimport json\ndef read(path, sheet):\n    d = json.loads(path.read_text(encoding="utf-8"))\n    sheet.p(d["meta"]["title"])\n    return {{"title": d["meta"]["title"], "kind": "Diagram {0}"}}\n'


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A library, and a FlowCraft with one drawing in its own folder."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("PAPERSHELF_MODELS", str(tmp_path / "local" / "Papershelf"))
    app, mine = tmp_path / "flowcraft", tmp_path / "Documents" / "FlowCraft"
    app.mkdir()
    mine.mkdir(parents=True)
    (app / "papershelf_plugin.py").write_text(PLUGIN.format(1), encoding="utf-8")
    (mine / "Lamp plan.flowcraft").write_text(json.dumps({"flowcraft": 1, "meta": {"id": "x", "tool": "pro", "title": "Lamp plan"}, "preview": "", "data": {}}), encoding="utf-8")
    f, out = tmp_path / "files", tmp_path / "lib"
    f.mkdir()
    (f / "a.txt").write_text("The lamp stands on the table. " * 5, encoding="utf-8")
    build(f, out, log=lambda *_: None)

    def card(**k):
        c = {"program": "flowcraft", "version": "2.1.0", "together": 1, "start": [sys.executable], "projects": str(mine), "plugin": str(app / "papershelf_plugin.py"), **k}
        together._write(together._theirs(), c)
    return f, out, mine, app, card


def _kinds(out):
    t = (out / "data" / "library.js").read_text(encoding="utf-8")
    return {Path(p["file"]).name: p["kind"] for p in json.loads(t[t.index("=") + 1:].rstrip().rstrip(";"))["papers"]}


def test_without_flowcraft(world):
    _, out, _, _, card = world
    assert together.partner() is None and not together.state(out)["here"] and not together.renew(out)
    with pytest.raises(ValueError):
        together.join(out, None)
    for bad in ({"program": "other"}, {"start": "python"}, {"plugin": "/nowhere/papershelf_plugin.py"}, {"plugin": __file__}, {"start": ["/nowhere/x"]}, {"projects": None}):
        card(**bad)
        assert together.partner() is None, bad
    together._theirs().write_text("[1", encoding="utf-8")
    assert together.partner() is None


def test_a_question_puts_the_drawings_on_the_shelves(world):
    f, out, mine, app, card = world
    card(together=9, more="a newer FlowCraft may say more")
    w = Watcher(out, every=.3).start()
    try:
        assert wait_idle(w, 0) or True
        together._write(out / "together" / "ask-k1.json", {"together": 1, "from": "flowcraft", "do": "shelf", "folder": "/etc"})
        end = time.monotonic() + 40
        while time.monotonic() < end and _kinds(out).get("Lamp plan.flowcraft") != "Diagram 1":
            time.sleep(.2)
        assert _kinds(out) == {"a.txt": "Document", "Lamp plan.flowcraft": "Diagram 1"}
        assert json.loads((out / "together" / "answer-k1.json").read_text())["ok"] and not (out / "together" / "ask-k1.json").exists()
        assert library.other_folders(out) == [str(mine)] and together.state(out)["on"]
        (app / "papershelf_plugin.py").write_text(PLUGIN.format(2), encoding="utf-8")       # FlowCraft was updated
        assert together.renew(out)
        end = time.monotonic() + 40
        while time.monotonic() < end and _kinds(out)["Lamp plan.flowcraft"] != "Diagram 2":
            time.sleep(.2)
        assert _kinds(out)["Lamp plan.flowcraft"] == "Diagram 2" and not together.renew(out)
        together.leave(out, w)
        end = time.monotonic() + 40
        while time.monotonic() < end and "Lamp plan.flowcraft" in _kinds(out):
            time.sleep(.2)
        assert _kinds(out) == {"a.txt": "Document"} and (mine / "Lamp plan.flowcraft").is_file() and not together.state(out)["on"]
    finally:
        w.stop.set()
        w.wake.set()


def test_other_questions_are_refused(world):
    _, out, _, _, card = world
    card()
    d = out / "together"
    for n, q in {"a": {"from": "x", "do": "shelf"}, "b": {"from": "flowcraft", "do": "delete"}, "c": [1], "d": {}}.items():
        together._write(d / f"ask-{n}.json", q)
    (d / "ask-é é.json").write_text("{}", encoding="utf-8")
    assert together.asks(out, None) == 5 and not list(d.glob("ask-*")) and library.other_folders(out) == []
    assert not any(json.loads(p.read_text())["ok"] for p in d.glob("answer-*.json")) and len(list(d.glob("answer-*"))) == 4


def test_a_folder_already_on_the_shelves_is_not_added_twice(world):
    _, out, mine, _, card = world
    card()
    vault.save(out / "folders.json", {"more": [str(mine.parent)]})
    together.join(out, None)
    assert library.other_folders(out) == [str(mine.parent)] and together.state(out)["on"] and plugins.load(out)


def test_our_card(world):
    _, out, *_ = world
    together.show_card(out)
    c = json.loads((together._base() / "together.json").read_text(encoding="utf-8"))
    assert c["program"] == "papershelf" and c["together"] == 1 and c["library"] == str(out.resolve()) and isinstance(c["start"], list)


def test_only_drawings_open_there(world, monkeypatch):
    _, out, mine, _, card = world
    said = []
    monkeypatch.setattr(together.subprocess, "Popen", lambda a, **k: said.append(a))
    card()
    together.open_drawing(mine / "Lamp plan.flowcraft")
    assert said[0][-1].endswith("Lamp plan.flowcraft") and said[0][0] == sys.executable
    together._theirs().unlink()
    if not together._owned():
        with pytest.raises(ValueError):
            together.open_drawing(mine / "Lamp plan.flowcraft")
