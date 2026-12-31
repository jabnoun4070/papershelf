"""The desk for photographs: pages rebuilt from a photo, exercise sheets made of photos, and their PDF."""
from __future__ import annotations

import base64
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageOps

from . import cutout, eyes, kept, sheet, spells, vault
from .library import original, paper_file, read_json, write_json

KEY = re.compile(r"[0-9a-f]{12}")
PDFS, SHEETS = "Rebuilt pages", "Exercise sheets"


def _need() -> None:
    if not eyes.ready():
        raise ValueError("The eyes are not on this computer yet. Get them first.")


FIGURE = 10000                                  # page 10003 of a book is its third figure


def _inside(file: Path, page: int, box) -> Image.Image | None:
    """The picture as it lies in the PDF, when the figure is that one picture. It is sharper than a photo of the page, and the line above it does not come along."""
    import pypdfium2.raw as raw
    try:
        with pdfium.PdfDocument(str(file)) as pdf:
            p = pdf[page - 1]
            if p.get_rotation():
                return None
            left, low, right, high = p.get_mediabox()
            want, found = (box[2] - box[0]) * (box[3] - box[1]), []
            for o in p.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=3):
                a, b, c, d = o.get_bounds()
                x0, y0, x1, y1 = a - left, high - d, c - left, high - b
                part = max(0, min(x1, box[2]) - max(x0, box[0])) * max(0, min(y1, box[3]) - max(y0, box[1]))
                if part > .02 * want:
                    found.append((o, part > .55 * want and part > .9 * (x1 - x0) * (y1 - y0), (x1 - x0) / max(1e-6, y1 - y0)))
            if len(found) != 1 or not found[0][1]:
                return None
            o, _, shape = found[0]
            m, (w, h) = o.get_matrix(), o.get_px_size()
            if abs(m.b) + abs(m.c) > 1e-3 * (abs(m.a) + abs(m.d)) or m.a <= 0 or m.d <= 0:      # turned or mirrored
                return None
            if min(w, h) < 200 or max(w, h) > 8000 or abs(w / h / shape - 1) > .03 or w < 1.4 * (box[2] - box[0]):
                return None
            x0, y0, x1, y1 = o.get_bounds()
            for q in p.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT, raw.FPDF_PAGEOBJ_PATH], max_depth=3):       # words or lines that the paper laid over it
                a, b, c, d = q.get_bounds()
                if x0 < (a + c) / 2 < x1 and y0 < (b + d) / 2 < y1 and (c - a) * (d - b) < .5 * (x1 - x0) * (y1 - y0):
                    return None
            return cutout.white(o.get_bitmap(render=True, scale_to_original=True).to_pil()).convert("RGB")
    except (pdfium.PdfiumError, OSError, ValueError, AttributeError, TypeError, ZeroDivisionError):
        return None


def picture(out, pid, page=1) -> Image.Image:
    """The photo itself, or the picture of one page of a PDF."""
    if not KEY.fullmatch(str(pid)):
        raise ValueError("This book was not found.")
    pdf, own = paper_file(Path(out), pid), original(Path(out), pid)
    if page > FIGURE:                           # one figure of the book, cut out of its page
        from .remind import _script
        p = next((p for p in _script(Path(out), "library.js").get("papers", []) if p["id"] == pid), None)
        try:
            item = p["items"][page - FIGURE - 1]
            x0, y0, x1, y1 = item["box"]
            w, h = p["pages"][item["page"] - 1]
        except (TypeError, KeyError, IndexError, ValueError):
            raise ValueError("This figure was not found.") from None
        if own and own.suffix.lower() == ".pdf" and (im := _inside(own, item["page"], [x0, y0, x1, y1])):
            return im
        im = picture(out, pid, item["page"])
        if im.size[0] > im.size[1] and w < h or im.size[0] < im.size[1] and w > h:
            raise ValueError("This figure stands on a turned page. Rebuild the whole page instead.")
        k, l, m = im.width / w, im.height / h, 4
        im = im.crop((max(0, int((x0 - m) * k)), max(0, int((y0 - m) * l)), min(im.width, int((x1 + m) * k)), min(im.height, int((y1 + m) * l))))
        if min(im.size) < 30:
            raise ValueError("This figure is too small to be rebuilt.")
        z = max(1, 1500 / max(im.size))         # its letters are small: they are read better when they are larger
        return im.resize((round(im.width * z), round(im.height * z)), Image.LANCZOS) if z > 1 else im
    if own and own.suffix.lower() != ".pdf":
        try:
            with Image.open(own) as im:
                im.seek(min(page - 1, getattr(im, "n_frames", 1) - 1))
                im = ImageOps.exif_transpose(im)
                if im.mode in ("RGBA", "LA", "P"):                  # what is see-through stands on white
                    im = im.convert("RGBA")
                    im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
                return im.convert("RGB")
        except (OSError, ValueError):
            if not pdf:
                raise ValueError("This picture could not be opened.") from None
    if not pdf:
        raise ValueError("The file of this book was not found.")
    with pdfium.PdfDocument(str(own if own and own.suffix.lower() == ".pdf" else pdf)) as d:
        if not 1 <= page <= len(d):
            raise ValueError("This page does not exist.")
        p = d[page - 1]
        return p.render(scale=min(4.5, 2300 / max(p.get_size()))).to_pil().convert("RGB")


