"""Code that runs: cells in a closed room of the page (Python in WebAssembly), or with a Python of this computer.

Nothing runs by itself. The closed room cannot reach the library, the internet or a file that was not given to it. A Python of the computer can do
all that the reader can do, so it is off until the reader switches it on, and what a piece of code would do is said before it runs.
"""
from __future__ import annotations

import ast
import atexit
import base64
import datetime as dt
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

from . import eyes, power, vault
from .library import read_json

HERE = Path(__file__).parent
ROOM = "314.0.8"
CORE = (f"https://registry.npmjs.org/pyodide/-/pyodide-{ROOM}.tgz", 6_487_361, "74Wq1kXOC+CCEzAfxuRAO701nAcCMLjf8NrwvWpu8S41dVMXwXmLQ05dYB+F4e46AdnGo0oq7YHSVUpHsoarLQ==")
WHEELS = f"https://cdn.jsdelivr.net/pyodide/v{ROOM}/full/"
NEED = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
FIRST = ("numpy", "pandas", "matplotlib")
SIZE = 23_900_000                               # the room with these three
MOST, LOCK = 2_000_000, vault.LOCK
ID = re.compile(r"[0-9a-f]{8}")


# ---------- the closed room ----------
def room() -> Path:
    return eyes.home().parent / "room" / ROOM


def wheels() -> list[str]:
    return sorted(p.name for p in room().glob("*.whl"))


def ready() -> bool:
    return all((room() / f).is_file() for f in NEED)


def _lock() -> dict:
    return read_json(room() / "pyodide-lock.json", {}).get("packages", {})


