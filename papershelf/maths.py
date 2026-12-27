"""Formulas carried from one format to another: LaTeX, Word (OMML) and web pages (MathML).

A formula becomes a small tree. What the tree cannot hold raises Unknown, and the caller keeps the LaTeX text or the picture.
"""
from __future__ import annotations

import re
import unicodedata
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape


class Unknown(ValueError):
    pass


LETTERS = dict(zip("alpha beta gamma delta varepsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega epsilon vartheta phi varrho varsigma varpi "
                   "infty partial nabla ell hbar Re Im aleph emptyset varnothing imath jmath top bot angle triangle square blacksquare checkmark dagger ddagger prime complement".split(),
                   "αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΥΦΨΩϵϑϕϱςϖ∞∂∇ℓℏℜℑℵ∅∅ıȷ⊤⊥∠△□■✓†‡′∁"))
SIGNS = dict(zip("pm mp times div cdot ast leq le leqslant geq ge geqslant neq ne approx equiv sim simeq cong propto in notin ni subset subseteq supset supseteq cup cap forall exists nexists neg lnot wedge land vee lor oplus otimes "
                 "rightarrow to leftarrow gets leftrightarrow Rightarrow implies Leftarrow Leftrightarrow iff mapsto uparrow downarrow parallel mid nmid setminus circ bullet star perp ll gg preceq succeq prec succ triangleq models vdash therefore because "
                 "ldots dots cdots vdots ddots odot rtimes ltimes wr lesssim gtrsim longrightarrow longleftarrow Longrightarrow hookrightarrow colon backslash dotsc dotsb".split(),
                 "±∓×÷⋅∗≤≤⩽≥≥⩾≠≠≈≡∼≃≅∝∈∉∋⊂⊆⊃⊇∪∩∀∃∄¬¬∧∧∨∨⊕⊗→→←←↔⇒⇒⇐⇔⇔↦↑↓∥∣∤∖∘•⋆⊥≪≫⪯⪰≺≻≜⊨⊢∴∵……⋯⋮⋱⊙⋊⋉≀≲≳⟶⟵⟹↪:\\……"))
BIG = dict(zip("sum prod int iint iiint oint bigcup bigcap bigoplus bigotimes coprod bigvee bigwedge".split(), "∑∏∫∬∭∮⋃⋂⨁⨂∐⋁⋀"))
NAMES = set("sin cos tan cot sec csc sinh cosh tanh arcsin arccos arctan log ln lg exp lim limsup liminf max min sup inf arg det dim ker deg gcd Pr hom mod argmax argmin softmax rank tr sgn".split())
UNDER = {"lim", "max", "min", "sup", "inf", "limsup", "liminf", "argmax", "argmin", "det", "Pr", "gcd"}
ACCENTS = {"hat": "\u0302", "widehat": "\u0302", "tilde": "\u0303", "widetilde": "\u0303", "bar": "\u0305", "overline": "\u0305", "vec": "\u20d7", "overrightarrow": "\u20d7", "dot": "\u0307", "ddot": "\u0308", "check": "\u030c", "breve": "\u0306", "acute": "\u0301", "grave": "\u0300", "mathring": "\u030a", "underline": "\u0332"}
SPACED = {"\u0302": "^", "\u0303": "~", "\u0305": "¯", "\u20d7": "→", "\u0307": "˙", "\u0308": "¨", "\u030c": "ˇ", "\u0306": "˘", "\u0301": "´", "\u0300": "`", "\u030a": "˚", "\u0332": "_"}
FENCE = {"(": "(", ")": ")", "[": "[", "]": "]", "\\{": "{", "\\}": "}", "|": "|", "\\|": "‖", "\\langle": "⟨", "\\rangle": "⟩", "\\lfloor": "⌊", "\\rfloor": "⌋", "\\lceil": "⌈", "\\rceil": "⌉", "\\vert": "|", "\\Vert": "‖", "\\lvert": "|", "\\rvert": "|", "\\lVert": "‖", "\\rVert": "‖", "\\lbrace": "{", "\\rbrace": "}", "\\lbrack": "[", "\\rbrack": "]", ".": "", "/": "/", "<": "⟨", ">": "⟩"}
STYLES = {"mathbf": "b", "boldsymbol": "bi", "bm": "bi", "mathrm": "p", "mathsf": "p", "mathtt": "p", "mathit": "i", "mathcal": "scr", "mathscr": "scr", "mathfrak": "frak", "mathbb": "bb", "operatorname": "p", "operatorname*": "p", "rm": "p", "bf": "b", "mathnormal": "i"}
MATRIX = {"matrix": ("", ""), "pmatrix": ("(", ")"), "bmatrix": ("[", "]"), "Bmatrix": ("{", "}"), "vmatrix": ("|", "|"), "Vmatrix": ("‖", "‖"), "smallmatrix": ("", ""), "cases": ("{", ""), "array": ("", "")}
ROWS = {"aligned", "align", "align*", "split", "gathered", "gather", "gather*", "eqnarray", "eqnarray*", "multline", "multline*", "alignedat"}
TOKEN = re.compile(r"\\[a-zA-Z]+\*?|\\.|\s+|\d+(?:[.,]\d+)?|.", re.S)
IGNORE = set("displaystyle textstyle scriptstyle scriptscriptstyle limits nolimits nonumber notag allowbreak quad qquad noindent strut mathstrut relax".split())


