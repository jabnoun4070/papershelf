"""Keep the library up to date while it is open."""
from __future__ import annotations

import struct
import sys
import threading
import time
import traceback
from pathlib import Path

from . import facts, power, vault
from .library import _stamp, build, look_all, opened, other_folders, read_json, rel_of
from .ocr import languages
from .reader import VERSION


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
        src = read_json(self.out / "source.json", {})
        self.folder, self.settings = Path(src["folder"]), src.get("settings", {})
        self.state = {"version": 1, "busy": False, "done": 0, "total": 0, "file": "", "error": ""}
        self.wake, self.stop = threading.Event(), threading.Event()
        self.seen, self.moved = None, False

    def folders(self, more: list) -> None:
        """Read these folders too."""
        vault.save(self.out / "folders.json", {**vault.load(self.out / "folders.json", {}), "more": more})
        self.moved = True
        self.wake.set()

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def _look(self):
        if not self.folder.is_dir():            # an unplugged disk must not empty the library
            return None
        more, known = other_folders(self.out), None
        if any(not Path(m).is_dir() for m in more):
            with opened(self.out) as db:
                known = db.files()
        try:
            return look_all(self.folder, more, self.out, known)
        except OSError:
            return None

    def _changed(self, now) -> bool:
        with opened(self.out) as db:
            known = db.files()
        if self.seen is None and self._stale(known):
            return True
        if self.seen is None and self._old_facts():
            return True
        have = {str(self.folder / k): (v["size"], v["time"]) for k, v in known.items()}
        now = {str(self.folder / rel_of(k, self.folder)): v for k, v in now.items()}
        return now != have

    def _stale(self, known) -> bool:
        """At the start: files read by an older version, or before Tesseract was installed."""
        can = None
        with opened(self.out) as db:
            stamps, docs = db.stamps(), db.docs()
        for k in read_json(self.out / "source.json", {}).get("files", {}):
            folder = self.out / "papers" / k
            if k in docs and stamps[k] == _stamp(folder):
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
        for k in read_json(self.out / "source.json", {}).get("files", {}):
            f = read_json(self.out / "papers" / k / "facts.json", None)
            if (self.out / "papers" / k / "meta.json").exists():
                return not f or f.get("v") != facts.FACTS
        return False

    def _run(self):
        before, notice, last, cost = None, Notices([self.folder, *other_folders(self.out)], self.out), 0.0, 0.0
        while not self.stop.is_set():
            if self.moved:                      # the reader chose other folders
                self.moved = False
                notice, before = Notices([self.folder, *other_folders(self.out)], self.out), None
            if self.seen is not None and before == self.seen and not self.wake.is_set():
                # Nothing new: wait for a sign, and look by yourself only now and then. A folder that takes long to look through is looked at less often.
                quiet = time.monotonic() - last < (900 if notice.alive else max(self.every, 25 * cost))
                if quiet and not notice.changed():
                    self.wake.wait(.5)
                    continue
            notice.clear()
            start = time.monotonic()
            now = self._look()
            last, cost = time.monotonic(), time.monotonic() - start
            # Wait until a file stops growing: it may still be downloading.
            if now is not None and now == before and now != self.seen:
                if self._changed(now):
                    if self._wait(now):
                        before = now
                        self.wake.wait(20)
                        self.wake.clear()
                        continue
                    self._build()
                    power.now = False
                self.seen = now
            before = now
            self.wake.wait(min(self.every, 1.5) if not self.wake.is_set() else .4)
            self.wake.clear()

    def _wait(self, now) -> bool:
        """Many new files, or a long scan, wait for the plug when the computer runs on its battery."""
        with opened(self.out) as db:
            known = db.files()
        new = [k for k, v in now.items() if (o := known.get(rel_of(k, self.folder))) is None or (o["size"], o["time"]) != tuple(v)]
        self.state["waiting"] = len(new) if power.must_wait(len(new), any(now[k][0] > 4_000_000 and str(k).lower().endswith((".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff")) for k in new)) else 0
        return self.state["waiting"] > 0

    def _build(self):
        s = self.state
        s.update(busy=True, done=0, total=0, file="", error="")
        start, read = time.monotonic(), [0]

        def progress(done, total, name):
            s.update(done=done, total=total, file=name)
            read[0] = done
            if done == total or done % 5 == 0:
                s["version"] += 1
        try:
            build(self.folder, self.out, self.settings.get("lang", "eng+fra"), self.settings.get("ocr", True), self.settings.get("online", False),
                  log=lambda *_: None, progress=progress)
            from .spells import tend
            for file, new in tend(self.out):    # the wishing books grow
                s["news"] = {"file": file, "new": new, "at": int(time.time())}
                self.wake.set()
        except Exception as e:
            traceback.print_exc()
            s["error"] = f"The new files could not be read ({type(e).__name__}). The rest of the library is unchanged."
        s.update(took=round(time.monotonic() - start, 1), read=read[0])
        s["version"] += 1
        s["busy"] = False


def wait_idle(w: Watcher, version: int, timeout=60) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if w.state["version"] > version and not w.state["busy"]:
            return True
        time.sleep(.1)
    return False
