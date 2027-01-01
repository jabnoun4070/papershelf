"""What the reader corrected by hand: borders, cells, equations, and pieces cut out by hand.

Kept in fixes.json, apart from what the program reads, so a new reading of the file never loses a correction.
"""
from __future__ import annotations

import os
import re
import threading
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

from . import cells, grids, ocr, vault
from .layout import read_page
from .library import paper_file, read_json

ONE = threading.RLock()
KEEP = ("box", "page", "rows", "head", "spans", "caption", "text", "latex", "turn", "file", "size", "kind", "num", "doubt", "cols", "points", "rtl")
CUT = re.compile(r"(\d{1,5})_(\d+)_(\d+)_(\d+)_(\d+)(?:_r(90|180|270))?\.webp")


def load(out: Path) -> dict:
    return vault.load(Path(out) / "fixes.json", {})


def key(i: dict) -> str:
    """The name of a piece that stays the same when the file is read again."""
    if i.get("made"):
        return i["made"]
    b = i.get("was") or i["box"]
    return f"{i['kind']}:{i['num']}" if i.get("num") else f"{i['kind']}:{i['page']}:{int(b[0] // 12)}:{int(b[1] // 12)}"


def _match(name, fix, items):
    for n, i in enumerate(items):
        if key(i) == name:
            return n
    b, best = fix.get("was"), None              # the same place on the same page
    for n, i in enumerate(items):
        if b and i["kind"] == fix.get("kind") and i["page"] == fix.get("page"):
            w, h = min(b[2], i["box"][2]) - max(b[0], i["box"][0]), min(b[3], i["box"][3]) - max(b[1], i["box"][1])
            if w > 0 and h > 0 and w * h > .5 * min((b[2] - b[0]) * (b[3] - b[1]), (i["box"][2] - i["box"][0]) * (i["box"][3] - i["box"][1])):
                best = n
    return best


def apply(items: list, own: dict | None) -> list:
    """The pieces of a file as the reader wants them. Their order never changes, because the search points to it."""
    out = [dict(i) for i in items]
    for name, fix in (own or {}).items():
        if fix.get("made"):
            if not fix.get("gone"):
                out.append({"kind": "figure", "num": "", "caption": "", "text": "", **{k: v for k, v in fix.items() if k != "was"}, "made": name, "mine": True})
            continue
        n = _match(name, fix, items)
        if n is None:
            continue
        i = out[n]
        i["was"] = i["box"]
        if fix.get("gone"):
            i["real"], i["kind"] = i["kind"], "gone"
            continue
        i.update({k: v for k, v in fix.items() if k in KEEP})
        i["mine"] = True
    return out


def of(out: Path, pid: str, items=None) -> list:
    if items is None:
        items = (read_json(Path(out) / "papers" / pid / "meta.json", {}).get("meta") or {}).get("items", [])
    return apply(items, load(out).get(pid))


def everything(out: Path) -> dict:
    """The corrected pieces of every changed file, for the pages."""
    data = {}
    for pid in load(out):
        if (Path(out) / "papers" / pid / "meta.json").exists():
            data[pid] = of(out, pid)
    return data


def spoken(out: Path) -> dict:
    """Words the reader added, so that the search finds them."""
    all_ = {pid: " ".join(str(v) for f in own.values() for v in (f.get("caption"), f.get("text"), f.get("latex")) if v)[:20_000] for pid, own in load(out).items()}
    for pid, own in read_json(Path(out) / "said.json", {}).items():     # what the eyes read on a photo
        all_[pid] = (all_.get(pid, "") + " " + " ".join(own.values()))[:60_000].strip()
    from . import sight
    for pid, t in sight.said(out).items():      # what the pictures show
        all_[pid] = (all_.get(pid, "") + " " + t[:20_000]).strip()
    return all_


