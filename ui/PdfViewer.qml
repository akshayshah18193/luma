import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtQuick.Pdf
import QtQuick.Shapes

// A PDF reader: pages, zoom, outline, find with highlights, and the page you left remembered.
// Built on QtQuick.Pdf's models rather than PdfMultiPageView, which would open links in a browser:
// links stay inactive here.
Item {
    id:reader
    property url source: ""
    property string fid: ""
    property string hitText: ""          // opened from a search hit: find this text...
    property int hitPage: -1             // ...starting on this page (0-based)
    readonly property alias document: pdf
    readonly property int pageCount: pdf.pageCount
    readonly property int currentPage: pages.count ? Math.max(0, pages.indexAt(pages.width / 2, pages.contentY + pages.height / 3)) : 0
    property real zoom: 1                // 1 = page width fits the view
    readonly property real pageWidth: Math.max(120, (pages.width - 14) * zoom)
    property bool outlineShown: true
    property bool opening: false

    function goPage(n) {
        if (!pdf.pageCount) return
        pages.positionViewAtIndex(Math.max(0, Math.min(pdf.pageCount - 1, n)), ListView.Beginning)
    }
    function setZoom(z) {
        let page = currentPage
        zoom = Math.max(0.25, Math.min(5, z))
        Qt.callLater(goPage, page)
    }
    function fitPage() {
        let size = pdf.pagePointSize(currentPage)
        let height = (pages.width - 14) * size.height / Math.max(1, size.width)
        setZoom(Math.min(1, (pages.height - 12) / Math.max(1, height)))
    }
    readonly property int matchPage: finder.count ? finder.currentResultLink.page : -1
    function findNext(step) {
        if (!finder.count) return
        finder.currentResult = (finder.currentResult + step + finder.count) % finder.count
        showMatch()
    }
    function showMatch() {
        if (!finder.count) return
        finder.currentPage = finder.currentResultLink.page
        goPage(finder.currentResultLink.page)
    }
    function find() { findField.forceActiveFocus(); findField.selectAll() }
    // The last page seen of the document shown, so it can be saved even after the next one is loading.
    property string seenFid: ""
    property int seenPage: 0
    property int seenPages: 0
    function remember() {
        if (seenFid && seenPages)
            library.saveReading(seenFid, seenPage, seenPages)
    }
    onFidChanged: { saveSoon.stop(); remember(); seenFid = ""; seenPages = 0 }

    PdfDocument {
        id:pdf; objectName:"pdf"; source:reader.source
        onStatusChanged: function() {
            if (pdf.status !== PdfDocument.Ready) return
            reader.opening = true
            zoom = 1
            let start = reader.hitPage >= 0 ? reader.hitPage : library.readingAt(reader.fid)
            findField.text = reader.hitText
            Qt.callLater(function() {
                reader.goPage(start)
                reader.opening = false
                reader.seenFid = reader.fid; reader.seenPage = start; reader.seenPages = pdf.pageCount
            })
        }
    }
    onSourceChanged: if (source == "") findField.text = ""
    PdfSearchModel { id:finder; objectName:"finder"; document:pdf; searchString:findField.text }
    PdfBookmarkModel { id:marks; document:pdf }
    Timer { id:saveSoon; interval:1500; onTriggered:reader.remember() }
    onCurrentPageChanged: {
        if (opening || pdf.status !== PdfDocument.Ready) return
        seenFid = fid; seenPage = currentPage; seenPages = pdf.pageCount
        saveSoon.restart()
    }

    ColumnLayout {
        anchors.fill:parent; spacing:8
        RowLayout {
            Layout.fillWidth:true; spacing:6
            IconBtn {
                visible:outline.rows>0; symbol:"\uE8FD"; hint:"Outline"; onClicked:reader.outlineShown=!reader.outlineShown
                contentItem:Glyph { text:parent.symbol; color:reader.outlineShown?mint:"#f5f7fa"; horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter }
            }
            IconBtn { symbol:"\uE70E"; hint:"Previous page  (PgUp)"; enabled:reader.currentPage>0; onClicked:reader.goPage(reader.currentPage-1) }
            TextField {
                id:pageField; objectName:"pageField"; implicitWidth:62; horizontalAlignment:Text.AlignHCenter
                text:String(reader.currentPage+1); validator:IntValidator { bottom:1; top:Math.max(1, pdf.pageCount) }
                selectByMouse:true; Accessible.name:"Page number"
                onAccepted:{ reader.goPage(parseInt(text)-1); pages.forceActiveFocus() }
            }
            Caption { objectName:"pageCount"; text:"of "+pdf.pageCount }
            IconBtn { symbol:"\uE70D"; hint:"Next page  (PgDn)"; enabled:reader.currentPage<pdf.pageCount-1; onClicked:reader.goPage(reader.currentPage+1) }
            Item { width:10 }
            IconBtn { symbol:"\uE71F"; hint:"Zoom out  (Ctrl+-)"; onClicked:reader.setZoom(reader.zoom/1.2) }
            Caption { objectName:"zoomLevel"; text:Math.round(reader.zoom*100)+"%"; Layout.preferredWidth:44; horizontalAlignment:Text.AlignHCenter }
            IconBtn { symbol:"\uE8A3"; hint:"Zoom in  (Ctrl++)"; onClicked:reader.setZoom(reader.zoom*1.2) }
            ActionButton { text:"Fit width"; onClicked:reader.setZoom(1) }
            ActionButton { text:"Fit page"; onClicked:reader.fitPage() }
            Item { Layout.fillWidth:true }
            TextField {
                id:findField; objectName:"findField"; implicitWidth:220
                placeholderText:"Find in document  (Ctrl+F)"; selectByMouse:true; Accessible.name:"Find in document"
                onAccepted:reader.findNext(1)
                Keys.onEscapePressed:event=>{ if (text) { text=""; event.accepted=true } else event.accepted=false }
            }
            Caption {
                objectName:"findCount"; visible:findField.text.length>0
                text:finder.count ? (finder.currentResult+1)+" of "+finder.count : "No matches"
            }
            IconBtn { visible:finder.count>1; symbol:"\uE70E"; hint:"Previous match  (Shift+F3)"; onClicked:reader.findNext(-1) }
            IconBtn { visible:finder.count>1; symbol:"\uE70D"; hint:"Next match  (F3)"; onClicked:reader.findNext(1) }
        }
        RowLayout {
            Layout.fillWidth:true; Layout.fillHeight:true; spacing:10
            TreeView {
                id:outline; objectName:"outline"
                visible:rows>0 && reader.outlineShown
                Layout.preferredWidth:240; Layout.fillHeight:true; clip:true
                model:marks
                delegate:TreeViewDelegate {
                    implicitWidth:outline.width
                    contentItem:Label { text:model.title; elide:Text.ElideRight; textFormat:Text.PlainText; color:"#f5f7fa" }
                    onClicked:reader.goPage(model.page)
                }
                ScrollBar.vertical:ScrollBar {}
            }
            ListView {
                id:pages; objectName:"pages"
                Layout.fillWidth:true; Layout.fillHeight:true; clip:true; spacing:12
                model:pdf.pageCount
                contentWidth:Math.max(width, reader.pageWidth+14)
                flickableDirection:Flickable.AutoFlickIfNeeded
                boundsBehavior:Flickable.StopAtBounds
                cacheBuffer:2000
                focus:true
                Keys.onPressed:event=>{
                    let step = {[Qt.Key_PageDown]:1, [Qt.Key_PageUp]:-1}[event.key]
                    if (step) { reader.goPage(reader.currentPage+step); event.accepted=true }
                    else if (event.key===Qt.Key_Home) { reader.goPage(0); event.accepted=true }
                    else if (event.key===Qt.Key_End) { reader.goPage(pdf.pageCount-1); event.accepted=true }
                }
                WheelHandler {
                    acceptedModifiers:Qt.ControlModifier
                    onWheel:event=>reader.setZoom(reader.zoom*(event.angleDelta.y>0?1.12:1/1.12))
                }
                delegate:Rectangle {
                    id:paper; color:"white"
                    required property int index
                    property size points:pdf.pagePointSize(index)
                    readonly property real factor:width/Math.max(1, points.width)
                    width:reader.pageWidth
                    height:width*points.height/Math.max(1, points.width)
                    x:Math.max(0, (pages.width-14-width)/2)
                    PdfPageImage {
                        anchors.fill:parent
                        document:pdf; currentFrame:paper.index; asynchronous:true
                        sourceSize.width:Math.min(3000, paper.width*Screen.devicePixelRatio)
                        fillMode:Image.PreserveAspectFit
                    }
                    // Find highlights: every match on this page, the current match outlined.
                    Shape {
                        anchors.fill:parent
                        ShapePath {
                            strokeWidth:-1; fillColor:Qt.alpha("#ffd84d", 0.45)
                            scale:Qt.size(paper.factor, paper.factor)
                            PathMultiline {
                                id:highlights
                                function update() { paths = finder.searchString ? finder.boundingPolygonsOnPage(paper.index) : [] }
                            }
                        }
                        Component.onCompleted:highlights.update()
                        Connections {
                            target:finder
                            function onCountChanged() { highlights.update() }
                            function onSearchStringChanged() { highlights.update() }
                        }
                    }
                    Rectangle {      // the current match
                        readonly property rect box:finder.currentResultBoundingRect
                        visible:finder.count>0 && reader.matchPage===paper.index && box.width>0
                        x:box.x*paper.factor-3; y:box.y*paper.factor-3
                        width:box.width*paper.factor+6; height:box.height*paper.factor+6
                        radius:3; color:"transparent"; border.width:2; border.color:"#ff7a1a"
                    }
                }
                ScrollBar.vertical:ScrollBar {}
                ScrollBar.horizontal:ScrollBar { visible:reader.zoom>1.01 }
            }
        }
    }
}
