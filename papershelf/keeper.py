"""The keeper of the library: a tidy copy, a verified backup, and a check for damaged files."""
from __future__ import annotations

import csv
import os
import re
import shutil
import sys
import threading
from pathlib import Path

from . import vault
from .library import digest, find_files, origin, read_json, write_json
from .spells import Room, safe
from .store import Store
from .works import Stopped


# What a long work is called on the page, by the function that does it. Those that stand in FIRM are not ended in the middle.
CALLED = {"try_out": "Trying the graphics card", "study": "Checking references", "read_all": "Reading what others wrote about it", "take": "Fetching a paper", "look_all": "Looking for people", "guess_all": "Looking for the names of logos", "rebuild": "Rebuilding a page", "gather": "Rebuilding pages", "fetch": "Downloading", "tidy": "Making a tidy copy", "backup": "Copying the library", "check": "Checking the library", "fill": "Writing the answers", "versions": "Making versions",
          "_twins": "Looking for doubles", "_mail_files": "Fetching attachments", "_handed": "Fetching what was handed in", "bring": "Downloading", "install": "Installing", "_brought": "Fetching from the internet", "take_mind": "Downloading", "trial": "Testing the translation"}
FIRM = {"install", "take_mind"}
FREE = {"study", "read_all"}                     # these only ask the internet: when an answer does not come, nobody waits for it


class Work:
    """One long task at a time, with its progress. It can be asked to end, and says what it was when the program closes under it.

    With `line`, a second task waits for its turn instead of being refused. Every task has a number, and its end can be asked for by this number.
    """

    def __init__(self, called="Working", line=False):
        self.state, self.one, self.called, self.run, self.name = {"busy": False}, threading.Lock(), called, None, ""
        self.long, self.line, self.past, self.n, self.shut, self.tell = line, [], {}, 0, False, lambda: None
        self.me = threading.local()

    def start(self, fn, *a, about="") -> dict:
        n = getattr(fn, "__name__", "")
        with self.one:
            job = {"fn": fn, "a": a, "name": n, "about": about, "what": CALLED.get(n, self.called), "run": f"{self.n + 1}"}
            if self.state.get("busy"):
                if any(j["name"] == n and j["a"] == a and j["about"] == about and n not in ("run", "count", "") for j in (self.now, *self.line)):
                    raise ValueError(f"This is at work already: {job['what']}.")
                if not self.long or len(self.line) >= 20 or self.shut:
                    raise ValueError(f"Something is still running: {self.state.get('what') or 'another task'}. Wait until it is done, or stop it.")
                self.line.append(job)
            else:
                self.shut = False
                self._go(job)
            self.n += 1
            self.me.run = job["run"]
        self.tell()
        return self.of(job["run"])

    def _go(self, job):
        run = {"halt": False, "id": job["run"]}
        self.now, self.name, self.run = job, job["name"], run
        self.state = {"busy": True, "done": 0, "total": 0, "say": "", "what": job["what"], "about": job["about"], "firm": job["name"] in FIRM, "run": job["run"]}
        threading.Thread(target=self._run, args=(job["fn"], job["a"], run), daemon=True).start()

    def of(self, run) -> dict:
        """The state of one task: waiting, at work, or how it ended."""
        with self.one:
            for k, j in enumerate(self.line, 1):
                if j["run"] == run:
                    return {"busy": True, "waiting": k, "done": 0, "total": 0, "say": f"It waits for: {self.state.get('what') or 'another task'}", "what": j["what"], "about": j["about"], "run": run}
            if self.state.get("run") == run or run not in self.past:
                return dict(self.state)
            return dict(self.past[run])

    def find(self, name, *of) -> str:
        """The number of a task of this kind for this thing, when it is at work or waits."""
        with self.one:
            for j in ([self.now] if self.state.get("busy") else []) + self.line:
                if j["name"] == name and all(x in j["a"] for x in of):
                    return j["run"]
        return ""

    def mine(self) -> dict:
        """The state of the task that this thread has started last."""
        return self.of(getattr(self.me, "run", None))

    def stop(self, run=None) -> bool:
        """The work ends at its next step. One that still waits is taken out of the line."""
        with self.one:
            j = next((j for j in self.line if j["run"] == run), None)
            if j:
                self.line.remove(j)
                self._past(run, {"busy": False, "say": "Stopped before it began.", "ok": False, "stopped": True, "run": run})
                return True
        if not self.state.get("busy") or self.state.get("firm") or run and self.state.get("run") != run:
            return False
        r = self.run
        r["halt"], self.state["ending"] = True, True
        if self.name in FREE:
            t = threading.Timer(1.5, lambda: self._end(r, {"busy": False, "say": "Stopped. What was done before is kept.", "ok": False, "stopped": True}))
            t.daemon = True
            t.start()
        return True

    def close(self) -> list[dict]:
        """The program ends: nothing new begins. Returns what still waited."""
        with self.one:
            self.shut, l = True, self.line
            self.line = []
        self.stop()
        return l

    def _past(self, run, state):
        self.past[run] = state
        while len(self.past) > 40:
            self.past.pop(next(iter(self.past)))

    def _end(self, run, state):
        """The end of one run. One that was given up before has nothing more to say."""
        with self.one:
            if self.run is not run:
                return
            self.run, self.state = None, {**state, "run": run["id"]}
            self._past(run["id"], self.state)
            if self.line and not self.shut:
                self._go(self.line.pop(0))
        self.tell()

    def _run(self, fn, a, run):
        def step(done, total, say=None):
            if run["halt"]:
                raise Stopped
            if self.run is run:
                self.state.update(done=done, total=total, **({"say": say} if say else {}))
        try:
            say = fn(*a, step)
            self._end(run, {"busy": False, "say": say, "ok": True})
        except Stopped as e:
            self._end(run, {"busy": False, "say": str(e) or "Stopped. What was done before is kept.", "ok": False, "stopped": True})
        except ValueError as e:
            self._end(run, {"busy": False, "say": str(e), "ok": False})
        except Exception as e:
            from . import faults
            faults.caught(getattr(fn, "__name__", "work"))
            self._end(run, {"busy": False, "say": f"It stopped ({type(e).__name__}: {e}). Your own files are unchanged.", "ok": False})


