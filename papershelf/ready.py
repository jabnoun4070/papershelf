"""Whether everything is ready: the parts that are fetched once, the keys that may stop working, and what an update left behind.

What is missing is only fetched after the reader pressed the button. It comes one part after the other beside all other work, goes on where it stopped, and goes on by itself after a restart, because the reader has already agreed. The keys are tried when the reader asks, and once after an update.
"""
from __future__ import annotations

import datetime as dt
import shutil
import threading
import time
from pathlib import Path

from . import __version__, eyes, hubs, lab, locker, minds, nearby, ocr, pen, post, sight, spirit, together, vault, voice

LOCK = threading.RLock()
USES = ("study", "research", "office", "mail", "code", "photos")
NEED = {"photos": {"study", "photos"}, "mind": {"study", "research", "office"}, "pen": {"study", "research", "office"}, "room": {"code"}, "glance": {"photos"}, "sight": set(), "mini": set(), "voice": set(), "tongue": set(), "near": {"study", "research", "office"}}      # what each use wants
TABS = {"research": {"research"}, "mail": {"mail"}, "code": {"code"}}
MB = 1_000_000


def state(out) -> dict:
    d = vault.load(Path(out) / "ready.json", {})
    return {"uses": [u for u in d.get("uses") or [] if u in USES], "set": d.get("set") or "", "version": d.get("version") or "", "want": [w for w in d.get("want") or [] if w in NEED], "mind": d.get("mind") or "",
            "tips": d.get("tips") or [], "tour": d.get("tour") or "", "less": [t for t in d.get("less") or [] if t in TABS], "tried": d.get("tried") or {}, "no": [str(i) for i in d.get("no") or []]}


def keep(out, **k) -> dict:
    with LOCK:
        d = {**state(out), **k}
        vault.save(Path(out) / "ready.json", d)
        return d


# ---------- the parts ----------
def _mind(d: dict) -> dict:
    m = d["mind"] or spirit.advised()
    return next((x for x in spirit.MINDS if x["id"] == m), spirit.MINDS[0])


def _part(i: str, d: dict, sp) -> tuple[str, int]:
    """(ok, get, old or no; how much there is to fetch). Old: it was here, and the new version of the program wants another one."""
    if i in ("glance", "sight", "mini"):
        return sight.part(i, sp)
    if i == "voice":
        return ("ok", 0) if voice.ready() else ("no", 0) if not eyes.state()["can"] else ("get", voice.size())
    if i == "near":
        return ("ok", 0) if nearby.ready() else ("no", 0) if not eyes.state()["can"] else ("get", nearby.size())
    if i == "tongue":
        return ("ok", 0) if sp.tongue() else ("no", 0) if spirit.sys.platform not in spirit.ENGINE else ("get", spirit.TONGUE["size"] + (0 if sp.server() else spirit.ENGINE[spirit.sys.platform][1]))
    if i == "photos":
        s = eyes.state()
        old = eyes.home().is_dir() and any(eyes.home().glob("*.onnx"))
        return ("ok", 0) if s["ready"] else ("no", 0) if not s["can"] else ("old" if old else "get", s["size"])
    if i == "mind":
        if sp.choice():
            return "ok", 0
        have = next((m for m in spirit.MINDS if sp.mind(m["id"]).is_file()), None)
        if spirit.sys.platform not in spirit.ENGINE:
            return "no", 0
        return ("old", spirit.ENGINE[spirit.sys.platform][1]) if have else ("get", spirit.ENGINE[spirit.sys.platform][1] + _mind(d)["size"])
    if i == "pen":
        lack, old = [x for x in pen.PACKS if not pen.here(x)], [x for x in pen.PACKS if pen.stale(x)]
        size = sum(pen.PACKS[x]["size"] for x in {*lack, *old})
        return ("ok", 0) if not size else ("old" if old else "get", size)
    if lab.ready():
        return "ok", 0
    return "old" if lab.room().parent.is_dir() and any(lab.room().parent.iterdir()) else "get", lab.SIZE


def _bring(i: str, d: dict, sp, step) -> None:
    if i in ("glance", "sight", "mini"):
        sight.bring(i, sp, step)
    elif i == "voice":
        voice.bring(step)
    elif i == "near":
        nearby.bring(step)
    elif i == "tongue":
        sp.bring_tongue(step)
    elif i == "photos":
        eyes.fetch(step)
    elif i == "mind":
        have = next((m["id"] for m in spirit.MINDS if sp.mind(m["id"]).is_file()), None)
        sp.fetch(have or _mind(d)["id"], step)
    elif i == "pen":
        pen.fetch([x for x in pen.PACKS if not pen.here(x) or pen.stale(x)], step)
    else:
        lab.bring([], step)
        for old in lab.room().parent.iterdir():         # the room of an earlier version is no longer opened
            if old.is_dir() and old != lab.room():
                shutil.rmtree(old, ignore_errors=True)


