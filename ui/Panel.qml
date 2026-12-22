import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Dialog {
    parent:Overlay.overlay; anchors.centerIn:parent; modal:true
    width:Math.min(win.width-64,650)
    background:Rectangle { radius:20; color:"#181d27"; border.color:"#334054" }
    Overlay.modal:Rectangle {color:"#b0000309"}
}
