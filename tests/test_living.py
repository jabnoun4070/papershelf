"""Shelves that fill themselves, forms, links across languages, and the file endpoints of the server."""
import datetime as dt
import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from reportlab.pdfgen import canvas

from papershelf import desk, forms, library, press, topics
from papershelf.living import Living, sorts_of, understand
from papershelf.server import make_server

DAY = dt.date(2026, 12, 26)


@pytest.mark.parametrize("say, want", [
    ("invoices of 2026 over 500 DT", {"sorts": ["Invoices"], "low": 500, "money": "TND", "since": "2026-01-01", "until": "2026-12-31", "words": ""}),
    ("contrats sous 1 000,50 dt", {"sorts": ["Contracts"], "high": 1000.5, "words": ""}),
    ("فواتير أكثر من 100 دينار", {"sorts": ["Invoices"], "low": 100, "money": "TND"}),
    ("papers on speech from 2020 to 2023", {"kinds": ["Research paper"], "since": "2020-01-01", "until": "2023-12-31", "words": "speech"}),
    ("contracts since 2024", {"since": "2024-01-01", "words": ""}),
    ("exams in arabic", {"sorts": ["Exams"], "lang": "ar"}),
    ("photos december 2025", {"kinds": ["Picture"], "since": "2025-12-01", "until": "2025-12-31"}),
    ("last 30 days", {"recent": 30}),
])
def test_a_sentence_becomes_a_rule(say, want):
    r = understand(say, DAY)
    assert {k: r.get(k) for k in want} == want


@pytest.mark.parametrize("title, text, want", [
    ("Facture n° 12", "Total TTC : 90 DT", "Invoices"), ("عقد تدريس عرضي", "تنتدب الكلية السيد المذكور أعلاه", "Contracts"), ("Motor insurance policy", "This policy covers theft.", "Insurance"),
    ("scan0004", "Résultats d'analyses médicales\nGlycémie 0.9 g/l, cholestérol", "Health"), ("Deep learning for speech", "We train a model on many hours of speech.", None)])
def test_sorts(title, text, want):
    got = sorts_of(title, text)
    assert (got[:1] or [None])[0] == want


def _form(path, lines, right=False):
    c = canvas.Canvas(str(path), (595, 842))
    y = 760
    for t in lines:
        press.say(c, 535 if right else 60, y, t, 11, align="r" if right else "l")
        y -= 30
    c.save()


def test_forms_in_french_and_arabic(tmp_path):
    out = tmp_path / "lib"
    d = out / "papers" / ("0" * 12)
    d.mkdir(parents=True)
    forms.keep(out, {"name": "Amine Ben Salah", "city": "Sousse", "email": "amine@example.org", "nonsense": "x"})
    assert "nonsense" not in forms.me(out)["facts"]
    _form(d / "source.pdf", ["DEMANDE", "Nom et prénom : ..............................", "E-mail : ....................", "Motif de l'absence : ..............................", "Signature : ...................."])
    f = forms.look(out, "0" * 12)["places"]
    assert [x["key"] for x in f] == ["name", "email", ""] and f[0]["value"] == "Amine Ben Salah"
    f[2]["value"] = "Colloque"
    before = (d / "source.pdf").read_bytes()
    assert forms.fill(out, "0" * 12, f, tmp_path / "done.pdf") == 3
    assert (d / "source.pdf").read_bytes() == before
    with pdfium.PdfDocument(str(tmp_path / "done.pdf")) as p:
        t = p[0].get_textpage().get_text_range()
    assert "Amine Ben Salah" in t and "Colloque" in t
    assert forms.look(out, "0" * 12)["places"][2]["value"] == "Colloque"      # known next time
    _form(tmp_path / "ar.pdf", ["الاسم واللقب : ..............................", "الهاتف : ....................", "العنوان : ...................."], True)
    assert [x["key"] for x in forms.find(tmp_path / "ar.pdf")] == ["name", "phone", "address"]
    _form(tmp_path / "text.pdf", ["Chapter one : .......... 4", "Nothing to fill in here.", "The steps are the following :"])
    assert forms.count(tmp_path / "text.pdf") == 0


def test_a_typed_form(tmp_path):
    c = canvas.Canvas(str(tmp_path / "f.pdf"), (595, 842))
    for n, (name, label) in enumerate((("a1", "Full name"), ("a2", "Email"), ("a3", "Paper title"))):
        c.drawString(60, 700 - 40 * n, label)
        c.acroForm.textfield(name=name, x=200, y=694 - 40 * n, width=250, height=22)
    c.save()
    f = forms.find(tmp_path / "f.pdf")
    assert [(x["name"], x["key"]) for x in f] == [("a1", "name"), ("a2", "email"), ("a3", "")]


