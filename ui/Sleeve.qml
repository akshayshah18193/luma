import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Rectangle {
    id:sleeve
    required property var track
    property bool active: !!track.fid && track.fid===song.fid
    readonly property int seed: parseInt((track.fid||"00").slice(0,4),16)
    readonly property color tint: Qt.hsla((seed%360)/360,0.79,0.68,1)
    radius:10; clip:true
    gradient:Gradient {
        orientation:Gradient.Horizontal
        GradientStop { position:0; color:Qt.darker(sleeve.tint,2.6) }
        GradientStop { position:1; color:"#111524" }
    }
    Item {
        anchors.centerIn:parent; width:Math.min(parent.width,parent.height)*0.83; height:width
        rotation:sleeve.seed%70-35
        Repeater {
            model:10
            Rectangle {
                required property int index
                anchors.centerIn:parent
                width:parent.width*(1-index*.064); height:width; radius:width/2
                color:index===0?"#11141f":"transparent"
                border.width:1; border.color:Qt.alpha(sleeve.tint,.15+index*.03)
            }
        }
        Rectangle {
            anchors.centerIn:parent
            width:parent.width*.4; height:width; radius:width/2; color:sleeve.tint
            Rectangle { anchors.centerIn:parent; width:parent.width*.21; height:width; radius:width/2; color:"#11141f" }
        }
        Rectangle {
            width:parent.width*.42; height:2; color:sleeve.tint
            x:parent.width*.64; y:parent.height*.5
        }
    }
    Image {
        anchors.fill:parent; fillMode:Image.PreserveAspectCrop; sourceSize.width:512; asynchronous:true
        source:sleeve.active && artwork?artwork:sleeve.track.art?sleeve.track.art:sleeve.track.folder?library.cover(sleeve.track.folder):""
    }
}
