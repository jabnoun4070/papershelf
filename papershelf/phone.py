"""Photos and files from a phone on the same Wi-Fi.

A phone scans a code once. From then on it may send files, say what should become of them (an exercise sheet, one PDF, a page rebuilt), and take back
what was made from its own photos. It can never read the library. The door only answers inside the home network, and only while the library is open.
"""
from __future__ import annotations

import base64
import hashlib
import http.cookies
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .library import read_json, write_json

PORT, MINUTES, MOST = 8790, 10, 300_000_000
WAYS = ("keep", "pdf", "sheet", "page")
PLACE = "From my phone"
WEB = Path(__file__).parent / "web"
PHOTO = re.compile(r"\.(jpe?g|png|webp|heic|heif|bmp|tiff?)$", re.I)


def address() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))    # nothing is sent; it only shows which address is used
            ip = s.getsockname()[0]
            return "" if ip.startswith("127.") else ip
        except OSError:
            return ""


def net(ip: str) -> str:
    return ip.rsplit(".", 1)[0]


def near(ip: str) -> bool:
    """Only the own network may knock."""
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        a = getattr(a, "ipv4_mapped", None) or a
        return a.is_private or a.is_loopback or a.is_link_local
    except ValueError:
        return False


def code(text: str) -> str:
    """A QR code as a small drawing."""
    from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
    q = QRCode(None, QRErrorCorrectLevel.M)
    q.addData(text)
    q.make()
    n = q.getModuleCount()
    d = "".join(f"M{x + 2} {y + 2}h1v1h-1z" for y in range(n) for x in range(n) if q.isDark(y, x))
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n + 4} {n + 4}"><path fill="#fff" d="M0 0h{n + 4}v{n + 4}H0z"/><path d="{d}"/></svg>'
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def _clean(name: str, most=90) -> str:
    return re.sub(r"\s+", " ", re.sub(r'[\x00-\x1f<>:"/\\|?*]', " ", name)).strip(". ")[:most].strip(". ")


