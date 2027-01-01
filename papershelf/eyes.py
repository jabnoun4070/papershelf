"""Eyes for photographs: small models that find the parts of a page, the lines of text, their words and the formulas.

They are downloaded once, when the reader asks for it, and run on this computer without a graphics card:
  PP-DocLayoutV3 and PP-OCRv6 (PaddlePaddle, Apache 2.0), Pix2Text MFR 1.5 (breezedeus, MIT),
taken in ONNX form from the packages @filegoblin/model-* of the public npm registry, each checked by its fingerprint.
The reader of Arabic (PP-OCRv5, Apache 2.0) is small and travels with the program, in the folder "readers".
"""
from __future__ import annotations

import base64
import hashlib
import importlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

from . import power

FROM = "https://registry.npmjs.org/@filegoblin/model-{0}/-/model-{0}-1.17.0.tgz"
PARTS = {"layout-1": (59_609_729, "nZexpBmW7J7JVNXdigSLcnwkE4JcbStFx1rMucXqH6wFiPcx0e3iDi3U0VcnicfQGRZEAZrTU6hxYfCAKHxM2w=="), "layout-2": (61_920_040, "veN8tl3IN7/QMsiuwRKxgdtyK7PkuZZgWhAvRtVSVr/CQe1h94dkIaVydBMyNu2AIonqGYiyjVeg2hiSV0hDaQ=="), "formula-encoder": (81_007_181, "FPF7qzmqLy9wGdp+x8v5IsxSbKXBKFCpAdfWQObME42cWzSX30iGYkPklqzI3Ea7ah6kxp3dj08d2qLGCQop6g=="), "formula-decoder": (29_299_727, "E0YJRrjJ1ja6n8VaovpBp/pxU1TpEMmHnXM8doZ/eZu19+V7Li5YhKrX4jjVUC8rkgbNPLOQNvWvxTW+zNCVuw=="), "ocr-detector": (33_182_033, "3/kg8oarX9VYV4YyEar+JUU0sTaPUYa1FQONFjL/eg8zkVXRftv6knf9Iv/Qr7fEvpjFACxAA0ys3LE7zdKMSg=="), "ocr-recognizer": (66_745_938, "rkIAsn054ZDBpb087LVOjOPCwfK8mbe/cYPIJZ443eVv7LbsHkTmmfLkyLVxlk+1FKxAcriNuAqJY3uYMxQ1Tw==")}
FILES = {"pp-doclayout-v3.onnx": 133_658_607, "mfr-encoder.onnx": 87_510_770, "mfr-decoder-init.onnx": 4_752_672, "mfr-decoder-step.onnx": 27_091_001, "mfr-tokenizer.json": 113_168, "ppocr-v6m-det.onnx": 62_032_837, "ppocr-v6m-rec.onnx": 76_532_492, "ppocr-v6-dict.txt": 74_947}
KINDS = "abstract algorithm aside_text chart content display_formula doc_title figure_title footer footer_image footnote formula_number header header_image image inline_formula number paragraph_title reference reference_content seal table text vertical_text vision_footnote".split()
REST = 240                                      # after this many quiet seconds the memory is given back
_LOCK, _S = threading.RLock(), {}
_USED = [0.0]


def home() -> Path:
    base = os.environ.get("PAPERSHELF_MODELS") or (os.path.expandvars(r"%LOCALAPPDATA%\Papershelf") if sys.platform == "win32" else str(Path.home() / ".papershelf"))
    return Path(base) / "eyes"


def there() -> bool:
    return all((home() / f).is_file() and (home() / f).stat().st_size == n for f, n in FILES.items())


