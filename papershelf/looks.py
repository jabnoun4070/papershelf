"""How a picture looks, in a few letters, so that the same picture is found again at another size or in another file."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image


def look(im: Image.Image) -> str:
    """256 yes-or-no answers about light and dark, then the mean colour."""
    im = im.convert("RGB")
    a = np.asarray(im.convert("L"), dtype=np.int16)
    edge = int(np.median(np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])))
    ink = np.abs(a - edge) > 22                 # white borders do not count
    if ink.any():
        ys, xs = np.flatnonzero(ink.any(1)), np.flatnonzero(ink.any(0))
        if ys[-1] - ys[0] > 12 and xs[-1] - xs[0] > 12:
            im = im.crop((int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1))
    g = np.asarray(im.convert("L").resize((17, 16), Image.BOX), dtype=np.int16)
    bits = np.packbits((g[:, 1:] > g[:, :-1] + 1).ravel()).tobytes().hex()
    r = np.asarray(im.resize((1, 1), Image.BOX))[0, 0]
    return bits + "%02x%02x%02x" % tuple(int(v) for v in r) + "%02x" % min(255, round(32 * im.width / max(im.height, 1)))


def far(a: str, b: str) -> int:
    """0 for the same picture, 256 for the opposite. Pictures of another shape are never the same."""
    if len(a) != 72 or len(b) != 72 or not .8 < (int(a[70:], 16) + 1) / (int(b[70:], 16) + 1) < 1.25:
        return 256
    return bin(int(a[:64], 16) ^ int(b[:64], 16)).count("1") + sum(abs(int(a[k:k + 2], 16) - int(b[k:k + 2], 16)) for k in (64, 66, 68)) // 8


def add(items: list, folder: Path) -> None:
    for i in items:
        if i["kind"] == "figure":
            try:
                with Image.open(folder / i["file"]) as im:
                    i["look"] = look(im)
            except OSError:
                continue


def same(mine: str, papers: list, skip=None, limit=60) -> list:
    """Where else this picture stands: [paper, place in its list, distance]."""
    out = []
    for m in papers:
        for n, i in enumerate(m["items"]):
            if i.get("look") and (m["id"], n) != skip:
                d = far(mine, i["look"])
                if d <= 34:
                    out.append([m["id"], n, d])
        if m.get("sign") and (m["id"], None) != skip:
            d = far(mine, m["sign"])
            if d <= 34:
                out.append([m["id"], None, d])
    return sorted(out, key=lambda x: x[2])[:limit]
