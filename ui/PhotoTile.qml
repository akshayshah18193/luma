import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

ItemDelegate {
    id:photoTile
    required property var modelData
    required property real size
    width:size; height:size; padding:2; hoverEnabled:true
    Accessible.name:modelData.title
    property string thumb:library.thumb(modelData.fid)
    Connections { target:library; function onThumbReady(fid, url) { if (photoTile.modelData && fid===photoTile.modelData.fid) photoTile.thumb=url } }
    onClicked:openResult(modelData.n)
    TapHandler {
        acceptedButtons:Qt.RightButton
        onTapped:(p)=>{ let w=library.resultWindow(photoTile.modelData.n,1); cardMenu.showFor(w.rows,0,photoTile,p.position.x,p.position.y) }
    }
    background:Item {}
    contentItem:Rectangle {
        color:"#1a2130"; clip:true; radius:photoTile.hovered?10:3
        Behavior on radius { NumberAnimation { duration:fx(160) } }
        Glyph { anchors.centerIn:parent; text:glyphs[3]; color:"#3c4a60"; font.pixelSize:26 }
        Image {
            anchors.fill:parent; source:photoTile.thumb; asynchronous:true; fillMode:Image.PreserveAspectCrop
            scale:photoTile.hovered && motion?1.06:1
            Behavior on scale { NumberAnimation { duration:220; easing.type:Easing.OutCubic } }
            opacity:status===Image.Ready?1:0
            Behavior on opacity { NumberAnimation { duration:fx(240) } }
        }
        border.width:photoTile.visualFocus?2:0; border.color:mint
    }
}
