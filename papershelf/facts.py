"""Facts found in the files, each with the page it comes from: dates, amounts, contacts, duties, steps, places and missing files."""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path

from .metadata import fold

FACTS = 13                                      # raise it to have every file looked at again
MONTHS = {m: i for i, names in enumerate((("january", "janvier", "jan", "janv"), ("february", "fevrier", "feb", "fevr", "fev"), ("march", "mars", "mar"), ("april", "avril", "apr", "avr"),
          ("may", "mai"), ("june", "juin", "jun"), ("july", "juillet", "jul", "juil"), ("august", "aout", "aug"), ("september", "septembre", "sep", "sept"), ("october", "octobre", "oct"),
          ("november", "novembre", "nov"), ("december", "decembre", "dec")), 1) for m in names}
MONTHS |= {fold(m): i for i, names in enumerate((("جانفي", "يناير", "كانون الثاني"), ("فيفري", "فبراير", "شباط"), ("مارس", "آذار"), ("أفريل", "أبريل", "إبريل", "نيسان"), ("ماي", "مايو", "أيار"), ("جوان", "يونيو", "حزيران"),
          ("جويلية", "يوليو", "تموز"), ("أوت", "أغسطس", "آب"), ("سبتمبر", "أيلول"), ("أكتوبر", "تشرين الأول"), ("نوفمبر", "تشرين الثاني"), ("ديسمبر", "كانون الأول")), 1) for m in names}
_M = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE = re.compile(rf"(?<![\d/.-])(?:(20\d\d|19\d\d)[-/](\d\d)[-/](\d\d)|(\d{{1,2}})[/.](\d{{1,2}})[/.](20\d\d|19\d\d)|(\d{{1,2}})(?:er|st|nd|rd|th)?\.? (?:of )?({_M})\.?,? (20\d\d|19\d\d)|({_M})\.? (\d{{1,2}})(?:st|nd|rd|th)?,? (20\d\d|19\d\d))(?![\d/])")
ENDS = re.compile(r"(expir|valable jusqu|valid (?:until|till|thru)|validite|date limite|deadline|au plus tard|avant le|no later than|due (?:date|by|on)|echeance|a rendre|submission|a payer avant|renew|se termine|prend fin|until|jusqu.au|check-?out|depart|payment due|\bdue\W*$|\bby\W*$|d.ici (?:le|au)\W*$|rendez.?vous|\bappointment|next (?:meeting|session|appointment|visit)|prochaine? (?:reunion|seance|rencontre|visite)|a rendre|موعد|اخر اجل|اجل اقصاه|قبل يوم|صالح الي|الي غايه|انتهاء|تنتهي)", re.I)
BORN = re.compile(r"(\bnee?\b|born|naissance|birth|المولود|مولود|تاريخ الولاده)", re.I)
SIGN = {"€": "EUR", "eur": "EUR", "euro": "EUR", "euros": "EUR", "$": "USD", "usd": "USD", "£": "GBP", "gbp": "GBP", "tnd": "TND", "dt": "TND", "dinar": "TND", "dinars": "TND", "mad": "MAD", "chf": "CHF", "د.ت": "TND", "دت": "TND", "دينار": "TND", "دينارا": "TND", "دنانير": "TND", "د.ل": "LYD", "د.م": "MAD", "د.ج": "DZD"}
_N = r"\d{1,3}(?:[ \u00a0\u202f.,]\d{3})+(?:[.,]\d{1,3})?|\d+(?:[.,]\d{1,3})?"
MONEY = re.compile(rf"(?<![\w.,])(?:(€|\$|£|EUR|USD|TND|GBP|CHF)\s?({_N})(?![\d])|({_N})\s?(€|\$|£|EUR|euros?|USD|TND|DT|dinars?|MAD|CHF|GBP|د\.ت|د\.ل|د\.م|د\.ج|دينارا?|دنانير)(?![\w]))", re.I)
MEET = re.compile(r"(?:aura lieu|auront lieu|se tiendra|will (?:be held|take place)|takes place|invit|convi(?:e|er|es)\b|request the pleasure|wedding|mariage|webinar|webinaire|soutenance|ceremon|conference|check-?in|return date|date de retour|valable du|a retourner|reservation|booking|rendez.?vous|appointment|embarquement|boarding|vol n|flight|concert|دعوه|اجتماع|حفل|موعد|حجز|سيقام|ينعقد|يشرفنا)", re.I)
TOTAL = re.compile(r"(total|net a payer|amount (?:paid|due)|montant (?:du|paye|total|ttc)|a payer|ttc|paid|paye|المجموع|المبلغ الجملي|الجمله|الجملي|الصافي للدفع|الاجمالي)", re.I)
MAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<![\w.])(?:\+\d{1,3}[ .-]?)?(?:\(?\d{1,4}\)?[ .-]){2,5}\d{2,4}(?![\w])")
DUTY = re.compile(r"\b(must|shall|is required to|are required to|undertakes? to|doit|doivent|devra|devront|s.engagent? a|est tenue? de|sont tenus de|il est interdit|obligatoire)\b|(?<![\u0621-\u064a])(?:يجب|يتعين|يلتزم|تلتزم|يمنع|لا يسمح|لا يمكن|المرجو|يدعي|وجوب)(?![\u0621-\u064a])", re.I)
STEP = re.compile(r"^\s*(?:(?:step|etape|étape)\s+(\d{1,2})|(\d{1,2})\s?[.)])\s*[:.\-–]?\s+(\S.{8,})", re.I)
CODE = re.compile(r"(?:re[cç]u|receipt|facture|invoice|r[eé]servation|confirmation|r[eé]f(?:[eé]rence|\.)?|dossier|contrat|contract|commande|order|booking|فاتورة|وصل|عقد|منشور|ملف|طلبية)(?![\w])[^A-Z0-9]{0,18}(?:n[°o]\.?|no\.?|num[eé]ro|number|id|code|رقم|عدد)?[^A-Z0-9]{0,6}((?=[A-Z0-9/-]*\d)[A-Z0-9][A-Z0-9/-]{5,24})", re.I)
FILE = re.compile(r"(?<![\w/\\.@-])([\w\u00c0-\u024f][\w\u00c0-\u024f ()-]{0,60}?\.(?:pdf|docx?|xlsx?|pptx?|csv|tsv|json|ipynb|zip|rar|7z|bib|parquet|npz|npy|db|sqlite))(?![\w])", re.I)
PAPERS = ("Research paper", "Book")
_places = None


