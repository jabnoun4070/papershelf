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

KIT = "1"
WIN = sys.platform == "win32"
REAL = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
PS = Path(os.environ.get("KIT_PAPERSHELF") or REAL / "Programs/Papershelf")
FC = Path(os.environ.get("KIT_FLOWCRAFT") or REAL / "Programs/FlowCraft")
OWN = Path(os.environ.get("PAPERSHELF_MODELS") or REAL / "Papershelf")
P, F = 8796, 8797
QUICK = "quick" in sys.argv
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
        r.update(ok=False, note=hide(f"{type(e).__name__}: {e}")[:900], trace=hide(traceback.format_exc()[-1500:]))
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


ENV = {**os.environ, "LOCALAPPDATA": str(T / "l"), "PAPERSHELF_MODELS": str(T / "m"), "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", **({} if WIN else {"HOME": str(T / "h")})}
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
    need(v >= (2, 10), f"this is Papershelf {__version__}; the kit is for 2.10.0 or newer. Update first")
    return f"Papershelf {__version__}, FlowCraft {INFO['flowcraft'] or 'is not installed'}"


def make_library():
    invent()
    n = borrow()
    t = time.perf_counter()
    r = subprocess.run([py(PS), "-m", "papershelf", "build", str(T / "Documents of Salma"), "-o", str(T / "lib")], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600, **({"creationflags": 0x08000000} if WIN else {}))
    need(r.returncode == 0, r.stdout.decode("utf-8", "replace")[-700:])
    from papershelf import __version__
    (T / "lib/ready.json").write_text(json.dumps({"version": __version__, "uses": ["study"], "set": "2027-01-01"}))
    k = json.loads((T / "lib/data/library.js").read_text(encoding="utf-8").split("=", 1)[1][:-1])["papers"]
    need(len(k) == 7, f"{len(k)} books of 7")
    return f"7 books in {time.perf_counter() - t:.0f} s, {n} parts of models found"


def open_app(B):
    from papershelf import gate
    t = time.perf_counter()
    start("papershelf", [py(PS), "-m", "papershelf", "serve", str(T / "lib"), "--port", str(P), "--no-browser"])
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


def answer(B):
    s = get_in(B, "api/spirit?wide")
    if not s.get("ready"):
        raise Skip("no mind is on this computer")
    t = time.perf_counter()
    x = B.js("(async()=>{const r=await fetch('api/spirit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({do:'ask',text:'What is the voltage across a resistor?',lang:'en'})});return (await r.text()).slice(0,6000)})()", 400)
    INFO["answer"] = hide(x[-2500:])
    return f"{s.get('mind')}: {time.perf_counter() - t:.0f} s. " + " ".join(re.findall(r'"(?:word|t|say|text)": ?"([^"]*)"', x))[:300]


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
    a, b = (json.loads((T / f"lib/sheets/{i}.json").read_text(encoding="utf-8"))["items"][0]["figures"][0]["exam"] for i in (sid, v[0]["id"]))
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
        start("flowcraft", [py(FC), str(FC / "app/FlowCraft.pyw"), "serve", "--port", str(F), "--folder", str(T / "drawings")])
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
    for _ in range(5):
        shutil.rmtree(T, ignore_errors=True)
        if not T.exists():
            break
        time.sleep(1)
    return z


def main():
    say("\nTest of Papershelf and FlowCraft on this computer\n")
    say("It uses invented documents only. Your library, files, mail and keys are not opened, and nothing is sent.")
    say("The graphics card is not used. You can go on working, but it is quicker if you wait. Ctrl+C stops it, and what is done is kept.\n")
    if not QUICK:
        say("It takes about 5 minutes, and up to 30 more if Warqa's eyes are installed.\n")
    B = None
    try:
        if not test("This computer and the versions", computer) and not INFO.get("papershelf"):
            return finish(B)
        from papershelf.desk import browser
        exe = browser()
        if not test("A library from 7 invented documents", make_library):
            return finish(B)
        if not exe:
            R.append({"name": "The pages", "ok": False, "note": "neither Edge nor Chrome was found", "secs": 0})
            return finish(B)
        test("The browser for the test", lambda: globals().update(BB=Browser(exe)) or Path(exe).stem)
        B = globals().get("BB")
        if not B:
            return finish(B)
        test("FlowCraft starts", draw_app, B)
        if test("Papershelf starts", open_app, B):
            for n, f in (("Every page of Papershelf", pages), ("French and Arabic", tongues), ("A narrow window", small), ("Search in three languages", search), ("Words in a photo are read", scan), ("Warqa explains how things are done", how), ("Exam figures from a few words", figures), ("An exam with version B and a PDF", exam), ("Files from the writing desk", desk), ("What this computer can do", power), ("The 3D shelves", shelves)):
                test(n, f, B)
        if any(r["name"] == "FlowCraft starts" and r["ok"] for r in R):
            for n, f in (("Every page of FlowCraft", draw_pages), ("A diagram from words", words), ("An exam figure in FlowCraft", export), ("A stencil in millimetres", stencil)):
                test(n, f, B)
        test("The two installed programs see each other", together, B)
        if not QUICK and any(r["name"] == "Papershelf starts" and r["ok"] for r in R):
            B.go(f"http://127.0.0.1:{P}/list.html")
            time.sleep(1.5)
            test("Warqa answers a question with her own mind", answer, B)
            test("The eyes test (this can take long)", eyes, B)
    except KeyboardInterrupt:
        say("\nStopped. What is done is kept.")
    except Exception as e:
        R.append({"name": "The kit itself", "ok": False, "note": hide(repr(e)), "secs": 0, "trace": hide(traceback.format_exc()[-1500:])})
    return finish(B)


if __name__ == "__main__":
    z = main()
    n = {k: sum(r["ok"] is k for r in R) for k in (True, False, None)}
    say(f"\n{n[True]} good, {n[False]} failed, {n[None]} left out.")
    print(f"\nThe results are on your Desktop:\n  {z.name}\nLook inside if you like, then attach this file in the chat with Claude.\n")
    if WIN and "still" not in sys.argv:
        subprocess.Popen(["explorer", "/select,", str(z)])
