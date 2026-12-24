r"""Make the README screenshots from a generated demo library, so no real file, name or picture ever
appears in them. Everything is made here: painted photos with EXIF dates, tagged songs with cover art,
short video clips (when ffmpeg is installed) and a few documents.

Usage: python scripts/screenshots.py [output folder] [--root DIR]
  output folder  default: docs/images (the only images git tracks)
  --root DIR     where the demo library is made (must not exist; removed afterwards). The viewer shows full
                 paths, so pick a neutral one such as "D:\Luma demo": the default temporary folder contains
                 the Windows user name.
Runs offscreen in a temporary profile; the user's own Luma data is never read or touched."""
import os
import random
import struct
import subprocess
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ARGS = sys.argv[1:]
ROOT = Path(ARGS.pop(ARGS.index("--root") + 1)) if "--root" in ARGS else None
if ROOT:
    ARGS.remove("--root")
OUT = Path(ARGS[0]) if ARGS else HERE / "docs" / "images"
profile = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(LOCALAPPDATA=profile.name, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
sys.path.insert(0, str(HERE))

from desktop import *                                    # noqa: E402,F403  (reads LOCALAPPDATA on import)
from PySide6.QtCore import QBuffer, QIODevice, QPointF   # noqa: E402
from PySide6.QtGui import (QFontDatabase, QImage, QPainter, QColor, QLinearGradient, QRadialGradient,   # noqa: E402
                           QPainterPath, QPdfWriter, QFont, QPageSize)
from PySide6.QtTest import QTest                         # noqa: E402

gui = QGuiApplication([])
for font in ["segoeui", "segoeuib", "seguisb", "segmdl2", "seguisym"]:
    QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font + ".ttf")
rng = random.Random(2026)
root = ROOT.resolve() if ROOT else Path(profile.name).resolve() / "Demo library"


def encode(image, kind):
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, kind, 90)
    return bytes(buffer.data())


# ---- photos: painted landscapes with EXIF dates, spread over two years ---------------------------------

PALETTES = [("#0b1d3a", "#f28c38", "#ffd36e", ["#2b2d42", "#1d1e33", "#111222"]),     # dusk
            ("#7cc6fe", "#d8f1ff", "#fff6c9", ["#4f772d", "#31572c", "#132a13"]),     # summer hills
            ("#ffb4a2", "#ffe5d9", "#fff1e6", ["#6d597a", "#355070", "#1b263b"]),     # pastel morning
            ("#03045e", "#0077b6", "#caf0f8", ["#023e8a", "#012a4a", "#001219"]),     # night sea
            ("#f6bd60", "#f7ede2", "#fff9ec", ["#84a59d", "#52796f", "#354f52"]),     # desert
            ("#3a0ca3", "#f72585", "#ffd6ff", ["#480ca8", "#3c096c", "#240046"])]     # neon sunset


