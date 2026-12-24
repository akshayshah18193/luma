"""Regression checks using synthetic audio and disposable folders.

Run all phases:      python test_upgrade.py
Run some phases:     python test_upgrade.py 1 3
Each phase gets its own temporary profile. A failing phase is reported and the next one still runs."""
import math
import os
import struct
import sys
import tempfile
import time
import traceback
from array import array
from pathlib import Path

PROFILE = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["LOCALAPPDATA"] = PROFILE.name
BASE = Path(PROFILE.name).resolve()

import app                                          # noqa: E402  (reads LOCALAPPDATA on import)
import ci                                           # noqa: E402
from desktop import Library                         # noqa: E402
from PySide6.QtCore import QCoreApplication, QBuffer, QIODevice  # noqa: E402
from PySide6.QtGui import QImage, QColor            # noqa: E402

qapp = QCoreApplication.instance() or QCoreApplication([])


def use_profile(name):
    """Point Luma at a fresh, empty profile and return a folder for that phase's fixtures."""
    home = BASE / name / "LumaLocal"
    home.mkdir(parents=True)
    app.home, app.config, app.index_path = home, home / "library.json", home / "index.db"
    app.state = dict(roots=[], lists={}, labels={}, exclude=[])
    app.files, app.delta, app.index_mode = {}, None, "pending"
    if hasattr(app, "moves"):
        app.moves.clear()
    app.status.update(busy=False, count=0, errors=0, message="", paused=False)
    app.stop.clear()
    app.pause.clear()
    return BASE / name


