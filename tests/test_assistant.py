"""Choosing what is read, templates, reminders, sharing, and what the spirit does by herself. All names and texts are invented."""
import datetime as dt
import json
import re
import threading
from pathlib import Path

import pytest

import papershelf
from papershelf import aide, choose, forms, letters, remind, share, spirit, write
from papershelf.library import build
from papershelf.server import make_server
from test_trust import ask

WEB = Path(papershelf.__file__).parent / "web"
NOW = dt.datetime(2026, 12, 27, 17, 0)          # a Sunday


# ---------- what a folder gives ----------
@pytest.fixture()
def desk(tmp_path):
    d = tmp_path / "Bureau"
    (d / "deep").mkdir(parents=True)
    for n, s in (("a.pdf", 900), ("b.docx", 500), ("deep/c.jpg", 700), ("film.mp4", 4000), ("song.mp3", 800), ("setup.exe", 600), ("big.zip", 5000), ("strange.qqq", 10)):
        (d / n).write_bytes(b"x" * s)
    (tmp_path / "out").mkdir()
    return d


def test_the_folder_is_counted_before_it_is_read(desk, tmp_path):
    r = choose.survey(desk, tmp_path / "out")
    kinds = {k["id"]: k for k in r["kinds"]}
    assert kinds["pdf"]["n"] == 1 and kinds["video"]["n"] == 1 and kinds["other"]["n"] == 1
    assert sum(k["n"] for k in r["kinds"]) == 8 and r["whole"]


def test_films_and_big_files_stay_out(desk, tmp_path):
    out = tmp_path / "out"
    choose.keep(out, desk, {"skip": ["video", "sound", "nonsense"], "ends": [".EXE", "zip"], "most": 4500})
    rule = choose.of(out, desk)
    assert rule == {"skip": ["video", "sound"], "ends": [".exe"], "most": 4500}
    found = {str(p): (p.stat().st_size, 0) for p in desk.rglob("*") if p.is_file()}
    assert {Path(p).name for p in choose.narrow(found, rule)} == {"a.pdf", "b.docx", "c.jpg", "strange.qqq"}
    choose.keep(out, desk, None)
    assert choose.of(out, desk) is None and choose.narrow(found, None) == found


def test_a_first_choice_leaves_the_heavy_things():
    r = choose.first()
    assert not choose.fits(r, "film.mkv", 10) and not choose.fits(r, "scan.pdf", 200_000_000) and choose.fits(r, "scan.pdf", 2_000_000)


def test_the_library_follows_the_choice(desk, tmp_path):
    from papershelf.library import look_all
    out = tmp_path / "lib"
    (desk / "a.pdf").unlink()
    (desk / "note.txt").write_text("The lamps of the harbour are lit at six. " * 20)
    build(desk, out, use_ocr=False, log=lambda *_: None)
    before = {Path(p).name for p in look_all(desk, [], out)}
    choose.keep(out, desk, {"skip": ["video", "sound", "programs", "archives", "other"]})
    after = {Path(p).name for p in look_all(desk, [], out)}
    assert "note.txt" in after and "film.mp4" in before and not after & {"film.mp4", "song.mp3", "setup.exe", "big.zip"}


# ---------- reminders ----------
@pytest.mark.parametrize("said,at,say", [
    ("remind me tomorrow at 9 to send the report", "2026-12-28T09:00", "send the report"),
    ("remind me on Friday at 10 to call the bank", "2027-01-01T10:00", "call the bank"),
    ("rappelle-moi demain à 14h30 d'imprimer l'examen", "2026-12-28T14:30", "imprimer l'examen"),
    ("remind me in 2 hours to eat", "2026-12-27T19:00", "eat"),
    ("ذكرني غدا على الساعة 9 بإرسال التقرير", "2026-12-28T09:00", "إرسال التقرير"),
])
def test_a_reminder_is_understood(said, at, say):
    r = remind.understand(said, NOW)
    assert r["at"] == at and say.lower() in r["say"].lower()


def test_a_reminder_without_a_time_asks_for_one():
    assert remind.understand("remind me to water the plants", NOW)["at"] == ""
    assert remind.understand("what is a reminder?", NOW) is None


def test_a_reminder_is_said_once_and_comes_back(tmp_path):
    r = remind.add(tmp_path, "Pay the rent", "2026-12-31T09:00", again="month")
    assert remind.due(tmp_path, dt.datetime(2026, 12, 31, 8, 59)) == []
    got = remind.due(tmp_path, dt.datetime(2026, 12, 31, 9, 0))
    assert [g["text"] for g in got] == ["Pay the rent"] and remind.due(tmp_path, dt.datetime(2026, 12, 31, 9, 1)) == []
    remind.done(tmp_path, r["id"])
    at = remind.load(tmp_path)["list"][0]["at"]
    assert at > "2026-12-31T09:00" and at.endswith("T09:00")
    remind.drop(tmp_path, r["id"])
    assert remind.load(tmp_path)["list"] == []


