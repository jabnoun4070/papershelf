"""What the words of a rebuilt page mean: letters that are mathematics, a figure that the text describes, and which view suits the page."""
from __future__ import annotations

import math
import re

from . import geometry

ITEM = re.compile(r"^\s*(?:\(?\d{1,2}|\(?[a-hA-H]|[ivxIVX]{1,4})\s*[.)°/-]")
HEAD = re.compile(r"^\s*(exercice|exercise|probl[eè]me|problem|partie|activity|question|devoir|تمرين)", re.I)


def _lines(items):
    for i in items:
        if i["type"] == "text" and i.get("layer") != "notes":
            for ln in i["lines"]:
                yield i, ln


def _said(ln) -> str:
    return "".join(r["t"] if "t" in r else f"${r['f']}$" for r in ln["runs"]).strip()


def look(model) -> None:
    """`sheet`: a page of questions, formulas or tables, set again as a document. `page`: a worksheet whose arrangement is what matters."""
    items = model["items"]
    rows = [_said(ln) for i, ln in _lines(items) if i.get("kind") != "figure_letter"]
    whole = max(1.0, model["w"] * model["h"])
    pics = [i for i in items if i["type"] == "image"]
    frames = [i for i in items if i["type"] == "rect" and i["w"] * i["h"] < .4 * whole]
    signs = sum(bool(ITEM.match(t)) for t in rows) + 2 * sum(bool(HEAD.match(t)) for t in rows) + sum("$" in t for t in rows)
    prose = sum(len(t) for t in rows if len(t) > 45)
    if signs > 2 or any(i["type"] == "table" for i in items):
        model["sheet"] = 1
    share = sum(i["w"] * i["h"] for i in pics) / whole
    if sum(bool(ITEM.match(t)) for t in rows) < 16 and (len(pics) + len(frames) > 5 and prose < 60 * (len(pics) + len(frames)) or share > .08 and prose < 500):
        model["page"] = 1


# ---------- single letters ----------
WORDS = ("la", "sur", "est", "par", "puis", "admet", "une", "un", "et", "de")
CAPS = re.compile(r"(?<![\w$\\'’-])([A-Z])(?![\w'’.-])")


def letters(items) -> None:
    """In a text with formulas, "f", "[AB]" and "ABCD" are set as mathematics too. The words themselves are not changed."""
    _dots(items)
    _frame(items)
    _join(items)
    formulas = " ".join(r["f"] for _, ln in _lines(items) for r in ln["runs"] if "f" in r)
    if formulas.count("{") + formulas.count("=") < 3:
        return
    bare = re.sub(r"\\[A-Za-z]+", " ", formulas)
    prose = " ".join(r["t"] for _, ln in _lines(items) for r in ln["runs"] if "t" in r)
    names = set(re.findall(r"[a-z]", bare)) - set("aeyo" if not re.search(r"\bthe\b", prose) else "aeo")
    points = set(re.findall(r"[A-Z]", " ".join(re.findall(r"(?:overrightarrow|widehat|overline)\{([A-Z]+)\}", formulas)))) | set("".join(re.findall(r"\b([A-Z]{2})=", formulas)))
    letter = re.compile(rf"^([{''.join(sorted(names)) or '#'}])([.,;:?]?)$")
    group = re.compile(rf"^([(\[]?)([{''.join(sorted(points)) or '#'}]{{1,5}})([)\]]?)([.,;:?]?)$")
    for _, ln in _lines(items):
        if "at" not in ln:
            continue
        toks, n = [], 0
        for r in ln["runs"]:
            for t in ([None] if "f" in r else r["t"].split()):
                toks.append([t, r, ln["at"][n] if n < len(ln["at"]) else None])
                n += 1
        if n != len(ln["at"]):
            continue
        out, changed = [], False
        for k, (t, r, at) in enumerate(toks):
            nxt = toks[k + 1][0] if k + 1 < len(toks) else ""
            if t in ("N", "Z", "R", "Q") and k and toks[k - 1][0] in ("sur", "dans", "on", "in", "over") and re.search(r"(?:_\{?n|suite|sequence|fonction|function|d[eé]fini|solution|ensemble|entier|integer|r[eé]el|real)", formulas + _said(ln)):
                out.append(["f", f"\\mathbb{{{t}}}", r, at])
                changed = True
                continue
            if t in ("IR", "IN", "IR.", "IN.") and k and toks[k - 1][0] and re.search(r"[a-zàéè]$", toks[k - 1][0]) and re.search(r"[a-zéè]{3}", _said(ln)):
                out.append(["f", f"\\mathbb{{{t[1]}}}", r, at])
                if t[2:]:
                    out.append(["t", ".", r, [at[2] if len(at) > 2 else at[0], 0, at[2] if len(at) > 2 else at[0]]])
                changed = True
                continue
            if t in ("Cf", "Cg") and re.search(r"courbe|curve|graph", _said(ln)):
                out.append(["f", f"\\mathcal{{C}}_{{{t[1]}}}", r, at])
                changed = True
                continue
            m = t and letter.match(t)
            g = t and points and group.match(t)
            pair = t in ("a", "x") and nxt in ("et", "and") and k + 2 < len(toks) and (toks[k + 2][0] or "") in ("b", "y") or t in ("b", "y") and k > 1 and toks[k - 1][0] in ("et", "and") and (toks[k - 2][0] or "") in ("a", "x", "")
            stuck = t and re.match(rf"^([{''.join(sorted(names)) or '#'}])({'|'.join(WORDS)})$", t) if t and len(t) > 2 and t not in ("une", "sur", "par", "est") else None
            if stuck and stuck[1] == "f":
                w = (at[2] - at[0]) / len(t) if len(at) > 2 else 5
                out += [["f", stuck[1], r, [at[0], 0, round(at[0] + w, 2)]], ["t", stuck[2], r, [round(at[0] + 1.5 * w, 2), 0, at[2] if len(at) > 2 else at[0] + w * len(t)]]]
                changed = True
            elif m or pair:
                sign, stop = (m[1], m[2]) if m else (t, "")
                out.append(["f", sign, r, at])
                if stop:
                    out.append(["t", stop, r, [at[2] if len(at) > 2 else at[0], 0, at[2] if len(at) > 2 else at[0]]])
                changed = True
            elif g and not (len(g[2]) == 1 and not g[1] and k == 0) and not re.fullmatch(r"[IVX]+", g[2]):
                out.append(["f", f"{g[1]}{g[2]}{g[3]}", r, at])
                if g[4]:
                    out.append(["t", g[4], r, [at[2] if len(at) > 2 else at[0], 0, at[2] if len(at) > 2 else at[0]]])
                changed = True
            else:
                out.append(["r" if t is None else "t", t, r, at])
        if not changed:
            continue
        _put(ln, out)


