"""Things to show to other people: a small museum, a project page and a README. Each is one file that works alone."""
from __future__ import annotations

import base64
import io
import json
import re
from html import escape
from pathlib import Path

from . import facts
from .library import original, read_json
from .spells import Room, about, cover, key_sentences, main_figure, nice_day, safe

PLAY = Path(__file__).parent / "show"


def _uri(im, side=1100, q=80):
    im = im.convert("RGB")
    im.thumbnail((side, side))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode(), im.width, im.height


def _piece(room, m, side=1100):
    fig = main_figure(room, m)
    im = room.picture(m["id"], fig) if fig and m["kind"] != "Picture" else None
    im = im or cover(room, m, side)
    if not im:
        return None
    src, w, h = _uri(im, side)
    if m["kind"] in ("Data", "Code", "Picture", "Archive"):
        say = [x for x in (m.get("facts") or [m.get("abstract") or ""])[:4] if x]
    else:
        say = [t for t, _, _ in key_sentences(room, m["id"], 3)] or [m.get("abstract") or ""]
    return {"src": src, "w": w, "h": h, "t": m["title"], "by": about(m), "say": [s[:420] for s in say if s], "cap": fig["caption"][:220] if fig else ""}


def museum(room: Room, d) -> dict:
    """An exhibition of chosen books, in one page to walk through."""
    ids = list(dict.fromkeys(d.get("ids") or []))[:40]
    pieces = [p for i in ids if not room.get(i).get("private") for p in [_piece(room, room.get(i), 900)] if p]
    if len(pieces) < 2:
        raise ValueError("Choose at least two books for the museum.")
    title = " ".join(str(d.get("title") or "").split())[:80] or "A small museum"
    html = (PLAY / "museum.html").read_text(encoding="utf-8").replace("{{TITLE}}", escape(title)).replace("{{DATA}}", json.dumps(pieces, ensure_ascii=False).replace("<", "\\u003c"))
    p = room.take(safe(title) + ".html")
    p.write_text(html, encoding="utf-8")
    return room.away(p, f"The museum has {len(pieces)} works. It is one file: send it to anyone, it opens in a browser without internet.")


def _project(room, d):
    name = str(d.get("project") or "")
    ms = [m for m in room.books if (m.get("project") == name if name else m["id"] in (d.get("ids") or [])) and not m.get("private")]
    if not ms:
        raise ValueError("Choose a project, or some books.")
    return name or str(d.get("title") or "") or ms[0]["title"], ms


def site(room: Room, d) -> dict:
    """A project page in one file."""
    name, ms = _project(room, d)
    rank = {"Research paper": 0, "Document": 1, "Slides": 2, "Web page": 2, "Code": 3, "Data": 4}
    ms.sort(key=lambda m: (rank.get(m["kind"], 5), -len(m["pages"])))
    lead = next((m for m in ms if m["kind"] in ("Research paper", "Document", "Web page", "Archive", "Slides")), ms[0])
    own = [x.strip() for x in str(d.get("intro") or "")[:2000].split("\n") if x.strip()]
    intro = own or ([t for t, _, _ in key_sentences(room, lead["id"], 3)] if lead["kind"] in ("Research paper", "Document", "Web page") else [])
    shots = []
    for m in ms:
        for i in m["items"]:
            if i["kind"] == "figure" and len(shots) < 12 and (im := room.picture(m["id"], i)):
                src, w, h = _uri(im, 1000)
                shots.append(f'<figure><img src="{src}" width="{w}" height="{h}" alt="{escape(i["caption"][:140])}" loading="lazy"><figcaption>{escape(i["caption"][:220])}</figcaption></figure>')
        if m["kind"] == "Picture" and len(shots) < 12 and (im := cover(room, m, 1000)):
            src, w, h = _uri(im, 1000)
            shots.append(f'<figure><img src="{src}" width="{w}" height="{h}" alt="{escape(m["title"][:140])}" loading="lazy"><figcaption>{escape(m["title"][:160])}</figcaption></figure>')
    groups: dict = {}
    for m in ms:
        groups.setdefault(m["kind"], []).append(m)
    parts = "".join(f'<section><h2>{escape(k)}</h2><ul class="files">' + "".join(f'<li><h3>{escape(m["title"])}</h3><p>{escape((m.get("abstract") or "")[:260])}</p><p class="f">{escape(Path(m["file"]).name)}</p></li>' for m in v[:30]) + "</ul></section>" for k, v in groups.items())
    facts_ = [x for m in ms if m["kind"] == "Data" for x in (m.get("facts") or [])[:2]][:6]
    html = (PLAY / "site.html").read_text(encoding="utf-8")
    for k, v in {"TITLE": escape(name), "BY": escape(", ".join(dict.fromkeys(a for m in ms for a in m["authors"][:3]))[:160] if any(m["authors"] for m in ms) else ""),
                 "INTRO": "".join(f"<p>{escape(t)}</p>" for t in intro), "FACTS": ('<section><h2>What the data says</h2><ul class="say">' + "".join(f"<li>{escape(x)}</li>" for x in facts_) + "</ul></section>") if facts_ else "",
                 "SHOTS": f'<div class="shots">{"".join(shots)}</div>' if shots else "", "PARTS": parts, "DATE": nice_day(facts.today())}.items():
        html = html.replace("{{" + k + "}}", v)
    p = room.take(safe(f"{name} page") + ".html")
    p.write_text(html, encoding="utf-8")
    return room.away(p, f"The page of “{name}” is one file. Read it once before you publish it: the texts come from your documents.")