def pages(out, pid) -> int:
    pdf = paper_file(Path(out), pid)
    if not pdf:
        return 1
    with pdfium.PdfDocument(str(pdf)) as d:
        return len(d)


# ---------- a page rebuilt ----------
def folder(out) -> Path:
    p = Path(out) / "remade"
    p.mkdir(exist_ok=True)
    return p


def place(out, pid, page) -> Path:
    if not KEY.fullmatch(str(pid)) or not 1 <= int(page) <= 2 * FIGURE:
        raise ValueError("This page was not found.")
    return folder(out) / f"{pid}-{int(page)}.json"


def done(out, pid) -> list[int]:
    return sorted(int(f.stem.split("-")[1]) for f in folder(out).glob(f"{pid}-*.json")) if KEY.fullmatch(str(pid)) else []


STEPS = ["Turning the page", "Making it flat", "Looking at its parts", "Reading its words", "Reading its formulas", "Recognising its letters", "Drawing frames and ornaments"]


def rebuild(out, pid, which, step) -> str:
    """Each page is read by a helper outside the program. A page that breaks it is left out, and the others go on."""
    from . import apart
    _need()
    todo = list(range(1, pages(out, pid) + 1)) if which == "all" else [int(which)]
    bad = 0
    with apart.Helper() as h:
        for n, page in enumerate(todo):
            tell = lambda _d=0, _t=0, s=None, n=n: step(n * len(STEPS) + (STEPS.index(s) if s in STEPS else 0), len(todo) * len(STEPS), (f"Page {todo[n]}: " if len(todo) > 1 else "") + (s or "Starting"))
            try:
                text = h.call("studio:_page", str(out), pid, page, step=tell)
            except ValueError:
                if len(todo) == 1:
                    raise
                bad += 1
                continue
            if text:
                said(out, pid, page, text)
    if bad == len(todo):
        raise ValueError("No printed text was found on these pages.")
    return "The page is rebuilt." if len(todo) == 1 else f"{len(todo) - bad} pages are rebuilt." + (f" {bad} had no printed text." if bad else "")


def _page(out, pid, page, step) -> str:
    """In the helper: read one page, keep what came out, and give back its words."""
    from . import remake
    tell = lambda s: step(0, 0, s)
    im = picture(out, pid, page)
    seen = remake.see(im, tell)
    model = remake.build(seen, tell)
    if seen.get("ground") and (page > FIGURE or paper_file(Path(out), pid) != original(Path(out), pid)) and kept.diagram(model):
        model = {**kept.drawing(im), "view": [0, 0, *seen["flat"].size]}
    x0, y0, x1, y1 = model.pop("view")
    seen["flat"].convert("RGB").crop((x0, y0, x1, y1)).save(place(out, pid, page).with_suffix(".webp"), "WEBP", quality=82)
    model["first"] = True
    write_json(place(out, pid, page), model)
    if model.get("kept") in ("arabic", "diagram"):               # there the first reading is better: it knows Arabic
        return ""
    return " ".join("".join(r.get("t") or f" {r['f']} " for r in ln["runs"]) for i in model["items"] if i["type"] == "text" for ln in i["lines"])


