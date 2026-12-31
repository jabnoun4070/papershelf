"""The memory of the program: when it started and ended, and what went wrong, with day and version. It outlives a start, an update and a crash.

It stays in the library folder. The report that can be sent (`report`) takes only the kind of a fault and the lines of code from here, never the words.
"""
from __future__ import annotations

import faulthandler
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from . import __version__

FILE, RUN, CRASH, MOST = "faults.jsonl", "running.json", "crash.log", 400
PLACE = "PAPERSHELF_FAULTS"                      # the processes of the program find the same memory
_one, _crash = threading.Lock(), None


def _file() -> Path | None:
    p = os.environ.get(PLACE)
    return Path(p) / FILE if p else None


def rows(out=None) -> list[dict]:
    f = Path(out) / FILE if out else _file()
    try:
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines() if f else []
    except OSError:
        return []
    got = []
    for x in lines:
        try:
            r = json.loads(x)
        except ValueError:                       # a line that was cut by a crash
            continue
        if isinstance(r, dict):
            got.append(r)
    return got


def _write(r: dict) -> None:
    f = _file()
    if not f:
        return
    with _one:
        try:
            if f.exists() and f.stat().st_size > 1_500_000:
                keep_ = rows(f.parent)[-MOST:]
                t = f.with_suffix(".tmp")
                t.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in keep_), encoding="utf-8")
                os.replace(t, f)
            with open(f, "a", encoding="utf-8") as h:
                h.write(json.dumps({"at": int(time.time()), "v": __version__, **r}, ensure_ascii=False) + "\n")
        except OSError:
            pass


def _code(tb) -> list[str]:
    """The last places in the code, from the inside to the outside."""
    out = []
    for f in reversed(traceback.extract_tb(tb)[-8:]):
        p = f.filename.replace("\\", "/")
        out.append(f"{'/'.join(p.split('/')[-2:]) if '/papershelf/' in p or 'site-packages' in p or '/lib/' in p.lower() else 'another file'}:{f.lineno} {f.name}")
    return out


_last: dict = {}


def keep(where: str, e: BaseException | None = None, say="", **more) -> None:
    """Write one fault down. The same one again within a minute only counts."""
    r = {"where": where, "kind": type(e).__name__ if e else more.pop("kind", "Note"), "say": str(say or e or "")[:300], "code": _code(e.__traceback__) if e else more.pop("code", []), **more}
    k = (where, r["kind"], *r["code"][:1])
    now = time.monotonic()
    if e and now - _last.get(k, -99) < 60:
        return
    if len(_last) > 500:
        _last.clear()
    _last[k] = now
    _write(r)


def caught(where: str) -> None:
    """Inside an `except`: say it in the log as before, and remember it."""
    traceback.print_exc()
    e = sys.exc_info()[1]
    if e:
        keep(where, e)


def _threads(a):
    if a.exc_type is not SystemExit:
        traceback.print_exception(a.exc_type, a.exc_value, a.exc_traceback)
        keep(f"thread {a.thread.name.split(' ')[0] if a.thread else ''}".strip(), a.exc_value or a.exc_type())


def place(out) -> None:
    os.environ[PLACE] = str(Path(out))


def start(out) -> dict | None:
    """The program begins. Returns what is known when the one before did not end as it should."""
    from .library import read_json, write_json
    global _crash
    out = Path(out)
    place(out)
    before, cut = read_json(out / RUN, None), None
    try:
        crash = (out / CRASH).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        crash = ""
    if isinstance(before, dict) and before.get("pid") != os.getpid():
        from .door import alive
        if not alive(int(before.get("pid") or 0)):
            cut = {"since": before.get("at"), "doing": before.get("doing") or [], "crash": _native(crash)}
            keep("program", None, "The program ended without closing.", kind="Crash" if crash else "Cut", code=cut["crash"], was=before.get("version"), since=before.get("at"), doing=cut["doing"])
    try:
        if _crash is None:
            _crash = open(out / CRASH, "w", encoding="utf-8")
            faulthandler.enable(_crash)
    except (OSError, ValueError):
        _crash = None
    threading.excepthook = _threads
    write_json(out / RUN, {"pid": os.getpid(), "version": __version__, "at": int(time.time())})
    _write({"where": "program", "kind": "Start"})
    return cut


def _native(text: str) -> list[str]:
    """A crash below Python leaves only the lines of code where it happened."""
    import re
    text = text.split("Current thread", 1)[-1].split("\n\n")[0]        # the thread that broke, not the others that slept
    return [f"{'/'.join(m[0].replace(chr(92), '/').split('/')[-2:])}:{m[1]} {m[2]}" for m in re.findall(r'File "(.+?)", line (\d+) in (\S+)', text)][:8]


def note(out, port=None, doing=None) -> None:
    """Where the program can be found, and what it is busy with: for an update, and for the start after a crash."""
    from .library import read_json, write_json
    d = read_json(Path(out) / RUN, {})
    d = d if isinstance(d, dict) else {}
    d.update({k: v for k, v in (("port", port), ("doing", doing)) if v is not None})
    try:
        write_json(Path(out) / RUN, d)
    except OSError:
        pass


def close(out) -> None:
    """The program ends as it should."""
    _write({"where": "program", "kind": "End"})
    try:
        (Path(out) / RUN).unlink(missing_ok=True)
    except OSError:
        pass


def told(out, most=60) -> list[dict]:
    """For the page: the last faults, newest first, the same one only once with its number."""
    got: dict = {}
    for r in reversed(rows(out)):
        if r.get("kind") in ("Start", "End"):
            continue
        k = (r.get("where"), r.get("kind"), (r.get("code") or [""])[0], r.get("say") if not r.get("code") else "")
        if k in got:
            got[k]["n"] += 1
        else:
            got[k] = {**r, "n": 1}
    return list(got.values())[:most]
