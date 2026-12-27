"""Who may ask the library something, and what may be asked.

The library answers only on this computer, but every program and every web page on this computer can knock. So each library has a secret key in its own folder.
A window is opened with a ticket made from the key: it works once, for a short time, and the browser then keeps a cookie that no page can read.
Files are given from a list of what the pages need. What is not on the list does not exist, whatever way its name is written.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
import urllib.parse
from pathlib import Path

from .library import WEB

KEY = "key.txt"
HERE = ("127.0.0.1", "localhost", "::1")
PAPER = re.compile(r"/papers/[0-9a-f]{12}/(?:[a-z][a-z0-9-]{0,60}\.webp|(?:pages|big|ex)/\d{1,5}\.webp|cut/[0-9][0-9_r]{0,80}\.webp|(?:text|doubt)\.json)")
OTHER = re.compile(r"/data/(?:library|user|topics|exercises|facts|links|passages)\.js|/remade/[0-9a-f]{12}-\d{1,5}\.webp")
PAGE = re.compile(r"[a-z]{1,20}\.html")
CLOSED = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Papershelf</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#1a100a;color:#f1e6cb;font:19px/1.5 system-ui,sans-serif}main{max-width:32rem;padding:24px}h1{font:700 30px/1.2 Georgia,serif;margin:0 0 12px}</style></head>
<body><main><h1>The library is locked here</h1><p>Open Papershelf from its icon, on the desktop or beside the clock. This window then has the key, and keeps it.</p><p lang="fr">Ouvrez Papershelf avec son icône, sur le bureau ou près de l'horloge. Cette fenêtre aura alors la clé, et la gardera.</p></main></body></html>""".encode()


def key(out: Path) -> str:
    """The secret of this library. It is made once and stays, so an open window goes on after a restart."""
    f = Path(out) / KEY
    try:
        k = f.read_text(encoding="ascii").strip()
        if re.fullmatch(r"[0-9a-f]{64}", k):
            return k
    except (OSError, UnicodeDecodeError):
        pass
    k = secrets.token_hex(32)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f"{KEY}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as t:
        t.write(k)
    os.replace(tmp, f)
    return k


def _sign(k: str, text: str) -> str:
    return hmac.new(bytes.fromhex(k), text.encode(), hashlib.sha256).hexdigest()


def ticket(k: str, seconds=120) -> str:
    """Opens one window, once."""
    t = f"{int(time.time()) + seconds}-{secrets.token_hex(8)}"
    return f"{t}-{_sign(k, 'ticket ' + t)}"


def address(url: str, k: str | None, page="", seconds=120) -> str:
    """The address that opens a page of the library in a new window."""
    return f"{url}enter/{ticket(k, seconds)}/{page}" if k else url + page


def _hashes(text: str) -> list[str]:
    """The scripts written inside our own pages. No other one may run."""
    return ["'sha256-" + base64.b64encode(hashlib.sha256(m[1].encode()).digest()).decode() + "'" for m in re.finditer(r"<script(?![^>]*\ssrc=)[^>]*>(.*?)</script>", text, re.S)]


class Gate:
    def __init__(self, out: Path, k: str | None = None):
        self.out, self.key = Path(out), k
        self.used, self.lock = {}, threading.Lock()
        self.name = "papershelf-" + (_sign(k, "name")[:10] if k else "")
        self.pass_ = _sign(k, "cookie") if k else ""
        self.web, rules = {"/"}, []
        for f in WEB.rglob("*"):
            if f.is_file() and f.suffix not in (".py", ".pyc"):
                self.web.add("/" + urllib.parse.quote(f.relative_to(WEB).as_posix()))
                if f.suffix == ".html":
                    rules += _hashes(f.read_bytes().decode("utf-8").replace("\r\n", "\n"))
        self.rule = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval' " + " ".join(dict.fromkeys(rules)) + "; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' data: blob:; "
                     "media-src 'self' blob:; worker-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'" + ("" if k else " https:"))

    def file(self, path: str) -> bool:
        """Whether this path, exactly as it was written, is one the pages use."""
        return path in self.web or bool(PAPER.fullmatch(path) or OTHER.fullmatch(path))

    def here(self, h) -> bool:
        """Only asked by the name of this very computer."""
        return re.sub(r":\d+$", "", (h.get("Host") or "").lower()).strip("[]") in HERE

    def closed(self, h) -> str:
        """The rules of the closed room, where code of others runs: no origin, so no key and no library; no address but the public files of the room."""
        room = "http://" + re.sub(r"[^\w.:\[\]-]", "", h.get("Host") or "") + "/room/"
        rules = " ".join(_hashes((WEB / "room.html").read_bytes().decode("utf-8").replace("\r\n", "\n")))
        return f"sandbox allow-scripts; default-src 'none'; script-src {rules} blob: {room} 'wasm-unsafe-eval' 'unsafe-eval'; worker-src blob:; connect-src {room}; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"

    def own(self, h, get: bool, port: int) -> bool:
        """A page of this very library asks, or no page at all. A website that points its own name at this computer is refused, and so is another program's page on this computer."""
        host, origin = (h.get("Host") or "").lower(), h.get("Origin")
        name, _, n = host.rpartition(":") if re.search(r":\d+$", host) else (host, "", "80")
        if name.strip("[]") not in HERE:
            return False
        if not self.key:
            return not origin or origin == "null" and get or urllib.parse.urlsplit(origin).hostname in HERE
        if int(n) != port:
            return False
        if origin and origin.lower() != "http://" + host:
            return False
        site = h.get("Sec-Fetch-Site")
        return not site or site in ("same-origin", "none") or get and h.get("Sec-Fetch-Mode") == "navigate" and h.get("Sec-Fetch-Dest") == "document"

    def knows(self, h) -> bool:
        """The browser has the cookie, or a program of the reader has the key."""
        if not self.key:
            return True
        if (k := h.get("X-Papershelf-Key")) is not None:
            return hmac.compare_digest(k.encode(), self.key.encode())
        for c in (h.get("Cookie") or "").split(";"):
            n, _, v = c.strip().partition("=")
            if n == self.name:
                return hmac.compare_digest(v.encode(), self.pass_.encode())
        return False

    def enter(self, path: str) -> tuple[str, str] | None:
        """A ticket for a cookie. Gives the page to open and the cookie, or None."""
        m = re.fullmatch(r"/enter/((\d{9,12})-([0-9a-f]{16}))-([0-9a-f]{64})/([\w./-]*)", path)
        if not self.key or not m or not hmac.compare_digest(m[4], _sign(self.key, "ticket " + m[1])):
            return None
        now, page = time.time(), m[5] if PAGE.fullmatch(m[5]) and "/" + m[5] in self.web else ""
        with self.lock:
            self.used = {k: t for k, t in self.used.items() if t > now}
            if int(m[2]) < now or m[3] in self.used:
                return None
            self.used[m[3]] = int(m[2])
        return "/" + page, f"{self.name}={self.pass_}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax"
