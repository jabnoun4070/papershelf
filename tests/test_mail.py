"""The mail hub, against a small mail server that behaves like Gmail. All people and texts are invented."""
import datetime as dt
import imaplib
import io
import json
import re
import threading
import time
import zipfile

import pytest
from fake_mail import ALL, PNG, SENT, Server, mail, pdf

from papershelf import aide, locker, post, remind, sorter, spirit, vault

KEY, ME = "abcd efgh ijkl mnop", "Nora Vale <nora@gmail.com>"
ADA, SHOP = "Ada Fern <ada@fern-lab.org>", "Shop <news@shop.example>"


@pytest.fixture
def box(tmp_path, monkeypatch):
    s = Server()
    monkeypatch.setattr(post, "_connect", lambda h, p: imaplib.IMAP4("127.0.0.1", s.server_address[1], timeout=10))
    s.out, s.folder, s.told = tmp_path / "lib", tmp_path / "files", []
    s.out.mkdir()
    s.folder.mkdir()
    s.post = post.Post(s.out, s.told.append, lambda: s.folder)
    s.look = lambda i=0: s.post.look(post.state(s.out)["accounts"][i])
    s.join = lambda: (post.add(s.out, "nora@gmail.com", KEY), s.look())
    s.mail = lambda subj: next(m for m in post.listing(s.out, n=200)["rows"] if m["subj"] == subj)
    s.full = lambda subj: post.one(s.out, s.mail(subj)["id"])
    s.took = lambda: sorted(p.relative_to(s.folder).as_posix() for p in s.folder.rglob("*") if p.is_file())
    monkeypatch.setitem(post.FIRST, "quiet", [0, 0])
    yield s
    s.shutdown()


def test_key_is_tried_and_locked_away(box):
    with pytest.raises(ValueError, match="not an app password"):
        post.add(box.out, "nora@gmail.com", "MyRealPassword1")
    assert not box.log                          # a normal password never leaves the computer
    with pytest.raises(ValueError, match="does not accept"):
        post.add(box.out, "nora@gmail.com", "z" * 16)
    assert not post.state(box.out)["accounts"]
    for bad in ("nora", "a@b", "x y@z.org"):
        with pytest.raises(ValueError):
            post.add(box.out, bad, KEY)
    with pytest.raises(ValueError, match="Outlook"):
        post.add(box.out, "n@outlook.com", KEY)
    a = post.add(box.out, "nora@gmail.com", KEY)
    assert a["state"] == "ok" and "abcdefgh" not in (box.out / "mail.json").read_text()
    assert "abcdefgh" not in json.dumps(box.post.about())
    assert "mail.json" in vault.FILES and "keys.json" not in vault.FILES


def test_only_reads(box):
    box.put(mail(ADA, ME, "Hello", "Is it fine?", files=[("a.pdf", pdf(), "application/pdf")]))
    box.join()
    box.put(mail(ADA, ME, "Again", "Is it fine?", files=[("b.pdf", pdf(), "application/pdf")]))
    box.look()
    post.fetch(box.out, box.folder, [f["id"] for f in post.files(box.out)], own=True)
    assert {x.split(" ")[0] for x in box.log} <= {"CAPABILITY", "LOGIN", "LIST", "EXAMINE", "UID", "LOGOUT", "NOOP"}
    assert not [x for x in box.log if re.search(r"STORE|SELECT|COPY|MOVE|EXPUNGE|APPEND|BODY\[", x)]
    assert not box.seen


