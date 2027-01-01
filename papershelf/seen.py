"""One reading of a photographed or scanned page, for everything that asks for its words: the text of the book, its title, its dates, the names on it, the search.

The picture is made even before it is read (turned upright, freed of grain), then the eyes read every line, Latin or Arabic.
What they saw is kept beside the book in seen.json, so no page is read twice.
"""
from __future__ import annotations

import base64
import json
import re
import zlib
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

from . import eyes, flat

NOW = 1                                         # raised when this reading gets better: photos are then read once more, after the new files
FEW = 12                                        # so many scanned pages of a file are read by the eyes. In a longer one, only those that the quick reader could not read well.
SIDE = 2400                                     # more dots show no letter better
AR = re.compile("[\u0621-\u064a]")
STRANGE = re.compile(r"[\u2e80-\u9fff\uac00-\ud7af]")
_TURN = {0: 0, 1: 270, 2: 180, 3: 90}


def ready() -> bool:
    return eyes.ready()


def lines(im: Image.Image, quads) -> list[dict]:
    """[{box, tall, text, sure, ar, at}] of the lines that could be read, in the order in which they stand."""
    crops = [eyes.take(im, q) for q in quads]
    both, far, latin = eyes.arabic_there() and bool(crops), {}, {}
    wide = [n for n, c in enumerate(crops) if c.width > 3 * c.height] if both else []
    some = wide[::max(1, len(wide) // 6)][:7]
    if some:                                    # is it an Arabic page? Then the small Arabic reader goes first, and the other one is asked only where it is not sure or where numbers stand
        far = dict(zip(some, eyes.arabic([crops[n] for n in some])))
        if sum(p > .6 and len(AR.findall(a)) > 5 for a, p in far.values()) > .4 * len(some):
            rest = [n for n in range(len(crops)) if n not in far]
            far |= dict(zip(rest, eyes.arabic([crops[n] for n in rest])))
    clear = {n for n, (a, p) in far.items() if len(far) > len(some) and p > .62 and len(AR.findall(a)) > .8 * len(re.sub(r"\s", "", a)) and not re.search(r"\d", a)}
    rest = [n for n in range(len(crops)) if n not in clear]
    latin = dict(zip(rest, eyes.words([crops[n] for n in rest]))) if rest else {}
    odd = [n for n, l in latin.items() if n not in far and (l["sure"] < .93 or len(re.findall(r"[A-Za-zÀ-ÿ0-9]", l["text"])) < .6 * len(re.sub(r"\s", "", l["text"])))] if both else []
    far |= dict(zip(odd, eyes.arabic([crops[n] for n in odd]))) if odd else {}
    out = []
    for n, q in enumerate(quads):
        l = latin.get(n) or {"text": "", "sure": 0.0, "at": []}
        a, p = far.get(n, ("", 0.0))
        many = len(AR.findall(a))
        ar = many > 2 and (p > l["sure"] - .1 or len(re.findall(r"[A-Za-zÀ-ÿ]", l["text"])) < many / 2)
        text, sure = (a, p) if ar else (l["text"], l["sure"])
        if sure < .55 or STRANGE.search(text) or not text.strip():
            continue
        if ar and re.search(r"\d{4}", l["text"]) and Counter(re.findall(r"\d", l["text"])) - Counter(re.findall(r"\d", a)):      # numbers are better known by the other reader
            text += " " + " ".join(re.findall(r"[\d/.\-–]{4,}", l["text"]))
        out.append({"box": [float(q[:, 0].min()), float(q[:, 1].min()), float(q[:, 0].max()), float(q[:, 1].max())], "tall": float(np.linalg.norm(q[0] - q[3])),
                    "text": " ".join(text.split()) if ar else text.strip(), "sure": round(float(sure), 3), "ar": ar, "at": None if ar else (l["text"], l["at"])})
    return out


def second(im: Image.Image, ls: list[dict]) -> list[dict]:
    """The lines of an Arabic page, asked of Tesseract too. The eyes know large, drawn and faint letters; Tesseract knows small even print better, with its numbers and the room between the words. Each line comes from the one that read it better."""
    import tempfile

    from . import ocr
    have = ocr.languages()
    if not have or not (ocr.MINE / "ara.traineddata").exists() and "ara" not in have:
        return ls
    k = max(1.0, min(3.0, SIDE / max(im.size)))
    big = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS) if k > 1.02 else im
    try:
        with tempfile.TemporaryDirectory() as tmp:
            got, _ = ocr._arabic(ocr._even_light(big) if ocr._uneven(big) else big, tmp, 300, "eng" if "eng" in have else "")
    except (RuntimeError, OSError):
        return ls
    got = [[*(v / k for v in w[:4]), w[4], w[5], w[8]] for w in got]
    tops: dict = {}
    for w in got:
        tops.setdefault(w[6], []).append(w[1])
    row = lambda w: (float(np.median(tops[w[6]])), -w[2])       # a slanting line can cover two rows of small print: one after the other
    out, used = [], set()
    for l in ls:
        x0, y0, x1, y1 = l["box"]
        mine = [w for w in got if id(w) not in used and y0 < (w[1] + w[3]) / 2 < y1 and x0 - .3 * l["tall"] < (w[0] + w[2]) / 2 < x1 + .3 * l["tall"]]
        text = " ".join(w[4] for w in sorted(mine, key=row))
        n, m = len(AR.findall(l["text"])), len(AR.findall(text))
        good = [w for w in mine if len(AR.findall(w[4])) > 1 or re.search(r"\d", w[4])]
        if (l["ar"] or n) and len(good) > 1 and m > 5 and m >= .8 * n and np.median([w[5] for w in good]) > max(82, 100 * l["sure"] - 8) and np.percentile([w[5] for w in good], 20) > 45 and not STRANGE.search(text):
            words_ = [(w[4], w[0], w[2]) for w in sorted(mine, key=row) if w[5] > 25 or len(w[4]) > 2]
            used |= {id(w) for w in mine}
            l = {**l, "text": " ".join(w[0] for w in words_), "words": words_, "ar": True, "sure": round(float(np.median([w[5] for w in good])) / 100, 3), "at": None}
        out.append(l)
    return out


def _words(l: dict) -> list:
    """[(text, x0, x1)] of one line."""
    x0, _, x1, _ = l["box"]
    if l.get("words"):
        return l["words"]
    if l["at"] and len(l["at"][0]) == len(l["at"][1]):
        t, at = l["at"]
        half = .3 / max(1, len(t)) if len(t) < 3 else .3 * float(np.median(np.diff(at)))
        return [(m[0], x0 + (x1 - x0) * max(0.0, at[m.start()] - half), x0 + (x1 - x0) * min(1.0, at[m.end() - 1] + half)) for m in re.finditer(r"\S+", t)]
    ws, out, k = l["text"].split(), [], 0
    whole = max(1, len(" ".join(ws)))
    for w in ws:                                # from right to left, each as long as its letters
        a, b = k / whole, (k + len(w)) / whole
        out.append((w, x1 - (x1 - x0) * b, x1 - (x1 - x0) * a) if l["ar"] else (w, x0 + (x1 - x0) * a, x0 + (x1 - x0) * b))
        k += len(w) + 1
    return out


def rows(ls: list[dict]) -> list[list]:
    """The words as the reader of a page wants them: x0, top, x1, bottom, text, how sure, height of the line, its top, its number. Pieces that stand close beside each other are one line."""
    left, groups = sorted(ls, key=lambda l: (l["box"][1] + l["box"][3], l["box"][0])), []
    for l in left:
        x0, y0, x1, y1 = l["box"]
        for g in groups[::-1][:12]:
            o = next((o for o in g if min(y1, o["box"][3]) - max(y0, o["box"][1]) > .6 * min(y1 - y0, o["box"][3] - o["box"][1]) and max(l["tall"], o["tall"]) < 1.6 * min(l["tall"], o["tall"])
                      and -.3 * l["tall"] < max(x0 - o["box"][2], o["box"][0] - x1) < 1.1 * l["tall"]), None)
            if o:
                g.append(l)
                break
        else:
            groups.append([l])
    out = []
    for n, g in enumerate(groups):
        ar = sum(l["ar"] for l in g) > len(g) / 2
        g.sort(key=lambda l: -l["box"][2] if ar else l["box"][0])
        ink = .95 * float(np.median([l["tall"] for l in g]))      # from the highest letter to the lowest: about the size of the print
        tall = 1.7 * ink                        # and the height of a line, as the other reader counts it
        for l in g:
            mid = (l["box"][1] + l["box"][3]) / 2
            for t, a, b in _words(l):
                out.append([a, mid - ink / 2, b, mid + ink / 2, t, round(100 * l["sure"]), tall, mid - tall / 2, n])
    return out


def page(im: Image.Image) -> dict:
    """{turn: by how much the picture has to be turned clockwise, size, lines, words, sure, ar}: places in the turned picture, as parts of its width and height."""
    im = im.convert("RGB")
    k = SIDE / max(im.size)
    if k < 1:
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    im = flat.calm(im)
    up, q, turn = flat.upright(im, told=True)
    if len(q) and max(up.size) > 1300:          # small letters are found in the full size
        q = eyes.find(up)
    ls = lines(up, q)
    if flat.night(up) and ls and flat.light_letters(up, [np.array([[l["box"][0], l["box"][1]], [l["box"][2], l["box"][1]], [l["box"][2], l["box"][3]], [l["box"][0], l["box"][3]]]) for l in ls]):
        day = flat.day(up)
        more = lines(day, eyes.find(day))
        if sum(len(l["text"]) * l["sure"] for l in more) > sum(len(l["text"]) * l["sure"] for l in ls):
            ls = more
    if sum(len(l["text"]) for l in ls if l["ar"]) > .3 * sum(len(l["text"]) for l in ls):
        ls = second(up, ls)
    n = sum(len(l["text"]) for l in ls)
    return {"v": NOW, "turn": _TURN[turn], "size": [up.width, up.height], "lines": ls, "sure": round(sum(l["sure"] * len(l["text"]) for l in ls) / n, 3) if n else 0.0,
            "ar": sum(len(l["text"]) for l in ls if l["ar"]) > .5 * n if n else False}


def kept(p: dict) -> dict:
    """What is written down: without the places of single letters."""
    return {"size": p["size"], "sure": p["sure"], "lines": [[*(round(v, 1) for v in l["box"]), l["text"], l["sure"]] for l in p["lines"]]}


def points(p: dict, w: float) -> list[list]:
    """The words in the points of a page that is so wide."""
    k = w / max(1, p["size"][0])
    return [[*(round(v * k, 1) for v in r[:4]), r[4], r[5], round(r[6] * k, 1), round(r[7] * k, 1), r[8]] for r in rows(p["lines"])]


def of(out, pid: str, n: int = 1) -> tuple[list, list] | None:
    """([x0, y0, x1, y1, text] of each line of a page that was read already, the size it was read in)."""
    try:
        d = json.loads((Path(out) / "papers" / pid / "seen.json").read_text(encoding="utf-8"))
        p = d["pages"].get(str(n))
    except (OSError, ValueError, KeyError, AttributeError):
        return None
    return ([l[:5] for l in p["lines"]], p["size"]) if p else None


def layer(words: list, w: float, h: float):
    """A page with these words in letters that nobody sees, to be laid over the picture. words: in points from the top."""
    import pikepdf
    pdf = pikepdf.new()
    D, N = pikepdf.Dictionary, pikepdf.Name
    about = D(Type=N.FontDescriptor, FontName=N("/GlyphLessSeen"), Flags=5, FontBBox=[0, -200, 500, 800], ItalicAngle=0, Ascent=800, Descent=-200, CapHeight=800, StemV=80, FontFile2=pdf.make_stream(zlib.decompress(base64.b85decode(FONT))))
    tiny = D(Type=N.Font, Subtype=N.CIDFontType2, BaseFont=N("/GlyphLessSeen"), CIDToGIDMap=pdf.make_stream(b"\0\1" * 65536), DW=500, FontDescriptor=pdf.make_indirect(about),
             CIDSystemInfo=D(Registry=pikepdf.String("Adobe"), Ordering=pikepdf.String("Identity"), Supplement=0))
    font = D(Type=N.Font, Subtype=N.Type0, BaseFont=N("/GlyphLessSeen"), Encoding=N("/Identity-H"), DescendantFonts=[pdf.make_indirect(tiny)], ToUnicode=pdf.make_stream(CMAP))
    body = ["BT 3 Tr"]
    for x0, _, x1, bottom, t, _, tall, *_ in words:
        t = "".join(c for c in t if ord(c) < 0xd800 or 0xe000 <= ord(c) < 0xffff)
        if not t or x1 <= x0:
            continue
        size = max(2.0, .62 * tall)             # as the reader of a page takes it
        if AR.search(t):                        # as the letters stand on the page, numbers and Latin words from left to right: the reader of a PDF turns them round
            t = "".join(reversed(PIECES.findall(t)))
        body.append(f"/F0 {size:.2f} Tf {100 * (x1 - x0) / (.5 * size * len(t)):.1f} Tz 1 0 0 1 {x0:.2f} {h - bottom + .2 * size:.2f} Tm <{t.encode('utf-16-be').hex()}> Tj")
    body.append("ET")
    pdf.add_blank_page(page_size=(w, h))
    pdf.pages[0].Resources = D(Font=D(F0=pdf.make_indirect(font)))
    pdf.pages[0].Contents = pdf.make_stream("\n".join(body).encode())
    return pdf


def note(path, pages: list) -> None:
    """A PDF that was made here from Arabic words: what stands on it is written into it, since letters that are joined in print cannot be told from their shapes.
    pages: for each page [x0, y0, x1, y1, text] of its lines, in parts of its width and height."""
    import pikepdf
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        pdf.Root["/PapershelfWords"] = pdf.make_stream(json.dumps(pages, ensure_ascii=False).encode("utf-8", "ignore"))
        pdf.save(path)


def told(path) -> dict:
    """{page: its words, in points} of such a PDF."""
    import pikepdf
    try:
        with open(path, "rb") as f:
            if f.read(5) != b"%PDF-":
                return {}
        with pikepdf.open(path) as pdf:
            if "/PapershelfWords" not in pdf.Root:
                return {}
            pages, out = json.loads(pdf.Root["/PapershelfWords"].read_bytes()), {}
            for n, (page, l) in enumerate(zip(pdf.pages, pages), 1):
                box = [float(v) for v in page.cropbox]
                w, h = box[2] - box[0], box[3] - box[1]
                got = [{"box": [x0 * w, y0 * h, x1 * w, y1 * h], "tall": .9 * (y1 - y0) * h, "text": str(t), "sure": 1.0, "ar": bool(AR.search(str(t))), "at": None} for x0, y0, x1, y1, t in l if str(t).strip()]
                out[n] = [[*(round(v, 1) for v in r[:4]), r[4], 100, round(r[6], 1), round(r[7], 1), r[8]] for r in rows(got)]
            return out
    except Exception:                           # a file with a key or a fault is read like any other
        return {}


FONT = "c-n<hO-sW-5Ph3%{K5~4AC#UVh<K_fQhE>sMS3Yz+N+>J*XEG6p^0E`f)|gT{S6-c4+>WB>|GG-4~RD*zD;ViMRZ_h=gsWQyqyFBzy!`AVU??^>$}*w1;h%YhevhW!z6s-E8>ls+deTJQxQLD>?r$q_3q)B{tY$nFkmi-9Q{}7l2Z@PL`V<fl4ith9@)rZiuhjRx_#y$g%RR0Vyj`-)y(zm8er(6me=$HWVCApG|SLjsTaZC<H5}4JEZLD?A!i!`TL9tB9s=POxh$h(uxXn5;kGn>8FS|VvtReF)%DrgxrG38~@8d_brNk9jt@{xpju_TVKrjvn6$oR>WsY-=Iy{Sy7bO=%qhtihGUc_Fm8W`SfC1gdN%a$o!Sjee=COLVuh721bd<AT`cNHeo~Gz%+72x9vG4<@;5o8WmMLb?p|4aM6Yb2PG)}H9o356&k3})^N(ajn=Q*9TX#eH9i5#3Ri>"      # one sign, an empty box as wide as half its height: every letter gets its place, and nothing is drawn
PIECES = re.compile(r"[A-Za-z0-9]+(?:[.,/:–—-][A-Za-z0-9]+)*|.", re.S)
CMAP = b"""/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Adobe-Identity-UCS def
/CMapType 2 def
1 begincodespacerange
<0000> <FFFF>
endcodespacerange
1 beginbfrange
<0000> <FFFF> <0000>
endbfrange
endcmap
CMapName currentdict /CMap defineresource pop
end
end"""
