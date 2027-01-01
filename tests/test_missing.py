"""Books whose file is gone, files that lie only in the cloud, and large libraries that are worked out again only where something changed."""
import json
import os
import random
import shutil

import pytest

from papershelf import bundles, choose, cloud, disk, library, missing, topics, vault
from papershelf.library import build, opened
from papershelf.search import Index
from papershelf.store import NoMemo


def quiet(*_):
    pass


def shelf(out):
    raw = (out / "data" / "library.js").read_text(encoding="utf-8")
    return {m["file"].replace("\\", "/").split("/")[-1]: m for m in json.loads(raw[raw.index("=") + 1:-1])["papers"]}


def hits(out, q):
    with Index(out) as ix:
        return {h["id"] for h in ix.find(q)}


@pytest.fixture
def home(tmp_path):
    src, out, more = tmp_path / "docs", tmp_path / "lib", tmp_path / "else"
    src.mkdir(), more.mkdir()
    (src / "bears.txt").write_text("The polar bears of the north\n\nThey walk on the ice and hunt seals in winter.")
    (src / "tides.md").write_text("# Tides of the harbour\n\nThe keeper of the lamp writes the height of the water.")
    (src / "tool.py").write_text("print('a small tool')\n")
    (more / "roads.txt").write_text("Roads of the old town\n\nThe stone road leads from the gate to the market.")
    out.mkdir()
    (out / "folders.json").write_text(json.dumps({"more": [str(more)]}))
    build(src, out, use_ocr=False, log=quiet)
    return src, out, more


def test_what_was_read_stays_when_the_file_is_gone(home):
    src, out, more = home
    pid = shelf(out)["bears.txt"]["id"]
    vault.save(out / "user.json", {pid: {"note": "for the lesson"}})
    (src / "bears.txt").unlink()
    (src / "tool.py").unlink()
    build(src, out, use_ocr=False, log=quiet)
    s = shelf(out)
    assert s["bears.txt"]["missing"]["since"] and "tool.py" not in s and "missing" not in s["tides.md"]      # small technical files are not kept
    assert hits(out, "polar bears") == {pid} and "ice" in missing.words(out, pid)[0]["text"]
    build(src, out, use_ocr=False, log=quiet)   # and at the next look too
    assert shelf(out)["bears.txt"]["missing"]
    (src / "sub").mkdir()                       # the same content comes back under another name
    (src / "sub" / "north.txt").write_text("The polar bears of the north\n\nThey walk on the ice and hunt seals in winter.")
    build(src, out, use_ocr=False, log=quiet)
    s = shelf(out)
    assert s["north.txt"]["id"] == pid and "missing" not in s["north.txt"] and "bears.txt" not in s and not missing.load(out)


def test_a_book_is_forgotten_when_the_reader_says_so(home):
    src, out, more = home
    pid = shelf(out)["tides.md"]["id"]
    (src / "tides.md").unlink()
    build(src, out, use_ocr=False, log=quiet)
    assert missing.forget(out, [pid]) == 1
    build(src, out, use_ocr=False, log=quiet)
    assert "tides.md" not in shelf(out) and not (out / "papers" / pid).exists()


def test_what_the_reader_took_away_himself_is_not_missing(home):
    src, out, more = home
    (out / "journal.jsonl").write_text(json.dumps({"id": 1, "do": "delete", "steps": [{"from": str(src / "bears.txt")}], "state": "done"}) + "\n")
    (src / "bears.txt").unlink()                # deleted on the page of files
    (out / "folders.json").write_text(json.dumps({"more": [str(more)], "only": {str(src): {"skip": [], "ends": [".md"], "most": 0}}}))      # left out by a choice
    build(src, out, use_ocr=False, log=quiet)
    assert set(shelf(out)) == {"tool.py", "roads.txt"} and not missing.load(out)
    (out / "folders.json").write_text(json.dumps({"more": []}))      # a folder that is no longer read
    build(src, out, use_ocr=False, log=quiet)
    assert "roads.txt" not in shelf(out) and not missing.load(out)


def test_an_edited_file_is_not_a_missing_one(home):
    src, out, more = home
    (src / "bears.txt").write_text("The polar bears of the north\n\nThey walk on the ice and hunt seals in winter and in spring.")
    build(src, out, use_ocr=False, log=quiet)
    assert not missing.load(out) and "missing" not in shelf(out)["bears.txt"]


