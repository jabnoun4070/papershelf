"""Read a table, say what is in it and choose the charts. Every sentence is computed from the rows."""
from __future__ import annotations

import csv
import io
import math
import re
from collections import Counter
from datetime import date, datetime, time, timedelta

import numpy as np

from . import press
from .press import num

EMPTY = {"", "na", "n/a", "nan", "null", "none", "-", "--", "?", "nd", "n.d.", "#n/a", "missing"}
TARGET = re.compile(r"(^|[_ .-])(true|label|target|gold|truth|actual|reference|expected|class|y|vrai|reel|classe)([_ .-]|$)", re.I)
IDENT = re.compile(r"(^|[_ .-])(id|key|uuid|code|ref|index|num|no|n°|sr no|numero|matricule|cin)\.?$|^(id|index|unnamed)", re.I)
NEVER_NEGATIVE = re.compile(r"\b(age|price|prix|cost|count|quantity|quantite|qty|duration|duree|weight|poids|stock|population|distance|height|size|taille)\b", re.I)
MONTHS = {m: i % 12 + 1 for i, m in enumerate("january february march april may june july august september october november december janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split())}
MAX_ROWS, MAX_COLS = 200_000, 2_000             # a wider one is no table that somebody reads


def read_table(text: str):
    """Rows of a CSV file, whatever its separator."""
    sample = "\n".join(text[:4_000_000].split("\n", 61)[:60])
    best, score = ",", -1.0
    for d in ",;\t|":
        try:
            rows = [r for r in csv.reader(io.StringIO(sample), delimiter=d) if r]
        except csv.Error:
            continue
        if not rows:
            continue
        n = Counter(len(r) for r in rows).most_common(1)[0]
        s = n[1] / len(rows) * math.log(n[0] + .5) if n[0] > 1 else 0
        if s > score:
            best, score = d, s
    csv.field_size_limit(10_000_000)
    out = []
    for r in csv.reader(io.StringIO(text), delimiter=best):
        if any(c.strip() for c in r):
            out.append(r[:MAX_COLS])
        if len(out) > MAX_ROWS:
            break
    return out


def split_header(rows):
    """Lines above the table, the header and the body."""
    if not rows:
        return [], [], []
    filled = lambda r: sum(c not in (None, "") for c in r)
    wide = Counter(filled(r) for r in rows[:200] if filled(r) > 1).most_common()
    width = max((n for n, k in wide if k > 1), default=max((filled(r) for r in rows), default=0))
    top = 0
    while top < min(len(rows) - 1, 25) and filled(rows[top]) < max(2, .6 * width):
        top += 1
    if filled(rows[top]) < 2 and width >= 2:
        top = 0
    head = rows[top]
    texts = [c for c in head if c not in (None, "")]
    named = sum(isinstance(c, str) and number(c) is None for c in texts) >= .7 * len(texts) if texts else False
    body = rows[top + 1:] if named else rows[top:]
    cols = [str(c).strip() if named and c not in (None, "") else f"Column {i + 1}" for i, c in enumerate(head)]
    n = max([len(cols)] + [len(r) for r in body[:2000]])
    cols += [f"Column {i + 1}" for i in range(len(cols), n)]
    seen: Counter = Counter()
    for i, c in enumerate(cols):
        seen[c] += 1
        if seen[c] > 1:
            cols[i] = f"{c} ({seen[c]})"
    body = [list(r) + [None] * (n - len(r)) for r in body]
    keep = [i for i in range(n) if not cols[i].startswith("Column ") or any(r[i] not in (None, "") for r in body)]
    return [" ".join(str(c) for c in r if c not in (None, "")) for r in rows[:top]], [cols[i] for i in keep], [[r[i] for i in keep] for r in body]


def number(v, comma=False):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    if not isinstance(v, str):
        return None
    t = v.strip().replace("\u00a0", "").replace("\u202f", "").replace("−", "-")
    t = re.sub(r"^(?:[€$£]|DT|TND|EUR|USD)\s*|\s*(?:[€$£%]|DT|TND|EUR|USD)$", "", t)
    if not re.fullmatch(r"[-+]?[\d ,.]*\d[\d ,.]*(?:[eE][-+]?\d+)?|[-+]?\d+\.", t):
        return None
    t = t.replace(" ", "")
    if comma and t.count(",") == 1:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?", t):
        t = t.replace(",", "")
    elif t.count(",") == 1 and "." not in t:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


FORMATS = ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d", "%d/%m/%Y", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%m/%d/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m", "%d/%m/%y", "%b %d, %Y", "%d %b %Y")


def when(values):
    """All values as dates, or None."""
    if all(isinstance(v, (datetime, date)) for v in values):
        return [v if isinstance(v, datetime) else datetime(v.year, v.month, v.day) for v in values]
    t = [str(v).strip()[:26] for v in values]
    if not all(re.match(r"\d{1,4}[-/. ]|[A-Z][a-z]{2} \d", x) for x in t[:20]):
        return None
    t = [re.sub(r"(\.\d+)?(Z|[+-]\d\d:?\d\d)?$", "", x) if "T" in x or re.search(r"\d:\d", x) else x for x in t]
    for f in FORMATS:
        try:
            return [datetime.strptime(x, f) for x in t]
        except ValueError:
            continue
    return None


def seconds(values):
    out = []
    for v in values:
        if isinstance(v, time):
            out.append(v.hour * 3600 + v.minute * 60 + v.second)
            continue
        m = re.fullmatch(r"(\d{1,3}):(\d\d):(\d\d)(?:[.,](\d{1,3}))?", str(v).strip())
        if not m:
            return None
        out.append(int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]) + (int(m[4]) / 10 ** len(m[4]) if m[4] else 0))
    return out


