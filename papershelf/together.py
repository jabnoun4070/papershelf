"""FlowCraft, the drawing program beside this one. The agreement between the two is docs/TOGETHER.md.

Each program leaves a card where the other finds it. FlowCraft may ask one thing: that its folder of drawings stands on the shelves. A figure of a book can go there as shapes,
and a drawing can stand in a text or an exercise sheet by its name: its picture is read again each time.
The folder and the plugin are taken from its card, never from the question. The drawings stay where they are and are only read.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

from . import __version__, vault

NUMBER, END, SHELF = 2, ".flowcraft", "On my shelves"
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
    from . import logos
    from .desk import command
    try:
        _write(_base() / "together.json", {"program": "papershelf", "version": __version__, "together": NUMBER, "start": command(), "library": str(Path(out).resolve()), "logos": str(logos.folder_of(logos.load(out)))})
    except OSError:
        pass                                    # the other program then does not see us, and that is all


def partner() -> dict | None:
    """FlowCraft's card, when what it names is really there."""
    c = _read(_theirs())
    start, plug, folder = c.get("start"), c.get("plugin"), c.get("projects")
    if c.get("program") != "flowcraft" or not isinstance(start, list) or not start or not all(isinstance(x, str) for x in start) or not isinstance(plug, str) or not isinstance(folder, str):
        return None
    if not all(Path(x).is_file() for x in start if os.path.isabs(x) or x[:1] in ("/", "\\")) or not Path(plug).is_file() or Path(plug).name != "papershelf_plugin.py":
        return None
    return {"version": str(c.get("version") or "")[:20], "start": start, "plugin": Path(plug), "maker": m if isinstance(m := c.get("maker"), str) and Path(m).name == "flowcraft-exam.js" and Path(m).is_file() else "", "folder": Path(folder), "does": [x for x in c["does"] if isinstance(x, str)] if isinstance(c.get("does"), list) else []}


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
        return {"here": False, "opens": _owned(), "on": plug.is_file(), "maker": "on" if maker(out).is_file() else "", "site": SITE}
    return {"does": p["does"], "maker": "on" if maker(out).is_file() else "ask" if p["maker"] else "", "here": True, "opens": True, "version": p["version"], "folder": str(p["folder"]), "on": plug.is_file() and _seen(out, p["folder"]), "site": SITE}


def maker(out: Path) -> Path:
    """FlowCraft's drawing of circuits, automata, graphs and trees, taken from its card after the reader said yes. It runs in the page of this program."""
    return Path(out) / "together" / "maker.js"


def lend(out: Path) -> bool:
    """Take FlowCraft's maker of figures, or a newer one. True when it changed."""
    p = partner()
    if not p:
        raise ValueError("FlowCraft was not found on this computer. Open it once, then try again.")
    if not p["maker"]:
        raise ValueError("This needs FlowCraft 2.5 or newer. Update it, open it once, then try again.")
    new = Path(p["maker"]).read_bytes()
    if maker(out).is_file() and maker(out).read_bytes() == new:
        return False
    maker(out).parent.mkdir(parents=True, exist_ok=True)
    t = maker(out).with_name(".maker.part")
    t.write_bytes(new)
    os.replace(t, maker(out))
    return True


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
    if p["maker"]:
        lend(out)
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
        if p and p["maker"] and (maker(out).is_file() or (Path(out) / "plugins" / "flowcraft.py").is_file()):
            lend(out)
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


# ---------- a figure of a book goes to FlowCraft ----------
CODE = {".py", ".ipynb", ".java", ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".cs", ".js", ".mjs", ".jsx", ".ts", ".tsx", ".sql", ".json"}


def _start(p: dict | None, what: str, file: Path, *more) -> None:
    if not p:
        raise ValueError("FlowCraft was not found on this computer. Open it once, then try again.")
    if what not in p["does"]:
        raise ValueError(f"This needs FlowCraft {'2.5' if what == 'exam' else '2.4' if what == 'page' else '2.3'} or newer. Update it, open it once, then try again.")
    subprocess.Popen([*p["start"], str(Path(file).resolve()), *more], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, close_fds=True)


