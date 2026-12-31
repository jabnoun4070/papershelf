"""Arabic in every format, and the store that is updated one file at a time."""
import json
import threading
import time
import urllib.request

import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageDraw, ImageFont

from papershelf import arabic, facts, family, ocr, press, refs, topics
from papershelf.layout import read_page
from papershelf.library import build, read_json
from papershelf.metadata import fold
from papershelf.search import Index, _one_off, root
from papershelf.server import make_server
from papershelf.store import NAME, Store
from papershelf.watch import Watcher

LESSON = "درس في النحو\n\nالجملة الاسمية تتكون من مبتدأ وخبر. الطالبُ مجتهدٌ في دراستهِ، والمعلم يشرح القاعدة للتلاميذ في القسم كل يوم.\n"
quiet = lambda *_: None


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    src, out = tmp_path_factory.mktemp("ar"), tmp_path_factory.mktemp("out")
    (src / "lesson.md").write_text("# " + LESSON, encoding="utf-8")
    (src / "فاتورة.txt").write_text("فاتورة رقم INV-20931\nالتاريخ: 12 مارس 2026\nالمجموع: 125,500 د.ت\nشركة المرايا، المنستير، تونس", encoding="utf-8")
    (src / "طلبة.csv").write_text("الاسم,المدينة,المعدل\nأحمد,تونس,14.5\nسارة,المنستير,16\nيوسف,صفاقس,12\n", encoding="utf-8")
    (src / "db.txt").write_text("Distributed databases\n\nA distributed database splits its data across several servers.", encoding="utf-8")
    build(src, out, log=quiet)
    return src, out


def found(out, q):
    names = read_json(out / "source.json", {})["files"]
    with Index(out) as ix:
        return {names[r["id"]] for r in ix.find(q) if not r.get("some")}


def test_words_are_compared_without_their_variants():
    assert fold("الطَّالِبُ أحمد إلى مدرسةٍ ٢٠٢٦") == "الطالب احمد الي مدرسه 2026"
    assert fold("Éléphant") == "elephant" and fold("abc") == "abc"
    assert root(fold("والبيانات")) == root(fold("بيانات")) == root(fold("البيانات"))
    assert root("server") == "server"
    assert _one_off("المنستير", "المدستير") and _one_off("العالي", "العاللي") and not _one_off("كتاب", "مكتبة")


def test_letters_join_and_lines_run_from_right_to_left():
    assert arabic.join("لا") == "\ufefb" and arabic.join("بب") == "\ufe91\ufe90"
    parts = arabic.runs("التاريخ: 12 مارس 2026")
    assert [t for ar, t in parts if not ar] == ["2026", "12"]            # from left to right on the page
    assert arabic.is_rtl("عقد رقم 12") and not arabic.is_rtl("Contract 12")


def test_text_files_are_printed_and_read_in_order(lib):
    src, out = lib
    pid = next(k for k, v in read_json(out / "source.json", {})["files"].items() if v == "lesson.md")
    words = " ".join(x[4] for t in read_json(out / "papers" / pid / "text.json", []) for x in t["l"])
    assert "الجملة الاسمية تتكون من مبتدأ وخبر." in words and "الطالبُ مجتهدٌ" in words
    with pdfium.PdfDocument(str(out / "papers" / pid / "source.pdf")) as pdf:
        assert [a.text for a in read_page(pdf, 0).lines][0] == "درس في النحو"


def test_arabic_search(lib):
    src, out = lib
    assert found(out, "الطالب المجتهد") == {"lesson.md"} and found(out, "طالب") == {"lesson.md"}
    assert found(out, "احمد") == {"طلبة.csv"} and found(out, "distributed database") == {"db.txt"}
    assert found(out, "مرايا") == {"فاتورة.txt"}


def test_arabic_dates_and_amounts(lib):
    src, out = lib
    m = {"kind": "Administrative", "pages": [[1, 1]], "title": "x"}
    f = facts.look(m, [{"p": 1, "s": "", "l": [[0, 0, 1, 1, "التاريخ: 5 جانفي 2024 المجموع: 125,500 د.ت يجب على الحريف الدفع في أجل أسبوع"]]}])
    assert f["dates"][0][0] == "2024-01-05" and f["money"][0][:3] == [125.5, "TND", "total"] and f["duties"]
    rows = [f"2027/0{k}/0{k}—2027/0{k}/0{k + 1}" for k in range(2, 7)] + ["2026/01/17—2027/01/24"]
    odd = facts.look(m, [{"p": 1, "s": "", "l": [[0, 0, 1, 1, r]]} for r in rows])["odd"]
    assert len(odd) == 1 and "The year 2026 is probably a typing error" in odd[0][0]


def test_stored_letters_that_are_wrong_are_noticed():
    good = "هذا الدليل يقدم المعلومات اللازمة لإعداد مشروع التخرج في كلية المحاسبة وهو يشمل كل ما يجب على الطالب أن يعرفه " * 4
    bad = good.replace("ي", "\u064c")
    assert arabic.broken(bad) and not arabic.broken(good) and not arabic.broken("An English page. " * 40)
    assert arabic.repair("كل\u064cة") == "كلية"


