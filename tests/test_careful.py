"""Citations that need a second look. Works, people and journals are invented; the sources answer in their own form, without the internet."""
import json
import time

import pytest

from papershelf import aide, careful, refs, scholar
from test_scholar import GONE, LAMP, out, world  # noqa: F401

A, B = "a" * 12, "b" * 12
GOOD = "[1] A. Fern and N. Selmi. Tidal lamps for small harbours. Journal of Harbours, 12(3):45–67, 2021. doi:10.1234/jh.1"
LOST = "[2] K. Marsh and L. Reed. A deep network for counting imaginary lighthouses. Journal of Invented Optics, 9(2):11–29, 2023."
BOOK = "[3] P. Stone. The complete handbook of lamps and harbours in winter. Lantern Press, 2nd edition, 1998."
DEAD = "[4] A. Fern and N. Selmi. Lamps that cure fog. Journal of Harbours, 2021. doi:10.1234/fog"


def rows(*l):
    return [{"n": str(n), "x": x.split("] ", 1)[1], **refs.parse(x.split("] ", 1)[1])} for n, x in enumerate(l, 1)]


@pytest.fixture
def net(world, monkeypatch):
    """OpenAlex knows two journals, and nothing else."""
    J = {"1234-5678": {"display_name": "Journal of Harbours", "is_core": True, "is_in_doaj": False, "is_oa": False, "works_count": 900, "summary_stats": {"h_index": 80}},
         "9999-0001": {"display_name": "Global Lamp Archives", "is_core": False, "is_in_doaj": False, "is_oa": True, "works_count": 5200, "summary_stats": {"h_index": 6}}}
    world["journals"], world["alex"] = J, []

    def alex(o, path, **q):
        world["alex"].append(path)
        if "alex" in world["away"]:
            raise scholar.Away("key")
        if path.startswith("sources/issn:"):
            if path[13:] not in J:
                raise LookupError(path)
            return J[path[13:]]
        return {"results": []}
    monkeypatch.setattr(scholar, "_alex", alex)
    return world


def test_what_is_suspicious_and_what_is_ordinary(out, net):
    careful.study(out, rows(GOOD, LOST, BOOK, DEAD), scholar.place(out, A), {"id": A, "title": "Harbours", "book": A}, lambda *a: None)
    d = json.loads(scholar.place(out, A).read_text())
    got = {r["n"]: (r.get("sus") or {}).get("level") for r in d["rows"]}
    assert got == {"1": None, "2": "doubt", "3": None, "4": "bad"}, "a book that Crossref does not know is ordinary"
    assert d["rows"][1]["sus"]["why"] == "unknown" and d["rows"][3]["sus"]["why"] == "retracted"
    n = [r for r in aide.brief(out)["rows"] if r["kind"] == "cite"]
    assert len(n) == 1 and n[0]["book"] == A and n[0]["say"].startswith("2 references") and "1 withdrawn or retracted" in n[0]["why"] and "1 that may not exist" in n[0]["why"]


def test_no_answer_is_no_suspicion(out, net):
    net["away"] |= {"api.crossref.org", "export.arxiv.org", "dblp.org", "alex"}
    careful.study(out, rows(GOOD, LOST), scholar.place(out, A), {"id": A, "title": "Harbours", "book": A}, lambda *a: None)
    d = json.loads(scholar.place(out, A).read_text())
    assert not any(r.get("sus") for r in d["rows"]) and not [r for r in careful.news(out) if r["kind"] == "cite"]


@pytest.mark.parametrize("x", ["Conf. Autom. Face Gesture. pp. 46–53, 2000.", "Lamp, 2019, 643–649", "S. Reed. Lamps. Journal of X, 2020.", "ا. علي. دراسة حول مصابيح الموانئ الصغيرة في البحر المتوسط. مجلة العلوم، 2020."])
def test_half_an_entry_accuses_nobody(x):
    assert careful.weigh({"state": "none", "x": x, **refs.parse(x)}) is None


def test_a_journal_is_described_and_not_judged(out, net):
    memo = {}
    assert careful.journal(out, "1234-5678", memo) == []
    assert careful.journal(out, "9999-0001", memo) == ["core", "doaj", "cited"]
    assert careful.journal(out, "0000-0000", memo) == ["unlisted"]
    n = len(net["alex"])
    assert careful.journal(out, "9999-0001", memo) and len(net["alex"]) == n, "nobody is asked twice"
    net["away"].add("alex")
    assert careful.journal(out, "1111-1111", {}) == []
    assert careful.weigh({"state": "good", "signs": ["core"]}) is None and careful.weigh({"state": "good", "signs": ["core", "doaj"]})["level"] == "look"


