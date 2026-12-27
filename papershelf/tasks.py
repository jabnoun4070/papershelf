"""What the quick panel can do with a file: extract, analyse, annotate, summarise, compare, and simple work on PDFs.

Everything is worked out from the file itself. A sentence of a summary is a sentence of the text, with its page.
"""
from __future__ import annotations

import difflib
import io
import json
import re
import zipfile
from collections import Counter
from html import escape
from pathlib import Path

from . import cite, maths, write
from .metadata import STOP, fold
from .parts import LISTED, Doc, plain, run
from .search import stem, words
from .spells import safe

INTRO = re.compile(r"^\W*(?:\d+\.?|[IVX]+\.?)?\s*(introduction|background and introduction|مقدمة|تمهيد)\b", re.I)
SECTIONS = {
    "introduction": INTRO,
    "related work": re.compile(r"related works?|literature review|state of the art|previous work|background|[eé]tat de l.art|travaux (?:connexes|ant[eé]rieurs)|الدراسات السابقة", re.I),
    "method": re.compile(r"\b(methods?|methodology|materials and methods|approach|proposed|model|architecture|framework|m[eé]thodes?|m[eé]thodologie|approche)\b|المنهج|الطريقة", re.I),
    "data": re.compile(r"\b(data|datasets?|corpus|corpora|participants|donn[eé]es)\b|البيانات|المدونة", re.I),
    "experiments": re.compile(r"\b(experiments?|experimental (?:setup|settings?)|evaluation|implementation|exp[eé]riences?|exp[eé]rimentations?|[eé]valuation)\b|التجارب", re.I),
    "results": re.compile(r"\b(results?|findings|r[eé]sultats?)\b|النتائج", re.I),
    "discussion": re.compile(r"\bdiscussions?\b|المناقشة", re.I),
    "limitations": re.compile(r"\b(limitations?|limites|threats to validity)\b|حدود", re.I),
    "conclusion": re.compile(r"\b(conclusions?|concluding|summary and|perspectives|future work)\b|خاتمة|الخلاصة", re.I)}


# ---------------------------------------------------------------- looking at a text

ABBR = re.compile(r"\b(Mr|Mrs|Ms|Mme|M|Dr|Pr|Prof|Figs?|Eqs?|Tab|Sec|Ref|al|cf|vs|No|St|etc|approx|resp|e\.g|i\.e|p|pp|vol|art)\.\s", re.I)


def cut(t: str) -> list[str]:
    """The sentences of a paragraph."""
    t = ABBR.sub(lambda m: m[0].rstrip()[:-1] + ".\u00a0", t)
    return [s.replace("\u00a0", " ").strip() for s in re.split(r"(?<=[.!?؟])[”»\"')\]]?\s+(?=[A-ZÀ-Þ«“\"(\[0-9\u0621-\u064a])", t) if s.strip()]


def flow(d: Doc) -> list[dict]:
    """Every sentence with its section and page."""
    out, sec = [], ""
    for s in cut(d.abstract):
        out.append({"s": s, "sec": "Abstract", "p": 1 if d.pages else None})
    for p in d.parts:
        if p["k"] == "head":
            sec = plain(p["runs"])
        elif p["k"] in ("par", "item", "quote"):
            out += [{"s": s, "sec": sec, "p": p.get("page")} for s in cut(plain(p["runs"]))]
    return out


def syllables(w: str, lang: str) -> int:
    n = len(re.findall(r"[aeiouyàâäéèêëîïôöùûüœæ]+", w.lower()))
    return max(1, n - (lang in ("en", "fr") and len(w) > 3 and w.lower().endswith("e") and not w.lower().endswith("le") and n > 1))


def ease(sentences: list[str], lang: str) -> float | None:
    """Flesch reading ease, 0 to 100, with the weights of Kandel and Moles for French. Other languages have no trusted weights here."""
    if lang not in ("en", "fr") or len(sentences) < 5:
        return None
    w = [x for s in sentences for x in re.findall(r"[^\W\d_]+", s)]
    if len(w) < 100:
        return None
    a, b = len(w) / len(sentences), sum(syllables(x, lang) for x in w) / len(w)
    return round(max(0, min(100, 206.835 - 1.015 * a - 84.6 * b if lang == "en" else 207 - 1.015 * a - 73.6 * b)), 1)


NUMBER = re.compile(r"(?<![\w.,/:-])[-−+]?\d+(?:[ ,\u202f]\d{3})*(?:[.,]\d+)?(?:\s?%)?(?![\w/]|[.,]\d)")
CITED = re.compile(r"\[(\d{1,3}(?:\s*[,;–—-]\s*\d{1,3})*)\]")


def _numbers(t: str) -> list[str]:
    return [re.sub(r"[\s\u202f]", "", m).replace("−", "-").lstrip("+") for m in NUMBER.findall(CITED.sub(" ", t))]


def cited(d: Doc) -> dict:
    """The numbers in square brackets, and what they say about the reference list."""
    where: dict = {}
    for p in d.parts:
        t = plain(p["runs"]) if "runs" in p else p.get("caption") or ""
        for m in CITED.finditer(t):
            for part in re.split(r"[,;]", m[1]):
                a = [int(x) for x in re.findall(r"\d+", part)]
                for n in range(a[0], a[1] + 1) if len(a) == 2 and a[0] < a[1] < a[0] + 60 else a:
                    where.setdefault(str(n), []).append((p.get("page"), t[max(0, m.start() - 160):m.end() + 60]))
    have = [r["n"] for r in d.refs if r.get("n")]
    numbered = len(have) == len(d.refs) and all(n.isdigit() for n in have) and len(where) >= max(2, .25 * len(have))
    return {"numbered": numbered, "of": where, "never": [n for n in have if n not in where] if numbered else [], "unknown": [n for n in where if n not in have] if numbered else []}


