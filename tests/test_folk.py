"""The book of people over time, and what Warqa says about it. Every person, number, school and company here is invented."""
import imaplib
from email.utils import formataddr

import crowd as W
import pytest
from fake_mail import SENT, Server, mail
from test_contacts import E, ME

from papershelf import contacts as C
from papershelf import folk as F
from papershelf import folkask as Q
from papershelf import post
from papershelf.people import _key, alike
from papershelf.spirit import _flat

now_ = lambda c, k: [x["v"] if k != "posts" else x["post"] for x in c.get(k, []) if not x.get("old") and not x.get("ask")]
old_ = lambda c, k: [x["v"] if k != "posts" else x["post"] for x in c.get(k, []) if x.get("old")]


# ---------- how well a signature is read ----------
@pytest.mark.parametrize("who,sign,styles", [(W.person, W.sign, W.STYLES), (W.person2, W.sign2, W.STYLES2), (W.person3, W.sign3, W.STYLES3), (W.person4, W.sign4, {**W.STYLES, **W.STYLES2, **W.STYLES3})])
def test_an_invented_crowd_is_read(who, sign, styles):
    W.rnd.seed(5)
    good, all_, n = dict.fromkeys("ntpo", 0), dict.fromkeys("ntpo", 0), 400 // len(styles)
    for st in styles:
        for _ in range(max(6, n)):
            p = who()
            text, knows = sign(p, st)
            head = W.rnd.choice([p["name"], p["name"].lower(), f"{p['last']}, {p['first']}", p["last"].upper() + " " + p["first"]])
            r = next((r for r in C.of_mail({"name": head, "addr": p["mail"], "text": text, "kind": "work"}, set()) if r.get("name") and alike(r["name"], p["name"])), {})
            ok = {"n": bool(r), "t": any(C.tail(x)[-7:] == p["tail"][-7:] for x in r.get("phones", [])), "p": all(w in _flat(f"{r.get('post', '')} {r.get('unit', '')}") for w in _flat(p["post"]).split() if len(w) > 3), "o": C.same_house(r.get("org", ""), p["org"]) or C.same_house(f"{r.get('unit', '')}, {r.get('org', '')}".strip(", "), p["org"])}
            for k in knows:
                if k in good:
                    good[k] += ok[k]
                    all_[k] += 1
    assert {k: round(good[k] / all_[k], 3) for k in good if good[k] < .955 * all_[k]} == {}


def test_figures_of_other_kinds_are_no_phones():
    for text in ("Bonjour,\nRIB : 08 006 0123456789012 34\nMontant : 12 500,000 DT", "Join Zoom Meeting\nMeeting ID: 812 3456 7890\nPasscode: 482913\nOne tap mobile\n+16465588656,,81234567890# US"):
        assert not [r for r in C.of_mail({"name": "Nora Fern", "addr": "nora@fern.example", "text": text, "kind": "work"}, set()) if r.get("phones")]


# ---------- a year of mails ----------
class Year:
    def __init__(self, tmp_path, monkeypatch):
        self.s, self.n, self.out = Server(), 0, tmp_path / "lib"
        monkeypatch.setattr(post, "_connect", lambda h, p: imaplib.IMAP4("127.0.0.1", self.s.server_address[1], timeout=20))
        monkeypatch.setitem(post.FIRST, "days", 365)
        (self.out / "data").mkdir(parents=True)

    def put(self, name, addr, days, text, subj=None, head=None):
        self.n += 1
        self.s.put(mail(formataddr((name, addr)), ME, subj or f"Dossier {self.n}", text + "\n", head=head), days=days)

    def read(self):
        post.add(self.out, "nora@gmail.com", "abcd efgh ijkl mnop")
        post.Post(self.out, lambda *a: None, lambda: None).look(post.state(self.out)["accounts"][0])
        self.book = F.about(self.out)

    def card(self, name):
        l = [c for c in self.book["cards"] if _key(name) in [_key(x) for x in (c["name"], *c.get("also", []))]]
        assert len(l) == 1, (name, len(l))
        return l[0]

    def ask(self, t, T=E):
        q = Q.asked(self.out, t, _flat(t))
        return "\n".join(e["say"] for e in Q.answer(q, T) if "say" in e) if q else ""


