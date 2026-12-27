"""Forms that fill themselves: find the empty places of a form, know what each one asks, and write the reader's own details there.

The details are typed once by the reader (me.json, in the library folder, on this computer only). A place whose question is not known
yet is filled by hand once; the answer is remembered for the next form that asks the same.
"""
from __future__ import annotations

import datetime as dt
import io
import re
import threading
from pathlib import Path

import pikepdf
import pypdfium2 as pdfium
from pypdfium2 import raw

from . import press, vault
from .arabic import RTL, is_rtl
from .library import paper_file
from .metadata import fold

LOCK = threading.Lock()
# key: (name on the page, the questions that ask for it). The first that fits wins, so the narrow ones come first.
ASKS = {
    "birth_place": ("Place of birth", r"lieu de naissance|place of birth|birth ?place|ne\(?e?\)? a\b|مكان (?:الولاده|الازدياد)"),
    "birth_date": ("Date of birth", r"date (?:de naissance|of birth)|birth ?date|ne\(?e?\)? le\b|تاريخ (?:الولاده|الازدياد|الميلاد)"),
    "supervisor": ("Supervisor", r"directeur de these|encadrant|encadreur|supervisor|advisor|(?:المشرف|المؤطر)"),
    "father": ("Father's name", r"nom du pere|prenom du pere|father'?s? name|اسم الاب"),
    "mother": ("Mother's name", r"(?:nom|prenom).{0,14}de la mere|mother'?s? name|اسم الام"),
    "first": ("First name", r"^(?:prenoms?|first names?|given names?|forename|الاسم|الاسم الشخصي)$"),
    "last": ("Last name", r"^(?:noms?|nom de famille|last name|surname|family name|اللقب|اسم العايله|الاسم العايلي)$"),
    "name": ("Full name", r"noms? (?:et|&|/) ?prenoms?|prenoms? (?:et|&) noms?|nom complet|full name|^name$|name of (?:the )?(?:applicant|candidate|student)|je soussigne|i,? the undersigned|الاسم (?:و ?اللقب|الكامل)|اسم الطالب|اني الممضي"),
    "id": ("Identity card number", r"\bcin\b|c\.i\.n|carte d'?identite|identity card|national id|بطاقه التعريف|ب\.?ت\.?و"),
    "passport": ("Passport number", r"passeport|passport|جواز السفر"),
    "student_id": ("Student number", r"n.{0,3} d'?(?:etudiant|inscription)|numero d'?inscription|matricule|student (?:id|number)|رقم التسجيل|عدد التسجيل"),
    "nationality": ("Nationality", r"nationalite|nationality|الجنسيه"),
    "postcode": ("Postal code", r"code postal|post(?:al)? ?code|zip|الترقيم البريدي|الرمز البريدي"),
    "address": ("Address", r"adresse(?! (?:e|electronique|mail))|(?:^|postal |home )address$|domicile|demeurant|العنوان(?! الالكتروني)|عنوان السكن"),
    "email": ("Email", r"e-?mail|courriel|adresse electronique|البريد الالكتروني|العنوان الالكتروني"),
    "phone": ("Phone", r"tel(?:ephone)?\b|\bgsm\b|phone|mobile|portable|الهاتف|رقم الجوال"),
    "institution": ("Institution", r"etablissement|institution|universite|university|faculte|employeur|employer|organisme|affiliation|المؤسسه|الجامعه|الكليه"),
    "lab": ("Laboratory or department", r"laboratoire|laboratory|departement|department|service|المخبر|القسم"),
    "role": ("Function", r"fonction|grade|qualite|position|job title|occupation|profession|الصفه|الرتبه|الخطه|المهنه"),
    "bank": ("Bank account", r"\brib\b|\biban\b|compte bancaire|bank account|الحساب البنكي"),
    "city": ("City", r"^(?:ville|city|fait a|a|المدينه|في)$"),
    "today": ("Today's date", r"^(?:date|le|fait le|date de (?:la )?demande|التاريخ|في تاريخ|بتاريخ)$"),
}
ORDER = "name first last birth_date birth_place nationality id passport student_id address postcode city phone email institution lab role supervisor bank father mother".split()
SIGN = re.compile(r"signature|visa|cachet|stamp|امضاء|الامضاء|الختم")
DOTS = "._…‥·-–—⁃"


def ask_of(label: str) -> str:
    s = clean(label)
    return next((k for k, (_, pat) in ASKS.items() if re.search(pat, s)), "")