def test_sorting(box):
    box.put(mail(ME, ADA, "Lamps", "Could you send me the plan?"), SENT, days=9)
    box.put(mail(ADA, ME, "The plan", "Please confirm before the meeting."))
    box.put(mail(SHOP, ME, "Half price", page="<p>Big sale</p><div style='display:none'>secret words</div>", head={"List-Unsubscribe": "<https://shop.example/leave>"}))
    box.put(mail("Harbour Bank <info@harbour-bank.example>", ME, "Your bank statement", "Your statement and balance are ready."))
    box.put(mail("Desk <no-reply@desk.example>", ME, "Your verification code is 482913", "Your verification code is 482913."))
    box.put(mail("PayPal <help@pay-check.example>", ME, "Account suspended", page="<p>Verify your password now.</p><a href='http://198.51.100.7/x'>https://www.paypal.com</a>", files=[("a.pdf", pdf(), "application/pdf")]))
    box.join()
    kind = {m["subj"]: m["kind"] for m in post.listing(box.out)["rows"]}
    assert kind["The plan"] in ("work", "personal") and box.mail("The plan")["big"]
    assert kind["Half price"] == "subscription" and kind["Your bank statement"] == "bank" and kind["Account suspended"] == "doubt"
    assert kind["Your verification code is ••••••"] == "code"
    db = b"".join(f.read_bytes() for f in (box.out / "mail").glob("mail.db*"))
    assert b"482913" not in db                  # the code is not even in the store
    m = box.full("Account suspended")
    assert m["links"] == [] and m["blocked"] == 1 and len(m["why"]) > 1 and m["att"][0]["state"] == "ask"
    assert "secret words" not in box.full("Half price")["text"]
    for s in ("Your verification code is ••••••", "Account suspended"):
        with pytest.raises(ValueError):
            post.book(box.out, box.folder, box.mail(s)["id"])


def test_notices_of_a_machine_take_one_line(box):
    git = "GitHub <notifications@github.example>"
    for n, c in enumerate(("90ef0f7", "90ef0f7", "7f6b1e0")):
        box.put(mail(git, ME, f"[ada/lamps] Run failed: tests - main ({c})", "All jobs have failed.", head={"List-Id": "<lamps.ada.github.example>"}), days=n / 10)
    for w in ("one", "two"):
        box.put(mail(ADA, ME, "The plan", w))
    box.join()
    rows = post.listing(box.out)["rows"]
    top = next(r for r in rows if "Run failed" in r["subj"])
    assert top["kind"] == "alert" and not top["big"] and "90ef0f7" in top["subj"] and len(top["again"]) == 2
    assert len(rows) == 3, "two letters of a person stay two"
    assert [len(r.get("again", [])) for r in post.listing(box.out, addr="notifications@github.example")["rows"]] == [1, 0], "all of one sender: only what came twice"
    a, b = [{"id": i, "addr": "a@b.example", "kind": "personal", "subj": "Hi", "at": 5} for i in (1, 2)]
    assert [r["id"] for r in post.fold([a, b], ["<m1>", "<m1>"])] == [1], "the same letter in two mailboxes"


def test_mail_read_before_is_sorted_again_once(box):
    box.put(mail("GitHub <notifications@github.example>", ME, "Run failed: tests", "x", head={"List-Id": "<l.example>"}))
    box.join()
    with post.store(box.out) as db:
        db.execute("UPDATE msg SET kind='subscription'")
        db.execute("PRAGMA user_version=0")
    box.look()
    assert box.mail("Run failed: tests")["kind"] == "alert"


def test_teaching_holds_for_what_comes(box):
    box.put(mail(SHOP, ME, "One", "Sale"), days=1)
    box.join()
    post.teach(box.out, box.mail("One")["id"], "personal")
    assert box.mail("One")["kind"] == "personal"
    box.put(mail(SHOP, ME, "Two", "Sale"))
    box.look()
    assert box.mail("Two")["kind"] == "personal"
    with pytest.raises(ValueError):
        post.teach(box.out, box.mail("One")["id"], "nonsense")