def wait(condition, what, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        qapp.processEvents()
        if condition():
            return
        time.sleep(0.02)
    raise TimeoutError(f"{what}: status={app.status}")


def live_watching(root):
    """True when Windows change notices can be used for root. Otherwise the live checks are reported as skipped."""
    import watch
    if watch.watchable(str(root)):
        return True
    print(f"SKIPPED: {Path(root).drive} cannot be watched on this machine, so live-watching checks do not run")
    return False


def png(color):
    image = QImage(64, 64, QImage.Format_RGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def id3(title, artist, album, track, cover=None):
    def frame(name, payload):
        return name.encode() + struct.pack(">I", len(payload)) + b"\x00\x00" + payload
    body = b"".join(frame(n, b"\x03" + v.encode()) for n, v in
                    (("TIT2", title), ("TPE1", artist), ("TALB", album), ("TRCK", str(track))))
    if cover:
        body += frame("APIC", b"\x00image/png\x00\x03\x00" + cover)
    size = len(body)
    syncsafe = bytes(((size >> 21) & 127, (size >> 14) & 127, (size >> 7) & 127, size & 127))
    return b"ID3\x03\x00\x00" + syncsafe + body + b"\xff\xfb\x90\x00" * 64


def exif_jpeg(stamp, camera):
    tiff = exif_tiff(stamp, camera)
    image = QImage(80, 60, QImage.Format_RGB32)
    image.fill(QColor("#3070a0"))
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "JPG")
    raw = bytes(buffer.data())
    return raw[:2] + b"\xff\xe1" + struct.pack(">H", len(tiff) + 8) + b"Exif\x00\x00" + tiff + raw[2:]


def exif_tiff(stamp, camera):
    """A little-endian TIFF block with make, model and DateTimeOriginal."""
    make, model, stamp = b"Acme\x00", camera.encode() + b"\x00", stamp.encode() + b"\x00"
    data_off = 8 + 2 + 3 * 12 + 4
    exif_off = data_off + len(make) + len(model)
    tiff = b"II*\x00" + struct.pack("<IH", 8, 3)
    tiff += struct.pack("<HHII", 0x010F, 2, len(make), data_off)
    tiff += struct.pack("<HHII", 0x0110, 2, len(model), data_off + len(make))
    tiff += struct.pack("<HHII", 0x8769, 4, 1, exif_off) + struct.pack("<I", 0) + make + model
    tiff += struct.pack("<H", 1) + struct.pack("<HHII", 0x9003, 2, len(stamp), exif_off + 18) + struct.pack("<I", 0) + stamp
    return tiff


# ---------------------------------------------------------------- phase 0: 0.4 to 0.5 foundations

def phase_0():
    from sound import Filter, BANDS
    import sqlite3

    for index, hz in enumerate(BANDS):
        samples = array("f", (0.05 * math.sin(i * math.tau * hz / 48000)
                             for i in range(12000) for channel in range(2)))
        dsp = Filter()
        flat = dsp.apply(samples.tobytes())
        assert flat == samples.tobytes()
        for gain in (-6, 6):
            dsp.clear()
            dsp.configure([gain if j == index else 0 for j in range(5)])
            output = array("f", dsp.apply(samples.tobytes()))
            ratio = sum(y*y for y in output[-12000:])/sum(x*x for x in samples[-12000:])
            assert abs(10 * math.log10(ratio) - gain) < 0.1
            assert dsp.bands[index][12] > 0
    print("Flat pass-through and +/-6 dB gain passed on all bands")

    base = use_profile("Phase0")
    root = base / "Media"
    lessons = root / "Movies" / "Lessons"
    lessons.mkdir(parents=True)
    for name in ("Lesson 10.mp4", "Lesson 2.mp4", "Lesson 1.mp4"):
        (lessons / name).write_bytes(b"test")
    (root/"clip.mp4").touch()
    (root/"Cover.jpg").touch()
    (root/"song.wav").touch()
    app.state["roots"] = [str(root), str(lessons)]
    app.scan(app.state["roots"])
    assert app.status["folders"] == 3 and len(app.files)==6
    previous = app.files
    app.stop.set()
    app.scan(app.state["roots"])
    assert app.files is previous
    app.stop.clear()
    lib = Library()
    lib.refresh()
    assert lib.cover(str(root)).isLocalFile()
    lib.selectFolder(str(lessons))
    def query(order=2):
        return lib.query("Videos","","","","",order,60)["rows"]
    assert [i["title"] for i in query()] == ["Lesson 1.mp4","Lesson 2.mp4","Lesson 10.mp4"]
    assert all(i["label"]=="Knowledge & Learning" for i in query())
    assert query(7)==query()[::-1]
    fid=query()[0]["fid"]
    assert not lib.change("label","Movies",fid)
    lib.refresh()
    assert query()[0]["label"]=="Movies"
    lib.selectFolder("")
    assert query()[0]["label"]=="Unsorted"
    for order in range(10):
        assert len(query(order))==4
    (root/"clip.mp4").unlink()
    (lessons/"Lesson 1.mp4").write_bytes(b"updated")
    app.scan(app.state["roots"]+[str(root/"missing")])
    lib.refresh()
    assert app.status["errors"]==1 and len(query())==3
    assert query()[0]["size"]==7 and query()[0]["label"]=="Movies"
    print("Overlap, cancellation, offline root, rescans, folder filters, sorting and labels passed")

    stamp = app.files[fid][5]
    saved = dict(app.files)
    app.files = {}
    app.load()
    assert app.files == saved and app.index_mode == "synced"
    assert app.status["scanned"] and app.status["count"] == 5
    previous = app.files
    app.scan(app.state["roots"])
    assert app.files is previous
    assert (app.status["added"], app.status["changed"], app.status["removed"]) == (0, 0, 0)
    time.sleep(1.1)
    (root/"new.mp4").write_bytes(b"new")
    (lessons/"Lesson 2.mp4").write_bytes(b"edited")
    (lessons/"Lesson 10.mp4").unlink()
    app.scan(app.state["roots"])
    assert (app.status["added"], app.status["changed"], app.status["removed"]) == (1, 1, 1)
    assert app.files[fid][5] == stamp
    lib.refresh()
    assert query(9)[0]["title"] == "new.mp4" and query(9)[0]["indexed"] > stamp
    app.files = {}
    app.load()
    assert len(app.files) == 5 and app.files[fid][5] == stamp
    print("Index persistence, incremental changes and first-indexed dates passed")

    drive = base / "Drive"
    drive.mkdir()
    (drive/"away.mp3").write_bytes(b"song")
    app.state["roots"].append(str(drive))
    app.scan(app.state["roots"])
    lib.refresh()
    music = lambda: lib.query("Music","","","","",0,60)["total"]
    assert music() == 2
    drive.rename(drive.with_name("Unplugged"))
    app.scan(app.state["roots"])
    info = lib.refresh()
    assert app.status["retained"] == 1 and app.status["removed"] == 0
    assert music() == 1
    assert [(r["online"], r["files"]) for r in info["roots"] if r["path"] == str(drive)] == [(False, 1)]
    app.files = {}
    app.load()
    assert any(r[0].endswith("away.mp3") for r in app.files.values())
    drive.with_name("Unplugged").rename(drive)
    lib.refresh()
    assert music() == 2
    app.state["roots"].remove(str(drive))
    app.scan(app.state["roots"])
    assert app.status["removed"] == 1 and (drive/"away.mp3").read_bytes() == b"song"
    print("Offline drive retention, reconnection and source removal passed")

    app.index_path.write_bytes(b"not a database" * 100)
    app.files = {}
    app.load()
    assert app.files == {} and app.index_mode == "synced"
    assert list(app.index_path.parent.glob("index.db.damaged-*"))
    app.scan(app.state["roots"])
    app.files = {}
    app.load()
    assert len(app.files) == 5
    with sqlite3.connect(app.index_path) as db:
        db.execute("PRAGMA user_version = 99")
    db.close()
    app.load()
    assert app.index_mode == "off"
    app.scan(app.state["roots"])
    with sqlite3.connect(app.index_path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 99
    db.close()
    print("Damaged index recovery and newer index protection passed")

    # Activity: favourites, resume, history, shelves and queue behaviour.
    lib.refresh()
    videos = lib.query("Videos", "", "", "", "", 2, 60)["rows"]
    vid = videos[0]["fid"]
    assert lib.toggleFavorite(vid) and lib.isFavorite(vid)
    assert [r["fid"] for r in lib.query("Home", "", "", "", ":favorites", 0, 60)["rows"]] == [vid]
    assert lib.query("Videos", "", "", "", "", 2, 60)["rows"][0]["fav"] is True
    lib.savePosition(vid, 5_000, 600_000)
    assert lib.resumeAt(vid) == 0
    lib.savePosition(vid, 120_000, 600_000)
    assert lib.resumeAt(vid) == 120_000
    shelves = {s["key"]: s for s in lib.shelves()}
    assert shelves["continue"]["rows"][0]["fid"] == vid
    assert abs(shelves["continue"]["rows"][0]["progress"] - 0.2) < 1e-9
    assert shelves["favorites"]["rows"][0]["fid"] == vid and "added" in shelves
    lib.savePosition(vid, 590_000, 600_000)
    assert lib.resumeAt(vid) == 0 and "continue" not in {s["key"] for s in lib.shelves()}
    song = lib.query("Music", "", "", "", "", 0, 60)["rows"][0]["fid"]
    lib.markPlayed(song)
    assert {s["key"]: s for s in lib.shelves()}["played"]["rows"][0]["fid"] == song
    lib.shutdown()
    again = Library()
    assert again.isFavorite(vid) and again.activity.resume_at(vid) == 0
    again.shutdown()
    print("Favorites, resume positions, history and home rows passed")

    many = [dict(fid=str(n), section="Music") for n in range(20)]
    lib.original = lib.queue = []
    start = lib.start_queue(many, True, 5)
    assert start == 0 and lib.queue[0]["fid"] == "5" and len(lib.queue) == 20
    back = lib.setShuffle(False, 0)
    assert [i["fid"] for i in lib.queue] == [str(n) for n in range(20)] and back == 5
    print("Shuffle keeps the current track and restores order")


# ---------------------------------------------------------------- phase 1 (0.6)

def phase_1():
    """Photo dates, song tags, albums, timeline, next episode and subtitles."""
    from desktop import TIMELINE_ITEMS, TIMELINE_TITLE
    p1 = use_profile("Phase1")
    album_dir, loose, photos, show = p1 / "Albums" / "Blue", p1 / "Loose", p1 / "Camera", p1 / "Show S01"
    for d in (album_dir, loose, photos, show):
        d.mkdir(parents=True)
    cover = png("#2050ff")
    (album_dir / "b.mp3").write_bytes(id3("Second Song", "The Testers", "Blue Album", 2, cover))
    (album_dir / "a.mp3").write_bytes(id3("First Song", "The Testers", "Blue Album", 1, cover))
    (album_dir / "c.mp3").write_bytes(id3("Third Song", "The Testers", "Blue Album", 10))
    (loose / "07 - Night Owls - Moonlight.mp3").write_bytes(b"\xff\xfb\x90\x00" * 64)
    (photos / "holiday.jpg").write_bytes(exif_jpeg("2019:08:15 10:30:00", "Acme Shot 5"))
    (photos / "older.jpg").write_bytes(exif_jpeg("2016:01:02 09:00:00", "Acme Shot 5"))
    (photos / "Screenshot 2021-03-04 120000.png").write_bytes(png("#ff0000"))
    for name in ("Episode 10.mp4", "Episode 2.mp4", "Episode 1.mp4"):
        (show / name).write_bytes(b"video")
    (show / "Episode 1.srt").write_text("1\n00:00:01,000 --> 00:00:03,500\n<i>Hello</i> there\n\n2\n00:00:04,000 --> 00:00:05,000\nSecond line\n", encoding="utf-8")
    (show / "Episode 1.en.vtt").write_text("WEBVTT\n\n00:01.000 --> 00:02.000\nVTT cue\n", encoding="utf-8")
    (show / "Other.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nnot for this video\n", encoding="utf-8")
    originals = {p: p.read_bytes() for p in p1.rglob("*") if p.is_file()}
    app.state["roots"] = [str(p1)]
    app.scan(app.state["roots"])
    lib = Library()
    lib.refresh()
    wait(lambda: not lib.reader.busy and not getattr(lib, "pending", None), "metadata reader")
    qapp.processEvents()
    songs = {r["title"]: r for r in lib.query("Music", "", "", "", "", 2, 60)["rows"]}
    assert set(songs) == {"First Song", "Second Song", "Third Song", "Moonlight"}, set(songs)
    assert songs["First Song"]["artist"] == "The Testers" and songs["First Song"]["album"] == "Blue Album"
    assert songs["Moonlight"]["artist"] == "Night Owls" and songs["Moonlight"]["album"] == "Loose"
    albums = {a["album"]: a for a in lib.albums("")}
    blue = albums["Blue Album"]
    assert blue["count"] == 3 and blue["artist"] == "The Testers" and blue["art"].endswith(".jpg")
    assert len(list((app.home / "covers").glob("*.jpg"))) == 1, "one cover per album"
    tracks = [r["title"] for r in lib.query("Music", "", "", "", ":album:" + blue["key"], 0, 60)["rows"]]
    assert tracks == ["First Song", "Second Song", "Third Song"], tracks
    assert all(r["art"] for r in lib.query("Music", "", "", "", ":album:" + blue["key"], 0, 60)["rows"])
    assert lib.query("Music", "testers", "", "", "", 0, 60)["total"] == 3, "search covers artist tags"
    assert lib.query("Music", "", "", "", ":artist:Night Owls", 0, 60)["total"] == 1
    assert {p["name"] for p in lib.artists("")} == {"The Testers", "Night Owls"}

    pics = lib.query("Pictures", "", "", "", "", 0, 60)["rows"]
    assert [p["name"] for p in pics] == ["Screenshot 2021-03-04 120000.png", "holiday.jpg", "older.jpg"], [p["name"] for p in pics]
    assert time.localtime(pics[1]["taken"])[:3] == (2019, 8, 15)
    facts = lib.details(pics[1]["fid"])
    assert facts["camera"] == "Acme Shot 5" and facts["width"] == 80
    lib.layoutTimeline(2)
    model = lib.timeline
    kinds = [model.rows[k][0] for k in range(model.rowCount())]
    assert kinds == ["month", "row", "month", "row", "month", "row"], kinds
    assert [y["year"] for y in lib.timelineYears()] == [2021, 2019, 2016]
    assert model.data(model.index(0), TIMELINE_TITLE) == "March 2021"
    assert model.data(model.index(1), TIMELINE_ITEMS)[0]["n"] == 0
    window = lib.resultWindow(2, 2)
    assert window["offset"] == 1 and window["rows"][1]["name"] == "older.jpg" and window["total"] == 3

    eps = {r["name"]: r["fid"] for r in lib.query("Videos", "", "", "", "", 2, 60)["rows"]}
    assert lib.nextInFolder(eps["Episode 1.mp4"])["name"] == "Episode 2.mp4"
    assert lib.nextInFolder(eps["Episode 2.mp4"])["name"] == "Episode 10.mp4"
    assert lib.nextInFolder(eps["Episode 10.mp4"]) == {}
    subs = lib.subtitles(eps["Episode 1.mp4"])
    assert len(subs) == 2, subs
    srt = next(s for s in subs if s["label"].endswith("SRT"))
    assert srt["cues"][0] == [1000, 3500, "Hello there"] and len(srt["cues"]) == 2
    vtt = next(s for s in subs if s["label"].endswith("VTT"))
    assert vtt["cues"] == [[1000, 2000, "VTT cue"]] and vtt["label"].startswith("en")
    assert lib.subtitles(eps["Episode 2.mp4"]) == []

    # Cached details are reused: a fresh library has nothing left to read.
    lib.shutdown()
    again = Library()
    again.refresh()
    assert not again.pending and not again.reader.busy
    assert {r["title"] for r in again.query("Music", "", "", "", "", 2, 60)["rows"]} >= {"First Song"}
    again.shutdown()
    assert all(p.read_bytes() == data for p, data in originals.items()), "source files must not change"
    print("Photo dates, song tags, albums, timeline, next episode and subtitles passed")


# ---------------------------------------------------------------- phase 2 (0.7)

def phase_2():
    """Exclusions, pause and resume, live folder watching with incremental views, idle thumbnails."""
    import json
    import shutil
    import threading
    import store
    p2 = use_profile("Phase2")
    for d in ("Keep", "Backup", "Many"):
        (p2 / d).mkdir(parents=True)
    (p2 / "Keep" / "one.mp4").write_bytes(b"v")
    (p2 / "Keep" / "notes.txt").write_text("n")
    (p2 / "Backup" / "old.pdf").write_bytes(b"%PDF")
    for i in range(2000):
        (p2 / "Many" / f"page {i}.txt").write_text("x")
    app.state["roots"] = [str(p2)]
    app.scan(app.state["roots"])
    lib = Library()
    lib.refresh()

    def names(section="Home"):
        return {r["name"] for r in lib.query(section, "", "", "", "", 2, 5000)["rows"]}

    idle = lambda: not app.status["busy"]
    assert lib.change("exclude", str(p2)), "a registered folder itself cannot be left out"
    assert lib.change("exclude", str(BASE)), "only folders inside a registered folder"
    assert not lib.change("exclude", str(p2 / "Backup"))
    wait(idle, "exclusion rescan")
    lib.refresh()
    assert "old.pdf" not in names() and "one.mp4" in names()
    assert json.loads(app.config.read_text("utf8"))["exclude"] == [str(p2 / "Backup")]
    assert lib.refresh()["exclude"] == [str(p2 / "Backup")]
    assert not lib.change("include", str(p2 / "Backup"))
    wait(idle, "include rescan")
    lib.refresh()
    assert "old.pdf" in names() and app.state["exclude"] == []

    # Pause holds the scan with its progress; resume finishes it; cancel works while paused.
    app.start()
    assert not lib.change("pause")
    time.sleep(0.4)
    held = app.status["count"]
    time.sleep(0.4)
    assert app.status["busy"] and app.status["paused"] and app.status["count"] == held
    assert lib.change("scan"), "no second scan while one is paused"
    assert not lib.change("resume")
    wait(idle, "resumed scan")
    assert not app.status["paused"] and app.status["count"] == 2003
    app.start(); lib.change("pause"); time.sleep(0.2); lib.change("stop")
    wait(idle, "cancel while paused")
    assert app.status["message"].startswith("Cancelled") and len(app.files) == 2003
    app.stop.clear()

    if live_watching(p2):
        # Live watching: changes on disk reach the views without a rescan.
        assert not lib.change("exclude", str(p2 / "Backup"))
        wait(idle, "exclusion rescan")
        lib.refresh()
        assert str(p2) in lib.watchers, "internal drives are watched"
        assert lib.refresh()["roots"][0]["watched"]
        updates = []
        lib.liveUpdated.connect(updates.append)
        scans_before = store.load(app.index_path)[1]["scanned"]
        (p2 / "Keep" / "two.mp4").write_bytes(b"vv")
        (p2 / "Keep" / "one.mp4").unlink()
        (p2 / "Keep" / "notes.txt").write_text("changed text")
        (p2 / "Album").mkdir()
        (p2 / "Album" / "tune.mp3").write_bytes(b"\xff\xfb\x90\x00" * 16)
        (p2 / "Backup" / "secret.pdf").write_bytes(b"%PDF")          # excluded: must stay out
        wait(lambda: updates and "two.mp4" in names() and "tune.mp3" in names() and "one.mp4" not in names(),
             "live update")
        assert "secret.pdf" not in names() and "old.pdf" not in names()
        assert not app.status["busy"], "live changes do not start a full scan"
        # Incremental views must equal a full rebuild of the same index.
        fresh = Library()
        fresh.refresh()
        shape = lambda l: (sorted((i["fid"], i["name"], i["section"], i["size"]) for i in l.items),
                           {s: len(p) for s, p in l.pools.items()}, l.per_root, l.extensions, l.folders, set(l.find))
        assert shape(lib) == shape(fresh), "incremental refresh differs from a full rebuild"
        fresh.shutdown()
        saved, last = store.load(app.index_path)
        assert {f: r[:5] for f, r in saved.items()} == {f: r[:5] for f, r in app.files.items()}, "index.db follows live changes"
        assert last["scanned"] == scans_before, "live updates are not logged as scans"
        # Renaming a folder moves its files; removing it drops them.
        os.rename(p2 / "Album", p2 / "Album 2")
        wait(lambda: any(r["path"].startswith(str(p2 / "Album 2")) for r in lib.query("Music", "", "", "", "", 2, 50)["rows"]),
             "folder rename")
        shutil.rmtree(p2 / "Album 2")
        wait(lambda: "tune.mp3" not in names(), "folder removal")
        lib.shutdown()
        assert not lib.watchers
        assert not any(t.name == "watch" and t.is_alive() for t in threading.enumerate())
        print("Exclusions, scan pause and resume, live folder watching and incremental views passed")

    # Idle thumbnails: made in the background for the newest pictures, held while busy, promoted when on screen.
    p3 = p2.parent / "Phase2 idle"
    p3.mkdir()
    for i in range(6):
        (p3 / f"shot {i}.png").write_bytes(png(f"#{40*i:02x}8040"))
    app.state["roots"], app.state["exclude"] = [str(p3)], []
    app.scan(app.state["roots"])
    lib = Library()
    lib.refresh()
    assert lib.premake_timer.isActive(), "a loaded library schedules idle thumbnails"
    made = lambda: len(list((app.home / "thumbs").glob("*.jpg")))
    before = made()
    app.status["busy"] = True
    lib.premake()
    assert not lib.thumbs.idle and lib.premake_timer.isActive(), "nothing is queued while a scan runs"
    app.status["busy"] = False
    lib.premake()
    queued = len(lib.thumbs.idle)
    assert queued >= 5, queued                           # one may already be running
    # A card that comes on screen jumps ahead of the background queue.
    last = list(lib.thumbs.idle)[-1]
    fid = lib.thumbs.pending[last]
    assert lib.thumb(fid) == "" and last not in lib.thumbs.idle
    wait(lambda: not lib.thumbs.idle and not lib.thumbs.pending, "idle thumbnails")
    assert made() - before == 6 and lib.thumb(fid).startswith("file:")
    lib.shutdown()
    print("Idle thumbnails passed")


# ---------------------------------------------------------------- phase 3 (0.8)

def phase_3():
    """Moved and renamed files keep favorites, progress, history, labels, playlists, tags and thumbnails."""
    import sqlite3
    import store
    import watch
    from activity import Activity
    p3 = use_profile("Phase3")
    music, videos, photos, dups = p3 / "Music" / "Blue", p3 / "Videos", p3 / "Photos" / "Trip", p3 / "Dups"
    for d in (music, videos, photos, dups / "One", dups / "Two"):
        d.mkdir(parents=True)
    (music / "a.mp3").write_bytes(id3("First Song", "The Testers", "Blue Album", 1))
    (videos / "film.mp4").write_bytes(b"film" * 10)
    (photos / "beach.png").write_bytes(png("#2288cc"))
    for d in ("One", "Two"):                                   # identical twins: never matched
        (dups / d / "twin.mp4").write_bytes(b"twin")
        os.utime(dups / d / "twin.mp4", (1_600_000_000, 1_600_000_000))
    originals = {p: p.read_bytes() for p in p3.rglob("*") if p.is_file()}
    app.state["roots"] = [str(p3)]
    real_watchable = watch.watchable
    watch.watchable = lambda root: False                     # first part: changes arrive by rescan only
    try:
        app.scan(app.state["roots"])
        lib = Library()
        lib.refresh()
        wait(lambda: not lib.reader.busy and not lib.pending, "metadata reader")
        rows = {r["name"]: r for r in lib.query("Home", "", "", "", "", 2, 60)["rows"]}
        song, film, beach = rows["a.mp3"]["fid"], rows["film.mp4"]["fid"], rows["beach.png"]["fid"]
        twin = next(r["fid"] for r in rows.values() if r["path"].endswith(os.path.join("One", "twin.mp4")))
        indexed = app.files[song][5]
        assert lib.toggleFavorite(song) and lib.toggleFavorite(twin)
        lib.savePosition(film, 120_000, 600_000)
        lib.markPlayed(song)
        assert not lib.change("label", "Movies", film)
        assert not lib.change("create", "Mix", song)
        lib.thumb(beach)
        wait(lambda: lib.thumb(beach).startswith("file:"), "thumbnail")
        thumbs = lambda fid: [p.name for p in (app.home / "thumbs").glob(fid + "-*.jpg")]
        assert thumbs(beach)
        time.sleep(1.1)                                        # a re-indexed file would get a later date

        os.rename(music / "a.mp3", music / "renamed.mp3")                     # renamed in place
        (videos / "Kept").mkdir()
        os.rename(videos / "film.mp4", videos / "Kept" / "film.mp4")          # moved to another folder
        os.rename(photos, photos.with_name("Trip 2024"))                     # folder renamed
        for a, b in (("One", "Three"), ("Two", "Four")):                    # both twins moved: ambiguous
            (dups / b).mkdir()
            os.rename(dups / a / "twin.mp4", dups / b / "twin.mp4")
        app.scan(app.state["roots"])
        assert app.status["moved"] == 3 and app.status["added"] == 2 and app.status["removed"] == 2, app.status
        assert store.load_moves(app.index_path), "moves wait in index.db until applied"
        moved = []
        lib.filesMoved.connect(moved.append)
        lib.refresh()
        assert len(moved) == 1 and len(moved[0]) == 3 and not store.load_moves(app.index_path)
        rows = {r["path"]: r for r in lib.query("Home", "", "", "", "", 2, 60)["rows"]}
        song2 = rows[str(music / "renamed.mp3")]["fid"]
        film2 = rows[str(videos / "Kept" / "film.mp4")]["fid"]
        beach2 = rows[str(photos.with_name("Trip 2024") / "beach.png")]["fid"]
        assert moved[0] == {song: song2, film: film2, beach: beach2}
        assert lib.isFavorite(song2) and not lib.isFavorite(song)
        assert lib.resumeAt(film2) == 120_000 and lib.resumeAt(film) == 0
        assert lib.activity.recent()[0] == song2
        assert rows[str(videos / "Kept" / "film.mp4")]["label"] == "Movies" and film not in app.state["labels"]
        assert app.state["lists"]["Mix"] == [str(music / "renamed.mp3")]
        assert lib.query("Music", "", "", "", "Mix", 0, 60)["total"] == 1
        assert app.files[song2][5] == indexed, "a moved file keeps its first-indexed date"
        # Only the unmatched twins (new files to Luma) wait for a header read: moved files are not read again.
        assert rows[str(music / "renamed.mp3")]["title"] == "First Song", "tags are kept"
        assert all(job[5] == "twin.mp4" for job in lib.pending), ("tags are not read again", lib.pending)
        assert thumbs(beach2) and not thumbs(beach), "thumbnails follow"
        twin3 = next(f for f, r in app.files.items() if r[0].endswith(os.path.join("Three", "twin.mp4")))
        assert not lib.isFavorite(twin3), "ambiguous twins are never matched"
        lib.shutdown()
        print("Rescan: renamed, moved and folder-renamed files keep their data; twins stay unmatched")

        # Crash after the scan saved the moves but before user data followed them: the next start applies them.
        os.rename(music / "renamed.mp3", music / "again.mp3")
        app.scan(app.state["roots"])
        app.moves.clear()
        app.files = {}
        app.load()
        assert app.moves, "pending moves are read back from index.db"
        lib = Library()
        lib.refresh()
        song3 = next(f for f, r in app.files.items() if r[0].endswith("again.mp3"))
        assert lib.isFavorite(song3) and app.state["lists"]["Mix"] == [str(music / "again.mp3")]
        assert not store.load_moves(app.index_path)
        lib.shutdown()
        print("Moves saved before a crash are applied on the next start")
    finally:
        watch.watchable = real_watchable

    if live_watching(p3):
        # Live: a renamed folder holding two identical files is only solvable with the rename Windows reports.
        show = p3 / "Show"
        for season in ("S1", "S2"):
            (show / season).mkdir(parents=True)
            (show / season / "episode.mp4").write_bytes(b"same")
            os.utime(show / season / "episode.mp4", (1_600_000_000, 1_600_000_000))
        app.scan(app.state["roots"])
        lib = Library()
        lib.refresh()
        assert str(p3) in lib.watchers
        eps = sorted(f for f, r in app.files.items() if r[0].endswith("episode.mp4"))
        for fid in eps:
            lib.toggleFavorite(fid)
        lib.savePosition(eps[0], 90_000, 600_000)
        before = {app.files[f][0]: f for f in eps}
        os.rename(show, p3 / "Show renamed")
        wait(lambda: any("Show renamed" in r[0] for r in app.files.values()) and not app.moves, "live folder rename")
        lib.refresh()
        after = {r[0]: f for f, r in app.files.items() if r[0].endswith("episode.mp4")}
        for path, old in before.items():
            new = after[path.replace("Show", "Show renamed", 1)]
            assert lib.isFavorite(new), path
            assert (lib.resumeAt(new) == 90_000) == (old == eps[0])
        lib.shutdown()
        print("Live folder renames keep data for identical files, using the rename Windows reports")

    # activity.db 1 -> 2: backed up first, data kept, safe to run twice.
    home = use_profile("Phase3 upgrade") / "LumaLocal"
    old = home / "activity.db"
    with sqlite3.connect(old) as db:
        db.executescript("""CREATE TABLE progress(fid TEXT PRIMARY KEY, position INTEGER NOT NULL,
            duration INTEGER NOT NULL, updated INTEGER NOT NULL, finished INTEGER NOT NULL DEFAULT 0) WITHOUT ROWID;
            CREATE TABLE plays(fid TEXT PRIMARY KEY, count INTEGER NOT NULL, last INTEGER NOT NULL) WITHOUT ROWID;
            CREATE TABLE favorites(fid TEXT PRIMARY KEY, added INTEGER NOT NULL) WITHOUT ROWID;
            INSERT INTO favorites VALUES ('abc', 1); PRAGMA user_version = 1;""")
    db.close()
    for _ in range(2):
        a = Activity(old)
        assert a.favorites() == ["abc"] and a.db.execute("PRAGMA user_version").fetchone()[0] >= 2
        a.save_queue(["x", "y"], ["y", "x"])
        a.close()
    backup = home / "activity.db.bak-1"
    with sqlite3.connect(backup) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert db.execute("SELECT fid FROM favorites").fetchall() == [("abc",)]
    db.close()
    print("activity.db upgrade keeps a backup and the data")

    # Playlists: arranged order, moving past offline tracks, removing, renaming and deleting.
    import json
    pl = use_profile("Phase3 playlists")
    for n, name in enumerate(("a", "b", "c", "d")):
        (pl / f"{name}.mp3").write_bytes(id3(f"Song {name}", "Band", "LP", n + 1))
    list_originals = {p: p.read_bytes() for p in pl.rglob("*.mp3")}
    app.state["roots"] = [str(pl)]
    app.scan(app.state["roots"])
    lib = Library()
    lib.refresh()
    fid = {r["name"][0]: r["fid"] for r in lib.query("Music", "", "", "", "", 2, 60)["rows"]}
    assert lib.change("create", ":odd") and lib.change("create", "  ") , "reserved and empty names are refused"
    assert not lib.change("create", "Road", fid["c"])
    for k in "ab":
        assert not lib.change("toggle", "Road", fid[k])
    order = lambda name="Road", sort=2: [r["name"][0] for r in lib.query("Music", "", "", "", name, sort, 60)["rows"]]
    assert order() == ["c", "a", "b"] and order(sort=7) == ["c", "a", "b"], "a playlist keeps its own order"
    assert not lib.movePlaylistTrack("Road", fid["b"], -1) and order() == ["c", "b", "a"]
    assert not lib.movePlaylistTrack("Road", fid["c"], -1) and order() == ["c", "b", "a"], "first stays first"
    ghost = str(pl / "offline.mp3")
    app.state["lists"]["Road"].insert(2, ghost)                   # a track on an unplugged drive
    assert not lib.movePlaylistTrack("Road", fid["a"], -1)
    assert app.state["lists"]["Road"] == [str(pl / "c.mp3"), str(pl / "a.mp3"), ghost, str(pl / "b.mp3")]
    assert not lib.removeFromPlaylist("Road", fid["c"]) and order() == ["a", "b"]
    assert lib.removeFromPlaylist("Road", fid["d"]), "a track not in the playlist"
    assert not lib.change("create", "Gym")
    assert lib.renamePlaylist("Road", "Gym") and lib.renamePlaylist("Road", ":x") and lib.renamePlaylist("Nope", "New")
    assert not lib.renamePlaylist("Road", "Trip") and list(app.state["lists"]) == ["Trip", "Gym"], "renamed in place"
    saved = json.loads(app.config.read_text("utf8"))["lists"]
    assert saved["Trip"] == [str(pl / "a.mp3"), ghost, str(pl / "b.mp3")] and "Road" not in saved
    assert not lib.deletePlaylist("Gym") and lib.deletePlaylist("Gym") and list(app.state["lists"]) == ["Trip"]
    print("Playlists keep their order; move, remove, rename and delete are saved")

    # The play queue survives a restart, follows a renamed track and skips one that is gone.
    tracks = [fid[k] for k in "abcd"]
    assert lib.enqueueList(tracks, 2, False) == 2
    lib.saveQueuePlace(2, 42_000)
    lib.shutdown()
    lib = Library()
    lib.refresh()
    assert lib.restoreQueue() == dict(index=2, position=42_000)
    assert [i["fid"] for i in lib.queue] == tracks
    assert lib.setShuffle(True, 2) == 0 and lib.queue[0]["fid"] == fid["c"]
    lib.saveQueuePlace(0, 5_000)
    lib.shutdown()
    os.rename(pl / "c.mp3", pl / "c2.mp3")                       # the current track is renamed
    app.scan(app.state["roots"])
    lib = Library()
    lib.refresh()
    c2 = next(f for f, r in app.files.items() if r[0].endswith("c2.mp3"))
    assert lib.restoreQueue() == dict(index=0, position=5_000) and lib.queue[0]["fid"] == c2
    assert lib.setShuffle(False, 0) == 2 and [i["fid"] for i in lib.queue] == [fid["a"], fid["b"], c2, fid["d"]]
    lib.saveQueuePlace(2, 7_000)
    lib.shutdown()
    (pl / "c2.mp3").rename(pl.parent / "c2.mp3")                  # the current track leaves the library
    app.scan(app.state["roots"])
    lib = Library()
    lib.refresh()
    assert lib.restoreQueue() == dict(index=2, position=0), "the next track takes its place, from the start"
    assert [i["fid"] for i in lib.queue] == [fid["a"], fid["b"], fid["d"]]
    lib.shutdown()
    (pl.parent / "c2.mp3").rename(pl / "c.mp3")
    assert all(p.read_bytes() == data for p, data in list_originals.items()), "source files must not change"
    print("The play queue is restored after a restart, follows renames and skips missing tracks")

    assert all(p.read_bytes() == data for p, data in originals.items() if p.exists()), "source files must not change"
    moved_bytes = {(p3 / "Music" / "Blue" / "again.mp3").read_bytes(), (p3 / "Videos" / "Kept" / "film.mp4").read_bytes()}
    assert moved_bytes == {originals[music / "a.mp3"], originals[videos / "film.mp4"]}


def phase_4():
    """Documents you can find: text readers for every searchable type, safe on broken and hostile files."""
    import hashlib
    import docfixtures
    import docread
    folder = use_profile("Phase4") / "docs"
    files = docfixtures.make_all(folder)
    before = {n: hashlib.sha256(p.read_bytes()).hexdigest() for n, p in files.items() if n != "huge.txt"}

    def text(name):
        return "\n".join(t for _, t in docread.extract(files[name]))

    def labels(name):
        return [label for label, _ in docread.extract(files[name])]

    expected = {"notes.txt": "café and a résumé", "wide.txt": "periwinkle", "legacy.txt": "crème brûlée",
                "readme.md": "mongoose", "table.csv": "kumquat", "report.docx": "café budget grew",
                "budget.xlsx": "Northwind\t4200", "deck.pptx": "Roadmap pelican", "garden.odt": "Plant basil\tand",
                "stock.ods": "Walnut\t17", "talk.odp": "Remember the ferry", "menu.rtf": "Café menu",
                "book.epub": "The fox & the hedgehog.", "three.pdf": "Second page café",
                "minutes.doc": "Legacy minutes about the orchard"}
    for name, words in expected.items():
        assert words in text(name), (name, text(name)[:300])

    # Structure: headings, tables, footnotes, sheets by workbook order, slides by presentation order, notes.
    assert "Alpha\nBeta" in text("report.docx") and "Footnote marmalade" in text("report.docx")
    assert labels("budget.xlsx") == ["Sheet: Budget", "Sheet: Notes"], labels("budget.xlsx")
    assert "Inline zucchini" in text("budget.xlsx") and "SUM" not in text("budget.xlsx"), "formulas are never shown"
    assert labels("deck.pptx") == ["Slide 1", "Slide 2", "Slide 3"]
    assert docread.extract(files["deck.pptx"])[1][1].endswith("Notes: Speaker reminder tangerine")
    assert labels("three.pdf") == ["p. 1", "p. 2", "p. 3"] and labels("stock.ods") == ["Sheet: Stock"]
    assert text("stock.ods").count("Walnut") == 1, "repeated empty cells and rows are not multiplied"
    assert labels("talk.odp") == ["Slide 1", "Slide 2"]
    assert "Eight bit budget memo" in text("minutes.doc")
    assert text("book.epub").index("fox") < text("book.epub").index("albatross"), "spine order"
    assert "hidden()" not in text("book.epub") and "color:red" not in text("book.epub")
    rtf = text("menu.rtf")
    assert "€ prices" in rtf and "Naïve owl {braces}" in rtf and "visible link" in rtf, rtf
    for hidden in ("Arial", "Hidden writer", "Secret title", "HYPERLINK", "89504e47"):
        assert hidden not in rtf, (hidden, rtf)
    assert text("garden.odt").startswith("Garden plan\nPlant basil")
    pages = docread.extract(files["long.txt"])
    assert len(pages) >= 2 and pages[-1][1].endswith("needle at the end"), "long text is split into pages"
    assert all(len(t) <= docread.PAGE_CHARS for _, t in pages)

    # Refusals: each is a quick, clean failure that the index remembers.
    for name, kind in (("locked.pdf", docread.Unreadable), ("random.docx", docread.Unreadable),
                       ("bomb.docx", docread.Unreadable), ("entity.xlsx", docread.Unreadable),
                       ("huge.txt", docread.Skipped), ("script.js", docread.Skipped)):
        started = time.monotonic()
        try:
            docread.extract(files[name])
        except kind:
            pass
        else:
            raise AssertionError(f"{name} should raise {kind.__name__}")
        assert time.monotonic() - started < 5, name
    assert docread.extract(files["empty.txt"]) == []
    try:
        docread.extract(files["deck.pptx"], deadline=time.monotonic() - 1)
    except docread.Unreadable:
        pass
    else:
        raise AssertionError("an expired time limit stops reading")

    # A file is never held open: the user can rename it right after a failed or successful read.
    for name in ("locked.pdf", "three.pdf", "report.docx"):
        moved = files[name].with_name("renamed-" + name)
        files[name].rename(moved)
        moved.rename(files[name])

    # Per-file character cap.
    big = folder / "big.txt"
    big.write_text("word " * 100_000, encoding="utf8")
    assert sum(len(t) for _, t in docread.extract(big)) <= docread.MAX_CHARS

    print("Phase 4 readers OK:", len(expected), "types read, refusals clean, files never held")
    check_previews(folder, files)
    check_opener(folder, files)
    check_text_index(folder, files)
    before.pop("notes.txt")                                  # the test edits this one itself
    after = {n: hashlib.sha256(p.read_bytes()).hexdigest() for n, p in files.items() if n in before}
    assert before == after, "documents are never changed"
    check_reading_places()


def check_previews(folder, files):
    """docread.preview: the structure the viewer draws, with the same refusals and limits as extract."""
    import docfixtures
    import docread
    p = docread.preview
    doc = p(files["report.docx"])
    assert doc["kind"] == "flow" and doc["note"] == ""
    assert doc["blocks"][0] == {"t": "h", "level": 1, "text": "Quarterly report"}
    assert {"t": "h", "level": 2, "text": "Outlook nightjar"} in doc["blocks"]      # style named in styles.xml
    assert {"t": "table", "rows": [["Alpha", "Beta"]]} in doc["blocks"]
    assert any(b["t"] == "p" and "café" in b["text"] for b in doc["blocks"])
    book = p(files["book.epub"])
    assert [b["text"] for b in book["blocks"] if b["t"] == "h"] == ["Chapter one", "Chapter two"]
    assert p(files["garden.odt"])["blocks"][0] == {"t": "h", "level": 1, "text": "Garden plan"}
    assert p(files["menu.rtf"])["kind"] == "flow"

    budget = p(files["budget.xlsx"])
    assert [s["name"] for s in budget["sheets"]] == ["Budget", "Notes"]          # workbook order
    rows = budget["sheets"][0]["rows"]
    assert rows[1][:2] == ["Northwind", "4200"] and rows[3] == ["", "", "2026-01-01"], rows   # cell places, dates
    assert budget["sheets"][0]["widths"] == [9, 7, 10]
    assert p(files["stock.ods"])["sheets"][0]["rows"] == [["Walnut"]]
    table = p(files["table.csv"])["sheets"][0]
    assert table["rows"] == [["name", "amount"], ["kumquat", "3"]] and not table["more"]

    deck = p(files["deck.pptx"])["slides"]
    assert [s["title"] for s in deck] == ["Welcome aboard", "Roadmap pelican", "Questions"]   # presentation order
    assert deck[1]["notes"] == "Speaker reminder tangerine" and deck[0]["notes"] == ""
    talk = p(files["talk.odp"])["slides"]
    assert talk[1]["body"] == ["Closing harbor"] and talk[1]["notes"] == "Remember the ferry"

    old = p(files["minutes.doc"])
    assert old["kind"] == "text" and "orchard" in old["text"] and old["note"].startswith("Old Office format")
    assert p(files["readme.md"])["text"].startswith("# Heading")
    for name, words in (("random.docx", "damaged"), ("bomb.docx", "archive too large"),
                        ("entity.xlsx", "DOCTYPE"), ("empty.txt", "empty"), ("huge.txt", "Too big"),
                        ("script.js", "No preview")):
        out = p(files[name])
        assert out["kind"] == "error" and words in out["note"], (name, out)

    # Limits: rows, columns, slides and blocks are capped and say so.
    big = folder / "big.csv"
    big.write_text("\n".join(",".join(f"r{r}c{c}" for c in range(60)) for r in range(300)), encoding="utf8")
    grid = p(big)["sheets"][0]
    assert len(grid["rows"]) == docread.SHEET_ROWS and len(grid["rows"][0]) == docread.SHEET_COLS and grid["more"]
    long_doc = folder / "long.docx"
    docfixtures.docx(long_doc, paragraphs=("Long",) + tuple(f"Line {i}" for i in range(docread.MAX_BLOCKS + 50)))
    flow = p(long_doc)
    assert len(flow["blocks"]) == docread.MAX_BLOCKS and flow["note"]
    big.unlink()
    long_doc.unlink()
    print("Phase 4 previews OK: headings, tables, sheets with dates, slides with notes, refusals and limits")


def check_opener(folder, files):
    """Open in app: documents only, refused when they visibly carry code, and asked again just before."""
    import zipfile
    import opener
    for name in ("report.docx", "budget.xlsx", "deck.pptx", "garden.odt", "talk.odp", "book.epub",
                 "menu.rtf", "three.pdf", "minutes.doc", "notes.txt", "table.csv"):
        ok, kind, reason = opener.check(files[name])
        assert ok and kind and not reason, (name, reason)
    assert opener.check(files["report.docx"])[1] == "Word document"
    assert not opener.check(files["script.js"])[0]
    bad = {}
    bad["macro.docx"] = folder / "macro.docx"
    with zipfile.ZipFile(files["report.docx"]) as src, zipfile.ZipFile(bad["macro.docx"], "w") as z:
        for n in src.namelist():
            z.writestr(n, src.read(n))
        z.writestr("word/vbaProject.bin", b"\0" * 64)
    bad["basic.odt"] = folder / "basic.odt"
    with zipfile.ZipFile(files["garden.odt"]) as src, zipfile.ZipFile(bad["basic.odt"], "w") as z:
        for n in src.namelist():
            z.writestr(n, src.read(n))
        z.writestr("Basic/Standard/Module1.xml", "<x/>")
    bad["macro.xls"] = folder / "macro.xls"
    bad["macro.xls"].write_bytes(b"\xd0\xcf\x11\xe0" + b"\0" * 100 + "_VBA_PROJECT_CUR".encode("utf-16-le") + b"\0" * 100)
    bad["script.pdf"] = folder / "script.pdf"
    bad["script.pdf"].write_bytes(files["three.pdf"].read_bytes().replace(b"/Type /Catalog", b"/Type /Catalog /OpenAction << /S /JavaScript /JS (app.alert(1)) >>"))
    bad["object.rtf"] = folder / "object.rtf"
    bad["object.rtf"].write_bytes(b"{\\rtf1 Hello {\\object\\objemb {\\*\\objdata 0105}}}")
    for name, path in bad.items():
        ok, _, reason = opener.check(path)
        assert not ok and reason, name
        path.unlink()
    print("Phase 4 open in app OK: documents allowed, macros, scripts, embedded objects and other types refused")


def check_reading_places():
    """activity.db 2 -> 3 keeps a backup and the data; reading places are saved, listed and follow moves."""
    import sqlite3
    from activity import Activity, SCHEMA
    home = use_profile("Phase4 reading") / "LumaLocal"
    old = home / "activity.db"
    with sqlite3.connect(old) as db:
        db.executescript("""CREATE TABLE progress(fid TEXT PRIMARY KEY, position INTEGER NOT NULL,
            duration INTEGER NOT NULL, updated INTEGER NOT NULL, finished INTEGER NOT NULL DEFAULT 0) WITHOUT ROWID;
            CREATE TABLE plays(fid TEXT PRIMARY KEY, count INTEGER NOT NULL, last INTEGER NOT NULL) WITHOUT ROWID;
            CREATE TABLE favorites(fid TEXT PRIMARY KEY, added INTEGER NOT NULL) WITHOUT ROWID;
            CREATE TABLE queue(kind INTEGER NOT NULL, pos INTEGER NOT NULL, fid TEXT NOT NULL,
                PRIMARY KEY(kind, pos)) WITHOUT ROWID;
            CREATE TABLE queue_place(id INTEGER PRIMARY KEY CHECK(id = 0), current INTEGER NOT NULL,
                position INTEGER NOT NULL);
            INSERT INTO favorites VALUES ('abc', 1); INSERT INTO queue VALUES (0, 0, 'q');
            PRAGMA user_version = 2;""")
    db.close()
    assert SCHEMA >= 3
    for _ in range(2):
        a = Activity(old)
        assert a.favorites() == ["abc"] and a.db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA
        a.close()
    with sqlite3.connect(home / "activity.db.bak-2") as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
        assert db.execute("SELECT fid FROM queue").fetchall() == [("q",)]
    db.close()

    a = Activity(old)
    a.save_reading("first", 0, 10)              # opened and closed: not "reading"
    a.save_reading("middle", 4, 10)
    a.save_reading("last", 9, 10)               # finished: not "reading"
    a.save_reading("bad", 12, 10)               # out of range: ignored
    assert a.reading_at("middle") == 4 and a.reading_at("bad") == 0 and a.reading_at("none") == 0
    assert a.reading() == [("middle", 0.5)]
    a.save_reading("middle", 6, 10)
    assert a.reading() == [("middle", 0.7)]
    a.carry({"middle": "moved"})
    assert a.reading_at("moved") == 6 and a.reading_at("middle") == 0
    a.close()
    print("Phase 4 reading places OK: upgrade backup, saved page, Continue reading list, moves kept")


def check_text_index(folder, files):
    """text.db: documents are read once, re-read only when changed, follow moves, and survive damage."""
    import sqlite3
    import textindex

    def matches(lib, word):
        rows = lib.texts.db.execute("select pages.fid from words join pages on pages.id = words.rowid "
                                    "where words match ?", (word,)).fetchall()
        return {app.files[f][0].rsplit(os.sep, 1)[-1] for (f,) in rows if f in app.files}

    def read_all(lib):
        lib.queue_documents()
        wait(lambda: not lib.text_reader.busy, "document reading", 60)
        return lib.text_reader.status()

    def fid_of(name):
        return next(f for f, r in app.files.items() if r[0].endswith(os.sep + name))

    def state(lib, name):
        row = lib.texts.db.execute("select state from docs where fid=?", (fid_of(name),)).fetchone()
        return row and row[0]

    app.state["roots"] = [str(folder)]
    app.scan(app.state["roots"])
    lib = Library()
    lib.refresh()
    info = read_all(lib)
    import docread
    indexed = [p for p in folder.rglob("*") if p.suffix[1:].lower() in docread.INDEXED]
    assert info["done"] == len(indexed) == info["total"], (info, len(indexed))
    assert matches(lib, "periwinkle") == {"wide.txt"}
    assert matches(lib, "cafe") == {"notes.txt", "report.docx", "three.pdf", "menu.rtf"}, matches(lib, "cafe")
    assert matches(lib, "pelic*") == {"deck.pptx"} and matches(lib, '"quiet albatross"') == {"book.epub"}
    assert state(lib, "three.pdf") == textindex.READ and state(lib, "locked.pdf") == textindex.UNREADABLE
    assert state(lib, "huge.txt") == textindex.SKIPPED and state(lib, "bomb.docx") == textindex.UNREADABLE
    assert state(lib, "script.js") is None, "types that are not searchable are never read"
    body = lib.texts.db.execute("select body from pages limit 1").fetchone()[0]
    assert isinstance(body, bytes), "page text is stored compressed"

    check_text_search(lib, folder, read_all)

    # Nothing changed: nothing is read again, including the unreadable and skipped files.
    assert read_all(lib)["total"] == 0
    # One edited file is read again, alone.
    time.sleep(1.1)
    with open(files["notes.txt"], "a", encoding="utf8") as f:
        f.write("Added later: hippopotamus\n")
    app.scan(app.state["roots"])
    lib.refresh()
    info = read_all(lib)
    assert info["total"] == 1 and matches(lib, "hippopotamus") == {"notes.txt"}, info
    # A moved file keeps its text without being read again.
    (folder / "Archive").mkdir()
    os.rename(files["report.docx"], folder / "Archive" / "report.docx")
    os.rename(files["book.epub"], folder / "novel.epub")
    app.scan(app.state["roots"])
    assert app.status["moved"] == 2, app.status
    lib.refresh()
    assert read_all(lib)["total"] == 0, "moved documents are not read again"
    assert matches(lib, "marmalade") == {"report.docx"} and matches(lib, "albatross") == {"novel.epub"}, matches(lib, "albatross")
    os.rename(folder / "Archive" / "report.docx", files["report.docx"])
    os.rename(folder / "novel.epub", files["book.epub"])
    # A removed file's text is dropped.
    gone = folder / "gone.md"
    gone.write_text("Temporary narwhal", encoding="utf8")
    app.scan(app.state["roots"])
    lib.refresh()
    read_all(lib)
    assert matches(lib, "narwhal") == {"gone.md"}
    gone_fid = fid_of("gone.md")
    gone.unlink()
    app.scan(app.state["roots"])
    lib.refresh()
    read_all(lib)
    assert not lib.texts.db.execute("select 1 from pages where fid=?", (gone_fid,)).fetchone()
    assert gone_fid not in lib.texts.known
    # Pause holds reading; resume continues.
    lib.texts.forget([fid_of("wide.txt")])
    lib.pauseReading(True)
    lib.queue_documents()
    time.sleep(1.5)
    assert lib.text_reader.status()["done"] == 0 and lib.text_reader.busy, "paused"
    lib.pauseReading(False)
    wait(lambda: not lib.text_reader.busy, "reading after resume")
    assert matches(lib, "periwinkle") == {"wide.txt"}
    lib.shutdown()

    # Deleted text.db: everything is read again. Damaged text.db: set aside and rebuilt.
    text_db = app.home / "text.db"
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(str(text_db) + suffix):
            os.remove(str(text_db) + suffix)
    lib = Library()
    lib.refresh()
    assert read_all(lib)["done"] == len(indexed) - 0
    lib.shutdown()
    text_db.write_bytes(b"not a database" * 100)
    lib = Library()
    assert lib.texts.ok and list(app.home.glob("text.db.damaged-*"))
    lib.refresh()
    assert read_all(lib)["done"] == len(indexed)
    lib.shutdown()
    # A newer text.db is left alone and content search is off, with a notice.
    db = sqlite3.connect(text_db)
    db.execute("pragma user_version=99")
    db.commit()
    db.close()
    lib = Library()
    assert not lib.texts.ok and "newer" in lib.textStatus()["problem"]
    lib.shutdown()
    os.remove(text_db)
    # Budget: a full index reads nothing more and says so.
    small = textindex.TextIndex(app.home / "small.db", budget=1)
    worker = textindex.Worker(small, app.checked_path)
    worker.want([(fid_of("notes.txt"), "txt", 1, 1)])
    deadline = time.monotonic() + 10
    while not worker.full and time.monotonic() < deadline:
        time.sleep(0.05)
    assert worker.full and not worker.busy and not small.known
    worker.shutdown()
    small.close()
    print("Phase 4 index OK: read once, edits re-read alone, moves kept, removals dropped, pause, rebuild, budget")


def check_text_search(lib, folder, read_all):
    """The search box finds words inside documents, after name matches, with where and a safe snippet."""
    import textindex

    def search(term, section="Home", ext="", label=""):
        """Like the window: name matches come at once; document matches when the search thread is done."""
        result = lib.query(section, term, label, ext, "", 0, 200)
        if result["pending"]:
            ready = []
            lib.contentReady.connect(lambda: ready.append(1))
            wait(lambda: ready, "content search")
            result = lib.query(section, term, label, ext, "", 0, 200)
            assert not result["pending"]
        rows = result["rows"]
        assert all("snippet" in r and "where" in r for r in rows), "every row has the same keys"
        return rows

    def names(rows):
        return [r["name"] for r in rows]

    first = lib.query("Home", "zzperiwinkle", "", "", "", 0, 60)
    assert first["pending"] and first["total"] == 0, "document matches never hold up the name matches"
    rows = search("periwinkle")
    assert names(rows) == ["wide.txt"] and "<b>periwinkle</b>" in rows[0]["snippet"] and rows[0]["where"] == ""
    rows = search("pelic")                                     # typing: the last word is a prefix
    assert names(rows) == ["deck.pptx"] and rows[0]["where"] == "Slide 2", rows
    assert "<b>pelican</b>" in rows[0]["snippet"]
    rows = search("zebra")
    assert names(rows) == ["three.pdf"] and rows[0]["where"] == "p. 3"
    rows = search("Northwind")
    assert rows[0]["where"] == "Sheet: Budget"
    rows = search("report")                                    # name first, and never listed twice
    assert names(rows)[0] == "report.docx" and names(rows).count("report.docx") == 1
    assert rows[0]["snippet"] == "", "name matches show their usual caption"
    assert set(names(search("cafe"))) == {"notes.txt", "report.docx", "three.pdf", "menu.rtf"}
    assert names(search("cafe", ext="pdf")) == ["three.pdf"]
    assert names(search("periwinkle", section="Documents")) == ["wide.txt"]
    assert search("periwinkle", section="Music") == []
    assert names(search('"quiet albatross"')) == ["book.epub"] and search('"albatross quiet"') == []
    for hostile in ('NEAR(cafe', 'cafe AND', '"', '*', 'col:umn', "') OR 1=1 --", "\\", "a" * 500):
        search(hostile)                                        # never raises, whatever is typed
    # Snippets are escaped: document text can never inject markup into the window.
    (folder / "markup.txt").write_text("Watch <b>this</b> & <img src=x> quokka here", encoding="utf8")
    app.scan(app.state["roots"])
    lib.refresh()
    read_all(lib)
    rows = search("quokka")
    assert "&lt;b&gt;this&lt;/b&gt; &amp; &lt;img" in rows[0]["snippet"] and "<img" not in rows[0]["snippet"]
    (folder / "markup.txt").unlink()
    app.scan(app.state["roots"])
    lib.refresh()
    read_all(lib)
    # Incremental name search gives exactly what a full search gives.
    for typed in ("t", "tx", "txt", "tx", "r", "re", "rep", "repo"):
        quick = names(search(typed))
        lib.last_search = None
        assert quick == names(search(typed)), typed
    # Helpers: accents fold one-to-one; snippets centre on the match.
    assert textindex.fold("Crème Brûlée ÉCOLE") == "creme brulee ecole"
    text = "word " * 300 + "the hidden needle is here " + "word " * 300
    assert "<b>needle</b>" in textindex.snippet(text, textindex.parse("needle"))
    assert textindex.parse('cafe "big deal" bud') == [(["cafe"], False), (["big", "deal"], False), (["bud"], True)]
    assert textindex.fts_query(textindex.parse('x" OR "y')) == '"x" "OR" "y"*'
    print("Phase 4 search OK: content hits after names, where labels, filters, safe queries and snippets")


def course_tree(root):
    """A generated library of courses: modules, numbered lessons, two courses under one plain folder, a movie,
    a folder with too few lessons, and documents as resources. Lessons are short real clips when ffmpeg is
    installed (so their lengths can be read), otherwise a few bytes."""
    import shutil
    import subprocess
    import docfixtures
    clips = {}
    for ext in ("mp4", "mkv"):
        clip = root.parent / f"clip.{ext}"
        if shutil.which("ffmpeg") and not clip.exists():
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                            "testsrc=duration=6:size=96x64:rate=8", str(clip)], check=True)
        clips[ext] = clip.read_bytes() if clip.exists() else ext.encode() * 8
    layout = {
        "Learning/Python course/Module 1": ["Lesson 1.mp4", "Lesson 2.mp4", "Lesson 10.mp4"],
        "Learning/Python course/Module 2": ["Lesson 11.mp4", "Lesson 12.mkv"],
        "Learning/Python course/Module 10": ["Lesson 20.mp4"],
        "Learning/Rust basics": ["01 Intro.mp4", "02 Ownership.mp4", "03 Borrowing.mp4"],
        "Learning/Two clips": ["a lesson.mp4", "b lesson.mp4"],
        "Study/Go": ["Lesson 1.mp4", "Lesson 2.mp4", "Lesson 3.mp4"],
        "Study/Spanish/Week 1": ["Lesson 1.mp4", "Lesson 2.mp4"],
        "Study/Spanish/Week 2": ["Lesson 3.mp4"],
        "Movies": ["Film.mp4"],
    }
    for folder, names in layout.items():
        (root / folder).mkdir(parents=True, exist_ok=True)
        for name in names:
            (root / folder / name).write_bytes(clips[name.rsplit(".", 1)[1]])
    docfixtures.pdf(root / "Learning/Python course/Notes.pdf", pages=("Python notes",))
    (root / "Learning/Python course/Module 1/cheatsheet.txt").write_text("print, len, range", encoding="utf8")
    return clips["mp4"][:4] != b"mp4m"                      # True when lessons are real clips


