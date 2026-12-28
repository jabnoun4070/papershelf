"""The writing desk: texts that grow here, with their earlier states and the works they cite, until they become a file on the shelves."""
from __future__ import annotations

import base64
import datetime as dt
import io
import re
import secrets
import tempfile
from pathlib import Path

from PIL import Image

from . import cite, parts, together, vault
from .library import read_json

MOST = 600_000
CITE = re.compile(r"\[(-?@[^\]\n]+)\]")
STYLES = ("ieee", "apa", "chicago", "vancouver")
LOCK = vault.LOCK


def place(out, i: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{8}", i or ""):
        raise ValueError("This text was not found.")
    return Path(out) / "writing" / f"{i}.json"


def load(out, i: str) -> dict:
    d = vault.load(place(out, i), {})
    if not d:
        raise ValueError("This text was not found.")
    return {"title": "", "text": "", "lang": "", "form": "md", "style": "ieee", "refs": {}, "authors": "", **d, "id": i}


def everything(out) -> list[dict]:
    rows = []
    for f in (Path(out) / "writing").glob("*.json"):
        if re.fullmatch(r"[0-9a-f]{8}", f.stem):
            d = read_json(f, {})
            if d:
                rows.append({"id": f.stem, "title": d.get("title") or "", "at": d.get("at") or "", "words": len(re.findall(r"\w+", d.get("text") or "")), "start": " ".join((d.get("text") or "").split())[:160], "form": d.get("form") or "md"})
    return sorted(rows, key=lambda r: r["at"], reverse=True)


def save(out, d: dict) -> dict:
    """Keep a text. Its earlier state goes to its past when a while has gone by, or when much of it changed at once."""
    i = d.get("id") or secrets.token_hex(4)
    p, now = place(out, i), dt.datetime.now().isoformat(timespec="seconds")
    text = str(d.get("text") or "")
    if len(text) > MOST:
        raise ValueError("This text is too long for one page. Divide it into chapters.")
    with LOCK:
        old = vault.load(p, {}) if p.exists() else {}
        if d.get("id") and not old:
            raise ValueError("This text was not found.")
        new = {**old, "text": text if "text" in d else old.get("text", ""), "at": now}
        for k, most in (("title", 300), ("authors", 600)):
            if k in d:
                new[k] = " ".join(str(d[k] or "").split())[:most]
        if d.get("lang") in ("", "en", "fr", "ar"):
            new["lang"] = d["lang"]
        if d.get("style") in STYLES:
            new["style"] = d["style"]
        if d.get("form") in ("md", "tex") and not old:
            new["form"] = d["form"]
        if isinstance(d.get("refs"), dict):
            new["refs"] = {str(k)[:80]: r for k, r in list(d["refs"].items())[:600] if isinstance(r, dict)}
        before = old.get("text") or ""
        if before.strip() and before != new["text"]:
            f = p.with_name(i + ".past")
            past = read_json(f, [])
            gone = (dt.datetime.fromisoformat(now) - dt.datetime.fromisoformat(past[-1]["on"])).total_seconds() if past else 1e9
            if gone > 600 or abs(len(before) - len(new["text"])) > 400 or d.get("mark"):
                vault.save(f, [*past, {"at": old.get("at") or now, "on": now, "text": before}][-40:])
        (Path(out) / "writing").mkdir(exist_ok=True)
        vault.save(p, new)
    return {"id": i, "at": now}


def past(out, i: str) -> list[dict]:
    place(out, i)
    return [{"at": x["at"], "words": len(re.findall(r"\w+", x["text"])), "text": x["text"]} for x in reversed(read_json(Path(out) / "writing" / f"{i}.past", []))]


def drop(out, i: str) -> None:
    vault.drop(place(out, i))
    vault.drop(Path(out) / "writing" / f"{i}.past")


# ---------- the works that are cited ----------
def works(out, papers: list[dict], q: str) -> list[dict]:
    """Works to cite: the papers and books of the shelves and what was kept for later."""
    from . import scholar
    from .metadata import fold
    ask, rows, used = fold(q).split(), [], set()
    for p in papers:
        if p.get("private") or p.get("edition_of") or p.get("what") not in ("PDF", "e-book", None) or not (p.get("authors") or p.get("doi") or p.get("arxiv")):
            continue
        hay = fold(f"{p.get('title')} {' '.join(p.get('authors') or [])} {p.get('year') or ''}")
        if all(w in hay for w in ask):
            rows.append({"title": p["title"], "authors": p.get("authors") or [], "year": p.get("year"), "doi": p.get("doi") or "", "arxiv": p.get("arxiv") or "", "venue": p.get("venue") or "", "book": p["id"], "kind": "article" if p.get("kind") == "Research paper" else "book" if p.get("kind") == "Book" else "misc"})
    for w in scholar.state(out)["kept"]:
        if all(x in fold(f"{w.get('title')} {' '.join(w.get('authors') or [])} {w.get('year') or ''}") for x in ask) and not any(w.get("doi") and w["doi"] == r["doi"] or fold(w["title"]) == fold(r["title"]) for r in rows):
            rows.append({**w, "kept": True})
    rows.sort(key=lambda r: (r.get("kind") != "article", fold(r["title"])))
    out_ = []
    for r in rows[:60]:
        e = scholar.entry({"venue": "", **r}, "")
        e["key"] = cite._key(e, used)
        out_.append({**e, "book": r.get("book", "")})
    return out_


def from_bib(text: str) -> list[dict]:
    rows = cite.read_bib(text)
    if not rows:
        raise ValueError("No reference could be read. Paste BibTeX or RIS.")
    return rows


def _names(r) -> list[tuple[str, str]]:
    got = []
    for a in cite.authors(r):
        if a.lower() in ("others", "et al", "et al."):
            got.append(("", ""))
            continue
        w = a.split()
        k = len(w) - 1
        if k > 1 and re.fullmatch(r"(?:II|III|IV|Jr|Sr)\.?", w[k]):
            k -= 1
        while k > 1 and w[k - 1].lower() in ("van", "von", "de", "der", "den", "del", "della", "di", "da", "la", "le", "ben", "al", "el", "bin", "ibn", "ter", "ten"):
            k -= 1
        got.append((" ".join(w[k:]), " ".join(w[:k])))
    return got


def _short(first: str, dot=". ") -> str:
    return "".join("-".join(b[0].upper() for b in x.split("-") if b) + dot for x in first.replace(".", ". ").split() if x[0].isalpha()).strip()


def styled(r: dict, how: str, mark="") -> str:
    """One work as a line of the list, in the style that was chosen. What is not known is left out."""
    if not r.get("fields") and r.get("x"):
        return r["x"]
    f, who, year = cite._fields(r), _names(r), f"{r.get('year') or 'n.d.'}{mark}"
    more = any(not a for a, _ in who)
    who = [w for w in who if w[0]]
    title, pages = (f.get("title") or r.get("t") or "").rstrip("."), re.sub(r"-+", "–", f.get("pages") or "")
    where, vol, no = cite._fields(r).get("journal") or f.get("booktitle") or f.get("publisher") or f.get("school") or f.get("institution") or ("arXiv" if f.get("eprint") else ""), f.get("volume") or "", f.get("number") or ""
    url = f"https://doi.org/{r['doi']}" if r.get("doi") else f"https://arxiv.org/abs/{r['arxiv']}" if r.get("arxiv") else f.get("url") or ""
    if how == "apa":
        n = [f"{a}, {_short(b)}" if b else a for a, b in who]
        n = n[:19] + ["…", n[-1]] if len(n) > 20 else n
        names = n[0] if len(n) == 1 else ", ".join(n[:-1]) + ", & " + n[-1] if n else ""
        names += ", et al." if more and names else ""
        return " ".join(x for x in (f"{names} ({year}).".strip(), f"{title}.", f"{where}{f', {vol}' if vol else ''}{f'({no})' if no else ''}{f', {pages}' if pages else ''}." if where else "", url) if x)
    if how == "chicago":
        n = [f"{who[0][0]}, {who[0][1]}".rstrip(", ")] + [f"{b} {a}".strip() for a, b in who[1:]] if who else []
        names = n[0] if len(n) == 1 else ", ".join(n[:7]) + ", et al" if len(n) > 10 else ", ".join(n[:-1]) + ", and " + n[-1] if n else ""
        names += ", et al" if more and names and len(n) <= 10 else ""
        return " ".join(x for x in (names.rstrip(".") + "." if names else "", year + ".", f"“{title}.”", f"{where}{f' {vol}' if vol else ''}{f' ({no})' if no else ''}{f': {pages}' if pages else ''}." if where else "", url + "." if url else "") if x)
    if how == "vancouver":
        n = [f"{a} {_short(b, '').replace('-', '')}".strip() for a, b in who]
        names = ", ".join(n[:6]) + (", et al" if len(n) > 6 or more else "")
        return " ".join(x for x in (names + "." if names else "", f"{title}.", f"{where}." if where else "", f"{year}{f';{vol}' if vol else ''}{f'({no})' if no else ''}{f':{pages}' if pages else ''}.", f"doi:{r['doi']}" if r.get("doi") else url) if x)
    n = [f"{_short(b)} {a}".strip() for a, b in who]
    names = f"{n[0]} et al." if len(n) > 6 or more and n else n[0] if len(n) == 1 else f"{n[0]} and {n[1]}" if len(n) == 2 else ", ".join(n[:-1]) + ", and " + n[-1] if n else ""
    bits = [names, f"“{title},” {where}" if where else f"“{title},”", f"vol. {vol}" if vol else "", f"no. {no}" if no else "", f"pp. {pages}" if pages else "", str(r.get("year") or ""), f"doi: {r['doi']}" if r.get("doi") else f"arXiv:{r['arxiv']}" if r.get("arxiv") and where != "arXiv" else url]
    return re.sub(r",”,", ",”", ", ".join(x for x in bits if x)) + "."


def cited(d: dict, numbers=False) -> tuple[str, list[dict], list[str]]:
    """The text with its citations written out, the list of works in its order, and the keys that no work has."""
    refs, order, lost = d.get("refs") or {}, [], []
    for m in CITE.finditer(d["text"]):
        for k in re.findall(r"@([\w:.-]*\w)", m[1]):
            if k in refs:
                if k not in order:
                    order.append(k)
            elif k not in lost:
                lost.append(k)
    how = "ieee" if numbers else d.get("style") or "ieee"
    dated = how in ("apa", "chicago")
    tag, marks = {}, {}
    if dated:
        short = {}
        for k in order:
            n = [a for a, _ in _names(refs[k]) if a]
            et = " et " if d.get("lang") == "fr" else " و" if d.get("lang") == "ar" else " & " if how == "apa" else " and "
            short[k] = (n[0] if len(n) == 1 else f"{n[0]}{et}{n[1]}" if len(n) == 2 else f"{n[0]} et al." if n else (refs[k].get("t") or k)[:40], str(refs[k].get("year") or "n.d."))
        for v in set(short.values()):
            same = [k for k in order if short[k] == v]
            for j, k in enumerate(sorted(same, key=lambda k: refs[k].get("t") or "")):
                marks[k] = chr(97 + j) if len(same) > 1 and j < 26 else ""
        order.sort(key=lambda k: (short[k][0].lower(), short[k][1], marks[k]))
        tag = {k: (short[k][0], short[k][1] + marks[k]) for k in order}
    num = {k: str(n) for n, k in enumerate(order, 1)}

    def write(m):
        out = []
        for x in re.split(r"\s*;\s*|,\s*(?=-?@)", m[1]):
            g = re.match(r"(-?)@([\w:.-]*\w)\s*,?\s*(.*)$", x)
            if not g:
                return m[0]
            if g[2] not in num:
                out.append("?" + g[2])
            elif dated:
                out.append((tag[g[2]][1] if g[1] else f"{tag[g[2]][0]}{',' if how == 'apa' else ''} {tag[g[2]][1]}") + (f", {g[3]}" if g[3] else ""))
            else:
                out.append(num[g[2]] + (f", {g[3]}" if g[3] else ""))
        if dated:
            return "(" + "; ".join(out) + ")"
        if all(x.isdigit() for x in out):
            out = [str(x) for x in sorted(map(int, out))]
        return "[" + ", ".join(out) + "]"
    rows = [{**refs[k], "key": k, "n": "" if dated else num[k], "x": styled(refs[k], how, marks.get(k, ""))} for k in order]
    return CITE.sub(write, d["text"]), rows, lost


# ---------- from the text to a file ----------
def doc(d: dict, numbers=False, out=None) -> parts.Doc:
    if d.get("form") == "tex":
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "text.tex"
            f.write_text(d["text"], encoding="utf-8")
            x = parts.read(f, "text.tex")
        x.title = d.get("title") or x.title
        return x
    text, rows, _ = cited(d, numbers)
    x, sizes, lost = parts.Doc(), {}, []

    def figure(ref):                            # a drawing of FlowCraft, or a figure of a book, as it is now
        if out is None or not together.REF.fullmatch(ref):
            return None
        try:
            p = together.picture(out, ref)
        except (ValueError, OSError) as e:
            lost.append(str(e) if isinstance(e, ValueError) else "This figure was not understood.")
            return None
        sizes[x.picture(p["png"])] = (p["w"], p["h"])
        return p["png"]
    parts.from_markdown(x, text, figure)
    x.gone = list(dict.fromkeys(lost))
    for p in x.parts:
        if p.get("image") in sizes:
            w, h = sizes[p["image"]]
            p.update(box=[0, 0, w, h], pt=w)
    head = next((p for p in x.parts if p["k"] == "head"), None)
    if not d.get("title") and head is x.parts[0] if x.parts else False:
        x.title = x.title or parts.plain(head["runs"])
    x.title = d.get("title") or x.title or "Text"
    x.authors = [a.strip() for a in re.split(r"[,;]", d.get("authors") or "") if a.strip()] or x.authors
    x.lang = d.get("lang") or parts.language(d["text"])
    x.refs = rows
    x.free = d.get("style") in ("apa", "chicago") and not numbers       # a list without numbers
    if rows and x.parts and x.parts[-1]["k"] == "head" and re.fullmatch(r"\W*(references|bibliograph(?:y|ie)|r[ée]f[ée]rences|المراجع)\W*", parts.plain(x.parts[-1]["runs"]), re.I):
        x.parts.pop()                           # the list brings its own heading
    return parts.finish(x)


def show(d: dict, out=None) -> dict:
    from . import write
    x = doc(d, out=out)

    def small(n):                               # a light copy for the screen
        with Image.open(io.BytesIO(x.images[n])) as im:
            im = im.convert("RGB")
            im.thumbnail((1100, 1100))
            b = io.BytesIO()
            im.save(b, "WEBP", quality=86)
        return "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()
    return {"gone": getattr(x, "gone", []), "page": write.html_body(x, small)[0], "title": x.title, "lang": x.lang, "lost": [] if d.get("form") == "tex" else cited(d)[2]}


def make(room, d: dict, to: str, own=False) -> Path:
    """The text as a file: on the shelves in “My texts”, or among the files to take away."""
    from . import write
    from .spells import safe
    ways = {"pdf": write.pdf, "docx": write.docx, "tex": write.tex, "html": write.html, "md": write.md, "epub": write.epub, "pptx": write.pptx, "txt": write.txt}
    if to not in ways:
        raise ValueError("Choose at least one format.")
    if not d["text"].strip():
        raise ValueError("There is nothing to save yet.")
    x = doc(d, numbers=to == "tex", out=room.out)
    name = safe(x.title) + (write.ending(x, to) if to in ("tex", "md") else f".{to}")
    if d.get("form") == "tex" and to == "tex":
        name = f"{safe(x.title)}.tex"
    p = room.take(name) if own else room.shelve(name, "text", [], folder="My texts")
    p.parent.mkdir(parents=True, exist_ok=True)
    if d.get("form") == "tex" and to == "tex":
        p.write_text(d["text"], encoding="utf-8", newline="\n")
    else:
        ways[to](x, p)
    return p


def begin(room, pid="", path=None, name="") -> dict:
    """A text from a file that is there already: its words in the signs of the desk, or LaTeX as it is."""
    from . import write
    if pid:
        m = room.open(pid)
        path, name = room.folder / m["file"], Path(m["file"]).name
    path = Path(path)
    if Path(name).suffix.lower() == ".tex":
        return {"title": Path(name).stem, "text": parts.read_text(path)[:MOST], "form": "tex", "refs": {}}
    if Path(name).suffix.lower() in (".md", ".txt"):
        return {"title": Path(name).stem, "text": parts.read_text(path)[:MOST], "form": "md", "refs": {}}
    d = parts.read(path, name)
    d.images = {}
    d.parts = [p for p in d.parts if p["k"] != "figure" and "image" not in p]
    refs = {r["key"] if r.get("key") else cite._key(r, set()): r for r in d.refs}
    keys, d.refs = {r.get("n"): k for k, r in refs.items()}, []
    title, d.title = d.title, ""
    text = write.markdown(d)

    def back(m):
        n = re.split(r"\s*,\s*", m[1])
        return "[" + "; ".join("@" + keys[x] for x in n) + "]" if all(x in keys for x in n) else m[0]
    text = re.sub(r"\\?\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\\?\]", back, text)
    return {"title": title or Path(name).stem, "text": re.sub(r"^\s*#\s*\n", "", text).strip()[:MOST] + "\n", "form": "md", "refs": refs}


# ---------- help with words ----------
HOW = {"clear": {"en": "Rewrite this text so that it is clearer. Keep every fact, number and name.", "fr": "Réécris ce texte plus clairement. Garde tous les faits, les nombres et les noms.", "ar": "أعد كتابة هذا النص بوضوح أكبر. حافظ على كل الحقائق والأرقام والأسماء."},
       "short": {"en": "Shorten this text by about a third. Keep every fact and number that matters.", "fr": "Raccourcis ce texte d’environ un tiers. Garde les faits et les nombres importants.", "ar": "اختصر هذا النص بنحو الثلث. حافظ على الحقائق والأرقام المهمة."},
       "formal": {"en": "Rewrite this text in a formal, academic tone. Keep its meaning.", "fr": "Réécris ce texte dans un style soutenu et académique. Garde le sens.", "ar": "أعد كتابة هذا النص بأسلوب رسمي أكاديمي. حافظ على المعنى."},
       "simple": {"en": "Rewrite this text with simple words and short sentences. Keep its meaning.", "fr": "Réécris ce texte avec des mots simples et des phrases courtes. Garde le sens.", "ar": "أعد كتابة هذا النص بكلمات بسيطة وجمل قصيرة. حافظ على المعنى."},
       "en": {"*": "Translate this text into English. Keep numbers, names and signs like ⟦0⟧."}, "fr": {"*": "Translate this text into French. Keep numbers, names and signs like ⟦0⟧."}, "ar": {"*": "Translate this text into Modern Standard Arabic. Keep numbers, names and signs like ⟦0⟧."},
       "review": {"en": "Read this text like a careful reviewer. List at most six points: what is unclear, what is claimed without a source, what is missing. Quote the words you mean. Do not rewrite it.", "fr": "Lis ce texte comme un relecteur attentif. Donne au plus six points : ce qui n’est pas clair, ce qui est affirmé sans source, ce qui manque. Cite les mots concernés. Ne le réécris pas.", "ar": "اقرأ هذا النص كمراجع دقيق. اذكر ست نقاط على الأكثر: ما هو غير واضح، وما قيل دون مصدر، وما ينقص. اقتبس الكلمات المقصودة. لا تعد كتابته."}}


def help_with(spirit, text: str, how: str, lang: str) -> str:
    """The mind of the spirit rewrites a piece. Citations and formulas are kept apart, and must all come back."""
    from . import pen
    if how not in HOW:
        raise ValueError("The request could not be read.")
    text = text.strip()
    if not text:
        raise ValueError("Mark the words first.")
    if len(text) > 9000:
        raise ValueError("Mark a shorter piece, at most about three pages.")
    held: list = []

    def hold(m):
        held.append(m[0])
        return f"⟦{len(held) - 1}⟧"
    plain = pen.KEEP_OUT.sub(hold, text)
    lang = lang or pen.language(text)
    say = HOW[how].get(lang) or HOW[how].get("*") or HOW[how]["en"]
    more = "" if how == "review" else {"fr": " Garde les signes comme ⟦0⟧. Écris seulement le nouveau texte.", "ar": " حافظ على العلامات مثل ⟦0⟧. اكتب النص الجديد فقط."}.get(lang, " Keep signs like ⟦0⟧. Write only the new text.")
    got = spirit.whole([{"role": "user", "content": f"{say}{more}\n\n{plain}"}], min(3000, 200 + len(plain) // (2 if lang != "ar" else 1)), heat=.2, books=False)
    got = re.sub(r"^\s*```\w*\n|\n```\s*$", "", got).strip()
    if how != "review" and held and sorted(re.findall(r"⟦\d+⟧", got)) != sorted(re.findall(r"⟦\d+⟧", plain)):
        raise ValueError("A formula or a citation was lost on the way, so this proposal is not shown. Try a shorter piece.")
    return re.sub(r"⟦(\d+)⟧", lambda m: held[int(m[1])] if int(m[1]) < len(held) else m[0], got)
