"""The research desk, without the internet: answers of the sources are written here in their own form. Titles and people are invented, unless a rule of the source is tested."""
import json
import re
import xml.etree.ElementTree as ET

import pytest

from papershelf import aide, cite, locker, scholar, spirit

LAMP = {"title": ["Tidal lamps for small harbours"], "author": [{"given": "Ada", "family": "Fern"}, {"given": "Noor", "family": "Selmi"}], "published": {"date-parts": [[2021, 3]]}, "container-title": ["Journal of Harbours"], "DOI": "10.1234/JH.1", "volume": "12", "issue": "3", "page": "10-19", "type": "journal-article", "is-referenced-by-count": 7}
GONE = {**LAMP, "title": ["Lamps that cure fog"], "DOI": "10.1234/fog", "updated-by": [{"DOI": "10.1234/notice", "type": "retraction", "updated": {"date-parts": [[2022, 5, 1]]}}, {"DOI": "10.1234/fix", "type": "correction"}]}
FEED = """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">%s</feed>"""
ENTRY = """<entry><id>http://arxiv.org/abs/2101.00001v2</id><published>2021-01-02T00:00:00Z</published><title>Tidal lamps
  for small harbours</title><summary>We light a harbour.</summary><author><name>Ada Fern</name></author><author><name>Noor Selmi</name></author></entry>"""


@pytest.fixture()
def out(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "library.js").write_text("window.LIBRARY=" + json.dumps({"papers": [{"id": "a" * 12, "title": "Tidal lamps for small harbours", "doi": "10.1234/jh.1", "arxiv": "", "kind": "Research paper", "subject": "Lamps", "file": "a.pdf", "pages": [[1, 1]], "items": []}]}) + ";")
    return tmp_path


@pytest.fixture()
def world(monkeypatch):
    """What the sources know. A test can take a source away."""
    w = {"works": {"10.1234/jh.1": LAMP, "10.1234/fog": GONE}, "away": set(), "asked": []}

    def get(url, wait=25):
        w["asked"].append(url)
        host = re.match(r"https://([^/]+)", url)[1]
        if host in w["away"]:
            raise scholar.Away("no answer")
        if host == "api.crossref.org":
            m = re.search(r"/works/([^?]+)", url)
            if m:
                if m[1].lower() not in w["works"]:
                    raise LookupError(url)
                return json.dumps({"message": w["works"][m[1].lower()]}).encode()
            return json.dumps({"message": {"items": list(w["works"].values())}}).encode()
        if host == "export.arxiv.org":
            return (FEED % ENTRY).encode()
        if host == "dblp.org":
            return json.dumps({"result": {"hits": {"hit": [{"info": {"authors": {"author": {"@pid": "1", "text": "Ada Fern 0001"}}, "title": "Tidal lamps for small harbours.", "venue": "CoRR", "volume": "abs/2101.00001", "year": "2021", "type": "Informal and Other Publications", "ee": "https://doi.org/10.48550/arXiv.2101.00001"}}]}}}).encode()
        raise LookupError(url)
    monkeypatch.setattr(scholar, "_get", get)
    return w


def test_one_work_from_three_sources_is_one_row(out, world):
    r = scholar.search(out, "tidal lamps harbours")
    row = r["rows"][0]
    assert row["title"] == "Tidal lamps for small harbours" and sorted(row["from"]) == ["arxiv", "crossref", "dblp"]
    assert row["doi"] == "10.1234/jh.1" and row["arxiv"] == "2101.00001" and row["pdf"].endswith("2101.00001") and row["here"] == "a" * 12
    assert len(r["rows"]) == 2 and r["quiet"] == {}


def test_a_source_that_is_away_is_said(out, world):
    world["away"] = {"dblp.org"}
    r = scholar.search(out, "tidal lamps")
    assert r["quiet"] == {"dblp": "no answer"} and r["rows"]
    world["away"] = {"dblp.org", "api.crossref.org", "export.arxiv.org"}
    with pytest.raises(ValueError):
        scholar.search(out, "tidal lamps")


def test_a_number_names_one_work(out, world):
    assert [r["title"] for r in scholar.search(out, "https://doi.org/10.1234/JH.1")["rows"]] == ["Tidal lamps for small harbours"]
    assert scholar.search(out, "arXiv:2101.00001v2")["rows"][0]["arxiv"] == "2101.00001"
    world["works"].clear()
    assert scholar.one(out, "10.9999/none") is None


