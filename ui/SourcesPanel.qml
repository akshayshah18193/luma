import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Panel {
    id:sources; objectName:"sources"; title:"Manage folders"
    readonly property bool typing: pathField.activeFocus
    property var thumbInfo:({count:0, bytes:0})
    onOpened:thumbInfo=library.thumbUsage()
    contentItem: ColumnLayout {
        spacing:10
        Caption {
            Layout.fillWidth:true; wrapMode:Text.Wrap
            text:"Include subfolders. Removing a folder leaves originals in place. Folders marked Live update by themselves when files change; other drives update on rescan."
        }
        RowLayout {
            TextField { id:pathField; Layout.fillWidth:true; placeholderText:"Enter a local path" }
            ActionButton { text:"Add"; enabled:!!pathField.text && !scan.busy; onClicked:if(change("add",pathField.text))pathField.clear() }
            Primary { text:"Browse"; enabled:!scan.busy; onClicked:picker.open() }
        }
        Caption {
            visible:!scan.busy; Layout.fillWidth:true; wrapMode:Text.Wrap
            text:scan.scanned?"Last scan "+Qt.formatDateTime(new Date(scan.scanned*1000),"dd MMM yyyy  hh:mm")+"   ·   "+(scan.count||0)+" files in "+(scan.folders||0)+" folders   ·   "+(scan.seconds||0)+" s\n"+(scan.added||0)+" new   ·   "+(scan.changed||0)+" changed   ·   "+(scan.removed||0)+" removed"+(scan.retained?"   ·   "+scan.retained+" kept from unreachable folders":""):"Not scanned yet"
        }
        ListView {
            Layout.fillWidth:true; Layout.preferredHeight:Math.min(contentHeight,win.height*0.46); clip:true
            model:info.roots
            delegate:RowLayout {
                width:ListView.view.width
                Caption { Layout.fillWidth:true; text:modelData.path; elide:Text.ElideMiddle }
                Caption {
                    text:(modelData.online?(modelData.watched?"Live   ·   ":""):"Offline   ·   ")+modelData.files+(modelData.files===1?" item":" items")+(modelData.online?"":" kept")
                    color:modelData.online?win.muted:"#ffc486"
                }
                ActionButton { text:"Remove"; enabled:!scan.busy; onClicked:change("remove",modelData.path) }
            }
            ScrollBar.vertical:ScrollBar {}
        }
        RowLayout {
            Layout.fillWidth:true; visible:info.roots.length>0
            Caption {
                Layout.fillWidth:true; wrapMode:Text.Wrap
                text:info.exclude.length?"Left out   ·   "+info.exclude.length+(info.exclude.length===1?" folder":" folders")
                    :"Leave out subfolders you never browse, such as backups or app data. Their files stay where they are."
            }
            ActionButton { objectName:"leaveOut"; text:"Leave out a folder"; enabled:!scan.busy; onClicked:pickExclusion() }
        }
        ListView {
            objectName:"excludeList"
            Layout.fillWidth:true; Layout.preferredHeight:Math.min(contentHeight,win.height*0.2); clip:true
            visible:info.exclude.length>0
            model:info.exclude
            delegate:RowLayout {
                width:ListView.view.width
                Caption { Layout.fillWidth:true; text:modelData; elide:Text.ElideMiddle }
                ActionButton { text:"Include again"; enabled:!scan.busy; onClicked:change("include",modelData) }
            }
            ScrollBar.vertical:ScrollBar {}
        }
        RowLayout {
            Layout.fillWidth:true
            Caption {
                Layout.fillWidth:true
                text:"Thumbnails   ·   "+sources.thumbInfo.count+" cached   ·   "+sizeText(sources.thumbInfo.bytes)+" of 256 MB"
            }
            ActionButton {
                text:"Clear thumbnails"; enabled:sources.thumbInfo.count>0
                onClicked:{library.clearThumbs(); sources.thumbInfo=library.thumbUsage(); notice("Thumbnails cleared. They are recreated as you browse.")}
            }
            ActionButton { text:scan.busy?"Cancel scan":"Done"; onClicked:scan.busy?change("stop"):sources.close() }
        }
    }
}