def phase_5():
    """Courses: detection, order, next lesson, progress, overrides that follow renames, durations."""
    import json
    import shutil
    import sqlite3
    import courses
    import meta
    p5 = use_profile("Phase5") / "Library"
    timed = course_tree(p5)
    app.state["roots"] = [str(p5)]
    app.scan(app.state["roots"])
    lib = Library()
    lib.refresh()
    wait(lambda: not lib.reader.busy and not lib.pending, "metadata reader", 30)

    def found():
        return courses.detect(lib.pools["Videos"], lib.pools["Documents"], app.state["roots"], app.state.get("courses"))

    def by_name():
        return {c["name"]: c for c in found()}

    cs = by_name()
    assert sorted(cs) == ["Go", "Python course", "Rust basics", "Spanish"], sorted(cs)   # not Two clips, not Movies
    py = cs["Python course"]
    assert [i["name"] for i in py["lessons"]] == ["Lesson 1.mp4", "Lesson 2.mp4", "Lesson 10.mp4", "Lesson 11.mp4",
                                                 "Lesson 12.mkv", "Lesson 20.mp4"]       # Module 2 before Module 10
    assert [s["name"] for s in py["sections"]] == ["Module 1", "Module 2", "Module 10"]
    assert sorted(i["name"] for i in py["resources"]) == ["Notes.pdf", "cheatsheet.txt"]
    assert [s["name"] for s in cs["Spanish"]["sections"]] == ["Week 1", "Week 2"]
    assert cs["Rust basics"]["sections"][0]["name"] == ""                                # lessons at the root

    # Durations from MP4 and MKV headers, read in the background.
    if timed:
        assert all(i["duration"] == 6000 for i in py["lessons"]), [i["duration"] for i in py["lessons"]]
    else:
        print("SKIPPED: ffmpeg is not installed, so lesson lengths from headers are not checked")

    # Progress and the next lesson.
    fid = [i["fid"] for i in py["lessons"]]
    progress = {}
    assert courses.next_lesson(py, progress)["fid"] == fid[0]
    progress[fid[0]] = (6000, 6000, 1, 100)
    progress[fid[1]] = (6000, 6000, 1, 101)
    assert courses.next_lesson(py, progress)["fid"] == fid[2]                           # after the last finished
    progress[fid[3]] = (20_000, 60_000, 0, 50)
    assert courses.next_lesson(py, progress)["fid"] == fid[3]                           # the one in progress wins
    progress[fid[3]] = (60_000, 60_000, 1, 102)
    assert courses.next_lesson(py, progress)["fid"] == fid[4]                           # across modules
    assert courses.lesson_after(py, fid[2])["fid"] == fid[3] and courses.lesson_after(py, fid[5]) is None
    info = courses.summary(py, progress)
    assert info["lessons"] == 6 and info["done"] == 3 and abs(info["fraction"] - 0.5) < 1e-9
    if timed:
        assert info["timed"] and info["remaining"] == 3 * 6000, info
    for f in fid:
        progress[f] = (1, 1, 1, 1)
    assert courses.next_lesson(py, progress) is None
    lib.activity.set_finished(fid[:2], True)
    assert {f for f, row in lib.activity.lessons().items() if row[2]} == set(fid[:2])
    lib.activity.set_finished(fid[:1], False)
    assert set(lib.activity.lessons()) == {fid[1]}

    # What the window shows: course cards, the course page, Keep learning, next lesson, speed, mark watched.
    cards = {c["name"]: c for c in lib.courses("")}
    assert sorted(cards) == ["Go", "Python course", "Rust basics", "Spanish"]
    assert [c["name"] for c in lib.courses("rust")] == ["Rust basics"]
    card = cards["Python course"]
    assert card["lessons"] == 6 and card["done"] == 1 and card["next"]["fid"] == fid[2] and card["nextIndex"] == 2
    assert card["sections"] == 3 and card["resources"] == 2 and card["speed"] == 1.0
    page = lib.query("Videos", "", "", "", ":course:" + card["id"], 0, 60)
    assert [r["fid"] for r in page["rows"]] == fid and page["total"] == 6
    assert [r["label"] for r in page["rows"]] == ["Module 1"] * 3 + ["Module 2"] * 2 + ["Module 10"]
    assert page["rows"][1]["progress"] == 1.0, "finished lessons show a full bar on the course page"
    info = lib.courseInfo(card["id"])
    assert info["sectionNames"] == ["Module 1", "Module 2", "Module 10"] and len(info["resourceRows"]) == 2
    assert lib.nextInFolder(fid[2])["fid"] == fid[3], "Up next follows the course across sections"
    assert lib.nextInFolder(fid[5]) == {}
    film = next(i for i in lib.pools["Videos"] if i["name"] == "Film.mp4")
    assert lib.courseOf(film["fid"]) == {} and lib.courseOf(fid[0])["name"] == "Python course"
    shelf = next(s for s in lib.shelves() if s["key"] == "learning")
    assert shelf["filter"] == ":courses" and shelf["rows"][0]["title"] == "Python course", [r["title"] for r in shelf["rows"]]
    assert shelf["rows"][0]["fid"] == fid[2] and "1 of 6 lessons" in shelf["rows"][0]["courseLine"]
    lib.markWatched(card["id"], "Module 1", True)
    assert {f for f, row in lib.activity.lessons().items() if row[2]} == set(fid[:3])
    assert lib.courses("python")[0]["next"]["fid"] == fid[3]
    lib.markWatched(card["id"], fid[3], True)                                 # one lesson by its id
    lib.markWatched(card["id"], "*", False)
    assert not lib.activity.lessons()
    lib.setCourseSpeed(fid[4], 1.5)
    assert lib.courseOf(fid[0])["speed"] == 1.5 and lib.courses("python")[0]["speed"] == 1.5
    lib.setCourseSpeed(film["fid"], 2.0)                                       # not a lesson: nothing saved
    assert list(app.state["courses"]["speed"].values()) == [1.5]
    lib.setCourseSpeed(fid[0], 1.0)
    assert "speed" not in app.state["courses"]
    assert lib.courseChange("make", "C:\\Elsewhere", "") == "That folder is not in your library."
    two = str(p5 / "Learning" / "Two clips")
    assert lib.courseChange("make", two, "") == "" and "Two clips" in {c["name"] for c in lib.courses("")}
    assert lib.courseChange("name", two, "  Pair  ") == "" and "Pair" in {c["name"] for c in lib.courses("")}
    assert lib.courseChange("name", two, "") == "" and "Two clips" in {c["name"] for c in lib.courses("")}
    assert lib.courseChange("unmake", two, "") == "" and "Two clips" not in {c["name"] for c in lib.courses("")}
    go = str(p5 / "Study" / "Go")
    assert lib.courseChange("not", go, "") == "" and "Go" not in {c["name"] for c in lib.courses("")}
    assert lib.courseChange("make", go, "") == "" and "Go" in {c["name"] for c in lib.courses("")}   # make undoes not
    assert lib.courseChange("unmake", go, "") == "" and lib.courseChange("bogus", go, "") == "Unknown change."
    assert app.state.get("courses", {}) == {}, app.state.get("courses")
    assert json.loads(app.config.read_text("utf8")).get("courses", {}) == {}

    # Overrides: make, not, rename, speed; a course inside a made course joins it.
    learning = str(p5 / "Learning")
    app.state["courses"] = {"add": [str(p5 / "Learning" / "Two clips")], "not": [str(p5 / "Study" / "Go")],
                            "names": {str(p5 / "Learning" / "Python course"): "Python 101"},
                            "speed": {str(p5 / "Learning" / "Python course"): 1.5}}
    cs = by_name()
    assert sorted(cs) == ["Python 101", "Rust basics", "Spanish", "Two clips"], sorted(cs)
    assert cs["Two clips"]["custom"] and len(cs["Two clips"]["lessons"]) == 2
    app.state["courses"]["add"].append(learning)
    assert sorted(by_name()) == ["Learning"] + ["Spanish"], sorted(by_name())          # Go is still refused
    app.state["courses"]["add"].remove(learning)

    # Renaming a course folder keeps its overrides; moving one file out does not rename the folder.
    os.rename(p5 / "Learning" / "Python course", p5 / "Learning" / "Python 3")
    app.scan(app.state["roots"])
    lib.refresh()
    new_root = str(p5 / "Learning" / "Python 3")
    assert app.state["courses"]["names"] == {new_root: "Python 101"}, app.state["courses"]
    assert app.state["courses"]["speed"] == {new_root: 1.5}
    assert "Python 101" in by_name()
    saved = json.loads(app.config.read_text("utf8"))
    assert saved["courses"]["names"] == {new_root: "Python 101"}, "library.json is saved with the new path"
    (p5 / "Learning" / "Rust basics" / "Misc").mkdir()
    os.rename(p5 / "Learning" / "Rust basics" / "03 Borrowing.mp4", p5 / "Learning" / "Rust basics" / "Misc" / "03 Borrowing.mp4")
    app.state["courses"]["names"][str(p5 / "Learning" / "Rust basics")] = "Rust"
    app.scan(app.state["roots"])
    lib.refresh()
    assert app.state["courses"]["names"].get(str(p5 / "Learning" / "Rust basics")) == "Rust"
    moves = courses.folder_moves([(r"D:\A\Old\x.mp4", r"D:\A\New\x.mp4"), (r"D:\A\y.mp4", r"D:\A\z.mp4")],
                                 exists=lambda p: p.endswith("New"))
    assert moves == {r"D:\A\Old": r"D:\A\New"}, moves
    assert courses.rewrite(r"D:\A\Old\Sub", moves) == r"D:\A\New\Sub" and courses.rewrite(r"D:\A\Older", moves) == r"D:\A\Older"
    check_marks(lib, p5, found)
    check_rules(lib, p5, found)
    lib.shutdown()
    check_marks_upgrade()

    # meta.db 1 -> 2 gains durations and keeps the tags it had.
    home = use_profile("Phase5 meta") / "LumaLocal"
    with sqlite3.connect(home / "meta.db") as db:
        db.execute("create table meta(fid text primary key, size integer, modified real, taken real, width integer, "
                   "height integer, camera text, title text, artist text, album text, albumartist text, track integer, "
                   "disc integer, year integer, art text) without rowid")
        db.execute("insert into meta(fid, size, modified, title) values ('song', 1, 1, 'Kept title')")
        db.execute("pragma user_version=1")
    db.close()
    m = meta.Meta(home / "meta.db")
    assert m.load()["song"]["title"] == "Kept title" and m.load()["song"]["duration"] is None
    m.save([{"fid": "clip", "size": 1, "modified": 1, "duration": 6000}])
    assert m.load()["clip"]["duration"] == 6000
    m.close()
    shutil.rmtree(home.parent, ignore_errors=True)
    print("Phase 5 courses OK: detection, roots, order, sections, resources, durations, next lesson, progress,"
          " overrides, renames")


