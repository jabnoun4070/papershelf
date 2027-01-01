"""Build and store the library: one folder per paper plus a few index files."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import threading
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageOps

from . import __version__, agenda, binder, chest, cloud, editions, exercises, facts, family, follow, guard, lookup, missing, naming, ocr, plugins, power, pulse, refs, seen as sight_, together, topics
from .arabic import RTL
from .kinds import subject_of
from .metadata import STOP, fold, suggest_keywords, tokens
from .search import Index
from .reader import VERSION, read_pdf
from .sniff import Kind, identify, read_text
from .store import Store

WEB = Path(__file__).parent / "web"


def digest(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()[:12]


def write_json(path: Path, data, safe=False) -> None:
    """safe: it is on the disk before it takes the place of the old one, so a power cut leaves one of the two."""
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")       # its own for each writer: two that share one tear it
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        if safe:
            f.flush()
            os.fsync(f.fileno())
    for n in range(8):
        try:
            return os.replace(tmp, path)
        except PermissionError:                 # an antivirus holds it for a moment
            if n == 7:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(.05 * (n + 1))


def read_json(path: Path, default):
    try:
        for go in range(25):
            try:
                text = path.read_text(encoding="utf-8")
                break
            except PermissionError:             # Windows does not let a file be read in the moment it is replaced
                if go == 24 or os.name != "nt":
                    raise
                time.sleep(.02)
        got = json.loads(text)
        if path.name != "source.json" or isinstance(got, dict) and got.get("folder"):
            return got
    except (OSError, ValueError):
        got = default
    if path.name == "source.json" and (last := path.with_name("source.json.last")).is_file():      # without it nobody knows which folder is meant
        try:
            old = json.loads(last.read_text(encoding="utf-8"))
            got = old if isinstance(old, dict) else got
        except (OSError, ValueError):
            pass
    return got if path.name != "source.json" or isinstance(got, dict) else default


def write_source(out: Path, data: dict) -> None:
    """Which folder this library belongs to, and which file is which book. Kept twice."""
    write_json(out / "source.json", data, True)
    if data.get("folder"):
        write_json(out / "source.json.last", data, True)


MAGIC = {"wish", "fusion", "report", "page", "slides", "yearbook"}
SKIP_DIRS = {"node_modules", "__pycache__", "venv", "env", "site-packages", "$RECYCLE.BIN", "System Volume Information", "__MACOSX", "Logos and brands"}     # the last one is made by the library itself
SKIP_NAMES = {"thumbs.db", "desktop.ini", "ehthumbs.db"}
SKIP_ENDS = (".tmp", ".crdownload", ".part", ".partial", ".download", ".lnk", ".url", ".swp", ".pyc", ".ds_store")


def look_through(source: Path, out: Path) -> dict:
    """{path: (size, time)} of every file of the folder, except hidden, temporary and installed ones. One question to the disk per folder."""
    found, todo, out = {}, [str(source)], os.path.realpath(out)
    while todo:
        top = todo.pop()
        try:
            entries = list(os.scandir(top))
        except OSError:                         # a folder that may not be read
            if top == str(source):
                raise
            continue
        for e in entries:
            n = e.name
            try:
                if e.is_dir(follow_symlinks=False):
                    if not n.startswith(".") and n not in SKIP_DIRS and os.path.realpath(e.path) != out:
                        todo.append(e.path)
                elif not n.startswith((".", "~$")) and n.lower() not in SKIP_NAMES and not n.lower().endswith(SKIP_ENDS) and e.is_file():
                    s = e.stat()
                    found[e.path] = (s.st_size, int(s.st_mtime))
            except OSError:                     # gone in the meantime
                continue
    return found


BIG, MOST = 300_000_000, 60_000                 # of the other folders: larger files and older ones are found by name only, and the reader is told
PROGRAMS = (".exe", ".msi", ".dll", ".iso", ".apk", ".sys", ".bin", ".dat", ".log", ".ini")


def look_all(source: Path, more, out: Path, known=None, packs=None, away=None) -> dict:
    """The files of the main folder and of the other folders of the reader. An unplugged disk does not empty the library.
    packs: receives the folders that are one thing, and what was left out. away: receives the files that lie only in the cloud."""
    from . import bundles, business, choose
    shops = business.apart(out, [source, *(more or [])])      # the folder of a shop has a place of its own
    rule, packs = bundles.rules(out), packs if packs is not None else []
    only = choose.all_rules(out)
    found = choose.narrow(bundles.look(source, out, rule, packs, away), only.get(os.path.normcase(str(source))))
    extra, big = {}, []
    for top in more or []:
        if not os.path.isdir(top):
            mark = Path(top).as_posix().rstrip("/") + "/"
            extra.update({str(Path(k)): (v["size"], v["time"]) for k, v in (known or {}).items() if k.startswith(mark)})
            continue
        for p, s in choose.narrow(bundles.look(Path(top), out, rule, packs, away), only.get(os.path.normcase(str(top)))).items():
            if p not in found and not p.lower().endswith(PROGRAMS):
                if s[0] <= BIG:
                    extra[p] = s
                else:
                    big.append(p)
    if big:
        packs.append({"path": "", "kind": "big", "files": len(big), "show": sorted(big, key=lambda p: os.path.basename(p).lower())[:40]})
    if len(extra) > MOST:
        packs.append({"path": "", "kind": "old", "files": len(extra) - MOST, "most": MOST})
        extra = dict(sorted(extra.items(), key=lambda x: -x[1][1])[:MOST])
    both = {**extra, **found}
    return {k: v for k, v in both.items() if not any(business._under(k, f) for f in shops)} if shops else both


def other_folders(out: Path) -> list:
    """The folders the reader added beside the main one."""
    return [f for f in read_json(Path(out) / "folders.json", {}).get("more", []) if isinstance(f, str)]


def rel_of(p, source: Path) -> str:
    """The name of a file in the library: short inside the main folder, the whole path elsewhere."""
    p = Path(p)
    try:
        return p.relative_to(source).as_posix()
    except ValueError:
        return p.as_posix()


def shelf_folder(rel: str, more) -> str:
    """The folder as it is shown: with the name of the reader's folder, not the whole path."""
    folder = Path(rel).parent.as_posix()
    if not Path(rel).is_absolute():
        return "" if folder == "." else folder
    for top in more or []:
        t = Path(top).as_posix().rstrip("/")
        if folder == t or folder.startswith(t + "/"):
            return Path(top).name + folder[len(t):]
    return folder


def find_files(source: Path, out: Path) -> list[Path]:
    """Every file of the folder, in order."""
    return sorted(Path(p) for p in look_through(source, out))


