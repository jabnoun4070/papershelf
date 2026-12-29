"""Versions of an exercise: other numbers, with every statement still true, and the answers for the teacher.

A number is only changed when the program understands the whole exercise: it reads the formulas, checks that what the exercise claims is true with the
old numbers, looks for new numbers with which everything is true again and the answers stay as simple, and says why when it leaves an exercise alone.
"""
from __future__ import annotations

import itertools
import random
import re
import time
import unicodedata
from fractions import Fraction

FUNCS = ("cos", "sin", "tan", "ln", "log", "exp")
SKIP = re.compile(r"\\(?:left|right|displaystyle|quad|qquad|limits|big|Big|bigl|bigr|[,;:! ])|~|\s+")
TOKEN = re.compile(r"(?P<num>\d+(?:[.,]\d+)?)|(?P<cmd>\\[a-zA-Z]+|\\[{}|])|(?P<name>[a-zA-Z])|(?P<op>.)", re.S)
REL = {"=": "=", "<": "<", ">": ">", "\\leq": "<=", "\\le": "<=", "\\leqslant": "<=", "\\geq": ">=", "\\ge": ">=", "\\geqslant": ">=", "\\neq": "!=", "\\ne": "!="}
LABEL = re.compile(r"^\s*((?:\d{1,2}\s*[).°/]\s*(?:[a-hA-H]\s*\))?|[a-hA-H]\s*\)|[ivx]{1,4}\s*\)|[•▪◦–-](?=\s)))\s*")

CLAIM = r"(?:de)?montrer? que|(?:de)?montre(?:r|z)? que|prouver que|prouve(?:z)? que|verifier que|verifie(?:z)? que|justifier que|deduire que|deduis(?:ez)? que|etablir que|show that|prove that|verify that|check that|deduce that|بين ان|اثبت ان|برهن ان|استنتج ان"
SOLVE = r"resoudre|resous|resolvez|solve|حل(?=\s)|حل في"
ASK = r"calculer|calcule[zr]?|determiner|determine[rz]?|trouver|trouve[rz]?|donner la valeur|donner les valeurs|compute|calculate|find|evaluate|work out|deduire|deduis(?:ez)?|deduce|exprimer|express|ecrire|احسب|اوجد|جد|استنتج"
EXPAND = r"developper|developpez|expand"
FACTOR = r"factoriser|factorisez|factori[sz]e"
GIVEN = r"on (?:pose|donne|considere|note|suppose|appelle)|soit|soient|sachant que|tels? que|telles? que|avec|definies? (?:sur .{0,12}?)?par|ou|let|given|where|such that|with|defined by|suppose|consider|نعتبر|ليكن|حيث"
MODES = [("claim", CLAIM), ("solve", SOLVE), ("expand", EXPAND), ("factor", FACTOR), ("ask", ASK), ("given", GIVEN)]
MODE = re.compile("|".join(rf"(?P<{k}>(?<!\w)(?:{v})(?!\w))" for k, v in MODES))
FREE = re.compile(r"\b(?:tracer|representer|dessiner|placer|construire|dresser|etudier|variations?|tableau|courbe|draw|plot|sketch|place|signe|sign|figure)\b")
DOMAIN = re.compile(r"\b(?:domaine|ensemble) de definition\b|\bdomaine\b|\bdomain\b|مجموعة تعريف")
SIGN = re.compile(r"\bsigne\b|\bsign\b")
DERIV = re.compile(r"\bderivee\b|\bderivative\b|\bfonction derivee\b")
SEEK = re.compile(r"\b(?:trouver|trouve[rz]?|determiner|determine[rz]?|calculer|find|choisir)\b")
NEITHER = re.compile(r"\b(?:ni|n.est pas|n.est|is not|is neither|neither)\b.{0,40}?\b(?:arithm|geom)")
SUM = re.compile(r"([A-Z])_\{?n\}?=([A-Za-z])_\{?(\d)\}?(?:\+\2_\{?\d\}?)*\+(?:\\cdots|\\ldots|\\dots|\.\.\.|…)\+\2_\{?n(-1)?\}?")
PRIME = re.compile(r"([A-Z])(?:\^\s*\{?\s*\\prime\s*\}?|['′’])(?=\s*_)")
QCM = re.compile(r"\bqcm\b|choix multiple|bonne reponse|reponses? (?:est |sont )?(?:correcte|exacte|juste)|une seule reponse|cocher|cochez|multiple choice|correct answer|right answer|الاجابة الصحيحة", re.I)


class Unsure(Exception):
    """The program does not understand a part of the exercise."""


def _S():
    import sympy
    return sympy


def fold(t: str) -> str:
    """Lower case, without accents, and as long as the text itself."""
    out = []
    for c in t:
        d = unicodedata.normalize("NFD", c)[0]
        out.append({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "’": "'", "œ": "o"}.get(d, d).lower()[:1] or c)
    return "".join(out)


# ------------------------------------------------------------ formulas
class Slot:
    """One number of the text: where it stands and what it may become."""
    __slots__ = ("a", "b", "v", "raw", "fixed", "role", "times", "den", "span", "kind")

    def __init__(self, a, b, raw):
        self.a, self.b, self.raw = a, b, raw
        self.v = Fraction(raw.replace(",", "."))
        self.fixed, self.role, self.times, self.den, self.span, self.kind = False, "", False, None, None, ""


class Parser:
    def __init__(self, tex: str, base: int, slots: list, names=frozenset("fgh")):
        self.t, self.i, self.slots, self.names = [], 0, slots, names
        at = 0
        while at < len(tex):
            m = SKIP.match(tex, at)
            if m:
                at = m.end()
                continue
            m = TOKEN.match(tex, at)
            self.t.append((m.lastgroup, m[0], base + m.start(), base + m.end()))
            at = m.end()

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else ("end", "", 0, 0)

    def take(self, want=None):
        t = self.peek()
        if want is not None and t[1] != want:
            raise Unsure
        self.i += 1
        return t

    def whole(self):
        e = self.expr()
        if self.peek()[0] != "end":
            raise Unsure
        return e

    def expr(self):
        k, v, *_ = self.peek()
        if v in "+-−" and v:
            self.take()
            e = self.term()
            e = ("neg", e) if v != "+" else e
        else:
            e = self.term()
        while self.peek()[1] in ("+", "-", "−"):
            v = self.take()[1]
            e = ("add" if v == "+" else "sub", e, self.term())
        return e

    def term(self):
        e = self.power()
        while True:
            k, v, *_ = self.peek()
            if v in ("*", "×", "·", ".", "\\cdot", "\\times"):
                self.take()
                e = self._mul(e, self.power())
            elif v in ("/", "÷", "\\div"):
                self.take()
                e = ("div", e, self.power())
            elif k == "name" or v in ("(", "{") or k == "cmd" and v not in REL and v not in ("\\}", "\\|", "\\to", "\\rightarrow", "\\in", "\\cup", "\\cap"):
                e = self._mul(e, self.power())
            else:
                return e

    def _mul(self, a, b):
        for x in (a, b):
            if x[0] == "num":
                self.slots[x[1]].times = True
        return ("mul", a, b)

    def group(self):
        if self.peek()[1] == "{":
            self.take()
            e = self.expr()
            self.take("}")
            return e
        k, v, a, b = self.take()
        if k == "num":
            if len(v) > 1:                      # "x^12" is x to the 1, then a 2
                raise Unsure
            return self.number(v, a, b)
        if k == "name":
            return ("sym", v)
        raise Unsure

    def number(self, v, a, b):
        self.slots.append(Slot(a, b, v))
        return ("num", len(self.slots) - 1)

    def power(self):
        e = self.atom()
        while self.peek()[1] in ("^", "²", "³"):
            v = self.take()[1]
            if v in "²³":
                e = ("pow", e, ("int", 2 if v == "²" else 3))
                continue
            n = len(self.slots)
            x = self.group()
            for s in self.slots[n:]:            # another power is another exercise
                s.fixed = True
            e = ("pow", e, x)
        return e

    def atom(self):
        k, v, a, b = self.take()
        if k == "num":
            return self.number(v, a, b)
        if v in "([" and v:
            m = "".join(t[1] for t in self.t[self.i:self.i + 4])
            e = self.expr()
            self.take(")" if v == "(" else "]")
            del m
            return e
        if v == "{":
            e = self.expr()
            self.take("}")
            return e
        if v == "|":
            e = self.expr()
            self.take("|")
            return ("abs", e)
        if k == "cmd":
            return self.command(v, a)
        if k == "name":
            nk, nv, na, _ = self.peek()
            if v.isupper() and nk == "name" and nv.isupper() and na == b:
                self.take()
                if self.peek()[0] == "name" and self.peek()[1].isupper() and self.peek()[2] == na + 1:
                    raise Unsure
                return ("len", "".join(sorted(v + nv)), v + nv)
            if nv == "_":
                self.take()
                n = len(self.slots)
                x = self.group()
                for s in self.slots[n:]:
                    s.fixed = True
                return ("seq", v, x)
            if v in self.names and (nv == "(" or nv in ("'", "′")):
                d = 0
                while self.peek()[1] in ("'", "′"):
                    self.take()
                    d += 1
                self.take("(")
                x = self.expr()
                self.take(")")
                return ("call", v, x, d)
            return ("sym", v)
        raise Unsure

    def command(self, v, a):
        if v in ("\\frac", "\\dfrac", "\\tfrac"):
            p, q = self.group2(), self.group2()
            if p[0] == q[0] == "num":
                s = self.slots[p[1]]
                s.den, s.span = q[1], (a, self.t[self.i - 1][3])
            return ("div", p, q)
        if v == "\\sqrt":
            n = None
            if self.peek()[1] == "[":
                self.take()
                k = len(self.slots)
                n = self.expr()
                self.take("]")
                for s in self.slots[k:]:
                    s.fixed = True
            return ("root", self.group2(), n)
        if v == "\\pi":
            return ("pi",)
        if v == "\\infty":
            return ("oo",)
        if v[1:] in FUNCS or v in ("\\arccos", "\\arcsin"):
            f = v[1:]
            p = None
            if self.peek()[1] == "^":
                self.take()
                k = len(self.slots)
                p = self.group()
                for s in self.slots[k:]:
                    s.fixed = True
            if self.peek()[1] in ("\\widehat", "\\hat"):
                x = self.power()
            elif self.peek()[1] in ("(", "{"):
                m = "".join(t[1] for t in self.t[self.i + 1:self.i + 5])
                w = re.match(r"([A-Z]{3})[)}]", m)
                if w:
                    self.i += 5
                    x = ("ang", w[1])
                else:
                    x = self.atom()
            else:
                x = self.power()
                while self.peek()[0] in ("name",) or self.peek()[1] in ("\\pi",):       # cos 2x
                    x = self._mul(x, self.power())
            e = ("fn", f, x)
            return ("pow", e, p) if p else e
        if v in ("\\widehat", "\\hat"):
            self.take("{")
            w = ""
            while self.peek()[1] != "}":
                w += self.take()[1]
            self.take("}")
            if not re.fullmatch(r"[A-Z]{3}", w):
                raise Unsure
            return ("ang", w)
        if v == "\\lim":
            self.take("_")
            self.take("{")
            x = self.take()
            if x[0] != "name" or self.take()[1] not in ("\\to", "\\rightarrow", "\\longrightarrow"):
                raise Unsure
            k = len(self.slots)
            at = self.expr()
            side = ""
            if self.peek()[1] == "^":
                self.take()
                side = self.take()[1]
            self.take("}")
            for s in self.slots[k:]:
                s.kind = "point"
            return ("lim", x[1], at, side, self.expr())
        raise Unsure

    def group2(self):
        """What stands in the braces of a fraction or a root, or one sign without them."""
        if self.peek()[1] == "{":
            return self.group()
        return self.group()


