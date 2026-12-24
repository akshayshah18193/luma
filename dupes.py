"""Find files with the same contents. Report only: files are opened for reading with full sharing, never written.

Files of MIN_SIZE or more that share a size get a quick hash (the size, the first and the last EDGE bytes); those
that still match get a full SHA-256. Hashes are kept in dup.db, keyed by fid, size and modified time, so only new or
changed files are read again. dup.db is rebuildable: a damaged one is set aside and started again."""
import hashlib
import os
import sqlite3
import threading
import time

SCHEMA = 1
MIN_SIZE = 64 * 1024
EDGE = 64 * 1024
CHUNK = 1 << 20
MAX_GROUPS = 200


class Stopped(Exception):
    pass


# ---- reading without locking ----------------------------------------------------------------------------

def open_shared(path):
    """Open for reading and let others read, write, rename and delete the file meanwhile (Python's open() does
    not share delete access on Windows, which would block a rename while a large file is hashed)."""
    if os.name != "nt":
        return open(path, "rb")
    import ctypes
    import msvcrt
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    GENERIC_READ, SHARE_ALL, OPEN_EXISTING, SEQUENTIAL_SCAN = 0x80000000, 0x7, 3, 0x08000000
    handle = k32.CreateFileW(str(path), GENERIC_READ, SHARE_ALL, None, OPEN_EXISTING, SEQUENTIAL_SCAN, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        error = ctypes.get_last_error()
        raise FileNotFoundError(path) if error in (2, 3) else OSError(0, ctypes.FormatError(error), str(path), error)
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    except OSError:
        k32.CloseHandle(wintypes.HANDLE(handle))
        raise
    return os.fdopen(fd, "rb", buffering=0)


def quick_hash(path, size):
    """The size and the first and last EDGE bytes. Equal files always match; most different ones do not."""
    digest = hashlib.sha256(str(size).encode())
    with open_shared(path) as f:
        digest.update(f.read(EDGE))
        if size > EDGE:
            f.seek(max(EDGE, size - EDGE))
            digest.update(f.read(EDGE))
    return digest.hexdigest()


def full_hash(path, between=None):
    """SHA-256 of the whole file, read in CHUNK pieces; between() runs after each piece (it may wait or stop)."""
    digest = hashlib.sha256()
    with open_shared(path) as f:
        while True:
            piece = f.read(CHUNK)
            if not piece:
                break
            digest.update(piece)
            if between:
                between(len(piece))
    return digest.hexdigest()


# ---- dup.db -----------------------------------------------------------------------------------------------

class DupIndex:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.known = {}                       # fid -> [size, modified, quick, full]
        self.ok = True
        self._open()

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=15, check_same_thread=False)
        try:
            version = db.execute("pragma user_version").fetchone()[0]
            if version > SCHEMA:
                raise sqlite3.DatabaseError("dup.db is from a newer Luma")
            if version < SCHEMA:
                db.executescript(f"""
                    drop table if exists hashes;
                    create table hashes(fid text primary key, size integer not null, modified integer not null,
                                        quick text, full text) without rowid;
                    pragma user_version = {SCHEMA};
                """)
            self.known = {fid: [size, modified, quick, full]
                          for fid, size, modified, quick, full in db.execute("select * from hashes")}
            return db
        except BaseException:
            db.close()
            raise

    def _open(self):
        for attempt in range(2):
            try:
                self.db = self._connect()
                return
            except sqlite3.OperationalError:
                break                         # locked or unreadable: not evidence of damage
            except sqlite3.DatabaseError:
                if attempt:
                    break
                for suffix in ("", "-journal"):
                    source = self.path.with_name(self.path.name + suffix)
                    if source.exists():
                        try:
                            source.replace(source.with_name(f"{self.path.name}.damaged-{int(time.time())}{suffix}"))
                        except OSError:
                            pass
        self.db, self.ok, self.known = None, False, {}

    def fresh(self, fid, size, modified):
        """[quick, full] cached for this exact file, or None."""
        row = self.known.get(fid)
        return row[2:] if row and row[0] == size and row[1] == modified else None

    def store(self, fid, size, modified, quick, full=None):
        with self.lock:
            self.known[fid] = [size, modified, quick, full]
            if self.db:
                try:
                    with self.db:
                        self.db.execute("insert or replace into hashes values (?, ?, ?, ?, ?)",
                                        (fid, size, modified, quick, full))
                except sqlite3.Error:
                    pass                      # the cache is only a shortcut; the file is hashed again next time

    def forget(self, fids):
        with self.lock:
            fids = [f for f in fids if self.known.pop(f, None) is not None]
            if self.db and fids:
                try:
                    with self.db:
                        self.db.executemany("delete from hashes where fid = ?", ((f,) for f in fids))
                except sqlite3.Error:
                    pass

    def rekey(self, moved):
        """Hashes follow files that moved, {old fid: new fid}, so they are not read again."""
        moved = {old: new for old, new in moved.items() if old in self.known}
        if not moved:
            return
        with self.lock:
            for old, new in moved.items():
                self.known[new] = self.known.pop(old)
            if self.db:
                try:
                    with self.db:
                        self.db.executemany("delete from hashes where fid = ?", ((n,) for n in moved.values()))
                        self.db.executemany("update hashes set fid = ? where fid = ?",
                                            ((new, old) for old, new in moved.items()))
                except sqlite3.Error:
                    pass

    def close(self):
        with self.lock:
            if self.db:
                self.db.close()
                self.db = None