def process(args) -> dict:
    """Read one file. Runs in its own process, so a broken file cannot stop the rest."""
    path, folder, pid, lang, use_ocr, *more = args
    path, folder = Path(path), Path(folder)
    name, kind = (more[0], Kind(*more[1])) if more else (path.name, identify(path))
    free = len(more) > 2 and bool(more[2])      # the reader gave this very file to the quick panel, so nothing is sealed
    work, late = folder.with_name(folder.name + ".tmp"), folder.with_name(folder.name + ".late")
    shutil.rmtree(work, ignore_errors=True)
    if pulse.ended(late):
        kind = Kind("refused", kind.what, "Reading took far too long, so it was stopped. The file may be damaged, or made in an unusual way.")
    work.mkdir(parents=True)
    try:
        pulse.start(late)
        note, scanned, src, info = "", [], path, {}
        if kind.family != "pdf":
            src = work / "source.pdf"
            info = plugins.make(folder.parent.parent, kind, path, src, name) if kind.family.startswith("plugin:") else editions.make(path, kind, src, name)
            note = info.pop("note", "") or info.get("later", "")
        with pdfium.PdfDocument(str(src)) as pdf:
            if not len(pdf):
                raise ValueError("the file has no pages")
            empty = ocr.pages_without_text(pdf) if not info or info.get("scan") or kind.family in ("word", "slides") else []
            again, more = ocr.pages_to_repair(pdf) if not info else ([], [])
        unread, r, mend = [0] if info.get("later") else [], {}, False
        says = sight_.told(path) if kind.family == "pdf" else {}      # made here, with its own words written into it
        again = [i for i in again if i + 1 not in says]
        eyed = info.pop("eyed", None)
        if eyed and eyed["turn"]:               # the picture was turned before it became a page
            eyed["turn"] = 0
        if use_ocr and not empty and (again or more) and not ocr.languages():
            mend, unread, again, more = bool(again), again, [], []      # without Tesseract, the letters are repaired as well as possible
        if (empty or again or more) and use_ocr:
            try:
                readable = work / "readable.pdf"
                r = ocr.add_text_layer(src, readable, empty, lang, again=again, more=more, eyed={0: eyed} if eyed and empty else None)
                scanned, src = r["pages"], readable if empty else src
            except ocr.OcrMissing as e:
                note, unread = str(e), empty
        elif empty:
            note, unread = f"{len(empty)} scanned page(s) were not read because OCR is off.", empty
        data = read_pdf(src, work, name, scanned, {**(r.get("words") or {}), **says} or None, r.get("extra"), mend, lang if use_ocr else "", {*says, *(r.get("seen") or ())})
        meta = data["meta"]
        if r.get("doubt"):                      # shown in the reader: words that may be wrong
            write_json(work / "doubt.json", r["doubt"])
            meta["doubt"] = {k: len(v) for k, v in r["doubt"].items()}
        if r.get("words") and not scanned:
            meta["repaired"] = sorted(r["words"])
        looked = {**({1: sight_.kept(eyed)} if eyed else {}), **(r.get("seen") or {})}
        if looked:
            write_json(work / "seen.json", {"v": sight_.NOW, "pages": looked})
        if (kind.family == "picture" or scanned) and sight_.ready():
            meta["eyes"] = sight_.NOW
        meta.update(id=pid, note=note, unread=unread, what=kind.what, stored=path.stat().st_size, changed=int(path.stat().st_mtime))
        body = _describe(meta, data, info, kind, path, name) if info else ""
        if kind.family == "picture":
            meta["sign"] = _look(path)
        if kind.family in ("pdf", "picture"):
            _name(meta, data, name, bool(scanned))
        meta.update(naming.right(meta, data["passages"], name, src), right=naming.RIGHT)
        if (work / "readable.pdf").exists():
            (work / "source.pdf").unlink(missing_ok=True)
        words = " ".join(x[4] for t in data["passages"] for x in t["l"])
        why = "" if free else guard.private(f"{info.get('seen', '')} {body or words}"[:400_000], kind.family == "picture", kind.family in ("code", "notebook", "settings", "table", "json", "sheet"))
        if why:
            _seal(meta, data, why, work)
            body = ""
        elif kind.family == "picture" and eyed:
            from . import gist
            p = sight_.kept(eyed)
            with Image.open(path) as im:
                im.draft("RGB", (400, 400))
                try:
                    gist.first(folder.parent.parent, work, meta, [r[:5] for r in p["lines"]], p["size"], gist._even(im))
                except Exception:               # a picture too large to be looked at whole: its meaning is asked later
                    pass
        write_json(work / "text.json", data["passages"], True)
        write_json(work / "refs.json", data["refs"])
        write_json(work / "exercises.json", data["exercises"])
        if body:
            (work / "body.txt").write_text(re.sub(r"[\ud800-\udfff]", "", body[:400_000]), encoding="utf-8")
        if meta["kind"] in ("Slides", "Document") and agenda.read(meta, data["passages"]):
            meta["kind"] = "Administrative"     # an exam plan on wide pages is no slide show
        bound = binder.read_note(path) if kind.family == "pdf" else None
        if bound:                               # made by the Bindery: it knows its sources
            meta.update(bound=bound, kind="Exercises and exams", title=bound["title"] or meta["title"])
            if re.match(r"\d{4}-", str(bound.get("date"))):
                meta["year"] = int(bound["date"][:4])
        write_json(work / "meta.json", {"version": VERSION, "read": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                        "meta": meta, "counts": data["counts"]}, True)
        pulse.beat()
        shutil.rmtree(folder, ignore_errors=True)
        os.replace(work, folder)
        return {"ok": True, "note": note}
    except Exception as e:
        shutil.rmtree(work, ignore_errors=True)
        if kind.family != "refused":            # it still gets a place, with the reason
            why = str(e).lower()
            why = "This PDF is protected by a password. Save an unlocked copy to read it here." if "password" in why else "The file is damaged or incomplete." if "data format" in why or "no pages" in why else f"It could not be read ({type(e).__name__})."
            return process((path, folder, pid, lang, use_ocr, name, ["refused", kind.what, why]))
        msg = str(e)
        return {"ok": False, "note": msg or type(e).__name__}
    finally:
        pulse.stop()


def _look(path):
    from .looks import look
    try:
        with Image.open(path) as im:
            im.thumbnail((1600, 1600))          # its first look is enough, also of a very large one
            return look(ImageOps.exif_transpose(im))
    except Exception:                           # a drawing format that Pillow cannot open
        return ""


def _describe(meta, data, info, kind, path, name) -> str:
    """Put what the edition knows in place of what was read from its pages. Returns the plain text of the file."""
    pages = info.get("pages") or info.get("scan")
    read = dict(meta)
    if info.get("maybe") and re.sub(r"\W", "", meta["title"].lower()) == re.sub(r"\W", "", editions.clean_name(name).lower()):
        meta["title"] = info["maybe"]
    if (end := Path(name).suffix) and meta["title"].lower().endswith(end.lower()) and len(meta["title"]) > len(end):
        meta["title"] = meta["title"][:-len(end)]
    if info.get("title") and not (info.get("scan") and RTL.search(meta["title"])):
        meta["title"] = info["title"]
    if not pages:
        meta.update(authors=info.get("authors") or [], year=info.get("year"), keywords=[], doi="", arxiv="", scanned=[])
        if kind.family in ("markup", "text", "latex"):
            meta["authors"] = info.get("authors") or [a for a in read["authors"] if kind.family == "markup" and len(a) < 40]
        else:
            data["refs"] = []
            data["exercises"] = {"items": [], "header": None}
        if name.lower().endswith(".txt"):        # a letter or a bill saved as plain text
            _name(meta, data, name)
    else:
        if info.get("year"):
            meta["year"] = info["year"]
        if not meta["authors"] and info.get("author") and " " in info["author"].strip() and len(info["author"]) < 50:
            meta["authors"] = [info["author"].strip()]
        d = re.match(r"(20\d\d|19\d\d)-", info.get("date", ""))
        if d and (not meta["year"] or meta["kind"] not in ("Research paper", "Book")):
            meta["year"] = int(d[1])
        _name(meta, data, name, info.get("scan"))
    if info.get("kind"):
        meta["kind"] = info["kind"]
    if info.get("abstract"):
        meta["abstract"] = info["abstract"]
    elif not meta["abstract"] and not meta.get("private"):
        lead = " ".join(" ".join(x[4] for p in data["passages"][:4] for x in p["l"]).split())
        meta["abstract"] = editions._short(lead, 420)
    if info.get("words"):
        data["counts"] = {w: n for w, n in info["words"].items() if fold(w) not in STOP and len(w) < 30}
    if "subject" in info:
        meta["subject"], meta["subject_sure"] = (info["subject"], 1) if info["subject"] else ("Unsorted", 0)
    elif not pages and meta["kind"] in ("Data", "Archive"):
        meta["subject"], meta["subject_sure"] = subject_of(f"{meta['title']} {' '.join(info.get('columns', []))}".replace("_", " "), "Document", data["counts"], [], "")
    if meta["kind"] == "Picture" and info.get("seen"):
        w, h = meta["pages"][0]
        data["passages"] = [{"p": 1, "s": "", "l": [[0, 0, w, h, info["seen"][:3000]]]}]
    if meta["kind"] == "Picture":
        try:
            meta["look"] = family.look(path)
        except Exception:                       # a drawing, not a photo
            pass
    for k in ("uses", "facts", "holds", "todo", "lang", "size", "odd", "with", "made"):
        if info.get(k):
            meta[k] = info[k]
    if info.get("date"):
        meta["day"] = info["date"][:10]
    if kind.family in ("code", "settings", "text", "markup", "latex", "table", "json", "xml", "references"):
        return read_text(path, 400_000)
    return ""


