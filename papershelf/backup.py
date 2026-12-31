"""The whole library in another place: a folder that Google Drive or OneDrive carries away, a USB disk, a second drive.

Everything is cut into pieces. A piece has a name made from what is in it, so a piece that is already there is never sent again: the first copy is large, the next ones hold only what is new.
The pieces lie in packs, and each copy leaves a list that says which pieces make which file. So every list alone brings the whole library back, also on another computer.
Packs and lists are locked: ChaCha20 with a key that only the password of the reader opens (scrypt), and a seal on each part (HMAC-SHA256). Without the password nobody can read them.

The password is never written down. The key that it opens is kept on this computer by the locker, so that a copy can be made while nobody is there.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import lzma
import os
import re
import secrets
import shutil
import sqlite3
import struct
import tempfile
import threading
import time
from datetime import date, datetime
from pathlib import Path

import numpy as np

from . import locker, power, vault

NAME, STATE, SLOT = "Papershelf backup", "backup.json", "backup"
PIECE, LEAF, PACK = 1 << 20, 1 << 16, 8 << 20      # a file is cut at 1 MB; a database, where a small change stays small, at 64 KB
MARK = b"PSB1"
EVERY = (1, 2, 3, 7)
LOCK = threading.RLock()
PROGRAM = {"copies", "vendor", "fonts", "guide", "legal", "types", "incoming", "thumbs", "plugins.cache"}
NEVER = {"key.txt", "keys.json", STATE, "mark.txt", "incoming.json", "running.json", "crash.log", "crash-helper.log", "faults.jsonl"}      # what opens doors stays on this computer
PICTURES = re.compile(r"^papers/[^/]+/(?!cover\.webp).+\.(?:webp|png|jpe?g|pdf|gif)$|^papers/[^/]+/(?:pages|big)/")
DRAWN = re.compile(r"^papers/[^/]+/(?:pages|big)/|^logos/small/")      # pictures of pages and small ones: drawn again when they are looked at
SHUT = re.compile(r"\.(?:webp|png|jpe?g|pdf|zip|gif|docx|xlsx|pptx|mp4|mp3|mov|m4a|7z|rar|gz|xz|woff2?|npz)$", re.I)


# ---------- the lock ----------
def cipher(key: bytes, nonce: bytes, data: bytes, first=0) -> bytes:
    """ChaCha20 as in RFC 8439. The same again opens it. first: the number of the first block of 64 bytes."""
    n = (len(data) + 63) // 64
    if not n:
        return b""
    s = np.empty((16, n), np.uint32)
    for i, v in enumerate((*struct.unpack("<4I", b"expand 32-byte k"), *struct.unpack("<8I", key))):
        s[i] = v
    s[12] = np.arange(first, first + n, dtype=np.uint64).astype(np.uint32)
    for i, v in enumerate(struct.unpack("<3I", nonce)):
        s[13 + i] = v
    x, t = s.copy(), np.empty(n, np.uint32)

    def turn(a, b, c, d):
        for p, q, r, k in ((a, b, d, 16), (c, d, b, 12), (a, b, d, 8), (c, d, b, 7)):
            x[p] += x[q]
            np.bitwise_xor(x[r], x[p], out=x[r])
            np.right_shift(x[r], 32 - k, out=t)
            np.left_shift(x[r], k, out=x[r])
            np.bitwise_or(x[r], t, out=x[r])
    for _ in range(10):
        for w in ((0, 4, 8, 12), (1, 5, 9, 13), (2, 6, 10, 14), (3, 7, 11, 15), (0, 5, 10, 15), (1, 6, 11, 12), (2, 7, 8, 13), (3, 4, 9, 14)):
            turn(*w)
    x += s
    flow = x.T.astype("<u4").tobytes()[:len(data)]
    return (np.frombuffer(data, np.uint8) ^ np.frombuffer(flow, np.uint8)).tobytes()


class Keys:
    """Three keys made from one: to lock, to seal, and to name the pieces."""

    def __init__(self, root: bytes):
        self.root = root
        self.lock, self.seal, self.name = (hmac.new(root, w, hashlib.sha256).digest() for w in (b"lock", b"seal", b"name"))

    def id(self, raw: bytes) -> str:
        return hmac.new(self.name, raw, hashlib.sha256).hexdigest()[:32]

    def shut(self, data: bytes) -> bytes:
        nonce = secrets.token_bytes(12)
        c = cipher(self.lock, nonce, data)
        return nonce + hmac.new(self.seal, nonce + c, hashlib.sha256).digest() + c

    def open(self, data: bytes) -> bytes:
        nonce, tag, c = data[:12], data[12:44], data[44:]
        if len(data) < 44 or not hmac.compare_digest(tag, hmac.new(self.seal, nonce + c, hashlib.sha256).digest()):
            raise ValueError("A part of this backup is damaged.")
        return cipher(self.lock, nonce, c)


def _stretch(password: str, salt: bytes, n: int) -> bytes:
    return hashlib.scrypt(password.strip().encode("utf-8"), salt=salt, n=n, r=8, p=1, maxmem=256 << 20, dklen=32)


# ---------- the place where it lies ----------
def _put(f: Path, data: bytes) -> None:
    """All of it, or nothing."""
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f".{f.name}.part")
    try:
        with open(tmp, "wb") as h:
            h.write(data)
            h.flush()
            os.fsync(h.fileno())
        for n in range(20):
            try:
                return os.replace(tmp, f)
            except PermissionError:                 # the program that carries it away holds it for a moment
                if n == 19:
                    raise
                time.sleep(.3)
    finally:
        tmp.unlink(missing_ok=True)


def root_of(place) -> Path:
    p = Path(place)
    return p if p.name == NAME or (p / "lock.json").is_file() else p / NAME


def begin(place, password: str, keys: Keys | None = None) -> Keys:
    """The lock of a new backup, or the key of the one that lies there."""
    r = root_of(place)
    f = r / "lock.json"
    if f.is_file():
        return unlock(place, password)
    if len(password.strip()) < 8:
        raise ValueError("Choose a password with at least 8 characters.")
    keys, salt = keys or Keys(secrets.token_bytes(32)), secrets.token_bytes(16)
    cover = Keys(_stretch(password, salt, 1 << 15))
    _put(r / "Read me.txt", README.encode("utf-8"))
    _put(f, json.dumps({"v": 1, "salt": salt.hex(), "n": 1 << 15, "key": cover.shut(keys.root).hex()}).encode())
    return keys


def unlock(place, password: str, text="") -> Keys:
    """text: the lock as it was kept on this computer, when the place itself cannot be asked."""
    f = root_of(place) / "lock.json"
    try:
        d = json.loads(text or f.read_text(encoding="utf-8"))
        salt, n, key = bytes.fromhex(d["salt"]), int(d["n"]), bytes.fromhex(d["key"])
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError("No backup of Papershelf was found in this folder.") from None
    if d.get("v") != 1 or not 1 << 14 <= n <= 1 << 20:
        raise ValueError("This backup was made by a newer Papershelf. Update this one first.")
    try:
        return Keys(Keys(_stretch(password, salt, n)).open(key))
    except ValueError:
        raise ValueError("This is not the password of this backup.") from None


README = """This folder is a backup of Papershelf. Please do not change anything in it.

