"""The tray of the quick panel: files that were dropped, what to do with them, and what came out.

A dropped file is only read. It does not enter the library, and results wait in the library's own folder until the reader takes them.
The work is done in a process of its own: a broken file cannot stop the library, and the next file is taken all the same.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time
import zipfile
from pathlib import Path

from . import faults, vault
from .library import digest, original, paper_file, read_json, write_json
from .sniff import identify

KEEP_DAYS, KEEP_JOBS = 14, 60
MOST = 500                                      # files in one go
ID = re.compile(r"[0-9a-f]{10}")
BOOK = re.compile(r"[0-9a-f]{12}")
DOES = {"convert", "extract", "analyse", "annotate", "summarise", "readable", "redraw", "pages", "split", "smaller", "lock", "clean", "join", "compare", "translate"}
READY = [
    {"id": "word", "name": "To Word", "steps": [{"do": "convert", "to": ["docx"]}]},
    {"id": "card", "name": "Card of a paper", "steps": [{"do": "analyse", "to": ["html"]}, {"do": "summarise", "size": "middle", "to": ["docx"]}, {"do": "annotate", "fields": ["title", "authors", "year", "doi", "arxiv", "keywords", "abstract", "sections", "tables", "figures", "references"]}, {"do": "extract", "what": ["references"], "refs": ["bib"]}]},
    {"id": "tables", "name": "All tables to Excel", "steps": [{"do": "extract", "what": ["tables"], "tables": ["xlsx"]}]},
    {"id": "talk", "name": "Slides for a talk", "steps": [{"do": "convert", "to": ["pptx"]}, {"do": "extract", "what": ["figures"]}]},
    {"id": "source", "name": "LaTeX to go on writing", "steps": [{"do": "convert", "to": ["tex"]}, {"do": "extract", "what": ["references"], "refs": ["bib"]}]},
    {"id": "data", "name": "Text and JSON for a dataset", "steps": [{"do": "convert", "to": ["txt"]}, {"do": "annotate", "fields": ["title", "language", "kind", "sections", "sentences"]}]}]


def root(out) -> Path:
    return Path(out) / "quick"


def checked(steps) -> list[dict]:
    """Only known tasks with known choices pass."""
    from .tasks import FIELDS
    from .write import FORMATS
    if not isinstance(steps, list) or not 0 < len(steps) <= 20:
        raise ValueError("Choose what to do first.")
    out = []
    some = lambda v, known: [x for x in (v if isinstance(v, list) else []) if x in known]
    for s in steps:
        if not isinstance(s, dict) or s.get("do") not in DOES:
            raise ValueError("This task is unknown.")
        k: dict = {"do": s["do"]}
        if s["do"] in ("convert", "analyse", "summarise"):
            k["to"] = some(s.get("to"), FORMATS)
            if s["do"] == "convert" and not k["to"]:
                raise ValueError("Choose at least one format.")
        if s["do"] == "convert" and s.get("look") == "clean":
            k["look"] = "clean"                  # the text alone, and not the look of the page
        if s["do"] in ("convert", "translate"):
            from .tongues import LANG
            k["lang"] = s.get("lang") if s.get("lang") in LANG else ""
            if s["do"] == "translate":
                k["to"] = some(s.get("to"), ("same", "docx", "pdf"))
                if s.get("by") == "mind":
                    k["by"] = "mind"
                if not k["lang"] or not k["to"]:
                    raise ValueError("Choose a language and a format.")
        if s["do"] == "extract":
            k["what"] = some(s.get("what"), ("tables", "figures", "pictures", "equations", "references", "text", "code", "links", "outline", "pages"))
            k["tables"], k["refs"] = some(s.get("tables"), ("xlsx", "csv", "tex", "md", "docx", "json", "html", "png")), some(s.get("refs"), ("bib", "ris", "json", "txt"))
            if not k["what"]:
                raise ValueError("Choose what to take out.")
        if s["do"] == "annotate":
            k["fields"] = some(s.get("fields"), FIELDS)
            k["own"] = [str(x).strip()[:80] for x in (s.get("own") if isinstance(s.get("own"), list) else []) if str(x).strip()][:20]
            k["places"], k["pictures"], k["one"] = bool(s.get("places")), bool(s.get("pictures")), bool(s.get("one"))
            if not k["fields"] and not k["own"]:
                raise ValueError("Choose at least one field.")
        if s["do"] == "summarise":
            k["size"] = s.get("size") if s.get("size") in ("short", "middle", "long") else "middle"
        if s["do"] == "pages":
            k["pages"] = str(s.get("pages") or "")[:300]
        if s["do"] == "split":
            k["each"] = max(1, min(1000, int(s.get("each") or 1)))
        if s["do"] == "lock":
            k["word"] = str(s.get("word") or "")[:200]
            if len(k["word"]) < 6:
                raise ValueError("Choose a password with at least 6 characters.")
        out.append(k)
    return out


class Tray:
    def __init__(self, out: Path):
        self.out, self.root = Path(out), root(out)
        self.lock, self.wake, self.queue, self.pool, self.end = threading.RLock(), threading.Event(), [], None, None
        self.stops: set = set()
        self.shut = False
        self.runner = None
        for f in self.root.glob("jobs/*/job.json"):      # work that was cut by closing the program
            j = read_json(f, {})
            if j.get("state") in ("waiting", "busy"):
                if j.get("again", 0) < 2 and all(x.get("book") or Path(str(x.get("path"))).is_file() for x in j.get("inputs") or []):
                    write_json(f, {**j, "state": "waiting", "now": "", "again": j.get("again", 0) + 1})      # it goes on with the file where it was
                    self.queue.append((j.get("at", 0), j["id"]))
                else:                           # it was cut twice: perhaps it is the reason
                    write_json(f, {**j, "state": "stopped", "now": ""})
        self.queue = [i for _, i in sorted(self.queue)]
        self.tidy()

    def go_on(self):
        """The tasks that the last closing has cut, after the start."""
        with self.lock:
            if self.queue and not self.runner:
                self.runner = threading.Thread(target=self._run, daemon=True)
                self.runner.start()

    # ---------- what comes in

    def take(self, name: str, size: int, stream) -> dict:
        i = secrets.token_hex(5)
        d = self.root / "in" / i
        d.mkdir(parents=True)
        p = d / name
        try:
            with open(p, "wb") as f:
                left = size
                while left > 0:
                    b = stream.read(min(left, 1 << 20))
                    if not b:
                        raise ConnectionError
                    left -= len(b)
                    f.write(b)
        except BaseException:
            shutil.rmtree(d, ignore_errors=True)
            raise
        return self.about({"file": i})

    def point(self, paths) -> list[dict]:
        """Files of this computer, named by the Send to menu or by a search. They are read where they are."""
        out = []
        for p in paths[:MOST]:
            p = Path(str(p))
            files = sorted(f for f in p.rglob("*") if f.is_file() and not f.name.startswith((".", "~$")))[:MOST] if p.is_dir() else [p] if p.is_file() else []
            for f in files:
                i = secrets.token_hex(5)
                (self.root / "in" / i).mkdir(parents=True)
                write_json(self.root / "in" / i / "path.json", {"path": str(f)})
                out.append(self.about({"file": i}))
        return out[:MOST]

    def path(self, i: str) -> Path | None:
        d = self.root / "in" / i
        if not ID.fullmatch(str(i)) or not d.is_dir():
            return None
        far = read_json(d / "path.json", {}).get("path")
        p = Path(far) if far else next((f for f in d.iterdir()), None)
        return p if p and p.is_file() else None

    def about(self, ref: dict) -> dict:
        p = self.path(ref["file"])
        if not p:
            return {**ref, "gone": True, "name": ""}
        try:
            what = identify(p)
            return {**ref, "name": p.name, "size": p.stat().st_size, "what": what.what, "family": what.family}
        except OSError:
            return {**ref, "gone": True, "name": p.name}

    # ---------- the work

    def start(self, inputs, steps, name="") -> dict:
        steps = checked(steps)
        if not isinstance(inputs, list) or not 0 < len(inputs) <= MOST:
            raise ValueError("Add a file or a book first.")
        got = []
        for x in inputs:
            if isinstance(x, dict) and ID.fullmatch(str(x.get("file"))) and (p := self.path(x["file"])):
                got.append({"path": str(p), "name": p.name})
            elif isinstance(x, dict) and BOOK.fullmatch(str(x.get("book"))):
                got.append({"book": x["book"], "name": str(x.get("name") or "")[:200]})
            else:
                raise ValueError("A file is no longer there. Add it again.")
        for s in steps:
            if s["do"] == "compare" and len(got) != 2:
                raise ValueError("To compare, add exactly two files: first the old one, then the new one.")
            if s["do"] == "join" and len(got) < 2:
                raise ValueError("To join, add at least two files.")
        i = secrets.token_hex(5)
        d = self.root / "jobs" / i
        d.mkdir(parents=True)
        job = {"id": i, "at": time.time(), "name": str(name)[:80], "state": "waiting", "now": "", "done": 0, "total": len(got), "inputs": got, "steps": steps, "items": []}
        write_json(d / "job.json", job)
        with self.lock:
            self.queue.append(i)
            if not self.runner or not self.runner.is_alive():
                self.runner = threading.Thread(target=self._run, daemon=True)
                self.runner.start()
            self.wake.set()
        return self.job(i)

    def _run(self):
        from concurrent.futures.process import BrokenProcessPool
        while True:
            with self.lock:
                if not self.queue:
                    self.wake.clear()
                    self._rest()
                    self.runner = None
                    return
                i = self.queue.pop(0)
            f = self.root / "jobs" / i / "job.json"
            at = len(read_json(f, {}).get("items") or [])        # not from the beginning when it was cut before
            while True:
                try:
                    at = self._pool().submit(work, str(self.out), i, at).result()
                    break
                except BrokenProcessPool:       # this file broke its reader: say so, and go on with the next one
                    if self.shut:
                        return
                    self.pool = None
                    j = read_json(f, {})
                    if i in self.stops:
                        break
                    faults.keep("tray", None, "A file broke the program that reads it.", kind="Crash", code=[s.get("do") for s in j.get("steps") or []])
                    n = len(j.get("items", []))
                    j.setdefault("items", []).append({"name": j["inputs"][n]["name"] if n < len(j["inputs"]) else "", "error": "This file broke the program that reads it. It was left out."})
                    j["done"] = at = len(j["items"])
                    write_json(f, j)
                    if at > len(j["inputs"]):
                        break
                except Exception as e:
                    faults.caught("tray")
                    j = read_json(f, {})
                    write_json(f, {**j, "state": "failed", "now": "", "error": f"The work stopped ({type(e).__name__}). Your files are unchanged."})
                    break
            j = read_json(f, {})
            if i in self.stops:
                self.stops.discard(i)
                write_json(f, {**j, "state": "stopped", "now": ""})
            elif j.get("state") == "busy":
                write_json(f, {**j, "state": "done", "now": ""})

    def _pool(self):
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor

        from .power import _born
        with self.lock:
            if self.end:
                self.end.cancel()
                self.end = None
            if not self.pool:
                self.pool = ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn"), initializer=_born, initargs=(2,))
            return self.pool

    def _rest(self, seconds=180):
        """The process stays warm for a while, so the next small task answers at once."""
        if self.end:
            self.end.cancel()
        self.end = threading.Timer(seconds, self.close)
        self.end.daemon = True
        self.end.start()

    def close(self):
        with self.lock:
            if self.pool and not self.runner:
                self.pool.shutdown(wait=False, cancel_futures=True)
                self.pool = None

    def end_now(self) -> None:
        """The program closes. What is not finished stays as it is, and goes on after the next start."""
        self.shut = True
        with self.lock:
            for p in list((self.pool._processes or {}).values()) if self.pool else []:
                p.terminate()

    def stop(self, i: str) -> None:
        with self.lock:
            if i in self.queue:
                self.queue.remove(i)
                f = self.root / "jobs" / i / "job.json"
                write_json(f, {**read_json(f, {}), "state": "stopped"})
            elif self.job(i).get("state") == "busy" and self.pool:
                self.stops.add(i)
                for p in list((self.pool._processes or {}).values()):
                    p.terminate()

    # ---------- what came out

    def job(self, i: str) -> dict:
        if not ID.fullmatch(str(i)):
            raise ValueError("This work was not found.")
        j = read_json(self.root / "jobs" / i / "job.json", None)
        if not j:
            raise ValueError("This work was not found.")
        for x in j["inputs"]:
            x.pop("path", None)
        for s in j["steps"]:
            s.pop("word", None)
        return j

    def jobs(self) -> list[dict]:
        out = []
        for f in self.root.glob("jobs/*/job.json"):
            try:
                out.append(self.job(f.parent.name))
            except ValueError:
                pass
        return sorted(out, key=lambda j: -j["at"])[:KEEP_JOBS]

    def result(self, i: str, item, k) -> Path:
        j = self.job(i)
        base = self.root / "jobs" / i / "files"
        try:
            p = base / j["items"][int(item)]["files"][int(k)]["path"]
        except (IndexError, KeyError, ValueError):
            raise ValueError("This file was not found.") from None
        if base.resolve() not in p.resolve().parents or not p.is_file():
            raise ValueError("This file was not found.")
        return p

    def all(self, i: str) -> Path:
        """Everything of one job as a zip."""
        j = self.job(i)
        d = self.root / "jobs" / i
        t = d / f"{_safe(j['name'] or 'Papershelf results')}.zip"
        if not t.exists():
            part = d / "all.part"
            with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
                for f in sorted((d / "files").rglob("*")):
                    if f.is_file():
                        z.write(f, f.relative_to(d / "files").as_posix())
            os.replace(part, t)
        return t

    def drop(self, i: str) -> None:
        self.job(i)
        self.stop(i)
        shutil.rmtree(self.root / "jobs" / i, ignore_errors=True)

    def tidy(self) -> None:
        now = time.time()
        for j in self.jobs()[KEEP_JOBS:] + [j for j in self.jobs() if now - j["at"] > KEEP_DAYS * 86400]:
            shutil.rmtree(self.root / "jobs" / j["id"], ignore_errors=True)
        for d in [*self.root.glob("in/*"), *self.root.glob("place/*")]:
            if now - d.stat().st_mtime > 7 * 86400:
                shutil.rmtree(d, ignore_errors=True)

    # ---------- recipes

    def recipes(self) -> list[dict]:
        return vault.load(self.out / "recipes.json", {}).get("list", [])

    def keep(self, name: str, steps) -> list[dict]:
        name = " ".join(str(name or "").split())[:60]
        if not name:
            raise ValueError("Give the recipe a name.")
        steps = checked(steps)
        for s in steps:
            s.pop("word", None)                 # a password is never kept
        if any(s["do"] == "lock" for s in steps):
            raise ValueError("A recipe cannot hold a password. Take the lock out first.")
        r = [x for x in self.recipes() if x["name"].lower() != name.lower()] + [{"id": secrets.token_hex(5), "name": name, "steps": steps}]
        vault.save(self.out / "recipes.json", {"list": r[-60:]})
        return self.recipes()

    def forget(self, i: str) -> list[dict]:
        vault.save(self.out / "recipes.json", {"list": [x for x in self.recipes() if x["id"] != i]})
        return self.recipes()


def _safe(t: str, most=80) -> str:
    from .spells import safe
    return safe(t, most)


# ---------------------------------------------------------------- in the other process

def _doc(out: Path, x: dict, place: Path, tell):
    """The clean structure of a dropped file or of a book, with the reader's own corrections."""
    from . import fixes, parts
    from .parts import from_pages, read
    if "path" in x:
        p = Path(x["path"])
        if not p.is_file():
            raise ValueError("The file is no longer there.")
        here = place / "place" / digest(p)
        here.mkdir(parents=True, exist_ok=True)
        os.utime(here)
        d = read(p, x["name"], place=here, tell=tell)
        return d, p
    pid = x["book"]
    data = (out / "data" / "library.js").read_text(encoding="utf-8")
    m = next((m for m in json.loads(data[data.index("=") + 1:-1])["papers"] if m["id"] == pid), None)
    if not m:
        raise ValueError("This book is no longer in the library.")
    if m.get("private"):
        raise ValueError("This book is private, so the library does not open it. Drop the file itself here if you want to work on it.")
    own = read_json(out / "user.json", {}).get(pid, {})
    mine = {k: v for k, v in own.items() if k in ("title", "authors", "year", "kind", "subject") and v}
    p = original(out, pid)
    if p and identify(p).family not in ("pdf", "picture", "database", "array", "parquet", "calendar", "archive", "media", "vector"):
        here = place / "place" / digest(p)
        here.mkdir(parents=True, exist_ok=True)
        d = read(p, p.name, place=here, tell=tell)
        d.__dict__.update(mine)
        return d, p
    f = paper_file(out, pid) or next((q for q in (out / "papers" / pid / "readable.pdf", out / "papers" / pid / "source.pdf") if q.exists()), None)
    if not f:
        raise ValueError("The file of this book was not found.")
    m.update(mine)
    items = fixes.of(out, pid)
    m["items"], m["formulas"] = [i for i in items if i["kind"] in ("figure", "table")], [i for i in items if i["kind"] == "equation" and i.get("latex")]
    d = from_pages(f, m, read_json(out / "papers" / pid / "refs.json", []), out / "papers" / pid)
    d.what, d.name = m.get("what") or "PDF", p.name if p else m["title"]
    return parts.finish(d), p or f


