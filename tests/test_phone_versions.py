"""The door for the phone, and the versions of an exam. The answers are checked here with plain fractions, not with the code that made them."""
import importlib.util
import json
import random
import re
import threading
import time
import urllib.error
import urllib.request
from fractions import Fraction as F
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from papershelf import phone, sheet, variants

needs_cv2 = pytest.mark.skipif(not importlib.util.find_spec("cv2"), reason="opencv comes with the eyes, which are optional")

FN = "Soit $f(x)=x^{2}-4x+3$\n1) Calculer $f(0)$ puis $f(1)$\n2) Résoudre l'équation $f(x)=0$\n3) Montrer que $f(x)=(x-2)^{2}-1$"
TRI = "ABC est un triangle tel que $AB=10,AC=6$ et $BC=8$.\n1) Montrer que ABC est rectangle en C.\n2) Soit H le projeté orthogonal du point C sur la droite (AB).\n\ta) Montrer que $CH=\\frac{24}{5}$\n\tb) En déduire AH."
SEQ = "On considère la suite $(U_{n})$ définie par $U_{0}=5$ et $U_{n+1}=\\frac{1}{2}U_{n}+1$.\n1) Calculer $U_{1}$ et $U_{2}$.\n2) On pose $V_{n}=U_{n}-2$.\n\ta) Montrer que $V_{n+1}=\\frac{1}{2}V_{n}$\n\tb) Calculer $V_{0}$."
QCM = "Choisir la bonne réponse. La capitale de la Tunisie est :\na) Sfax\nb) Tunis\nc) Sousse"


def num(t):
    m = re.fullmatch(r"(-?)\\frac\{(\d+)\}\{(\d+)\}", t)
    return F(int(m[1] + m[2]), int(m[3])) if m else F(t)


def polynomial(t):
    m = re.search(r"f\(x\)=x\^\{2\}(?:([+-]\d*)x)?([+-]\d+)?", t)
    b = {"+": 1, "-": -1, None: 0}.get(m[1], m[1])
    return lambda x: x * x + int(b) * x + int(m[2] or 0)


# ---------- versions ----------
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_new_numbers_keep_a_polynomial_true(seed):
    r = variants.vary(FN, seed=seed)
    assert r["changed"] and r["text"] != FN
    f = polynomial(r["text"])
    m = re.search(r"\(x([+-]\d+)\)\^\{2\}([+-]\d+)", r["text"])
    assert m and all(f(x) == (x + int(m[1])) ** 2 + int(m[2]) for x in range(-4, 5))
    for x, y in re.findall(r"f\((-?\d+)\)=([^$]+)\$", r["answer"]):
        assert f(int(x)) == num(y)
    roots = re.search(r"\\\{(.+?)\\right\\\}", r["answer"])[1].split(";")
    assert roots and all(f(num(x)) == 0 for x in roots)


@pytest.mark.parametrize("seed", [1, 2])
def test_new_numbers_keep_a_triangle_right(seed):
    r = variants.vary(TRI, seed=seed)
    ab, ac, bc = (num(re.search(rf"{k}=(\d+)", r["text"])[1]) for k in ("AB", "AC", "BC"))
    assert r["changed"] and ab ** 2 == ac ** 2 + bc ** 2
    assert num(re.search(r"CH=([^$]+)\$", r["text"])[1]) == ac * bc / ab
    assert num(re.search(r"AH=([^$]+)\$", r["answer"])[1]) == ac * ac / ab


def test_new_numbers_keep_a_sequence_geometric():
    r = variants.vary(SEQ, seed=4)
    u0, q, b = num(re.search(r"U_\{0\}=([^$]+)\$", r["text"])[1]), *(lambda m: (num(m[1]), int(m[2])))(re.search(r"U_\{n\+1\}=(\S+?)U_\{n\}([+-]\d+)", r["text"]))
    c = int(re.search(r"V_\{n\}=U_\{n\}([+-]\d+)", r["text"])[1])
    q2 = num(re.search(r"V_\{n\+1\}=(\S+?)V_\{n\}", r["text"])[1])
    assert r["changed"] and q == q2 and all(q * u + b + c == q * (u + c) for u in (0, 1, 7))
    assert num(re.search(r"V_\{0\}=([^$]+)\$", r["answer"])[1]) == u0 + c
    assert num(re.search(r"U_\{1\}=([^$]+)\$", r["answer"])[1]) == q * u0 + b


@pytest.mark.parametrize("text", [
    "ABCD est un quadrilatère tel que $AB=5$.\n1) Montrer que ABCD est un parallélogramme.",
    "Soit $f(x)=x^2-5x+6$.\n1) Montrer que $f(x)=(x-2)(x-4)$.",            # false from the start
    "Une lampe coûte 12 dinars. Amine achète 5 lampes.\n1) Calculer le prix total."])