class _Reader:
    def __init__(self, tex: str):
        tex = re.sub(r"(?<!\\)%.*", "", tex)
        self.t = [x for x in TOKEN.findall(tex) if not x.isspace()] if "\\text" not in tex and "\\mbox" not in tex else TOKEN.findall(tex)
        self.k, self.deep = 0, 0

    def peek(self):
        while self.k < len(self.t) and self.t[self.k].isspace():
            self.k += 1
        return self.t[self.k] if self.k < len(self.t) else ""

    def take(self):
        x = self.peek()
        self.k += 1
        return x

    def raw(self) -> str:
        """The inside of { } as it is written."""
        if self.take() != "{":
            raise Unknown("a group is missing")
        d, out = 1, []
        while self.k < len(self.t):
            x = self.t[self.k]
            self.k += 1
            d += (x == "{") - (x == "}")
            if not d:
                return "".join(out)
            out.append(x)
        raise Unknown("a group is not closed")

    def row(self, *ends):
        self.deep += 1
        if self.deep > 60:
            raise Unknown("too deep")
        out = []
        while (x := self.peek()) and x not in ends:
            n = self.item(out)
            if n is not None:
                out.append(n)
        self.deep -= 1
        return out[0] if len(out) == 1 else ("row", out)

    def group(self):
        if self.peek() == "{":
            self.k += 1
            r = self.row("}")
            if self.take() != "}":
                raise Unknown("a group is not closed")
            return r
        n = self.atom(self.take())
        return n if n is not None else ("row", [])

    def item(self, before):
        x = self.take()
        if x in ("^", "_", "'"):
            base = before.pop() if before else ("row", [])
            low = up = None
            while x in ("^", "_", "'"):
                if x == "'":
                    n = 1
                    while self.peek() == "'":
                        self.k += 1
                        n += 1
                    v = ("o", "′" * n)
                    up = ("row", [up, v]) if up else v
                elif x == "^":
                    v = self.group()
                    up = ("row", [up, v]) if up else v
                else:
                    low = self.group()
                if self.peek() not in ("^", "_", "'"):
                    break
                x = self.take()
            return ("script", base, low, up)
        return self.atom(x)

    def atom(self, x):
        if not x:
            raise Unknown("it ends too early")
        if x == "{":
            self.k -= 1
            return self.group()
        if x == "}":
            raise Unknown("a bracket too many")
        if x[0].isdigit():
            return ("n", x)
        if x == "~":
            return ("t", " ")
        if len(x) == 1:
            return ("i", x) if x.isalpha() else ("o", "−" if x == "-" else x)
        c = x[1:]
        if c in ("{", "}", "|", "%", "&", "#", "_", "$"):
            return ("o", FENCE.get(x, c))
        if c in (",", ";", ":", "!", " ", "\\", "/", ">"):
            return ("t", " ") if c in " ;:,>" else None
        if c in LETTERS:
            return ("i", LETTERS[c])
        if c in SIGNS:
            return ("o", SIGNS[c])
        if c in BIG:
            while self.peek() in ("\\limits", "\\nolimits"):
                self.k += 1
            return ("big", BIG[c])
        if c in NAMES:
            return ("f", c)
        if c in ("quad", "qquad"):
            return ("t", "  ")
        if c in IGNORE:
            return None
        if x in FENCE:
            return ("o", FENCE[x])
        if c in ("frac", "dfrac", "tfrac", "cfrac"):
            return ("frac", self.group(), self.group())
        if c in ("binom", "dbinom", "tbinom"):
            return ("fence", "(", ")", ("frac0", self.group(), self.group()))
        if c == "sqrt":
            n = None
            if self.peek() == "[":
                self.k += 1
                n = self.row("]")
                self.take()
            return ("sqrt", self.group(), n)
        if c in ACCENTS:
            return ("accent", ACCENTS[c], self.group())
        if c in ("overbrace", "underbrace"):
            return ("brace", c == "overbrace", self.group())
        if c in ("overset", "stackrel"):
            a = self.group()
            return ("stack", self.group(), None, a)
        if c == "underset":
            a = self.group()
            return ("stack", self.group(), a, None)
        if c in ("text", "textrm", "textit", "textbf", "mbox", "textnormal", "textsf", "texttt", "hbox"):
            return ("t", re.sub(r"\\([%&#_$ ])", r"\1", self.raw().replace("``", "“").replace("''", "”")))
        if c in ("rm", "bf"):
            return ("style", STYLES[c], self.row("}"))
        if c in STYLES:
            return ("style", STYLES[c], self.group())
        if c in ("left", "bigl", "Bigl", "biggl", "Biggl", "big", "Big", "bigg", "Bigg", "bigr", "Bigr", "biggr", "Biggr", "bigm", "Bigm", "middle"):
            d = self.take()
            if d not in FENCE:
                raise Unknown(d)
            if c != "left":
                return ("o", FENCE[d]) if FENCE[d] else None
            r = self.row("\\right")
            if self.take() != "\\right":
                raise Unknown("a bracket is not closed")
            e = self.take()
            if e not in FENCE:
                raise Unknown(e)
            return ("fence", FENCE[d], FENCE[e], r)
        if c == "begin":
            return self.block(self.raw())
        if c in ("tag", "tag*", "label"):
            self.raw()
            return None
        if c in ("phantom", "hphantom", "vphantom", "hspace", "hspace*", "vspace"):
            self.raw()
            return ("t", " ")
        if c == "not":
            n = self.atom(self.take())
            return ("o", unicodedata.normalize("NFC", n[1] + "\u0338")) if n and n[0] == "o" else n
        if c in ("pmod", "bmod"):
            return ("row", [("t", " "), ("f", "mod"), ("t", " "), self.group()]) if c == "pmod" else ("f", "mod")
        raise Unknown(x)

    def block(self, name):
        if name not in MATRIX and name not in ROWS:
            raise Unknown(name)
        if name in ("array", "alignedat"):
            if self.peek() == "[":
                while self.take() != "]":
                    pass
            self.raw()
        rows, cells = [], []
        while True:
            cells.append(self.row("&", "\\\\", "\\end", "\\hline"))
            x = self.take()
            if x == "&":
                continue
            if x == "\\hline":
                cells.pop()
                continue
            rows.append(cells)
            cells = []
            if x == "\\\\" and self.peek() == "[":
                while self.take() != "]":
                    pass
            if x == "\\end":
                if self.raw() != name:
                    raise Unknown("the blocks are mixed")
                break
            if not x:
                raise Unknown("a block is not closed")
        rows = [r for r in rows if any(c != ("row", []) for c in r)]
        return ("rows", rows) if name in ROWS else ("matrix", *MATRIX[name], rows, name == "cases")


