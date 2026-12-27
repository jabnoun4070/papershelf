"""Read program files and notebooks without running them."""
from __future__ import annotations

import ast
import base64
import io
import json
import re

from PIL import Image

from . import press
from .press import INK, RULE, SERIES, SOFT, WASH, WIDE, cut, say, text_width

LIBS = {"redis": "Redis", "pymongo": "MongoDB", "cassandra": "Cassandra", "neo4j": "Neo4j", "couchdb": "CouchDB", "sqlite3": "SQLite", "sqlalchemy": "SQL databases", "psycopg2": "PostgreSQL", "mysql": "MySQL",
        "pandas": "tables", "numpy": "calculation", "scipy": "statistics", "statsmodels": "statistics", "matplotlib": "charts", "seaborn": "charts", "plotly": "charts", "sklearn": "machine learning", "torch": "neural networks",
        "tensorflow": "neural networks", "keras": "neural networks", "transformers": "language models", "datasets": "datasets", "librosa": "sound", "soundfile": "sound", "torchaudio": "sound", "cv2": "images and video", "PIL": "images",
        "requests": "the web", "flask": "a web server", "fastapi": "a web server", "django": "a web server", "bs4": "web pages", "threading": "parallel work", "multiprocessing": "parallel work", "concurrent": "parallel work", "socket": "the network",
        "simpy": "simulation", "tkinter": "windows and buttons", "pygame": "games", "unittest": "tests", "pytest": "tests", "gradio": "a small web app", "streamlit": "a small web app", "google": "Google Colab", "networkx": "graphs", "spacy": "language", "nltk": "language"}
FILE = re.compile(r"(?<![\w.])((?:(?<=[\"'])[^\"'\n<>|*?]{0,90}|[\w\-./\\()À-ÿ]*)[\w\-()À-ÿ]\.(?:csv|tsv|xlsx?|json|jsonl|txt|md|npz|npy|pkl|parquet|png|jpe?g|pdf|zip|db|sqlite|wav|mp3|mp4|py|js|lua|sql|cql|cypher|ttl|rq|yml|yaml|html|css|xml|h|ipynb|docx|pptx|tex|bib|conf|ini|class|jar))(?![\w])", re.I)
TODO = re.compile(r"\b(TODO|FIXME|XXX|[AÀ] COMPL[EÉ]TER|[AÀ] FAIRE|COMPLETE HERE|YOUR CODE HERE)\b", re.I)
PATTERNS = {
    "JavaScript": [r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(\w+)\s*\(([^)]*)\)", r"^\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(?([^()=]*)\)?\s*=>"],
    "Java": [r"^\s*(?:@\w+\s*)*(?:public|protected|private|static|final|abstract|synchronized|default|\s)*[\w<>\[\], ?]+\s+(\w+)\s*\(([^)]*)\)\s*(?:throws [\w, ]+)?\s*\{"],
    "C++": [r"^(?!\s*(?:else|return|if|for|while|switch)\b)[\w:<>,&*~ \t]+?[ *&](~?\w+(?:::~?\w+)?)\s*\(([^;{}()]*)\)\s*(?:const\s*)?(?:override\s*)?(?::[^{]*)?\{"],
    "Lua": [r"^\s*(?:local\s+)?function\s+([\w.:]+)\s*\(([^)]*)\)"], "R": [r"^\s*([\w.]+)\s*(?:<-|=)\s*function\s*\(([^)]*)\)"], "PHP": [r"^\s*(?:public|private|protected|static|\s)*function\s+(\w+)\s*\(([^)]*)\)"],
    "Go": [r"^func\s+(?:\([^)]*\)\s*)?(\w+)\s*\(([^)]*)\)"], "Rust": [r"^\s*(?:pub\s+)?fn\s+(\w+)[^(]*\(([^)]*)\)"], "Shell": [r"^\s*(?:function\s+)?(\w+)\s*\(\)()\s*\{"], "Kotlin": [r"^\s*(?:\w+\s+)*fun\s+(\w+)\s*\(([^)]*)\)"], "MATLAB": [r"^\s*function\s+(?:[^=\n]*=\s*)?(\w+)\s*\(([^)]*)\)"]}