def pieces(tex: str, base: int) -> list:
    """The parts of a formula between commas that stand outside brackets: [(text, where), …]."""
    if re.search(r"\\begin\{(?:array|cases|aligned)\}", tex):           # a system: its lines, each in its place
        tex = re.sub(r"\\left\s*\\\{|\\right\s*\.|\\(?:begin|end)\{(?:array|cases|aligned)\}(?:\{[lcr ]*\})?|&", lambda m: " " * len(m[0]), tex)
        out, at = [], 0
        for t in tex.split("\\\\"):
            k = len(t) - len(t.lstrip(" {"))
            body = t[k:]
            while body.rstrip().endswith("}") and body.count("}") > body.count("{"):
                body = body.rstrip()[:-1]
            if body.strip():
                out += pieces(body, base + at + k)
            at += len(t) + 2
        return out
    out, deep, start = [], 0, 0
    for m in re.finditer(r"\\[{}]|[({\[]|[)}\]]|(?<!\\),(?!\d)|(?<!\\);|\\\\|\\quad|\\text\{\s*(?:et|and|puis)\s*\}", tex):
        if m[0] in "({[" or m[0] == "\\{":
            deep += 1
        elif m[0] in ")}]" or m[0] == "\\}":
            deep -= 1
        elif deep == 0:
            out.append((tex[start:m.start()], base + start))
            start = m.end()
    out.append((tex[start:], base + start))
    return [(t, b) for t, b in out if t.strip(" .")]


def relation(tex: str, base: int) -> list:
    """A formula cut at its signs: [(text, where), sign, (text, where), …]."""
    out, deep, start = [], 0, 0
    for m in re.finditer(r"\\[a-zA-Z]+|\\.|[({]|[)}]|[=<>]", tex):
        if m[0] in "({":
            deep += 1
        elif m[0] in ")}":
            deep -= 1
        elif deep == 0 and m[0] in REL:
            out += [(tex[start:m.start()], base + start), REL[m[0]]]
            start = m.end()
    return [*out, (tex[start:], base + start)]


SIGNS = r"[+\-−–×·=<>≤≥]"


def whole(text: str) -> str:
    """"$f(x)=2x^2$ - $3x+1$" is one formula: the pieces on both sides of a sign are joined. The text keeps its length, so that every number keeps its place."""
    out, at, had = list(text), 0, None
    for m in re.finditer(r"\$[^$\n]+\$", text):
        gap = text[had.end():m.start()] if had else ""
        s = re.fullmatch(rf"[ \u00a0]*({SIGNS})[ \u00a0]*", gap)
        if s and (s[1] not in "-−–" or re.search(r"[=<>]|\\(?:leq?|geq?)\b", text[at:had.end()])):       # "$A$ - $B$" alone can be two names with a dash between them
            out[had.end() - 1] = out[m.start()] = " "
            out[had.end() + s.start(1)] = {"−": "-", "–": "-"}.get(s[1], s[1])
        else:
            at = m.start()
        had = m
    return "".join(out)


def joined(text: str) -> str:
    """The same for a text that is shown: without the empty places."""
    new = whole(text)
    if new == text:
        return text
    return re.sub(r"\$([^$\n]+)\$", lambda m: "$" + re.sub(rf"[ \u00a0]+({SIGNS})[ \u00a0]+", r"\1", m[1]).strip() + "$" if m[0] not in text else m[0], new)


OPEN_END = re.compile(rf"\$[^$\n]*(?:=|\\(?:leq?|geq?)\b|[<>])[^$\n]*\$[ \u00a0]*[+\-−–×·*/][ \u00a0]*(?=[\w(\\$])")          # the formula goes on in words: "$f(x)=x^2$ + 3x"


