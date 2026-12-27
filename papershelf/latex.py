"""Export one document as an organised LaTeX folder, on request.

What can be read safely becomes LaTeX: sections, paragraphs, lists, code, simple formulas inside
the text, tables, references and links between them. Displayed equations and uncertain tables stay
pictures cut from the PDF, so that nothing is invented. The result is compiled when LaTeX is
installed, and compared with the original.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path

import pypdfium2 as pdfium

from .arabic import is_rtl
from .layout import RTL, join_lines, read_page
from .metadata import fold
from .reader import _inside
from .structure import APPENDIX, NUMBERED, REFERENCES, build_blocks

SPECIAL = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#", "%": r"\%", "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}"}
MATH = {c: rf"\{n} " for c, n in zip("αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΥΦΨΩϵϑϕϱςϖ", "alpha beta gamma delta varepsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon varphi chi psi omega "
                                              "Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega epsilon vartheta phi varrho varsigma varpi".split())}
MATH |= {c: rf"\{n} " for c, n in zip("±∓×÷·⋅∗≤≥≠≈≡∼≃≅∝∞∂∇∈∉∋⊂⊆⊃⊇∪∩∅∀∃¬∧∨⊕⊗→←↔⇒⇐⇔↦∑∏∫√∥⟨⟩⌊⌋⌈⌉∘•⋆†‡′ℓℏℜℑℵ…⋯⊥≪≫⪯⪰△∠↑↓∖⊤≜∎⊙", "pm mp times div cdot cdot ast leq geq neq approx equiv sim simeq cong propto infty partial nabla in notin ni subset subseteq supset supseteq cup cap "
                                        "emptyset forall exists neg wedge vee oplus otimes rightarrow leftarrow leftrightarrow Rightarrow Leftarrow Leftrightarrow mapsto sum prod int surd parallel langle rangle lfloor rfloor lceil rceil circ bullet star "
                                        "dagger ddagger prime ell hbar Re Im aleph ldots cdots perp ll gg preceq succeq triangle angle uparrow downarrow setminus top triangleq blacksquare odot".split())}
MATH |= {"−": "-", "µ": r"\mu ", "Ω": r"\Omega ", "∆": r"\Delta ", "⩽": r"\leq ", "⩾": r"\geq ", "∣": "|", "≔": ":=", "̸": "", "ℝ": r"\mathbb{R}", "ℕ": r"\mathbb{N}", "ℤ": r"\mathbb{Z}", "ℂ": r"\mathbb{C}", "ℚ": r"\mathbb{Q}", "𝟙": r"\mathbb{1}", "\u2126": r"\Omega ", "◦": r"\circ ", "⋊": r"\rtimes ", "⋉": r"\ltimes ", "□": r"\square ", "⊴": r"\trianglelefteq ", "∤": r"\nmid ", "⨁": r"\bigoplus ", "⨂": r"\bigotimes ", "≀": r"\wr ", "≲": r"\lesssim ", "≳": r"\gtrsim ",
         "“": r"\text{``}", "”": r"\text{''}", "’": "'", "‘": "`", "–": "-", "—": "-", "ˆ": r"\hat{\ }", "˜": r"\tilde{\ }", "¯": r"\bar{\ }", "ˇ": r"\check{\ }", "˘": r"\breve{\ }", "´": r"\acute{\ }", "¨": r"\ddot{\ }", "‰": r"\text{\textperthousand}", "‖": r"\|", "≺": r"\prec ", "≻": r"\succ ", "⊢": r"\vdash ", "⊨": r"\models ", "∴": r"\therefore ", "⌢": r"\frown ", "∐": r"\coprod ", "⋂": r"\bigcap ", "⋃": r"\bigcup ", "∄": r"\nexists ", "ı": r"\imath ", "ȷ": r"\jmath ", "×": r"\times ", "ο": "o", "✓": r"\checkmark ", "°": r"^\circ "}
TEXT = {"“": "``", "”": "''", "„": r"\quotedblbase{}", "’": "'", "‘": "`", "–": "--", "—": "---", "…": r"\ldots{}", "«": r"\guillemotleft{}", "»": r"\guillemotright{}", "\u2011": "-", "\u2010": "-", "‑": "-", "−": "$-$", "•": r"\textbullet{}", "°": r"\textdegree{}", "©": r"\copyright{}",
        "®": r"\textregistered{}", "™": r"\texttrademark{}", "€": r"\texteuro{}", "£": r"\pounds{}", "¥": r"\textyen{}", "§": r"\S{}", "¶": r"\P{}", "†": r"\dag{}", "‡": r"\ddag{}", "·": r"\textperiodcentered{}", "ı": r"\i{}", "<": r"\textless{}", ">": r"\textgreater{}", "|": r"\textbar{}", '"': "''",
        "´": "'", "✗": r"$\times$", "✘": r"$\times$", "■": r"$\blacksquare$", "□": r"$\square$", "▶": r"$\triangleright$", "∙": r"\textbullet{}", "◦": r"$\circ$", "‰": r"\textperthousand{}", "\ufeff": "", "\u200b": "", "\u2009": " ", "\u202f": "~", "¿": r"\textquestiondown{}", "¡": r"\textexclamdown{}"}
OK = set("ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÑÒÓÔÕÖØÙÚÛÜÝßàáâãäåæçèéêëìíîïñòóôõöøùúûüýÿŒœŠšŽžŸĀāĂăĄąĆćČčĎďĐđĒēĖėĘęĚěĞğĢģĪīĮįİĶķĹĺĻļĽľŁłŃńŅņŇňŌōŐőŔŕŘřŚśŞşŢţŤťŪūŮůŰűŲųŹźŻżȘșȚțÞþÐð")
BULLET = re.compile(r"^\s*([•◦▪■●○‣∙·➢➤✓✔►▶–—\-*])\s+(?=\S)")
ITEM = re.compile(r"^\s*(\(?(?:\d{1,2}|[a-zA-Z]|[ivx]{1,4})[.)])\s+(?=\S)")
EQNUM = re.compile(r"^\(\s*((?:[A-Z]\.?)?\d+(?:\.\d+)*[a-z]?)\s*\)$")
MATHY = re.compile(r"[=≤≥≈≡∑∏∫√∂∇∈→⇒±×∞<>+−∼∝]")
CITE = re.compile(r"\[(\d{1,3}(?:\s*[,;–\-]+\s*\d{1,3})*)\]")
LINK = re.compile(r"https?://[^\s<>\"“”{}\\]+[^\s<>\"“”{}\\.,;:)\]]")
FLOATREF = re.compile(r"\b(Figures?|Figs?\.|Tables?|Tab\.|Tableaux?)[~ ]([A-Z]{0,2}\.?\d+(?:\.\d+)*)(?![\d%])")


def esc(t: str, lost: Counter | None = None) -> str:
    out = []
    for c in t:
        if c in SPECIAL:
            out.append(SPECIAL[c])
        elif c in TEXT:
            out.append(TEXT[c])
        elif " " <= c < "\x7f" or c in OK:
            out.append(c)
        elif c in MATH:
            out.append(f"${MATH[c].strip()}$")
        else:
            d = "".join(x for x in unicodedata.normalize("NFKD", c) if " " <= x < "\x7f")
            if not d and lost is not None and c.strip():
                lost[c] += 1
            out.append(esc(d) if d and d != c else "" if not c.strip() else "[?]")
    return "".join(out)


def _math(t: str, lost) -> str:
    out = ""
    for c in t:
        if "\ufe00" <= c <= "\ufe0f" or "\u239b" <= c <= "\u23b1":  # pieces of a tall bracket
            continue
        if c in MATH:
            out += MATH[c]
        elif c in "{}#%&_$":
            out += "\\" + c
        elif c == "\\":
            out += r"\backslash "
        elif c in "^~":
            out += r"\sim " if c == "~" else r"\wedge "
        elif " " <= c < "\x7f":
            out += c
        else:
            d = "".join(x for x in unicodedata.normalize("NFKD", c) if x.isalnum() and x < "\x7f")
            if not d:
                lost[c] += 1
            out += d
    return out


def _runs(line):
    """The letters of a line as (text, look, level, space before), with raised and lowered words found from their position."""
    size = line.size
    main = [w for w in line.words if w.size > .86 * size] or line.words
    out = []
    for w in line.words:
        look, level = w.look.replace("C", "n") or "n" * len(w.text), w.level or "=" * len(w.text)
        if w.size < .82 * size and re.match(r"[\w+\-−*†‡∗′,]+$", w.text):
            near = min(main, key=lambda a: abs((a.x0 + a.x1) / 2 - (w.x0 + w.x1) / 2))
            mid, ref = (w.top + w.bottom) / 2, (near.top + near.bottom) / 2
            level = ("^" if mid < ref - .1 * size else "_" if mid > ref + .06 * size else "=") * len(w.text)
        space, i = not RTL.search(w.text) or True, 0
        while i < len(w.text):
            j = i + 1
            while j < len(w.text) and look[j] == look[i] and level[j] == level[i]:
                j += 1
            out.append([w.text[i:j], look[i], level[i], space and bool(out), w.bold])
            space, i = False, j
    return out


def marked(lines) -> tuple[list, list]:
    """The words of some printed lines with their look, and which of them are formulas."""
    toks = []
    for n, a in enumerate(lines):
        r = _runs(a)
        if n and r:
            last = toks[-1] if toks else None
            if last and last[0].endswith("-") and last[2] == "=" and re.match(r"[a-zà-ÿ]", r[0][0]) and len(last[0]) > 1:
                # The joined text already knows which hyphens belong to the word.
                a0, b0 = re.search(r"[\w]*-$", last[0]), re.match(r"\w+", r[0][0])
                if a0 and b0 and not join_lines([a0[0], b0[0]]).startswith(a0[0]):
                    last[0] = last[0][:-1]
                r[0][3] = False
            else:
                r[0][3] = True
        toks += r

    def is_math(k):
        t, look, level, space, _ = toks[k]
        if look == "c":
            return False
        if look == "m":
            return not re.fullmatch(r"[•∗·]", t)
        if level != "=":
            return k > 0 and flags[k - 1]
        return any(c in MATH and c not in TEXT for c in t)
    flags: list[bool] = []
    for k in range(len(toks)):
        flags.append(is_math(k))
    for k in range(1, len(toks) - 1):            # "x = 3" is one formula
        t = toks[k]
        if not flags[k] and t[1] != "c" and flags[k - 1] and not re.search(r"^\[\d|\d\][.,;]?$", t[0]) and re.fullmatch(r"[=+<>/()\[\]\d.,|:−\-]+", t[0]) and (flags[k + 1] or re.fullmatch(r"[=+<>/]+|[()\[\]|]+", t[0]) and not t[3]):
            flags[k] = True
    return toks, flags


def formula(toks, flags, k, lost) -> tuple[str, int]:
    """LaTeX for the formula that starts at word k, and where it ends."""
    f, first, used = "", True, set()     # used: what the current letter already carries
    while k < len(toks) and flags[k]:
        t, look, level, sp, _ = toks[k]
        part = _math(t, lost)
        if look != "m" and re.fullmatch(r"[A-Za-z]{2,}", t):
            part = r"\mathrm{" + part + "}"
        if level != "=":
            if first or level in used:
                f, used = f + "{}", set()
            used.add(level)
            part = f"{level}{{{part.strip()}}}"
        elif part.strip():
            used = {"^"} if t.endswith(("′", "'", "’")) else set()
        f += (" " if sp and not first else "") + part
        first = False
        k += 1
    return re.sub(r"\s+", " ", f).strip(), k


def rich(lines, lost: Counter) -> str:
    """LaTeX for some printed lines."""
    toks, flags = marked(lines)
    out, k = "", 0
    while k < len(toks):
        t, look, level, space, bold = toks[k]
        if space:
            out += " "
        if flags[k]:
            f, k = formula(toks, flags, k, lost)
            tail = re.search(r"[.,;:]+$", f)
            if tail and not f.endswith("\\" + tail[0]):
                f = f[:tail.start()].strip()
            out += (f"${f}$" if f else "") + (tail[0] if tail else "")
            continue
        s = esc(t, lost)
        if look == "c":
            s = rf"\texttt{{{s}}}"
        elif level == "^":
            s = rf"\textsuperscript{{{s}}}"
        elif level == "_":
            s = rf"\textsubscript{{{s}}}"
        elif look == "i" and re.search(r"[^\W\d_]", t):
            s = rf"\emph{{{s}}}"
        out += s
        k += 1
    for cmd in ("emph", "texttt"):              # one command for several words
        out = _join(out, cmd)
    out = re.sub(r"\$ \$", " ", out)
    return re.sub(r"[ \t]+", " ", out).strip()


def urls(tex, raw):
    """Turn the web addresses of the printed text into links."""
    found = {esc(u): u for u in LINK.findall(raw)}
    if not found:
        return tex
    pat = "|".join(re.escape(e) for e in sorted(found, key=len, reverse=True))
    return re.sub(pat, lambda m: "\\url{" + found[m[0]].replace("%", "\\%").replace("#", "\\#") + "}", tex)


def _join(s, cmd):
    pat = re.compile(rf"\\{cmd}\{{((?:[^{{}}]|\{{\}})*)\}}( )\\{cmd}\{{((?:[^{{}}]|\{{\}})*)\}}")
    while True:
        t = pat.sub(rf"\\{cmd}{{\1\2\3}}", s)
        if t == s:
            return s
        s = t


# ---------------------------------------------------------------- pieces of a page

def _share(lines, look):
    n = sum(len(w.text) for a in lines for w in a.words)
    return sum(w.look.count(look) + (w.look.count("C") if look == "c" else 0) for a in lines for w in a.words) / max(1, n)


def _is_equation(b, pg, base) -> bool:
    if b.kind not in ("text", "body") or len(b.lines) > 8:
        return False
    t = b.text
    longwords = len(re.findall(r"[^\W\d_]{4,}", re.sub(r"\b(?:log|exp|softmax|sin|cos|tan|max|min|argmax|argmin|where|with|otherwise|for|if)\b", "", t)))
    m = _share(b.lines, "m") + .5 * _share(b.lines, "i") * (longwords == 0)
    if EQNUM.match(t.strip()):
        return True
    if b.kind == "body":
        return m > .45 and longwords < 4 and bool(MATHY.search(t))
    return longwords <= 2 and (m > .3 or bool(MATHY.search(t)) and len(t) > 4 and not re.search(r"[.!?]$", t) or len(t) <= 3 and m > 0) or m > .55 and longwords < 5


def _pieces(pages, items, scanned, listed=""):
    """The document as a list of parts in reading order."""
    out, refs = [], False
    for pg in pages:
        boxes = [i["box"] for i in items if i["page"] == pg.number]
        floats = [i for i in items if i["page"] == pg.number]
        groups = [] if scanned.get(pg.number) else _equations(pg, boxes, refs)
        member = {id(b): g for g in groups for b in g}
        body = [b for b in pg.blocks if b.kind == "body" and id(b) not in member]
        eq: list = []

        def flush():
            if not eq:
                return
            num = next((EQNUM.match(a.text.strip().split(" ")[-1]) for b in eq for a in b.lines if EQNUM.match(a.text.strip().split(" ")[-1])), None)
            words = [w for b in eq for a in b.lines for w in a.words if not EQNUM.match(w.text) or w.x0 < pg.width / 2]
            if words and (len(eq) > 1 or len(eq[0].text) > 2):
                box = [min(w.x0 for w in words) - 2, min(w.top for w in words) - 2, max(w.x1 for w in words) + 2, max(w.bottom for w in words) + 2]
                out.append({"k": "eq", "page": pg.number, "box": box, "num": num[1] if num else "", "text": " ".join(b.text for b in eq)})
            eq.clear()
        for b in pg.blocks:
            if any(_inside(b.box, x) for x in boxes):
                continue
            t = b.text.strip()
            if not t:
                continue
            if REFERENCES.match(t):
                flush()
                refs = True
                continue
            if refs:
                if b.kind == "heading" and (APPENDIX.match(t) or NUMBERED.match(t)) and len(t) < 120:
                    refs = False
                elif not listed or _flat(t)[:36] in listed or len(_flat(t)) < 12:
                    continue
            if b.kind == "caption":
                flush()
                for f in [f for f in floats if f["caption"] == t][:1]:
                    out.append({"k": "float", "item": f, "page": pg.number})
                    floats.remove(f)
                if not any(i["caption"] == t for i in items):
                    out.append({"k": "par", "lines": b.lines, "page": pg.number, "text": t, "note": False})
                continue
            if b.kind == "heading" and len(re.sub(r"[^A-Za-zÀ-ÿ]", "", t)) >= 3 and _share(b.lines, "c") < .5:
                flush()
                out.append({"k": "head", "text": t, "page": pg.number, "size": b.size, "lines": b.lines, "bold": b.bold})
                continue
            p = out[-1] if out else None
            goes_on = p and p["k"] == "code" and p["page"] == pg.number and b.top - p["bottom"] < 2.5 * b.size and b.bottom > p["top"] - 2
            c = _share(b.lines, "c")
            signs = len(re.findall(r"[{}();=<>\[\]+*/#]", t)) / len(t)
            if not EQNUM.match(t) and re.search(r"[^\W\d_]{2}", t) and (c > .7 and (len(b.lines) > 1 or len(t) > 12) or c > .35 and signs > .06) or goes_on and (c > .5 or re.fullmatch(r"[\s{}()\[\];,]+", t)):
                flush()
                words = [(w.x0, w.x1, a.top, w.text) for a in b.lines for w in a.words]
                if goes_on:
                    p["words"] += words
                    p["bottom"], p["top"] = max(p["bottom"], b.bottom), min(p["top"], b.top)
                else:
                    out.append({"k": "code", "words": words, "page": pg.number, "top": b.top, "bottom": b.bottom, "size": b.size})
                for w in words:
                    member.pop(id(b), None)
                continue
            if id(b) in member:
                g = member[id(b)]
                if g and g[0] is not None:
                    eq.extend(g)
                    flush()
                    g[:] = [None]
                continue
            if len(t) <= 12 and b.kind == "text" and not re.search(r"[^\W\d_]{4,}", t) and any(x.top - 4 < (b.top + b.bottom) / 2 < x.bottom + 4 and b.x1 > x.x0 - 4 and b.x0 < x.x1 + 4 for x in body):
                out.append({"k": "bit", "text": t, "page": pg.number})      # part of a fraction inside a sentence
                continue
            flush()
            if re.fullmatch(r"\d{1,4}", t) and not any(x.top > b.bottom for x in pg.blocks):       # page number
                continue
            split = _items(b.lines)
            if len(split) > 1:
                out += [{"k": "par", "lines": x, "page": pg.number, "text": join_lines(a.text for a in x), "note": False, "size": b.size} for x in split]
                continue
            note = b.size < .9 * pg.base and b.top > .6 * pg.height and bool(re.match(r"\W*(?:\d{1,2}|[*†‡∗])\s?[^\W\d_]", t))
            out.append({"k": "par", "lines": b.lines, "page": pg.number, "text": t, "note": note, "size": b.size})
        flush()
        out += [{"k": "float", "item": f, "page": pg.number} for f in floats]
    return out


def _items(lines):
    """Cut a paragraph into its list items: the same bullet, or numbers that follow each other."""
    cuts, last = [], None
    for n, a in enumerate(lines):
        if m := BULLET.match(a.text):
            sign = m[1]
        elif m := ITEM.match(a.text):
            sign = re.sub(r"\w+", "1", m[1])
        else:
            continue
        if last in (None, sign) and (n == 0 or a.x0 <= min(x.x0 for x in lines) + 3 * a.size):
            cuts.append(n)
            last = sign
    if not cuts or len(cuts) == 1 and cuts[0]:
        return [lines]
    cuts = ([0] if cuts[0] else []) + cuts
    return [lines[a:b] for a, b in zip(cuts, cuts[1:] + [len(lines)])]


def _equations(pg, boxes, refs):
    """Groups of blocks that form one displayed equation."""
    free = [b for b in pg.blocks if b.kind in ("text", "body") and b.text.strip() and not any(_inside(b.box, x) for x in boxes)]
    seeds = [b for b in free if _is_equation(b, pg, pg.base) and (_share(b.lines, "c") < .3 or EQNUM.match(b.text.strip()))]
    body = [b for b in pg.blocks if b.kind in ("body", "heading", "caption") and not any(b is x for x in seeds)]

    def side(b):
        return any(x.top - 2 < (b.top + b.bottom) / 2 < x.bottom + 2 and b.x1 > x.x0 - 3 and b.x0 < x.x1 + 3 for x in body)
    seeds = [b for b in seeds if not side(b)]
    small = [b for b in free if len(b.text) <= 24 and not any(b is x for x in seeds) and b.kind != "body" and not side(b)]
    groups = [[b] for b in seeds]

    def box(g):
        return min(b.x0 for b in g), min(b.top for b in g), max(b.x1 for b in g), max(b.bottom for b in g)

    def near(a, b, gap):
        same = not pg.gutter or a[2] < pg.gutter + 6 and b[2] < pg.gutter + 6 or a[0] > pg.gutter - 6 and b[0] > pg.gutter - 6 or a[0] < pg.gutter - 6 and a[2] > pg.gutter + 6 or b[0] < pg.gutter - 6 and b[2] > pg.gutter + 6
        return same and min(a[3], b[3]) - max(a[1], b[1]) > -gap
    moved = True
    while moved:
        moved = False
        for g in groups:
            for b in small[:]:
                if near(box(g), b.box, 1.5) and b.x1 > box(g)[0] - 25 and b.x0 < box(g)[2] + 25:
                    g.append(b)
                    small.remove(b)
                    moved = True
        for n, g in enumerate(groups):
            for h in groups[n + 1:]:
                numbered = any(EQNUM.match(b.text.strip().split(" ")[-1]) for b in g) and any(EQNUM.match(b.text.strip().split(" ")[-1]) for b in h)
                if near(box(g), box(h), -1 if numbered else .55 * pg.base):
                    g += h
                    groups = [x for x in groups if x is not h]
                    moved = True
                    break
            if moved:
                break
    return [sorted(g, key=lambda b: (b.top, b.x0)) for g in groups if len(" ".join(b.text for b in g)) > 2 and not all(EQNUM.match(b.text.strip()) for b in g)]


def _level(text, outline, page):
    """Section level, 0 for a chapter, and the printed number."""
    m = re.match(r"^((?:\d+|[A-Z]|[IVX]+)(?:\.\d+)*)\.?\s+(?=\S)", text)
    num = m[1] if m and (NUMBERED.match(text) or "." in m[1]) else ""
    k = fold(re.sub(r"\W+", "", text[m.end():] if num else text))
    for s in outline:
        if abs(s["p"] - page) <= 1:
            t = re.sub(r"^(?:(?:chapter|chapitre)\s+)?(?:\d+|[A-Z])(?:\.\d+)*[.:]?\s+", "", s["t"], flags=re.I)
            if fold(re.sub(r"\W+", "", t)) == k and k:
                return s["d"], num
    return (num.count(".") if num else None), num


class Exporter:
    def __init__(self, pdf_path: Path, meta: dict, refs: list, folder: Path, picture_dir: Path, vector=True, log=lambda *_: None):
        self.src, self.meta, self.refs, self.dir, self.pics = Path(pdf_path), meta, refs, Path(folder), Path(picture_dir)
        self.vector, self.log, self.lost = vector, log, Counter()
        self.stats = {"equations": 0, "table_pictures": 0, "tables": 0, "figures": 0, "code": 0}
        self.kept: list[str] = []
        self.bits = 0
        self.codes: list[str] = []

    def run(self):
        for d in ("sections", "figures", "tables", "equations"):
            (self.dir / d).mkdir(parents=True, exist_ok=True)
        self.pdf = pdfium.PdfDocument(str(self.src))
        pages = []
        for i in range(len(self.pdf)):
            pages.append(read_page(self.pdf, i))
            if i % 10 == 9:
                self.log(f"Reading page {i + 1} of {len(self.pdf)}")
        if is_rtl(" ".join(a.text for p in pages[:3] for a in p.lines)):
            raise ValueError("Arabic documents cannot be exported to LaTeX yet. You can still open the PDF or copy the text from the page.")
        build_blocks(pages)
        self.printed = [" ".join(join_lines(a.text for a in b.lines) for b in pg.blocks if not any(_inside(b.box, i["box"]) for i in self.meta["items"] if i["page"] == pg.number)) for pg in pages]
        self.scanned = {n + 1 if 0 in self.meta["scanned"] else n: True for n in self.meta["scanned"]}
        self.items = self.meta["items"]
        parts = _pieces(pages, self.items, self.scanned, _flat(" ".join(r["n"] + r["x"] for r in self.refs)))
        self.formulas = " ".join(p["text"] for p in parts if p["k"] == "eq")
        parts = self._front(parts)
        self.total = sum(len(re.findall(r"[^\W\d_]{3,}", p["text"])) for p in parts if p["k"] in ("par", "head"))
        rtl = sum(len(RTL.findall(p["text"])) for p in parts if "text" in p)
        if rtl > .2 * sum(len(p["text"]) for p in parts if "text" in p):
            raise ValueError("This document is mostly in a right-to-left script. The LaTeX export only handles left-to-right text for now.")
        self.numbers = {r["n"] for r in self.refs if r["n"].isdigit()}
        self.labels = {}
        for i in self.items:
            self.labels.setdefault((i["kind"], i["num"]), f"{'fig' if i['kind'] == 'figure' else 'tab'}:{re.sub(r'[^A-Za-z0-9]', '-', i['num'])}")
        self._write(parts)
        self.pdf.close()
        if hasattr(self, "pike"):
            self.pike.close()

    def _front(self, parts):
        """Leave out the title page of a paper; the title, authors and abstract come from the library."""
        self.front = []
        m, first = self.meta, [p for p in parts if p["page"] == 1 or p["page"] == 2]
        title, abstract = _flat(m["title"]), _flat(m["abstract"])
        paper = m["kind"] == "Research paper" and len(abstract) > 80
        cut = 0
        if paper:
            hits = [n for n, p in enumerate(parts) if p["page"] <= 3 and p["k"] == "par" and len(_flat(p["text"])) > 30 and (_flat(p["text"])[8:60] in abstract or abstract[8:60] in _flat(p["text"]))]
            if hits:
                cut = hits[-1] + 1
                run = [n for n in hits if all(q in hits or parts[q]["k"] != "par" or len(parts[q]["text"]) < 200 for q in range(hits[0], n))]
                intro = next((n for n, p in enumerate(parts) if n > hits[0] and p["k"] == "head" and re.match(r"(?:(?:1|I)[.)]?\s|introduction\b)", p["text"].strip(), re.I)), len(parts))
                cut = max(n for n in run if n < intro) + 1      # a later paragraph may begin with a sentence of the abstract
        if cut:
            for p in parts[:cut]:
                if p["k"] == "par" and _flat(p["text"])[8:60] not in abstract and _flat(p["text"]) not in title:
                    self.front.append(p["text"])
            self.has_abstract = True
            return [p for p in parts[:cut] if p["k"] == "float"] + parts[cut:]
        self.has_abstract = False
        gone = []
        for p in first:
            f = _flat(p.get("text", ""))
            if f and len(f) > 5 and p["k"] in ("par", "head") and f in title:
                gone.append(id(p))
        return [p for p in parts if id(p) not in gone]

    # ------------------------------------------------------------ pictures

    def _picture(self, page, box, name, small=False):
        """Cut a part of the page. Drawings stay drawings, so they are sharp at any size."""
        if self.vector and not self.scanned.get(page) and self._cut_pdf(page, box, self.dir / f"{name}.pdf"):
            return f"{name}.pdf"
        p = self.pdf[page - 1]
        s = 4.0 if small else min(4.0, 2400 / max(1, box[2] - box[0]))
        im = p.render(scale=s).to_pil().convert("RGB").crop([int(v * s) for v in box])
        im.save(self.dir / f"{name}.png", optimize=False)
        return f"{name}.png"

    def _cut_pdf(self, page, box, target):
        import pikepdf
        if not hasattr(self, "pike"):
            try:
                self.pike = pikepdf.open(self.src)
            except Exception:
                self.vector = False
                return False
        p = self.pdf[page - 1]
        if p.get_rotation():
            return False
        l, b, r, t = p.get_bbox()
        try:
            with pikepdf.new() as new:
                new.pages.append(self.pike.pages[page - 1])
                q = new.pages[0]
                rect = pikepdf.Array([round(l + box[0], 2), round(t - box[3], 2), round(l + box[2], 2), round(t - box[1], 2)])
                for k in ("/CropBox", "/TrimBox", "/BleedBox", "/ArtBox", "/Annots", "/AA", "/StructParents", "/B", "/Metadata"):
                    if k in q.obj:
                        del q.obj[k]
                q.obj.MediaBox = rect
                new.save(target, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate, linearize=False)
            if target.stat().st_size > 6_000_000:   # the page carries something very large
                target.unlink()
                return False
            return True
        except Exception:
            target.unlink(missing_ok=True)
            return False

    # ------------------------------------------------------------ text

    def _links(self, tex, text=""):
        def cite(m):
            nums = []
            for part in re.split(r"[,;]", m[1]):
                a = [int(x) for x in re.findall(r"\d+", part)]
                nums += range(a[0], a[1] + 1) if len(a) == 2 and a[0] < a[1] < a[0] + 40 else a
            return "\\cite{" + ",".join(f"r{n}" for n in nums) + "}" if nums and all(str(n) in self.numbers for n in nums) else m[0]
        if self.numbers:                        # never inside a formula
            tex = "".join(x if x.startswith("$") else re.sub(r"\[(\d{1,3}(?:\s*(?:,|;|--|-)\s*\d{1,3})*)\]", cite, x) for x in re.split(r"(\$[^$]*\$)", tex))

        def ref(m):
            kind = "figure" if m[1].lower().startswith("fig") else "table"
            lab = self.labels.get((kind, m[2]))
            return f"{m[1]}~\\ref{{{lab}}}" if lab else m[0]
        return FLOATREF.sub(ref, tex)

    def _text(self, lines):
        raw = join_lines(a.text for a in lines)
        t = urls(rich(lines, self.lost), raw)
        return self._links(t)

    def _write(self, parts):
        m = self.meta
        outline = [s for s in m["sections"] if s.get("d") is not None]
        nums = [p for p in parts if p["k"] == "head"]
        book = m["kind"] == "Book" or len(outline) > 20 and len(m["pages"]) > 80
        names = ["chapter", "section", "subsection", "subsubsection", "paragraph"] if book else ["section", "subsection", "subsubsection", "paragraph", "subparagraph"]
        sizes = sorted({round(p["size"]) for p in nums if not _level(p["text"], outline, p["page"])[1]}, reverse=True)
        counters: dict = {}
        files, cur, appendix, listing = [["", []]], [], False, None
        pending: list = []                      # floats wait for the end of the paragraph

        def put(x):
            nonlocal listing
            if listing:
                files[-1][1].append(f"\\end{{{listing}}}\n")
                listing = None
            files[-1][1].append(x)

        def floats():
            while pending:
                put(self._float(pending.pop(0)))
        par, after_eq = None, False

        def close():
            nonlocal par, listing
            if par:
                lead = BULLET.match(par["text"]) or ITEM.match(par["text"]) if not par.get("plain") else None
                tex = self._text(par["lines"])
                self.kept.append(par["text"])
                if lead:
                    tex = re.sub(r"^\s*(?:\\textbullet\{\}|\\textperiodcentered\{\}|\$[^$]{1,18}\$|-{1,3}|\*|\[\?\]|\(?\w{1,4}[.)])\s*", "", tex, count=1)
                    env = "itemize" if BULLET.match(par["text"]) else "enumerate"
                    if listing != env:
                        if listing:
                            files[-1][1].append(f"\\end{{{listing}}}\n")
                        files[-1][1].append(f"\\begin{{{env}}}")
                        listing = env
                    mark = "" if env == "itemize" else f"[{esc(ITEM.match(par['text'])[1])}]"
                    files[-1][1].append(f"  \\item{mark} {'{}' if tex.startswith('[') and not mark else ''}{tex}")
                else:
                    put(("\\noindent " if par.get("goes_on") else "") + tex + "\n")
                if par.get("bits"):
                    put("% Small parts of a formula in this paragraph: " + " | ".join(t.encode("ascii", "replace").decode() for t in par["bits"]) + "\n")
                for n in par.get("notes", []):
                    self.kept.append(n["text"])
                    put("{\\footnotesize " + self._text(n["lines"]) + "\\par}\n")
                par = None
            floats()
        for p in parts:
            if p["k"] == "float":
                pending.append(p["item"])
                continue
            if p["k"] == "bit":
                self.bits += 1
                (par or p).setdefault("bits", []).append(p["text"])
                continue
            if p["k"] == "par":
                if p["note"] and par:
                    par.setdefault("notes", []).append(p)
                    continue
                start = BULLET.match(p["text"]) or ITEM.match(p["text"])
                if par and not start and not re.search(r"[.!?:;…]['”’)\]]*$", par["text"]) and re.match(r"[a-zà-ÿ(,;]|[-–]\s?[a-z]", p["text"]) and abs(p.get("size", 0) - par.get("size", 0)) < 1:
                    par["lines"] = par["lines"] + p["lines"]
                    par["text"] = join_lines([par["text"], p["text"]])
                    continue
                close()
                par = dict(p, plain=not start, goes_on=after_eq and bool(re.match(r"[a-zà-ÿ]", p["text"])))
                after_eq = False
                continue
            close()
            after_eq = p["k"] == "eq"
            if p["k"] == "eq":
                put(self._equation(p))
            elif p["k"] == "code":
                put(self._code(p))
            else:
                t = p["text"]
                if book and re.fullmatch(r"(?:chapter|chapitre|part|partie)\s+(?:\d+|[IVX]+|[A-Z])", t, re.I):
                    continue
                lev, num = _level(t, outline, p["page"])
                known = lev is not None
                if lev is None:
                    lev = (1 if book else 0) + min(2, sizes.index(round(p["size"])) if round(p["size"]) in sizes else 2)
                    if re.match(r"(abstract|résumé|acknowledge?ments?|remerciements|conclusions?|introduction|bibliograph|index|glossa|preface|préface)", t, re.I):
                        lev = 0
                lev = min(lev, 4)
                name = names[lev]
                body = t
                if num:
                    body = t[re.match(r"^\S+\s+", t).end():]
                tex = self._links(self._title(body, p["lines"], bool(num)))
                self.kept.append(t)
                files_new = lev == 0 and known or lev == 0 and not book
                cmd = ""
                if num and num[0].isalpha() and not re.match(r"[IVX]+$", num) and not appendix and lev == 0:
                    cmd, appendix, counters = "\\appendix\n", True, {}
                last = num.split(".")[-1] if num else ""
                if num and lev < 3:
                    want = int(last) if last.isdigit() else _roman(last) if re.fullmatch(r"[IVX]+", last) and not appendix else ord(last[0]) - 64
                    if counters.get(name, 0) + 1 != want:
                        cmd += f"\\setcounter{{{name}}}{{{want - 1}}}\n"
                    counters[name] = want
                    for q in names[lev + 1:]:
                        counters.pop(q, None)
                    cmd += f"\\{name}{{{tex}}}"
                elif lev >= 3:
                    cmd += f"\\{name}*{{{tex}}}" if not num else f"\\{name}{{{tex}}}"
                else:
                    cmd += f"\\{name}*{{{tex}}}" + (f"\n\\addcontentsline{{toc}}{{{name}}}{{{tex}}}" if known else "")
                if files_new:
                    if listing:
                        files[-1][1].append(f"\\end{{{listing}}}\n")
                        listing = None
                    files.append([body, []])
                put(cmd + "\n")
        close()
        if listing:
            files[-1][1].append(f"\\end{{{listing}}}\n")
        inputs = []
        for n, (title, body) in enumerate(f for f in files if f[1]):
            slug = re.sub(r"[^a-z0-9]+", "-", fold(title))[:40].strip("-") or "start"
            name = f"{n:02d}-{slug}"
            (self.dir / "sections" / f"{name}.tex").write_text("\n".join(body).strip() + "\n", encoding="utf-8", newline="\n")
            inputs.append(f"\\input{{sections/{name}}}")
        self._references()
        self._main(inputs, book)

    def _title(self, body, lines, cut):
        words = [w for a in lines for w in a.words]
        t = rich(lines, Counter()) if _share(lines, "m") > .02 and len(words) < 30 else ""
        if t and cut:
            t = re.sub(r"^\S+\s+", "", t) if not t.startswith("$") else ""
        if t and "$" in t:
            return re.sub(r"\$([^$]*)\$", lambda m: r"\texorpdfstring{$" + m[1] + "$}{" + re.sub(r"\\\w+\s?|[{}^_\\]", "", m[1]) + "}", re.sub(r"\\emph\{([^{}]*)\}", r"\1", t))
        return esc(body, self.lost)

    def _equation(self, p):
        self.stats["equations"] += 1
        own = next((i for i in self.meta.get("formulas") or [] if i["page"] == p["page"] and i["box"][0] < p["box"][2] and p["box"][0] < i["box"][2] and i["box"][1] < p["box"][3] and p["box"][1] < i["box"][3]), None)
        if own:                                 # read and checked on the workbench
            tag = f"\\tag{{{esc(p['num'])}}}" if p["num"] and "\\tag" not in own["latex"] else ""
            return f"\\begin{{equation*}}\n{own['latex'].strip()}{tag}\n\\end{{equation*}}\n"
        name = f"equations/equation-{self.stats['equations']}"
        pw, ph = self.meta["pages"][p["page"] - 1]
        b = p["box"]
        f = self._picture(p["page"], [max(0, b[0]), max(0, b[1]), min(pw, b[2]), min(ph, b[3])], name, True)
        w = f"{b[2] - b[0]:.0f}pt"
        pic = f"\\vcenter{{\\hbox{{\\includegraphics[width=\\smallerof{{{w}}}{{0.88\\linewidth}}]{{{f}}}}}}}"
        note = re.sub(r"\s+", " ", p["text"])[:300].encode("ascii", "replace").decode()
        body = f"\\begin{{equation*}}\n{pic}\\tag{{{esc(p['num'])}}}\n\\end{{equation*}}" if p["num"] else f"\\[\n{pic}\n\\]"
        return f"% Equation kept as a picture. Letters found in it: {note}\n{body}\n"

    def _code(self, p):
        self.stats["code"] += 1
        words, lines = sorted(p["words"], key=lambda w: (w[2], w[0])), []
        for w in words:
            if lines and abs(w[2] - lines[-1][0][2]) < .45 * p["size"]:
                lines[-1].append(w)
            else:
                lines.append([w])
        wide = sorted((w[1] - w[0]) / (len(w[3]) - .15) for w in words if len(w[3]) > 2) or [.5 * p["size"]]
        cw, left, rows, last = wide[len(wide) // 2], min(w[0] for w in words), [], None
        for line in lines:
            line.sort()
            if last is not None and line[0][2] - last > 2 * 1.2 * p["size"]:
                rows.append("")
            last, text, end = line[0][2], " " * min(60, round((line[0][0] - left) / cw)), None
            for x0, x1, _, t in line:
                if end is not None:
                    text += " " * max(0, min(40, round((x0 - end) / cw - .45)))
                text, end = text + t, x1
            rows.append(text)
        self.kept += rows
        self.codes += rows
        text = "\n".join(rows)
        text = "".join(c if " " <= c < "\x7f" or c == "\n" or c in OK else {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-", "→": "->", "…": "..."}.get(c, "?") for c in text)
        return "\\begin{lstlisting}\n" + text.replace("\\end{lstlisting}", "\\end {lstlisting}") + "\n\\end{lstlisting}\n"

    def _float(self, i):
        cap = re.sub(r"^\s*(?:fig(?:ure)?s?|tab(?:le|leau)?)\.?\s*" + re.escape(i["num"]) + r"\s*[:.|–—\-]?\s*", "", i["caption"], flags=re.I)
        lab = self.labels[(i["kind"], i["num"])]
        self.kept.append(i["caption"])
        n = i["file"].rsplit(".", 1)[0]
        cap = self._links(esc(cap, self.lost))
        wide = i["box"][2] - i["box"][0]
        size = f"[width=\\smallerof{{{wide:.0f}pt}}{{\\linewidth}},height=0.8\\textheight,keepaspectratio]"
        num = f"\\renewcommand{{\\the{i['kind']}}}{{{esc(i['num'])}}}\\addtocounter{{{i['kind']}}}{{-1}}"
        head = f"\\begin{{{i['kind']}}}[!htbp]\n\\centering{num}\n"
        end = f"\\label{{{lab}}}\n\\end{{{i['kind']}}}\n"
        if i["kind"] == "figure":
            self.stats["figures"] += 1
            return f"{head}\\includegraphics{size}{{{self._picture(i['page'], i['box'], 'figures/' + n)}}}\n\\caption{{{cap}}}{end}"
        self.stats["tables"] += 1
        f = self._picture(i["page"], i["box"], f"tables/{n}")
        pic = f"\\includegraphics{size}{{{f}}}"
        if not i.get("rows"):
            self.stats["table_pictures"] += 1
            return f"{head}\\caption{{{cap}}}\n{pic}\n{end}"
        (self.dir / "tables" / f"{n}.tex").write_text(self._tabular(i["rows"], i.get("spans") or [], i.get("head", 1)), encoding="utf-8", newline="\n")
        sure = (i.get("mine") or i.get("confidence", 0) >= .85) and max(len(r) for r in i["rows"]) <= 14
        if not sure:
            self.stats["table_pictures"] += 1
        cells = f"\\input{{tables/{n}}}"
        note = "" if sure else f"% The cells were also read: replace the next line by {cells} after checking them.\n"
        return f"{head}\\caption{{{cap}}}\n{note}" + (f"\\iftablepictures\n{pic}\n\\else\n{cells}\n\\fi\n" if sure else pic + "\n") + end

    def _cell(self, t):
        return esc(t, self.lost)

    def _tabular(self, rows, spans=(), head=1):
        n = max(len(r) for r in rows)
        rows = [[self._cell(c) for c in r] + [""] * (n - len(r)) for r in rows]
        num = [sum(bool(re.fullmatch(r"[\d.,%±\-–$\\ ]*\d[\d.,%±\-–$\\ ]*", r[k])) for r in rows[head:]) > .6 * max(1, len(rows) - head) for k in range(n)]
        first = {(s[0], s[1]): s for s in spans if s[2] * s[3] > 1}
        under = {(r, c): s for s in first.values() for r in range(s[0], s[0] + s[2]) for c in range(s[1], s[1] + s[3]) if (r, c) != (s[0], s[1])}
        lines = []
        for r, row in enumerate(rows):
            cells, c = [], 0
            while c < n:
                t, wide = row[c], 1
                if (r, c) in first:
                    _, _, tall, wide = first[r, c]
                    t = f"\\multirow{{{tall}}}{{*}}{{{t}}}" if tall > 1 else t
                    t = f"\\multicolumn{{{wide}}}{{{'l' if wide == n else 'c'}}}{{{t}}}" if wide > 1 else t
                elif (r, c) in under and under[r, c][3] > 1:
                    wide = under[r, c][1] + under[r, c][3] - c
                    t = f"\\multicolumn{{{wide}}}{{c}}{{}}"
                cells.append(t)
                c += wide
            line = "  " + ("{}" if cells[0].startswith("[") else "") + " & ".join(cells) + r" \\"
            if r == head - 1 and len(rows) > head:
                line += "\n  \\midrule"
            elif r < head and (g := [s for s in first.values() if s[0] == r and 1 < s[3] < n and row[s[1]]]):
                line += "\n  " + " ".join(f"\\cmidrule(lr){{{s[1] + 1}-{s[1] + s[3]}}}" for s in sorted(g, key=lambda s: s[1]))
            lines.append(line)
        body = "\n".join(lines)
        return "% Read automatically from the PDF. Compare it with the picture of the same name.\n\\resizebox{\\ifdim\\width>\\linewidth\\linewidth\\else\\width\\fi}{!}{%\n" \
               f"\\begin{{tabular}}{{{''.join('r' if x and k else 'l' for k, x in enumerate(num))}}}\n  \\toprule\n{body}\n  \\bottomrule\n\\end{{tabular}}}}\n"

    # ------------------------------------------------------------ references and main file

    def _references(self):
        if not self.refs:
            return
        seen, rows, bib = set(), [], []
        for k, r in enumerate(self.refs, 1):
            key = f"r{r['n']}" if r["n"].isdigit() and r["n"] not in seen else f"e{k}"
            seen.add(r["n"])
            x = r["x"]
            t = urls(esc(x, self.lost), x)
            rows.append(f"\\bibitem{{{key}}} {t}\n")
            f = [("title", "{" + esc(r["t"]) + "}")] if r.get("t") else []
            f += [(n, esc(str(r[v]))) for n, v in (("author", "a"), ("year", "year"), ("doi", "doi"), ("eprint", "arxiv")) if r.get(v)]
            f.append(("note", esc(x)))
            bib.append(f"@misc{{{key},\n" + ",\n".join(f"  {a} = {{{b}}}" for a, b in f) + "\n}\n")
        width = "99" if len(rows) < 100 else "999"
        (self.dir / "references.tex").write_text(f"\\begin{{thebibliography}}{{{width}}}\n\\sloppy\n\n" + "\n".join(rows) + "\n\\end{thebibliography}\n", encoding="utf-8", newline="\n")
        (self.dir / "references.bib").write_text("% Read automatically: only the first author is filled in. The note holds the printed text.\n\n" + "\n".join(bib), encoding="utf-8", newline="\n")

    def _main(self, inputs, book):
        m = self.meta
        fr = len(re.findall(r"\b(?:le|les|des|une|dans|pour|est)\b", " ".join(self.kept)[:20000])) > len(re.findall(r"\b(?:the|and|of|is|for|with)\b", " ".join(self.kept)[:20000]))
        w, h = m["pages"][0]
        slide = w > h * 1.15
        out = [f"% {m['file']}", "% Made with Papershelf from the PDF. Read report.txt first.",
               f"\\documentclass[{'11pt,a4paper'}]{{{'report' if book else 'article'}}}", "\\usepackage[T1]{fontenc}", "\\usepackage[utf8]{inputenc}", "\\usepackage{lmodern,textcomp}",
               f"\\usepackage[{'french' if fr else 'english'}]{{babel}}", "\\usepackage[margin=2.4cm]{geometry}", "\\setlength{\\abovecaptionskip}{6pt}\\setlength{\\belowcaptionskip}{6pt}", "\\usepackage{amsmath,amssymb,graphicx,booktabs,multirow,calc,listings,microtype}", "\\usepackage{cite}",
               "\\usepackage[hidelinks,breaklinks]{hyperref}", "\\emergencystretch=2em", "\\graphicspath{{./}}",
               "\\lstset{basicstyle=\\ttfamily\\small,breaklines=true,columns=fullflexible,keepspaces=true,extendedchars=true,literate="
               + "".join(f"{{{c}}}{{{{{_plain(c)}}}}}1 " for c in sorted({c for f in self.kept for c in f if c in OK and c in "".join(self.codes)})).strip() + "}",
               "\\newcommand{\\smallerof}[2]{\\dimexpr\\ifdim\\dimexpr#1\\relax<\\dimexpr#2\\relax #1\\else#2\\fi\\relax}",
               "\\newif\\iftablepictures", "\\tablepicturesfalse % write \\tablepicturestrue to show every table as the original picture",
               *(["\\setlength{\\parindent}{0pt}\\setlength{\\parskip}{5pt}"] if slide else []), "",
               f"\\title{{{esc(m['title'], self.lost)}}}", "\\author{" + " \\and ".join(esc(a, self.lost) for a in m["authors"]) + "}", f"\\date{{{(m.get('year') or '') if self.has_abstract else ''}}}", "", "\\begin{document}", "\\maketitle", ""]
        if self.front:
            out += ["% Other text of the first page:"] + ["%   " + re.sub(r"\s+", " ", t) for t in self.front] + [""]
        if self.has_abstract:
            self.kept.append(m["abstract"])
            out += ["\\begin{abstract}", self._links(esc(m["abstract"], self.lost)), "\\end{abstract}", ""]
        if book:
            out += ["\\tableofcontents", ""]
        out += inputs + ([] if not self.refs else ["", "\\input{references}"]) + ["", "\\end{document}", ""]
        (self.dir / "main.tex").write_text("\n".join(out), encoding="utf-8", newline="\n")


def _plain(c):
    """An accented letter as a LaTeX command, which program listings need."""
    d = unicodedata.normalize("NFD", c)
    cmd = {"\u0301": "'", "\u0300": "`", "\u0302": "^", "\u0308": '"', "\u0303": "~", "\u030c": "v", "\u0327": "c", "\u030a": "r", "\u0306": "u", "\u0304": "=", "\u0328": "k", "\u030b": "H", "\u0307": "."}.get(d[1:])
    return f"\\{cmd}{{{d[0]}}}" if cmd else {"ß": "\\ss{}", "œ": "\\oe{}", "Œ": "\\OE{}", "æ": "\\ae{}", "Æ": "\\AE{}", "ø": "\\o{}", "Ø": "\\O{}", "ł": "\\l{}", "Ł": "\\L{}"}.get(c, "?")


def _flat(t):
    return re.sub(r"[^a-z0-9]", "", fold(t or ""))


def _roman(s):
    v = {"I": 1, "V": 5, "X": 10}
    return sum(-v[a] if v[a] < v.get(b, 0) else v[a] for a, b in zip(s, s[1:] + " "))


# -------------------------------------------------------------------- compile and compare

def engine():
    return next((e for e in ("pdflatex", "tectonic") if shutil.which(e)), None)


def compile_tex(folder: Path, runs=2, limit=240):
    """Returns (pages, first error message or '')."""
    e = engine()
    cmd = ["tectonic", "--untrusted", "main.tex"] if e == "tectonic" else ["pdflatex", "-interaction=nonstopmode", "-no-shell-escape", "-file-line-error", "main.tex"]
    log = ""
    for _ in range(1 if e == "tectonic" else runs):
        try:
            r = subprocess.run(cmd, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=limit)
        except subprocess.TimeoutExpired:
            return 0, "LaTeX did not finish in time."
        log = r.stdout.decode("utf-8", "replace")
    err = re.search(r"^(?:\./)?[^\s:]+\.\w+:\d+: .*(?:\n.*)?|^! .*(?:\n.*)?", log, re.M)
    if not (folder / "main.pdf").exists():
        return 0, (err[0] if err else log[-300:]).strip()
    with pdfium.PdfDocument(str(folder / "main.pdf")) as d:
        return len(d), err[0].strip() if err else ""


def _words(text):
    return Counter(w for w in re.findall(r"[a-z]{3,}", fold(text)))


def compared(folder: Path, x: Exporter) -> tuple[float, list]:
    """Share of the words printed in the original that are also printed in the result.

    Left out: words inside figures, tables and equations, which stay pictures, and the lines above the abstract.
    """
    want = _words(" ".join(x.printed))
    want.subtract(_words(x.formulas + " " + " ".join(x.front)))
    want = +want
    total = sum(want.values())

    def against(have):
        lost = Counter({w: n - have[w] for w, n in want.items() if n > have[w]})
        return (1 - sum(lost.values()) / total if total else 1.0), [w for w, _ in lost.most_common(12)]
    tex = " ".join(f.read_text(encoding="utf-8") for f in [folder / "main.tex", *sorted((folder / "sections").glob("*.tex")), *folder.glob("references.tex")])
    source = against(_words(re.sub(r"\\[a-zA-Z]+\*?", " ", re.sub(r"\\(?:emph|texttt)\{", "", tex))))
    if not (folder / "main.pdf").exists():
        return source
    with pdfium.PdfDocument(str(folder / "main.pdf")) as d:
        got = []
        for i in range(len(d)):
            tp = d[i].get_textpage()
            got.append(tp.get_text_bounded().replace("\ufffe", "").replace("\u0002", "").replace("-\r\n", "").replace("\ufb01", "fi").replace("\ufb02", "fl"))
            tp.close()
    printed = against(_words(" ".join(got)))
    return source if printed[0] - source[0] > .15 else printed      # a cut figure keeps the hidden words of its whole page, which must not count


def export_latex(pdf_path: Path, meta: dict, refs: list, target: Path, log=lambda *_: None) -> dict:
    """Write target (a zip) and return a short report."""
    name = re.sub(r"[^a-z0-9]+", "-", fold(meta["title"]))[:50].strip("-") or "document"
    with tempfile.TemporaryDirectory(prefix="papershelf-") as tmp:
        info = {}
        for vector in (True, False):
            folder = Path(tmp) / ("a" if vector else "b") / name
            folder.mkdir(parents=True)
            x = Exporter(pdf_path, meta, refs, folder, Path(tmp), vector, log)
            x.run()
            pages, error = 0, ""
            if engine():
                log("Compiling")
                pages, error = compile_tex(folder)
                if not pages and vector:        # some PDF pictures cannot be included: use images instead
                    continue
            break
        log("Comparing with the original")
        share, missing = compared(folder, x)
        info = {**x.stats, "bits": x.bits, "pages": pages, "original_pages": len(meta["pages"]), "error": error, "words": round(share, 4), "missing": missing,
                "compiled": bool(pages), "engine": engine() or "", "lost": sum(x.lost.values()), "references": len(refs), "name": name}
        (folder / "report.txt").write_text(report(info, meta, x), encoding="utf-8", newline="\n")
        for f in folder.iterdir():
            if f.suffix in (".aux", ".log", ".out", ".toc", ".lof", ".lot"):
                f.unlink()
        for d in ("figures", "tables", "equations"):
            if not any((folder / d).iterdir()):
                (folder / d).rmdir()
        part = target.with_suffix(".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    z.write(f, f"{name}/{f.relative_to(folder).as_posix()}")
        part.replace(target)
    return info


def report(i, meta, x):
    lines = [meta["title"], "", "What is in this folder", "  main.tex           the document; it loads the files in sections/",
             "  sections/          one file for each main section", "  figures/, tables/, equations/   cut from the PDF" if i["figures"] + i["tables"] + i["equations"] else "",
             "  references.tex     the printed references; references.bib is a rough BibTeX version" if i["references"] else "", "", "Check"]
    if i["compiled"]:
        lines.append(f"  Compiled with {i['engine']}: {i['pages']} pages, the original has {i['original_pages']}." + (f"\n  LaTeX reported a problem: {i['error']}" if i["error"] else ""))
        lines.append(f"  {i['words']:.1%} of the words read from the PDF are printed in the result.")
    elif i["engine"]:
        lines.append(f"  It could not be compiled: {i['error']}")
    else:
        lines.append("  Not compiled, because LaTeX is not installed on this computer. You can upload the zip to Overleaf (New project, Upload project).")
        lines.append(f"  {i['words']:.1%} of the words read from the PDF are in the files.")
    lines += ["", "Look at these yourself"]
    if i["equations"]:
        lines.append(f"  {i['equations']} displayed equation(s) are pictures. Each one has the letters found in it as a comment.")
    if i["table_pictures"]:
        lines.append(f"  {i['table_pictures']} of {i['tables']} table(s) are pictures, because their cells could not be read safely.")
    if i["tables"] - i["table_pictures"]:
        lines.append(f"  {i['tables'] - i['table_pictures']} table(s) were rebuilt. Compare them with the pictures in tables/, above all merged cells.")
    if i["bits"]:
        lines.append(f"  {i['bits']} small part(s) of formulas inside sentences, such as fractions, were left out. They are written as comments beside the paragraph.")
    if i["lost"]:
        lines.append(f"  {i['lost']} unusual character(s) could not be written and are shown as [?].")
    lines.append("  Formulas inside sentences, italics and list numbers are read from the position of the letters and can be wrong.")
    return "\n".join(v for v in lines if v is not None) + "\n"
