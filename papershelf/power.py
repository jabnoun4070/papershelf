"""How hard Papershelf may work on this computer.

Each part has a level of its own, because a computer can be strong in one thing and weak in another: many cores and no graphics chip, for example.
"auto" decides from what is measured: cores, memory that is free now, the speed of the processor, and whether the plug is in. The reader's own choice always wins.
Every function works at every level. Only the speed, and what is left for other programs, changes. A scan is always read with the same care.
"""
from __future__ import annotations

import io
import json
import os
import platform
import sys
import threading
import time
from pathlib import Path

LEVELS = ("light", "balanced", "full")
PARTS = ("reading", "mind", "battery")
WAIT = 12                       # so many new files, or a scan, are worth waiting for the plug
_LOCK, _TIMING = threading.RLock(), threading.Lock()
now = False                     # the reader said: do not wait for the plug


def file() -> Path:
    from . import eyes
    return eyes.home().parent / "power.json"


def saved() -> dict:
    try:
        d = json.loads(file().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(**more) -> dict:
    with _LOCK:
        d = {**saved(), **more}
        f = file()
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f"{f.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        os.replace(tmp, f)
        return d


# ---------- the computer ----------
def cores() -> int:
    """The ones this program may use."""
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def memory() -> tuple[float, float]:
    """All of it, and what is free now, in GB."""
    try:
        if sys.platform == "win32":
            import ctypes

            class M(ctypes.Structure):
                _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong), *[(k, ctypes.c_ulonglong) for k in ("total", "free", "a", "b", "c", "d", "e")]]
            m = M()
            m.n = ctypes.sizeof(M)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return m.total / 2**30, m.free / 2**30
        elif sys.platform == "linux":
            d = {k: int(v.split()[0]) for k, _, v in (x.partition(":") for x in Path("/proc/meminfo").read_text().splitlines()) if v.strip()}
            return d["MemTotal"] / 2**20, d["MemAvailable"] / 2**20
        all_ = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
        return all_, all_ / 2
    except (OSError, ValueError, KeyError, AttributeError, IndexError):
        return 8.0, 3.0


def battery() -> dict:
    """{has, plugged, left}: left in percent, or None."""
    try:
        if sys.platform == "win32":
            import ctypes

            class S(ctypes.Structure):
                _fields_ = [("line", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("left", ctypes.c_ubyte), ("save", ctypes.c_ubyte), ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]
            s = S()
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
                has = s.flag != 255 and not s.flag & 128
                return {"has": has, "plugged": not has or s.line != 0, "left": s.left if has and s.left <= 100 else None}
        elif sys.platform == "linux":
            for p in Path("/sys/class/power_supply").glob("BAT*"):
                return {"has": True, "plugged": (p / "status").read_text().strip() != "Discharging", "left": int((p / "capacity").read_text())}
        elif sys.platform == "darwin":
            import re
            import subprocess
            t = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=3).stdout
            if m := re.search(r"(\d+)%", t):
                return {"has": True, "plugged": "Battery Power" not in t, "left": int(m[1])}
    except (OSError, ValueError, AttributeError):
        pass
    return {"has": False, "plugged": True, "left": None}


def name() -> str:
    return f"{platform.machine()} {platform.processor()} {cores()} {memory()[0]:.0f}"


def speed() -> float | None:
    """Plain pages drawn in a second by one core. None before it is measured."""
    s = saved().get("speed") or {}
    return s.get("pages") if s.get("of") == name() else None


def measure() -> float:
    """Draw a page a few times, for about a quarter of a second. Done once, and again when the computer is another one."""
    with _TIMING:
        if got := speed():
            return got
        import pypdfium2 as pdfium
        from reportlab.pdfgen.canvas import Canvas
        b = io.BytesIO()
        c = Canvas(b, pagesize=(595, 842))
        for n in range(56):
            c.drawString(50, 800 - n * 13.5, f"{n:02d} The lamp of the harbour is lit in the evening, and its keeper writes the height of the water.")
        c.save()
        best, end = 9.0, time.perf_counter() + .3
        with pdfium.PdfDocument(b.getvalue()) as pdf:
            for n in range(40):
                t = time.perf_counter()
                p = pdf[0]
                p.render(scale=2).to_pil().convert("L").resize((400, 566))
                p.close()
                best = min(best, time.perf_counter() - t)
                if n > 3 and time.perf_counter() > end:
                    break
        pages = round(1 / max(best, 1e-4), 1)
        try:
            _keep(speed={"of": name(), "pages": pages, "on": int(time.time())})
        except OSError:
            pass
        return pages