CAMERA = re.compile(r"(?:img|image|photo|pxl|dsc|dscn|scan|p)?[ _-]*\d{8}[ _-]*\d{4,9}\b.*|(?:img|dsc|dscn|pxl)[ _-]*\d{3,}.*", re.I)       # the names that a camera gives
SHEET = re.compile(r"\b(devoir de (?:controle|synthese|maison)|devoir surveille|examen|controle continu|epreuve de|serie d.exercices|travaux (?:diriges|pratiques)|midterm|final exam|homework|worksheet|اختبار|امتحان|فرض (?:مراقبه|تاليفي))\b.{0,40}")
SCHOOL = re.compile(r"\b(lycee|college|institut|faculte|universite|ecole|school|university|faculty|معهد|كليه|جامعه|مدرسه|اعداديه)\b")
POOR = re.compile(rf"(?:{CAMERA.pattern})|\(?microsoft (?:word|powerpoint|excel) ?-.*", re.I)


def _of_photo(meta, data, lines) -> str:
    """What a photographed page is about: the kind of sheet, the school, or its first sentence."""
    lines = [" ".join(l.split()) for l in [*lines, *(str(i.get("text") or "")[:200] for i in meta.get("items") or [] if i["kind"] == "table")]]
    real = lambda l: len(re.findall(r"[^\W\d_]{3,}", l)) >= 3 and sum(c.isalpha() or c.isspace() for c in l) > .72 * len(l)
    n = len((data.get("exercises") or {}).get("items") or [])
    head = next((l[m.start():m.end()] for l in lines if (f := fold(l)) and len(f) == len(l) and (m := SHEET.search(f))), "") or next((l[:70] for l in lines[:6] if SCHOOL.search(fold(l)) and real(l)), "")
    if head:
        return head.strip(" ,;:|-") + (f", {n} exercises" if n > 1 else "")
    first = next((l for l in lines if real(l) and len(l) > 14), "")
    return (first[:80].rsplit(" ", 1)[0] if len(first) > 80 else first).strip(" ,;:|-")


def _name(meta, data, name, scan=False):
    """A better title for letters, CVs and files that were never named."""
    meta["named"] = 1
    if CAMERA.fullmatch(editions.clean_name(re.sub(r", rebuilt(?: \d+)?(?=\.\w+$|$)", "", name))) and CAMERA.match(meta["title"]):
        t = _of_photo(meta, data, [x[4] for p in data["passages"][:12] if p["p"] == 1 for x in p["l"]])
        if t:
            meta["title"] = t[:1].upper() + t[1:] + (" (rebuilt)" if ", rebuilt" in name else "")
    file = editions.clean_name(name)
    same = lambda a, b: re.sub(r"\W", "", a.lower()) == re.sub(r"\W", "", b.lower())
    t, first = meta["title"], [x[4] for p in data["passages"][:12] if p["p"] == 1 for x in p["l"]]
    dull = re.match(r"(nouveau document|new document|document ?\d*$|doc ?\d+$|sans titre|untitled|capture|screenshot|scan|img|image|whatsapp|[\da-f-]{20,}$)", file, re.I)
    subject = next((m[1].strip() for l in first for m in [re.match(r"\s*(?:objet|subject|object|betreff|الموضوع)\s*:\s*(.{4,90})", l, re.I)] if m), "")
    bill = next((l.strip() for l in first[:8] if re.match(r"\W*(?:facture|invoice|re[cç]u|receipt|quittance|devis|bon de commande|فاتورة|وصل)\b.{0,40}$", l, re.I)), "")
    if bill and first and same(t, first[0]) and not same(t, bill) and len(meta["pages"]) <= 4:      # the name of the firm stands over it
        t = meta["title"] = f"{bill.rstrip(' .:')}, {t}" if len(bill) + len(t) < 100 else bill
    if len(meta["pages"]) <= 4 and meta["kind"] != "Research paper":
        cv = re.match(r"\W*cv\b|curriculum|resume\b", file, re.I)
        if subject and not cv and (same(t, file) or scan or same(t, " ".join(meta["authors"][:1])) or first and same(t, first[0]) and not re.match(r"\s*(?:objet|subject)", t, re.I)):
            meta["title"] = subject[:1].upper() + subject[1:]
        elif re.match(r"(dr|prof|mr?s?|mme)\.? ", t, re.I) and not dull or cv and not re.search(r"\bcv\b|curriculum|resume", t, re.I):
            meta["title"] = file if re.match(r"(dr|prof|mr?s?|mme)\.? ", t, re.I) else f"{file}: {t}"
        if cv or subject or re.search(r"\bje soussign|the undersigned", " ".join(first), re.I) or re.match(r"\W*(attestation|certificat|convention|re[cç]u|facture|lettre|invoice|contrat|autorisation|convocation|relev[eé])\b", fold(meta["title"]), re.I) or re.search(r"\b(lettres?|letter|attestation|convention)\b", fold(re.sub(r"[_-]", " ", name))):
            if meta["kind"] in ("Document", "Course"):
                meta["kind"], meta["subject"], meta["subject_sure"] = "Administrative", "Economics, law and administration", .9
    if dull and same(meta["title"], file) or same(meta["title"], name):
        words = " ".join(first).split()
        if len(words) > 5:
            meta["title"] = (" ".join(words[:9]) + "…") if dull else file
    meta["title"] = re.sub(r"^\W*الموضوع\s*:?\s+(?=.{10})", "", meta["title"])      # “Subject”, whose two points were not read
    y = re.findall(r"(?<!\d)(20[0-3]\d)(?!\d)", name)
    if len(y) == 1 and meta["kind"] != "Research paper" and int(y[0]) <= datetime.now().year + 1:
        meta["year"] = int(y[0])


def _seal(meta, data, why, work):
    """Keep only what is needed to find a private file again."""
    meta.update(private=why, title=f"Private: {why}", abstract="", authors=[], keywords=[], sections=[], items=[], year=None, uses=[], facts=[], subject="Private", subject_sure=1, kind="Private", color="#2b2420", doi="", arxiv="")
    meta.pop("look", None)
    data["passages"], data["refs"], data["counts"], data["exercises"] = [], [], {}, {"items": [], "header": None}
    for f in work.glob("*.webp"):
        f.unlink()
    im = Image.new("RGB", (520, 736), "#2b2420")
    d = ImageDraw.Draw(im)
    d.rectangle([24, 24, 496, 712], outline="#8a6a3a", width=3)
    d.ellipse([205, 300, 315, 410], fill="#8c2318", outline="#5e150e", width=5)
    d.rounded_rectangle([238, 350, 282, 384], 4, fill="#e9d9b8")
    d.arc([244, 322, 276, 372], 180, 360, fill="#e9d9b8", width=6)
    im.save(work / "cover.webp", quality=80)


LATE = 40                                       # so many old photos are read again at once: new files come in between