def analyse(d: Doc) -> dict:
    """Counts, balance of the sections, and a list of things worth a look. Nothing here is an opinion."""
    ss = flow(d)
    text = d.prose()
    w = re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", text)
    v: dict = {"title": d.title, "authors": d.authors, "year": d.year, "kind": d.kind, "subject": d.subject, "language": d.lang, "file": d.what, "pages": d.pages or None, "words": len(w), "characters": len(text), "sentences": len(ss), "paragraphs": len(d.of("par")),
               "different words": len({x.lower() for x in w}), "minutes to read": max(1, round(len(w) / 220)) if w else 0, "tables": len(d.of("table")), "figures": len(d.of("figure")), "equations": len(d.of("eq")), "formulas in the text": sum(bool(r.get("math")) for p in d.parts for r in p.get("runs", [])),
               "programs": len(d.of("code")), "references": len(d.refs), "links": len({r["href"] for p in d.parts for r in p.get("runs", []) if r.get("href")} | set(getattr(d, "links", [])))}
    long = sorted((len(s["s"].split()) for s in ss), reverse=True)
    v["words in a sentence"] = round(sum(long) / len(long), 1) if long else 0
    v["reading ease"] = ease([s["s"] for s in ss], d.lang)
    secs, cur = [], None
    base = write.least(d)
    for p in d.parts:
        if p["k"] == "head" and p["level"] == base:
            cur = {"title": plain(p["runs"]), "page": p.get("page"), "words": 0, "tables": 0, "figures": 0, "equations": 0}
            secs.append(cur)
        elif cur:
            cur["words"] += len(re.findall(r"[^\W\d_]+", plain(p["runs"]))) if "runs" in p else 0
            for k, n in (("table", "tables"), ("figure", "figures"), ("eq", "equations")):
                cur[n] += p["k"] == k
    v["sections"] = secs
    terms = Counter()
    for k, n in d.counts.items():
        if fold(k) not in STOP and len(k) > 2 and not k.isdigit() and not all(fold(x) in STOP for x in k.split()):
            terms[k] = n * (2.2 if " " in k else 1)
    top: list = []
    for k, _ in terms.most_common(60):
        if not any(k in t.split() or t in k.split() for t in top):
            top.append(k)
    v["main words"] = dict(sorted(((k, d.counts[k]) for k in top[:12]), key=lambda x: -x[1]))
    years = Counter(r["year"] for r in d.refs if r.get("year"))
    if years:
        now = d.year if d.year and d.year >= max(years) - 1 else max(years)
        v["years of the references"] = dict(sorted(years.items()))
        v["references of the last five years"] = round(100 * sum(n for y, n in years.items() if y > now - 5) / sum(years.values()))
    look: list = []
    say = lambda t, *where: look.append({"say": t, **({"where": [x for x in where if x]} if any(where) else {})})
    c = cited(d)
    if c["never"]:
        say(f"{len(c['never'])} reference{'s are' if len(c['never']) > 1 else ' is'} never cited in the text: {', '.join('[' + n + ']' for n in c['never'][:12])}{' …' if len(c['never']) > 12 else ''}")
    if c["unknown"]:
        say(f"Cited, but not in the list: {', '.join('[' + n + ']' for n in c['unknown'][:12])}")
    body = " ".join(plain(p["runs"]) for p in d.parts if "runs" in p) + " " + d.abstract
    for k, name in (("figure", r"(?:fig(?:ure)?s?\.?|الشكل)"), ("table", r"(?:tab(?:le|leau)?x?s?\.?|الجدول)")):
        mentioned = set()
        for m in re.finditer(name + r"\s*((?:\d+(?:\.\d+)*[a-z]?)(?:\s*(?:,|and|et|&|to|à|[–-]|و)\s*\d+(?:\.\d+)*[a-z]?)*)", body, re.I):
            n = re.findall(r"\d+(?:\.\d+)*", m[1])
            mentioned |= set(n)
            if re.search(r"\d\s*(?:to|à|[–-])\s*\d", m[1]) and len(n) == 2 and n[0].isdigit() and n[1].isdigit():
                mentioned |= set(map(str, range(int(n[0]), int(n[1]))))
        lone = [p["num"] for p in d.of(k) if p.get("num") and p["num"] not in mentioned]
        if lone and mentioned:
            say(f"{'Figure' if k == 'figure' else 'Table'}{'s' if len(lone) > 1 else ''} never mentioned in the text: {', '.join(lone[:12])}")
    if d.abstract and len(text) > 3000:
        rest = set(_numbers(" ".join([body.replace(d.abstract, ""), *(x for p in d.of("table") for r in p["rows"] for x in r), *(p.get("caption") or "" for p in d.parts), *(p.get("seen") or "" for p in d.parts)])))
        bare = {x.rstrip("%") for x in rest}
        odd = [n for n in dict.fromkeys(_numbers(d.abstract)) if n.rstrip("%") not in bare and len(n.strip("%-")) > 1 and not re.fullmatch(r"(?:19|20)\d\d", n)]
        if odd:
            say("Numbers of the abstract that were not found again in the text or its tables: " + ", ".join(odd[:8]))
    short: dict = {}
    for m in re.finditer(r"\(([A-Z][A-Za-z]*[A-Z][A-Za-z0-9-]*|[A-Z]{2,}s?)\)", body):
        short.setdefault(m[1].rstrip("s"), m.start())
    used = Counter(re.findall(r"\b[A-Z]{3,6}\b", body))
    bare = [a for a, n in used.most_common(40) if n >= 4 and a not in short and not re.search(rf"\b{a}\s*[(（:]", body) and a not in {"III", "PDF", "URL", "DOI", "GPU", "CPU", "USA", "HTML", "JSON", "ISBN", "ISSN", "HTTP", "XML", "SQL", "RAM", "API"}]
    if bare and d.kind == "Research paper":
        say("Short forms used often and never written out: " + ", ".join(bare[:8]))
    huge = [s for s in ss if len(s["s"].split()) > 55 and s["s"].count("=") < 3]
    if huge:
        say(f"{len(huge)} sentence{'s have' if len(huge) > 1 else ' has'} more than 55 words. The longest starts with “{' '.join(max(huge, key=lambda s: len(s['s']))['s'].split()[:9])} …”", max(huge, key=lambda s: len(s["s"]))["p"])
    twice = [k for k, n in Counter(re.sub(r"\W+", " ", s["s"].lower()).strip() for s in ss if len(s["s"].split()) > 9).items() if n > 1]
    if twice:
        say(f"{len(twice)} sentence{'s appear' if len(twice) > 1 else ' appears'} twice, for example “{twice[0][:90]} …”")
    dbl = [m[0] for m in re.finditer(r"\b(\w{2,}) \1\b", text) if m[1].lower() not in ("that", "had", "nous", "vous", "very") and not m[1].isdigit()]
    if dbl:
        say("The same word written twice in a row: " + ", ".join(f"“{x}”" for x in list(dict.fromkeys(dbl))[:6]))
    if d.kind == "Research paper":
        heads = " | ".join(plain(p["runs"]) for p in d.of("head"))
        if not SECTIONS["limitations"].search(heads) and not re.search(r"\blimitations?\b", body, re.I):
            say("The text never speaks of its limitations.")
        if not d.keywords:
            say("There are no keywords.")
    for p in d.of("table"):
        empty = sum(not x.strip() for r in p["rows"][p.get("head", 1):] for x in r)
        if empty and not p.get("spans") and len(p["rows"]) > 2:
            say(f"{('Table ' + p['num']) if p.get('num') else 'A table'} has {empty} empty cell{'s' if empty > 1 else ''}", p.get("page"))
    if d.refs:
        same = Counter(re.sub(r"\W+", "", (r.get("t") or "").lower()) for r in d.refs)
        dup = [r["t"] for r in d.refs if r.get("t") and len(r["t"]) > 15 and same[re.sub(r"\W+", "", r["t"].lower())] > 1]
        if dup:
            say(f"This work is in the reference list twice: “{dup[0][:100]}”")
        bare_ = [r["n"] or "?" for r in d.refs if not r.get("year")]
        if bare_ and len(bare_) < .5 * len(d.refs):
            say(f"No year was found in reference{'s' if len(bare_) > 1 else ''} {', '.join(bare_[:10])}")
    v["to check"] = look
    return {k: x for k, x in v.items() if x not in (None, "", [], {})}


