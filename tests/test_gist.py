"""What any file is and what it tells, whatever its form. Every page here is invented."""
import json
import random

import pytest

from papershelf import gist as G


def page(*rows, size=(540, 1170), **k):
    """rows: (x, y, height, text)"""
    return G.understand([[x, y, x + .5 * h * len(t), y + h, t] for x, y, h, t in rows], size, **k)


def test_a_panel_beside_a_list_gives_its_own_name_and_number():
    l = [(20, 60, 20, "Chez Nadir"), (20, 84, 14, "3.1 ★★★ (12) · Pizza"), (20, 104, 14, "Rue des Pins 4"), (20, 150, 20, "Casa Lupo"), (20, 174, 14, "4.8 ★★★★ (90) · Pizza"),
         (900, 30, 26, "Casa Lupo"), (900, 60, 14, "4.8 (90) · TND 10–20 · Pizza"), (980, 100, 16, "Open · Closes 1 AM"), (980, 140, 16, "Avenue du Port, Porto Alto 4051"), (980, 180, 16, "TND 10–20 per person"), (980, 220, 16, "22 333 444")]
    g = page(*l, size=(1500, 800))
    assert (g["k"], g["name"], g["facts"]["phones"], g["facts"]["street"]) == ("place", "Casa Lupo", ["22 333 444"], ["Avenue du Port, Porto Alto 4051"]) and "money" not in g["facts"]


def test_a_contact_of_a_phone_and_a_sign_on_a_wall():
    g = page((10, 10, 18, "7:18"), (160, 230, 44, "Lina Perdrel"), (10, 400, 18, "téléphone"), (10, 424, 22, "22 333 444"), (10, 600, 20, "Envoyer un message"), (10, 640, 20, "Partager cette fiche"), (10, 700, 20, "Ajouter aux contacts d'urgence"))
    assert g["k"] == "contact" and g["name"] == "Lina Perdrel" and g["facts"]["phones"] == ["22 333 444"] and g["sure"] > .8
    g = page((60, 100, 90, "CHAT PERDU"), (60, 260, 40, "Il s'appelle Pépin."), (60, 320, 40, "Appelez le 22 333 444"), size=(900, 700))
    assert g["k"] == "sign" and g["name"] == "CHAT PERDU" and g["facts"]["phones"] == ["22 333 444"]


def test_a_day_is_no_number_to_call_and_an_unknown_form_says_so():
    g = page((20, 20, 40, "Garantiekarte"), (20, 90, 20, "Produkt: Toaster TX-9"), (20, 120, 20, "Kaufdatum: 14.02.2026"), (20, 150, 20, "Seriennummer: 88213441"), size=(700, 400))
    assert g["k"] == "" and g["title"] == "Garantiekarte" and "phones" not in g["facts"] and g["facts"]["days"] == ["2026-02-14"]
    assert ["Produkt", "Toaster TX-9"] in g["pairs"]


def test_arabic_numbers_that_were_drawn_the_wrong_way_round():
    assert G._turned("الهاتف 444 333 22") == "الهاتف 22 333 444" and G._turned(".00833398") == ".98 333 008"
    g = page((20, 20, 40, "منازل للكراء"), (20, 90, 30, "قرب الشاطئ"), (20, 130, 30, "الهاتف 444 333 22"), size=(700, 400))
    assert g["facts"]["phones"] == ["22 333 444"]


def test_a_post_and_a_mail_are_called_by_who_wrote_them():
    g = page((60, 90, 24, "Selma Ferchouk · Follow"), (60, 118, 16, "10m ·"), (20, 170, 20, "We are happy to open the new reading room today."), (20, 800, 20, "Write a comment..."))
    assert g["k"] == "post" and g["title"].startswith("Selma Ferchouk: We are happy to open")
    g = page((60, 90, 24, "Côme Daravel 19:13"), (60, 118, 16, "to me"), (20, 170, 20, "The meeting moves to the small room on Friday."), (20, 800, 20, "Reply"), (200, 800, 20, "Forward"))
    assert g["k"] == "mail" and g["title"].startswith("Côme Daravel: The meeting moves")


