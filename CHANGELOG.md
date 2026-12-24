# 0.12.0 Storage insight

- A Storage button beside Folders opens three reports. They only report: nothing in them changes, moves or deletes a file, and Show in folder only selects the item in File Explorer.
- Space: the total size, each source folder (offline ones are kept from the last scan), each kind and file type, and the 50 largest files. Open a source folder to see its subfolders and files, largest first, and go deeper or back up. A growth line shows the size over the last 100 scans; scans from before 0.12 count files only. Everything comes from the index in memory, without reading the disk, and a large library is measured on a background thread.
- Duplicates: press Find duplicates and Luma compares files of 64 KB or more that share a size, using their first and last 64 KB, then reads the matching ones in full (SHA-256) to be sure. Groups are listed by the space their extra copies take, each copy with Show in folder and Copy path. Nothing is read before you ask. Reading pauses for scans, tag and document reading and video, and Pause holds it. Hashes are kept in dup.db, so later visits are instant and only new or changed files are read; dup.db is rebuildable. Files are opened so they can still be renamed or moved while Luma reads them.
- Health: offline source folders, folders and files the last scan could not read (up to 200 of each), documents that could not be read for search, files that would not play since Luma started, and folders you left out.
- index.db gains a bytes column in its scan log and a list of unreadable places. Both are added in place, so 0.11 can still open the index.

# 0.11.0 Polish

- Picture-in-picture: press P, or the button beside the speed, and the video moves to a small window that stays on top and keeps playing while you browse. Drag it anywhere; hover for Play/Pause, Back to Luma and Close, or double-click to return. Opening another file or starting music ends or pauses it.
- When a video will not play, the viewer says why: a format or codec Luma cannot play, a damaged or incomplete file, access denied by Windows, or a missing file. It shows the file type, the container and codecs when known, and the player's own message, with Show in folder and Copy path. The card shows "Won't play" for the rest of the session.
- Photo dates are read from PNG (eXIf and Creation Time), WebP (EXIF) and HEIC, HEIF and AVIF (the Exif item), from headers only. Pictures of these types that Luma has already seen are read once more after the upgrade. meta.db moves to schema 3; it is rebuildable.
- Artist cards and pages show a picture: `artist.jpg` or `artist.png` above the artist's album folders, `folder.jpg` in a folder named after the artist, or else the first album cover. Initials remain the last resort.
- ASS and SSA subtitles beside a video are shown as plain text; styling, positions and drawings are dropped.
- Sleep timer for music, from the moon button in the music bar: 15, 30 or 60 minutes or the end of the current track. Music fades over the last 5 seconds and pauses.
- A paused scan survives closing Luma. Its progress is saved to scan.json beside the index; the next start shows "Paused since last time" and Resume continues where it stopped. Cancel, a changed folder list or a damaged file means a normal scan instead.

# 0.10.0 Courses

- Folders of lessons become courses. Luma starts from folders with learning videos and climbs through section-like folders (Module 1, Week 2, Chapter 3, 01 Basics...) to the course folder, so "Python/Module 1" and "Python/Module 2" make one course and "Study/Python" and "Study/Rust" make two. A course needs at least 3 lessons. Lessons are ordered naturally (Lesson 2 before Lesson 10); documents in the course folder are listed as its resources.
- Videos has a Courses view: one card per course with its progress, time left and next lesson. Topic chips (AI, Machine learning, Programming, Cloud, Game development, Quantum computing, Finance, NSE/BSE) come from course and folder names, with no online lookup; library.json `topics` can add keywords or topics.
- The course page lists lessons by section with progress, total and remaining time when video lengths are known, and Continue plays the next lesson: the one in progress, else the one after the last you finished. Mark a course, a section or a single video as watched or not. Rename a course, say a folder is not a course, or make any folder a course from a video's card menu. These choices are saved in library.json and follow folder renames.
- When a lesson ends, Up next follows course order across sections. Keep learning on Home shows one card per unfinished course, most recently studied first. Playback speed is remembered per course.
- Video lengths are read from MP4, MOV and MKV/WebM headers in the background, without playing them. meta.db moves to schema 2; it is rebuildable.
- Bookmarks and notes: in a video press B for a bookmark or Shift+N for a note at the current time (Ctrl+Enter saves). The Bookmarks and notes panel lists both by time; click one to jump there, and edit or delete them. They are saved in Luma, never in the video, and follow renamed or moved files.
- Search on Home and in Videos also finds your notes: the video appears with "Note 1:05" and the note's words, and opening it starts at that moment.
- Export notes on a course page writes the course's notes to a Markdown file you choose (the Save dialog starts in Documents).
- Label this folder, on any video or picture card, labels a folder and everything below it. A file you labeled yourself keeps its label, the deepest folder rule wins, and the notice offers Undo. Rules follow folder renames.
- activity.db moves to schema 4 for bookmarks and notes. The old file is copied to activity.db.bak-3 first.

