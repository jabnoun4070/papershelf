"""One reading of a photo for everything that asks for its words; long files that are no books; a letter for each person with its days in a table. All names are invented."""
import datetime as dt
import json
import types

import numpy as np
import pypdfium2 as pdfium
import pytest
from PIL import Image

from papershelf import agenda, eyes, gist, library, people, power, seen
from papershelf.kinds import kind_of, repeated
from papershelf.layout import read_page
from test_upright import ARABIC, LINES, font, page

need = pytest.mark.skipif(not eyes.ready(), reason="the eyes are not here")
SOON = dt.date.today() + dt.timedelta(20)


def quiet(*_):
    pass


def words(l):
    return [[50, 50, 170, 62, "Submitted", 99, 19.4, 50, 0], [180, 50, 260, 62, "yesterday", 99, 19.4, 50, 0], [300, 120, 380, 135, "الشهادة", 99, 24.2, 120, 1], [200, 120, 290, 135, "الوطنية", 99, 24.2, 120, 1], [100, 120, 190, 135, "2026/12/31", 99, 24.2, 120, 1]][:l]


def test_the_words_over_a_picture_can_be_searched_and_copied(tmp_path):
    f = tmp_path / "a.pdf"
    with seen.layer(words(5), 595, 842) as pdf:
        pdf.save(f)
    with pdfium.PdfDocument(str(f)) as pdf:
        t = pdf[0].get_textpage()
        assert t.get_text_range() == "Submitted yesterday\r\nالشهادة الوطنية 2026/12/31"
        assert [round(v) for v in t.get_charbox(1)] == [63, 780, 77, 792]         # every letter has its place
        got = {w.text: (round(w.x0), round(w.x1)) for a in read_page(pdf, 0).lines for w in a.words}
    assert got["Submitted"] == (50, 170) and got["الشهادة"] == (300, 380) and got["2026/12/31"] == (100, 190)


def test_words_that_were_written_into_a_page_made_here(tmp_path):
    from pikepdf import new
    f = tmp_path / "b.pdf"
    p = new()
    p.add_blank_page(page_size=(600, 800))
    p.save(f)
    assert seen.told(f) == {}
    seen.note(f, [[[.5, .1, .9, .12, "الجمهورية الخيالية"], [.1, .3, .4, .32, "2027 total"]]])
    got = seen.told(f)[1]
    assert [r[4] for r in got] == ["الجمهورية", "الخيالية", "2027", "total"] and got[0][0] > got[1][0] and got[0][1] == pytest.approx(80, abs=2)


@need
def test_a_photo_lying_on_its_side_is_read_once_for_all(tmp_path, monkeypatch):
    src, out = tmp_path / "a", tmp_path / "lib"
    src.mkdir()
    page().rotate(90, expand=True).save(src / "IMG_20260101_101010.jpg", quality=90)
    library.build(src, out, log=quiet)
    raw = (out / "data" / "library.js").read_text(encoding="utf-8")
    m = json.loads(raw[raw.index("=") + 1:-1])["papers"][0]
    t = " ".join(x[4] for p in json.loads((out / "papers" / m["id"] / "text.json").read_text(encoding="utf-8")) for x in p["l"])
    assert "keeper of the lighthouse climbed" in t and "put out the great lamp" in t and m["eyes"] == seen.NOW and m["pages"][0][0] > m["pages"][0][1]
    rows, size = seen.of(out, m["id"])
    assert len(rows) == len(LINES) and size[0] > size[1]

    def never(*a, **k):
        raise AssertionError("the photo was read again")
    monkeypatch.setattr(eyes, "find", never)
    monkeypatch.setattr(people, "_seen", never)
    assert gist.of(out, m["id"])["rows"] and people.lines(out, m, 1)
    library.build(src, out, log=quiet)


@need
def test_a_photo_read_by_the_old_reader_is_read_once_more(tmp_path, monkeypatch):
    docs = {"a" * 12: {"what": "JPEG picture"}, "b" * 12: {"what": "PDF", "scanned": [1, 2]}, "c" * 12: {"what": "PDF", "scanned": list(range(1, 200))}, "d" * 12: {"what": "PDF", "scanned": []},
            "e" * 12: {"what": "PNG picture", "eyes": seen.NOW}, "f" * 12: {"what": "PNG picture"}}
    (tmp_path / "remade").mkdir()
    (tmp_path / "remade" / f"{'f' * 12}-1.json").write_text("{}")
    assert library.poorly_read(docs, tmp_path) == {"a" * 12, "b" * 12}      # a page that the reader rebuilt stays as it is
    monkeypatch.setattr(seen, "ready", lambda: False)
    assert not library.poorly_read(docs, tmp_path)