def said(out, pid, page, text) -> None:
    """What the eyes read is better than the first reading, so the search learns it."""
    from . import fixes
    from .search import Index
    if page > FIGURE or next((m.get("private") for m in spells.Room(Path(out)).all if m["id"] == pid), True):
        return
    p = Path(out) / "said.json"
    all_ = vault.load(p, {})
    all_.setdefault(pid, {})[str(page)] = text[:20_000]
    vault.save(p, all_)
    with Index(Path(out)) as ix:
        ix.again(pid, read_json(Path(out) / "user.json", {}).get(pid, {}), fixes.spoken(Path(out)).get(pid, ""))


def suits(out, pid, page) -> dict:
    """What can be expected of a rebuild, before a minute is spent on it."""
    from . import apart
    return apart.call("studio:_suits", str(out), pid, page)


def load(out, pid, page) -> dict:
    p = place(out, pid, page)
    d = vault.load(p, {}) or None
    return {"model": d, "photo": f"remade/{p.stem}.webp" if p.with_suffix(".webp").exists() else "", "done": done(out, pid), "pages": pages(out, pid)}


def keep(out, pid, page, model) -> None:
    if not isinstance(model, dict) or not isinstance(model.get("items"), list) or not model.get("w") or not model.get("h"):
        raise ValueError("The page could not be saved.")
    p = place(out, pid, page)
    if not p.exists():
        raise ValueError("This page was not rebuilt yet.")
    model.pop("first", None)
    vault.save(p, model)


def figure_file(out, pid, page, i) -> Path:
    p = place(out, pid, page)
    return p.with_name(f"{p.stem}-{int(i)}.png")


def to_desk(out, pid, page, d) -> dict:
    """The page as a text at the writing desk. Its figures are kept beside the page."""
    from PIL import Image
    from . import drafts, parts
    if not place(out, pid, page).exists():
        raise ValueError("This page was not rebuilt yet.")
    figs = d.get("figures") if isinstance(d.get("figures"), dict) else {}
    for i, f in list(figs.items())[:200]:
        m = re.match(r"data:image/(?:png|jpeg|webp);base64,(.+)$", str(f.get("src") if isinstance(f, dict) else ""), re.S)
        if not m or not str(i).isdigit():
            continue
        with Image.open(io.BytesIO(base64.b64decode(m[1]))) as im:
            wide = max(5.0, min(2000.0, float(f.get("w") or 200)))
            b = io.BytesIO()
            im.convert("RGB").save(b, "PNG", dpi=(im.width / wide * 72,) * 2)
        figure_file(out, pid, page, int(i)).write_bytes(b.getvalue())
    text = str(d.get("text") or "")
    return drafts.save(Path(out), {"text": text, "title": "" if text.startswith("# ") else str(d.get("title") or ""), "lang": parts.language(text) if parts.language(text) in ("en", "fr", "ar") else ""})


def print_pages(out, pid, which, notes=True, clean=False, to: Path | None = None) -> Path:
    """to: a folder of the program, when the page only goes on to a quick task."""
    from . import pdftext
    room = spells.Room(Path(out))
    m = room.open(pid)
    todo = [n for n in done(out, pid) if n <= FIGURE] if which == "all" else [int(which)]
    data = {"pages": [read_json(place(out, pid, n), None) for n in todo], "notes": {k: bool(notes.get(k, True)) for k in ("mark", "line", "hand")} if isinstance(notes, dict) else bool(notes), "clean": bool(clean)}
    if not todo or None in data["pages"]:
        raise ValueError("This page was not rebuilt yet.")
    name = f"{m['title'][:70]}, {'clean text' if clean else 'rebuilt'}.pdf"
    if to:
        to.mkdir(parents=True, exist_ok=True)
        p = to / spells.safe(name, 90)
    else:
        p = room.shelve(name, "remake", [pid], folder=PDFS)
    to_pdf(Path(out), data, p, m["title"])
    from . import fromphoto, seen
    if any(fromphoto.arabic(d) for d in data["pages"]):
        seen.note(p, [[[t["x0"] / d["w"], t["y0"] / d["h"], t["x1"] / d["w"], t["y1"] / d["h"], t["t"]] for t in fromphoto.things(d) if t["k"] == "text"] for d in data["pages"]] if not clean else [])
    if not clean:
        try:
            pdftext.lines(p)
        except Exception as e:                  # the page itself is fine: only copying from it is less easy
            print(f"The text of {p.name} was not put together: {type(e).__name__}: {e}", flush=True)
    return p