def ease_says(v: float) -> str:
    return "very hard" if v < 10 else "hard, for specialists" if v < 30 else "for students" if v < 50 else "fairly hard" if v < 60 else "plain" if v < 70 else "easy"


def report(d: Doc, v: dict) -> Doc:
    """The analysis as a document, so it can be written in any format."""
    r = Doc(f"About: {d.title}", lang="en", kind="Document", name=d.name)
    P = lambda t: r.add("par", runs=[run(t)])
    H = lambda t: r.add("head", level=1, runs=[run(t)])
    T = lambda rows, cap="", head=1: r.add("table", rows=[[str(x) for x in a] for a in rows], head=head, spans=[], caption=cap, num="", name="Table")
    first = [("File", d.name), ("Written by", ", ".join(d.authors)), ("Year", v.get("year")), ("Kind", v.get("kind")), ("Field", v.get("subject")), ("Language", {"en": "English", "fr": "French", "ar": "Arabic", "es": "Spanish", "de": "German", "it": "Italian"}.get(d.lang, d.lang))]
    T([[a, b] for a, b in first if b], head=0)
    H("In numbers")
    T([[k.capitalize(), f"{v[k]:,}" if isinstance(v[k], int) else v[k]] for k in ("pages", "words", "different words", "sentences", "paragraphs", "words in a sentence", "minutes to read", "tables", "figures", "equations", "formulas in the text", "programs", "references", "links") if v.get(k)], head=0)
    if v.get("reading ease") is not None:
        P(f"Reading ease: {v['reading ease']} of 100, {ease_says(v['reading ease'])}.")
    if v.get("to check"):
        H("Worth a look")
        for x in v["to check"]:
            r.add("item", runs=[run(x["say"] + (f" (page {x['where'][0]})" if x.get("where") else "") + ("" if x["say"].endswith((".", "”", "…")) else "."))], ordered=False, mark="•", depth=0)
    if v.get("sections"):
        H("Sections")
        n = sum(s["words"] for s in v["sections"]) or 1
        T([["Section", "Words", "Share", "Tables", "Figures", "Equations"]] + [[s["title"], f"{s['words']:,}", f"{100 * s['words'] / n:.0f}%", s["tables"], s["figures"], s["equations"]] for s in v["sections"]])
    if v.get("main words"):
        H("Main words")
        T([["Word", "Times"]] + [[k, n] for k, n in v["main words"].items()])
    if v.get("years of the references"):
        H("References by year")
        ys = v["years of the references"]
        P(f"{v['references of the last five years']}% are from the last five years. The oldest is from {min(ys)}, the newest from {max(ys)}.")
        T([["Year", "References"]] + [[y, n] for y, n in ys.items()])
    return r


# ---------------------------------------------------------------- summary

