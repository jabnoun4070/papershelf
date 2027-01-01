"""People and shops outside of an institute, logos that a PDF put on a page, and a page that is not made again for nothing. Every person, shop and logo here is invented."""
import io
import json

import pytest
from PIL import Image, ImageDraw
from test_bonds import W

from papershelf import bonds, logos
from papershelf import folk as F
from papershelf import folkask as Q
from papershelf import trades as T
from papershelf.spirit import _flat

DOCS = {
    "a": ("Facture 114", "FACTURE N° 2030-114|Ets. Tarnow Matériaux de Construction|Zone industrielle, Route de la Mer km 4, 5000 Belle Rive|Tél : 73 500 118 - 98 412 665|Client : Bruno Aldane|Adresse : 12 rue des Mouettes, Belle Rive|Ciment 40 14,500|Net à payer : 690,200 DT"),
    "b": ("Carte", "Greta Sandvik|Coiffeuse visagiste|Salon Belle Allure|24 avenue des Toits, Belle Rive|Tél. 22 913 447|greta.salon@else.example"),
    "c": ("Devis villa", "DEVIS N° 77|Entreprise Generale de Batiment FERCH & Fils|Gérant : Yoris Ferch|GSM : +216 55 120 984|Objet : Construction d'une villa|Client : Mme Orlane Vastel|Tél client : 24 660 091|Total TTC : 184 000 DT"),
    "d": ("Contrat de location", "CONTRAT DE LOCATION|Entre les soussignés :|M. Ivo Belcourt, propriétaire, demeurant à 5 rue du Lac, Belle Rive, tél. 97 334 210|Et Mme Selma Morlou, locataire, tél. 50 118 772|Il a été convenu ce qui suit : loyer mensuel de 650 DT"),
    "e": ("بطاقة", "محل حلاقة الأناقة|صاحب المحل: نادر قرمود|الهاتف: 25 771 306"),
    "f": ("Plumber", "Karl Osterby|Plumber and heating engineer|Osterby Plumbing Services|Phone: +44 7700 900 318"),
}


@pytest.fixture(scope="module")
def town(tmp_path_factory):
    out = tmp_path_factory.mktemp("town")
    (out / "data").mkdir()
    papers = []
    for k, (t, text) in DOCS.items():
        p = W(k, t, "Document")
        papers.append(p)
        d = out / "papers" / p["id"]
        d.mkdir(parents=True)
        (d / "text.json").write_text(json.dumps([{"p": 1, "l": [[60, 60 + 22 * n, 60 + 7 * len(x), 76 + 22 * n, x] for n, x in enumerate(text.split("|"))]}]), encoding="utf-8")
    (out / "data" / "library.js").write_text("window.LIBRARY=" + json.dumps({"papers": papers}) + ";", encoding="utf-8")
    F.from_files(out)
    return out


def test_shops_are_places_and_people_keep_their_own_numbers(town):
    b = F.about(town)
    by = {c["name"]: c for c in b["cards"]}
    tel = lambda c: {x["v"] for x in c.get("phones", [])}
    assert set(by) == {"Bruno Aldane", "Greta Sandvik", "Yoris Ferch", "Orlane Vastel", "Ivo Belcourt", "Selma Morlou", "Karl Osterby", "نادر قرمود"}
    assert not tel(by["Bruno Aldane"]) and tel(by["Orlane Vastel"]) == {"24 660 091"} and tel(by["Yoris Ferch"]) == {"+216 55 120 984"} and tel(by["Ivo Belcourt"]) == {"97 334 210"} and tel(by["Selma Morlou"]) == {"50 118 772"}
    kind = {n: {r["s"] for r in c["roles"]} for n, c in by.items()}
    assert kind["Greta Sandvik"] == kind["Karl Osterby"] == {"craft"} and kind["Orlane Vastel"] == {"client"} and kind["Ivo Belcourt"] == {"owner"} and kind["Yoris Ferch"] == {"lead"}
    houses = {x["name"]: x for x in b["places"]}
    assert {x["v"] for x in houses["Ets. Tarnow Matériaux de Construction"]["phones"]} == {"73 500 118", "98 412 665"} and "Salon Belle Allure" in houses


@pytest.mark.parametrize("q,want", [("Who is my hairdresser?", "22 913 447"), ("mon coiffeur", "Greta Sandvik"), ("phone number of the plumber", "+44 7700 900 318"), ("number of the construction company", "+216 55 120 984"), ("How do I reach Selma Morlou?", "50 118 772")])
def test_questions_of_every_day(town, q, want):
    r = Q.asked(town, q, _flat(q))
    assert r and want in " ".join(e.get("say", "") for e in Q.answer(r, lambda e, f, a=None: e))