# 0.9.0 Documents you can find

- Search finds the words inside documents: PDF, Word, Excel, PowerPoint, OpenDocument, RTF, EPUB and text files, plus the readable text of old .doc, .xls and .ppt files. Name matches appear at once; matches inside documents follow a moment later, below them, each showing the matching line and where it is ("p. 3", "Slide 2", "Sheet: Budget"). Accents do not matter, and the last word is matched as you type.
- Document text is read in the background into text.db, one file at a time, and pauses during scans, tag reading, video playback and when you press Pause on the progress line. Each file is read once; an edited file is read again alone, and a moved or renamed file keeps its text. text.db holds at most 1 GB by default and can be deleted at any time: it is read again.
- Readers never run anything in a file and refuse files that try to trick them: XML with DOCTYPE or entity declarations, archives that unpack beyond 20 MB, encrypted or damaged files, and anything that takes longer than 20 seconds. Files over 50 MB are skipped. A refused file is not tried again until it changes.
- PDF reader: page number box, previous and next page, zoom (buttons, Ctrl+wheel, Ctrl+= / Ctrl+- / Ctrl+0), Fit width and Fit page, an outline panel, and Find (Ctrl+F) with a match count, highlights and F3 / Shift+F3. A PDF reopens at the page where you left it, and opening one from a search result goes to the matching page. Links stay inactive.
- Continue reading on Home lists PDFs you have read part of, with how far you got.
- Word, OpenDocument text, RTF and EPUB previews show headings, paragraphs and tables. Excel, OpenDocument spreadsheets and CSV show a grid per sheet with column letters, row numbers and dates (the first 200 rows and 50 columns). PowerPoint and OpenDocument presentations show one card per slide with its notes. A search hit opens on its sheet or slide. Previews are prepared in the background, so the window never waits.
- Open in app hands a document to the app Windows uses for its type, after asking. Luma refuses files that visibly carry code: Office macros, OpenDocument scripts, embedded objects in RTF, and JavaScript or launch actions in PDFs. Only document types are offered.
- A PDF is held open only while it is shown, so it can be renamed or deleted as soon as the viewer closes.
- activity.db moves to schema 3 for reading places. The old file is copied to activity.db.bak-2 first.

# 0.8.0 Nothing gets lost

- Moving or renaming files, or whole folders, keeps their favorites, watch progress, play history, labels, playlist places, song tags and thumbnails. Live folders use the renames Windows reports, which also tells identical files apart. Rescans match a removed and an added file only when size, modified date, extension and name or folder leave exactly one candidate.
- A moved file keeps its Recently added date and is reported as moved instead of new and removed.
- Moves found by a scan are saved in index.db in the same transaction as the file changes and cleared once user data follows them, so a crash in between is recovered on the next start.
- Playlists play in the order you arrange. Move songs up or down, remove them, and rename or delete playlists. Alt+Up, Alt+Down and Delete work on the selected song. Names starting with ":" are refused because Luma uses them internally.
- The play queue, the current song and its position are saved. After a restart the song waits, paused, where you stopped. Songs that are gone or offline are skipped.
- activity.db moves to schema 2 for the saved queue. The old file is copied to activity.db.bak-1 first.
- desktop.py is split into classify.py, subtitles.py, views.py, playqueue.py, playlists.py, moves.py and library.py. test_upgrade.py runs per phase (`test_upgrade.py 3`), each in its own profile, and reports every failing phase.
- The project is now a git repository.

# 0.7 Live folders and a lighter app

