"""Measure enumeration on disposable files only, after the OS cache warms."""
import tempfile
import time
import statistics
import os
from pathlib import Path

with tempfile.TemporaryDirectory() as profile:
    os.environ['LOCALAPPDATA'] = profile
    import app
    root = Path(profile).resolve() / "Media"
    root.mkdir()
    for n in range(40):
        folder = root / str(n)
        folder.mkdir()
        for i in range(100):
            (folder / f"Lesson {i}.mp4").touch()
    for paths in [[str(root)], [str(root),str(root/"0"),str(root)]]:
        times = []
        for _ in range(6):
            start = time.perf_counter()
            app.scan(paths)
            times.append(time.perf_counter()-start)
            assert len(app.files)==4000, app.status
        print(len(paths), "roots, 4000 files, median ms", round(statistics.median(times[1:])*1000,1),flush=True)
