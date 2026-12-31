"""Pictures from a phone: a post in which somebody says that they were promoted, and the cover of a thesis that was photographed.

The text of such pictures is read by the eyes, once, and kept beside the picture. A post tells only about the person who wrote it, and only when it says so itself.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from . import contacts as C
from .spirit import _flat

READ = 1
HINT = re.compile(r"\b(?:connect|follow(?:ing|ers?)?|suivre|se connecter|abonnes?|all activity|2nd|3rd|2e|promot\w*|promu\w*|nommee?|appointed|soutenue?|jury|memoire|mastere?|these|thesis|doctorat|obtention|annee univ\w*|ordre)\b|متابعه|ترقيه|مناقشه|اطروحه|مذكره")
AGE = re.compile(r"^(\d{1,3}) ?(mins?|min|h|hr?s?|d|j|w|sem|mo|mois|yr?s?|ans?|y|س|ي|د)\b")
DAYS = {"m": 0, "h": 0, "س": 0, "د": 0, "d": 1, "j": 1, "ي": 1, "w": 7, "s": 7, "mo": 30, "y": 365, "a": 365}
NEAR = re.compile(r"\s*[·•⋅.]*\s*(?:1st|2nd|3rd\+?|1er|2e|3e\+?|you|vous)\s*$", re.I)
PRESS = re.compile(r"^\W*(?:\w\+?\s+)?(?:connect|follow|following|suivre|se connecter|message|abonne|suivi|متابعه|تواصل)\b", re.I)
SELF = re.compile(r"\b(?:i|i'm|i’m|my|me|je|j'ai|j’ai|ma|mon|mes)\b|(?:يسرني|يسعدني|ترقيتي|تعييني)", re.I)
NEW = [re.compile(r, re.I) for r in (
    r"\bmy (?:recent |official )?(?:promotion|appointment|nomination) (?:to|as)(?: the)?(?: (?:rank|grade|position|role) of)?(?: an?)? (.{4,90})",
    r"\bi(?:'ve|’ve| have| was| am|'m|’m)?(?: just| officially| now| been| recently)* (?:promoted|appointed|named|nominated) (?:to|as)?(?: the)?(?: (?:rank|grade|position|role) of)?(?: an?)? ?(.{4,90})",
    r"\b(?:starting|started|start) (?:a |my )?new (?:position|role|job|chapter) as(?: an?)? (.{4,90})",
    r"\bma (?:promotion|nomination|titularisation) (?:au|à la|a la|en tant que|en qualité de|comme|en)(?: (?:grade|rang|poste) d[eu]'?)? ?(.{4,90})",
    r"\bj['’]ai (?:été|ete) (?:promue?|nommée?|nommee?|titularisée?)(?: (?:au|à la|en tant que|en qualité de|comme|en))?(?: (?:grade|rang|poste) d[eu]'?)? ?(.{4,90})",
    r"\bje (?:suis|viens d['’]être) (?:officiellement |désormais )?(?:promue?|nommée?)(?: (?:au|à la|en tant que|en qualité de|comme|en))?(?: (?:grade|rang|poste) d[eu]'?)? ?(.{4,90})",
    r"(?:ترقيتي|تعييني|تمت ترقيتي) (?:إلى|الى|في)?\s*(?:رتبة|منصب|درجة)?\s*(.{4,60})")]
STOP = re.compile(r"\s*(?:[.!;:]|,(?= (?:special|with|effective|starting|and|spécial|avec|à compter))|\b(?:speciali[sz]ing|specialized|after|following|effective|since|spécialité|après|depuis|à compter)\b|[\U0001F300-\U0001FAFF]).*$", re.S | re.I)
AT = re.compile(r"\s+(?:at|à l['’]|à la |à |au sein de (?:l['’])?|في )\s*(?=[A-Z\u0600-\u06ff])")


def _like_a_phone(m: dict) -> bool:
    w, h = (m.get("size") or [0, 0])[:2]
    return bool(w and h and 1.55 < h / w < 2.6)


def _worth(out, m: dict) -> bool:
    from .library import read_json
    if m.get("private") or "picture" not in (m.get("what") or "").lower():
        return False
    text = " ".join(l[4] for t in read_json(Path(out) / "papers" / m["id"] / "text.json", [])[:1] for l in t["l"])
    return len(HINT.findall(_flat(text))) > (0 if _like_a_phone(m) else 1) or _like_a_phone(m) and len(re.findall(r"[^\W\d_]{4,}", text)) < 25


def _day(rows: list, at: float) -> int:
    """“2w” under a name: the day of the post, counted back from the day of the picture."""
    for r in rows:
        if m := AGE.match(_flat(r[4])):
            u = m[2]
            return int(at - int(m[1]) * (DAYS["mo"] if u.startswith("mo") else DAYS.get(u[0], 0)) * 86400)
    return int(at)


def post(rows: list, at: float) -> dict | None:
    """What the writer of a post says about themselves: {name, cut, post, org, on}."""
    rows = sorted(rows, key=lambda r: (r[1], r[0]))
    for n, r in enumerate(rows):
        if not NEAR.search(r[4]) and not any(PRESS.match(x[4]) and x[0] > r[0] and abs(x[1] - r[1]) < 1.2 * (r[3] - r[1]) for x in rows):
            continue
        name = NEAR.sub("", r[4]).strip(" ·•")
        cut = bool(re.search(r"(?:\.{2,}|…)\s*$", name))
        name = re.sub(r"[\s.…]+$", "", name)
        if PRESS.match(name) or len(re.findall(r"[^\W\d_]{2,}", name)) < 2 or re.search(r"\d", name):
            continue
        high = r[3] - r[1]
        below = [x for x in rows[n + 1:] if x[1] > r[1] + .4 * high]
        end = next((x[1] for x in below if NEAR.search(x[4])), 1e9)      # the next post
        below = [x for x in below if x[1] < end]
        head = [x for x in below if x[1] < r[1] + 4.2 * high]
        body = " ".join(x[4] for x in below if x[1] > r[3] and not AGE.match(_flat(x[4])) and not PRESS.match(x[4]))
        if not SELF.search(body):
            continue
        for rule in NEW:
            if m := rule.search(body):
                said = STOP.sub("", m[1]).strip(" ,–—-")
                part = AT.split(said, maxsplit=1)
                what, org = part[0].strip(" ,"), (part[1].strip(" ,") if len(part) > 1 else "")
                from . import folk
                if folk.rank(what)[0] in ("other", "student") or len(what.split()) > 9:
                    continue
                return {"name": name, "cut": cut, "post": what, **({"org": org} if org else {}), "on": _day(head, at)}
    return None


def cover(rows: list) -> dict | None:
    """The cover of a thesis on a photo, without what the phone shows around it."""
    from . import people
    rows = [[*r[:4], re.sub(r"^\s*(?:Mime|Mrne|Mne)\b", "Mme", r[4])] for r in rows if re.search(r"[^\W\d_]{2}", r[4]) and not PRESS.match(r[4])]
    got = people.understand(rows)
    if len([r for r in got["rows"] if r["role"] != "author"]) < 2 or not any(people.JURY.search(_flat(r[4])) or people.role(r[4]) for r in rows):
        return None
    for r in got["rows"]:
        r["as"] = re.sub(r"\bMa[lí1]tre\b", "Maître", r["as"]).replace("Maitre", "Maître")
    if re.match(r"\W*ann[ée]e", got["place"], re.I):
        got["place"] = next((r[4] for r in rows if re.search(r"\b(?:institut|facult|ecole)\w*", _flat(r[4]))), "")
    rows = sorted(rows, key=lambda r: r[1])
    if n := next((k for k, r in enumerate(rows[:-1]) if r[4] == got["title"]), None):      # a title in two lines, both in the middle
        a, b = rows[n], rows[n + 1]
        if b[1] - a[3] < .9 * (a[3] - a[1]) and abs((a[0] + a[2]) - (b[0] + b[2])) < .2 * (a[2] - a[0]) and not people.role(b[4]) and not people.JURY.search(_flat(b[4])):
            got["title"] += " " + b[4]
    if not got["work"]:
        f = _flat(" ".join(r[4] for r in rows))
        got["work"] = "phd" if re.search(r"\bdoctorat|these\b", f) else "master" if re.search(r"\bmaste|memoire\b", f) else ""
    return got


def read(out, m: dict) -> dict:
    """{post, cover} of one picture. Reading takes seconds, so it is done once."""
    from . import eyes, people, seen, studio
    from .library import read_json, write_json
    if "picture" not in (m.get("what") or "").lower() or m.get("private"):
        return {}
    kept = Path(out) / "papers" / m["id"] / "posted.json"
    if (old := read_json(kept, None)) and old.get("v") == READ:
        return old
    from . import gist
    had = gist.of(out, m["id"])                 # the eyes were here before
    got = had["rows"] if had else (seen.of(out, m["id"]) or [None])[0]
    if got is None and (not eyes.ready() or not _worth(out, m)):
        return {}
    rows = got if got is not None else people._seen(studio.picture(out, m["id"], 1).convert("RGB"))
    got = {"v": READ, "post": post(rows, m.get("changed") or dt.datetime.now().timestamp()), "cover": cover(rows)}
    if kept.parent.is_dir():
        write_json(kept, got)
    return got


def whole(d: dict, row: dict) -> dict | None:
    """A name that the phone cut off (“Selma Fer…”) is the one person of the book whose name begins like this."""
    if not row.get("cut"):
        return row
    bare = lambda t: re.sub(r"[^\w]+", " ", _flat(t)).strip()
    want = bare(row["name"])
    l = {p["id"]: n for p in d["who"] if not p.get("gone") for n in [p["name"], *p.get("also", [])] if bare(n).startswith(want) and len(want) > 6}
    if len(l) != 1:
        return None
    return {**row, "name": next(iter(l.values()))}


def rows(out, m: dict) -> list[dict]:
    """What the book of people learns from the picture."""
    from . import folk
    p = read(out, m).get("post")
    if not p or not (p := whole(folk.load(out), p)) or not C.named(p["name"]):
        return []
    return [{"name": p["name"], "post": p["post"], **({"org": p["org"]} if p.get("org") else {}), "p": 1, "named": 1, "on": p["on"], "said": 1}]


def settle(out, papers: list) -> None:
    """A photo of a cover is called like the thesis, and a post like the one who wrote it, instead of the letters a scan guessed."""
    from . import folk
    from .library import read_json
    book = None
    for m in papers:
        if "picture" not in (m.get("what") or "").lower() or m.get("title_source") not in ("document", "file name"):
            continue
        got = read_json(Path(out) / "papers" / m["id"] / "posted.json", None) or {}
        from .gist import OFFICIAL
        if m.get("is") in OFFICIAL:             # a diploma names a thesis too, and is none
            continue
        if c := got.get("cover"):
            if len(c["title"].split()) > 2:
                m["title"] = c["title"]
            m["authors"] = [r["name"] for r in c["rows"] if r["role"] == "author"][:3] or m.get("authors", [])
            m["year"] = int(c["when"][:4]) if re.match(r"20\d\d", c.get("when") or "") else m.get("year")
        elif p := got.get("post"):
            book = book or folk.load(out)
            m["title"] = f"{(whole(book, p) or p)['name']}: {p['post']}"
