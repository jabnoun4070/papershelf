"""The map of the program: what each module is for, what it keeps on the disk, and what runs on its own.

    python tools/map.py            writes MAP.md again
    python tools/map.py word       where to look: the modules, functions, addresses, pages and tests that speak of it
"""
import ast
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARTS = {
    "Start, update, safety": "cli desk door swap faults update vault store gate locker backup disk power pulse stage __main__ report ready works keeper apart",
    "The server and what watches": "server watch remind calm guard naming fixes notice",
    "Reading files": "library reader layout structure geometry grids ledger cells metadata facts gist kinds terms topics text pdftext parts formulas maths refs exercises office drafts editions bundles family scroll sniff arabic ocr seen",
    "Pictures and rebuilding": "eyes card glance sight sense look looks remake kept flat ruled suits fromphoto studio cutout pieces logos",
    "Making files": "write press twin latex typeset binder sheet sheets forms letters receipt tasks tray tongues variants order rewrite",
    "Finding and asking": "search meaning nearby spells spirit wishes ways aide talk company folkask mailask suggest manual minds voice pen pen_helper mcp",
    "People, mail, calendar": "people folk bonds contacts appoint classes handed posted post mine signoff agenda",
    "Research, code, business": "scholar careful cite lookup follow hubs lab lab_helper lab_show trades business market towns",
    "Files and other devices": "sorter moves choose cloud missing chest share phone net together tokens plugins living",
}


def modules() -> dict:
    out = {}
    for f in sorted((ROOT / "papershelf").glob("*.py")):
        src = f.read_text(encoding="utf-8")
        t = ast.parse(src)
        near = set()
        for x in ast.walk(t):
            if isinstance(x, ast.ImportFrom) and x.level == 1:
                near |= {x.module.split(".")[0]} if x.module else {a.name for a in x.names}
        out[f.stem] = {"src": src, "tree": t, "lines": src.count("\n"), "for": (ast.get_docstring(t) or "").split("\n")[0], "near": near,
                       "own": len(re.findall(r"threading\.Thread\(|PoolExecutor\(", src)), "keeps": sorted(set(re.findall(r'"([\w-]+\.(?:json|db))"', src)))}
    for m in out.values():
        m["near"] &= set(out)
    return out


def write() -> None:
    M = modules()
    used = Counter(n for m in M.values() for n in m["near"])
    keeps = defaultdict(list)
    for n, m in M.items():
        for k in m["keeps"]:
            keeps[k].append(n)
    t = [(ROOT / "tools" / "map-head.md").read_text(encoding="utf-8").rstrip(), "", "## The modules", "", f"{len(M)} modules, {sum(m['lines'] for m in M.values()):,} lines. Written by `python tools/map.py`; do not change by hand. *Used* is how many others need it, *own* how many threads or pools it starts by itself.", ""]
    seen = set()
    for part, names in [*PARTS.items(), ("Not placed yet", " ".join(M))]:
        here = [n for n in names.split() if n in M and n not in seen]
        if not here:
            continue
        seen |= set(here)
        t += [f"### {part}", "", "| Module | For | Lines | Used | Own |", "|---|---|---|---|---|"]
        t += [f"| `{n}` | {M[n]['for'].replace('|', '/')[:150]} | {M[n]['lines']} | {used[n]} | {M[n]['own'] or ''} |" for n in here] + [""]
    t += ["## Files that more than one module knows", "", "A change of such a file has to be thought of in each of them.", "", "| File | Modules |", "|---|---|"]
    t += [f"| `{k}` | {', '.join(v)} |" for k, v in sorted(keeps.items()) if len(v) > 1]
    (ROOT / "MAP.md").write_text("\n".join(t) + "\n", encoding="utf-8")
    print(f"MAP.md: {len(M)} modules; not placed: {[n for n in M if n not in ' '.join(PARTS.values()).split()]}")


def where(word: str) -> None:
    w = re.compile(word, re.I)
    for n, m in modules().items():
        hits = [f"{x.name}:{x.lineno}" for x in ast.walk(m["tree"]) if isinstance(x, (ast.FunctionDef, ast.ClassDef)) and (w.search(x.name) or w.search(ast.get_docstring(x) or ""))]
        k = len(w.findall(m["src"]))
        if hits or w.search(m["for"]) or k > 4:
            print(f"{n:12} {k:4}  {m['for'][:70]}  {' '.join(hits[:8])}")
    for d, e in (("papershelf/web", "*.js"), ("tests", "test_*.py")):
        l = [(len(w.findall(f.read_text(encoding="utf-8"))), f.name) for f in (ROOT / d).glob(e) if not f.name.startswith("lang-")]
        print(f"{d}: " + ", ".join(f"{n} ({k})" for k, n in sorted(l, reverse=True)[:8] if k))


if __name__ == "__main__":
    where(sys.argv[1]) if len(sys.argv) > 1 else write()