def build(source: Path, out: Path, lang="eng+fra", use_ocr=True, online=False, jobs=None, name="", log=print, progress=None, gone=False, once=None, only_old=False) -> dict | None:
    """gone: the reader said that the files which are not there any more are meant to be gone, so their books go too.
    once: photos of an older reading are read once more at the end, for as long as once(how many are done, of how many) says yes; without it, some of them with the new files.
    only_old: nothing else is known to have changed, so the shelves are not worked out before."""
    source, out = Path(source).resolve(), Path(out).resolve()
    if not source.is_dir():
        raise SystemExit(f"Folder not found: {source}")
    out.mkdir(parents=True, exist_ok=True)
    papers_dir = out / "papers"
    papers_dir.mkdir(exist_ok=True)
    old_settings = read_json(out / "source.json", {}).get("settings", {})
    name, more = name or old_settings.get("name", ""), other_folders(out)
    settings = {"lang": lang, "ocr": use_ocr, "online": online, "name": name, "more": more}
    with opened(out) as db:
        known, failures, stamps = db.files(), db.failed(), db.stamps()
        packs: list = []
        away: dict = {}
        seen = cloud.without(look_all(source, more, out, known, packs, away), away, known, lambda p: rel_of(p, source))
        docs = {i: m for i, (_, m, _) in db.docs().items()}
        unread = {i: 1 for i, m in docs.items() if m.get("unread")}
        poor = {i for i, m in docs.items() if not m.get("named") and POOR.fullmatch(m.get("title") or "")}      # named by a camera or a printer, before 2.1 knew better
        dim = poorly_read(docs, out) if use_ocr else set()
        photos = sum(map(_photo, docs.values()))
    files = sorted(Path(p) for p in seen)
    if not files:
        log(f"No file found in {source} yet.")
    entries, todo, late, copies, bad, inner, spare, marks = {}, [], [], {}, {}, {}, [], {}
    before = {f: dict(k) for f, k in known.items()}
    for p in files:                             # what each file is, looking inside the new ones only
        rel, (size, when) = rel_of(p, source), seen[str(p)]
        old = known.get(rel)
        if old and old["size"] == size and old["time"] == when and old.get("kind"):
            if not plugins.other(out, p, old["kind"][0]):
                continue
            failures.pop(old["id"], None)       # a plugin came, went or is newer: the same file is read in another way
            (papers_dir / old["id"] / "meta.json").unlink(missing_ok=True)
        try:
            k = plugins.claim(out, p) or identify(p)
            known[rel] = {"id": digest(p), "size": size, "time": when, "kind": [k.family, k.what, k.odd]}
        except OSError:
            known.pop(rel, None)                # locked by another program: tried again next time
        except Exception:                       # so damaged that even its kind cannot be told: it is listed, and the others go on
            known[rel] = {"id": digest(p), "size": size, "time": when, "kind": ["unknown", "File", ""]}
    names = [r for p in files if (r := rel_of(p, source)) in known]
    names.sort(key=lambda f: (Path(f).is_absolute(), f))      # of two copies, the one in the main folder counts
    owner = family.helpers(names, lambda f: known[f]["kind"][0])

    def take(p, rel, pid, kind, inside=""):
        if pid in entries:
            copies.setdefault(pid, []).append(rel)
            return
        entries[pid] = rel
        if inside:
            inner[pid] = {"in": inside, "path": p.relative_to(out).as_posix()}
        mark = marks[pid] = _stamp(papers_dir / pid)
        if mark and str(p) in away:             # read before, and sent back to the cloud: it is not fetched to be read again
            return
        if mark and pid in dim and (stamps.get(pid) == mark or not (papers_dir / pid / "seen.json").exists()):      # not when it was read a moment ago and only the shelves do not know yet
            late.append((str(p), str(papers_dir / pid), pid, lang, use_ocr, Path(rel).name, kind))
            return
        if mark and pid in poor and kind[0] in ("pdf", "picture"):
            todo.append((str(p), str(papers_dir / pid), pid, lang, use_ocr, Path(rel).name, kind))
            return
        if mark and stamps.get(pid) == mark:    # already read, and known to be of this version
            if not unread.get(pid) or not (use_ocr and ocr.languages()):
                return
        cached = read_json(papers_dir / pid / "meta.json", None) if mark else None
        failed = failures.get(pid)
        if failed and failed[0] == VERSION:
            bad[pid] = failed[1]
        elif not cached or cached.get("version") != VERSION or (cached["meta"].get("unread") and use_ocr and ocr.languages()):
            todo.append((str(p), str(papers_dir / pid), pid, lang, use_ocr, Path(rel).name, kind))
    for rel in names:
        k = known[rel]
        if rel in owner:
            spare.append({"file": rel, "size": k["size"], "what": k["kind"][1], "owner": owner[rel]})
            continue
        take(source / rel, rel, k["id"], k["kind"])
    for rel in names:                           # then the useful files inside the archives
        if known[rel]["kind"][0] == "archive" and rel not in owner:
            pid = known[rel]["id"]
            if str(source / rel) in away and not (out / "chests" / pid / ".done").exists():
                continue
            for f, n in chest.unpack(source / rel, out / "chests" / pid):
                try:
                    k = identify(f)
                    if k.family != "empty":
                        take(f, f"{rel}/{n}", digest(f), [k.family, k.what, k.odd], pid)
                except Exception:
                    continue
    written = set()
    for b in packs:                             # one book for a whole project or a whole dataset
        if b["kind"] in ("project", "parts", "set"):
            from . import bundles
            f = out / "bundles" / f"{hashlib.sha1(b['path'].encode('utf-8', 'surrogatepass')).hexdigest()[:12]}.md"
            text = bundles.book(b)
            f.parent.mkdir(exist_ok=True)
            if not f.exists() or f.read_text(encoding="utf-8") != text:
                f.write_text(text, encoding="utf-8")
            written.add(f.name)
            b["id"] = digest(f)
            k = identify(f)
            take(f, f"{rel_of(b['path'], source)}/{Path(b['path']).name}.md", b["id"], [k.family, k.what, k.odd])
            inner[b["id"]] = {"in": "", "path": f.relative_to(out).as_posix(), "folder": b["path"], "pack": b["kind"]}
    if (out / "bundles").is_dir():
        for f in (out / "bundles").iterdir():
            if f.name not in written:
                f.unlink(missing_ok=True)
    write_json(out / "packs.json", packs)
    if (out / "chests").is_dir():
        for d in (out / "chests").iterdir():
            if d.name not in entries:
                shutil.rmtree(d, ignore_errors=True)
    here = {rel_of(p, source) for p in files}
    known = {k: v for k, v in known.items() if k in here}
    moves = follow.changed(out, before, known)
    lost = {i: x for i, x in missing.look(out, before, known, source, more, moves, gone).items() if i not in entries}      # their file is gone, what was read stays
    for pid, x in lost.items():
        entries[pid], marks[pid] = x["file"], _stamp(papers_dir / pid)
    if any(Path(f).is_absolute() for f in here):        # the newest first: what the reader works on now
        todo.sort(key=lambda t: (Path(entries[t[2]]).is_absolute(), -seen.get(t[0], (0, 0))[1]))
    if once is None:
        todo, late = todo + late[:LATE], []
    log(f"{len(files)} files found, {len(entries) - len(todo)} already in the library, {len(todo)} to read.")

    def refresh(final=False):
        return index(source, out, entries, copies, bad, settings, final and online, log if final else lambda *_: None, final, inner, spare, len(files), marks, lost)
    if todo:
        done, shown, cost = 0, time.monotonic(), 0.0
        for t, r, fault in power.read(todo, process, bool(progress), jobs):
            done += 1
            r = r or {"ok": False, "note": f"Reading stopped unexpectedly ({fault})."}      # the process itself died
            rel = entries[t[2]]
            marks[t[2]] = _stamp(papers_dir / t[2])
            if not r["ok"]:
                bad[t[2]] = r["note"]
            log(f"  [{done}/{len(todo)}] {rel}" + ("" if r["ok"] else f"  NOT READ: {r['note']}"))
            if progress:
                progress(done, len(todo), rel)
                if time.monotonic() - shown > max(6, 8 * cost) and done < len(todo):       # finished ones appear while the rest is read, as often as the library is quick to write
                    shown = time.monotonic()
                    refresh()
                    cost = time.monotonic() - shown
                    shown += cost
    if only_old and late and not todo and known == before:
        return _again(late, photos, once, marks, papers_dir, refresh)
    with Store(out) as db:
        db.save_files(known)
        db.save_failed(bad, VERSION)
    if moves:                                   # an edited file keeps its notes; the old reading is still there to compare
        follow.carry(out, moves, set(entries), lambda i: read_json(papers_dir / i / "meta.json", None))
    for d in papers_dir.iterdir():              # documents removed from the folder
        if d.is_dir() and d.name not in entries:
            shutil.rmtree(d, ignore_errors=True)
    if todo and progress and len(entries) > 60:    # the new books stand on the shelf before they are compared with the others
        refresh()
        progress(len(todo), len(todo), "")
    done = refresh(True)
    if moves:
        from . import fixes
        user, said = read_json(out / "user.json", {}), fixes.spoken(out)
        with Index(out) as ix:                  # the search knows the notes under the new number too
            for i in moves.values():
                if i in user or i in said:
                    ix.again(i, user.get(i, {}), said.get(i, ""))
    if late and once:
        SHOWN[0] = time.monotonic()
        done = _again(late, photos, once, marks, papers_dir, refresh) or done
    return done