def send(out: Path, pid: str, page: int, box, name="", turn=0) -> None:
    """A piece of a page becomes a drawing: FlowCraft takes the shapes and the words out of the file itself. The file is only read."""
    from . import fixes
    from .library import paper_file
    meta, box = fixes._place(out, pid, box, page)
    src = paper_file(out, pid)
    title = str(meta.get("title") or "")[:200]
    more = ["--title", " ".join(str(name or title).split())[:110], "--source", json.dumps({"file": pid, "title": title, "page": int(page)}, ensure_ascii=False)]
    if not src:
        raise ValueError("This file was not found.")
    if turn:                                    # a piece that was turned upright goes as a picture
        cut = fixes.cut(out, pid, fixes.cut_name(page, box, turn))
        return _start(partner(), "figure", cut, *more)
    return _start(partner(), "figure", src, "--page", str(int(page)), "--box", ",".join(f"{v:.1f}" for v in box), *more)


def send_page(out: Path, pid: str, page: int, title="", keep=None) -> None:
    """A page that was built again: FlowCraft makes a drawing of all its parts. The page goes there as a file of its own."""
    from . import studio
    model = studio.load(out, pid, page)["model"]
    if not model:
        raise ValueError("This page was not rebuilt yet.")
    f = Path(out) / "together" / f"page-{pid}-{int(page)}.json"
    _write(f, {"papershelf": "page", "together": NUMBER, "page": {k: model[k] for k in ("w", "h", "items", "paper") if k in model}, "show": {k: bool((keep or {}).get(k, k != "hand")) for k in ("mark", "line", "hand")}})
    title = " ".join(str(title or "").split())
    _start(partner(), "page", f, "--title", title[:110], "--source", json.dumps({"file": pid, "title": title[:200], "page": int(page)}, ensure_ascii=False))


# ---------- figures for exams: their text stays here, FlowCraft's maker draws it ----------
def exam_file(out: Path, i: str) -> Path:
    return Path(out) / "exam" / f"{i}.json"


def exam_keep(out: Path, d: dict) -> str:
    """A figure for a text of the writing desk: its text and its picture under one name."""
    i, png = str(d.get("id") or ""), str(d.get("png") or "")
    i = i if re.fullmatch(r"[0-9a-f]{12}", i) else os.urandom(6).hex()
    text = str(d.get("text") or "")
    if not 0 < len(text) <= 40_000 or not png.startswith("data:image/png;base64,") or len(png) > 8_000_000:
        raise ValueError("This figure could not be kept.")
    with Image.open(io.BytesIO(base64.b64decode(png[22:]))) as im:
        im.verify()
    exam_file(out, i).parent.mkdir(exist_ok=True)
    vault.save(exam_file(out, i), {"text": text, "lang": str(d.get("lang") or "")[:5], "answers": bool(d.get("answers")), "more": bool(d.get("more")), "title": str(d.get("title") or "")[:200], "w": float(d.get("w") or 0), "png": png[22:]})
    return "exam:" + i


def send_exam(out: Path, d: dict) -> None:
    """The text of a figure goes to FlowCraft, where every part can be moved."""
    text = str(d.get("text") or "")
    if not 0 < len(text) <= 40_000:
        raise ValueError("This figure is empty.")
    f = Path(out) / "together" / f"exam-{hashlib.md5(text.encode()).hexdigest()[:12]}.json"
    _write(f, {"papershelf": "exam", "together": NUMBER, "text": text, "answers": bool(d.get("answers")), "more": bool(d.get("more")), "lang": str(d.get("lang") or "")[:5]})
    _start(partner(), "exam", f, "--title", " ".join(str(d.get("title") or "Exam figure").split())[:110])


def send_code(path: Path) -> None:
    if path.suffix.lower() not in CODE:
        raise ValueError("FlowCraft cannot draw this kind of file.")
    _start(partner(), "code", path, "--title", path.stem[:110])


