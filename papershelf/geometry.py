"""A figure drawn from the words of an exercise: triangles, squares, points on a segment, midpoints, projections, circles.

A drawing is {pts: {name: [x, y]}, segs: [[a, b, look]], circles: [[centre, radius]], right: [[a, corner, b]]}, with y going up.
Only what the text says is drawn. What is not said (a length, a side) gets a plain shape that the reader can move.
"""
from __future__ import annotations

import math
import re

N = r"[A-Z]"
NUM = r"(?:\d+(?:[.,]\d+)?|\\sqrt\{\d+\}|\d*\\sqrt\{\d+\}|\\frac\{\d+\}\{\d+\})"


def plain(t: str) -> str:
    """The text without the dress of its formulas."""
    t = re.sub(r"\$", "", t).replace("’", "'").replace("−", "-")
    t = re.sub(r"\\(?:overline|mathrm|text|left|right|,|;|quad)\b|\\[,;:! ]", " ", t)
    t = re.sub(r"\\sqrt\s*(\d)(?!\d)", r"\\sqrt{\1}", t)
    t = re.sub(r"\s*=\s*", "=", t)
    return re.sub(r"[ \t]+", " ", t)


def value(s: str) -> float:
    m = re.fullmatch(r"\\frac\{(\d+)\}\{(\d+)\}", s)
    if m:
        return int(m[1]) / max(1, int(m[2]))
    m = re.fullmatch(r"(\d*)\\sqrt\{(\d+)\}", s)
    if m:
        return int(m[1] or 1) * math.sqrt(int(m[2]))
    return float(s.replace(",", "."))


def _foot(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)
    return [a[0] + t * dx, a[1] + t * dy]


def _cross(a, u, b, v):
    d = u[0] * v[1] - u[1] * v[0]
    if abs(d) < 1e-9:
        return None
    t = ((b[0] - a[0]) * v[1] - (b[1] - a[1]) * v[0]) / d
    return [a[0] + t * u[0], a[1] + t * u[1]]


