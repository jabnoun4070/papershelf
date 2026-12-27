"""Full-text search kept in one SQLite file, so large folders stay fast."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .arabic import RTL, root
from .metadata import fold
from .store import Store, connect

COMMON = set("a an the of in on at to for from by with and or is are was were be that this it as we le la les un une des du de et en "
             "dans sur pour par est que qui".split())


def words(s: str) -> list[str]:
    return re.findall(r"[^\W_]+", fold(s))


def stem(w: str) -> str:
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and re.search(r"(ches|shes|sses|xes)$", w):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not re.search(r"(ss|us|is)$", w):
        return w[:-1]
    return w


def _look(body: str) -> str:
    """What is searched: the folded text, then the short form of its Arabic words."""
    t = fold(body)
    short = [r for w in re.findall(r"[^\W_]+", t) if (r := root(w)) != w] if RTL.search(t) else ()
    return f"{t} {' '.join(short)}" if short else t


def _one_off(a: str, b: str) -> bool:
    """One letter replaced, missing or added."""
    if len(a) > len(b):
        a, b = b, a
    k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), len(a))
    return a[k + (len(a) == len(b)):] == b[k + 1:]


class Index:
    """The search part of the library file."""

    def __init__(self, out: Path):
        self.db, self.own = (out.db, False) if isinstance(out, Store) else (connect(Path(out)), True)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        if self.own:
            if a[0] is None:
                self.db.commit()
            self.db.close()

    def stamps(self) -> dict:
        return {i: s for i, s in self.db.execute("SELECT id, stamp FROM cards") if s}

    def _delete(self, pid, only_card=False):
        q = "SELECT n FROM rows WHERE id = ?" + (" AND card" if only_card else "")
        self.db.execute("DELETE FROM names WHERE rowid IN (SELECT n FROM rows WHERE id = ? AND card)", (pid,))
        self.db.execute(f"DELETE FROM t WHERE rowid IN ({q})", (pid,))
        self.db.execute("DELETE FROM rows WHERE id = ?" + (" AND card" if only_card else ""), (pid,))

    def _insert(self, rows, pid, card=0):
        n = (self.db.execute("SELECT max(n) FROM rows").fetchone()[0] or 0) + 1
        self.db.executemany("INSERT INTO t(rowid, look, body, id, kind, i, page, ref) VALUES (?,?,?,?,?,?,?,?)", [(n + k, _look(r[0]), *r) for k, r in enumerate(rows)])
        self.db.executemany("INSERT INTO rows VALUES (?,?,?,?)", [(n + k, pid, card, r[5]) for k, r in enumerate(rows)])
        return n

    def remove(self, pid: str) -> None:
        if not self.db.execute("SELECT 1 FROM cards WHERE id = ?", (pid,)).fetchone():
            return
        self._delete(pid)
        self.db.execute("DELETE FROM cards WHERE id = ?", (pid,))

    def card(self, m: dict, own: dict | None = None, said="") -> None:
        """The title page of a document, including what the reader changed. Written only when something changed."""
        m = {**m, **{k: v for k, v in (own or {}).items() if v}}
        file = m.get("file") or ""
        body = " ".join([m["title"], m["title"], " ".join(m["authors"]), " ".join(m.get("keywords") or []), " ".join(m.get("suggested") or []),
                         " ".join(m.get("tags") or []), m.get("subject") or "", m.get("kind") or "", str(m.get("year") or ""), m.get("abstract") or "", m.get("note") or "",
                         re.sub(r"[\W_]+", " ", Path(file).stem), said])
        now = body + "\n" + file
        old = self.db.execute("SELECT card FROM cards WHERE id = ?", (m["id"],)).fetchone()
        if old and old[0] == now:
            return
        if old and old[0]:
            self._delete(m["id"], True)
        n = self._insert([(body, m["id"], "paper", 0, 1, 0)], m["id"], 1)
        self.db.execute("INSERT INTO names(rowid, path, id) VALUES (?,?,?)", (n, fold("\n".join([file, *(m.get("copies") or [])])), m["id"]))
        self.db.execute("INSERT INTO cards VALUES (?,'',?) ON CONFLICT(id) DO UPDATE SET card = excluded.card", (m["id"], now))

    def again(self, pid: str, own: dict, said="") -> None:
        """After the reader changed something: write the title page again from what the library knows."""
        got = self.db.execute("SELECT meta, extra FROM docs WHERE id = ?", (pid,)).fetchone()
        if got:
            self.card({**json.loads(got[0]), **json.loads(got[1] or "{}")}, own, said)

    def add(self, m: dict, passages: list, stamp: str) -> None:
        self.remove(m["id"])
        rows = [(f"{t['s']} " + " ".join(x[4] for x in t["l"]), m["id"], "text", i, t["p"], t.get("r", 0)) for i, t in enumerate(passages)]
        rows += [(f"{x['caption']} {x['caption']} {x.get('text', '')}", m["id"], x["kind"], i, x["page"], 0) for i, x in enumerate(m["items"])]
        self._insert(rows, m["id"])
        self.db.execute("INSERT INTO cards VALUES (?,?,'')", (m["id"], stamp))

    def _rows(self, q, limit, only=None):
        ids = f" AND r.id IN ({','.join('?' * len(only))})" if only else ""
        best = self.db.execute("SELECT t.rowid, bm25(t) * (CASE WHEN r.ref THEN 0.35 ELSE 1 END) * (CASE WHEN r.card THEN 1.6 ELSE 1 END) AS s FROM t JOIN rows r ON r.n = t.rowid "
                               f"WHERE t MATCH ?{ids} ORDER BY s LIMIT ?", (q, *(only or ()), limit)).fetchall()
        rows = {r[0]: r for r in self.db.execute(f"SELECT rowid, id, kind, i, page, substr(body, 1, 2400) FROM t WHERE rowid IN ({','.join('?' * len(best))})", [n for n, _ in best])}
        return [{"id": r[1], "kind": r[2], "i": r[3], "page": r[4], "body": r[5], "score": round(-s, 3)} for n, s in best for r in [rows[n]]]

    def _nearly(self, t: str) -> list[str]:
        """Words of the library that differ from a long Arabic word by one letter: what a scan often gets wrong."""
        t = root(t)
        if len(t) < 5 or not RTL.match(t):
            return []
        self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.vocab USING fts5vocab(main, t, row)")
        got = self.db.execute("SELECT term FROM temp.vocab WHERE term >= ? AND term < ? AND length(term) BETWEEN ? AND ?", ("\u0621", "\u06d4", len(t) - 1, len(t) + 1))
        return [w for w, in got if w != t and _one_off(w, t)][:20]

    def _spelled(self, t: str) -> str:
        """The word itself when a book has it, or the nearest word of the library."""
        if len(t) < 4 or t.isdigit() or self.db.execute("SELECT 1 FROM t WHERE t MATCH ? LIMIT 1", (f'"{t}"*',)).fetchone():
            return t
        import difflib
        self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.vocab USING fts5vocab(main, t, row)")
        got = {w: n for w, n in self.db.execute("SELECT term, cnt FROM temp.vocab WHERE length(term) BETWEEN ? AND ? AND term GLOB '[a-z]*'", (len(t) - 2, len(t) + 2)) if w[0] == t[0] or w[1:3] == t[1:3]}
        near = difflib.get_close_matches(t, got, 5, .78)
        return max(near, key=lambda w: (round(difflib.SequenceMatcher(None, t, w).ratio(), 1), got[w])) if near else t

    def find(self, query: str, limit=250) -> list[dict]:
        rows = self._find(query, limit)
        terms = [stem(w) for w in words(query) if w not in COMMON][:12]
        if '"' not in query and not any(RTL.match(t) for t in terms) and (not rows or all(r.get("some") for r in rows)):
            fixed = [self._spelled(t) for t in terms]
            if fixed != terms:                  # a word no book has: the nearest word that is there
                extra = [r for r in self._find(" ".join(fixed), limit) if not r.get("some")]
                if extra:
                    return [{**r, "near": True, "score": round(r["score"] * .6, 3)} for r in extra]
        if '"' in query or not any(RTL.match(t) for t in terms):
            return rows
        sure = {r["id"] for r in rows if not r.get("some")}
        parts, more = [], False
        for t in terms:
            near = self._nearly(t)
            more = more or bool(near)
            parts.append("(" + " OR ".join(f'"{f}"' + "*" * (len(f) > 2) for f in dict.fromkeys([t, root(t), *near])) + ")")
        if more:
            extra = [{**r, "near": True, "score": round(r["score"] * .6, 3)} for r in self._rows(" AND ".join(parts), limit) if r["id"] not in sure]
            if extra:
                rows = [r for r in rows if not r.get("some")] + extra
        return rows

    def meaning(self, query: str, skip=(), out=None, limit=40) -> list[dict]:
        """Files that say the same with other words, or in another language. Each row tells which words stood for which."""
        from .meaning import words as known
        own = [w for w in words(query) if w not in COMMON]
        if '"' not in query and own and not any(RTL.match(w) for w in own) and any(self._spelled(stem(w)) != stem(w) for w in own):
            query = " ".join(w if self._spelled(stem(w)) == stem(w) else self._spelled(stem(w)) for w in own)
        ideas = known(out).ideas(query, COMMON)[:8]
        if '"' in query or not any(i["like"] for i in ideas):
            return []

        def form(w, own):
            parts = re.findall(r"[^\W_]+", fold(w))
            if not parts:
                return []
            if len(parts) > 1:
                return ['"' + " ".join(parts) + '"', *(['"' + " ".join(root(p) for p in parts) + '"'] if RTL.search(w) else [])]
            p = root(parts[0]) if RTL.match(parts[0]) else stem(parts[0])
            return [f'"{x}"' + "*" * (len(x) > (3 if own else 5 if not RTL.match(x) else 3)) for x in dict.fromkeys([parts[0], p])]
        best: dict = {}
        for n, i in enumerate(ideas):
            forms = [f for w in [i["say"], *i["like"]][:28] for f in form(w, w == i["say"])]
            got = self._rows(" OR ".join(dict.fromkeys(forms)), 600)
            for r in got:
                if r["id"] in skip:
                    continue
                d = best.setdefault(r["id"], {"by": {}, "rows": {}})
                d["by"][n] = max(d["by"].get(n, 0), r["score"])
                q = d["rows"].setdefault((r["kind"], r["i"]), [r, 0.0, set()])
                if n not in q[2]:
                    q[2].add(n)
                    q[1] += r["score"]
        need = len(ideas) if len(ideas) < 3 else -(-len(ideas) * 2 // 3)
        done, whole = [], sum(len(d["by"]) >= need for d in best.values())
        for d in best.values():
            if len(d["by"]) < need and (whole > 7 or len(ideas) > 3 or len(d["by"]) < len(ideas) - 1):
                continue
            r, _, _ = max(d["rows"].values(), key=lambda q: (len(q[2]), q[1]))
            body, why, terms = " " + _look(r["body"]) + " ", [], []
            for i in ideas:
                if f" {fold(i['say'])}" in body or f" {stem(fold(i['say']))}" in body:
                    terms.append(fold(i["say"]))
                    continue
                hit = next((w for w in i["like"] if f" {fold(w)}" in body or f" {root(fold(w))}" in body), None)
                if hit:
                    why.append([i["say"], hit])
                    terms.append(hit)
            done.append({**r, "mean": True, "why": why, "terms": terms, "score": round(sum(d["by"].values()) * (len(d["by"]) / len(ideas)) ** 2, 3)})
        done.sort(key=lambda r: -r["score"])
        top = done[0]["score"] if done else 0
        most = whole + 5 if whole < 8 else limit
        return [r for r in done if r["score"] > (.22 if whole > 7 else .1) * top][:min(most, limit)]

    def _find(self, query: str, limit) -> list[dict]:
        """Passages with every word; then files that have them in different places; then files whose name fits; then some of the words, marked "some"."""
        phrases = [p for p in (" ".join(words(p)) for p in re.findall(r'"([^"]+)"', query)) if p]
        every = words(query)
        terms = list(dict.fromkeys(stem(w) for w in ([w for w in every if w not in COMMON] or every)))[:12]
        if not terms:
            return []

        def one(t):
            forms = [t] + ([root(t)] if root(t) != t else [])
            got = [f'"{f}"*' if len(f) > 2 else f'"{f}"' for f in forms]
            return got[0] if len(got) == 1 else f"({' OR '.join(got)})"
        parts = [one(t) for t in terms]
        exact = " AND ".join(f'"{p}"' for p in phrases)
        rows = self._rows(exact or " AND ".join(parts), limit)
        if rows or exact:
            return rows
        if len(parts) > 1:                      # each word somewhere in the same file
            both = None
            for p in parts:
                ids = {i for i, in self.db.execute("SELECT DISTINCT id FROM t WHERE t MATCH ? AND NOT ref", (p,))}
                both = ids if both is None else both & ids
                if not both:
                    break
            if both:
                return self._rows(" OR ".join(parts), limit, sorted(both)[:400])
        name = fold(query).strip()
        if len(name) > 2:                       # a part of a file name, such as "voice_2" or "cv-jih"
            ids = [i for i, in self.db.execute("SELECT DISTINCT id FROM names WHERE names MATCH ? LIMIT 60", ('"' + name.replace('"', '""') + '"',))]
            if ids:
                return [{"id": i, "kind": "paper", "i": 0, "page": 1, "body": b, "score": 1.0} for i, b in
                        self.db.execute(f"SELECT id, substr(body, 1, 2400) FROM t WHERE rowid IN (SELECT n FROM rows WHERE card AND id IN ({','.join('?' * len(ids))}))", ids)]
        return [{**r, "some": True} for r in self._rows(" OR ".join(parts), limit)] if len(parts) > 1 else []