It is locked with your password. Without the password nobody can open it, and nobody can recover it for you.

To bring everything back, on this computer or on a new one:
1. Install Papershelf and open it.
2. Go to "Safety and updates", then "Bring a library back".
3. Choose this folder, and write your password.

Ce dossier est une sauvegarde de Papershelf. Pour tout retrouver : installez Papershelf, ouvrez "Securite et mises a jour", choisissez ce dossier et tapez votre mot de passe.
"""


class Store:
    """The packs of one place. Which pieces they hold is remembered here, so that nothing has to be fetched back only to look."""

    def __init__(self, out, place, keys: Keys):
        self.root, self.keys = root_of(place), keys
        self.memo = Path(out) / "backups" / (hashlib.sha256(str(self.root).encode()).hexdigest()[:12] + ".json")
        self.packs = vault.shaped(self._read(), packs=dict).get("packs", {})
        have = {p.name for p in (self.root / "packs").glob("*.pack")} if (self.root / "packs").is_dir() else set()
        self.packs = {k: v for k, v in self.packs.items() if k in have}
        for k in sorted(have - set(self.packs)):        # made on another computer, or the memory here is gone
            try:
                self.packs[k] = self.head(k)
            except (OSError, ValueError):
                continue
        self.where = {i: (k, at, n, how) for k, l in self.packs.items() for i, at, n, how in l}
        self.new, self.size, self.wrote = [], 0, 0
        self.last = (None, b"")

    def _read(self):
        try:
            return json.loads(self.memo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def remember(self):
        self.memo.parent.mkdir(exist_ok=True)
        _put(self.memo, json.dumps({"place": str(self.root), "packs": self.packs}, separators=(",", ":")).encode())

    def head(self, k: str) -> list:
        with open(self.root / "packs" / k, "rb") as f:
            if f.read(4) != MARK:
                raise ValueError("A part of this backup is damaged.")
            n = struct.unpack("<I", f.read(4))[0]
            if n > 64 << 20:
                raise ValueError("A part of this backup is damaged.")
            return json.loads(self.keys.open(f.read(n)))

    def add(self, raw: bytes, packed=True) -> str:
        i = self.keys.id(raw)
        if i in self.where:
            return i
        how, data = 0, raw
        if packed and len(raw) > 60:
            x = lzma.compress(raw, format=lzma.FORMAT_RAW, filters=FILTER)
            if len(x) < .97 * len(raw):
                how, data = 1, x
        self.new.append((i, data, how))
        self.where[i] = ("", 0, len(data), how)
        self.size += len(data)
        if self.size >= PACK:
            self.flush()
        return i

    def flush(self) -> None:
        if not self.new:
            return
        head, at = [], 0
        for i, data, how in self.new:
            head.append([i, at, len(data), how])
            at += len(data)
        k = secrets.token_hex(10) + ".pack"
        nonce, h = secrets.token_bytes(12), self.keys.shut(json.dumps(head, separators=(",", ":")).encode())
        body = cipher(self.keys.lock, nonce, b"".join(d for _, d, _ in self.new))
        blob = MARK + struct.pack("<I", len(h)) + h + nonce + body
        _put(self.root / "packs" / k, blob)
        if (self.root / "packs" / k).stat().st_size != len(blob):
            raise OSError("A pack was not written whole.")
        self.wrote += len(blob)
        self.packs[k] = head
        for i, at, n, how in head:
            self.where[i] = (k, at, n, how)
        self.new, self.size = [], 0

    def get(self, i: str) -> bytes:
        k, at, n, how = self.where.get(i) or ("", 0, 0, 0)
        if not k:
            raise ValueError("A piece of this backup is missing. Wait until your Drive has fetched everything, then try again.")
        if self.last[0] != k:
            b = (self.root / "packs" / k).read_bytes()
            z = 8 + struct.unpack("<I", b[4:8])[0]
            self.last = (k, cipher(self.keys.lock, b[z:z + 12], b[z + 12:]))
        data = self.last[1][at:at + n]
        try:
            raw = lzma.decompress(data, format=lzma.FORMAT_RAW, filters=FILTER) if how else data
        except lzma.LZMAError:
            raw = b""
        if self.keys.id(raw) != i:
            raise ValueError("A part of this backup is damaged.")
        return raw

    # ---------- the lists ----------
    def lists(self) -> list[dict]:
        """The newest first."""
        got = []
        for f in (self.root / "lists").glob("*.list") if (self.root / "lists").is_dir() else ():
            if m := re.fullmatch(r"(\d{4}-\d\d-\d\d) (\d\d)\.(\d\d)\.(\d\d) ([\w-]{1,40})\.list", f.name):
                got.append({"name": f.name, "at": int(datetime.fromisoformat(f"{m[1]}T{m[2]}:{m[3]}:{m[4]}").timestamp()), "from": m[5]})
        return sorted(got, key=lambda r: r["name"], reverse=True)

    def list(self, name: str) -> dict:
        if name not in {r["name"] for r in self.lists()}:
            raise ValueError("This copy was not found.")
        return json.loads(lzma.decompress(self.keys.open((self.root / "lists" / name).read_bytes())))

    def thin(self) -> int:
        """Every copy of the last ten days, one a week for two months, one a month after that. Then the packs that no list needs, or hardly any."""
        seen, keep, today = set(), [], date.today()
        for r in self.lists():
            day = date.fromisoformat(r["name"][:10])
            old = (today - day).days
            slot = f"d{day}" if old < 10 else f"w{day.isocalendar()[:2]}" if old < 62 else f"m{day:%Y-%m}"
            if (r["from"], slot) in seen and keep:
                (self.root / "lists" / r["name"]).unlink(missing_ok=True)
            else:
                seen.add((r["from"], slot))
                keep.append(r["name"])
        need, n = {i for k in keep for f in self.list(k)["files"] for i in f[3]}, 0
        for k, l in list(self.packs.items()):
            f = self.root / "packs" / k
            live = [x for x in l if x[0] in need]
            if len(live) == len(l) or time.time() - f.stat().st_mtime < 3 * 86400:      # a new one may belong to a list that is still on its way from another computer
                continue
            if sum(x[2] for x in live) > .4 * sum(x[2] for x in l):
                continue
            back = [(x[0], self.get(x[0]), x[3]) for x in live]
            for i, _, _ in back:
                self.where.pop(i)
            for i, raw, how in back:
                self.add(raw, bool(how))
            self.flush()
            self.packs.pop(k)
            f.unlink(missing_ok=True)
            n += 1
        return n


FILTER = [{"id": lzma.FILTER_LZMA2, "preset": 4}]


# ---------- what belongs to it ----------
def state(out) -> dict:
    d = vault.shaped(vault.load(Path(out) / STATE, {}), places=list)
    return {"on": bool(d.get("on")), "every": d.get("every") if d.get("every") in EVERY else 2, "size": d.get("size") if d.get("size") in ("small", "whole", "all") else "whole",
            "lock": d.get("lock") if isinstance(d.get("lock"), str) else "", "places": [p for p in d.get("places") or [] if isinstance(p, dict) and p.get("path")][:4]}


def _keep(out, d: dict) -> None:
    vault.save(Path(out) / STATE, d)


def sort_of(rel: str) -> str:
    """'' for the program and what is made again, 'small' for the knowledge, 'whole' for figures and readable copies."""
    top = rel.split("/")[0]
    if top in PROGRAM or top == "backups" or rel in NEVER or rel.endswith((".last", ".tmp", ".part", "-wal", "-shm", "-journal")) or rel.startswith("papershelf.log"):
        return ""
    if "/" not in rel and rel.rsplit(".", 1)[-1] in ("js", "css", "html", "ico", "png", "webmanifest"):
        return ""
    if DRAWN.search(rel):
        return ""
    return "whole" if PICTURES.search(rel) else "small"


def files(out, size="whole"):
    """(name in the backup, path on the disk) of all that belongs to it."""
    from . import business
    out = Path(out)
    shop = business.state(out)["backup"]         # clients leave this computer only when the reader said so
    for d, dirs, names in os.walk(out):
        rel = Path(d).relative_to(out).as_posix()
        dirs[:] = sorted(x for x in dirs if not (rel == "." and (x in PROGRAM or x == "backups")) and not x.startswith("."))
        for n in sorted(names):
            r = n if rel == "." else f"{rel}/{n}"
            if r.startswith("business.") and not shop:
                continue
            s = sort_of(r)
            if s == "small" or s and size != "small":
                yield "library/" + r, Path(d) / n
    if size == "all":
        yield from originals(out)


def originals(out):
    """The reader's own files, as the library knows them."""
    from .library import origin
    d = origin(out)
    if not d.get("folder"):
        return
    top = Path(d["folder"])
    for rel in _known(out):
        p = Path(rel) if Path(rel).is_absolute() else top / rel
        if p.is_file():
            yield "files/" + (re.sub(r"[:\\/]+", "/", str(p)).lstrip("/") if Path(rel).is_absolute() else rel.replace("\\", "/")), p