def test_numbers_stay_when_the_exercise_cannot_be_checked(text):
    r = variants.vary(text, seed=1)
    assert not r["changed"] and r["why"] and r["text"] in ("", text)


def test_choices_are_mixed_with_their_answer():
    seen = set()
    for s in range(8):
        t, a = variants.mix_choices(QCM, "b)", random.Random(s))
        right = next(x for x in t.splitlines() if x.startswith(a.strip()[:2]))
        assert "Tunis" in right and "Tunisie" not in right
        assert sorted(x[3:] for x in t.splitlines()[1:]) == ["Sfax", "Sousse", "Tunis"]
        seen.add(t)
    assert len(seen) > 2


COS = r"""On considère la fonction f définie par :
$f(x)=2\cos^{2}x$ − $\sin x+1$
1) Calculer $f(\frac{\pi}{6})$ et $f(\frac{13\pi}{3})$
2) montrer que $f(x)=-2\sin^{2}x$ - $\sin x+3$
	b) en déduire l'ensemble des solutions de l'équation $f(x)=0$
3) a) montrer que pour tout réel x on a :
$f(x)=-2(\sin x-1)(\sin x+\frac{3}{2})$"""


def test_a_formula_in_two_pieces():
    """The reader of photos sometimes cuts a formula at a sign. Half of it gave wrong answers, and called a false line true."""
    one = COS.replace("$ − $", "-").replace("$ - $", "-")
    r = variants.work_out(COS)
    assert r["answer"] == variants.work_out(one)["answer"] and not r["part"]
    assert r"f(\frac{\pi}{6})=2$" in r["answer"] and r"\frac{3}{2} - \frac{\sqrt{3}}{2}" in r["answer"] and r"\frac{3 \pi}{2}" not in r["answer"]
    assert "3) a) Vérifié" in r["answer"]
    assert "3) a) Vérifié" not in variants.work_out(COS.replace(r"\frac{3}{2})$", "1)$"))["answer"]          # misread: the line is false, and is not called true
    assert variants.joined("Soit $f(x)=x^{2}$ - $3x+2$ sur $I$, et $A$ - $B$") == "Soit $f(x)=x^{2}-3x+2$ sur $I$, et $A$ - $B$"
    assert len(variants.whole(COS)) == len(COS)
    for t in ("Soit $f(x)=x^{2}$ + 3x+2\n1) Calculer $f(1)$", "Soit $f(x)=x^{2}$ - 3x+2\n1) Résoudre $f(x)=0$"):      # the rest stands outside the formula: no answer rather than a wrong one
        r = variants.work_out(t)
        assert r["part"] and "f(1)=1" not in r["answer"] and "{0" not in r["answer"]
    v = variants.vary("Soit $f(x)=x^{2}$ - $5x+6$\n1) Calculer $f(1)$\n2) Résoudre $f(x)=0$", seed=4)
    assert v["first"].startswith("1) $f(1)=2$") and v["changed"]


def test_versions_of_a_sheet(tmp_path):
    items = [{"text": t, "points": p, "figures": []} for t, p in ((FN, "4"), (TRI, "5"), ("Citer trois fruits.", "2"), (QCM, "1"))]
    items[2]["answer"] = "pomme, poire, figue"
    sid = sheet.save(tmp_path, {"head": {"title": "Devoir", "lang": "fr"}, "look": {}, "items": items})
    say = sheet.versions(tmp_path, sid, 3, True, True)
    assert "B and C" in say and "2 of 4" in say
    a = sheet.load(tmp_path, sid)
    b, c = (sheet.load(tmp_path, v["id"]) for v in a["versions"])
    assert [v["old"] for v in a["versions"]] == [False, False] and len(sheet.kept(tmp_path)) == 1
    assert [e["text"] for e in a["items"]] == [FN, TRI, items[2]["text"], QCM] and a["items"][0]["answer"]
    for v in (b, c):
        assert sorted(e["src"] for e in v["items"]) == [0, 1, 2, 3] and [e["src"] for e in v["items"]] != [0, 1, 2, 3]
        by = {e["src"]: e for e in v["items"]}
        assert by[0]["was"] and by[1]["was"] and by[2]["why"] and by[2]["answer"] == "pomme, poire, figue" and by[3]["mixed"]
    texts = [FN, *(next(e["text"] for e in v["items"] if e["src"] == 0) for v in (b, c))]
    assert len(set(texts)) == 3
    k = sheet.key(tmp_path, b["id"])
    assert [v["name"] for v in k["versions"]] == ["A", "B", "C"]
    # one exercise again, then with the numbers of A
    i = next(i for i, e in enumerate(b["items"]) if e["src"] == 0)
    assert sheet.again(tmp_path, b["id"], i, "new")["text"] not in texts
    assert sheet.again(tmp_path, b["id"], i, "same")["text"] == FN
    # a changed exercise in A is noticed, and the versions go with their sheet
    a["items"][0]["text"] += " "
    sheet.save(tmp_path, a)
    assert all(v["old"] for v in sheet.load(tmp_path, sid)["versions"])
    sheet.drop(tmp_path, sid)
    assert not list(sheet.folder(tmp_path).iterdir())