@need
def test_arabic_goes_to_the_reader_that_knows_it():
    from PIL import features
    if not eyes.arabic_there() or not features.check("raqm"):
        pytest.skip("no Arabic here")
    p = seen.page(page(ARABIC, font(54, "Amiri-Regular.ttf", "NotoNaskhArabic-Regular.ttf", "arial.ttf", "DejaVuSans.ttf"), right=True))
    t = " ".join(l["text"] for l in p["lines"])
    assert p["ar"] and p["turn"] == 0 and sum(w in t for w in ("الحارس", "السفن", "البعيدة", "الليالي", "القوارب")) >= 4


@need
def test_a_dark_screen_and_an_empty_picture():
    assert seen.page(Image.new("RGB", (900, 700), "#ddd"))["lines"] == []
    a = np.asarray(page(ink="#eee", ground="#101418"))
    assert "Ships far out" in " ".join(l["text"] for l in seen.page(Image.fromarray(a))["lines"])


# ---------- a long file that is no book ----------
def sheet(*lines):
    return types.SimpleNamespace(width=595, height=842, lines=[types.SimpleNamespace(text=t, words=t.split()) for t in lines])


def letter(n):
    return sheet("Université de l'Exemple", "Convocation des surveillances", "Année universitaire: 2026-2027 Session : Examen", f"A Mr, Mme : Personne Numéro{n}", "Objet : Calendrier des surveillances",
                 "J'ai l'honneur de vous informer que vous avez été désigné(e) pour la surveillance", "des examens selon le calendrier détaillé ci-dessous :", "Prière de veiller à l'application stricte des dispositions relatives aux examens")


def test_a_hundred_letters_are_no_book():
    l = [letter(n) for n in range(120)]
    assert repeated(l) and kind_of(l, False, False, {}, "convocations.pdf") == "Administrative"
    rng = np.random.default_rng(2)
    book = [sheet(*(" ".join("".join(rng.choice(list("abcdefghilmnoprstuv"), 6)) for _ in range(9)) for _ in range(30))) for _ in range(120)]
    assert not repeated(book) and kind_of(book, False, False, {}, "novel.pdf") == "Book"


def convocations(n=5):
    text = [{"p": k, "s": "", "l": [[0, 80 + 20 * i, 500, 92 + 20 * i, t] for i, t in enumerate([f"A Mr, Mme : {who}", "Objet : Calendrier des surveillances", "vous avez été désigné(e) pour la surveillance des examens"])]} for k, who in enumerate(PEOPLE, 1)]
    row = lambda d, a, b: [f"mardi {(SOON + dt.timedelta(d)):%d/%m/%Y}", a, b]
    items = [{"kind": "table", "page": k, "rows": [["Jour", "Heure Début", "Heure Fin"], row(k, "08:30", "10:00"), row(k, "10:30", "12:00"), row(k + 1, "08:30", "10:00")]} for k in range(1, len(PEOPLE) + 1)]
    return {"title": "Convocation des surveillances", "kind": "Administrative", "items": items, "pages": [[595, 842]] * len(PEOPLE)}, text


PEOPLE = ["Karim METHALI", "Nizar TRABELSI", "Salma EXEMPLE", "Ines MODELE", "Youssef CHAABANE"]


def test_the_days_in_the_table_of_each_letter_and_whose_they_are(tmp_path):
    a = agenda.read(*convocations())
    assert a["letters"] == 5 and len(a["events"]) == 15
    own = agenda.mine([e["who"] for e in a["events"]], ["نزار الطرابلسي"])
    e = [a["events"][n] for n in own]
    assert [(x["time"], x["end"], x["page"]) for x in e] == [("08:30", "10:00", 2), ("10:30", "12:00", 2), ("08:30", "10:00", 2)] and e[0]["say"] == "Calendrier des surveillances"
    who = [e["who"] for e in a["events"]]
    assert len(agenda.mine(who, ["Salma"])) == 3          # only a first name is known, and one person has it
    assert agenda.mine([*who, "Salma AUTRE"], ["Salma"]) == [] and agenda.mine(who, ["Nobody Here"]) == []
    m, t = convocations()
    s = agenda.short({**m, "id": "a" * 12}, t)
    (tmp_path / "me.json").write_text(json.dumps({"facts": {"name": "Inès Modèle"}}))
    w = agenda.waiting(tmp_path, {"a" * 12: {"agenda": s}}, {"a" * 12: {"title": "Convocations"}})
    assert w[0]["letter"]["page"] == 4 and w[0]["letter"]["n"] == 3 and w[0]["letter"]["you"]