def work(out: str, i: str, at: int) -> int:
    """Do one job, from its file number `at`. The state is written after every step, so the page can follow it."""
    from . import receipt, tasks, write
    out = Path(out)
    place = root(out)
    f = place / "jobs" / i / "job.json"
    files = f.parent / "files"
    files.mkdir(exist_ok=True)
    job = read_json(f, {})
    job["state"] = "busy"
    last = [0.0]

    def save(now=None, force=True):
        if now is not None:
            job["now"] = now
        if force or time.time() - last[0] > .25:
            last[0] = time.time()
            write_json(f, job)
    each = [s for s in job["steps"] if s["do"] not in ("join", "compare")]
    group = [s for s in job["steps"] if s["do"] in ("join", "compare")]
    many = len(job["inputs"]) > 1
    docs: dict = {}
    job["total"] = len(job["inputs"]) + (1 if group else 0) if each else len(job["inputs"]) + 1
    save()
    rows = read_json(f.parent / "rows.json", {"analyse": [], "annotate": []})
    for n, x in enumerate(job["inputs"]):
        if n < at:
            continue
        item: dict = {"name": x["name"], "files": [], "receipts": [], "say": []}
        folder = files / _free_name(files, _safe(Path(x["name"]).stem, 60)) if many and each else files
        folder.mkdir(parents=True, exist_ok=True)
        try:
            save(f"Reading {x['name']}")
            whole = any(s["do"] in ("convert", "extract", "analyse", "annotate", "summarise", "compare", "translate") for s in job["steps"])
            d, src = _doc(out, x, place, lambda t: save(f"{x['name']}: {t}", False)) if whole else (None, _path(out, x))
            if d and "book" in x:
                item["name"] = x["name"] = d.title
            if group:
                docs[n] = (d, src)
            base = _safe(Path(x["name"]).stem if "path" in x else d.title if d else x["name"], 80)
            for s in each:
                save(f"{item['name']}: {SAYS[s['do']]}")
                try:
                    _do(s, d, src, base, folder, files, item, rows, out, x, place, tasks, write, receipt, lambda t: save(f"{item['name']}: {t}", False))
                except ValueError as e:
                    item["say"].append({"do": s["do"], "bad": str(e)})
                except Exception as e:
                    faults.caught("tray")
                    item["say"].append({"do": s["do"], "bad": f"This step failed ({type(e).__name__}). The other steps went on."})
        except ValueError as e:
            item["error"] = str(e)
        except Exception as e:
            faults.caught("tray")
            item["error"] = f"This file could not be read ({type(e).__name__})."
        job["items"].append(item)
        job["done"] = n + 1
        write_json(f.parent / "rows.json", rows)
        save()
    if many and (rows["analyse"] or any(s.get("one") for s in each)):
        _together(job, rows, files, write)
    for s in group:
        save(SAYS[s["do"]])
        item = {"name": "All files", "group": True, "files": [], "receipts": [], "say": []}
        try:
            if s["do"] == "compare":
                a, b = docs.get(0), docs.get(1)
                if not a or not b:
                    raise ValueError("One of the two files could not be read, so there is nothing to compare.")
                t = files / f"{_safe(b[0].title, 70)}, what changed.html"
                r = tasks.compare(a[0], b[0], t)
                item["say"].append({"do": "compare", "say": r["say"]})
                _add(item, files, t)
            else:
                srcs, names = [], []
                for n, x in enumerate(job["inputs"]):
                    srcs.append(_as_pdf(docs.get(n) or (None, _path(out, x)), out, x, place, f.parent / "tmp"))
                    names.append(Path(x["name"]).stem)
                t = files / f"{_safe(names[0], 60)} and {len(names) - 1} more.pdf"
                item["say"].append({"do": "join", "say": tasks.join(srcs, names, t)})
                _add(item, files, t)
        except ValueError as e:
            item["error"] = str(e)
        except Exception as e:
            faults.caught("tray")
            item["error"] = f"It failed ({type(e).__name__}). Your files are unchanged."
        job["items"].append(item)
        job["done"] = job["total"]
        save()
    shutil.rmtree(f.parent / "tmp", ignore_errors=True)
    for wait in (.1, .4, 1, 0):                 # Windows refuses while the page is reading it, and the finished work must not be called a failure for that
        try:
            (f.parent / "rows.json").unlink(missing_ok=True)
            break
        except OSError:
            time.sleep(wait)
    job["done"], job["state"], job["now"] = job["total"], "done", ""
    for s in job["steps"]:
        s.pop("word", None)
    save()
    return len(job["inputs"])


