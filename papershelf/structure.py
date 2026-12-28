"""Turn positioned lines into paragraphs, headings, figures and tables."""
from __future__ import annotations

import re
import statistics

from .layout import Block, Line, Page, join_lines, learn_compounds, weighted_mode

CAPTION = re.compile(
    r"^(?P<kind>fig(?:ure)?s?|tab(?:le|leau)?|algorithm|algorithme)\.?\s*"
    r"(?P<num>[A-Z]{0,2}\.?\d+(?:[.\-]\d+)*|[IVX]+|[A-Z]\b)\s*(?P<sep>[:.|–—]|$|(?=[A-Z(]))", re.I)
NUMBERED = re.compile(r"^(?:\d+(?:\.\d+)*\.?|[A-Z](?:\.\d+)*\.?|[IVX]+\.)\s+[A-ZÀ-Ý]")
KNOWN = re.compile(
    r"^(?:[\dIVX.]+\s+)?(abstract|résumé|resume|introduction|related works?|background|methods?|methodology|"
    r"experiments?|results?|discussion|conclusions?|references|références|bibliographie|bibliography|"
    r"acknowledge?ments?|remerciements|appendix|annexes?|keywords|mots[- ]clés|limitations|summary|"
    r"statement of need|future work)\b.{0,40}$", re.I)
REFERENCES = re.compile(r"^(?:[\dIVX.]+\s+)?(references|références|bibliography|bibliographie|works cited|literature cited)\s*:?$", re.I)
APPENDIX = re.compile(r"^(?:(?:appendix|annexe|supplementary)\b|[A-H](?:\.\d+)*\.?\s+[A-ZÀ-Ý][a-zà-ÿ])", re.I)


def body_size(pages: list[Page]) -> float:
    return weighted_mode((a.size, len(a.text)) for p in pages for a in p.lines if len(a.text) > 30) or 10


def caption_match(line: Line):
    m = CAPTION.match(line.text)
    if not m:
        return None
    num = m["num"]
    if num.upper() != num:
        return None
    if num.isalpha() and not (m["sep"] and m["sep"] in ":.|–—"):
        return None
    if not m["sep"]:
        # No punctuation: accept only when the label stands out from the caption.
        n = len(m[0].split())
        rest = line.words[n:]
        if rest and not (line.words[0].bold and not rest[0].bold):
            return None
        if not rest and not line.words[0].bold and len(line.text) > 14:
            return None
    k = m["kind"].lower()
    kind = "table" if k.startswith("tab") else "figure" if k.startswith("fig") else "algorithm"
    return kind, num


def build_blocks(pages: list[Page]) -> float:
    base = body_size(pages)
    learn_compounds(pages)
    _mark_margins(pages)
    for pg in pages:
        ordered = _reading_order(pg)
        pg.base = base
        pg.blocks = _merge(ordered, base, [d for d in pg.drawings if d.kind == "rule"])
        for b in pg.blocks:
            b.kind = _classify(b, pg, base)
    return base