def landscape(seed):
    r = random.Random(seed)
    top, mid, sun, hills = PALETTES[seed % len(PALETTES)]
    w, h = 960, 640
    image = QImage(w, h, QImage.Format_RGB32)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    sky = QLinearGradient(0, 0, 0, h)
    sky.setColorAt(0, QColor(top))
    sky.setColorAt(0.75, QColor(mid))
    p.fillRect(0, 0, w, h, sky)
    cx, cy, radius = r.randint(160, 800), r.randint(150, 330), r.randint(50, 95)
    glow = QRadialGradient(QPointF(cx, cy), radius * 3)
    glow.setColorAt(0, QColor(sun))
    glow.setColorAt(1, QColor(0, 0, 0, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(glow)
    p.drawEllipse(QPointF(cx, cy), radius * 3, radius * 3)
    p.setBrush(QColor(sun))
    p.drawEllipse(QPointF(cx, cy), radius, radius)
    for layer, color in enumerate(hills):
        path = QPainterPath()
        base = h * (0.55 + 0.13 * layer)
        path.moveTo(0, h)
        x = 0
        while x <= w + 80:
            path.lineTo(x, base - r.randint(0, 120 - 30 * layer))
            x += r.randint(60, 160)
        path.lineTo(w, h)
        path.closeSubpath()
        p.setBrush(QColor(color))
        p.drawPath(path)
    p.end()
    return image


def exif(jpeg, stamp, camera):
    make, model, stamp = b"Demo\x00", camera.encode() + b"\x00", stamp.encode() + b"\x00"
    data_off = 8 + 2 + 3 * 12 + 4
    exif_off = data_off + len(make) + len(model)
    tiff = b"II*\x00" + struct.pack("<IH", 8, 3)
    tiff += struct.pack("<HHII", 0x010F, 2, len(make), data_off)
    tiff += struct.pack("<HHII", 0x0110, 2, len(model), data_off + len(make))
    tiff += struct.pack("<HHII", 0x8769, 4, 1, exif_off) + struct.pack("<I", 0) + make + model
    tiff += struct.pack("<H", 1) + struct.pack("<HHII", 0x9003, 2, len(stamp), exif_off + 18) + struct.pack("<I", 0) + stamp
    return jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(tiff) + 8) + b"Exif\x00\x00" + tiff + jpeg[2:]


def photos():
    trips = ["Lake weekend", "Coast road", "Mountain hut", "City lights", "Desert drive", "Spring garden"]
    n = 0
    for t, trip in enumerate(trips):
        folder = root / "Pictures" / trip
        folder.mkdir(parents=True)
        year, month = 2025 + (t >= 3), 1 + (t * 2) % 12
        for k in range(rng.randint(5, 8)):
            stamp = f"{year}:{month:02d}:{rng.randint(1, 27):02d} {rng.randint(7, 20):02d}:{rng.randint(0, 59):02d}:00"
            (folder / f"IMG_{4200 + n}.jpg").write_bytes(exif(encode(landscape(n), "JPG"), stamp, "Demo Cam X"))
            n += 1


# ---- music: tagged songs with cover art ------------------------------------------------------------------

ALBUMS = [("Glass Orchard", "Nell Arden", "#f72585", "#4361ee", ["Morning Static", "Glass Orchard", "Lantern Rows", "Quiet Hours"]),
          ("Night Ferry", "The Quiet Engines", "#03045e", "#00b4d8", ["Harbour Lights", "Night Ferry", "Undertow", "Last Call"]),
          ("Copper Skies", "Ivo Marsh", "#e76f51", "#f4a261", ["Dust and Gold", "Copper Skies", "Long Way Home", "Ember"]),
          ("Low Tide Letters", "Saltmere", "#2a9d8f", "#e9c46a", ["Postcards", "Low Tide", "Sea Glass", "Driftwood"])]


def cover(a, b, seed):
    r = random.Random(seed)
    image = QImage(320, 320, QImage.Format_RGB32)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, 320, 320)
    g.setColorAt(0, QColor(a))
    g.setColorAt(1, QColor(b))
    p.fillRect(0, 0, 320, 320, g)
    p.setPen(Qt.NoPen)
    for _ in range(7):
        c = QColor(255, 255, 255, r.randint(25, 80))
        p.setBrush(c)
        size = r.randint(40, 180)
        p.drawEllipse(r.randint(-40, 280), r.randint(-40, 280), size, size)
    p.end()
    return encode(image, "PNG")


def id3(title, artist, album, track, art):
    def frame(name, payload):
        return name.encode() + struct.pack(">I", len(payload)) + b"\x00\x00" + payload
    body = b"".join(frame(n, b"\x03" + v.encode()) for n, v in
                    (("TIT2", title), ("TPE1", artist), ("TALB", album), ("TRCK", str(track)), ("TYER", "2025")))
    body += frame("APIC", b"\x00image/png\x00\x03\x00" + art)
    size = len(body)
    syncsafe = bytes(((size >> 21) & 127, (size >> 14) & 127, (size >> 7) & 127, size & 127))
    return b"ID3\x03\x00\x00" + syncsafe + body + b"\xff\xfb\x90\x00" * 256


