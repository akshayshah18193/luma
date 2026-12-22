# Luma plan and working context

This file holds the plan between sessions. Read it before starting work. Update it when a phase starts, when a phase ends and whenever a decision changes. Agents.md.txt has the standing rules (privacy, read-only originals, four sections, offline only). CHANGELOG.md records what shipped. This file covers what comes next and why.

Last updated: 2026-12-23. Phase 3 is built on branch `phase-3-durable`; phases 4 to 8 are planned.

## Status

| Phase | Release | Theme | Status |
|---|---|---|---|
| 1 | 0.6 | Photos, albums and episodes | Shipped |
| 2 | 0.7 | Live folders and a lighter app | Shipped |
| 3 | 0.8 | Nothing gets lost: version control, file identity across renames, playlists and queue | Built, packaged and tested; not merged |
| 4 | 0.9 | Documents you can find: full-text search and better document viewers | Planned |
| 5 | 0.10 | Courses: lessons, progress, bookmarks and notes | Planned |
| 6 | 0.11 | Polish: picture-in-picture, codec messages, more photo dates, artist pictures | Planned |
| 7 | 0.12 | Storage insight: duplicates and space, report only | Planned |
| 8 | 1.0 | Stabilize and ship | Planned |

Phases 1 and 2 are covered by `test_upgrade.py`, in the sections headed `# Phase 1` and `# Phase 2`.

## Review: why this order

1. **No version control.** The project folder is not a git repository, so a regression cannot be traced or rolled back. The root also holds about 210 MB of old ZIPs, build logs and screenshots.
2. **User data follows the path, not the file.** `app.file_id` is a hash of the normalized path. Favorites, watch progress and play history in activity.db, and manual labels in library.json, are keyed by it; playlists store raw paths. Renaming or moving a file, or a whole folder, silently drops all of it. The watcher already receives rename pairs from Windows (`watch.parse` discards the action code). Every later phase stores more per-file user data (PDF positions, course progress, notes), so this comes first.
3. **Documents is the weakest section.** Search matches only paths and music tags. PDFs have no page jump, outline or find. `.doc`, `.rtf`, `.odt`, `.ods`, `.odp` and `.ppt` get no preview. This was promised for v0.7 and not delivered.
4. **Learning is only a label.** It has no courses, per-course progress, bookmarks or notes (roadmap v0.8), yet many of the target topics are courses of numbered videos.
5. **Single-file growth.** `desktop.py` (1,148 lines) holds the model, queries, queue, activity and selftest. `test_upgrade.py` is one script in which the first failure hides everything after it.

## Rules for every phase

- Branch per phase once git exists (`phase-3-durable`, and so on). Commit in small steps; the user decides about pushing.
- Every new data file follows one of two patterns. **Rebuildable** files (index.db, meta.db, text.db, dup.db) are renamed `*.damaged-<time>` and rebuilt when damaged. **User data** files (library.json, activity.db) are backed up before any schema change to `*.bak-<version>`. A file written by a newer Luma is left untouched and the feature is turned off with a notice.
- Schema changes bump `PRAGMA user_version` and stay forward-only and repeatable (running the migration twice is harmless).
- Originals are never written. Each phase's test ends by checking that the fixture source bytes are unchanged.
- Every phase adds a `phase_N()` test function, updates README and CHANGELOG, bumps the version, and must pass `check.py`, `inspect_ui.py`, `test_upgrade.py`, `bench_query.py` and Build.bat's packaged selftest.
- No new runtime dependency without asking the user first. The packaged size must grow by no more than 5 MB per phase unless the user approves more.
- Performance budget for 100,000 files: startup to first grid under 1.5 s, view rebuild under 1 s, search under 30 ms per keystroke and idle CPU near zero.
- At the end of a phase, set its status here, move anything deferred to a later phase or to the backlog, and add an entry to the decisions log.

---

## Phase 3 (0.8): Nothing gets lost

**Goal:** renaming, moving or reorganizing files never loses favorites, progress, labels or playlist entries, and the code base is safe to change.