class Stopped(Exception):
    pass


class Getter:
    """Fetches the wanted parts one after the other, beside all other work."""

    def __init__(self, out, sp):
        self.out, self.sp, self.now, self.at, self.said, self.end, self.on = Path(out), sp, "", [0, 0], {}, False, False
        self.pause = 8

    def wants(self) -> list[str]:
        return state(self.out)["want"]

    def add(self, ids, mind="") -> None:
        ids = [i for i in ids if i in NEED]
        if mind in [m["id"] for m in spirit.MINDS]:
            keep(self.out, mind=mind)
        d = state(self.out)
        lack = {i: _part(i, d, self.sp) for i in ids}
        ids = [i for i, (s, _) in lack.items() if s in ("get", "old")]
        need = sum(lack[i][1] for i in ids)
        eyes.home().mkdir(parents=True, exist_ok=True)
        if need and shutil.disk_usage(eyes.home()).free < need * 1.3 + 300 * MB:
            raise ValueError(f"There is not enough room on the disk: about {need * 1.3 / 1e9:.1f} GB are needed.")
        with LOCK:
            keep(self.out, want=[*d["want"], *[i for i in ids if i not in d["want"]]])
            for i in ids:
                self.said.pop(i, None)
        self.go()

    def go(self) -> None:
        with LOCK:
            if self.on or not self.wants():
                return
            self.on, self.end = True, False
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self) -> None:
        """Nothing more is fetched. What has come stays, and goes on from there the next time."""
        self.end = True
        keep(self.out, want=[])

    def _step(self, done, total, say=None):
        if self.end:
            raise Stopped
        self.at = [done, total]

    def _run(self):
        try:
            while not self.end and (want := self.wants()):
                i, d = want[0], state(self.out)
                self.now, self.at = i, [0, 0]
                try:
                    for go in range(4):
                        try:
                            if _part(i, d, self.sp)[0] in ("get", "old"):
                                _bring(i, d, self.sp, self._step)
                            self.said[i] = [True, ""]
                            break
                        except ValueError as e:         # a connection that broke is tried again; what came is kept
                            self.said[i] = [False, str(e)]
                            if go == 3 or "stopped" not in str(e):
                                break
                            for _ in range(int(self.pause * (go + 1) * 5)):
                                if self.end:
                                    raise Stopped from None
                                time.sleep(.2)
                except Stopped:
                    self.said.pop(i, None)
                    return
                except Exception as e:
                    self.said[i] = [False, f"It stopped ({type(e).__name__})."]
                    print(f"A part could not be fetched: {i}: {type(e).__name__}: {e}", flush=True)
                keep(self.out, want=[w for w in self.wants() if w != i])
        finally:
            self.now = ""
            with LOCK:
                self.on = False


# ---------- the keys ----------
def _tried(out, sp, box) -> dict:
    """Each key is used once at the place it belongs to: {name: [works, what was said]}."""
    got, keys = {}, locker.about(out)
    for a in post.state(out)["accounts"]:
        if not a.get("paused"):
            box.look(a)
            b = next((x for x in post.state(out)["accounts"] if x["id"] == a["id"]), a)
            got["mail-" + a["id"]] = [b.get("state") != "key", b.get("said") or ""]
    places = sp.settings().get("places") or {}
    for k in places:
        if k in minds.PLACES and "mind-" + k in keys:
            key = locker.get(out, "mind-" + k)
            try:
                minds.models(k, "" if key == "-" else key, places[k].get("url") or "")
                got["mind-" + k] = [True, ""]
            except ValueError as e:
                got["mind-" + k] = [False, str(e)]
    if "github" in keys:
        try:
            hubs.who(out)
            got["github"] = [True, ""]
        except (ValueError, LookupError) as e:
            got["github"] = [False, str(e) if isinstance(e, ValueError) else ""]
    return got


def check(out, sp, box, step=lambda *a: None) -> str:
    got = _tried(out, sp, box)
    keep(out, tried={k: [*v, int(time.time())] for k, v in got.items()})
    bad = sum(not v[0] for v in got.values())
    return "There is no key to check." if not got else "All keys work." if not bad else "1 key does not work." if bad == 1 else f"{bad} keys do not work."