@pytest.mark.parametrize("lines", [["Selma Ferch", "Professeur, École des Toits", "Tél : 73 100 200"], ["Département d'informatique", "Le directeur", "Yoris Belcourt"], ["Chapitre 3", "Les toits verts retiennent l'eau", "et la mousse pousse"]])
def test_other_papers_are_left_alone(lines):
    assert T.read(lines) == [] and T.better([{"name": "x"}], lines) == [{"name": "x"}]


# ---------- logos that were put on a page ----------
def logo(colour, word, size=(300, 200)):
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    d.ellipse((90, 10, 210, 130), fill=colour)
    d.rectangle((125, 45, 175, 95), fill="white")
    d.text((110, 150), word, fill=colour, font_size=30)
    return im


def cover(path, pics, words=("UNIVERSITY OF THE ROOFS", "Doctoral Thesis", "Presented by Ivo Tarnow", "before the jury of the faculty")):
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    for _ in range(5):
        c.setFont("Helvetica", 14)
        for n, t in enumerate(words):
            c.drawString(150, 780 - 22 * n if n < 1 else 420 - 22 * n, t)
        c.drawString(100, 200, "Some more words stand here so that this is a page and no picture")
        for im, x, y, w, h in pics:
            b = io.BytesIO()
            im.save(b, "PNG")
            c.drawImage(ImageReader(b), x, y, w, h)
        c.showPage()
    c.save()


def test_a_cover_shows_its_logos_even_without_readable_words(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERSHELF_LOGOS", str(tmp_path / "brands"))
    out = tmp_path / "lib"
    out.mkdir()
    cover(tmp_path / "t.pdf", [(logo("#0a58a8", ""), 60, 600, 120, 80), (logo("#c0392b", ""), 400, 600, 120, 80)])
    assert logos.search(out, tmp_path / "t.pdf", "a" * 12, "A thesis") == 2 or len(logos.load(out)["items"]) == 2
    n = len(logos.load(out)["items"])
    logos.propose(out)
    at = (out / "logos" / "logos.json").stat().st_mtime_ns
    logos.propose(out)
    assert (out / "logos" / "logos.json").stat().st_mtime_ns == at and len(logos.load(out)["items"]) == n      # asked once: the file is not written again and again


def test_a_portrait_and_a_figure_are_no_logos(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERSHELF_LOGOS", str(tmp_path / "brands"))
    face = Image.new("RGB", (240, 300), "#e9e6e1")
    d = ImageDraw.Draw(face)
    d.ellipse((60, 30, 180, 190), fill="#d9a07c")
    d.rectangle((30, 200, 210, 300), fill="#27304a")
    cover(tmp_path / "cv.pdf", [(face, 60, 620, 100, 125), (logo("#0a58a8", "", (300, 200)), 60, 300, 380, 250)])
    logos.search(tmp_path, tmp_path / "cv.pdf", "b" * 12, "CV of Ivo Tarnow")
    assert not logos.load(tmp_path)["items"]


def test_a_short_name_is_explained_somewhere(town):
    d = town / "papers" / ("a" * 12) / "text.json"
    old = d.read_text(encoding="utf-8")
    d.write_text(json.dumps([{"p": 1, "l": [[0, 0, 1, 1, "Établissement : Université des Toits – Institut Supérieur des Mousses de Belle Rive (ISMBR), en 2030"]]}]), encoding="utf-8")
    assert bonds.longs(town, F._papers(town)) == {"ISMBR": ["Institut Supérieur des Mousses de Belle Rive"]}
    d.write_text(old, encoding="utf-8")


def test_the_page_of_people_is_not_made_again_for_nothing(town, monkeypatch):
    F.about(town)
    monkeypatch.setattr(F, "_about", lambda out: pytest.fail("made again"))
    (town / "logos").mkdir(exist_ok=True)
    (town / "logos" / "logos.json").write_text(json.dumps({"items": {}, "seen": {"x": "1"}}), encoding="utf-8")
    F._MADE[str(town)] = ([*F._MADE[str(town)][0][:1], F._logos(town), *F._MADE[str(town)][0][2:]], F._MADE[str(town)][1])
    (town / "logos" / "logos.json").write_text(json.dumps({"items": {}, "seen": {"x": "1", "y": "2"}}), encoding="utf-8")
    F.about(town)
