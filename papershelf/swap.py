"""Puts a new version in the place of the old one, and the old one back when the new one does not start.

It runs from a copy outside the program, after the program asked for it and closed, so it uses nothing but Python itself.
    python swap.py plan.json        plan: root, pack, port, version, before, start (command), quiet
"""
import http.client
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HIDE = {"creationflags": 0x08000000} if os.name == "nt" else {}


def version(port):
    """The version that answers there, or an empty text."""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/api/where", timeout=3) as r:
            return str(json.load(r).get("version") or "")
    except (OSError, ValueError, http.client.HTTPException):       # also an answer cut short, because the program is just closing
        return ""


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


def main(plan):
    app, port = Path(plan["app"]), plan["port"]
    here, new, old, result = app / "papershelf", Path(plan["pack"]), app / "papershelf.before", Path(plan["result"])

    def end(ok, why=""):
        result.write_text(json.dumps({"ok": ok, "version": plan["version"], "before": plan["before"], "why": why, "at": int(time.time())}), encoding="utf-8")

    def start():
        return subprocess.Popen(plan["start"], cwd=str(Path.home()), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **HIDE)
    for _ in range(plan.get("wait", 90) * 2):           # the program puts its things away first
        if not version(port):
            break
        time.sleep(.5)
    else:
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
    p, good = start(), False
    for _ in range(plan.get("trial", 120) * 2):
        if version(port) == plan["version"]:
            good = True
            break
        if p.poll() not in (None, 0):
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
    bad = app / "papershelf.failed"
    shutil.rmtree(bad, ignore_errors=True)
    rename(here, bad)
    rename(old, here)
    shutil.rmtree(bad, ignore_errors=True)
    end(False, "The new version did not start, so the earlier one was put back.")
    return start()


if __name__ == "__main__":
    f = Path(sys.argv[1])
    plan = json.loads(f.read_text(encoding="utf-8"))
    try:
        main(plan)
    except Exception as e:
        Path(plan["result"]).write_text(json.dumps({"ok": False, "version": plan["version"], "before": plan["before"], "why": f"The update stopped ({type(e).__name__}).", "at": int(time.time())}), encoding="utf-8")
    shutil.rmtree(f.parent, ignore_errors=True)