# ------------------------------------------------------------ the whole exercise
class Exercise:
    def __init__(self, text: str, lang="fr", soft=False):
        """soft: go on after a sentence that is not understood, and remember its line in “open”."""
        self.text, self.lang, self.slots, self.open, self.sums, self.seek, self.primes = text, lang, [], [], {}, {}, {}
        self.defs, self.seqs, self.lens, self.vals = {}, {}, {}, {}
        self.right, self.mids, self.feet, self.same = [], [], [], []
        self.facts, self.asks = [], []          # what must be true: (kind, …); what is asked: (line, kind, …)
        self.lines = []
        plain = re.sub(r"\\mathbb\s*\{?\s*R\s*\}?", lambda m: " " * len(m[0]), text)
        self.names = frozenset("fgh") | set(re.findall(r"\b([a-zA-Z])\s*\(\s*x\s*\)\s*=", plain))
        read = whole(text)                      # the same length, so that every number keeps its place
        for m in reversed(list(re.finditer(r":\s*\n(?=\s*\$)", text))):                # "… for every x we have:" and the formula on the next line
            read = read[:m.start()] + ":" + " " * (len(m[0]) - 1) + read[m.end():]
        free = iter([c for c in "ZYXWQKJ" if c not in text])
        for m in PRIME.finditer(read):          # S′_n is a name of its own
            if m[1] not in self.primes and (c := next(free, None)):
                self.primes[m[1]] = c, m[0].strip()
        read = PRIME.sub(lambda m: self.primes[m[1]][0].ljust(len(m[0])) if m[1] in self.primes else m[0], read)
        self.rows, at = read.split("\n"), 0
        for n, ln in enumerate(self.rows):
            have = len(self.asks), len(self.facts)
            try:
                if OPEN_END.search(ln):         # half a formula is a wrong formula
                    raise Unsure(self._quote(n, ln))
                self._line(n, ln, at)
            except Unsure:
                if not soft:
                    raise
                del self.asks[have[0]:], self.facts[have[1]:]
                if len(self.lines) <= n:
                    self.lines.append("")
                if any(m.lastgroup != "given" for m in MODE.finditer(fold(ln))):
                    self.open.append(n)
            at += len(ln) + 1

    def _parse(self, t, base):
        return Parser(t.rstrip(" .;:,"), base, self.slots, self.names).whole()

    def _line(self, n, ln, at):
        lab = LABEL.match(ln)
        if len(self.lines) <= n:
            self.lines.append(("\t" if ln.startswith("\t") else "") + re.sub(r"\s+", " ", lab[1]).strip() if lab else "")
        body = ln[lab.end():] if lab else ln
        at += len(ln) - len(body)
        bits, k = [], 0
        for m in re.finditer(r"\$([^$]*)\$", body):
            bits += [("t", body[k:m.start()], at + k), ("m", m[1], at + m.start() + 1)]
            k = m.end()
        bits.append(("t", body[k:], at + k))
        flat = fold("".join(b if k == "t" else "¤" for k, b, _ in bits))
        mode, seen, start = "given", False, len(self.asks) + len(self.facts)
        if DOMAIN.search(flat) or SIGN.search(flat) or DERIV.search(flat):
            early = [(b, w) for k, b, w in bits if k == "m" and "=" in b]
            for b, w in early:
                if re.match(r"\s*[a-zA-Z]\s*\(\s*x\s*\)\s*=", b) and not re.search(CLAIM, flat):
                    self._formula(b, w, "given", n)
            who = [m[1] for k, b, _ in bits for m in re.finditer(r"(?<![\w\\])([a-zA-Z])(?=\s*\(\s*x\s*\)|\W*$|\s*[.,;])" if k == "t" else r"^\s*([a-zA-Z])\s*(?:\(\s*x\s*\))?\s*$", b) if m[1] in self.names]
            what = "domain" if DOMAIN.search(flat) else "sign" if SIGN.search(flat) else "deriv"
            if who and any(w in self.defs for w in who) and not re.search(CLAIM, flat):
                self.asks += [(n, what, w) for w in dict.fromkeys(who) if w in self.defs]
                self._numbers_outside(bits, n)
                return
            if early and not re.search(CLAIM, flat):
                raise Unsure(self._quote(n, ln))
        if re.search(r"\b(?:geometrique|geometric|arithmetique|arithmetic)\b", flat) and re.search(CLAIM, flat):
            if NEITHER.search(flat):            # "work out U_1, then show that (U_n) is neither … nor …"
                cut = [m.start() for m in re.finditer(rf"(?<!\w)(?:(?:et|puis|and|then)\s+)?(?:{CLAIM})(?!\w)", fold(ln))][-1]
                who = re.search(r"\$\s*\(?\s*([A-Za-z])_\{?\s*n", ln[cut:])
                if not who:
                    raise Unsure(self._quote(n, ln))
                self._line(n, ln[:cut], at - (len(ln) - len(body)))
                self.facts.append((n, "neither", who[1], tuple(k for k, w in (("ari", "arithm"), ("geo", "geom")) if w in fold(ln[cut:]))))
                return
            return self._progression(n, bits, flat, ln)
        if re.search(r"\b(?:geometrique|geometric|arithmetique|arithmetic)\b", flat) and SEEK.search(flat) and re.search(r"\b(?:raison|ratio|difference)\b", flat) and not re.search(r"\bla raison\b", flat):
            what = next((b.strip() for k, b, _ in bits if k == "m" and re.fullmatch(r"\s*[a-z]\s*", b)), None) or next(iter(re.findall(r"\b(?:reel|nombre|constante|valeur de|real|number|constant|value of)\s+([a-z])\b", flat)), None)
            if what and what not in "xn":       # "find the real a so that (V_n) is geometric with ratio 1/3"
                have = len(self.facts)
                self._progression(n, [x for x in bits if x[1].strip() != what], flat, ln)
                self.facts[have:] = [(f[0], "quiet", *f[2:]) if f[1] == "equal" else f for f in self.facts[have:]]
                self.seek[what] = self.facts[have][2:4]
                self.asks.append((n, "seek", what))
                return
        for k, b, where in bits:
            if k == "t":
                for m in MODE.finditer(fold(b)):
                    mode, seen = m.lastgroup, True
                self._words(b, where, mode, n)
                continue
            if re.fullmatch(r"\s*(?:\\mathbb\s*\{?\s*[RNZQ]\s*\}?\s*(?:\^\s*\{?\s*[*+-]\s*\}?)?|[A-Za-z]|\(?[A-Z]{2}\)?|\[[A-Z]{2}[\])])\s*", b):
                if mode == "ask" and re.fullmatch(r"\s*[A-Z]{2}\s*", b):
                    self.asks.append((n, "value", ("len", "".join(sorted(b.strip())), b.strip()), b.strip()))
                continue
            for p, w in pieces(b, where):
                self._formula(p, w, mode, n)
        if seen and mode != "given" and len(self.asks) + len(self.facts) == start and not FREE.search(flat):
            raise Unsure(self._quote(n, ln))

    def _progression(self, n, bits, flat, ln):
        """“(V_n) is geometric with ratio 1/2”, or without saying which."""
        kind = "geo" if "geometr" in flat else "ari"
        who, rest = None, []
        for k, b, w in bits:
            if k != "m":
                continue
            m = re.match(r"\s*\(?\s*([A-Za-z])_\{?\s*n\s*\}?\s*\)?", b)
            if m and not who:
                who = m[1]
                if not re.search(r"=", b[m.end():]):
                    continue
                raise Unsure(self._quote(n, ln))
            rest.append((b, w))
        if not who or len(rest) > 2:
            raise Unsure(self._quote(n, ln))
        self._numbers_outside([x for x in bits if x[0] == "t"], n)
        if not rest or not re.search(r"\b(?:raison|ratio|difference)\b", flat):
            if rest:
                raise Unsure(self._quote(n, ln))
            self.facts.append((n, kind, who))
            return
        try:
            slots = len(self.slots)
            r = relation(*rest[0])
            q = self._parse(*r[-1])
            if len(rest) > 1:                   # "… and first term V_0 = 3"
                a, sign, b = (self._parse(*x) if isinstance(x, tuple) else x for x in relation(*rest[1]))
                if sign != "=":
                    raise Unsure
        except (Unsure, ValueError):
            raise Unsure(self._quote(n, ln)) from None
        for x in self.slots[slots:]:
            x.role = "claim"
        one, me = ("seq", who, ("add", ("sym", "n"), ("num", _ONE))), ("seq", who, ("sym", "n"))
        self.facts += [(n, "equal", one, ("mul", q, me) if kind == "geo" else ("add", me, q)), (n, "known", who, kind)]
        if len(rest) > 1:
            self.facts.append((n, "equal", a, b))

    def _quote(self, n, ln):
        return re.sub(r"\s+", " ", ln.replace("$", "")).strip()[:90]

    def _numbers_outside(self, bits, n):
        for k, b, _ in bits:
            if k == "t" and re.search(r"\d", b):
                raise Unsure(self._quote(n, "".join(b for _, b, _ in bits)))

    def _words(self, t, where, mode, n):
        """What is said without a formula: right angles, midpoints, projections, names of lengths, conversions."""
        f = fold(t)
        for m in re.finditer(r"(?:triangle\s+)?\b([A-Z]{3})\b(?:\s+(?:est|is|un|une|a|le|the))*(?:\s+(?:triangle|right))*\s+(?:rectangle en|right[- ]angled at|triangle rectangle en|right angle at)\s+([A-Z])\b", _keep_names(t, f)):
            if m[2] in m[1]:
                (self.facts.append((n, "right", m[1], m[2])) if mode == "claim" else self.right.append((m[1], m[2])))
        for m in re.finditer(r"\b([A-Z]{3})\b(?:\s+(?:est|is|un|une|a|le|the|triangle))*\s+(?:isocele (?:en|de sommet(?: principal)?)|isosceles at)\s+([A-Z])\b", _keep_names(t, f)):
            a = m[1].replace(m[2], "")
            if len(a) == 2:
                (self.facts.append((n, "same", m[2] + a[0], m[2] + a[1])) if mode == "claim" else self.same.append((m[2] + a[0], m[2] + a[1])))
        g = _keep_names(t, f)
        for m in re.finditer(r"\b([A-Z])\b(?:\s+(?:est|is|le|the|un|point|soit|et))*\s+(?:milieu|midpoint)\s+(?:du segment |de |of )?(?:segment )?[\[(]?([A-Z])([A-Z])[\])]?", g):
            self.mids.append((m[1], m[2], m[3]))
        for m in re.finditer(r"\b([A-Z])\b(?:\s+(?:est|is|le|the|la))*\s+(?:projete orthogonal|projection orthogonale|orthogonal projection|pied de la hauteur issue|foot of the (?:altitude|perpendicular) from)\s+(?:du point |de |of |of the point )?([A-Z])\b(?:\s+(?:sur|on|onto))?(?:\s+(?:la droite|le segment|the line))?\s*[(\[]?([A-Z]{2})?[)\]]?", g):
            if m[3]:
                self.feet.append((m[1], m[2], m[3]))
        if mode in ("ask", "claim") and re.search(r"\b[A-Z]{2}\b", re.sub(r"[(\[][A-Z]{2}[)\]]", " ", t)) and mode == "ask":
            for m in re.finditer(r"(?<![(\[\w])([A-Z]{2})(?![)\]\w])", t):
                self.asks.append((n, "value", ("len", "".join(sorted(m[1])), m[1]), m[1]))
        m = re.search(r"(?:convertir|convert|ecrire|write|coder|encode)\w*\D{0,40}?(\d+)\D{0,30}?\b(?:en|in|to|into)\b\D{0,16}?(binaire|binary|base 2|hexadecimal|base 16|octal|base 8)", f)
        if m:
            self.slots.append(Slot(where + m.start(1), where + m.end(1), t[m.start(1):m.end(1)]))
            self.asks.append((n, "base", len(self.slots) - 1, 2 if m[2] in ("binaire", "binary", "base 2") else 16 if "16" in m[2] or "hexa" in m[2] else 8))
            f = f[:m.start()] + f[m.end():]
        if re.search(r"\d", re.sub(r"\b(?:base )?(?:2|8|16)\b", "", f) if m else f):
            raise Unsure(self._quote(n, t))

    def _formula(self, tex, where, mode, n):
        slots = len(self.slots)
        try:
            if re.fullmatch(r"\s*[nk]\s*(?:\\geq?(?:slant)?|\\in|>)\s*[^=]*", tex):
                return
            if m := SUM.fullmatch(re.sub(r"\\[,;:! ]|\s|(?<=\})\.$", "", tex)):
                self.sums[m[1]] = m[2], int(m[3]), -1 if m[4] else 0
                return
            if re.fullmatch(r"\s*[a-z]\s*\\in\s*\\mathbb\s*\{?\s*[RNZ]\s*\}?.*|\s*\(?[A-Z]{2}\)?\s*|\s*\(\s*[A-Z]_\{?n\}?\s*\)(?:_\{?n.*)?\s*", tex):
                return
            r = relation(tex, where)
            e = [self._parse(*x) if isinstance(x, tuple) else x for x in r]
        except Unsure:
            raise Unsure(self._quote(n, tex)) from None
        for s in self.slots[slots:]:
            s.role = mode
        if len(e) == 1:
            if mode in ("ask", "expand", "factor"):
                self.asks.append((n, {"ask": "value"}.get(mode, mode), e[0], tex.strip(" .")))
                return
            if mode == "given" and e[0][0] in ("call", "sym", "seq", "len"):
                return                          # only a name
            raise Unsure(self._quote(n, tex))
        if mode == "solve":
            if len(e) != 3:
                raise Unsure(self._quote(n, tex))
            self.asks.append((n, "solve", e[0], e[1], e[2]))
            return
        if mode == "claim":
            if any(s != "=" for s in e[1::2]):
                raise Unsure(self._quote(n, tex))
            for a, b in zip(e[::2], e[2::2]):
                self.facts.append((n, "equal", a, b))
                if a[0] == "call" and a[2] == ("sym", "x") and a[1] not in self.defs and not a[3]:
                    raise Unsure(self._quote(n, tex))
            return
        a, sign, b = e[0], e[1], e[2]
        if sign != "=" or len(e) != 3:
            raise Unsure(self._quote(n, tex))
        if mode in ("ask", "expand", "factor") and a[0] in ("sym", "len") and mode != "ask" or mode == "ask" and a[0] == "sym":
            self.asks.append((n, "value" if mode == "ask" else mode, b, tex.split("=")[0].strip()))
            self.vals[a[1]] = b
            return
        if mode == "ask":
            if re.search(r"\b(?:equation|inequation)\b|solutions?", fold(self.rows[n])):
                self.asks.append((n, "solve", a, sign, b))
                return
            raise Unsure(self._quote(n, tex))
        if a[0] == "call" and a[2][0] == "sym" and not a[3]:
            self.defs[a[1]] = (a[2][1], b)
        elif a[0] == "seq":
            self.seqs.setdefault(a[1], {})[_index(a[2], self.slots)] = b
        elif a[0] == "len":
            self.lens[a[1]] = b
        elif a[0] == "sym" and a[1] != "x":
            self.vals[a[1]] = b
        elif a[0] == "ang":
            raise Unsure(self._quote(n, tex))
        else:
            raise Unsure(self._quote(n, tex))