# ---------- the whole picture ----------
def rows(srv, out) -> list[dict]:
    d, sp, get = state(out), srv.spirit, srv.getter
    uses, keys = set(d["uses"]), locker.about(out)
    r = []

    def add(i, icon, name, why, st, go="", act="", size=0, say="", **k):
        r.append({"id": i, "icon": icon, "name": name, "why": why, "state": st, "go": go, "act": act, "size": size, "say": say, **k})

    src = vault.load(Path(out) / "source.json", {})
    folder = Path(src.get("folder") or "")
    add("folder", "folder", "Your folder", str(folder) if src.get("folder") else "", "ok" if src.get("folder") and folder.is_dir() else "bad", "files?see=folders", "Choose folders", say="" if src.get("folder") and folder.is_dir() else "This folder was not found. Is its disk connected?")
    for i, icon, name, why in (("photos", "camera", "Reading photos and formulas", "Photos of pages become text, tables and formulas you can change."), ("mind", "lamp", "Warqa's mind", "She answers from your pages, sums up, corrects and translates."),
                               ("near", "search", "Search by meaning", "It finds what says the same with other words, or in another language. Each file is read for it once, quietly, on this computer."), ("glance", "eye", "A glance at your pictures", "Optional. Figures and photos are sorted by what they show, and found by it."), ("sight", "figure", "Pictures in words", "Optional. One sentence about a picture, written here on this computer."),
                               ("voice", "voice", "A natural voice for Warqa", "Optional. She speaks English, French and Arabic with a human voice, on this computer."),
                               ("tongue", "globe", "A translator", "Optional. A small model made only for translating, between English, French, Arabic and thirty other languages. It works on this computer."),
                               ("pen", "pen", "The checkers for writing", "Mistakes in English, French and Arabic, with what is right."), ("room", "code", "The closed room for code", "Code you do not know runs in it, without internet and without your files.")):
        st, size = _part(i, d, sp)
        said = get.said.get(i)
        k = {"part": True, "wanted": bool(NEED[i] & uses) if uses else i not in ("room", "glance", "sight", "voice", "tongue")}
        if i == "mind":
            k["minds"] = [{"id": m["id"], "size": m["size"], "say": m["say"], "advised": m["id"] == spirit.advised(), "fits": spirit.memory() >= m["needs"]} for m in spirit.MINDS]
            c = sp.choice()
            k["used"] = c["name"] if c else ""
            if c and c["how"] == "key":
                p = d["tried"].get("mind-" + c["place"])
                if p and not p[0]:
                    st = "bad"
                    said = p
        if i in get.wants() and st != "ok":
            st = "busy" if get.now == i else "wait"
        add(i, icon, name, why, st, {"mind": "minds", "pen": "writing", "room": "code", "photos": "quick?task=rebuild", "glance": "pictures", "sight": "pictures", "voice": "spirit", "near": "search", "tongue": "quick?task=translate"}[i], "", size, said[1] if said and not said[0] else "", **k)
    if not ocr.program():
        add("scans", "search", "Reading scans", "The text of scanned pages.", "bad", say="Tesseract is missing. The installer for Windows brings it; elsewhere, install the package tesseract-ocr.")
    boxes = post.state(out)["accounts"]
    bad = [a for a in boxes if a.get("state") == "key"]
    add("mail", "mail", "Your mail", "Warqa tells you what matters in it. She only reads.", "bad" if bad else "ok" if boxes else "add", "mail/accounts" if boxes else "mail", "Get a new key" if bad else "Connect the mail" if not boxes else "", say=f"The mail of {bad[0]['address']} needs a new key." if bad else "", n=len(boxes), wanted="mail" in uses)
    places = [p for p in minds.about(out, sp) if p["here"]]
    dead = [p for p in places if (t := d["tried"].get("mind-" + p["id"])) and not t[0]]
    add("keys", "key", "A stronger mind behind your own key", "Optional. Gemini, Groq, OpenAI and others answer better, but your question goes there.", "bad" if dead else "ok" if places else "add", "minds", "Get a new key" if dead else "" if places else "Choose one", say=d["tried"]["mind-" + dead[0]["id"]][1] if dead else "", n=len(places))
    t = d["tried"].get("github")
    have = "github" in keys
    add("github", "code", "Your GitHub account", "Optional. Your notebooks open in Colab in one step.", "bad" if have and t and not t[0] else "ok" if have else "add", "code/github", "Get a new key" if have and t and not t[0] else "" if have else "Connect it", say=t[1] if have and t and not t[0] else "", wanted="code" in uses)
    phones = len(srv.phones.kept()["phones"])
    add("phone", "phone", "Your phone", "Photos come from it to the shelves, and files go back.", "ok" if phones else "add", "phone", "" if phones else "Connect the phone", n=phones, wanted="photos" in uses)
    on = srv.disk.state["on"]
    add("names", "search", "Every file name of this computer", "Any file is found while you type. Only names, sizes and dates are read.", "ok" if on else "add", "files?see=find", "" if on else "Switch it on")
    fc = together.state(out)
    if fc["here"] or fc["on"]:
        add("flowcraft", "pen", "FlowCraft, for drawings", "Your diagrams and posters stand on the shelves as books, and open there again.", "ok" if fc["on"] else "add", "together", "" if fc["on"] else "Put my drawings on the shelves", version=fc.get("version", ""))
    copies = vault.copies(out)
    add("copies", "shield", "A copy of your own work", "Your notes, corrections and texts, copied on every day you change something.", "ok" if copies else "add", "care", "" if copies else "Make a copy now")
    return r