def bring(names, step) -> str:
    """The room itself and the packages that a code asks for, each checked against the list of its makers."""
    names = [str(n).lower() for n in names or FIRST][:60]
    folder = room()
    folder.mkdir(parents=True, exist_ok=True)
    if not ready():
        pack = folder / "core.tgz"
        eyes.download(CORE[0], pack, CORE[1], lambda n: step(n // 100_000 / 10, SIZE // 100_000 / 10), sha512=CORE[2])
        with tarfile.open(pack) as z:
            for m in z:
                f = Path(m.name).name
                if m.isfile() and (f in NEED or f == "LICENSE"):
                    (folder / f).write_bytes(z.extractfile(m).read())
        pack.unlink()
        if not ready():
            raise ValueError("The download is incomplete. Press the button again.")
    lock, want = _lock(), []

    def add(n):
        if n in lock and n not in want:
            want.append(n)
            for d in lock[n]["depends"]:
                add(d.lower())
    for n in names:
        add(n)
    lack = [n for n in want if not (folder / lock[n]["file_name"]).is_file()]
    done = 0
    for k, n in enumerate(lack):
        f = lock[n]["file_name"]
        eyes.download(WHEELS + f, folder / f, 0, lambda b, d=done: step((d + b) // 100_000 / 10, 0, n), sha256=lock[n]["sha256"])
        done += (folder / f).stat().st_size
    return "The room is ready."


# ---------- what a code would do ----------
NET = {"requests", "urllib", "http", "socket", "ftplib", "smtplib", "aiohttp", "websockets", "httpx", "wget", "gdown", "paramiko", "kaggle", "huggingface_hub", "boto3", "yfinance", "telebot", "selenium", "imaplib", "poplib"}
RUN = {"subprocess", "pty", "multiprocessing.popen"}
HID = {"ctypes", "winreg", "marshal", "win32api", "win32con", "keyring", "pynput", "pyautogui", "win32crypt", "browser_cookie3"}
GONE = {"remove", "unlink", "rmtree", "rmdir", "removedirs", "truncate"}
PUT = {"write_text", "write_bytes", "to_csv", "to_excel", "to_json", "to_parquet", "savefig", "imwrite", "dump", "save", "save_pretrained", "mkdir", "makedirs", "rename", "replace", "move", "copy", "copyfile", "copytree"}


def scan(code: str) -> dict:
    """What a Python code would do, read and not run: {net, runs, gone, puts, hidden, away}, each with its lines."""
    from .lab_show import tidy
    out: dict = {}

    def add(what, line, word):
        r = out.setdefault(what, [])
        if len(r) < 12 and not any(x[0] == line and x[1] == word for x in r):
            r.append([line, word[:60]])
    clean, asks = tidy(code)
    for n, l in enumerate(code.split("\n"), 1):
        if l.strip().startswith("!") or re.match(r"\s*%%?(?:bash|sh|cmd|system)\b", l):
            add("runs", n, l.strip())
    try:
        tree = ast.parse(clean)
    except (SyntaxError, ValueError, RecursionError):
        return {"unread": [[1, ""]], **out}
    paths = {}
    for e in ast.walk(tree):
        line = getattr(e, "lineno", 0)
        if isinstance(e, (ast.Import, ast.ImportFrom)):
            for m in [a.name for a in e.names] if isinstance(e, ast.Import) else [e.module or ""]:
                top = m.split(".")[0]
                if top in NET and m not in ("urllib.parse", "http.client.HTTPStatus"):
                    add("net", line, m)
                if top in RUN:
                    add("runs", line, m)
                if top in HID:
                    add("hidden", line, m)
        elif isinstance(e, ast.Call):
            f = e.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
            whole = ast.unparse(f)[:60] if isinstance(f, ast.Attribute) else name
            if name in ("system", "popen", "startfile", "execv", "spawnl", "spawnv") and whole.startswith("os."):
                add("runs", line, whole)
            elif name in ("eval", "exec", "__import__") and isinstance(f, ast.Name):
                add("hidden", line, name)
            elif whole in ("pickle.load", "pickle.loads", "joblib.load", "torch.load", "dill.load", "dill.loads"):
                add("hidden", line, whole)
            elif name in GONE and (isinstance(f, ast.Attribute) and (name != "remove" or whole in ("os.remove",)) or name == "rmtree"):
                add("gone", line, whole)
            elif name in ("from_pretrained", "load_dataset", "urlopen", "urlretrieve", "snapshot_download", "hf_hub_download") or name in ("read_csv", "read_json", "read_parquet", "read_html") and e.args and isinstance(e.args[0], ast.Constant) and str(e.args[0].value).startswith("http"):
                add("net", line, whole)
            elif name == "open" and isinstance(f, ast.Name):
                mode = next((a.value for a in [*e.args[1:2], *[k.value for k in e.keywords if k.arg == "mode"]] if isinstance(a, ast.Constant)), "r")
                if re.search(r"[wax+]", str(mode)):
                    add("puts", line, "open")
            elif name in PUT and isinstance(f, ast.Attribute) and not (name in ("replace", "copy") and not whole.startswith(("os.", "shutil."))) and not (name == "dump" and len(e.args) < 2):
                add("puts", line, whole)
        elif isinstance(e, ast.Constant) and isinstance(e.value, str) and re.match(r"(?:[A-Za-z]:[\\/]|/(?:home|Users|etc|usr|var|mnt|content)/|~[\\/]|\.\.[\\/]|\\\\\w)", e.value) and len(e.value) < 300:
            paths.setdefault(line, e.value)
    for line, p in paths.items():
        add("away", line, p)
    return out


# ---------- the Pythons of this computer ----------
def _ask(exe: str) -> dict | None:
    """Which Python it is, asked from itself. The stand-in of the Microsoft Store and the one of Papershelf are left out."""
    if "WindowsApps" in exe and not re.search(r"PythonSoftwareFoundation", exe):
        return None
    try:
        more = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
        r = subprocess.run([exe, "-c", "import sys,json,importlib.util as u;print(json.dumps([list(sys.version_info[:3]),sys.prefix,sys.executable,[n for n in ('numpy','pandas','matplotlib','scipy','sklearn','torch','tensorflow','transformers','cv2','seaborn') if u.find_spec(n)]]))"], capture_output=True, text=True, timeout=25, stdin=subprocess.DEVNULL, env=_env(), **more)
        v, prefix, real, has = json.loads(r.stdout.strip().split("\n")[-1])
    except (OSError, ValueError, subprocess.SubprocessError, IndexError):
        return None
    if v < [3, 8] or Path(prefix).resolve() == Path(sys.prefix).resolve() and sys.platform == "win32":
        return None
    return {"exe": real or exe, "version": ".".join(map(str, v)), "place": prefix, "has": has}


def _env() -> dict:
    """The surroundings of the program are not those of the reader's Python."""
    return {**{k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "PAPERSHELF"))}, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", "MPLBACKEND": "Agg"}


def pythons(out, again=False, extra="") -> list[dict]:
    f = Path(out) / "pythons.json"
    kept = read_json(f, {})
    if kept.get("rows") and not again and not extra and all(Path(r["exe"]).is_file() for r in kept["rows"]):
        return kept["rows"]
    found = [extra] if extra else []
    found += [r["exe"] for r in kept.get("rows", [])]
    if sys.platform == "win32":
        try:
            r = subprocess.run(["py", "-0p"], capture_output=True, text=True, timeout=10, creationflags=0x08000000)
            found += re.findall(r"([A-Za-z]:\\[^\r\n]*?python\.exe)", r.stdout)
        except (OSError, subprocess.SubprocessError):
            pass
        for base in (r"%LOCALAPPDATA%\Programs\Python", r"%ProgramFiles%", r"%USERPROFILE%", r"%ProgramData%", "C:\\"):
            b = Path(os.path.expandvars(base))
            for n in ("Python3*", "anaconda3", "miniconda3", "miniforge3", "Anaconda3", "Miniconda3"):
                found += [str(p / "python.exe") for p in b.glob(n) if (p / "python.exe").is_file()]
    for n in ("python3", "python"):
        if p := shutil.which(n):
            found.append(p)
    try:                                        # the environments that conda knows
        for l in (Path.home() / ".conda" / "environments.txt").read_text(encoding="utf-8", errors="replace").split("\n")[:20]:
            p = Path(l.strip()) / ("python.exe" if sys.platform == "win32" else "bin/python")
            if l.strip() and p.is_file():
                found.append(str(p))
    except OSError:
        pass
    rows, seen = [], set()
    for exe in dict.fromkeys(found):
        r = _ask(exe)
        k = r and str(Path(r["exe"]).resolve()).lower()
        if r and k not in seen:
            seen.add(k)
            rows.append(r)
    f.parent.mkdir(exist_ok=True)
    vault.save(f, {"rows": rows[:12]})
    return rows[:12]


class Kernel:
    """One running Python with its variables. Stop ends it; the next cell begins a new one."""

    def __init__(self, exe: str, folder: Path):
        self.exe, self.folder, self.proc, self.rows, self.busy, self.lock, self.n = exe, folder, None, [], False, threading.Lock(), 0
        self.used = time.monotonic()

    def start(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        more = {"creationflags": 0x08000000 | 0x00004000 | 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
        self.proc = subprocess.Popen([self.exe, str(HERE / "lab_helper.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=str(self.folder), env=_env(), **more)
        self.proc.stdin.write(b"")
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()

    def _read(self, p):
        for line in p.stdout:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            with self.lock:
                self.rows.append(r)
                if r.get("done"):
                    self.busy = False
        with self.lock:
            if self.busy:
                self.rows += [{"error": "Python ended.", "name": "Stopped"}, {"done": True, "took": 0, "files": []}]
                self.busy = False

    def run(self, code: str, n: int) -> int:
        with self.lock:
            if self.busy:
                raise ValueError("A cell is still running. Wait for it, or stop it.")
            self.busy, self.rows, self.n = True, [], self.n + 1
        self.used = time.monotonic()
        try:
            if not self.proc or self.proc.poll() is not None:
                self.start()
            self.proc.stdin.write(json.dumps({"code": code, "n": n}).encode() + b"\n")
            self.proc.stdin.flush()
        except OSError as e:
            self.busy = False
            raise ValueError(f"This Python did not start: {e}") from e
        return self.n

    def news(self, after: int) -> dict:
        self.used = time.monotonic()
        with self.lock:
            return {"rows": self.rows[after:], "at": len(self.rows), "busy": self.busy}

    def stop(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            if sys.platform == "win32":         # with the programs it started
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=0x08000000)
            else:
                import signal
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except OSError:
                    p.kill()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()


class Lab:
    def __init__(self, out):
        self.out, self.kernels, self.lock = Path(out), {}, threading.Lock()
        atexit.register(self.close)

    def folder(self, i: str) -> Path:
        place(self.out, i)
        return self.out / "code" / "work" / i

    def kernel(self, i: str, exe: str) -> Kernel:
        with self.lock:
            for k, v in list(self.kernels.items()):     # those that nobody used for an hour give their memory back
                if k != i and not v.busy and time.monotonic() - v.used > 3600:
                    v.stop()
                    del self.kernels[k]
            v = self.kernels.get(i)
            if v and v.exe != exe:
                v.stop()
                v = None
            if not v:
                v = self.kernels[i] = Kernel(exe, self.folder(i))
            return v

    def stop(self, i: str):
        with self.lock:
            v = self.kernels.pop(i, None)
        if v:
            v.stop()

    def close(self):
        for i in list(self.kernels):
            self.stop(i)

    def file(self, i: str, name: str) -> Path:
        root = self.folder(i).resolve()
        p = (root / str(name)).resolve()
        if root not in p.parents or not p.is_file():
            raise ValueError("This file is no longer there.")
        return p


def state(out) -> dict:
    d = vault.load(Path(out) / "code.json", {})
    return {"own": bool(d.get("own")), "exe": d.get("exe") or "", "where": d.get("where") if d.get("where") in ("room", "own") else "room"}


def keep(out, **k) -> dict:
    with LOCK:
        d = {**state(out), **k}
        vault.save(Path(out) / "code.json", d)
        return d


def install(exe: str, names, step) -> str:
    """Add packages to a Python of the reader, with its own pip."""
    names = [n for n in names if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}", str(n))][:12]
    if not names:
        raise ValueError("The request could not be read.")
    step(0, 0, ", ".join(names))
    more = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
    try:
        r = subprocess.run([exe, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", *names], capture_output=True, text=True, errors="replace", timeout=3000, env=_env(), stdin=subprocess.DEVNULL, **more)
    except (OSError, subprocess.SubprocessError) as e:
        raise ValueError(f"It could not be installed ({type(e).__name__}).") from None
    if r.returncode:
        print(r.stderr[-1500:], flush=True)
        last = next((l for l in reversed(r.stderr.strip().split("\n")) if l.startswith("ERROR")), "")
        raise ValueError("It could not be installed. " + last.replace("ERROR: ", "")[:240])
    return "Installed. Run the cell again."


PIP = {"cv2": "opencv-python-headless", "sklearn": "scikit-learn", "PIL": "pillow", "yaml": "pyyaml", "bs4": "beautifulsoup4", "skimage": "scikit-image", "dotenv": "python-dotenv", "Crypto": "pycryptodome", "docx": "python-docx", "fitz": "pymupdf"}


# ---------- the notebooks ----------
def place(out, i: str) -> Path:
    if not ID.fullmatch(i or ""):
        raise ValueError("This notebook was not found.")
    return Path(out) / "code" / f"{i}.json"


def load(out, i: str) -> dict:
    d = vault.load(place(out, i), {})
    if not d:
        raise ValueError("This notebook was not found.")
    return {"title": "", "cells": [], "from": "", **d, "id": i}


def _cells(l) -> list[dict]:
    got, size = [], 0
    for c in l if isinstance(l, list) else []:
        if isinstance(c, dict):
            src = str(c.get("src") or "")
            size += len(src)
            got.append({"k": "text" if c.get("k") == "text" else "code", "src": src})
    if size > MOST or len(got) > 1000:
        raise ValueError("This notebook is too large.")
    return got


def save(out, d: dict) -> dict:
    i = d.get("id") or secrets.token_hex(4)
    p = place(out, i)
    with LOCK:
        old = vault.load(p, {}) if p.exists() else {}
        if d.get("id") and not old:
            raise ValueError("This notebook was not found.")
        p.parent.mkdir(exist_ok=True)
        vault.save(p, {"title": " ".join(str(d.get("title", old.get("title")) or "").split())[:200], "cells": _cells(d["cells"]) if "cells" in d else old.get("cells", []), "from": str(d.get("from", old.get("from")) or "")[:400], "strange": bool(d.get("strange", old.get("strange"))), "at": dt.datetime.now().isoformat(timespec="seconds")})
    return {"id": i}


def everything(out) -> list[dict]:
    rows = []
    for f in (Path(out) / "code").glob("*.json"):
        if ID.fullmatch(f.stem) and (d := read_json(f, {})):
            first = next((c["src"] for c in d.get("cells") or [] if c["src"].strip()), "")
            rows.append({"id": f.stem, "title": d.get("title") or "", "at": d.get("at") or "", "n": len(d.get("cells") or []), "start": " ".join(first.split())[:140], "from": d.get("from") or ""})
    return sorted(rows, key=lambda r: r["at"], reverse=True)


def drop(out, i: str) -> None:
    vault.drop(place(out, i))
    shutil.rmtree(Path(out) / "code" / "work" / i, ignore_errors=True)


def begin(path: Path, name: str) -> dict:
    """The cells of a notebook, a script, or the pieces of code in a text."""
    from . import scroll
    from .parts import read_text
    ext, text = Path(name).suffix.lower(), read_text(path, 60_000_000)
    title = Path(name).stem
    if ext == ".ipynb":
        try:
            cells = [{"k": "code" if t == "code" else "text", "src": src} for t, src, _ in scroll.notebook(text)[0]]
            lang = ((json.loads(text).get("metadata") or {}).get("kernelspec") or {}).get("language") or "python"
        except (ValueError, AttributeError, TypeError) as e:
            raise ValueError("This notebook is not valid.") from e
        if lang != "python":
            raise ValueError(f"This notebook is written in {lang}. Only Python runs here.")
    elif ext in (".py", ".pyw"):
        bits = re.split(r"(?m)^# ?%%(.*)\n", "# %%\n" + text)
        cells = [{"k": "text", "src": re.sub(r"(?m)^# ?", "", b.strip("\n"))} if "[markdown]" in how else {"k": "code", "src": b.strip("\n")} for how, b in zip(bits[1::2], bits[2::2]) if b.strip()]
    else:
        cells, at = [], 0
        for m in re.finditer(r"(?ms)^```(?:python|py|python3|ipython)?[^\n]*\n(.*?)^```\s*$", text):
            if text[at:m.start()].strip():
                cells.append({"k": "text", "src": text[at:m.start()].strip()})
            cells.append({"k": "code", "src": m[1].rstrip()})
            at = m.end()
        if text[at:].strip():
            cells.append({"k": "text", "src": text[at:].strip()})
    return {"title": title, "cells": cells[:1000]}


def ipynb(d: dict, outs: list) -> str:
    cells = []
    for c, o in zip(d["cells"], outs + [[]] * len(d["cells"])):
        if c["k"] == "text":
            cells.append({"cell_type": "markdown", "metadata": {}, "source": c["src"].splitlines(True)})
            continue
        res = []
        for x in o or []:
            if x.get("out") or x.get("err"):
                res.append({"output_type": "stream", "name": "stdout" if x.get("out") else "stderr", "text": str(x.get("out") or x.get("err")).splitlines(True)})
            elif x.get("png"):
                res.append({"output_type": "display_data", "metadata": {}, "data": {"image/png": x["png"], "text/plain": ["Figure"]}})
            elif x.get("text"):
                res.append({"output_type": "display_data", "metadata": {}, "data": {"text/plain": str(x["text"]).splitlines(True)}})
            elif x.get("table"):
                t = x["table"]
                res.append({"output_type": "display_data", "metadata": {}, "data": {"text/plain": ["\t".join(map(str, r)) + "\n" for r in [t["head"], *t["rows"]]]}})
            elif x.get("error"):
                res.append({"output_type": "error", "ename": str(x.get("name") or "Error"), "evalue": str(x.get("says") or ""), "traceback": str(x["error"]).split("\n")})
        cells.append({"cell_type": "code", "execution_count": None, "metadata": {}, "source": c["src"].splitlines(True), "outputs": res})
    return json.dumps({"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 4}, ensure_ascii=False, indent=1)


def report(d: dict, outs: list, code=True):
    """The notebook as a document: words, code if it is wanted, figures and tables."""
    from . import parts
    x = parts.Doc(d.get("title") or "Notebook", kind="Document")
    for c, o in zip(d["cells"], outs + [[]] * len(d["cells"])):
        if c["k"] == "text":
            y = parts.Doc()
            parts.from_markdown(y, c["src"])
            x.parts += y.parts
            continue
        if code and c["src"].strip():
            x.add("code", text=c["src"].rstrip(), lang="python")
        for r in o or []:
            if r.get("png"):
                x.add("figure", image=x.picture(base64.b64decode(r["png"])), caption="", num="", name="Figure")
            elif r.get("table"):
                t = r["table"]
                wide = min(12, len(t["head"]))
                x.add("table", rows=[[("" if v is None else f"{v:.6g}" if isinstance(v, float) else str(v)) for v in q[:wide]] for q in [t["head"], *t["rows"][:60]]], head=1, spans=[], caption="", num="", name="Table")
            elif r.get("latex"):
                x.add("eq", latex=r["latex"], text="", num="")
            elif t := str(r.get("out") or r.get("text") or r.get("error") or "").strip():
                x.add("code", text=t[:6000], lang="", out=1)
    x.lang = parts.language(x.prose() or "the")
    return x


def make(room_, d: dict, outs: list, to: str, code=True, own=False) -> Path:
    from . import write
    from .spells import safe
    if to not in ("ipynb", "py", "pdf", "docx", "html"):
        raise ValueError("Choose at least one format.")
    name = f"{safe(d.get('title') or 'Notebook')}.{to}"
    p = room_.take(name) if own else room_.shelve(name, "code", [], folder="My code")
    p.parent.mkdir(parents=True, exist_ok=True)
    if to == "ipynb":
        p.write_text(ipynb(d, outs), encoding="utf-8")
    elif to == "py":
        p.write_text("\n\n".join("# %%\n" + c["src"].rstrip() if c["k"] == "code" else "# %% [markdown]\n" + "\n".join("# " + l for l in c["src"].split("\n")) for c in d["cells"]) + "\n", encoding="utf-8", newline="\n")
    else:
        {"pdf": write.pdf, "docx": write.docx, "html": write.html}[to](report(d, outs, code), p)
    return p


def fits(size: int) -> str:
    """Whether a model of this many bytes can work on this computer."""
    gb, have = size / 1e9, power.memory()[0]
    return "easy" if gb * 1.3 + 2 < have * .5 else "tight" if gb * 1.2 + 2 < have * .85 else "no"


ASK = {"write": "Write Python code for this wish. Use numpy, pandas and matplotlib if they help. Answer with the code only, in one block, with short comments.\n\nWish: {more}\n\nThe notebook so far:\n{code}",
       "fix": "This Python code stops with an error. Give the corrected code only, in one block, and change as little as possible.\n\nCode:\n{code}\n\nError:\n{more}",
       "explain": "Explain in {lang}, in at most four short sentences, why this Python code stops and what to change. No code.\n\nCode:\n{code}\n\nError:\n{more}",
       "what": "Explain in {lang}, in at most six short sentences, what this Python code does. Name what is unusual or risky in it.\n\nCode:\n{code}"}


def help_with(spirit, how: str, code: str, more: str, lang="en") -> str:
    if how not in ASK:
        raise ValueError("The request could not be read.")
    t = ASK[how].replace("{lang}", {"fr": "French", "ar": "Arabic"}.get(lang, "English")).replace("{code}", code[-7000:]).replace("{more}", more[-2500:])
    got = spirit.whole([{"role": "user", "content": t}], 1200 if how in ("write", "fix") else 400, heat=.2, books=False)
    if how in ("write", "fix"):
        m = re.search(r"```(?:python|py)?[^\n]*\n(.*?)```", got, re.S)
        got = (m[1] if m else got).strip("\n")
    return got.strip()