def _known(out) -> list[str]:
    from .library import opened
    try:
        with opened(Path(out)) as db:
            return sorted(db.files())
    except (OSError, sqlite3.Error):
        return []


def measure(out) -> dict:
    """What each choice would hold, in bytes, before it is packed."""
    got = {"small": 0, "whole": 0, "all": 0}
    for r, p in files(out, "all"):
        try:
            n = p.stat().st_size
        except OSError:
            continue
        s = "all" if r.startswith("files/") else sort_of(r[8:])
        n = int(n * (.3 if s == "small" and p.suffix in (".json", ".db", ".txt", ".js", ".jsonl", ".log") else 1))
        got["all"] += n
        got["whole"] += n if s != "all" else 0
        got["small"] += n if s == "small" else 0
    return got


def places() -> list[dict]:
    """Folders on this computer that somebody carries to the internet, and disks that can be taken away."""
    got, home = [], Path.home()

    def add(kind, p):
        try:
            if Path(p).is_dir() and str(p) not in {x["path"] for x in got}:
                got.append({"kind": kind, "path": str(p)})
        except OSError:
            pass
    drives = [Path(f"{c}:\\") for c in "DEFGHIJKLMNOPQRSTUVWXYZ"] if os.name == "nt" else [Path("/Volumes/GoogleDrive"), *Path("/media").glob("*/*")]
    for d in drives:
        try:
            if not d.is_dir():
                continue
            mine = next((d / n for n in ("My Drive", "Mon Drive", "Mon disque", "Mi unidad", "Meine Ablage", "ملفاتي") if (d / n).is_dir()), None)
        except OSError:
            continue
        if mine:
            add("drive", mine)
            if who := _who(d):
                got[-1]["who"] = who
    for n in ("Google Drive", "GoogleDrive", "My Drive", "Mon Drive"):
        add("drive", home / n)
        add("drive", home / n / "My Drive")
        add("drive", home / n / "Mon Drive")
    for k in ("OneDriveConsumer", "OneDrive", "OneDriveCommercial"):
        if v := os.environ.get(k):
            add("work" if k == "OneDriveCommercial" or " - " in Path(v).name else "onedrive", v)
    add("dropbox", home / "Dropbox")
    if os.name == "nt":
        import ctypes
        for d in drives:
            if d.is_dir() and not any(x["path"].startswith(str(d)) for x in got):
                add("usb" if ctypes.windll.kernel32.GetDriveTypeW(str(d)) == 2 else "disk", d)
    return got


