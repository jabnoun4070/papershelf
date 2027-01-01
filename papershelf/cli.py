"""Command line: app, quit, start, build, serve, latex, readable, export."""
from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

from . import __version__


def main(argv=None):
    ap = argparse.ArgumentParser(prog="papershelf", description="A library with real shelves, built from any folder of files.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("start", help="choose a folder once, then open the library (the easiest way)")
    g.add_argument("folder", type=Path, nargs="?")
    g.add_argument("-o", "--out", type=Path, default=Path.home() / "Papershelf")
    g.add_argument("--port", type=int, default=8765)
    g.add_argument("--no-browser", action="store_true")

    d = sub.add_parser("app", help="the library as a program of its own: a window, an icon beside the clock and one key from anywhere")
    d.add_argument("folder", type=Path, nargs="?")
    d.add_argument("-o", "--out", type=Path, default=Path.home() / "Papershelf")
    d.add_argument("--port", type=int, default=8765)
    d.add_argument("--hidden", action="store_true", help="start without showing the window")
    d.add_argument("--search", action="store_true", help="show the small search window")
    q = sub.add_parser("do", help="open the quick tasks with these files: convert, extract, analyse")
    q.add_argument("files", type=Path, nargs="*")
    q.add_argument("--out", type=Path, default=Path.home() / "Papershelf")
    q.add_argument("--port", type=int, default=8765)
    q.set_defaults(folder=None, hidden=False, search=False)
    c = sub.add_parser("convert", help="write a file in another format, without a library")
    c.add_argument("file", type=Path)
    c.add_argument("--to", default="docx", help="pdf, docx, pptx, tex, md, html, epub, txt, xlsx, csv, json or bib; several with commas")
    c.add_argument("--out", type=Path, default=None, help="folder for the new files (default: beside the file)")
    k = sub.add_parser("quit", help="close the library that is open, also one of an earlier version")
    k.add_argument("--port", type=int, default=8765)
    sub.add_parser("shortcut", help="Windows: put Papershelf on the desktop and in the Start menu")

    b = sub.add_parser("build", help="read a folder and create or update the library")
    b.add_argument("folder", type=Path)
    b.add_argument("-o", "--out", type=Path, default=Path("library"))
    b.add_argument("--lang", default="eng+fra", help="languages of scanned pages (default: eng+fra)")
    b.add_argument("--no-ocr", action="store_true", help="do not read scanned pages")
    b.add_argument("--online", action="store_true", help="complete titles and authors from arXiv and Crossref")
    b.add_argument("--name", default="", help="name shown at the top of the library")
    b.add_argument("--jobs", type=int, help="files read at the same time")

    s = sub.add_parser("serve", help="open the library in the browser")
    s.add_argument("out", type=Path, nargs="?", default=Path("library"))
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true")
    s.add_argument("--no-key", action="store_true", help="let every program of this computer in (only for a computer nobody else uses, such as a notebook in the cloud)")
    s.add_argument("--no-watch", action="store_true", help="do not look for new files while the library is open")

    r = sub.add_parser("readable", help="turn a scan or photos into a searchable PDF with the same look")
    r.add_argument("files", type=Path, nargs="+", help="one PDF, or one or more photos")
    r.add_argument("-o", "--out", type=Path)
    r.add_argument("--lang", default="eng+fra")
    r.add_argument("--all-pages", action="store_true", help="read every page, even those that already have text")

    x = sub.add_parser("latex", help="turn one PDF into an organised LaTeX folder (zip)")
    x.add_argument("file", type=Path)
    x.add_argument("-o", "--out", type=Path)

    e = sub.add_parser("export", help="write a copy for a static host such as GitHub Pages")
    e.add_argument("out", type=Path, nargs="?", default=Path("library"))
    e.add_argument("target", type=Path, nargs="?", default=Path("docs"))

    e.add_argument("--note", default="", help="text shown at the bottom of every page")

    m = sub.add_parser("mcp", help="let an assistant such as Claude read the library (it only reads)")
    m.add_argument("out", type=Path, nargs="?", default=Path.home() / "Papershelf")
    n = sub.add_parser("sendto", help="Windows: add the library to the right-click menu, under Send to")
    n.add_argument("out", type=Path, nargs="?", default=Path.home() / "Papershelf")
    n.add_argument("--remove", action="store_true")

    for stream in (sys.stdout, sys.stderr):     # some Windows consoles cannot show every file name
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    a = ap.parse_args(argv)
    if a.cmd in ("app", "do"):
        return _app(a)
    if a.cmd == "convert":
        return _convert(a)
    if a.cmd == "quit":
        return _quit(a.port)
    if a.cmd == "shortcut":
        from .desk import shortcut
        return None if shortcut() else sys.exit("The shortcut could not be made.")
    if a.cmd == "start":
        return _start(a)
    if a.cmd == "build":
        from .library import build
        build(a.folder, a.out, a.lang, not a.no_ocr, a.online, a.jobs, a.name)
        print(f"Open it with: papershelf serve {a.out}")
    elif a.cmd == "serve":
        _serve(a.out, a.port, not a.no_browser, not a.no_watch, not a.no_key)
    elif a.cmd == "mcp":
        from .mcp import serve
        for s in (sys.stdin, sys.stdout):
            s.reconfigure(encoding="utf-8")
        serve(a.out)
    elif a.cmd == "sendto":
        _sendto(a)
    elif a.cmd == "latex":
        _latex(a)
    elif a.cmd == "readable":
        _readable(a)
    elif a.cmd == "export":
        from .library import export
        export(a.out, a.target, note=a.note)


def _door(out, port, watch=True, locked=True):
    from . import door, faults, power, vault, works
    from .gate import key
    from .server import make_server
    from .watch import Watcher
    cut = faults.start(out)
    for p in ([port] if port == 0 else range(port, port + 20)):
        if not p or door.free(p, tell=_hung):
            srv = make_server(out, p, watcher=Watcher(out).start() if watch else None, key=key(out) if locked else None)
            if watch:
                from .together import show_card
                show_card(out)
                srv.phones.start()
                srv.bell.start()
                srv.post.start()
                _after(30, srv.looker.start)
                srv.saver.start()
                _after(12, srv.tray.go_on)
                _after(20, srv.getter.go)       # what the reader asked for and did not get yet
            vault.keep(srv.updates.out)
            srv.updates.now_and_then()
            faults.note(out, srv.server_address[1])
            if cut:                             # the last one ended without closing: the reader hears what was at work
                srv.left += [{"what": w, "about": a} for w, _, a in (str(x).partition(": ") for x in cut["doing"]) if w not in works.SELF]
            _after(5, power.measure)
            return srv
    sys.exit(f"The ports {port} to {port + 19} are in use. Choose another one with --port.")


def _app(a):
    """No console: what goes wrong is written in papershelf.log of the library and said in a window."""
    import threading

    from . import desk, faults
    from .gate import address, key
    from .library import read_json, start_library
    out = a.out.expanduser()
    out.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None or sys.stderr is None:
        sys.stdout = sys.stderr = _log(out)
    faults.place(out)
    try:
        known = read_json(out / "source.json", {}).get("folder")
        files = [str(p.expanduser().resolve()) for p in getattr(a, "files", [])]
        if (url := _running(out, a.port)) and a.cmd == "do":
            return desk.window(address(url, key(out), "quick.html") + "#do=" + ",".join(_point(url, out, files) if files else []), desk.SMALL)
        if url:
            return a.hidden or desk.window(address(url, key(out), "quick.html" if a.search else ""), desk.SMALL if a.search else None)
        from .backup import land
        if land(out):                           # a library that was brought back takes its place before anything is opened
            known = read_json(out / "source.json", {}).get("folder")
        folder = a.folder or (Path(known) if known else _choose())
        if not folder:
            return desk.tell("No folder was chosen. Start Papershelf again when you know which folder holds your files.")
        folder = Path(folder).expanduser().resolve()
        if not folder.is_dir() and not (known == str(folder) and (out / "data" / "library.js").exists()):      # a library that is there opens, and helps to find its folder
            folder = Path(_choose() or folder)
            if not folder.is_dir():
                return desk.tell(f"The folder {folder} was not found. If it is on a USB disk, connect the disk and start Papershelf again.")
        if not (out / "data" / "library.js").exists() or known != str(folder):
            start_library(folder, out)
        srv = _door(out, a.port)
        d = srv.desk = desk.Desk(f"http://127.0.0.1:{srv.server_address[1]}/", srv.gate.key)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print(f"Library open at {d.url}", flush=True)
        if a.cmd == "do":
            d.tasks([f["file"] for f in srv.tray.point(files)])
        elif not a.hidden:
            d.search() if a.search else d.open()
        d.run()
        from . import works
        from .power import READERS
        from .server import WORK
        srv.closing = True                      # a second start waits for this one, and does not open its window
        works.pause(srv, WORK, getattr(srv, "watcher", None))
        srv.shutdown()
        srv.server_close()
        READERS.close()
        srv.tray.end_now()
        faults.close(out)
        _leave()
    except (Exception, SystemExit) as e:
        faults.caught("start")
        desk.tell(f"Papershelf could not start: {e}\n\nDetails are in {out / 'papershelf.log'}")


def _break(how, step=None):
    """For the tests: what a broken page can do to a helper."""
    import ctypes
    import time
    if how == "crash":
        ctypes.string_at(0)
    if how != "fine":
        time.sleep(60) if how == "sleep" else 1 / 0
    return how


def _hung(say):
    from . import faults
    print(say, flush=True)
    faults.keep("program", None, say, kind="Hung")


def _leave():
    """The program ends now. Python would wait for every question that still waits in a row, for minutes, while the files of the program are held."""
    import atexit
    import os
    import threading
    t = threading.Thread(target=atexit._run_exitfuncs, daemon=True)      # the programs that were started beside are closed
    t.start()
    t.join(10)
    for f in (sys.stdout, sys.stderr):
        try:
            f.flush()
        except (AttributeError, OSError, ValueError):
            pass
    os._exit(0)


def _point(url, out, files) -> list[str]:
    """Tell the open library which files are meant. Only their places are sent."""
    import json
    import urllib.request
    ask = urllib.request.Request(url + "api/quick", json.dumps({"do": "point", "paths": files}).encode(), {"Content-Type": "application/json", **_known(out)})
    with urllib.request.urlopen(ask, timeout=60) as r:
        return [f["file"] for f in json.load(r)["files"]]


def _convert(a):
    from . import parts, receipt, write
    from .spells import safe
    try:
        d = parts.read(a.file)
    except (ValueError, OSError) as e:
        sys.exit(f"{a.file.name}: {e}")
    folder = a.out or a.file.resolve().parent
    folder.mkdir(parents=True, exist_ok=True)
    for to in a.to.split(","):
        if to not in write.FORMATS:
            sys.exit(f"Unknown format: {to}. Known: {', '.join(write.FORMATS)}.")
        end = write.ending(d, to)
        p = folder / f"{safe(a.file.stem)}{f' ({write.FORMATS[to][1]})' if end == '.zip' else ''}{end}"
        if p.exists():
            sys.exit(f"{p} exists already. Nothing is replaced.")
        try:
            notes = write.FORMATS[to][2](d, p, source=a.file)
        except ValueError as e:
            print(f"{to}: {e}")
            continue
        r = receipt.check(d, p, to)
        kept = f"{100 * r['words'][0] / max(1, r['words'][1]):.1f}% of the words" if r.get("words") else ""
        print(f"{p}\n  kept: " + ", ".join(x for x in [kept, *(f"{r[k][0]} of {r[k][1]} {k}" for k in ("tables", "figures", "equations", "references", "links") if r.get(k))] if x))
        for n in [*notes, *r["notes"]]:
            print(f"  {n}")


def _after(seconds, fn):
    import threading
    t = threading.Timer(seconds, fn)
    t.daemon = True
    t.start()


def _log(out):
    """Every start has its own log, and the one before it is kept: that is where a fault is found."""
    import os
    f = out / "papershelf.log"
    try:
        if f.exists() and f.stat().st_size:
            os.replace(f, out / "papershelf.log.1")
        return open(f, "w", encoding="utf-8", buffering=1)
    except OSError:                             # another program of the reader holds it
        return open(os.devnull, "w", encoding="utf-8")


def _serve(out, port, browser, watch, locked=True):
    from . import faults
    from .backup import land
    from .gate import address
    if not _running(Path(out), port):
        land(out)
    srv = _door(out, port, watch, locked)
    url = address(f"http://127.0.0.1:{srv.server_address[1]}/", srv.gate.key, seconds=86400)
    print(f"Library open at {url}\n{'This address opens one window, once. ' if locked else ''}Keep this window open while you use it. Close it, or press Ctrl+C, to stop.", flush=True)
    if browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    srv.server_close()
    faults.close(out)
    _leave()                                    # the questions that still wait would hold the window for minutes


def _sendto(a):
    """A small command in the Send to menu: it copies the chosen files into the folder of the library."""
    import os

    from .library import read_json
    menu = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "SendTo"
    if not os.environ.get("APPDATA") or not menu.is_dir():
        sys.exit("The Send to menu exists only on Windows.")
    t = menu / "Papershelf library.cmd"
    if a.remove:
        t.unlink(missing_ok=True)
        return print("Removed from the Send to menu.")
    folder = read_json(a.out.expanduser() / "source.json", {}).get("folder")
    if not folder:
        sys.exit("Open the library once first, so that its folder is known.")
    where = str(folder).replace("%", "%%")
    t.write_bytes(("@echo off\r\nchcp 65001 >nul\r\n:next\r\nif \"%~1\"==\"\" goto end\r\nif exist \"%~1\\\" (robocopy \"%~1\" \"" + where + "\\%~nx1\" /E /XC /XN /XO >nul) else (if exist \"" + where + "\\%~nx1\" (copy /-Y \"%~1\" \"" + where
                   + "\\\") else (copy \"%~1\" \"" + where + "\\\" >nul))\r\nshift\r\ngoto next\r\n:end\r\n").encode("utf-8"))
    print(f"Done. Right-click any file, choose Send to, then Papershelf library. The file is copied to {folder}")


def _taken(port):
    import socket
    with socket.socket() as s:
        s.settimeout(.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _quit(port):
    """Ask every open library of this computer to close, and wait until it is gone. The installer needs its files."""
    import json
    import time
    import urllib.request
    for p in range(port, port + 20):
        if not _taken(p):
            continue
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{p}/api/where", timeout=2) as r:
                d = json.load(r)
            if "library" not in d:
                continue
            ask = urllib.request.Request(f"http://127.0.0.1:{p}/api/files", b'{"do":"desk","quit":true}', {"Content-Type": "application/json", **_known(d["library"])})
            urllib.request.urlopen(ask, timeout=5).close()
        except (OSError, ValueError):
            continue
        for _ in range(40):
            if not _taken(p):
                break
            time.sleep(.25)


def _known(library) -> dict:
    """The key of a library that is open, for a request of this program. An earlier version has none."""
    try:
        return {"X-Papershelf-Key": (Path(library) / "key.txt").read_text(encoding="ascii").strip()}
    except (OSError, ValueError):
        return {}


def _running(out, port):
    """The address of this same library when it is already open."""
    import json
    import time
    import urllib.request
    for p in range(port, port + 20):
        if not _taken(p):
            return None
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{p}/api/where", timeout=2) as r:
                d = json.load(r)
                if d.get("library") == str(Path(out).resolve()) and d.get("closing"):
                    for _ in range(80):         # it is just putting its things away
                        if not _taken(p):
                            break
                        time.sleep(.25)
                    return None
                if d.get("library") == str(Path(out).resolve()):
                    if d.get("version") != __version__:
                        raise SystemExit("An older Papershelf is still open. Close its black window (or quit it beside the clock), then start again.")
                    return f"http://127.0.0.1:{p}/"
        except (OSError, ValueError):
            pass
    return None


def _start(a):
    from .library import read_json, start_library
    out = a.out.expanduser()
    known = read_json(out / "source.json", {}).get("folder")
    folder = a.folder or (Path(known) if known else _choose())
    if not folder:
        sys.exit("No folder was chosen.")
    folder = Path(folder).expanduser().resolve()
    if not folder.is_dir():
        sys.exit(f"Folder not found: {folder}\nIf you moved it, start with the new place: papershelf start \"NEW FOLDER\"")
    if url := _running(out, a.port):
        from .gate import address, key
        url = address(url, key(out), seconds=86400)
        print(f"The library is already open at {url}")
        if not a.no_browser:
            webbrowser.open(url)
        return
    if not (out / "data" / "library.js").exists() or known != str(folder):
        start_library(folder, out)
    print(f"Your files: {folder}\nThe library is kept in: {out}")
    _serve(out, a.port, not a.no_browser, True)


def _choose():
    """Ask for the folder in a window, or in the console when there is none."""
    print("Choose the folder that holds your files.", flush=True)
    try:
        import tkinter
        from tkinter import filedialog
        w = tkinter.Tk()
        w.withdraw()
        w.attributes("-topmost", True)
        f = filedialog.askdirectory(title="Choose the folder that holds your files")
        w.destroy()
        return f
    except Exception:
        if sys.platform == "win32":
            from .desk import choose
            return choose()
        try:
            return input("Path of the folder: ").strip().strip('"')
        except EOFError:
            return ""


def _latex(a):
    import json
    import tempfile

    from .latex import export_latex
    from .library import process
    if a.file.suffix.lower() != ".pdf" or not a.file.is_file():
        sys.exit(f"Not a PDF file: {a.file}")
    out = a.out or a.file.with_name(a.file.stem + "-latex.zip")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "document"
        r = process((str(a.file), str(folder), "0" * 12, "eng+fra", True))
        if not r["ok"]:
            sys.exit(f"{a.file}: {r['note']}")
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))["meta"]
        meta["file"] = a.file.name
        src = folder / "readable.pdf"
        try:
            i = export_latex(src if src.exists() else a.file, meta, json.loads((folder / "refs.json").read_text(encoding="utf-8")), out)
        except ValueError as e:
            sys.exit(str(e))
    print(f"Written to {out}. " + (f"Compiled: {i['pages']} pages, {i['words']:.1%} of the words found." if i["compiled"] else "LaTeX is not installed here, so it was not compiled. Overleaf can open the zip."))


