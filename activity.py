"""Personal activity: resume positions, play history and favourites.

Unlike index.db this is user data that a rescan cannot rebuild, so it lives in
its own file. Rows are keyed by file id (derived from the path), so they follow
a file for as long as it keeps its path. A damaged file is renamed, not deleted.
"""
import sqlite3
import time

SCHEMA = 1
RESUME_MIN = 15_000        # ms. Shorter positions start from the beginning.
FINISHED_TAIL = 0.94       # Fraction watched that counts as finished.


class Activity:
    def __init__(self, path):
        self.path = path
        self.db = None
        self.open()

    def open(self):
        try:
            self.db = self.connect()
        except sqlite3.OperationalError:
            self.db = None
        except sqlite3.DatabaseError:
            stamp = int(time.time())
            self.path.replace(self.path.with_name(f"{self.path.name}.damaged-{stamp}"))
            self.db = self.connect()

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA:
            db.close()
            raise sqlite3.OperationalError("newer activity file")
        if version < SCHEMA:
            db.executescript(f"""
                CREATE TABLE IF NOT EXISTS progress(
                    fid TEXT PRIMARY KEY, position INTEGER NOT NULL, duration INTEGER NOT NULL,
                    updated INTEGER NOT NULL, finished INTEGER NOT NULL DEFAULT 0) WITHOUT ROWID;
                CREATE TABLE IF NOT EXISTS plays(
                    fid TEXT PRIMARY KEY, count INTEGER NOT NULL, last INTEGER NOT NULL) WITHOUT ROWID;
                CREATE TABLE IF NOT EXISTS favorites(
                    fid TEXT PRIMARY KEY, added INTEGER NOT NULL) WITHOUT ROWID;
                CREATE INDEX IF NOT EXISTS progress_updated ON progress(updated);
                CREATE INDEX IF NOT EXISTS plays_last ON plays(last);
                PRAGMA user_version = {SCHEMA};
            """)
        return db

    def write(self, sql, args=()):
        if not self.db:
            return False
        try:
            with self.db:
                self.db.execute(sql, args)
            return True
        except sqlite3.Error:
            return False

    def read(self, sql, args=()):
        if not self.db:
            return []
        try:
            return self.db.execute(sql, args).fetchall()
        except sqlite3.Error:
            return []

    def save_position(self, fid, position, duration):
        if duration <= 0:
            return
        finished = int(position >= duration * FINISHED_TAIL or duration - position < 20_000)
        self.write("INSERT INTO progress VALUES (?, ?, ?, ?, ?) ON CONFLICT(fid) DO UPDATE SET "
                   "position=excluded.position, duration=excluded.duration, updated=excluded.updated, "
                   "finished=excluded.finished", (fid, int(position), int(duration), int(time.time()), finished))

    def resume_at(self, fid):
        row = self.read("SELECT position, finished FROM progress WHERE fid = ?", (fid,))
        if row and not row[0][1] and row[0][0] >= RESUME_MIN:
            return row[0][0]
        return 0

    def progress(self):
        """fid -> fraction watched, for unfinished items."""
        return {fid: position / duration for fid, position, duration in
                self.read("SELECT fid, position, duration FROM progress WHERE finished = 0 AND position >= ?",
                          (RESUME_MIN,)) if duration}

    def in_progress(self, limit=40):
        return [fid for fid, in self.read("SELECT fid FROM progress WHERE finished = 0 AND position >= ? "
                                          "ORDER BY updated DESC LIMIT ?", (RESUME_MIN, limit))]

    def played(self, fid):
        self.write("INSERT INTO plays VALUES (?, 1, ?) ON CONFLICT(fid) DO UPDATE SET "
                   "count = count + 1, last = excluded.last", (fid, int(time.time())))

    def recent(self, limit=200):
        return [fid for fid, in self.read("SELECT fid FROM plays ORDER BY last DESC LIMIT ?", (limit,))]

    def play_counts(self):
        return dict(self.read("SELECT fid, count FROM plays"))

    def favorites(self):
        return [fid for fid, in self.read("SELECT fid FROM favorites ORDER BY added DESC")]

    def toggle_favorite(self, fid):
        if self.read("SELECT 1 FROM favorites WHERE fid = ?", (fid,)):
            self.write("DELETE FROM favorites WHERE fid = ?", (fid,))
            return False
        self.write("INSERT INTO favorites VALUES (?, ?)", (fid, int(time.time())))
        return True

    def forget(self, fid):
        for table in ("progress", "plays"):
            self.write(f"DELETE FROM {table} WHERE fid = ?", (fid,))

    def close(self):
        if self.db:
            self.db.close()
            self.db = None
