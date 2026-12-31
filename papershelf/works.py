"""Everything that is at work now, in one place: what it is, how far it is, and how to stop it.

An update or a closing program asks here first. What can go on by itself afterwards does so: the check of references, the order books, the backup, downloads, mail and new files.
What cannot is written down, and the reader is told after the start.
"""
from __future__ import annotations

import time
from pathlib import Path

from . import vault


class Stopped(Exception):
    """The reader, or an update, asked the work to end here."""


FILE = "works.json"
SELF = {"Checking references", "Reading the order books", "Copying to the backup", "Downloading", "Reading new files"}      # these go on by themselves after a start


def _many(srv, work, watcher) -> dict:
    return {"lib": work, "study": srv.study, "till": srv.till, "saver": srv.saver.work}


def running(srv, work, watcher) -> list[dict]:
    out = []
    for i, w in _many(srv, work, watcher).items():
        s = w.state
        if s.get("busy"):
            out.append({"id": i, "what": s.get("what") or w.called, "about": s.get("about") or "", "say": str(s.get("say") or "")[:100], "done": s.get("done") or 0, "total": s.get("total") or 0, "stop": not s.get("firm"), "ending": bool(s.get("ending"))})
    if watcher and watcher.state.get("busy"):
        out.append({"id": "watch", "what": "Reading new files", "about": "", "say": str(watcher.state.get("file") or "")[:100], "done": watcher.state.get("done") or 0, "total": watcher.state.get("total") or 0, "stop": False, "ending": False})
    if srv.getter.now:
        out.append({"id": "get", "what": "Downloading", "about": "", "say": "", "done": srv.getter.at[0], "total": srv.getter.at[1], "stop": True, "ending": bool(srv.getter.end)})
    for j in srv.tray.jobs():
        if j.get("state") in ("busy", "waiting"):
            out.append({"id": "tray:" + j["id"], "what": "A quick task", "about": ", ".join(str(x.get("name") or "") for x in j.get("inputs") or [])[:100], "say": str(j.get("now") or "")[:100], "done": j.get("done") or 0, "total": j.get("total") or 0, "stop": True, "ending": j["id"] in srv.tray.stops})
    return out


def stop(srv, work, watcher, i: str) -> None:
    if i == "get":
        return srv.getter.stop()
    if i.startswith("tray:"):
        return srv.tray.stop(i[5:])
    w = _many(srv, work, watcher).get(i)
    if not w or not w.state.get("busy"):
        raise ValueError("This has ended already.")
    if i == "saver":                            # it closes its file first
        from . import backup
        w.state["ending"] = True
        return backup.STOP.set()
    if i == "study":
        from . import scholar
        scholar.go_on(srv.updates.out, False)
    if not w.stop():
        raise ValueError("This one cannot be stopped in the middle.")


def pause(srv, work, watcher, most=12.0) -> list[dict]:
    """Before the program closes: everything ends at its next step, and what does not go on by itself is written down."""
    out = Path(srv.updates.out)
    now = running(srv, work, watcher)
    left = [{"what": r["what"], "about": r["about"]} for r in now if r["what"] not in SELF]
    if left:
        vault.save(out / FILE, {"left": left, "on": int(time.time())})
    parts = None
    if any(r["id"] == "study" for r in now):
        from . import scholar
        parts = scholar
    for i, w in _many(srv, work, watcher).items():
        if w.state.get("busy"):
            w.stop()
    end = time.monotonic() + most
    while time.monotonic() < end and any(w.state.get("busy") and not w.state.get("firm") for w in _many(srv, work, watcher).values()):
        time.sleep(.1)
    if parts:                                   # not the reader stopped it: it goes on after the start
        parts.go_on(out)
    return left


def left(out) -> list[dict]:
    """What was cut short the last time. It is said once."""
    f = Path(out) / FILE
    l = vault.load(f, {}).get("left") if f.is_file() else None
    f.unlink(missing_ok=True)
    return [x for x in l if isinstance(x, dict)] if isinstance(l, list) else []
