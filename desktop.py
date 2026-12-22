import os
import re
import sys
import time
import random
from operator import itemgetter
from pathlib import Path
from sound import Equalizer
from PySide6.QtGui import QImage, QImageReader
from PySide6.QtCore import QObject, Slot, Signal, QUrl, QLockFile, QTimer, QAbstractListModel, QModelIndex, Qt, QByteArray
from thumbs import Thumbs
from activity import Activity
import meta as metadata
import threading
import watch
from PySide6.QtGui import QIcon, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6 import QtQuick, QtMultimedia, QtPdf
import app

BASE = Path(__file__).parent
SECTIONS = {
    "Videos": ["Movies", "Knowledge & Learning", "Unsorted"],
    "Music": [],
    "Pictures": ["Photos", "Screenshots"],
    "Documents": ["PDF", "Word", "Spreadsheets", "Presentations", "Text & other"]
}
DOCS = {x: group for group, extensions in zip(SECTIONS["Documents"],
        ["pdf", "doc docx odt rtf", "xls xlsx ods csv", "ppt pptx odp"])
        for x in extensions.split()}
LEARN = re.compile(r'learn|knowledge|tutorial|lecture|lesson|course|education|training|workshop|masterclass|webinar|how[ ._-]?to|programming|udemy|coursera|khan academy|documentary', re.I)
BROWSABLE = {"Videos", "Music", "Photos", "Screenshots", "Documents"}
PREMAKE_DELAY = 20000        # ms after the library loads or changes
PREMAKE_PICTURES = 240
PREMAKE_VIDEOS = 60
MOVIE = re.compile(r'movies?|cinema|films?|blu[ ._-]?ray|brrip|imdb|dvdrip', re.I)


def natural(text):
    return tuple((1, int(part)) if part.isdecimal() else (0, part)
                 for part in re.split(r'(\d+)', text.casefold()))


UNIT = re.compile(r'\b(?:module|chapter|unit)[ ._-]*\d+', re.I)
FAVORITES = ":favorites"
ALBUM = ":album:"
ARTIST = ":artist:"
SUBTITLE_EXT = (".srt", ".vtt")
SUBTITLE_MAX = 4 << 20
CUE_TIME = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})")
TAGS = re.compile(r"<[^>]{0,200}>|\{\\[^}]{0,200}\}")
_folder_category = {}


def folder_category(folder):
    """Closest explicit folder name wins. Cached because many files share a folder."""
    hit = _folder_category.get(folder)
    if hit is None:
        hit = ""
        for part in reversed(folder.split(os.sep)):
            if LEARN.search(part):
                hit = "Knowledge & Learning"
                break
            if MOVIE.search(part):
                hit = "Movies"
                break
        _folder_category[folder] = hit
    return hit


def category(path):
    cut = max(path.rfind("\\"), path.rfind("/"))
    hit = folder_category(path[:cut])
    if hit:
        return hit
    stem = path[cut + 1:].rpartition(".")[0] or path[cut + 1:]
    if LEARN.search(stem) or UNIT.search(stem):
        return "Knowledge & Learning"
    if MOVIE.search(stem):
        return "Movies"
    return "Unsorted"


def parse_subtitles(raw):
    """SRT or WebVTT bytes to [[start_ms, end_ms, text], ...]. Markup is removed; text stays plain."""
    for encoding in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        return []
    cues = []
    for block in re.split(r"\r?\n\s*\r?\n", text.replace("\r\n", "\n")):
        lines = [l for l in block.strip().split("\n") if l.strip()]
        for k, line in enumerate(lines):
            if "-->" in line:
                a, _, b = line.partition("-->")
                ta, tb = CUE_TIME.search(a), CUE_TIME.search(b)
                if not ta or not tb:
                    break

                def ms(m):
                    h, mi, s, f = m.groups()
                    return ((int(h or 0) * 60 + int(mi)) * 60 + int(s)) * 1000 + int(f.ljust(3, "0")[:3])
                body = "\n".join(TAGS.sub("", l).strip() for l in lines[k + 1:]).strip()
                if body:
                    cues.append([ms(ta), ms(tb), body[:500]])
                break
        if len(cues) >= 20000:
            break
    cues.sort(key=lambda c: c[0])
    return cues