def for_task(out, pid, page, notes, clean, to: Path) -> Path:
    """The rebuilt page as a file that the quick tasks can read: Word for an Arabic page, because a PDF loses its letters, and else a PDF."""
    from . import fromphoto
    m = read_json(place(out, pid, int(page)), None)
    if m and not clean and fromphoto.arabic(m):
        title = spells.Room(Path(out)).open(pid)["title"]
        return fromphoto.docx(m, to / (spells.safe(title, 70) + ", rebuilt.docx"), title)
    return print_pages(out, pid, page, notes, clean, to)


def word(out, pid, page, notes=True) -> Path:
    """The rebuilt page as a Word file, in the folder of the rebuilt pages."""
    from . import twin
    room = spells.Room(Path(out))
    m = room.open(pid)
    with tempfile.TemporaryDirectory(prefix="papershelf-word-") as t:
        f = for_task(out, pid, page, notes, False, Path(t))
        if f.suffix == ".pdf":
            twin.docx(f, Path(t) / "page.docx")
            f = Path(t) / "page.docx"
        p = room.shelve(f"{m['title'][:70]}, rebuilt.docx", "remake", [pid], folder=PDFS)
        shutil.copyfile(f, p)
    return p


# ---------- sheets ----------
def _exercises(out, pid, page, step) -> dict:
    return sheet.read(picture(out, pid, page), lambda s: step(0, 0, s))


def _suits(out, pid, page, step) -> dict:
    from . import suits as s
    return s.look(picture(out, pid, page))


def gather(out, ids, sid, step) -> str:
    """Read the exercises of these pictures and put them at the end of a sheet, in the order of their numbers."""
    _need()
    new, cut, bad = [], 0, 0
    jobs = [(i, n) for i in ids for n in range(1, min(pages(out, i), 12) + 1)]
    from . import apart
    with apart.Helper() as h:
        for k, (pid, page) in enumerate(jobs):
            tell = lambda _d=0, _t=0, s=None, k=k: step(k * 10 + (6 if s and "formulas" in s else STEPS.index(s) + 1 if s in STEPS else 0), len(jobs) * 10, f"Picture {k + 1} of {len(jobs)}" + (f": {s[0].lower()}{s[1:]}" if s else ""))
            tell()
            try:
                got = h.call("studio:_exercises", str(out), pid, page, step=tell)
            except ValueError:
                bad += 1
                continue
            cut += got["cut"]
            for e in got["exercises"]:
                e["from"] = [pid, page]
                new.append(e)
            said(out, pid, page, " ".join(re.sub(r"[$\\{}]", " ", f"{e['word']} {e['n']} {e['title']} {e['text']}") for e in got["exercises"]))
    if not new:
        raise ValueError("No exercise was found on these pictures.")
    new.sort(key=lambda e: int(e["n"]) if str(e["n"]).isdigit() else 999)
    d = sheet.load(out, sid)
    d["items"] += new
    if len(d["items"]) == len(new):
        lang = "fr" if sum(len(re.findall(r"\b(?:le|la|les|des|est|que|une|dans|par|sur|montrer|calculer)\b", e["text"], re.I)) for e in new) > 3 else "en"
        d["head"].setdefault("lang", lang)
    sheet.save(out, d)
    return f"{len(new)} {'exercise is' if len(new) == 1 else 'exercises are'} on the sheet." + (" A line at the edge of a photo was cut, so it is left out." if cut else "") + (" A figure is missing: the sheet asks you what to do." if any("missing" in e for e in new) else "") + (f" {bad} pictures could not be read." if bad else "")


def print_sheet(out, sid) -> Path:
    d = sheet.load(out, sid)
    if not d["items"]:
        raise ValueError("The sheet is still empty.")
    room = spells.Room(Path(out))
    title = d["head"].get("title") or "Exercise sheet"
    p = room.shelve(f"{spells.safe(title, 80)}{', version ' + d['version'] if d.get('version') else ''}.pdf", "sheet", sorted({e["from"][0] for e in d["items"] if e.get("from")}), folder=SHEETS)
    to_pdf(Path(out), {"sheet": d}, p, title)
    return p


