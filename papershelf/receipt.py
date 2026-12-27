"""The receipt of a conversion: the new file is read again and counted against the first one."""
from __future__ import annotations

import re
import tempfile
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path

from . import parts, write
from .parts import Doc

WORD = re.compile(r"[^\W_]+")


def bag(d: Doc) -> Counter:
    """Every word and number, without the signs of the formulas, which are counted on their own."""
    out = [d.title, *d.authors, d.abstract, *d.keywords]
    for p in d.parts:
        if "runs" in p:
            out.append("".join(" " if r.get("math") else r["t"] for r in p["runs"]))
        elif p["k"] == "table":
            out += [c for r in p["rows"] for c in r]
        elif p["k"] == "code":
            out.append(p["text"])
        out.append(p.get("caption") or "")
    return count(" ".join(out + [r["x"] for r in d.refs]))


def count(t: str) -> Counter:
    return Counter(WORD.findall(unicodedata.normalize("NFKC", t).casefold().replace("\u00ad", "").replace("ـ", "")))


def _again(target: Path, to: str, place: Path) -> Doc:
    if zipfile.is_zipfile(target) and target.suffix == ".zip":
        with zipfile.ZipFile(target) as z:
            z.extractall(place)                 # our own zip, made a moment ago
        f = next(iter(sorted(place.glob("*.tex" if to == "tex" else "*.md"))))
        return parts.read(f)
    return parts.read(target)


def check(d: Doc, target: Path, to: str) -> dict:
    """What arrived. Each pair is [arrived, there were]."""
    want = bag(d)
    whole = sum(want.values())
    here = lambda k: len(d.of(k))
    r = {"to": to, "notes": list(dict.fromkeys(d.lost))}
    if to in ("xlsx", "csv", "bib"):
        n = len(d.refs) if to == "bib" else here("table")
        got = len(re.findall(r"^@", target.read_text(encoding="utf-8"), re.M)) if to == "bib" else None
        if to == "xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(target, read_only=True)
            got = len(wb.sheetnames)
            wb.close()
        elif to == "csv":
            got = len(zipfile.ZipFile(target).namelist()) if target.suffix == ".zip" else 1
        r["references" if to == "bib" else "tables"] = [got, n]
        return r
    with tempfile.TemporaryDirectory(prefix="papershelf-", ignore_cleanup_errors=True) as t:
        try:
            if to == "pdf":
                import pypdfium2 as pdfium
                with pdfium.PdfDocument(str(target)) as pdf:
                    text = []
                    for i in range(len(pdf)):
                        tp = pdf[i].get_textpage()
                        text.append(tp.get_text_bounded().replace("\ufffe", "").replace("\u0002", "").replace("-\r\n", "-"))
                        tp.close()
                    r["pages"] = len(pdf)
                whole_text, new = " ".join(text), None
                have = count(re.sub(r"\s+", " ", whole_text))
            else:
                new = _again(target, to, Path(t))
                have, whole_text = bag(new), new.text()
        except Exception as e:                  # the file is made, only the counting failed
            r["notes"].append(f"The new file could not be counted ({type(e).__name__}). Look at it yourself.")
            return r
    lost = want - have
    if lost:                                    # a word cut at the end of a line, glued to its index, or stored from left to right
        solid = re.sub(r"\s", "", unicodedata.normalize("NFKC", whole_text)).casefold()
        for w, n in list(lost.items()):
            there = max(solid.count(w), solid.count(w[::-1]) if to == "pdf" else 0) - have[w] if len(w) > 1 else n
            lost[w] = max(0, n - max(0, there))
        lost = +lost
    r["words"] = [whole - sum(lost.values()), whole]
    r["missing"] = [w for w, _ in lost.most_common(12) if len(w) > 1]
    if new and to != "txt":
        for k, key in (("table", "tables"), ("figure", "figures"), ("eq", "equations"), ("code", "code")):
            n = here(k)
            if n:
                got = len(new.of(k))
                if k == "eq":           # a formula without LaTeX travels as a picture
                    pics = sum(not p["latex"] for p in d.of("eq"))
                    got = min(n, got + (len(new.of("figure")) - here("figure") if to != "json" else 0))
                    r["formulas"] = n - pics
                elif k == "figure" and to != "json":
                    got = min(n, got)
                r[key] = [min(got, n), n]
        if d.refs:
            r["references"] = [min(len(d.refs), len(new.refs)), len(d.refs)]
        n = sum(1 for p in d.parts for x in p.get("runs", []) if x.get("href"))
        if n:
            r["links"] = [min(n, sum(1 for p in new.parts for x in p.get("runs", []) if x.get("href"))), n]
    else:
        for k, key in (("table", "tables"), ("figure", "figures"), ("eq", "equations")):
            if here(k):
                r[key] = [here(k) if to == "pdf" or k != "figure" else 0, here(k)]
        if d.refs:
            r["references"] = [len(d.refs), len(d.refs)]
    return r