def clean(label: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[*:：()\[\]؛;,]+", " ", fold(label).lower())).strip(" .-_")


def count(path: Path, most_pages=8) -> int:
    """How many empty places a PDF seems to have; 0 when it is no form."""
    try:
        got = find(path, most_pages)
        n = len(got) if len({f["key"] for f in got if f["key"]}) >= 2 or any(f.get("name") for f in got) else 0
    except Exception:                           # a damaged file is no form
        return 0
    return n if n >= 3 else 0


def find(path: Path, most_pages=30) -> list[dict]:
    """[{page, box, label, key, name?}] with boxes from the top left, in points. `name` is set for the fields of a form made to be typed in."""
    got = _typed(path)
    return got or _drawn(path, most_pages)


def _typed(path) -> list[dict]:
    out = []
    with pikepdf.open(path) as pdf:
        form = pdf.Root.get("/AcroForm")
        if form is None or not len(form.get("/Fields", [])):
            return []
        for n, page in enumerate(pdf.pages, 1):
            x0, y0, x1, y1 = (float(v) for v in page.cropbox)
            for a in page.obj.get("/Annots", []):
                if a.get("/Subtype") != "/Widget":
                    continue
                kind, name, tip, f = None, [], "", a
                while f is not None:
                    kind = kind or f.get("/FT")
                    tip = tip or str(f.get("/TU", ""))
                    if "/T" in f:
                        name.insert(0, str(f["/T"]))
                    f = f.get("/Parent")
                if kind != "/Tx" or "/Rect" not in a or int(a.get("/Ff", 0)) & 1:
                    continue
                b = [float(v) for v in a["/Rect"]]
                b = [min(b[0], b[2]) - x0, y1 - max(b[1], b[3]), max(b[0], b[2]) - x0, y1 - min(b[1], b[3])]
                out.append({"page": n, "box": [round(v, 1) for v in b], "label": tip, "name": ".".join(name), "has": str(a.get("/V", "") or "")})
    if out:                                     # the words beside a field say more than its inner name
        lines = _lines(path, max(f["page"] for f in out))
        for f in out:
            f["label"] = f["label"] or _beside(lines.get(f["page"], []), f["box"]) or re.sub(r"[_.\d]+", " ", f["name"]).strip()
            f["key"] = ask_of(f["label"]) or ask_of(re.sub(r"[_.]+", " ", f["name"]))
    return out


def _beside(lines, box):
    x0, t, x1, b = box
    best = (1e9, "")
    for ln in lines:
        text = "".join(c[0] for c in ln).strip()
        a, c = min(g[1] for g in ln), max(g[3] for g in ln)
        top, bot = min(g[2] for g in ln), max(g[4] for g in ln)
        if not re.search(r"[^\W\d_]", text):
            continue
        if bot > t and top < b and (c <= x0 + 4 or a >= x1 - 4):
            d = x0 - c if c <= x0 + 4 else a - x1 + 5 * (not is_rtl(text))
        elif bot <= t + 2 and t - bot < 16 and a < x1 and c > x0:
            d = 20 + t - bot
        else:
            continue
        if d < best[0] and d < 160:
            best = (d, text)
    return best[1][-80:]


def _lines(path, most) -> dict:
    """{page: [[(char, x0, top, x1, bottom), …] of each line]}, in the order of the file."""
    out = {}
    with pdfium.PdfDocument(str(path)) as pdf:
        for n in range(min(len(pdf), most)):
            page = pdf[n]
            w, h = page.get_size()
            tp = page.get_textpage()
            chars = []
            for i in range(tp.count_chars()):
                u = raw.FPDFText_GetUnicode(tp, i)
                if not u or u in (10, 13, 0xFFFE):
                    continue
                x0, b, x1, t = tp.get_charbox(i, loose=True)
                chars.append((chr(u), x0, h - t, x1, h - b))
            lines = []
            for c in chars:
                mid = (c[2] + c[4]) / 2
                hit = next((ln for ln in reversed(lines[-40:]) if ln[0][2] - 1 < mid < ln[0][4] + 1 and abs((ln[0][2] + ln[0][4]) / 2 - mid) < 4), None)
                hit.append(c) if hit else lines.append([c])
            out[n + 1] = lines
    return out


def _rules(page, h):
    """Drawn lines: horizontal ones to write on, vertical ones that end a cell."""
    flat, up = [], []
    for o in page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH], max_depth=3):
        x0, b, x1, t = o.get_bounds()
        if t - b < 4 and x1 - x0 > 40:
            flat.append((x0, h - (t + b) / 2, x1))
        elif x1 - x0 < 4 and t - b > 8:
            up.append(((x0 + x1) / 2, h - t, h - b))
        elif x1 - x0 > 20 and t - b > 8:        # a box: its sides end the place as well
            up += [(x0, h - t, h - b), (x1, h - t, h - b)]
    return flat, up