def _who(drive) -> str:
    """The account that Google Drive writes on its disk, when several are signed in."""
    if os.name != "nt":
        return ""
    import ctypes
    b = ctypes.create_unicode_buffer(261)
    try:
        ok = ctypes.windll.kernel32.GetVolumeInformationW(str(drive), b, 261, None, None, None, None, 0)
    except OSError:
        return ""
    m = re.search(r"[\w.+-]+@[\w.-]+", b.value) if ok else None
    return m[0].rstrip(".") if m else ""


# ---------- is it still the same place? ----------
def _mark(lock: str) -> str:
    return hashlib.sha256(lock.encode()).hexdigest()[:20]


def _lock(place) -> str:
    try:
        return (root_of(place) / "lock.json").read_text(encoding="utf-8")
    except (OSError, ValueError):
        return ""


def _opens(place, keys: Keys) -> bool:
    """Is what lies there locked with our key? An empty one can be anybody's."""
    for f in sorted((root_of(place) / "lists").glob("*.list"), reverse=True)[:1]:
        try:
            keys.open(f.read_bytes())
            return True
        except (OSError, ValueError):
            pass
    return False


def look_at(p: dict, keys: Keys | None) -> str:
    """here: our backup is there. away: the folder cannot be reached, the program of the Drive is not open or the disk is out. gone: the folder is there without our backup: another account, or it was moved or deleted. other: a backup with another key lies there."""
    t = _lock(p["path"])
    if t:
        if p.get("mark") == _mark(t):
            return "here"
        if keys and _opens(p["path"], keys):       # from before the mark was kept
            p["mark"] = _mark(t)
            return "here"
        return "here" if not p.get("mark") and not keys else "other"
    try:
        return "gone" if Path(p["path"]).is_dir() else "away"
    except OSError:
        return "away"


