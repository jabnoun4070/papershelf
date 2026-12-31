"""The shop: orders from Excel books, clients that move, goods and numbers. Every client and shop here is invented."""
import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path

import openpyxl
import pytest

from papershelf import business as B
from papershelf import keeper

HEAD = ["", "Client", "Tel", "Adresse", "Gouvernorat", "Commande", "Valeur", "COD value", "État", "Remarque", "Livreur", "Référence colis", "Commentaire", "Décharge"]
D = lambda d, m=3, y=2020: datetime(y, m, d)
L = lambda day, name, tel, street, what, price, state="Livré", paid="Payé", alias="": [day, name, tel, street, None, what, price, price + 8 if price else None, state, alias or name, None, None, None, paid]


def book(p, *rows, head=HEAD, above=3):
    w = openpyxl.Workbook()
    s = w.active
    s.title = "Commandes"
    for _ in range(above):
        s.append([])
    s.append(head)
    for r in rows:
        s.append(r)
    p.parent.mkdir(parents=True, exist_ok=True)
    w.save(p)


ROWS = [L(D(1), "Selma Ferch", "98111222", "rue des pins Sousse", "moss-1", 30), L(None, "Bruno Aldane", "22 333 444\n55 666 777", "Sfax centre", "2 x moss-1\nroof-9", 90, "Retour", "Retour"), L(D(2), "Nora Weil", 97123456, "Gabès", "roof-9", 45, "envoyé", ""),
        L(D(2, 4), "Selma Ferch", "21000333", "rue des lilas Sousse", "roof-9", 45), L(None, "Selma Ferch", "24999888", "Tozeur", "roof-9", 45), L(D(9, 4), "Bruno Aldane", "22333444", "Sfax route de Tunis", "moss-1", 30, "Retour", "Retour")]


@pytest.fixture
def shop(tmp_path):
    out, top = tmp_path / "lib", tmp_path / "books"
    out.mkdir()
    book(top / "orders.xlsx", *ROWS)
    B._keep(out, {"on": True, "name": "Roof and Moss", "folders": [str(top)]})
    B.read(out)
    return out


def see(out, what, **k):
    return B.ask(out, {"see": what, **{a: str(b) for a, b in k.items()}})


def test_single_cells():
    assert B.phones("22 333 444\n55.666.777") == ["22333444", "55666777"] == B.phones("22333444/55666777") and B.phones(22333444.0) == ["22333444"] == B.phones("+216 22 333 444") and B.phones("later") == []
    assert B.goods("2 x moss-1\nroof-9 , 3ps case red") == [("moss-1", 2), ("roof-9", 1), ("3ps case red", 1)] and B.goods(None) == []
    assert [B.state_of(*x) for x in (("Livré",), ("envoyé", "Payé"), ("livré", "Retour"), ("en cour",), ("",), ("Non dispo",), ("تم التسليم",))] == ["done", "done", "back", "sent", "open", "lack", "done"]
    assert B.gov_of("cité des pins, sfax") == "Sfax" and B.gov_of("حمام سوسة") == "Sousse" and B.gov_of("somewhere") == ""


def test_days_that_were_typed_wrong():
    assert B._mended(["2020-01-08", "", "2019-01-09", "2020-01-10", "2020-12-01", "2020-01-12"]) == ["2020-01-08", "2020-01-08", "2020-01-09", "2020-01-10", "2020-01-12", "2020-01-12"]


def test_a_client_is_known_by_the_number_and_moves(shop):
    c = see(shop, "clients", q="selma")
    assert c["n"] == 2                          # the third Selma lives elsewhere and has another number: only the reader knows
    one = see(shop, "client", id=next(r["id"] for r in c["rows"] if r["n"] == 2))
    assert [(x["v"], x["old"]) for x in one["tel"]] == [("21000333", False), ("98111222", True)] and [(x["v"], x["old"]) for x in one["street"]] == [("rue des lilas Sousse", False), ("rue des pins Sousse", True)]
    assert one["sold"] == 2 and one["sum"] == 91 and len(one["perhaps"]) == 1
    B.do(shop, {"do": "join", "id": one["id"], "with": one["perhaps"][0]["id"]}, None)
    assert see(shop, "clients", q="selma")["n"] == 1
    B.read(shop, again=True)                    # the word of the reader outlives a new reading
    assert see(shop, "clients", q="selma")["n"] == 1 and see(shop, "clients", q="24999")["rows"][0]["n"] == 3
    b = see(shop, "clients", q="55 666 777")["rows"][0]
    assert b["back"] == 2 and see(shop, "who", tel="22 333 444")["client"]["id"] == b["id"]


