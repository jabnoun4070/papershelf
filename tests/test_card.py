"""The graphics card: found, tried, used only where it is quicker, and left alone when it fails."""
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from papershelf import apart, card, eyes, power, spirit

LISTED = """Available devices:
  Vulkan0: Intel(R) UHD Graphics (16238 MiB, 15426 MiB free)
  Vulkan1: NVIDIA GeForce GTX 1650 Ti with Max-Q Design (3935 MiB, 3300 MiB free)
"""


@pytest.fixture
def laptop(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERSHELF_MODELS", str(tmp_path))
    monkeypatch.setattr(card, "cards", lambda: (("NVIDIA GeForce GTX 1650 Ti with Max-Q Design", 4.0),))
    plug = {"has": True, "plugged": True, "left": 80}
    monkeypatch.setattr(power, "battery", lambda: plug)
    return plug


def test_the_right_one_of_two_cards_is_taken():
    assert card.pick(LISTED, "NVIDIA GeForce GTX 1650 Ti with Max-Q Design") == "Vulkan1"
    assert card.pick("Available devices:\n  Vulkan0: Intel(R) UHD Graphics (16238 MiB)\n", "NVIDIA GeForce GTX 1650 Ti") == ""      # the small one in the processor is no help
    assert not card.REAL.search("Intel(R) UHD Graphics 630") and not card.REAL.search("Microsoft Basic Display Adapter") and not card.REAL.search("AMD Radeon(TM) Graphics")
    assert card.REAL.search("AMD Radeon RX 6600") and card.REAL.search("Intel(R) Arc(TM) A750 Graphics")


def test_nothing_is_used_before_it_was_tried_and_on_the_battery_it_rests(laptop):
    assert card.best()["memory"] == 4 and not card.use("mind") and not card.use("eyes")
    card._keep(mind={"use": True}, eyes={"use": True, "models": ["ppocr-v6m-rec.onnx"]})
    assert card.use("mind") and card.use("eyes", "ppocr-v6m-rec.onnx") and not card.use("eyes", "ppocr-v6m-det.onnx")
    laptop["plugged"] = False
    assert not card.use("mind")
    laptop["plugged"] = True
    card.choose("off")
    assert not card.use("mind") and card.about()["choice"] == "off"
    card.choose("auto")
    assert card.use("mind")
    card.fault("mind", "the driver was reset")
    assert not card.use("mind") and card.use("eyes") and card.about()["mind"]["failed"]


def test_another_card_is_measured_again(laptop, monkeypatch):
    card._keep(mind={"use": True})
    assert card.use("mind")
    monkeypatch.setattr(card, "cards", lambda: (("NVIDIA GeForce RTX 4060", 8.0),))
    assert not card.use("mind") and card.about()["at"] == 0


@pytest.mark.parametrize("quick,same,want", [(3, True, True), (1.1, True, False), (3, False, False)])
def test_a_part_moves_only_when_it_is_quicker_and_reads_the_same(laptop, monkeypatch, quick, same, want):
    monkeypatch.setattr(card, "_fetch", lambda step: None)
    monkeypatch.setattr(eyes, "ready", lambda: True)
    monkeypatch.setattr(card, "device", lambda: "Vulkan1")
    words = ["The lamps of the harbour", "The keeper writes the height of the water"]
    monkeypatch.setattr(apart, "call", lambda name, on, step=None: {"words": words if same or not on else ["Tbe lanps 0f", "x"], "parts": [1], "spent": {m: 1 / (quick if on else 1) for m in card.EYES}, "card": on})
    monkeypatch.setattr(card, "talk", lambda sp, on: {"reads": 100, "writes": 10 * (quick if on else 1)})
    card.try_out(SimpleNamespace(near=lambda: {"how": "own", "name": "small"}), lambda *a: None)
    got = card.about()
    assert got["eyes"]["use"] is want and got["eyes"]["same"] is same and got["mind"]["use"] is (quick > 2) and card.use("eyes") is want


def test_a_card_that_breaks_while_a_page_is_read_costs_nothing(laptop, monkeypatch):
    card._keep(eyes={"use": True, "models": list(card.EYES)})

    class Gone:
        def run(self, out, feed):
            raise RuntimeError("887A0005 the device was removed")
    s = card.Session.__new__(card.Session)
    s.s, s.old, s.plain = Gone(), None, lambda: SimpleNamespace(run=lambda out, feed: ["the same page"])
    assert s.run(None, {}) == ["the same page"] and s.run(None, {}) == ["the same page"] and not card.use("eyes")


def test_the_mind_goes_on_without_the_card(laptop, monkeypatch, tmp_path):
    """The engine for the card ends at once: she wakes up with the other one."""
    sp = spirit.Spirit(tmp_path)
    started = []

    def popen(ask, **k):
        started.append(ask)
        bad = "--device" in ask
        return SimpleNamespace(poll=lambda: 1 if bad else None, terminate=lambda: None, wait=lambda s: None, kill=lambda: None)
    monkeypatch.setattr(spirit.subprocess, "Popen", popen)
    monkeypatch.setattr(sp, "near", lambda: {"how": "own", "file": "m.gguf", "name": "m"})
    monkeypatch.setattr(sp, "server", lambda: tmp_path / "plain")
    monkeypatch.setattr(card, "engine", lambda: tmp_path / "quick")
    spirit.home().mkdir(parents=True, exist_ok=True)

    class Ok:
        status = 200
        __enter__ = lambda s: s
        __exit__ = lambda s, *a: None
    monkeypatch.setattr(spirit, "LOCAL", SimpleNamespace(open=lambda *a, **k: Ok()))
    monkeypatch.setattr(power, "plan", lambda: {"mind": {"threads": 4}})
    card._keep(mind={"use": True}, device="Vulkan1")
    sp.wake(near=True)
    assert len(started) == 2 and started[0][started[0].index("--device") + 1] == "Vulkan1" and "--device" not in started[1] and sp.state == "awake" and not card.use("mind")
    sp.proc = None


@pytest.mark.skipif(sys.platform != "win32" or sys.version_info.minor not in card.WHEEL, reason="DirectML is a part of Windows")
def test_the_parts_for_the_card_come_and_run(tmp_path, monkeypatch):
    """On a machine without a card, Windows draws in software: slow, but the same way through the program."""
    import subprocess
    monkeypatch.setenv("PAPERSHELF_MODELS", str(tmp_path))
    card._fetch(lambda *a: None)
    r = subprocess.run([str(card.engine()), "--list-devices"], capture_output=True, text=True, timeout=120, cwd=str(card.engine().parent))
    assert "evices" in r.stdout + r.stderr, (r.returncode, r.stderr[-400:])
    code = f"""
import sys; sys.path.insert(0, {str(card.runtime())!r})
import numpy as np, onnxruntime as ort
from papershelf import card, eyes
assert 'DmlExecutionProvider' in ort.get_available_providers(), ort.get_available_providers()
f = str(eyes.READERS / 'arabic.onnx'); o = ort.SessionOptions(); o.enable_mem_pattern = False
plain = ort.InferenceSession(f, o, providers=['CPUExecutionProvider'])
card.PROVIDER = ('DmlExecutionProvider', {{'device_id': '0'}})
s = card.Session(f, o, lambda: 'never')
x = plain.get_inputs()[0]; shape = [d if isinstance(d, int) else 1 if n == 0 else 320 for n, d in enumerate(x.shape)]
a = np.random.default_rng(1).random(shape, np.float32)
p, q = plain.run(None, {{x.name: a}})[0], s.run(None, {{x.name: a}})[0]
assert s.old is None, 'the card gave up'
print('biggest difference', float(np.abs(p - q).max()))
assert (p.argmax(-1) == q.argmax(-1)).mean() > .97
"""
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-500:] + r.stderr[-1500:]
    print(r.stdout)
