"""text.db: the words inside documents, for search. Rebuildable: deleting it only means documents are read
again. One background thread reads documents (docread.py) and stores their pages; the window searches with
its own connection, so a search never waits for a write (WAL).

docs   one row per document read, valid while its size and modified time match the index record.
       state 1 read, 2 unreadable or encrypted, 3 skipped on purpose. 2 and 3 are not retried until the
       file changes.
pages  one row per page (PDF page, slide, sheet, chapter or about 10,000 characters), zlib-compressed.
words  contentless FTS5 over pages; rowid = pages.id. Accents are ignored (remove_diacritics 2)."""
import os
import sqlite3
import threading
import time
import zlib

import docread

SCHEMA = 1
BUDGET = 1 << 30                 # bytes of text.db; when full, no further documents are read
READ, UNREADABLE, SKIPPED = 1, 2, 3


def connect(path):
    """Closes the handle again if the file is not a usable database, so a damaged file can be set aside."""
    db = sqlite3.connect(path, timeout=10, check_same_thread=False)
    try:
        db.execute("pragma journal_mode=wal")
        db.execute("pragma synchronous=normal")
    except BaseException:
        db.close()
        raise
    return db


class TextIndex:
    def __init__(self, path, budget=BUDGET):
        self.path = str(path)
        self.budget = budget
        self.lock = threading.Lock()         # guards known and serialises writes from both threads
        self.known = {}                      # fid -> (size, modified, state)
        self.db = None
        self.problem = ""
        try:
            self.db = self._open()
        except sqlite3.DatabaseError:
            try:
                for suffix in ("", "-wal", "-shm"):
                    if os.path.exists(self.path + suffix):
                        os.replace(self.path + suffix, f"{self.path}{suffix}.damaged-{int(time.time())}")
                self.db = self._open()
            except (OSError, sqlite3.DatabaseError):
                self.db, self.problem = None, "The document text index could not be opened."
        except RuntimeError:
            self.db, self.problem = None, "The document text index was made by a newer Luma."
        if self.db:
            self.known = {fid: (size, modified, state)
                          for fid, size, modified, state in self.db.execute("select fid, size, modified, state from docs")}

    def _open(self):
        db = connect(self.path)
        try:
            version = db.execute("pragma user_version").fetchone()[0]
            if version > SCHEMA:
                raise RuntimeError("newer text.db")
            db.executescript("""
                create table if not exists docs(fid text primary key, size integer, modified real, state integer,
                                                pages integer, chars integer, read_at integer) without rowid;
                create table if not exists pages(id integer primary key, fid text not null, page integer not null,
                                                 label text not null, body blob not null);
                create index if not exists pages_fid on pages(fid);
                create virtual table if not exists words using fts5(body, content='', contentless_delete=1,
                                                                    tokenize='unicode61 remove_diacritics 2');
            """)
            db.execute(f"pragma user_version={SCHEMA}")
            db.commit()
            db.execute("select count(*) from docs").fetchone()      # a damaged file fails here, not later
            return db
        except BaseException:
            db.close()                       # an open handle would stop a damaged file being set aside
            raise

    @property
    def ok(self):
        return self.db is not None

    def fresh(self, fid, size, modified):
        """True when the document was handled at this size and modified time (read, unreadable or skipped)."""
        known = self.known.get(fid)
        return bool(known) and known[0] == size and known[1] == modified

    def size(self):
        try:
            return sum(os.path.getsize(self.path + s) for s in ("", "-wal") if os.path.exists(self.path + s))
        except OSError:
            return 0

    def full(self):
        return self.size() >= self.budget

    # ---- writes (worker thread uses its own connection; the window thread uses self.db) -----------------

    def store(self, db, fid, size, modified, state, pages=()):
        with self.lock:
            with db:
                self._drop(db, [fid])
                chars = 0
                for n, (label, text) in enumerate(pages, 1):
                    chars += len(text)
                    rowid = db.execute("insert into pages(fid, page, label, body) values (?, ?, ?, ?)",
                                       (fid, n, label, zlib.compress(text.encode("utf8"), 6))).lastrowid
                    db.execute("insert into words(rowid, body) values (?, ?)", (rowid, text))
                db.execute("insert or replace into docs values (?, ?, ?, ?, ?, ?, ?)",
                           (fid, size, modified, state, len(pages), chars, int(time.time())))
            self.known[fid] = (size, modified, state)

    @staticmethod
    def _drop(db, fids):
        for fid in fids:
            db.execute("delete from words where rowid in (select id from pages where fid=?)", (fid,))
            db.execute("delete from pages where fid=?", (fid,))
            db.execute("delete from docs where fid=?", (fid,))

    def forget(self, fids):
        fids = [f for f in fids if f in self.known]
        if not self.db or not fids:
            return
        with self.lock:
            try:
                with self.db:
                    self._drop(self.db, fids)
            except sqlite3.Error:
                return
            for f in fids:
                self.known.pop(f, None)

    def rekey(self, moved):
        """Text follows files that moved, {old fid: new fid}, so they are not read again."""
        moved = {old: new for old, new in moved.items() if old in self.known}
        if not self.db or not moved:
            return
        with self.lock:
            try:
                with self.db:
                    for table in ("docs", "pages"):
                        self.db.executemany(f"update or replace {table} set fid=? where fid=?",
                                            [("~" + new, old) for old, new in moved.items()])
                        self.db.execute(f"update or replace {table} set fid=substr(fid, 2) where fid like '~%'")
            except sqlite3.Error:
                return
            values = {old: self.known.pop(old) for old in moved}
            self.known.update((new, values[old]) for old, new in moved.items())

    def close(self):
        if self.db:
            self.db.close()
            self.db = None