SIGN = "Bonjour,\nVoici le dossier.\n\nCordialement,\n{}\n{}\n{}\nTél : {}"


@pytest.fixture(scope="module")
def year(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    y = Year(tmp_path_factory.mktemp("year"), mp)
    sig = lambda n, p, o, t: SIGN.format(n, p, o, t)
    # a new post, a new number, from the same address
    for d in (300, 200, 100):
        y.put("Basile Quirou", "basile@gmail.com", d, sig("Basile Quirou", "Comptable", "Verdex SARL", "71 222 333"))
    for d in (12, 5):
        y.put("Basile Quirou", "basile@gmail.com", d, sig("Basile Quirou", "Directeur financier", "Clinique du Val Fleuri", "72 444 555"))
    # a new address, announced from the old one
    y.put("Rym Belhouane", "rym@verdex.example", 90, sig("Rym Belhouane", "Cheffe de projet", "Verdex SARL", "98 111 222"))
    y.put("Rym Belhouane", "rym@verdex.example", 20, "Bonjour,\nVeuillez noter ma nouvelle adresse mail : rym.b@neuf.example\nCordialement,\nRym Belhouane")
    y.put("Rym Belhouane", "rym.b@neuf.example", 8, sig("Rym Belhouane", "Cheffe de projet", "Verdex SARL", "98 111 222"))
    # somebody who only uses a known name
    y.put("Wided Trabsi", "wided@verdex.example", 60, sig("Wided Trabsi", "Assistante de direction", "Verdex SARL", "98 333 444"))
    y.put("Wided Trabsi", "wided.help@gmx.example", 3, "Bonjour,\nVoici mon nouveau numéro, écris-moi vite.\nCordialement,\nWided Trabsi\nTél : +216 99 999 111", subj="Urgent")
    y.put("Wided Trabsi", "a@paypa1-help.example", 2, "Your account has been suspended. Verify your account immediately, act now.\nWided Trabsi\nTel: +216 98 888 777", subj="Final notice")
    # an address that is dead, somebody who left, one chair and two people after one another
    y.put("Côme Daravel", "come@tilleuls.example", 80, sig("Côme Daravel", "Professeur", "Lycée des Tilleuls", "98 555 666"))
    y.put("Mail Delivery Subsystem", "mailer-daemon@googlemail.com", 4, "Address not found\nYour message wasn't delivered to come@tilleuls.example because the address couldn't be found.", subj="Delivery Status Notification (Failure)")
    y.put("Solène Ornant", "solene@tilleuls.example", 70, sig("Solène Ornant", "Bibliothécaire", "Lycée des Tilleuls", "98 777 888"))
    y.put("Solène Ornant", "solene@tilleuls.example", 6, "Bonjour, je ne suis plus en poste au lycée. Merci.\nSolène Ornant")
    for d in (250, 120):
        y.put("Anselme Vastel", "anselme@toits.example", d, sig("Anselme Vastel", "Directeur", "École Nationale des Toits", "70 101 202"))
    y.put("Maëlle Morlou", "maelle@toits.example", 40, sig("Maëlle Morlou", "Maître assistante", "École Nationale des Toits", "98 121 212"))
    y.put("Yoris Belcourt", "yoris@toits.example", 9, "Chers collègues,\nMaëlle Morlou est nommée directrice de l'École Nationale des Toits à compter du 1 décembre 2026.\nCordialement,\nYoris Belcourt")
    y.s.put(mail(ME, "Rym Belhouane <rym.b@neuf.example>", "Re: Dossier", "Merci"), box=SENT, days=7)
    for k in range(3):
        for name, a, subj, text in W.NOISE:
            y.put(name, a, 30 * k + 11, text, subj=subj, head={"List-Unsubscribe": "<https://x.example/u>"} if a.startswith(("news", "messages", "notif")) else None)
    y.read()
    yield y
    y.s.shutdown()
    mp.undo()


def test_what_changed_and_what_was_before(year):
    c = year.card("Basile Quirou")
    assert now_(c, "posts") == ["Directeur financier"] and old_(c, "posts") == ["Comptable"] and now_(c, "phones") == ["72 444 555"] and old_(c, "phones") == ["71 222 333"]
    c = year.card("Rym Belhouane")
    assert now_(c, "mails") == ["rym.b@neuf.example"] and old_(c, "mails") == ["rym@verdex.example"] and now_(c, "phones") == ["98 111 222"]
    c = year.card("Côme Daravel")
    assert c["mails"][0]["dead"] and now_(c, "phones") == ["98 555 666"]
    assert year.card("Solène Ornant")["left"] and not now_(year.card("Solène Ornant"), "posts")
    a, b = year.card("Anselme Vastel"), year.card("Maëlle Morlou")
    assert old_(a, "posts") == ["Directeur"] and a["posts"][0]["next"] == b["id"] and b["posts"][0]["prev"] == a["id"] and _flat(b["posts"][0]["post"]) == "directrice"
    assert {(x["k"], x["name"]) for x in year.book["news"]} >= {("post", "Basile Quirou"), ("phone", "Basile Quirou"), ("mail", "Rym Belhouane"), ("dead", "Côme Daravel"), ("left", "Solène Ornant"), ("post", "Maëlle Morlou"), ("ask", "Wided Trabsi")}


def test_a_borrowed_name_is_asked_and_noise_stands_aside(year):
    c = year.card("Wided Trabsi")
    assert now_(c, "phones") == ["98 333 444"] and [x["v"] for x in c["mails"] if x.get("ask")] == ["wided.help@gmx.example"]
    aside = {(x["kind"], x["addr"]) for x in year.book["aside"]}
    assert ("trap", "a@paypa1-help.example") in aside and ("trap", "alert@paypa1-secure.example") in aside and ("cold", "sales@seo-boost.example") in aside and ("cold", "editor@gje-journals.example") in aside
    assert next(x for x in year.book["aside"] if x["addr"] == "a@paypa1-help.example")["as"] == c["id"] and len(aside) == len(year.book["aside"])      # one line for one sender
    assert {c["name"] for c in year.book["cards"] if c["ring"] == "in"} == {"Basile Quirou", "Rym Belhouane", "Wided Trabsi", "Côme Daravel", "Solène Ornant", "Anselme Vastel", "Maëlle Morlou", "Yoris Belcourt"}
    vcf = F.cards(year.out).decode()
    assert "Winslowe" not in vcf and "71 222 333" not in vcf and "72444555" in vcf.replace(" ", "")


@pytest.mark.parametrize("ask,want,never", [
    ("what is the number of Basile Quirou?", "72 444 555", "71 222 333"), ("what was the old number of Basile Quirou?", "71 222 333, until", ""), ("quel était l'ancien poste de Basile Quirou ?", "Comptable", ""),
    ("who is Maëlle Morlou?", "Anselme Vastel held this post before", ""), ("who was the director of the École Nationale des Toits before?", "Anselme Vastel: Directeur", ""), ("qui est la directrice de l'école nationale des toits ?", "Maëlle Morlou", ""),
    ("what changed?", "Rym Belhouane: new address rym.b@neuf.example", ""), ("who left?", "Solène Ornant", "Basile"), ("who changed their number?", "72 444 555", "Solène"), ("ما الذي تغير في جهات الاتصال؟", "Basile Quirou", ""),
    ("whose number is 71222333?", "Basile Quirou", ""), ("who is a@paypa1-help.example?", "cheat", ""), ("is this number known: 98 888 777?", "cheat", "belongs"), ("whose number is 99 999 111?", "not confirmed", ""), ("whose number is 55 000 123?", "never saw", ""),
    ("who works at Verdex SARL?", "Rym Belhouane: Cheffe de projet", "Côme"), ("what links Rym Belhouane and Wided Trabsi?", "Verdex", ""), ("what links Rym Belhouane and Côme Daravel?", "Nothing", ""),
    ("when did I last hear from Côme Daravel?", "last mail from Côme Daravel", ""), ("who is Kate Winslowe?", "never asked for", ""), ("how many people do I know?", "I know 8 people", ""), ("who has no phone number?", "Yoris Belcourt", "Basile"), ("list the directors", "Basile Quirou", "Kate"),
])
def test_questions_about_people(year, ask, want, never):
    said = year.ask(ask)
    assert want in said and not (never and never in said), said


@pytest.mark.parametrize("ask", ["what changed in version 2?", "who wrote Hamlet?", "is there a conflict of interest in the paper?", "what is new in the literature about MRI?", "show me the thesis", "list the files about MRI", "what was the old method?", "who was the first president of Tunisia?", "call mom", "tell me about deep learning",
                                 "what is a gradient?", "how many equations are in the thesis?", "who is this?", "quoi de neuf ?", "write a mail to Basile Quirou", "what is the number of layers?", "translate this: who is Basile Quirou?"])
def test_other_questions_go_on(year, ask):
    assert year.ask(ask) == ""


def test_the_words_of_the_first_page_and_of_a_card(year):
    for lang, word in (("en", "I know 8 people"), ("fr", "Je connais 8 personnes"), ("ar", "عدد الأشخاص: 8")):
        T = F.tongued(lang)
        assert word in Q.brief(year.out, T)[0] and F.tell(year.out, year.card("Maëlle Morlou"), T)
    t = F.ties(year.out, year.card("Anselme Vastel")["id"])["through"]
    assert any(x["kind"] == "next" for x in t) and any(x["kind"] == "place" and x.get("old") for x in t)


# ---------- many mails ----------
def test_one_person_who_signs_in_many_ways_does_not_change(tmp_path):
    out, base = tmp_path / "lib", 1_790_000_000
    (out / "data").mkdir(parents=True)
    W.rnd.seed(9)
    people = [W.person4() for _ in range(40)]
    d = F.load(out)
    ix = F.Index(d, {})
    n = 0
    names = set()
    for p in people:
        if _key(p["name"]) in names:
            continue
        names.add(_key(p["name"]))
        p["mail"] = f"{len(names)}{p['mail']}"
        for st in W.rnd.sample(["stack", "caps", "bars", "comma", "post at place", "one post line", "title", "degree", "post above", "place above", "stars", "family first"], 6):
            n += 1
            m = {"id": n, "acc": "a", "at": base + n * 3600 * 20, "name": p["name"], "addr": p["mail"], "too": "[]", "subj": f"D{n}", "text": W.sign(p, st)[0], "kind": "work", "links": "[]", "why": "[]"}
            F._mail(d, ix, m, set(), {}, {})
    F.scripts(d)
    F._save(out, d)
    book = F.about(out)
    assert len(book["cards"]) == len(names) and not book["news"]
    assert not [c["name"] for c in book["cards"] if len(c.get("posts", [])) > 1 or len(c.get("phones", [])) > 1]


def test_who_asked_on_linkedin_and_who_is_connected():
    """The mails of LinkedIn say who asked and who is connected; a comment or an advert says nothing."""
    from papershelf import folk
    who = [{"id": "c1", "name": "Selma Ferch"}, {"id": "c2", "name": "Bruno Aldane"}, {"id": "c3", "name": "Nora Weil", "me": 1}]
    src = lambda n, name, t, box="invitations@linkedin.com", at=100, **r: ({"name": name, **r}, {"id": f"m{n}", "cls": "net", "addr": box, "t": t, "at": at + n})
    apart = [src(1, "Selma Ferch", "Me gustaría conectar", post="Moss painter"), src(2, "Selma Ferch", "Selma ha aceptado tu invitación"), src(3, "Lina Perdrel", "I'd like to connect"), src(4, "Bruno Aldane", "Bruno commented on a post", "notifications-noreply@linkedin.com"),
             src(5, "Marco Venn", "Marco sent you a message", "messaging-digest-noreply@linkedin.com"), src(6, "Émile Vernet", "Invitation", "invite@facebookmail.com")]
    l = folk._linked_in(apart, who, {folk._key(c["name"]): c for c in who})
    assert [(x["name"], x["k"], x.get("id")) for x in l] == [("Marco Venn", "joined", None), ("Selma Ferch", "joined", "c1"), ("Lina Perdrel", "asked", None)]
    assert who[0]["net"]["k"] == "joined" and "net" not in who[1] and l[1]["post"] == "Moss painter"
