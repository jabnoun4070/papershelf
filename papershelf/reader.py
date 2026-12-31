"""Read one PDF completely and return everything the library needs."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image

from . import metadata
from .arabic import is_rtl, repair
from .exercises import find_exercises, header_place
from .kinds import subject_of
from .layout import read_page
from .refs import read_references
from . import grids, looks, pulse
from .cells import after, read_table
from .structure import APPENDIX, NUMBERED, REFERENCES, build_blocks, find_floats

VERSION = 8             # raise it when results change, so that libraries are rebuilt


def read_pdf(path: Path, out: Path, filename: str, scanned_pages=(), words=None, extra=None, mend=False, lang="", own=()) -> dict:
    pdf = pdfium.PdfDocument(str(path))
    out.mkdir(parents=True, exist_ok=True)
    pages = []
    for i in range(len(pdf)):
        pulse.beat()
        pages.append(read_page(pdf, i, (words or {}).get(i + 1), (extra or {}).get(i + 1, ()), i + 1 in own))
    pulse.beat(1200)                            # what follows looks at the whole book at once
    if mend:                                    # Arabic letters stored wrongly, and no Tesseract to read them from the picture
        for ln in (a for p in pages for a in p.lines):
            for w in ln.words:
                w.text = w.plain = repair(w.text)
            ln.text = " ".join(w.text for w in ln.words)
    build_blocks(pages)
    floats = find_floats(pages)
    meta = metadata.extract(pages, pdf.get_metadata_dict(), filename)
    meta["pages"] = [[round(p.width, 1), round(p.height, 1)] for p in pages]
    meta["scanned"] = list(scanned_pages)

    items = []
    count = {"figure": 0, "table": 0}
    for f in floats:
        count[f["kind"]] += 1
        name = f"{f['kind']}-{count[f['kind']]}.webp"
        box, size = crop(pdf, f, out / name)
        if not box:
            continue
        pg = pages[f["page"] - 1]
        it = {"kind": f["kind"], "num": f["num"], "caption": f["caption"], "page": f["page"], "box": box,
              "file": name, "size": size}
        words = " ".join(a.text for a in pg.lines if _inside(a.box, box))
        it["text"] = words[:4000]
        if f["kind"] == "table":
            t = read_table(pg, box)
            if f.get("more"):                   # it goes on at the top of the next page
                m = f["more"]
                t = after(t, read_table(pages[m["page"] - 1], m["box"], part=True))
                size = _under(pdf, m, out / name) or size
                it["size"], it["more"] = size, m["page"]
            it.update(_kept(t))
        items.append(it)
    if meta["pages"]:
        _more_tables(pdf, pages, items, out, count, scanned_pages, lang)
    looks.add(items, out)
    meta["items"] = items
    meta["equations"] = _displayed(pdf, pages, items, scanned_pages)
    exercises = find_exercises(pages, meta)
    if meta["kind"] == "Document" and len(pages) <= 45 and sum(not e.get("intro") for e in exercises) >= 2:
        meta["kind"] = "Exercises and exams"
    if meta["kind"] == "Exercises and exams" and exercises:         # say what is inside, not how it starts
        story = next((e["x"] for e in exercises if e.get("intro")), "")
        parts = [e["t"] for e in exercises if e["t"] and not e.get("whole") and not e.get("intro")]
        meta["abstract"] = " ".join(x for x in (story[:500], ". ".join(parts) + "." if parts else exercises[0]["x"][:500] if not story else "") if x)
    thumb = pdf[0].render(scale=520 / pages[0].width).to_pil().convert("RGB")
    thumb.save(out / "cover.webp", quality=80)

    passages, sections, counts = _passages(pages, items, scanned_pages)
    meta["sections"] = sections
    outline = _outline(pdf, len(pages))
    if len(outline) >= 3:                       # the file's own table of contents is better than ours
        meta["sections"] = outline
        _name_sections(passages, outline)
    meta["subject"], meta["subject_sure"] = subject_of(meta["title"], meta["kind"], counts, [s["t"] for s in meta["sections"]], meta["abstract"])
    meta["color"] = _color(thumb)
    pdf.close()
    counts = dict(sorted(counts.items(), key=lambda k: -k[1])[:400])
    return {"meta": meta, "passages": passages, "counts": counts, "exercises": {"items": exercises, "header": header_place(pages, meta)}, "refs": read_references(pages, [(i["page"], i["box"]) for i in items])}


def _displayed(pdf, pages, items, scanned):
    """The equations that stand on a line of their own: [page, box, printed number, letters found in it]."""
    from .latex import EQNUM, _pieces
    out, by_page = [], {}
    try:
        found = [p for p in _pieces(pages, items, {n: 1 for n in scanned}) if p["k"] == "eq"]
    except Exception:                           # a strange page is not a reason to lose the book
        return []
    for p in found[:1200]:
        t = re.sub(r"\s+", " ", p["text"])
        pg = pages[p["page"] - 1]
        x0, top, x1, b = p["box"]
        ws = [w for a in pg.lines for w in a.words if x0 - 1 <= (w.x0 + w.x1) / 2 <= x1 + 1 and top - 1 <= (w.top + w.bottom) / 2 <= b + 1]
        n = sum(len(w.text) for w in ws) or 1
        math, code = sum(w.look.count("m") for w in ws) / n, sum(w.look.count("c") + w.look.count("C") for w in ws) / n
        relation = re.search(r"[=≈≃≡≤≥≠∝∈→⇒≜∑∫∏]", t)
        if code > .3 or re.search(r"//|\b(?:int|float|char|void|printf|cout|cin|return|System)\b|;\s*$", t) or not (relation or math > .4 and len(t) > 5) or t.count("±") > 2 and "=" not in t or len(re.findall(r"\b0?\.\d{2,}", t)) > 6:
            continue
        by_page.setdefault(p["page"], []).append((p, t, ws))
    for n, group in by_page.items():
        pg, page = pages[n - 1], pdf[n - 1]
        s = 1.6
        g = np.asarray(page.render(scale=s).to_pil().convert("L")) < 150
        for p, t, ws in group:
            x0, top, x1, b = p["box"]
            for w in sorted(ws, key=lambda w: -w.x1)[:3]:     # the number at the end of the line is no part of the formula
                left = max((q.x1 for q in ws if q is not w and q.x1 < w.x0 + 1), default=None)
                if EQNUM.match(w.text) and left and w.x0 - left > 14:
                    x1 = left + 2
            box = _to_ink(g, s, [x0, top, x1, b], pg)
            if box[2] - box[0] > 12 and box[3] - box[1] > 5:
                out.append([n, [round(v, 1) for v in box], p["num"], t[:240]])
    return out


def _to_ink(g, s, box, pg, most=15):
    """Grow a box until no sign is cut by its border. Lines of plain text stop it."""
    x0, t, x1, b = (int(v * s) for v in box)
    h, w = g.shape
    x0, t, x1, b = max(x0, 1), max(t, 1), min(x1, w - 2), min(b, h - 2)
    for _ in range(int(most * s)):
        moved = False
        if t > 1 and g[t, x0:x1].any() and g[t - 1, x0:x1].any():
            t, moved = t - 1, True
        if b < h - 2 and g[b, x0:x1].any() and g[b + 1, x0:x1].any():
            b, moved = b + 1, True
        if x0 > 1 and g[t:b, x0].any() and g[t:b, x0 - 1].any():
            x0, moved = x0 - 1, True
        if x1 < w - 2 and g[t:b, x1].any() and g[t:b, x1 + 1].any():
            x1, moved = x1 + 1, True
        if not moved:
            break
    return [max(0, x0 / s - 2), max(0, t / s - 2), min(pg.width, x1 / s + 3), min(pg.height, b / s + 2.5)]


def _kept(t):
    if not t["rows"] or t["confidence"] < .45:
        return {}
    return {k: t[k] for k in ("rows", "head", "spans", "confidence", "doubt", "rtl") if t.get(k) or k in ("rows", "head", "confidence")}


def _under(pdf, m, file):
    """Put the second half of a table under the first one."""
    x0, t, x1, b = m["box"]
    page = pdf[m["page"] - 1]
    s = min(1500 / (x1 - x0), 3.0)
    im = page.render(scale=s).to_pil().convert("RGB").crop((int((x0 - 2) * s), int((t - 1) * s), int((x1 + 2) * s), int((b + 2) * s)))
    with Image.open(file) as a:
        a = a.convert("RGB")
    im = im.resize((a.width, max(1, round(im.height * a.width / im.width))), Image.LANCZOS)
    o = Image.new("RGB", (a.width, a.height + im.height), "white")
    o.paste(a, (0, 0))
    o.paste(im, (0, a.height))
    o.save(file, quality=86, method=4)
    return list(o.size)


def _more_tables(pdf, pages, items, out, count, scanned, lang):
    """Tables without a printed caption."""
    from . import ocr
    can = bool(scanned) and bool(lang) and bool(ocr.languages())
    for pg in pages:
        taken = [i["box"] for i in items if i["page"] == pg.number]
        found = []
        if can and pg.number in scanned:
            try:
                have = ocr.languages()
                use = "+".join(x for x in (["ara"] if any(is_rtl_line(a.text) for a in pg.lines) else []) + lang.split("+") if x in have or x == "ara")
                found = [g for g in grids.scan_grids(pdf, pg.number - 1, use) if not any(_share_of(g["box"], t) > .3 for t in taken)]
            except (RuntimeError, OSError):
                found = []
        elif pg.number not in scanned:
            found = grids.find_grids(pg, taken)
        for g in found:
            count["table"] += 1
            name = f"table-{count['table']}.webp"
            b = g["box"]
            box, size = crop(pdf, {"kind": "table", "page": pg.number, "box": b, "limits": (b[0] - 2, b[1] - 2, b[2] + 2, b[3] + 2)}, out / name)
            if not box:
                continue
            above = [a for a in pg.lines if 0 < b[1] - a.bottom < 34 and min(a.x1, b[2]) - max(a.x0, b[0]) > 0 and 3 < len(a.text) < 130]
            title = max(above, key=lambda a: a.bottom).text if above else ""
            inside = " ".join(a.text for a in pg.lines if _inside(a.box, box))
            items.append({"kind": "table", "num": "", "caption": title.strip(" :"), "page": pg.number, "box": box, "file": name, "size": size, "text": (inside or " ".join(c for r in g["table"]["rows"] for c in r))[:4000], **_kept(g["table"])})


def is_rtl_line(t):
    return bool(t) and is_rtl(t)


def _share_of(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return w * h / max(1, min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))) if w > 0 and h > 0 else 0


def _outline(pdf, n):
    out = []
    try:
        for item in pdf.get_toc(max_depth=4):
            dest = item.get_dest()
            page = dest.get_index() if dest else None
            title = re.sub(r"\s+", " ", item.get_title() or "").strip()
            if title and page is not None and 0 <= page < n and not re.match(r"(table of )?contents$|sommaire$|title page|cover$", title, re.I):
                out.append({"t": title[:120], "p": page + 1, "d": item.level})
            if len(out) >= 600:
                break
    except Exception:                           # a broken outline is not a reason to lose the book
        return []
    return out


def _name_sections(passages, outline):
    k, last = 0, ""
    for t in passages:
        while k < len(outline) and outline[k]["p"] <= t["p"]:
            last, k = outline[k]["t"], k + 1
        t["s"] = last or t["s"]


def _color(cover) -> str:
    """Main colour of the first page, or nothing for a plain white one."""
    a = np.asarray(cover.resize((48, 64)).convert("RGB"), dtype=np.float32) / 255
    hi, lo = a.max(axis=2), a.min(axis=2)
    strong = ((hi - lo) > .22 * hi + .06) & (hi > .12)
    if strong.mean() < .22:
        return "#23272b" if hi.mean() < .3 else ""
    px = a[strong]
    bins = (px * 5.99).astype(int) @ np.array([36, 6, 1])
    main = px[bins == np.bincount(bins).argmax()].mean(axis=0)
    return "#%02x%02x%02x" % tuple(int(v * 255) for v in main)


def _inside(a, b, tol=2):
    return b[0] - tol <= (a[0] + a[2]) / 2 <= b[2] + tol and b[1] - tol <= (a[1] + a[3]) / 2 <= b[3] + tol


def crop(pdf, f, file: Path):
    """Save the picture of a figure or table, trimmed to what is really drawn."""
    page = pdf[f["page"] - 1]
    lx0, lt, lx1, lb = f["limits"]
    pw, ph = page.get_size()
    lx0, lt, lx1, lb = max(lx0, 0), max(lt, 0), min(lx1, pw), min(lb, ph)
    x0, t, x1, b = f["box"]
    x0, t, x1, b = max(x0 - 2, lx0), max(t - 2, lt), min(x1 + 2, lx1), min(b + 2, lb)
    if x1 - x0 < 10 or b - t < 8:
        return None, None
    s = min(1500 / (x1 - x0), 3.0)
    full = page.render(scale=s).to_pil().convert("RGB")
    a = np.asarray(full)
    ax0, at, ax1, ab = (int(v * s) for v in (lx0, lt, lx1, lb))
    area = a[at:ab, ax0:ax1]
    if not area.size:
        return None, None
    edge = np.concatenate([area[0], area[-1], area[:, 0], area[:, -1]])
    ink = (np.abs(area.astype(np.int16) - np.median(edge, axis=0)).max(axis=2) > 18)
    cx0, ct, cx1, cb = int(x0 * s) - ax0, int(t * s) - at, int(x1 * s) - ax0, int(b * s) - at
    if f["kind"] == "figure":                   # grow while the drawing touches the border
        strip = max(3, int(4 * s))
        for _ in range(400):
            moved = False
            if ct > 0 and ink[max(0, ct - strip):ct + 1, cx0:cx1].any():
                ct, moved = max(0, ct - strip), True
            if cb < ink.shape[0] and ink[cb - 1:cb + strip, cx0:cx1].any():
                cb, moved = min(ink.shape[0], cb + strip), True
            if cx0 > 0 and ink[ct:cb, max(0, cx0 - strip):cx0 + 1].any():
                cx0, moved = max(0, cx0 - strip), True
            if cx1 < ink.shape[1] and ink[ct:cb, cx1 - 1:cx1 + strip].any():
                cx1, moved = min(ink.shape[1], cx1 + strip), True
            if not moved:
                break
    sub = ink[ct:cb, cx0:cx1]
    ys, xs = np.where(sub.any(axis=1))[0], np.where(sub.any(axis=0))[0]
    if not len(ys) or not len(xs):
        return None, None
    pad = int(3 * s)
    X0, X1 = max(0, cx0 + xs[0] - pad), min(ink.shape[1], cx0 + xs[-1] + pad)
    Y0, Y1 = max(0, ct + ys[0] - pad), min(ink.shape[0], ct + ys[-1] + pad)
    if X1 - X0 < 20 * s or Y1 - Y0 < 8 * s:
        return None, None
    im = Image.fromarray(area[Y0:Y1, X0:X1])
    im.save(file, quality=86, method=4)
    box = [round((ax0 + X0) / s, 1), round((at + Y0) / s, 1), round((ax0 + X1) / s, 1), round((at + Y1) / s, 1)]
    return box, list(im.size)


def _passages(pages, items, scanned=()):
    """Paragraphs with the position of each line, grouped by section."""
    out, sections, text = [], [], []
    section, refs = "", False
    for pg in pages:
        boxes = [i["box"] for i in items if i["page"] == pg.number]
        pending: list = []

        def flush():
            if pending:
                out.append({"p": pg.number, "s": section, "l": pending[:], **({"r": 1} if refs else {})})
                pending.clear()
        for b in pg.blocks:
            if any(_inside(b.box, x) for x in boxes):
                continue
            t = b.text
            if b.kind == "heading":
                if sum(c.isalpha() for c in t) < 3:
                    continue
                flush()
                if REFERENCES.match(t):
                    refs = True
                elif refs and (APPENDIX.match(t) or NUMBERED.match(t)):
                    refs = False
                if pg.number > 1 or b.top > 0.25 * pg.height or NUMBERED.match(t) or re.match(r"abstract|résumé|summary|intro|exerci|probl[eè]me|partie|activit", t, re.I) or is_rtl(t):
                    if not refs or REFERENCES.match(t):
                        section = t[:120]
                        sections.append({"t": section, "p": pg.number, "y": round(b.top)})
                continue
            if b.kind == "caption":
                flush()
                if not any(i["caption"] == t for i in items):
                    out.append({"p": pg.number, "s": section, "l": _lines(b)})
                continue
            if REFERENCES.match(t):
                refs = True
            if b.kind == "text" and len(t) < (8 if pg.number in scanned or is_rtl(t) else 25):
                continue
            if not refs and len(text) < 6000:
                text.append(t)
            size = sum(len(x[4]) for x in pending)
            if pending and size + len(t) > 900:
                flush()
            pending.extend(_lines(b))
            if size + len(t) > 350:
                flush()
        flush()
    return out, sections, metadata.ngram_counts("\n".join(text))


def _lines(b):
    return [[round(a.x0, 1), round(a.top, 1), round(a.x1, 1), round(a.bottom, 1), a.text] for a in b.lines]
