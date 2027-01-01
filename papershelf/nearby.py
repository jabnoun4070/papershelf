"""Search by meaning: every part of a text becomes a point, and parts that say the same lie near each other, whatever words or language they use.

The points come from multilingual-e5-small (MIT, about 100 languages), 118 MB, on the processor. They are made once for each file, in the quiet hours of the program, and lie in near.db.
The words come first as before: this finds what the words do not find.
"""
from __future__ import annotations

import re
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import eyes
from .tokens import Pieces

HUB = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/main/"
FILES = {"e5-small.onnx": ("onnx/model_quantized.onnx", 118_308_185, "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193"),
         "e5-small.json": ("tokenizer.json", 17_082_730, "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39")}
READ = 1                                        # raised when the parts are cut in another way: everything is read again
LONG, MOST = 850, 40                            # letters of one part, and parts of one file
WIDE = 384
_LOCK, _KEPT = threading.RLock(), {}


def there() -> bool:
    return all((eyes.home() / f).is_file() for f in FILES)


def ready() -> bool:
    return there() and eyes._engine()


def size() -> int:
    return sum(v[1] for k, v in FILES.items() if not (eyes.home() / k).is_file())


def bring(step) -> str:
    eyes.add(*eyes.runtime(), only=("onnxruntime",))
    eyes.home().mkdir(parents=True, exist_ok=True)
    whole, done = size(), 0
    for name, (file, n, sha) in FILES.items():
        if not (eyes.home() / name).is_file():
            eyes.download(HUB + file, eyes.home() / name, n, lambda k, d=done: step((d + k) // 1_000_000, whole // 1_000_000), sha256=sha)
            done += n
    return "The library finds by meaning now."


# ---------- points ----------
@lru_cache(1)
def _pieces() -> Pieces:
    return Pieces.of_json(eyes.home() / "e5-small.json")


def points(texts: list[str], ask=False) -> np.ndarray:
    """One row of 384 numbers for each text. ask: these are questions, and not parts of a file."""
    p = _pieces()
    rows = [[0, *p.encode(("query: " if ask else "passage: ") + t)[:382], 2] for t in texts]
    out = np.zeros((len(rows), WIDE), np.float32)
    order = sorted(range(len(rows)), key=lambda i: len(rows[i]))      # those of one length together: nothing is worked out for empty places
    for k in range(0, len(order), 8):
        some = order[k:k + 8]
        n = max(len(rows[i]) for i in some)
        ids, mask = np.ones((len(some), n), np.int64), np.zeros((len(some), n), np.int64)
        for j, i in enumerate(some):
            ids[j, :len(rows[i])], mask[j, :len(rows[i])] = rows[i], 1
        with eyes._LOCK:
            h = eyes._s("e5-small.onnx").run(None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)})[0]
        v = (h * mask[:, :, None]).sum(1) / mask.sum(1, keepdims=True)
        out[some] = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    return out


