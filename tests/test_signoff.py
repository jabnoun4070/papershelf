"""Who signed a letter; work that was handed in; proposals; pictures with a wrong ending. Every person, school and text here is invented."""
import datetime as dt
import json

import numpy as np
import pytest
from fake_mail import PNG, SENT, mail
from PIL import Image, ImageDraw, ImageFont
from test_mail import ADA, ME, box  # noqa: F401  (a fixture)

from papershelf import aide, bonds, handed, post, press, suggest
from papershelf import folk as F
from papershelf import signoff as S

L = lambda t, y, x=500, w=300, h=40, sure=.95: [t, sure, x, y, h, w]


# ---------- signatures ----------
def test_a_post_and_the_name_under_it():
    assert S.pairs([L("المستير في 2030/10/08", 100), L("المدير", 200, w=90), L("الأستاذ نادر قرمود", 270)]) == [{"name": "نادر قرمود", "title": "الأستاذ", "sure": .95, "post": "المدير"}]
    got = S.pairs([L("Université de Belle Rive", 100), L("Faculté des Toits", 145), L("Département d'Ardoise", 190), L("Le directeur", 235, w=120), L("Pr : Selma FERCH", 285), L("Fait à Belle Rive, le 25/04/2030", 20)])
    assert got[0]["name"] == "Selma FERCH" and got[0]["post"] == "Le directeur" and got[0]["org"] == "Faculté des Toits" and got[0]["unit"] == "Département d'Ardoise"


def test_signed_for_somebody_else():
    assert S.pairs([L("عن رئيس الجامعة", 100), L("الكاتب العام", 160), L("نادر قرمود", 220)])[0]["post"] == "الكاتب العام"
    assert S.pairs([L("P/ Le Directeur", 100), L("Bruno Aldane", 160)]) == []      # he is not the director


def test_two_who_sign_side_by_side():
    got = S.pairs([L("Le Doyen", 100, 300, 120), L("Selma Ferch", 160, 300, 200), L("Le Secrétaire général", 100, 1200, 260), L("Bruno Aldane", 160, 1200, 220)])
    assert {(r["name"], r["post"]) for r in got} == {("Selma Ferch", "Le Doyen"), ("Bruno Aldane", "Le Secrétaire général")}


def test_several_readings_vote_for_a_name():
    r = lambda n, s: {"name": n, "post": "المدير", "sure": s}
    assert S.vote([r("نادر قرمود", .8), r("نادر قرموذ", .85), r("نادر قرمود", .75)])[0]["name"] == "نادر قرمود"
    assert S.vote([r("نادر قرمود", .5)]) == []


def test_the_day_of_the_letter_and_no_other():
    assert S._day(["2027/07/10", "Fait à Belle Rive, le 25/04/2024"]) == "2024-04-25" and S._day(["المنستير في 2025/10/08"]) == "2025-10-08" and S._day(["2024/07/10"]) == "" and S._day(["le 45/14/2024"]) == ""


def test_ink_and_print_come_apart():
    im = Image.new("RGB", (1240, 1754), "white")
    q, f = ImageDraw.Draw(im), ImageFont.truetype(str(press.FONTS / "DejaVuSans.ttf"), 34)
    q.text((300, 1300), "Selma Ferch", font=f, fill="black")
    for k in range(5):
        q.arc([240, 1240 + 9 * k, 640, 1400 - 6 * k], 0, 360, fill=(60, 70, 190), width=3)
    a = np.asarray(im)
    z = S.zones(a)
    assert len(z) == 1 and z[0][1] > .6 and S.zones(np.full((900, 700, 3), 255, np.uint8)) == []
    p, i = S.printed(a), S.inked(a)
    clean = np.asarray(Image.new("RGB", im.size, "white"))
    q2 = Image.fromarray(clean.copy())
    ImageDraw.Draw(q2).text((300, 1300), "Selma Ferch", font=f, fill="black")
    want = np.asarray(q2.convert("L")) < 100
    assert (p[want] < 140).mean() > .85 and (p[~want] < 100).mean() < .001 and (i < 60).sum() > 2000 and (i[1300:1340, 300:320] < 60).mean() < .3


