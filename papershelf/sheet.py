"""Exercises read from photographs and screenshots, as text with formulas that can be edited, and the sheet made of them.

An exercise: {title, points, text, figures: [{src, w, h}], doubt: [...], cut}. Its text is one paragraph on each line; formulas stand between $ signs.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import random
import re
import secrets
import statistics
import threading
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
from PIL import Image

from . import eyes, geometry, remake, vault
from .formulas import tidy
from .library import read_json

LOCK = threading.Lock()
TITLE = re.compile(r"^\W*(exercices?|exercises?|probl[eè]mes?|problems?|questions?|partie|part|activit[eé]|تمرين|التمرين|مسالة|مسألة)\s*(?:n\W{0,2}\s*)?(\d+|[IVX]+\b|الأول|الثاني|الثالث|الرابع)?\s*[:.\-–)]?\s*(.*)$", re.I)
POINTS = re.compile(r"\(?\s*(\d+(?:[.,]\d+)?)\s*(?:pts?|points?|نقاط|ن)\b\.?\s*\)?", re.I)
ITEM = re.compile(r"^\(?(?:\d{1,2}|[a-hA-H]|[ivx]{1,4})\s*[).°/]\s*|^[•▪◦\-–]\s+")
OPS = re.compile(r"[=+×÷√≥≤<>≠π∞²³^_∈∉∪∩→⇒⇔∑∫|]|\blim\b|\b(?:sin|cos|tan|ln|log|exp)")
NAME = re.compile(r"^[A-Z]{1,3}$|^[A-Za-z]$|^[A-Za-z]['’]?[\dn₀-₉]$|^[-−]?\d+$|^\([-−]?\s?\d+\)$|^[.·*/(){}\[\],;]+$|^[A-Za-z]\([^)]*\)$")
HEAD = re.compile(r"\b(?:lyc[ée]es?|coll[èe]ge|facult[ée]|universit[éy]|institut|[ée]cole|high school|devoir|contr[ôo]le|synth[èe]se|prof(?:esseur)?\b|teacher|dur[ée]e|duration|classe|ann[ée]e scolaire|nom et pr[ée]nom|full name|coefficient)|20\d\d\s*[-/–]\s*20\d\d|^\W*(?:math[ée]matiques?|physique|informatique|sciences?|mathematics|physics)\W*$|\b\d\s*(?:e|è|eme|ème|ere|ère|ᵉ|º|°)\s*(?:ann|s\.|sc|math|tech|[ée]co|info)|(?:مدرسة|معهد|فرض|الأستاذ|المدة)", re.I)
END = r"[-+−]?\s?(?:∞|oo|\d+(?:[.,]\d+)?|[a-zπ])"
GAP = re.compile(rf"([\[\]])\s*({END})\s*[;,]\s*({END})\s*([\[\]])")
IN = re.compile(r"^([nkxp])\s?[e∈ϵєε€]\s?(N|ℕ|IN|Z|ℤ|R|ℝ|IR)(\*?)([.,;:]?)$")
WORDY = re.compile(r"[^\W\d_]*[a-zà-ÿء-ي]{3}")


class Row:
    def __init__(self, y0, y1):
        self.y0, self.y1, self.bits = y0, y1, []


def _grow(I, box, top, low) -> list[int]:
    """A formula with everything that belongs to it above and below: arrows, limits, fractions."""
    x0, y0, x1, y1 = [int(v) for v in box]
    p = (I[:, max(0, x0):x1] > 60).any(1)
    gap = max(3, int(.16 * (y1 - y0)))
    while y0 > top and p[max(0, y0 - gap):y0].any():
        y0 -= 1
    while y1 < low and p[y1:y1 + gap].any():
        y1 += 1
    return [x0, y0, x1, y1]


def _wider(I, box, low, high) -> list[int]:
    """The small letter at the end that the box cuts through, and nothing of the words beside it."""
    x0, y0, x1, y1 = [int(v) for v in box]
    low, high = int(max(0, low)), int(min(I.shape[1], high))
    x0 = max(x0, min(low, x1 - 8))
    p = (I[max(0, y0):y1, :] > 70).any(0)
    gap = max(2, int(.05 * (y1 - y0)))
    while x1 < high and p[x1 - 1:x1 + gap].any():
        x1 += 1
    while x0 > low and p[max(0, x0 - gap):x0 + 1].any():
        x0 -= 1
    return [x0, y0, max(x1, x0 + 4), y1]


ODD = re.compile(r"\\(?:cal|mathcal|mathfrak|frak|bar|underbrace|overbrace|tilde|breve|dot|ddot|check|acute|grave|otimes|oplus|Longrightarrow|newcommand|S|dagger|aleph|wp|heartsuit|natural|sharp|flat)(?![a-zA-Z])")


def _wrong(f: str) -> float:
    """How much of a reading cannot be what is printed in an exercise: signs nobody uses there, brackets that never close."""
    t, n = re.sub(r"\\[{}]", "", f), 0.0
    n += .4 * (t.count("{") != t.count("}")) + .4 * (len(re.findall(r"\\begin\b", t)) != len(re.findall(r"\\end\b", t))) + .4 * (len(re.findall(r"\\left(?![a-z])", t)) != len(re.findall(r"\\right(?![a-z])", t)))
    n += .12 * min(4, len(ODD.findall(t))) + .3 * bool(re.search(r"\^\s*\\,|_\s*\\,|\\newcommand|\{\s*\}\s*\{\s*\}", t))
    return n


def _formula(page, box, said="", low=False, room=None) -> tuple[str, float]:
    """What a formula says, and how sure that is. low: it is one line high. room: where the words beside it end and begin."""
    x0, y0, x1, y1 = box
    m = max(3, int(.07 * (y1 - y0)))
    c = Image.new("RGB", (x1 - x0 + 2 * m, y1 - y0 + 2 * m), (250, 250, 250))       # its own margins above and below, clean ones beside it
    c.paste(page.crop((max(0, x0), max(0, y0 - m), min(page.width, x1), min(page.height, y1 + m))), (m + max(0, -x0), max(0, m - y0)))
    ways = [(c, 1.0)]
    if x0 - m > 0 and x1 + m < page.width:      # first as it stands on the page
        own = page.crop((x0 - m, max(0, y0 - m), x1 + m, min(page.height, y1 + m)))
        if room and (room[0] > x0 - m or room[1] < x1 + m):                # not the end of the word before it
            a = np.array(own.convert("RGB"))
            a[:, :max(0, int(min(room[0], x0)) - x0 + m)] = 250
            a[:, max(0, int(max(room[1], x1)) - x0 + m):] = 250
            own = Image.fromarray(a)
        ways = [(own, 1.0), (own, .7), (c, 1.0)]
    if c.width < 3 * c.height:                  # the reader sees every formula in a square: a short one needs room beside it, or it is pulled out of shape
        d = Image.new("RGB", (int(c.width + 2 * c.height), int(1.3 * c.height)), (250, 250, 250))
        d.paste(c, (c.height, int(.15 * c.height)))
        ways.insert(0 if low else 1, (d, 1.0))
    bare = lambda t: re.sub(r"\\[a-zA-Z]+|[^A-Za-z0-9]", "", t)
    heard = bare(eyes.words([c.crop((0, 0, c.width, c.height))])[0]["text"]) if low and c.width < 2.6 * c.height else ""         # for a letter or two the reader of words is a second opinion
    best, mark = ("", 0.0), -1.0
    for d, size in ways:
        if size != 1.0:
            d = d.resize((max(8, int(d.width * size)), max(8, int(d.height * size))), Image.LANCZOS)
        s, sure = eyes.formula(d)
        s = neat(s)
        good = sure - _wrong(s) - (.3 * (1 - SequenceMatcher(None, heard, bare(s)).ratio()) if heard else 0)
        if good > mark + .01:
            best, mark = (s, sure), good
        if good > .93:
            break
    if re.fullmatch(r"\\frac\{[^{}]*\}\{[^{}]*\}", best[0]) and _minus(np.asarray(ways[0][0].convert("L"))):
        best = ("-" + best[0], best[1])
    if re.search(r"\\begin\b", best[0]) and not re.search(r"\\end\b", best[0]) or abs(best[0].replace("\\{", "").replace("\\}", "").count("{") - best[0].replace("\\{", "").replace("\\}", "").count("}")):
        w = eyes.words([c])[0]                  # it broke off in the middle: better plain words than a broken formula
        return "\\text{" + re.sub(r"([{}\\_^$%#&])", " ", w["text"]).strip() + "}", min(.3, w["sure"])
    return best[0], max(0.0, min(best[1], mark + .05))


def _minus(g) -> bool:
    """A minus right before a fraction runs into its line and is not seen: then the line reaches much further to the left than to the right."""
    m = g < .5 * (float(g.min()) + float(np.percentile(g, 95)))
    h = len(m)
    if h < 14:
        return False
    line = h // 4 + int(m[h // 4:3 * h // 4].sum(1).argmax())
    ends = lambda a, b: (lambda x: (x[0], x[-1]) if len(x) else None)(np.flatnonzero(m[max(0, line + int(a * h)):line + int(b * h)].any(0)))
    up, mid, low = ends(-.36, -.09), ends(-.05, .06), ends(.09, .36)
    return bool(up and mid and low) and (min(up[0], low[0]) - mid[0]) - (mid[1] - max(up[1], low[1])) > .1 * h


def neat(s: str) -> str:
    """The formula as a person would write it."""
    s = tidy(s)
    s = re.sub(r"\\(?:mathbf|mathit|boldsymbol|bm)\s*(?=\{)", "", s)
    s = re.sub(r"\\(?:bar|overline)\s*(?=\\frac)", "-", s)
    s = re.sub(r"^\s*[\^_]\s*\{?\s*([-+=])\s*\}?\s*$", r"\1", s)
    s = re.sub(r"\\stackrel\s*\{?\s*\\wedge\s*\}?", r"\\hat", s)
    s = re.sub(r"\\operatorname\*?\s*\{\s*([a-z ]+?)\s*\}", lambda m: "\\" + m[1].replace(" ", "") + " " if m[1].replace(" ", "") in ("cos", "sin", "tan", "lim", "ln", "log", "exp", "max", "min") else m[0], s)
    s = re.sub(r"\\(quad|qquad|cdot|times|hat|cos|sin|tan|lim|ln|log|exp)(?=[A-Zf-gx-z0-9])", r"\\\1 ", s)
    s = re.sub(r"\\mathrm\s*\{\s*((?:[a-z]\s*)+)\}", lambda m: "\\" + m[1].replace(" ", "") + " " if m[1].replace(" ", "") in ("cos", "sin", "tan", "lim", "ln", "log", "exp") else m[0], s)
    s = re.sub(r"\\underset\s*\{((?:[^{}]|\{[^{}]*\})*)\}\s*\{\s*(\\lim|\\operatorname\*?\{lim\})\s*\}", r"\\lim_{\1}", s)
    s = re.sub(r"(?<![\\a-z])(cos|sin|tan|ln|log|lim)(?=[^a-z]|x|$)", r"\\\1 ", s)
    s = re.sub(r"\\(?:mathrm|operatorname)\s*\{([^{}\\]*)\}", lambda m: re.sub(r"\s+", "", m[1]) if re.fullmatch(r"[\sA-Z0-9=+\-]*", m[1]) else m[0], s)
    for _ in range(3):
        s = re.sub(r"\{\{([^{}]*)\}\}", r"{\1}", s)
        s = re.sub(r"(?<![\\a-z}_^\]])\{([A-Z0-9]{1,3})\}(?!\{)", r"\1", s)
    # a dot product is between vectors: the reader sees the thin arrows as bars
    s = re.sub(r"\\overline(\{[A-Z]{2}\}|\{[a-z]\})(?=\s*\\cdot)", r"\\overrightarrow\1", s)
    s = re.sub(r"(\\cdot\s*)\\overline(\{[A-Z]{2}\}|\{[a-z]\})", r"\1\\overrightarrow\2", s)
    s = re.sub(r"\{\\(sqrt|frac)(\{[^{}]*\}(?:\{[^{}]*\})?)\}", r"\\\1\2", s)
    s = re.sub(r"\\overline\{([A-Z]{3})\}", r"\\widehat{\1}", s)       # an angle: three points under one sign
    s = re.sub(r"(?:\\mathrm|\\mathbf)?\s*\{?\bI\s?([RN])\b(\s*\^\s*\{?\s*\*\s*\}?)?\}?", lambda m: "\\mathbb{" + m[1] + "}" + ("^{*}" if m[2] else ""), s)
    s = re.sub(r"_\{?\s*(?:\\math\w+\s*\{\s*[oO]\s*\}|o|O|\\circ|\\o|\\diamond)\s*\}?(?![a-zA-Z])", "_{0}", s)                  # the first term
    s = re.sub(r"^\\?\(?\s*\\nu(?=\s*_)", lambda m: m[0].replace("\\nu", "V"), s)
    s = re.sub(r"^(?:\\(?!in\b|infty)[a-zA-Z]+|[-.~=·])\s*(?=\][^\]\[]*;)", "", s)             # a trace of ink before an interval
    s = re.sub(r"(?<![A-Za-z{\\])([A-Z]{3})(?=\s*=\s*(?:\\frac\{\d*\s*\\pi|\d*\\pi|\d+\s*\^\{?\\circ))", r"\\widehat{\1}", s)
    s = re.sub(r"_\{\s*[,.;]\s*\}", "_{n}", s)                                       # a small n on poor paper
    s = re.sub(r"^(?:\\(?:cdot|cdots|ldots|therefore|because|bullet)(?![a-zA-Z])\s*|\\[,;: ]|[.·•]\s*)+", "", s)
    s = re.sub(r"\\!|\\left(?=[(\[|])|\\right(?=[)\]|])", "", s)
    s = re.sub(r"\\begin\{(?:aligned|array|matrix)\}(?:\{[lcr ]*\})?\s*\{?(.*?)\}?\s*(?:\\\\)?\s*\\end\{(?:aligned|array|matrix)\}", lambda m: m[1] if "\\\\" not in m[1] and "&" not in m[1] else m[0], s)
    s = re.sub(r"\\(?:text|display)style\s*(?=[\\\w(\[])", "", s)
    s = re.sub(r"\\math(?:sf|rm|bf)\s*\{\s*(det|dim|ker|deg|arg)\s*\}", r"\\\1", s)
    s = re.sub(r"(\\begin\{\w+\}(?:\{[lcr ]*\})?|\\\\)\s*&?\s*\{([^{}]*)\}\s*(?=\\\\|&)", r"\1 \2", s)
    for a, b, name in ((r"\(", r"\)", "pmatrix"), (r"\[", r"\]", "bmatrix")):         # a matrix has brackets of its own height
        s = re.sub(rf"(?:\\[Bb]igg?[lr]?)?{a}\s*\\begin\{{(?:array|matrix|aligned)\}}(?:\{{[lcr ]*\}})?((?:(?!\\begin).)*?&(?:(?!\\begin).)*?)(?:\\\\\s*)?\\end\{{(?:array|matrix|aligned)\}}\s*(?:\\[Bb]igg?[lr]?)?{b}", lambda m, name=name: f"\\begin{{{name}}}{m[1].strip()}\\end{{{name}}}", s)
    s = re.sub(r"\\begin\{matrix\}(.*?)\\end\{matrix\}", r"\\begin{array}{l}\1\\end{array}", s)
    s = re.sub(r"(?<=[_^]\{)(?:\\[,;: ]|~|\s)+", "", s)
    s = re.sub(r"_\{([^{}]*)\}\^\{\\prime\}", r"^{\\prime}_{\1}", s)
    s = re.sub(r"\{\s*\}|(?:\\[,;:! ]|\\quad|\\qquad|~)+$", "", s)
    s = re.sub(r"^(?:\\[,;: ]|~|\s)+", "", s)
    s = re.sub(r"\\wide(?:tilde|hat)\{((?:[^{}]|\{[^{}]*\}){5,})\}", r"\1", s)
    s = re.sub(r"\{\((?:\{)([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}\)\}", r"(\1)", s)
    s = re.sub(r"\{(\((?:[^{}()]|\{[^{}]*\})*\))", r"{\1", s)
    s = re.sub(r"(?:\\ |\s)*\^\s*\{?\s*\\cdot\s*\}?", "", s)
    s = re.sub(r"\\(cos|sin|tan|ln|log|exp|lim) +(?=[(^_\\])", r"\\\1", s)
    s = re.sub(r"^\\(?!in\b|infty)[a-zA-Z]+\s*(?=\][^\]\[]*;)", "", s)
    s = re.sub(r"(\\lim\s*_\{\s*[a-z]\s*)\\(?:long)?rightarrow(?![a-z])", r"\1\\to", s).replace("~", " ")
    return re.sub(r"\s+", " ", s).strip()


def _maths(word: str) -> bool:
    return bool(OPS.search(word))


class _Bit:
    def __init__(self, t, at):
        self.t, self.at = t, at


def _segments(ln, L, page_box) -> list:
    """The words of a line as [(kind, text, box)]: "t" for words, "m" for a stretch of signs that looks like a formula."""
    w = []
    for v in ln.words:                          # "CalculerAB", "puisAE", "de[BC]": two words that the reader joined
        m = None if re.match(r"(?:det|dim|rg|rang|[Kk]er|Im|tr|deg|[Cc]ard|arg|ln|log|exp|sin|cos|tan)\(", v.t) else re.match(r"^([•▪◦]+|[a-zà-ÿA-Z][a-zà-ÿ]{1,})((?<=[•▪◦]).+|[A-Z]{2,3}\W?|\[.*|\(.*)$", v.t)
        if m:
            cut = v.at[0] + (v.at[2] - v.at[0]) * len(m[1]) / len(v.t)
            w += [_Bit(m[1], [v.at[0], v.at[1], cut, v.at[3]]), _Bit(m[2], [cut, v.at[1], v.at[2], v.at[3]])]
        else:
            w.append(_Bit(re.sub(r"\b([A-Z])l\b", r"\1I", v.t), v.at))
    plain = [re.sub(r"[.,;:]$", "", v.t) or v.t for v in w]
    kind = ["m" if _maths(v.t) and not re.search(r"[a-zà-ÿ]{4,}", re.sub(r"sin|cos|tan|lim|exp", "", v.t)) else "n" if NAME.match(p) else "t" for v, p in zip(w, plain)]
    if w and ITEM.match(w[0].t + " "):
        kind[0] = "t"
        if len(w) > 1 and ITEM.match(w[1].t + " ") and kind[1] == "n":
            kind[1] = "t"
    for i, p in enumerate(plain):               # "f(0)" is a formula, and so is what an open bracket still waits for
        if re.fullmatch(r"(?:[a-zA-Z]|det|dim|rg|rang|Ker|ker|Im|tr|deg|card|Card|arg|ln|log|exp|sin|cos|tan)['’]?\([^)]{1,7}\)", p):
            kind[i] = "m"
        elif i and kind[i - 1] == "m" and w[i - 1].t.endswith("(") and re.fullmatch(r"\(?[A-Za-z]{1,3}\)+", p):
            kind[i] = "m"
    for i, v in enumerate(w):                   # "AB . AE": two names with a sign between them
        if v.t in (".", "·", "*") and 0 < i < len(w) - 1 and kind[i - 1] == "n" and kind[i + 1] == "n":
            kind[i] = "m"
    line, spot = "", []                         # "]0 ; +∞[" and "n∈N" are printed clearly: the words are surer than the formula reader
    for i, v in enumerate(w):
        line += (" " if i else "") + v.t
        spot += [i] * (len(line) - len(spot))
    said = {}
    for m in GAP.finditer(line):
        i, j = spot[m.start()], spot[m.end() - 1]
        a, b = line.index(w[i].t, max(0, m.start() - len(w[i].t))), sum(len(v.t) + 1 for v in w[:j + 1]) - 1
        a = sum(len(v.t) + 1 for v in w[:i])
        sign = lambda t: re.sub(r"\s", "", t).replace("−", "-").replace("∞", "\\infty").replace("oo", "\\infty").replace("π", "\\pi")
        if i not in said and not any(q[0] <= i <= p + q[0] - p for p, q in said.items()):
            said[i] = (j, line[a:m.start()].strip(), f"{m[1]}{sign(m[2])}\\,;\\,{sign(m[3])}{m[4]}", line[m.end():b].strip())
    for i, v in enumerate(w):
        if m := IN.match(v.t):
            said[i] = (i, "", f"{m[1]}\\in\\mathbb{{{m[2].replace('ℕ', 'N').replace('ℤ', 'Z').replace('ℝ', 'R')[-1]}}}{'^{*}' if m[3] else ''}", m[4])
    out, i = [], 0
    while i < len(w):
        if i in said:
            j, before, f, after = said[i]
            box = [w[i].at[0], min(v.at[1] for v in w[i:j + 1]), w[j].at[2], max(v.at[3] for v in w[i:j + 1])]
            if before:
                out.append(["t", before, box])
            out.append(["k", f"${f}$" + (after if re.fullmatch(r"[.,;:]", after) else ""), [box[0] + .1, *box[1:]]])
            if after and not re.fullmatch(r"[.,;:]", after):
                out.append(["t", after, [box[0] + .2, *box[1:]]])
            i = j + 1
            continue
        if kind[i] == "t":
            out.append(["t", w[i].t, w[i].at])
            i += 1
            continue
        j = i
        while j < len(w) and kind[j] != "t" and j not in said:
            j += 1
            if re.search(r"[A-Za-z0-9)][,;:.]$", w[j - 1].t):
                break
        group = w[i:j]
        if any(k == "m" for k in kind[i:j]):
            # names at the ends that are only joined by a comma stay words
            a, b = 0, len(group)
            while a < b and kind[i + a] == "n" and re.fullmatch(r"[A-Za-z],|,|à|a|y", group[a].t):
                a += 1
            for v in group[:a]:
                out.append(["t", v.t, v.at])
            g = group[a:b]
            tail = re.search(r"[.,;:]$", g[-1].t) if g else None
            out.append(["m", " ".join(v.t for v in g), [min(v.at[0] for v in g), min(v.at[1] for v in g), max(v.at[2] for v in g), max(v.at[3] for v in g)], tail[0] if tail else ""])
        else:
            for v in group:
                out.append(["t", v.t, v.at])
        i = j
    return out


def read(im: Image.Image, tell=lambda *_: None) -> dict:
    """{exercises: [...], cut} of one photo."""
    seen = remake.see(im, tell)
    if seen.get("kept"):                      # its words would come as Latin crumbs
        raise ValueError("This page is in Arabic, and Arabic exercises cannot be read yet.")
    tell("Reading its formulas")
    got = rows_of(seen)
    if not got["texts"]:
        return {"exercises": [], "cut": got["cut"]}
    return {"exercises": _exercises(got["texts"], got["pics"], seen["page"], got["tall"], got["doubt"]), "cut": got["cut"]}


def rows_of(seen: dict) -> dict:
    """Every line of a page with its formulas read, for an exercise sheet and for a page that is built again: {texts, pics, drawn, names, tall, dark, doubt, cut}.
    A text is {t, x, y, ...} and has `forms`, its formulas from left to right: {tex, box, sure}."""
    page, I = seen["page"], seen["I"]
    W, H = page.size
    lines = []
    for ln, L, w in seen["rows"]:
        ln.words = remake._split(L, w["text"], w["at"], w["each"])
        for v in ln.words:
            v.at = remake._place(ln, v.box)
        if ln.words:
            ln.mid = (ln.box[1] + ln.box[3]) / 2
            lines.append(ln)
    lines, cut = _whole_lines(lines, I)
    if not lines:
        return {"texts": [], "pics": [], "drawn": [], "names": [], "tall": 0, "dark": 0, "doubt": [], "cut": cut}
    tall = statistics.median(ln.box[3] - ln.box[1] for ln in lines if len(ln.t) > 6) if any(len(ln.t) > 6 for ln in lines) else statistics.median(ln.box[3] - ln.box[1] for ln in lines)
    dark = _print(lines, I)
    lines = [ln for ln in lines if ln.dark >= .8 * dark or WORDY.search(ln.t)]                # notes in pencil are no part of the exercise
    pics = [p for p in seen["pics"] if _paper(page, p["box"])]
    drawn, names = _shapes(page, I, lines, [*seen["pics"], *seen["maths"]], tall, dark)
    lines = [ln for ln in lines if ln not in names]
    pics += drawn
    # small pieces beside a formula (limits, numerators) are read with it, not alone
    maths = [list(p["box"]) for p in seen["maths"] if not any(eyes._over(p["box"], q["box"]) > .6 for q in drawn)]
    main = [ln for ln in lines if len(re.findall(r"[^\W\d_]{2,}", ln.t)) > 0 and (ln.box[3] - ln.box[1] > .55 * tall)]
    rows: list[Row] = []
    for ln in sorted(main, key=lambda v: v.mid):
        r = next((r for r in rows if abs(r.mid - ln.mid) < .45 * tall), None)
        if r is None:
            rows.append(r := Row(ln.box[1], ln.box[3]))
            r.mid, r.lines = ln.mid, []
        r.lines.append(ln)
    for r in rows:
        r.found = []
    for b in maths:
        mid, x = (b[1] + b[3]) / 2, (b[0] + b[2]) / 2
        near = [r for r in rows if abs(r.mid - mid) < max(.6 * tall, .5 * (b[3] - b[1]))]
        if near:
            min(near, key=lambda r: abs(r.mid - mid)).found.append(b)
        else:
            r = Row(b[1], b[3])
            r.mid, r.lines, r.found = mid, [], [b]
            rows.append(r)
    rest = [ln for ln in lines if ln not in main]
    for ln in rest:                             # a line of signs alone
        if not any(_touch(ln.box, b, .8 * tall) for r in rows for b in r.found) and not any(abs(r.mid - ln.mid) < .9 * tall and any(_touch(ln.box, v.box, 1.2 * tall) for v in r.lines) for r in rows):
            if beside := next((r for r in rows if abs(r.mid - ln.mid) < .45 * tall), None):
                beside.lines.append(ln)
                beside.y0, beside.y1 = min(beside.y0, ln.box[1]), max(beside.y1, ln.box[3])
                continue
            r = Row(ln.box[1], ln.box[3])
            r.mid, r.lines, r.found = ln.mid, [ln], []
            rows.append(r)
    rows.sort(key=lambda r: r.mid)
    for r in rows:
        r.small = []
    for ln in rest:
        up = [r for r in rows if r.mid < ln.mid]
        if re.search(r"→|∞|->", ln.t) and up:   # what stands under "lim" belongs to the line above it
            over = [r for r in up if any(b[0] < ln.box[2] + tall and b[2] > ln.box[0] - tall for b in [*[v.box for v in r.lines], *r.found]) and ln.mid - r.mid < 2 * tall]
            (over or up)[-1].small.append(ln.box)
        elif rows:
            min(rows, key=lambda r: min(abs(ln.box[1] - r.y1), abs(ln.box[3] - r.y0), abs(ln.mid - r.mid))).small.append(ln.box)
    texts, doubt = [], []
    for n, r in enumerate(rows):
        top = rows[n - 1].mid + .5 * tall if n else 0
        low = rows[n + 1].mid - .5 * tall if n < len(rows) - 1 else H
        bits = []
        for ln in r.lines:
            bits += _segments(ln, None, None)
        bits += [["f", "", b] for b in r.found]
        bits.sort(key=lambda b: b[2][0])
        joined = []
        for b in bits:                          # what stands close together is one formula
            p = joined[-1] if joined else None
            if p and p[0] in "mf" and b[0] == "t" and re.fullmatch(r"\(?[A-Za-z]{1,3}\)+[.,;]?", b[1]) and b[2][0] - p[2][2] < .5 * tall:
                b[0] = "m"                      # "cos" and the angle in its brackets
            if p and p[0] in "mf" and b[0] == "t" and re.fullmatch(r"d[xtuyzr][.,;]?", b[1]) and b[2][0] - p[2][2] < .7 * tall:
                b[0] = "m"                      # the end of an integral
            if p and p[0] in "mf" and b[0] in "mf" and b[2][0] - p[2][2] < .9 * tall:
                p[2] = [min(p[2][0], b[2][0]), min(p[2][1], b[2][1]), max(p[2][2], b[2][2]), max(p[2][3], b[2][3])]
                p[1] = (p[1] + " " + b[1]).strip()
                p[3:] = b[3:]
            elif p and p[0] in "mf" and b[0] == "t" and b[2][2] - p[2][2] < .2 * tall:
                continue                        # a word inside the formula that was read twice
            elif p and p[0] == "f" and p[2][3] - p[2][1] > 1.8 * tall and re.fullmatch(r"\W*\d?\W*", b[1]) and b[2][0] - p[2][2] < 7 * tall:
                continue                        # a mark beside a tall formula
            else:
                joined.append([b[0], b[1], [int(v) for v in b[2]], *b[3:]])
        for i, b in enumerate(joined):          # "lim" belongs to what follows it
            if b[0] == "t" and re.fullmatch(r"lim\W*", b[1]) and i + 1 < len(joined) and joined[i + 1][0] in "mf":
                q = joined[i + 1]
                q[2] = [b[2][0], min(b[2][1], q[2][1]), q[2][2], max(b[2][3], q[2][3])]
                b[0] = "x"
        clean = page.copy()                     # the other lines are covered, so a formula never swallows a neighbour
        for q in rows:
            if q is not r:
                for b in [*[v.box for v in q.lines], *q.small, *q.found]:
                    h = .06 * (b[3] - b[1])
                    y0, y1 = b[1] + h, b[3] - h
                    for o in r.found:           # never over a formula of this line
                        if b[0] < o[2] and o[0] < b[2] and y0 < o[3] and o[1] < y1:
                            y0, y1 = (y0, min(y1, o[1])) if q.mid < r.mid else (max(y0, o[3]), y1)
                    if y1 - y0 > 1:
                        clean.paste((250, 250, 250), [int(v) for v in (b[0], y0, b[2], y1)])
        inky, r.spots = remake.ink(np.asarray(clean)), []
        for b in [b for b in joined if b[0] in "mf"]:
            if spot := _bullet(inky, b[2], tall, max([q[2][2] + 1 for q in joined if q is not b and q[2][0] < b[2][0]], default=0)):
                joined.insert(joined.index(b), ["t", "•", spot])
                r.spots.append(spot)
                b[1], b[2] = b[1].lstrip("•▪◦·. "), [spot[2] + 2, *b[2][1:]]
        for i, b in enumerate(joined):
            if b[0] not in "mf":
                continue
            side = [q for q in joined if q is not b and q[0] in "tk"]
            left, right = max([q[2][2] for q in side if q[2][0] < b[2][0]], default=b[2][0] - tall), min([q[2][0] for q in side if q[2][0] > b[2][0]], default=b[2][2] + tall)
            while len(b) < 4:
                b.append("")
            b.append((left, right))
            b[2] = _wider(inky, b[2], left + 1 if left - b[2][0] < .6 * tall else b[2][0], min(right - 1, b[2][2] + .7 * tall))
            for q in r.small:                   # what stands under "lim" or over a sum
                if q[0] > b[2][0] - .75 * tall and q[2] < b[2][2] + .4 * tall and q[1] < b[2][3] + .5 * tall and q[3] > b[2][1] - .5 * tall:
                    b[2] = [int(min(b[2][0], q[0])), int(min(b[2][1], q[1])), int(max(b[2][2], q[2])), int(max(b[2][3], q[3]))]
        forms = []
        out, x0 = [], min([b[2][0] for b in joined if b[0] != "x"], default=0)
        for b in joined:
            if b[0] == "x":
                continue
            if b[0] in "tk":
                out.append(b[1])
                forms += [{"box": [int(v) for v in b[2]], "sure": .95, "end": re.sub(r"^\$[^$]*\$", "", b[1]), "said": True}] if b[0] == "k" else []
                continue
            alike = [m for m in maths if m[2] > b[2][0] and m[0] < b[2][2] and m[3] - m[1] > .7 * (b[2][3] - b[2][1])]            # the formula of the next line is another one
            box = _grow(inky, b[2], int(max(0, top - .35 * tall, *[m[3] for m in alike if m[3] < b[2][1] + .3 * tall])), int(min(H, low + .35 * tall, *[m[1] for m in alike if m[1] > b[2][3] - .3 * tall])))
            f, sure = _formula(clean, box, b[1], box[3] - box[1] < 1.7 * tall, b[4] if len(b) > 4 else None)
            end = b[3] if len(b) > 3 else ""
            two = re.fullmatch(r"([A-Z]{2}) ?[.·] ?([A-Z]{2})[.,;]?", b[1])
            if two and re.search("overline|overrightarrow|vec", f):
                f = rf"\overrightarrow{{{two[1]}}}\cdot\overrightarrow{{{two[2]}}}"
            if m := re.search(r"\\mathrm\{\s*(in|and|or|is|et|ou|est|the|for|pour|sur|si|if|where|avec|with)\s*\}$", f):       # the word after it is no part of it
                f, end = f[:m.start()].strip(), f" {m[1]}" + end
            if "'" not in b[1] and "’" not in b[1]:
                f = re.sub(r"\)\s*\^\{?\\prime\}?$", ")", f)
            if m := re.search(r"(?:\\[,;: ]|\s)*\[?\?\]?$", f):       # a question mark is no sign of the formula
                f, end = f[:m.start()] + ("[" if m[0].strip("\\,;: ").startswith("[") else ""), " ?"
            if end:
                f = re.sub(r"\s*(?:\\[.,;:]|(?<!\\right)[.,;:])\s*$", "", f)
            if not f or sure < .55:
                f = b[1] or f
                doubt.append(f)
            elif sure < .86:
                doubt.append(f)
            out.append(f"${f.strip()}${end}")
            dot = next((q for q in [*r.spots, *[v[2] for v in joined if v[0] == "t" and v[1] == "•"]] if -1.3 * tall < (q[0] + q[2]) / 2 - box[0] < .4 * tall), None)
            forms.append({"box": [int(max(box[0], dot[2] + 2) if dot else box[0]), *[int(v) for v in box[1:]]], "sure": round(float(sure), 3), "end": end.strip(), **({"dot": [int(v) for v in dot]} if dot else {})})
        if r.y0 < .012 * H or r.y1 > .988 * H:  # a line cut by the edge of the photo
            cut = True
            continue
        t = _tidy_line(" ".join(out))
        if t:
            texts.append({"t": t, "x": x0, "y": r.y0, "y1": r.y1, "x1": max(b[2][2] for b in joined), "alone": len(joined) == 1 and joined[0][0] in "mf", "bold": False, "forms": forms})
    body = [r["x"] for r in texts if len(r["t"]) > 20]
    if body:                                    # a pen mark in the margin is no text
        texts = [r for r in texts if len(r["t"]) > 3 or r["x1"] > min(body)]
    _terms(texts, doubt)
    known = {w for ln in lines for w in re.findall(r"\b[A-Z]{2,3}\b", re.sub(r"\b([A-Z])l\b", r"\1I", ln.t))}
    doubt = [_same(d, known) for d in doubt]
    for r in texts:
        r["t"] = re.sub(r"\$[^$]*\$", lambda m: _same(m[0], known), r["t"])
    points = {c for r in texts for w in re.findall(r"(?<![\w\\])[A-Z]{1,4}(?!\w)", r["t"]) for c in w}
    for r in texts:
        r["t"] = re.sub(r"\$[^$]*\$", lambda m: _points(m[0], points, doubt), r["t"])
    if any(re.search(r"_\{?n|\bn\b", r["t"]) for r in texts):       # the small letter under "lim" is the hardest to read
        for r in texts:
            r["t"] = re.sub(r"\\lim\s*_\{\s*([a-z.])\s*(\\to|\\rightarrow)([^}]*infty[^$]*)", lambda m: m[0] if m[1] in ("n", "x") or m[1] != "." and re.search(rf"(?<![\\a-z]){m[1]}(?![a-z])", m[3]) else m[0].replace(m[1] + "\\", "n\\", 1).replace(m[1] + " \\", "n \\", 1), r["t"])
    if any("\\overrightarrow" in r["t"] for r in texts):         # the thin arrows of small print look like bars
        for r in texts:
            r["t"] = _tidy_line(re.sub(r"\\overline(?=\{[A-Z]{2}\})", r"\\overrightarrow", r["t"]))
    for r in texts:
        r["t"] = re.sub(r"\\lim\s*_\{\s*(?=\\(?:to|rightarrow))", lambda m, t=r["t"]: "\\lim_{" + ("n" if re.search(r"_\{?n", t) and "(x)" not in t else "x"), r["t"])
    for r in texts:                             # what each formula says after all of it was compared
        said = re.findall(r"\$([^$]*)\$([.,;:](?!\d))?", r["t"])
        stops = [b for _, b in said]
        said = [a for a, _ in said]
        while len(said) > len(r["forms"]) and any(re.fullmatch(r"\\mathbb\{[RNZ]\}(?:\^\{\*\})?", t) for t in said):         # "sur N" was made a sign: it is a word on the page
            k = next(k for k, t in enumerate(said) if re.fullmatch(r"\\mathbb\{[RNZ]\}(?:\^\{\*\})?", t))
            said.pop(k)
            stops.pop(k)
        r["forms"] = [{**f, "tex": t, "end": f["end"] or b} for f, t, b in zip(r["forms"], said, stops)] if len(said) == len(r["forms"]) else []
    return {"texts": texts, "pics": pics, "drawn": drawn, "names": names, "tall": tall, "dark": dark, "doubt": doubt, "cut": cut}


def _bullet(I, box, tall, left=0) -> list | None:
    """The round point that opens an item of a list, when it was taken for a part of the formula after it."""
    x0, y0, x1, y1 = [int(v) for v in box]
    x0 = min(x0, max(int(left), x0 - int(1.2 * tall)))
    m = I[y0:y1, x0:min(x1, x0 + int(2.8 * tall))] > 90
    col = np.flatnonzero(m.any(0))
    if not len(col):
        return None
    a = b = int(col[0])
    while b < m.shape[1] and m[:, b].any():
        b += 1
    row = np.flatnonzero(m[:, a:b].any(1))
    w, h = b - a, int(row[-1] - row[0]) + 1
    rest = np.flatnonzero(m[:, b:].any(0))
    if not (.14 * tall < w < .5 * tall and .7 < h / w < 1.45 and m[row[0]:row[-1] + 1, a:b].mean() > .6 and len(rest) and rest[0] > .22 * tall):
        return None
    mid = (row[0] + row[-1]) / 2 / max(1, y1 - y0)
    return [x0 + a, y0 + int(row[0]), x0 + b, y0 + int(row[-1]) + 1] if .25 < mid < .8 else None


def _print(lines, I) -> float:
    """How dark the print of this page is. Each line remembers its own darkness."""
    for ln in lines:
        x0, y0, x1, y1 = ln.box
        c = I[y0:y1, x0:x1]
        c = c[c > 60]
        ln.dark = float(np.percentile(c, 90)) if len(c) > 12 else 0.0
    long = [ln.dark for ln in lines if WORDY.search(ln.t) and len(ln.t) > 8] or [ln.dark for ln in lines]
    return float(np.median(long))


def _whole_lines(lines, I) -> tuple[list, bool]:
    """The lines that the edge of the photo does not cut. A half sentence is worse than none."""
    W, out, cut = I.shape[1], [], False
    for ln in lines:
        x0, y0, x1, y1 = ln.box
        h = (y1 - y0) // 5
        z = I[y0 + h:y1 - h]
        part = x0 < .02 * W and re.match(r"\W*[=<>≤≥≠]", ln.t) or x1 > .98 * W and re.search(r"[=(+]\s*$|^\W*\w$", ln.t)      # what is left of a cut line
        if part or x0 <= 3 and (z[:, :4] > 110).any() or x1 >= W - 4 and (z[:, W - 4:] > 110).any():
            cut = True
        else:
            out.append(ln)
    return out, cut


def _shapes(page, I, lines, known, tall, dark) -> tuple[list, list]:
    """Figures that the layout model did not see: long printed strokes with almost no words in them. Gives them back with the letters at their points."""
    import cv2
    H, W = I.shape
    m = (I > .7 * dark).astype(np.uint8)
    words = [ln for ln in lines if WORDY.search(ln.t) or len(ln.t) > 6]
    for b in [*[ln.box for ln in words], *[k["box"] for k in known]]:
        m[max(0, int(b[1])):int(b[3]) + 1, max(0, int(b[0])):int(b[2]) + 1] = 0
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)))
    big = []
    for i in range(1, n):
        x, y, w, h, ar = [int(v) for v in st[i]]
        if w < 3 * tall or h < 2.2 * tall or x < 2 or y < 2 or x + w > W - 2 or y + h > H - 2 or ar > .4 * w * h:
            continue
        within = [ln for ln in words if eyes._over(ln.box, [x, y, x + w, y + h]) > .5 and ln.box[1] > y - .5 * tall]
        if len(within) > 1 or any(HEAD.search(ln.t) or len(ln.t) > 14 for ln in within):
            continue                            # the frame of a header or of a table
        big.append([x, y, x + w, y + h])
    moved = True
    while moved:                                # parts of one figure
        moved = False
        for i in range(len(big)):
            for j in range(i + 1, len(big)):
                if _touch(big[i], big[j], 1.2 * tall):
                    a, b = big[i], big.pop(j)
                    big[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    moved = True
                    break
            if moved:
                break
    out, names = [], []
    for b in big:
        if not _paper(page, b):
            continue
        q, own = list(b), [ln for ln in lines if ln not in words and not re.fullmatch(r"\(?(?:[a-hA-H]|\d{1,2})[.)]", ln.t.strip()) and _touch(ln.box, b, 1.1 * tall)]
        wall = [max([ln.box[2] for ln in words if ln.box[2] <= b[0] + tall and ln.box[1] < b[3] and ln.box[3] > b[1]], default=0), min([ln.box[0] for ln in words if ln.box[0] >= b[2] - tall and ln.box[1] < b[3] and ln.box[3] > b[1]], default=W)]
        for i in range(1, n):                   # letters that were not read, and points
            x, y, w, h, ar = [int(v) for v in st[i]]
            if .4 * tall < h < 1.1 * tall and w < 1.2 * tall and _touch([x, y, x + w, y + h], b, .8 * tall) and x > wall[0] and x + w < wall[1] and np.percentile(I[y:y + h, x:x + w][lab[y:y + h, x:x + w] == i], 80) > .84 * dark:
                q = [min(q[0], x), min(q[1], y), max(q[2], x + w), max(q[3], y + h)]
        for ln in own:
            x0, y0, x1, y1 = ln.box
            q = [min(q[0], x0), min(q[1], y0), max(q[2], x1), max(q[3], y1)]
        out.append({"kind": "image", "box": [float(v) for v in q], "sure": .6, "drawn": dark})
        names += own
    return out, names


def _terms(texts, doubt) -> None:
    """The terms of sequences: "v," beside U_n and V_n is V_n, and the line of a system that is only a number gives the first term."""
    all_ = " ".join(r["t"] for r in texts)
    names = set(re.findall(r"(?<![A-Za-z\\])([A-Z])_\{?n(?:\+1)?\}?", all_))
    if not names:
        return
    for r in texts:
        t = r["t"]
        t = re.sub(r"(?<=[${&\\ ])([A-Z])_\{?n\}?\s*=\s*(-?\d+)(?=\s*\}?\s*\\\\\s*&?\s*\{?\s*\1_\{?n\+1)", r"\1_{0}=\2", t)

        def one(m):
            f = m[1].strip()
            k = re.fullmatch(r"(\(?)\s*([A-Za-z])\s*(?:_\{n\}|,)?\s*(\)?)", f)
            if not k or k[2].upper() not in names or k[2] == k[2].upper() and "," not in f and "_" not in f and not k[1]:
                return m[0]
            new = f"{k[1]}{k[2].upper()}_{{n}}{k[3]}"
            if new != f and new not in doubt and f"{k[2].upper()}_{{n}}" != f.strip("()"):
                doubt.append(new)
            return f"${new}$"
        r["t"] = re.sub(r"\$([^$]*)\$", one, t)


def _points(f: str, points: set, doubt: list) -> str:
    """\\frac{10}{1E} beside DC/BE is ID/IE when I, D and E are points of the figure."""
    if not re.search(r"(?<![\\A-Za-z])[A-Z]{2}(?![A-Za-z])", f):
        return f
    was = f
    turn = lambda w: "".join(next((k for k in {"1": "I", "0": "DOQ", "8": "B", "5": "S"}.get(c, c) if k in points), c) for c in w)
    f = re.sub(r"(?<![\w\\.,])(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*\d)[A-Z0-9]{2}(?![\w.,])", lambda m: turn(m[0]), f)
    f = re.sub(r"(\\frac\{)(\d\d)(\}\{[A-Z]{2}\})", lambda m: m[1] + (turn(m[2]) if turn(m[2]).isalpha() else m[2]) + m[3], f)
    if f != was and f.strip("$") not in doubt:
        doubt.append(f.strip("$"))
    return f


ALIKE = str.maketrans("IlOQD", "11000")


def _same(f: str, known: set) -> str:
    """"10" where the page says ID, "E1" where it says EI: the names of points help the formulas."""
    seen_as = {}
    for w in known:
        seen_as.setdefault(w.translate(ALIKE), w)
    return re.sub(r"(?<![\w\\.,])[A-Z0-9]{2,3}(?![\w.,])", lambda m: seen_as.get(m[0].translate(ALIKE), m[0]) if m[0] not in known and re.search(r"\d", m[0]) else m[0], f)


def _touch(a, b, d) -> bool:
    return a[0] - d < b[2] and b[0] - d < a[2] and a[1] - d < b[3] and b[1] - d < a[3]


def _paper(page, box) -> bool:
    """A drawing on paper, not a photo of the table or the carpet around it."""
    a = np.asarray(page.crop([int(v) for v in box]).convert("RGB").resize((96, 96)), np.float32)
    return float((a.min(2) > 215).mean()) > .45


def _tidy_line(t: str) -> str:
    if not re.search(r"rep[èe]re|base|frame|basis|\(\s*[A-Z]\s*[,;]", t):       # between two vectors stands the point of the product
        t = re.sub(r"(\\overrightarrow\{[A-Z]{2}\})\s*(?:\\[,;: ]\s*)*[,.]?\s*(?:\\[,;: ]\s*)*(?=\\overrightarrow)", r"\1\\cdot", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s+([,.;])", r"\1", t)
    t = re.sub(r"\b(sur|dans|définie) I?([RNZ])\s?(\*?)(?=[\s.,;:)]|$)", lambda m: f"{m[1]} $\\mathbb{{{m[2]}}}{'^{*}' if m[3] else ''}$", t)
    t = re.sub(r"\bf(la|est|sur|puis|admet|définie|minor\w*|major\w*)\b", r"f \1", t)               # "f la fonction" printed without room
    t = re.sub(r"\(\s*([oO0])\s*,\s*[Il1]\s*,\s*[JDj\])]\s*\)", lambda m: f"({'O' if m[1] == '0' else m[1]}, I, J)", t)
    t = re.sub(r"([^\W\d_]{2,}|\$)([,;])(?=[^\W\d_])", r"\1\2 ", t)
    t = re.sub(r"\b([a-zA-Z]{1,12})\((?=[a-zà-ÿ]{4,} )", r"\1 (", t)
    t = re.sub(r"^(\d{1,2})\s*(?:[)/]\s*[-–—]?|[-–—](?=\s*(?:[^\W\d]|\$)))\s*", r"\1) ", t)
    t = re.sub(r"^((?:\d{1,2}\) )?)([a-h])\s*[)/]\s*", r"\1\2) ", t)
    t = re.sub(r"(?:\\[,;: ]|\s)*(?<!\\)(?<!\\right)[.,;:]\$\s*([.,;:])", r"$\1", t)       # the point of the sentence is no part of the formula
    t = re.sub(r"(?<!\\)(?<!\\right)([.,;:])\$(?=\s|$)", r"$\1", t)
    return re.sub(r"^((?:(?:\d{1,2}|[a-h])\)\s*)+)\$", lambda m: m[1].rstrip() + " $", t)


def _exercises(rows, pics, page, tall, doubt) -> list[dict]:
    from . import variants
    if not rows:
        return []
    left, right = min(r["x"] for r in rows), max(r["x1"] for r in rows)
    out, cur = [], None
    for r in rows:
        m = TITLE.match(re.sub(r"[$\\]", "", r["t"]))
        if m and (m[2] or len(r["t"]) < 30) and len(re.sub(r"\(.*?\)", "", m[3])) < 60:
            p = POINTS.search(r["t"])
            name = POINTS.sub("", m[3]).strip(" :.-–()")
            cur = {"word": m[1][:1].upper() + m[1][1:].lower(), "n": m[2] or "", "title": name, "points": p[1].replace(",", ".") if p else "", "rows": [], "y": r["y"]}
            out.append(cur)
            continue
        if cur is None:
            cur = {"word": "", "n": "", "title": "", "points": "", "rows": [], "y": r["y"], "loose": True}
            out.append(cur)
        cur["rows"].append(r)
    if out[0].get("loose"):                     # the header of the exam is no exercise
        r = out[0]["rows"]
        if len(out) > 1:
            if sum(len(v["t"]) for v in r if not HEAD.search(v["t"])) < 60:
                out.pop(0)
        else:
            last = max((i for i, v in enumerate(r) if HEAD.search(v["t"]) and len(v["t"]) < 90 and v["y"] < .35 * page.height), default=-1)
            out[0]["rows"] = r[last + 1:]
    for i, e in enumerate(out):
        paras = []
        for r in e["rows"]:
            p = paras[-1] if paras else None
            full = p and p["x1"] > left + .72 * (right - left)
            waits = p and re.search(r"(?:\b(?:et|ou|de|du|des|le|la|les|un|une|que|est|à|en|dans|par|pour|avec|and|or|of|the|a|is|to|in|that|with)|,)$", p["t"], re.I)
            starts = ITEM.match(r["t"]) or p and "•" in p["t"] and "•" in r["t"] or (r["alone"] or p and p["alone"]) and not (waits and r["x"] - left < .08 * (right - left))
            if p and not starts and r["x"] - left < .3 * (right - left) and (full or waits or r["t"][:1].islower()) and not re.search(r"[:.]$", p["t"]):
                p["t"] += " " + r["t"]
                p["x1"] = r["x1"]
            else:
                paras.append(dict(r))
        low = out[i + 1]["y"] if i + 1 < len(out) else 1e9
        figs = []
        for p in pics:
            mid = (p["box"][1] + p["box"][3]) / 2
            if (e["y"] - 2 * tall <= mid < low) or i == 0 and mid < low and not (p.get("drawn") and e["word"]):
                figs.append(figure(page, p["box"], p.get("drawn")))
        e["text"] = "\n".join(("\t" if re.match(r"[a-h]\) ", p["t"]) else "") + variants.joined(p["t"]) for p in paras)
        lost = next((f for f in figs if f.get("cut")), None)
        e["figures"] = [f for f in figs if not f.get("cut")]
        if lost or not figs and geometry.wanted(e["text"]):     # nothing half goes on the sheet: the reader is asked
            e["missing"] = {"src": lost["src"], "w": lost["w"], "h": lost["h"], "wide": lost["wide"]} if lost else {}
        e["doubt"] = [d for d in doubt if d in e["text"]]
        for k in ("rows", "y", "loose"):
            e.pop(k, None)
    return [e for e in out if e["text"] or e["figures"]]


def figure(page, box, dark=None) -> dict:
    """A drawing cut from the page, on white paper. dark: how dark the print is; what is much lighter was added in pencil."""
    import cv2
    I = remake.ink(np.asarray(page))
    x0, y0, x1, y1 = [int(v) for v in (remake._tight(I, box) if not dark else box)]
    m = 6
    q = (max(0, x0 - m), max(0, y0 - m), min(page.width, x1 + m), min(page.height, y1 + m))
    a = np.asarray(page.crop(q).convert("RGB")).astype(np.float32)
    raw = None
    if dark:
        z = I[q[1]:q[3], q[0]:q[2]]
        firm = (z > .7 * dark).astype(np.uint8)                                 # what is certainly printed
        n, lab, st, _ = cv2.connectedComponentsWithStats(firm)
        ok = np.maximum(st[:, 2], st[:, 3]) > .1 * max(z.shape)                  # small signs have to be as dark as the letters
        for i in np.flatnonzero(~ok):
            x, y, w, h, _ = [int(v) for v in st[i]]
            ok[i] = max(w, h) > .012 * max(z.shape) and np.percentile(z[y:y + h, x:x + w][lab[y:y + h, x:x + w] == i], 88) > .86 * dark
        firm = ok[lab] & (firm > 0)
        good = cv2.dilate(firm.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        rest = ((z > .36 * dark) & ~(cv2.dilate(firm.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0)).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(rest, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)))
        for i in range(1, n):                   # a hairline is printed when it is as dark as one all along, and thin
            x, y, w, h, ar = [int(v) for v in st[i]]
            size = float(np.hypot(w, h))
            own = z[y:y + h, x:x + w][lab[y:y + h, x:x + w] == i]
            if size > .12 * max(z.shape) and np.mean(np.sort(own)[-max(4, int(.4 * len(own))):]) > .47 * dark and ar < 5.2 * size:
                good[y:y + h, x:x + w] |= cv2.dilate((lab[y:y + h, x:x + w] == i).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        raw = np.clip((a - 40) / (222 - 40) * 255, 0, 255).astype(np.uint8)
        a = np.where(good[:, :, None], a, 250)
        a = 250 - (250 - a) * min(1.6, 235 / max(60, 1.05 * dark))
    a = np.clip((a - 40) / (222 - 40) * 255, 0, 255).astype(np.uint8)      # grey paper becomes white, pencil becomes dark

    def url(v):
        b = io.BytesIO()
        Image.fromarray(v).save(b, "WEBP", quality=88)
        return "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()
    return {"src": url(a), **({"raw": url(raw)} if raw is not None else {}), "w": a.shape[1], "h": a.shape[0], **({"cut": True} if x0 < .012 * page.width or x1 > .988 * page.width else {}), "wide": round(min(1.0, (x1 - x0) / (.92 * page.width)), 2)}


# ---------- keeping them ----------
def folder(out) -> Path:
    p = Path(out) / "sheets"
    p.mkdir(exist_ok=True)
    return p


def kept(out) -> list[dict]:
    rows = []
    for f in folder(out).glob("*.json"):
        d = read_json(f, {})
        if d.get("of"):                         # version B is found from version A
            continue
        rows.append({"id": f.stem, "title": d.get("head", {}).get("title") or "Sheet without a title", "n": len(d.get("items", [])), "on": f.stat().st_mtime, "versions": [v["name"] for v in d.get("versions", [])]})
    return sorted(rows, key=lambda r: -r["on"])


def load(out, sid) -> dict:
    if not re.fullmatch(r"[0-9a-f]{8}", sid or ""):
        raise ValueError("This sheet was not found.")
    d = vault.load(folder(out) / f"{sid}.json", {})
    if not d:
        raise ValueError("This sheet was not found.")
    if d.get("of"):                             # the header and the look are those of version A
        first = read_json(folder(out) / f"{d['of']}.json", {})
        d.update(head=first.get("head", d.get("head")), look=first.get("look", d.get("look")), family=[{"name": "A", "id": d["of"]}, *first.get("versions", [])])
    elif d.get("versions"):
        now = [_base(e) for e in d["items"]]
        for v in d["versions"]:
            b = read_json(folder(out) / f"{v['id']}.json", {})
            v["old"] = sorted(e.get("base") for e in b.get("items", [])) != sorted(now)
    return {**d, "id": sid}


def _base(e: dict) -> str:
    """What an exercise was when a version was made of it."""
    return hashlib.md5(json.dumps([e.get(k) for k in ("title", "points", "text", "lines")] + [len(e.get("figures") or [])], ensure_ascii=False).encode()).hexdigest()[:12]


def save(out, d: dict) -> str:
    sid = d.get("id") or secrets.token_hex(4)
    if not re.fullmatch(r"[0-9a-f]{8}", sid):
        raise ValueError("The sheet could not be saved.")
    with LOCK:
        vault.save(folder(out) / f"{sid}.json", {"head": d.get("head") or {}, "look": d.get("look") or {}, "items": d.get("items") or [],
                                                 **({"versions": [{k: v[k] for k in ("name", "id")} for v in d["versions"]]} if d.get("versions") else {}), **{k: d[k] for k in ("of", "version", "mix") if d.get(k)}})
    return sid


def drop(out, sid) -> None:
    if re.fullmatch(r"[0-9a-f]{8}", sid or ""):
        for v in read_json(folder(out) / f"{sid}.json", {}).get("versions", []):
            vault.drop(folder(out) / f"{v['id']}.json")
        vault.drop(folder(out) / f"{sid}.json")


# ---------- versions of a sheet, and the answers ----------
def fill(out, sid, step=lambda *a: None) -> str:
    """The answers the program can work out, in the places that are still empty. What the teacher wrote stays."""
    from . import variants
    d = load(out, sid)
    lang = d["head"].get("lang", "fr")
    todo = [e for e in d["items"] if e.get("text") and (not e.get("answer") or e.get("auto"))]
    got = variants.run([("answer", e["text"], lang, 0, ()) for e in todo], lambda n: step(n, len(todo), f"Exercise {min(n + 1, len(todo))} of {len(todo)}"))
    for e, g in zip(todo, got):
        if g["answer"]:
            e.update(answer=g["answer"], auto=True)
        elif e.pop("auto", None):
            e["answer"] = ""
    save(out, d)
    n, part = sum(bool(g["answer"]) for g in got), sum(bool(g["answer"] and g.get("part")) for g in got)
    more = f" {part} of them only in part: the places that are left say so." if part else ""
    return f"{n} of {len(d['items'])} answers are worked out.{more} Read them, and write the others yourself." if n else "The program could not work out an answer. Write them in the exercises."


def versions(out, sid, count, order, numbers, step=lambda *a: None) -> str:
    """Version B, C and D of a sheet. Numbers only change where every statement of the exercise stays true."""
    from . import variants
    d = load(out, sid)
    if d.get("of"):
        raise ValueError("Make the versions from version A.")
    if not d["items"]:
        raise ValueError("The sheet is still empty.")
    count, lang = max(2, min(4, int(count))), d["head"].get("lang", "fr")
    fill(out, sid)
    d = load(out, sid)
    old, names, seen = {v["name"]: v["id"] for v in d.get("versions", [])}, "BCD"[:count - 1], [set() for _ in d["items"]]
    done, total, made, changed, orders = 0, len(d["items"]) * len(names), [], 0, {tuple(range(len(d["items"])))}
    for k, name in enumerate(names):
        seed = secrets.randbelow(1 << 30)
        rnd = random.Random(seed)
        items = []
        got = variants.run([("answer" if variants.choices(e["text"], e.get("title", "")) else "vary", e["text"], lang, seed + i, tuple(seen[i])) for i, e in enumerate(d["items"])], lambda n, k=k, name=name: step(k * len(d["items"]) + n, total, f"Version {name}")) if numbers else [{}] * len(d["items"])
        for i, (e, g) in enumerate(zip(d["items"], got)):
            items.append(_version(e, g, i, rnd, numbers))
            seen[i].add(items[-1]["text"])
            changed += bool(items[-1].get("was"))
        if order:
            for _ in range(60):
                p = variants.order(len(items), rnd)
                if tuple(p) not in orders:
                    break
            orders.add(tuple(p))
            items = [items[i] for i in p]
        b = {"id": old.get(name) or secrets.token_hex(4), "head": d["head"], "look": d["look"], "items": items, "of": sid, "version": name}
        save(out, b)
        made.append({"name": name, "id": b["id"]})
        done += 1
    for name, i in old.items():
        if name not in names:
            vault.drop(folder(out) / f"{i}.json")
    d.update(versions=made, version="A", mix={"n": count, "order": bool(order), "numbers": bool(numbers)})
    save(out, d)
    n = len(d["items"])
    return f"{'Version B is' if len(names) == 1 else 'Versions B and C are' if len(names) == 2 else 'Versions B, C and D are'} ready." + ("" if not numbers else f" The numbers of {changed // len(names)} of {n} exercises are changed and checked." if changed else " No number was changed, because the program could not check any exercise. You can change them by hand.")


def _version(e: dict, g: dict, i: int, rnd, numbers) -> dict:
    from . import variants
    b = {k: v for k, v in e.items() if k not in ("was", "why", "src", "base", "doubt", "redraw")}
    b.update(src=i, base=_base(e), figures=[dict(f) for f in e.get("figures") or []])
    if g.get("changed"):
        b.update(text=g["text"], answer=g["answer"], auto=True, was=g["changed"], redraw=bool(b["figures"]))
    elif numbers and not variants.choices(b["text"], b.get("title", "")):
        b["why"] = g.get("why") or "none"
    if variants.choices(b["text"], b.get("title", "")):
        b["text"], b["answer"] = variants.mix_choices(b["text"], b.get("answer") or "", rnd, b.get("title", ""))
        b["mixed"] = True
    return b


def again(out, sid, i, how) -> dict:
    """One exercise of a version once more: with other numbers, or with those of version A."""
    from . import variants
    d = load(out, sid)
    first = load(out, d.get("of") or "")
    e = d["items"][int(i)]
    a = first["items"][e["src"]] if 0 <= e.get("src", -1) < len(first["items"]) else None
    if not a:
        raise ValueError("This exercise is no longer in version A.")
    lang = first["head"].get("lang", "fr")
    if how == "new":
        used = {a["text"], e["text"]}
        for v in first.get("versions", []):
            used |= {x["text"] for x in load(out, v["id"])["items"] if x.get("src") == e["src"]}
        g = variants.run([("vary", a["text"], lang, secrets.randbelow(1 << 30), tuple(used))])[0]
        if not g["changed"]:
            raise ValueError("No other numbers were found that keep the exercise as simple." if g.get("why") in ("none", "time", "") else f"The program could not check “{g['why']}”, so it leaves the numbers alone.")
    else:
        g = {}
    b = _version(a, g, e["src"], random.Random(), False)
    b["figures"] = [dict(f) for f in a.get("figures") or []]
    d["items"][int(i)] = b
    save(out, d)
    return b


def key(out, sid) -> dict:
    """The answers of every version, for the teacher."""
    d = load(out, sid)
    if d.get("of"):
        d = load(out, d["of"])
    all_ = [d, *[load(out, v["id"]) for v in d.get("versions", [])]]
    if not any(e.get("answer") or any(f.get("key") for f in e.get("figures") or []) for x in all_ for e in x["items"]):
        raise ValueError("There is no answer yet. Press “Work out the answers”, or write them in the exercises.")
    return {"head": d["head"], "look": d["look"], "versions": [{"name": x.get("version") if len(all_) > 1 else "", "items": [{k: e.get(k) for k in ("word", "n", "title", "points", "answer", "src")} | {"figures": [f["key"] for f in e.get("figures") or [] if f.get("key")]} for e in x["items"]]} for x in all_]}
