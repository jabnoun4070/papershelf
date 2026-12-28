"""The guide: its cards are whole, their words stand on the screen, and Warqa finds the right one, or none."""
import json
import re
from pathlib import Path

import pytest

from papershelf import manual, spirit

WEB = Path(manual.__file__).parent / "web"


def test_the_cards_are_whole_and_say_what_the_screen_says():
    L = manual.cards()
    assert len(L) >= 29 and len({c["id"] for c in L}) == len(L)
    page = "\n".join(f.read_text(encoding="utf-8") for f in [*WEB.glob("*.js"), *WEB.glob("*.html")] if not f.name.startswith("lang-"))
    routes = set(re.findall(r"(?:Views \|\|= \{\}, \{|[,{] ?)(\w+): ?(?:view|\w+View|\w+)", page))
    for c in L:
        assert all(c[k] for k in ("name", "where", "needs", "fr", "ar", "ask", "chapter")) and c["parts"]["Steps"] and c["parts"]["Limits"], c["id"]
        assert not c["see"] or set(c["see"].split(", ")) <= {x["id"] for x in L}, c["id"]
        if c["app"] == "Papershelf":
            for b in re.findall(r"\*\*([^*]+)\*\*", " ".join(c["parts"]["Steps"])):
                assert all(x in page for x in b.split(", ")), (c["id"], b)
        assert not c["go"] or c["go"].split("?")[0].split("/")[0] in routes | {"figures", "files", "templates", "minds", "mail", "research", "writing", "sheet"}, c["go"]
    assert (WEB / "guide/guide.pdf").read_bytes()[:5] == b"%PDF-"


@pytest.mark.parametrize("say, card", [("How do I draw an exam figure?", "draw-an-exam-figure"), ("how can I put my files in order", "put-a-folder-in-order"), ("Warqa, how do I make a stencil for a mirror?", "make-a-stencil"), ("how to connect my gmail", "mail-and-dates"), ("how do I get a free key for Groq", "give-warqa-a-mind"), ("how do I update", "keep-it-safe"), ("how do I run a notebook", "run-code"), ("how do i remove the background of a photo", "work-on-a-photo"),
                                       ("comment faire une feuille d'exercices ?", "make-an-exam"), ("Comment dessiner un automate ?", "draw-an-exam-figure"), ("comment ranger mon dossier", "put-a-folder-in-order"), ("comment connecter mon gmail", "mail-and-dates"), ("comment corriger les fautes d'un texte", "write-and-correct"), ("كيف أرسم شكلا للاختبار؟", "draw-an-exam-figure"), ("كيف أصحح الأخطاء في نص", "write-and-correct"), ("كيف أربط البريد", "mail-and-dates")])
def test_the_right_card(say, card):
    assert (manual.find(say) or {}).get("id") == card
    assert spirit.understand(say)["act"] == "how"


@pytest.mark.parametrize("say", ["how do transformers work", "how do I solve this exercise", "how to convert 5 km to miles", "how do I sort a list in python", "how much did I pay for electricity", "comment calculer un déterminant", "how do I cook couscous", "find the course on trees", "كيف حالك", "how do I say good morning in German", "draw an automaton for ab"])
def test_no_card_when_it_is_another_question(say):
    assert manual.find(say) is None


def test_what_she_says():
    c = manual.find("how do I draw an exam figure")
    e, f = manual.told(c, "en"), manual.told(c, "fr")
    assert e["steps"] and "*" not in " ".join(e["steps"]) and f["say"].startswith("Ouvre") and not f["steps"] and json.dumps(e)