def _keep_names(t, f):
    """The folded text with the names of points as they were written."""
    return "".join(c if c.isupper() and c.isascii() else g for c, g in zip(t, f))


def _index(x, slots):
    if x == ("sym", "n"):
        return "n"
    if x[0] == "num":
        return int(slots[x[1]].v)
    if x[0] == "add" and x[1] == ("sym", "n") and x[2][0] == "num" and (x[2][1] == _ONE or slots[x[2][1]].v == 1):
        return "n+1"
    raise Unsure


class World:
    """The exercise with some values for its numbers. The values may be signs, so that relations can be solved."""

    def __init__(self, ex: Exercise, val):
        self.ex, self.val, self.S = ex, val, _S()
        self.x, self.n, self.u = self.S.Symbol("x", real=True), self.S.Symbol("n", integer=True, nonnegative=True), {}
        self.L, self.sure = {}, {}
        for k, e in ex.lens.items():
            self.L[k] = self.of(e)
        self._geometry([(t, c) for t, c in ex.right] + [(f[2], f[3]) for f in ex.facts if f[1] == "right"])

    def of(self, e, bind=None):
        S, k = self.S, e[0]
        if k == "num":
            return self.val(e[1])
        if k == "int":
            return S.Integer(e[1])
        if k == "sym":
            if bind and e[1] in bind:
                return bind[e[1]]
            if e[1] == "x":
                return self.x
            if e[1] == "n":
                return self.n
            if e[1] == "e":
                return S.E
            if e[1] in self.ex.vals:
                return self.of(self.ex.vals[e[1]])
            if e[1] in self.ex.seek:
                return self.sought(e[1])
            raise Unsure
        if k in ("add", "sub", "mul", "div", "pow"):
            a, b = self.of(e[1], bind), self.of(e[2], bind)
            if k == "div" and b == 0:
                raise Unsure
            return a + b if k == "add" else a - b if k == "sub" else a * b if k == "mul" else a / b if k == "div" else a ** b
        if k == "neg":
            return -self.of(e[1], bind)
        if k == "abs":
            return S.Abs(self.of(e[1], bind))
        if k == "root":
            return S.root(self.of(e[1], bind), self.of(e[2], bind) if e[2] else 2)
        if k == "pi":
            return S.pi
        if k == "oo":
            return S.oo
        if k == "fn":
            if e[2][0] == "ang":
                return self.angle(e[1], e[2][1])
            return {"cos": S.cos, "sin": S.sin, "tan": S.tan, "ln": S.log, "log": S.log, "exp": S.exp, "arccos": S.acos, "arcsin": S.asin}[e[1]](self.of(e[2], bind))
        if k == "call":
            return self.f(e[1], e[3]).subs(self.x, self.of(e[2], bind))
        if k == "seq":
            return self.seq(e[1], e[2], bind)
        if k == "seqat":
            return self._nth(e[1], e[2])
        if k == "len":
            if e[1] not in self.L:
                raise Unsure
            return self.L[e[1]]
        if k == "lim" and e[1] == "n":
            if e[4][0] != "seq" or e[4][2] != ("sym", "n") or self.of(e[2]) != S.oo:
                raise Unsure
            return S.limit(self.closed(e[4][1]), self.n, S.oo)
        if k == "lim":
            x = S.Symbol(e[1], real=True)
            y = self.of(e[4], {e[1]: x})
            return S.limit(y, x, self.of(e[2]), {"+": "+", "-": "-"}.get(e[3], "+" if self.of(e[2]) not in (S.oo, -S.oo) and S.limit(y, x, self.of(e[2]), "+") == S.limit(y, x, self.of(e[2]), "-") else self._both(e, y, x)))
        raise Unsure

    def sought(self, name):
        """The number that makes a sequence geometric or arithmetic."""
        if name not in self.sure:
            S = self.S
            self.sure[name] = a = S.Symbol(f"sought_{name}")
            one, other = self.ex.seek[name]
            u = [q for q in (self.n, *self.u.values())]
            z = S.expand(self.of(one) - self.of(other))
            u = [q for q in (self.n, *self.u.values()) if z.has(q)] or u[:1]
            got = S.solve(S.Poly(z, *u).coeffs(), a, dict=True)
            del self.sure[name]
            if len(got) != 1:
                raise Unsure
            self.sure[name] = got[0][a]
        return self.sure[name]

    def _both(self, e, y, x):
        if self.of(e[2]) in (self.S.oo, -self.S.oo):
            return "+-"
        raise Unsure                            # the two sides do not agree

    def f(self, name, d=0):
        if name not in self.ex.defs:
            raise Unsure
        v, e = self.ex.defs[name]
        y = self.of(e, {v: self.x})
        return self.S.diff(y, self.x, d) if d else y

    def seq(self, name, x, bind=None):
        s = self.ex.seqs.get(name)
        i = _index(x, self.ex.slots) if s or name in self.ex.sums else None
        if name in self.ex.sums and isinstance(i, int):
            who, first, more = self.ex.sums[name]
            return self.S.Add(*[self._nth(who, k) for k in range(first, i + more + 1)])
        if not s:
            raise Unsure
        if "n" in s:                            # V_n = U_n - 3
            if i == "n":
                return self.of(s["n"], bind)
            if i == "n+1":
                return self.of(_shift(s["n"]), {**(bind or {}), "n": self.n + 1})
            return self.of(_at(s["n"], i), {"n": self.S.Integer(i), **(bind or {})})
        if i == "n":
            return self.u.setdefault(name, self.S.Symbol(f"{name}_n"))
        if "n+1" not in s:
            if i in s:
                return self.of(s[i])
            raise Unsure
        if i == "n+1":
            return self.of(s["n+1"], bind)
        return self._nth(name, i)

    def _nth(self, name, i):
        s = self.ex.seqs.get(name) or {}
        if "n" in s:
            return self.of(_at(s["n"], i), {"n": self.S.Integer(i)})
        if i in s:
            return self.of(s[i])
        if "n+1" not in s:
            raise Unsure
        first = min((k for k in s if isinstance(k, int)), default=None)
        if first is None or i < first or i > first + 12:
            raise Unsure
        v, u = self.of(s[first]), self.u.setdefault(name, self.S.Symbol(f"{name}_n"))
        step = self.of(s["n+1"])
        for k in range(first, i):
            v = self.S.nsimplify(step.subs({u: v, self.n: k}))
        return v

    def step(self, name, kind):
        """The ratio or the difference of a sequence, when it has one."""
        S = self.S
        a, b = self.seq(name, ("sym", "n")), self.seq(name, ("add", ("sym", "n"), ("num", _ONE)))
        q = S.simplify(b / a if kind == "geo" else b - a)
        if q.free_symbols & {self.n, *self.u.values()}:
            raise Unsure
        return q

    def closed(self, name):
        """The general term, from the sequence that is known to be geometric or arithmetic."""
        S = self.S
        if name in self.ex.sums:
            who, first, more = self.ex.sums[name]
            k = S.Symbol("k", integer=True, nonnegative=True)
            y = S.expand(S.simplify(S.summation(self.closed(who).subs(self.n, k), (k, first, self.n + more))))
            if y.has(S.Sum, S.Piecewise):
                raise Unsure
            return y
        known = [(f[2], f[1] if f[1] in ("geo", "ari") else f[3]) for f in self.ex.facts if f[1] in ("geo", "ari", "known")]
        for who, kind in known:
            q, first = self.step(who, kind), None
            for k in range(0, 3):
                try:
                    first = k, self._nth(who, k)
                    break
                except Unsure:
                    continue
            if not first:
                continue
            k, v = first
            y = v * q ** (self.n - k) if kind == "geo" else v + (self.n - k) * q
            if who == name:
                return y
            u = self.u.get(name) or (self.seq(name, ("sym", "n")) if "n" not in self.ex.seqs.get(name, {}) else None)
            me = self.seq(who, ("sym", "n"))
            if u is not None and me.has(u):
                got = S.solve(S.Eq(me, y), u)
                if len(got) == 1:
                    return S.expand(got[0]) if kind == "ari" else got[0]
        raise Unsure

    def d(self, a, b):
        return self.L.get("".join(sorted(a + b)))

    def _put(self, a, b, v):
        k = "".join(sorted(a + b))
        if k not in self.L and v is not None:
            self.L[k] = v
            return True
        return False

    def _geometry(self, right):
        S, ex = self.S, self.ex
        ok = lambda *v: all(q is not None for q in v)
        for a, b in ex.same:
            if ok(self.d(*a)) != ok(self.d(*b)):
                self._put(*(b if ok(self.d(*a)) else a), self.d(*a) or self.d(*b))
        right = list(dict.fromkeys(right))
        for h, c, ab in ex.feet:                # the height makes two right angles
            right += [(ab[0] + h + c, h), (ab[1] + h + c, h)]
        for _ in range(6):
            new = False
            for t, c in right:
                a, b = [q for q in t if q != c][:2]
                h, p, q = self.d(a, b), self.d(a, c), self.d(b, c)
                if ok(p, q) and h is None:
                    new |= self._put(a, b, S.sqrt(p ** 2 + q ** 2))
                elif ok(h, p) and q is None:
                    new |= self._put(b, c, S.sqrt(h ** 2 - p ** 2))
                elif ok(h, q) and p is None:
                    new |= self._put(a, c, S.sqrt(h ** 2 - q ** 2))
            for m, a, b in ex.mids:
                v = self.d(a, b)
                if v is not None:
                    new |= self._put(m, a, v / 2) | self._put(m, b, v / 2)
                    for t, c in right:          # the middle of the longest side of a right triangle
                        if set(t) == {a, b, c} and c not in (a, b):
                            new |= self._put(m, c, v / 2)
                elif ok(self.d(m, a) or self.d(m, b)):
                    new |= self._put(a, b, 2 * (self.d(m, a) or self.d(m, b)))
            for h, c, (a, b) in ex.feet:
                z, p, q = self.d(a, b), self.d(a, c), self.d(b, c)
                if ok(z, p, q):
                    y = S.simplify((p ** 2 + z ** 2 - q ** 2) / (2 * z))
                    new |= self._put(a, h, y) | self._put(b, h, S.simplify(z - y))
                    new |= self._put(c, h, S.simplify(p * q / z) if any(set(t) == {a, b, c} and k == c for t, k in right) else S.sqrt(S.simplify(p ** 2 - y ** 2)))
            if not new:
                return

    def angle(self, f, name):
        a, o, b = name
        p, q, r = self.d(o, a), self.d(o, b), self.d(a, b)
        if None in (p, q, r):
            raise Unsure
        c = self.S.simplify((p ** 2 + q ** 2 - r ** 2) / (2 * p * q))
        s = self.S.sqrt(self.S.simplify(1 - c ** 2))
        if f not in ("cos", "sin", "tan"):
            raise Unsure
        return c if f == "cos" else s if f == "sin" else self.S.simplify(s / c)