SAYS = {"convert": "Converting", "translate": "Translating", "extract": "Taking things out", "analyse": "Analysing", "annotate": "Writing the JSON", "summarise": "Summarising", "readable": "Reading the scan", "redraw": "Drawing the page again", "pages": "Choosing the pages", "split": "Splitting", "smaller": "Making it smaller", "lock": "Locking", "clean": "Removing hidden details", "join": "Joining", "compare": "Comparing"}


def _free_name(folder: Path, name: str) -> str:
    n, k = name, 2
    while (folder / n).exists():
        n, k = f"{name} ({k})", k + 1
    return n


def _add(item, files, p: Path):
    item["files"].append({"path": p.relative_to(files).as_posix(), "name": p.name, "size": p.stat().st_size})


def _path(out, x) -> Path:
    p = Path(x["path"]) if "path" in x else original(out, x["book"]) or paper_file(out, x["book"])
    if not p or not p.is_file():
        raise ValueError("The file is no longer there.")
    return p


def _as_pdf(got, out, x, place, tmp) -> Path:
    """The pages of any file, for the tasks that work on pages."""
    from . import ocr, office, write
    d, src = got
    k = identify(src)
    if k.family == "pdf":
        return src
    tmp.mkdir(exist_ok=True)
    t = tmp / f"{digest(src)}.pdf"
    if t.exists():
        return t
    if k.family == "picture":
        ocr.images_to_pdf([src], t)
    elif k.family in ("word", "slides", "sheet") and office.to_pdf(src, t, k.family == "slides"):
        pass
    else:
        if not d:
            d, _ = _doc(out, x, place, lambda t: None)
        write.pdf(d, t)
    return t


