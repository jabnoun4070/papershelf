"""The mail of the reader, read from one or several accounts and kept on this computer.

Only reading: a mailbox is opened with EXAMINE, and a message is fetched with PEEK. So nothing is marked as read, moved, answered or deleted over there, whatever happens here. Pictures from the internet are never loaded.

Each account has its own key (an "app password"), kept by locker.py. When a key is refused, the account waits for a new one instead of knocking again and again.
"""
from __future__ import annotations

import base64
import binascii
import datetime as dt
import email.header
import email.utils
import imaplib
import json
import quopri
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
from contextlib import contextmanager
from pathlib import Path

from . import locker, net, sorter, vault

imaplib._MAXLINE = max(imaplib._MAXLINE, 20_000_000)       # a long list of messages comes as one line
LOCK = threading.RLock()
HOSTS = {"gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com", "yahoo.com": "imap.mail.yahoo.com", "yahoo.fr": "imap.mail.yahoo.com", "ymail.com": "imap.mail.yahoo.com", "icloud.com": "imap.mail.me.com", "me.com": "imap.mail.me.com", "mac.com": "imap.mail.me.com",
         "laposte.net": "imap.laposte.net", "free.fr": "imap.free.fr", "orange.fr": "imap.orange.fr", "gmx.com": "imap.gmx.com", "gmx.fr": "imap.gmx.com", "gmx.de": "imap.gmx.net", "aol.com": "imap.aol.com"}
CLOSED = {"outlook.com", "outlook.fr", "hotmail.com", "hotmail.fr", "live.com", "live.fr", "msn.com"}        # these only accept a sign-in through a page of Microsoft
KEYS = {"imap.gmail.com": "https://myaccount.google.com/apppasswords", "imap.mail.yahoo.com": "https://login.yahoo.com/account/security", "imap.mail.me.com": "https://account.apple.com/account/manage", "imap.aol.com": "https://login.aol.com/account/security"}
FIRST = {"every": 10, "days": 90, "tell": "big", "quiet": [21, 8], "take": True, "most": 15, "work": []}
HEAD = "DATE FROM TO CC SUBJECT MESSAGE-ID IN-REPLY-TO REFERENCES REPLY-TO LIST-ID LIST-UNSUBSCRIBE PRECEDENCE AUTHENTICATION-RESULTS"
SCHEMA = """
CREATE TABLE IF NOT EXISTS msg(id INTEGER PRIMARY KEY, acc TEXT, box TEXT, uid INTEGER, mid TEXT, thr TEXT, ref TEXT, at INTEGER, name TEXT, addr TEXT, too TEXT, subj TEXT, text TEXT, links TEXT, head TEXT, kind TEXT, big INTEGER, why TEXT, seen INTEGER, read INTEGER DEFAULT 0, mine INTEGER, away INTEGER DEFAULT 0, UNIQUE(acc, box, uid));
CREATE INDEX IF NOT EXISTS msg_at ON msg(mine, away, at); CREATE INDEX IF NOT EXISTS msg_addr ON msg(addr); CREATE INDEX IF NOT EXISTS msg_mid ON msg(acc, mid); CREATE INDEX IF NOT EXISTS msg_thr ON msg(acc, thr);
CREATE TABLE IF NOT EXISTS sent(acc TEXT, msg INTEGER, addr TEXT, at INTEGER); CREATE INDEX IF NOT EXISTS sent_addr ON sent(addr);
CREATE TABLE IF NOT EXISTS box(acc TEXT, name TEXT, kind TEXT, valid INTEGER, last INTEGER, PRIMARY KEY(acc, name));
CREATE TABLE IF NOT EXISTS att(id INTEGER PRIMARY KEY, msg INTEGER, part TEXT, enc TEXT, name TEXT, size INTEGER, state TEXT, why TEXT, path TEXT); CREATE INDEX IF NOT EXISTS att_msg ON att(msg);
CREATE TABLE IF NOT EXISTS hint(id INTEGER PRIMARY KEY, msg INTEGER, say TEXT, day TEXT, time TEXT, meet INTEGER, state TEXT DEFAULT 'new'); CREATE INDEX IF NOT EXISTS hint_msg ON hint(msg);
CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(subj, who, text, tokenize="unicode61 remove_diacritics 2");
"""


class Refused(Exception):
    """The mail service does not accept the key."""


class Later(Exception):
    """No connection, or the service asks to wait."""


# ---------- what the services answer ----------
class Lit(bytes):
    """A piece of data that came with its length."""


def _tokens(parts):
    for p in parts:
        if isinstance(p, Lit):
            yield p
            continue
        i, n = 0, len(p)
        while i < n:
            c = p[i:i + 1]
            if c in b" \r\n\t":
                i += 1
            elif c in b"()":
                yield c.decode()
                i += 1
            elif c == b'"':
                j, out = i + 1, bytearray()
                while j < n and p[j:j + 1] != b'"':
                    if p[j:j + 1] == b"\\":
                        j += 1
                    out += p[j:j + 1]
                    j += 1
                yield Lit(out)
                i = j + 1
            else:
                j, deep = i, 0
                while j < n and (deep or p[j:j + 1] not in b" ()\r\n\t"):
                    deep += (p[j:j + 1] == b"[") - (p[j:j + 1] == b"]")
                    j += 1
                w = p[i:j]
                yield None if w.upper() == b"NIL" else w
                i = j


def _nest(tokens) -> list:
    top: list = []
    at = [top]
    for t in tokens:
        if t == "(":
            new: list = []
            at[-1].append(new)
            at.append(new)
        elif t == ")":
            if len(at) > 1:
                at.pop()
        else:
            at[-1].append(t)
    return top


def answers(data) -> list[dict]:
    """The answers to a FETCH: [{b"UID": b"7", b"FLAGS": […], …}]."""
    groups: list = []
    for d in data or []:
        if d is None:
            continue
        a, lit = d if isinstance(d, tuple) else (d, None)
        a = bytes(a)
        if re.match(rb"\d+ \(", a) or not groups:
            groups.append([])
        groups[-1].append(re.sub(rb"\{\d+\}\s*$", b" ", a) if lit is not None else a)
        if lit is not None:
            groups[-1].append(Lit(lit))
    out = []
    for g in groups:
        got = _nest(_tokens(g))
        body = next((x for x in got if isinstance(x, list)), None)
        if body:
            d = {}
            for k in range(0, len(body) - 1, 2):
                if isinstance(body[k], bytes):
                    key = body[k].upper()
                    d[re.sub(rb"<\d+>$", b"", key)] = body[k + 1]
            if b"UID" in d:
                out.append(d)
    return out


def _s(b) -> str:
    return b.decode("utf-8", "replace") if isinstance(b, bytes) else ""


def plain(v: str) -> str:
    """The text of a header, with its coded words opened."""
    v = re.sub(r"\r?\n\s*", " ", v or "")
    try:
        out = "".join(t.decode(c if c and c.lower() not in ("unknown-8bit", "x-unknown") else "utf-8", "replace") if isinstance(t, bytes) else t for t, c in email.header.decode_header(v))
    except (LookupError, ValueError, binascii.Error):
        out = v
    return re.sub(r"[\x00-\x1f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", re.sub(r"\s+", " ", out)).strip()


def _args(l) -> dict:
    d = {_s(l[k]).lower(): _s(l[k + 1]) for k in range(0, len(l) - 1, 2) if isinstance(l[k], bytes)} if isinstance(l, list) else {}
    for name in ("name", "filename"):           # long names come in numbered pieces
        bits = sorted((int(m[1] or 0), bool(m[2]), v) for k, v in d.items() if (m := re.fullmatch(rf"{name}\*(\d*)(\*?)", k)))
        if bits and name not in d:
            t = "".join(b[2] for b in bits)
            m = re.match(r"([\w-]*)'[^']*'(.*)", t, re.S)
            try:
                d[name] = urllib.parse.unquote(m[2], m[1] or "utf-8", "replace") if m else urllib.parse.unquote(t)
            except LookupError:
                d[name] = urllib.parse.unquote(m[2])
    return d


