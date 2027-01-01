"""Heavy work in a process of its own.

Reading a picture needs gigabytes and code that is not Python. A page that breaks it ends the helper, never the library, and what the helper took from the memory comes back when it goes.

    with apart.Helper() as h:
        h.call("studio:_page", out, pid, 3, step=step)      # the function gets `step` as its last word, as everywhere
"""
from __future__ import annotations

import importlib
import os

BROKE = "This page broke the part that reads pictures, so it was left out. The library went on, and the fault was written down."
HERE = os.environ.get("PAPERSHELF_ONE") == "1"      # everything in one process, to look for a fault


class Broke(ValueError):
    """The helper died. The reader is told, and the next page is tried with a new helper."""


def _fn(name: str):
    m, f = name.split(":")
    return getattr(importlib.import_module("papershelf." + m), f)


def _child(line) -> None:
    import faulthandler

    from . import desk, faults, power
    desk.quiet()
    power._born(2)
    f = faults._file()
    if f:
        try:
            faulthandler.enable(open(f.with_name("crash-helper.log"), "w", encoding="utf-8"))
        except OSError:
            pass
    while True:
        try:
            name, args = line.recv()
        except (EOFError, OSError):
            return
        try:
            line.send(("done", _fn(name)(*args, lambda done=0, total=0, say=None: line.send(("step", done, total, say)))))
        except ValueError as e:
            line.send(("bad", str(e)))
        except (BrokenPipeError, EOFError, OSError):
            return
        except BaseException as e:
            faults.caught(name.split(":")[0])
            line.send(("fault", type(e).__name__, str(e)[:300]))


class Helper:
    def __init__(self):
        self.p = self.line = None

    def _open(self):
        import multiprocessing
        if self.p and self.p.is_alive():
            return
        self.close()
        c = multiprocessing.get_context("spawn")
        self.line, far = c.Pipe()
        self.p = c.Process(target=_child, args=(far,), daemon=True)
        self.p.start()
        far.close()

    def call(self, name: str, *args, step=lambda *a: None):
        """The result of the function. `step` is asked even when the helper is silent, so that the reader can stop it at any time."""
        if HERE:
            return _fn(name)(*args, step)
        self._open()
        last = (0, 0, None)
        try:
            self.line.send((name, args))
            while True:
                if self.line.poll(.3):
                    m = self.line.recv()
                    if m[0] == "step":
                        last = m[1:]
                        step(*last)
                    elif m[0] == "done":
                        return m[1]
                    elif m[0] == "bad":
                        raise ValueError(m[1])
                    else:
                        raise RuntimeError(f"{m[1]}: {m[2]}")
                else:
                    step(*last)
        except (EOFError, BrokenPipeError, ConnectionResetError):
            raise self._broke(name) from None
        except ValueError:
            raise
        except BaseException:                    # stopped, or a fault: this helper is not used again
            self.close()
            raise

    def _broke(self, name) -> Broke:
        from . import faults
        self.p.join(5)
        code, text = self.p.exitcode, ""
        f = faults._file()
        try:
            text = f.with_name("crash-helper.log").read_text(encoding="utf-8", errors="replace") if f else ""
        except OSError:
            pass
        faults.keep(name.split(":")[0], None, f"The helper ended with {code}.", kind="Crash", code=faults._native(text))
        self.close()
        return Broke(BROKE)

    def close(self):
        if self.p:
            if self.p.is_alive():
                self.p.terminate()
                self.p.join(5)
                if self.p.is_alive():
                    self.p.kill()
            self.line.close()
        self.p = self.line = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def call(name: str, *args, step=lambda *a: None):
    """One thing, with a helper only for it."""
    with Helper() as h:
        return h.call(name, *args, step=step)