def _frame(items) -> None:
    """The third name of a frame (O, I, J) is a J: on poor paper it is read as D, 3 or ]."""
    for _, ln in _lines(items):
        if not re.search(r"rep[eè]re|frame", _said(ln)):
            continue
        for k, r in enumerate(ln["runs"]):
            if "t" in r:
                r["t"] = re.sub(r"(\([oO], ?I, ?)[D3\]](?=\))", r"\1J", r["t"])
            elif k and re.search(r"\([oO], ?I, ?$", ln["runs"][k - 1].get("t") or ""):
                r["f"] = re.sub(r"^[D3\]](?=\)?$)", "J", r["f"])


def _dots(items) -> None:
    """A dot over one letter is a speck, or the foot of the line above; where a page derives by time there are many."""
    F = [r for _, ln in _lines(items) for r in ln["runs"] if "f" in r]
    dot = re.compile(r"\\(?:dot|overset\{(?:\\cdot|\\circ|\.)\}|stackrel\{(?:\\cdot|\\circ|\.)\})\s*(?:\{([^{}]*)\}|([a-zA-Z|,;]))")
    for r in F:                                 # an ordinary word that was taken for a formula
        m = re.fullmatch(r"\s*\\(?:operatorname|mathrm|text|mathsf|mathbf)\*?\{\s*([^{}\\$]*[A-Za-zÀ-ÿ]{4,}[^{}\\$]*)\}\s*", r["f"])
        if m and len(m[1].split()) == 1 and not re.fullmatch(r"arc\w+|s?inh|cosh|tanh|card|grad|sign|spec|trace", m[1].strip()):
            for z in ("f", "w", "h", "s", "d"):
                r.pop(z, None)
            r["t"] = m[1].strip() + " "
    F = [r for r in F if "f" in r]
    if any("\\ddot" in r["f"] for r in F) or re.search(r"vitesse|velocity|speed|acc[eé]l|mouvement|motion|d[eé]riv|differential|diff[eé]rentiel", " ".join(_said(ln) for _, ln in _lines(items)), re.I):
        return
    for r in F:
        r["f"] = re.sub(r"(?:\\mathrm\{ *\}\s*){2,}", r"\\quad ", dot.sub(lambda m: " " + (m[1] or m[2] or ""), r["f"]))


