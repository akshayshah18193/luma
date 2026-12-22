import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

ToolButton {
    required property string symbol
    required property string hint
    Accessible.name: hint
    ToolTip.visible: hovered
    ToolTip.text: hint
    contentItem: Glyph { text: parent.symbol; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
}
