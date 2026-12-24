import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

// Where the space goes, what is duplicated and what Luma could not read. Report only: nothing here changes,
// moves or deletes a file. Show in folder only selects the item in File Explorer.
Panel {
    id:storagePanel; objectName:"storagePanel"; title:"Storage"
    width:Math.min(win.width-64,860)
    property string tab:"space"
    property var report:({})
    property var folder:({})          // the folder being browsed, or {} for the overview
    function load() { report=library.storageReport() }
    function openFolder(path) { folder=library.storageFolder(path) }
    function maxBytes(rows) { let m=1; for (let r of rows||[]) m=Math.max(m,r.bytes); return m }
    function plural(n, word) { return n+" "+word+(n===1?"":"s") }
    function showFolder(path) { let e=library.revealFolder(path); if (e) notice(e) }
    function showFile(fid) { let e=library.reveal(fid); if (e) notice(e) }
    function copyPath(path) { library.copy(path); notice("Path copied") }
    onOpened:{ folder={}; load() }
    Connections { target:library; function onStorageReady() { if (storagePanel.opened) { storagePanel.load(); if (storagePanel.folder.path) storagePanel.openFolder(storagePanel.folder.path) } } }

    // One row: a size bar behind the name, then the size and the actions.
    component SizeRow: ItemDelegate {
        id:row
        property string label
        property string detail
        property string glyph
        property real bytes
        property real most:1
        property bool canOpen:false
        property alias actions:actionRow.data
        hoverEnabled:true; padding:6
        onClicked:if (canOpen) opened()
        signal opened()
        contentItem:RowLayout {
            spacing:10
            Glyph { visible:!!row.glyph; text:row.glyph; font.pixelSize:16; color:win.muted }
            Item {
                Layout.fillWidth:true; implicitHeight:40
                Rectangle { anchors.left:parent.left; anchors.bottom:parent.bottom; height:3; radius:1.5; color:"#2f6b3f"; width:parent.width*Math.max(0.01,row.bytes/row.most) }
                ColumnLayout {
                    anchors.left:parent.left; anchors.right:parent.right; anchors.top:parent.top; spacing:0
                    Caption { Layout.fillWidth:true; text:row.label; color:"#e2e6ef"; elide:Text.ElideMiddle }
                    Caption { Layout.fillWidth:true; visible:!!row.detail; text:row.detail; font.pixelSize:11; elide:Text.ElideMiddle }
                }
            }
            Caption { text:sizeText(row.bytes); color:"#e2e6ef"; Layout.preferredWidth:72; horizontalAlignment:Text.AlignRight }
            RowLayout { id:actionRow; spacing:2; Layout.fillWidth:false }
        }
    }

    contentItem:ColumnLayout {
        spacing:10
        RowLayout {
            spacing:6
            Repeater {
                model:[["space","Space"],["duplicates","Duplicates"],["health","Health"]]
                ActionButton { objectName:"storageTab_"+modelData[0]; text:modelData[1]; highlighted:storagePanel.tab===modelData[0]; onClicked:storagePanel.tab=modelData[0] }
            }
            Item { Layout.fillWidth:true }
            Caption { text:"Report only. Nothing here changes your files." }
        }

        // ---------------------------------------------------------------- Space: overview
        ScrollView {
            id:overview; objectName:"spaceOverview"
            visible:storagePanel.tab==="space" && !storagePanel.folder.path
            Layout.fillWidth:true; Layout.preferredHeight:win.height*0.62; clip:true
            contentWidth:availableWidth
            ColumnLayout {
                width:overview.availableWidth; spacing:8
                Caption {
                    objectName:"spaceTotal"; Layout.fillWidth:true; color:"white"; font.pixelSize:17
                    text:storagePanel.report.files===undefined?"Measuring\u2026"
                        :sizeText(storagePanel.report.bytes)+"   \u00b7   "+storagePanel.plural(storagePanel.report.files,"file")+(storagePanel.report.ready?"":"   \u00b7   updating\u2026")
                }
                Caption { text:"SOURCE FOLDERS"; color:mint; font.pixelSize:11; font.letterSpacing:1.4; font.weight:700 }
                Repeater {
                    model:storagePanel.report.roots||[]
                    SizeRow {
                        objectName:"spaceRoot"; Layout.fillWidth:true
                        glyph:modelData.online?"\uE8B7":"\uE7BA"; label:modelData.path
                        detail:storagePanel.plural(modelData.files,"file")+(modelData.online?"":"   \u00b7   offline, kept from the last scan")
                        bytes:modelData.bytes; most:storagePanel.maxBytes(storagePanel.report.roots); canOpen:modelData.files>0
                        onOpened:storagePanel.openFolder(modelData.path)
                        actions:[ IconBtn { symbol:"\uE76C"; hint:"Open"; enabled:modelData.files>0; onClicked:storagePanel.openFolder(modelData.path) } ]
                    }
                }
                Caption { text:"BY KIND"; color:mint; font.pixelSize:11; font.letterSpacing:1.4; font.weight:700 }
                Repeater {
                    model:storagePanel.report.kinds||[]
                    SizeRow { Layout.fillWidth:true; label:modelData.name; detail:storagePanel.plural(modelData.files,"file"); bytes:modelData.bytes; most:storagePanel.maxBytes(storagePanel.report.kinds) }
                }
                Caption { text:"BY TYPE"; color:mint; font.pixelSize:11; font.letterSpacing:1.4; font.weight:700 }
                Flow {
                    Layout.fillWidth:true; spacing:8
                    Repeater {
                        model:storagePanel.report.types||[]
                        Rectangle {
                            radius:12; color:"#202838"; implicitWidth:typeText.implicitWidth+20; implicitHeight:26
                            Caption { id:typeText; anchors.centerIn:parent; color:"#e2e6ef"; text:"."+modelData.name+"   "+sizeText(modelData.bytes) }
                        }
                    }
                }
                Caption { text:"GROWTH"; color:mint; font.pixelSize:11; font.letterSpacing:1.4; font.weight:700; visible:(storagePanel.report.history||[]).length>1 }
                Canvas {
                    id:growth; objectName:"growth"
                    Layout.fillWidth:true; Layout.preferredHeight:70
                    visible:(storagePanel.report.history||[]).length>1
                    property var points:{
                        let h=storagePanel.report.history||[], useBytes=h.some(p=>p.bytes!==null&&p.bytes!==undefined)
                        return h.filter(p=>!useBytes||(p.bytes!==null&&p.bytes!==undefined)).map(p=>({t:p.scanned, v:useBytes?p.bytes:p.files}))
                    }
                    onPointsChanged:requestPaint()
                    onWidthChanged:requestPaint()
                    onPaint:{
                        let ctx=getContext("2d"); ctx.reset()
                        let p=points; if (p.length<2) return
                        let lo=Math.min(...p.map(x=>x.v)), hi=Math.max(...p.map(x=>x.v)), t0=p[0].t, t1=p[p.length-1].t
                        let x=q=>(t1>t0?(q.t-t0)/(t1-t0):0)*(width-8)+4, y=q=>height-6-(hi>lo?(q.v-lo)/(hi-lo):0.5)*(height-12)
                        ctx.strokeStyle="#a5ff79"; ctx.lineWidth=2; ctx.beginPath(); ctx.moveTo(x(p[0]),y(p[0]))
                        for (let q of p) ctx.lineTo(x(q),y(q))
                        ctx.stroke()
                    }
                }
                Caption {
                    Layout.fillWidth:true; wrapMode:Text.Wrap; visible:growth.visible && growth.points.length>1
                    text:{
                        let p=growth.points; if (p.length<2) return ""
                        let h=storagePanel.report.history, useBytes=h.some(q=>q.bytes!==null&&q.bytes!==undefined), d=p[p.length-1].v-p[0].v
                        return "Since "+Qt.formatDate(new Date(p[0].t*1000),"dd MMM yyyy")+"   \u00b7   "+(d>=0?"+":"\u2212")+(useBytes?sizeText(Math.abs(d)):storagePanel.plural(Math.abs(d),"file"))+"   \u00b7   "+storagePanel.plural(p.length,"scan")
                    }
                }
                Caption { text:"LARGEST FILES"; color:mint; font.pixelSize:11; font.letterSpacing:1.4; font.weight:700 }
                Repeater {
                    model:storagePanel.report.largest||[]
                    SizeRow {
                        objectName:"largestFile"; Layout.fillWidth:true; glyph:"\uE8A5"
                        label:modelData.name; detail:modelData.path; bytes:modelData.bytes; most:storagePanel.maxBytes(storagePanel.report.largest)
                        actions:[ IconBtn { symbol:"\uE838"; hint:"Show in folder"; onClicked:storagePanel.showFile(modelData.fid) },
                                  IconBtn { symbol:"\uE8C8"; hint:"Copy path"; onClicked:storagePanel.copyPath(modelData.path) } ]
                    }
                }
            }
        }

        // ---------------------------------------------------------------- Space: one folder
        ColumnLayout {
            visible:storagePanel.tab==="space" && !!storagePanel.folder.path
            Layout.fillWidth:true; spacing:6
            RowLayout {
                IconBtn { objectName:"folderUp"; symbol:"\uE72B"; hint:storagePanel.folder.parent?"Up one folder":"Back to overview"
                          onClicked:storagePanel.folder.parent?storagePanel.openFolder(storagePanel.folder.parent):storagePanel.folder={} }
                ColumnLayout {
                    Layout.fillWidth:true; spacing:0
                    Caption { objectName:"folderPath"; Layout.fillWidth:true; text:storagePanel.folder.path||""; color:"white"; elide:Text.ElideMiddle }
                    Caption { text:sizeText(storagePanel.folder.bytes)+"   \u00b7   "+storagePanel.plural(storagePanel.folder.files||0,"file") }
                }
                ActionButton { text:"Overview"; onClicked:storagePanel.folder={} }
                IconBtn { symbol:"\uE838"; hint:"Show in folder"; onClicked:storagePanel.showFolder(storagePanel.folder.path) }
                IconBtn { symbol:"\uE8C8"; hint:"Copy path"; onClicked:storagePanel.copyPath(storagePanel.folder.path) }
            }
            ListView {
                objectName:"folderEntries"
                Layout.fillWidth:true; Layout.preferredHeight:win.height*0.55; clip:true
                model:storagePanel.folder.entries||[]
                delegate:SizeRow {
                    required property var modelData
                    width:ListView.view.width
                    glyph:modelData.kind==="folder"?"\uE8B7":"\uE8A5"; label:modelData.name
                    detail:modelData.kind==="folder"?storagePanel.plural(modelData.files,"file"):""
                    bytes:modelData.bytes; most:Math.max(1,storagePanel.folder.bytes||1); canOpen:modelData.kind==="folder"
                    onOpened:storagePanel.openFolder(modelData.path)
                    actions:[ IconBtn { symbol:"\uE838"; hint:"Show in folder"; onClicked:modelData.kind==="folder"?storagePanel.showFolder(modelData.path):storagePanel.showFile(modelData.fid) },
                              IconBtn { symbol:"\uE8C8"; hint:"Copy path"; onClicked:storagePanel.copyPath(modelData.path) } ]
                }
                ScrollBar.vertical:ScrollBar {}
            }
            Caption { visible:(storagePanel.folder.more||0)>0; text:"and "+storagePanel.plural(storagePanel.folder.more||0,"smaller item") }
        }

        // ---------------------------------------------------------------- Duplicates and Health (steps 2 and 3)
        Caption {
            visible:storagePanel.tab!=="space"; Layout.fillWidth:true; Layout.preferredHeight:win.height*0.3
            text:"Coming in this release."
        }

        RowLayout {
            Item { Layout.fillWidth:true }
            Primary { text:"Done"; onClicked:storagePanel.close() }
        }
    }
}