SIGN = re.compile(r"^(?:[=<>≤≥≠≈∈∉×÷±·∪∩⊂⟂∥+*]|[-−–])$")
RELATION = re.compile(r"[=<>≤≥≠≈∈∉∪∩⊂⟂×]|\\(?:in|leq?|geq?|neq?|approx|subset|cup|cap|notin|equiv|sim|times)(?![a-z])")
OPERAND = re.compile(r"^[-−+=<>]?[(\[{]*(?:[a-zA-Z]\()?[-−+]?(?:\d+(?:[.,]\d+)?[a-zA-Z]?|[a-zA-Z]|[A-Z]{2})?[²³]?[)\]}]*$")
OPEN = re.compile(r"(?:[=+<>(\[{,]|-|\\(?:in|leq?|geq?|neq?|times|cdot|approx|cup|cap|pm))\s*$")
TEX = {"≤": "\\leq ", "≥": "\\geq ", "≠": "\\neq ", "≈": "\\approx ", "∈": "\\in ", "∉": "\\notin ", "×": "\\times ", "÷": "\\div ", "±": "\\pm ", "·": "\\cdot ", "∪": "\\cup ", "∩": "\\cap ", "⊂": "\\subset ", "⟂": "\\perp ", "∥": "\\parallel ",
       "−": "-", "–": "-", "{": "\\{", "}": "\\}", "²": "^{2}", "³": "^{3}", "*": "*"}


def _join(items) -> None:
    """"y = 2x + 1" read as words, or half as words and half as a formula, becomes one formula."""
    for i, ln in _lines(items):
        if "at" not in ln:
            continue
        toks, n = [], 0
        for r in ln["runs"]:
            for t in ([None] if "f" in r else r["t"].split()):
                toks.append([t, r, ln["at"][n] if n < len(ln["at"]) else None])
                n += 1
        if n != len(ln["at"]):
            continue
        m = toks and toks[0][0] is None and re.match(r"^\\(?:mathrm|text)\{\s*(\d{1,2}[.)])\s*\}\s*", toks[0][1]["f"])
        if m and len(toks[0][1]["f"]) > m.end():                  # its number was read as a part of the formula
            r, (x0, _, x1) = toks[0][1], toks[0][2]
            toks[0] = [m[1], {"t": m[1]}, [x0, 0, round(x0 + 1.1 * i.get("size", 10), 2)]]
            toks.insert(1, [None, {**r, "f": r["f"][m.end():]}, [round(x0 + 1.5 * i.get("size", 10), 2), 0, x1]])
        out, k, changed = [], 0, bool(m)
        far = 1.5 * i.get("size", 10)
        while k < len(toks):
            j, close = k, ""
            while j < len(toks) and not close:
                t = toks[j][0]
                if j > k and len(toks[j - 1][2]) > 2 and toks[j][2][0] - toks[j - 1][2][2] > far:
                    break
                if t is None:
                    j += 1
                    continue
                core = re.sub(r"[.;:?!]+$", "", t)
                core = re.sub(r",$", "", core) if core.endswith(",") and not _open(toks[k:j + 1]) else core
                if not core or not (SIGN.match(core) or OPERAND.match(core.rstrip(",")) or core in ("(−,", "(-,")) or j == 0 and ITEM.match(t) and t[-1:] in ".)":
                    break
                if re.fullmatch(r"\([a-h]\)|[IVX]{2,}", core):
                    break
                if j > k and core in ("a", "I", "A") and core == t and j + 1 < len(toks) and (toks[j + 1][0] or "").isalpha() and len(toks[j + 1][0]) > 1:
                    break
                close = t[len(core):]
                j += 1
            part = toks[k:j]
            while part and part[0][0] is not None and SIGN.match(part[0][0]) and part[0][0] not in "-−":
                part = []
            words = [t for t, _, _ in part if t is not None]
            whole = _tex(part)
            fine = len(part) > 1 and words and (RELATION.search(whole) or any(t is None and re.match(r"\s*[-+×]", r["f"]) for t, r, _ in part)) and not OPEN.search(whole) and _even(whole) and len(re.findall(r"(?<![\\a-zA-Z])[a-zA-Z](?![a-zA-Z])|\(-,", whole)) and any(len(q[2]) > 2 for q in part)
            if fine and not all(re.fullmatch(r"[a-zA-Z]", w) for w in words) or fine and any(t is None and re.match(r"\s*(?:[-+=<>×]|\\(?:in|leq?|geq?|neq?|times)(?![a-z]))", r["f"]) for t, r, _ in part[1:]):
                a, b = part[0][2], part[-1][2]
                out.append(["f", whole, part[0][1], [a[0], 0, b[2] if len(b) > 2 else b[0]]])
                if close:
                    out.append(["t", close, next(q[1] for q in reversed(part) if q[0] is not None), [out[-1][3][2], 0, out[-1][3][2]]])
                k, changed = j, True
            else:
                out.append(["r" if toks[k][0] is None else "t", toks[k][0], toks[k][1], toks[k][2]])
                k += 1
        if changed:
            _put(ln, out)


