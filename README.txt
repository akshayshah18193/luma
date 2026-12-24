Luma Desktop 0.12.0  |  Windows x64

Extract the whole Windows ZIP and double-click Luma.exe. Keep _internal
beside it. In the development folder, double-click Start.bat. Close any
old browser edition first. Only one desktop instance runs per profile.
No browser, server, Python installation or internet connection is needed
for the packaged app. Close its window to exit.

Choose Add folder on Home or use Folders to enter a path. Start with a
small trusted local folder. Folders are scanned recursively on startup
and rescan. The last saved index appears immediately while the scan
runs. Cancel keeps the previous index. Removing a folder leaves the
originals in place. Files on an unplugged drive stay in the index and
reappear when it is reconnected. Manage folders shows each folder's
item count and the results of the last scan.
Folders on internal drives are marked Live: new, changed, renamed and
deleted files appear within a few seconds without a rescan. Luma only
listens for change notices and never opens files to do this. USB,
external and network drives are not watched, so they can still be
safely removed; press F5 to pick up their changes. Pause holds a running
scan and Resume continues it where it stopped. Leave out a folder in
Manage folders, or with Leave this folder out on a card, to keep a
subfolder such as backups out of Luma; Include again brings it back.
Left-out folders are listed in library.json and their files are untouched.
Cloud placeholders may trigger downloads by Windows. Use locally stored
files for fully offline browsing. Large scans can take time and memory.

Press F1 or ? to list keyboard shortcuts. Right-click a card, or press
the Menu key, to open it, show it in File Explorer or copy its path.
Show in File Explorer only selects the file and never opens it.
Click a block in the 3D city to open its file. Press F or double-click
a video for fullscreen. Luma remembers the section, sort, window size,
volume and EQ settings in ui.ini beside library.json.

Home shows rows built from your own files and activity: Continue
watching, Recently added, Favorites, On this day, Recently played,
Keep learning, Movies and Jump back in. Empty rows are hidden. See all
opens the full grid for a row; Browse all files shows everything.
Videos resume where you stopped, with Start over. When a video ends,
the next one from the same row or grid starts after a countdown that
you can cancel. [ and ] change speed. Audio track and subtitle choices
appear when a file has them. Press L or use a heart to add a favorite.
In the music bar, S shuffles, R cycles repeat and Q shows Up next.
Watch progress, play history and favorites are kept in activity.db
beside library.json. Deleting it resets them and touches no files.
Press P in a video for picture-in-picture: a small window that stays on
top and keeps playing while you browse. A video that will not play
says why, and its card shows Won't play. The moon button in the music
bar is a sleep timer (15, 30, 60 minutes or end of track).

Pictures sorted Newest or Oldest appear as a timeline grouped by month.
Click a year on the right to jump to it. Dates come from the camera's
EXIF date, then dates in file names, then the file's modified date. In
the picture viewer, P starts a slideshow, R rotates the view without
changing the file, I shows details and the filmstrip jumps to nearby
photos. Music can be browsed by Songs, Albums or Artists using the tags
inside the files. Embedded covers are saved once per album in covers.
Videos continue with the next episode in the same folder. Subtitle
files beside a video, such as Movie.srt or Movie.en.vtt, are listed in
the subtitles menu. Photo dates and song tags are read in the
background and cached in meta.db; neither file is needed to keep data.

Typing on Home searches all four sections by path, title, artist and album. Press / to search. Use the
format and sort controls or collection chips to narrow the results.
Search also finds the words inside documents (PDF, Word, Excel,
PowerPoint, OpenDocument, RTF, EPUB, text, and rough text from old .doc,
.xls and .ppt files). Those matches arrive a moment after the name
matches, below them, with the matching line and its page, slide or
sheet. Document text is read in the background into text.db, beside
library.json, at most 1 GB. Reading pauses during scans, tag reading and
video, and Pause on its progress line holds it. Deleting text.db only
means documents are read again. Files that are damaged, encrypted, over
50 MB, too slow to read or built to trick a reader are skipped until
they change. Nothing in a document is ever run.
Dates indicate modification time. Recently added sorts by the date
Luma first indexed each file. Change a video or picture category
in the viewer and choose Automatic to reset it. Use left and right
arrows for pictures. Scroll, double-click or press + and - to zoom a
picture, drag to pan and press 0 to fit. Cards move to their new places when you sort,
filter or search. On Home, the 3D city shows one block per visible
file, colored by section and sized by file size. Hover a card to light
up its block. Use the Motion switch in the expanded sidebar to disable
animations and effects. Without GPU rendering, Home shows 2D art.

