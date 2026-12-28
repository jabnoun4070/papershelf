"""Write a Doc as PDF, Word, PowerPoint, LaTeX, Markdown, a web page, an e-book, Excel, CSV, JSON or plain text.

Each writer returns what it could not carry over. The file is then read again and counted (see tasks.py), so the receipt is measured, not promised.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import re
import struct
import tempfile
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from PIL import Image

from . import arabic, cite, maths
from .parts import Doc, plain, run

HERE = Path(__file__).parent
CLEAN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")
SAY = {"en": {"Figure": "Figure", "Table": "Table", "Abstract": "Abstract", "Keywords": "Keywords", "References": "References", "Contents": "Contents"},
       "fr": {"Figure": "Figure", "Table": "Tableau", "Abstract": "Résumé", "Keywords": "Mots-clés", "References": "Références", "Contents": "Sommaire"},
       "ar": {"Figure": "الشكل", "Table": "الجدول", "Abstract": "الملخص", "Keywords": "الكلمات المفاتيح", "References": "المراجع", "Contents": "المحتويات"}}
xml = lambda t: escape(CLEAN.sub("", str(t)))


def words(d: Doc) -> dict:
    return SAY.get(d.lang, SAY["en"])


def label(d: Doc, p: dict) -> str:
    """Figure 3: what it shows."""
    name = words(d)[p.get("name") or ("Table" if p["k"] == "table" else "Figure")]
    return f"{name} {p['num']}: {p['caption']}".strip() if p.get("num") else p.get("caption") or ""


def size_of(data: bytes) -> tuple[int, int]:
    if data[:4] == b"\x89PNG":
        return struct.unpack(">II", data[16:24])
    with Image.open(io.BytesIO(data)) as im:
        return im.size


def good(tex: str) -> bool:
    try:
        maths.tree(tex)
        return True
    except maths.Unknown:
        return False


def least(d: Doc) -> int:
    """The highest heading in use counts as 1."""
    return min((p["level"] for p in d.of("head")), default=1)


# ---------------------------------------------------------------- plain text and Markdown

def txt(d: Doc, target: Path, **_) -> list:
    out, W = [d.title, "=" * min(78, len(d.title)), ""], words(d)
    if d.authors:
        out += [", ".join(d.authors), ""]
    if d.abstract:
        out += [W["Abstract"], d.abstract, ""]
    if d.keywords:
        out += [f"{W['Keywords']}: {', '.join(d.keywords)}", ""]
    for i, p in enumerate(d.parts):
        k = p["k"]
        if k == "head":
            t = plain(p["runs"])
            out += ["", t, "-" * min(78, len(t)), ""] if p["level"] <= least(d) else ["", t, ""]
        elif k == "item":
            out.append("  " * p.get("depth", 0) + (p["mark"] if p.get("ordered") else "-") + " " + plain(p["runs"]))
            if i + 1 == len(d.parts) or d.parts[i + 1]["k"] != "item":
                out.append("")
        elif k in ("par", "quote", "note"):
            out += [("    " if k == "quote" else "") + plain(p["runs"]), ""]
        elif k == "table":
            if label(d, p):
                out.append(label(d, p))
            wide = [min(60, max(len(r[c]) for r in p["rows"])) for c in range(len(p["rows"][0]))]
            for n, r in enumerate(p["rows"]):
                out.append(" | ".join(v.ljust(w) for v, w in zip(r, wide)).rstrip())
                if n + 1 == p.get("head", 1):
                    out.append("-+-".join("-" * w for w in wide))
            out.append("")
        elif k == "figure":
            out += [f"[{label(d, p) or words(d)['Figure']}]", ""]
        elif k == "eq":
            out += ["    " + (maths.said(p["latex"]) if p["latex"] else p["text"]) + (f"    ({p['num']})" if p.get("num") else ""), ""]
        elif k == "code":
            out += ["    " + l for l in p["text"].split("\n")] + [""]
    if d.refs:
        out += ["", W["References"], ""] + [(f"[{r['n']}] " if r.get("n") else "") + r["x"] for r in d.refs]
    target.write_text(CLEAN.sub("", "\n".join(out)).strip() + "\n", encoding="utf-8")
    return ["Pictures are only named, because a text file cannot hold them."] if d.of("figure") else []


def md_run(runs) -> str:
    out = ""
    for r in runs:
        t = r["t"]
        if r.get("math"):
            out += f"${t.strip()}$"
            continue
        a, b = re.match(r"\s*", t)[0], re.search(r"\s*$", t)[0]
        c = t.strip()
        if not c:
            out += t
            continue
        if r.get("code"):
            q = "``" if "`" in c else "`"
            c = f"{q}{c}{q}"
        else:
            c = re.sub(r"([\\`*\[\]<>$|])|(?<!\w)(_)|(_)(?!\w)", lambda m: "\\" + m[0], c)
            if r.get("sup") or r.get("sub"):
                w = "sup" if r.get("sup") else "sub"
                c = f"<{w}>{c}</{w}>"
            if r.get("i"):
                c = f"*{c}*"
            if r.get("b"):
                c = f"**{c}**"
        if r.get("href"):
            c = f"<{r['href']}>" if r["href"] == t.strip() else f"[{c}]({r['href'].replace(')', '%29')})"
        out += a + c + b
    return re.sub(r"^(\d+)([.)])(?=\s)", r"\1\\\2", re.sub(r"^([#+-])(?=\s)", r"\\\1", out))


def md_table(p, d=None) -> str:
    if any(s[2] > 1 or s[3] > 1 for s in p.get("spans") or []) and p.get("head", 1) != 1:
        return html_table(p)
    rows = [[v.replace("|", "\\|").replace("\n", " ") for v in r] for r in p["rows"]]
    head = rows[0] if p.get("head", 1) else [""] * len(rows[0])
    return "\n".join("| " + " | ".join(r) + " |" for r in [head, ["---"] * len(head), *(rows[1:] if p.get("head", 1) else rows)])


def markdown(d: Doc, images="images") -> str:
    W, out, base = words(d), [f"# {md_run([run(d.title)])}", ""], least(d)
    if d.authors:
        out += [", ".join(d.authors), ""]
    if d.abstract:
        out += [f"## {W['Abstract']}", "", md_run([run(d.abstract)]), ""]
    if d.keywords:
        out += [f"{W['Keywords']}: {', '.join(d.keywords)}", ""]
    for i, p in enumerate(d.parts):
        k = p["k"]
        if k == "head":
            out += ["#" * min(6, p["level"] - base + 2) + " " + md_run(p["runs"]), ""]
        elif k == "item":
            out.append("    " * p.get("depth", 0) + (p["mark"] if p.get("ordered") and re.fullmatch(r"\d+[.)]", p["mark"]) else "-") + " " + ("" if not p.get("ordered") or re.fullmatch(r"\d+[.)]", p["mark"]) else p["mark"] + " ") + md_run(p["runs"]))
            if i + 1 == len(d.parts) or d.parts[i + 1]["k"] != "item":
                out.append("")
        elif k == "quote":
            out += ["> " + md_run(p["runs"]), ""]
        elif k in ("par", "note"):
            out += [md_run(p["runs"]), ""]
        elif k == "table":
            out += ([f"**{words(d)['Table']} {p['num']}:** {md_run([run(p['caption'])])}" if p.get("num") else f"**{md_run([run(p['caption'])])}**", ""] if p.get("caption") else []) + [md_table(p), ""]
        elif k == "figure":
            out += [f"![{label(d, p).replace('[', '(').replace(']', ')')}]({images}/{p['image']})", ""]
        elif k == "eq":
            tag = " \\tag{" + p["num"] + "}" if p.get("num") else ""
            out += ["$$\n" + p["latex"].strip() + tag + "\n$$" if p["latex"] else f"![{p['text'][:80].replace('[', '(').replace(']', ')')}]({images}/{p['image']})" + (f" ({p['num']})" if p.get("num") else ""), ""]
        elif k == "code":
            q = "````" if "```" in p["text"] else "```"
            out += [f"{q}{p.get('lang') or ''}", p["text"], q, ""]
    if d.refs:
        out += [f"## {W['References']}", ""] + [(f"{n}. " if r.get("n") or not any(q.get("n") for q in d.refs) and not getattr(d, "free", 0) else "- ") + md_run([run(r["x"])]) for n, r in enumerate(d.refs, 1)] + [""]
    return CLEAN.sub("", "\n".join(out)).strip() + "\n"


def used(d: Doc) -> list[str]:
    """The pictures the text needs."""
    return list(dict.fromkeys(p["image"] for p in d.parts if p["k"] == "figure" and p.get("image") or p["k"] == "eq" and not p["latex"] and p.get("image")))


def md(d: Doc, target: Path, **_) -> list:
    pics = used(d)
    if not pics:
        target.write_text(markdown(d), encoding="utf-8")
        return []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{target.stem.removesuffix(' (Markdown)')}.md", markdown(d))
        for n in pics:
            z.writestr(f"images/{n}", d.images[n])
    return []


# ---------------------------------------------------------------- web page, e-book

def html_run(runs) -> str:
    out = ""
    for r in runs:
        if r.get("math"):
            try:
                out += maths.mathml(r["t"])
            except maths.Unknown:
                out += f'<code class="tex">{xml(r["t"])}</code>'
            continue
        t = xml(r["t"])
        for k, w in (("code", "code"), ("sup", "sup"), ("sub", "sub"), ("i", "em"), ("b", "strong")):
            if r.get(k):
                t = f"<{w}>{t}</{w}>"
        out += f"<a href={quoteattr(r['href'])}>{t}</a>" if r.get("href") else t
    return out


def _figures(p) -> set:
    """Columns of numbers, which are aligned on the right."""
    return {c for c in range(1, len(p["rows"][0])) if all(re.fullmatch(r"\s*[-+−±]?[\d\s.,±%]*\d\s?%?\s*|\s*[—–-]?\s*", r[c]) for r in p["rows"][p.get("head", 1):])}


def html_table(p) -> str:
    first = {(s[0], s[1]): s for s in p.get("spans") or [] if s[2] * s[3] > 1}
    under = {(r, c) for s in first.values() for r in range(s[0], s[0] + s[2]) for c in range(s[1], s[1] + s[3])} - set(first)
    figures = _figures(p)

    def cell(r, c, v):
        s = first.get((r, c))
        tag = "th" if r < p.get("head", 1) else "td"
        return f"<{tag}" + (f' rowspan="{s[2]}"' if s and s[2] > 1 else "") + (f' colspan="{s[3]}"' if s and s[3] > 1 else "") + (' class="n"' if c in figures else "") + f">{xml(v)}</{tag}>"
    rows = ["<tr>" + "".join(cell(r, c, v) for c, v in enumerate(row) if (r, c) not in under) + "</tr>" for r, row in enumerate(p["rows"])]
    h = p.get("head", 1)
    return "<table>" + (f"<thead>{''.join(rows[:h])}</thead>" if h else "") + f"<tbody>{''.join(rows[h:])}</tbody></table>"


def html_body(d: Doc, src, close="") -> tuple[str, list]:
    """The text as HTML, and its headings: (level, id, words)."""
    W, base, out, toc, lists, said = words(d), least(d), [], [], [], {}

    def shut(n=0):
        while len(lists) > n:
            out.append(f"</li></{lists.pop()}>")
    for p in d.parts:
        k = p["k"]
        if k == "item":
            deep, tag = min(p.get("depth", 0), len(lists)) + 1, "ol" if p.get("ordered") and re.fullmatch(r"\d+[.)]", p.get("mark", "")) else "ul"
            shut(deep)
            if len(lists) == deep and lists[-1] != tag:
                shut(deep - 1)
            if len(lists) < deep:
                n = re.match(r"\d+", p["mark"]) if tag == "ol" else None
                out.append(f'<{tag}{f" start={chr(34)}{n[0]}{chr(34)}" if n and n[0] != "1" else ""}>')
                lists.append(tag)
            else:
                out.append("</li>")
            own = p["mark"] + " " if p.get("ordered") and tag == "ul" else ""
            at, value = int(re.match(r"\d+", p["mark"])[0]) if tag == "ol" else 0, ""
            if tag == "ol" and not out[-1].startswith("<ol"):       # 1, 2, 4 on the page stays 1, 2, 4
                due = said.get(len(lists), 0) + 1
                at = due if at == 1 else at
                value = "" if at == due else f' value="{at}"'
            said[len(lists)] = at
            out.append(f'<li{value}{" style=" + chr(34) + "list-style:none" + chr(34) if own else ""}>{xml(own)}{html_run(p["runs"])}')
            continue
        shut()
        if k == "head":
            lv, i = min(6, p["level"] - base + 2), f"s{len(toc) + 1}"
            toc.append((lv, i, plain(p["runs"])))
            out.append(f'<h{lv} id="{i}">{html_run(p["runs"])}</h{lv}>')
        elif p.get("to") or p.get("tight"):      # a line of a letter
            bare = html_run(p["runs"])
            if p["runs"] and not arabic.RTL.search(plain(p["runs"])):
                bare = '<bdi dir="ltr">' + bare + "</bdi>"
            look = (p.get("to") or "start") + (" tight" if p.get("tight") else "") + (" big" if p.get("big") else "")
            out.append(f'<p class="{look}">{bare or "&#160;"}</p>')
        elif k in ("par", "note", "quote"):
            t = html_run(p["runs"])
            out.append(f"<blockquote><p>{t}</p></blockquote>" if k == "quote" else f'<p class="note">{t}</p>' if k == "note" else f"<p>{t}</p>")
        elif k == "table":
            cap = label(d, p)
            t = html_table(p)
            out.append(f'<div class="wide">{t.replace("<table>", f"<table><caption>{xml(cap)}</caption>", 1) if cap else t}</div>')
        elif k == "figure":
            w, h = size_of(d.images[p["image"]])
            if p.get("pt"):                     # its true size is known
                w, h = round(p["pt"] * 4 / 3), round(p["pt"] * 4 / 3 * h / w)
            cap = label(d, p)
            out.append(f'<figure><img src={quoteattr(src(p["image"]))} width="{w}" height="{h}" alt={quoteattr(xml(cap or p.get("alt") or ""))}{close}>{f"<figcaption>{xml(cap)}</figcaption>" if cap else ""}</figure>')
        elif k == "eq":
            num = f'<span class="num">({xml(p["num"])})</span>' if p.get("num") else ""
            if p["latex"] and good(p["latex"]):
                out.append(f'<div class="eq">{maths.mathml(p["latex"], True)}{num}</div>')
            elif p.get("image"):
                w, h = size_of(d.images[p["image"]])
                pt = p["box"][2] - p["box"][0] if p.get("box") else w / 3
                out.append(f'<div class="eq"><img src={quoteattr(src(p["image"]))} width="{pt * 1.33:.0f}" alt={quoteattr(xml(p["text"]))}{close}>{num}</div>')
            else:
                out.append(f'<pre class="tex"><code>{xml(p["latex"])}</code></pre>')
        elif k == "code":
            lang = f' class="language-{xml(p["lang"])}"' if p.get("lang") else ""
            out.append(f'<pre dir="ltr"><code{lang}>{xml(p["text"])}</code></pre>')
    shut()
    if d.refs:
        toc.append((2, "references", W["References"]))
        out.append(f'<h2 id="references">{W["References"]}</h2><{"ul" if getattr(d, "free", 0) else "ol"} class="refs">' + "".join(f'<li id="r{i}">{xml(r["x"])}{_doi(r)}</li>' for i, r in enumerate(d.refs, 1)) + ("</ul>" if getattr(d, "free", 0) else "</ol>"))
    return "\n".join(out), toc


def _doi(r) -> str:
    u = f"https://doi.org/{r['doi']}" if r.get("doi") else f"https://arxiv.org/abs/{r['arxiv']}" if r.get("arxiv") else ""
    return f" <a href={quoteattr(u)}>{'DOI' if r.get('doi') else 'arXiv'}</a>" if u else ""


CSS = """:root{--ink:#1f2421;--soft:#5c645f;--line:#d6dbd7;--page:#fff;--wash:#f3f6f4;--link:#0b6b57}
@media (prefers-color-scheme:dark){:root:not(.print){--ink:#e6ebe8;--soft:#a3ada7;--line:#3a433e;--page:#171b19;--wash:#212724;--link:#6fc9b2}}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:1.06rem/1.62 "Literata",Georgia,"Times New Roman","Amiri",serif}
main{max-width:44rem;margin:0 auto;padding:3rem 1.25rem 5rem}h1{font-size:2rem;line-height:1.22;margin:0 0 .6rem;text-wrap:balance}h2{font-size:1.42rem;margin:2.4rem 0 .5rem}h3{font-size:1.16rem;margin:1.8rem 0 .4rem}h4,h5,h6{font-size:1rem;margin:1.4rem 0 .3rem}
h1,h2,h3,h4,h5,h6{line-height:1.3}p{margin:0 0 .85rem}.by{color:var(--soft);margin-bottom:1.6rem}a{color:var(--link);overflow-wrap:anywhere}.abstract{border-block:1px solid var(--line);padding:1rem 0 .3rem;margin:1.4rem 0}
ul,ol{padding-inline-start:1.5rem;margin:0 0 .9rem}li{margin:.22rem 0}blockquote{margin:1rem 0;padding-inline-start:1.1rem;border-inline-start:3px solid var(--line);color:var(--soft)}
.wide{overflow-x:auto;margin:1.4rem 0}table{border-collapse:collapse;font-size:.92rem;line-height:1.4;margin:0 auto;border-block:1.5px solid var(--ink)}th,td{padding:.35rem .6rem;text-align:start;vertical-align:top;border-top:1px solid var(--line)}th{border-bottom:1px solid var(--ink)}.n{text-align:end;font-variant-numeric:tabular-nums}
caption,figcaption{color:var(--soft);font-size:.92rem;line-height:1.45;padding:.35rem 0;text-align:center;text-wrap:pretty}figure{margin:1.6rem 0;text-align:center}img{max-width:100%;height:auto;background:#fff}
.eq{display:flex;align-items:center;justify-content:center;gap:1rem;margin:1.1rem 0;overflow-x:auto;overflow-y:hidden}.eq math{flex:1;font-size:1.12em}.num{color:var(--soft)}pre{background:var(--wash);padding:.8rem 1rem;overflow-x:auto;font:.86rem/1.5 "DejaVu Sans Mono",Consolas,monospace;tab-size:4}code{font-family:"DejaVu Sans Mono",Consolas,monospace;font-size:.9em}pre code{font-size:1em}
.note{font-size:.9rem;color:var(--soft)}.refs li{font-size:.93rem;overflow-wrap:anywhere}ul.refs{list-style:none;padding:0}ul.refs li{padding-inline-start:1.6rem;text-indent:-1.6rem}nav{margin:1.6rem 0}nav ol{list-style:none;padding:0;margin:.4rem 0}nav a{text-decoration:none}nav a:hover{text-decoration:underline}nav .l3{padding-inline-start:1.2rem}summary{cursor:pointer;color:var(--soft)}
.end{text-align:end}.middle{text-align:center}.both{text-align:justify}.tight{margin-bottom:.1rem}.cert main{max-width:none;min-height:17.2cm;border:3px double #8a6a2c;outline:1px solid #c9b27a;outline-offset:-10px;padding:1.6cm 2cm;display:flex;flex-direction:column;justify-content:center;font-size:1.12rem}.cert .big{font-size:2.1rem;letter-spacing:.02em}.big{font-size:1.45rem;font-weight:700;margin:1.1rem 0 1.3rem}
@media print{main{max-width:none;padding:0}figure img{max-width:88%}body{font-size:10.5pt;line-height:1.5}nav{display:none}pre{white-space:pre-wrap}h2,h3,h4{break-after:avoid}figure,tr,.eq{break-inside:avoid}figure img{max-height:21cm}thead{display:table-header-group}@page{size:A4;margin:2.1cm 2.2cm}a{color:inherit}}"""


def html(d: Doc, target: Path, printed=False, **_) -> list:
    pic = lambda n: f"data:image/{'jpeg' if n.endswith('jpg') else n.rsplit('.', 1)[1]};base64," + base64.b64encode(d.images[n]).decode()
    body, toc = html_body(d, pic)
    W = words(d)
    nav = f'<nav><details open><summary>{W["Contents"]}</summary><ol>' + "".join(f'<li class="l{lv}"><a href="#{i}">{xml(t)}</a></li>' for lv, i, t in toc if lv < 4) + "</ol></details></nav>" if len(toc) > 3 and not printed else ""
    about = "".join(f'<meta name="{k}" content={quoteattr(xml(v))}>' for k, v in (("author", ", ".join(d.authors)), ("description", d.abstract[:300]), ("keywords", ", ".join(d.keywords))) if v)
    font = ""
    if printed:                                 # the same letters on every computer
        face = lambda f, n, w: f"@font-face{{font-family:{n};font-weight:{w};src:url({(HERE / 'fonts' / f).as_uri()})}}"
        font = face("Literata-Regular.ttf", "Literata", 400) + face("Literata-Bold.ttf", "Literata", 700) + face("Amiri-Regular.ttf", "Amiri", 400) + face("Amiri-Bold.ttf", "Amiri", 700) + face("DejaVuSansMono.ttf", '"DejaVu Sans Mono"', 400)
    names = " ".join(n for n in ("print" if printed else "", "cert" if d.wide else "") if n)
    names, head = f' class="{names}"' if names else "", "" if d.bare else f"<h1>{xml(d.title)}</h1>"
    target.write_text(f'<!doctype html>\n<html lang="{d.lang or "en"}" dir="{"rtl" if d.lang == "ar" else "ltr"}"{names}>\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>{xml(d.title)}</title>\n{about}\n<style>{font}{CSS}{"@page{size:A4 landscape;margin:1.3cm}@media print{.cert main{padding:1.2cm 2cm}}" if d.wide else ""}</style>\n</head>\n<body>\n<main>\n{head}\n'
                      + (f'<p class="by">{xml(", ".join(d.authors))}{f", {d.year}" if d.year else ""}</p>\n' if d.authors else "") + (f'<section class="abstract"><p><strong>{W["Abstract"]}.</strong> {xml(d.abstract)}</p></section>\n' if d.abstract else "")
                      + (f'<p class="note">{W["Keywords"]}: {xml(", ".join(d.keywords))}</p>\n' if d.keywords else "") + nav + body + "\n</main>\n</body>\n</html>\n", encoding="utf-8")
    return []


def epub(d: Doc, target: Path, **_) -> list:
    W, uid = words(d), f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, d.title + d.name)}"
    body, toc = html_body(d, lambda n: f"images/{n}", " /")
    way = ' dir="rtl"' if d.lang == "ar" else ""
    page = lambda title, inner, extra="": f'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{d.lang}" xml:lang="{d.lang}"{way}>\n<head><meta charset="utf-8" /><title>{xml(title)}</title><link rel="stylesheet" href="style.css" />{extra}</head>\n<body>\n{inner}\n</body>\n</html>'
    front = f"<h1>{xml(d.title)}</h1>" + (f'<p class="by">{xml(", ".join(d.authors))}</p>' if d.authors else "") + (f'<section class="abstract"><p><strong>{W["Abstract"]}.</strong> {xml(d.abstract)}</p></section>' if d.abstract else "") + (f'<p class="note">{W["Keywords"]}: {xml(", ".join(d.keywords))}</p>' if d.keywords else "")
    nav = "".join(f'<li><a href="text.xhtml#{i}">{xml(t)}</a></li>' for lv, i, t in toc if lv < 4) or f'<li><a href="text.xhtml">{xml(d.title)}</a></li>'
    pics = used(d)
    kind = lambda n: "image/jpeg" if n.endswith("jpg") else f"image/{n.rsplit('.', 1)[1]}"
    items = "".join(f'<item id="p{k}" href="images/{n}" media-type="{kind(n)}"/>' for k, n in enumerate(pics))
    prop = ' properties="mathml"' if "<math" in body else ""
    opf = f'''<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">{uid}</dc:identifier><dc:title>{xml(d.title)}</dc:title><dc:language>{d.lang or "en"}</dc:language>{"".join(f"<dc:creator>{xml(a)}</dc:creator>" for a in d.authors)}{f"<dc:date>{d.year}</dc:date>" if d.year else ""}<meta property="dcterms:modified">2026-01-01T00:00:00Z</meta></metadata>
<manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="text" href="text.xhtml" media-type="application/xhtml+xml"{prop}/><item id="css" href="style.css" media-type="text/css"/>{items}</manifest><spine{' page-progression-direction="rtl"' if way else ""}><itemref idref="text"/></spine></package>'''
    with zipfile.ZipFile(target, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", zipfile.ZIP_STORED)
        put = lambda n, t: z.writestr(n, t, zipfile.ZIP_DEFLATED)
        put("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="book/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        put("book/book.opf", opf)
        put("book/nav.xhtml", page(W["Contents"], f'<nav epub:type="toc"><h1>{W["Contents"]}</h1><ol>{nav}</ol></nav>'))
        put("book/text.xhtml", page(d.title, front + body))
        put("book/style.css", re.sub(r"@media[^{]*\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}", "", CSS).replace("max-width:44rem;margin:0 auto;padding:3rem 1.25rem 5rem", ""))
        for n in pics:
            put(f"book/images/{n}", d.images[n])
    return []


# ---------------------------------------------------------------- Word

NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"'
TOP = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _styles(rtl) -> str:
    st = lambda i, n, p="", r="", base="Normal", nxt="", more="": f'<w:style w:type="paragraph" w:styleId="{i}"><w:name w:val="{n}"/>{f"<w:basedOn w:val={chr(34)}{base}{chr(34)}/>" if base else ""}{f"<w:next w:val={chr(34)}{nxt}{chr(34)}/>" if nxt else ""}{more}<w:qFormat/><w:pPr>{p}</w:pPr><w:rPr>{r}</w:rPr></w:style>'
    big = lambda n, c="1F2421": f'<w:b/><w:bCs/><w:color w:val="{c}"/><w:sz w:val="{n}"/><w:szCs w:val="{n}"/>'
    heads = "".join(st(f"Heading{k}", f"heading {k}", f'<w:keepNext/><w:keepLines/><w:spacing w:before="{b}" w:after="80"/><w:outlineLvl w:val="{k - 1}"/>', big(s), nxt="Normal") for k, (s, b) in enumerate(((30, 360), (26, 280), (24, 220), (22, 200), (22, 180), (22, 160)), 1))
    return (TOP + f'<w:styles {NS}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Cambria" w:hAnsi="Cambria" w:eastAsia="Cambria" w:cs="{"Traditional Arabic" if rtl else "Times New Roman"}"/><w:sz w:val="22"/><w:szCs w:val="{28 if rtl else 22}"/><w:lang w:val="en-US" w:bidi="ar-SA"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="140" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
            '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style><w:style w:type="character" w:default="1" w:styleId="DefaultParagraphFont"><w:name w:val="Default Paragraph Font"/><w:uiPriority w:val="1"/><w:semiHidden/></w:style><w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:uiPriority w:val="99"/><w:semiHidden/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>'
            + st("Title", "Title", '<w:spacing w:after="120" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/>', big(38), nxt="Normal") + st("Author", "Author", '<w:spacing w:after="240"/><w:jc w:val="center"/>', '<w:color w:val="5C645F"/>') + st("Abstract", "Abstract", '<w:ind w:left="567" w:right="567"/><w:jc w:val="both"/>', '<w:sz w:val="20"/>')
            + heads + st("Caption", "caption", '<w:spacing w:before="60" w:after="200"/><w:jc w:val="center"/>', '<w:color w:val="5C645F"/><w:sz w:val="19"/><w:szCs w:val="19"/>') + st("Quote", "Quote", '<w:ind w:left="567" w:right="567"/>', "<w:i/>") + st("Code", "Code", '<w:keepLines/><w:shd w:val="clear" w:color="auto" w:fill="F3F6F4"/><w:spacing w:after="0" w:line="240" w:lineRule="auto"/>', '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/><w:noProof/><w:sz w:val="18"/>')
            + st("Note", "Note", '<w:spacing w:after="80"/>', '<w:color w:val="5C645F"/><w:sz w:val="18"/>') + st("ListParagraph", "List Paragraph", '<w:spacing w:after="60"/>') + st("Bibliography", "Bibliography", '<w:spacing w:after="80"/><w:ind w:left="482" w:hanging="482"/>', '<w:sz w:val="20"/>') + st("Picture", "Picture", '<w:keepNext/><w:spacing w:before="160" w:after="40"/><w:jc w:val="center"/>')
            + '<w:style w:type="character" w:styleId="Hyperlink"><w:name w:val="Hyperlink"/><w:rPr><w:color w:val="0B6B57"/><w:u w:val="single"/></w:rPr></w:style></w:styles>')


def _sides(t: str) -> list[tuple]:
    """Arabic and Latin pieces, in the order they are read."""
    if not arabic.RTL.search(t):
        return [(False, t)]
    return [(bool(arabic.RTL.search(m[0])), m[0]) for m in re.finditer(r"[^A-Za-zÀ-ɏ]*[\u0590-\u08ff\ufb1d-\ufefc][^A-Za-zÀ-ɏ]*|[^\u0590-\u08ff\ufb1d-\ufefc]+", t)]


def docx(d: Doc, target: Path, **_) -> list:
    rels, media, body, lost = [], {}, [], []
    rtl = d.lang == "ar"
    base, W = least(d), words(d)
    count = 0
    nums: list[tuple] = []                      # each numbered list starts again at 1

    def link(kind, to, out=False):
        for i, k, t, _ in rels:
            if (k, t) == (kind, to):
                return i
        rels.append((f"rId{len(rels) + 10}", kind, to, out))
        return rels[-1][0]

    def words_(runs):
        out = ""
        for r in runs:
            if r.get("math"):
                try:
                    out += maths.omml(r["t"])
                    continue
                except maths.Unknown:
                    r = {"t": r["t"], "code": 1}
            t = CLEAN.sub("", r["t"])
            pr = ('<w:rStyle w:val="Hyperlink"/>' if r.get("href") else "") + ('<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/>' if r.get("code") else "") + ("<w:b/><w:bCs/>" if r.get("b") else "") + ("<w:i/><w:iCs/>" if r.get("i") else "") + (f'<w:vertAlign w:val="{"superscript" if r.get("sup") else "subscript"}"/>' if r.get("sup") or r.get("sub") else "")
            for ar, bit in _sides(t):
                p2 = pr + ("<w:rtl/>" if ar else "")
                x = f'<w:r>{f"<w:rPr>{p2}</w:rPr>" if p2 else ""}<w:t xml:space="preserve">{escape(bit)}</w:t></w:r>'
                out += f'<w:hyperlink r:id="{link("hyperlink", r["href"], True)}">{x}</w:hyperlink>' if r.get("href") else x
        return out

    def par(inner, style="", more="", text=""):
        side = "" if more.startswith("<w:bidi/>") else "<w:bidi/>" if arabic.is_rtl(text or re.sub(r"<[^>]+>", "", inner)) else ""
        # The order of these marks is fixed by the format.
        pr = (f'<w:pStyle w:val="{style}"/>' if style else "") + more.replace("<!--bidi-->", side) + ("" if "<!--bidi-->" in more else side)
        body.append(f"<w:p>{f'<w:pPr>{pr}</w:pPr>' if pr else ''}{inner}</w:p>")

    def picture(name, most_w=6.1, most_h=7.6, points=None, alt=""):
        w, h = size_of(d.images[name])
        k = min(most_w / w, most_h / h, (points / 72 / w) if points else 1 / 110)
        cx, cy, n = int(w * k * 914400), int(h * k * 914400), len(media) + 1
        media[name] = 1
        i = link("image", f"media/{name}")
        n = len(re.findall("<wp:docPr", "".join(body))) + 1
        return f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{n}" name="Picture {n}" descr={quoteattr(xml(alt)[:400])}/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="{n}" name="{name}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="{i}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>'

    def table(p):
        rows, h = p["rows"], p.get("head", 1)
        n, first = len(rows[0]), {(s[0], s[1]): s for s in p.get("spans") or [] if s[2] * s[3] > 1}
        side, figures = arabic.is_rtl(" ".join(rows[0])), _figures(p)
        want = [max(4, min(42, max(len(r[c]) for r in rows[:200]))) for c in range(n)]
        wide = [int(9200 * w / sum(want)) for w in want]
        line = lambda e, s, c="1F2421": f'<w:{e} w:val="single" w:sz="{s}" w:space="0" w:color="{c}"/>'
        x = f'<w:tbl><w:tblPr>{"<w:bidiVisual/>" if side else ""}<w:tblW w:w="5000" w:type="pct"/><w:jc w:val="center"/><w:tblBorders>{line("top", 10)}{line("bottom", 10)}{line("insideH", 4, "D6DBD7")}</w:tblBorders><w:tblLayout w:type="{"fixed" if n > 6 else "autofit"}"/></w:tblPr><w:tblGrid>{"".join(f"<w:gridCol w:w={chr(34)}{w}{chr(34)}/>" for w in wide)}</w:tblGrid>'
        for r, row in enumerate(rows):
            x += "<w:tr>" + ("<w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>" if r < h else "<w:trPr><w:cantSplit/></w:trPr>")
            c = 0
            while c < n:
                s = next((s for s in first.values() if s[0] <= r < s[0] + s[2] and s[1] == c), None)
                w = s[3] if s else 1
                pr = f'<w:tcW w:w="{sum(wide[c:c + w])}" w:type="dxa"/>' + (f'<w:gridSpan w:val="{w}"/>' if w > 1 else "") + (f'<w:vMerge{" w:val=" + chr(34) + "restart" + chr(34) if s[0] == r else ""}/>' if s and s[2] > 1 else "") + (f"<w:tcBorders>{line('bottom', 6)}</w:tcBorders>" if r == h - 1 else "")
                v = "" if s and s[0] != r else row[c]
                num = c in figures
                way = "<w:bidi/>" if arabic.is_rtl(v) else ""
                x += f'<w:tc><w:tcPr>{pr}</w:tcPr><w:p><w:pPr>{way}<w:spacing w:before="40" w:after="40" w:line="240" w:lineRule="auto"/>{"<w:jc w:val=" + chr(34) + "right" + chr(34) + "/>" if num else ""}</w:pPr>{words_([run(v, b=r < h)]).replace("</w:rPr>", "<w:sz w:val=" + chr(34) + "19" + chr(34) + "/></w:rPr>") if r < h else words_([run(v)]).replace("<w:r><w:t", "<w:r><w:rPr><w:sz w:val=" + chr(34) + "19" + chr(34) + "/></w:rPr><w:t")}</w:p></w:tc>'
                c += w
            x += "</w:tr>"
        body.append(x + "</w:tbl>")
        body.append('<w:p><w:pPr><w:spacing w:after="80"/></w:pPr></w:p>')
    if not d.bare:
        par(words_([run(d.title)]), "Title", text=d.title)
    if d.authors:
        par(words_([run(", ".join(d.authors))]), "Author")
    if d.abstract:
        par(words_([run(W["Abstract"] + ". ", b=1), run(d.abstract)]), "Abstract", text=d.abstract)
    if d.keywords:
        par(words_([run(W["Keywords"] + ": ", b=1), run(", ".join(d.keywords))]), "Abstract")
    last = None
    for p in d.parts:
        k = p["k"]
        if k == "head":
            par(words_(p["runs"]), f"Heading{min(6, max(1, p['level'] - base + 1))}", text=plain(p["runs"]))
        elif k == "item":
            o, deep = bool(p.get("ordered") and re.fullmatch(r"\d+[.)]", p.get("mark", ""))), min(8, p.get("depth", 0))
            start = int(re.match(r"\d+", p["mark"])[0]) if o else 0
            if o and not deep:
                if last and nums and start > 1 and start != count + 1:           # 1, 2, 4 on the page stays 1, 2, 4
                    nums.append((len(nums) + 2, start))
                count = count + 1 if last and start == 1 else start
            if o and not (last and nums and (start > 1 or deep or last.get("mark") == p["mark"])):
                nums.append((len(nums) + 2, start))
            i = nums[-1][0] if o and nums else 1
            if p.get("ordered") and not o:       # its own letter, no bullet
                par(words_([run(p["mark"])]) + "<w:r><w:tab/></w:r>" + words_(p["runs"]), "ListParagraph", f'<w:tabs><w:tab w:val="left" w:pos="{720 * (deep + 1)}"/></w:tabs><w:ind w:left="{720 * (deep + 1)}" w:hanging="360"/>', plain(p["runs"]))
                last = p
                continue
            par(words_(p["runs"]), "ListParagraph", f'<w:numPr><w:ilvl w:val="{deep}"/><w:numId w:val="{i}"/></w:numPr>', plain(p["runs"]))
        elif p.get("to") or p.get("tight"):
            if rtl and p["runs"] and not arabic.RTL.search(plain(p["runs"])):      # a phone number keeps its order
                p = {**p, "runs": [{**r, "t": f"\u202a{r['t']}\u202c"} for r in p["runs"]]}
            par(words_([{**r, "b": 1} for r in p["runs"]] if p.get("big") else p["runs"]).replace("<w:b/><w:bCs/>", '<w:b/><w:bCs/><w:sz w:val="32"/><w:szCs w:val="36"/>' if p.get("big") else "<w:b/><w:bCs/>"), "", f'{"<w:bidi/>" if rtl else "<!--bidi-->"}<w:spacing w:before="{240 if p.get("big") else 0}" w:after="{240 if p.get("big") else 20 if p.get("tight") else 140}"/><w:jc w:val="{ {"end": "right", "middle": "center", "both": "both"}.get(p.get("to"), "left")}"/>', plain(p["runs"]) or ("ا" if rtl else ""))
        elif k in ("par", "quote", "note"):
            par(words_(p["runs"]), {"par": "", "quote": "Quote", "note": "Note"}[k], text=plain(p["runs"]))
        elif k == "table":
            if label(d, p):
                par(words_([run(label(d, p))]), "Caption", "<w:keepNext/>")
            table(p)
        elif k == "figure":
            par(picture(p["image"], points=(p["box"][2] - p["box"][0]) if p.get("box") else None, alt=label(d, p)), "Picture")
            if label(d, p):
                par(words_([run(label(d, p))]), "Caption")
        elif k == "eq":
            tail = f'<w:r><w:tab/></w:r><w:r><w:t>({xml(p["num"])})</w:t></w:r>' if p.get("num") else ""
            tabs = '<w:tabs><w:tab w:val="center" w:pos="4680"/><w:tab w:val="right" w:pos="9360"/></w:tabs>'
            if p["latex"] and good(p["latex"]):
                f = maths.omml(p["latex"])
                par(f"<w:r><w:tab/></w:r>{f}{tail}", "", tabs) if tail else body.append(f"<w:p><m:oMathPara>{f}</m:oMathPara></w:p>")
            elif p.get("image"):
                par("<w:r><w:tab/></w:r>" + picture(p["image"], points=p["box"][2] - p["box"][0] if p.get("box") else None, alt=p["text"]) + tail, "", tabs)
            else:
                par(words_([run(p["latex"], code=1)]))
        elif k == "code":
            for l in p["text"].split("\n"):
                body.append(f'<w:p><w:pPr><w:pStyle w:val="Code"/></w:pPr><w:r><w:t xml:space="preserve">{xml(l.expandtabs(4))}</w:t></w:r></w:p>')
            body.append('<w:p><w:pPr><w:spacing w:after="80"/></w:pPr></w:p>')
        last = p if k == "item" else None
    if d.refs:
        par(words_([run(W["References"])]), "Heading1", text=W["References"])
        for r in d.refs:
            par(words_([run(f"[{r['n']}] " if r.get("n") else ""), run(r["x"])]), "Bibliography", text=r["x"])
    bullets = "".join(f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="{"•◦▪"[i % 3]}"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="{360 * i + 482}" w:hanging="284"/></w:pPr></w:lvl>' for i in range(9))
    figs = "".join(f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="{("decimal", "lowerLetter", "lowerRoman")[i % 3]}"/><w:lvlText w:val="%{i + 1}."/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="{360 * i + 482}" w:hanging="340"/></w:pPr></w:lvl>' for i in range(9))
    numbering = TOP + f'<w:numbering {NS}><w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>{bullets}</w:abstractNum><w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>{figs}</w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>' + "".join(f'<w:num w:numId="{i}"><w:abstractNumId w:val="1"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="{s}"/></w:lvlOverride></w:num>' for i, s in nums) + "</w:numbering>"
    kinds = {n.rsplit(".", 1)[1] for n in media}
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", TOP + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>' + "".join(f'<Default Extension="{k}" ContentType="image/{"jpeg" if k == "jpg" else k}"/>' for k in sorted(kinds))
                   + "".join(f'<Override PartName="/word/{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{t}+xml"/>' for n, t in (("document", "document.main"), ("styles", "styles"), ("numbering", "numbering"), ("settings", "settings"))) + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
        z.writestr("_rels/.rels", TOP + f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
        z.writestr("docProps/core.xml", _core(d))
        z.writestr("word/_rels/document.xml.rels", TOP + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(f'<Relationship Id="rId{i}" Type="{REL}/{n}" Target="{n}.xml"/>' for i, n in enumerate(("styles", "numbering", "settings"), 1)) + "".join(f'<Relationship Id="{i}" Type="{REL}/{k}" Target={quoteattr(xml(t))}{" TargetMode=" + chr(34) + "External" + chr(34) if o else ""}/>' for i, k, t, o in rels) + "</Relationships>")
        z.writestr("word/styles.xml", _styles(rtl))
        z.writestr("word/numbering.xml", numbering)
        z.writestr("word/settings.xml", TOP + f'<w:settings {NS}><w:zoom w:percent="100"/><w:defaultTabStop w:val="720"/><w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>')
        size = '<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>' if d.wide or d.land else '<w:pgSz w:w="11906" w:h="16838"/>'
        frame = '<w:pgBorders w:offsetFrom="page">' + "".join(f'<w:{e} w:val="thinThickSmallGap" w:sz="18" w:space="24" w:color="8A6A2C"/>' for e in ("top", "left", "bottom", "right")) + '</w:pgBorders><w:vAlign w:val="center"/>' if d.wide else ""
        z.writestr("word/document.xml", TOP + f'<w:document {NS}><w:body>{"".join(body)}<w:sectPr>{size}<w:pgMar w:top="1247" w:right="1247" w:bottom="1247" w:left="1247" w:header="708" w:footer="708" w:gutter="0"/>{frame}{"<w:bidi/>" if rtl else ""}</w:sectPr></w:body></w:document>')
        for n in media:
            z.writestr(f"word/media/{n}", d.images[n])
    return lost


def _core(d) -> str:
    return TOP + f'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>{xml(d.title)}</dc:title><dc:creator>{xml(", ".join(d.authors))}</dc:creator><cp:keywords>{xml(", ".join(d.keywords))}</cp:keywords></cp:coreProperties>'


# ---------------------------------------------------------------- PowerPoint

PN = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
SW, SH = 12192000, 6858000


def _theme(name) -> str:
    c = lambda n, v: f'<a:{n}><a:srgbClr val="{v}"/></a:{n}>'
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    line = '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
    return TOP + f'<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="{name}"><a:themeElements><a:clrScheme name="{name}">{c("dk1", "1F2421")}{c("lt1", "FFFFFF")}{c("dk2", "24433B")}{c("lt2", "F3F6F4")}{c("accent1", "0B6B57")}{c("accent2", "C98216")}{c("accent3", "A63A6A")}{c("accent4", "3B74C9")}{c("accent5", "5C645F")}{c("accent6", "8A6A3A")}{c("hlink", "0B6B57")}{c("folHlink", "5C645F")}</a:clrScheme><a:fontScheme name="{name}"><a:majorFont><a:latin typeface="Cambria"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme><a:fmtScheme name="{name}"><a:fillStyleLst>{fill * 3}</a:fillStyleLst><a:lnStyleLst>{line * 3}</a:lnStyleLst><a:effectStyleLst>{"<a:effectStyle><a:effectLst/></a:effectStyle>" * 3}</a:effectStyleLst><a:bgFillStyleLst>{fill * 3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'


GROUP = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
MAP = '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'


def _box(i, name, ph, x, y, w, h, inner="<a:p><a:endParaRPr/></a:p>", fit="") -> str:
    place = f"<a:xfrm><a:off x=\"{x}\" y=\"{y}\"/><a:ext cx=\"{w}\" cy=\"{h}\"/></a:xfrm>" if w else ""
    return f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{name}"/><p:cNvSpPr>{"<a:spLocks noGrp=" + chr(34) + "1" + chr(34) + "/>" if ph else ""}</p:cNvSpPr><p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:spPr>{place}{"" if ph else "<a:prstGeom prst=" + chr(34) + "rect" + chr(34) + "><a:avLst/></a:prstGeom>"}</p:spPr><p:txBody><a:bodyPr{"" if ph else " wrap=" + chr(34) + "square" + chr(34)}>{fit}</a:bodyPr><a:lstStyle/>{inner}</p:txBody></p:sp>'


def pptx(d: Doc, target: Path, sentences=None, **_) -> list:
    """One slide or more for each section. What does not fit on a slide goes to its notes, so nothing is lost."""
    slides, rtl, links = [], d.lang == "ar", {}
    base = least(d)

    def say(runs, lv=0, bullet=True, size=0):
        t = plain(runs)
        side = ' algn="r" rtl="1"' if arabic.is_rtl(t) else ""
        out = f'<a:p><a:pPr{f" lvl={chr(34)}{lv}{chr(34)}" if lv else ""}{side}{"" if bullet else " marL=" + chr(34) + "0" + chr(34) + " indent=" + chr(34) + "0" + chr(34)}>{"" if bullet else "<a:buNone/>"}</a:pPr>'
        for r in runs:
            if r.get("math"):
                try:
                    out += "<!--m-->" + re.sub(r"<w:rPr>.*?</w:rPr>", f'<a:rPr lang="en-US"{f" sz={chr(34)}{size}{chr(34)}" if size else ""}><a:latin typeface="Cambria Math"/></a:rPr>', f'<a14:m>{maths.omml(r["t"])}</a14:m>') + "<!--or-->" + f'<a:r><a:rPr/><a:t>{xml(maths.said(r["t"]))}</a:t></a:r>' + "<!--/m-->"
                    continue
                except maths.Unknown:
                    pass
            x = xml(maths.said(r["t"]) if r.get("math") else r["t"])
            go = f'<a:hlinkClick r:id="@{links.setdefault(r["href"], len(links))}@"/>' if r.get("href") else ""
            a = (f' sz="{size}"' if size else "") + (' b="1"' if r.get("b") else "") + (' i="1"' if r.get("i") else "") + (' baseline="30000"' if r.get("sup") else ' baseline="-25000"' if r.get("sub") else "")
            out += f"<a:r><a:rPr{a}>{go}</a:rPr><a:t>{x}</a:t></a:r>" if go else f"<a:r><a:rPr{a}/><a:t>{x}</a:t></a:r>"
        return out + "</a:p>"
    # what each slide says
    sections, cur = [], {"title": [run(d.title)], "parts": [], "level": 0}
    for p in d.parts:
        if p["k"] == "head" and p["level"] <= base + 1:
            sections.append(cur)
            cur = {"title": p["runs"], "parts": [], "level": p["level"]}
        else:
            cur["parts"].append(p)
    sections.append(cur)
    first = sections[0]
    slides.append({"kind": "title", "title": [run(d.title)], "sub": ", ".join(d.authors[:12]) + (f", {d.year}" if d.year and d.authors else ""), "note": [f"{words(d)['Keywords']}: {', '.join(d.keywords)}"] if d.keywords else []})
    if d.abstract:
        sections.insert(1 if first["parts"] else 0, {"title": [run(words(d)["Abstract"])], "parts": [{"k": "par", "runs": [run(d.abstract)]}], "level": 1})
    for s in sections:
        if not s["parts"]:
            if s is not first and s["level"] == base:
                slides.append({"kind": "part", "title": s["title"], "note": []})
            continue
        lines, note = [], []
        title = s["title"]

        def push():
            if lines or note:
                slides.append({"kind": "text", "title": title, "lines": list(lines), "note": list(note)})
                lines.clear()
                note.clear()
        room = 0
        for p in s["parts"]:
            k = p["k"]
            if k in ("par", "quote", "item", "head", "note"):
                t = plain(p["runs"])
                short = [(p["runs"], p.get("depth", 0))] if k == "item" and len(t) < 260 or len(t) < 170 else [([run(x)], 0) for x in _best(t, sentences)]
                if short and plain(short[0][0]) != t:
                    note.append(t)
                need = sum(1 + len(plain(r)) // 85 for r, _ in short)
                if room + need > 11 and lines:
                    push()
                    room = 0
                lines += [([dict(x, b=1) if k == "head" else x for x in r], lv) for r, lv in short]
                room += need
            elif k == "code":
                push()
                room = 0
                rows = p["text"].split("\n")
                slides.append({"kind": "code", "title": title, "text": "\n".join(rows[:22]), "note": [p["text"]] if len(rows) > 22 else []})
            elif k == "eq":
                lines.append(([run(p["latex"], math=1)] + ([run(f"   ({p['num']})")] if p.get("num") else []), 0)) if p["latex"] and good(p["latex"]) else slides.append({"kind": "figure", "title": title, "image": p["image"], "cap": f"({p['num']})" if p.get("num") else "", "note": []}) if p.get("image") else note.append(p["latex"])
                room += 1
            elif k == "figure":
                push()
                room = 0
                slides.append({"kind": "figure", "title": title, "image": p["image"], "cap": label(d, p), "note": []})
            elif k == "table":
                push()
                room = 0
                h, rows = p.get("head", 1), p["rows"]
                for a in range(h, max(len(rows), h + 1), 12):
                    if a > h + 60:
                        note_ = [" | ".join(r) for r in rows[a:]]
                        slides[-1]["note"] += note_
                        break
                    slides.append({"kind": "table", "title": title, "rows": rows[:h] + rows[a:a + 12], "head": h, "cap": label(d, p), "spans": [x for x in p.get("spans") or [] if x[0] + x[2] <= h or len(rows) <= h + 12], "note": []})
        push()
    if d.refs:
        for a in range(0, len(d.refs), 8):
            slides.append({"kind": "text", "title": [run(words(d)["References"])], "small": 1, "bare": 1, "lines": [([run(((f"[{r['n']}] " if r.get("n") else "") + r["x"])[:330])], 0) for r in d.refs[a:a + 8]], "note": [r["x"] for r in d.refs[a:a + 8] if len(r["x"]) > 320]})
    pics: dict = {}
    out, notes = [], {}
    for n, s in enumerate(slides, 1):
        rel, inner = [("slideLayout", f"../slideLayouts/slideLayout{1 if s['kind'] in ('title', 'part') else 2}.xml")], ""
        t = say(s["title"], bullet=True).replace("<a:pPr", "<a:pPr", 1)
        if s["kind"] in ("title", "part"):
            inner = _box(2, "Title", '<p:ph type="ctrTitle"/>', 0, 0, 0, 0, t)
            if s.get("sub"):
                inner += _box(3, "Subtitle", '<p:ph type="subTitle" idx="1"/>', 0, 0, 0, 0, say([run(s["sub"])]))
        else:
            inner = _box(2, "Title", '<p:ph type="title"/>', 0, 0, 0, 0, t, "<a:normAutofit/>")
        if s["kind"] == "text":
            size = 1200 if s.get("small") else 1600 if sum(len(plain(r)) for r, _ in s["lines"]) > 750 else 0
            inner += _box(3, "Text", '<p:ph idx="1"/>', 0, 0, 0, 0, "".join(say(r, lv, not s.get("bare"), size) for r, lv in s["lines"]) or "<a:p><a:endParaRPr/></a:p>", "<a:normAutofit/>")
        elif s["kind"] == "code":
            inner += _box(3, "Code", "", 609600, 1500000, 10972800, 4900000, "".join(f'<a:p><a:pPr algn="l"/><a:r><a:rPr sz="1200"><a:latin typeface="Consolas"/><a:cs typeface="Consolas"/></a:rPr><a:t>{xml(l.expandtabs(4)[:150])}</a:t></a:r></a:p>' if l.strip() else "<a:p><a:endParaRPr sz=\"1200\"/></a:p>" for l in s["text"].split("\n")))
        elif s["kind"] == "figure":
            pics.setdefault(s["image"], len(pics) + 1)
            rel.append(("image", f"../media/{s['image']}"))
            w, h = size_of(d.images[s["image"]])
            tall = 4300000 if s["cap"] else 4900000
            k = min(10972800 / w, tall / h, 12700)
            cx, cy = int(w * k), int(h * k)
            inner += f'<p:pic><p:nvPicPr><p:cNvPr id="4" name="Picture" descr={quoteattr(xml(s["cap"])[:400])}/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="rId2"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm><a:off x="{(SW - cx) // 2}" y="{1480000 + (tall - cy) // 2}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
        elif s["kind"] == "table":
            rows, w, figures = s["rows"], len(s["rows"][0]), _figures(s)
            want = [max(3, min(40, max(len(r[c]) for r in rows))) for c in range(w)]
            wide = [int(10972800 * v / sum(want)) for v in want]
            size = 1400 if w < 6 and len(rows) < 9 else 1100 if w < 10 else 900
            spans = {(a, b): (x, y) for a, b, x, y in s["spans"]}
            under = {(a + i, b + j): (i, j) for a, b, x, y in s["spans"] for i in range(x) for j in range(y) if i or j}
            tr = ""
            for r, row in enumerate(rows):
                tr += f'<a:tr h="{370000 if size > 1200 else 300000}">'
                for c, v in enumerate(row):
                    more = "".join(f' {k}="{q}"' for k, q in zip(("rowSpan", "gridSpan"), spans.get((r, c), ())) if q > 1) + ("".join((' vMerge="1"' if i else "", ' hMerge="1"' if j else "")) if (i := under.get((r, c), (0, 0))[0]) | (j := under.get((r, c), (0, 0))[1]) else "")
                    ln = lambda e, z, q="1F2421": f'<a:{e} w="{z}"><a:solidFill><a:srgbClr val="{q}"/></a:solidFill></a:{e}>'
                    edge = '<a:lnL w="0"><a:noFill/></a:lnL><a:lnR w="0"><a:noFill/></a:lnR>' + (ln("lnT", 15875) if not r else ln("lnT", 6350, "D6DBD7")) + (ln("lnB", 9525) if r == s["head"] - 1 else ln("lnB", 15875) if r == len(rows) - 1 else ln("lnB", 6350, "D6DBD7"))
                    num = c in figures
                    side = ' algn="r"' if num or arabic.is_rtl(v) else ""
                    way = ' rtl="1"' if arabic.is_rtl(v) else ""
                    bold = ' b="1"' if r < s["head"] else ""
                    tr += f'<a:tc{more}><a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr{side}{way}/>' + (f'<a:r><a:rPr sz="{size}"{bold}><a:latin typeface="+mn-lt"/><a:cs typeface="+mn-cs"/></a:rPr><a:t>{xml(v[:400])}</a:t></a:r>' if v else f'<a:endParaRPr sz="{size}"/>') + f'</a:p></a:txBody><a:tcPr marL="68580" marR="68580" marT="34290" marB="34290">{edge}<a:noFill/></a:tcPr></a:tc>'
                tr += "</a:tr>"
            way = ' rtl="1"' if arabic.is_rtl(" ".join(rows[0])) else ""
            inner += f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="4" name="Table"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="609600" y="{1980000 if s["cap"] else 1500000}"/><a:ext cx="{sum(wide)}" cy="{len(rows) * 340000}"/></p:xfrm><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr firstRow="1"{way}/><a:tblGrid>{"".join(f"<a:gridCol w={chr(34)}{v}{chr(34)}/>" for v in wide)}</a:tblGrid>{tr}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>'
        if s.get("cap"):
            inner += _box(5, "Caption", "", 609600, 1430000 if s["kind"] == "table" else 5930000, 10972800, 460000 if s["kind"] == "table" else 640000, say([run(s["cap"][:300])], bullet=False, size=1300).replace("<a:pPr", '<a:pPr algn="ctr"' if not arabic.is_rtl(s["cap"]) else "<a:pPr", 1), "<a:normAutofit/>")
            if len(s["cap"]) > 300:
                s["note"].append(s["cap"])
        if s["note"]:
            notes[n] = "".join(f"<a:p><a:r><a:rPr/><a:t>{xml(t)}</a:t></a:r></a:p>" for t in s["note"])
            rel.append(("notesSlide", f"../notesSlides/notesSlide{n}.xml"))
        for u, i in links.items():
            if f'r:id="@{i}@"' in inner:
                rel.append(("hyperlink", u))
                inner = inner.replace(f'r:id="@{i}@"', f'r:id="rId{len(rel)}"')
        inner = re.sub(r"<p:sp>(?:(?!</p:sp>).)*<!--m-->.*?</p:sp>", _either, inner, flags=re.S)
        out.append((TOP + f"<p:sld {PN}><p:cSld><p:spTree>{GROUP}{inner}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>", rel))
    lv = lambda sz, i, sign: f'<a:lvl{i}pPr marL="{285750 * i}" indent="-285750" algn="l" defTabSz="914400" rtl="0" eaLnBrk="1" latinLnBrk="0" hangingPunct="1"><a:lnSpc><a:spcPct val="100000"/></a:lnSpc><a:spcBef><a:spcPts val="{900 - 200 * min(i, 3)}"/></a:spcBef><a:buFont typeface="Arial"/><a:buChar char="{sign}"/><a:defRPr sz="{sz}" kern="1200"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl{i}pPr>'
    ts = '<a:lvl1pPr algn="l" defTabSz="914400" rtl="0" eaLnBrk="1" latinLnBrk="0" hangingPunct="1"><a:lnSpc><a:spcPct val="95000"/></a:lnSpc><a:spcBef><a:spcPct val="0"/></a:spcBef><a:buNone/><a:defRPr sz="3000" b="1" kern="1200"><a:solidFill><a:schemeClr val="tx2"/></a:solidFill><a:latin typeface="+mj-lt"/><a:ea typeface="+mj-ea"/><a:cs typeface="+mj-cs"/></a:defRPr></a:lvl1pPr>'
    main = _box(2, "Title", '<p:ph type="title"/>', 609600, 380000, 10972800, 960000).replace("<a:bodyPr>", '<a:bodyPr vert="horz" lIns="0" tIns="0" rIns="0" bIns="0" anchor="b">') + _box(3, "Text", '<p:ph type="body" idx="1"/>', 609600, 1500000, 10972800, 4900000).replace("<a:bodyPr>", '<a:bodyPr vert="horz" lIns="0" tIns="0" rIns="0" bIns="0">')
    master = TOP + f'<p:sldMaster {PN}><p:cSld><p:bg><p:bgPr><a:solidFill><a:schemeClr val="bg1"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>{GROUP}{main}</p:spTree></p:cSld>{MAP}<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/><p:sldLayoutId id="2147483650" r:id="rId2"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle>{ts}</p:titleStyle><p:bodyStyle>{"".join(lv(z, i, "•–•–•"[i - 1]) for i, z in enumerate((2000, 1800, 1600, 1400, 1400), 1))}</p:bodyStyle><p:otherStyle><a:lvl1pPr><a:defRPr sz="1800"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl1pPr></p:otherStyle></p:txStyles></p:sldMaster>'
    lay = lambda kind, name, inner: TOP + f'<p:sldLayout {PN} type="{kind}" preserve="1"><p:cSld name="{name}"><p:spTree>{GROUP}{inner}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'
    one = lay("title", "Title", _box(2, "Title", '<p:ph type="ctrTitle"/>', 1219200, 1900000, 9753600, 1700000).replace("<a:lstStyle/>", '<a:lstStyle><a:lvl1pPr algn="l"><a:defRPr sz="4000" b="1"/></a:lvl1pPr></a:lstStyle>', 1).replace("<a:bodyPr>", '<a:bodyPr anchor="b">', 1) + _box(3, "Subtitle", '<p:ph type="subTitle" idx="1"/>', 1219200, 3800000, 9753600, 1300000).replace("<a:lstStyle/>", '<a:lstStyle><a:lvl1pPr marL="0" indent="0" algn="l"><a:buNone/><a:defRPr sz="2000"><a:solidFill><a:schemeClr val="accent5"/></a:solidFill></a:defRPr></a:lvl1pPr></a:lstStyle>', 1))
    two = lay("obj", "Title and content", _box(2, "Title", '<p:ph type="title"/>', 0, 0, 0, 0) + _box(3, "Content", '<p:ph idx="1"/>', 0, 0, 0, 0))
    ext = ' TargetMode="External"'
    R = lambda rows: TOP + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(f'<Relationship Id="rId{i}" Type="{REL}/{k}" Target={quoteattr(xml(t))}{ext if k == "hyperlink" else ""}/>' for i, (k, t) in enumerate(rows, 1)) + "</Relationships>"
    N = len(slides)
    top = [("slideMaster", "slideMasters/slideMaster1.xml"), *(("slide", f"slides/slide{n}.xml") for n in range(1, N + 1)), *([("notesMaster", "notesMasters/notesMaster1.xml")] if notes else []), ("theme", "theme/theme1.xml")]
    pres = TOP + f'<p:presentation {PN} saveSubsetFonts="1"{" rtl=" + chr(34) + "1" + chr(34) if rtl else ""}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>' + (f'<p:notesMasterIdLst><p:notesMasterId r:id="rId{N + 2}"/></p:notesMasterIdLst>' if notes else "") + "<p:sldIdLst>" + "".join(f'<p:sldId id="{255 + n}" r:id="rId{n + 1}"/>' for n in range(1, N + 1)) + f'</p:sldIdLst><p:sldSz cx="{SW}" cy="{SH}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>'
    parts = {"ppt/presentation.xml": (pres, "presentation.main"), "ppt/slideMasters/slideMaster1.xml": (master, "slideMaster"), "ppt/slideLayouts/slideLayout1.xml": (one, "slideLayout"), "ppt/slideLayouts/slideLayout2.xml": (two, "slideLayout")}
    for n, (x, _) in enumerate(out, 1):
        parts[f"ppt/slides/slide{n}.xml"] = (x, "slide")
    if notes:
        slide_place = '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide"/><p:cNvSpPr><a:spLocks noGrp="1" noRot="1" noChangeAspect="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldImg"/></p:nvPr></p:nvSpPr><p:spPr>{}</p:spPr></p:sp>'
        parts["ppt/notesMasters/notesMaster1.xml"] = (TOP + f'<p:notesMaster {PN}><p:cSld><p:bg><p:bgPr><a:solidFill><a:schemeClr val="bg1"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>{GROUP}{slide_place.format("<a:xfrm><a:off x=" + chr(34) + "685800" + chr(34) + " y=" + chr(34) + "1143000" + chr(34) + "/><a:ext cx=" + chr(34) + "5486400" + chr(34) + " cy=" + chr(34) + "3086100" + chr(34) + "/></a:xfrm><a:prstGeom prst=" + chr(34) + "rect" + chr(34) + "><a:avLst/></a:prstGeom>")}{_box(3, "Notes", "<p:ph type=" + chr(34) + "body" + chr(34) + " idx=" + chr(34) + "1" + chr(34) + "/>", 685800, 4400550, 5486400, 3600450)}</p:spTree></p:cSld>{MAP}</p:notesMaster>', "notesMaster")
        for n, t in notes.items():
            parts[f"ppt/notesSlides/notesSlide{n}.xml"] = (TOP + f'<p:notes {PN}><p:cSld><p:spTree>{GROUP}{slide_place.format("")}{_box(3, "Notes", "<p:ph type=" + chr(34) + "body" + chr(34) + " idx=" + chr(34) + "1" + chr(34) + "/>", 0, 0, 0, 0, t)}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>', "notesSlide")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        kinds = {n.rsplit(".", 1)[1] for n in pics}
        z.writestr("[Content_Types].xml", TOP + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>' + "".join(f'<Default Extension="{k}" ContentType="image/{"jpeg" if k == "jpg" else k}"/>' for k in sorted(kinds))
                   + "".join(f'<Override PartName="/{n}" ContentType="application/vnd.openxmlformats-officedocument.presentationml.{t}+xml"/>' for n, (_, t) in parts.items()) + "".join(f'<Override PartName="/ppt/theme/theme{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>' for i in range(1, 3 if notes else 2)) + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
        z.writestr("_rels/.rels", TOP + f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="ppt/presentation.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
        z.writestr("docProps/core.xml", _core(d))
        for n, (x, _) in parts.items():
            z.writestr(n, x)
        z.writestr("ppt/_rels/presentation.xml.rels", R(top))
        z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", R([("slideLayout", "../slideLayouts/slideLayout1.xml"), ("slideLayout", "../slideLayouts/slideLayout2.xml"), ("theme", "../theme/theme1.xml")]))
        for i in (1, 2):
            z.writestr(f"ppt/slideLayouts/_rels/slideLayout{i}.xml.rels", R([("slideMaster", "../slideMasters/slideMaster1.xml")]))
        z.writestr("ppt/theme/theme1.xml", _theme("Papershelf"))
        for n, (_, rel) in enumerate(out, 1):
            z.writestr(f"ppt/slides/_rels/slide{n}.xml.rels", R(rel))
        if notes:
            z.writestr("ppt/theme/theme2.xml", _theme("Notes"))
            z.writestr("ppt/notesMasters/_rels/notesMaster1.xml.rels", R([("theme", "../theme/theme2.xml")]))
            for n in notes:
                z.writestr(f"ppt/notesSlides/_rels/notesSlide{n}.xml.rels", R([("notesMaster", "../notesMasters/notesMaster1.xml"), ("slide", f"../slides/slide{n}.xml")]))
        for n in pics:
            z.writestr(f"ppt/media/{n}", d.images[n])
    return ["Each slide shows the main sentences. The whole text is in the notes under the slides."] if notes else []


def _either(m) -> str:
    """Real equations for PowerPoint 2010 and later, the same in signs for other programs."""
    new, old = re.sub(r"<!--or-->.*?<!--/m-->|<!--m-->", "", m[0], flags=re.S), re.sub(r"<!--m-->.*?<!--or-->|<!--/m-->", "", m[0], flags=re.S)
    return f'<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><mc:Choice xmlns:a14="http://schemas.microsoft.com/office/drawing/2010/main" xmlns:m="{maths.M}" Requires="a14">{new}</mc:Choice><mc:Fallback>{old}</mc:Fallback></mc:AlternateContent>'


def _best(t: str, pick=None) -> list[str]:
    """The sentences of a long paragraph worth a line on a slide, as they are written."""
    ss = [s.strip() for s in re.split(r"(?<=[.!?؟])\s+(?=[A-ZÀ-Þ0-9«“\"(\u0621-\u064a])", t) if len(s.split()) > 3]
    if not ss:
        return [t[:220]]
    if pick:
        ss = pick(ss)
    else:
        ss = ss[:1] if len(ss) < 4 else [ss[0], max(ss[1:], key=lambda s: len(re.findall(r"\d", s)) + 3 * bool(re.search(r"\b(we (?:propose|show|find)|results?|conclu|because|therefore|nous|donc|ainsi)\b", s, re.I)) - len(s) / 90)]
    return [s if len(s) < 260 else s[:s.rfind(" ", 0, 250)] + " …" for s in ss]


# ---------------------------------------------------------------- LaTeX

_MARKS = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#", "%": r"\%", "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}"}


def _escaped(t: str) -> str:
    """For XeLaTeX, which knows every letter."""
    return "".join(_MARKS.get(c, c) for c in t)


def tex_run(runs, lost, rtl=False) -> str:
    from .latex import esc
    out = ""
    e = _escaped if rtl else (lambda t: esc(t, lost))
    for r in runs:
        if r.get("math"):
            out += f"${r['t'].strip()}$"
            continue
        t = r["t"]
        a, b = re.match(r"\s*", t)[0], re.search(r"\s*$", t)[0]
        c = e(t.strip())
        if not c:
            out += " " if t else ""
            continue
        for k, w in (("code", "texttt"), ("sup", "textsuperscript"), ("sub", "textsubscript"), ("i", "emph"), ("b", "textbf")):
            if r.get(k):
                c = f"\\{w}{{{c}}}"
        if r.get("href"):
            u = r["href"].replace("%", "\\%").replace("#", "\\#")
            c = f"\\url{{{u}}}" if r["href"] == t.strip() else f"\\href{{{u}}}{{{c}}}"
        out += (" " if a else "") + c + (" " if b else "")
    return re.sub(r"(?<!\\)\$\$", "${}$", out)


def tex_table(p, lost=None, rtl=False) -> str:
    from .latex import Exporter
    x = Exporter.__new__(Exporter)
    from collections import Counter
    x.lost = lost if lost is not None else Counter()
    if rtl:
        x._cell = _escaped
    t = x._tabular(p["rows"], p.get("spans") or [], p.get("head", 1) or 0)
    return t.replace("% Read automatically from the PDF. Compare it with the picture of the same name.\n", "")


def tex(d: Doc, target: Path, **_) -> list:
    from collections import Counter

    from .latex import compile_tex, engine, esc
    lost, rtl, base = Counter(), d.lang == "ar" or bool(arabic.RTL.search(d.text())), least(d)
    r = lambda runs: tex_run(runs, lost, rtl)
    book = d.kind == "Book"
    names = (["chapter"] if book else []) + ["section", "subsection", "subsubsection", "paragraph", "subparagraph"]
    heads = [plain(p["runs"]) for p in d.of("head")]
    numbered = sum(bool(re.match(r"\d+(?:\.\d+)*\.?\s", h)) for h in heads) > .6 * max(1, len(heads))
    out, lists, seen = [], [], set()
    keys = {q["n"]: f"r{i}" for i, q in enumerate(d.refs, 1) if q.get("n")}

    def cited(t):
        def one(m):
            n = []
            for part in m[1].split(","):
                g = re.fullmatch(r"\s*(\d+)\s*(?:--|–|-)\s*(\d+)\s*", part)
                n += map(str, range(int(g[1]), min(int(g[2]), int(g[1]) + 40) + 1)) if g else [part.strip()]
            return "\\cite{" + ",".join(keys[x] for x in n) + "}" if n and all(x in keys for x in n) else m[0]
        return "".join(x if x.startswith("$") else re.sub(r"\[(\d{1,3}(?:\s*(?:,|--|–|-)\s*\d{1,3})*)\]", one, x) for x in re.split(r"(\$[^$]*\$)", t)) if keys else t

    def shut(n=0):
        while len(lists) > n:
            out.append("  " * (len(lists) - 1) + f"\\end{{{lists.pop()}}}")
    for p in d.parts:
        k = p["k"]
        if k == "item":
            deep, env = min(p.get("depth", 0), len(lists), 3) + 1, "enumerate" if p.get("ordered") else "itemize"
            shut(deep)
            if len(lists) == deep and lists[-1] != env:
                shut(deep - 1)
            if len(lists) < deep:
                out.append("  " * len(lists) + f"\\begin{{{env}}}")
                lists.append(env)
            t = cited(r(p["runs"]))
            out.append("  " * len(lists) + "\\item" + (f"[{esc(p['mark'], lost)}]" if env == "enumerate" else "") + (" {}" if t.startswith("[") else " ") + t)
            continue
        if lists:
            shut()
            out.append("")
        if k == "head":
            t, lv = p["runs"], min(len(names) - 1, p["level"] - base)
            words_ = plain(t)
            if numbered and (m := re.match(r"\d+(?:\.\d+)*\.?\s+", words_)) and not t[0].get("math"):
                t = [dict(t[0], t=re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", t[0]["t"])), *t[1:]]
                star = ""
            else:
                star = "*" if numbered else ""
            x = r(t).strip()
            if "$" in x:
                x = re.sub(r"\$([^$]*)\$", lambda m: r"\texorpdfstring{$" + m[1] + "$}{" + re.sub(r"\\\w+\s?|[{}^_\\]", "", m[1]) + "}", x)
            out += [f"\\{names[lv]}{star}{{{x}}}", ""]
        elif k in ("par", "note", "quote"):
            t = cited(r(p["runs"]))
            out += [f"\\begin{{quote}}{t}\\end{{quote}}" if k == "quote" else f"{{\\footnotesize {t}\\par}}" if k == "note" else t, ""]
        elif k == "table":
            n = f"\\renewcommand{{\\thetable}}{{{esc(p['num'])}}}" if p.get("num") else ""
            cap = f"\\caption{{{cited(r([run(p['caption'])]))}}}" if p.get("caption") else ""
            long = len(p["rows"]) > 45
            if long:
                x = tex_table(p, lost, rtl)
                cols = re.search(r"\\begin\{tabular\}\{(\w+)\}", x)[1]
                inner = x[x.index("\\toprule"):x.index("\\end{tabular}")]
                out += [f"{{\\small {n}\n\\begin{{longtable}}{{{cols}}}\n{cap + chr(92) * 2 if cap else ''}\n  {inner}\\end{{longtable}}}}", ""]
            else:
                out += [f"\\begin{{table}}[!htbp]\n\\centering {n}\n{cap}\n{tex_table(p, lost, rtl)}" + (f"\\label{{tab:{p['num']}}}\n" if p.get("num") and ("t", p["num"]) not in seen else "") + "\\end{table}", ""]
                seen.add(("t", p.get("num")))
        elif k == "figure":
            w, _h = size_of(d.images[p["image"]])
            wide = f"{min(1, (p['box'][2] - p['box'][0]) / 455):.2f}" if p.get("box") else f"{min(1, w / 1100):.2f}"
            n = f"\\renewcommand{{\\thefigure}}{{{esc(p['num'])}}}" if p.get("num") else ""
            out += [f"\\begin{{figure}}[!htbp]\n\\centering {n}\n\\includegraphics[width={wide}\\linewidth,height=.8\\textheight,keepaspectratio]{{images/{p['image']}}}\n" + (f"\\caption{{{cited(r([run(p['caption'])]))}}}\n" if p.get("caption") else "") + (f"\\label{{fig:{p['num']}}}\n" if p.get("num") and ("f", p["num"]) not in seen else "") + "\\end{figure}", ""]
            seen.add(("f", p.get("num")))
        elif k == "eq":
            tag = f"\\tag{{{esc(p['num'])}}}" if p.get("num") else ""
            if p["latex"]:
                f = p["latex"].strip()
                f = re.sub(r"\n\s*\n", "\n", f)
                f = f"\\begin{{gathered}}{f}\\end{{gathered}}" if "\\\\" in f and "\\begin" not in f else f
                out += [f"\\begin{{equation*}}\n{f}{tag}\n\\end{{equation*}}", ""]
            elif p.get("image"):
                w = f"{p['box'][2] - p['box'][0]:.0f}pt" if p.get("box") else ".6\\linewidth"
                out += [f"\\begin{{equation*}}\n\\vcenter{{\\hbox{{\\includegraphics[width={w}]{{images/{p['image']}}}}}}}{tag}\n\\end{{equation*}}", ""]
        elif k == "code":
            t = p["text"] if rtl else "".join(c if " " <= c < "\x7f" or c in "\n\t" else {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-", "→": "->", "…": "...", "é": "e", "è": "e", "à": "a", "ê": "e", "ç": "c", "ù": "u", "ô": "o", "î": "i"}.get(c, "?") for c in p["text"])
            out += ["\\begin{lstlisting}\n" + t.replace("\\end{lstlisting}", "\\end {lstlisting}") + "\n\\end{lstlisting}", ""]
    shut()
    fr = d.lang == "fr"
    if rtl:
        lang = ["% Compile with XeLaTeX or LuaLaTeX: pdfLaTeX cannot write Arabic.", "% !TeX program = xelatex", f"\\documentclass[11pt,a4paper]{{{'report' if book else 'article'}}}", "\\usepackage[margin=2.4cm]{geometry}", "\\usepackage{amsmath,amssymb,graphicx,booktabs,multirow,longtable,array,calc,listings}", "\\usepackage[hidelinks]{hyperref}", "\\usepackage{fontspec,polyglossia}",
                f"\\setmainlanguage{{{'arabic' if d.lang == 'ar' else 'french' if fr else 'english'}}}\\setotherlanguage{{{'english' if d.lang == 'ar' else 'arabic'}}}", "\\setmainfont{Amiri}[Path=./fonts/,Extension=.ttf,UprightFont=*-Regular,BoldFont=*-Bold]", "\\newfontfamily\\arabicfont{Amiri}[Path=./fonts/,Extension=.ttf,UprightFont=*-Regular,BoldFont=*-Bold,Script=Arabic]", "\\setmonofont{DejaVuSansMono}[Path=./fonts/,Extension=.ttf]", "\\newfontfamily\\arabicfonttt{DejaVuSansMono}[Path=./fonts/,Extension=.ttf]", "\\lstset{basicstyle=\\ttfamily\\small,breaklines=true}"]
    else:
        lang = [f"\\documentclass[11pt,a4paper]{{{'report' if book else 'article'}}}", "\\usepackage[T1]{fontenc}", "\\usepackage[utf8]{inputenc}", "\\usepackage{lmodern,textcomp}", f"\\usepackage[{ {'fr': 'french', 'es': 'spanish', 'de': 'ngerman', 'it': 'italian'}.get(d.lang, 'english')}]{{babel}}".replace("[ ", "["), "\\usepackage[margin=2.4cm]{geometry}", "\\usepackage{amsmath,amssymb,graphicx,booktabs,multirow,longtable,array,calc,listings,microtype}", "\\usepackage[hidelinks,breaklinks]{hyperref}", "\\lstset{basicstyle=\\ttfamily\\small,breaklines=true,columns=fullflexible,keepspaces=true}"]
    e = lambda t: r([run(t)])
    whole = [f"% {d.name}", "% Made with Papershelf.", *lang, "\\emergencystretch=2em", *([] if numbered else ["\\setcounter{secnumdepth}{0}"]), "", f"\\title{{{e(d.title)}}}", "\\author{" + " \\and ".join(e(a) for a in d.authors) + "}", f"\\date{{{d.year or ''}}}", "", "\\begin{document}", "\\maketitle", ""]
    if d.abstract:
        whole += [("\\begin{abstract}\n" if not book else "\\section*{" + words(d)["Abstract"] + "}\n") + cited(e(d.abstract)) + ("\n\\end{abstract}" if not book else ""), ""]
    if d.keywords:
        whole += [f"\\noindent\\textbf{{{words(d)['Keywords']}:}} {e(', '.join(d.keywords))}", ""]
    whole += (["\\tableofcontents", ""] if book else []) + out
    if d.refs:
        whole += [f"\\begin{{thebibliography}}{{{'9' * len(str(len(d.refs)))}}}\n\\sloppy", *(f"\\bibitem{{r{i}}} {tex_run(_linked([run(q['x'])]), lost, rtl)}" for i, q in enumerate(d.refs, 1)), "\\end{thebibliography}"]
    whole += ["", "\\end{document}", ""]
    said = []
    with tempfile.TemporaryDirectory(prefix="papershelf-") as t:
        root = Path(t) / "x"
        (root / "images").mkdir(parents=True)
        (root / "main.tex").write_text(CLEAN.sub("", "\n".join(whole)), encoding="utf-8", newline="\n")
        if d.refs:
            (root / "references.bib").write_text(cite.bibtex(d.refs), encoding="utf-8", newline="\n")
        for n in used(d):
            (root / "images" / n).write_bytes(d.images[n]) if not n.endswith("gif") else None
        if rtl:
            (root / "fonts").mkdir()
            for f in ("Amiri-Regular.ttf", "Amiri-Bold.ttf", "DejaVuSansMono.ttf"):
                (root / "fonts" / f).write_bytes((HERE / "fonts" / f).read_bytes())
        if engine() and not rtl:
            pages, error = compile_tex(root)
            said.append(f"Compiled here: {pages} pages." if pages else f"It did not compile here: {error}")
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(root.rglob("*")):
                if f.is_file() and f.suffix not in (".aux", ".log", ".out", ".toc"):
                    z.write(f, f.relative_to(root).as_posix())
    if sum(lost.values()):
        said.append(f"{sum(lost.values())} sign(s) that LaTeX does not know are shown as [?].")
    if rtl:
        said.append("Arabic needs XeLaTeX: on Overleaf, choose it in the menu.")
    return said


def _linked(runs):
    from .parts import _linked as f
    return f(runs)


# ---------------------------------------------------------------- tables, JSON, PDF

def tables(d: Doc) -> list[dict]:
    return d.of("table")


def xlsx(d: Doc, target: Path, only=None, **_) -> list:
    """Every table on a sheet of its own. The numbers are numbers."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    from .sheets import _percent, number
    rows_ = only or tables(d)
    if not rows_:
        raise ValueError("There is no table in this file.")
    wb = Workbook()
    wb.remove(wb.active)
    names, line, wash = set(), Side(style="thin", color="D6DBD7"), PatternFill("solid", fgColor="F3F6F4")
    for i, p in enumerate(rows_, 1):
        name = re.sub(r"[\[\]:*?/\\']", " ", (f"{words(d)['Table']} {p['num']}" if p.get("num") else p.get("caption") or f"{words(d)['Table']} {i}"))[:28].strip() or f"Table {i}"
        base, n = name, 2
        while name.lower() in names:
            name, n = f"{base[:25]} {n}", n + 1
        names.add(name.lower())
        ws = wb.create_sheet(name)
        top = 1
        if p.get("caption") and p.get("num"):
            ws["A1"], top = label(d, p)[:900], 3
            ws["A1"].font = Font(bold=True)
        ws.sheet_view.rightToLeft = arabic.is_rtl(" ".join(p["rows"][0]))
        h = p.get("head", 1)
        for r, row in enumerate(p["rows"]):
            for c, v in enumerate(row):
                q = number(v) if r >= h else None
                pc = _percent(v) if r >= h and q is None else None
                cell = ws.cell(top + r, c + 1, q if q is not None else pc if pc is not None else (CLEAN.sub("", v)[:32000] or None))
                if isinstance(cell.value, str) and cell.value[:1] == "=":
                    cell.data_type = "s"
                if pc is not None:
                    cell.number_format = "0.00%" if "." in v or "," in v else "0%"
                if r < h:
                    cell.font, cell.fill, cell.border = Font(bold=True), wash, Border(bottom=Side(style="medium", color="1F2421"))
                elif len(p["rows"]) < 3000:
                    cell.border = Border(bottom=line)
                if len(v) > 40:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
        for r, c, a, b in p.get("spans") or []:
            if a * b > 1:
                ws.merge_cells(start_row=top + r, start_column=c + 1, end_row=top + r + a - 1, end_column=c + b)
        for c in range(len(p["rows"][0])):
            ws.column_dimensions[get_column_letter(c + 1)].width = min(60, max(8, 2 + max(len(r[c]) for r in p["rows"][:400])))
        ws.freeze_panes = ws.cell(top + h, 1) if h else None
    wb.save(target)
    left = len(re.findall(r"\w+", d.prose()))
    return ["Only the tables are here. The running text is left out."] if left > 40 else []


def table_csv(p) -> str:
    b = io.StringIO()
    csv.writer(b, lineterminator="\r\n").writerows(p["rows"])
    return b.getvalue()


def csv_(d: Doc, target: Path, **_) -> list:
    rows = tables(d)
    if not rows:
        raise ValueError("There is no table in this file.")
    if target.suffix == ".zip":
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            for i, p in enumerate(rows, 1):
                z.writestr(f"{table_name(p, i)}.csv", "\ufeff" + table_csv(p))
    else:
        target.write_text(table_csv(rows[0]), encoding="utf-8-sig", newline="")
    return ["Only the tables are here. The running text is left out."] if len(re.findall(r"\w+", d.prose())) > 40 else []


def table_name(p, i) -> str:
    from .spells import safe
    return safe(f"table {i:02d}" + (f" {p['caption']}" if p.get("caption") else ""), 60)


def whole_json(d: Doc, images=True) -> dict:
    """Everything in one file that Papershelf can turn back into a document."""
    clean = lambda p: {k: v for k, v in p.items() if v not in (None, "", []) or k in ("rows", "text", "latex")}
    v = {"format": "papershelf-document", "version": 1, "title": d.title, "authors": d.authors, "year": d.year, "abstract": d.abstract, "keywords": d.keywords, "doi": d.doi, "arxiv": d.arxiv, "kind": d.kind, "subject": d.subject, "language": d.lang, "source": d.name, "pages": d.pages or None,
         "content": [clean(p) for p in d.parts], "references": [{k: v for k, v in (("n", r.get("n")), ("title", r.get("t")), ("author", r.get("a")), ("year", r.get("year")), ("doi", r.get("doi")), ("arxiv", r.get("arxiv")), ("text", r["x"])) if v} for r in d.refs]}
    if images:
        v["images"] = {n: base64.b64encode(d.images[n]).decode() for n in dict.fromkeys([p["image"] for p in d.parts if p.get("image")])}
    return {k: x for k, x in v.items() if x not in (None, "")}


def json_(d: Doc, target: Path, **_) -> list:
    target.write_text(json.dumps(whole_json(d), ensure_ascii=False, indent=1), encoding="utf-8")
    return []


def pdf(d: Doc, target: Path, source: Path | None = None, **_) -> list:
    """Office files keep their exact pages when Word, PowerPoint or LibreOffice is here. The rest is printed by the browser."""
    from . import office, pdftext, studio
    if source and source.suffix.lower() in (".docx", ".doc", ".odt", ".rtf", ".pptx", ".ppt", ".odp"):
        with_ = office.to_pdf(source, target, source.suffix.lower() in (".pptx", ".ppt", ".odp"))
        if with_:
            return [f"The pages were made by {with_}, so they look as they do there."]
    with tempfile.TemporaryDirectory(prefix="papershelf-") as t:
        page = Path(t) / "page.html"
        html(d, page, printed=True)
        try:
            studio.print_page(page, target)
            try:
                pdftext.lines(target)
            except Exception:                   # a tidier text layer is a bonus
                pass
            return []
        except ValueError:
            _printed(d, target)
            return ["No browser was found to print it, so the formulas are written in one line."]


def _printed(d: Doc, target: Path) -> None:
    """Without any browser: the library's own printing."""
    from .press import Sheet, rich
    s, W = Sheet(d.title, ", ".join(d.authors)), words(d)
    if d.bare:
        s.flow.clear()
    if d.abstract:
        s.h(W["Abstract"])
        s.p(d.abstract)
    base = least(d)

    def r(runs):
        out = ""
        for x in runs:
            t = rich(maths.said(x["t"]) if x.get("math") else x["t"], "Mono" if x.get("code") else "Body")
            out += f"<super>{t}</super>" if x.get("sup") else f"<sub>{t}</sub>" if x.get("sub") else f"<b>{t}</b>" if x.get("b") else t
        return out
    for p in d.parts:
        k = p["k"]
        if k == "head":
            s.h(plain(p["runs"]), min(3, p["level"] - base + 1))
        elif k == "item":
            s.li(plain(p["runs"]), mark=p["mark"])
        elif k in ("par", "note", "quote"):
            s.p(plain(p["runs"]) or "\u00a0", "small" if k == "note" else "quote" if k == "quote" else "p", to=p.get("to"), tight=p.get("tight"), big=p.get("big"))
        elif k == "table":
            s.table(p["rows"], p.get("caption") or "", head=bool(p.get("head", 1)))
        elif k == "figure" or k == "eq" and p.get("image") and not p["latex"]:
            with Image.open(io.BytesIO(d.images[p["image"]])) as im:
                s.picture(im.copy(), p.get("caption") or "", wide=p.get("pt") or 0)
        elif k == "eq":
            s.p(maths.said(p["latex"]) + (f"   ({p['num']})" if p.get("num") else ""))
        elif k == "code":
            s.code(p["text"], numbers=False)
    if d.refs:
        s.h(W["References"])
        for q in d.refs:
            s.p((f"[{q['n']}] " if q.get("n") else "") + q["x"])
    s.save(target, ", ".join(d.authors))


def bib(d: Doc, target: Path, **_) -> list:
    if not d.refs:
        raise ValueError("No reference list was found in this file.")
    target.write_text(cite.bibtex(d.refs), encoding="utf-8")
    return ["Only the references are here."] if d.parts else []


# name: (ending, title, writer)
FORMATS = {"pdf": (".pdf", "PDF", pdf), "docx": (".docx", "Word", docx), "pptx": (".pptx", "PowerPoint", pptx), "tex": (".zip", "LaTeX", tex), "md": (".md", "Markdown", md), "html": (".html", "Web page", html), "epub": (".epub", "E-book", epub),
           "txt": (".txt", "Text", txt), "xlsx": (".xlsx", "Excel", xlsx), "csv": (".csv", "CSV", csv_), "json": (".json", "JSON", json_), "bib": (".bib", "BibTeX", bib)}


def ending(d: Doc, to: str) -> str:
    """A text with pictures, or several tables, travel as a zip."""
    return ".zip" if to == "tex" or to == "md" and used(d) or to == "csv" and len(tables(d)) > 1 else FORMATS[to][0]