def test_files_come_only_when_safe(box):
    box.put(mail(ME, ADA, "Lamps", "Hello"), SENT, days=9)
    box.put(mail(ADA, ME, "Old", "x", files=[("old.pdf", pdf(), "application/pdf")]), days=3)
    box.join()
    assert box.took() == [] and [f["state"] for f in post.files(box.out)] == ["ask"]     # what came before waits
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("run.exe", "MZ")
    macro = io.BytesIO()
    with zipfile.ZipFile(macro, "w") as f:
        f.writestr("word/vbaProject.bin", "x")
    box.put(mail(ADA, ME, "New", "x", files=[("plan.pdf", pdf(), "application/pdf"), ("trap.pdf", pdf(b"/JavaScript"), "application/pdf"), ("tool.exe", b"MZ", "application/octet-stream"), ("pack.zip", z.getvalue(), "application/zip"), ("note.docx", macro.getvalue(), "application/octet-stream"), ("fake.pdf", b"MZ program", "application/pdf"), ("photo.jpg.pdf", pdf(), "application/pdf")]))
    box.put(mail("Stranger <x@else.example>", ME, "Hi", "x", files=[("hi.pdf", pdf() + b"\n% another one\n", "application/pdf")]))
    box.look()
    assert box.took() == ["From mail/Ada Fern/plan.pdf"]
    st = {f["name"]: f["state"] for s in ("New", "Hi") for f in box.full(s)["att"]}
    assert st == {"plan.pdf": "here", "trap.pdf": "bad", "tool.exe": "never", "pack.zip": "ask", "note.docx": "bad", "fake.pdf": "bad", "photo.jpg.pdf": "ask", "hi.pdf": "ask"}
    ids = {f["name"]: f["id"] for s in ("New", "Hi") for f in box.full(s)["att"]}
    post.fetch(box.out, box.folder, [ids["tool.exe"], ids["pack.zip"], ids["hi.pdf"], ids["trap.pdf"]], own=True)
    assert "From mail/Stranger/hi.pdf" in box.took() and len(box.took()) == 2                 # a program is refused even on request
    assert not list((box.out / "mail" / "hold").iterdir())


def test_borrowed_address_is_no_friend(box):
    box.put(mail(ME, ADA, "Lamps", "Hello"), SENT, days=9)
    box.join()
    box.put(mail(ADA, ME, "Look", "x", files=[("plan.pdf", pdf(), "application/pdf")], head={"Authentication-Results": "mx.example; spf=fail; dmarc=fail"}))
    box.look()
    assert box.took() == []


def test_what_the_scanner_says():
    assert post._scanned(0, b"found no threats.") is True and post._scanned(2, b"Scanning a.pdf found 1 threats.") is False
    assert post._scanned(2, b"") is False and post._scanned(2, b"found 1 threats. Failed with hr = 0x80508023") is False      # in doubt: a virus
    assert post._scanned(2, b"CmdTool: Failed with hr = 0x800106ba. Check the log") is None and post._scanned(1, b"") is None


def test_trust_and_names_with_tricks(box):
    box.join()
    box.put(mail("Sami <sami@else.example>", ME, "One", "x", files=[("../../evil.pdf", pdf(), "application/pdf"), ("a\u202efdp.exe", b"MZ", "application/pdf")]))
    box.look()
    ids = post.trust(box.out, "sami@else.example")
    assert len(ids) == 1
    post.fetch(box.out, box.folder, ids)
    got = box.took()
    assert len(got) == 1 and got[0].startswith("From mail/Sami/") and ".." not in got[0], box.full("One")
    assert "never" in [f["state"] for f in box.full("One")["att"]]


def test_names_that_windows_keeps():
    from papershelf.spells import safe
    assert safe("con") == "_con" and safe("COM1.pdf") == "_COM1.pdf" and safe("contract") == "contract"


