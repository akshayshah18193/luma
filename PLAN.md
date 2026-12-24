# Luma plan and working context

This file holds the plan between sessions. Read it before starting work. Update it when a phase starts, when a phase ends and whenever a decision changes. Agents.md.txt has the standing rules (privacy, read-only originals, four sections, offline only). CHANGELOG.md records what shipped. This file covers what comes next and why.

Last updated: 2026-12-23. Phase 3 is built on branch `phase-3-durable`; phases 4 to 8 are planned.

## Status

| Phase | Release | Theme | Status |
|---|---|---|---|
| 1 | 0.6 | Photos, albums and episodes | Shipped |
| 2 | 0.7 | Live folders and a lighter app | Shipped |
| 3 | 0.8 | Nothing gets lost: version control, file identity across renames, playlists and queue | Shipped: v0.8.0 on GitHub |
| R | - | Git, GitHub and release pipeline: see RELEASE_PLAN.md | Pipeline live, v0.8.0 published; ruleset not applied yet |
| 4 | 0.9 | Documents you can find: full-text search and better document viewers | Shipped in v0.10.0 (no separate v0.9.0 release) |
| 5 | 0.10 | Courses: lessons, progress, bookmarks and notes | Shipped: v0.10.0 (PR #6, with phase 4) |
| 6 | 0.11 | Polish: picture-in-picture, codec messages, more photo dates, artist pictures | Shipped: v0.11.0 (PR #7) |
| 7 | 0.12 | Storage insight: duplicates and space, report only | Built on `phase-7-storage` (0.12.0), waiting for its pull request |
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

**Status:** in progress on branch `phase-4-documents` (from `main` after PR #1). Started 2026-12-23 at the user's word ("move to next plan") while the GitHub CLI could not sign in.

| Step | State | Notes |
|---|---|---|
| 0. CI readable without sign-in | Done | `ci.py` turns test failures into public error annotations; checks run on every branch push. Found the runner failure: the test job never built `luma_eq.dll`. Fixed. The same two commits sit alone on `fix/ci-test-job` for `main`. |
| 1. `docread.py` readers | Done | All types in 4.2 plus `docfixtures.py`. test_upgrade phase 4 checks words, labels, order, notes, refusals, time limit, char cap, and that files are never held open or changed. |
| 2. `textindex.py` and worker | Done | Wired into refresh, live changes and moves; progress line with Pause. Tests: read once, edit re-reads alone, moves kept, removals dropped, pause, deleted/damaged/newer text.db, budget. |
| 3. Search | Done | Safe query building, content hits after name matches with where and snippet, incremental name search, `bench_text.py`. Budget decision below: content search runs on its own thread. UI test shows the snippet on a card. |
| 4. PDF viewer | Done | `ui/PdfViewer.qml`: page field, prev/next, zoom (buttons, Ctrl+wheel, Ctrl+= / - / 0), fit width or page, outline panel, find with match count, highlight and F3 / Shift+F3. Remembers the page (activity schema 3, backup `activity.db.bak-2`) and reopens there; opened from a search hit it starts at the hit. Home has Continue reading with % read. Tests: 2 -> 3 upgrade, reading places, UI test drives all of it. |
| 5. Office previews | Done | `docread.preview` returns flow blocks (headings from styles.xml names or English ids, paragraphs, tables) for Word, ODT, RTF and EPUB; a grid per sheet with cell places, numbers and dates for xlsx, ods and csv (200 rows x 50 columns); slide cards with titles and notes for pptx and odp; rough text with a label for doc, xls and ppt. Prepared on its own thread ("Opening..."), last 6 cached. `ui/DocPreview.qml` exists only while a document is open. A search hit opens its sheet or slide. Tests: preview checks in phase 4, UI test drives grid, tabs, slides, headings and a hit on the second sheet. |
| 6. Open with default app | Done | Approved by the user ("start implementing pending steps"). `opener.py`: document types only; refuses Office macros (vbaProject.bin, OLE VBA storage), OpenDocument Basic and scripts, RTF embedded objects, PDF JavaScript and launch actions. "Open in app" in the document viewer asks first, naming the type; the check runs again just before `QDesktopServices.openUrl` on a `checked_path`. Tests: allowed and refused fixtures; UI test confirms and records the launch. |
| 7. Docs, 0.9.0, Build | Done | VERSION 0.9.0, CHANGELOG, README.txt and README.md (features, 4 new screenshots, data table, shortcuts, limitations, roadmap). Build.bat: packaged selftest passed; release\Luma 134 MB, 597 files (0.8: 134 MB, 594). |

Found while building steps 1 and 2 (also in the decisions log):
- Loading a PDF by path keeps the file locked until the document object is destroyed, even after `close()`. The reader loads PDFs from memory instead, so a user can always rename a file Luma is reading. The viewer (step 4) holds the file only while it is open: the PDF reader sits in a Loader that exists only while a PDF is shown, and the UI test renames the PDF right after closing it.
- Qt's QML `PdfSearchModel` gives match outlines as `QPolygonF`, which JavaScript cannot read; the viewer draws them with Qt Shapes (`PathMultiline`). Outline entries with a `/Fit` destination print a harmless "bookmark with invalid location" warning; they still jump to the right page.
- The offscreen Qt platform has no fonts, so `QPdfWriter` cannot make test PDFs with text. `docfixtures.pdf` writes PDFs by hand with the built-in Helvetica font (and an outline, for step 4).
- A failed SQLite open leaves the handle open on Windows, which stopped a damaged text.db being set aside. Fixed.
- **Budget decision (4.4), measured with `bench_text.py` on 5,000 generated documents plus 95,000 media records:** searching document text inline cost 232 ms at the median. Profiling showed 90% of that was a per-character accent fold in Python (replaced by a cached `str.translate` table: about 1 ms per 10,000 characters) and making snippets for all 200 hits (now only for shown rows). What remained was SQLite ranking common words, about 93 ms, which no query change removes. So content search runs on its own thread (`textindex.Searcher`, own read connection, only the latest request counts, snippets for the first 60 hits made there). Result: the window spends 0.1 ms at the median (p95 33 ms, the first keystroke's full name scan, same as 0.8); document matches arrive 46 ms later at the median (75 ms for a very common word, worst 590 ms). They are appended after the name matches rather than in a separate group: the snippet line marks them, and a group header in the grid was not worth the complexity.
- Reading rate in the benchmark: 48 documents a second once tag reading is done. Document reading waits while tags and photo dates are read (by design); the benchmark's 95,000 fake media records made that wait 20 minutes, so it is now timed separately.
- The window's card reuse (`syncRows`) did not refresh a card already on screen when only its snippet changed; found by the UI test and fixed.
- A 3-minute accidental run against the real profile read 5,106 documents (about 28 per second; 1 unreadable) into a 30 MB text.db: 0.99 bytes per character, close to the estimate.

### 4.0 What was measured before planning

| Question | Finding | Consequence |
|---|---|---|
| Can PDFs be read off the main thread? | `QPdfDocument.load` and `getAllText(page)` work on a Python worker thread: 50 pages in 355 ms (about 7 ms a page). Accents survive (`café`). | No new dependency. One worker thread. |
| Does FTS5 handle accents and prefixes? | `unicode61 remove_diacritics 2` matches `cafe` to `café`; `resum*` works. | Users never need to type accents. |
| How big is a full FTS5 index? | Normal FTS5 with prefix indexes: 511 MB for 214 M characters (2.4 bytes per character). | Too big. Not used. |
| A leaner layout? | Contentless FTS5 (`content=''`, `contentless_delete=1`, no prefix index) plus page text zlib-compressed in a plain table: 181 MB for the same text (0.85 bytes per character). Queries with snippets built in Python: 11 to 18 ms for words, 13 ms for a prefix, 41 ms for a phrase (50 hits). | This layout is chosen. Real text compresses better than the random test text, so real files will be smaller. |
| Index maintenance? | `INSERT INTO words(words) VALUES('optimize')` took about 9 minutes on that index. | Never run optimize. Rely on automerge and, when idle, short `merge` steps of at most 0.2 s. |
| Is search already within budget? | Name search on 100,000 files: 24 to 35 ms between runs (0.7 and 0.8 alike). Search waits for a 160 ms pause in typing. | Make name search incremental (4.4), so that name and content search together stay under 30 ms. |
| Can QML show PDF outlines and find? | QtQuick.Pdf 6.12 provides `PdfBookmarkModel`, `PdfSearchModel` and `PdfPageNavigator`. `PdfMultiPageView` opens web links with `Qt.openUrlExternally`. | Build on the models in our own view; do not use `PdfMultiPageView`. Links stay inactive. |

### 4.1 text.db (rebuildable)

`%LOCALAPPDATA%\LumaLocal\text.db`, owned by a new `textindex.py`. Deleting it only means documents are read again. Damaged: renamed `text.db.damaged-<time>` and rebuilt. Newer schema: left alone, and content search is off with a notice.

```sql
CREATE TABLE docs(fid TEXT PRIMARY KEY, size INTEGER, modified INTEGER,
                  state INTEGER,        -- 1 read, 2 unreadable or encrypted, 3 skipped (too big or wrong type)
                  pages INTEGER, chars INTEGER, read_at INTEGER) WITHOUT ROWID;
CREATE TABLE pages(id INTEGER PRIMARY KEY, fid TEXT NOT NULL, page INTEGER NOT NULL, body BLOB NOT NULL);
CREATE INDEX pages_fid ON pages(fid);
CREATE VIRTUAL TABLE words USING fts5(body, content='', contentless_delete=1,
                                      tokenize='unicode61 remove_diacritics 2');   -- rowid = pages.id
```

- A "page" is a PDF page, a slide, a sheet, or about 10,000 characters of other text. It is the unit of a hit and of a snippet.
- An entry is valid while `size` and `modified` match the index record. Edited files are read again; unchanged ones never are.
- Moves (phase 3) call `textindex.rekey(moved)` from `Library.carry`, so a moved document is not read again.
- Removed files: their rows are deleted when the library drops them, after a full scan or a live removal. Rows of files that are only offline are kept.
- **Limits:**
  - skip files over 50 MB;
  - keep at most 200,000 characters per file and at most 300 PDF pages;
  - total budget 1 GB of text.db by default. When it is full, the oldest-modified documents are not read, and the progress line says so.

### 4.2 Extractors (`docread.py`, read-only, plain text only)

| Types | Method |
|---|---|
| txt, md, csv | Read at most 400 KB; decode UTF-8, then UTF-16 (with BOM), then cp1252. |
| docx | `word/document.xml`: paragraphs, with headings kept by `w:pStyle` (Heading1 to Heading6, Title) and table cells. |
| xlsx | `xl/workbook.xml` sheet names, `sharedStrings.xml` and cell values (cached values only; formulas are never evaluated). One page per sheet. |
| pptx | `ppt/slides/slideN.xml` in number order, one page per slide, plus notes when present. |
| odt, ods, odp | `content.xml`: paragraphs and headings, tables and sheets, and draw pages as slides. |
| rtf | A small parser that drops control words, groups such as `\fonttbl`, `\pict` and `\*` destinations, and keeps `\'xx` and `\u` characters. |
| epub | Spine order from `content.opf`; text from each XHTML file with tags stripped; one page per chapter. |
| pdf | `QPdfDocument`, one page per PDF page. Password-protected and damaged files get state 2. |
| doc, xls, ppt (binary) | Best effort: runs of readable UTF-16LE and cp1252 text from the file, at least 4 characters long. The preview labels them "Rough text from an older format". |
| log, json | Not indexed (noisy, and often hold tokens). Previews work as now. |

Safety, shared by all extractors:
- A zip budget of 20 MB uncompressed, checked before reading each member.
- XML with a `<!DOCTYPE` is rejected, as now. XML is parsed with `iterparse` and elements are cleared as it goes.
- No macro, script, embedded object or external link is ever loaded or followed.
- Each file gets a time limit of 20 s on the worker. A file that fails or runs over gets state 2.

### 4.3 The reading worker

- One Python thread that pauses while any of these is true: a scan is running, tags are being read, a video is playing, or the user pressed Pause. It reuses the `quiet()` idea from idle thumbnails, but an open document viewer does not pause it.
- **Order:**
  1. documents opened or shown in search right now;
  2. recently modified documents, newest first;
  3. the rest.
- Live changes and rescans add changed documents to the queue. Removals and moves update text.db directly.
- Progress line: "Reading documents · 1,240 of 5,600", with Pause and Resume, like the scan line. Reading stops cleanly when Luma closes; a half-read file is simply read again next time.
- Writes go in batches of up to 25 pages per transaction. When idle it runs `merge` steps; it never runs `optimize`.

### 4.4 Search

- **Query handling:**
  - the user's text is turned into a safe FTS5 query: each word is quoted, the last word gets `*` for prefix matching while typing, and text in double quotes stays a phrase;
  - no FTS operators are exposed, so `AND`, `NEAR(` and similar typed in the box are treated as plain words.
- **Results:**
  - Home and Documents searches list file-name and tag matches first, as now, then documents that match only inside, ranked by `bm25`, at most 200;
  - a hit from inside shows a one-line snippet in the card caption, with the words highlighted, built from the compressed page text, plus "p. 12" for PDFs and "Slide 4" or "Sheet: Budget" where it applies.
- **Faster name search:** when the new text extends the previous one and nothing else changed, only the previous matches are filtered. This saves most of the cost while typing.
- **Budget gate:** on the 5,000-document benchmark, name plus content search must stay under 30 ms at the median. If the content part alone goes over 20 ms, content hits move to a worker and arrive a moment later in a separate "Inside documents" group. The decision is recorded here when measured.

### 4.5 Document viewer

**PDF** (our own view built on QtQuick.Pdf models; `PdfMultiPageView` is not used):
- A toolbar with "Page n of N", a jump-to-page box, PgUp and PgDn, Home and End, and Fit width, Fit page, + and - zoom (Ctrl+wheel).
- An outline panel from `PdfBookmarkModel`, hidden when the PDF has none.
- Find in document (Ctrl+F) with `PdfSearchModel`: result count, next and previous (F3 and Shift+F3), and highlights on the page.
- Opening a PDF from a content hit starts find with the search text and jumps to the hit's page.
- The page is remembered: activity.db schema 3 adds `reading(fid PRIMARY KEY, page, pages, updated)`. `Activity.carry` re-keys it on moves, and the schema 2 upgrade backup rule applies.
- Links stay inactive, as in 0.8.

**Office and OpenDocument preview** (`docread.preview(path)` returns blocks; QML draws them):
- Word, ODT, RTF and epub: headings, paragraphs and tables, with a plain-text fallback.
- xlsx, ods and csv: a sheet tab bar and a grid of the first 200 rows by 50 columns, with column letters and row numbers. Cells show cached values.
- pptx and odp: one card per slide, with title and body text and notes when present.
- Binary doc, xls and ppt: rough text with a clear label.
- Rendering runs on the worker; the viewer shows "Opening..." and never blocks the window.

**Home:** a **Continue reading** row from `reading`, with a progress bar showing the page fraction. It sits next to "Jump back in", and that row stops repeating files already in Continue reading.

**Open with default app:** built only if the user says yes (open question 3). If yes: a confirmation that names the file type, never for `docm`, `xlsm`, `pptm`, `html`, `htm`, `svg`, `js` or any executable type, and opened with `QDesktopServices.openUrl` on a verified path.

### 4.6 Tests and benchmark

- `phase_4()` in test_upgrade.py, with fixtures generated in code:
  - a 3-page PDF from `QPdfWriter`, plus a small hand-written PDF that has an outline (QPdfWriter cannot write one);
  - docx, xlsx (2 sheets), pptx (3 slides with notes), odt, ods, odp, rtf (with `\u` and `\'e9`) and epub;
  - a password-protected PDF, a "docx" made of random bytes, a zip bomb that must hit the budget, an XML file with a DOCTYPE, a 0-byte file and a 60 MB file that must be skipped.
- **Checks:**
  - words, accents, prefixes and phrases are found;
  - snippets and page, slide and sheet labels are correct;
  - editing one file re-reads only that file;
  - a moved file keeps its text without being read again;
  - deleting text.db rebuilds it;
  - unreadable and oversized files are marked and skipped until they change;
  - activity.db 2 to 3 migration with backup;
  - source bytes are unchanged.
- `inspect_ui.py`:
  - a PDF with toolbar, outline and find (count and next);
  - opening from a content hit lands on its page;
  - the spreadsheet grid and slide cards render;
  - Continue reading appears;
  - screenshots of each are saved.
- `bench_text.py`: 5,000 synthetic documents with a realistic size mix. It reports extraction rate, text.db size, search latency (name plus content, median and p95) and viewer open time.

### 4.7 Work order (one commit each, tests green at each step)

1. `docread.py` extractors with their unit checks.
2. `textindex.py` (text.db, worker, rekey), wired into `Library.refresh`, `apply_delta` and `carry`, plus the progress line.
3. Search: safe query building, content hits with snippets, incremental name search, and `bench_text.py` with the budget decision recorded here.
4. PDF viewer: toolbar, outline, find, remembered page (activity schema 3) and Continue reading.
5. Structured Office and OpenDocument previews.
6. Open with default app, only if approved.
7. README, CHANGELOG, version 0.9, PLAN.md outcome, Build.bat selftest and size check.

### 4.8 Risks

| Risk | Mitigation |
|---|---|
| A crafted file hangs or exhausts memory in a parser | Budgets, `iterparse`, 20 s limit per file, state 2 on failure, no retries until the file changes |
| Reading competes with playback or browsing | Pauses as listed in 4.3, one thread, small batches |
| text.db grows large | 1 GB budget, caps per file, compressed pages, contentless index |
| PDFium in Qt crashes on a bad PDF, taking Luma down | If it happens in testing, move PDF reading into a short-lived child process (`Luma.exe --read-pdf`); decided at step 2 |
| Content search makes typing slow | Budget gate and async fallback (4.4) |

**Done when:** all of 4.6 passes; Build.bat's selftest passes; the packaged size grows by no more than 5 MB; median name plus content search is under 30 ms on the benchmark; and this file records the outcome.

---

## Phase 5 (0.10): Courses

**Goal:** a folder of lessons behaves like a course: you can see how far you are, continue with one click, and keep notes against moments in a video.

Status: in progress on branch `phase-5-courses` (started from `phase-4-documents` on 2026-12-23, after the user asked to merge phase 4 and start phase 5).

| Step | Status | Notes |
|---|---|---|
| 1. `courses.py` detection, overrides, durations | Done | Detection by climbing section-like folder names, order, sections, resources, next lesson, summary; overrides in library.json `courses` follow folder renames (`folder_moves` requires the old folder gone and the new one present). meta.db schema 2 adds `duration` (ALTER TABLE, tags kept) read from MP4/MOV `mvhd` and MKV/WebM headers; videos of those types join the background reader. `Activity.lessons` and `set_finished`. Tests: phase 5 (generated course tree with real clips when ffmpeg is present). |
| 2. Courses view, course page, Keep learning, next lesson, mark watched, speed | Done | Courses chip in Videos with course cards; `:course:<id>` results give the course page (lessons in course order, section names on each row, finished lessons full); header with Continue/Start, Mark watched (course or section), Rename (CoursePanel), Not a course or Remove course. Card menu: Mark as watched or not, Open course, Make this folder a course. Up next follows course order. Keep learning shows one card per unfinished course, most recently studied first. Speed is saved per course from the speed menu and [ ]. Tests: phase 5 library checks; UI test drives the Courses view, the page, Continue and Mark watched. |
| 3. Bookmarks and notes (activity schema 4), note search, Markdown export | Done | activity.db schema 4 (backup `activity.db.bak-3`): `bookmarks` and `notes` tables, `notes_fts` (FTS5, accents folded) kept in step by triggers; both follow renames through `carry`. Video viewer: B adds a bookmark, Shift+N pauses and opens a note editor (Ctrl+Enter saves, Esc cancels, empty text deletes); the Bookmarks and notes panel (`ui/MarksPanel.qml`, button beside the speed) lists both by time, a row seeks, notes can be edited, both deleted. N no longer skips a lesson while typing a note; a closed editor hands the keyboard back (the UI test caught it keeping focus). Search in Home and Videos finds videos by their notes ("Note 1:05" with the snippet) and opening one starts at the note. Course menu: Export notes… writes Markdown (sections, lessons, `- [m:ss] note`; bookmarks are not exported) to a file chosen in a Save dialog that starts in Documents. Tests: phase 5 marks (CRUD, search, edits re-indexed, rename, restart, export, refusals) and the 3 to 4 upgrade; UI test drives B, Shift+N and the panel. A full local run once timed out on phase 3's live folder rename under load; phase 3 alone passed twice. |
| 4. Folder label rules and topic chips | Done | library.json `rules` {folder: label} for Videos and Pictures, applied in `classify.describe` after automatic labels; the deepest rule wins and a file's own label wins over any rule; a picture label on a video folder changes nothing. Card menu **Label this folder** (labels plus Automatic, current rule checked); the notice offers **Undo** for 8 seconds (new `undoToast`). Rules follow folder renames. Rules change labels, not course membership: once a folder is a course, all its videos are lessons. Topics: `courses.TOPICS` keyword table (AI, Machine learning, Programming, Cloud, Game development, Quantum computing, Finance, NSE/BSE), whole-word matching on the course name and its folder and parent folder names, extended by library.json `topics`; course cards carry `topics`, and the Courses view shows a chip per topic found. Tests: phase 5 rules and topics; UI test drives Undo and the topic filter. |
| 5. Docs, 0.10.0, Build | Done | VERSION 0.10.0, CHANGELOG, README.txt, README.md (Courses section, 3 new screenshots: courses, course-page, notes; shortcuts and data table). Screenshots found two fixes: note text color in the panel and "0 min" for times under a minute (now seconds). Build.bat: packaged selftest passed; release\Luma 134 MB, 599 files (0.9: 134 MB, 597). |

### 5.0 What the code already has (read before planning, 2026-12-23)
- Videos are labeled Movies, Knowledge & Learning or Unsorted by `classify.category` (folder names first, then the file name; `LEARN` and `UNIT` patterns). Manual labels are per file in library.json `labels`.
- `activity.progress` has position, duration and `finished` per file; it follows moves. Schema 3 is taken by reading places, so bookmarks and notes are **schema 4** (backup `activity.db.bak-3`).
- "Next video" is `views.nextInFolder`: the next file in the same folder only. Home's Keep learning row is the first 24 learning videos.
- N is already "next video" in the viewer, so a note at the current time is **Shift+N**; B (bookmark) is free.
- No video durations are known until a video has played. `meta.py` already walks MP4 boxes for tags; it can read `mvhd` for duration, and a small EBML reader can read MKV/WebM `Duration`. Both are header-only.
- Music's album pages (`openAlbum`, a detail header and a list) are the pattern for a course page.

### 5.1 Detecting courses (`courses.py`, pure functions over the views)
- Start from every folder that directly holds Knowledge & Learning videos. Climb to the parent while the current folder's name looks like a section (starts with a number, or with module, chapter, unit, section, part, week, day, lesson, lecture, session, class or topic) and the parent is still inside the source root. Where the climb stops is the course root. This keeps "Study/Python" and "Study/Rust" as two courses, and "Python/Module 1" and "Python/Module 2" as one.
- A course needs at least 3 lessons in its subtree. Sections are the lesson folders' paths relative to the root ("Module 1", "Module 2 / Extras"); lessons at the root are the first section. Lessons are ordered by natural sort of their relative path.
- Overrides in library.json `courses`: `add` (Make this a course, which also sets the root), `not` (Not a course), `names` (Rename course) and `speed` (playback speed per course). All are keyed by folder path, and a folder rename found by moves rewrites them (old prefix to new prefix, from the moved files' paths).
- Resources: documents (PDF, Word, text...) inside the course folder, listed on the course page. Archives stay hidden.
- Durations: meta.db gains `duration` (schema bump; meta.db is rebuildable) read from MP4/M4V/MOV `mvhd` and MKV/WebM `Duration`, header-only, by the existing background reader. Playback durations from `progress` fill the gaps.

### 5.2 Courses view, course page and progress
- Videos gets a **Courses** view next to the grid: one card per course with its name, lesson count, progress bar and next lesson. Topic chips filter it (5.4).
- The course page (like an album page): name, "7 of 12 lessons", total and remaining time when durations are known, **Continue** (plays the next lesson), Mark section watched or unwatched, the lessons grouped by section with done, in progress or not started, and the resources.
- Next lesson: the in-progress lesson if there is one, else the lesson after the most recently played finished one, else the first unfinished lesson in course order. Up next after a lesson ends follows course order across sections, instead of the folder only.
- Mark a lesson or a section watched or unwatched (`activity.set_finished`).
- Home's **Keep learning** becomes one card per course with its progress; clicking plays the next lesson, and See all opens the Courses view.
- Playback speed is remembered per course and applied when one of its lessons starts.

### 5.3 Bookmarks and notes (user data, activity.db schema 4)
- Tables: `bookmarks(id, fid, ms, label, created)`, `notes(id, fid, ms, text, created, updated)` and `notes_fts` (FTS5, `unicode61 remove_diacritics 2`, kept in step with `notes`). They follow moves through `Activity.carry`.
- In the video viewer, **B** adds a bookmark and **Shift+N** a note at the current time. A side panel lists both by time; clicking one seeks there; notes can be edited and deleted.
- Search on Home and in Videos also finds notes: the lesson's card appears after name matches with "Note 12:34" and the note's words, and opening it seeks to that moment.
- **Export notes** on the course page writes Markdown (course, sections, lessons, `[12:34] note`) through a Save dialog. The dialog starts in the user's Documents folder, never in the course folder.

### 5.4 Folder label rules and topics
- **Label this folder** (card menu and Manage folders): a rule in library.json `rules` {folder: label}, applied after automatic labels and before nothing else: a file's own manual label still wins. A notice offers Undo, and Automatic removes the rule. Rules follow folder renames like course overrides.
- Topic chips come from course and folder names through a keyword table, with no online lookup: AI, Machine learning, Programming, Cloud, Game development, Quantum computing, Finance and NSE/BSE. The table lives in `courses.py` and can be extended through library.json `topics` {topic: [keywords]}.

### 5.5 Tests
- `test_upgrade.py` phase 5 with a generated course tree: "Python course/Module 1..3/Lesson 1..12", lessons at a course root, two courses under one plain folder, a movie folder that must not become a course, PDFs as resources.
- Checks: detection and roots, ordering (Lesson 2 before Lesson 10), next lesson across modules and after finished lessons, completion and remaining time, overrides (make, not, rename, speed) and their survival across a course folder rename, folder rules (per-file label wins, Undo), topics, durations from MP4 and MKV headers, bookmarks and notes CRUD, notes surviving a rename and a restart, note search, Markdown export to a temporary folder, activity.db 3 to 4 migration with backup.
- `inspect_ui.py`: Courses view and course page render, Continue plays the next lesson, B and Shift+N add entries, the notes panel seeks, Keep learning shows course cards.

**Done when:** these tests pass; Home shows course cards for the fixtures; notes survive a restart and a rename; Build.bat's selftest passes; the size grows by no more than 2 MB.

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

### Steps (branch `phase-6-polish`, from main after v0.10.0)

| Step | Status | Notes |
|---|---|---|
| 1. Photo dates for HEIC/HEIF, PNG and WebP; meta.db schema 3 | Done | `meta.read_png` (IHDR size, eXIf, tEXt/iTXt Creation Time in EXIF, ISO or RFC 1123 form; compressed iTXt ignored), `read_webp` (VP8X size, EXIF chunk with or without the Exif prefix), `read_heif` (meta box only: iinf Exif item, iloc versions 0 to 2 with one extent, largest ispe; mdat is never read beyond the Exif item). `read_photo` picks the reader by signature, not extension. meta.db schema 3 adds `version`; PNG, WebP, HEIC, HEIF and AVIF rows from before are read once more. Tests: phase 6 fixtures built in code, hostile and truncated files, and the 2 to 3 upgrade. The tag reader's slowness on missing files was not in path checks (0.04 ms each); left in the backlog. |
| 2. ASS/SSA subtitle text | Done | `.ass` and `.ssa` beside a video are listed with SRT and VTT. `subtitles.parse_ass` reads `[Events]` by its Format line (Text last, commas kept), drops Comment lines, override blocks and `\\p` drawings, and turns `\\N`, `\\n` and `\\h` into line breaks and spaces. Tests: ASS and SSA samples, bad times, a missing Format line, a file found beside a video. |
| 3. Artist pictures | Done | `artist.jpg`/`artist.png` above an artist's album folders or in their only folder; `folder.jpg` above the albums only when that folder is named after the artist; otherwise the first album cover; initials last. Found from the index (`artist_pics` beside `art`), no extra disk reads. Artist cards and the artist header show it. Tests: phase 6, four artists covering each case. |
| 4. Unplayable files: a clear message and a marked card | Done | `library.playbackProblem(fid, error, message)` gives a plain reason by `MediaPlayer.Error` (format or codec, damaged or incomplete, access denied) or says the file is missing, with the file type and the player's own message; the viewer shows it with the container and codecs when the player reports them, plus Show in folder and Copy path. Asking marks the file for the session: rows carry `bad` and grid cards show "Won't play". Music errors use the same reasons in the notice. Tests: phase 6 reasons and marks; UI test opens an unplayable lesson. |
| 5. Picture-in-picture | Done | `ui/PipWindow.qml`: a frameless, always-on-top tool window (420 x 236, bottom right, dragged anywhere, double-click returns) with play/pause, Back to Luma and Close. The same `MediaPlayer` keeps playing: only `videoOutput` moves. P or the button beside the speed starts it; the viewer closes without stopping the video. Opening another file ends it; music starting pauses it; Up next does not start while it is shown. Not offered for a video with an error. Tests: UI test on a real clip (keeps playing and position, Back returns) and the close path. |
| 6. Music sleep timer | Done | A moon button in the Dock: 15, 30 or 60 minutes, End of this track, or Off, with the time left beside it. Music fades over the last 5 seconds (`musicVolume` = volume x fade, video volume untouched) and pauses; End of track pauses instead of moving on. Tests: UI test runs a short timer to its end, End of track, 30 minutes and Off. |
| 7. A paused scan survives closing | Done | When a scan pauses, the scan thread saves `scan.json` beside index.db (roots, left-out folders, the folder stack, files found, folders seen, failures); the folder being listed is listed again on resume. Closing Luma keeps it; the next start waits, paused, as "Paused since last time", and Resume continues (the file is deleted once running). A finished scan, Cancel (`app.cancel`, including a save that lands just after it), a changed folder list, changed left-out folders or a damaged file discard it. Tests: phase 6 pauses after six folders, simulates closing, restarts and resumes to the full count; Cancel, changed roots and a damaged file. The full run also caught fresh reader records missing the meta version, which made a moved PNG read again. |
| 8. Docs, 0.11.0, Build | Done | VERSION 0.11.0, CHANGELOG, README.txt, README.md (features, shortcuts, data table with scan.json, limitations, roadmap); screenshots regenerated. Build.bat: packaged selftest passed; release\Luma 134 MB, 600 files (0.10: 134 MB, 599). |

### 6.0 What the code already has (read before planning, 2026-12-24)
- `meta.read_photo` reads JPEG APP1 and TIFF/DNG EXIF only (`PHOTO_EXT`). Every picture is already queued for the metadata reader, so PNG, WebP and HEIC files have meta.db rows with no date; their size and time match, so they would never be read again. meta.db therefore goes to **schema 3** with a `version` column: a picture row of these types written before version 3 is stale and read once more. meta.db stays rebuildable, so no backup.
- `subtitles.parse_subtitles` handles SRT and WebVTT; `beside` lists only `.srt` and `.vtt`.
- Artist cards (`Initials`) never show a picture; albums use embedded art, then `folder.jpg`/`cover.jpg` in the album folder (`self.art`).
- The viewer shows one line, "Unsupported or unreadable file", for any media error, with no reason, and cards are not marked.
- Scans keep no state on disk until they finish: `app.walk` holds its `pending` folder stack in memory. Pause is an in-memory `threading.Event`.
- There is no second window; the viewer is a `Panel` in the main window and owns `video`'s `VideoOutput`.

### 6.1 Design notes
- **Photo dates:**
  - PNG: walk chunks up to IDAT; `eXIf` holds a TIFF block; `tEXt`/`iTXt` "Creation Time" holds a date string (RFC 1123 or EXIF style).
  - WebP: RIFF chunks; `EXIF` holds TIFF, with or without an "Exif\\0\\0" prefix; `VP8X` gives the size.
  - HEIC/HEIF/AVIF: ISO BMFF `meta` box, then `iinf`/`infe` finds the item of type `Exif`, and `iloc` gives its offset and length. The payload starts with a 4-byte offset to the TIFF header. Only boxes are read; at most 256 KB of Exif. `ispe` gives the size.
  - Everything is bounded: 64 chunks or boxes, and lengths checked against the file size.
- **ASS/SSA:** `[Events]` with its `Format:` line; `Dialogue:` lines split into the format's fields, with Text last (it may contain commas). Override blocks `{...}` are removed, `\\N` and `\\n` become new lines, and `\\h` becomes a space. Comments are skipped.
- **Artist pictures:** `artist.jpg`, `artist.png` or `folder.jpg` in the folder above an artist's album folders, when all of that artist's albums share it; otherwise the first album cover; initials last. These are looked up once per music view build, from the index, with no disk reads.
- **Unplayable files:**
  - map `MediaPlayer.error` and the file extension to a plain reason (format not supported, file damaged or incomplete, cannot be read);
  - show the container and, when the player reports them, the video and audio codecs;
  - offer Show in folder and Copy path;
  - failed fids are remembered for the session (`library.markUnplayable`), and their cards show a small badge.
- **Picture-in-picture:** a frameless `Window` (Qt.Tool, WindowStaysOnTopHint) with its own `VideoOutput`. The player's `videoOutput` moves between the viewer and the small window, so playback keeps going. Controls: play/pause, back to the viewer, close (which stops the video). Size 400 x 225, bottom right of the screen, draggable.
- **Sleep timer:** a Dock menu with 15, 30 and 60 minutes and End of track. When it runs out, music fades over 5 seconds and pauses. Shown as a small countdown; cancelled from the same menu.
- **Paused scan:** pausing saves `{roots, pending folders, found files, seen, failed}` to `scan.json` beside index.db (atomic write); closing while paused keeps it. On the next start, if `scan.json` matches the current roots, the scan line offers Resume (continue the walk from the saved stack) or Scan again (discard). Any problem with the file means a normal scan. A finished or cancelled scan deletes the file.
- **Tag reader slowness for missing files** (noted in phase 4): look at it during step 1, and fix it if it is cheap.

### 6.2 Done when
All phase 6 tests pass (`test_upgrade.py` phase 6, `inspect_ui.py`), Build.bat's selftest passes, the size grows by no more than 2 MB, and this file records the outcome.

---

## Phase 7 (0.12): Storage insight (report only)

**Goal:** show where space goes and what is duplicated, without ever deleting anything.

- **Duplicates:** group files by size, then hash the first and last 64 KB, then compute a full SHA-256 only for files that still match. One bounded worker, paused by scans and playback, results cached in a rebuildable `dup.db` keyed by fid, size and modified time. Groups are shown by wasted space, with Show in folder and Copy path for each copy.
- **Space:** size per source folder, a drill-down list of the largest folders and files, totals per section and type, and growth over time from the existing `scans` table.
- **Health:** offline sources, unreadable folders, left-out folders and files skipped as unreadable, with counts.
- **No delete, move or rename actions in this phase.** If the user later wants clean-up, that is a separate phase that follows the Agents.md rules: preview every change, use the Recycle Bin rather than permanent delete, confirm explicitly, keep an operation log, and plan undo.
- **Tests:** a fixture with exact duplicates, same-size different files and same head different tail; check that hashing work is bounded and that source bytes are unchanged.

### Steps (branch `phase-7-storage`, from main after v0.11.0)

| Step | Status | Notes |
|---|---|---|
| 1. Space report | Done | `storage.Report` over `app.files`: totals per source folder (a nested source is its own row, never counted twice; offline sources kept from the last scan), per kind and per type, the 50 largest files, and folder totals added deepest first for the drill-down. 250,000 files take about 450 ms, so the library measures on a thread and keeps the result until the index or the sources change (`storageReport`, `storageReady`, `storageFolder`). index.db's `scans` gains `bytes` in place (`store.history`), drawn as a growth line. `revealFolder` shows only folders inside a source. Storage button beside Folders; `ui/StoragePanel.qml` with Space, Duplicates and Health tabs. Tests: phase 7 (totals, roll-up, nested and drive-root sources, history with the column added to a 0.11 index, source files unchanged) and the UI test (opens, matches the index, drills in and back). |
| 2. Duplicates | Done | `dupes.py`: `DupIndex` (dup.db schema 1: fid, size, modified, quick, full; damaged files set aside) and one `Worker` thread. Files of 64 KB or more that share a size get a quick hash (size, first and last 64 KB); only quick matches get a full SHA-256 in 1 MB chunks, checking the hold between chunks. `open_shared` opens with read, write and delete sharing, so a file being hashed can still be renamed. Nothing is read until the user presses Find duplicates; after that the worker follows index changes while Luma runs, and the cache makes later visits instant. Held by the user's Pause, scans, tag reading, document reading and video. Hashes follow moves (`rekey`) and drop with removed files. The Duplicates tab lists groups by wasted space (top 200), each copy with Show in folder and Copy path. Tests: phase 7 (exact copies, same size, same start; reads counted per stage; moves, removals, Pause, damaged dup.db; sources unchanged) and the UI test (nothing before Find, one group of two copies). |
| 3. Health | Done | The walk notes the folders and files it cannot read (`app.note_problem`, at most 200 of each); a finished full scan stores them in index.db's new `problems` table (added in place), replacing the last list, so a clean scan clears it. A scan resumed after closing Luma lists only what it met after resuming. `healthReport` adds offline sources (with the items kept), left-out folders, documents text.db marks unreadable or skipped, and files that would not play since Luma started. The Health tab shows only sections with something in them; each row has Copy path, and Show in folder where the place still exists (`revealPlace`, sources only). Tests: phase 7 (a folder that refuses listing keeps its files and is reported; offline source; left-out folder; unreadable PDF; unplayable file; the cap; a clean scan clears) and the UI test (summary matches the report). |
| 4. Docs, 0.12.0, Build | Done | VERSION 0.12.0, CHANGELOG, README.txt, README.md (Storage section and gallery row, dup.db in the data table, limitations, roadmap, layout); screenshots regenerated, with Storage Space, Duplicates and Health from the demo library (copies of two lessons, a damaged PDF, a left-out folder, a video that would not play). Build.bat: packaged selftest passed; release\Luma 134 MB, 601 files (0.11: 134 MB, 600). The full test run then crashed intermittently in phase 7 when phase 6 ran first in the same process (access violations at changing places, also with only phase 7's imports added); phase 7 alone and every phase 6 check alone passed. `test_upgrade.py` now runs each phase in its own process when several are given; the cause goes to phase 8. Also: `shutdown` stops the tag reader's start timer, and the space report reads scan history on the main thread so its thread touches no database. |

### 7.0 What the code already has (read before planning, 2026-12-24)
- Every indexed file is a record `[path, section, type, size, modified, first indexed]` in `app.files`, so all of the space report comes from memory with no disk reads.
- index.db's `scans` table keeps the last 100 scans with counts but no byte totals. `store.connect` drops and recreates tables only when `user_version` changes, so a new column is added with `ALTER TABLE` and the version stays the same.
- The scan counts unreadable folders and files (`status['errors']`, the `failed` set) but keeps no paths.
- `textindex.Worker` is a held, cancellable single-thread queue with progress; the hasher copies its shape. text.db marks documents `SKIPPED` or `UNREADABLE`.
- Python's `open()` on Windows does not share delete access, so a file being hashed could not be renamed meanwhile; `dupes.open_shared` uses `CreateFileW` with all three share flags.
- `library.reveal(fid)` and `library.copy(text)` exist; folders need a new `revealFolder(path)`, limited to folders inside a source.

### 7.1 Design notes
- **Read-only, report only:** no button in the Storage panel changes, moves or deletes a file. Show in folder only selects the item in File Explorer.
- **Duplicate threshold:** files under 64 KB are not compared. They waste little space and would make most of the work.
- **Speed:** the space report for 250,000 files must take under 300 ms; it runs on a thread when the library is that large, and the panel shows the last result meanwhile. Hashing is held whenever anything the user is doing needs the disk, and wasted space is shown only for groups whose full hashes match.
- **Damage:** dup.db is rebuildable: a damaged file is set aside and started again, like text.db.

### 7.2 Done when
All phase 7 tests pass (`test_upgrade.py` phase 7, `inspect_ui.py`), source files are unchanged byte for byte after hashing, Build.bat's selftest passes, the size grows by no more than 2 MB, and this file records the outcome.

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
- **Crash found in phase 7 testing:** running phase 7's tests after phase 6's in one process crashed with access violations at changing places (Qt event processing, `sqlite3.connect`, `os.path.realpath`), even when phase 7 only added two pure-Python imports; neither phase alone crashed, and `main` (0.11) did not crash under the same probe. Test phases now run in separate processes. Find the cause: the tests make many `Library` objects per process (Luma makes one), so check what outlives `Library.shutdown` (Qt objects kept alive by signal connections, threads, ctypes handles in `watch.py` and `dupes.open_shared`), using a debug build or page heap if needed.

---

## Backlog (unscheduled, keep modular and offline)

OCR for screenshots and scanned PDFs, local semantic search, face grouping with explicit consent, similar-photo detection, movie metadata from local NFO files, backup and restore of library.json and activity.db, multiple profiles, a guided physical-organization tool (only with the full Agents.md safeguards).

## Phase 7 outcome (2026-12-24)

- Done: a Storage panel beside Folders with Space (per source folder, kind and type, the largest files, a folder drill-down, growth over the last 100 scans), Duplicates (size, then quick hash, then SHA-256, cached in dup.db, only after Find duplicates) and Health (offline sources, unreadable folders and files, unsearchable documents, files that would not play, left-out folders). Report only: no button changes, moves or deletes a file.
- Data: index.db's `scans` gains `bytes` and a `problems` table, both added in place (0.11 can still open it); new rebuildable dup.db.
- Tests: `test_upgrade.py` phase 7 (space totals and roll-up, history with the column added to a 0.11 index, duplicates with reads counted per stage, moves, removals, Pause and a damaged dup.db, health with a folder that refuses listing), `inspect_ui.py` (Space, Duplicates, Health), all earlier phases, `check.py`, lint and the packaged selftest pass.
- Size: 134 MB, 601 files; within the 2 MB budget.
- Changed from the plan: duplicates are found only after the user presses Find duplicates, then kept current while Luma runs (not started at every launch); files under 64 KB are not compared; a scan resumed after closing Luma lists only the unreadable places it met after resuming. Test phases run in separate processes (see phase 8).
- Not done, moved on: the cause of the crash seen with phases 6 and 7 in one process (phase 8).

## Phase 6 outcome (2026-12-24)

- Done: photo dates for PNG, WebP, HEIC, HEIF and AVIF (meta.db schema 3); ASS/SSA subtitle text; artist pictures; a plain reason when a file will not play, and a "Won't play" card mark; picture-in-picture (`ui/PipWindow.qml`); a music sleep timer; a paused scan saved to scan.json and resumed after closing.
- Tests: `test_upgrade.py` phase 6 (dates with hostile files and the 2 to 3 upgrade, subtitles, artist pictures, playback problems, paused scan across a simulated restart), `inspect_ui.py` (unplayable lesson, picture-in-picture on a real clip, sleep timer), all earlier phases, `check.py`, lint and the packaged selftest pass.
- Size: 134 MB, 600 files; within the 2 MB budget.
- Changed from the plan: the unplayable-file mark lasts for the session only (not saved); picture-in-picture has no resize handle (it can be dragged and returns on double-click); a paused scan waits for Resume rather than offering Resume or Scan again (Cancel then F5 scans again).
- Not done, moved on: the tag reader's slowness on missing files (not in path checks; backlog).

## Phase 5 outcome (2026-12-24)

- Done: `courses.py` (detection, order, sections, resources, next lesson, summary, topics, folder renames); meta.db schema 2 with video lengths from MP4/MOV and MKV/WebM headers; the Courses view, course page, Continue, Mark watched, rename, Not a course and Make this folder a course; Keep learning course cards; Up next in course order; speed per course; bookmarks and notes (activity schema 4, backup `activity.db.bak-3`) with the side panel, note search and Markdown export; folder label rules with Undo; topic chips.
- Tests: `test_upgrade.py` phase 5 (courses, marks, rules, topics, meta and activity upgrades), `inspect_ui.py` (Courses view, page, Continue, Mark watched, B and Shift+N, panel, topic filter, Undo), `check.py`, lint and the packaged selftest pass. CI green on steps 1 to 3 at the time of writing. One full local run timed out on phase 3's live folder rename under load; phase 3 alone passed twice.
- Size: 134 MB, 599 files; within the 2 MB budget.
- Changed from the plan: folder rules change labels but not course membership (once a folder is a course, all its videos are lessons); bookmarks are not exported, only notes; the Undo notice is a new popup beside the plain notice.
- Not done, moved on: dragging lessons to reorder (backlog); topic chips on Home (only in the Courses view).

## Phase 4 outcome (2026-12-23)

- Done: `docread.py` readers and previews for every document type; `textindex.py` with text.db, the background reader and the search thread; search inside documents with snippets and page, slide or sheet labels; `ui/PdfViewer.qml` (page jump, zoom, outline, find, remembered page) and Continue reading (activity schema 3, backup `activity.db.bak-2`); `ui/DocPreview.qml` (flow, sheet grid, slide cards); Open in app with `opener.py` checks.
- Tests: `test_upgrade.py` phase 4 (readers, previews, opener, index, search, reading places, upgrade backup), `inspect_ui.py` (PDF reader, previews, Open in app, search hits), `check.py` and the source selftest pass. CI: step 6 green; step 5's UI test once timed out waiting 4 s for document reading on a slow runner, so those waits now allow 30 s.
- Speed: name search answers in 0.1 ms on the window side; document matches arrive in 46 ms median on 5,000 documents (budget decision in 4.4: content search runs on its own thread). Reading runs at about 48 documents a second; text.db takes about 0.8 bytes per character.
- Changed from the plan: matches inside documents go under the name matches instead of their own group; the PDF reader exists only while a PDF is open (Qt keeps a loaded PDF locked); Open in app also refuses RTF embedded objects, PDF JavaScript and launch actions, and old Office files with macro storage, beyond the type list in 4.5.
- Not done, moved on: OCR for scanned PDFs (ideas list); the 12 ms per missing file seen in the tag reader during the benchmark (phase 6 polish).

## Phase 3 outcome (2026-12-23)

- Done: git repository with a baseline commit; `desktop.py` split into `classify.py`, `subtitles.py`, `views.py`, `playqueue.py`, `playlists.py`, `moves.py` and `library.py`; `test_upgrade.py` split into `phase_0()` to `phase_3()`; moves followed by live notices and by rescans; pending moves saved in index.db; playlist order, move, remove, rename and delete; the play queue restored after a restart.
- Tests: `test_upgrade.py` (phases 0 to 3), `inspect_ui.py`, `check.py` and the source `--selftest` pass. A check with rename hints turned off makes the live-rename test fail, which shows the hints are what solve identical files. `bench_query.py` is unchanged against the 0.7 baseline (views about 0.7 s; search 24 to 35 ms between runs on both, so the 30 ms target is not met yet; this predates phase 3 and is carried to phase 4).
- Build.bat (2026-12-23): packaged build and selftest passed; release\Luma is 134 MB, the same as 0.7, with 594 files.
- Not done yet: moving old ZIPs and logs into `archive/` (git ignores them, so this was not needed), and merging the branch.
- Known limits: moves between an unwatched drive and anything else are found only at the next rescan, and only when they are unambiguous. Luma 0.7 cannot open the upgraded activity.db (the 0.8 upgrade keeps `activity.db.bak-1`).

## Decisions log

- 2026-12-23: Phase 4 text index uses contentless FTS5 plus compressed page text (0.85 bytes per character measured, against 2.4 for a normal FTS5 table). FTS `optimize` is never run (9 minutes on a 181 MB index).

- 2026-12-23: The original phase plan was never written down. It was reconstructed from CHANGELOG and test_upgrade.py. The user asked for a review and proposals saved in this file so context survives between sessions.
- 2026-12-23: The user asked to plan all phases before implementing any. Durability (phase 3) was moved ahead of documents, because file ids are path hashes and every later phase stores more per-file user data.
- 2026-12-23: Playlists keep their path-based format in library.json and are rewritten on moves, so older Luma versions can still read them.
- 2026-12-23: The user approved starting phase 3, which counts as approval of the phase order.
- 2026-12-23: File ids stay path hashes. Instead of a new id scheme, moves are detected and user data is re-keyed (`Library.carry`), which keeps every existing file format and older versions working.
- 2026-12-23: Orphan cleanup after 90 days was dropped for 0.8. Activity rows carry no "last seen" time, so age could not be judged safely, and the rows are tiny.
- 2026-12-23: Playlist reordering uses buttons and keys rather than drag; drag in a GridView needs more work than it is worth now.
- 2026-12-23: Notes live in activity.db with their own FTS table, not in text.db, because notes are user data and text.db is rebuildable.
- 2026-12-23: Phase 4 started before the release pipeline was finished (the user's call: "gh not working, move to next plan"). The CI fix goes to `main` on its own branch so 0.8.0 is not mixed with phase 4.
- 2026-12-23: text.db `pages` has a `label` column ("p. 12", "Slide 4", "Sheet: Budget") so snippets need no second lookup. Each document is stored in its own transaction rather than batches of 25 pages: simpler, and fast enough with WAL (28 documents a second measured).
- 2026-12-23: PDFs are read from memory, never by path, so Luma never holds a file open while reading it.
- 2026-12-23: At the user's request, a GitHub README.md (features, screenshots, roadmap, build and release cycle) went to `main` on its own branch `docs/readme`, before step 4. Screenshots come from `scripts/screenshots.py`, which renders a generated demo library; run it with `--root "D:\Luma demo"` so viewer paths show no user name. Update README.md's feature list and roadmap at the end of each phase.
- 2026-12-23: The reader pauses when the window sets a hold flag once a second; the worker never reads Qt properties itself (not thread-safe).

## Open questions for the user

1. Settled: phase order approved by starting phase 3.
5. Settled: phase 3 merged to `main` as PR #1 by the user.
2. Done: `git init`. Still open: move old ZIPs, logs and screenshots into `archive/` (not deleted)? Git already ignores them.
3. Settled 2026-12-23: "Open with default app" built in phase 4 step 6 (the user said to implement the pending steps), with confirmation and code checks.
6. Phase 4: is 1 GB a good default budget for text.db (the searchable text of documents)?
4. Phase 8 installer: portable ZIP only, or also a per-user installer, which adds a build tool?
