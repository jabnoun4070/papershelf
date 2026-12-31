"""Say what a file is by looking inside it. The extension only helps when the content leaves a doubt."""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

CODE = {".py": "Python", ".pyw": "Python", ".java": "Java", ".c": "C", ".h": "C", ".cpp": "C++", ".cc": "C++", ".cxx": "C++", ".hpp": "C++", ".cs": "C#",
        ".js": "JavaScript", ".mjs": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".php": "PHP", ".rb": "Ruby", ".go": "Go",
        ".rs": "Rust", ".kt": "Kotlin", ".swift": "Swift", ".scala": "Scala", ".r": "R", ".jl": "Julia", ".m": "MATLAB", ".lua": "Lua", ".pl": "Perl",
        ".sh": "Shell", ".bash": "Shell", ".bat": "Batch", ".cmd": "Batch", ".ps1": "PowerShell", ".sql": "SQL", ".cql": "CQL", ".cypher": "Cypher",
        ".css": "CSS", ".scss": "CSS", ".vue": "Vue", ".dart": "Dart", ".asm": "Assembly", ".s": "Assembly", ".vhd": "VHDL", ".v": "Verilog", ".pas": "Pascal",
        ".f90": "Fortran", ".hs": "Haskell", ".ml": "OCaml", ".lisp": "Lisp", ".prolog": "Prolog", ".rq": "SPARQL", ".ttl": "Turtle", ".dockerfile": "Dockerfile"}
SETTINGS = {".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".properties", ".env", ".gitignore", ".editorconfig", ".lock"}
PICTURES = {"png", "jpg", "gif", "webp", "tiff", "bmp", "heic"}
AUDIO = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma", ".opus"}
VIDEO = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".m4v", ".mpg", ".mpeg", ".3gp"}
NAMED = {"readme": "text", "license": "text", "licence": "text", "copying": "text", "authors": "text", "changelog": "text", "makefile": "code", "dockerfile": "code", "jenkinsfile": "code"}


class Kind:
    """family: how the file is read. what: its name for people. odd: the extension says something else."""

    def __init__(self, family, what, odd=""):
        self.family, self.what, self.odd = family, what, odd

    def __repr__(self):
        return f"{self.family} ({self.what})" + (f" odd: {self.odd}" if self.odd else "")


def identify(path: Path) -> Kind:
    path = Path(path)
    ext, size = path.suffix.lower(), path.stat().st_size
    if not size:
        return Kind("empty", "Empty file")
    with open(path, "rb") as f:
        head = f.read(8192)
    k = _signature(path, ext, head)
    if not k:
        text = decode(head, partial=True)
        k = _text(path, ext, text, size) if text is not None else _binary(ext)
    if ext and k.family not in ("unknown", "text", "code", "settings", "markup") and ext not in _usual(k):
        k.odd = ext
    if k.family in ("text", "code", "markup") and ext in {".pdf", ".docx", ".doc", ".pptx", ".xlsx", ".png", ".jpg", ".jpeg", ".gif", ".zip", ".rar", ".7z", ".mp3", ".mp4", ".epub"}:
        k.odd = ext
    return k