_FOUND: dict = {}


def _keys(out) -> Keys | None:
    k = locker.get(out, SLOT)
    return Keys(bytes.fromhex(k)) if k else None


def checked(out, d: dict) -> dict:
    """Every place with how it is now. A Drive that got another letter, or a disk that was put in elsewhere, is found again by its lock."""
    keys, before = _keys(out), json.dumps(d, sort_keys=True)
    for p in d["places"]:
        now = look_at(p, keys)
        if now == "here" and not d["lock"]:
            d["lock"] = _lock(p["path"])
        if now in ("away", "gone") and p.get("mark"):
            at, found = _FOUND.get("places", (0, []))
            if time.time() - at > 60:
                found = places()
                _FOUND["places"] = (time.time(), found)
            new = next((f for f in found if f["path"] not in {q["path"] for q in d["places"]} and (t := _lock(f["path"])) and _mark(t) == p["mark"]), None)
            if new:
                p.update(path=new["path"], kind=new["kind"])
                now = "here"
        p["now"] = now
    if json.dumps({**d, "places": [{k: v for k, v in p.items() if k != "now"} for p in d["places"]]}, sort_keys=True) != before:
        with LOCK:
            kept = state(out)
            if [p["path"] for p in kept["places"]] == [p["path"] for p in json.loads(before)["places"]]:      # nobody changed it meanwhile
                _keep(out, {**kept, "lock": d["lock"], "places": [{k: v for k, v in p.items() if k != "now"} for p in d["places"]]})
    return d


def news(out) -> list[dict]:
    """What Warqa has to say about it: a backup that is no longer where it was, or that nobody could make for days."""
    d = state(out)
    if not d["on"] or not d["places"]:
        return []
    d, rows, late = checked(out, d), [], []
    for p in d["places"]:
        days = int((time.time() - p["at"]) // 86400) if p.get("at") else 0
        if p["now"] in ("gone", "other"):
            rows.append({"key": f"backup-{p['now']}-{p.get('mark', '')[:8]}", "kind": "due", "icon": "shield", "say": "Your backup is not in this folder any more.", "why": "Another account may be signed in there, or the folder was moved. I wait for you before I send anything.", "act": ["Look at it", "care"]})
        elif p["now"] == "away" and p.get("at") and days >= d["every"] + 3:
            late.append(days)
    if late and not any(p["now"] == "here" for p in d["places"]):
        rows.append({"key": f"backup-late-{date.today().isoformat()[:7]}-{min(late) // 7}", "kind": "due", "icon": "shield", "say": f"There was no backup for {min(late)} days.", "why": "The folder of the backup cannot be reached. Is Google Drive open, or the disk plugged in?", "act": ["Look at it", "care"]})
    return rows


# ---------- making a copy ----------
def _steady(p: Path, tmp: Path) -> Path:
    """A database is copied by its own means, so that it is whole even while somebody writes in it."""
    t = tmp / (hashlib.sha1(str(p).encode()).hexdigest() + ".db")
    a = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=20)
    b = sqlite3.connect(t)
    try:
        a.backup(b, pages=2000, sleep=.002)
    finally:
        a.close()
        b.close()
    return t


def _device() -> str:
    import platform
    return re.sub(r"[^\w-]+", "-", platform.node() or "computer").strip("-")[:30] or "computer"


def run(out, place, keys: Keys, size="whole", step=lambda *a: None, stop=lambda: False) -> dict:
    """One copy. Files that did not change since the last one are not even opened."""
    out, r = Path(out), root_of(place)
    if not (r / "lock.json").is_file():
        raise ValueError("The folder of the backup cannot be reached now.")
    with LOCK:
        s = Store(out, place, keys)
        past = next((x["name"] for x in s.lists() if x["from"] == _device()), None)
        try:
            old = {f[0]: f for f in s.list(past)["files"]} if past else {}
        except (ValueError, OSError, lzma.LZMAError):
            old = {}
        todo, rows, fresh, bad = list(files(out, size)), [], 0, 0
        with tempfile.TemporaryDirectory(prefix="papershelf-backup-") as tmp:
            for n, (rel, p) in enumerate(todo, 1):
                if stop():
                    raise InterruptedError
                step(n, len(todo))
                try:
                    st = p.stat()
                    f = old.get(rel)
                    if f and f[1] == st.st_size and f[2] == st.st_mtime_ns and all(i in s.where for i in f[3]):
                        rows.append(f)
                        continue
                    base = p.suffix == ".db"
                    q, cut, ids = _steady(p, Path(tmp)) if base else p, LEAF if base else PIECE, []
                    with open(q, "rb") as h:
                        while b := h.read(cut):
                            ids.append(s.add(b, not SHUT.search(rel)))
                    rows.append([rel, st.st_size, st.st_mtime_ns, ids])
                    fresh += 1
                except (OSError, sqlite3.Error):        # in use, or taken away meanwhile: what the last copy knew stays
                    bad += 1
                    if old.get(rel) and all(i in s.where for i in old[rel][3]):
                        rows.append(old[rel])
                if n % 40 == 0:
                    time.sleep(.01)                     # the reader comes first
        s.flush()
        from . import __version__
        from .library import origin
        src = origin(out)
        about = {"v": 1, "app": __version__, "at": int(time.time()), "size": size, "name": src.get("settings", {}).get("name") or Path(src.get("folder") or "library").name, "folder": src.get("folder") or "", "files": rows}
        name = f"{datetime.now():%Y-%m-%d %H.%M.%S} {_device()}.list"
        if fresh or not past or len(rows) != len(old):
            blob = keys.shut(lzma.compress(json.dumps(about, ensure_ascii=False, separators=(",", ":")).encode("utf-8")))
            _put(r / "lists" / name, blob)
            s.wrote += len(blob)
        s.thin()
        s.remember()
        return {"at": int(time.time()), "new": s.wrote, "files": len(rows), "changed": fresh, "bad": bad, "all": sum(f.stat().st_size for f in r.rglob("*") if f.is_file())}


