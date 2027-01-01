"""What to send when something goes wrong: how the app is, and never what the reader has.

Nothing is taken out of a text afterwards: the report is put together from numbers and from words of the program itself, so a file name, a folder, a title or a search cannot slip in.
"""
from __future__ import annotations

import os
import platform
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import ENGINE, __version__

LOG = "papershelf.log"
KINDS = {"Research paper", "Book", "Course", "Slides", "Exercises and exams", "Administrative", "Document", "Data", "Code", "Picture", "Web page", "Archive", "Email", "Magic book"}
FRAME = re.compile(r'^\s*File "(.+)", line (\d+), in (.+?)\s*$')
OWN = re.compile(r"(?:^|/)((?:papershelf|site-packages/\w+|app/\w+|Lib|lib/python3\.\d+|concurrent/futures|http)/[\w-]+\.py)$")
FAULT = re.compile(r"^([A-Za-z_][\w.]{0,60}(?:Error|Exception|Exit|Interrupt|Warning|Timeout|Missing|Refused|Busy))(?=:|\s*$)")
CODE = re.compile(r"\[(WinError|Errno) (\d{1,6})\]")
PLAIN = re.compile(r"Cannot (?:read|set) properties of (?:undefined|null) \((?:reading|setting) '[\w$]{1,40}'\)|[\w$.]{1,50} is not (?:a function|defined|iterable|a constructor)|Script error\.?|Failed to fetch|Maximum call stack size exceeded|Out of memory")
WEB = re.compile(r"^(?:[\w-]{1,30}\.(?:js|mjs|html)):\d{1,7}:\d{1,7}$")
LETTERS = re.compile(r"[^\w (),./+:;-]")


def faults(out: Path, most=12) -> list[str]:
    """The last errors of the program: the kind and the lines of code, without the message."""
    from . import faults as memory
    rows = [f"{time.strftime('%Y-%m-%d', time.localtime(r.get('at') or 0))} {r.get('v')} {r['kind']} at {' < '.join(str(c) for c in (r.get('code') or [])[:4]) or r.get('where')}" for r in memory.rows(out) if r.get("kind") not in ("Start", "End", None)]
    if rows:
        return [f"{n} times: {r}" if n > 1 else r for r, n in list(Counter(rows).items())[-most:]]
    for name in (LOG + ".1", LOG):
        try:
            text = (Path(out) / name).read_text(encoding="utf-8", errors="replace")[-400_000:]
        except OSError:
            continue
        frames: list[str] = []
        for line in text.splitlines():
            if line.startswith("Traceback"):
                frames = []
            elif m := FRAME.match(line):
                at = OWN.search(m[1].replace("\\", "/"))      # a file of the reader, such as a plugin, has no name here
                frames.append(f"{at[1].removeprefix('app/').removeprefix('site-packages/')}:{m[2]} {m[3]}" if at and re.fullmatch(r"[\w<>.]+", m[3]) else "another file")
            elif frames and (m := FAULT.match(line)):
                c = CODE.search(line)
                rows.append(m[1] + (f" [{c[1]} {c[2]}]" if c else "") + " at " + " < ".join(reversed(frames[-4:])))
                frames = []
    return [f"{n} times: {r}" if n > 1 else r for r, n in list(Counter(rows).items())[-most:]]


def _memory() -> str:
    try:
        from .spirit import memory
        return f"{memory():.0f} GB"
    except Exception:
        return "unknown"


def _effort() -> list[str]:
    from . import power
    try:
        a = power.about()
    except Exception:
        return []
    b, s = a["computer"]["battery"], a["computer"]["speed"]
    return [f"{'Speed:':<22}{f'{s:.0f} pages a second' if s else 'not measured'}, {a['computer']['free']:.0f} GB free, {'no battery' if not b['has'] else 'plugged in' if b['plugged'] else 'on battery'}",
            f"{'Levels:':<22}" + ", ".join(f"{k} {v['level']}{'' if v['choice'] == 'auto' else ' (chosen)'}" for k, v in a["parts"].items()) + f", {a['parts']['reading']['jobs']} at once"]