def check_marks(lib, p5, found):
    """Bookmarks and notes: add, list, edit, delete, search, follow renames, survive a restart, export."""
    course = next(c for c in found() if c["name"] == "Python 101")
    first, second = course["lessons"][0], course["lessons"][1]
    a, b = first["fid"], second["fid"]
    note = lib.addMark("note", a, 65000, "  Closures capture variables\nsecond line  ")
    mark = lib.addMark("bookmark", a, 5000, "")
    assert note and mark
    assert lib.addMark("note", a, 1000, "   ") == 0 and lib.addMark("bookmark", "missing", 1, "") == 0
    assert lib.addMark("other", a, 1, "x") == 0 and lib.addMark("bookmark", a, -5, "") == 0
    rows = lib.marks(a)
    assert [(r["kind"], r["ms"], r["time"]) for r in rows] == [("bookmark", 5000, "0:05"), ("note", 65000, "1:05")], rows
    assert rows[1]["text"] == "Closures capture variables\nsecond line"
    lib.addMark("note", b, 3_725_000, "Généricité and traits")

    hits = lib.query("Videos", "closures", "", "", "", 0, 60)["rows"]
    assert [r["fid"] for r in hits] == [a] and hits[0]["where"] == "Note 1:05" and hits[0]["at"] == 65000, hits
    assert "<b>" in hits[0]["snippet"] and "Closures" in hits[0]["snippet"]
    hits = lib.query("Home", "genericite", "", "", "", 0, 60)["rows"]         # accents do not matter
    assert [r["fid"] for r in hits] == [b] and hits[0]["where"] == "Note 1:02:05", hits
    assert not lib.query("Documents", "closures", "", "", "", 0, 60)["rows"]
    lib.query("Videos", "NEAR( AND", "", "", "", 0, 60)

    assert lib.editNote(note, "Closures keep their scope") and lib.marks(a)[1]["text"] == "Closures keep their scope"
    assert not lib.query("Videos", "capture", "", "", "", 0, 60)["rows"]     # the index follows edits
    assert lib.query("Videos", "scope", "", "", "", 0, 60)["rows"]

    text = lib.notesMarkdown(course["id"])
    assert text.startswith("# Python 101\n") and "## Module 1" in text and "### Lesson 1" in text, text
    assert "- [1:05] Closures keep their scope" in text and "- [1:02:05] Généricité and traits" in text, text
    assert "0:05" not in text, "bookmarks are not exported"
    out = BASE / "Phase5 export" / "notes.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    from PySide6.QtCore import QUrl
    assert lib.exportNotes(course["id"], QUrl.fromLocalFile(str(out))) == ""
    assert out.read_text("utf-8") == text
    assert lib.exportNotes(course["id"], QUrl("https://example.com/x.md")) == "Choose a file to save to."
    assert lib.exportNotes("nope", QUrl.fromLocalFile(str(out))) == "This course has no notes yet."
    assert lib.exportNotes(course["id"], QUrl.fromLocalFile(str(BASE / "missing dir" / "x.md"))).startswith("Luma could not")

    # A renamed video keeps its marks; they survive a restart.
    old = first["path"]
    os.rename(old, old[:-4] + " (intro).mp4")
    app.scan(app.state["roots"])
    lib.refresh()
    moved = next(c for c in found() if c["name"] == "Python 101")["lessons"][0]
    assert moved["fid"] != a and moved["name"] == "Lesson 1 (intro).mp4"
    assert [r["kind"] for r in lib.marks(moved["fid"])] == ["bookmark", "note"] and not lib.marks(a)
    assert [r["fid"] for r in lib.query("Videos", "scope", "", "", "", 0, 60)["rows"]] == [moved["fid"]]
    lib.activity.close()
    from activity import Activity
    lib.activity = Activity(app.home / "activity.db")
    assert len(lib.marks(moved["fid"])) == 2
    assert lib.deleteMark("bookmark", mark) and [r["kind"] for r in lib.marks(moved["fid"])] == ["note"]
    assert lib.editNote(note, "") and not lib.marks(moved["fid"])          # empty text deletes a note
    assert not lib.query("Videos", "scope", "", "", "", 0, 60)["rows"]
    print("Phase 5 marks OK: bookmarks and notes saved, searched, edited, deleted, exported, kept across renames")