def _readable(a):
    import tempfile

    import pypdfium2 as pdfium

    from . import ocr
    for f in a.files:
        if not f.is_file():
            sys.exit(f"File not found: {f}")
    photos = [f for f in a.files if f.suffix.lower() in ocr.IMAGES]
    if photos and len(photos) != len(a.files) or not photos and len(a.files) > 1:
        sys.exit("Give one PDF, or one or more photos.")
    out = a.out or a.files[0].with_name(a.files[0].stem + "-readable.pdf")
    if out.resolve() in [f.resolve() for f in a.files]:
        sys.exit("Choose another name for the result, so the original is kept.")
    with tempfile.TemporaryDirectory() as tmp:
        src = a.files[0]
        if photos:
            src = Path(tmp) / "photos.pdf"
            ocr.images_to_pdf(photos, src)
        pages = None
        if a.all_pages:
            with pdfium.PdfDocument(str(src)) as d:
                pages = list(range(len(d)))
        try:
            r = ocr.add_text_layer(src, out, pages, a.lang, lambda n, t: print(f"  page {n}/{t}", flush=True))
        except ocr.OcrMissing as e:
            sys.exit(str(e))
    print(f"{len(r['pages'])} page(s) made searchable: {out}" if r["pages"] else f"Every page already had text; copied to {out}")