def tree(tex: str):
    tex = re.sub(r"^\s*(?:\$\$?|\\\[|\\\()|(?:\$\$?|\\\]|\\\))\s*$", "", tex.strip())
    r = _Reader(tex)
    if "\\\\" in r.t and "\\begin" not in r.t:       # lines without a block around them
        r = _Reader("\\begin{gathered}" + tex + "\\end{gathered}")
    out = r.row()
    if r.peek():
        raise Unknown(r.peek())
    return out


# ---------------------------------------------------------------- MathML, for web pages and e-books

VARIANT = {"b": "bold", "bi": "bold-italic", "p": "normal", "i": "italic", "scr": "script", "frak": "fraktur", "bb": "double-struck"}
_SPECIAL = {"bb": {"C": "ℂ", "H": "ℍ", "N": "ℕ", "P": "ℙ", "Q": "ℚ", "R": "ℝ", "Z": "ℤ"}, "scr": {"B": "ℬ", "E": "ℰ", "F": "ℱ", "H": "ℋ", "I": "ℐ", "L": "ℒ", "M": "ℳ", "R": "ℛ", "e": "ℯ", "g": "ℊ", "o": "ℴ"}, "frak": {"C": "ℭ", "H": "ℌ", "I": "ℑ", "R": "ℜ", "Z": "ℨ"}}
_BASE = {"b": (0x1D400, 0x1D41A, 0x1D7CE), "bi": (0x1D468, 0x1D482, 0), "scr": (0x1D49C, 0x1D4B6, 0), "frak": (0x1D504, 0x1D51E, 0), "bb": (0x1D538, 0x1D552, 0x1D7D8)}


