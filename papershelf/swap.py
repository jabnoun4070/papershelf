"""Puts a new version in the place of the old one, and the old one back when the new one does not start.

It runs from a copy outside the program, after the program asked for it and closed, so it uses nothing but Python itself.
    python swap.py plan.json        plan: app, pack, port, version, before, start (command), result, pid, library, log
The old program has to be gone, not only silent: one that hangs would keep its door, and the new version would stand at the next one.
"""
import http.client
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HIDE = {"creationflags": 0x08000000} if os.name == "nt" else {}


def where(port, seconds=3):
    """What the program at this door says of itself, or nothing."""
    try:
        with socket.socket() as s:
            s.settimeout(.5)
            if s.connect_ex(("127.0.0.1", port)):
                return {}
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/api/where", timeout=seconds) as r:
            d = json.load(r)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError, http.client.HTTPException):       # also an answer cut short, because the program is just closing
        return {}


def version(port):
    """The version that answers there, or an empty text."""
    return str(where(port).get("version") or "")


def anywhere(port, v, library):
    """Whether this version has this library open, at any of its doors."""
    for p in range(port, port + 20):
        d = where(p, 3 if p == port else 1)
        if str(d.get("version") or "") == v and (not library or not d.get("library") or os.path.normcase(str(d["library"])) == os.path.normcase(library)):
            return True
    return False


def alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x100000, False, pid)
        if not h:
            return False
        r = k.WaitForSingleObject(ctypes.c_void_p(h), 0)
        k.CloseHandle(ctypes.c_void_p(h))
        return r == 0x102
    try:
        os.kill(pid, 0)
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z" if Path("/proc/self").exists() else True
    except (OSError, IndexError):
        return False


def finish(pid):
    """End the old program. It has put its things away before it became silent."""
    try:
        if os.name == "nt":
            import ctypes
            k = ctypes.windll.kernel32
            k.OpenProcess.restype = ctypes.c_void_p
            h = k.OpenProcess(1, False, pid)
            if h:
                k.TerminateProcess(ctypes.c_void_p(h), 1)
                k.CloseHandle(ctypes.c_void_p(h))
        else:
            os.kill(pid, signal.SIGKILL)
    except OSError:
        pass
    for _ in range(100):
        if not alive(pid):
            return
        time.sleep(.1)


def closed(port, pid, wait, silent):
    """The old program puts its things away first. Once it answers no more it has `silent` seconds to be gone."""
    end, quiet = time.monotonic() + wait, None
    while True:
        now = time.monotonic()
        if version(port):
            quiet = None
            if now > end:
                return False
        elif not alive(pid):
            return True
        else:
            quiet = quiet or now
            if now - quiet > silent:
                finish(pid)
                return True
        time.sleep(.4)


def rename(a, b, seconds=40):
    """A file that is just being closed cannot be moved yet."""
    end = time.monotonic() + seconds
    while True:
        try:
            return os.rename(a, b)
        except OSError:
            if time.monotonic() > end:
                raise
            time.sleep(.4)


def show(v):
    """The number in the list of installed programs."""
    if os.name != "nt":
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Papershelf", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, v)
    except OSError:
        pass


def last_word(log):
    """What the new version said before it gave up. Its log is kept beside, because the next start writes a new one."""
    try:
        f = Path(log)
        lines = [x.strip() for x in f.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
        shutil.copyfile(f, f.with_name("papershelf.log.failed"))
        return lines[-1][:200] if lines else ""
    except (OSError, TypeError):
        return ""


def main(plan):
    app, port, pid, library = Path(plan["app"]), plan["port"], int(plan.get("pid") or 0), str(plan.get("library") or "")
    here, new, old, result = app / "papershelf", Path(plan["pack"]), app / "papershelf.before", Path(plan["result"])

    def end(ok, why=""):
        result.write_text(json.dumps({"ok": ok, "version": plan["version"], "before": plan["before"], "why": why, "at": int(time.time())}), encoding="utf-8")

    def start():
        return subprocess.Popen(plan["start"], cwd=str(Path.home()), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **HIDE)
    if not closed(port, pid, plan.get("wait", 90), plan.get("silent", 25)):
        return end(False, "Papershelf did not close, so nothing was changed.")
    shutil.rmtree(old, ignore_errors=True)
    try:
        rename(here, old)
    except OSError:
        end(False, "Another program holds the files of Papershelf, so nothing was changed.")
        return start()
    try:
        rename(new, here, 10)
    except OSError:
        rename(old, here)
        end(False, "The new files could not be put in place.")
        return start()
    p, good, late = start(), False, time.monotonic() + plan.get("trial", 150)
    while time.monotonic() < late:
        good = anywhere(port, plan["version"], library)
        if good or p.poll() not in (None, 0):
            break
        time.sleep(.5)
    if good:
        show(plan["version"])
        end(True)
        shutil.rmtree(old, ignore_errors=True)
        return None
    if p.poll() is None:
        p.kill()
        p.wait(20)
    say = last_word(plan.get("log"))
    bad = app / "papershelf.failed"
    shutil.rmtree(bad, ignore_errors=True)
    rename(here, bad)
    rename(old, here)
    shutil.rmtree(bad, ignore_errors=True)
    end(False, "The new version did not start, so the earlier one was put back." + (f" It said: {say}" if say else ""))
    return start()


if __name__ == "__main__":
    f = Path(sys.argv[1])
    plan = json.loads(f.read_text(encoding="utf-8"))
    try:
        main(plan)
    except Exception as e:
        Path(plan["result"]).write_text(json.dumps({"ok": False, "version": plan["version"], "before": plan["before"], "why": f"The update stopped ({type(e).__name__}).", "at": int(time.time())}), encoding="utf-8")
    shutil.rmtree(f.parent, ignore_errors=True)