def test_the_end_of_a_month_stays_the_end():
    feb = remind._next(dt.datetime(2027, 1, 31, 9), "month", 31)
    assert feb == dt.datetime(2027, 2, 28, 9) and remind._next(feb, "month", 31) == dt.datetime(2027, 3, 31, 9)


def test_reminders_can_be_switched_off(tmp_path):
    remind.add(tmp_path, "x", "2026-01-01T09:00")
    remind.settings(tmp_path, {"on": False})
    assert remind.due(tmp_path, NOW) == []


def test_a_notification_speaks_the_language_of_the_pages(tmp_path):
    r = {"title": "A date in your files", "text": "Lease: in 5 days, and 2 more"}
    assert remind.said(r, "fr") == {"title": "Une date dans vos fichiers", "text": "Lease : dans 5 jours, et 2 autres"}
    assert remind.said(r, "en") is r
    (tmp_path / "look.json").write_text('{"lang": "ar"}')
    assert remind.tongue(tmp_path) == "ar"


# ---------- templates ----------
def test_every_template_can_be_filled(tmp_path):
    (tmp_path / "data").mkdir()
    all_ = letters.shipped()
    assert len(all_) >= 30 and {t["lang"] for t in all_} == {"fr", "en", "ar"} and len({t["id"] for t in all_}) == len(all_)
    for t in all_:
        r = letters.show(tmp_path, {"id": t["id"]})
        assert r["fields"] and "{{" not in r["page"], t["id"]


def test_the_details_come_by_themselves(tmp_path):
    (tmp_path / "data").mkdir()
    forms.keep(tmp_path, {"name": "Noor Selmi", "institution": "Institut de la Lampe"})
    r = letters.show(tmp_path, {"id": "fr-recommandation"})
    assert "Noor Selmi" in r["page"] and any(f["value"] == "Noor Selmi" for f in r["fields"])


def test_an_invoice_counts_right(tmp_path):
    (tmp_path / "data").mkdir()
    b = {"rows": [{"what": "Miroir", "n": "2", "price": "245,500"}, {"what": "Pose", "n": 1, "price": 60}], "tax": 19, "stamp": 1, "cur": "DT"}
    r = letters.show(tmp_path, {"id": "fr-facture", "values": {"Lignes": b}})
    text = re.sub(r"<[^>]+>|\s+", " ", r["page"]).replace("\u202f", " ").replace("\xa0", " ")
    assert "551,000" in text and "104,690" in text and "656,690" in text
    assert "six cent cinquante-six dinars et six cent quatre-vingt-dix millimes" in text


@pytest.mark.parametrize("n,w", [(21, "vingt et un"), (71, "soixante et onze"), (80, "quatre-vingts"), (81, "quatre-vingt-un"), (200, "deux cents"), (1999, "mille neuf cent quatre-vingt-dix-neuf")])
def test_numbers_in_french_words(n, w):
    assert letters.spelled(n) == w


def test_own_templates_are_kept_and_dropped(tmp_path):
    (tmp_path / "data").mkdir()
    t = letters.keep(tmp_path, {"title": "Mot aux parents", "body": "Bonjour {{Nom}},\n\nLa sortie est le {{Jour|date}}.", "lang": "fr"})
    r = letters.show(tmp_path, {"id": t["id"], "values": {"Nom": "Sami", "Jour": "2027-02-03"}})
    assert "Bonjour Sami" in r["page"] and "3 février 2027" in r["page"] and r["mine"]
    letters.drop(tmp_path, t["id"])
    with pytest.raises(ValueError):
        letters.get(tmp_path, t["id"])


def test_a_typed_value_is_text_and_never_a_page(tmp_path):
    (tmp_path / "data").mkdir()
    r = letters.show(tmp_path, {"body": "Dear {{Name}},", "lang": "en", "values": {"Name": "<img src=x onerror=alert(1)>"}})
    assert "<img" not in r["page"]


def test_letters_become_files(tmp_path):
    (tmp_path / "data").mkdir()
    d = letters.doc(letters.get(tmp_path, "ar-matlab"), {})
    lost = write.docx(d, tmp_path / "a.docx")
    write._printed(d, tmp_path / "a.pdf")
    assert (tmp_path / "a.docx").stat().st_size > 2000 and (tmp_path / "a.pdf").read_bytes().startswith(b"%PDF") and isinstance(lost, (list, dict, set, type(None)))


# ---------- the spirit ----------
@pytest.mark.parametrize("said,want", [
    ("What do I have to do?", {"act": "brief"}), ("quoi de neuf ?", {"act": "brief"}), ("what can you do?", {"act": "tour"}),
    ("I do not remember the name of a file", {"act": "recall"}), ("je ne me souviens plus du nom", {"act": "recall"}),
    ("do I have the lease on my pc?", {"act": "have", "text": "lease"}), ("convert Lamps to word", {"act": "convert", "to": "docx", "which": "lamps"}),
    ("send my electricity bill by whatsapp", {"act": "share", "how": "whatsapp", "which": "electricity bill"}), ("send this to my phone", {"act": "share", "how": "phone", "which": ""}),
    ("write a letter of recommendation", {"act": "template", "id": "en-recommendation"}), ("fais une facture", {"act": "template", "id": "fr-facture"}),
    ("which version is this?", {"act": "go", "to": "about"}), ("quelle version ?", {"act": "go", "to": "about"}),
    ("find my last invoices", None), ("how much did I pay this year?", None),
])
def test_wishes(said, want):
    got = aide.understand(said, spirit._flat(said), "")
    assert got == want


