"""Measure document reading and search: 5,000 generated documents on disk plus 95,000 synthetic media records.

Reports the reading rate, text.db size, and search time (name plus content) for typing sequences, median
and p95. Phase 4's budget: under 30 ms at the median.

Usage: bench_text.py [documents] [--corpus DIR] [--profile]
  --corpus DIR  keep the generated documents in DIR and reuse them next time (generating takes minutes)
  --profile     print where search time goes"""
import os
import random
import statistics
import sys
import tempfile
import time

args = sys.argv[1:]
CORPUS = args[args.index("--corpus") + 1] if "--corpus" in args else None
DOCS = next((int(a) for a in args if a.isdigit()), 5000)

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
    os.environ["LOCALAPPDATA"] = profile
    import app
    import docfixtures
    from desktop import Library
    from PySide6.QtCore import QCoreApplication
    qapp = QCoreApplication.instance() or QCoreApplication([])

    rng = random.Random(7)
    syllables = ["ka", "lo", "mi", "ter", "san", "vo", "rel", "qu", "ish", "den", "pa", "zor", "ul", "ne", "bri", "cha"]
    vocab = sorted({"".join(rng.choice(syllables) for _ in range(rng.randint(2, 4))) for _ in range(30000)})
    rng.shuffle(vocab)
    weights = [1 / (rank + 1) for rank in range(len(vocab))]          # Zipf: a few words are very common

    def words(n):
        return " ".join(rng.choices(vocab, weights, k=n))

    root = os.path.join(CORPUS, f"Library {DOCS}") if CORPUS else os.path.join(profile, "Library")
    made = os.path.join(root, ".complete")
    started = time.perf_counter()
    mix = [("txt", 0.35), ("docx", 0.25), ("pdf", 0.2), ("xlsx", 0.1), ("pptx", 0.1)]
    for i in range(0 if os.path.exists(made) else DOCS):
        kind = rng.choices([k for k, _ in mix], [w for _, w in mix])[0]
        folder = os.path.join(root, f"Folder {i % 120}")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"Document {i}.{kind}")
        if kind == "txt":
            with open(path, "w", encoding="utf8") as f:
                f.write("\n".join(words(rng.randint(8, 18)) for _ in range(rng.randint(10, 400))))
        elif kind == "docx":
            docfixtures.docx(path, paragraphs=[words(6)] + [words(rng.randint(20, 60)) for _ in range(rng.randint(5, 120))])
        elif kind == "pdf":
            docfixtures.pdf(path, pages=[words(rng.randint(60, 90)) for _ in range(rng.randint(1, 30))], outline=False)
        elif kind == "pptx":
            docfixtures.pptx(path, titles=[words(rng.randint(5, 30)) for _ in range(3)])
        else:
            docfixtures.xlsx(path)
    if not os.path.exists(made):
        open(made, "w").close()
    print(f"{'made or reused documents':<34} {DOCS} in {time.perf_counter() - started:.1f} s")

    app.state["roots"] = [root]
    app.scan(app.state["roots"])
    exts = ["mp4", "mkv", "mp3", "flac", "jpg", "png"]
    cats = ["Videos", "Videos", "Music", "Music", "Photos", "Photos"]
    synthetic = {f"{i:024x}": [os.path.join(root, f"Media {i % 400}", f"Clip {i}.{exts[i % 6]}"),
                               cats[i % 6], exts[i % 6], 1000 + i, 1700000000 + i, 1700000000]
                 for i in range(100_000 - DOCS)}
    app.files = {**synthetic, **app.files}
    lib = Library()
    lib.refresh()
    started = time.perf_counter()
    lib.start_reader()                       # tags and photo dates first: document reading waits for them
    while lib.reader.busy or lib.pending:
        qapp.processEvents()
        time.sleep(0.05)
    print(f"{'tag reading (reading waits)':<34} {time.perf_counter() - started:.1f} s")
    started = time.perf_counter()
    lib.queue_documents()
    while lib.text_reader.busy:
        qapp.processEvents()
        time.sleep(0.05)
    took = time.perf_counter() - started
    info = lib.text_reader.status()
    chars = lib.texts.db.execute("select sum(chars) from docs").fetchone()[0] or 0
    size = lib.texts.size()
    print(f"{'read documents':<34} {info['done']} in {took:.1f} s ({info['done'] / took:.0f} a second)")
    print(f"{'text.db':<34} {size / 1e6:.1f} MB for {chars / 1e6:.1f} M characters ({size / max(chars, 1):.2f} bytes each)")

    common, rare = vocab[0], vocab[len(vocab) * 2 // 3]
    sequences = {
        "common word, typed": [common[:n] for n in range(2, len(common) + 1)],
        "rare word, typed": [rare[:n] for n in range(2, len(rare) + 1)],
        "two words": [f"{common} {vocab[5][:n]}" for n in range(1, len(vocab[5]) + 1)],
        "phrase": [f'"{vocab[1]} {vocab[2]}"'],
        "file name": ["docu", "document", "document 12"],
        "no match": ["zzzq", "zzzqx"],
    }
    def arrival(term):
        """Time until document matches for term arrive from the search thread, then are shown."""
        lib.content_cache.clear()
        ready = []
        lib.contentReady.connect(lambda: ready.append(1))
        start = time.perf_counter()
        lib.query("Home", term, "", "", "", 0, 60)
        while not ready:
            qapp.processEvents()
            time.sleep(0.001)
        result = lib.query("Home", term, "", "", "", 0, 60)
        lib.contentReady.disconnect()
        return (time.perf_counter() - start) * 1000, result["total"]

    everything, arrivals = [], []
    for label, typed in sequences.items():
        times = []
        for _ in range(5):
            lib.last_search = None
            for term in typed:
                start = time.perf_counter()
                lib.query("Home", term, "", "", "", 0, 60)          # name matches; documents are asked for
                times.append((time.perf_counter() - start) * 1000)
        late = sorted(arrival(typed[-1]) for _ in range(5))
        arrivals += [t for t, _ in late]
        everything += times
        times.sort()
        print(f"search: {label:<26} window {statistics.median(times):6.1f} ms (p95 {times[int(len(times) * 0.95) - 1]:6.1f})"
              f"   documents arrive {statistics.median([t for t, _ in late]):6.1f} ms   ({late[0][1]} results)")
    if "--profile" in args:
        import cProfile
        import pstats
        lib.last_search = None
        prof = cProfile.Profile()
        prof.enable()
        for term in sequences["common word, typed"] + sequences["two words"]:
            lib.query("Home", term, "", "", "", 0, 60)
        prof.disable()
        pstats.Stats(prof).sort_stats("cumtime").print_stats(14)
    everything.sort()
    median = statistics.median(everything)
    print(f"{'search: all keystrokes':<34} median {median:6.1f} ms   p95 {everything[int(len(everything) * 0.95) - 1]:6.1f} ms"
          f"   budget 30 ms: {'met' if median < 30 else 'NOT met'}")
    print(f"{'documents arrive (all)':<34} median {statistics.median(arrivals):6.1f} ms   worst {max(arrivals):6.1f} ms")
    lib.shutdown()