PATTERNS.update({"TypeScript": PATTERNS["JavaScript"], "Vue": PATTERNS["JavaScript"], "C": PATTERNS["C++"], "C#": PATTERNS["Java"], "Scala": [r"^\s*def\s+(\w+)[^(]*\(([^)]*)\)"], "Swift": [r"^\s*(?:\w+\s+)*func\s+(\w+)[^(]*\(([^)]*)\)"]})
CLASS = re.compile(r"^\s*(?:export\s+|public\s+|abstract\s+|final\s+|static\s+)*(class|interface|enum|struct|trait|record)\s+(\w+)(?:\s*(?:extends|implements|:|\()\s*([\w, .<>:]+))?", re.M)
WORDS = {"if", "for", "while", "switch", "return", "catch", "else", "new", "function", "main_", "sizeof", "elif"}


class Program:
    """What can be said about a program from its text."""

    def __init__(self, text, lang):
        self.text, self.lang = text, lang
        self.about, self.libs, self.funcs, self.classes, self.calls, self.files, self.wrong = "", [], [], [], {}, [], ""
        (self._python if lang == "Python" else self._other)()
        body = re.sub(r"https?://\S+", " ", text)
        for m in FILE.finditer(body):
            f = re.split(r"[\\/]", m[1].strip())[-1].strip("( ")
            if len(f) > 4 and not re.fullmatch(r"(?:this|self|window|document|e|json|np|plt|pd|db|r|x)\.\w+", f) and f not in self.files:
                self.files.append(f)
        for t in re.findall(r"""["']([\w-]{6,60})["']""", text):      # a name without its ending, as in make_archive("results", "zip")
            if ("_" in t or "-" in t) and t not in self.files and len(self.files) < 80:
                self.files.append(t)
        self.todo = [n for n, l in enumerate(text.split("\n"), 1) if TODO.search(l)]

    def _python(self):
        src = re.sub(r"^(\s*)[!%](.*)$", r"\1pass  # \2", self.text, flags=re.M)
        try:
            tree = ast.parse(src)
        except (SyntaxError, ValueError, RecursionError) as e:
            self.wrong = f"Python cannot read line {getattr(e, 'lineno', '?')}: {getattr(e, 'msg', 'error')}." if not isinstance(e, RecursionError) else ""
            self.libs = list(dict.fromkeys(m.split(".")[0] for m in re.findall(r"^\s*(?:from|import)\s+([\w.]+)", src, re.M)))
            for m in re.finditer(r"^\s*def\s+(\w+)\s*\(([^)]*)\)", src, re.M):
                self.funcs.append({"n": m[1], "a": m[2], "l": src[:m.start()].count("\n") + 1, "d": "", "size": 0, "in": ""})
            return
        self.about = (ast.get_docstring(tree) or "").strip() or self._first_comment()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                self.libs += [a.name.split(".")[0] for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                self.libs.append(n.module.split(".")[0])
        self.libs = list(dict.fromkeys(self.libs))

        def visit(nodes, owner=""):
            for n in nodes:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    a = [x.arg for x in [*n.args.posonlyargs, *n.args.args]] + ([f"*{n.args.vararg.arg}"] if n.args.vararg else []) + [x.arg for x in n.args.kwonlyargs] + ([f"**{n.args.kwarg.arg}"] if n.args.kwarg else [])
                    name = f"{owner}.{n.name}" if owner else n.name
                    self.funcs.append({"n": name, "a": ", ".join(x for x in a if x not in ("self", "cls")), "l": n.lineno, "d": (ast.get_docstring(n) or "").strip().split("\n")[0], "size": n.end_lineno - n.lineno + 1, "in": owner})
                    self.calls[name] = {c.func.id if isinstance(c.func, ast.Name) else c.func.attr for c in ast.walk(n) if isinstance(c, ast.Call) and isinstance(c.func, (ast.Name, ast.Attribute))} | {x.id for x in ast.walk(n) if isinstance(x, ast.Name)}
                elif isinstance(n, ast.ClassDef):
                    self.classes.append({"n": n.name, "of": ", ".join(ast.unparse(b) for b in n.bases), "l": n.lineno, "d": (ast.get_docstring(n) or "").strip().split("\n")[0], "k": "class"})
                    visit(n.body, n.name)
        visit(tree.body)
        top = [n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom))]
        self.calls["main program"] = {x.id for t in top for x in ast.walk(t) if isinstance(x, ast.Name)}

    def _first_comment(self):
        t = self.text.lstrip("\ufeff\n ")
        m = re.match(r"/\*+(.*?)\*/", t, re.S)
        if m:
            return re.sub(r"\s*\n\s*\*?\s*", " ", m[1]).strip()
        out = []
        for line in t.split("\n")[:14]:
            m = re.match(r"\s*(?://+|#+(?=\s|$)|--+|%+|;+)\s?(.*)", line)
            if m:
                out.append(m[1].strip(" -=*#"))
            elif out or line.strip():
                break
        return " ".join(x for x in out if x).strip()

    def _other(self):
        t = self.text
        self.about = self._first_comment()
        code = re.sub(r"/\*.*?\*/", lambda m: "\n" * m[0].count("\n"), t, flags=re.S) if self.lang not in ("Lua", "SQL", "Python") else t
        libs = re.findall(r"""(?:^\s*import\s+(?:[\w{},*\s]+from\s+)?["']?([\w@./-]+)|require\(\s*["']([^"']+)["']\s*\)|^\s*#include\s*[<"]([^>"]+)[>"]|^\s*using\s+([\w.]+);|^\s*library\((\w+)\))""", code, re.M)
        self.libs = list(dict.fromkeys(next(x for x in l if x) for l in libs))
        seen = set()
        for p in PATTERNS.get(self.lang, []):
            for m in re.finditer(p, code, re.M):
                if m[1] in WORDS or (m[1], m.start()) in seen:
                    continue
                seen.add((m[1], m.start()))
                start = code.index("{", m.end() - 1) if "{" in code[m.end() - 1:] else m.end()
                self.funcs.append({"n": m[1], "a": re.sub(r"\s+", " ", m[2]).strip(), "l": code[:m.start(1)].count("\n") + 1, "d": "", "size": 0, "in": "", "_s": start})
        self.funcs.sort(key=lambda f: f["l"])
        for f in self.funcs:
            end, depth = f.pop("_s"), 0
            for k in range(end, len(code)):
                depth += (code[k] == "{") - (code[k] == "}")
                if depth <= 0 and k > end:
                    break
            part = code[end:k + 1] if end < len(code) else ""
            f["size"] = part.count("\n") + 1
            self.calls[f["n"]] = set(re.findall(r"\b(\w+)\s*\(", part))
        for m in CLASS.finditer(code):
            self.classes.append({"n": m[2], "of": (m[3] or "").strip(" {"), "l": code[:m.start(2)].count("\n") + 1, "d": "", "k": m[1]})

    # ---------- printing ----------

    def summary(self):
        lines = self.text.count("\n") + 1
        parts = [self.about.split("\n\n")[0].replace("\n", " ") if self.about else ""]
        what = [f"{lines:,} lines of {self.lang}"]
        if self.classes:
            what.append(f"{len(self.classes)} {self.classes[0]['k'] if len(self.classes) == 1 else 'classes'}")
        if self.funcs:
            what.append(f"{len(self.funcs)} function{'s' if len(self.funcs) > 1 else ''}")
        parts.append(", ".join(what) + ".")
        if self.wrong:
            parts.append(self.wrong)
        use = list(dict.fromkeys(LIBS[l] for l in self.libs if l in LIBS))
        if use:
            parts.append("It works with " + _and(use[:5]) + ".")
        if self.todo:
            parts.append(f"{len(self.todo)} {'part is' if len(self.todo) == 1 else 'parts are'} still to complete.")
        return " ".join(p if p.endswith((".", "!", "?", ":")) else p + "." for p in parts if p)

    def links(self):
        """Which function uses which."""
        short = {}
        for f in self.funcs:
            short.setdefault(f["n"].split(".")[-1], f["n"])
        out = []
        for a, used in self.calls.items():
            for u in used:
                b = short.get(u)
                if b and b != a and (a, b) not in out:
                    out.append((a, b))
        return out

    def print_on(self, sheet, listing=True):
        if self.wrong:
            sheet.p(self.wrong)
        links = self.links()
        if len(links) >= 2 and len({x for l in links for x in l}) >= 3:
            fn, h, shown = diagram(links, {f["n"]: f["l"] for f in self.funcs})
            sheet.h("How the parts connect")
            sheet.chart(fn, h, "Each arrow goes from a function to one it uses." + (f" The {shown} most connected parts are drawn." if shown else ""))
        if self.classes:
            sheet.table([["Name", "Built on", "Line", "What it says"]] + [[c["n"], c["of"], c["l"], c["d"]] for c in self.classes], "Classes and types.", widths=[130, 120, 34, WIDE - 284])
        if self.funcs:
            said = any(f["d"] for f in self.funcs)
            sheet.table([["Function", "Receives", "Line", "Lines"] + (["What it says"] if said else [])] + [[f["n"], f["a"], f["l"], f["size"] or "—"] + ([f["d"]] if said else []) for f in self.funcs[:120]], "Functions.",
                        widths=[125, 121, 32, 36, WIDE - 314] if said else [170, WIDE - 240, 35, 35])
        rows = []
        if self.libs:
            rows.append(["Libraries", ", ".join(self.libs[:40])])
        if self.files:
            named = [f for f in self.files if "." in f]
            if named:
                rows.append(["Files it names", ", ".join(named[:40])])
        if self.todo:
            rows.append(["Still to complete", "line" + ("s " if len(self.todo) > 1 else " ") + ", ".join(map(str, self.todo[:40]))])
        if rows:
            sheet.table(rows, "What it needs.", head=False, widths=[95, WIDE - 95])
        if listing:
            sheet.h("The code")
            text, all_lines = self.text, self.text.count("\n") + 1
            if all_lines > 3000:
                text = "\n".join(text.split("\n")[:3000])
            sheet.code(text, marks=set(self.todo))
            if all_lines > 3000:
                sheet.p(f"The first 3,000 of {all_lines:,} lines are printed.", "small")