def _target(room: Room, path: str) -> Path:
    p = Path(str(path or "").strip().strip('"')).expanduser()
    if not str(path or "").strip() or not p.is_absolute():
        raise ValueError("Write the whole path of a folder, for example D:\\Backup.")
    p = p.resolve()
    src, out = room.folder.resolve(), room.out.resolve()
    if p == src or src in p.parents or p in src.parents or p == out or out in p.parents:
        raise ValueError("Choose a folder outside your own folder and outside the library.")
    if not p.parent.is_dir() and not p.is_dir():
        raise ValueError(f"This place does not exist: {p.parent}")
    return p


def tidy_place(room: Room) -> str:
    return str(room.folder.parent / f"{room.folder.name} (tidy)")


def tidy(out, path, step) -> str:
    """A second folder where every file has a clear name and a place. Copies are left out; the first folder stays as it is."""
    room = Room(out)
    to = _target(room, path)
    if to.exists() and any(to.iterdir()):
        raise ValueError("That folder is not empty. Choose a new name.")
    rows, taken = [], set()
    src = origin(room.out)
    ms = [m for m in room.all if not m.get("inside")]
    for n, m in enumerate(ms, 1):
        p = Path(src["folder"]) / m["file"]
        if not p.is_file():
            continue
        year = f"{m['year']} " if m.get("year") else ""
        name = p.stem if m.get("private") else safe(year + m["title"], 90)
        folder = to / ("Private" if m.get("private") else safe(m["kind"], 40) if m["kind"] in ("Data", "Code", "Picture", "Archive") else safe(m["subject"], 60)) / (safe(m["project"], 50) if m.get("project") else "")
        t, k = folder / f"{name}{p.suffix}", 2
        while str(t).lower() in taken:
            t, k = folder / f"{name} ({k}){p.suffix}", k + 1
        taken.add(str(t).lower())
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, t)
        rows.append([t.relative_to(to).as_posix(), m["file"], len(m.get("copies") or [])])
        step(n, len(ms))
    owner = {m["file"]: r[0] for m, r in ((m, next((r for r in rows if r[1] == m["file"]), None)) for m in ms) if r}
    for m in ms:                                # the technical files stay with the file that needs them
        for x in m.get("parts") or []:
            p = Path(src["folder"]) / x["file"]
            if p.is_file() and m["file"] in owner:
                t = (to / owner[m["file"]]).parent / "parts" / safe(Path(x["file"]).name, 120)
                t.parent.mkdir(parents=True, exist_ok=True)
                if not t.exists():
                    shutil.copy2(p, t)
                    rows.append([t.relative_to(to).as_posix(), x["file"], 0])
    with open(to / "Where everything came from.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["new name", "old name", "identical copies left out"])
        w.writerows(rows)
    return f"{len(rows)} files are in {to}. Programs that look for a file by its old name need the first folder, which is unchanged."


def backup(out, path, step) -> str:
    """Copy what is new or changed, then read every copy again to be sure."""
    room = Room(out)
    to = _target(room, path) / f"{safe(room.folder.name)} backup"
    files = find_files(room.folder, room.out)
    size = sum(p.stat().st_size for p in files)
    base = to if to.exists() else to.parent if to.parent.exists() else to.parent.parent
    old = read_json(to / "papershelf-backup.json", {})
    if shutil.disk_usage(base).free < size - sum(v["size"] for v in old.values()) + 50_000_000:
        raise ValueError("There is not enough free space on that disk.")
    new, wrote, bad = {}, 0, []
    for n, p in enumerate(files, 1):
        rel = p.relative_to(room.folder).as_posix()
        st, t = p.stat(), to / rel
        o = old.get(rel)
        if o and o["size"] == st.st_size and o["time"] == int(st.st_mtime) and t.is_file() and t.stat().st_size == st.st_size and digest(t) == o["id"]:
            new[rel] = o
        else:
            t.parent.mkdir(parents=True, exist_ok=True)
            if t.exists():                      # keep the earlier version
                keep = to / "_earlier versions" / f"{rel}.{int(t.stat().st_mtime)}{p.suffix}"
                keep.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(t, keep)
            shutil.copy2(p, t)
            d = digest(p)
            if digest(t) != d:
                bad.append(rel)
            new[rel] = {"id": d, "size": st.st_size, "time": int(st.st_mtime)}
            wrote += 1
        step(n, len(files))
    for f in ("user.json", "spells.json"):      # your tags, notes and wishes
        if (room.out / f).exists():
            shutil.copy2(room.out / f, to / f"papershelf-{f}")
    shutil.copy2(room.out / vault.PLACE / vault.copy(room.out), to / "papershelf-notes.zip")        # and your sheets, corrections and shelves
    write_json(to / "papershelf-backup.json", {**old, **new})
    if bad:
        raise ValueError(f"{len(bad)} copies are not equal to the original: {', '.join(bad[:3])}. The disk may be failing.")
    return f"{len(files)} files are safe in {to}: {wrote} new or changed, every copy was read again and is identical."


def check(out, step) -> str:
    """Files whose content changed although nobody saved them: the sign of a failing disk."""
    room = Room(out)
    with Store(room.out) as db:
        known = db.files()
    bad, gone = [], []
    for n, (rel, v) in enumerate(known.items(), 1):
        p = room.folder / rel
        try:
            st = p.stat()
            if st.st_size == v["size"] and int(st.st_mtime) == v["time"] and digest(p) != v["id"]:
                bad.append(rel)
        except OSError:
            gone.append(rel)
        step(n, len(known))
    write_json(room.out / "health.json", {"bad": bad, "gone": gone, "n": len(known)})
    if bad:
        return f"{len(bad)} files changed silently: {', '.join(bad[:5])}. Take them back from a backup, and check your disk."
    return f"All {len(known) - len(gone)} files are exactly as they were when the library first read them." + (f" {len(gone)} could not be opened." if gone else "")


def disks() -> list:
    """Places where a backup could go."""
    out = []
    if sys.platform == "win32":
        import ctypes
        import string
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        for i, c in enumerate(string.ascii_uppercase):
            if mask >> i & 1 and c not in "AB" and f"{c}:" != os.environ.get("SystemDrive", "C:") and ctypes.windll.kernel32.GetDriveTypeW(f"{c}:\\") in (2, 3):
                out.append(f"{c}:\\")
    else:
        for base in ("/Volumes", "/media", f"/media/{os.environ.get('USER', '')}", "/run/media"):
            if Path(base).is_dir():
                out += [str(p) for p in Path(base).iterdir() if p.is_dir() and re.sub(r"\W", "", p.name)]
    return out[:12]