def check_rules(lib, p5, found):
    """Folder label rules: deepest rule wins, a file's own label wins over rules, Undo, renames; topics."""
    import json
    import courses
    def label(rel):
        path = os.path.normcase(str(p5 / rel))
        return next(i["label"] for i in lib.by_id.values() if os.path.normcase(i["path"]) == path)
    def fid(rel):
        path = os.path.normcase(str(p5 / rel))
        return next(f for f, i in lib.by_id.items() if os.path.normcase(i["path"]) == path)
    movies, learning = str(p5 / "Movies"), str(p5 / "Learning")
    assert label("Movies/Film.mp4") == "Movies"
    assert lib.folderLabel(movies, "Knowledge & Learning") == {"error": "", "previous": ""}
    assert label("Movies/Film.mp4") == "Knowledge & Learning" and lib.folderRule(movies) == "Knowledge & Learning"
    assert json.loads(app.config.read_text("utf8"))["rules"] == {movies: "Knowledge & Learning"}
    assert lib.folderLabel(movies, "Movies")["previous"] == "Knowledge & Learning"       # Undo restores this
    assert lib.folderLabel(movies, "")["previous"] == "Movies" and label("Movies/Film.mp4") == "Movies"
    assert "rules" not in app.state and lib.folderRule(movies) == ""
    assert lib.folderLabel("C:\\Elsewhere", "Movies")["error"] == "That folder is not in your library."
    assert lib.folderLabel(movies, "Bogus")["error"] == "Unknown label." and "rules" not in app.state

    # A file's own label beats a folder rule; the deepest rule wins; rules decide which folders are courses.
    assert not lib.change("label", "Movies", fid("Learning/Rust basics/01 Intro.mp4"))
    assert lib.folderLabel(learning, "Unsorted")["error"] == ""
    assert lib.folderLabel(str(p5 / "Learning" / "Python 3"), "Knowledge & Learning")["error"] == ""
    assert label("Learning/Rust basics/01 Intro.mp4") == "Movies"
    assert label("Learning/Rust basics/02 Ownership.mp4") == "Unsorted"
    assert label("Learning/Python 3/Module 1/Lesson 2.mp4") == "Knowledge & Learning"
    names = {c["name"] for c in found()}
    assert "Python 101" in names and "Rust basics" not in names, names
    assert {c["name"] for c in lib.courses("")} == names, "the Courses view sees rule changes at once"
    lib.folderLabel(str(p5 / "Learning" / "Python 3"), "")
    lib.folderLabel(learning, "")
    lib.change("label", "", fid("Learning/Rust basics/01 Intro.mp4"))
    assert label("Learning/Rust basics/02 Ownership.mp4") == "Knowledge & Learning"

    # A picture label on a video folder is kept but changes no video.
    assert lib.folderLabel(movies, "Screenshots")["error"] == "" and label("Movies/Film.mp4") == "Movies"
    lib.folderLabel(movies, "")

    # Rules follow a folder rename.
    lib.folderLabel(movies, "Knowledge & Learning")
    os.rename(p5 / "Movies", p5 / "Films")
    app.scan(app.state["roots"])
    lib.refresh()
    films = str(p5 / "Films")
    assert app.state["rules"] == {films: "Knowledge & Learning"}, app.state.get("rules")
    assert label("Films/Film.mp4") == "Knowledge & Learning"
    lib.folderLabel(films, "")

    # Topics come from course and folder names, with whole-word matching, and can be extended.
    def topics(name, root="D:\\Courses\\x", extra=None):
        return courses.topics_of({"name": name, "root": root}, extra)
    assert topics("Python 101", str(p5 / "Learning" / "Python 3")) == ["Programming"]
    assert topics("Agents with LLMs") == ["AI"] and topics("Maintaining a garden") == []
    assert topics("Deep learning in PyTorch") == ["Machine learning"]
    assert topics("C++ primer") == ["Programming"] and topics("Good habits") == []
    assert topics("Nifty options strategies") == ["Finance", "NSE/BSE"]
    assert topics("Week 1", "D:\\Courses\\AWS Solutions Architect") == ["Cloud"]
    assert topics("Spanish") == [] and topics("Spanish", extra={"Languages": ["spanish"]}) == ["Languages"]
    assert topics("Unity shaders", extra={"Game development": ["shaders"], "": ["x"], "Bad": "notalist"}) == ["Game development"]
    card = next(c for c in lib.courses("") if c["name"] == "Python 101")
    assert card["topics"] == ["Programming"], card
    app.state["topics"] = {"Languages": ["spanish"]}
    assert next(c for c in lib.courses("") if c["name"] == "Spanish")["topics"] == ["Languages"]
    del app.state["topics"]
    print("Phase 5 rules OK: folder labels, own labels win, deepest rule wins, Undo, renames; topics")


