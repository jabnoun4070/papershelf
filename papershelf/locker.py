"""Keys that open the reader's accounts elsewhere. On Windows they are closed with the protection of the Windows account itself (DPAPI), so a copied file is of no use on another computer or to another user.

They are never written to a log, a copy of the notes, a report or a page. The page only learns whether there is one, and its last four letters.
"""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

from . import vault

NAME = "keys.json"                              # not among the files that are copied


def _dpapi(data: bytes, close: bool) -> bytes:
    import ctypes
    from ctypes import wintypes as w

    class Blob(ctypes.Structure):
        _fields_ = [("n", w.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]
    crypt, kernel = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32")
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(data, len(data))
    a, b = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    f = crypt.CryptProtectData if close else crypt.CryptUnprotectData
    f.argtypes = [ctypes.POINTER(Blob), w.LPCWSTR if close else ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, w.DWORD, ctypes.POINTER(Blob)]
    f.restype = w.BOOL
    if not f(ctypes.byref(a), None, None, None, None, 1, ctypes.byref(b)):      # 1: never ask with a window
        raise OSError(ctypes.get_last_error(), "Windows could not open or close the key")
    try:
        return ctypes.string_at(b.p, b.n)
    finally:
        kernel.LocalFree(b.p)


def put(out, name: str, key: str) -> None:
    f = Path(out) / NAME
    d = vault.load(f, {})
    if key:
        raw = key.encode()
        d[name] = {"by": "windows", "key": base64.b64encode(_dpapi(raw, True)).decode()} if sys.platform == "win32" else {"by": "file", "key": base64.b64encode(raw).decode()}
        d[name]["end"] = key[-4:] if len(key) > 11 else ""
    else:
        d.pop(name, None)
    if not d:
        for p in (f, vault._last(f)):
            p.unlink(missing_ok=True)
        return
    vault.save(f, d)
    vault._last(f).unlink(missing_ok=True)      # the earlier state of the file still holds what was taken away
    if os.name != "nt":
        os.chmod(f, 0o600)


def get(out, name: str) -> str:
    d = vault.load(Path(out) / NAME, {}).get(name)
    if not d:
        return ""
    try:
        raw = base64.b64decode(d["key"])
        return (_dpapi(raw, False) if d["by"] == "windows" else raw).decode()
    except (OSError, ValueError, KeyError, AttributeError):
        return ""                               # from another computer or another Windows account


def about(out) -> dict:
    return {k: {"end": v.get("end", "")} for k, v in vault.load(Path(out) / NAME, {}).items()}
