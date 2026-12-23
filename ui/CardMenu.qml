import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Menu {
    id:cardMenu; objectName:"cardMenu"
    property int index:-1
    property var row:({})
    property var rows:[]
    property bool fav:false
    property var course:({})
    function show(i, item, x, y) { showFor(result.rows, i, item, x, y) }
    function showFor(list, i, item, x, y) {
        rows=list; index=i; row=list[i]||({}); fav=library.isFavorite(row.fid||"")
        course=row.section==="Videos"?library.courseOf(row.fid||""):({})
        popup(item, x, y)
    }
    MenuItem {
        text:cardMenu.row.section==="Music" && cardMenu.rows===result.rows?"Details and playlists":"Open"
        onTriggered:cardMenu.rows===result.rows?openAt(cardMenu.index):openIn(cardMenu.rows,cardMenu.index)
    }
    MenuItem {
        text:"Play"; visible:cardMenu.row.section==="Music"; height:visible?implicitHeight:0
        onTriggered:{
            shuffleOn=false
            if (cardMenu.rows===result.rows) playAt(library.enqueue(false,cardMenu.index))
            else playAt(library.enqueueList(cardMenu.rows.map(r=>r.fid),cardMenu.index,false))
        }
    }
    MenuItem { text:cardMenu.fav?"Remove from Favorites":"Add to Favorites"; onTriggered:toggleFavorite(cardMenu.row) }
    MenuItem {
        text:"Mark as watched"; visible:cardMenu.row.section==="Videos"; height:visible?implicitHeight:0
        onTriggered:{ library.setWatched(cardMenu.row.fid||"", true); refreshAfterWatched() }
    }
    MenuItem {
        text:"Mark as not watched"; visible:cardMenu.row.section==="Videos"; height:visible?implicitHeight:0
        onTriggered:{ library.setWatched(cardMenu.row.fid||"", false); refreshAfterWatched() }
    }
    MenuItem {
        objectName:"openCourseItem"
        text:"Open course"; visible:!!cardMenu.course.id; height:visible?implicitHeight:0
        onTriggered:openCourse(cardMenu.course.id)
    }
    MenuItem {
        objectName:"makeCourseItem"
        text:"Make this folder a course"; visible:cardMenu.row.section==="Videos" && !cardMenu.course.id; height:visible?implicitHeight:0
        onTriggered:{
            let e=library.courseChange("make", cardMenu.row.folder||"", "")
            if (e) notice(e)
            else { let c=library.courseOf(cardMenu.row.fid||""); if (c.id) openCourse(c.id); notice("Course made. Not a course undoes it.") }
        }
    }
    Menu {
        id:folderLabels; objectName:"folderLabelMenu"
        title:"Label this folder"
        enabled:cardMenu.row.section==="Videos" || cardMenu.row.section==="Pictures"
        readonly property string current:enabled?library.folderRule(cardMenu.row.folder||""):""
        Repeater {
            model:folderLabels.enabled?(info.sections[cardMenu.row.section]||[]).concat(["Automatic"]):[]
            MenuItem {
                required property var modelData
                text:modelData; checkable:true
                checked:modelData==="Automatic"?!folderLabels.current:folderLabels.current===modelData
                onTriggered:labelFolder(cardMenu.row.folder||"", modelData==="Automatic"?"":modelData)
            }
        }
    }
    MenuSeparator {}
    MenuItem { text:"Show in File Explorer"; onTriggered:{let e=library.reveal(cardMenu.row.fid||""); if(e)notice(e)} }
    MenuItem { text:"Copy path"; onTriggered:{library.copy(cardMenu.row.path||""); notice("Path copied")} }
    MenuItem {
        text:"Leave this folder out"; enabled:!scan.busy && !!cardMenu.row.folder
        onTriggered:if (change("exclude", cardMenu.row.folder||"")) notice("Folder left out. Include it again from Folders.")
    }
}