def _do(s, d, src, base, folder, files, item, rows, out, x, place, tasks, write, receipt, tell):
    from .tasks import _free
    do = s["do"]
    if do == "translate" or do == "convert" and s.get("lang"):
        _translate(s, d, src, base, folder, files, item, out, x, tell)
    elif do == "convert":
        for to in s["to"]:
            end, title, fn = write.FORMATS[to]
            if to == "pdf" and identify(src).family == "pdf":
                item["say"].append({"do": do, "bad": "This file is a PDF already."})
                continue
            tell(f"Writing {title}")
            end = write.ending(d, to)
            p = _free(folder, base + (f" ({title})" if end == ".zip" else "") + end)
            try:
                same = _twin(src, d, out, x, place, files.parent / "tmp", p, tell) if to == "docx" and s.get("look") != "clean" and identify(src).family in ("pdf", "picture") else None
                notes = fn(d, p, source=src) if same is None else []
            except ValueError as e:
                p.unlink(missing_ok=True)
                item["say"].append({"do": do, "bad": f"{title}: {e}"})
                continue
            r = same or receipt.check(d, p, to)
            r.update(title=title, file=len(item["files"]), notes=[*notes, *r["notes"]])
            item["receipts"].append(r)
            _add(item, files, p)
    elif do == "extract":
        made, none = tasks.extract(d, s["what"], s["tables"], s["refs"], folder, src)
        for p in made:
            _add(item, files, p)
        if made:
            item["say"].append({"do": do, "say": f"{len(made)} file{'s' if len(made) > 1 else ''} taken out."})
        for n in none:
            item["say"].append({"do": do, "none": n})
    elif do == "analyse":
        v = tasks.analyse(d)
        item["analysis"] = {k: a for k, a in v.items() if k not in ("title", "authors")}
        rows["analyse"].append({"file": x["name"], **{k: a for k, a in v.items() if not isinstance(a, (list, dict))}, "to check": len(v.get("to check", []))})
        rep = tasks.report(d, v)
        for to in s.get("to") or []:
            if to == "json":
                p = _free(folder, f"{base}, analysis.json")
                p.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
            else:
                p = _free(folder, f"{base}, analysis{write.ending(rep, to)}")
                write.FORMATS[to][2](rep, p)
            _add(item, files, p)
    elif do == "annotate":
        v = tasks.annotate(d, s["fields"], s["own"], s["places"], s["pictures"])
        if s["one"]:
            rows["annotate"].append(v)
        if not s["one"] or len(rows["annotate"]) == 0:
            p = _free(folder, f"{base}.json")
            p.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
            _add(item, files, p)
        item["say"].append({"do": do, "fields": {k: len(a) if isinstance(a, (list, dict)) else 1 if a not in (None, "") else 0 for k, a in v.items() if k != "file"}})
    elif do == "summarise":
        r = tasks.summary(d, s["size"])
        item["summary"] = [{"h": p["k"] == "head", "t": "".join(a["t"] for a in p["runs"])} for p in r.parts]
        for to in s.get("to") or []:
            p = _free(folder, f"{base}, summary{write.ending(r, to)}")
            write.FORMATS[to][2](r, p)
            _add(item, files, p)
    else:
        pdf = _as_pdf((d, src), out, x, place, files.parent / "tmp")
        if do == "readable":
            import pypdfium2 as pdfium

            from . import ocr
            with pdfium.PdfDocument(str(pdf)) as q:
                blank = ocr.pages_without_text(q)
            if not blank:
                item["say"].append({"do": do, "say": "Every page of this file has text already, so nothing was changed."})
                return
            p = _free(folder, f"{base} (searchable).pdf")
            ocr.add_text_layer(pdf, p, blank, "eng+fra")
            item["say"].append({"do": do, "say": f"{len(blank)} page{'s' if len(blank) > 1 else ''} can now be searched and copied. The look is the same."})
        elif do == "redraw":
            from . import eyes, pdftext, remake, studio
            if not eyes.ready():
                raise ValueError("The eyes of the library are needed for this. Open a photo in the library and press “Rebuild this page” to get them, then try again.")
            import pypdfium2 as pdfium
            from PIL import Image, ImageOps
            models = []
            if identify(src).family == "picture":
                with Image.open(src) as im:
                    pics = [ImageOps.exif_transpose(im).convert("RGB")]
            else:
                with pdfium.PdfDocument(str(pdf)) as q:
                    if len(q) > 12:
                        raise ValueError("Drawing pages again is slow, so it takes 12 pages at most. Choose the pages first.")
                    pics = [q[k].render(scale=min(4.5, 2300 / max(q[k].get_size()))).to_pil().convert("RGB") for k in range(len(q))]
            for k, im in enumerate(pics, 1):
                m = remake.make(im, lambda t, k=k: tell(f"Page {k}: {t}"))
                m.pop("view", None)
                models.append(m)
            p = _free(folder, f"{base} (drawn again).pdf")
            studio.to_pdf(out, {"pages": models, "notes": True, "clean": False}, p, base)
            try:
                pdftext.lines(p)
            except Exception:
                pass
            item["say"].append({"do": do, "say": "The page is made of real letters and lines now. Compare it with the photo before you use it."})
        elif do == "pages":
            p = _free(folder, f"{base} ({_safe(s['pages'], 30)}).pdf")
            item["say"].append({"do": do, "say": tasks.pages(pdf, s["pages"], p)})
        elif do == "split":
            made = tasks.split(pdf, s["each"], folder, base)
            for p in made:
                _add(item, files, p)
            item["say"].append({"do": do, "say": f"{len(made)} files."})
            return
        elif do == "smaller":
            p = _free(folder, f"{base} (smaller).pdf")
            item["say"].append({"do": do, "say": tasks.smaller(pdf, p)})
            if not p.exists():                  # nothing to win, so no second file
                return
        elif do == "lock":
            p = _free(folder, f"{base} (locked).pdf")
            item["say"].append({"do": do, "say": tasks.lock(pdf, p, s["word"])})
        elif do == "clean":
            from .spells import cleaned
            p = _free(folder, f"{base} (clean){src.suffix}")
            cleaned(src, p)
            item["say"].append({"do": do, "say": "Names, programs and dates hidden in the file are gone. What the pages show is the same."})
        _add(item, files, p)


