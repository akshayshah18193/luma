# Luma

**A private, offline home for your videos, music, pictures and documents on Windows.**

Luma turns the folders you already have into one calm, searchable library. It never moves, renames,
uploads or changes your files. There is no account, no server, no telemetry and no internet connection
needed.

[![checks](https://github.com/akshayshah18193/luma/actions/workflows/checks.yml/badge.svg)](https://github.com/akshayshah18193/luma/actions/workflows/checks.yml)
[![release](https://github.com/akshayshah18193/luma/actions/workflows/release.yml/badge.svg)](https://github.com/akshayshah18193/luma/releases/latest)
[![license: MIT](https://img.shields.io/badge/license-MIT-a5ff79)](LICENSE)

**[Download the latest release](https://github.com/akshayshah18193/luma/releases/latest)** · Windows 10 and 11, 64-bit · portable, no installer

![Luma Home: continue watching, recently added and quick actions](docs/images/home.png)

<sub>All screenshots show a generated demo library (`scripts/screenshots.py`), never real files.</sub>

## Contents

- [Why Luma](#why-luma)
- [Features](#features)
- [Download and run](#download-and-run)
- [Your data and privacy](#your-data-and-privacy)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Known limitations](#known-limitations)
- [Roadmap](#roadmap)
- [Building from source](#building-from-source)
- [How changes are made and released](#how-changes-are-made-and-released)
- [License](#license)

## Why Luma

- **Read-only by design.** Luma scans and plays files where they are. Removing a folder from Luma, deleting
  a playlist or resetting a label never touches the original files.
- **Offline and private.** Everything Luma learns stays in `%LOCALAPPDATA%\LumaLocal` on your PC.
  It opens no network connections and has no telemetry.
- **Fast on large libraries.** The last index appears instantly at startup while a background scan checks
  for changes. Sorting and searching 100,000 files take milliseconds.
- **Nothing gets lost.** Move or rename files and folders, and their favorites, watch progress, playlists
  and labels follow them.

## Features

| | |
|---|---|
| ![Videos with thumbnails and watch progress](docs/images/videos.png) | ![Music albums built from song tags and cover art](docs/images/music-albums.png) |
| **Videos:** thumbnails, resume where you stopped, next episode, subtitles and speed control | **Music:** songs, albums and artists from tags, embedded covers, playlists and a 5-band EQ |
| ![Pictures timeline grouped by month](docs/images/pictures-timeline.png) | ![Photo viewer with filmstrip and details](docs/images/photo-viewer.png) |
| **Pictures:** a timeline by the date each photo was taken, with a year scrubber | **Viewer:** zoom, slideshow, rotate the view, filmstrip and photo details |
| ![Search finding words inside documents](docs/images/search-inside.png) | ![The PDF reader with find](docs/images/pdf-reader.png) |
| **Search inside documents:** the matching line and its page, slide or sheet | **PDF reader:** page jump, zoom, outline, find, and it reopens where you stopped |
| ![A spreadsheet shown as a grid with sheet tabs](docs/images/spreadsheet.png) | ![A presentation shown as slide cards with notes](docs/images/slides.png) |
| **Spreadsheets:** a grid per sheet, with dates and numbers in place | **Presentations:** one card per slide, with speaker notes |
| ![Documents grouped by type](docs/images/documents.png) | ![A Word document previewed with its headings](docs/images/document-preview.png) |
| **Documents:** PDF, Word, Excel, PowerPoint, OpenDocument, EPUB and text | **Previews:** headings, paragraphs and tables, never running anything in the file |
| ![Storage: space per source folder, kind and type](docs/images/storage-space.png) | ![Storage: groups of identical files](docs/images/storage-duplicates.png) |
| **Storage:** where your space goes, by folder, kind and type | **Duplicates:** identical files grouped by the space their copies take |

### Home

- Rows built from your own files and activity: **Continue watching**, **Recently added**, **Favorites**,
  **On this day**, **Recently played**, **Keep learning**, **Movies** and **Jump back in**. Empty rows hide
  themselves.
- One search box for the whole library, by path, title, artist and album. Press `/` to start typing.
- A 3D "library city" with one block per file, colored by section and sized by file size (2D art without
  a GPU; turn animations off with the Motion switch).

### Videos

- Thumbnails from about 15% into each video, made only for cards on screen and cached.
- Resume where you stopped, with Start over; progress bars on cards.
- When a video ends, the next episode or lesson in the same folder plays after a countdown you can cancel.
- Speed from 0.5x to 2x, audio track choice, embedded subtitles and `.srt`, `.vtt`, `.ass` or `.ssa` files beside
  the video.
- **Picture-in-picture** (`P`): the video moves to a small always-on-top window and keeps playing while you browse.
- A video that will not play says why (format or codec, damaged file, access, missing), with its codecs when known,
  and its card shows "Won't play".
- Automatic categories (Movies, Knowledge & Learning, Unsorted) from folder and file names, which you can
  change per file, or for a whole folder with **Label this folder** (your per-file labels still win, and
  the notice offers Undo).

### Courses

| | |
|---|---|
| ![Courses view with progress and the next lesson](docs/images/courses.png) | ![A course page with sections, progress and Continue](docs/images/course-page.png) |
| ![Bookmarks and notes beside a lesson](docs/images/notes.png) | |

- Folders of lessons become **courses**: "Python/Module 1" and "Python/Module 2" make one course, and
  "Study/Python" and "Study/Rust" make two. Lessons are in natural order, and documents in the course folder
  are its resources.
- A **Courses** view with progress, time left and the next lesson, filtered by topic chips (AI, Machine
  learning, Programming, Cloud, Finance, NSE/BSE and more) taken from course and folder names.
- A **course page** with sections, **Continue**, and Mark watched for a course, a section or one video.
  Rename a course, say a folder is not a course, or make any folder one.
- **Bookmarks and notes** at any moment of a lesson (`B`, `Shift+N`), listed beside the video. Search finds
  your notes and opens the lesson at the note; **Export notes** writes a course's notes to Markdown.
- Up next follows course order, Keep learning on Home shows your unfinished courses, and playback speed is
  remembered per course.

### Music

- Songs, Albums and Artists views from ID3, FLAC, MP4/M4A and Ogg/Opus tags. Untagged files named
  "Artist - Title" are split, and albums fall back to folder names.
- Embedded cover art, saved once per album; `cover.jpg` and `folder.jpg` are used too. Artists show
  `artist.jpg`, a `folder.jpg` named after them, or an album cover.
- Shuffle, repeat, Up next, and a saved play queue: after a restart, the last song waits where you stopped.
- Playlists in the order you arrange, with rename and delete.
- A 5-band equalizer with a live meter and Flat, Bass and Voice presets.
- A sleep timer: 15, 30 or 60 minutes or the end of the track, with a gentle fade.

### Pictures

- A month-by-month timeline. Dates come from the camera's EXIF date (JPEG, TIFF, PNG, WebP, HEIC, HEIF and
  AVIF), then dates in file names such as `IMG_20230512_101500.jpg`, then the file date.
- Zoom with the wheel or a double-click, pan by dragging, a slideshow, rotate the view without changing the
  file, and a details panel with camera and size.

### Documents

- **Search inside documents.** Luma reads the text of PDF, Word, Excel, PowerPoint, OpenDocument, RTF, EPUB
  and text files (and the readable text of old .doc, .xls and .ppt files) in the background. Search then
  finds words inside them, shows the matching line and says where it is: "p. 3", "Slide 2", "Sheet: Budget".
  Accents don't matter, and words match as you type.
- **PDF reader.** Page number box, zoom and fit, an outline panel, and find with highlights (`Ctrl+F`, `F3`).
  A PDF reopens at the page where you stopped, and Home has a **Continue reading** row.
- **Real previews.** Headings, paragraphs and tables for Word, OpenDocument, RTF and EPUB; a grid per sheet
  for Excel, OpenDocument spreadsheets and CSV; one card per slide, with notes, for presentations.
- **Open in app**, when you want the real thing: Luma asks first and refuses files with macros, scripts,
  embedded objects or PDF JavaScript.
- Nothing in a document is ever run. Damaged, encrypted, oversized or booby-trapped files are skipped.

### Folders that look after themselves

- **Live folders:** on internal drives, new, changed, renamed and deleted files appear within about two
  seconds, without a rescan. Luma only listens for Windows change notices and never opens files to do it.
- **Removable drives** (USB, external, network) are not watched, so they can still be safely removed.
  Files on an unplugged drive stay in the library and come back when it is reconnected.
- **Leave out** a subfolder, such as backups, without removing its parent.
- **Pause and resume** a long scan.
- **Moves and renames** keep favorites, progress, history, labels, playlist places, tags and thumbnails.

### Storage

Report only: nothing here changes, moves or deletes a file.

- **Space:** the size of each source folder, kind and file type, the largest files, and a growth line over
  the last 100 scans. Open any folder to see its largest subfolders and files.
- **Duplicates:** files of 64 KB or more that share a size are compared by their first and last 64 KB, and
  only the matching ones are read in full (SHA-256). Nothing is read until you press Find duplicates; it
  waits while Luma is busy, and Pause holds it. Results are cached, so later visits are instant.
- **Health:** offline sources, folders and files a scan could not read, documents that could not be read
  for search, files that would not play, and folders you left out.

![Storage health: what Luma could not reach or read](docs/images/storage-health.png)

![Luma in a narrow window](docs/images/compact.png)

## Download and run

1. Download `Luma-<version>-Windows-x64.zip` from the
   [latest release](https://github.com/akshayshah18193/luma/releases/latest).
2. Optional but recommended: check it against `SHA256SUMS.txt` from the same release.

   ```powershell
   Get-FileHash .\Luma-0.12.0-Windows-x64.zip -Algorithm SHA256
   ```

   or, in Git Bash, WSL, Linux or macOS: `sha256sum -c SHA256SUMS.txt`.
3. Extract the whole ZIP and double-click `Luma\Luma.exe`. Keep the `_internal` folder beside it.
4. Choose **Add folder** and start with a small folder you trust.

The build is not code-signed yet, so Windows SmartScreen may warn you the first time. Choose
**More info**, then **Run anyway**, only if the checksum matched.

No Python, browser or internet connection is needed. Only one Luma window runs per Windows user.

## Your data and privacy

Luma keeps everything it knows in `%LOCALAPPDATA%\LumaLocal`. Your media folders are only read.

| File | Holds | If deleted |
|---|---|---|
| `library.json` | Your folders, left-out folders, playlists, manual labels, folder rules and course choices | Luma starts empty; your files are untouched |
| `index.db` | The file index, the scan log and the places the last scan could not read | Rebuilt by the next scan |
| `activity.db` | Favorites, watch progress, play history, the saved queue, PDF reading places, bookmarks and notes | Those reset; your files are untouched |
| `text.db` | The searchable text of your documents, at most 1 GB | Documents are read again in the background |
| `dup.db` | Duplicate-finding hashes, only after you use Find duplicates | Files are read again the next time you look |
| `meta.db`, `covers\` | Photo dates, song tags and album covers | Read again in the background |
| `thumbs\` | Thumbnails, up to 256 MB (Clear thumbnails in Manage folders) | Made again when needed |
| `scan.json` | Only while a scan is paused: where it stopped | The next scan starts from the beginning |
| `ui.ini` | Window size, section, sort, volume and EQ | Defaults return |

- Damaged databases are set aside as `*.damaged-<time>` and rebuilt rather than overwritten.
- Before an upgrade changes `activity.db`, Luma saves a copy (`activity.db.bak-1` for 0.8, `activity.db.bak-2`
  for 0.9, `activity.db.bak-3` for 0.10).
- Show in folder only selects a file in File Explorer. Luma opens a file in another program only when you
  choose Open in app on a document and confirm.
- Cloud placeholders (for example OneDrive "online only" files) may make Windows download them when they
  are read. Use locally stored files for fully offline use.

## Keyboard shortcuts

Press `F1` or `?` in Luma for the full list.

| Keys | Action |
|---|---|
| `/` | Search |
| `F5` | Rescan folders |
| `Enter`, Menu key | Open, or show the card menu |
| `L` | Favorite |
| `Space` or `K`, `Left` and `Right` | Play or pause, seek 10 seconds |
| `F` | Fullscreen video |
| `P` | Picture-in-picture (video) or slideshow (pictures) |
| `[` and `]` | Video speed |
| `N` | Next episode or lesson |
| `B`, `Shift+N` | Bookmark, or a note at the current time (`Ctrl+Enter` saves) |
| `P`, `R`, `I` | Slideshow, rotate view, details (pictures) |
| `S`, `R`, `Q` | Shuffle, repeat, Up next (music) |
| `Alt+Up`, `Alt+Down`, `Delete` | Arrange a playlist |
| `Ctrl+F`, `F3`, `Shift+F3` | Find in a PDF, next and previous match |
| `Ctrl+wheel`, `Ctrl+=`, `Ctrl+-`, `Ctrl+0` | Zoom a PDF |
| `PgUp`, `PgDn`, `Home`, `End` | Move through a PDF |

## Known limitations

- Some video codecs and password-protected PDFs cannot be previewed. Old .doc, .xls and .ppt files show
  rough text only.
- Office previews show structure, not formatting: no fonts, images, charts or formula evaluation
  (spreadsheets show their saved values). Sheets show their first 200 rows and 50 columns.
- Scanned PDFs and photos of text have no text to search yet.
- RAW photos other than DNG use dates from names or the file.
- ASS/SSA subtitles show their text only, without styling or positions.
- Picture-in-picture shows one video at a time and is not offered for a video that failed to play.
- Duplicates ignore files under 64 KB. Storage reports only; there is no clean-up yet.
- The build is unsigned and portable (no installer yet).

## Roadmap

The full plan, with goals, tests and decisions for each phase, is in [PLAN.md](PLAN.md). Past releases are
in [CHANGELOG.md](CHANGELOG.md); 0.9 brought search inside documents, the PDF reader and real previews, and
0.10 brought courses, bookmarks and notes, 0.11 brought picture-in-picture, more photo dates, artist pictures and
a sleep timer, and 0.12 brought the Storage reports: space, duplicates and health.

| Release | Theme | What it brings |
|---|---|---|
| 1.0 | **Stable** | Tested on 250,000 files, crash and upgrade recovery tests, accessibility with Narrator and keyboard only, a diagnostics page, an optional installer and a signed build. |

Ideas for later, always offline and opt-in: text recognition (OCR) for screenshots and scanned PDFs, local
semantic search, face grouping with explicit consent, similar-photo detection, movie details from local
`.nfo` files, backup and restore of your Luma data, and multiple profiles.

## Building from source

Requirements: Windows 10 or 11 x64, Python 3.12, and for the equalizer DLL the MSVC Build Tools (x64).

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\CompileEQ.bat                           # builds luma_eq.dll from equalizer.c
.venv\Scripts\python.exe desktop.py      # run from source
.\Build.bat                              # PyInstaller build, packaged selftest, ZIP in release\
```

### Tests

All tests use temporary profiles and generated files; they never read your own Luma data.

```powershell
.venv\Scripts\python.exe scripts\lint.py       # pyflakes
.venv\Scripts\python.exe check.py              # legacy API
.venv\Scripts\python.exe test_upgrade.py       # all phases; or e.g. test_upgrade.py 3
.venv\Scripts\python.exe inspect_ui.py         # the whole window, offscreen
.venv\Scripts\python.exe bench_query.py        # views and search on 100,000 records
```

Install `ffmpeg` on PATH to include the video checks. `scripts\screenshots.py --root "D:\Luma demo"`
regenerates the images in `docs/images`.
`bench_text.py` measures document reading and search on 5,000 generated documents.

### Project layout

| Path | What it is |
|---|---|
| `desktop.py` | Entry point and `--selftest` |
| `library.py` | The object the window talks to: scanning, live folders, moves, thumbnails, user changes |
| `views.py`, `playqueue.py`, `playlists.py` | Sorting, search and Home rows; the play queue; playlists |
| `app.py`, `store.py`, `watch.py`, `moves.py` | Scanner, file index, Windows change notices, move detection |
| `activity.py`, `meta.py`, `thumbs.py` | Favorites, progress, reading places, bookmarks and notes; tags, photo dates and video lengths; thumbnails |
| `courses.py` | Course detection, lesson order, progress, topics and folder renames for course choices |
| `storage.py`, `dupes.py` | The space report; duplicate finding and dup.db (report only) |
| `docread.py`, `textindex.py`, `opener.py` | Document text and previews; the text index and its reader; Open in app checks |
| `classify.py`, `subtitles.py`, `sound.py`, `equalizer.c` | Categories, subtitle files, the equalizer |
| `Main.qml`, `ui/`, `City.qml`, `Orbit.qml` | The Qt Quick interface (`ui/PdfViewer.qml`, `ui/DocPreview.qml` for documents, `ui/MarksPanel.qml` for bookmarks and notes, `ui/StoragePanel.qml` for Storage) |
| `docfixtures.py`, `bench_text.py` | Generated test documents; the document search benchmark |
| `scripts/` | Lint, packaging, release notes, version and size checks, screenshots |
| `.github/workflows/` | Checks on every pull request and the release pipeline |

## How changes are made and released

- `main` only changes through pull requests. Work happens on short-lived branches such as `phase-4-…`,
  `feat/…`, `fix/…` and `docs/…`.
- Every pull request runs **lint**, **tests** and a full **Windows build with the packaged selftest**. The
  build is attached to the pull request so it can be tried before merging.
- When a merge to `main` changes the version in `VERSION`, the pipeline tests the merged code again and
  publishes a GitHub release with the app ZIP, a source ZIP and `SHA256SUMS.txt`. If any step fails, nothing
  is published.

Details are in [RELEASE_PLAN.md](RELEASE_PLAN.md).

## License

[MIT](LICENSE). Luma is built with [Qt for Python (PySide6)](https://doc.qt.io/qtforpython/), which is
licensed under the LGPL; the release ZIP ships its libraries unmodified.
