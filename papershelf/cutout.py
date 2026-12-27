"""The background of a picture taken away: the grey of the paper around a logo, a stamp or a drawing, and pencil on a printed figure.

Nothing is cut with a hard edge. Each pixel is measured against the paper it stands on, and becomes as transparent as it is like that paper.
"""
from __future__ import annotations

import base64
import io

import numpy as np
from PIL import Image


def _ring(a, part=.04):
    h, w = a.shape[:2]
    d = max(2, int(part * min(h, w)))
    m = np.zeros((h, w), bool)
    m[:d] = m[-d:] = m[:, :d] = m[:, -d:] = True
    return m


def _paper(a):
    """The colour of the background, and how much of the edge of the picture has it."""
    r = a[_ring(a)]
    c = np.median(r, axis=0)
    for _ in range(2):
        near = np.abs(r - c).max(1) < 16
        if near.any():
            c = np.median(r[near], axis=0)
    return c, float((np.abs(r - c).max(1) < 16).mean())


def _field(a, m) -> np.ndarray:
    """The background under the whole picture, with its shadows: a smooth surface through what is surely background."""
    import cv2
    h, w = a.shape[:2]
    k = min(1.0, 160 / max(h, w))
    W, H = max(8, round(w * k)), max(8, round(h * k))
    s, n = cv2.resize(a, (W, H), interpolation=cv2.INTER_AREA), cv2.resize(m.astype(np.float32), (W, H), interpolation=cv2.INTER_AREA) > .85
    if n.sum() < 40:
        return np.broadcast_to(np.median(a[m], axis=0), a.shape).astype(np.float32)
    Y, X = np.mgrid[0:H, 0:W]
    x, y = X / W - .5, Y / H - .5
    T = np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], -1).astype(np.float32)
    out = np.stack([T @ np.linalg.lstsq(T[n], s[:, :, c][n], rcond=None)[0] for c in range(3)], -1)
    return cv2.resize(out.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)


def clear(im: Image.Image, strength: float | None = None) -> Image.Image | None:
    """The picture on nothing. Without a strength, only when it clearly stands on plain light paper; None says that it is left as it is.

    strength: 0 to 1, how different from the background something has to be to stay. Then any plain background is taken away, also a coloured one.
    """
    import cv2
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    if min(a.shape[:2]) < 12:
        return None
    c, share = _paper(a)
    asked = strength is not None
    if not asked and (share < .55 or c.min() < 205 or c.max() - c.min() > 22):
        return None
    s = .3 if strength is None else max(0.0, min(1.0, float(strength)))
    wide = 14 + 60 * s if asked else 20
    near = np.abs(a - c).max(2) < wide
    bg = _field(a, near)
    d = np.abs(a - bg).max(2)
    soft = cv2.GaussianBlur(d, (0, 0), .8)
    lo, hi = (4 + 34 * s, 16 + 70 * s)          # the grain of the paper, and what is surely ink
    alpha = np.clip((soft - lo) / (hi - lo), 0, 1)
    alpha = np.maximum(alpha, np.clip((d - 1.5 * hi) / hi, 0, 1))
    if asked:                                   # what is like the background but closed in, such as a white shirt, stays when it is large
        n, lab, st, _ = cv2.connectedComponentsWithStats((alpha < .5).astype(np.uint8), connectivity=4)
        h, w = d.shape
        edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
        for i in range(1, n):
            if i not in edge and st[i][4] > .06 * h * w:
                alpha[lab == i] = 1
    dots, lab, st, _ = cv2.connectedComponentsWithStats((alpha > .12).astype(np.uint8))      # dust
    least = max(3, 3e-6 * d.size)
    weak = np.zeros(dots, bool)
    peak = np.zeros(dots)
    np.maximum.at(peak, lab.ravel(), alpha.ravel())
    weak[1:] = (st[1:, 4] < least) | (peak[1:] < .3)
    alpha[weak[lab]] = 0
    if (alpha > .3).mean() < .0005:
        return None
    k = np.maximum(alpha, .02)[:, :, None]      # the colour without the paper that shone through
    # on white paper the result looks like the original with its paper made white
    rgb = np.clip((a / np.maximum(bg, 1) * 255 - 255 * (1 - k)) / k, 0, 255) if bg.min() > 150 else np.clip((a - bg * (1 - k)) / k, 0, 255)
    return Image.fromarray(np.dstack([rgb, alpha * 255]).round().astype(np.uint8), "RGBA")


def white(im: Image.Image) -> Image.Image:
    """On white paper, also when a part of it is transparent."""
    if im.mode not in ("RGBA", "LA", "P"):
        return im.convert("RGB")
    im = im.convert("RGBA")
    p = Image.new("RGB", im.size, "white")
    p.paste(im, mask=im.getchannel("A"))
    return p


def url(im: Image.Image) -> str:
    b = io.BytesIO()
    im.save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def opened(src: str) -> Image.Image:
    if not src.startswith("data:image/") or len(src) > 40_000_000:
        raise ValueError("This picture cannot be opened.")
    try:
        im = Image.open(io.BytesIO(base64.b64decode(src.split(",", 1)[1])))
        im.load()
        return white(im)
    except (OSError, ValueError, IndexError) as e:
        raise ValueError("This picture cannot be opened.") from e