def _and(a):
    return a[0] if len(a) == 1 else ", ".join(a[:-1]) + " and " + a[-1]


def diagram(links, order, most=16):
    """Boxes in columns, from the callers to what they use."""
    names = list(dict.fromkeys(x for l in links for x in l))
    shown = 0
    if len(names) > most:
        deg = {n: sum(n in l for l in links) for n in names}
        keep = set(sorted(names, key=lambda n: -deg[n])[:most])
        links = [l for l in links if l[0] in keep and l[1] in keep]
        names = [n for n in names if any(n in l for l in links)]
        shown = len(names)
    level = {n: 0 for n in names}
    for _ in range(len(names)):                 # longest path, stopped by loops
        moved = False
        for a, b in links:
            if level[b] <= level[a] and level[a] + 1 < 5:
                level[b], moved = level[a] + 1, True
        if not moved:
            break
    cols: dict = {}
    for n in sorted(names, key=lambda n: order.get(n, 0)):
        cols.setdefault(level[n], []).append(n)
    cols = [cols[k] for k in sorted(cols)]
    for _ in range(4):                          # fewer crossings: each box near the middle of its neighbours
        for k in range(1, len(cols)):
            pos = {n: i / max(1, len(cols[k - 1]) - 1) if len(cols[k - 1]) > 1 else .5 for i, n in enumerate(cols[k - 1])}
            cols[k].sort(key=lambda n: sum(p := [pos[a] for a, b in links if b == n and a in pos] or [.5]) / len(p))
    rows = max(len(c) for c in cols)
    row, box = 30, 19
    height = rows * row + 8
    cw = WIDE / len(cols)
    bw = min(cw - 34, 128)

    def fn(c, w, h):
        at = {}
        for k, col in enumerate(cols):
            for i, n in enumerate(col):
                at[n] = (k * cw + (0 if len(cols) == 1 else k / (len(cols) - 1) * (cw - bw)), h / 2 + (len(col) / 2 - i - .5) * row - box / 2)
        c.setLineWidth(.9)
        for a, b in links:
            (x0, y0), (x1, y1) = at[a], at[b]
            c.setStrokeColor(SERIES[0])
            c.setStrokeAlpha(.55)
            p = c.beginPath()
            if x1 > x0:
                xs, ys, xe, ye = x0 + bw, y0 + box / 2, x1 - 1, y1 + box / 2
                m = (xs + xe) / 2
                p.moveTo(xs, ys)
                p.curveTo(m, ys, m, ye, xe - 4, ye)
                d = 1
            else:                               # back to an earlier column
                xs, ys, xe, ye = x0 + bw / 2, y0, x1 + bw / 2, y1
                p.moveTo(xs, ys)
                p.curveTo(xs, ys - 14, xe, ye - 14, xe, ye - 3)
                d = 0
            c.drawPath(p)
            c.setStrokeAlpha(1)
            c.setFillColor(SERIES[0])
            q = c.beginPath()
            if d:
                q.moveTo(xe, ye)
                q.lineTo(xe - 5, ye + 2.6)
                q.lineTo(xe - 5, ye - 2.6)
            else:
                q.moveTo(xe, ye)
                q.lineTo(xe - 2.6, ye - 5)
                q.lineTo(xe + 2.6, ye - 5)
            q.close()
            c.drawPath(q, stroke=0, fill=1)
        for n, (x, y) in at.items():
            c.setFillColor(WASH)
            c.setStrokeColor(RULE)
            c.setLineWidth(.8)
            c.roundRect(x, y, bw, box, 3, stroke=1, fill=1)
            t = n if text_width(n, 7.6, "Mono") < bw - 8 else n.split(".")[-1]
            say(c, x + bw / 2, y + 6.4, cut(t, bw - 8, 7.6, "Mono"), 7.6, INK, "Mono", "c")
    return fn, height, shown


