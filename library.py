"""The Library object QML talks to: index snapshot to cards, live folder watching, media details,
idle thumbnails and user changes. Views (views.py) and the play queue (playqueue.py) are mixins."""
import os
import time
import threading
from pathlib import Path

from PySide6.QtGui import QImage, QImageReader, QGuiApplication, QDesktopServices
from PySide6.QtCore import QObject, Slot, Signal, QUrl, QTimer
from PySide6 import QtQuick, QtMultimedia

import app
import courses as course_rules
import docread
import dupes
import meta as metadata
import opener
import storage
import textindex
import watch
import subtitles as subtitle_files
from activity import Activity
from classify import SECTIONS, BROWSABLE, RULED, describe
from playqueue import PlayQueue
from playlists import Playlists, valid_name
from sound import Equalizer
from thumbs import Thumbs
from views import Views, Timeline, clock
from version import VERSION

PREMAKE_DELAY = 20000        # ms after the library loads or changes
PREMAKE_PICTURES = 240
PREMAKE_VIDEOS = 60
TEXT_DELAY = 3000            # ms after the library loads or changes, before documents are queued

class Covers(QtQuick.QQuickImageProvider):
    def __init__(self):
        super().__init__(QtQuick.QQuickImageProvider.Image)
        self.image = QImage()

    def requestImage(self, key, size, requested):
        image = self.image
        size.setWidth(image.width())
        size.setHeight(image.height())
        return image


