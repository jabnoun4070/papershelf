"""Move, rename and delete the reader's own files, only when the reader orders it, and always with a way back.

Every action is written down before it is done. Nothing is ever replaced: a name that is taken gets a number.
Deleted files go to the recycle bin of the system.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
import sys
import threading
import time
from pathlib import Path

from .disk import NEVER

LOCK = threading.RLock()
RUNS = {".exe", ".bat", ".cmd", ".com", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msi", ".msp", ".scr", ".lnk", ".reg", ".hta", ".jar", ".py", ".pyw", ".sh", ".cpl", ".inf", ".url", ".appref-ms", ".gadget", ".pif", ".apk", ".desktop"}
BAD_NAME = re.compile(r'[\x00-\x1f<>:"/\\|?*]')
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.I)


class Refused(ValueError):
    """The action is not done, and the reader is told why."""


class Hands:
    def __init__(self, out: Path, allowed):
        """allowed: a function that gives the folders where files may be changed."""
        self.out, self.allowed = Path(out).resolve(), allowed
        self.book = self.out / "journal.jsonl"

    # ------------------------------------------------------------ what may be touched

    def check(self, path, there=True) -> Path:
        if not isinstance(path, str) or not path.strip():
            raise Refused("No file was named.")
        p = Path(path)
        if not p.is_absolute() or ".." in p.parts:
            raise Refused("This is not the full path of a file.")
        real = Path(os.path.realpath(p.parent)) / p.name
        roots = [Path(os.path.realpath(r)) for r in self.allowed()]
        root = next((r for r in roots if r in real.parents), None)
        if root is None:
            raise Refused(f"{p.name} is outside the folders of your library.")
        inside = real.relative_to(root).parts
        if any(x.lower() in NEVER for x in inside) or any(x.lower() in NEVER for x in root.parts[1:]) and sys.platform == "win32":
            raise Refused("Folders of Windows and of programs are never changed from here.")
        if real == self.out or self.out in real.parents or real in self.out.parents:
            raise Refused("This is the library itself. It is not changed from here.")
        if there and not os.path.lexists(real):
            raise Refused(f"{p.name} is not there any more.")
        return real

    @staticmethod
    def good_name(name) -> str:
        name = BAD_NAME.sub(" ", str(name or "")).strip().rstrip(". ")
        if not name or RESERVED.match(name) or len(name) > 200:
            raise Refused("This name cannot be used for a file.")
        return name

    @staticmethod
    def free(target: Path, taken=()) -> Path:
        """The same name with a number when it is taken, on the disk or by a file of the same action."""
        t, n = target, 2
        stem, end = (target.name, "") if target.is_dir() else (target.stem, target.suffix)
        while os.path.lexists(t) or _key(t) in taken:
            t, n = target.with_name(f"{stem} ({n}){end}"), n + 1
        return t

    # ------------------------------------------------------------ the journal

    def _write(self, entry):
        self.out.mkdir(parents=True, exist_ok=True)
        with open(self.book, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def journal(self, limit=60) -> list:
        """The last actions, newest first."""
        done: dict = {}
        try:
            for line in self.book.read_text(encoding="utf-8").splitlines():
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if "id" in e:
                    done.setdefault(e["id"], {}).update(e)
        except OSError:
            return []
        return sorted((e for e in done.values() if e.get("steps")), key=lambda e: -e["id"])[:limit]

    def _act(self, what, say, steps, do) -> dict:
        """Write down, do, write down the result."""
        with LOCK:
            now = int(time.time() * 1000)
            last = self.journal(1)
            e = {"id": max(now, last[0]["id"] + 1 if last else 0), "do": what, "say": say, "steps": steps, "state": "begun"}
            self._write(e)
            good, bad = [], []
            for s in steps:
                try:
                    do(s)
                    good.append(s)
                except (OSError, Refused, shutil.Error) as x:
                    bad.append({"from": s["from"], "why": str(x) if isinstance(x, Refused) else _why(x)})
            e.update(steps=good, state="done", bad=bad)
            self._write(e)
            return e

    # ------------------------------------------------------------ the actions

    def move(self, paths, folder) -> dict:
        to = self.check(folder, there=False) if not self._is_root(folder) else Path(os.path.realpath(folder))
        if os.path.lexists(to) and not to.is_dir():
            raise Refused(f"{to.name} is a file, not a folder.")
        steps, taken = [], set()                # the names are settled before anything moves: a move that is cut off can then be found again in the journal
        for p in _list(paths):
            src = self.check(p)
            if src.parent == to:
                continue
            if src == to or src in to.parents:
                raise Refused("A folder cannot be put inside itself.")
            t = self.free(to / src.name, taken)
            taken.add(_key(t))
            steps.append({"from": str(src), "to": str(t)})
        if not steps:
            raise Refused("The files are already in this folder.")

        def do(s):
            to.mkdir(parents=True, exist_ok=True)
            t = self.free(Path(s["to"]))
            _carry(Path(s["from"]), t)
            s["to"] = str(t)
        made = [str(d) for d in (to, *to.parents) if not d.exists()]
        e = self._act("move", f"{_count(steps)} to {to.name or to}", steps, do)
        if made and e["steps"]:
            self._write({"id": e["id"], "made": made})
        return e

    def spread(self, pairs) -> dict:
        """Many files, each to its own folder: a whole folder put in order at once."""
        steps, taken = [], set()
        for p in pairs[:5000]:
            src = self.check(p.get("from"))
            to = Path(os.path.realpath(p["to"])) if self._is_root(p.get("to")) else self.check(p.get("to"), there=False)
            name = self.good_name(p["name"]) if p.get("name") else src.name
            if src.parent != to or name != src.name:
                t = self.free(to / name, taken)
                taken.add(_key(t))
                steps.append({"from": str(src), "to": str(t)})
        if not steps:
            raise Refused("There is nothing to move.")

        made = {str(d) for s in steps for d in Path(s["to"]).parents if not d.exists()}

        def do(s):
            t = Path(s["to"])
            t.parent.mkdir(parents=True, exist_ok=True)
            t = self.free(t)
            _carry(Path(s["from"]), t)
            s["to"] = str(t)
        e = self._act("move", f"{_count(steps)} put in order", steps, do)
        if made and e["steps"]:
            self._write({"id": e["id"], "made": sorted(made, key=len, reverse=True)})      # the deepest first
        return e

    def rename(self, path, name) -> dict:
        src, name = self.check(path), self.good_name(name)
        if src.is_file() and src.suffix and Path(name).suffix.lower() != src.suffix.lower():
            name += src.suffix                  # the ending says what the file is
        target = src.with_name(name)
        if target == src:
            raise Refused("It already has this name.")
        same = os.path.normcase(str(target)) == os.path.normcase(str(src))      # only the capitals change

        def do(s):
            t = target if same else self.free(target)
            os.rename(src, t)
            s["to"] = str(t)
        return self._act("rename", f"“{src.name}” to “{name}”", [{"from": str(src), "to": str(target)}], do)

    def delete(self, paths) -> dict:
        steps = [{"from": str(self.check(p))} for p in _list(paths)]

        def do(s):
            s["bin"] = to_bin(Path(s["from"]))
        return self._act("delete", f"{_count(steps)} to the recycle bin", steps, do)

    def folder(self, where, name) -> dict:
        parent = Path(os.path.realpath(where)) if self._is_root(where) else self.check(where)
        target = self.free(parent / self.good_name(name))

        def do(s):
            os.mkdir(s["to"])
        return self._act("folder", f"New folder “{target.name}”", [{"from": str(parent), "to": str(target)}], do)

    def undo(self, number) -> dict:
        """Put everything back where it was. An action that was cut off, or that could only be undone in part, goes on from what is really on the disk."""
        with LOCK:
            e = next((e for e in self.journal(100_000) if e["id"] == number), None)
            if not e or e["state"] not in ("done", "begun", "partly undone"):
                raise Refused("This action cannot be undone any more.")
            bad, back, cut, again = [], [], e["state"] == "begun", e["state"] != "done"
            for s in reversed(e["steps"]):
                try:
                    if e["do"] == "folder":
                        if again and not os.path.lexists(s["to"]):
                            continue
                    elif os.path.lexists(s["from"]) and (cut or again and not os.path.lexists(s.get("to") or "")) and not (e["do"] == "rename" and _key(s["from"]) == _key(s["to"])):
                        continue                # it was never moved, or it is back already
                    if e["do"] == "folder":
                        os.rmdir(s["to"])       # only when it is still empty
                    elif e["do"] == "delete":
                        t = self.free(Path(s["from"]))
                        t.parent.mkdir(parents=True, exist_ok=True)
                        from_bin(s.get("bin") or in_bin(Path(s["from"])), Path(s["from"]), t)
                        back.append(str(t))
                    else:
                        src, t = Path(s["to"]), Path(s["from"])
                        if not os.path.lexists(src):
                            raise Refused(f"{src.name} is not where it was put.")
                        t.parent.mkdir(parents=True, exist_ok=True)
                        t = t if os.path.normcase(str(t)) == os.path.normcase(str(src)) else self.free(t)
                        _carry(src, t)
                        back.append(str(t))
                except (OSError, Refused, shutil.Error) as x:
                    bad.append({"from": s["from"], "why": str(x) if isinstance(x, Refused) else _why(x)})
            made = e.get("made") or []
            for d in [made] if isinstance(made, str) else made:
                try:
                    os.rmdir(d)                 # only when it is still empty
                except OSError:
                    pass
            if e["do"] == "move":               # folders that were made for this and are empty again
                for d in sorted({str(Path(s["to"]).parent) for s in e["steps"]}, key=len, reverse=True):
                    if not self._is_root(d) and d not in {str(Path(s["from"]).parent) for s in e["steps"]} and _fresh(d, e["id"]):
                        try:
                            os.rmdir(d)
                        except OSError:
                            pass
            self._write({"id": number, "state": "undone" if not bad else "partly undone"})
            return {**e, "bad": bad, "back": back, "state": "undone" if not bad else "partly undone"}

    def _is_root(self, p) -> bool:
        return isinstance(p, str) and any(os.path.normcase(os.path.realpath(p)) == os.path.normcase(os.path.realpath(r)) for r in self.allowed())


def open_file(p: Path) -> None:
    """Open with the program Windows uses for it. Programs and scripts are not started from here."""
    if p.is_file() and p.suffix.lower() in RUNS:
        raise Refused("Programs and scripts are not started from the library. Use “Show in folder”.")
    import subprocess
    if sys.platform == "win32":
        os.startfile(str(p))                    # noqa: S606 - a document, checked above
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _list(paths):
    if not isinstance(paths, list) or not 0 < len(paths) <= 5000:
        raise Refused("Choose the files first.")
    return paths


def _count(steps):
    return f"“{Path(steps[0]['from']).name}”" if len(steps) == 1 else f"{len(steps)} files"


def _key(p) -> str:
    return os.path.normcase(str(p))


def _fresh(folder, since):
    try:
        return os.stat(folder).st_ctime * 1000 >= since - 5000
    except OSError:
        return False


def _why(x) -> str:
    n = getattr(x, "winerror", None)
    if n in (32, 33) or isinstance(x, PermissionError):
        return "It is open in another program, or protected. Close it and try again."
    if isinstance(x, FileNotFoundError):
        return "It is not there any more."
    if getattr(x, "errno", None) == 28:
        return "The disk is full."
    return f"The system refused ({x.__class__.__name__})."


def _carry(src: Path, to: Path) -> None:
    """Move. On another disk: copy, compare, and only then take the first one away."""
    try:
        os.rename(src, to)
        return
    except OSError as e:
        if isinstance(e, PermissionError) or getattr(e, "winerror", 17) not in (17, None) and e.errno != 18:
            raise
    if src.is_dir():
        shutil.copytree(src, to, symlinks=True)
        size = lambda d: sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
        if size(src) != size(to):
            shutil.rmtree(to, ignore_errors=True)
            raise Refused("The copy was not complete, so nothing was moved.")
        shutil.rmtree(src)
    else:
        shutil.copy2(src, to)
        if src.stat().st_size != to.stat().st_size:
            to.unlink(missing_ok=True)
            raise Refused("The copy was not complete, so nothing was moved.")
        src.unlink()


# ---------------------------------------------------------------- the recycle bin

def to_bin(p: Path) -> str:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes as w

        class Op(ctypes.Structure):
            _fields_ = [("hwnd", w.HWND), ("wFunc", w.UINT), ("pFrom", w.LPCWSTR), ("pTo", w.LPCWSTR), ("fFlags", ctypes.c_ushort), ("aborted", w.BOOL), ("maps", w.LPVOID), ("title", w.LPCWSTR)]
        # Allow undo, no window, no question. FOF_WANTNUKEWARNING makes it stop instead of deleting for ever.
        op = Op(None, 3, str(p) + "\0", None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, False, None, None)
        r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if r or op.aborted or os.path.lexists(p):
            raise Refused("Windows did not accept it in the recycle bin, so it was not deleted.")
        return "windows"
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Trash" if sys.platform != "darwin" else Path.home() / ".Trash"
    files = home / "files" if sys.platform != "darwin" else home
    files.mkdir(parents=True, exist_ok=True)
    t = Hands.free(files / p.name)
    if sys.platform != "darwin":
        from urllib.parse import quote
        (home / "info").mkdir(exist_ok=True)
        (home / "info" / f"{t.name}.trashinfo").write_text(f"[Trash Info]\nPath={quote(str(p))}\nDeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n", encoding="utf-8")
    _carry(p, t)
    return str(t)


def in_bin(was: Path) -> str:
    """Where a deleted file lies when the program stopped before it wrote that down."""
    if sys.platform == "win32":
        return "windows"                        # it is found there by its old path
    from urllib.parse import quote
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Trash"
    for f in sorted((home / "info").glob("*.trashinfo"), key=lambda f: f.stat().st_mtime, reverse=True) if (home / "info").is_dir() else []:
        if f"\nPath={quote(str(was))}\n" in f.read_text(encoding="utf-8", errors="replace"):
            return str(home / "files" / f.name[:-len(".trashinfo")])
    raise Refused(f"{was.name} was not found in the recycle bin. Open the recycle bin to look for it.")


def from_bin(where: str, was: Path, to: Path) -> None:
    if where != "windows":
        src = Path(where)
        if not os.path.lexists(src):
            raise Refused(f"{was.name} is no longer in the recycle bin.")
        _carry(src, to)
        (src.parent.parent / "info" / f"{src.name}.trashinfo").unlink(missing_ok=True)
        return
    # Windows keeps two files for each deleted one: $I… with the old path, and $R… with the content.
    best = None
    for top in Path(was.anchor, "$Recycle.Bin").glob("S-1-*"):
        try:
            notes = list(top.glob("$I*"))
        except OSError:
            continue                            # the bin of another user
        for f in notes:
            try:
                raw = f.read_bytes()
                kind = struct.unpack_from("<Q", raw)[0]
                name = raw[28:28 + 2 * struct.unpack_from("<I", raw, 24)[0]] if kind == 2 else raw[24:24 + 520]
                name = name.decode("utf-16-le", "ignore").split("\0")[0]
                when = struct.unpack_from("<Q", raw, 16)[0]
            except (OSError, struct.error):
                continue
            body = f.with_name("$R" + f.name[2:])
            if os.path.normcase(name) == os.path.normcase(str(was)) and os.path.lexists(body) and (best is None or when > best[0]):
                best = (when, f, body)
    if not best:
        raise Refused(f"{was.name} was not found in the recycle bin. Open the recycle bin to look for it.")
    _carry(best[2], to)
    best[1].unlink(missing_ok=True)