# ---------- a drawing, or a figure of a book, inside a text or an exercise sheet ----------
REF = re.compile(r"(flowcraft):([0-9a-f]{8}-[0-9a-f-]{27})|(book):([0-9a-f]{12})/(\d{1,5})/(\d+(?:\.\d)?),(\d+(?:\.\d)?),(\d+(?:\.\d)?),(\d+(?:\.\d)?)|(page):([0-9a-f]{12})/(\d{1,4})/(\d{1,6})|(exam):([0-9a-f]{12})|(logo):([0-9a-f]{12})")


def _heads(folder: Path):
    """Every project of FlowCraft's folder: its path and its head. Only the first line of each file is read."""
    for d, dirs, names in os.walk(folder):
        dirs[:] = [x for x in dirs if not x.startswith(".") and x != SHELF]
        for n in names:
            if n.lower().endswith(END) and not n.startswith("."):
                try:
                    with open(Path(d) / n, encoding="utf-8") as f:
                        a = f.readline(20000).rstrip()
                        m = json.loads(a.rstrip(",") + "}").get("meta")
                        if isinstance(m, dict) and re.fullmatch(r"[0-9a-f-]{36}", str(m.get("id"))) and not m.get("deleted_at"):
                            yield Path(d) / n, m, not f.read(13).startswith('"preview":""')
                except (OSError, ValueError, AttributeError):
                    continue


def drawings(q="", most=60) -> dict:
    """The drawings to choose from, the newest first."""
    p = partner()
    if not p:
        return {"here": False, "rows": [], "all": 0}
    ask = q.casefold().split()
    rows = [{"ref": "flowcraft:" + m["id"], "title": str(m.get("title") or "")[:200], "tool": str(m.get("tool") or ""), "at": str(m.get("updated_at") or "")[:19], "seen": seen, "from": {k: v for k, v in m["source"].items() if k in ("title", "page")} if isinstance(m.get("source"), dict) else None} for _, m, seen in _heads(p["folder"])]
    some = [r for r in rows if all(w in r["title"].casefold() for w in ask)]
    return {"here": True, "rows": sorted(some, key=lambda r: r["at"], reverse=True)[:most], "all": len(rows)}


def _drawing(i: str) -> tuple[bytes | None, dict]:
    """The picture of a project as it is now: the sharp one when it shows the last change, else the one every project carries."""
    p = partner()
    for f, m, _ in _heads(p["folder"]) if p else ():
        if m["id"] == i:
            sharp = p["folder"] / ".flowcraft-more" / "figures" / f"{i}.png"
            try:
                b = sharp.read_bytes()
                with Image.open(io.BytesIO(b)) as im:
                    im.load()
                    if im.info.get("flowcraft") == str(m.get("updated_at")):
                        return b, m
            except (OSError, SyntaxError, ValueError):
                pass
            try:
                with open(f, encoding="utf-8") as t:
                    t.readline()
                    b = base64.b64decode(json.loads("{" + t.readline().rstrip().rstrip(",") + "}").get("preview") or "")
                return b if b[:4] == b"\x89PNG" else None, m
            except (OSError, ValueError):
                return None, m
    return None, {}


def _uses(out: Path, i: str) -> None:
    """FlowCraft reads this list: these projects get a sharp picture after each change."""
    f = Path(out) / "together" / "uses.json"
    ids = _read(f).get("projects")
    ids = [x for x in ids if isinstance(x, str)] if isinstance(ids, list) else []
    if i not in ids:
        _write(f, {"together": NUMBER, "projects": [*ids, i][-800:]})