def music():
    for i, (album, artist, a, b, titles) in enumerate(ALBUMS):
        folder = root / "Music" / artist / album
        folder.mkdir(parents=True)
        art = cover(a, b, i)
        for n, title in enumerate(titles, 1):
            (folder / f"{n:02d} {title}.mp3").write_bytes(id3(title, artist, album, n, art))


# ---- videos: short generated clips -----------------------------------------------------------------------

CLIPS = [("Videos/Mandelbrot zoom.mp4", "mandelbrot=size=640x360:rate=24"),
         ("Videos/Game of life.mp4", "life=size=640x360:rate=24:mold=10:ratio=0.2:death_color=#1d1e33:life_color=#a5ff79"),
         ("Videos/Colour test.mp4", "testsrc2=size=640x360:rate=24"),
         ("Videos/Colour and light course/Module 1 - Basics/Lesson 01 - Getting started.mp4", "smptehdbars=size=640x360:rate=24"),
         ("Videos/Colour and light course/Module 1 - Basics/Lesson 02 - Colour basics.mp4", "rgbtestsrc=size=640x360:rate=24"),
         ("Videos/Colour and light course/Module 2 - Light/Lesson 03 - Light and shadow.mp4",
          "gradients=size=640x360:rate=24:speed=0.05"),
         ("Videos/Colour and light course/Module 2 - Light/Lesson 04 - Golden hour.mp4",
          "gradients=size=640x360:rate=24:speed=0.02:c0=#ff9a3c:c1=#3c1f5c")]


def videos():
    if not shutil.which("ffmpeg"):
        print("ffmpeg not found: the Videos screenshot will have no clips")
        return
    for name, source in CLIPS:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        seconds = "120" if "course" in name else "8"      # lessons long enough to be part-watched
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", source, "-t", seconds,
                        "-c:v", "mpeg4", "-q:v", "4", str(path)], check=True)


# ---- documents -------------------------------------------------------------------------------------------

def docx(path, title, paragraphs):
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = f'<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>{title}</w:t></w:r></w:p>'
    body += "".join(f"<w:p><w:r><w:t xml:space=\"preserve\">{p}</w:t></w:r></w:p>" for p in paragraphs)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {ns}><w:body>{body}</w:body></w:document>')


def documents():
    folder = root / "Documents"
    (folder / "Notes").mkdir(parents=True)
    (folder / "Notes" / "Trip checklist.txt").write_text(
        "Trip checklist\n\n- Passport and tickets\n- Camera, spare batteries, memory cards\n- Rain jacket\n"
        "- Offline maps downloaded\n- Water bottle\n", encoding="utf8")
    (folder / "Notes" / "Reading list.md").write_text(
        "# Reading list\n\n1. The craft of small programs\n2. Notes on colour\n3. A field guide to clouds\n", encoding="utf8")
    (folder / "Budget 2026.csv").write_text(
        "Month,Rent,Food,Travel,Savings\nJanuary,900,310,120,400\nFebruary,900,295,80,450\nMarch,900,330,260,300\n",
        encoding="utf8")
    docx(folder / "Garden plan.docx", "Garden plan",
         ["Plant basil and thyme near the shed, where the morning sun is strongest.",
          "Tomatoes go along the south fence. Water early, before the heat.",
          "Order seeds by the end of February."])
    docx(folder / "Project proposal.docx", "Project proposal: a quieter home network",
         ["Goal: fewer devices, simpler backups, and everything working offline.",
          "Phase one replaces the old router. Phase two moves photos to a local drive."])
    writer = QPdfWriter(str(folder / "Field guide to clouds.pdf"))
    writer.setPageSize(QPageSize(QPageSize.A5))
    p = QPainter(writer)
    chapters = [("A field guide to clouds", ["Clouds are named by their shape and height.",
                                             "This guide covers the four you will see most often."]),
                ("Cumulus", ["Heaped, cotton-like clouds with flat bases.", "They mean fair weather,",
                             "unless they keep growing through the afternoon."]),
                ("Stratus", ["Flat grey sheets that cover the whole sky.", "Expect drizzle or light snow."]),
                ("Cirrus", ["High wisps of ice crystals.", "A change in the weather often follows within a day."]),
                ("Cumulonimbus", ["Towers that reach the top of the weather.", "They bring storms, hail and lightning."])]
    for n, (title, lines) in enumerate(chapters):
        if n:
            writer.newPage()
        p.setFont(QFont("Segoe UI", 20))
        p.drawText(300, 900, title)
        p.setFont(QFont("Segoe UI", 11))
        for i, line in enumerate(lines):
            p.drawText(300, 1500 + i * 320, line)
    p.end()
    del writer
    budget_xlsx(folder / "Household budget.xlsx")
    talk_pptx(folder / "Garden club talk.pptx")