CUES = {"aim": r"\b(?:we (?:propose|present|introduce|study|investigate|address|ask|develop|aim)|this (?:paper|work|article|study|thesis|report) (?:proposes?|presents?|introduces?|studies|investigates?|aims?|addresses|describes|examines)|the (?:aim|goal|objective|purpose) (?:of|is)|nous (?:proposons|pr[eé]sentons|[eé]tudions|introduisons)|(?:cet article|ce travail|ce document|cette [eé]tude) (?:propose|pr[eé]sente|[eé]tudie|vise)|l.objectif)\b|يهدف|نقترح|تقدم هذه|تتناول",
        "how": r"\b(?:we (?:use|train|apply|collect|combine|build|compare|evaluate|measure|design|implement|analy[sz]e)|our (?:method|approach|model|framework|system)|is based on|consists? of|using a|nous (?:utilisons|appliquons|comparons|avons (?:utilis[eé]|collect[eé]))|notre (?:m[eé]thode|approche|mod[eè]le))\b|نستخدم|تعتمد",
        "found": r"\b(?:results? (?:show|indicate|suggest|demonstrate|reveal)|we (?:find|found|show|observe|achieve|obtain|demonstrate)|outperforms?|improves?|achieves?|reduces?|increases? by|r[eé]sultats? (?:montrent|indiquent|sugg[eè]rent)|am[eé]liore|atteint)\b|أظهرت|تبين النتائج|حقق",
        "limits": r"\b(?:limitations?|however,? (?:our|the|this)|we (?:did|do) not|not (?:able|sufficient)|future work|remains? (?:open|unclear|to be)|further (?:research|work|studies)|cannot|limites?|perspectives?|travaux futurs)\b|مستقبلا|لم نتمكن"}
NAMES = {"en": {"aim": "What it is about", "how": "How it was done", "found": "What was found", "limits": "Limits and what is left", "rest": "In its main sentences"},
         "fr": {"aim": "De quoi il s’agit", "how": "Comment", "found": "Ce qui a été trouvé", "limits": "Limites et suites", "rest": "Les phrases principales"},
         "ar": {"aim": "الموضوع", "how": "الطريقة", "found": "النتائج", "limits": "الحدود وما بقي", "rest": "الجمل الرئيسية"}}


def weigh(d: Doc) -> list[dict]:
    """Every sentence with its weight: common words of the text, words of the title, place and cue words."""
    ss = [s for s in flow(d) if 7 <= len(s["s"].split()) <= 60 and sum(c.isalpha() for c in s["s"]) > .6 * len(s["s"]) and not re.search(r"[{};]|https?:|@|\bdoi\b", s["s"])]
    bags = [{stem(w) for w in words(s["s"]) if w not in STOP and len(w) > 2} for s in ss]
    df = Counter(w for b in bags for w in b)
    title = {stem(w) for w in words(d.title) if w not in STOP}
    for i, (s, b) in enumerate(zip(ss, bags)):
        s["bag"], s["i"] = b, i
        s["v"] = sum(min(df[w], 12) for w in b) / (len(b) + 6) + 1.6 * len(b & title) + (1.5 if s["sec"] == "Abstract" or SECTIONS["conclusion"].search(s["sec"]) else 0) + (1 if i < 5 else 0)
        s["cue"] = next((k for k, p in CUES.items() if re.search(p, s["s"], re.I)), "")
        s["sec_"] = next((k for k, p in SECTIONS.items() if p.search(s["sec"])), "")
    return ss


def pick(ss: list, n: int, have=()) -> list:
    out: list = []
    for s in sorted(ss, key=lambda s: -s["v"]):
        if len(out) >= n:
            break
        if all(len(s["bag"] & o["bag"]) < .5 * min(len(s["bag"]) or 1, len(o["bag"]) or 1) for o in [*out, *have]):
            out.append(s)
    return sorted(out, key=lambda s: s["i"])


def summary(d: Doc, size="middle") -> Doc:
    """The sentences that carry the text, each one as it is written and with its page."""
    n = {"short": 5, "middle": 10, "long": 22}.get(size, 10)
    ss = weigh(d)
    N = NAMES.get(d.lang, NAMES["en"])
    r = Doc(d.title, authors=d.authors, year=d.year, lang=d.lang, kind="Document", name=d.name, doi=d.doi)
    if not ss:
        raise ValueError("There is no running text to summarise in this file.")
    line = lambda s: r.add("item", runs=[run(s["s"])] + ([run(f" (p. {s['p']})", i=1)] if s["p"] else []), ordered=False, mark="•", depth=0)
    H = lambda t: r.add("head", level=1, runs=[run(t)])
    have: list = []
    if d.kind == "Research paper" or sum(bool(s["cue"]) for s in ss) >= 4 and d.abstract:
        near = {"aim": ("introduction", ""), "how": ("method", "experiments", "data"), "found": ("results", "discussion", "conclusion"), "limits": ("limitations", "conclusion", "discussion")}
        each = {"short": (1, 1, 2, 1), "middle": (2, 3, 3, 2), "long": (4, 6, 8, 4)}[size if size in ("short", "long") else "middle"]
        for (k, secs), m in zip(near.items(), each):
            pool = [dict(s, v=s["v"] + 4 * (s["sec"] == "Abstract") + 3 * (s["sec_"] in secs)) for s in ss if s["cue"] == k]
            got = pick(pool, m, have)
            if got:
                H(N[k])
                for s in got:
                    line(s)
                have += got
    else:
        base = write.least(d)
        heads = [plain(p["runs"]) for p in d.of("head") if p["level"] == base]
        if size == "long" and 2 < len(heads) < 25:
            group, now = {}, ""
            for p in d.parts:
                if p["k"] == "head":
                    now = plain(p["runs"]) if p["level"] == base else now
                    group[plain(p["runs"])] = now
            for h in heads:
                got = pick([s for s in ss if group.get(s["sec"]) == h], 3, have)
                if got:
                    H(h)
                    for s in got:
                        line(s)
                    have += got
        else:
            for s in pick(ss, n):
                line(s)
    return r