# ---------- bringing it back ----------
def _ours(d: dict) -> dict:
    """A copy of any earlier Papershelf is brought back: the library in it is updated like one that lay here. One of a later Papershelf may hold what this one does not know."""
    from . import __version__
    n = lambda v: [int(x) for x in re.findall(r"\d+", str(v))[:3]]
    if d.get("v") != 1 or n(d.get("app"))[:2] > n(__version__)[:2]:
        raise ValueError(f"This backup was made by Papershelf {d.get('app') or '?'}, and this is {__version__}. Update this one first, then bring it back.")
    return d


def look(place, password: str, out=None) -> list[dict]:
    """The copies that lie there, with what they hold."""
    keys = unlock(place, password)
    with tempfile.TemporaryDirectory() as t:
        s = Store(out or t, place, keys)
        got = []
        for r in s.lists()[:12]:
            try:
                d = s.list(r["name"])
            except (ValueError, OSError, lzma.LZMAError):
                continue
            got.append({**r, "library": d["name"], "app": d["app"], "n": len(d["files"]), "bytes": sum(f[1] for f in d["files"]), "originals": sum(f[0].startswith("files/") for f in d["files"])})
    if not got:
        raise ValueError("No finished copy lies there yet. Wait until your Drive has fetched everything, then try again.")
    return got


def _documents() -> Path:
    from .disk import personal
    p = personal()
    return Path(p[0]) if p else Path.home()


def _safe(top: Path, rel: str) -> Path:
    p = (top / rel).resolve()
    if not p.is_relative_to(top.resolve()) or re.search(r"(?:^|/)\.\.(?:/|$)|^[/\\]|:", rel):
        raise ValueError("A part of this backup is damaged.")
    return p


def fetch(out, place, password: str, name="", folder=None, step=lambda *a: None) -> dict:
    """Everything of one copy, first beside the library. It takes its place when Papershelf starts again, so nothing here is lost when something goes wrong."""
    out, keys = Path(out), unlock(place, password)
    with tempfile.TemporaryDirectory() as t:
        s = Store(t, place, keys)
        name = name or next((r["name"] for r in s.lists()), "")
        d = _ours(s.list(name))
        new = out / "incoming"
        shutil.rmtree(new, ignore_errors=True)
        mine = [f for f in d["files"] if f[0].startswith("library/")]
        own = [f for f in d["files"] if f[0].startswith("files/")]
        folder = Path(folder) if folder else _documents() / (re.sub(r'[<>:"/\\|?*]+', " ", d["name"]).strip() or "Papershelf files")
        need = sum(f[1] for f in d["files"])
        if shutil.disk_usage(out).free < 1.1 * need + 200_000_000:
            raise ValueError("There is not enough room on this disk.")
        order = sorted([*mine, *own], key=lambda f: [s.where.get(i, ("",))[0] for i in f[3][:1]])      # pack after pack, so that each is read once
        kept = 0
        for n, (rel, size, at, ids) in enumerate(order, 1):
            step(n, len(order))
            p = _safe(new, rel[8:]) if rel.startswith("library/") else _safe(folder, rel[6:])
            if rel.startswith("files/") and p.exists():      # what is there already belongs to the reader
                kept += 1
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "wb") as h:
                for i in ids:
                    h.write(s.get(i))
            os.utime(p, ns=(at, at))
        src = vault.load(new / "source.json", {})
        if own or not Path(src.get("folder") or "/none").is_dir():
            if own:
                src["folder"] = str(folder)
                src["files"] = {k: v for k, v in (src.get("files") or {}).items()}
                (new / "source.json").write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")
        (out / "incoming.json").write_text(json.dumps({"name": name, "at": int(time.time()), "n": len(mine)}), encoding="utf-8")
        return {"files": len(mine), "originals": len(own) - kept, "folder": str(folder) if own else "", "library": d["name"]}


