"""The natural voice, with four small networks that take and give the same things as the real ones."""
import importlib.util
import io
import json
import wave

import numpy as np
import pytest

from papershelf import eyes, voice

needs_onnx = pytest.mark.skipif(not (importlib.util.find_spec("onnxruntime") and importlib.util.find_spec("onnx")), reason="onnx is only needed for this test")


def stand_in(at):
    import onnx
    from onnx import TensorProto as T
    from onnx import helper as H
    from onnx import numpy_helper as N
    at.mkdir(parents=True, exist_ok=True)
    F, I = T.FLOAT, T.INT64
    v = lambda n, t, s: H.make_tensor_value_info(n, t, s)
    c = lambda n, x: N.from_array(np.array(x), n)

    def save(name, nodes, ins, outs, init=()):
        onnx.save(H.make_model(H.make_graph(nodes, "g", ins, outs, list(init)), opset_imports=[H.make_opsetid("", 17)], ir_version=8), at / name)
    ids, mask = v("text_ids", I, [None, None]), v("text_mask", F, [None, 1, None])
    # 0.05 seconds for each letter
    save("duration_predictor.onnx", [H.make_node("ReduceSum", ["text_mask", "ax"], ["n"], keepdims=0), H.make_node("Mul", ["n", "k"], ["d"])], [ids, v("style_dp", F, [1, 8, 16]), mask], [v("d", F, [None])],
         [c("ax", np.array([1, 2])), c("k", np.float32(.05))])
    save("text_encoder.onnx", [H.make_node("Cast", ["text_ids"], ["f"], to=F), H.make_node("Unsqueeze", ["f", "ax"], ["e"])], [ids, v("style_ttl", F, [1, 50, 256]), mask], [v("e", F, None)], [c("ax", np.array([1]))])
    save("vector_estimator.onnx", [H.make_node("Mul", ["noisy_latent", "k"], ["a"]), H.make_node("Mul", ["a", "latent_mask"], ["x"])],
         [v("noisy_latent", F, [1, 144, None]), v("text_emb", F, None), v("style_ttl", F, [1, 50, 256]), mask, v("latent_mask", F, [1, 1, None]), v("current_step", F, [1]), v("total_step", F, [1])], [v("x", F, None)], [c("k", np.float32(.5))])
    save("vocoder.onnx", [H.make_node("ReduceMean", ["latent"], ["m"], axes=[1], keepdims=1), H.make_node("Expand", ["m0", "s"], ["w0"]), H.make_node("Flatten", ["w0"], ["w"])] if False else
         [H.make_node("ReduceMean", ["latent"], ["m"], axes=[1], keepdims=1), H.make_node("Resize", ["m", "", "sc"], ["r"], mode="nearest"), H.make_node("Squeeze", ["r", "ax"], ["w"])], [v("latent", F, [1, 144, None])], [v("w", F, None)],
         [c("sc", np.array([1, 1, 3072], np.float32)), c("ax", np.array([1]))])
    (at / "tts.json").write_text(json.dumps({"ae": {"sample_rate": 44100, "base_chunk_size": 512}, "ttl": {"chunk_compress_factor": 6, "latent_dim": 24}}))
    (at / "unicode_indexer.json").write_text(json.dumps([i if i >= 32 else -1 for i in range(0x2100)]))
    for n in voice.VOICES:
        (at / f"{n}.json").write_text(json.dumps({"style_ttl": {"dims": [1, 50, 256], "data": [[[.1] * 256] * 50]}, "style_dp": {"dims": [1, 8, 16], "data": [[[.1] * 16] * 8]}}))


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "home", lambda: tmp_path / "v")
    voice._S.clear()
    yield tmp_path / "v"
    voice._S.clear()


@needs_onnx
def test_a_sentence_becomes_a_sound(here):
    assert not voice.ready() and voice.size() > 390_000_000
    with pytest.raises(ValueError):
        voice.say("Hello")
    stand_in(here)
    assert voice.ready() and voice.size() == 0
    for lang, t in (("en", "Good morning."), ("fr", "Bonjour, ça va ?"), ("ar", "صباح الخير")):
        with wave.open(io.BytesIO(voice.say(t, lang, "F1"))) as w:
            assert w.getframerate() == 44100 and w.getnchannels() == 1 and w.getsampwidth() == 2
            assert abs(w.getnframes() / 44100 - .05 * len(voice.words(t, lang))) < .01
    with wave.open(io.BytesIO(voice.say("Good morning.", speed=1.25))) as w, wave.open(io.BytesIO(voice.say("Good morning."))) as v:
        assert abs(v.getnframes() / w.getnframes() - 1.25) < .02
    assert voice.say("Hello", "de", "../../x")[:4] == b"RIFF"           # an unknown language or voice is never a file name
    with pytest.raises(ValueError):
        voice.say(" … ")


def test_the_words_are_prepared():
    assert voice.words("Hello – world", "en") == "<en>Hello - world.</en>"
    assert voice.words("Vous êtes là ?", "fr").startswith("<fr>Vous e\u0302tes la\u0300?")
    assert voice.words("مرحبا 😀", "ar") == "<ar>مرحبا.</ar>"
    assert voice.words("a@b.tn #1 [2]", "en") == "<en>a at b.tn 1 2.</en>"
    L = voice.pieces("Yes. Good. " + "This is a rather long sentence, with a comma, " * 12 + "and an end. The last one stands here alone, by itself, and is long enough.")
    assert L[0].startswith("Yes. Good.") and all(len(x) <= voice.MOST + 1 for x in L) and L[-1].endswith("enough.")


def test_what_is_fetched_is_checked(here, monkeypatch):
    got = []

    def fetch(url, target, size, tick, sha512="", sha256=""):
        got.append((url, size, sha256))
        if "Supertone/" in url and target.name == "vocoder.onnx":
            raise ValueError("The site refused the download (404). Try again later.")
        target.write_text("{}")
        tick(size)
    monkeypatch.setattr(eyes, "download", fetch)
    monkeypatch.setattr(eyes, "add", lambda *a, **k: None)
    steps = []
    voice.bring(lambda n, whole: steps.append((n, whole)))
    big = [g for g in got if g[0].endswith(".onnx")]
    assert len(big) == 5 and all(len(g[2]) == 64 and g[1] > 1e6 for g in big) and big[-1][0].startswith(voice.HOMES[1])      # the copy, when its own page is gone
    assert voice.PIN in got[0][0] and all(n <= w for n, w in steps)
    voice.forget()
    assert not here.exists()