def test_what_is_sent_away_stays_away(tmp_path):
    (tmp_path / "data").mkdir()
    remind.add(tmp_path, "Send the marks", "2026-01-05T09:00")
    b = aide.brief(tmp_path)
    assert b["rows"][0]["say"].count("Send the marks") == 1
    tips = [r for r in b["rows"] if r["kind"] == "tip"]
    assert len(tips) <= 1
    for t in tips:
        aide.away(tmp_path, t["key"], 0)
        assert t["key"] not in [r["key"] for r in aide.brief(tmp_path)["rows"]]


def test_the_first_page_is_shown_once(tmp_path):
    assert not aide._load(tmp_path)["set"].get("read")
    aide.settings(tmp_path, {"read": True})
    aide.forget(tmp_path)
    assert aide._load(tmp_path)["set"]["read"]


# ---------- through the server ----------
@pytest.fixture(scope="module")
def house(tmp_path_factory):
    root = tmp_path_factory.mktemp("house")
    (root / "files").mkdir()
    (root / "files" / "lease of the lamp shop.txt").write_text("Lease of the lamp shop. The rent is 400 dinars and the lease ends on 3 March 2027. " * 12)
    build(root / "files", root / "library", use_ocr=False, log=lambda *_: None)
    srv = make_server(root / "library", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv, root / "library"
    srv.shutdown()
    srv.server_close()


def post(srv, path, **d):
    code, body, _ = ask(srv, path, "POST", json.dumps(d))
    return code, json.loads(body)


def test_the_pages_of_the_assistant_answer(house):
    srv, out = house
    for p in ("/api/aide", "/api/reminders", "/api/templates"):
        assert ask(srv, p)[0] == 200, p
    assert post(srv, "/api/reminders", do="add", say="Call", at="2030-01-01T10:00")[0] == 200
    assert post(srv, "/api/reminders", do="add", say="Call", at="yesterday")[0] == 400
    code, r = post(srv, "/api/reminders", do="read", text="tomorrow at 9 send it")
    assert code == 200 and r["at"].endswith("T09:00")
    code, r = post(srv, "/api/templates", do="show", id="en-invoice")
    assert code == 200 and r["fields"]


def test_sharing_only_what_is_in_the_library(house):
    srv, out = house
    code, r = post(srv, "/api/share", paths=["/etc/passwd"], how="copy")
    assert code == 400
    code, r = post(srv, "/api/share", books=["nothing"], how="copy")
    assert code == 400
    assert post(srv, "/api/share", how="phone", books=[])[0] == 400


def test_sharing_says_what_is_left_to_do(tmp_path, monkeypatch):
    f = tmp_path / "a.pdf"
    f.write_bytes(b"x")
    opened = []
    monkeypatch.setattr(share, "clip", lambda p: True)
    monkeypatch.setattr(share, "_open", opened.append)
    assert "Ctrl+V" in share.give([f], "mail", "Lamps & tides")["say"] and opened == ["mailto:?subject=Lamps%20%26%20tides"]
    monkeypatch.setattr(share, "clip", lambda p: False)
    assert "Drag" in share.give([f], "whatsapp", "x")["say"]
    with pytest.raises(ValueError):
        share.give([f], "copy", "x")


# ---------- the law ----------
def test_the_legal_pages_are_the_same_everywhere():
    root = WEB.parent.parent
    for n in ("TERMS", "PRIVACY", "NOTICE"):
        assert (root / f"{n}.md").read_text(encoding="utf-8") == (WEB / "legal" / f"{n}.txt").read_text(encoding="utf-8"), n
    assert (root / "CHANGELOG.md").read_text(encoding="utf-8") == (WEB / "legal" / "CHANGES.txt").read_text(encoding="utf-8")
    assert f'VERSION = "{papershelf.__version__}"' in (WEB / "about.js").read_text(encoding="utf-8")
    assert (root / "LICENSE").read_text() == (WEB / "legal" / "LICENSE.txt").read_text()


def test_every_part_of_others_brings_its_licence():
    note = (WEB / "legal" / "NOTICE.txt").read_text(encoding="utf-8")
    for p in re.findall(r"`(papershelf/[^`]+)`", note):
        assert (WEB.parent.parent / p).exists(), p
    assert not any("gsap" in p.read_text(encoding="utf-8", errors="ignore").lower() for p in [*WEB.glob("*.js"), *WEB.glob("*.html")])