### 3.1 Foundation
- Run `git init` with a `.gitignore` for `.venv`, `build`, `dist`, `release`, `Luma-Desktop-*`, `*.zip`, `*.log`, `__pycache__`, `*.damaged-*`. Make the first commit the 0.7 source as is.
- Move old ZIPs, build logs and screenshot PNGs into `archive/` (ignored by git). Nothing is deleted. This needs the user's OK.
- Split `desktop.py` with no change in behavior:
  - `views.py`: ordering, queries, Home rows and music groups.
  - `playqueue.py`: queue, shuffle and Up next.
  - `library.py`: the `Library` QObject that QML talks to.
  - `desktop.py`: keeps only startup, selftest and `main`.
- Restructure `test_upgrade.py` into `phase_0()`, `phase_1()`, `phase_2()` and so on, each with its own temporary profile. Running `test_upgrade.py 3` runs one phase. A failure reports its phase and the run continues with the next one.

### 3.2 Following files when they move
- **Live notices:** keep the action code in `watch.parse`. Pair `FILE_ACTION_RENAMED_OLD_NAME` (4) with `FILE_ACTION_RENAMED_NEW_NAME` (5). A renamed folder maps every indexed path under the old prefix to the new prefix. A move between folders on the same volume arrives as remove plus add and goes through the matching rule below.
- **Rescans and unwatched drives:** after `merge`, match each removed record to an added record with the same size, modified time and extension. Accept a match only when it is unique on both sides and the name or the parent folder is unchanged. Ambiguous candidates are never matched, so data is never moved to the wrong file.
- **Carrying data over:** `app.update` and `app.scan` return a `moves` map {old fid: new fid}. One function, `carry(moves)`, then:
  - updates `progress`, `plays` and `favorites` in activity.db in one transaction;
  - re-keys `labels` in library.json;
  - rewrites paths inside `lists`, so playlists keep their old format and older Luma versions can still read them;
  - keeps the `indexed` date and cached meta.db entries.
- If a file disappears with no match, its activity rows stay, so it gets its data back if it returns to the same path (for example an unplugged drive). No orphan cleanup in 0.8; see the decisions log.

### 3.3 Playlists and queue
- Add a **Playlist order** sort, which becomes the default inside a playlist. Today, playlists display in the section's sort order.
- Reorder playlists with up and down buttons on each row, or Alt+Up and Alt+Down, plus Remove from playlist (Delete), Rename playlist and Delete playlist (with confirmation). The tracks themselves are never touched. Drag to reorder was deferred to the backlog.
- Save the play queue in activity.db (schema 2: `queue(pos, fid)` and `queue_state(current, position, shuffle, repeat)`), so music resumes where it stopped after a restart. Entries for missing files are skipped.

### 3.4 Tests
- Rename a file and a folder in a watched temporary folder; check that favorite, progress, label and playlist entries follow.
- Rescan-time moves, including two identical files that must stay unmatched.
- The activity.db 1 to 2 migration runs twice without harm and leaves a backup.
- Playlist reorder persists; the queue restores after a simulated restart.

**Done when:** the tests above pass; a v0.7 profile opens with nothing lost; `git log` shows the phase in small commits.

---

## Phase 4 (0.9): Documents you can find

**Goal:** typing a word that appears inside a document finds it, and opening a document is pleasant enough that people stop reaching for another app.

### 4.1 Text extraction (background, read-only)
- Add `textindex.py` with a rebuildable `%LOCALAPPDATA%\LumaLocal\text.db`. It uses SQLite FTS5 with `unicode61 remove_diacritics 2`; FTS5 is confirmed available in the bundled SQLite 3.45.3.
- Extract text from:
  - txt, md, csv, json and log files;
  - docx, xlsx and pptx (zip XML, extending `app.preview`);
  - odt, ods and odp (`content.xml`);
  - rtf, with control words stripped;
  - pdf, using `QPdfDocument.getAllText` page by page (confirmed in PySide6 6.12.1), with page numbers kept.
- Limits:
  - skip files over 50 MB;
  - keep at most 500,000 characters per file and 300 PDF pages;
  - use one low-priority worker that pauses during scans, tag reading and video playback, and can also be paused by hand.
