import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

RowLayout {
    spacing:0
    IconBtn {
        symbol:silent || volume===0?"\uE74F":volume<0.5?"\uE993":"\uE767"
        hint:silent?"Unmute  (M)":"Mute  (M)"
        onClicked:silent=!silent
    }
    Slider {
        visible:!compact; Layout.preferredWidth:96
        from:0; to:1; value:silent?0:volume; Accessible.name:"Volume"
        onMoved:{volume=value; silent=false}
    }
}
