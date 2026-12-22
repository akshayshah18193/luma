import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Panel {
    id:newList; title:"New playlist"
    readonly property bool typing: listName.activeFocus
    onOpened:{listName.clear();listName.forceActiveFocus()}
    contentItem:RowLayout {
        TextField { id:listName; Layout.fillWidth:true; placeholderText:"Playlist name"; maximumLength:100 }
        Primary { text:"Create"; onClicked:if(change("create",listName.text.trim(),viewer.opened?file.fid:""))newList.close() }
    }
}