# ---------- the phone ----------
class Watch:
    def __init__(self, folder):
        self.folder, self.wake, self.state = folder, threading.Event(), {"busy": False}


@pytest.fixture()
def door(tmp_path, monkeypatch):
    monkeypatch.setattr(phone, "address", lambda: "127.0.0.1")
    (tmp_path / "files").mkdir()
    (tmp_path / "lib").mkdir()
    d = phone.Phones(tmp_path / "lib", Watch(tmp_path / "files"), None, port=0)
    yield d
    d.close()


def ask(door, path, data=None, cookie="", **head):
    kind = "application/x-papershelf" if isinstance(data, bytes) else "application/json"
    body = data if isinstance(data, (bytes, type(None))) else json.dumps(data).encode()
    r = urllib.request.Request(f"http://127.0.0.1:{door.srv.server_address[1]}{path}", body, {**({"Content-Type": kind} if body else {}), **({"Cookie": cookie} if cookie else {}), **{k.replace("_", "-"): v for k, v in head.items()}})
    try:
        with urllib.request.urlopen(r) as a:
            return a.status, a.read(), a.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def let_in(door, name="Galaxy", remember=True):
    key = door.invite(remember)["url"].rsplit("/", 1)[1]
    s, _, h = ask(door, "/pair", {"code": key, "name": name})
    assert s == 200 and "HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"]
    assert ask(door, "/pair", {"code": key, "name": "second"})[0] == 403                                # a code works once
    return h["Set-Cookie"].split(";")[0]


def photo():
    im = Image.new("RGB", (900, 1200), "#5a4632")
    ImageDraw.Draw(im).polygon([(120, 100), (800, 130), (780, 1090), (100, 1060)], fill="#f4f1ea")
    for y in range(220, 900, 60):
        ImageDraw.Draw(im).line([(200, y), (700, y + 15)], fill="#222", width=6)
    b = BytesIO()
    im.save(b, "JPEG")
    return b.getvalue()


def send(door, me, batch, *files):
    for n, b in files:
        assert ask(door, "/send", b, me, X_Batch=batch, X_Name=n)[0] == 200


def wait(door, me):
    for _ in range(1500):
        j = json.loads(ask(door, "/state", cookie=me)[1])["jobs"][0]
        if not j["busy"]:
            return j
        time.sleep(.1)
    raise AssertionError("it never ended")


def test_strangers_stay_out(door):
    me = let_in(door)
    assert ask(door, "/state")[0] == ask(door, "/state", cookie="shelf=guess")[0] == ask(door, "/go", {"batch": "0" * 16, "what": "keep"})[0] == 401
    assert ask(door, "/send", b"x", X_Batch="0" * 16, X_Name="a.jpg")[0] == 401
    assert ask(door, "/state", cookie=me)[0] == 200
    assert ask(door, "/state", cookie=me, Host="evil.example:8790")[0] == 403                            # a website that points its name here
    assert ask(door, "/send", b"x", me, X_Batch="0" * 16, X_Name="a.jpg", Origin="http://evil.example")[0] == 403
    for p in ("/library.db", "/data/library.js", "/api/state", "/../phones.json", "/get/" + "0" * 16 + "/0"):
        assert ask(door, p, cookie=me)[0] == 404
    assert me.split("=")[1] not in door.file.read_text()                                                  # only a fingerprint of the key is written
    assert not phone.near("8.8.8.8") and phone.near("192.168.1.7") and phone.near("::ffff:192.168.1.7")
    door.forget(door.state()["phones"][0]["id"])
    assert not door.srv or ask(door, "/state", cookie=me)[0] == 401


def test_files_from_the_phone(door):
    me = let_in(door)
    assert ask(door, "/go", {"batch": "a" * 16, "what": "keep"}, me)[0] == 400
    send(door, me, "a" * 16, ("..%2F..%2Fnotes.txt", b"hello"), ("notes.txt", b"again"))
    assert not list(door.watcher.folder.rglob("*.txt"))                                                   # nothing enters before the phone says so
    assert ask(door, "/go", {"batch": "a" * 16, "what": "pdf"}, me)[0] == 400                             # a text is no photo
    assert ask(door, "/go", {"batch": "a" * 16, "what": "keep"}, me)[0] == 200
    assert wait(door, me)["ok"] and sorted(p.name for p in (door.watcher.folder / phone.PLACE).iterdir()) == ["notes (2).txt", "notes.txt"]
    assert not list(door.watcher.folder.parent.glob("*.txt")) and door.watcher.wake.is_set()


