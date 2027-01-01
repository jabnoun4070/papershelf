"""What the pictures show: the kinds, what is kept, the descriptions, the test, and when it works by itself. The models are replaced by small stand-ins."""
import importlib.util
import json
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from papershelf import eyes, fixes, library, power, sight, spirit
from papershelf.search import Index

HAS = importlib.util.find_spec("onnxruntime") and importlib.util.find_spec("onnx") and importlib.util.find_spec("sentencepiece")
needs_onnx = pytest.mark.skipif(not HAS, reason="onnx and sentencepiece are only needed for this test")

SERVER = r'''#!{py}
import http.server, json, os, sys, time
a = sys.argv
port, eye = int(a[a.index("--port") + 1]), "--mmproj" in a
open({log!r}, "a").write(json.dumps(a[1:]) + "\n")
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *x): pass
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b'{{"status":"ok"}}')
    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.headers["Authorization"] == "Bearer " + os.environ["LLAMA_API_KEY"]
        c = d["messages"][-1]["content"]
        img = isinstance(c, list) and any(x["type"] == "image_url" for x in c)
        if img and not eye:
            self.send_response(500); self.end_headers(); return
        text = next(x["text"] for x in c if x["type"] == "text") if img else str(c)
        open({log!r} + ".said", "a").write(json.dumps(text) + "\n")
        time.sleep(float(os.environ.get("STUB_SLOW", "0")))
        out = open({log!r} + ".answer").read() if img else "hello"
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        for k in range(0, len(out), 20):
            self.wfile.write(b"data: " + json.dumps({{"choices": [{{"delta": {{"content": out[k:k + 20]}}}}]}}).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")
http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
'''


@pytest.fixture
def place(tmp_path, monkeypatch):
    monkeypatch.setattr(eyes, "home", lambda: tmp_path / "app" / "eyes")
    monkeypatch.setattr(sight, "_TEXT", {})
    monkeypatch.setattr(eyes, "_S", {})
    eyes.home().mkdir(parents=True)
    spirit.home().mkdir(parents=True, exist_ok=True)
    out = tmp_path / "lib"
    out.mkdir()
    return out


@pytest.fixture
def mind(place, tmp_path):
    """A small mind that can see, played by a script."""
    if sys.platform == "win32":
        pytest.skip("the stand-in is a script")
    log = tmp_path / "engine.log"
    exe = spirit.home() / spirit.BUILD / "llama-server"
    exe.parent.mkdir(parents=True)
    exe.write_text(SERVER.format(py=sys.executable, log=str(log)))
    exe.chmod(0o755)
    m = next(m for m in spirit.MINDS if m["id"] == "medium")
    (spirit.home() / f"{m['file']}.gguf").write_bytes(b"x")
    sight.eye_of("medium").write_bytes(b"x")
    Path(str(log) + ".answer").write_text(json.dumps({"about": "A circuit with two resistors.", "details": ["The source has 12 V."]}))
    sp = spirit.Spirit(place)
    sp.log = log
    yield sp
    sp.sleep()


def stand_ins():
    """Small files that take and give the same things as the two halves of SigLIP 2: a picture and its words lie near each other when their colour does."""
    import io

    import onnx
    import sentencepiece
    from onnx import TensorProto as T
    from onnx import helper as H
    from onnx import numpy_helper as N
    g = H.make_graph([H.make_node("AveragePool", ["pixel_values"], ["a"], kernel_shape=[14, 14], strides=[14, 14]), H.make_node("Flatten", ["a"], ["pooler_output"])], "v",
                     [H.make_tensor_value_info("pixel_values", T.FLOAT, ["n", 3, 224, 224])], [H.make_tensor_value_info("pooler_output", T.FLOAT, ["n", 768])])
    onnx.save(H.make_model(g, opset_imports=[H.make_opsetid("", 17)], ir_version=8), eyes.home() / "siglip2-vision.onnx")
    model = io.BytesIO()
    say = [p for v in sight.KINDS.values() for p in v[1]] + ["red green blue this is a photo of"] * 20
    sentencepiece.SentencePieceTrainer.train(sentence_iterator=iter(say), model_writer=model, vocab_size=220, model_type="unigram", hard_vocab_limit=False)
    (eyes.home() / "siglip2-words.model").write_bytes(model.getvalue())
    sp = sentencepiece.SentencePieceProcessor(model_file=str(eyes.home() / "siglip2-words.model"))
    table = np.random.default_rng(1).normal(0, .02, (sp.get_piece_size() + 1, 768)).astype(np.float32)
    table[0] = 0
    for n, w in enumerate(("red", "green", "blue")):
        c = -np.ones(3)
        c[n] = 1
        for i in sp.encode(w):
            table[i] += np.repeat(c, 256).astype(np.float32)
    g = H.make_graph([H.make_node("Gather", ["t", "input_ids"], ["e"]), H.make_node("ReduceMean", ["e"], ["pooler_output"], axes=[1], keepdims=0)], "t",
                     [H.make_tensor_value_info("input_ids", T.INT64, ["n", 64])], [H.make_tensor_value_info("pooler_output", T.FLOAT, ["n", 768])], [N.from_array(table, "t")])
    onnx.save(H.make_model(g, opset_imports=[H.make_opsetid("", 17)], ir_version=8), eyes.home() / "siglip2-text.onnx")


