"""Suggest a place for every loose file of a folder, learned from the folders the reader already has."""
from __future__ import annotations

import json
import re
import time
from collections import Counter
from pathlib import Path

from .disk import KIND_OF
from .library import read_json, rel_of
from .living import LIKE
from .spells import safe

LOOSE = re.compile(r"(?:scan|document|doc|img|image|photo|file|fichier|untitled|sans titre|download|whatsapp|screenshot|capture|new|nouveau|copie|numérisation|numerisation)?[\W_]*(?:de|du|image|video)?[\W\d_a-f]*(?:at[\W\d]*)?(?:am|pm)?[\W_\d]*", re.I)
GROUP = {"Research paper": "Papers", "Book": "Books", "Course": "Courses", "Exercises and exams": "Exercises", "Slides": "Slides", "Administrative": "Administrative", "Data": "Data", "Code": "Code", "Picture": "Pictures", "Web page": "Web pages", "Archive": "Archives", "Email": "Letters", "Document": "Documents"}
PLAIN = {"picture": "Pictures", "video": "Videos", "sound": "Sound", "archive": "Archives", "program": "Installers"}
WHY = {"uses": "it goes with", "answers": "it belongs to", "inside": "it comes from the same archive as", "made": "it was made from"}


def _links(out):
    try:
        raw = (Path(out) / "data" / "links.js").read_text(encoding="utf-8")
        return json.loads(raw[raw.index("=") + 1:-1])
    except (OSError, ValueError):
        return {}


def plan(room, folder: str, only=None) -> list:
    """[{from, to, why, name?}] for the files that lie directly in this folder."""
    src = read_json(room.out / "source.json", {})
    top, main = Path(folder), Path(src.get("folder", ""))
    of = {}
    for m in room.all:
        if not m.get("inside"):
            for f in [m["file"], *(m.get("copies") or [])]:
                of[str(main / f)] = m
    links = _links(room.out)
    near, ties = links.get("similar") or {}, {}
    for a, b, w in links.get("ties") or []:
        ties.setdefault(a, []).append((b, w))
        ties.setdefault(b, []).append((a, w))
    home = lambda m: str((main / m["file"]).parent)
    live = {}                                   # what kind of books each folder already holds
    for p, m in of.items():
        live.setdefault(str(Path(p).parent), []).append(m)
    top_s, out = str(top), []
    files = [Path(p) for p in only] if only else sorted((p for p in top.iterdir() if p.is_file() and not p.name.startswith((".", "~$"))), key=lambda p: p.name.lower())
    for p in files[:3000]:
        m, to, why = of.get(str(p)), "", ""
        kind = KIND_OF.get(p.suffix.lower().lstrip("."), "")
        if m and kind in PLAIN and kind != "picture" and m["kind"] not in GROUP:
            m = None
        if m and not m.get("private"):
            for o, w in ties.get(m["id"], []):
                k = room.of.get(o)
                if k and home(k) != top_s:
                    to, why = home(k), f"{WHY.get(w, 'it goes with')} “{k['title'][:60]}”"
                    break
            twin = room.of.get(m.get("edition_of") or "") or next((room.of[e["id"]] for e in m.get("editions") or [] if e["id"] in room.of), None)
            if not to and twin and home(twin) != top_s:
                to, why = home(twin), f"another version of it is there: “{twin['title'][:50]}”"
            if not to and near.get(m["id"]):
                got = [(room.of[i], w) for i, _, w in near[m["id"]][:4] if i in room.of and home(room.of[i]) != top_s]
                places = Counter(home(k) for k, _ in got)
                if places and places.most_common(1)[0][1] >= 2:
                    to = places.most_common(1)[0][0]
                    words = next(w for k, w in got if home(k) == to)
                    why = f"{places[to]} similar files are there, about {', '.join(w.split(' = ')[0] for w in words[:3])}"
            if not to:
                best = max(((d, sum(b["kind"] == m["kind"] and b["subject"] == m["subject"] for b in bs), len(bs)) for d, bs in live.items() if d != top_s), key=lambda x: x[1] / (x[2] + 1), default=None)
                if best and best[1] >= 3 and best[1] >= .6 * best[2] and m["subject"] != "Unsorted":
                    to, why = best[0], f"{best[1]} of its {best[2]} files are also “{m['kind']}”, {m['subject']}"
            sorts = [] if to else read_json(room.out / "papers" / m["id"] / "facts.json", {}).get("sorts") or []
            if sorts:
                old = next((d for d in live if Path(d).name.lower() == sorts[0].lower() and d != top_s), None)
                to, why = old or str(top / sorts[0]), LIKE.get(sorts[0], f"it is about {sorts[0].lower()}")
            if not to:
                year = m.get("year") or time.localtime(p.stat().st_mtime).tm_year
                name = GROUP.get(m["kind"], "Documents")
                sub = (safe(m["project"], 50) if re.search(r"\w", m.get("project") or "") else "") or (str(year) if m["kind"] in ("Administrative", "Picture", "Email") else safe(m["subject"], 50) if m["subject"] not in ("Unsorted", m["kind"]) and m.get("subject_sure", 1) else "")
                to, why = str(top / name / sub if sub else top / name), f"it is “{m['kind']}”" + (f", {m['subject']}" if m["subject"] not in ("Unsorted", m["kind"]) and m.get("subject_sure", 1) else "")
        elif m:
            to, why = str(top / "Private"), f"it looks like {m['private']}"
        elif kind in PLAIN:
            t = time.localtime(p.stat().st_mtime)
            to, why = str(top / PLAIN[kind] / (f"{t.tm_year}" if kind in ("picture", "video") else "")) if kind in ("picture", "video") else str(top / PLAIN[kind]), "from its type"
        if not to or to == top_s:
            continue
        row = {"from": str(p), "to": to, "why": why, "new": not Path(to).is_dir()}
        if m and not m.get("private") and len(m["title"]) > 8 and LOOSE.fullmatch(p.stem) and m["title"].lower() != p.stem.lower():
            row["name"] = safe(m["title"], 90) + p.suffix
        out.append(row)
    return out


def book_of(room) -> dict:
    """The book of each file, by its whole path."""
    main = Path(read_json(room.out / "source.json", {}).get("folder", ""))
    return {str(main / f): m for m in room.all if not m.get("inside") and not m.get("missing") for f in [m["file"], *(m.get("copies") or [])]}


__all__ = ["plan", "book_of", "rel_of"]