def test_the_name_in_a_mail_address_counts(tmp_path):
    (tmp_path / "mail.json").write_text(json.dumps({"accounts": [{"id": "1", "address": "youssef.chaabane84@example.org"}, {"id": "2", "address": "shop@example.org"}]}))
    assert agenda.names(tmp_path) == ["youssef chaabane"]


# ---------- the papers of an office ----------
def lines(*l):
    return [[60, 40 + 60 * n, 60 + 11 * len(t), 40 + 60 * n + h, t] for n, (t, h) in enumerate(l)]


@pytest.mark.parametrize("sort_, title, rows", [
    ("certificate", "الشهادة الوطنية للدكتوراه", lines(("الجمهورية التونسية", 30), ("جامعة المثال", 26), ("الشهادة الوطنية للدكتوراه", 44), ("بعد مناقشة الأطروحة بملاحظة مشرف جدا", 24), ("تسند إلى السيدة سلمى المثالي", 26))),
    ("contract", "عقد مدرس", lines(("عقد مدرس متعاقد", 40), ("بين الممضيين أسفله", 26), ("السيد وزير التعليم من جهة", 24), ("الفصل الأول", 24), ("يتقاضى المتعاقد أجرا شهريا", 24))),
    ("deed", "شهادة ملكية", lines(("الجمهورية التونسية", 28), ("وزارة أملاك الدولة", 28), ("شهادة ملكية", 46), ("إدارة الملكية العقارية", 26), ("الرسم العقاري عدد 1234", 24))),
    ("list", "Liste", lines(("Université de l'Exemple", 30), ("Liste des étudiants", 40), ("N° Ident. Nom Prénom", 24), ("1 11111111 EXEMPLE Salma", 24), ("2 22222222 MODELE Ines", 24)))])
def test_official_papers_are_called_by_what_they_are(sort_, title, rows):
    g = gist.understand(rows, [900, 1200])
    assert g["k"] == sort_ and g["sure"] >= gist.SURE and g["title"].startswith(title) and "الجمهورية" not in g["title"]


def test_a_file_of_letters_that_was_called_a_book_gets_one_more_look(tmp_path):
    from reportlab.pdfgen import canvas

    from papershelf import naming
    f = tmp_path / "convocations.pdf"
    c = canvas.Canvas(str(f))
    for n in range(95):
        for k, a in enumerate(letter(n).lines):
            c.drawString(60, 780 - 24 * k, a.text)
        c.showPage()
    c.save()
    m = {"id": "a" * 12, "title": "Convocation des surveillances", "kind": "Book", "what": "PDF", "pages": [[595, 842]] * 95, "scanned": [], "title_source": "document", "authors": [], "abstract": "", "sections": []}
    assert naming.right(m, [], "convocations.pdf", f)["kind"] == "Administrative"