def parts(b, at="") -> list[dict]:
    """The pieces of a message from its BODYSTRUCTURE: [{part, type, enc, size, name, inline, charset}]."""
    if not isinstance(b, list) or not b:
        return []
    if isinstance(b[0], list):
        out = []
        for n, x in enumerate((x for x in b if isinstance(x, list) and x and isinstance(x[0], (list, bytes)) and (isinstance(x[0], list) or len(x) > 6)), 1):
            out += parts(x, f"{at}.{n}" if at else str(n))
        return out
    if len(b) < 7:
        return []
    kind, args = f"{_s(b[0])}/{_s(b[1])}".lower(), _args(b[2])
    put = next((x for x in b[7:] if isinstance(x, list) and x and isinstance(x[0], bytes) and x[0].lower() in (b"attachment", b"inline")), None)
    more = _args(put[1]) if put and len(put) > 1 else {}
    name = plain(more.get("filename") or args.get("name") or "")
    size = int(b[6]) if isinstance(b[6], bytes) and b[6].isdigit() else 0
    enc = _s(b[5]).lower()
    return [{"part": at or "1", "type": kind, "enc": enc, "size": int(size * .73) if enc == "base64" else size, "name": name or ("message.eml" if kind == "message/rfc822" else ""), "inline": bool(put and put[0].lower() == b"inline") or isinstance(b[3], bytes) and not put, "charset": args.get("charset", "")}]


