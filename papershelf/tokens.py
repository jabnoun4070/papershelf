"""Words cut into the pieces that a language model knows, read from its SentencePiece file (.model) in plain Python: nothing has to be installed.
Both ways of cutting are here: joining the best pair again and again (BPE), and the most likely path (unigram)."""
import heapq
import json
import struct
import unicodedata
from pathlib import Path


def _fields(b: bytes, i=0, end=None):
    """The fields of a protobuf message: (number, value)."""
    end = len(b) if end is None else end

    def number(i):
        n = s = 0
        while True:
            c = b[i]
            i += 1
            n |= (c & 127) << s
            if c < 128:
                return n, i
            s += 7
    while i < end:
        k, i = number(i)
        kind = k & 7
        if kind == 0:
            v, i = number(i)
        elif kind == 1:
            v, i = b[i:i + 8], i + 8
        elif kind == 2:
            n, i = number(i)
            v, i = b[i:i + n], i + n
        elif kind == 5:
            v, i = b[i:i + 4], i + 4
        else:
            raise ValueError("This list of pieces is damaged.")
        yield k >> 3, v


class Pieces:
    def __init__(self, file: Path):
        self.ids, self.score, self.own, self.bytes, self.unk = {}, [], set(), {}, 0
        self.bpe, self.first, self.trim, self.mend, back = False, True, True, False, False
        for n, v in _fields(Path(file).read_bytes()):
            if n == 1:
                piece, score, kind = "", 0.0, 1
                for m, w in _fields(v):
                    if m == 1:
                        piece = w.decode("utf-8", "replace")
                    elif m == 2:
                        score = struct.unpack("<f", w)[0]
                    elif m == 3:
                        kind = w
                k = len(self.score)
                self.score.append(score)
                if kind == 2:
                    self.unk = k
                elif kind == 4:                 # always one piece, whatever stands around it
                    self.ids[piece] = k
                    self.own.add(piece)
                elif kind == 6:
                    self.bytes[int(piece[3:5], 16)] = k
                elif kind == 1:
                    self.ids[piece] = k
            elif n == 2:
                for m, w in _fields(v):
                    if m == 3:
                        self.bpe = w == 2
                    elif m == 35:
                        back = bool(w)
            elif n == 3:
                for m, w in _fields(v):
                    if m == 2:
                        self.mend = len(w) > 0
                    elif m == 3:
                        self.first = bool(w)
                    elif m == 4:
                        self.trim = bool(w)
        if not self.score:
            raise ValueError("This list of pieces is damaged.")
        self.bytes = self.bytes if back else {}
        self.long = max(map(len, self.ids))
        self.ownlong = max(map(len, self.own), default=0)

    @classmethod
    def of_json(cls, file: Path):
        """The same from a tokenizer.json with the most likely path, as XLM-R and its children have it."""
        d = json.loads(Path(file).read_text(encoding="utf-8"))["model"]
        p = cls.__new__(cls)
        p.ids, p.score = {w: k for k, (w, _) in enumerate(d["vocab"]) if not (w.startswith("<") and w.endswith(">"))}, [s for _, s in d["vocab"]]
        p.own, p.bytes, p.unk, p.bpe, p.first, p.trim, p.mend, p.ownlong = set(), {}, d["unk_id"], False, True, True, True, 0
        p.long = min(20, max(map(len, p.ids)))
        return p

    def encode(self, text: str) -> list[int]:
        if self.mend:
            text = unicodedata.normalize("NFKC", text)
        if self.trim:
            text = " ".join(text.split())
        if not text:
            return []
        text = ("▁" if self.first else "") + text.replace(" ", "▁")
        out = []
        for p in self._joined(text) if self.bpe else self._likely(text):
            k = self.ids.get(p)
            if k is not None:
                out.append(k)
            elif self.bytes:
                out += [self.bytes.get(c, self.unk) for c in p.encode()]
            elif not out or out[-1] != self.unk:
                out.append(self.unk)
        return out

    def _joined(self, t: str) -> list[str]:
        s, i = [], 0                            # [piece, may it be joined]
        while i < len(t):
            n = next((n for n in range(min(self.ownlong, len(t) - i), 0, -1) if t[i:i + n] in self.own), 0)
            s.append([t[i:i + (n or 1)], not n])
            i += n or 1
        back, on = list(range(-1, len(s) - 1)), [*range(1, len(s)), -1]
        heap = []

        def pair(a, b):
            if a >= 0 and b >= 0 and s[a][1] and s[b][1] and (k := self.ids.get(s[a][0] + s[b][0])) is not None:
                heapq.heappush(heap, (-self.score[k], a, b, len(s[a][0]) + len(s[b][0])))
        for k in range(len(s) - 1):
            pair(k, k + 1)
        while heap:
            _, a, b, n = heapq.heappop(heap)
            if not s[a][0] or not s[b][0] or on[a] != b or len(s[a][0]) + len(s[b][0]) != n:
                continue
            s[a][0] += s[b][0]
            s[b][0] = ""
            on[a] = on[b]
            if on[b] >= 0:
                back[on[b]] = a
            pair(back[a], a)
            pair(a, on[a])
        return [p for p, _ in s if p]

    def _likely(self, t: str) -> list[str]:
        if not hasattr(self, "low"):
            self.low, self.top = min(self.score) - 10, max(self.score)      # low: a letter that no piece holds
        low = self.low
        best = [(0.0, 0)] + [(-1e18, 0)] * len(t)
        for i in range(len(t)):
            here, one = best[i][0], False
            for n in range(1, min(self.long, len(t) - i) + 1):
                k = self.ids.get(t[i:i + n])
                if k is None:
                    continue
                one = one or n == 1
                v = here + (n * self.top - .1 if t[i:i + n] in self.own else self.score[k])
                if v > best[i + n][0]:
                    best[i + n] = (v, i)
            if not one and here + low > best[i + 1][0]:
                best[i + 1] = (here + low, i)
        out, i = [], len(t)
        while i:
            out.append(t[best[i][1]:i])
            i = best[i][1]
        return out[::-1]