@pytest.fixture
def lib(tmp_path):
    out = tmp_path / "lib"
    (out / "data").mkdir(parents=True)
    P = [{"id": "a" * 12, "title": "روزنامة الدروس", "file": "a.pdf", "kind": "Administrative", "what": "PDF", "authors": [], "pages": [[1, 1]], "keywords": ["Slate roofs"], "tags": [], "abstract": "", "items": [], "changed": 1700000000, "subject": "Unsorted"},
         {"id": "b" * 12, "title": "A survey of mosses", "file": "b.pdf", "kind": "Research paper", "what": "PDF", "authors": [], "pages": [[1, 1]], "keywords": ["Slate roofs"], "tags": [], "abstract": "", "items": [], "changed": 1700000000, "subject": "Biology"}]
    (out / "data" / "library.js").write_text("window.LIBRARY=" + json.dumps({"papers": P}) + ";", encoding="utf-8")
    d = out / "papers" / ("a" * 12)
    d.mkdir(parents=True)
    (d / "text.json").write_text("[]", encoding="utf-8")
    (d / "signed.json").write_text(json.dumps({"v": S.READ, "l": [{"name": "نادر قرمود", "title": "الأستاذ", "post": "المدير", "org": "المعهد العائي للأسقف ببلريف", "p": 1, "day": "2023-10-08"}]}), encoding="utf-8")
    b = F.load(out)
    ix = F.Index(b)
    F.enter(b, ix, "m1", {"at": 1699000000, "t": "Toits", "addr": "nader.garmoud@ist.example"}, [{"name": "Nader Garmoud", "post": "Professeur", "org": "Institut Supérieur des Toits", "mails": ["nader.garmoud@ist.example"], "own": 1}])
    F.enter(b, ix, "m2", {"at": 1699000000, "t": "x", "addr": "s@ist.example"}, [{"name": "Selma Ferch", "org": "المعهد العالي للأسقف ببلريف", "mails": ["s@ist.example"], "own": 1}])
    F.enter(b, ix, "f" + "a" * 12, {"at": 1700000000, "t": "روزنامة"}, bonds.rows_of(out, P[0], []))
    F.scripts(b)
    F._save(out, b)
    F._MADE.clear()
    suggest._MADE.clear()
    return out


def test_the_director_is_the_professor_of_the_mails(lib):
    c = next(c for c in F.about(lib)["cards"] if c["name"] == "Nader Garmoud")
    posts = {x["post"]: x for x in c["posts"]}
    assert "نادر قرمود" in c["also"] and set(posts) == {"Directeur", "Professeur"} and not any(x.get("old") for x in posts.values())
    assert posts["Directeur"]["org"] == "المعهد العالي للأسقف ببلريف"      # the head of the scan was misread, others write it right
    assert {r["s"] for r in c["roles"]} == {"lead", "prof"} and c["roles"][0]["o"] == 1


def test_a_letter_that_names_one_post_and_is_signed_with_another(lib):
    p = {"id": "a" * 12, "title": "x", "kind": "Administrative", "what": "PDF"}
    got = bonds.rows_of(lib, p, [{"name": "نادر قرمود", "post": "أستاذ", "p": 1}])
    assert [r["post"] for r in got] == ["أستاذ", "المدير"] and got[1]["signed"] == 1


def test_posts_in_arabic_have_a_french_name():
    assert F.french("المدير") == "Directeur" and F.french("الكاتب العام", True) == "Secrétaire générale" and F.french("نائب رئيس", True) == "Vice-présidente" and F.french("رئيس الجامعة") == "Président de l’université" and F.french("شيء آخر") == "شيء آخر"


# ---------- proposals ----------
def test_proposals_know_both_scripts_and_a_wrong_letter(lib):
    names = lambda q, w="all": [(x["k"], x["t"]) for x in suggest.ask(lib, q, w)]
    assert names("garm")[0] == names("قرم")[0] == names("gramoud")[0] == ("person", "Nader Garmoud")
    assert ("word", "Slate roofs") in names("slate") and ("book", "A survey of mosses") in names("moss surv") and names("zzz") == [] and names("a") == []
    assert suggest.ask(lib, "garm")[0]["s"].startswith("Directeur") and all(k[0] != "_" for k in suggest.ask(lib, "garm")[0])


