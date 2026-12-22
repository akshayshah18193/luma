import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Rectangle {
    property string name:""
    readonly property int seed:{ let h=0; for (let k=0;k<name.length;k++) h=(h*31+name.charCodeAt(k))%3600; return h }
    radius:width/2
    gradient:Gradient {
        GradientStop { position:0; color:Qt.hsla((seed%360)/360,0.55,0.42,1) }
        GradientStop { position:1; color:Qt.hsla(((seed+40)%360)/360,0.6,0.22,1) }
    }
    Label {
        anchors.centerIn:parent
        text:name.split(/\s+/).filter(w=>w).slice(0,2).map(w=>w[0].toUpperCase()).join("")
        font.pixelSize:parent.width*0.3; font.weight:700; color:"white"
    }
}
