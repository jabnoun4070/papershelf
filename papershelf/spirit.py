"""The spirit of the library: a small language model on this computer that sleeps until it is called.

Simple wishes (open, find, go to a page, make a shelf, how much) are understood without the model. The model is woken for the
rest: answers from the books with their pages, summaries, spelling, translation, file names. After a few quiet minutes its
program is stopped and the memory is free again.

The engine is llama.cpp (MIT), the minds are Qwen3.5 (Apache 2.0) in GGUF form. An Ollama that is already running can be used instead.
"""
from __future__ import annotations

import atexit
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from itertools import zip_longest
from pathlib import Path

from . import card, eyes, minds, power, talk
from .library import original, read_json, write_json
from .metadata import fold
from .search import Index, words

BUILD = "b9860"
ENGINE = {"win32": ("llama-b9860-bin-win-cpu-x64.zip", 17_479_443, "d33871623713345cd90b54e516ebada79039cab636e51b22c8c9feae72567837"),
          "linux": ("llama-b9860-bin-ubuntu-x64.tar.gz", 15_851_454, "b68e8072eb88d1cc8b8e9d6ea8237aae87b34c6d8bbffda958c870e4dc949714"),
          "darwin": ("llama-b9860-bin-macos-arm64.tar.gz", 11_136_850, "35a2e8c3528adc71db5044e7ad7de8d8b96a4221e737958915e31538a005f1d9")}
HUB = "https://huggingface.co/unsloth/{0}-GGUF/resolve/main/{0}-Q4_K_M.gguf"
MINDS = [{"id": "small", "file": "Qwen3.5-0.8B", "size": 533_000_000, "exact": 0, "sha": "bd258782e35f7f458f8aced1adc053e6e92e89bc735ba3be89d38a06121dc517", "needs": 3, "say": "Light and quick. Good for finding things, weak at explaining."},
         {"id": "medium", "file": "Qwen3.5-2B", "size": 1_280_835_840, "exact": 1_280_835_840, "sha": "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223", "needs": 6, "say": "The middle way for a laptop without a graphics card."},
         {"id": "large", "file": "Qwen3.5-4B", "size": 2_740_000_000, "exact": 0, "sha": "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4", "needs": 12, "say": "Understands and writes best, but thinks slowly."}]
# A small model that was made for nothing but translating: Hy-MT2 by Tencent (Apache 2.0), 33 languages.
TONGUE = {"file": "Hy-MT2-1.8B-Q4_K_M", "name": "Hy-MT2", "url": "https://huggingface.co/tencent/Hy-MT2-1.8B-GGUF/resolve/main/Hy-MT2-1.8B-Q4_K_M.gguf", "size": 1_133_080_448, "sha": "dc5f44fcf1fa496ee7ad725982c0c8c553a4de00259b53af84c4b89fb0c06699", "needs": 4}
REST = 300
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))
OLLAMA = "http://127.0.0.1:11434"


def home() -> Path:
    return eyes.home().parent / "spirit"


def memory() -> float:
    """How much memory this computer has, in GB."""
    return power.memory()[0]


def advised() -> str:
    return power.advised()


AGAIN = type("Again", (str,), {})("")           # a mind broke off, and another one starts the answer anew
SOON = 20                                       # seconds that she waits for a full service before she gives up


class Closed(ValueError):
    """No mind may do this: the services get no books, and none lives here."""


class Later(ValueError):
    """Not now: the reader needs her. The same can be asked again in a moment."""


