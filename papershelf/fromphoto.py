"""An Arabic page that was rebuilt from a photo, as a Word file: its words as words, its tables as tables, and in their cells the signatures and stamps as pictures.

A PDF is a poor messenger for Arabic: its letters lie in it as drawings, and whoever reads them out again gets half of them. So the page goes on to a quick task in this form.
"""
from __future__ import annotations

import base64
import io
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image

ARABIC = re.compile(r"[\u0620-\u064a]")
FONT = "Arial"


def arabic(model: dict) -> bool:
    t = " ".join([r.get("t", "") for i in model["items"] if i["type"] == "text" for ln in i["lines"] for r in ln["runs"]] + [s["t"] for i in model["items"] for s in i.get("say") or []])
    return len(ARABIC.findall(t)) > .4 * max(1, len(re.findall(r"[^\W\d_]", t)))


def _open(src: str) -> Image.Image:
    im = Image.open(io.BytesIO(base64.b64decode(src.split(",", 1)[1])))
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
    return im.convert("RGB")


def things(model: dict) -> list[dict]:
    """Everything on the page with its place, in points: {k: text, pic, box or dots, x0, y0, x1, y1, ...}."""
    from . import kept
    out = []
    for i in model["items"]:
        if i.get("layer") == "notes":
            continue
        if i["type"] == "text":
            for ln in i["lines"]:
                t = "".join(r.get("t") or f" {r.get('f', '')} " for r in ln["runs"]).strip()
                if t:
                    out.append({"k": "text", "t": t, "b": any(r.get("b") for r in ln["runs"]), "size": i["size"], "c": i.get("colour") or "#161616", "x0": ln["x"], "x1": ln["x"] + ln["w"], "y0": ln["y"] - .8 * i["size"], "y1": ln["y"] + .3 * i["size"]})
        elif i["type"] == "rect" and i["w"] < 40 and i["h"] < 40:
            out.append({"k": "box", "x0": i["x"], "y0": i["y"], "x1": i["x"] + i["w"], "y1": i["y"] + i["h"]})
        elif i["type"] == "image" and str(i.get("src", "")).startswith("data:"):
            im = _open(i["src"])
            a, (W, H) = np.array(im), im.size
            for s in i.get("say") or []:
                if s.get("no"):
                    continue
                x, y, w, h = s["b"]
                out.append({"k": "text", "t": s["t"], "b": bool(s.get("f")), "read": 1, "size": .62 * h * i["h"], "c": s.get("c") or "#161616", "x0": i["x"] + x * i["w"], "x1": i["x"] + (x + w) * i["w"], "y0": i["y"] + y * i["h"], "y1": i["y"] + (y + h) * i["h"]})
                a[max(0, int((y - .08 * h) * H)):int((y + 1.08 * h) * H) + 1, max(0, int(x * W) - 3):int((x + w) * W) + 4] = 255
            ink = np.clip(255 - a.astype(np.float32).min(2) * 255 / 246, 0, 255)
            high = max(8.0, 9.0 * W / max(1.0, i["w"]))
            for x0, y0, x1, y1 in kept.blocks(ink, high):
                if (x1 - x0) * i["w"] / W < 5 and (y1 - y0) * i["h"] / H < 5:
                    continue
                p = {"x0": i["x"] + x0 / W * i["w"], "y0": i["y"] + y0 / H * i["h"], "x1": i["x"] + x1 / W * i["w"], "y1": i["y"] + y1 / H * i["h"]}
                if p["y1"] - p["y0"] < 7 and p["x1"] - p["x0"] > 12 * (p["y1"] - p["y0"]):
                    out.append({"k": "dots", **p})
                else:
                    out.append({"k": "pic", "im": Image.fromarray(a[y0:y1, x0:x1]), **p})
    read = [t for t in out if t["k"] == "text" and t.get("read")]
    if read:                                    # the height of a line that was read tells the size of its letters only roughly: near the usual one it is the usual one
        usual = float(np.median([t["size"] for t in read]))
        for t in read:
            fit = 2.35 * (t["x1"] - t["x0"]) / max(4, len(t["t"]))
            t["size"] = min(usual if .55 * usual < t["size"] < 1.5 * usual else t["size"], max(6.0, fit))
    return out


