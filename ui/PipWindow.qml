import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtMultimedia

// Picture-in-picture: a small frameless window that stays on top and shows the same player as the viewer,
// so the video keeps playing while the library is browsed. Drag it anywhere; its controls appear on hover.
Window {
    id:pip; objectName:"pipWindow"
    property var player
    property string label:""
    readonly property alias output:out
    signal back()
    signal dismissed()

    flags:Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    width:420; height:236
    minimumWidth:240; minimumHeight:135
    color:"black"
    title:"Luma — " + pip.label

    function place() {
        x = Screen.desktopAvailableWidth - width - 24
        y = Screen.desktopAvailableHeight - height - 24
    }

    VideoOutput { id:out; anchors.fill:parent }
    HoverHandler { id:hover }
    DragHandler { target:null; onActiveChanged:if (active) pip.startSystemMove() }
    TapHandler { onDoubleTapped:pip.back() }

    Rectangle {
        anchors.fill:parent
        color:"#80000000"
        visible:hover.hovered || !player || player.playbackState!==MediaPlayer.PlayingState
        Label {
            anchors { left:parent.left; right:parent.right; top:parent.top; margins:10 }
            text:pip.label; elide:Text.ElideRight; color:"white"; font.pixelSize:13; font.weight:600
            textFormat:Text.PlainText
        }
        Row {
            anchors.centerIn:parent; spacing:14
            IconBtn {
                objectName:"pipPlay"
                symbol:player && player.playbackState===MediaPlayer.PlayingState?"\uE769":"\uE768"
                hint:player && player.playbackState===MediaPlayer.PlayingState?"Pause":"Play"
                onClicked:player.playbackState===MediaPlayer.PlayingState?player.pause():player.play()
            }
            IconBtn { objectName:"pipBack"; symbol:"\uE8A7"; hint:"Back to Luma"; onClicked:pip.back() }
            IconBtn { objectName:"pipClose"; symbol:"\uE711"; hint:"Close"; onClicked:pip.dismissed() }
        }
        Rectangle {   // progress
            anchors { left:parent.left; right:parent.right; bottom:parent.bottom }
            height:3; color:"#40ffffff"
            Rectangle { height:parent.height; color:"#a5ff79"; width:player && player.duration>0?parent.width*player.position/player.duration:0 }
        }
    }
}
