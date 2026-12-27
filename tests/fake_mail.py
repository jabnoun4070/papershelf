"""A small mail server that speaks IMAP like Gmail does, for the tests: folders with French names, labels, threads. All people and texts are invented."""
import base64
import datetime as dt
import email
import email.policy
import re
import socketserver
import threading
import time
from email.message import EmailMessage

ALL, SENT = "[Gmail]/Tous les messages", "[Gmail]/Messages envoy&AOk-s"


def mail(sender, to, subject, text="", page="", files=(), head=None, ics="", inline=()):
    m = EmailMessage(policy=email.policy.SMTP.clone(cte_type="7bit"))
    m["From"], m["To"], m["Subject"] = sender, to, subject
    m["Message-ID"] = f"<{abs(hash((sender, subject, text)))}@example.org>"
    for k, v in (head or {}).items():
        if k in m:
            m.replace_header(k, v)
        else:
            m[k] = v
    if text:
        m.set_content(text)
    if page:
        (m.add_alternative if text else m.set_content)(page, subtype="html")
    if ics:
        m.add_alternative(ics, subtype="calendar")
    for name, data, kind in files:
        m.add_attachment(data, maintype=kind.split("/")[0], subtype=kind.split("/")[1], filename=name)
    for name, data, kind in inline:
        m.add_attachment(data, maintype=kind.split("/")[0], subtype=kind.split("/")[1], filename=name, disposition="inline", cid="<x@y>")
    return m.as_bytes()


def _q(v):
    return "NIL" if v is None else '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def structure(m):
    if m.is_multipart() and m.get_content_maintype() == "multipart":
        return "(" + "".join(structure(p) for p in m.get_payload()) + f" {_q(m.get_content_subtype().upper())} NIL NIL NIL NIL)"
    raw = m.get_payload()
    raw = raw if isinstance(raw, str) else "".join(x.as_string() for x in raw)
    # the names as they stand in the header, still coded
    args = {k: v for k, v in re.findall(r';\s*([\w*]+)="?([^";]+)"?', str(m.get("Content-Type", ""))) if k != "boundary"}
    disp = m.get("Content-Disposition")
    d = "NIL"
    if disp:
        da = re.findall(r';\s*([\w*]+)="?([^";\r\n]+)"?', disp)
        d = f"({_q(disp.split(';')[0].strip().upper())} " + ("(" + " ".join(f"{_q(k.upper())} {_q(v)}" for k, v in da) + ")" if da else "NIL") + ")"
    text = m.get_content_maintype() == "text"
    return "(" + " ".join([_q(m.get_content_maintype().upper()), _q(m.get_content_subtype().upper()), "(" + " ".join(f"{_q(k.upper())} {_q(v)}" for k, v in args.items()) + ")" if args else "NIL", _q(m.get("Content-ID")), "NIL", _q((m.get("Content-Transfer-Encoding") or "7bit").upper()), str(len(raw)), *([str(raw.count("\n"))] if text else []), "NIL", d, "NIL", "NIL"]) + ")"


def piece(m, part):
    for n in part.split("."):
        if m.is_multipart():
            m = m.get_payload()[int(n) - 1]
    return m.get_payload().replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii", "surrogateescape")


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True

    def __init__(self, key="abcdefghijklmnop"):
        super().__init__(("127.0.0.1", 0), Talk)
        self.key, self.boxes, self.seen, self.log, self.uid, self.say = key, {"INBOX": {}, SENT: {}, ALL: {}}, set(), [], 0, None
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def put(self, raw, box="INBOX", days=0.0, labels=(), thread=None):
        self.uid += 1
        x = {"raw": raw, "m": email.message_from_bytes(raw), "at": time.time() - days * 86400, "labels": labels, "thr": thread or 1000 + self.uid}
        self.boxes[box][self.uid] = self.boxes[ALL][self.uid] = x
        return self.uid