# ---------------------------------------------------------------- JSON with chosen fields

FIELDS = ["title", "authors", "year", "doi", "arxiv", "kind", "subject", "language", "keywords", "abstract", "introduction", "method", "data", "results", "discussion", "limitations", "conclusion", "sections", "paragraphs", "sentences", "tables", "figures", "equations", "code", "references", "citations", "links", "numbers"]


def annotate(d: Doc, fields: list, own=(), places=False, pictures=False) -> dict:
    """The file as JSON with the wanted fields. own: names the reader wrote; the best sentences for each are given with their page."""
    at = (lambda p: {**({"page": p["page"]} if p.get("page") else {}), **({"box": p["box"]} if p.get("box") else {})}) if places else (lambda p: {"page": p["page"]} if p.get("page") else {})
    v: dict = {"file": d.name}
    base = write.least(d)

    def section(name):
        out, on, lv = [], False, 0
        for p in d.parts:
            if p["k"] == "head":
                if on and p["level"] <= lv:
                    on = False
                if not on and p["level"] <= base + 1 and SECTIONS[name].search(plain(p["runs"])):
                    on, lv = True, p["level"]
                    continue
            if on and "runs" in p:
                out.append(plain(p["runs"]))
        return "\n".join(out)

    def tree():
        top: list = []
        path = [(0, top)]
        for p in d.parts:
            if p["k"] == "head":
                n = {"title": plain(p["runs"]), "level": p["level"] - base + 1, **at(p), "text": "", "sections": []}
                while path[-1][0] >= p["level"]:
                    path.pop()
                path[-1][1].append(n)
                path.append((p["level"], n["sections"]))
                now = n
            elif "runs" in p and top:
                now["text"] += ("\n" if now["text"] else "") + plain(p["runs"])
        return top
    pic = (lambda n: {"image": write.whole_json(Doc(images=d.images, parts=[{"k": "figure", "image": n}]))["images"][n]}) if pictures else (lambda n: {})
    make = {
        "title": lambda: d.title, "authors": lambda: d.authors, "year": lambda: d.year, "doi": lambda: d.doi, "arxiv": lambda: d.arxiv, "kind": lambda: d.kind, "subject": lambda: d.subject, "language": lambda: d.lang, "keywords": lambda: d.keywords, "abstract": lambda: d.abstract,
        **{k: (lambda k=k: section(k)) for k in ("introduction", "method", "data", "results", "discussion", "limitations", "conclusion")},
        "sections": tree, "paragraphs": lambda: [{"text": plain(p["runs"]), **at(p)} for p in d.of("par", "item", "quote")],
        "sentences": lambda: [{"text": s["s"], "section": s["sec"], **({"page": s["p"]} if s["p"] else {})} for s in flow(d)],
        "tables": lambda: [{"number": p.get("num") or None, "caption": p.get("caption") or "", "header_rows": p.get("head", 1), "rows": p["rows"], **({"merged": p["spans"]} if p.get("spans") else {}), **at(p)} for p in d.of("table")],
        "figures": lambda: [{"number": p.get("num") or None, "caption": p.get("caption") or "", **at(p), **pic(p["image"])} for p in d.of("figure")],
        "equations": lambda: [{"number": p.get("num") or None, "latex": p["latex"] or None, "text": p["text"], **at(p), **(pic(p["image"]) if p.get("image") else {})} for p in d.of("eq")],
        "code": lambda: [{"language": p.get("lang") or None, "text": p["text"], **at(p)} for p in d.of("code")],
        "references": lambda: [{k: x for k, x in (("number", r.get("n")), ("title", r.get("t")), ("authors", cite.authors(r)), ("year", r.get("year")), ("doi", r.get("doi")), ("arxiv", r.get("arxiv")), ("text", r["x"])) if x} for r in d.refs],
        "citations": lambda: [{"reference": n, "times": len(w), "where": [{"text": t.strip(), **({"page": p} if p else {})} for p, t in w[:6]]} for n, w in cited(d)["of"].items()],
        "links": lambda: list(dict.fromkeys([r["href"] for p in d.parts for r in p.get("runs", []) if r.get("href")] + list(getattr(d, "links", [])))),
        "numbers": lambda: [{"value": n, "sentence": s["s"], **({"page": s["p"]} if s["p"] else {})} for s in flow(d) for n in _numbers(s["s"])][:2000]}
    for k in FIELDS:
        if k in fields:
            v[k] = make[k]()
    if own:
        ss = flow(d)
        bags = [{stem(w) for w in words(s["s"])} for s in ss]
        df = Counter(w for b in bags for w in b)
        for name in own:
            ask = {stem(w) for w in words(name) if w not in STOP}
            hit = sorted((i for i, b in enumerate(bags) if ask & b), key=lambda i: (-sum(1 / (1 + df[w]) ** .5 for w in ask & bags[i]) * len(ask & bags[i]), i))[:3]
            v.setdefault("own", {})[name] = [{"text": ss[i]["s"], "section": ss[i]["sec"], **({"page": ss[i]["p"]} if ss[i]["p"] else {}), "words_found": f"{len(ask & bags[i])} of {len(ask)}"} for i in hit]
    return v


# ---------------------------------------------------------------- taking things out

def _free(folder: Path, name: str) -> Path:
    p, n = folder / name, 2
    while p.exists():
        p, n = folder / f"{Path(name).stem} ({n}){Path(name).suffix}", n + 1
    return p


