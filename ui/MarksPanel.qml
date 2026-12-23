import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtMultimedia

// Bookmarks and notes of the open video, by time. B adds a bookmark, Shift+N a note; a row seeks the video.
// Notes are Luma's own data (activity.db); the video file is never touched.
Rectangle {
    id:panel; objectName:"marksPanel"
    property string fid:""
    property var player
    property var rows:[]
    property int editing:0          // id of the note being edited, -1 for a new note, 0 when not editing
    property int noteAt:0
    property bool resume:false      // the video was playing when the note editor opened
    readonly property bool typing:noteText.activeFocus
    signal said(string text)

    color:"#f20d121a"; border.color:"#334054"; radius:14
    implicitWidth:340

    function refresh() { rows = fid ? library.marks(fid) : [] }
    onFidChanged:{ cancelNote(); refresh() }

    function bookmark() {
        if (!fid) return
        let ms = Math.floor(player.position)
        if (library.addMark("bookmark", fid, ms, "")) { refresh(); said("Bookmark at "+timeText(ms)) }
    }
    function startNote() {
        if (!fid) return
        visible = true
        resume = player.playbackState === MediaPlayer.PlayingState
        if (resume) player.pause()
        noteAt = Math.floor(player.position); editing = -1; noteText.text = ""
        noteText.forceActiveFocus()
    }
    function editNote(row) {
        editing = row.id; noteAt = row.ms; noteText.text = row.text; resume = false
        noteText.forceActiveFocus()
    }
    function saveNote() {
        let text = noteText.text.trim()
        if (editing === -1) { if (text && library.addMark("note", fid, noteAt, text)) said("Note saved at "+timeText(noteAt)) }
        else if (editing > 0) library.editNote(editing, text)      // empty text deletes the note
        cancelNote(); refresh()
    }
    function cancelNote() {
        editing = 0; noteText.text = ""
        if (noteText.activeFocus) panel.forceActiveFocus()     // a hidden editor must not keep the keyboard
        if (resume && player) player.play()
        resume = false
    }

    ColumnLayout {
        anchors { fill:parent; margins:14 }
        spacing:10
        RowLayout {
            Caption { text:"BOOKMARKS AND NOTES"; color:mint; font.weight:700; font.letterSpacing:1.4; font.pixelSize:12; Layout.fillWidth:true }
            IconBtn { symbol:"\uE711"; hint:"Close"; onClicked:panel.visible=false }
        }
        RowLayout {
            visible:panel.editing===0
            ActionButton { objectName:"addBookmark"; text:"Bookmark  (B)"; onClicked:panel.bookmark() }
            ActionButton { objectName:"addNote"; text:"Note  (Shift+N)"; onClicked:panel.startNote() }
        }
        ColumnLayout {
            visible:panel.editing!==0; Layout.fillWidth:true; spacing:8
            Caption { text:(panel.editing===-1?"New note at ":"Note at ")+timeText(panel.noteAt); color:"white" }
            ScrollView {
                Layout.fillWidth:true; Layout.preferredHeight:110
                TextArea {
                    id:noteText; objectName:"noteText"
                    wrapMode:TextEdit.Wrap; placeholderText:"Write a note"; textFormat:TextEdit.PlainText
                    Keys.onPressed:(e)=>{
                        if ((e.key===Qt.Key_Return || e.key===Qt.Key_Enter) && (e.modifiers & Qt.ControlModifier)) { panel.saveNote(); e.accepted=true }
                        else if (e.key===Qt.Key_Escape) { panel.cancelNote(); e.accepted=true }
                    }
                }
            }
            RowLayout {
                Primary { objectName:"saveNote"; text:"Save  (Ctrl+Enter)"; onClicked:panel.saveNote() }
                ActionButton { text:"Cancel"; onClicked:panel.cancelNote() }
            }
        }
        Caption {
            visible:!panel.rows.length && panel.editing===0
            Layout.fillWidth:true; wrapMode:Text.Wrap
            text:"Nothing here yet. Bookmarks and notes are saved in Luma, never in the video."
        }
        ListView {
            id:list; objectName:"marksList"
            Layout.fillWidth:true; Layout.fillHeight:true; clip:true; spacing:4
            model:panel.rows
            delegate:Rectangle {
                id:row
                required property var modelData
                width:ListView.view.width; height:rowCol.implicitHeight+14; radius:8
                color:hover.hovered?"#1b2433":"transparent"
                HoverHandler { id:hover }
                TapHandler { onTapped:{ panel.player.position=row.modelData.ms; panel.player.play() } }
                RowLayout {
                    id:rowCol; anchors { left:parent.left; right:parent.right; verticalCenter:parent.verticalCenter; margins:8 }
                    spacing:8
                    Glyph { text:row.modelData.kind==="note"?"\uE70B":"\uE734"; color:mint; Layout.alignment:Qt.AlignTop; Layout.preferredWidth:24 }
                    ColumnLayout {
                        Layout.fillWidth:true; spacing:2
                        Caption { text:row.modelData.time+(row.modelData.kind==="note"?"":"   ·   Bookmark"); color:mint; font.weight:600; Layout.fillWidth:true }
                        Label {
                            visible:!!row.modelData.text; Layout.fillWidth:true
                            text:row.modelData.text; color:"#e6ebf2"; wrapMode:Text.Wrap; textFormat:Text.PlainText; maximumLineCount:6; elide:Text.ElideRight
                        }
                    }
                    IconBtn { visible:row.modelData.kind==="note"; symbol:"\uE70F"; hint:"Edit note"; onClicked:panel.editNote(row.modelData) }
                    IconBtn {
                        objectName:"deleteMark"; symbol:"\uE74D"; hint:row.modelData.kind==="note"?"Delete note":"Delete bookmark"
                        onClicked:{ library.deleteMark(row.modelData.kind, row.modelData.id); panel.refresh() }
                    }
                }
            }
        }
    }
}
