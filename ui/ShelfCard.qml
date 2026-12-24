import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

ItemDelegate {
    id:card
    required property var modelData
    required property int index
    required property var rows
    required property real w
    required property real coverH
    readonly property int kind:names.indexOf(modelData.section)
    width:w; height:coverH+52; padding:0; hoverEnabled:true
    Accessible.name:modelData.title
    property string thumb:kind===1 || kind===3?library.thumb(modelData.fid):""
    Connections { target:library; function onThumbReady(fid, url) { if (card.modelData && fid===card.modelData.fid) card.thumb=url } }
    onHoveredChanged:if(hovered)hot=modelData.fid||"";else if(hot===modelData.fid)hot=""
    onClicked:openIn(rows, index)
    TapHandler { acceptedButtons:Qt.RightButton; onTapped:(p)=>cardMenu.showFor(card.rows,card.index,card,p.position.x,p.position.y) }
    background:Item {}
    contentItem:Item {
        Rectangle {
            id:face; width:parent.width; height:card.coverH; radius:12; clip:true
            scale:card.hovered && motion?1.04:1
            Behavior on scale { NumberAnimation { duration:180; easing.type:Easing.OutCubic } }
            border.width:card.visualFocus?2:0; border.color:mint
            gradient:Gradient { orientation:Gradient.Horizontal; GradientStop {position:0;color:Qt.darker(tones[Math.max(0,card.kind)],3.7)} GradientStop {position:1;color:"#171f32"} }
            Glyph { anchors.centerIn:parent; text:glyphs[Math.max(0,card.kind)]; font.pixelSize:34; color:tones[Math.max(0,card.kind)] }
            Loader { anchors.fill:parent; active:card.kind===2; sourceComponent:Component { Sleeve { track:card.modelData } } }
            Image {
                id:still; anchors.fill:parent; source:card.thumb; asynchronous:true; fillMode:Image.PreserveAspectCrop
                opacity:status===Image.Ready?1:0
                Behavior on opacity { NumberAnimation { duration:fx(260) } }
            }
            Rectangle {   // play affordance on hover
                visible:(card.kind===1 || card.kind===2) && card.hovered
                anchors.centerIn:parent; width:48; height:48; radius:24; color:Qt.alpha(mint,0.95)
                Glyph { anchors.centerIn:parent; anchors.horizontalCenterOffset:2; text:"\uE768"; font.pixelSize:18; color:"#10200f" }
            }
            Favorite { visible:!!card.modelData.fav; anchors { top:parent.top; left:parent.left; margins:8 } }
            Progress { value:card.modelData.progress||0 }
        }
        Column {
            y:card.coverH+8; width:parent.width; spacing:2
            Label { width:parent.width; text:card.modelData.title; elide:Text.ElideRight; font.weight:600; textFormat:Text.PlainText }
            Caption {
                width:parent.width
                text:card.modelData.courseLine?card.modelData.courseLine
                    :card.modelData.progress>0?Math.round(card.modelData.progress*100)+(card.modelData.section==="Documents"?"% read":"% watched")
                    :card.kind===2?(card.modelData.folder||"").split(/[\\/]/).pop()
                    :card.modelData.label+"   ·   "+Qt.formatDate(new Date(card.modelData.modified*1000),"dd MMM yyyy")
            }
        }
    }
}