# ---------- text with marks ----------

def inline(t):
    """Markdown inside a line: bold, code and links."""
    keep = []

    def hold(html):
        keep.append(html)
        return f"\x01{len(keep) - 1}\x02"
    t = re.sub(r"`([^`]+)`", lambda m: hold(f'<font name="Mono" size="8.6">{press.rich(m[1], "Mono")}</font>'), t)
    t = re.sub(r"!\[([^\]]*)\]\([^)]*\)", lambda m: m[1], t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)[^)]*\)", lambda m: hold(f'<font color="#00634f">{press.rich(m[1])}</font>'), t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: hold(f"<b>{press.rich(m[1] or m[2], 'Body-Bold')}</b>"), t)
    t = re.sub(r"(?<![\w*])\*(?!\s)([^*\n]+?)\*(?!\w)", r"\1", t)
    t = re.sub(r"<[^>\n]{1,200}>", "", t)
    parts = re.split(r"\x01(\d+)\x02", t)
    out = "".join(press.rich(p) if k % 2 == 0 else keep[int(p)] for k, p in enumerate(parts))
    while re.search(r"\x01(\d+)\x02", out):
        out = re.sub(r"\x01(\d+)\x02", lambda m: keep[int(m[1])], out)
    return re.sub(r"[\x01\x02]", "", out)