# ---- the worker -------------------------------------------------------------------------------------------

def candidates(files):
    """{size: [fid, ...]} of files that share a size with another file, MIN_SIZE or larger."""
    by_size = {}
    for fid, record in files.items():
        size = record[3]
        if size >= MIN_SIZE:
            by_size.setdefault(size, []).append(fid)
    return {size: fids for size, fids in by_size.items() if len(fids) > 1}


def groups_of(files, index):
    """Groups of fids whose full hashes match, largest wasted space first: [(size, [fid, ...])]."""
    found = {}
    for size, fids in candidates(files).items():
        for fid in fids:
            cached = index.fresh(fid, size, files[fid][4])
            if cached and cached[1]:
                found.setdefault((size, cached[1]), []).append(fid)
    groups = [(size, sorted(fids, key=lambda f: files[f][0].casefold()))
              for (size, _), fids in found.items() if len(fids) > 1]
    groups.sort(key=lambda g: (-g[0] * (len(g[1]) - 1), files[g[1][0]][0].casefold()))
    return groups


class Worker:
    """One thread that hashes what a snapshot of the index needs, held while hold is set."""

    def __init__(self, index, resolve):
        self.index = index
        self.resolve = resolve               # fid -> checked path; raises for unknown, offline or unsafe ids
        self.wanted = None                   # the newest snapshot of app.files to work on
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.held = threading.Event()
        self.thread = None
        self.step = ""                       # "", "quick" or "full"
        self.done = self.total = 0
        self.hashed = 0                      # bytes read for full hashes in this pass
        self.finished = None                 # the snapshot the last complete pass covered
        self.version = 0                     # bumps when new full hashes arrive
        self.skipped = 0                     # files that could not be read in the last pass

    @property
    def busy(self):
        return self.wanted is not None and self.wanted is not self.finished

    def status(self):
        return dict(busy=self.busy, step=self.step, done=self.done, total=self.total, hashed=self.hashed,
                    held=self.held.is_set(), skipped=self.skipped, ok=self.index.ok, started=self.wanted is not None)

    def want(self, files):
        with self.lock:
            self.wanted = files
        self.start()
        self.wake.set()

    def hold(self, on):
        if on:
            self.held.set()
        else:
            self.held.clear()
            self.wake.set()

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop.clear()
        self.thread = threading.Thread(target=self._run, name="duplicates", daemon=True)
        self.thread.start()

    def shutdown(self):
        self.stop.set()
        self.wake.set()
        if self.thread:
            self.thread.join(timeout=5)

    def _gate(self, files):
        """Wait while held; stop when Luma closes or a newer snapshot replaces this one."""
        while self.held.is_set() and not self.stop.is_set():
            self.wake.wait(1.0)
            self.wake.clear()
        if self.stop.is_set() or self.wanted is not files:
            raise Stopped()

    def _run(self):
        while not self.stop.is_set():
            files = self.wanted
            if files is None or files is self.finished:
                self.wake.wait(5.0)
                self.wake.clear()
                continue
            try:
                self._pass(files)
                self.finished = files
            except Stopped:
                pass
            finally:
                self.step = ""

    def _pass(self, files):
        index, skipped = self.index, 0
        sizes = candidates(files)
        gone = [fid for fid in index.known if fid not in files]
        if gone:
            index.forget(gone)
        # 1. Quick hashes for every file that shares a size.
        todo = [(fid, size) for size, fids in sizes.items() for fid in fids
                if not index.fresh(fid, size, files[fid][4])]
        self.step, self.done, self.total, self.hashed = "quick", 0, len(todo), 0
        for fid, size in todo:
            self._gate(files)
            try:
                index.store(fid, size, files[fid][4], quick_hash(self.resolve(fid), size))
            except (KeyError, OSError, ValueError, RuntimeError):
                skipped += 1
            self.done += 1
        # 2. Full hashes for files whose quick hashes still match another file's.
        by_quick = {}
        for size, fids in sizes.items():
            for fid in fids:
                cached = index.fresh(fid, size, files[fid][4])
                if cached and cached[0]:
                    by_quick.setdefault((size, cached[0]), []).append(fid)
        todo = [(fid, size) for (size, _), fids in by_quick.items() if len(fids) > 1 for fid in fids
                if not index.fresh(fid, size, files[fid][4])[1]]
        self.step, self.done, self.total = "full", 0, len(todo)

        def between(n):
            self.hashed += n
            self._gate(files)
        for fid, size in todo:
            self._gate(files)
            try:
                quick = index.fresh(fid, size, files[fid][4])[0]
                index.store(fid, size, files[fid][4], quick, full_hash(self.resolve(fid), between))
                self.version += 1
            except (KeyError, OSError, ValueError, RuntimeError, TypeError):
                skipped += 1
            self.done += 1
        self.skipped = skipped
        self.version += 1
