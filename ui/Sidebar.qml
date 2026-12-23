import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Rectangle {
    id: side
    width: compact ? 76 : 218
    Behavior on width { NumberAnimation { duration:fx(220); easing.type:Easing.OutCubic } }
    clip: true
    color: "#10141c"
    anchors { top:parent.top; bottom: dock.top; left:parent.left }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 12; spacing: 6
        RowLayout {
            Layout.preferredHeight: 66
            IconBtn { symbol:"\uE700"; hint:"Toggle sidebar"; onClicked: collapsed=!collapsed }
            Label { visible: !compact; text:"Luma"; color:mint; font.pixelSize:29; font.weight:700; font.letterSpacing:-1 }
        }
        Caption { visible: !compact; text:"LIBRARY"; font.letterSpacing:2; Layout.leftMargin:16; Layout.bottomMargin:8 }
        Repeater {
            model: names
            delegate: ToolButton {
                id: nav
                required property int index
                required property string modelData
                Layout.fillWidth:true; Layout.preferredHeight:48
                Accessible.name:modelData
                ToolTip.visible: compact && hovered; ToolTip.text:modelData
                onClicked: go(index)
                background: Rectangle {
                    radius:24; color:page===nav.index?"#253a2b":nav.hovered?"#202731":"transparent"
                    border.color:nav.visualFocus?mint:"transparent"
                }
                contentItem: RowLayout {
                    spacing:14
                    Glyph { Layout.leftMargin:compact?0:12; Layout.alignment:Qt.AlignCenter; text:glyphs[nav.index]; color:page===nav.index?mint:muted }
                    Label { visible:!compact; Layout.fillWidth:true; text:nav.modelData; color:page===nav.index?mint:"#e2e6ef"; font.weight:600 }
                    Caption { visible:!compact && nav.index>0; text:info.counts[nav.modelData] || "0"; Layout.rightMargin:10 }
                }
            }
        }
        Item { Layout.fillHeight:true }
        Switch { visible:!compact; checked:motion; text:"Motion"; onToggled: motion=checked }
        ToolButton {
            Layout.fillWidth:true
            text:compact?"+":"+   Manage folders"; font.capitalization:Font.MixedCase
            Accessible.name:"Manage folders"; onClicked:sources.open()
        }
        Caption { visible:!compact; text:"●   Offline    /    v"+appVersion; color:mint; Layout.leftMargin:16; Layout.bottomMargin:14 }
    }
}