def places() -> dict:
    global _places
    if _places is None:
        _places = json.loads((Path(__file__).parent / "places.json").read_text(encoding="utf-8"))
    return _places


def amount(text: str, money: str) -> float | None:
    """1 250,00 or 1,250.00 or 125,500 (dinars have three decimals)."""
    t = re.sub(r"[ \u00a0\u202f]", "", text)
    if money == "TND" and re.fullmatch(r"\d+(?:[.,]\d{3})*[.,]\d{3}", t):
        m = re.match(r"(.*)[.,](\d{3})$", t)
        t = re.sub(r"[.,]", "", m[1]) + "." + m[2]
    elif re.search(r"[.,]\d{1,2}$", t):
        m = re.match(r"(.*)[.,](\d{1,2})$", t)
        t = re.sub(r"[.,]", "", m[1]) + "." + m[2]
    else:
        t = re.sub(r"[.,]", "", t)
    try:
        return round(float(t), 3)
    except ValueError:
        return None


def day(m) -> str | None:
    g = m.groups()
    try:
        if g[0]:
            d = date(int(g[0]), int(g[1]), int(g[2]))
        elif g[3]:
            a, b = int(g[3]), int(g[4])
            d = date(int(g[5]), b, a) if b <= 12 else date(int(g[5]), a, b)
        elif g[6]:
            d = date(int(g[8]), MONTHS[fold(g[7])], int(g[6]))
        else:
            d = date(int(g[11]), MONTHS[fold(g[9])], int(g[10]))
        return d.isoformat()
    except (ValueError, KeyError):
        return None


