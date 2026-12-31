"""Files that are only in the cloud. OneDrive, Dropbox and others show a file in its folder while its content is still far away;
opening it, even for one byte, brings all of it here. So nothing here opens such a file: its name, size and date are known, and it is read when the reader asks.

A file that was read once and was sent back to the cloud afterwards ("free up space") keeps its place on the shelf.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

FAR = 0x1000 | 0x40000 | 0x400000               # offline, recalled when it is opened, recalled when it is read
LINK = 0x20000000                               # in the mark of a folder: it only leads to another place. The folders of OneDrive have a mark without it.
ROOM = 3_000_000_000                            # so much stays free on the disk


def only(s) -> bool:
    """From what the disk says about a file, without opening it."""
    return bool((getattr(s, "st_file_attributes", 0) or 0) & FAR)


def far(p) -> bool:
    try:
        return only(os.stat(p, follow_symlinks=False))
    except OSError:
        return False


def leads_away(s) -> bool:
    """A folder that is only a link to another place."""
    return bool((getattr(s, "st_file_attributes", 0) or 0) & 0x400) and bool((getattr(s, "st_reparse_tag", 0) or LINK) & LINK)


def without(seen: dict, away: dict, known: dict, rel) -> dict:
    """The files that can be read now, and those in the cloud that were read before and did not change. rel: the name of a path in the library."""
    if not away:
        return seen
    same = lambda p, v: (k := known.get(rel(p))) and k["size"] == v[0] and k["time"] == v[1]
    return {p: v for p, v in seen.items() if p not in away or same(p, v)}


def waiting(folder, out) -> dict:
    """{path: size} of what lies only in the cloud and that the reader wants from this folder."""
    from . import bundles, choose
    away: dict = {}
    found = choose.narrow(bundles.look(Path(folder), out, bundles.rules(out), [], away), choose.of(out, folder))
    return {p: found[p][0] for p in away if p in found}


def bring(out, folder, step) -> str:
    """Every wanted file of this folder is read once from end to end, so that the cloud program brings it. The library finds it afterwards like any new file."""
    l = sorted(waiting(folder, out).items(), key=lambda x: x[1])
    whole, done, bad = sum(s for _, s in l), 0, 0
    if not l:
        return "Nothing waits in the cloud for this folder."
    if shutil.disk_usage(folder).free < whole + ROOM:
        raise ValueError(f"These files need {whole / 1e9:.1f} GB, and that much is not free on the disk. Choose fewer kinds, or read a smaller folder.")
    for n, (p, size) in enumerate(l):
        step(n, len(l), os.path.basename(p))
        try:
            with open(p, "rb") as f:
                while f.read(1 << 22):
                    step(n, len(l))
            done += 1
        except OSError:                         # no internet, or the cloud program is closed
            bad += 1
            if bad > 5 and not done:
                raise ValueError("The cloud program does not give the files. Look whether it is open and connected, then try again.") from None
    step(len(l), len(l))
    return f"{done} files are here now." + (f" {bad} could not be fetched." if bad else "")