class Talk(socketserver.StreamRequestHandler):
    def out(self, b):
        self.wfile.write((b if isinstance(b, bytes) else b.encode()) + b"\r\n")

    def handle(self):
        s, box = self.server, {}
        self.out("* OK [CAPABILITY IMAP4rev1 X-GM-EXT-1] ready")
        while line := self.rfile.readline():
            tag, _, rest = line.decode("ascii", "replace").strip().partition(" ")
            s.log.append(re.sub(r"(LOGIN \S+).*", r"\1", rest))
            cmd = rest.split(" ")[0].upper()
            if cmd == "CAPABILITY":
                self.out("* CAPABILITY IMAP4rev1 X-GM-EXT-1")
            elif cmd == "LOGIN":
                if s.say or not rest.rstrip('"').endswith(s.key):
                    self.out(f"{tag} NO {s.say or '[AUTHENTICATIONFAILED] Invalid credentials (Failure)'}")
                    continue
            elif cmd == "LIST":
                for n, f in (("INBOX", "\\HasNoChildren"), ("[Gmail]", "\\HasChildren \\Noselect"), (SENT, "\\HasNoChildren \\Sent"), (ALL, "\\All \\HasNoChildren")):
                    self.out(f'* LIST ({f}) "/" "{n}"')
            elif cmd == "EXAMINE":
                box = s.boxes[re.search(r'"?([^"]+)"?$', rest.split(" ", 1)[1])[1]]
                self.out(f"* {len(box)} EXISTS")
                self.out("* OK [UIDVALIDITY 7] ok")
            elif cmd == "LOGOUT":
                self.out("* BYE")
                self.out(f"{tag} OK")
                return
            elif rest.upper().startswith("UID SEARCH"):
                q = rest[11:]
                if m := re.match(r"SINCE (\S+)", q):
                    since = dt.datetime.strptime(m[1], "%d-%b-%Y").timestamp()
                    got = [u for u, x in box.items() if x["at"] >= since]
                elif m := re.match(r"UID (\d+):\*", q):
                    got = [u for u in box if u >= int(m[1])] or [max(box, default=0)]
                else:
                    i = re.search(r"rfc822msgid:([^\"]+)", q)[1]
                    got = [u for u, x in box.items() if i in x["m"]["Message-ID"]]
                self.out("* SEARCH " + " ".join(map(str, got)))
            elif rest.upper().startswith("UID FETCH"):
                _, _, which, what = rest.split(" ", 3)
                want = set()
                for p in which.split(","):
                    a, _, b = p.partition(":")
                    want |= {u for u in box if int(a) <= u <= (max(box) if b == "*" else int(b or a))}
                for n, u in enumerate(sorted(want), 1):
                    x = box[u]
                    r = f"* {n} FETCH (UID {u}".encode()
                    if "FLAGS" in what:
                        r += b" FLAGS (" + (b"\\Seen" if u in s.seen else b"") + b")"
                    if "INTERNALDATE" in what:
                        r += f' INTERNALDATE "{dt.datetime.fromtimestamp(x["at"], dt.timezone.utc).strftime("%d-%b-%Y %H:%M:%S +0000")}" BODYSTRUCTURE {structure(x["m"])} X-GM-THRID {x["thr"]} X-GM-LABELS ({" ".join(_q(l) for l in x["labels"])})'.encode("ascii", "replace")
                        names = re.search(r"HEADER\.FIELDS \(([^)]*)\)", what)[1].split()
                        h = b"".join(l + b"\r\n" for l in re.split(rb"\r\n(?![ \t])", x["raw"].split(b"\r\n\r\n")[0]) if l.split(b":")[0].upper().decode() in names) + b"\r\n"
                        r += f" BODY[HEADER.FIELDS ({' '.join(names)})] {{{len(h)}}}\r\n".encode() + h
                    elif m := re.search(r"BODY\.PEEK\[([\d.]+)\](?:<0\.(\d+)>)?", what):
                        d = piece(x["m"], m[1])[:int(m[2]) if m[2] else None]
                        r += f" BODY[{m[1]}]{'<0>' if m[2] else ''} {{{len(d)}}}\r\n".encode() + d
                    self.out(r + b")")
            self.out(f"{tag} OK done")


def pdf(extra=b""):
    import io

    import pikepdf
    d = pikepdf.new()
    d.add_blank_page()
    if extra:
        d.Root.OpenAction = pikepdf.Dictionary(S=pikepdf.Name(extra.decode()), JS="app.alert(1)")
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