def check_marks_upgrade():
    """activity.db 3 -> 4 keeps a backup and the data."""
    import sqlite3
    from activity import Activity, SCHEMA
    home = use_profile("Phase5 activity") / "LumaLocal"
    old = home / "activity.db"
    with sqlite3.connect(old) as db:
        db.executescript("""CREATE TABLE progress(fid TEXT PRIMARY KEY, position INTEGER NOT NULL,
            duration INTEGER NOT NULL, updated INTEGER NOT NULL, finished INTEGER NOT NULL DEFAULT 0) WITHOUT ROWID;
            CREATE TABLE plays(fid TEXT PRIMARY KEY, count INTEGER NOT NULL, last INTEGER NOT NULL) WITHOUT ROWID;
            CREATE TABLE favorites(fid TEXT PRIMARY KEY, added INTEGER NOT NULL) WITHOUT ROWID;
            CREATE TABLE queue(kind INTEGER NOT NULL, pos INTEGER NOT NULL, fid TEXT NOT NULL,
                PRIMARY KEY(kind, pos)) WITHOUT ROWID;
            CREATE TABLE queue_place(id INTEGER PRIMARY KEY CHECK(id = 0), current INTEGER NOT NULL,
                position INTEGER NOT NULL);
            CREATE TABLE reading(fid TEXT PRIMARY KEY, page INTEGER NOT NULL, pages INTEGER NOT NULL,
                updated INTEGER NOT NULL) WITHOUT ROWID;
            INSERT INTO favorites VALUES ('abc', 1); INSERT INTO reading VALUES ('doc', 4, 10, 1);
            PRAGMA user_version = 3;""")
    db.close()
    assert SCHEMA == 4
    for _ in range(2):
        a = Activity(old)
        assert a.favorites() == ["abc"] and a.reading_at("doc") == 4
        assert a.db.execute("PRAGMA user_version").fetchone()[0] == 4
        assert a.add_mark("note", "v", 1000, "hello world") and a.search_notes('"hello"*')
        a.close()
    with sqlite3.connect(home / "activity.db.bak-3") as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 3
        assert db.execute("SELECT count(*) FROM sqlite_master WHERE name = 'notes'").fetchone()[0] == 0
    db.close()
    print("Phase 5 activity upgrade OK: backup kept, data kept, notes searchable")


def png_chunk(kind, data):
    import zlib
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def png_with(*chunks):
    """A real 64 x 64 PNG with extra chunks placed after IHDR."""
    raw = png("#40a070")
    return raw[:33] + b"".join(chunks) + raw[33:]


def webp_with(exif, prefix=True):
    """A WebP container with VP8X (640 x 480) and an EXIF chunk. The image data is not needed to read dates."""
    vp8x = b"VP8X" + struct.pack("<I", 10) + b"\x08\x00\x00\x00" + (639).to_bytes(3, "little") + (479).to_bytes(3, "little")
    data = (b"Exif\x00\x00" if prefix else b"") + exif
    chunk = b"EXIF" + struct.pack("<I", len(data)) + data + (b"\x00" if len(data) & 1 else b"")
    body = b"WEBP" + vp8x + chunk
    return b"RIFF" + struct.pack("<I", len(body)) + body


def heic_with(exif, iloc_version=0, brand=b"heic"):
    """An ISO BMFF file with ftyp, a meta box (iinf with an Exif item, iloc, ispe) and the Exif item in mdat."""
    def box(kind, payload):
        return struct.pack(">I", 8 + len(payload)) + kind + payload
    def full(kind, version, payload):
        return box(kind, bytes([version, 0, 0, 0]) + payload)
    item = struct.pack(">I", 6) + b"Exif\x00\x00" + exif
    infe_image = full(b"infe", 2, struct.pack(">HH", 1, 0) + b"hvc1" + b"\x00")
    infe_exif = full(b"infe", 2, struct.pack(">HH", 2, 0) + b"Exif" + b"\x00")
    iinf = full(b"iinf", 0, struct.pack(">H", 2) + infe_image + infe_exif)
    ispe = full(b"ispe", 0, struct.pack(">II", 4032, 3024))
    small = full(b"ispe", 0, struct.pack(">II", 320, 240))
    iprp = box(b"iprp", box(b"ipco", small + ispe))
    ftyp = box(b"ftyp", brand + b"\x00\x00\x00\x00mif1" + brand)
    def iloc(offset):
        if iloc_version == 0:
            body = bytes([0x44, 0x00]) + struct.pack(">H", 1) + struct.pack(">HHH", 2, 0, 1) + struct.pack(">II", offset, len(item))
        else:
            body = bytes([0x44, 0x00]) + struct.pack(">H", 1) + struct.pack(">HHHH", 2, 0, 0, 1) + struct.pack(">II", offset, len(item))
        return full(b"iloc", iloc_version, body)
    head = len(ftyp) + len(full(b"meta", 0, iinf + iloc(0) + iprp)) + 8
    meta = full(b"meta", 0, iinf + iloc(head) + iprp)
    return ftyp + meta + box(b"mdat", item)