- Folders on internal drives update by themselves. New, changed, renamed and deleted files appear within about two seconds, with a short notice, and the grid keeps its scroll position. Luma reads only Windows change notices (ReadDirectoryChangesW) and never opens files for this. Manage folders marks these folders Live.
- USB, external and network drives are not watched, because an open watch handle would block Safely Remove. External SSDs that report themselves as fixed disks are recognized by their bus type. Their changes still arrive with F5 or a rescan.
- Live changes update only the affected cards instead of rebuilding the whole library. A burst of changes, such as a copy in progress, is applied at least every 6 seconds. If Windows drops notices, Luma runs a full rescan instead.
- Leave out folders: in Manage folders choose Leave out a folder, or right-click a card and choose Leave this folder out. Left-out folders are skipped by scans and live updates, listed with Include again, and saved in library.json. Their files are never touched.
- Scans can be paused and resumed from the scan line. Cancel works while paused.
- Fixed a memory leak in the 2D Home art used without GPU rendering and for empty libraries: memory grew by about 15 MB a second while Home was open. The art is now drawn once and turned on the GPU, which also removes a constant CPU cost.
- The window appears before the views are built from the saved index, about 0.7 s sooner on 100,000 files.
- Thumbnails for the newest 240 pictures and 60 videos are made in the background when Luma is idle. A card that comes on screen jumps ahead of this work.
- Main.qml is split into 27 files under ui/, which makes the screens easier to change safely.

# 0.6 Photos, albums and episodes

- Pictures sorted Newest or Oldest show a timeline grouped by month, with a year scrubber on the right. Photos are dated by when they were taken (EXIF DateTimeOriginal), then by dates in names such as IMG_20230512_101500.jpg or Screenshot 2023-05-12, then by the file date. On this day uses the same dates.
- The timeline model builds rows only when they scroll into view, so large libraries stay smooth.
- Music has Songs, Albums and Artists views built from ID3 (MP3), FLAC, MP4/M4A and Ogg/Opus tags. Untagged files named "Artist - Title" are split, and the album falls back to the folder name. Album pages list tracks in disc and track order with Play and Shuffle. Search also matches artist and album.
- Embedded cover art is saved once per album to %LOCALAPPDATA%\LumaLocal\covers and shown on albums, songs, the player and Up next.
- When a video ends, the next episode or lesson in the same folder plays first (Episode 2 before Episode 10), then the next video in the list.
- Subtitle files beside a video (Movie.srt, Movie.en.srt or Movie.vtt) appear in the subtitles menu and the first one is shown automatically. Only text is read; formatting tags are removed.
- Picture viewer: slideshow (P, fullscreen, 4 seconds per photo), rotate the view (R and Shift+R; the file is not changed), a details panel with date taken, camera, pixel size and folder (I), a filmstrip of nearby photos, and a fade between photos.
- The viewer now steps through every result, not only the cards loaded in the grid.
- Photo dates and song tags are read in the background from file headers only and cached in meta.db. A progress line shows while it runs. Deleting meta.db or covers only means they are read again.
- Known cost: building views for 100,000 files takes about 0.7 s instead of 0.4 s because each file now carries more fields. This happens only when the index changes.

# 0.5 One place for everything

- Home is now a scrolling page of rows: Continue watching, Recently added, Favorites, On this day (or Recent photos), Recently played, Keep learning, Movies and Jump back in. Empty rows are hidden. A banner on top offers Resume, Shuffle music and Browse all files. Each row has See all and arrow paging; the mouse wheel scrolls the page and touchpad swipes scroll a row.
- Videos remember where you stopped. Opening one again resumes there, with a Start over button. Progress bars show on cards. Videos count as watched near the end.
- When a video ends, the next video from the same row or grid starts after an 8 second countdown, with Play now and Cancel. N skips ahead.
- Video speed from 0.5x to 2x with [ and ], and a menu for audio tracks and subtitles when a file has them.
- Favorites: the heart in the viewer, the music bar, the right-click menu or L. Favorites have their own row, a filter in every section and a playlist entry in Music.
- Music bar: shuffle (S), repeat all or one (R), previous restarts the song after 4 seconds, and an Up next list (Q) where any track can be played.
- Watch progress, play history and favorites live in %LOCALAPPDATA%\LumaLocal\activity.db. Source files are never touched.
- Sorting, search and Home rows are served from cached sorted lists: about 0.1 ms per sort and 14 ms for Home rows on 100,000 files.
- The release folder is about 45% smaller (132 MB and 565 files, from 241 MB and 2,983) by leaving out Qt parts Luma never loads. Build.bat now runs a packaged selftest (Luma.exe --selftest report.json) and fails the build if any screen, 3D view, image format or the media backend is missing.