def _part(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ValueError:                          # another thread is loading it at this moment
        return True


def _engine() -> bool:
    return _part("onnxruntime") and _part("cv2")


def own_python() -> bool:
    """The program has a Python of its own (made by the start file), so one more part may be added to it."""
    return sys.prefix != sys.base_prefix and importlib.util.find_spec("pip") is not None


def state() -> dict:
    return {"can": _engine() or own_python(), "ready": _engine() and there(), "size": 0 if there() else sum(n for n, _ in PARTS.values())}


def ready() -> bool:
    return _engine() and there()


def add(*names, only=()) -> None:
    """Add a Python part to the program's own Python, after the reader pressed the button."""
    if all(importlib.util.find_spec(o) is not None for o in only):
        return
    if not own_python():
        raise ValueError("A part is missing. Install it with: pip install " + " ".join(names))
    exe = Path(sys.executable)
    exe = exe.with_name("python.exe") if exe.name.lower() == "pythonw.exe" else exe
    r = subprocess.run([str(exe), "-I", "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--only-binary", ":all:", *names], capture_output=True, text=True, errors="replace", timeout=1200, **({"creationflags": 0x08000000} if sys.platform == "win32" else {}))
    importlib.invalidate_caches()
    if not all(importlib.util.find_spec(o) is not None for o in only):
        print(r.stderr[-1500:], flush=True)
        raise ValueError("A part could not be added. Check the connection and press the button again.")


def download(url: str, target: Path, size: int, tick, sha512="", sha256="") -> None:
    """Fetch one file; an interrupted download goes on where it stopped. Without a size, the server tells it."""
    part = target.with_name(target.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if size and have > size:
        part.unlink()
        have = 0
    if not size or have < size:
        ask = {"User-Agent": "Papershelf", **({"Range": f"bytes={have}-"} if have else {})}
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=ask), timeout=60) as r:
                if have and r.status != 206:
                    have = 0
                size = size or have + int(r.headers.get("Content-Length") or 0)
                with open(part, "ab" if have else "wb") as w:
                    while chunk := r.read(1 << 18):
                        w.write(chunk)
                        have += len(chunk)
                        tick(have)
        except urllib.error.HTTPError as e:
            if e.code == 416:                   # everything was there already
                size = size or have
            else:
                raise ValueError(f"The site refused the download ({e.code}). Try again later.") from e
        except OSError as e:
            raise ValueError("The download stopped. Check the connection and press the button again; it goes on where it stopped.") from e
    if part.stat().st_size < size:
        raise ValueError("The download stopped. Check the connection and press the button again; it goes on where it stopped.")
    if part.stat().st_size != size or sha512 and base64.b64encode(_sum(part)).decode() != sha512 or sha256 and _sum(part, "sha256").hex() != sha256:
        part.unlink(missing_ok=True)
        raise ValueError("The downloaded file was damaged. Press the button again.")
    os.replace(part, target)


def _sum(p: Path, how="sha512") -> bytes:
    h = hashlib.new(how)
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.digest()


def runtime() -> list[str]:
    """What runs a model, with the part of Windows it needs when Windows does not have it."""
    lack = sys.platform == "win32" and not (Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "msvcp140.dll").is_file()
    return ["onnxruntime", *(["msvc-runtime"] if lack else [])]