def aged(tmp_path, monkeypatch, n):
    """A library whose photos were read by an older version."""
    src, out = tmp_path / "a", tmp_path / "lib"
    src.mkdir()
    for k in range(n):
        page(LINES[k % 3:k % 3 + 2]).crop((0, 0, 1400 - k, 400)).save(src / f"p{k}.png")
    library.build(src, out, log=quiet)
    for f in (out / "papers").glob("*/meta.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        d["meta"].pop("eyes")
        f.write_text(json.dumps(d), encoding="utf-8")
        f.with_name("seen.json").unlink(missing_ok=True)
    monkeypatch.setattr(library, "LATE", 0)
    library.build(src, out, log=quiet)          # only learns what the files say
    assert eyes_of(out) == [0] * n
    return src, out


def eyes_of(out):
    return [json.loads(f.read_text(encoding="utf-8"))["meta"].get("eyes", 0) for f in (out / "papers").glob("*/meta.json")]


def until(what, s=120):
    import time
    end = time.monotonic() + s
    while not what():
        assert time.monotonic() < end, "it took too long"
        time.sleep(.05)


@need
def test_old_photos_go_on_behind_everything_else_until_all_are_done(tmp_path, monkeypatch):
    from papershelf.watch import Watcher
    src, out = aged(tmp_path, monkeypatch, 5)
    real_read, order, slow = power.read, [], [1.0]

    def noted(todo, work, stay, jobs=None, go=None):
        import time
        for t, r, f in real_read(todo, work, stay, 1, go):
            order.append(t[5])
            time.sleep(slow[0])
            yield t, r, f
    monkeypatch.setattr(power, "read", noted)
    w = Watcher(out, every=.3).start()
    try:
        until(lambda: order)
        assert not w.state["busy"] and w.state["old"]["total"] == 5      # quiet work, with the whole number
        w.pause(True)
        until(lambda: w.state["old"]["paused"])
        import time
        time.sleep(9)                           # what is being read, and what lies ready beside it, is finished
        n = len(order)
        time.sleep(4)
        assert len(order) == n < 5              # nothing goes on during a pause
        (src / "new.txt").write_text("The lamp of the harbour shines for the boats.", encoding="utf-8")
        until(lambda: "new.txt" in order)       # a new file is read all the same
        slow[0] = 0
        w.pause(False)
        until(lambda: eyes_of(out).count(seen.NOW) == 5 and w.state["old"] is None)
        assert sorted(order) == ["new.txt", *(f"p{k}.png" for k in range(5))]      # each of them once
        until(lambda: all(p.get("eyes") for p in json.loads((out / "data" / "library.js").read_text(encoding="utf-8").split("=", 1)[1].rstrip(";\n"))["papers"] if p["file"].endswith(".png")))
    finally:
        w.stop.set()


@need
def test_a_new_file_comes_before_the_rest_of_the_old_photos(tmp_path, monkeypatch):
    import time

    from papershelf.watch import Notices, Watcher
    src, out = aged(tmp_path, monkeypatch, 6)
    monkeypatch.setattr(Notices, "alive", True)
    news = []
    monkeypatch.setattr(Notices, "changed", lambda self: bool(news))
    monkeypatch.setattr(Notices, "clear", lambda self: news.clear())
    real, order = power.read, []

    def noted(todo, work, stay, jobs=None, go=None):
        for t, r, f in real(todo, work, stay, 1, go):
            order.append(t[5])
            if len(order) == 1:
                (src / "new.txt").write_text("The lamp of the harbour shines for the boats.", encoding="utf-8")
                news.append(1)
                time.sleep(1.2)
            yield t, r, f
    monkeypatch.setattr(power, "read", noted)
    w = Watcher(out, every=.3).start()
    try:
        until(lambda: eyes_of(out).count(seen.NOW) == 6)
    finally:
        w.stop.set()
    assert order.index("new.txt") <= 2 and len(order) == 7


def _reads(t):
    import os
    if t == "bad":
        os._exit(3)
    return {"ok": True, "t": t}


def test_a_file_that_breaks_the_readers_leaves_the_rest_for_another_time():
    got = list(power.read(["a", "bad", "b", "c"], _reads, False, 1, lambda: True))
    assert got[0][1]["t"] == "a" and [t for t, r, _ in got if r is None] == ["bad"]
    assert [t for t, *_ in power.read(["a", "b", "c", "d"], _reads, False, 1, lambda n=[0]: n.__setitem__(0, n[0] + 1) or n[0] < 3)] == ["a"]
    assert len(list(power.read(["a", "bad", "b", "c"], _reads, False, 2))) == 4      # without a question all of them are read, and only the bad one is lost


@need
def test_a_photo_that_cannot_be_read_better_is_not_asked_for_ever(tmp_path, monkeypatch):
    from papershelf.watch import Watcher
    src, out = aged(tmp_path, monkeypatch, 2)
    n = []

    def broken(todo, work, stay, jobs=None, go=None):
        for t in todo:
            n.append(t[5])
            yield t, None, "BrokenProcessPool"
    monkeypatch.setattr(power, "read", broken)
    w = Watcher(out, every=.3).start()
    try:
        until(lambda: len(n) >= 2 and not w.photos)
    finally:
        w.stop.set()
    assert sorted(n) == ["p0.png", "p1.png"] and not library.poorly_read({i: {"what": "PNG picture"} for i in (f.name for f in (out / "papers").iterdir())}, out)
