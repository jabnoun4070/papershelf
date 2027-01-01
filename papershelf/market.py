"""What the orders of a shop say when they are looked at together: where they go, who comes back, what is sent back, and what is worth a decision.

Nothing here asks a mind. Every sentence is counted from the orders, and it is only said when there are enough of them to mean something.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from datetime import date, timedelta

from . import towns
from .contacts import _flat

# ---------- what was ordered, in one spelling ----------
# Words of the seller to the courier that slipped into the name of the product.
SAID = re.compile(r"\b(?:livraison|livarsion|livrai?son|liv|urgents?|demain|aujourd'?hui|[lr]odwa|4odwa|ghodwa|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|to5rj|tokhrej|matin|soir|apres midi|svp|cadeau|gratuit|avant|asap|غدوة|عاجل)\b", re.I)
SWAP = re.compile(r"\b[eé]ch(?:anges?)?\b[\s:-]*", re.I)
COLOURS = {_flat(w) for w in "blanc blanche blac balnc blenc noir noire gris grise greige beige bige bege bleu bleue blue ciel marine roi vert verte eau vertdeau rouge rose rosef rozef roze gold dore doré dorée dorre argent argente argenté silver bronze bronz branze jaune moutarde motarde orange marron maron maroun marroun mauve mouve violet turquoise trikwaz bordeau bordeaux nude naturel nature "
           "bois charbon claire clair fonce foncé cassé casse vif creme crème ivoire taupe saumon corail kaki petrole canard menthe lilas rg bl bd jm jmt mbr nr bk wh mix bf jaun deau d'eau motard vif 8ama9 gham9 fete7 feta7 meme".split()}
BITS = re.compile(r"[^\W\d_]+'?[^\W\d_]*|\d+(?:[.,]\d+)?")


def plain(code: str) -> tuple[str, bool]:
    """The code without what was said to the courier, and whether it is an exchange."""
    t = re.sub(r"\b\d{2,3}\s*(?:dt|tnd|dinars?)\b", " ", code)
    swap = bool(SWAP.search(t))
    t = " ".join(SAID.sub(" ", SWAP.sub(" ", t)).split()).strip(" .-_:,*")
    return t or code, swap


def bits(code: str) -> tuple:
    out = []
    for w in BITS.findall(code.lower()):
        f = _flat(w)
        out.append(str(int(f)) if f.isdigit() else {"tabl": "tab", "tableau": "tab", "tableaux": "tab", "tables": "table", "pieces": "ps", "piece": "ps", "pcs": "ps", "pc": "ps", "p": "ps"}.get(f, f) if len(BITS.findall(code)) > 1 else f)
    return (*sorted(x for x in out if not x.isdigit()), *(x for x in out if x.isdigit()))      # “table 3ps” and “3ps table” are one


class Shelf:
    """One name for the many spellings of a product, and the family it belongs to: “tab 5 _ 86” is “tab-5-86”, of the family “tab-5”."""

    def __init__(self, codes: Counter):
        like: dict = defaultdict(Counter)
        for c, n in codes.items():
            like[bits(plain(c)[0])][plain(c)[0]] += n
        big = sorted(((sum(v.values()), k) for k, v in like.items() if k), reverse=True)
        # a rare spelling beside a common one that differs in one letter is a slip; its figures must be the same
        by: dict = defaultdict(list)
        for n, k in big:
            by[len(k), tuple(x for x in k if x.isdigit())].append((n, k))
        to = {}
        for l in by.values():
            strong = [(n, k) for n, k in l if n > 7]
            for n, k in l:
                if n < 4 and any(len(x) > 2 for x in k):
                    top = next((q for m, q in strong if m > 6 * n and q != k and _one_off(k, q)), None)
                    if top:
                        to[k] = top
        self.name = {}
        for k, v in like.items():
            self.name[k] = like[to.get(k, k)].most_common(1)[0][0]
        self.colour = COLOURS
        fam: dict = defaultdict(lambda: [0, Counter()])
        for n, k in big:
            f = self._stem(self.name[k])
            fam[f][0] += n
            fam[f][1][self._label(self.name[k], f)] += n
        self.fam = {f: v[1].most_common(1)[0][0] for f, v in fam.items() if v[0] > 11 and f}

    def _stem(self, name: str) -> tuple:
        k = [x for x in bits(name) if x not in self.colour]
        w = [x for m in BITS.findall(name.lower()) if (x := next(iter(y for y in bits("x " + m) if y != "x"), "")) and x not in self.colour]
        if len(k) > 1 and w and w[-1].isdigit() and not (len(k) == 2 and w[0].isdigit()):      # the number at the end is the one of the model
            del k[len(k) - 1 - k[::-1].index(w[-1])]
        return tuple(k)

    def _label(self, name: str, stem: tuple) -> str:
        """The written name without what makes one piece different from the others."""
        need, t, last = list(stem), "", 0
        for m in BITS.finditer(name.lower()):
            b = next(iter(x for x in bits("x " + m[0]) if x != "x"), "x")
            if b in need:
                need.remove(b)
                gap = name[last:m.start()] if last else ""
                t += (re.sub(r"[^\s_-]", "", gap)[:1] or (" " if gap.strip() else "")) * bool(t) + m[0]
                last = m.end()
        return t or "-".join(stem)

    def of(self, code: str) -> tuple[str, str]:
        k = bits(plain(code)[0])
        name = self.name.get(k) or plain(code)[0]
        return name, self.fam.get(self._stem(name), "")


def _one_off(a: tuple, b: tuple) -> bool:
    odd = [(x, y) for x, y in zip(a, b) if x != y]
    if len(odd) != 1 or len(odd[0][0]) < 4:
        return False
    x, y = odd[0]
    if x in COLOURS and y in COLOURS:
        return False
    if len(x) > len(y):
        x, y = y, x
    if len(x) == len(y):
        d = [i for i in range(len(x)) if x[i] != y[i]]
        return len(d) == 1 or len(d) == 2 and d[1] == d[0] + 1 and x[d[0]] == y[d[1]] and x[d[1]] == y[d[0]]
    return len(y) - len(x) == 1 and any(y[:i] + y[i + 1:] == x for i in range(len(y)))


# ---------- who ordered ----------
VIA = [("phone", "By phone", r"(?:par |b |bel )?t[ei]l(?:ephone)?|(?:par )?telephone|appel|هاتف|بالهاتف"), ("whatsapp", "WhatsApp", r"w[ha]*t+s+[ae]*[ao]*p+|whats?app?|wats?|wattsap|watssaop?|واتساب?"), ("comment", "Comment", r"com+|com+n?t+r?e?|comnt\w*|cmn?t\w*|com+entaires?|تعليق"), ("instagram", "Instagram", r"insta(?:gram)?|ig"),
       ("tiktok", "TikTok", r"tik ?tok"), ("shop", "In the shop", r"hanout|7anout|boutique|magasin|محل|حانوت"), ("facebook", "Facebook", r"fb|face(?:book)?|messenger|page|msg")]
_VIA = [(k, re.compile(rf"(?:{r})")) for k, _, r in VIA]


def via(alias: str) -> tuple[str, str]:
    """By which way an order came, and the name of the profile when one is written. A name in that column is the one of a profile."""
    f = " ".join(re.findall(r"[^\W_]+", _flat(alias)))
    if re.search(r"\bechanges?\b", f):
        f, alias = " ".join(re.sub(r"\bechanges?\b", " ", f).split()), " ".join(SWAP.sub(" ", alias).split())
    if not f:
        return "", ""
    for k, r in _VIA:
        if r.fullmatch(f):
            return k, ""
    rest = " ".join(w for w in f.split() if not any(r.fullmatch(w) for _, r in _VIA))
    if rest != f:
        return next(k for k, r in _VIA if any(r.fullmatch(w) for w in f.split())), rest if len(rest) > 2 else ""
    return "facebook", alias


NOISE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u200b-\u200f\u202a-\u202e\ufe0f*_~|♡♥•°=+#]+")


def tidy(name: str) -> str:
    """A name as one writes it on a card: no decoration, no numbers, no “watssap”, every word with its capital."""
    import unicodedata
    t = NOISE.sub(" ", unicodedata.normalize("NFKC", str(name or "")))
    w = [x for x in re.split(r"[\s/,;:()]+", t) if x and not re.fullmatch(r"[\d.+-]{4,}", x) and re.search(r"[^\W\d_]", x)]
    if len(w) > 1:
        w = [x for x in w if not any(r.fullmatch(_flat(x)) for _, r in _VIA)] or w
    if len(re.findall("[À-ʯ]", t)) > 3 or re.search("[^\\W\\dA-Za-zÀÂÇÉÈÊËÎÏÔÙÛÜàâçéèêëîïôùûü\u0600-\u06ff]", t):      # letters dressed up with marks: “Hànëñ”
        w = ["".join(c for c in unicodedata.normalize("NFKD", x) if not unicodedata.combining(c)) if not re.search("[\u0600-\u06ff]", x) else x for x in w]
    return " ".join(x if re.search("[\u0600-\u06ff]", x) else x[:1].upper() + (x[1:].lower() if x.isupper() or x.islower() else x[1:]) for x in w)[:80].strip(" .-")


TITLES = {"ep", "epouse", "mme", "mr", "mlle", "madame", "monsieur", "haj", "hajja", "الحاج", "السيد", "السيدة", "حرم"}


def heard(name: str) -> tuple:
    """How a name sounds, in Latin or Arabic letters and in any order."""
    return tuple(sorted({k for w in towns.words(name) if w not in TITLES and not w.isdigit() and (k := towns.key(w)) and len(k) > 1}))


def same_name(a: str, b: str) -> bool:
    """Whether two spellings are one name: each word of the shorter one has its like in the other."""
    x, y = ([w for w in towns.words(n) if w not in TITLES and len(w) > 1] for n in (a, b))
    if len(x) > len(y):
        x, y = y, x
    return bool(x) and all(any(towns.key(v) == towns.key(w) and towns.alike(v, w) > .7 or towns.alike(v, w) > .88 for w in y) for v in x)


def best_name(names: Counter, profiles: Counter) -> str:
    """The spelling for the card: the one written most, whole rather than half; a half name is completed by the profile."""
    def worth(x):
        t, n = x
        w = [q for q in towns.words(t) if q not in TITLES and len(q) > 1]
        return min(len(w), 2) * 3 + min(n, 5) + (len(w) < 5) + (.5 if not re.search("[\u0600-\u06ff]", t) else 0)
    clean: Counter = Counter()
    for t, n in names.items():
        if c := tidy(t):
            clean[c] += n
    if not clean:
        return tidy(max(profiles, key=profiles.get)) if profiles else ""
    top = max(clean.items(), key=worth)[0]
    if len(towns.words(top)) < 2:
        whole = [p for p in map(tidy, profiles) if 1 < len(towns.words(p)) < 5 and same_name(top, p)]
        if whole:
            return max(whole, key=len)
    return top


# ---------- where to ----------
def where(street: str, column: str, gov_of) -> dict:
    """The place of one order. The words of the address come first, because the column of the governorate is often left on the first of its list."""
    f, said = towns.find(street or ""), gov_of(column or "")
    if f["gov"] and f["sure"] >= .6 and (not said or said == f["gov"] or f["town"] or f["sure"] >= .85):
        return f
    if said == "Tunis" and f["sure"] >= .5 and f["gov"] in ("Ariana", "Ben Arous", "Manouba"):
        return f                                  # “Tunis” is said for the whole of the capital
    if said:
        g = towns.find(street or "", said)
        return {**g, "sure": .8} if g["gov"] == said else {"gov": said, "town": "", "place": "", "sure": .7}
    return f


# ---------- everything together ----------
def _rows(db, year="") -> list[dict]:
    w, a = ("WHERE day LIKE ?", (f"{year}%",)) if re.fullmatch(r"\d{4}", str(year)) else ("", ())
    return [dict(r) for r in db.execute(f"SELECT id, client, day, gov, town, via, price, cod, state FROM orders {w}", a)]


def _odd(back: int, n: int, all_: float) -> bool:
    """Whether a share is far from the usual one, and not by chance."""
    return n > 24 and abs(back / n - all_) > 2.4 * math.sqrt(max(all_ * (1 - all_), .01) / n) and abs(back / n - all_) > .03


def _share(l: dict, all_: float) -> list[dict]:
    out = []
    for k, v in l.items():
        n = v["sold"] + v["back"]
        out.append({"k": k, **v, "sum": round(v["sum"]), "rate": round(100 * v["back"] / n, 1) if n else None, "odd": (1 if v["back"] / n > all_ else -1) if n and _odd(v["back"], n, all_) else 0})
    return sorted(out, key=lambda x: -x["n"])


def _count(rows: list, by) -> dict:
    d: dict = defaultdict(lambda: {"n": 0, "sold": 0, "back": 0, "sum": 0.0})
    for r in rows:
        k = by(r)
        if k in ("", None):
            continue
        x = d[k]
        x["n"] += 1
        if r["state"] in ("done", "swap"):
            x["sold"] += 1
            x["sum"] += r["cod"] or r["price"] or 0
        elif r["state"] == "back":
            x["back"] += 1
    return dict(d)


def rate_(rows: list) -> float:
    c = Counter(r["state"] for r in rows)
    n = c["done"] + c["swap"] + c["back"]
    return c["back"] / n if n else 0


def places(db, year="") -> dict:
    """Every governorate with its towns, by the number of orders, and how many of its people have ordered."""
    rows, B = _rows(db, year), towns.book()
    usual = rate_(rows)
    gov = _share(_count(rows, lambda r: r["gov"]), usual)
    people = {g[0]: g[2] for g in B["gov"]}
    buyers = defaultdict(set)
    for r in rows:
        buyers[r["gov"]].add(r["client"])
    town = defaultdict(list)
    for x in _share(_count(rows, lambda r: (r["gov"], r["town"]) if r["gov"] else None), usual):
        g, t = x.pop("k")
        town[g].append({"k": t, **x})
    folk = {(B["gov"][x[2]][0], x[0]): x[3] for x in B["del"]}
    for g in gov:
        g["clients"], g["people"] = len(buyers[g["k"]]), people.get(g["k"], 0)
        g["per"] = round(1000 * g["clients"] / g["people"], 1) if g["people"] else 0
        g["towns"] = [{**t, "people": folk.get((g["k"], t["k"]), 0)} for t in town[g["k"]]]
    none = sum(not r["gov"] for r in rows)
    box, shape = B["box"], B["shape"]
    return {"gov": gov, "none": none, "n": len(rows), "usual": round(100 * usual, 1), "map": {"box": box, "of": {g[0]: s for g, s in zip(B["gov"], shape)}, "at": {g[0]: g[3:5] for g in B["gov"]}}}


def overview(db, year="") -> dict:
    """What stands out. Each finding is {k, …numbers}; the page says it in the language of the reader."""
    rows = _rows(db, year)
    if not rows:
        return {"found": [], "via": [], "bands": [], "week": [], "families": [], "pairs": [], "years": []}
    usual, found = rate_(rows), []
    done = [r for r in rows if r["state"] in ("done", "swap")]
    sum_ = lambda l: sum(r["cod"] or r["price"] or 0 for r in l)
    last = max((r["day"] for r in rows if r["day"]), default="")
    gov, town = _share(_count(rows, lambda r: r["gov"]), usual), _share(_count(rows, lambda r: (r["gov"], r["town"]) if r["town"] else None), usual)
    if len(gov) > 3:
        n = sum(g["n"] for g in gov)
        found.append({"k": "top", "a": [g["k"] for g in gov[:3]], "p": round(100 * sum(g["n"] for g in gov[:3]) / n)})
    pl = places(db, year)["gov"]
    pl = [g for g in pl if g["n"] > 30 and g["per"]]
    if len(pl) > 5:
        hi, lo = max(pl, key=lambda g: g["per"]), min(pl, key=lambda g: g["per"])
        if hi["per"] > 1.8 * lo["per"]:
            found.append({"k": "reach", "a": hi["k"], "x": hi["per"], "b": lo["k"], "y": lo["per"]})
    bad = [g for g in gov if g["odd"] > 0][:4]
    if bad:
        found.append({"k": "backgov", "l": [[g["k"], g["rate"]] for g in sorted(bad, key=lambda g: -g["rate"])], "usual": round(100 * usual, 1)})
    btown = sorted((t for t in town if t["odd"] > 0), key=lambda t: -t["rate"])[:4]
    if btown:
        found.append({"k": "backtown", "l": [[t["k"][1], t["rate"]] for t in btown], "usual": round(100 * usual, 1)})
    # who comes back
    per = Counter(r["client"] for r in done)
    more = {c for c, n in per.items() if n > 1}
    if per:
        money = sum_(done) or 1
        found.append({"k": "loyal", "n": len(more), "p": round(100 * len(more) / len(per)), "m": round(100 * sum_([r for r in done if r["client"] in more]) / money)})
    days = defaultdict(list)
    for r in done:
        if r["day"]:
            days[r["client"]].append(r["day"])
    gaps = sorted((date.fromisoformat(l[1]) - date.fromisoformat(l[0])).days for l in map(sorted, days.values()) if len(set(l)) > 1 and l[1] != l[0])
    if len(gaps) > 30:
        found.append({"k": "gap", "d": gaps[len(gaps) // 2]})
    # who has a good past, and who has none
    seen, first, known = Counter(), [0, 0], [0, 0]
    for r in sorted((r for r in rows if r["day"] and r["state"] in ("done", "swap", "back")), key=lambda r: (r["day"], r["id"])):
        l = known if seen[r["client"]] else first
        l[0] += r["state"] == "back"
        l[1] += 1
        seen[r["client"]] += r["state"] != "back"
    if min(first[1], known[1]) > 100 and first[0] / first[1] > 1.25 * known[0] / known[1]:
        found.append({"k": "first", "a": round(100 * first[0] / first[1], 1), "b": round(100 * known[0] / known[1], 1)})
    old = [r for r in rows if r["state"] == "sent" and (not r["day"] or r["day"] < (date.today() - timedelta(45)).isoformat())]
    if len(old) > 9:
        found.append({"k": "noresult", "n": len(old), "m": round(sum_(old)), "until": max((r["day"] for r in old if r["day"]), default="")})
    fees = Counter(round((r["cod"] or 0) - (r["price"] or 0), 1) for r in rows if r["cod"] and r["price"] and r["cod"] > r["price"])
    back = [r for r in rows if r["state"] == "back"]
    if fees and len(back) > 20:
        fee = fees.most_common(1)[0][0]
        found.append({"k": "cost", "n": len(back), "fee": fee, "m": round(sum((r["cod"] - r["price"]) if r["cod"] and r["price"] and r["cod"] > r["price"] else fee for r in back)), "worth": round(sum_(back))})
    if last:
        edge = (date.fromisoformat(last) - timedelta(365)).isoformat()
        end = {}
        for r in done:
            end[r["client"]] = max(end.get(r["client"], ""), r["day"])
        asleep = [c for c, n in per.items() if n > 1 and end[c] and end[c] < edge]
        if len(asleep) > 9 and not year:
            found.append({"k": "asleep", "n": len(asleep)})
    faces: dict = defaultdict(lambda: [Counter(), set()])
    for c, alias in db.execute("SELECT client, alias FROM orders WHERE via='facebook' AND alias<>''" + (" AND day LIKE ?" if re.fullmatch(r"\d{4}", str(year)) else ""), (f"{year}%",) if re.fullmatch(r"\d{4}", str(year)) else ()):
        k = heard(alias)
        if len(k) > 1:
            faces[" ".join(sorted(_flat(alias).split()))][0][alias] += 1
            faces[" ".join(sorted(_flat(alias).split()))][1].add(c)
    agents = sorted(((len(v[1]), v[0].most_common(1)[0][0]) for v in faces.values() if len(v[1]) > 14), reverse=True)[:3]
    if agents:
        found.append({"k": "agent", "l": [[t, n] for n, t in agents]})
    way = _share(_count(rows, lambda r: r["via"]), usual)
    edges = [0, 50, 75, 100, 150, 200, 300, 10 ** 9]
    band = lambda r: next(((a, b) for a, b in zip(edges, edges[1:]) if a <= (r["cod"] or r["price"] or -1) < b), None)
    bands = sorted(_share(_count(rows, band), usual), key=lambda x: x["k"][0])
    week = _count(rows, lambda r: date.fromisoformat(r["day"]).weekday() if r["day"] else None)
    years = _count([r for r in _rows(db) if r["day"]], lambda r: r["day"][:4])
    # the goods
    ids = {r["id"]: r for r in rows}
    fam: dict = defaultdict(lambda: {"n": 0, "sold": 0, "back": 0, "sum": 0.0, "kinds": Counter()})
    basket, one = Counter(), Counter()
    hold: dict = defaultdict(set)
    for o, code, n, f in db.execute("SELECT ord, code, n, fam FROM item"):
        r = ids.get(o)
        if not r:
            continue
        hold[o].add(f or code)
        if f:
            x = fam[f]
            x["n"] += n
            x["sold"] += n if r["state"] in ("done", "swap") else 0
            x["back"] += n if r["state"] == "back" else 0
            x["kinds"][code] += n
    for s in hold.values():
        s = sorted(s)
        one.update(s)
        basket.update((a, b) for i, a in enumerate(s) for b in s[i + 1:])
    families = []
    for f, x in sorted(fam.items(), key=lambda i: -i[1]["n"])[:60]:
        m = x["sold"] + x["back"]
        families.append({"k": f, "n": x["n"], "sold": x["sold"], "back": x["back"], "kinds": len(x["kinds"]), "best": [c for c, _ in x["kinds"].most_common(3)], "rate": round(100 * x["back"] / m, 1) if m else None, "odd": (1 if x["back"] / m > usual else -1) if m and _odd(x["back"], m, usual) else 0})
    worst = [f for f in families if f["odd"] > 0][:4]
    if worst:
        found.append({"k": "backfam", "l": [[f["k"], f["rate"]] for f in sorted(worst, key=lambda f: -f["rate"])], "usual": round(100 * usual, 1)})
    N = len(hold) or 1
    pairs = sorted(({"a": a, "b": b, "n": n, "lift": round(n * N / (one[a] * one[b]), 1)} for (a, b), n in basket.items() if n > 14 and n * N > 1.5 * one[a] * one[b]), key=lambda p: -p["n"])[:10]
    return {"found": found, "via": way, "bands": bands, "week": [{"k": d, **week.get(d, {"n": 0, "sold": 0, "back": 0, "sum": 0})} for d in range(7)], "families": families, "pairs": pairs, "years": sorted(_share(years, usual), key=lambda y: y["k"]), "usual": round(100 * usual, 1), "last": last}


# ---------- who belongs together ----------
def links(rows: list, of: list) -> list[tuple]:
    """Clients that have something in common: one profile that ordered for several numbers, or one door. [(a, b, why, what)]"""
    by, gov = defaultdict(lambda: defaultdict(set)), defaultdict(set)
    for r, c in zip(rows, of):
        gov[c] |= {r["at"]["gov"]} - {""}
        _, p = via(r.get("alias", ""))
        k = heard(p) if p else ()
        if len(k) > 1 and sum(map(len, k)) > 5:
            by["profile"][" ".join(sorted(_flat(p).split()))].add((c, p, same_name(p, r.get("name", ""))))
        door = [w for w in towns.words(r.get("street", "")) if w not in towns.EMPTY]
        if len(door) > 3 and (any(w.isdigit() for w in door) or len(door) > 5):
            by["door"][" ".join(sorted({towns.key(w) for w in door} - {""}))].add((c, r.get("street", ""), False))
    out = {}
    for why, l in by.items():
        for k, s in l.items():
            cs = sorted({c for c, _, _ in s})
            if len(cs) < 2 or len(cs) > 12:
                continue
            if why == "profile" and all(own for _, _, own in s):      # two people called alike, each with a profile in their own name
                continue
            if why == "door" and not towns.exact(next(iter(s))[1]):
                continue
            if cs:
                for i, a in enumerate(cs):
                    for b in cs[i + 1:]:
                        if why == "profile" and not (gov[a] & gov[b] and len(cs) < 5):      # “Nour El Houda” is the profile of many
                            continue
                        out.setdefault((a, b), (a, b, why, next(iter(s))[1]))
    return list(out.values())


def doubts(db, page=0, most=20) -> dict:
    """What only the reader can decide: the same name with another number, numbers that cannot be right, addresses that say nothing."""
    apart = {tuple(sorted(x)) for x in db.execute("SELECT a, b FROM same")}
    by: dict = defaultdict(list)
    cs = {r["id"]: dict(r) for r in db.execute("SELECT id, name, tel, street, gov, town, n, sold, back, last FROM client")}
    for c in cs.values():
        k = heard(c["name"])
        if len(k) > 1 and sum(map(len, k)) > 5:
            by[k].append(c)
    twins = []
    for l in by.values():
        if len(l) > 8:                            # a name that many people have proves nothing
            continue
        for i, a in enumerate(l):
            for b in l[i + 1:]:
                if tuple(sorted((a["id"], b["id"]))) in apart or not same_name(a["name"], b["name"]):
                    continue
                near = 3 if a["town"] and a["town"] == b["town"] else 2 if a["gov"] and a["gov"] == b["gov"] and not (a["town"] and b["town"]) else 0
                if near:
                    twins.append((near, a["n"] + b["n"], a, b))
    twins.sort(key=lambda t: (-t[0], -t[1]))
    show = lambda c: {**{k: c[k] for k in ("id", "name", "street", "gov", "town", "n", "sold", "back", "last")}, "tel": json.loads(c["tel"])}
    odd = [show(c) for c in cs.values() if any(not good_number(t) for t in json.loads(c["tel"]))]
    lost = db.execute("SELECT COUNT(*) FROM orders WHERE gov=''").fetchone()[0]
    streets = [dict(r) for r in db.execute("SELECT street, COUNT(*) AS n FROM orders WHERE gov='' AND street<>'' GROUP BY street ORDER BY n DESC, street LIMIT 30")]
    none = db.execute("SELECT COUNT(*) FROM orders WHERE street=''").fetchone()[0]
    return {"twins": {"n": len(twins), "rows": [{"near": n, "a": show(a), "b": show(b)} for n, _, a, b in twins[page * most:(page + 1) * most]]}, "odd": {"n": len(odd), "rows": odd[:30]}, "lost": {"n": lost, "none": none, "rows": streets}}


def good_number(t: str) -> bool:
    """A number of this country has eight figures and begins with 2, 3, 4, 5, 7 or 9; one from abroad has more."""
    return bool(re.fullmatch(r"[234579]\d{7}|\d{10,13}", t)) and not re.search(r"(\d)\1{6}", t)
