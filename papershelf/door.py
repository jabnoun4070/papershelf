"""The door of the program: who stands in it, and how to take it back from a program of ours that hangs.

One library is opened by one program. When an old one no longer answers and does not end either, a new one must not open the next door beside it:
two programs would write the same library, and an update would look for the new version at a door where nobody answers.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

WIN = sys.platform == "win32"
HELPERS = {"llama-server.exe", "python.exe", "pythonw.exe", "tesseract.exe", "llama-server", "tesseract"}      # what a program of ours starts beside itself; never a browser


def taken(port: int) -> bool:
    import socket
    with socket.socket() as s:
        s.settimeout(.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def answer(port: int, seconds=2.0) -> dict | None:
    """What stands behind a door says of itself. None when it does not answer in time, or is something else."""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/api/where", timeout=seconds) as r:
            d = json.loads(r.read(20_000))
            return d if isinstance(d, dict) else {}
    except TimeoutError:
        return None
    except urllib.error.HTTPError:
        return {}                                # it speaks, and is no Papershelf
    except urllib.error.URLError as e:
        return None if isinstance(e.reason, (TimeoutError, ConnectionError)) else {}
    except ConnectionError:
        return None
    except (OSError, ValueError, Exception):
        return {}


# ---------- programs of this computer ----------
def _tcp(port: int) -> int:
    import ctypes
    from ctypes import wintypes as w

    class Row(ctypes.Structure):
        _fields_ = [("state", w.DWORD), ("here", w.DWORD), ("port", w.DWORD), ("far", w.DWORD), ("farport", w.DWORD), ("pid", w.DWORD)]
    size = w.DWORD(0)
    get = ctypes.windll.iphlpapi.GetExtendedTcpTable
    get(None, ctypes.byref(size), False, 2, 3, 0)                 # IPv4, only those who listen, with their number
    b = ctypes.create_string_buffer(size.value + 4096)
    size = w.DWORD(len(b))
    if get(b, ctypes.byref(size), False, 2, 3, 0):
        return 0
    n = ctypes.cast(b, ctypes.POINTER(w.DWORD))[0]
    for r in (Row * n).from_buffer(b, 4):
        if ((r.port & 0xFF) << 8 | r.port >> 8 & 0xFF) == port:
            return int(r.pid)
    return 0


def holder(port: int) -> int:
    """The number of the program that listens at this door, or 0."""
    try:
        if WIN:
            return _tcp(port)
        if sys.platform == "darwin":
            o = subprocess.run(["lsof", "-nP", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True, text=True, timeout=10).stdout.split()
            return int(o[0]) if o else 0
        want = {p[9] for p in (x.split() for x in Path("/proc/net/tcp").read_text().splitlines()[1:]) if p[3] == "0A" and int(p[1].split(":")[1], 16) == port}
        for d in Path("/proc").iterdir():
            if d.name.isdigit():
                try:
                    if any(os.readlink(f)[8:-1] in want for f in (d / "fd").iterdir() if os.readlink(f).startswith("socket:[")):
                        return int(d.name)
                except OSError:
                    continue
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return 0


def _open(pid: int, rights: int):
    import ctypes
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    return k, k.OpenProcess(rights, False, pid)


def image(pid: int) -> str:
    """The file of a running program."""
    try:
        if WIN:
            import ctypes
            k, h = _open(pid, 0x1000)
            if not h:
                return ""
            b, n = ctypes.create_unicode_buffer(2048), ctypes.c_ulong(2048)
            ok = k.QueryFullProcessImageNameW(ctypes.c_void_p(h), 0, b, ctypes.byref(n))
            k.CloseHandle(ctypes.c_void_p(h))
            return b.value if ok else ""
        if sys.platform == "darwin":
            return subprocess.run(["ps", "-o", "comm=", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout.strip()
        return os.readlink(f"/proc/{pid}/exe")
    except (OSError, subprocess.SubprocessError):
        return ""


def words(pid: int) -> str:
    """How a program was called."""
    try:
        if WIN:
            return subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"], capture_output=True, text=True, errors="replace", timeout=40, creationflags=0x08000000).stdout
        if sys.platform == "darwin":
            return subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
    except (OSError, subprocess.SubprocessError):
        return ""


def alive(pid: int) -> bool:
    if not pid:
        return False
    if WIN:
        import ctypes
        k, h = _open(pid, 0x100000)
        if not h:
            return False
        r = k.WaitForSingleObject(ctypes.c_void_p(h), 0)
        k.CloseHandle(ctypes.c_void_p(h))
        return r == 0x102
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return True


def _children(pid: int) -> list[int]:
    """What it started itself, without browsers and other programs of the reader."""
    if not WIN:
        try:
            return [int(x) for x in Path(f"/proc/{pid}/task/{pid}/children").read_text().split() if Path(image(int(x))).name.split(".")[0].rstrip("0123456789") in {h.split(".")[0] for h in HELPERS}]
        except OSError:
            return []
    import ctypes
    from ctypes import wintypes as w

    class Entry(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("use", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t), ("module", w.DWORD), ("threads", w.DWORD), ("parent", w.DWORD), ("base", ctypes.c_long), ("flags", w.DWORD), ("name", ctypes.c_wchar * 260)]
    k = ctypes.windll.kernel32
    k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    s, out = k.CreateToolhelp32Snapshot(2, 0), []
    e = Entry(size=ctypes.sizeof(Entry))
    more = k.Process32FirstW(ctypes.c_void_p(s), ctypes.byref(e))
    while more:
        if e.parent == pid and e.name.lower() in HELPERS:
            out.append(int(e.pid))
        more = k.Process32NextW(ctypes.c_void_p(s), ctypes.byref(e))
    k.CloseHandle(ctypes.c_void_p(s))
    return out


def end(pid: int, seconds=10.0) -> bool:
    """End a program of ours that no longer ends itself, and what it started."""
    for p in [*_children(pid), pid]:
        try:
            if WIN:
                import ctypes
                k, h = _open(p, 1)
                if h:
                    k.TerminateProcess(ctypes.c_void_p(h), 1)
                    k.CloseHandle(ctypes.c_void_p(h))
            else:
                os.kill(p, signal.SIGKILL)
        except OSError:
            pass
    t = time.monotonic() + seconds
    while alive(pid) and time.monotonic() < t:
        time.sleep(.1)
    return not alive(pid)


def ours(pid: int) -> bool:
    """Whether this is a Papershelf, and the same one: started by the same Python. Any other program is left alone."""
    me = image(os.getpid())
    it = image(pid)
    if not pid or pid == os.getpid() or not it or not me or os.path.normcase(os.path.dirname(it)) != os.path.normcase(os.path.dirname(me)):
        return False
    from .update import home
    return bool(home()) or "papershelf" in words(pid).lower()        # the installed program has a Python of its own


def free(port: int, seconds=12.0, tell=lambda s: None) -> bool:
    """True when the door can be used. A silent program of ours gets some time to end by itself, and is ended then."""
    t = time.monotonic() + seconds
    while taken(port):
        if answer(port) is not None:
            return False
        if time.monotonic() > t:
            pid = holder(port)
            if not ours(pid):
                return False
            tell(f"An earlier Papershelf did not end by itself and kept its door (program {pid}). It was closed.")
            end(pid)
            for _ in range(50):
                if not taken(port):
                    return True
                time.sleep(.1)
            return False
        time.sleep(.4)
    return True