# 0.4.4 Thumbnails and zoom

- Video cards show a frame from about 15% into each video. Picture cards load small cached thumbnails instead of decoding full images.
- Thumbnails are made only for cards on screen, newest first. Videos are processed one at a time with a 10 second limit. Pictures use two background threads.
- The cache lives in %LOCALAPPDATA%\LumaLocal\thumbs and is limited to 256 MB, removing the oldest thumbnails first. Edited files get new thumbnails. Files that cannot be read are skipped until they change. Manage folders shows cache usage and has Clear thumbnails.
- Pictures can be zoomed with the mouse wheel, a double-click or + and -, panned by dragging, and reset with 0. Zooming loads a full-resolution layer for sharp detail.
- Closing Luma stops pending thumbnail work cleanly.

# 0.4.3 Everyday comforts

- Luma remembers the current section, sort order, sidebar state, Motion switch, window size, volume, mute and EQ settings between launches in %LOCALAPPDATA%\LumaLocal\ui.ini.
- Added volume and mute controls to the music player and video viewer.
- Added keyboard shortcuts for search, browsing, opening, playback, volume, sections, fullscreen video and rescans. Press F1 or ? to list them.
- Right-click a card, or press the Menu key, to open it, play it, show it in File Explorer or copy its path. The viewer also has Show in folder.
- Cards show file sizes. The viewer shows size, modified date and path.
- Videos can play fullscreen with F, a double-click or the fullscreen button. Click a video to pause it. Left and Right seek 10 seconds.
- Hover a block in the 3D city to see its name. Click a block to open its file.
- A notice reports new, changed and removed files when a scan finishes.

# 0.4.2 Live organization

- Sorting, filtering, searching and rescans now update the grid in place. Cards slide to their new positions, new files scale in and removed files fade out.
- Added a 3D library city to Home, built with Qt Quick 3D. Each visible file is a block colored by section, with height based on file size. Blocks move to their new positions when the order changes, and hovering a card lights up its block.
- Cards lift and glow on hover. Buttons fade between states and the sidebar collapses smoothly.
- The Motion switch turns off all of these animations. The software renderer keeps the 2D wireframe art.

# 0.4.1 Persistent index

- Added a SQLite file index at %LOCALAPPDATA%\LumaLocal\index.db. The last library appears immediately at startup while a background rescan checks for changes.
- Rescans compare against the saved index and write only new, changed and removed files in one transaction. Unchanged rescans keep the existing snapshot and skip rebuilding the views.
- Each file keeps the date it was first indexed. Added a Recently added sort.
- Files on unplugged drives and unreadable folders are kept in the index and hidden until the folder is reachable again. Removing a folder from Luma still drops its entries.
- Manage folders shows the last scan time, new, changed and removed counts, and items per folder.
- A damaged index is renamed to index.db.damaged-<time> and rebuilt. An index from a newer Luma is left untouched. library.json is unchanged, so settings, playlists and labels need no migration.

# 0.4 Desktop

- Replaced repeated path lookups with a single directory walk using Windows metadata. Reuse section lists and extension filters between scans.
- Added natural name sorting, category and folder order, folder filtering and nearest-folder video classification.
- Added a Now Playing panel, embedded and folder artwork, record designs, audio meters and a five-band music EQ.
- Updated Start.bat to use release/Luma. The 0.3 build remains in dist/Luma.
- The index remains in memory. SQLite persistence and incremental updates are still pending.

# 0.3 Windows desktop preview

- Added a portable Qt Quick Material interface with an animated 3D wireframe, global search, section filters and a collapsible sidebar.
- Reused local settings and scanning. Added access checks for files under registered roots.
- Added desktop media playback, playlist controls, a persistent player during navigation and local PDF page rendering.
- Added Build.bat, a desktop smoke test and updated Windows startup instructions.