def styled(t: str, s: str) -> str:
    """The letters of an alphabet of their own, such as ℝ."""
    if s not in _BASE:
        return t
    up, low, dig = _BASE[s]
    return "".join(_SPECIAL.get(s, {}).get(c) or (chr(up + ord(c) - 65) if "A" <= c <= "Z" else chr(low + ord(c) - 97) if "a" <= c <= "z" else chr(dig + ord(c) - 48) if dig and c.isdigit() and c.isascii() else c) for c in t)


def _plain(n) -> str | None:
    """The letters of a simple row."""
    if n[0] in ("i", "n", "o", "t", "f"):
        return n[1]
    if n[0] == "row":
        p = [_plain(x) for x in n[1]]
        return "".join(p) if None not in p else None
    return None


def _mo(t: str) -> str:
    return f'<mo fence="true">{escape(t)}</mo>' if t else ""


def _ml(n, s="") -> str:
    k = n[0]
    row = lambda x: _ml(x, s) if x[0] != "row" else f"<mrow>{''.join(_ml(y, s) for y in x[1])}</mrow>"
    if k == "row":
        return row(n)
    if k == "i":
        return f'<mi mathvariant="normal">{escape(n[1])}</mi>' if s == "p" else f"<mi>{escape(styled(n[1], s))}</mi>"
    if k == "n":
        return f"<mn>{styled(n[1], s)}</mn>"
    if k == "o":
        return f"<mo>{escape(n[1])}</mo>"
    if k == "big":
        return f'<mo largeop="true">{n[1]}</mo>'
    if k == "f":
        return f'<mi mathvariant="normal">{n[1]}</mi>'
    if k == "t":
        return '<mspace width="0.28em"/>' if n[1] == " " else '<mspace width="1em"/>' if not n[1].strip() else f"<mtext>{escape(n[1]).replace(' ', chr(160))}</mtext>"
    if k == "style":
        t = _plain(n[2])
        return f'<mi mathvariant="normal">{escape(t)}</mi>' if n[1] == "p" and t and len(t) > 1 else _ml(n[2], n[1])
    if k in ("frac", "frac0"):
        return ('<mfrac linethickness="0">' if k == "frac0" else "<mfrac>") + f"{row(n[1])}{row(n[2])}</mfrac>"
    if k == "sqrt":
        return f"<mroot>{row(n[1])}{row(n[2])}</mroot>" if n[2] else f"<msqrt>{row(n[1])}</msqrt>"
    if k == "script":
        _, b, low, up = n
        t = "munderover" if b[0] == "big" and b[1] not in "∫∬∭∮" or b[0] == "f" and b[1] in UNDER or b[0] == "brace" else "msubsup"
        t = {"munderover": ("munder", "mover"), "msubsup": ("msub", "msup")}[t][0 if low else 1] if not (low and up) else t
        return f"<{t}>{row(b)}{row(low) if low else ''}{row(up) if up else ''}</{t}>"
    if k == "stack":
        t = "munder" if n[2] else "mover"
        return f"<{t}>{row(n[1])}{row(n[2] or n[3])}</{t}>"
    if k == "accent":
        return f'<munder>{row(n[2])}<mo stretchy="true">_</mo></munder>' if n[1] == "\u0332" else f'<mover accent="true">{row(n[2])}<mo>{SPACED[n[1]]}</mo></mover>'
    if k == "brace":
        return f"<mover>{row(n[2])}<mo>⏞</mo></mover>" if n[1] else f"<munder>{row(n[2])}<mo>⏟</mo></munder>"
    if k == "fence":
        return f"<mrow>{_mo(n[1])}{row(n[3])}{_mo(n[2])}</mrow>"
    if k in ("matrix", "rows"):
        rows = n[3] if k == "matrix" else n[1]
        side = "left" if k == "matrix" and n[4] else "right left" if k == "rows" and max(len(r) for r in rows) > 1 else "center"
        t = f'<mtable columnalign="{side}"' + (' displaystyle="true">' if k == "rows" else ">") + "".join("<mtr>" + "".join(f"<mtd>{_ml(c, s)}</mtd>" for c in r) + "</mtr>" for r in rows) + "</mtable>"
        return t if k == "rows" else f"<mrow>{_mo(n[1])}{t}{_mo(n[2])}</mrow>"
    raise Unknown(k)