class Covers(QtQuick.QQuickImageProvider):
    def __init__(self):
        super().__init__(QtQuick.QQuickImageProvider.Image)
        self.image = QImage()

    def requestImage(self, key, size, requested):
        image = self.image
        size.setWidth(image.width())
        size.setHeight(image.height())
        return image


def describe(fid, record):
    path, original, ext, size, modified, indexed = record
    section = "Pictures" if original in SECTIONS["Pictures"] else original
    if section not in SECTIONS:
        return
    override = app.state["labels"].get(fid, "")
    label = original
    if section == "Videos":
        label = category(path)
    elif section == "Documents":
        label = DOCS.get(ext, "Text & other")
    if override in SECTIONS[section]:
        label = override
    cut = max(path.rfind("\\"), path.rfind("/"))
    folder, title = path[:cut], path[cut + 1:]
    if folder.endswith(":"):
        folder += os.sep
    # Every row carries the same keys so QML list models keep stable roles.
    return dict(fid=fid, path=path, title=title, name=title, folder=folder, section=section,
                ext=ext, size=size, modified=modified, indexed=indexed, label=label, override=override,
                taken=modified, artist="", album="", akey="", track=0, disc=0, year=0, art="")


TIMELINE_KIND, TIMELINE_TITLE, TIMELINE_SUB, TIMELINE_ITEMS, TIMELINE_YEAR = range(Qt.UserRole + 1, Qt.UserRole + 6)


class Timeline(QAbstractListModel):
    """Month headers and rows of photos. Rows are built only when a view asks for them,
    so a library of 100,000 photos costs one pass to group and nothing per hidden row."""

    def __init__(self):
        super().__init__()
        self.rows = []          # (kind, title, subtitle, start, end, year)
        self.items = []
        self.years = []

    def roleNames(self):
        return {TIMELINE_KIND: QByteArray(b"kind"), TIMELINE_TITLE: QByteArray(b"title"),
                TIMELINE_SUB: QByteArray(b"sub"), TIMELINE_ITEMS: QByteArray(b"items"),
                TIMELINE_YEAR: QByteArray(b"year")}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role):
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        kind, title, sub, start, end, year = self.rows[index.row()]
        if role == TIMELINE_KIND:
            return kind
        if role == TIMELINE_TITLE:
            return title
        if role == TIMELINE_SUB:
            return sub
        if role == TIMELINE_YEAR:
            return year
        if role == TIMELINE_ITEMS:
            return [dict(fid=i["fid"], n=start + k, title=i["title"]) for k, i in enumerate(self.items[start:end])]
        return None

    def build(self, items, columns):
        columns = max(1, columns)
        rows, years = [], []
        month, start = None, 0

        def flush(end):
            if month is None:
                return
            count = end - start
            rows.append(("month", time.strftime("%B %Y", time.localtime(items[start]["taken"])),
                         f"{count} photo{'s' if count != 1 else ''}", start, start, month[0]))
            for a in range(start, end, columns):
                rows.append(("row", "", "", a, min(end, a + columns), month[0]))

        for n, item in enumerate(items):
            t = time.localtime(item["taken"])
            key = (t.tm_year, t.tm_mon)
            if key != month:
                flush(n)
                if not years or years[-1]["year"] != t.tm_year:
                    years.append(dict(year=t.tm_year, row=len(rows)))
                month, start = key, n
        flush(len(items))
        self.beginResetModel()
        self.rows, self.items, self.years = rows, items, years
        self.endResetModel()