def budget_xlsx(path):
    import docfixtures as fx
    months = [("January", 900, 310, 120, 400), ("February", 900, 295, 80, 450), ("March", 900, 330, 260, 300),
              ("April", 900, 305, 140, 420), ("May", 900, 320, 410, 250), ("June", 900, 298, 95, 470)]
    def row(n, values):
        cells = ""
        for col, v in zip("ABCDE", values):
            cells += (f'<c r="{col}{n}" t="inlineStr"><is><t>{v}</t></is></c>' if isinstance(v, str)
                      else f'<c r="{col}{n}"><v>{v}</v></c>')
        return f'<row r="{n}">{cells}</row>'
    rows = row(1, ("Month", "Rent", "Food", "Travel", "Savings"))
    rows += "".join(row(i + 2, m) for i, m in enumerate(months))
    rows += row(9, ("Total", 5400, sum(m[2] for m in months), sum(m[3] for m in months), sum(m[4] for m in months)))
    goals = row(1, ("Goal", "Target", "Saved")) + row(2, ("New bicycle", 800, 520)) + row(3, ("Winter trip", 1500, 940))
    fx.zipped(path, {"[Content_Types].xml": "<Types/>",
                     "xl/workbook.xml": f'<workbook {fx.SHEET} {fx.REL}><sheets><sheet name="2026" sheetId="1" r:id="rId1"/>'
                                        f'<sheet name="Goals" sheetId="2" r:id="rId2"/></sheets></workbook>',
                     "xl/_rels/workbook.xml.rels": fx.rels(("rId1", "worksheet", "worksheets/sheet1.xml"),
                                                           ("rId2", "worksheet", "worksheets/sheet2.xml")),
                     "xl/worksheets/sheet1.xml": f"<worksheet {fx.SHEET}><sheetData>{rows}</sheetData></worksheet>",
                     "xl/worksheets/sheet2.xml": f"<worksheet {fx.SHEET}><sheetData>{goals}</sheetData></worksheet>"})