@pytest.mark.parametrize("want, rows", [
    ("bill", [(20, 20, 30, "FACTURE"), (20, 60, 20, "Client : Lina Perdrel"), (20, 90, 20, "Montant total : 120,500 DT"), (20, 120, 20, "TVA 19%")]),
    ("certificate", [(20, 20, 40, "ATTESTATION"), (20, 80, 20, "attribuée à"), (20, 110, 30, "Marco Venn"), (20, 160, 20, "pour sa participation à la formation")]),
    ("health", [(20, 20, 30, "Carnet de vaccination"), (20, 60, 20, "Poids"), (20, 90, 20, "7.8 kg"), (20, 120, 20, "Allergies")]),
    ("recipe", [(20, 20, 30, "Lentil soup"), (20, 60, 20, "Ingredients"), (20, 90, 20, "2 tbsp olive oil"), (20, 120, 20, "Serves 4, stir")]),
    ("invitation", [(20, 20, 50, "Lina & Marco"), (20, 90, 20, "request the pleasure of your company"), (20, 120, 20, "at their wedding"), (20, 150, 20, "12 June 2027 at 16:00")]),
    ("product", [(20, 20, 30, "165 dt"), (300, 400, 20, "Gm: 58*48 cm"), (300, 430, 20, "moss-02")]),
    ("exercise", [(20, 20, 30, "Devoir de contrôle n°2"), (20, 60, 20, "Durée : 30 minutes"), (20, 90, 20, "Exercice 1 (4 points)")])])
def test_everyday_sorts(want, rows):
    g = page(*rows, size=(700, 700))
    assert g["k"] == want and g["sure"] >= G.SURE, g


def test_nothing_odd_makes_it_fall():
    random.seed(3)
    bits = ["الهاتف", "Total", "12.03.2026", "71 222 333", "@", "::", "·", "2h", "_____", "https://", "😀", "Prix :", "★★★", "To:", "", " ", "\x00", "l'"]
    for _ in range(600):
        size = random.choice([(1, 1), (540, 1170), (3000, 20)])
        json.dumps(G.understand([[random.uniform(-9, 900) for _ in range(4)] + [" ".join(random.choices(bits, k=random.randint(0, 8)))] for _ in range(random.randint(0, 25))], size, even=random.random() < .5))


def lib(tmp_path, pages):
    for i, rows in pages.items():
        d = tmp_path / "papers" / i
        d.mkdir(parents=True)
        rows = [[x, y, x + .5 * h * len(t), y + h, t] for x, y, h, t in rows]
        (d / "gist.json").write_text(json.dumps({"v": G.READ, "size": [700, 400], "even": True, "rows": rows, "gist": G.understand(rows, [700, 400])}))
    return tmp_path


CARD = lambda a, b, c: [(20, 20, 40, "Garantiekarte"), (20, 90, 20, f"Produkt: {a}"), (20, 120, 20, f"Kaufdatum: {b}"), (20, 150, 20, f"Seriennummer: {c}"), (20, 180, 20, "Diese Garantie gilt 24 Monate ab Kaufdatum")]