def _shift(e):
    """The same expression one step later: U_n becomes U_{n+1}."""
    if e[0] == "seq":
        if e[2] != ("sym", "n"):
            return e
        return ("seq", e[1], ("add", ("sym", "n"), ("num", _ONE)))
    return tuple(_shift(x) if isinstance(x, tuple) else x for x in e)


def _at(e, i):
    if e[0] == "seq":
        return ("seqat", e[1], i) if e[2] == ("sym", "n") else e
    return tuple(_at(x, i) if isinstance(x, tuple) else x for x in e)


_ONE = -1                                       # the 1 of "n + 1": not a number of the text


# ------------------------------------------------------------ writing the results
def tex(v, lang="fr") -> str:
    S = _S()
    if v == S.oo:
        return "+\\infty"
    t = S.latex(v, ln_notation=True)
    t = re.sub(r"\\left(?=[(\[|])|\\right(?=[)\]|])", "", t).replace("\\infty", "\\infty ")
    t = re.sub(r"(\d+)\^\{- n\}", r"\\left(\\frac{1}{\1}\\right)^{n}", t)
    if lang != "en":
        t = re.sub(r"(?<=\d)\.(?=\d)", "{,}", t)
    return t.replace("\\infty ", "\\infty").strip()


def places(s, lang="fr") -> str:
    """A set of numbers as it is written in class."""
    S = _S()
    sep = "," if lang == "en" else ";"
    if s is S.S.EmptySet or s == S.S.EmptySet:
        return "\\emptyset"
    if s == S.S.Reals:
        return "\\mathbb{R}"
    if isinstance(s, S.FiniteSet):
        return "\\left\\{" + sep.join(tex(v, lang) for v in sorted(s, key=lambda v: float(v))) + "\\right\\}"
    if isinstance(s, S.Interval):
        a = tex(s.start, lang) if s.start != -S.oo else "-\\infty"
        b = tex(s.end, lang) if s.end != S.oo else "+\\infty"
        if lang == "en":
            return "\\left" + ("(" if s.left_open else "[") + a + sep + b + "\\right" + (")" if s.right_open else "]")
        return "\\left" + ("]" if s.left_open else "[") + a + sep + b + "\\right" + ("[" if s.right_open else "]")
    if isinstance(s, S.Union):
        return "\\cup".join(places(q, lang) for q in (sorted(s.args, key=str) if s.has(S.ImageSet) else sorted(s.args, key=lambda q: float(q.inf) if q.inf != -S.oo else -1e99)))
    if isinstance(s, S.Complement) and isinstance(s.args[1], S.FiniteSet):
        return places(s.args[0], lang) + "\\setminus" + places(s.args[1], lang)
    if isinstance(s, S.ImageSet):
        k, y = S.Symbol("k", integer=True), s.lamda.expr.subs(s.lamda.variables[0], S.Symbol("k", integer=True))
        if s.base_sets != (S.S.Integers,) or not (y.is_polynomial(k) and S.degree(y, k) == 1) or y.atoms(S.Function):
            raise Unsure
        turn, first = S.Poly(y, k).all_coeffs()
        by = tex(turn / S.pi, lang) if (turn / S.pi).is_rational else None
        shown = f"{tex(first, lang)}+" * (first != 0) + (f"{'' if by == '1' else by}k\\pi" if by else tex(turn * k, lang))
        return "\\left\\{" + shown + ",\\ k\\in\\mathbb{Z}\\right\\}"
    raise Unsure


WORDS = {"fr": {"true": "Vérifié avec ces nombres.", "right": "donc le triangle est rectangle en", "sign": ("$%s>0$ sur $%s$", "$%s<0$ sur $%s$"), "none": "Pas de solution.", "write": "(à rédiger)", "ari": "pas arithmétique", "geo": "pas géométrique"},
         "en": {"true": "Checked with these numbers.", "right": "so the triangle is right-angled at", "sign": ("$%s>0$ on $%s$", "$%s<0$ on $%s$"), "none": "No solution.", "write": "(to be written)", "ari": "not arithmetic", "geo": "not geometric"},
         "ar": {"true": "تم التثبت بهذه الأعداد.", "right": "إذن المثلث قائم في", "sign": ("$%s>0$ على $%s$", "$%s<0$ على $%s$"), "none": "لا يوجد حل.", "write": "(يحرر)", "ari": "ليست حسابية", "geo": "ليست هندسية"}}


def _simple(v):
    S = _S()
    try:
        w = S.radsimp(S.simplify(v))
    except Exception:
        w = v
    return w


def _reals(expr, sign, x):
    S = _S()
    expr = S.together(S.simplify(expr))
    if sign == "=":
        r = S.solveset(expr, x, S.S.Reals)
        if isinstance(r, S.ImageSet) or isinstance(r, S.Union) and all(isinstance(q, S.ImageSet) for q in r.args):
            return r
        if isinstance(r, (S.ConditionSet, S.ImageSet)) or r.has(S.ImageSet, S.ConditionSet):
            raise Unsure
        if isinstance(r, S.FiniteSet) and not all(v.is_real for v in r):
            raise Unsure
        return S.FiniteSet(*[_simple(v) for v in r]) if isinstance(r, S.FiniteSet) else r
    r = S.solveset({"<": expr < 0, ">": expr > 0, "<=": expr <= 0, ">=": expr >= 0}[sign], x, S.S.Reals)
    if r.has(S.ConditionSet, S.ImageSet):
        raise Unsure
    return r


