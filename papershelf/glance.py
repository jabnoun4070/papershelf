"""A look at a file without opening it: a small picture of its first page, or its first words. Nothing in the file is run or changed."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import threading
import warnings
import zipfile
from pathlib import Path

from PIL import Image, ImageOps

from . import cloud

SIDES = (320, 1000)
KEEP = 150_000_000                              # the small pictures take at most this much room
ONE = threading.Semaphore(2)                    # two at a time, so that the page stays quick
PICTURES = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic", ".heif", ".ico", ".jfif"}
WORDS = {".txt", ".md", ".py", ".js", ".ts", ".c", ".h", ".cpp", ".hpp", ".java", ".cs", ".php", ".rb", ".go", ".rs", ".sql", ".r", ".m", ".tex", ".bib", ".ris", ".json", ".xml", ".yml", ".yaml", ".ini", ".cfg", ".toml", ".css", ".html", ".htm", ".log", ".sh", ".bat", ".ps1", ".rst", ".srt", ".vtt", ".kt", ".swift", ".cls", ".sty"}


def thumb(out: Path, p: Path, side: int) -> Path | None:
    """A small picture of a photo or of the first page of a PDF. It is made once and kept until the file changes."""
    side = min(SIDES, key=lambda s: abs(s - side))
    s = p.stat()
    end = p.suffix.lower()
    if cloud.only(s) or end not in PICTURES and end != ".pdf" or not 0 < s.st_size < 400_000_000:
        return None
    room = Path(out) / "thumbs"
    f = room / f"{hashlib.sha1(f'{p}|{s.st_mtime_ns}|{s.st_size}|{side}'.encode('utf-8', 'surrogatepass')).hexdigest()}.webp"
    if f.is_file():
        return f if f.stat().st_size else None
    with ONE:
        room.mkdir(exist_ok=True)
        data = b""
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                im = _page(p, side) if end == ".pdf" else _picture(p, side)
            b = io.BytesIO()
            im.save(b, "WEBP", quality=80)
            data = b.getvalue()
        except Exception:                       # a damaged file has no picture, and is not tried again
            pass
        f.write_bytes(data)
    _tidy(room)
    return f if data else None


def _picture(p, side):
    if p.suffix.lower() in (".heic", ".heif"):
        import pillow_heif
        pillow_heif.register_heif_opener()
    with Image.open(p) as im:
        im.draft("RGB", (side, side))
        im = ImageOps.exif_transpose(im)
        im.thumbnail((side, side))
        return im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")


def _page(p, side):
    import pypdfium2 as pdfium
    with pdfium.PdfDocument(str(p)) as pdf:
        w, h = pdf[0].get_size()
        return pdf[0].render(scale=side / max(w, h, 1)).to_pil().convert("RGB")


_last = [0.0]


def _tidy(room: Path) -> None:
    import time
    if time.monotonic() - _last[0] < 120:
        return
    _last[0] = time.monotonic()
    l = sorted(((f.stat().st_mtime, f.stat().st_size, f) for f in room.glob("*.webp")), reverse=True)
    n = 0
    for _, size, f in l:
        n += size
        if n > KEEP:
            f.unlink(missing_ok=True)


def _text(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw[:len(raw) // 2 * 2].decode("utf-16", "replace")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError as e:
            if enc == "utf-8-sig" and e.start > len(raw) - 5:       # a letter that was cut in two at the end
                return raw[:e.start].decode("utf-8", "replace")
    return raw.decode("latin-1")


def _cells(rows) -> list:
    out = [[str("" if c is None else c)[:40] for c in r[:6]] for r in rows][:9]
    wide = max((n + 1 for r in out for n, c in enumerate(r) if c.strip()), default=0)
    return [r[:wide] for r in out] if wide else []


def peek(p: Path) -> dict:
    """The first words, the first rows, or the names inside an archive."""
    end = p.suffix.lower()
    try:
        if end in (".csv", ".tsv"):
            with open(p, "rb") as f:
                t = _text(f.read(20_000))
            try:
                how = csv.Sniffer().sniff(t[:4000], ",;\t|")
            except csv.Error:
                how = "excel-tab" if end == ".tsv" else "excel"
            return {"rows": _cells(list(csv.reader(io.StringIO(t), how))[:9])}
        if end in WORDS:
            with open(p, "rb") as f:
                raw = f.read(4000)
            return {"text": _text(raw)[:1800]} if b"\0" not in raw[:1000] or raw[:2] in (b"\xff\xfe", b"\xfe\xff") else {}
        if end in (".zip", ".docx", ".pptx", ".xlsx", ".odt", ".epub"):
            with zipfile.ZipFile(p) as z:
                if end == ".zip":
                    n = [i for i in z.infolist() if not i.is_dir()]
                    return {"names": [i.filename for i in n[:12]], "n": len(n)}
                if end == ".xlsx":
                    import openpyxl
                    book = openpyxl.load_workbook(p, read_only=True, data_only=True)
                    try:
                        return {"rows": _cells(list(book.worksheets[0].iter_rows(max_row=9, max_col=6, values_only=True))), "sheets": book.sheetnames[:8]}
                    finally:
                        book.close()
                part = {".docx": "word/document.xml", ".pptx": "ppt/slides/slide1.xml", ".odt": "content.xml"}.get(end)
                if part and z.getinfo(part).file_size < 40_000_000:
                    x = z.read(part).decode("utf-8", "replace")
                    x = re.sub(r"</(?:w:p|a:p|text:p|text:h)>", "\n", x)
                    from html import unescape
                    return {"text": re.sub(r"\n\s*\n+", "\n", unescape(re.sub(r"<[^>]+>", "", x)))[:1800].strip()}
    except (OSError, ValueError, KeyError, IndexError, zipfile.BadZipFile, csv.Error):
        return {}
    except Exception:                           # any other fault of a strange file: there is simply no preview
        return {}
    return {}