def test_a_name_given_once_is_known_for_the_next_one(tmp_path):
    out = lib(tmp_path, {"aaaaaaaaaaaa": CARD("Toaster", "14.02.2026", "A-1"), "bbbbbbbbbbbb": CARD("Lampe", "01.09.2026", "B-7"), "cccccccccccc": [(20, 20, 40, "Stadtplan"), (20, 90, 20, "Bahnhof Norden und Hafen")]})
    assert G.about(out, "aaaaaaaaaaaa")["gist"]["k"] == ""
    r = G.do(out, {"do": "teach", "id": "aaaaaaaaaaaa", "k": "Warranty"})
    assert r["also"] == 1 and r["gist"]["k"] == "Warranty" and r["gist"]["own"] and r["mine"] == ["Warranty"]
    b, c = (G.about(out, i)["gist"] for i in ("bbbbbbbbbbbb", "cccccccccccc"))
    assert b["k"] == "Warranty" and b["like"] == "aaaaaaaaaaaa" and b["facts"]["days"] == ["2026-09-01"] and c["k"] != "Warranty"
    shelf = [{"id": "bbbbbbbbbbbb", "what": "JPEG picture", "kind": "Picture", "title": "IMG 1", "title_source": "file name"}]
    assert G.settle(out, shelf) == 1 and G.settle(out, shelf) == 0 and shelf[0]["title"] == "Garantiekarte" and shelf[0]["is"] == "Warranty" and shelf[0]["suggested"] == ["Warranty"]
    G.do(out, {"do": "teach", "id": "aaaaaaaaaaaa", "k": ""})       # taken back
    assert G.about(out, "bbbbbbbbbbbb")["gist"]["k"] == "" and G.about(out, "aaaaaaaaaaaa")["gist"]["k"] == ""
    with pytest.raises(ValueError):
        G.do(out, {"do": "teach", "id": "../x", "k": "x"})


def test_a_shop_goes_into_the_book(tmp_path):
    from papershelf import bonds
    out = lib(tmp_path, {"aaaaaaaaaaaa": [(20, 20, 40, "Casa Lupo"), (20, 90, 20, "Open · Closes 1 AM"), (20, 120, 20, "35 Reviews"), (20, 150, 20, "22 333 444")]})
    p = {"id": "aaaaaaaaaaaa", "kind": "Picture", "what": "JPEG picture"}
    assert bonds.rows_of(out, p, [{"name": "Lupo Closes"}]) == [{"house": "Casa Lupo", "phones": ["22 333 444"], "p": 1, "shown": 1}]


def test_the_address_book_of_a_phone(tmp_path):
    from papershelf import editions
    text = "BEGIN:VCARD\nFN:Lina Perdrel\nTEL;CELL:+216 98 111 222\nEMAIL:Lina@perdrel.example\nTITLE:Baker\nEND:VCARD\nBEGIN:VCARD\nN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:Vernet;=C3=89mile;;;\nTEL:22 333 444\nEND:VCARD\n"
    assert editions.contacts_in(text) == [["Lina Perdrel", "+216 98 111 222", "lina@perdrel.example", "Baker", ""], ["Vernet Émile", "22 333 444", "", "", ""]]


def test_papers_of_every_day_and_a_drawing():
    lines = lambda *t: page(*[(40, 40 + 30 * n, 16, x) for n, x in enumerate(t)], size=(595, 842))
    assert lines("CV", "Lina Perdrel", "Education", "2019 master in botany", "Skills", "python, french, english", "Experience", "teacher since 2020")["k"] == "cv"
    assert lines("Lina Perdrel", "Objet : candidature au poste de jardinier", "Madame, Monsieur,", "je vous prie d'agréer mes salutations distinguées")["k"] == "letter"
    assert lines("Rapport d'évaluation de la thèse", "présentée par Lina Perdrel", "Le docteur en médecine a examiné les patients et la dose", "Faculté des mousses", "rapporteur")["k"] == "report"
    assert (g := lines("CS 12 : Foundations", "Homework 6", "1. Give a machine that reads moss."))["k"] == "exercise" and g["sure"] >= G.SURE
    assert page((40, 40, 60, "Output"), size=(300, 200))["k"] == "figure" and page((40, 40, 60, "Mossy"), size=(300, 200))["k"] == "logo"


def test_a_page_of_an_earlier_version_is_understood_without_the_eyes(tmp_path):
    f = tmp_path / "papers" / "a" / "gist.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"v": G.READ - 1, "size": [595, 842], "even": True, "rows": [[40, 40, 200, 56, "Homework 6"], [40, 80, 300, 96, "1. Give a machine."]], "gist": {"k": "logo", "sure": .5}}))
    m = {"id": "a", "what": "PNG picture", "kind": "Unknown"}
    assert G.of(tmp_path, "a") is None and G.look(tmp_path, [m]) == 1 and G.of(tmp_path, "a")["gist"]["k"] == "exercise"
