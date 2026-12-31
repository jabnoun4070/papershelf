"""Every file name of the computer, found while you type.

The names are kept in one block of text that is searched directly, the sizes and dates in plain arrays. A million files
need about 120 MB of memory and a few hundredths of a second. Only names, sizes and dates are read here, never contents.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from pathlib import Path

import numpy as np

from . import cloud
from .metadata import fold

NOISE = {"node_modules", "__pycache__", "site-packages", ".git", ".svn", "venv", ".venv", "dist-info", ".cache", ".gradle", ".m2", ".nuget", "vendor"}
NEVER = {"$recycle.bin", "system volume information", "recovery", "perflogs", "windows", "windows.old", "program files", "program files (x86)", "programdata", "msocache", "$winreagent", "$windows.~bt", "$windows.~ws", "config.msi", "appdata", "proc", "sys", "dev", "lost+found"}
KINDS = {
    "pdf": "pdf", "document": "doc docx odt rtf tex md txt", "sheet": "xls xlsx xlsm ods csv tsv", "slides": "ppt pptx odp ppsx",
    "picture": "jpg jpeg png gif webp bmp tif tiff heic svg", "video": "mp4 mkv avi mov wmv webm m4v flv", "sound": "mp3 wav flac m4a ogg aac wma",
    "code": "py java c cpp h hpp js ts html css php sql ipynb cs go rs rb kt m r sh bat ps1 json xml yml yaml", "archive": "zip rar 7z tar gz iso", "program": "exe msi apk jar dll"}
KIND_OF = {e: k for k, v in KINDS.items() for e in v.split()}
SAID = {"picture": "images image photo photos pictures picture صور صوره", "video": "video videos film films فيديو", "sound": "music musique audio sound son", "archive": "zip archive archives", "document": "documents word", "sheet": "excel sheets tableur",
        "slides": "powerpoint slides presentation presentations", "pdf": "pdf pdfs", "code": "code", "program": "programs setup installer"}
SAY = {w: k for k, v in SAID.items() for w in v.split()}


def roots() -> list[str]:
    """The fixed disks of this computer, or the home folder."""
    if sys.platform != "win32":
        return [str(Path.home())]
    import ctypes
    k = ctypes.windll.kernel32
    bits = k.GetLogicalDrives()
    return [f"{chr(65 + n)}:\\" for n in range(26) if bits >> n & 1 and k.GetDriveTypeW(f"{chr(65 + n)}:\\") == 3]


def personal() -> list[str]:
    """Documents, Desktop and Downloads, wherever Windows keeps them."""
    out = []
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                for n in ("Personal", "Desktop", "{374DE290-123F-4565-9164-39C4925E467B}"):
                    try:
                        out.append(os.path.expandvars(winreg.QueryValueEx(key, n)[0]))
                    except OSError:
                        continue
        except OSError:
            pass
    out += [str(Path.home() / n) for n in ("Documents", "Desktop", "Downloads")]
    seen, keep = set(), []
    for p in out:
        r = os.path.normcase(os.path.realpath(p))
        if r not in seen and os.path.isdir(p):
            seen.add(r)
            keep.append(os.path.realpath(p))
    return keep


def closed(name: str, entry=None) -> bool:
    """Windows, programs and hidden folders are never opened."""
    if name.lower() in NEVER or name.startswith("."):
        return True
    if entry is not None and sys.platform == "win32":
        try:
            s = entry.stat(follow_symlinks=False)
            return bool(s.st_file_attributes & (0x2 | 0x4)) or cloud.leads_away(s)      # hidden, system, or a link to another place
        except (OSError, AttributeError):
            return True
    return False


class Disk:
    def __init__(self, out: Path):
        self.home = Path(out) / "disk"
        self.lock = threading.RLock()
        self.state = {"on": False, "busy": False, "files": 0, "folders": 0, "size": 0, "when": 0, "done": 0, "at": "", "roots": []}
        self.dirs: list[str] = []
        self.places: dict = {}
        self._empty()
        self.stop = threading.Event()
        self.ready = False

    def _empty(self):
        self.text, self.real = b"", b""
        self.off, self.roff = np.zeros(1, np.int64), np.zeros(1, np.int64)
        self.size, self.time, self.dir = np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros(0, np.int32)
        self.up, self.first, self.total, self.count = np.zeros(0, np.int32), np.zeros(1, np.int64), np.zeros(0, np.int64), np.zeros(0, np.int64)
        self.gone: set = set()
        self.soft, self.tails = [], []
        self.new: dict = {}                     # what changed since the last walk: {folder: [(name, size, time)]}

    # ------------------------------------------------------------ reading the disk

    def settings(self) -> dict:
        try:
            return json.loads((self.home / "disk.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _keep(self, **more):
        self.home.mkdir(parents=True, exist_ok=True)
        s = {**self.settings(), **more}
        t = self.home / "disk.json.tmp"
        t.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
        os.replace(t, self.home / "disk.json")
        return s

    def start(self, where=None):
        """Switch it on, or walk again."""
        s = self._keep(on=True, roots=where or self.settings().get("roots") or roots())
        self.state.update(on=True, roots=s["roots"])
        threading.Thread(target=self._walk, daemon=True).start()

    def off_switch(self):
        self._keep(on=False)
        with self.lock:
            self._empty()
            self.dirs, self.places = [], {}
            self.state.update(on=False, busy=False, files=0, folders=0, size=0, when=0)
        for f in self.home.glob("names*"):
            f.unlink(missing_ok=True)

    def wake(self):
        """At the start of the program: the names of last time at once, then a new walk beside the work."""
        s = self.settings()
        if not s.get("on"):
            return
        self.state.update(on=True, roots=s.get("roots", []))

        def go():
            try:
                self._load()
            except (OSError, ValueError, KeyError):
                pass
            if time.time() - self.state["when"] > 1800:
                self._walk()
        threading.Thread(target=go, daemon=True).start()

    def _walk(self):
        if self.state["busy"]:
            return
        self.state.update(busy=True, done=0, at="")
        self.stop.clear()
        try:
            got = self.look(self.state["roots"], self._tell)
            if self.stop.is_set():              # half a walk would forget the other half: the names of last time stay
                return
            self._put(got)
            self._save()
        finally:
            self.state["busy"] = False

    def _tell(self, n, where):
        self.state.update(done=n, at=where)

    def look(self, where, tell=None):
        """Walk the folders. Returns lists in the order: every folder, and its files behind each other."""
        dirs, up, first, names, sizes, times = [], [], [], [], [], []
        todo = [(str(r), -1) for r in where if os.path.isdir(r)][::-1]
        mine = os.path.normcase(str(self.home.parent.resolve()))
        last = 0.0
        while todo and not self.stop.is_set():
            path, parent = todo.pop()
            if os.path.normcase(path) == mine:
                continue
            here = len(dirs)
            dirs.append(path)
            up.append(parent)
            first.append(len(names))
            deeper = []
            try:
                with os.scandir(path) as it:
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                if not closed(e.name, e):
                                    deeper.append((e.path, here))
                            elif not e.name.startswith("~$"):
                                s = e.stat(follow_symlinks=False)
                                names.append(e.name)
                                sizes.append(s.st_size)
                                times.append(int(s.st_mtime))
                        except OSError:
                            continue
            except OSError:
                continue
            todo += sorted(deeper, reverse=True)
            if tell and time.monotonic() - last > .4:
                last = time.monotonic()
                tell(len(names), path)
                time.sleep(.002)                # the rest of the program goes first
        first.append(len(names))
        return dirs, up, first, names, sizes, times

    def _put(self, got):
        dirs, up, first, names, sizes, times = got
        names = [n.replace("\n", " ") for n in names]
        real = "\n".join(names).encode("utf-8", "surrogatepass") + b"\n"
        soft = [n.lower() if n.isascii() else fold(n) for n in names]
        text = "\n".join(soft).encode("utf-8", "surrogatepass") + b"\n"
        ends = lambda b: np.concatenate([[0], np.flatnonzero(np.frombuffer(b, np.uint8) == 10) + 1]).astype(np.int64) if names else np.zeros(1, np.int64)
        off, roff = ends(text), ends(real)
        size, when = np.array(sizes, np.int64), np.array(times, np.int64)
        up_, first_ = np.array(up, np.int32), np.array(first, np.int64)
        of = np.repeat(np.arange(len(dirs), dtype=np.int32), np.diff(first_)) if len(dirs) else np.zeros(0, np.int32)
        total = np.bincount(of, weights=size, minlength=len(dirs)).astype(np.int64) if len(dirs) else np.zeros(0, np.int64)
        count = np.diff(first_).astype(np.int64)
        for k in range(len(dirs) - 1, 0, -1):   # a folder comes after its parent, so the sums run back
            if up_[k] >= 0:
                total[up_[k]] += total[k]
                count[up_[k]] += count[k]
        with self.lock:
            self.text, self.real, self.off, self.roff, self.size, self.time, self.dir = text, real, off, roff, size, when, of
            self.dirs, self.up, self.first, self.total, self.count = dirs, up_, first_, total, count
            self.places = {os.path.normcase(d): k for k, d in enumerate(dirs)}
            self.soft = [d.lower() if d.isascii() else fold(d) for d in dirs]
            self.tails = [d.rsplit(os.sep, 1)[-1] for d in self.soft]
            self.gone, self.new, self.ready = set(), {}, True
            top = up_ < 0 if len(up_) else []
            self.state.update(files=len(names), folders=len(dirs), size=int(total[top].sum()) if len(up_) else 0, when=int(time.time()))

    def _save(self):
        with self.lock:
            f = self.home / "names.tmp.npz"
            np.savez(f, text=np.frombuffer(self.text, np.uint8), real=np.frombuffer(self.real, np.uint8), size=self.size, time=self.time, up=self.up, first=self.first,
                     dirs=np.frombuffer("\n".join(self.dirs).encode("utf-8", "surrogatepass"), np.uint8), when=np.array([self.state["when"]]))
        os.replace(f, self.home / "names.npz")

    def _load(self):
        with np.load(self.home / "names.npz") as z:
            dirs = z["dirs"].tobytes().decode("utf-8", "surrogatepass").split("\n")
            real = z["real"].tobytes().decode("utf-8", "surrogatepass").split("\n")[:-1]
            self._put((dirs, z["up"].tolist(), z["first"].tolist(), real, z["size"].tolist(), z["time"].tolist()))
            self.state["when"] = int(z["when"][0])

    # ------------------------------------------------------------ changes

    def touch(self, *folders):
        """Look at these folders again now: something was moved, renamed or deleted in them."""
        for f in {os.path.normpath(str(x)) for x in folders}:
            k = self.places.get(os.path.normcase(f))
            try:
                with os.scandir(f) as it:
                    now = []
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                if not closed(e.name, e) and os.path.normcase(e.path) not in self.places:
                                    self._branch(e.path)
                            else:
                                s = e.stat(follow_symlinks=False)
                                now.append((e.name, s.st_size, int(s.st_mtime)))
                        except OSError:
                            continue
            except OSError:
                now = []
            with self.lock:
                if k is not None and k < len(self.first) - 1:
                    self.gone.update(range(int(self.first[k]), int(self.first[k + 1])))
                self.new[f] = now

    def _branch(self, top):
        """A folder that was not there before, with everything in it."""
        dirs, _, first, names, sizes, times = self.look([top])
        with self.lock:
            for k, d in enumerate(dirs):
                self.new[os.path.normpath(d)] = list(zip(names[first[k]:first[k + 1]], sizes[first[k]:first[k + 1]], times[first[k]:first[k + 1]]))

    def forget(self, folder):
        """A folder that is gone, with everything in it."""
        f = os.path.normcase(os.path.normpath(str(folder)))
        with self.lock:
            for d, k in list(self.places.items()):
                if d == f or d.startswith(f + os.sep):
                    self.gone.update(range(int(self.first[k]), int(self.first[k + 1])))
                    del self.places[d]
            for d in list(self.new):
                if os.path.normcase(d) == f or os.path.normcase(d).startswith(f + os.sep):
                    del self.new[d]

    # ------------------------------------------------------------ searching

    def name(self, n) -> str:
        return self.real[self.roff[n]:self.roff[n + 1] - 1].decode("utf-8", "surrogatepass")

    def path(self, n) -> str:
        return os.path.join(self.dirs[self.dir[n]], self.name(n))

    def ask(self, q: str) -> dict:
        """The words of a question, and what it says about type, size and date."""
        words, want = [], {"ext": set(), "kind": "", "min": 0, "max": 0, "since": 0, "until": 0}
        now = time.time()
        for w in q.split():
            f = fold(w)
            if m := re.fullmatch(r"\*?\.([a-z0-9]{1,6})", f):
                want["ext"].add(m[1])
            elif m := re.fullmatch(r"([<>])(\d+(?:[.,]\d+)?)(k|m|g|t)?[bo]?", f):
                want["min" if m[1] == ">" else "max"] = int(float(m[2].replace(",", ".")) * 1024 ** {"k": 1, "m": 2, "g": 3, "t": 4, None: 2}[m[3]])
            elif m := re.fullmatch(r"(today|week|month|year|semaine|mois|annee|aujourd'hui)", f) if q.strip().lower() != w.lower() else None:
                want["since"] = int(now - 86400 * {"today": 1, "aujourd'hui": 1, "week": 7, "semaine": 7, "month": 31, "mois": 31, "year": 366, "annee": 366}[m[1]])
            elif f in SAY and len(q.split()) > 1 and not want["kind"]:
                want["kind"] = SAY[f]
            elif f.strip():
                words.append(f)
        want["words"] = words
        return want

    def find(self, q: str, limit=60, folder="", want=None, also=None) -> dict:
        """The best names for these words. also: {word: other words with the same meaning}."""
        t0, w = time.perf_counter(), want or self.ask(q)
        with self.lock:
            text, off, found = self.text, self.off, {}
            words = sorted(w["words"], key=len, reverse=True)
            soft = lambda s: s.lower() if s.isascii() else fold(s)
            home = os.path.normcase(os.path.normpath(folder)) if folder else ""
            inside = {k for d, k in self.places.items() if d == home or d.startswith(home + os.sep)} if home else None
            if len(words) == 1:
                found = self._one([words[0], *((also or {}).get(words[0]) or [])][:12], inside)
            elif words:
                rows = [self._rows([w, *((also or {}).get(w) or [])][:12]) for w in words]
                both = rows[0]
                for r in rows[1:]:
                    both = np.intersect1d(both, r, assume_unique=True)
                if len(both) < limit:           # the other words may stand in the names of the folders
                    rare = min(range(len(words)), key=lambda k: len(rows[k]) or 1e9)
                    others = [w for k, w in enumerate(words) if k != rare]
                    fits: dict = {}
                    more = []
                    for n, d in zip(rows[rare].tolist(), self.dir[rows[rare]].tolist()):
                        in_folder = fits.get(d)
                        if in_folder is None:
                            in_folder = fits[d] = frozenset(w for w in others if w in self.soft[d] or any(o in self.soft[d] for o in (also or {}).get(w) or ()))
                        if in_folder:
                            more.append(n)
                    both = np.union1d(both, np.array(more[:60_000], np.int64))
                for n in both.tolist():
                    d = int(self.dir[n])
                    if n in self.gone or inside is not None and d not in inside:
                        continue
                    s = self._mark(text[off[n]:off[n + 1] - 1].decode("utf-8", "surrogatepass"), words, also, self.soft[d])
                    if s >= 0:
                        found[n] = s
            if words:
                if len(found) < limit:          # a folder with these words: its own files
                    for k, tail in enumerate(self.tails):
                        if words[0] in tail and (inside is None or k in inside):
                            for n in range(int(self.first[k]), min(int(self.first[k + 1]), int(self.first[k]) + 200)):
                                if n not in found and n not in self.gone and self._mark(soft(self.name(n)), words, also, self.soft[k]) >= 0:
                                    found[n] = 5
                        if len(found) > 4000:
                            break
                pool = np.fromiter(found, np.int64, len(found))
            else:
                pool = np.arange(len(self.size)) if inside is None else np.concatenate([np.arange(self.first[k], self.first[k + 1]) for k in inside] or [np.zeros(0, np.int64)]).astype(np.int64)
                if self.gone and len(pool):
                    pool = pool[~np.isin(pool, np.fromiter(self.gone, np.int64, len(self.gone)))]
            if len(pool):
                keep = np.ones(len(pool), bool)
                if w["min"]:
                    keep &= self.size[pool] >= w["min"]
                if w["max"]:
                    keep &= self.size[pool] <= w["max"]
                if w["since"]:
                    keep &= self.time[pool] >= w["since"]
                if w["until"]:
                    keep &= self.time[pool] < w["until"]
                pool = pool[keep]
                if (w["ext"] or w["kind"]) and len(pool):
                    ends = {("." + e).encode() for e in (w["ext"] or KINDS[w["kind"]].split())}
                    longest = max(map(len, ends))
                    pool = np.array([n for n in pool.tolist() if any(text[max(off[n], off[n + 1] - 1 - longest):off[n + 1] - 1].endswith(e) for e in ends)], np.int64)
            out = [self._row(self.name(n), self.dirs[self.dir[n]], int(self.size[n]), int(self.time[n]), found.get(n, 0)) for n in self._best(pool, found, limit, w)]
            total = len(pool)
            for d, files in self.new.items():
                if home and not (os.path.normcase(d) == home or os.path.normcase(d).startswith(home + os.sep)):
                    continue
                for name, size, when in files:
                    s = self._mark(soft(name), words, also, soft(d)) if words else 0
                    if s < 0 or w["min"] and size < w["min"] or w["max"] and size > w["max"] or w["since"] and when < w["since"] or (w["ext"] or w["kind"]) and name.rsplit(".", 1)[-1].lower() not in (w["ext"] or KINDS[w["kind"]].split()):
                        continue
                    total += 1
                    out.append(self._row(name, d, size, when, s))
        key = (lambda r: -r["size"]) if w["min"] and not words else (lambda r: (-r["score"], -r["time"]))
        out.sort(key=key)
        return {"rows": out[:limit], "n": total, "ms": round(1000 * (time.perf_counter() - t0), 1), "want": {k: sorted(v) if isinstance(v, set) else v for k, v in w.items() if v}}

    def _rows(self, forms):
        """The numbers of the names that hold one of these words."""
        got = []
        for w in forms:
            pos = [m.start() for m in re.finditer(re.escape(w.encode("utf-8", "surrogatepass")), self.text)]
            if pos:
                got.append(np.searchsorted(self.off, np.array(pos, np.int64), side="right") - 1)
        return np.unique(np.concatenate(got)) if got else np.zeros(0, np.int64)

    def _one(self, forms, inside) -> dict:
        """One word: every place where it stands, marked in one go."""
        text, off, best = self.text, self.off, {}
        a = np.frombuffer(text, np.uint8)
        for k, w in enumerate(forms):
            key = w.encode("utf-8", "surrogatepass")
            if len(w) == 1:                     # one letter: names that start with it
                pos = np.array([m.start() + 1 for m, _ in zip(re.finditer(b"\n" + re.escape(key), text), range(200_000))], np.int64)
            else:
                pos = np.array([m.start() for m in re.finditer(re.escape(key), text)], np.int64)
            if not len(pos):
                continue
            row = np.searchsorted(off, pos, side="right") - 1
            row, one = np.unique(row, return_index=True)
            pos = pos[one]
            start, end = pos == off[row], pos + len(key)
            sign = lambda b: ~(((b >= 48) & (b <= 57)) | ((b >= 97) & (b <= 122)) | (b > 127))
            s = np.where(start, 60, np.where(sign(a[np.maximum(pos - 1, 0)]), 45, 15)) + np.where(sign(a[end]), 25, 0)
            long = off[row + 1] - off[row]
            s = (s + np.where(start & (a[end] == 46), 120, 0)) * (.6 if k else 1) - np.minimum(20, long / 6)
            keep = np.ones(len(row), bool)
            if inside is not None:
                keep &= np.isin(self.dir[row], np.fromiter(inside, np.int32, len(inside)))
            if self.gone:
                keep &= ~np.isin(row, np.fromiter(self.gone, np.int64, len(self.gone)))
            for n, v in zip(row[keep].tolist(), s[keep].tolist()):
                if v > best.get(n, -99):
                    best[n] = v
        return best

    def _best(self, pool, found, limit, w):
        if len(pool) == 0:
            return []
        if found:
            now = time.time()
            age = np.maximum(0, now - self.time[pool]) / 86400
            s = np.array([found[n] for n in pool.tolist()]) + 40 / (1 + age / 30)
        else:
            s = self.size[pool] if w["min"] else self.time[pool]
        k = min(limit, len(pool))
        top = np.argpartition(-s, k - 1)[:k]
        for n, v in zip(pool[top].tolist(), s[top].tolist()):
            if found:
                found[n] = v
        return pool[top].tolist()

    @staticmethod
    def _mark(line, words, also=None, folder="") -> float:
        """How well a name answers. Below zero: a word is missing."""
        s = 0.0
        for w in words:
            i, k = line.find(w), 1.0
            if i < 0:
                for o in (also or {}).get(w) or []:
                    i = line.find(o)
                    if i >= 0:
                        w, k = o, .6
                        break
            if i < 0:
                if folder and w in folder:
                    s += 12
                    continue
                return -1
            end = i + len(w)
            s += k * (60 if i == 0 else 45 if not line[i - 1].isalnum() else 15) + k * (25 if end == len(line) or not line[end].isalnum() else 0)
        stem = line.rsplit(".", 1)[0]
        if stem == " ".join(words) or line == " ".join(words):
            s += 120
        return s - min(20, len(line) / 6)

    @staticmethod
    def _row(name, folder, size, when, score):
        low = folder.lower().replace("\\", "/").split("/")
        return {"name": name, "dir": folder, "size": size, "time": when, "score": round(float(score) - (45 if any(p in NOISE for p in low) else 0), 1), "kind": KIND_OF.get(name.rsplit(".", 1)[-1].lower() if "." in name else "", "")}

    # ------------------------------------------------------------ space

    def space(self, folder: str) -> dict:
        """What takes the room in a folder: its folders with their sums, and its largest files."""
        with self.lock:
            k = self.places.get(os.path.normcase(os.path.normpath(folder))) if folder else None
            if folder and k is None:
                return {"path": folder, "folders": [], "files": [], "size": 0, "n": 0}
            kids = np.flatnonzero(self.up == (k if k is not None else -1)) if len(self.up) else []
            subs = sorted(({"name": self.dirs[i].rstrip("\\/").rsplit(os.sep, 1)[-1] or self.dirs[i], "path": self.dirs[i], "size": int(self.total[i]), "n": int(self.count[i])} for i in map(int, kids) if os.path.normcase(self.dirs[i]) in self.places), key=lambda d: -d["size"])
            files = []
            if k is not None:
                a, b = int(self.first[k]), int(self.first[k + 1])
                rows = [n for n in range(a, b) if n not in self.gone]
                files = sorted(({"name": self.name(n), "size": int(self.size[n]), "time": int(self.time[n])} for n in rows), key=lambda f: -f["size"])
            return {"path": folder, "folders": subs, "files": files[:200], "size": sum(d["size"] for d in subs) + sum(f["size"] for f in files), "n": sum(d["n"] for d in subs) + len(files)}

    def heavy(self, limit=80) -> list:
        """The largest files, and since when nobody changed them."""
        with self.lock:
            if not len(self.size):
                return []
            top = np.argsort(-self.size)[:limit + len(self.gone)]
            return [self._row(self.name(n), self.dirs[self.dir[n]], int(self.size[n]), int(self.time[n]), 0) for n in top.tolist() if n not in self.gone][:limit]

    def sized(self, size: int, limit=40) -> list:
        """The files of exactly this size."""
        with self.lock:
            l = [self._row(self.name(n), self.dirs[self.dir[n]], size, int(self.time[n]), 0) for n in np.flatnonzero(self.size == size)[:400].tolist() if n not in self.gone]
            return (l + [self._row(n, d, s, t, 0) for d, files in self.new.items() for n, s, t in files if s == size])[:limit]

    def twins(self, step=None, least=200_000) -> list:
        """Files with the same content. Only files of the same size are opened, and most of them only at three places."""
        import hashlib
        with self.lock:
            rows = np.array([n for n in np.flatnonzero(self.size >= least).tolist() if n not in self.gone], np.int64)
            if not len(rows):
                return []
            order = rows[np.argsort(self.size[rows], kind="stable")]
            size = self.size[order]
            cut = np.flatnonzero(np.diff(size)) + 1
            groups = [(int(self.size[g[0]]), [self.path(n) for n in g.tolist()]) for g in np.split(order, cut) if len(g) > 1]

        def sign(p, size, whole):
            if cloud.far(p):                    # it would have to be fetched for this
                raise OSError
            h = hashlib.sha1()
            with open(p, "rb") as f:
                if whole or size < 400_000:
                    while b := f.read(1 << 20):
                        h.update(b)
                else:
                    for at in (0, size // 2, size - 65536):
                        f.seek(at)
                        h.update(f.read(65536))
            return h.digest()
        out, done, todo = [], 0, sum(len(p) for _, p in groups)
        for size, paths in sorted(groups, reverse=True):
            for whole in (False, True):
                by: dict = {}
                for p in paths:
                    try:
                        by.setdefault(sign(p, size, whole), []).append(p)
                    except OSError:
                        continue
                paths = [p for g in by.values() if len(g) > 1 for p in g]
                if size < 400_000 or not paths:
                    break
            done += len(paths) or 1
            if step:
                step(min(done, todo), todo)
            out += [{"size": size, "paths": g} for g in by.values() if len(g) > 1]
            if len(out) > 2000 or self.stop.is_set():
                break
        return sorted(out, key=lambda g: -g["size"] * (len(g["paths"]) - 1))