def _around(t, a, b, most=150):
    s = max(0, a - most // 2)
    e = min(len(t), b + most // 2)
    if s:
        s = t.find(" ", s) + 1
    if e < len(t):
        e = max(t.rfind(" ", b, e), b)
    return ("… " if s else "") + t[s:e].strip() + (" …" if e < len(t) else "")


def look(meta: dict, passages: list, raw: list = ()) -> dict:
    """Everything worth noting in one file. raw: the whole text of each page, for receipts whose amounts stand alone."""
    out = {"dates": [], "money": [], "people": [], "duties": [], "steps": [], "places": {}, "files": [], "codes": []}
    if meta.get("private"):
        return out
    kind, seen = meta["kind"], set()
    whole = " ".join(x[4] for t in passages for x in t["l"]) if len(passages) < 40 else ""
    meets = kind in ("Administrative", "Document", "Email") and len(whole) < 6000 and bool(MEET.search(fold(whole)))      # a short paper about something one goes to: its coming days count
    now = date.fromtimestamp(meta["changed"]).isoformat() if meta.get("changed") else today()
    loose = kind not in PAPERS and not (kind in ("Data", "Code") or meta.get("what", "").startswith("Jupyter"))
    known = places()

    def add(where, key, row):
        if (where, key) not in seen:
            seen.add((where, key))
            out[where].append(row)
    extra = [{"p": n, "s": "", "l": [[0, 0, 0, 0, " ".join(r.split())]], "raw": 1} for n, r in enumerate(raw, 1)]
    for i, t in enumerate([*passages, *extra]):
        if t.get("raw"):
            i = -1
        text = " ".join(x[4] for x in t["l"])
        flat = fold(text)
        if len(flat) != len(text):              # letters such as the ligature "fi" change the length
            flat = text.lower()
        if loose:
            for m in DATE.finditer(flat):
                d = day(m)
                lead, tail = flat[max(0, m.start() - 70):m.start()], flat[m.end():m.end() + 25]
                if d and not BORN.search(lead[-20:]):
                    role = "ends" if ENDS.search(lead) or re.search(r"\b(deadline|au plus tard)\b", tail) or meets and now <= d < f"{int(now[:4]) + 2}" else ""
                    if not any(r[0] == d and (r[1] == role or i < 0) for r in out["dates"]):
                        out["dates"].append([d, role, t["p"], i, _around(text, m.start(), m.end())])
            for m in MONEY.finditer(text):
                cur = SIGN[(m[1] or m[4]).lower()]
                v = amount(m[2] or m[3], cur)
                if v:
                    role = "total" if TOTAL.search(flat[max(0, m.start() - 45):m.start()]) else ""
                    if t.get("raw") and any(r[0] == v and r[1] == cur for r in out["money"]):
                        continue
                    add("money", (v, cur, role), [v, cur, role, t["p"], i, _around(text, m.start(), m.end())])
            if kind in ("Administrative", "Email", "Document"):
                for m in CODE.finditer(text):
                    if re.search(r"[A-Z]", m[1]) or len(m[1]) > 6:
                        add("codes", m[1].upper(), [m[1].upper(), t["p"], i])
        if loose or kind in PAPERS and t["p"] == 1:
            for m in MAIL.finditer(text):
                add("people", m[0].lower(), ["mail", m[0].strip("."), t["p"], i])
        if kind in ("Administrative", "Email", "Document"):
            for m in PHONE.finditer(text):
                n = re.sub(r"\D", "", m[0])
                if 8 <= len(n) <= 14 and not DATE.search(m[0]) and re.search(r"(tel|phone|mobile|portable|\+|gsm|fax|contact|هاتف|الفاكس|جوال)", flat[max(0, m.start() - 22):m.start() + 2], re.I):
                    add("people", n, ["phone", m[0].strip(), t["p"], i])
        if not t.get("r") and kind != "Code":   # names of places, written with a capital letter
            for m in re.finditer(r"(?<![\w-])[A-ZÀ-Þ][\w'’À-ÿ-]+(?: [A-ZÀ-Þ][\w'’À-ÿ-]+)?", text):
                for w in (m[0], m[0].split(" ")[0], m[0].split(" ")[-1]):
                    p = known.get(fold(w))
                    if p:
                        k = f"{p[2]}|{p[0]}|{p[1]}"
                        if not t.get("raw") or k not in out["places"]:
                            n = out["places"].setdefault(k, [0, t["p"], i])
                            n[0] += 1
                        break
        if t.get("raw"):
            continue
        if kind in ("Administrative", "Email"):
            for s in re.split(r"(?<=[.;!?])\s+", text):
                if 25 < len(s) < 420 and DUTY.search(fold(s)):
                    add("duties", s[:60], [s.strip(), t["p"], i])
        if kind not in PAPERS and kind != "Data":
            for x in t["l"]:
                m = STEP.match(x[4])
                if m and meta["kind"] != "Code":
                    out["steps"].append([int(m[1] or m[2]), " ".join(m[3].split()), t["p"], i])
        for m in FILE.finditer(text):
            name = m[1].strip()
            add("files", name.lower(), [name, t["p"], i])
    if loose:
        out["odd"] = _odd_dates(passages)
        from .living import sorts_of
        out["sorts"] = sorts_of(meta.get("title", ""), "\n".join(" ".join(x[4] for x in t["l"]) for t in [*passages, *extra][:40]))
    if kind in PAPERS or kind == "Data":
        out["files"] = out["files"][:12]
    if kind == "Code":
        out["places"] = {}
    out["steps"] = _runs(out["steps"])
    for k in ("dates", "money", "people", "duties", "files", "codes"):
        out[k] = out[k][:160]
    out["places"] = dict(sorted(out["places"].items(), key=lambda x: -x[1][0])[:40])
    return out


def _odd_dates(passages) -> list:
    """Periods such as 17/01/2026 to 24/01/2027 in a list where every other one lasts a few days: probably a typing error."""
    spans = []
    for i, t in enumerate(passages):
        text = fold(" ".join(x[4] for x in t["l"]))
        ds = [(m, day(m)) for m in DATE.finditer(text)]
        for (m, a), (n, b) in zip(ds, ds[1:]):
            if a and b and re.fullmatch(r"\s*(?:[-—–→]|au|to|until|jusqu.au|الي)+\s*", text[m.end():n.start()]):
                lo, hi = sorted((date.fromisoformat(a), date.fromisoformat(b)))
                spans.append(((hi - lo).days, lo, hi, t["p"], i))
    usual = sorted(s[0] for s in spans)[len(spans) // 2] if spans else 0
    out = []
    for n, lo, hi, p, i in spans if len(spans) > 3 and usual < 60 else []:
        if n > 300:
            for d, fix in ((lo, (lo.year + 1, lo.month, lo.day)), (hi, (hi.year - 1, hi.month, hi.day))):
                try:
                    if abs((date(*fix) - (hi if d is lo else lo)).days) < 60:
                        out.append([f"The period {lo:%d/%m/%Y} to {hi:%d/%m/%Y} lasts {n} days, while the others in this file last about {usual}. The year {d.year} is probably a typing error.", p, i])
                        break
                except ValueError:              # 29 February
                    continue
    return out[:5]


def _runs(steps):
    """Keep numbered lines that really follow each other: 1, 2, 3."""
    out, run = [], []
    for s in steps:
        if run and s[0] == run[-1][0] + 1:
            run.append(s)
        else:
            if len(run) > 2:
                out += run
            run = [s] if s[0] == 1 else []
    return (out + run if len(run) > 2 else out)[:80]


def pop(path: Path, kind: str) -> list:
    """Up to four small charts for the pop-up page of a data book."""
    from . import editions, ledger
    from .sniff import read_text
    tables = []
    try:
        if kind in ("Data table", "Tab-separated table") or path.suffix.lower() in (".csv", ".tsv"):
            tables = [ledger.Table(path.stem, ledger.read_table(read_text(path, 3_000_000)))]
        elif path.suffix.lower() in (".xlsx", ".xlsm"):
            import openpyxl
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            for ws in list(wb)[:3]:
                rows = [["" if v is None else str(v) for v in r] for r in ws.iter_rows(max_row=3000, max_col=40, values_only=True)]
                if len(rows) > 2:
                    tables.append(ledger.Table(ws.title, rows))
            wb.close()
        elif path.suffix.lower() == ".json":
            v = json.loads(read_text(path, 3_000_000))
            v = v if isinstance(v, list) else next((x for x in v.values() if isinstance(x, list) and x and isinstance(x[0], dict)), None) if isinstance(v, dict) else None
            if v and isinstance(v[0], dict):
                tables = [ledger.Table(path.stem, editions._records([r for r in v if isinstance(r, dict)]))]
    except Exception:                           # a table that cannot be drawn simply has no pop-up
        return []
    charts = []
    for t in tables:
        charts += _charts(t)
    return charts[:4]


def _charts(t) -> list:
    cols = t.cols
    nums = [c for c in cols if c.kind == "number" and not re.match(r"(id|index|n°|no|num|unnamed.*)$", c.name.strip(), re.I)]
    names = [c for c in cols if c.kind in ("category", "label", "date", "year", "yes or no", "identifier")]
    out = []
    for c in names[:3]:
        labels = [str(v).strip() for v in c.raw]
        kinds = list(dict.fromkeys(l for l in labels if l))
        if len(kinds) < 2:
            continue
        if len(kinds) == len([l for l in labels if l]) and len(kinds) <= 14:
            for n in nums[:3]:
                rows = [(l, ledger_number(v)) for l, v in zip(labels, n.raw) if l]
                if sum(v is not None for _, v in rows) > 1:
                    out.append({"t": f"{n.name} by {c.name}", "l": [l[:22] for l, _ in rows], "v": [v or 0 for _, v in rows]})
        elif len(kinds) <= 24:
            top = sorted(((labels.count(k), k) for k in kinds), reverse=True)[:12]
            if nums:
                n = nums[0]
                sums = []
                for _, k in top:
                    v = [x for l, r in zip(labels, n.raw) if l == k and (x := ledger_number(r)) is not None]
                    sums.append(round(sum(v) / len(v), 4) if v else 0)
                out.append({"t": f"Mean {n.name} by {c.name}", "l": [k[:22] for _, k in top], "v": sums})
            out.append({"t": f"Rows by {c.name}", "l": [k[:22] for _, k in top], "v": [n for n, _ in top]})
    if not out:
        for n in nums[:2]:
            v = sorted(x for r in n.raw if (x := ledger_number(r)) is not None)
            if len(v) > 5 and v[0] < v[-1]:
                k = 10
                w = (v[-1] - v[0]) / k
                counts = [0] * k
                for x in v:
                    counts[min(k - 1, int((x - v[0]) / w))] += 1
                out.append({"t": f"How {n.name} is spread", "l": [f"{v[0] + i * w:.3g}" for i in range(k)], "v": counts})
    out = [c for c in out if len(set(c["v"])) > 1 and max(c["v"]) - min(c["v"]) > .02 * max(abs(v) for v in c["v"])]      # flat charts say nothing
    return sorted(out, key=lambda c: c["t"].startswith("Rows by"))


def ledger_number(v):
    from .ledger import number
    try:
        x = number(v)
        return x if x is not None and x == x and abs(x) < 1e15 else None
    except Exception:
        return None


def ghosts(papers: list, of: dict, have: set) -> list:
    """Files that are named in a document but are not in the folder."""
    out: dict = {}
    names = {n.lower() for n in have}
    spaced = {re.sub(r"[\s_-]+", " ", n) for n in names}
    for m in papers:
        if m.get("private") or m.get("edition_of") or m.get("spell"):
            continue
        rows = [(f[0], f[1], f[2]) for f in of.get(m["id"], {}).get("files", [])]
        for name, page, i in rows:
            words = name.split(" ")
            tails = [" ".join(words[k:]) for k in range(len(words))]
            if name.startswith("_") or any(re.sub(r"[\s_-]+", " ", t.lower()) in spaced for t in tails):
                continue
            short = next((t for t in reversed(tails) if len(re.sub(r"[\d\W]", "", t.rsplit(".", 1)[0])) > 2), name)
            if re.match(r"(file|fichier|name|nom|example|exemple|xxx|data\d?|your.*|my.*|output|input|test|foo|a|b)\.", short, re.I) or short.lower() == m["file"].rsplit("/", 1)[-1].lower():
                continue
            g = out.setdefault(short.lower(), {"name": short, "by": []})
            if not any(b[0] == m["id"] for b in g["by"]):
                g["by"].append([m["id"], page, i])
    return sorted(out.values(), key=lambda g: (-len(g["by"]), g["name"].lower()))[:200]


def today() -> str:
    return datetime.now().date().isoformat()
