"""Make the text of a printed PDF easy to select and to copy.

A browser writes a justified line word by word, even letter by letter. Some readers then lose the spaces or mix the words of
two columns. Here every line becomes one piece of text again, with its spaces; nothing moves on the page.
"""
from __future__ import annotations

from pathlib import Path

import pikepdf
from pikepdf import Array, Operator, String


def _widths(font) -> tuple[dict, float]:
    d = font.DescendantFonts[0]
    out, w, i = {}, list(d.get("/W", [])), 0
    while i < len(w):
        if isinstance(w[i + 1], Array):
            out.update({int(w[i]) + k: float(v) for k, v in enumerate(w[i + 1])})
            i += 2
        else:
            out.update({c: float(w[i + 2]) for c in range(int(w[i]), int(w[i + 1]) + 1)})
            i += 3
    return out, float(d.get("/DW", 1000))


def lines(path: Path) -> None:
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        for page in pdf.pages:
            fonts = {}
            for k, f in (page.get("/Resources") or {}).get("/Font", {}).items():
                if f.get("/Subtype") == "/Type0" and str(f.get("/Encoding")) == "/Identity-H":
                    fonts[str(k)] = _widths(f)
            page.Contents = pdf.make_stream(pikepdf.unparse_content_stream(_page(pikepdf.parse_content_stream(page), fonts)))
        for k in ("/StructTreeRoot", "/MarkInfo"):      # the pieces it named are gone
            if k in pdf.Root:
                del pdf.Root[k]
        pdf.save(path, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)


def _page(ops, fonts) -> list:
    out, run = [], None                         # run: the line that is being put together

    def close():
        nonlocal run
        if run:
            out.append(([], Operator("BT")))
            out.append((run["font"], Operator("Tf")))
            out.append((run["at"], Operator("Tm")))
            out.append(([Array(run["parts"])], Operator("TJ")))
            out.append(([], Operator("ET")))
            run = None
    wait, i, ops = [], 0, list(ops)
    while i < len(ops):
        a, o = ops[i]
        o = str(o)
        if o in ("BDC", "BMC", "EMC"):
            i += 1
            continue
        if o != "BT":
            if run:                             # a colour that is set again between two words does not end the line
                wait.append(ops[i])
                if o not in ("rg", "RG", "gs", "g", "G"):
                    close()
                    out += wait
                    wait = []
            else:
                out.append(ops[i])
            i += 1
            continue
        j = i
        while str(ops[j][1]) != "ET":
            j += 1
        block = ops[i:j + 1]
        got = _block(block, fonts)
        if not got:
            close()
            out += wait
            wait = []
            out += [x for x in block if str(x[1]) not in ("BDC", "BMC", "EMC")]
        else:
            for font, tm, x, codes in got:
                size, (wide, usual) = float(font[1]), fonts[str(font[0])]
                same = run and str(run["font"][0]) == str(font[0]) and float(run["font"][1]) == size and run["tm"][:4] == tm[:4] and abs(run["y"] - tm[5]) < .01 and not any(str(w[1]) not in ("gs",) for w in wait)
                if not same:
                    close()
                    out += wait
                    run = {"font": font, "tm": tm, "at": [*tm[:4], x, tm[5]], "y": tm[5], "x": x, "parts": []}
                wait = []
                gap = (x - run["x"]) / size * 1000
                if run["parts"] and abs(gap) > .5:
                    run["parts"].append(round(-gap, 1))
                run["parts"].append(String(codes))
                run["x"] = x + sum(wide.get(int.from_bytes(codes[k:k + 2], "big"), usual) for k in range(0, len(codes), 2)) / 1000 * size
        i = j + 1
    close()
    return out + wait


def _block(block, fonts):
    """[(font, matrix, x, codes)] of one text object, or None when it holds something else."""
    font, tm, x, y, out = None, None, 0.0, 0.0, []
    for a, o in block:
        o = str(o)
        if o == "Tf":
            font = [a[0], a[1]]
            if str(a[0]) not in fonts or float(a[1]) <= 0:
                return None
        elif o == "Tm":
            tm = [float(v) for v in a]
            if tm[1] or tm[2] or tm[0] != 1:
                return None
            x, y = tm[4], tm[5]
        elif o == "Td":
            x, y = x + float(a[0]) * tm[0], y + float(a[1]) * tm[3]
        elif o == "Tj":
            out.append((font, [*tm[:4], 0, y], x, bytes(a[0])))
        elif o == "TJ":
            wide, usual = fonts[str(font[0])]
            p = x
            for v in a[0]:
                if isinstance(v, String) or isinstance(v, (bytes, str)):
                    b = bytes(v)
                    out.append((font, [*tm[:4], 0, y], p, b))
                    p += sum(wide.get(int.from_bytes(b[k:k + 2], "big"), usual) for k in range(0, len(b), 2)) / 1000 * float(font[1])
                else:
                    p -= float(v) / 1000 * float(font[1])
        elif o in ("BT", "ET", "BDC", "BMC", "EMC"):
            continue
        else:
            return None
    return out if font and tm else None
