"""Take the useful files out of an archive, into the library's own folder."""
from __future__ import annotations

import os
import re
import shutil
import tarfile
import zipfile
from datetime import datetime
from pathlib import Path

from .editions import _old_name

READ = {".pdf", ".docx", ".doc", ".odt", ".rtf", ".pptx", ".ppt", ".odp", ".xlsx", ".xls", ".ods", ".csv", ".tsv", ".md", ".ipynb", ".tex", ".epub", ".db", ".sqlite"}
JUNK = re.compile(r"(^|/)(\.|__MACOSX|node_modules|__pycache__|venv|site-packages|dist|build|vendor|\.git)(/|$)|(^|/)\.|\.(pyc|class|min\.js|min\.css|map|lock)$", re.I)
MOST, LIMIT = 40, 400_000_000


def unpack(path: Path, target: Path) -> list[tuple[Path, str]]:
    """Files worth a place on the shelves, as (file, name inside). Small archives give everything, large ones their documents."""
    done = target / ".done"
    if done.exists():
        return [(p, n) for n in done.read_text(encoding="utf-8").split("\n") if n and (p := target / n).exists()]
    shutil.rmtree(target, ignore_errors=True)
    out = []
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                items = [(i, i.filename if i.flag_bits & 0x800 else _old_name(i.filename), i.file_size) for i in z.infolist() if not i.is_dir() and not i.flag_bits & 1]
                for i, name, size in choose(items):
                    if size < 200 * max(i.compress_size, 1) + 1_000_000:      # a tiny file that grows without end is a trap
                        out += _one(lambda: _put(z.open(i), target, name, size, datetime(*i.date_time).timestamp() if i.date_time[0] > 1980 else 0))
        elif path.suffix.lower() in (".tar", ".tgz", ".gz", ".bz2", ".xz"):
            with tarfile.open(path) as t:
                for i, name, size in choose([(m, m.name, m.size) for m in t.getmembers() if m.isfile()]):
                    out += _one(lambda: _put(t.extractfile(i), target, name, size, i.mtime))
    except Exception:                           # damaged in a way that no list of errors foresees: what came out so far counts
        pass
    target.mkdir(parents=True, exist_ok=True)
    done.write_text("\n".join(n for _, n in out), encoding="utf-8")
    return out


def _one(put) -> list:
    """One damaged file in an archive does not hide the others."""
    try:
        return put()
    except Exception:
        return []


def choose(items):
    items = [i for i in items if not JUNK.search(i[1]) and ".." not in i[1].replace("\\", "/").split("/") and not re.match(r"[/\\]|[A-Za-z]:", i[1])]
    if len(items) > MOST:
        items = [i for i in items if Path(i[1]).suffix.lower() in READ and i[1].count("/") <= 2 and not re.search(r"(^|/)(readme|changelog|license|contributing)[^/]*$", i[1], re.I)]
        items.sort(key=lambda i: (i[1].count("/"), i[1]))
    out, total = [], 0
    for i in items[:MOST]:
        if total + i[2] <= LIMIT:
            out.append(i)
            total += i[2]
    return out


def _put(src, target, name, size, when=0):
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name.replace("\\", "/"))
    p = target / name
    if target.resolve() not in p.resolve().parents:
        return []
    p.parent.mkdir(parents=True, exist_ok=True)
    left = size + 1024
    try:
        with src, open(p, "wb") as f:
            while left > 0 and (b := src.read(min(1 << 20, left))):
                f.write(b)
                left -= len(b)
    except Exception:
        p.unlink(missing_ok=True)               # half a file is worse than none
        raise
    if when:
        os.utime(p, (when, when))
    return [(p, name)]
