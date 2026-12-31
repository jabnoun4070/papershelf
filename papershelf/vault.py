"""What the reader wrote himself: notes, tags, corrections, exercise sheets, shelves. It cannot be made again from the files, so it is never taken lightly.

A damaged file is never overwritten: it is put aside, and the newest good copy takes its place. A file that another program holds for a moment is waited for.
Every change keeps the state before it, and every day with a change leaves one dated copy.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import zipfile
from datetime import date, datetime
from pathlib import Path

FILES = ("words.txt", "user.json", "fixes.json", "shelves.json", "me.json", "folders.json", "said.json", "sight.json", "spells.json", "recipes.json", "look.json", "templates.json", "reminders.json", "calendar.json", "aide.json", "scholar.json", "careful.json", "mail.json", "pen.json", "code.json", "hubs.json", "ready.json", "people.json", "contacts.json", "gist.json", "business.json", "missing.json", "journal.jsonl")
FOLDERS = {"sheets": "*.json", "topics": "*.txt", "plugins": "*.py", "remade": "*.json", "writing": "*.json", "code": "*.json", "exam": "*.json"}
NAMES = {"missing.json": "the books whose file is gone", "contacts.json": "your address book", "business.json": "the settings of your shop", "gist.json": "the names that you gave to kinds of files", "people.json": "the people that you confirmed", "moved.json": "which file became which", "ready.json": "what you set up at the start", "code.json": "how code runs", "hubs.json": "the programs you follow", "code": "a notebook of yours", "exam": "a figure of yours", "pen.json": "your own words", "writing": "a text of yours", "mail.json": "your mail accounts, without their keys", "scholar.json": "the papers and subjects you follow", "careful.json": "which references were checked", "templates.json": "your templates", "reminders.json": "your reminders", "calendar.json": "your calendar", "aide.json": "what the spirit noticed", "recipes.json": "your recipes", "look.json": "your settings", "user.json": "your notes and tags", "fixes.json": "your corrections", "shelves.json": "your shelves", "me.json": "your details for forms", "folders.json": "your choice of folders", "said.json": "what the eyes read", "sight.json": "your words about pictures", "spells.json": "the books you made", "updates.json": "the settings of updates", "sheets": "an exercise sheet", "remade": "a rebuilt page"}
PLACE, DAMAGED = "copies", "damaged"
NAME = re.compile(r"^\d{4}-\d{2}-\d{2}(?: \d{2}\.\d{2}\.\d{2} (?:yours|before))?\.zip$")
MOST = 200_000_000
LOCK = threading.RLock()


class Busy(OSError):
    """The file is there but cannot be opened now. Nothing may be written over it."""


def _text(path: Path) -> str | None:
    """The text of a file, None when there is none. Waits a moment for a program that holds it, such as an antivirus."""
    for n in range(12):
        try:
            return path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except UnicodeDecodeError:
            return ""
        except OSError:
            time.sleep(.05 * (n + 1))
    raise Busy(f"{path.name} is in use by another program. Nothing was changed. Try again in a moment.")


def _last(path: Path) -> Path:
    return path.with_name(path.name + ".last")


def _out(path: Path) -> Path:
    return path.parent.parent if path.parent.name in FOLDERS else path.parent


def load(path: Path, default):
    """The content of one of the reader's files. A damaged one is put aside and its newest good copy comes back."""
    path = Path(path)
    with LOCK:
        t = _text(path)
        if t is None:
            return default
        got = _parsed(t, default)
        return heal(path, default) if got is None else got


def shaped(d, **kinds) -> dict:
    """A dictionary whose parts have the kind that is expected. A part that was spoilt by hand or by another program starts empty."""
    d = d if isinstance(d, dict) else {}
    return {**d, **{k: d[k] if isinstance(d.get(k), t) else t() for k, t in kinds.items()}}


def _parsed(t, default):
    try:
        got = json.loads(t)
        return got if default is None or type(got) is type(default) else None
    except ValueError:
        return None


