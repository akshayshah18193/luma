import os
import re
import sys
import time
from pathlib import Path
from PySide6.QtGui import QImage, QImageReader, QIcon, QGuiApplication
from PySide6.QtCore import QObject, Slot, Signal, QUrl, QLockFile, QTimer, Qt
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6 import QtQuick, QtMultimedia, QtPdf
import app
# Re-exported for tests and tools that import them from desktop.
from classify import SECTIONS, DOCS, BROWSABLE, natural, category, folder_category, describe
from subtitles import parse_subtitles
from views import Timeline, FAVORITES, ALBUM, ARTIST, TIMELINE_KIND, TIMELINE_TITLE, TIMELINE_SUB, TIMELINE_ITEMS, TIMELINE_YEAR
from library import Library, Covers

BASE = Path(__file__).parent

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