class Worker:
    """One thread that reads queued documents, newest first, and pauses while hold is set."""

    def __init__(self, index, resolve):
        self.index = index
        self.resolve = resolve               # fid -> checked path; raises for unknown or unsafe ids
        self.lock = threading.Lock()
        self.queue = {}                      # fid -> (ext, size, modified), in reading order
        self.reading = None                  # the fid being read now
        self.cancelled = set()
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.held = threading.Event()        # set by the window thread: scan, tags, video, or the user's Pause
        self.thread = None
        self.done = 0
        self.total = 0
        self.full = False
        self.failed = ""

    @property
    def busy(self):
        return bool(self.queue) or self.reading is not None

    def status(self):
        return dict(busy=self.busy, done=self.done, total=self.total, held=self.held.is_set(), full=self.full, failed=self.failed, ok=self.index.ok)

    def want(self, jobs):
        """Queue documents to read: [(fid, ext, size, modified)], already in reading order."""
        if not self.index.ok or self.full:
            return
        with self.lock:
            if not self.queue:
                self.done = self.total = 0
            for fid, ext, size, modified in jobs:
                if fid not in self.queue:
                    self.total += 1
                self.queue[fid] = (ext, size, modified)
                self.cancelled.discard(fid)
        self.start()

    def first(self, fid):
        """Read this document next (it is open or shown in search right now)."""
        with self.lock:
            if fid in self.queue:
                job = self.queue.pop(fid)
                self.queue = {fid: job, **self.queue}

    def drop(self, fids):
        with self.lock:
            for fid in fids:
                if self.queue.pop(fid, None) is not None:
                    self.total -= 1
                self.cancelled.add(fid)

    def hold(self, on):
        if on:
            self.held.set()
        else:
            self.held.clear()
            self.wake.set()

    def start(self):
        if self.thread and self.thread.is_alive():
            self.wake.set()
            return
        self.stop.clear()
        self.thread = threading.Thread(target=self._run, name="text-reader", daemon=True)
        self.thread.start()

    def shutdown(self):
        self.stop.set()
        self.wake.set()
        if self.thread:
            self.thread.join(timeout=5)

    def _next(self):
        with self.lock:
            if not self.queue:
                return None
            fid = self.reading = next(iter(self.queue))
            return (fid, *self.queue.pop(fid))

    def _run(self):
        try:
            db = connect(self.index.path)
        except sqlite3.Error as e:
            self.failed = str(e)
            return
        try:
            idle_merges = False
            while not self.stop.is_set():
                if self.held.is_set():
                    self.wake.wait(1.0)
                    self.wake.clear()
                    continue
                if self.queue and self.index.full():
                    self.full = True
                    with self.lock:
                        self.queue.clear()
                    continue
                job = self._next()
                if job is None:
                    if idle_merges:
                        self._merge(db)
                        idle_merges = False
                    self.wake.wait(5.0)
                    self.wake.clear()
                    continue
                try:
                    self._read(db, *job)
                finally:
                    self.reading = None
                idle_merges = True
        except sqlite3.Error as e:
            self.failed = str(e)
        finally:
            db.close()

    def _read(self, db, fid, ext, size, modified):
        try:
            path = self.resolve(fid)
        except (KeyError, OSError, ValueError, RuntimeError):
            path = None
        if path is None:
            with self.lock:
                self.total -= 1
            return
        state, pages = READ, []
        try:
            pages = docread.extract(path, ext)
        except docread.Skipped:
            state = SKIPPED
        except docread.Unreadable:
            state = UNREADABLE
        except FileNotFoundError:
            with self.lock:
                self.total -= 1
            return
        except Exception:                    # a reader bug must not stop the worker; the file waits for a change
            state = UNREADABLE
        with self.lock:
            if fid in self.cancelled:
                self.cancelled.discard(fid)
                return
            self.done += 1
        self.index.store(db, fid, size, modified, state, pages)

    def _merge(self, db):
        """Short incremental merges while idle; optimize would take minutes on a large index."""
        started = time.monotonic()
        while time.monotonic() - started < 0.2 and not self.stop.is_set() and not self.queue:
            before = db.total_changes
            with self.index.lock:
                with db:
                    db.execute("insert into words(words, rank) values ('merge', 50)")
            if db.total_changes - before < 2:
                break