def test_an_older_reading_of_a_missing_book_still_stands(home, monkeypatch):
    src, out, more = home
    pid = shelf(out)["bears.txt"]["id"]
    (src / "bears.txt").unlink()
    build(src, out, use_ocr=False, log=quiet)
    monkeypatch.setattr(library, "VERSION", library.VERSION + 1)
    f = out / "papers" / pid / "meta.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    d["meta"].pop("keywords"), d["meta"].pop("sections")
    f.write_text(json.dumps(d), encoding="utf-8")
    build(src, out, use_ocr=False, log=quiet)
    assert shelf(out)["bears.txt"]["missing"] and hits(out, "polar bears") == {pid}


def test_the_lost_file_is_found_by_its_content(home, tmp_path):
    src, out, more = home
    pid = shelf(out)["bears.txt"]["id"]
    far = tmp_path / "far"
    far.mkdir()
    shutil.move(src / "bears.txt", far / "other name.txt")
    (far / "bears.txt").write_text("Quite another text")
    build(src, out, use_ocr=False, log=quiet)
    d = disk.Disk(out)
    d._put(d.look([str(far)]))
    rows = missing.where(out, pid, d, str(src))
    assert [(os.path.basename(r["path"]), r["same"]) for r in rows] == [("other name.txt", True), ("bears.txt", False)]


# ---------- the cloud ----------
class S:
    def __init__(self, a, tag=0):
        self.st_file_attributes, self.st_reparse_tag = a, tag


def test_what_lies_in_the_cloud_is_known_by_its_marks():
    assert cloud.only(S(0x401620)) and cloud.only(S(0x1000)) and not cloud.only(S(0x20)) and not cloud.only(os.stat(__file__))
    assert not cloud.leads_away(S(0x410, 0x9000701A)) and cloud.leads_away(S(0x410, 0xA0000003)) and cloud.leads_away(S(0x410)) and not cloud.leads_away(S(0x10))


@pytest.fixture
def far(monkeypatch):
    """Files whose name begins with “far” lie only in the cloud. Opening one is a fault."""
    here = set()                                # not empty: all of them were fetched
    monkeypatch.setattr(cloud, "only", lambda s: s.st_size % 1000 == 777 and not here)
    return here


def big(p, text):
    p.write_bytes((text + "\n\n" + "x" * (777 + 1000 - len(text) - 2)).encode())


def test_a_file_in_the_cloud_is_not_read_until_it_is_fetched(home, far):
    src, out, more = home
    big(src / "far.txt", "The secret of the northern lights")
    away: dict = {}
    seen = library.look_all(src, [str(more)], out, None, None, away)
    assert [os.path.basename(p) for p in away] == ["far.txt"] and str(src / "far.txt") in seen
    build(src, out, use_ocr=False, log=quiet)
    assert "far.txt" not in shelf(out) and choose.survey(src, out)["away"] == [1, 1777]
    assert list(cloud.waiting(src, out)) == [str(src / "far.txt")]
    assert cloud.bring(out, src, lambda *a: None).startswith("1 files")
    far.add("far.txt")
    build(src, out, use_ocr=False, log=quiet)
    pid = shelf(out)["far.txt"]["id"]
    far.clear()                                 # Windows sends it back to the cloud: its book stays, and is not called missing
    build(src, out, use_ocr=False, log=quiet)
    assert shelf(out)["far.txt"]["id"] == pid and "missing" not in shelf(out)["far.txt"] and not missing.load(out)


def test_equal_files_and_small_pictures_do_not_fetch_anything(tmp_path, monkeypatch):
    from papershelf import glance
    for n in ("a.jpg", "b.jpg"):
        (tmp_path / n).write_bytes(b"q" * 300_000)
    d = disk.Disk(tmp_path / "lib")
    d._put(d.look([str(tmp_path)]))
    assert len(d.twins()) == 1
    monkeypatch.setattr(cloud, "only", lambda s: True)
    assert not d.twins() and glance.thumb(tmp_path, tmp_path / "a.jpg", 320) is None and not (tmp_path / "thumbs").exists()


