import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts
import QtMultimedia
import QtQuick.Pdf
import QtQuick.Effects

Panel {
    id:viewer; objectName:"viewer"
    readonly property alias zoomer: zoomer
    readonly property alias screen: screen
    width:theater?win.width:win.width-64; height:theater?win.height:win.height-64
    padding:theater?0:12
    closePolicy:theater?Popup.NoAutoClose:Popup.CloseOnEscape|Popup.CloseOnPressOutside
    background:Rectangle { radius:theater?0:20; color:theater?"black":"#181d27"; border.color:theater?"transparent":"#334054" }
    onAboutToHide: if (pdfLoader.item) pdfLoader.item.remember()
    onClosed:{
        if (pipActive) {               // the video goes on in the small window
            slideshow=false; showFacts=false; setTheater(false)
            refreshShelves(); updateResults(true)
            if (homeRows) shelfView.forceActiveFocus(); else grid.forceActiveFocus()
            return
        }
        saveVideoProgress(); upNext.stop(); pendingResume=0; video.resumedFrom=""
        subs=[]; subIndex=-1; cue=""; nextUp=({}); slideshow=false; showFacts=false
        setTheater(false);video.stop();video.source="";fileUrl="";file={}
        refreshShelves(); updateResults(true)
        if (homeRows) shelfView.forceActiveFocus(); else grid.forceActiveFocus()
    }
    readonly property bool playingVideo:opened && file.section==="Videos"
    // Asking marks the file's card as "Won't play" for this session.
    readonly property var problem:playingVideo && video.error!==MediaPlayer.NoError ? library.playbackProblem(file.fid||"", video.error, video.errorString) : ({})
    readonly property string codecs:{
        if (!problem.reason) return ""
        let m=video.metaData, out=[]
        for (let [key, name] of [[MediaMetaData.FileFormat,"container"],[MediaMetaData.VideoCodec,"video"],[MediaMetaData.AudioCodec,"audio"]]) {
            let v=m.stringValue(key)
            if (v) out.push(name+" "+v)
        }
        return out.join(", ")
    }
    function step(d) { stepViewer(d) }
    Shortcut { sequence:"]"; enabled:viewer.playingVideo; onActivated:nudgeSpeed(1) }
    Shortcut { sequence:"["; enabled:viewer.playingVideo; onActivated:nudgeSpeed(-1) }
    Shortcut { sequence:"N"; enabled:viewer.playingVideo && !marks.typing && nextVideo()>=0; onActivated:playNextVideo() }
    Shortcut { sequence:"B"; enabled:viewer.playingVideo && !marks.typing; onActivated:marks.bookmark() }
    Shortcut { sequence:"Shift+N"; enabled:viewer.playingVideo && !marks.typing; onActivated:marks.startNote() }
    readonly property alias marks: marks
    Shortcut { sequence:"L"; enabled:viewer.opened; onActivated:toggleFavorite(file) }
    Shortcut { sequence:"P"; enabled:viewer.showingPicture; onActivated:setSlideshow(!slideshow) }
    Shortcut { sequence:"R"; enabled:viewer.showingPicture; onActivated:zoomer.rotate(90) }
    Shortcut { sequence:"Shift+R"; enabled:viewer.showingPicture; onActivated:zoomer.rotate(-90) }
    Shortcut { sequence:"I"; enabled:viewer.showingPicture; onActivated:showFacts=!showFacts }
    Timer {
        id:slides; objectName:"slides"
        interval:4000; repeat:true; running:slideshow && viewer.showingPicture
        onTriggered:viewer.step(1)
    }
    readonly property bool showingPicture:opened && file.section==="Pictures"
    Shortcut { sequence:"Right"; enabled:viewer.showingPicture && zoomer.zoom<1.01 && !labelChoice.popup.visible; onActivated:viewer.step(1) }
    Shortcut { sequence:"Left"; enabled:viewer.showingPicture && zoomer.zoom<1.01 && !labelChoice.popup.visible; onActivated:viewer.step(-1) }
    Shortcut { sequences:["+","="]; enabled:viewer.showingPicture; onActivated:zoomer.zoomAt(1.25,zoomer.width/2,zoomer.height/2) }
    Shortcut { sequence:"-"; enabled:viewer.showingPicture; onActivated:zoomer.zoomAt(0.8,zoomer.width/2,zoomer.height/2) }
    Shortcut { sequence:"0"; enabled:viewer.showingPicture; onActivated:zoomer.reset() }
    Shortcut { sequence:"Right"; enabled:viewer.playingVideo && video.seekable; onActivated:video.position=Math.min(video.duration,video.position+10000) }
    Shortcut { sequence:"Left"; enabled:viewer.playingVideo && video.seekable; onActivated:video.position=Math.max(0,video.position-10000) }
    Shortcut { sequences:["Space","K"]; enabled:viewer.playingVideo && !(win.activeFocusItem instanceof AbstractButton); onActivated:togglePlay(video) }
    Shortcut { sequence:"F"; enabled:viewer.playingVideo; onActivated:setTheater(!theater) }
    Shortcut { sequence:"P"; enabled:viewer.playingVideo && !marks.typing; onActivated:enterPip() }
    Shortcut { sequence:"M"; enabled:viewer.opened; onActivated:silent=!silent }
    readonly property bool readingPdf:opened && file.ext==="pdf" && !!pdfLoader.item
    Shortcut { sequences:[StandardKey.Find]; enabled:viewer.readingPdf; onActivated:pdfLoader.item.find() }
    Shortcut { sequences:["F3","Ctrl+G"]; enabled:viewer.readingPdf; onActivated:pdfLoader.item.findNext(1) }
    Shortcut { sequences:["Shift+F3","Ctrl+Shift+G"]; enabled:viewer.readingPdf; onActivated:pdfLoader.item.findNext(-1) }
    Shortcut { sequences:["Ctrl+=","Ctrl++"]; enabled:viewer.readingPdf; onActivated:pdfLoader.item.setZoom(pdfLoader.item.zoom*1.2) }
    Shortcut { sequence:"Ctrl+-"; enabled:viewer.readingPdf; onActivated:pdfLoader.item.setZoom(pdfLoader.item.zoom/1.2) }
    Shortcut { sequence:"Ctrl+0"; enabled:viewer.readingPdf; onActivated:pdfLoader.item.setZoom(1) }
    Shortcut { sequence:"Esc"; enabled:theater; onActivated:{ if (slideshow) slideshow=false; setTheater(false) } }
    contentItem:ColumnLayout {
        RowLayout {
            visible:!theater
            IconBtn { symbol:"\uE76B"; hint:"Previous"; onClicked:viewer.step(-1) }
            IconBtn { symbol:"\uE76C"; hint:"Next"; onClicked:viewer.step(1) }
            Caption { text:file.title||""; font.pixelSize:18; color:"white"; Layout.fillWidth:true }
            IconBtn { visible:viewer.showingPicture; symbol:"\uE7AD"; hint:"Rotate view  (R)"; onClicked:zoomer.rotate(90) }
            IconBtn {
                visible:viewer.showingPicture; symbol:"\uE946"; hint:"Details  (I)"; onClicked:showFacts=!showFacts
                contentItem:Glyph { text:parent.symbol; color:showFacts?mint:"#f5f7fa"; horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter }
            }
            IconBtn { visible:viewer.showingPicture; symbol:"\uE786"; hint:"Slideshow  (P)"; onClicked:setSlideshow(true) }
            IconBtn {
                symbol:file.fav?"\uEB52":"\uEB51"; hint:file.fav?"Remove from Favorites  (L)":"Add to Favorites  (L)"
                contentItem:Glyph { text:parent.symbol; color:file.fav?"#ff6b8b":"#f5f7fa"; horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter }
                onClicked:toggleFavorite(file)
            }
            ActionButton {
                objectName:"openExternal"; text:"Open in app"; visible:file.section==="Documents"
                onClicked:{
                    let c=library.openCheck(file.fid||"")
                    if (c.ok) openAsk.ask(file.fid, file.name||file.title||"", c.kind)
                    else notice(c.reason)
                }
            }
            ActionButton { text:"Show in folder"; onClicked:{let e=library.reveal(file.fid||""); if(e)notice(e)} }
            ActionButton { text:"Copy path"; onClicked:{library.copy(file.path);notice("Path copied")} }
            IconBtn { symbol:"\uE711"; hint:"Close  (Esc)"; onClicked:viewer.close() }
        }
        Caption {
            visible:!theater; Layout.fillWidth:true; elide:Text.ElideMiddle
            text:file.fid?sizeText(file.size)+"   ·   "+(facts.taken?"Taken "+Qt.formatDate(new Date(facts.taken*1000),"dd MMM yyyy"):"Modified "+Qt.formatDate(new Date(file.modified*1000),"dd MMM yyyy"))+"   ·   "+file.path:""
        }
        Item {
            Layout.fillWidth:true; Layout.fillHeight:true
            Flickable {
                id:zoomer; objectName:"zoomer"
                anchors.fill:parent; visible:file.section==="Pictures"; clip:true
                property real zoom:1
                property int turn:0          // view rotation only; the file is never changed
                readonly property bool sideways:turn%180!==0
                readonly property real iw:sideways?photo.implicitHeight:photo.implicitWidth
                readonly property real ih:sideways?photo.implicitWidth:photo.implicitHeight
                readonly property real fit:iw>0?Math.min(width/iw,height/ih):1
                readonly property real maxZoom:Math.max(3, 8192/Math.max(1,photo.implicitWidth*fit))
                readonly property real boxW:sideways?photo.height:photo.width
                readonly property real boxH:sideways?photo.width:photo.height
                contentWidth:Math.max(width,boxW); contentHeight:Math.max(height,boxH)
                function rotate(d) { turn=(turn+d+360)%360; zoom=1; contentX=0; contentY=0 }
                interactive:zoom>1.01
                boundsBehavior:Flickable.StopAtBounds
                function reset() { zoom=1; contentX=0; contentY=0 }
                // Zoom about a point given in view coordinates, keeping that point under the cursor.
                function zoomAt(factor, mx, my) {
                    let z=Math.max(1,Math.min(maxZoom,zoom*factor))
                    if (Math.abs(z-zoom)<0.0001) return
                    let px=(contentX+mx-photo.x)/photo.width, py=(contentY+my-photo.y)/photo.height
                    zoom=z
                    contentX=Math.max(0,Math.min(contentWidth-width,photo.x+px*photo.width-mx))
                    contentY=Math.max(0,Math.min(contentHeight-height,photo.y+py*photo.height-my))
                }
                Image {
                    id:photo
                    visible:file.section==="Pictures"; source:visible?fileUrl:""
                    asynchronous:true; autoTransform:true; sourceSize:Qt.size(2560,1600); smooth:true; mipmap:true
                    width:implicitWidth*zoomer.fit*zoomer.zoom; height:implicitHeight*zoomer.fit*zoomer.zoom
                    x:Math.max(0,(zoomer.width-zoomer.boxW)/2)+(zoomer.boxW-width)/2
                    y:Math.max(0,(zoomer.height-zoomer.boxH)/2)+(zoomer.boxH-height)/2
                    rotation:zoomer.turn
                    onSourceChanged:{zoomer.turn=0; zoomer.reset(); opacity=status===Image.Ready?1:0}
                    onStatusChanged:if(status===Image.Ready)opacity=1
                    Behavior on opacity { NumberAnimation { duration:fx(slideshow?650:180) } }
                    Image {
                        anchors.fill:parent; asynchronous:true; autoTransform:true; smooth:true
                        source:zoomer.zoom>1.01 && photo.visible?fileUrl:""
                        sourceSize:Qt.size(8192,8192)
                        opacity:status===Image.Ready?1:0
                    }
                }
                WheelHandler {
                    target:null
                    onWheel:event=>zoomer.zoomAt(Math.pow(1.0018,event.angleDelta.y),point.position.x-zoomer.contentX,point.position.y-zoomer.contentY)
                }
                TapHandler {
                    onDoubleTapped:(point)=>{
                        if (zoomer.zoom>1.01) zoomer.reset()
                        else zoomer.zoomAt(2.5,point.position.x-zoomer.contentX,point.position.y-zoomer.contentY)
                    }
                }
            }
            Rectangle {   // photo details
                objectName:"factsPanel"
                visible:zoomer.visible && showFacts
                anchors { right:parent.right; top:parent.top; bottom:parent.bottom; margins:10 }
                width:Math.min(290, parent.width*0.4); radius:14; color:"#e8101620"; border.color:"#334054"
                ColumnLayout {
                    anchors { fill:parent; margins:16 }
                    spacing:12
                    Caption { text:"DETAILS"; color:mint; font.weight:700; font.letterSpacing:1.4; font.pixelSize:11 }
                    Repeater {
                        model:[
                            ["Taken", facts.taken?Qt.formatDateTime(new Date(facts.taken*1000),"dddd, d MMMM yyyy  ·  hh:mm"):"Unknown   ·   using file date"],
                            ["Camera", facts.camera||"Unknown"],
                            ["Size", (facts.width?facts.width+" × "+facts.height+"   ·   "+(facts.width*facts.height/1e6).toFixed(1)+" MP   ·   ":"")+sizeText(file.size)],
                            ["Name", file.name||file.title||""],
                            ["Folder", file.folder||""]]
                        delegate:ColumnLayout {
                            required property var modelData
                            Layout.fillWidth:true; spacing:2
                            Caption { text:modelData[0]; font.pixelSize:11 }
                            Label { Layout.fillWidth:true; text:modelData[1]; wrapMode:Text.WrapAnywhere; textFormat:Text.PlainText; maximumLineCount:4; elide:Text.ElideRight }
                        }
                    }
                    Item { Layout.fillHeight:true }
                }
            }
            Rectangle {
                visible:zoomer.visible && photo.status===Image.Ready && !slideshow && !showFacts
                anchors { right:parent.right; bottom:parent.bottom; margins:10 }
                width:zoomLabel.width+20; height:28; radius:14; color:"#c8090d14"
                Caption { id:zoomLabel; anchors.centerIn:parent; color:"white"; text:zoomer.zoom>1.01?Math.round(zoomer.zoom*100)+"%   ·   0 to fit":"Scroll or double-click to zoom" }
            }
            VideoOutput {
                id:screen; anchors.fill:parent; visible:file.section==="Videos"
                TapHandler { onTapped:togglePlay(video); onDoubleTapped:setTheater(!theater) }
                Text {   // external subtitles
                    objectName:"subtitle"
                    visible:!!cue
                    anchors { horizontalCenter:parent.horizontalCenter; bottom:parent.bottom; bottomMargin:parent.height*0.07 }
                    width:parent.width*0.86; horizontalAlignment:Text.AlignHCenter; wrapMode:Text.Wrap
                    text:cue; textFormat:Text.PlainText
                    color:"white"; style:Text.Outline; styleColor:"black"
                    font.pixelSize:Math.max(18, parent.height*0.045); font.weight:Font.DemiBold
                }
                Rectangle {   // "Resumed at" chip
                    visible:!!video.resumedFrom
                    anchors { left:parent.left; bottom:parent.bottom; margins:18 }
                    width:resumeRow.width+24; height:40; radius:20; color:"#e0090d14"; border.color:"#334054"
                    RowLayout {
                        id:resumeRow; anchors.centerIn:parent; spacing:10
                        Caption { text:"Resumed at "+video.resumedFrom; color:"white" }
                        ActionButton { text:"Start over"; implicitHeight:30; onClicked:{video.position=0; video.resumedFrom=""} }
                    }
                }
                Rectangle {   // up next countdown
                    objectName:"upNextCard"
                    visible:upNext.running
                    anchors { right:parent.right; bottom:parent.bottom; margins:24 }
                    width:Math.min(360,parent.width-48); height:upNextCol.height+28; radius:16
                    color:"#f00d121a"; border.color:mint
                    readonly property var next:nextUp.row||({})
                    ColumnLayout {
                        id:upNextCol; anchors { left:parent.left; right:parent.right; top:parent.top; margins:14 }
                        spacing:8
                        Caption { text:"UP NEXT IN "+upNext.left; color:mint; font.weight:700; font.letterSpacing:1.4; font.pixelSize:12 }
                        Label { Layout.fillWidth:true; text:parent.parent.next.title||""; elide:Text.ElideRight; font.pixelSize:17; font.weight:600; textFormat:Text.PlainText }
                        RowLayout {
                            Primary { text:"\uE768   Play now"; onClicked:playNextVideo() }
                            ActionButton { text:"Cancel"; onClicked:upNext.stop() }
                        }
                    }
                }
            }
            MarksPanel {
                id:marks
                visible:false
                anchors { right:parent.right; top:parent.top; bottom:parent.bottom; margins:12 }
                width:Math.min(340, parent.width*0.45)
                fid:viewer.playingVideo?(file.fid||""):""
                player:video
                onSaid:(text)=>notice(text)
                onFidChanged:if (!fid) visible=false
            }
            // The reader exists only while a PDF is open: Qt keeps a PDF file locked until its document object
            // is destroyed, and a locked file could not be renamed or deleted while Luma runs.
            Loader {
                id:pdfLoader; anchors.fill:parent
                active:viewer.visible && file.ext==="pdf"
                sourceComponent:PdfViewer {
                    objectName:"pdfView"
                    source:file.ext==="pdf"?fileUrl:""
                    fid:file.ext==="pdf"?(file.fid||""):""
                    // Opened from a search hit inside this PDF: find the search text, starting on the hit's page.
                    hitText:file.snippet?search.text:""
                    hitPage:file.snippet && (file.where||"").startsWith("p. ")?parseInt(file.where.slice(3))-1:-1
                }
            }
            Caption {
                anchors.centerIn:parent
                visible:(photo.visible && photo.status===Image.Error) || (file.ext==="pdf" && !!pdfLoader.item && pdfLoader.item.document.status===PdfDocument.Error)
                text:"Unsupported or unreadable file. Copy its path to open locally."
            }
            ColumnLayout {   // a video that will not play: why, what it is, and where it is
                objectName:"playProblem"
                anchors.centerIn:parent; width:Math.min(parent.width-60, 560); spacing:10
                visible:!!viewer.problem.reason
                Glyph { Layout.alignment:Qt.AlignHCenter; text:"\uE7BA"; font.pixelSize:34; color:"#ffb86b" }
                Label { Layout.alignment:Qt.AlignHCenter; text:viewer.problem.title||""; font.pixelSize:20; font.weight:600; color:"white" }
                Caption {
                    objectName:"playReason"; Layout.fillWidth:true; wrapMode:Text.Wrap; horizontalAlignment:Text.AlignHCenter
                    text:viewer.problem.reason||""; color:"#e6ebf2"
                }
                Caption {
                    Layout.fillWidth:true; wrapMode:Text.Wrap; horizontalAlignment:Text.AlignHCenter
                    text:[viewer.problem.kind? "File type "+viewer.problem.kind : "", viewer.codecs].filter(x=>x).join("   ·   ")
                }
                Caption {
                    visible:!!viewer.problem.detail; Layout.fillWidth:true; wrapMode:Text.Wrap; horizontalAlignment:Text.AlignHCenter
                    text:"Player said: "+(viewer.problem.detail||""); font.pixelSize:12
                }
                RowLayout {
                    Layout.alignment:Qt.AlignHCenter
                    ActionButton { text:"Show in folder"; onClicked:{let e=library.reveal(file.fid||""); if(e)notice(e)} }
                    ActionButton { text:"Copy path"; onClicked:{library.copy(file.path);notice("Path copied")} }
                }
            }
            Loader {
                id:docLoader; anchors.fill:parent
                active:viewer.visible && file.section==="Documents" && file.ext!=="pdf"
                sourceComponent:DocPreview {
                    objectName:"docPreview"
                    fid:file.section==="Documents" && file.ext!=="pdf"?(file.fid||""):""
                    hitWhere:file.snippet?(file.where||""):""
                }
            }
            ColumnLayout {
                anchors.centerIn:parent; visible:file.section==="Music"; spacing:16
                Sleeve { track:file; Layout.alignment:Qt.AlignHCenter; Layout.preferredWidth:Math.min(230,viewer.height*.34); Layout.preferredHeight:Layout.preferredWidth }
                Caption { Layout.alignment:Qt.AlignHCenter; text:file.title||""; Layout.maximumWidth:viewer.width*.65; font.pixelSize:20; color:"white" }
                RowLayout {
                    Primary { text:"Play"; onClicked:{playAt(library.enqueue(false,viewerBase>=0?viewerBase+current:current));viewer.close()} }
                    ActionButton { text:"+ New playlist"; onClicked:newList.open() }
                }
                ListView {
                    Layout.fillWidth:true; Layout.preferredHeight:Math.min(contentHeight,viewer.height*0.18); clip:true
                    model:file.section==="Music"?info.playlists:[]
                    delegate:ActionButton {
                        width:ListView.view.width
                        text:(library.contains(modelData,file.path||"")?"Remove from ":"Add to ")+modelData
                        onClicked:if(change("toggle",modelData,file.fid))viewer.close()
                    }
                }
            }
        }
        ListView {   // filmstrip of neighbouring photos
            id:filmstrip; objectName:"filmstrip"
            visible:viewer.showingPicture && !theater && viewerRows.length>1
            Layout.fillWidth:true; Layout.preferredHeight:66
            orientation:ListView.Horizontal; spacing:6; clip:true
            model:visible?viewerRows:[]
            currentIndex:current
            highlightFollowsCurrentItem:true; highlightMoveDuration:fx(260)
            preferredHighlightBegin:width/2-33; preferredHighlightEnd:width/2+33
            highlightRangeMode:ListView.ApplyRange
            delegate:Rectangle {
                id:frame
                required property var modelData
                required property int index
                width:modelData.section==="Pictures"?66:0; height:66; radius:8; clip:true
                visible:modelData.section==="Pictures"
                color:"#202836"
                border.width:index===current?2:0; border.color:mint
                opacity:index===current?1:0.62
                property string thumb:visible?library.thumb(modelData.fid):""
                Connections { target:library; function onThumbReady(fid, url) { if (frame.modelData && fid===frame.modelData.fid) frame.thumb=url } }
                Image { anchors.fill:parent; anchors.margins:frame.border.width; source:frame.thumb; fillMode:Image.PreserveAspectCrop; asynchronous:true }
                MouseArea { anchors.fill:parent; onClicked:jumpViewer(frame.index); cursorShape:Qt.PointingHandCursor }
            }
        }
        RowLayout {
            visible:screen.visible; Layout.fillWidth:true
            Layout.margins:theater?12:0
            Transport { Layout.fillWidth:true; player:video }
            ToolButton {
                objectName:"pipButton"; text:"\uE8A7"; font.family:"Segoe MDL2 Assets"
                Accessible.name:"Picture in picture"; ToolTip.visible:hovered; ToolTip.text:"Picture in picture  (P)"
                enabled:video.error===MediaPlayer.NoError; onClicked:enterPip()
            }
            ToolButton {
                objectName:"marksButton"; text:"\uE70B"; font.family:"Segoe MDL2 Assets"
                Accessible.name:"Bookmarks and notes"; ToolTip.visible:hovered; ToolTip.text:"Bookmarks and notes  (B, Shift+N)"
                checkable:true; checked:marks.visible; onClicked:marks.visible=!marks.visible
            }
            ToolButton {
                text:video.playbackRate+"\u00d7"; font.weight:Font.DemiBold
                Accessible.name:"Playback speed"; ToolTip.visible:hovered; ToolTip.text:"Speed  ( [  and  ] )"
                onClicked:speedMenu.popup()
                Menu {
                    id:speedMenu
                    Repeater {
                        model:speeds
                        MenuItem { required property var modelData; text:modelData+"\u00d7"; checkable:true; checked:video.playbackRate===modelData; onTriggered:{ video.playbackRate=modelData; library.setCourseSpeed(file.fid||"", modelData) } }
                    }
                }
            }
            IconBtn {
                visible:video.audioTracks.length>1 || video.subtitleTracks.length>0 || subs.length>0
                symbol:"\uE7F0"; hint:"Audio and subtitles"
                onClicked:trackMenu.popup()
                Menu {
                    id:trackMenu
                    MenuItem { text:"AUDIO"; enabled:false }
                    Repeater {
                        model:video.audioTracks
                        MenuItem { required property var modelData; required property int index; text:trackName(modelData,index); checkable:true; checked:video.activeAudioTrack===index; onTriggered:video.activeAudioTrack=index }
                    }
                    MenuSeparator {}
                    MenuItem { text:"SUBTITLES"; enabled:false }
                    MenuItem { text:"Off"; checkable:true; checked:video.activeSubtitleTrack<0 && subIndex<0; onTriggered:{video.activeSubtitleTrack=-1; subIndex=-1; cue=""} }
                    Repeater {
                        model:video.subtitleTracks
                        MenuItem { required property var modelData; required property int index; text:trackName(modelData,index); checkable:true; checked:video.activeSubtitleTrack===index; onTriggered:{subIndex=-1; cue=""; video.activeSubtitleTrack=index} }
                    }
                    Repeater {
                        model:subs
                        MenuItem { required property var modelData; required property int index; text:modelData.label; checkable:true; checked:subIndex===index; onTriggered:{video.activeSubtitleTrack=-1; subIndex=index; cue=cueAt(video.position)} }
                    }
                }
            }
            IconBtn { visible:nextVideo()>=0; symbol:"\uE893"; hint:"Next video  (N)"; onClicked:playNextVideo() }
            IconBtn { symbol:theater?"\uE73F":"\uE740"; hint:theater?"Exit fullscreen  (Esc)":"Fullscreen  (F)"; onClicked:setTheater(!theater) }
        }
        RowLayout {
            visible:(photo.visible || screen.visible) && !theater
            Caption { text:"Category   ·   "+(file.label||""); Layout.fillWidth:true }
            MenuChoice {
                id:labelChoice; implicitWidth:220
                model:["Automatic"].concat(info.sections[file.section]||[])
                currentIndex:Math.max(0,model.indexOf(file.override))
                onActivated:i=>{if(change("label",i?model[i]:"",file.fid))viewer.close()}
            }
        }
    }
    Panel {
        id:openAsk; objectName:"openAsk"
        property string fid:""
        property string name:""
        property string kind:""
        title:"Open in another app?"
        function ask(f, n, k) { fid=f; name=n; kind=k; open() }
        contentItem:ColumnLayout {
            spacing:14
            Caption {
                Layout.fillWidth:true; wrapMode:Text.Wrap; elide:Text.ElideNone; font.pixelSize:14
                text:"\u201C"+openAsk.name+"\u201D will open in the app Windows uses for a "+openAsk.kind+". "
                    +"Luma found no macros or scripts in it, but from there that app decides what the file can do. "
                    +"Open only files you trust."
            }
            RowLayout {
                Item { Layout.fillWidth:true }
                ActionButton { text:"Cancel"; onClicked:openAsk.close() }
                Primary {
                    objectName:"openConfirm"; text:"Open"
                    onClicked:{ openAsk.close(); let e=library.openExternally(openAsk.fid); if(e)notice(e) }
                }
            }
        }
    }
}