def _drawn(path, most) -> list[dict]:
    out, pages = [], _lines(path, most)
    with pdfium.PdfDocument(str(path)) as pdf:
        for n, lines in pages.items():
            page = pdf[n - 1]
            w, h = page.get_size()
            flat, up = _rules(page, h)
            right = max((c[3] for ln in lines for c in ln), default=w - 50)
            for ln in lines:
                out += [{"page": n, **f} for f in _places(ln, flat, up, max(right, w - 60), w)]
    for f in out:
        f["key"] = ask_of(f["label"])
    return [f for f in out if not SIGN.search(clean(f["label"]))][:200]


def _places(ln, flat, up, right, wide):
    text = "".join(c[0] for c in ln)
    rtl = is_rtl(text)
    top, bot = min(c[2] for c in ln if c[0].strip() or len(ln) == 1), max(c[4] for c in ln)
    got, last = [], 0
    runs = [m.span() for m in re.finditer(rf"(?:[{re.escape(DOTS)}] ?){{5,}}", text)]
    for a, b in runs:                           # "Nom : ............"
        label = text[last:a]
        last = b
        if not rtl and not re.search(r"[^\W\d_]", label) and b < len(text) and re.search(r"[^\W\d_]", text[b:]) and len(runs) == 1:
            label = text[b:]
        label = re.split(r"[.;؛]\s", label.strip())[-1]
        if re.fullmatch(r"[\s-]*", label) or re.search(r"\d\s*$", label) and len(runs) == 1 and b >= len(text) - 1:
            continue                            # dots of a table of contents, or a rule under a title
        if re.fullmatch(r"\s*\d{1,3}\s*", text[b:]):
            continue
        xs = [c for c in ln[a:b] if c[0].strip()]
        got.append({"box": _box(min(c[1] for c in xs), top, max(c[3] for c in xs), bot), "label": _short(label)})
    if got:
        return got
    m = re.search(r"([^:：]{2,70})[:：]\s*$", text)
    if m and re.search(r"[^\W\d_]", m[1]):      # "Nom :" with nothing after it
        a, b = min(c[1] for c in ln if c[0].strip()), max(c[3] for c in ln if c[0].strip())
        mid = (top + bot) / 2
        on = next((r for r in flat if abs(r[1] - bot) < 6 and (r[0] >= b - 6 if not rtl else r[2] <= a + 6)), None)
        if on:
            return [{"box": _box(max(on[0], b + 3) if not rtl else on[0], top, on[2] if not rtl else min(on[2], a - 3), bot), "label": _short(m[1])}]
        if rtl:
            walls = _apart(sorted({round(x) for x, t, u in up if t - 2 < mid < u + 2 and x < a}, reverse=True))
            wall = next((x for x in walls if x < a - 20), wide - right)
            x0, x1 = wall + 4, a - 4
            if len(walls) > 1 and walls[0] - walls[1] > 50:         # the question in one cell, the answer in the next
                x0, x1 = walls[1] + 4, walls[0] - 4
        else:
            walls = _apart(sorted({round(x) for x, t, u in up if t - 2 < mid < u + 2 and x > b}))
            wall = next((x for x in walls if x > b + 20), None)
            x0, x1 = b + 4, wall - 4 if wall else min(right, b + 300)
            if len(walls) > 1 and walls[1] - walls[0] > 50:
                wall, x0, x1 = walls[1], walls[0] + 4, walls[1] - 4
            if not wall and len(m[1].split()) > 6:
                return []                       # a sentence that announces a list
        return [{"box": _box(x0, top, x1, bot), "label": _short(m[1]), "loose": not wall}] if x1 - x0 > 50 else []
    for r in flat:                              # a line drawn to write on
        if abs(r[1] - bot) < 5 and re.search(r"[^\W\d_]", text) and len(text) < 70:
            a, b = min(c[1] for c in ln), max(c[3] for c in ln)
            if (r[0] >= b - 4 and not rtl or r[2] <= a + 4 and rtl) and r[2] - r[0] < 420:
                return [{"box": _box(r[0], top, r[2], bot), "label": _short(text)}]
    return []


def _apart(xs):
    """Two lines drawn side by side are one border."""
    out = []
    for x in xs:
        if not out or abs(x - out[-1]) > 5:
            out.append(x)
    return out


def _box(*b):
    return [round(v, 1) for v in b]


def _short(s):
    s = re.sub(rf"^[\s\d.)(•*{re.escape(DOTS)}]+|[\s:：{re.escape(DOTS)}]+$", "", re.sub(r"\s+", " ", s))
    return s[-90:]


# ---------- the reader's details ----------
def me(out: Path) -> dict:
    d = vault.load(Path(out) / "me.json", {})
    return {"facts": d.get("facts") or {}, "answers": d.get("answers") or {}}


def keep(out: Path, facts: dict) -> dict:
    with LOCK:
        d = me(out)
        for k, v in facts.items():
            if k in ASKS and k != "today":
                v = " ".join(str(v).split())[:200]
                d["facts"].pop(k, None)
                if v:
                    d["facts"][k] = v
        vault.save(Path(out) / "me.json", d)
    return d