def undo(data: bytes, enc: str) -> bytes:
    if enc == "base64":
        d = re.sub(rb"[^A-Za-z0-9+/]", b"", data)
        return base64.b64decode(d[:len(d) // 4 * 4] + (d[len(d) // 4 * 4:] + b"==" if len(d) % 4 > 1 else b""))
    return quopri.decodestring(data) if enc == "quoted-printable" else data


def letters_of(data: bytes, charset: str) -> str:
    for c in (charset, "utf-8", "windows-1252"):
        try:
            return data.decode(c) if c and c.lower() not in ("us-ascii", "ascii") else data.decode("utf-8")
        except (LookupError, UnicodeDecodeError):
            if c and c.lower() == "utf-8":
                t = data.decode("utf-8", "replace")
                if t.count("\ufffd") < 3:       # only cut in the middle of a letter
                    return t
    return data.decode("utf-8", "replace")


def _box_name(b: bytes) -> str:
    return b.decode("ascii", "replace")


def _connect(host: str, port: int):
    return imaplib.IMAP4_SSL(host, port, ssl_context=net.context(), timeout=40)


@contextmanager
def door(acc: dict, key: str):
    """An open connection. Everything that can go wrong becomes Refused or Later."""
    try:
        c = _connect(acc["host"], acc.get("port") or 993)
    except (OSError, imaplib.IMAP4.error) as e:
        raise Later("net") from e
    try:
        try:
            c.login(acc["address"], key)
        except imaplib.IMAP4.abort as e:
            raise Later("net") from e
        except imaplib.IMAP4.error as e:
            t = str(e).lower()
            if re.search(r"too many|overquota|bandwidth|try again|temporar|unavailable|limit|\[alert\] system error", t):
                raise Later("limit") from e
            raise Refused("app" if "application-specific" in t else "web" if "web login" in t or "browser" in t else "imap" if "not enabled for imap" in t or "imap is disabled" in t else "key") from e
        yield c
    except imaplib.IMAP4.abort as e:
        raise Later("net") from e
    except imaplib.IMAP4.error as e:
        raise Later("limit" if re.search(r"overquota|bandwidth|too many", str(e), re.I) else "net") from e
    except OSError as e:
        raise Later("net") from e
    finally:
        try:
            c.logout()
        except (OSError, imaplib.IMAP4.error):
            pass


def _ok(r):
    if r[0] != "OK":
        raise imaplib.IMAP4.error(str(r[1]))
    return r[1]


def _quote(n: str) -> str:
    return '"' + n.replace("\\", "\\\\").replace('"', '\\"') + '"'


# ---------- what is kept ----------
def state(out) -> dict:
    d = vault.load(Path(out) / "mail.json", {})
    return {"accounts": d.get("accounts") or [], "past": d.get("past") or [], "rules": d.get("rules") or {}, "trust": d.get("trust") or [], "set": {**FIRST, **(d.get("set") or {})}}


def _save(out, d) -> None:
    vault.save(Path(out) / "mail.json", d)


@contextmanager
def store(out):
    f = Path(out) / "mail" / "mail.db"
    f.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(f, timeout=20)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA secure_delete=ON")   # what is deleted is overwritten
        db.executescript(SCHEMA)
        yield db
        db.commit()
    finally:
        db.close()


def any_(out) -> bool:
    return (Path(out) / "mail" / "mail.db").is_file()


def clean_key(host: str, key: str) -> str:
    """An app password without its spaces. A normal Google password is turned away before it is kept or sent."""
    k = re.sub(r"[\s\u00a0\u200b]", "", str(key or ""))
    if host == "imap.gmail.com" and not re.fullmatch(r"[a-z]{16}", k):
        raise ValueError("This is not an app password: it has 16 small letters. Do not type your Google password here. Press “Get my key” and copy what Google shows.")
    if not 4 <= len(k) <= 200:
        raise ValueError("Paste the key first.")
    return k


SAY = {"key": "The mail service does not accept this key. Copy it again, and check that it was made for this address.", "app": "This was a normal password. The mail service asks for an app password.", "web": "Google wants you to confirm this in your browser first. Open Gmail, then try again.", "imap": "Reading by programs (IMAP) is switched off in this mail account."}


def same_box(address: str) -> str:
    """One mailbox, one name: capitals do not count, and for Gmail neither do dots nor what follows a plus."""
    a, _, d = str(address or "").strip().lower().partition("@")
    return f"{a.split('+')[0].replace('.', '')}@gmail.com" if d in ("gmail.com", "googlemail.com") else f"{a}@{d}"


def single(out) -> int:
    """An address that was connected several times is kept once, with the mail that was read furthest. Returns how many went."""
    with LOCK:
        l, by = state(out)["accounts"], {}
        for a in l:
            by.setdefault(same_box(a["address"]), []).append(a)
        gone = []
        for same in by.values():
            if len(same) > 1:
                best = max(same, key=lambda a: (a.get("state") == "ok", bool(a.get("full")), counted(out, a["id"]), a.get("ok") or 0))
                if any(not a.get("paused") for a in same) and best.get("paused"):
                    change(out, best["id"], paused=False)
                gone += [a["id"] for a in same if a is not best]
    for i in gone:
        remove(out, i, True)
    return len(gone)


def add(out, address: str, key: str, host="", port=0) -> dict:
    """A new account, or a new key for one that is there. It is tried before anything is kept."""
    address = str(address or "").strip()
    if not re.fullmatch(r"[^@\s<>\"]{1,64}@(?:[\w-]+\.)+[\w-]{2,}", address):
        raise ValueError("This is not an e-mail address.")
    dom = address.rpartition("@")[2].lower()
    old = next((a for a in state(out)["accounts"] if same_box(a["address"]) == same_box(address)), None)
    old = old or next((a for a in state(out)["past"] if same_box(a["address"]) == same_box(address)), None)      # its mail is still here
    host = str(host or "").strip().lower() or (old or {}).get("host") or HOSTS.get(dom, "")
    if not host and dom in CLOSED:
        raise ValueError("Outlook and Hotmail only let programs in through a page of Microsoft, which Papershelf does not have. In their settings you can forward the mail to a Gmail account.")
    if not host:
        raise ValueError("Which server holds this mail? For a Google account of a school or a company it is imap.gmail.com.")
    if not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z0-9-]{2,}|localhost", host):
        raise ValueError("This is not the name of a mail server.")
    key = clean_key(host, key)
    acc = {**(old or {"id": secrets.token_hex(4), "since": int(time.time())}), "address": address, "host": host, "port": int(port or (old or {}).get("port") or 993)}
    try:
        with door(acc, key) as c:
            _ok(c.select("INBOX", readonly=True))
    except Refused as e:
        raise ValueError(SAY[str(e)] + (" An account of a school or a company often forbids app passwords; only its administrator can allow them." if dom not in HOSTS and host == "imap.gmail.com" else "")) from None
    except Later as e:
        raise ValueError("The mail service asks to wait. Try again in an hour." if str(e) == "limit" else "The mail service could not be reached. Is this computer connected to the internet?") from None
    with LOCK:
        d = state(out)
        twin = next((a for a in d["accounts"] if same_box(a["address"]) == same_box(address)), None)
        if twin:                                # it was connected while this key was tried
            acc = {**twin, "address": address, "host": host, "port": acc["port"]}
        locker.put(out, "mail-" + acc["id"], key)
        acc.update(state="ok", paused=False, said="", ok=int(time.time()))
        d["accounts"] = [acc if a["id"] == acc["id"] else a for a in d["accounts"]] if any(a["id"] == acc["id"] for a in d["accounts"]) else [*d["accounts"], acc]
        d["past"] = [a for a in d["past"] if a["id"] != acc["id"]]
        if dom not in sorter.FREE and sorter.site(dom) not in d["set"]["work"]:
            d["set"]["work"] = [*d["set"]["work"], sorter.site(dom)]
        _save(out, d)
    return acc


def change(out, i: str, **k) -> None:
    with LOCK:
        d = state(out)
        for a in d["accounts"]:
            if a["id"] == i:
                a.update(k)
        _save(out, d)


def remove(out, i: str, forget: bool) -> None:
    """The key goes at once. The mail that was read stays or goes, as the reader says; files on the shelves stay in any case."""
    locker.put(out, "mail-" + i, "")
    with LOCK:
        d = state(out)
        d["past"] = [a for a in d["past"] if a["id"] != i] + [{k: a.get(k) for k in ("id", "address", "host", "port", "since", "full")} for a in d["accounts"] if a["id"] == i and not forget]
        d["accounts"] = [a for a in d["accounts"] if a["id"] != i]
        _save(out, d)
    if forget and any_(out):
        with store(out) as db:
            _drop(db, [r[0] for r in db.execute("SELECT id FROM msg WHERE acc=?", (i,))])
            db.execute("DELETE FROM box WHERE acc=?", (i,))
        with sqlite3.connect(Path(out) / "mail" / "mail.db") as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def counted(out, i: str) -> int:
    if not any_(out):
        return 0
    with store(out) as db:
        return db.execute("SELECT COUNT(*) FROM msg WHERE acc=?", (i,)).fetchone()[0]


def _drop(db, ids) -> None:
    for i in ids:
        for t, k in (("msg", "id"), ("att", "msg"), ("hint", "msg"), ("sent", "msg"), ("words", "rowid")):
            db.execute(f"DELETE FROM {t} WHERE {k}=?", (i,))


def settings(out, c: dict) -> None:
    with LOCK:
        d = state(out)
        s = d["set"]
        if c.get("every") in (5, 10, 30, 60):
            s["every"] = c["every"]
        if c.get("days") in (30, 90, 365):
            if c["days"] > s["days"] and any_(out):
                with store(out) as db:          # the older mail is fetched at the next look
                    db.execute("UPDATE box SET last=0")
            s["days"] = c["days"]
        if c.get("tell") in ("all", "big", "none"):
            s["tell"] = c["tell"]
        if isinstance(c.get("take"), bool):
            s["take"] = c["take"]
        if c.get("most") in (5, 15, 30, 60):
            s["most"] = c["most"]
        if isinstance(c.get("work"), list):
            s["work"] = sorted({sorter.site(str(w).strip().lower().lstrip("@")) for w in c["work"][:40] if re.fullmatch(r"@?(?:[\w-]+\.)+[\w-]{2,}", str(w).strip())})
        _save(out, d)


# ---------- reading an account ----------
def _headers(raw: bytes) -> dict:
    out: dict = {}
    for x in re.split(r"\r?\n(?![ \t])", raw.decode("utf-8", "surrogateescape").encode("utf-8", "replace").decode("utf-8")):
        k, _, v = x.partition(":")
        if v:
            k = k.strip().lower()
            out[k] = f"{out[k]} {v.strip()}" if k in out and k == "authentication-results" else out.get(k) or v.strip()
    return out


def _when(a: dict) -> int:
    try:
        return int(time.mktime(imaplib.Internaldate2tuple(b'INTERNALDATE "' + bytes(a[b"INTERNALDATE"]) + b'"')))
    except (KeyError, TypeError, ValueError, OverflowError):
        return int(time.time())


def _people(v: str) -> list[tuple[str, str]]:
    return [(plain(n), a.lower()) for n, a in email.utils.getaddresses([re.sub(r"\r?\n\s*", " ", v or "")]) if "@" in a]


class Reader:
    """One look at one account."""

    def __init__(self, out, acc, tell=lambda *a: None, stop=lambda: False):
        self.out, self.acc, self.tell, self.stop = Path(out), acc, tell, stop
        self.conf = state(out)
        self.own = {a["address"].lower() for a in self.conf["accounts"]}
        self.new: list = []

    def run(self) -> list[int]:
        key = locker.get(self.out, "mail-" + self.acc["id"])
        if not key:
            raise Refused("key")
        with door(self.acc, key) as c, store(self.out) as db:
            self.c, self.db = c, db
            self.gm = "X-GM-EXT-1" in (c.capabilities or ())
            sent = next((n for n, f in self.boxes() if b"\\sent" in f), None)
            if sent:                            # first whom the reader writes to, since that decides who is known
                self.box(sent, "sent")
            self.box("INBOX", "in")
            if db.execute("PRAGMA user_version").fetchone()[0] < 1:         # mail read before 2.0.1 did not know the notices of a failure
                for m in db.execute("SELECT * FROM msg WHERE mine=0 AND kind IN ('subscription','company','normal')").fetchall():
                    if sorter.FAIL.search(sorter.fold(m["subj"] or "")):
                        resort(self, m)
                db.execute("PRAGMA user_version=1")
            db.commit()
        return self.new

    def boxes(self):
        out = []
        for x in _ok(self.c.list()):
            raw = b"".join(x) if isinstance(x, tuple) else x or b""
            m = re.match(rb"\(([^)]*)\)\s+(?:\"(?:[^\"\\]|\\.)*\"|NIL)\s+(.*)$", raw)
            if m:
                n = m[2].strip()
                n = re.sub(rb"\{\d+\}", b"", n)
                n = re.sub(rb"\\(.)", rb"\1", n[1:-1]) if n[:1] == b'"' else n
                out.append((_box_name(n), m[1].lower().split()))
        if not any(b"\\sent" in f for _, f in out):
            out += [(n, [b"\\sent"]) for n, _ in out if re.search(r"(?:^|[/.])(?:sent|sent items|sent mail|envoy&AOk-s|messages envoy&AOk-s|&AMk-l&AOk-ments envoy&AOk-s)$", n, re.I)][:1]
        return out

    def box(self, name, kind):
        db, me = self.db, self.acc["id"]
        _ok(self.c.select(_quote(name), readonly=True))
        valid = int((self.c.response("UIDVALIDITY")[1] or [b"0"])[0] or 0)
        row = db.execute("SELECT * FROM box WHERE acc=? AND name=?", (me, name)).fetchone()
        last = row["last"] if row and row["valid"] == valid else 0
        if row and row["valid"] != valid:       # the service counts anew
            _drop(db, [r[0] for r in db.execute("SELECT id FROM msg WHERE acc=? AND box=?", (me, kind))])
        days = 365 if kind == "sent" else self.conf["set"]["days"]
        since = (dt.date.today() - dt.timedelta(days)).strftime("%d-") + "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[(dt.date.today() - dt.timedelta(days)).month - 1] + (dt.date.today() - dt.timedelta(days)).strftime("-%Y")
        got = _ok(self.c.uid("SEARCH", None, f"UID {last + 1}:*" if last else f"SINCE {since}"))
        uids = sorted(int(u) for u in b" ".join(x for x in got if x).split() if int(u) > last)
        have = {r[0] for r in db.execute("SELECT uid FROM msg WHERE acc=? AND box=?", (me, kind))}
        top = max([last, *uids])
        uids = [u for u in uids if u not in have][-4000:]
        if not last:                            # the first time the newest mail comes first
            uids.reverse()
        for k in range(0, len(uids), 40):
            if self.stop():
                break
            self.tell(k, len(uids), kind)
            self.batch(sorted(uids[k:k + 40]), kind)
            db.execute("INSERT OR REPLACE INTO box VALUES(?,?,?,?,?)", (me, name, kind, valid, max(uids[k:k + 40]) if last else 0))
            db.commit()
        else:
            db.execute("INSERT OR REPLACE INTO box VALUES(?,?,?,?,?)", (me, name, kind, valid, top))
        if kind == "in" and last:
            self.again()

    def again(self):
        """What changed over there in the last weeks: read, archived or deleted."""
        db, me = self.db, self.acc["id"]
        old = {r["uid"]: r for r in db.execute("SELECT id, uid, seen, mid FROM msg WHERE acc=? AND box='in' AND away=0 AND at>? ORDER BY uid DESC LIMIT 1500", (me, time.time() - 45 * 86400))}
        if not old:
            return
        here = {int(a[b"UID"]): a for a in answers(_ok(self.c.uid("FETCH", f"{min(old)}:*", "(UID FLAGS)")))}
        for u, r in old.items():
            if u in here:
                seen = int(any(f.lower() == b"\\seen" for f in here[u].get(b"FLAGS") or []))
                if seen != r["seen"]:
                    db.execute("UPDATE msg SET seen=? WHERE id=?", (seen, r["id"]))
        gone = [r for u, r in old.items() if u not in here]
        every = next((n for n, f in self.boxes() if b"\\all" in f), None) if gone else None
        if every:
            _ok(self.c.select(_quote(every), readonly=True))
        for r in gone[:80]:
            there = every and r["mid"] and self.gm and any(_ok(self.c.uid("SEARCH", None, "X-GM-RAW", _quote("rfc822msgid:" + r["mid"].strip("<>")))))
            if every and not there:             # deleted over there, so it goes here too
                _drop(db, [r["id"]])
            else:
                db.execute("UPDATE msg SET away=1 WHERE id=?", (r["id"],))

    def batch(self, uids, kind):
        ask = f"(UID FLAGS INTERNALDATE BODYSTRUCTURE{' X-GM-THRID X-GM-LABELS' if self.gm else ''} BODY.PEEK[HEADER.FIELDS ({HEAD})])"
        rows = []
        for a in answers(_ok(self.c.uid("FETCH", ",".join(map(str, uids)), ask))):
            raw = next((v for k, v in a.items() if k.startswith(b"BODY[HEADER")), b"") or b""
            rows.append((int(a[b"UID"]), a, _headers(bytes(raw)), parts(a.get(b"BODYSTRUCTURE"))))
        recent = lambda a: time.time() - _when(a) < 30 * 86400      # of the sent mail only the last month is read, to know who owes an answer
        text = self.texts([(u, p) for u, a, h, p in rows if kind == "in" or recent(a) and len(_people(h.get("to"))) == 1])
        for u, a, h, p in rows:
            try:
                self.put(u, a, h, p, text.get(u, ("", [])), kind)
            except Exception as e:              # one strange mail does not stop the others
                print(f"A mail could not be read: {type(e).__name__}", flush=True)

    def texts(self, rows) -> dict:
        """The words of the messages. The same piece of several messages is asked for at once."""
        want: dict = {}
        for u, p in rows:
            body = [x for x in p if x["type"].startswith("text/") and not (x["name"] and not x["inline"])]
            t = next((x for x in body if x["type"] == "text/plain" and x["size"] > 2), None) or next((x for x in body if x["type"] == "text/html"), None)
            page = next((x for x in body if x["type"] == "text/html"), None)
            cal = next((x for x in p if x["type"] == "text/calendar" or x["name"].lower().endswith(".ics")), None)
            for x in {x["part"]: x for x in (t, page, cal) if x}.values():
                want.setdefault(x["part"], []).append((u, x))
        got: dict = {}
        for part, l in want.items():
            for a in answers(_ok(self.c.uid("FETCH", ",".join(str(u) for u, _ in l), f"(UID BODY.PEEK[{part}]<0.200000>)"))):
                u = int(a[b"UID"])
                x = next((x for v, x in l if v == u), None)
                raw = next((v for k, v in a.items() if k.startswith(b"BODY[")), None)
                if x and isinstance(raw, bytes):
                    try:
                        got.setdefault(u, {})[x["type"] if x["type"].startswith("text/") else "text/calendar"] = letters_of(undo(bytes(raw), x["enc"]), x["charset"])
                    except (ValueError, binascii.Error):
                        pass
        out = {}
        for u, g in got.items():
            page, links = sorter.words_of(g["text/html"]) if g.get("text/html") else ("", [])
            t = re.sub(r"\r\n?", "\n", g.get("text/plain") or "").strip()
            t = page if len(t) < 20 and page or re.search(r"<(?:html|body|table)\b", t[:2000], re.I) else t
            out[u] = (t[:60_000], links or sorter.links_in(t), g.get("text/calendar"))
        return out

    def put(self, uid, a, h, p, words, kind):
        db, me = self.db, self.acc["id"]
        who = (_people(h.get("from")) or [("", "")])[0]
        to = [x for k in ("to", "cc") for x in _people(h.get(k))]
        at = _when(a)
        flags = [f.lower() for f in a.get(b"FLAGS") or [] if isinstance(f, bytes)]
        labels = [_s(x).lower() for x in a.get(b"X-GM-LABELS") or []] if isinstance(a.get(b"X-GM-LABELS"), list) else []
        mid, ref = (h.get("message-id") or "").strip()[:300], " ".join(re.findall(r"<[^>]+>", f"{h.get('references', '')} {h.get('in-reply-to', '')}"))[-1500:]
        subj, mine = plain(h.get("subject"))[:400], int(kind == "sent" or who[1] in self.own)
        thr = _s(a.get(b"X-GM-THRID")) or (re.findall(r"<[^>]+>", ref) or [mid])[0]
        text, links, cal = (*words, None)[:3] if len(words) < 3 else words
        i = db.execute("INSERT INTO msg(acc,box,uid,mid,thr,ref,at,name,addr,too,subj,text,links,head,kind,big,why,seen,mine) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (me, kind, uid, mid, thr, ref, at, who[0][:120], who[1][:200], json.dumps(to[:40], ensure_ascii=False), subj, "", "[]", "{}", "", 0, "[]", int(b"\\seen" in flags or mine), mine)).lastrowid
        if mine:
            db.executemany("INSERT INTO sent VALUES(?,?,?,?)", [(me, i, x, at) for _, x in to if x not in self.own])
            db.execute("UPDATE msg SET text=? WHERE id=?", (sorter.fresh_part(text)[:4000], i))
            return
        head = {k: h[k][:900] for k in ("list-unsubscribe", "list-id", "precedence", "reply-to", "authentication-results") if h.get(k)}
        files = self.files(i, p, who[1], at, bool(re.search(r"dmarc=fail", head.get("authentication-results", ""), re.I)))
        m = {"id": i, "name": who[0], "addr": who[1], "subj": subj, "text": text, "links": links, "head": head, "files": files, "marked": "\\important" in labels or b"\\flagged" in flags,
             "answer": bool(ref) and bool(db.execute(f"SELECT 1 FROM msg WHERE mine=1 AND acc=? AND mid IN ({','.join('?' * len(ref.split()))})", (me, *ref.split())).fetchone())}
        self.sort(m, at, cal)
        if at >= self.acc["since"] - 60 or self.acc.get("ok"):
            self.new.append(i)

    def sort(self, m, at, cal=None):
        db = self.db
        known = db.execute("SELECT COUNT(*) FROM sent WHERE addr=?", (m["addr"],)).fetchone()[0]
        ctx = {"known": {m["addr"]: known}, "rules": self.conf["rules"], "work": set(self.conf["set"]["work"])}
        days = sorter.days(m["subj"], m["text"], at)
        met = sorter.invite(cal) if cal else None
        kind, big, why = sorter.judge({**m, "dates": bool(days or met)}, ctx)
        if kind in ("subscription", "code", "alert", "doubt"):
            days, met = [], None
        if kind == "company":                   # a bill has a last day; an offer that "ends on Sunday" is not one
            days = [d for d in days if re.search(r"pay|r[eé]gler|facture|invoice|[eé]ch[eé]ance|arriv|d[eé]part|check|vol |flight|livr|deliver|خلاص|دفع|فاتوره", d["say"], re.I)]
        text, subj = m["text"], m["subj"]
        if kind == "code":                      # the code itself is not kept
            text, subj = sorter.mask(text), sorter.mask(subj)
        db.execute("UPDATE msg SET subj=?, text=?, links=?, head=?, kind=?, big=?, why=? WHERE id=?", (subj, text, json.dumps(m["links"][:80], ensure_ascii=False), json.dumps(m["head"], ensure_ascii=False), kind, int(big), json.dumps(why), m["id"]))
        db.execute("DELETE FROM words WHERE rowid=?", (m["id"],))
        db.execute("INSERT INTO words(rowid, subj, who, text) VALUES(?,?,?,?)", (m["id"], subj, f"{m['name']} {m['addr']}", text[:30_000] if kind != "code" else ""))
        db.execute("DELETE FROM hint WHERE msg=? AND state='new'", (m["id"],))
        today = dt.date.today().isoformat()
        for d in ([{**met, "say": met["say"] or subj}] if met else days):
            if d["day"] >= today and not db.execute("SELECT 1 FROM hint h JOIN msg m ON m.id=h.msg WHERE m.addr=? AND h.day=? AND h.say=?", (m["addr"], d["day"], d["say"])).fetchone():
                db.execute("INSERT INTO hint(msg,say,day,time,meet) VALUES(?,?,?,?,?)", (m["id"], d["say"], d["day"], d["time"], int(bool(d.get("meet")))))

    def files(self, i, p, addr, at, forged=False) -> list[dict]:
        out, conf = [], self.conf
        friend = not forged and (addr in conf["trust"] or self.db.execute("SELECT 1 FROM sent WHERE addr=?", (addr,)).fetchone())      # a borrowed address is no friend
        for x in p:
            if not x["name"] or x["type"] in ("text/calendar", "application/ics", "application/pkcs7-signature", "application/pgp-signature"):
                continue
            st, why = verdict(x["name"], x["size"], bool(friend), conf["set"], x["inline"], x["type"])
            if st == "small":
                continue
            if st == "auto" and at < self.acc["since"] - 60:
                st, why = "ask", "It came before this account was connected."
            self.db.execute("INSERT INTO att(msg,part,enc,name,size,state,why,path) VALUES(?,?,?,?,?,?,?,'')", (i, x["part"], x["enc"], x["name"][:180], x["size"], st, why))
            out.append({"name": x["name"], "state": st})
        return out


# ---------- attachments ----------
SAFE = {".pdf", ".docx", ".odt", ".xlsx", ".ods", ".pptx", ".odp", ".txt", ".csv", ".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".heic", ".tex", ".bib", ".ris", ".ipynb"}
NEVER = {".exe", ".com", ".scr", ".pif", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta", ".msi", ".msp", ".msix", ".appx", ".jar", ".lnk", ".url", ".reg", ".cpl", ".dll", ".sys", ".iso", ".img", ".vhd", ".vhdx", ".apk", ".app", ".dmg", ".pkg", ".deb", ".rpm", ".sh", ".run", ".docm", ".dotm", ".xlsm", ".xltm", ".xlam", ".xll", ".pptm", ".ppam", ".sldm", ".chm", ".scf", ".inf", ".html", ".htm", ".shtml", ".svg", ".xhtml", ".one", ".library-ms", ".settingcontent-ms", ".ace", ".cab"}


def verdict(name: str, size: int, friend: bool, conf: dict, inline=False, kind="") -> tuple[str, str]:
    """What happens to a file before it is fetched: auto, ask, never, or small (the picture of a signature)."""
    name = re.sub(r"[\u200b-\u200f\u202a-\u202e]", "", name).strip().rstrip(". ").lower()
    ends = re.findall(r"\.[a-z0-9-]{1,14}", name)
    ext = ends[-1] if ends else ""
    if ext in NEVER:
        return "never", "Programs, scripts and web pages in a mail are the usual way of a virus."
    if kind.startswith("image/") and (inline and size < 60_000 or size < 8_000):
        return "small", ""
    if ext not in SAFE:
        return "ask", "A package can hide other files." if ext in (".zip", ".rar", ".7z", ".tar", ".gz", ".tgz") else "This kind of file is not taken without you."
    if len(ends) > 1 and ends[-2] in SAFE | NEVER:
        return "ask", "Its name has two endings, which is a known trick."
    if size > conf["most"] * 1e6:
        return "ask", "It is large."
    if not conf["take"]:
        return "ask", "You decide about every file."
    return ("auto", "") if friend else ("ask", "You have not written to this person yet.")


PICS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".heic"}


def real(head: bytes) -> str:
    """The ending that a picture or a PDF should have, from its first bytes."""
    for sign, ext in ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n", ".png"), (b"GIF8", ".gif"), (b"BM", ".bmp"), (b"II*\0", ".tif"), (b"MM\0*", ".tif")):
        if head.startswith(sign):
            return ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    if head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"heim"):
        return ".heic"
    return ".pdf" if b"%PDF-" in head[:1024] else ""


def called(name: str, head: bytes, subj="") -> str:
    """The name that a file gets here. A mail program writes blob.jpg on every picture that was pasted, also when it is another kind of picture and says nothing about what is on it."""
    p, ext = Path(name), real(head)
    low = p.suffix.lower()
    if ext and ext != low and low in PICS and (ext in PICS or ext == ".pdf") and {ext, low} not in ({".jpg", ".jpeg"}, {".tif", ".tiff"}):
        p = p.with_suffix(ext)
    if re.fullmatch(r"[\d_ -]*(?:blob|image|unnamed|noname|untitled|sans titre|img|attachment)?[\d_ ()-]*", p.stem, re.I) and p.suffix.lower() in PICS and (t := re.sub(r"^(?:\s*(?:re|fwd?|tr|rv)\s*:)+\s*", "", subj or "", flags=re.I).strip()):
        p = Path(re.sub(r'[\\/:*?"<>|\s]+', " ", t).strip(" .")[:80] + p.suffix)
    return p.name


def inspect(p: Path, name: str) -> str:
    """What is wrong with a file that was fetched, or an empty text. It is looked at and never opened by another program."""
    ext = Path(name).suffix.lower()
    with open(p, "rb") as f:
        head = f.read(8192)
    if head[:2] == b"MZ" or head[:4] in (b"\x7fELF", b"\xca\xfe\xba\xbe", b"\xcf\xfa\xed\xfe") or head[:2] == b"#!":
        return "It is a program with another name."
    if ext in PICS:
        return "" if real(head) in PICS else "It is not what its name says."      # a PNG that is called .jpg is still a picture
    if ext == ".pdf" and b"%PDF-" not in head[:1024] or ext in (".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".zip") and head[:2] != b"PK":
        return "It is not what its name says."
    if ext == ".pdf":
        import pikepdf
        try:
            with pikepdf.open(p) as d:
                r = d.Root
                names = r.get("/Names") or {}
                act = r.get("/OpenAction")
                if "/JavaScript" in names or isinstance(act, pikepdf.Dictionary) and str(act.get("/S")) in ("/JavaScript", "/Launch", "/URI", "/SubmitForm", "/ImportData"):
                    return "This PDF starts something by itself when it is opened."
                if "/EmbeddedFiles" in names and any(re.search(r"\.(?:exe|js|vbs|bat|cmd|scr|docm|xlsm|lnk|hta|ps1|iso|html?)$", str(k), re.I) for k in pikepdf.NameTree(names["/EmbeddedFiles"])):
                    return "This PDF carries a program."
        except pikepdf.PasswordError:
            return ""
        except Exception:                       # a damaged file is no danger by itself; the library says so later
            return ""
    if head[:2] == b"PK":
        import zipfile
        try:
            with zipfile.ZipFile(p) as z:
                infos = z.infolist()[:20_000]
                if sum(i.file_size for i in infos) > 3e9 or any(i.file_size > 200 * max(1, i.compress_size) and i.file_size > 5e7 for i in infos):
                    return "It would grow to an enormous size when it is unpacked."
                if ext in (".docx", ".xlsx", ".pptx") and any(re.search(r"vbaProject\.bin|/activeX/|oleObject\d*\.bin$", i.filename, re.I) for i in infos):
                    return "This document carries a program (a macro)."
                if ext == ".zip" and any(i.flag_bits & 1 for i in infos):
                    return "This package is locked with a password, so nobody can look inside. That is a known trick."
                if ext == ".zip" and any(Path(i.filename).suffix.lower() in NEVER - {".html", ".htm", ".js", ".svg", ".sh"} for i in infos):
                    return "This package holds a program."
        except (zipfile.BadZipFile, OSError):
            return "It is damaged." if ext == ".zip" else "It is not what its name says."
    return ""


def _scanned(code: int, said: bytes) -> bool | None:
    """The scanner answers 2 for a virus, and also when it could not scan (switched off, busy). Then it names an error number."""
    failed = re.search(rb"hr\s*=\s*0x[0-9a-f]{8}", said.replace(b"\0", b""), re.I) and not re.search(rb"found\s+[1-9]\d*\s+threat", said.replace(b"\0", b""), re.I)
    return None if code == 2 and failed else {0: True, 2: False}.get(code)


def scan(p: Path) -> bool | None:
    """Ask the virus scanner of Windows. True: clean, False: a virus, None: nobody was asked."""
    if sys.platform != "win32":
        return None
    import os
    exe = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Windows Defender" / "MpCmdRun.exe"
    if not exe.is_file():
        return None
    try:
        r = subprocess.run([str(exe), "-Scan", "-ScanType", "3", "-File", str(p), "-DisableRemediation"], capture_output=True, timeout=120, creationflags=0x08000000)
        return _scanned(r.returncode, r.stdout + r.stderr)
    except (OSError, subprocess.SubprocessError):
        return None


def stamp(p: Path) -> None:
    """The mark of Windows for files from outside: Word and others then open them protected."""
    if sys.platform == "win32":
        try:
            with open(f"{p}:Zone.Identifier", "w", encoding="ascii") as f:
                f.write("[ZoneTransfer]\r\nZoneId=3\r\n")
        except OSError:                         # a disk without such marks
            pass


def _twin(place: Path, f: Path) -> Path | None:
    """A file with the same content that came by mail before."""
    import hashlib
    size, own = f.stat().st_size, None
    for q in place.rglob("*") if size and place.is_dir() else ():
        try:
            if q.is_file() and q.stat().st_size == size:
                own = own or hashlib.sha256(f.read_bytes()).digest()
                if hashlib.sha256(q.read_bytes()).digest() == own:
                    return q
        except OSError:
            continue
    return None


def fetch(out, folder, ids: list[int], step=lambda *a: None, own=False, place=None) -> str:
    """Take attachments into the folder “From mail”. own: the reader pressed the button for these. place: {file: its own folder}, for work that was handed in."""
    from .spells import fresh, safe
    out, folder, n, bad, old = Path(out), Path(folder), 0, 0, 0
    with store(out) as db:
        rows = [dict(r) for r in db.execute(f"SELECT a.*, m.acc, m.box, m.uid, m.name AS who, m.addr, m.at, m.subj FROM att a JOIN msg m ON m.id=a.msg WHERE a.id IN ({','.join('?' * len(ids))}) AND a.state IN ('auto','ask','late')", ids)]
    if not folder.is_dir():
        raise ValueError("Your folder was not found, so the files have no place to go.")
    accs = {a["id"]: a for a in state(out)["accounts"]}

    def mark(i, st, why="", path=""):
        with store(out) as db:
            db.execute("UPDATE att SET state=?, why=?, path=? WHERE id=?", (st, why, path, i))
    for acc in {r["acc"] for r in rows}:
        mine = [r for r in rows if r["acc"] == acc]
        if acc not in accs:
            continue
        with door(accs[acc], locker.get(out, "mail-" + acc)) as c:
            _ok(c.select("INBOX", readonly=True))
            for r in mine:
                step(n + bad, len(rows), r["name"])
                got = answers(_ok(c.uid("FETCH", str(r["uid"]), f"(UID BODY.PEEK[{r['part']}])")))
                raw = next((v for a in got for k, v in a.items() if k.startswith(b"BODY[")), None)
                if not isinstance(raw, bytes):
                    mark(r["id"], "gone", "The mail is no longer in the inbox.")
                    bad += 1
                    continue
                home = (place or {}).get(r["id"]) or folder / "From mail" / (safe(r["who"] or r["addr"].split("@")[0])[:60] or "Someone")
                hold = out / "mail" / "hold"
                hold.mkdir(parents=True, exist_ok=True)
                tmp = hold / f"{secrets.token_hex(6)}.tmp"
                try:
                    tmp.write_bytes(undo(bytes(raw), r["enc"]))
                    clean = re.sub(r"[\u200b-\u200f\u202a-\u202e]", "", r["name"])
                    with open(tmp, "rb") as f:
                        clean = called(clean, f.read(1024), r["subj"])
                    why = inspect(tmp, clean)
                    if not why and scan(tmp) is False:
                        why = "The virus scanner of Windows found something in it."
                    if why:
                        mark(r["id"], "bad", why)
                        bad += 1
                        continue
                    twin = None if place else _twin(folder / "From mail", tmp)
                    if twin:                    # the same file came before, from this mail or another one
                        mark(r["id"], "here", "", twin.relative_to(folder).as_posix())
                        old += 1
                        continue
                    home.mkdir(parents=True, exist_ok=True)
                    p = Path(clean)
                    q = fresh(home, (safe(p.stem)[:100] or "file") + p.suffix.lower())
                    import shutil
                    shutil.move(tmp, q)
                    stamp(q)
                    mark(r["id"], "here", "", q.relative_to(folder).as_posix())
                    n += 1
                except OSError as e:            # the scanner may have taken it away while it was written
                    mark(r["id"], "bad" if not tmp.exists() else "ask", "The virus scanner of Windows found something in it." if not tmp.exists() else f"It could not be saved ({type(e).__name__}).")
                    bad += 1
                finally:
                    tmp.unlink(missing_ok=True)
    if place:
        return f"{n} files are in your folder “Handed in”." if n != 1 else "1 file is in your folder “Handed in”."
    if old and not n:
        return "It is already in your folder “From mail”." if old == 1 else f"All {old} are already in your folder “From mail”."
    return f"{n} files are in your folder “From mail”." if n != 1 else "1 file is in your folder “From mail”."


# ---------- the pages ----------
def row(r, files=0) -> dict:
    d = {k: r[k] for k in ("id", "acc", "at", "name", "addr", "subj", "kind", "big", "seen", "read", "away")}
    d["start"] = re.sub(r"\s+", " ", sorter.fresh_part(r["text"] or ""))[:170]
    d["files"] = files
    return d


def fold(rows: list[dict], mids: list[str], all_=False) -> list[dict]:
    """The same mail in two mailboxes, and the notices a machine sends again and again, take one line. The others are kept in it."""
    first, out = {}, []
    for r, mid in zip(rows, mids):
        same = [("mid", mid)] if mid else []
        if not all_ and r["kind"] in ("subscription", "alert", "company"):
            same.append((r["addr"], r["kind"], re.sub(r"\((?=[0-9a-f]*\d)[0-9a-f]{7,40}\)", "()", r["subj"] or "").strip().lower()))
        top = next((first[k] for k in same if k in first), None)
        if top is None or not r["subj"] or top["at"] - r["at"] > 7 * 86400:
            top = None
            out.append(r)
        else:
            top.setdefault("again", []).append(r)
        for k in same:
            first[k] = top or r
    return out


def listing(out, kind="", acc="", q="", addr="", before=0, n=60) -> dict:
    if not any_(out):
        return {"rows": [], "count": {}, "more": False}
    w, v = ["mine=0"], []
    if q:
        t = re.findall(r"\w+", q)
        if not t:
            return {"rows": [], "count": {}, "more": False}
        w.append("id IN (SELECT rowid FROM words WHERE words MATCH ?)")
        v.append(" ".join(f'"{x}"*' for x in t[:12]))
    elif not addr:
        w.append("away=0")
    for k, x in (("acc", acc), ("addr", addr)):
        if x:
            w.append(f"{k}=?")
            v.append(x)
    base, vals = " AND ".join(w), list(v)
    if kind == "big":
        w.append("big=1")
    elif kind == "new":
        w.append("seen=0 AND read=0")
    elif kind == "files":
        w.append("id IN (SELECT msg FROM att)")
    elif kind:
        w.append("kind=?")
        v.append(kind)
    if before:
        w.append("at<?")
        v.append(before)
    with store(out) as db:
        rows = db.execute(f"SELECT * FROM msg WHERE {' AND '.join(w)} ORDER BY at DESC, id DESC LIMIT ?", (*v, n + 1)).fetchall()
        have = dict(db.execute(f"SELECT msg, COUNT(*) FROM att WHERE msg IN ({','.join(str(r['id']) for r in rows) or 0}) GROUP BY msg").fetchall())
        count = {k: c for k, c in db.execute(f"SELECT kind, COUNT(*) FROM msg WHERE {base} GROUP BY kind", vals)}
        count["big"], count["new"] = db.execute(f"SELECT SUM(big), SUM(seen=0 AND read=0) FROM msg WHERE {base}", vals).fetchone()
        return {"rows": fold([row(r, have.get(r["id"], 0)) for r in rows[:n]], [r["mid"] for r in rows[:n]], bool(addr)), "count": {k: c or 0 for k, c in count.items()}, "more": len(rows) > n, "last": rows[:n][-1]["at"] if rows else 0}


def one(out, i: int, look=True) -> dict:
    with store(out) as db:
        r = db.execute("SELECT * FROM msg WHERE id=? AND mine=0", (i,)).fetchone()
        if not r:
            raise ValueError("This mail is no longer here.")
        if look:
            db.execute("UPDATE msg SET read=1 WHERE id=?", (i,))
        acc = next((a for a in state(out)["accounts"] if a["id"] == r["acc"]), {})
        links = []
        for t, u in json.loads(r["links"] or "[]"):
            try:
                host = urllib.parse.urlsplit(u).hostname or ""
            except ValueError:
                continue
            if host and not any(x["url"] == u for x in links):
                links.append({"text": t, "url": u, "to": host})
        wrote = db.execute("SELECT COUNT(*) FROM sent WHERE addr=?", (r["addr"],)).fetchone()[0]
        return {**row(r), "text": r["text"], "now": sorter.fresh_part(r["text"]), "why": json.loads(r["why"]), "too": json.loads(r["too"])[:12], "links": links[:40] if r["kind"] not in ("doubt",) else [], "blocked": len(links) if r["kind"] == "doubt" else 0, "wrote": wrote, "account": acc.get("address", ""),
                "web": f"https://mail.google.com/mail/u/{urllib.parse.quote(acc['address'])}/#search/{urllib.parse.quote('rfc822msgid:' + r['mid'].strip('<>'), safe='')}" if acc.get("host") == "imap.gmail.com" and r["mid"] else "",
                "att": [{k: x[k] for k in ("id", "name", "size", "state", "why", "path")} for x in db.execute("SELECT * FROM att WHERE msg=?", (i,))], "hints": [dict(x) for x in db.execute("SELECT id, say, day, time, meet, state FROM hint WHERE msg=?", (i,))]}


def files(out) -> list[dict]:
    """Files that wait for a word of the reader, the newest first."""
    if not any_(out):
        return []
    with store(out) as db:
        return [dict(r) for r in db.execute("SELECT a.id, a.name, a.size, a.state, a.why, a.path, m.id AS msg, m.name AS who, m.addr, m.subj, m.at FROM att a JOIN msg m ON m.id=a.msg WHERE a.state IN ('ask','bad','here','late') AND m.kind!='doubt' ORDER BY a.state='here', m.at DESC LIMIT 200")]


def hints(out, n=40) -> list[dict]:
    if not any_(out):
        return []
    with store(out) as db:
        return [dict(r) for r in db.execute("SELECT h.*, m.name AS who, m.addr, m.subj, m.at FROM hint h JOIN msg m ON m.id=h.msg WHERE h.state='new' AND h.day>=? ORDER BY h.day, h.time LIMIT ?", (dt.date.today().isoformat(), n)) if not re.search(r"\b24(?:h)?\s?/\s?7\b", r["say"])]


def waiting(out) -> dict:
    """Who waits for an answer of the reader, and whose answer the reader waits for."""
    if not any_(out):
        return {"me": [], "them": []}
    now = time.time()
    with store(out) as db:
        me = []
        for r in db.execute("SELECT * FROM msg m WHERE mine=0 AND away=0 AND kind IN ('work','personal') AND at BETWEEN ? AND ? AND EXISTS(SELECT 1 FROM sent s WHERE s.addr=m.addr) ORDER BY at DESC LIMIT 400", (now - 21 * 86400, now - 1.5 * 86400)):
            if sorter.ASKS.search(sorter.fold(sorter.fresh_part(r["text"])[:4000])) and not db.execute("SELECT 1 FROM msg WHERE acc=? AND thr=? AND at>?", (r["acc"], r["thr"], r["at"])).fetchone() and not db.execute("SELECT 1 FROM sent WHERE addr=? AND at>?", (r["addr"], r["at"])).fetchone():
                me.append(row(r))
        them = []
        for r in db.execute("SELECT * FROM msg WHERE mine=1 AND at BETWEEN ? AND ? ORDER BY at DESC LIMIT 400", (now - 30 * 86400, now - 5 * 86400)):
            to = [x for x in json.loads(r["too"])]
            if len(to) == 1 and sorter.ASKS.search(sorter.fold(r["text"] or "")) and not db.execute("SELECT 1 FROM msg WHERE acc=? AND thr=? AND at>? AND mine=0", (r["acc"], r["thr"], r["at"])).fetchone() and not db.execute("SELECT 1 FROM msg WHERE mine=0 AND addr=? AND at>?", (to[0][1], r["at"])).fetchone():
                them.append({"id": r["id"], "at": r["at"], "subj": r["subj"], "name": to[0][0], "addr": to[0][1]})
        return {"me": me[:20], "them": them[:20]}


def people(out, n=60) -> list[dict]:
    """The people of the last year: who writes, who is written to, and when it last happened. Machines and lists are left out."""
    if not any_(out):
        return []
    with store(out) as db:
        got = {r["addr"]: dict(r) for r in db.execute("SELECT addr, MAX(name) AS name, COUNT(*) AS got, MAX(at) AS last FROM msg WHERE mine=0 AND kind IN ('work','personal','normal') GROUP BY addr")}
        for r in db.execute("SELECT addr, COUNT(*) AS n, MAX(at) AS last FROM sent GROUP BY addr"):
            p = got.setdefault(r["addr"], {"addr": r["addr"], "name": "", "got": 0, "last": 0})
            p["sent"], p["wrote"] = r["n"], r["last"]
        names = {}
        for r in db.execute("SELECT too FROM msg WHERE mine=1 ORDER BY at DESC LIMIT 3000"):
            for name, a in json.loads(r[0]):
                if name:
                    names.setdefault(a, name)
    rows = [{"sent": 0, "wrote": 0, **p, "name": p["name"] or names.get(p["addr"], "")} for p in got.values()]
    return sorted(rows, key=lambda p: -(2 * p["sent"] + p["got"]))[:n]


def senders(out, n=30) -> list[dict]:
    """Lists and companies by how much they send. For the ones that are never opened, leaving the list is worth a thought."""
    if not any_(out):
        return []
    with store(out) as db:
        rows = [dict(r) for r in db.execute("SELECT addr, MAX(name) AS name, kind, COUNT(*) AS got, SUM(seen OR read) AS opened, MAX(at) AS last, MAX(id) AS id FROM msg WHERE mine=0 AND kind IN ('subscription','company') GROUP BY addr HAVING got>1 ORDER BY got DESC LIMIT ?", (n,))]
        for r in rows:
            h = json.loads(db.execute("SELECT head FROM msg WHERE id=?", (r.pop("id"),)).fetchone()[0] or "{}")
            m = re.search(r"<(https://[^>\s]+)>", h.get("list-unsubscribe") or "")
            r["leave"] = m[1] if m else ""
    return rows


def teach(out, i: int, kind: str, whole=False) -> None:
    """The reader sorts a sender. It holds for the mail that is here and for all that comes."""
    if kind not in sorter.KINDS and kind != "":
        raise ValueError("The request could not be read.")
    with LOCK, store(out) as db:
        r = db.execute("SELECT addr, acc FROM msg WHERE id=?", (i,)).fetchone()
        if not r:
            raise ValueError("This mail is no longer here.")
        d = state(out)
        base = sorter.site(r["addr"].rpartition("@")[2])
        k = "@" + base if whole and base not in sorter.FREE else r["addr"]
        if kind:
            d["rules"][k] = kind
        else:
            d["rules"].pop(r["addr"], None)
            d["rules"].pop("@" + base, None)
        _save(out, d)
        acc = next((a for a in d["accounts"] if a["id"] == r["acc"]), None)
        if acc:
            x = Reader(out, acc)
            x.db = db
            for m in db.execute("SELECT * FROM msg WHERE mine=0 AND kind!='code' AND " + ("addr LIKE ?" if k[0] == "@" else "addr=?"), ("%" + k.lstrip("@") if k[0] == "@" else k,)).fetchall():
                resort(x, m)


def resort(x: Reader, m) -> None:
    x.sort({"id": m["id"], "name": m["name"], "addr": m["addr"], "subj": m["subj"], "text": m["text"], "links": json.loads(m["links"]), "head": json.loads(m["head"]), "files": [dict(a) for a in x.db.execute("SELECT name, state FROM att WHERE msg=?", (m["id"],))], "marked": "Your mail service marks it as important" in m["why"], "answer": "It answers a mail of yours" in m["why"]}, m["at"])


def trust(out, addr: str, on=True) -> list[int]:
    """Files of this sender come by themselves from now on. Returns the ones that waited."""
    addr = addr.lower()
    with LOCK:
        d = state(out)
        d["trust"] = sorted({*d["trust"], addr} if on else {*d["trust"]} - {addr})
        _save(out, d)
        with store(out) as db:
            return [r[0] for r in db.execute("SELECT a.id, a.name, a.size FROM att a JOIN msg m ON m.id=a.msg WHERE m.addr=? AND a.state='ask'", (addr,)) if verdict(r[1], r[2], True, d["set"])[0] == "auto"] if on and any_(out) else []


def settle(out, i: int, st: str) -> dict | None:
    """A proposed reminder is taken or sent away."""
    with store(out) as db:
        r = db.execute("SELECT h.*, m.name AS who, m.subj FROM hint h JOIN msg m ON m.id=h.msg WHERE h.id=?", (i,)).fetchone()
        if r:
            db.execute("UPDATE hint SET state=? WHERE id=?", (st, i))
        return dict(r) if r else None


def when(h: dict) -> str:
    """When to remind: an hour before a meeting, the morning before a last day."""
    now = dt.datetime.now()
    if h["time"]:
        at = dt.datetime.fromisoformat(f"{h['day']}T{h['time']}") - dt.timedelta(hours=1)
    else:
        at = dt.datetime.fromisoformat(f"{h['day']}T09:00") - dt.timedelta(days=1)
        if at <= now:
            at = dt.datetime.fromisoformat(f"{h['day']}T09:00")
    if at <= now:
        at = now + dt.timedelta(minutes=10)
    return at.strftime("%Y-%m-%dT%H:%M")


def book(out, folder, i: int) -> str:
    """A mail as a text on the shelves, in the folder “From mail”."""
    from .spells import fresh, safe
    m = one(out, i)
    if m["kind"] in ("code", "doubt"):
        raise ValueError("Mail with codes, and mail that looks like a trap, does not go on the shelves.")
    who = m["name"] or m["addr"]
    p = fresh(Path(folder) / "From mail" / (safe(who)[:60] or "Someone"), (safe(m["subj"])[:90] or "Mail") + ".txt")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"{m['subj'] or 'Mail'}\n\n{who} <{m['addr']}>\n{dt.datetime.fromtimestamp(m['at']):%Y-%m-%d %H:%M}\n\n{m['text']}\n", encoding="utf-8")
    return p.name


def drop(out, i: int) -> None:
    with store(out) as db:
        _drop(db, [i])


# ---------- the round ----------
class Post:
    """Looks at every account from time to time, and tells what is new."""

    def __init__(self, out, tell, folder):
        self.out, self.tell, self.folder = Path(out), tell, folder
        self.wake, self.end, self.busy, self.at = threading.Event(), threading.Event(), "", [0, 0, ""]
        self.halt = False                       # the reader stopped this look: the next one comes at its time

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def now(self):
        for a in state(self.out)["accounts"]:
            if a.get("state") != "key" and not a.get("paused"):
                change(self.out, a["id"], last=0)
        self.wake.set()

    def _run(self):
        try:
            if any_(self.out):
                with store(self.out) as db:     # pictures that were refused for their ending alone, before 2.19 could tell them apart
                    db.execute("UPDATE att SET state='ask', why='You decide about every file.' WHERE state='bad' AND why='It is not what its name says.' AND " + "(" + " OR ".join("lower(name) LIKE ?" for _ in PICS) + ")", [f"%{x}" for x in sorted(PICS)])
            from . import handed
            handed.sorted_(self.out)
            n = single(self.out)
            if n:
                print(f"{n} double connections of a mailbox were removed", flush=True)
        except Exception as e:
            print(f"The mail accounts could not be looked at: {type(e).__name__}", flush=True)
        self.wake.wait(12)
        self.dates()
        self.signatures()                       # also when no account can be reached today
        while not self.end.is_set():
            try:
                self.round()
            except Exception as e:              # the mail must never stop the library
                print(f"The mail could not be read: {type(e).__name__}", flush=True)
            self.wake.wait(30)
            self.wake.clear()

    def round(self):
        s = state(self.out)
        for a in s["accounts"]:
            wait = s["set"]["every"] * 60 if a.get("state") == "ok" else 180
            if a.get("paused") or a.get("state") == "key" or time.time() - a.get("last", 0) < wait or self.end.is_set():
                continue
            self.look(a)

    def on(self, i: str) -> bool:
        return any(a["id"] == i and not a.get("paused") for a in state(self.out)["accounts"])

    def leave(self, i: str, forget: bool):
        """Disconnect: a look that is going on ends first, so that nothing is written after it."""
        change(self.out, i, paused=True)
        locker.put(self.out, "mail-" + i, "")
        for _ in range(150):
            if self.busy != i:
                break
            time.sleep(.2)
        remove(self.out, i, forget)

    def look(self, a: dict):
        self.busy, self.halt = a["id"], False
        first = not a.get("full")
        try:
            r = Reader(self.out, a, lambda n, t, k: setattr(self, "at", [n, t, k]), lambda: self.end.is_set() or self.halt or not self.on(a["id"]))
            new = r.run()
            if not self.on(a["id"]):            # paused or cut off in the middle
                return
            if self.halt:
                change(self.out, a["id"], last=int(time.time()))
                return
            change(self.out, a["id"], state="ok", said="", last=int(time.time()), ok=int(time.time()), full=True)
        except Refused as e:
            change(self.out, a["id"], state="key", said=str(e), last=int(time.time()))
            self.tell({"title": "A mail account needs a new key", "text": a["address"], "go": "mail/accounts", "kind": "mail"})
            return
        except Later as e:
            change(self.out, a["id"], state=str(e), said="", last=int(time.time()))
            return
        except Exception as e:                  # one odd mail must not make it try again without end
            print(f"The mail of one account could not be read: {type(e).__name__}", flush=True)
            change(self.out, a["id"], state="net", said="", last=int(time.time()))
            return
        finally:
            self.busy, self.at = "", [0, 0, ""]
        if new or first:
            from . import handed
            handed.sorted_(self.out)
        self.take()
        self.dates()
        self.signatures()
        if not first:
            self.news(new)

    def dates(self):
        from . import appoint
        try:
            appoint.look(self.out)
        except Exception as e:                  # the calendar must never stop the mail
            print(f"The days of the mails could not be read: {type(e).__name__}", flush=True)

    def signatures(self):
        from . import folk
        try:
            folk.from_mail(self.out, self.end.is_set)
        except Exception as e:                  # the address book must never stop the mail
            print(f"The signatures could not be read: {type(e).__name__}", flush=True)

    def take(self):
        """Files that come by themselves: safe kinds from people the reader writes to."""
        folder = self.folder()
        if not folder or not any_(self.out):
            return
        with store(self.out) as db:
            ids = [r[0] for r in db.execute("SELECT a.id FROM att a JOIN msg m ON m.id=a.msg WHERE a.state='auto' AND m.kind!='doubt' LIMIT 40")]
            db.execute("UPDATE att SET state='ask', why='The mail looks like a trap.' WHERE state='auto' AND msg IN (SELECT id FROM msg WHERE kind='doubt')")
        if ids:
            try:
                fetch(self.out, folder, ids)
            except (Refused, Later, ValueError) as e:
                print(f"Files of the mail wait: {type(e).__name__}", flush=True)

    def news(self, new: list[int]):
        s = state(self.out)["set"]
        if s["tell"] == "none" or not new:
            return
        h = dt.datetime.now().hour
        a, b = s["quiet"]
        if a != b and (a <= h < b if a < b else h >= a or h < b):
            return
        with store(self.out) as db:
            rows = [r for i in new if (r := db.execute("SELECT * FROM msg WHERE id=? AND seen=0 AND read=0", (i,)).fetchone()) and (r["big"] if s["tell"] == "big" else r["kind"] not in ("subscription", "doubt"))]
        if rows:
            r = rows[0]
            self.tell({"title": (r["name"] or r["addr"])[:60], "text": (r["subj"] or "")[:120] + (f", and {len(rows) - 1} more" if len(rows) > 1 else ""), "go": f"mail/{r['id']}" if len(rows) == 1 else "mail?see=big", "kind": "mail"})

    def about(self) -> dict:
        s = state(self.out)
        keys = locker.about(self.out)
        from . import handed
        return {"folder": str(self.folder() or ""), "handed": len(handed.groups(self.out)), "accounts": [{**{k: a.get(k) for k in ("id", "address", "host", "state", "said", "paused", "ok", "full")}, "key": ("mail-" + a["id"]) in keys, "keys": KEYS.get(a["host"], ""), "busy": self.busy == a["id"], "at": self.at if self.busy == a["id"] else None} for a in s["accounts"]], "past": [{"id": a["id"], "address": a["address"], "n": n} for a in s["past"] if (n := counted(self.out, a["id"]))], "set": s["set"], "trust": s["trust"], "rules": s["rules"]}