class Phones:
    """The phones the reader has let in, the door they use, and what they asked for."""

    def __init__(self, out: Path, watcher=None, work=None, port=PORT):
        self.out, self.watcher, self.work, self.port = Path(out), watcher, work, port
        self.file, self.lock = self.out / "phones.json", threading.RLock()
        self.srv, self.pair, self.jobs, self.live, self.box = None, None, {}, {}, {}
        self.turn, self.news = threading.Lock(), None
        shutil.rmtree(self.out / "phone", ignore_errors=True)          # photos that were never finished

    # ---------- what is remembered ----------
    def kept(self) -> dict:
        d = read_json(self.file, {})
        return {"on": d.get("on", True), "net": d.get("net", ""), "phones": d.get("phones", [])}

    def _keep(self, d: dict) -> None:
        write_json(self.file, d)

    def who(self, token: str) -> dict | None:
        if not token:
            return None
        k = _hash(token)
        with self.lock:
            for p in [*self.live.values(), *self.kept()["phones"]]:
                if secrets.compare_digest(p["key"], k):
                    return p
        return None

    def forget(self, pid: str) -> None:
        with self.lock:
            d = self.kept()
            self.live.pop(pid, None)
            self._keep({**d, "phones": [p for p in d["phones"] if p["id"] != pid]})
        self.tend()

    def _seen(self, p: dict, sent=0) -> None:
        with self.lock:
            p["seen"], p["sent"] = int(time.time()), p.get("sent", 0) + sent
            if p["id"] in self.live:
                return
            d = self.kept()
            for q in d["phones"]:
                if q["id"] == p["id"] and (sent or p["seen"] - q.get("seen", 0) > 60):
                    q.update(seen=p["seen"], sent=p["sent"])
                    self._keep(d)

    # ---------- the door ----------
    def open(self) -> None:
        with self.lock:
            if self.srv:
                return
            if not address():
                raise ValueError("This computer is not on a network. Connect it to the same Wi-Fi as the phone.")
            for port in [*range(self.port, self.port + 10), 0]:        # the same number each time, so the page of the phone keeps working
                try:
                    self.srv = Server(("0.0.0.0", port), type("H", (Knock,), {"door": self}))
                    break
                except OSError:
                    continue
            threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self) -> None:
        with self.lock:
            srv, self.srv, self.pair = self.srv, None, None
            self.live.clear()
        if srv:
            threading.Thread(target=srv.shutdown, daemon=True).start()
            srv.server_close()

    def invite(self, remember=True) -> dict:
        """Show a code: whoever scans it within ten minutes is let in, once."""
        if not self.watcher:
            raise ValueError("Start the library with its folder to receive files.")
        self.open()
        with self.lock:
            self.pair = {"code": secrets.token_urlsafe(12), "end": time.time() + MINUTES * 60, "remember": bool(remember)}
            url = f"http://{address()}:{self.srv.server_address[1]}/p/{self.pair['code']}"
        return {"url": url, "code": code(url), "minutes": MINUTES}

    def welcome(self, key: str, name: str) -> tuple[dict, str] | None:
        with self.lock:
            p = self.pair
            if not p or time.time() > p["end"] or not secrets.compare_digest(p["code"].encode(), key.encode()):
                return None
            self.pair, token, now = None, secrets.token_urlsafe(32), int(time.time())
            me = {"id": secrets.token_hex(4), "name": _clean(re.sub(r"\bBuild/?.*$", "", name), 40) or "Phone", "key": _hash(token), "since": now, "seen": now, "sent": 0}
            if p["remember"]:
                d = self.kept()
                self._keep({**d, "on": True, "net": net(address()), "phones": [*d["phones"], me][-12:]})
            else:
                self.live[me["id"]] = {**me, "end": p["end"]}
            return me, token

    def switch(self, on: bool) -> None:
        with self.lock:
            self._keep({**self.kept(), "on": bool(on)})
        self.tend()

    def move(self) -> None:
        """The same phones, in the network this computer is in now."""
        with self.lock:
            self._keep({**self.kept(), "on": True, "net": net(address())})
        self.tend()

    def tend(self) -> None:
        """The door is open when it should be: for a code on the screen, or for a known phone in the network where it was let in."""
        d, now, ip = self.kept(), time.time(), address()
        with self.lock:
            for i in [i for i, p in self.live.items() if now > p["end"]]:
                self.live.pop(i)
            if self.pair and now > self.pair["end"]:
                self.pair = None
            want = bool(ip) and (bool(self.pair or self.live) or d["on"] and bool(d["phones"]) and d["net"] == net(ip))
        if self.busy():
            return
        if want and not self.srv:
            try:
                self.open()
            except (ValueError, OSError):
                pass
        elif not want and self.srv:
            self.close()

    def start(self):
        def run():
            while True:
                try:
                    self.tend()
                except Exception as e:          # the door is no reason to stop the library
                    print("The door for the phone:", e, flush=True)
                time.sleep(15)
        threading.Thread(target=run, daemon=True).start()
        return self

    def state(self) -> dict:
        d, ip = self.kept(), address()
        names = [{k: p.get(k) for k in ("id", "name", "since", "seen", "sent")} for p in [*d["phones"], *self.live.values()]]
        return {"open": bool(self.srv), "on": d["on"], "phones": names, "here": not d["phones"] or d["net"] == net(ip), "network": bool(ip), "waiting": bool(self.pair and time.time() < self.pair["end"]),
                "url": f"http://{ip}:{self.srv.server_address[1]}/" if self.srv and ip else "",
                "jobs": [{k: j.get(k) for k in ("id", "what", "title", "say", "busy", "ok", "links", "on", "n")} for j in sorted(self.jobs.values(), key=lambda j: -j["on"])[:8]]}

    # ---------- what comes in ----------
    def busy(self) -> bool:
        return any(j["busy"] for j in self.jobs.values())

    def take(self, me: dict, batch: str, name: str, size: int, stream) -> None:
        """One file of a batch. It waits outside the library until the phone says what it is for."""
        name = _clean(urllib.parse.unquote(name).replace("\\", "/").rsplit("/", 1)[-1], 120)
        if re.fullmatch(r"(image|photo)\.jpe?g", name, re.I):
            name = f"Photo {time.strftime('%Y-%m-%d %H.%M.%S')}.jpg"
        from .library import SKIP_ENDS
        if not re.fullmatch(r"[0-9a-f]{16}", batch) or not name or name.lower().endswith(SKIP_ENDS):
            raise ValueError("This kind of file is not kept.")
        folder = self.out / "phone" / me["id"] / batch
        folder.mkdir(parents=True, exist_ok=True)
        if len(list(folder.iterdir())) >= 200:
            raise ValueError("Send at most 200 files at once.")
        part = folder / f"{secrets.token_hex(4)}.part"
        try:
            with open(part, "wb") as f:
                left = size
                while left > 0:
                    b = stream.read(min(left, 1 << 20))
                    if not b:
                        raise ValueError("The connection was lost. Send it again.")
                    left -= len(b)
                    f.write(b)
            t, k = folder / f"{len(list(folder.glob('*.in'))):03} {name}.in", 0
            while t.exists():
                k += 1
                t = folder / f"{len(list(folder.glob('*.in'))) + k:03} {name}.in"
            part.rename(t)
        finally:
            part.unlink(missing_ok=True)

    def give(self, paths, to="") -> str:
        """Files from the library for a phone that is known here. They wait for a day, in memory only."""
        known = [*self.kept()["phones"], *self.live.values()]
        p = next((x for x in known if x.get("id") == to), None) or (known[0] if len(known) == 1 else None)
        if not p:
            raise ValueError("Choose the phone." if known else "No phone is known here yet. Open “From your phone” and scan the code first.")
        now = time.time()
        self.box = {k: v for k, v in self.box.items() if now - v["on"] < 86400}
        for f in paths[:50]:
            self.box[secrets.token_hex(8)] = {"me": p["id"], "path": str(f), "name": Path(f).name, "size": Path(f).stat().st_size, "on": now}
        return p.get("name") or "phone"

    def ask(self, me: dict, batch: str, what: str, title: str) -> dict:
        """The phone has sent everything: do what it asked for."""
        folder = self.out / "phone" / me["id"] / batch if re.fullmatch(r"[0-9a-f]{16}", batch) else None
        files = sorted(folder.glob("*.in")) if folder and folder.is_dir() else []
        if what not in WAYS or not files:
            raise ValueError("Nothing was sent. Choose the photos again.")
        if not self.watcher or not self.watcher.folder.is_dir():
            raise ValueError("The folder of the library was not found on the computer.")
        if what != "keep" and not all(PHOTO.search(f.stem) for f in files):
            raise ValueError("Only photos can be turned into a sheet or pages. Choose “Keep them as they are” for other files.")
        if what in ("sheet", "page"):
            from . import eyes
            if not eyes.ready():
                raise ValueError("The computer needs its eyes first: open a photo there and press “Rebuild this page” to get them.")
        job = {"id": secrets.token_hex(8), "me": me["id"], "what": what, "title": _clean(title, 80), "say": "Waiting", "busy": True, "ok": None, "done": 0, "total": 0, "links": [], "get": [], "on": time.time(), "n": len(files)}
        with self.lock:
            self.jobs[job["id"]] = job
            for i in [i for i, j in sorted(self.jobs.items(), key=lambda x: -x[1]["on"])[40:] if not j["busy"]]:
                self.jobs.pop(i)
        self._seen(me, len(files))
        threading.Thread(target=self._run, args=(job, folder, files, _clean(title, 80)), daemon=True).start()
        return job

    def _run(self, job, folder, files, title) -> None:
        def step(done, total, say=None):
            if job.get("halt"):
                raise ValueError("Stopped. The photos that were kept before are in the library.")
            job.update(done=done, total=total, **({"say": say} if say else {}))
        try:
            with self.turn:                     # one after the other
                job["say"] = self._do(job, files, title, step)
            job["ok"] = True
        except ValueError as e:
            job.update(ok=False, say=str(e))
        except Exception as e:
            from . import faults
            faults.caught("phone")
            job.update(ok=False, say=f"It stopped ({type(e).__name__}). The photos are safe on the computer.")
        finally:
            job["busy"] = False
            shutil.rmtree(folder, ignore_errors=True)
            self.news = {"at": int(time.time()), "say": job["say"], "ok": job["ok"], "links": job["links"]}
            self.watcher.wake.set()

    def _do(self, job, files, title, step) -> str:
        what, day = job["what"], time.strftime("%Y-%m-%d")
        if what == "pdf":
            step(0, len(files), "Making the pages flat")
            t = _fresh(self.watcher.folder / PLACE, f"{title or f'Scan {day}'}.pdf")
            scan(files, t, lambda n: step(n, len(files), f"Page {min(n + 1, len(files))} of {len(files)}"))
            job["get"] = [str(t)]
            job["links"] = [["The PDF", self._book(t, wait=0)]]
            return f"{_n(len(files), 'page')} in one PDF."
        # what a photo becomes needs the photo in the library first
        here = self.watcher.folder / PLACE
        if what != "keep" or title:
            here = here / (title or f"{'Exercises' if what == 'sheet' else 'Pages'} {day}")
        paths = []
        for f in files:
            t = _fresh(here, f.name[4:-3])
            shutil.move(str(f), t)
            paths.append(t)
        self.watcher.wake.set()
        if what == "keep":
            job["links"] = [["The folder", f"files?path={urllib.parse.quote(str(here))}"]]
            return f"{_n(len(paths), 'file')} on the shelf."
        step(0, 0, "The library is looking at the photos")
        ids = [self._book(p, wait=300) for p in paths]
        if None in ids:
            raise ValueError("The photos are in the library, but one of them could not be read.")
        ids = [i.split("/")[1] for i in ids]
        from . import sheet, studio
        if what == "sheet":
            sid = sheet.save(self.out, {"head": {"title": title}, "look": {}, "items": []})
            try:
                say = self._work(studio.gather, step, self.out, ids, sid)
            except ValueError:
                sheet.drop(self.out, sid)
                raise
            job["links"] = [["The sheet", f"sheet/{sid}"]]
            try:
                job["get"] = [str(studio.print_sheet(self.out, sid))]
            except ValueError as e:             # no browser to print with: the sheet itself is ready
                say += f" {e}"
            return say
        made = []
        for n, i in enumerate(ids):
            self._work(studio.rebuild, lambda d, t, s=None, n=n: step(n * 6 + d, len(ids) * 6, f"Page {n + 1} of {len(ids)}: {(s or 'reading').lower()}"), self.out, i, 1)
            made.append(str(studio.print_pages(self.out, i, 1)))
            job["links"].append([f"Page {n + 1}" if len(ids) > 1 else "The page", f"remake/{i}"])
        job["get"] = made
        return f"{_n(len(ids), 'page')} rebuilt."

    def _work(self, fn, step, *a) -> str:
        """A long task of the library, when no other one is running."""
        while True:
            box = {}

            def run(*a, _step=None):
                try:
                    box["say"] = fn(*a[:-1], lambda *s: (a[-1](*s), step(*s)))
                    return box["say"]
                except ValueError as e:
                    box["bad"] = str(e)
                    raise
            try:
                run_ = self.work.start(run, *a).get("run")
                break
            except ValueError:
                step(0, 0, "Waiting for another task of the computer")
                time.sleep(1)
        while (s := self.work.of(run_)).get("busy"):
            if s.get("waiting"):
                try:
                    step(0, 0, "Waiting for another task of the computer")
                except ValueError:
                    self.work.stop(run_)
                    raise
            time.sleep(.2)
        if "say" not in box:
            raise ValueError(box.get("bad") or s.get("say") or "It stopped.")
        return box["say"]

    def _book(self, p: Path, wait=0) -> str | None:
        """The address of the book made from this file, when the library has read it."""
        end = time.time() + wait
        rel = p.relative_to(self.watcher.folder).as_posix()
        while True:
            for pid, f in read_json(self.out / "source.json", {}).get("files", {}).items():
                if f == rel and (self.out / "papers" / pid / "meta.json").exists() and not self.watcher.state["busy"]:
                    return f"paper/{pid}"
            if time.time() >= end:
                return f"files?path={urllib.parse.quote(str(p.parent))}" if not wait else None
            time.sleep(.3)