def heal(path: Path, default):
    out = _out(path)
    aside = out / PLACE / DAMAGED
    aside.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, aside / f"{path.stem} {datetime.now():%Y-%m-%d %H.%M.%S}{path.suffix}")
    good, when, rel, last = None, "", path.relative_to(out).as_posix(), _last(path)
    found = [(r["at"], r["name"]) for r in copies(out)] + ([(int(last.stat().st_mtime), "")] if last.exists() else [])
    for at, name in sorted(found, reverse=True):        # the newest first, whichever kind it is
        try:
            if name:
                with zipfile.ZipFile(out / PLACE / name) as f:
                    good = _parsed(f.read(rel).decode("utf-8"), default)
            else:
                good = _parsed(last.read_text(encoding="utf-8"), default)
        except (KeyError, OSError, zipfile.BadZipFile, UnicodeDecodeError):
            continue
        if good is not None:
            when = f"{datetime.fromtimestamp(at):%Y-%m-%d %H:%M}"
            break
    _write(path, json.dumps(default if good is None else good, ensure_ascii=False, separators=(",", ":")))
    what = NAMES.get(path.name) or NAMES.get(path.parent.name, path.name)
    say(out, f"The file with {what} was damaged. " + (f"The copy of {when} took its place." if good is not None else "No copy of it was found, so it starts again empty.") + " The damaged file is kept in copies/damaged.")
    return default if good is None else good


def say(out: Path, text: str) -> None:
    """Something the reader should know. It is shown on the page “Safety and updates”."""
    print(text, flush=True)
    f = Path(out) / PLACE / "told.json"
    try:
        old = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = []
    f.parent.mkdir(exist_ok=True)
    _write(f, json.dumps([*old, {"on": f"{datetime.now():%Y-%m-%d %H:%M}", "say": text}][-20:], ensure_ascii=False))


def told(out: Path, clear=False) -> list:
    f = Path(out) / PLACE / "told.json"
    if clear:
        f.unlink(missing_ok=True)
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _write(path: Path, text: str) -> None:
    """All of it on the disk, or nothing."""
    tmp = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for n in range(12):
            try:
                return os.replace(tmp, path)
            except PermissionError:             # held for a moment by another program
                if n == 11:
                    raise Busy(f"{path.name} is in use by another program, so the change was not saved. Try again in a moment.") from None
                time.sleep(.05 * (n + 1))
    finally:
        tmp.unlink(missing_ok=True)


def save(path: Path, data) -> None:
    path = Path(path)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    with LOCK:
        try:
            size, last = path.stat().st_size, _last(path)
            if size < 1_000_000 or not last.exists() or time.time() - last.stat().st_mtime > 300:       # a large sheet is saved at every word
                if size and _parsed(path.read_text(encoding="utf-8"), None) is not None:
                    shutil.copyfile(path, last)
        except (OSError, UnicodeDecodeError):
            pass
        _write(path, text)


# ---------- dated copies ----------
def _mine(out: Path) -> list[Path]:
    found = [out / f for f in FILES if (out / f).is_file()]
    for d, p in FOLDERS.items():
        found += sorted((out / d).glob(p)) if (out / d).is_dir() else []
    return found


def _mark(out: Path) -> str:
    return "|".join(f"{p.relative_to(out).as_posix()} {(s := p.stat()).st_size} {s.st_mtime_ns}" for p in _mine(out))


def copies(out: Path) -> list[dict]:
    """The newest first."""
    d = Path(out) / PLACE
    rows = [{"name": p.name, "size": p.stat().st_size, "at": int(p.stat().st_mtime), "kind": "yours" if "yours" in p.name else "before" if "before" in p.name else "day"} for p in d.glob("*.zip") if NAME.match(p.name)] if d.is_dir() else []
    return sorted(rows, key=lambda r: (-r["at"], r["name"]))