def _in(t: dict, b) -> bool:
    return b[0] < (t["x0"] + t["x1"]) / 2 < b[2] and b[1] < (t["y0"] + t["y1"]) / 2 < b[3]


class _Doc:
    def __init__(self, k: float, wide: float):
        self.k, self.wide, self.media = k, wide, []

    def run(self, t: str, bold=False, size=11.0, colour="#161616") -> str:
        rtl = "<w:rtl/>" if ARABIC.search(t) else ""
        z = max(12, min(96, round(2 * size)))
        c = colour.lstrip("#")[:6]
        b = "<w:b/><w:bCs/>" if bold else ""
        return f'<w:r><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/>{b}<w:color w:val="{c}"/><w:sz w:val="{z}"/><w:szCs w:val="{z}"/>{rtl}</w:rPr><w:t xml:space="preserve">{escape(t)}</w:t></w:r>'

    def pic(self, im: Image.Image, w: float, h: float) -> str:
        b = io.BytesIO()
        im.save(b, "PNG", optimize=True)
        self.media.append(b.getvalue())
        n = len(self.media)
        x, y = round(w * 12700), round(h * 12700)
        return (f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{x}" cy="{y}"/><wp:docPr id="{n}" name="Picture {n}"/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="{n}" name="p{n}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
                f'<pic:blipFill><a:blip r:embed="rId{n}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{x}" cy="{y}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')

    def par(self, inner: str, align="start", before=0.0, after=0.0, rtl=True) -> str:
        return f'<w:p><w:pPr>{"<w:bidi/>" if rtl else ""}<w:spacing w:before="{round(20 * before)}" w:after="{round(20 * after)}"/><w:jc w:val="{align}"/></w:pPr>{inner}</w:p>'

    def rows(self, l: list[dict], box, sized: float) -> str:
        """The things of one cell, or of the page beside its tables, line by line."""
        k, x0, y0, x1, _ = self.k, *box
        lines: list = []
        for t in sorted(l, key=lambda t: (t["y0"] + t["y1"]) / 2):
            mid = (t["y0"] + t["y1"]) / 2
            beside = lambda q: q["x1"] < t["x0"] + 4 or t["x1"] < q["x0"] + 4
            if lines and t["k"] == "pic" and all(beside(q) for q in lines[-1]) and any(q["k"] == "pic" and min(q["y1"], t["y1"]) - max(q["y0"], t["y0"]) > .4 * min(q["y1"] - q["y0"], t["y1"] - t["y0"]) for q in lines[-1]) and sum(q["x1"] - q["x0"] for q in [*lines[-1], t]) < .97 * (x1 - x0):
                lines[-1].append(t)
            elif lines and t["k"] != "pic" and any(q["k"] != "pic" and min(q["y1"], t["y1"]) - max(q["y0"], t["y0"]) > .45 * min(q["y1"] - q["y0"], t["y1"] - t["y0"]) or q["k"] == "text" and q["y0"] < mid < q["y1"] for q in lines[-1]):
                lines[-1].append(t)
            else:
                lines.append([t])
        out, y = [], y0
        for row in lines:
            row.sort(key=lambda t: -t["x1"])
            top, low = min(t["y0"] for t in row), max(t["y1"] for t in row)
            a, b = min(t["x0"] for t in row), max(t["x1"] for t in row)
            centre = abs((a + b) / 2 - (x0 + x1) / 2) < .09 * (x1 - x0) and b - a < .8 * (x1 - x0)
            rtl = any(t["k"] == "text" and ARABIC.search(t["t"]) for t in row) or not any(t["k"] == "text" for t in row)
            left = not centre and (a - x0) < .25 * (x1 - b)
            inner, last = "", None
            size = float(np.median([t["size"] for t in row if t["k"] == "text"] or [sized])) * k
            for t in row:
                if last is not None:
                    far = last["x0"] - t["x1"]
                    inner += self.run("\u00a0" * max(1, min(40, int(far * k / (.28 * size) - .5))), size=size)
                if t["k"] == "text":
                    inner += self.run(re.sub(r"[.…]{2,}$", "", t["t"]).strip() if any(q["k"] == "dots" for q in row) else t["t"], t["b"], size, t["c"])
                elif t["k"] == "box":
                    inner += self.run("☐", size=1.15 * size)
                elif t["k"] == "dots":
                    inner += self.run("." * max(6, int((t["x1"] - t["x0"]) * k / (.29 * size))), size=size)
                else:
                    w, h = (t["x1"] - t["x0"]) * k, (t["y1"] - t["y0"]) * k
                    most = max(20.0, (x1 - x0) * k - 12)
                    if w > most:
                        w, h = most, h * most / w
                    inner += self.pic(t["im"], w, h)
                last = t
            out.append(self.par(inner, "center" if centre else "end" if left and rtl else "start", max(0.0, min(60.0, (top - y) * k * .8)), 0, rtl))
            y = low
        return "".join(out)

    def table(self, t: dict, l: list[dict], size: float) -> str:
        k = self.k
        xs, ys = [t["x"] + v for v in t["xs"]], [t["y"] + v for v in t["ys"]]
        n = len(xs) - 1
        grid = "".join(f'<w:gridCol w:w="{round(20 * k * (xs[q + 1] - xs[q]))}"/>' for q in reversed(range(n)))
        at = {}
        for r0, c0, r1, c1 in t["cells"]:
            at[r0, c0] = (r1, c1)
        body = ""
        for r in range(len(ys) - 1):
            row, q = "", n - 1
            while q >= 0:                       # from the right column to the left one
                own = next(((r0, c0, *v) for (r0, c0), v in at.items() if r0 <= r < v[0] and c0 <= q < v[1]), (r, q, r + 1, q + 1))
                r0, c0, r1, c1 = own
                box = (xs[c0], ys[r0], xs[c1], ys[r1])
                props = f'<w:tcW w:w="{round(20 * k * (box[2] - box[0]))}" w:type="dxa"/>' + (f'<w:gridSpan w:val="{c1 - c0}"/>' if c1 - c0 > 1 else "") + ('<w:vMerge w:val="restart"/>' if r1 - r0 > 1 and r == r0 else "<w:vMerge/>" if r1 - r0 > 1 else "")
                inside = self.rows([x for x in l if _in(x, box)], box, size) if r == r0 else ""
                row += f"<w:tc><w:tcPr>{props}</w:tcPr>{inside or self.par('')}</w:tc>"
                q = c0 - 1
            body += f'<w:tr><w:trPr><w:trHeight w:val="{round(20 * k * (ys[r + 1] - ys[r]))}" w:hRule="atLeast"/></w:trPr>{row}</w:tr>'
        side = "".join(f'<w:{s} w:val="single" w:sz="6" w:space="0" w:color="161616"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
        return f'<w:tbl><w:tblPr><w:bidiVisual/><w:tblW w:w="{round(20 * k * (xs[-1] - xs[0]))}" w:type="dxa"/><w:jc w:val="center"/><w:tblBorders>{side}</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="60" w:type="dxa"/><w:right w:w="60" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>{grid}</w:tblGrid>{body}</w:tbl>'


def _cut(l: list[dict], tables: list[dict]) -> list[dict]:
    """A piece that lies over several cells is cut at their borders, each part with the cell that it stands in."""
    out = []
    for t in l:
        own = [q for q in tables if t["k"] == "pic" and min(t["x1"], q["x"] + q["w"]) > max(t["x0"], q["x"]) and min(t["y1"], q["y"] + q["h"]) > max(t["y0"], q["y"])]
        if not own:
            out.append(t)
            continue
        q = own[0]
        W, H = t["im"].size
        sx, sy = W / (t["x1"] - t["x0"]), H / (t["y1"] - t["y0"])
        a = np.asarray(t["im"])
        for r0, c0, r1, c1 in q["cells"]:
            b = [q["x"] + q["xs"][c0], q["y"] + q["ys"][r0], q["x"] + q["xs"][c1], q["y"] + q["ys"][r1]]
            if r1 == len(q["ys"]) - 1:          # what hangs out below belongs to the last row
                b[3] = max(b[3], min(t["y1"], b[3] + 30))
            x0, y0, x1, y1 = max(b[0], t["x0"]), max(b[1], t["y0"]), min(b[2], t["x1"]), min(b[3], t["y1"])
            if x1 - x0 < 3 or y1 - y0 < 3:
                continue
            z = a[int((y0 - t["y0"]) * sy):int((y1 - t["y0"]) * sy) + 1, int((x0 - t["x0"]) * sx):int((x1 - t["x0"]) * sx) + 1]
            dark = z.min(2) < 200
            if dark.sum() < 60:
                continue
            r, c = np.flatnonzero(dark.any(1)), np.flatnonzero(dark.any(0))
            r0_, r1_, c0_, c1_ = r[0], r[-1] + 1, c[0], c[-1] + 1
            if (r1_ - r0_) / sy < 3 or (c1_ - c0_) / sx < 3:
                continue
            out.append({"k": "pic", "im": Image.fromarray(z[r0_:r1_, c0_:c1_]), "x0": x0 + c0_ / sx, "x1": x0 + c1_ / sx, "y0": y0 + r0_ / sy, "y1": min(b[3] - 1, y0 + r1_ / sy)})
    return out


def docx(model: dict, target: Path, title="") -> Path:
    tables = sorted((i for i in model["items"] if i["type"] == "table"), key=lambda t: t["y"])
    l = _cut(things(model), tables)
    size = float(np.median([t["size"] for t in l if t["k"] == "text"] or [11]))
    wide = model["w"] > model["h"] and size * 595 / model["w"] < 8.5      # half a sheet that was photographed is no broad one
    W, H = (842, 595) if wide else (595, 842)
    k = W / model["w"]
    D, body, y = _Doc(k, W), "", 0.0
    in_ = lambda t: any(_in(t, (q["x"], q["y"], q["x"] + q["w"], q["y"] + q["h"] + 1)) for q in tables)
    free = [t for t in l if not in_(t)]
    left = min([t["x0"] for t in l] + [q["x"] for q in tables] or [0])
    right = max([t["x1"] for t in l] + [q["x"] + q["w"] for q in tables] or [model["w"]])
    for q in [*tables, None]:
        low = q["y"] if q else 1e9
        part = [t for t in free if y <= (t["y0"] + t["y1"]) / 2 < low]
        body += D.rows(part, (left, y or min([t["y0"] for t in part] or [0]), right, low), size)
        if q:
            gap = q["y"] - max([t["y1"] for t in part] or [y])
            body += D.par("", before=max(0, min(30, .5 * gap * k)))
            body += D.table(q, [t for t in l if in_(t)], size)
            y = q["y"] + q["h"]
    m = max(28, min(70, round(left * k)))
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"'
    doc = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {ns}><w:body>{body}<w:sectPr><w:pgSz w:w="{W * 20}" w:h="{H * 20}"{" w:orient=" + chr(34) + "landscape" + chr(34) if wide else ""}/><w:pgMar w:top="720" w:right="{m * 20}" w:bottom="720" w:left="{m * 20}" w:header="360" w:footer="360" w:gutter="0"/><w:bidi/></w:sectPr></w:body></w:document>'
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    kinds = '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>'
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", head + kinds)
        z.writestr("_rels/.rels", head + f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{R}/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
        z.writestr("docProps/core.xml", head + f'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{escape(title)}</dc:title></cp:coreProperties>')
        z.writestr("word/document.xml", doc)
        z.writestr("word/_rels/document.xml.rels", head + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(f'<Relationship Id="rId{n}" Type="{R}/image" Target="media/p{n}.png"/>' for n in range(1, len(D.media) + 1)) + "</Relationships>")
        for n, b in enumerate(D.media, 1):
            z.writestr(f"word/media/p{n}.png", b)
    return target