START = {"py": "python {}", "js": "node {}", "r": "Rscript {}", "sh": "bash {}", "ipynb": "jupyter notebook {}", "java": "java {}", "lua": "lua {}"}
OWN = set("os sys re json math time datetime pathlib random collections itertools functools typing csv io subprocess shutil glob logging argparse unittest threading asyncio string statistics hashlib tempfile urllib http socket sqlite3 copy dataclasses enum abc contextlib warnings pickle zipfile base64 struct uuid textwrap inspect traceback operator queue signal platform html xml email calendar decimal fractions heapq bisect secrets getpass gc types importlib concurrent multiprocessing __future__ tkinter fs path util events crypto child_process".split())
PIP = {"cv2": "opencv-python", "PIL": "pillow", "sklearn": "scikit-learn", "yaml": "pyyaml", "bs4": "beautifulsoup4", "fitz": "pymupdf", "docx": "python-docx", "dotenv": "python-dotenv"}


def readme(room: Room, d) -> dict:
    """A README for a folder of code, written from what the files say about themselves."""
    name, ms = _project(room, d)
    code = [m for m in ms if m["kind"] == "Code"]
    if not code:
        raise ValueError("There is no program in this project.")
    need, lines = {}, []
    mine = {Path(m["file"]).stem for m in ms}
    for m in code:
        t = room.text(m["id"])
        if m["file"].endswith((".py", ".ipynb")):
            for x in re.findall(r"^\s*(?:from|import)\s+([\w]+)", t, re.M):
                if x not in OWN and x not in mine and x != "google":
                    need[PIP.get(x, x)] = "pip"
        elif m["file"].endswith((".js", ".mjs", ".ts")):
            for x in re.findall(r"""(?:require\(|from )['"]([@\w][\w./-]*)['"]""", t):
                if x not in OWN and not x.startswith("."):
                    need[x] = "npm"
    papers = [m for m in ms if m["kind"] in ("Research paper", "Document", "Web page")]
    o = [f"# {name}", ""]
    if papers and (ks := key_sentences(room, papers[0]["id"], 2)):
        o += [" ".join(t for t, _, _ in ks), ""]
    elif code[0].get("abstract"):
        o += [code[0]["abstract"], ""]
    pip, npm = sorted(k for k, v in need.items() if v == "pip"), sorted(k for k, v in need.items() if v == "npm")
    if pip or npm:
        o += ["## Installation", "", "```bash"] + (["pip install " + " ".join(pip)] if pip else []) + (["npm install " + " ".join(npm)] if npm else []) + ["```", ""]
    o += ["## Programs", "", "| File | What it does |", "|---|---|"]
    for m in code:
        n = Path(m["file"]).name
        t = m["title"].split(": ", 1)[-1] if m["title"].startswith(n) else m["title"]
        o.append(f"| `{n}` | {(t if t != n else (m.get('abstract') or '')).replace('|', '/')[:180]} |")
        ext = n.rsplit(".", 1)[-1].lower()
        if ext in START:
            lines.append(START[ext].format(f'"{n}"' if " " in n else n))
    if lines:
        o += ["", "## How to run", "", "```bash", *lines[:8], "```"]
    data = [m for m in ms if m["kind"] == "Data"]
    if data:
        o += ["", "## Data", "", "| File | Content |", "|---|---|"] + [f"| `{Path(m['file']).name}` | {(m.get('abstract') or '').split('. ')[0].replace('|', '/')[:180]} |" for m in data[:40]]
    rest = [m for m in ms if m not in code and m not in data]
    if rest:
        o += ["", "## Other files", ""] + [f"- `{Path(m['file']).name}`: {m['title'][:140]}" for m in rest[:40]]
    gone = [g["name"] for g in facts.ghosts(ms, {m["id"]: room.facts(m["id"]) for m in ms}, {Path(f).name for f in room.files.values()})]
    if gone:
        o += ["", "## Files the programs expect", "", "These names appear in the code, but the files were not in the folder:", ""] + [f"- `{g}`" for g in gone[:20]]
    p = room.take(safe(f"README {name}") + ".md")
    p.write_text("\n".join(o) + "\n", encoding="utf-8")
    return room.away(p, "The README is ready. Check the installation and run lines: the programs were read, not run.", text="\n".join(o))
