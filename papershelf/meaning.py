"""Words with the same meaning in English, French and Arabic, so that a question finds files written in another language.

words/words.txt is written by hand and comes first. words/more.txt.gz is made from the open wordnets (see words/LICENSE.txt)
and is only used for words that the first list does not know. The reader can add lines in words.txt of the library folder.
"""
from __future__ import annotations

import gzip
import re
import threading
from functools import lru_cache
from pathlib import Path

from .arabic import RTL, root
from .metadata import fold

HERE = Path(__file__).parent / "words"
_LOCK, _MADE = threading.Lock(), {}


@lru_cache(200_000)
def _short(w: str) -> str:
    """One form for "exams" and "exam", "الامتحانات" and "امتحان"."""
    if RTL.match(w):
        return root(w)
    for end, new, least in (("ies", "y", 5), ("aux", "al", 6), ("ches", "ch", 6), ("sses", "ss", 6), ("s", "", 4), ("x", "", 5)):
        if w.endswith(end) and len(w) >= least and not (end == "s" and re.search("(ss|us|is)$", w)):
            return w[:-len(end)] + new
    return w


@lru_cache(200_000)
def _key(phrase: str) -> str:
    return " ".join(_short(w) for w in re.findall(r"[^\W_]+", fold(phrase)))


class Words:
    def __init__(self, own: Path | None = None):
        self.lines: list[list[list[str]]] = []
        self.at: dict[str, list[int]] = {}
        files = [HERE / "words.txt"] + ([own] if own and own.is_file() else [])
        for f in files:
            for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                parts = [[re.sub(r"\s+", " ", w).strip() for w in re.split("[,،]", p) if w.strip()] for p in line.split("=")]
                if line.lstrip().startswith("#") or len(parts) < 2 or sum(map(len, parts)) < 2:
                    continue
                n = len(self.lines)
                self.lines.append(parts)
                for w in {_key(w) for p in parts for w in p}:
                    self.at.setdefault(w, []).append(n)
        self.longest = max(k.count(" ") for k in self.at) + 1
        self.more = None

    def _more(self, w: str) -> list[str]:
        if self.more is None:
            self.more = {}
            try:
                for line in gzip.decompress((HERE / "more.txt.gz").read_bytes()).decode("utf-8").splitlines():
                    a, b = line.split("\t")
                    self.more[a] = f"{self.more[a]} {b}" if a in self.more else b
            except (OSError, ValueError):
                pass
        return (self.more.get(w) or self.more.get(_short(w)) or "").split()

    def like(self, phrase: str) -> list[str]:
        """Other ways to say it, the surest first. Folded, without the phrase itself."""
        k, mine = _key(phrase), _side(phrase)
        out, seen = [], {k}
        rows = self.at.get(k) or []
        for near in (False, True):              # other languages first, then words of the same language
            for n in rows:
                for p in self.lines[n]:
                    for w in p:
                        if (_side(w) == mine) is near and _key(w) not in seen:
                            seen.add(_key(w))
                            out.append(fold(w))
        if not rows and " " not in k:
            out = [w for w in dict.fromkeys(self._more(fold(phrase))) if len(w) > 2 and _key(w) not in seen][:7]
        return out

    def ideas(self, query: str, common=frozenset()) -> list[dict]:
        """The question cut into ideas: known expressions of several words stay together."""
        ws = re.findall(r"[^\W_]+", query)
        out, k = [], 0
        while k < len(ws):
            for n in range(min(self.longest, len(ws) - k), 0, -1):
                part = " ".join(ws[k:k + n])
                if n == 1 or _key(part) in self.at:
                    break
            if n > 1 or fold(part) not in common:
                out.append({"say": part, "like": self.like(part)})
            k += n
        return out


def _side(w: str) -> str:
    return "ar" if RTL.search(w) else "la"


def words(out: Path | None = None) -> Words:
    """Loaded once; again when the reader changed the list."""
    own = Path(out) / "words.txt" if out else None
    mark = own.stat().st_mtime_ns if own and own.is_file() else 0
    with _LOCK:
        if _MADE.get(str(own), (None, None))[0] != mark:
            _MADE[str(own)] = (mark, Words(own))
        return _MADE[str(own)][1]


def names(parts: list, out: Path | None = None) -> dict:
    """For the search of file names: a few other words for each word."""
    w = words(out)
    return {p: got for p in parts if len(p) > 2 and (got := [x for x in w.like(p) if len(x) > 3][:8])}