def value(d: dict, f: dict) -> str:
    facts = d["facts"]
    if f["key"] == "today":
        return dt.date.today().strftime("%d/%m/%Y")
    if f["key"] == "name" and "name" not in facts and facts.get("first"):
        return f"{facts['first']} {facts.get('last', '')}".strip()
    return facts.get(f["key"]) or d["answers"].get(clean(f["label"]), "")


def look(out: Path, pid: str) -> dict:
    """The form with every place that can be filled now."""
    p = paper_file(Path(out), pid)
    if not p:
        raise ValueError("The file of this book was not found.")
    d, places = me(out), find(p)
    with pdfium.PdfDocument(str(p)) as pdf:
        sizes = [[round(v, 1) for v in pdf[i].get_size()] for i in range(min(len(pdf), 30))]
    for f in places:
        f["value"] = f.get("has") or value(d, f)
    return {"places": places, "sizes": sizes, "facts": d["facts"], "names": {k: ASKS[k][0] for k in ORDER}}


def fill(out: Path, pid: str, places: list, target: Path) -> int:
    """Write the values on a copy. The form itself is not changed. Returns how many places were filled."""
    p = paper_file(Path(out), pid)
    if not p:
        raise ValueError("The file of this book was not found.")
    rows = []
    for f in places[:400]:
        v = " ".join(str(f.get("value") or "").split())[:400]
        if v:
            rows.append({"page": int(f["page"]), "box": [float(x) for x in f["box"]][:4], "label": str(f.get("label") or "")[:120], "key": str(f.get("key") or ""), "name": str(f.get("name") or ""), "value": v})
    if not rows:
        raise ValueError("Nothing is filled in yet.")
    with LOCK:                                  # answers typed here are known next time
        d = me(out)
        for f in rows:
            if f["key"] in ASKS:
                if f["key"] != "today" and f["key"] not in d["facts"]:
                    d["facts"][f["key"]] = f["value"]
            elif len(clean(f["label"])) > 2:
                d["answers"][clean(f["label"])] = f["value"]
        vault.save(Path(out) / "me.json", d)
    from reportlab.pdfgen import canvas
    with pikepdf.open(p) as pdf:
        for n in sorted({f["page"] for f in rows}):
            page = pdf.pages[n - 1]
            x0, y0, x1, y1 = (float(v) for v in page.cropbox)
            w, h, buf = x1 - x0, y1 - y0, io.BytesIO()
            c = canvas.Canvas(buf, (w, h))
            for f in rows:
                if f["page"] == n:
                    _write(c, f, h)
            c.save()
            with pikepdf.open(io.BytesIO(buf.getvalue())) as over:
                page.add_overlay(over.pages[0], pikepdf.Rectangle(x0, y0, x1, y1))
            if any(f["name"] for f in rows if f["page"] == n):      # the typed fields give way to the written words
                done = {f["name"] for f in rows if f["page"] == n}
                left = [a for a in page.obj.get("/Annots", []) if not (a.get("/Subtype") == "/Widget" and _name(a) in done)]
                page.obj["/Annots"] = pikepdf.Array(left)
        pdf.docinfo["/Creator"] = "Papershelf"
        pdf.save(target)
    return len(rows)


def _name(a):
    name = []
    while a is not None:
        if "/T" in a:
            name.insert(0, str(a["/T"]))
        a = a.get("/Parent")
    return ".".join(name)


def _write(c, f, h):
    x0, t, x1, b = f["box"]
    v, room = f["value"], max(20, x1 - x0 - 4)
    size = min(11.5, max(7.5, (b - t) * .72))
    lines = [v]
    if b - t > 30:                              # a large field takes several lines
        size, lines, cur = 10, [], ""
        for w in v.split():
            if press.text_width(f"{cur} {w}".strip(), size) > room and cur:
                lines.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}".strip()
        lines.append(cur)
    while size > 5.5 and max(press.text_width(x, size) for x in lines) > room:
        size -= .25
    rtl = is_rtl(v) or RTL.search(f["label"]) and not re.search(r"[A-Za-z]{3}", v)
    if not f["name"]:                           # dots under the words are covered
        c.setFillColorRGB(1, 1, 1)
        w = max(press.text_width(x, size) for x in lines)
        c.rect((x1 - w - 5) if rtl else x0 + 1, h - b + 1, min(w + 4, x1 - x0), (b - t) - 2, stroke=0, fill=1)
    y = h - (t + b) / 2 - size * .32 if len(lines) == 1 else h - t - size - 2
    for x in lines:
        press.say(c, x1 - 2 if rtl else x0 + 3, y, x, size, (.05, .2, .45), align="r" if rtl else "l")
        y -= size * 1.25


__all__ = ["ASKS", "count", "fill", "find", "keep", "look", "me"]
