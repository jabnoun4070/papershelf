"""Places, names and products that are written in many ways, and what the orders say together. Every client and shop here is invented."""
from collections import Counter

import pytest
from test_business import HEAD, D, L, book, see

from papershelf import business as B
from papershelf import market as M
from papershelf import towns as T


@pytest.mark.parametrize("said,gov,town", [("7ammamet", "Nabeul", "Hammamet"), ("الحمامات", "Nabeul", "Hammamet"), ("jerba houmet soukk en face la poste", "Médenine", "Djerba Houmet Souk"), ("zaghwen (jbal west)", "Zaghouan", "Bir Mcherga"), ("mjez el beb", "Béja", "Medjez El Bab"), ("ڨرنبالية", "Nabeul", "Grombalia"), ("cité jardin lkram", "Tunis", "Le Kram"),
                                           ("dawar hicher Manouba", "Manouba", "Douar Hicher"), ("soussa kalla kbira", "Sousse", "Kalaa Kebira"), ("بنقردان", "Médenine", "Ben Gardane"), ("mourouj 4", "Ben Arous", "El Mourouj"), ("sfax route tunis km 7", "Sfax", ""), ("22 rue de monastir manzel bourgiba", "Bizerte", "Menzel Bourguiba"), ("kef", "Le Kef", ""), ("مدنين", "Médenine", "")])
def test_one_town_in_many_spellings(said, gov, town):
    f = T.find(said)
    assert (f["gov"], f["town"]) == (gov, town), f


def test_nothing_is_said_about_an_address_without_a_place():
    assert T.find("")["gov"] == "" and T.find("en face de la poste, 2ème étage")["sure"] < .5
    assert len(T.govs()) == 24 and set(T.govs()) == set(B.GOVS) and all(p[3] >= 0 for p in T.book()["place"] if p[4] == "a")
    assert M.where("Hammamet nord", "Tunis", B.gov_of)["gov"] == "Nabeul" and M.where("devant le café", "Sfax", B.gov_of)["gov"] == "Sfax"      # the column is often left on the first of its list


def test_what_no_list_knows_is_learnt():
    l = T.Learnt()
    for n in range(6):
        l.see(f"{n} rue du moulin, dar zerbout sfax", "Sfax", "Thyna")
        l.see("route de la plage gabes", "Gabès", "")
    assert l.guess("dar zerbout")[:2] == ("Sfax", "Thyna") and l.guess("dar zerbout")[2] > .85 and l.guess("quelque part")[2] < .5


def test_names():
    assert M.tidy("SELMA ferch 98111222") == "Selma Ferch" and M.tidy("✨Sëlmä Fërčh✨ watssap") == "Selma Ferch"
    assert M.same_name("Selma Trabelsi", "سلمى الطرابلسي") and M.same_name("trabelsi selma", "Selma Trabelsi") and not M.same_name("Selma Trabelsi", "Nora Trabelsi")
    assert M.best_name(Counter({"selma": 3}), Counter({"Selma Ferch": 1})) == "Selma Ferch" and M.best_name(Counter({"selma ferch": 1, "SELMA": 2}), Counter()) == "Selma Ferch"
    assert [M.via(x)[0] for x in ("par tel", "watssap", "comntr", "Selma Ferch", "insta", "échange", "")] == ["phone", "whatsapp", "comment", "facebook", "instagram", "", ""] and M.via("échange Selma Ferch")[1] == "Selma Ferch"


def test_products_and_their_families():
    c = Counter({"tab-5-81": 40, "tab 5 _ 81": 1, "tab-5-12": 20, "3ps valise rose": 30, "valise 3ps rose": 2, "3ps valsie rose": 1, "3ps valise noir": 9, "tab-5-81 livraison urgent demain": 1, "échange tab-5-12": 1, "lamp": 2})
    s = M.Shelf(c)
    assert {s.of(x) for x in ("tab-5-81", "tab 5 _ 81", "tab-5-81 livraison urgent demain")} == {("tab-5-81", "tab-5")} and s.of("échange tab-5-12") == ("tab-5-12", "tab-5")
    assert {s.of(x)[0] for x in ("3ps valise rose", "valise 3ps rose", "3ps valsie rose")} == {"3ps valise rose"} and s.of("3ps valise noir") == ("3ps valise noir", "3ps valise") and s.of("lamp") == ("lamp", "")