Choose All folders to filter by a file's immediate parent directory.
Folder + name sorts by the full directory path, then natural filename.
Category groups items by their labels. Name sorts compare digit runs as
numbers, so Lesson 2 precedes Lesson 10. These are virtual views only.
The nearest recognized folder guides video classification, then the
filename. Manual labels take priority. Unclear videos stay in Unsorted.

Open a track to play it or edit playlists. Play all and Shuffle use the
filtered results. Audio continues across sections and pauses for video.
A playlist plays in the order you arrange: hover a song and use the up,
down and remove buttons, or press Alt+Up, Alt+Down and Delete. Rename
and Delete sit beside the playlist menu. Deleting a playlist or removing
a song from it never touches the song files. The play queue is saved:
after a restart the last song waits, paused, where you stopped.
The music player uses embedded cover art when Qt exposes it, then local
cover.jpg, cover.jpeg, folder.jpg, front.jpg, cover.png or folder.png in
the same directory, then a colored record design. Open EQ in the bottom
player for five adjustable bands, a live meter and Flat, Bass and Voice
presets. EQ controls apply to music only. Keep gain modest
to avoid clipping. EQ requires a compatible 48 kHz stereo float output.
Standard playback is used where that output is unavailable.
Settings remain in %LOCALAPPDATA%\LumaLocal\library.json. Source paths,
playlists and manual labels carry over from v0.2. The file index is saved
in index.db in the same folder. It holds only data that a rescan can
rebuild. A damaged index is renamed to index.db.damaged-<time> and rebuilt.

Moving or renaming files keeps their favorites, watch progress, play
history, labels, playlist places, song tags and thumbnails. In Live
folders this happens within seconds; elsewhere at the next rescan. Luma
recognizes a moved file by its size, date and name or folder, and never
guesses: if two identical files move at once outside a Live folder, both
start fresh. Moves found by a scan are kept in index.db until applied,
so closing Luma at the wrong moment loses nothing.
Upgrading to 0.8 copies activity.db to activity.db.bak-1 first. Luma 0.7
cannot read the upgraded activity.db; restore the backup to go back.
Upgrading to 0.9 copies it to activity.db.bak-2 first, for the same
reason: 0.8 cannot read the new reading places. Upgrading to 0.10
copies it to activity.db.bak-3 first; 0.9 cannot read bookmarks and notes.

Folders of lessons become courses. Videos > Courses shows one card per
course with progress, time left and the next lesson; topic chips filter
them. A course page lists lessons by section, Continue plays the next
lesson, and Mark watched works on a course, a section or one video. The
card menu can make any folder a course; the course menu renames it,
says it is not a course, or exports its notes. Up next follows course
order, and playback speed is remembered per course. In a video, B adds
a bookmark and Shift+N a note at the current time (Ctrl+Enter saves);
the Bookmarks and notes panel jumps to them. Search also finds your
notes and opens the video at the note. Export notes writes Markdown to
a file you choose. Label this folder on a card labels a whole folder;
your own per-file labels still win, and the notice offers Undo.

PDFs open in Luma's reader: type a page number, zoom with the buttons,
Ctrl+wheel or Ctrl+= / Ctrl+- / Ctrl+0, fit the width or the page, jump
through the outline, and press Ctrl+F to find text (F3 and Shift+F3 step
through matches). A PDF reopens where you left it, and Continue reading
on Home lists PDFs read part-way. Word, OpenDocument, RTF and EPUB files
show headings, paragraphs and tables; spreadsheets and CSV show a grid
per sheet; presentations show one card per slide with notes. Open in
app hands a document to the app Windows uses for its type after asking;
files with macros, scripts, embedded objects or PDF JavaScript are
refused. A PDF is held open only while it is shown.

