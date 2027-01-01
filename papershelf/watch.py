"""Keep the library up to date while it is open."""
from __future__ import annotations

import shutil
import struct
import sys
import threading
import time
from pathlib import Path

from . import cloud, facts, faults, missing, naming, plugins, power, together, vault
from .library import _stamp, build, look_all, opened, origin, other_folders, poorly_read, read_json, rel_of, write_source
from .ocr import languages
from .reader import VERSION


def there(folder: Path) -> bool:
    """Whether a folder can be looked into. One that Windows is just deleting still has a name, but nothing more."""
    import os
    try:
        with os.scandir(folder):
            return True
    except OSError:
        return False


class Notice:
    """Windows says when something changes in a folder, so nobody has to look through all of it again and again."""

    def __init__(self, folder: Path, out: Path):
        self.changed, self.alive = threading.Event(), False
        self.folder = str(folder)
        try:                                    # what the library itself writes is not news
            self.skip = Path(out).relative_to(folder).as_posix().lower()
        except ValueError:
            self.skip = ""
        if sys.platform == "win32":
            threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        import ctypes
        from ctypes import wintypes as w
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.restype = w.HANDLE
        k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
        k.ReadDirectoryChangesW.argtypes = [w.HANDLE, w.LPVOID, w.DWORD, w.BOOL, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID, w.LPVOID]
        h = k.CreateFileW(self.folder, 1, 7, None, 3, 0x02000000, None)
        if h in (None, w.HANDLE(-1).value):
            return
        buf, n = ctypes.create_string_buffer(64 * 1024), w.DWORD()
        self.alive = True
        while k.ReadDirectoryChangesW(h, buf, len(buf), True, 0x1 | 0x2 | 0x8 | 0x10, ctypes.byref(n), None, None):
            if not n.value or self._news(buf.raw[:n.value]):       # nothing listed: too many changes at once
                self.changed.set()
        self.alive = False                      # an unplugged disk: back to looking
        k.CloseHandle(h)

    def _news(self, raw) -> bool:
        at = 0
        while True:
            step, _, size = struct.unpack_from("<III", raw, at)
            name = raw[at + 12:at + 12 + size].decode("utf-16-le", "replace").replace("\\", "/").lower()
            if not self.skip or name != self.skip and not name.startswith(self.skip + "/"):
                return True
            if not step:
                return False
            at += step


class Notices:
    """One for each folder."""

    def __init__(self, folders, out: Path):
        self.all = [Notice(Path(f), out) for f in folders]

    @property
    def alive(self):
        return all(n.alive for n in self.all)

    def changed(self):
        return any(n.changed.is_set() for n in self.all)

    def clear(self):
        for n in self.all:
            n.changed.clear()