def _size(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return 0


def build(out: Path, page: dict | None = None, state: dict | None = None, kind="") -> str:
    from . import eyes, ocr
    from .desk import browser
    from .store import Store
    out, page, state = Path(out), page if isinstance(page, dict) else {}, state or {}
    row = lambda k, v: f"{k + ':':<22}{v}"
    o = ["Papershelf report", "It holds no file name, folder, title, note or search.", ""]
    o += [row("Version", f"{__version__}, parts {ENGINE}{', ' + kind if kind else ''}"), row("Made on", f"{datetime.now():%Y-%m-%d %H:%M}"),
          row("System", f"{platform.system()} {platform.release()} {platform.version() if sys.platform == 'win32' else ''} {platform.machine()}".strip()), row("Python", platform.python_version()),
          row("Processor", f"{os.cpu_count()} threads"), row("Memory", _memory()), *_effort()]
    b = Path(browser() or "none").stem
    o.append(row("Browser for windows", b if b in ("msedge", "chrome", "brave", "google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser") else "none" if b == "none" else "other"))
    try:
        langs = sorted(x for x in ocr.languages() if re.fullmatch(r"[a-z_]{3,12}", x))
    except Exception:
        langs = []
    try:
        ready = bool(eyes.state().get("ready"))
    except Exception:
        ready = False
    o += [row("Reads scans", ", ".join(langs) or "no"), row("Eyes", "yes" if ready else "no")]
    try:
        with Store(out) as db:
            files, docs = db.files(), db.docs()
        kinds = Counter(str((m or {}).get("kind") or "Document") for _, m, _ in docs.values())
        known = [k for k in kinds if k in KINDS]
        o += [row("Files and books", f"{len(files)} files, {len(docs)} books"), row("Kinds", ", ".join(f"{k} {kinds[k]}" for k in sorted(known, key=lambda k: -kinds[k])[:20]) or "none")]
        big = max((v["size"] for v in files.values()), default=0)
        o.append(row("Sizes", f"library file {_size(out / 'library.db') / 1e6:.0f} MB, list {_size(out / 'data' / 'library.js') / 1e6:.1f} MB, largest file {big / 1e6:.0f} MB"))
    except Exception as e:
        o.append(row("Library", f"could not be opened ({type(e).__name__})"))
    if state.get("took"):
        o.append(row("Last reading", f"{state['took']:.1f} s for {int(state.get('read') or 0)} new files"))
    if state.get("up"):
        o.append(row("Open since", f"{(time.time() - state['up']) / 3600:.1f} h"))
    clean = lambda v, n=120: LETTERS.sub(" ", str(v))[:n].strip()
    for k, name in (("gpu", "Graphics"), ("screen", "Screen"), ("agent", "Window"), ("drawn", "Shelves drawn")):
        if page.get(k):
            o.append(row(name, clean(page[k], 170)))
    o += ["", "Errors of the program"]
    o += [f"  {r}" for r in faults(out)] or ["  none"]
    seen = []
    for e in (page.get("errors") if isinstance(page.get("errors"), list) else [])[:12]:
        if isinstance(e, dict):
            say = PLAIN.search(str(e.get("say") or ""))
            at = str(e.get("at") or "").rsplit("/", 1)[-1].split("?")[0]
            at = str(e.get("at") or "").rsplit("/", 1)[-1] if WEB.match(str(e.get("at") or "").rsplit("/", 1)[-1]) else (at if re.fullmatch(r"[\w-]{1,30}\.js", at) else "")
            kind_ = str(e.get("kind") or "Error")
            seen.append(f"  {kind_ if re.fullmatch('[A-Za-z]{1,40}', kind_) else 'Error'}{': ' + say[0] if say else ''}{' at ' + at if at else ''}")
    o += ["", "Errors of the pages", *(dict.fromkeys(seen) or ["  none"])]
    return "\n".join(o) + "\n"
