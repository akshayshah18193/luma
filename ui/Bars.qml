import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Row {
    spacing:3
    Repeater {
        model:5
        Rectangle {
            required property int index
            anchors.bottom:parent.bottom
            width:4; radius:2
            height:4+(parent.height-4)*(motion?levels[index]:0)
            color:index>2?"#56ddf8":mint
            Behavior on height { NumberAnimation { duration:75 } }
        }
    }
}
