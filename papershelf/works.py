"""Everything that is at work now, in one place: what it is, how far it is, and how to stop it.

Every long work of the program is seen from here, whoever started it: the reader, or the program by itself (`own`).
An update or a closing program asks here first. What can go on by itself afterwards does so: the check of references, the order books, the backup, downloads, mail, new files, quick tasks and rebuilt pages.
What cannot is written down, and the reader is told after the start.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

from . import vault


class Stopped(Exception):
    """The reader, or an update, asked the work to end here."""


FILE = "works.json"
SELF = {"Checking references", "Reading the order books", "Copying to the backup", "Downloading", "Reading new files", "A quick task"}      # these go on by themselves after a start
AGAIN = {"rebuild", "look_all", "guess_all", "check", "trial"}        # and these are started again with the same words


# ---------- small works without a state of their own ----------
ASIDE: dict[int, dict] = {}
_one, _n = threading.Lock(), [0]


def aside(out, what: str, fn, *a, about="") -> None:
    """A work that the program does by itself, in a thread. It gets `step`, is seen in the list, and ends when the reader stops it."""
    with _one:
        if any(r["what"] == what and r["out"] == str(out) for r in ASIDE.values()):
            return                              # the one before is not finished
        _n[0] += 1
        i, r = _n[0], {"out": str(out), "what": what, "about": about, "say": "", "done": 0, "total": 0, "halt": False, "since": time.time()}
        ASIDE[i] = r

    def step(done=0, total=0, say=None):
        if r["halt"]:
            raise Stopped
        r.update(done=done, total=total, **({"say": say} if say else {}))

    def go():
        try:
            fn(*a, step)
        except Stopped:
            pass
        except Exception:
            from . import faults
            faults.caught(what)
        finally:
            ASIDE.pop(i, None)
    threading.Thread(target=go, daemon=True).start()


def _many(srv, work, watcher) -> dict:
    return {"lib": work, "study": srv.study, "till": srv.till, "saver": srv.saver.work}


LOOKS = {"sort": "Looking at the pictures", "logos": "Looking for logos", "gist": "Reading what each paper is about", "contacts": "Looking for contacts in the papers", "near": "Learning what each file means", "tell": "Describing a picture"}


def running(srv, work, watcher) -> list[dict]:
    out = []

    def row(i, what, about="", say="", done=0, total=0, stop=True, ending=False, own=False, **k):
        out.append({"id": i, "what": what, "about": str(about or "")[:160], "say": str(say or "")[:100], "done": done or 0, "total": total or 0, "stop": bool(stop), "ending": bool(ending), "own": own, **k})
    for i, w in _many(srv, work, watcher).items():
        s = w.state
        if s.get("busy"):
            row(i, s.get("what") or w.called, s.get("about"), s.get("say"), s.get("done"), s.get("total"), not s.get("firm"), s.get("ending"))
        for j in list(w.line):
            row(f"{i}:{j['run']}", j["what"], j["about"], "", waiting=True)
    if watcher and watcher.state.get("busy"):
        row("watch", "Reading new files", "", watcher.state.get("file"), watcher.state.get("done"), watcher.state.get("total"), False)
    if watcher and (o := watcher.state.get("old")) and o["done"] < o["total"]:
        row("old", "Reading older photos better", "", "", o["done"], o["total"], own=True, pause=True, paused=o["paused"])
    if srv.getter.now:
        row("get", "Downloading", "", "", *srv.getter.at[:2], ending=srv.getter.end)
    for j in srv.tray.jobs():
        if j.get("state") in ("busy", "waiting"):
            row("tray:" + j["id"], "A quick task", ", ".join(str(x.get("name") or "") for x in j.get("inputs") or []), j.get("now"), j.get("done"), j.get("total"), ending=j["id"] in srv.tray.stops, **({"waiting": True} if j["state"] == "waiting" else {}))
    if (p := getattr(srv, "phones", None)):
        for j in list(p.jobs.values()):
            if j.get("busy"):
                row("phone:" + j["id"], "Photos from the phone", j.get("title"), j.get("say"), j.get("done"), j.get("total"), ending=j.get("halt"))
    if (e := getattr(srv, "exports", None)):
        for pid, j in list(e.jobs.items()):
            if j.get("state") == "busy":
                row("tex:" + pid, "Writing a book as LaTeX", j.get("title"), e.state(pid).get("step"))
    if (k := getattr(srv, "looker", None)) and k.now:
        row("look", LOOKS.get(k.now, "Looking at the pictures"), "", "", *k.at[:2], ending=k.off(), own=k.now != "tell")
    if (d := getattr(srv, "disk", None)) and d.state.get("busy"):
        row("disk", "Learning the names of all files", "", d.state.get("at"), d.state.get("done"), 0, ending=d.stop.is_set(), own=True)
    if (m := getattr(srv, "post", None)) and m.busy:
        row("mail", "Reading the mail", "", "", *m.at[:2], ending=m.halt, own=True)
    here = str(srv.updates.out)
    for i, r in list(ASIDE.items()):
        if r["out"] == here:
            row(f"aside:{i}", r["what"], r["about"], r["say"], r["done"], r["total"], ending=r["halt"], own=True)
    return out


def stop(srv, work, watcher, i: str) -> None:
    kind, _, rest = i.partition(":")
    if i == "get":
        return srv.getter.stop()
    if kind == "tray":
        return srv.tray.stop(rest)
    if kind == "phone" and (j := srv.phones.jobs.get(rest)):
        j["halt"] = True
        return None
    if kind == "tex":
        return srv.exports.stop(rest)
    if i == "look":
        return srv.looker.halt()
    if i == "old" and watcher:
        return watcher.pause(True)
    if i == "disk":
        return srv.disk.stop.set()
    if i == "mail":
        srv.post.halt = True
        return None
    if kind == "aside" and rest.isdigit() and (r := ASIDE.get(int(rest))):
        r["halt"] = True
        if r["what"] == "Checking references":  # it would begin again in a minute
            from . import careful
            careful.rest(srv.updates.out)
        return None
    w = _many(srv, work, watcher).get(kind)
    if not w or not w.state.get("busy"):
        raise ValueError("This has ended already.")
    if rest:                                    # it still waits for its turn
        if not w.stop(rest):
            raise ValueError("This has ended already.")
        return None
    if i == "saver":                            # it closes its file first
        from . import backup
        w.state["ending"] = True
        return backup.STOP.set()
    if i == "study":
        from . import scholar
        scholar.go_on(srv.updates.out, False)
    if not w.stop():
        raise ValueError("This one cannot be stopped in the middle.")
    return None


def pause(srv, work, watcher, most=12.0) -> list[dict]:
    """Before the program closes: everything ends at its next step, and what does not go on by itself is written down."""
    out = Path(srv.updates.out)
    now = [r for r in running(srv, work, watcher) if not r["own"]]
    again = []
    for i, w in _many(srv, work, watcher).items():
        jobs = [w.now] if w.state.get("busy") else []
        for j in [*jobs, *w.line]:
            a = [str(x) if isinstance(x, Path) else x for x in j["a"]][:1 if j["name"] == "guess_all" else None]
            if i in ("lib", "study") and j["name"] in AGAIN and all(isinstance(x, (str, int, float, bool)) for x in a[1:]):
                again.append({"work": i, "name": j["name"], "of": j["fn"].__module__.rsplit(".", 1)[-1], "a": a[1:], "about": j["about"], "what": j["what"]})
    known = [(g["what"], g["about"]) for g in again]
    left = [{"what": r["what"], "about": r["about"]} for r in now if r["what"] not in SELF and (r["what"], r["about"]) not in known]
    if left or again:
        vault.save(out / FILE, {"left": left, "again": again, "on": int(time.time())})
    parts = None
    if any(r["id"] == "study" for r in now):
        from . import scholar
        parts = scholar
    for r in list(ASIDE.values()):
        r["halt"] = r["halt"] or r["out"] == str(out)
    for w in _many(srv, work, watcher).values():
        w.close()
    end = time.monotonic() + most
    while time.monotonic() < end and any(w.state.get("busy") and not w.state.get("firm") for w in _many(srv, work, watcher).values()):
        time.sleep(.1)
    if parts:                                   # not the reader stopped it: it goes on after the start
        parts.go_on(out)
    return left


def left(out) -> tuple[list[dict], list[dict]]:
    """What was cut short the last time: what the reader has to know, and what is started again. It is said once."""
    f = Path(out) / FILE
    d = vault.load(f, {}) if f.is_file() else {}
    f.unlink(missing_ok=True)
    rows = lambda k: [x for x in d.get(k) or [] if isinstance(x, dict)] if isinstance(d, dict) and isinstance(d.get(k), list) else []
    return rows("left"), rows("again")


def go_on(srv, work, again: list[dict]) -> None:
    """Start again what the last closing has cut. Only works that are known here, with plain words."""
    import importlib
    for g in again:
        w = {"lib": work, "study": srv.study}.get(g.get("work"))
        if not w or g.get("name") not in AGAIN or g.get("of") not in ("studio", "people", "logos", "keeper", "tongues"):
            continue
        fn = getattr(importlib.import_module("papershelf." + g["of"]), g["name"], None)
        extra = [srv.spirit] if g["name"] == "guess_all" else []
        try:
            w.start(fn, srv.updates.out, *extra, *(g.get("a") or []), about=str(g.get("about") or ""))
        except ValueError:
            continue