- Key each entry on fid, size and modified time so only changed files are read again. Live changes and phase 3 moves feed the same queue; a move re-keys the entry rather than reading it again.
- Never run macros or embedded content. Show extracted text as plain text only. Encrypted or damaged files are marked unreadable and skipped until they change.

### 4.2 Search that looks inside
- Home and Documents search combine the current path and tag match with FTS5 matches. Results found inside a file show a one-line snippet with the matching words highlighted, plus the page number for PDFs.
- Support quoted phrases, and a prefix match on the last word so results update while typing.
- Show a progress line such as "Reading documents 1,240 / 5,600".

### 4.3 Document viewer
- **PDF:**
  - page counter, jump-to-page box, and PgUp and PgDn;
  - an outline panel from `QPdfBookmarkModel`;
  - find with next and previous (`QPdfSearchModel`), opened at the search term when the PDF was opened from a search result;
  - fit width, fit page, and + and - zoom;
  - reopening a PDF returns to the last page, saved in activity.db.
- **Word and ODT:** headings and paragraphs instead of flat text.
- **Spreadsheets (xlsx, ods, csv):** a sheet tab bar and a real grid of the first 200 rows by 50 columns. Formulas show their cached values and are never evaluated.
- **Presentations (pptx, odp):** one block per slide.
- **.doc and .ppt (binary):** extract readable text runs best-effort, labeled as such.
- Add a **Continue reading** row on Home from saved PDF positions.
- "Open with default app" is offered only if the user approves it (see open questions). It would need a confirmation naming the file type and is never offered for `.docm`, `.xlsm`, `.pptm`, `.html` or `.svg`.

### 4.4 Tests and benchmark
- Generate fixtures in code: a PDF made with `QPdfWriter`, plus docx, xlsx, pptx, odt and rtf files, a password-protected file, a fake docx (random bytes) and a 0-byte file.
- Check that words are found and that snippets and page numbers are correct; that editing one file re-reads only that file; that deleting text.db rebuilds it; and that a moved file keeps its text without being read again.
- Benchmark 5,000 synthetic documents: extraction rate, text.db size, and search latency (target under 30 ms).

**Done when:** these tests pass; `inspect_ui.py` renders the PDF outline, the spreadsheet grid and slide previews offscreen; the size budget holds.

---

## Phase 5 (0.10): Courses

**Goal:** a folder of lessons behaves like a course: you can see how far you are, continue with one click, and keep notes against moments in a video.

### 5.1 Detecting courses
- A course is a folder that holds at least 3 lesson videos in its subtree and is labeled Knowledge & Learning, or whose own name matches the learning patterns. Subfolders become sections (Module 1, Module 2). Lessons are ordered by natural sort of their path relative to the course root.
- The course root is the highest folder below a generic learning container (such as `Courses`, `Learning` or a source root) that holds no unrelated videos.
- Overrides are kept in library.json under `courses`: Make this a course, Not a course, Rename course and Set course root. They follow moves through phase 3's `carry`.
- PDFs and text files inside the course folder are listed as course resources. Archives stay hidden, as everywhere else.

### 5.2 Progress and playback
- Each lesson shows as done (from the existing `finished` flag), in progress or not started. A course page shows sections, lessons, the share completed and the total and remaining time, once durations are known.
- Durations come from playback and from a background header-only probe through Qt metadata. No ffprobe is required.
- Mark a lesson or a whole section watched or unwatched.
- **Next lesson** follows course order across folders. Home's **Keep learning** row becomes one card per course, showing its next lesson and progress, instead of a list of loose videos.
- Playback speed is remembered per course.

### 5.3 Bookmarks and notes (user data)
- Schema 3 of activity.db adds:
  - `bookmarks(id, fid, ms, label, created)`;
  - `notes(id, fid, ms, text, created, updated)`;
  - an FTS5 table `notes_fts`. It stays in activity.db because notes are user data, unlike text.db.
