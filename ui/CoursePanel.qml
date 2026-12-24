import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

// Rename a course. The name lives in library.json; the folder keeps its own name. Empty restores it.
Panel {
    id:coursePanel; objectName:"coursePanel"
    property string root:""
    property string name:""
    readonly property bool typing: courseName.activeFocus
    title:"Rename course"
    function ask(r, n) { root=r; name=n; open() }
    function apply() {
        let error=library.courseChange("name", root, courseName.text)
        if (error) { notice(error); return }
        close()
        updateResults(true)
        refreshShelves()
    }
    onOpened:{ courseName.text=name; courseName.forceActiveFocus(); courseName.selectAll() }
    contentItem:ColumnLayout {
        spacing:14
        TextField {
            id:courseName; objectName:"courseName"; Layout.fillWidth:true
            placeholderText:"Course name"; maximumLength:120; onAccepted:coursePanel.apply()
            Accessible.name:"Course name"
        }
        Caption {
            Layout.fillWidth:true; wrapMode:Text.Wrap; elide:Text.ElideNone
            text:"Only Luma uses this name. The folder is not renamed. Leave it empty to use the folder's name."
        }
        RowLayout {
            Item { Layout.fillWidth:true }
            ActionButton { text:"Cancel"; onClicked:coursePanel.close() }
            Primary { objectName:"courseRename"; text:"Rename"; onClicked:coursePanel.apply() }
        }
    }
}