# ---------- what was handed in ----------
JAVA = "public class Toit {\n  private int n;\n  public Toit(int n) {\n    this.n = n;\n  }\n  public int aire() {\n    return n * 2;\n  }\n}\n"


def exam(box, day=2.0):
    t = lambda m: day - m / 1440
    txt = lambda s: s.encode()
    who = [("Ivo Tarnow", "ivo@else.example", "Examen TP TOITS TP4", "Tarnow_Ivo_TD2_TP4.txt"), ("greta", "greta.s@else.example", "examen tp toits tp4", "SandvikGreta_TD2TP4.txt"), ("Bruno Aldane", "bruno@else.example", "Examen TP TOITS TP[4]", "[Aldane_Bruno]_TD2_TP4.txt"), ("Yoris Belcourt", "yoris@else.example", "", "yoris belcourt td2 tp4.txt"), ("Maelle Morlou", "maelle@else.example", "Examen TP TOITS TP4", "Morlou_Maelle_TD2_TP2.txt")]
    for n, (name, addr, subj, f) in enumerate(who):
        box.put(mail(f"{name} <{addr}>", ME, subj, "", files=[(f, txt(JAVA + "x" * (900 + n)), "text/plain")]), days=t(n * 3))
    box.put(mail("Bruno Aldane <bruno@else.example>", ME, "Examen TP TOITS TP4", "the last one", files=[("[Aldane_Bruno]_TD2_TP4 v2.txt", txt(JAVA + "x" * 900), "text/plain")]), days=t(20))
    box.put(mail("Orlane Vastel <orlane@else.example>", ME, "Examen TP TOITS TP4", JAVA), days=t(24))
    box.put(mail(ADA, ME, "The exam of next year", "Shall we talk about it?"), days=t(200))


def test_an_exam_by_mail_is_one_table(box):
    exam(box)
    box.join()
    g, = handed.groups(box.out)
    assert g["title"] == "Examen TP TOITS TD2 TP4" and len(g["who"]) == 6 and g["n"] == 5
    by = {p["name"]: p for p in g["who"]}
    assert set(by) == {"Tarnow Ivo", "Sandvik Greta", "Aldane Bruno", "Yoris Belcourt", "Morlou Maelle", "Orlane Vastel"}
    assert by["Aldane Bruno"]["files"][0]["name"].endswith("v2.txt") and by["Aldane Bruno"]["notes"] == [["times", 2]] and by["Orlane Vastel"]["notes"] == [["text", 0]] and by["Morlou Maelle"]["notes"] == [["other", "TP2"]]
    assert box.mail("Examen TP TOITS TP4")["kind"] == "work" and not any("next year" in str(p) for p in g["who"])


