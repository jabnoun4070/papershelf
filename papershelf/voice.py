"""Warqa's natural voice: Supertonic 3 (Supertone Inc., 31 languages), run on this computer with onnxruntime.

The model is fetched only when the reader asks for it, about 400 MB, from its own page and at a fixed version; each large file is checked against its fingerprint.
Its weights are under the BigScience Open RAIL-M licence, which allows use and forbids harmful uses, such as speaking as a real person without their consent.
The preparation of the words and the order of the four networks follow the `supertonic` package (MIT, Copyright 2025 Supertone Inc.).

No word that is spoken leaves this computer.
"""
from __future__ import annotations

import io
import json
import re
import threading
import time
import unicodedata
import wave
from pathlib import Path

import numpy as np

from . import eyes, power

PIN = "724fb5abbf5502583fb520898d45929e62f02c0b"
HOMES = (f"https://huggingface.co/Supertone/supertonic-3/resolve/{PIN}/", "https://huggingface.co/jiangzhuo9357/supertonic-3/resolve/main/")      # its own page, then an exact copy, because the makers no longer work on it
FILES = {"duration_predictor.onnx": (3_700_147, "c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db"),
         "text_encoder.onnx": (36_416_150, "c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff"),
         "vector_estimator.onnx": (256_534_781, "883ac868ea0275ef0e991524dc64f16b3c0376efd7c320af6b53f5b780d7c61c"),
         "vocoder.onnx": (101_424_195, "085de76dd8e8d5836d6ca66826601f615939218f90e519f70ee8a36ed2a4c4ba")}
VOICES = ("F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5")
SMALL = ("onnx/tts.json", "onnx/unicode_indexer.json", *(f"voice_styles/{v}.json" for v in VOICES))
LANGS = ("en", "fr", "ar")
STEPS, REST, MOST = 8, 240, 230                  # passes for one sentence, seconds until the memory is given back, letters in one piece

_L = threading.Lock()
_S: dict = {}
_USED = [0.0]


def home() -> Path:
    return eyes.home().parent / "voice" / "supertonic-3"


def _file(name: str) -> Path:
    return home() / Path(name).name


def ready() -> bool:
    return eyes._engine() and all(_file(f).is_file() for f in (*FILES, *SMALL))


def size() -> int:
    return sum(n for f, (n, _) in FILES.items() if not _file(f).is_file()) + (0 if all(_file(f).is_file() for f in SMALL) else 3_200_000)


