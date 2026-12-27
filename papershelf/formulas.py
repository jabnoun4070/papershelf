"""Read a displayed equation as LaTeX, only when the reader asks for it, with the eyes of the library (see eyes.py)."""
from __future__ import annotations

import re

import numpy as np
from PIL import Image

from . import eyes


def tidy(s: str) -> str:
    """Take out the spaces between signs that LaTeX does not need."""
    s = re.sub(r"\\(operatorname|mathrm|text|mathbf)\s?\*? \{.*?\}", lambda m: re.sub(r"(\\[a-zA-Z]+) (?=[a-zA-Z])|\\ | ", lambda k: k[1] + "\0" if k[1] else k[0].strip(" ") and "~", m[0]), s)
    while True:
        t = re.sub(r"(?!\\ )([\W_^\d])\s+?([\W_^\d])", r"\1\2", s)
        t = re.sub(r"(?!\\ )([\W_^\d])\s+?([a-zA-Z])", r"\1\2", t)
        t = re.sub(r"([a-zA-Z])\s+?([\W_^\d])", r"\1\2", t)
        if t == s:
            s = re.sub(r"(?<![\\A-Za-z\0])[A-Za-z](?: [A-Za-z](?![A-Za-z]))+", lambda m: m[0].replace(" ", ""), s)       # "s i m" prints the same as "sim"
            return s.replace("\0", " ")
        s = t


def read(out, pid, page, box) -> dict:
    from . import fixes
    if not eyes.ready():
        raise ValueError("The eyes of the library are not on this computer yet.")
    f = fixes.cut(out, pid, fixes.cut_name(page, box))
    if not f:
        raise ValueError("The picture could not be cut.")
    with Image.open(f) as im:
        im = im.convert("RGB")
    scale = im.width / (box[2] - box[0])
    got = []
    for part, top, low in lines(im, scale):
        got.append(_best(part, scale, _printed(out, pid, page, [box[0], box[1] + top / scale, box[2], box[1] + low / scale])))
    text = got[0][0] if len(got) == 1 else "\\begin{aligned}\n" + " \\\\\n".join(t.replace("=", "&=", 1) for t, _ in got) + "\n\\end{aligned}"
    return {"latex": text, "sure": min(s for _, s in got)}


GREEK = dict(zip("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon phi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Phi Psi Omega".split(), "αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΦΨΩ")) | {"varepsilon": "ε", "varphi": "φ", "vartheta": "θ", "sum": "Σ", "times": "×", "cdot": "·", "leq": "≤", "geq": "≥", "in": "∈"}


def _letters(s: str) -> str:
    """What is printed, without the way it is placed."""
    s = re.sub(r"\\(?:begin|end)\{.*?\}|\\(?:mathrm|mathbf|mathcal|mathsf|text|bf|cal|tt|it|rm|operatorname|left|right|frac|sqrt|hat|bar|tilde|vec|overline|displaystyle|dot|big+l?r?|qquad|quad|prime|top|tiny)\b", " ", s)
    s = re.sub(r"\\([A-Za-z]+)", lambda m: GREEK.get(m[1], m[1] if m[1] in ("exp", "log", "min", "max", "sin", "cos", "tan", "ln", "lim", "arg", "det", "softmax") else ""), s)
    import unicodedata
    s = unicodedata.normalize("NFKC", s).replace("∑", "Σ").replace("ϵ", "ε").replace("ϕ", "φ")
    return "".join(c for c in s if c.isalnum() or c in "=+<>≤≥∈")


def _printed(out, pid, page, box) -> str:
    """The signs stored in the file at this place, or nothing for a scan."""
    import pypdfium2 as pdfium

    from .layout import read_page
    from .library import paper_file
    with pdfium.PdfDocument(str(paper_file(out, pid))) as pdf:
        pg = read_page(pdf, page - 1)
    return _letters(" ".join(w.text for a in pg.lines for w in a.words if box[0] <= (w.x0 + w.x1) / 2 <= box[2] and box[1] <= (w.top + w.bottom) / 2 <= box[3]))


def agree(a: str, b: str) -> float:
    from collections import Counter
    x, y = Counter(a), Counter(b)
    return 2 * sum((x & y).values()) / max(1, sum(x.values()) + sum(y.values()))


def _best(im, scale, printed) -> tuple:
    """Read the formula at a few sizes and keep the reading whose letters agree with the letters of the file."""
    from .sheet import neat
    best = ("", -1.0)
    for size in (2.6, 2.0, 3.3, 1.6):
        k = size / scale
        text, sure = eyes.formula(im.resize((max(8, int(im.width * k)), max(8, int(im.height * k))), Image.LANCZOS))
        text = neat(text)
        text = re.sub(r"(?:\\qquad|\\quad|\\;|\\,|\\:|\\!|\\ |~)+$", "", text)
        text = re.sub(r"^\\displaystyle\s*", "", text)
        mark = agree(_letters(text), printed) if len(printed) > 3 else sure
        if mark > best[1] + .004:
            best = (text, round(mark, 3))
        if mark > .97 or len(printed) <= 3 and sure > .93:
            break
    return best


def lines(im: Image.Image, scale: float) -> list:
    """Formulas printed under each other, one by one: the model reads single lines best."""
    a = np.asarray(im.convert("L")) < 150
    rows = np.flatnonzero(a.any(1))
    if not len(rows):
        raise ValueError("Nothing is written inside these borders.")
    cuts = [0] + [int((x + y) / 2) for x, y in zip(rows, rows[1:]) if y - x > 4.6 * scale] + [im.height]
    parts = [(im.crop((0, x, im.width, y)), x, y) for x, y in zip(cuts, cuts[1:])]
    tall = [p for p in parts if (np.asarray(p[0].convert("L")) < 150).any(1).sum() > 4 * scale]
    return tall[:12] or [(im, 0, im.height)]