def test_small_pictures_and_calendar(box):
    day = dt.date.today() + dt.timedelta(5)
    ics = f"BEGIN:VCALENDAR\r\nMETHOD:REQUEST\r\nBEGIN:VEVENT\r\nDTSTART:{day:%Y%m%d}T140000\r\nSUMMARY:Lamp meeting\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    box.put(mail(ADA, ME, "Invitation", "Come", ics=ics, inline=[("logo.png", PNG, "image/png")]))
    box.join()
    assert box.full("Invitation")["att"] == []
    h = post.hints(box.out)
    assert [(x["say"], x["day"], x["time"], x["meet"]) for x in h] == [("Lamp meeting", day.isoformat(), "14:00", 1)]
    assert post.when(h[0]) == f"{day}T13:00"
    post.settle(box.out, h[0]["id"], "left")
    assert post.hints(box.out) == []


def test_days():
    at = dt.datetime(2026, 12, 21, 10).timestamp()      # a Monday
    one = lambda t: [(d["day"], d["time"]) for d in sorter.days("", t, at)]
    assert one("Please send it by Friday.") == [("2026-12-25", "")]
    assert one("Merci de répondre avant le 15/01/2027.") == [("2027-01-15", "")]
    assert one("La réunion aura lieu le 12 janvier 2027 à 14h30.") == [("2027-01-12", "14:30")]
    assert one("هل يناسبك أن نلتقي يوم 05/01/2027؟") == [("2027-01-05", "")]
    assert one("The meeting was on 12 January 2024.") == [] and one("It rained on 25 December 2026.") == []


def test_who_waits(box):
    box.put(mail(ME, ADA, "First", "Hello"), SENT, days=12, thread=5)
    box.put(mail(ADA, ME, "Question", "Could you send me the list?"), days=3, thread=6)
    box.put(mail(ADA, ME, "Done one", "Could you call me?"), days=4, thread=7)
    box.put(mail(ME, "Omar <omar@else.example>", "Keys", "Do you have the keys?"), SENT, days=7, thread=8)
    box.join()
    w = post.waiting(box.out)
    assert [m["subj"] for m in w["me"]] == ["Question", "Done one"] and [m["subj"] for m in w["them"]] == ["Keys"]
    box.put(mail(ME, ADA, "Re", "Yes"), SENT, thread=6)
    box.put(mail("Omar <omar@else.example>", ME, "Re: Keys", "Yes"), thread=99)
    box.look()
    assert post.waiting(box.out) == {"me": [], "them": []}


def test_read_archived_and_deleted_over_there(box):
    a, b, c = (box.put(mail(ADA, ME, s, "x"), days=1) for s in ("Read", "Archived", "Deleted"))
    box.join()
    box.seen.add(a)
    del box.boxes["INBOX"][b], box.boxes["INBOX"][c], box.boxes[ALL][c]
    box.look()
    assert [(m["subj"], m["seen"]) for m in post.listing(box.out)["rows"]] == [("Read", 1)]
    assert {m["subj"] for m in post.listing(box.out, q="ada")["rows"]} == {"Read", "Archived"}


def test_key_that_stops_working(box):
    box.join()
    box.key = "q" * 16
    box.look()
    a = post.state(box.out)["accounts"][0]
    assert a["state"] == "key" and [t["go"] for t in box.told] == ["mail/accounts"]
    said = remind.said(box.told[0], "fr")
    assert said["title"] != box.told[0]["title"]
    n = len(box.log)
    box.post.round()
    assert len(box.log) == n                    # a dead key is not tried again and again
    assert any(r["key"].startswith("key-") for r in aide._mail(box.out))
    post.add(box.out, "nora@gmail.com", "q" * 16)
    assert len(post.state(box.out)["accounts"]) == 1 and post.state(box.out)["accounts"][0]["state"] == "ok"


def test_no_internet_is_not_a_bad_key(box, monkeypatch):
    box.join()
    monkeypatch.setattr(post, "_connect", lambda h, p: (_ for _ in ()).throw(OSError("down")))
    box.look()
    assert post.state(box.out)["accounts"][0]["state"] == "net" and not box.told


