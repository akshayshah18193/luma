"""Persistent file index in SQLite.

The index holds derived data only. Settings, playlists and manual labels stay
in library.json, so a damaged index can be set aside and rebuilt by rescanning.
"""
import sqlite3
import time
from contextlib import closing

SCHEMA = 1
SUMMARY = ("scanned", "seconds", "count", "folders", "added", "changed", "removed")


class NewerIndex(Exception):
    """The index was written by a newer Luma. Leave it untouched."""


def connect(path):
    db = sqlite3.connect(path, timeout=15)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA:
            raise NewerIndex()
        if version < SCHEMA:
            db.executescript(f"""
                DROP TABLE IF EXISTS files;
                DROP TABLE IF EXISTS scans;
                CREATE TABLE files(
                    fid TEXT PRIMARY KEY,
                    path TEXT NOT NULL,
                    cat TEXT NOT NULL,
                    ext TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    modified INTEGER NOT NULL,
                    indexed INTEGER NOT NULL
                ) WITHOUT ROWID;
                CREATE TABLE scans(
                    id INTEGER PRIMARY KEY,
                    scanned INTEGER NOT NULL,
                    seconds REAL NOT NULL,
                    count INTEGER NOT NULL,
                    folders INTEGER NOT NULL,
                    errors INTEGER NOT NULL,
                    added INTEGER NOT NULL,
                    changed INTEGER NOT NULL,
                    removed INTEGER NOT NULL
                );
                PRAGMA user_version = {SCHEMA};
            """)
        # Moves found by a scan wait here until the user data that follows them has been updated,
        # so a crash in between loses nothing. Older Luma versions ignore the table.
        db.execute("CREATE TABLE IF NOT EXISTS moves(old TEXT PRIMARY KEY, new TEXT NOT NULL, path TEXT NOT NULL)"
                   " WITHOUT ROWID")
        # Total size per scan, for the Storage panel's growth line (0.12). Added in place, so older Luma versions,
        # which name their columns, keep reading and writing this table.
        if "bytes" not in {row[1] for row in db.execute("PRAGMA table_info(scans)")}:
            db.execute("ALTER TABLE scans ADD COLUMN bytes INTEGER")
        # Folders and files the last full scan could not read (0.12), for the Health tab.
        db.execute("CREATE TABLE IF NOT EXISTS problems(kind TEXT NOT NULL, path TEXT NOT NULL)")
        return db
    except BaseException:
        db.close()
        raise


def _set_aside(path):
    # Keep the damaged file for diagnosis instead of deleting it.
    for suffix in ("", "-journal"):
        source = path.with_name(path.name + suffix)
        if source.exists():
            source.replace(path.with_name(f"{path.name}.damaged-{int(time.time())}{suffix}"))


def load(path):
    """Return (files, last scan summary). Rebuilds a damaged index."""
    for attempt in range(2):
        try:
            with closing(connect(path)) as db:
                files = {fid: [p, cat, ext, size, modified, indexed]
                         for fid, p, cat, ext, size, modified, indexed in db.execute("SELECT * FROM files")}
                row = db.execute(f"SELECT {', '.join(SUMMARY)} FROM scans ORDER BY id DESC LIMIT 1").fetchone()
                return files, dict(zip(SUMMARY, row)) if row else {}
        except sqlite3.OperationalError:
            raise  # Locked or unreadable. Not evidence of damage.
        except sqlite3.DatabaseError:
            if attempt:
                raise
            _set_aside(path)


def save(path, files, upserts, removed, summary, full=False, moves=None):
    """Apply one scan in a single transaction. full=True rewrites every row.

    summary=None records a live update: rows change but no scan is logged.
    moves {old fid: (new fid, old path)} are kept until forget_moves confirms they were applied."""
    with closing(connect(path)) as db, db:
        if full:
            db.execute("DELETE FROM files")
            upserts = files.keys()
        else:
            db.executemany("DELETE FROM files WHERE fid = ?", ((fid,) for fid in removed))
        db.executemany("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?, ?, ?)",
                       ((fid, *files[fid]) for fid in upserts))
        if moves:
            # Follow chains: a file that moved twice before its data was updated goes to its newest place.
            db.executemany("UPDATE moves SET new = ? WHERE new = ?", ((new, old) for old, (new, _) in moves.items()))
            db.executemany("INSERT OR REPLACE INTO moves VALUES (?, ?, ?)",
                           ((old, new, p) for old, (new, p) in moves.items()))
            db.execute("DELETE FROM moves WHERE old = new")
        if summary is None:
            return
        db.execute("INSERT INTO scans(scanned, seconds, count, folders, errors, added, changed, removed, bytes) "
                   "VALUES (:scanned, :seconds, :count, :folders, :errors, :added, :changed, :removed, :bytes)",
                   {"bytes": None, **summary})
        db.execute("DELETE FROM scans WHERE id <= (SELECT MAX(id) FROM scans) - 100")


def history(path, limit=100):
    """[(scanned, files, bytes)] of the last scans, oldest first. bytes is None for scans before 0.12."""
    with closing(connect(path)) as db:
        rows = db.execute("SELECT scanned, count, bytes FROM scans ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return rows[::-1]


def save_problems(path, problems):
    """Replace the list of places the last full scan could not read: {'folders': [...], 'files': [...]}."""
    with closing(connect(path)) as db, db:
        db.execute("DELETE FROM problems")
        db.executemany("INSERT INTO problems VALUES (?, ?)",
                       ((kind, p) for kind in ("folders", "files") for p in problems.get(kind, ())))


def load_problems(path):
    out = {"folders": [], "files": []}
    with closing(connect(path)) as db:
        for kind, p in db.execute("SELECT kind, path FROM problems ORDER BY rowid"):
            if kind in out:
                out[kind].append(p)
    return out


def load_moves(path):
    """Moves recorded by an earlier session whose user data was not updated yet."""
    with closing(connect(path)) as db:
        return {old: (new, p) for old, new, p in db.execute("SELECT old, new, path FROM moves")}


def forget_moves(path, moves):
    """The user data for these moves was updated. Entries changed since then stay."""
    with closing(connect(path)) as db, db:
        db.executemany("DELETE FROM moves WHERE old = ? AND new = ?", ((old, new) for old, (new, _) in moves.items()))
