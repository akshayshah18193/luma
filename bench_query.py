"""Measure library views and queries on 100,000 synthetic records (no files touched)."""
import os
import statistics
import tempfile
import time

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
    os.environ["LOCALAPPDATA"] = profile
    import app
    from desktop import Library
    root = os.path.join(profile, "Media")
    app.state["roots"] = [root]
    exts = ["mp4", "mkv", "mp3", "flac", "jpg", "png", "pdf", "docx"]
    cats = ["Videos", "Videos", "Music", "Music", "Photos", "Photos", "Documents", "Documents"]
    app.files = {f"{i:024x}": [os.path.join(root, f"Folder {i % 400}", f"Lesson {i}.{exts[i % 8]}"),
                               cats[i % 8], exts[i % 8], 1000 + i, 1700000000 + i, 1700000000]
                 for i in range(100_000)}
    os.makedirs(root)
    lib = Library()

    def timed(label, fn, runs=5):
        times = []
        for _ in range(runs):
            start = time.perf_counter()
            fn()
            times.append(time.perf_counter() - start)
        print(f"{label:<34} median {statistics.median(times) * 1000:8.1f} ms")

    timed("build views (first refresh)", lambda: (setattr(lib, "snapshot", None), lib.refresh()), runs=3)
    timed("refresh (unchanged)", lib.refresh)
    timed("home newest first", lambda: lib.query("Home", "", "", "", "", 0, 60))
    timed("home name A-Z", lambda: lib.query("Home", "", "", "", "", 2, 60))
    timed("home folder + name", lambda: lib.query("Home", "", "", "", "", 5, 60))
    timed("search 'lesson 9'", lambda: lib.query("Home", "lesson 9", "", "", "", 0, 60))
    timed("videos search + name", lambda: lib.query("Videos", "folder 3", "", "", "", 2, 60))
    timed("home rows (shelves)", lib.shelves)
    if "--profile" in os.sys.argv:
        import cProfile, pstats
        lib.snapshot = None
        cProfile.run("lib.refresh()", os.path.join(profile, "prof"))
        pstats.Stats(os.path.join(profile, "prof")).sort_stats("tottime").print_stats(8)
    lib.shutdown()
