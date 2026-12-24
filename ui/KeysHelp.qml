import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Panel {
    id:keysHelp; objectName:"keysHelp"; title:"Keyboard shortcuts"
    width:Math.min(win.width-64,560)
    contentItem:ColumnLayout {
        spacing:7
        Repeater {
            model:[["/   or   Ctrl+F","Search"],
                   ["Down   or   Enter","Move from search to results"],
                   ["Arrows   then   Enter","Browse and open"],
                   ["Menu key   or   right-click","File actions"],
                   ["Ctrl+1  to  Ctrl+5","Home, Videos, Music, Pictures, Documents"],
                   ["Space   or   K","Play or pause"],
                   ["Ctrl+Left   /   Ctrl+Right","Previous or next track"],
                   ["Ctrl+Up   /   Ctrl+Down","Volume"],
                   ["M","Mute"],
                   ["L","Favorite the open file or the playing song"],
                   ["S   /   R   /   Q","Shuffle, repeat, up next"],
                   ["F   or   double-click","Fullscreen video"],
                   ["[   /   ]","Video speed"],
                   ["N","Next video, episode or lesson"],
                   ["B   /   Shift+N","Bookmark, or a note at the current time"],
                   ["P","Picture in picture (video), slideshow (pictures)"],
                   ["R   /   I","Rotate view, photo details"],
                   ["Left   /   Right","Seek video 10 s, or previous and next picture"],
                   ["Esc","Clear search, leave fullscreen or close the viewer"],
                   ["F5","Rescan folders"],
                   ["F1   or   ?","Show this list"]]
            delegate:RowLayout {
                required property var modelData
                spacing:18
                Label { text:modelData[0]; color:mint; font.weight:600; Layout.preferredWidth:210; textFormat:Text.PlainText }
                Caption { text:modelData[1]; Layout.fillWidth:true; color:"#e2e6ef" }
            }
        }
        Primary { Layout.alignment:Qt.AlignRight; Layout.topMargin:8; text:"Done"; onClicked:keysHelp.close() }
    }
}