def answers(ex: Exercise, val, soft=False) -> tuple[list, list]:
    """What the program can work out: ([(line, text)], [the values, to compare how simple they are]). soft: the rest is marked as still to be written."""
    w, out, raw = World(ex, val), [], []
    for part in (*(("ask", x) for x in ex.asks), *(("fact", x) for x in ex.facts)):
        try:
            a, b = _answer(ex, val, w, *part)
            out, raw = out + a, raw + b
        except Exception as e:
            if not soft:
                raise
            if isinstance(e, MemoryError):
                raise
            out.append((part[1][0], None))
    todo = {n for n, t in out if t is None} | set(ex.open)
    say = WORDS.get(ex.lang, WORDS["fr"])["write"]
    out = [x for x in out if x[1] is not None] + [(n, say) for n in sorted(todo)]
    return sorted(out, key=lambda x: x[0]), raw


def _answer(ex, val, w, part, item) -> tuple[list, list]:
    S = _S()
    say, out, raw = WORDS.get(ex.lang, WORDS["fr"]), [], []
    for n, kind, *a in [item] if part == "ask" else []:
        if kind == "value":
            e, name = a
            v = w.closed(e[1]) if e[0] == "seq" and e[2] == ("sym", "n") else _simple(w.of(e))
            if v.has(S.nan, S.zoo) or not v.free_symbols <= {w.x, w.n, *w.u.values()}:
                raise Unsure
            if e[0] == "call" and e[2] == ("sym", "x"):
                v = S.expand(v) if v.is_polynomial(w.x) else v
            left = _now(name, ex, val) if not re.fullmatch(r"[A-Za-z]{1,2}", name) else name
            shown = tex(v, ex.lang)
            out.append((n, f"${left}={shown}$" if left.replace(" ", "") != shown.replace(" ", "") else f"${shown}$"))
            raw.append(v)
        elif kind == "solve":
            l, sign, r = a
            free = (w.of(l) - w.of(r)).free_symbols
            if free - {w.x}:
                raise Unsure
            s = _reals(w.of(l) - w.of(r), sign, w.x)
            out.append((n, say["none"] if s == S.S.EmptySet else f"$S={places(s, ex.lang)}$"))
            raw.append(s)
        elif kind == "domain":
            from sympy.calculus.util import continuous_domain
            s = continuous_domain(w.f(a[0]), w.x, S.S.Reals)
            out.append((n, f"$D_{{{a[0]}}}={places(s, ex.lang)}$"))
            raw.append(s)
        elif kind == "seek":
            v = _simple(w.of(("sym", a[0])))
            out.append((n, f"${a[0]}={tex(v, ex.lang)}$"))
            raw.append(v)
        elif kind == "sign":
            y = w.f(a[0])
            up, down = _reals(y, ">", w.x), _reals(y, "<", w.x)
            t = [say["sign"][i] % (f"{a[0]}(x)", places(s, ex.lang)) for i, s in ((0, up), (1, down)) if s != S.S.EmptySet]
            zero = _reals(y, "=", w.x)
            if isinstance(zero, S.FiniteSet) and len(zero):
                t.append(", ".join(f"${a[0]}({tex(v, ex.lang)})=0$" for v in sorted(zero, key=float)))
            out.append((n, " ; ".join(t)))
            raw.append(up)
        elif kind == "deriv":
            y = _simple(S.diff(w.f(a[0]), w.x))
            y = S.expand(y) if y.is_polynomial(w.x) else y
            out.append((n, f"${a[0]}'(x)={tex(y, ex.lang)}$"))
            raw.append(y)
        elif kind in ("expand", "factor"):
            y = w.of(a[0])
            z = S.expand(y) if kind == "expand" else S.factor(y)
            out.append((n, f"${_now(a[1], ex, val)}={tex(z, ex.lang)}$"))
            raw.append(z)
        elif kind == "base":
            v = int(val(a[0]))
            t = {2: f"{v:b}", 16: f"{v:X}", 8: f"{v:o}"}[a[1]]
            out.append((n, f"${v}_{{10}}=\\mathtt{{{t}}}_{{{a[1]}}}$"))
            raw.append(S.Integer(v))
    for n, kind, *a in [item] if part == "fact" else []:
        if kind == "right":
            t, c = a
            p, q = [k for k in t if k != c][:2]
            A, B, Z = w.d(c, p), w.d(c, q), w.d(p, q)
            if None in (A, B, Z):
                raise Unsure
            out.append((n, f"${c}{p}^2+{c}{q}^2={tex(A ** 2)}+{tex(B ** 2)}={tex(_simple(A ** 2 + B ** 2))}={p}{q}^2$, {say['right']} {c}."))
        elif kind in ("geo", "ari"):
            q = w.step(a[0], kind)
            out.append((n, f"$V_{{n+1}}={tex(q, ex.lang)}V_n$".replace("V", a[0]) if kind == "geo" else f"$V_{{n+1}}-V_n={tex(q, ex.lang)}$".replace("V", a[0])))
        elif kind == "neither":
            u = [w._nth(a[0], k) for k in range(3)]
            for k in a[1]:
                p, q = (u[1] - u[0], u[2] - u[1]) if k == "ari" else (u[1] / u[0], u[2] / u[1])
                l, r = (f"{a[0]}_1-{a[0]}_0", f"{a[0]}_2-{a[0]}_1") if k == "ari" else (f"\\frac{{{a[0]}_1}}{{{a[0]}_0}}", f"\\frac{{{a[0]}_2}}{{{a[0]}_1}}")
                out.append((n, f"${l}={tex(p, ex.lang)}\\neq {r}={tex(q, ex.lang)}$ : {say[k]}"))
        elif kind not in ("known", "quiet"):
            out.append((n, say["true"]))
    for c, name in ex.primes.values():
        out = [(n, re.sub(rf"\b{c}(?=\s*_)", lambda _, name=name: name, t)) for n, t in out]
    return out, raw


def _now(t: str, ex, val) -> str:
    """A piece of the text of the question, with the numbers of now."""
    m = next((s for s in [ex.text.find(t)] if s >= 0), None)
    if m is None:
        return t
    return _write(ex, val, m, m + len(t))


def _write(ex, val, a=0, b=None) -> str:
    """The text with these values in the places of its numbers."""
    b = len(ex.text) if b is None else b
    cuts, dens = [], {s.den for s in ex.slots if s.den is not None and s.kind == "whole"}
    for i, s in enumerate(ex.slots):
        if i in dens:
            continue
        v = Fraction(int(_S().Rational(val(i)).p), int(_S().Rational(val(i)).q))
        if s.kind == "whole":                   # a fraction of two numbers is one number
            d = ex.slots[s.den]
            if v == s.v / d.v:
                continue
            cuts.append((*s.span, str(v.numerator) if v.denominator == 1 else f"\\frac{{{v.numerator}}}{{{v.denominator}}}"))
        elif v != s.v:
            cuts.append((s.a, s.b, _as(v, s.raw)))
    out, at = [], a
    for p, q, t in sorted(cuts):
        if p >= a and q <= b:
            out += [ex.text[at:p], t]
            at = q
    return "".join(out) + ex.text[at:b]


def _as(v: Fraction, raw: str) -> str:
    if v.denominator == 1 and not re.search(r"[.,]", raw):
        return str(v.numerator)
    m = re.search(r"([.,])(\d+)$", raw)
    return f"{float(v):.{len(m[2]) if m else 2}f}".replace(".", m[1] if m else ",")


# ------------------------------------------------------------ other numbers
def _rank(v) -> tuple:
    """How simple a result is: how many parts, what kind of numbers, how large they are."""
    S = _S()
    if isinstance(v, S.Set):
        if v.has(S.ImageSet):
            raise Unsure
        if isinstance(v, S.FiniteSet):
            r = [_rank(q) for q in v] or [(0, 0, 0)]
            return (len(v), max(q[1] for q in r), max(q[2] for q in r))
        ends = [q for q in v.boundary] if v not in (S.S.Reals, S.S.EmptySet) else []
        r = [_rank(q) for q in ends] or [(0, 0, 0)]
        return (10 + len(ends) + (100 if v == S.S.Reals else 0), max(q[1] for q in r), max(q[2] for q in r))
    big = max([abs(int(q)) for q in v.atoms(S.Integer)] + [abs(int(k)) for q in v.atoms(S.Rational) for k in (q.p, q.q)] or [0])
    if v.free_symbols:                          # as many terms, or as many factors, as before
        return (50 + len(v.args) + (30 if v.is_Mul else 0), 0 if all(q.is_Integer for q in v.atoms(S.Number)) else 1, big)
    if v.is_Integer:
        return (1, 0, big)
    if v.is_Rational:
        return (1, 1 if v.q <= 12 else 2 if v.q <= 60 else 4, big)
    if v.is_infinite:
        return (1, 0 if v > 0 else .5, 0)
    r = [q.base for q in v.atoms(S.Pow) if q.exp == S.Rational(1, 2)]
    return (1, 3 if all(q.is_Integer for q in r) and S.count_ops(v) < 9 else 5, big)


def _as_simple(new: list, old: list) -> bool:
    return len(new) == len(old) and all(a[0] == b[0] and a[1] <= max(b[1], .9 if b[1] else 0) and a[2] <= max(60 if a[1] < 3 else 40, 3 * b[2]) for a, b in zip(new, old))


