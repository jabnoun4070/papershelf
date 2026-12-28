"""Figures for exams: FlowCraft's maker is borrowed after a yes, figures stand in texts and sheets, and Warqa understands when something is to be drawn."""
import base64
import io
import json
import re
import sys

import pytest
from PIL import Image

from papershelf import drafts, sheet, together, vault, wishes
from papershelf.library import build
from papershelf.metadata import fold


def png(w=300, h=150):
    b = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("PAPERSHELF_MODELS", str(tmp_path / "local" / "Papershelf"))
    monkeypatch.setenv("HOME", str(tmp_path / "local"))
    app, f, out = tmp_path / "flowcraft", tmp_path / "files", tmp_path / "lib"
    app.mkdir()
    f.mkdir()
    (f / "a.txt").write_text("A course about circuits.", encoding="utf-8")
    (app / "papershelf_plugin.py").write_text("NAME='x'", encoding="utf-8")
    (app / "start.py").write_text("import sys, json; open(sys.argv[0] + '.out', 'w', encoding='utf-8').write(json.dumps(sys.argv[1:]))", encoding="utf-8")
    (app / "flowcraft-exam.js").write_text("export const VERSION = 1;", encoding="utf-8")
    build(f, out, use_ocr=False, jobs=1, log=lambda *_: None)

    def card(**k):
        together._write(together._theirs(), {"program": "flowcraft", "version": "2.5.0", "together": 2, "does": ["figure", "exam"], "start": [sys.executable, str(app / "start.py")], "projects": str(tmp_path / "d"), "plugin": str(app / "papershelf_plugin.py"), "maker": str(app / "flowcraft-exam.js"), **k})
    card()
    return type("W", (), {"out": out, "app": app, "card": staticmethod(card)})


def test_the_maker_comes_only_after_a_yes_and_is_renewed(world):
    out = world.out
    assert together.state(out)["maker"] == "ask" and not together.maker(out).exists()
    together.renew(out)
    assert not together.maker(out).exists()     # nothing is taken by itself
    assert together.lend(out) and together.state(out)["maker"] == "on" and not together.lend(out)
    (world.app / "flowcraft-exam.js").write_text("export const VERSION = 2;", encoding="utf-8")
    together.renew(out)
    assert "VERSION = 2" in together.maker(out).read_text(encoding="utf-8")
    together._theirs().unlink()                 # FlowCraft was removed: what was taken still draws
    assert together.state(out) == {**together.state(out), "here": False, "maker": "on"}


def test_a_card_cannot_name_another_file(world, tmp_path):
    bad = tmp_path / "other.js"
    bad.write_text("x", encoding="utf-8")
    world.card(maker=str(bad))
    assert together.state(world.out)["maker"] == ""
    with pytest.raises(ValueError, match="2.5"):
        together.lend(world.out)


def test_a_figure_in_a_text_keeps_its_words(world):
    out = world.out
    ref = together.exam_keep(out, {"text": "kind: tree\nbst: 2 1 3", "lang": "fr", "title": "Arbre", "w": 100, "png": png()})
    assert re.fullmatch(r"exam:[0-9a-f]{12}", ref)
    p = together.picture(out, ref)
    assert p["png"][:4] == b"\x89PNG" and (p["w"], p["h"]) == (75, 37.5) and p["title"] == "Arbre"
    assert together.exam_keep(out, {"id": ref[5:], "text": "kind: tree\nbst: 5", "w": 50, "png": png(10, 10)}) == ref
    assert vault.load(together.exam_file(out, ref[5:]), {})["text"].endswith("bst: 5")
    x = drafts.show({"text": f"Un arbre.\n\n![Arbre]({ref})", "title": "T"}, out)
    assert ref in json.dumps(x, default=str) or "Arbre" in json.dumps(x, default=str)
    d = drafts.doc({"text": f"Un arbre.\n\n![Arbre]({ref})", "title": "T"}, out=out)
    assert d is not None
    for d in ({"text": "", "png": png()}, {"text": "x", "png": "data:text/html;base64,AAAA"}, {"text": "x", "png": "data:image/png;base64,AAAA"}):
        with pytest.raises((ValueError, OSError)):
            together.exam_keep(out, d)
    with pytest.raises(ValueError):
        together.picture(out, "exam:000000000000")


def test_the_answers_of_a_figure_are_printed_for_the_teacher(world):
    out = world.out
    sid = sheet.save(out, {"head": {}, "look": {}, "items": [{"text": "Voir la figure.", "figures": [{"src": png(), "w": 100, "h": 50, "wide": .3, "exam": "kind: logic\nS = A.B", "key": {"src": png(), "w": 200, "h": 300}}]}]})
    k = sheet.key(out, sid)
    assert k["versions"][0]["items"][0]["figures"][0]["h"] == 300
    b = sheet._version(sheet.load(out, sid)["items"][0], {}, 0, None, False)
    assert b["figures"][0]["exam"] == "kind: logic\nS = A.B"


def test_flowcraft_gets_the_text(world):
    import time
    together.send_exam(world.out, {"text": "kind: automaton\naccept: ends with ab", "answers": True, "title": "A"})
    p = world.app / "start.py.out"
    for _ in range(80):
        if p.is_file() and p.read_text(encoding="utf-8"):
            break
        time.sleep(.1)
    a = json.loads(p.read_text(encoding="utf-8"))
    d = json.loads(open(a[0], encoding="utf-8").read())
    assert d["papershelf"] == "exam" and d["answers"] is True and d["text"].endswith("ends with ab")
    world.card(does=["figure"])
    with pytest.raises(ValueError, match="2.5"):
        together.send_exam(world.out, {"text": "kind: logic\nS = A"})


def wish(t):
    return wishes.understand(t, " ".join(re.sub(r"[^\w\s]+", " ", fold(t)).split())) or {}


@pytest.mark.parametrize("say", ["Draw a circuit with a 12 V battery and two lamps", "dessine-moi un automate qui accepte les mots qui finissent par ab", "ارسم دارة كهربائية فيها بطارية ومصباح", "ارسم آليا يقبل الكلمات التي تنتهي بـ ab", "make me an AVL tree of 10 20 30",
                                 "Construire l'arbre binaire de recherche de 5 3 8", "fais un circuit avec une pile", "draw a directed graph A->B, B->C", "dessine le schéma logique de S = A.B"])
def test_she_understands_that_something_is_to_be_drawn(say):
    assert wish(say).get("to", "").startswith("figure?ask=")


@pytest.mark.parametrize("say", ["draw a conclusion from this paper", "make a quiz from the course on trees", "write an email about the circuit", "find the course on automata", "fais un résumé du cours sur les graphes", "what is a binary tree", "translate this circuit text to French", "make a reminder to buy a circuit"])
def test_other_wishes_stay_what_they_are(say):
    assert not wish(say).get("to", "").startswith("figure")
