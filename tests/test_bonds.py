"""What ties people together: juries, papers, citations, posts in families, logos. Every person, paper and school here is invented."""
import json

import pytest

from papershelf import bonds as B
from papershelf import folk as F
from papershelf import folkask as Q
from papershelf import naming, people
from papershelf.spirit import _flat

E_ = lambda e, f, a=None: e
W = lambda i, t, kind="Research paper", **k: {"id": i * 12, "title": t, "file": f"{i}.pdf", "kind": kind, "what": "PDF", "authors": [], "year": 2030, "pages": [[1, 1]], "keywords": [], "abstract": "", "items": [], "changed": 1900000000, **k}


@pytest.fixture
def lib(tmp_path):
    out = tmp_path / "lib"
    (out / "data").mkdir(parents=True)
    P = [W("a", "Mosses on the roofs of the coast", "Book", pages=[[1, 1]] * 90), W("b", "A survey of wet roofs", authors=["Selma Ferch", "Bruno Aldane"]), W("c", "Lichens and light", authors=["Ivo Tarnow", "Greta Sandvik"]), W("d", "Selma Ferch", "Administrative"),
         W("e", "Plan des salles", "Document", file="From mail/Orlane Vastel/plan.pdf")]
    (out / "data" / "library.js").write_text("window.LIBRARY=" + json.dumps({"papers": P}) + ";", encoding="utf-8")
    (out / "data" / "links.js").write_text("window.LINKS=" + json.dumps({"works": [{"t": "ROOFNET: a corpus of roofs", "a": "Tarnow", "year": 2021, "by": ["a" * 12, "b" * 12]}]}) + ";", encoding="utf-8")
    for p in P:
        d = out / "papers" / p["id"]
        d.mkdir(parents=True)
        (d / "text.json").write_text("[]", encoding="utf-8")
        (d / "refs.json").write_text("[]", encoding="utf-8")
    put = lambda i, n, x: (out / "papers" / (i * 12) / n).write_text(json.dumps(x), encoding="utf-8")
    row = lambda n, r, a="": {"name": n, "role": r, "as": a, "box": [0, 0, 1, 1]}
    put("a", "cover.json", {"v": people.READ, "p": 1, "title": "", "place": "", "when": "2025-2026", "work": "phd", "rows": [row("Bruno ALDANE", "author"), row("Selma FERCH", "supervisor", "Professor, ISMBR"), row("Yoris BELCOURT", "president", "MC, École des Toits"), row("Maëlle Morlou", "examiner", "MA HDR, ISMBR")]})
    put("d", "cover.json", {"v": people.READ, "p": 1, "work": "cv", "rows": [row("Selma Ferch", "cv")]})
    put("d", "text.json", [{"p": 1, "l": [[0, 0, 1, 1, "Publications: M. Morlou, S. Ferch, “Slates in the wind”, 2024."]]}])
    put("a", "refs.json", [{"x": "S. Ferch and M. Morlou, “Rain on slate roofs,” Journal of Roofs, 2021.", "p": 80, "t": "Rain on slate roofs"}, {"x": "Aldane, B. (2022). Moss maps. Roof Letters.", "p": 81}, {"x": "S. Ferchmann, “No relation,” 2020.", "p": 82}])
    put("c", "refs.json", [{"x": "Belcourt, Y., “Tiles,” 2019.", "p": 9}])
    d = F.load(out)
    ix = F.Index(d)
    for p in P:
        F.enter(d, ix, "f" + p["id"], {"at": p["changed"], "t": p["title"], **({"cls": "paper"} if p["id"][0] in "bc" else {})}, B.rows_of(out, p, []))
    F.enter(d, ix, "m1", {"at": 1900000100, "t": "Salles", "addr": "orlane.vastel@ismbr.example"}, [{"name": "Orlane Vastel", "post": "Secrétaire générale, Responsable du service des examens", "org": "Institut Supérieur des Mousses de Belle Rive (ISMBR)", "mails": ["orlane.vastel@ismbr.example"], "own": 1}])
    d["v"] = F.C.READ
    F._save(out, d)
    (out / "logos").mkdir()
    item = lambda n, **k: {"name": n, "guess": "", "yours": False, "sure": True, "own": False, "px": [90, 90], "plain": False, **k}
    (out / "logos" / "logos.json").write_text(json.dumps({"items": {"0" * 12: item("ISMBR"), "1" * 12: item("Bluebell"), "2" * 12: item("", guess="École des Toits", sure=False)}}), encoding="utf-8")
    return out


