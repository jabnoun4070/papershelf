"""Mistakes in a text: what is wrong, what would be right, and why. English, French and Arabic.

Three layers: rules of our own (always there, below), a checker for each language that the reader can add (Harper for
English runs in the page, Grammalecte and an Arabic word list run in a small program of their own), and on request the
mind of the spirit. Everything runs on this computer, except LanguageTool when the reader switches it on.
Every issue is {a, b, from, give, kind, say, sure, by}: the place, the wrong words, the proposals, and whether it may be applied without a look.
"""
from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from . import eyes, locker, vault
from .metadata import fold

HERE = Path(__file__).parent
FROM = "https://raw.githubusercontent.com/jabnoun4070/papershelf/main/packs/"
PACKS = {"en": {"file": "pen-en-3.2.0.zip", "size": 8395041, "sha": "3cfc1e3d05a07b6e515951a94dd62e63909c5739269fa427dfeb97262d7c7d9c", "name": "Harper", "need": "harper_wasm_slim_bg.wasm", "licence": "Apache 2.0", "home": "https://writewithharper.com"},
         "fr": {"file": "pen-fr-2.1.2.zip", "size": 2005805, "sha": "8b0216b9e02012130164027fe9606d15e48afc734e435abd20a87275d22ed0e6", "name": "Grammalecte", "need": "grammalecte/__init__.py", "licence": "GPL 3", "home": "https://grammalecte.net"},
         "ar": {"file": "pen-ar-3.2.zip", "size": 2330813, "sha": "58ce0122cecfd01de7ad05ba00e53f750c88c07a532f445646149be22493c6cf", "name": "Ayaspell", "need": "ar.dic", "licence": "GPL, LGPL or MPL", "home": "https://ayaspell.sourceforge.net"}}
REST = 240
KINDS = ("grammar", "spelling", "signs", "style", "word")
LOCK = threading.RLock()


# ---------- the parts that can be added ----------
def home(lang="") -> Path:
    return eyes.home().parent / "pen" / lang


def here(lang) -> bool:
    return lang in PACKS and (home(lang) / PACKS[lang]["need"]).is_file()


def stale(lang) -> bool:
    """It is here, but the program has a newer one now. Before 1.11 nothing was written down, and those are still the current ones."""
    p = home(lang) / "pack.txt"
    return here(lang) and p.is_file() and p.read_text(encoding="utf-8").strip() != PACKS[lang]["file"]


