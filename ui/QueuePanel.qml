import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Panel {
    id:queuePanel; objectName:"queuePanel"; title:"Up next"
    width:Math.min(win.width-64,520)
    property var upcoming:[]
    property int total:0
    function load() { upcoming=library.upNext(songIndex,50); total=library.queueLength() }
    onOpened:load()
    contentItem:ColumnLayout {
        spacing:10
        RowLayout {
            Sleeve { track:song; Layout.preferredWidth:52; Layout.preferredHeight:52 }
            ColumnLayout {
                Layout.fillWidth:true; spacing:1
                Caption { text:"NOW PLAYING"; color:mint; font.pixelSize:11; font.letterSpacing:1.4; font.weight:700 }
                Caption { Layout.fillWidth:true; text:song.title||""; color:"white"; font.pixelSize:15 }
            }
            Caption { text:(songIndex+1)+" of "+queuePanel.total }
        }
        ListView {
            Layout.fillWidth:true; Layout.preferredHeight:Math.min(contentHeight,win.height*0.5); clip:true
            model:queuePanel.upcoming
            delegate:ItemDelegate {
                required property var modelData
                required property int index
                width:ListView.view.width; hoverEnabled:true
                onClicked:{playAt(songIndex+1+index); queuePanel.load()}
                contentItem:RowLayout {
                    spacing:12
                    Caption { text:String(index+1); Layout.preferredWidth:22 }
                    Sleeve { track:modelData; Layout.preferredWidth:36; Layout.preferredHeight:36 }
                    Caption { Layout.fillWidth:true; text:modelData.title; color:"#e2e6ef" }
                }
            }
            ScrollBar.vertical:ScrollBar {}
        }
        Caption { visible:!queuePanel.upcoming.length; text:repeatMode===1?"End of queue. Repeat all starts it again.":"This is the last track." }
        RowLayout {
            Item { Layout.fillWidth:true }
            Primary { text:"Done"; onClicked:queuePanel.close() }
        }
    }
}