def test_two_accounts_and_leaving(box):
    box.put(mail(ADA, ME, "Hello", "x"))
    box.join()
    post.add(box.out, "second@gmail.com", KEY)
    box.look(1)
    first, second = post.state(box.out)["accounts"]
    rows = post.listing(box.out)["rows"]
    assert len(rows) == 1 and len(rows[0]["again"]) == 1, "the same letter in both, on one line"
    assert len(post.listing(box.out, acc=second["id"])["rows"]) == 1
    box.post.leave(second["id"], forget=True)
    assert locker.get(box.out, "mail-" + second["id"]) in ("", None) and len(post.listing(box.out)["rows"]) == 1
    box.post.leave(first["id"], forget=False)
    assert box.post.about()["past"][0]["n"] == 1 and not box.post.about()["accounts"]
    box.join()                                  # it comes back without a second copy of its mail
    assert len(post.listing(box.out)["rows"]) == 1 and not box.post.about()["past"]
    box.post.leave(first["id"], forget=True)
    assert b"Hello" not in b"".join(f.read_bytes() for f in (box.out / "mail").glob("mail.db*"))


def test_news_once_and_quiet(box):
    box.put(mail(ME, ADA, "Lamps", "Hello"), SENT, days=9)
    box.put(mail(ADA, ME, "Before", "Can you come?"), days=1)
    box.join()
    assert not box.told                         # the first look is silent
    box.put(mail(ADA, ME, "After", "Can you come?"))
    box.put(mail(SHOP, ME, "Sale", "x", head={"List-Unsubscribe": "<https://shop.example/l>"}))
    box.look()
    box.look()
    assert [t["title"] for t in box.told] == ["Ada Fern"]
    post.settings(box.out, {"tell": "none", "every": 7, "days": "x"})
    assert post.state(box.out)["set"]["tell"] == "none" and post.state(box.out)["set"]["every"] == post.FIRST["every"]


def test_longer_past_brings_no_copies(box):
    box.put(mail(ADA, ME, "Old", "x"), days=60)
    box.put(mail(ADA, ME, "New", "x"), days=1)
    post.settings(box.out, {"days": 30})
    box.join()
    assert [m["subj"] for m in post.listing(box.out)["rows"]] == ["New"]
    post.settings(box.out, {"days": 90})
    box.look()
    assert [m["subj"] for m in post.listing(box.out)["rows"]] == ["New", "Old"]


def test_many_mails_and_people(box):
    for i in range(130):
        box.put(mail(f"P{i % 7} <p{i % 7}@else.example>", ME, f"Mail {i}", f"Words {i}"), days=i / 10)
    t = time.time()
    box.join()
    assert time.time() - t < 20 and len(post.listing(box.out, n=200)["rows"]) == 130
    a = post.listing(box.out)
    b = post.listing(box.out, before=a["rows"][-1]["at"])
    assert a["more"] and not {m["id"] for m in a["rows"]} & {m["id"] for m in b["rows"]}
    assert len(post.people(box.out)) == 7