def test_a_retraction_is_seen_and_a_correction_is_not():
    assert scholar.of_crossref(GONE)["bad"] == {"what": "retracted", "doi": "10.1234/notice", "year": 2022}
    assert "bad" not in scholar.of_crossref({**LAMP, "updated-by": [{"type": "correction", "DOI": "10.1/x"}]})


@pytest.mark.parametrize("line,state,off", [
    ("A. Fern and N. Selmi. Tidal lamps for small harbours. Journal of Harbours 12(3), 2021. doi:10.1234/jh.1", "good", set()),
    ("A. Fern and N. Selmi. Tidal lamps for small harbours. Journal of Harbours 12(3), 2021.", "add", set()),
    ("A. Fern and N. Selmi. Tidal lamps for small harbours. Journal of Harbours 12(3), 2015. doi:10.1234/jh.1", "off", {"year"}),
    ("K. Moss. Tidal lamps for small harbours. Journal of Harbours 12(3), 2021. doi:10.1234/jh.1", "off", {"author"}),
    ("A. Fern and N. Selmi. Lamps that cure fog. Journal of Harbours, 2021.", "bad", set()),
    ("B. Reed. Quiet engines under a green moon at night. Journal of Moons, 2018.", "none", set()),
    ("Lamp museum. https://example.org/lamps", "skip", set()),
])
def test_what_is_said_of_a_reference(out, world, line, state, off):
    got = scholar.check(out, scholar.read_list(line)[0], {})
    assert got["state"] == state and set(got.get("off") or {}) == off


def test_a_number_of_another_work(out, world):
    r = scholar.read_list("A. Fern and N. Selmi. Tidal lamps for small harbours. Journal of Harbours, 2021. doi:10.1234/fog")[0]
    got = scholar.check(out, r, {})
    assert got["state"] == "off" and got["other"]["title"] == "Lamps that cure fog" and got["work"]["doi"] == "10.1234/jh.1"


def test_no_answer_is_never_a_verdict(out, world):
    world["away"] = {"api.crossref.org", "export.arxiv.org", "dblp.org", "api.openalex.org"}
    for line in ("A. Fern. Tidal lamps for small harbours. 2021. doi:10.1234/jh.1", "A. Fern. Tidal lamps for small harbours. Journal, 2021."):
        assert scholar.check(out, scholar.read_list(line)[0], {}) == {"state": "away"}


def test_a_whole_list_and_its_new_form(out, world, tmp_path):
    text = """[1] A. Fern and N. Selmi. Tidal lamps for small harbours. Journal of Harbours 12(3), 2015.
[2] B. Reed. Quiet engines under a green moon at night. Journal of Moons, 2018.
[3] A. Fern, N. Selmi. Tidal lamps for small harbours. J. Harbours, 2021."""
    rows, f = scholar.read_list(text), scholar.place(out, "0" * 12)
    steps = []
    scholar.doctor(out, rows, f, {"id": "0" * 12}, lambda *a: steps.append(a))
    d = json.loads(f.read_text())
    assert [r["state"] for r in d["rows"]] == ["off", "none", "add"] and d["rows"][2]["again"] == "1" and steps[-1][:2] == (3, 3)
    bib = cite.bibtex(scholar.mended(d))
    assert "year = {2021}" in bib and "doi = {10.1234/jh.1}" in bib and "pages = {10--19}" in bib and "Quiet engines" in bib and "2015" not in bib


def test_lists_in_many_forms():
    assert len(scholar.read_list("@article{a, title={Tidal lamps for small harbours}, year={2021}, author={Fern, Ada}}\n@book{b, title={Moons}, year=2020}")) == 2
    assert [r["n"] for r in scholar.read_list("1. A. Fern. Tidal lamps for small harbours. 2021.\n2. B. Reed. Quiet engines under a green\n moon at night. 2018.")] == ["1", "2"]
    assert len(scholar.read_list("A. Fern. Tidal lamps for small harbours. 2021.\n\nB. Reed. Quiet engines at night. 2018.")) == 2
    assert scholar.read_list("") == []


