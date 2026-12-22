import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Panel {
    id:eq; objectName:"eq"; title:"Equalizer"
    width:Math.min(540,win.width-50)
    contentItem:ColumnLayout {
        spacing:12
        RowLayout {
            Sleeve { track:song; Layout.preferredWidth:62; Layout.preferredHeight:62 }
            ColumnLayout {
                Layout.fillWidth:true
                Caption { text:song.title||"No track"; color:"white"; font.pixelSize:16; Layout.fillWidth:true }
                Caption { text:"Live audio   /   ±9 dB" }
            }
            Bars { Layout.preferredHeight:34; Layout.preferredWidth:36 }
        }
        RowLayout {
            Layout.fillWidth:true
            Repeater {
                model:["80 Hz","250 Hz","1 kHz","4 kHz","12 kHz"]
                ColumnLayout {
                    required property int index
                    required property string modelData
                    Layout.fillWidth:true; Layout.preferredWidth:90
                    Caption { Layout.alignment:Qt.AlignHCenter; color:mint; text:(gains[index]>0?"+":"")+gains[index] }
                    Slider {
                        Layout.alignment:Qt.AlignHCenter; Layout.preferredHeight:Math.min(win.height*.28,185)
                        orientation:Qt.Vertical; from:-9; to:9; stepSize:1; snapMode:Slider.SnapAlways
                        value:gains[index]; Accessible.name:modelData
                        onMoved:{let g=gains.slice();g[index]=Math.round(value);setGains(g)}
                    }
                    Caption { Layout.alignment:Qt.AlignHCenter; text:modelData }
                }
            }
        }
        RowLayout {
            ActionButton { text:"Flat"; onClicked:setGains([0,0,0,0,0]) }
            ActionButton { text:"Bass"; onClicked:setGains([5,2,0,-1,0]) }
            ActionButton { text:"Voice"; onClicked:setGains([-3,-1,3,2,0]) }
            Item { Layout.fillWidth:true }
            Primary { text:"Done"; onClicked:eq.close() }
        }
    }
}
