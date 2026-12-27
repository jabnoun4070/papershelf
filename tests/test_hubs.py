"""GitHub and Hugging Face, against a small invented world that answers as they do. Nothing leaves this computer."""
import csv
import json
import time

import pytest
from fake_hub import GGUF, World

from papershelf import aide, hubs, lab, locker, power, spirit, vault

NAME = "ada-fern/lamps"
KEY = "ghp_" + "a" * 36


@pytest.fixture
def world(monkeypatch, tmp_path):
    w = World()
    monkeypatch.setattr(hubs.urllib.request, "urlopen", w.open)
    monkeypatch.setattr(hubs.time, "sleep", lambda s: None)
    monkeypatch.setenv("PAPERSHELF_MODELS", str(tmp_path / "home"))
    w.out, w.folder = tmp_path / "lib", tmp_path / "files"
    w.out.mkdir()
    w.folder.mkdir()
    return w


def test_programs(world):
    r = hubs.repos(world.out, "harbour lamps", "stars", "Python")
    assert r["rows"][0]["id"] == NAME and r["rows"][0]["licence"] == "MIT" and r["rows"][0]["stars"] == 1234
    assert "language%3APython" in world.asked[-1] and "sort=stars" in world.asked[-1]
    assert hubs.repos(world.out, "https://github.com/ada-fern/lamps/tree/main")["rows"][0]["id"] == NAME
    with pytest.raises(ValueError):
        hubs.repos(world.out, "  ")
    d = hubs.repo(world.out, NAME)
    assert d["newest"]["name"] == "v1.0" and [f["path"] for f in d["files"]] == ["README.md", "nb/lamps.ipynb"], "what cannot be read is not listed"
    assert "Lamps" in d["readme"]
    for bad in ("", "a", "../b", "a/b/c", "a/b?x"):
        with pytest.raises(ValueError):
            hubs.repo(world.out, bad)
    with pytest.raises(ValueError, match="private"):
        hubs.repo(world.out, "ada-fern/gone")


def test_bring_a_program(world):
    say = hubs.take_repo(world.out, world.folder, NAME, "main")
    assert "From GitHub" in say and (world.folder / "From GitHub" / "ada-fern - lamps.zip").read_bytes()[:2] == b"PK"
    hubs.take_repo(world.out, world.folder, NAME, "main", "nb/lamps.ipynb")
    f = next((world.folder / "From GitHub").rglob("lamps.ipynb"))
    d = lab.begin(f, f.name)
    assert "gone" in lab.scan(d["cells"][1]["src"])
    for name, branch, path in ((NAME, "main", "../../x"), ("x", "main", ""), (NAME, "a b", ""), (NAME, "", "")):
        with pytest.raises(ValueError):
            hubs.take_repo(world.out, world.folder, name, branch, path)
    assert not [p for p in world.folder.rglob("*.part")]


def test_too_large_leaves_nothing(world, monkeypatch):
    with pytest.raises(ValueError, match="too large"):
        hubs._save(hubs.raw(NAME, "main", "README.md"), world.folder / "a.md", lambda *a: None, most=10)
    assert not list(world.folder.iterdir())


@pytest.mark.parametrize("code, word", [(403, "limit"), (429, "limit"), (500, "problem of its own"), (422, "other words")])
def test_when_they_refuse(world, code, word):
    world.away = code
    with pytest.raises(ValueError, match=word):
        hubs.repos(world.out, "lamps")


def test_the_key(world):
    with pytest.raises(ValueError, match="password"):
        hubs.key(world.out, "my password")
    assert not [u for u in world.asked if "user" in u], "what is no key is never sent"
    assert hubs.key(world.out, f" {KEY}\n") == "nora"
    hubs.repos(world.out, "lamps")
    assert world.heads[-1]["Authorization"] == f"Bearer {KEY}"
    hubs.hub(world.out, "models", "lamp")
    assert KEY not in json.dumps(world.heads[-1]), "the key of GitHub goes to GitHub alone"
    hubs.peek(NAME, "main", "README.md")
    assert KEY not in "".join(p.read_text(errors="replace") for p in world.out.rglob("*.json") if p.name != "locker.json")
    go = hubs.gist(world.out, "Tide", "tide.ipynb", "{}")
    assert go == "https://colab.research.google.com/gist/nora/abc123/tide.ipynb" and world.sent[0]["public"] is False
    hubs.key(world.out, "")
    assert not locker.get(world.out, "github")
    with pytest.raises(ValueError, match="needs a key"):
        hubs.gist(world.out, "Tide", "tide.ipynb", "{}")
    world.away = 401
    with pytest.raises(ValueError, match="does not accept"):
        hubs.key(world.out, KEY)
    assert not locker.get(world.out, "github")