class Spirit:
    def __init__(self, out: Path):
        self.out, self.lock, self.talk = Path(out), threading.RLock(), threading.Lock()
        self.proc, self.port, self.key, self.used, self.state = None, 0, "", 0.0, "asleep"
        self.card = ""                          # what the engine calls the graphics card, while it is used
        self.eye, self.looking = "", False      # her eyes are open only while she looks at a picture
        self.file, self.by = home() / "spirit.json", None       # by: who answered last
        atexit.register(self.sleep)

    # ---------- what is on this computer ----------
    def settings(self) -> dict:
        return read_json(self.file, {})

    def keep(self, **more) -> dict:
        home().mkdir(parents=True, exist_ok=True)
        s = {**self.settings(), **more}
        write_json(self.file, s)
        return s

    def mind(self, mid) -> Path:
        return home() / f"{next(m for m in MINDS if m['id'] == mid)['file']}.gguf"

    def server(self) -> Path | None:
        return next(iter((home() / BUILD).rglob("llama-server.exe" if sys.platform == "win32" else "llama-server")), None) if (home() / BUILD).is_dir() else None

    def ollama(self) -> list[str]:
        try:
            with LOCAL.open(OLLAMA + "/api/tags", timeout=.6) as r:
                return [m["name"] for m in json.load(r).get("models", []) if not re.search(r"embed|bge|minilm", m["name"])]
        except (OSError, ValueError, KeyError):
            return []

    def choice(self) -> dict | None:
        """The mind that is used: {how: "own", file} or {how: "ollama", model}."""
        use = minds._uses(self) if self.settings().get("cloud") else {}
        far = minds.line(self.out, self, "strong", False) if use else []
        up = next((c for c in far if not minds.resting(use, c)), None)
        return up or self.near() or (far[0] if far else None)

    def near(self) -> dict | None:
        """The mind that lives on this computer."""
        s = self.settings()
        if s.get("own"):                        # a file the reader pointed to
            p = Path(s["own"])
            if p.is_file() and self.server():
                return {"how": "own", "file": str(p), "name": p.stem}
        if s.get("ollama"):
            return {"how": "ollama", "model": s["ollama"], "name": s["ollama"]}
        for mid in [s.get("mind"), "medium", "large", "small"]:
            if mid and self.server() and self.mind(mid).is_file():
                return {"how": "own", "file": str(self.mind(mid)), "name": self.mind(mid).stem, "id": mid}
        return None

    def about(self, wide=False) -> dict:
        c, s = self.choice(), self.settings()
        got = {"spoken": len(talk.load(self.out)["rows"]), "ready": bool(c), "mind": c and c["name"], "state": self.state if c else "asleep", "name": s.get("name") or "Warqa"}
        if wide:
            got |= {"minds": [{"id": m["id"], "name": m["file"], "size": m["size"], "here": self.mind(m["id"]).is_file(), "used": bool(c and c.get("id") == m["id"]), "fits": memory() >= m["needs"], "advised": m["id"] == advised(), "say": m["say"]} for m in MINDS], "ollama": self.ollama(), "memory": round(memory()), "using": s.get("ollama", "") if not s.get("cloud") else "", "places": minds.about(self.out, self), "switch": s.get("switch", True), "far": bool(c and c["how"] == "key"), "engine": sys.platform in ENGINE}
        return got

    def fetch(self, mid, step) -> str:
        m = next((m for m in MINDS if m["id"] == mid), None)
        if not m:
            raise ValueError("This mind is unknown.")
        if sys.platform not in ENGINE:
            raise ValueError("The engine is not available for this system. Install Ollama and she will use it.")
        home().mkdir(parents=True, exist_ok=True)
        whole = ENGINE[sys.platform][1] + m["size"]
        if shutil.disk_usage(home()).free < whole * 1.15:
            raise ValueError(f"There is not enough room on the disk: about {whole / 1e9:.1f} GB are needed.")
        self.engine(lambda n: step(n // 1_000_000, whole // 1_000_000))
        if not self.mind(mid).is_file():
            eyes.download(HUB.format(m["file"]), self.mind(mid), m["exact"], lambda n: step((ENGINE[sys.platform][1] + n) // 1_000_000, whole // 1_000_000), sha256=m["sha"])
        self.sleep()
        self.keep(mind=mid, ollama="", own="", cloud="")
        return "She has a mind now. Wake her up."

    def engine(self, tick) -> None:
        if self.server():
            return
        name, size, sha = ENGINE[sys.platform]
        pack = home() / name
        eyes.download(f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}/{name}", pack, size, tick, sha256=sha)
        new = home() / (BUILD + ".new")
        shutil.rmtree(new, ignore_errors=True)
        if name.endswith(".zip"):
            with zipfile.ZipFile(pack) as z:
                z.extractall(new)
        else:
            with tarfile.open(pack) as t:
                t.extractall(new, filter="data")
        shutil.rmtree(home() / BUILD, ignore_errors=True)
        os.replace(new, home() / BUILD)
        pack.unlink(missing_ok=True)

    def forget(self, mid) -> None:
        self.sleep()
        self.mind(mid).unlink(missing_ok=True)

    # ---------- waking and sleeping ----------
    def wake(self, near=False, seer=None) -> dict:
        """seer: the model that looks at a picture, with its eyes. It may be another one than her mind."""
        c = {"how": "own", "file": str(seer["file"]), "name": seer["name"]} if seer else self.near() if near else self.choice()
        eye = str(seer["eye"]) if seer else ""
        if not c:
            raise ValueError("She has no mind yet. Choose one first.")
        with self.lock:
            self.used = time.monotonic()
            if c["how"] in ("ollama", "key"):
                self.state = "awake"
                return c
            if self.proc and self.proc.poll() is None and self.file_now == c["file"] and (not eye or self.eye == eye) and bool(self.card) == bool(card.use("mind") and card.engine() and card.kept().get("device")):
                return c
            self.sleep()
            self.state = "waking"
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                self.port = s.getsockname()[1]
            self.key, self.file_now, self.eye = secrets.token_hex(16), c["file"], eye
            threads = power.plan()["mind"]["threads"]       # the rest of the computer stays quick
            fast = card.kept().get("device") if card.use("mind") and card.engine() else ""
            self.card = fast or ""
            exe = card.engine() if fast else self.server()
            on = ["--device", fast, "--fit-target", "256"] if fast else []      # as many parts of the mind as its memory holds, with a little left for the screen
            ask = [str(exe), "-m", c["file"], "--host", "127.0.0.1", "--port", str(self.port), "-c", "6144", "-np", "1", "-t", str(min(threads, 4) if fast else threads), *on, "--jinja", "--no-webui", "--chat-template-kwargs", '{"enable_thinking":false}', *(["--mmproj", eye, "--image-max-tokens", "640"] if eye else [])]
            more = {"creationflags": 0x08000000 | 0x00004000} if sys.platform == "win32" else {}
            log = open(home() / "engine.log", "wb")
            try:
                self.proc = subprocess.Popen(ask, stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=str(exe.parent), env={**os.environ, "LLAMA_API_KEY": self.key}, **more)
            except OSError as e:
                self.state = "asleep"
                raise ValueError(f"The engine did not start: {e}") from e
            finally:
                log.close()
            end = time.monotonic() + 180
            while time.monotonic() < end:
                if self.proc.poll() is not None:
                    self.proc, self.state = None, "asleep"
                    if fast and "mind" not in card.FORCE:       # the processor can do it too
                        card.fault("mind", f"the engine ended with {self.file_now}")
                        return self.wake(near, seer)
                    raise ValueError("She could not wake up. The computer may have too little free memory: close some programs, or choose a lighter mind.")
                try:
                    with LOCAL.open(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                        if r.status == 200:
                            break
                except (OSError, urllib.error.URLError):
                    time.sleep(.2)
            else:
                self.sleep()
                raise ValueError("She did not wake up in time. Try a lighter mind.")
            self.state = "awake"
            threading.Thread(target=self._watch, args=(self.proc,), daemon=True).start()
            return c

    def raw(self, path: str, ask: dict) -> dict:
        """One question to the engine that is awake, as it understands it."""
        q = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", json.dumps(ask).encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        with LOCAL.open(q, timeout=600) as r:
            self.used = time.monotonic()
            return json.load(r)

    def _watch(self, proc):
        while proc.poll() is None:
            time.sleep(5)
            if time.monotonic() - self.used > REST and not self.talk.locked():
                self.sleep()
                return

    def sleep(self) -> None:
        with self.lock:
            p, self.proc, self.state = self.proc, None, "asleep"
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()

    # ---------- talking to the model ----------
    def say(self, messages, most=400, shape=None, heat=.2, need="strong", books=True):
        """The words of the model, one after the other. When a service is full or silent the next one answers; if it had begun already, AGAIN comes first and what was said is void.

        need: strong for real writing, light for small things. books: whether passages of the reader's files are in the messages."""
        far = minds.line(self.out, self, need, books) if self.settings().get("cloud") else []
        last, begun = None, False
        for turn in range(2):
            use = minds._uses(self)
            up = [c for c in far if not minds.resting(use, c)]
            for c in up:
                try:
                    self.state = "awake"
                    for w in minds.say(c, messages, most, shape, heat, self, 60 if len(far) > 1 or self.near() else 180):
                        begun = True
                        yield w
                    self.by = {"name": c["name"], "far": True}
                    return
                except minds.Trouble as e:
                    minds.rest(self, c, e)
                    last = e
                    if begun:
                        begun = False
                        yield AGAIN
            if self.near() or turn or not far:
                break
            use = minds._uses(self)             # all are full: when one of them opens in a moment, she waits for it
            soon = min((v[0] - time.time() for c in far if (v := minds.resting(use, c)) and v[1] in ("full", "busy")), default=99)
            last = last or next((minds.Trouble(v[2]) for c in far if (v := minds.resting(use, c))), None)
            if soon > SOON:
                break
            time.sleep(max(.2, soon + .1))
        if not self.near():
            if self.settings().get("cloud") and not far:
                raise Closed("Your services may not see your books, and there is no mind on this computer.")
            if last:
                raise ValueError(f"All your services are full or silent now. {last}" if len({c['place'] for c in far}) > 1 else str(last))
        if self.looking:                        # who asks her something does not wait for a picture
            self.looking = False
            self.sleep()
        c = self.wake(near=True)
        with self.talk:
            self.used, self.by = time.monotonic(), {"name": c["name"], "far": False}
            if c["how"] == "ollama":
                url, head = OLLAMA + "/api/chat", {}
                body = {"model": c["model"], "messages": messages, "stream": True, "think": False, "keep_alive": f"{REST}s", "options": {"temperature": heat, "num_predict": most, "num_ctx": 6144}, **({"format": shape} if shape else {})}
            else:
                url, head = f"http://127.0.0.1:{self.port}/v1/chat/completions", {"Authorization": f"Bearer {self.key}"}
                body = {"messages": messages, "stream": True, "max_tokens": most, "temperature": heat, "repeat_penalty": 1.05, "cache_prompt": True, **({"response_format": {"type": "json_schema", "json_schema": {"name": "a", "strict": True, "schema": shape}}} if shape else {})}
            try:
                with LOCAL.open(urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **head}), timeout=240) as r:
                    quiet = False
                    for line in r:
                        line = line.strip()
                        if line.startswith(b"data:"):
                            line = line[5:].strip()
                        if not line or line == b"[DONE]":
                            continue
                        d = json.loads(line)
                        t = (d.get("message") or {}).get("content") or "".join((x.get("delta") or {}).get("content") or "" for x in d.get("choices") or [])
                        if "<think>" in t:
                            quiet = True
                        if not quiet and t:
                            yield t
                        if "</think>" in t:
                            quiet, t = False, t.split("</think>")[-1]
                            if t:
                                yield t
                        self.used = time.monotonic()
            except urllib.error.HTTPError as e:
                if e.code == 404 and c["how"] == "ollama":
                    raise ValueError(f"Ollama no longer has the model {c['model']}. Choose another one.") from e
                raise ValueError("She lost the thread. Ask again with fewer words.") from e
            except (OSError, ValueError) as e:
                raise ValueError("She fell asleep in the middle of the sentence. Ask again.") from e

    # ---------- the translator ----------
    def tongue(self) -> Path | None:
        """The model that translates, when it is here."""
        f = home() / f"{TONGUE['file']}.gguf"
        return f if f.is_file() and self.server() else None

    def bring_tongue(self, step) -> str:
        if sys.platform not in ENGINE:
            raise ValueError("The engine is not available for this system.")
        home().mkdir(parents=True, exist_ok=True)
        first = 0 if self.server() else ENGINE[sys.platform][1]
        whole = first + TONGUE["size"]
        if shutil.disk_usage(home()).free < whole * 1.15:
            raise ValueError(f"There is not enough room on the disk: about {whole / 1e9:.1f} GB are needed.")
        self.engine(lambda n: step(n // 1_000_000, whole // 1_000_000))
        eyes.download(TONGUE["url"], home() / f"{TONGUE['file']}.gguf", TONGUE["size"], lambda n: step((first + n) // 1_000_000, whole // 1_000_000), sha256=TONGUE["sha"])
        return "The translator is here."

    def interpret(self, messages, most=1500) -> str:
        """The answer of the translator. It works on this computer alone, and takes turns with Warqa's mind."""
        f = self.tongue()
        if not f:
            raise ValueError("The translator is not on this computer.")
        with self.talk:
            self.wake(seer={"file": f, "name": TONGUE["name"], "eye": ""})
            self.used = time.monotonic()
            body = {"messages": messages, "stream": False, "max_tokens": most, "temperature": 0, "repeat_penalty": 1.05}
            try:
                with LOCAL.open(urllib.request.Request(f"http://127.0.0.1:{self.port}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"}), timeout=420) as r:
                    d = json.load(r)
                self.used = time.monotonic()
                return str(d["choices"][0]["message"]["content"] or "").strip()
            except (OSError, ValueError, KeyError, IndexError) as e:
                raise ValueError("The translator stopped in the middle. Try again.") from e

    def see(self, seer: dict, messages, shape, halt=lambda: False) -> str:
        """The answer of a model that looks at a picture. It gives way as soon as the reader needs her."""
        if self.talk.locked():
            raise Later("Warqa is answering. Try again in a moment.")
        self.wake(seer=seer)
        port, key, self.looking, got = self.port, self.key, True, []
        body = {"messages": messages, "stream": True, "max_tokens": 260, "temperature": 0, "response_format": {"type": "json_schema", "json_schema": {"name": "a", "strict": True, "schema": shape}}}
        over = threading.Event()

        def guard():                            # the reader came back: the work is dropped at once
            while not over.wait(.5):
                self.used = time.monotonic()    # looking at a picture takes a while before the first word
                if halt() and self.looking:
                    self.looking = False
                    self.sleep()
                    return
        threading.Thread(target=guard, daemon=True).start()
        try:
            with LOCAL.open(urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"}), timeout=420) as r:
                for line in r:
                    line = line.strip()
                    if line.startswith(b"data:") and line[5:].strip() != b"[DONE]":
                        got.append("".join((x.get("delta") or {}).get("content") or "" for x in json.loads(line[5:]).get("choices") or []))
                    self.used = time.monotonic()
        except urllib.error.HTTPError as e:
            raise ValueError("The model could not look at this picture.") from e
        except (OSError, ValueError) as e:
            if not self.looking:
                raise Later("It was interrupted. It goes on later.") from e
            raise ValueError("The model stopped in the middle. The computer may have too little free memory.") from e
        finally:
            over.set()
            self.looking = False
        return "".join(got)

    def whole(self, *a, **k) -> str:
        got = []
        for w in self.say(*a, **k):
            if w is AGAIN:
                got = []
            else:
                got.append(w)
        return "".join(got).strip()


# ---------- understanding a wish ----------
PAGES = {"files": ("files", "fichiers", "ملفات"), "sheet": ("sheet", "sheets", "exercise sheet", "exercise sheets", "feuille d exercices", "feuilles d exercices", "exam", "examen"), "tables": ("tables", "tableaux", "جداول"), "figures": ("figures", "pictures", "images", "صور"), "equations": ("equations", "formulas", "formules"), "files?see=space": ("space", "disk", "espace", "disque"), "files?see=copies": ("duplicates", "equal files", "copies", "doublons"), "files?see=history": ("history", "historique"), "files?see=whole": ("programs", "apps"), "palace": ("palace", "memory palace", "palais"), "time": ("timeline", "frise"), "today": ("today", "aujourd hui"), "mail": ("mail", "mails", "my mail", "email", "emails", "inbox", "courrier", "courriers", "mes mails", "boite de reception", "البريد", "بريدي"), "writing": ("writing", "writing desk", "bureau d ecriture", "الكتابه"), "templates": ("templates", "modeles", "القوالب"), "code": ("code",), "research": ("research", "la recherche"), "help": ("help", "aide", "المساعده", "guide", "the guide", "le guide"), "care": ("safety", "updates", "safety and updates", "mises a jour"), "minds": ("minds",), "figure": ("exam figure", "exam figures"), "topics": ("topics", "themes"), "references": ("references", "bibliography", "bibliographie"), "": ("documents", "books", "all books", "tous les livres", "library")}
V = r"(?:please |can you |could you |s il te plait |peux tu |tu peux |stp )?"
RULES = [
    ("fix", rf"^{V}(?:correct|fix|corrige[rz]?|صحح)(?: me| moi)?(?: the| les?| la| my| mes| mon)?(?: spellings?| mistakes?| fautes?| orthographe| text| texte| sentence| phrase)*(?: d orthographe)?(?: in| de| du| dans| of)?(?: this| ce| cette)?\s*[:\n]\s*"),
    ("translate", rf"^{V}(?:translate|traduis|traduire|traduit|ترجم)\b.*?[:\n]\s*"),
    ("summary", rf"^{V}(?:summari[sz]e|sum up|resume[rz]?|fais (?:un|le) resume (?:de|du)|make a summary of|give me a summary of|لخص)\s+"),
    ("name", rf"^{V}(?:suggest|propose|find|give|trouve|donne)[\w ]*?\b(?:name|title|nom|titre)\b"),
    ("shelf", rf"^{V}(?:make|create|add|build|cree[rz]?|fais|ajoute)(?: me| moi)? (?:a |an |une? )?(?:new |nouvelle |nouveau )?(?:shelf|etagere|rayon|رف)\s*(?:of|for|with|about|de|des|du|pour|avec|sur|:)?\s*"),
    ("order", rf"^{V}(?:put|mets|range[rz]?|sort|tidy|trie[rz]?|organi[sz]e[rz]?|رتب)\b.*\b(?:order|ordre|files?|fichiers?|folder|dossier|downloads?|telechargements?|desktop|bureau|mess)\b"),
    ("total", r"^(?:how much|combien|total\b|كم)"),
    ("go", rf"^{V}(?:go to|show me|show|open|take me to|va (?:a|aux|dans)|montre(?: moi)?|affiche|ouvre|اذهب)(?: the| les?| la| my| mes)?\s+"),
    ("open", rf"^{V}(?:open|read|ouvre[rz]?|lis|افتح)(?: me| moi)?(?: the| my| le| la| les| mon| ma)?(?: book| file| document| livre| fichier| cours)?\s+"),
    ("find", r"^(?:i (?:want|need|would like|am looking for)|je (?:veux|voudrais|cherche)|اريد|احتاج|اين هو|j ai besoin (?:de|d)|j aimerais)(?: a| an| un| une| some| des)?(?: something| anything| quelque chose| book| books| livre| livres| file| files| fichiers?| documents?)?(?: about| on| for| sur| de| d)?\s+"),
    ("find", rf"^{V}(?:find|search(?: for)?|look for|where (?:is|are)|show me|show|cherche[rz]?|trouve[rz]?|ou (?:est|sont)|montre(?: moi)?|ابحث عن|اين)(?: me| moi)?(?: the| my| le| la| les| mon| ma| mes| all| tous)?\s+"),
]
ASKS = re.compile(r"\?\s*$|؟\s*$|^(?:next|prochaine?s?) \w+|^(?:what|who|when|where|why|how|which|is|are|does|do|did|can|explain|tell me|quand|qui|quoi|que|quel|quelle|quels|quelles|pourquoi|comment|est ce|explique|dis moi|c est quoi|ما|من|متى|لماذا|كيف|هل|اشرح)\b")
REQUEST = re.compile(r"^(?:(?:can|could|would|will) you\b|do (?:the|it|this|that|a|an|my|something)\b|(?:est ce que )?(?:tu peux|peux tu|pouvez vous|pourrais tu)\b|هل (?:يمكنك|تستطيعين|تستطيع))")      # a wish in the form of a question
SLIPS = [re.compile(p, re.I) for p in (r"^(?:remid|remind|remnd|remin|rimind|remaind|remember)(?= me\b)", r"^(?:rapel+e?|rap+el+|rappele|rapp?elle)(?=[ -]moi\b)", r"\b(?:tomorow|tommorow|tommorrow|tomorro|tmrw|tomoro)\b")]
THIS = re.compile(r"^(?:this|ce|cet|cette|هذا)?\s*(?:book|file|document|page|paper|livre|fichier|cours|it|الكتاب)?\s*[.!?]*$")


def _flat(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[’'\-]", " ", fold(t))).strip()


def _cut(text: str, rule: str):
    """What follows the first words of a wish, as it was typed."""
    f = _flat(text) if "\n" not in text and ":" not in text else re.sub(r"[ \t]+", " ", re.sub(r"[’'\-]", " ", fold(text))).strip()
    m = re.match(rule, f)
    if not m:
        return None
    keep = len(re.findall(r"\S+", m[0]))
    left = re.split(r"[\s’'\-]+", text.strip(), maxsplit=keep)
    if re.search(r"[:\n]\s*$", m[0]):
        return re.split(r"[:\n]\s*", text.strip(), maxsplit=1)[-1]
    return left[keep] if len(left) > keep else ""


def understand(text: str) -> dict | None:
    """A wish that needs no model."""
    from . import aide, manual
    text = SLIPS[0].sub("remind", SLIPS[1].sub("rappelle", SLIPS[2].sub("tomorrow", text)))
    text = re.sub(r"^(?=(?:un peu )?plus (?:courte?|longue?|formel(?:le)?|polie?|claire?|simple)\W*$)", "rends le ", re.sub(r"^(?=(?:a bit |much )?(?:shorter|longer|simpler|clearer|(?:more )(?:formal|polite))\W*$)", "make it ", text, flags=re.I), flags=re.I)
    from . import company
    todo = company.understand(text, _flat(text))
    if todo:
        return todo
    if card := manual.find(text):
        return {"act": "how", "card": card}
    todo = aide.understand(text, _flat(text), "")
    if todo:
        return todo
    from . import wishes
    todo = wishes.understand(text, _flat(text))
    if todo:
        return todo
    from . import ways
    if way := ways.find(_flat(text)):
        return way
    for act, rule in RULES:
        rest = _cut(text, rule)
        if rest is None:
            continue
        rest = rest.strip(" .!?")
        if act == "go":
            page = next((k for k, names in PAGES.items() if _flat(rest) in names), None)
            if page is None:
                continue
            return {"act": "go", "to": page}
        if act == "total" and ASKS.search(_flat(text)) and not re.search(r"\b(?:cost|paid|pay|spent|spend|total|prices?|bills?|invoices?|receipts?|coute|paye|depenses?|factures?|recus?|prix|electricity|electricite)\b|20\d\d", _flat(text)):
            continue
        if act in ("find", "open") and (len(rest.split()) > 9 or not rest):
            continue
        return {"act": act, "text": rest if act not in ("total", "order") else text}
    f = _flat(text)
    if re.fullmatch(r"(?:please )?(?:undo|undo that|undo it|take it back|annule[rz]?|annule ca|annuler|تراجع|الغ ذلك)", f):
        return {"act": "go", "to": "files?see=history"}
    if re.fullmatch(r"(?:hi|hello|hey|salut|bonjour|bonsoir|salam|marhba|عسلامة|مرحبا|السلام عليكم|coucou)[\s!.]*", f):
        return {"act": "hello"}
    if ASKS.search(f):
        return {"act": "ask", "text": text}
    return None


SHAPE = {"type": "object", "properties": {"act": {"type": "string", "enum": ["find", "open", "ask", "summary", "talk"]}, "words": {"type": "string", "maxLength": 80}}, "required": ["act", "words"]}


def lang(t: str, tie="English") -> str:
    """The language of a text. tie: the one to take when its words do not decide."""
    if re.search(r"[\u0600-\u06ff]", t):
        return "Arabic"
    f = f" {_flat(t)} ".replace(" ", "  ")
    a = len(re.findall(r" (?:le|la|les|des|du|de|d|l|un|une|est|que|qui|dans|pour|sur|mes|mon|ma|moi|et|je|j|quand|comment|pourquoi|quel|quelle|avec|au|aux|ce|cette|demain|rappelle|envoie|fais|ecris|trouve|imprime|convertis|cherche) ", f))
    b = len(re.findall(r" (?:the|of|is|in|to|and|my|me|what|when|how|do|for|with|are|does|which|this|find|write|make|send|print|convert|remind|tomorrow|any|new|open|have|show|anything|something|am) ", f))
    return "French" if a > b else "English" if b > a else tie


# ---------- doing it ----------
IDLE = set("what who when where why how which is are was were does do did can could would should the a an of in on to for and or my your me you i it this that there any some tell explain say says about end ends finish start begin happen "
           "quand qui quoi que quel quelle quels quelles pourquoi comment est sont ce cet cette ces le la les un une des du de dans sur pour et ou mon ma mes ton ta tes moi je tu il elle dis explique dit parle finit fini termine commence expire expires combien y a t c "
           "ما من متى لماذا كيف هل هو هي في على عن الى هذا هذه".split())


def keys(q: str) -> str:
    """The words of a question that carry it."""
    w = [x for x in words(q) if x not in IDLE and fold(x) not in IDLE]
    return " ".join(w) or q


def books(out, room, query, most=6, speak="") -> list[dict]:
    """Books that fit some words, or say the same with others, the best first."""
    asked, query = query, keys(query)
    with Index(out) as ix:
        rows = ix.find(query)
        sure = [r for r in rows if not r.get("some")]
        more = ix.meaning(query, {r["id"] for r in sure}, out)
    far = _sense(out, asked, 8)
    best: dict = {}
    want = set(words(query))
    for r in [*sure, *more] or ([] if far else rows):
        m = room.of.get(r["id"])
        if not m or m.get("private"):
            continue
        title = len(want & set(words(m["title"] + " " + m["file"]))) / max(1, len(want))
        s = r["score"] * (.7 if r.get("mean") else 1) + 12 * title * title
        if speak and lang(r["body"][:600]) == speak:
            s *= 1.4
        if r["id"] not in best or s > best[r["id"]]["score"]:
            best[r["id"]] = {"id": r["id"], "title": m["title"], "file": m["file"], "kind": m["kind"], "page": r["page"], "score": s, "body": r["body"]}
    got = sorted(best.values(), key=lambda b: -b["score"])
    if far:                                     # both lists count alike: a book that stands high in one of them comes high, one that stands in both comes first
        place: dict = {}
        for l in (got, far):
            for n, i in enumerate(dict.fromkeys(r["id"] for r in l)):
                place[i] = place.get(i, 0) + 1 / (8 + n)
        for r in far:
            m = room.of.get(r["id"])
            if m and not m.get("private") and r["id"] not in best:
                best[r["id"]] = {"id": r["id"], "title": m["title"], "file": m["file"], "kind": m["kind"], "page": r["page"], "score": r["score"], "body": r["body"]}
        got = sorted(best.values(), key=lambda b: -place.get(b["id"], 0))
    return got[:most]


def _sense(out, q: str, most: int, only="") -> list[dict]:
    """What says the same with other words. The search goes on without it when it is not here, or fails."""
    try:
        from . import nearby
        return nearby.rows(out, q, (), most, only, 3.2)      # she reads them before she answers, so she may see what is less sure
    except Exception as e:
        print(f"The search by meaning failed: {type(e).__name__}: {e}", flush=True)
        return []


def passages(out, room, query, only="", most=5) -> list[dict]:
    """The parts of the books that may hold an answer."""
    asked, query = query, keys(query)
    with Index(out) as ix:
        rows = ix.find(query, 60)
        sure = [r for r in rows if not r.get("some")]
        rows = sure + ix.meaning(query, {r["id"] for r in sure}, out) + [r for r in rows if r.get("some")]
    want_ = set(words(query))

    def worth(r):                               # a book named like the question comes first
        m = room.of.get(r["id"]) or {}
        t = set(words(f"{m.get('title', '')} {m.get('file', '')}"))
        return -(3 if not r.get("some") and not r.get("mean") else 2 if r.get("mean") else 0) - 4 * len(want_ & t) / max(1, len(want_))
    want = [w[:6] for w in words(query) if len(w) > 2]
    seen, got = {}, []
    far, rows = _sense(out, asked, 8, only), sorted(rows, key=worth)
    if far:                                     # one from each list in turn: first what the words found, when they all stand there, else what has the meaning
        sure_, rest = [r for r in rows if not r.get("some") and not r.get("mean")], [r for r in rows if r.get("some") or r.get("mean")]
        a, b = (sure_, far) if sure_ and far[0]["sure"] < 5 else (far, sure_ or rest)
        rows = [r for p in zip_longest(a, b) for r in p if r] + (rest if sure_ else [])
    for r in rows:
        m = room.of.get(r["id"])
        if not m or m.get("private") or only and r["id"] != only or seen.get(r["id"], 0) > (2 if far else 1):
            continue
        body = re.sub(r"\s+", " ", room.text(r["id"])[:6000] if r.get("kind") == "paper" else r["body"]).strip()      # the card of a book is not its text
        low = fold(body)
        if r.get("sense"):                      # the whole part has the meaning, and not the place of a word in it
            low, body = "", body[:900]
        spots = [i for w in want + [t[:6] for t in r.get("terms", [])] for i in [low.find(w)] if i >= 0]
        at = max(0, sorted(spots)[len(spots) // 2] - 200) if spots and len(body) > 520 else 0
        piece = body[at:at + (900 if r.get("sense") else 520)]
        if len(piece) < 25 or any(piece[:80] == g["text"][:80] for g in got):
            continue
        dates = room.facts(r["id"]).get("dates", [])[:4] if r["id"] not in seen and re.search(r"when|date|end|expire|until|quand|fin|jusqu|terme|متى|موعد|تاريخ", _flat(asked)) else []
        if dates:
            piece = "Dates in it: " + ", ".join(f"{x[0]}{' (end)' if x[1] else ''}" for x in dates) + ". " + piece[:440]
        seen[r["id"]] = seen.get(r["id"], 0) + 1
        got.append({"id": r["id"], "title": m["title"], "page": r["page"], "text": piece})
        if len(got) == most:
            break
    return got


ME = "You are {name}, the spirit of a personal library. You are kind and brief. "


def respond(sp: Spirit, out: Path, ask: dict):
    """The answer as a row of events: {act}, {say} (words), {over} (what was said is void), {books}, {from} (places in the books), {draft}, {go}, {file}, {by}, {end}. What was said is kept for the next time."""
    from . import talk
    text = str(ask.get("text") or "").strip()[:4000]
    if not text:
        return
    sp.by, said, flags, private = None, "", {}, False
    try:
        for e in _respond(sp, Path(out), ask, text):
            if e.get("over"):
                said = ""
            said += e.get("say") or ""
            if e.get("from") or e.get("books") or e.get("days"):
                flags["books"] = True
            if e.get("from") and not e.get("drop"):      # the pages stay with the answer, so that it can be opened again later
                flags["see"] = [[f["id"], str(f["title"])[:80], f["page"]] for f in e["from"][:6]]
            if e.get("drop"):
                flags.pop("see", None)
                flags.pop("books", None)
            elif e.get("cited"):
                flags["cited"] = e["cited"]
            if e.get("draft"):
                flags["draft"] = e["draft"]["id"]
                said += "\n" + e["draft"]["text"][:900]
            private = private or bool(e.get("mail"))
            yield e
        if sp.by:
            yield {"by": sp.by["name"], "far": sp.by["far"]}
    finally:
        if ask.get("keep") is not False:
            talk.add(out, {"t": text, **({"mail": True} if private else {})}, {"t": said, "me": True, **flags, **({"mail": True} if private and not flags.get("draft") else {})})


def _respond(sp, out, ask, text):
    from . import talk, wishes
    from .remind import tongue
    from .spells import Room
    at, here = str(ask.get("at") or "")[:300], str(ask.get("book") or "")
    room = Room(out)
    here = here if here in room.of and not room.of[here].get("private") else ""
    speak = lang(text, {"fr": "French", "ar": "Arabic"}.get(tongue(out), "English"))
    fr, ar = speak == "French", speak == "Arabic"
    T = lambda e, f, a=None: a if ar and a else f if fr else e
    flat = _flat(text)
    wish, minded, note = understand(text), bool(sp.choice()), ""
    w = talk.waiting(out)
    if w:                                       # she had asked what to write: this is the answer
        talk.wait(out, None)
        if not wish or wish["act"] in ("ask", "find") and not text.rstrip().endswith(("?", "؟")):
            wish = {"act": w["act"], "to": w.get("to", ""), "text": text, "wish": f"{w.get('wish', '')}: {text}"}
    if wish == {"act": "go", "to": "mail"} and re.match(r"(?:please )?(?:check|verify|correct|verifie|corrige|راجع|صحح) (?:my|the|mon|le|l) ?", flat) and talk.draft(out):
        wish = {"act": "check", "text": "", "last": True}      # the one that was just written, not the inbox
    from . import folkask, people
    if not w and (not wish or wish["act"] in ("ask", "find", "go", "mails", "have", "brief")):      # from the address book and the covers: no mind is needed, and nothing is guessed
        own = wish and wish["act"] in ("have", "brief")      # “do I have a clash?”, “what is new with my contacts?”
        who, book = people.asked(out, text, flat) if not wish or wish["act"] not in ("mails", "have", "brief") else None, folkask.asked(out, text, flat)
        book = None if own and book and book["way"] not in ("clash", "news", "nophone", "fresh") else book
        if book and (book["field"] or not who or not who.get("kind")):
            yield from folkask.answer(book, T)
            if not book["field"] and who:
                yield {"say": "\n"}
                yield from people.answer(who, T)
            return
        if who:
            yield from people.answer(who, T)
            return
        from . import mailask
        if q := mailask.asked(out, text, flat):      # what stands in the mails
            yield from mailask.answer(sp, out, q, T, speak)
            return
    steps = [wish] if wish else []
    past, planned = talk.recent(out), False
    several = wish and re.search(r"\b(?:and|then|et|puis|ثم)\b (?:then |ensuite |after that )?(?:make|turn|convert|send|write|translate|save|put|email|mail|remind|summari[sz]e|fais|transforme|convertis|envoie|ecris|traduis|enregistre|mets|rappelle|resume|حول|اكتب|ترجم|ارسل|ذكرني)", flat) and wish["act"] not in ("email", "remind", "mark", "fix", "check")
    if minded and (not wish or several or wish["act"] == "ask" and (past and talk.leans(text, flat) and not here or REQUEST.search(flat))):
        yield {"act": "thinking"}
        try:
            p = wishes.plan(sp, text, talk.past(out, False), bool(here), bool(talk.draft(out)))
            if p["question"]:
                yield {"say": p["question"]}
                return
            planned = True
            steps = wishes.steps_of(p, text) or steps or [{"act": "ask", "text": text}]
        except ValueError as e:                 # all are full or silent: what works without a mind goes on
            note = str(e)
    if not steps:
        steps = [{"act": "find", "text": keys(text)}]
    if note:
        yield {"note": note}
    ctx: dict = {"at": at, "planned": planned}
    for n, wish in enumerate(steps):
        if n:
            yield {"say": "\n\n"}
        ctx["more"] = n + 1 < len(steps)
        if wish["act"] in wishes.MINE:
            yield from wishes.do(sp, out, room, wish, text, at, ctx, T, speak)
        else:
            yield from _step(sp, out, room, wish, wish.get("text") if len(steps) > 1 and wish["act"] == "ask" else text, here, ctx, T, speak)


def _flow(*a, **k):
    """The words of a mind; None when it broke off and another one begins anew."""
    sp, *rest = a
    for w in sp.say(*rest, **k):
        yield None if w is AGAIN else w


def _step(sp, out, room, wish, text, here, ctx, T, speak):
    from . import company, talk, wishes
    from .spells import total
    minded = bool(sp.choice())
    if wish["act"] == "ask" and wish.get("text"):
        text = wish["text"]
    if wish["act"] == "when":                   # her calendar knows it, or the books are asked
        from . import agenda
        days = agenda.find(out, wish["text"])
        if days:
            yield {"say": T("From your calendar:", "D’après ton calendrier :", "من تقويمك:"), "days": days}
            return
        wish = {"act": "ask", "text": text}
    if wish["act"] == "days" and wish.get("what"):      # "do I have exams next week": the exams among the dates of the week
        from . import agenda
        days = [e for e in agenda.find(out, wish["what"]) if e["from"] <= wish["to"] and e["to"] >= wish["from"]]
        if days:
            yield {"say": T("From your calendar:", "D’après ton calendrier :", "من تقويمك:"), "days": sorted(days, key=lambda e: (e["from"], e.get("time") or ""))}
            return
        if not agenda.kind(wish["what"]):       # not a thing of a calendar: a file is meant
            wish = {"act": "have" if re.match(r"(?:do i have|have i got|ai je|is there)", _flat(text)) else "ask", "text": wish["what"] if re.match(r"(?:do i have|have i got|ai je|is there)", _flat(text)) else text}
    act, body = wish["act"], wish.get("text", "")
    if act in ("ask", "talk", "summary", "fix", "translate", "name") and not minded:
        got = passages(out, room, text, here) if act == "ask" else []
        from . import agenda
        if act == "ask" and re.match(r"(?:when|what time|at what|quand|a quelle heure|a quel|what day|متي)\b", _flat(text)) and (days := agenda.find(out, text)):
            yield {"say": T("From your calendar:", "D’après ton calendrier :", "من تقويمك:"), "days": days}
            return
        if act == "ask" and not here and not _near(text, got) and (yield from _mails(sp, out, text, T, speak)):
            return
        if act == "ask" and not company.theirs(text, here) and not _near(text, got):
            yield {"say": T("Nothing in your files is about this. To talk with you about anything, I need a mind: a free key, or a download that stays on this computer.", "Rien dans tes fichiers n’en parle. Pour discuter de tout avec toi, il me faut un esprit : une clé gratuite, ou un téléchargement qui reste sur cet ordinateur.", "لا شيء في ملفاتك عن هذا. لأتحدث معك في أي موضوع أحتاج إلى عقل: مفتاح مجاني، أو تنزيل يبقى على هذا الحاسوب.")}
        elif act == "ask":
            yield {"say": T("I can only point to the pages while I have no mind of my own. Look here:", "Sans esprit à moi, je peux seulement montrer les pages. Regarde ici :")}
            yield {"from": got}
        else:
            yield {"say": T("For that I need a mind. It is a download that stays on this computer.", "Pour cela il me faut un esprit : un téléchargement qui reste sur cet ordinateur.")}
        yield {"mind": True}
        return
    if act == "hello":
        yield {"say": company.hello(T)}
    elif act == "me":
        yield {"say": company.me(sp, wish["about"], T)}
    elif act == "mails":
        yield from company.mails(sp, out, wish, T, speak)
    elif act == "how":
        from . import manual
        yield {"how": manual.told(wish["card"], T("en", "fr", "ar"))}
    elif act == "bye":
        yield {"say": T("Good night. I sleep on my pillow until you call.", "Bonne nuit. Je dors sur mon coussin jusqu’à ce que tu m’appelles.", "تصبح على خير. أنام على وسادتي حتى تناديني.")}
    elif act == "go":
        if wish.get("way"):
            yield {"go": wish["to"], "say": T(*wish["way"])}
            return
        if wish.get("say") == "draw":
            yield {"go": wish["to"], "say": T("I draw it on its page: once for the students, once with the answers. Check it there.", "Je le dessine sur sa page : une fois pour les élèves, une fois avec les réponses. Vérifie-le là.", "أرسمه في صفحته: مرة للتلاميذ ومرة مع الأجوبة. تحقق منه هناك.")}
            return
        yield {"go": wish["to"], "say": T("Follow me.", "Suis-moi.", "اتبعني.")}
    elif act in ("remind", "days", "mark", "brief", "tour", "recall", "have", "convert", "share", "template"):
        yield from _do(out, room, wish, here, T, ctx if ctx.get("text") else {"draft": talk.draft(out), **ctx})
    elif act == "order":
        yield {"go": "files", "say": T("Open the folder that is in a mess and press “Put in order”. I propose a place for each file, and you decide.", "Ouvre le dossier en désordre et choisis « Put in order ». Je propose une place pour chaque fichier, et tu décides.")}
    elif act == "shelf":
        from .living import Living
        if not body:
            yield {"say": T("Say what the shelf should hold, for example: make a shelf of invoices from 2026.", "Dis-moi ce que l’étagère doit contenir, par exemple : fais une étagère des factures de 2026.")}
            return
        live = Living(out)
        live.keep(body)
        n = live.look(body)
        found = n["books"]
        yield {"say": T(f"The shelf “{body}” is ready with {len(found)} books. New files join it by themselves.", f"L’étagère « {body} » est prête avec {len(found)} livres. Les nouveaux fichiers s’y ajoutent seuls.")}
        yield {"books": [{k: room.of[b["id"]][k] for k in ("id", "title", "file", "kind")} for b in found[:6] if b["id"] in room.of], "go": "", "shelf": True}
    elif act == "total":
        r = total(room, {"text": text})
        if not r["rows"]:
            yield {"say": T("I found no receipt that matches.", "Je n’ai trouvé aucun reçu qui correspond.")}
            return
        yield {"say": " + ".join(f"{v:,.2f} {c}" for c, v in r["sums"].items()) + T(f", from {len(r['rows'])} paper{'s' * (len(r['rows']) > 1)}. I added them up from the amounts in the files, so check the list.", f", d’après {len(r['rows'])} papier{'s' * (len(r['rows']) > 1)}. J’ai additionné les montants des fichiers : vérifie la liste.")}
        yield {"from": [{"id": x["id"], "title": f"{x['title']} ({x['value']:,.2f} {x['cur']})", "page": x["page"], "text": T("no date in it, file of ", "sans date, fichier du ") * bool(x.get("by_file")) + x["day"]} for x in r["rows"][:8]]}
    elif act in ("find", "open"):
        got = books(out, room, body, speak=speak)
        if act == "open" and got and (len(got) == 1 or got[0]["score"] > 1.5 * got[1]["score"] or set(words(body)) <= set(words(got[0]["title"] + " " + got[0]["file"])) and not set(words(body)) <= set(words(got[1]["title"] + " " + got[1]["file"]))):
            yield {"open": got[0]["id"], "page": 1, "say": T(f"Here is “{got[0]['title']}”.", f"Voici « {got[0]['title']} ».")}
            got = got[1:4]
            if got:
                yield {"books": got}
            return
        yield {"say": (T(f"I found {len(got)} books." if len(got) > 1 else "I found one book.", f"J’ai trouvé {len(got)} livres." if len(got) > 1 else "J’ai trouvé un livre.") if got else T(f"Nothing in the library speaks of “{body}”.", f"Rien dans la bibliothèque ne parle de « {body} »."))}
        yield {"books": got}
    elif act == "fix":
        yield {"act": "thinking"}
        yield {"fixed": correct(sp, body or text), "was": body or text}
    elif act == "translate":
        to = next((n for n, w in (("English", "english|anglais|الانجليزية"), ("French", "french|francais|الفرنسية"), ("Arabic", "arabic|arabe|العربية")) if re.search(rf"\b(?:{w})", _flat(text[:120]))), None) or ("English" if lang(body) != "English" else "French")
        yield {"act": "thinking"}
        for w in _flow(sp, [{"role": "system", "content": f"Translate the text of the reader into {to}. Write only the translation."}, {"role": "user", "content": body[:2400]}], 900, heat=.1, books=False):
            yield {"over": True} if w is None else {"say": w}
    elif act in ("summary", "name"):
        pid = here if act == "name" or THIS.match(_flat(body)) else ""
        if not pid and body and act == "summary":
            pid = next((b["id"] for b in books(out, room, body, 1, speak)), "")
        if not pid:
            yield {"say": T("Open the book first, or tell me its title.", "Ouvre d’abord le livre, ou dis-moi son titre.")}
            return
        m, parts = room.of[pid], extract(room, pid)
        if not parts:
            yield {"say": T(f"“{m['title']}” holds no text I can read.", f"« {m['title']} » ne contient pas de texte que je puisse lire.")}
            return
        yield {"act": "thinking"}
        if act == "name":
            d = json.loads(sp.whole([{"role": "system", "content": "Give this file a short clear name in the language of its text: 3 to 8 words, no date format, no file ending."}, {"role": "user", "content": parts[:1500]}], 60, {"type": "object", "properties": {"name": {"type": "string", "maxLength": 80}}, "required": ["name"]}, .1))
            p = original(out, pid)
            name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", d["name"]).strip(" .")
            yield {"say": T("I would call it:", "Je l’appellerais :")}
            yield {"file": {"path": str(p), "name": name + p.suffix, "was": p.name}} if p and name and not m.get("inside") else {"say": " " + name}
            return
        got = ""
        try:
            for w in _flow(sp, [{"role": "system", "content": f"Sum up the text of the reader in {speak}, in 4 or 5 plain sentences. Say only what the text says."}, {"role": "user", "content": f"{m['title']}\n\n{parts}"}], 320):
                got = "" if w is None else got + w
                yield {"over": True} if w is None else {"say": w}
        except Closed:
            yield from _closed(sp, out, T)
            return
        ctx |= {"text": got.strip(), "books": True, "title": m["title"], "draft": ""}
        yield {"from": [{"id": pid, "title": m["title"], "page": 1, "text": ""}]}
    elif act == "talk":
        yield {"act": "thinking"}
        yield from _herself(sp, out, text, T, speak)
    else:
        got = passages(out, room, text, here) or passages(out, room, text)
        if not got and (sp.choice() or {}).get("how") == "key" and not ctx.get("planned"):       # perhaps it was no question for the books at all
            yield {"act": "thinking"}
            try:
                other = [s for s in wishes.steps_of(wishes.plan(sp, text, talk.past(out, False), bool(here), bool(talk.draft(out))), text) if s["act"] not in ("ask", "find", "open")][:1]
            except ValueError:
                other = []
            if other:
                ctx["planned"] = True
                if other[0]["act"] == "said" and ASKS.search(_flat(text)):
                    yield {"own": True}         # what a mind knows by itself, not what the books say
                yield from wishes.do(sp, out, room, other[0], text, ctx.get("at", ""), ctx, T, speak) if other[0]["act"] in wishes.MINE else _step(sp, out, room, other[0], text, here, ctx, T, speak)
                return
        if not got and not here and (yield from _mails(sp, out, text, T, speak)):
            return
        if not got and not company.theirs(text, here):
            yield {"act": "thinking"}
            yield from _herself(sp, out, text, T, speak)
            return
        if not got:
            yield {"say": T("I found nothing about this in your books, so I will not guess.", "Je n’ai rien trouvé là-dessus dans tes livres, et je ne veux pas inventer.", "لم أجد شيئا عن هذا في كتبك، ولا أريد أن أخمّن.")}
            return
        k = talk.key(text, got, speak)
        old = talk.known(out, k)
        if old:                                 # the same question on the same pages: nothing is asked twice
            yield {"act": "thinking", "from": got}
            yield {"say": old["say"]}
            yield {"cited": old["cited"], "kept": True}
            return
        yield {"act": "thinking", "from": got}
        given = "\n".join(f"[{n}] ({g['title'][:70]}, page {g['page']}) {g['text']}" for n, g in enumerate(got, 1))
        said = held = shown = ""
        words_ = _flow(sp, [{"role": "system", "content": f"You answer from the numbered passages of the reader's own books, in {speak}, in at most 3 short sentences. After each fact, write the number of its passage, like [1]. If the passages do not hold the answer, write only: NOTHING"}, {"role": "user", "content": f"{given}\n\nQuestion: {text}"}], 260, heat=.1)
        while True:
            try:
                w = next(words_)
            except StopIteration:
                break
            except Closed:
                yield from _closed(sp, out, T)
                yield {"cited": []}
                return
            except ValueError as e:             # full or silent: the pages are still worth something
                yield {"over": True}
                l = minds.closed(out, sp)
                if l and not ctx.get("planned"):        # those that see no books may still know that no book was meant
                    ctx["planned"] = True
                    try:
                        other = [s for s in wishes.steps_of(wishes.plan(sp, text, talk.past(out, False), bool(here), bool(talk.draft(out))), text) if s["act"] in wishes.MINE][:1]
                    except ValueError:
                        other = []
                    if other:
                        if other[0]["act"] == "said" and ASKS.search(_flat(text)):
                            yield {"own": True}
                        yield from wishes.do(sp, out, room, other[0], text, ctx.get("at", ""), ctx, T, speak)
                        yield {"cited": [], "drop": True}
                        return
                yield {"say": T("My minds are full or silent now. The answer should stand on one of these pages:", "Mes esprits sont pleins ou muets pour l’instant. La réponse devrait se trouver sur une de ces pages :", "عقولي ممتلئة أو صامتة الآن. قد تجد الجواب في إحدى هذه الصفحات:"), "note": str(e), "allow": l}
                yield {"cited": []}
                return
            if w is None:
                said = held = shown = ""
                yield {"over": True}
                continue
            said += w
            if "NOTHING".startswith(said.strip()[:7]):
                continue
            held += w
            told, last = _sentences(said)
            if last and any(t.startswith(last) for t in told) or not last and len(told) > 1 and told[-1] in told[:-1]:
                if last in told or not last and held.strip():       # she says the same thing again: enough
                    said = said[:len(said) - len(held)]
                    held = ""
                    break
                continue                        # perhaps the same sentence again: wait before it is shown
            yield {"say": held}
            shown += held
            held = ""
        if held.strip():
            yield {"say": held}
            shown += held
        if said.strip().startswith("NOTHING") or not said.strip():
            from . import agenda
            days = agenda.find(out, text)
            if days:
                yield {"say": T("The books do not say it, but your calendar does:", "Les livres ne le disent pas, mais ton calendrier oui :", "الكتب لا تذكره، لكن تقويمك يذكره:"), "days": days}
                return
            if not here:
                yield {"over": True, "cited": [], "drop": True}
                if (yield from _mails(sp, out, text, T, speak)):
                    return
            if not company.theirs(text, here):  # it was no question for the books: she answers it herself
                yield {"over": True, "cited": [], "drop": True}
                yield from _herself(sp, out, text, T, speak)
                return
            yield {"say": T("I looked in your files, and the answer is not in them. These pages come closest.", "J’ai cherché dans tes fichiers, et la réponse n’y est pas. Ces pages s’en approchent le plus.", "بحثت في ملفاتك، والجواب ليس فيها. هذه أقرب الصفحات.")}
        elif not re.search(r"\[\d\]", said) or lang(said) in {lang(g["text"]) for g in got} and not supported(said, got):
            yield {"unsure": True}
        elif re.search(r"^(?:when|quand)\b|what date|quelle date|متى|موعد", _flat(text)) and not re.search(r"\d{4}|\d{1,2}[/.\-:h]\d|(?:january|february|march|april|may|june|july|august|september|october|november|december|janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre|monday|tuesday|wednesday|thursday|friday|saturday|sunday|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)", fold(said)):
            yield {"say": T("\n\nBut no date answers your question on these pages.", "\n\nMais aucune date ne répond à ta question dans ces pages.")}
        cited = sorted({int(n) for n in re.findall(r"\[(\d)\]", said) if int(n) <= len(got)})
        if shown.strip() and cited:
            talk.learn(out, k, {"say": shown, "cited": cited})
        yield {"cited": cited}


def _mails(sp, out, text, T, speak):
    """The books do not know it: perhaps a mail does. Only one that holds most of the words is worth showing."""
    from . import mailask, post
    if not post.any_(out) or not ASKS.search(_flat(text)) and "?" not in text and "؟" not in text:
        return False
    return (yield from mailask.answer(sp, out, {"who": [], "named": "", "text": text}, T, speak, sure=True))


def _near(text: str, got: list) -> bool:
    """Do these pages speak of what was asked? Its longest words must stand in them, at least by their beginnings."""
    ws = sorted({w for w in re.findall(r"\w{4,}", keys(text) or "")}, key=len, reverse=True)[:3]
    all_ = _flat(" ".join(f"{g['title']} {g['text']}" for g in got))
    return bool(got) and (not ws or sum(_flat(w)[:5] in all_ for w in ws) >= (len(ws) + 1) // 2)


def _herself(sp, out, text, T, speak):
    """Her own words, not those of the books; it is said when it was a question."""
    from . import company
    try:
        for w in company.free(sp, out, text, speak, sp.settings().get("name") or "Warqa", AGAIN):
            yield {"over": True} if w is None else {"say": w}
    except ValueError as e:                     # full or silent
        yield {"over": True}
        yield {"say": T("My minds are full or silent now. Ask me again in a moment.", "Mes esprits sont pleins ou muets pour l’instant. Redemande-moi dans un moment.", "عقولي ممتلئة أو صامتة الآن. اسألني بعد قليل."), "note": str(e)}
        return
    if ASKS.search(_flat(text)):
        yield {"own": True}


def _closed(sp, out, T):
    l = minds.closed(out, sp)
    n = ", ".join(x["name"] for x in l)
    yield {"say": T(f"This needs passages from your books. {n} may learn from what they get, so I send them none unless you allow it.", f"Il me faut des passages de tes livres. {n} peuvent apprendre de ce qu’ils reçoivent ; je ne leur envoie donc rien sans ton accord.", f"أحتاج هنا إلى مقاطع من كتبك. قد تتعلم {n} مما تتلقاه، لذلك لا أرسل إليها شيئا دون إذنك."), "allow": l}


def _do(out, room, wish, here, T, ctx=None):
    """What she does herself, or opens where it is done. She changes and sends nothing without the reader's press."""
    from . import aide, remind
    act = wish["act"]
    if act == "remind":
        if not wish["at"]:
            yield {"say": T("When shall I remind you?", "Quand dois-je te le rappeler ?", "متى أذكّرك؟"), "when": wish["say"], "book": here}
            return
        if not wish["say"]:
            yield {"say": T("What shall I remind you of?", "De quoi dois-je te rappeler ?", "بماذا أذكّرك؟")}
            return
        r = remind.add(out, wish["say"], wish["at"], here, wish["again"])
        yield {"say": T("I will remind you:", "Je te le rappellerai :", "سأذكّرك:"), "reminder": r}
    elif act == "days":
        from . import agenda
        l = agenda.between(out, wish["from"], wish["to"])
        due = [r for r in remind.load(out)["list"] if wish["from"] <= r["at"][:10] <= wish["to"]]
        open_ = wish.get("open")
        if not l and not due:
            new = [c for c in aide.brief(out)["rows"] if c["kind"] == "agenda"] if not agenda.load(out)["events"] else []
            if new:
                yield {"say": T("Your calendar is still empty, but I found one among your files. Shall I mark its dates?", "Ton calendrier est encore vide, mais j’en ai trouvé un dans tes fichiers. Dois-je marquer ses dates ?", "تقويمك ما زال فارغا، لكني وجدت تقويما بين ملفاتك. هل أسجّل تواريخه؟"), "cards": new}
            elif open_:
                yield {"say": T("Nothing is coming in your calendar. Say for example: put the exam on my calendar on 12 January at 9.", "Rien à venir dans ton calendrier. Dis par exemple : mets l’examen dans mon calendrier le 12 janvier à 9h.", "لا شيء قادم في تقويمك. قل مثلا: ضع الامتحان في تقويمي 12 جانفي الساعة 9.")}
            elif wish.get("what"):
                yield {"say": T("I see none in your calendar for these days.", "Je n’en vois pas dans ton calendrier pour ces jours.", "لا أرى شيئا من ذلك في تقويمك لهذه الأيام.")}
            else:
                yield {"say": T("Nothing is in your calendar for these days.", "Il n’y a rien dans ton calendrier pour ces jours.", "لا شيء في تقويمك لهذه الأيام.")}
        else:
            most, more = 10 if open_ else 20, ""
            if len(l) > most:
                more = T(f" The next {most} of {len(l)}:", f" Les {most} prochaines sur {len(l)} :", f" أقرب {most} من {len(l)}:")
            yield {"say": T("I see no such date then, but this is in your calendar:", "Je ne vois pas cela à ces dates, mais voici ce qu’il y a dans ton calendrier :", "لا أرى ذلك في هذه الأيام، لكن هذا ما في تقويمك:") if wish.get("what") else T("This is in your calendar:", "Voici ce qu’il y a dans ton calendrier :", "هذا ما في تقويمك:") if not more else T("This comes next in your calendar.", "Voici ce qui arrive dans ton calendrier.", "هذا ما هو قادم في تقويمك.") + more, "days": l[:most], "whole": True}
            for r in due[:6]:
                yield {"reminder": r}
    elif act == "mark":
        from . import agenda
        e = agenda.said(wish["text"])
        if not e:
            yield {"say": T("On which day? Say for example: put the exam on my calendar on 12 January at 9.", "Quel jour ? Dis par exemple : mets l’examen dans mon calendrier le 12 janvier à 9h.", "في أي يوم؟ قل مثلا: ضع الامتحان في تقويمي 12 جانفي الساعة 9.")}
            return
        n = agenda.add(out, [e])
        got = next(x for x in agenda.load(out)["events"] if agenda._key(x) == agenda._key(agenda._clean(e)))
        yield {"say": T("It is in your calendar:", "C’est dans ton calendrier :", "هو الآن في تقويمك:") if n else T("It was in your calendar already:", "C’était déjà dans ton calendrier :", "كان في تقويمك من قبل:"), "marked" if n else "days": got if n else [got]}
    elif act == "brief":
        b = aide.brief(out)
        rows = [x for x in b["rows"] if x["kind"] != "tip"]
        yield {"say": T(f"You have {b['have']['n']} books here.", f"Tu as {b['have']['n']} livres ici.", f"عندك هنا {b['have']['n']} كتب.") + " " + (T("This needs you:", "Voici ce qui t’attend :", "هذا ما ينتظرك:") if rows else T("Nothing is due. You can rest, and so can I.", "Rien d’urgent. Tu peux te reposer, et moi aussi.", "لا شيء مستعجل. يمكنك أن ترتاح، وأنا أيضا.")), "cards": rows or b["rows"]}
    elif act == "tour":
        b = aide.brief(out)
        yield {"say": T("I find files, answer from their pages, and do small jobs. For your shelves, I would start here:", "Je trouve des fichiers, je réponds avec leurs pages et je fais de petits travaux. Pour tes étagères, je commencerais ici :", "أجد الملفات وأجيب من صفحاتها وأقوم بأعمال صغيرة. لرفوفك أبدأ من هنا:"), "cards": b["tips"][:5]}
    elif act == "recall":
        yield {"go": "recall", "say": T("Nobody remembers names. I will ask you a few questions.", "Personne ne retient les noms. Je vais te poser quelques questions.", "لا أحد يتذكر الأسماء. سأطرح عليك بعض الأسئلة.")}
    elif act == "have":
        got = books(out, room, wish["text"])
        if got:
            yield {"say": T("Yes, I think so:", "Oui, je crois :", "نعم، أظن ذلك:"), "books": got}
        else:
            yield {"say": T("Not on the shelves. I will look among all the file names of this computer.", "Pas sur les étagères. Je regarde parmi tous les noms de fichiers de cet ordinateur.", "ليس على الرفوف. سأبحث في أسماء كل ملفات هذا الحاسوب."), "go": "files?see=find&q=" + aide._quote(wish["text"])}
    elif act == "template":
        yield {"go": f"templates/{wish['id']}", "say": T("I have a template for that. Your details are already in it.", "J’ai un modèle pour cela. Tes informations y sont déjà.", "عندي قالب لذلك، وبياناتك موجودة فيه.")}
    if act not in ("convert", "share"):
        return
    if act == "convert" and ctx and (ctx.get("text") or not here and not wish.get("which") and ctx.get("draft")):       # the text that was just written, as a file
        from . import drafts
        i = ctx.get("draft") or drafts.save(out, {"title": ctx.get("title") or "", "text": ctx["text"]})["id"]
        try:
            p = drafts.make(room, drafts.load(out, i), wish["to"])
        except ValueError as e:
            yield {"say": str(e)}
            return
        yield {"say": T(f"It is saved as “{p.name}”, in the folder “My texts”.", f"C’est enregistré sous « {p.name} », dans le dossier « My texts ».", f"حُفظ باسم «{p.name}» في المجلد «My texts»."), "made": p.name}
        return
    got = books(out, room, wish["which"], 3) if wish.get("which") else []
    if got:                                     # named in the wish; otherwise the open book is meant
        here = got[0]["id"]
        yield {"say": T(f"I take “{got[0]['title'][:80]}”. ", f"Je prends « {got[0]['title'][:80]} ». ", f"آخذ «{got[0]['title'][:80]}». "), "books": got[1:]}
    if not here:
        yield {"say": T("Open the book first, then ask me again.", "Ouvre d’abord le livre, puis redemande-moi.", "افتح الكتاب أولا ثم اطلب مني من جديد.")}
    if act == "convert":
        yield {"go": f"quick/{here}?to={wish['to']}", "say": T("It is on the tray. Press “Do it”.", "C’est sur le plateau. Appuie sur « Lancer ».", "وضعته على الصينية. اضغط «نفّذ».")}
    else:
        yield {"share": here, "how": "" if got else wish["how"],         # a book she guessed is only shown, the reader presses
                "say": T("Here are the ways to give it.", "Voici comment le donner.", "هذه طرق إرساله.")}


def extract(room, pid, most=5200) -> str:
    """The beginning of a book and the first lines of its sections."""
    parts, size, seen = [], 0, set()
    ps = room.passages(pid)
    for n, t in enumerate(ps):
        if t.get("r"):
            continue
        body = " ".join(x[4] for x in t["l"])
        piece = body if n < 3 else body[:420] if t["s"] not in seen else ""
        if piece:
            head = f"{t['s']}: " if t["s"] and t["s"] not in seen else ""
            seen.add(t["s"])
            parts.append(head + piece)
            size += len(parts[-1])
        if size > most:
            break
    return "\n".join(parts)[:most]


def correct(sp: Spirit, text: str) -> str:
    """Spelling and grammar only. A piece whose numbers or formulas changed keeps its first form."""
    out = []
    for para in text[:12_000].split("\n"):
        lead = re.match(r"\s*(?:\d{1,2}[).]\s*)?(?:[a-h]\)\s*)?", para)[0]
        core = para[len(lead):]
        if len(re.findall(r"[^\W\d_]{2,}", core)) < 2:
            out.append(para)
            continue
        maths = re.findall(r"\$[^$]*\$", core)
        plain = core
        for n, f in enumerate(maths):
            plain = plain.replace(f, f"⟦{n}⟧", 1)
        how = {"French": ("Corrige les fautes d'orthographe et de grammaire de ce texte. Garde les mêmes mots et les signes comme ⟦0⟧. Écris seulement le texte corrigé.", "Texte", "Les élève a fini leur exercices hier.", "Les élèves ont fini leurs exercices hier."), "Arabic": ("صحح الأخطاء الإملائية والنحوية في هذا النص. حافظ على الكلمات نفسها وعلى العلامات مثل ⟦0⟧. اكتب النص المصحح فقط.", "النص", "ذهب الطلاب الي المدرسه", "ذهب الطلاب إلى المدرسة"), "English": ("Correct the spelling and grammar mistakes of this text. Keep the same words and signs like ⟦0⟧. Write only the corrected text.", "Text", "The student have finish there homework yesterday.", "The students finished their homework yesterday.")}[lang(core)]
        got = sp.whole([{"role": "user", "content": f"{how[0]}\n\n{how[1]} : {how[2]}"}, {"role": "assistant", "content": how[3]}, {"role": "user", "content": f"{how[0]}\n\n{how[1]} : {plain}"}], max(80, len(plain) // 2), heat=0)
        got = re.sub(r"^\s*[\"“«]|[\"”»]\s*$", "", got.split("\n")[0]).strip()
        got = _mend(plain, re.sub(rf"^{how[1]}\s*:\s*", "", got))
        for n, f in enumerate(maths):
            got = got.replace(f"⟦{n}⟧", f)
        out.append(lead + got)
    return "\n".join(out)


def _mend(old: str, new: str) -> str:
    """The text of the reader with the corrected forms of its own words: the model may not take words away, add any, or put others."""
    import difflib
    a, b = re.findall(r"\S+|\s+", old), re.findall(r"\S+", new)
    own = [k for k, w in enumerate(a) if not w.isspace()]
    bare = lambda w: re.sub(r"^\W+|\W+$", "", w)
    like = lambda x, y: difflib.SequenceMatcher(None, fold(bare(x)), fold(bare(y)), autojunk=False).ratio()
    small = {fold(w) for w in "a à ont est et sont ai ais ait on ou où la là ce se ces ses c'est s'est is are was were has have do does did its it's their there they're your you're then than to too".split()}
    for tag, i0, i1, j0, j1 in difflib.SequenceMatcher(None, [bare(a[k]) for k in own], [bare(w) for w in b], autojunk=False).get_opcodes():
        if tag != "replace":
            continue
        used = j0
        for k in own[i0:i1]:
            best = max(range(used, j1), key=lambda j: like(a[k], b[j]), default=None)
            if best is None:
                break
            x, y = bare(a[k]), bare(b[best])
            if not x or not y or re.findall(r"\d+|⟦", x) != re.findall(r"\d+|⟦", y):
                continue
            near = like(x, y)
            if near >= .6 or fold(x) in small and fold(y) in small and i1 - i0 == j1 - j0 and best - j0 == own.index(k) - i0:
                a[k] = a[k].replace(x, y, 1)
                used = best + 1
    return "".join(a)


def _sentences(t: str) -> tuple[list, str]:
    """The finished sentences and the one that is being written, without the numbers of the pages."""
    bits = re.split(r"(?<=[.!?؟])\s+", re.sub(r"\s*\[\d?\]?\s*", " ", t).strip())
    bits = [_flat(b).strip(" .!?؟") for b in bits if b.strip()]
    done = bool(re.search(r"[.!?؟]\s*(?:\[\d\]?\s*)?$", t))
    return (bits, "") if done else (bits[:-1], bits[-1] if bits else "")


def supported(said: str, got: list) -> bool:
    """Do the words of the answer stand in the pages it was given? A small model sometimes invents."""
    pages = {w[:6] for g in got for w in words(g["text"] + " " + g["title"])}
    own = [w[:6] for w in words(re.sub(r"\[\d\]", " ", said)) if len(w) > 3 and w not in IDLE]
    return not own or sum(w in pages for w in own) >= .6 * len(own)