def test_nothing_goes_out_before_the_reader_said_yes(out, net):
    (out / "papers" / A).mkdir(parents=True)
    (out / "papers" / A / "refs.json").write_text(json.dumps(rows(GOOD, LOST, BOOK, DEAD)))
    assert careful.go(out) == "" and not net["asked"]
    assert [r["key"] for r in careful.news(out)] == ["refs-ask"]
    careful.auto(out, False)
    assert careful.go(out) == "" and not net["asked"] and careful.news(out) == []
    careful.auto(out, True)
    assert careful.go(out) == A and net["asked"]
    assert careful.go(out) == "", "a list that was looked at is left in peace"


def test_the_paper_that_is_open_comes_first_and_a_private_one_never(out, net):
    data = out / "data" / "library.js"
    p = {"title": "x", "doi": "", "arxiv": "", "kind": "Research paper", "added": "2031-01-01"}
    data.write_text("window.LIBRARY=" + json.dumps({"papers": [{**p, "id": A}, {**p, "id": B, "added": "2030-01-01"}, {**p, "id": "c" * 12, "private": True}]}) + ";")
    for i in (A, B, "c" * 12):
        (out / "papers" / i).mkdir(parents=True)
        (out / "papers" / i / "refs.json").write_text(json.dumps(rows(GOOD, LOST, BOOK, DEAD)))
    (out / "user.json").write_text(json.dumps({B: {"page": 2, "last": "2031-02-02T10:00"}}))
    assert careful.turn(out)["id"] == B
    careful._keep(out, lambda d: d["done"].update({B: {"on": time.time(), "n": 4, "title": "x"}}))
    assert careful.turn(out)["id"] == A
    careful._keep(out, lambda d: d["done"].update({A: {"on": time.time(), "n": 4, "title": "x"}}))
    assert careful.turn(out) is None


def test_entries_that_ran_into_each_other_are_cut_apart():
    one = "N. Marsh, A. Reed, A study of lamps in fog, in: 2nd Int. Conf. Lamps LAMP 2017, 2017: pp. 1132–1136. doi:10.1109/LAMP.2017.80. A. Oliver, C. Pine, S. Mont, Testing of a harbour with small screens, Comput. Harb. Med. 43 (2013) 2205–2213. doi:10.1016/j.harb.2013.10.010. Y. Yang, X. Lee, Boats that think, Neural Harb. 18 (2019) 819–829. doi:10.1109/tn.2019.1. Zed Fern received his Bachelor degree in Lamp University. He is a lecturer in 2002."
    got = refs.again([{"n": "4", "x": one, **refs.parse(one)}])
    assert [(r["n"], r["a"], r["year"], r["doi"]) for r in got] == [("4", "Marsh", 2017, "10.1109/lamp.2017.80"), ("5", "Oliver", 2013, "10.1016/j.harb.2013.10.010"), ("6", "Yang", 2019, "10.1109/tn.2019.1")]


def test_pages_are_no_years():
    assert refs.parse("Y. Marsh, “Closing the gap between lamps and boats,” in 2014 Conference on Lamps, 2014, pp. 1701–1708.")["year"] == 2014


def test_a_publisher_writes_it_before_the_title():
    w = scholar.of_crossref({**LAMP, "title": ["RETRACTED: Tidal lamps for small harbours"]})
    assert w["title"].startswith("Tidal lamps") and w["bad"]["what"] == "retracted"
    assert not scholar.of_crossref(LAMP).get("bad")


def test_a_conference_paper_that_only_dblp_knows_is_no_ghost(out, world, monkeypatch):
    monkeypatch.setattr(scholar, "look", lambda o, source, text, **k: [{"title": "Lamps that answer questions about boats", "authors": ["Kim Marsh"], "year": 2024, "venue": "NeurIPS"}] if source == "dblp" else [])
    monkeypatch.setattr(scholar, "_arxiv", lambda **q: [])
    r = scholar.read_list("K. Marsh. Lamps that answer questions about boats. In Proc. NeurIPS, 2024.")[0]
    got = scholar.check(out, r, {})
    assert got["state"] == "good" and careful.weigh({**r, **got}) is None