def _mark_margins(pages: list[Page]) -> None:
    """Drop running heads, footers and page numbers."""
    seen: dict = {}

    def key(a):
        return re.sub(r"\d+", "#", a.text.lower()), round(a.top / 6)
    for p in pages:
        for a in p.lines:
            if a.bottom < 0.1 * p.height or a.top > 0.9 * p.height:
                seen.setdefault(key(a), set()).add(p.number)
    need = max(2, min(4, len(pages) // 3))
    for p in pages:
        keep = []
        grid = [d for d in p.drawings if d.bottom - d.top > 4 and d.x1 - d.x0 < 2.5]        # numbers between the lines of a table are no page numbers
        for a in p.lines:
            if grid and any(d.top - 1 <= (a.top + a.bottom) / 2 <= d.bottom + 1 and d.x0 < a.x0 for d in grid) and any(d.top - 1 <= (a.top + a.bottom) / 2 <= d.bottom + 1 and d.x0 > a.x1 for d in grid):
                keep.append(a)
                continue
            edge = a.bottom < 0.1 * p.height or a.top > 0.9 * p.height
            number = re.fullmatch(r"[-– ]*\d{1,4}[-– ]*", a.text) and (a.top > 0.9 * p.height or a.bottom < 0.07 * p.height)
            if edge and (number or len(seen.get(key(a), ())) >= need):
                if a.top < p.height / 2:
                    p.head = max(p.head, a.bottom + 2)
                else:
                    p.foot = min(p.foot, a.top - 2)
                continue
            keep.append(a)
        p.lines = keep


def _reading_order(pg: Page) -> list[Line]:
    lines = sorted(pg.lines, key=lambda a: (a.top, a.x0))
    if not pg.gutter:
        return lines
    g = pg.gutter
    for a in lines:
        a.col = 0 if a.x0 < g - 4 and a.x1 > g + 4 else (1 if (a.x0 + a.x1) / 2 < g else 2)
    out, band = [], []

    def close():
        out.extend(sorted((a for a in band if a.col == 1), key=lambda a: a.top))
        out.extend(sorted((a for a in band if a.col == 2), key=lambda a: a.top))
        band.clear()
    for a in lines:
        if a.col == 0:
            close()
            out.append(a)
        else:
            band.append(a)
    close()
    return out


def _merge(lines: list[Line], base: float, rules=()) -> list[Block]:
    blocks: list[Block] = []
    for a in lines:
        target = None
        starts = caption_match(a) is not None and a.size > 0.7 * base
        for b in reversed(blocks[-14:]):
            p = b.lines[-1]
            gap = a.top - p.bottom
            if a.col != p.col or not -0.5 * a.size < gap < 0.75 * max(a.size, 6):
                continue
            if min(a.x1, b.x1) - max(a.x0, b.x0) <= 0.3 * min(a.x1 - a.x0, b.x1 - b.x0):
                continue
            if abs(a.size - b.size) > 0.12 * b.size:
                continue
            # "Table 1." can also open a line in the middle of a paragraph.
            if starts and not (len(b.text.split()) >= 4 * len(b.lines) and gap < 0.45 * a.size and p.x1 > b.x1 - 0.06 * (b.x1 - b.x0) and len(b.lines) >= 2
                               and not caption_match(b.lines[0]) and p.text[-1:] not in ".:" and not a.bold):
                continue
            caption = caption_match(b.lines[0]) is not None
            if caption and any(p.bottom - 3 <= q.top <= a.top + 3 and _overlap(q.x0, q.x1, a.x0, a.x1) > 0.5 * (a.x1 - a.x0)
                               for q in rules):
                continue
            if not caption:
                if a.bold != b.lines[0].bold and (b.bold or a.bold) and (len(b.lines) < 3 or a.bold):
                    continue
                full = p.x1 > b.x1 - 0.12 * (b.x1 - b.x0)
                if a.x0 - p.x0 > 0.7 * a.size and not full or \
                        a.x0 - b.x0 > 0.7 * a.size and len(b.lines) > 1 and a.x0 - b.x0 < 3 * a.size and not full:
                    continue
                if NUMBERED.match(a.text) and a.bold:
                    continue
            target = b
            break
        if target:
            target.lines.append(a)
            target.refresh()
        else:
            blocks.append(Block([a]))
    return blocks


def _classify(b: Block, pg: Page, base: float) -> str:
    text = b.text
    words = text.split()
    if caption_match(b.lines[0]) and b.size > 0.7 * base:
        return "caption"
    letters = sum(c.isalpha() for c in text)
    if len(b.lines) <= 3 and not _run_in(b, pg) and 1 <= len(words) <= 16 and letters >= 3 and not text.endswith((",", ";")):
        big = b.size > 1.07 * base
        if (big or b.bold and not text[0].islower() or text.isupper()) and b.size > 0.93 * base and (
                NUMBERED.match(text) or KNOWN.match(text) or (len(b.lines) <= 2 and letters > 0.7 * len(text.replace(" ", "")))):
            return "heading"
        if KNOWN.match(text) and len(words) <= 3 and b.size > 0.9 * base:
            return "heading"
    col = _column(pg, b)
    width = col[1] - col[0]
    per_line = len(words) / len(b.lines)
    prose = letters > 0.62 * max(1, len(text.replace(" ", "")))
    fill = max(a.x1 - a.x0 for a in b.lines) / max(width, 1)
    if prose and b.size > 0.8 * base:
        if len(b.lines) >= 2 and per_line >= 5 and fill > 0.6:
            return "body"
        if len(b.lines) == 1 and len(words) >= 7 and fill > 0.5:
            return "body"
    return "text"


def _run_in(b: Block, pg: Page) -> bool:
    """Bold words that open a paragraph, on a line that continues beside them."""
    if len(b.lines) > 1:
        return False
    for a in pg.lines:
        if a is b.lines[0] or a.col != b.lines[0].col or _overlap(a.top, a.bottom, b.top, b.bottom) < 0.6 * (b.bottom - b.top):
            continue
        gap = max(a.x0 - b.x1, b.x0 - a.x1)
        if 0 <= gap < 3 * b.size and sum(c.isalpha() for c in a.text) >= 3 and abs(a.size - b.size) < 1.5:
            return True
    return False


def _column(pg: Page, b) -> tuple[float, float]:
    xs = [a for a in pg.blocks if a.kind == "body"]          # leaves out notes in the margin
    if len(xs) < 2:
        xs = [a for a in pg.lines if len(a.text) > 18] or pg.lines
    lo, hi = min(a.x0 for a in xs), max(a.x1 for a in xs)
    g = pg.gutter
    if not g or (b.x0 < g - 4 and b.x1 > g + 4):
        return lo, hi
    return (lo, g - 2) if (b.x0 + b.x1) / 2 < g else (g + 2, hi)


# --------------------------------------------------------------- floats

def _overlap(a0, a1, b0, b1):
    return min(a1, b1) - max(a0, b0)


def find_floats(pages: list[Page]) -> list[dict]:
    """Locate the region that belongs to each figure and table caption."""
    first = _choose(pages, {})
    # Second pass: a figure cannot reach into a table that is already placed,
    # nor a table into a figure.
    walls: dict = {}
    for f in first:
        hits = any(t["kind"] == "table" and t["page"] == f["page"] and _overlap(t["box"][0], t["box"][2], f["box"][0], f["box"][2]) > 0
                   and _overlap(t["box"][1], t["box"][3], f["box"][1], f["box"][3]) > 0 for t in first)
        if f["score"] >= 0.5 and not (f["kind"] == "figure" and hits):
            walls.setdefault(f["page"], []).append(f)
    items = _choose(pages, walls)
    by_page = {p.number: p for p in pages}
    for f in items:
        if f["kind"] == "table":
            _snap(by_page[f["page"]], f)
            c = f["caption_box"]
            if re.fullmatch(r"\W*(?:table|tableau|tab\.?)\s*[\dA-Z.]+\W*", f["caption"].strip(), re.I) and f["box"][1] > c[3]:      # "TABLE IV", with its title on the next lines
                under = [a for a in by_page[f["page"]].lines if (c[3] - 1 < (a.top + a.bottom) / 2 or c[1] < (a.top + a.bottom) / 2 and a.x0 > c[2] - 1) and (a.top + a.bottom) / 2 < f["box"][1] and _overlap(a.x0, a.x1, f["box"][0], f["box"][2]) > 0]
                if under and sum(len(a.text) for a in under) < 400:
                    f["caption"] = f["caption"].strip().rstrip(".") + ". " + join_lines(a.text for a in sorted(under, key=lambda a: (round(a.top / 4), a.x0)))
    items += _by_lines(pages, items)
    return _dedupe(items + _over_pages(pages, items))


def long_rules(pg: Page) -> list[tuple]:
    """Horizontal lines as they are seen: pieces that touch are one line. (x0, y, x1)"""
    rows: list[list] = []
    for d in sorted((d for d in pg.drawings if d.kind == "rule"), key=lambda d: (round(d.top), d.x0)):
        y = (d.top + d.bottom) / 2
        r = next((r for r in reversed(rows[-12:]) if abs(r[1] - y) < 1.3 and d.x0 - r[2] < 3.5 and r[0] - d.x1 < 3.5), None)
        if r:
            r[0], r[2] = min(r[0], d.x0), max(r[2], d.x1)
        else:
            rows.append([d.x0, y, d.x1])
    return sorted(((a, y, b) for a, y, b in rows if b - a > 40), key=lambda r: r[1])


def _frame(pg: Page, start, rules, way, stop):
    """The lines of one table: same left and right end as the first one, with nothing foreign between them."""
    same = [r for r in rules if abs(r[0] - start[0]) < 4 and abs(r[2] - start[2]) < 4]
    got = [start]
    for r in sorted((r for r in same if (r[1] - start[1]) * way > 1.5), key=lambda r: r[1] * way):
        lo, hi = sorted((got[-1][1], r[1]))
        foreign = [b for b in pg.blocks if b.kind in ("caption", "body", "heading") and lo - 1 < (b.top + b.bottom) / 2 < hi + 1 and _overlap(b.x0, b.x1, start[0], start[2]) > .5 * (b.x1 - b.x0)]
        # A wide cell can look like a paragraph; a caption never belongs inside.
        if any(b.kind == "caption" for b in foreign) or hi - lo > stop or any(b.kind == "heading" and KNOWN.match(b.text) and not any(a.x0 > b.x1 and _overlap(a.top, a.bottom, b.top, b.bottom) > 1 and a.x0 < start[2] for a in pg.lines) for b in foreign):
            break
        if hi - lo > 90 and sum(len(b.lines) for b in foreign if b.kind == "body" and b.x0 < start[0] + 8 and b.x1 > start[2] - 25) > 3:
            break
        got.append(r)
    return got


def _snap(pg: Page, f: dict) -> None:
    """Let the lines of a table decide where it begins and ends."""
    x0, t, x1, b = f["box"]
    cap = f["caption_box"]
    way = 1 if (t + b) / 2 > (cap[1] + cap[3]) / 2 else -1
    rules = long_rules(pg)
    near = [r for r in rules if t - 8 <= r[1] <= b + 8 and _overlap(r[0], r[2], x0, x1) > .5 * min(r[2] - r[0], x1 - x0)]
    if not near:
        return
    wide = max(r[2] - r[0] for r in near)
    near = [r for r in near if r[2] - r[0] > .8 * wide]
    first = min(near, key=lambda r: r[1] * way)
    got = _frame(pg, first, rules, way, .75 * pg.height)
    if len(got) < 2:
        return
    top, bottom = min(r[1] for r in got), max(r[1] for r in got)
    if bottom - top < 10 or bottom - top < .5 * (b - t) and len(got) < 3:
        return
    nx0, nx1 = min(r[0] for r in got), max(r[2] for r in got)
    lines = [a for a in pg.lines if _overlap(a.x0, a.x1, nx0 - 4, nx1 + 4) > .6 * (a.x1 - a.x0)]
    beside = [a for a in lines if top < (a.top + a.bottom) / 2 < bottom]
    for a in beside:                            # words may stand a little outside the lines
        nx0, nx1 = min(nx0, a.x0) if a.x0 > nx0 - 14 else nx0, max(nx1, a.x1) if a.x1 < nx1 + 14 else nx1
    size = statistics.median(a.size for a in beside) if beside else 8
    own = lambda a: not (cap[1] - 2 < (a.top + a.bottom) / 2 < cap[3] + 2)
    chain = cap[3]                              # lines that follow the caption at once are still the caption
    for a in sorted((a for a in lines if way > 0 and a.top >= cap[3] - 2 and a.bottom <= top + 2), key=lambda a: a.top):
        if a.top - chain < .55 * a.size:
            chain = max(chain, a.bottom)
    if way > 0:
        above = [a for a in lines if own(a) and a.top >= chain - 1 and (a.top + a.bottom) / 2 < top and top - a.bottom < 1.4 * size and a.size < 1.25 * size]
        if above and (len(above) > 1 or min(a.top for a in above) >= t - 2):
            top = min(a.top for a in above)
    while True:                                 # rows after the last line, when a table has no closing one
        row = [a for a in lines if own(a) and 0 < a.top - bottom + 2 < .7 * size and a.bottom > bottom + 2]
        if len(row) < 2 or len(got) > 3 or b < max(a.bottom for a in row) - 3:
            break
        bottom = max(a.bottom for a in row)

    def clean(x0, y0, x1, y1):
        """Nothing here belongs to the text around the table."""
        return not any(q.kind in ("caption", "body", "heading") and x0 < (q.x0 + q.x1) / 2 < x1 and y0 < (q.top + q.bottom) / 2 < y1 for q in pg.blocks)
    more = [r for r in rules if bottom + 4 < r[1] <= b + 2 and _overlap(r[0], r[2], nx0, nx1) > .7 * min(r[2] - r[0], nx1 - nx0)]
    if more and clean(x0, bottom + 1, x1, b):   # a second half with lines of its own
        bottom = max(bottom, b)
        nx0, nx1 = min(nx0, *(r[0] for r in more)), max(nx1, *(r[2] for r in more))
    f["box"] = (round(nx0, 1), round(top, 1), round(nx1, 1), round(bottom, 1))
    f["limits"] = (nx0 - 2, top - (.8 if abs(top - min(r[1] for r in got)) < .5 else 2), nx1 + 2, bottom + (.8 if abs(bottom - max(r[1] for r in got)) < .5 else 2))
    f["ruled"] = len(got)


def _by_lines(pages, items) -> list[dict]:
    """Table captions still without a table: take the lines that start right beside the caption."""
    have, out = {(f["kind"], f["num"]) for f in items}, []
    for pg in pages:
        rules = None
        for b in pg.blocks:
            hit = b.kind == "caption" and caption_match(b.lines[0])
            if not hit or hit[0] != "table" or hit in have:
                continue
            rules = long_rules(pg) if rules is None else rules
            taken = [f for f in items + out if f["page"] == pg.number]
            for way in (1, -1):
                edge = b.bottom if way > 0 else b.top
                near = [r for r in rules if -3 < (r[1] - edge) * way < 26 and _overlap(r[0], r[2], b.x0, b.x1) > .4 * min(r[2] - r[0], b.x1 - b.x0)]
                if not near:
                    continue
                first = min(near, key=lambda r: abs(r[1] - edge))
                got = _frame(pg, first, rules, way, .75 * pg.height)
                top, bottom = min(r[1] for r in got), max(r[1] for r in got)
                if len(got) < 2 or bottom - top < 14 or any(_overlap(f["box"][1], f["box"][3], top, bottom) > 4 and _overlap(f["box"][0], f["box"][2], first[0], first[2]) > 4 for f in taken):
                    continue
                x0, x1 = first[0], first[2]
                out.append({"page": pg.number, "kind": "table", "num": hit[1], "caption": b.text, "box": (x0, top, x1, bottom), "caption_box": (b.x0, b.top, b.x1, b.bottom), "score": .8, "limits": (x0 - 2, top - 2, x1 + 2, bottom + 2)})
                have.add(hit)
                break
    return out


def _over_pages(pages, items) -> list[dict]:
    """A table that goes on at the top of the next page, or starts there because its caption stands at the foot of the page."""
    have, out = {(f["kind"], f["num"]) for f in items}, []

    def first_there(after, x0=None, x1=None):
        rules = long_rules(after)
        first = next((r for r in rules if r[1] < .25 * after.height and r[2] - r[0] > .2 * after.width), None)
        if not first or x0 is not None and (abs(first[0] - x0) > 3 or abs(first[2] - x1) > 3):
            return None
        if any(a.bottom < first[1] + 2 and a.top > .06 * after.height and len(a.text) > 6 for a in after.lines):
            return None                         # something is printed before it, a caption for example
        if any(f["page"] == after.number and f["kind"] == "table" and f["box"][1] - 5 < first[1] < f["box"][3] + 5 for f in items + out):
            return None
        got = _frame(after, first, rules, 1, .8 * after.height)
        return (first[0], got[0][1], first[2], got[-1][1]) if len(got) > 1 and got[-1][1] - got[0][1] > 9 else None

    for pg, after in zip(pages, pages[1:]):
        last = max((f for f in items if f["page"] == pg.number and f["kind"] == "table"), key=lambda f: f["box"][3], default=None)
        if last and not any(a.top > last["box"][3] + 2 and a.bottom < .94 * pg.height and _overlap(a.x0, a.x1, last["box"][0], last["box"][2]) > 0 for a in pg.lines):
            hit = first_there(after, last["box"][0], last["box"][2])
            if hit:
                last["more"] = {"page": after.number, "box": hit}
                continue
        for b in pg.blocks:
            hit = b.kind == "caption" and caption_match(b.lines[0])
            if not hit or hit[0] != "table" or hit in have or any(q.top > b.bottom and q.kind in ("body", "caption") and _overlap(q.x0, q.x1, b.x0, b.x1) > 0 for q in pg.blocks):
                continue
            box = first_there(after)
            if box:
                out.append({"page": after.number, "kind": "table", "num": hit[1], "caption": b.text, "box": box, "caption_box": (0, 0, 0, 0), "score": .9, "limits": (box[0] - 2, box[1] - 2, box[2] + 2, box[3] + 2)})
                have.add(hit)
    return out



def _choose(pages, walls):
    items = []
    for pg in pages:
        for b in pg.blocks:
            if b.kind != "caption":
                continue
            kind, num = caption_match(b.lines[0])
            if kind == "algorithm":
                continue
            w = [f["box"] for f in walls.get(pg.number, []) if f["kind"] != kind]
            up, down = _candidate(pg, b, -1, kind, w), _candidate(pg, b, +1, kind, w)
            items.append({"page": pg, "block": b, "kind": kind, "num": num, "up": up, "down": down})
    # Papers are consistent: captions sit above all tables, or below them.
    prefer = {}
    for kind in ("figure", "table"):
        votes = 0
        for it in items:
            if it["kind"] == kind:
                su, sd = (it["up"] or {}).get("score", 0), (it["down"] or {}).get("score", 0)
                votes += (su > 1.5 * sd) - (sd > 1.5 * su)
        prefer[kind] = "up" if votes > 0 or (votes == 0 and kind == "figure") else "down"
    best: dict = {}
    for it in items:
        u, d = it["up"], it["down"]
        a, b = (u, d) if prefer[it["kind"]] == "up" else (d, u)
        c = a if a and (not b or a["score"] * 2.2 >= b["score"]) else b
        if not c or c["score"] < 0.15:
            continue
        cap = it["block"]
        f = {"page": it["page"].number, "kind": it["kind"], "num": it["num"], "caption": cap.text,
             "box": c["box"], "caption_box": cap.box, "score": c["score"], "limits": c["limits"]}
        key = (f["kind"], f["num"])
        if key not in best or f["score"] > best[key]["score"]:
            best[key] = f
    return _dedupe(list(best.values()))


def _dedupe(items):
    keep = []
    for it in sorted(items, key=lambda i: -i["score"]):
        clash = False
        for k in keep:
            if k["page"] == it["page"]:
                w = _overlap(k["box"][0], k["box"][2], it["box"][0], it["box"][2])
                h = _overlap(k["box"][1], k["box"][3], it["box"][1], it["box"][3])
                area = (it["box"][2] - it["box"][0]) * (it["box"][3] - it["box"][1])
                if w > 0 and h > 0 and w * h > 0.5 * area:
                    clash = True
        if not clash:
            keep.append(it)
    keep.sort(key=lambda i: (i["page"], i["box"][1], i["box"][0]))
    return keep


def _limits(pg: Page, cap: Block, kind="figure") -> tuple[float, float]:
    """Horizontal range a float may use, given its caption."""
    lo, hi = _column(pg, cap)
    mid = (cap.x0 + cap.x1) / 2
    if pg.gutter and not (cap.x0 < pg.gutter - 4 and cap.x1 > pg.gutter + 4):
        return lo - 6, hi + 6 if hi > pg.gutter + 10 else pg.gutter
    # A sheet or a slide with little text says nothing about the width of its columns: a short caption may stand under a wide drawing.
    if kind == "figure" and hi - lo < 0.6 * pg.width and sum(len(a.text) > 18 for b in pg.blocks if b.kind != "caption" for a in b.lines) < 8:
        lo, hi = min(lo, 0.05 * pg.width), max(hi, 0.95 * pg.width)
    # Something printed beside the caption: the float only has its own side.
    for b in pg.blocks:
        if b is cap or b.kind not in ("caption", "body"):
            continue
        near = -60 if b.kind == "caption" else 4
        if _overlap(b.top, b.bottom, cap.top, cap.bottom) < near:
            continue
        if b.x0 >= cap.x1 - 2:
            hi = min(hi, (b.x0 + cap.x1) / 2 if b.kind == "caption" else b.x0 - 3)
        elif b.x1 <= cap.x0 + 2:
            lo = max(lo, (b.x1 + cap.x0) / 2 if b.kind == "caption" else b.x1 + 3)
    # Objects may stick out of the text width.
    for d in pg.drawings:
        if d.kind in (("image", "form", "rule") if kind == "table" else ("image", "form")) and d.x0 < mid < d.x1 and lo <= mid <= hi:
            if d.x0 < lo and lo == _column(pg, cap)[0]:
                lo = d.x0
            if d.x1 > hi and hi == _column(pg, cap)[1]:
                hi = d.x1
    return lo - 6, hi + 6


def _candidate(pg: Page, cap: Block, way: int, kind: str, walls=()):
    found = _open_region(pg, cap, way, kind, walls)
    if not found or found["score"] < 0.3:
        found = _ruled_region(pg, cap, way) or found
    return found


def _ruled_region(pg: Page, cap: Block, way: int):
    """Text set between horizontal rules, such as an example or a questionnaire."""
    rules = sorted((d for d in pg.drawings if d.kind == "rule" and d.x1 - d.x0 > 0.25 * pg.width),
                   key=lambda d: -d.top if way < 0 else d.top)
    rules = [d for d in rules if (d.top <= cap.top + 2 if way < 0 else d.top >= cap.bottom - 2)]
    if not rules or abs(rules[0].top - (cap.top if way < 0 else cap.bottom)) > 22:
        return None
    a = rules[0]
    others = [b.top for b in pg.blocks if b.kind == "caption" and b is not cap and _overlap(b.x0, b.x1, a.x0, a.x1) > 0]
    far = a.top
    for d in rules[1:]:
        if abs(d.x0 - a.x0) > 3 or abs(d.x1 - a.x1) > 3 or any(min(far, d.top) < y < max(far, d.top) for y in others):
            break
        far = d.top
    if abs(far - a.top) < 20:
        return None
    top, bottom = min(far, a.top) - 1, max(far, a.top) + 1.5
    return {"box": (a.x0, top, a.x1, bottom), "score": 0.8, "limits": (a.x0 - 1, top, a.x1 + 1, bottom)}


def _chart_title(pg: Page, b: Block) -> bool:
    """One line in the middle over the frame of a chart, close to it. A heading of the text stands at the edge of its column."""
    if len(b.lines) != 1 or NUMBERED.match(b.text) or KNOWN.match(b.text) or b.x0 - _column(pg, b)[0] < 3 * b.size:
        return False
    mid = (b.x0 + b.x1) / 2
    wide = [d for d in pg.drawings if -2 < d.top - b.bottom < b.size and d.x1 - d.x0 > 1.2 * (b.x1 - b.x0)]
    return any(abs((d.x0 + d.x1) / 2 - mid) < 0.04 * (d.x1 - d.x0) for d in wide)


def _open_region(pg: Page, cap: Block, way: int, kind: str, walls=()):
    x0, x1 = _limits(pg, cap, kind)
    if way < 0:
        lo, hi = max(0.035 * pg.height, pg.head), cap.top - 0.5
    else:
        lo, hi = cap.bottom + 0.5, min(0.965 * pg.height, pg.foot)
    art = [d for d in pg.drawings if d.kind in ("image", "form")]
    for b in pg.blocks:
        if b is cap or b.kind not in ("body", "heading", "caption"):
            continue
        if _overlap(b.x0, b.x1, x0, x1) < 0.15 * min(b.x1 - b.x0, x1 - x0):
            continue
        # Text printed inside a picture is part of the picture.
        col = _column(pg, b)
        plain = b.kind == "body" and len(b.lines) > 1 and abs(b.size - pg.base) < 0.03 * pg.base and b.x1 - b.x0 > 0.93 * (col[1] - col[0])
        if b.kind != "caption" and not KNOWN.match(b.text) and not plain and any(d.x0 - 2 <= b.x0 and d.x1 + 2 >= b.x1 and d.top - 2 <= b.top and
                                       d.bottom + 2 >= b.bottom for d in art):
            continue
        if b.kind == "heading" and _inside_ruled(pg, b):
            continue
        if kind == "figure" and b.kind == "heading" and _chart_title(pg, b):
            continue
        mid = (b.top + b.bottom) / 2
        if way < 0 and mid < cap.top:
            lo = max(lo, b.bottom)
        elif way > 0 and mid > cap.bottom:
            hi = min(hi, b.top)
    if pg.number == 1:
        head = next((b for b in pg.blocks if b.kind == "heading" and re.match(r"abstract|résumé|summary", b.text, re.I)), None)
        if head and way < 0:
            above = [b.bottom for b in pg.blocks if b.bottom <= head.top + 4 and b.size > 0.9 * cap.size
                     and _overlap(b.x0, b.x1, x0, x1) > 0 and b.bottom < cap.top]
            lo = max([lo, *above])
    for w in walls:
        if _overlap(w[0], w[2], x0, x1) < 0.15 * min(w[2] - w[0], x1 - x0):
            continue
        # Beside the caption: give up that side. Above or below: stop there.
        if w[0] > cap.x1 - 2 and w[1] < cap.bottom + 40 and w[3] > cap.top - 40:
            x1 = min(x1, w[0] - 2)
        elif w[2] < cap.x0 + 2 and w[1] < cap.bottom + 40 and w[3] > cap.top - 40:
            x0 = max(x0, w[2] + 2)
        elif way < 0 and w[3] <= cap.top + 6:
            lo = max(lo, w[3])
        elif way > 0 and w[1] >= cap.bottom - 6:
            hi = min(hi, w[1])
    if hi - lo < 8 or x1 - x0 < 25:
        return None
    inside = []
    for d in pg.drawings:
        cy = (d.top + d.bottom) / 2
        seen = _overlap(d.top, d.bottom, lo - 3, hi + 3) / max(d.bottom - d.top, 1)
        # Embedded drawings often declare a box larger than what they show.
        covers = d.kind == "form" and hi - lo > 40 and _overlap(d.top, d.bottom, lo, hi) > 0.9 * (hi - lo)
        if (covers or seen > 0.55 and lo - 2 <= cy <= hi + 2) and _overlap(d.x0, d.x1, x0, x1) > 0.6 * max(d.x1 - d.x0, 0.1):
            inside.append((d.kind, max(d.x0, x0 - 4), max(d.top, lo - 3), min(d.x1, x1 + 4), min(d.bottom, hi + 3)))
    for b in pg.blocks:
        if b is cap:
            continue
        for a in b.lines:
            cy = (a.top + a.bottom) / 2
            if lo <= cy <= hi and _overlap(a.x0, a.x1, x0, x1) > 0.6 * (a.x1 - a.x0):
                inside.append(("line", a.x0, a.top, a.x1, a.bottom))
    if not inside:
        return None
    rules = sorted(i[2] for i in inside if i[0] == "rule" and i[3] - i[1] > 0.3 * (x1 - x0))
    # Walk away from the caption and stop at a large empty band.
    inside.sort(key=lambda i: -i[4] if way < 0 else i[2])
    edge = cap.top if way < 0 else cap.bottom
    limit = 48 if kind == "figure" else 34
    used = []
    for it in inside:
        gap = edge - it[4] if way < 0 else it[2] - edge
        if gap > limit:
            break
        used.append(it)
        edge = min(edge, it[2]) if way < 0 else max(edge, it[4])
    if not used:
        return None
    if kind == "table" and len(rules) >= 2:
        r = [y for y in rules if min(i[2] for i in used) - 3 <= y <= max(i[4] for i in used) + 3]
        if len(r) >= 2 and r[-1] - r[0] > 12:
            cut = [i for i in used if r[0] - 14 <= (i[2] + i[4]) / 2 <= r[-1] + 3]
            if cut:
                # Some tables have no closing rule: keep rows that follow directly.
                bottom = max(i[4] for i in cut)
                for i in sorted((i for i in used if i[0] == "line" and i[2] > bottom - 3), key=lambda i: i[2]):
                    row = [k for k in used if k[0] == "line" and abs(k[2] - i[2]) < 4]
                    if i[2] - bottom > 6 or len(row) < 2 and i[3] - i[1] > 0.4 * (x1 - x0):
                        break
                    cut.append(i)
                    bottom = max(bottom, i[4])
                used = cut
    bx = (min(i[1] for i in used), min(i[2] for i in used), max(i[3] for i in used), max(i[4] for i in used))
    if kind == "figure":                        # the name of an axis, written upwards beside it
        for t in pg.tilted:
            if t[3] - t[1] < 1.1 * (bx[3] - bx[1]) and _overlap(t[1], t[3], bx[1], bx[3]) > 0.8 * (t[3] - t[1]) and max(bx[0] - t[2], t[0] - bx[2]) < 14 and 0 < t[0] and t[2] < pg.width:
                bx = (min(bx[0], t[0]), min(bx[1], t[1]), max(bx[2], t[2]), max(bx[3], t[3]))
    w, h = bx[2] - bx[0], bx[3] - bx[1]
    if w < 25 or h < (24 if kind == "figure" else 12):
        return None
    art_area = sum(max(0, i[3] - i[1]) * max(0, i[4] - i[2]) for i in used if i[0] in ("image", "form", "path"))
    n_lines = sum(i[0] == "line" for i in used)
    if kind == "figure":
        score = min(1, art_area / (w * h)) + 0.02 * min(n_lines, 20) + 0.1 * min(sum(i[0] == "path" for i in used), 10) / 10
        if not art_area and n_lines < 4:
            score = 0.05
    else:
        nr = sum(1 for i in used if i[0] == "rule" and i[3] - i[1] > 0.3 * w)
        score = 0.35 * min(nr, 4) + 0.04 * min(n_lines, 20)
        if any(i[0] == "image" for i in used):
            score += 0.4
    dist = (cap.top - bx[3]) if way < 0 else (bx[1] - cap.bottom)
    score /= 1 + max(0, dist - 12) / 30
    return {"box": tuple(round(v, 1) for v in bx), "score": round(score, 3),
            "limits": (x0, lo, x1, hi)}


def _inside_ruled(pg: Page, b: Block) -> bool:
    """Bold header cells between two horizontal rules are not headings."""
    above = any(d.kind == "rule" and 0 <= b.top - d.top < 30 and _overlap(d.x0, d.x1, b.x0, b.x1) > 0.9 * (b.x1 - b.x0)
                and d.x1 - d.x0 > 60 for d in pg.drawings)
    below = any(d.kind == "rule" and -2 <= d.top - b.bottom < 30 and _overlap(d.x0, d.x1, b.x0, b.x1) > 0.9 * (b.x1 - b.x0)
                and d.x1 - d.x0 > 60 for d in pg.drawings)
    return above and below


# ---------------------------------------------------------- table cells

def table_grid(pg: Page, box) -> tuple[list[list[str]], float]:
    """Read the cells of a table. Returns (rows, confidence from 0 to 1)."""
    x0, t, x1, b = box
    words = [w for a in pg.lines for w in a.words
             if t - 1 <= (w.top + w.bottom) / 2 <= b + 1 and x0 - 3 <= (w.x0 + w.x1) / 2 <= x1 + 3]
    if len(words) < 4:
        return [], 0
    size = statistics.median(w.size for w in words)
    rows: list[list] = []
    for w in sorted(words, key=lambda a: (a.top + a.bottom) / 2):
        mid = (w.top + w.bottom) / 2
        if rows and mid - statistics.mean((a.top + a.bottom) / 2 for a in rows[-1]) < 0.55 * size:
            rows[-1].append(w)
        else:
            rows.append([w])
    n = len(rows)
    if n < 2:
        return [], 0
    # A column gap is a vertical strip that few rows cross.
    step = 1.0
    cols = int((x1 - x0) / step) + 2
    cross = [0] * cols
    for row in rows:
        row.sort(key=lambda a: a.x0)
        spans: list[list[float]] = []
        for w in row:
            if spans and w.x0 - spans[-1][1] < 0.42 * size:
                spans[-1][1] = max(w.x1, spans[-1][1])
            else:
                spans.append([w.x0, w.x1])
        for s in spans:
            for i in range(max(0, int((s[0] - x0) / step)), min(cols, int((s[1] - x0) / step) + 1)):
                cross[i] += 1
    allow = max(0, int(0.18 * n))
    cuts, i = [], 0
    while i < cols:
        if cross[i] <= allow:
            j = i
            while j + 1 < cols and cross[j + 1] <= allow:
                j += 1
            low = min(cross[i:j + 1])
            best = [k for k in range(i, j + 1) if cross[k] == low]
            if i > 0 and j < cols - 1 and j - i + 1 >= 3:
                cuts.append(x0 + step * best[len(best) // 2])
            i = j + 1
        else:
            i += 1
    if not cuts:
        return [], 0
    grid = []
    for row in rows:
        cells = [[] for _ in range(len(cuts) + 1)]
        for w in row:
            cells[sum((w.x0 + w.x1) / 2 > c for c in cuts)].append(w.text)
        grid.append([" ".join(c) for c in cells])
    keep = [j for j in range(len(grid[0])) if any(r[j] for r in grid)]
    grid = [[r[j] for j in keep] for r in grid]
    if len(keep) < 2:
        return [], 0
    filled = sum(bool(c) for r in grid for c in r) / (len(grid) * len(keep))
    split = sum(cross[int((c - x0) / step)] for c in cuts) / (len(cuts) * n)
    return grid, round(max(0, min(1, filled * (1 - 2 * split))), 2)
