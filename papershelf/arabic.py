"""Arabic text: is it read correctly, repair it when a PDF stored it wrongly, and prepare it for printing."""
from __future__ import annotations

import re
import unicodedata

LETTER = re.compile("[\u0621-\u064a\u0671-\u06d3\ufb50-\ufdff\ufe70-\ufefc]")
RTL = re.compile("[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]")
MARK = re.compile("[\u064b-\u065f\u0670]")
# Words nobody can write a page without. "Most of them are missing" means that the letters are wrong.
USUAL = set("في من على إلى الى أن ان التي الذي هذا هذه أو او كل بين مع عن ما لا ذلك تم يتم قد كان عند بعد قبل كما حيث أي اي غير عدد خلال السيد يوم".split())


def is_rtl(text: str, part=.4) -> bool:
    """Mostly Arabic or Hebrew letters."""
    n = len(RTL.findall(text))
    return n > 0 and n >= part * sum(c.isalpha() for c in text)


BEFORE = re.compile("^(?:و|ف)?(?:بال|كال|فال|لل|ال)(?=..)|^و(?=ال)|^و(?=....)")
AFTER = re.compile("(?<=...)(?:هما|هم|ها|ات|ون|ين|ان|يه|ه)$")


def root(w: str) -> str:
    """An Arabic word without "the", "and", "in the" and the most common endings."""
    return AFTER.sub("", BEFORE.sub("", w)) if RTL.match(w) else w


def broken(text: str) -> bool:
    """The page shows Arabic, but the letters kept in the file are not the ones that are printed."""
    n = len(LETTER.findall(text))
    if n < 120:
        return False
    yeh = len(re.findall("[\u064a\u0626\u06cc]", text))
    if yeh < .015 * n:                          # about one letter in fourteen is a yeh
        return True
    words = re.findall("[\u0621-\u0652\u0671-\u06d3]+", text)
    single = sum(len(MARK.sub("", w)) == 1 for w in words)
    return len(words) > 60 and (sum(MARK.sub("", w) in USUAL for w in words) < .012 * len(words) or single > .4 * len(words))


def repair(word: str) -> str:
    """Without Tesseract: some fonts keep yeh as the vowel sign tanwin, and the name of God in the wrong order."""
    word = re.sub("(?<=[\u0621-\u064a])\u064c(?=[\u0621-\u064a])|^\u064c", "ي", word)
    word = re.sub("(?<=[فلنتمحسعقكبجشصضطظغثخ])[\u064b\u064c](?=\\W*$)", "ي", word)
    return word.replace("هللا", "الله").replace("ﷲ", "الله")


HEAD = re.compile("^\\W*(الجمهوري|وزار|جامع|المعهد|كلي|دول|قسم|تونس في|المنستير في|سوسة في|صفاقس في|الى الس|إلى الس|الى السي|عدد التسجيل|المتابع|الهاتف|الفاكس|صندوق بريد|البريد|موقع)")
NAMES = re.compile("(روزنام|منشور|شهاد|عقد|عقود|فاتور|مذكر|اعلان|إعلان|دليل|قرار|محضر|جدول|بلاغ|تقرير|درس|امتحان|فرض|مشروع|دعوة|استدعاء|طلب|مطلب|سيرة ذاتية|برنامج|قائم)")
ABOUT = re.compile("^\\W*(?:ال|ا )?موضوع\\s*(?::\\s*(?=.{8})|\\s(?=.{16}))(.{8,160})")


def title(lines) -> str:
    """The title of an Arabic letter, circular or handout. lines: those of its first page."""
    lines = [a for a in lines if is_rtl(a.text)]
    for k, a in enumerate(lines):               # letters say what they are about
        m = ABOUT.match(a.text)
        if m:
            return m[1].strip(" .:-")
    best = (0, "")
    size = sorted(a.size for a in lines)[len(lines) // 2] if lines else 1
    for k, a in enumerate(lines[:14]):
        words = re.findall("[\u0621-\u0652]{3,}", a.text)
        sure = sum(w.sure for w in a.words) / len(a.words)
        if len(words) < 2 or len(a.text) > 120 or HEAD.match(a.text) or sure < 62:
            continue
        v = a.size / size + .9 * bool(NAMES.search(a.text)) - .05 * k
        if v > best[0]:
            best = (v, a.text.strip(" .:-"))
    return best[1]


# ------------------------------------------------------------------ printing

_FORMS: dict = {}                               # letter -> {isolated, final, initial, medial}


def _forms() -> dict:
    if not _FORMS:
        for c in [*range(0xFB50, 0xFBFF), *range(0xFE80, 0xFEFD)]:
            d = unicodedata.decomposition(chr(c)).split()
            if len(d) > 1 and d[0] in ("<isolated>", "<final>", "<initial>", "<medial>"):
                _FORMS.setdefault("".join(chr(int(x, 16)) for x in d[1:]), {}).setdefault(d[0][1:-1], chr(c))
    return _FORMS


def join(word: str) -> str:
    """The letters of a word in the shape they take beside each other, still in reading order."""
    f, out = _forms(), []
    units = re.findall(f"[^\u064b-\u065f\u0670][\u064b-\u065f\u0670]*", word)
    k = 0
    pairs = []
    while k < len(units):                       # lam and alef become one letter
        a = units[k]
        if a[0] == "ل" and k + 1 < len(units) and units[k + 1][0] in "اأإآ":
            pairs.append(("ل" + units[k + 1][0], a[1:] + units[k + 1][1:]))
            k += 2
        else:
            pairs.append((a[0], a[1:]))
            k += 1
    left = lambda u: "initial" in f.get(u, {}) or u == "ـ"          # joins the letter after it
    right = lambda u: "final" in f.get(u, {}) or u == "ـ"           # joins the letter before it
    for k, (u, marks) in enumerate(pairs):
        s = f.get(u)
        if s:
            before = k > 0 and left(pairs[k - 1][0]) and right(u)
            after = k + 1 < len(pairs) and left(u) and right(pairs[k + 1][0])
            u = s.get("medial" if before and after else "final" if before else "initial" if after else "isolated", u)
        out.append(u + marks)
    return "".join(out)


_FLIP = str.maketrans("()[]{}«»<>", ")(][}{»«><")


def runs(line: str) -> list[tuple[bool, str]]:
    """Pieces of one printed line from left to right: (is it Arabic, text). The line itself reads from right to left."""
    parts = re.findall("[A-Za-zÀ-ɏ0-9\u0660-\u0669](?:[^\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]*[A-Za-zÀ-ɏ0-9\u0660-\u0669%€$])?|[^A-Za-zÀ-ɏ0-9\u0660-\u0669]+", line)
    out = []
    for p in reversed(parts):
        if re.match("[A-Za-zÀ-ɏ0-9\u0660-\u0669]", p):
            out.append((False, p))
            continue
        shaped = re.sub("[\u0621-\u065f\u0670-\u06d3]+", lambda m: join(m[0]), p)
        units = re.findall("[^\u064b-\u065f\u0670][\u064b-\u065f\u0670]*", shaped)
        out.append((True, "".join(u[0].translate(_FLIP) + u[1:] for u in reversed(units))))
    return out
