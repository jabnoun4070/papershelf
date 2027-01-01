"""The world outside the library: look for papers, check references, follow a subject.

Everything here happens only when the reader asks, or for a subject the reader follows. What leaves the computer is a few words: the search, a DOI, the title of a reference. No file and no page is ever sent.

Asked are Crossref, DataCite, arXiv, DBLP and OpenAlex. Google Scholar and ResearchGate have no door for programs, so the pages only link to them.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import difflib
import http.client
import ipaddress
import json
import re
import secrets
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from . import __version__, locker, vault
from .lookup import A, _clean
from .metadata import fold
from .works import Stopped

AGENT = {"User-Agent": f"Papershelf/{__version__} (https://github.com/jabnoun4070/papershelf)"}
SOURCES = {"crossref": "Crossref", "arxiv": "arXiv", "dblp": "DBLP", "openalex": "OpenAlex"}
MOST = 120_000_000                              # the largest PDF that is taken
LOCK = threading.Lock()
PAUSE = {"api.crossref.org": 1.05, "export.arxiv.org": 3.05, "dblp.org": 1.1, "api.openalex.org": .15, "api.datacite.org": .3}      # what each of them asks for between two questions
_last: dict = {}
_gates: dict = {h: threading.Lock() for h in PAUSE}
_line = {"one": threading.Semaphore(1), "three": threading.Semaphore(3)}       # Crossref answers three at once to those who give an address, else one
MAIL = {"to": ""}


class Away(ValueError):
    """A source that does not answer."""


def _get(url: str, wait=25) -> bytes:
    host = urllib.parse.urlsplit(url).hostname
    polite = host == "api.crossref.org" and MAIL["to"]
    if polite:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode({"mailto": MAIL["to"]})
    for n in range(3):
        with _gates[host]:                      # one after the other, with the pause that the source asks for
            time.sleep(max(0, _last.get(host, 0) + (.36 if polite else PAUSE[host]) - time.monotonic()))
            _last[host] = time.monotonic()
        try:
            with _line["three" if polite or host != "api.crossref.org" else "one"], urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=wait) as r:
                return r.read(30_000_000)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise LookupError(url) from None
            if e.code in (429, 500, 502, 503, 504) and n < 2:
                try:
                    rest = float(e.headers.get("Retry-After") or 3 * (n + 1))
                except ValueError:
                    rest = 3 * (n + 1)
                if rest <= 20:
                    time.sleep(rest)
                    continue
            raise Away("limit" if e.code in (402, 429) else "key" if e.code in (401, 403) and host == "api.openalex.org" else f"error {e.code}") from None
        except (OSError, http.client.HTTPException) as e:
            why = getattr(e, "reason", e)
            if isinstance(why, ssl.SSLCertVerificationError):
                raise Away("certificate") from None
            if n < 1:
                time.sleep(1)
                continue
            raise Away("slow" if isinstance(why, TimeoutError) or "timed out" in str(why) else "no answer") from None
    raise Away("no answer")


def _json(url):
    try:
        return json.loads(_get(url))
    except json.JSONDecodeError:
        raise Away("no answer") from None


# ---------- one form for the answers of all sources ----------
KIND = {"journal-article": "article", "article": "article", "review": "article", "proceedings-article": "inproceedings", "book-chapter": "incollection", "reference-entry": "incollection", "book": "book", "monograph": "book", "edited-book": "book", "dissertation": "phdthesis", "report": "techreport",
        "Journal Articles": "article", "Conference and Workshop Papers": "inproceedings", "Books and Theses": "book", "Parts in Books or Collections": "incollection"}
WITHDRAWN = {"retraction": "retracted", "withdrawal": "withdrawn", "removal": "removed", "partial_retraction": "partly retracted", "expression_of_concern": "under doubt", "expression-of-concern": "under doubt", "concern": "under doubt"}


def _doi(t) -> str:
    return re.sub(r"^(?:https?://)?(?:dx\.)?doi\.org/|^doi:\s*", "", str(t or "").strip(), flags=re.I).lower()


def _year(m, *names):
    for n in names:
        p = ((m.get(n) or {}).get("date-parts") or [[None]])[0]
        if p and p[0]:
            return int(p[0])
    return None


def of_crossref(m: dict) -> dict:
    who = [_clean(f"{a.get('given', '')} {a.get('family', a.get('name', ''))}") for a in m.get("author") or m.get("editor") or []]
    title = _clean((m.get("title") or [""])[0])
    gone = re.match(r"(?:(retracted|withdrawn|removed)(?: article)?|(expression of concern))\s*:\s*", title, re.I)       # some publishers write it before the title
    title = title[gone.end():] if gone else title
    if m.get("subtitle") and _clean(m["subtitle"][0]).lower() not in title.lower():
        title += ": " + _clean(m["subtitle"][0])
    # corrections are named too, but only a withdrawal changes whether the work can be cited
    bad = [(WITHDRAWN[u["type"]], u.get("DOI", ""), _year(u, "updated")) for u in m.get("updated-by") or [] if u.get("type") in WITHDRAWN]
    bad.sort(key=lambda b: b[0] == "under doubt")
    if gone and not bad:
        bad = [("under doubt" if gone[2] else gone[1].lower(), "", None)]
    return _tidy({"title": title, "authors": who, "year": _year(m, "published", "published-print", "issued", "published-online", "created"), "years": sorted({y for n in ("published-print", "published-online", "issued", "published") if (y := _year(m, n))}),
                  "venue": _clean((m.get("container-title") or m.get("institution") and [m["institution"][0].get("name")] or [""])[0]), "doi": _doi(m.get("DOI")), "issn": (m.get("ISSN") or [])[:2], "volume": m.get("volume"), "number": m.get("issue"), "pages": m.get("page"), "publisher": _clean(m.get("publisher")),
                  "cited": m.get("is-referenced-by-count"), "kind": KIND.get(m.get("type"), "misc"), "abstract": re.sub(r"^abstract\s*", "", _clean(m.get("abstract")), flags=re.I)[:3000], "bad": {"what": bad[0][0], "doi": bad[0][1], "year": bad[0][2]} if bad else None, "source": "crossref"})


def of_openalex(m: dict) -> dict:
    where, b, free = m.get("primary_location") or {}, m.get("biblio") or {}, m.get("best_oa_location") or {}
    words = m.get("abstract_inverted_index") or {}
    text = " ".join(w for _, w in sorted((n, w) for w, l in words.items() for n in l)) if words else ""
    doi = _doi(m.get("doi"))
    ax = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", f"{free.get('landing_page_url')} {free.get('pdf_url')} {where.get('landing_page_url')}") or re.fullmatch(r"10\.48550/arxiv\.(\d{4}\.\d{4,5})", doi)
    a, z = b.get("first_page"), b.get("last_page")
    return _tidy({"title": _clean(m.get("title") or m.get("display_name")), "authors": [_clean((a.get("author") or {}).get("display_name") or a.get("raw_author_name")) for a in m.get("authorships") or []], "year": m.get("publication_year"), "venue": _clean((where.get("source") or {}).get("display_name")), "issn": [x for x in [(where.get("source") or {}).get("issn_l")] if x],
                  "doi": "" if doi.startswith("10.48550/arxiv.") else doi, "arxiv": ax[1] if ax else "", "volume": b.get("volume"), "number": b.get("issue"), "pages": f"{a}-{z}" if a and z and a != z else a, "cited": m.get("cited_by_count"),
                  "kind": "inproceedings" if (where.get("source") or {}).get("type") == "conference" else KIND.get(m.get("type"), "misc"), "abstract": text[:3000], "pdf": free.get("pdf_url") or "", "bad": {"what": "retracted", "doi": "", "year": None} if m.get("is_retracted") else None, "openalex": str(m.get("id") or "").rsplit("/", 1)[-1], "source": "openalex"})


def of_dblp(m: dict) -> dict:
    who = (m.get("authors") or {}).get("author") or []
    who = [who] if isinstance(who, dict) else who
    ee = m.get("ee") or ""
    ee = ee[0] if isinstance(ee, list) else ee
    v = m.get("venue") or ""
    ax = re.search(r"(\d{4}\.\d{4,5})", f"{m.get('volume')} {ee}") if v == "CoRR" else None
    return _tidy({"title": _clean(m.get("title")).rstrip("."), "authors": [re.sub(r"\s+\d{4}$", "", _clean(a.get("text") if isinstance(a, dict) else a)) for a in who], "year": int(m["year"]) if str(m.get("year", "")).isdigit() else None, "venue": "" if ax else ", ".join(v) if isinstance(v, list) else v, "doi": "" if ax else _doi(m.get("doi")), "arxiv": ax[1] if ax else "",
                  "volume": None if ax else m.get("volume"), "number": m.get("number"), "pages": m.get("pages"), "kind": "misc" if ax else KIND.get(m.get("type"), "misc"), "source": "dblp"})


def of_arxiv(e) -> dict:
    i = re.search(r"abs/([a-z\-]+(?:\.[A-Z]{2})?/\d{7}|\d{4}\.\d{4,5})", e.findtext(f"{A}id") or "")
    n = "{http://arxiv.org/schemas/atom}"
    return _tidy({"title": _clean(e.findtext(f"{A}title")), "authors": [_clean(a.findtext(f"{A}name")) for a in e.iter(f"{A}author")], "year": int((e.findtext(f"{A}published") or "0")[:4]) or None, "day": (e.findtext(f"{A}published") or "")[:10], "arxiv": i[1] if i else "", "doi": _doi(e.findtext(f"{n}doi")), "note": _clean(e.findtext(f"{n}journal_ref")), "kind": "misc", "abstract": _clean(e.findtext(f"{A}summary"))[:3000],
                  "bad": {"what": "withdrawn", "doi": "", "year": None} if re.search(r"\b(?:this (?:paper|article|submission) has been|paper) withdrawn\b", (e.findtext(f"{A}summary") or "")[:300] + (e.findtext(f"{n}comment") or ""), re.I) else None, "source": "arxiv"})


def of_datacite(m: dict) -> dict:
    who = [f"{c['givenName']} {c['familyName']}" if c.get("familyName") and c.get("givenName") else " ".join(x.strip() for x in reversed((c.get("name") or "").split(",", 1))) for c in m.get("creators") or []]
    by = m.get("publisher")
    return _tidy({"title": _clean((m.get("titles") or [{}])[0].get("title")), "authors": [_clean(w) for w in who], "year": int(m["publicationYear"]) if str(m.get("publicationYear") or "").isdigit() else None, "publisher": by.get("name") if isinstance(by, dict) else by, "doi": _doi(m.get("doi")),
                  "kind": {"JournalArticle": "article", "ConferencePaper": "inproceedings", "Dissertation": "phdthesis", "Report": "techreport", "Book": "book"}.get((m.get("types") or {}).get("resourceTypeGeneral"), "misc"), "source": "datacite"})


def _tidy(r: dict) -> dict:
    r = {k: v for k, v in r.items() if v not in (None, "", [])}
    r.setdefault("title", "")
    r.setdefault("authors", [])
    if r.get("arxiv") and not r.get("pdf"):
        r["pdf"] = f"https://arxiv.org/pdf/{r['arxiv']}"
    return r


def _arxiv(**q) -> list[dict]:
    try:
        root = ET.fromstring(_get("https://export.arxiv.org/api/query?" + urllib.parse.urlencode(q)))
    except ET.ParseError:
        raise Away("no answer") from None
    return [r for r in map(of_arxiv, root.iter(f"{A}entry")) if r["title"] and r.get("arxiv")]


def _alex(out, path: str, **q) -> dict:
    k = locker.get(out, "openalex")
    return _json(f"https://api.openalex.org/{path}?" + urllib.parse.urlencode({**q, **({"api_key": k} if k else {})}))


# ---------- looking for papers ----------
def look(out, source: str, text: str, since=0, newest=False, n=20) -> list[dict]:
    if source == "crossref":
        q = {"query.bibliographic": text, "rows": n, **({"filter": f"from-pub-date:{since}"} if since else {}), **({"sort": "published", "order": "desc"} if newest else {})}
        return [of_crossref(m) for m in _json("https://api.crossref.org/works?" + urllib.parse.urlencode(q))["message"]["items"] if m.get("title")]
    if source == "arxiv":
        w = re.findall(r"[^\W_]+", text)[:12]
        rows = _arxiv(search_query=" AND ".join(f"all:{x}" for x in w), max_results=n, **({"sortBy": "submittedDate", "sortOrder": "descending"} if newest else {})) if w else []
        return [r for r in rows if not since or (r.get("year") or 0) >= since]
    if source == "dblp":
        d = _json("https://dblp.org/search/publ/api?" + urllib.parse.urlencode({"q": text, "format": "json", "h": n}))
        rows = [of_dblp(h["info"]) for h in ((d.get("result") or {}).get("hits") or {}).get("hit") or []]
        return [r for r in rows if not since or (r.get("year") or 0) >= since]
    q = {"search": text, "per_page": n, **({"filter": f"from_publication_date:{since}-01-01"} if since else {}), **({"sort": "publication_date:desc"} if newest else {})}
    return [of_openalex(m) for m in _alex(out, "works", **q)["results"]]


def _k(t: str) -> str:
    return re.sub(r"[^a-z0-9\u0600-\u06ff]", "", fold(t or ""))


def merge(lists: list[list[dict]]) -> list[dict]:
    """The same work from several sources is one row. The order mixes the lists, so that no source comes first by itself."""
    rows, at = [], {}
    for n in range(max(map(len, lists), default=0)):
        for l in lists:
            if n >= len(l):
                continue
            r = l[n]
            ids = [x for x in (r.get("doi") and "d" + r["doi"], r.get("arxiv") and "a" + r["arxiv"], len(_k(r["title"])) > 20 and "t" + _k(r["title"])) if x]
            old = next((at[i] for i in ids if i in at), None)
            if old is None:
                rows.append({**r, "from": [r["source"]], "_": 1 / (n + 3)})
                old = len(rows) - 1
            else:
                o = rows[old]
                o["_"] += 1 / (n + 3)
                if r["source"] not in o["from"]:
                    o["from"].append(r["source"])
                if o["kind"] == "misc" and r["kind"] != "misc":         # the published form counts more than the first draft
                    for k in ("kind", "venue", "year", "volume", "number", "pages", "doi"):
                        if r.get(k):
                            o[k] = r[k]
                for k, v in r.items():
                    if k == "cited":
                        o[k] = max(o.get(k, 0), v)
                    elif k not in o:
                        o[k] = v
            for i in ids:
                at.setdefault(i, old)
    for r in rows:
        r.pop("source", None)
    return rows


# ---------- the papers of a person ----------
NOT_NAMES = set("a an and the of in on for with to from by or as is are via using based new novel study review survey analysis approach method methods model models learning deep machine neural network networks data language speech image video text emotion recognition detection classification system systems theory "
                "algorithm algorithms quantum climate change health care cancer disease energy water social media education school teaching knowledge graph graphs graphe large small multi cross self attention transformer transformers retrieval generation prediction estimation optimization control design software engineering "
                "computer computing vision artificial intelligence natural processing world covid pandemic history economics physics biology chemistry medicine clinical trial le la les des du de une un et pour dans sur avec par analyse apprentissage reconnaissance traitement etude methode donnees langue enseignement".split())


def named(text: str) -> bool:
    """Whether these words could be the name of a person."""
    w = re.findall(r"[^\W\d_][\w'’.-]*", text)
    return 2 <= len(w) <= 4 and " ".join(w) == " ".join(text.replace(",", " ").split()) and not {fold(x) for x in w} & NOT_NAMES and any(len(x.strip(".")) > 2 for x in w)


def is_by(authors: list, who: str) -> bool:
    """One of these authors has this name, in either order, with accents or without, and also as J. Jabnoun."""
    want = [w for w in re.findall(r"\w+", fold(who))]
    for a in authors:
        have = re.findall(r"\w+", fold(a))
        if not have or not want:
            continue
        rest = list(have)
        ok = full = 0
        for w in want:
            hit = next((x for x in rest if x == w), None) or next((x for x in rest if (len(x) == 1 or len(w) == 1) and x[0] == w[0]), None)
            if hit:
                rest.remove(hit)
                ok += 1
                full += len(hit) > 2 and hit == w
        if ok == len(want) and full:
            return True
    return False


def people(out, name: str) -> list[dict]:
    """The profiles of OpenAlex with this name."""
    rows = []
    for a in _alex(out, "authors", search=name, per_page=10)["results"]:
        names = [a.get("display_name") or "", *(a.get("display_name_alternatives") or [])]
        if is_by(names, name):
            rows.append({"id": str(a.get("id", "")).rsplit("/", 1)[-1], "name": _clean(a.get("display_name")), "orcid": str(a.get("orcid") or "").rsplit("/", 1)[-1], "works": a.get("works_count") or 0, "cited": a.get("cited_by_count") or 0,
                         "where": [_clean(i.get("display_name")) for i in a.get("last_known_institutions") or []][:2], "topics": [_clean(t.get("display_name")) for t in a.get("topics") or []][:3]})
    return sorted(rows, key=lambda r: -r["works"])[:6]


def by(out, name: str, who="", since=0) -> dict:
    """What a person wrote. who: a profile of OpenAlex; without it, every work that carries the name is taken."""
    name, quiet, lists, found = " ".join(str(name or "").replace(",", " ").split())[:100], {}, [], []
    MAIL["to"] = state(out)["mail"]

    def alex():
        l = [{"id": who}] if re.fullmatch(r"A\d{4,14}", who or "") else people(out, name)
        found.extend(p for p in l if p.get("name"))
        rows = []
        for p in l[:4]:
            got = _alex(out, "works", filter=f"author.id:{p['id']}" + (f",from_publication_date:{since}-01-01" if since else ""), per_page=100, sort="publication_date:desc")
            rows += [of_openalex(m) for m in got["results"]]
        return rows

    def crossref():
        q = {"query.author": name, "rows": 60, **({"filter": f"from-pub-date:{since}"} if since else {})}
        return [r for m in _json("https://api.crossref.org/works?" + urllib.parse.urlencode(q))["message"]["items"] if m.get("title") and is_by((r := of_crossref(m))["authors"], name)]

    def arxiv():
        w = re.findall(r"[^\W_]+", fold(name))
        return [r for r in _arxiv(search_query=" AND ".join(f"au:{x}" for x in w), max_results=60, sortBy="submittedDate", sortOrder="descending") if is_by(r["authors"], name)]

    def dblp():
        return [r for r in look(out, "dblp", name, since, n=60) if is_by(r["authors"], name)]
    jobs = {"openalex": alex, **({} if who else {"crossref": crossref, "arxiv": arxiv, "dblp": dblp})}
    with cf.ThreadPoolExecutor(4) as pool:
        run = {k: pool.submit(f) for k, f in jobs.items()}
        for k, j in run.items():
            try:
                lists.append(j.result())
            except (Away, LookupError, KeyError, TypeError) as e:
                quiet[k] = str(e) if isinstance(e, Away) else "no answer"
    if not lists:
        raise ValueError("None of the sources answered. Is this computer connected to the internet?")
    rows = merge(lists)
    rows.sort(key=lambda r: (r.get("year") or 0, r.get("cited", 0)), reverse=True)
    for r in rows:
        r.pop("_", None)
    return {"rows": mark(out, rows[:200]), "quiet": quiet, "asked": name, "people": found, "by": name}


def search(out, text: str, sources=("crossref", "arxiv", "dblp"), since=0, order="fit", person=None) -> dict:
    """person: True for the papers of a person, False for a subject; otherwise the words decide."""
    text = " ".join(str(text or "").split())[:300]
    m = re.match(r"(?:papers?|articles?|publications?|works?|travaux) (?:by|of|de) (.+)$", text, re.I)
    if m and named(m[1]):
        text, person = m[1], True if person is None else person
    if person or person is None and named(text):
        try:
            r = by(out, text, since=since)
        except ValueError:
            if person:
                raise
            r = {"rows": []}
        if r["rows"] or person:                 # a name that wrote nothing may still be a subject
            if order == "cited":
                r["rows"].sort(key=lambda x: -x.get("cited", 0))
            return r
    if len(text) < 2:
        raise ValueError("Write what the papers should be about.")
    d = re.search(r"10\.\d{4,9}/[^\s\"<>]+", text)
    a = re.fullmatch(r"(?:arxiv:\s*|https?://arxiv\.org/(?:abs|pdf)/)?(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?", text, re.I)
    if d or a:                                  # a number names one work
        r = one(out, d[0].rstrip(".,;)") if d else "", a[1] if a else "")
        return {"rows": mark(out, [r] if r else []), "quiet": {}, "asked": text}
    use, lists, quiet = [s for s in SOURCES if s in sources] or ["crossref"], {}, {}
    MAIL["to"] = state(out)["mail"]
    with cf.ThreadPoolExecutor(4) as pool:
        jobs = {pool.submit(look, out, s, text, since, order == "new"): s for s in use}
        for j in cf.as_completed(jobs):
            try:
                lists[jobs[j]] = j.result()
            except (Away, LookupError, KeyError, TypeError) as e:
                quiet[jobs[j]] = str(e) if isinstance(e, Away) else "no answer"
    if not lists:
        raise ValueError("None of the sources answered. Is this computer connected to the internet?")
    rows = merge([lists[s] for s in use if s in lists])
    if order == "new":
        rows.sort(key=lambda r: (r.get("year") or 0, r.get("day") or ""), reverse=True)
    elif order == "cited":
        rows.sort(key=lambda r: -r.get("cited", 0))
    else:                                       # words of the search in the title count, and being named by several sources
        w = set(re.findall(r"\w{3,}", fold(text)))
        rows.sort(key=lambda r: -(r["_"] + .35 * len(w & set(re.findall(r"\w{3,}", fold(r["title"])))) / max(1, len(w))))
    for r in rows:
        r.pop("_", None)
    return {"rows": mark(out, rows[:60]), "quiet": quiet, "asked": text}


def one(out, doi="", arxiv="") -> dict | None:
    """The work that a number stands for. None when nobody knows it."""
    doi, r = _doi(doi), None
    m = re.fullmatch(r"10\.48550/arxiv\.(\d{4}\.\d{4,5})(?:v\d+)?", doi)
    if m:
        doi, arxiv = "", m[1]
    if doi:
        try:
            r = of_crossref(_json("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/"))["message"])
        except LookupError:
            try:                                # data, programs and drafts are registered at DataCite
                r = of_datacite(_json("https://api.datacite.org/dois/" + urllib.parse.quote(doi, safe="/"))["data"]["attributes"])
            except LookupError:
                r = None
    elif arxiv:
        r = next(iter(_arxiv(id_list=arxiv, max_results=1)), None)
    return {**{k: v for k, v in r.items() if k != "source"}, "from": [r["source"]]} if r else None


def around(out, doi="", arxiv="", title="", what="citing") -> dict:
    """The works that cite a work, that it cites, or that stand near it. Only OpenAlex knows this."""
    i = _doi(doi) or (f"10.48550/arxiv.{arxiv}" if arxiv else "")
    m = None
    try:
        if i:
            m = _alex(out, "works/doi:" + urllib.parse.quote(i, safe="/"))
    except LookupError:
        pass
    if not m and title:
        m = next((x for x in _alex(out, "works", search=re.sub(r"[^\w\s-]", " ", title)[:250], per_page=5)["results"] if alike(x.get("title") or "", title) > .9), None)
    if not m:
        raise ValueError("OpenAlex does not know this work.")
    me = str(m["id"]).rsplit("/", 1)[-1]
    if what == "near":
        ids = [str(x).rsplit("/", 1)[-1] for x in m.get("related_works") or []][:40]
        q = {"filter": "openalex:" + "|".join(ids)} if ids else None
    else:
        q = {"filter": ("cites:" if what == "citing" else "cited_by:") + me, "sort": "cited_by_count:desc"}
    d = _alex(out, "works", per_page=50, **q) if q else {"results": [], "meta": {"count": 0}}
    rows = [of_openalex(x) for x in d["results"]]
    for r in rows:
        r["from"] = [r.pop("source")]
    return {"of": of_openalex(m), "rows": mark(out, rows), "count": (d.get("meta") or {}).get("count", len(rows)), "what": what}


def shelf(out) -> dict:
    """The works that are on the shelves, by their numbers and titles."""
    from .remind import _script
    at = {}
    for p in _script(out, "library.js").get("papers", []):
        for k in (p.get("doi") and "d" + p["doi"].lower(), p.get("arxiv") and "a" + p["arxiv"], len(_k(p["title"])) > 14 and "t" + _k(p["title"])):
            if k:
                at.setdefault(k, p["id"])
    return at


def mark(out, rows: list[dict]) -> list[dict]:
    at, kept = shelf(out), {x["key"] for x in state(out)["kept"]}
    for r in rows:
        r["key"] = name(r)
        r["here"] = at.get("d" + r.get("doi", "-")) or at.get("a" + r.get("arxiv", "-")) or at.get("t" + _k(r["title"])) or ""
        r["kept"] = r["key"] in kept
    return rows


def name(r: dict) -> str:
    return r.get("doi") or r.get("arxiv") or _k(r["title"])[:80]


# ---------- checking references ----------
def alike(a: str, b: str) -> float:
    """How close two titles are, 0 to 1. A subtitle that one of them leaves out costs little."""
    x, y = _k(a), _k(b)
    if not x or not y:
        return 0
    if x == y:
        return 1
    short, long = sorted((x, y), key=len)
    if len(short) > 18 and long.startswith(short):
        return .95 if len(short) > .45 * len(long) else .9
    return difflib.SequenceMatcher(None, x, y, autojunk=False).ratio()


def _family(w: str) -> str:
    w = w.split(",")[0] if "," in w else (w.split() or [""])[-1]
    return _k(w)


def judge(r: dict, w: dict) -> dict:
    """What is different between a reference as it is written and the work as it is registered."""
    out, said_ = {}, fold(r.get("x") or "")
    t = alike(r.get("t") or "", w["title"])
    words_ = re.findall(r"\w{3,}", fold(w["title"]))        # a page in two columns can put the words of a line in another order
    if r.get("t") and t < .9 and _k(w["title"]) not in _k(said_) and not (len(words_) > 3 and sum(x in said_ for x in words_) >= .85 * len(words_)):
        out["title"] = [r["t"], w["title"]]
    years = {y for y in [w.get("year"), *(w.get("years") or [])] if y}
    if r.get("year") and years and min(abs(r["year"] - y) for y in years) > 1:
        out["year"] = [r["year"], w["year"]]
    first = _family(w["authors"][0]) if w["authors"] else ""
    if first and r.get("a"):
        mine = [_family(a) for a in r.get("authors") or []] or [_k(r["a"])]
        if first not in mine and first not in _k(said_) and not any(difflib.SequenceMatcher(None, first, m).ratio() > .8 for m in mine if m):
            out["author"] = [r["a"], w["authors"][0]]
    return out


def _seek(out, r: dict, title: str) -> tuple:
    """The work that a title stands for, asked from one source after the other: (work, how close, a source was away)."""
    plain_ = re.sub(r"[^\w\s-]", " ", title)[:200]
    ask_ = {"crossref": lambda: look(out, "crossref", (r.get("x") or f"{title} {r.get('a') or ''}")[:400], n=8), "arxiv": lambda: _arxiv(search_query=f'ti:"{plain_}"', max_results=4), "dblp": lambda: look(out, "dblp", plain_, n=4), "openalex": lambda: look(out, "openalex", plain_, n=5)}
    best, near, away = 0, None, False
    for src, fn in ask_.items():
        try:
            rows = fn()
        except (Away, LookupError, KeyError, TypeError):
            away = away or src != "openalex"          # computer science is often only on arXiv and in DBLP: without them “nobody knows it” is not said
            continue
        for x in rows:                          # among works of one title, the one of the right year and author
            off = judge(r, x)
            v = alike(title, x["title"]) - .03 * len([k for k in off if k != "title"]) - (.02 if not x["authors"] else 0)
            if v > best:
                best, near = v, x
        if best > .97:                          # title, year and author agree: no other source is needed
            break
    return near, best, away


def check(out, r: dict, memo: dict) -> dict:
    """One reference: {state, work, off}. States: good, add, off, bad, near, none, skip, away."""
    title, doi, ax = (r.get("t") or "").strip(), r.get("doi") or "", r.get("arxiv") or ""
    if not doi and not ax and (len(_k(title)) < 12 or re.search(r"https?://|www\.", r.get("x") or "") and not r.get("year")):
        return {"state": "skip"}                # a website, or nothing to look for

    def known(k, fn):
        if k not in memo:
            memo[k] = fn()
        return memo[k]
    by, away = None, False
    if doi or ax:
        try:
            by = known(doi or ax, lambda: one(out, doi, ax))
        except Away:
            away = True
    off = judge(r, by) if by else {}
    if by and ("title" not in off or len(_k(title)) < 12):
        return {"state": "bad" if by.get("bad") else "off" if off else "add" if by.get("doi") and not doi else "good", "work": by, "off": off}
    if len(_k(title)) < 12:
        return {"state": "away"} if away else {"state": "off", "wrong": doi or ax}
    near, best, gone = known("t" + _k(title) + str(r.get("year") or "") + _k(r.get("a") or ""), lambda: _seek(out, r, title))
    diff = judge(r, near) if near else {}
    sure = near and best > .85 and len([k for k in diff if k != "title"]) < 2
    if by:                                      # the number belongs to another work; the right one is named when it was found
        return {"state": "off", "other": by, "off": off, "work": near if sure else None}
    web = not doi and not ax and re.search(r"https?://|www\.|github", r.get("x") or "")
    if web and not (sure and not diff):         # programs and websites are seldom registered
        return {"state": "away" if gone and not near else "skip"}
    if not near or best < .75:
        return {"state": "away"} if away or gone else {"state": "off", "wrong": doi or ax} if doi or ax else {"state": "none"}
    if not sure:
        return {"state": "near", "work": near, "off": diff}
    if near.get("bad"):
        return {"state": "bad", "work": near, "off": diff}
    if (doi or ax) and not away:
        return {"state": "off", "wrong": doi or ax, "work": near, "off": diff}
    if doi or ax:                               # found by its title; the number itself could not be asked for now
        return {"state": "off" if diff else "good", "work": near, "off": diff, "unasked": doi or ax}
    return {"state": "off" if diff else "add" if near.get("doi") else "good", "work": near, "off": diff}


def read_list(text: str) -> list[dict]:
    """References that were pasted: BibTeX, RIS, or one reference on each line or paragraph."""
    from . import cite, refs
    text = str(text or "").replace("\r\n", "\n")[:600_000]
    if re.search(r"@\w+\s*\{", text) or re.search(r"^TY  -", text, re.M):
        return cite.read_bib(text)[:500]
    mark_ = r"^\s*(?:\[\w{1,12}\]|\(?\d{1,3}[.)])\s+"
    parts = re.split(r"\n\s*\n", text.strip())
    if len(re.findall(mark_, text, re.M)) > 1:
        parts = re.split(rf"\n(?={mark_[1:]})", text.strip())
    elif len(parts) < 2:
        parts = text.strip().split("\n")
    out = []
    for p in parts:
        x = re.sub(mark_, "", " ".join(p.split()))
        if len(x) > 14:
            out.append({"n": str(len(out) + 1), "x": x, **refs.parse(x)})
    return out[:500]


def _part(where: Path) -> Path:
    return where.with_name(where.name.replace("check-", "part-", 1))


def begun(out) -> list[dict]:
    """Checks that did not come to their end: {about, n, of, going}. going: the program was closed under it, and it goes on by itself."""
    out_ = []
    for f in sorted((Path(out) / "scholar").glob("part-*.json")):
        d = vault.load(f, {})
        if isinstance(d.get("rows"), list) and isinstance(d.get("about"), dict) and re.fullmatch(r"[0-9a-f]{12}", str(d["about"].get("id"))):
            out_.append({"about": d["about"], "n": len(d.get("done") or []), "of": len(d["rows"]), "going": bool(d.get("going")), "rows": d["rows"]})
    return out_


def go_on(out, on=True) -> None:
    """The check that was just cut short goes on after the next start, or waits for the reader."""
    for f in (Path(out) / "scholar").glob("part-*.json"):
        d = vault.load(f, {})
        if d.get("rows") and (time.time() - f.stat().st_mtime < 90 if on else d.get("going")):
            vault._write(f, json.dumps({**d, "going": on}, ensure_ascii=False))


def doctor(out, rows: list[dict], where: Path, about: dict, step) -> str:
    """Check a whole list. The result is kept and is shown again without asking anybody. A check that was cut short goes on where it was."""
    MAIL["to"] = state(out)["mail"]
    memo, done, twice, part, whole = {}, [], {}, _part(where), rows
    had = vault.load(part, {}) if part.is_file() else {}
    if had.get("rows") == json.loads(json.dumps(rows)) and isinstance(had.get("done"), list) and time.time() - had.get("on", 0) < 7 * 86400:
        done = had["done"][:len(rows)]
        for n, d in enumerate(done, 1):
            twice.setdefault(name(d["work"]) if d.get("work") and d["state"] != "near" else _k(d.get("t") or ""), d.get("n") or str(n))
        rows = rows[len(done):]
    part.parent.mkdir(parents=True, exist_ok=True)

    def put(going=True):
        vault._write(part, json.dumps({"about": about, "on": int(time.time()), "rows": whole, "done": done, "going": going}, ensure_ascii=False))
    put()
    start = len(done)
    ids = sorted({r["arxiv"] for r in rows if r.get("arxiv") and not r.get("doi")})
    for k in range(0, len(ids), 40):            # arXiv answers for many numbers at once
        try:
            step(start, len(whole), "arXiv")
        except Stopped:
            put(False)
            raise
        try:
            found = {w["arxiv"]: {**{a: b for a, b in w.items() if a != "source"}, "from": ["arxiv"]} for w in _arxiv(id_list=",".join(ids[k:k + 40]), max_results=40)}
            memo.update({i: found.get(i) for i in ids[k:k + 40]})
        except Away:
            break
    pool = cf.ThreadPoolExecutor(4 if MAIL["to"] else 2)
    try:
        for n, (r, got) in enumerate(zip(rows, pool.map(lambda r: check(out, r, memo), rows)), start + 1):
            step(n, len(whole), (r.get("t") or r.get("x") or "")[:90])
            key_ = name(got["work"]) if got.get("work") and got["state"] != "near" else _k(r.get("t") or "")
            if len(key_) > 8:
                if key_ in twice:
                    got["again"] = twice[key_]
                twice.setdefault(key_, r.get("n") or str(n))
            done.append({**{k: r[k] for k in ("n", "x", "t", "a", "year", "doi", "arxiv", "key", "type", "fields", "authors") if r.get(k)}, **got})
            if not n % 6:
                put()
    except Stopped:
        put(False)
        raise Stopped(f"Stopped. {len(done)} of {len(whole)} are checked, and they are kept.") from None
    finally:                                    # what still waits in the row is not asked any more
        pool.shutdown(wait=False, cancel_futures=True)
    part.unlink(missing_ok=True)
    count = {s: sum(d["state"] == s for d in done) for s in ("good", "add", "off", "bad", "near", "none", "skip", "away")}
    where.parent.mkdir(parents=True, exist_ok=True)
    vault._write(where, json.dumps({"about": about, "on": int(time.time()), "count": count, "rows": done}, ensure_ascii=False))
    return f"{len(done)} references checked."


def place(out, i: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{12}", i or ""):
        raise ValueError("The request could not be read.")
    return Path(out) / "scholar" / f"check-{i}.json"


def entry(w: dict, key="") -> dict:
    """A work in the form that cite.py writes."""
    kind = w.get("kind") or "misc"
    f = {"title": w["title"], "author": " and ".join(w["authors"]), "year": str(w.get("year") or "")}
    if w.get("venue"):
        f["booktitle" if kind in ("inproceedings", "incollection") else "institution" if kind == "techreport" else "school" if kind == "phdthesis" else "journal"] = w["venue"]
    f.update(volume=w.get("volume"), number=w.get("number"), pages=re.sub(r"(?<=\w)[-–](?=\w)", "--", w["pages"]) if w.get("pages") else "", publisher=w.get("publisher") if kind in ("book", "inproceedings", "incollection") else "", doi=w.get("doi"))
    if w.get("arxiv") and not w.get("doi"):
        f.update(eprint=w["arxiv"], archiveprefix="arXiv")
    return {"type": kind, "key": key, "fields": {k: v for k, v in f.items() if v}, "authors": w["authors"], "a": (w["authors"][0].split() or [""])[-1] if w["authors"] else "", "t": w["title"], "year": w.get("year"), "doi": w.get("doi") or "", "arxiv": w.get("arxiv") or ""}


def mended(d: dict) -> list[dict]:
    """The list with registered details where the work is certain, and as it was written everywhere else."""
    out = []
    for r in d["rows"]:
        sure = r.get("work") and r["state"] in ("good", "add", "bad", "off")
        out.append(entry(r["work"], r.get("key", "")) if sure else r)
    return out


# ---------- what the reader keeps and follows ----------
def state(out) -> dict:
    d = vault.load(Path(out) / "scholar.json", {})
    return {"kept": d.get("kept") or [], "follow": d.get("follow") or [], "mail": d.get("mail") or "", "weekly": d.get("weekly", True)}


def _save(out, d):
    vault.save(Path(out) / "scholar.json", d)


SHORT = ("title", "authors", "year", "venue", "doi", "arxiv", "volume", "number", "pages", "publisher", "kind", "cited", "pdf", "abstract", "bad", "key")


def keep(out, r: dict, on=True) -> dict:
    r = {k: v for k, v in r.items() if k in SHORT}
    if not isinstance(r.get("title"), str) or not isinstance(r.get("authors", []), list):
        raise ValueError("The request could not be read.")
    r.setdefault("authors", [])
    r["key"] = name(r)
    with LOCK:
        d = state(out)
        d["kept"] = [x for x in d["kept"] if x["key"] != r["key"]] + ([{**r, "on": dt.date.today().isoformat()}] if on else [])
        d["kept"] = d["kept"][-1000:]
        _save(out, d)
    return d


def follow(out, text: str, source="arxiv") -> dict:
    text = " ".join(str(text or "").split())[:120]
    if len(text) < 3 or source not in SOURCES:
        raise ValueError("Write the subject or the author you want to follow.")
    with LOCK:
        d = state(out)
        if any(f["say"].lower() == text.lower() and f["source"] == source for f in d["follow"]):
            return d
        if len(d["follow"]) >= 20:
            raise ValueError("Twenty subjects are followed already. Leave one first.")
        d["follow"].append({"id": secrets.token_hex(4), "say": text, "source": source, "seen": [], "new": [], "last": 0})
        _save(out, d)
    return d


def settings(out, change: dict) -> dict:
    with LOCK:
        d = state(out)
        m = change.get("mail")
        if isinstance(m, str):
            if m and not re.fullmatch(r"[^@\s<>&]{1,64}@[\w.-]{3,100}", m):
                raise ValueError("This is not an e-mail address.")
            d["mail"] = m
        if isinstance(change.get("weekly"), bool):
            d["weekly"] = change["weekly"]
        _save(out, d)
    MAIL["to"] = d["mail"]
    return d


def leave(out, i: str) -> dict:
    with LOCK:
        d = state(out)
        d["follow"] = [f for f in d["follow"] if f["id"] != i]
        _save(out, d)
    return d


def read(out, i: str) -> dict:
    """The new papers of a subject have been looked at."""
    with LOCK:
        d = state(out)
        for f in d["follow"]:
            if f["id"] == i:
                f["new"], f["news"] = [], 0
        _save(out, d)
    return d


def ask(out, every=7, only="") -> int:
    """Look again at the followed subjects whose turn it is. Returns how many papers are new."""
    n = 0
    for f in state(out)["follow"]:
        if (only and f["id"] != only) or (not only and time.time() - f["last"] < every * 86400):
            continue
        try:
            rows = look(out, f["source"], f["say"], since=dt.date.today().year - 1, newest=True, n=25)
        except (Away, LookupError, KeyError, TypeError):
            continue
        # sources give loosely related works too: every word of the subject has to be there
        w = [x for x in re.findall(r"\w{3,}", fold(f["say"]))]
        rows = [r for r in rows if all(x in fold(f"{r['title']} {r.get('abstract', '')} {' '.join(r['authors'])}") for x in w)]
        with LOCK:
            d = state(out)
            me = next((x for x in d["follow"] if x["id"] == f["id"]), None)
            if not me:
                continue
            seen = set(me["seen"])
            fresh = [{k: v for k, v in r.items() if k in SHORT} | {"key": name(r)} for r in rows if name(r) not in seen]
            first = not me["last"]              # the first time everything is new, which is no news
            me["seen"] = [*me["seen"], *(r["key"] for r in fresh)][-600:]
            me["new"] = (fresh[:5] if first else [*fresh, *me["new"]])[:40]
            me["news"] = 0 if first else me.get("news", 0) + len(fresh)
            me["last"] = int(time.time())
            _save(out, d)
            n += 0 if first else len(fresh)
    return n


# ---------- taking a PDF that is free ----------
def _far(url: str) -> bool:
    """A public address on the internet, never one of this computer or of the home network."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or not u.hostname or u.username or u.port not in (None, 443):
        return False
    try:
        return all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM))
    except ValueError:
        return False
    except OSError:                             # behind a proxy the names are looked up there
        return bool(urllib.request.getproxies().get("https")) and bool(re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", u.hostname)) and not u.hostname.endswith((".local", ".internal", ".lan", ".home"))


class _Same(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        if not _far(url):
            raise ValueError("The address of this PDF leads to a place that is not public.")
        return super().redirect_request(req, fp, code, msg, headers, url)


def take(out, r: dict, folder: Path, step=lambda *a: None) -> str:
    """The open PDF of a work, into the folder “Papers”. The library reads it there like any other file."""
    from .spells import fresh, safe
    url = str(r.get("pdf") or "")
    if not url:
        raise ValueError("No free PDF is known for this paper.")
    if not _far(url):
        raise ValueError("The PDF could not be reached. Open its page instead.")
    if not Path(folder).is_dir():
        raise ValueError("Your folder was not found, so the paper has no place to go.")
    who = (r.get("authors") or [""])[0].split()
    p = fresh(Path(folder) / "Papers", safe(" ".join(x for x in (who[-1] if who else "", str(r.get("year") or ""), r["title"][:90]) if x)) + ".pdf")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".part")
    try:
        with urllib.request.build_opener(_Same).open(urllib.request.Request(url, headers=AGENT), timeout=40) as f, open(tmp, "wb") as t:
            total, n = int(f.headers.get("Content-Length") or 0), 0
            while b := f.read(1 << 16):
                if not n and b"%PDF-" not in b[:1024]:
                    raise ValueError("The address gives a page and not a PDF. Open it in the browser.")
                n += len(b)
                if n > MOST:
                    raise ValueError("This PDF is larger than 120 MB. Take it with the browser.")
                t.write(b)
                step(n, max(total, n))
        if not n:
            raise ValueError("The PDF could not be reached. Open its page instead.")
        tmp.replace(p)
    except (OSError, http.client.HTTPException) as e:
        raise ValueError("The PDF could not be reached. Open its page instead.") from e
    finally:
        tmp.unlink(missing_ok=True)
    return p.name


# ---------- what several papers say, side by side ----------
CUE = {"question": r"\b(?:we (?:propose|present|introduce|study|investigate|address|aim|ask)|this (?:paper|work|study|article) (?:proposes?|presents?|introduces?|studies|investigates|addresses|aims)|our (?:goal|aim|objective)|nous (?:proposons|pr[eé]sentons|[eé]tudions)|cet article|ce travail)\b",
       "method": r"\b(?:our (?:method|approach|model|system|framework)|we (?:use|train|apply|develop|design|combine|fine-tune|implement)|is based on|consists? of|nous (?:utilisons|entra[iî]nons|appliquons))\b",
       "data": r"\b(?:datasets?|corpus|corpora|participants|samples|images|utterances|recordings|benchmark|jeux? de donn[eé]es)\b",
       "results": r"\b(?:achieves?d?|outperforms?|improves?d?|accuracy|f1[- ]?(?:scores?|=|of)|precision|recall|reaches|faster|higher than|better than|results show|we find|surpasse|atteint)\b",
       "limits": r"\b(?:limitations?|limited to|future work|does not|cannot|remains?|however|only (?:on|for|in)|limites?|travaux futurs)\b"}
FROM = {"question": ("introduction",), "method": ("method",), "data": ("data", "experiments", "method"), "results": ("results", "conclusion", "discussion", "experiments"), "limits": ("limitations", "discussion", "conclusion")}


def line(d) -> dict:
    """The sentences of a paper that answer the five questions of a reading table, with their pages. Sentences are copied, never written."""
    from .tasks import SECTIONS, flow
    rows, out = flow(d), {}
    for k, cue in CUE.items():
        best = []
        for n, s in enumerate(rows):
            t = s["s"]
            if not 40 < len(t) < 420 or not (t[0].isupper() or t[0] in "“\"" or "\u0600" < t[0] < "\u06ff") or s["sec"] and re.search(r"references|bibliograph|acknowledg|appendix", s["sec"], re.I):
                continue
            v = 2.2 * bool(re.search(cue, t, re.I)) - .4 * (t.count("(") > 3) + 1.2 * any(SECTIONS[x].search(s["sec"]) for x in FROM[k]) + .5 * (s["sec"] == "Abstract" and k != "limits")
            if k == "results":
                v += .9 * bool(re.search(r"\d(?:[.,]\d+)?\s?%|\b0\.\d{2,}|\d+(?:\.\d+)?x\b", t))
            if k == "data":
                v += .5 * bool(re.search(r"\b\d[\d,. ]{2,}", t))
            if k == "limits" and not re.search(r"limitation|limited to|future work|cannot|limites|travaux futurs", t, re.I):
                v -= 1.2
            if k == "limits" and n < .5 * len(rows) and not any(SECTIONS[x].search(s["sec"]) for x in FROM[k]):
                v -= 1.5                        # at the beginning a paper speaks of the limits of others
            if v >= 2.2:
                best.append((v - n / (len(rows) * 8 + 1), n, s))
        if k == "question" and not best:        # then what the paper says first about itself
            best = [(0, n, s) for n, s in enumerate(rows[:60]) if 40 < len(s["s"]) < 420 and re.search(r"\b(?:is an?|provides?|offers?|implements?|describes?|est une?|fournit)\b", s["s"])][:1]
        best = sorted(best, key=lambda b: -b[0])[:2 if k != "question" else 1]
        out[k] = [{"s": s["s"], "p": s["p"]} for _, _, s in sorted(best, key=lambda b: b[1])]
    return out


def lines(out, i: str, m: dict) -> dict | None:
    """The row of one paper, when it was read before and its file is still the same."""
    try:
        got = json.loads((Path(out) / "scholar" / "lines" / f"{i}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return got if got.get("of") == [m.get("stored"), 3] else None


def read_all(out, ids: list[str], step) -> str:
    from .spells import Room
    from .tray import _doc
    room, n = Room(out), 0
    for k, i in enumerate(ids):
        step(k, len(ids), room.of[i]["title"][:90])
        if lines(out, i, room.of[i]):
            continue
        try:
            got = line(_doc(Path(out), {"book": i}, Path(out) / "quick", lambda *a: None)[0])
        except Exception as e:                  # one file that cannot be read does not stop the others
            print(f"No row for {i}: {type(e).__name__}: {e}", flush=True)
            got = {}
        f = Path(out) / "scholar" / "lines" / f"{i}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        vault._write(f, json.dumps({"of": [room.of[i].get("stored"), 3], "line": got}, ensure_ascii=False))
        n += 1
    return f"{n} papers read."
