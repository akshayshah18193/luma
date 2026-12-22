import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

RowLayout {
    required property MediaPlayer player
    IconBtn {
        symbol:player.playing?"\uE769":"\uE768"; hint:player.playing?"Pause  (Space)":"Play  (Space)"
        onClicked:player.playing?player.pause():player.play()
    }
    Caption { text:timeText(player.position) }
    Slider {
        Layout.fillWidth:true; from:0; to:Math.max(1,player.duration); value:player.position
        Accessible.name:"Seek"; enabled:player.seekable; onMoved:{if(player===audio)library.flush();player.position=value}
    }
    Caption { text:timeText(player.duration) }
    VolumeControl {}
}