def test_links_across_languages():
    papers = [{"id": i, "title": t, "kind": "Document"} for i, t in (("a", "امتحانات"), ("b", "Examens"), ("c", "Cooking"))]
    counts = {"a": {"امتحانات": 4, "سداسي": 2, "تدارك": 2, "طلبة": 2}, "b": {"examens": 4, "semestre": 2, "rattrapage": 2, "étudiants": 1}, "c": {"rice": 3, "salt": 2, "pan": 2, "water": 1}}
    got = topics.similar(papers, counts)
    assert got["a"][0][0] == "b" and any(" = " in w for w in got["a"][0][2]) and "c" not in got


@pytest.fixture
def served(tmp_path, monkeypatch):
    home = tmp_path / "home"
    src = home / "Documents"
    src.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_DATA_HOME", str(home / ".local/share"))
    (src / "facture mars.txt").write_text("Facture 31\nMiroirs, date : 12/03/2026\nTotal TTC : 1 250,000 DT\n", encoding="utf-8")
    (src / "invoice small.txt").write_text("Invoice 88\nDate: 04/05/2026\nAmount due: 90.00 DT\n", encoding="utf-8")
    (src / "فاتورة.txt").write_text("فاتورة الكهرباء\nالمبلغ الجملي 700 دينار بتاريخ 05/04/2026\n", encoding="utf-8")
    out = tmp_path / "lib"
    library.build(src, out, log=lambda *_: None)
    srv = make_server(out, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/"

    def call(path, body=None, headers=None):
        r = urllib.request.Request(base + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(r) as x:
                return x.status, json.load(x)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    yield src, out, call
    srv.shutdown()


def test_living_shelves(served):
    src, out, call = served
    assert len(call("api/shelves?say=invoices%20of%202026%20over%20500%20DT")[1]["books"]) == 2
    s, d = call("api/shelves", {"do": "keep", "say": "Invoices over 1000 DT"})
    assert s == 200 and len(d["shelves"][0]["books"]) == 1
    assert Living(out).all()[0]["name"] == "Invoices over 1000 DT"
    assert call("api/shelves", {"do": "drop", "id": d["shelves"][0]["id"]})[1]["shelves"] == []


def test_files_over_the_server(served):
    src, out, call = served
    f = call(f"api/folder?path={urllib.request.quote(str(src))}")[1]
    assert {x["name"] for x in f["files"]} == {"facture mars.txt", "invoice small.txt", "فاتورة.txt"}
    plan = call("api/files", {"do": "plan", "path": str(src)})[1]["rows"]
    assert {Path(r["to"]).name for r in plan} == {"Invoices"}
    s, e = call("api/files", {"do": "spread", "pairs": [{"from": r["from"], "to": r["to"]} for r in plan]})
    assert s == 200 and (src / "Invoices" / "facture mars.txt").exists()
    call("api/files", {"do": "undo", "id": e["id"]})
    assert (src / "facture mars.txt").exists() and not (src / "Invoices").exists()
    e = call("api/files", {"do": "delete", "paths": [str(src / "invoice small.txt")]})[1]
    assert not (src / "invoice small.txt").exists()
    call("api/files", {"do": "undo", "id": e["id"]})
    assert (src / "invoice small.txt").exists()
    assert call("api/files", {"do": "delete", "paths": ["/etc/hostname"]})[0] == 400
    assert call("api/files", {"do": "delete", "paths": [str(src / "invoice small.txt")]}, {"Origin": "http://elsewhere.example"})[0] == 403


def test_names_over_the_server(served, monkeypatch):
    from papershelf import disk
    src, out, call = served
    monkeypatch.setattr(disk, "roots", lambda: [str(src)])      # never the real disk of who runs the tests
    call("api/files", {"do": "disk", "on": True, "roots": None})
    for _ in range(1200):                       # a real disk of Windows takes longer
        if not call("api/disk")[1]["busy"]:
            break
        time.sleep(.1)
    r = call("api/names?q=facture")[1]
    assert "facture mars.txt" in [x["name"] for x in r["rows"]]
    call("api/files", {"do": "disk", "on": False})


def test_desk_without_windows(monkeypatch):
    if desk.WIN:
        return
    seen = []
    monkeypatch.setattr(desk, "window", lambda u, s=None: seen.append(u))
    d = desk.Desk("http://127.0.0.1:1/")
    d.search()
    d.search()                                  # a key held down opens one window
    threading.Timer(.1, d.quit).start()
    d.run()
    assert seen == ["http://127.0.0.1:1/quick.html"] and d.state()["startup"] is False