def parts(m: dict, text: list) -> list[tuple[int, int, str]]:
    """(page, number of the passage, words) of what a file says: its card first, then its text in parts of some lines."""
    card = ". ".join(x for x in [m.get("title") or "", ", ".join(m.get("keywords") or []), " ".join((m.get("abstract") or "").split())[:600]] if x)
    got, run, at = [], "", None
    for i, t in enumerate(text):
        if t.get("r"):                          # a list of references says what others wrote
            continue
        s = " ".join(" ".join(x[4] for x in t["l"]).split())
        if len(re.findall(r"[^\W\d_]", s)) < 25:
            continue
        while s:
            if run and (len(run) + len(s) > LONG or at[0] != t["p"]):
                got.append((*at, run))
                run = ""
            if not run:
                at = (t["p"], i)
            cut = s if len(s) <= LONG else s[:max(s.rfind(" ", 0, LONG), LONG // 2)]
            run, s = f"{run} {cut}".strip(), s[len(cut):].strip()
    if run:
        got.append((*at, run))
    if len(got) > MOST:                         # a long book: its beginning, and the rest evenly
        got = got[:MOST // 4] + [got[MOST // 4 + round(k * (len(got) - 1 - MOST // 4) / (MOST - MOST // 4 - 1))] for k in range(MOST - MOST // 4)]
    return ([(1, -1, card)] if len(card) > 8 else []) + got


# ---------- what is kept ----------
class Near:
    def __init__(self, out):
        self.out = Path(out)
        self.db = sqlite3.connect(self.out / "near.db", timeout=30)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("CREATE TABLE IF NOT EXISTS books(id TEXT PRIMARY KEY, stamp TEXT, n INTEGER);"
                              "CREATE TABLE IF NOT EXISTS points(id TEXT, page INTEGER, i INTEGER, v BLOB);CREATE INDEX IF NOT EXISTS points_id ON points(id);")

    def __enter__(self):
        return self

    def __exit__(self, kind, *a):
        try:
            self.db.rollback() if kind else self.db.commit()
        finally:
            self.db.close()


def _stamp(out, m: dict) -> str:
    try:
        return f"{READ}.{(Path(out) / 'papers' / m['id'] / 'text.json').stat().st_mtime_ns}"
    except OSError:
        return ""


def waiting(out, papers: list) -> list[dict]:
    """The books that have no points yet, the newest first. Private ones, and older versions of a file, stay out."""
    with Near(out) as N:
        have = dict(N.db.execute("SELECT id, stamp FROM books"))
    got = [m for m in papers if not m.get("private") and not m.get("edition_of") and (s := _stamp(out, m)) and have.get(m["id"]) != s]
    return sorted(got, key=lambda m: -(m.get("changed") or 0))


def look(out, papers: list, step=lambda *a: None, stop=lambda: False, helper=None) -> int:
    """Give every new book its points, and take away those of the books that are gone."""
    from .keeper import Stopped
    here = {m["id"] for m in papers if not m.get("private")}
    with Near(out) as N:
        gone = [(i,) for i, in N.db.execute("SELECT id FROM books") if i not in here]
        N.db.executemany("DELETE FROM points WHERE id = ?", gone)
        N.db.executemany("DELETE FROM books WHERE id = ?", gone)
    todo, n = waiting(out, papers), 0

    def tell(*_):
        if stop():
            raise Stopped
        step(n, len(todo))
    for k in range(0, len(todo), 12):           # kept after every dozen, so that a stop loses little
        some = todo[k:k + 12]
        try:
            tell()
            got = helper.call("nearby:read", str(out), [m["id"] for m in some], step=tell) if helper else read(out, [m["id"] for m in some], tell)
        except Stopped:
            break
        with Near(out) as N:
            for m in some:
                rows = got.get(m["id"]) or []
                N.db.execute("DELETE FROM points WHERE id = ?", (m["id"],))
                N.db.executemany("INSERT INTO points VALUES (?,?,?,?)", [(m["id"], p, i, v) for p, i, v in rows])
                N.db.execute("INSERT OR REPLACE INTO books VALUES (?,?,?)", (m["id"], _stamp(out, m), len(rows)))
        n += len(some)
    return n


def read(out, ids: list, step) -> dict:
    """{book: [(page, passage, point)]}. Runs in a process of its own; nothing is written here."""
    from .library import read_json
    from .remind import _script
    of, got = {m["id"]: m for m in _script(out, "library.js").get("papers", [])}, {}
    for k, i in enumerate(ids):
        step(k, len(ids))
        if i not in of:
            continue
        try:
            l = parts(of[i], read_json(Path(out) / "papers" / i / "text.json", []))
            v = np.clip(np.rint(points([t for _, _, t in l]) * 400), -127, 127).astype(np.int8) if l else []
            got[i] = [(p, n, x.tobytes()) for (p, n, _), x in zip(l, v)]
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"The meaning of a file could not be read: {type(e).__name__}", flush=True)
            got[i] = []
    return got


def _all(out) -> tuple:
    """All points as one table, read again only when they changed."""
    f = Path(out) / "near.db"
    with _LOCK:
        with Near(out) as N:
            mark = (str(f), N.db.execute("SELECT count(*), total(n), max(stamp) FROM books").fetchone())
            if _KEPT.get("mark") != mark:
                rows = N.db.execute("SELECT id, page, i, v FROM points").fetchall()
                _KEPT.update(mark=mark, of=[r[:3] for r in rows], v=np.frombuffer(b"".join(r[3] for r in rows), np.int8).reshape(-1, WIDE).astype(np.float32) / 400 if rows else np.zeros((0, WIDE), np.float32))
        return _KEPT["of"], _KEPT["v"]


@lru_cache(64)
def _ask(q: str) -> np.ndarray:
    return points([q], ask=True)[0]


# Everyday questions about nothing in particular. A part that lies near all of them says little by being near one: so short scraps do not win,
# and a question in French or Arabic is compared with others in its own language, and not with the language of the file.
PLAIN = {"en": "what is the price of a ticket|who wrote this letter|when is the next meeting|how do I repair a bicycle|a recipe with eggs|the weather in winter|results of the exam|how does a computer network work|list of students|which medicine helps against pain|history of a small town|rules of a game|how to learn a language|the contract of a worker|a picture of a family|what do plants need|speed of a train|an invoice for a customer|why is the sky blue|music for children|the law about taxes|how is steel made|a map of the country|exercises about equations",
         "fr": "quel est le prix d'un billet|qui a écrit cette lettre|quand a lieu la prochaine réunion|comment réparer un vélo|une recette avec des oeufs|le temps en hiver|résultats de l'examen|comment fonctionne un réseau informatique|liste des étudiants|quel médicament aide contre la douleur|histoire d'une petite ville|règles d'un jeu|comment apprendre une langue|le contrat d'un employé|une photo de famille|de quoi les plantes ont besoin|vitesse d'un train|une facture pour un client|pourquoi le ciel est bleu|musique pour enfants|la loi sur les impôts|comment fabrique-t-on l'acier|une carte du pays|exercices sur les équations",
         "ar": "ما هو ثمن التذكرة|من كتب هذه الرسالة|متى يكون الاجتماع القادم|كيف أصلح الدراجة|وصفة بالبيض|الطقس في الشتاء|نتائج الامتحان|كيف تعمل شبكة الحواسيب|قائمة الطلبة|أي دواء يخفف الألم|تاريخ مدينة صغيرة|قواعد اللعبة|كيف أتعلم لغة|عقد عمل|صورة عائلية|ماذا تحتاج النباتات|سرعة القطار|فاتورة لحريف|لماذا السماء زرقاء|موسيقى للأطفال|قانون الضرائب|كيف يصنع الفولاذ|خريطة البلاد|تمارين حول المعادلات"}
CLEAR = 4.2                                     # so far above the rest the best part has to stand, or the library has nothing like it
FRENCH = re.compile(r"(?i)\b(?:qu(?:e|i|el|els|elle|elles|and|oi)|comment|pourquoi|où|de|le|la|les|des|du|une?|est|dans|pour|sur|avec|mes|mon|ma)\b|\b[dlqnsj]['’]|[éèêàçùœ]")


def tongue(q: str) -> str:
    return "ar" if re.search("[\u0620-\u064a]", q) else "fr" if len(FRENCH.findall(q)) > len(re.findall(r"(?i)\b(?:the|of|is|are|what|how|who|which|when|why|in|to|and|for|with|do|does)\b", q)) else "en"


def _usual(lang: str, v: np.ndarray) -> np.ndarray:
    """How near each part lies to questions about anything: the mean of its ten nearest."""
    with _LOCK:
        had = _KEPT.setdefault("usual", {})
        if lang not in had or len(had[lang]) != len(v) or had.get("of") != _KEPT.get("mark"):
            if had.get("of") != _KEPT.get("mark"):
                had.clear()
                had["of"] = _KEPT.get("mark")
            had[lang] = np.sort(v @ _plain(lang).T, 1)[:, -10:].mean(1)
        return had[lang]


@lru_cache(3)
def _plain(lang: str) -> np.ndarray:
    return points(PLAIN[lang].split("|"), ask=True)


def find(out, q: str, most=12, only="", each=2, clear=CLEAR) -> list[dict]:
    """[{id, page, i, score, sure}]: the parts that say what is asked, the best first, at most two of one book. Empty when nothing stands out, or when the meaning was not read yet."""
    if not ready() or not (Path(out) / "near.db").is_file() or len(re.findall(r"\w", q)) < 3:
        return []
    of, v = _all(out)
    if not len(of):
        return []
    q = " ".join(q.split())[:400]
    s = v @ _ask(q) - _usual(tongue(q), v)
    if only:
        mine = np.array([i == only for i, _, _ in of])
        s = np.where(mine, s, -9)
    far = s[s > -8]
    if not len(far):
        return []
    mid, wide = float(far.mean()), float(far.std()) or 1.0
    got, n = [], {}
    for k in np.argsort(-s)[:most * 8]:
        z = (float(s[k]) - mid) / wide
        if s[k] < -8 or not only and len(far) > 60 and (s[k] <= 0 or z < clear - 1.4 or not got and z < clear):
            break
        i, page, at = of[k]
        if n.get(i, 0) < (most if only else each):
            n[i] = n.get(i, 0) + 1
            got.append({"id": i, "page": page, "i": at, "score": round(float(s[k]), 4), "sure": round(z, 2)})
        if len(got) >= most:
            break
    return got


def rows(out, q: str, skip=(), most=12, only="", clear=CLEAR) -> list[dict]:
    """The same in the form of the other search, with the words that stand there."""
    from .library import read_json
    got, texts = [], {}
    for h in find(out, q, most + len(skip), only, clear=clear):
        if h["id"] in skip:
            continue
        r = {"id": h["id"], "kind": "text", "i": max(0, h["i"]), "page": h["page"], "score": round(60 * h["score"], 3), "sense": 1, "sure": h["sure"], "terms": []}
        if h["i"] < 0:
            r.update(kind="paper", i=0, body="")
        else:
            t = texts.setdefault(h["id"], read_json(Path(out) / "papers" / h["id"] / "text.json", []))
            r["body"] = " ".join(" ".join(x[4] for x in p["l"]) for p in t[h["i"]:h["i"] + 4] if p["p"] == h["page"])[:LONG + 200]
            if not r["body"]:
                continue
        got.append(r)
        if len(got) >= most:
            break
    return got


def about(out) -> dict:
    """For the page: is it here, and how many books have their points."""
    try:
        with Near(out) as N:
            n = N.db.execute("SELECT count(*) FROM books").fetchone()[0]
    except sqlite3.Error:
        n = 0
    return {"ready": ready(), "can": eyes.state()["can"], "size": size(), "books": n}
