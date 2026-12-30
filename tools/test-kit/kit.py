"""Tests the installed Papershelf and FlowCraft on this computer, with invented documents only, and puts the results in one ZIP on the Desktop.
Nothing is sent anywhere. Your library, your files, your mail and your keys are not opened. Everything made for the test is deleted at the end."""
import base64
import csv
import html
import io
import json
import os
import platform
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

KIT, FOR = "5", "2.20.1"
HERE = Path(__file__).resolve().parent
WIN = sys.platform == "win32"
REAL = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
PS = Path(os.environ.get("KIT_PAPERSHELF") or REAL / "Programs/Papershelf")
FC = Path(os.environ.get("KIT_FLOWCRAFT") or REAL / "Programs/FlowCraft")
OWN = Path(os.environ.get("PAPERSHELF_MODELS") or REAL / "Papershelf")
P, F = 8796, 8797
QUICK = "quick" in sys.argv
ONLY = [a[5:].lower() for a in sys.argv if a.startswith("only=")]        # only=stencil: this one, and what it needs
BASE = ("This computer", "A library", "The browser", "FlowCraft starts", "Papershelf starts")
sys.path.insert(0, str(HERE))
T = Path(tempfile.mkdtemp(prefix="papershelf-kit-")).resolve()
OUT = T / "results"
OUT.mkdir()
R: list[dict] = []
SECRET = sorted({s for s in (str(Path.home()), str(Path.home()).replace("\\", "/"), str(Path.home()).replace("\\", "\\\\"), os.environ.get("USERNAME", ""), os.environ.get("USER", "") if not WIN else "", Path.home().name, socket.gethostname()) if len(s) > 2 and s.lower() not in ("user", "root", "home", "admin")}, key=len, reverse=True)


def hide(t) -> str:
    """No name of the user, the computer or a folder of theirs goes into the results."""
    t = str(t)
    for s in SECRET:
        t = re.sub(re.escape(s), "<user>", t, flags=re.I)
    t = re.sub(r"(?i)([A-Z]:[\\/]+Users[\\/]+)[^\\/\"'<>:|\n]+", r"\1<user>", t)
    return re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "<mail>", t)


def say(t):
    print(hide(t), flush=True)


class Skip(Exception):
    pass


def test(name, f, *a):
    if ONLY and not name.startswith(BASE) and not any(o in name.lower() for o in ONLY):
        return None
    t = time.perf_counter()
    r = {"name": name, "ok": True, "note": ""}
    print(f"  {name} ... ", end="", flush=True)
    try:
        r["note"] = hide(f(*a) or "")
    except Skip as e:
        r.update(ok=None, note=hide(e))
    except KeyboardInterrupt:
        r.update(ok=None, note="stopped by hand")
        R.append({**r, "secs": round(time.perf_counter() - t, 1)})
        raise
    except Exception as e:
        r.update(ok=False, note=hide(f"{type(e).__name__}: {e}")[:900], trace=hide(traceback.format_exc()[-2500:]))
    r["secs"] = round(time.perf_counter() - t, 1)
    R.append(r)
    say({True: "good", False: "FAILED", None: "left out"}[r["ok"]] + f"  ({r['secs']} s)" + ("" if r["ok"] else "  " + r["note"][:200]))
    keep()
    return r["ok"]


def need(c, t):
    if not c:
        raise AssertionError(t)