def print_all(out, sid) -> list[Path]:
    """Every version, and the answers."""
    d = sheet.load(out, sid)
    if d.get("of"):
        d = sheet.load(out, d["of"])
    return [print_sheet(out, i) for i in [d["id"], *[v["id"] for v in d.get("versions", [])]]] + [print_key(out, d["id"])]


def print_key(out, sid) -> Path:
    k = sheet.key(out, sid)
    title = k["head"].get("title") or "Exercise sheet"
    p = spells.Room(Path(out)).shelve(f"{spells.safe(title, 80)}, answers.pdf", "sheet", [], folder=SHEETS)
    to_pdf(Path(out), {"key": k}, p, f"{title}, answers")
    return p


# ---------- from the page of the program to a PDF ----------
def to_pdf(out: Path, data: dict, target: Path, title="") -> None:
    """The browser of this computer prints the same page the reader edits, so both look alike."""
    page = out / f"print-{target.stat().st_ino if target.exists() else int(time.time() * 1000):x}.html"
    base = (out / "paper.html").read_text(encoding="utf-8")
    raw = json.dumps({**data, "title": title}, ensure_ascii=False).replace("</", "<\\/").replace("\u2028", " ").replace("\u2029", " ")
    page.write_text(base.replace("<!--data-->", f"<script>window.DATA={raw}</script>"), encoding="utf-8")
    try:
        print_page(page, target)
    finally:
        page.unlink(missing_ok=True)


def print_page(page: Path, target: Path) -> None:
    """A page of this computer printed by its own browser, without showing a window."""
    from .desk import browser
    exe = browser()
    if not exe:
        raise ValueError("No Edge, Chrome or Brave was found to make the PDF. Use “Print” and choose “Save as PDF”.")
    own = tempfile.mkdtemp(prefix="papershelf-print-")
    pdf = Path(own) / "page.pdf"
    ask = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--allow-file-access-from-files", f"--user-data-dir={Path(own) / 'browser'}", "--no-pdf-header-footer", "--virtual-time-budget=15000", f"--print-to-pdf={pdf}", page.resolve().as_uri()]
    if sys.platform.startswith("linux"):
        ask.insert(1, "--no-sandbox")
    try:
        flags = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
        subprocess.run(ask, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120, **flags)
        last = -1
        for _ in range(150):                    # Edge may answer before the file is complete
            now = pdf.stat().st_size if pdf.exists() else -1
            if now > 0 and now == last:
                break
            last = now
            time.sleep(.2)
        if not pdf.exists() or not pdf.read_bytes()[:5] == b"%PDF-":
            raise ValueError("The browser did not make the PDF. Use “Print” and choose “Save as PDF”.")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pdf, target)
    except subprocess.TimeoutExpired as e:
        raise ValueError("The browser took too long to make the PDF. Try again.") from e
    finally:
        shutil.rmtree(own, ignore_errors=True)


# ---------- LaTeX ----------
SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "$": r"\$"}


def _plain(t: str) -> str:
    return "".join(SPECIAL.get(c, c) for c in t)


def _line(t: str) -> str:
    bits = re.split(r"(\$[^$]*\$)", t)
    return "".join(b if b.startswith("$") and len(b) > 2 else _plain(b) for b in bits)


def _paragraph(t: str) -> str:
    t, deep = t.lstrip("\t"), t.startswith("\t")
    if re.fullmatch(r"\s*\$[^$]+\$\s*", t):
        return "\\[" + t.strip()[1:-1] + "\\]"
    m = re.match(r"^(\d{1,2}[).]\s+[a-h]\)|\d{1,2}[).]|[a-h]\))\s+(.*)$", t, re.S)
    if m:
        return f"\\q{'q' if deep else ''}{{{_plain(m[1])}}}{{{_line(m[2])}}}"
    return _line(t) + "\n"