class Library(QObject, Views, PlayQueue, Playlists):
    thumbReady = Signal(str, str)
    metaChanged = Signal()
    _metaArrived = Signal(object)
    liveUpdated = Signal("QVariantMap")      # files changed on disk and the views were updated
    _noticed = Signal()                      # a watcher thread saw a change
    _applied = Signal(object)                # a live update finished on its worker thread
    filesMoved = Signal("QVariantMap")       # old fid -> new fid, after user data followed moved files
    textProgress = Signal("QVariantMap")     # document reading progress changed
    contentReady = Signal()                  # documents matching the search by their contents arrived
    previewReady = Signal(str, "QVariantMap")   # fid, what docread.preview found
    _previewDone = Signal(str, object)
    _contentFound = Signal(str, object)      # from the search thread: text, hits
    storageReady = Signal()                  # the space report was measured again
    dupesProgress = Signal("QVariantMap")    # duplicate finding progressed or found more
    _storageBuilt = Signal(object, object)   # from the storage thread: (files, roots), (report, history)

    def __init__(self):
        super().__init__()
        self.thumbs = Thumbs(app.home / "thumbs", self)
        self.thumbs.ready.connect(self.thumbReady)
        self.activity = Activity(app.home / "activity.db")
        self.favs = set(self.activity.favorites())
        self.unplayable = set()          # files that failed to play this session; their cards say so
        self.meta = metadata.Meta(app.home / "meta.db")
        self.known = self.meta.load()
        self.covers_dir = app.home / "covers"
        self.reader = metadata.Reader(self.covers_dir, self._metaArrived.emit)
        self._metaArrived.connect(self._merge_meta)
        self.find = {}
        self.folder_names = {}
        self.pending = []
        self.reader_delay = QTimer(self)
        self.reader_delay.setSingleShot(True)
        self.reader_delay.setInterval(1500)      # let the first screen draw before reading headers
        self.reader_delay.timeout.connect(self.start_reader)
        self.timeline = Timeline()
        self.album_cache = None
        self.by_id = {}
        self.path_index = None
        self.items = []
        self.results = []
        self.queue = []
        self.original = []
        self.sorted = {}
        self.nat = {}
        self.memories = None
        self.snapshot = None
        self.roots = ()
        self.folder = ""
        self.covers = Covers()
        # Live folder watching: notices collect in dirty and are applied together after a short quiet spell.
        self.watchers = {}
        self.dirty = set()
        self.renames = []                    # (old path, new path) reported by watchers, hints for moves
        self.overflowed = False
        self.dirty_lock = threading.Lock()
        self.first_notice = 0.0
        self.live_busy = False
        self.ignore = os.path.join(os.path.normcase(str(app.home)), "")
        self.live_timer = QTimer(self)
        self.live_timer.setSingleShot(True)
        self.live_timer.timeout.connect(self.apply_live)
        self._noticed.connect(self.schedule_live)
        self._applied.connect(self.live_done)
        # Make thumbnails for the newest pictures and videos while Luma is idle, so browsing starts warm.
        self.window = None
        self.thumbs.idle_ok = self.quiet
        self.premake_timer = QTimer(self)
        self.premake_timer.setSingleShot(True)
        self.premake_timer.setInterval(PREMAKE_DELAY)
        self.premake_timer.timeout.connect(self.premake)
        self.idle_pump = QTimer(self)
        self.idle_pump.setInterval(5000)
        self.idle_pump.timeout.connect(self.pump_idle)
        # The Storage panel's space report, measured on a thread from the index in memory (no disk reads).
        self.storage = None
        self.storage_key = None
        self.storage_summary = {}
        self.storage_building = None
        self._storageBuilt.connect(self.storage_built)
        # Duplicates: hashed only after the user opens the Duplicates tab, then kept current (dup.db).
        self.dups = dupes.DupIndex(app.home / "dup.db")
        self.dup_worker = dupes.Worker(self.dups, app.checked_path)
        self.dup_paused = False
        self.dup_shown = {}
        self.dup_cache = (None, None, None)     # (files, worker version, result)
        # Read the text inside documents in the background, for search (text.db).
        self.texts = textindex.TextIndex(app.home / "text.db")
        self.text_reader = textindex.Worker(self.texts, app.checked_path)
        self.text_paused = False
        self.text_shown = {}
        self.text_delay = QTimer(self)
        self.text_delay.setSingleShot(True)
        self.text_delay.setInterval(TEXT_DELAY)
        self.text_delay.timeout.connect(self.queue_documents)
        self.text_pulse = QTimer(self)
        self.text_pulse.setInterval(1000)
        self.text_pulse.timeout.connect(self.pulse_text)
        self.text_pulse.start()
        self.content_cache = {}              # search text -> hits from the search thread
        self.content_version = self.texts.version
        self.searcher = textindex.Searcher(self.texts, self._contentFound.emit)
        self._contentFound.connect(self.content_found)
        self.previews = {}                   # fid -> (size, modified, preview), the last few opened
        self.preview_wanted = ""
        self._previewDone.connect(self.preview_done)

    def setup(self, engine):
        engine.rootContext().setContextProperty("library", self)
        engine.rootContext().setContextProperty("appVersion", VERSION)
        # The software renderer has no 3D or shader effects. QML falls back to 2D art.
        software = QtQuick.QQuickWindow.graphicsApi() == QtQuick.QSGRendererInterface.GraphicsApi.Software
        engine.rootContext().setContextProperty("can3d", not software)
        engine.rootContext().setContextProperty("prefsFile", QUrl.fromLocalFile(str(app.home / "ui.ini")))
        engine.rootContext().setContextProperty("timelineModel", self.timeline)
        engine.addImageProvider("album", self.covers)

    def attach(self, window):
        self.window = window
        self.eq = Equalizer(window.findChild(QtMultimedia.QMediaPlayer, "audio"), self.covers)
        self.eq.levels.connect(lambda bars: window.setProperty("levels", bars))
        self.eq.artwork.connect(lambda url: window.setProperty("artwork", url))
        self.eq.available.connect(lambda ok: window.setProperty("hasEQ", ok))
        window.setProperty("hasEQ", self.eq.sink is not None)
        # Apply preferences restored by QML before the equalizer existed.
        window.applyAudio()

    @Slot("QVariantList")
    def tune(self, gains):
        if hasattr(self, "eq"):
            self.eq.tune([max(-9, min(9, int(g))) for g in gains])

    @Slot(float)
    def setVolume(self, volume):
        if hasattr(self, "eq"):
            self.eq.set_volume(volume)

    @Slot(str, result=str)
    def thumb(self, fid):
        """Cached thumbnail URL for a visible picture or video, or "" while one is made."""
        item = self.by_id.get(fid)
        if not item or item["section"] not in ("Videos", "Pictures"):
            return ""
        return self.thumbs.lookup(fid, item["size"], item["modified"], item["section"] == "Videos",
                                  lambda: app.checked_path(fid))

    @Slot(result='QVariantMap')
    def thumbUsage(self):
        count, total = self.thumbs.usage()
        return dict(count=count, bytes=total)

    @Slot()
    def clearThumbs(self):
        self.thumbs.clear()

    @Slot(str, result=str)
    def reveal(self, fid):
        """Select the file in File Explorer. Explorer only shows it and never runs it."""
        try:
            path = app.checked_path(fid)
            import subprocess
            subprocess.Popen(["explorer.exe", "/select,", str(path)])
            return ""
        except (KeyError, OSError, ValueError, RuntimeError):
            return "File unavailable. Reconnect the drive and rescan."

    @Slot(str, result=str)
    def revealFolder(self, path):
        """Select a folder in File Explorer. Only folders inside a source folder are shown."""
        key = os.path.normcase(os.path.abspath(path or ""))
        roots = {os.path.normcase(r) for r in app.state["roots"]}
        if not path or not app.inside(key, roots) or not os.path.isdir(path):
            return "Folder unavailable. Reconnect the drive and rescan."
        import subprocess
        subprocess.Popen(["explorer.exe", "/select,", os.path.abspath(path)])
        return ""

    # ------------------------------------------------------------ storage (report only, never changes files)

    @Slot(result="QVariantMap")
    def storageReport(self):
        """Where the space goes. ready is False while a newer report is measured; the last one is returned
        meanwhile and storageReady fires when the new one is in."""
        key = (app.files, tuple(app.state["roots"]))
        if self.storage is not None and self.storage_key == key:
            return dict(self.storage_summary, ready=True)
        if self.storage_building != key:
            self.storage_building = key
            files, roots = key
            online = {r: os.path.isdir(r) for r in roots}
            try:                                 # a small query, read here: the thread only works in memory
                import store
                history = store.history(app.index_path)
            except Exception:
                history = []

            def measure():
                try:
                    report = storage.Report(files, roots, online)
                except Exception:
                    report = None
                self._storageBuilt.emit(key, (report, history))
            threading.Thread(target=measure, name="storage", daemon=True).start()
        return dict(self.storage_summary, ready=False)

    def storage_built(self, key, result):
        report, history = result
        if self.storage_building == key:
            self.storage_building = None
        if report is None:
            return
        self.storage, self.storage_key = report, key
        self.storage_summary = report.summary(history)
        self.storageReady.emit()

    @Slot(result="QVariantMap")
    def dupStatus(self):
        info = self.dup_worker.status()
        info.update(paused=self.dup_paused, version=self.dup_worker.version)
        return info

    @Slot()
    def findDuplicates(self):
        """Start (or bring up to date) the duplicate search. Nothing is hashed before the user asks."""
        self.dup_worker.want(app.files)

    @Slot(bool)
    def pauseDuplicates(self, on):
        self.dup_paused = bool(on)
        self.pulse_text()

    @Slot(result="QVariantMap")
    def duplicates(self):
        """Groups of files with the same contents, largest wasted space first, from the hashes found so far."""
        files, version = app.files, self.dup_worker.version
        if self.dup_cache[0] is not files or self.dup_cache[1] != version:
            groups = dupes.groups_of(files, self.dups)
            rows = []
            for size, fids in groups[:dupes.MAX_GROUPS]:
                copies = [{"fid": f, "name": os.path.basename(files[f][0]), "path": files[f][0],
                           "folder": os.path.dirname(files[f][0])} for f in fids]
                rows.append({"size": size, "wasted": size * (len(fids) - 1), "copies": copies})
            result = {"groups": rows, "count": len(groups), "more": max(0, len(groups) - dupes.MAX_GROUPS),
                      "wasted": sum(size * (len(fids) - 1) for size, fids in groups),
                      "files": sum(len(fids) for _, fids in groups)}
            self.dup_cache = (files, version, result)
        return dict(self.dup_cache[2], status=self.dupStatus(), minimum=dupes.MIN_SIZE)

    @Slot(result="QVariantMap")
    def healthReport(self):
        """What Luma could not reach or read: offline sources, unreadable folders and files from the last full
        scan, left-out folders, documents it could not read for search, and files that would not play."""
        files = app.files
        roots = app.state["roots"]
        offline = [{"path": r, "files": self.per_root.get(r, 0)} for r in roots if not os.path.isdir(r)]
        try:
            import store
            places = store.load_problems(app.index_path)
        except Exception:
            places = {"folders": [], "files": []}
        if app.status.get("busy"):
            places = {"folders": list(app.problems["folders"]), "files": list(app.problems["files"])}
        docs = []
        if self.texts.db:
            with self.texts.lock:
                try:
                    rows = self.texts.db.execute("select fid, state from docs where state in (?, ?)",
                                                 (textindex.UNREADABLE, textindex.SKIPPED)).fetchall()
                except Exception:
                    rows = []
            for fid, state in rows:
                record = files.get(fid)
                if record:
                    docs.append({"fid": fid, "path": record[0], "name": os.path.basename(record[0]),
                                 "reason": "Could not be read" if state == textindex.UNREADABLE
                                 else "Too large or protected, so not searchable"})
            docs.sort(key=lambda d: d["path"].casefold())
        unplayable = sorted(({"fid": f, "path": files[f][0], "name": os.path.basename(files[f][0])}
                             for f in self.unplayable if f in files), key=lambda d: d["path"].casefold())
        excluded = list(app.state.get("exclude", []))
        return {"offline": offline,
                "folders": [{"path": p, "exists": os.path.isdir(p)} for p in places["folders"]],
                "files": [{"path": p, "exists": os.path.isfile(p)} for p in places["files"]],
                "errors": app.status.get("errors", 0), "cap": app.PROBLEM_CAP,
                "excluded": excluded, "documents": docs[:app.PROBLEM_CAP], "documentCount": len(docs),
                "unplayable": unplayable,
                "issues": len(offline) + len(places["folders"]) + len(places["files"]) + len(docs) + len(unplayable)}

    @Slot(str, result=str)
    def revealPlace(self, path):
        """Select an unreadable file or folder in File Explorer when it lies inside a source folder."""
        target = os.path.abspath(path or "")
        roots = {os.path.normcase(r) for r in app.state["roots"]}
        if not path or not app.inside(os.path.normcase(target), roots) or not os.path.exists(target):
            return "Unavailable. Reconnect the drive and rescan."
        import subprocess
        subprocess.Popen(["explorer.exe", "/select,", target])
        return ""

    @Slot(str, result="QVariantMap")
    def storageFolder(self, path):
        """A folder's subfolders and files, largest first, from the last report."""
        return (self.storage.folder(path) if self.storage else None) or {}

    # ------------------------------------------------------------ courses (user choices)

    def save_courses(self, courses):
        """Store library.json `courses`; returns "" or what went wrong (the old state is kept)."""
        before = app.state
        app.state = dict(before, courses=courses)
        try:
            app.save()
        except OSError:
            app.state = before
            return "Luma could not save this change. Check that its folder is writable."
        self.course_epoch = getattr(self, "course_epoch", 0) + 1
        return ""

    @Slot(str, str, str, result=str)
    def courseChange(self, action, folder, value):
        """make: Make this a course; unmake: undo it; not: Not a course; allow: undo that; name: Rename course
        (an empty name restores the folder's). Returns "" or what went wrong."""
        if not folder or not any(course_rules.inside(folder, r) for r in app.state["roots"]):
            return "That folder is not in your library."
        c = {k: (list(v) if isinstance(v, list) else dict(v)) for k, v in (app.state.get("courses") or {}).items()}
        k = course_rules.key(folder)

        def without(field):
            return [p for p in c.get(field, []) if course_rules.key(p) != k]
        if action == "make":
            c["add"] = without("add") + [folder]
            c["not"] = without("not")
        elif action == "unmake":
            c["add"] = without("add")
        elif action == "not":
            c["not"] = without("not") + [folder]
            c["add"] = without("add")
        elif action == "allow":
            c["not"] = without("not")
        elif action == "name":
            names = {p: n for p, n in c.get("names", {}).items() if course_rules.key(p) != k}
            if value.strip():
                names[folder] = value.strip()[:120]
            c["names"] = names
        else:
            return "Unknown change."
        return self.save_courses({f: v for f, v in c.items() if v})

    @Slot(str, float)
    def setCourseSpeed(self, fid, rate):
        """Remember the playback speed for the course a lesson belongs to."""
        course = self.course_of(fid)
        if not course or not 0.25 <= rate <= 4:
            return
        c = dict(app.state.get("courses") or {})
        speed = {p: v for p, v in c.get("speed", {}).items() if course_rules.key(p) != course["id"]}
        if rate != 1:
            speed[course["root"]] = rate
        c["speed"] = speed
        self.save_courses({f: v for f, v in c.items() if v})

    @Slot(str, bool)
    def setWatched(self, fid, done):
        """Mark one video watched or not, from its card menu."""
        if fid in self.by_id:
            self.activity.set_finished([fid], done)

    @Slot(str, str, bool)
    def markWatched(self, cid, section, done):
        """Mark a whole course (section "*"), one of its sections, or one lesson (section = its fid) watched or
        unwatched."""
        course = self.course_by_id().get(cid)
        if not course:
            return
        if section == "*":
            fids = [i["fid"] for i in course["lessons"]]
        else:
            fids = next(([i["fid"] for i in s["lessons"]] for s in course["sections"] if s["name"] == section),
                        [section] if any(i["fid"] == section for i in course["lessons"]) else [])
        self.activity.set_finished(fids, done)

    # ------------------------------------------------------------ files that will not play

    @Slot(str, int, str, result='QVariantMap')
    def playbackProblem(self, fid, code, message):
        """A plain explanation of a media error (QMediaPlayer.Error code and its message). The file's card is
        marked for the rest of the session."""
        item = self.by_id.get(fid)
        if not item or not code:
            return {}
        self.unplayable.add(fid)
        kind = item["ext"].upper() or "media"
        try:
            present = app.checked_path(fid).is_file()
        except (KeyError, OSError, ValueError, RuntimeError):
            present = False
        if not present:
            reason = "The file is missing or has moved. Press F5 to rescan."
        elif code == 4:
            reason = "Windows did not allow Luma to read this file."
        elif code == 2:
            reason = f"This {kind} file uses a format or codec that Luma cannot play."
        elif code == 1:
            reason = ("Luma could not read this file. It may be damaged, incomplete, still downloading or in use "
                      "by another program.")
        else:
            reason = "This file could not be played."
        return dict(title="This file will not play", reason=reason, detail=" ".join(message.split())[:240], kind=kind)

    # ------------------------------------------------------------ folder label rules

    @Slot(str, str, result='QVariantMap')
    def folderLabel(self, folder, label):
        """Label every video or picture in a folder and below it; "" removes the folder's rule.
        Returns {error, previous}: previous is the rule's old label, for Undo."""
        key = os.path.normcase(folder)
        if not folder or not app.inside(key, [os.path.normcase(r) for r in app.state["roots"]]):
            return dict(error="That folder is not in your library.", previous="")
        if label and not any(label in SECTIONS[s] for s in RULED):
            return dict(error="Unknown label.", previous="")
        rules = dict(app.state.get("rules") or {})
        same = [f for f in rules if os.path.normcase(f) == key]
        previous = rules.pop(same[0]) if same else ""
        if label:
            rules[folder] = label
        old = app.state
        app.state = dict(old, rules=rules)
        if not rules:
            app.state.pop("rules")
        try:
            app.save()
        except (OSError, ValueError):
            app.state = old
            return dict(error="Could not save changes. Check the folder and permissions.", previous="")
        inside = os.path.join(key, "")
        for fid, item in self.by_id.items():
            if os.path.normcase(item["path"]).startswith(inside):
                item.update(describe(fid, app.files[fid]))
        self.sorted.clear()
        self.course_epoch = getattr(self, "course_epoch", 0) + 1       # labels decide which videos are lessons
        return dict(error="", previous=previous)

    @Slot(str, result=str)
    def folderRule(self, folder):
        """The label a rule gives this exact folder, or ""."""
        key = os.path.normcase(folder)
        return next((v for f, v in (app.state.get("rules") or {}).items() if os.path.normcase(f) == key), "")

    # ------------------------------------------------------------ bookmarks and notes

    @Slot(str, str, int, str, result=int)
    def addMark(self, kind, fid, ms, text):
        """Add a bookmark or a note at ms in a video. Returns its id, or 0 when nothing was saved."""
        if fid not in self.by_id:
            return 0
        return self.activity.add_mark(kind, fid, ms, text)

    @Slot(int, str, result=bool)
    def editNote(self, note_id, text):
        return self.activity.edit_note(note_id, text)

    @Slot(str, int, result=bool)
    def deleteMark(self, kind, mark_id):
        return self.activity.delete_mark(kind, mark_id)

    @Slot(str, result='QVariantList')
    def marks(self, fid):
        return [dict(m, time=clock(m["ms"])) for m in self.activity.marks(fid)]

    @Slot(str, result=str)
    def notesMarkdown(self, cid):
        """A course's notes as Markdown: sections, lessons, and each note with its time."""
        course = self.course_by_id().get(cid)
        if not course:
            return ""
        notes = self.activity.notes_of(i["fid"] for i in course["lessons"])
        lines = [f"# {course['name']}", ""]
        named = len(course["sections"]) > 1 or course["sections"][0]["name"]
        for section in course["sections"]:
            lessons = [i for i in section["lessons"] if i["fid"] in notes]
            if not lessons:
                continue
            if named:
                lines += [f"## {section['name'] or course['name']}", ""]
            for item in lessons:
                lines += [f"{'###' if named else '##'} {item['name'].rsplit('.', 1)[0]}", ""]
                for ms, text in notes[item["fid"]]:
                    body = text.replace("\r\n", "\n").split("\n")
                    lines.append(f"- [{clock(ms)}] {body[0]}")
                    lines += [f"  {more}" for more in body[1:]]
                lines.append("")
        return "\n".join(lines).rstrip() + "\n" if notes else ""

    @Slot(str, QUrl, result=str)
    def exportNotes(self, cid, target):
        """Write a course's notes to the file the user chose in the Save dialog. Returns "" or what went wrong."""
        text = self.notesMarkdown(cid)
        if not text:
            return "This course has no notes yet."
        path = Path(target.toLocalFile()) if target.isLocalFile() else None
        if not path or not path.name:
            return "Choose a file to save to."
        try:
            path.write_text(text, encoding="utf-8")
        except OSError:
            return "Luma could not write that file. Choose another folder."
        return ""

    # Tests replace this, so no real app is started.
    launch = staticmethod(QDesktopServices.openUrl)

    @Slot(str, result="QVariantMap")
    def openCheck(self, fid):
        """Whether a document may be opened in its default app: {ok, kind, reason}."""
        try:
            path = app.checked_path(fid)
        except (KeyError, OSError, ValueError, RuntimeError):
            return {"ok": False, "kind": "", "reason": "File unavailable. Reconnect the drive and rescan."}
        ok, kind, reason = opener.check(path)
        return {"ok": ok, "kind": kind, "reason": reason}

    @Slot(str, result=str)
    def openExternally(self, fid):
        """Hand a document to its default app, after the window asked. Checked again here: the file may have
        changed since the question. Returns "" or what went wrong."""
        try:
            path = app.checked_path(fid)
        except (KeyError, OSError, ValueError, RuntimeError):
            return "File unavailable. Reconnect the drive and rescan."
        ok, _, reason = opener.check(path)
        if not ok:
            return reason
        if not self.launch(QUrl.fromLocalFile(str(path))):
            return "Windows has no app set to open this type of file."
        return ""

    @Slot()
    def flush(self):
        self.eq.reset()
        self.eq.cover_changed()

    @Slot(str)
    def selectFolder(self, path):
        self.folder = path


    @Slot(result='QVariantMap')
    def status(self):
        return dict(app.status)

    @Slot(result='QVariantMap')
    def refresh(self):
        moved = self.carry(app.take_moves())
        snapshot = app.files
        prefixes = {r: os.path.normcase(os.path.join(r, "")) for r in app.state["roots"]}
        online = {r: os.path.isdir(r) for r in prefixes}
        # Items from offline drives stay indexed but hidden until the drive returns.
        roots = tuple(online.items())
        if snapshot is not self.snapshot or roots != self.roots:
            # Scanned paths start with the root exactly as registered. Case folding is only a fallback.
            self.prefixes = prefixes
            self.exact = [(r, os.path.join(r, "")) for r in prefixes]
            self.online = online
            delta = app.delta
            if (roots == self.roots and self.snapshot is not None and delta
                    and delta[0] is self.snapshot and delta[1] is snapshot):
                self.snapshot = snapshot
                self.apply_delta(*delta)
            else:
                self.snapshot, self.roots = snapshot, roots
                self.items = []
                self.by_id = {}
                self.art = {}
                self.artist_pics = {}
                self.pools = {s: [] for s in SECTIONS}
                self.per_root = dict.fromkeys(prefixes, 0)
                self.find = {}
                jobs = []
                admit, items, pools = self.admit, self.items, self.pools
                for fid, record in snapshot.items():
                    item = admit(fid, record, jobs)
                    if item:
                        items.append(item)
                        pools[item["section"]].append(item)
                self.pending = jobs
                if jobs:
                    self.reader_delay.start()
                self.pools["Home"] = self.items
                self.rebuilt()
            self.sync_watchers()
        if moved:
            self.requeue(moved)
            self.filesMoved.emit(moved)
        return dict(roots=[dict(path=r, online=ok, files=self.per_root.get(r, 0), watched=r in self.watchers)
                           for r, ok in roots],
                    exclude=list(app.state.get("exclude", [])),
                    playlists=list(app.state["lists"]), sections=SECTIONS,
                    counts={s: len(self.pools[s]) for s in SECTIONS})

    def owners(self, path):
        """Registered roots that contain path."""
        matched = [r for r, prefix in self.exact if path.startswith(prefix)]
        if not matched:
            normal = os.path.normcase(path)
            matched = [r for r, prefix in self.prefixes.items() if normal.startswith(prefix)]
        return matched

    def admit(self, fid, record, jobs):
        """Count a record and return its card, or None when it is hidden (offline drive) or not browsable."""
        if record[1] not in BROWSABLE:
            return None
        path = record[0]
        matched = [r for r, prefix in self.exact if path.startswith(prefix)] or self.owners(path)
        visible = False
        per_root, online = self.per_root, self.online
        for r in matched:
            per_root[r] += 1
            visible = visible or online[r]
        if not visible:
            return None
        item = describe(fid, record)
        if not item:
            return None
        if item["title"].lower() in {"cover.jpg","cover.png","folder.jpg","front.jpg","cover.jpeg","folder.png"}:
            self.art[item["folder"]] = fid
        elif item["title"].lower() in {"artist.jpg", "artist.jpeg", "artist.png"}:
            self.artist_pics[item["folder"]] = fid
        if item["section"] in ("Pictures", "Music") or (item["section"] == "Videos" and item["ext"] in metadata.VIDEO_EXT):
            known = self.known.get(fid)
            fresh = known and known["size"] == item["size"] and known["modified"] == item["modified"] and not (
                item["ext"] in metadata.NEWER_PHOTO and (known.get("version") or 0) < 3)   # dates readable since 0.11
            self.apply_meta(item, known if fresh else None)
            if not fresh:
                jobs.append((fid, item["ext"], item["size"], item["modified"], item["folder"], item["name"]))
        else:
            self.find[fid] = path.casefold()
        self.by_id[fid] = item
        return item

    def apply_delta(self, before, after, upserts, removed):
        """Update the views for a live change: only the changed records are described again."""
        gone = set(removed) | set(upserts)
        for fid in gone:
            old = before.get(fid)
            if old is not None and old[1] in BROWSABLE:
                for r in self.owners(old[0]):
                    self.per_root[r] -= 1
            item = self.by_id.pop(fid, None)
            self.find.pop(fid, None)
            if item and self.art.get(item["folder"]) == fid:
                del self.art[item["folder"]]
            if item and self.artist_pics.get(item["folder"]) == fid:
                del self.artist_pics[item["folder"]]
        jobs = []
        fresh = [item for item in (self.admit(fid, after[fid], jobs) for fid in upserts) if item]
        keep = lambda pool: [i for i in pool if i["fid"] not in gone]
        self.items = keep(self.items) + fresh
        for section in SECTIONS:
            self.pools[section] = keep(self.pools[section]) + [i for i in fresh if i["section"] == section]
        self.pools["Home"] = self.items
        if jobs:
            self.pending.extend(jobs)
            self.reader_delay.start()
        dropped = [f for f in removed if f not in after]
        if dropped:
            self.text_reader.drop(dropped)
            self.texts.forget(dropped)
        self.rebuilt()

    def rebuilt(self):
        self.extensions = {s: sorted({i["ext"] for i in pool}) for s, pool in self.pools.items()}
        self.folders = {s: sorted({i["folder"] for i in pool}, key=self.natural) for s, pool in self.pools.items()}
        self.sorted.clear()
        self.path_index = None
        self.memories = None
        self.album_cache = None
        self.premake_timer.start()
        self.text_delay.start()

    # ------------------------------------------------------------ idle thumbnails

    def quiet(self):
        """Background work is welcome: no scan, no tag reading and no open viewer (videos need the decoder)."""
        if app.status.get("busy") or self.reader.busy:
            return False
        return not (self.window and self.window.property("viewerOpen"))

    def premake(self):
        """Queue thumbnails for the newest pictures and videos, the cards most likely to be seen first."""
        if not self.quiet():
            self.premake_timer.start()
            return
        rows = self.ordered("Pictures", 0)[:PREMAKE_PICTURES] + self.ordered("Videos", 0)[:PREMAKE_VIDEOS]
        for item in rows:
            fid = item["fid"]
            self.thumbs.lookup(fid, item["size"], item["modified"], item["section"] == "Videos",
                               lambda fid=fid: app.checked_path(fid), background=True)
        if self.thumbs.idle:
            self.idle_pump.start()

    def pump_idle(self):
        if not self.thumbs.idle:
            self.idle_pump.stop()
        else:
            self.thumbs.pump()

    # ------------------------------------------------------------ document text

    def queue_documents(self):
        """Queue documents whose text is missing or stale, newest first. Rows of removed files are dropped;
        rows of files on offline drives are kept, since those files are still in the index."""
        if not self.texts.ok:
            return
        if app.status.get("busy"):
            self.text_delay.start()
            return
        live = app.files
        with self.texts.lock:
            gone = [f for f in self.texts.known if f not in live]
        if gone:
            self.text_reader.drop(gone)
            self.texts.forget(gone)
        fresh, indexed = self.texts.fresh, docread.INDEXED
        docs = [i for i in self.items if i["ext"] in indexed and not fresh(i["fid"], i["size"], i["modified"])]
        docs.sort(key=lambda i: i["modified"], reverse=True)
        self.text_reader.want([(i["fid"], i["ext"], i["size"], i["modified"]) for i in docs])

    def pulse_text(self):
        """Once a second: hold reading while a scan, tag reading or a video needs the machine, and tell the
        window when progress changed."""
        try:
            video = bool(self.window and self.window.property("videoOpen"))
        except RuntimeError:                 # the window was closed; the library may outlive it
            self.window, video = None, False
        self.text_reader.hold(self.text_paused or video or app.status.get("busy") or self.reader.busy)
        # Hashing waits for everything else that needs the disk, document reading included.
        busy = video or app.status.get("busy") or self.reader.busy
        reading = self.text_reader.busy and not self.text_reader.held.is_set()
        self.dup_worker.hold(self.dup_paused or busy or reading)
        if self.dup_worker.wanted is not None and self.dup_worker.wanted is not app.files and not app.status.get("busy"):
            self.dup_worker.want(app.files)      # the index changed: check new and changed files
        info = self.dupStatus()
        if info != self.dup_shown:
            self.dup_shown = info
            self.dupesProgress.emit(info)
        if self.texts.version != self.content_version:   # new text: cached search results are stale
            self.content_version = self.texts.version
            self.content_cache.clear()
        info = self.textStatus()
        if info != self.text_shown:
            self.text_shown = info
            self.textProgress.emit(info)

    def content_found(self, text, hits):
        if len(self.content_cache) > 16:
            self.content_cache.clear()
        self.content_cache[text] = hits
        self.contentReady.emit()

    @Slot(result='QVariantMap')
    def textStatus(self):
        info = self.text_reader.status()
        info["paused"] = self.text_paused
        info["problem"] = self.texts.problem
        return info

    @Slot(bool)
    def pauseReading(self, on):
        self.text_paused = bool(on)
        self.pulse_text()

    # ------------------------------------------------------------ live folder watching

    def sync_watchers(self):
        """Watch each online root on an internal drive. A root inside another watched root needs no watcher."""
        wanted = []
        for root, ok in self.online.items():
            key = os.path.normcase(root)
            if ok and not any(key != os.path.normcase(o) and app.inside(key, [os.path.normcase(o)])
                              for o in self.online if self.online[o]):
                wanted.append(root)
        for root in list(self.watchers):
            w = self.watchers[root]
            if root not in wanted or not w.thread.is_alive():
                w.stop()
                del self.watchers[root]
        for root in wanted:
            if root not in self.watchers and watch.watchable(root):
                w = watch.Watcher(root, self.noticed, self.overflow, self.renamed)
                if w.ok:
                    self.watchers[root] = w
                else:
                    w.stop()

    def noticed(self, path):
        """Watcher thread: remember a changed path. Luma's own data folder is ignored."""
        if os.path.normcase(path).startswith(self.ignore):
            return
        with self.dirty_lock:
            first = not self.dirty
            self.dirty.add(path)
        if first:
            self._noticed.emit()

    def renamed(self, old, new):
        """Watcher thread: Windows reported a rename. Kept as a hint for recognizing moved files."""
        with self.dirty_lock:
            if len(self.renames) < 10000:
                self.renames.append((old, new))

    def overflow(self, root):
        """Watcher thread: Windows dropped notices, so a full rescan is needed."""
        with self.dirty_lock:
            self.overflowed = True
        self._noticed.emit()

    def schedule_live(self):
        """Wait for 1.5 s of quiet, but never longer than 6 s while a copy keeps writing."""
        now = time.monotonic()
        if not self.live_timer.isActive():
            self.first_notice = now
        if now - self.first_notice < 6:
            self.live_timer.start(1500)

    def apply_live(self):
        if self.live_busy or app.status["busy"]:
            self.live_timer.start(2000)          # a scan is running: apply the changes after it
            return
        with self.dirty_lock:
            paths, self.dirty = self.dirty, set()
            renames, self.renames = self.renames, []
            overflowed, self.overflowed = self.overflowed, False
        if overflowed:
            app.start()
            self.liveUpdated.emit(dict(rescan=True))
            return
        if not paths:
            return
        self.live_busy = True
        threading.Thread(target=lambda: self._applied.emit(self.run_live(paths, renames)), name="live",
                         daemon=True).start()

    @staticmethod
    def run_live(paths, renames=()):
        try:
            return app.update(paths, renames)
        except Exception:
            return None

    def live_done(self, counts):
        self.live_busy = False
        if counts:
            self.refresh()
            self.liveUpdated.emit(counts)
        with self.dirty_lock:
            more = bool(self.dirty or self.overflowed)
        if more:
            self.schedule_live()

    # ------------------------------------------------------------ moved and renamed files

    def carry(self, pending):
        """Make user data follow files that moved: favorites, progress, history, the saved queue, labels,
        playlists, cached tags and thumbnails. Returns {old fid: new fid} for the moves applied."""
        if not pending:
            return {}
        moved = {old: new for old, (new, _) in pending.items()}
        self.activity.carry(moved)
        self.texts.rekey(moved)
        self.dups.rekey(moved)
        self.favs = set(self.activity.favorites())
        self.meta.rekey(moved)
        for old, new in moved.items():
            if old in self.known:
                self.known[new] = dict(self.known.pop(old), fid=new)
        self.thumbs.rekey(moved)
        labels = app.state["labels"]
        # Playlists store paths, which older Luma versions also read, so the paths themselves are updated.
        paths = {}
        for old, (new, path) in pending.items():
            record = app.files.get(new)
            if record:
                paths[path] = record[0]
        lists = app.state["lists"]
        # Course overrides and folder rules name folders: they follow folders that were renamed or moved whole.
        folders = course_rules.rewrite_folders(app.state.get("courses"), app.state.get("rules"),
                                               course_rules.folder_moves(paths.items()))
        if any(f in moved for f in labels) or any(p in paths for songs in lists.values() for p in songs) or folders:
            before = app.state
            relabeled = {f: v for f, v in labels.items() if f not in moved}
            relabeled.update((moved[f], v) for f, v in labels.items() if f in moved)
            app.state = dict(before, labels=relabeled,
                             lists={name: [paths.get(p, p) for p in songs] for name, songs in lists.items()})
            if folders:
                app.state["courses"], app.state["rules"] = folders
            try:
                app.save()
            except OSError:
                app.state = before           # library.json unwritable: index.db keeps the moves for next time
                return moved
        app.forget_moves(pending)
        return moved

    def requeue(self, moved):
        """Point the play queue at the moved files' new cards."""
        by_id = self.by_id
        swap = lambda rows: [by_id.get(moved.get(i.get("fid"), ""), i) for i in rows]
        self.queue, self.original = swap(self.queue), swap(self.original)

    # ------------------------------------------------------------ media details

    def apply_meta(self, item, known):
        """Fill photo dates, song tags and video durations. Untagged songs fall back to their names and folders."""
        known = known or {}
        if item["section"] == "Videos":
            item["duration"] = known.get("duration") or 0
            self.find[item["fid"]] = item["path"].casefold()
            return
        if item["section"] == "Pictures":
            item["taken"] = known.get("taken") or item["modified"]
            self.find[item["fid"]] = item["path"].casefold()
            return
        guess = metadata.name_tags(item["name"])
        item["title"] = known.get("title") or guess["title"] or item["name"]
        item["artist"] = known.get("artist") or known.get("albumartist") or guess.get("artist") or "Unknown artist"
        folder = item["folder"]
        folder_name = self.folder_names.get(folder)
        if folder_name is None:
            folder_name = self.folder_names[folder] = os.path.basename(folder)
        album = known.get("album")
        item["album"] = album or folder_name or folder
        item["akey"] = metadata.album_key(album or folder_name, known.get("albumartist") or "", folder)
        item["track"] = known.get("track") or 0
        item["disc"] = known.get("disc") or 0
        item["year"] = known.get("year") or 0
        item["albumartist"] = known.get("albumartist") or ""
        art = known.get("art")
        item["art"] = QUrl.fromLocalFile(str(self.covers_dir / art)).toString() if art else ""
        self.find[item["fid"]] = " ".join((item["path"], item["title"], item["artist"], item["album"])).casefold()

    def start_reader(self):
        jobs = getattr(self, "pending", None)
        if not jobs or self.reader.busy:
            return
        self.pending = []
        # Albums that already have saved art, so the reader skips reading their pictures again.
        have = {i["akey"] for i in self.pools.get("Music", []) if i["art"]}
        self.reader.start(jobs, have, app.checked_path)

    def _merge_meta(self, batch):
        if batch is None:
            live = app.files
            gone = [f for f in self.known if f not in live]
            if gone and not app.status.get("busy"):
                self.meta.forget(gone)
                for f in gone:
                    self.known.pop(f, None)
            self.start_reader()
            self.metaChanged.emit()
            return
        self.meta.save(batch)
        for record in batch:
            self.known[record["fid"]] = record
            item = self.by_id.get(record["fid"])
            if item and item["size"] == record["size"] and item["modified"] == record["modified"]:
                self.apply_meta(item, record)
        self.sorted.clear()
        self.memories = None
        self.album_cache = None
        self.metaChanged.emit()

    @Slot(result='QVariantMap')
    def metaStatus(self):
        return dict(busy=self.reader.busy, done=self.reader.done, total=self.reader.total)

    @Slot(str, result='QVariantMap')
    def details(self, fid):
        """Taken date, camera and pixel size for the viewer's info panel."""
        item = self.by_id.get(fid)
        if not item:
            return {}
        known = self.known.get(fid) or {}
        out = dict(taken=known.get("taken") or 0, camera=known.get("camera") or "",
                   width=known.get("width") or 0, height=known.get("height") or 0)
        if item["section"] == "Pictures" and not out["width"]:
            try:
                size = QImageReader(str(app.checked_path(fid))).size()
                out["width"], out["height"] = max(0, size.width()), max(0, size.height())
            except (KeyError, OSError, ValueError, RuntimeError):
                pass
        return out

    def shutdown(self):
        self.reader_delay.stop()                 # nothing may start reading once Luma is closing
        self.live_timer.stop()
        self.premake_timer.stop()
        self.idle_pump.stop()
        self.text_delay.stop()
        self.text_pulse.stop()
        self.text_reader.shutdown()
        self.searcher.shutdown()
        self.texts.close()
        self.dup_worker.shutdown()
        self.dups.close()
        for w in self.watchers.values():
            w.stop()
        self.watchers.clear()
        self.reader.shutdown()
        self.thumbs.shutdown()
        self.meta.close()
        self.activity.close()


    @Slot(str, result='QVariantList')
    def subtitles(self, fid):
        """Subtitle files beside a video: Movie.srt, Movie.en.srt or Movie.vtt."""
        try:
            return subtitle_files.beside(app.checked_path(fid))
        except (KeyError, OSError, ValueError, RuntimeError):
            return []

    @Slot(str, int, int)
    def savePosition(self, fid, position, duration):
        if fid in self.by_id:
            self.activity.save_position(fid, position, duration)

    @Slot(str, int, int)
    def saveReading(self, fid, page, pages):
        self.activity.save_reading(fid, page, pages)

    @Slot(str, result=int)
    def readingAt(self, fid):
        return self.activity.reading_at(fid)

    @Slot(str, result=int)
    def resumeAt(self, fid):
        return self.activity.resume_at(fid)

    @Slot(str)
    def markPlayed(self, fid):
        if fid in self.by_id:
            self.activity.played(fid)

    @Slot(str, result=bool)
    def toggleFavorite(self, fid):
        if fid not in self.by_id:
            return False
        on = self.activity.toggle_favorite(fid)
        (self.favs.add if on else self.favs.discard)(fid)
        return on

    @Slot(str, result=bool)
    def isFavorite(self, fid):
        return fid in self.favs

    @Slot(str, str, str, result=str)
    def change(self, action, value="", fid=""):
        import copy
        old = copy.deepcopy(app.state)
        self.course_epoch = getattr(self, "course_epoch", 0) + 1       # labels and folders decide courses
        try:
            if action == "stop":
                app.cancel()
                return ""
            if action in ("pause", "resume"):
                app.set_paused(action == "pause")
                return ""
            if action in ("add", "remove", "scan", "exclude", "include"):
                if app.status["busy"]:
                    return "Wait for the scan to finish or cancel it."
                roots = app.state["roots"]
                skip = app.state.setdefault("exclude", [])
                if action == "add":
                    path = Path(value).resolve(strict=True)
                    if not value.strip() or not path.is_dir() or str(path).startswith("\\"):
                        return "Select a local folder."
                    if str(path) not in roots:
                        roots.append(str(path))
                elif action == "remove":
                    roots.remove(value)
                    # Exclusions only make sense inside a registered folder.
                    keys = [os.path.normcase(r) for r in roots]
                    skip[:] = [p for p in skip if app.inside(os.path.normcase(p), keys)]
                elif action == "exclude":
                    path = Path(value).resolve(strict=True)
                    key = os.path.normcase(str(path))
                    owners = [r for r in roots if app.inside(key, [os.path.normcase(r)])]
                    if not path.is_dir() or not owners:
                        return "Choose a folder inside one of your folders."
                    if any(key == os.path.normcase(r) for r in roots):
                        return "Remove the whole folder instead of excluding it."
                    if not any(key == os.path.normcase(p) for p in skip):
                        skip.append(str(path))
                elif action == "include":
                    skip.remove(value)
                app.save()
                app.start()
                return ""
            if action == "label":
                if value:
                    assert value in SECTIONS[describe(fid, app.files[fid])["section"]]
                    app.state["labels"][fid] = value
                else:
                    app.state["labels"].pop(fid, None)
            elif action in ("create", "toggle"):
                lists = app.state["lists"]
                if action == "create":
                    value = valid_name(value, lists)
                    if not value:
                        return "Choose a new playlist name."
                    lists[value] = []
                if fid:
                    track = app.files[fid][0]
                    songs = lists[value]
                    (songs.remove if track in songs else songs.append)(track)
            else:
                return "Unknown action."
            app.save()
            if action == "label" and fid in self.by_id:
                self.by_id[fid].update(describe(fid, app.files[fid]))
                self.sorted.clear()
            return ""
        except (OSError, ValueError, KeyError, RuntimeError, AssertionError):
            app.state = old
            return "Could not save changes. Check the folder and permissions."

    @Slot(str, str, result=bool)
    def contains(self, playlist, path):
        return path in app.state["lists"].get(playlist, [])

    @Slot(str, result=QUrl)
    def source(self, fid):
        try:
            return QUrl.fromLocalFile(str(app.checked_path(fid)))
        except (KeyError, OSError, ValueError, RuntimeError):
            return QUrl()

    @Slot(str)
    def requestPreview(self, fid):
        """Prepare a document's preview on its own thread; previewReady brings it. The window never waits."""
        self.text_reader.first(fid)
        self.preview_wanted = fid
        try:
            p = app.checked_path(fid)
            st = p.stat()
        except (KeyError, OSError, ValueError, RuntimeError):
            QTimer.singleShot(0, lambda: self.previewReady.emit(fid, {
                "kind": "error", "note": "This file is not available. Its drive may be disconnected."}))
            return
        cached = self.previews.get(fid)
        if cached and cached[:2] == (st.st_size, st.st_mtime_ns):
            QTimer.singleShot(0, lambda: self.previewReady.emit(fid, cached[2]))
            return

        def work():
            try:
                out = docread.preview(p)
            except Exception:                      # never let a bad file take a thread's error to the window
                out = {"kind": "error", "note": "This file could not be read."}
            self._previewDone.emit(fid, (st.st_size, st.st_mtime_ns, out))
        threading.Thread(target=work, name="preview", daemon=True).start()

    def preview_done(self, fid, result):
        self.previews[fid] = result
        while len(self.previews) > 6:
            self.previews.pop(next(iter(self.previews)))
        if fid == self.preview_wanted:
            self.previewReady.emit(fid, result[2])

    @Slot(str)
    def copy(self, text):
        QGuiApplication.clipboard().setText(text)

    @Slot(QUrl, result=str)
    def local(self, url):
        return url.toLocalFile()