@pytest.mark.skipif(not ocr.program(), reason="Tesseract is not installed")
def test_a_scan_is_read_in_its_own_language(tmp_path):
    font = ImageFont.truetype(str(press.FONTS / "Amiri-Regular.ttf"), 46, layout_engine=ImageFont.Layout.BASIC)
    im = Image.new("RGB", (1240, 1754), "white")
    d = ImageDraw.Draw(im)
    for k, line in enumerate(["الموضوع : تنظيم الامتحانات الجامعية", *["يجب أن تكون مواضيع الامتحانات متعلقة بالبرامج المعلن عنها", "ويتولى الأستاذ المعني بالمادة إعداد موضوع الامتحان", "وتسلم المواضيع إلى الكاتب العام للمؤسسة قبل يوم الامتحان"] * 4]):
        t = "".join(x for _, x in arabic.runs(line))
        d.text((1140 - d.textlength(t, font=font), 120 + k * 100), t, fill="black", font=font)
    d.text((500, 1560), "2027/01/04", fill="black", font=ImageFont.truetype(str(press.FONTS / "DejaVuSans.ttf"), 34))
    src = tmp_path / "src"
    src.mkdir()
    im.rotate(1.2, fillcolor="white").save(src / "scan.png")             # a little crooked
    r = build(src, tmp_path / "out", log=quiet)
    m = r["papers"][0]
    assert m["title"] == "تنظيم الامتحانات الجامعية" and m["scanned"] == [1]
    assert found(tmp_path / "out", "الكاتب العام للمؤسسة") == {"scan.png"} and found(tmp_path / "out", "2027") == {"scan.png"}
    with pdfium.PdfDocument(str(tmp_path / "out" / "papers" / m["id"] / "readable.pdf")) as pdf:
        assert len(pdf[0].get_textpage().get_text_range()) > 200


# ------------------------------------------------------------------ the store

def test_a_new_file_changes_only_its_own_rows(lib, tmp_path):
    src, out = lib
    with Store(out) as db:
        before = dict(db.db.execute("SELECT id, stamp FROM cards"))
        rows = db.db.execute("SELECT count(*) FROM rows").fetchone()[0]
    (src / "new.txt").write_text("A page about glaciers and polar bears.", encoding="utf-8")
    build(src, out, log=quiet)
    with Store(out) as db:
        after = dict(db.db.execute("SELECT id, stamp FROM cards"))
        assert before.items() <= after.items() and len(after) == len(before) + 1
        assert db.db.execute("SELECT count(*) FROM rows").fetchone()[0] == db.db.execute("SELECT count(*) FROM t").fetchone()[0] > rows
    assert found(out, "polar bears") == {"new.txt"}
    (src / "new.txt").unlink()
    build(src, out, log=quiet)
    assert found(out, "polar bears") == {"new.txt"}      # its file is gone, what was read stays until the reader forgets it
    from papershelf import missing
    assert missing.forget(out, "all") == 1
    build(src, out, log=quiet)
    assert not found(out, "polar bears")
    with Store(out) as db:
        assert set(db.stamps()) == set(before) and db.db.execute("SELECT count(*) FROM rows").fetchone()[0] == rows
        assert not db.db.execute("SELECT 1 FROM memo WHERE id NOT IN (SELECT id FROM docs) AND what IN ('sketch', 'facts', 'refs')").fetchone()


def test_a_damaged_store_is_written_again(lib):
    src, out = lib
    for end in ("-wal", "-shm"):
        (out / (NAME + end)).unlink(missing_ok=True)
    (out / NAME).write_bytes(b"not a database at all" * 200)
    build(src, out, log=quiet)
    assert found(out, "distributed database") == {"db.txt"}