def land(out) -> bool:
    """At the start, before anything is opened: what was brought back takes its place, and what was here goes to copies/before."""
    out = Path(out)
    f, new = out / "incoming.json", out / "incoming"
    if not f.is_file() or not new.is_dir():
        return False
    try:
        n = json.loads(f.read_text(encoding="utf-8"))["n"]
    except (OSError, ValueError, KeyError):
        n = -1
    if sum(1 for p in new.rglob("*") if p.is_file()) != n:
        shutil.rmtree(new, ignore_errors=True)
        f.unlink(missing_ok=True)
        vault.say(out, "The library that you wanted to bring back was not whole, so nothing was changed. Try it again.")
        return False
    old = out / "copies" / f"before {datetime.now():%Y-%m-%d %H.%M.%S}"
    old.mkdir(parents=True)
    for p in list(out.iterdir()):
        if p.name in ("incoming", "incoming.json", "copies", "key.txt", "keys.json", "backup.json", "backups") or not (p.is_dir() and p.name not in PROGRAM or p.is_file() and sort_of(p.name)):
            continue
        shutil.move(str(p), str(old / p.name))
    for p in list(new.iterdir()):
        t = out / p.name
        if t.is_dir():
            shutil.copytree(p, t, dirs_exist_ok=True)
        else:
            shutil.move(str(p), str(t))
    shutil.rmtree(new, ignore_errors=True)
    f.unlink(missing_ok=True)
    vault.say(out, "Your library was brought back. What was here before lies in copies.")
    return True


# ---------- by itself ----------
class Keeper:
    """Makes a copy every few days, when the folder can be reached and the computer has time."""

    def __init__(self, out, work, busy=lambda: False):
        self.out, self.work, self.busy, self.end = Path(out), work, busy, threading.Event()
        self.sizes, self.one = None, threading.Lock()

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        power.humble_thread()
        wait = 240
        while not self.end.wait(wait):
            wait = 1800
            try:
                if self.due() and not self.busy() and not self.work.state.get("busy") and not power.must_wait(0, True):
                    self.work.start(self.all)
            except (OSError, ValueError) as e:
                print("The backup was not made:", e, flush=True)

    def due(self) -> bool:
        d = state(self.out)
        if not d["on"] or not any(time.time() - (p.get("at") or 0) > d["every"] * 86400 - 3600 for p in d["places"]):
            return False
        return any(time.time() - (p.get("at") or 0) > d["every"] * 86400 - 3600 and p["now"] == "here" for p in checked(self.out, d)["places"])

    def all(self, step) -> str:
        return copy_all(self.out, step, self.end.is_set, only_due=True)

    def size(self) -> dict:
        """What each choice would hold. Every file of the library is looked at for it, so it is asked for on its own and kept for ten minutes."""
        with self.one:
            if not self.sizes or time.time() - self.sizes[0] > 600:
                self.sizes = (time.time(), measure(self.out))
            return self.sizes[1]

    def about(self) -> dict:
        d = checked(self.out, state(self.out))
        d.pop("lock")
        for p in d["places"]:
            p["here"] = p["now"] == "here"
        return {**d, "found": places(), "sizes": self.sizes and self.sizes[1], "next": max(0, min((int(p.get("at") or 0) + d["every"] * 86400 for p in d["places"]), default=0))}


def copy_all(out, step=lambda *a: None, stop=lambda: False, only_due=False) -> str:
    d, said, told, good = checked(out, state(out)), [], 0, 0
    key = locker.get(out, SLOT)
    STOP.clear()
    halt = lambda: STOP.is_set() or stop()
    if not key:
        raise ValueError("The key of the backup is not on this computer. Write your password again.")
    for p in d["places"]:
        if only_due and time.time() - (p.get("at") or 0) < d["every"] * 86400 - 3600:
            continue
        if p["now"] != "here":                  # nothing goes to a folder that is not the one that was chosen
            said.append(WHY[p["now"]])
            continue
        try:
            if not p.get("at"):
                _room(out, p["path"], d["size"])
            r = run(out, p["path"], Keys(bytes.fromhex(key)), d["size"], lambda a, b: step(a, b, "backup"), halt)
        except InterruptedError:
            if STOP.is_set():
                raise ValueError("The backup was stopped. What was sent already is used the next time.") from None
            break
        except ValueError as e:
            p["why"] = str(e)
            said.append(p["why"])
            continue
        except OSError as e:
            p["why"] = "There is no more room there." if getattr(e, "errno", 0) == 28 else "The folder of the backup could not be written."
            said.append(p["why"])
            continue
        p.update(at=r["at"], new=r["new"], all=r["all"], files=r["files"], bad=r["bad"], why="")
        told += r["new"]
        good += 1
    with LOCK:
        now = state(out)
        by = {p["path"]: p for p in d["places"]}
        now["places"] = [{**p, **{k: v for k, v in by.get(p["path"], {}).items() if k not in ("path", "kind", "now")}} for p in now["places"]]
        for p in [p for p in now["places"] if p.get("instead") and p.get("at") and not p.get("why")]:      # the new place holds everything: the old one is not needed any more
            old = p.pop("instead")
            now["places"] = [q for q in now["places"] if q["path"] != old]
        _keep(out, now)
    if said and not good:
        raise ValueError(said[0])
    return f"The backup is made. {_size(told)} were new."


WHY = {"away": "The folder of the backup cannot be reached now. Is Google Drive open, or the disk plugged in?", "gone": "Your backup is not in this folder any more. Another account may be signed in there, or the folder was moved.", "other": "Another backup lies there, with another key. Choose another folder."}
STOP = threading.Event()


