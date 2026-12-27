"""A small program of its own that holds one checker: Grammalecte for French, or the Arabic word list.

It is started by pen.py, reads one line of JSON for each question, answers with one line, and is ended when nothing is asked for a while.
python -I pen_helper.py fr|ar FOLDER
"""
import json
import re
import sys


def french(folder):
    import grammalecte
    g = grammalecte.GrammarChecker("fr")
    g.getGCEngine().setOptions({"apos": False, "nbsp": False, "unit": False, "num": False, "chim": False, "mapos": False, "typo": True})
    spell = g.getSpellChecker()

    def one(t):
        out = []
        got = g.getParagraphErrors(t)
        for e in got[0]:
            out.append({"a": e["nStart"], "b": e["nEnd"], "give": list(e.get("aSuggestions") or [])[:5], "say": e.get("sMessage") or "", "type": e.get("sType") or "", "rule": e.get("sRuleId") or ""})
        for e in got[1]:
            out.append({"a": e["nStart"], "b": e["nEnd"], "give": list(next(iter(spell.suggest(e["sValue"])), []))[:5], "say": "", "type": "word", "rule": "word"})
        return out
    return one


def arabic(folder):
    import itertools

    from spylls.hunspell import Dictionary
    d = Dictionary.from_files(folder + "/ar")
    bare = re.compile("[\u064b-\u0652\u0640]")
    seen = {}

    def forms(w):
        """The usual slips first: the hamza, the closed ta, the two forms of ya, a letter written twice."""
        o = []
        for m in ("", "\u0648", "\u0641", "\u0628", "\u0644", "\u0643", "\u0627\u0644", "\u0648\u0627\u0644", "\u0628\u0627\u0644", "\u0641\u0627\u0644", "\u0643\u0627\u0644", "\u0644\u0644"):
            if w.startswith(m) and len(w) > len(m) + 1:
                r = w[len(m):]
                if r[0] in "\u0627\u0623\u0625\u0622":
                    o += [m + x + r[1:] for x in "\u0623\u0625\u0622\u0627"]
        for x in [w, *o]:
            if x[-1] == "\u0647":
                o.append(x[:-1] + "\u0629")
            if x[-1] == "\u0629":
                o.append(x[:-1] + "\u0647")
            if x[-1] == "\u0649":
                o.append(x[:-1] + "\u064a")
            if x[-1] == "\u064a":
                o.append(x[:-1] + "\u0649")
        o += [w.replace("\u0626", "\u0624"), w.replace("\u0624", "\u0626"), w.replace("\u0621", "\u0626"), re.sub(r"(.)\1", r"\1", w), w.replace("\u0636", "\u0638"), w.replace("\u0638", "\u0636")]
        return [x for x in dict.fromkeys(o) if x != w]

    def look(w):
        b = bare.sub("", w)
        if b not in seen:
            if d.lookup(b):
                seen[b] = None
            else:
                got = [x for x in forms(b) if d.lookup(x) and not re.match("(?:[\u0648\u0641\u0628\u0643])?[\u0623\u0622\u0625]\u0644", x)][:4]
                if not got and len(b) < 13:
                    got = [x for x in itertools.islice(d.suggest(b), 12) if " " not in x and not re.match("[\u0623\u0622\u0625]\u0644", x)][:4]
                seen[b] = got
        return seen[b]

    def one(t):
        if isinstance(t, list):
            return [look(w) is None for w in t]
        out = []
        for m in re.finditer("[\u0621-\u0652]{2,}", t):
            got = look(m[0])
            if got is not None:
                out.append({"a": m.start(), "b": m.end(), "give": got, "say": "", "type": "word", "rule": "word"})
        return out
    return one


if __name__ == "__main__":
    sys.path.insert(0, sys.argv[2])
    sys.dont_write_bytecode = True
    ask, tell = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr                     # nothing else may write into the answers
    check = {"fr": french, "ar": arabic}[sys.argv[1]](sys.argv[2])
    tell.write(b"ready\n")
    tell.flush()
    for line in ask:
        try:
            r = {"ok": check(json.loads(line)["t"])}
        except Exception as e:
            r = {"bad": type(e).__name__}
        tell.write(json.dumps(r).encode() + b"\n")
        tell.flush()