def copy(out: Path, kind="") -> str:
    """One zip with everything the reader wrote. kind: "yours" when he asked for it, "before" when something is about to replace it."""
    out = Path(out)
    with LOCK:
        d = out / PLACE
        d.mkdir(exist_ok=True)
        name = f"{datetime.now():%Y-%m-%d %H.%M.%S} {kind}.zip" if kind else f"{date.today().isoformat()}.zip"
        part, total, left = d / f".{name}.part", 0, 0
        try:
            with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
                for p in _mine(out):
                    size = p.stat().st_size
                    if total + size > MOST:     # rebuilt pages come last, so notes and sheets are always in
                        left += 1
                        continue
                    total += size
                    z.write(p, p.relative_to(out).as_posix())
            with zipfile.ZipFile(part) as z:
                if z.testzip():
                    raise OSError("The copy could not be read again.")
            os.replace(part, d / name)
        finally:
            part.unlink(missing_ok=True)
        (d / "mark.txt").write_text(_mark(out), encoding="utf-8")
        _thin(out)
        if left:
            say(out, f"{left} large files did not fit in the copy of today.")
        return name


def _thin(out: Path) -> None:
    """Every day of the last ten, one a week for two months, one a month for a year. The reader's own copies stay: the last twenty."""
    today, seen = date.today(), set()
    rows, own, before = copies(out), 0, 0
    for r in rows:
        day = date.fromisoformat(r["name"][:10])
        old = (today - day).days
        if r["kind"] == "yours":
            own += 1
            keep = own <= 20
        elif r["kind"] == "before":
            before += 1
            keep = before <= 5
        else:
            slot = day.isoformat() if old < 10 else f"w{day.isocalendar()[:2]}" if old < 62 else f"m{day:%Y-%m}" if old < 366 else ""
            keep = bool(slot) and slot not in seen
            seen.add(slot)
        if not keep:
            (Path(out) / PLACE / r["name"]).unlink(missing_ok=True)


def due(out: Path) -> bool:
    """Whether something changed since the last copy, and today has none that holds it."""
    f = Path(out) / PLACE / "mark.txt"
    now = _mark(Path(out))
    return bool(now) and (not f.exists() or f.read_text(encoding="utf-8") != now)


def restore(out: Path, name: str) -> int:
    """Put everything back as it was in a copy. What is there now is copied first, and what was made later stays. The list of moved files is not put back: it says what happened on the disk."""
    out = Path(out)
    if not NAME.match(str(name)) or not (out / PLACE / name).is_file():
        raise ValueError("This copy was not found.")
    with LOCK:
        with zipfile.ZipFile(out / PLACE / name) as z:
            if z.testzip():
                raise ValueError("This copy is damaged. Choose another one.")
            names = [n for n in z.namelist() if n in FILES and n != "journal.jsonl" or re.fullmatch(rf"({'|'.join(FOLDERS)})/[^/\\:]+", n) and ".." not in n]
            data = {n: z.read(n) for n in names}
        copy(out, "before")
        for n, b in data.items():
            (out / n).parent.mkdir(exist_ok=True)
            _write(out / n, b.decode("utf-8"))
        return len(data)


def check(out: Path) -> None:
    """At the start: every file of the reader can be read, or its copy comes back."""
    for p in _mine(Path(out)):
        if p.suffix == ".json":
            try:
                load(p, [] if p.name == "shelves.json" else {})
            except OSError as e:
                print(e, flush=True)


def keep(out: Path, stop: threading.Event | None = None) -> threading.Thread:
    """One copy for each day with a change."""
    stop = stop or threading.Event()

    def run():
        wait = 45
        while not stop.wait(wait):
            wait = 1200
            try:
                if due(out):
                    copy(out)
            except OSError as e:
                print("The daily copy was not made:", e, flush=True)
    t = threading.Thread(target=run, daemon=True)
    t.stop = stop
    t.start()
    return t


def drop(path: Path) -> None:
    """A sheet the reader threw away. The dated copies still hold it."""
    with LOCK:
        path.unlink(missing_ok=True)
        _last(path).unlink(missing_ok=True)


def last_day(out: Path) -> str:
    return next((r["name"][:10] for r in copies(out)), "")


__all__ = ["Busy", "check", "copies", "copy", "drop", "due", "last_day", "keep", "load", "restore", "save", "say", "told"]