def test_server(box):
    import urllib.error
    import urllib.request

    from papershelf.server import make_server
    from papershelf.watch import Watcher
    (box.out / "data").mkdir()
    (box.out / "data" / "library.js").write_text('window.LIBRARY={"papers": []};')
    vault.save(box.out / "source.json", {"folder": str(box.folder), "settings": {}})
    srv = make_server(box.out, 0, watcher=Watcher(box.out))
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def ask(d=None):
        r = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/mail", json.dumps(d).encode() if d else None, {"Content-Type": "application/json"})
        try:
            return json.load(urllib.request.urlopen(r))
        except urllib.error.HTTPError as e:
            return json.loads(e.read())
    assert ask()["accounts"] == []
    assert "app password" in ask({"do": "add", "address": "nora@gmail.com", "key": "Secret12"})["error"]
    day = dt.date.today() + dt.timedelta(20)
    box.put(mail(ADA, ME, "The plan", f"Please answer before {day:%d/%m/%Y}.", files=[("p.pdf", pdf(), "application/pdf")]))
    i = ask({"do": "add", "address": "nora@gmail.com", "key": KEY})["added"]
    srv.post.round()
    r = ask({"do": "list"})
    assert len(r["rows"]) == 1 and r["wait"] == 1 and r["todo"] == 1
    m = ask({"do": "one", "id": r["rows"][0]["id"]})
    assert m["web"].startswith("https://mail.google.com/")
    got = ask({"do": "hint", "id": m["hints"][0]["id"], "yes": True})["reminder"]
    assert got["at"].startswith((day - dt.timedelta(1)).isoformat()) and "Ada Fern" in got["say"]
    assert ask({"do": "take", "ids": [m["att"][0]["id"]]})["work"]
    for _ in range(50):
        if box.took():
            break
        time.sleep(.1)
    assert box.took() == ["From mail/Ada Fern/p.pdf"]
    assert ask({"do": "book", "id": m["id"]})["file"] == "The plan.txt"
    for bad in ({"do": "one"}, {"do": "one", "id": 999}, {"do": "nothing"}, {"do": "teach", "id": m["id"], "kind": "zzz"}, {"do": "take", "ids": "x"}):
        assert ask(bad).get("error"), bad
    assert ask({"do": "remove", "id": i, "forget": True})["accounts"] == []
    srv.shutdown()


def test_warqa_understands():
    for t in ("any new mail?", "do i have new mail", "ai-je des nouveaux mails ?", "هل عندي رسائل؟"):
        assert aide.understand(t, spirit._flat(t), "") == {"act": "go", "to": "mail"}, t
    assert aide.understand("who waits for my answer", "who waits for my answer", "")["to"] == "mail/todo"
    assert aide.understand("show me the mails from Ada", "show me the mails from ada", "")["to"].startswith("mail?q=ada")


def test_a_mailbox_is_connected_once(box):
    files = [("plan.pdf", pdf(), "application/pdf")]
    box.put(mail(ADA, ME, "The plan", "x", files=files))
    box.join()
    first = post.state(box.out)["accounts"][0]
    post.add(box.out, first["address"].upper(), KEY)
    assert [a["id"] for a in post.state(box.out)["accounts"]] == [first["id"]]
    assert post.same_box("No.Ra.Vale+x@GMAIL.com") == post.same_box("noravale@googlemail.com") != post.same_box("no.ra@example.org") != post.same_box("nora@example.org")
    d = post.state(box.out)                     # what an earlier version could leave behind
    d["accounts"] += [{**first, "id": "aaaa1111", "full": False}, {**first, "id": "bbbb2222", "state": "net"}]
    post._save(box.out, d)
    assert post.single(box.out) == 2 and [a["id"] for a in post.state(box.out)["accounts"]] == [first["id"]]
    assert len(post.listing(box.out)["rows"]) == 1 and post.single(box.out) == 0


def test_two_clicks_connect_once(box):
    import threading
    t = [threading.Thread(target=post.add, args=(box.out, "nora.vale@gmail.com", KEY)) for _ in range(3)]
    [x.start() for x in t]
    [x.join() for x in t]
    assert len(post.state(box.out)["accounts"]) == 1


def test_the_same_file_comes_once(box):
    f = [("plan.pdf", pdf(), "application/pdf")]
    box.put(mail(ADA, ME, "The plan", "x", files=f))
    box.put(mail(ADA, ME, "The plan again", "y", files=[("plan copy.pdf", f[0][1], "application/pdf")]))
    box.join()
    ids = [r["id"] for r in post.files(box.out)]
    post.fetch(box.out, box.folder, ids, own=True)
    assert len([p for p in (box.folder / "From mail").rglob("*.pdf")]) == 1
    assert {r["state"] for r in post.files(box.out)} == {"here"}
