"""Search by meaning: parts of a text as points, questions in three languages, and nothing when nothing fits. The model itself is replaced by a small list of ideas; where it is here, it is asked too."""
import re

import numpy as np
import pytest

from papershelf import apart, eyes, library, nearby, remind, spells, spirit

IDEAS = [r"duck|canard|بط", r"eat|menu|mange|food|يأكل|insects", r"nut|écrou|screw", r"loose|vibrat|shak", r"poem|verse|قصيد", r"river|water|fleuve|ماء", r"price|prix|ثمن", r"letter|lettre|رسالة"]
TEXTS = {"birds.txt": "The mallard duck lives on lakes.\n\n" + "Its food is made of insects, grass and small fish that it takes from the shallow lake in the morning. " * 3,
         "workshop.txt": "Handbook of the workshop.\n\n" + "A self-locking nut stays where it is, also under strong vibration of the machine. " * 4,
         "evening.txt": "Songs of the evening.\n\n" + "Each poem has four lines of verse about the night and the silence of the houses. " * 4}


def ideas(texts, ask=False):
    v = np.array([[1.0 if re.search(p, t, re.I) else 0 for p in IDEAS] + [.3] for t in texts], np.float32)
    v = np.concatenate([v, np.zeros((len(v), nearby.WIDE - v.shape[1]), np.float32)], 1)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


@pytest.fixture
def lib(tmp_path, monkeypatch):
    src, out = tmp_path / "files", tmp_path / "lib"
    src.mkdir()
    for n, t in TEXTS.items():
        (src / n).write_text(t, encoding="utf-8")
    for n in range(70):                         # other books, so that something can stand out
        (src / f"other {n}.txt").write_text(f"Page of the calendar {n}\n\n" + "The stones of the wall are grey and the gate is closed on Sunday afternoon. " * 3, encoding="utf-8")
    library.build(src, out, log=lambda *_: None)
    monkeypatch.setattr(nearby, "points", ideas)
    monkeypatch.setattr(nearby, "ready", lambda: True)
    for f in (nearby._ask, nearby._plain):
        f.cache_clear()
    nearby._KEPT.clear()
    yield out
    for f in (nearby._ask, nearby._plain):
        f.cache_clear()
    nearby._KEPT.clear()


def papers(out):
    return remind._script(out, "library.js")["papers"]


def test_other_words_and_other_languages_find_the_book(lib):
    P = papers(lib)
    of = {p["id"]: p["file"] for p in P}
    assert nearby.find(lib, "what is on the menu of a duck") == []      # nothing was read yet
    assert nearby.look(lib, P) == 73 and nearby.look(lib, P) == 0 and nearby.about(lib)["books"] == 73
    for q, f in (("what is on the menu of a duck", "birds.txt"), ("que mange le canard", "birds.txt"), ("ماذا يأكل البط", "birds.txt"), ("which screw does not shake loose", "workshop.txt")):
        r = nearby.rows(lib, q)
        assert of[r[0]["id"]] == f and r[0]["sense"] and any(len(x["body"]) > 40 for x in r if x["id"] == r[0]["id"]), q
    assert nearby.find(lib, "zzz qqq xxx") == []                        # nothing stands out: the library has nothing like it
    room = spells.Room(lib)
    assert spirit.books(lib, room, "que mange le canard")[0]["file"] == "birds.txt" and "insects" in " ".join(p["text"] for p in spirit.passages(lib, room, "que mange le canard"))


def test_a_private_book_and_one_that_is_gone_have_no_points(lib):
    P = papers(lib)
    nearby.look(lib, P)
    less = [{**p, "private": "a contract"} if p["file"] == "birds.txt" else p for p in P if p["file"] != "workshop.txt"]
    nearby.look(lib, less)
    with nearby.Near(lib) as N:
        here = {i for i, in N.db.execute("SELECT DISTINCT id FROM points")}
    assert here == {p["id"] for p in less if not p.get("private")} and not nearby.find(lib, "what does a duck eat")


def test_a_stop_keeps_what_was_done(lib):
    P, n = papers(lib), [0]

    def stop():
        n[0] += 1
        return n[0] > 30
    done = nearby.look(lib, P, stop=stop)
    assert 0 < done < 73 and len(nearby.waiting(lib, P)) == 73 - done


def test_a_long_book_is_read_evenly_and_references_are_left_out():
    line = lambda t: {"s": "", "p": 1, "l": [[0, 0, 0, 0, t]]}
    text = [{**line(f"Part number {n} of the long book speaks about stones and gates in words. " * 11), "p": n + 1} for n in range(300)] + [{**line("Ferch, S. A title that somebody else wrote long ago. " * 5), "p": 301, "r": 1}]
    got = nearby.parts({"title": "A long book", "keywords": [], "abstract": ""}, text)
    pages = [p for p, _, _ in got[1:]]
    assert len(got) == nearby.MOST + 1 and pages == sorted(pages) and pages[:10] == list(range(1, 11)) and pages[-1] == 300 and not any("Ferch" in t for _, _, t in got) and all(len(t) <= nearby.LONG for _, _, t in got)


def test_the_language_of_a_question():
    assert [nearby.tongue(q) for q in ("what do ducks eat", "que mangent les canards", "ماذا يأكل البط", "recette de couscous", "l'écrou autobloquant", "GTX 1650")] == ["en", "fr", "ar", "fr", "fr", "en"]


def test_without_the_part_everything_goes_on(lib, monkeypatch):
    monkeypatch.setattr(nearby, "ready", lambda: False)
    assert nearby.rows(lib, "duck") == [] and spirit.books(lib, spells.Room(lib), "duck")[0]["file"] == "birds.txt"
    monkeypatch.setattr(nearby, "rows", lambda *a: 1 / 0)
    assert spirit.passages(lib, spells.Room(lib), "duck")


@pytest.mark.skipif(not nearby.ready(), reason="the model is not here")
def test_the_model_itself():
    p = nearby._pieces()
    assert p.encode("Hello world, how are you?") == [35378, 8999, 4, 3642, 621, 398, 32]      # as its own program cuts it
    v = nearby.points(["Une recette de tarte aux pommes", "The engine of a ship", "كيف حال المريض"])
    q = nearby.points(["how to make an apple pie", "motor of a boat", "how is the patient"], ask=True)
    assert (q @ v.T).argmax(1).tolist() == [0, 1, 2]
    with apart.Helper() as h:
        assert h.call("nearby:read", "/nowhere", []) == {}
