"""A document in another language, with the look it has.

A Word file, slides, a workbook or a web page is not written again: only its words are changed, each where it stands, so styles, pictures, tables, headers and margins stay what they are.
Words that are bold or a link inside a sentence travel with small marks, <1>…</1>, and find their place in the new sentence. A PDF or a photo has no such places: its text is rebuilt first, and the look is close, not equal.
The mind only sees lines of text, never the file. What comes back is checked: every line, every mark, every number.
"""
from __future__ import annotations

import html
import json
import re
import time
import zipfile
from pathlib import Path

LANG = {"en": "English", "fr": "French", "ar": "Arabic", "es": "Spanish", "de": "German", "it": "Italian"}
SAME = (".docx", ".docm", ".pptx", ".xlsx", ".html", ".htm", ".txt", ".md", ".srt")
W, A = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}", "{http://schemas.openxmlformats.org/drawingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
LOAD, TRIES = 2600, 14                           # letters in one question; how often a full service is asked again
MARK = re.compile(r"<(\d+)>(.*?)</\1>", re.S)
STILL = re.compile(r"^(?:[\W\d_]*|\s*(?:https?://|www\.)\S+\s*|\s*[\w.+-]+@[\w.-]+\s*|\s*(?:\w{1,2}|[A-Z]{1,5}\d[\w./-]*|[ivxlcIVXLC]+)[.)]?\s*)$")
SAY = """You translate the lines of a document into {to}. Each line begins with its number and a bar, like “12| ”.
Give back the same numbers, one line for each, and nothing else. Keep names of people, e-mail addresses, links, codes, formulas and every number as they are.
When a line has marks such as <1>words</1>, give back the same marks around the words that mean the same, in the same order. Words of a program stay as they are.
The lines belong together: use the same word for the same thing. {about}"""


class Unit:
    """One paragraph: its pieces, each with one look, and the way back into the file."""

    def __init__(self, pieces: list):
        self.fixed = {n for n, p in enumerate(pieces) if len(p) > 2 and p[2]}      # a word of a program inside a sentence stays
        self.pieces = [p[:2] for p in pieces]       # pieces: [[text, put], ...]; put(new) writes it

    def text(self) -> str:
        return "".join(t for t, _ in self.pieces) if len(self.pieces) == 1 else "".join(f"<{n}>{t}</{n}>" for n, (t, _) in enumerate(self.pieces, 1))

    def bare(self) -> str:
        return "".join(t for t, _ in self.pieces)

    def write(self, new: str) -> bool:
        """Is every look back in its place? When the marks were lost, the words stand in the longest piece."""
        ok = True
        if len(self.pieces) == 1:
            got = [re.sub(r"</?\d+>", "", new)]
        else:
            found = MARK.findall(new)
            ok = [int(n) for n, _ in found] == list(range(1, len(self.pieces) + 1)) and not re.sub(r"[\W_]+", "", MARK.sub("", new))
            if ok:
                got, at = [], 0
                for m in MARK.finditer(new):         # a space or a comma between two marks belongs to the one before
                    if got:
                        got[-1] += new[at:m.start()]
                    got.append(m[2])
                    at = m.end()
                got[-1] += new[at:]
            else:
                best = max(range(len(self.pieces)), key=lambda n: len(self.pieces[n][0]))
                got = [re.sub(r"</?\d+>", "", new) if n == best else "" for n in range(len(self.pieces))]
        for n, ((old, put), t) in enumerate(zip(self.pieces, got)):      # the spaces at both ends are part of the look
            a, b = old[:len(old) - len(old.lstrip())], old[len(old.rstrip()):]
            if n == 0 or a not in ("", " "):
                t = a + t.lstrip()
            if n == len(self.pieces) - 1 or b not in ("", " "):
                t = t.rstrip() + b
            put(old if n in self.fixed and ok else t)
        return ok


# ---------- the mind ----------
class Voice:
    """Lines in, lines out. The same line is asked once."""

    def __init__(self, ask, to: str, about="", tell=lambda t: None):
        self.ask, self.to, self.about, self.tell = ask, to, about, tell
        self.memo: dict = {}
        self.left: list = []

    def lines(self, texts: list[str]) -> dict:
        todo = [t for t in dict.fromkeys(texts) if t not in self.memo and not STILL.match(re.sub(r"</?\d+>", "", t))]
        whole, done = sum(map(len, todo)) or 1, 0
        for load in _loads(todo):
            self.tell(f"Translating: {round(100 * done / whole)}%")
            self._load(load)
            done += sum(map(len, load))
        self.left = [t for t in todo if t not in self.memo]
        return self.memo

    def _load(self, load: list[str], again=True) -> None:
        body = "\n".join(f"{n}| {_flat(t)}" for n, t in enumerate(load, 1))
        got = self._say(SAY.format(to=LANG[self.to], about=self.about), body)
        for m in re.finditer(r"^\s*(\d+)\s*\|\s?(.*?)\s*$", got, re.M):
            n = int(m[1])
            if 0 < n <= len(load) and m[2] and load[n - 1] not in self.memo:
                self.memo[load[n - 1]] = m[2]
        lack = [t for t in load if t not in self.memo]
        bad = [t for t in load if t in self.memo and MARK.search(t) and [n for n, _ in MARK.findall(self.memo[t])] != [n for n, _ in MARK.findall(t)]]
        if again and (lack or bad):
            old = {t: self.memo.pop(t) for t in bad}
            for part in [lack, *([t] for t in bad[:8])] if lack else [[t] for t in bad[:8]]:
                self._load(part, False)
            for t, v in old.items():
                self.memo.setdefault(t, v)

    def _say(self, system: str, body: str) -> str:
        for n in range(TRIES):
            try:
                return re.sub(r"^\s*```\w*\n|\n```\s*$", "", self.ask([*([{"role": "system", "content": system}] if system else []), {"role": "user", "content": body}], min(8000, 500 + len(body))))
            except ValueError as e:
                if n == TRIES - 1 or not re.search(r"full|silent|busy|later|limit", str(e), re.I):
                    raise
                self.tell("The service is full. I go on in a moment.")
                time.sleep(20)
        return ""


class Interpreter(Voice):
    """The model that was made for translating. It gets a few lines at a time and no instructions about the document; what does not come back as it should is asked again, line by line."""

    def _load(self, load: list[str], again=True) -> None:
        group: list = []
        for t in [*load, None]:
            if group and (t is None or MARK.search(t) or MARK.search(group[-1]) or len(group) > 7 or sum(map(len, group)) + len(t) > 700):
                self._some(group)
                group = []
            if t is not None:
                group.append(t)

    def _some(self, group: list[str]) -> None:
        got = [x.strip() for x in self._ask("\n".join(map(_flat, group))).split("\n") if x.strip()]
        if len(got) == len(group) and (len(group) == 1 or all(_sound(a, b, self.to) for a, b in zip(group, got))):
            self.memo.update(zip(group, got))
            return
        for t in group:
            one = " ".join(self._ask(_flat(t)).split()) if len(group) > 1 else " ".join(got)
            if MARK.search(t) and [n for n, _ in MARK.findall(one)] != [n for n, _ in MARK.findall(t)]:      # a mark was lost: the words are what counts
                one = " ".join(self._ask(_flat(re.sub(r"</?\d+>", "", t))).split())
            if one:
                self.memo[t] = one

    def _ask(self, text: str) -> str:
        keep = " Keep every mark such as <1> and </1>, each around the words that mean the same." if MARK.search(text) else ""
        return self._say("", f"Translate the following text into {LANG[self.to]}.{keep} Note that you should only output the translated result without any additional explanation:\n\n{text}")


def _sound(a: str, b: str, to: str) -> bool:
    """Whether a line can be the translation of another: the same numbers, the right letters, a likely length."""
    a, b = re.sub(r"</?\d+>", "", a), re.sub(r"</?\d+>", "", b)
    words = re.findall(r"[^\W\d_]{2,}", a)
    if _numbers(a) != _numbers(b) or not b.strip():
        return False
    if len(words) > 3 and (not .3 < len(b) / len(a) < 3.4 or (to == "ar") != _arabic(b) and _arabic(a) != (to == "ar")):
        return False
    return not (len(words) > 5 and _flat(a).lower() == _flat(b).lower())


def _flat(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def _loads(l: list[str]) -> list[list[str]]:
    out, size = [[]], 0
    for t in l:
        if out[-1] and (size + len(t) > LOAD or len(out[-1]) > 59):
            out.append([])
            size = 0
        out[-1].append(t)
        size += len(t)
    return [x for x in out if x]


def voice(out, to: str, tell=lambda t: None, about="", books=True, by="") -> Voice:
    """The translator when it is here, or Warqa's own mind, or the service that the reader chose for her. by: "mind" when the reader wants her."""
    from .spirit import Spirit
    sp = Spirit(Path(out))
    if by != "mind" and sp.tongue():
        return Interpreter(sp.interpret, to, "", tell)
    return Voice(lambda messages, most: sp.whole(messages, most, heat=.1, books=books), to, about, tell)


# ---------- how good is it? ----------
# The same twelve sentences, written by hand in three languages. A translation is compared with the one a person wrote.
TRIAL = [("The exam will take place on Monday 12 January at 9 o'clock in room 14. Bring your student card.", "L'examen aura lieu le lundi 12 janvier à 9 heures en salle 14. Apportez votre carte d'étudiant.", "سيجرى الامتحان يوم الاثنين 12 جانفي على الساعة 9 في القاعة 14. أحضروا بطاقة الطالب."),
         ("The order was sent this morning. You will pay 120 dinars when it arrives.", "La commande a été envoyée ce matin. Vous paierez 120 dinars à la livraison.", "تم إرسال الطلبية هذا الصباح. ستدفعون 120 دينارا عند التسليم."),
         ("Dear colleagues, the meeting of the department is postponed to next week.", "Chers collègues, la réunion du département est reportée à la semaine prochaine.", "الزملاء الأعزاء، تم تأجيل اجتماع القسم إلى الأسبوع القادم."),
         ("A function is continuous when small changes of its argument cause only small changes of its value.", "Une fonction est continue lorsque de petites variations de son argument n'entraînent que de petites variations de sa valeur.", "تكون الدالة متصلة عندما لا تؤدي التغيرات الصغيرة في متغيرها إلا إلى تغيرات صغيرة في قيمتها."),
         ("Please send the missing documents before the end of the month, otherwise your file will be closed.", "Veuillez envoyer les documents manquants avant la fin du mois, sinon votre dossier sera clôturé.", "يرجى إرسال الوثائق الناقصة قبل نهاية الشهر، وإلا سيتم إغلاق ملفكم."),
         ("The model was trained on 5000 images and tested on 1000 images it had never seen.", "Le modèle a été entraîné sur 5000 images et testé sur 1000 images qu'il n'avait jamais vues.", "تم تدريب النموذج على 5000 صورة واختباره على 1000 صورة لم يرها من قبل."),
         ("The tenant must pay the rent before the fifth day of each month.", "Le locataire doit payer le loyer avant le cinquième jour de chaque mois.", "يجب على المستأجر دفع الإيجار قبل اليوم الخامس من كل شهر."),
         ("This lamp is made of wood and glass. It is delivered with a warranty of two years.", "Cette lampe est en bois et en verre. Elle est livrée avec une garantie de deux ans.", "هذا المصباح مصنوع من الخشب والزجاج. يتم تسليمه مع ضمان لمدة سنتين."),
         ("I certify that this work is my own and that all sources are cited.", "Je certifie que ce travail est le mien et que toutes les sources sont citées.", "أشهد أن هذا العمل من إنجازي وأن جميع المصادر مذكورة."),
         ("Compute the average of the marks and explain your result in one sentence.", "Calculez la moyenne des notes et expliquez votre résultat en une phrase.", "احسب معدل الأعداد واشرح نتيجتك في جملة واحدة."),
         ("The patient should drink a lot of water and rest for three days.", "Le patient doit boire beaucoup d'eau et se reposer pendant trois jours.", "يجب على المريض أن يشرب الكثير من الماء وأن يستريح لمدة ثلاثة أيام."),
         ("We thank you for your trust and remain at your disposal for any question.", "Nous vous remercions de votre confiance et restons à votre disposition pour toute question.", "نشكركم على ثقتكم ونبقى على ذمتكم لأي سؤال.")]
WAYS = ("en-fr", "fr-en", "en-ar", "ar-en", "fr-ar", "ar-fr")


def near(got: str, want: str, n=6, beta=2) -> float:
    """chrF: how many groups of letters two sentences share, from 0 to 100. Good translations by different people come to about 50 to 70."""
    from collections import Counter
    clean = lambda t: re.sub(r"\s+", "", re.sub("[\u064b-\u0652\u0640]", "", t.lower()).translate(_AR)).replace("أ", "ا").replace("إ", "ا")
    a, b, p, r = clean(got), clean(want), [], []
    for k in range(1, n + 1):
        x, y = (Counter(t[i:i + k] for i in range(len(t) - k + 1)) for t in (a, b))
        if x and y:
            same_ = sum((x & y).values())
            p.append(same_ / sum(x.values()))
            r.append(same_ / sum(y.values()))
    if not p or not sum(p) + sum(r):
        return 0.0
    p, r = sum(p) / len(p), sum(r) / len(r)
    return round(100 * (1 + beta * beta) * p * r / (beta * beta * p + r), 1) if p + r else 0.0


def tried(out) -> dict:
    from . import vault
    return vault.shaped(vault.load(Path(out) / "translators.json", {}), tongue=dict, mind=dict)


def trial(out, by: str, step) -> str:
    """Twelve sentences in six directions. Only these sentences are used, never the files of the reader."""
    from . import vault
    at = {"en": 0, "fr": 1, "ar": 2}
    ways, texts, start = {}, {}, time.monotonic()
    for n, w in enumerate(WAYS):
        step(n, len(WAYS), w)
        a, b = w.split("-")
        v = voice(out, b, by=by)
        got = v.lines([t[at[a]] for t in TRIAL])
        texts[w] = [[t[at[a]], got.get(t[at[a]], ""), t[at[b]]] for t in TRIAL]
        ways[w] = round(sum(near(x[1], x[2]) for x in texts[w]) / len(TRIAL), 1)
    seconds = time.monotonic() - start
    from .spirit import Spirit
    sp = Spirit(Path(out))
    name = "Hy-MT2" if by != "mind" else (sp.by or sp.choice() or {}).get("name", "")
    vault.save(Path(out) / "translators.json", {**tried(out), by: {"name": name, "score": round(sum(ways.values()) / len(ways), 1), "ways": ways, "texts": texts, "speed": round(sum(len(x[0].split()) for l in texts.values() for x in l) / max(.1, seconds), 1), "on": int(time.time())}})
    return "The test is done."


# ---------- the files ----------
def _xml(data: bytes):
    from lxml import etree
    return etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True))