class Watcher:
    """Looks at the folder when something changed, and reads what is new."""

    def __init__(self, out: Path, every=3.0):
        self.out, self.every = Path(out).resolve(), every
        src = origin(self.out)
        self.folder, self.settings = Path(src["folder"]), src.get("settings", {})
        self.state = {"version": 1, "busy": False, "done": 0, "total": 0, "file": "", "error": ""}
        self.wake, self.stop = threading.Event(), threading.Event()
        self.seen, self.moved, self.agreed = None, False, False
        self.gone = False                       # the reader said that the files which are away are meant to be gone
        self.fresh = False                      # something was learnt about the files: the shelves are worked out again
        self.plugged, self.again = plugins.mark(self.out), {}
        self.photos, self.rest, self.asked = False, 0.0, 0.0      # photos of an older reading are left; until when they wait, because the reader said so

    def folders(self, more: list) -> None:
        """Read these folders too."""
        vault.save(self.out / "folders.json", {**vault.load(self.out / "folders.json", {}), "more": more})
        self.moved = self.agreed = True
        self.wake.set()

    def home(self, folder: Path) -> None:
        """The folder of the library stands somewhere else now. The files are the same, so nothing is read again."""
        with vault.LOCK:
            src = read_json(self.out / "source.json", {})
            write_source(self.out, {**src, "folder": str(folder)})
        self.folder, self.moved, self.agreed = Path(folder), True, True
        self.state["lost"] = ""
        self.state["version"] += 1
        self.wake.set()

    def _fewer(self, now) -> bool:
        """More than half of the files are gone at once. That is seldom meant, so the shelves wait for a word."""
        if self.agreed:
            self.gone, self.state["fewer"] = self.gone or bool(self.state.get("fewer")), None
            return False
        with opened(self.out) as db:
            known = db.files()
        here = {rel_of(k, self.folder) for k in now}
        n = sum(k not in here for k in known)
        many = n >= 10 and n > .5 * len(known)
        if many:                                # the same files under other names or in other folders are not gone
            sizes = [v[0] for v in now.values()]
            for k, v in known.items():
                if k not in here and v["size"] in sizes:
                    sizes.remove(v["size"])
                    n -= 1
            many = n >= 10 and n > .5 * len(known)
        old, self.state["fewer"] = self.state.get("fewer"), [n, len(known)] if many else None
        if old != self.state["fewer"]:
            self.state["version"] += 1
        return many

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def _look(self):
        gone = not there(self.folder)           # an unplugged disk must not empty the library
        if gone != bool(self.state.get("lost")):
            self.state["lost"] = str(self.folder) if gone else ""
            self.state["version"] += 1
        if gone:
            return None
        more, known = other_folders(self.out), None
        if any(not Path(m).is_dir() for m in more):
            with opened(self.out) as db:
                known = db.files()
        try:
            away: dict = {}
            now = look_all(self.folder, more, self.out, known, None, away)
            if away:                            # what lies only in the cloud counts when it was read before
                if known is None:
                    with opened(self.out) as db:
                        known = db.files()
                now = cloud.without(now, away, known, lambda p: rel_of(p, self.folder))
            self.state["away"] = len(away)
            return now
        except OSError:
            return None

    def _changed(self, now) -> bool:
        with opened(self.out) as db:
            known = db.files()
        if self.plugged != plugins.mark(self.out) or self.seen is None and any(k.get("kind") and plugins.other(self.out, Path(f), k["kind"][0]) for f, k in known.items()):
            return True
        if self.seen is None and self._hurt():
            return True
        if self.seen is None and self._stale(known):
            return True
        if self.seen is None and self._old_facts():
            return True
        have = {str(self.folder / k): (v["size"], v["time"]) for k, v in known.items()}
        now = {str(self.folder / rel_of(k, self.folder)): v for k, v in now.items()}
        return now != have

    def _hurt(self) -> bool:
        """At the start: files that a power cut or a full disk left empty or cut off. They are made again from the reader's own files."""
        def whole(p, ends):
            try:
                with open(p, "rb") as f:
                    f.seek(-1, 2)
                    return f.read(1) in ends
            except FileNotFoundError:
                return True
            except (OSError, ValueError):       # nothing in it
                return False
        bad = [f for f in (self.out / "data").glob("*.js") if f.name != "user.js" and not whole(f, (b";", b"\n", b"}"))]
        bad += [] if whole(self.out / "source.json", (b"}",)) else ["source.json"]
        for d in (self.out / "papers").iterdir() if (self.out / "papers").is_dir() else ():
            if d.suffix != ".tmp" and not all(whole(d / n, (b"}", b"]")) for n in ("meta.json", "text.json")):
                shutil.rmtree(d, ignore_errors=True)
                bad.append(d)
        return bool(bad)

    def _stale(self, known) -> bool:
        """At the start: files read by an older version, or before Tesseract was installed."""
        can = None
        with opened(self.out) as db:
            stamps, docs = db.stamps(), db.docs()
        lost = missing.load(self.out)
        if self.settings.get("ocr", True) and poorly_read({k: d[1] for k, d in docs.items()}, self.out):
            return True
        for k in origin(self.out).get("files", {}):
            if k in lost:                       # its file is gone: nobody can read it again
                continue
            folder = self.out / "papers" / k
            if k in docs and stamps[k] == _stamp(folder):
                if docs[k][1].get("right", 0) < naming.RIGHT:      # the titles are worked out better now
                    return True
                unread = docs[k][1].get("unread")
            else:
                m = read_json(folder / "meta.json", None)
                if not m or m.get("version") != VERSION:
                    return True
                unread = m["meta"].get("unread")
            if unread and self.settings.get("ocr", True):
                can = bool(languages()) if can is None else can
                if can:
                    return True
        return False

    def _old_facts(self) -> bool:
        """At the start: a library made before facts were collected, or by an older reading of them."""
        for k in origin(self.out).get("files", {}):
            f = read_json(self.out / "papers" / k / "facts.json", None)
            if (self.out / "papers" / k / "meta.json").exists():
                return not f or f.get("v") != facts.FACTS
        return False

    def pause(self, on: bool) -> None:
        """The older photos wait for an hour, or go on."""
        self.rest = time.monotonic() + 3600 if on else 0.0
        if self.state.get("old"):
            self.state["old"]["paused"] = on
        if not on:
            self.wake.set()

    def _asked(self) -> None:
        if time.monotonic() - self.asked > 1.5:     # a question of the drawing program
            self.asked = time.monotonic()
            if together.asks(self.out, self):
                self.state["version"] += 1

    def _old(self, notice, since):
        """What is asked before each of the older photos: None when the reader wants a pause or the battery is spared, False when something else comes first."""
        def go(done, total):
            self._asked()
            wait = time.monotonic() < self.rest or power.must_wait(0, True)
            self.state["old"] = {"done": done, "total": total, "paused": wait}
            if wait:
                return None
            return not (self.stop.is_set() or self.wake.is_set() or self.moved or notice.changed() or not notice.alive and time.monotonic() - since > 60)
        return go

    def _run(self):
        before, notice, last, cost, near = None, Notices([self.folder, *other_folders(self.out)], self.out), 0.0, 0.0, 0.0
        together.renew(self.out)
        while not self.stop.is_set():
            self._asked()
            if self.moved:                      # the reader chose other folders
                self.moved = False
                notice, before = Notices([self.folder, *other_folders(self.out)], self.out), None
            if self.seen is not None and before == self.seen and not self.wake.is_set():
                # Nothing new: wait for a sign, and look by yourself only now and then. A folder that takes long to look through is looked at less often.
                if time.monotonic() - near > 5:     # Windows does not tell when the folder itself is moved or renamed
                    near = time.monotonic()
                    if there(self.folder) == bool(self.state.get("lost")):
                        self.wake.set()
                        continue
                if self.plugged != plugins.mark(self.out):
                    self.wake.set()
                    continue
                quiet = time.monotonic() - last < (900 if notice.alive else max(self.every, 25 * cost))
                if self.photos and time.monotonic() >= self.rest and not power.must_wait(0, True) and not notice.changed() and (notice.alive or time.monotonic() - last < 60):
                    self._build(notice, True)   # nothing is new: the older photos go on
                    continue
                if quiet and not notice.changed():
                    self.wake.wait(.5)
                    continue
            notice.clear()
            start = time.monotonic()
            now = self._look()
            last, cost = time.monotonic(), time.monotonic() - start
            # Wait until a file stops growing: it may still be downloading.
            if now is not None and now == before and (self.fresh or now != self.seen or self.plugged != plugins.mark(self.out)):
                if self._changed(now) or self.fresh:
                    if self._fewer(now):
                        before = now
                        self.wake.wait(20)
                        self.wake.clear()
                        continue
                    if self._wait(now):
                        before = now
                        self.wake.wait(20)
                        self.wake.clear()
                        continue
                    if self._restless(now):
                        before = now
                        self.wake.wait(3)
                        self.wake.clear()
                        continue
                    self.plugged = plugins.mark(self.out)
                    self.fresh = False
                    self._build(notice)
                    power.now = False
                self.seen, self.state["fewer"], self.agreed, self.gone = now, None, False, False
            before = now
            self.wake.wait(min(self.every, 1.5) if not self.wake.is_set() else .4)
            self.wake.clear()

    def _old_photos(self) -> set:
        if not self.settings.get("ocr", True):
            return set()
        with opened(self.out) as db:
            return poorly_read({k: d[1] for k, d in db.docs().items()}, self.out)

    def _wait(self, now) -> bool:
        """Many new files, or a long scan, wait for the plug when the computer runs on its battery."""
        with opened(self.out) as db:
            known = db.files()
        new = [k for k, v in now.items() if (o := known.get(rel_of(k, self.folder))) is None or (o["size"], o["time"]) != tuple(v)]
        self.state["waiting"] = len(new) if power.must_wait(len(new), any(now[k][0] > 4_000_000 and str(k).lower().endswith((".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff")) for k in new)) else 0
        return self.state["waiting"] > 0

    def _restless(self, now) -> bool:
        """Only files that were read again a moment ago, and are being saved again: someone works on them, in a program that saves by itself.
        They are read when they have rested for half a minute, or every three minutes."""
        with opened(self.out) as db:
            known = db.files()
        t, here = time.monotonic(), {rel_of(k, self.folder): v for k, v in now.items()}
        new = [f for f, v in here.items() if f not in known or (known[f]["size"], known[f]["time"]) != tuple(v)]
        self.again = {f: a for f, a in self.again.items() if t - a < 900}
        if new and len(here) >= len(known) and all(f in known and f in self.again and t - self.again[f] < 180 for f in new) and any(time.time() - here[f][1] < 30 for f in new):
            return True
        self.again.update({f: t for f in new if f in known})
        return False

    def _build(self, notice=None, only_old=False):
        """only_old: no file is new, only photos of an older reading are read once more. That is quiet work, so nobody is told that the library is busy."""
        s = self.state
        s.update(busy=not only_old, done=0, total=0, file="", error="")
        start, read, done = time.monotonic(), [0], None
        go = self._old(notice, start) if notice else None

        def old(done, total):
            if s["busy"]:                       # the new files stand on the shelf
                s["version"] += 1
                s["busy"] = power.now = False
            return go(done, total)

        def progress(done, total, name):
            s.update(busy=True, done=done, total=total, file=name)
            read[0] = done
            if done == total or done % 5 == 0:
                s["version"] += 1
        try:
            done = build(self.folder, self.out, self.settings.get("lang", "eng+fra"), self.settings.get("ocr", True), self.settings.get("online", False),
                  log=lambda *_: None, progress=progress, gone=self.gone, once=go and old, only_old=only_old)
            self.photos = bool(self._old_photos())
            if not self.photos:
                s["old"] = None
            from .spells import tend
            for file, new in tend(self.out):    # the wishing books grow
                s["news"] = {"file": file, "new": new, "at": int(time.time())}
                self.wake.set()
        except Exception as e:
            faults.caught("watch")
            self.photos = False                 # tried again with the next new file
            s["old"] = None
            s["error"] = f"The new files could not be read ({type(e).__name__}). The rest of the library is unchanged."
        s.update(took=round(time.monotonic() - start, 1), read=read[0])
        if not only_old or done is not None or s["error"]:
            s["version"] += 1
        s["busy"] = False


