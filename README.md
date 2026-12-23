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
| ![Documents grouped by type](docs/images/documents.png) | ![A Word document previewed inside Luma](docs/images/document-preview.png) |
| **Documents:** PDF, Word, Excel, PowerPoint and text, grouped by type | **Previews:** PDFs rendered locally; Office and text files shown as plain text |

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
- Speed from 0.5x to 2x, audio track choice, embedded subtitles and `.srt`/`.vtt` files beside the video.
- Automatic categories (Movies, Knowledge & Learning, Unsorted) from folder and file names, which you can
  change per file.

### Music

- Songs, Albums and Artists views from ID3, FLAC, MP4/M4A and Ogg/Opus tags. Untagged files named
  "Artist - Title" are split, and albums fall back to folder names.
- Embedded cover art, saved once per album; `cover.jpg` and `folder.jpg` are used too.
- Shuffle, repeat, Up next, and a saved play queue: after a restart, the last song waits where you stopped.
- Playlists in the order you arrange, with rename and delete.
- A 5-band equalizer with a live meter and Flat, Bass and Voice presets.

### Pictures

- A month-by-month timeline. Dates come from the camera's EXIF date, then dates in file names such as
  `IMG_20230512_101500.jpg`, then the file date.
- Zoom with the wheel or a double-click, pan by dragging, a slideshow, rotate the view without changing the
  file, and a details panel with camera and size.

### Documents

- PDFs rendered locally with links switched off. Word, Excel and PowerPoint files show their text, without
  macros, formulas or embedded content ever being run.
- Filters for PDF, Word, Spreadsheets, Presentations and text.

### Folders that look after themselves

- **Live folders:** on internal drives, new, changed, renamed and deleted files appear within about two
  seconds, without a rescan. Luma only listens for Windows change notices and never opens files to do it.
- **Removable drives** (USB, external, network) are not watched, so they can still be safely removed.
  Files on an unplugged drive stay in the library and come back when it is reconnected.
- **Leave out** a subfolder, such as backups, without removing its parent.
- **Pause and resume** a long scan.
- **Moves and renames** keep favorites, progress, history, labels, playlist places, tags and thumbnails.

![Luma in a narrow window](docs/images/compact.png)

## Download and run

1. Download `Luma-<version>-Windows-x64.zip` from the
   [latest release](https://github.com/akshayshah18193/luma/releases/latest).
2. Optional but recommended: check it against `SHA256SUMS.txt` from the same release.

   ```powershell
   Get-FileHash .\Luma-0.8.0-Windows-x64.zip -Algorithm SHA256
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
| `library.json` | Your folders, left-out folders, playlists and manual labels | Luma starts empty; your files are untouched |
| `index.db` | The file index | Rebuilt by the next scan |
| `activity.db` | Favorites, watch progress, play history and the saved queue | Those reset; your files are untouched |
| `meta.db`, `covers\` | Photo dates, song tags and album covers | Read again in the background |
| `thumbs\` | Thumbnails, up to 256 MB (Clear thumbnails in Manage folders) | Made again when needed |
| `ui.ini` | Window size, section, sort, volume and EQ | Defaults return |

- Damaged databases are set aside as `*.damaged-<time>` and rebuilt rather than overwritten.
- Before an upgrade changes `activity.db`, Luma saves a copy (`activity.db.bak-1` for 0.8).
- Show in folder only selects a file in File Explorer; Luma never opens files with other programs.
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
| `[` and `]` | Video speed |
| `N` | Next episode |
| `P`, `R`, `I` | Slideshow, rotate view, details (pictures) |
| `S`, `R`, `Q` | Shuffle, repeat, Up next (music) |
| `Alt+Up`, `Alt+Down`, `Delete` | Arrange a playlist |

## Known limitations

- Some video codecs, password-protected PDFs and old binary Office formats cannot be previewed. Use
  Copy path to open them in a program you trust.
- Office previews are plain text: no formatting, macros or formula evaluation.
- Photo dates are read from JPEG and TIFF EXIF. HEIC, PNG and RAW files use dates from names or the file.
- ASS/SSA subtitle styling is not supported. Artist pages show initials, not photos.
- A paused scan does not survive closing Luma; the next launch scans again.
- The build is unsigned and portable (no installer yet).

## Roadmap

The full plan, with goals, tests and decisions for each phase, is in [PLAN.md](PLAN.md). Past releases are
in [CHANGELOG.md](CHANGELOG.md).

| Release | Theme | What it brings |
|---|---|---|
| 0.9 | **Documents you can find** (in progress) | Search the words inside PDF, Word, Excel, PowerPoint, OpenDocument, RTF, EPUB and text files, with the matching line and page shown on the card. A PDF viewer with page jump, zoom, outline and find that reopens where you stopped. Spreadsheet grids and slide cards instead of plain text. A Continue reading row. |
| 0.10 | **Courses** | Lesson folders become courses with progress, a Next lesson button across modules, bookmarks and timestamped notes you can search and export to Markdown. Label a whole folder at once. |
| 0.11 | **Polish** | Picture-in-picture video, clear messages for files that will not play, photo dates for HEIC, PNG and WebP, artist pictures, ASS/SSA subtitle text, scans that resume after closing, and a music sleep timer. |
| 0.12 | **Storage insight** | Duplicate files, where your space goes, and folder health. Report only: nothing is ever deleted. |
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

### Project layout

| Path | What it is |
|---|---|
| `desktop.py` | Entry point and `--selftest` |
| `library.py` | The object the window talks to: scanning, live folders, moves, thumbnails, user changes |
| `views.py`, `playqueue.py`, `playlists.py` | Sorting, search and Home rows; the play queue; playlists |
| `app.py`, `store.py`, `watch.py`, `moves.py` | Scanner, file index, Windows change notices, move detection |
| `activity.py`, `meta.py`, `thumbs.py` | Favorites and progress; tags and photo dates; thumbnails |
| `classify.py`, `subtitles.py`, `sound.py`, `equalizer.c` | Categories, subtitle files, the equalizer |
| `Main.qml`, `ui/`, `City.qml`, `Orbit.qml` | The Qt Quick interface |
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
