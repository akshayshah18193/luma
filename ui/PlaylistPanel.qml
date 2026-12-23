import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

// Rename or delete a playlist. Deleting removes only the list; the songs stay in their folders.
Panel {
    id:listPanel; objectName:"listPanel"
    property string mode:"rename"
    property string name:""
    readonly property bool typing: newName.activeFocus
    title:mode==="rename"?"Rename playlist":"Delete playlist?"
    function ask(m, n) { mode=m; name=n; open() }
    function apply() {
        if (mode==="rename") {
            let fresh=newName.text.trim()
            if (fresh===name) { close(); return }
            let error=library.renamePlaylist(name, fresh)
            if (error) { notice(error); return }
            playlist=fresh
            notice("Playlist renamed")
        } else {
            let error=library.deletePlaylist(name)
            if (error) { notice(error); return }
            playlist=""
            notice("Playlist deleted. The songs are still in their folders.")
        }
        close()
        reload()
    }
    onOpened:{ newName.text=name; if (mode==="rename") { newName.forceActiveFocus(); newName.selectAll() } }
    contentItem:ColumnLayout {
        spacing:14
        TextField {
            id:newName; objectName:"listName"; visible:listPanel.mode==="rename"; Layout.fillWidth:true
            placeholderText:"Playlist name"; maximumLength:100; onAccepted:listPanel.apply()
            Accessible.name:"Playlist name"
        }
        Caption {
            visible:listPanel.mode==="delete"; Layout.fillWidth:true; wrapMode:Text.Wrap; elide:Text.ElideNone
            text:"\u201C"+listPanel.name+"\u201D will be removed from Luma. The songs stay in their folders."
        }
        RowLayout {
            Item { Layout.fillWidth:true }
            ActionButton { text:"Cancel"; onClicked:listPanel.close() }
            Primary { objectName:"listApply"; text:listPanel.mode==="rename"?"Rename":"Delete"; onClicked:listPanel.apply() }
        }
    }
}