@needs_cv2
def test_photos_become_one_pdf_that_only_its_phone_can_take(door):
    me, other = let_in(door), let_in(door, "Other")
    send(door, me, "b" * 16, ("p1.jpg", photo()), ("p2.jpg", photo()))
    ask(door, "/go", {"batch": "b" * 16, "what": "pdf", "title": "Mes / pages"}, me)
    j = wait(door, me)
    assert j["ok"] and j["get"] == ["Mes pages.pdf"]
    s, b, _ = ask(door, f"/get/{j['id']}/0", cookie=me)
    import pypdfium2
    pdf = pypdfium2.PdfDocument(b)
    im = pdf[0].render(scale=1).to_pil().convert("L")
    assert s == 200 and len(pdf) == 2 and min(im.getpixel((x, y)) for x in (15, im.width - 15) for y in (15, im.height - 15)) > 225      # the table is gone, the paper is white
    assert ask(door, f"/get/{j['id']}/0", cookie=other)[0] == 404 and json.loads(ask(door, "/state", cookie=other)[1])["jobs"] == []


def test_a_guest_is_forgotten_and_the_door_closes(door, monkeypatch):
    me = let_in(door, "Guest", remember=False)
    assert ask(door, "/state", cookie=me)[0] == 200 and not door.kept()["phones"]
    for p in door.live.values():
        p["end"] = 0
    door.tend()
    assert door.srv is None
    let_in(door)
    monkeypatch.setattr(phone, "address", lambda: "192.168.50.4")                                         # the laptop is in another network now
    door.tend()
    assert door.srv is None and not door.state()["here"]


# ---------- what the program understands of longer exercises (all invented for these tests) ----------
def term(t, n):
    """A general term in LaTeX, as a number."""
    t = re.sub(r"\\left\(\\frac\{(\d+)\}\{(\d+)\}\\right\)\^\{n\}", lambda m: f"(F({m[1]},{m[2]})**n)", t).replace("\\cdot", "*")
    t = re.sub(r"\\frac\{([^{}]*)\}\{(\d+)\}", r"((\1)*F(1,\2))", t)
    return eval(re.sub(r"(\d)\s*n\b", r"\1*n", t), {"F": F, "n": n})


def test_a_number_to_find_and_a_sum():
    r = variants.work_out("Un lac a $W_{0}=20$ carpes, puis $W_{n+1}=\\frac{1}{2}W_{n}+6$. On note $T_{n}=W_{n}-c$.\n1) Trouver la constante c pour que $(T_{n})$ soit géométrique de raison $\\frac{1}{2}$\n2) Exprimer $T_{n}$\n3) Soit $S_{n}=T_{0}+T_{1}+\\cdots+T_{n}$. Exprimer $S_{n}$")
    assert not r["why"] and "$c=12$" in r["answer"]
    t, s = (re.search(rf"\${k}_\{{n\}}=([^$]+)\$", r["answer"])[1] for k in "TS")
    for n in range(6):
        assert term(t, n) == F(8, 2 ** n) and term(s, n) == sum(F(8, 2 ** k) for k in range(n + 1))


def test_neither_arithmetic_nor_geometric():
    ask = "Soit $W_{0}=%s$ et $W_{n+1}=2W_{n}+%s$.\n1) Calculer $W_{1}$, puis montrer que $(W_{n})$ n'est ni arithmétique ni géométrique."
    good = variants.work_out(ask % (1, 3))
    assert not good["why"] and "$W_{1}=5$" in good["answer"] and "pas arithm" in good["answer"] and "pas géom" in good["answer"]
    assert variants.work_out(ask % (3, 0))["why"]          # 3, 6, 12 is geometric: the statement is false


def test_the_rest_is_left_to_the_teacher():
    r = variants.work_out("Soit $h(x)=\\sin^{2}x-1$\n1) Calculer $h(\\frac{\\pi}{2})$\n2) Montrer que, pour tout x :\n$h(x)=-\\cos^{2}x$\n3) Montrer que $h(x)\\leq0$")
    assert r["part"] and r["why"] and "=0$" in r["answer"] and r["answer"].count("(à rédiger)") == 1
    assert variants.work_out("ABCD est un carré.\n1) Montrer que ABCD est un losange.")["answer"] == ""