def bring(step) -> str:
    whole, done = max(1, size() // 1_000_000), 0
    step(0, whole)
    eyes.add(*eyes.runtime(), only=("onnxruntime",))
    home().mkdir(parents=True, exist_ok=True)
    for name in (*SMALL, *(f"onnx/{f}" for f in FILES)):
        f = _file(name)
        if f.is_file():
            continue
        n, sha = FILES.get(f.name, (0, ""))
        for k, at in enumerate(HOMES):
            try:
                eyes.download(at + name, f, n, lambda got, d=done: step(min(whole, (d + got) // 1_000_000), whole), sha256=sha)
                if not n:                        # small tables of numbers: they have to be readable
                    try:
                        json.loads(f.read_text(encoding="utf-8"))
                    except ValueError:
                        f.unlink()
                        raise ValueError("The downloaded file was damaged. Press the button again.") from None
                break
            except ValueError:
                if k == len(HOMES) - 1:
                    raise
        done += n or f.stat().st_size
    return "Warqa has a natural voice now."


def forget() -> None:
    import shutil
    with _L:
        _S.clear()
    shutil.rmtree(home(), ignore_errors=True)


# ---------------------------------------------------------------- the words
SWAP = {"–": "-", "‑": "-", "—": ", ", "¯": " ", "_": " ", "“": '"', "”": '"', "‘": "'", "’": "'", "´": "'", "`": "'", "→": " ", "←": " ", **{c: " " for c in "[]|/#*~{}\\"}}
AT = {"en": " at ", "fr": " arobase ", "ar": " آت "}


def words(t: str, lang: str) -> str:
    """As the model was taught to read: letters and their signs apart, plain punctuation, a full stop at the end, and the language around it."""
    t = re.sub("[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]", "", t)
    for a, b in SWAP.items():
        t = t.replace(a, b)
    t = unicodedata.normalize("NFKD", t.replace("@", AT[lang]))
    t = "".join(c for c in t if unicodedata.category(c) not in ("So", "Cs", "Co", "Cc") or c == "\n")
    t = re.sub(r"\s+", " ", re.sub(r"\s+([,.!?;:])", r"\1", t)).strip()
    t = re.sub(r"([\"'])\1+", r"\1", t)
    if not re.search(r"[.!?;:,'\")\]…؟،]$", t):
        t += "."
    return f"<{lang}>{t}</{lang}>"


def pieces(t: str, most=MOST) -> list[str]:
    """Sentences, and long ones cut at a comma or a space, so that the first words come soon."""
    out: list[str] = []
    for s in re.split(r"(?<=[.!?…؟])\s+|\n+", " ".join(t.split(" ")).strip()):
        s = s.strip()
        while len(s) > most:
            at = max(s.rfind(c, most // 3, most) for c in (", ", "، ", "; ", ": "))
            at = at + 1 if at > 0 else s.rfind(" ", most // 3, most)
            at = at if at > 0 else most
            out.append(s[:at].strip())
            s = s[at:].strip()
        if re.search(r"\w", s):
            if out and len(out[-1]) + len(s) < 40:      # "Yes. Good." is said in one breath
                out[-1] += " " + s
            else:
                out.append(s)
    return out


# ---------------------------------------------------------------- the voice
def _load() -> dict:
    if not _S:
        from . import card
        card.open_eyes()                        # one runtime for the whole program, whoever needs it first
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = max(1, min(6, power.cores() - 1))
        for name in FILES:
            _S[name[:-5]] = ort.InferenceSession(str(_file(name)), o, providers=["CPUExecutionProvider"])
        c = json.loads(_file("tts.json").read_text(encoding="utf-8"))
        _S.update(rate=int(c["ae"]["sample_rate"]), chunk=int(c["ae"]["base_chunk_size"]) * int(c["ttl"]["chunk_compress_factor"]), dim=int(c["ttl"]["latent_dim"]) * int(c["ttl"]["chunk_compress_factor"]),
                  index=json.loads(_file("unicode_indexer.json").read_text(encoding="utf-8")), styles={})
        threading.Thread(target=_rest, daemon=True).start()
    return _S


def _rest():
    while True:
        time.sleep(20)
        with _L:
            if time.monotonic() - _USED[0] > REST:
                _S.clear()
                return


def _style(s: dict, v: str) -> tuple[np.ndarray, np.ndarray]:
    if v not in s["styles"]:
        d = json.loads(_file(f"{v}.json").read_text(encoding="utf-8"))
        s["styles"][v] = tuple(np.array(d[k]["data"], np.float32).reshape(*d[k]["dims"]) for k in ("style_ttl", "style_dp"))
    return s["styles"][v]


def say(t: str, lang="en", voice="F1", speed=1.0) -> bytes:
    """One piece of text as a WAV file."""
    lang, voice, speed = lang if lang in LANGS else "en", voice if voice in VOICES else "F1", max(.7, min(1.6, float(speed)))
    if not ready():
        raise ValueError("The natural voice is not here yet. Fetch it first.")
    t = t[:600]
    if not re.search(r"\w", t):
        raise ValueError("There is nothing to say.")
    with _L:
        s = _load()
        _USED[0] = time.monotonic()
        ttl, dp = _style(s, voice)
        n = [s["index"][ord(c)] if ord(c) < len(s["index"]) else -1 for c in words(t, lang)]
        ids = np.array([[i for i in n if i >= 0]], np.int64)
        mask = np.ones((1, 1, ids.shape[1]), np.float32)
        long = s["duration_predictor"].run(None, {"text_ids": ids, "style_dp": dp, "text_mask": mask})[0] / speed
        text = s["text_encoder"].run(None, {"text_ids": ids, "style_ttl": ttl, "text_mask": mask})[0]
        size_ = max(1, int(np.ceil(float(np.max(long)) * s["rate"] / s["chunk"])))
        x = np.random.default_rng(7).standard_normal((1, s["dim"], size_)).astype(np.float32)
        full = np.ones((1, 1, size_), np.float32)
        for k in range(STEPS):
            x = s["vector_estimator"].run(None, {"noisy_latent": x, "text_emb": text, "style_ttl": ttl, "text_mask": mask, "latent_mask": full, "current_step": np.array([k], np.float32), "total_step": np.array([STEPS], np.float32)})[0]
        w = np.asarray(s["vocoder"].run(None, {"latent": x})[0]).ravel()[:int(float(np.max(long)) * s["rate"])]
        _USED[0] = time.monotonic()
        rate = s["rate"]
    b = io.BytesIO()
    with wave.open(b, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes((np.clip(w, -1, 1) * 32767).astype("<i2").tobytes())
    return b.getvalue()


def about() -> dict:
    return {"ready": ready(), "size": size(), "voices": list(VOICES)}