- In the video viewer, B adds a bookmark and N adds a note at the current time. Both are listed in a side panel; clicking one seeks to it.
- Notes are searchable from Home search, under a "Notes" group in the results.
- Export a course's notes as Markdown through a Save dialog the user confirms. The file goes where the user chooses and never into the course folder by default.

### 5.4 Bulk classification and topics
- Set the label for a folder: a folder rule in library.json `rules`, applied in the Agents.md order after manual labels. Per-file labels still win. An "Undo" notice is shown, and resetting to Automatic is always available.
- Topic chips come from course and folder names through an editable keyword table, with no online lookup: AI, Machine learning, Programming, Cloud, Game development, Quantum computing, Finance and NSE/BSE.

### 5.5 Tests
- A fixture course tree with modules and lessons named Lesson 1 to Lesson 12.
- Check detection, ordering, next lesson across modules, completion, overrides, and bookmarks and notes surviving a course folder rename.
- Check note search, Markdown export to a temporary folder, and the activity.db 2 to 3 migration.

**Done when:** these tests pass; Home shows course cards for the fixtures; notes survive a restart and a rename.

---

## Phase 6 (0.11): Polish

**Goal:** close the small gaps people meet every day.

- **Picture-in-picture:** a small, always-on-top, frameless video window that shares the existing `MediaPlayer`, with play and pause, close and return. Video keeps playing while the user browses. Music is still paused while video plays.
- **Unplayable files:** when Qt reports a media error, show the container, the codec where `QMediaMetaData` exposes it, and a plain reason, with Show in folder and Copy path. Cards for files that failed are marked so the user is not surprised twice.
- **Photo dates:**
  - HEIC/HEIF: read the Exif item from the ISO BMFF `meta`/`iloc` boxes, header only;
  - PNG: `eXIf` chunk and `tEXt` "Creation Time";
  - WebP: `EXIF` chunk;
  - Existing meta.db entries are read again only for these types.
- **Artist pictures:** `artist.jpg` or `folder.jpg` in an artist-level folder, otherwise the first album cover; initials stay the last resort.
- **ASS/SSA subtitles:** show their dialogue text with styling removed.
- **Paused scan survives closing:** store the walk frontier (folders still to list) and the partial results in index.db's scans table. The next launch offers Resume; otherwise it runs a normal scan.
- **Sleep timer for music** (15, 30, 60 min or end of track), because it is cheap and often asked for.
- **Tests:** HEIC, PNG and WebP date fixtures built in code; a picture-in-picture window opened and closed offscreen; error-message text for a corrupt video; paused scan resume across a simulated restart.

---

## Phase 7 (0.12): Storage insight (report only)

**Goal:** show where space goes and what is duplicated, without ever deleting anything.

- **Duplicates:** group files by size, then hash the first and last 64 KB, then compute a full SHA-256 only for files that still match. One bounded worker, paused by scans and playback, results cached in a rebuildable `dup.db` keyed by fid, size and modified time. Groups are shown by wasted space, with Show in folder and Copy path for each copy.
- **Space:** size per source folder, a drill-down list of the largest folders and files, totals per section and type, and growth over time from the existing `scans` table.
- **Health:** offline sources, unreadable folders, left-out folders and files skipped as unreadable, with counts.
- **No delete, move or rename actions in this phase.** If the user later wants clean-up, that is a separate phase that follows the Agents.md rules: preview every change, use the Recycle Bin rather than permanent delete, confirm explicitly, keep an operation log, and plan undo.
- **Tests:** a fixture with exact duplicates, same-size different files and same head different tail; check that hashing work is bounded and that source bytes are unchanged.

---

## Phase 8 (1.0): Stabilize and ship

**Goal:** a release someone else can install and trust.

- **Scale:** a synthetic 250,000-file profile. Measure startup, memory, view rebuild, search and live-update cost; fix anything over budget. Add a memory ceiling check to the selftest.
- **Recovery:** kill Luma during an index write, a library.json save and an activity.db write. Fill the disk during a thumbnail write. Unplug a drive mid-scan (simulated). In every case, the next launch starts with no data loss beyond the interrupted step.
- **Upgrades:** saved profiles from 0.2, 0.4, 0.7 and each phase's release open correctly in 1.0, checked by an automated test that uses stored fixture profiles (synthetic paths only).
- **Accessibility:**
  - an accessible name on every control and a logical focus order;
  - Windows high-contrast and reduced-motion settings respected;
  - a full keyboard-only walkthrough of every section;
  - a check with Narrator.