def test_each_student_gets_a_folder_and_a_mark_is_found(box):
    exam(box)
    box.join()
    (box.out / "data").mkdir()
    P = [{"id": c * 12, "title": f"Examen TP Toits n° 4 : {n}", "file": f"r/{n}_TD2_TP4.md", "abstract": f"Fichier remis : {f} Note : {m} / 20", "kind": "Document"} for c, n, f, m in (("a", "Ivo TARNOW", "Tarnow_Ivo_TD2_TP4.txt", "17,5"), ("b", "Greta SANDVIK", "SandvikGreta_TD2TP4.txt", "12"), ("c", "Orlane VASTEL", "dans le mail", "9"))]
    (box.out / "data" / "library.js").write_text("window.LIBRARY=" + json.dumps({"papers": P}) + ";", encoding="utf-8")
    g = handed.groups(box.out)[0]
    by = {p["name"]: p for p in g["who"]}
    assert (by["Tarnow Ivo"]["mark"], by["Sandvik Greta"]["mark"], by["Orlane Vastel"]["mark"]) == ("17,5 / 20", "12 / 20", "9 / 20") and by["Yoris Belcourt"]["notes"][0][0] == "unmarked"
    r = handed.take(box.out, box.folder, g["key"])
    got = box.took()
    top = f"Handed in/Examen TP TOITS TD2 TP4, {g['day']}/"
    assert top + "Who handed in.xlsx" in got and top + "Tarnow Ivo/Tarnow_Ivo_TD2_TP4.txt" in got and any(x.startswith(top + "Orlane Vastel/In the mail of") for x in got) and r["folder"].endswith(g["day"])
    from openpyxl import load_workbook
    rows = [[c.value for c in x] for x in load_workbook(box.folder / top / "Who handed in.xlsx").active.iter_rows()]
    assert len(rows) == 7 and next(x for x in rows if x[0] == "Tarnow Ivo")[6] == "17,5 / 20" and "The same text as Aldane Bruno" in next(x for x in rows if x[0] == "Tarnow Ivo")[5]
    from papershelf import bundles
    assert bundles.rules(box.out)["shut"]       # they are no books of the library
    assert handed.groups(box.out)[0]["here"] == 5
    with pytest.raises(ValueError):
        handed.take(box.out, box.folder, "nothing-1")


# ---------- pictures ----------
def test_a_picture_with_the_wrong_ending_comes_with_the_right_one(box):
    box.put(mail(ME, ADA, "Toits", "Hello"), SENT, days=9)
    box.join()
    box.put(mail(ADA, ME, "Plan S2: les toits", "x", files=[("1790000000001blob.jpg", PNG * 200, "image/jpeg"), ("roof.jpg", b"no picture at all" * 900, "image/jpeg")]))
    box.look()
    assert box.took() == ["From mail/Ada Fern/Plan S2 les toits.png"]
    assert {f["name"]: f["state"] for f in box.full("Plan S2: les toits")["att"]} == {"1790000000001blob.jpg": "here", "roof.jpg": "bad"}


def test_real_endings():
    assert [post.real(x) for x in (b"\xff\xd8\xff\xe0", b"\x89PNG\r\n\x1a\n", b"RIFF1234WEBPVP8 ", b"\0\0\0\x18ftypheic", b"%PDF-1.7", b"MZ")] == [".jpg", ".png", ".webp", ".heic", ".pdf", ""]
    assert post.called("roof.jpeg", b"\xff\xd8\xff", "Re: Toits") == "roof.jpeg" and post.called("image001.png", b"\xff\xd8\xff", "Re: Fwd: Toits?") == "Toits.jpg" and post.called("report.docx", b"PK", "x") == "report.docx"


def test_what_was_refused_for_its_ending_may_be_asked_for_again(box):
    box.put(mail(ADA, ME, "One", "x", files=[("a.jpg", PNG * 200, "image/jpeg")]), days=3)
    box.join()
    with post.store(box.out) as db:
        db.execute("UPDATE att SET state='bad', why='It is not what its name says.'")
    box.post.end.set()
    box.post.wake.set()
    box.post._run()
    assert box.full("One")["att"][0]["state"] == "ask"


# ---------- names of new books, and what was said ----------
def test_a_title_with_a_colon_stays_a_whole_name(tmp_path):
    from papershelf import spells
    out, own = tmp_path / "lib", tmp_path / "files"
    out.mkdir()
    own.mkdir()
    (out / "source.json").write_text(json.dumps({"folder": str(own), "files": {}}), encoding="utf-8")
    p = spells.Room(out).shelve("Beyond roofs: what comes after, rebuilt.pdf", "remake", [], folder="Rebuilt pages")
    assert p.name == "Beyond roofs what comes after, rebuilt.pdf" and p.parent.name == "Rebuilt pages"


def test_a_notice_is_counted_once_for_every_window(tmp_path):
    aide.said(tmp_path, "date-x")
    aide.said(tmp_path, "date-x")
    aide.said(tmp_path, "mail-41")
    d = aide._load(tmp_path)
    assert d["said"]["date-x"] == [2, dt.date.today().isoformat()] and d["shown"]["mail"] == 41