SHOWN = [0.0]                                   # when the shelves have learnt last what the old photos say


def _again(late, photos, once, marks, papers_dir, refresh) -> dict | None:
    """The photos of an older reading, one after the other. The shelves learn it every few minutes, for that is the dear part."""
    n, new, done, on = photos - len(late), 0, None, once(photos - len(late), photos)
    go = lambda: once(n, photos)
    SHOWN[0] = SHOWN[0] or time.monotonic()
    if on:
        for t, r, _ in power.read(late, process, True, go=go):
            n, new, marks[t[2]] = n + 1, new + 1, _stamp(papers_dir / t[2])
            if not r or not r["ok"] or not ((read_json(papers_dir / t[2] / "meta.json", None) or {}).get("meta") or {}).get("eyes"):
                f = papers_dir.parent / "old_photos.json"      # it cannot be read better: it is not asked again
                d = read_json(f, {})
                write_json(f, {"v": sight_.NOW, "no": sorted({*(d.get("no") or [] if d.get("v") == sight_.NOW else []), t[2]})}, True)
            if new and time.monotonic() - SHOWN[0] > 300 and go():
                done, new = refresh(True), 0
                SHOWN[0] = time.monotonic()
    if new and (n >= photos or once(n, photos) is None):      # all are done, or the reader wants a pause. When new files wait, they come first
        done = refresh(True)
        SHOWN[0] = time.monotonic()
    return done


def start_library(source: Path, out: Path) -> None:
    """An empty library for a folder. It fills up while it is open."""
    source, out = Path(source).resolve(), Path(out).resolve()
    (out / "papers").mkdir(parents=True, exist_ok=True)
    old = read_json(out / "source.json", {}).get("settings", {})
    index(source, out, {}, {}, {}, {"lang": "eng+fra", "ocr": True, "online": False, **old, "name": old.get("name", ""), "more": other_folders(out)}, False, lambda *_: None)


def opened(out: Path) -> Store:
    """The library file, without what an older version of the reader wrote in it."""
    db = Store(out)
    db.of_reader(VERSION)
    return db


def _photo(m: dict) -> bool:
    scan = m.get("scanned") if isinstance(m.get("scanned"), list) else []
    return (m.get("what") or "").endswith(" picture") and "PostScript" not in m["what"] or 0 < len(scan) <= sight_.FEW


def poorly_read(docs: dict, out: Path) -> set:
    """Photos and short scans that were read before the eyes did it. They are read once more, when nothing newer waits.
    A book with corrections or rebuilt pages of the reader stays as it is: they name places on its pages."""
    l = {i for i, m in docs.items() if m.get("eyes", 0) < sight_.NOW and _photo(m)}
    if not l or not sight_.ready():
        return set()
    from . import fixes
    no = read_json(out / "old_photos.json", {})
    return l - set(no.get("no") or [] if no.get("v") == sight_.NOW else []) - set(fixes.load(out)) - {f.name.split("-")[0] for f in (out / "remade").glob("*-*.*")} - set(missing.load(out))


def _stamp(folder: Path) -> int:
    try:
        return (folder / "meta.json").stat().st_mtime_ns
    except OSError:
        return 0


DECIDED = ("edition_of", "editions", "same", "project", "placed", "subject", "suggested", "file")     # by looking at the whole library


def index(source, out, entries, copies, bad, settings, online, log=print, final=True, inner=None, spare=(), total=0, marks=None, lost=None) -> dict:
    """marks: when each document was last read, so that the disk is not asked again for all of them. lost: the books whose file is gone."""
    with opened(out) as db:
        return _index(db, source, out, entries, copies, bad, settings, online, log, final, inner, spare, total, marks, lost or {})


def _titled(db, out, entries, source, docs) -> dict:
    """Books read before the rules for titles were better: one more look, without reading them again."""
    late = [i for i, d in docs.items() if i in entries and d[1].get("right", 0) < naming.RIGHT]
    for pid in late:
        f = out / "papers" / pid
        data = read_json(f / "meta.json", None)
        if not data:
            continue
        m = data["meta"]
        try:
            m.update(naming.right(m, read_json(f / "text.json", []), Path(entries[pid]).name, next((p for p in (f / "readable.pdf", f / "source.pdf", source / entries[pid]) if p.suffix.lower() == ".pdf" and p.is_file()), None)))
        except Exception:                       # a title is never worth a broken library
            pass
        m["right"] = naming.RIGHT
        write_json(f / "meta.json", data, True)
        db.put(pid, _stamp(f), data)
    return db.docs() if late else docs