- **Diagnostics:** an About page with version, Qt and Python versions, GPU or software rendering, index counts and timings, and a "Copy diagnostics" button that never includes paths, names or tags.
- **Packaging:** keep the portable ZIP. Optionally add a per-user installer with Start menu entry and uninstall that leaves `%LOCALAPPDATA%\LumaLocal` unless asked. The installer tool is a new build dependency and needs the user's approval. Sign the build if a certificate is available.
- **Release checklist** in the README: tests, selftest, clean-machine run, upgrade run and changelog.

---

## Backlog (unscheduled, keep modular and offline)

OCR for screenshots and scanned PDFs, local semantic search, face grouping with explicit consent, similar-photo detection, movie metadata from local NFO files, backup and restore of library.json and activity.db, multiple profiles, a guided physical-organization tool (only with the full Agents.md safeguards).

## Phase 3 outcome (2026-12-23)

- Done: git repository with a baseline commit; `desktop.py` split into `classify.py`, `subtitles.py`, `views.py`, `playqueue.py`, `playlists.py`, `moves.py` and `library.py`; `test_upgrade.py` split into `phase_0()` to `phase_3()`; moves followed by live notices and by rescans; pending moves saved in index.db; playlist order, move, remove, rename and delete; the play queue restored after a restart.
- Tests: `test_upgrade.py` (phases 0 to 3), `inspect_ui.py`, `check.py` and the source `--selftest` pass. A check with rename hints turned off makes the live-rename test fail, which shows the hints are what solve identical files. `bench_query.py` is unchanged against the 0.7 baseline (views about 0.7 s; search 24 to 35 ms between runs on both, so the 30 ms target is not met yet; this predates phase 3 and is carried to phase 4).
- Build.bat (2026-12-23): packaged build and selftest passed; release\Luma is 134 MB, the same as 0.7, with 594 files.
- Not done yet: moving old ZIPs and logs into `archive/` (git ignores them, so this was not needed), and merging the branch.
- Known limits: moves between an unwatched drive and anything else are found only at the next rescan, and only when they are unambiguous. Luma 0.7 cannot open the upgraded activity.db (the 0.8 upgrade keeps `activity.db.bak-1`).

## Decisions log

- 2026-12-23: The original phase plan was never written down. It was reconstructed from CHANGELOG and test_upgrade.py. The user asked for a review and proposals saved in this file so context survives between sessions.
- 2026-12-23: The user asked to plan all phases before implementing any. Durability (phase 3) was moved ahead of documents, because file ids are path hashes and every later phase stores more per-file user data.
- 2026-12-23: Playlists keep their path-based format in library.json and are rewritten on moves, so older Luma versions can still read them.
- 2026-12-23: The user approved starting phase 3, which counts as approval of the phase order.
- 2026-12-23: File ids stay path hashes. Instead of a new id scheme, moves are detected and user data is re-keyed (`Library.carry`), which keeps every existing file format and older versions working.
- 2026-12-23: Orphan cleanup after 90 days was dropped for 0.8. Activity rows carry no "last seen" time, so age could not be judged safely, and the rows are tiny.
- 2026-12-23: Playlist reordering uses buttons and keys rather than drag; drag in a GridView needs more work than it is worth now.
- 2026-12-23: Notes live in activity.db with their own FTS table, not in text.db, because notes are user data and text.db is rebuildable.

## Open questions for the user

1. Settled: phase order approved by starting phase 3.
5. Phase 3: Build.bat done. Merge `phase-3-durable` into master?
2. Done: `git init`. Still open: move old ZIPs, logs and screenshots into `archive/` (not deleted)? Git already ignores them.
3. Should "Open with default app" exist (phase 4), or should Copy path stay the only way out?
4. Phase 8 installer: portable ZIP only, or also a per-user installer, which adds a build tool?