def test_follow(world):
    hubs.follow(world.out, NAME)
    assert hubs.look(world.out) == [], "asked a moment ago"
    d = hubs.state(world.out)
    old = lambda: vault.save(world.out / "hubs.json", {**hubs.state(world.out), "looked": 1})
    assert d["repos"][NAME]["tag"] == "v1.0"
    old()
    assert hubs.look(world.out) == [], "nothing new"
    old()
    world.tag = "v2.0"
    assert hubs.look(world.out) == [{"id": NAME, "tag": "v2.0"}]
    (world.out / "data").mkdir()
    (world.out / "data" / "library.js").write_text('window.LIBRARY = {"papers": []};')
    r = next(x for x in aide.brief(world.out)["rows"] if x["kind"] == "news")
    assert r["say"] == f"There is a new version of {NAME}: v2.0." and "ada-fern%2Flamps" in r["act"][1]
    hubs.seen(world.out, NAME)
    assert not [x for x in aide.brief(world.out)["rows"] if x["kind"] == "news"]
    old()
    world.away = 500
    hubs.look(world.out)
    assert time.time() - hubs.state(world.out)["looked"] > 5 * 86400, "after a failure it asks again the next day, not the next week"
    hubs.follow(world.out, NAME, False)
    n = len(world.asked)
    assert hubs.look(world.out) == [] and len(world.asked) == n, "who follows nothing asks nothing"


def test_models(world, monkeypatch):
    monkeypatch.setattr(power, "memory", lambda: (24.0, 12.0))
    r = hubs.hub(world.out, "models", "lamp", "likes", "fr")["rows"][0]
    assert r["id"] == "ada-fern/tiny-lamp" and r["licence"] == "apache-2.0" and "sort=likes" in world.asked[-1]
    c = hubs.card(world.out, "models", r["id"])
    assert c["readme"].strip().startswith("# Card") and [(m["path"], m["fits"]) for m in c["minds"]] == [("tiny-q4.gguf", "easy"), ("huge.gguf", "no")] and c["papers"] == ["2401.00001"]
    with pytest.raises(ValueError):
        hubs.hub(world.out, "spaces", "x")
    with pytest.raises(ValueError, match="private"):
        hubs.card(world.out, "models", "ada-fern/none")


def test_fits(monkeypatch):
    monkeypatch.setattr(power, "memory", lambda: (8.0, 4.0))
    assert [lab.fits(int(g * 1e9)) for g in (.5, 3, 9)] == ["easy", "tight", "no"]


def test_rows_of_a_dataset(world):
    n = "ada-fern/lamp-words"
    assert hubs.splits(world.out, n)[0]["n"] == 130
    r = hubs.rows(world.out, n, "default", "train", 0, 25)
    assert r["head"] == ["text", "label", "pic"] and r["rows"][1] == ["=lampe 1", "bright", "[picture]"] and len(r["rows"]) == 25
    say = hubs.take_rows(world.out, world.folder, n, "default", "train", 5000, lambda *a: None)
    f = next((world.folder / "From Hugging Face").glob("*.csv"))
    got = list(csv.reader(open(f, encoding="utf-8-sig", newline="")))
    assert f.name in say and len(got) == 131 and got[1][0] == "'=lampe 0", "a cell never becomes a formula in Excel"


def test_a_mind_is_checked(world, monkeypatch, tmp_path):
    monkeypatch.setattr(power, "memory", lambda: (24.0, 12.0))
    with pytest.raises(ValueError, match="more memory"):
        hubs.take_mind(world.out, None, "ada-fern/tiny-lamp", "huge.gguf", lambda *a: None)
    with pytest.raises(ValueError):
        hubs.take_mind(world.out, None, "ada-fern/tiny-lamp", "other.gguf", lambda *a: None)
    assert len(GGUF) == 5004


def test_the_code_of_a_paper(world):
    r = hubs.of_paper(world.out, "Lamps for small harbours", "arXiv:2401.00001v2")
    assert r["code"][0]["id"] == NAME and r["code"][0]["sure"] and len([x for x in r["code"] if x["id"] == NAME]) == 1
    assert r["models"][0]["id"] == "ada-fern/tiny-lamp" and r["datasets"][0]["id"] == "ada-fern/lamp-words" and r["quiet"] == []
    r = hubs.of_paper(world.out, "zzz", "", "The code is at https://github.com/ada-fern/\nlamps. We used github.com/ada-fern/gone too.")
    assert [(x["id"], x["sure"], x["named"]) for x in r["code"]] == [(NAME, False, True)]
    assert hubs.named("github.com/a/b.git, github.com/c/d. github.com/c/d") == ["c/d", "a/b"]
    world.away = 500
    r = hubs.of_paper(world.out, "Lamps for small harbours", "2401.00001")
    assert not r["code"] and r["quiet"], "who did not answer is named"


@pytest.mark.parametrize("said, to", [
    ("run this code", "code/open?book=b1"), ("lance ce code", "code/open?book=b1"), ("شغل هذا الكود", "code/open?book=b1"), ("find the code of this paper", "code/paper?id=b1"), ("trouve le code de cet article", "code/paper?id=b1"),
    ("new notebook", "code"), ("ouvre un carnet python", "code"), ("دفتر جديد", "code"), ("find code for image segmentation", "code/github?q=image%20segmentation"), ("find a dataset about bird songs", "code/hub?kind=datasets&q=bird%20songs"),
    ("cherche des données sur la météo", "code/hub?kind=datasets&q=meteo"), ("find a model for translation", "code/hub?q=translation"), ("find papers about bird songs", "research?q=bird%20songs")])
def test_warqa_understands(said, to):
    assert aide.understand(said, spirit._flat(said), "b1") == {"act": "go", "to": to}


@pytest.mark.parametrize("said", ["find my code about lamps", "where is my notebook", "show the code of the exam", "run a report"])
def test_warqa_does_not_overreach(said):
    r = aide.understand(said, spirit._flat(said), "")
    assert not r or not str(r.get("to", "")).startswith("code/")