def _open(part) -> bool:
    s = " ".join(t or "" for t, _, _ in part)
    return any(s.count(a) > s.count(b) for a, b in ("()", "[]", "{}"))


def _even(tex: str) -> bool:
    return all(tex.count(a) == tex.count(b) for a, b in ("()",)) and tex.count("\\{") == tex.count("\\}")


def _tex(part) -> str:
    s = ""
    for t, r, _ in part:
        if t is None:
            s += " " + r["f"] + " "
        else:
            s += re.sub(r",(?=$)", ",\\\\,", "".join(TEX.get(c, c) for c in re.sub(r"[.;:?!]+$", "", t)))
    return re.sub(r"\s+", " ", s).strip().rstrip(",\\ ") if not s.rstrip().endswith("\\}") else re.sub(r"\s+", " ", s).strip()


def _put(ln, out) -> None:
    runs = []
    for how, t, r, _ in out:
        if how == "r":
            runs.append(r)
        elif how == "f":
            runs.append({"f": t, "s": 1})
        else:
            st = {k: r[k] for k in ("b", "i", "u") if r.get(k)}
            if runs and "t" in runs[-1] and {k: v for k, v in runs[-1].items() if k != "t"} == st:
                runs[-1]["t"] += " " + t
            else:
                runs.append({"t": t, **st})
    for a, b in zip(runs, runs[1:]):
        if "t" in a and not ("t" in b and re.match(r"[.,;:?)]", b["t"])):
            a["t"] = a["t"].rstrip() + " "
    ln["runs"], ln["at"] = runs, [o[3] for o in out]


# ---------- a figure that the text describes ----------
def draw(items) -> None:
    """A figure whose points the text names is drawn from the text, turned as it stands on the paper."""
    rows = sorted(((ln["y"], ln["x"], _said(ln)) for i, ln in _lines(items) if i.get("kind") != "figure_letter"), key=lambda r: (round(r[0] / 6), r[1]))
    for f in [i for i in items if i.get("kind") == "figure" and "g" in i]:
        seen = {}
        for i, ln in _lines(items):
            t = _said(ln).strip("$ ")
            if i.get("g") == f["g"] and re.fullmatch(r"[A-Z]", t):
                seen[t] = (ln["x"], -ln["y"])
        top, low = f["box"][1], f["box"][3]
        start = max((y for y, _, t in rows if HEAD.match(t) and y < low), default=-1e9)
        end = min((y for y, _, t in rows if HEAD.match(t) and y > max(top, start + 1)), default=1e9)
        text = "\n".join(t.replace("$", " ") for y, _, t in rows if start < y < end)
        try:
            g = geometry.propose(text)          # what is given, not what the questions ask for
            if not g or any(n not in g["pts"] for n in seen):
                g = geometry.propose(text, True)
        except (ValueError, ArithmeticError, KeyError, IndexError):
            g = None
        both = [n for n in seen if g and n in g["pts"]]
        if not g or len(both) < 3 or len(both) < len(seen) or len(g["pts"]) > len(seen) + 2:
            continue
        P = {n: g["pts"][n] for n in both}
        norm = lambda d: {n: ((x - sum(v[0] for v in d.values()) / len(d)) / (max(v[0] for v in d.values()) - min(v[0] for v in d.values()) or 1), (y - sum(v[1] for v in d.values()) / len(d)) / (max(v[1] for v in d.values()) - min(v[1] for v in d.values()) or 1)) for n, (x, y) in d.items()}
        a, best = norm(seen), None
        for sx in (1, -1):
            for sy in (1, -1):
                b = norm({n: (sx * x, sy * y) for n, (x, y) in P.items()})
                far = max(math.dist(a[n], b[n]) for n in both)
                if best is None or far < best[0] - 1e-6:
                    best = (far, sx, sy)
        if best[0] > .3:                        # the text says something else than the drawing shows
            continue
        _, sx, sy = best
        f["geo"] = {"pts": {n: [sx * x, sy * y] for n, (x, y) in g["pts"].items()}, "segs": g["segs"], "circles": [[sx * x, sy * y, r] for x, y, r in g["circles"]], "right": g["right"]}