def test_an_older_library_is_taken_over(tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    (src / "a.txt").write_text("One old file about bridges.")
    build(src, out, log=quiet)
    with Store(out) as db:
        known = db.files()
    for f in out.glob(NAME + "*"):
        f.unlink()
    (out / "files.json").write_text(json.dumps(known))
    (out / "failed.json").write_text("{}")
    (out / "search.db").write_bytes(b"")
    seen = []
    build(src, out, log=seen.append)
    assert "0 to read" in seen[0] and not (out / "files.json").exists() and not (out / "search.db").exists() and found(out, "bridges") == {"a.txt"}


def test_search_steps(lib, tmp_path):
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    (src / "voice_2_final.txt").write_text("Granite is a hard stone.\n\n" + "Filler sentence here. " * 90 + "\n\nBridges need foundations.")
    (src / "other.txt").write_text("Bridges are long.")
    build(src, out, log=quiet)
    names = read_json(out / "source.json", {})["files"]
    with Index(out) as ix:
        far = ix.find("granite foundations")
        assert {names[r["id"]] for r in far} == {"voice_2_final.txt"} and not any(r.get("some") for r in far)      # in two places of one file
        assert {names[r["id"]] for r in ix.find("oice_2_fin")} == {"voice_2_final.txt"}                            # a part of its name
        some = ix.find("bridges unicorn")
        assert some and all(r["some"] for r in some) and not ix.find("unicorn")


def test_results_that_are_remembered_are_the_same(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    text = {"a": "the river level rises after heavy rain in the northern valley every spring " * 8, "b": "the river level rises after heavy rain in the northern valley every autumn " * 8, "c": "a completely different text about baking bread with rye flour and salt " * 8}
    make = lambda: [{"id": k, "file": f"{k}{n}.txt", "title": f"Report {k}", "kind": "Document", "authors": [], "doi": "", "arxiv": ""} for n, k in enumerate(text)]
    with Store(out) as db:
        one, two, three = make(), make(), make()
        family.group(one, text.get)
        family.group(two, text.get, db)
        reads = []
        family.group(three, lambda i: reads.append(i) or text[i], db)
        assert not reads and [m.get("editions") for m in one] == [m.get("editions") for m in two] == [m.get("editions") for m in three]
    papers = [{"id": "p", "title": "A long title about river levels", "authors": ["A Smith"], "kind": "Research paper", "doi": "", "arxiv": ""}]
    lists = {"q": [{"n": "1", "x": "Smith, A. (2020). A long title about river levels. Water.", "p": 3}]}
    with Store(out) as db:
        assert not refs.compare([], lists, db)["works"]                  # the title arrives later and is still found
        assert refs.compare(papers, lists, db)["works"][0]["by"] == ["q"] == refs.compare(papers, lists)["works"][0]["by"]


def test_similar_documents():
    counts = {k: {w: 5 for w in words.split()} for k, words in {"a": "neuron synapse axon dendrite", "b": "neuron synapse axon cortex", "c": "bridge steel concrete beam"}.items()}
    docs = [{"id": k, "title": k, "kind": "Document"} for k in counts]
    got = topics.similar(docs, counts)
    assert got["a"][0][0] == "b" and "c" not in got


def test_the_folder_is_not_walked_all_the_time(lib, monkeypatch):
    src, out = lib
    import papershelf.watch as watch
    looks = []
    monkeypatch.setattr(watch, "look_all", lambda *a, _was=watch.look_all: looks.append(1) or (time.sleep(.05), _was(*a))[1])
    w = Watcher(out, every=.2).start()
    time.sleep(2.5)
    calm = len(looks)
    time.sleep(1)
    assert len(looks) - calm <= 2                                        # a slow folder is looked at less often
    (src / "late.txt").write_text("Something about volcanoes.")
    end = time.time() + 25
    while time.time() < end and not found(out, "volcanoes"):
        time.sleep(.2)
    w.stop.set()
    assert found(out, "volcanoes") == {"late.txt"}


def test_uncertain_words_and_sharp_pages_are_served(lib):
    src, out = lib
    srv = make_server(out, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    pid = next(iter(read_json(out / "source.json", {})["files"]))
    (out / "papers" / pid / "doubt.json").write_text('{"1": [[1, 2, 3, 4]]}')
    ask = lambda p: urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}{p}", timeout=20)
    try:
        assert json.load(ask(f"/papers/{pid}/doubt.json")) == {"1": [[1, 2, 3, 4]]}
        assert Image.open(ask(f"/papers/{pid}/big/1.webp")).width == 2600
        with pytest.raises(urllib.error.HTTPError):
            ask(f"/{NAME}")
    finally:
        srv.shutdown()


@pytest.mark.skipif("ara" not in ocr.languages(), reason="Tesseract cannot read Arabic here")
def test_a_line_that_was_passed_over_is_read_again(tmp_path):
    font = ImageFont.truetype(str(press.FONTS / "Amiri-Regular.ttf"), 46, layout_engine=ImageFont.Layout.BASIC)
    im = Image.new("L", (1240, 900), 255)
    d = ImageDraw.Draw(im)
    for k, line in enumerate(["تنظيم الامتحانات الجامعية", *["يجب أن تكون مواضيع الامتحانات متعلقة بالبرامج المعلن عنها"] * 4]):
        t = "".join(x for _, x in arabic.runs(line))
        d.text((1140 - d.textlength(t, font=font), 120 + k * 100), t, fill=0, font=font)
    im.save(tmp_path / "a.png", dpi=(300, 300))
    ocr._run(f"{tmp_path}/a.png", f"{tmp_path}/a", "ara", 300, "6", ("-c", "tessedit_create_tsv=1"))
    words = ocr._words(f"{tmp_path}/a.tsv")
    assert ocr._left_out(im, words, str(tmp_path), 300) == []
    first = min(w[8] for w in words)
    got = ocr._left_out(im, [w for w in words if w[8] != first], str(tmp_path), 300)
    assert [w[4] for w in got] == ["تنظيم", "الامتحانات", "الجامعية"] and all(110 < (w[1] + w[3]) / 2 < 210 for w in got)
