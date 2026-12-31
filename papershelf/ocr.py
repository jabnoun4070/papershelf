"""Make scanned or photographed pages searchable without changing their look.

The page keeps its original image. The recognised words are added on top as
invisible text, at the position where they are printed, so they can be
selected, copied and searched.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pikepdf
import pypdfium2 as pdfium
from PIL import Image, ImageFilter, ImageOps

from . import pulse

DPI = 300
SIDE = 0                        # how many pages are read beside each other, 0: from the number of cores
OWN = Path(sys.executable).parent.parent / "tesseract" / "tesseract.exe"       # the one that the Windows installer of Papershelf brings
MINE = Path(__file__).parent / "tessdata"       # Arabic letters for Tesseract, so that nothing more has to be installed
IMAGES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}


class OcrMissing(RuntimeError):
    pass


def program() -> str | None:
    """Tesseract: the one of the installer first, since its languages are known, then any other, also when it is not in the PATH."""
    for p in (str(OWN), shutil.which("tesseract"), r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")):
        if p and os.path.isfile(p):
            return p
    return None


def languages() -> set[str]:
    if not program():
        return set()
    r = subprocess.run([program(), "--list-langs"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=_env())
    return {x.strip() for x in r.stdout.splitlines()[1:] if x.strip()}


def pick_languages(wanted: str) -> str:
    have = languages()
    if not have:
        raise OcrMissing("Tesseract is not installed, so scanned pages cannot be read. See the README for the install command.")
    use = [x for x in wanted.split("+") if x in have]
    if not use:
        raise OcrMissing(f"Tesseract has no language data for {wanted}. Installed: {', '.join(sorted(have))}.")
    return "+".join(use)


def images_to_pdf(paths: list[Path], out: Path) -> None:
    """Put photos or scans in a PDF, one per page, pixels untouched when possible."""
    pdf = pikepdf.new()
    for p in paths:
        with Image.open(p) as im:
            turned = im.getexif().get(274, 1) != 1
            w, h = im.size
            dpi = im.info.get("dpi", (0, 0))[0]
            jpeg = im.format == "JPEG" and im.mode in ("RGB", "L") and not turned
            if not jpeg:
                im = ImageOps.exif_transpose(im)
                if im.mode in ("RGBA", "LA", "P"):
                    im = im.convert("RGBA")
                    flat = Image.new("RGB", im.size, "white")
                    flat.paste(im, mask=im.getchannel("A"))
                    im = flat
                im = im.convert("RGB")
                w, h = im.size
                data = im.tobytes()
        if dpi and 70 < dpi < 1300 and w / dpi * 72 < 1500:
            pw, ph = w / dpi * 72, h / dpi * 72
        else:                                   # a photo: fit it to A4
            pw, ph = (595.0, 595.0 * h / w) if h >= w else (842.0, 842.0 * h / w)
        if jpeg:
            xobj = pikepdf.Stream(pdf, p.read_bytes(), Filter=pikepdf.Name.DCTDecode)
            xobj.ColorSpace = pikepdf.Name.DeviceRGB if _channels(p) == 3 else pikepdf.Name.DeviceGray
        else:
            xobj = pikepdf.Stream(pdf, data)
            xobj.ColorSpace = pikepdf.Name.DeviceRGB
        xobj.Type, xobj.Subtype = pikepdf.Name.XObject, pikepdf.Name.Image
        xobj.Width, xobj.Height, xobj.BitsPerComponent = w, h, 8
        page = pdf.add_blank_page(page_size=(min(14_400, max(3, pw)), min(14_400, max(3, ph))))
        page.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=pdf.make_indirect(xobj)))
        page.Contents = pdf.make_stream(f"q {pw:.3f} 0 0 {ph:.3f} 0 0 cm /Im0 Do Q".encode())
    pdf.save(out, compress_streams=True)


def _channels(p: Path) -> int:
    with Image.open(p) as im:
        return len(im.getbands())


def pages_without_text(pdf: pdfium.PdfDocument) -> list[int]:
    """Pages that show an image but contain almost no text."""
    out = []
    for i in range(len(pdf)):
        pulse.beat()
        page = pdf[i]
        tp = page.get_textpage()
        n = len(re.sub(r"\s+", "", tp.get_text_range()))
        tp.close()
        if n < 25:
            w, h = page.get_size()
            area = 0.0
            for o in page.get_objects(max_depth=3):
                if o.type == pdfium.raw.FPDF_PAGEOBJ_IMAGE:
                    x0, y0, x1, y1 = o.get_bounds()
                    area = max(area, abs((x1 - x0) * (y1 - y0)) if o.level == 0 else w * h)
            if area > 0.25 * w * h:
                out.append(i)
        page.close()
    return out


def _even_light(im: Image.Image) -> Image.Image:
    """Flatten shadows so that OCR sees dark text on an even background."""
    g = im.convert("L")
    small = g.resize((max(1, g.width // 12), max(1, g.height // 12)), Image.BILINEAR)
    bg = small.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(4)).resize(g.size, Image.BILINEAR)
    a = np.asarray(g, dtype=np.float32) / np.maximum(np.asarray(bg, dtype=np.float32), 24) * 245
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _uneven(im: Image.Image) -> bool:
    t = np.asarray(im.convert("L").resize((24, 24), Image.BOX).filter(ImageFilter.MaxFilter(3)), dtype=np.float32)
    return float(np.percentile(t, 95) - np.percentile(t, 10)) > 28


def _orientation(png: str) -> tuple[int, str]:
    """How much the page has to be turned, and the script it is written in."""
    r = subprocess.run([program(), png, "-", "--psm", "0"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=_env())
    rot = re.search(r"Rotate: (\d+)", r.stdout)
    conf = re.search(r"Orientation confidence: ([\d.]+)", r.stdout)
    script = re.search(r"Script: (\w+)", r.stdout)
    return int(rot[1]) if rot and conf and float(conf[1]) > 2.5 else 0, script[1] if script else ""


def _env():
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    if program() == str(OWN):                   # another Tesseract may have left its folder here
        env["TESSDATA_PREFIX"] = str(OWN.parent / "tessdata")
    return env


def _run(png, base, lang, dpi, psm="3", more=("-c", "tessedit_create_tsv=1")):
    own = ["--tessdata-dir", str(MINE)] if lang == "ara" else []
    r = subprocess.run([program(), png, base, *own, "-l", lang, "--dpi", str(dpi), "--psm", psm, *more], capture_output=True, text=True, encoding="utf-8", errors="replace", env=_env())
    if r.returncode:
        raise RuntimeError(f"Tesseract failed: {r.stderr.strip()[-200:]}")


def _words(tsv: str) -> list:
    """[x0, top, x1, bottom, text, confidence, height of its line] in pixels."""
    out, line, n = [], None, 0
    for row in Path(tsv).read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
        c = row.split("\t")
        if len(c) < 12:
            continue
        x, y, w, h = map(int, c[6:10])
        if c[0] == "4":
            line, n = (y, h), n + 1
        elif c[0] == "5" and c[11].strip():
            out.append([x, y, x + w, y + h, re.sub("[\u200e\u200f\u202a-\u202e]", "", c[11]).strip(), float(c[10]), line[1] if line else h, line[0] if line else y, n])
    kept: list = []
    for w in sorted((w for w in out if w[4]), key=lambda w: -w[5]):     # the same word found twice
        if not any(min(w[2], o[2]) - max(w[0], o[0]) > .55 * min(w[2] - w[0], o[2] - o[0]) and min(w[3], o[3]) - max(w[1], o[1]) > .55 * min(w[3] - w[1], o[3] - o[1]) for o in kept):
            kept.append(w)
    kept = {id(w) for w in kept}
    return [w for w in out if id(w) in kept]


def plain(im: Image.Image) -> str:
    """The words of one picture, line by line."""
    have, scale = languages(), max(1.0, min(3.0, 1800 / max(im.size)))
    if scale > 1.05:
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
    with tempfile.TemporaryDirectory() as tmp:
        im.save(f"{tmp}/p.png", dpi=(DPI, DPI))
        _, script = _orientation(f"{tmp}/p.png")
        lang = "ara" if script == "Arabic" else "+".join(x for x in ("eng", "fra") if x in have)
        _run(f"{tmp}/p.png", f"{tmp}/o", lang, DPI, "11" if script != "Arabic" else "3")
        rows: dict = {}
        for w in _words(f"{tmp}/o.tsv"):
            if w[5] > 40 and re.search(r"\w", w[4]):
                rows.setdefault(w[8], []).append(w)
    lines = [" ".join(w[4] for w in r) for r in rows.values()]
    return "\n".join(t for t in lines if len(t) > 1)


def _tilt(g: Image.Image) -> float:
    """How many degrees the lines of a scan lean."""
    small = g.resize((max(1, g.width // 4), max(1, g.height // 4)), Image.BOX)
    ys, xs = np.nonzero(np.asarray(small) < 140)
    if len(ys) < 500:
        return 0.0
    if len(ys) > 60_000:
        k = np.random.default_rng(1).choice(len(ys), 60_000, replace=False)
        ys, xs = ys[k], xs[k]

    def sharp(t):                               # rows of text give high and low sums only when they are level
        h = np.bincount((ys - xs * np.tan(np.radians(t))).round().astype(int) + 400, minlength=small.height + 800).astype(float)
        return float((h ** 2).sum()), round(float(t), 2)
    near = max(sharp(t) for t in np.arange(-4, 4.01, .4))[1]
    best = max(sharp(t) for t in np.arange(near - .4, near + .41, .1))[1]
    return best if abs(best) >= .3 else 0.0


def _long(a, n):
    """The parts of a black and white picture that belong to a straight stroke of n points."""
    c = np.cumsum(np.pad(a, ((0, 0), (1, 0))), 1, dtype=np.int32)
    ok = (c[:, n:] - c[:, :-n]) >= n * .97
    d = np.zeros((a.shape[0], a.shape[1] + 1), np.int32)
    d[:, :a.shape[1] - n + 1] += ok
    d[:, n:] -= ok
    return np.cumsum(d, 1)[:, :a.shape[1]] > 0


def _without_rules(g: Image.Image) -> tuple[Image.Image, int]:
    """Erase the lines of tables, which hide the words beside them. Also counts the rows of a table made of single lines."""
    b = np.asarray(g)
    if min(b.shape) < 400:
        return g, 0
    a = b < 150
    across = _long(a, 150)
    m = across | _long(a.T, 120).T
    rows = across.sum(1) > .3 * a.shape[1]
    at = np.flatnonzero(rows[1:] & ~rows[:-1])
    n = len(at) if len(at) > 4 and np.median(np.diff(at)) < 130 else 0      # one line of text in each row
    for d in (1, 2):
        m |= np.roll(m, 1, 0) | np.roll(m, -1, 0)
        m |= np.roll(m, 1, 1) | np.roll(m, -1, 1)
    if n:                                       # only inside the table: large letters elsewhere have long strokes too
        b = b.copy()
        inside = b[max(at[0] - 6, 0):at[-1] + 12]
        inside[m[max(at[0] - 6, 0):at[-1] + 12]] = 255
    return Image.fromarray(b), n


def _arabic(im: Image.Image, tmp: str, dpi: int, latin: str) -> tuple[list, float]:
    """The words of an Arabic page. Numbers and Latin words are taken from a second reading made for them."""
    dark = Image.fromarray(np.asarray(im.convert("RGB")).min(2))    # coloured ink becomes as dark as black ink
    lean = _tilt(dark)
    turn = lambda x: x.rotate(lean, resample=Image.BICUBIC, fillcolor=255) if lean else x
    g, rows = _without_rules(turn(dark))
    if not rows:
        g = turn(im.convert("L"))
    png = f"{tmp}/ar.png"
    g.save(png, dpi=(dpi, dpi))
    psm = "4" if rows else "3"
    if latin:
        second = threading.Thread(target=lambda: subprocess.run([program(), png, f"{tmp}/la", "-l", latin, "--dpi", str(dpi), "--psm", psm, "-c", "tessedit_create_tsv=1"], capture_output=True, env=_env()))
        second.start()
    _run(png, f"{tmp}/ar", "ara", dpi, psm, ("-c", "tessedit_create_tsv=1", "-c", "tessedit_create_pdf=1", "-c", "textonly_pdf=1"))
    words = _words(f"{tmp}/ar.tsv")
    words += _left_out(g, words, tmp, dpi)
    if latin:
        second.join()
        words = _both(words, _words(f"{tmp}/la.tsv")) if Path(f"{tmp}/la.tsv").exists() else words
    if lean:                                    # back to the place on the page as it is
        s, c, cx, cy = np.sin(np.radians(lean)), np.cos(np.radians(lean)), g.width / 2, g.height / 2
        for w in words:
            x, y = (w[0] + w[2]) / 2 - cx, (w[1] + w[3]) / 2 - cy
            dx, dy = x * c - y * s + cx - (w[0] + w[2]) / 2, x * s + y * c + cy - (w[1] + w[3]) / 2
            w[0], w[2], w[1], w[3], w[7] = w[0] + dx, w[2] + dx, w[1] + dy, w[3] + dy, w[7] + dy
    return words, lean


def _left_out(g: Image.Image, words: list, tmp: str, dpi: int) -> list:
    """Tesseract sometimes passes over a whole line, often the title. Rows of ink without any word are read once more, each by itself."""
    if len(words) < 5:
        return []
    ink = np.asarray(g.convert("L")) < 140
    tall = float(np.median([w[3] - w[1] for w in words]))
    row = np.convolve(ink.sum(1) > .002 * g.width, np.ones(int(.3 * tall) | 1), "same") > 0        # dots and letters of one line together
    for w in words:
        row[max(0, int(w[1] - .2 * tall)):int(w[3] + .2 * tall)] = False
    edge = np.flatnonzero(np.diff(np.concatenate(([0], row.astype(np.int8), [0]))))
    out, last = [], max(w[8] for w in words)
    for k, (a, b) in enumerate([(a, b) for a, b in zip(edge[::2], edge[1::2]) if .5 * tall < b - a < 3 * tall][:6]):
        cols = np.flatnonzero(ink[a:b].any(0))
        if len(cols) < 3 * tall or ink[a:b, cols[0]:cols[-1]].mean() > .5:      # too short for a line, or a dark picture
            continue
        top, left, pad = max(0, a - int(.6 * tall)), max(0, cols[0] - 30), Image.new("L", (cols[-1] - cols[0] + 90, b - a + int(1.2 * tall) + 40), 255)
        pad.paste(g.convert("L").crop((left, top, cols[-1] + 30, b + int(.6 * tall))), (20, 20))
        pad.save(f"{tmp}/line.png", dpi=(dpi, dpi))
        _run(f"{tmp}/line.png", f"{tmp}/line", "ara", dpi, "6", ("-c", "tessedit_create_tsv=1"))
        got = [w for w in _words(f"{tmp}/line.tsv") if a - .3 * tall < (w[1] + w[3]) / 2 + top - 20 < b + .3 * tall]
        if len(got) > 1 and sum(w[5] for w in got) / len(got) > 65:
            for w in got:
                w[0], w[2], w[1], w[3], w[7], w[8] = w[0] + left - 20, w[2] + left - 20, w[1] + top - 20, w[3] + top - 20, w[7] + top - 20, last + 1 + k
            out += got
    return out


def _both(ar: list, la: list) -> list:
    """Numbers, addresses and Latin words of the second reading, put in the place of what the Arabic reading made of them."""
    put, gone = {}, set()
    for w in la:
        t = re.sub("[—–-]{2,}", "—", w[4]).strip("|_~.,;:'\"“”‘’")
        digits, latin = len(re.findall(r"\d", t)), len(re.findall("[A-Za-zÀ-ÿ]", t))
        if not re.fullmatch(r"[\w./:@%+,()—–&€$-]+", t) or not (digits > 1 and digits > .4 * len(t) and w[5] > 45 or latin > 2 and w[5] > 70):
            continue
        over = [k for k, a in enumerate(ar) if min(a[2], w[2]) - max(a[0], w[0]) > .5 * min(a[2] - a[0], w[2] - w[0]) and min(a[3], w[3]) - max(a[1], w[1]) > .4 * min(a[3] - a[1], w[3] - w[1])]
        arabic = [a for a in (ar[k] for k in over) if re.search("[\u0621-\u064a]{3}", a[4])]
        if arabic and (not digits or max(a[5] for a in arabic) > 40) or not over and w[5] < 82:     # an Arabic word that only looks like Latin letters
            continue
        if over and digits and all(re.sub(r"\W", "", ar[k][4]).isdigit() and ar[k][5] > w[5] and len(ar[k][4]) >= len(t) for k in over):
            continue
        sure = min(w[5], 50) if any(re.search("[\u0621-\u064a]", ar[k][4]) for k in over) else w[5]      # "15 and 16" is easily read as 515 16
        if over:
            k = min(over)
        else:                                   # nothing was read here before: beside the nearest word of the same line
            same = [k for k, a in enumerate(ar) if min(a[3], w[3]) - max(a[1], w[1]) > .4 * (w[3] - w[1])]
            k = min(same, key=lambda k: abs(ar[k][0] - w[2])) if same else None
        gone |= set(over)
        near = ar[k] if k is not None else w
        put.setdefault(k, []).append([*w[:4], t, sure, near[6], near[7], near[8] if k is not None else 10_000 + w[8]])
    out = []
    for k, a in enumerate(ar):
        if k not in gone:
            out.append(a)
        out += put.get(k, [])
    return out + put.get(None, [])


def add_text_layer(src: Path, out: Path, pages: list[int] | None = None, lang: str = "eng+fra", log=None, again=(), more=(), eyed=None) -> dict:
    """Write a copy of *src* where the given pages can be searched.

    again: pages whose stored letters are wrong. more: pages with a header and a picture of text. For these the words are only returned.
    eyed: pages that the eyes have read already. They read the pages of a short scan, and of a long one those that Tesseract could not read well.
    Returns the words of Arabic pages with their place, because the text layer of a PDF does not keep them in order.
    """
    have = languages()
    use = "+".join(x for x in lang.split("+") if x in have)
    from . import seen as look
    sees = look.ready()
    if not have and (not sees or again or more):
        pick_languages(lang)                    # says what is missing
    view = pdfium.PdfDocument(str(src))
    todo = pages_without_text(view) if pages is None else list(pages)
    turned, given, extra, doubt, seen, eyed, kept = 0, {}, {}, {}, set(), dict(eyed or {}), {}
    all_ = sees and (len(todo) <= look.FEW or not have)

    def read(i, clean, dpi, folder):
        """Everything Tesseract does for one page. Runs beside other pages."""
        png = f"{folder}/p.png"
        clean.save(png, dpi=(dpi, dpi))
        rot, script = _orientation(png) if i not in again else (0, "Arabic")
        if rot and i in todo:                   # sideways scan: the page is turned for the reader too
            clean = clean.rotate(-rot, expand=True)
            clean.save(png, dpi=(dpi, dpi))
        else:
            rot = 0
        arabic, words, lean = script == "Arabic" or lang == "ara" or not use, [], 0.0
        if not arabic:
            _run(png, f"{folder}/p", use, dpi, more=("-c", "tessedit_create_tsv=1", "-c", "tessedit_create_pdf=1", "-c", "textonly_pdf=1"))
            words = _words(f"{folder}/p.tsv")
            if script in ("", "Latin") and (not words or np.median([x[5] for x in words]) < 45):      # too few letters to know the script
                other, _ = _arabic(clean, folder, dpi, use.split("+")[0])
                arabic = len(other) > 2 and np.median([x[5] for x in other]) > 60
        if arabic:
            words, lean = _arabic(clean, folder, dpi, "" if i in again else "eng" if "eng" in have else use.split("+")[0])
        return i, rot, arabic, words, lean
    every, side = [*todo, *again, *more], SIDE or max(1, min(4, (os.cpu_count() or 2) // 2 + 1))
    with pikepdf.open(src) as pdf, tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(side) as pool:
        for at in range(0, len(every), side):
            pulse.beat(pulse.PAGE * 2)
            jobs, sizes, shown, by_eye = [], {}, {}, {}
            for i in every[at:at + side]:
                if log:
                    log(len(sizes) + at + 1, len(every))
                page = view[i]
                w, h = page.get_size()
                scale = min(DPI / 72, 5200 / max(w, h))
                im = page.render(scale=scale).to_pil().convert("RGB")
                page.close()
                sizes[i] = (w, h, scale)
                if i in todo and (i in eyed or all_):
                    by_eye[i] = eyed.get(i) or look.page(im)
                    if by_eye[i]["lines"] or not have:
                        continue
                    by_eye.pop(i)
                if sees and i in todo:
                    shown[i] = im
                Path(f"{tmp}/{i}").mkdir()
                jobs.append(pool.submit(read, i, _even_light(im) if _uneven(im) else im, round(72 * scale), f"{tmp}/{i}"))
            done = [j.result() for j in jobs]
            for i, rot, arabic, words, lean in done:
                if i in shown and (len(words) < 8 or np.median([x[5] for x in words]) < 72):      # Tesseract is not sure of this page
                    p = look.page(shown[i])
                    if p["lines"] and p["sure"] > .75 and sum(len(l["text"]) for l in p["lines"]) > .5 * sum(len(x[4]) for x in words):
                        by_eye[i] = p
            for i, p in by_eye.items():
                w, h, _ = sizes[i]
                target = pdf.pages[i]
                if p["turn"]:
                    target.rotate(p["turn"], relative=True)
                    w, h = (h, w) if p["turn"] in (90, 270) else (w, h)
                    turned += 1
                given[i + 1], kept[i + 1] = look.points(p, w), look.kept(p)
                seen.add("ara" if p["ar"] else use or "eng")
                with look.layer(given[i + 1], w, h) as layer:
                    _overlay(pdf, target, layer.pages[0], w, h)
                pulse.beat()
            for i, rot, arabic, words, lean in done:
                if i in by_eye:
                    continue
                w, h, scale = sizes[i]
                target = pdf.pages[i]
                if rot:
                    target.rotate(rot, relative=True)
                    w, h = (h, w) if rot in (90, 270) else (w, h)
                    turned += 1
                seen.add("ara" if arabic else use)
                words = [[*(round(v / scale, 1) for v in x[:4]), x[4], round(x[5]), round(x[6] / scale, 1), round(x[7] / scale, 1), x[8]] for x in words]
                doubt[i + 1] = [x[:4] for x in words if x[5] < 45 and re.search(r"\w", x[4])]
                if i in more:
                    extra[i + 1] = [x for x in words if x[5] >= 45]
                elif arabic:
                    given[i + 1] = words
                if i in todo:
                    with pikepdf.open(f"{tmp}/{i}/{'ar' if arabic else 'p'}.pdf") as layer:
                        _overlay(pdf, target, layer.pages[0], w, h, lean)
        if todo:
            pdf.save(out)
    view.close()
    return {"pages": [i + 1 for i in todo], "turned": turned, "lang": "+".join(sorted(seen)), "words": given, "extra": extra, "seen": kept, "doubt": {k: v for k, v in doubt.items() if v}}


def pages_to_repair(pdf: pdfium.PdfDocument) -> tuple[list[int], list[int]]:
    """Pages whose Arabic letters are stored wrongly, and pages with a header over a picture of text."""
    from .arabic import LETTER, broken
    texts, more = [], []
    for i in range(len(pdf)):
        pulse.beat()
        page = pdf[i]
        tp = page.get_textpage()
        t = tp.get_text_range()
        tp.close()
        texts.append(t)
        if 25 <= len(re.sub(r"\s+", "", t)) < 160 and _shows_text(page):
            more.append(i)
        page.close()
    whole = broken("\n".join(texts))
    again = [i for i, t in enumerate(texts) if i not in more and len(LETTER.findall(t)) > 20 and (whole or broken(t))]
    return again, more


def _shows_text(page) -> bool:
    """A large picture that looks like a printed sheet: mostly white, with thin dark marks."""
    w, h = page.get_size()
    for o in page.get_objects(max_depth=2):
        if o.type == pdfium.raw.FPDF_PAGEOBJ_IMAGE:
            x0, y0, x1, y1 = o.get_bounds()
            if (x1 - x0) * (y1 - y0) > .35 * w * h:
                a = np.asarray(page.render(scale=.8).to_pil().convert("L"))
                return bool((a > 235).mean() > .62 and .003 < (a < 110).mean() < .2)
    return False


def _overlay(pdf, target, layer, w, h, lean=0.0):
    """Place the upright text layer over a page, whatever the page rotation."""
    box = [float(v) for v in target.cropbox]
    bw, bh = box[2] - box[0], box[3] - box[1]
    lw, lh = float(layer.mediabox[2]), float(layer.mediabox[3])
    sx, sy = w / lw, h / lh
    rot = int(target.obj.get("/Rotate", _inherited_rotation(target))) % 360
    m = {0: (sx, 0, 0, sy, box[0], box[1]),
         90: (0, sx, -sy, 0, box[0] + bw, box[1]),
         180: (-sx, 0, 0, -sy, box[0] + bw, box[1] + bh),
         270: (0, -sx, sy, 0, box[0], box[1] + bh)}[rot]
    form = pdf.copy_foreign(layer.as_form_xobject())
    name = target.add_resource(form, pikepdf.Name.XObject)
    target.contents_add(b"q\n", prepend=True)
    s, c = np.sin(np.radians(-lean)), np.cos(np.radians(-lean))         # the words were read on a straightened page
    back = (c, s, -s, c, lw / 2 - c * lw / 2 + s * lh / 2, lh / 2 - s * lw / 2 - c * lh / 2) if lean else (1, 0, 0, 1, 0, 0)
    target.contents_add(("\nQ\nq " + " ".join(f"{v:.6f}" for v in m) + " cm " + " ".join(f"{v:.6f}" for v in back) + f" cm {name} Do Q").encode())


def _inherited_rotation(page):
    node = page.obj
    while node is not None:
        if "/Rotate" in node:
            return int(node["/Rotate"])
        node = node.get("/Parent")
    return 0