def mathml(tex: str, block=False) -> str:
    """The formula for a web page. The LaTeX stays inside, so that nothing is lost."""
    how = ' display="block"' if block else ""
    return f'<math xmlns="http://www.w3.org/1998/Math/MathML"{how}><semantics><mrow>{_ml(tree(tex))}</mrow><annotation encoding="application/x-tex">{escape(tex.strip())}</annotation></semantics></math>'


# ---------------------------------------------------------------- OMML, for Word and PowerPoint

M = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def _om(n, s="") -> str:
    k = n[0]
    e = lambda tag, x: f"<m:{tag}>{_om(x, s) if x is not None else ''}</m:{tag}>"

    def r(t, plain=False):
        look = {"b": '<m:rPr><m:sty m:val="b"/></m:rPr>', "bi": '<m:rPr><m:sty m:val="bi"/></m:rPr>', "p": '<m:rPr><m:sty m:val="p"/></m:rPr>', "scr": '<m:rPr><m:scr m:val="script"/><m:sty m:val="p"/></m:rPr>', "frak": '<m:rPr><m:scr m:val="fraktur"/><m:sty m:val="p"/></m:rPr>', "bb": '<m:rPr><m:scr m:val="double-struck"/><m:sty m:val="p"/></m:rPr>'}.get("p" if plain else s, "")
        return f'<m:r>{look}<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr><m:t xml:space="preserve">{escape(t)}</m:t></m:r>'
    if k == "row":
        out, i, xs = "", 0, n[1]
        while i < len(xs):                      # Word wants the inside of a sum in the sum itself
            x = xs[i]
            if x[0] == "script" and x[1][0] == "big" or x[0] == "big":
                sign, low, up = (x[1][1], x[2], x[3]) if x[0] == "script" else (x[1], None, None)
                rest = []
                while i + 1 < len(xs) and not (xs[i + 1][0] == "o" and xs[i + 1][1] in "=≤≥<>≈≡,;→⇒+−"):
                    rest.append(xs[i + 1])
                    i += 1
                hide = ("" if low else '<m:subHide m:val="1"/>') + ("" if up else '<m:supHide m:val="1"/>')
                place = "subSup" if sign in "∫∬∭∮" else "undOvr"
                out += f'<m:nary><m:naryPr><m:chr m:val="{sign}"/><m:limLoc m:val="{place}"/>{hide}</m:naryPr>' + e("sub", low) + e("sup", up) + e("e", ("row", rest)) + "</m:nary>"
            else:
                out += _om(x, s)
            i += 1
        return out
    if k in ("i", "n", "o"):
        return r(n[1])
    if k == "big" or k == "script" and n[1][0] == "big":
        return _om(("row", [n]), s)
    if k == "f":
        return r(n[1], True)
    if k == "t":
        return f'<m:r><m:rPr><m:nor/></m:rPr><w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr><m:t xml:space="preserve">{escape(n[1])}</m:t></m:r>'
    if k == "style":
        t = _plain(n[2])
        return r(t, True) if n[1] == "p" and t else _om(n[2], n[1])
    if k in ("frac", "frac0"):
        return "<m:f>" + ('<m:fPr><m:type m:val="noBar"/></m:fPr>' if k == "frac0" else "") + e("num", n[1]) + e("den", n[2]) + "</m:f>"
    if k == "sqrt":
        return "<m:rad>" + ("" if n[2] else '<m:radPr><m:degHide m:val="1"/></m:radPr>') + e("deg", n[2]) + e("e", n[1]) + "</m:rad>"
    if k == "script":
        _, b, low, up = n
        if b[0] == "f" and b[1] in UNDER and low and not up:
            return f"<m:limLow>{e('e', b)}{e('lim', low)}</m:limLow>"
        if b[0] == "brace":
            return f"<m:{'limUpp' if b[1] else 'limLow'}>{e('e', b)}{e('lim', up if b[1] else low)}</m:{'limUpp' if b[1] else 'limLow'}>"
        return f"<m:sSubSup>{e('e', b)}{e('sub', low)}{e('sup', up)}</m:sSubSup>" if low and up else f"<m:sSub>{e('e', b)}{e('sub', low)}</m:sSub>" if low else f"<m:sSup>{e('e', b)}{e('sup', up)}</m:sSup>"
    if k == "stack":
        t = "limLow" if n[2] else "limUpp"
        return f"<m:{t}>{e('e', n[1])}{e('lim', n[2] or n[3])}</m:{t}>"
    if k == "accent":
        if n[1] in ("\u0305", "\u0332"):
            side = "bot" if n[1] == "\u0332" else "top"
            return f'<m:bar><m:barPr><m:pos m:val="{side}"/></m:barPr>' + e("e", n[2]) + "</m:bar>"
        return f'<m:acc><m:accPr><m:chr m:val="{n[1]}"/></m:accPr>' + e("e", n[2]) + "</m:acc>"
    if k == "brace":
        sign, side, other = ("⏞", "top", "bot") if n[1] else ("⏟", "bot", "top")
        return f'<m:groupChr><m:groupChrPr><m:chr m:val="{sign}"/><m:pos m:val="{side}"/><m:vertJc m:val="{other}"/></m:groupChrPr>' + e("e", n[2]) + "</m:groupChr>"
    if k in ("fence", "matrix"):
        a, b = (f'<m:d><m:dPr><m:begChr m:val="{escape(n[1])}"/><m:endChr m:val="{escape(n[2])}"/></m:dPr>', "</m:d>") if n[1] or n[2] else ("", "")
        if k == "fence":
            return a + e("e", n[3]) + b if a else _om(n[3], s)
        w, side = max(len(x) for x in n[3]), "left" if n[4] else "center"
        t = f'<m:m><m:mPr><m:mcs><m:mc><m:mcPr><m:count m:val="{w}"/><m:mcJc m:val="{side}"/></m:mcPr></m:mc></m:mcs></m:mPr>' + "".join("<m:mr>" + "".join(e("e", c) for c in x + [("row", [])] * (w - len(x))) + "</m:mr>" for x in n[3]) + "</m:m>"
        return f"{a}<m:e>{t}</m:e>{b}" if a else t
    if k == "rows":
        return "<m:eqArr>" + "".join("<m:e>" + r("&", False).join(_om(c, s) for c in x) + "</m:e>" for x in n[1]) + "</m:eqArr>"
    raise Unknown(k)


