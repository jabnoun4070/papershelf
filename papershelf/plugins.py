"""New kinds of books, written by anyone. A plugin is one Python file in the "plugins" folder of the library:

    NAME = "Chess game"
    ENDS = (".pgn",)

    def read(path, sheet):
        "Print the book on the sheet, and say what it is."
        sheet.h("Moves")
        sheet.p(path.read_text(encoding="utf-8"))
        return {"title": path.stem, "kind": "Chess", "abstract": "One game."}

With VERSION = "2" beside NAME, its files are read again when that number changes.

Plugins are programs. They are only read from the library's own folder, never from the folder of files."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from .sniff import Kind

_loaded: dict = {}


def load(out: Path) -> dict:
    out = Path(out) / "plugins"
    files = sorted(out.glob("*.py")) if out.is_dir() else []
    key = (str(out), tuple((f.name, f.stat().st_mtime_ns) for f in files))
    if _loaded.get("key") == key:
        return _loaded["of"]
    of, bad = {}, []
    for f in files:
        try:
            spec = importlib.util.spec_from_file_location(f"papershelf_plugin_{f.stem}", f)
            m = importlib.util.module_from_spec(spec)
            exec(compile(f.read_bytes(), str(f), "exec"), m.__dict__)       # always the text that is there: Python's own cache would keep an older one of the same second
            if not callable(m.read) or not all(isinstance(e, str) and e.startswith(".") for e in m.ENDS):
                raise ValueError("it needs NAME, ENDS and read(path, sheet)")
            of[f.stem] = m
        except Exception as e:                  # one bad plugin must not stop the library
            bad.append(f"{f.name}: {type(e).__name__}: {e}")
    _loaded.update(key=key, of=of, bad=bad)
    return of


def claim(out: Path, path: Path) -> Kind | None:
    for n, m in load(out).items():
        if path.name.lower().endswith(tuple(e.lower() for e in m.ENDS)):
            v = str(getattr(m, "VERSION", ""))
            return Kind(f"plugin:{n}" + (f"@{v}" if v else ""), str(getattr(m, "NAME", n)), "")
    return None


def mark(out: Path) -> tuple:
    """Changes when a plugin comes, goes or is renewed."""
    d = Path(out) / "plugins"
    try:
        return tuple(sorted((f.name, f.stat().st_mtime_ns) for f in d.glob("*.py")))
    except OSError:
        return ()


def other(out: Path, path: Path, family: str) -> bool:
    """Whether this file, read before as `family`, is now to be read by a plugin, by a newer one, or no longer by one."""
    k = claim(out, path)
    return (k.family if k else "") != (family if family.startswith("plugin:") else "")


def make(out: Path, kind: Kind, path: Path, target: Path, name: str) -> dict:
    from . import editions, press
    m = load(out)[kind.family.split(":", 1)[1].split("@")[0]]
    s = press.Sheet(editions.clean_name(name), str(getattr(m, "NAME", "")))
    info = m.read(path, s) or {}
    s.save(target)
    return {"title": str(info.get("title") or editions.clean_name(name))[:200], "kind": str(info.get("kind") or getattr(m, "NAME", "Document"))[:40], "abstract": str(info.get("abstract") or "")[:900],
            "facts": [str(x)[:300] for x in info.get("facts") or []][:12]}