# ---------- the plan ----------
SLOW = 12                       # pages in a second: an old or saving processor


def _auto(part: str, n: int, total: float, bat: dict, quick: float | None) -> tuple[str, str]:
    slow = quick is not None and quick < SLOW
    if part == "battery":
        return ("wait", "Long reading waits for the plug, so the battery lasts.") if bat["has"] else ("go", "This computer has no battery.")
    if part == "reading":
        if not bat["plugged"]:
            return "light", "The computer runs on its battery."
        if n <= 2 or total < 6:
            return "light", f"{n} {'core' if n == 1 else 'cores'} and {total:.0f} GB of memory leave little for other programs."
        if bat["has"]:                          # a laptop gets hot and loud long before its cores are used up
            return "balanced", "A part of the cores read, so that a laptop stays cool. “Full” is faster, and hot."
        return "balanced", "Half of the cores read, the others stay for your programs."
    if total < 7 or slow:
        return "light", "The small model answers in good time here." if total >= 7 else f"The small model fits in {total:.0f} GB of memory."
    if total >= 15 and n >= 12 and quick is not None and quick > 3 * SLOW:
        return "full", "This computer is strong enough for the largest model."
    return "balanced", f"The middle model fits in {total:.0f} GB of memory. The largest one would be slow on this processor."


