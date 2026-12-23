"""Size-limited local thumbnail cache for pictures and videos.

Thumbnails are derived data stored under the profile, never beside originals.
Each file name includes the source size and modification time, so edited
files get new thumbnails and stale ones age out through pruning.
"""
import os
from pathlib import Path
from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QImageReader

WIDTH = 384
LIMIT = 256 * 1024 * 1024
QUEUE = 240
VIDEO_TIMEOUT = 10000


class PictureJob(QRunnable):
    def __init__(self, owner, key, path, target):
        super().__init__()
        self.owner, self.key, self.path, self.target = owner, key, path, target

    def run(self):
        ok = False
        try:
            reader = QImageReader(str(self.path))
            reader.setAutoTransform(True)
            reader.setAllocationLimit(512)
            size = reader.size()
            if size.isValid() and size.width() > WIDTH:
                reader.setScaledSize(size.scaled(WIDTH, WIDTH * 4, Qt.KeepAspectRatio))
            image = reader.read()
            ok = not image.isNull() and self.owner.store(image, self.target)
        except Exception:
            ok = False
        self.owner.finished.emit(self.key, ok)


class Thumbs(QObject):
    ready = Signal(str, str)            # fid, file URL
    finished = Signal(str, bool)       # internal: key, success (queued to the main thread)

    def __init__(self, folder, parent=None):
        super().__init__(parent)
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.pending = {}               # key -> fid
        self.images = []                # LIFO: newest request first
        self.videos = []
        self.idle = {}                  # key -> (path, video): made only while nothing on screen waits
        self.idle_ok = lambda: True     # the library says when background work is welcome
        self.running = 0
        self.created = 0
        self.player = None
        self.current = None
        self.finished.connect(self.done, Qt.QueuedConnection)
        self.prune()

    def paths(self, key):
        return self.folder / (key + ".jpg"), self.folder / (key + ".none")

    def lookup(self, fid, size, modified, video, resolve, background=False):
        """Return a cached thumbnail URL, or schedule one and return "".

        background=True queues low-priority work for cards not on screen yet."""
        key = f"{fid}-{int(modified)}-{int(size)}"
        jpg, none = self.paths(key)
        if jpg.exists():
            return QUrl.fromLocalFile(str(jpg)).toString()
        if key in self.idle and not background:
            path, _ = self.idle.pop(key)                 # on screen now: move it to the front
            (self.videos if video else self.images).append((key, path))
            self.pump()
            return ""
        if key in self.pending or none.exists():
            return ""
        try:
            path = resolve()
        except Exception:
            return ""
        self.pending[key] = fid
        if background:
            self.idle[key] = (path, video)
            self.pump()
            return ""
        queue = self.videos if video else self.images
        queue.append((key, path))
        if len(queue) > QUEUE:
            dropped, _ = queue.pop(0)
            self.pending.pop(dropped, None)
        self.pump()
        return ""

    def store(self, image, target):
        part = target.with_suffix(".part")
        if not image.save(str(part), "JPG", 82):
            return False
        os.replace(part, target)
        return True

    def pump(self):
        while self.images and self.running < self.pool.maxThreadCount():
            key, path = self.images.pop()
            self.running += 1
            self.pool.start(PictureJob(self, key, path, self.paths(key)[0]))
        if self.videos and self.current is None:
            self.next_video()
        # Background work, one item at a time, only when the visible cards are done.
        if self.idle and not self.images and not self.videos and not self.running and self.current is None:
            if not self.idle_ok():
                return
            key = next(iter(self.idle))
            path, video = self.idle.pop(key)
            if video:
                self.videos.append((key, path))
                self.next_video()
            else:
                self.running += 1
                self.pool.start(PictureJob(self, key, path, self.paths(key)[0]))

    @Slot(str, bool)
    def done(self, key, ok):
        if key.startswith("video:"):
            key = key[6:]
        else:
            self.running -= 1
        fid = self.pending.pop(key, None)
        jpg, none = self.paths(key)
        if ok:
            self.created += 1
            if fid:
                self.ready.emit(fid, QUrl.fromLocalFile(str(jpg)).toString())
            if self.created % 60 == 0:
                self.prune()
        else:
            # Remember failures for this exact file version to avoid retrying every launch.
            try:
                none.touch()
            except OSError:
                pass
        self.pump()

    # Videos use one player on the main thread, one file at a time.
    def ensure_player(self):
        if self.player:
            return
        from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
        self.player = QMediaPlayer(self)
        self.sink = QVideoSink(self)
        self.player.setVideoSink(self.sink)
        self.player.mediaStatusChanged.connect(self.video_status)
        self.player.errorOccurred.connect(lambda *_: self.video_done(None))
        self.sink.videoFrameChanged.connect(self.video_frame)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.video_done(None))

    def next_video(self):
        self.ensure_player()
        key, path = self.videos.pop()
        self.current, self.target = key, 0
        self.timer.start(VIDEO_TIMEOUT)
        self.player.setSource(QUrl.fromLocalFile(str(path)))

    def video_status(self, status):
        from PySide6.QtMultimedia import QMediaPlayer
        if self.current is None:
            return
        if status == QMediaPlayer.LoadedMedia:
            duration = self.player.duration()
            if self.player.isSeekable() and duration > 4000:
                self.target = int(min(duration * 0.15, 60000))
                self.player.setPosition(self.target)
            self.player.play()
        elif status == QMediaPlayer.InvalidMedia:
            self.video_done(None)

    def video_frame(self, frame):
        if self.current is None or not frame.isValid():
            return
        start = frame.startTime()
        if self.target and 0 <= start < (self.target - 1500) * 1000:
            return
        image = frame.toImage()
        if image.isNull():
            return
        self.video_done(image.scaledToWidth(WIDTH, Qt.SmoothTransformation))

    def video_done(self, image):
        if self.current is None:
            return
        key, self.current = self.current, None
        self.timer.stop()
        self.player.stop()
        self.player.setSource(QUrl())
        ok = False
        if image is not None:
            try:
                ok = self.store(image, self.paths(key)[0])
            except OSError:
                ok = False
        self.finished.emit("video:" + key, ok)

    @Slot()
    def shutdown(self):
        """Stop new work and let running jobs finish before Python tears down."""
        self.images.clear()
        self.videos.clear()
        self.idle.clear()
        self.pool.clear()
        self.pool.waitForDone(3000)
        if self.player:
            self.timer.stop()
            self.current = None
            self.player.stop()

    def rekey(self, moved):
        """Thumbnails follow files that moved, {old fid: new fid}. Names start with the 24-character id."""
        try:
            names = [e.name for e in os.scandir(self.folder)
                     if e.name[:24] in moved and e.name.endswith((".jpg", ".none"))]
        except OSError:
            return
        staged = []
        for name in names:                         # two steps, so files that swapped names work too
            temp = "~" + moved[name[:24]] + name[24:]
            try:
                os.replace(self.folder / name, self.folder / temp)
                staged.append(temp)
            except OSError:
                pass
        for temp in staged:
            try:
                os.replace(self.folder / temp, self.folder / temp[1:])
            except OSError:
                pass

    def usage(self):
        total = count = 0
        for entry in os.scandir(self.folder):
            if entry.name.endswith(".jpg"):
                total += entry.stat().st_size
                count += 1
        return count, total

    def prune(self, limit=LIMIT):
        try:
            entries = [(e.stat().st_mtime, e.stat().st_size, e.path) for e in os.scandir(self.folder)
                       if e.name.endswith(".jpg")]
        except OSError:
            return
        total = sum(size for _, size, _ in entries)
        if total <= limit:
            return
        for _, size, path in sorted(entries):
            try:
                os.remove(path)
                total -= size
            except OSError:
                pass
            if total <= limit * 0.8:
                break

    def clear(self):
        for entry in os.scandir(self.folder):
            if entry.name.endswith((".jpg", ".none", ".part")):
                try:
                    os.remove(entry.path)
                except OSError:
                    pass