def fetch(langs, step) -> str:
    langs = [x for x in langs if x in PACKS and (not here(x) or stale(x))]
    whole, done = sum(PACKS[x]["size"] for x in langs), 0
    for x in langs:
        p = PACKS[x]
        home().mkdir(parents=True, exist_ok=True)
        pack = home() / p["file"]
        eyes.download(FROM + p["file"], pack, p["size"], lambda n, d=done: step((d + n) // 100_000 / 10, whole // 100_000 / 10), sha256=p["sha"])
        new = home(x + ".new")
        shutil.rmtree(new, ignore_errors=True)
        with zipfile.ZipFile(pack) as z:
            z.extractall(new)
        (new / "pack.txt").write_text(p["file"], encoding="utf-8")
        shutil.rmtree(home(x), ignore_errors=True)
        os.replace(new, home(x))
        pack.unlink(missing_ok=True)
        done += p["size"]
    return "The checkers are ready."


class Helper:
    """The program that holds Grammalecte or the Arabic words. It sleeps when nobody writes."""

    def __init__(self, lang):
        self.lang, self.proc, self.lock, self.used, self.seen = lang, None, threading.Lock(), 0.0, {}
        atexit.register(self.stop)

    def ask(self, t):
        k = json.dumps(t)
        with self.lock:
            if k in self.seen:
                return self.seen[k]
            for again in (0, 1):
                try:
                    self._wake()
                    self.used = time.monotonic()
                    self.proc.stdin.write(json.dumps({"t": t}).encode() + b"\n")
                    self.proc.stdin.flush()
                    r = json.loads(self.proc.stdout.readline() or b"null")
                    self.used = time.monotonic()
                    if r is None:
                        raise OSError("ended")
                    break
                except (OSError, ValueError):
                    self.stop()
                    if again:
                        raise ValueError("The checker stopped. Try again.") from None
            got = r.get("ok") or []
            if len(self.seen) > 4000:
                self.seen.clear()
            self.seen[k] = got
            return got

    def _wake(self):
        if self.proc and self.proc.poll() is None:
            return
        more = {"creationflags": 0x08000000 | 0x00004000} if sys.platform == "win32" else {}
        self.proc = subprocess.Popen([sys.executable, "-I", str(HERE / "pen_helper.py"), self.lang, str(home(self.lang))], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, **more)
        if self.proc.stdout.readline().strip() != b"ready":
            raise OSError("not ready")
        threading.Thread(target=self._watch, args=(self.proc,), daemon=True).start()

    def _watch(self, p):
        while p.poll() is None:
            time.sleep(10)
            if time.monotonic() - self.used > REST and self.lock.acquire(blocking=False):
                try:
                    self.stop()
                finally:
                    self.lock.release()
                return

    def stop(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            p.kill()
            p.wait()
        for s in (p.stdin, p.stdout) if p else ():
            try:
                s.close()
            except OSError:
                pass


HELP = {"fr": Helper("fr"), "ar": Helper("ar")}


# ---------- what the reader decided ----------
def state(out) -> dict:
    d = vault.load(Path(out) / "pen.json", {})
    return {"words": d.get("words") or [], "off": d.get("off") or [], "online": bool(d.get("online")), "server": d.get("server") or "", "dialect": d.get("dialect") if d.get("dialect") in ("american", "british") else "any", "live": d.get("live") is not False}


def keep(out, **k) -> dict:
    with LOCK:
        d = {**state(out), **k}
        d["words"] = sorted({" ".join(str(w).split())[:60] for w in d["words"] if str(w).strip()})[:5000]
        vault.save(Path(out) / "pen.json", d)
        return d


def about(out) -> dict:
    return {**state(out), "packs": [{"lang": k, "here": here(k), **{x: p[x] for x in ("name", "size", "licence", "home")}} for k, p in PACKS.items()], "key": "languagetool" in locker.about(out)}


# ---------- what is not prose ----------
KEEP_OUT = re.compile(r"```.*?(?:```|$)|`[^`\n]+`|\$\$.+?\$\$|\$(?=\S)[^$\n]+?(?<=\S)\$|!?\[[^\]\n]*\]\([^)\n]*\)|\[(?:-?@[\w:.-]+(?:\s*[;,]\s*)?)+[^\]\n]*\]|\[\d+(?:\s*[,–-]\s*\d+)*\]|https?://\S+|www\.\S+|\S+@\S+\.\w+|<[^<>\n]{1,200}>|\ufffc", re.S)
TEX = re.compile(r"(?<!\\)%.*|\\begin\{(equation|align|gather|multline|verbatim|lstlisting|tabular|tikzpicture)\*?\}.*?\\end\{\1\*?\}|\\(?:cite\w*|ref|eqref|autoref|label|includegraphics|input|include|usepackage|documentclass|bibliography\w*|url|href|begin|end|vspace|hspace)\*?(?:\[[^\]]*\])*\{[^}]*\}(?:\{[^}]*\})?|\\\[.*?\\\]|\\\(.*?\\\)|\\[a-zA-Z]+\*?(?:\[[^\]]*\])?|\\.|[{}~&]", re.S)


def masked(t: str, tex=False) -> str:
    """The same length, with what is not prose covered: signs become spaces, formulas and links one quiet word."""
    t = t.replace("\u00a0", " ").replace("\u202f", " ") if tex is None else t

    def cover(m):
        s = m[0]
        if s[0] in "[" and "](" not in s or tex and re.match(r"\\(?:cite|label|vspace|hspace|begin|end|[a-zA-Z]+\*?$)|[{}~&%]", s):
            return " " * len(s)
        if (k := re.match(r"!?\[([^\]\n]*)\]\(", s)) and s[0] != "!":       # the words of a link are prose
            return " " + k[1] + " " * (len(s) - len(k[1]) - 1)
        return "X" * len(s)
    if tex:
        t = TEX.sub(cover, t)
    t = KEEP_OUT.sub(cover, t)
    t = re.sub(r"(?m)^\s{0,3}(?:#{1,6}|>|[-*+]|\d{1,3}[.)])(?=\s)", lambda m: " " * len(m[0]), t)
    return re.sub(r"\*\*|__|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w)", lambda m: " " * len(m[0]), t)


# ---------- our own rules: English as people write it who learnt it after French or Arabic ----------
MANY = set("people children men women data police mice feet teeth criteria phenomena media algorithms".split())
ONE_S = set("analysis basis thesis hypothesis synthesis diagnosis crisis emphasis axis parenthesis corpus consensus virus campus bias bus gas lens news series species means physics mathematics statistics politics linguistics economics ethics dynamics robotics electronics status focus this its his us is was has as thus always perhaps besides plus yes less canvas atlas chaos kudos texas paris apparatus headquarters whereas afterwards towards hers ours yours theirs others does".split())
ADJ = set("rich poor young old following latter former others other same first last second third majority number rest two three four five six seven eight nine ten best worst above below few many remaining unemployed elderly dead living blind deaf sick french english british chinese japanese spanish dutch irish swiss staff team family group committee crew couple pair lot variety range set more most less top half quarter percent faculty press public audience government what".split())
UP = {"have": "has", "are": "is", "were": "was", "do": "does", "don't": "doesn't", "aren't": "isn't", "weren't": "wasn't", "haven't": "hasn't"}
DOWN = {v: k for k, v in UP.items()} | {v: v[:-3] + "y" if v.endswith("ies") else v[:-1] for v in "shows uses gives provides proposes presents suggests indicates improves achieves outperforms contains includes requires allows demonstrates depends remains seems applies confirms reveals makes takes helps needs works".split()}
DONE = {"finish": "finished", "propose": "proposed", "develop": "developed", "compare": "compared", "evaluate": "evaluated", "apply": "applied", "obtain": "obtained", "achieve": "achieved", "improve": "improved", "collect": "collected", "analyze": "analyzed", "analyse": "analysed", "introduce": "introduced", "observe": "observed", "create": "created", "describe": "described", "discuss": "discussed", "perform": "performed", "explore": "explored", "implement": "implemented", "receive": "received", "consider": "considered", "investigate": "investigated", "demonstrate": "demonstrated", "extract": "extracted", "compute": "computed", "select": "selected", "choose": "chosen", "write": "written", "take": "taken", "give": "given", "see": "seen", "be": "been", "go": "gone", "do": "done"}
START = r"(?:^|(?<=[.!?;:] )|(?<=[.!?;:,]  )|(?<=\bthat )|(?<=\bbecause )|(?<=\bwhen )|(?<=\bwhile )|(?<=\bwhereas )|(?<=\balthough )|(?<=\bsince )|(?<=\bbut ))"
AFTER = r"(?=\s+(?:of|for|with|in|on|to|and|or|that|which|is|are|was|were|has|have|can|will|from|by|at)\b|\s*[.,;:!?)]|\s*$)"


def many(w) -> bool:
    w = w.lower()
    return w in MANY or len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is", "'s", "ous")) and w not in ONE_S


def single(w) -> str:
    irregular = {"people": "person", "children": "child", "men": "man", "women": "woman", "mice": "mouse", "feet": "foot", "teeth": "tooth", "criteria": "criterion", "phenomena": "phenomenon"}
    low = w.lower()
    return irregular.get(low) or (w[:-3] + "y" if low.endswith("ies") and len(w) > 4 else w[:-2] if re.search(r"(?:ss|x|ch|sh)es$", low) else w[:-1])


def like(old, new) -> str:
    """The new words with the capital of the old ones."""
    return new[:1].upper() + new[1:] if old[:1].isupper() and not (len(old) > 1 and old.isupper()) else new


def _agree(m):
    w, v = m["n"], m["v"].lower()
    if w.lower() in ADJ or many(w) or w.lower().endswith("s") and w.lower() not in ONE_S:
        return None
    return m.start("v"), m.end("v"), [UP[v]], "The subject is one thing, so the verb takes its singular form."


def _agree2(m):
    w, v = m["n"], m["v"].lower()
    return (m.start("v"), m.end("v"), [DOWN[v]], "The subject is several things, so the verb takes its plural form.") if many(w) and w.lower() != "data" else None


def _those(m):
    return (m.start("d"), m.end("d"), [like(m["d"], "these")], "“This” stands before one thing, “these” before several.") if many(m["n"]) and m["n"].lower() not in ("data", "media") else None


def _each(m):
    return (m.start("n"), m.end("n"), [single(m["n"])], "After “each”, “every” or “another” the noun stays singular.") if many(m["n"]) and m["n"].lower() not in ("others", "people", "data") else None


def _one(m):
    if not many(m["n"]) or m["n"].lower() == "lots":
        return None
    return m.start(), m.end(), [f"{m['d']} {single(m['n'])}", like(m["d"], m["n"])], "“A” and “an” stand before one thing only."


def _done(m):
    return m.start("v"), m.end("v"), [DONE[m["v"].lower()]], "After “have” the verb takes its past participle."


EN = [
    (START + r"(?:The|An?|This|That|Each|Every|Our|My|His|Her|Its|Their|Your) (?P<n>[A-Za-z-]+) (?P<v>have|are|were|do|don't|aren't|weren't|haven't)\b", _agree),
    (START + r"(?:The|These|Those|Our|My|Its|Their|His|Her|Both|Many|Some|Several|Most) (?P<n>[A-Za-z-]+) (?P<v>" + "|".join(DOWN) + r")\b(?! (?:of|section|paper|table)\b)", _agree2),
    (r"\b(?P<d>this) (?P<n>[A-Za-z-]+s|people|children|data)(?= (?:is|are|was|were|has|have|can|will|must|should)\b)", _those),
    (r"\b(?:in|of|for|from|with|on|by|all) (?P<d>this) (?P<n>[A-Za-z-]+s)" + AFTER, _those),
    (r"\b(?:each|every|another) (?P<n>[A-Za-z-]+s)\b", _each),
    (r"\b(?P<d>an?) (?P<n>[A-Za-z-]+s|children|people|criteria|phenomena)" + AFTER, _one),
    (r"\b(?:have|has|had|having) (?:also |not |already |been )?(?P<v>" + "|".join(DONE) + r")\b", lambda m: _done(m) if "been " not in m[0] else None),
]
SAID = {   # wrong: (right, why)
    "en": {
        r"\b(could|should|would|must|might) of\b": (r"\1 have", "“Of” sounds like the short form of “have”, but the verb is “have”."),
        r"\bdiscuss(es|ed|ing)? about\b": (r"discuss\1", "“Discuss” takes its object without “about”."),
        r"\baccording to (?:me|us)\b": ("in my opinion", "“According to” names somebody else as the source."),
        r"\b(said|say|says) (me|us|him|them)\b": (lambda m: {"said": "told", "say": "tell", "says": "tells"}[m[1].lower()] + " " + m[2], "Say something, but tell somebody."),
        r"\bexplain(s|ed)? (me|us|him|them)\b": (r"explain\1 to \2", "Explain something to somebody."),
        r"\bdepend(s|ed|ing)? of\b": (r"depend\1 on", "In English it is “depend on”."),
        r"\bdifferent of\b": ("different from", "In English it is “different from”."),
        r"\binterested (?:by|on|to) (?=the|a|an|this|these|our|their|\w+ing\b)": ("interested in ", "In English it is “interested in”."),
        r"\bparticipate(s|d)? (?:to|at)\b": (r"participate\1 in", "In English it is “participate in”."),
        r"\bconsist(s|ed)? (?:on|by)\b": (r"consist\1 of", "In English it is “consist of” or “consist in”."),
        r"\bcomposed (?:by|from) (?=\w+ (?:parts|layers|modules|steps|blocks|stages|components))": ("composed of ", "In English it is “composed of”."),
        r"\bthe most of\b": ("most of", "“Most of” stands without “the”."),
        r"\ban other\b": ("another", "“Another” is one word."),
        r"\bin the other hand\b": ("on the other hand", "The expression is “on the other hand”."),
        r"\bin the one hand\b": ("on the one hand", "The expression is “on the one hand”."),
        r"\bdespite of\b": ("despite", "“Despite” stands alone; “in spite” takes “of”."),
        r"\bmore (better|worse|easier|faster|higher|lower|larger|smaller|bigger|simpler|stronger)\b": (r"\1", "The word is already a comparison."),
        r"\bsince ((?:\d+|two|three|four|five|several|many|some) (?:years|months|weeks|days|decades))\b": (r"for \1", "“For” goes with a length of time, “since” with its beginning."),
        r"\b(researches|softwares|equipments|feedbacks|advices|evidences|literatures|knowledges|informations|hardwares|vocabularies of|furnitures)\b": (lambda m: m[1][:-1] if not m[1].lower().startswith(("research", "vocab")) else "research" if m[1].lower() == "researches" else m[1], "This noun has no plural in English."),
        r"\bdatas\b": ("data", "“Data” is already a plural."),
        r"\bmake (?:a )?research(?:es)?\b": ("do research", "In English one does research."),
        r"\ba lots? of\b(?<=lots of)": ("a lot of", "It is “a lot of” or “lots of”."),
        r"\bpermit(s|ted)? to (?=\w+)(?!the|a|an|us|me|him|them|her)": (r"permit\1 us to ", "Somebody must be named after “permit”: permit us to see."),
        r"\bthe number of (\w+) (are|were|have)\b": (lambda m: f"the number of {m[1]} " + UP[m[2].lower()], "The number is one thing: the number of students is high."),
        r"\bthe both\b": ("both", "“Both” stands without “the”."),
        r"\bas following\b": ("as follows", "The expression is “as follows”."),
        r"\bwith respect of\b": ("with respect to", "The expression is “with respect to”."),
        r"\bspecialy\b": ("especially", "Spelling"), r"\bseperate(d|ly|s)?\b": (r"separate\1", "Spelling"), r"\brecieve(d|s|r)?\b": (r"receive\1", "Spelling"), r"\boccured\b": ("occurred", "Spelling"), r"\bperformances of (?=the model|our|the system)": ("performance of ", "This noun is mostly used in the singular."),
        r"\busefull\b": ("useful", "Spelling"), r"\bsuccessfull\b": ("successful", "Spelling"), r"\bcarefull\b": ("careful", "Spelling"), r"\bdefinately\b": ("definitely", "Spelling"), r"\benviroment(s|al)?\b": (r"environment\1", "Spelling"), r"\bparametre(s)?\b": (r"parameter\1", "Spelling"), r"\bexemple(s)?\b": (r"example\1", "Spelling"), r"\bdependant on\b": ("dependent on", "Spelling"), r"\blenght(s)?\b": (r"length\1", "Spelling"), r"\bcaracteristic(s)?\b": (r"characteristic\1", "Spelling"), r"\badress(es|ed)?\b": (r"address\1", "Spelling"), r"\bcomparaison(s)?\b": (r"comparison\1", "Spelling"), r"\bresponsable\b": ("responsible", "Spelling"), r"\bindependant(ly)?\b": (r"independent\1", "Spelling"),
    },
    "fr": {
        r"\bmalgré que\b": ("bien que", "« Malgré que » est critiqué ; on écrit « bien que » avec le subjonctif."),
        r"\bcomme même\b": ("quand même", "L’expression est « quand même »."), r"\bparmis\b": ("parmi", "« Parmi » s’écrit sans s."), r"\bhormi\b": ("hormis", "« Hormis » prend un s."),
        r"\b(connec|réflec|infl[ée]c)tion(s)?\b": (lambda m: m[1][:-1] + "xion" + (m[2] or ""), "En français, ce mot s’écrit avec un x."),
        r"\blangu?age(s)?\b(?<!langage)(?<!langages)": (r"langage\1", "En français, « langage » s’écrit sans u."),
        r"\bau niveau de la? (?=performances?|qualité)": ("quant à la ", "Tournure lourde."), r"\bsi (j|je|tu|il|elle|on|nous|vous|ils|elles)('|’| )(aurai[st]?|aurions|auriez|auraient)\b": (lambda m: f"si {m[1]}{m[2]}" + {"aurais": "avais", "aurait": "avait", "aurions": "avions", "auriez": "aviez", "auraient": "avaient"}.get(m[3].lower(), "avais"), "Après « si », on emploie l’imparfait, pas le conditionnel."),
        r"\b[éèe]x[ée]rcise(s)?\b": (r"exercice\1", "Orthographe"), r"\badresser(s)?\b(?<=\bles adressers)": (r"adresses", "Orthographe"), r"\bdévelopement(s)?\b": (r"développement\1", "Orthographe"), r"\bapartir\b": ("à partir", "S’écrit en deux mots."), r"\bmise en oeuvre\b": ("mise en œuvre", "Orthographe"), r"\baquisition\b": ("acquisition", "Orthographe"), r"\bapprentisage\b": ("apprentissage", "Orthographe"), r"\btraitment\b": ("traitement", "Orthographe"),
    },
}
AR = {"الي": "إلى", "الى": "إلى", "هاذا": "هذا", "هاذه": "هذه", "هذة": "هذه", "هاته": "هذه", "لاكن": "لكن", "ولاكن": "ولكن", "اللذي": "الذي", "اللتي": "التي", "الذى": "الذي", "التى": "التي", "فى": "في", "هى": "هي", "وهى": "وهي", "شيئ": "شيء", "انا": "أنا", "انت": "أنت", "اذا": "إذا", "فاذا": "فإذا", "واذا": "وإذا", "اي": "أي", "او": "أو", "اين": "أين", "احد": "أحد", "اخر": "آخر", "اخرى": "أخرى", "اكثر": "أكثر", "اقل": "أقل", "افضل": "أفضل", "اهم": "أهم", "ايضا": "أيضا", "ايضاً": "أيضا", "ابدا": "أبدا", "اول": "أول", "اولا": "أولا", "الاول": "الأول", "الاولى": "الأولى", "الاخر": "الآخر", "الاخرى": "الأخرى", "الان": "الآن", "لان": "لأن", "لانه": "لأنه", "لانها": "لأنها", "بان": "بأن", "اما": "أما", "كانو": "كانوا", "قالو": "قالوا", "الاشخاص": "الأشخاص", "الانسان": "الإنسان", "الاستاذ": "الأستاذ", "استاذ": "أستاذ", "امتحانات": "امتحانات", "اسئلة": "أسئلة", "اجابة": "إجابة", "الاجابة": "الإجابة", "انشاء": "إنشاء", "اضافة": "إضافة", "بالاضافة": "بالإضافة", "الاعلام": "الإعلام", "الالي": "الآلي", "لغه": "لغة", "سنه": "سنة", "جامعه": "جامعة", "الجامعه": "الجامعة", "المدرسه": "المدرسة", "مدرسه": "مدرسة", "مسالة": "مسألة", "المسالة": "المسألة", "مبدا": "مبدأ", "قراءه": "قراءة", "نتائيج": "نتائج", "إستعمال": "استعمال", "إستخدام": "استخدام", "الإستعمال": "الاستعمال", "الإستخدام": "الاستخدام", "إجتماع": "اجتماع", "الإجتماع": "الاجتماع", "إختبار": "اختبار", "الإختبار": "الاختبار", "إمتحان": "امتحان", "الإمتحان": "الامتحان", "إستنتاج": "استنتاج", "إقتراح": "اقتراح", "إكتشاف": "اكتشاف", "إعتماد": "اعتماد", "بإستخدام": "باستخدام", "بإستعمال": "باستعمال", "إنتقال": "انتقال"}
AR = {k: v for k, v in AR.items() if k != v}
OURS = set("جانفي فيفري أفريل ماي جوان جويلية أوت الإنترنت إنترنت الأنترنت واتساب فيسبوك ويندوز".split())
JAZM = {"يكون": "يكن", "تكون": "تكن", "أكون": "أكن", "نكون": "نكن", "يستطيع": "يستطع", "تستطيع": "تستطع", "أستطيع": "أستطع", "نستطيع": "نستطع", "يقوم": "يقم", "تقوم": "تقم", "نقوم": "نقم", "يعود": "يعد", "تعود": "تعد", "يقول": "يقل", "تقول": "تقل", "يزال": "يزل", "تزال": "تزل", "يستطيعون": "يستطيعوا", "يكونون": "يكونوا", "يفعلون": "يفعلوا", "يعرفون": "يعرفوا", "يصلون": "يصلوا", "يجدون": "يجدوا"}
EN = [(re.compile(p, re.I), f) for p, f in EN]
SAID = {k: [(re.compile(p, re.I), r, why) for p, (r, why) in v.items()] for k, v in SAID.items()}
AR_WORD = re.compile(r"(?<![\u0621-\u0652])(?:" + "|".join(sorted(map(re.escape, AR), key=len, reverse=True)) + r")(?![\u0621-\u0652])")
TWICE_OK = set("had that nous vous faire blah bla très very so ha on si the".split()) - {"the"}


def own(t: str, lang: str) -> list[dict]:
    """What the rules above find in a text that is already covered."""
    out = []

    def add(a, b, give, say, kind="grammar", sure=True):
        out.append({"a": a, "b": b, "give": give, "kind": kind, "say": say, "sure": sure and bool(give), "by": "rules"})
    if lang == "en":
        for p, f in EN:
            for m in p.finditer(t):
                r = f(m)
                if r:
                    add(*r)
    for p, r, why in SAID.get(lang, ()):
        for m in p.finditer(t):
            new = r(m) if callable(r) else m.expand(r)
            if new != m[0]:
                spell = why in ("Spelling", "Orthographe")
                add(m.start(), m.end(), [like(m[0], new)], "" if spell else why, "spelling" if spell else "grammar")
    if lang == "ar":
        for m in AR_WORD.finditer(t):
            add(m.start(), m.end(), [AR[m[0]]], "", "spelling")
        for m in re.finditer(r"(?<![\u0621-\u0652])(لم) (" + "|".join(JAZM) + r")(?![\u0621-\u0652])", t):
            add(m.start(2), m.end(2), [JAZM[m[2]]], "بعد «لم» يكون الفعل مجزوما.")
        for m in re.finditer(r"(?<![\u0621-\u0652])إ?نشاء الله(?![\u0621-\u0652])|(?<![\u0621-\u0652])انشاء الله", t):
            add(m.start(), m.end(), ["إن شاء الله"], "تُكتب «إن شاء» كلمتين.")
        for m in re.finditer(r"(?<![\u0621-\u0652])علي(?= ال[\u0621-\u064a]{3})", t):
            add(m.start(), m.end(), ["على"], "حرف الجر «على» ينتهي بألف مقصورة.", sure=False)
        for m in re.finditer(r"(?<![\u0621-\u0652])و (?=[\u0621-\u064a]{2})", t):
            add(m.start(), m.end(), ["و"], "تلتصق واو العطف بالكلمة التي بعدها.", "signs")
        for m in re.finditer(r"(?<=[\u0621-\u0652])\s*([,;?])(?=\s|$)", t):
            add(m.start(), m.end(), [{",": "،", ";": "؛", "?": "؟"}[m[1]]], "للعربية علاماتها: ، و؛ و؟", "signs")
    for m in re.finditer(r"(?<![\w'’-])([^\W\d_]+)( +)\1(?![\w'’-])", t, re.I):
        w = m[1].lower()
        if w not in TWICE_OK and not (w == "x" or m[1].isupper() and len(w) < 3) and "\u064b" not in w and not (w[:1].isupper() and len(w) < 2):
            add(m.start(), m.end(), [m[1]], "The word is there twice.", sure=len(w) > 1 and w not in ("tout", "peu", "jour"))
    for m in re.finditer(r"(?<=[^\s.!?:;|]) {2,}(?=[^\s|])", t):
        add(m.start(), m.end(), [" "], "One space is enough.", "signs")
    for m in re.finditer(r"(?<=[^\W\d_]) +([,.،]|[;:!?؛؟](?=\s|$))(?![.\d\w])", t):
        if lang == "fr" and m[1] in ";:!?":
            continue
        add(m.start(), m.end(), [m[1]], "No space stands before this sign.", "signs")
    for m in re.finditer(r"(?<=[^\W\d_]{2})([,;،])(?=[^\W\d_]{2})", t):
        add(m.start(), m.end(), [m[1] + " "], "A space follows this sign.", "signs")
    if lang == "fr":
        for m in re.finditer(r"(?<=[^\W\d_»)])([;!?]|:(?=\s))(?=\s|$)", t):
            add(m.start(), m.end(), ["\u00a0" + m[1]], "En français, une espace précède ce signe.", "signs")
    deep = []
    for i, c in enumerate(t):
        if c in "([":
            deep.append((i, c))
        elif c in ")]":
            if deep and "([".index(deep[-1][1]) == ")]".index(c):
                deep.pop()
            elif not re.search(r"(?:^|\s)(?:\d{1,2}|[a-zA-Z]|[ivx]+)\\?$", t[max(0, i - 5):i]):
                add(i, i + 1, [], "This bracket is not opened anywhere.", "signs")
    for i, _ in deep:
        add(i, i + 1, [], "This bracket is not closed.", "signs")
    return out


# ---------- the other checkers, in the same form ----------
FR_KIND = {"typo": "signs", "esp": "signs", "nbsp": "signs", "apos": "signs", "virg": "signs", "eepi": "signs", "tu": "signs", "maj": "signs", "minis": "signs", "num": "signs", "poncfin": "signs", "nf": "signs", "bs": "style", "pleo": "style", "eleu": "signs", "redon1": "style", "redon2": "style", "word": "word"}
EN_KIND = {"Spelling": "word", "Typo": "spelling", "Formatting": "signs", "Punctuation": "signs", "Capitalization": "signs", "Style": "style", "Enhancement": "style", "Readability": "style", "Redundancy": "style", "WordChoice": "style", "Regionalism": "style", "Nonstandard": "style"}


def french(t) -> list[dict]:
    got, first = [], {}
    for e in HELP["fr"].ask(t):
        kind = FR_KIND.get(e["type"], "grammar")
        x = {"a": e["a"], "b": e["b"], "give": e["give"], "kind": kind, "say": e["say"], "sure": kind != "word" and kind != "style" and len(e["give"]) > 0 and (len(e["give"]) == 1 or not re.search(r"probable|peut-être|semble|vérifi", e["say"][:60], re.I)) and not e["say"].startswith("S’il s’agit"), "by": "Grammalecte"}
        # one mistake seen from its two ends (leur exercices: leurs, or exercice) is one issue with a second way out
        m = re.match(r"(.+)_a(\d+)_\d+$", e["rule"])
        if m and kind == "grammar":
            twin = next((y for y in first.get(m[1], []) if y["n"] != m[2] and abs(y["x"]["a"] - x["a"]) < 60 and not y["x"].get("or")), None)
            if twin:
                keep_, other = (twin["x"], x) if twin["n"] < m[2] else (x, twin["x"])
                keep_["or"] = {k: other[k] for k in ("a", "b", "give")}
                if keep_ is x:
                    got.remove(twin["x"])
                    got.append(x)
                twin["x"] = keep_
                continue
            first.setdefault(m[1], []).append({"n": m[2], "x": x})
        got.append(x)
    return got


def arabic(t) -> list[dict]:
    return [{"a": e["a"], "b": e["b"], "give": e["give"], "kind": "word", "say": "", "sure": False, "by": "Ayaspell"} for e in HELP["ar"].ask(t)]


def harper(rows) -> list[dict]:
    """What the page found with Harper: [{a, b, give, type, say}]."""
    out = []
    for e in rows if isinstance(rows, list) else []:
        try:
            kind = EN_KIND.get(e.get("type"), "grammar")
            out.append({"a": int(e["a"]), "b": int(e["b"]), "give": [str(g)[:200] for g in e.get("give") or []][:5], "kind": kind, "say": "" if str(e.get("say")).startswith("Did you mean to spell") else str(e.get("say") or "")[:300], "sure": kind in ("grammar", "spelling", "signs"), "by": "Harper"})
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return out


def language_tool(out, t: str, lang: str) -> list[dict]:
    """LanguageTool, on its public server or one of the reader. Only when it was switched on: the text leaves this computer."""
    s = state(out)
    url = (s["server"].rstrip("/") + "/v2/check") if s["server"] else "https://api.languagetool.org/v2/check"
    q = {"text": t, "language": {"en": "en-GB" if s["dialect"] == "british" else "en-US", "fr": "fr", "ar": "ar"}.get(lang, "auto")}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, urllib.parse.urlencode(q).encode(), {"Accept": "application/json", "User-Agent": "Papershelf"}), timeout=20) as r:
            d = json.load(r)
    except (OSError, ValueError) as e:
        raise ValueError("LanguageTool asks to wait a minute." if getattr(e, "code", 0) == 429 else "LanguageTool does not answer. The other checkers go on without it.") from None
    got = []
    units = [0]                                 # its places count as Java does: a sign outside the first plane is two
    for c in t:
        units.append(units[-1] + (2 if ord(c) > 0xffff else 1))
    at = {u: i for i, u in enumerate(units)}
    for m in d.get("matches") or []:
        a, b = at.get(m["offset"]), at.get(m["offset"] + m["length"])
        if a is None or b is None:
            continue
        cat = (m.get("rule") or {}).get("issueType") or ""
        kind = {"misspelling": "word", "typographical": "signs", "whitespace": "signs", "style": "style", "register": "style", "locale-violation": "style"}.get(cat, "grammar")
        got.append({"a": a, "b": b, "give": [x["value"] for x in m.get("replacements") or []][:5], "kind": kind, "say": m.get("message") or "", "sure": kind in ("grammar", "signs") and len(m.get("replacements") or []) == 1, "by": "LanguageTool"})
    return got


# ---------- all together ----------
ORDER = {"rules": 0, "Harper": 1, "Grammalecte": 1, "LanguageTool": 2, "Ayaspell": 3, "mind": 4}


def language(t: str, tie="en") -> str:
    if len(re.findall(r"[\u0621-\u064a]", t)) > .4 * max(1, len(re.findall(r"[^\W\d_]", t))):
        return "ar"
    w = re.findall(r"[a-zà-ÿœ]+", t.lower())
    n = {k: sum(x in v for x in w) for k, v in {"en": WORDS_EN, "fr": WORDS_FR}.items()}
    n["fr"] += len(re.findall(r"[éèêàçùûîôœ]|\b[ldjnscmt]['’]", t.lower())) * .7
    return tie if n["en"] == n["fr"] and tie in n else max(n, key=n.get) if max(n.values()) else tie if tie in ("en", "fr") else "en"


WORDS_EN = set("the and of is for with that this are in to it we was were be by as at from have has not which their our these can or an on he she they you will would there but if when".split())
WORDS_FR = set("le les des une dans pour est que et du sur la un il elle nous vous ils elles pas ne qui avec ce cette ces sont par au aux plus ont été mais ou où je tu se si".split())


def check(out, rows: list[dict], known=lambda w: set(), online=True) -> list[dict]:
    """rows: [{t, lang, tex?, harper?}]. Returns for each its language and issues; an English one without Harper's findings also gets the covered text to show to Harper."""
    s, got, said = state(out), [], ""
    mine = {fold(w) for w in s["words"]}
    for r in rows:
        t = str(r.get("t") or "")[:60_000]
        lang = r.get("lang") if r.get("lang") in ("en", "fr", "ar") else language(t, r.get("tie") or "en")
        m = masked(t, bool(r.get("tex"))).replace("\n", " ")
        if not re.search(r"[^\W\d_]{2}", m.replace("X", "")):
            got.append({"lang": lang, "issues": []})
            continue
        l = own(m, lang)
        if lang == "fr" and here("fr"):
            l += french(m)
        elif lang == "ar" and here("ar"):
            l += arabic(m)
        elif lang == "en":
            l += harper(r.get("harper"))
        if s["online"] and online and not said:
            try:
                l += language_tool(out, m, lang)
            except ValueError as e:
                said = str(e)
        got.append({"lang": lang, "issues": sift(t, m, l, mine, known), **({"covered": m} if lang == "en" and r.get("harper") is None and here("en") else {})})
        if said:
            got[-1]["quiet"] = said
    return got


def sift(t, m, l, mine=frozenset(), known=lambda w: set()) -> list[dict]:
    """One issue for each place, the best informed one, and none in what is covered or known."""
    for x in l:
        x["from"] = t[x["a"]:x["b"]]
    l = [x for x in l if 0 <= x["a"] < x["b"] <= len(t) and (m[x["a"]:x["b"]] == x["from"]) and "XX" not in m[max(0, x["a"] - 1):x["b"] + 1] and fold(x["from"].strip()) not in mine]
    l = [x for x in l if not (x["kind"] == "signs" and not x["from"].strip() and (m[:x["b"]].strip() == "" or t[x["a"]:x["b"]] != m[x["a"]:x["b"]] or not (m[x["a"] - 1:x["a"]] == t[x["a"] - 1:x["a"]] and m[x["b"]:x["b"] + 1] == t[x["b"]:x["b"] + 1])))]
    # an unknown word with a capital inside a sentence is a name, and one with digits is a label
    l = [x for x in l if not (x["kind"] == "word" and (re.search(r"\d|[^\W\d_][A-Z]", x["from"]) or x["from"][:1].isupper() and not re.search(r"(?:^|[.!?…:]\s*|\n\s*)$", m[:x["a"]]) or x["from"] in OURS or x["a"] and m[x["a"] - 1] in "./_@#\\"))]
    for x in l:                                 # "softmax" for "soft max": a term, perhaps, and no slip
        if x["kind"] == "spelling" and x["by"] == "Harper" and x["give"] and re.sub(r"[ -]", "", x["give"][0]).lower() == x["from"].lower():
            x["kind"] = "word"
    unknown = {x["from"] for x in l if x["kind"] == "word"}
    if unknown:
        fine = known(unknown)
        l = [x for x in l if not (x["kind"] == "word" and x["from"] in fine)]
    for x in l:
        if x["from"][:1].isupper() and not x["from"].isupper():
            x["give"] = [like(x["from"], g) for g in x["give"]]
        elif x["from"].isupper() and len(x["from"]) == 1 and x["b"] < len(t) and t[x["b"]] == " ":      # A apple, not AN
            x["give"] = [like("Aa", g.lower()) for g in x["give"]]
        x["give"] = [g for g in dict.fromkeys(x["give"]) if g != x["from"]]
        if x["kind"] == "word":
            soft = lambda w: re.sub("[أإآ]", "ا", w).replace("ة", "ه").replace("ى", "ي")
            if x["by"] == "Ayaspell" and x["give"] and soft(x["give"][0]) == soft(x["from"]):      # only a hamza or the last letter
                x["kind"], x["sure"] = "spelling", sum(soft(g) == soft(x["from"]) for g in x["give"]) == 1
                continue
            near = x["give"] and " " not in x["give"][0] and x["from"].islower() and len(x["from"]) > 4 and off(x["from"], x["give"][0]) == 1 and x["by"] != "Ayaspell"
            x["kind"], x["sure"] = ("spelling", True) if near else ("word", False)
        x["sure"] = bool(x["sure"] and x["give"])
    out, end = [], -1
    for x in sorted(l, key=lambda x: (ORDER.get(x["by"], 9), x["kind"] == "style", x["a"])):
        if not any(x["a"] < y["b"] and y["a"] < x["b"] for y in out):
            out.append(x)
    return sorted(out, key=lambda x: x["a"])


def off(a, b) -> int:
    """How many slips lie between two words; two neighbours that changed places are one slip."""
    if abs(len(a) - len(b)) > 2:
        return 9
    d = [[i + j if not i * j else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def between(old: str, new: str, by="mind", why="") -> list[dict]:
    """The issues that lead from one text to another, word by word."""
    import difflib
    a, b = re.findall(r"\s+|[^\W_]+|.", old, re.S), re.findall(r"\s+|[^\W_]+|.", new, re.S)
    at = [0]
    for x in a:
        at.append(at[-1] + len(x))
    out = []
    for tag, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        put = "".join(b[k:l])
        if i == j:                              # words that are added take a neighbour with them, so that there is something to point at
            i, put = (i - 1, a[i - 1] + put) if i else (i, put)
            j = i + 1
            put = put if at[i] < at[j] and put.startswith(a[i]) else put + (a[i] if i < len(a) else "")
        if i < len(a):
            out.append({"a": at[i], "b": at[min(j, len(a))], "from": old[at[i]:at[min(j, len(a))]], "give": [put], "kind": "grammar", "say": why, "sure": False, "by": by})
    return out


def apply(t: str, l: list[dict]) -> str:
    end = len(t) + 1
    for x in sorted(l, key=lambda x: -x["a"]):
        if x["give"] and x["b"] <= end:
            t, end = t[:x["a"]] + x["give"][0] + t[x["b"]:], x["a"]
    return t


# ---------- the whole text ----------
def whole(t: str) -> list[dict]:
    """What only shows when all of it is read: one word written in several ways, short names that are never explained."""
    out, m = [], masked(t)
    low = m.lower()
    one = set(re.findall(r"(?<![\w-])[^\W\d_]{5,}(?![\w-])", low))
    pairs = {(x[1], x[2], x[3]) for x in re.finditer(r"(?<![\w-])(?=([^\W\d_]{2,})([- ])([^\W\d_]{3,})(?![\w-]))", low)}
    for k in dict.fromkeys(a + b for a, sign, b in sorted(pairs) if sign == "-" or a + b in one):
        a, b = next((a, b) for a, _, b in sorted(pairs) if a + b == k)
        f = {w: len(re.findall(rf"(?<![\w-]){re.escape(w)}(?![\w-])", low)) for w in (k, f"{a}-{b}", f"{a} {b}")}
        f = {w: n for w, n in f.items() if n}
        if len(k) > 6 and len(f) > 1:
            out.append({"what": "forms", "words": sorted(f.items(), key=lambda x: -x[1]), "best": max(f, key=f.get)})
    short = {}
    for w in re.finditer(r"(?<![\w-])([A-Z][A-Za-z]*[A-Z][A-Za-z]*)s?(?![\w-])", m):
        if 1 < len(w[1]) < 8 and set(w[1]) != {"X"} and sum(c.isupper() for c in w[1]) > 1:
            short.setdefault(w[1], []).append(w.start())
    for w, l in short.items():
        told = [x.start() for x in re.finditer(rf"\(\s*{w}s?\s*[),;]", m)]
        if not told and len(l) > 1 and w not in ("USA", "UK", "PDF", "ID", "OK", "TV", "EU", "UN", "PC", "CPU", "GPU", "HTML", "URL", "DOI"):
            out.append({"what": "short", "word": w, "n": len(l)})
        elif told and l[0] < told[0] - 1:
            out.append({"what": "late", "word": w, "n": len(l)})
        elif len(told) > 1:
            out.append({"what": "again", "word": w, "n": len(told)})
    return out[:40]


def terms(out, words) -> set:
    """Which of these words stand in at least three books of the library: the terms of the reader's own field are no mistakes."""
    from .search import Index
    from .search import words as cut
    fine = set()
    try:
        with Index(Path(out)) as i:
            for w in list(words)[:300]:
                c = cut(w)
                if len(c) == 1 and len(i.db.execute("SELECT DISTINCT id FROM t WHERE t MATCH ? LIMIT 3", (f'"{c[0]}"',)).fetchall()) > 2:
                    fine.add(w)
    except Exception as e:                      # a library without its search part only loses this help
        print(f"The terms could not be looked up: {type(e).__name__}", flush=True)
    return fine


# ---------- a Word file, corrected in its own look ----------
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
IN_WORD = ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml")


def _paras(root):
    """Each paragraph with its letters: [(paragraph, text, [(w:t, place in it)...])]. What is no text counts as one covered sign."""
    for p in root.iter(W + "p"):
        text, at = [], []
        for e in p.iter():
            if e is p or not isinstance(e.tag, str):
                continue
            own_ = next((a for a in e.iterancestors(W + "p")), None)
            if own_ is not p or any(a.tag in (W + "del", W + "moveFrom", W + "instrText") or a.tag.endswith("}Fallback") for a in e.iterancestors()):
                continue
            if e.tag == W + "t":
                for i, c in enumerate(e.text or ""):
                    text.append(c)
                    at.append((e, i))
            elif e.tag in (W + "tab", W + "br", W + "cr") and e.getparent().tag == W + "r":
                text.append(" ")
                at.append(None)
            elif e.tag.endswith("}oMath") or e.tag in (W + "drawing", W + "footnoteReference", W + "sym"):
                text.append("\ufffc")
                at.append(None)
        yield p, "".join(text), at


def _word_parts(path):
    from lxml import etree
    safe = etree.XMLParser(resolve_entities=False, no_network=True)
    try:
        z = zipfile.ZipFile(path)
        names = z.namelist()
        if "word/document.xml" not in names:
            raise ValueError("This is not a Word file (.docx).")
        return z, {n: etree.fromstring(z.read(n), safe) for n in IN_WORD if n in names}
    except (zipfile.BadZipFile, etree.XMLSyntaxError, KeyError) as e:
        raise ValueError("This Word file could not be opened. It may be damaged or locked with a password.") from e


def word_read(path) -> list[dict]:
    z, roots = _word_parts(path)
    z.close()
    out = []
    for n, root in roots.items():
        for i, (p, text, _) in enumerate(_paras(root)):
            st = p.find(f"{W}pPr/{W}pStyle")
            if text.strip(" \ufffc"):
                out.append({"p": f"{IN_WORD.index(n)}.{i}", "t": text, "head": st is not None and bool(re.match(r"(?i)heading|titre|title", st.get(W + "val") or ""))})
    return out


def word_write(path, target, edits: list[dict], tracked=True, who="Papershelf") -> int:
    """The same file with the corrections: as changes that Word shows and lets accept or refuse, or simply made. edits: [{p, a, b, from, to}]."""
    import copy
    import datetime as dt

    from lxml import etree
    z, roots = _word_parts(path)
    todo, n, now = {}, 0, dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for e in edits:
        todo.setdefault(str(e["p"]), []).append(e)
    ids = 1 + max((int(x.get(W + "id")) for r in roots.values() for x in r.iter(W + "ins", W + "del", W + "bookmarkStart") if (x.get(W + "id") or "").isdigit()), default=0)

    def cut(run, t, i):
        """Split a run before letter i of its text t; gives the run that begins there."""
        new = etree.Element(run.tag, run.attrib, nsmap=run.nsmap)
        pr = run.find(W + "rPr")
        if pr is not None:
            new.append(copy.deepcopy(pr))
        rest = etree.SubElement(new, W + "t")
        rest.text, t.text = t.text[i:], t.text[:i]
        rest.set(SPACE, "preserve")
        t.set(SPACE, "preserve")
        for x in list(t.itersiblings()):
            new.append(x)
        run.addnext(new)
        return new, rest

    for name, root in roots.items():
        for i, (_, text, at) in enumerate(list(_paras(root))):
            for e in sorted(todo.get(f"{IN_WORD.index(name)}.{i}", []), key=lambda e: -int(e["a"])):
                a, b, to = int(e["a"]), int(e["b"]), CLEAN.sub("", str(e["to"]))
                if not 0 <= a < b <= len(text) or text[a:b] != e["from"] or any(x is None for x in at[a:b]) or any(x[0].getparent().tag != W + "r" for x in at[a:b]):
                    continue
                spots = []                      # the pieces of the wrong words, each inside one w:t
                for k in range(a, b):
                    t, j = at[k]
                    if spots and spots[-1][0] is t:
                        spots[-1][2] = j + 1
                    else:
                        spots.append([t, j, j + 1])
                n += 1
                if not tracked:
                    for k, (t, x, y) in enumerate(spots):
                        t.text = t.text[:x] + (to if k == 0 else "") + t.text[y:]
                        t.set(SPACE, "preserve")
                    continue
                last = None
                for t, x, y in reversed(spots):
                    run = t.getparent()
                    if y < len(t.text) or t.getnext() is not None:
                        cut(run, t, y)
                    if x or any(q.tag != W + "rPr" for q in t.itersiblings(preceding=True)):
                        run, t = cut(run, t, x)
                    gone = etree.Element(W + "del", {W + "id": str(ids), W + "author": who, W + "date": now})
                    ids += 1
                    run.addprevious(gone)
                    gone.append(run)
                    t.tag = W + "delText"
                    last = last if last is not None else gone
                if to:
                    new = etree.Element(W + "ins", {W + "id": str(ids), W + "author": who, W + "date": now})
                    ids += 1
                    r2 = etree.SubElement(new, W + "r")
                    pr = last.find(f"{W}r/{W}rPr")
                    if pr is not None:
                        r2.append(copy.deepcopy(pr))
                    t2 = etree.SubElement(r2, W + "t")
                    t2.text = to
                    t2.set(SPACE, "preserve")
                    last.addnext(new)
    with z, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as w:
        for x in z.infolist():
            w.writestr(x, etree.tostring(roots[x.filename], xml_declaration=True, encoding="UTF-8", standalone=True) if x.filename in roots else z.read(x.filename))
    return n


CLEAN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")
