"""Whether everything is ready: the parts, one after the other, and the keys. Nothing is fetched here; the places are played."""
import json
import re
import threading
import time
from pathlib import Path

import pytest

from papershelf import __version__, aide, eyes, hubs, lab, library, locker, minds, pen, post, ready, server, spirit

WEB = Path(ready.__file__).parent / "web"


@pytest.fixture
def srv(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERSHELF_MODELS", str(tmp_path / "home"))
    f = tmp_path / "files"
    f.mkdir()
    (f / "tide.txt").write_text("A tide comes twice a day. The lamp of the harbour shows it.")
    library.build(f, tmp_path / "lib", use_ocr=False, log=lambda *_: None)
    s = server.make_server(tmp_path / "lib", 0)
    s.out, s.getter.pause = tmp_path / "lib", 0
    monkeypatch.setattr(eyes, "own_python", lambda: True)
    s.have, s.fail, s.asked = set(), {}, []
    monkeypatch.setattr(eyes, "ready", lambda: "photos" in s.have)
    monkeypatch.setattr(eyes, "state", lambda: {"can": True, "ready": "photos" in s.have, "size": 332_000_000})
    monkeypatch.setattr(lab, "ready", lambda: "room" in s.have)
    monkeypatch.setattr(pen, "here", lambda x: "pen" in s.have)
    monkeypatch.setattr(s.spirit, "choice", lambda: {"how": "own", "name": "small"} if "mind" in s.have else None)

    def play(part):
        def bring(*a):
            step = a[-1]
            s.asked.append((part, a[0] if part == "mind" else None))
            for k in range(3):
                step(k, 3)
                time.sleep(.01)
            if s.fail.get(part):
                raise ValueError(s.fail[part].pop())
            s.have.add(part)
            return "ok"
        return bring
    for m, n, part in ((eyes, "fetch", "photos"), (s.spirit, "fetch", "mind"), (pen, "fetch", "pen"), (lab, "bring", "room")):
        monkeypatch.setattr(m, n, play(part))
    (tmp_path / "home" / "room").mkdir(parents=True)
    yield s
    s.getter.stop()
    s.server_close()


def row(s, i):
    return next(r for r in ready.about(s, s.out)["rows"] if r["id"] == i)


def settle(s, most=10):
    end = time.monotonic() + most
    while s.getter.on:
        assert time.monotonic() < end
        time.sleep(.01)


def test_a_new_library_is_known_as_new(srv):
    srv.updates._result = lambda root: {"ok": True, "version": "1.6.0", "before": "1.5.0"}
    a = ready.about(srv, srv.out)
    assert a["first"] and not a["new"] and a["version"] == __version__
    ready.do(srv, srv.out, {"do": "uses", "uses": ["research", "mail", "nonsense"]})
    a = ready.about(srv, srv.out)
    assert a["uses"] == ["research", "mail"] and a["less"] == ["code"]
    assert [r["id"] for r in a["rows"] if r.get("part") and r["wanted"]] == ["mind", "near", "pen"]
    ready.do(srv, srv.out, {"do": "done"})
    a = ready.about(srv, srv.out)
    assert not a["first"] and not a["new"] and a["set"]


def test_an_older_library_hears_what_is_new(srv):
    aide.used(srv.out, "quick")
    a = ready.about(srv, srv.out)
    assert not a["first"] and a["new"] and a["before"] == "", "which version it was is not known, so none is named"
    ready.keep(srv.out, version="1.10.0")
    a = ready.about(srv, srv.out)
    assert a["new"] and a["before"] == "1.10.0"
    ready.keep(srv.out, version="")
    srv.updates._result = lambda root: {"ok": True, "version": "1.11.0", "before": "1.6.0"}
    assert ready.about(srv, srv.out)["before"] == "1.11.0", "that update was an earlier one"
    srv.updates._result = lambda root: {"ok": True, "version": __version__, "before": "1.6.0"}
    assert ready.about(srv, srv.out)["before"] == "1.6.0"
    ready.do(srv, srv.out, {"do": "uses", "uses": ["office"]})
    assert ready.state(srv.out)["less"] == [], "tabs that were there stay, unless they are asked for"
    for _ in range(3):
        aide.used(srv.out, "files")
    assert "files" in ready.about(srv, srv.out)["tips"], "who knows a page needs no hint"


def test_what_was_refused_is_not_proposed_again(srv):
    ready.do(srv, srv.out, {"do": "no", "id": "phone"})
    ready.do(srv, srv.out, {"do": "no", "id": "phone"})
    assert ready.about(srv, srv.out)["no"] == ["phone"] and any(r["id"] == "phone" for r in ready.about(srv, srv.out)["rows"]), "it stays on the page"
    ready.do(srv, srv.out, {"do": "again"})
    assert ready.about(srv, srv.out)["no"] == []


def test_parts_come_one_after_the_other(srv):
    ready.do(srv, srv.out, {"do": "bring", "ids": ["pen", "mind", "nonsense"], "mind": "small"})
    settle(srv)
    assert [p for p, _ in srv.asked] == ["pen", "mind"] and srv.asked[1][1] == "small"
    assert row(srv, "pen")["state"] == row(srv, "mind")["state"] == "ok" and row(srv, "photos")["state"] == "get"
    assert srv.getter.wants() == []
    ready.do(srv, srv.out, {"do": "bring", "ids": ["pen"]})
    settle(srv)
    assert len(srv.asked) == 2, "what is here is not fetched again"


def test_a_broken_line_is_tried_again(srv):
    srv.fail["photos"] = ["The download stopped. Check the connection."] * 2
    srv.fail["room"] = ["The site refused the download (503). Try again later."]
    ready.do(srv, srv.out, {"do": "bring", "ids": ["photos", "room", "pen"]})
    settle(srv)
    assert [p for p, _ in srv.asked] == ["photos"] * 3 + ["room", "pen"], "the others still come"
    r = row(srv, "room")
    assert r["state"] == "get" and "503" in r["say"]


def test_it_goes_on_after_a_restart(srv):
    ready.keep(srv.out, want=["pen"])
    g = ready.Getter(srv.out, srv.spirit)
    g.go()
    end = time.monotonic() + 5
    while g.on and time.monotonic() < end:
        time.sleep(.01)
    assert "pen" in srv.have and g.wants() == []


def test_stop(srv, monkeypatch):
    hold = threading.Event()

    def slow(step):
        while True:
            step(1, 9)
            hold.set()
            time.sleep(.01)
    monkeypatch.setattr(eyes, "fetch", slow)
    ready.do(srv, srv.out, {"do": "bring", "ids": ["photos", "pen"]})
    assert hold.wait(5) and row(srv, "photos")["state"] == "busy" and row(srv, "pen")["state"] == "wait"
    ready.do(srv, srv.out, {"do": "stop"})
    settle(srv)
    assert row(srv, "photos")["state"] == "get" and srv.asked == [], "the next one is not begun"


def test_no_room_on_the_disk(srv, monkeypatch):
    monkeypatch.setattr(ready.shutil, "disk_usage", lambda p: type("U", (), {"free": 10_000_000})())
    with pytest.raises(ValueError, match="not enough room"):
        ready.do(srv, srv.out, {"do": "bring", "ids": ["photos"]})
    assert srv.getter.wants() == []


def test_the_keys_are_tried(srv, monkeypatch):
    s, out = srv, srv.out
    assert ready.check(out, s.spirit, s.post) == "There is no key to check."
    locker.put(out, "github", "ghp_" + "a" * 36)
    locker.put(out, "mind-groq", "gsk_" + "b" * 40)
    s.spirit.keep(places={"groq": {"url": "", "model": "m", "models": ["m"]}})
    monkeypatch.setattr(hubs, "who", lambda out: "nora")
    monkeypatch.setattr(minds, "models", lambda *a: ["m"])
    assert ready.check(out, s.spirit, s.post) == "All keys work."
    assert row(s, "github")["state"] == row(s, "keys")["state"] == "ok" and not ready.news(out)

    def no(*a):
        raise ValueError("Groq does not accept this key.")
    monkeypatch.setattr(minds, "models", no)
    assert ready.check(out, s.spirit, s.post) == "1 key does not work."
    r = row(s, "keys")
    assert r["state"] == "bad" and r["say"] == "Groq does not accept this key." and r["act"] == "Get a new key"
    assert any(x["key"] == "key-mind-groq" for x in aide.brief(out)["rows"]), "she says it by herself"
    assert "gsk_" not in (out / "ready.json").read_text() and "gsk_" not in json.dumps(ready.about(s, out)), "no key ever leaves the locker"


def test_a_mail_key_that_broke(srv, monkeypatch):
    monkeypatch.setattr(post, "state", lambda out: {"accounts": [{"id": "a1", "address": "nora@gmail.com", "state": "key", "said": "no"}]})
    r = row(srv, "mail")
    assert r["state"] == "bad" and r["go"] == "mail/accounts" and "nora@gmail.com" in r["say"]


def test_a_new_version_wants_newer_checkers(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERSHELF_MODELS", str(tmp_path))
    p = pen.home("ar")
    p.mkdir(parents=True)
    (p / pen.PACKS["ar"]["need"]).write_text("x")
    assert not pen.stale("ar"), "nothing was written down before 1.11"
    (p / "pack.txt").write_text(pen.PACKS["ar"]["file"])
    assert not pen.stale("ar")
    (p / "pack.txt").write_text("pen-ar-3.1.zip")
    assert pen.stale("ar")


def test_two_downloads_of_one_part_do_not_meet(srv):
    ready.keep(srv.out, want=["mind"])
    h = type("H", (), {"server": srv, "_coming": server.Handler._coming})()
    with pytest.raises(ValueError, match="already on its way"):
        h._coming("mind")
    h._coming("pen")


@pytest.mark.parametrize("said, to", [("is everything ready", "ready"), ("check my keys", "ready"), ("tout est prêt", "ready"), ("هل كل شيء جاهز", "ready"), ("show me around", "tour"), ("how do i start", "tour"), ("fais moi visiter", "tour"), ("what is new in this version", "news")])
def test_she_understands(said, to):
    assert aide.understand(said, spirit._flat(said), "") == {"act": "go", "to": to}


def test_the_walk_points_at_things_that_exist():
    """A button that is renamed must not leave the guide pointing at nothing."""
    js = (WEB / "guide.js").read_text(encoding="utf-8")
    rest = "".join(p.read_text(encoding="utf-8") for p in [*WEB.glob("*.js"), WEB / "index.html"] if p.name != "guide.js" and not p.name.startswith("lang-"))
    for t in re.findall(r'byText\("[^"]+", "([^"]+)"\)', js):
        assert f'"{t}"' in rest, t
    for c in re.findall(r'find: ["\']([^"\']+)', js):
        for w in re.findall(r"[.#]([\w-]+)", c):
            assert re.search(rf'["\'\s.#]{w}["\'\s.]', rest + js.split("function view()")[1]), w
    route = {r.split("/")[0].split("?")[0] for r in re.findall(r'go: "([^"]+)"', js)} | set(re.findall(r'\n\s+\[[\d.]+, "\w+", "[^"]+", "[^"]+", "(\w+)"\]', js))
    for r in route:
        assert re.search(rf'\b{r}\b["\']?:|Views \|\|= {{}}, {{[^}}]*\b{r}\b', rest + js), r
    assert {v for v in re.findall(r"^  \[(\d\.\d+),", js, re.M)} >= {"2.0", "1.11"}


def test_who_agreed_yesterday_is_not_new(srv):
    assert not ready.early(srv.out)
    aide.settings(srv.out, {"read": True})
    assert not ready.early(srv.out), "agreed a moment ago, at the first start"
    d = aide._load(srv.out)
    d["set"]["read"] = "2026-01-01"
    aide._save(srv.out, d)
    assert ready.early(srv.out)