def talk_pptx(path):
    import docfixtures as fx
    slides = [("Growing herbs on a balcony", ["Garden club, spring meeting"], ""),
              ("What grows well", ["Basil, thyme and mint", "Chives and parsley", "Small tomatoes in deep pots"],
               "Bring the thyme cutting to pass around."),
              ("Watering", ["Water early in the morning", "Check the soil with a finger first"], ""),
              ("Questions", [], "")]
    def shape(kind, lines):
        paras = "".join(f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>" for t in lines)
        return f'<p:sp><p:nvSpPr><p:nvPr><p:ph type="{kind}"/></p:nvPr></p:nvSpPr><p:txBody>{paras}</p:txBody></p:sp>'
    def slide(*shapes):
        return f'<p:sld {fx.PRES} {fx.DRAW}><p:cSld><p:spTree>{"".join(shapes)}</p:spTree></p:cSld></p:sld>'
    members = {"[Content_Types].xml": "<Types/>",
               "ppt/presentation.xml": f'<p:presentation {fx.PRES} {fx.REL}><p:sldIdLst>'
                                       + "".join(f'<p:sldId id="{256 + i}" r:id="rId{i}"/>' for i in range(1, len(slides) + 1))
                                       + "</p:sldIdLst></p:presentation>",
               "ppt/_rels/presentation.xml.rels": fx.rels(*((f"rId{i}", "slide", f"slides/slide{i}.xml")
                                                           for i in range(1, len(slides) + 1)))}
    for i, (title, body, notes) in enumerate(slides, 1):
        members[f"ppt/slides/slide{i}.xml"] = slide(shape("title", [title]), shape("body", body))
        if notes:
            members[f"ppt/slides/_rels/slide{i}.xml.rels"] = fx.rels(("rId9", "notesSlide", f"../notesSlides/notesSlide{i}.xml"))
            members[f"ppt/notesSlides/notesSlide{i}.xml"] = slide(shape("body", [notes]))
    fx.zipped(path, members)


# ---- spread modified dates so Home and sorting look lived-in -----------------------------------------------

def age_files():
    now = time.time()
    for n, path in enumerate(sorted(p for p in root.rglob("*") if p.is_file())):
        stamp = now - rng.randint(1, 400) * 86400
        os.utime(path, (stamp, stamp))


# ---- render ----------------------------------------------------------------------------------------------

def wait(condition, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QTest.qWait(100)
        if condition():
            return True
    return False


def main():
    root.mkdir(parents=True)                  # fails if it exists: never write into someone's folder
    try:
        render()
    finally:
        shutil.rmtree(root, ignore_errors=True)


def render():
    photos()
    music()
    videos()
    documents()
    age_files()
    OUT.mkdir(parents=True, exist_ok=True)

    engine = QQmlApplicationEngine()
    lib = Library()
    lib.setup(engine)
    assert not lib.change("add", str(root))
    wait(lambda: not app.status["busy"])
    engine.load(QUrl.fromLocalFile(str(BASE / "Main.qml")))
    w = engine.rootObjects()[0]
    lib.attach(w)
    w.setWidth(1280)
    w.setHeight(800)
    wait(lambda: w.property("loaded"))
    lib.refresh()
    w.reload()
    wait(lambda: not lib.reader.busy and not lib.pending)          # song tags, covers and photo dates
    w.reload()

    def rows(section):
        return lib.query(section, "", "", "", "", 0, 200)["rows"]

    # A little history, so Home has "Jump back in", favourites and progress bars.
    clips = rows("Videos")
    for k, item in enumerate(clips[:3]):
        lib.savePosition(item["fid"], 40_000 + k * 60_000, 480_000)
        lib.markPlayed(item["fid"])
    for item in rows("Pictures")[:3] + rows("Music")[:2]:
        lib.toggleFavorite(item["fid"])
    for item in rows("Music")[:4]:
        lib.markPlayed(item["fid"])

    def shot(name, settle=1.2):
        QTest.qWait(int(settle * 1000))
        image = w.grabWindow()
        assert not image.isNull()
        assert image.save(str(OUT / f"{name}.png"))
        print("saved", OUT / f"{name}.png")

    def warm(section):
        """Ask for thumbnails of what is on screen and wait for them."""
        for item in rows(section)[:24]:
            lib.thumb(item["fid"])
        thumbs = app.home / "thumbs"
        wait(lambda: len(list(thumbs.glob("*.jpg"))) >= min(24, len(rows(section))), 20)

    w.go(0)
    warm("Pictures")
    warm("Videos")
    w.go(0)
    shot("home", 2.0)
    w.go(1)
    shot("videos", 2.0)
    w.go(2)
    w.setMusicView("albums")
    shot("music-albums")
    w.go(3)
    shot("pictures-timeline", 2.0)
    w.go(4)
    shot("documents")
    w.go(3)
    w.openAt(0)
    shot("photo-viewer", 1.5)
    w.findChild(QObject, "viewer").close()
    QTest.qWait(400)
    w.go(4)
    docs = lib.results
    idx = next(i for i, v in enumerate(docs) if v["name"] == "Garden plan.docx")
    w.openAt(idx)
    shot("document-preview")
    viewer = w.findChild(QObject, "viewer")
    viewer.close()
    QTest.qWait(400)
    for name, shot_name in (("Household budget.xlsx", "spreadsheet"), ("Garden club talk.pptx", "slides")):
        w.openAt(next(i for i, v in enumerate(lib.results) if v["name"] == name))
        shot(shot_name, 1.5)
        viewer.close()
        QTest.qWait(400)
    w.openAt(next(i for i, v in enumerate(lib.results) if v["name"] == "Field guide to clouds.pdf"))
    wait(lambda: w.findChild(QObject, "pdfView") is not None)
    QTest.qWait(800)
    reader = w.findChild(QObject, "pdfView")
    reader.findChild(QObject, "findField").setProperty("text", "weather")
    QTest.qWait(600)
    shot("pdf-reader", 1.5)
    viewer.close()
    QTest.qWait(400)
    # Search inside documents: wait for their text to be read, then search a word only the contents hold.
    lib.queue_documents()
    wait(lambda: not lib.text_reader.busy and lib.texts.known, 60)
    w.go(0)
    w.findChild(QObject, "searchField").setProperty("text", "basil")
    w.updateResults(False)
    wait(lambda: any(r.get("snippet") for r in lib.results), 20)
    shot("search-inside", 1.5)
    w.findChild(QObject, "searchField").setProperty("text", "")
    w.updateResults(False)
    # Courses: some progress, a few notes, then the Courses view, the course page and the notes panel.
    course = lib.courses("")[0]
    lessons = lib.course_by_id()[course["id"]]["lessons"]
    lib.setWatched(lessons[0]["fid"], True)
    lib.savePosition(lessons[1]["fid"], 48000, 120000)
    lib.addMark("bookmark", lessons[1]["fid"], 12000, "")
    lib.addMark("note", lessons[1]["fid"], 31000, "Warm colours advance, cool colours recede.")
    lib.addMark("note", lessons[1]["fid"], 74000, "Try the palette exercise with three colours only.")
    w.go(1)
    w.setVideoView("courses")
    shot("courses", 2.0)
    w.openCourse(course["id"])
    shot("course-page", 1.5)
    w.openAt(1)
    QTest.qWait(1500)
    w.findChild(QObject, "video").pause()
    w.findChild(QObject, "marksPanel").setProperty("visible", True)
    shot("notes", 1.0)
    viewer.close()
    QTest.qWait(400)
    w.setVideoView("files")
    # Storage: copies made after the other shots (so they do not show there), a damaged PDF, a left-out folder
    # and a video that would not play, then the Space, Duplicates and Health tabs.
    clips_on_disk = sorted(p for p in root.rglob("*.mp4") if p.stat().st_size >= 64 * 1024)
    (root / "Backup" / "Old phone").mkdir(parents=True)
    for clip, folder in zip(clips_on_disk[:2], (root / "Backup", root / "Backup" / "Old phone")):
        shutil.copy2(clip, folder / clip.name)
    (root / "Documents" / "Scanned receipt.pdf").write_bytes(b"%PDF-1.4\n" + bytes(range(256)) * 40)
    (root / "Old exports").mkdir()
    (root / "Old exports" / "export.txt").write_text("old", encoding="utf8")
    assert not lib.change("exclude", str(root / "Old exports"))
    wait(lambda: not app.status["busy"])
    lib.refresh()
    w.reload()
    lib.queue_documents()
    wait(lambda: not lib.text_reader.busy, 60)
    lib.playbackProblem(rows("Videos")[-1]["fid"], 2, "Unsupported codec")
    panel = w.findChild(QObject, "storagePanel")
    panel.open()
    wait(lambda: (panel.property("report").toVariant() if hasattr(panel.property("report"), "toVariant")
                  else panel.property("report")).get("ready"))
    shot("storage-space", 1.5)
    lib.findDuplicates()
    panel.setProperty("tab", "duplicates")
    wait(lambda: not lib.dup_worker.busy and lib.duplicates()["count"] >= 2, 60)
    panel.loadDupes()
    shot("storage-duplicates", 1.5)
    panel.setProperty("tab", "health")
    shot("storage-health", 1.5)
    panel.close()
    QTest.qWait(400)
    w.resize(760, 720)
    QTest.qWait(1500)
    w.go(1)
    shot("compact", 2.5)
    lib.shutdown()


if __name__ == "__main__":
    main()