def cut(out: Path, pid: str, name: str) -> Path | None:
    """The picture of any part of a page."""
    m = CUT.fullmatch(name)
    target = Path(out) / "papers" / pid / "cut" / name
    if not m:
        return None
    if target.exists():
        return target
    src = paper_file(out, pid)
    if not src:
        return None
    n, x0, t, x1, b = (int(v) for v in m.groups()[:5])
    x0, t, x1, b = x0 / 10, t / 10, x1 / 10, b / 10
    with pdfium.PdfDocument(str(src)) as pdf:
        if not 1 <= n <= len(pdf) or x1 - x0 < 3 or b - t < 3:
            return None
        page = pdf[n - 1]
        s = min(1700 / (x1 - x0), 3.4)
        w, h = page.get_size()
        l, r, u, d = max(0, x0), max(0, w - x1), max(0, t), max(0, h - b)
        if l + r >= w - 1 or u + d >= h - 1:    # the page is another one than when this piece was marked
            return None
        im = page.render(scale=s, crop=(l, d, r, u)).to_pil().convert("RGB")
    if m[6]:
        im = im.rotate(-int(m[6]), expand=True)
    target.parent.mkdir(exist_ok=True)
    tmp = target.with_suffix(f".{os.getpid()}.tmp")
    im.save(tmp, "WEBP", quality=88, method=3)
    os.replace(tmp, target)
    return target


def cut_name(page, box, turn=0) -> str:
    return f"{int(page)}_" + "_".join(str(max(0, round(v * 10))) for v in box) + (f"_r{turn}" if turn else "") + ".webp"


def _place(out, pid, box, page):
    data = read_json(Path(out) / "papers" / pid / "meta.json", None)
    if not data or not isinstance(page, int) or not 1 <= page <= len(data["meta"]["pages"]):
        raise ValueError("This page was not found.")
    w, h = data["meta"]["pages"][page - 1]
    if not isinstance(box, list) or len(box) != 4 or not all(isinstance(v, (int, float)) for v in box):
        raise ValueError("The borders could not be read.")
    x0, t, x1, b = min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])
    box = [round(max(0, x0), 1), round(max(0, t), 1), round(min(w, x1), 1), round(min(h, b), 1)]
    if box[2] - box[0] < 8 or box[3] - box[1] < 6:
        raise ValueError("This piece is too small.")
    return data["meta"], box


def read(out: Path, pid: str, page: int, box: list, cols=None, lang="ara+eng+fra") -> dict:
    """Read the cells inside these borders again."""
    meta, box = _place(out, pid, box, page)
    with pdfium.PdfDocument(str(paper_file(out, pid))) as pdf:
        if page in (meta.get("scanned") or []) and ocr.languages():
            use = "+".join(x for x in lang.split("+") if x in ocr.languages() | {"ara"})
            hit = grids.scan_grids(pdf, page - 1, use, box)
            if hit and not cols:
                return {**hit[0]["table"], "box": box}
        pg = read_page(pdf, page - 1)
    t = cells.read_table(pg, box, cols=[float(c) for c in cols or [] if box[0] < c < box[2]] or None)
    t["cols"] = [round(c, 1) for c in t.get("cols", [])]
    return {**t, "box": box}


def words(out: Path, pid: str, page: int, box: list, turn=0) -> str:
    """The text inside a picture: from the file when it is there, else read from the picture."""
    meta, box = _place(out, pid, box, page)
    with pdfium.PdfDocument(str(paper_file(out, pid))) as pdf:
        pg = read_page(pdf, page - 1)
        inside = [a.text for a in pg.lines if box[0] - 2 <= (a.x0 + a.x1) / 2 <= box[2] + 2 and box[1] - 2 <= (a.top + a.bottom) / 2 <= box[3] + 2]
    if len("".join(inside)) > 12 or not ocr.languages():
        if not inside:
            raise ValueError("This picture holds no text that can be read. Install Tesseract to read text inside pictures.")
        return "\n".join(inside)
    f = cut(out, pid, cut_name(page, box, turn))
    with Image.open(f) as im:
        return ocr.plain(im.convert("RGB"))