def omml(tex: str) -> str:
    """The formula as an equation that can be edited in Word."""
    return f"<m:oMath>{_om(tree(tex))}</m:oMath>"


# ---------------------------------------------------------------- back to LaTeX

_BACK = {v: k for d in (SIGNS, BIG, LETTERS) for k, v in reversed(list(d.items()))} | {"−": "-", "∗": "*", "′": "'", ":": ":", "\\": "backslash", "…": "ldots", "⋅": "cdot", "·": "cdot", "≤": "leq", "≥": "geq", "≠": "neq", "∣": "mid", "→": "rightarrow", "⇒": "Rightarrow", "∅": "emptyset", "∥": "parallel", "‖": "|", "⟨": "langle", "⟩": "rangle", "⌊": "lfloor", "⌋": "rfloor", "⌈": "lceil", "⌉": "rceil"}
_ACC = {v: k for k, v in reversed(list(ACCENTS.items()))} | {"^": "hat", "ˆ": "hat", "~": "tilde", "˜": "tilde", "¯": "bar", "→": "vec", "˙": "dot", "¨": "ddot", "‾": "bar"}


def _tex(t: str) -> str:
    out = ""
    for c in unicodedata.normalize("NFKC", t) if any(ord(x) > 0x1D3FF for x in t) else t:
        v = _BACK.get(c)
        out += v if v in ("-", "*", "'", ":") else f"\\{v} " if v and v.isalpha() else "\\|" if v == "|" else "\\" + c if c in "{}%&#_$" else c
    return out


def _name(t: str, plain=False) -> str:
    w = t.strip()
    return f"\\{w} " if w in NAMES and w not in ("argmax", "argmin", "softmax", "mod", "rank", "tr", "sgn") else f"\\operatorname{{{w}}}" if re.fullmatch(r"[A-Za-z]{2,}", w) and plain else _tex(t)