def _set(e):
    def put(t):
        e.text = CLEAN.sub("", t)
        e.set(SPACE, "preserve")
    return put


MONO = re.compile(r"consolas|courier|\bmono\b|monospace|menlo|monaco|lucida console|(?:fira|source|jetbrains|cascadia) ?(?:code|mono)", re.I)
CLEAN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")


def _join(raw: list) -> list:
    """Neighbours with the same look are one piece. raw: [(text, element, look)], None where something else stands between."""
    out: list = []
    look = None
    for x in raw:
        if x is None:
            look = None
            continue
        t, e, k = x
        if out and look is not None and look == k:
            old, put, code = out[-1]
            out[-1] = [old + t, (lambda v, put=put, e=e: (put(v), _set(e)(""))), code]
        else:
            out.append([t, _set(e), bool(MONO.search(str(k)))])
        look = k
    keep = [p for p in out if p[0]]
    if len(keep) > 1:                            # a piece of spaces only is no words: it goes with the one before
        small: list = []
        for t, put, code in keep:
            if small and not t.strip():
                a, first, was = small[-1]
                small[-1] = [a + t, (lambda v, first=first, put=put: (first(v), put(""))), was]
            else:
                small.append([t, put, code])
        keep = small
    return keep


def _before(parent, new, after: tuple) -> None:
    """Word wants the parts of a style in their order."""
    n = next((i for i, e in enumerate(parent) if e.tag.split("}")[-1] in after), len(parent))
    parent.insert(n, new)


