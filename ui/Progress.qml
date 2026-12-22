import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Rectangle {
    property real value:0
    visible:value>0.005
    anchors { left:parent.left; right:parent.right; bottom:parent.bottom }
    height:4; color:"#80000000"
    Rectangle { width:parent.width*Math.min(1,parent.value); height:parent.height; color:"#ff4d6d" }
}