def from_omml(el) -> str:
    """LaTeX for an equation of Word. el: the oMath element."""
    tag = el.tag.rpartition("}")[2]
    kids = [c for c in el if not c.tag.endswith("Pr")]
    get = lambda n: next((c for c in el if c.tag == f"{{{M}}}{n}"), None)
    of = lambda n: "".join(from_omml(c) for c in x) if (x := get(n)) is not None else ""

    def prop(name, default=""):
        for c in el:
            if c.tag.endswith("Pr"):
                for p in c.iter(f"{{{M}}}{name}"):
                    return p.get(f"{{{M}}}val", "1")
        return default
    if tag == "r":
        t = "".join(x.text or "" for x in el.iter(f"{{{M}}}t"))
        scr, sty = prop("scr"), prop("sty")
        if prop("nor"):
            return f"\\text{{{t}}}" if t.strip() else "\\ "
        if scr in ("double-struck", "script", "fraktur"):
            return "\\" + {"double-struck": "mathbb", "script": "mathcal", "fraktur": "mathfrak"}[scr] + f"{{{t}}}"
        if sty in ("b", "bi") and t.strip().isalnum():
            return f"\\mathbf{{{_tex(t)}}}"
        if re.search(r"[^\W\d_]{3,}\s|\s[^\W\d_]{2,}", t):
            return f"\\text{{{t}}}"
        return _name(t, sty == "p")
    if tag == "f":
        return f"\\binom{{{of('num')}}}{{{of('den')}}}" if prop("type") == "noBar" else f"\\frac{{{of('num')}}}{{{of('den')}}}"
    if tag == "rad":
        d = of("deg").strip()
        return f"\\sqrt[{d}]{{{of('e')}}}" if d else f"\\sqrt{{{of('e')}}}"
    if tag in ("sSup", "sSub", "sSubSup"):
        return "{" * (len(of("e").strip()) > 1 and not of("e").startswith("\\")) + of("e") + "}" * (len(of("e").strip()) > 1 and not of("e").startswith("\\")) + (f"_{{{of('sub')}}}" if get("sub") is not None else "") + (f"^{{{of('sup')}}}" if get("sup") is not None else "")
    if tag == "nary":
        sign = prop("chr", "∫")
        return f"\\{_BACK.get(sign, 'int')}" + (f"_{{{of('sub')}}}" if of("sub") else "") + (f"^{{{of('sup')}}}" if of("sup") else "") + " " + of("e")
    if tag == "d":
        a, b = prop("begChr", "("), prop("endChr", ")")
        inner = prop("sepChr", "|").join("".join(from_omml(c) for c in x) for x in el.findall(f"{{{M}}}e"))
        if inner.startswith("\\begin{matrix}") and inner.endswith("\\end{matrix}") and (a, b) in (("(", ")"), ("[", "]"), ("{", ""), ("|", "|")):
            env = {"(": "pmatrix", "[": "bmatrix", "{": "cases", "|": "vmatrix"}[a]
            return inner.replace("\\begin{matrix}", f"\\begin{{{env}}}", 1)[:-len("\\end{matrix}")] + f"\\end{{{env}}}"
        if inner.startswith("\\binom") and (a, b) == ("(", ")"):
            return inner
        look = {"": ".", "{": "\\{", "}": "\\}", "⟨": "\\langle", "⟩": "\\rangle", "‖": "\\|", "⌊": "\\lfloor", "⌋": "\\rfloor", "⌈": "\\lceil", "⌉": "\\rceil"}
        a, b = look.get(a, a), look.get(b, b)
        return f"\\left{a} {inner} \\right{b}" if len(inner) > 3 or "." in (a, b) else f"{a}{inner}{b}"
    if tag == "m":
        return "\\begin{matrix}" + " \\\\ ".join(" & ".join("".join(from_omml(c) for c in x) for x in r.findall(f"{{{M}}}e")) for r in el.findall(f"{{{M}}}mr")) + "\\end{matrix}"
    if tag == "eqArr":
        return "\\begin{aligned}" + " \\\\ ".join("".join(from_omml(c) for c in x).replace("\\&", "&") for x in el.findall(f"{{{M}}}e")) + "\\end{aligned}"
    if tag == "acc":
        return f"\\{_ACC.get(prop('chr', chr(0x302)), 'hat')}{{{of('e')}}}"
    if tag == "bar":
        return f"\\{'underline' if prop('pos') == 'bot' else 'overline'}{{{of('e')}}}"
    if tag == "groupChr":
        return f"\\{'overbrace' if prop('pos') == 'top' else 'underbrace'}{{{of('e')}}}"
    if tag == "limLow":
        return f"{of('e').strip()}_{{{of('lim')}}}"
    if tag == "limUpp":
        return f"\\overset{{{of('lim')}}}{{{of('e')}}}" if "brace" not in of("e") else f"{of('e')}^{{{of('lim')}}}"
    if tag == "func":
        return of("fName") + of("e")
    return "".join(from_omml(c) for c in kids)