def test_the_same_order_in_two_books_is_one(shop, tmp_path):
    ids = {r["name"]: r["id"] for r in see(shop, "clients", q="bruno")["rows"]}
    book(tmp_path / "books" / "old" / "copy.xlsx", *ROWS[:2], L(D(2), "Nora Weil", "97123456", "Gabès", "roof-9", 45, "Livré", "Payé"))
    book(tmp_path / "books" / "lost numbers.xlsx", *[[r[0], r[1], r[1], *r[3:]] for r in ROWS[:3]], head=["", "Client", "Client2", *HEAD[3:]])
    B.read(shop)
    o = see(shop, "orders")
    assert o["n"] == 6 and next(r for r in o["rows"] if r["who"] == "Nora Weil")["state"] == "done"      # the book that knows more is right
    assert {r["name"]: r["id"] for r in see(shop, "clients", q="bruno")["rows"]} == ids
    (tmp_path / "books" / "orders.xlsx").unlink()
    B.read(shop)
    assert see(shop, "orders")["n"] == 3


def test_any_order_table_and_nothing_else(tmp_path):
    book(tmp_path / "a.xlsx", ["12/04/2020", "Lina Perdrel", "+216 22 111 000", "Tunis", "moss-2", "35,500", "delivered"], head=["Date", "Customer name", "Phone", "City", "Product", "Price", "Status"], above=0)
    r = B.table(next(iter(B.sheets(tmp_path / "a.xlsx"))))
    assert r[0]["day"] == "2020-04-12" and r[0]["tel"] == ["22111000"] and r[0]["price"] == 35.5 and r[0]["state"] == "done"
    (tmp_path / "b.csv").write_text("الاسم;الهاتف;العنوان;المنتج;السعر\nلينا;22111000;سوسة;moss-2;35\n", encoding="utf-8")
    assert B.table(next(iter(B.sheets(tmp_path / "b.csv"))))[0]["street"] == "سوسة"
    book(tmp_path / "c.xlsx", ["Lina", 14.5, 12], ["Marco", 9, 11], head=["Name", "Mark 1", "Mark 2"], above=0)
    assert B.table(next(iter(B.sheets(tmp_path / "c.xlsx")))) == []


def test_orders_written_here(shop):
    r = B.do(shop, {"do": "order", "tel": "98 111 222", "name": "Selma Ferch", "street": "Monastir plage", "what": "2 x roof-9", "cod": "98", "day": "2020-05-01"}, None)
    c = see(shop, "client", id=r["client"])
    assert c["n"] == 3 and c["orders"][0]["own"] and next(x["v"] for x in c["street"] if not x["old"]) == "Monastir plage" and [x["v"] for x in c["tel"] if not x["old"]] == ["98111222"]
    o = c["orders"][0]
    B.do(shop, {"do": "state", "id": o["id"], "key": o["key"], "state": "done", "paid": True}, None)
    B.read(shop, again=True)
    c = see(shop, "client", id=r["client"])
    assert c["orders"][0]["state"] == "done" and c["sum"] == 189
    assert B.do(shop, {"do": "order", "tel": "50111000", "name": "Selma Ferch", "street": "Monastir", "what": "moss-1"}, None)["client"] == r["client"]      # the same name in the same place, a new number
    first = see(shop, "orders", q="bruno")["rows"][0]
    B.do(shop, {"do": "state", "id": first["id"], "key": first["key"], "state": "done"}, None)      # a word about an order of the book
    B.read(shop, again=True)
    assert see(shop, "orders", q="bruno")["rows"][0]["state"] == "done"
    with pytest.raises(ValueError, match="stand in your book"):
        B.do(shop, {"do": "drop", "id": see(shop, "orders", q="bruno")["rows"][0]["id"]}, None)
    with pytest.raises(ValueError, match="phone number"):
        B.do(shop, {"do": "order", "name": "x", "what": "y"}, None)


def test_a_client_that_was_corrected(shop):
    i = see(shop, "clients", q="nora")["rows"][0]["id"]
    B.do(shop, {"do": "client", "id": i, "name": "Nora Weiler", "tel": "97123456\n20111222", "street": "Nabeul", "note": "calls back"}, None)
    B.read(shop, again=True)
    c = see(shop, "client", id=i)
    assert c["name"] == "Nora Weiler" and [x["v"] for x in c["tel"] if not x["old"]] == ["97123456", "20111222"] and c["street"][0]["v"] == "Nabeul" and c["street"][1]["old"] and c["note"] == "calls back"
    assert see(shop, "who", tel="20111222")["client"]["id"] == i
    B.do(shop, {"do": "order", "tel": "20111222", "name": "Nora Weil", "street": "Bizerte", "what": "moss-1", "day": "2090-01-01"}, None)      # a later order brings something newer
    c = see(shop, "client", id=i)
    assert [(x["v"], x["old"]) for x in c["tel"]] == [("97123456", True), ("20111222", False)] and [x["v"] for x in c["street"] if not x["old"]] == ["Bizerte"] and any(x["v"] == "Nabeul" and x["old"] for x in c["street"])


