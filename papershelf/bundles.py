"""Folders that are one thing: an installed program, the source of an app, a dataset of thousands of small files.

Their technical files stay off the shelves. A project and a dataset get one book for the whole folder, with the documents
inside it beside them; an installed program gets none. The reader can open any of them, or leave any other folder out.
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import cloud, vault
from .library import SKIP_DIRS, SKIP_ENDS, SKIP_NAMES, read_json

SYSTEM = {".dll", ".sys", ".ocx", ".drv", ".cpl", ".so", ".dylib", ".pdb", ".obj", ".o", ".a", ".lib", ".class", ".pyd", ".pak", ".cab", ".cat", ".mui", ".etl", ".dmp", ".mum", ".manifest", ".res", ".resources", ".nupkg", ".whl", ".vsix", ".idx", ".suo", ".user", ".cache", ".tlog", ".ilk", ".exp", ".node", ".wasm", ".asar", ".pck", ".jmod", ".sqm", ".hyb", ".aff", ".dic"}
SETUP = {".exe", ".msi", ".msix", ".appx", ".iso", ".img", ".dmg", ".pkg", ".deb", ".rpm", ".apk", ".jar", ".com", ".scr"}
CODE = {".py", ".pyw", ".pyi", ".java", ".kt", ".kts", ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".cs", ".vb", ".fs", ".go", ".rs", ".rb", ".php", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".swift", ".m", ".mm", ".dart", ".scala", ".lua", ".pl", ".r", ".jl", ".sh", ".bat", ".cmd", ".ps1", ".sql", ".html", ".htm", ".css", ".scss", ".sass", ".less", ".jsp", ".asp", ".aspx", ".razor", ".gradle", ".asm", ".f90", ".pas", ".ejs", ".hbs", ".twig", ".proto", ".graphql"}
CONFIG = {".json", ".xml", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".properties", ".env", ".lock", ".map", ".config", ".props", ".targets", ".csproj", ".vbproj", ".sln", ".vcxproj", ".filters", ".iml", ".cmake", ".mk", ".gitignore", ".log", ".resx", ".xaml", ".settings", ".ttf", ".otf", ".woff", ".woff2", ".eot", ".cur", ".ico", ".po", ".mo", ".pot", ".snap", ".d", ".in", ".am", ".ac", ".m4", ".template", ".tpl", ".bin", ".dat", ".pickle", ".pkl", ".npy"}
PICTURES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg", ".tif", ".tiff"}
DOCUMENTS = {".pdf", ".docx", ".doc", ".odt", ".rtf", ".pptx", ".ppt", ".odp", ".xlsx", ".xls", ".ods", ".epub", ".tex", ".ipynb"}
MARKS = {"package.json": "Node.js", "pom.xml": "Java, Maven", "build.gradle": "Gradle", "build.gradle.kts": "Gradle", "settings.gradle": "Gradle", "cmakelists.txt": "C or C++, CMake", "cargo.toml": "Rust", "go.mod": "Go", "composer.json": "PHP", "pubspec.yaml": "Flutter", "manage.py": "Django", "angular.json": "Angular", "pyproject.toml": "Python", "setup.py": "Python", "requirements.txt": "Python", "gemfile": "Ruby", "artisan": "Laravel", "androidmanifest.xml": "Android", "docker-compose.yml": "Docker", "tsconfig.json": "TypeScript", "makefile": "Make"}
BUILT = {"node_modules", "bower_components", "dist", "build", "target", "out", "bin", "obj", "debug", "release", "x64", "x86", ".next", ".nuxt", "coverage", "vendor", "pods", "packages", "htmlcov", "eggs", "wheels", "deriveddata", "cmakefiles", "generated", "third_party", "thirdparty", "external", "jre", "jdk", "runtimes"}
PROGRAM = re.compile(r"^(unins\w*|uninstall\w*|desinstall\w*)\.(exe|msi|dat|ini)$", re.I)
CAMERA = re.compile(r"^(whatsapp|img|dsc|screenshot|capture|photo|scan|received|fb_img|signal|snap|pxl|mvimg|p_?\d{8}|20\d{6}|telegram|camscanner)", re.I)
FRAME = re.compile(r"\d{1,2}h\d{1,2}m\d{1,2}s|^(?:frame|vlcsnap|thumb|tile|crop|patch|mask|sprite)[ _-]*\d", re.I)       # pictures that a program cut out of a film or of another picture
SMALL_PROJECT, MANY, HEAP, SET, FRAMES = 60, 400, 120, 300, 30


def rules(out) -> dict:
    r = read_json(Path(out) / "folders.json", {})
    return {k: {os.path.normcase(p) for p in r.get(k, []) if isinstance(p, str)} for k in ("opened", "shut")}


def set_rule(out, path: str, do: str) -> None:
    f = Path(out) / "folders.json"
    r = vault.load(f, {})
    for k in ("opened", "shut"):
        r[k] = [p for p in r.get(k, []) if os.path.normcase(p) != os.path.normcase(path)]
    if do in ("opened", "shut"):
        r[do].append(path)
    vault.save(f, r)


def program(names: list[str]) -> bool:
    """An installed program, from the names in its folder."""
    ends = Counter(os.path.splitext(n)[1].lower() for n in names)
    low = {n.lower() for n in names}
    if any(PROGRAM.match(n) for n in names) or low & {"appxmanifest.xml", "autorun.inf"} and ends[".exe"] + ends[".msi"]:
        return True
    if ends[".dll"] >= 8 or ends[".dll"] >= 2 and ends[".exe"] or ends[".exe"] and (ends[".pak"] or ends[".asar"] or low & {"resources", "locales", "_internal", "jre", "runtime"} and ends[".dll"]):
        return True
    if ends[".sys"] and ends[".inf"] or ends[".cab"] >= 2 and ends[".exe"] + ends[".msi"]:
        return True
    return {"bin", "lib"} <= low and bool(low & {"jmods", "conf", "include", "libexec"}) and bool(low & {"release", "legal", "share", "license", "license.txt"})


def look(source, out, rule=None, packs: list | None = None, away: dict | None = None) -> dict:
    """{path: (size, time)} of the files that deserve the shelves. packs receives the folders that are one thing, away those that lie only in the cloud."""
    rule = rule or {"opened": set(), "shut": set()}
    found, out_, root = {}, os.path.realpath(out), str(source)
    todo, projects, packs = [(root, "")], defaultdict(list), packs if packs is not None else []
    loose = Counter()
    while todo:
        top, owner = todo.pop()
        try:
            entries = list(os.scandir(top))
        except OSError:
            if top == root:
                raise
            continue
        names, norm = [e.name for e in entries], os.path.normcase(top)
        opened = norm in rule["opened"]
        if top != root and not opened:
            if norm in rule["shut"]:
                packs.append({"path": top, "kind": "shut"})
                continue
            if program(names):
                packs.append({"path": top, "kind": "program"})
                continue
            if not owner:
                mark = next((MARKS[n.lower()] for n in names if n.lower() in MARKS), "") or next((".NET" for n in names if n.lower().endswith((".sln", ".csproj"))), "") or ("Git" if ".git" in names else "")
                if mark:
                    owner = top
                    projects[top] = [mark]
        if opened:
            owner = "\0"                        # the reader wants to see everything in it
        for e in entries:
            n, low = e.name, e.name.lower()
            try:
                if e.is_dir(follow_symlinks=False):
                    if n.startswith(".") or n in SKIP_DIRS or os.path.realpath(e.path) == out_:
                        continue
                    if owner and owner != "\0" and low in BUILT:
                        continue
                    todo.append((e.path, owner))
                elif not n.startswith((".", "~$")) and low not in SKIP_NAMES and not low.endswith(SKIP_ENDS) and e.is_file():
                    end = os.path.splitext(low)[1]
                    if owner != "\0" and (end in SYSTEM or end in SETUP):
                        loose[end] += 1
                        continue
                    s = e.stat()
                    v = (s.st_size, int(s.st_mtime))
                    if away is not None and cloud.only(s):
                        away[e.path] = v
                    if owner and owner != "\0":
                        projects[owner].append((e.path, end, v))
                    else:
                        found[e.path] = v
            except OSError:
                continue
    for top, (mark, *files) in projects.items():
        tech = sum(end in CODE or end in CONFIG or not end for _, end, _ in files)
        rest = sum(end in DOCUMENTS or end in (".txt", ".md", ".csv") for _, end, _ in files)
        if len(files) <= SMALL_PROJECT or tech < rest or tech < .3 * len(files):
            found.update({p: v for p, _, v in files})
            continue
        keep = {p: v for p, end, v in files if end in DOCUMENTS}
        found.update(keep)
        packs.append({"path": top, "kind": "project", "what": mark, "files": len(files), "kept": len(keep), "size": sum(v[0] for _, _, v in files), "ends": Counter(end for _, end, _ in files if end in CODE).most_common(6)})
    _heaps(found, root, packs, rule)
    if loose:
        packs.append({"path": "", "kind": "loose", "files": sum(loose.values()), "ends": loose.most_common(8)})
    return found


def _heaps(found: dict, root: str, packs: list, rule) -> None:
    """Large heaps of technical files without the mark of a project, and datasets."""
    if len(found) < FRAMES:
        return
    n, tech, by = Counter(), Counter(), defaultdict(list)
    for p in found:
        end = os.path.splitext(p)[1].lower()
        d = os.path.dirname(p)
        by[d].append((p, end))
        t = end in CODE or end in CONFIG or not end
        while len(d) > len(root):
            n[d] += 1
            tech[d] += t
            d = os.path.dirname(d)
    taken: list[str] = []
    inside = lambda d: any(d == t or d.startswith(t + os.sep) for t in taken) or any(os.path.normcase(d) == o or os.path.normcase(d).startswith(o + os.sep) for o in rule["opened"])
    for d in sorted((d for d in n if n[d] >= MANY and tech[d] >= .85 * n[d] or n[d] >= HEAP and tech[d] >= .95 * n[d]), key=len):
        if inside(d) or os.path.normcase(d) in rule["opened"]:
            continue
        # the smallest folder that holds nearly all of it: a folder of mixed things is not one heap
        while (k := next((c for c in n if os.path.dirname(c) == d and n[c] > .9 * n[d]), None)):
            d = k
        taken.append(d)
        files = [p for p in found if p.startswith(d + os.sep)]
        gone = [p for p in files if os.path.splitext(p)[1].lower() not in DOCUMENTS]
        packs.append({"path": d, "kind": "parts", "files": len(files), "kept": len(files) - len(gone), "size": sum(found[p][0] for p in gone), "ends": Counter(os.path.splitext(p)[1].lower() for p in gone).most_common(6)})
        for p in gone:
            del found[p]
    for d, files in by.items():
        if len(files) < FRAMES or inside(d) or os.path.normcase(d) in rule["opened"]:
            continue
        cut = [p for p, e in files if e in PICTURES and p in found and FRAME.search(os.path.basename(p))]
        if len(cut) >= FRAMES:                  # what else lies there keeps its books
            end = Counter(os.path.splitext(p)[1].lower() for p in cut).most_common(1)[0][0]
            packs.append({"path": d, "kind": "set", "files": len(cut), "kept": len(files) - len(cut), "size": sum(found[p][0] for p in cut), "ends": [(end, len(cut))], "show": sorted(os.path.basename(p) for p in cut)[:: max(1, len(cut) // 6)][:6]})
            for p in cut:
                del found[p]
            continue
        if len(files) < SET:
            continue
        end, k = Counter(e for _, e in files).most_common(1)[0]
        same = [p for p, e in files if e == end and p in found]
        if len(same) < SET or k < .8 * len(files) or end in (".pdf", ".docx", ".doc", ".pptx"):
            continue
        size = sum(found[p][0] for p in same)
        stems = [os.path.basename(p)[:-len(end) or None] for p in same]
        shapes = {re.sub(r"\d+", "0", s) for s in stems}
        hexed = sum(bool(re.fullmatch(r"[0-9a-fA-F_-]{12,}", s)) for s in stems)
        if size / len(same) > 700_000 or len(shapes) > .2 * len(same) and hexed < .7 * len(same) or sum(bool(CAMERA.match(s)) for s in stems) > .5 * len(same):
            continue
        packs.append({"path": d, "kind": "set", "files": len(same), "kept": len(files) - len(same), "size": size, "ends": [(end, len(same))], "show": sorted(os.path.basename(p) for p in same)[:: max(1, len(same) // 6)][:6]})
        for p in same:
            del found[p]


def _weight(n: int) -> str:
    """About how many: a book that is not rewritten each time one file changes."""
    if n < 100:
        return str(n)
    k = 10 ** (len(str(n)) - 2)
    return f"about {n // k * k:,}"


def _read(p: Path, most=6000) -> str:
    try:
        return "" if cloud.far(p) else p.read_bytes()[:most].decode("utf-8", "replace")
    except OSError:
        return ""


NAMES = {".py": "Python", ".java": "Java", ".kt": "Kotlin", ".c": "C", ".h": "C and C++ headers", ".cpp": "C++", ".cs": "C#", ".js": "JavaScript", ".jsx": "JavaScript (React)", ".ts": "TypeScript", ".tsx": "TypeScript (React)", ".html": "HTML", ".css": "CSS", ".scss": "Sass", ".php": "PHP", ".sql": "SQL", ".dart": "Dart", ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".vue": "Vue", ".sh": "Shell", ".bat": "Windows batch"}


def book(pack: dict) -> str:
    """The text of the one book that stands for the whole folder."""
    top = Path(pack["path"])
    out = [f"# {top.name}", ""]
    if pack["kind"] == "set":
        end = pack["ends"][0][0]
        out += [f"A folder of {_weight(pack['files'])} files of the same kind ({end[1:]}), {pack['size'] / 1e6:,.0f} MB in all. It is kept as one book, so that the shelves are not filled by its pieces.", "", "## Some of its files", ""] + [f"- {n}" for n in pack["show"]]
    else:
        what = f"The source of an app ({pack['what']})" if pack["kind"] == "project" else "A folder of technical files"
        out += [f"{what}, {_weight(pack['files'])} files. Its code and settings are kept as this one book." + (" The documents inside it have their own books." if pack.get("kept") else ""), ""]
        langs = [(NAMES.get(e, e[1:].upper()), n) for e, n in pack["ends"] if e]
        if langs:
            total = sum(n for _, n in langs)
            out += ["## Languages", ""] + [f"- {k}: {_weight(n)} files ({100 * n // total}%)" for k, n in langs] + [""]
    try:
        names = sorted(os.scandir(top), key=lambda e: (e.is_file(), e.name.lower()))
    except OSError:
        names = []
    if pack["kind"] != "set":
        readme = next((e.path for e in names if e.is_file() and re.match(r"readme|lisez", e.name, re.I)), None)
        if readme:
            out += ["## What its README says", "", re.sub(r"^#+\s*", "**", _read(Path(readme)).replace("\r", ""), flags=re.M).replace("<", "&lt;"), ""]
        try:
            d = json.loads(_read(top / "package.json", 200_000) or "{}")
            uses = [*d.get("dependencies", {}), *d.get("devDependencies", {})] if isinstance(d, dict) else []
        except ValueError:
            uses = []
        uses = uses or [m[1] for m in re.finditer(r"^([A-Za-z][\w.-]+)", _read(top / "requirements.txt"), re.M)]
        if uses:
            out += ["## What it uses", "", ", ".join(map(str, uses[:40])), ""]
        folders = [e.name for e in names if e.is_dir() and not e.name.startswith(".")]
        if folders:
            out += ["## Its folders", ""] + [f"- {n}" for n in folders[:40]]
    return "\n".join(out).rstrip() + "\n"