def picture(out: Path, ref: str, keep=True) -> dict:
    """What a reference shows now: {png, w, h (points), at, title}. A drawing that is gone keeps the last picture that was used."""
    m = REF.fullmatch(ref or "")
    if not m:
        raise ValueError("This figure was not understood.")
    lost, title, frm = False, "", None
    if m[1]:
        kept = Path(out) / "together" / "figures" / f"{m[2]}.png"
        b, head = _drawing(m[2])
        title, frm = str(head.get("title") or ""), head.get("source") if isinstance(head.get("source"), dict) else None
        if b and keep:
            _uses(out, m[2])
            if not kept.is_file() or kept.read_bytes() != b:
                kept.parent.mkdir(parents=True, exist_ok=True)
                t = kept.with_suffix(".part")
                t.write_bytes(b)
                os.replace(t, kept)
        elif not b and kept.is_file():
            b, lost = kept.read_bytes(), not head
        if not b:
            raise ValueError("This drawing has no picture yet. Open it once in FlowCraft and save it." if head else "This drawing was not found. It may have been deleted in FlowCraft.")
        with Image.open(io.BytesIO(b)) as im:
            (w, h), dpi = im.size, (im.info.get("dpi") or (192,))[0] or 192
        w, h = w * 72 / dpi, h * 72 / dpi
    elif m[16]:                                 # a logo of the reader's folder
        from . import logos
        f = logos.file(out, m[17])
        if not f:
            raise ValueError("This logo was not found.")
        title = logos.load(out)["items"][m[17]]["name"]
        from . import cutout
        with Image.open(f) as im:               # a text is white paper: what is transparent becomes white, not black
            (w, h), o = im.size, io.BytesIO()
            cutout.white(im).save(o, "PNG")
        b = o.getvalue()
        s = min(130 / w, 62 / h)                # a logo is small in a text
        w, h = w * s, h * s
    elif m[14]:                                 # a figure for an exam, made from its text
        d = vault.load(exam_file(out, m[15]), {})
        if not d.get("png"):
            raise ValueError("This figure was not found.")
        b, title = base64.b64decode(d["png"]), str(d.get("title") or "")
        with Image.open(io.BytesIO(b)) as im:
            w, h = im.size
        s = (d.get("w") or w / 3) * .75 / w
        w, h = w * s, h * s
    elif m[10]:                                 # a figure of a page that was built again from a photo
        from . import studio
        f = studio.figure_file(out, m[11], int(m[12]), int(m[13]))
        if not f.is_file():
            raise ValueError("This figure was not found.")
        b = f.read_bytes()
        with Image.open(io.BytesIO(b)) as im:
            (w, h), dpi = im.size, (im.info.get("dpi") or (300,))[0] or 300
        w, h = w * 72 / dpi, h * 72 / dpi
    else:
        from . import fixes
        from .library import paper_file
        page, box = int(m[5]), [float(m[k]) for k in (6, 7, 8, 9)]
        meta, box = fixes._place(out, m[4], box, page)
        src = paper_file(out, m[4])
        if not src or meta.get("private"):
            raise ValueError("The book of this figure was not found.")
        w, h, title = box[2] - box[0], box[3] - box[1], str(meta.get("title") or "")
        with pdfium.PdfDocument(str(src)) as pdf:
            g = pdf[page - 1]
            W, H = g.get_size()
            im = g.render(scale=min(3600 / max(w, h), 300 / 72), crop=(box[0], max(0, H - box[3]), max(0, W - box[2]), box[1])).to_pil().convert("RGB")
        o = io.BytesIO()
        im.save(o, "PNG")
        b = o.getvalue()
    return {"png": b, "w": round(w, 1), "h": round(h, 1), "at": hashlib.md5(b).hexdigest()[:12], "title": title, "from": frm, "lost": lost}


def as_figure(out: Path, ref: str) -> dict:
    """The same for an exercise sheet, which keeps its pictures inside."""
    r = picture(out, ref)
    with Image.open(io.BytesIO(r["png"])) as im:
        W, H = im.size
    return {"src": "data:image/png;base64," + base64.b64encode(r["png"]).decode(), "w": W, "h": H, "pt": r["w"], "ref": ref, "at_": r["at"], "title": r["title"], "from": r["from"], "lost": r["lost"]}


def edit(ref: str) -> None:
    """Open the project of a figure."""
    m = REF.fullmatch(ref or "")
    p = partner()
    for f, h, _ in _heads(p["folder"]) if p and m and m[1] else ():
        if h["id"] == m[2]:
            return open_drawing(f)
    raise ValueError("This drawing was not found. It may have been deleted in FlowCraft." if p else "FlowCraft was not found on this computer. Open it once, then try again.")


def new() -> None:
    p = partner()
    if not p:
        raise ValueError("FlowCraft was not found on this computer. Open it once, then try again.")
    subprocess.Popen(p["start"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, close_fds=True)