def find_again(old: Path, known: dict, roots: list, most=6.0) -> list[dict]:
    """Where a folder went: places under these roots that hold the same files, the best first. Only names and sizes are looked at."""
    import os
    keys = sorted((k for k in known if not Path(k).is_absolute()), key=lambda k: (k.count("/"), k))
    some = keys[:: max(1, len(keys) // 24)][:24]
    if not some:
        return []
    end, rows, seen, queue = time.monotonic() + most, [], set(), [(Path(r), 0) for r in dict.fromkeys(str(x) for x in roots) if Path(r).is_dir()]
    heads = {k.split("/")[0] for k in some}
    while queue and time.monotonic() < end:
        d, deep = queue.pop(0)
        if str(d) in seen:
            continue
        seen.add(str(d))
        try:
            inside = list(os.scandir(d))
        except OSError:
            continue
        if d.name.lower() == old.name.lower() or heads & {e.name for e in inside}:
            n = 0
            for k in some:
                try:
                    n += (d / k).stat().st_size == known[k]["size"]
                except OSError:
                    pass
            if n >= max(1, .6 * len(some)):
                rows.append({"path": str(d), "n": n, "of": len(some)})
        if deep < 6:
            queue += [(Path(e.path), deep + 1) for e in inside if not e.name.startswith((".", "$")) and e.name.lower() not in ("windows", "appdata", "node_modules", "program files", "program files (x86)", "programdata") and _is_dir(e)]
    return sorted(rows, key=lambda r: (-r["n"], len(r["path"])))[:5]


def _is_dir(e) -> bool:
    try:
        return e.is_dir(follow_symlinks=False)
    except OSError:
        return False


def wait_idle(w: Watcher, version: int, timeout=60) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if w.state["version"] > version and not w.state["busy"]:
            return True
        time.sleep(.1)
    return False