def _twin(src, d, out, x, place, tmp, p: Path, tell, plain=False) -> dict | None:
    """A PDF or a photo as a Word file that looks like it. None when that fails: then the text alone is written."""
    from . import twin
    try:
        r = twin.docx(_as_pdf((d, src), out, x, place, tmp), p, lambda k, n: tell(f"Page {k + 1} of {n}"), plain=plain)
    except Exception as e:
        print(f"The look could not be kept: {type(e).__name__}", flush=True)
        p.unlink(missing_ok=True)
        return None
    says = []
    if r["unread"]:
        says.append("Some words do not say in the PDF which letters they are. They look right, and stay small pictures.")
    if r["scans"]:
        n = len(r["scans"])
        says.append("1 page is a photo and stays a picture. Choose “Clean text” to get its words." if n == 1 else f"{n} pages are photos and stay pictures. Choose “Clean text” to get their words.")
    if left := r["formulas"][0] - r["formulas"][1]:
        says.append(f"{left} formulas stay pictures, because they were not read without a doubt." if left > 1 else "1 formula stays a picture, because it was not read without a doubt.")
    return {"to": "docx", "notes": says, "words": r["words"], "missing": r["missing"], "pages": r["pages"]}


def _translate(s, d, src, base, folder, files, item, out, x, tell):
    """In place when the file can hold it, so that nothing of its look is lost. A PDF or a photo is rebuilt from what was read in it."""
    import copy

    from . import office, tongues, write
    from .tasks import _free
    low, name, rebuilt = src.suffix.lower(), tongues.LANG[s["lang"]], False
    if low == ".pdf" and s.get("look") != "clean" and {"same", "docx"} & set(s["to"]):      # as Word first, with the look of its pages
        t = folder / ".twin.docx"
        if _twin(src, d, out, x, None, files.parent / "tmp", t, tell, plain=True) is not None:
            src, low, rebuilt = t, ".docx", True
    say = tongues.voice(out, s["lang"], tell, f"The document is called “{d.title[:120]}”." if d.title else "", books="book" in x, by=s.get("by", ""))
    own, other, seen = low in tongues.SAME, None, []
    fits = lambda to: own and (to == "same" or tongues_end(to) == low)
    kept = folder / f".same{low}"

    def inside():
        if not kept.exists():
            seen.append(tongues.same(src, kept, say))
        return kept
    for to in dict.fromkeys("docx" if t == "same" and not own else t for t in s["to"]):
        end = low if to == "same" else write.ending(d, to)
        p = _free(folder, f"{base} ({name}){end}")
        if fits(to):
            shutil.copyfile(inside(), p)
        elif to == "pdf" and low in (".docx", ".docm", ".pptx", ".xlsx") and office.to_pdf(inside(), p, low == ".pptx"):
            pass
        else:
            if other is None:
                other = copy.deepcopy(d)
                seen.append(tongues.doc(other, say))
            write.FORMATS[to][2](other, p)
        _add(item, files, p)
    kept.unlink(missing_ok=True)
    (folder / ".twin.docx").unlink(missing_ok=True)
    if seen:
        r = tongues.told(max(seen, key=lambda r: r["words"]))
        if rebuilt:
            r["say"].insert(1, "The PDF was rebuilt as Word first, with the look of its pages. A longer language moves the lines a little.")
        elif not own:
            r["say"].insert(1, "This file has no places to write into, so its text was rebuilt: the order and the parts are the same, the look is close.")
        item["say"] += [{"do": "translate", "say": t} for t in r.pop("say")]
        item["say"][-1].update(r)


def tongues_end(to: str) -> str:
    from .write import FORMATS
    return FORMATS[to][0] if to in FORMATS else ""


def _together(job, rows, files, write):
    """One table and one file for all."""
    from .parts import Doc
    item = {"name": "All files", "group": True, "files": [], "receipts": [], "say": []}
    if rows["analyse"]:
        cols = list(dict.fromkeys(k for r in rows["analyse"] for k in r))
        d = Doc("All files", kind="Data")
        d.add("table", rows=[[c.capitalize() for c in cols]] + [[str(r.get(c, "")) for c in cols] for r in rows["analyse"]], head=1, spans=[], caption="Files", num="", name="Table")
        p = files / "All files compared.xlsx"
        write.xlsx(d, p)
        _add(item, files, p)
    if rows["annotate"]:
        p = files / "All files.jsonl"
        p.write_text("\n".join(json.dumps(v, ensure_ascii=False) for v in rows["annotate"]) + "\n", encoding="utf-8")
        _add(item, files, p)
    if item["files"]:
        job["items"].append(item)
