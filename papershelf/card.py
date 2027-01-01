"""The graphics card: two kinds of work can move from the processor to it, when that is really quicker on this computer.

- The mind of Warqa. The same engine in another build (Vulkan), which runs on cards of every maker.
- The eyes that read photos. ONNX Runtime with DirectML, a part of Windows that every card understands.

Nothing is believed: the reader presses “Try it”, both ways do the same work once, and a part moves only when it is clearly quicker and says the same.
A card that fails later is left alone, and the processor goes on with the page that was open. On the battery the card rests, because it is the hungriest part of a laptop.
Opening PDFs, Tesseract, the search and everything else stay on the processor: no card can do them.
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from functools import lru_cache
from pathlib import Path

from . import power

ENGINE = ("llama-b9860-bin-win-vulkan-x64.zip", 32_155_384, "c3f0703c8fca8fa4cbc01a347d7180fca092e889fe693268bf1192fd07350c13")
RUN = "1.24.4"
WHEEL = {11: ("be/90/99566dc6398028e7691a5b12720fd85f757a0901818b84599d28abb3f085", 25_106_000, "96642a787e5a6f33bf043521c0f06eb1eb663f6b830e5862a2026d03f9c90543"),
         12: ("88/ea/33814eb0ec96775eda4c1d30b0d86e91d7d2cd0d84c66d3915aef0e06fa3", 25_111_930, "f2ecb68b7b7b259d2ef3112ae760149f9b5a1e7c0fbb73d539da6250a648a614"),
         13: ("60/53/2bd2696fac19cf8ca55496a0bcfe431f3aff9579eabbb0e231dc238acf6f", 25_112_253, "2f1031cb2281e5b27cca9efe0b9399317c7286e4d226f7a79d4ab79bbd94d19e"),
         14: ("b7/04/816932a3ade867a687e406716ca76e0774c6b921545b45818e3ebfcc54ce", 25_571_098, "51d86bb949488e572b00422f344990a4a81d982416d73b6c0e4ced2bcd423d19")}
EYES = ("ppocr-v6m-det.onnx", "ppocr-v6m-rec.onnx", "pp-doclayout-v3.onnx")       # the heavy ones, which do the same amount of work for every page
CLEAR = 1.25                                    # so much quicker it has to be, or it is not worth the heat
FORCE: dict = {}                                # only while it is tried: {"mind": True, "eyes": False}
REAL = re.compile(r"nvidia|geforce|\b[rg]tx\b|quadro|tesla|radeon (?:rx|pro|vii)|\barc\b", re.I)


def home() -> Path:
    from . import eyes
    return eyes.home().parent / "card"


@lru_cache(1)
def cards() -> tuple:
    """((name, memory in GB), …) of the cards that Windows knows, without the small ones inside a processor."""
    got = {}
    if sys.platform == "win32":
        import winreg
        top = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        for n in range(20):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"{top}\{n:04d}") as k:
                    name = str(winreg.QueryValueEx(k, "DriverDesc")[0])
                    try:
                        size = winreg.QueryValueEx(k, "HardwareInformation.qwMemorySize")[0]
                    except OSError:
                        size = winreg.QueryValueEx(k, "HardwareInformation.MemorySize")[0]
            except OSError:
                continue
            got[name] = round((int.from_bytes(size, "little") if isinstance(size, bytes) else int(size)) / 2**30, 1)
    return tuple(sorted(((n, g) for n, g in got.items() if REAL.search(n) and g >= 1.9), key=lambda c: -c[1]))


def best() -> dict | None:
    c = cards()
    return {"name": c[0][0], "memory": c[0][1]} if c else None


def kept() -> dict:
    """What was chosen and measured. Another card, or another version of its parts, is measured again."""
    d = power.saved().get("card") or {}
    b = best()
    return d if b and d.get("of") == f"{b['name']} {RUN} {ENGINE[0]}" else {"choice": d.get("choice", "auto")}


def _keep(**more) -> None:
    b = best()
    power._keep(card={**kept(), **more, "of": f"{b['name']} {RUN} {ENGINE[0]}" if b else ""})


def choose(level: str) -> None:
    if level not in ("auto", "off"):
        raise ValueError("The request could not be read.")
    _keep(choice=level)


def use(part: str, model="") -> bool:
    """Does the card do this work now?"""
    if part in FORCE:
        return FORCE[part]
    d = kept()
    got = d.get(part) or {}
    if d.get("choice") == "off" or not got.get("use") or model and model not in got.get("models", ()):
        return False
    b = power.battery()
    return b["plugged"] or not b["has"]


def fault(part: str, why) -> None:
    """It failed while it was used: the processor does this from now on, until the reader tries the card again."""
    print(f"The graphics card failed ({part}): {why}", flush=True)
    if part not in FORCE:
        _keep(**{part: {**(kept().get(part) or {}), "use": False, "failed": True}})


# ---------- the eyes ----------
def runtime() -> Path:
    return home() / f"dml-{RUN}-{sys.version_info.minor}"


def open_eyes() -> bool:
    """Called before the models are loaded: the runtime for the card comes first, when the card is to read."""
    if not use("eyes") or not (runtime() / "onnxruntime").is_dir():
        return False
    if "onnxruntime" not in sys.modules:
        sys.path.insert(0, str(runtime()))
        importlib.invalidate_caches()
    import onnxruntime as ort
    return "DmlExecutionProvider" in ort.get_available_providers()


PROVIDER = ("DmlExecutionProvider", {"performance_preference": "high_performance", "device_filter": "gpu"})


class Session:
    """A model on the card. When the card gives up, the processor does the same work, and goes on with it."""

    def __init__(self, path: str, options, plain):
        import onnxruntime as ort
        self.plain, self.old, self.spent = plain, None, 0.0
        self.s = ort.InferenceSession(path, options, providers=[PROVIDER, "CPUExecutionProvider"])
        if "DmlExecutionProvider" not in self.s.get_providers():
            raise RuntimeError("the card did not take the model")

    def run(self, out, feed):
        if not self.old:
            try:
                return self.s.run(out, feed)
            except Exception as e:
                fault("eyes", e)
                self.old, self.s = self.plain(), None
        return self.old.run(out, feed)


def _page():
    """An invented page with lines in different sizes, as a photo of it would be."""
    from PIL import Image, ImageDraw, ImageFont

    from . import press
    im = Image.new("RGB", (1500, 2100), "#f4f1ea")
    d = ImageDraw.Draw(im)
    f = lambda n: ImageFont.truetype(str(press.FONTS / "DejaVuSans.ttf"), n)
    d.text((120, 90), "The lamps of the harbour", font=f(58), fill="#222")
    for n in range(38):
        d.text((120, 220 + n * 46), f"{n + 1}. The keeper number {n * 37 % 91} writes the height of the water, {n * 53 % 89} cm.", font=f(26 + n % 3 * 3), fill="#333")
    return im


def read_page(on: bool, step=lambda *a: None) -> dict:
    """Reads the page with the processor or with the card, in a process of its own. Gives the words, and the time that each model took."""
    FORCE["eyes"] = on
    from . import eyes
    if on and not open_eyes():
        raise ValueError("The runtime for the card could not be opened.")
    spent, real = {}, eyes._s

    class Timed:
        def __init__(self, name):
            self.name, self.s = name, real(name)

        def run(self, out, feed):
            t = time.perf_counter()
            r = self.s.run(out, feed)
            spent[self.name] = spent.get(self.name, 0) + time.perf_counter() - t
            return r
    eyes._s = Timed
    try:
        im, words = _page(), []
        for go in range(2):                     # the first one warms it up
            step(go, 2)
            spent.clear()
            words = [l["text"] for l in eyes.words([eyes.take(im, q) for q in eyes.find(im)])]
            boxes = [[round(v / 8) for v in p["box"]] + [p["kind"]] for p in eyes.parts(im)]
    finally:
        eyes._s = real
    return {"words": words, "parts": boxes, "spent": spent, "card": on}


def _alike(a: dict, b: dict) -> bool:
    import difflib
    return bool(a["words"]) and difflib.SequenceMatcher(None, "\n".join(a["words"]), "\n".join(b["words"]), autojunk=False).ratio() > .985 and abs(len(a["parts"]) - len(b["parts"])) <= 1


# ---------- the mind ----------
def engine() -> Path | None:
    f = home() / ENGINE[0][:-4]
    return next(iter(f.rglob("llama-server.exe")), None) if f.is_dir() else None


def device() -> str:
    """What the engine calls this card: a laptop has two, and the small one inside the processor comes first."""
    exe, b = engine(), best()
    if not exe or not b:
        return ""
    r = subprocess.run([str(exe), "--list-devices"], capture_output=True, text=True, errors="replace", timeout=60, cwd=str(exe.parent), **({"creationflags": 0x08000000} if sys.platform == "win32" else {}))
    return pick(r.stdout + "\n" + r.stderr, b["name"])


def pick(listed: str, name: str) -> str:
    rows = re.findall(r"(?m)^\s*(\w+\d+): (.+)$", listed)
    want = set(re.findall(r"\w+", name.lower()))
    good = sorted(((len(want & set(re.findall(r"\w+", t.lower()))), i) for i, t in rows if REAL.search(t)), reverse=True)
    return good[0][1] if good else ""


def talk(sp, on: bool) -> dict:
    """The same words, read and written once: {reads, writes} in words (tokens) for each second."""
    FORCE["mind"] = on
    try:
        sp.sleep()
        sp.wake(near=True)
        if bool(sp.card) != on:
            raise ValueError("The engine did not start on the card.")
        text = "The keeper of the lamp writes the height of the water in his book every evening. " * 40 + "\nWhat does the keeper do?"
        for n in (8, 96):                       # the first one warms it up
            r = sp.raw("/completion", {"prompt": f"{n} {text}", "n_predict": n, "temperature": 0, "ignore_eos": True, "cache_prompt": False})
        return {"reads": round(r["timings"]["prompt_per_second"], 1), "writes": round(r["timings"]["predicted_per_second"], 1)}
    finally:
        FORCE.pop("mind", None)
        sp.sleep()


# ---------- trying it ----------
def _fetch(step) -> None:
    from . import eyes
    home().mkdir(parents=True, exist_ok=True)
    want = []
    if not engine():
        want.append((f"https://github.com/ggml-org/llama.cpp/releases/download/{ENGINE[0].split('-')[1]}/{ENGINE[0]}", home() / ENGINE[0], ENGINE[1], ENGINE[2], home() / ENGINE[0][:-4]))
    if (w := WHEEL.get(sys.version_info.minor)) and not (runtime() / "onnxruntime").is_dir():
        f = f"onnxruntime_directml-{RUN}-cp3{sys.version_info.minor}-cp3{sys.version_info.minor}-win_amd64.whl"
        want.append((f"https://files.pythonhosted.org/packages/{w[0]}/{f}", home() / f, w[1], w[2], runtime()))
    total, done = sum(x[2] for x in want), 0
    for url, pack, size, sha, to in want:
        eyes.download(url, pack, size, lambda n, d=done: step((d + n) // 1_000_000, total // 1_000_000, "fetch"), sha256=sha)
        done += size
        new = to.with_name(to.name + ".new")
        shutil.rmtree(new, ignore_errors=True)
        with zipfile.ZipFile(pack) as z:
            z.extractall(new)
        shutil.rmtree(to, ignore_errors=True)
        os.replace(new, to)
        pack.unlink(missing_ok=True)


def try_out(sp, step) -> str:
    """Measure both ways, and keep the quicker one for each part."""
    from . import apart, eyes
    if not best():
        raise ValueError("No graphics card that could help was found.")
    _fetch(step)
    got: dict = {}
    near = sp.near()
    if near and near["how"] == "own":
        try:
            step(1, 6, "mind")
            _keep(device=device())
            a = talk(sp, False)
            step(2, 6, "mind")
            b = talk(sp, True)
            got["mind"] = {"cpu": a, "card": b, "name": near["name"], "use": b["writes"] > CLEAR * a["writes"]}
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as e:
            got["mind"] = {"use": False, "why": str(e)[:200]}
    if eyes.ready():
        try:
            step(3, 6, "eyes")
            a = apart.call("card:read_page", False, step=lambda *_: step(3, 6, "eyes"))
            step(4, 6, "eyes")
            b = apart.call("card:read_page", True, step=lambda *_: step(4, 6, "eyes"))
            same = _alike(a, b)
            models = [m for m in EYES if same and b["spent"].get(m) and a["spent"][m] > CLEAR * b["spent"][m]]
            whole = lambda x: round(sum(x["spent"].values()), 2)
            got["eyes"] = {"cpu": whole(a), "card": whole(b), "same": same, "models": models, "use": bool(models)}
        except (ValueError, OSError, RuntimeError, KeyError) as e:
            got["eyes"] = {"use": False, "why": str(e)[:200]}
    step(6, 6, "done")
    _keep(**{"mind": None, "eyes": None, **got}, at=int(time.time()))
    power.READERS.close()                       # the next file is read by readers that know about it
    eyes.forget()
    return "card"


def about() -> dict | None:
    b = best()
    if not b:
        return None
    d = kept()
    return {**b, "choice": d.get("choice", "auto"), "mind": d.get("mind"), "eyes": d.get("eyes"), "at": d.get("at", 0), "now": [p for p in ("mind", "eyes") if use(p)], "size": (0 if engine() else ENGINE[1]) + (0 if (runtime() / "onnxruntime").is_dir() else WHEEL.get(sys.version_info.minor, (0, 0))[1]), "plugged": power.battery()["plugged"]}