class Column:
    def __init__(self, name, raw):
        self.name, self.raw, n = name, raw, len(raw)
        self.full = [i for i, v in enumerate(raw) if v is not None and str(v).strip().lower() not in EMPTY]
        self.missing = n - len(self.full)
        vals = [raw[i] for i in self.full]
        self.text = [str(v).strip() for v in vals]
        self.count = Counter(self.text)
        self.kind, self.x, self.odd, self.percent = "empty", None, [], False
        if not vals:
            return
        comma = sum(bool(re.search(r"\d,\d{1,2}$|\d,\d{4,}$", t)) for t in self.text[:500]) > .3 * min(len(self.text), 500)
        x = [number(v, comma) for v in vals]
        good = sum(v is not None for v in x)
        uniq = len(self.count)
        low = {t.lower() for t in self.count}
        if len(self.count) <= 2 and (low <= {"true", "false"} or low <= {"yes", "no"} or low <= {"oui", "non"}):
            self.kind = "yes or no" if len(low) == 2 else "constant" if len(vals) > 1 else "category"
        elif uniq == 1 and len(vals) > 1:
            self.kind = "constant"
        elif good >= .9 * len(vals) and good:
            self.x = np.full(n, np.nan)
            for i, v in zip(self.full, x):
                if v is not None:
                    self.x[i] = v
            self.odd = [t for t, v in zip(self.text, x) if v is None]
            self.percent = sum(t.endswith("%") for t in self.text[:200]) > .5 * min(len(self.text), 200)
            whole = all(v is None or v == int(v) for v in x)
            years = whole and all(v is None or 1900 <= v <= 2100 for v in x) and re.search(r"year|ann[eé]e|date|\ban\b", name, re.I)
            step = whole and uniq == len(vals) > 5 and np.all(np.diff([v for v in x if v is not None]) > 0) and max(v or 0 for v in x) - min(v or 0 for v in x) < 1.5 * n
            self.kind = "year" if years else "identifier" if IDENT.search(name) and whole or step and (IDENT.search(name) or len(vals) > 20) else "number"
        else:
            d = when(vals[:300])
            d = when(vals) if d else None
            s = None if d else seconds(vals)
            if d:
                self.kind, self.dates = "date", dict(zip(self.full, d))
            elif s:
                self.kind = "clock time"
                self.x = np.full(n, np.nan)
                self.x[self.full] = s
            elif uniq == len(vals) and len(vals) > 8 and (IDENT.search(name) or all(re.fullmatch(r"[\w./:-]*\d[\w./:-]*", t) for t in self.text[:200])):
                self.kind = "identifier"
            elif all(re.match(r"[\[{(].*[\])}]$", t, re.S) for t in self.text[:50]):
                self.kind = "list"
            elif sum(len(t.split()) for t in self.text) / len(self.text) > 5 and uniq > .3 * len(vals):
                self.kind = "text"
            elif uniq <= 40 and (uniq <= .5 * len(vals) or len(vals) <= 40):
                self.kind = "category"
            else:
                self.kind = "label"

    def ok(self):
        return self.x[~np.isnan(self.x)]

    def about(self):
        """What the column holds, in a few words."""
        if self.kind == "empty":
            return "nothing"
        if self.kind == "constant":
            return f"always {press.cut(self.text[0], 150, 8.3)}"
        if self.kind in ("number", "year"):
            v, u = self.ok(), "%" if self.percent else ""
            f = (lambda q: str(int(q))) if self.kind == "year" else num
            return f"{f(v.min())}{u} to {f(v.max())}{u}, median {f(np.median(v))}{u}" if v.min() < v.max() else f(v.min())
        if self.kind == "clock time":
            v = self.ok()
            return f"{timedelta(seconds=int(v.min()))} to {timedelta(seconds=int(v.max()))}"
        if self.kind == "date":
            d = self.dates.values()
            return f"{min(d):%d %b %Y} to {max(d):%d %b %Y}"
        if self.kind in ("category", "yes or no"):
            top = self.count.most_common(4)
            return ", ".join(f"{press.cut(k, 80, 8.3)} ({v:,})" for k, v in top) + (f" and {len(self.count) - 4} more" if len(self.count) > 4 else "")
        if self.kind == "text":
            return f"about {round(sum(len(t.split()) for t in self.text) / len(self.text))} words each"
        return f"{len(self.count):,} different, such as {press.cut(self.text[0], 110, 8.3)}"


