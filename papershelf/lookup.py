"""Optional: complete the details of a paper from arXiv and Crossref.

Only the arXiv number or the DOI printed on the paper is sent. The PDF, its
text and your notes never leave the computer.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .metadata import tokens

AGENT = {"User-Agent": "papershelf/0.1 (https://github.com/jabnoun4070/papershelf)"}
A = "{http://www.w3.org/2005/Atom}"


def _get(url):
    for wait in (5, 20, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=25) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or not wait:
                raise
            time.sleep(wait)


def _clean(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def same_paper(a: str, b: str) -> bool:
    x, y = set(tokens(a)), set(tokens(b))
    return bool(x and y) and len(x & y) / min(len(x), len(y)) > 0.6


def arxiv(ids: list[str]) -> dict:
    out = {}
    for k in range(0, len(ids), 40):
        part = ids[k:k + 40]
        if k:
            time.sleep(3)                       # arXiv asks for one request every three seconds
        root = ET.fromstring(_get("https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
            {"id_list": ",".join(part), "max_results": len(part)})))
        for e in root.iter(f"{A}entry"):
            m = re.search(r"abs/(\d{4}\.\d{4,5})", e.findtext(f"{A}id") or "")
            if m:
                out[m[1]] = {
                    "title": _clean(e.findtext(f"{A}title")),
                    "authors": [_clean(a.findtext(f"{A}name")) for a in e.iter(f"{A}author")],
                    "abstract": _clean(e.findtext(f"{A}summary")),
                    "year": int((e.findtext(f"{A}published") or "0")[:4]) or None, "venue": "arXiv", "source": "arXiv"}
    return out


def crossref(doi: str) -> dict | None:
    m = json.loads(_get("https://api.crossref.org/works/" + urllib.parse.quote(doi)))["message"]
    date = (m.get("published") or m.get("issued") or {}).get("date-parts", [[None]])[0][0]
    return {"title": _clean((m.get("title") or [""])[0]),
            "authors": [_clean(f"{a.get('given', '')} {a.get('family', a.get('name', ''))}") for a in m.get("author", [])],
            "abstract": re.sub(r"^abstract\s*", "", _clean(m.get("abstract")), flags=re.I), "year": date,
            "venue": _clean((m.get("container-title") or [""])[0]), "source": "Crossref"}


def complete(papers: list[dict], cache: dict, log=print) -> None:
    """Fill *cache* (paper id to details) for papers that have an identifier."""
    todo = [p for p in papers if p["id"] not in cache and (p["arxiv"] or p["doi"])]
    if not todo:
        return
    ids = sorted({p["arxiv"] for p in todo if p["arxiv"]})
    found = {}
    try:
        found = arxiv(ids) if ids else {}
    except Exception as e:                      # offline or refused: keep what the PDF says
        log(f"arXiv could not be reached ({e}); keeping the details read from the PDFs.")
    for p in todo:
        d = found.get(p["arxiv"])
        if not d and p["doi"]:
            try:
                d = crossref(p["doi"])
                time.sleep(0.2)
            except Exception as e:
                log(f"Crossref has no answer for {p['doi']} ({e}).")
        if d and same_paper(d["title"], p["title"] if p["title_source"] == "document" else d["title"]):
            cache[p["id"]] = d