# ---------- a browser without a window, and without the graphics card ----------
class Browser:
    def __init__(self, exe):
        flags = ["--headless=new", "--disable-gpu", "--disable-gpu-compositing", "--disable-software-rasterizer", "--disable-3d-apis", "--disable-accelerated-2d-canvas", "--disable-accelerated-video-decode", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--disable-background-networking", "--mute-audio", "--remote-debugging-port=0", "--remote-allow-origins=*", f"--user-data-dir={T / 'browser'}", "--window-size=1280,860", "about:blank"]
        self.p = subprocess.Popen([exe, *([] if WIN else ["--no-sandbox"]), *flags], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        f = T / "browser/DevToolsActivePort"
        for _ in range(150):
            if f.is_file() and len(f.read_text().splitlines()) > 1:
                break
            time.sleep(.2)
        self.port = int(f.read_text().splitlines()[0])
        L = json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{self.port}/json/list", timeout=20))
        path = next(x for x in L if x["type"] == "page")["webSocketDebuggerUrl"].split(str(self.port), 1)[1]
        self.s = socket.create_connection(("127.0.0.1", self.port), 30)
        self.s.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {base64.b64encode(secrets.token_bytes(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        self.b = b""
        while b"\r\n\r\n" not in self.b:
            self.b += self.s.recv(4096)
        need(b" 101 " in self.b.split(b"\r\n")[0], "the browser did not answer")
        self.b, self.n, self.errors, self.bad = self.b.split(b"\r\n\r\n", 1)[1], 0, [], []
        for m in ("Page", "Runtime", "Log", "Network"):
            self.do(m + ".enable")
        (T / "down").mkdir()
        self.do("Page.setDownloadBehavior", behavior="allow", downloadPath=str(T / "down"))
        self.size(1280, 860)

    def size(self, w, h):
        self.do("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)

    def _take(self, n):
        while len(self.b) < n:
            x = self.s.recv(1 << 20)
            need(x, "the browser closed")
            self.b += x
        x, self.b = self.b[:n], self.b[n:]
        return x

    def _read(self):
        whole = b""
        while True:
            a, b = self._take(2)
            n = b & 127
            n = struct.unpack(">H", self._take(2))[0] if n == 126 else struct.unpack(">Q", self._take(8))[0] if n == 127 else n
            x = self._take(n)
            if a & 15 in (8, 9, 10):
                need(a & 15 != 8, "the browser closed")
                continue
            whole += x
            if a & 128:
                return json.loads(whole)

    def do(self, m, wait=60, **k):
        self.n += 1
        t, mask = json.dumps({"id": self.n, "method": m, "params": k}).encode(), secrets.token_bytes(4)
        n = len(t)
        self.s.sendall(bytes([129]) + (bytes([128 | n]) if n < 126 else bytes([254]) + struct.pack(">H", n) if n < 65536 else bytes([255]) + struct.pack(">Q", n)) + mask + bytes(c ^ mask[i & 3] for i, c in enumerate(t)))
        self.s.settimeout(wait)
        while True:
            d = self._read()
            if d.get("id") == self.n:
                if "error" in d:
                    raise RuntimeError(d["error"].get("message"))
                return d.get("result", {})
            e = d.get("params", {})
            if d.get("method") == "Runtime.exceptionThrown":
                x = e["exceptionDetails"]
                self.errors.append(hide((x.get("exception") or {}).get("description") or x.get("text"))[:500])
            elif d.get("method") == "Log.entryAdded" and e["entry"]["level"] == "error" and "favicon" not in str(e["entry"].get("url")):
                self.bad.append(hide(f"{e['entry']['text']} {re.sub(r'/enter/[^/]+', '/enter/…', e['entry'].get('url', ''))}")[:300])
            elif d.get("method") == "Page.javascriptDialogOpening":
                self.n += 1
                t = json.dumps({"id": self.n, "method": "Page.handleJavaScriptDialog", "params": {"accept": True}}).encode()
                self.s.sendall(bytes([129, 128 | len(t)]) + b"\0\0\0\0" + t if len(t) < 126 else b"")
                self.n -= 1

    def js(self, t, wait=60):
        r = self.do("Runtime.evaluate", wait, expression=t, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(str((r["exceptionDetails"].get("exception") or {}).get("description") or r["exceptionDetails"]["text"])[:400])
        return r["result"].get("value")

    def go(self, u, wait=25):
        self.do("Page.navigate", url=u)
        time.sleep(.6)
        self.till("document.readyState==='complete'", wait)

    def till(self, t, wait=20, what=""):
        end = time.time() + wait
        while time.time() < end:
            try:
                if self.js(f"!!({t})"):
                    return
            except RuntimeError:
                pass
            time.sleep(.2)
        raise AssertionError(what or f"this did not come within {wait} s: {t[:120]}")

    def press(self, name, root="document", wait=10):
        """A button or link by the words on it."""
        f = f"(()=>{{const r={root}||document;const w=e=>(e.innerText||e.getAttribute('aria-label')||'').replace(/\\s+/g,' ').trim();return [...r.querySelectorAll('button,a,summary,[role=button],[role=tab]')].filter(e=>e.offsetWidth&&!e.disabled).find(e=>w(e)==={json.dumps(name)}||w(e).startsWith({json.dumps(name)}))}})()"
        self.till(f, wait, f"no button “{name}”")
        self.js(f"{f}.click()")

    def put(self, sel, t, enter=False):
        self.till(sel, 10, "no field " + sel[:80])
        self.js(f"(()=>{{const e={sel};e.focus();const p=Object.getOwnPropertyDescriptor(e.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:e.tagName==='SELECT'?HTMLSelectElement.prototype:HTMLInputElement.prototype,'value');p.set.call(e,{json.dumps(t)});for(const n of ['input','change'])e.dispatchEvent(new Event(n,{{bubbles:true}}))}})()")
        if enter:
            for k in ("keyDown", "keyUp"):
                self.do("Input.dispatchKeyEvent", type=k, key="Enter", code="Enter", windowsVirtualKeyCode=13, **({"text": "\r"} if k == "keyDown" else {}))

    def shot(self, name):
        s = json.dumps([x for x in SECRET])
        self.js(f"(()=>{{const S={s};const w=document.createTreeWalker(document.body,4);let n;while(n=w.nextNode())for(const s of S)if(n.data.toLowerCase().includes(s.toLowerCase()))n.data=n.data.split(new RegExp(s.replace(/[.*+?^${{}}()|[\\]\\\\]/g,'\\\\$&'),'i')).join('<user>');for(const e of document.querySelectorAll('input,textarea'))for(const s of S)if((e.value||'').toLowerCase().includes(s.toLowerCase()))e.style.color='transparent'}})()")
        d = self.do("Page.captureScreenshot", format="jpeg", quality=70)
        (OUT / f"{name}.jpg").write_bytes(base64.b64decode(d["data"]))

    def clean(self, what):
        """No fault of the page since the last look."""
        e, self.errors = self.errors, []
        need(not e, f"{what}: {e[:3]}")

    def end(self):
        try:
            self.do("Browser.close", 5)
        except Exception:
            pass
        try:
            self.p.wait(8)
        except Exception:
            self.p.kill()


# ---------- the test library ----------
DOCS = {"Course on circuits": "Ohm's law. The voltage across a resistor is the product of its resistance and the current. In series the resistances add up.", "Automata, chapter 2": "A finite automaton has states, transitions and an alphabet. A word is accepted when the way ends in a final state.", "Facture d'électricité mars": "Facture numéro 20817. Montant à payer : 84,500 TND avant le 15 avril 2027.", "Minutes of the meeting": "Present: Salma, Karim, Ines. The exams take place from 7 June 2027 to 12 June 2027.", "درس في الضوء": "ينكسر الضوء عندما يمر من الهواء إلى الزجاج. معامل انكسار الزجاج يساوي تقريبا 1.5."}


def invent():
    d = T / "Documents of Salma"
    d.mkdir()
    for k, v in DOCS.items():
        (d / f"{k}.txt").write_text(f"{k}\n\n{v}\n\n{v}\n", encoding="utf-8")
    with open(d / "Marks of the class.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["Name", "Test", "Exam"], *[[f"Student {i}", 8 + i % 9, 7 + i * 3 % 12] for i in range(1, 31)]])
    from PIL import Image, ImageDraw, ImageFont
    font = next((str(p) for p in (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/arial.ttf", Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf")) if p.is_file()), None)
    f = ImageFont.truetype(font, 40) if font else ImageFont.load_default(40)
    im = Image.new("RGB", (1500, 1100), "#f4f1ea")
    q = ImageDraw.Draw(im)
    for i, t in enumerate(["Exercise 1", "A lighthouse stands on a cliff of 40 metres.", "1) Calculate the distance to the horizon.", "2) Compare it with the value of 25 kilometres.", "", "Exercise 2", "Solve the equation and check your solution."]):
        q.text((130, 130 + i * 95), t, font=f, fill="#1d1d1d")
    im.save(d / "photo of a sheet.jpg", quality=88)


def more():
    """More invented papers: a lesson with figures, a diagram, and the everyday papers with known answers."""
    import everyday
    import mkpdf
    from PIL import Image, ImageDraw, ImageFont
    d = T / "Documents of Salma"
    everyday.write(d)
    mkpdf.make(d / "lesson with figures.pdf")
    font = next((str(p) for p in (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/arial.ttf", Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")) if p.is_file()), None)
    f = ImageFont.truetype(font, 26) if font else ImageFont.load_default(26)
    im = Image.new("RGB", (1300, 700), "white")
    q = ImageDraw.Draw(im)
    for x, y, t, c in ((60, 60, "Read the file", "#e8f3ec"), (480, 60, "Check the names", "#eef2fa"), (900, 60, "Write the report", "#f5f5f5"), (480, 400, "Ask the reader", "#eef2fa")):
        q.rounded_rectangle([x, y, x + 320, y + 140], 16, fill=c, outline="#245a7a", width=4)
        q.text((x + 40, y + 55), t, font=f, fill="#111111")
    for a, b in (((380, 130), (476, 130)), ((800, 130), (896, 130)), ((640, 200), (640, 396))):
        q.line([a, b], fill="#245a7a", width=4)
    im.save(d / "steps of a program.png")


def borrow():
    """The models that are already here, as second names of the same files: nothing is copied or fetched again, and nothing of yours can be changed."""
    n = 0
    (T / "m").mkdir()
    if OWN.is_dir():
        for f in OWN.rglob("*"):
            r = f.relative_to(OWN)
            if not f.is_file() or len(r.parts) < 2:              # what lies directly there are notes between the two programs: not touched
                continue
            to = T / "m" / r
            to.parent.mkdir(parents=True, exist_ok=True)
            try:
                if f.stat().st_size > 2_000_000:
                    os.link(f, to)
                else:
                    shutil.copyfile(f, to)
                n += 1
            except OSError:
                pass
    return n


ENV = {**os.environ, "LOCALAPPDATA": str(T / "l"), "PAPERSHELF_MODELS": str(T / "m"), "PAPERSHELF_LOGOS": str(T / "x/Logos and brands"), "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", **({} if WIN else {"HOME": str(T / "h")})}
for x in ("l", "h"):
    (T / x).mkdir()
RUN: list = []


def start(name, cmd, cwd=None):
    log = open(T / f"{name}.log", "wb")
    p = subprocess.Popen(cmd, cwd=cwd, env=ENV, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **({"creationflags": 0x08000000} if WIN else {}))
    RUN.append(p)
    return p


def py(root):
    p = root / "python" / "python.exe"
    return str(p) if p.is_file() else sys.executable


def get(u, d=None, wait=60, head=None):
    q = urllib.request.Request(u, None if d is None else json.dumps(d).encode(), {"Content-Type": "application/json", **(head or {})})
    try:
        return json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=wait))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{e.code} {e.read()[:300].decode('utf-8', 'replace')}")


def answers(port, wait=90):
    end = time.time() + wait
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            return
        except OSError:
            time.sleep(.3)
    raise AssertionError("the program did not start: " + hide((T / ("papershelf.log" if port == P else "flowcraft.log")).read_text("utf-8", "replace"))[-600:])


INFO: dict = {}


# ---------- first of all: what is missing ----------
def models():
    """Fetches the parts of Papershelf that are not here yet, into the place where the program itself keeps them. They stay."""
    from papershelf import ready, spirit
    (T / "get").mkdir()
    sp = spirit.Spirit(T / "get")
    d = ready.state(T / "get")
    NAME = {"photos": "Reading photos and formulas", "mind": "Warqa's mind", "pen": "The checkers for writing", "room": "The closed room for code", "glance": "A glance at your pictures", "sight": "Pictures in words", "voice": "A natural voice for Warqa"}
    lack = {i: ready._part(i, d, sp) for i in NAME}
    INFO["parts before"] = {NAME[i]: s[0] for i, s in lack.items()}
    want = [i for i, (s, _) in lack.items() if s in ("get", "old")]
    if not want:
        return "everything was here already"
    size = sum(lack[i][1] for i in want) / 1e9
    say(f"\n    Missing: {', '.join(NAME[i] for i in want)}. About {size:.1f} GB. It goes on from where it stopped if the connection breaks.")
    free = shutil.disk_usage(REAL).free / 1e9
    need(free > size * 1.4 + 2, f"there are only {free:.0f} GB free")
    bad, t = [], time.perf_counter()
    for i in want:
        for go in range(6):
            last = [0]

            def step(done, total, *a):
                k = int(100 * done / total) if total else 0
                if k >= last[0] + 5 or k == 100 != last[0]:
                    last[0] = k
                    print(f"\r    {NAME[i]}: {k} %   ", end="", flush=True)
            try:
                if ready._part(i, d, sp)[0] in ("get", "old"):
                    ready._bring(i, d, sp, step)
                print(f"\r    {NAME[i]}: here          ", flush=True)
                break
            except Exception as e:
                if go == 5:
                    bad.append(f"{NAME[i]}: {e}")
                    print(f"\r    {NAME[i]}: could not be fetched", flush=True)
                else:
                    time.sleep(8 * (go + 1))
    INFO["parts after"] = {NAME[i]: ready._part(i, d, sp)[0] for i in NAME}
    need(not bad, "; ".join(bad))
    return f"{len(want)} parts fetched in {(time.perf_counter() - t) / 60:.0f} minutes"


# ---------- all the tests that were ever written for the two programs ----------
def twin(src, to, leave=()):
    """The same files under a second name: no room is used, and the installed program is not touched."""
    for f in src.rglob("*"):
        r = f.relative_to(src)
        if f.is_file() and "__pycache__" not in r.parts and not any(f.name.endswith(x) for x in leave):
            t = to / r
            t.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(f, t)
            except OSError:
                shutil.copyfile(f, t)


GUARD = r'''"""Tests must not change the Windows of the person: no shortcut, no entry in the registry, no window. Loaded by every Python that the kit starts."""
import os, subprocess, sys
if sys.platform == "win32":
    try:
        import ctypes, winreg
        _k = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, r"Software\PapershelfTestKit", 0, winreg.KEY_ALL_ACCESS)
        ctypes.windll.advapi32.RegOverridePredefKey.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        ctypes.windll.advapi32.RegOverridePredefKey(ctypes.c_void_p(0x80000001), ctypes.c_void_p(int(_k)))
    except Exception:
        pass
    _no = {"powershell", "powershell.exe", "pwsh", "explorer", "explorer.exe", "schtasks", "schtasks.exe", "reg", "reg.exe", "start"}
    _P = subprocess.Popen
    class Popen(_P):
        def __init__(self, args, *a, **k):
            first = os.path.basename(str(args[0] if isinstance(args, (list, tuple)) else str(args).split(" ")[0])).lower().strip('"')
            if first in _no:
                args = [sys.executable, "-c", "raise SystemExit(1)"]
                k.pop("shell", None)
            super().__init__(args, *a, **k)
    subprocess.Popen = Popen
    os.startfile = lambda *a, **k: None
try:
    import webbrowser
    webbrowser.open = webbrowser.open_new = webbrowser.open_new_tab = lambda *a, **k: True
except Exception:
    pass
'''


def roots():
    """The installed programs under second names, with the guard: all tests run there, never in the installed ones."""
    global PSX, FCX
    (T / "pp").mkdir(exist_ok=True)
    (T / "pp/sitecustomize.py").write_text(GUARD, encoding="utf-8")
    (T / "a2/Microsoft/Windows/SendTo").mkdir(parents=True, exist_ok=True)
    if PS.is_dir():
        twin(PS, T / "inst", ("._pth", ".pdb", "update-result.json"))
        PSX = [str(T / "inst/python/python.exe")]
        ENV["PYTHONPATH"] = os.pathsep.join([str(T / "pp"), str(T / "inst/app")])
        ENV["APPDATA"] = str(T / "a2")
    if (FC / "app/FlowCraft.pyw").is_file():
        twin(FC, T / "fc", ("._pth", ".pdb"))
        FCX = [str(T / "fc/python/python.exe"), str(T / "fc/app/FlowCraft.pyw")]


PSX, FCX = [sys.executable], []


def suite_env(app, **k):
    e = {**os.environ, "APPDATA": str(T / "a2"), "PYTHONPATH": os.pathsep.join([str(T / "pp"), str(app), str(HERE / "lib")]), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "LOCALAPPDATA": str(T / "l2"), "PAPERSHELF_MODELS": str(T / "m2"), "CI": "true", **({} if WIN else {"HOME": str(T / "h")}), **k}
    e["PATH"] = str(T / "inst/tesseract") + os.pathsep + e.get("PATH", "")
    return e


def old_tests():
    import xml.etree.ElementTree as X
    if PS.is_dir():
        app = T / "inst/app"
        exe = str(T / "inst/python/python.exe")
    else:                                        # not on Windows: from the folder of the program
        app, exe = T / "inst/app", sys.executable
        import papershelf
        twin(Path(papershelf.__file__).parent, app / "papershelf")
    shutil.copytree(HERE / "papershelf", app, dirs_exist_ok=True)
    (T / "l2").mkdir(exist_ok=True)
    (T / "pt").mkdir(exist_ok=True)
    (T / "pp/kit_plug.py").write_text("""# the tests work in the temporary folder, and that one lies in AppData, where the program itself changes nothing
import tempfile
from papershelf import disk
disk.NEVER -= {x.lower() for x in __import__("pathlib").Path(tempfile.gettempdir()).parts}
""", encoding="utf-8")
    total, bad, skipped = 0, [], []
    files = sorted((app / "tests").glob("test_*.py"))
    for n, f in enumerate(files):
        x = T / f"j{n}.xml"
        try:
            r = subprocess.run([exe, "-m", "pytest", "-q", "-p", "no:cacheprovider", *(["--deselect", "tests/test_trust.py::test_the_change_and_the_way_back", "--deselect", "tests/test_quick.py::test_send_to_menu"] if WIN else []), "-p", "kit_plug", "--basetemp", str(T / "pt" / str(n)), f"--junitxml={x}", f"tests/{f.name}"], cwd=app, env=suite_env(app, **({"PAPERSHELF_MODELS": str(T / "m")} if f.stem in ("test_diagram", "test_page_document", "test_rewrite", "test_photo_sheet") else {})), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1200, **({"creationflags": 0x08000000} if WIN else {}))
            tail = r.stdout.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            bad.append(f"{f.stem}: not done after 20 minutes")
            print("T", end="", flush=True)
            continue
        if not x.is_file():
            bad.append(f"{f.stem}: did not run: {tail[-500:]}")
            print("X", end="", flush=True)
            continue
        got = 0
        for c in X.parse(x).getroot().iter("testcase"):
            total += 1
            e = c.find("failure") if c.find("failure") is not None else c.find("error")
            if e is not None:
                got += 1
                bad.append(f"{f.stem}::{c.get('name')}: {(e.get('message') or '')[:300]} … {(e.text or '')[-900:]}")
            elif c.find("skipped") is not None:
                skipped.append(f"{f.stem}::{c.get('name')}: {(c.find('skipped').get('message') or '')[:90]}")
        print("F" if got else ".", end="", flush=True)
    INFO["old tests, faults"], INFO["old tests, left out"] = [hide(b) for b in bad], [hide(b) for b in skipped]
    need(not bad, f"{total - len(bad)} of {total} hold. Faults: " + "; ".join(b.split(":")[0] + "::" + b.split("::")[-1].split(":")[0] for b in bad)[:700])
    return f"{total - len(skipped)} tests hold, {len(skipped)} left out"


def old_flowcraft(exe):
    if (FC / "app/FlowCraft.pyw").is_file():
        app, py_ = T / "fc/app", str(T / "fc/python/python.exe")
    else:
        app, py_ = T / "fc/app", sys.executable
        twin(FC / "flowcraft", app / "flowcraft")
        if (FC / "FlowCraft.pyw").is_file():
            shutil.copyfile(FC / "FlowCraft.pyw", app / "FlowCraft.pyw")
    shutil.copytree(HERE / "flowcraft", app, dirs_exist_ok=True)
    flags = ["--disable-gpu", "--disable-gpu-compositing", "--disable-software-rasterizer", "--disable-3d-apis"]
    (T / "pp").mkdir(exist_ok=True)
    extra = [str(T / "inst/app")] if PS.is_dir() else []
    (T / "pp/sitecustomize.py").write_text(GUARD + f"""
try:
    import os, sys
    sys.path += [p for p in {extra!r} if p not in sys.path]     # what the checks read files with; FlowCraft itself needs none of it
    os.environ.setdefault("SLOW", "4")
    _env = dict(os.environ)                      # a check may give FlowCraft another home; the browser keeps the real one
    from playwright.sync_api import BrowserType
    _go = BrowserType.launch
    def launch(self, **k):
        k.pop('channel', None)
        k.setdefault('env', _env)
        k.update(executable_path={str(exe)!r}, headless=True, args=[*(a for a in (k.get('args') or []) if {WIN!r} is False or a != '--no-sandbox'), *{flags!r}])
        return _go(self, **k)
    BrowserType.launch = launch
except Exception:
    pass
""", encoding="utf-8")
    node = next(iter((HERE / "lib/playwright/driver").glob("node*")), None) or shutil.which("node")
    if "node" not in str(node) or not Path(node).is_file():
        import playwright
        node = Path(playwright.__file__).parent / "driver/node"
    bad, good = [], 0
    for f in [*sorted((app / "checks").glob("test_*.py")), *sorted((app / "checks").glob("test_*.mjs"))]:
        if f.name in ("test_windows.py",):       # it opens and closes real windows
            continue
        try:
            r = subprocess.run([py_, str(f)] if f.suffix == ".py" else [str(node), str(f)], cwd=app, env=suite_env(app, PAPERSHELF_MODELS=str(T / "m3")), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1200, **({"creationflags": 0x08000000} if WIN else {}))
            o = r.stdout.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            bad.append(f"{f.name}: not done after 20 minutes")
            print("T", end="", flush=True)
            continue
        if r.returncode:
            w = [l for l in o.splitlines() if re.match(r"(?:WRONG|FAIL|not ok|Traceback|\w*Error)", l.strip())]
            bad.append(f"{f.name}: {' | '.join(w)[:700]} … {o[-500:]}")
        else:
            good += 1
        print("F" if r.returncode else ".", end="", flush=True)
    INFO["old FlowCraft checks, faults"] = [hide(b) for b in bad]
    need(not bad, f"{good} files of checks hold, {len(bad)} do not: " + ", ".join(b.split(":")[0] for b in bad))
    return f"{good} files of checks hold"


def real_library():
    """How your own library stands, in numbers only: no name, no title, no word of a file."""
    lib = Path.home() / "Papershelf"
    if not (lib / "data/library.js").is_file():
        raise Skip("no library was found in the usual place")
    P_ = json.loads((lib / "data/library.js").read_text(encoding="utf-8").split("=", 1)[1][:-1])["papers"]
    of = {}
    try:
        of = json.loads((lib / "data/facts.js").read_text(encoding="utf-8").split("=", 1)[1].rsplit(";", 1)[0])["of"]
    except (OSError, ValueError):
        pass
    from collections import Counter
    now = time.strftime("%Y-%m-%d")
    coming = [(d[0], d[1]) for f in of.values() for d in f.get("dates", []) if d[0] >= now]
    INFO["your library in numbers"] = {"books": len(P_), "kinds": Counter(p.get("kind") for p in P_), "what": Counter(p.get("what") for p in P_), "scanned": sum(bool(p.get("scanned")) for p in P_), "scans with pages nobody could read": sum(bool(p.get("unread")) for p in P_), "titles from the file name": sum(p.get("title_source") == "file name" for p in P_), "without a subject": sum(p.get("subject") in ("Unsorted", "", None) for p in P_), "private": sum(bool(p.get("private")) for p in P_),
                                       "figures": sum(i["kind"] == "figure" for p in P_ for i in p["items"]), "tables": sum(i["kind"] == "table" for p in P_ for i in p["items"]), "coming days found": len(coming), "of them told": sum(r == "ends" for _, r in coming), "calendars and invitations": sum(bool(f.get("agenda")) for f in of.values()), "invitations": sum(bool((f.get("agenda") or {}).get("to_whom")) for f in of.values()), "largest file of the library MB": round((lib / "library.db").stat().st_size / 1e6)}
    from papershelf import forms
    INFO["your library in numbers"]["your name is known to Warqa"] = bool(forms.me(lib)["facts"].get("name"))
    return f"{len(P_)} books, looked at from outside, in numbers only"


def keep():
    (OUT / "results.json").write_text(json.dumps({"kit": KIT, "info": INFO, "tests": R}, ensure_ascii=False, indent=1), encoding="utf-8")


def computer():
    from papershelf import __version__, report
    INFO["papershelf"] = __version__
    try:
        INFO["flowcraft"] = re.search(r'__version__ = "([^"]+)"', (FC / "app/flowcraft/__init__.py").read_text(encoding="utf-8"))[1]
    except OSError:
        INFO["flowcraft"] = ""
    INFO["system"] = f"{platform.system()} {platform.release()} {platform.version()}"
    INFO["threads"] = os.cpu_count()
    INFO["free GB"] = round(shutil.disk_usage(T).free / 1e9)
    lib = Path.home() / "Papershelf"
    if (lib / "library.db").is_file():          # the report of the app itself: it holds no name, folder or title
        try:
            INFO["report"] = hide(report.build(lib, None, {}, "kit"))
        except Exception as e:
            INFO["report"] = hide(f"the report could not be made: {type(e).__name__} {e}")
    v = tuple(int(x) for x in __version__.split("."))
    need(__version__ == FOR or os.environ.get("KIT_ANY"), f"this is Papershelf {__version__}; the kit was made for {FOR}. Update Papershelf first, then run it again")
    return f"Papershelf {__version__}, FlowCraft {INFO['flowcraft'] or 'is not installed'}"


def make_library():
    invent()
    more()
    from PIL import Image
    im = logo_wall()
    im.save(T / "Documents of Salma/Our friends.png")
    n = borrow()
    t = time.perf_counter()
    roots()
    r = subprocess.run([*PSX, "-m", "papershelf", "build", str(T / "Documents of Salma"), "-o", str(T / "lib")], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600, **({"creationflags": 0x08000000} if WIN else {}))
    need(r.returncode == 0, r.stdout.decode("utf-8", "replace")[-700:])
    from papershelf import __version__
    (T / "lib/ready.json").write_text(json.dumps({"version": __version__, "uses": ["study"], "set": "2027-01-01"}))
    k = json.loads((T / "lib/data/library.js").read_text(encoding="utf-8").split("=", 1)[1][:-1])["papers"]
    import everyday
    want = 8 + 2 + len(everyday.DOCS)
    need(len(k) == want, f"{len(k)} books of {want}")
    return f"{want} books in {time.perf_counter() - t:.0f} s, {n} parts of models found"


BRANDS = ["Norvila", "Tekora", "Bluefin", "Ostrava", "Quantis", "Marlowe", "Zephyra", "Kobalt"]


def logo_wall():
    """Eight invented logos on a wall, each with its name below."""
    from PIL import Image, ImageDraw, ImageFont
    from papershelf import press as fonts
    f = lambda n, b="": ImageFont.truetype(str(fonts.FONTS / f"DejaVuSans{b}.ttf"), n)
    C = ["#d1382c", "#1b6fd1", "#0a7d46", "#7a2fb0", "#e08a00", "#0f7f8c", "#b01d5a", "#34495e"]
    im = Image.new("RGB", (1000, 640), "#efe6d6")
    d = ImageDraw.Draw(im)
    d.text((280, 30), "Our good friends", fill="#222", font=f(40, "-Bold"))
    for k in range(8):
        x, y = 40 + (k % 4) * 240, 130 + (k // 4) * 240
        d.rounded_rectangle((x, y, x + 200, y + 200), 12, fill="white", outline="#cfc6b6")
        X, Y, s, c = x + 55, y + 22, 90, C[k]
        if k % 4 == 0:
            d.ellipse((X, Y, X + s, Y + s), fill=c)
            d.rectangle((X + 38, Y + 18, X + 52, Y + 72), fill="white")
        elif k % 4 == 1:
            d.polygon([(X + 45, Y), (X + s, Y + s), (X, Y + s)], fill=c)
        elif k % 4 == 2:
            d.rounded_rectangle((X, Y, X + s, Y + s), 18, fill=c)
            d.ellipse((X + 27, Y + 27, X + 63, Y + 63), fill="#ffd84d")
        else:
            d.rectangle((X, Y, X + 40, Y + s), fill=c)
            d.rectangle((X + 50, Y + 27, X + s, Y + s), fill="#222")
        w = d.textlength(BRANDS[k], font=f(24))
        d.text((x + 100 - w / 2, y + 140), BRANDS[k], fill="#111", font=f(24))
    return im


def logos_(B):
    """Found, cleaned and named in the invented library, and seen by FlowCraft. Then your own files, in numbers only."""
    from PIL import Image
    page(B, "#/logos", 1.5)
    t = time.perf_counter()
    B.press("Look for logos")
    B.till("/Every file was looked at/.test(document.querySelector('main').innerText)", 420, "the search for logos did not end")
    secs = time.perf_counter() - t
    box = T / "x/Logos and brands"
    have = {f.stem for f in box.glob("*.png")}
    B.shot("logos")
    B.press("On a dark ground")
    time.sleep(.5)
    B.shot("logos on a dark ground")
    need(set(BRANDS) <= have, f"found {sorted(have)[:20]}")
    for n in BRANDS:
        with Image.open(box / f"{n}.png") as im:
            need(im.mode == "RGBA" and min(im.size) > 250 and im.getpixel((1, im.height - 2))[3] < 30 or n in ("Tekora", "Ostrava", "Marlowe", "Kobalt"), f"{n} still has its background: {im.size}")
    if any(r["name"] == "FlowCraft starts" and r["ok"] for r in R):
        r = urllib.request.Request(f"http://127.0.0.1:{F}/api/logos", headers={"Referer": f"http://127.0.0.1:{F}/"})
        try:
            rows = {x["name"] for x in json.loads(urllib.request.urlopen(r, timeout=20).read())["rows"]}
            INFO["FlowCraft sees the logos"] = set(BRANDS) <= rows
        except OSError as e:
            INFO["FlowCraft sees the logos"] = f"no: {e} (it needs FlowCraft 2.7)"
    more_ = ""
    lib = Path.home() / "Papershelf"
    if not QUICK and (lib / "data/library.js").is_file():
        from papershelf import logos
        P_ = json.loads((lib / "data/library.js").read_text(encoding="utf-8").split("=", 1)[1][:-1])["papers"]
        n, k, how, t = 0, 0, {}, time.perf_counter()
        for m, f, _ in logos._files(lib, P_):
            try:
                n += 1
                for im, _p, sheet in logos.views(f):
                    for o in logos.spots(im, sheet):
                        k += 1
                        how[o["how"]] = how.get(o["how"], 0) + 1
            except Exception as e:
                how["fault " + type(e).__name__] = how.get("fault " + type(e).__name__, 0) + 1
            if time.perf_counter() - t > 420:
                break
        each = (time.perf_counter() - t) / max(1, n)
        INFO["logos in your own files, in numbers"] = {"files": n, "places": k, "how": how, "seconds for a file": round(each, 1)}
        more_ = f"; in {n} files of yours {k} places, {each:.1f} s for a file (only counted, nothing kept)"
    return f"{len(have)} logos in {secs:.0f} s, all 8 names right" + more_


def voice_(B):
    """Warqa's natural voice: is it quick enough here, and does it sound? Three short sound files are kept for listening."""
    import wave
    from papershelf import voice
    if not voice.ready():
        raise Skip("the natural voice is not here")
    out, say_ = {}, {"en": "Good morning. I looked at your library, and everything is in its place.", "fr": "Bonjour. J'ai regardé votre bibliothèque, et tout est à sa place.", "ar": "صباح الخير. نظرت إلى مكتبتك، وكل شيء في مكانه."}
    voice.say("Hello.", "en")                            # the first time it is opened
    for lang, t in say_.items():
        for who in ("F1", "F5", "M1") if lang == "en" else ("F1",):
            a = time.perf_counter()
            b = voice.say(t, lang, who)
            took = time.perf_counter() - a
            with wave.open(io.BytesIO(b)) as w:
                n, rate = w.getnframes(), w.getframerate()
                x = np.frombuffer(w.readframes(n), "<i2").astype(float) / 32768
            out[f"{lang} {who}"] = {"seconds of sound": round(n / rate, 1), "seconds to make": round(took, 1), "loudness": round(float((x ** 2).mean() ** .5), 3)}
            if who == "F1":
                (OUT / f"voice {lang}.wav").write_bytes(b)
    INFO["voice"] = out
    need(all(1.5 < v["seconds of sound"] < 14 and .01 < v["loudness"] < .5 for v in out.values()), f"the sound is not right: {out}")
    slow = max(v["seconds to make"] / v["seconds of sound"] for v in out.values())
    voice._S.clear()
    return f"she makes one second of speech in {slow:.2f} s" + (" (too slow for this computer)" if slow > 1 else "")


def open_app(B):
    from papershelf import gate
    t = time.perf_counter()
    start("papershelf", [*PSX, "-m", "papershelf", "serve", str(T / "lib"), "--port", str(P), "--no-browser"])
    answers(P)
    a = time.perf_counter() - t
    B.go(gate.address(f"http://127.0.0.1:{P}/", gate.key(T / "lib"), "list.html"))
    B.till("document.querySelector('main')&&document.querySelector('main').innerText.length>40")
    b = time.perf_counter() - t - a
    calm(B)
    B.clean("the first page")
    return f"the program answers after {a:.1f} s, the first page stands after {b:.1f} s more"


def calm(B):
    for _ in range(3):
        n = B.js("(()=>{let n=0;for(const e of document.querySelectorAll('button,a'))if(e.offsetWidth&&['I understand','I agree','Accept','Later','Not now','Sleep again','Good'].includes(e.innerText.trim())){e.click();n++}return n})()")
        time.sleep(.4)
        if not n:
            break


def page(B, h, wait=1.2):
    B.js(f"location.hash={json.dumps(h)}")
    time.sleep(wait)
    calm(B)


def book_of(name):
    return next(p for p in json.loads((T / "lib/data/library.js").read_text(encoding="utf-8").split("=", 1)[1][:-1])["papers"] if p["file"] == name)


def everyday_papers(B):
    import everyday
    g, a, m = everyday.judge(T / "lib")
    INFO["everyday papers"] = m
    need(g == a, f"{g} of {a} expectations hold. " + "; ".join(m)[:600])
    return f"{a} expectations hold: dates told, titles, kinds"


def everyday_words(B):
    import everyday
    g, a, m = everyday.ask()
    INFO["everyday words"] = m
    need(g == a, f"{g} of {a} understood. " + "; ".join(m)[:600])
    return f"{a} sentences in three languages understood without a model"


def trail(B):
    for p in ("#/files", "#/figures", "#/writing"):
        page(B, p, 1.4)
    B.press("Back", "document.querySelector('#trail')")
    time.sleep(1)
    need(B.js("location.hash") == "#/figures", f"Back led to {B.js('location.hash')}")
    B.press("Back", "document.querySelector('#trail')")
    time.sleep(1)
    need(B.js("location.hash") == "#/files", "Back a second time did not lead to Files")
    B.press("What can I do here?", "document.querySelector('#trail')")
    B.till("document.querySelector('.whatbox')&&document.querySelector('.whatbox').innerText.length>60")
    B.js("document.querySelector('.whatbox').close()")
    B.clean("the way back")


def rebuilt(B):
    from papershelf import eyes as e
    if not (T / "m/eyes").is_dir() or get_in(B, "api/eyes").get("ready") is not True:
        raise Skip("the part “Reading photos and formulas” is not here")
    out = []
    pdf, pic = book_of("lesson with figures.pdf"), book_of("steps of a program.png")
    for name, pid, n, words in (("a photo of a sheet", book_of("photo of a sheet.jpg")["id"], 1, ["lighthouse", "horizon"]), ("one figure of a PDF", pdf["id"], 10001, []), ("a diagram", pic["id"], 1, ["Read the file", "Check the names", "Ask the reader"])):
        page(B, f"#/remake/{pid}?page={n}", 1.5)
        t = time.perf_counter()
        B.press("Rebuild this")
        B.till("[...document.querySelectorAll('main button')].some(b=>b.innerText.trim()==='Undo')||document.querySelector('main .bad')", 600)
        time.sleep(1)
        B.shot("rebuilt " + name)
        m = json.loads((T / f"lib/remade/{pid}-{n}.json").read_text(encoding="utf-8"))
        said = " ".join("".join(r.get("t", "") for r in ln["runs"]) for i in m["items"] if i["type"] == "text" for ln in i["lines"])
        need(all(w in said for w in words), f"{name}: the words read are “{said[:200]}”")
        out.append(f"{name} {time.perf_counter() - t:.0f} s")
    off = "[...document.querySelectorAll('main button')].find(b=>b.innerText.trim()==='Undo').disabled"
    need(B.js(off), "Undo is on before anything was changed")
    r = B.js("(()=>{const e=[...document.querySelectorAll('main svg [data-id]')].find(e=>e.tagName==='text'||e.querySelector('text'));const r=e.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2,e.dataset.id]})()")
    pos = lambda: B.js(f"(()=>{{const r=document.querySelector('main svg [data-id=\"{r[2]}\"]').getBoundingClientRect();return Math.round(r.left)}})()")
    a = pos()
    for ty, dx, b in (("mousePressed", 0, 1), ("mouseMoved", 30, 1), ("mouseMoved", 60, 1), ("mouseReleased", 60, 0)):
        B.do("Input.dispatchMouseEvent", type=ty, x=r[0] + dx, y=r[1], button="left", buttons=b, clickCount=1)
    time.sleep(.5)
    b = pos()
    B.press("Undo")
    time.sleep(.4)
    c = pos()
    need(abs(b - a) > 30 and abs(c - a) < 3, f"moved from {a} to {b}, after Undo {c}")
    B.clean("the rebuilt pages")
    return ", ".join(out) + "; Undo works"


def everything(B):
    from press import press_everything
    w = get_in(B, "api/pen", {"do": "save", "text": "# Un cours\n\nTexte avec un erreur et et une formule $x^2$.", "title": "Cours", "lang": "fr"})["id"]
    s = get_in(B, "api/studio", {"do": "keepsheet", "sheet": {"head": {"lang": "fr"}, "look": {}, "items": [{"text": "Résoudre $x^2 = 9$.", "points": "3"}]}})["id"]
    pdf = book_of("lesson with figures.pdf")["id"]
    L = [f"paper/{pdf}", f"paper/{book_of('photo of a sheet.jpg')['id']}", f"paper/{book_of('Marks of the class.csv')['id']}", f"remake/{pdf}?page=1", f"writing/{w}", f"sheet/{s}", f"calendar/from/{book_of('exam plan.txt')['id']}", *(f"{x}/{pdf}" for x in ("quick", "family", "cards", "versus", "theatre", "steps"))]
    L += "today documents figures tables equations files files?see=find files?see=copies files?see=space files?see=history files?see=folders files?see=whole quick quick?task=convert quick?task=extract quick?task=rebuild quick?task=pdf quick?task=compare writing sheet sheet/new templates figure research research/check research/table code code/hub calendar reminders spirit mail mail/accounts minds pictures ready care power settings together help about legal recall explore ghosts time map galaxy city colours album play topics references".split()

    def go(r):
        if not B.js("!!document.querySelector('main')&&!!window.App"):
            B.go(f"http://127.0.0.1:{P}/list.html")
            time.sleep(1)
        B.js("location.hash='#/x'+Date.now()")
        B.js(f"location.hash={json.dumps('#/' + r)}")
        time.sleep(.6)
        calm(B)
    n, bad = press_everything(B, L, go, lambda: (T / "papershelf.log").read_text("utf-8", "replace"), step=lambda r: print(".", end="", flush=True))
    INFO["faults after a press"] = [hide(x) for x in bad]
    B.errors = []
    need(not bad, f"{n} buttons pressed, {len(bad)} faults: " + " || ".join(bad)[:800])
    return f"{n} buttons on {len(L)} pages pressed, no fault"


PAGES = "today documents figures files files?see=copies files?see=history quick writing sheet templates figure research research/check code calendar reminders mail/accounts minds pictures ready care power settings together help about legal explore spells".split()


def pages(B):
    bad, slow = [], []
    for p in PAGES:
        t = time.perf_counter()
        B.js(f"location.hash={json.dumps('#/' + p)}")
        time.sleep(.5)
        try:
            B.till("document.querySelector('main').innerText.trim().length>15&&!document.querySelector('main progress')", 15)
        except AssertionError:
            slow.append(p)
        s = time.perf_counter() - t
        if s > 4 and p not in slow:
            slow.append(f"{p} {s:.0f} s")
        calm(B)
        if B.errors:
            bad.append(f"{p}: {B.errors[0][:200]}")
            B.errors = []
        if p in ("today", "documents", "writing", "ready", "power", "pictures", "together", "help"):
            B.shot("page " + re.sub(r"\W", " ", p))
    need(not bad, "; ".join(bad))
    return f"{len(PAGES)} pages without a fault" + (f". Slow or still working: {', '.join(slow)}" if slow else "")


def tongues(B):
    bad = []
    for l in ("fr", "ar"):
        (T / "lib/look.json").write_text(json.dumps({"lang": l}))
        B.do("Page.reload")
        time.sleep(2)
        for p in ("writing", "help", "files"):
            page(B, "#/" + p)
            if B.errors:
                bad.append(f"{l} {p}: {B.errors[0][:200]}")
                B.errors = []
        page(B, "#/writing")
        need(B.js("document.querySelector('main').innerText").find({"fr": "exercices", "ar": "تمارين"}[l]) >= 0, f"{l}: the page is not translated")
        B.shot("language " + l)
    (T / "lib/look.json").write_text(json.dumps({"lang": "en"}))
    B.do("Page.reload")
    time.sleep(2)
    calm(B)
    need(not bad, bad)
    return "French and Arabic"


def small(B):
    B.size(390, 800)
    wide = []
    for p in ("today", "writing", "figure", "files"):
        page(B, "#/" + p, .9)
        w = B.js("document.documentElement.scrollWidth")
        if w > 392:
            wide.append(f"{p} {w}")
    B.size(1280, 860)
    need(not wide, "too wide: " + str(wide))


def search(B):
    for q, w in (("resistor", "circuits"), ("انكسار", "الضوء"), ("facture", "20817")):
        page(B, "#/search?q=" + q, 1.5)
        B.till(f"document.querySelector('main').innerText.includes({json.dumps(w)})", 12, f"“{q}” was not found")
    B.clean("search")


def scan(B):
    page(B, "#/search?q=lighthouse", 1.5)
    B.till("/lighthouse stands on a/i.test(document.querySelector('main').innerText)&&/horizon/i.test(document.querySelector('main').innerText)", 15, "the words of the photo were not read")


def how(B):
    B.js("Spirit.open()")
    time.sleep(1.2)
    for q, w in (("How do I draw an exam figure?", "Draw the figure"), ("comment ranger mon dossier", "Mettre en ordre"), ("كيف أصحح الأخطاء في نص", "الكتابة")):
        (T / "lib/look.json").write_text(json.dumps({"lang": "en"}))
        B.put("document.querySelector('#wq textarea')", q, True)
        time.sleep(2)
    B.till("document.querySelector('#wq').innerText.includes('Draw the figure')", 10, "she did not answer “How do I draw an exam figure?”")
    B.shot("Warqa how")
    B.press("Close", "document.querySelector('#wq')")
    B.clean("Warqa")


QUESTIONS = [("What is the voltage across a resistor?", "product|resistance|R I|U ="), ("When do I have to pay the electricity bill?", "day"), ("Quand est mon rendez-vous à l'hôpital ?", "day2"), ("Who is present in the meeting?", "Karim"), ("متى ينتهي أجل إيداع الملفات؟", "."), ("What is the index of refraction of glass?", "1[.,]5"), ("What is the capital of Exampleland?", "not|n't|no ")]


def talk(B, text):
    x = B.js(f"(async()=>{{const r=await fetch('api/spirit',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{do:'ask',text:{json.dumps(text)},lang:'en'}})}});return (await r.text()).slice(0,20000)}})()", 600)
    rows = [json.loads(l) for l in x.splitlines() if l.startswith("{")]
    return "".join(str(r.get("t") or r.get("word") or "") for r in rows) or "".join(str(r.get("say") or "") for r in rows), rows


def answer(B):
    import everyday
    s = get_in(B, "api/spirit?wide")
    if not s.get("ready"):
        raise Skip("no mind is on this computer")
    INFO["answers"], good, secs = [], 0, []
    for q, w in QUESTIONS:
        t = time.perf_counter()
        a, rows = talk(B, q)
        d = time.perf_counter() - t
        want = {"day": str(everyday.D(9).day), "day2": str(everyday.D(11).day)}.get(w, w)
        ok = bool(re.search(want, a, re.I))
        good += ok
        secs.append(d)
        INFO["answers"].append({"q": q, "a": hide(a)[:700], "right": ok, "secs": round(d, 1), "raw": "" if a else hide(json.dumps(rows, ensure_ascii=False))[:700]})
        print("+" if ok else "-", end="", flush=True)
    say(" ")
    return f"{s.get('mind')}: {good} of {len(QUESTIONS)} right, {sorted(secs)[len(secs) // 2]:.0f} s for an answer. The answers are in the results"


def get_in(B, u, d=None, wait=120):
    r = B.js(f"(async()=>{{const r=await fetch({json.dumps(u)},{json.dumps({'method': 'POST', 'headers': {'Content-Type': 'application/json'}, 'body': json.dumps(d)}) if d is not None else '{}'});return [r.status,await r.text()]}})()", wait)
    need(r[0] == 200, f"{u} {str(d)[:80]}: {r[0]} {r[1][:300]}")
    return json.loads(r[1])


SAY = "[...document.querySelectorAll('dialog[open] textarea,main textarea')].find(e=>/Say which figure/.test(e.getAttribute('aria-label')||e.labels&&e.labels[0]&&e.labels[0].innerText||''))"
TXT = "[...document.querySelectorAll('dialog[open] textarea,main textarea')].find(e=>/figure as text/.test(e.getAttribute('aria-label')||e.labels&&e.labels[0]&&e.labels[0].innerText||''))"


def figures(B):
    page(B, "#/figure", 1.5)
    if B.js("[...document.querySelectorAll('main button')].some(b=>/let it draw here/.test(b.innerText))"):
        B.press("Yes, let it draw here")
    B.till(TXT, 15, "FlowCraft's figures are not here: " + str(B.js("document.querySelector('main').innerText"))[:300])
    bad = []
    for q, w in (("A circuit with a 12 V battery, R1 = 4 Ω in series with R2 = 6 Ω and R3 = 3 Ω in parallel", "2 A"), ("Dessine un automate qui accepte les mots qui se terminent par ab", "ends with ab"), ("ارسم شجرة بحث بالقيم 50 30 70 20", "bst"), ("logic circuit S = A.B + !C", "kind: logic"), ("graphe A-B 4, A-C 2, B-C 1", "kind: graph")):
        B.put(SAY, q)
        B.press("Draw the figure")
        time.sleep(.6)
        B.press("With the answers")
        time.sleep(.3)
        t = B.js(f"import('/together/maker.js').then(m=>({TXT}).value+' '+JSON.stringify(m.solve(m.read(({TXT}).value),'en')).replace(/\\u00a0/g,' '))")
        if w not in t:
            bad.append(q)
        if q.startswith("A circuit"):
            B.shot("exam figure")
    B.clean("the exam figures")
    need(not bad, f"not right: {bad}")


def exam(B):
    page(B, "#/figure", 1.5)
    if B.js("[...document.querySelectorAll('main button')].some(b=>/let it draw here/.test(b.innerText))"):
        B.press("Yes, let it draw here")
    B.till(SAY + "!=null", 20, "the page of exam figures has no field")
    B.put(SAY, "A circuit with a 12 V battery and R1 = 4 Ω in series with R2 = 6 Ω")
    B.press("Draw the figure")
    time.sleep(.6)
    B.press("Put it into an exercise sheet")
    B.till("location.hash.includes('#/sheet/')", 15, "no sheet came")
    time.sleep(1.5)
    calm(B)
    B.put("[...document.querySelectorAll('main textarea')].find(e=>/Text of the exercise/.test(e.getAttribute('aria-label')||e.labels&&e.labels[0]&&e.labels[0].innerText||''))", "Calculate the current of the battery.")
    time.sleep(1.5)
    sid = B.js("location.hash.split('/').pop()")
    B.shot("exercise sheet")
    B.press("Versions and answers")
    B.press("Make the versions")
    v = None
    for _ in range(40):
        time.sleep(.7)
        v = json.loads((T / f"lib/sheets/{sid}.json").read_text(encoding="utf-8")).get("versions")
        if v:
            break
    need(v, "no version B")
    for _ in range(40):                          # the page gives the figures of the versions their own values a moment later
        a, b = (json.loads((T / f"lib/sheets/{i}.json").read_text(encoding="utf-8"))["items"][0]["figures"][0]["exam"] for i in (sid, v[0]["id"]))
        if a != b:
            break
        time.sleep(.5)
    need(a != b, "version B has the same values")
    n = len(list((T).rglob("*.pdf")))
    t = time.perf_counter()
    get_in(B, "api/studio", {"do": "printsheet", "sid": sid})
    for _ in range(80):
        w = get_in(B, "api/work")
        if not w.get("busy") and len(list(T.rglob("*.pdf"))) > n:
            break
        time.sleep(.5)
    L = [f for f in T.rglob("*.pdf") if f.stat().st_size > 2000]
    need(len(L) > n, "no PDF was made")
    f = max(L, key=lambda f: f.stat().st_mtime)
    shutil.copyfile(f, OUT / "exam sheet.pdf")
    B.clean("the sheet")
    return f"version B: {b.splitlines()[-1]}; PDF in {time.perf_counter() - t:.0f} s"


def desk(B):
    r = get_in(B, "api/pen", {"do": "save", "text": "# Un cours\n\nLa loi d'Ohm : $U = R I$.\n\n- un\n- deux\n\nUn elève et et un professeur.", "title": "Cours", "lang": "fr"})
    page(B, "#/writing/" + r["id"], 2.5)
    B.shot("writing desk")
    done = []
    for to in ("docx", "pdf", "tex", "pptx"):
        try:
            x = get_in(B, "api/pen", {"do": "make", "id": r["id"], "to": to, "take": True}, 180)
            need(x.get("file"), "no file")
            done.append(to)
        except Exception as e:
            done.append(f"{to} FAILED {str(e)[:160]}")
    B.clean("the writing desk")
    need("FAILED" not in str(done), done)
    return ", ".join(done)


def power(B):
    from papershelf import __version__  # noqa: F401
    x = get_in(B, "api/power")
    INFO["power"] = json.loads(hide(json.dumps(x, ensure_ascii=False)))[:1] if isinstance(x, list) else {k: v for k, v in x.items() if isinstance(v, (str, int, float, bool, dict))}
    return "kept in the results"


def shelves(B):
    B.go(f"http://127.0.0.1:{P}/index.html")
    time.sleep(5)
    calm(B)
    where = B.js("location.pathname")
    B.shot("shelves without the graphics card")
    B.clean("the shelves")
    return "the plain pages came instead, as they should without a graphics card" if "list" in where else "the shelves opened"


# ---------- FlowCraft ----------
def draw_app(B):
    need((FC / "app/FlowCraft.pyw").is_file() or os.environ.get("KIT_FLOWCRAFT"), "FlowCraft is not installed")
    t = time.perf_counter()
    if (FC / "app/FlowCraft.pyw").is_file():
        start("flowcraft", [*FCX, "serve", "--port", str(F), "--folder", str(T / "drawings")])
    else:
        start("flowcraft", [sys.executable, "-m", "flowcraft", "serve", "--port", str(F), "--folder", str(T / "drawings")], FC)
    answers(F)
    for _ in range(40):                          # Papershelf sees the card of the FlowCraft of this test
        if (T / "l/FlowCraftApp/together.json").is_file():
            break
        time.sleep(.3)
    return f"answers after {time.perf_counter() - t:.1f} s"


def draw_pages(B):
    bad = []
    for p in ("", "flowcraft-pro.html?new=1", "flowcraft-photo.html", "flowcraft-poster.html", "flowcraft-schema.html", "flowcraft-proto.html", "flowcraft-data.html", "flowcraft-about.html"):
        B.go(f"http://127.0.0.1:{F}/{p}")
        time.sleep(1.5)
        if B.errors:
            bad.append(f"{p or 'hub'}: {B.errors[0][:200]}")
            B.errors = []
        if not p:
            B.shot("FlowCraft hub")
    need(not bad, bad)
    return "8 pages without a fault"


def pro(B):
    B.go(f"http://127.0.0.1:{F}/flowcraft-pro.html?new=1")
    B.till("typeof makeDiagram==='function'")
    time.sleep(1)


def words(B):
    pro(B)
    B.js("makeDiagram('words')")
    B.till("document.querySelector('#fcMake .chips button')")
    B.js("document.querySelector('#fcMake .chips button').click()")
    B.till("document.querySelector('#fcMake .see svg')")
    time.sleep(.5)
    B.shot("FlowCraft diagram from words")
    B.press("Put it on the page", "document.querySelector('#fcMake')")
    B.till("state.shapes.length>3", 10, "nothing came onto the page")
    n = B.js("[state.shapes.length,state.conns.length]")
    time.sleep(3)
    L = list((T / "drawings").glob("*.flowcraft"))
    B.clean("a diagram from words")
    need(L, "the drawing was not saved")
    return f"{n[0]} shapes, {n[1]} arrows, saved"


def stencil(B):
    pro(B)
    B.js("(()=>{const a=(t,x,y,w,h,o)=>{const s=makeShape({t,w,h},0,0);Object.assign(s,{x,y},o);state.shapes.push(s)};a('ellipse',100,100,400,400,{fill:'none',stroke:'#000000',strokeW:34,text:''});a('text',150,225,300,150,{text:'BOA',fontSize:120,bold:true,fill:'none',stroke:'none',tColor:'#000000'});renderAll();makeStencil()})()")
    ready = "/Cutting way/.test((document.querySelector('#fcSt .notes')||{}).innerText)"
    B.till(ready, 60)
    t = time.perf_counter()
    B.put("document.querySelector('#fcSt [data-k=size]')", "440")
    B.put("document.querySelector('#fcSt [data-k=kind]')", "plate")
    time.sleep(.5)
    B.till(ready + "&&!/Working/.test(document.querySelector('#fcSt').innerText)&&/bridge/.test(document.querySelector('#fcSt .notes').innerText)", 90)
    s = time.perf_counter() - t
    B.shot("FlowCraft stencil")
    B.press("Save DXF", "document.querySelector('#fcSt')")
    L = []
    for _ in range(50):
        L = list((T / "down").glob("*.dxf"))
        if L:
            break
        time.sleep(.2)
    need(L, "no DXF was saved")
    time.sleep(.5)
    d = L[0].read_text()
    X = [float(x) for x in re.findall(r"\nVERTEX\n8\nCUT\n10\n([\d.-]+)", d.replace("\r", ""))]
    need(abs(max(X) - min(X) - 440) < 1, f"{max(X) - min(X):.1f} mm instead of 440")
    shutil.copyfile(L[0], OUT / "stencil 440 mm.dxf")
    B.clean("the stencil")
    return f"{s:.0f} s; the drawing is {max(X) - min(X):.1f} mm wide; " + B.js("document.querySelector('#fcSt .notes').innerText").replace("\n", " ")


def export(B):
    pro(B)
    B.js("makeDiagram('exam')")
    B.till("document.querySelector('#fcExText')")
    time.sleep(1)
    B.press("Put it on the page", "document.querySelector('#fcMake')")
    B.till("state.shapes.length>2")
    k = B.js("(()=>{const o=exportSVGString(false,1,{});return [o.w,o.h,o.str.length]})()")
    B.clean("a figure on the page")
    return f"SVG {k[0]} × {k[1]}"


def together(B):
    c = REAL / "FlowCraftApp/together.json"
    if not c.is_file():
        raise Skip("FlowCraft was never opened on this computer: open it once, so that Papershelf can see it")
    d = json.loads(c.read_text(encoding="utf-8"))
    need("exam" in d.get("does", []) and Path(d["maker"]).is_file(), "the card of FlowCraft is old: open the new FlowCraft once")
    p = OWN / "together.json"
    return f"FlowCraft {d['version']} is seen; Papershelf {json.loads(p.read_text(encoding='utf-8'))['version'] if p.is_file() else 'has no card yet: open it once'}"


def eyes(B):
    from papershelf import gate
    if B:
        B.go(gate.address(f"http://127.0.0.1:{P}/", gate.key(T / "lib"), "list.html"))
        time.sleep(1.5)
    s = get_in(B, "api/sight")
    INFO["eyes"] = {k: v.get("state") for k, v in s["parts"].items()}
    if s["parts"]["glance"]["state"] != "ok" and s["parts"]["sight"]["state"] != "ok" and s["parts"]["mini"]["state"] != "ok":
        raise Skip("they are not on this computer yet. In Papershelf: Eyes for pictures, bring the glance and Warqa's eyes, then run this kit again")
    get_in(B, "api/sight", {"do": "test"})
    last, end = "", time.time() + 45 * 60
    while time.time() < end:
        time.sleep(3)
        s = get_in(B, "api/sight")
        b = s.get("busy") or {}
        if not b.get("busy"):
            break
        w = f"{b.get('done')}/{b.get('total')}"
        if w != last:
            print(w, end=" ", flush=True)
            last = w
    else:
        INFO["eyes test"] = "not done after 45 minutes"
    INFO["eyes test"] = {"result": s.get("test"), "say": (s.get("busy") or {}).get("say"), "done": last}
    page(B, "#/pictures")
    B.shot("eyes test")
    need(s.get("test"), f"no result: {json.dumps(s.get('busy'))[:300]}")
    say(INFO["eyes test"]["say"] or "")
    return f"with {s.get('with') and s['with']['name']}: " + json.dumps(s["test"], ensure_ascii=False)[:500]


# ---------- the end ----------
def desktop() -> Path:
    if WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                p = Path(os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0]))
                if p.is_dir():
                    return p
        except OSError:
            pass
    p = Path.home() / "Desktop"
    return p if p.is_dir() else Path.home()


def book():
    e, n = html.escape, {k: sum(r["ok"] is k for r in R) for k in (True, False, None)}
    rows = "".join(f'<tr class="{ {True: "g", False: "b", None: "s"}[r["ok"]] }"><td>{ {True: "good", False: "FAILED", None: "left out"}[r["ok"]] }</td><td>{e(r["name"])}</td><td>{r["secs"]} s</td><td>{e(r["note"])}</td></tr>' for r in R)
    pics = "".join(f'<figure><img src="{e(f.name)}" alt=""><figcaption>{e(f.stem)}</figcaption></figure>' for f in sorted(OUT.glob("*.jpg")))
    (OUT / "Read me first.html").write_text(f'<!doctype html><meta charset="utf-8"><title>Test results</title><style>body{{font:15px/1.5 sans-serif;margin:24px;max-width:1100px}}td{{border-top:1px solid #ccc;padding:5px 10px;vertical-align:top}}.b td:first-child{{color:#b00;font-weight:700}}.s{{color:#666}}img{{width:100%;border:1px solid #ccc}}figure{{margin:18px 0}}pre{{background:#f3f3f3;padding:12px;overflow:auto}}</style><h1>{n[True]} good, {n[False]} failed, {n[None]} left out</h1><table>{rows}</table><h2>This computer</h2><pre>{e(json.dumps(INFO, ensure_ascii=False, indent=1).replace(chr(92) + "n", chr(10)))}</pre>{pics}', encoding="utf-8")


def finish(B):
    if B:
        B.end()
    for p in RUN:
        p.terminate()
    for p in RUN:
        try:
            p.wait(10)
        except Exception:
            p.kill()
    for n in ("papershelf", "flowcraft"):
        f = T / f"{n}.log"
        if f.is_file():
            (OUT / f"{n}.log.txt").write_text(re.sub(r"/enter/\S+", "/enter/…", hide(f.read_text("utf-8", "replace")))[-60000:], encoding="utf-8")
    if B:
        INFO["messages of the browser"] = sorted(set(B.bad))[:40]
    keep()
    book()
    z = desktop() / f"Papershelf test results {time.strftime('%Y-%m-%d %H-%M')}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        for x in sorted(OUT.iterdir()):
            f.write(x, x.name)
    os.chdir(Path.home())
    if WIN:
        try:
            import winreg

            def away(k):
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, k, 0, winreg.KEY_ALL_ACCESS) as h:
                    while True:
                        try:
                            away(k + "\\" + winreg.EnumKey(h, 0))
                        except OSError:
                            break
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, k)
            away(r"Software\PapershelfTestKit")
        except OSError:
            pass
    for _ in range(5):
        shutil.rmtree(T, ignore_errors=True)
        if not T.exists():
            break
        time.sleep(1)
    return z


def main():
    say("\nTest of Papershelf and FlowCraft on this computer\n")
    say("It uses invented documents only. Your files, mail and keys are not opened, and nothing is sent. Of your own library it takes some numbers.")
    say("The graphics card is not used. You can go on working, but it is quicker if you wait. Ctrl+C stops it, and what is done is kept.\n")
    if not QUICK:
        say("First it fetches the parts that are missing (up to about 4 GB, only the first time). They stay in Papershelf.")
        say("Then it tests everything, old and new. This takes one to two hours. Plug the computer in and leave this window open.\n")
        if WIN:                                  # the computer does not fall asleep in the middle
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    B = None
    try:
        if not test("This computer and the versions", computer) and not INFO.get("papershelf"):
            return finish(B)
        if INFO.get("papershelf") != FOR and not os.environ.get("KIT_ANY"):
            return finish(B)
        from papershelf.desk import browser
        exe = browser()
        test("Your own library, in numbers", real_library)
        if not QUICK:
            test("The missing parts", models)
        if not test("A library from invented documents", make_library):
            return finish(B)
        if not exe:
            R.append({"name": "The pages", "ok": False, "note": "neither Edge nor Chrome was found", "secs": 0})
            if not QUICK:
                test("Papershelf, all tests", old_tests)
            return finish(B)
        test("The browser for the test", lambda: globals().update(BB=Browser(exe)) or Path(exe).stem)
        B = globals().get("BB")
        if not B:
            return finish(B)
        test("FlowCraft starts", draw_app, B)
        if test("Papershelf starts", open_app, B):
            for n, f in (("Every page of Papershelf", pages), ("French and Arabic", tongues), ("A narrow window", small), ("The way back and “What can I do here?”", trail), ("Everyday papers: dates, titles, kinds", everyday_papers), ("Everyday words to Warqa", everyday_words), ("Search in three languages", search), ("Words in a photo are read", scan), ("Warqa explains how things are done", how), ("Exam figures from a few words", figures), ("An exam with version B and a PDF", exam), ("Files from the writing desk", desk), ("Diagrams, figures and photos rebuilt, and Undo", rebuilt), ("Logos and brands", logos_), ("What this computer can do", power), ("The 3D shelves", shelves)):
                test(n, f, B)
        if any(r["name"] == "FlowCraft starts" and r["ok"] for r in R):
            for n, f in (("Every page of FlowCraft", draw_pages), ("A diagram from words", words), ("An exam figure in FlowCraft", export), ("A stencil in millimetres", stencil)):
                test(n, f, B)
        test("The two installed programs see each other", together, B)
        if not QUICK and any(r["name"] == "Papershelf starts" and r["ok"] for r in R):
            B.go(f"http://127.0.0.1:{P}/list.html")
            time.sleep(1.5)
            test("Warqa's natural voice", voice_, B)
            test("Warqa answers questions with her own mind", answer, B)
            test("The eyes test (this can take long)", eyes, B)
            B.go(f"http://127.0.0.1:{P}/list.html")
            time.sleep(1.5)
            test("Every button of every page", everything, B)
        if not QUICK:
            say("  Now every test that was ever written for the two programs. A dot is a file of tests that holds.")
            test("Papershelf, all tests", old_tests)
            test("FlowCraft, all checks", old_flowcraft, exe)
    except KeyboardInterrupt:
        say("\nStopped. What is done is kept.")
    except Exception as e:
        R.append({"name": "The kit itself", "ok": False, "note": hide(repr(e)), "secs": 0, "trace": hide(traceback.format_exc()[-2500:])})
    return finish(B)


if __name__ == "__main__":
    z = main()
    n = {k: sum(r["ok"] is k for r in R) for k in (True, False, None)}
    say(f"\n{n[True]} good, {n[False]} failed, {n[None]} left out.")
    print(f"\nThe results are on your Desktop:\n  {z.name}\nLook inside if you like, then attach this file in the chat with Claude.\n")
    if WIN and "still" not in sys.argv:
        subprocess.Popen(["explorer", "/select,", str(z)])