def extract(d: Doc, what: list, tables: list, refs: list, folder: Path, source: Path | None = None) -> tuple[list, list]:
    """Files with the wanted things. Returns them, and what was not there."""
    made, none = [], []

    def put(name, data):
        p = _free(folder, name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data) if isinstance(data, bytes) else p.write_text(data, encoding="utf-8", newline="")
        made.append(p)
    if "tables" in what:
        ts = d.of("table")
        if not ts:
            none.append("tables")
        for to in tables or ["xlsx"]:
            if not ts:
                break
            if to == "xlsx":
                p = _free(folder, "tables.xlsx")
                write.xlsx(d, p)
                made.append(p)
            elif to == "docx":
                p = _free(folder, "tables.docx")
                write.docx(Doc(f"Tables of {d.title}", lang=d.lang, parts=ts), p)
                made.append(p)
            elif to == "json":
                put("tables.json", json.dumps([{"number": t.get("num") or None, "caption": t.get("caption"), "page": t.get("page"), "header_rows": t.get("head", 1), "rows": t["rows"], "merged": t.get("spans") or []} for t in ts], ensure_ascii=False, indent=1))
            else:
                for i, t in enumerate(ts, 1):
                    n = write.table_name(t, i)
                    if to == "csv":
                        put(f"tables/{n}.csv", ("\ufeff" + write.table_csv(t)).encode())
                    elif to == "tex":
                        put(f"tables/{n}.tex", "% \\usepackage{booktabs,multirow,graphicx}\n" + write.tex_table(t, rtl=d.lang == "ar"))
                    elif to == "md":
                        put(f"tables/{n}.md", (f"**{write.label(d, t)}**\n\n" if write.label(d, t) else "") + write.md_table(t) + "\n")
                    elif to == "html":
                        put(f"tables/{n}.html", f"<!doctype html><meta charset=utf-8><style>{write.CSS}</style><main>{write.html_table(t)}</main>")
                    elif to == "png":
                        if t.get("image"):
                            put(f"tables/{n}.png", d.images[t["image"]])
                        elif "png" not in none:
                            none.append("png")
    if "figures" in what:
        fs = d.of("figure")
        for i, f in enumerate(fs, 1):
            put(f"figures/{safe(f'figure {i:02d}' + (' ' + f['caption'] if f.get('caption') else ''), 60)}.{f['image'].rsplit('.', 1)[1]}", d.images[f["image"]])
        if fs:
            put("figures/captions.txt", "\n".join(f"{i:02d}  {write.label(d, f) or '-'}" + (f"  (page {f['page']})" if f.get("page") else "") for i, f in enumerate(fs, 1)) + "\n")
        else:
            none.append("figures")
    if "pictures" in what:
        n = 0
        if d.pdf:
            import pikepdf
            seen = set()
            with pikepdf.open(d.pdf) as pdf:
                for k, page in enumerate(pdf.pages, 1):
                    for raw in page.images.values():
                        if raw.objgen in seen or int(raw.get("/Width", 0)) * int(raw.get("/Height", 0)) < 4000 or raw.get("/ImageMask"):
                            continue
                        seen.add(raw.objgen)
                        b = io.BytesIO()
                        try:
                            end = pikepdf.PdfImage(raw).extract_to(stream=b)
                        except Exception:       # a rare way of storing colours
                            continue
                        n += 1
                        put(f"pictures/page {k} picture {n}{end}", b.getvalue())
        else:
            for name in d.images:
                n += 1
                put(f"pictures/{name}", d.images[name])
        if not n:
            none.append("pictures")
    if "equations" in what:
        es = d.of("eq")
        if es:
            rows = ["% Equations that were only found as a picture are in the same folder.", ""]
            for i, e in enumerate(es, 1):
                head = f"% {i}" + (f", number ({e['num']})" if e.get("num") else "") + (f", page {e['page']}" if e.get("page") else "")
                rows += [head, f"\\[{e['latex']}\\]" if e["latex"] else f"% picture: equation {i:03d}.png    letters: {re.sub(r'[^ -~]', '?', e['text'])[:160]}", ""]
                if e.get("image"):
                    put(f"equations/equation {i:03d}.png", d.images[e["image"]])
            put("equations/equations.tex", "\n".join(rows))
        else:
            none.append("equations")
    if "references" in what:
        if d.refs:
            for to in refs or ["bib"]:
                put({"bib": "references.bib", "ris": "references.ris", "json": "references.json", "txt": "references.txt"}[to],
                    cite.bibtex(d.refs) if to == "bib" else cite.ris(d.refs) if to == "ris" else json.dumps(cite.csl(d.refs), ensure_ascii=False, indent=1) if to == "json" else "\n".join(f"[{r['n']}] {r['x']}" for r in d.refs) + "\n")
        else:
            none.append("references")
    if "text" in what:
        p = _free(folder, "text.txt")
        write.txt(d, p)
        made.append(p)
    if "code" in what:
        cs = [c for c in d.of("code") if not c.get("out")]
        ends = {"python": "py", "javascript": "js", "java": "java", "c": "c", "cpp": "cpp", "c++": "cpp", "bash": "sh", "sql": "sql", "json": "json", "html": "html", "r": "r", "matlab": "m"}
        for i, c in enumerate(cs, 1):
            put(f"code/program {i:02d}.{ends.get((c.get('lang') or '').lower(), 'txt')}", c["text"] + "\n")
        if not cs:
            none.append("code")
    if "links" in what:
        ls = annotate(d, ["links"])["links"]
        put("links.txt", "\n".join(ls) + "\n") if ls else none.append("links")
    if "outline" in what:
        hs = d.of("head")
        put("outline.txt", "\n".join("    " * (h["level"] - write.least(d)) + plain(h["runs"]) + (f"  ....  {h['page']}" if h.get("page") else "") for h in hs) + "\n") if hs else none.append("outline")
    if "pages" in what:
        if d.pdf:
            import pypdfium2 as pdfium
            with pdfium.PdfDocument(str(d.pdf)) as pdf:
                for i in range(len(pdf)):
                    b = io.BytesIO()
                    pdf[i].render(scale=200 / 72).to_pil().convert("RGB").save(b, "PNG")
                    put(f"pages/page {i + 1:03d}.png", b.getvalue())
        else:
            none.append("pages")
    return made, none