# ---------- what a folder is ----------
def test_a_new_folder_brings_documents_and_pictures_only():
    r = choose.first()
    assert [n for n in ("a.pdf", "b.docx", "c.xlsx", "d.jpg", "e.eml", "f.mjs", "g.py", "h.json", "i.zip", "j.html", "k.xyz") if choose.fits(r, n, 5)] == ["a.pdf", "b.docx", "c.xlsx", "d.jpg", "e.eml"]


def test_pictures_cut_out_of_a_film_are_one_book(tmp_path):
    for n in range(40):
        (tmp_path / f"00h01m{n:02d}s000_1.jpg").write_bytes(b"j")
        (tmp_path / f"page {n:03d}.jpg").write_bytes(b"j")
    packs: list = []
    got = bundles.look(tmp_path, tmp_path / "out", None, packs)
    assert len(got) == 40 and all("page" in p for p in got) and packs[0]["kind"] == "set" and packs[0]["files"] == 40


def test_nothing_is_left_out_in_silence(tmp_path, monkeypatch):
    src, more = tmp_path / "a", tmp_path / "b"
    src.mkdir(), more.mkdir()
    for n in range(6):
        (more / f"{n}.txt").write_text("word " * (n + 1))
    monkeypatch.setattr(library, "MOST", 4)
    monkeypatch.setattr(library, "BIG", 28)
    packs: list = []
    assert len(library.look_all(src, [str(more)], tmp_path / "out", None, packs)) == 4
    assert {p["kind"]: p["files"] for p in packs} == {"big": 1, "old": 1}


# ---------- large libraries ----------
class Memo(NoMemo):
    def __init__(self):
        self.d = {}

    def recall(self, w):
        return dict(self.d.get(w, {}))

    def keep(self, w, rows):
        self.d.setdefault(w, {}).update(rows)


def crowd(n):
    random.seed(3)
    fields = [[f"{a}{b}" for b in ("mel", "tor", "lin", "dra", "pos", "kun", "vay", "zed", "rho", "sil")] for a in ("qua", "bri", "sto", "fle", "gru", "pla", "chi", "dov")]
    papers, counts = [], {}
    for i in range(n):
        f = fields[i % len(fields)]
        papers.append({"id": f"{i:012x}", "title": " ".join(random.sample(f, 2)), "same": []})
        counts[f"{i:012x}"] = {**{w: random.randint(1, 5) for w in random.sample(f, 6)}, **{f"w{random.randint(0, 400)}": 1 for _ in range(12)}}
    return papers, counts


def test_a_new_document_finds_its_kin_without_weighing_all_again():
    papers, counts = crowd(240)
    m, asked = Memo(), []

    def ask(ids=None):
        asked.append(ids)
        return counts if ids is None else {i: counts[i] for i in ids}
    topics.similar(papers[:230], ask, memo=m)
    asked.clear()
    grown = topics.similar(papers, ask, memo=m)
    assert [len(a) for a in asked] == [10]      # only the words of the new ones were asked for
    whole = topics.similar(papers, counts)
    assert grown.keys() == whole.keys()
    for i in list(whole)[230:]:                 # the kin of a new one is of its own field, as when all is weighed at once
        assert {int(x[0], 16) % 8 for x in grown[i]} == {int(i, 16) % 8}
    near = [len({x[0] for x in grown[i]} & {x[0] for x in whole[i]}) / len(whole[i]) for i in whole]
    assert sum(near) / len(near) > .8
    assert any(int(x[0], 16) >= 230 for i in list(whole)[:230] for x in grown[i])      # the older ones learnt about the new ones
    fewer = topics.similar(papers[5:], ask, memo=m)
    assert not any(int(x[0], 16) < 5 for r in fewer.values() for x in r)


def test_what_is_forgotten_is_only_what_belongs_to_the_file(tmp_path):
    with opened(tmp_path) as db:
        db.keep("pair", {"aaa|bbb": "1", "bbb|ccc": "2", "ccc|ddd": "3"})
        db.keep("facts", {i: "x" for i in ("aaa", "bbb", "ccc")})
        db.keep("ideas", {"*": b"x"})
        db.forget(["bbb"])
        assert set(db.recall("pair")) == {"ccc|ddd"} and set(db.recall("facts")) == {"aaa", "ccc"} and db.recall("ideas")
        db.forget([f"n{i}" for i in range(100)])
        assert set(db.recall("facts")) == {"aaa", "ccc"}
