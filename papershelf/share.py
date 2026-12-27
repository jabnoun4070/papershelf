"""Give a file to someone: on the clipboard for any program, by mail, by WhatsApp, or to the reader's own phone. Papershelf sends nothing by itself; the reader presses Send in the other program."""
from __future__ import annotations

import os
import re
import struct
import subprocess
import sys
import urllib.parse
import webbrowser
from pathlib import Path

WIN = sys.platform == "win32"


def clip(paths: list[Path]) -> bool:
    """The files themselves on the clipboard, as if they were copied in the folder. Then Ctrl+V puts them in a mail or a chat."""
    paths = [str(Path(p).resolve()) for p in paths]
    if sys.platform == "darwin":
        return subprocess.run(["osascript", "-e", 'on run a\nset the clipboard to POSIX file (item 1 of a)\nend run', paths[0]], capture_output=True).returncode == 0
    if not WIN:
        return False
    import ctypes
    from ctypes import wintypes as w
    user, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GlobalAlloc.restype, kernel.GlobalAlloc.argtypes = w.HGLOBAL, [w.UINT, ctypes.c_size_t]
    kernel.GlobalLock.restype, kernel.GlobalLock.argtypes = w.LPVOID, [w.HGLOBAL]
    kernel.GlobalUnlock.argtypes = kernel.GlobalFree.argtypes = [w.HGLOBAL]
    user.SetClipboardData.restype, user.SetClipboardData.argtypes = w.HANDLE, [w.UINT, w.HANDLE]
    user.OpenClipboard.argtypes = user.DestroyWindow.argtypes = [w.HWND]
    user.CreateWindowExW.restype, user.CreateWindowExW.argtypes = w.HWND, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    me = user.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)      # without an owner, Windows refuses what is put there
    data = struct.pack("<IiiII", 20, 0, 0, 0, 1) + ("\0".join(paths) + "\0\0").encode("utf-16-le")
    import time
    for _ in range(12):                         # another program may hold it for a moment
        if user.OpenClipboard(me):
            break
        time.sleep(.05)
    else:
        user.DestroyWindow(me)
        return False
    try:
        h = kernel.GlobalAlloc(0x2, len(data))
        at = kernel.GlobalLock(h) if h else None
        if not at:
            return False
        ctypes.memmove(at, data, len(data))
        kernel.GlobalUnlock(h)
        user.EmptyClipboard()
        if not user.SetClipboardData(15, h):
            kernel.GlobalFree(h)
            return False
        return True
    finally:
        user.CloseClipboard()
        user.DestroyWindow(me)


def _has(scheme: str) -> bool:
    if not WIN:
        return False
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, scheme))
        return True
    except OSError:
        return False


def _open(url: str) -> None:
    if WIN and not url.startswith("http"):
        os.startfile(url)
    else:
        webbrowser.open(url)


def give(paths: list[Path], how: str, title: str) -> dict:
    """Copy the files, open the other program, and say what is left to do."""
    if not paths:
        raise ValueError("Choose the files first.")
    done = clip(paths)
    if how == "copy":
        if not done:
            raise ValueError("The files could not be copied. Use “Show in folder” and copy them there.")
        return {"copied": True, "say": "Copied. Press Ctrl+V in a mail, a chat or a folder."}
    title = re.sub(r"\s+", " ", title)[:120]
    if how == "mail":
        _open("mailto:?subject=" + urllib.parse.quote(title))
    elif how == "whatsapp":
        _open("whatsapp://send?text=" + urllib.parse.quote(title) if _has("whatsapp") else "https://web.whatsapp.com/")
    else:
        raise ValueError("The request could not be read.")
    return {"copied": done, "say": ("The file is copied. Click in the message and press Ctrl+V to attach it." if len(paths) == 1 else "The files are copied. Click in the message and press Ctrl+V to attach them.") if done else "Drag the file from its folder into the message."}
