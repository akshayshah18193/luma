import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

// The preview of a non-PDF document, drawn from docread.preview(): headings, paragraphs and tables for
// text documents, a grid per sheet for spreadsheets, one card per slide for presentations, plain text for
// the rest. The preview is prepared on its own thread; until it arrives the view says "Opening...".
Item {
    id:doc
    property string fid: ""
    property string hitWhere: ""            // opened from a search hit: "Sheet: Budget", "Slide 3"...
    property var preview: ({})
    property bool opening: false
    readonly property string kind: opening ? "opening" : (preview.kind || "")
    property int sheetIndex: 0
    readonly property var sheet: kind === "sheets" && preview.sheets.length ? preview.sheets[Math.min(sheetIndex, preview.sheets.length - 1)] : null

    function load() {
        preview = ({})
        sheetIndex = 0
        opening = fid !== ""
        if (fid) library.requestPreview(fid)
    }
    onFidChanged: load()
    Component.onCompleted: load()
    Connections {
        target: library
        function onPreviewReady(id, result) {
            if (id !== doc.fid) return
            doc.preview = result
            doc.opening = false
            Qt.callLater(doc.showHit)
        }
    }
    function showHit() {
        if (kind === "sheets" && hitWhere.startsWith("Sheet: ")) {
            let name = hitWhere.slice(7)
            for (let i = 0; i < preview.sheets.length; i++)
                if (preview.sheets[i].name === name) { sheetIndex = i; break }
        } else if (kind === "slides" && hitWhere.startsWith("Slide ")) {
            slides.positionViewAtIndex(Math.max(0, parseInt(hitWhere.slice(6)) - 1), ListView.Beginning)
        }
    }
    function columnName(n) {               // 0 -> A, 26 -> AA
        let name = ""
        for (n = n + 1; n > 0; n = Math.floor((n - 1) / 26))
            name = String.fromCharCode(65 + (n - 1) % 26) + name
        return name
    }

    Caption {
        objectName:"previewOpening"; anchors.centerIn:parent; visible:doc.opening
        text:"Opening\u2026"; font.pixelSize:15
    }
    Caption {
        objectName:"previewNote"; anchors.centerIn:parent; visible:doc.kind === "error"
        width:Math.min(parent.width - 40, 520); wrapMode:Text.Wrap; elide:Text.ElideNone
        horizontalAlignment:Text.AlignHCenter; font.pixelSize:15
        text:(doc.preview.note || "") + "\nCopy the path to open this file in a trusted application."
    }

    ColumnLayout {
        anchors.fill:parent; spacing:8
        visible:doc.kind !== "" && doc.kind !== "opening" && doc.kind !== "error"
        Caption {
            objectName:"previewBanner"; Layout.fillWidth:true; visible:text !== ""; wrapMode:Text.Wrap; elide:Text.ElideNone
            text:doc.kind === "error" ? "" : (doc.preview.note || "")
        }

        // Plain text
        ScrollView {
            Layout.fillWidth:true; Layout.fillHeight:true; visible:doc.kind === "text"
            TextArea {
                objectName:"previewText"; readOnly:true; selectByMouse:true
                textFormat:TextEdit.PlainText; wrapMode:TextEdit.Wrap
                text:doc.kind === "text" ? doc.preview.text : ""
            }
        }

        // Headings, paragraphs and tables
        ListView {
            id:flow; objectName:"previewFlow"
            Layout.fillWidth:true; Layout.fillHeight:true; visible:doc.kind === "flow"
            clip:true; spacing:10; boundsBehavior:Flickable.StopAtBounds
            model:doc.kind === "flow" ? doc.preview.blocks : []
            ScrollBar.vertical:ScrollBar {}
            readonly property real column:Math.min(width - 24, 860)
            // A delegate's x is set by the list itself, so each one is full width and centers its content.
            delegate:Item {
                required property var modelData
                width:flow.width; height:block.height
                Loader {
                    id:block
                    property var block:parent.modelData
                    x:(flow.width - flow.column) / 2; width:flow.column
                    sourceComponent:parent.modelData.t === "h" ? heading : parent.modelData.t === "table" ? table : paragraph
                }
            }
        }
        Component {
            id:heading
            Label {
                objectName:"previewHeading"
                text:parent.block.text; textFormat:Text.PlainText; wrapMode:Text.Wrap
                color:"white"; font.weight:Font.DemiBold
                font.pixelSize:[0, 26, 21, 18, 16, 15, 15][parent.block.level]
                topPadding:parent.block.level <= 2 ? 12 : 4
            }
        }
        Component {
            id:paragraph
            TextEdit {
                objectName:"previewParagraph"
                text:parent.block.text; textFormat:TextEdit.PlainText; wrapMode:TextEdit.Wrap
                readOnly:true; selectByMouse:true; color:"#dfe4ec"; selectionColor:"#4a6a3a"
                font.pixelSize:15
            }
        }
        Component {
            id:table
            Grid {
                id:grid; objectName:"previewTable"
                readonly property var rows:parent.block.rows
                columns:rows.length ? rows[0].length : 1
                readonly property real cellWidth:parent.width / Math.max(1, columns)
                Repeater {
                    model:grid.rows.length * grid.columns
                    Rectangle {
                        required property int index
                        width:grid.cellWidth; height:cellText.implicitHeight + 12
                        color:Math.floor(index / grid.columns) === 0 ? "#253041" : "#1a212d"
                        border.color:"#3a4556"
                        Label {
                            id:cellText; anchors { left:parent.left; right:parent.right; verticalCenter:parent.verticalCenter; margins:6 }
                            text:grid.rows[Math.floor(parent.index / grid.columns)][parent.index % grid.columns]
                            textFormat:Text.PlainText; wrapMode:Text.Wrap; color:"#dfe4ec"; font.pixelSize:13
                        }
                    }
                }
            }
        }

        // Spreadsheets: one grid per sheet
        ListView {
            objectName:"sheetTabs"
            Layout.fillWidth:true; Layout.preferredHeight:40
            visible:doc.kind === "sheets" && doc.preview.sheets.length > 1
            orientation:ListView.Horizontal; spacing:6; clip:true
            model:doc.kind === "sheets" ? doc.preview.sheets : []
            delegate:ActionButton {
                required property var modelData
                required property int index
                text:modelData.name || ("Sheet " + (index + 1))
                highlighted:index === doc.sheetIndex
                onClicked:doc.sheetIndex = index
            }
        }
        ListView {
            id:cells; objectName:"sheetGrid"
            Layout.fillWidth:true; Layout.fillHeight:true; visible:doc.kind === "sheets"
            clip:true; boundsBehavior:Flickable.StopAtBounds
            readonly property var widths:doc.sheet ? doc.sheet.widths.map(function(w) { return Math.max(48, Math.min(320, w * 7.5 + 18)) }) : []
            readonly property real rowWidth:44 + widths.reduce(function(a, b) { return a + b }, 0)
            contentWidth:Math.max(width, rowWidth)
            flickableDirection:Flickable.HorizontalAndVerticalFlick
            ScrollBar.vertical:ScrollBar {}
            ScrollBar.horizontal:ScrollBar {}
            model:doc.sheet ? doc.sheet.rows : []
            headerPositioning:ListView.OverlayHeader
            header:Row {
                z:2
                Rectangle { width:44; height:26; color:"#253041"; border.color:"#3a4556" }
                Repeater {
                    model:cells.widths.length
                    Rectangle {
                        required property int index
                        width:cells.widths[index]; height:26; color:"#253041"; border.color:"#3a4556"
                        Label { anchors.centerIn:parent; text:doc.columnName(parent.index); color:win.muted; font.pixelSize:12 }
                    }
                }
            }
            delegate:Row {
                required property var modelData
                required property int index
                readonly property var cellsOfRow:modelData
                Rectangle {
                    width:44; height:26; color:"#202836"; border.color:"#3a4556"
                    Label { anchors.centerIn:parent; text:String(parent.parent.index + 1); color:win.muted; font.pixelSize:12 }
                }
                Repeater {
                    model:cells.widths.length
                    Rectangle {
                        required property int index
                        width:cells.widths[index]; height:26; color:"#1a212d"; border.color:"#3a4556"
                        Label {
                            anchors { fill:parent; leftMargin:6; rightMargin:6 }
                            verticalAlignment:Text.AlignVCenter; elide:Text.ElideRight; textFormat:Text.PlainText
                            text:(parent.parent.cellsOfRow[parent.index] || "").replace(/\n/g, " ")
                            horizontalAlignment:/^-?[\d.,]+%?$/.test(text) ? Text.AlignRight : Text.AlignLeft
                            color:"#dfe4ec"; font.pixelSize:13
                        }
                    }
                }
            }
            footer:Caption {
                visible:!!doc.sheet && doc.sheet.more; topPadding:8; height:visible ? implicitHeight + 8 : 0
                text:"Preview shows the first 200 rows and 50 columns."
            }
        }

        // Presentations: one card per slide
        ListView {
            id:slides; objectName:"previewSlides"
            Layout.fillWidth:true; Layout.fillHeight:true; visible:doc.kind === "slides"
            clip:true; spacing:12; boundsBehavior:Flickable.StopAtBounds
            model:doc.kind === "slides" ? doc.preview.slides : []
            ScrollBar.vertical:ScrollBar {}
            readonly property real column:Math.min(width - 24, 860)
            delegate:Item {
                required property var modelData
                required property int index
                width:slides.width; height:card.height
                Rectangle {
                    id:card; objectName:"slideCard"
                    readonly property var modelData:parent.modelData
                    readonly property int index:parent.index
                    x:(slides.width - slides.column) / 2; width:slides.column
                    height:slideText.implicitHeight + 32; radius:12
                    color:"#1a212d"; border.color:"#3a4556"
                    ColumnLayout {
                        id:slideText; anchors { left:parent.left; right:parent.right; top:parent.top; margins:16 }
                        spacing:6
                        Caption { text:"SLIDE " + (parent.parent.index + 1); color:mint; font.weight:700; font.letterSpacing:1.2; font.pixelSize:12 }
                        Label {
                            Layout.fillWidth:true; visible:text !== ""; text:parent.parent.modelData.title
                            textFormat:Text.PlainText; wrapMode:Text.Wrap; color:"white"; font.pixelSize:20; font.weight:Font.DemiBold
                        }
                        Label {
                            Layout.fillWidth:true; visible:text !== ""; text:parent.parent.modelData.body.join("\n")
                            textFormat:Text.PlainText; wrapMode:Text.Wrap; color:"#dfe4ec"; font.pixelSize:15
                        }
                        Label {
                            objectName:"slideNotes"
                            Layout.fillWidth:true; visible:parent.parent.modelData.notes !== ""; topPadding:4
                            text:"Notes: " + parent.parent.modelData.notes
                            textFormat:Text.PlainText; wrapMode:Text.Wrap; color:win.muted; font.pixelSize:13; font.italic:true
                        }
                    }
                }
            }
        }
    }
}