def phase_6():
    """Polish: photo dates for PNG, WebP and HEIF; ..."""
    check_photo_dates()
    check_ass_subtitles()
    check_artist_pictures()
    check_unplayable()
    check_paused_scan()


def check_paused_scan():
    """Pausing saves the scan; closing Luma keeps it; the next start waits, paused, and Resume finishes it.
    Cancel, a changed folder list or a damaged file discards it."""
    import json
    import threading
    root = use_profile("Phase6 scan") / "Library"
    for a in range(12):
        for b in range(3):
            folder = root / f"Folder {a:02}" / f"Sub {b}"
            folder.mkdir(parents=True)
            for c in range(4):
                (folder / f"clip {c}.mp4").write_bytes(b"x" * (c + 1))
    total = 12 * 3 * 4
    app.state["roots"] = [str(root)]
    state_file = app.home / "scan.json"
    real_scandir, listed = os.scandir, []

    def slow_scandir(path):                       # pause once a few folders have been listed
        listed.append(path)
        if len(listed) == 6:
            app.set_paused(True)
        return real_scandir(path)

    def run_until_paused():
        listed.clear()
        os.scandir = slow_scandir
        try:
            app.start()
            wait(lambda: state_file.exists() and app.status["paused"], "paused scan saved", 10)
        finally:
            os.scandir = real_scandir

    def close_luma():                             # what quitting does: stop the thread, keep the file
        app.stop.set()
        wait(lambda: not app.status["busy"], "scan thread to end", 10)
        app.stop.clear()

    run_until_paused()
    saved = json.loads(state_file.read_text("utf8"))
    assert saved["roots"] == [str(root)] and saved["pending"] and 0 < len(saved["found"]) < total, len(saved["found"])
    close_luma()
    assert state_file.exists(), "closing Luma keeps a paused scan"
    app.files = {}
    app.start()                                   # the next launch
    assert app.status["busy"] and app.status["paused"] and app.status["restored"]
    assert app.status["count"] == len(saved["found"])
    time.sleep(0.5)
    assert app.status["busy"] and app.status["paused"], "it waits for Resume"
    app.set_paused(False)
    assert not state_file.exists()
    wait(lambda: not app.status["busy"], "resumed scan", 20)
    assert len(app.files) == total and not app.status.get("restored"), len(app.files)
    assert not state_file.exists()

    # Cancel forgets it; a changed folder list or a damaged file means a normal scan.
    run_until_paused()
    app.cancel()
    wait(lambda: not app.status["busy"], "cancelled scan", 10)
    app.stop.clear()
    assert not state_file.exists()
    run_until_paused()
    close_luma()
    app.state["roots"] = [str(root), str(root.parent)]
    assert app.load_scan_state() is None and not state_file.exists()
    app.state["roots"] = [str(root)]
    state_file.write_text("{not json", encoding="utf8")
    app.start()
    assert not app.status["paused"] and not state_file.exists()
    wait(lambda: not app.status["busy"], "normal scan", 20)
    assert len(app.files) == total
    print("Phase 6 paused scan OK: saved on pause, kept when closing, resumed on the next start; Cancel, folder"
          " changes and damaged files discard it")


def check_unplayable():
    """Media errors get a plain reason by kind; the card is marked for the session; a missing file says so."""
    from library import Library
    folder = use_profile("Phase6 unplayable") / "Videos"
    folder.mkdir()
    (folder / "broken.mkv").write_bytes(b"not a video")
    (folder / "fine.mp4").write_bytes(b"also not a video")
    app.state["roots"] = [str(folder)]
    app.scan(app.state["roots"])
    lib = Library()
    lib.refresh()
    fids = {i["name"]: i["fid"] for i in lib.pools["Videos"]}
    rows = lambda: {r["name"]: r["bad"] for r in lib.query("Videos", "", "", "", "", 0, 60)["rows"]}
    assert rows() == {"broken.mkv": False, "fine.mp4": False}
    assert lib.playbackProblem(fids["broken.mkv"], 0, "") == {} and lib.playbackProblem("nope", 2, "x") == {}
    p = lib.playbackProblem(fids["broken.mkv"], 2, "  Could not open media.\n FFmpeg error  ")
    assert p["reason"] == "This MKV file uses a format or codec that Luma cannot play." and p["kind"] == "MKV", p
    assert p["detail"] == "Could not open media. FFmpeg error"
    assert "damaged" in lib.playbackProblem(fids["broken.mkv"], 1, "")["reason"]
    assert "did not allow" in lib.playbackProblem(fids["broken.mkv"], 4, "")["reason"]
    assert rows() == {"broken.mkv": True, "fine.mp4": False}, rows()
    (folder / "fine.mp4").unlink()
    assert "missing" in lib.playbackProblem(fids["fine.mp4"], 1, "")["reason"]
    lib.shutdown()
    print("Phase 6 unplayable files OK: reasons by error kind, missing files, cards marked for the session")


def check_artist_pictures():
    """artist.jpg above the albums, folder.jpg in a folder named after the artist, the first album cover, then nothing."""
    from library import Library
    music = use_profile("Phase6 artists") / "Music"
    layout = {"Night Owls/Album A": "Night Owls", "Night Owls/Album B": "Night Owls",
              "The Testers/First": "The Testers", "Mixes/Party": "Mix Artist", "Mixes/Chill": "Plain Artist",
              "Solo/Only": "Solo Singer"}
    for n, (folder, artist) in enumerate(layout.items()):
        (music / folder).mkdir(parents=True)
        cover = png("#c04040") if artist == "Mix Artist" else None
        (music / folder / "song.mp3").write_bytes(id3(f"Song {n}", artist, folder.split("/")[1], 1, cover))
    (music / "Night Owls" / "artist.jpg").write_bytes(png("#101010"))
    (music / "The Testers" / "folder.jpg").write_bytes(png("#202020"))
    (music / "Mixes" / "folder.jpg").write_bytes(png("#303030"))        # not named after anyone: not an artist picture
    (music / "Solo" / "Only" / "artist.png").write_bytes(png("#404040"))
    app.state["roots"] = [str(music)]
    app.scan(app.state["roots"])
    lib = Library()
    lib.refresh()
    wait(lambda: not lib.reader.busy and not lib.pending, "metadata reader", 30)
    lib.refresh()
    art = {p["name"]: p["art"] for p in lib.artists("")}
    assert art["Night Owls"].endswith("/Night Owls/artist.jpg"), art
    assert art["The Testers"].endswith("/The Testers/folder.jpg"), art
    assert art["Solo Singer"].endswith("/Only/artist.png"), art
    assert art["Mix Artist"] and "folder.jpg" not in art["Mix Artist"], art            # its album's own cover
    assert art["Plain Artist"] == "", art                                              # initials
    lib.shutdown()
    print("Phase 6 artist pictures OK: artist.jpg, a folder named after the artist, the album cover, then initials")


def check_ass_subtitles():
    """ASS and SSA dialogue as plain text: commas kept, override codes, comments and drawings dropped."""
    from subtitles import parse_subtitles, beside
    ass = ("[Script Info]\r\nScriptType: v4.00+\r\n[V4+ Styles]\r\nFormat: Name, Fontname\r\nStyle: Default,Arial\r\n"
           "[Events]\r\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\r\n"
           "Dialogue: 0,0:00:01.50,0:00:03.00,Default,,0,0,0,,{\\an8\\b1}Hello, world\\Nsecond line\r\n"
           "Comment: 0,0:00:02.00,0:00:04.00,Default,,0,0,0,,not shown\r\n"
           "Dialogue: 0,0:00:00.20,0:00:00.90,Default,,0,0,0,,{\\p1}m 0 0 l 100 0 100 100{\\p0}\r\n"
           "Dialogue: 0,1:02:03.4,1:02:05.00,Default,,0,0,0,,A\\hB\r\n"
           "Dialogue: 0,bad,0:00:05.00,Default,,0,0,0,,skipped\r\n"
           "Dialogue: 0,0:00:09.00,0:00:08.00,Default,,0,0,0,,ends before it starts\r\n")
    cues = parse_subtitles(ass.encode("utf-8-sig"))
    assert cues == [[1500, 3000, "Hello, world\nsecond line"], [3723400, 3725000, "A B"]], cues
    ssa = ("[Script Info]\nScriptType: v4.00\n[Events]\nFormat: Marked, Start, End, Style, Name, MarginL, MarginR, MarginV, "
           "Effect, Text\nDialogue: Marked=0,0:00:05.00,0:00:06.00,Default,,0000,0000,0000,,Plain SSA\n")
    assert parse_subtitles(ssa.encode("cp1252")) == [[5000, 6000, "Plain SSA"]]
    assert parse_subtitles(b"[Events]\nDialogue: 0,0:00:01.00,0:00:02.00,x\n") == []    # no Format line
    folder = use_profile("Phase6 subs") / "Show"
    folder.mkdir()
    (folder / "Episode.mkv").write_bytes(b"x")
    (folder / "Episode.en.ass").write_text(ass, encoding="utf-8")
    tracks = beside(folder / "Episode.mkv")
    assert [t["label"] for t in tracks] == ["en   ·   ASS"] and tracks[0]["cues"] == cues, tracks
    print("Phase 6 subtitles OK: ASS and SSA dialogue as plain text, found beside the video")


def check_photo_dates():
    """PNG eXIf and Creation Time, WebP EXIF, HEIC/AVIF Exif items; hostile files; meta.db 2 -> 3 re-reads them."""
    import io
    import sqlite3
    import meta
    from library import Library
    day = lambda t: time.localtime(t)[:3]
    tiff = exif_tiff("2018:05:12 10:15:00", "Acme Shot 7")
    def read(data, ext):
        out, _ = (meta.read_photo(io.BytesIO(data), len(data)), None)
        return out
    found = read(png_with(png_chunk(b"eXIf", tiff)), "png")
    assert day(found["taken"]) == (2018, 5, 12) and found["camera"] == "Acme Shot 7" and found["width"] == 64, found
    found = read(png_with(png_chunk(b"tEXt", b"Creation Time\x00Sat, 12 May 2018 10:15:00 +0000")), "png")
    assert day(found["taken"]) in ((2018, 5, 12), (2018, 5, 11), (2018, 5, 13)) and "camera" not in found, found
    found = read(png_with(png_chunk(b"iTXt", b"Creation Time\x00\x00\x00en\x00\x002019-07-04T08:30:00")), "png")
    assert day(found["taken"]) == (2019, 7, 4), found
    found = read(png_with(png_chunk(b"iTXt", b"Creation Time\x00\x01\x00\x00\x00x\x9c")), "png")      # compressed: ignored
    assert "taken" not in found
    found = read(webp_with(tiff), "webp")
    assert day(found["taken"]) == (2018, 5, 12) and (found["width"], found["height"]) == (640, 480), found
    assert day(read(webp_with(tiff, prefix=False), "webp")["taken"]) == (2018, 5, 12)
    for version in (0, 1):
        found = read(heic_with(tiff, version), "heic")
        assert day(found["taken"]) == (2018, 5, 12) and (found["width"], found["height"]) == (4032, 3024), (version, found)
    assert day(read(heic_with(tiff, brand=b"avif"), "avif")["taken"]) == (2018, 5, 12)

    # Hostile or broken files give fewer details, never an error.
    good = heic_with(tiff)
    broken = [good[:60], good[:-10], good.replace(b"iloc", b"iloX"), b"\x00\x00\x00\x01ftyp" + b"\xff" * 16,
              png_with(struct.pack(">I", 0x7FFFFFFF) + b"eXIf"), webp_with(tiff)[:30], b"RIFF\xff\xff\xff\xffWEBPVP8X",
              good.replace(struct.pack(">I", 6) + b"Exif", struct.pack(">I", 0xFFFFFFF0) + b"Exif")]
    for data in broken:
        found = read(data, "heic")
        assert "taken" not in found or found["taken"] > 0
    assert meta.parse_any_time("2019:07:04 08:30:00") and meta.parse_any_time("nonsense") == 0.0
    assert meta.parse_any_time("1850-01-01") == 0.0

    # meta.db 2 -> 3: PNG, WebP and HEIC rows from before are read again once; JPEG rows are kept.
    p6 = use_profile("Phase6 dates") / "Photos"
    p6.mkdir()
    (p6 / "a.png").write_bytes(png_with(png_chunk(b"eXIf", tiff)))
    (p6 / "b.heic").write_bytes(heic_with(tiff))
    (p6 / "c.webp").write_bytes(webp_with(tiff))
    (p6 / "d.jpg").write_bytes(exif_jpeg("2016:01:02 09:00:00", "Acme Shot 5"))
    app.state["roots"] = [str(p6)]
    app.scan(app.state["roots"])
    with sqlite3.connect(app.home / "meta.db") as db:
        db.execute("create table meta(fid text primary key, size integer, modified real, taken real, width integer, "
                   "height integer, camera text, title text, artist text, album text, albumartist text, track integer, "
                   "disc integer, year integer, art text, duration integer) without rowid")
        for fid, record in app.files.items():
            taken = 1e9 if record[2] == "jpg" else None          # a JPEG row that must not be read again
            db.execute("insert into meta(fid, size, modified, taken) values (?, ?, ?, ?)", (fid, record[3], record[4], taken))
        db.execute("pragma user_version=2")
    db.close()
    lib = Library()
    lib.refresh()
    wait(lambda: not lib.reader.busy and not lib.pending, "metadata reader", 30)
    lib.refresh()
    taken = {i["name"]: i["taken"] for i in lib.pools["Pictures"]}
    for name in ("a.png", "b.heic", "c.webp"):
        assert day(taken[name]) == (2018, 5, 12), (name, taken)
    assert taken["d.jpg"] == 1e9, "a JPEG row from schema 2 is kept"
    lib.shutdown()
    with sqlite3.connect(app.home / "meta.db") as db:
        assert db.execute("pragma user_version").fetchone()[0] == 3
        assert {v for (v,) in db.execute("select version from meta where taken > 1e9")} == {3}
    db.close()
    print("Phase 6 photo dates OK: PNG eXIf and Creation Time, WebP EXIF, HEIC and AVIF Exif items, hostile files,"
          " meta.db 2 to 3")


# Phase 7 (0.12): storage insight, report only

def phase_7():
    """Storage insight: the space report, scan sizes over time; nothing is changed on disk."""
    check_space_report()
    check_duplicates()
    check_health()