def early(out) -> bool:
    """Whether this library was used before it had a guide."""
    out = Path(out)
    if any((out / f).is_file() for f in ("reminders.json", "mail.json", "pen.json", "scholar.json")) or {k for k in vault.load(out / "look.json", {})} - {"lang"}:
        return True
    a = vault.load(out / "aide.json", {})
    return bool(a.get("used") or a.get("away")) or bool(vault.load(out / "user.json", {})) or (a.get("set") or {}).get("read", "9") < dt.date.today().isoformat()


def about(srv, out) -> dict:
    d, g = state(out), srv.getter
    if not d["version"] and not d["uses"]:       # who has begun the first steps goes on with them
        if early(out):                          # what the last small update wrote down, if there was one
            up = srv.updates.about().get("result") or {}
            d["version"] = str((up.get("before") if up.get("version") == __version__ else up.get("version")) or "1.0.0")
    used = vault.load(Path(out) / "aide.json", {}).get("used") or {}
    try:
        free = shutil.disk_usage(eyes.home() if eyes.home().is_dir() else Path.home()).free
    except OSError:
        free = 0
    return {**{k: d[k] for k in ("uses", "set", "tour", "less", "no")}, "version": __version__, "before": d["version"] if d["version"] != "1.0.0" else "", "first": not d["version"], "new": bool(d["version"]) and d["version"] != __version__,
            "tips": sorted({*d["tips"], *[k for k, v in used.items() if v[0] > 2]}), "rows": rows(srv, out), "get": {"now": g.now, "at": g.at, "want": g.wants()}, "free": free}


def do(srv, out, d: dict) -> None:
    what = d.get("do")
    if what == "uses":
        uses = [u for u in d.get("uses") or [] if u in USES]
        first = not state(out)["version"] and not early(out)
        keep(out, uses=uses, **({"less": [t for t, u in TABS.items() if uses and not u & set(uses)]} if first or d.get("tabs") else {}))
    elif what == "less":
        keep(out, less=[t for t in d.get("less") or [] if t in TABS])
    elif what == "bring":
        srv.getter.add([str(i) for i in d.get("ids") or []], str(d.get("mind") or ""))
    elif what == "stop":
        srv.getter.stop()
    elif what == "check":
        srv.study.start(check, out, srv.spirit, srv.post)
    elif what == "done":                        # the first steps are done, or what is new was read
        keep(out, set=state(out)["set"] or dt.date.today().isoformat(), version=__version__)
    elif what == "tour":
        keep(out, tour=dt.date.today().isoformat())
    elif what == "tip":
        k = str(d.get("tip"))[:30]
        keep(out, tips=sorted({*state(out)["tips"], k}))
    elif what == "no":                          # a part the reader does not want to be asked about after each update
        keep(out, no=sorted({*state(out)["no"], str(d.get("id"))[:20]}))
    elif what == "again":
        keep(out, tips=[], no=[])
    else:
        raise ValueError("The request could not be read.")


def news(out) -> list[dict]:
    """What Warqa says about it without being asked: only what stopped working."""
    r = []
    for k, (ok, say, _) in state(out)["tried"].items():
        if not ok and not k.startswith("mail-"):        # the mail speaks for itself
            r.append({"key": f"key-{k}", "kind": "mess", "icon": "key", "say": "A key stopped working." if k != "github" else "The key of GitHub stopped working.", "why": say or "Get a new one, it takes a minute.", "act": ["See what is ready", "ready"]})
    return r