def _index(db, source, out, entries, copies, bad, settings, online, log, final, inner, spare, total, marks=None, lost=()) -> dict:
    spells = read_json(out / "spells.json", {})
    have, late, marks = db.stamps(), set(), marks if marks is not None else {}
    for pid in entries:                         # only what is new or was read again is opened
        mark = marks[pid] if pid in marks else _stamp(out / "papers" / pid)
        if mark and have.get(pid) != mark:
            data = read_json(out / "papers" / pid / "meta.json", None)
            if data and pid in lost:            # nobody can read it again, so an older reading counts too
                data["meta"], data["counts"] = missing.whole(data["meta"]), data.get("counts") or {}
            if data and (data.get("version") == VERSION or pid in lost):
                db.put(pid, mark, data, late)
            elif pid in have:
                db.drop([pid])
    db.forget(late)
    db.drop([i for i in have if i not in entries or not (marks[i] if i in marks else _stamp(out / "papers" / i))])
    papers, stamps = [], {}
    problems = [{"file": entries[k], "message": v} for k, v in bad.items() if k in entries]
    docs = _titled(db, out, entries, source, db.docs())
    from . import fixes
    mine, said = fixes.load(out), fixes.spoken(out)
    for pid, rel in entries.items():
        if pid not in docs:
            continue
        read, m, before = docs[pid]
        if pid in mine:                         # borders and cells corrected by the reader
            m["items"] = fixes.apply(m["items"], mine[pid])
        m.update(file=rel, folder=shelf_folder(rel, settings.get("more")), copies=copies.get(pid, []), added=read, inside=(inner or {}).get(pid, {}).get("in", ""), parts=[])
        if (inner or {}).get(pid, {}).get("pack"):
            m["pack"] = inner[pid]["pack"]
            m["what"] = {"project": "App, kept whole", "parts": "Folder, kept whole", "set": "Dataset, kept whole"}[m["pack"]]
        else:
            m.pop("pack", None)
        m.pop("missing", None)
        if pid in lost:
            m["missing"] = {"since": lost[pid].get("since", 0), "pages": int(any((out / "papers" / pid / n).exists() for n in ("readable.pdf", "source.pdf")))}
        if not final:
            m.update({k: v for k, v in before.items() if k in DECIDED and k != "file"})
        if rel in spells:                       # made by a spell: it knows what it was made from
            m["spell"], m["wish"] = spells[rel]["spell"], spells[rel].get("wish", "")
            if m["spell"] in MAGIC and m["what"] == "PDF":
                m["kind"] = "Magic book"
                m["title"] = spells[rel].get("title") or m["wish"][:1].upper() + m["wish"][1:] or Path(rel).stem
                m["authors"], m["doi"], m["arxiv"], m["keywords"] = [], "", "", []
        if m.get("note"):
            problems.append({"file": rel, "message": m["note"]})
        papers.append(m)
        stamps[pid] = f"{read}+eyes" if (out / "papers" / pid / "gist.json").exists() and "picture" in (m.get("what") or "").lower() else read
    by_file = {m["file"]: m for m in sorted(papers, key=lambda m: "missing" not in m)}
    for x in spare:
        if x["owner"] in by_file:
            by_file[x["owner"]]["parts"].append({k: x[k] for k in ("file", "size", "what")})

    if online:
        cache = read_json(out / "lookup.json", {})
        lookup.complete(papers, cache, log)
        write_json(out / "lookup.json", cache)
    found = read_json(out / "lookup.json", {})
    for m in papers:
        d = found.get(m["id"])
        m["details_from"] = "PDF"
        if d:
            m["details_from"] = d["source"]
            for k in ("title", "authors", "abstract", "year", "venue"):
                if d.get(k):
                    m[k] = d[k]
    _suggest(db, papers)
    _mark_versions(papers)
    ties = []
    if final:
        write_source(out, {"folder": str(source), "files": entries, "settings": settings, "inner": inner or {}})      # the facts need the originals
        def text(pid):
            d = out / "papers" / pid
            return (d / "body.txt").read_text(encoding="utf-8") if (d / "body.txt").exists() else "\n".join(" ".join(x[4] for x in t["l"]) for t in read_json(d / "text.json", []))
        plain = [m for m in papers if m["kind"] != "Magic book" and m.get("spell") != "split"]
        ties = family.group(plain, text, db)["ties"]
        family.settle(plain, ties)
        used = {m["id"] for m in plain}
        for m in papers:
            for k in ("editions", "same") if m["id"] not in used else ():
                m.setdefault(k, [])
        for f, s in spells.items():
            src = [by_file[x] for x in s.get("of", []) if x in by_file and x != f]
            if f in by_file and src:
                ties += [[by_file[f]["id"], x["id"], "made"] for x in src]
                if by_file[f]["kind"] == "Magic book":
                    top = [x["subject"] for x in src]
                    by_file[f]["subject"] = max(set(top), key=top.count)
        ties += together.ties(by_file, lambda f: Path(source) / f)
        odd = write_facts(out, papers, entries, spare, db)
    from . import gist, posted, sight
    sight.settle(out, papers)
    gist.settle(out, papers)
    posted.settle(out, papers)
    db.extra({m["id"]: {k: m[k] for k in DECIDED if m.get(k)} for m in papers})
    papers.sort(key=lambda m: fold(m["title"]))
    lib = {"app": __version__, "name": settings["name"] or source.name, "now": {a: b for a, b in follow.recent(out).items() if b in {m["id"] for m in papers}}, "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "papers": papers, "problems": problems, "report": family.report(papers, total, spare, odd) if final else None}
    write_script(out / "data" / "library.js", "LIBRARY", lib)
    user = read_json(out / "user.json", {})
    with Index(db) as ix:
        have = ix.stamps()
        for pid in set(have) - set(stamps):
            ix.remove(pid)
        for m in papers:
            if have.get(m["id"]) != stamps[m["id"]]:
                ix.add(m, read_json(out / "papers" / m["id"] / "text.json", []), stamps[m["id"]])
            ix.card(m, user.get(m["id"]), said.get(m["id"], ""))
    write_source(out, {"folder": str(source), "files": entries, "settings": settings, "inner": inner or {}})
    db.db.commit()                              # the new books can be searched while the rest is worked out
    if final or not (out / "data" / "links.js").exists():
        connect(out, papers, user, ties, db)
    if not (out / "user.json").exists():
        write_json(out / "user.json", {})
    copy_web(out)
    books = sum(not m.get("edition_of") for m in papers)
    figs = sum(i["kind"] == "figure" for m in papers for i in m["items"])
    eqs = sum(len(m.get("equations") or []) for m in papers)
    tabs = sum(i["kind"] == "table" for m in papers for i in m["items"])
    log(f"Library ready: {books} documents, {figs} figures, {tabs} tables, {eqs} equations."
        + (f" {len(problems)} file(s) need attention, listed in the library." if problems else ""))
    return lib


def _suggest(db, papers: list) -> None:
    """Keywords for documents that have none. The rarity of a word changes slowly, so a result is kept until the library has grown by a tenth."""
    size, have, todo = int(math.log(max(len(papers), 1)) / math.log(1.1)), db.recall("words"), []
    for m in papers:
        if m["keywords"] or m["kind"] == "Administrative":
            m["suggested"] = []
            continue
        mark = hashlib.md5(f"{size}{m['title']}{m['abstract']}".encode("utf-8", "ignore")).hexdigest()
        if have.get(m["id"], "").startswith(mark):
            m["suggested"] = json.loads(have[m["id"]][32:])
        else:
            todo.append((m, mark))
    if todo:
        old = db.recall("rare").get("*")
        base = json.loads(zlib.decompress(old)) if old else {}
        if base.get("size") != size or len(todo) > max(40, .1 * len(papers)):
            counts, freq = db.counts(), {}
            for c in counts.values():
                for k in c:
                    freq[k] = freq.get(k, 0) + 1
            db.keep("rare", {"*": zlib.compress(json.dumps({"size": size, "of": {k: n for k, n in freq.items() if n > 1}}, ensure_ascii=False).encode("utf-8", "ignore"), 1)})
        else:
            counts, freq = db.counts([m["id"] for m, _ in todo]), base["of"]
        for m, _ in todo:
            c = counts[m["id"]]
            m["suggested"] = suggest_keywords(m["title"], m["abstract"], c, {k: freq.get(k, 1) for k in c}, len(papers))
        db.keep("words", {m["id"]: mark + json.dumps(m["suggested"], ensure_ascii=False) for m, mark in todo})


def _parts(out: Path, papers: list, name: str, empty, db) -> dict:
    """The same small file of every document, such as refs.json, opened once and then kept in the library file."""
    have, new = db.recall(name), {}
    for m in papers:
        if m["id"] not in have:
            have[m["id"]] = new[m["id"]] = json.dumps(read_json(out / "papers" / m["id"] / f"{name}.json", empty), ensure_ascii=False)
    db.keep(name, new)
    return {m["id"]: json.loads(have[m["id"]]) for m in papers}


def write_facts(out: Path, papers: list, entries: dict, spare, db) -> dict:
    """Dates, amounts, places and the rest, kept beside each file and gathered for the pages."""
    from . import forms, people
    of, have = {}, {Path(f).name for f in entries.values()} | {Path(x["file"]).name for x in spare}
    kept, new = db.recall("facts"), {}
    for m in papers:
        have |= {Path(c).name for c in m.get("copies") or []}
        folder = out / "papers" / m["id"]
        got = json.loads(kept[m["id"]]) if m["id"] in kept else None
        eyed = "picture" in (m.get("what") or "").lower() and (folder / "gist.json").exists()      # the eyes read more of a picture than the first reader
        good = lambda g: g and g.get("v") == facts.FACTS and g.get("k") == m["kind"] and bool(g.get("eyed")) == eyed
        if not good(got):
            got = read_json(folder / "facts.json", None)
            if not good(got):
                text = read_json(folder / "text.json", [])
                got = {"v": facts.FACTS, "k": m["kind"], **({"eyed": 1} if eyed else {}), **facts.look(m, text, _raw(out, m)), "agenda": agenda.short(m, text, paper_file(out, m["id"]) if m["what"] != "Picture" else None)}
                if n := people.cover(out, m, text):       # a cover that names people
                    got["cover"] = n
                src = original_of(out, m, entries) if m["kind"] == "Data" and not m.get("private") else None
                got["pop"] = facts.pop(src, m["what"]) if src else []
                if not m.get("private") and m["kind"] in ("Administrative", "Document", "Email", "Exercises and exams") and len(m["pages"]) <= 12 and m["what"] in ("PDF", "Word document") and (src := paper_file(out, m["id"])):
                    got["form"] = forms.count(src)
                write_json(folder / "facts.json", got)
            new[m["id"]] = json.dumps(got, ensure_ascii=False)
        of[m["id"]] = {k: v for k, v in got.items() if v and k not in ("v", "k", "eyed")}
    db.keep("facts", new)
    lost = facts.ghosts(papers, of, have)
    write_script(out / "data" / "facts.js", "FACTS", {"of": {k: {a: b for a, b in v.items() if a not in ("files", "odd")} for k, v in of.items()}, "ghosts": lost})
    return {k: v["odd"] for k, v in of.items() if v.get("odd")}


def _raw(out: Path, m: dict) -> list:
    if m.get("private") or m["kind"] not in ("Administrative", "Email", "Document") or len(m["pages"]) > 12 or m.get("repaired") or RTL.search(m["title"]):
        return []
    p = paper_file(out, m["id"])
    try:
        with pdfium.PdfDocument(str(p)) as pdf:
            return [pdf[i].get_textpage().get_text_range() for i in range(len(pdf))]
    except Exception:                           # the passages are enough
        return []


def original_of(out: Path, m: dict, entries: dict) -> Path | None:
    src = origin(out)
    inner = m.get("inside") and next((d for d in (out / "chests" / m["inside"]).rglob("*") if d.is_file() and digest(d) == m["id"]), None)
    p = inner or (Path(src["folder"]) / m["file"] if src.get("folder") else None)
    return p if p and p.is_file() and not cloud.far(p) else None


def connect(out: Path, papers: list, user: dict, ties, db) -> None:
    """References in common, similar documents and topics."""
    mine = [{**m, **{k: v for k, v in user.get(m["id"], {}).items() if k in ("title", "authors", "year", "keywords", "kind")}} for m in papers if not m.get("edition_of") and m["kind"] != "Magic book"]
    links = refs.compare(mine, _parts(out, papers, "refs", [], db), db)
    links["similar"] = topics.similar(mine, db.counts, memo=db)
    links["ties"] = list(ties)
    write_script(out / "data" / "links.js", "LINKS", links)
    db.save_links([(a, b, why, 3) for a, b, why in ties] + [(m["id"], e, "version", 5) for m in papers if m.get("edition_of") for e in [m["edition_of"]]]
                  + [(a, b, "similar", s) for a, rows in links["similar"].items() for b, s, _ in rows]
                  + [(b, w["in"], "cites", 2) for w in links["works"] if w.get("in") for b in w["by"]])
    write_exercises(out, mine, db)
    write_topics(out, mine, db)


def write_exercises(out: Path, papers: list, db) -> None:
    """Every exercise of the library, which ones repeat, and where each was used again."""
    items, heads, used = [], [], {}
    every = _parts(out, papers, "exercises", {"items": []}, db)
    for m in papers:
        d = every[m["id"]]
        if d.get("header") and not m.get("bound"):
            heads.append(m["id"])
        for e in d["items"]:
            items.append({**e, "id": f"{m['id']}:{e['i']}", "doc": m["id"]})
    known = {e["id"] for e in items}
    by_text = {(e["t"], e["x"][:80]): e["id"] for e in items if e["doc"] not in {m["id"] for m in papers if m.get("bound")}}
    bound = {}
    for m in papers:
        if m.get("bound"):
            for it in m["bound"]["items"]:
                for f in [it.get("from"), *it.get("with", [])]:
                    if isinstance(f, dict):     # the file may have been changed since: look for the same words
                        i = f.get("id") if f.get("id") in known else by_text.get((f.get("t"), f.get("x")))
                        if i:
                            used.setdefault(i, []).append([m["id"], m["bound"].get("date", "")])
                            bound.setdefault(m["id"], set()).add(i.split(":")[0])
    near = exercises.compare(items, db)
    copies = set(bound)
    near = {a: rows for a, v in near.items() if (rows := [x for x in v if x[0].split(":")[0] not in copies])}
    write_script(out / "data" / "exercises.js", "EXERCISES", {"items": [{k: v for k, v in e.items() if k not in ("seg", "head") and v not in (None, "")} | {"x": e["x"][:1500]} for e in items if e["doc"] not in copies],
                                                               "near": near, "used": used, "heads": heads, "bound": {k: sorted(v) for k, v in bound.items()}})


def strip(out: Path, pid: str, i: int, width=1000) -> Path | None:
    """The picture of one exercise, exactly as printed."""
    target = out / "papers" / pid / "ex" / f"{i}.webp"
    if target.exists():
        return target
    src = paper_file(out, pid)
    e = next((e for e in read_json(out / "papers" / pid / "exercises.json", {"items": []})["items"] if e["i"] == i), None)
    if not src or not e or not e["seg"]:
        return None
    wide = max(q[3] - q[1] for q in e["seg"])
    s = width / wide
    parts = []
    with pdfium.PdfDocument(str(src)) as pdf:
        for n, x0, t, x1, b in e["seg"]:
            parts.append(pdf[n - 1].render(scale=s).to_pil().convert("RGB").crop([int(x0 * s), int(t * s), int(x1 * s), int(b * s)]))
    im = Image.new("RGB", (max(p.width for p in parts), min(sum(p.height for p in parts), 12000)), "white")
    y = 0
    for p in parts:
        im.paste(p, (0, y))
        y += p.height
    target.parent.mkdir(exist_ok=True)
    tmp = target.with_suffix(f".{os.getpid()}.tmp")
    im.save(tmp, "WEBP", quality=78, method=3)
    os.replace(tmp, target)
    return target


def bind(out: Path, head: dict, items: list, target: Path) -> dict:
    """Check a request from the workbench and bind it."""
    cache: dict = {}

    def data(pid):
        if pid not in cache:
            if not re.fullmatch(r"[0-9a-f]{12}", pid):
                raise ValueError("Unknown document.")
            meta = read_json(out / "papers" / pid / "meta.json", None)
            if not meta or not paper_file(out, pid):
                raise ValueError("One of the documents is no longer in the folder. Remove its exercise and try again.")
            cache[pid] = meta["meta"], read_json(out / "papers" / pid / "exercises.json", {"items": []})
        return cache[pid]
    files = origin(out).get("files", {})
    user = read_json(out / "user.json", {})

    def pick(ident):
        pid, _, i = str(ident).partition(":")
        meta, ex = data(pid)
        e = next((e for e in ex["items"] if str(e["i"]) == i), None)
        if not e:
            raise ValueError("An exercise was not found. Reload the page and choose it again.")
        return {"src": pid, "seg": e["seg"], "from": {"id": ident, "doc": user.get(pid, {}).get("title") or meta["title"], "file": files.get(pid, ""), "n": e["n"], "t": e["t"], "x": e["x"][:80]}}
    clean = []
    for it in items[:60]:
        pts = it.get("pts")
        pts = float(pts) if isinstance(pts, (int, float)) and 0 < pts <= 1000 else None
        new = {"t": str(it.get("t") or "")[:200], "pts": pts}
        if it.get("id"):
            new.update(pick(it["id"]))
            new["lead"] = [pick(x) for x in (it.get("lead") or [])[:4]]
        if it.get("text") is not None:
            new["text"] = str(it["text"])[:30000]
        elif not it.get("id"):
            continue
        clean.append(new)
    if not clean:
        raise ValueError("Add at least one exercise first.")
    h = {k: str(head.get(k) or "")[:160] for k in ("title", "school", "course", "teacher", "level", "year", "date", "duration", "rules")}
    h["title"] = h["title"].strip() or "Exercices"
    h["name"], h["lang"] = bool(head.get("name")), "en" if head.get("lang") == "en" else "fr"
    if head.get("copy"):
        place = data(str(head["copy"]))[1].get("header")
        if place:
            h["copy"] = {"src": head["copy"], "seg": place}
    return binder.bind(target, h, clean, lambda pid: (paper_file(out, pid), data(pid)[0].get("scanned") or []))


def write_topics(out: Path, papers: list | None = None, db=None) -> dict:
    """Label every document with the topic packs that are switched on."""
    if db is None:
        with Store(out) as db:
            return write_topics(out, papers, db)
    if papers is None:
        user = read_json(out / "user.json", {})
        raw = (out / "data" / "library.js").read_text(encoding="utf-8")
        papers = [{**m, **{k: v for k, v in user.get(m["id"], {}).items() if k in ("title", "keywords", "kind")}} for m in json.loads(raw[raw.index("=") + 1:-1])["papers"]]

    def text(pid):
        return " ".join(x[4] for t in read_json(out / "papers" / pid / "text.json", []) if not t.get("r") for x in t["l"])
    packs = topics.read_packs(out)
    data = topics.label(papers, text, packs, db)
    data["packs"] = [{k: p.get(k) for k in ("name", "file", "text", "mine", "on", "error")} for p in packs]
    write_script(out / "data" / "topics.js", "TOPICS", data)
    return data


def _mark_versions(papers):
    """Different files that look like the same paper."""
    groups: dict = {}
    keys: dict = {}
    for m in papers:
        t = tokens(m["title"])
        keys[m["id"]] = k = [f"t:{' '.join(t)}"] * (len(t) > 3) + [f"d:{m['doi']}"] * bool(m["doi"]) + [f"a:{m['arxiv']}"] * bool(m["arxiv"])
        for x in k:
            groups.setdefault(x, set()).add(m["id"])
    for m in papers:
        m["same"] = sorted(set().union(*(groups[k] for k in keys[m["id"]])) - {m["id"]})[:20]


def write_script(path: Path, name: str, data) -> None:
    """Data is stored as a script so the page also works when opened as a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    text = text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    body = f"window.{name}={text};".encode("utf-8", "ignore")
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    with open(tmp, "wb") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())                    # a power cut leaves the old one or the new one, never one full of nothing
    for wait in (.05, .2, .5, 0):               # Windows refuses while a page is reading the old one
        try:
            return os.replace(tmp, path)
        except PermissionError:
            time.sleep(wait)
    path.write_bytes(body)
    tmp.unlink(missing_ok=True)


def copy_web(out: Path) -> None:
    shutil.rmtree(out / "vendor" / "gsap", ignore_errors=True)      # until 1.6; nothing uses it any more
    for f in WEB.rglob("*"):
        if f.is_file():
            t = out / f.relative_to(WEB)
            s = f.stat()
            if t.exists() and (n := t.stat()).st_size == s.st_size and int(n.st_mtime) == int(s.st_mtime):
                continue
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, t)


_ORIGIN: dict = {}


def origin(out) -> dict:
    """source.json, read again only when it changed: with some thousand files it is large, and one page can ask for it for each of them. It is looked at, never changed."""
    p = Path(out) / "source.json"
    try:
        s = p.stat()
    except OSError:
        return read_json(p, {})
    mark = (s.st_mtime_ns, s.st_size, s.st_ino)
    if (had := _ORIGIN.get(str(p))) and had[0] == mark:
        return had[1]
    got = read_json(p, {})
    _ORIGIN[str(p)] = (mark, got)
    while len(_ORIGIN) > 2:
        _ORIGIN.pop(next(iter(_ORIGIN)))
    return got


def paper_file(out: Path, pid: str) -> Path | None:
    """The PDF to show for a paper: the searchable copy when there is one."""
    for name in ("readable.pdf", "source.pdf"):
        p = out / "papers" / pid / name
        if p.exists():
            return p
    p = original(out, pid)
    return p if p and p.suffix.lower() == ".pdf" or p and identify(p).family == "pdf" else None


def original(out: Path, pid: str) -> Path | None:
    """The reader's own file."""
    src = origin(out)
    rel, inner = src.get("files", {}).get(pid), src.get("inner", {}).get(pid)
    p = out / inner["path"] if inner else Path(src.get("folder", "")) / rel if rel else None
    return p if p and p.exists() else None


def render_page(out: Path, pid: str, number: int, width=1300, quality=80, place="pages") -> Path | None:
    target = out / "papers" / pid / place / f"{number}.webp"
    if target.exists():
        return target
    src = paper_file(out, pid)
    if not src:
        return None
    with pdfium.PdfDocument(str(src)) as pdf:
        if not 1 <= number <= len(pdf):
            return None
        page = pdf[number - 1]
        im = page.render(scale=width / page.get_width()).to_pil().convert("RGB")
    target.parent.mkdir(exist_ok=True)
    tmp = target.with_name(f"{number}.{os.getpid()}.tmp")
    im.save(tmp, "WEBP", quality=quality, method=3)
    os.replace(tmp, target)
    return target


def export(out: Path, target: Path, width=1100, note="", log=print) -> None:
    """Write a copy that works on any static host, such as GitHub Pages."""
    out, target = Path(out).resolve(), Path(target).resolve()
    if not (out / "data" / "library.js").exists():
        raise SystemExit(f"No library in {out}. Run 'papershelf build' first.")
    if target == out or target in out.parents:
        raise SystemExit("Choose another folder for the export.")
    if target.exists() and any(target.iterdir()) and not (target / "data" / "library.js").exists():
        raise SystemExit(f"{target} already contains other files. Choose an empty folder.")
    shutil.rmtree(target, ignore_errors=True)
    copy_web(target)
    for f in ("quick.html", "quick.js"):        # the small search window needs the app
        (target / f).unlink(missing_ok=True)
    shutil.rmtree(target / "guide", ignore_errors=True)      # the user guide is for the reader of the app
    shutil.copytree(out / "data", target / "data", dirs_exist_ok=True)
    ids = read_json(out / "source.json", {})["files"]
    raw = (out / "data" / "library.js").read_text(encoding="utf-8")
    lib = json.loads(raw[raw.index("=") + 1:-1])
    hidden = {m["id"] for m in lib["papers"] if m.get("private")}
    if hidden:                                  # private files never leave the computer
        lib["papers"] = [m for m in lib["papers"] if m["id"] not in hidden]
        lib["report"] = None
        write_script(target / "data" / "library.js", "LIBRARY", lib)
        ids = {k: v for k, v in ids.items() if k not in hidden}
        log(f"{len(hidden)} private file(s) left out.")
    for n, pid in enumerate(ids, 1):
        src = out / "papers" / pid
        if not src.exists():
            continue
        dst = target / "papers" / pid
        dst.mkdir(parents=True)
        for f in src.glob("*.webp"):
            shutil.copyfile(f, dst / f.name)
        pdf_path = paper_file(out, pid)
        (dst / "pages").mkdir()
        with pdfium.PdfDocument(str(pdf_path)) as pdf:
            for i in range(len(pdf)):
                page = pdf[i]
                page.render(scale=width / page.get_width()).to_pil().convert("RGB").save(
                    dst / "pages" / f"{i + 1}.webp", quality=68, method=4)
        for e in read_json(src / "exercises.json", {"items": []})["items"]:
            picture = strip(out, pid, e["i"], 900)
            if picture:
                (dst / "ex").mkdir(exist_ok=True)
                shutil.copyfile(picture, dst / "ex" / picture.name)
        log(f"  [{n}/{len(ids)}] {ids[pid]}")
    write_script(target / "data" / "user.js", "USER", read_json(out / "user.json", {}))
    texts = {pid: read_json(out / "papers" / pid / "text.json", []) for pid in ids}
    write_script(target / "data" / "passages.js", "PASSAGES", texts)
    if note:
        with open(target / "data" / "user.js", "a", encoding="utf-8") as f:
            f.write("window.NOTE=" + json.dumps(note).replace("<", "\\u003c") + ";")
    (target / ".nojekyll").write_text("")
    log(f"Exported to {target}")