class Figure:
    def __init__(self, text: str):
        self.t = plain(text)
        self.p, self.segs, self.right, self.circles, self.shapes, self.said = {}, [], [], [], [], []
        self.len = {frozenset(m[1]): value(m[2]) for m in re.finditer(rf"(?<![A-Z\\])({N}{N})=({NUM})(?![\d\\])", self.t)}

    # ---------- small helpers ----------
    def dist(self, a, b):
        return self.len.get(frozenset((a, b)))

    def seg(self, a, b, look=""):
        if a != b and not any({a, b} == {s[0], s[1]} for s in self.segs) and not (self.has(a, b) and self._along(a, b)):
            self.segs.append([a, b, look])

    def has(self, *names) -> bool:
        return all(n in self.p for n in names)

    def shape(self, names):
        if names not in self.shapes:
            self.shapes.append(names)
            for a, b in zip(names, names[1:] + names[0]):
                self.seg(a, b)

    def note(self, say):
        if say not in self.said:
            self.said.append(say)

    # ---------- the first shapes ----------
    def triangle(self, names, corner="", kind=""):
        a, b, c = names
        if self.has(a, b, c):
            return self.shape(names)
        if self.p and not self.has(*(n for n in names if n in self.p)):
            return
        if any(n in self.p for n in names):
            return                              # a second triangle on the first one: its new points come from other sentences
        if corner:
            u, v = (n for n in names if n != corner)
            h, x, y = self.dist(u, v), self.dist(corner, u), self.dist(corner, v)
            if h and x and not y and h > x:
                y = math.sqrt(h * h - x * x)
            if h and y and not x and h > y:
                x = math.sqrt(h * h - y * y)
            if kind == "isosceles":
                x = y = x or y or (h / math.sqrt(2) if h else 4)
            x = x or (.75 * y if y else 3)
            y = y or 4 / 3 * x
            self.p.update({corner: [0, 0], u: [0, x], v: [y, 0]})
            self.right.append([u, corner, v])
        else:
            ab, ac, bc = self.dist(a, b), self.dist(a, c), self.dist(b, c)
            if kind == "equilateral":
                ab = ac = bc = ab or ac or bc or 4
            elif kind.startswith("isosceles"):
                top = kind[-1] if kind[-1] in names else a
                u, v = (n for n in names if n != top)
                s, base = self.dist(top, u) or self.dist(top, v) or 5, self.dist(u, v) or 4
                self.p.update({u: [0, 0], v: [base, 0], top: [base / 2, math.sqrt(max(.2, s * s - base * base / 4))]})
                self.note(f"triangle {names}")
                return self.shape(names)
            known = [x for x in (ab, ac, bc) if x]
            ab = ab or (known and 1.15 * max(known)) or 5
            ac, bc = ac or .82 * ab, bc or .9 * ab
            if not abs(ac - bc) < ab < ac + bc:
                return self.note(f"the lengths of {names} cannot make a triangle")
            x = (ab * ab + ac * ac - bc * bc) / (2 * ab)
            self.p.update({a: [0, 0], b: [ab, 0], c: [x, math.sqrt(max(0, ac * ac - x * x))]})
        self.shape(names)
        self.note(f"triangle {names}")

    def quad(self, names, kind):
        a, b, c, d = names
        if self.has(*names):
            return self.shape(names)
        fixed = [n for n in names if n in self.p]
        if not fixed and not self.p:
            w = self.dist(a, b) or self.dist(c, d) or (self.dist(b, c) if kind in ("square", "rhombus") else None) or 4
            h = w if kind == "square" else self.dist(b, c) or self.dist(a, d) or .62 * w
            lean = .35 * h if kind == "parallelogram" else 0
            if kind == "rhombus":
                h, lean = .87 * w, .5 * w
            if kind == "trapezoid":
                self.p.update({a: [0, 0], b: [w, 0], c: [.78 * w, h], d: [.22 * w, h]})
            else:
                self.p.update({a: [0, 0], b: [w, 0], c: [w + lean, h], d: [lean, h]})
            self.shape(names)
            return self.note(f"{kind} {names}")
        if len(fixed) == 3 and kind != "trapezoid":
            n = next(x for x in names if x not in self.p)
            i = names.index(n)
            u, v, w = self.p[names[i - 1]], self.p[names[(i + 1) % 4]], self.p[names[(i + 2) % 4]]
            self.p[n] = [u[0] + v[0] - w[0], u[1] + v[1] - w[1]]
            self.shape(names)
            return self.note(f"{kind} {names}")
        if kind == "square":                    # one side is known: the square goes to the free side
            for i in range(4):
                u, v = names[i], names[(i + 1) % 4]
                if self.has(u, v):
                    (x0, y0), (x1, y1) = self.p[u], self.p[v]
                    dx, dy = x1 - x0, y1 - y0
                    others = [q for k, q in self.p.items() if k not in (u, v)]
                    mx, my = (sum(q[j] for q in others) / max(1, len(others)) for j in (0, 1))
                    s = -1 if (mx - x0) * -dy + (my - y0) * dx > 0 else 1
                    self.p[names[(i + 2) % 4]], self.p[names[(i + 3) % 4]] = [x1 - s * dy, y1 + s * dx], [x0 - s * dy, y0 + s * dx]
                    self.shape(names)
                    return self.note(f"square {names}")

    # ---------- the sentences ----------
    RIGHT = r"(?:rectangle|right[- ]angled|right)"

    def once(self):
        t, P = self.t, self.p
        for m in re.finditer(rf"\b({N}{{3}}) (?:est|is) un?e? (?:triangle|right triangle)([^.;\n]*)|\btriangle ({N}{{3}})\b([^.;\n]*)|\b({N}{{3}}) is an? ([a-z -]*triangle[^.;\n]*)", t):
            names, rest = (m[1], m[2]) if m[1] else (m[3], m[4]) if m[3] else (m[5], m[6])
            r = re.search(rf"{self.RIGHT}[a-zà-ÿ -]*?(?: (?:en|at|in)) ({N})\b", rest)
            i = re.search(rf"(?:isoc[eè]le|isosceles)[a-z ]*?(?: (?:en|at|in|de sommet) ({N})\b)?", rest)
            corner = r[1] if r and r[1] in names else ""
            if len(set(names)) == 3:
                self.triangle(names, corner, "equilateral" if re.search(r"[eé]quilat[eé]ral", rest) else "isosceles" if corner and i else f"isosceles {i[1] or ''}" if i else "")
        for m in re.finditer(rf"\b({N}{{4}})((?:(?:,| et| and) {N}{{4}})*) (?:est|sont|is|are) (?:un|deux|a|an|two)?e?s? ?(carr[eé]s?|squares?|rectangles?|parall[eé]logrammes?|parallelograms?|losanges?|rhombus|trap[eè]zes?)", t):
            kind = next(k for w, k in (("carr", "square"), ("squ", "square"), ("rect", "rectangle"), ("par", "parallelogram"), ("los", "rhombus"), ("rho", "rhombus"), ("trap", "trapezoid")) if m[3].lower().startswith(w))
            for names in re.findall(rf"{N}{{4}}", m[1] + m[2]):
                if len(set(names)) == 4:
                    self.quad(names, kind)
        for m in re.finditer(rf"\b(carr[eé]|square|rectangle|parall[eé]logramme|parallelogram|losange|rhombus|trap[eèé]ze|trapezoid) ({N}{{4}})\b", t):
            kind = next(k for w, k in (("carr", "square"), ("squ", "square"), ("rect", "rectangle"), ("par", "parallelogram"), ("los", "rhombus"), ("rho", "rhombus"), ("trap", "trapezoid")) if m[1].lower().startswith(w))
            if len(set(m[2])) == 4:
                self.quad(m[2], kind)
        for m in re.finditer(rf"\b({N}) (?:est |is |soit |et )*(?:le |un |the |a )?(?:point )?(?:du |de |d'|of |on |sur )(?:la |le |the )?(?:demi-droite|segment|droite|ray|line|side|c[oô]t[eé])? ?([\[(])({N})({N})([\])])((?: (?:tels? que|such that|with|avec|et) {N}{N}=\S+)?)", t):
            n, a, b, ray = m[1], m[3], m[4], m[2] == "[" and m[5] == ")"
            if n in P or not self.has(a, b):
                continue
            (x0, y0), (x1, y1) = P[a], P[b]
            whole = math.dist(P[a], P[b])
            k = self.dist(a, n)
            if k:
                k /= whole
            elif self.dist(b, n):
                k = 1 + self.dist(b, n) / whole if ray and self.dist(b, n) > whole else 1 - self.dist(b, n) / whole
            else:
                k = 1.4 if ray else .4
            P[n] = [x0 + k * (x1 - x0), y0 + k * (y1 - y0)]
            if k > 1:                           # beyond the segment: the line goes on to the point
                self.segs[:] = [s for s in self.segs if {s[0], s[1]} != {a, b}]
                self.seg(a, n)
            self.note(f"{n} on {m[2]}{a}{b}{m[5]}")
        for m in re.finditer(rf"\b({N}) (?:est |is |soit )?(?:le |the )?(?:milieu|midpoint) (?:du segment |de (?:la |le )?segment |of (?:the )?segment |de |of )?\[?({N})({N})\]?", t):
            if m[1] not in P and self.has(m[2], m[3]):
                P[m[1]] = [(P[m[2]][i] + P[m[3]][i]) / 2 for i in (0, 1)]
                self.note(f"{m[1]}, midpoint of {m[2]}{m[3]}")
        for m in re.finditer(rf"\b({N}) (?:est |is )?(?:le |the )?(?:projet[eé] orthogonal|pied de la (?:hauteur|perpendiculaire)|foot of the (?:altitude|perpendicular)|orthogonal projection) (?:du point |de |d'|issue? de |of |from )(?:the point |point )?({N})\b(?: (?:sur|to|on|onto|[aà]) (?:la droite |the line |le segment )?[\[(]?({N})({N})[\])]?)?", t):
            a, b = m[3], m[4]
            if not a:
                other = next((s for s in self.shapes if len(s) == 3 and m[2] in s), "")
                a, b = [n for n in other if n != m[2]] or ("", "")
            if m[1] not in P and a and self.has(m[2], a, b):
                P[m[1]] = _foot(P[m[2]], P[a], P[b])
                self.seg(m[2], m[1], "dash")
                self.right.append([m[2], m[1], a if math.dist(P[a], P[m[1]]) > math.dist(P[b], P[m[1]]) else b])
                self.note(f"{m[1]}, projection of {m[2]} on ({a}{b})")
        for m in re.finditer(rf"\b(perpendiculaire|parall[eè]le|perpendicular|parallel) (?:[aà]|to) (?:la droite |the line )?[(\[]({N})({N})[)\]] (?:passant par|issue de|men[eé]e de|en|through|at) (?:le point |the point )?({N}) (?:coupe|rencontre|meets|cuts) (?:la droite |le segment |the line )?[(\[]({N})({N})[)\]] (?:au point|en|at|in) ({N})\b", t):
            kind, a, b, c, d, e, n = m.groups()
            if n not in P and self.has(a, b, c, d, e):
                u = [P[b][0] - P[a][0], P[b][1] - P[a][1]]
                u = [-u[1], u[0]] if kind.startswith("perp") else u
                x = _cross(P[c], u, P[d], [P[e][0] - P[d][0], P[e][1] - P[d][1]])
                if x:
                    P[n] = x
                    self.seg(c, n)
                    self.segs[:] = [s for s in self.segs if {s[0], s[1]} != {d, e}]
                    far = d if math.dist(P[d], x) > math.dist(P[e], x) else e
                    self.seg(far, n)
                    if kind.startswith("perp") and c in (a, b):
                        self.right.append([n, c, b if c == a else a])
                    self.note(f"{n}, where the {'perpendicular' if kind.startswith('perp') else 'parallel'} through {c} meets ({d}{e})")
        for m in re.finditer(rf"\bcercles? (?:de |of )?(?:(?:centre|center) ({N}) (?:et |and )?(?:de )?(?:(?:rayon|radius) ({NUM})|passant par ({N}))|(?:de )?diam[eè]tre \[?({N})({N})\]?|circonscrit (?:au|[aà] ce) triangle ?({N}{{3}})?)", t):
            if m[4] and self.has(m[4], m[5]):
                a, b = P[m[4]], P[m[5]]
                c = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, math.dist(a, b) / 2]
            elif m[1]:
                if m[1] not in P:
                    if P:
                        continue
                    P[m[1]] = [0, 0]
                r = value(m[2]) if m[2] else math.dist(P[m[1]], P[m[3]]) if m[3] in P else 3
                if m[3] and m[3] not in P:
                    P[m[3]] = [P[m[1]][0] + r, P[m[1]][1]]
                c = [*P[m[1]], r]
            else:
                tri = m[6] or next((s for s in self.shapes if len(s) == 3), "")
                if not tri or not self.has(*tri):
                    continue
                (ax, ay), (bx, by), (cx, cy) = (P[n] for n in tri)
                d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
                if abs(d) < 1e-9:
                    continue
                ux = ((ax**2 + ay**2) * (by - cy) + (bx**2 + by**2) * (cy - ay) + (cx**2 + cy**2) * (ay - by)) / d
                uy = ((ax**2 + ay**2) * (cx - bx) + (bx**2 + by**2) * (ax - cx) + (cx**2 + cy**2) * (bx - ax)) / d
                c = [ux, uy, math.dist((ux, uy), (ax, ay))]
            if c not in self.circles:
                self.circles.append(c)
                self.note("a circle")

    def lines(self):
        """Every line the text names between two points that are drawn."""
        for a, b in re.findall(rf"[(\[]({N})({N})[)\]]", self.t):
            if self.has(a, b) and not self._along(a, b):
                self.seg(a, b)

    def _along(self, a, b) -> bool:
        """Is this line already covered by a longer one?"""
        for s in self.segs:
            p, q = self.p[s[0]], self.p[s[1]]
            if all(abs(math.dist(p, self.p[n]) + math.dist(self.p[n], q) - math.dist(p, q)) < 1e-6 for n in (a, b)):
                return True
        return False


def propose(text: str, whole=False) -> dict | None:
    """The figure of the given part, or with the points that the questions add."""
    given = re.split(r"(?m)^\s*(?:1\s*[).°/]|a\s*\))", text, maxsplit=1)[0]
    f = Figure(text)
    if not whole:
        f.t = plain(given)
    for _ in range(4):
        n = len(f.p), len(f.segs)
        f.once()
        if (len(f.p), len(f.segs)) == n:
            break
    f.lines()
    if len(f.p) < 2 and not f.circles:
        return None
    return {"pts": {k: [round(v, 4) for v in p] for k, p in f.p.items()}, "segs": f.segs, "circles": [[round(v, 4) for v in c] for c in f.circles], "right": f.right, "said": f.said}


ASKS = re.compile(r"figure (?:ci-|suivante|below|opposite|above)|sch[eé]ma ci-|(?:la|the) figure", re.I)


def wanted(text: str) -> bool:
    """Does the text speak of a figure that should be there?"""
    return bool(ASKS.search(text))