def check(text: str, lang="fr", soft=False) -> Exercise:
    """The exercise, understood and true. Says what stands in the way otherwise. soft: without the sentences that stand in the way."""
    ex = Exercise(text, lang, soft)
    for s in ex.slots:                          # a fraction in a claim is found again as a whole
        if s.role == "claim" and s.den is not None and s.span:
            s.kind = "whole"
            ex.slots[s.den].fixed = True
    val, bad = _first(ex), set()
    w = World(ex, val)
    for f in ex.facts:
        try:
            _holds(ex, w, f)
        except Exception as e:
            if not soft:
                raise Unsure(ex._quote(f[0], ex.rows[f[0]])) if isinstance(e, Unsure) and not str(e) else e from None
            bad.add(f[0])
    if bad:
        ex.open += bad
        ex.facts = [f for f in ex.facts if f[0] not in bad]
        ex.asks = [a for a in ex.asks if a[0] not in bad or a[1] != "seek"]
    return ex


def _holds(ex, w, fact) -> None:
    """Whether a statement of the exercise is true with these numbers."""
    S, (n, kind, *a) = _S(), fact
    if kind in ("equal", "quiet"):
        if S.simplify(w.of(a[0]) - w.of(a[1])) != 0:
            raise Unsure
    elif kind == "right":
        t, c = a
        p, q = [k for k in t if k != c][:2]
        A, B, Z = w.d(c, p), w.d(c, q), w.d(p, q)
        if None in (A, B, Z) or "".join(sorted(p + q)) not in ex.lens or S.simplify(A ** 2 + B ** 2 - Z ** 2) != 0:
            raise Unsure
    elif kind in ("geo", "ari"):
        w.step(a[0], kind)
    elif kind == "same":
        if w.d(*a[0]) is None or w.d(*a[1]) is None or S.simplify(w.d(*a[0]) - w.d(*a[1])) != 0:
            raise Unsure
    elif kind == "neither":
        u = [w._nth(a[0], k) for k in range(3)]
        if "ari" in a[1] and S.simplify(u[2] - 2 * u[1] + u[0]) == 0 or "geo" in a[1] and S.simplify(u[2] * u[0] - u[1] ** 2) == 0 or 0 in u[:2]:
            raise Unsure


def _first(ex):
    S = _S()

    def val(i):
        if i == _ONE:
            return S.Integer(1)
        s = ex.slots[i]
        return S.Rational(s.v.numerator, s.v.denominator) / (S.Rational(ex.slots[s.den].v.numerator, ex.slots[s.den].v.denominator) if s.kind == "whole" else 1)

    def ask(i):                                 # the lower number of a whole fraction counts as one
        return S.Integer(1) if i in dens else val(i)
    dens = {s.den for s in ex.slots if s.kind == "whole"}
    return ask


def work_out(text: str, lang="fr") -> dict:
    """The answers with the numbers as they are. part: some of them are left to the teacher."""
    try:
        ex = check(text, lang)
        got, _ = answers(ex, _first(ex))
        return {"answer": _lines(ex, got), "why": "", "part": False}
    except Exception as e:
        return {"answer": _some(text, lang), "why": str(e) or type(e).__name__, "part": True}


def _some(text, lang) -> str:
    """The answers that can be worked out, when a part of the exercise is not understood. Nothing at all rather than only empty places."""
    try:
        ex = check(text, lang, True)
        got, _ = answers(ex, _first(ex), True)
        return _lines(ex, got) if any(t not in {WORDS[k][w] for k in WORDS for w in ("write", "true")} for _, t in got) else ""
    except Exception:
        return ""


def _lines(ex, got) -> str:
    out, last = [], ""
    for n, g in itertools.groupby(got, key=lambda x: x[0]):
        t, lab = " ; ".join(x[1] for x in g).replace(". ; ", ". "), ex.lines[n]
        deep = lab.startswith("\t")
        if deep and last != (top := next((ex.lines[k].strip() for k in range(n, -1, -1) if ex.lines[k] and not ex.lines[k].startswith("\t")), "")):
            last = top                          # "2)" alone on its line in the exercise: say it once here too
            if not any(k[0] < n and ex.lines[k[0]].strip() == top for k in got):
                lab = f"{top} {lab.strip()}" if top else lab
                deep = False
        out.append(("\t" if deep else "") + (lab.strip() + " " if lab.strip() else "") + t)
    return "\n".join(out)


def vary(text: str, lang="fr", seed=0, avoid=(), limit=14.0) -> dict:
    """Another exercise of the same kind: {text, answer, first, changed, why}. first: the answers of the exercise as it was."""
    try:
        ex = check(text, lang)
        val = _first(ex)
        got, ranks = answers(ex, val)
        first = _lines(ex, got)
    except Exception as e:
        some = _some(text, lang)
        return {"text": text, "answer": some, "first": some, "changed": [], "why": str(e) or type(e).__name__}
    same = {"text": text, "answer": first, "first": first, "changed": []}
    try:
        new = _search(ex, val, ranks, random.Random(seed), {text, *avoid}, time.monotonic() + limit)
    except Unsure as e:
        return {**same, "why": str(e) or "?"}
    if not new:
        return {**same, "why": "none"}
    t, now, got = new
    lab = lambda v, s: _as(Fraction(int(v.p), int(v.q)), s.raw) if s.kind != "whole" else str(v)
    dens = {s.den for s in ex.slots if s.kind == "whole"}
    return {"text": t, "answer": _lines(ex, got), "first": first, "changed": [[lab(val(i), s), lab(now(i), s)] for i, s in enumerate(ex.slots) if i not in dens and now(i) != val(i)], "why": ""}


def _search(ex, val, was, rnd, avoid, end):
    AUX = _S().Symbol("aux")
    S, ranks, best, found = _S(), [_rank(v) for v in was], None, 0
    dens = {s.den for s in ex.slots if s.kind == "whole"}
    below = {s.den for s in ex.slots if s.den is not None}
    free = [i for i, s in enumerate(ex.slots) if i not in dens and s.role != "claim" and not s.fixed and s.v != 0 and s.kind != "point" and (s.v != 1 or not s.times and s.den is None and i not in below)]
    held = [i for i, s in enumerate(ex.slots) if i not in dens and s.role == "claim" and not s.fixed]
    if not free:
        raise Unsure("none")
    sign = {i: S.Symbol(f"s{i}", positive=True) for i in [*free, *held]}
    now = lambda i: sign.get(i, val(i))
    rules, left = [], list(held)
    for n, kind, *a in ex.facts:                # each claim gives the numbers in it, from the numbers of the question
        w = World(ex, now)
        if kind == "right":
            t, c = a
            p, q = [k for k in t if k != c][:2]
            eqs = [w.d(c, p) ** 2 + w.d(c, q) ** 2 - w.d(p, q) ** 2]
        elif kind == "same":
            eqs = [w.d(*a[0]) - w.d(*a[1])]
        elif kind in ("known", "neither"):
            continue
        elif kind in ("geo", "ari"):
            u, v = w.seq(a[0], ("sym", "n")), w.seq(a[0], ("add", ("sym", "n"), ("num", _ONE)))
            run = [q for q in (w.n, *w.u.values()) if (u + v).has(q)]
            try:
                eqs = S.Poly(S.numer(S.together(S.expand(v - (AUX * u if kind == "geo" else u + AUX)))), *run).coeffs()
            except S.PolynomialError:
                raise Unsure(ex._quote(n, ex.rows[n])) from None
        else:
            z = S.numer(S.together(S.expand(w.of(a[0]) - w.of(a[1]))))
            run = [v for v in (w.x, w.n, *w.u.values()) if z.has(v)]
            try:
                eqs = S.Poly(z, *run).coeffs() if run else [z]
            except S.PolynomialError:
                raise Unsure(ex._quote(n, ex.rows[n])) from None
        done = dict((v, r) for v, r in rules)
        eqs = [S.simplify(q.subs(done)) for q in eqs]
        eqs = [q for q in eqs if q != 0]
        if not eqs:
            continue
        have = set().union(*(q.free_symbols for q in eqs))
        want = [sign[i] for i in left if sign[i] in have] + [AUX] * (AUX in have)
        if not want:                            # the claim speaks of the given numbers only: one of them follows from the others
            want = sorted((v for v in have if v in sign.values() and v not in done), key=lambda v: -float(val(int(v.name[1:]))))[:1]
            free = [i for i in free if sign[i] not in want]
        start = {v: val(i) for i, v in sign.items()}
        way, given = None, [v for v in sorted(have - set(want) - {AUX}, key=lambda v: -int(v.name[1:])) if v in sign.values() and v not in done and int(v.name[1:]) in free]
        for more in [[], *[[v] for v in given]]:        # a claim may tie the numbers of the question to each other too
            for sol in S.solve(eqs, want + more, dict=True):
                if set(sol) == set(want + more) and all(v == AUX or abs(complex(S.N(sol[v].subs(start))) - float(start[v])) < 1e-9 for v in sol):
                    way = {v: q for v, q in sol.items() if v != AUX}
                    break
            if way is not None:
                free = [i for i in free if sign[i] not in more]
                want = [v for v in want + more if v != AUX]
                break
        if way is None:
            raise Unsure(ex._quote(n, ex.rows[n]))
        rules += [(v, way[v]) for v in want]
        left = [i for i in left if sign[i] not in want]
    if left:                                    # a number in a claim that nothing decides
        raise Unsure("none")
    names = [sign[i] for i in free]
    fast = [(v, S.lambdify(names, r, "math")) for v, r in rules]
    index = {v: i for i, v in sign.items()}
    row = [ex.text.count("\n", 0, ex.slots[i].a) for i in free]
    pairs = [(a, b, ex.slots[free[a]].v == ex.slots[free[b]].v) for a in range(len(free)) for b in range(a) if row[a] == row[b]]
    pools = [_pool(ex.slots[i], bool(ex.lens), len(free)) for i in free]
    if not all(pools):
        raise Unsure("none")
    given = [float(World(ex, val).L[k]) for k in ex.lens] or [1.0]
    flat = min(.45, .8 * min(given) / max(given))
    tried, late = set(), 0
    for _ in range(60000):
        if time.monotonic() > end:
            break
        pick = tuple(rnd.choice(p) for p in pools)
        if pick in tried:
            late += 1
            if late > 4000:
                break
            continue
        tried.add(pick)
        if any((pick[a] == pick[b]) != eq for a, b, eq in pairs):      # two different numbers stay different, two equal ones equal
            continue
        olds = [ex.slots[i].v for i in free]
        if sum(p != o for p, o in zip(pick, olds)) < max(1, round(.6 * len(free))):
            continue
        new, ok = {i: S.Rational(p.numerator, p.denominator) for i, p in zip(free, pick)}, True
        for v, f in fast:
            s = ex.slots[index[v]]
            try:
                y = f(*[float(p) for p in pick])
            except (ValueError, ZeroDivisionError, OverflowError, TypeError):
                ok = False
                break
            old = val(index[v])
            if isinstance(y, complex) or not 0 < y < max(40, 4 * float(old)):
                ok = False
                break
            if old.is_Integer and s.kind != "whole":
                if abs(y - round(y)) > 1e-7 or round(y) == 0 or s.times and round(y) == 1 and old != 1:
                    ok = False
                    break
        if not ok:
            continue
        exact = {sign[i]: v for i, v in new.items()}
        for v, r in rules:
            y = S.nsimplify(S.simplify(r.subs(exact)))
            old = val(index[v])
            if not y.is_Rational or y <= 0 or old.is_Integer and not y.is_Integer and ex.slots[index[v]].kind != "whole" or y.q > max(20, 2 * old.q):
                ok = False
                break
            new[index[v]] = exact[v] = y
        if not ok:
            continue
        get = lambda i, new=new: new.get(i, val(i))
        t = _write(ex, get)
        if t in avoid or _ugly(t):
            continue
        try:
            for n, kind, *a in ex.facts:        # nothing is taken on trust: every claim is checked again with the new numbers
                _holds(ex, World(ex, get), (n, kind, *a))
            if not _solid(ex, World(ex, get), flat):
                raise Unsure
            got, raw = answers(ex, get)
        except (Unsure, TypeError, ValueError, NotImplementedError, ZeroDivisionError):
            continue
        if not _as_simple([_rank(v) for v in raw], ranks):
            continue
        again = check(t, ex.lang)               # and the finished text is read once more from the start
        if answers(again, _first(again))[0] != got:
            continue
        same = sum(a == b for a, b in zip(raw, was)) + sum(p == o for p, o in zip(pick, olds)) / (len(olds) + 1)
        rows = [q for q in t.split("\n") if re.search(r"\d", LABEL.sub("", q))]
        same += max([sum(q in o.split("\n") for q in rows) for o in avoid if o != ex.text] or [0]) / (len(rows) + 1)       # and not those of the version beside it
        if best is None or same < best[0]:      # the answers should be others too
            best = (same, t, get, got)
        found += 1
        if best[0] == 0 or found >= 14:
            break
    return best[1:] if best else None


