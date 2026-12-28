"""FlowCraft, the drawing program beside this one. The agreement between the two is docs/TOGETHER.md.

Each program leaves a card where the other finds it. FlowCraft may ask one thing: that its folder of drawings stands on the shelves.
The folder and the plugin are taken from its card, never from the question. The drawings stay where they are and are only read.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from . import __version__, vault

NUMBER, END, SHELF = 1, ".flowcraft", "On my shelves"
SITE = "https://github.com/jabnoun4070/flowcraft"
WIN = sys.platform == "win32"


def _base() -> Path:
    b = os.environ.get("PAPERSHELF_MODELS") or (os.path.expandvars(r"%LOCALAPPDATA%\Papershelf") if WIN else str(Path.home() / ".papershelf"))
    return Path(b)


def _theirs() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "FlowCraftApp" / "together.json"


def _read(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(p: Path, d: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_name(f".{p.name}.{os.getpid()}.part")
    t.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(t, p)


def show_card(out: Path) -> None:
    """Our own card, written at every start."""
    from .desk import command
    try:
        _write(_base() / "together.json", {"program": "papershelf", "version": __version__, "together": NUMBER, "start": command(), "library": str(Path(out).resolve())})
    except OSError:
        pass                                    # the other program then does not see us, and that is all


def partner() -> dict | None:
    """FlowCraft's card, when what it names is really there."""
    c = _read(_theirs())
    start, plug, folder = c.get("start"), c.get("plugin"), c.get("projects")
    if c.get("program") != "flowcraft" or not isinstance(start, list) or not start or not all(isinstance(x, str) for x in start) or not isinstance(plug, str) or not isinstance(folder, str):
        return None
    if not all(Path(x).is_file() for x in start if os.path.isabs(x)) or not Path(plug).is_file() or Path(plug).name != "papershelf_plugin.py":
        return None
    return {"version": str(c.get("version") or "")[:20], "start": start, "plugin": Path(plug), "folder": Path(folder)}


def _owned() -> bool:
    """Whether Windows knows which program opens a drawing, also one that left no card."""
    if not WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{END}") as k:
            return bool(winreg.QueryValueEx(k, None)[0])
    except OSError:
        return False


def _seen(out: Path, folder: Path) -> bool:
    """Whether the folder already lies in one that the library reads."""
    from .library import other_folders, read_json
    here = os.path.normcase(os.path.realpath(folder))
    for f in [read_json(Path(out) / "source.json", {}).get("folder"), *other_folders(out)]:
        if f and (here == (top := os.path.normcase(os.path.realpath(f))) or here.startswith(top.rstrip("\\/") + os.sep)):
            return True
    return False


def state(out: Path) -> dict:
    p, plug = partner(), Path(out) / "plugins" / "flowcraft.py"
    if not p:
        return {"here": False, "opens": _owned(), "on": plug.is_file(), "site": SITE}
    return {"here": True, "opens": True, "version": p["version"], "folder": str(p["folder"]), "on": plug.is_file() and _seen(out, p["folder"]), "site": SITE}


def _plugin(out: Path, p: dict) -> bool:
    """Take FlowCraft's plugin, or a newer one. True when it changed."""
    to, new = Path(out) / "plugins" / "flowcraft.py", p["plugin"].read_bytes()
    if to.is_file() and to.read_bytes() == new:
        return False
    to.parent.mkdir(exist_ok=True)
    t = to.with_name(".flowcraft.part")
    t.write_bytes(new)
    os.replace(t, to)
    return True


def join(out: Path, watcher) -> dict:
    """The reader said yes: the drawings stand on the shelves from now on."""
    from .library import other_folders
    p = partner()
    if not p:
        raise ValueError("FlowCraft was not found on this computer. Open it once, then try again.")
    p["folder"].mkdir(parents=True, exist_ok=True)
    _plugin(out, p)
    if not _seen(out, p["folder"]):
        more = [*other_folders(out), str(p["folder"])]
        if watcher:
            watcher.folders(more)
        else:
            f = Path(out) / "folders.json"
            vault.save(f, {**vault.load(f, {}), "more": more})
    if watcher:
        watcher.wake.set()
    return state(out)


def leave(out: Path, watcher) -> dict:
    """The drawings leave the shelves. The files stay where they are."""
    from .library import other_folders
    (Path(out) / "plugins" / "flowcraft.py").unlink(missing_ok=True)
    p = partner()
    here = os.path.normcase(os.path.realpath(p["folder"])) if p else ""
    left = [f for f in other_folders(out) if os.path.normcase(os.path.realpath(f)) != here]
    if watcher and left != other_folders(out):
        watcher.folders(left)
    return state(out)


def renew(out: Path) -> bool:
    """FlowCraft was updated: its newer plugin takes the place of the one the reader agreed to."""
    p = partner()
    try:
        return bool(p and (Path(out) / "plugins" / "flowcraft.py").is_file() and _plugin(out, p))
    except OSError:
        return False


def asks(out: Path, watcher) -> int:
    """Answer the questions that wait. FlowCraft's own button is the yes of the reader."""
    d, n = Path(out) / "together", 0
    try:
        waiting = sorted(d.glob("ask-*.json")) if d.is_dir() else []
    except OSError:
        return 0
    for f in waiting[:20]:
        q, name = _read(f), f.stem[4:]
        try:
            if not re.fullmatch(r"[0-9a-zA-Z-]{1,40}", name) or q.get("from") != "flowcraft" or q.get("do") != "shelf":
                a = {"ok": False, "say": "This question was not understood."}
            else:
                join(out, watcher)
                a = {"ok": True, "say": ""}
        except (ValueError, OSError) as e:
            a = {"ok": False, "say": str(e) if isinstance(e, ValueError) else "The folder could not be read."}
        try:
            f.unlink()
            if re.fullmatch(r"[0-9a-zA-Z-]{1,40}", name):
                _write(d / f"answer-{name}.json", {**a, "version": __version__})
            n += 1
        except OSError:
            continue
    return n


def ties(by_file: dict, where) -> list:
    """The copies in another form (PDF, PowerPoint, picture) that FlowCraft put on the shelves, each tied to its drawing."""
    homes, got = {}, []
    for f in by_file:
        p = Path(f)
        if p.parent.name == SHELF:
            homes.setdefault(p.parent.parent, []).append(p)
    for home, copies in homes.items():
        book, of = _read(where(home) / ".flowcraft-more" / "shelf.json"), {}
        names = {str(n): i for i, x in book.items() if isinstance(x, dict) for n in x.values()}
        for f in by_file:
            if Path(f).suffix.lower() == END and (Path(f).parent == home or home in Path(f).parents):
                try:
                    with open(where(f), encoding="utf-8") as t:
                        if m := re.search(r'"meta":\{"id":"([0-9a-f-]{36})"', t.readline(4000)):
                            of[m[1]] = f
                except (OSError, UnicodeDecodeError):
                    continue
        for c in copies:
            if (d := of.get(names.get(c.name))) is not None:
                key = next(k for k in by_file if Path(k) == c)
                got.append([by_file[key]["id"], by_file[d]["id"], "made"])
    return got


def open_drawing(path: Path) -> None:
    """Open a drawing in FlowCraft."""
    from . import moves
    p = partner()
    if p and path.suffix.lower() == END:
        subprocess.Popen([*p["start"], str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, close_fds=True)
    elif path.suffix.lower() == END and not _owned():
        raise ValueError("FlowCraft is not on this computer.")
    else:
        moves.open_file(path)
