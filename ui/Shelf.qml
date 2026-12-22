import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Column {
    id:shelf
    required property var modelData
    required property int index
    readonly property string kind:modelData.kind
    readonly property real cardW:kind==="video"?(compact?220:268):kind==="doc"?212:kind==="mixed"?208:176
    readonly property real coverH:kind==="video"?cardW*0.5625:kind==="doc"?118:kind==="mixed"?cardW*0.66:cardW
    width:ListView.view?ListView.view.width:0
    spacing:10
    RowLayout {
        width:parent.width
        Column {
            Layout.fillWidth:true; spacing:1
            Label { text:shelf.modelData.title; font.pixelSize:20; font.weight:700; textFormat:Text.PlainText }
            Caption { text:shelf.modelData.subtitle+"   ·   "+shelf.modelData.rows.length }
        }
        IconBtn { symbol:"\uE76B"; hint:"Scroll left"; visible:strip.contentWidth>strip.width; enabled:!strip.atXBeginning; onClicked:strip.page(-1) }
        IconBtn { symbol:"\uE76C"; hint:"Scroll right"; visible:strip.contentWidth>strip.width; enabled:!strip.atXEnd; onClicked:strip.page(1) }
        ActionButton { text:"See all"; onClicked:goFiltered(shelf.modelData.section, shelf.modelData.filter, shelf.modelData.key==="added"?9:0) }
    }
    ListView {
        id:strip
        width:parent.width; height:shelf.coverH+58
        orientation:ListView.Horizontal; spacing:14; clip:true
        boundsBehavior:Flickable.StopAtBounds; cacheBuffer:600; reuseItems:true
        model:shelf.modelData.rows
        Accessible.name:shelf.modelData.title
        function page(d) {
            pager.to = Math.max(originX, Math.min(originX+contentWidth-width, contentX + d*width*0.85))
            pager.restart()
        }
        NumberAnimation { id:pager; target:strip; property:"contentX"; duration:fx(420); easing.type:Easing.OutCubic }
        // Vertical wheel scrolls the page; horizontal wheel or touchpad swipes scroll the row.
        WheelHandler {
            target:null
            onWheel:event=>{
                if (Math.abs(event.angleDelta.x) > Math.abs(event.angleDelta.y))
                    strip.contentX = Math.max(strip.originX, Math.min(strip.originX+strip.contentWidth-strip.width, strip.contentX - event.angleDelta.x))
                else shelfView.scrollBy(event.angleDelta.y)
            }
        }
        delegate:ShelfCard { rows:shelf.modelData.rows; w:shelf.cardW; coverH:shelf.coverH }
    }
}
