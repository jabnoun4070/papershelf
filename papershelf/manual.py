"""The guide as Warqa knows it: which card answers "how do I …", in French, English or Arabic. No model is needed. The cards are made by tools/guide.py."""
import json
import re
from functools import lru_cache
from pathlib import Path

from .metadata import fold

CARDS = Path(__file__).parent / "web" / "guide" / "cards.json"
HOW = re.compile(r"(?:how (?:do|can|could|would|should) (?:i|we|you)|how to|show me how|where (?:do|can) i|comment(?: est ce que)?(?: je| on| peut on| puis je| faire)?|montre moi comment|ou (?:est ce que je|puis je|peut on)|كيفيه|كيف|كيفاش|وين نلقي)\b")
SMALL = set(fold("how do can could would should i we you to the a an of in on my me with from it is are for and or this that what where please warqa show get into put make use one comment je on peut puis faire est ce que un une des les le la l d de du dans sur mon ma mes avec pour et ou à a en moi montre qu كيف كيفاش من في على الى إلى عن هل يمكن يمكنني أن ان ما هو هي").split())


def _words(t: str) -> list[str]:
    out = []
    for w in re.findall(r"\w+", fold(t)):
        w = re.sub(r"^(?:وال|بال|لل|ال)(?=\w{3})", "", w)
        if re.fullmatch(r"[ان][\u0621-\u064a]{3}", w):
            w = w[1:]                                            # I draw, we draw: draw
        if len(w) > 1 and w not in SMALL:
            out.append(re.sub(r"(?:ing|es|s|e|er|ا|ة|ه)$", "", w) if len(w) > 4 else re.sub(r"s$", "", w) if len(w) > 3 else w)
    return out


THING = {"fichi", "file", "document", "ملف", "ملفا"}


@lru_cache(maxsize=1)
def cards() -> list[dict]:
    try:
        L = json.loads(CARDS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    seen: dict[str, int] = {}
    for c in L:
        c["_name"], c["_ask"] = set(_words(c["name"])), set(_words(c["ask"]))
        c["_all"] = c["_name"] | c["_ask"]
        for w in c["_all"]:
            seen[w] = seen.get(w, 0) + 1
    for c in L:
        c["_worth"] = {w: 1 / seen[w] ** .5 for w in c["_all"]}
    return L


def find(text: str) -> dict | None:
    """The card for a question how something is done, or nothing: a wrong page is worse than an ordinary answer."""
    f = " ".join(re.sub(r"[^\w\s]+", " ", fold(text)).split())
    m = HOW.match(re.sub(r"^(?:please|warqa|hey|hi|salut|bonjour|dis moi|tell me)\s+", "", f))
    if not m or len(f) > 200:
        return None
    ws = [w for w in dict.fromkeys(_words(f))]
    less = [w for w in ws if w not in THING]             # “a file” says little about what is wanted, when the other word says it all
    if set(less) - {"open", "ouvrir", "افتح"} and any(c["_worth"].get(w, 0) >= .99 for c in cards() for w in less):
        ws = less
    if not ws:
        return None
    best = sorted(((sum(c["_worth"].get(w, 0) * (1.25 if w in c["_name"] else 1) for w in ws), sum(w in c["_all"] for w in ws), c) for c in cards()), key=lambda x: -x[0])
    if not best or best[0][1] < max(1, .6 * len(ws)) or best[0][0] < .55:
        return None
    return best[0][2]


def told(c: dict, lang: str) -> dict:
    """The card for her bubble."""
    s = [re.sub(r"[*`]", "", x) for x in c["parts"]["Steps"]]
    return {"name": c["name"], "app": c["app"], "steps": s if lang not in ("fr", "ar") else [], "say": c["fr"] if lang == "fr" else c["ar"] if lang == "ar" else "", "go": c["go"], "id": c["id"], "walk": s if c["app"] != "FlowCraft" else []}
