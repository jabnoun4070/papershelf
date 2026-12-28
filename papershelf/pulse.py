"""A file that is read has to show signs of life. When none comes for a long time, the reading process ends itself, and the file is listed with the reason.

faulthandler does it from outside Python, so it also works when a pattern or a library hangs with everything locked.
"""
from __future__ import annotations

import faulthandler
import multiprocessing
from pathlib import Path

PAGE, FILE = 300, 420                           # seconds for one page, and for turning a file into pages
_on = None


def start(note: Path, seconds=FILE) -> None:
    """note: where the end is written, to be found by the next try."""
    global _on
    stop()
    if multiprocessing.parent_process() is None:        # never the program itself
        return
    _on = open(note, "w", encoding="utf-8")
    faulthandler.dump_traceback_later(seconds, exit=True, file=_on)


def beat(seconds=PAGE) -> None:
    if _on:
        faulthandler.dump_traceback_later(seconds, exit=True, file=_on)


def stop() -> None:
    global _on
    if _on:
        faulthandler.cancel_dump_traceback_later()
        _on.close()
        Path(_on.name).unlink(missing_ok=True)
        _on = None


def ended(note: Path) -> bool:
    """Whether the last try was ended here. Said once."""
    try:
        late = "Timeout" in note.read_text(encoding="utf-8", errors="replace")[:200]
        note.unlink(missing_ok=True)
        return late
    except OSError:
        return False
