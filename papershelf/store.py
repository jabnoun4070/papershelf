"""One SQLite file with everything the library knows: records, words and links.

It is made from the folder and from papers/, so it can be deleted at any time: the next start writes it again.
What the reader changes by hand is not here. It stays in user.json, apart from what the program finds.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

NAME = "library.db"
SCHEMA = 1
TABLES = """
CREATE TABLE IF NOT EXISTS info(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, id TEXT, size INTEGER, time INTEGER, kind TEXT);
CREATE TABLE IF NOT EXISTS failed(id TEXT PRIMARY KEY, version INTEGER, message TEXT);
CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY, stamp INTEGER, read TEXT, meta TEXT, counts TEXT, extra TEXT);
CREATE TABLE IF NOT EXISTS memo(what TEXT, id TEXT, v, PRIMARY KEY(what, id)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS links(a TEXT, b TEXT, why TEXT, power REAL, PRIMARY KEY(a, b, why)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS links_b ON links(b);
CREATE TABLE IF NOT EXISTS cards(id TEXT PRIMARY KEY, stamp TEXT, card TEXT);
CREATE TABLE IF NOT EXISTS rows(n INTEGER PRIMARY KEY, id TEXT, card INTEGER, ref INTEGER);
CREATE INDEX IF NOT EXISTS rows_id ON rows(id);
CREATE INDEX IF NOT EXISTS docs_stamp ON docs(id, stamp);
CREATE VIRTUAL TABLE IF NOT EXISTS t USING fts5(look, body UNINDEXED, id UNINDEXED, kind UNINDEXED, i UNINDEXED, page UNINDEXED, ref UNINDEXED, tokenize='unicode61 remove_diacritics 2', prefix='3 4');
CREATE VIRTUAL TABLE IF NOT EXISTS names USING fts5(path, id UNINDEXED, tokenize='trigram');
"""


def connect(out: Path) -> sqlite3.Connection:
    """Open the file. A damaged one is put aside and written again."""
    path = Path(out) / NAME
    for again in (False, True):
        db = None
        try:
            db = sqlite3.connect(path, timeout=30)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            v = db.execute("PRAGMA user_version").fetchone()[0]
            if v != SCHEMA:
                if v:
                    raise sqlite3.DatabaseError("another version")
                db.executescript(TABLES)
                db.execute(f"PRAGMA user_version={SCHEMA}")
            elif not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'docs_stamp'").fetchone():      # libraries made before 2.27
                db.execute("CREATE INDEX IF NOT EXISTS docs_stamp ON docs(id, stamp)")
            return db
        except sqlite3.OperationalError:        # busy or not writable: not a reason to throw it away
            if db:
                db.close()
            raise
        except sqlite3.DatabaseError:
            if db:
                db.close()
            if again:
                raise
            for end in ("", "-wal", "-shm"):
                Path(f"{path}{end}").unlink(missing_ok=True)


class Store:
    """The records. Used with "with": everything is saved at the end, or nothing."""

    def __init__(self, out: Path):
        self.out = Path(out)
        self.db = connect(self.out)
        self._import()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        if a[0] is None:
            self.db.commit()
        self.db.close()

    def _import(self):
        """Libraries made before 0.8 kept these lists in separate files."""
        old, gone = self.out / "files.json", self.out / "failed.json"
        if old.exists():
            try:
                self.save_files(json.loads(old.read_text(encoding="utf-8")))
                self.save_failed({k: v["message"] for k, v in json.loads(gone.read_text(encoding="utf-8")).items()}, -1) if gone.exists() else None
                self.db.commit()
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                self.db.rollback()
            for f in (old, gone, self.out / "search.db"):
                try:
                    f.unlink(missing_ok=True)
                except OSError:                 # still open in an older window
                    pass

    # ---- the files of the folder
    def files(self) -> dict:
        return {p: {"id": i, "size": s, "time": t, "kind": json.loads(k)} for p, i, s, t, k in self.db.execute("SELECT * FROM files")}

    def save_files(self, known: dict) -> None:
        old = dict(self.db.execute("SELECT path, id || size || '.' || time || kind FROM files"))
        self.db.executemany("DELETE FROM files WHERE path = ?", [(p,) for p in old.keys() - known.keys()])
        new = [(p, v["id"], v["size"], v["time"], json.dumps(v["kind"])) for p, v in known.items() if old.get(p) != f"{v['id']}{v['size']}.{v['time']}{json.dumps(v['kind'])}"]
        self.db.executemany("INSERT OR REPLACE INTO files VALUES (?,?,?,?,?)", new)

    def failed(self) -> dict:
        return {i: (v, m) for i, v, m in self.db.execute("SELECT * FROM failed")}

    def save_failed(self, bad: dict, version: int) -> None:
        self.db.execute("DELETE FROM failed")
        self.db.executemany("INSERT INTO failed VALUES (?,?,?)", [(k, version, v) for k, v in bad.items()])

    def of_reader(self, version: int) -> None:
        now = self.db.execute("SELECT v FROM info WHERE k = 'reader'").fetchone()
        if not now or now[0] != str(version):
            for t in ("docs", "memo", "links"):
                self.db.execute(f"DELETE FROM {t}")
            self.db.execute("INSERT OR REPLACE INTO info VALUES ('reader', ?)", (str(version),))

    # ---- the documents
    def stamps(self) -> dict:
        return dict(self.db.execute("SELECT id, stamp FROM docs INDEXED BY docs_stamp"))

    def put(self, pid: str, stamp: int, data: dict, late: set | None = None) -> None:
        """late: many are put at once, and what has to be forgotten is only noted in it."""
        old = self.db.execute("SELECT read FROM docs WHERE id = ?", (pid,)).fetchone()
        if old and old[0] != data["read"]:      # read again: what was worked out from the old text is forgotten
            self.forget([pid]) if late is None else late.add(pid)
        self.db.execute("INSERT OR REPLACE INTO docs VALUES (?,?,?,?,?,(SELECT extra FROM docs WHERE id = ?))",
                        (pid, stamp, data["read"], _dump(data["meta"]), _dump(data["counts"]), pid))

    def docs(self) -> dict:
        """{id: (read, meta, extra)}"""
        return {i: (r, json.loads(m), json.loads(x) if x else {}) for i, r, m, x in self.db.execute("SELECT id, read, meta, extra FROM docs")}

    def counts(self, ids=None) -> dict:
        """The words of all documents, or of these."""
        if ids is None:
            return {i: json.loads(c) for i, c in self.db.execute("SELECT id, counts FROM docs")}
        return {i: json.loads(r[0]) for i in ids if (r := self.db.execute("SELECT counts FROM docs WHERE id = ?", (i,)).fetchone())}

    def extra(self, rows: dict) -> None:
        """What was decided by looking at the whole library: versions, project, subject."""
        have = dict(self.db.execute("SELECT id, extra FROM docs"))
        self.db.executemany("UPDATE docs SET extra = ? WHERE id = ?", [(x, i) for i, v in rows.items() if (x := _dump(v)) != have.get(i)])

    def drop(self, ids) -> None:
        ids = [(i,) for i in ids]
        self.db.executemany("DELETE FROM docs WHERE id = ?", ids)
        self.forget([i for i, in ids])

    # ---- results that never change for the same file, so they are worked out once
    def recall(self, what: str) -> dict:
        return dict(self.db.execute("SELECT id, v FROM memo WHERE what = ?", (what,)))

    def keep(self, what: str, rows: dict) -> None:
        self.db.executemany("INSERT OR REPLACE INTO memo VALUES (?,?,?)", [(what, k, v) for k, v in rows.items()])

    def forget(self, ids) -> None:
        """Everything worked out about these files: their own rows, and every pair with one of them."""
        ids = set(ids)
        if ids:
            long = {len(i) for i in ids}
            self.db.executemany("DELETE FROM memo WHERE what = ? AND id = ?", [(w, k) for w, k in self.db.execute("SELECT what, id FROM memo").fetchall() if any(p[:n] in ids for p in k.split("|") for n in long)])

    # ---- the graph
    def save_links(self, rows) -> None:
        rows = {(a, b, w): p for a, b, w, p in rows}
        old = {(a, b, w): p for a, b, w, p in self.db.execute("SELECT * FROM links")}
        self.db.executemany("DELETE FROM links WHERE a = ? AND b = ? AND why = ?", old.keys() - rows.keys())
        self.db.executemany("INSERT OR REPLACE INTO links VALUES (?,?,?,?)", [(*k, p) for k, p in rows.items() if old.get(k) != p])

    def near(self, pid: str) -> list:
        """The files one step away, with the reason."""
        return self.db.execute("SELECT b, why, power FROM links WHERE a = ? UNION SELECT a, why, power FROM links WHERE b = ? ORDER BY 3 DESC", (pid, pid)).fetchall()


class NoMemo:
    """Used where nothing has to be remembered, such as a test."""

    def recall(self, what):
        return {}

    def keep(self, what, rows):
        pass


def _dump(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))