def test_data_and_open_works():
    d = scholar.of_datacite({"doi": "10.5281/zenodo.1", "titles": [{"title": "lampkit"}], "creators": [{"name": "Fern, Ada", "givenName": "Ada", "familyName": "Fern"}, {"name": "Selmi, Noor"}], "publicationYear": 2022, "publisher": {"name": "Zenodo"}, "types": {"resourceTypeGeneral": "Software"}})
    assert d["authors"] == ["Ada Fern", "Noor Selmi"] and d["year"] == 2022 and d["publisher"] == "Zenodo"
    o = scholar.of_openalex({"id": "https://openalex.org/W1", "doi": "https://doi.org/10.48550/arxiv.2101.00001", "title": "Tidal lamps", "publication_year": 2021, "authorships": [{"author": {"display_name": "Ada Fern"}}], "primary_location": {"source": None}, "best_oa_location": {"pdf_url": "https://arxiv.org/pdf/2101.00001"}, "abstract_inverted_index": {"We": [0], "harbour": [3], "light": [1], "a": [2]}, "cited_by_count": 2, "is_retracted": True})
    assert o["arxiv"] == "2101.00001" and "doi" not in o and o["abstract"] == "We light a harbour" and o["bad"]["what"] == "retracted"


def test_the_first_look_at_a_subject_is_no_news(out, world, monkeypatch):
    rows = [scholar.of_arxiv(ET.fromstring(FEED % ENTRY)[0])]
    monkeypatch.setattr(scholar, "look", lambda *a, **k: [dict(r) for r in rows])
    i = scholar.follow(out, "tidal lamps")["follow"][0]["id"]
    assert scholar.ask(out) == 0 and len(scholar.state(out)["follow"][0]["new"]) == 1
    assert not [r for r in aide.brief(out)["rows"] if r["kind"] == "news"] and scholar.ask(out) == 0
    rows.insert(0, {**rows[0], "title": "Newer tidal lamps", "arxiv": "2612.00001"})
    rows.insert(0, {**rows[0], "title": "Cats", "abstract": "Cats.", "arxiv": "2612.00002"})
    assert scholar.ask(out, every=0) == 1
    assert [r["say"] for r in aide.brief(out)["rows"] if r["kind"] == "news"]
    scholar.read(out, i)
    assert not [r for r in aide.brief(out)["rows"] if r["kind"] == "news"]
    scholar.leave(out, i)
    assert scholar.state(out)["follow"] == []


def test_only_public_places_give_a_pdf(out, tmp_path):
    for u in ("http://example.org/a.pdf", "https://127.0.0.1/a.pdf", "https://localhost/a.pdf", "https://192.168.1.4/a.pdf", "https://[::1]/a.pdf", "file:///etc/passwd", "https://user:pw@example.org/a.pdf"):
        assert not scholar._far(u), u
        with pytest.raises(ValueError):
            scholar.take(out, {"title": "x", "authors": [], "pdf": u}, tmp_path)
    assert not (tmp_path / "Papers").exists()


def test_a_key_is_kept_apart(out):
    locker.put(out, "openalex", "abcdef0123456789wxyz")
    assert locker.get(out, "openalex") == "abcdef0123456789wxyz" and locker.about(out) == {"openalex": {"end": "wxyz"}}
    assert "abcdef0123456789wxyz" not in (out / "keys.json").read_text() and not (out / "keys.json.last").exists()
    from papershelf import vault
    assert "keys.json" not in vault.FILES
    locker.put(out, "openalex", "")
    assert locker.get(out, "openalex") == "" and not (out / "keys.json").exists()


def test_an_address_is_sent_only_when_it_was_given(out):
    assert scholar.state(out)["mail"] == ""
    with pytest.raises(ValueError):
        scholar.settings(out, {"mail": "no address"})
    scholar.settings(out, {"mail": "ada@example.org"})
    assert scholar.MAIL["to"] == "ada@example.org"
    scholar.settings(out, {"mail": ""})
    assert scholar.MAIL["to"] == ""


@pytest.mark.parametrize("said,to", [("find papers about tidal lamps", "research?q=tidal%20lamps"), ("cherche des articles sur les lampes", "research?q=les%20lampes"), ("check my references", "research/check")])
def test_wishes_for_research(said, to):
    assert aide.understand(said, spirit._flat(said), "") == {"act": "go", "to": to}


