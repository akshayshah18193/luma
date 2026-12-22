import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects
import ".."

Item {
    id:heroRoot
    width:shelfView.width; height:hero.height+26
    readonly property var resume:(shelves.find(s=>s.key==="continue")||{rows:[]}).rows[0]
    Rectangle {
        id:hero; width:parent.width; height:compact?220:282; radius:22; clip:true
        gradient:Gradient {
            orientation:Gradient.Horizontal
            GradientStop { position:0; color:"#14202a" }
            GradientStop { position:0.55; color:"#10141c" }
            GradientStop { position:1; color:"#0c1018" }
        }
        border.color:"#1f2a38"
        Loader {
            id:art
            anchors { right:parent.right; top:parent.top; bottom:parent.bottom }
            width:parent.width*0.56
            active:!compact && homeRows && !viewer.opened
            property bool running:motion && win.active && homeRows
            sourceComponent:can3d && rowsModel.count>0 ? cityArt : orbitArt
            opacity:status===Loader.Ready?1:0
            Behavior on opacity { NumberAnimation { duration:fx(500) } }
            Component {
                id:cityArt
                City {
                    rows:rowsModel; names:win.names; tones:win.tones; hot:win.hot
                    moving:art.running; animate:motion
                    onOpened:i=>openAt(i)
                    onPointed:f=>hot=f
                }
            }
            Component { id:orbitArt; Orbit { moving:art.running } }
        }
        Rectangle {   // fade the art into the text side
            anchors { top:parent.top; bottom:parent.bottom }
            x:art.x-2; width:150; visible:art.active
            gradient:Gradient { orientation:Gradient.Horizontal; GradientStop { position:0; color:"#10161f" } GradientStop { position:1; color:"transparent" } }
        }
        ColumnLayout {
            anchors { left:parent.left; verticalCenter:parent.verticalCenter; leftMargin:compact?22:38 }
            width:Math.min(parent.width*(art.active?0.5:0.9), 520)
            spacing:8
            Caption { text:greeting(); color:mint; font.letterSpacing:1.6; font.weight:600; font.pixelSize:12 }
            Label {
                Layout.fillWidth:true; wrapMode:Text.Wrap; maximumLineCount:2; elide:Text.ElideRight
                textFormat:Text.PlainText; font.pixelSize:compact?26:34; font.weight:700; font.letterSpacing:-0.8
                text:!loaded?"":!info.roots.length?"Everything you own, in one place":heroRoot.resume?"Continue  "+heroRoot.resume.title:"Your library"
            }
            Caption {
                Layout.fillWidth:true; wrapMode:Text.Wrap; maximumLineCount:2
                text:!loaded?"":!info.roots.length?"Add a folder. Luma indexes it on this PC and never moves or changes your files."
                    :["Videos","Music","Pictures","Documents"].map(n=>(info.counts[n]||0)+" "+n.toLowerCase()).join("   ·   ")
            }
            Item { Layout.preferredHeight:6 }
            Flow {
                Layout.fillWidth:true; spacing:8
                Primary {
                    visible:!!heroRoot.resume
                    text:"\uE768   Resume"; onClicked:{let s=shelves.find(x=>x.key==="continue"); openIn(s.rows,0)}
                }
                ActionButton {
                    visible:(info.counts.Music||0)>0
                    text:"Shuffle music"
                    highlighted:!heroRoot.resume
                    onClicked:{shuffleOn=true; playAt(library.enqueueSection(true))}
                }
                ActionButton { visible:info.roots.length>0; text:"Browse all files"; onClicked:goFiltered("Home","",0) }
                Primary { visible:loaded && !info.roots.length; text:"+   Add a folder"; onClicked:picker.open() }
            }
        }
    }
}
