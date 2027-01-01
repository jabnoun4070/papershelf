"""What the pictures show: figures inside documents, and pictures that stand alone.

Three steps, each lighter for the computer than the next one:
1. The words. A caption or the words inside a picture often say what it is. This needs nothing.
2. The glance: SigLIP 2 (Google, Apache 2.0) sees every picture once, in a part of a second. It gives the kind, pictures that look alike, and a search by meaning.
3. The description: a small model that can see writes one sentence about the pictures that are worth it. It is the mind of Warqa with its eyes
   (Qwen3.5, Apache 2.0) or, when the reader prefers it, MiniCPM-V 4.6 (OpenBMB, Apache 2.0). It only works when the reader asks, or when the computer rests.

Everything stays on this computer: no picture is ever sent to a service. What was seen is kept in sight.db, by picture and not by file,
so the same picture is looked at once. A number that is not among the words read on the picture is not kept in a description.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import io
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

from . import eyes, power, spirit, vault
from .metadata import fold

HERE = Path(__file__).parent / "see"
HUB = "https://huggingface.co/{0}/resolve/main/{1}"
GLANCE = {"siglip2-vision.onnx": ("onnx-community/siglip2-base-patch16-224-ONNX", "onnx/vision_model_quantized.onnx", 94_600_000, "5f2b401c1a4fc095702a5d45348e17ad46c4f87064085365b43c6e8eaa5c0070"),
          "siglip2-text.onnx": ("onnx-community/siglip2-base-patch16-224-ONNX", "onnx/text_model_quantized.onnx", 283_000_000, "3a0603d3a00c05a80a6ded4743c16aaac7b1e62cdcc7e362e7ce418659b96400"),
          "siglip2-words.model": ("onnx-community/siglip2-base-patch16-224-ONNX", "tokenizer.model", 4_240_000, "61a7b147390c64585d6c3543dd6fc636906c9af3865a5548f27f31aee1d4c8e2")}
# the eyes of each mind: where they come from, how large they are, their fingerprint
EYES = {"small": ("unsloth/Qwen3.5-0.8B-GGUF", "mmproj-F16.gguf", 205_000_000, "56e4c6cfe73b0c82e3e82bc518d7591997e61d81f723fc41a586f4fa69ea2453"),
        "medium": ("unsloth/Qwen3.5-2B-GGUF", "mmproj-F16.gguf", 668_000_000, "7035e9cb8d7c6a9681d07eef9a364783e86ea4cd73faab2eabb4f43a101830c7"),
        "large": ("unsloth/Qwen3.5-4B-GGUF", "mmproj-F16.gguf", 672_000_000, "cd88edcf8d031894960bb0c9c5b9b7e1fea6ebee02b9f7ce925a00d12891f864")}
MINI = {"MiniCPM-V-4.6.gguf": ("openbmb/MiniCPM-V-4.6-gguf", "MiniCPM-V-4_6-Q4_K_M.gguf", 529_101_504, "6b0c74962c44bc6bf4b655b9b02c13eda9d5a0491543ae976d1ac18e4b7892e2"),
        "MiniCPM-V-4.6.eyes.gguf": ("openbmb/MiniCPM-V-4.6-gguf", "mmproj-model-f16.gguf", 1_110_000_000, "ca931d861d0801d9003e50697cd764721a334107c0e0415a51168ee1938462de")}
SLOW, WELL, KEEP = 40, .75, .8            # seconds for one description, and how much of the test has to be right, before it may work by itself
REST = 180                      # so long nobody touched the computer

# id: (its name, how a picture of it is called for the glance, the words in a caption that say it)
KINDS = {
    "bar": ("Bar chart", ["a bar chart", "a chart with vertical or horizontal bars"], r"\bbar (?:chart|graph|plot)|histogramme en barres|diagramme en (?:barres|batons)|اعمده"),
    "line": ("Line chart", ["a line chart with axes", "a line graph of values over time"], r"\bline (?:chart|graph|plot)|(?:evolution|variation|courbes?) (?:de|du|des|d) (?:la |l |les )?(?:temperature|nombre|taux|prix|vente|perte|loss|accuracy|precision)|learning curves?|training (?:loss|curves?)"),
    "pie": ("Pie chart", ["a pie chart", "a round chart cut into coloured slices"], r"\bpie chart|camembert|diagramme circulaire|دائري"),
    "scatter": ("Scatter plot", ["a scatter plot of points", "a chart made of many dots"], r"scatter|nuage de points|t-?sne|\bpca\b|\bumap\b"),
    "spread": ("Histogram or box plot", ["a histogram of a distribution", "a box plot with whiskers"], r"histogram|histogramme|box ?plot|boite a moustaches|distribution (?:of|des|de)"),
    "matrix": ("Matrix or heat map", ["a heat map with coloured squares", "a confusion matrix with numbers"], r"confusion matri|matrices? de confusion|heat ?map|carte de chaleur|attention map"),
    "curve": ("Graph of a function", ["the graph of a mathematical function on x and y axes", "a curve in a coordinate system"], r"courbe (?:representative|de la fonction|de f)|graph of (?:the function|f|y)|representation graphique|منحني"),
    "geometry": ("Geometry figure", ["a geometry figure with labelled points", "a triangle or a circle drawn with letters at its points"], r"\btriangle|parallelogram|cercle|\bcircle\b|quadrilater|rectangle [a-z]{4}\b|مثلث|دائره"),
    "circuit": ("Electric or logic circuit", ["an electric circuit diagram with resistors", "a diagram of logic gates"], r"circuit|resist(?:or|ance)|montage electrique|logic gates?|portes? logiques?|schema electrique|دار[هة] كهرب"),
    "automaton": ("Automaton", ["a finite state machine with circles and arrows", "a state transition diagram with a double circle"], r"automat|state machine|machine a etats|transition diagram|diagramme d etats?|الي منته"),
    "graph": ("Graph, tree or network", ["a graph of circles joined by lines", "a tree of nodes", "a diagram of a neural network with layers"], r"\bgraphe\b|undirected|directed graph|binary (?:search )?tree|\barbre\b|neural network|reseau de neurones|topolog"),
    "flow": ("Flowchart or architecture", ["a flowchart with boxes and arrows", "a block diagram of a system"], r"flow ?chart|organigramme|algorigramme|pipeline|architecture|block diagram|framework|workflow|overview of|schema (?:general|synoptique|bloc)|مخطط"),
    "model": ("Class or database diagram", ["a UML class diagram", "a database schema with linked tables"], r"\buml\b|class diagram|diagramme de classes?|entity.relation|entite.association|schema relationnel|use case|cas d utilisation|sequence diagram"),
    "table": ("Table", ["a table with rows and columns of text", "a spreadsheet"], r"^\W*(?:table|tableau)\b|جدول"),
    "paper": ("Invoice, form or certificate", ["an invoice or a receipt", "an official form or a certificate"], r"invoice|facture|receipt|recu\b|attestation|certificat|formulaire|فاتوره|شهاده"),
    "text": ("Page of text", ["a page of printed text", "a scanned page of a book"], r""),
    "hand": ("Handwriting", ["a handwritten note", "a signature in ink", "notes written by hand"], r"handwrit|manuscrit|signature"),
    "formula": ("Formula", ["a mathematical formula", "an equation"], r""),
    "screen": ("Screenshot", ["a screenshot of a computer program", "a screenshot of a phone", "source code on a screen"], r"screen ?shot|capture d ecran|interface (?:of|de)|لقطه شاشه"),
    "map": ("Map", ["a geographic map", "a map with towns and roads"], r"\bmap of|carte (?:de|du|des|geographique|topographique)|خريطه"),
    "logo": ("Logo or icon", ["a logo of a company", "a small icon"], r"\blogo\b|شعار"),
    "poster": ("Poster or card", ["a poster or a flyer", "a business card", "an advertisement"], r"\bposter\b|affiche|flyer|depliant"),
    "medical": ("Medical image", ["a medical scan or an x-ray", "a picture seen through a microscope"], r"\bmri\b|\birm\b|x-?ray|radiograph|ct scan|scanner thoracique|microscop|histolog|retina|fundus"),
    "person": ("Photo of people", ["a photo of a person", "a photo of a group of people", "a portrait"], r"portrait|photo de groupe"),
    "photo": ("Photo", ["a photo of an object", "a photo of a landscape or a building", "a photo of an animal", "a photo of a plant", "a photo of food"], r"\bphoto(?:graph)?\b"),
    "art": ("Drawing or painting", ["a painting", "a cartoon or an illustration", "an old engraving"], r"illustration|painting|peinture|gravure|engraving"),
    "identity": ("Identity paper", ["an identity card or a passport", "a passport photo on an official card"], r"passport|passeport|carte d identite|identity card|driving licen|permis de conduire|جواز سفر|بطاقه تعريف"),
    "empty": ("Nothing to see", ["an empty white page"], r"")}
CHARTS = {"bar", "line", "pie", "scatter", "spread", "matrix", "curve"}
DULL = {"logo", "empty", "text", "formula", "table", "identity", "hand"}       # never described by itself: nothing to tell, better read as words, or private
SUBJECT = {"circuit": "Physics and engineering", "geometry": "Mathematics", "curve": "Mathematics", "automaton": "Computing", "graph": "Computing", "model": "Computing", "medical": "Medicine and biology", "map": "Earth and environment"}
SHAPE = {"type": "object", "properties": {"about": {"type": "string", "maxLength": 240}, "details": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 120}}}, "required": ["about", "details"]}
# the same kinds in French and Arabic, so that the search finds them in every language
ALSO = {"bar": "diagramme en barres رسم بياني أعمدة", "line": "courbe d'évolution رسم بياني خطي", "pie": "camembert diagramme circulaire رسم دائري", "scatter": "nuage de points", "spread": "histogramme boîte à moustaches", "matrix": "matrice carte de chaleur مصفوفة", "curve": "courbe représentation graphique d'une fonction منحنى دالة",
        "geometry": "figure de géométrie شكل هندسي", "circuit": "circuit électrique schéma دارة كهربائية", "automaton": "automate آلي", "graph": "graphe arbre réseau شبكة", "flow": "organigramme schéma مخطط", "model": "diagramme de classes base de données", "table": "tableau جدول", "paper": "facture formulaire certificat فاتورة شهادة",
        "hand": "manuscrit خط اليد", "screen": "capture d'écran لقطة شاشة", "map": "carte géographique خريطة", "logo": "logo شعار", "poster": "affiche ملصق", "medical": "image médicale صورة طبية", "person": "photo de personnes صورة أشخاص", "photo": "photo صورة", "art": "dessin peinture رسم"}
TONGUE = {"en": "English", "fr": "French", "ar": "Arabic"}
_L, _TEXT, _ONE = threading.RLock(), {}, threading.Lock()


# ---------- the parts ----------
def glance_ready() -> bool:
    return all((eyes.home() / f).is_file() for f in GLANCE) and importlib.util.find_spec("onnxruntime") is not None


def glance_size() -> int:
    return sum(v[2] for k, v in GLANCE.items() if not (eyes.home() / k).is_file())


def _bring(files: dict, folder: Path, step) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    lack = {k: v for k, v in files.items() if not (folder / k).is_file()}
    whole, done = sum(v[2] for v in lack.values()), 0
    for name, (repo, file, size, sha) in lack.items():
        eyes.download(HUB.format(repo, file), folder / name, size if size % 1000 else 0, lambda n, d=done: step(min(d + n, whole) // 1_000_000, max(1, whole // 1_000_000)), sha256=sha)
        done += size


def bring_glance(step) -> str:
    step(0, glance_size() // 1_000_000)
    eyes.add(*eyes.runtime(), only=("onnxruntime",))
    _bring(GLANCE, eyes.home(), step)
    return "Papershelf can see now."


def eye_of(mid: str) -> Path:
    return spirit.home() / (f"{next(m['file'] for m in spirit.MINDS if m['id'] == mid)}.eyes.gguf")


def seer(sp, who="") -> dict | None:
    """The model that describes: {id, name, file, eye}. None when it is not here yet."""
    who = who or settings(sp.out)["by"]
    if not sp.server():
        return None
    if who == "mini":
        m, e = (spirit.home() / k for k in MINI)
        return {"id": "mini", "name": "MiniCPM-V 4.6", "file": m, "eye": e} if m.is_file() and e.is_file() else None
    c = sp.near()
    if c and c.get("id") in EYES and eye_of(c["id"]).is_file():
        return {"id": c["id"], "name": c["name"], "file": Path(c["file"]), "eye": eye_of(c["id"])}
    return None


def seer_size(sp, who="") -> int:
    who = who or settings(sp.out)["by"]
    engine = 0 if sp.server() else spirit.ENGINE.get(spirit.sys.platform, ("", 0))[1]
    if who == "mini":
        return engine + sum(v[2] for k, v in MINI.items() if not (spirit.home() / k).is_file())
    c = sp.near()
    mid = c.get("id") if c else spirit.advised()
    if mid not in EYES:
        return 0
    return engine + (0 if sp.mind(mid).is_file() else next(m["size"] for m in spirit.MINDS if m["id"] == mid)) + (0 if eye_of(mid).is_file() else EYES[mid][2])


def bring_seer(sp, step, who="") -> str:
    who = who or settings(sp.out)["by"]
    if who == "mini":
        spirit.home().mkdir(parents=True, exist_ok=True)
        sp.engine(lambda n: step(n // 1_000_000, 18))
        _bring(MINI, spirit.home(), step)
        return "MiniCPM-V can describe your pictures now."
    c = sp.near()
    if c and c.get("id") not in EYES:
        raise ValueError("The mind you chose yourself cannot see. Choose one of the three minds of Papershelf, or MiniCPM-V.")
    mid = c["id"] if c else spirit.advised()
    if not c:
        sp.fetch(mid, step)
    _bring({eye_of(mid).name: EYES[mid]}, spirit.home(), step)
    return "Warqa can see your pictures now."


def forget_seer(sp, who: str) -> None:
    sp.sleep()
    for f in [spirit.home() / k for k in MINI] if who == "mini" else [eye_of(m) for m in EYES]:
        f.unlink(missing_ok=True)


# ---------- what the reader chose ----------
def settings(out) -> dict:
    d = vault.load(Path(out) / "sight.json", {})
    return {"by": "mini" if d.get("by") == "mini" else "mind", "sort": d.get("sort") is not False, "tell": "rest" if d.get("tell") == "rest" else "ask", "test": d.get("test") or {}, "own": d.get("own") or {}}


def choose(out, **k) -> dict:
    with _L:
        d = {**settings(out), **{a: b for a, b in k.items() if a in ("by", "sort", "tell", "test", "own")}}
        vault.save(Path(out) / "sight.json", d)
        return d


def may_rest(out, sp) -> tuple[bool, str]:
    """May descriptions be written without being asked? Only after the test on this computer went well."""
    s, w = settings(out), seer(sp)
    if not w:
        return False, "The describer is not here yet."
    t = s["test"].get(w["id"])
    if not t:
        return False, "Let it pass the test on this computer first."
    if t["seconds"] > SLOW:
        return False, f"One picture took {t['seconds']:.0f} seconds here. That is too slow to do it by itself. You can still ask for one."
    if t["right"] < WELL:
        return False, f"It got only {t['right']:.0%} of the test right. You can still ask for one description."
    return True, f"The test went well: {t['right']:.0%} right, {t['seconds']:.0f} seconds for one picture."


# ---------- the glance ----------
def _wide(im: Image.Image) -> Image.Image:
    im = im.convert("RGBA") if im.mode in ("P", "LA", "RGBA") else im.convert("RGB")
    if im.mode == "RGBA":
        im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im).convert("RGB")
    return im


def _flat(outs, names):
    """The one vector for each picture or text, whatever the file calls it."""
    for n in ("image_embeds", "text_embeds", "pooler_output"):
        if n in names:
            v = outs[names.index(n)]
            break
    else:
        v = next(o for o in outs if o.ndim == 2)
    v = np.asarray(v, np.float32)
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def vector(im: Image.Image) -> np.ndarray:
    a = np.asarray(_wide(im).resize((224, 224), Image.BILINEAR), np.float32) / 127.5 - 1
    with eyes._LOCK:
        s = eyes._s("siglip2-vision.onnx")
        return _flat(s.run(None, {s.get_inputs()[0].name: a.transpose(2, 0, 1)[None]}), [o.name for o in s.get_outputs()])[0]


def _tokens(texts: list[str]) -> np.ndarray:
    if "sp" not in _TEXT:
        from .tokens import Pieces
        _TEXT["sp"] = Pieces(eyes.home() / "siglip2-words.model")
    x = np.zeros((len(texts), 64), np.int64)
    for n, t in enumerate(texts):
        ids = [*_TEXT["sp"].encode(" ".join(t.lower().split()))[:63], 1]
        x[n, :len(ids)] = ids
    return x


def meaning(texts: list[str]) -> np.ndarray:
    """The vectors of some words, in any language, beside those of the pictures."""
    out = []
    with eyes._LOCK:
        s = eyes._s("siglip2-text.onnx")
        for n in range(0, len(texts), 8):
            out.append(_flat(s.run(None, {s.get_inputs()[0].name: _tokens(texts[n:n + 8])}), [o.name for o in s.get_outputs()]))
    return np.concatenate(out)


def _names() -> tuple[list[str], np.ndarray]:
    """The kinds as vectors. Worked out once and kept, so the larger file is not needed for sorting."""
    if "kinds" not in _TEXT:
        f, sign = eyes.home() / "siglip2-kinds.npz", hashlib.md5(json.dumps({k: v[1] for k, v in KINDS.items()}).encode()).hexdigest()
        try:
            with np.load(f) as z:
                if str(z["sign"]) == sign:
                    _TEXT["kinds"] = (list(KINDS), z["v"])
        except (OSError, ValueError, KeyError):
            pass
        if "kinds" not in _TEXT:
            say = [(k, p) for k, v in KINDS.items() for p in v[1]]
            v = meaning([p for _, p in say])
            rows = np.stack([(m := v[[n for n, (q, _) in enumerate(say) if q == k]].mean(0)) / np.linalg.norm(m) for k in KINDS])
            np.savez(f, v=rows, sign=sign)
            _TEXT["kinds"] = (list(KINDS), rows)
    return _TEXT["kinds"]


def bare(im: Image.Image) -> bool:
    """An empty picture: no model is needed to see that."""
    g = np.asarray(im.convert("L").resize((64, 64)), np.float32)
    return float(np.percentile(g, 99) - np.percentile(g, 1)) < 6


def kind_of(im: Image.Image | None, words="", caption="", vec=None) -> tuple[str, float, np.ndarray | None]:
    """(kind, how sure from 0 to 1, vector). The words decide together with the glance."""
    if im is not None and bare(im):
        return "empty", 1.0, vec
    c, w = " ".join(fold(caption).split())[:400], " ".join(fold(words).split())[:600]
    said = {k: (1.0 if c and v[2] and re.search(v[2], c) else 0) + (.4 if w and v[2] and k in ("identity", "paper", "automaton", "circuit", "matrix") and re.search(v[2], w) else 0) for k, v in KINDS.items()}
    if vec is None and im is not None and glance_ready():
        vec = vector(im)
    if vec is None:
        best = max(said, key=said.get)
        return (best, .7) + (None,) if said[best] >= 1 else ("", 0.0, None)
    ids, rows = _names()
    z = 60.0 * (rows @ vec)                     # softer than the model itself, so that a caption still counts
    p = np.exp(np.clip(z - z.max(), -50, 0))
    p = p / p.sum()
    p = p * np.array([1 + 5 * said[k] for k in ids]) + np.array([.9 * said[k] for k in ids])
    p = p / p.sum()
    n = int(p.argmax())
    return ids[n], round(float(p[n]), 2), vec


# ---------- what is kept ----------
class Memory:
    def __init__(self, out):
        self.db = sqlite3.connect(Path(out) / "sight.db", timeout=30)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("CREATE TABLE IF NOT EXISTS pics(mark TEXT PRIMARY KEY, kind TEXT, sure REAL, own INTEGER DEFAULT 0, vec BLOB, about TEXT DEFAULT '', details TEXT DEFAULT '[]', by TEXT DEFAULT '', lang TEXT DEFAULT '', secs REAL DEFAULT 0, tries INTEGER DEFAULT 0, at INTEGER DEFAULT 0);"
                              "CREATE TABLE IF NOT EXISTS places(id TEXT PRIMARY KEY, stamp TEXT, mark TEXT, pid TEXT, n INTEGER);")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        if a[0] is None:
            self.db.commit()
        self.db.close()

    def rows(self) -> list[dict]:
        q = self.db.execute("SELECT p.id, p.pid, p.n, p.mark, c.kind, c.sure, c.own, c.about, c.details, c.by, c.tries, c.vec IS NOT NULL FROM places p JOIN pics c ON c.mark = p.mark")
        return [dict(zip(("id", "pid", "n", "mark", "kind", "sure", "own", "about", "details", "by", "tries", "seen"), r)) | {"details": json.loads(r[8] or "[]")} for r in q]

    def vectors(self) -> tuple[list[str], np.ndarray]:
        got = self.db.execute("SELECT mark, vec FROM pics WHERE vec IS NOT NULL").fetchall()
        return [m for m, _ in got], np.stack([np.frombuffer(v, np.float16) for _, v in got]).astype(np.float32) if got else np.zeros((0, 768), np.float32)


def mark_of(im: Image.Image) -> str:
    """The same picture has the same mark in every file."""
    g = np.asarray(_wide(im).convert("L").resize((96, 96), Image.BOX))
    return hashlib.blake2b((g >> 3).tobytes() + str(round(20 * im.width / max(1, im.height))).encode(), digest_size=10).hexdigest()


def pictures(papers: list) -> list[dict]:
    """Every picture of the library: {id, pid, n, page, caption, words, title}. n is -1 for a picture that stands alone. Private files are left out."""
    out = []
    for m in papers:
        if m.get("private"):
            continue
        if m["kind"] == "Picture":
            out.append({"id": m["id"], "pid": m["id"], "n": -1, "page": 1, "caption": "", "words": re.sub(r"^.*?Words in it: ", "", m.get("abstract") or "") if "Words in it: " in (m.get("abstract") or "") else "", "title": m["title"], "file": ""})
        for n, i in enumerate(m["items"]):
            if i["kind"] == "figure" and i.get("file") and not i.get("hidden"):
                out.append({"id": f"{m['id']}/{i['file']}", "pid": m["id"], "n": n, "page": i.get("page") or 1, "caption": i.get("caption") or "", "words": i.get("text") or "", "title": m["title"], "file": i["file"]})
    return out


def file_of(out, p: dict) -> Path | None:
    from .library import original
    f = Path(out) / "papers" / p["pid"] / p["file"] if p["file"] else None
    if f is None:
        big, src = Path(out) / "papers" / p["pid"] / "cover.webp", original(Path(out), p["pid"])
        f = src if src and src.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff") else big
    return f if f.is_file() else None


def _stamp(f: Path) -> str:
    s = f.stat()
    return f"{s.st_size}.{s.st_mtime_ns // 1_000_000}"


def _open(f: Path) -> Image.Image:
    from PIL import ImageOps
    with Image.open(f) as im:
        im.draft("RGB", (1400, 1400))
        im = ImageOps.exif_transpose(im)
        im.thumbnail((1400, 1400))
        return _wide(im)


def look(out, papers: list, stop=lambda: False, step=lambda *a: None, kind=False) -> int:
    """Give every new picture its kind. With the glance also its vector. Returns for how many something new was learnt."""
    todo, full, n, own = [], glance_ready(), 0, settings(out)["own"]
    with Memory(out) as M:
        have = {i: (s, m) for i, s, m in M.db.execute("SELECT id, stamp, mark FROM places")}
        seen = {m: v for m, v in M.db.execute("SELECT mark, vec IS NOT NULL OR kind = 'empty' FROM pics")}
        P = pictures(papers)
        gone = have.keys() - {p["id"] for p in P}
        M.db.executemany("DELETE FROM places WHERE id = ?", [(i,) for i in gone])
        for p in P:
            f = file_of(out, p)
            if f and not (p["id"] in have and have[p["id"]][0] == _stamp(f) and have[p["id"]][1] in seen and (seen[have[p["id"]][1]] or not full)):
                todo.append((p, f))
    for k, (p, f) in enumerate(todo):
        if stop():
            break
        step(k, len(todo))
        t = time.perf_counter()
        try:
            im = _open(f)
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
        mark = mark_of(im)
        with Memory(out) as M:
            old = M.db.execute("SELECT kind, sure, own, vec FROM pics WHERE mark = ?", (mark,)).fetchone()
            had = np.frombuffer(old[3], np.float16).astype(np.float32) if old and old[3] else None
            if not old or not old[2] and (full and old[3] is None or not old[0] or p["caption"]):
                kind, sure, v = kind_of(im, p["words"], p["caption"], had)
                if had is not None and sure < old[1]:       # the same picture stands elsewhere too, where more was said about it
                    kind, sure = old[0], old[1]
                M.db.execute("INSERT INTO pics(mark, kind, sure, vec) VALUES (?,?,?,?) ON CONFLICT(mark) DO UPDATE SET kind = excluded.kind, sure = excluded.sure, vec = excluded.vec", (mark, kind, sure, None if v is None else v.astype(np.float16).tobytes()))
            elif full and old[3] is None:       # the reader said what it is: only the vector is added
                M.db.execute("UPDATE pics SET vec = ? WHERE mark = ?", (vector(im).astype(np.float16).tobytes(), mark))
            M.db.execute("INSERT OR REPLACE INTO places VALUES (?,?,?,?,?)", (p["id"], _stamp(f), mark, p["pid"], p["n"]))
            if (mine := own.get(mark)) and not old:     # said by the reader before this list was lost
                if mine.get("kind"):
                    M.db.execute("UPDATE pics SET kind = ?, sure = 1, own = 1 WHERE mark = ?", (mine["kind"], mark))
                if mine.get("about"):
                    M.db.execute("UPDATE pics SET about = ?, by = 'you', tries = 9 WHERE mark = ?", (mine["about"], mark))
        n += 1
        if kind:                                # somebody works on this computer: rest as long as the work took
            time.sleep(min(1, time.perf_counter() - t) if power.idle() < 60 else .01)
    return n


# ---------- searching ----------
def find(out, text: str, most=60) -> list[tuple[str, float]]:
    """The pictures that show these words, the best first: [(mark, how near)]."""
    if not glance_ready() or not text.strip():
        return []
    q = meaning([f"this is a photo of {text}" if len(text.split()) < 3 else text, text]).mean(0)
    with Memory(out) as M:
        marks, V = M.vectors()
    if not marks:
        return []
    s = V @ (q / np.linalg.norm(q))
    top = np.argsort(-s)[:most]
    floor = max(float(s[top[0]]) - .06, float(np.median(s)) + .02)
    return [(marks[i], round(float(s[i]), 3)) for i in top if s[i] >= floor]


def alike(out, mark: str, most=24) -> list[tuple[str, float]]:
    with Memory(out) as M:
        marks, V = M.vectors()
    if mark not in marks:
        return []
    s = V @ V[marks.index(mark)]
    return [(marks[i], round(float(s[i]), 3)) for i in np.argsort(-s)[:most + 1] if marks[i] != mark and s[i] > .72]


# ---------- the description ----------
def clean(a: dict, words: str, caption: str, kind: str) -> tuple[str, list[str]]:
    """What cannot be checked is left out: numbers that nobody read on the picture, and names given to a face."""
    known = " ".join([words, caption])
    seen = {n.replace(",", ".").lstrip("0") for n in re.findall(r"\d+(?:[.,]\d+)?", known)}
    low = fold(known)

    def good(s: str) -> bool:
        if any(len(n) > 1 and n.replace(",", ".").lstrip("0") not in seen for n in re.findall(r"\d+(?:[.,]\d+)?", s)):
            return False
        if kind in ("photo", "person", "art", ""):
            for m in re.finditer(r"\b[A-Z][a-zé]+ [A-Z][a-zé]+\b", s):
                if fold(m[0]) not in low:
                    return False
        return True
    tidy = lambda s: re.sub(r"\s+", " ", str(s)).strip()
    parts = [x for x in re.split(r"(?<=[.!?؟])\s+", tidy(a.get("about", ""))) if x]
    about = " ".join(x for x in parts if good(x))
    details, last = [], fold(about)
    for x in a.get("details") or []:
        x = tidy(x)
        if x and good(x) and fold(x) not in last:
            details.append(x)
            last += " " + fold(x)
    if not about and details:
        about = details.pop(0)
    return about[:300], details[:3]


def tell(sp, im: Image.Image, words="", caption="", kind="", lang="en", who="", halt=lambda: False) -> dict:
    """One description: {about, details, by, secs}. Raises ValueError with a sentence for the reader."""
    w = seer(sp, who)
    if not w:
        raise ValueError("The describer is not here yet. Fetch it first.")
    if w["id"] == "small" and lang == "ar":     # the smallest mind writes poor Arabic
        lang = "en"
    im = _wide(im)
    im.thumbnail((1000, 1000), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=88)
    say = f"Say in one sentence, in {TONGUE.get(lang, 'English')}, what this picture is about, then up to three details that you really see. Do not guess: leave out what is not visible. Do not say who a person is."
    if kind in KINDS and kind not in ("empty", "photo", "person"):
        say += f" It is probably this kind of picture: {KINDS[kind][0].lower()}."
    if kind in CHARTS:
        say += " For a chart: say what is compared or how it goes, without values that you cannot read."
    if caption:
        say += "\nIts caption: " + caption[:300]
    if words:
        say += "\nWords that were read on it: " + words[:600]
    msg = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()}}, {"type": "text", "text": say}]}]
    t = time.monotonic()
    with _ONE:                                  # one picture at a time
        raw = sp.see(w, msg, SHAPE, halt)
    try:
        a = json.loads(raw)
    except ValueError:
        raise ValueError("The answer could not be understood. Try again.") from None
    about, details = clean(a if isinstance(a, dict) else {}, words, caption, kind)
    if not about:
        raise ValueError("Nothing certain could be said about this picture.")
    return {"about": about, "details": details, "by": w["name"], "lang": lang, "secs": round(time.monotonic() - t, 1)}


def describe(out, sp, p: dict, halt=lambda: False, own=False) -> dict:
    """Describe one picture of the library and keep it."""
    f = file_of(out, p)
    if not f:
        raise ValueError("This picture was not found.")
    im = _open(f)
    mark = mark_of(im)
    with Memory(out) as M:
        r = M.db.execute("SELECT kind FROM pics WHERE mark = ?", (mark,)).fetchone()
    kind, sure, v = (r[0], 0, None) if r else kind_of(im, p["words"], p["caption"])
    if kind == "identity":
        raise ValueError("This looks like an identity paper. It is not described.")
    if kind == "empty":
        raise ValueError("There is nothing to see on this picture.")
    try:
        a = tell(sp, im, p["words"], p["caption"], kind, tongue(out), halt=halt)
    except spirit.Later:
        raise
    except ValueError:
        if not halt():
            with Memory(out) as M:
                M.db.execute("UPDATE pics SET tries = tries + 1 WHERE mark = ?", (mark,))
        raise
    with Memory(out) as M:
        M.db.execute("INSERT OR IGNORE INTO pics(mark, kind, sure, vec) VALUES (?,?,?,?)", (mark, kind, sure, None if v is None else v.astype(np.float16).tobytes()))
        M.db.execute("UPDATE pics SET about = ?, details = ?, by = ?, lang = ?, secs = ?, at = ? WHERE mark = ?", (a["about"], json.dumps(a["details"], ensure_ascii=False), a["by"], a["lang"], a["secs"], int(time.time()), mark))
        M.db.execute("INSERT OR REPLACE INTO places VALUES (?,?,?,?,?)", (p["id"], _stamp(f), mark, p["pid"], p["n"]))
    return {**a, "mark": mark, "kind": kind}


def tongue(out) -> str:
    l = str(vault.load(Path(out) / "look.json", {}).get("lang") or "en")[:2]
    return l if l in TONGUE else "en"


def worth(p: dict, r: dict) -> float:
    """How much a description would add. 0: it is not made by itself."""
    if r["about"] or r["tries"] > 1 or r["kind"] in DULL or not r["seen"]:
        return 0
    long = len(p["caption"])
    if p["n"] >= 0 and long > 120:              # its author already said what it is
        return 0
    return 1 + (3 if p["n"] < 0 else 0) + (1 if long < 25 else 0) + (.5 if not p["words"] else 0) + (.5 if r["kind"] not in ("person",) else 0)


# ---------- the test on this computer ----------
def test(out, sp, step=lambda *a: None, only="") -> str:
    """A few invented pictures with known answers: is it right, and is it quick enough here?"""
    T = json.loads((HERE / "answers.json").read_text(encoding="utf-8"))
    said, got = [], dict(settings(out)["test"])
    whole = (len(T) if glance_ready() else 0) + (sum("facts" in t for t in T) if seer(sp) else 0)
    if not whole:
        raise ValueError("Neither the glance nor the describer is here yet.")
    done = 0
    if glance_ready() and only != "tell":
        good, secs, miss = 0, [], []
        for t in T:
            im = _open(HERE / t["file"])
            a = time.perf_counter()
            k = kind_of(im)[0]
            secs.append(time.perf_counter() - a)
            good += k in t["kinds"]
            miss += [] if k in t["kinds"] else [f"{t['file']}: {k}"]
            done += 1
            step(done, whole, "Sorting the test pictures")
        got["glance"] = {"right": round(good / len(T), 2), "seconds": max(.1, round(sorted(secs)[len(secs) // 2], 1)), "at": int(time.time()), "miss": miss}
        said.append(f"Sorting: {good} of {len(T)} right, {got['glance']['seconds']} seconds for one picture.")
    w = seer(sp)
    if w and only != "glance":
        good = n = 0
        secs = []
        for t in [t for t in T if "facts" in t]:
            step(done, whole, "Describing the test pictures")
            try:
                a = tell(sp, _open(HERE / t["file"]), t.get("words", ""), "", t["kinds"][0], "en")
                x = fold(" ".join([a["about"], *a["details"]]))
                good += sum(bool(re.search(q, x)) for q in t["facts"])
                secs.append(a["secs"])
            except ValueError as e:
                if not secs and "describer" in str(e):
                    raise
            n += len(t["facts"])
            done += 1
        got[w["id"]] = {"right": round(good / max(1, n), 2), "seconds": round(sorted(secs)[len(secs) // 2], 1) if secs else 999, "at": int(time.time())}
        said.append(f"Describing: {good} of {n} facts found, {got[w['id']]['seconds']:.0f} seconds for one picture." if secs else "Describing did not work here.")
    choose(out, test=got)
    return " ".join(said)


# ---------- what the library does with it ----------
def _seen(out) -> list[dict]:
    if not (Path(out) / "sight.db").is_file():
        return []
    with Memory(out) as M:
        return M.rows()


def said(out) -> dict:
    """The words for the search: {pid: text}."""
    got = {}
    for r in _seen(out):
        if r["kind"] and r["kind"] not in ("empty", "text", "identity") and (r["own"] or r["sure"] >= .5):
            got.setdefault(r["pid"], []).append(f"{KINDS[r['kind']][0]} {ALSO.get(r['kind'], '')}")
        if r["about"]:
            got.setdefault(r["pid"], []).append(" ".join([r["about"], *r["details"]]))
    return {k: " ".join(dict.fromkeys(v)) for k, v in got.items()}


def settle(out, papers: list) -> int:
    """Files that stay without a subject get the one their pictures show, and pictures get their kind as a keyword. The words were asked first."""
    R, n = {}, 0
    poor = (settings(out)["test"].get("glance") or {"right": 1})["right"] < KEEP      # eyes that failed the test decide nothing
    for r in _seen(out):
        if poor and r["seen"] and not r["own"]:
            continue
        if r["kind"] and (r["own"] or r["sure"] >= .75):
            R.setdefault(r["pid"], []).append(r)
    for m in papers:
        rows = R.get(m["id"])
        if not rows or m.get("private"):
            continue
        alone = m["kind"] == "Picture"
        if alone and rows[0]["kind"] not in ("empty", "text"):
            name = KINDS[rows[0]["kind"]][0]
            m["sees"] = rows[0]["kind"]
            m["suggested"] = [name, *[k for k in m.get("suggested") or [] if fold(k) != fold(name)]][:8]
        if m.get("subject") == "Unsorted":
            votes = [SUBJECT[r["kind"]] for r in rows if r["kind"] in SUBJECT]
            best = max(set(votes), key=votes.count) if votes else ""
            if best and (alone or votes.count(best) >= 2 and votes.count(best) >= .6 * len(rows)):
                m["subject"], m["subject_sure"], n = best, .5, n + 1
    return n


# ---------- the quiet worker ----------
class Looker:
    """Sorts new pictures by itself, and describes some while the computer rests."""

    def __init__(self, out, sp, papers, busy=lambda: False, told=lambda pids: None):
        self.out, self.sp, self.papers, self.busy, self.told = Path(out), sp, papers, busy, told
        self.wake, self.end, self.now, self.say = threading.Event(), False, "", ""
        self.at, self.queue, self.drop, self.until = [0, 0], [], False, 0.0
        self.rested = (None, 0.0)               # the shelves as they were when nothing was left to look at, and when that was

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def ask(self, ids: list[str]) -> None:
        """The reader wants these described now."""
        with _L:
            self.queue += [i for i in ids if i not in self.queue][:200]
        self.wake.set()

    def stop(self) -> None:
        with _L:
            self.queue, self.drop = [], True

    def halt(self) -> None:
        """The reader stopped it in the list of works: what it does by itself rests for an hour."""
        self.stop()
        self.until = time.monotonic() + 3600

    def off(self) -> bool:
        return time.monotonic() < self.until

    def state(self) -> dict:
        return {"now": self.now, "at": self.at, "waiting": len(self.queue), "say": self.say}

    def _run(self):
        power.humble_thread()
        while not self.end:
            woke = self.wake.wait(20)
            self.wake.clear()
            try:
                self.turn(woke)
            except Exception as e:              # the pictures are never a reason for the library to stop
                self.now = ""
                print(f"The pictures could not be looked at: {type(e).__name__}: {e}", flush=True)
                time.sleep(30)

    def _news(self) -> tuple:
        """What the quiet work depends on. While it stays the same there is nothing to look for."""
        from . import logos, nearby
        s = settings(self.out)
        return (self.out / "data" / "library.js").stat().st_mtime_ns, logos.wanted(self.out), s["sort"], glance_ready(), "glance" in s["test"], nearby.there()

    def turn(self, woke=True) -> None:
        P = self.papers()
        if self.off() and not self.queue:
            return
        news = self._news()
        if woke or news != self.rested[0] or time.monotonic() - self.rested[1] > 900:
            self._quiet(P)
            if not (self.end or self.off() or self.queue or self.busy() or power.must_wait(0, True)) and news == self._news():
                self.rested = (news, time.monotonic())
        by = {p["id"]: p for p in pictures(P)} if self.queue or settings(self.out)["tell"] == "rest" else {}
        n = 0
        while self.queue and not self.end:
            with _L:
                i, n = self.queue.pop(0), n + 1
                self.at = [n, n + len(self.queue)]
            self._one(by.get(i), lambda: self.end)
        if settings(self.out)["tell"] != "rest" or not may_rest(self.out, self.sp)[0]:
            return
        calm = lambda: power.idle() > REST and (not power.battery()["has"] or power.battery()["plugged"]) and not self.busy() and not self.sp.talk.locked() and power.memory()[1] > 3
        if not calm():
            return
        with Memory(self.out) as M:
            R = {r["id"]: r for r in M.rows()}
        todo = sorted(((worth(by[i], r), i) for i, r in R.items() if i in by), reverse=True)
        for n, (w, i) in enumerate(todo, 1):
            if not w or self.end or self.queue or not calm():
                break
            self.at = [n, sum(1 for x, _ in todo if x)]
            self._one(by[i], lambda: self.end or power.idle() < 5)
        self.now = ""

    def _quiet(self, P: list) -> None:
        """What it does by itself: the kinds of pictures, the logos, what each file is, and who stands in it. Long reading runs in a process of its own, and all of it rests while new files are read."""
        from . import apart
        halt = lambda: self.end or self.off() or bool(self.queue) or self.busy()
        if glance_ready() and "glance" not in settings(self.out)["test"] and not self.busy():
            test(self.out, self.sp, only="glance")      # a few seconds, before anything is believed
        if settings(self.out)["sort"] and not self.busy() and not power.must_wait(0, glance_ready()):
            def step(n, whole):
                self.now, self.at = "sort", [n, whole]
            if look(self.out, P, halt, step, kind=True):
                self.told([])
            self.now = ""
        from . import logos
        if logos.wanted(self.out) and not self.busy() and not power.must_wait(0, True):
            def seen(n, whole):
                self.now, self.at = "logos", [n, whole]
            with apart.Helper() as H:
                logos.look(self.out, P, seen, lambda: halt() or not logos.wanted(self.out), H)
            self.now = ""
        if not self.busy() and not power.must_wait(0, True):
            from . import folk, gist
            def sorts(n, whole):
                self.now, self.at = "gist", [n, whole]
            with apart.Helper() as H:
                n = gist.look(self.out, P, sorts, halt, H)
            if n or gist.CHANGED:
                gist.CHANGED.clear()
                self.told([])
            def read(n, whole, _=""):
                self.now, self.at = "contacts", [n, whole]
            with apart.Helper() as H:
                from . import nearby
                if nearby.ready() and nearby.waiting(self.out, P):
                    def near(n, whole):
                        self.now, self.at = "near", [n, whole]
                    nearby.look(self.out, P, near, halt, H)
                if folk.from_files(self.out, read, halt, H):
                    folk.about(self.out)        # so that the page of the people is ready when it is opened
            self.now = ""

    def _one(self, p, halt):
        if not p:
            return
        self.now, self.say, self.drop = "tell", "", False
        try:
            for _ in range(6):
                while self.sp.talk.locked() and not halt() and not self.drop:
                    time.sleep(.5)
                try:
                    describe(self.out, self.sp, p, lambda: halt() or self.drop)
                    self.told([p["pid"]])
                    break
                except spirit.Later:            # Warqa was asked something in between
                    if halt() or self.drop:
                        break
        except ValueError as e:
            self.say = str(e)
        finally:
            self.now = ""


# ---------- for the page ----------
def part(i: str, sp) -> tuple[str, int]:
    """(ok, get or no; how much there is to fetch)"""
    if i == "glance":
        return ("ok", 0) if glance_ready() else ("no", 0) if not eyes.state()["can"] else ("get", glance_size())
    who = "mini" if i == "mini" else "mind"
    if seer(sp, who):
        return "ok", 0
    c = sp.near()
    if spirit.sys.platform not in spirit.ENGINE or who == "mind" and c and c.get("id") not in EYES:
        return "no", 0
    return "get", seer_size(sp, who)


def bring(i: str, sp, step) -> None:
    bring_glance(step) if i == "glance" else bring_seer(sp, step, "mini" if i == "mini" else "mind")


def about(srv, out, pics=False) -> dict:
    s, sp, rows = settings(out), srv.spirit, _seen(out)
    ok, why = may_rest(out, sp)
    w, n = seer(sp), {}
    for r in rows:
        if r["kind"]:
            n[r["kind"]] = n.get(r["kind"], 0) + 1
    get = srv.getter
    s.pop("own")
    got = {**s, "rest": [ok, why], "kinds": {k: v[0] for k, v in KINDS.items()}, "n": n, "all": len(rows), "seen": sum(bool(r["seen"]) for r in rows), "told": sum(bool(r["about"]) for r in rows),
           "parts": {i: dict(zip(("state", "size"), part(i, sp)), wait=i in get.wants(), now=get.now == i, at=get.at if get.now == i else None, say=(get.said.get(i) or [1, ""])[1]) for i in ("glance", "sight", "mini")},
           "with": w and {"id": w["id"], "name": w["name"]}, "slow": SLOW, "work": srv.looker.state(), "busy": srv.study.state}
    if pics:
        got["pics"] = [[r["id"], r["kind"] or "", r["sure"], r["own"], r["about"], r["details"], r["by"], r["mark"]] for r in rows]
    return got


def do(srv, out, d: dict) -> dict:
    what, mark = d.get("do"), str(d.get("mark") or "")
    if what == "set":
        if d.get("tell") == "rest" and not (r := may_rest(out, srv.spirit))[0]:
            raise ValueError(r[1])
        choose(out, **{k: d[k] for k in ("by", "sort", "tell") if k in d})
        srv.looker.wake.set()
    elif what == "bring":
        srv.getter.add([i for i in d.get("ids") or [] if i in ("glance", "sight", "mini")])
    elif what == "drop":                        # the files of a describer the reader does not want any more
        forget_seer(srv.spirit, "mini" if d.get("id") == "mini" else "mind")
    elif what == "test":
        srv.study.start(test_all, out, srv.spirit)
    elif what == "tell":
        if not seer(srv.spirit):
            raise ValueError("The describer is not here yet. Fetch it first.")
        srv.looker.ask([str(i) for i in d.get("ids") or []])
    elif what == "stop":
        srv.looker.stop()
    elif what in ("kind", "about") and mark:
        with Memory(out) as M:
            if what == "kind" and d.get("kind") in KINDS:
                M.db.execute("UPDATE pics SET kind = ?, sure = 1, own = 1 WHERE mark = ?", (d["kind"], mark))
            elif what == "about":
                t = " ".join(str(d.get("about") or "").split())[:400]
                M.db.execute("UPDATE pics SET about = ?, details = '[]', by = ?, tries = 9 WHERE mark = ?", (t, "you" if t else "", mark))
            own = settings(out)["own"]          # the reader's own words are kept with everything else that is theirs
            choose(out, own={**own, mark: {**own.get(mark, {}), what: d["kind"] if what == "kind" and d.get("kind") in KINDS else t if what == "about" else ""}})
            pids = [r[0] for r in M.db.execute("SELECT DISTINCT pid FROM places WHERE mark = ?", (mark,))]
        srv.looker.told(pids)
        srv.looker.told([])
    elif what == "find":
        return {"found": find(out, str(d.get("text") or "")[:200])}
    elif what == "alike" and mark:
        return {"found": alike(out, mark)}
    else:
        raise ValueError("The request could not be read.")
    return {}


def test_all(out, sp, step) -> str:
    return test(out, sp, step)
