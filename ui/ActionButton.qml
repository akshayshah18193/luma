import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Button {
    font.capitalization: Font.MixedCase
    font.weight: Font.DemiBold
    leftPadding: 18; rightPadding: 18
    background: Rectangle {
        implicitHeight:40; implicitWidth:80; radius:20
        color:parent.highlighted?mint:parent.hovered?"#354152":"#242d3c"
        Behavior on color { ColorAnimation { duration:fx(160) } }
        border.color:parent.visualFocus?"white":"transparent"
        opacity:parent.enabled?1:0.45
    }
    contentItem:Label {
        text:parent.text; textFormat:Text.PlainText; elide:Text.ElideRight
        horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter
        color:parent.highlighted?"#10200f":"#f5f7fa"; font:parent.font
    }
}