card = lambda b, n: next(c for c in b["cards"] if c["name"] == n)


def say(out, q):
    r = Q.asked(out, q, _flat(q))
    return "\n".join(e.get("say", "") for e in Q.answer(r, E_)) if r else ""


def test_a_jury_stands_in_the_book(lib):
    b = F.about(lib)
    s = card(b, "Selma Ferch")
    assert {(w["role"], w["b"][0]) for w in s["works"]} == {("supervisor", "a"), ("author", "b"), ("cv", "d")} and s["ring"] == "in"
    assert [r["s"] for r in s["roles"]] == ["prof"] and [r["s"] for r in card(b, "Yoris Belcourt")["roles"]] == ["mc"] and [r["s"] for r in card(b, "Maëlle Morlou")["roles"]] == ["ma"]
    assert card(b, "Greta Sandvik")["ring"] == "far"
    d = F.of_doc(lib, "a" * 12)
    assert [x["name"] for x in d["who"] if x["role"] == "author"] == ["Bruno Aldane"] and {x["name"] for x in d["cites"]} == {"Selma Ferch", "Maëlle Morlou"} and any(x["logo"] for x in d["places"])


def test_two_posts_are_two_families(lib):
    o = card(F.about(lib), "Orlane Vastel")
    assert [(r["c"], r["s"]) for r in o["roles"]] == [("run", "general"), ("run", "head")]
    assert [f["t"] for f in o["files"]] == ["Plan des salles"]
    c = {"posts": [{"post": "Professeur, Directeur du département, Coordinateur du mastère de toiture", "unit": "", "org": "ISMBR", "g": "lead"}], "does": [{"t": "Toits", "s": "f1"}]}
    assert [r["s"] for r in B.roles(c, F.rank)] == ["prof", "lead", "head"]
    assert [B.sub(p, "", F.rank(p)[0]) for p in ("Maître assistant", "Assistant Professor", "Professeur des universités", "PhD Student", "Chercheuse", "Enseignant contractuel", "Étudiante en génie")] == ["ma", "ma", "prof", "doc", "res", "assist", "student"]


def test_who_cites_whom(lib):
    b = F.about(lib)
    n = {c["id"]: c["name"] for c in b["cards"]}
    assert {(n[x["who"]], x["from"][0], bool(x.get("own"))) for x in b["cites"]} == {("Selma Ferch", "a", False), ("Maëlle Morlou", "a", False), ("Bruno Aldane", "a", True), ("Yoris Belcourt", "c", False)}
    assert [{n[x["of"]], n[x["who"]]} for x in b["cvs"]] == [{"Selma Ferch", "Maëlle Morlou"}]
    kinds = {t["kind"] for t in F.ties(lib, card(b, "Selma Ferch")["id"])["through"]}
    assert {"work", "paper", "cited", "cv", "place"} <= kinds


def test_a_cv_with_its_numbers_is_still_a_cv(lib):
    was = [{"name": "Selma FERCH", "phones": ["70 111 222"], "p": 1}]
    got = B.rows_of(lib, next(p for p in F._papers(lib).values() if p["id"][0] == "d"), was)
    assert len(got) == 1 and got[0]["role"] == "cv" and got[0]["phones"] == ["70 111 222"]


