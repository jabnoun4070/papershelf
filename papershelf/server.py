"""Small local web server for the library."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pypdfium2 as pdfium

from . import __version__, agenda, aide, apart, backup, bundles, business, calm, card, careful, choose, cloud, cutout, disk, eyes, faults, fixes, folk, folkask, follow, formulas, geometry, gist, glance, hubs, keeper, lab, letters, living, locker, logos, meaning, missing, moves, nearby, drafts, minds, net, order, pen, people, phone, post, posted, power, ready, remind, report, scholar, share, sheet, sheets, sight, spells, spirit, together, stage, studio, tray, update, talk, vault, wishes, voice, works
from .gate import CLOSED as gate_closed
from .gate import Gate
from .library import SKIP_ENDS, bind, copy_web, opened, origin, original, other_folders, paper_file, read_json, render_page, strip, write_json, write_topics
from .search import Index
from .topics import save_pack
from .watch import find_again

ALLOWED = {"tags", "status", "star", "note", "title", "authors", "year", "keywords", "venue", "subject", "kind", "opens", "last", "page", "until"}
MAX_FILE = 800_000_000
PAGE = re.compile(r"^/papers/([0-9a-f]{12})/pages/(\d{1,5})\.webp$")
LOCK = threading.Lock()                         # pdfium is not thread-safe
_LATER = threading.Lock()                       # one card of the search after the other


def _make_latex(out, pid, target, step=None):
    """Runs in a helper, so that the library stays quick and a broken PDF cannot stop it."""
    from .latex import export_latex
    folder = Path(out) / "papers" / pid
    raw = (Path(out) / "data" / "library.js").read_text(encoding="utf-8")
    meta = next(m for m in json.loads(raw[raw.index("=") + 1:-1])["papers"] if m["id"] == pid)
    own = read_json(Path(out) / "user.json", {}).get(pid, {})
    meta.update({k: v for k, v in own.items() if k in ("title", "authors", "year", "kind") and v})
    mine = fixes.of(Path(out), pid)
    meta["items"] = [i for i in mine if i["kind"] in ("figure", "table")]
    meta["formulas"] = [i for i in mine if i["kind"] == "equation" and i.get("latex")]
    now = folder / "latex.step"
    info = export_latex(paper_file(Path(out), pid), meta, read_json(folder / "refs.json", []), Path(target), lambda t: now.write_text(t, encoding="utf-8"))
    write_json(folder / "latex.json", info)
    now.unlink(missing_ok=True)


class Exports:
    """LaTeX exports, made one at a time and kept until the PDF changes."""

    def __init__(self, out):
        self.out, self.jobs, self.one = out, {}, threading.Lock()

    def state(self, pid):
        folder = self.out / "papers" / pid
        if pid in self.jobs:
            j = self.jobs[pid]
            if j["state"] == "busy":
                try:
                    return {**j, "step": (folder / "latex.step").read_text(encoding="utf-8")}
                except OSError:
                    pass
            return j
        info = read_json(folder / "latex.json", None)
        return {"state": "ready", "info": info} if info and (folder / "latex.zip").exists() else {"state": "none"}

    def start(self, pid):
        if self.jobs.get(pid, {}).get("state") == "busy":
            return
        title = next((m["title"] for m in spells.Room(self.out).all if m["id"] == pid), "")
        self.jobs[pid] = {"state": "busy", "step": "Waiting", "title": title}
        threading.Thread(target=self._run, args=(pid,), daemon=True).start()

    def stop(self, pid):
        if pid in self.jobs:
            self.jobs[pid]["halt"] = True

    def _run(self, pid):
        def step(*a):
            if self.jobs.get(pid, {}).get("halt"):
                raise works.Stopped
        with self.one:
            try:
                step()
                apart.call("server:_make_latex", str(self.out), pid, str(self.out / "papers" / pid / "latex.zip"), step=step)
                self.jobs.pop(pid)
            except works.Stopped:
                self.jobs.pop(pid)
            except ValueError as e:
                self.jobs[pid] = {"state": "failed", "error": str(e)}
            except Exception as e:
                self.jobs[pid] = {"state": "failed", "error": f"The export stopped ({type(e).__name__}). The library is unchanged."}


WORK = keeper.Work(line=True)
SPELLS = {n: getattr(spells, n) for n in ("wish", "fuse", "report", "duel", "page", "slides", "poster", "restore", "cuts", "split", "repair", "booklet", "lock", "ink", "xray", "scrub", "match", "dossier", "expenses", "total",
                                          "expense_file", "calendar", "harvest", "cards", "deck", "labels", "yearbook", "template")} | {n: getattr(stage, n) for n in ("museum", "site", "readme")}


def clean_file_name(name: str) -> str:
    return re.sub(r'[\x00-\x1f<>:"/\\|?*]', " ", Path(name.replace("\\", "/")).name).strip(". ")


def save_file(watcher, name: str, size: int, stream) -> str:
    """Save a sent file in the reader's folder. Nothing is ever replaced."""
    kind = Path(name).suffix.lower()
    folder, stem = watcher.folder, (name[:-len(kind)] if kind else name)[:120] or "document"
    part = folder / f".adding-{threading.get_ident()}.part"
    try:
        with open(part, "wb") as f:
            left = size
            while left > 0:
                chunk = stream.read(min(left, 1 << 20))
                if not chunk:
                    raise ConnectionError
                left -= len(chunk)
                f.write(chunk)
        with LOCK:
            target, n = folder / f"{stem}{kind}", 2
            while target.exists():
                target, n = folder / f"{stem} ({n}){kind}", n + 1
            part.rename(target)
    finally:
        part.unlink(missing_ok=True)
    watcher.wake.set()
    return target.name


LOOKS = {"wood": ("walnut", "oak", "cherry", "ebony", "white", "green", "blue"), "light": ("clock", "evening", "day", "moon"), "books": ("leather", "cloth", "bright", "night", "sand"), "metal": ("gold", "silver", "copper"), "colour": ("sea", "forest", "wine", "violet", "stone"), "scheme": ("", "light", "dark")}