def _usual(k):
    return {"pdf": {".pdf"}, "word": {".docx", ".doc", ".docm", ".dotx", ".odt", ".rtf"}, "slides": {".pptx", ".ppt", ".pptm", ".ppsx", ".odp", ".potx"},
            "sheet": {".xlsx", ".xlsm", ".xltx", ".xls", ".ods"}, "oldsheet": {".xls"}, "opensheet": {".ods"}, "oldmail": {".msg"}, "picture": {".png", ".jpg", ".jpeg", ".jfif", ".gif", ".webp", ".tif", ".tiff", ".bmp", ".heic", ".heif"},
            "vector": {".svg"}, "web": {".html", ".htm", ".xhtml", ".mht"}, "table": {".csv", ".tsv", ".txt", ".tab", ".dat", ".data"}, "json": {".json", ".geojson", ".jsonl", ".ndjson", ".map", ".webmanifest"},
            "notebook": {".ipynb"}, "xml": {".xml", ".rss", ".atom", ".gpx", ".kml", ".eaf", ".xsd", ".xsl", ".rdf", ".owl", ".plist", ".resx", ".config", ".csproj", ".pom"},
            "database": {".db", ".sqlite", ".sqlite3", ".db3"}, "apple": {".pages", ".numbers", ".key"}, "archive": {".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".jar", ".war", ".apk", ".whl", ".gzip"}, "ebook": {".epub"}, "mail": {".eml", ".msg"},
            "calendar": {".ics"}, "cards": {".vcf"}, "references": {".bib", ".ris"}, "latex": {".tex", ".ltx", ".sty", ".cls"}, "array": {".npy", ".npz"}, "parquet": {".parquet", ".pq"}, "media": AUDIO | VIDEO, "postscript": {".eps", ".ps"}}.get(k.family, {""}) | {""}


def _signature(path, ext, h):
    if b"%PDF-" in h[:1024]:
        return Kind("pdf", "PDF")
    if h.startswith(b"\x89PNG"):
        return Kind("picture", "PNG picture")
    if h.startswith(b"\xff\xd8\xff"):
        return Kind("picture", "JPEG picture")
    if h[:6] in (b"GIF87a", b"GIF89a"):
        return Kind("picture", "GIF picture")
    if h[:4] == b"RIFF" and h[8:12] == b"WEBP":
        return Kind("picture", "WebP picture")
    if h[:4] in (b"II*\0", b"MM\0*"):
        return Kind("picture", "TIFF picture")
    if h[:2] == b"BM" and ext in (".bmp", ".dib", ""):
        return Kind("picture", "BMP picture")
    if h[4:8] == b"ftyp":
        return Kind("picture", "HEIC picture") if h[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"heim") else Kind("media", "Audio" if ext in AUDIO or h[8:11] == b"M4A" else "Video")
    if h[:4] == b"RIFF" and h[8:12] in (b"WAVE", b"AVI "):
        return Kind("media", "Audio" if h[8:12] == b"WAVE" else "Video")
    if h[:3] == b"ID3" or h[:4] in (b"fLaC", b"OggS") or h[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf1"):
        return Kind("media", "Audio")
    if h[:4] == b"\x1aE\xdf\xa3":
        return Kind("media", "Video")
    if h[:2] == b"PK" and h[2:4] in (b"\x03\x04", b"\x05\x06"):
        return _zip(path)
    if h[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        name = {".xls": ("oldsheet", "Old Excel workbook"), ".ppt": ("slides", "Old PowerPoint file"), ".msg": ("oldmail", "Outlook message")}.get(ext)
        return Kind(*(name or ("word", "Old Word document")))
    if h[:4] == b"Rar!":
        return Kind("archive", "RAR archive")
    if h[:6] == b"7z\xbc\xaf\x27\x1c":
        return Kind("archive", "7z archive")
    if h[:2] == b"\x1f\x8b" or h[:3] == b"BZh" or h[:6] == b"\xfd7zXZ\0" or h[257:262] == b"ustar":
        return Kind("archive", "TAR archive" if h[257:262] == b"ustar" or ".tar" in path.name.lower() or ext == ".tgz" else "Compressed file")
    if h[:16] == b"SQLite format 3\0":
        return Kind("database", "SQLite database")
    if h[:4] == b"PAR1":
        return Kind("parquet", "Parquet table")
    if h[:6] == b"\x93NUMPY":
        return Kind("array", "NumPy array")
    if h[:5] == b"{\\rtf":
        return Kind("word", "RTF document")
    if h[:4] == b"%!PS" or h[:4] == b"\xc5\xd0\xd3\xc6":
        return Kind("postscript", "PostScript picture")
    if h[:4] in (b"\0\1\0\0", b"OTTO", b"wOFF", b"wOF2", b"true"):
        return Kind("unknown", "Font")
    if h[:2] == b"MZ":
        return Kind("unknown", "Windows program")
    if h[:4] == b"\x7fELF":
        return Kind("unknown", "Linux program")
    if h[:4] == b"\xca\xfe\xba\xbe" and ext == ".class":
        return Kind("unknown", "Compiled Java class")
    if h[:8] == b"\x89HDF\r\n\x1a\n":
        return Kind("unknown", "HDF5 data")
    return None


def _zip(path):
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            kind = z.read("mimetype")[:80].decode("latin-1") if "mimetype" in names else ""
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError):
        return Kind("archive", "ZIP archive")
    if any(n.startswith("word/") for n in names) and "[Content_Types].xml" in names:
        return Kind("word", "Word document")
    if any(n.startswith("ppt/") for n in names) and "[Content_Types].xml" in names:
        return Kind("slides", "PowerPoint file")
    if any(n.startswith("xl/") for n in names) and "[Content_Types].xml" in names:
        return Kind("sheet", "Excel workbook")
    if "epub" in kind:
        return Kind("ebook", "EPUB book")
    for a, b in (("text", ("word", "OpenDocument text")), ("presentation", ("slides", "OpenDocument slides")), ("spreadsheet", ("opensheet", "OpenDocument spreadsheet"))):
        if f"opendocument.{a}" in kind:
            return Kind(*b)
    if names and all(n.endswith(".npy") for n in names):
        return Kind("array", "NumPy arrays")
    apple = {".pages": "Apple Pages document", ".numbers": "Apple Numbers table", ".key": "Apple Keynote slides"}.get(Path(path).suffix.lower())
    if apple and any(n.rsplit("/", 1)[-1] in ("Document.iwa", "Index.zip", "index.xml", "index.apxl") for n in names):
        return Kind("apple", apple)
    if "AndroidManifest.xml" in names:
        return Kind("archive", "Android app")
    if "META-INF/MANIFEST.MF" in names:
        return Kind("archive", "Java archive")
    return Kind("archive", "ZIP archive")


def decode(raw: bytes, partial=False) -> str | None:
    """Text in the encoding it was written in, or None when it is not text."""
    for mark, enc in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if raw.startswith(mark):
            return raw[:len(raw) // 2 * 2 if enc == "utf-16" else None].decode(enc, "replace")
    if b"\0" in raw:
        return None
    for cut in range(4 if partial else 1):      # a letter may be cut at the end of a sample
        try:
            return raw[:len(raw) - cut].decode("utf-8") if cut else raw.decode("utf-8")
        except UnicodeDecodeError:
            pass
    if sum(b < 9 or 13 < b < 32 for b in raw) > .01 * len(raw):
        return None
    return raw.decode("cp1252", "replace")


def read_text(path: Path, limit=20_000_000) -> str:
    with open(path, "rb") as f:
        t = decode(f.read(limit), partial=True)
    return (t or "").replace("\r\n", "\n").replace("\r", "\n")


def _binary(ext):
    names = {".pkl": "Python pickle", ".pt": "PyTorch model", ".pth": "PyTorch model", ".h5": "HDF5 data", ".onnx": "ONNX model", ".joblib": "Python pickle", ".bin": "Binary data", ".pyc": "Compiled Python", ".psd": "Photoshop picture", ".ai": "Illustrator drawing", ".dwg": "AutoCAD drawing"}
    return Kind("unknown", names.get(ext, "Unknown file"))


def _text(path, ext, t, size):
    s = t.lstrip("\ufeff \t\r\n")
    name = path.name.lower()
    if ext == ".svg" or re.match(r"(<\?xml[^>]*>\s*)?(<!--.*?-->\s*)?(<!DOCTYPE svg[^>]*>\s*)?<svg\b", s, re.S):
        return Kind("vector", "SVG drawing")
    if re.match(r"(<!--.*?-->\s*)?(<!doctype html|<html|<head|<body)", s, re.I | re.S):
        return Kind("web", "Web page")
    if ext in (".html", ".htm"):
        return Kind("web", "Web page")
    if ext in (".jsonl", ".ndjson"):
        return Kind("json", "JSON lines")
    if s[:1] in "{[" and s and (ext in (".json", ".ipynb", ".geojson", "", ".txt", ".map") or ext not in CODE):
        if ext == ".ipynb" or '"nbformat"' in t or '"cells"' in t and '"cell_type"' in t:
            return Kind("notebook", "Notebook")
        if ext in (".json", ".geojson", ".map", ".webmanifest"):
            return Kind("json", "JSON data")
        if size < 8192:
            try:
                json.loads(s)
                return Kind("json", "JSON data")
            except ValueError:
                pass
    if s.startswith("<?xml") or ext in (".xml", ".rdf", ".owl", ".kml", ".gpx", ".eaf"):
        return Kind("xml", "XML data")
    if s.startswith("BEGIN:VCARD"):
        return Kind("cards", "Contacts")
    if s.startswith("BEGIN:VCALENDAR"):
        return Kind("calendar", "Calendar")
    if ext in (".bib", ".ris") or re.match(r"(%[^\n]*\n|\s)*@(article|inproceedings|book|misc|phdthesis|techreport|incollection)\s*\{", s, re.I):
        return Kind("references", "Reference list")
    if ext == ".eml" or len(re.findall(r"^(From|To|Subject|Date|MIME-Version|Received|Message-ID):", t[:4000], re.M)) >= 4:
        return Kind("mail", "Email")
    if ext in (".tex", ".ltx") or ext not in (".sty", ".cls", ".md", ".py") and re.search(r"\\documentclass|\\begin\{document\}", t):
        return Kind("latex", "LaTeX source")
    if ext in (".sty", ".cls", ".bst", ".spl", ".aux", ".log", ".toc", ".out", ".bbl", ".blg", ".fls", ".synctex"):
        return Kind("settings", "LaTeX style file" if ext in (".sty", ".cls", ".bst") else "LaTeX working file")
    if ext in (".md", ".markdown", ".rst"):
        return Kind("markup", "Markdown text")
    if name in NAMED or path.stem.lower() in NAMED and not ext:
        f = NAMED.get(name) or NAMED[path.stem.lower()]
        return Kind(f, "Dockerfile" if name == "dockerfile" else "Makefile" if name == "makefile" else "Text")
    if ext in CODE:
        return Kind("code", CODE[ext])
    if ext in SETTINGS or name in (".gitignore", ".env"):
        return Kind("settings", "Settings file")
    if ext in (".csv", ".tsv", ".tab") or ext in ("", ".txt", ".dat", ".data") and _looks_like_table(t):
        return Kind("table", "Data table")
    if s.startswith("#!"):
        return Kind("code", "Python" if "python" in s[:60] else "Shell")
    if ext in ("", ".txt") and re.search(r"^(import \w+|from \w+ import |def \w+\(.*\):)", t, re.M) and len(re.findall(r"^\s*(def |import |from |class |return |if __name__)", t, re.M)) >= 3:
        return Kind("code", "Python")
    return Kind("text", "Text")


def _looks_like_table(t):
    rows = [r for r in t.split("\n")[:30] if r.strip()][:-1]
    if len(rows) < 4:
        return False
    for d in "\t;,|":
        n = [r.count(d) for r in rows]
        if n[0] >= 2 and sum(x == n[0] for x in n) >= .95 * len(n) and max(len(c.split()) for r in rows for c in r.split(d)) <= 12:
            return True
    return False
