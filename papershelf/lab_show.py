"""What a cell gives: its last value, its figures and its new files. The same words are used in the closed room of the page and in a Python of the reader.

Runs with any Python from 3.8 on, and needs nothing beside it.
"""
import ast
import base64
import io
import json
import linecache
import os
import sys
import traceback

MOST = 20000


def plain(v):
    if v is None or isinstance(v, (bool, int, str)):
        return v if not isinstance(v, str) else v[:300]
    if isinstance(v, float):
        return None if v != v else v if abs(v) != float("inf") else str(v)
    try:
        return plain(v.item())
    except Exception:
        return str(v)[:300]


def value(v, emit):
    """One value in the best form: a table as rows, a picture as a picture, everything else as text."""
    if v is None:
        return
    kind = type(v).__module__.split(".")[0] + "." + type(v).__name__
    try:
        if kind in ("pandas.DataFrame", "pandas.Series"):
            d = v.to_frame() if kind.endswith("Series") else v
            part = d.head(200).iloc[:, :40]
            names = [" ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in part.columns]
            rows = [[plain(i) if not isinstance(i, tuple) else " ".join(map(str, i))] + [plain(x) for x in r] for i, r in zip(part.index, part.itertuples(index=False, name=None))]
            return emit({"table": {"head": [""] + names, "rows": rows, "n": int(d.shape[0]), "wide": int(d.shape[1])}})
        if hasattr(v, "save") and kind.startswith("PIL."):
            b = io.BytesIO()
            v.convert("RGBA" if v.mode in ("RGBA", "LA", "P") else "RGB").save(b, "PNG")
            return emit({"png": base64.b64encode(b.getvalue()).decode()})
        if hasattr(v, "_repr_png_"):
            b = v._repr_png_()
            if b:
                b = b[0] if isinstance(b, tuple) else b
                return emit({"png": base64.b64encode(b).decode() if isinstance(b, bytes) else b})
        if hasattr(v, "_repr_latex_") and v._repr_latex_():
            emit({"latex": v._repr_latex_().strip("$ ").replace("\\displaystyle", "").strip()[:4000]})
            return
    except Exception:
        pass
    if kind.startswith("matplotlib.") or isinstance(v, (list, tuple)) and v and type(v[0]).__module__.startswith("matplotlib."):
        return
    t = repr(v)
    emit({"text": t[:MOST] + (" …" if len(t) > MOST else "")})


def figures(emit):
    plt = sys.modules.get("matplotlib.pyplot")
    if not plt:
        return
    for n in plt.get_fignums()[:20]:
        b = io.BytesIO()
        plt.figure(n).savefig(b, format="png", dpi=110, bbox_inches="tight")
        emit({"png": base64.b64encode(b.getvalue()).decode()})
    plt.close("all")


def listed(root="."):
    got = {}
    for at, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith((".", "__pycache__"))][:200]
        for n in names:
            p = os.path.relpath(os.path.join(at, n), root).replace(os.sep, "/")
            try:
                s = os.stat(os.path.join(at, n))
                got[p] = (s.st_size, s.st_mtime_ns)
            except OSError:
                pass
            if len(got) > 2000:
                return got
    return got


def tidy(code):
    """The signs of a notebook that are no Python are left out; what they ask for is told."""
    out, asks = [], []
    for l in code.split("\n"):
        s = l.strip()
        if s.startswith(("%", "!")) and not s.startswith("%%") or s.startswith("%%"):
            asks.append(s)
            l = l[:len(l) - len(l.lstrip())] + "pass"
        out.append(l)
    return "\n".join(out), asks


def cut(code, name):
    """The body and the last expression of a cell, ready to run."""
    code, asks = tidy(code)
    linecache.cache[name] = (len(code), None, [l + "\n" for l in code.split("\n")], name)
    tree = ast.parse(code, name)
    last = None
    if tree.body and isinstance(tree.body[-1], ast.Expr) and not code.rstrip().endswith(";"):
        last = ast.Expression(tree.body.pop().value)
    wait = ast.PyCF_ALLOW_TOP_LEVEL_AWAIT
    return compile(tree, name, "exec", wait), compile(last, name, "eval", wait) if last else None, asks


def wrong(e, emit):
    """The error as Python tells it, without the lines of this helper."""
    if isinstance(e, SyntaxError):
        t = "".join(traceback.format_exception_only(type(e), e))
    else:
        tb = e.__traceback__
        while tb and not tb.tb_frame.f_code.co_filename.startswith("Cell"):
            tb = tb.tb_next
        t = "".join(traceback.format_exception(type(e), e, tb))
    row = {"error": t[-6000:], "name": type(e).__name__, "says": str(e)[:300]}
    if isinstance(e, ModuleNotFoundError) and e.name:
        row["missing"] = e.name.split(".")[0]
    emit(row)
