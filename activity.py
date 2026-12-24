"""Personal activity: resume positions, play history and favourites.

Unlike index.db this is user data that a rescan cannot rebuild, so it lives in
its own file. Rows are keyed by file id (derived from the path), so they follow
a file for as long as it keeps its path. A damaged file is renamed, not deleted.
"""
import sqlite3
import time

SCHEMA = 4                 # 1: progress, plays, favorites. 2: saved play queue. 3: reading places.
                           # 4: bookmarks and notes.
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
        if 0 < version < SCHEMA:
            # User data: keep a copy of the old file before changing its layout.
            backup = self.path.with_name(f"{self.path.name}.bak-{version}")
            if not backup.exists():
                with sqlite3.connect(backup) as copy:
                    db.backup(copy)
                copy.close()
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
                CREATE TABLE IF NOT EXISTS queue(
                    kind INTEGER NOT NULL, pos INTEGER NOT NULL, fid TEXT NOT NULL,
                    PRIMARY KEY(kind, pos)) WITHOUT ROWID;
                CREATE TABLE IF NOT EXISTS queue_place(
                    id INTEGER PRIMARY KEY CHECK(id = 0), current INTEGER NOT NULL, position INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS reading(
                    fid TEXT PRIMARY KEY, page INTEGER NOT NULL, pages INTEGER NOT NULL,
                    updated INTEGER NOT NULL) WITHOUT ROWID;
                CREATE INDEX IF NOT EXISTS reading_updated ON reading(updated);
                CREATE TABLE IF NOT EXISTS bookmarks(
                    id INTEGER PRIMARY KEY, fid TEXT NOT NULL, ms INTEGER NOT NULL,
                    label TEXT NOT NULL DEFAULT '', created INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS bookmarks_fid ON bookmarks(fid, ms);
                CREATE TABLE IF NOT EXISTS notes(
                    id INTEGER PRIMARY KEY, fid TEXT NOT NULL, ms INTEGER NOT NULL, text TEXT NOT NULL,
                    created INTEGER NOT NULL, updated INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS notes_fid ON notes(fid, ms);
                CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
                    text, content='notes', content_rowid='id', tokenize='unicode61 remove_diacritics 2');
                CREATE TRIGGER IF NOT EXISTS notes_added AFTER INSERT ON notes BEGIN
                    INSERT INTO notes_fts(rowid, text) VALUES (new.id, new.text); END;
                CREATE TRIGGER IF NOT EXISTS notes_removed AFTER DELETE ON notes BEGIN
                    INSERT INTO notes_fts(notes_fts, rowid, text) VALUES ('delete', old.id, old.text); END;
                CREATE TRIGGER IF NOT EXISTS notes_changed AFTER UPDATE OF text ON notes BEGIN
                    INSERT INTO notes_fts(notes_fts, rowid, text) VALUES ('delete', old.id, old.text);
                    INSERT INTO notes_fts(rowid, text) VALUES (new.id, new.text); END;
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

    def write_many(self, sql, rows):
        if not self.db:
            return False
        try:
            with self.db:
                self.db.executemany(sql, rows)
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

    # Play queue: kind 0 is the playing order, kind 1 the order before shuffling.

    def save_queue(self, playing, original):
        if not self.db:
            return
        try:
            with self.db:
                self.db.execute("DELETE FROM queue")
                for kind, fids in ((0, playing), (1, original)):
                    self.db.executemany("INSERT INTO queue VALUES (?, ?, ?)",
                                        ((kind, n, fid) for n, fid in enumerate(fids)))
        except sqlite3.Error:
            pass

    def save_place(self, current, position):
        self.write("INSERT INTO queue_place VALUES (0, ?, ?) ON CONFLICT(id) DO UPDATE SET "
                   "current = excluded.current, position = excluded.position", (int(current), int(position)))

    def load_queue(self):
        """(playing fids, original fids, current index, position in ms)."""
        lists = ([], [])
        for kind, fid in self.read("SELECT kind, fid FROM queue ORDER BY kind, pos"):
            if kind in (0, 1):
                lists[kind].append(fid)
        place = self.read("SELECT current, position FROM queue_place WHERE id = 0")
        current, position = place[0] if place else (0, 0)
        return lists[0], lists[1], current, position

    # Reading places: the page a document was left at (0-based), out of pages.

    def lessons(self):
        """{fid: (position, duration, finished, updated)} for every file with progress: course states."""
        return {fid: (position, duration, finished, updated) for fid, position, duration, finished, updated in
                self.read("SELECT fid, position, duration, finished, updated FROM progress")}

    def set_finished(self, fids, done):
        """Mark lessons watched (kept with their length) or unwatched (their progress forgotten)."""
        fids = list(fids)
        if not fids:
            return
        now = int(time.time())
        if done:
            self.write_many("INSERT INTO progress VALUES (?, 0, 0, ?, 1) ON CONFLICT(fid) DO UPDATE SET "
                            "finished=1, updated=excluded.updated", [(f, now) for f in fids])
        else:
            self.write_many("DELETE FROM progress WHERE fid = ?", [(f,) for f in fids])

    def save_reading(self, fid, page, pages):
        if pages > 0 and 0 <= page < pages:
            self.write("INSERT INTO reading VALUES (?, ?, ?, ?) ON CONFLICT(fid) DO UPDATE SET "
                       "page=excluded.page, pages=excluded.pages, updated=excluded.updated",
                       (fid, int(page), int(pages), int(time.time())))

    def reading_at(self, fid):
        row = self.read("SELECT page FROM reading WHERE fid = ?", (fid,))
        return row[0][0] if row else 0

    def reading(self, limit=24):
        """[(fid, fraction read)] for documents left part-way, most recent first. The first and last page
        do not count: opening a document and closing it again is not reading it."""
        return [(fid, (page + 1) / pages) for fid, page, pages in
                self.read("SELECT fid, page, pages FROM reading WHERE page > 0 AND page < pages - 1 "
                          "ORDER BY updated DESC LIMIT ?", (limit,))]

    # ---- bookmarks and notes: moments in a video, kept as user data ----

    def add_mark(self, kind, fid, ms, text):
        """A bookmark (text is its label, may be empty) or a note (text required). Returns its id or 0."""
        text = (text or "").strip()[:4000]
        if not self.db or ms < 0 or (kind == "note" and not text) or kind not in ("note", "bookmark"):
            return 0
        now = int(time.time())
        try:
            with self.db:
                if kind == "note":
                    cur = self.db.execute("INSERT INTO notes(fid, ms, text, created, updated) VALUES (?, ?, ?, ?, ?)",
                                          (fid, int(ms), text, now, now))
                else:
                    cur = self.db.execute("INSERT INTO bookmarks(fid, ms, label, created) VALUES (?, ?, ?, ?)",
                                          (fid, int(ms), text[:200], now))
            return cur.lastrowid
        except sqlite3.Error:
            return 0

    def edit_note(self, note_id, text):
        text = (text or "").strip()[:4000]
        if not text:
            return self.delete_mark("note", note_id)
        return self.write("UPDATE notes SET text = ?, updated = ? WHERE id = ?", (text, int(time.time()), note_id))

    def delete_mark(self, kind, mark_id):
        table = {"note": "notes", "bookmark": "bookmarks"}.get(kind)
        return bool(table) and self.write(f"DELETE FROM {table} WHERE id = ?", (mark_id,))

    def marks(self, fid):
        """Bookmarks and notes of one video by time: [{kind, id, ms, text}]."""
        rows = [dict(kind="bookmark", id=i, ms=ms, text=label) for i, ms, label in
                self.read("SELECT id, ms, label FROM bookmarks WHERE fid = ?", (fid,))]
        rows += [dict(kind="note", id=i, ms=ms, text=text) for i, ms, text in
                 self.read("SELECT id, ms, text FROM notes WHERE fid = ?", (fid,))]
        return sorted(rows, key=lambda r: (r["ms"], r["kind"] != "bookmark", r["id"]))

    def notes_of(self, fids):
        """{fid: [(ms, text)]} for exporting a course's notes."""
        out = {}
        for fid in fids:
            rows = self.read("SELECT ms, text FROM notes WHERE fid = ? ORDER BY ms, id", (fid,))
            if rows:
                out[fid] = rows
        return out

    def search_notes(self, query, limit=100):
        """[(fid, ms, text)] for notes matching an FTS query built by textindex.fts_query, best first."""
        if not query:
            return []
        return self.read("SELECT notes.fid, notes.ms, notes.text FROM notes_fts JOIN notes ON notes.id = notes_fts.rowid "
                         "WHERE notes_fts MATCH ? ORDER BY rank LIMIT ?", (query, limit))

    def carry(self, moved):
        """Re-key rows of files that moved, {old fid: new fid}. Done in two steps so swapped names work."""
        if not self.db or not moved:
            return
        pairs = [("~" + new, old) for old, new in moved.items()]
        try:
            with self.db:
                for table in ("progress", "plays", "favorites", "queue", "reading", "bookmarks", "notes"):
                    self.db.executemany(f"UPDATE OR REPLACE {table} SET fid = ? WHERE fid = ?", pairs)
                    self.db.execute(f"UPDATE OR REPLACE {table} SET fid = substr(fid, 2) WHERE fid LIKE '~%'")
        except sqlite3.Error:
            pass

    def forget(self, fid):
        for table in ("progress", "plays"):
            self.write(f"DELETE FROM {table} WHERE fid = ?", (fid,))

    def close(self):
        if self.db:
            self.db.close()
            self.db = None