def tex(out, sid) -> tuple[str, bytes]:
    d = sheet.load(out, sid)
    H, L = d["head"], d["look"]
    french = H.get("lang", "fr") == "fr"
    P = lambda k: _plain(str(H.get(k) or ""))
    total = sum(float(e["points"]) for e in d["items"] if re.fullmatch(r"\d+(\.\d+)?", str(e.get("points") or "")))
    body, files = [], {}
    for n, e in enumerate(d["items"], 1):
        num = str(n) if L.get("renumber", True) else e.get("n") or ""
        name = f"{e.get('word') or ('Exercice' if french else 'Exercise')} {num}".strip()
        pts = f" ({str(e['points']).replace('.', ',' if french else '.')} {'pts' if str(e['points']) != '1' else 'pt'})" if e.get("points") else ""
        body.append(f"\\exo{{{_plain(name)}{_plain(' : ' + e['title']) if e.get('title') else ''}}}{{{pts}}}")
        for k, f in enumerate(e.get("figures", []), 1):
            m = re.match(r"data:image/(\w+);base64,(.*)$", f.get("png") or f["src"], re.S)
            if not m:
                continue
            import base64
            im = cutout.white(Image.open(io.BytesIO(base64.b64decode(m[2]))))
            b = io.BytesIO()
            im.save(b, "PNG")
            files[f"figure-{n}-{k}.png"] = b.getvalue()
            w = max(.1, min(1, float(f.get("wide") or .4)))
            if f.get("at", "right") in ("right", "left") and w <= .6:
                body.append(f"\\begin{{wrapfigure}}{{{f.get('at', 'right')[0]}}}{{{w:.2f}\\linewidth}}\\centering\\includegraphics[width=\\linewidth]{{figure-{n}-{k}.png}}\\end{{wrapfigure}}")
            else:
                body.append(f"\\begin{{center}}\\includegraphics[width={w:.2f}\\linewidth]{{figure-{n}-{k}.png}}\\end{{center}}")
        body += [_paragraph(t) for t in e["text"].split("\n") if t.strip()]
        body.append("\\answers{%d}\n" % int(e.get("lines") or 0))
    if d.get("version"):
        H = {**H, "title": f"{H.get('title') or ''} (version {d['version']})".strip()}
    head = f"""\\begin{{tabular}}{{|p{{.29\\linewidth}}|p{{.36\\linewidth}}|p{{.23\\linewidth}}|}}\\hline
{P('school')} & \\centering\\textbf{{{P('title')}}}\\\\ {P('subject')} & {P('klass')}\\newline {P('time')}\\tabularnewline
{P('teacher')} & \\centering {P('year')} & {f"/ {total:g}" if total else ""}\\tabularnewline\\hline
\\end{{tabular}}\\par\\medskip"""
    head = head.replace("\\\\ ", "\\newline ")
    t = f"""% Made with Papershelf. Compile with XeLaTeX or LuaLaTeX.
\\documentclass[{int(L.get('size') or 11)}pt,a4paper]{{article}}
\\usepackage[margin=1.8cm]{{geometry}}
\\usepackage{{amsmath,amssymb,graphicx,wrapfig,fontspec}}
\\usepackage{'[french]' if french else '[english]'}{{babel}}
\\setlength{{\\parindent}}{{0pt}}\\setlength{{\\parskip}}{{4pt}}
\\newcommand{{\\exo}}[2]{{\\par\\bigskip\\textbf{{\\large #1}}#2\\par\\nopagebreak}}
\\newcommand{{\\q}}[2]{{\\par\\hangindent=1.6em\\hangafter=1 #1 #2\\par}}
\\newcommand{{\\qq}}[2]{{\\par\\leftskip=1.6em\\hangindent=1.6em\\hangafter=1 #1 #2\\par\\leftskip=0pt}}
\\newcount\\k\\newcommand{{\\answers}}[1]{{\\k=#1\\loop\\ifnum\\k>0 \\par\\vspace{{4mm}}\\dotfill\\advance\\k by -1\\repeat\\par}}
\\begin{{document}}
{head}
""" + "\n".join(body) + "\n\\end{document}\n"
    b = io.BytesIO()
    name = spells.safe(d["head"].get("title") or "sheet", 60) + (f", version {d['version']}" if d.get("version") else "")
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("sheet.tex", t)
        for f, raw in files.items():
            z.writestr(f, raw)
    return name + ".zip", b.getvalue()