def _room(out, place, size: str) -> None:
    """The first copy is the large one: better said before than after an hour."""
    need = measure(out)[size]
    try:
        free = shutil.disk_usage(place).free
    except OSError:
        return
    if 0 < free < 1.03 * need:
        raise ValueError(f"There is not enough room there: {_size(need)} are needed and {_size(free)} are free.")


def _size(n: int) -> str:
    return f"{max(1, round(n / 1e3))} KB" if n < 1e6 else f"{n / 1e6:.1f} MB"


def do(out, b: dict, work) -> dict | None:
    """What the reader decides."""
    what = b.get("do")
    with LOCK:
        d = state(out)
        if what == "begin":
            path, word = str(b.get("path") or "").strip(), str(b.get("password") or "")
            if not path or not Path(path).is_dir():
                raise ValueError("This folder was not found.")
            if Path(path).resolve().is_relative_to(Path(out).resolve()):
                raise ValueError("Choose a folder outside of the library.")
            have = locker.get(out, SLOT)
            keys = Keys(bytes.fromhex(have)) if have and d["places"] else None
            d = checked(out, d)
            if keys and not (root_of(path) / "lock.json").is_file():      # a second place opens with the same password
                if d["lock"]:
                    unlock("", word, d["lock"])
                elif at := next((p["path"] for p in d["places"] if p["now"] == "here"), ""):
                    unlock(at, word)
            got = begin(path, word, keys)
            if keys and got.root != keys.root:
                raise ValueError("A backup with another key lies there. Choose another folder.")
            locker.put(out, SLOT, got.root.hex())
            t, old = _lock(path), str(b.get("instead") or "")
            old = old if old != path and any(p["path"] == old for p in d["places"]) else ""
            d["lock"] = d["lock"] or t
            d["places"] = [{k: v for k, v in p.items() if k != "now"} for p in d["places"] if p["path"] != path] + [{"path": path, "kind": str(b.get("kind") or "disk")[:12], "at": 0, "mark": _mark(t), **({"instead": old} if old else {})}]
            d.update(on=True, size=b.get("size") if b.get("size") in ("small", "whole", "all") else d["size"], every=b.get("every") if b.get("every") in EVERY else d["every"])
            _keep(out, d)
        elif what == "set":
            d.update({k: b[k] for k, ok in (("on", (True, False)), ("every", EVERY), ("size", ("small", "whole", "all"))) if k in b and b[k] in ok})
            _keep(out, d)
        elif what == "leave":                       # the copies there stay; only no new ones are made
            d["places"] = [p for p in d["places"] if p["path"] != b.get("path")]
            for p in d["places"]:
                if p.get("instead") == b.get("path"):
                    p.pop("instead")
            d["on"] = d["on"] and bool(d["places"])
            if not d["places"]:                     # the next one may have another password
                d["lock"] = ""
            _keep(out, d)
        elif what == "renew":                       # the folder is there and our backup is not: a whole new one, with the same password
            p = next((p for p in d["places"] if p["path"] == b.get("path")), None)
            if not p or look_at(p, _keys(out)) != "gone":
                raise ValueError("Load the page again: this place has changed.")
            if not d["lock"] or not _keys(out):
                raise ValueError("The key of the backup is not on this computer. Write your password again.")
            r = root_of(p["path"])
            _put(r / "Read me.txt", README.encode("utf-8"))
            _put(r / "lock.json", d["lock"].encode("utf-8"))
            p.update(at=0, mark=_mark(d["lock"]), why="", new=0, all=0)
            _keep(out, d)
            work.start(lambda step: copy_all(out, step))
        elif what == "stop":
            STOP.set()
        elif what == "now":
            work.start(lambda step: copy_all(out, step))
        elif what == "look":
            return {"rows": look(str(b.get("path") or ""), str(b.get("password") or ""))}
        elif what == "back":
            path, word, name, folder = (str(b.get(k) or "") for k in ("path", "password", "name", "folder"))
            unlock(path, word)
            work.start(lambda step: json.dumps(fetch(out, path, word, name, folder or None, lambda a, c: step(a, c, "back")), ensure_ascii=False))
        else:
            raise ValueError("The request could not be read.")
    return None


def again(port: int, out, quit) -> None:
    """Papershelf closes and is started again by a small helper that waits for it."""
    import subprocess
    import sys

    from .desk import command
    say = "import socket,subprocess,sys,time\nfor _ in range(240):\n    s=socket.socket(); s.settimeout(1); busy=s.connect_ex(('127.0.0.1',int(sys.argv[1])))==0; s.close()\n    if not busy: break\n    time.sleep(.5)\ntime.sleep(1.5)\nsubprocess.Popen(sys.argv[2:],creationflags=0x08000000 if sys.platform=='win32' else 0,close_fds=True)"
    go = [*command(), "-o", str(out), "--port", str(port), "--hidden"]
    flags = {"creationflags": 0x08000000 | 0x00000200} if os.name == "nt" else {"start_new_session": True}
    subprocess.Popen([command()[0] if os.name == "nt" else sys.executable, "-I", "-c", say, str(port), *go], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **flags)
    threading.Timer(.6, quit).start()