# ---------------------------------------------------------------- two versions of a text

def compare(a: Doc, b: Doc, target: Path) -> dict:
    """What changed from a to b, word by word. Paragraphs that moved or were rewritten are matched first."""
    blocks = lambda d: [("p", d.title), *([("p", d.abstract)] if d.abstract else [])] + [("h" if p["k"] == "head" else "p", (p["mark"] + " " if p["k"] == "item" and p.get("ordered") else "") + plain(p["runs"])) for p in d.parts if "runs" in p] + [("t", " | ".join(r)) for p in d.of("table") for r in p["rows"]] + [("p", maths.said(p["latex"]) or p["text"]) for p in d.of("eq")] + [("r", r["x"]) for r in d.refs]
    A, B = blocks(a), blocks(b)
    key = lambda t: re.sub(r"\W+", " ", t.lower()).strip()
    out, n = [], Counter()
    m = difflib.SequenceMatcher(None, [key(t) or t for _, t in A], [key(t) or t for _, t in B], autojunk=False)
    cls = lambda k: {"h": "h", "t": "t", "r": "r"}.get(k, "")
    line = lambda k, inner, c="": out.append(f'<p class="{" ".join(x for x in (cls(k), c) if x)}">{inner}</p>')

    def wordly(k, x, y):
        s, t = re.findall(r"\s+|[^\W_]+|.", x), re.findall(r"\s+|[^\W_]+|.", y)
        html, w = "", 0
        for op, i, j, p, q in difflib.SequenceMatcher(None, s, t, autojunk=False).get_opcodes():
            if op == "equal":
                html += escape("".join(s[i:j]))
                continue
            if i < j:
                html += f"<del>{escape(''.join(s[i:j]))}</del>"
                w += len(re.findall(r"\w+", "".join(s[i:j])))
                n["gone"] += len(re.findall(r"\w+", "".join(s[i:j])))
            if p < q:
                html += f"<ins>{escape(''.join(t[p:q]))}</ins>"
                n["new"] += len(re.findall(r"\w+", "".join(t[p:q])))
        n["changed"] += 1
        old, new = Counter(_numbers(x)), Counter(_numbers(y))
        if old - new or new - old:
            n["numbers"] += 1
            figures.append((" ".join((old - new).elements()) or "–", " ".join((new - old).elements()) or "–", y[:110]))
        line(k, html, "c")
    figures: list = []
    same = 0
    for op, i, j, p, q in m.get_opcodes():
        if op == "equal":
            for (_, x), (k, y) in zip(A[i:j], B[p:q]):
                if x == y:
                    same += 1
                    out.append((k, y))
                else:
                    wordly(k, x, y)
            continue
        left, right = list(range(i, j)), list(range(p, q))
        pairs, at = {}, i
        for r in right:                         # the old paragraph that looks most like the new one, in order
            best, how = None, .45
            for l in (l for l in left if l >= at and l not in pairs.values()):
                x, y = set(key(A[l][1]).split()), set(key(B[r][1]).split())
                v = 2 * len(x & y) / max(1, len(x) + len(y))
                if v > how:
                    best, how = l, v
            if best is not None:
                pairs[r], at = best, best
        done = set(pairs.values())
        l = i
        for r in right:
            stop = pairs.get(r, l)
            while l < stop:
                if l not in done:
                    line(A[l][0], f"<del>{escape(A[l][1])}</del>", "c")
                    n["gone"] += len(re.findall(r"\w+", A[l][1]))
                    n["removed"] += 1
                l += 1
            if r in pairs:
                wordly(B[r][0], A[pairs[r]][1], B[r][1])
                l = max(l, pairs[r] + 1)
            else:
                line(B[r][0], f"<ins>{escape(B[r][1])}</ins>", "c")
                n["new"] += len(re.findall(r"\w+", B[r][1]))
                n["added"] += 1
        while l < j:
            if l not in done:
                line(A[l][0], f"<del>{escape(A[l][1])}</del>", "c")
                n["gone"] += len(re.findall(r"\w+", A[l][1]))
                n["removed"] += 1
            l += 1
    body, still = [], []

    def rest():
        if len(still) > 4:
            body.append(f"<details><summary>{len(still)} paragraphs without a change</summary>{''.join(still)}</details>")
        else:
            body.extend(still)
        still.clear()
    for x in out:
        if isinstance(x, tuple):
            still.append(f'<p class="{cls(x[0])}">{escape(x[1])}</p>')
        else:
            rest()
            body.append(x)
    rest()
    table = "".join(f"<tr><td>{escape(x)}</td><td>{escape(y)}</td><td>{escape(z)}…</td></tr>" for x, y, z in figures[:60])
    style = "ins{background:#cfeedd;color:#0a4a35;text-decoration:none;border-radius:2px}del{background:#f7d3cf;color:#7a1f16;border-radius:2px}.c{border-inline-start:3px solid #c98216;padding-inline-start:.8rem}.h{font-weight:700;font-size:1.15em;margin-top:1.6rem}.t{font-size:.92rem}.r{font-size:.92rem}details{margin:.6rem 0 1rem}@media (prefers-color-scheme:dark){ins{background:#154a38;color:#d5f5e6}del{background:#5b211b;color:#ffdcd7}}"
    head = f"{n['changed']} changed, {n['added']} added and {n['removed']} removed paragraphs. {n['new']} words are new and {n['gone']} are gone."
    side = "rtl" if b.lang == "ar" else "ltr"
    target.write_text(f'<!doctype html><html lang="{b.lang or "en"}" dir="{side}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(b.title)}: what changed</title><style>{write.CSS}{style}</style></head><body><main><h1>{escape(b.title)}</h1><p class="by" dir="ltr">From {escape(a.name)} to {escape(b.name)}. {head}</p>'
                      + (f'<h2 dir="ltr">Numbers that changed</h2><div class="wide"><table><thead><tr><th>Before</th><th>Now</th><th>In</th></tr></thead><tbody>{table}</tbody></table></div>' if table else "") + f'<h2 dir="ltr">The text</h2>{"".join(body)}</main></body></html>', encoding="utf-8")
    return {"say": head if n else "The two files say the same.", **n}