def families(cols):
    """Columns with one name and a changing end, such as score_text, score_audio."""
    names = [c.name for c in cols]
    group: dict = {}
    for n in names:
        parts = re.split(r"(?<=[_.:\- ])", n)
        for k in range(len(parts) - 1, 0, -1):
            group.setdefault("".join(parts[:k]), []).append(n)
    taken, out = set(), []
    for head in sorted(group, key=lambda g: (-len(g), g)):
        m = [x for x in group[head] if x not in taken]
        kinds = {c.kind for c in cols if c.name in m}
        if len(m) >= 4 and len(kinds) == 1 and kinds <= {"number", "category", "yes or no"}:
            out.append((head, m))
            taken |= set(m)
    return out


class Table:
    def __init__(self, name, rows, above=()):
        lead, names, body = split_header(rows)
        self.name, self.above, self.body = name, [*above, *lead], body
        self.cols = [Column(n, [r[i] for r in body]) for i, n in enumerate(names)]
        self.n = len(body)
        self.fam = families(self.cols)
        self.facts: list = []           # (weight, sentence)
        self.charts: list = []          # (weight, function, height, caption)
        self.words = Counter()
        if self.n and self.cols:
            self._quality()
            self._agreement()
            self._shape()
            self._numbers()
            self._relations()
        for c in self.cols:
            if c.kind in ("category", "text", "label"):
                for t in c.text[:400]:
                    self.words.update(w for w in re.findall(r"[a-zà-ÿ]{3,}", t.lower()))

    def add(self, w, text):
        self.facts.append((w, text))

    def _quality(self):
        rows = Counter(tuple(str(v) for v in r) for r in self.body)
        same = sum(v - 1 for v in rows.values())
        if same:
            self.add(7, f"{same:,} {'row is an exact copy' if same == 1 else 'rows are exact copies'} of another row.")
        empty = [c.name for c in self.cols if c.kind == "empty"]
        if empty:
            self.add(4, f"{_list(empty)} {'is' if len(empty) == 1 else 'are'} completely empty.")
        gaps = sorted((c for c in self.cols if 0 < c.missing < self.n), key=lambda c: -c.missing)
        if gaps:
            self.add(6 if gaps[0].missing > .2 * self.n else 3, f"{_count(len(gaps), 'column has', 'columns have')} gaps. The largest is in {_q(gaps[0].name)}: {gaps[0].missing:,} of {self.n:,} rows ({gaps[0].missing / self.n:.0%}).")
        else:
            if not empty and self.n > 3:
                self.add(1, "No value is missing.")
        const = [c for c in self.cols if c.kind == "constant" and not c.missing]
        if const and self.n > 5:
            self.add(2, f"{_list([c.name for c in const])} {'has' if len(const) == 1 else 'have'} the same value in every row.")
        for c in self.cols:
            if c.odd:
                self.add(6, f"{_q(c.name)} is a column of numbers, but {_count(len(c.odd), 'value is', 'values are')} text: {_list(list(dict.fromkeys(c.odd))[:3])}.")
            if c.kind == "category":
                forms: dict = {}
                for t in c.count:
                    forms.setdefault(re.sub(r"\s+", " ", t.lower()), []).append(t)
                twins = [v for v in forms.values() if len(v) > 1]
                if twins:
                    self.add(6, f"{_q(c.name)} writes the same value in different ways: {_list([' / '.join(v) for v in twins[:3]])}.")
            if c.kind == "number":
                v = c.ok()
                low = int((v < 0).sum())
                if low and low < .1 * len(v) and NEVER_NEGATIVE.search(c.name.replace("_", " ")):
                    self.add(7, f"{_q(c.name)} has {_count(low, 'negative value', 'negative values')}, which looks wrong for this kind of quantity.")
                for code in (-1, -9, -99, -999, -9999, 999, 9999, 99999):
                    k = int((v == code).sum())
                    rest = v[v != code]
                    if k and len(rest) > 5 and (code > 3 * rest.max() + 1 if code > 0 else rest.min() >= 0) and k < .5 * len(v):
                        self.add(6, f"{_q(c.name)} contains {code} {_count(k, 'time', 'times')}. It may stand for a missing value.")
                        break
        seen: dict = {}
        twin = []
        for c in self.cols:
            if c.kind in ("constant", "empty") or len(c.count) < 3:
                continue
            key = tuple(c.text) if c.x is None else tuple(np.round(np.nan_to_num(c.x, nan=-1e99), 9))
            if key in seen:
                twin.append((seen[key], c.name))
            else:
                seen[key] = c.name
        self.twin = {b: a for a, b in twin}
        self.renamed = {}
        C = [c for c in self.cols if c.kind == "category" and c.name not in self.twin and len(c.count) > 2]
        for i, a in enumerate(C):               # the same answers under other names, such as joy and Happiness
            for b in C[:i]:
                if b.name in self.renamed or len(a.count) != len(b.count) or a.full != b.full:
                    continue
                pair = set(zip(b.text, a.text))
                if len(pair) == len(a.count):
                    self.renamed[a.name] = b.name
                    other = [f"{y} for {x}" for x, y in sorted(pair) if x.lower() != y.lower()]
                    self.add(5, f"{_q(a.name)} is {_q(b.name)} written differently" + (f" ({_list(other[:3], q=False)})." if other else " (other capital letters)."))
                    break
        self.twin |= self.renamed
        if twin:
            self.add(5, f"{_count(len(twin), 'column repeats', 'columns repeat')} another one exactly, for example {_q(twin[0][1])} and {_q(twin[0][0])}.")

    def _agreement(self):
        """Columns that answer the same question, such as predictions and the true label."""
        C = [c for c in self.cols if c.kind == "category" and 3 <= len(c.count) <= 15 and c.name not in self.twin and len(c.full) > 9]
        sets = [{t.lower() for t in c.count} for c in C]
        best: list = []
        for i, a in enumerate(sets):
            g = [k for k, b in enumerate(sets) if len(a & b) >= .6 * len(a | b)]
            if len(g) > len(best):
                best = g
        self.answers = {C[k].name for k in best} if len(best) > 1 else set()
        if len(best) < 2:
            return
        group = [C[k] for k in best]
        low = {c.name: {i: t.lower() for i, t in zip(c.full, c.text)} for c in group}
        aim = [c for c in group if TARGET.search(c.name) and not re.search(r"pred", c.name, re.I)]
        if len(aim) == 1 or aim and all(self._same(low[aim[0].name], low[x.name]) > .98 for x in aim[1:]):
            t = aim[0]
            rest = [c for c in group if c not in aim]
            if not rest:
                return
            score = sorted(((self._same(low[t.name], low[c.name]), c) for c in rest), key=lambda s: -s[0])
            top = t.count.most_common(1)[0]
            base = top[1] / len(t.full)
            s0, c0 = score[0]
            self.add(10, f"Against {_q(t.name)}, the best column is {_q(c0.name)}: {s0:.1%} of its answers are the same. Always answering “{top[0]}” would give {base:.1%}.")
            if len(score) > 1:
                w = score[-1]
                self.add(9 if w[0] < base else 6, f"The weakest is {_q(w[1].name)}, with {w[0]:.1%}" + (", which is worse than always giving the most frequent answer." if w[0] < base else "."))
            items = [(c.name, round(s * 100, 1)) for s, c in score[:14]] + [(f"always “{top[0]}”", round(base * 100, 1), False)]
            fn, h = press.bars(items, "%", most=100)
            self.charts.append((10, fn, h, f"Rows where each column gives the same answer as {t.name}, in percent."))
            keys = [k for k, _ in t.count.most_common(12)]
            hit: dict = {}
            for i, a in low[t.name].items():
                b = low[c0.name].get(i)
                if b is not None:
                    hit[a, b] = hit.get((a, b), 0) + 1
            vals = []
            for a in keys:
                tot = sum(v for (p, _), v in hit.items() if p == a.lower()) or 1
                vals.append([hit.get((a.lower(), b.lower()), 0) / tot * 100 for b in keys])
            fn, h = press.grid(keys, keys, vals, lambda v: f"{v:.0f}", 100, above=f"answer of {c0.name}, percent of each row")
            self.charts.append((9, fn, h, f"What {c0.name} answers for each value of {t.name}. The diagonal shows the correct answers."))
            worst = min(range(len(keys)), key=lambda i: vals[i][i])
            if len(keys) > 2 and vals[worst][worst] < 60:
                j = max((k for k in range(len(keys)) if k != worst), key=lambda k: vals[worst][k])
                self.add(8, f"“{keys[worst]}” is the hardest value for {_q(c0.name)}: {vals[worst][worst]:.0f}% found, and {vals[worst][j]:.0f}% answered “{keys[j]}”.")
        elif 2 <= len(group) <= 14:
            names = [c.name for c in group]
            vals = [[self._same(low[a], low[b]) * 100 if a != b else None for b in names] for a in names]
            pairs = [(vals[i][j], names[i], names[j]) for i in range(len(names)) for j in range(i)]
            hi, lo = max(pairs), min(pairs)
            self.add(8, f"{_q(hi[1])} and {_q(hi[2])} give the same answer in {hi[0]:.0f}% of the rows" + (f"; {_q(lo[1])} and {_q(lo[2])} in only {lo[0]:.0f}%." if len(pairs) > 1 else "."))
            if len(names) > 2:
                fn, h = press.grid(names, names, vals, lambda v: f"{v:.0f}", 100)
                self.charts.append((8, fn, h, "How often two columns give the same answer, in percent of the rows where both have one."))

    @staticmethod
    def _same(a, b):
        both = a.keys() & b.keys()
        return sum(a[i] == b[i] for i in both) / len(both) if both else 0

    def _shape(self):
        """The main split of the rows, and small tables drawn as they are."""
        nums = [c for c in self.cols if c.kind == "number" and c.name not in self.twin]
        lab = [c for c in self.cols if c.kind in ("label", "category", "date", "year", "identifier") and len(c.count) == len(c.full) == self.n]
        lab.sort(key=lambda c: (c.kind == "identifier", self.cols.index(c)))
        self.small = False
        if 3 <= self.n <= 40 and nums and lab:
            a = lab[0]
            order = [MONTHS.get(re.sub("[éèê]", "e", t.lower().replace("û", "u")).split()[0]) for t in a.text] if a.kind in ("label", "category") else []
            timed = a.kind in ("date", "year") or order and all(order)
            main = [c for c in nums if len(c.full) >= .8 * self.n]
            if main and timed:
                rows = sorted(a.full, key=lambda i: a.dates[i]) if a.kind == "date" else sorted(a.full, key=lambda i: a.x[i]) if a.kind == "year" else a.full
                scale = [c for c in main if .2 < (np.nanmax(np.abs(c.x)) or 1) / (np.nanmax(np.abs(main[0].x)) or 1) < 5][:4]
                xs = [str(a.raw[i])[:12] if a.kind != "date" else f"{a.dates[i]:%d %b %Y}" for i in rows]
                fn, h = press.line(xs, [(c.name, [None if np.isnan(c.x[i]) else float(c.x[i]) for i in rows]) for c in scale])
                self.charts.append((9, fn, h, f"{_list([c.name for c in scale], q=False)} by {a.name}."))
                m = main[0]
                v = [m.x[i] for i in rows]
                hi, lo = int(np.nanargmax(v)), int(np.nanargmin(v))
                self.add(9, f"{_q(m.name)} is highest at {xs[hi]} ({num(float(v[hi]))}) and lowest at {xs[lo]} ({num(float(v[lo]))}).")
                step = [(v[k] - v[k - 1]) / abs(v[k - 1]) if v[k - 1] else 0 for k in range(1, len(v))]
                if step:
                    k = max(range(len(step)), key=lambda q: abs(step[q]) if step[q] == step[q] else 0)
                    if abs(step[k]) > .05:
                        self.add(8, f"The largest change is from {xs[k]} to {xs[k + 1]}: {step[k]:+.0%}.")
                self.small = True
            elif main:
                m = max(main, key=lambda c: (bool(re.search(r"total|score|accuracy|f1|value|montant|sales|ventes|note|moyenne", c.name, re.I)), -self.cols.index(c)))
                rows = sorted((i for i in range(self.n) if not np.isnan(m.x[i])), key=lambda i: -m.x[i])
                if m.ok().min() >= 0:
                    fn, h = press.bars([(str(a.raw[i]), float(m.x[i])) for i in rows[:25]], "%" if m.percent else "")
                    self.charts.append((9, fn, h, f"{m.name} for each {a.name}" + (", the first 25." if len(rows) > 25 else ".")))
                self.add(9, f"{_q(m.name)} is highest for {press.cut(a.raw[rows[0]], 200, 9)} ({num(float(m.x[rows[0]]))}) and lowest for {press.cut(a.raw[rows[-1]], 200, 9)} ({num(float(m.x[rows[-1]]))}).")
                self.small = True
        cats = [c for c in self.cols if c.kind in ("category", "yes or no") and c.name not in self.twin and len(c.count) < max(len(c.full), 2)]
        answers = [c for c in cats if c.name in self.answers]
        order = [c for c in answers if TARGET.search(c.name)][:1] + [c for c in cats if c not in answers]
        order = order or answers
        order.sort(key=lambda c: (not TARGET.search(c.name), c.missing > .5 * self.n, len(c.count) < 3))
        for k, c in enumerate(order[:2]):
            if len(c.count) < 2:
                continue
            items = c.count.most_common(12)
            fn, h = press.bars(items, total=len(c.full))
            self.charts.append((7 - k * 2, fn, h, f"Rows by {c.name}" + (f", the 12 most frequent of {len(c.count)}." if len(c.count) > 12 else ".")))
            top, end = items[0], c.count.most_common()[-1]
            if top[1] > 3 * end[1] and len(c.count) > 2:
                self.add(7 - k, f"{_q(c.name)} is uneven: “{top[0]}” has {top[1]:,} rows ({top[1] / len(c.full):.0%}) and “{end[0]}” has {end[1]:,}.")
        dates = [c for c in self.cols if c.kind == "date"]
        if dates and not self.small and self.n > 12:
            d = dates[0]
            span = (max(d.dates.values()) - min(d.dates.values())).days
            f = "%Y" if span > 365 * 6 else "%Y-%m" if span > 75 else "%Y-%m-%d"
            by = Counter(v.strftime(f) for v in d.dates.values())
            keys = sorted(by)
            if len(keys) > 2:
                fn, h = press.line(keys, [("rows", [by[k] for k in keys])])
                self.charts.append((8, fn, h, f"Number of rows over time, from {d.name}."))
                peak = max(keys, key=by.get)
                self.add(6, f"The rows go from {min(d.dates.values()):%d %B %Y} to {max(d.dates.values()):%d %B %Y}. The busiest period is {peak}, with {by[peak]:,}.")
                fam = {m for _, g in self.fam for m in g}
                m = next((c for c in nums if c.name not in fam), None)
                if m is not None:
                    tot: dict = {}
                    for i, v in d.dates.items():
                        if not np.isnan(m.x[i]):
                            tot.setdefault(v.strftime(f), []).append(float(m.x[i]))
                    keys = sorted(tot)
                    fn, h = press.line(keys, [(m.name, [sum(tot[k]) / len(tot[k]) for k in keys])])
                    self.charts.append((6, fn, h, f"Average {m.name} over time."))

    def _numbers(self):
        fam = {m for _, g in self.fam for m in g}
        nums = [c for c in self.cols if c.kind == "number" and c.name not in self.twin and len(c.ok()) > 11 and len(c.count) > 5]
        solo = [c for c in nums if c.name not in fam] or nums
        for k, c in enumerate(solo[:40]):
            v = c.ok()
            a, b = np.percentile(v, [25, 75])
            far = v[(v < a - 3 * (b - a)) | (v > b + 3 * (b - a))] if b > a else v[:0]
            if 0 < len(far) <= .03 * len(v):
                worst = far[np.argmax(np.abs(far - np.median(v)))]
                self.add(5, f"{_q(c.name)} has {_count(len(far), 'value', 'values')} far from the others, for example {num(float(worst))} when the median is {num(float(np.median(v)))}.")
        if self.small:
            return
        for k, c in enumerate(solo[:3]):
            v = c.ok()
            lo, hi = np.percentile(v, [.5, 99.5])
            inside = v[(v >= lo) & (v <= hi)] if hi > lo else v
            whole = np.all(inside == np.round(inside)) and inside.max() - inside.min() < 25
            edges = np.arange(inside.min() - .5, inside.max() + 1.5) if whole else np.linspace(inside.min(), inside.max(), min(26, max(8, int(len(inside) ** .5))) + 1)
            counts, edges = np.histogram(inside, edges)
            med = float(np.median(v))
            fn, h = press.histogram([int(q) for q in counts], [float(q) for q in edges], "%" if c.percent else "", (med, f"median {num(med)}"))
            out = len(v) - len(inside)
            self.charts.append((5 - k, fn, h, f"Values of {c.name}: number of rows for each range." + (f" The {out} most extreme values are not shown." if out else "")))

    def _relations(self):
        fam = {m for _, g in self.fam for m in g}
        nums = [c for c in self.cols if c.kind == "number" and c.name not in self.twin and len(c.ok()) > 14 and len(c.count) > 4]
        nums = ([c for c in nums if c.name not in fam] or nums)[:30]
        best = None
        near = []
        for i, a in enumerate(nums):
            for b in nums[:i]:
                ok = ~np.isnan(a.x) & ~np.isnan(b.x)
                if ok.sum() < 15 or a.x[ok].std() == 0 or b.x[ok].std() == 0:
                    continue
                r = float(np.corrcoef(a.x[ok], b.x[ok])[0, 1])
                if abs(r) > .995:
                    near.append((a.name, b.name))
                elif abs(r) > .4 and (best is None or abs(r) > abs(best[0])):
                    best = (r, b, a, ok)
        if near:
            self.add(4, f"{_q(near[0][1])} and {_q(near[0][0])} carry almost the same information.")
        if best:
            r, a, b, ok = best
            self.add(7, f"{_q(a.name)} and {_q(b.name)} {'rise together' if r > 0 else 'move in opposite directions'} (correlation {r:.2f}). This does not say that one causes the other.")
            x, y = a.x[ok], b.x[ok]
            if len(x) > 1500:
                pick = np.linspace(0, len(x) - 1, 1500).astype(int)
                x, y = x[pick], y[pick]
            fn, h = press.scatter(x.tolist(), y.tolist(), a.name, b.name)
            self.charts.append((6, fn, h, f"{b.name} against {a.name}. Each point is a row" + (", 1,500 of them drawn." if ok.sum() > 1500 else ".")))
        cats = [c for c in self.cols if c.kind in ("category", "yes or no") and 2 <= len(c.count) <= 12 and c.name not in self.twin]
        top = None
        for c in cats[:12]:
            where: dict = {}
            for i, t in zip(c.full, c.text):
                where.setdefault(t, []).append(i)
            where = {k: v for k, v in where.items() if len(v) >= 8}
            if len(where) < 2:
                continue
            for m in nums[:12]:
                g = {k: m.x[v][~np.isnan(m.x[v])] for k, v in where.items()}
                g = {k: v for k, v in g.items() if len(v) >= 8}
                if len(g) < 2:
                    continue
                allv = np.concatenate(list(g.values()))
                tot = ((allv - allv.mean()) ** 2).sum()
                if tot <= 0:
                    continue
                eta = sum(len(v) * (v.mean() - allv.mean()) ** 2 for v in g.values()) / tot
                if eta > .06 and (top is None or eta > top[0]):
                    top = (eta, c, m, g)
        if top:
            _, c, m, g = top
            med = sorted(((k, float(np.median(v))) for k, v in g.items()), key=lambda s: -s[1])
            if med[0][1] != med[-1][1] and med[-1][1] >= 0:
                self.add(6, f"{_q(m.name)} changes with {_q(c.name)}: the median is {num(med[0][1])} for “{med[0][0]}” and {num(med[-1][1])} for “{med[-1][0]}”.")
                fn, h = press.bars(med)
                self.charts.append((5.5, fn, h, f"Median {m.name} for each {c.name}."))

    # ---------- printing ----------

    def sentences(self, most=9):
        return [t for _, t in sorted(self.facts, key=lambda f: -f[0])[:most]]

    def print_on(self, sheet, level=1, most=6):
        if self.above:
            for t in self.above[:8]:
                sheet.p(t, "small")
        if not self.n:
            sheet.p("This table has a header but no rows." if self.cols else "This table is empty.")
            return
        s = self.sentences()
        if s:
            sheet.h("What stands out", level)
            for t in s:
                sheet.li(t)
        charts = sorted(self.charts, key=lambda c: -c[0])[:most]
        if charts:
            sheet.h("In pictures", level)
            for _, fn, h, cap in charts:
                sheet.chart(fn, h, cap)
        sheet.h("The columns", level)
        in_fam = {m: k for k, (_, g) in enumerate(self.fam) for m in g}
        rows, done = [["Column", "Holds", "Filled", "Content"]], set()
        for c in self.cols:
            k = in_fam.get(c.name)
            if k is None:
                rows.append([c.name, c.kind, f"{len(c.full) / self.n:.0%}", c.about()])
            elif k not in done:
                done.add(k)
                head, g = self.fam[k]
                cs = [x for x in self.cols if x.name in g]
                ends = [m[len(head):] for m in g]
                tail = f"{min(num(float(x.ok().min())) for x in cs)} to {max(num(float(x.ok().max())) for x in cs)}" if cs[0].kind == "number" else cs[0].about()
                rows.append([f"{head}… ({len(g)} columns)", c.kind, f"{sum(len(x.full) for x in cs) / self.n / len(cs):.0%}", f"{_list(ends, 8, q=False)}. {tail}"])
        sheet.table(rows, f"The {len(self.cols)} columns.", widths=[150, 58, 40, press.WIDE - 248])
        show = [c for c in self.cols if c.kind not in ("empty", "list")]
        if len(show) > 7:
            rank = {"label": 0, "category": 1 if sum(c.kind == "category" for c in show) < 4 else 3, "number": 2, "date": 1, "year": 1, "text": .5, "yes or no": 4, "identifier": 2, "clock time": 4, "constant": 9}
            first = sorted(show, key=lambda c: (c.name in self.twin, c.name in in_fam and len(show) - len(in_fam) > 4, rank[c.kind], self.cols.index(c)))[:7]
            show = [c for c in show if c in first]
        n = min(self.n, 40 if self.n <= 60 else 12)
        sheet.h("The rows" if n == self.n and len(show) == len([c for c in self.cols if c.kind != "empty"]) else "The first rows", level)
        sheet.table([[c.name for c in show]] + [[_short(c.raw[i]) for c in show] for i in range(n)],
                    ("All the rows" if n == self.n else f"The first {n} of {self.n:,} rows") + (f", with {len(show)} of the {len(self.cols)} columns." if len(show) < len(self.cols) else "."))


def _short(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return num(v, 4) if v != int(v) or abs(v) > 1e15 else str(int(v))
    if isinstance(v, datetime):
        return f"{v:%Y-%m-%d}" if v.time() == time() else f"{v:%Y-%m-%d %H:%M}"
    t = str(v).strip()
    if re.fullmatch(r"-?\d+\.\d{5,}", t):
        return num(float(t), 4)
    return t if len(t) <= 130 else t[:128].rstrip() + "…"


def _q(t):
    return f"“{t}”"


def _count(n, one, many):
    return f"{n:,} {one if n == 1 else many}"


def _list(a, most=4, q=True):
    a = [(_q(x) if q else str(x)) for x in a]
    if len(a) > most:
        return ", ".join(a[:most]) + f" and {len(a) - most} more"
    return a[0] if len(a) == 1 else ", ".join(a[:-1]) + " and " + a[-1] if a else ""
