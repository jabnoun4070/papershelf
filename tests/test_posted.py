"""Pictures from a phone: a promotion that somebody announces, and a photographed cover. Every person and school here is invented."""
import json
import time

import pytest
from test_bonds import W, lib  # noqa: F401  (a fixture)

from papershelf import folk as F
from papershelf import posted

NOW = 1900000000
L = lambda x, y, t, w=300, h=24: [float(x), float(y), float(x + w), float(y + h), t]


def screen(name, *body, age="2w", job="Professeur en i..."):
    return [L(24, 14, "22:25", 50), L(100, 76, "All activity"), L(100, 252, f"{name} • 2nd", 240), L(360, 254, "P+ Connect", 110), L(100, 279, job), L(98, 301, age, 60), *[L(15, 336 + 27 * n, t, 480) for n, t in enumerate(body)]]


@pytest.mark.parametrize("body,want,org", [
    (["I am truly honored and proud to announce my", "promotion to Full Professor in Roof Science,", "specializing in Moss."], "Full Professor in Roof Science", ""),
    (["I'm happy to share that I have been appointed as Dean at Faculté des Toits!"], "Dean", "Faculté des Toits"),
    (["I'm starting a new position as Associate Professor at Université de Belle Rive."], "Associate Professor", "Université de Belle Rive"),
    (["J'ai été promue au grade de Maître de conférences, après de longues années."], "Maître de conférences", ""),
    (["J'ai le plaisir de vous annoncer ma promotion au grade de Professeur."], "Professeur", "")])
def test_what_somebody_says_about_themselves(body, want, org):
    p = posted.post(screen("Selma Ferch", *body), NOW)
    assert p["name"] == "Selma Ferch" and p["post"] == want and p.get("org", "") == org and p["on"] == NOW - 14 * 86400


@pytest.mark.parametrize("body", [["Congratulations to Bruno Aldane, promoted to Full Professor!"], ["I am looking for a new roof."], ["We appointed a new director."], ["My promotion to happiness was slow."]])
def test_other_posts_change_nobody(body):
    assert posted.post(screen("Selma Ferch", *body), NOW) is None


def shelved(out, i, got, **k):
    p = W(i, "x", "Document", what="JPEG picture", size=[540, 1170], **k)
    (out / "papers" / p["id"]).mkdir(exist_ok=True)
    (out / "papers" / p["id"] / "text.json").write_text("[]", encoding="utf-8")
    (out / "papers" / p["id"] / "posted.json").write_text(json.dumps({"v": posted.READ, **got}), encoding="utf-8")
    return p


def test_a_promotion_changes_the_grade_and_keeps_the_house(lib):  # noqa: F811
    from papershelf import bonds
    day = int(time.time()) - 20 * 86400
    d = F.load(lib)
    F.enter(d, F.Index(d), "fold", {"at": int(time.time()), "t": "Un rapport"}, [{"name": "Selma Ferch-Aldane", "post": "Maître de conférences en Informatique (HdR)", "org": "École des Toits", "p": 1}])      # the file was copied later than the post was written
    F._save(lib, d)
    p = shelved(lib, "p", {"post": {"name": "Selma Ferch-Al", "cut": True, "post": "Full Professor in Roof Science", "on": day}, "cover": None})
    rows = bonds.rows_of(lib, p, [])
    assert rows[0]["name"] == "Selma Ferch-Aldane"
    t = (lib / "data" / "library.js").read_text(encoding="utf-8")
    all_ = json.loads(t[t.index("{"):t.rindex("}") + 1])["papers"]
    (lib / "data" / "library.js").write_text("window.LIBRARY=" + json.dumps({"papers": [*all_, p, W("o", "Un rapport", id="old")]}) + ";", encoding="utf-8")
    d = F.load(lib)
    F.enter(d, F.Index(d), "f" + p["id"], {"at": day, "t": "post"}, rows)
    F._save(lib, d)
    c = next(c for c in F.about(lib)["cards"] if c["name"] == "Selma Ferch-Aldane")
    now = [x for x in c["posts"] if not x.get("old")]
    assert [x["post"] for x in now] == ["Full Professor in Roof Science"] and now[0]["org"] == "École des Toits"
    assert next(x for x in c["posts"] if x["post"].startswith("Maître"))["old"] == day
    l = [{**p, "title_source": "document"}]
    posted.settle(lib, l)
    assert l[0]["title"] == "Selma Ferch-Aldane: Full Professor in Roof Science"


def test_a_cut_name_that_fits_two_or_nobody_is_left(lib):  # noqa: F811
    d = F.load(lib)
    assert posted.whole(d, {"name": "Unbekannt Pers", "cut": True}) is None and posted.whole(d, {"name": "Neu Hier", "cut": False})["name"] == "Neu Hier"


def test_a_photographed_cover():
    rows = [L(24, 14, "22:26", 50), L(180, 330, "Institut des Toits de Belle Rive"), L(210, 420, "MÉMOIRE", 110), L(150, 450, "Mastère de Recherche en Informatique", 260), L(220, 515, "Réalisé Par :", 80), L(225, 535, "Tarnow Ivo", 70), L(230, 560, "Sujet :", 50),
            L(60, 620, "Une carte des mousses pour les toits humides", 420, 18), L(250, 640, "du littoral", 40, 18), L(40, 710, "Soutenu le 28/12/2029 devant le jury composé de :", 330, 14), L(500, 700, "17", 20)]
    for n, (a, b, c) in enumerate([("M. BELCOURT Yoris", "Professeur, ISMBR", "Président"), ("Mime FERCH Selma", "Maltre Assistant, ISMBR", "Rapporteur"), ("M. ALDANE Bruno", "Maitre Assistant, ISMBR", "Encadrant")]):
        rows += [L(40, 730 + 20 * n, a, 90, 14), L(180, 730 + 20 * n, b, 130, 14), L(390, 730 + 20 * n, c, 60, 14)]
    c = posted.cover([*rows, L(280, 1010, "Follow", 50)])
    assert {(r["name"], r["role"]) for r in c["rows"]} == {("Tarnow Ivo", "author"), ("BELCOURT Yoris", "president"), ("FERCH Selma", "reviewer"), ("ALDANE Bruno", "supervisor")}
    assert c["work"] == "master" and c["when"] == "2029-12-28" and c["title"].endswith("humides du littoral") and next(r for r in c["rows"] if "FERCH" in r["name"])["as"] == "Maître Assistant, ISMBR"
    assert posted.cover([L(0, 20 * n, "Une ligne de texte") for n in range(9)]) is None


def test_a_picture_is_looked_at_once_and_others_never(lib, monkeypatch):  # noqa: F811
    from papershelf import eyes
    monkeypatch.setattr(eyes, "ready", lambda: False)
    assert posted.read(lib, W("q", "A plan", "Document")) == {} and posted.read(lib, W("q", "A cat", "Picture", what="PNG picture", size=[800, 600])) == {}
    p = shelved(lib, "s", {"post": None, "cover": None})
    assert posted.read(lib, p)["v"] == posted.READ and F._stamp(lib, p) != F.C.READ == F._stamp(lib, W("q", "A plan"))