def picture(p, colour, size=(300, 200)):
    im = Image.new("RGB", size, colour)
    ImageDraw.Draw(im).rectangle([10, 10, 60, 40], fill="white")
    im.save(p)
    return p


# ---------- the kinds ----------
@pytest.mark.parametrize("say,kind", [("Fig. 2: Confusion matrix of the audio model", "matrix"), ("Figure 1. Circuit électrique avec deux résistances", "circuit"), ("Automate fini de l’exercice 3", "automaton"), ("Triangle ABC rectangle en A", "geometry"),
                                      ("Overview of the proposed architecture", "flow"), ("Diagramme de classes UML", "model"), ("Courbe représentative de la fonction f", "curve"), ("t-SNE of the features", "scatter"), ("شكل 1: مثلث قائم", "geometry"), ("Facture n° 12", "paper")])
def test_a_caption_says_the_kind_without_any_model(place, say, kind):
    im = Image.effect_noise((200, 200), 60)
    assert sight.kind_of(im, "", say)[0] == kind


def test_nothing_is_said_without_a_reason(place):
    assert sight.kind_of(Image.effect_noise((200, 200), 60), "", "Figure 3")[0] == ""
    assert sight.kind_of(Image.new("RGB", (200, 200), "white"))[0] == "empty"


# ---------- what is kept of a description ----------
def test_numbers_that_nobody_read_and_names_for_a_face_are_left_out():
    a = {"about": "A bar chart of sales. April has 38 mirrors.", "details": ["The axis goes to 30.", "March has 17.", "The bars are blue.", "the bars are blue."]}
    about, details = sight.clean(a, "Ventes 10 20 30", "", "bar")
    assert about == "A bar chart of sales." and details == ["The axis goes to 30.", "The bars are blue."]
    about, details = sight.clean({"about": "A portrait of John Smith in a suit.", "details": ["A man in a suit."]}, "", "", "person")
    assert about == "A man in a suit." and details == []
    assert sight.clean({"about": "A poster by Ada Byron.", "details": []}, "Ada Byron", "", "photo")[0]
    assert sight.clean({"about": "3 circles are linked.", "details": []}, "", "", "graph")[0]        # what can be counted by eye stays


# ---------- the library ----------
@pytest.fixture
def shelves(place, tmp_path):
    src = tmp_path / "files"
    src.mkdir()
    picture(src / "one.png", "red")
    picture(src / "same.png", "red")
    picture(src / "two.png", "blue")
    library.build(src, place, use_ocr=False, jobs=1, log=lambda *_: None)
    return place


def papers(out):
    raw = (out / "data" / "library.js").read_text(encoding="utf-8")
    return json.loads(raw[raw.index("=") + 1:-1])["papers"]


@needs_onnx
def test_every_picture_is_seen_once_and_found_again(shelves, monkeypatch):
    stand_ins()
    calls = []
    real = sight.vector
    monkeypatch.setattr(sight, "vector", lambda im: calls.append(1) or real(im))
    P = papers(shelves)
    n = len(sight.pictures(P))
    assert sight.look(shelves, P) == n >= 2
    with sight.Memory(shelves) as M:
        assert len(calls) == M.db.execute("SELECT count(*) FROM pics").fetchone()[0]      # equal pictures are looked at once
    assert sight.look(shelves, P) == 0
    rows = {r["pid"]: r for r in sight._seen(shelves)}
    red = next(p["id"] for p in P if p["file"] == "one.png")
    blue = next(p["id"] for p in P if p["file"] == "two.png")
    assert sight.find(shelves, "red")[0][0] == rows[red]["mark"] and sight.find(shelves, "blue")[0][0] == rows[blue]["mark"]
    assert all(m != rows[red]["mark"] for m, _ in sight.alike(shelves, rows[red]["mark"]))


def test_a_file_that_goes_is_forgotten_and_private_ones_are_never_opened(shelves):
    P = papers(shelves)
    sight.look(shelves, P)
    P[0]["private"] = "a passport"
    left = {p["pid"] for p in sight.pictures(P)}
    assert P[0]["id"] not in left
    sight.look(shelves, P)
    assert {r["pid"] for r in sight._seen(shelves)} == left


