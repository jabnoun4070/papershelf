"""Tables as Excel files, with the picture of the original beside the numbers."""
from __future__ import annotations

import io
import re
from pathlib import Path

from .library import read_json


def number(v: str):
    """The value of a cell when it is a plain number, written the English or the French way."""
    t = v.strip().replace("\u00a0", " ").replace("−", "-").replace("–", "-")
    if re.fullmatch(r"[-+]?\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?", t):
        return float(re.sub("[ ,]", "", t))
    if re.fullmatch(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?", t, re.I) and not re.match(r"0\d", t):
        return float(t)
    if re.fullmatch(r"[-+]?\d+,\d{1,2}|[-+]?\d+,\d{4,}|[-+]?\d{1,3}(?: \d{3})+,\d+", t):
        return float(t.replace(" ", "").replace(",", "."))
    return None


def _percent(v: str):
    m = re.fullmatch(r"\s*([-+−]?\d+(?:[.,]\d+)?)\s*%\s*", v)
    return float(m[1].replace(",", ".").replace("−", "-")) / 100 if m else None


def workbook(out: Path, pid: str, d: dict) -> str:
    """Write the tables sent by the workbench, one sheet each."""
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as Picture
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from PIL import Image

    from .spells import safe
    out, tables = Path(out), d["tables"]
    if not isinstance(tables, list) or not 0 < len(tables) <= 200:
        raise ValueError("There is no table to write.")
    wb = Workbook()
    wb.remove(wb.active)
    used, line = set(), Side(style="thin", color="B7C7CB")
    for t in tables:
        name = re.sub(r"[\[\]:*?/\\']", " ", str(t.get("name") or "Table"))[:28].strip() or "Table"
        base, n = name, 2
        while name.lower() in used:
            name, n = f"{base} {n}", n + 1
        used.add(name.lower())
        ws = wb.create_sheet(name)
        ws["A1"] = str(t.get("caption") or name)[:500]
        ws["A1"].font = Font(bold=True, size=12)
        ws["A2"] = str(t.get("from") or "")[:300]
        ws["A2"].font = Font(color="4C6269")
        top, rows, head = 4, t["rows"], int(t.get("head") or 0)
        wide = max(len(r) for r in rows)
        ws.sheet_view.rightToLeft = bool(t.get("rtl"))
        for r, row in enumerate(rows):
            for c in range(wide):
                v = str(row[c]) if c < len(row) else ""
                cell = ws.cell(top + r, c + 1)
                n, p = number(v), _percent(v)
                if r >= head and p is not None:
                    cell.value, cell.number_format = p, "0" + ("." + "0" * len(re.split(r"[.,]", re.sub(r"\D*$", "", v.strip()))[1]) if re.search(r"\d[.,]\d", v) else "") + "%"
                elif r >= head and n is not None:
                    cell.value = int(n) if n == int(n) and not re.search(r"[.,]\d", v) else n
                    m = re.search(r"[.,](\d+)$", v.strip())
                    cell.number_format = "0" + ("." + "0" * len(m[1]) if m and not re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+", v.strip()) else "")
                else:
                    cell.value = v or None
                    cell.data_type = "s" if v else "n"      # a text that starts with "=" stays a text
                cell.border = Border(top=line, bottom=line, left=line, right=line)
                cell.alignment = Alignment(wrap_text=len(v) > 40, vertical="center", horizontal="center" if r < head else None)
                if r < head:
                    cell.font, cell.fill = Font(bold=True), PatternFill("solid", fgColor="DDE6E8")
        for r, c, h, w in t.get("spans") or []:
            if 0 <= r and 0 <= c and r + h <= len(rows) and c + w <= wide and h * w > 1:
                ws.merge_cells(start_row=top + r, start_column=c + 1, end_row=top + r + h - 1, end_column=c + w)
        for c in range(wide):
            size = max((len(str(row[c])) for r, row in enumerate(rows) if c < len(row) and not any(s[0] == r and s[1] == c and s[3] > 1 for s in t.get("spans") or [])), default=4)
            ws.column_dimensions[get_column_letter(c + 1)].width = min(46, max(7, size * 1.12 + 2))
        if head:
            ws.freeze_panes = ws.cell(top + head, 1)
        f = out / "papers" / pid / str(t.get("file") or "")
        if t.get("file") and re.fullmatch(r"(?:cut/)?[\w.-]+\.webp", t["file"]) and f.is_file():
            with Image.open(f) as im:           # the original beside the numbers
                im = im.convert("RGB")
                im.thumbnail((900, 1200))
                buf = io.BytesIO()
                im.save(buf, "PNG")
            buf.seek(0)
            pic = Picture(buf)
            pic.width, pic.height = im.width * .75, im.height * .75
            ws.add_image(pic, f"{get_column_letter(wide + 2)}{top}")
    meta = (read_json(out / "papers" / pid / "meta.json", {}).get("meta") or {}) if pid else {}
    folder = out / "made"
    folder.mkdir(exist_ok=True)
    stem = safe(str(d.get("name") or meta.get("title") or "Tables"), 80)
    target, n = folder / f"{stem}.xlsx", 2
    while target.exists():
        target, n = folder / f"{stem} ({n}).xlsx", n + 1
    wb.save(target)
    return target.name