_REST = ("b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "dstrike", "outline", "shadow", "emboss", "imprint", "noProof", "snapToGrid", "vanish", "webHidden", "color", "spacing", "w", "kern", "position", "sz", "szCs", "highlight", "u", "effect", "bdr", "shd", "fitText", "vertAlign", "rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath")
_TWIN = [(a, a + "Cs", _REST[_REST.index(a + "Cs") + 1:]) for a in ("b", "i", "sz")]


def _word_way(p, rtl: bool) -> None:
    from lxml import etree
    pr = p.find(W + "pPr")
    if pr is None:
        pr = etree.Element(W + "pPr")
        p.insert(0, pr)
    for e in pr.findall(W + "bidi"):
        pr.remove(e)
    e = etree.Element(W + "bidi")
    if not rtl:
        e.set(W + "val", "0")
    _before(pr, e, ("adjustRightInd", "snapToGrid", "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc", "textDirection", "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange"))
    for r in p.iter(W + "r"):
        q = r.find(W + "rPr")
        if q is None:
            q = etree.Element(W + "rPr")
            r.insert(0, q)
        for e in [*q.findall(W + "rtl"), *q.findall(W + "lang")]:
            q.remove(e)
        for a, b, after in _TWIN:           # Arabic letters have their own bold, italic and size
            x = q.find(W + (a if rtl else b))
            for e in q.findall(W + (b if rtl else a)) if x is not None else ():
                q.remove(e)
            if x is not None:
                _before(q, etree.Element(W + (b if rtl else a), dict(x.attrib)), after if rtl else (b, *after))
        if rtl:
            _before(q, etree.Element(W + "rtl"), ("cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath", "rPrChange"))


def _word_units(root) -> list[Unit]:
    from lxml import etree
    out = []
    for e in [e for e in root.iter(W + "t") if "\t" in (e.text or "")]:      # a tab inside the letters gets its own sign, so that it stays where it is
        first, *rest = e.text.split("\t")
        _set(e)(first)
        for x in rest:
            t = etree.Element(W + "tab")
            e.addnext(t)
            e = etree.Element(W + "t")
            _set(e)(x)
            t.addnext(e)
    for p in root.iter(W + "p"):
        raw: list = [[]]
        for e in p.iter():
            if not isinstance(e.tag, str) or e is p or next((a for a in e.iterancestors(W + "p")), None) is not p or any(a.tag in (W + "del", W + "moveFrom") for a in e.iterancestors()):
                continue
            if e.tag == W + "t":
                r = e.getparent()
                pr = r.find(W + "rPr")
                look = "" if pr is None else "".join(sorted(f"{x.tag}{sorted(x.attrib.items())}" for x in pr if x.tag.split("}")[-1] not in ("lang", "noProof", "rtl", "webHidden")))
                raw[-1].append((e.text or "", e, (look, id(r.getparent()) if r.getparent().tag != W + "p" else 0)))
            elif e.tag in (W + "tab", W + "br", W + "cr") and e.getparent().tag == W + "r":
                raw.append([])
            elif e.tag.endswith("}oMath") or e.tag in (W + "drawing", W + "footnoteReference", W + "endnoteReference", W + "sym", W + "fldChar", W + "object", W + "pict"):
                raw[-1].append(None)
        out += [Unit(x) for part in raw if (x := _join(part))]
    return out


def _slide_units(root) -> list[Unit]:
    from lxml import etree
    out = []
    for p in root.iter(A + "p"):
        raw: list = [[]]
        for r in p:
            if r.tag == A + "r" and (t := r.find(A + "t")) is not None:
                pr = r.find(A + "rPr")
                raw[-1].append((t.text or "", _Slide(t), "" if pr is None else etree.tostring(pr, method="c14n").decode().split(">", 1)[-1] + str(sorted((k, v) for k, v in pr.attrib.items() if k not in ("lang", "altLang", "dirty", "err")))))
            elif r.tag == A + "br":
                raw.append([])
        out += [Unit(x) for part in raw if (x := _join(part))]
    return out


def _slide_way(p, rtl: bool) -> None:
    from lxml import etree
    pr = p.find(A + "pPr")
    if pr is None:
        pr = etree.Element(A + "pPr")
        p.insert(0, pr)
    pr.set("rtl", "1" if rtl else "0")
    if pr.get("algn") in (None, "l", "r"):
        pr.set("algn", "r" if rtl else "l")


class _Slide:
    """A piece of text on a slide: it knows no xml:space."""

    def __init__(self, e):
        self.__dict__["e"] = e

    def __setattr__(self, k, v):
        setattr(self.e, k, v)

    def set(self, *_):
        pass


def _cell_units(root) -> list[Unit]:
    out = []
    for si in [*root.iter(S + "si"), *root.iter(S + "is")]:
        raw = []
        for e in si.iter(S + "t"):
            if any(a.tag == S + "rPh" for a in e.iterancestors()):
                continue
            r = e.getparent()
            pr = r.find(S + "rPr") if r.tag == S + "r" else None
            raw.append((e.text or "", e, "" if pr is None else "".join(sorted(f"{x.tag}{sorted(x.attrib.items())}" for x in pr))))
        if x := _join(raw):
            out.append(Unit(x))
    return out


OFFICE = {".docx": r"word/(?:document|footnotes|endnotes|header\d*|footer\d*)\.xml", ".pptx": r"ppt/(?:slides/slide\d+|notesSlides/notesSlide\d+|diagrams/(?:data|drawing)\d+)\.xml", ".xlsx": r"xl/(?:sharedStrings|worksheets/sheet\d+)\.xml"}
OFFICE[".docm"] = OFFICE[".docx"]


def _office(src: Path, target: Path, say: Voice, turn: bool) -> dict:
    from lxml import etree
    low, rtl = src.suffix.lower(), say.to == "ar"
    try:
        z = zipfile.ZipFile(src)
        roots = {n: _xml(z.read(n)) for n in z.namelist() if re.fullmatch(OFFICE[low], n)}
    except (zipfile.BadZipFile, etree.XMLSyntaxError, KeyError) as e:
        raise ValueError("This file could not be opened. It may be damaged or locked with a password.") from e
    units = {n: _word_units(r) if low.startswith(".doc") else _slide_units(r) if low == ".pptx" else _cell_units(r) for n, r in roots.items()}
    units = {n: [u for u in l if len(u.fixed) < len(u.pieces)] for n, l in units.items()}
    say.lines([u.text() for l in units.values() for u in l])
    tables: dict = {}
    if low == ".xlsx":                           # the head of a table in Excel has to be the same as the cells below its name
        for n in z.namelist():
            if re.fullmatch(r"xl/tables/table\d+\.xml", n):
                r = tables[n] = _xml(z.read(n))
                cols = list(r.iter(S + "tableColumn"))
                new = [_plain(say.memo.get(c.get("name"), c.get("name"))) for c in cols]
                if len({x.casefold() for x in new}) < len(new):
                    for c in cols:
                        say.memo.pop(c.get("name"), None)
                else:
                    for c, x in zip(cols, new):
                        c.set("name", x)
        if turn:
            for r in roots.values():
                for v in r.iter(S + "sheetView"):
                    v.set("rightToLeft", "1" if rtl else "0")
    report = _put([u for l in units.values() for u in l], say)
    if turn and low == ".pptx":
        for r in roots.values():
            for p in r.iter(A + "p"):
                _slide_way(p, rtl)
    if turn and low.startswith(".doc"):
        for r in roots.values():
            for p in r.iter(W + "p"):
                _word_way(p, rtl)
            for pr in r.iter(W + "tblPr"):
                for e in pr.findall(W + "bidiVisual"):
                    pr.remove(e)
                if rtl:
                    _before(pr, etree.Element(W + "bidiVisual"), ("tblStyleRowBandSize", "tblStyleColBandSize", "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption", "tblDescription", "tblPrChange"))
    with z, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as w:
        for x in z.infolist():
            r = roots.get(x.filename, tables.get(x.filename))
            w.writestr(x, etree.tostring(r, xml_declaration=True, encoding="UTF-8", standalone=True) if r is not None else z.read(x.filename))
    if low == ".pptx" and any(re.match(r"ppt/charts/chart\d+\.xml", n) for n in z.namelist()):
        report["notes"].append("The words inside charts stay as they are.")
    return report


def _plain(t: str) -> str:
    return re.sub(r"</?\d+>", "", t)


def _put(units: list, say: Voice) -> dict:
    """Write every line back, and count what has to be looked at."""
    n = loose = 0
    odd, words = [], 0
    for u in units:
        t = u.text()
        new = say.memo.get(t)
        if new is None:
            continue
        n, words = n + 1, words + len(u.bare().split())
        if _numbers(u.bare()) != _numbers(_plain(new)) or not _sound(u.bare(), _plain(new), say.to):      # a number, or a line that stayed in its language
            odd.append([_flat(u.bare())[:160], _plain(new)[:160]])
        loose += not u.write(new)
    return {"n": n, "words": words, "left": [_plain(t)[:160] for t in say.left], "loose": loose, "odd": odd, "notes": []}


_AR = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _numbers(t: str) -> list[str]:
    return sorted(re.findall(r"\d+", t.translate(_AR)))


# ---------- pages of text ----------
_BLOCK = re.compile(r"</?(?:p|div|h[1-6]|li|ul|ol|table|tr|t[dh]|thead|tbody|section|article|header|footer|nav|main|aside|br|hr|title|option|select|button|label|figure|figcaption|blockquote|pre|form|body|head|html|dt|dd|dl|caption|summary|details)\b", re.I)
_TAGS = re.compile(r"(<!--.*?-->|<(script|style|code|pre|svg|math)\b.*?</\2\s*>|<[^>]+>)", re.S | re.I)


def _web(t: str, say: Voice, turn: bool) -> tuple[str, dict]:
    parts, at = [], 0
    for m in _TAGS.finditer(t):
        parts += [t[at:m.start()], m[0]]
        at = m.end()
    parts.append(t[at:])
    units, now = [], []
    put = lambda n: lambda v: parts.__setitem__(n, html.escape(v, quote=False))
    for n, x in enumerate(parts):
        if n % 2:
            if (_BLOCK.match(x) or not x.startswith("<") or re.match(r"<(?:script|style|pre)", x, re.I)) and now:
                units.append(Unit(now))
                now = []
        elif x.strip():
            now.append([html.unescape(x), put(n)])
        elif x and now:
            now[-1] = [now[-1][0], now[-1][1]]
    if now:
        units.append(Unit(now))
    say.lines([u.text() for u in units])
    report = _put(units, say)
    t = "".join(parts)
    if re.search(r"<html\b", t, re.I):
        t = re.sub(r"<html\b([^>]*)>", lambda m: "<html" + re.sub(r"\s(?:lang|dir)\s*=\s*(?:\"[^\"]*\"|'[^']*'|\S+)", "", m[1]) + f' lang="{say.to}"' + (f' dir="{"rtl" if say.to == "ar" else "ltr"}"' if turn or say.to == "ar" else "") + ">", t, count=1, flags=re.I)
    return t, report


_LEAD = re.compile(r"^(\s*(?:#{1,6}\s+|>\s*|[-*+•]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+|\|\s*)*)(.*?)(\s*)$", re.S)


def _text(t: str, say: Voice) -> tuple[str, dict]:
    l, units, code = t.split("\n"), [], False
    for n, x in enumerate(l):
        if x.lstrip().startswith(("```", "~~~")):
            code = not code
            continue
        if code or "-->" in x or re.fullmatch(r"[\s|:-]*", x):
            continue
        if x.count("|") > 1 and x.strip().startswith("|"):      # a row of a table
            cells = x.split("|")
            for k, c in enumerate(cells):
                if c.strip():
                    units.append(Unit([[c, (lambda v, n=n, k=k, cells=cells: (cells.__setitem__(k, v), l.__setitem__(n, "|".join(cells))))]]))
            continue
        a, b, c = _LEAD.match(x).groups()
        if b.strip():
            units.append(Unit([[b, (lambda v, n=n, a=a, c=c: l.__setitem__(n, a + v + c))]]))
    say.lines([u.text() for u in units])
    report = _put(units, say)
    return "\n".join(l), report


def same(src, target, say: Voice) -> dict:
    """The same file in another language."""
    from .sniff import read_text
    src, target = Path(src), Path(target)
    low = src.suffix.lower()
    if low in OFFICE:
        return _office(src, target, say, _turn(src, say.to))
    t = read_text(src, 5_000_000)
    new, report = _web(t, say, bool(_arabic(t)) != (say.to == "ar")) if low in (".html", ".htm") else _text(t, say)
    target.write_text(new, encoding="utf-8")
    return report


def _arabic(t: str) -> bool:
    a = len(re.findall(r"[\u0620-\u064a]", t))
    return a > .4 * (a + len(re.findall(r"[A-Za-zÀ-ÿ]", t)))


def _turn(src: Path, to: str) -> bool:
    """Has the direction to change, from left to right or the other way?"""
    with zipfile.ZipFile(src) as z:
        t = " ".join(re.sub(r"<[^>]+>", " ", z.read(n).decode("utf-8", "replace")) for n in z.namelist() if re.fullmatch(OFFICE[src.suffix.lower()], n))
    return _arabic(t) != (to == "ar")


def doc(d, say: Voice) -> dict:
    """The structure that was read from a PDF, a photo or a book: its words in the other language, everything else as it was."""
    units: list = []
    put = lambda o, k: lambda v: o.__setitem__(k, v)
    mine = lambda k: lambda v: setattr(d, k, v)
    for k in ("title", "abstract"):
        if getattr(d, k):
            units.append(Unit([[getattr(d, k), mine(k)]]))
    for n, k in enumerate(d.keywords or []):
        units.append(Unit([[k, put(d.keywords, n)]]))
    for p in d.parts:
        if p.get("runs") and p["k"] not in ("code", "eq"):
            if l := [[r["t"], put(r, "t")] for r in p["runs"] if not r.get("math") and r["t"].strip()]:
                units.append(Unit(l))
        for r in p.get("rows") or []:
            for n, c in enumerate(r):
                if isinstance(c, str) and c.strip():
                    units.append(Unit([[c, put(r, n)]]))
        if p.get("caption"):
            units.append(Unit([[p["caption"], put(p, "caption")]]))
    say.lines([u.text() for u in units])
    d.lang = say.to
    return _put(units, say)


def told(r: dict) -> dict:
    """What the reader has to know about it: {say: sentences, check}."""
    say = [f"{r['words']} words were translated, each in its place."]
    if r["left"]:
        say.append(f"Lines that came back empty and stay as they were: {len(r['left'])}.")
    if r["loose"]:
        say.append(f"Sentences where the bold words or links lost their place: {r['loose']}.")
    return {"say": [*say, *r["notes"], "A machine translated it: read it once before you send it."], "check": r["odd"][:12], "left": r["left"][:12]}