def test_what_is_seen_goes_into_the_search_and_the_shelf(shelves):
    P = papers(shelves)
    sight.look(shelves, P)
    pid = next(p["id"] for p in P if p["file"] == "two.png")
    with sight.Memory(shelves) as M:
        mark = M.db.execute("SELECT mark FROM places WHERE pid = ?", (pid,)).fetchone()[0]
        M.db.execute("UPDATE pics SET kind = 'circuit', sure = .9, about = 'Two resistors in series' WHERE mark = ?", (mark,))
    assert "électrique" in fixes.spoken(shelves)[pid]
    m = [dict(p) for p in P]
    for x in m:
        x["subject"] = "Unsorted" if x["id"] == pid else "Mathematics"
    assert sight.settle(shelves, m) == 1
    got = {x["id"]: x for x in m}
    assert got[pid]["subject"] == "Physics and engineering" and got[pid]["suggested"][0] == "Electric or logic circuit"
    assert all(x["subject"] == "Mathematics" for x in m if x["id"] != pid)
    (shelves / "library.db").unlink()           # the library is made again: what was seen stays
    library.build(shelves.parent / "files", shelves, use_ocr=False, jobs=1, log=lambda *_: None)
    with Index(shelves) as ix:
        assert ix.find("resistors series")[0]["id"] == pid


def test_the_words_of_the_reader_come_back(shelves):
    P = papers(shelves)
    sight.look(shelves, P)
    mark = sight._seen(shelves)[0]["mark"]

    class Srv:
        looker = type("L", (), {"told": staticmethod(lambda p: None)})
        spirit = None
    sight_about, sight.about = sight.about, None
    try:
        sight.do(Srv, shelves, {"do": "kind", "mark": mark, "kind": "map"})
        sight.do(Srv, shelves, {"do": "about", "mark": mark, "about": "The way to  the mill"})
    finally:
        sight.about = sight_about
    (shelves / "sight.db").unlink()
    sight.look(shelves, P)
    r = next(r for r in sight._seen(shelves) if r["mark"] == mark)
    assert (r["kind"], r["about"], r["by"], r["own"]) == ("map", "The way to the mill", "you", 1)


# ---------- the describer ----------
def test_a_description_is_made_kept_and_cleaned(shelves, mind):
    P = papers(shelves)
    sight.look(shelves, P)
    p = next(p for p in sight.pictures(P) if p["n"] < 0)
    a = sight.describe(shelves, mind, p)
    assert a["about"] == "A circuit with two resistors." and a["details"] == []       # nobody read “12” on the picture
    args = json.loads(mind.log.read_text().splitlines()[0])
    assert args[args.index("--mmproj") + 1].endswith(".eyes.gguf") and args[args.index("--host") + 1] == "127.0.0.1"
    said = json.loads(Path(str(mind.log) + ".said").read_text().splitlines()[-1])
    assert "Do not say who a person is" in said
    assert "resistors" in fixes.spoken(shelves)[p["pid"]]


def test_an_identity_paper_is_not_described(shelves, mind):
    P = papers(shelves)
    sight.look(shelves, P)
    with sight.Memory(shelves) as M:
        M.db.execute("UPDATE pics SET kind = 'identity'")
    with pytest.raises(ValueError, match="identity"):
        sight.describe(shelves, mind, sight.pictures(P)[0])
    assert not mind.log.exists()


def test_who_talks_to_her_does_not_wait_for_a_picture(shelves, mind, monkeypatch):
    monkeypatch.setenv("STUB_SLOW", "4")
    P = papers(shelves)
    p = sight.pictures(P)[0]
    got = []

    def run():
        try:
            sight.describe(shelves, mind, p)
        except ValueError as e:
            got.append(type(e))
    t = threading.Thread(target=run)
    t.start()
    end = time.time() + 15
    while not (mind.looking and Path(str(mind.log) + ".said").exists()) and time.time() < end:
        time.sleep(.05)
    monkeypatch.setenv("STUB_SLOW", "0")
    t0 = time.time()
    assert "".join(mind.say([{"role": "user", "content": "hi"}], 10)) == "hello"
    assert time.time() - t0 < 3.5
    t.join(10)
    assert got == [spirit.Later]


def test_without_eyes_it_says_what_is_missing(shelves, mind):
    sight.eye_of("medium").unlink()
    assert sight.seer(mind) is None and sight.part("sight", mind) == ("get", 668_000_000)
    with pytest.raises(ValueError, match="not here yet"):
        sight.tell(mind, Image.new("RGB", (50, 50), "red"))
    assert sight.part("mini", mind)[1] == 529_101_504 + 1_110_000_000
    for k in sight.MINI:
        (spirit.home() / k).write_bytes(b"x")
    sight.choose(shelves, by="mini")
    assert sight.seer(mind)["name"] == "MiniCPM-V 4.6"
    sight.forget_seer(mind, "mini")
    assert sight.seer(mind) is None