def test_goods_numbers_and_a_file(shop, tmp_path):
    g = {r["code"]: r for r in see(shop, "goods")["rows"]}
    assert g["roof-9"]["sold"] == 2 and g["moss-1"]["back"] == 3 and g["roof-9"]["price"] == 45
    n = see(shop, "numbers", year=2020)
    assert n["all"]["sold"] == 3 and n["all"]["sum"] == 144 and [m["m"] for m in n["months"]] == ["2020-03", "2020-04"] and n["risk"] == 1 and n["loyal"] == 1
    from PIL import Image
    Image.new("RGB", (50, 50), "red").save(tmp_path / "books" / "Roof-9 (1).jpg")
    assert B.pictures(shop) == 1 and B.picture(shop, "roof-9")[:4] == b"RIFF" and B.picture(shop, "../x") is None
    assert B.export(shop, tmp_path / "o.xlsx", {"q": "bruno"}) == 2
    assert B.table(next(iter(B.sheets(tmp_path / "o.xlsx"))))[0]["tel"] == ["22333444", "55666777"]


def test_receipts():
    row = lambda x, y, t, h=12: [x, y, x + 6 * len(t), y + h, t]
    r = B.slip([row(90, 50, "Bon de livraison"), row(90, 75, "N° 1234567S1"), row(90, 95, "Créé le: 17/03/2020"), row(370, 160, "Sfax, Sfax Sud"), row(370, 178, "route des pins"), row(24, 220, "Expéditeur"), row(320, 220, "Destinataire"), row(24, 243, "Roof and Moss"), row(320, 243, "Lina Perdrel"), row(24, 260, "Tél: 50000111"), row(320, 260, "Tél: 70000000"), row(320, 320, "Total TTC: 180 DT"), row(24, 500, "Information additionnelle"), row(320, 500, "Description du produit"), row(24, 520, "22111000"), row(320, 520, "roof 9")])
    assert (r["name"], r["tel"], r["cod"], r["what"], r["day"], r["ref"]) == ("Lina Perdrel", ["22111000", "70000000"], 180, "roof 9", "2020-03-17", "1234567S1") and r["street"].startswith("Sfax")
    assert B.slip([row(1, 1, "A letter about roofs")]) is None


def test_it_stays_here(shop, tmp_path):
    from papershelf import backup
    (shop / "user.json").write_text("{}")
    names = lambda: {r for r, _ in backup.files(shop)}
    assert "library/user.json" in names() and not any("business" in r for r in names())      # not even in the locked backup, before the reader says so
    B.do(shop, {"do": "set", "backup": True}, None)
    assert "library/business.db" in names()
    with pytest.raises(ValueError, match="not found"):
        B.do(shop, {"do": "set", "folders": [str(tmp_path / "nowhere")]}, keeper.Work())
    before = {p: p.read_bytes() for p in (tmp_path / "books").rglob("*") if p.is_file()}
    B.do(shop, {"do": "forget"}, None)
    assert not (shop / "business.db").exists() and not B.state(shop)["on"] and before == {p: p.read_bytes() for p in (tmp_path / "books").rglob("*") if p.is_file()}


def test_a_shop_inside_the_library_has_its_own_place(shop, tmp_path):
    from papershelf import library as L
    top = tmp_path / "home"
    (top / "letters").mkdir(parents=True)
    (top / "letters" / "a.txt").write_text("moss")
    assert set(L.look_all(top, [], shop)) == {str(top / "letters" / "a.txt")}
    (tmp_path / "books").rename(top / "books")                 # the reader moves the folder into the library
    assert set(L.look_all(top, [], shop)) == {str(top / "letters" / "a.txt")} and B.state(shop)["folders"] == [str(top / "books")]
    B.read(shop)
    assert see(shop, "orders")["n"] == 6
    B.do(shop, {"do": "set", "apart": {"folder": str(top / "books"), "yes": False}}, None)
    assert len(L.look_all(top, [], shop)) == 2
    work = keeper.Work()                                       # a folder whose files are on the shelves already stays there until the reader says otherwise
    B.do(shop, {"do": "set", "folders": [str(top / "books"), str(top / "letters")]}, work, lambda f: f.endswith("letters"))
    assert B.state(shop)["inside"] == [str(top / "books"), str(top / "letters")]


def test_folders_with_order_books_are_proposed(shop, tmp_path):
    (tmp_path / "home").mkdir()
    (tmp_path / "poems").mkdir()
    (tmp_path / "poems" / "a.csv").write_text("title;year\nmoss;1900\n")
    assert [r["path"] for r in B.likely(shop, [str(tmp_path / "home")]) if str(tmp_path) in r["path"]] == [str(tmp_path / "books")]
