"""New versions without a new installer.

An update is a small zip with the program only: the engines beside it (Python, the packages, Tesseract) stay. When a version needs other engines, its number ENGINE is higher, and the installer is offered instead.
It comes from the releases of the project on GitHub, or from a file the reader has. Nothing is asked from the internet before the reader presses the button or switches the weekly look on.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from . import ENGINE, __version__, vault

REPO = "jabnoun4070/papershelf"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE = f"https://github.com/{REPO}/releases/latest"
ASSET = re.compile(r"Papershelf-Update-(\d+\.\d+\.\d+)-parts(\d+)\.zip")
PART = re.compile(r"[\w .()+-]{1,120}")
MOST, OPEN = 60_000_000, 250_000_000
HERE = Path(__file__).resolve().parent
RESULT = "update-result.json"


def number(v: str) -> tuple:
    return tuple(int(x) for x in v.split(".")) if re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,3}", str(v)) else ()


def home() -> Path | None:
    """The folder where the installer put Papershelf, or None when it came another way."""
    root = HERE.parent.parent
    exe = Path(sys.executable).resolve()
    return root if HERE.parent.name == "app" and exe.parent == root / "python" and HERE.name == "papershelf" else None


def web(url: str, head: dict, wait: int):
    """Open an address. Python knows only the certificates that Windows has already fetched; when it cannot get through, the curl of Windows asks, which fetches missing ones and knows the proxy."""
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=wait)
    except urllib.error.HTTPError:
        raise
    except OSError as e:
        curl = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
        if sys.platform != "win32" or not curl.is_file():
            raise
        more = [x for k, v in head.items() for x in ("-H", f"{k}: {v}")]
        try:
            r = subprocess.run([str(curl), "-q", "-sSfL", "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", str(wait), "--max-time", "900", "--max-filesize", str(MOST), *more, url], capture_output=True, timeout=930, creationflags=0x08000000)
        except (OSError, subprocess.SubprocessError):
            raise e from None
        if r.returncode:
            raise e from None
        return io.BytesIO(r.stdout)


def reason(e: Exception) -> str:
    """Why nothing came, in words the reader can act on."""
    t = str(getattr(e, "reason", e))
    if "CERTIFICATE" in t.upper():
        return "GitHub could not be reached safely: this computer does not know its certificate. Open github.com/jabnoun4070/papershelf/releases in your browser instead."
    if "10013" in t or "10061" in t:
        return "Something on this computer, such as a firewall, keeps the program from the internet. Open github.com/jabnoun4070/papershelf/releases in your browser instead."
    return "GitHub could not be reached. Is the computer online? If it is, open github.com/jabnoun4070/papershelf/releases in your browser."



def pack(folder: Path, to: Path, version=__version__, engine=ENGINE) -> Path:
    """Make an update from a folder of the program. Used by tools/installer.py."""
    files = {}
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(Path(folder).rglob("*")):
            if p.is_file():
                rel = "papershelf/" + p.relative_to(folder).as_posix()
                files[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
                z.write(p, rel)
        z.writestr("update.json", json.dumps({"app": "papershelf", "version": version, "engine": engine, "files": files}, indent=0))
    return to


def look(f: Path) -> dict:
    """What an update file holds. Raises ValueError when it is not one, is damaged, or does not fit this version."""
    try:
        with zipfile.ZipFile(f) as z:
            infos = z.infolist()
            if sum(i.file_size for i in infos) > OPEN or len(infos) > 5000:
                raise ValueError("This file is too large for an update.")
            about = json.loads(z.read("update.json"))
            if about.get("app") != "papershelf" or not number(about.get("version")) or not isinstance(about.get("files"), dict):
                raise KeyError
            names = [i.filename for i in infos if i.filename != "update.json"]
            if len(names) != len(set(n.lower() for n in names)) or set(names) != set(about["files"]):
                raise ValueError("This update is damaged. Get it again.")
            for n in names:
                parts = PurePosixPath(n).parts
                if parts[0] != "papershelf" or len(parts) < 2 or any(not PART.fullmatch(x) or x.strip(". ") != x for x in parts) or "\\" in n:
                    raise ValueError("This file is not an update of Papershelf.")
                if hashlib.sha256(z.read(n)).hexdigest() != about["files"][n]:
                    raise ValueError("This update is damaged. Get it again.")
            if "papershelf/cli.py" not in names or "papershelf/__init__.py" not in names:
                raise KeyError
            m = re.search(rb'__version__ = "([\d.]+)"', z.read("papershelf/__init__.py"))
            if not m or m[1].decode() != about["version"]:
                raise KeyError
    except (zipfile.BadZipFile, KeyError, TypeError, AttributeError, UnicodeDecodeError, json.JSONDecodeError, NotImplementedError, RuntimeError, OSError):
        raise ValueError("This file is not an update of Papershelf.") from None
    if number(about["version"]) <= number(__version__):
        raise ValueError(f"This file holds version {about['version']}. You already have {__version__}.")
    if about.get("engine") != ENGINE:
        raise ValueError(f"Version {about['version']} needs the full installer, Papershelf-Setup.exe. Your library stays as it is.")
    return {"version": about["version"], "size": f.stat().st_size, "files": len(names)}


class Updates:
    def __init__(self, out: Path):
        self.out, self.file, self.ready, self.lock = Path(out), Path(out) / "updates.json", None, threading.Lock()

    # ---------- what the page shows ----------
    def settings(self) -> dict:
        return vault.load(self.file, {})

    def about(self) -> dict:
        root, s = home(), self.settings()
        found = s.get("found") if number((s.get("found") or {}).get("version", "")) > number(__version__) else None
        return {"version": __version__, "engine": ENGINE, "can": bool(root), "weekly": bool(s.get("weekly")), "looked": s.get("looked"), "found": found, "ready": {k: v for k, v in self.ready.items() if k != "file"} if self.ready else None,
                "result": self._result(root), "page": PAGE}

    def _result(self, root):
        try:
            return json.loads((root / RESULT).read_text(encoding="utf-8")) if root else None
        except (OSError, ValueError):
            return None

    def seen(self):
        if home():
            (home() / RESULT).unlink(missing_ok=True)

    def weekly(self, on: bool):
        vault.save(self.file, {**self.settings(), "weekly": on})

    # ---------- the releases of the project ----------
    def ask(self) -> dict:
        """The newest version on GitHub. Only the request for this public page leaves the computer."""
        try:
            with web(LATEST, {"Accept": "application/vnd.github+json", "User-Agent": "Papershelf"}, 15) as r:
                d = json.loads(r.read(3_000_000))
        except urllib.error.HTTPError as e:
            raise ValueError("No version is published on GitHub yet." if e.code == 404 else f"GitHub answered with error {e.code}. Try again later.") from None
        except (OSError, ValueError) as e:
            raise ValueError(reason(e)) from None
        v = str(d.get("tag_name") or "").lstrip("v")
        if not number(v):
            raise ValueError("No version is published on GitHub yet.")
        found = {"version": v, "notes": str(d.get("body") or "")[:2000], "small": None}
        for a in d.get("assets") or []:
            m = ASSET.fullmatch(str(a.get("name")))
            sha = re.fullmatch(r"sha256:([0-9a-f]{64})", str(a.get("digest") or ""))
            if m and m[1] == v and int(m[2]) == ENGINE and sha and str(a.get("browser_download_url", "")).startswith(f"https://github.com/{REPO}/releases/download/") and 0 < int(a.get("size") or 0) < MOST:
                found["small"] = {"url": a["browser_download_url"], "sha": sha[1], "size": a["size"]}
        vault.save(self.file, {**self.settings(), "looked": int(time.time()), "found": found if number(v) > number(__version__) else None})
        return self.about()

    def now_and_then(self):
        """The weekly look, only when the reader switched it on."""
        s = self.settings()
        if s.get("weekly") and home() and time.time() - (s.get("looked") or 0) > 7 * 86400:
            def go():
                try:
                    self.ask()
                except (ValueError, OSError):
                    pass
            threading.Thread(target=go, daemon=True).start()

    def fetch(self, step=lambda *a: None) -> str:
        small = ((self.settings().get("found") or {}).get("small")) or None
        if not small:
            raise ValueError("Look for a new version first.")
        f, h, n = self._place(), hashlib.sha256(), 0
        try:
            with web(small["url"], {"User-Agent": "Papershelf"}, 30) as r, open(f, "wb") as t:
                while b := r.read(1 << 18):
                    n += len(b)
                    if n > MOST:
                        raise ValueError("This file is too large for an update.")
                    h.update(b)
                    t.write(b)
                    step(n, small["size"])
        except OSError:
            raise ValueError("The download stopped. Try again.") from None
        if h.hexdigest() != small["sha"]:
            f.unlink(missing_ok=True)
            raise ValueError("The file that arrived is not the one that was published, so it was thrown away.")
        self.take(f)
        return f"Version {self.ready['version']} is here."

    # ---------- a file ----------
    def _place(self) -> Path:
        return Path(tempfile.mkdtemp(prefix="papershelf-update-")) / "update.zip"

    def receive(self, stream, size: int) -> dict:
        if not 0 < size < MOST:
            raise ValueError("This file is not an update of Papershelf.")
        f = self._place()
        with open(f, "wb") as t:
            while size > 0:
                b = stream.read(min(size, 1 << 18))
                if not b:
                    raise ValueError("The file did not arrive whole. Try again.")
                size -= len(b)
                t.write(b)
        try:
            return self.take(f)
        except ValueError:
            shutil.rmtree(f.parent, ignore_errors=True)
            raise

    def take(self, f: Path) -> dict:
        self.ready = {**look(f), "file": f}
        return self.about()

    # ---------- the change ----------
    def apply(self, port: int, quit, root: Path | None = None, start: list | None = None, pid: int = 0) -> str:
        """Copy the notes, unpack beside the program, and let swap.py do the rest when the program is closed."""
        import subprocess
        root = root or home()
        if not root:
            raise ValueError("This Papershelf was not put here by its installer. Update it the way you installed it.")
        with self.lock:
            if not self.ready or not Path(self.ready["file"]).is_file():
                raise ValueError("Choose the update first.")
            about = look(self.ready["file"])
            app, new = root / "app", root / "app" / "papershelf.new"
            vault.copy(self.out, "before")
            shutil.rmtree(new, ignore_errors=True)
            try:
                with zipfile.ZipFile(self.ready["file"]) as z:
                    for n in z.namelist():
                        if n != "update.json":
                            t = new / Path(*PurePosixPath(n).parts[1:])
                            t.parent.mkdir(parents=True, exist_ok=True)
                            t.write_bytes(z.read(n))
            except OSError:
                shutil.rmtree(new, ignore_errors=True)
                raise ValueError("The new files could not be written. Is the disk full?") from None
            (root / RESULT).unlink(missing_ok=True)
            tmp = Path(tempfile.mkdtemp(prefix="papershelf-swap-"))
            shutil.copyfile(HERE / "swap.py", tmp / "swap.py")
            from .desk import command
            plan = {"app": str(app), "pack": str(new), "port": port, "version": about["version"], "before": __version__, "result": str(root / RESULT), "start": start or [*command(), "-o", str(self.out), "--port", str(port), "--hidden"],
                    "pid": pid or os.getpid(), "library": str(self.out.resolve()), "log": str(self.out / "papershelf.log")}
            (tmp / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
            exe = (start or command())[0]
            flags = {"creationflags": 0x08000000 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
            subprocess.Popen([exe, "-I", str(tmp / "swap.py"), str(tmp / "plan.json")], cwd=str(tmp), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **flags)
            self.ready = None
        threading.Timer(.6, quit).start()
        return about["version"]
