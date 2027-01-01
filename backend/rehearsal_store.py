# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Local records share the clip database, transaction, owner and space budget.

The caller holds Library.lock. Only a successful document save publishes drafts.
"""
import json
import time


class Practice:
    def __init__(self, store):
        self.store = store
        self.db = store.db
        self.db.executescript("""
            PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS practice(
                id TEXT PRIMARY KEY, kind TEXT, created INTEGER, data BLOB, source TEXT,
                png BLOB, missing INTEGER DEFAULT 0, saved INTEGER DEFAULT 0, scenario TEXT);
            CREATE TABLE IF NOT EXISTS practice_links(
                path TEXT, sha TEXT, id TEXT, PRIMARY KEY(path,id));
        """)
        self.clear()

    def clear(self):
        with self.db:
            self.db.execute("DELETE FROM practice WHERE saved=0")
        self.active = set()

    def bind(self, doc, sha):
        self.invalidate(doc)
        self.db.executemany("INSERT INTO practice_links VALUES(?,?,?)",
                            ((doc, sha, key) for key in self.active))
        self.db.executemany("UPDATE practice SET saved=1 WHERE id=?", ((k,) for k in self.active))

    def invalidate(self, doc):
        self.db.execute("DELETE FROM practice_links WHERE path=?", (doc,))

    def load(self, doc, sha):
        self.active = {k for k, in self.db.execute(
            "SELECT id FROM practice_links WHERE path=? AND sha=?", (doc, sha))}

    def revoke(self, source):
        self.db.execute("""UPDATE practice SET missing=1,png=NULL WHERE source=? OR
            scenario IN (SELECT id FROM practice WHERE source=?)""", (source, source))

    def usage(self):
        return self.db.execute(
            "SELECT coalesce(sum(length(data)+ifnull(length(png),0)),0) FROM practice").fetchone()[0]

    def put(self, key, kind, data, source=None, png=None):
        raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        if not self.store.room_for(len(raw) + len(png or b"")):
            raise OSError
        with self.db:
            self.db.execute("""INSERT INTO practice(id,kind,created,data,source,png,scenario)
                VALUES(?,?,?,?,?,?,?)""", (key, kind, int(time.time()), raw, source, png,
                                            data.get("scenario_revision")))
        self.active.add(key)

    def list(self):
        return [dict(id=k, kind=kind, created=t, size=size, missing=bool(missing), saved=bool(saved),
                     here=k in self.active, scenario_revision=scenario)
                for k, kind, t, size, missing, saved, scenario in self.db.execute(
                    """SELECT id,kind,created,length(data)+ifnull(length(png),0),missing,saved,scenario
                       FROM practice ORDER BY rowid DESC""")]

    def get(self, key, *, management=False):
        row = self.db.execute("SELECT data,kind,missing FROM practice WHERE id=?", (key,)).fetchone()
        if not row or (not management and key not in self.active):
            raise LookupError
        return dict(json.loads(row[0]), kind=row[1], missing=bool(row[2]), id=key)

    def image(self, key):
        row = self.db.execute("SELECT png FROM practice WHERE id=? AND missing=0", (key,)).fetchone()
        if key not in self.active or not row or not row[0]:
            raise LookupError
        return row[0]

    def delete(self, key):
        with self.db:
            self.db.execute("UPDATE practice SET missing=1 WHERE scenario=?", (key,))
            self.db.execute("DELETE FROM practice_links WHERE id=?", (key,))
            self.db.execute("DELETE FROM practice WHERE id=?", (key,))
        self.active.discard(key)