class Library(QObject):
    thumbReady = Signal(str, str)
    metaChanged = Signal()
    _metaArrived = Signal(object)
    liveUpdated = Signal("QVariantMap")      # files changed on disk and the views were updated
    _noticed = Signal()                      # a watcher thread saw a change
    _applied = Signal(object)                # a live update finished on its worker thread

    def __init__(self):
        super().__init__()
        self.thumbs = Thumbs(app.home / "thumbs", self)
        self.thumbs.ready.connect(self.thumbReady)
        self.activity = Activity(app.home / "activity.db")
        self.favs = set(self.activity.favorites())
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

    def setup(self, engine):
        engine.rootContext().setContextProperty("library", self)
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
        if item["section"] in ("Pictures", "Music"):
            known = self.known.get(fid)
            fresh = known and known["size"] == item["size"] and known["modified"] == item["modified"]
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
        self.rebuilt()

    def rebuilt(self):
        self.extensions = {s: sorted({i["ext"] for i in pool}) for s, pool in self.pools.items()}
        self.folders = {s: sorted({i["folder"] for i in pool}, key=self.natural) for s, pool in self.pools.items()}
        self.sorted.clear()
        self.memories = None
        self.album_cache = None
        self.premake_timer.start()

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
                w = watch.Watcher(root, self.noticed, self.overflow)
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
            overflowed, self.overflowed = self.overflowed, False
        if overflowed:
            app.start()
            self.liveUpdated.emit(dict(rescan=True))
            return
        if not paths:
            return
        self.live_busy = True
        threading.Thread(target=lambda: self._applied.emit(self.run_live(paths)), name="live", daemon=True).start()

    @staticmethod
    def run_live(paths):
        try:
            return app.update(paths)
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

    # ------------------------------------------------------------ media details

    def apply_meta(self, item, known):
        """Fill photo dates and song tags. Untagged songs fall back to their names and folders."""
        known = known or {}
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
        self.live_timer.stop()
        self.premake_timer.stop()
        self.idle_pump.stop()
        for w in self.watchers.values():
            w.stop()
        self.watchers.clear()
        self.reader.shutdown()
        self.thumbs.shutdown()
        self.meta.close()
        self.activity.close()

    @Slot(str, result=QUrl)
    def cover(self, folder):
        return self.source(self.art[folder]) if folder in self.art else QUrl()

    @Slot(str, result="QVariantList")
    def foldersFor(self, section):
        return self.folders[section]

    def natural(self, text):
        key = self.nat.get(text)
        if key is None:
            key = self.nat[text] = natural(text)
        return key

    def ordered(self, section, order):
        """Each section is sorted once per order and reused until the index or labels change."""
        rows = self.sorted.get((section, order))
        if rows is None:
            pool, nat = self.pools[section], self.natural
            if order in (2, 7):
                rows = sorted(pool, key=lambda i: nat(i["title"]), reverse=order == 7)
            elif order == 5:
                rows = sorted(pool, key=lambda i: (nat(i["folder"]), nat(i["title"])))
            elif order == 6:
                rows = sorted(pool, key=lambda i: (nat(i["label"]), nat(i["title"])))
            elif order == 9:
                rows = sorted(pool, key=itemgetter("indexed", "modified"), reverse=True)
            else:
                # Photos sort by the date they were taken. For other files that is the modified date.
                field = {0: "taken", 1: "taken", 3: "size", 4: "ext", 8: "size"}[order]
                rows = sorted(pool, key=itemgetter(field), reverse=order in (0, 3))
            self.sorted[(section, order)] = rows
        return rows

    def decorate(self, rows, progress=None):
        """Copies with per-viewer state. Every row has the same keys for QML models."""
        progress = self.activity.progress() if progress is None else progress
        favs = self.favs
        return [dict(i, fav=i["fid"] in favs, progress=progress.get(i["fid"], 0.0)) for i in rows]

    @Slot(str, str, str, str, str, int, int, result='QVariantMap')
    def query(self, section, term, label, ext, playlist, order, limit):
        term = term.casefold()
        folder = self.folder
        rows = self.ordered(section, order)
        if playlist == FAVORITES:
            keep = self.favs
            rows = [i for i in rows if i["fid"] in keep]
        elif playlist.startswith(ALBUM):
            key = playlist[len(ALBUM):]
            rows = sorted((i for i in self.pools["Music"] if i["akey"] == key),
                          key=lambda i: (i["disc"], i["track"] or 9999, self.natural(i["name"])))
        elif playlist.startswith(ARTIST):
            name = playlist[len(ARTIST):].casefold()
            rows = sorted((i for i in self.pools["Music"] if name in (i["artist"].casefold(), i["albumartist"].casefold())),
                          key=lambda i: (-(i["year"] or 0), self.natural(i["album"]), i["disc"], i["track"] or 9999))
        elif playlist:
            tracks = set(app.state["lists"].get(playlist, []))
            rows = [i for i in rows if i["path"] in tracks]
        if term or folder or label or ext:
            find = self.find
            rows = [i for i in rows if (not term or term in find.get(i["fid"], ""))
                    and (not folder or folder == i["folder"])
                    and (not label or i["label"] == label)
                    and (not ext or i["ext"] == ext)]
        self.results = rows
        return dict(rows=self.decorate(rows[:limit]), total=len(rows),
                    extensions=self.extensions[section])

    @Slot(int, int, result='QVariantMap')
    def resultWindow(self, n, span):
        """Rows around position n of the current results, so the viewer can step through all of them."""
        total = len(self.results)
        if not total:
            return dict(rows=[], offset=0, total=0)
        n = max(0, min(total - 1, n))
        start = max(0, min(n - span // 2, total - span))
        return dict(rows=self.decorate(self.results[start:start + span]), offset=start, total=total)

    @Slot(int)
    def layoutTimeline(self, columns):
        self.timeline.build(self.results, columns)

    @Slot(result='QVariantList')
    def timelineYears(self):
        return self.timeline.years

    def music_groups(self):
        if self.album_cache is None:
            albums, artists = {}, {}
            for i in self.pools.get("Music", []):
                a = albums.get(i["akey"])
                if a is None:
                    a = albums[i["akey"]] = dict(key=i["akey"], album=i["album"], artist=i["albumartist"],
                                                 count=0, year=0, art=i["art"], fid=i["fid"], folder=i["folder"],
                                                 artists=set())
                a["count"] += 1
                a["year"] = max(a["year"], i["year"] or 0)
                a["artists"].add(i["artist"])
                if not a["art"] and i["art"]:
                    a["art"] = i["art"]
                for name in {i["artist"], i["albumartist"]} - {""}:
                    p = artists.get(name.casefold())
                    if p is None:
                        p = artists[name.casefold()] = dict(name=name, count=0, albums=set(), art="", fid=i["fid"])
                    p["count"] += 1
                    p["albums"].add(i["akey"])
                    if not p["art"] and i["art"]:
                        p["art"] = i["art"]
            for a in albums.values():
                if not a["art"] and a["folder"] in self.art:
                    a["art"] = self.source(self.art[a["folder"]]).toString()
                names = a.pop("artists")
                if not a["artist"]:          # no album artist tag: one track artist, or several
                    a["artist"] = next(iter(names)) if len(names) == 1 else "Various artists"
            for p in artists.values():
                p["albums"] = len(p["albums"])
            nat = self.natural
            self.album_cache = (sorted(albums.values(), key=lambda a: nat(a["album"])),
                                sorted(artists.values(), key=lambda p: nat(p["name"])))
        return self.album_cache

    @Slot(str, result='QVariantList')
    def albums(self, term):
        term = term.casefold()
        rows = self.music_groups()[0]
        return [a for a in rows if term in a["album"].casefold() or term in a["artist"].casefold()] if term else rows

    @Slot(str, result='QVariantList')
    def artists(self, term):
        term = term.casefold()
        rows = self.music_groups()[1]
        return [p for p in rows if term in p["name"].casefold()] if term else rows

    @Slot(str, result='QVariantMap')
    def album(self, key):
        return next((a for a in self.music_groups()[0] if a["key"] == key), {})

    @Slot(str, result='QVariantMap')
    def nextInFolder(self, fid):
        """The next video in the same folder by natural name order, like the next episode or lesson."""
        item = self.by_id.get(fid)
        if not item or item["section"] != "Videos":
            return {}
        siblings = sorted((i for i in self.pools["Videos"] if i["folder"] == item["folder"]),
                          key=lambda i: self.natural(i["name"]))
        for a, b in zip(siblings, siblings[1:]):
            if a is item:
                return self.decorate([b])[0]
        return {}

    @Slot(str, result='QVariantList')
    def subtitles(self, fid):
        """Subtitle files beside a video: Movie.srt, Movie.en.srt or Movie.vtt.

        Only files in the video's own folder are read, text only, and nothing in them is run."""
        try:
            video = app.checked_path(fid)
            folder = video.parent
            stem = video.stem.casefold()
            names = sorted(os.listdir(folder))
        except (KeyError, OSError, ValueError, RuntimeError):
            return []
        out = []
        for name in names:
            low = name.casefold()
            if not low.endswith(SUBTITLE_EXT) or not (low.startswith(stem + ".")):
                continue
            path = folder / name
            try:
                if path.resolve(strict=True).parent != folder.resolve() or not path.is_file() \
                        or path.stat().st_size > SUBTITLE_MAX:
                    continue
                raw = path.read_bytes()
            except OSError:
                continue
            cues = parse_subtitles(raw)
            if cues:
                middle = name[len(video.stem):].strip(".").rpartition(".")[0]
                out.append(dict(label=(middle or "External") + "   ·   " + name.rpartition(".")[2].upper(), cues=cues))
            if len(out) >= 8:
                break
        return out

    def pick(self, fids, limit, sections=None):
        out = []
        for fid in fids:
            item = self.by_id.get(fid)
            if item and (sections is None or item["section"] in sections):
                out.append(item)
                if len(out) >= limit:
                    break
        return out

    def on_this_day(self):
        today = time.localtime()
        key = (id(self.snapshot), today.tm_yday)
        if not self.memories or self.memories[0] != key:
            found = []
            for item in self.ordered("Pictures", 0):
                t = time.localtime(item["taken"])
                if t.tm_mon == today.tm_mon and t.tm_mday == today.tm_mday and t.tm_year < today.tm_year:
                    found.append(item)
                    if len(found) >= 60:
                        break
            self.memories = (key, found)
        return self.memories[1]

    @Slot(result='QVariantList')
    def shelves(self):
        """Home rows built from real records only. Empty rows are left out."""
        progress = self.activity.progress()
        recent = self.activity.recent()
        out = []

        def add(key, title, subtitle, kind, rows, section, filter=""):
            if rows:
                out.append(dict(key=key, title=title, subtitle=subtitle, kind=kind, section=section,
                                filter=filter, rows=self.decorate(rows, progress)))
        add("continue", "Continue watching", "Pick up where you left off", "video",
            self.pick(self.activity.in_progress(), 20, ("Videos",)), "Videos")
        add("added", "Recently added", "New in your folders", "mixed", self.ordered("Home", 9)[:24], "Home")
        add("favorites", "Favorites", "Everything you love, in one place", "mixed",
            self.pick(self.activity.favorites(), 30), "Home", FAVORITES)
        memories = self.on_this_day()
        if memories:
            add("memories", "On this day", "Photos from past years", "photo", memories[:24], "Pictures")
        else:
            add("photos", "Recent photos", "Latest pictures", "photo", self.ordered("Pictures", 0)[:24], "Pictures")
        add("played", "Recently played", "Your music", "music", self.pick(recent, 24, ("Music",)), "Music")
        learning = [i for i in self.ordered("Videos", 0) if i["label"] == "Knowledge & Learning"][:24]
        add("learning", "Keep learning", "Courses and lessons", "video", learning, "Videos", "Knowledge & Learning")
        add("movies", "Movies", "From your collection", "video",
            [i for i in self.ordered("Videos", 0) if i["label"] == "Movies"][:24], "Videos", "Movies")
        add("docs", "Jump back in", "Recent documents", "doc",
            self.pick(recent, 16, ("Documents",)) or self.ordered("Documents", 0)[:16], "Documents")
        return out

    @Slot(str, int, int)
    def savePosition(self, fid, position, duration):
        if fid in self.by_id:
            self.activity.save_position(fid, position, duration)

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
        try:
            if action == "stop":
                app.stop.set()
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
                    if not value or value in lists:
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

    @Slot(str, result=str)
    def preview(self, fid):
        try:
            p = app.checked_path(fid)
            if p.suffix.lower() in ".txt .md .csv .json .log .docx .xlsx .pptx".split():
                return app.preview(p, p.suffix[1:].lower()) or "No readable text."
        except Exception:
            pass
        return "Preview unavailable. Copy the path to open this file in a trusted application."

    @Slot(str)
    def copy(self, text):
        QGuiApplication.clipboard().setText(text)

    @Slot(QUrl, result=str)
    def local(self, url):
        return url.toLocalFile()

    def start_queue(self, tracks, shuffle, first):
        self.original = list(tracks)
        self.queue = list(tracks)
        if shuffle:
            chosen = self.queue.pop(first) if 0 <= first < len(self.queue) else None
            random.shuffle(self.queue)
            if chosen:
                self.queue.insert(0, chosen)
            return 0
        return max(first, 0)

    @Slot(bool, int, result=int)
    def enqueue(self, shuffle, index):
        tracks = [i for i in self.results if i["section"] == "Music"]
        first = tracks.index(self.results[index]) if 0 <= index < len(self.results) else -1
        return self.start_queue(tracks, shuffle, first)

    @Slot(bool, result=int)
    def enqueueSection(self, shuffle):
        """Queue the whole music library, for Home's Shuffle button."""
        return self.start_queue(self.ordered("Music", 2), shuffle, -1)

    @Slot("QVariantList", int, bool, result=int)
    def enqueueList(self, fids, index, shuffle):
        tracks = self.pick(fids, len(fids), ("Music",))
        first = next((n for n, i in enumerate(tracks) if 0 <= index < len(fids) and i["fid"] == fids[index]), -1)
        return self.start_queue(tracks, shuffle, first)

    @Slot(bool, int, result=int)
    def setShuffle(self, on, current):
        """Shuffle or restore the remaining queue, keeping the current track playing."""
        if not self.queue:
            return current
        playing = self.queue[current] if 0 <= current < len(self.queue) else None
        if on:
            rest = [i for i in self.original if i is not playing]
            random.shuffle(rest)
            self.queue = ([playing] if playing else []) + rest
            return 0
        self.queue = list(self.original)
        return self.queue.index(playing) if playing in self.queue else 0

    @Slot(int, int, result='QVariantList')
    def upNext(self, index, count):
        return self.decorate(self.queue[index + 1:index + 1 + count])

    @Slot(result=int)
    def queueLength(self):
        return len(self.queue)

    @Slot(int, result='QVariantMap')
    def song(self, index):
        return self.queue[index] if 0 <= index < len(self.queue) else {}


PROBLEMS = re.compile(r"is not installed|not a type|Cannot (load|assign)|failed to load|could not load|ReferenceError|"
                      r"TypeError|Unable to|No such|plugin|Type .* unavailable", re.I)


def selftest(report):
    """Load every QML screen and the codecs a packaged build depends on, then exit.

    Used after trimming the release folder. It scans nothing and touches no library files."""
    import json
    from PySide6.QtCore import qInstallMessageHandler
    from PySide6.QtQml import QQmlComponent
    messages = []
    qInstallMessageHandler(lambda kind, context, text: messages.append(text))
    gui = QGuiApplication(sys.argv)
    QQuickStyle.setStyle("Material")
    engine = QQmlApplicationEngine()
    library = Library()
    library.setup(engine)
    engine.load(QUrl.fromLocalFile(str(BASE / "Main.qml")))
    checks = {"main": bool(engine.rootObjects())}
    if checks["main"]:
        library.attach(engine.rootObjects()[0])
    for name in ("City.qml", "Orbit.qml"):
        component = QQmlComponent(engine, QUrl.fromLocalFile(str(BASE / name)))
        checks[name] = component.status() == QQmlComponent.Ready
        if not checks[name]:
            messages.append(component.errorString())
    formats = {bytes(f).decode() for f in QImageReader.supportedImageFormats()}
    checks["images"] = {"jpg", "png", "gif", "webp", "bmp"} <= formats
    checks["media"] = QtMultimedia.QMediaFormat().supportedFileFormats(QtMultimedia.QMediaFormat.Decode) != []
    QTimer.singleShot(2500, gui.quit)
    gui.exec()
    library.shutdown()
    problems = [m for m in messages if PROBLEMS.search(m) and "PdfDocument" not in m]
    ok = all(checks.values()) and not problems
    Path(report).write_text(json.dumps(dict(ok=ok, checks=checks, problems=problems, formats=sorted(formats),
                                            messages=messages[-40:]), indent=1), encoding="utf-8")
    return 0 if ok else 3


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":
        return selftest(sys.argv[2])
    gui = QGuiApplication(sys.argv)
    gui.setApplicationName("Luma")
    gui.setWindowIcon(QIcon(str(BASE / "luma.ico")))
    lock = QLockFile(str(app.home / "desktop.lock"))
    if not lock.tryLock(100):
        return 1
    QQuickStyle.setStyle("Material")
    engine = QQmlApplicationEngine()
    library = Library()
    library.setup(engine)
    app.load()
    app.start()
    engine.load(QUrl.fromLocalFile(str(BASE / "Main.qml")))
    if not engine.rootObjects():
        return 2
    library.attach(engine.rootObjects()[0])
    gui.aboutToQuit.connect(app.stop.set)
    gui.aboutToQuit.connect(library.shutdown)
    return gui.exec()


if __name__ == "__main__":
    sys.exit(main())