def markdown(sheet, text, top=1, title="", find=None):
    """Print Markdown text. find(name) returns a picture that the text shows."""
    lines, k, para = text.split("\n"), 0, []

    def flush():
        if para:
            sheet.p(inline(" ".join(para)), raw=True)
            para.clear()
    if re.match(r"---\s*$", lines[0]) and "---" in lines[1:40]:
        k = lines.index("---", 1) + 1
    while k < len(lines):
        s = lines[k]
        f = re.match(r"\s*(```|~~~)(\w*)", s)
        if f:
            flush()
            end = next((j for j in range(k + 1, len(lines)) if lines[j].strip().startswith(f[1])), len(lines))
            sheet.code("\n".join(lines[k + 1:end]), numbers=False)
            k = end + 1
            continue
        h = re.match(r"(#{1,6})\s+(.*?)\s*#*$", s)
        if h:
            flush()
            t = re.sub(r"[*_`]{1,2}|!?\[([^\]]*)\]\([^)]*\)", lambda m: m[1] or "", h[2]).strip()
            if t and t != title:
                sheet.h(t, min(len(h[1]) + top - 1, 3))
        elif re.match(r"\s*([-*_])(\s*\1){2,}\s*$", s):
            flush()
        elif re.match(r"\s*\|.*\|\s*$", s) and k + 1 < len(lines) and re.match(r"\s*\|[\s:|-]+\|\s*$", lines[k + 1]):
            flush()
            rows = []
            while k < len(lines) and re.match(r"\s*\|.*\|\s*$", lines[k]):
                if not re.match(r"\s*\|[\s:|-]+\|\s*$", lines[k]):
                    rows.append([re.sub(r"[*`]+|\[([^\]]*)\]\([^)]*\)", lambda m: m[1] or "", c).strip() for c in lines[k].strip().strip("|").split("|")])
                k += 1
            sheet.table(rows)
            continue
        elif m := re.match(r"\s*(?:[-*+]|(\d+)[.)])\s+(.*)", s):
            flush()
            t = m[2]
            while k + 1 < len(lines) and re.match(r"\s{2,}\S", lines[k + 1]) and not re.match(r"\s*(?:[-*+]|\d+[.)]|```)\s", lines[k + 1]):
                k += 1
                t += " " + lines[k].strip()
            sheet.li(inline(t), raw=True, mark=f"{m[1]}." if m[1] else "•")
        elif m := re.match(r"\s*!\[([^\]]*)\]\(([^)\s]+)[^)]*\)\s*$", s):
            flush()
            im = find(m[2]) if find else None
            if im:
                sheet.picture(im, m[1], most=330)
            elif m[1]:
                sheet.p(f"[{m[1]}]", "small")
        elif s.startswith(">"):
            flush()
            sheet.p(inline(s.lstrip("> ")), "quote", raw=True)
        elif not s.strip():
            flush()
        else:
            para.append(s.strip())
        k += 1
    flush()