Storage, beside Folders, reports where space goes, what is duplicated
and what Luma could not read. Space shows each source folder, kind and
type, the largest files and growth over time, and opens any folder to
its largest subfolders and files. Find duplicates compares files of 64
KB or more that share a size, then reads matching ones in full to be
sure; it waits while Luma is busy and Pause holds it. Its hashes are
kept in dup.db, which can be deleted. Health lists offline sources,
folders and files a scan could not read, documents that could not be
read for search, files that would not play and left-out folders. These
pages never change, move or delete a file.

Limitations
Some codecs and password-protected PDFs cannot be previewed. Old .doc,
.xls and .ppt files show rough text only. PDF links stay inactive.
Office previews show structure, not formatting: no fonts, colors,
images, charts or formula evaluation (spreadsheets show saved values).
Previews show the first 200 rows and 50 columns of a sheet. Scanned
PDFs have no text to search until text recognition arrives. Subtitles can be
embedded or .srt, .vtt, .ass or .ssa files beside the video; ASS/SSA
styling is not shown, only the text. Photo dates are read from JPEG,
TIFF, PNG, WebP, HEIC, HEIF and AVIF; RAW files other than DNG use name
or file dates. Song tags cover MP3, FLAC, M4A, AAC and Ogg/Opus; WAV and
WMA use names and folders. Artist pictures come from artist.jpg, a
folder.jpg named after the artist, or an album cover. Thumbnails are stored in %LOCALAPPDATA%\LumaLocal\thumbs,
up to 256 MB. Use Clear thumbnails in Manage folders to remove them.
Videos and pictures that Qt cannot decode keep icon cards.
Every rescan still reads all folder listings. A paused scan is saved
to scan.json; after closing Luma it waits, paused, for Resume. If Windows reports
too many changes at once, Luma runs a full rescan instead. Thumbnails
for the newest 240 pictures and 60 videos are made in the background
when Luma is idle (no scan, tag reading or open viewer).
Duplicates ignore files under 64 KB. A file renamed and moved at once
outside a Live folder is read again by Find duplicates.
This is an unsigned portable build.

Source build from the project folder (Windows x64, Python 3.12)
  py -3.12 -m venv .venv
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  .venv\Scripts\python.exe desktop.py
  Build.bat
The included x64 luma_eq.dll is built from equalizer.c. Run CompileEQ.bat
from an x64 MSVC developer prompt to rebuild it. Build.bat uses desktop.spec.
Building requires downloaded dependencies. Output is release\Luma.
desktop.spec leaves out Qt modules Luma never loads. Build.bat then runs
Luma.exe --selftest on a throwaway profile and fails if any screen, the
3D view, an image format or the media backend is missing.
Start.bat prefers this build. Run desktop.py directly to test source edits.
The desktop frontend uses Qt Quick Material with PySide6 and Qt Multimedia.
The old index.html and HTTP handler are retained for reference and the
legacy test only. Neither launcher starts an HTTP listener.

Developer verification with disposable fixtures
  py -3.12 check.py
  .venv\Scripts\python.exe inspect_ui.py
  .venv\Scripts\python.exe test_upgrade.py
  py -3.12 bench_scan.py
  .venv\Scripts\python.exe bench_query.py
The first test exercises the legacy loopback API. The second renders the
desktop interface offscreen and exercises the scanner, media and PDF.
The third also covers index persistence, incremental rescans, offline
drives, damaged index recovery, exclusions, scan pause, live folder
watching (it writes into a temporary folder and waits for the notices),
idle thumbnails, moved and renamed files, playlists and the saved queue,
and the document readers, previews, text index, search inside documents,
Open in app checks and reading places, with generated documents.
It runs in phases, each in its own temporary profile; pass numbers to run
some of them, such as test_upgrade.py 3.
Install ffmpeg on PATH to include the synthetic video seek test.

The EQ tests use generated PCM. The UI test requires a 48 kHz stereo
output. The benchmark reports the median of five warm directory scans
excluding fixture creation, classification views and rendering.
Rescans enumerate file metadata again to catch edits. Windows reparse
points, including some cloud placeholders, are skipped.