def _n(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'} {'is' if n == 1 else 'are'}"


def _fresh(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    t, n = folder / name, 2
    while t.exists():
        t, n = folder / f"{Path(name).stem} ({n}){Path(name).suffix}", n + 1
    return t


def scan(files, target: Path, tick=lambda n: None) -> None:
    """Photos of paper as one PDF: cut out of the table they lie on, level, and white."""
    import io

    import pikepdf
    from PIL import Image, ImageOps

    from . import flat
    pdf = pikepdf.new()
    for n, f in enumerate(files):
        tick(n)
        try:
            with Image.open(f) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
        except OSError:
            raise ValueError(f"The photo {Path(f).name[4:-3]} could not be opened.") from None
        im = flat.scan(im)
        im.thumbnail((2400, 2400))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=84, optimize=True)
        w, h = im.size
        pw, ph = (595.0, 595.0 * h / w) if h >= w else (842.0, 842.0 * h / w)
        page = pdf.add_blank_page(page_size=(pw, ph))
        x = pikepdf.Stream(pdf, b.getvalue(), Type=pikepdf.Name.XObject, Subtype=pikepdf.Name.Image, Width=w, Height=h, ColorSpace=pikepdf.Name.DeviceRGB, BitsPerComponent=8, Filter=pikepdf.Name.DCTDecode)
        page.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(P=x))
        page.Contents = pikepdf.Stream(pdf, f"q {pw} 0 0 {ph} 0 0 cm /P Do Q".encode())
    pdf.save(target)
    tick(len(files))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128                    # a page asks for sixty files at once: with the usual 5, Windows refuses some of them and the page stays half dead
    allow_reuse_address = sys.platform != "win32"       # there, two programs could then share the same number


