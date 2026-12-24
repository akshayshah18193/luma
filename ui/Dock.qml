import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Rectangle {
    id:dock; color:"#141b25"; height:song.fid?94:0; visible:height>0
    anchors { bottom:parent.bottom; left:parent.left; right:parent.right }
    RowLayout {
        anchors.fill:parent; anchors.margins:16
        Sleeve { track:song; Layout.preferredWidth:60; Layout.preferredHeight:60 }
        ColumnLayout {
            Layout.preferredWidth:win.width*.18; Layout.maximumWidth:win.width*.18
            Caption { Layout.fillWidth:true; text:song.title||""; color:"white"; font.weight:600 }
            Caption { Layout.fillWidth:true; text:song.artist||(song.folder||"").split(/[\\/]/).pop() }
        }
        IconBtn {
            symbol:song.fav?"\uEB52":"\uEB51"; hint:song.fav?"Remove from Favorites  (L)":"Add to Favorites  (L)"
            contentItem:Glyph { text:parent.symbol; color:song.fav?"#ff6b8b":"#f5f7fa"; horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter }
            onClicked:toggleFavorite(song)
        }
        Bars { visible:!compact; Layout.preferredWidth:44; Layout.preferredHeight:30 }
        IconBtn {
            symbol:"\uE8B1"; hint:shuffleOn?"Shuffle on  (S)":"Shuffle off  (S)"
            contentItem:Glyph { text:parent.symbol; color:shuffleOn?mint:muted; horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter }
            onClicked:setShuffle(!shuffleOn)
        }
        IconBtn { symbol:"\uE892"; hint:"Previous  (Ctrl+Left)"; onClicked:previousTrack() }
        Transport { Layout.fillWidth:true; player:audio }
        IconBtn { symbol:"\uE893"; hint:"Next  (Ctrl+Right)"; onClicked:nextTrack(false) }
        IconBtn {
            symbol:repeatMode===2?"\uE8ED":"\uE8EE"; hint:["Repeat off","Repeat all","Repeat one"][repeatMode]+"  (R)"
            contentItem:Glyph { text:parent.symbol; color:repeatMode?mint:muted; horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter }
            onClicked:cycleRepeat()
        }
        IconBtn { visible:!compact; symbol:"\uE90B"; hint:"Up next  (Q)"; onClicked:queuePanel.open() }
        IconBtn {
            id:sleepButton; objectName:"sleepButton"
            symbol:"\uE708"; hint:"Sleep timer"
            contentItem:Glyph { text:parent.symbol; color:sleepUntil||sleepAtEnd?mint:muted; horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter }
            onClicked:sleepMenu.popup(sleepButton, 0, -sleepMenu.implicitHeight)
            Menu {
                id:sleepMenu
                MenuItem { text:"15 minutes"; onTriggered:setSleep(15) }
                MenuItem { text:"30 minutes"; onTriggered:setSleep(30) }
                MenuItem { text:"60 minutes"; onTriggered:setSleep(60) }
                MenuItem { text:"End of this track"; onTriggered:setSleep(-1) }
                MenuSeparator {}
                MenuItem { text:"Off"; enabled:!!sleepUntil || sleepAtEnd; onTriggered:setSleep(0) }
            }
        }
        Caption {
            objectName:"sleepLeft"; visible:!!sleepUntil || sleepAtEnd; color:mint
            text:sleepAtEnd?"End of track":timeText(sleepLeft)
        }
        ActionButton { text:"EQ"; implicitWidth:64; enabled:hasEQ; onClicked:eq.open(); ToolTip.visible:hovered; ToolTip.text:hasEQ?"Equalizer":"Requires a 48 kHz stereo output" }
        IconBtn { symbol:"\uE711"; hint:"Stop"; onClicked:closeAudio() }
    }
}