@pytest.fixture
def shop(tmp_path):
    out, top = tmp_path / "lib", tmp_path / "books"
    out.mkdir()
    old = lambda n: L(D(1 + n, 2), f"Person{chr(97 + n)} Aldane", 20100100 + n * 7, "hay ennour korba", "moss-1", 30, "envoyé", "")
    book(top / "a.xlsx", L(D(1), "Selma Ferch", "98111222", "7ammamet", "roof-9", 30, alias="Fleur de Jasmin"), L(D(3), "سلمى فرش", "98111222", "الحمامات", "roof-8", 60), L(D(4), "Ferch Selma", "21000333", "hammamet nabeul", "roof-9", 45, alias="par tel"), L(D(5), "Bruno Weil", "98111232", "Gabès", "roof-9", 45), L(D(5), "Nora Weil", "97123456", "nabel hammamet", "roof-9", 45, alias="Fleur de Jasmin"),
         L(D(6), "Milo Tern", "55000111", "devant le café bleu", "roof-9", 45), *(old(n) for n in range(12)), head=HEAD)
    B._keep(out, {"on": True, "name": "Roof", "folders": [str(top)]})
    B.read(out)
    return out


def test_places_page_and_filters(shop):
    p = see(shop, "places")
    n = next(g for g in p["gov"] if g["k"] == "Nabeul")
    assert n["n"] == 16 and {t["k"]: t["n"] for t in n["towns"]} == {"Korba": 12, "Hammamet": 4} and p["none"] == 1 and n["people"] > 800000 and len(p["map"]["of"]) == 24
    assert see(shop, "clients", gov="Nabeul", town="Hammamet")["n"] == 3 - (see(shop, "clients", q="selma")["n"] == 1) and see(shop, "orders", gov="-")["n"] == 1


def test_the_same_name_twice_is_asked_and_a_profile_connects(shop):
    c = see(shop, "clients", q="98111222")["rows"][0]
    one = see(shop, "client", id=c["id"])
    assert c["town"] == "Hammamet" and {o["name"] for o in one["orders"]} >= {"Selma Ferch", "سلمى فرش"} and [t["name"] for t in one["tied"]] == ["Nora Weil"]
    assert see(shop, "clients", group="tied")["n"] == 2 and see(shop, "clients", group="loyal")["n"] == 1


def test_an_address_that_the_reader_explains(shop):
    d = see(shop, "check")
    assert [x["street"] for x in d["lost"]["rows"]] == ["devant le café bleu"]
    with pytest.raises(ValueError):
        B.do(shop, {"do": "placed", "street": "devant le café bleu", "gov": "Sfax", "town": "Hammamet"}, None)
    B.do(shop, {"do": "placed", "street": "devant le café bleu", "gov": "Sfax", "town": "Thyna"}, None)
    assert see(shop, "clients", q="milo")["rows"][0]["town"] == "Thyna" and see(shop, "check")["lost"]["n"] == 0
    B.read(shop, again=True)
    assert see(shop, "clients", q="milo")["rows"][0]["town"] == "Thyna"


def test_old_orders_are_settled_together_and_back(shop):
    assert see(shop, "check")["old"]["n"] == 12 and any(f["k"] == "noresult" and f["n"] == 12 for f in see(shop, "numbers")["found"])
    r = B.do(shop, {"do": "old", "until": "2020-02-10", "state": "done"}, None)
    assert r["n"] == 10 and see(shop, "check")["old"]["n"] == 2 and see(shop, "orders", state="done")["n"] == 16
    B.do(shop, {"do": "old", "undo": r["undo"]}, None)
    assert see(shop, "check")["old"]["n"] == 12 and see(shop, "orders", state="done")["n"] == 6


def test_a_book_of_the_version_before_is_put_in_order_again(shop, tmp_path):
    with B.Book(shop) as db:                     # as 2.24 left it: no places, no families
        db.execute("PRAGMA user_version=0")
        db.execute("UPDATE orders SET town='', gov=''")
        db.execute("INSERT OR REPLACE INTO own VALUES(?,?)", (db.execute("SELECT client FROM known WHERE tel='55000111'").fetchone()[0], '{"name": "Milo T.", "tel": ["55000111", "97123456"], "street": [], "note": "x", "at": "2020-06-01"}'))
    assert B.about(shop)["old"]
    B.read(shop)
    assert not B.about(shop)["old"] and see(shop, "clients", town="Korba", gov="Nabeul")["n"] == 12
    assert see(shop, "clients", q="97123456")["rows"][0]["name"] == "Milo T."      # the numbers that the reader put on one card are one client


def test_clients_as_a_file(shop, tmp_path):
    import openpyxl
    assert B.export_clients(shop, tmp_path / "c.xlsx", {"gov": "Nabeul", "town": "Korba"}) == 12
    assert [c.value for c in list(openpyxl.load_workbook(tmp_path / "c.xlsx").active.rows)[0]][:2] == ["Client", "Tel"]