# ---------------------------------------------------------------- PDFs as they are

def wanted(text: str, total: int) -> list[int]:
    """“1-3, 7, 12-” as page numbers."""
    out = []
    for part in re.split(r"[,;\s]+", str(text or "").replace("–", "-").strip()):
        m = re.fullmatch(r"(\d+)?(-)?(\d+)?", part)
        if not part or not m or not (m[1] or m[3]):
            raise ValueError("Write the pages like this: 1-3, 7, 12-")
        a, b = int(m[1] or 1), int(m[3] or (total if m[2] else m[1]))
        if a < 1 or b > total or a > b:
            raise ValueError(f"This file has {total} page{'s' if total > 1 else ''}.")
        out += range(a, b + 1)
    return out


def pages(src: Path, text: str, target: Path) -> str:
    import pikepdf
    with pikepdf.open(src) as pdf, pikepdf.new() as new:
        for n in wanted(text, len(pdf.pages)):
            new.pages.append(pdf.pages[n - 1])
        new.save(target)
        return f"{len(new.pages)} pages kept."


def split(src: Path, each: int, folder: Path, stem_: str) -> list:
    import pikepdf
    out = []
    with pikepdf.open(src) as pdf:
        total = len(pdf.pages)
        for a in range(0, total, max(1, each)):
            with pikepdf.new() as new:
                new.pages.extend(pdf.pages[a:a + max(1, each)])
                b = min(total, a + max(1, each))
                p = folder / f"{stem_} {a + 1:03d}{f'-{b:03d}' if b > a + 1 else ''}.pdf"
                new.save(p)
                out.append(p)
    return out


def smaller(src: Path, target: Path) -> str:
    """Large pictures are made smaller, the text and the drawings stay as they are."""
    import pikepdf
    from PIL import Image
    was, n = src.stat().st_size, 0
    with pikepdf.open(src) as pdf:
        for o in pdf.objects:
            if not isinstance(o, pikepdf.Stream) or o.get("/Subtype") != "/Image" or o.get("/ImageMask") or int(o.get("/Width", 0)) * int(o.get("/Height", 0)) < 160_000:
                continue
            try:
                im = pikepdf.PdfImage(o).as_pil_image()
                raw = len(o.read_raw_bytes())
                if im.mode not in ("RGB", "L") or raw < 60_000 or "/Decode" in o or "/Mask" in o:
                    continue
                k = min(1, 1650 / max(im.size))
                if k < 1:
                    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
                b = io.BytesIO()
                im.save(b, "JPEG", quality=74, optimize=True)
                if b.tell() < .85 * raw:
                    mask = o.get("/SMask")
                    o.write(b.getvalue(), filter=pikepdf.Name.DCTDecode)
                    o.Width, o.Height, o.BitsPerComponent = im.width, im.height, 8
                    o.ColorSpace = pikepdf.Name.DeviceRGB if im.mode == "RGB" else pikepdf.Name.DeviceGray
                    if mask is not None:
                        o.SMask = mask
                    n += 1
            except Exception:                   # a picture stored in a rare way stays as it is
                continue
        pdf.remove_unreferenced_resources()
        pdf.save(target, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate, recompress_flate=True)
    now = target.stat().st_size
    if now >= .97 * was or was - now < 20_000:
        target.unlink(missing_ok=True)
        return "This file is already as small as it can be without losing quality."
    return f"{was / 1e6:.1f} MB became {now / 1e6:.1f} MB" + (f", with {n} picture{'s' if n > 1 else ''} made smaller." if n else ".")


def lock(src: Path, target: Path, word: str) -> str:
    import pikepdf
    if len(str(word or "")) < 6:
        raise ValueError("Choose a password with at least 6 characters.")
    with pikepdf.open(src) as pdf:
        pdf.save(target, encryption=pikepdf.Encryption(user=word, owner=word, R=6))
    return "Locked with AES-256. Without the password nobody can open it."


def join(sources: list[Path], names: list[str], target: Path) -> str:
    import pikepdf
    from .spells import add_pages
    with pikepdf.new() as new:
        marks = []
        for p, n in zip(sources, names):
            with pikepdf.open(p) as pdf:
                marks.append((n, len(new.pages)))
                add_pages(new, pdf)
        with new.open_outline() as o:
            o.root.extend(pikepdf.OutlineItem(n, at) for n, at in marks)
        new.save(target)
        return f"{len(sources)} files are one, {len(new.pages)} pages."


def packed(files: list[Path], root: Path, target: Path) -> Path:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.relative_to(root).as_posix())
    return target