# ---------- alone, only after the test ----------
def test_it_works_by_itself_only_when_the_test_went_well(shelves, mind):
    assert not sight.may_rest(shelves, mind)[0]
    for secs, right, ok in ((12, .9, True), (55, .9, False), (12, .5, False)):
        sight.choose(shelves, test={"medium": {"seconds": secs, "right": right}})
        assert sight.may_rest(shelves, mind)[0] is ok


@needs_onnx
def test_the_test_measures_and_reports(shelves, mind, monkeypatch):
    stand_ins()
    T = json.loads((sight.HERE / "answers.json").read_text(encoding="utf-8"))
    assert len(T) >= 16 and all((sight.HERE / t["file"]).is_file() and set(t["kinds"]) <= set(sight.KINDS) for t in T)
    say = sight.test(shelves, mind)
    got = sight.settings(shelves)["test"]
    assert 0 <= got["glance"]["right"] <= 1 and got["medium"]["seconds"] < 40 and "facts found" in say
    assert 0 < got["medium"]["right"] < sight.WELL          # the stand-in always says “circuit”
    assert not sight.may_rest(shelves, mind)[0]


@needs_onnx
def test_eyes_that_fail_the_test_give_no_subject(shelves, monkeypatch):
    stand_ins()
    told = []
    w = sight.Looker(shelves, spirit.Spirit(shelves), lambda: papers(shelves), told=told.append)
    w.turn()
    assert "glance" in sight.settings(shelves)["test"] and told == [[]]      # it tried itself first
    with sight.Memory(shelves) as M:
        M.db.execute("UPDATE pics SET kind = 'circuit', sure = .9")
    for right, n in ((.5, 0), (.95, len(papers(shelves)))):
        sight.choose(shelves, test={"glance": {"right": right, "seconds": .1}})
        assert sight.settle(shelves, [{**p, "subject": "Unsorted"} for p in papers(shelves)]) == n


def test_the_quiet_worker(shelves, mind, monkeypatch):
    told = []
    P = papers(shelves)
    w = sight.Looker(shelves, mind, lambda: P, told=told.append)
    w.turn()
    assert told == [[]] and not mind.log.exists()           # sorted, nothing described
    w.ask([sight.pictures(P)[0]["id"]])
    w.turn()
    assert told[-1] == [sight.pictures(P)[0]["pid"]] and w.state()["say"] == ""
    sight.choose(shelves, tell="rest", test={"medium": {"seconds": 5, "right": 1}})
    with sight.Memory(shelves) as M:
        M.db.execute("UPDATE pics SET kind = 'photo', about = '', vec = ?", (b"\0" * 1536,))
    n = len(told)
    monkeypatch.setattr(power, "idle", lambda: 10)          # somebody is here
    w.turn()
    assert len(told) == n
    monkeypatch.setattr(power, "idle", lambda: 999)
    monkeypatch.setattr(power, "battery", lambda: {"has": True, "plugged": False})
    w.turn()
    assert len(told) == n
    monkeypatch.setattr(power, "battery", lambda: {"has": True, "plugged": True})
    monkeypatch.setattr(power, "memory", lambda: (16, 8))
    w.turn()
    assert len(told) > n and all(r["about"] for r in sight._seen(shelves))


@needs_onnx
def test_an_empty_picture_is_looked_at_once(shelves):
    stand_ins()
    P = [{"id": "e" * 12, "title": "white", "kind": "Picture", "items": [], "abstract": "", "file": "white.png"}]
    d = shelves / "papers" / P[0]["id"]
    d.mkdir(parents=True)
    Image.new("RGB", (400, 300), "white").save(d / "cover.webp")
    assert sight.look(shelves, P) == 1 and sight.look(shelves, P) == 0      # nothing can be learnt from it a second time


def test_the_shelves_are_not_written_for_ever(shelves, monkeypatch):
    """Two parts that do not agree about a title: it is tried once, and then left alone."""
    from types import SimpleNamespace

    from papershelf import gist, posted, server
    n = [0]
    w = SimpleNamespace(state={"busy": False}, fresh=False, wake=SimpleNamespace(set=lambda: n.__setitem__(0, n[0] + 1)))
    _, _, told = server._looks(shelves, None, w)
    monkeypatch.setattr(gist, "settle", lambda out, l: [m.update(title="what the picture says") for m in l] and 1)
    monkeypatch.setattr(posted, "settle", lambda out, l: [m.update(title="who posted it") for m in l])
    for _ in range(5):
        told([])
    assert n[0] == 1
    monkeypatch.setattr(posted, "settle", lambda out, l: [m.update(title="another one") for m in l])
    told([])
    told([])
    assert n[0] == 2                            # something else was learnt: that is written once too