def test_my_own_papers_are_looked_for_here():
    got = aide.understand("find my papers about lamps", spirit._flat("find my papers about lamps"), "")
    assert got is None or got["act"] != "go"


def test_a_row_of_the_reading_table():
    from papershelf.parts import Doc
    runs = lambda t: [{"t": t}]
    d = Doc(title="x", abstract="We propose a lamp that follows the tide in every small harbour.", pages=4)
    for h, t in (("Data", "The dataset holds 1,240 pictures of lamps from four harbours."), ("Results", "Our lamp achieves 93.5% of the light with half of the power."), ("Limitations", "Our study is limited to harbours without ice, and storms are future work.")):
        d.add("head", level=1, runs=runs(h))
        d.add("par", runs=runs(t), page=2)
    got = scholar.line(d)
    assert "follows the tide" in got["question"][0]["s"] and "1,240" in got["data"][0]["s"] and "93.5%" in got["results"][0]["s"] and got["limits"][0]["p"] == 2


def test_a_name_gives_the_papers_of_that_person(out, world, monkeypatch):
    other = {**LAMP, "title": ["Quality in hospitals"], "author": [{"given": "Naceur", "family": "Selmi"}, {"given": "Noor", "family": "Haddad"}], "DOI": "10.1234/q"}
    third = {**LAMP, "title": ["Fog horns of the north"], "author": [{"given": "N.", "family": "Selmi"}], "DOI": "10.1234/horn", "published": {"date-parts": [[2024]]}}
    world["works"].update({"10.1234/q": other, "10.1234/horn": third})
    r = scholar.search(out, "selmi noor")
    assert [x["title"] for x in r["rows"]] == ["Fog horns of the north", "Tidal lamps for small harbours", "Lamps that cure fog"], "other people of the same family are left out"
    assert any("query.author" in u for u in world["asked"]) and r["by"] == "selmi noor"
    assert "Quality in hospitals" in [x["title"] for x in scholar.search(out, "selmi noor", person=False)["rows"]]


def test_a_profile_gives_all_its_works(out, world, monkeypatch):
    asked = []

    def alex(o, path, **q):
        asked.append((path, q))
        if path == "authors":
            return {"results": [{"id": "https://openalex.org/A5000000001", "display_name": "Noor Selmi", "orcid": "https://orcid.org/0000-0000-0000-0001", "works_count": 1, "cited_by_count": 4, "last_known_institutions": [{"display_name": "Harbour College"}], "topics": [{"display_name": "Lamps"}]},
                                {"id": "https://openalex.org/A5000000002", "display_name": "Naceur Selmi", "works_count": 90}]}
        return {"results": [{"title": "Tidal lamps for small harbours", "doi": "https://doi.org/10.1234/jh.1", "publication_year": 2021, "authorships": [{"author": {"display_name": "Noor Selmi"}}], "cited_by_count": 4, "type": "article"}]}
    monkeypatch.setattr(scholar, "_alex", alex)
    r = scholar.search(out, "Noor Selmi")
    assert [p["name"] for p in r["people"]] == ["Noor Selmi"] and r["people"][0]["where"] == ["Harbour College"] and r["people"][0]["orcid"] == "0000-0000-0000-0001"
    assert asked[1][1]["filter"] == "author.id:A5000000001" and [x["doi"] for x in r["rows"] if x["title"].startswith("Tidal")] == ["10.1234/jh.1"]
    one = scholar.by(out, "Noor Selmi", "A5000000001")
    assert len(one["rows"]) == 1


def test_what_is_a_name():
    for t in ("Ada Fern", "fern ada", "A. Fern", "El Ghazali, Ahmed", "ليلى نور", "José María Núñez"):
        assert scholar.named(t), t
    for t in ("speech emotion recognition", "lamps", "graph attention", "tidal lamps for small harbours", "10.1234/x", "covid 19"):
        assert not scholar.named(t), t
    assert scholar.is_by(["Zoé Müller"], "muller zoe") and scholar.is_by(["Z. Müller"], "Zoe Muller") and not scholar.is_by(["Zoe Zoe"], "Zoe Muller") and not scholar.is_by(["Z. M."], "Zoe Muller")


def test_a_name_that_wrote_nothing_is_looked_for_as_words(out, world):
    r = scholar.search(out, "harbour lamps")
    assert r["rows"] and "by" not in r
