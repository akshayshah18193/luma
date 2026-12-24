import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtQuick.Dialogs
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects
import QtCore
import "ui"

ApplicationWindow {
    id: win
    visible: true
    width: 1240; height: 810
    minimumWidth: 660; minimumHeight: 560
    title: "Luma  ·  Personal library"
    color: "#080b10"
    Material.theme: Material.Dark
    Material.accent: mint
    Material.background: "#181d27"
    font.family: "Segoe UI"
    font.pixelSize: 14
    readonly property color mint: "#a5ff79"
    readonly property color muted: "#a3acbd"
    readonly property var names: ["Home","Videos","Music","Pictures","Documents"]
    readonly property var glyphs: ["\uE80F","\uE714","\uE8D6","\uEB9F","\uE8A5"]
    readonly property var tones: ["#a5ff79","#b39aff","#a5ff79","#66dfef","#ffc486"]
    property int page: 0
    property bool compact: width < 990 || collapsed
    property bool collapsed: false
    property bool motion: true
    property var info: ({roots:[], exclude:[], playlists:[], sections:{}, counts:{}})
    property var result: ({rows:[], total:0, extensions:[]})
    property var scan: ({busy:true,count:0})
    property var searches: ({})
    property string filter: ""
    property string ext: ""
    property string playlist: ""
    property int limit: 60
    property int current: -1
    property var file: ({})
    property url fileUrl
    property int songIndex: 0
    property var song: ({})
    property string hot: ""
    property real volume: 0.8
    property bool silent: false
    readonly property real effectiveVolume: silent ? 0 : volume * volume
    readonly property real musicVolume: effectiveVolume * sleepFade      // the sleep timer fades music only
    onMusicVolumeChanged: library.setVolume(musicVolume)
    // Sleep timer for music: after some minutes, or at the end of the current track, music fades and pauses.
    property real sleepUntil: 0          // Date.now() ms, 0 when off
    property bool sleepAtEnd: false
    property real sleepFade: 1
    property int sleepLeft: 0
    function setSleep(minutes) {
        sleepAtEnd = minutes < 0
        sleepUntil = minutes > 0 ? Date.now() + minutes * 60000 : 0
        sleepFade = 1
        sleepTick()
        notice(minutes > 0 ? "Music pauses in " + durationText(minutes * 60000) + "."
               : minutes < 0 ? "Music pauses at the end of this track." : "Sleep timer off.")
    }
    function sleepTick() {
        if (!sleepUntil) { sleepLeft = 0; return }
        let left = sleepUntil - Date.now()
        sleepLeft = Math.max(0, left)
        sleepFade = left < 5000 ? Math.max(0, left / 5000) : 1
        if (left <= 0) sleepDone()
    }
    function sleepDone() {
        audio.pause()
        sleepUntil = 0; sleepAtEnd = false; sleepLeft = 0; sleepFade = 1
        notice("Sleep timer: music paused.")
    }
    Timer { id: sleepTimer; interval: sleepLeft > 0 && sleepLeft < 6000 ? 200 : 1000; repeat: true; running: sleepUntil > 0; onTriggered: sleepTick() }
    property bool theater: false
    property int restoreVisibility: Window.Windowed
    readonly property bool typing: search.activeFocus || sources.typing || newList.typing || listPanel.typing || coursePanel.typing || viewer.marks.typing
    Settings {
        location: prefsFile
        category: "ui"
        property alias page: win.page
        property alias sortIndex: sort.currentIndex
        property alias motion: win.motion
        property alias collapsed: win.collapsed
        property alias volume: win.volume
        property alias silent: win.silent
        property alias gains: win.gains
        property alias width: win.width
        property alias height: win.height
        property alias repeatMode: win.repeatMode
        property alias shuffleOn: win.shuffleOn
        property alias musicView: win.musicView
    }
    function applyAudio() {
        gains = (gains || []).length === 5 ? gains.map(g => Math.max(-9, Math.min(9, Math.round(Number(g) || 0)))) : [0,0,0,0,0]
        library.tune(gains)
        library.setVolume(musicVolume)
    }
    function sizeText(bytes) {
        if (bytes === undefined || bytes === null) return ""
        let units = ["B","KB","MB","GB","TB"], i = 0
        while (bytes >= 1024 && i < 4) { bytes /= 1024; i++ }
        return (i && bytes < 10 ? bytes.toFixed(1) : Math.round(bytes)) + " " + units[i]
    }
    function togglePlay(player) {
        if (player) player.playing ? player.pause() : player.play()
    }
    function nudgeVolume(step) { volume = Math.max(0, Math.min(1, volume + step)); silent = false }
    // Picture-in-picture: the player's output moves to a small window and the viewer closes without stopping it.
    property bool pipActive: false
    function enterPip() {
        if (!viewer.playingVideo || video.error !== MediaPlayer.NoError) return
        pipActive = true
        pip.label = file.title || file.name || ""
        video.videoOutput = pip.output
        pip.place(); pip.show()
        viewer.close()
    }
    function returnFromPip() {
        if (!pipActive) return
        pipActive = false
        pip.hide()
        video.videoOutput = viewer.screen
        viewer.open()
    }
    function closePip() {
        if (!pipActive) return
        pipActive = false
        pip.hide()
        video.videoOutput = viewer.screen
        saveVideoProgress(); upNext.stop(); video.stop(); video.source = ""
        subs = []; subIndex = -1; cue = ""; nextUp = ({}); fileUrl = ""; file = ({})
        refreshShelves()
    }
    PipWindow { id: pip; player: video; onBack: returnFromPip(); onDismissed: closePip() }
    function setTheater(on) {
        if (on === theater) return
        if (on) {
            restoreVisibility = win.visibility === Window.Maximized ? Window.Maximized : Window.Windowed
            win.visibility = Window.FullScreen
        } else win.visibility = restoreVisibility
        theater = on
    }
    function fx(ms) { return motion ? ms : 0 }
    ListModel { id: rowsModel }
    property var shown: []
    // Apply the new order as moves, inserts and removals so views can animate it.
    function syncRows(rows) {
        let keep = new Set(rows.map(r => r.fid))
        let shared = shown.filter(f => keep.has(f)).length
        if (!motion || shared < Math.min(rows.length, shown.length) * 0.25) {
            rowsModel.clear()
            for (let r of rows) rowsModel.append(r)
            shown = rows.map(r => r.fid)
            return
        }
        let fids = shown.slice()
        for (let i = fids.length - 1; i >= 0; i--)
            if (!keep.has(fids[i])) { rowsModel.remove(i); fids.splice(i, 1) }
        for (let i = 0; i < rows.length; i++) {
            let row = rows[i], j = fids.indexOf(row.fid, i)
            if (j < 0) { rowsModel.insert(i, row); fids.splice(i, 0, row.fid); continue }
            if (j !== i) { rowsModel.move(j, i, 1); fids.splice(i, 0, fids.splice(j, 1)[0]) }
            let old = rowsModel.get(i)
            if (old.label !== row.label || old.override !== row.override || old.size !== row.size
                    || old.modified !== row.modified || old.fav !== row.fav || old.progress !== row.progress
                    || old.snippet !== row.snippet || old.where !== row.where)
                rowsModel.set(i, row)
        }
        shown = fids
    }
    function notice(message) { undoToast.close(); toast.text = message; toast.open() }
    // A notice with Undo: undo() runs if the button is pressed before the notice goes away.
    function noticeUndo(message, undo) { toast.close(); undoToast.text = message; undoToast.undo = undo; undoToast.open(); undoTimer.restart() }
    function labelFolder(folder, label) {
        let r = library.folderLabel(folder, label)
        if (r.error) { notice(r.error); return }
        afterRelabel()
        let name = folder.split(/[\\/]/).pop() || folder
        noticeUndo(label ? name+" is now "+label+". Files you labeled yourself keep their label." : name+" is labeled automatically again.",
                   () => { library.folderLabel(folder, r.previous); afterRelabel() })
    }
    function afterRelabel() { reload() }
    property var shelves: []
    property var viewerRows: []
    property int pendingResume: 0
    property int repeatMode: 0      // 0 off, 1 all, 2 one
    property bool shuffleOn: false
    property bool homeAll: false    // Home shows the full grid instead of rows
    // Pictures sorted by date show a month-by-month timeline.
    readonly property bool timelineOn: page===3 && (sort.currentIndex===0 || sort.currentIndex===1)
    // Music can be browsed as songs, albums or artists; opening an album or artist lists its songs.
    property string musicView: "songs"
    readonly property bool musicDetail: page===2 && (playlist.indexOf(":album:")===0 || playlist.indexOf(":artist:")===0)
    readonly property bool musicGroups: page===2 && musicView!=="songs" && !musicDetail
    // A playlist the user made: shown in its own order, as a list that can be rearranged.
    readonly property bool userList: page===2 && playlist!=="" && playlist[0]!==":"
    readonly property bool canArrange: userList && !search.text && !folder && !ext
    function moveTrack(i, step) {
        let row = result.rows[i]
        if (!row || !canArrange) return
        let error = library.movePlaylistTrack(playlist, row.fid, step)
        if (error) { notice(error); return }
        updateResults(true)
        grid.currentIndex = Math.max(0, Math.min(result.rows.length - 1, i + step))
    }
    function removeTrack(i) {
        let row = result.rows[i]
        if (!row || !userList) return
        let error = library.removeFromPlaylist(playlist, row.fid)
        if (error) { notice(error); return }
        updateResults(true)
        notice("Removed from " + playlist + ". The song is still in its folder.")
    }
    property var groups: []
    property var detailInfo: ({})
    // Videos can be browsed as files or as courses; opening a course lists its lessons in course order.
    property string videoView: "files"
    readonly property bool courseDetail: page===1 && playlist.indexOf(":course:")===0
    readonly property bool courseGrid: page===1 && videoView==="courses" && !courseDetail
    property var courseCards: []
    property string courseTopic: ""
    readonly property var courseTopics: { let s=[]; for (let c of courseCards) for (let t of (c.topics||[])) if (!s.includes(t)) s.push(t); return s }
    readonly property var shownCourses: courseTopic ? courseCards.filter(c => (c.topics||[]).includes(courseTopic)) : courseCards
    property var courseInfo: ({})
    function setVideoView(v) { videoView = v; playlist = ""; filter = ""; updateResults() }
    function openCourse(id) { if (page!==1) go(1); videoView = "courses"; playlist = ":course:" + id; updateResults() }
    function continueCourse() { if (courseInfo.lessons) openResult(courseInfo.nextIndex || 0) }
    function refreshAfterWatched() { updateResults(true); refreshShelves() }
    function durationText(ms) {
        if (ms < 59500) return Math.max(1, Math.round(ms / 1000)) + " s"
        let m = Math.round(ms / 60000)
        return m >= 60 ? Math.floor(m / 60) + " h " + (m % 60) + " min" : m + " min"
    }
    function courseLine(c) {
        if (!c.lessons) return ""
        let parts = [c.done + " of " + c.lessons + " lessons"]
        if (c.total) parts.push((c.timed ? "" : "at least ") + durationText(c.total) + (c.remaining ? ", " + durationText(c.remaining) + " left" : ""))
        if (c.sections > 1) parts.push(c.sections + " sections")
        return parts.join("   \u00b7   ")
    }
    property var metaInfo: ({busy:false, done:0, total:0})
    property var textInfo: ({busy:false, done:0, total:0, paused:false, full:false, problem:""})
    property var tlYears: []
    function loadGroups() { groups = musicView==="albums" ? library.albums(search.text) : library.artists(search.text) }
    function setMusicView(v) { musicView = v; playlist = ""; updateResults() }
    function openAlbum(a) { detailInfo = Object.assign({kind:"album"}, a); playlist = ":album:" + a.key; updateResults() }
    function openArtist(p) { detailInfo = Object.assign({kind:"artist"}, p); playlist = ":artist:" + p.name; updateResults() }
    function relayoutTimeline() {
        let fraction = timeline.contentHeight > 0 ? timeline.contentY / timeline.contentHeight : 0
        library.layoutTimeline(timeline.cols)
        tlYears = library.timelineYears()
        if (fraction > 0) timeline.contentY = fraction * timeline.contentHeight
    }
    readonly property bool homeRows: page===0 && !search.text && !homeAll
    function reload() {
        info = library.refresh()
        folders=library.foldersFor(names[page])
        if (!folders.includes(folder)) folder=""
        updateResults()
        refreshShelves()
    }
    function refreshShelves() { if (info.sections.Music) shelves = library.shelves() }
    function goFiltered(sectionName, chip, order) {
        let i = Math.max(0, names.indexOf(sectionName))
        go(i)
        if (i === 0) homeAll = true
        if (order !== undefined && order >= 0) sort.currentIndex = order
        if (chip === ":favorites") playlist = chip
        else if (chip === ":courses") videoView = "courses"
        else if (chip) filter = chip
        updateResults()
    }
    function toggleFavorite(item) {
        if (!item || !item.fid) return false
        let on = library.toggleFavorite(item.fid)
        notice(on ? "Added to Favorites" : "Removed from Favorites")
        if (file.fid === item.fid) file = Object.assign({}, file, {fav:on})
        if (song.fid === item.fid) song = Object.assign({}, song, {fav:on})
        updateResults(true)
        refreshShelves()
        return on
    }
    function saveVideoProgress() {
        if (file.fid && file.section === "Videos" && video.duration > 0 && video.position > 0)
            library.savePosition(file.fid, video.position, video.duration)
    }
    function updateResults(more=false) {
        if (!info.sections.Music) return
        if (!more) { limit=60; grid.positionViewAtBeginning() }
        library.selectFolder(folder)
        result = library.query(names[page], search.text, filter, ext, playlist, Math.max(0,sort.currentIndex), limit)
        syncRows(result.rows)
        if (timelineOn) {
            if (more) relayoutTimeline()
            else { library.layoutTimeline(timeline.cols); tlYears = library.timelineYears(); timeline.positionViewAtBeginning() }
        }
        if (musicGroups) loadGroups()
        if (courseGrid) courseCards = library.courses(search.text)
        if (courseDetail) courseInfo = library.courseInfo(playlist.slice(8))
    }
    onTimelineOnChanged: if (timelineOn) updateResults()
    Connections {
        target: library
        function onMetaChanged() { metaInfo = library.metaStatus(); metaRefresh.restart() }
        function onTextProgress(info) { textInfo = info }
        function onContentReady() { if (search.text) updateResults(true) }
    }
    Timer { id: metaRefresh; interval: 900; onTriggered: { updateResults(true); refreshShelves() } }
    function go(i) {
        if (!info.sections.Music) reload()
        searches[page]=search.text
        page=i; folder=""; folders=library.foldersFor(names[i]); filter=""; ext=""; playlist=""; homeAll=false
        search.text=searches[i] || ""
        updateResults()
    }
    function change(action,value="",fid="") {
        let error=library.change(action,value,fid)
        if (error) { notice(error); return false }
        if (action==="pause" || action==="resume") scan=library.status()
        else if (["add","remove","scan","stop","exclude","include"].includes(action)) {
            scan=library.status()
            if (!scan.busy) reload()
            if (action==="remove") { closeAudio(); reload() }
        } else reload()
        return true
    }
    function openAt(i) { openResult(i) }
    // Open position n of the current results. The viewer holds a window of rows around it,
    // so stepping works through every result, not just the cards loaded in the grid.
    property int viewerBase: -1
    property int viewerTotal: 0
    function openResult(n) {
        let w = library.resultWindow(n, 60)
        if (!w.total) return
        viewerBase = w.offset; viewerTotal = w.total
        openIn(w.rows, n - w.offset, true)
    }
    // Open any list of rows (grid results or a Home row). Music from a row plays; everything else opens the viewer.
    function openIn(rows, i, windowed) {
        if (i<0 || i>=rows.length) return
        if (!windowed) viewerBase = -1
        if (rows[i].section === "Music" && !windowed) {
            shuffleOn = false
            playAt(library.enqueueList(rows.map(r => r.fid), i, false))
            return
        }
        closePip()                     // opening something else ends picture-in-picture
        saveVideoProgress()
        upNext.stop()
        video.stop(); video.source=""
        viewerRows=rows; current=i; file=rows[i]; fileUrl=library.source(file.fid)
        if (!fileUrl.toString()) { viewer.close(); notice("File unavailable. Reconnect the drive and rescan."); return }
        facts = file.section==="Pictures" ? library.details(file.fid) : ({})
        viewer.open()
        if (file.section !== "Music") library.markPlayed(file.fid)
        if (file.section==="Videos") {
            audio.pause()
            pendingResume = file.at > 0 ? file.at : library.resumeAt(file.fid)     // a note hit opens at the note
            nextUp = findNext()
            subs = library.subtitles(file.fid)
            subIndex = subs.length ? 0 : -1
            video.playbackRate = library.courseOf(file.fid).speed || 1     // remembered per course
            video.source=fileUrl; video.play()
        } else { nextUp = ({}); subs = []; subIndex = -1 }
    }
    // Next video: the next episode or lesson in the same folder, otherwise the next video in the list it came from.
    property var nextUp: ({})
    property var facts: ({})
    function findNext() {
        let sibling = library.nextInFolder(file.fid)
        if (sibling.fid) return {row:sibling, index:-1}
        for (let k=current+1; k<viewerRows.length; k++)
            if (viewerRows[k].section==="Videos") return {row:viewerRows[k], index:k}
        return {}
    }
    function stepViewer(d) {
        if (viewerBase >= 0 && viewerTotal) openResult((viewerBase + current + d + viewerTotal) % viewerTotal)
        else if (viewerRows.length) openIn(viewerRows, (current + d + viewerRows.length) % viewerRows.length)
    }
    function jumpViewer(k) {
        if (viewerBase >= 0) openResult(viewerBase + k)
        else openIn(viewerRows, k)
    }
    // External subtitles (.srt or .vtt beside the video), drawn over the picture.
    property var subs: []
    property int subIndex: -1
    property string cue: ""
    function cueAt(ms) {
        if (subIndex < 0 || !subs[subIndex]) return ""
        let c = subs[subIndex].cues, lo = 0, hi = c.length - 1
        while (lo <= hi) {
            let mid = (lo + hi) >> 1
            if (c[mid][0] > ms) hi = mid - 1
            else if (c[mid][1] < ms) lo = mid + 1
            else return c[mid][2]
        }
        return ""
    }
    property bool queueRestored: false
    property int pendingAudioSeek: 0
    onLoadedChanged: if (loaded && !queueRestored) restoreQueue()
    function restoreQueue() {
        queueRestored = true
        if (song.fid) return
        let r = library.restoreQueue()
        if (r.index === undefined) return
        let next = library.song(r.index)
        if (!next.fid) return
        songIndex = r.index
        song = Object.assign({}, next, {fav:library.isFavorite(next.fid)})
        pendingAudioSeek = r.position || 0
        audio.source = library.source(song.fid)     // ready but paused: Play continues where it stopped
    }
    function saveQueuePlace() { if (song.fid) library.saveQueuePlace(songIndex, audio.position) }
    onClosing: { saveQueuePlace(); if (pipActive) { saveVideoProgress(); pip.hide() } }
    Timer { interval:10000; repeat:true; running:audio.playing; onTriggered:saveQueuePlace() }
    function playAt(i) {
        let next=library.song(i)
        if (!next.fid) return
        pendingAudioSeek=0
        library.saveQueuePlace(i, 0)
        if (audio.source.toString()) audio.stop()
        audio.source=""
        songIndex=i; song=Object.assign({}, next, {fav:library.isFavorite(next.fid)})
        audio.source=library.source(song.fid)
        if (audio.source.toString()) { audio.play(); library.markPlayed(song.fid) }
        else notice("Track unavailable. Reconnect and rescan.")
    }
    function nextTrack(automatic) {
        if (automatic && repeatMode === 2) { audio.position = 0; audio.play(); return }
        let n = songIndex + 1
        if (n >= library.queueLength()) {
            if (repeatMode === 1 || !automatic) n = 0
            else { audio.stop(); return }
        }
        playAt(n)
    }
    function previousTrack() {
        if (audio.position > 4000) { library.flush(); audio.position = 0; return }
        playAt(songIndex > 0 ? songIndex - 1 : Math.max(0, library.queueLength() - 1))
    }
    function setShuffle(on) {
        shuffleOn = on
        if (song.fid) songIndex = library.setShuffle(on, songIndex)
        notice(on ? "Shuffle on" : "Shuffle off")
    }
    function cycleRepeat() {
        repeatMode = (repeatMode + 1) % 3
        notice(["Repeat off", "Repeat all", "Repeat one"][repeatMode])
    }
    function closeAudio() { eq.close(); audio.stop(); audio.source=""; song={} }
    function timeText(ms) { return Math.floor(ms/60000)+":"+String(Math.floor(ms/1000)%60).padStart(2,"0") }
    // Draw the window first, then build the views from the saved index (0.1 s per 15,000 files).
    property bool started: false
    readonly property bool viewerOpen: viewer.opened     // read by the idle thumbnail maker
    readonly property bool videoOpen: viewer.playingVideo   // document reading waits while a video plays
    readonly property bool loaded: !!info.sections.Music
    Connections { target: win; enabled: !win.started; function onFrameSwapped() { win.started = true; if (!scan.busy) reload() } }
    Timer {
        interval: 260; running: scan.busy && win.started; repeat: true; triggeredOnStart: true
        onTriggered: {
            let was = scan.busy
            scan = library.status()
            if (!scan.busy || !info.sections.Music) reload()
            if (was && !scan.busy && !scan.message) {
                let parts = []
                if (scan.added) parts.push(scan.added + " new")
                if (scan.changed) parts.push(scan.changed + " changed")
                if (scan.removed) parts.push(scan.removed + " removed")
                if (scan.moved) parts.push(scan.moved + " moved")
                if (parts.length) notice("Library updated   ·   " + parts.join("   ·   "))
            }
        }
    }
    Shortcut { sequences: ["/", "Ctrl+F"]; enabled: !typing; onActivated: search.forceActiveFocus() }
    Shortcut { sequences: ["Space", "K"]; enabled: !typing && !!song.fid && !(win.activeFocusItem instanceof AbstractButton); onActivated: togglePlay(audio) }
    Shortcut { sequence: "M"; enabled: !typing; onActivated: silent = !silent }
    Shortcut { sequence: "Ctrl+Right"; enabled: !!song.fid; onActivated: nextTrack(false) }
    Shortcut { sequence: "Ctrl+Left"; enabled: !!song.fid; onActivated: previousTrack() }
    Shortcut { sequence: "L"; enabled: !typing && !viewer.opened && !!song.fid; onActivated: toggleFavorite(song) }
    Shortcut { sequence: "S"; enabled: !typing && !!song.fid; onActivated: setShuffle(!shuffleOn) }
    Shortcut { sequence: "R"; enabled: !typing && !!song.fid && !viewer.opened; onActivated: cycleRepeat() }
    Shortcut { sequence: "Ctrl+Up"; onActivated: nudgeVolume(0.05) }
    Shortcut { sequence: "Ctrl+Down"; onActivated: nudgeVolume(-0.05) }
    Shortcut { sequence: "F5"; enabled: !scan.busy; onActivated: change("scan") }
    Shortcut { sequences: ["F1", "?"]; enabled: !typing; onActivated: keysHelp.open() }
    Shortcut { sequence: "Ctrl+1"; onActivated: go(0) }
    Shortcut { sequence: "Ctrl+2"; onActivated: go(1) }
    Shortcut { sequence: "Ctrl+3"; onActivated: go(2) }
    Shortcut { sequence: "Ctrl+4"; onActivated: go(3) }
    Shortcut { sequence: "Ctrl+5"; onActivated: go(4) }
    FileDialog {
        id: notesSaver
        property string course: ""
        title: "Export notes"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Markdown (*.md)", "Text (*.txt)"]
        currentFolder: StandardPaths.writableLocation(StandardPaths.DocumentsLocation)
        onAccepted: { let e = library.exportNotes(course, selectedFile); notice(e || "Notes exported.") }
    }
    FolderDialog {
        id: picker
        property string mode: "add"      // or "exclude": leave a subfolder out of the library
        title: mode === "exclude" ? "Choose a folder to leave out" : "Add a local folder"
        onAccepted: { let m = mode; mode = "add"; if (change(m, library.local(selectedFolder)) && m === "add") sources.close() }
        onRejected: mode = "add"
    }
    function pickExclusion() {
        picker.mode = "exclude"
        if (info.roots.length) picker.currentFolder = "file:///" + info.roots[0].path.replace(/\\/g, "/")
        picker.open()
    }
    // Files changed on disk: update quietly in place, keeping the scroll position.
    Connections {
        target: library
        function onLiveUpdated(counts) {
            if (counts.rescan) { scan = library.status(); return }
            info = library.refresh()
            folders = library.foldersFor(names[page])
            updateResults(true)
            refreshShelves()
            let parts = []
            if (counts.added) parts.push(counts.added + " new")
            if (counts.changed) parts.push(counts.changed + " changed")
            if (counts.removed) parts.push(counts.removed + " removed")
            if (counts.moved) parts.push(counts.moved + " moved")
            if (parts.length && !viewer.opened) notice("Folders changed   ·   " + parts.join("   ·   "))
        }
        // Moved or renamed files get new ids. Keep the playing song and the open file pointed at them.
        function onFilesMoved(moved) {
            if (song.fid && moved[song.fid]) song = Object.assign({}, song, {fid:moved[song.fid]})
            if (file.fid && moved[file.fid]) file = Object.assign({}, file, {fid:moved[file.fid]})
        }
    }
    ToolTip { id: toast; parent: Overlay.overlay; timeout: 4200; x:(win.width-width)/2; y:win.height-height-95 }
    Popup {
        id: undoToast; objectName: "undoToast"
        parent: Overlay.overlay; x:(win.width-width)/2; y:win.height-height-95
        property string text: ""
        property var undo: null
        padding: 10; closePolicy: Popup.CloseOnEscape
        background: Rectangle { radius: 10; color: "#e6202836"; border.color: "#334054" }
        contentItem: RowLayout {
            spacing: 14
            Label { text: undoToast.text; textFormat: Text.PlainText; Layout.maximumWidth: win.width*0.6; wrapMode: Text.Wrap }
            ActionButton {
                objectName: "undoButton"; text: "Undo"
                onClicked: { let u = undoToast.undo; undoToast.undo = null; undoToast.close(); if (u) u() }
            }
        }
        Timer { id: undoTimer; interval: 8000; onTriggered: { undoToast.undo = null; undoToast.close() } }
    }
    Sidebar { id: side }
    ColumnLayout {
        anchors { left:side.right; right:parent.right; top:parent.top; bottom:dock.top; margins:compact?16:30 }
        spacing:12
        RowLayout {
            Layout.fillWidth:true
            TextField {
                id:search; objectName:"searchField"; implicitHeight:48; placeholderTextColor:muted
                Layout.fillWidth:true
                placeholderText:page===0?"Search your entire library    /":"Search "+names[page].toLowerCase()+"    /"
                onTextEdited: debounce.restart()
                Keys.onEscapePressed: { if (text) { clear(); updateResults() } else grid.forceActiveFocus() }
                Keys.onDownPressed: focusResults()
                Keys.onReturnPressed: focusResults()
                Keys.onEnterPressed: focusResults()
                function focusResults() {
                    if (!grid.count) return
                    debounce.stop(); updateResults()
                    grid.currentIndex = 0; grid.forceActiveFocus()
                }
                Timer { id:debounce; interval:160; onTriggered:updateResults() }
                background:Rectangle { radius:24; color:"#151b25"; border.color:search.activeFocus?mint:"#27303e" }
                leftPadding:20; rightPadding:44
                IconBtn { anchors.right:parent.right; anchors.verticalCenter:parent.verticalCenter; symbol:search.text?"\uE711":"\uE721"; hint:search.text?"Clear":"Search"; onClicked:{search.clear(); search.forceActiveFocus(); updateResults()} }
            }
            IconBtn { symbol:"\uE72C"; hint:"Rescan folders  (F5)"; enabled:!scan.busy; onClicked:change("scan") }
            IconBtn { visible:!compact; symbol:"\uE765"; hint:"Keyboard shortcuts  (F1)"; onClicked:keysHelp.open() }
            IconBtn { objectName:"storageButton"; visible:info.roots.length>0; symbol:"\uEDA2"; hint:"Storage: space, duplicates and health"; onClicked:storage.open() }
            ActionButton { text:"Folders  ·  "+info.roots.length; onClicked:sources.open() }
        }
        RowLayout {
            visible:scan.busy || !!scan.message || !!scan.errors
            Caption { objectName:"scanLine"; Layout.fillWidth:true; text:scan.busy?(scan.paused?(scan.restored?"Paused since last time":"Paused"):"Scanning")+"   ·   "+scan.count+" files   /   "+(scan.folders||0)+" folders":(scan.message||"")+(scan.errors?"  "+scan.errors+" inaccessible entries or offline folders":"") }
            ActionButton { objectName:"pauseScan"; visible:scan.busy; text:scan.paused?"Resume":"Pause"; onClicked:change(scan.paused?"resume":"pause") }
            ActionButton { visible:scan.busy; text:"Cancel"; onClicked:change("stop") }
        }
        RowLayout {
            visible:textInfo.full || !!textInfo.problem || (textInfo.busy && textInfo.total>20)
            Caption {
                objectName:"textProgress"; Layout.fillWidth:true
                text:textInfo.problem ? textInfo.problem
                    : textInfo.full ? "The document text index is full. Some documents are not searchable by their contents."
                    : (textInfo.paused ? "Reading documents paused" : "Reading documents") + "   ·   "
                      + Number(textInfo.done).toLocaleString(Qt.locale(), "f", 0) + " of " + Number(textInfo.total).toLocaleString(Qt.locale(), "f", 0)
            }
            ActionButton { objectName:"pauseReading"; visible:textInfo.busy; text:textInfo.paused?"Resume":"Pause"; onClicked:library.pauseReading(!textInfo.paused) }
        }
        Caption {
            objectName:"metaProgress"
            visible:metaInfo.busy && metaInfo.total>20
            text:"Reading photo dates and song tags   ·   "+metaInfo.done+" of "+metaInfo.total
        }
        RowLayout {
            visible:!homeRows
            IconBtn { visible:page===0 && homeAll; symbol:"\uE72B"; hint:"Back to Home"; onClicked:{homeAll=false; playlist=""; filter=""; updateResults()} }
            Label { Layout.fillWidth:true; elide:Text.ElideRight; text:page?names[page]:search.text?"Search results":playlist===":favorites"?"Favorites":sort.currentIndex===0?"Recently modified":sort.currentIndex===9?"Recently added":"All files"; font.pixelSize:compact?20:25; font.weight:600 }
            Caption { text:musicGroups?groups.length+(musicView==="albums"?" albums":" artists"):courseGrid?shownCourses.length+(shownCourses.length===1?" course":" courses"):String(result.total) }
            MenuChoice {
                visible:!musicGroups && !musicDetail && !courseGrid && !courseDetail
                implicitWidth:compact?114:164
                model:["All folders"].concat(folders)
                currentIndex:Math.max(0,model.indexOf(folder))
                displayText:folder?folder.split(/[\\/]/).pop():"All folders"
                ToolTip.visible:hovered && !!folder; ToolTip.text:folder
                delegate:ItemDelegate {
                    width:ListView.view.width; text:modelData
                    contentItem:Caption { text:modelData; elide:Text.ElideLeft }
                    ToolTip.visible:hovered; ToolTip.text:modelData
                }
                onActivated:i=>{folder=i?model[i]:"";updateResults()}
            }
            MenuChoice { visible:!musicGroups && !musicDetail && !courseGrid && !courseDetail; implicitWidth:compact?124:144; model:["All formats"].concat(result.extensions); currentIndex:Math.max(0,model.indexOf(ext)); onActivated:i=>{ext=i?model[i]:"";updateResults()} }
            MenuChoice { id:sort; objectName:"sort"; visible:!musicGroups && !musicDetail && !userList && !courseGrid && !courseDetail; model:["Newest first","Oldest first","Name A–Z","Largest first","Extension","Folder + name","Category","Name Z–A","Smallest first","Recently added"]; onActivated:updateResults() }
        }
        Flickable {
            visible:page>0
            Layout.fillWidth:true; Layout.preferredHeight:page===2?58:48; clip:true
            contentWidth:chips.width; contentHeight:height; boundsBehavior:Flickable.StopAtBounds
            Row {
                id:chips; spacing:6; anchors.verticalCenter:parent.verticalCenter
                Repeater {
                    model:page && page!==2?["All"].concat(info.sections[names[page]]||[]):[]
                    ActionButton {
                        text:modelData; highlighted:(filter||"All")===modelData && !(page===1 && videoView==="courses")
                        onClicked:{ if (page===1) { videoView="files"; if (courseDetail) playlist="" } filter=index?modelData:""; updateResults() }
                    }
                }
                ActionButton {
                    objectName:"coursesChip"; visible:page===1; text:"\uE7BE   Courses"; highlighted:videoView==="courses" && !courseTopic
                    onClicked:{ if (courseTopic && videoView==="courses") { courseTopic=""; return } courseTopic=""; setVideoView(videoView==="courses"?"files":"courses") }
                }
                Repeater {   // topic chips, from course and folder names
                    model:page===1 && courseGrid?courseTopics:[]
                    ActionButton {
                        required property var modelData
                        objectName:"topicChip"
                        text:modelData; highlighted:courseTopic===modelData
                        onClicked:courseTopic=courseTopic===modelData?"":modelData
                    }
                }
                ActionButton {
                    visible:page!==2; text:"\u2665  Favorites"; highlighted:playlist===":favorites"
                    onClicked:{ if (page===1) videoView="files"; playlist=playlist===":favorites"?"":":favorites"; updateResults() }
                }
                Row {
                    visible:page===2; spacing:6
                    Repeater {
                        model:[["songs","Songs"],["albums","Albums"],["artists","Artists"]]
                        ActionButton {
                            required property var modelData
                            text:modelData[1]; highlighted:musicView===modelData[0] && !musicDetail
                            onClicked:setMusicView(modelData[0])
                        }
                    }
                    Rectangle { width:1; height:28; color:"#334054"; anchors.verticalCenter:parent.verticalCenter }
                    MenuChoice {
                        readonly property var keys:["", ":favorites"].concat(info.playlists)
                        model:["All music", "\u2665  Favorites"].concat(info.playlists)
                        currentIndex:Math.max(0,keys.indexOf(playlist))
                        onActivated:i=>{playlist=keys[i];updateResults()}
                    }
                    IconBtn { visible:userList; symbol:"\uE8AC"; hint:"Rename playlist"; onClicked:listPanel.ask("rename", playlist) }
                    IconBtn { visible:userList; symbol:"\uE74D"; hint:"Delete playlist"; onClicked:listPanel.ask("delete", playlist) }
                    ActionButton { text:"+ Playlist"; onClicked:newList.open() }
                    Primary { text:"\uE768   Play all"; enabled:result.total>0; onClicked:{shuffleOn=false; playAt(library.enqueue(false,-1))} }
                    ActionButton { text:"Shuffle"; enabled:result.total>0; onClicked:{shuffleOn=true; playAt(library.enqueue(true,-1))} }
                }
            }
            ScrollBar.horizontal: ScrollBar {}
        }
        Rectangle {   // album or artist header
            id:musicHead; objectName:"musicHead"
            visible:musicDetail
            Layout.fillWidth:true; Layout.preferredHeight:compact?128:164; radius:22
            gradient:Gradient {
                orientation:Gradient.Horizontal
                GradientStop { position:0; color:"#1d2a22" }
                GradientStop { position:1; color:"#111825" }
            }
            RowLayout {
                anchors.fill:parent; anchors.margins:16; spacing:20
                IconBtn { symbol:"\uE72B"; hint:"Back"; onClicked:{playlist=""; updateResults()} }
                Item {
                    Layout.preferredWidth:musicHead.height-32; Layout.preferredHeight:Layout.preferredWidth
                    Loader {
                        anchors.fill:parent
                        active:detailInfo.kind==="album" || !!detailInfo.art
                        sourceComponent:Component { Sleeve { track:({fid:detailInfo.fid||"", folder:detailInfo.kind==="album"?(detailInfo.folder||""):"", art:detailInfo.art||""}) } }
                    }
                    Initials { anchors.fill:parent; visible:detailInfo.kind==="artist" && !detailInfo.art; name:detailInfo.name||"" }
                }
                ColumnLayout {
                    Layout.fillWidth:true; spacing:4
                    Caption { text:detailInfo.kind==="album"?"ALBUM":"ARTIST"; color:mint; font.weight:700; font.letterSpacing:1.6; font.pixelSize:12 }
                    Label {
                        Layout.fillWidth:true; elide:Text.ElideRight; textFormat:Text.PlainText
                        text:detailInfo.kind==="album"?(detailInfo.album||""):(detailInfo.name||"")
                        font.pixelSize:compact?22:32; font.weight:700; font.letterSpacing:-0.6
                    }
                    Caption {
                        Layout.fillWidth:true
                        text:(detailInfo.kind==="album"?[detailInfo.artist, detailInfo.year||""]:[(detailInfo.albums||0)+(detailInfo.albums===1?" album":" albums")])
                             .filter(x=>x).concat([result.total+(result.total===1?" song":" songs")]).join("   ·   ")
                    }
                }
                Primary { text:"\uE768   Play"; enabled:result.total>0; onClicked:{shuffleOn=false; playAt(library.enqueue(false,-1))} }
                ActionButton { visible:!compact; text:"Shuffle"; enabled:result.total>0; onClicked:{shuffleOn=true; playAt(library.enqueue(true,-1))} }
            }
        }
        Rectangle {   // course header
            id:courseHead; objectName:"courseHead"
            visible:courseDetail
            Layout.fillWidth:true; Layout.preferredHeight:compact?136:156; radius:22
            gradient:Gradient {
                orientation:Gradient.Horizontal
                GradientStop { position:0; color:"#1d2a22" }
                GradientStop { position:1; color:"#111825" }
            }
            RowLayout {
                anchors.fill:parent; anchors.margins:16; spacing:16
                IconBtn { symbol:"\uE72B"; hint:"Back to courses"; onClicked:{ videoView="courses"; playlist=""; updateResults() } }
                ColumnLayout {
                    Layout.fillWidth:true; spacing:4
                    Caption { text:"COURSE"; color:mint; font.weight:700; font.letterSpacing:1.6; font.pixelSize:12 }
                    Label {
                        objectName:"courseTitle"; Layout.fillWidth:true; elide:Text.ElideRight; textFormat:Text.PlainText
                        text:courseInfo.name||""; font.pixelSize:compact?22:30; font.weight:700; font.letterSpacing:-0.6
                    }
                    Caption { objectName:"courseLine"; Layout.fillWidth:true; text:courseLine(courseInfo) }
                    Rectangle {
                        Layout.preferredWidth:Math.min(320, parent.width); Layout.preferredHeight:6; radius:3; color:"#2a3444"
                        Rectangle { width:parent.width*(courseInfo.fraction||0); height:parent.height; radius:3; color:mint }
                    }
                }
                Primary {
                    objectName:"courseContinue"
                    text:courseInfo.next && courseInfo.next.fid?(courseInfo.done?"\uE768   Continue":"\uE768   Start"):"\uE768   Watch again"
                    enabled:result.total>0; onClicked:continueCourse()
                    ToolTip.visible:hovered && !!(courseInfo.next && courseInfo.next.name); ToolTip.text:courseInfo.next?(courseInfo.next.name||""):""
                }
                ActionButton { text:"Mark watched"; onClicked:markMenu.popup() }
                IconBtn { symbol:"\uE712"; hint:"More"; onClicked:courseMenu.popup() }
                Menu {
                    id:markMenu
                    MenuItem { text:"Whole course watched"; onTriggered:{ library.markWatched(courseInfo.id, "*", true); refreshAfterWatched() } }
                    MenuItem { text:"Whole course not watched"; onTriggered:{ library.markWatched(courseInfo.id, "*", false); refreshAfterWatched() } }
                    MenuSeparator { visible:(courseInfo.sectionNames||[]).length>1 }
                    Instantiator {
                        model:(courseInfo.sectionNames||[]).length>1?courseInfo.sectionNames:[]
                        delegate:MenuItem {
                            required property var modelData
                            text:"\u201C"+(modelData||courseInfo.name)+"\u201D watched"
                            onTriggered:{ library.markWatched(courseInfo.id, modelData, true); refreshAfterWatched() }
                        }
                        onObjectAdded:(i, item)=>markMenu.insertItem(markMenu.count, item)
                        onObjectRemoved:(i, item)=>markMenu.removeItem(item)
                    }
                }
                Menu {
                    id:courseMenu
                    MenuItem { text:"Rename course\u2026"; onTriggered:coursePanel.ask(courseInfo.root, courseInfo.name) }
                    MenuItem { text:"Show in File Explorer"; onTriggered:{ let r=result.rows[0]; if (r) { let e=library.reveal(r.fid); if (e) notice(e) } } }
                    MenuItem {
                        objectName:"exportNotesItem"; text:"Export notes\u2026"
                        onTriggered:{
                            if (!library.notesMarkdown(courseInfo.id||"")) { notice("This course has no notes yet."); return }
                            notesSaver.course=courseInfo.id; notesSaver.selectedFile=notesSaver.currentFolder+"/"+(courseInfo.name||"Course").replace(/[\\/:*?"<>|]/g,"_")+" notes.md"
                            notesSaver.open()
                        }
                    }
                    MenuSeparator {}
                    MenuItem {
                        text:courseInfo.custom?"Remove course":"Not a course"
                        onTriggered:{
                            let e=library.courseChange(courseInfo.custom?"unmake":"not", courseInfo.root, "")
                            if (e) { notice(e); return }
                            videoView="courses"; playlist=""; updateResults(); refreshShelves()
                            notice(courseInfo.custom?"Course removed. Its videos are untouched."
                                   :"No longer a course. Make this folder a course on one of its videos undoes it.")
                        }
                    }
                }
            }
        }
        Rectangle {
            id:now
            visible:page===2 && !!song.fid && win.height>=700 && !search.text && !musicDetail && !musicGroups
            Layout.fillWidth:true; Layout.preferredHeight:Math.min(174,win.height*.20)
            radius:22
            gradient:Gradient {
                orientation:Gradient.Horizontal
                GradientStop { position:0; color:Qt.darker(record.tint,4) }
                GradientStop { position:1; color:"#111825" }
            }
            RowLayout {
                anchors.fill:parent; anchors.margins:16; spacing:22
                Sleeve { id:record; track:song; Layout.preferredWidth:now.height-32; Layout.preferredHeight:now.height-32 }
                ColumnLayout {
                    Layout.fillWidth:true; spacing:5
                    Caption { text:audio.playing?"NOW PLAYING":"PAUSED"; color:mint; font.weight:600; font.letterSpacing:2 }
                    Label { Layout.fillWidth:true; textFormat:Text.PlainText; elide:Text.ElideRight; text:song.title||""; font.pixelSize:compact?22:30; font.weight:700 }
                    Caption { Layout.fillWidth:true; text:[song.artist, song.album, (song.ext||"").toUpperCase()].filter(x=>x).join("   ·   ") }
                }
                Row {
                    visible:!compact; spacing:4; Layout.preferredHeight:80
                    Repeater {
                        model:35
                        Rectangle {
                            required property int index
                            anchors.verticalCenter:parent.verticalCenter
                            width:4; radius:2
                            property real level:motion?levels[Math.floor(index/7)]:0
                            height:5+(10+level*62)*(.3+.7*Math.abs(Math.sin(index*7.151)))
                            color:Qt.alpha(index<18?mint:"#56ddf8",.4+level*.6)
                            Behavior on height { NumberAnimation { duration:95 } }
                        }
                    }
                }
            }
        }
        GridView {
            id:grid; objectName:"grid"
            visible:!homeRows && !timelineOn && !musicGroups && !courseGrid
            readonly property bool listMode:page===4 || musicDetail || userList || courseDetail
            Layout.fillWidth:true; Layout.fillHeight:true
            clip:true; boundsBehavior:Flickable.StopAtBounds
            property bool square:page===2 || page===3
            cellWidth:(width-1)/(grid.listMode?1:Math.max(2,Math.floor(width/(square?180:226))))
            cellHeight:grid.listMode?76:(cellWidth-14)*(square?1:0.54)+70
            model:rowsModel
            ScrollBar.vertical:ScrollBar {}
            activeFocusOnTab:true
            keyNavigationEnabled:true
            Accessible.name:"Results"
            Keys.onReturnPressed:openAt(currentIndex)
            Keys.onEnterPressed:openAt(currentIndex)
            Keys.onMenuPressed:if(currentItem)cardMenu.show(currentIndex,currentItem,24,24)
            Keys.onDeletePressed:if(userList)removeTrack(currentIndex)
            Keys.onPressed:event=>{
                if (canArrange && (event.modifiers & Qt.AltModifier) && (event.key===Qt.Key_Up || event.key===Qt.Key_Down)) {
                    moveTrack(currentIndex, event.key===Qt.Key_Up ? -1 : 1)
                    event.accepted = true
                }
            }
            Keys.onUpPressed:event=>{
                if (currentIndex < Math.max(1, Math.floor(width/cellWidth))) search.forceActiveFocus()
                else event.accepted = false
            }
            onCurrentIndexChanged:if(activeFocus)hot=currentItem?currentItem.modelData.fid:""
            populate:Transition {
                NumberAnimation { property:"opacity"; from:0; to:1; duration:fx(320) }
                NumberAnimation { property:"scale"; from:0.9; to:1; duration:fx(380); easing.type:Easing.OutCubic }
            }
            add:Transition {
                NumberAnimation { property:"opacity"; from:0; to:1; duration:fx(300) }
                NumberAnimation { property:"scale"; from:0.82; to:1; duration:fx(380); easing.type:Easing.OutBack }
            }
            remove:Transition {
                NumberAnimation { property:"opacity"; to:0; duration:fx(200) }
                NumberAnimation { property:"scale"; to:0.85; duration:fx(200); easing.type:Easing.InCubic }
            }
            move:Transition {
                NumberAnimation { properties:"x,y"; duration:fx(480); easing.type:Easing.OutCubic }
            }
            displaced:Transition {
                NumberAnimation { properties:"x,y"; duration:fx(480); easing.type:Easing.OutCubic }
                NumberAnimation { properties:"opacity,scale"; to:1; duration:fx(200) }
            }
            delegate: ItemDelegate {
                id:tile
                required property int index
                required property var model
                readonly property var modelData:model
                property int kind:names.indexOf(modelData.section)
                width:grid.cellWidth-12; height:grid.cellHeight-10
                hoverEnabled:true; padding:0
                z:hovered?2:0
                transform:Translate { y:tile.hovered && motion?-5:0; Behavior on y { NumberAnimation { duration:160; easing.type:Easing.OutCubic } } }
                onHoveredChanged:if(hovered)hot=modelData.fid||"";else if(hot===modelData.fid)hot=""
                Accessible.name:modelData.title
                Accessible.description:modelData.label+", "+sizeText(modelData.size)
                readonly property bool selected:grid.activeFocus && GridView.isCurrentItem
                property string thumb:kind===1 || kind===3?library.thumb(modelData.fid):""
                Connections {
                    target:library
                    function onThumbReady(fid, url) { if (tile.modelData && fid===tile.modelData.fid) tile.thumb=url }
                }
                onClicked:openAt(index)
                TapHandler { acceptedButtons:Qt.RightButton; onTapped:(point)=>cardMenu.show(tile.index,tile,point.position.x,point.position.y) }
                background:Rectangle {
                    radius:14; color:tile.hovered || tile.selected || grid.listMode?"#181d27":"transparent"
                    border.width:2; border.color:tile.visualFocus || tile.selected?mint:"transparent"
                    Behavior on color { ColorAnimation { duration:fx(160) } }
                }
                contentItem:Item {
                    Rectangle {
                        id:cover; clip:true
                        layer.enabled:tile.hovered && motion && can3d
                        layer.effect:MultiEffect {
                            shadowEnabled:true; shadowColor:tones[tile.kind]; shadowBlur:1.0; shadowOpacity:0.65
                            shadowVerticalOffset:6; shadowHorizontalOffset:0; autoPaddingEnabled:true
                        }
                        width:grid.listMode?66:parent.width; height:grid.listMode?66:parent.height-54; radius:14
                        gradient:Gradient { orientation:Gradient.Horizontal; GradientStop {position:0;color:Qt.darker(tones[tile.kind],3.7)} GradientStop {position:1;color:"#171f32"} }
                        Glyph { anchors.centerIn:parent; text:glyphs[tile.kind]; font.pixelSize:grid.listMode?24:38; color:tones[tile.kind] }
                        Loader {
                            anchors.fill:parent; active:tile.kind===2
                            sourceComponent:Component { Sleeve { track:tile.modelData } }
                        }
                        Image {
                            id:preview; anchors.fill:parent; source:tile.thumb; asynchronous:true; fillMode:Image.PreserveAspectCrop
                            opacity:status===Image.Ready?1:0
                            Behavior on opacity { NumberAnimation { duration:fx(260) } }
                        }
                        Rectangle {
                            visible:tile.kind===1 && preview.status===Image.Ready && !grid.listMode
                            anchors.centerIn:parent; width:46; height:46; radius:23
                            color:tile.hovered?Qt.alpha(tones[1],0.92):"#b0090d14"; border.color:"#60ffffff"
                            Behavior on color { ColorAnimation { duration:fx(160) } }
                            Glyph { anchors.centerIn:parent; anchors.horizontalCenterOffset:2; text:"\uE768"; font.pixelSize:18; color:tile.hovered?"#10101a":"white" }
                        }
                        Favorite { visible:!!tile.modelData.fav && !grid.listMode; anchors { top:parent.top; left:parent.left; margins:8 } }
                        Rectangle {   // tried this session and it would not play
                            objectName:"wontPlay"
                            visible:!!tile.modelData.bad; color:"#d8401a1a"; radius:7; border.color:"#ff8a6b"
                            anchors { top:parent.top; right:parent.right; margins:8 }
                            width:badText.width+16; height:24
                            Caption { id:badText; anchors.centerIn:parent; text:"Won't play"; color:"white"; font.pixelSize:11; font.weight:700 }
                        }
                        Progress { value:tile.modelData.progress||0 }
                        Rectangle {
                            visible:!grid.listMode; color:"#ca090d14"; radius:7; anchors { bottom:parent.bottom; right:parent.right; margins:9 }
                            width:format.width+16; height:24
                            Caption { id:format; anchors.centerIn:parent; text:tile.modelData.ext.toUpperCase()+"   "+sizeText(tile.modelData.size); color:"white"; font.pixelSize:11; font.weight:700 }
                        }
                    }
                    Row {
                        id:arrange; visible:canArrange && (tile.hovered || tile.selected)
                        anchors { right:parent.right; rightMargin:8; verticalCenter:parent.verticalCenter }
                        IconBtn { symbol:"\uE70E"; hint:"Move up  (Alt+Up)"; enabled:tile.index>0; onClicked:moveTrack(tile.index, -1) }
                        IconBtn { symbol:"\uE70D"; hint:"Move down  (Alt+Down)"; enabled:tile.index<result.total-1; onClicked:moveTrack(tile.index, 1) }
                        IconBtn { symbol:"\uE711"; hint:"Remove from playlist  (Delete)"; onClicked:removeTrack(tile.index) }
                    }
                    Column {
                        x:grid.listMode?82:6; y:grid.listMode?10:cover.height+7; width:parent.width-x-8-(arrange.visible?arrange.width:0); spacing:3
                        Label {
                            textFormat:Text.PlainText; width:parent.width; elide:Text.ElideMiddle; font.weight:600
                            text:(musicDetail && detailInfo.kind==="album" && tile.modelData.track?tile.modelData.track+".   ":"")+tile.modelData.title
                            color:tile.modelData.fid===song.fid?mint:"#f5f7fa"
                        }
                        Label {   // a document found by its contents: where, and the words around the match
                            objectName:"snippet"; visible:!!tile.modelData.snippet; width:parent.width
                            textFormat:Text.StyledText; elide:Text.ElideRight; maximumLineCount:1; font.pixelSize:13; color:muted
                            text:(tile.modelData.where?tile.modelData.where+"   ·   ":"")+(tile.modelData.snippet||"").replace(/<b>/g,"<b><font color='"+mint+"'>").replace(/<\/b>/g,"</font></b>")
                        }
                        Caption { visible:!tile.modelData.snippet; width:parent.width; text:tile.kind===2?[tile.modelData.artist,tile.modelData.album].filter(x=>x).join("   ·   "):((sort.currentIndex===5)?tile.modelData.folder.split(/[\\/]/).pop():tile.modelData.label)+"   ·   "+(grid.listMode?sizeText(tile.modelData.size)+"   ·   ":"")+Qt.formatDate(new Date(tile.modelData.taken*1000),"dd MMM yyyy") }
                    }
                }
            }
            footer:Item {
                width:grid.width; height:result.total>limit?54:0
                ActionButton { visible:parent.height>0; anchors.horizontalCenter:parent.horizontalCenter; text:"Show more"; onClicked:{let y=grid.contentY;limit+=60;updateResults(true);grid.contentY=y} }
            }
            Caption { anchors.centerIn:parent; visible:!result.total && !scan.busy; text:search.text || ext || filter?"No matches. Try a different search or filter.":playlist===":favorites"?"Nothing here yet. Use the heart on any file to add it.":playlist?"Open a track in All music to add it here.":info.roots.length?"No files here yet. Check your folders.":"Your files stay in their original folders." }
        }
        // Google Photos-style timeline: month headers and rows of photos, built lazily by the model.
        Item {
            visible:timelineOn
            Layout.fillWidth:true; Layout.fillHeight:true
            ListView {
                id:timeline; objectName:"timeline"
                anchors.fill:parent; anchors.rightMargin:tlYears.length>1?64:0
                clip:true; boundsBehavior:Flickable.StopAtBounds
                cacheBuffer:1400; reuseItems:true
                model:timelineModel
                activeFocusOnTab:true
                Keys.onDownPressed:flick(0,-900)
                Keys.onUpPressed:flick(0,900)
                Keys.onPressed:e=>{ if (e.key===Qt.Key_PageDown) { contentY=Math.min(contentHeight-height, contentY+height*0.9); e.accepted=true }
                                     else if (e.key===Qt.Key_PageUp) { contentY=Math.max(0, contentY-height*0.9); e.accepted=true } }
                ScrollBar.vertical:ScrollBar { id:tlBar; policy:ScrollBar.AlwaysOn }
                readonly property int cols:Math.max(3, Math.floor((width-14)/(compact?118:172)))
                readonly property real tile:(width-14)/cols
                onColsChanged:if (timelineOn && count) relayoutTimeline()
                // Year of the topmost row, for the scrubber.
                readonly property int topYear:{
                    let at = indexAt(20, contentY + 4), y = tlYears.length ? tlYears[0].year : 0
                    for (let k = 0; k < tlYears.length && tlYears[k].row <= at; k++) y = tlYears[k].year
                    return y
                }
                delegate:Item {
                    id:tlRow
                    required property string kind
                    required property string title
                    required property string sub
                    required property var items
                    width:timeline.width-14; height:kind==="month"?66:timeline.tile
                    Row {
                        visible:tlRow.kind==="month"
                        anchors { left:parent.left; bottom:parent.bottom; bottomMargin:12; leftMargin:4 }
                        spacing:12
                        Label { text:tlRow.title; font.pixelSize:20; font.weight:700; textFormat:Text.PlainText }
                        Caption { text:tlRow.sub; anchors.baseline:parent.children[0].baseline }
                    }
                    Row {
                        visible:tlRow.kind==="row"
                        Repeater {
                            model:tlRow.kind==="row"?tlRow.items:[]
                            delegate:PhotoTile { size:timeline.tile }
                        }
                    }
                }
                Caption { anchors.centerIn:parent; visible:!timeline.count && !scan.busy; text:search.text||filter||ext?"No matches. Try a different search or filter.":"No pictures yet." }
            }
            Column {   // year scrubber
                objectName:"yearScrubber"
                visible:tlYears.length>1
                anchors { right:parent.right; top:parent.top; bottom:parent.bottom }
                width:58; spacing:2
                Repeater {
                    model:tlYears
                    delegate:ToolButton {
                        required property var modelData
                        width:58; height:Math.min(30, (parent.height-4)/Math.max(1,tlYears.length))
                        padding:0
                        Accessible.name:"Jump to "+modelData.year
                        onClicked:timeline.positionViewAtIndex(modelData.row, ListView.Beginning)
                        contentItem:Label {
                            text:modelData.year; horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter
                            font.pixelSize:12; font.weight:timeline.topYear===modelData.year?Font.Bold:Font.Normal
                            color:timeline.topYear===modelData.year?mint:muted
                        }
                    }
                }
            }
        }
        // Courses: one card per course, with its progress and next lesson.
        GridView {
            id:courseView; objectName:"courseView"
            visible:courseGrid
            Layout.fillWidth:true; Layout.fillHeight:true
            clip:true; boundsBehavior:Flickable.StopAtBounds; cacheBuffer:800
            model:courseGrid?shownCourses:[]
            cellWidth:(width-1)/Math.max(1, Math.floor(width/(compact?240:300)))
            cellHeight:(cellWidth-14)*0.56+96
            ScrollBar.vertical:ScrollBar {}
            activeFocusOnTab:true; keyNavigationEnabled:true
            Keys.onReturnPressed:if(currentItem)currentItem.clicked()
            delegate:ItemDelegate {
                id:courseCard; objectName:"courseCard"
                required property var modelData
                required property int index
                width:courseView.cellWidth-14; height:courseView.cellHeight-10
                padding:0; hoverEnabled:true
                Accessible.name:modelData.name+", "+modelData.done+" of "+modelData.lessons+" lessons"
                onClicked:openCourse(modelData.id)
                property string thumb:library.thumb(modelData.cover)
                Connections { target:library; function onThumbReady(fid, url) { if (fid===courseCard.modelData.cover) courseCard.thumb=url } }
                background:Rectangle { radius:14; color:courseCard.hovered||courseCard.visualFocus?"#181d27":"transparent"; border.width:courseCard.visualFocus?2:0; border.color:mint }
                contentItem:Item {
                    Rectangle {
                        id:courseFace; x:8; y:8; width:parent.width-16; height:(courseView.cellWidth-14)*0.56-16; radius:12; clip:true
                        gradient:Gradient { orientation:Gradient.Horizontal; GradientStop {position:0;color:Qt.darker(tones[1],3.7)} GradientStop {position:1;color:"#171f32"} }
                        Glyph { anchors.centerIn:parent; text:"\uE7BE"; font.pixelSize:34; color:tones[1] }
                        Image { anchors.fill:parent; source:courseCard.thumb; asynchronous:true; fillMode:Image.PreserveAspectCrop }
                        Rectangle {
                            anchors { left:parent.left; right:parent.right; bottom:parent.bottom }
                            height:5; color:"#80000000"
                            Rectangle { width:parent.width*courseCard.modelData.fraction; height:parent.height; color:mint }
                        }
                    }
                    Column {
                        x:10; y:courseFace.y+courseFace.height+8; width:parent.width-20; spacing:2
                        Label { width:parent.width; elide:Text.ElideRight; font.weight:600; textFormat:Text.PlainText; text:courseCard.modelData.name }
                        Caption { width:parent.width; text:courseLine(courseCard.modelData) }
                        Caption {
                            width:parent.width; color:mint
                            text:courseCard.modelData.next && courseCard.modelData.next.name?"Next: "+courseCard.modelData.next.name:"Finished"
                        }
                    }
                }
            }
            Caption {
                anchors.centerIn:parent; visible:!shownCourses.length; width:Math.min(parent.width-40, 560)
                wrapMode:Text.Wrap; elide:Text.ElideNone; horizontalAlignment:Text.AlignHCenter
                text:search.text?"No matching courses.":"No courses yet. Folders of lessons, such as Module 1 and Module 2, become courses. You can also right-click a video and choose Make this folder a course."
            }
        }
        // Music albums and artists.
        GridView {
            id:groupsView; objectName:"groupsView"
            visible:musicGroups
            Layout.fillWidth:true; Layout.fillHeight:true
            clip:true; boundsBehavior:Flickable.StopAtBounds; cacheBuffer:800
            model:musicGroups?groups:[]
            cellWidth:(width-1)/Math.max(2, Math.floor(width/(compact?160:196)))
            cellHeight:cellWidth+(musicView==="albums"?52:40)
            ScrollBar.vertical:ScrollBar {}
            activeFocusOnTab:true; keyNavigationEnabled:true
            Keys.onReturnPressed:if(currentItem)currentItem.clicked()
            delegate:ItemDelegate {
                id:groupCard
                required property var modelData
                required property int index
                width:groupsView.cellWidth-14; height:groupsView.cellHeight-10
                padding:0; hoverEnabled:true
                readonly property bool album:modelData.key!==undefined
                Accessible.name:album?modelData.album+", "+modelData.artist:(modelData.name||"")
                onClicked:album?openAlbum(modelData):openArtist(modelData)
                background:Rectangle { radius:14; color:groupCard.hovered||groupCard.visualFocus?"#181d27":"transparent"; border.width:groupCard.visualFocus?2:0; border.color:mint }
                contentItem:Item {
                    Item {
                        id:groupArt
                        x:8; y:8; width:parent.width-16; height:width
                        scale:groupCard.hovered && motion?1.03:1
                        Behavior on scale { NumberAnimation { duration:180; easing.type:Easing.OutCubic } }
                        Loader {
                            anchors.fill:parent; active:groupCard.album || !!groupCard.modelData.art
                            sourceComponent:Component { Sleeve { track:({fid:groupCard.modelData.fid, folder:groupCard.album?groupCard.modelData.folder:"", art:groupCard.modelData.art}) } }
                        }
                        Initials { anchors.fill:parent; visible:!groupCard.album && !groupCard.modelData.art; name:groupCard.modelData.name||"" }
                        Rectangle {
                            visible:groupCard.hovered
                            anchors { right:parent.right; bottom:parent.bottom; margins:10 }
                            width:44; height:44; radius:22; color:mint
                            Glyph { anchors.centerIn:parent; anchors.horizontalCenterOffset:2; text:"\uE768"; font.pixelSize:17; color:"#10200f" }
                            TapHandler {
                                onTapped:{
                                    if (groupCard.album) openAlbum(groupCard.modelData); else openArtist(groupCard.modelData)
                                    shuffleOn=false; playAt(library.enqueue(false,-1))
                                }
                            }
                        }
                    }
                    Column {
                        x:10; y:groupArt.y+groupArt.height+8; width:parent.width-20; spacing:2
                        Label {
                            width:parent.width; elide:Text.ElideRight; font.weight:600; textFormat:Text.PlainText
                            text:(groupCard.album?groupCard.modelData.album:groupCard.modelData.name)||""
                            horizontalAlignment:groupCard.album?Text.AlignLeft:Text.AlignHCenter
                        }
                        Caption {
                            width:parent.width
                            horizontalAlignment:groupCard.album?Text.AlignLeft:Text.AlignHCenter
                            text:groupCard.album?[groupCard.modelData.artist, groupCard.modelData.year||""].filter(x=>x).join("   ·   ")
                                :groupCard.modelData.count+(groupCard.modelData.count===1?" song":" songs")
                        }
                    }
                }
            }
            Caption { anchors.centerIn:parent; visible:!groups.length; text:search.text?"No matches.":"No music yet." }
        }
        ListView {
            id:shelfView; objectName:"shelfView"
            visible:homeRows
            Layout.fillWidth:true; Layout.fillHeight:true
            clip:true; spacing:26; boundsBehavior:Flickable.StopAtBounds
            cacheBuffer:900; reuseItems:true
            model:homeRows?shelves:[]
            ScrollBar.vertical:ScrollBar {}
            header:Hero {}
            footer:Item { width:1; height:24 }
            delegate:Shelf {}
            function scrollBy(dy) {
                contentY = Math.max(originY, Math.min(originY + contentHeight - height, contentY - dy))
            }
        }
    }
    function greeting() {
        let h = new Date().getHours()
        return (h < 5 ? "GOOD NIGHT" : h < 12 ? "GOOD MORNING" : h < 18 ? "GOOD AFTERNOON" : "GOOD EVENING")
    }
    SourcesPanel { id: sources }
    StoragePanel { id: storage }
    NewListPanel { id: newList }
    PlaylistPanel { id: listPanel }
    CoursePanel { id: coursePanel }
    CardMenu { id: cardMenu }
    KeysHelp { id: keysHelp }
    QueuePanel { id: queuePanel }
    Shortcut { sequence:"Q"; enabled:!typing && !!song.fid && !viewer.opened; onActivated:queuePanel.opened?queuePanel.close():queuePanel.open() }
    property var levels:[0,0,0,0,0]
    property var gains:[0,0,0,0,0]
    property string artwork:""
    property bool hasEQ:false
    property string folder:""
    property var folders:[]
    function setGains(values) {
        gains=values
        library.tune(values)
    }
    Equalizer { id: eq }


    MediaPlayer {
        id:audio; objectName:"audio"
        onMediaStatusChanged:{
            if (mediaStatus===MediaPlayer.EndOfMedia) { if (sleepAtEnd) sleepDone(); else nextTrack(true) }
            else if ((mediaStatus===MediaPlayer.LoadedMedia || mediaStatus===MediaPlayer.BufferedMedia) && pendingAudioSeek>0 && seekable) {
                position=pendingAudioSeek; pendingAudioSeek=0
            }
        }
        onPlayingChanged:function() { if (!audio.playing) saveQueuePlace(); else if (pipActive) video.pause() }   // one sound at a time
        onErrorOccurred:{ let p=library.playbackProblem(song.fid||"", audio.error, audio.errorString); notice(p.reason||"Cannot play this track. Check the file or codec.") }
    }
    Dock { id: dock }
    MediaPlayer {
        id:video; objectName:"video"; audioOutput:AudioOutput { volume:effectiveVolume } videoOutput:viewer.screen
        property string resumedFrom:""
        onPositionChanged:if (subIndex>=0) { let c=cueAt(video.position); if (c!==cue) cue=c } else if (cue) cue=""
        onMediaStatusChanged:{
            if (mediaStatus===MediaPlayer.LoadedMedia || mediaStatus===MediaPlayer.BufferedMedia) {
                if (pendingResume>0 && seekable) {
                    position=pendingResume
                    resumedFrom=timeText(pendingResume)
                    resumeChip.restart()
                    pendingResume=0
                }
            } else if (mediaStatus===MediaPlayer.EndOfMedia && file.section==="Videos") {
                library.savePosition(file.fid, duration, duration)
                resumedFrom=""
                if (theater) setTheater(false)
                if (nextVideo()>=0 && !pipActive) upNext.begin()
            }
        }
        onErrorOccurred:pendingResume=0
    }
    Timer { id:resumeChip; interval:6000; onTriggered:video.resumedFrom="" }
    Timer { id:progressSaver; interval:5000; repeat:true; running:video.playing; onTriggered:saveVideoProgress() }
    // Netflix-style countdown to the next video in the row the user opened from.
    Timer {
        id:upNext; objectName:"upNext"
        property int left:0
        interval:1000; repeat:true
        function begin() { left=8; start() }
        onTriggered:{ if (--left<=0) { stop(); playNextVideo() } }
    }
    function nextVideo() { return nextUp.row ? 1 : -1 }
    function playNextVideo() {
        upNext.stop()
        let n = nextUp
        if (!n.row) return
        if (n.index >= 0) jumpViewer(n.index)
        else openIn([n.row], 0)
    }
    property bool slideshow:false
    property bool showFacts:false
    function setSlideshow(on) {
        slideshow = on
        if (on) { showFacts = false; viewer.zoomer.reset() }
        setTheater(on)
        notice(on ? "Slideshow   ·   P or Esc to stop" : "Slideshow stopped")
    }
    readonly property var speeds:[0.5,0.75,1,1.25,1.5,1.75,2]
    function nudgeSpeed(d) {
        let i=speeds.indexOf(video.playbackRate); if (i<0) i=2
        video.playbackRate=speeds[Math.max(0,Math.min(speeds.length-1,i+d))]
        library.setCourseSpeed(file.fid||"", video.playbackRate)
        notice("Speed "+video.playbackRate+"\u00d7")
    }
    function trackName(meta, n) {
        let t=meta?meta.stringValue(MediaMetaData.Title):"", l=meta?meta.stringValue(MediaMetaData.Language):""
        return t && l ? t+"   ·   "+l : (t || l || "Track "+(n+1))
    }
    Viewer { id: viewer }
}