def _solid(ex, w, flat=0.0) -> bool:
    """A triangle must be one: every length positive, and none longer than the two others together."""
    if any(v.is_real is False or not float(v) > 0 for v in w.L.values()):
        return False
    given = [float(w.L[k]) for k in ex.lens]
    if len(given) > 1 and min(given) / max(given) < flat:       # a needle is hard to draw
        return False
    for f in ex.facts:                          # a sequence that is always zero teaches nothing
        if f[1] == "geo" or f[1] == "known" and f[3] == "geo":
            try:
                if w._nth(f[2], 0) == 0 or w.step(f[2], "geo") in (0, 1):
                    return False
            except Unsure:
                continue
    pts = {c for k in w.L for c in k}
    for a, b, c in itertools.combinations(sorted(pts), 3):
        d = [w.d(a, b), w.d(a, c), w.d(b, c)]
        if None not in d:
            d = sorted(map(float, d))
            if d[2] > d[0] + d[1] + 1e-9:
                return False
    return True


def _pool(s: Slot, lengths: bool, n: int) -> list:
    v = s.v
    if v.denominator != 1:                      # 2,5 stays a number with one place
        k = len(re.sub(r".*[.,]", "", s.raw))
        return [Fraction(int(v * 10 ** k) + d, 10 ** k) for d in range(-9, 10) if d and int(v * 10 ** k) + d > 0]
    v = int(v)
    if v >= 100:
        step = 10 if v % 10 == 0 else 5 if v % 5 == 0 else 1
        return [Fraction(q) for q in range(max(step, v - 6 * step if step > 1 else int(.7 * v)), v + 6 * step + 1 if step > 1 else int(1.3 * v) + 1, step)]
    if v >= 20 and not lengths:
        return [Fraction(q) for q in range(max(2, int(.6 * v)), int(1.4 * v) + 1)]
    top = max(16 if lengths else 9, int(1.7 * v))
    return [Fraction(q) for q in range(2 if s.times or lengths else 1, top + 1)]


def _ugly(t: str) -> bool:
    for m in re.finditer(r"\\frac\{(\d+)\}\{(\d+)\}", t):      # 4/6, or 3/1
        a, b = int(m[1]), int(m[2])
        if b == 1 or __import__("math").gcd(a, b) > 1:
            return True
    return False


# ------------------------------------------------------------ questions with a choice
def choices(text: str, title="") -> list[tuple[int, int]]:
    """The lines of each question that are its possible answers, as (first, after the last)."""
    if not QCM.search(fold(f"{title} {text}")):
        return []
    lines, out, i = text.split("\n"), [], 0
    opt = re.compile(r"^\s*([a-hA-H])\s*[).]\s+\S|^\s*[□☐◻○]\s*\S")
    while i < len(lines):
        j = i
        while j < len(lines) and opt.match(lines[j]) and not MODE.search(fold(lines[j])):
            j += 1
        if j - i >= 2:
            out.append((i, j))
        i = max(j, i + 1)
    return out


def mix_choices(text: str, answer: str, rnd, title="") -> tuple[str, str]:
    """The same choices in another order, and the letters of the answers with them."""
    lines, moved = text.split("\n"), []
    for a, b in choices(text, title):
        got = [re.match(r"^(\s*(?:([a-hA-H])\s*[).]\s+|[□☐◻○]\s*))(.*)$", t) for t in lines[a:b]]
        last = [k for k, m in enumerate(got) if re.search(r"\b(?:toutes|aucune|autre reponse|all of|none of|ci dessus|above)\b", fold(m[3]).replace("-", " "))]
        free = [k for k in range(len(got)) if k not in last]
        new = free[:]
        for _ in range(20):
            rnd.shuffle(new)
            if new != free:
                break
        order = new + last if last and last[0] == len(free) else [new[free.index(k)] if k in free else k for k in range(len(got))]
        lines[a:b] = [got[k][1] + got[order[k]][3] for k in range(len(got))]
        lab = next((LABEL.match(lines[k])[1].strip(" ).") for k in range(a - 1, -1, -1) if LABEL.match(lines[k])), "")
        moved.append((lab, {(got[old][2] or "").lower(): got[k][2] for k, old in enumerate(order) if got[k][2]}))
    out = []
    for n, ln in enumerate(answer.split("\n")):
        m = re.match(r"^\s*(?:(\d{1,2})\s*[).:]?\s*)?([a-hA-H])(?=\s*(?:[).:,;]|$))(.*)$", ln)
        turn = next((t for lab, t in moved if m and lab == (m[1] or "")), moved[n][1] if m and not m[1] and n < len(moved) else None)
        out.append(f"{m[1] + ') ' if m[1] else ''}{turn[m[2].lower()]}{m[3]}" if m and turn and m[2].lower() in turn else ln)
    return "\n".join(lines), "\n".join(out)


def order(n: int, rnd) -> list[int]:
    """Another order in which no exercise keeps its place."""
    if n < 2:
        return list(range(n))
    for _ in range(200):
        p = list(range(n))
        rnd.shuffle(p)
        if all(i != q for i, q in enumerate(p)):
            return p
    return [*range(1, n), 0]


# ------------------------------------------------------------ in a process of its own
def _one(job):
    kind, text, lang, seed, avoid = job
    return work_out(text, lang) if kind == "answer" else vary(text, lang, seed, avoid, 9.0)


def run(jobs: list, tick=lambda n: None) -> list:
    """Work through (kind, text, language, seed, texts to avoid). Mathematics can take for ever, so each one has a time limit."""
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    from concurrent.futures import TimeoutError as Late
    from concurrent.futures.process import BrokenProcessPool
    out, pool = [], None
    try:
        for n, j in enumerate(jobs):
            tick(n)
            pool = pool or ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn"))
            try:
                out.append(pool.submit(_one, j).result(timeout=40))
            except (Late, BrokenProcessPool):
                for p in list((pool._processes or {}).values()):
                    p.kill()
                pool.shutdown(wait=False, cancel_futures=True)
                pool = None
                out.append({"text": j[1], "answer": "", "first": "", "changed": [], "why": "time"})
        tick(len(jobs))
        return out
    finally:
        if pool:
            pool.shutdown(wait=False, cancel_futures=True)