def check_health():
    """The scan keeps the paths it could not read (capped), the next full scan replaces them, and the Health
    report adds offline sources, left-out folders, unreadable documents and files that would not play."""
    import store
    import textindex
    base = use_profile("Phase7 health")
    root, gone = base / "Library", base / "Unplugged"
    for name in ("Open/a.mp4", "Locked/b.mp4", "Locked/inner/c.mp4", "Docs/broken.pdf", "Docs/fine.txt", "Skip/x.mp4"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(b"%PDF-1.7 broken" if name.endswith(".pdf") else b"data")
    gone.mkdir()
    (gone / "kept.mp4").write_bytes(b"x")
    app.state["roots"] = [str(root), str(gone)]
    app.scan(app.state["roots"])                                   # both sources seen once
    locked = str(root / "Locked")
    real_scandir = os.scandir

    def refusing(path):                                            # Locked cannot be listed
        if os.path.normcase(str(path)) == os.path.normcase(locked):
            raise PermissionError(13, "Access is denied", str(path))
        return real_scandir(path)
    os.scandir = refusing
    try:
        os.rename(gone, base / "Unplugged later")                  # the drive goes away
        app.state["exclude"] = [str(root / "Skip")]
        app.scan(app.state["roots"])
    finally:
        os.scandir = real_scandir
    assert store.load_problems(app.index_path) == {"folders": [locked], "files": []}
    assert app.status["errors"] >= 1
    lib = Library()
    lib.refresh()
    fids = {os.path.basename(r[0]): f for f, r in app.files.items()}
    assert "c.mp4" in fids, "files under an unreadable folder are kept from the earlier scan"
    lib.texts.store(lib.texts.db, fids["broken.pdf"], 15, 0, textindex.UNREADABLE)
    lib.unplayable.add(fids["a.mp4"])
    h = lib.healthReport()
    assert [o["path"] for o in h["offline"]] == [str(gone)] and h["offline"][0]["files"] == 1, h["offline"]
    assert h["folders"] == [{"path": locked, "exists": True}] and h["files"] == []
    assert [d["name"] for d in h["documents"]] == ["broken.pdf"] and h["documents"][0]["reason"] == "Could not be read"
    assert [u["name"] for u in h["unplayable"]] == ["a.mp4"]
    assert h["excluded"] == [str(root / "Skip")] and h["issues"] == 4, h["issues"]
    assert not lib.revealPlace(str(base / "elsewhere")) == "", "places outside the sources are not shown"
    lib.shutdown()
    # The cap holds, and a clean full scan replaces the list.
    app.problems["folders"] = []
    for i in range(app.PROBLEM_CAP + 5):
        app.note_problem("folders", f"X:\\f{i}")
    assert len(app.problems["folders"]) == app.PROBLEM_CAP
    os.rename(base / "Unplugged later", gone)
    app.scan(app.state["roots"])
    assert store.load_problems(app.index_path) == {"folders": [], "files": []}
    print("Phase 7 health OK: unreadable folders kept with their files, offline sources, left-out folders,"
          " unreadable documents, files that would not play, the cap, and a clean scan clears the list")


def check_duplicates():
    """Only files that share a size are read; only quick matches are read in full; matches group by wasted space;
    hashes are cached, follow moved files and drop with removed ones; Pause holds; a damaged dup.db is rebuilt;
    source files are unchanged."""
    import dupes
    root = use_profile("Phase7 dupes") / "Library"
    K = 1024
    movie, song = os.urandom(3 * 1024 * K), os.urandom(200 * K)
    fixture = {"Films/movie.mkv": movie, "Backup/movie copy.mkv": movie, "Old/movie (1).mkv": movie,
               "Music/song.mp3": song, "Phone/song.mp3": song,
               "Other/same size.mp3": os.urandom(200 * K),                       # same size, different start
               "Other/same start.mp3": song[:-16] + b"0123456789abcdef",         # same start, different end
               "Small/a.txt": b"x" * 1000, "Small/b.txt": b"x" * 1000}            # under 64 KB: never compared
    for name, data in fixture.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    before = {name: ((root / name).read_bytes(), (root / name).stat().st_mtime_ns) for name in fixture}
    app.state["roots"] = [str(root)]
    app.scan(app.state["roots"])
    reads = {"quick": [], "full": []}
    real_quick, real_full = dupes.quick_hash, dupes.full_hash

    def counted(kind, real):
        def read(path, *args):
            reads[kind].append(os.path.relpath(path, root).replace(os.sep, "/"))
            return real(path, *args)
        return read
    dupes.quick_hash, dupes.full_hash = counted("quick", real_quick), counted("full", real_full)
    try:
        lib = Library()
        lib.refresh()
        for _ in range(5):
            lib.pulse_text()
            qapp.processEvents()
        assert not reads["quick"] and not lib.duplicates()["status"]["started"], "nothing is read before Find"
        lib.findDuplicates()
        wait(lambda: (lib.pulse_text() or True) and not lib.dup_worker.busy, "duplicates", 30)
        found = lib.duplicates()
        names = [sorted(c["name"] for c in g["copies"]) for g in found["groups"]]
        assert names == [["movie (1).mkv", "movie copy.mkv", "movie.mkv"], ["song.mp3", "song.mp3"]], names
        assert found["wasted"] == 2 * len(movie) + len(song) and found["files"] == 5 and found["count"] == 2
        assert sorted(reads["quick"]) == sorted(n for n in fixture if not n.startswith("Small")), reads["quick"]
        assert sorted(reads["full"]) == sorted(n for n in fixture if n.split("/")[0] in ("Films", "Backup", "Old",
                                                                                       "Music", "Phone")), reads
        # A moved copy keeps its hashes; a removed one drops out; nothing else is read again.
        reads["quick"].clear(), reads["full"].clear()
        (root / "Films" / "Kept").mkdir()
        os.replace(root / "Old" / "movie (1).mkv", root / "Films" / "Kept" / "movie (1).mkv")
        os.remove(root / "Phone" / "song.mp3")
        app.scan(app.state["roots"])
        lib.refresh()
        wait(lambda: (lib.pulse_text() or True) and lib.dup_worker.wanted is app.files and not lib.dup_worker.busy,
             "duplicates after changes", 30)
        found = lib.duplicates()
        assert [sorted(c["name"] for c in g["copies"]) for g in found["groups"]] == [
            ["movie (1).mkv", "movie copy.mkv", "movie.mkv"]], found["groups"]
        assert not reads["quick"] and not reads["full"], reads
        # Pause holds the worker between files; Resume finishes.
        (root / "New").mkdir()
        (root / "New" / "movie 3.mkv").write_bytes(movie)
        lib.pauseDuplicates(True)
        app.scan(app.state["roots"])
        lib.refresh()
        for _ in range(10):
            lib.pulse_text()
            time.sleep(0.05)
        assert not reads["full"] and lib.duplicates()["status"]["paused"], reads
        lib.pauseDuplicates(False)
        wait(lambda: (lib.pulse_text() or True) and not lib.dup_worker.busy and lib.duplicates()["files"] == 4,
             "duplicates after resume", 30)
        lib.shutdown()
    finally:
        dupes.quick_hash, dupes.full_hash = real_quick, real_full
    # A damaged dup.db is set aside and rebuilt; the cache is only a shortcut.
    (app.home / "dup.db").write_bytes(b"not a database" * 100)
    index = dupes.DupIndex(app.home / "dup.db")
    assert index.ok and not index.known and list(app.home.glob("dup.db.damaged-*"))
    index.close()
    fixture["Films/Kept/movie (1).mkv"] = fixture.pop("Old/movie (1).mkv")
    del fixture["Phone/song.mp3"]
    for name, data in fixture.items():
        assert (root / name).read_bytes() == data, name
    assert all((root / n).stat().st_mtime_ns == before[n][1] for n in fixture if n in before), "times unchanged"
    print("Phase 7 duplicates OK: same size then quick then full hash, bounded reads, groups by wasted space,"
          " cache follows moves and removals, Pause, damaged dup.db rebuilt, sources unchanged")


def check_space_report():
    """Totals per source, kind and type match the index; folders add up from the deepest; a nested source is
    counted once; the drill-down lists the largest first; an index from 0.11 gains the bytes column in place."""
    import sqlite3
    import storage
    import store
    base = use_profile("Phase7 space")
    root, nested, other = base / "Library", base / "Library" / "Lessons", base / "Other"
    sizes = {root / "a" / "b" / "deep.mp4": 5000, root / "a" / "song.mp3": 300, root / "top.pdf": 70,
             root / "a" / "b" / "c" / "photo.jpg": 900, nested / "lesson.mp4": 4000, other / "notes.txt": 11}
    for path, size in sizes.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\0" * size)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in sizes}
    # An index written by 0.11: scans has no bytes column. It is added in place and old rows stay.
    app.state["roots"] = [str(root), str(nested), str(other)]
    app.scan(app.state["roots"])
    with sqlite3.connect(app.index_path) as db:
        db.execute("create table old_scans as select scanned, seconds, count, folders, errors, added, changed, removed"
                   " from scans")
        db.execute("drop table scans")
        db.execute("create table scans(id INTEGER PRIMARY KEY, scanned INTEGER NOT NULL, seconds REAL NOT NULL,"
                   " count INTEGER NOT NULL, folders INTEGER NOT NULL, errors INTEGER NOT NULL, added INTEGER NOT NULL,"
                   " changed INTEGER NOT NULL, removed INTEGER NOT NULL)")
        db.execute("insert into scans(scanned, seconds, count, folders, errors, added, changed, removed)"
                   " select scanned - 86400, seconds, count, folders, errors, added, changed, removed from old_scans")
        db.execute("drop table old_scans")
    db.close()
    (root / "a" / "extra.mp4").write_bytes(b"\0" * 1000)
    app.scan(app.state["roots"])
    history = store.history(app.index_path)
    assert len(history) == 2 and history[0][2] is None and history[1][2] == sum(sizes.values()) + 1000, history
    assert history[0][0] < history[1][0], "oldest first"
    report = storage.Report(app.files, app.state["roots"], {r: True for r in app.state["roots"]})
    assert report.total == sum(sizes.values()) + 1000 and report.count == len(sizes) + 1
    roots = {r["path"]: (r["bytes"], r["files"]) for r in report.root_rows()}
    assert roots[str(root)] == (5000 + 300 + 70 + 900 + 1000, 5), roots       # Lessons is its own source
    assert roots[str(nested)] == (4000, 1) and roots[str(other)] == (11, 1), roots
    kinds = {k["name"]: k["bytes"] for k in report.kinds}
    assert kinds["Videos"] == 10000 and kinds["Pictures"] == 900 and kinds["Music"] == 300, kinds
    assert report.types[0]["name"] == "mp4" and report.types[0]["files"] == 3
    top = report.folder(str(root))
    assert [e["name"] for e in top["entries"]] == ["a", "top.pdf"] and top["parent"] == "", top
    assert top["entries"][0]["bytes"] == 5000 + 300 + 900 + 1000 and top["entries"][0]["files"] == 4
    a = report.folder(top["entries"][0]["path"])
    assert [e["name"] for e in a["entries"]] == ["b", "extra.mp4", "song.mp3"] and a["parent"] == str(root), a
    assert report.folder(str(root / "a" / "b"))["bytes"] == 5900
    assert report.folder(str(base / "nowhere")) is None
    assert [f["bytes"] for f in report.summary()["largest"][:2]] == [5000, 4000]
    # A file directly in a drive root, and an offline source kept from the last scan.
    drive = storage.Report({"x": ["Z:\\movie.mkv", "Videos", "mkv", 42, 0, 0]}, ["Z:\\"], {})
    assert drive.root_rows() == [{"path": "Z:\\", "bytes": 42, "files": 1, "online": False}]
    assert drive.folder("Z:\\")["entries"][0]["name"] == "movie.mkv"
    for p in ["D:\\a\\b.txt", "D:\\b.txt", "D:\\", "\\\\srv\\share\\x\\y.txt", "C:/x/y"]:
        assert storage.parent(p) == os.path.dirname(p), p
    # The library measures on a thread and keeps the result until the index or the sources change.
    lib = Library()
    lib.refresh()
    first = lib.storageReport()
    assert first["ready"] is False
    wait(lambda: lib.storageReport()["ready"], "space report")
    ready = lib.storageReport()
    assert ready["bytes"] == report.total and len(ready["history"]) == 2 and ready["roots"][0]["online"]
    assert lib.storageFolder(str(root))["files"] == 5 and lib.storageFolder(str(base / "nowhere")) == {}
    assert lib.revealFolder(str(base)), "a folder outside the sources is not shown"
    assert lib.revealFolder(str(root / "missing")), "a missing folder is not shown"
    lib.shutdown()
    assert {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in sizes} == before, "source files unchanged"
    print("Phase 7 space report OK: totals per source, kind and type, folder roll-up, nested and drive-root sources,"
          " growth history with the bytes column added in place")


PHASES = {name[6:]: fn for name, fn in globals().items() if name.startswith("phase_") and callable(fn)}


def run_one(key):
    """Run one phase in this process. True when it passed."""
    print(f"--- phase {key}", flush=True)
    try:
        PHASES[key]()
        return True
    except Exception:
        traceback.print_exc()
        ci.annotate(f"test_upgrade phase {key}", traceback.format_exc())
        print(f"--- phase {key} FAILED", flush=True)
        return False


def main(selected):
    """One phase runs here; several run one after another, each in its own Python process. Luma itself makes one
    Library per run, while each phase makes many, and leftovers of one phase must not decide whether the next
    passes (PLAN.md, phase 8: a crash seen only when phase 7 followed phase 6 in one process)."""
    keys = selected or sorted(PHASES, key=int)
    if len(keys) == 1:
        return 0 if run_one(keys[0]) else 1
    import subprocess
    failed = []
    for key in keys:
        code = subprocess.call([sys.executable, "-u", "-X", "faulthandler", os.path.abspath(__file__), key])
        if code:
            if code not in (0, 1):                     # the process died instead of reporting a failure
                print(f"--- phase {key} CRASHED (exit code {code})", flush=True)
                ci.annotate(f"test_upgrade phase {key}", f"The phase {key} process ended with exit code {code}.")
            failed.append(key)
    print("All phases passed" if not failed else f"Failed phases: {', '.join(failed)}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    code = main(sys.argv[1:])
    PROFILE.cleanup()
    sys.exit(code)