def test_a_first_name_is_no_family_name():
    one = lambda n, i: {"id": i, "name": n, "ring": "in", "works": [], "roles": [{"c": "teach", "s": "teach"}]}
    given = B._given([one("Mohamed Salhi", "1"), one("Mohamed Trabsi", "2")])
    assert given == {"mohamed"} and not list(B._spots("a. mohamed, wav maps", "Mohamed Ali Salhi", given)) and list(B._spots("m. salhi, wav maps", "Mohamed Salhi", given))
    assert not list(B._spots("m. i. ahmed, a grammar", "Imen Ben Ahmed")) and not list(B._spots("m. el ayadi, a survey", "Mounir Ayadi"))


def test_logos_of_houses(lib):
    b = F.about(lib)
    logo = {x["name"]: x["logo"][:1] for x in b["places"] if x["logo"]}
    assert set(logo.values()) == {"0", "2"}
    name = next(x["name"] for x in b["places"] if x["logo"][:1] == "0")
    F.do(lib, {"do": "logo", "place": name, "logo": ""})
    assert not next(x for x in F.about(lib)["places"] if x["name"] == name)["logo"]
    F.do(lib, {"do": "logo", "place": name, "logo": "1" * 12})
    assert next(x for x in F.about(lib)["places"] if x["name"] == name)["logo"] == "1" * 12


@pytest.mark.parametrize("q,want,never", [
    ("Who cites Selma Ferch?", "Mosses on the roofs", "Lichens"), ("Whom does Bruno Aldane cite?", "Maëlle Morlou", "Belcourt"), ("Which papers cite ROOFNET?", "cited in 2", "Lichens"),
    ("Who wrote papers with Selma Ferch?", "Bruno Aldane", "Tarnow"), ("who works on roofs?", "Selma Ferch", "Greta"), ("maîtres de conférences", "Yoris Belcourt", "Selma"), ("professors at ISMBR", "Selma Ferch", "Yoris")])
def test_questions(lib, q, want, never):
    t = say(lib, q)
    assert want in t and never not in t


@pytest.mark.parametrize("q", ["cite this paper in APA", "how do I cite a website", "when does the exam start", "who works", "write a paper with me"])
def test_other_questions_go_on(lib, q):
    assert not (Q.asked(lib, q, _flat(q)) or {}).get("bond")


def test_the_covers_answer_without_a_yes(lib):
    q = "who supervised the thesis of Bruno Aldane?"
    t = next(iter(people.answer(people.asked(lib, q, _flat(q)), E_)))["say"]
    assert "Selma Ferch" in t and "Tarnow" not in t


def test_what_the_reader_says_about_a_cover_counts(lib):
    rows = [{"name": "Bruno Aldane", "role": "author"}, {"name": "Selma Ferch", "role": "reviewer"}]
    people.keep(lib, "a" * 12, rows, {"title": "Mosses", "when": "", "work": "phd", "place": ""})
    F._MADE.clear()
    F.reread(lib, "a" * 12)
    b = F.about(lib)
    assert next(w["role"] for w in card(b, "Selma Ferch")["works"] if w["b"][0] == "a") == "reviewer"
    assert not any(w["b"][0] == "a" for w in next((c for c in b["cards"] if c["name"] == "Yoris Belcourt"), {}).get("works", []))
    people.do(lib, {"do": "no", "id": "a" * 12})


def test_authors_without_cities_and_streets():
    text = "Roofs in the rain\nSelma Ferch1, Bruno Aldane2, Björn W. Halme Æ Ivo Tarnow\n1 Department of Roofs, Belle Rive University, San Tilo, USA\n2 4615 Slate Ave, Port Clair, CA 94110, USA\nSenior Member, IEEE"
    assert naming.writers(["Selma Ferch", "Bruno Aldane", "Björn W. Halme", "Björn W.", "San Tilo", "Slate Ave", "Port Clair", "Senior Member", "Æ Ivo Tarnow Æ"], text) == ["Selma Ferch", "Bruno Aldane", "Björn W. Halme", "Ivo Tarnow"]