def save(out: Path, pid: str, name: str | None, change: dict) -> dict:
    """Keep a correction. Returns the piece as it is now."""
    with ONE:
        data = load(out)
        items = read_json(Path(out) / "papers" / pid / "meta.json", {"meta": {"items": []}})["meta"]["items"]
        own = data.setdefault(pid, {})
        if name is None:
            n = 1
            while f"new{n}" in own:
                n += 1
            name = f"new{n}"
            own[name] = {"made": True}
        fix = own.setdefault(name, {})
        if not fix.get("made") and "was" not in fix:
            i = next((i for i in items if key(i) == name), None)
            if not i:
                raise ValueError("This piece was not found in the file.")
            fix.update(was=i["box"], kind=i["kind"], page=i["page"])
        for k, v in change.items():
            if k not in KEEP and k != "gone":
                raise ValueError("This change is not known.")
            if v is None:
                fix.pop(k, None)
            else:
                fix[k] = v
        if "box" in change or "turn" in change:
            page, box = fix.get("page"), fix.get("box") or fix.get("was")
            _, box = _place(out, pid, box, page)
            fix["box"] = box
            f = cut(out, pid, cut_name(page, box, fix.get("turn", 0)))
            if not f:
                raise ValueError("The picture could not be cut.")
            with Image.open(f) as im:
                fix["size"] = list(im.size)
            fix["file"] = "cut/" + f.name
        vault.save(Path(out) / "fixes.json", data)
        return show(out, pid, name)


def show(out, pid, name):
    now = of(out, pid)
    raw = read_json(Path(out) / "papers" / pid / "meta.json", {"meta": {"items": []}})["meta"]["items"]
    n = next((k for k, i in enumerate(now) if i.get("made") == name), None)
    if n is None:
        fix = load(out).get(pid, {}).get(name, {})
        n = _match(name, fix, raw)
    return {"key": name, "index": n, "item": now[n] if n is not None else None, "items": now}


def forget(out: Path, pid: str, name: str) -> dict:
    """Back to what the program read."""
    with ONE:
        data = load(out)
        own = data.get(pid, {})
        own.pop(name, None)
        if not own:
            data.pop(pid, None)
        vault.save(Path(out) / "fixes.json", data)
    return show(out, pid, name)


def alike(out: Path, pid: str, name: str, papers: list) -> list:
    """Other files made with the same layout, where the same border would help: a monthly bill, a yearly form."""
    fix = load(out).get(pid, {}).get(name)
    me = next((m for m in papers if m["id"] == pid), None)
    if not fix or not fix.get("was") or not fix.get("box") or not me:
        return []
    size, was, done, found = me["pages"][fix["page"] - 1], fix["was"], load(out), []
    for m in papers:
        if m["id"] == pid or m.get("private") or len(m["pages"]) < fix["page"] or any(abs(a - b) > 1 for a, b in zip(m["pages"][fix["page"] - 1], size)):
            continue
        for i in m["items"]:
            if i["kind"] == fix["kind"] and i["page"] == fix["page"] and not i.get("mine") and all(abs(a - b) < 7 for a, b in zip([i["box"][0], i["box"][1], i["box"][2]], was)) and key(i) not in done.get(m["id"], {}):
                found.append({"id": m["id"], "key": key(i), "title": m["title"]})
                break
    return found[:200]


def copy_to(out: Path, pid: str, name: str, targets: list) -> int:
    """The same borders for the files chosen by the reader. Their cells are read again."""
    fix, n = load(out)[pid][name], 0
    for t in targets:
        if not isinstance(t, dict) or not re.fullmatch(r"[0-9a-f]{12}", str(t.get("id"))):
            continue
        change = {"box": list(fix["box"])}
        if fix.get("turn"):
            change["turn"] = fix["turn"]
        if fix["kind"] == "table":
            got = read(out, t["id"], fix["page"], fix["box"], fix.get("cols"))
            change.update({k: got[k] for k in ("rows", "head", "spans") if k in got})
        save(out, t["id"], t["key"], change)
        n += 1
    return n