def notebook(text):
    """Cells of a notebook: (type, text, outputs)."""
    d = json.loads(text)
    cells = d.get("cells") or [c for w in d.get("worksheets", []) for c in w.get("cells", [])]
    join = lambda x: "".join(x) if isinstance(x, list) else str(x or "")
    out = []
    for c in cells:
        res = []
        for o in c.get("outputs", []) or []:
            if o.get("output_type") == "error":
                res.append(("error", f"{o.get('ename', 'Error')}: {o.get('evalue', '')}"))
                continue
            data = o.get("data", {}) or {}
            png = data.get("image/png") or data.get("image/jpeg") or o.get("png")
            if png:
                try:
                    res.append(("image", Image.open(io.BytesIO(base64.b64decode(join(png))))))
                    continue
                except Exception:
                    pass
            t = join(o.get("text") or data.get("text/plain") or "")
            t = re.sub(r"\x1b\[[0-9;]*m", "", t)
            t = "\n".join(l.split("\r")[-1] for l in t.split("\n"))
            if t.strip():
                res.append(("text", t.rstrip()))
        out.append((c.get("cell_type", "code"), join(c.get("source", c.get("input", ""))), res))
    lang = (d.get("metadata", {}).get("kernelspec") or {}).get("language") or (d.get("metadata", {}).get("language_info") or {}).get("name") or "python"
    return out, {"python": "Python", "r": "R", "R": "R", "julia": "Julia"}.get(lang, lang.capitalize())