def plan() -> dict:
    """{part: {choice, level, why}}, and what follows from it."""
    n, (total, free), bat, own, quick = cores(), memory(), battery(), saved(), speed()
    out = {}
    from . import card
    c = card.best()
    for part in PARTS:
        level, why = _auto(part, n, total, bat, quick)
        if part == "mind" and c and c["memory"] >= 3.8 and total >= 12 and card.use("mind") and ((card.kept().get("mind") or {}).get("card") or {}).get("writes", 0) >= 24:
            level, why = "full", "Your graphics card is quick enough for the largest model."
        choice = own.get(part) if own.get(part) in (("wait", "go") if part == "battery" else LEVELS) else "auto"
        out[part] = {"choice": choice, "level": level if choice == "auto" else choice, "why": why if choice == "auto" else "You chose this."}
    use = {"light": 1, "balanced": max(1, n // (4 if bat["has"] else 2)), "full": n}[out["reading"]["level"]]      # cores at work
    jobs = min(use, 12)
    room = max(1, int((free - .8) / (.75 if _eyes() else .45)))      # what a reader needs, with something left for the rest
    jobs, tight = min(jobs, room), room < jobs
    out["reading"] |= {"jobs": jobs, "tight": tight, "side": max(1, min(4, use // jobs))}
    out["mind"]["threads"] = {"light": max(1, n // 4), "balanced": max(1, min(8, n // 2 if n > 4 else n - 1)), "full": max(1, min(12, n - 1))}[out["mind"]["level"]]
    return out


def _eyes() -> bool:
    try:
        from . import eyes
        return eyes.ready()
    except Exception:
        return False


def choose(part: str, level: str) -> None:
    if part not in PARTS or level not in ("auto", *(("wait", "go") if part == "battery" else LEVELS)):
        raise ValueError("The request could not be read.")
    _keep(**{part: level})


def about() -> dict:
    total, free = memory()
    return {"computer": {"cores": cores(), "memory": round(total, 1), "free": round(free, 1), "speed": speed(), "battery": battery()}, "parts": plan()}


def advised() -> str:
    """The model that suits this computer."""
    return {"light": "small", "balanced": "medium", "full": "large"}[plan()["mind"]["level"]]


def must_wait(new: int, heavy: bool) -> bool:
    """Long work on the battery waits, unless the reader said to go on."""
    if now or not (new >= WAIT or heavy):
        return False
    return plan()["battery"]["level"] == "wait" and not battery()["plugged"]


# ---------- the readers ----------
def humble() -> None:
    """The programs the reader works with come first."""
    try:
        if sys.platform == "win32":
            import ctypes
            k = ctypes.windll.kernel32
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)       # below normal
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass


def humble_thread() -> None:
    """Only this one line of work steps back."""
    try:
        if sys.platform == "win32":
            import ctypes
            k = ctypes.windll.kernel32
            k.GetCurrentThread.restype = ctypes.c_void_p
            k.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]
            k.SetThreadPriority(k.GetCurrentThread(), -1)
    except (OSError, AttributeError):
        pass


TOUCH = [time.time()]           # the last time somebody asked the library for something


def idle() -> float:
    """Seconds since somebody touched the computer. Where the system does not tell, since somebody used the library."""
    mine = time.time() - TOUCH[0]
    if sys.platform == "win32":
        try:
            import ctypes

            class Last(ctypes.Structure):
                _fields_ = [("size", ctypes.c_uint), ("at", ctypes.c_uint)]
            v = Last(ctypes.sizeof(Last), 0)
            if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(v)):
                return ((ctypes.windll.kernel32.GetTickCount() - v.at) & 0xFFFFFFFF) / 1000
        except (OSError, AttributeError):
            pass
    return mine


def _born(side: int) -> None:
    humble()
    from . import eyes, library, ocr      # noqa: F401  (loaded now, so the first file does not wait)
    ocr.SIDE = eyes.THREADS[0] = side


class Readers:
    """The processes that read files. After the first file they stay for a while, so the next one is on the shelf at once."""

    def __init__(self):
        self.lock, self.pool, self.has, self.end = threading.RLock(), None, None, None

    def take(self, jobs: int, side: int):
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor
        with self.lock:
            if self.end:
                self.end.cancel()
                self.end = None
            if self.pool and self.has and self.has[0] >= jobs and self.has[1] == side:
                return self.pool
            self.close()
            self.pool, self.has = ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("spawn"), initializer=_born, initargs=(side,)), (jobs, side)
            return self.pool

    def rest(self, seconds: float) -> None:
        with self.lock:
            if not seconds:
                return self.close()
            self.end = threading.Timer(seconds, self.close)
            self.end.daemon = True
            self.end.start()

    def close(self) -> None:
        with self.lock:
            if self.end:
                self.end.cancel()
            pool, self.pool, self.has, self.end = self.pool, None, None, None
        if pool:
            pool.shutdown(wait=False, cancel_futures=True)


def _done(futures, todo, give, jobs, wait, first, go):
    """The files as they are done. With `go`, only as many are given to the readers as are read at once, so that a stop waits for nothing else."""
    rest, left, on = list(todo), set(), True
    while rest or left:
        while rest and (not go or len(left) < jobs):
            if go and not (on := on and go()):
                rest = []
                break
            try:
                f = give(rest[0])
            except RuntimeError:                # the readers broke down on a file before: those that are left come another time
                if not go:
                    raise
                rest = []
                break
            futures[f] = rest.pop(0)
            left.add(f)
        if left:
            got, left = wait(left, 1 if go else None, first)
            yield from got
            if go and on and not go():
                on, rest = False, []


READERS = Readers()
KEEP = {"light": 0, "balanced": 120, "full": 600}


def read(todo: list, work, stay: bool, jobs: int | None = None, go=None):
    """Give (task, result or None, name of the fault) as the files are done. A file that breaks its reader does not take the others with it.
    go: asked about every second. When it says no, nothing new begins, and only what is being read now is waited for."""
    from concurrent.futures import FIRST_COMPLETED, wait
    from concurrent.futures.process import BrokenProcessPool
    p = plan()["reading"]
    jobs = min(jobs or p["jobs"], len(todo))
    side = max(1, min(4, p["jobs"] * p["side"] // jobs))
    pool, again = READERS.take(jobs, side), []
    try:
        futures = {}
        for f in _done(futures, todo, lambda t: pool.submit(work, t), jobs, wait, FIRST_COMPLETED, go):
            try:
                yield futures[f], f.result(), ""
            except BrokenProcessPool:
                again.append(futures[f])
            except Exception as e:
                yield futures[f], None, type(e).__name__
        if again:                               # one of them did it: each is read alone, to find out which
            READERS.close()
            for t in again:
                if go and not go():
                    break
                try:
                    yield t, READERS.take(1, side).submit(work, t).result(), ""
                except BrokenProcessPool as e:
                    READERS.close()
                    yield t, None, type(e).__name__
                except Exception as e:
                    yield t, None, type(e).__name__
    finally:
        READERS.rest(KEEP[p["level"]] if stay else 0)