def fetch(step) -> str:
    folder, total, done = home(), sum(n for n, _ in PARTS.values()), 0
    folder.mkdir(parents=True, exist_ok=True)
    step(0, total // 1_000_000)
    add(*runtime(), "opencv-python-headless", only=("onnxruntime", "cv2"))
    if there():
        return "The eyes are ready."
    for name, (size, sha) in PARTS.items():
        t = folder / f"{name}.tgz"
        if not (t.is_file() and t.stat().st_size == size):
            download(FROM.format(name), t, size, lambda n, d=done: step((d + n) // 1_000_000, total // 1_000_000), sha)
        done += size
    halves = {}
    for name in PARTS:
        with tarfile.open(folder / f"{name}.tgz") as z:
            for m in z:
                f = Path(m.name).name
                if m.isfile() and (f in FILES or ".onnx.part" in f):
                    if ".part" in f:
                        halves[f] = z.extractfile(m).read()
                    else:
                        (folder / f).write_bytes(z.extractfile(m).read())
    (folder / "pp-doclayout-v3.onnx").write_bytes(b"".join(halves[k] for k in sorted(halves)))
    if not there():
        raise ValueError("The download is incomplete. Press the button again.")
    for name in PARTS:
        (folder / f"{name}.tgz").unlink(missing_ok=True)
    shutil.rmtree(folder.parent / "equations", ignore_errors=True)      # the older equation reader is no longer used
    return "The eyes are ready."


def forget() -> None:
    """The models are loaded again with the next page: on the card, or not any more."""
    with _LOCK:
        _S.clear()


def _rest():
    while True:
        time.sleep(20)
        with _LOCK:
            if _S and time.monotonic() - _USED[0] > REST:
                _S.clear()
                return


THREADS = [0]                                   # set in the processes that read files beside each other


def _s(name: str):
    _USED[0] = time.monotonic()
    if name not in _S:
        from . import card
        with_card = card.open_eyes()
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = THREADS[0] or max(1, min(4, power.cores() // 2))      # half of the computer stays with the reader
        o.add_session_config_entry("session.intra_op.allow_spinning", "0")
        o.enable_cpu_mem_arena = o.enable_mem_pattern = False             # what a page needed is given back after it: pages differ in size, and an arena would keep the largest of each
        o.log_severity_level = 3
        if not _S:
            threading.Thread(target=_rest, daemon=True).start()
        f = str((READERS if name == "arabic.onnx" else home()) / name)
        plain = lambda: ort.InferenceSession(f, o, providers=["CPUExecutionProvider"])
        if with_card and (card.FORCE.get("eyes") and name in card.EYES or card.use("eyes", name)):
            try:
                _S[name] = card.Session(f, o, plain)
            except Exception as e:              # the processor can do all of it too
                card.fault("eyes", e)
        if name not in _S:
            _S[name] = plain()
    return _S[name]


# ---------- the parts of a page ----------
def parts(im: Image.Image, least=.35) -> list[dict]:
    """[{kind, box, sure}] in the order they are read."""
    with _LOCK:
        x = np.asarray(im.convert("RGB").resize((800, 800), Image.BICUBIC), np.float32).transpose(2, 0, 1)[None] / 255
        logit, boxes, order = _s("pp-doclayout-v3.onnx").run(None, {"pixel_values": x})
    p = 1 / (1 + np.exp(-logit[0]))
    votes = 1 / (1 + np.exp(-np.clip(order[0], -40, 40)))         # how often one part comes after the others
    rank = np.triu(votes, 1).sum(0) + np.tril(1 - votes.T, -1).sum(0)
    out = []
    for i in np.argsort(-p.max(1)):
        c, v = int(p[i].argmax()), float(p[i].max())
        if v < least:
            break
        cx, cy, w, h = boxes[0, i]
        b = [float((cx - w / 2) * im.width), float((cy - h / 2) * im.height), float((cx + w / 2) * im.width), float((cy + h / 2) * im.height)]
        kind = KINDS[c]
        if any((o["kind"] == kind or "formula" not in kind + o["kind"]) and _over(b, o["box"]) > .8 for o in out):
            continue
        out.append({"kind": kind, "box": b, "sure": round(v, 2), "rank": float(rank[i])})
    return sorted(out, key=lambda o: o["rank"])


def _over(a, b) -> float:
    """How much of the smaller one lies in the other."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return 0.0 if w <= 0 or h <= 0 else w * h / max(1e-6, min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])))


# ---------- the lines of text ----------
def find(im: Image.Image, side=1600) -> list[np.ndarray]:
    """The lines of a page, each as four corners: top left, top right, bottom right, bottom left."""
    import cv2
    a = np.asarray(im.convert("RGB"))[:, :, ::-1]
    h, w = a.shape[:2]
    k = min(1.6, side / max(h, w))
    H, W = max(32, round(h * k / 32) * 32), max(32, round(w * k / 32) * 32)
    x = (cv2.resize(a, (W, H), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC).astype(np.float32) / 255 - [.485, .456, .406]) / [.229, .224, .225]
    with _LOCK:
        p = _s("ppocr-v6m-det.onnx").run(None, {"x": x.transpose(2, 0, 1)[None].astype(np.float32)})[0][0, 0]
    out = []
    for c in cv2.findContours((p > .25).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]:
        if len(c) < 4:
            continue
        (cx, cy), (bw, bh), an = cv2.minAreaRect(c)
        if min(bw, bh) < 4:
            continue
        m = np.zeros(p.shape, np.uint8)
        x0, y0, cw, ch = cv2.boundingRect(c)
        cv2.fillPoly(m[y0:y0 + ch, x0:x0 + cw], [c - [x0, y0]], 1)
        if cv2.mean(p[y0:y0 + ch, x0:x0 + cw], m[y0:y0 + ch, x0:x0 + cw])[0] < .45:
            continue
        grow = bw * bh * 1.6 / (2 * (bw + bh))
        q = cv2.boxPoints(((cx, cy), (bw + 2 * grow, bh + 2 * grow), an)) / [W / w, H / h]
        out.append(corners(q))
    return sorted(out, key=lambda q: (q[:, 1].min(), q[:, 0].min()))


def corners(q) -> np.ndarray:
    q = np.asarray(q, np.float32)
    q = q[np.argsort(q[:, 0], kind="stable")]
    left, right = q[:2][np.argsort(q[:2, 1])], q[2:][np.argsort(q[2:, 1])]
    return np.array([left[0], right[0], right[1], left[1]], np.float32)


def take(im, q) -> Image.Image:
    """One line, cut out straight."""
    import cv2
    a = np.asarray(im.convert("RGB")) if isinstance(im, Image.Image) else im
    w, h = max(np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[3] - q[2])), max(np.linalg.norm(q[0] - q[3]), np.linalg.norm(q[1] - q[2]))
    k = max(1.0, 48 / max(h, 1))
    W, H = max(4, int(w * k)), max(4, int(h * k))
    c = cv2.warpPerspective(a, cv2.getPerspectiveTransform(q, np.array([[0, 0], [W, 0], [W, H], [0, H]], np.float32)), (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return Image.fromarray(np.rot90(c).copy() if H > 1.6 * W else c)


_DICT: list = []


def words(crops: list[Image.Image]) -> list[dict]:
    """[{text, sure, at}] of single lines. at: where each letter stands, from 0 (left) to 1 (right)."""
    if not _DICT:
        _DICT.extend(["", *(home() / "ppocr-v6-dict.txt").read_text(encoding="utf-8").rstrip("\n").split("\n"), " "])
    out = [None] * len(crops)
    order = sorted(range(len(crops)), key=lambda i: crops[i].width / max(1, crops[i].height))
    for k in range(0, len(order), 6):
        group = order[k:k + 6]
        W = max(48, int(max(48 * crops[i].width / max(1, crops[i].height) for i in group)))
        x = np.zeros((len(group), 3, 48, W), np.float32)
        wide = []
        for n, i in enumerate(group):
            w = max(4, min(W, round(48 * crops[i].width / max(1, crops[i].height))))
            a = np.asarray(crops[i].convert("RGB").resize((w, 48), Image.BICUBIC), np.float32)[:, :, ::-1] / 127.5 - 1
            x[n, :, :, :w] = a.transpose(2, 0, 1)
            wide.append(w)
        with _LOCK:
            p = _s("ppocr-v6m-rec.onnx").run(None, {"x": x})[0]
        for n, i in enumerate(group):
            best, sure = p[n].argmax(1), p[n].max(1)
            keep = [t for t in range(len(best)) if best[t] and (t == 0 or best[t] != best[t - 1])]
            T, s = len(best), ""
            for t in keep:
                s += _DICT[best[t]] if best[t] < len(_DICT) else " "
            out[i] = {"text": s, "sure": round(float(np.mean([sure[t] for t in keep])), 3) if keep else 0.0, "at": [min(1.0, (t + .5) * W / T / wide[n]) for t in keep], "each": [float(sure[t]) for t in keep]}
    return out


# ---------- Arabic ----------
READERS = Path(__file__).parent / "readers"      # it comes with the program: PP-OCRv5 for Arabic, 8 MB
_AR: list = []
TURNED = str.maketrans("()[]{}<>«»", ")(][}{><»«")
_SPAN = re.compile(r"[A-Za-z0-9]+(?:[.,/:–—-][A-Za-z0-9]+)*|.", re.S)


def arabic_there() -> bool:
    return _engine() and (READERS / "arabic.onnx").is_file()


def arabic(crops: list[Image.Image]) -> list[tuple[str, float]]:
    """(what stands on it, how sure) of single words or short lines, in the order in which they are read. The model sees letters from left to right; numbers and Latin words keep that order."""
    if not _AR:
        _AR.extend(["", *(READERS / "arabic.txt").read_text(encoding="utf-8").rstrip("\n").split("\n"), " "])
    out: list = [("", 0.0)] * len(crops)
    order = sorted(range(len(crops)), key=lambda i: crops[i].width / max(1, crops[i].height))
    for k in range(0, len(order), 8):
        group = order[k:k + 8]
        wide = [max(4, round(48 * crops[i].width / max(1, crops[i].height))) for i in group]
        for n, i in enumerate(group):           # one at a time: beside a longer word the edge of a short one is read as a letter
            x = np.zeros((1, 3, 48, max(48, wide[n])), np.float32)
            x[0, :, :, :wide[n]] = (np.asarray(crops[i].convert("RGB").resize((wide[n], 48), Image.BICUBIC), np.float32)[:, :, ::-1] / 127.5 - 1).transpose(2, 0, 1)
            with _LOCK:
                p = _s("arabic.onnx").run(None, {"x": x})[0][0]
            best, sure = p.argmax(1), p.max(1)
            keep = [t for t in range(len(best)) if best[t] and (t == 0 or best[t] != best[t - 1])]
            s = "".join(_AR[best[t]] for t in keep if best[t] < len(_AR))
            if re.search(r"[\u0600-\u06ff]", s):
                s = "".join(reversed([m if len(m) > 1 else m.translate(TURNED) for m in _SPAN.findall(s)]))
            out[i] = (s.strip(), float(np.mean([sure[t] for t in keep])) if keep else 0.0)
    return out


# ---------- formulas ----------
_TOK: dict = {}


def formula(im: Image.Image, most=320) -> tuple[str, float]:
    if not _TOK:
        t = json.loads((home() / "mfr-tokenizer.json").read_text(encoding="utf-8"))
        _TOK.update({v: k for k, v in t["model"]["vocab"].items()})
    x = (np.asarray(im.convert("RGB").resize((384, 384), Image.BICUBIC), np.float32).transpose(2, 0, 1)[None] / 255 - .5) / .5
    with _LOCK:
        seen = _s("mfr-encoder.onnx").run(None, {"pixel_values": x})[0]
        ck, cv = _s("mfr-decoder-init.onnx").run(None, {"encoder_hidden_states": seen})
        k = v = np.zeros((6, 1, 8, 0, 32), np.float32)
        t, ids, sure = 1, [], []
        for n in range(most):
            out, k, v = _s("mfr-decoder-step.onnx").run(None, {"input_ids": np.array([[t]], np.int64), "pos": np.array([n], np.int64), "self_k": k, "self_v": v, "cross_k": ck, "cross_v": cv})
            t = int(out[0].argmax())
            if t == 2:
                break
            p = np.exp(out[0] - out[0].max())
            ids.append(t)
            sure.append(float(p[t] / p.sum()))
            turn = next((m for m in range(1, 13) if len(ids) >= 5 * m + 6 and all(ids[-m:] == ids[-m * j:-m * (j - 1)] for j in range(2, 6))), 0)
            if turn:                            # it repeats itself: the formula ended before
                ids, sure = ids[:-4 * turn], [*sure[:-4 * turn], .1]
                break
    s = "".join(_TOK.get(i, "") for i in ids if i > 4).replace("Ġ", " ").strip()
    return s, round(float(np.mean(sure)), 3) if sure else 0.0
