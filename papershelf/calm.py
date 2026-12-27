"""PDFium, the engine that reads and draws PDFs, falls over when two threads use it at once, and takes the whole program with it. Here every call waits for the one before it.

Only the program with the window needs this: files are read in processes of their own, one thread each, at full speed.
"""
from __future__ import annotations

import functools
import threading

ONE = threading.RLock()
_done = False


def _alone(f):
    @functools.wraps(f, assigned=("__name__", "__doc__"), updated=())
    def call(*a):
        with ONE:
            return f(*a)
    call.alone = f
    return call


def ready() -> int:
    """Puts the lock around every function of the engine. Returns how many there are."""
    global _done
    import pypdfium2.raw as raw
    n = 0
    for name in dir(raw):
        if not name.startswith(("FPDF", "FORM", "FSDK")):       # other names here can be the DLLs of Windows, which must not be touched
            continue
        f = getattr(raw, name)
        if type(f).__name__ == "function" and hasattr(f, "alone"):
            n += 1
        elif type(f).__name__ == "_FuncPtr":
            setattr(raw, name, _alone(f))
            n += 1
    _done = True
    return n