def _languages(out: Path) -> dict:
    """The languages the reader added."""
    got = {}
    for f in sorted((out / "languages").glob("*.json")) if (out / "languages").is_dir() else []:
        d = read_json(f, {})
        if isinstance(d.get("of"), dict):
            got[f.stem] = {"name": str(d.get("name") or f.stem)[:40], "dir": "rtl" if d.get("dir") == "rtl" else "ltr", "of": d["of"]}
    return got


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, out: Path, user: Path, watcher=None, exports=None, **k):
        self.out, self.user, self.watcher, self.exports = out, user, watcher, exports
        super().__init__(*a, directory=str(out), **k)

    def _own(self) -> bool:
        return self.server.gate.own(self.headers, self.command in ("GET", "HEAD"), self.server.server_address[1])

    def log_message(self, *a):
        pass

    def send_response(self, *a):
        self.begun = True
        super().send_response(*a)

    def _guarded(self, do):
        """Whatever happens inside, the page gets an answer that it can show, and the log gets the reason."""
        self.begun = False
        try:
            return do()
        except ConnectionError:
            raise
        except Exception:
            faults.caught("server")
            self.close_connection = True
            if not self.begun:
                self._json({"error": "Something went wrong inside Papershelf. Try again. If it comes back, make a report in “Safety and updates”."}, 500)

    def end_headers(self):
        path = getattr(self, "path", "").split("?")[0]
        self.send_header("Cache-Control", "max-age=86400" if path.endswith((".webp", ".woff2")) and not path.startswith("/preview/") else "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if path == "/room.html":
            self.send_header("Content-Security-Policy", self.server.gate.closed(self.headers))
        elif path == "/" or path.endswith(".html"):
            self.send_header("Content-Security-Policy", self.server.gate.rule)
        super().end_headers()

    def _send(self, code, body: bytes, kind="application/json", more=None):
        self.send_response(code)
        for k, v in (more or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except ConnectionError:             # the page was closed before the answer arrived
                self.close_connection = True

    def do_GET(self):
        return self._guarded(self._get)

    def _get(self):
        path, _, query = self.path.partition("?")
        m = re.fullmatch(r"/room/([A-Za-z0-9_][A-Za-z0-9._+-]{0,150}\.(?:mjs|wasm|zip|json|whl))", path)
        if m:                                   # the closed room has no key and needs none: these are public programs of others, and nothing else is reached this way
            p = lab.room() / m[1]
            if not self.server.gate.here(self.headers) or not p.is_file():
                return self._send(404, b"{}")
            return self._send(200, p.read_bytes(), {".mjs": "text/javascript", ".wasm": "application/wasm", ".json": "application/json"}.get(p.suffix, "application/octet-stream"), {"Access-Control-Allow-Origin": "*", "Cross-Origin-Resource-Policy": "cross-origin"})
        if not self._own():
            return self._send(403, b"{}")
        gate = self.server.gate
        if path == "/api/where":                # so that a second start finds the library that is open
            return self._json({"library": str(self.out), "version": __version__, **({"closing": True} if getattr(self.server, "closing", False) else {})})
        if path.startswith("/enter/"):
            got = gate.enter(path)
            if got:
                return self._send(303, b"", "text/plain", {"Location": got[0], "Set-Cookie": got[1]})
            if gate.knows(self.headers):        # an old ticket in a window that already has the key
                return self._send(303, b"", "text/plain", {"Location": "/"})
        if not gate.knows(self.headers):
            return self._send(401, gate_closed, "text/html; charset=utf-8") if path == "/" or path.startswith("/enter/") or path.endswith(".html") else self._send(401, b'{"error":"This window has no key. Open Papershelf from its icon."}')
        ask = {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}
        if path == "/api/names":
            return self._json(self._names(ask))
        if path == "/api/suggest":              # while somebody types in a search field
            from . import suggest
            return self._json(suggest.ask(self.out, str(ask.get("q", ""))[:120], "mail" if ask.get("in") == "mail" else "all"))
        if path == "/api/disk":
            return self._json(self._disk_state())
        if path == "/api/folder":
            return self._folder(ask.get("path", ""))
        if path == "/api/look-at":
            return self._look_at(ask)
        if path == "/api/space":
            return self._json({**self.server.disk.space(ask.get("path", "")), "state": self.server.disk.state})
        if path == "/api/heavy":
            return self._json({"rows": self._titles(self.server.disk.heavy())})
        if path == "/api/twins":
            return self._json(read_json(self.out / "twins.json", {"at": 0, "rows": []}))
        if path == "/api/journal":
            return self._json({"list": self.server.hands.journal()})
        if path == "/api/works":
            return self._json({"rows": works.running(self.server, WORK, self.watcher), "left": self.server.left})
        if path == "/api/state":
            return self._json({"app": __version__, "works": works.running(self.server, WORK, self.watcher), "left": self.server.left, **self.watcher.state, "phone": self.server.phones.news, "bell": self.server.bell.fresh[-1:]} if self.watcher else {"version": 0, "busy": False, "works": works.running(self.server, WORK, None), "left": self.server.left})
        if path == "/api/search":
            q = urllib.parse.parse_qs(query).get("q", [""])[0][:300]
            with Index(self.out) as ix:
                rows = ix.find(q)
                exact = [r for r in rows if not r.get("some")]
                more = ix.meaning(q, {r["id"] for r in exact}, self.out)
            far = []
            if '"' not in q:                    # what is written between quotation marks is meant word for word
                try:
                    far = nearby.rows(self.out, q, {r["id"] for r in exact}, 12)
                except Exception:               # the words are enough
                    faults.caught("nearby")
            have = {r["id"] for r in far}
            return self._json(exact + far + [r for r in more if r["id"] not in have] if more or exact or far else rows)
        if path == "/api/shelves":
            return self._json(self.server.living.look(ask["say"][:200]) if ask.get("say") else {"shelves": self.server.living.all()})
        if path == "/api/work":                 # with the number of one task: how that one is, or how it ended
            return self._json(WORK.of(ask.get("run") or ""))
        if m := re.fullmatch(r"/together/([0-9a-f-]{36})\.png", path):
            try:
                return self._send(200, together.picture(self.out, "flowcraft:" + m[1], keep=False)["png"], "image/png")
            except (ValueError, OSError):
                return self._send(404, b"{}")
        if path == "/together/maker.js":
            f = together.maker(self.out)
            return self._send(200, f.read_bytes(), "text/javascript; charset=utf-8") if f.is_file() else self._send(404, b"")
        if m := re.fullmatch(r"/together/exam/([0-9a-f]{12})\.(png|json)", path):
            try:
                if m[2] == "json":
                    return self._json({k: v for k, v in vault.load(together.exam_file(self.out, m[1]), {}).items() if k != "png"})
                return self._send(200, together.picture(self.out, "exam:" + m[1])["png"], "image/png")
            except (ValueError, OSError):
                return self._send(404, b"{}")
        if path == "/api/together":
            return self._json(together.state(self.out))
        if path == "/api/ready":
            return self._json({**ready.about(self.server, self.out), "work": self.server.study.state if "check" in ask else None})
        if path == "/api/spirit":
            return self._json(self.server.spirit.about("wide" in ask))
        if path == "/api/eyes":
            return self._json(eyes.state())
        if path == "/api/equations":
            return self._json(eyes.state())
        if path == "/api/places":
            room = spells.Room(self.out)
            return self._json({"tidy": keeper.tidy_place(room), "disks": keeper.disks(), "health": read_json(self.out / "health.json", None)})
        if path == "/api/sight":
            return self._json(sight.about(self.server, self.out, "pics" in ask))
        if path == "/api/logos":
            return self._json(self._logos_state())
        if path == "/api/business":
            try:
                return self._json({"rows": business.likely(self.out, [origin(self.out).get("folder", ""), *other_folders(self.out)])} if ask.get("see") == "likely" else business.ask(self.out, ask) if ask.get("see") else {**business.about(self.out, self.server.till), "tops": [origin(self.out).get("folder", ""), *other_folders(self.out)]})
            except ValueError as e:
                return self._json({"error": str(e)}, 404)
        if path == "/api/business/good.webp":
            b = business.picture(self.out, ask.get("code", ""))
            return self._send(200, b, "image/webp") if b else self._send(404, b"")
        if path in ("/api/business/orders.xlsx", "/api/business/clients.xlsx"):
            with tempfile.TemporaryDirectory() as t:
                p, who = Path(t) / "orders.xlsx", path.endswith("clients.xlsx")
                (business.export_clients if who else business.export)(self.out, p, ask)
                return self._send(200, p.read_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", {"Content-Disposition": 'attachment; filename="%s %s.xlsx"' % ("Clients" if who else "Orders", time.strftime("%Y-%m-%d"))})
        if path == "/api/gist":
            try:
                return self._json(gist.do(self.out, {"id": ask.get("id")}))
            except ValueError as e:
                return self._json({"error": str(e)}, 404)
        if path == "/api/people":
            return self._json({**people.about(self.out), "book": folk.about(self.out), "brief": folkask.brief(self.out, folk.tongued(remind.tongue(self.out))), "work": self.server.study.state})
        if path == "/api/contacts.vcf":
            ids = [i for i in ask.get("who", "").split(",") if i]
            return self._send(200, folk.cards(self.out, ids or None), "text/vcard; charset=utf-8", {"Content-Disposition": 'attachment; filename="contacts.vcf"'})
        if path == "/api/voice":
            g = self.server.getter
            return self._json({**voice.about(), "can": eyes.state()["can"], "wait": "voice" in g.wants(), "at": g.at if g.now == "voice" else None, "say": (g.said.get("voice") or [1, ""])[1]})
        if m := re.fullmatch(r"/logos/([0-9a-f]{12})\.png", path):
            f = logos.small(self.out, m[1]) if "small" in ask else logos.file(self.out, m[1], "found" in ask)
            return self._send(200, f.read_bytes(), "image/webp" if f.suffix == ".webp" else "image/png", {"Cache-Control": "private, max-age=86400"} if "small" in ask else None) if f else self._send(404, b"")
        if path == "/api/power":
            return self._json(self._power_state())
        if path == "/api/care":
            return self._json(self._care_state())
        if path == "/api/quick":
            return self._json(self._quick_state())
        if m := re.fullmatch(r"/api/quick/([0-9a-f]{10})", path):
            try:
                return self._json(self.server.tray.job(m[1]))
            except ValueError as e:
                return self._json({"error": str(e)}, 404)
        if m := re.fullmatch(r"/quick/([0-9a-f]{10})/(?:all|(\d{1,4})/(\d{1,5}))", path):
            try:
                return self._file(self.server.tray.result(m[1], m[2], m[3]) if m[2] else self.server.tray.all(m[1]))
            except ValueError:
                return self._send(404, b"{}")
        if path.startswith("/copies/"):
            name = urllib.parse.unquote(path[8:])
            p = self.out / vault.PLACE / name
            return self._file(p) if vault.NAME.match(name) and p.is_file() else self._send(404, b"{}")
        if path == "/api/phone":
            return self._json(self.server.phones.state())
        if path == "/api/aide":
            return self._json(aide.brief(self.out, self.server.disk.state["on"]))
        if path == "/api/reminders":
            return self._json(remind.state(self.out))
        if path == "/api/calendar":
            return self._json(self._calendar())
        if path == "/api/calendar.ics":
            return self._send(200, agenda.ics(agenda.load(self.out)["events"]), "text/calendar; charset=utf-8", {"Content-Disposition": 'attachment; filename="calendar.ics"'})
        if m := re.fullmatch(r"/api/calendar/([0-9a-f]{12})", path):
            try:
                from . import forms
                name = forms.me(self.out)["facts"].get("name") or ""
                return self._json(agenda.of_book(self.out, m[1], name, paper_file(self.out, m[1])))
            except ValueError as e:
                return self._json({"error": str(e)}, 404)
        if path == "/api/templates":
            return self._json(letters.everything(self.out))
        if path == "/api/research":
            return self._json(self._desk())
        if path == "/api/mail":
            return self._json(self.server.post.about())
        if path == "/api/backup":
            return self._json({"work": self.server.saver.work.state} if "work" in ask else {"sizes": self.server.saver.size()} if "sizes" in ask else {**self.server.saver.about(), "work": self.server.saver.work.state, "can": bool(self.server.desk)})
        if path == "/api/pen":
            m = self.server.spirit.about()
            return self._json({**pen.about(self.out), "texts": drafts.everything(self.out), "box": wishes.gmail(self.out), "mind": {"ready": m["ready"], "name": m["mind"], "far": bool((self.server.spirit.choice() or {}).get("how") == "key")}, "work": self.server.study.state})
        if path == "/api/code":
            s = lab.state(self.out)
            return self._json({**s, "room": lab.ready(), "wheels": lab.wheels(), "size": lab.SIZE, "books": lab.everything(self.out), "pythons": lab.pythons(self.out) if s["own"] else [], "github": "github" in locker.about(self.out), "repos": hubs.state(self.out)["repos"], "mind": bool(self.server.spirit.about()["ready"]), "work": self.server.study.state})
        m = re.fullmatch(r"/api/code/([0-9a-f]{8})/(.{1,300})", path)
        if m:                                   # a file that a cell made
            try:
                return self._file(self.server.lab.file(m[1], urllib.parse.unquote(m[2])))
            except ValueError:
                return self._send(404, b"{}")
        if re.fullmatch(r"/pen/en/[A-Za-z0-9_-]+\.(?:js|wasm)", path):          # the English checker runs in the page
            p = pen.home("en") / path[8:]
            return self._send(200, p.read_bytes(), "application/wasm" if path.endswith(".wasm") else "text/javascript; charset=utf-8") if p.is_file() else self._send(404, b"{}")
        m = re.fullmatch(r"/api/research/([0-9a-f]{12})", path)
        if m:                                   # a list that was checked before
            d = read_json(scholar.place(self.out, m[1]), {})
            if d.get("rows"):                   # which of them stand on the shelves
                scholar.mark(self.out, [r["work"] for r in d["rows"] if r.get("work")])
            return self._json(d)
        if path.startswith("/made/"):           # always a download, never a page inside the library
            p = self.out / "made" / Path(urllib.parse.unquote(path[6:])).name
            return self._file(p) if p.is_file() else self._send(404, b"{}")
        m = re.match(r"^/api/latex/([0-9a-f]{12})$", path)
        if m:
            return self._json(self.exports.state(m[1]))
        m = re.match(r"^/latex/([0-9a-f]{12})$", path)
        if m:
            f = self.out / "papers" / m[1] / "latex.zip"
            if not f.exists():
                return self._send(404, b"{}")
            name = re.sub(r"[^a-z0-9-]", "", read_json(f.with_suffix(".json"), {}).get("name", "")) or "document"
            return self._send(200, f.read_bytes(), "application/zip", {"Content-Disposition": f'attachment; filename="{name}-latex.zip"'})
        if path == "/data/user.js":
            data = json.dumps(read_json(self.user, {}), ensure_ascii=False).replace("<", "\\u003c")
            mine = json.dumps(fixes.everything(self.out), ensure_ascii=False).replace("<", "\\u003c")
            look = json.dumps(vault.load(self.out / "look.json", {}), ensure_ascii=False).replace("<", "\\u003c")
            own = _languages(self.out)
            langs = f"window.OWNLANGS={json.dumps(own, ensure_ascii=False)};".replace("<", "\\u003c") if own else ""
            r = ready.state(self.out)
            near = "ok" if nearby.ready() else "get" if eyes.state()["can"] else ""
            start = f"window.LESS={json.dumps(r['less'])};window.NEAR={json.dumps(near)};window.SHOP={json.dumps(business.state(self.out)['on'])};window.FIRST={'false' if r['version'] or ready.early(self.out) else 'true'};"
            return self._send(200, f"window.USER={data};window.FIXED={mine};window.LOOK={look};{langs}{start}window.CAN_SAVE=true;window.CAN_ADD={'true' if self.watcher else 'false'};".encode(), "text/javascript; charset=utf-8")
        m = PAGE.match(path)
        if m:
            with LOCK:
                if not render_page(self.out, m[1], int(m[2])):
                    return self._send(404, b"{}")
        m = re.match(r"^/papers/([0-9a-f]{12})/big/(\d{1,5})\.webp$", path)
        if m:                                   # the same page, sharp enough for the largest size of the reader
            with LOCK:
                if not render_page(self.out, m[1], int(m[2]), 2600, 78, "big"):
                    return self._send(404, b"{}")
        m = re.match(r"^/papers/([0-9a-f]{12})/cut/([\w.]+)$", path)
        if m:                                   # any part of a page, cut when it is first asked for
            with LOCK:
                if not fixes.cut(self.out, m[1], m[2]):
                    return self._send(404, b"{}")
        m = re.match(r"^/papers/([0-9a-f]{12})/ex/(\d{1,4})\.webp$", path)
        if m:
            with LOCK:
                if not strip(self.out, m[1], int(m[2])):
                    return self._send(404, b"{}")
        m = re.match(r"^/api/exercise/([0-9a-f]{12}):(\d{1,4})$", path)
        if m:
            return self._exercise(m[1], int(m[2]))
        m = re.match(r"^/preview/(\d{1,3})\.webp$", path)
        if m:
            f = self.out / "bench" / f"{m[1]}.webp"
            return self._send(200, f.read_bytes(), "image/webp") if f.exists() else self._send(404, b"{}")
        m = re.match(r"^/pdf/([0-9a-f]{12})$", path)
        if m:
            p = paper_file(self.out, m[1])
            return self._send(200, p.read_bytes(), "application/pdf") if p else self._send(404, b"{}")
        m = re.match(r"^/original/([0-9a-f]{12})$", path)
        if m:                                   # always as a download: a saved page must not run inside the library
            p = original(self.out, m[1])
            if not p:
                return self._send(404, b"{}")
            return self._file(p)
        if not gate.file(path):
            return self._send(404, b"{}")
        return super().do_HEAD() if self.command == "HEAD" else super().do_GET()

    def do_HEAD(self):
        return self.do_GET()

    def _json(self, data, code=200):
        return self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _file(self, p):
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(p.stat().st_size))
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(p.name))
        self.end_headers()
        if self.command != "HEAD":
            try:
                with open(p, "rb") as f:
                    shutil.copyfileobj(f, self.wfile, 1 << 20)
            except ConnectionError:
                self.close_connection = True

    def _show(self, pid):
        """Open the folder of a file on this computer. The file itself is not started."""
        whole = origin(self.out).get("inner", {}).get(str(pid), {}).get("folder")
        if whole and os.path.isdir(whole):
            return self._reveal(Path(whole))
        p = original(self.out, pid) if re.fullmatch(r"[0-9a-f]{12}", str(pid)) else None
        if not p:
            return self._json({"error": "The file was not found in your folder."}, 404)
        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", str(p)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", str(p)])
            else:
                subprocess.Popen(["xdg-open", str(p.parent)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return self._json({"error": f"The folder could not be opened. The file is here: {p}"}, 500)
        return self._json({"ok": True})

    def _add(self):
        """Save a dropped file in the library's own folder. Nothing is ever replaced."""
        name = urllib.parse.unquote(self.headers.get("X-Name") or "")
        name = clean_file_name(name)
        size = int(self.headers.get("Content-Length") or 0)
        if not self.watcher or not name or name.lower().endswith(SKIP_ENDS) or not 0 < size <= MAX_FILE:
            self.close_connection = True
            return self._json({"error": f"{name or 'This file'} is empty, temporary or too large."}, 400)
        try:
            done = save_file(self.watcher, name, size, self.rfile)
        except OSError:
            self.close_connection = True
            return self._json({"error": f"{name} could not be saved in the folder."}, 500)
        return self._json({"ok": True, "name": done})

    def _latex(self, pid):
        if not re.fullmatch(r"[0-9a-f]{12}", pid) or not paper_file(self.out, pid):
            return self._json({"error": "The PDF of this document was not found."}, 404)
        self.exports.start(pid)
        return self._json(self.exports.state(pid))

    def _exercise(self, pid, i):
        """The text of one exercise, ready to be changed."""
        from .exercises import editable
        e = next((e for e in read_json(self.out / "papers" / pid / "exercises.json", {"items": []})["items"] if e["i"] == i), None)
        src = paper_file(self.out, pid)
        if not e or not src:
            return self._json({"error": "This exercise was not found."}, 404)
        with LOCK, pdfium.PdfDocument(str(src)) as pdf:
            return self._json({"text": editable(pdf, e["seg"])})

    def _bind(self, d):
        """Make the sheet. A preview is only shown; the final one is added to the reader's folder."""
        head, items, preview = d.get("head"), d.get("items"), d.get("preview") is True
        if not isinstance(head, dict) or not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            return self._json({"error": "The request could not be read."}, 400)
        try:
            with LOCK:
                if preview:
                    bench = self.out / "bench"
                    bench.mkdir(exist_ok=True)
                    r = bind(self.out, head, items, bench / "preview.pdf")
                    with pdfium.PdfDocument(str(bench / "preview.pdf")) as pdf:
                        for n in range(min(len(pdf), 40)):
                            pdf[n].render(scale=1.75).to_pil().convert("RGB").save(bench / f"{n + 1}.webp", quality=80, method=2)
                    return self._json(r)
                if not self.watcher or not self.watcher.folder.is_dir():
                    return self._json({"error": "Your PDF folder was not found, so the new book has no place to go."}, 409)
                folder = self.watcher.folder / "Bindery"
                folder.mkdir(exist_ok=True)
                name = re.sub(r"\s+", " ", re.sub(r'[\x00-\x1f<>:"/\\|?*]', " ", str(head.get("title") or "Exercices"))).strip(". ")[:90] or "Exercices"
                target, n = folder / f"{name}.pdf", 2
                while target.exists():
                    target, n = folder / f"{name} ({n}).pdf", n + 1
                r = bind(self.out, head, items, target)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        except OSError:
            return self._json({"error": "The new book could not be saved in your folder."}, 500)
        self.watcher.wake.set()
        return self._json({**r, "file": target.relative_to(self.watcher.folder).as_posix()})

    def _spell(self, d):
        fn = SPELLS.get(d.get("spell"))
        if not fn:
            return self._json({"error": "This spell is unknown."}, 404)
        try:
            with LOCK:
                r = fn(spells.Room(self.out), d)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        except KeyError:
            return self._json({"error": "The request is incomplete."}, 400)
        except Exception as e:
            faults.caught("server")
            return self._json({"error": f"The spell failed ({type(e).__name__}). Your files are unchanged."}, 500)
        if r.get("shelf") and self.watcher:
            self.watcher.wake.set()
        return self._json(r)

    # ------------------------------------------------------------ files of the computer

    def _own_folders(self):
        src = origin(self.out)
        return ([src["folder"]] if src.get("folder") else []) + other_folders(self.out)

    def _disk_state(self):
        d = self.server.disk
        return {**d.state, "away": self.watcher.state.get("away", 0) if self.watcher else 0, "library": self._own_folders(), "personal": disk.personal(), "choices": disk.roots(), "desk": self.server.desk.state() if self.server.desk else None}

    def _called(self, pid, page=None) -> str:
        t = next((m["title"] for m in spells.Room(self.out).all if m["id"] == pid), "")
        return t + (f", {page}" if t and str(page).isdigit() and 1 < int(page) < studio.FIGURE else "")

    def _titles(self, rows):
        """What the library knows about these files."""
        books = self._books()
        for r in rows:
            if "cloud" not in r and cloud.far(Path(r["dir"]) / r["name"]):
                r["cloud"] = 1
            m = books.get(str(Path(r["dir"]) / r["name"]))
            if m:
                r["id"], r["title"] = m["id"], m["title"] if not m.get("private") else ""
                if m.get("private"):
                    r["private"] = True
        return rows

    def _books(self):
        """The book of each file. Kept until the library changes."""
        f = self.out / "data" / "library.js"
        mark = f.stat().st_mtime_ns if f.exists() else 0
        if self.server.books[0] != mark:
            self.server.books = (mark, order.book_of(spells.Room(self.out)))
        return self.server.books[1]

    def _names(self, ask):
        q, d = ask.get("q", "")[:200], self.server.disk
        got = d.find(q, min(400, int(ask.get("limit") or 60)), ask.get("in", ""), None, meaning.names(d.ask(q)["words"], self.out) if ask.get("wide") != "0" else None)
        self._titles(got["rows"])
        return got

    def _folder(self, path):
        """One folder as it is now, with what the library knows about its files."""
        hands = self.server.hands
        try:
            top = Path(path) if hands._is_root(path) else hands.check(path)
            if not top.is_dir():
                raise moves.Refused("This folder is not there any more.")
            rows, folders = [], []
            with os.scandir(top) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if not disk.closed(e.name, e):
                                folders.append(e.name)
                        elif not e.name.startswith((".", "~$")):
                            s = e.stat()
                            rows.append({**self.server.disk._row(e.name, str(top), s.st_size, int(s.st_mtime), 0), "cloud": int(cloud.only(s))})
                    except OSError:
                        continue
        except (moves.Refused, OSError) as e:
            return self._json({"error": str(e) if isinstance(e, moves.Refused) else "This folder cannot be opened."}, 400)
        sums = {f["name"]: f for f in self.server.disk.space(str(top))["folders"]}
        root = hands._is_root(str(top))
        return self._json({"path": str(top), "up": "" if root else str(top.parent), "folders": [{"name": f, "size": sums.get(f, {}).get("size"), "n": sums.get(f, {}).get("n")} for f in sorted(folders, key=str.lower)], "files": self._titles(sorted(rows, key=lambda r: r["name"].lower()))})

    def _look_at(self, ask):
        """A small picture (side=320 or 1000) or the first words of a file, for a look without opening it. A private paper shows only that it is one."""
        try:
            p = self.server.hands.check(ask.get("path", ""))
            if not p.is_file():
                raise moves.Refused("This file is not there any more.")
            m = self._books().get(str(p)) or {}
            if m.get("private") and ask.get("sure") != "1":
                return self._json({"private": m["private"]}, 200 if not ask.get("side") else 404)
            if ask.get("side"):
                f = glance.thumb(self.out, p, int(ask["side"]) if ask["side"].isdigit() else 320)
                return self._send(200, f.read_bytes(), "image/webp", {"Cache-Control": "private, max-age=600"}) if f else self._send(404, b"{}")
            return self._json(glance.peek(p))
        except (moves.Refused, OSError) as e:
            return self._json({"error": str(e) if isinstance(e, moves.Refused) else "This file cannot be read."}, 400)

    def _files(self, d):
        """Move, rename, delete, a new folder, undo, open. The reader pressed the button; nothing here starts by itself."""
        hands, dk, do = self.server.hands, self.server.disk, d.get("do")
        try:
            if do == "move":
                e = hands.move(d["paths"], d["to"])
            elif do == "spread":
                e = hands.spread(d["pairs"])
            elif do == "rename":
                e = hands.rename(d["path"], d["name"])
            elif do == "delete":
                e = hands.delete(d["paths"])
            elif do == "folder":
                e = hands.folder(d["path"], d["name"])
            elif do == "undo":
                e = hands.undo(d["id"])
            elif do == "open":
                moves.open_file(hands.check(d["path"]))
                return self._json({"ok": True})
            elif do == "show":
                return self._reveal(hands.check(d["path"]))
            elif do == "plan":
                top = d["path"] if hands._is_root(d["path"]) else str(hands.check(d["path"]))
                return self._json({"rows": order.plan(spells.Room(self.out), top)})
            elif do == "twins":
                WORK.start(self._twins)
                return self._json(WORK.mine())
            elif do == "disk":
                if d.get("on"):
                    ok = {os.path.normcase(r) for r in disk.roots()}
                    where = [r for r in d.get("roots") or [] if isinstance(r, str) and os.path.normcase(r) in ok] or None
                    dk.start(where)
                else:
                    dk.off_switch()
                return self._json(self._disk_state())
            elif do == "folders":
                return self._more(d)
            elif do == "lost":                  # the folder of the library is not where it was
                w = self.watcher
                with opened(self.out) as db:
                    known = db.files()
                near = [p for p in w.folder.parents if p.is_dir() and len(p.parts) > 1][:1]
                return self._json({"was": str(w.folder), "rows": find_again(w.folder, known, [*disk.personal(), *near, str(Path.home())])})
            elif do == "home":
                p = Path(str(d.get("path") or "")).expanduser()
                if not p.is_absolute() or not p.is_dir():
                    raise moves.Refused(f"This folder was not found: {d.get('path')}")
                p = p.resolve()
                if len(p.parts) < 2 or any(x.lower() in disk.NEVER for x in p.parts[1:]) or p == self.out or self.out in p.parents:
                    raise moves.Refused("Choose a folder of your own files. A whole disk, Windows and programs are not read.")
                self.watcher.home(p)
                return self._json({"ok": True})
            elif do == "fewer":
                self.watcher.agreed = True
                self.watcher.wake.set()
                return self._json({"ok": True})
            elif do == "survey":
                p = Path(str(d["path"])).expanduser()
                if not p.is_absolute() or not p.is_dir():
                    raise moves.Refused(f"This folder was not found: {d['path']}")
                return self._json({**choose.survey(p, self.out), "readers": power.plan()["reading"]["jobs"], "rule": choose.of(self.out, p.resolve()) or ({"skip": [], "ends": [], "most": 0} if self.watcher and p.resolve() == self.watcher.folder.resolve() else choose.first())})
            elif do == "bring":                 # files that lie only in the cloud
                p = str(Path(str(d["path"])).expanduser().resolve())
                if p not in self._own_folders():
                    raise moves.Refused("Add this folder to the library first.")
                WORK.start(cloud.bring, self.out, p, about=Path(p).name)
                return self._json(WORK.mine())
            elif do == "missing":               # a book whose file is gone
                pid = str(d.get("id") or "")
                src = origin(self.out).get("folder", "")
                return self._json({"rows": missing.where(self.out, pid, dk, src) if d.get("look") else [], "words": missing.words(self.out, pid) if d.get("words") else [], "all": len(missing.load(self.out)), "names": bool(dk.ready)})
            elif do == "forget":
                n = missing.forget(self.out, d["ids"])
                if self.watcher:
                    self.watcher.fresh = True
                    self.watcher.seen = None
                    self.watcher.wake.set()
                return self._json({"n": n})
            elif do == "return":                # the file that was found goes back to its old folder
                x = missing.load(self.out).get(str(d["id"]))
                if not x:
                    raise moves.Refused("This book has its file again.")
                old = Path(x["file"]) if Path(x["file"]).is_absolute() else Path(origin(self.out).get("folder", "")) / x["file"]
                e = hands.move([d["path"]], str(old.parent))
            elif do == "packs":
                return self._json({"rows": [{**p, "ends": [e for e, _ in p.get("ends", [])]} for p in read_json(self.out / "packs.json", [])], "opened": read_json(self.out / "folders.json", {}).get("opened", [])})
            elif do == "rule":                  # open a folder that was taken as one thing, or leave another one out
                bundles.set_rule(self.out, str(hands.check(d["path"])), d["how"])
                if self.watcher:
                    self.watcher.seen = None
                    self.watcher.moved = self.watcher.agreed = True
                    self.watcher.wake.set()
                return self._json({"ok": True})
            elif do == "desk" and self.server.desk:
                from . import desk
                if "startup" in d:
                    desk.startup(bool(d["startup"]))
                if d.get("icon") and not desk.shortcut():
                    raise ValueError("Windows did not let the shortcut be made.")
                if d.get("browser"):            # another browser than the one of the window needs its own key
                    self.server.desk.browse()
                if d.get("quit"):
                    threading.Timer(.4, self.server.desk.quit).start()
                return self._json({"desk": self.server.desk.state()})
            else:
                return self._json({"error": "The request could not be read."}, 400)
        except moves.Refused as e:
            return self._json({"error": str(e)}, 400)
        except (KeyError, TypeError, AttributeError):
            return self._json({"error": "The request is incomplete."}, 400)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        except OSError as e:
            return self._json({"error": moves._why(e)}, 409)
        seen = set()                            # the names follow at once
        for s in e["steps"]:
            for k in ("from", "to"):
                if s.get(k):
                    seen.add(str(Path(s[k]).parent))
                    if s[k] in dk.places or os.path.normcase(s[k]) in dk.places:
                        dk.forget(s[k])
        if dk.state["on"]:
            dk.touch(*seen)
        if self.watcher:
            self.watcher.wake.set()
        return self._json(e)

    def _form(self, d):
        from . import forms
        try:
            if d.get("do") == "me":
                forms.keep(self.out, d["facts"])
                return self._json({"facts": forms.me(self.out)["facts"]})
            pid = d["id"]
            if not re.fullmatch(r"[0-9a-f]{12}", pid):
                raise ValueError("The request could not be read.")
            if d.get("do") != "fill":
                return self._json(forms.look(self.out, pid))
            room = spells.Room(self.out)
            m = room.get(pid)
            p = room.shelve(f"{m['title'][:70]}, filled in.pdf", "form", [pid], folder="Filled forms")
            n = forms.fill(self.out, pid, d["places"], p)
        except (ValueError, KeyError, TypeError) as e:
            return self._json({"error": str(e) if type(e) is ValueError else "The request could not be read."}, 400)
        if self.watcher:
            self.watcher.wake.set()
        return self._json({"n": n, "path": str(p), "name": p.name})

    def _studio(self, d):
        """Photos: a page rebuilt, a sheet of exercises, and their PDF."""
        do, out, made = d.get("do"), self.out, None
        try:
            if do == "eyes":
                self._coming("photos")
                WORK.start(eyes.fetch)
            elif do == "rebuild":
                studio.place(out, d["id"], 1)
                WORK.start(studio.rebuild, out, d["id"], d.get("page", 1), about=self._called(d["id"], d.get("page", 1)))
            elif do == "page":
                return self._json({**studio.load(out, d["id"], d.get("page", 1)), "at": WORK.find("rebuild", d["id"])})
            elif do == "keep":
                studio.keep(out, d["id"], d["page"], d["model"])
            elif do == "desk":
                return self._json(studio.to_desk(out, d["id"], int(d.get("page", 1)), d))
            elif do == "print":
                made = studio.print_pages(out, d["id"], d.get("page", 1), d.get("notes", True), d.get("clean", False))
            elif do == "task":                  # the rebuilt page as a file on the tray of the quick tasks
                p = studio.for_task(out, d["id"], d.get("page", 1), d.get("notes", True), d.get("clean", False), self.server.tray.root / "rebuilt")
                return self._json({"file": self.server.tray.point([str(p)])[0]["file"]})
            elif do == "word":
                made = studio.word(out, d["id"], int(d.get("page", 1)), d.get("notes", True))
            elif do == "suits":
                return self._json(studio.suits(out, d["id"], int(d.get("page", 1))))
            elif do == "sheets":
                return self._json({"rows": sheet.kept(out)})
            elif do == "sheet":
                return self._json(sheet.load(out, d["sid"]))
            elif do == "keepsheet":
                return self._json({"id": sheet.save(out, d["sheet"])})
            elif do == "dropsheet":
                sheet.drop(out, d["sid"])
            elif do == "gather":
                ids = [i for i in d["ids"] if studio.KEY.fullmatch(str(i))][:60]
                if not ids:
                    raise ValueError("Choose the pictures first.")
                studio._need()
                sid = d.get("sid") or sheet.save(out, {"head": d.get("head") or {}, "look": {}, "items": []})
                WORK.start(studio.gather, out, ids, sid)
                return self._json({"id": sid, "run": WORK.mine().get("run")})
            elif do == "clear":
                im = cutout.clear(cutout.opened(str(d["src"])), float(d.get("strength", .3)))
                if not im:
                    raise ValueError("Nothing would be left of this picture. Try with less strength.")
                return self._json({"src": cutout.url(im)})
            elif do == "figure":
                return self._json({"figure": geometry.propose(str(d["text"])[:8000], bool(d.get("whole")))})
            elif do == "printsheet":
                made = studio.print_sheet(out, d["sid"])
            elif do in ("answers", "versions"):
                sheet.load(out, d["sid"])
                WORK.start(sheet.fill, out, d["sid"]) if do == "answers" else WORK.start(sheet.versions, out, d["sid"], int(d.get("n") or 2), d.get("order") is not False, d.get("numbers") is not False)
            elif do == "again":
                return self._json({"item": sheet.again(out, d["sid"], d["i"], d.get("how"))})
            elif do in ("printall", "printkey"):
                files = studio.print_all(out, d["sid"]) if do == "printall" else [studio.print_key(out, d["sid"])]
                if self.watcher:
                    self.watcher.wake.set()
                return self._json({"files": [{"path": str(p), "name": p.name} for p in files]})
            elif do == "tex":
                name, raw = studio.tex(out, d["sid"])
                (out / "made").mkdir(exist_ok=True)
                (out / "made" / name).write_bytes(raw)
                return self._json({"file": name, "size": len(raw)})
            else:
                raise ValueError("The request could not be read.")
        except (ValueError, KeyError, TypeError, IndexError) as e:
            return self._json({"error": str(e) if type(e) is ValueError else "The request could not be read."}, 400)
        if made and self.watcher:
            self.watcher.wake.set()
        return self._json({"path": str(made), "name": made.name} if made else WORK.mine())

    def _spirit(self, d):
        """The spirit of the library: her mind, her sleep, and what she answers, word by word."""
        sp, do = self.server.spirit, d.get("do")
        try:
            if do == "ask":
                return self._speak(d)
            if do == "get":
                self._coming("mind")
                WORK.start(sp.fetch, str(d.get("mind")))
                return self._json(WORK.mine())
            if do == "forget":
                sp.forget(d["mind"])
            elif do == "use":
                sp.sleep()
                sp.keep(**{k: str(d.get(k) or "")[:200] for k in ("mind", "ollama")}, own="", cloud="")
            elif do == "key":                   # a mind behind a key of the reader
                minds.add(self.out, sp, str(d.get("place")), d.get("key"), d.get("url") or "")
            elif do == "place":                 # which place, which of its models
                p = sp.settings().get("places") or {}
                k = str(d.get("place"))
                if k not in p or d.get("model") and d["model"] not in (p[k].get("models") or []):
                    raise ValueError("This mind is unknown.")
                sp.sleep()
                if "model" in d or "see" in d:
                    if d.get("see") not in (None, "books", "words", "off"):
                        raise ValueError("The request could not be read.")
                    sp.keep(places={**p, k: {**p[k], **({"model": str(d["model"] or "")} if "model" in d else {}), **({"see": d["see"]} if d.get("see") else {})}})
                else:                           # this one first; the others stand behind it
                    sp.keep(cloud=k, mine=True, order=[k, *(x for x in sp.settings().get("order") or [] if x != k)])
            elif do == "switch":
                sp.keep(switch=bool(d.get("on")))
            elif do == "again":                 # the reader wants a full one to be tried now
                minds._forget(sp, str(d.get("place")))
            elif do == "clear":
                talk.clear(self.out)
            elif do == "said":
                m = talk.load(self.out)
                return self._json({"rows": m["rows"], "gist": m["gist"]})
            elif do == "unkey":
                minds.drop(self.out, sp, str(d.get("place")))
            elif do == "wake":
                sp.wake()
            elif do == "sleep":
                sp.sleep()
            elif do == "name":
                sp.keep(name=str(d["name"]).strip()[:24])
            elif do == "fix":
                sp.wake()
                return self._json({"text": spirit.correct(sp, str(d["text"]))})
            else:
                raise ValueError("The request could not be read.")
        except (ValueError, KeyError, StopIteration) as e:
            return self._json({"error": str(e) if type(e) is ValueError else "The request could not be read."}, 400)
        return self._json(sp.about(True))

    def _speak(self, d):
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        self.close_connection = True

        def put(row):
            self.wfile.write(json.dumps(row, ensure_ascii=False).encode() + b"\n")
            self.wfile.flush()
        try:
            if spirit.understand(str(d.get("text") or "")) is None or self.server.spirit.choice() and self.server.spirit.state == "asleep":
                put({"act": "waking"})
            for row in spirit.respond(self.server.spirit, self.out, d):
                put(row)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except ValueError as e:
            put({"error": str(e)})
        except Exception as e:
            faults.caught("server")
            put({"error": f"She stumbled ({type(e).__name__}). Ask again."})
        put({"end": True})
        if spirit_ := self.server.spirit:
            threading.Thread(target=talk.shorten, args=(self.out, spirit_), daemon=True).start()

    def _twins(self, step):
        rows = self.server.disk.twins(step)
        write_json(self.out / "twins.json", {"at": int(time.time()), "rows": rows[:1500]})
        n = sum(g["size"] * (len(g["paths"]) - 1) for g in rows)
        return f"{len(rows)} groups of equal files, {n // 1_000_000:,} MB could be freed."

    def _more(self, d):
        """Folders the library reads beside the main one."""
        if not self.watcher:
            raise moves.Refused("Start the library with its folder first.")
        now, want = other_folders(self.out), []
        for f in d["more"]:
            p = Path(str(f)).expanduser()
            if not p.is_absolute() or not p.is_dir():
                raise moves.Refused(f"This folder was not found: {f}")
            p = p.resolve()
            low = [x.lower() for x in p.parts[1:]]
            if len(p.parts) < 2 or any(x in disk.NEVER for x in low) or p == self.out or self.out in p.parents:
                raise moves.Refused("Choose a folder of your own files. A whole disk, Windows and programs are not read.")
            want.append(str(p))
        want = [p for p in dict.fromkeys(want) if not any(Path(o) in Path(p).parents for o in want)]
        if isinstance(d.get("only"), dict):     # what the reader wants from each folder, said before it is read
            for f, rule in d["only"].items():
                f = str(Path(f).expanduser().resolve())
                if f in want or f == str(self.watcher.folder):
                    choose.keep(self.out, f, rule)
        if want != now or d.get("only"):
            self.watcher.folders(want)
        return self._json({**self._disk_state(), "library": [str(self.watcher.folder), *want]})

    def _reveal(self, p):
        try:
            if sys.platform == "win32":
                subprocess.Popen(f'explorer /select,"{p}"')
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", str(p)])
            else:
                subprocess.Popen(["xdg-open", str(p.parent)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return self._json({"error": f"The folder could not be opened. The file is here: {p}"}, 500)
        return self._json({"ok": True})

    def _found_by(self, pid):
        """The search learns what the reader changed about a book. While new files go into the library, the search waits for them for some seconds: the reader does not."""
        def write():
            try:
                with _LATER, Index(self.out) as ix:
                    ix.again(pid, read_json(self.user, {}).get(pid, {}), fixes.spoken(self.out).get(pid, ""))
            except Exception:                   # the next time the library is written it is made good
                faults.caught("search card")
        t = threading.Thread(target=write, daemon=True)
        t.start()
        t.join(.3)

    def _piece(self, d):
        """The workbench: borders, cells, words and equations of one piece of a page."""
        pid, do = str(d.get("id")), d.get("do")
        if not re.fullmatch(r"[0-9a-f]{12}", pid) or not (self.out / "papers" / pid / "meta.json").exists():
            return self._json({"error": "This file is no longer in the library."}, 404)
        name = d.get("key")
        if name is not None and not isinstance(name, str):
            return self._json({"error": "The request could not be read."}, 400)
        try:
            with LOCK:
                if do == "save":
                    r = fixes.save(self.out, pid, name, d["change"])
                elif do == "forget":
                    r = fixes.forget(self.out, pid, name)
                elif do == "cells":
                    return self._json(fixes.read(self.out, pid, d["page"], d["box"], d.get("cols"), self._lang()))
                elif do == "words":
                    return self._json({"text": fixes.words(self.out, pid, d["page"], d["box"], int(d.get("turn") or 0))})
                elif do == "alike":
                    return self._json({"files": fixes.alike(self.out, pid, name, spells.Room(self.out).all)})
                elif do == "spread":
                    return self._json({"done": fixes.copy_to(self.out, pid, name, d["to"]), "fixed": fixes.everything(self.out)})
                elif do == "same":
                    return self._json({"found": self._same(pid, d)})
                elif do == "excel":
                    return self._json({"file": sheets.workbook(self.out, pid, d)})
                elif do == "latex":
                    return self._json(formulas.read(self.out, pid, d["page"], d["box"]))
                else:
                    return self._json({"error": "The request could not be read."}, 400)
            self._found_by(pid)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        except (KeyError, TypeError):
            return self._json({"error": "The request is incomplete."}, 400)
        except Exception as e:
            faults.caught("server")
            return self._json({"error": f"It could not be done ({type(e).__name__}). Your files are unchanged."}, 500)
        return self._json(r)

    def _lang(self):
        return origin(self.out).get("settings", {}).get("lang") or "eng+fra"

    def _same(self, pid, d):
        from PIL import Image

        from .looks import look, same
        room = spells.Room(self.out)
        n = d.get("index")
        if d.get("box"):
            f = fixes.cut(self.out, pid, fixes.cut_name(d["page"], d["box"]))
            if not f:
                raise ValueError("The picture could not be cut.")
            with Image.open(f) as im:
                mine = look(im)
        else:
            m = room.get(pid)
            mine = m["items"][n].get("look") if isinstance(n, int) and n < len(m["items"]) else m.get("sign")
        if not mine:
            raise ValueError("This picture has no fingerprint yet.")
        return [x for x in same(mine, room.all, (pid, n if isinstance(n, int) else None)) if not room.of[x[0]].get("private")]

    def _keep(self, d):
        try:
            if d.get("do") == "tidy":
                keeper._target(spells.Room(self.out), d.get("path"))
                WORK.start(keeper.tidy, self.out, d.get("path"))
            elif d.get("do") == "backup":
                keeper._target(spells.Room(self.out), d.get("path"))
                WORK.start(keeper.backup, self.out, d.get("path"))
            elif d.get("do") == "check":
                WORK.start(keeper.check, self.out)
            else:
                return self._json({"error": "The request could not be read."}, 400)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        return self._json(WORK.mine())

    # ------------------------------------------------------------ the quick panel

    def _quick_state(self):
        from .write import FORMATS
        t = self.server.tray
        from . import tongues
        sp, get = self.server.spirit, self.server.getter
        size = ready._part("tongue", {}, sp)
        mind = sp.choice()
        inter = {"here": size[0] == "ok", "can": size[0] != "no", "size": size[1], "wait": "tongue" in get.wants(), "at": get.at if get.now == "tongue" else None, "say": (get.said.get("tongue") or [1, ""])[1], "mind": mind and mind["name"], "far": bool(mind and mind["how"] == "key"), "tried": tongues.tried(self.out), "work": self.server.study.state}
        return {"translator": inter, "jobs": t.jobs(), "recipes": t.recipes(), "ready": tray.READY, "eyes": eyes.ready(), "formats": {k: v[1] for k, v in FORMATS.items()}, "menu": self.server.desk.menu() if self.server.desk else None, "key": self.server.desk.key if self.server.desk else ""}

    def _quick_take(self):
        """A file for the panel only. It does not enter the library."""
        name, size = clean_file_name(urllib.parse.unquote(self.headers.get("X-Name") or ""))[-150:], int(self.headers.get("Content-Length") or 0)
        if not name or not 0 < size <= MAX_FILE:
            self.close_connection = True
            return self._json({"error": f"{name or 'This file'} is empty or too large."}, 400)
        try:
            return self._json(self.server.tray.take(name, size, self.rfile))
        except OSError:
            self.close_connection = True
            return self._json({"error": f"{name} could not be taken."}, 500)

    def _quick(self, d):
        t, do = self.server.tray, d.get("do")
        try:
            if do == "start":
                return self._json(t.start(d.get("inputs"), d.get("steps"), d.get("name") or ""))
            if do == "about":
                return self._json({"files": [t.about({"file": str(i)}) for i in list(d.get("files") or [])[:tray.MOST]]})
            if do == "point":
                return self._json({"files": t.point(moves._list(d.get("paths")))})
            if do in ("stop", "drop"):
                getattr(t, do)(str(d.get("id")))
                return self._json({"jobs": t.jobs()})
            if do == "trial":                    # how well do they translate? With sentences of our own, never with a file of the reader
                from . import tongues
                self.server.study.start(tongues.trial, self.out, "mind" if d.get("by") == "mind" else "tongue")
                return self._json({"ok": True})
            if do in ("keep", "forget"):
                return self._json({"recipes": t.keep(d.get("name"), d.get("steps")) if do == "keep" else t.forget(str(d.get("id")))})
            if do == "menu":
                if not self.server.desk:
                    raise ValueError("The right-click menu needs the Papershelf program on Windows.")
                return self._json({"menu": self.server.desk.menu(bool(d.get("on")))})
            p = t.result(str(d.get("id")), d.get("item"), d.get("k")) if do != "folder" else None
            if do == "open":
                moves.open_file(p)
                return self._json({"ok": True})
            if do == "show":
                return self._reveal(p)
            if do == "folder":
                t.job(str(d.get("id")))
                return self._reveal(t.root / "jobs" / str(d["id"]) / "files")
            if do == "text":
                if p.stat().st_size > 3_000_000 or p.suffix.lower() not in (".txt", ".md", ".json", ".bib", ".ris", ".csv", ".tex", ".html", ".jsonl"):
                    raise ValueError("This file is too large to copy as text.")
                return self._json({"text": p.read_text(encoding="utf-8-sig")})
            if do == "again":                   # a result becomes the next file on the tray
                return self._json({"files": t.point([str(p)])})
            if do == "shelve":
                if not self.watcher or not self.watcher.folder.is_dir():
                    raise ValueError("Your folder was not found, so the file has no place to go.")
                to = spells.fresh(self.watcher.folder / "Made with Papershelf", p.name)
                shutil.copyfile(p, to)
                self.watcher.wake.set()
                return self._json({"say": f"{to.name} is in your folder, in “Made with Papershelf”. It comes on the shelves in a moment."})
        except (ValueError, moves.Refused) as e:
            return self._json({"error": str(e)}, 400)
        return self._json({"error": "This request is unknown."}, 400)

    def _aide(self, d):
        do = d.get("do")
        if do == "used":
            aide.used(self.out, str(d.get("what")))
        elif do == "said":
            aide.said(self.out, str(d["key"]), d.get("row") if isinstance(d.get("row"), dict) else None)
        elif do == "away":
            aide.away(self.out, str(d["key"]), int(d.get("days") or 0))
        elif do == "set":
            aide.settings(self.out, d.get("change") or {})
        elif do == "forget":
            aide.forget(self.out)
        else:
            raise ValueError("The request could not be read.")
        return self._json(aide.brief(self.out, self.server.disk.state["on"]) if d.get("full") else {"ok": True})

    def _remind(self, d):
        do = d.get("do")
        try:
            if do == "add":
                remind.add(self.out, d.get("say"), d.get("at"), d.get("book") or "", d.get("again") or "", d.get("id") or "")
            elif do == "read":                  # a sentence, understood but not kept
                return self._json(remind.understand("remind me " + str(d.get("text"))) if not remind.ASK.match(remind.fold(str(d.get("text")))) else remind.understand(str(d.get("text"))))
            elif do == "done":
                remind.done(self.out, str(d["id"]), str(d.get("later") or ""))
            elif do == "drop":
                remind.drop(self.out, str(d["id"]))
            elif do == "never":
                remind.never(self.out, str(d["key"]))
            elif do == "set":
                remind.settings(self.out, d.get("change") or {})
            elif do == "test":
                self.server.bell.tell({"title": "Papershelf", "text": "This is how a reminder looks.", "go": "reminders"})
            else:
                raise ValueError("The request could not be read.")
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        return self._json(remind.state(self.out))

    def _calendar(self):
        facts = remind._script(self.out, "facts.js").get("of") or {}
        papers = {p["id"]: p for p in remind._script(self.out, "library.js").get("papers", [])}
        r = remind.state(self.out)
        return {"events": agenda.load(self.out)["events"], "reminders": r["list"], "files": r["dates"], "waiting": agenda.waiting(self.out, facts, papers), "set": r["set"]}

    def _dates(self, d):
        do, n, gone = d.get("do"), 0, []
        try:
            if do == "add":
                n = agenda.add(self.out, [e for e in d.get("events") or [] if isinstance(e, dict)])
                if d.get("book"):
                    agenda.answer(self.out, str(d["book"])[:12], "marked")
            elif do == "change":
                agenda.change(self.out, str(d.get("id")), d.get("event") or {})
            elif do == "drop":
                gone = agenda.drop(self.out, {str(i) for i in d.get("ids") or []}, str(d.get("book") or ""))
            elif do == "back":
                agenda.back(self.out, [e for e in d.get("events") or [] if isinstance(e, dict)])
            elif do == "undo":                  # what a mail had changed
                from . import appoint
                appoint.back(self.out, str(d.get("id")))
            elif do == "no":
                agenda.answer(self.out, str(d.get("book"))[:12], "no")
            elif do == "name":
                from . import forms
                forms.keep(self.out, {"name": d.get("name") or ""})
            else:
                raise ValueError("The request could not be read.")
        except (ValueError, TypeError, AttributeError) as e:
            return self._json({"error": str(e) if type(e) is ValueError else "The request could not be read."}, 400)
        return self._json({**self._calendar(), "n": n, "gone": gone})

    def _templates(self, d):
        do = d.get("do")
        try:
            if do == "show":
                return self._json(letters.show(self.out, d))
            if do == "make":
                if not self.watcher:
                    raise ValueError("Start the library with its folder first.")
                p = letters.make(spells.Room(self.out), d, str(d.get("to")))
                self.watcher.wake.set()
                return self._json({"name": p.name, "path": str(p)})
            if do == "keep":
                return self._json(letters.keep(self.out, d))
            if do == "drop":
                letters.drop(self.out, str(d["id"]))
                return self._json(letters.everything(self.out))
            if do == "from":
                return self._json(letters.from_book(spells.Room(self.out), str(d["book"])))
            if do == "sheet":
                return self._json({"id": letters.new_sheet(self.out, str(d["id"]))})
            if do == "keepsheet":
                return self._json(letters.keep_sheet(self.out, str(d["id"]), str(d.get("title") or "")))
            raise ValueError("The request could not be read.")
        except ValueError as e:
            return self._json({"error": str(e)}, 400)

    def _share(self, d):
        """The files of some books, or files the reader just made, handed to another program or to the reader's phone."""
        try:
            files, title = [], ""
            for i in (d.get("books") or [])[:50]:
                m = spells.Room(self.out).get(str(i))
                if m.get("private") and not d.get("sure"):
                    return self._json({"ask": m["private"] if isinstance(m["private"], str) else "It holds private details."}, 200)
                p = original(self.out, str(i)) if d.get("as") != "pdf" else paper_file(self.out, str(i))
                if not p:
                    raise ValueError("The file of this book was not found.")
                files.append(Path(p))
                title = title or m["title"]
            for f in (d.get("paths") or [])[:50]:
                files.append(self.server.hands.check(str(f)))
            for x in (d.get("results") or [])[:50]:
                files.append(self.server.tray.result(str(x["job"]), x["item"], x["k"]))
            title = str(d.get("title") or title or (files[0].stem if files else ""))
            if d.get("how") == "phone":
                name = self.server.phones.give(files, str(d.get("phone") or ""))
                return self._json({"say": f"Open Papershelf on {name}: the file waits there until tomorrow.", "copied": True})
            return self._json(share.give(files, str(d.get("how")), title))
        except moves.Refused as e:
            return self._json({"error": str(e)}, 400)
        except (KeyError, TypeError):
            return self._json({"error": "The request is incomplete."}, 400)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)

    def _paper(self, d) -> tuple[Path, str]:
        """The file that is meant: one that was just brought, or a book."""
        if d.get("book"):
            room = spells.Room(self.out)
            m = room.open(str(d["book"]))
            p = room.folder / m["file"] if not m.get("inside") else None
        else:
            p = self.server.tray.path(str(d.get("file")))
        if not p or not p.is_file():
            raise ValueError("A file is no longer there. Add it again.")
        return p, p.name

    def _pen(self, d):
        """The writing desk: mistakes and proposals, texts, citations, files."""
        do, out = d.get("do"), self.out
        try:
            if do == "check":
                rows = d.get("rows")
                if not isinstance(rows, list) or len(rows) > 3000:
                    raise ValueError("The request could not be read.")
                return self._json({"rows": pen.check(out, rows, lambda w: pen.terms(out, w), online=d.get("online") is not False)})
            if do == "whole":
                return self._json({"rows": pen.whole(str(d.get("text") or "")[:600_000])})
            if do == "save":
                return self._json(drafts.save(out, d))
            if do == "load":
                return self._json(drafts.load(out, str(d.get("id"))))
            if do == "past":
                return self._json({"rows": drafts.past(out, str(d.get("id")))})
            if do == "drop":
                drafts.drop(out, str(d.get("id")))
                return self._json({"texts": drafts.everything(out)})
            if do == "show":
                return self._json(drafts.show({**drafts.load(out, str(d["id"])), **{k: d[k] for k in ("text", "style", "lang", "title") if k in d}}, out))
            if do == "works":
                return self._json({"rows": drafts.works(out, remind._script(out, "library.js").get("papers", []), str(d.get("q") or "")[:200])})
            if do == "bib":
                return self._json({"rows": drafts.from_bib(str(d.get("text") or ""))})
            if do == "complete":                # journal, volume and pages as they are registered; only the number is sent
                got = {}
                for k, r in [x for x in (d["refs"].items() if isinstance(d.get("refs"), dict) else ()) if isinstance(x[1], dict)][:30]:
                    try:
                        w = scholar.one(out, str(r.get("doi") or ""), str(r.get("arxiv") or "") if not r.get("doi") else "")
                    except scholar.Away:
                        return self._json({"rows": got, "away": True})
                    if w:
                        got[k] = {**scholar.entry(w, k), "book": r.get("book", "")}
                return self._json({"rows": got})
            if do == "begin":
                p, name = self._paper(d)
                t = drafts.begin(spells.Room(out), path=p, name=name)
                return self._json(drafts.save(out, t))
            if do == "make":
                room = spells.Room(out)
                p = drafts.make(room, drafts.load(out, str(d.get("id"))), str(d.get("to")), own=bool(d.get("take")))
                if self.watcher and not d.get("take"):
                    self.watcher.wake.set()
                return self._json({"file": p.name, "take": bool(d.get("take"))})
            if do == "word":
                p, name = self._paper(d)
                return self._json({"name": name, "rows": pen.word_read(p)})
            if do == "wordsave":
                p, name = self._paper(d)
                room = spells.Room(out)
                to = f"{Path(name).stem} ({'corrections' if d.get('tracked') else 'corrected'}).docx"
                q = room.take(to) if d.get("take") else room.shelve(to, "text", [], folder="My texts")
                q.parent.mkdir(parents=True, exist_ok=True)
                n = pen.word_write(p, q, [e for e in d.get("edits") or [] if isinstance(e, dict)], bool(d.get("tracked")))
                if self.watcher and not d.get("take"):
                    self.watcher.wake.set()
                return self._json({"file": q.name, "n": n, "take": bool(d.get("take"))})
            if do == "words":                   # words that are right, whatever a checker says
                s = pen.state(out)["words"]
                pen.keep(out, words=[*s, *[str(w) for w in d.get("add") or []]] if d.get("add") else [w for w in s if w not in (d.get("gone") or [])])
            elif do == "set":
                pen.keep(out, **{k: bool(d[k]) for k in ("online", "live") if k in d}, **{k: str(d[k] or "")[:200] for k in ("server", "dialect") if k in d})
            elif do == "get":
                self._coming("pen")
                self.server.study.start(pen.fetch, [str(x) for x in d.get("langs") or ["en", "fr", "ar"]])
            elif do == "help":
                self.server.spirit.wake()
                return self._json({"text": drafts.help_with(self.server.spirit, str(d.get("text") or ""), str(d.get("how")), str(d.get("lang") or ""))})
            elif do == "deep":                  # the mind looks for what rules do not see
                self.server.spirit.wake()
                rows = []
                for r in (d.get("rows") or [])[:60]:
                    t = str(r.get("t") or "")
                    rows.append({"issues": pen.between(t, spirit.correct(self.server.spirit, t)) if len(t) > 3 else []})
                return self._json({"rows": rows})
            else:
                raise ValueError("The request could not be read.")
        except (KeyError, TypeError):
            return self._json({"error": "The request is incomplete."}, 400)
        except (ValueError, OSError) as e:
            return self._json({"error": str(e) if isinstance(e, ValueError) else "The file could not be written. It may be open in another program."}, 400)
        return self._json(pen.about(out))

    def _code(self, d):
        """Notebooks and the code that runs in them. A Python of the computer is only used when the reader switched it on."""
        do, out, room = d.get("do"), self.out, self.server.lab
        try:
            if do == "save":
                return self._json(lab.save(out, d))
            if do == "load":
                return self._json({**lab.load(out, str(d.get("id"))), "show": (Path(__file__).parent / "lab_show.py").read_text(encoding="utf-8")})
            if do == "drop":
                room.stop(str(d.get("id")))
                lab.drop(out, str(d.get("id")))
                return self._json({"books": lab.everything(out)})
            if do == "begin":
                p, name = self._paper(d)
                return self._json(lab.save(out, {**lab.begin(p, name), "from": name, "strange": True}))
            if do == "scan":
                return self._json({"rows": [lab.scan(str(c)[:400_000]) for c in (d.get("codes") or [])[:1000]]})
            if do == "words":
                from . import parts, write
                x = parts.Doc()
                parts.from_markdown(x, str(d.get("text") or "")[:200_000])
                return self._json({"page": write.html_body(x, lambda n: "")[0]})
            if do == "set":
                k = {}
                if "own" in d:
                    k["own"] = bool(d["own"])
                    if not k["own"]:
                        room.close()
                if d.get("where") in ("room", "own"):
                    k["where"] = d["where"]
                if "exe" in d:
                    if not any(p["exe"] == d["exe"] for p in lab.pythons(out)):
                        raise ValueError("This Python was not found.")
                    k["exe"] = str(d["exe"])
                lab.keep(out, **k)
                return self._json({**lab.state(out), "pythons": lab.pythons(out) if lab.state(out)["own"] else []})
            if do == "pythons":
                extra = str(d.get("path") or "").strip().strip('"')
                rows = lab.pythons(out, True, extra)
                if extra and not any(Path(p["exe"]).resolve() == Path(extra).resolve() for p in rows):
                    raise ValueError("No Python answers there. Give the whole path of python.exe.")
                return self._json({"pythons": rows})
            if do == "bring":
                self._coming("room")
                self.server.study.start(lab.bring, [str(x) for x in d.get("names") or []])
                return self._json({"work": self.server.study.state})
            if do in ("run", "pip"):
                s = lab.state(out)
                rows = lab.pythons(out)
                exe = s["exe"] if any(p["exe"] == s["exe"] for p in rows) else rows[0]["exe"] if rows else ""
                if not s["own"] or not exe:
                    raise ValueError("Running with a Python of this computer is switched off.")
                if do == "pip":
                    self.server.study.start(lab.install, exe, [lab.PIP.get(str(n), str(n)) for n in d.get("names") or []])
                    return self._json({"work": self.server.study.state})
                return self._json({"n": room.kernel(str(d["id"]), exe).run(str(d["code"])[:lab.MOST], int(d.get("n") or 1))})
            if do == "news":
                k = room.kernels.get(str(d.get("id")))
                return self._json(k.news(int(d.get("after") or 0)) if k else {"rows": [{"done": True, "took": 0, "files": [], "gone": True}], "at": 0, "busy": False})
            if do == "stop":
                room.stop(str(d.get("id")))
                return self._json({"ok": True})
            if do == "give":                    # a copy of a file goes into the folder of the notebook
                p, name = self._paper(d)
                to = room.folder(str(d["id"])) / clean_file_name(name)
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, to)
                return self._json({"name": to.name})
            if do == "keepfile":
                p = room.file(str(d["id"]), str(d["name"]))
                if not self.watcher or not self.watcher.folder.is_dir():
                    raise ValueError("Your folder was not found, so the file has no place to go.")
                to = spells.fresh(self.watcher.folder / "My code", p.name)
                shutil.copyfile(p, to)
                self.watcher.wake.set()
                return self._json({"file": to.name})
            if do == "make":
                b = lab.load(out, str(d["id"]))
                p = lab.make(spells.Room(out), b, d.get("outs") if isinstance(d.get("outs"), list) else [], str(d.get("to")), d.get("code") is not False, own=bool(d.get("take")))
                if self.watcher and not d.get("take"):
                    self.watcher.wake.set()
                return self._json({"file": p.name})
            if do == "colab":
                b = lab.load(out, str(d["id"]))
                return self._json({"go": hubs.gist(out, b["title"] or "Notebook", re.sub(r"[^\w-]+", "-", b["title"] or "notebook").strip("-")[:60] + ".ipynb", lab.ipynb(b, []))})
            if do == "mind":
                self.server.spirit.wake()
                return self._json({"text": lab.help_with(self.server.spirit, str(d.get("how")), str(d.get("code") or ""), str(d.get("more") or ""), str(d.get("lang") or "en"))})
            raise ValueError("The request could not be read.")
        except (KeyError, TypeError):
            return self._json({"error": "The request is incomplete."}, 400)
        except (ValueError, OSError) as e:
            return self._json({"error": str(e) if isinstance(e, ValueError) else "The file could not be written. It may be open in another program."}, 400)

    def _coming(self, part: str):
        """Two downloads of one part would spoil each other."""
        if part in self.server.getter.wants():
            raise ValueError("This is already on its way. “Is everything ready?” shows how far it is.")

    def _hub(self, d):
        """GitHub and Hugging Face, asked when the reader asks."""
        do, out, name = d.get("do"), self.out, str(d.get("name") or "")
        folder = self.watcher.folder if self.watcher else None
        try:
            if do == "repos":
                return self._json(hubs.repos(out, str(d.get("text") or ""), str(d.get("order") or ""), str(d.get("lang") or "")))
            if do == "repo":
                hubs.seen(out, name)
                return self._json(hubs.repo(out, name))
            if do == "peek":
                return self._json({"text": hubs.peek(name, str(d.get("branch")), str(d.get("path")))})
            if do == "open":                    # a notebook or a script of a repository, in a notebook here
                path = str(d.get("path"))
                with tempfile.TemporaryDirectory() as t:
                    f = Path(t) / ("x" + Path(path).suffix.lower())
                    f.write_text(hubs.peek(name, str(d.get("branch")), path), encoding="utf-8")
                    return self._json(lab.save(out, {**lab.begin(f, Path(path).name), "from": f"github.com/{name}", "strange": True}))
            if do == "hub":
                return self._json(hubs.hub(out, str(d.get("kind")), str(d.get("text") or ""), str(d.get("order") or ""), str(d.get("lang") or "")))
            if do == "card":
                return self._json(hubs.card(out, str(d.get("kind")), name))
            if do == "splits":
                return self._json({"rows": hubs.splits(out, name)})
            if do == "rows":
                return self._json(hubs.rows(out, name, str(d.get("config")), str(d.get("split")), int(d.get("at") or 0), 25))
            if do == "paper":
                return self._json(hubs.of_paper(out, str(d.get("title") or ""), str(d.get("arxiv") or ""), _said(out, str(d.get("id") or ""))))
            if do == "follow":
                hubs.follow(out, name, d.get("on") is not False)
                return self._json({"repos": hubs.state(out)["repos"]})
            if do == "key":
                return self._json({"who": hubs.key(out, str(d.get("key") or ""))})
            if do in ("take", "takerows"):
                if not folder:
                    raise ValueError("Start the library with its folder first.")
                if do == "take":
                    self.server.study.start(_brought, self.watcher, hubs.take_repo, out, folder, name, str(d.get("branch") or "main"), str(d.get("path") or ""))
                else:
                    self.server.study.start(_brought, self.watcher, hubs.take_rows, out, folder, name, str(d.get("config")), str(d.get("split")), int(d.get("n") or 500))
                return self._json({"work": self.server.study.state})
            if do == "takemind":
                self.server.study.start(hubs.take_mind, out, self.server.spirit, name, str(d.get("path")))
                return self._json({"work": self.server.study.state})
            raise ValueError("The request could not be read.")
        except LookupError:
            return self._json({"error": "Nothing was found there."}, 400)
        except (KeyError, TypeError):
            return self._json({"error": "The request is incomplete."}, 400)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)

    def _mail(self, d):
        """The mail of the reader. It is only read: nothing here can send, move or delete a mail over there."""
        do, out, p = d.get("do"), self.out, self.server.post
        folder = self.watcher.folder if self.watcher else None
        try:
            if do == "list":
                return self._json({**post.listing(out, str(d.get("kind") or ""), str(d.get("acc") or ""), str(d.get("q") or "")[:200], str(d.get("addr") or ""), int(d.get("before") or 0)), "wait": len([f for f in post.files(out) if f["state"] == "ask"]), "todo": len(post.hints(out)) + len(post.waiting(out)["me"])})
            if do == "one":
                m = post.one(out, int(d["id"]))
                return self._json({**m, "folk": folk.beside(out, m["id"], m["addr"]) if m["kind"] != "doubt" else []})
            if do == "todo":
                return self._json({"hints": post.hints(out), **post.waiting(out)})
            if do == "files":
                return self._json({"rows": post.files(out)})
            if do == "people":
                return self._json({"rows": post.people(out), "senders": post.senders(out)})
            if do == "add":
                a = post.add(out, d.get("address"), d.get("key"), d.get("host") or "", int(d.get("port") or 0))
                p.wake.set()
                return self._json({**p.about(), "added": a["id"]})
            if do in ("pause", "go"):
                post.change(out, str(d["id"]), paused=do == "pause", last=0)
                p.wake.set()
            elif do == "remove":
                p.leave(str(d["id"]), bool(d.get("forget")))
                if d.get("forget"):
                    folk.forget_account(out, str(d["id"]))
            elif do == "now":
                p.now()
            elif do == "set":
                post.settings(out, d.get("change") or {})
                p.now()
            elif do == "teach":
                post.teach(out, int(d["id"]), str(d.get("kind") or ""), bool(d.get("whole")))
                folk.once_more(out, [int(d["id"])])
                return self._json(post.one(out, int(d["id"])))
            elif do == "trust":
                ids = post.trust(out, str(d["addr"]), d.get("on") is not False)
                if ids and folder:
                    self.server.study.start(post.fetch, out, folder, ids)
                return self._json({"files": len(ids), "work": self.server.study.state})
            elif do == "take":
                if not folder:
                    raise ValueError("Start the library with its folder first.")
                self.server.study.start(_mail_files, out, folder, [int(i) for i in (d.get("ids") or [])[:50]])
                return self._json({"work": self.server.study.state})
            elif do == "handed":                # what students sent in, exam by exam
                from . import handed
                all_ = handed.groups(out)[:30]
                return self._json({"rolls": handed.rolls(out, all_), "rows": [{**g, "who": [{**p, "notes": [[*n, handed.told(n)] for n in p["notes"]]} for p in g["who"]]} for g in all_]})
            elif do == "gather":
                if not folder:
                    raise ValueError("Start the library with its folder first.")
                self.server.study.start(_handed, out, folder, str(d["key"]))
                return self._json({"work": self.server.study.state})
            elif do == "leave":                 # a file that is not wanted
                with post.store(out) as db:
                    db.executemany("UPDATE att SET state='left' WHERE id=? AND state IN ('ask','bad','here')", [(int(i),) for i in (d.get("ids") or [])[:200]])
            elif do == "hint":
                h = post.settle(out, int(d["id"]), "taken" if d.get("yes") else "left")
                if h and d.get("yes"):
                    r = remind.add(out, (h["say"] if h["meet"] or len(h["say"]) > 25 else f"{h['subj']}: {h['say']}")[:180] + (f" ({h['who']})" if h["who"] else ""), str(d.get("at") or post.when(h)))
                    return self._json({"reminder": r})
            elif do == "book":
                if not folder:
                    raise ValueError("Start the library with its folder first.")
                return self._json({"file": post.book(out, folder, int(d["id"]))})
            elif do == "drop":
                post.drop(out, int(d["id"]))
            else:
                raise ValueError("The request could not be read.")
        except (KeyError, TypeError):
            return self._json({"error": "The request is incomplete."}, 400)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        return self._json(p.about())

    def _desk(self):
        """What the reader follows, keeps and has checked, without asking anybody."""
        s, done = scholar.state(self.out), []
        for f in sorted((self.out / "scholar").glob("check-*.json"), key=lambda f: -f.stat().st_mtime)[:40]:
            c = read_json(f, {})
            if c.get("about"):
                done.append({**c["about"], "on": c["on"], "count": c["count"], "sus": c.get("sus") or {}})
        return {**s, "follow": [{k: v for k, v in f.items() if k != "seen"} for f in s["follow"]], "checked": done, "begun": [{**b["about"], "n": b["n"], "of": b["of"], "going": b["going"]} for b in scholar.begun(self.out)], "key": locker.about(self.out).get("openalex"), "work": self.server.study.state, "pasted": "0" * 12, "auto": careful.state(self.out)["auto"]}

    def _research(self, d):
        """Papers of the world outside. Only words, numbers and titles are sent, and only when the reader asks."""
        do, out, study = d.get("do"), self.out, self.server.study
        try:
            if do == "search":
                r = scholar.search(out, d.get("text"), d.get("sources") or ("crossref", "arxiv", "dblp"), int(d.get("since") or 0), d.get("order") or "fit", d["person"] if isinstance(d.get("person"), bool) else None)
                return self._json(r)
            if do == "one":
                r = scholar.one(out, d.get("doi") or "", d.get("arxiv") or "")
                return self._json({"row": scholar.mark(out, [r])[0] if r else None})
            if do == "by":                      # everything of one profile
                return self._json(scholar.by(out, str(d.get("name") or ""), str(d.get("who") or ""), int(d.get("since") or 0)))
            if do == "around":
                return self._json(scholar.around(out, d.get("doi") or "", d.get("arxiv") or "", d.get("title") or "", d.get("what") or "citing"))
            if do == "check":                   # the references of a book, or a list that was pasted
                pid = str(d.get("book") or "")
                if d.get("go"):                 # one that was stopped, from where it was
                    b = next((b for b in scholar.begun(out) if b["about"]["id"] == d["go"]), None)
                    if not b:
                        raise ValueError("The request could not be read.")
                    rows, about = b["rows"], b["about"]
                elif pid:
                    m = spells.Room(out).get(pid)
                    from . import cite
                    p = original(out, pid)
                    rows = cite.read_bib(p.read_text(encoding="utf-8", errors="replace")) if p and p.suffix.lower() in (".bib", ".ris") else read_json(out / "papers" / pid / "refs.json", [])
                    about = {"id": pid, "title": m["title"], "book": pid}
                else:
                    rows, about = scholar.read_list(d.get("text")), {"id": "0" * 12, "title": "", "book": ""}
                if not rows:
                    raise ValueError("No references were found in it.")
                study.start(careful.study, out, rows, scholar.place(out, about["id"]), about, about=about["title"])
            elif do == "careful":
                careful.auto(out, d.get("on") is True)
            elif do == "bib":
                from . import cite
                if d.get("check"):
                    rows = scholar.mended(read_json(scholar.place(out, d["check"]), {"rows": []}))
                else:
                    rows = [scholar.entry(w) for w in d.get("rows") or [] if isinstance(w, dict) and isinstance(w.get("title"), str) and isinstance(w.get("authors"), list)][:1000]
                return self._json({"text": (cite.ris if d.get("as") == "ris" else cite.bibtex)(rows)})
            elif do == "keep":
                scholar.keep(out, d["row"], d.get("on") is not False)
            elif do == "follow":
                i = scholar.follow(out, d.get("text"), d.get("source") or "arxiv")["follow"][-1]["id"]
                scholar.ask(out, only=i)
            elif do == "leave":
                scholar.leave(out, str(d["id"]))
            elif do == "seen":
                scholar.read(out, str(d["id"]))
            elif do == "now":
                scholar.ask(out, every=0)
            elif do == "set":
                scholar.settings(out, d.get("change") or {})
            elif do == "key":
                k = re.sub(r"\s", "", str(d.get("key") or ""))
                if k and not re.fullmatch(r"[\w-]{10,100}", k):
                    raise ValueError("This does not look like a key. Copy all of it from openalex.org.")
                locker.put(out, "openalex", k)
                if k:
                    sure = False
                    try:
                        scholar._alex(out, "rate-limit")
                        sure = True
                    except (scholar.Away, LookupError) as e:
                        if str(e) == "key":
                            locker.put(out, "openalex", "")
                            raise ValueError("OpenAlex does not accept this key. Copy it again.") from None
                    return self._json({**self._desk(), "tested": sure})
            elif do == "take":
                if not self.watcher:
                    raise ValueError("Start the library with its folder first.")
                study.start(scholar.take, out, d["row"], self.watcher.folder)
            elif do == "table":
                return self._json(self._matrix(d))
            else:
                raise ValueError("The request could not be read.")
        except scholar.Away as e:
            say = {"limit": "This source has reached its limit for today. Try again tomorrow, or add a free key.", "key": "OpenAlex asks for a key. It is free: see “Sources”."}.get(str(e), "The source did not answer. Is this computer connected to the internet?")
            return self._json({"error": say, "why": str(e)}, 502)
        except LookupError:
            return self._json({"error": "Nobody knows this number."}, 404)
        except (KeyError, TypeError):
            return self._json({"error": "The request is incomplete."}, 400)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        return self._json(self._desk())

    def _matrix(self, d):
        """The reading table: papers side by side, with their own sentences. The reader's words replace a cell and are kept."""
        f = self.out / "scholar" / "tables.json"
        with LOCK:
            kept = vault.load(f, {})
            for x in (d.get("cells") or [])[:60]:
                i, k = str(x["id"]), str(x["k"])
                if re.fullmatch(r"[0-9a-f]{12}", i) and (k in scholar.CUE or k == "mine"):
                    kept.setdefault(i, {})[k] = str(x["text"])[:4000]
            if d.get("cells"):
                f.parent.mkdir(exist_ok=True)
                vault.save(f, kept)
        room, rows = spells.Room(self.out), []
        ids = [i for i in dict.fromkeys(str(x) for x in d.get("ids") or []) if i in room.of and not room.of[i].get("private")][:40]
        if any(not scholar.lines(self.out, i, room.of[i]) for i in ids):
            self.server.study.start(scholar.read_all, self.out, ids)
            return {"busy": True}
        for i in ids:
            m, got = room.of[i], scholar.lines(self.out, i, room.of[i])
            rows.append({"id": i, "title": m["title"], "authors": m.get("authors") or [], "year": m.get("year"), "line": got["line"], "mine": kept.get(i, {})})
        if d.get("to"):
            from . import write
            if not rows:
                raise ValueError("Choose the papers first.")
            names = [("title", "Paper"), ("question", "Question"), ("method", "Method"), ("data", "Data"), ("results", "Results"), ("limits", "Limits"), ("mine", "My notes")]
            cell = lambda r, k: r["mine"][k] if k in r["mine"] else " ".join(f"{s['s']}" + (f" (p. {s['p']})" if s["p"] else "") for s in r["line"].get(k, []))
            table = [[n for _, n in names], *[[f"{r['title']}. {', '.join(r['authors'][:3])}{' and others' if len(r['authors']) > 3 else ''}, {r['year'] or 'no year'}", *(cell(r, k) for k, _ in names[1:])] for r in rows]]
            to = {"xlsx": write.xlsx, "docx": write.docx, "csv": None}.get(d["to"], 0)
            if to == 0:
                raise ValueError("Choose at least one format.")
            p = room.take(f"Reading table {time.strftime('%Y-%m-%d')}.{d['to']}")
            if to:
                x = write.Doc(title="Reading table", parts=[{"k": "table", "caption": "", "num": "", "head": 1, "rows": table}])
                x.land = True
                to(x, p)
            else:
                import csv
                import io
                b = io.StringIO()
                csv.writer(b).writerows(table)
                p.write_text("\ufeff" + b.getvalue(), encoding="utf-8", newline="")
            return {"file": p.name}
        return {"rows": rows}

    def _look(self, d):
        """The language, the name and the colours of this library."""
        if isinstance(d.get("language"), dict):
            v = d["language"]
            code, of = str(v.get("code") or "").lower(), v.get("of")
            if not re.fullmatch(r"[a-z]{2,3}(?:-[a-z]{2,4})?", code) or code in ("en", "fr", "ar") or not isinstance(of, dict) or not any(isinstance(x, str) and x for x in of.values()):
                return self._json({"error": "This is not a language file. It needs a code such as es, a name, and texts with their translation."}, 400)
            (self.out / "languages").mkdir(exist_ok=True)
            write_json(self.out / "languages" / f"{code}.json", {"name": str(v.get("name") or code)[:40], "dir": "rtl" if v.get("dir") == "rtl" else "ltr", "of": {str(a)[:900]: str(b)[:1500] for a, b in list(of.items())[:6000] if isinstance(b, str) and b}})
            return self._json({"code": code})
        if d.get("forget"):
            code = str(d["forget"])
            if re.fullmatch(r"[a-z-]{2,8}", code):
                (self.out / "languages" / f"{code}.json").unlink(missing_ok=True)
            return self._json({"ok": True})
        c = d.get("change")
        if not isinstance(c, dict):
            raise ValueError
        with LOCK:
            now = vault.load(self.out / "look.json", {})
            for k, v in c.items():
                if k in LOOKS and v in LOOKS[k] or k == "spirit" and isinstance(v, bool) or k == "size" and str(v) in ("1", "1.12", "1.25"):
                    now[k] = float(v) if k == "size" else v
                elif k == "name":
                    now[k] = " ".join(str(v).split())[:60]
                elif k == "lang" and (not v or re.fullmatch(r"[a-z]{2,3}(?:-[a-z]{2,4})?", str(v))):
                    now[k] = v
            vault.save(self.out / "look.json", now)
        return self._json(now)

    def _power(self, d):
        """How hard each part may work."""
        try:
            if d.get("do") == "now":            # do not wait for the plug
                power.now = True
                if self.watcher:
                    self.watcher.wake.set()
            elif d.get("do") == "measure":
                power.measure()
            elif d.get("do") == "card":
                self.server.study.start(card.try_out, self.server.spirit)
            elif d.get("part") == "card":
                card.choose(d.get("level"))
                eyes.forget()
            else:
                power.choose(d.get("part"), d.get("level"))
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        return self._json(self._power_state())

    def _power_state(self):
        return {**power.about(), "card": card.about(), "work": self.server.study.state if self.server.study.name == "try_out" else None}

    def _people(self, d: dict):
        """The names on covers: read, confirmed, joined, forgotten."""
        out, srv, what, bid = self.out, self.server, d.get("do"), str(d.get("id") or "")
        if what in ("book", "keep", "no", "open"):
            m = spells.Room(out).of.get(bid)
            if not m:
                raise ValueError("This book was not found.")
            if what == "book":
                return self._json(people.propose(out, m, bool(d.get("again"))))
            if what == "keep":
                people.keep(out, bid, [r for r in d.get("rows") or [] if isinstance(r, dict)], d)
            else:
                people.do(out, {"do": what, "id": bid})
            folk.reread(out, bid)
            return self._json({**people.propose(out, m), "next": [i for i in people.waiting(out) if i != bid]})
        if what == "doc":
            return self._json(folk.of_doc(out, bid))
        if what == "ties":                      # what links one person or one place to the others
            got = folk.ties(out, bid)
            c = next((c for c in folk.about(out)["cards"] if c["id"] == bid), None)
            return self._json({**got, "say": folk.tell(out, c, folk.tongued(remind.tongue(out))) if c else []})
        if what == "contact":                   # the address book
            folk.do(out, {**d, "do": str(d.get("how") or "")})
        elif what == "look":
            srv.study.start(people.look_all, out)
        else:
            has = lambda: {b for b, k in people.load(out)["books"].items() if any(r["who"] in (d.get("who"), d.get("with")) for r in k.get("rows", []))}
            books = has()
            people.do(out, d)
            for b in books | has() if what in ("name", "join") else ():
                folk.reread(out, b)
        return self._json({**people.about(out), "book": folk.about(out), "brief": folkask.brief(out, folk.tongued(remind.tongue(out))), "work": srv.study.state})

    def _logos_state(self) -> dict:
        srv = self.server
        return {**logos.about(self.out, srv.looker.papers()), "work": srv.looker.state(), "study": srv.study.state, "eyes": bool(sight.seer(srv.spirit))}

    def _logos(self, d: dict):
        srv, what = self.server, d.get("do")
        if what == "guess":
            srv.study.start(logos.guess_all, self.out, srv.spirit)
        elif what == "open":
            f = logos.folder_of(logos.load(self.out))
            f.mkdir(parents=True, exist_ok=True)
            return self._reveal(next(iter(sorted(f.glob("*.png"))), f))
        else:
            logos.do(self.out, d)
            if what == "on":
                srv.looker.wake.set()
        return self._json(self._logos_state())

    def _together(self, d):
        """The drawing program beside this one."""
        try:
            if d.get("do") == "open":
                p = original(self.out, str(d.get("id")))
                if not p or not p.is_file():
                    raise ValueError("This file was not found.")
                together.open_drawing(p)
                return self._json({"ok": True})
            if d.get("do") == "send":           # a figure of a book, as shapes in FlowCraft
                together.send(self.out, str(d.get("id")), d.get("page"), d.get("box"), str(d.get("name") or ""), d["turn"] if d.get("turn") in (90, 180, 270) else 0)
                return self._json({"ok": True})
            if d.get("do") == "page":           # a page that was built again from a photo, with all its parts
                together.send_page(self.out, str(d.get("id")), int(d["page"]) if str(d.get("page")).isdigit() else 0, str(d.get("title") or ""), d["keep"] if isinstance(d.get("keep"), dict) else None)
                return self._json({"ok": True})
            if d.get("do") == "code":
                p = original(self.out, str(d.get("id")))
                if not p:
                    raise ValueError("This file was not found.")
                together.send_code(p)
                return self._json({"ok": True})
            if d.get("do") == "drawings":
                return self._json(together.drawings(str(d.get("q") or "")[:200]))
            if d.get("do") == "figure":
                return self._json(together.as_figure(self.out, str(d.get("ref"))))
            if d.get("do") == "fresh":          # which figures of a sheet show an older state of their drawing
                got = {}
                for ref, at in [x for x in (d["rows"].items() if isinstance(d.get("rows"), dict) else ()) if isinstance(x[0], str)][:200]:
                    try:
                        got[ref] = together.picture(self.out, ref)["at"] != at
                    except ValueError:
                        got[ref] = None
                return self._json({"rows": got})
            if d.get("do") == "maker":          # the reader lets FlowCraft draw in this page
                together.lend(self.out)
                return self._json(together.state(self.out))
            if d.get("do") == "exam":
                return self._json({"ref": together.exam_keep(self.out, d)})
            if d.get("do") == "sendexam":
                together.send_exam(self.out, d)
                return self._json({"ok": True})
            if d.get("do") == "words":          # a request the rules of the maker did not understand: her mind writes the text of the figure
                r = d.get("rule") if isinstance(d.get("rule"), dict) else {}
                m = [{"role": "system", "content": f"You turn what a person writes into {str(r.get('what'))[:400]}.\nAnswer with these lines only: no greeting, no explanation, no code fence.\nUse only what the person said, and what is plainly part of it.\n{str(r.get('how'))[:2000]}"}]
                for x in list(r.get("shows") or [])[:6]:
                    m += [{"role": "user", "content": str(x[0])[:600]}, {"role": "assistant", "content": str(x[1])[:600]}]
                return self._json({"text": self.server.spirit.whole([*m, {"role": "user", "content": str(d.get("ask"))[:3000]}], 400, None, .1, need="light", books=False)})
            if d.get("do") == "edit":
                together.edit(str(d.get("ref")))
                return self._json({"ok": True})
            if d.get("do") == "new":
                together.new()
                return self._json({"ok": True})
            if d.get("do") not in ("join", "leave"):
                return self._json({"error": "The request could not be read."}, 400)
            return self._json((together.join if d["do"] == "join" else together.leave)(self.out, self.watcher))
        except (ValueError, OSError) as e:
            return self._json({"error": str(e) if isinstance(e, ValueError) else "It could not be opened."}, 400)

    def _care_state(self):
        return {"copies": vault.copies(self.out), "told": vault.told(self.out), "update": self.server.updates.about(), "place": str(self.out / vault.PLACE), "faults": faults.told(self.out)}

    def _care(self, d):
        """Copies of what the reader wrote, new versions, and the report of a problem."""
        up, do = self.server.updates, d.get("do")
        try:
            if do == "copy":
                vault.copy(self.out, "yours")
            elif do == "restore":
                with LOCK:
                    before = {*vault.load(self.user, {}), *fixes.load(self.out)}
                    vault.restore(self.out, str(d["name"]))
                    follow.mend(self.out)
                    user, spoken = vault.load(self.user, {}), fixes.spoken(self.out)
                    with Index(self.out) as ix:     # the search knows the notes too
                        for pid in {*before, *user, *fixes.load(self.out)}:
                            if re.fullmatch(r"[0-9a-f]{12}", pid) and (self.out / "papers" / pid).is_dir():
                                ix.again(pid, user.get(pid, {}), spoken.get(pid, ""))
                    write_topics(self.out)
                if self.watcher:
                    self.watcher.seen, self.watcher.moved, self.watcher.agreed = None, True, True
                    self.watcher.wake.set()
            elif do == "read":                  # the reader saw what was said there
                vault.told(self.out, True)
                up.seen()
            elif do == "fault":                 # one of the pages
                at = re.sub(r"[^\w.:-]", "", str(d.get("at") or ""))[:80]
                faults.keep("page", None, str(d.get("say") or "")[:200], kind=re.sub(r"\W", "", str(d.get("kind") or "Error"))[:40] or "Error", code=[at] if at else [])
                return self._json({})
            elif do == "forgetfaults":
                (self.out / faults.FILE).unlink(missing_ok=True)
            elif do == "report":
                state = self.watcher.state if self.watcher else {}
                return self._json({"text": report.build(self.out, d.get("page"), {**state, "up": self.server.up}, "installed" if update.home() else "")})
            elif do == "look":
                up.ask()
            elif do == "weekly":
                up.weekly(d["on"] is True)
            elif do == "fetch":
                WORK.start(up.fetch)
                return self._json(WORK.mine())
            elif do == "apply":
                if not self.server.desk:
                    raise ValueError("Start Papershelf from its icon, then update it.")
                now = [r for r in works.running(self.server, WORK, self.watcher) if not r["own"]]        # what the program does by itself goes on by itself
                if now and d.get("now") is not True:      # the reader chooses: wait for them, or go on with them afterwards
                    return self._json({"running": now})
                if any(not r["stop"] and r["id"] != "watch" for r in now):
                    raise ValueError(f"This cannot be stopped in the middle: {next(r['what'] for r in now if not r['stop'] and r['id'] != 'watch')}. Wait until it is done, then update.")
                works.pause(self.server, WORK, self.watcher)
                return self._json({"version": up.apply(self.server.server_address[1], self.server.desk.quit)})
            else:
                raise ValueError("The request could not be read.")
        except KeyError:
            return self._json({"error": "The request could not be read."}, 400)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        return self._json(self._care_state())

    def _backup(self, d):
        """The library in another place, and bringing it back."""
        try:
            if d.get("do") == "again":          # close and open, so that what was brought back takes its place
                if not self.server.desk:
                    raise ValueError("Close Papershelf and start it again. Then your library is there.")
                backup.again(self.server.server_address[1], self.out, self.server.desk.quit)
                return self._json({"ok": True})
            if (r := backup.do(self.out, d, self.server.saver.work)) is not None:
                return self._json(r)
        except (ValueError, OSError) as e:
            return self._json({"error": str(e) if isinstance(e, ValueError) else "This folder could not be used."}, 400)
        return self._json({**self.server.saver.about(), "work": self.server.saver.work.state, "can": bool(self.server.desk)})

    def _update(self):
        """An update the reader has as a file."""
        size = int(self.headers.get("Content-Length") or 0)
        try:
            return self._json({"update": self.server.updates.receive(self.rfile, size)})
        except ValueError as e:
            self.close_connection = True
            return self._json({"error": str(e)}, 400)

    def _phone(self, d):
        """Let a phone in, or send one away. The door itself never shows anything of the library."""
        ph, do = self.server.phones, d.get("do")
        try:
            if do == "code":
                new = ph.invite(d.get("remember") is not False)
                return self._json({**ph.state(), **new})
            if do == "forget":
                ph.forget(str(d["id"]))
            elif do == "on":
                ph.switch(d["on"] is True)
            elif do == "here":                  # another network than the first time: the reader says it is fine
                ph.move()
            elif do == "stop":
                ph.pair = None
                ph.live.clear()
                ph.tend()
            else:
                raise ValueError("The request could not be read.")
        except KeyError:
            return self._json({"error": "The request could not be read."}, 400)
        except (ValueError, OSError) as e:
            return self._json({"error": str(e)}, 409)
        return self._json(ph.state())

    def _topics(self, d):
        try:
            text = d.get("text")
            if text is not None and not isinstance(text, str) or not isinstance(d.get("file", ""), str):
                raise ValueError("The pack could not be read.")
            file = save_pack(self.out, d.get("file", ""), text, d.get("on") if isinstance(d.get("on"), bool) else None, d.get("remove") is True)
        except ValueError as e:
            return self._json({"error": str(e)}, 400)
        with LOCK:
            data = write_topics(self.out)
        return self._json({"file": file, "topics": data})

    def _hear(self):
        """What came with a refused request is taken and dropped. Windows cuts the line when words are left unread, and the answer is lost."""
        try:
            left = int(self.headers.get("Content-Length") or 0)
            self.close_connection = self.close_connection or left > 1_000_000
            left = min(left, 1_000_000)
            while left > 0 and (b := self.rfile.read(min(left, 65536))):
                left -= len(b)
        except (OSError, ValueError):
            self.close_connection = True

    def do_POST(self):
        power.TOUCH[0] = time.time()
        if not self._own():
            self._hear()
            return self._send(403, b"{}")
        if not self.server.gate.knows(self.headers):
            self._hear()
            self.close_connection = True
            return self._send(401, b'{"error":"This window has no key. Open Papershelf from its icon."}')
        return self._guarded(self._posted)

    def _posted(self):
        try:
            return self._post()
        except vault.Busy as e:
            return self._json({"error": str(e)}, 409)
        except OSError as e:
            if isinstance(e, ConnectionError):
                raise
            faults.caught("server")
            return self._json({"error": f"Nothing was saved. {moves._why(e)}"}, 500)

    def _post(self):
        # Browsers do not let another website send these types without asking first.
        if self.path == "/api/add" and (self.headers.get("Content-Type") or "") == "application/x-papershelf":
            return self._add()
        if self.path == "/api/quick/take" and (self.headers.get("Content-Type") or "") == "application/x-papershelf":
            return self._quick_take()
        if self.path == "/api/update" and (self.headers.get("Content-Type") or "") == "application/x-papershelf":
            return self._update()
        # A JSON content type cannot be sent by a form on another website.
        if self.path not in ("/api/user", "/api/latex", "/api/topics", "/api/bind", "/api/show", "/api/piece", "/api/equations", "/api/files", "/api/shelves", "/api/form", "/api/studio", "/api/spirit", "/api/spell", "/api/keep", "/api/phone", "/api/care", "/api/backup", "/api/power", "/api/sight", "/api/quick", "/api/look", "/api/aide", "/api/reminders", "/api/calendar", "/api/templates", "/api/share", "/api/research", "/api/mail", "/api/pen", "/api/code", "/api/hub", "/api/ready", "/api/together", "/api/logos", "/api/people", "/api/gist", "/api/business", "/api/voice", "/api/works") or "application/json" not in (self.headers.get("Content-Type") or ""):
            self._hear()
            return self._send(404, b"{}")
        size = int(n) if (n := self.headers.get("Content-Length") or "0").isdigit() else 0
        if not 0 < size < (60_000_000 if self.path == "/api/studio" else 2_000_000):
            return self._send(413, b"{}")
        try:
            d = json.loads(self.rfile.read(size))
            if not isinstance(d, dict):
                raise ValueError
            if self.path == "/api/latex":
                return self._latex(d["id"])
            if self.path == "/api/bind":
                return self._bind(d)
            if self.path == "/api/spell":
                return self._spell(d)
            if self.path == "/api/keep":
                return self._keep(d)
            if self.path == "/api/phone":
                return self._phone(d)
            if self.path == "/api/care":
                return self._care(d)
            if self.path == "/api/works":
                try:
                    if d.get("do") == "stop":
                        works.stop(self.server, WORK, self.watcher, str(d.get("id")))
                    elif d.get("do") == "go" and d.get("id") == "old" and self.watcher:
                        self.watcher.pause(False)
                    elif d.get("do") == "seen":
                        self.server.left = []
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
                return self._json({"rows": works.running(self.server, WORK, self.watcher), "left": self.server.left})
            if self.path == "/api/backup":
                return self._backup(d)
            if self.path == "/api/quick":
                return self._quick(d)
            if self.path == "/api/aide":
                return self._aide(d)
            if self.path == "/api/reminders":
                return self._remind(d)
            if self.path == "/api/calendar":
                return self._dates(d)
            if self.path == "/api/templates":
                return self._templates(d)
            if self.path == "/api/share":
                return self._share(d)
            if self.path == "/api/mail":
                return self._mail(d)
            if self.path == "/api/pen":
                return self._pen(d)
            if self.path == "/api/code":
                return self._code(d)
            if self.path == "/api/hub":
                return self._hub(d)
            if self.path == "/api/ready":
                try:
                    ready.do(self.server, self.out, d)
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
                return self._json({**ready.about(self.server, self.out), "work": self.server.study.state})
            if self.path == "/api/together":
                return self._together(d)
            if self.path == "/api/research":
                return self._research(d)
            if self.path == "/api/look":
                return self._look(d)
            if self.path == "/api/sight":
                try:
                    got = sight.do(self.server, self.out, d)
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
                return self._json({**(sight.about(self.server, self.out) if not got else {}), **got})
            if self.path == "/api/voice":
                try:
                    if d.get("do") == "say":
                        return self._send(200, voice.say(str(d.get("text") or ""), str(d.get("lang") or "en"), str(d.get("voice") or ""), float(d.get("speed") or 1)), "audio/wav")
                    if d.get("do") == "bring":
                        self.server.getter.add(["voice"])
                    elif d.get("do") == "forget":
                        voice.forget()
                    return self._json(voice.about())
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
                except Exception as e:                  # a model that does not run here must not leave her without a voice: the page takes the one of Windows
                    print(f"The voice did not work: {type(e).__name__}: {e}", flush=True)
                    return self._json({"error": "The natural voice did not work here."}, 500)
            if self.path == "/api/people":
                try:
                    return self._people(d)
                except (ValueError, KeyError, OSError) as e:
                    return self._json({"error": str(e) if isinstance(e, ValueError) else "This was not found. Load the page again."}, 400)
            if self.path == "/api/business":
                try:
                    if d.get("do") == "pick":
                        from . import desk
                        top = Path(origin(self.out).get("folder") or Path.home())
                        return self._json({"folder": str(desk.choose("Choose the folder of your shop, with the order files", str(top.parent)) or "")})
                    def shelved(f):
                        with opened(self.out) as db:
                            return any(business._under(p, f) for p in (os.path.join(origin(self.out).get("folder", ""), k) for k in db.files()))
                    r = business.do(self.out, d, self.server.till, shelved)
                    if d.get("do") == "set" and self.watcher:
                        self.watcher.wake.set()
                    return self._json(r)
                except (ValueError, KeyError, TypeError, OSError) as e:
                    return self._json({"error": str(e) if isinstance(e, ValueError) else "The request could not be read."}, 400)
            if self.path == "/api/gist":
                try:
                    r = gist.do(self.out, d)
                except (ValueError, KeyError, OSError) as e:
                    return self._json({"error": str(e) if isinstance(e, ValueError) else "This was not found. Load the page again."}, 400)
                gist.CHANGED.add(1)
                self.server.looker.wake.set()
                return self._json(r)
            if self.path == "/api/logos":
                try:
                    return self._logos(d)
                except (ValueError, OSError) as e:
                    return self._json({"error": str(e) if isinstance(e, ValueError) else "The file is open in another program. Close it and try again."}, 400)
            if self.path == "/api/power":
                return self._power(d)
            if self.path == "/api/show":
                return self._show(d.get("id"))
            if self.path == "/api/files":
                return self._files(d)
            if self.path == "/api/form":
                return self._form(d)
            if self.path == "/api/studio":
                return self._studio(d)
            if self.path == "/api/spirit":
                return self._spirit(d)
            if self.path == "/api/shelves":
                keep = self.server.living
                return self._json({"shelves": keep.drop(str(d["id"])) if d["do"] == "drop" else keep.keep(d["say"], d.get("name", ""))})
            if self.path == "/api/equations":
                try:
                    self._coming("photos")
                    WORK.start(eyes.fetch)
                except ValueError as e:
                    return self._json({"error": str(e)}, 409)
                return self._json(WORK.mine())
            if self.path == "/api/piece":
                return self._piece(d)
            if self.path == "/api/topics":
                return self._topics(d)
            pid, change = d["id"], d["change"]
            if not re.fullmatch(r"[0-9a-f]{12}", pid) or not isinstance(change, dict) or set(change) - ALLOWED:
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return self._send(400, b"{}")
        with LOCK, vault.LOCK:
            pid = follow.now(self.out, pid)     # a page that was open while its file was saved still says the old number
            user = vault.load(self.user, {})
            entry = user.setdefault(pid, {})
            for k, v in change.items():
                if v in (None, "", [], False):
                    entry.pop(k, None)
                else:
                    entry[k] = v
            if not entry:
                user.pop(pid)
            vault.save(self.user, user)
        self._found_by(pid)
        return self._send(200, b'{"ok":true}')


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128                    # a page asks for sixty files at once: with the usual 5, Windows refuses some of them and the page stays half dead

    def handle_error(self, request, address):
        """A window that is closed before its answer arrives is no fault, so it does not fill the log."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            faults.caught("server")


def _said(out, book: str) -> str:
    """The text of a book, to look for addresses in it. A private one stays closed."""
    try:
        room = spells.Room(out)
        room.open(book)
        return room.text(book)
    except (ValueError, OSError):
        return ""


def _brought(watcher, fn, *a):
    """What was fetched goes on the shelves at once."""
    say = fn(*a)
    watcher.wake.set()
    return say


def _go_on(out, srv):
    """A check of references that was cut short by an update or by the end of the day."""
    for b in scholar.begun(out):
        if b["going"]:
            try:
                srv.study.start(careful.study, out, b["rows"], scholar.place(out, b["about"]["id"]), b["about"], about=b["about"].get("title") or "")
            except ValueError:
                pass
            return


def _looks(out, srv, watcher):
    """What the worker for the pictures asks and tells: the books, whether the library is at work, and what is new."""
    def papers():
        d = remind._script(out, "library.js")
        if "papers" not in d:                   # never taken for an empty library: what is known about its files would be dropped
            raise OSError("The list of the library cannot be read now.")
        return d["papers"]

    def busy():
        return bool(watcher and watcher.state["busy"] or WORK.state.get("busy") or srv.study.state.get("busy") or srv.getter.now)

    last = [None]

    def told(pids):
        user, said = read_json(out / "user.json", {}), fixes.spoken(out)
        with Index(out) as ix:
            for i in pids or said:
                ix.again(i, user.get(i, {}), said.get(i, ""))
        if watcher and not pids:
            # what the shelves would say now, beside what they say. The same answer twice means that writing them again does not help: it is left alone
            l, says = [dict(m) for m in papers()], lambda p: [(m["id"], m.get("title"), m.get("kind"), m.get("is"), m.get("subject"), m.get("sees")) for m in p]
            was = says(l)
            for part in (sight, gist, posted):
                part.settle(out, l)
            new = [a for a, b in zip(says(l), was) if a != b]
            if new and new != last[0]:
                last[0] = new
                watcher.fresh = True
                watcher.wake.set()
    return papers, busy, told


def _mail_files(out, folder, ids, step):
    """Attachments the reader asked for. A closed door becomes a sentence for the page."""
    try:
        return post.fetch(out, folder, ids, step, own=True)
    except post.Refused:
        raise ValueError("The mail service does not accept the key any more. Get a new one under “Accounts”.") from None
    except post.Later:
        raise ValueError("The mail service could not be reached. Is this computer connected to the internet?") from None


def _handed(out, folder, key, step):
    from . import handed
    try:
        r = handed.take(out, folder, key, step)
    except post.Refused:
        raise ValueError("The mail service does not accept the key any more. Get a new one under “Accounts”.") from None
    except post.Later:
        raise ValueError("The mail service could not be reached. Is this computer connected to the internet?") from None
    return {"say": r["say"] or "The answers are in your folder “Handed in”.", "folder": r["folder"]}


def make_server(out: Path, port=8765, host="127.0.0.1", user_file=None, watcher=None, key=None) -> ThreadingHTTPServer:
    out = Path(out).resolve()
    if not (out / "data" / "library.js").exists():
        raise SystemExit(f"No library in {out}. Run 'papershelf build' first.")
    net.ready()
    calm.ready()
    if not (out / "data" / "facts.js").exists():   # an older library: its facts are collected after the start
        (out / "data" / "facts.js").write_text('window.FACTS={"of":{},"ghosts":[]};', encoding="utf-8")
    vault.check(out)
    copy_web(out)  # a library made by an earlier version gets the current pages
    srv = Server((host, port), partial(Handler, out=out, user=Path(user_file or out / "user.json"), watcher=watcher, exports=(exports := Exports(out))))
    srv.exports = exports
    srv.gate, srv.updates, srv.up = Gate(out, key), update.Updates(out), time.time()
    srv.disk, srv.books = disk.Disk(out), (None, {})
    srv.disk.wake()

    def allowed():
        src = origin(out)
        return [f for f in [src.get("folder"), *other_folders(out), *disk.personal(), *(srv.disk.state["roots"] if srv.disk.state["on"] else [])] if f]
    srv.hands = moves.Hands(out, allowed)
    srv.living, srv.desk, srv.spirit = living.Living(out), None, spirit.Spirit(out)
    minds.tune(out, srv.spirit)
    srv.phones = phone.Phones(out, watcher, WORK)
    srv.tray = tray.Tray(out)
    srv.post = post.Post(out, lambda r: (srv.desk.notify if srv.desk else remind.shout)(remind.said(r, remind.tongue(out))), lambda: watcher.folder if watcher else None)
    srv.lab = lab.Lab(out)
    srv.getter = ready.Getter(out, srv.spirit)
    srv.looker = sight.Looker(out, srv.spirit, *_looks(out, srv, watcher))
    srv.till = keeper.Work("Reading the order books")                    # the order books of the reader's shop
    srv.study = keeper.Work(line=True)          # papers from outside: beside the work on the reader's own files
    srv.saver = backup.Keeper(out, keeper.Work("Copying to the backup"), lambda: bool(WORK.state.get("busy") or watcher and watcher.state.get("busy")))
    srv.watcher = watcher
    srv.left, again = works.left(out)           # what the last closing cut short
    if again:
        t = threading.Timer(10, works.go_on, (srv, WORK, again))
        t.daemon = True
        t.start()

    def doing():
        """For the start after a crash: what was at work."""
        if (out / faults.RUN).exists():
            faults.note(out, doing=[f"{w.state.get('what')}: {w.state.get('about')}".rstrip(": ") for w in (WORK, srv.study, srv.till, srv.saver.work) if w.state.get("busy")])
    for w in (WORK, srv.study, srv.till, srv.saver.work):
        w.tell = doing
    if any(b["going"] for b in scholar.begun(out)):
        t = threading.Timer(8, _go_on, (out, srv))      # the start comes first
        t.daemon = True
        t.start()
    srv.bell = remind.Bell(out, lambda r: (srv.desk.notify if srv.desk else remind.shout)(remind.said(r, remind.tongue(out))), lambda: bool(srv.study.state.get("busy")))
    return srv
