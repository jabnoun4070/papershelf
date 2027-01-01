"""Which files of a folder deserve the shelves: the reader chooses by kind and by size, before anything is read.

The choice of each folder is kept in folders.json. What it leaves out is not touched, and its name is still found by the search for names.
"""
from __future__ import annotations

import os
import time
from collections import defaultdict
from pathlib import Path

from . import cloud, vault

KINDS = {
    "pdf": ("PDF", ".pdf"),
    "word": ("Word and text", ".doc .docx .odt .rtf .txt .md .pages .wps"),
    "slides": ("Slides", ".ppt .pptx .odp .pps .ppsx .key"),
    "sheets": ("Tables", ".xls .xlsx .xlsm .ods .csv .tsv .numbers"),
    "latex": ("LaTeX and references", ".tex .bib .ris .cls .sty .bst"),
    "ebooks": ("E-books", ".epub .mobi .azw .azw3 .djvu .fb2"),
    "pictures": ("Pictures", ".jpg .jpeg .png .webp .gif .bmp .tif .tiff .heic .heif .svg .ico .raw .cr2 .nef .arw .dng .psd .ai .eps"),
    "code": ("Code and notebooks", ".py .ipynb .js .mjs .cjs .mts .cts .ts .jsx .tsx .java .c .h .cpp .hpp .cs .go .rs .rb .php .swift .kt .scala .r .m .jl .lua .pl .sh .bat .ps1 .sql .vb .dart .vue .css .scss .asm .pas .hs .cypher"),
    "web": ("Web pages", ".html .htm .mht .mhtml .xhtml"),
    "mail": ("Mail", ".eml .msg .mbox .pst .ics .vcf"),
    "data": ("Data", ".json .jsonl .xml .yaml .yml .toml .parquet .npy .npz .pkl .h5 .hdf5 .db .sqlite .mat .pt .pth .onnx .safetensors .arff .sav .log"),
    "archives": ("Archives", ".zip .rar .7z .tar .gz .bz2 .xz .tgz"),
    "sound": ("Sound", ".mp3 .wav .flac .ogg .m4a .aac .wma .opus .amr .mid"),
    "video": ("Films and videos", ".mp4 .mkv .avi .mov .wmv .flv .webm .m4v .mpg .mpeg .3gp .ts .vob .srt"),
    "programs": ("Programs and discs", ".exe .msi .dll .iso .img .apk .bin .sys .dat .jar .cab .dmg .deb .vmdk .vdi .ova"),
}
OF = {e: k for k, (_, ends) in reversed(KINDS.items()) for e in ends.split()}
LEFT = ("code", "web", "data", "archives", "sound", "video", "programs", "other")      # what a new folder leaves out until the reader says otherwise: documents, tables, pictures and mail are read
MOST = 100_000_000
SECONDS, FILES = 20, 400_000


def kind(name: str) -> str:
    return OF.get(os.path.splitext(str(name))[1].lower(), "other")


def first() -> dict:
    return {"skip": list(LEFT), "ends": [], "most": MOST}


def clean(d) -> dict:
    """A choice as it came from the page, with only what is known."""
    d = d if isinstance(d, dict) else {}
    most = d.get("most")
    return {"skip": [k for k in dict.fromkeys(d.get("skip") or []) if k in KINDS or k == "other"],
            "ends": sorted({str(e).lower()[:12] for e in d.get("ends") or [] if str(e).startswith(".")})[:80],
            "most": int(most) if isinstance(most, (int, float)) and 0 < most < 1e13 else 0}


def fits(rule: dict, name: str, size: int) -> bool:
    if rule.get("most") and size > rule["most"]:
        return False
    return kind(name) not in rule.get("skip", ()) and os.path.splitext(name)[1].lower() not in rule.get("ends", ())


def all_rules(out) -> dict:
    r = vault.load(Path(out) / "folders.json", {}).get("only", {})
    return {os.path.normcase(k): v for k, v in r.items() if isinstance(v, dict)}


def of(out, folder) -> dict | None:
    return all_rules(out).get(os.path.normcase(str(folder)))


def keep(out, folder, rule) -> None:
    f = Path(out) / "folders.json"
    r = vault.load(f, {})
    only = {k: v for k, v in r.get("only", {}).items() if os.path.normcase(k) != os.path.normcase(str(folder))}
    if rule is not None:
        only[str(folder)] = clean(rule)
    vault.save(f, {**r, "only": only})


def narrow(found: dict, rule: dict | None) -> dict:
    return found if not rule else {p: v for p, v in found.items() if fits(rule, os.path.basename(p), v[0])}


def survey(folder, out) -> dict:
    """How many files of each kind are in a folder and how much they hold. Only names and sizes are asked for."""
    from .library import SKIP_DIRS, SKIP_ENDS, SKIP_NAMES
    ends: dict = defaultdict(lambda: [0, 0])
    up: dict = defaultdict(lambda: [0, 0])      # what lies only in the cloud
    sizes, big, end, n = [0] * 6, [], time.time() + SECONDS, 0
    marks, by = (1e7, 5e7, 1e8, 5e8, 1e9), defaultdict(lambda: [[0, 0] for _ in range(6)])
    todo, own, whole = [str(folder)], os.path.realpath(out), True
    while todo:
        if time.time() > end or n > FILES:
            whole = False
            break
        try:
            entries = list(os.scandir(todo.pop()))
        except OSError:
            continue
        for e in entries:
            name = e.name
            try:
                if e.is_dir(follow_symlinks=False):
                    if not name.startswith(".") and name not in SKIP_DIRS and os.path.realpath(e.path) != own:
                        todo.append(e.path)
                elif not name.startswith((".", "~$")) and name.lower() not in SKIP_NAMES and not name.lower().endswith(SKIP_ENDS):
                    st, x = e.stat(), os.path.splitext(name)[1].lower()
                    s = st.st_size
                    if cloud.only(st):
                        up[kind("a" + x)][0] += 1
                        up[kind("a" + x)][1] += s
                    n += 1
                    ends[x][0] += 1
                    ends[x][1] += s
                    at = sum(s > m for m in marks)
                    sizes[at] += 1
                    c = by[x][at]
                    c[0] += 1
                    c[1] += s
                    if s > 5e7:
                        big.append([s, e.path])
            except OSError:
                continue
    big.sort(reverse=True)
    groups: dict = defaultdict(lambda: {"n": 0, "size": 0, "ends": []})
    for x, (k, s) in sorted(ends.items(), key=lambda i: -i[1][1]):
        g = groups[kind("a" + x)]
        g["n"] += k
        g["size"] += s
        g["ends"].append({"end": x or "", "n": k, "size": s, "by": by[x]})
    return {"path": str(folder), "n": n, "size": sum(s for _, s in ends.values()), "whole": whole, "marks": marks, "away": [sum(v[0] for v in up.values()), sum(v[1] for v in up.values())], "big": [{"size": s, "path": p} for s, p in big[:12]],
            "kinds": [{"id": k, "name": KINDS[k][0] if k in KINDS else "Other files", **groups[k], "away": up[k][0]} for k in [*KINDS, "other"] if k in groups]}