class Knock(BaseHTTPRequestHandler):
    door: Phones = None
    timeout = 60

    def log_message(self, *a):
        pass

    def _say(self, code, body, kind="application/json; charset=utf-8", more=None):
        b = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode()
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(b)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", **(more or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def _home(self) -> bool:
        """The own network, and an address written in numbers: a website cannot send its visitors here under its own name."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return False
        origin = self.headers.get("Origin")
        return near(self.client_address[0]) and (not origin or origin == f"http://{self.headers.get('Host')}")

    def _me(self):
        try:
            c = http.cookies.SimpleCookie(self.headers.get("Cookie") or "").get("shelf")
        except http.cookies.CookieError:
            return None
        return self.door.who(c.value) if c else None

    def do_GET(self):
        if not self._home():
            return self._say(403, "", "text/plain")
        path = self.path.split("?")[0]
        if path == "/" or re.fullmatch(r"/p/[\w-]{10,40}", path):
            nonce = secrets.token_urlsafe(12)
            page = (WEB / "phone.html").read_text(encoding="utf-8").replace("{nonce}", nonce)
            return self._say(200, page, "text/html; charset=utf-8", {"Content-Security-Policy": f"default-src 'none'; img-src 'self' blob: data:; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'"})
        if path == "/icon.png":
            return self._say(200, (WEB / "icon.png").read_bytes(), "image/png")
        if path == "/app.webmanifest":
            return self._say(200, {"name": "Papershelf", "short_name": "Papershelf", "start_url": "/", "display": "standalone", "background_color": "#1d110b", "theme_color": "#1d110b", "icons": [{"src": "/icon.png", "sizes": "any", "type": "image/png"}]}, "application/manifest+json")
        me = self._me()
        if not me:
            return self._say(401, {"error": "This phone is not known here. Scan the code of the library again."})
        if path == "/state":
            from . import eyes
            self.door._seen(me)
            return self._say(200, {"name": me["name"], "library": read_json(self.door.out / "source.json", {}).get("name") or self.door.watcher.folder.name, "eyes": eyes.ready(), "jobs": [self._tell(j) for j in sorted(self.door.jobs.values(), key=lambda j: -j["on"]) if j["me"] == me["id"]][:6],
                                   "box": [{"id": k, "name": v["name"], "size": v["size"]} for k, v in reversed(self.door.box.items()) if v["me"] == me["id"] and time.time() - v["on"] < 86400][:50]})
        m = re.fullmatch(r"/box/([0-9a-f]{16})", path)
        v = self.door.box.get(m[1]) if m else None
        if v and v["me"] == me["id"] and time.time() - v["on"] < 86400 and Path(v["path"]).is_file():
            with open(v["path"], "rb") as f:                 # in pieces: it can be a film
                self.send_response(200)
                for k, x in {"Content-Type": "application/octet-stream", "Content-Length": str(os.fstat(f.fileno()).st_size), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Content-Disposition": "attachment; filename*=UTF-8''" + urllib.parse.quote(v["name"])}.items():
                    self.send_header(k, x)
                self.end_headers()
                shutil.copyfileobj(f, self.wfile, 1 << 18)
            return None
        m = re.fullmatch(r"/get/([0-9a-f]{16})/(\d{1,3})", path)
        j = self.door.jobs.get(m[1]) if m else None
        if j and j["me"] == me["id"] and int(m[2]) < len(j["get"]) and Path(j["get"][int(m[2])]).is_file():
            p = Path(j["get"][int(m[2])])
            return self._say(200, p.read_bytes(), "application/pdf", {"Content-Disposition": "inline; filename*=UTF-8''" + urllib.parse.quote(p.name)})
        self._say(404, {"error": "It is not here any more. Look on the computer."})

    def _tell(self, j):
        return {**{k: j[k] for k in ("id", "what", "title", "say", "busy", "ok", "done", "total", "n")}, "get": [Path(p).name for p in j["get"]]}

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdigit() else 0
        kind = (self.headers.get("Content-Type") or "").split(";")[0]
        # a page of another site cannot send these types without asking first, and it never gets an answer
        if not self._home() or kind not in ("application/x-papershelf", "application/json") or not 0 < size <= (MOST if kind == "application/x-papershelf" else 20_000):
            self.close_connection = True
            return self._say(403, {"error": "The file is too large, or this address is closed."})
        try:
            if self.path == "/pair" and kind == "application/json":
                d = json.loads(self.rfile.read(size))
                got = self.door.welcome(str(d.get("code") or ""), str(d.get("name") or ""))
                if not got:
                    return self._say(403, {"error": "This code was used or is too old. Show a new one on the computer."})
                return self._say(200, {"name": got[0]["name"]}, more={"Set-Cookie": f"shelf={got[1]}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000"})
            me = self._me()
            if not me:
                self.close_connection = True
                return self._say(401, {"error": "This phone is not known here. Scan the code of the library again."})
            if self.path == "/send" and kind == "application/x-papershelf":
                self.door.take(me, self.headers.get("X-Batch") or "", self.headers.get("X-Name") or "", size, self.rfile)
                return self._say(200, {"ok": True})
            if self.path == "/go" and kind == "application/json":
                d = json.loads(self.rfile.read(size))
                return self._say(200, self._tell(self.door.ask(me, str(d.get("batch")), str(d.get("what")), str(d.get("title") or ""))))
        except (ValueError, AttributeError, OSError) as e:
            self.close_connection = True
            return self._say(400, {"error": str(e) if type(e) is ValueError else "The request could not be read."})
        self._say(404, {"error": "Not found."})