def from_mathml(el) -> str:
    """LaTeX for an equation of a web page: the LaTeX kept inside when there is one, otherwise it is worked out."""
    for a in el.iter():
        if a.tag.rpartition("}")[2] == "annotation" and "tex" in (a.get("encoding") or "").lower() and (a.text or "").strip():
            return a.text.strip()

    def go(e):
        t, k = e.tag.rpartition("}")[2], [c for c in e if c.tag.rpartition("}")[2] not in ("annotation", "annotation-xml")]
        x = [go(c) for c in k]
        g = lambda i: x[i] if i < len(x) else ""
        if t in ("mi", "mo", "mn"):
            return _name((e.text or "").strip(), t == "mi")
        if t in ("mtext", "ms"):
            return f"\\text{{{e.text or ''}}}"
        if t == "mfrac":
            return f"\\frac{{{g(0)}}}{{{g(1)}}}"
        if t == "msqrt":
            return f"\\sqrt{{{''.join(x)}}}"
        if t == "mroot":
            return f"\\sqrt[{g(1)}]{{{g(0)}}}"
        if t in ("msub", "munder"):
            return f"{g(0)}_{{{g(1)}}}"
        if t == "msup":
            return f"{g(0)}^{{{g(1)}}}"
        if t == "mover":
            a = _ACC.get((k[1].text or "").strip() if len(k) > 1 else "")
            return f"\\{a}{{{g(0)}}}" if a else f"{g(0)}^{{{g(1)}}}"
        if t in ("msubsup", "munderover"):
            return f"{g(0)}_{{{g(1)}}}^{{{g(2)}}}"
        if t == "mtable":
            return "\\begin{matrix}" + " \\\\ ".join(" & ".join(go(c) for c in r) for r in k) + "\\end{matrix}"
        if t == "mspace":
            return "\\ "
        return "".join(x)
    return go(el).strip()


UP = dict(zip("0123456789+−-=()niabcdefghjklmoprstuvwxyzTβγδ", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ⁿⁱᵃᵇᶜᵈᵉᶠᵍʰʲᵏˡᵐᵒᵖʳˢᵗᵘᵛʷˣʸᶻᵀᵝᵞᵟ"))
LOW = dict(zip("0123456789+−-=()aehijklmnoprstuvxβγρ", "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓᵦᵧᵨ"))


def said(tex: str) -> str:
    """A formula in a text file: signs instead of commands where that is still clear."""
    try:
        def go(n):
            k = n[0]
            if k == "row":
                return "".join(go(x) for x in n[1])
            if k in ("i", "n", "t"):
                return n[1]
            if k == "f":
                return n[1] + " "
            if k == "big":
                return n[1]
            if k == "o":
                return f" {n[1]} " if n[1] in "=≤≥<>≈≡∈→⇒±×∼∝≠" else n[1]
            if k == "style":
                return styled(go(n[2]), n[1]) if n[1] == "bb" else go(n[2])
            wrap = lambda x: t if len(t := go(x).strip()) < 2 or re.fullmatch(r"\w+|\(.*\)", t) else f"({t})"
            if k == "frac":
                return f"{wrap(n[1])}/{wrap(n[2])}"
            if k == "sqrt":
                return f"√{wrap(n[1])}" if not n[2] else f"root[{go(n[2])}]{wrap(n[1])}"
            if k == "script":
                small = lambda x, d, sign: "" if not x else t if "′" in (t := go(x).replace(" ", "")) else "".join(d[c] for c in t) if t and all(c in d for c in t) else f"{sign}{wrap(x)}"
                return go(n[1]).rstrip() + small(n[2], LOW, "_") + small(n[3], UP, "^") + (" " if n[1][0] in ("big", "f") and not (n[3] and n[1][0] == "f") else "")
            if k == "accent":
                return unicodedata.normalize("NFC", go(n[2]) + n[1]) if len(go(n[2])) == 1 else go(n[2])
            if k == "fence":
                return n[1] + go(n[3]) + n[2]
            raise Unknown(k)
        return re.sub(r" {2,}", " ", go(tree(tex))).strip()
    except Unknown:
        return tex.strip()
