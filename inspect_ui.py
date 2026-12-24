import os,tempfile
profile=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(LOCALAPPDATA=profile.name,QT_QPA_PLATFORM="offscreen",QT_QUICK_BACKEND="software")
from desktop import *
import ci
ci.install("inspect_ui")
from PySide6.QtCore import qInstallMessageHandler
qInstallMessageHandler(lambda t,c,m: print(m))
gui=QGuiApplication([])
from PySide6.QtGui import QFontDatabase,QImage,QPainter,QColor,QPen
for font in ["segoeui","segoeuib","seguisb","segmdl2","seguisym"]:
    QFontDatabase.addApplicationFont("C:/Windows/Fonts/"+font+".ttf")
import wave,time,shutil,subprocess
root=Path(profile.name).resolve()/"Library"
root.mkdir()
nested=root/"Lessons"
nested.mkdir()
movie=nested/"Course 01.mp4"
if shutil.which("ffmpeg"):
    subprocess.run(["ffmpeg","-loglevel","error","-f","lavfi","-i","testsrc=size=320x240:rate=24","-t","6","-c:v","mpeg4",str(movie)],check=True)
else:
    movie.write_bytes(b"test")
original=movie.read_bytes()
(root/"Project notes.txt").write_text("Test content")
with wave.open(str(root/"Track 1.wav"),"wb") as wav:
    wav.setparams((1,2,8000,0,"NONE","NONE"))
    wav.writeframes(bytes(64000))
pic=QImage(400,300,QImage.Format_RGB32)
pic.fill(QColor("#247c89"))
pic.save(str(root/"Screenshot.png"))
def wait_scan():
    for _ in range(500):
        if not app.status["busy"]: return
        time.sleep(.01)
    raise TimeoutError()
lib=Library()
for folder in (root,nested):
    assert not lib.change("add",str(folder))
    wait_scan()
assert len(app.files)==4
assert lib.refresh()["counts"]==dict(Videos=1,Music=1,Pictures=1,Documents=1)
def first(section):
    return lib.query(section,"","","","",0,60)["rows"][0]
vid=first("Videos")
assert vid["label"]=="Knowledge & Learning"
assert not lib.change("label","Movies",vid["fid"])
assert not lib.change("create","Mix",first("Music")["fid"])
assert not lib.change("scan")
wait_scan()
lib.refresh()
assert first("Videos")["label"]=="Movies"
assert lib.query("Music","Track","","wav","Mix",0,60)["total"]==1
QQuickStyle.setStyle("Material")
engine=QQmlApplicationEngine()
lib.shutdown()
lib=Library()
lib.setup(engine)
app.files={}
app.load()
app.status["busy"]=True
engine.load(QUrl.fromLocalFile(str(BASE / "Main.qml")))
w=engine.rootObjects()[0]
lib.attach(w)
from PySide6.QtTest import QTest
from PySide6.QtMultimedia import QMediaDevices
# Hosted CI runners have no sound device. Then the EQ and meter checks are skipped and reported, nothing else.
AUDIO=bool(QMediaDevices.audioOutputs()) and not os.environ.get("LUMA_NO_AUDIO")
if not AUDIO:
    print("SKIPPED: no audio output device, so EQ, meter and audio sink checks do not run")
QTest.qWait(400)
assert w.property("result")["total"]==4, "Saved index should appear during the startup scan"
app.status["busy"]=False
QTest.qWait(400)
w.setProperty("volume",0.5)
assert abs(lib.eq.volume-0.25)<1e-6
w.setProperty("silent",True)
assert lib.eq.volume==0
w.setProperty("silent",False)
assert w.sizeText(1536)=="1.5 KB" and w.sizeText(5*1024**3)=="5.0 GB"
assert lib.reveal("missing")
assert w.findChild(QObject,"cardMenu") and w.findChild(QObject,"keysHelp")
# Home shows rows, not the grid; favorites flow through rows, grid and filter.
w.go(0)
assert w.property("homeRows")
shelf_view=w.findChild(QObject,"shelfView")
assert shelf_view.property("visible")
keys=[s["key"] for s in w.property("shelves")]
assert "added" in keys and "favorites" not in keys, keys
pic=first("Pictures")
assert w.toggleFavorite(pic)
keys=[s["key"] for s in w.property("shelves")]
assert "favorites" in keys, keys
w.goFiltered("Home",":favorites",0)
assert not w.property("homeRows") and w.property("result")["total"]==1
assert w.property("result")["rows"][0]["fav"]
w.go(0)
assert w.property("homeRows") and not w.property("homeAll")
assert not w.toggleFavorite(pic)
def grab(name):
    QTest.qWait(850 if name=="pdf" else 350)
    image=w.grabWindow()
    assert not image.isNull()
    if name=="pdf":
        assert image.pixelColor(500,400).lightness()>230
    if "--screenshots" in sys.argv:
        assert image.save(name+".png")
def wait_until(ready, seconds=4):
    for _ in range(int(seconds*25)):
        if ready():
            return
        QTest.qWait(40)
    raise TimeoutError("Media did not become ready")
thumbs=app.home/"thumbs"
expected=2 if shutil.which("ffmpeg") else 1
wait_until(lambda: len(list(thumbs.glob("*.jpg")))>=expected)
assert lib.thumb(first("Pictures")["fid"]).endswith(".jpg")
assert lib.thumbUsage()["count"]==expected
assert (nested/"Course 01.mp4").read_bytes()==original
grab("preview")
viewer=w.findChild(QObject,"viewer")
for page in [4,3,2]:
    w.go(page)
    w.openAt(0)
    grab("section"+str(page))
    if page==3:
        assert w.property("timelineOn") and w.findChild(QObject,"timeline").property("count")>=2
        assert w.findChild(QObject,"filmstrip") is not None
        w.setProperty("showFacts",True)
        QTest.qWait(150)
        assert w.findChild(QObject,"factsPanel").property("visible")
        w.setProperty("showFacts",False)
        zoomer=w.findChild(QObject,"zoomer")
        zoomer.rotate(90)
        assert zoomer.property("turn")==90 and zoomer.property("sideways")
        zoomer.rotate(-90)
        zoomer.zoomAt(2.0,100.0,100.0)
        assert abs(zoomer.property("zoom")-2.0)<1e-6 and zoomer.property("interactive")
        zoomer.reset()
        assert zoomer.property("zoom")==1
    viewer.close()
    QTest.qWait(350)
lib.clearThumbs()
assert lib.thumbUsage()["count"]==0
w.playAt(lib.enqueue(False,0))
audio=w.findChild(QObject,"audio")
if AUDIO:
    wait_until(lambda: lib.eq.device and lib.eq.sink.processedUSecs()>0)
    assert audio.property("duration")>0
    assert w.property("hasEQ") and lib.eq.device
    w.setGains([5,2,0,-1,0])
    assert lib.eq.filter.bands[0][0] > 1
    assert lib.eq.sink.processedUSecs()>0
else:
    wait_until(lambda: audio.property("duration")>0)
grab("music")
w.go(2)
w.setMusicView("albums")
QTest.qWait(200)
assert w.property("musicGroups") and len(w.property("groups"))==1
w.openAlbum(w.property("groups")[0])
QTest.qWait(200)
assert w.property("musicDetail") and w.property("result")["total"]==1
assert w.findChild(QObject,"musicHead").property("visible")
w.setMusicView("artists")
QTest.qWait(150)
assert len(w.property("groups"))==1
w.setMusicView("songs")
queue=w.findChild(QObject,"queuePanel")
queue.open()
QTest.qWait(250)
assert queue.property("opened") and queue.property("total")==lib.queueLength()
assert lib.enqueueSection(False)==0 and lib.queueLength()==lib.refresh()["counts"]["Music"]
queue.close()
# A user playlist shows as a list in its own order, without the sort control, and can be renamed.
w.setProperty("playlist","Mix")
w.updateResults(False)
QTest.qWait(150)
assert w.property("userList") and w.property("canArrange") and w.findChild(QObject,"grid").property("listMode")
assert not w.findChild(QObject,"sort").property("visible") and w.property("result")["total"]==1
panel=w.findChild(QObject,"listPanel")
panel.ask("rename","Mix")
QTest.qWait(250)
name_field=w.findChild(QObject,"listName")
assert name_field.property("activeFocus") and name_field.property("selectedText")=="Mix"
name_field.setProperty("text","Mix Tunes")
QTest.keyClick(w,Qt.Key_Return)
QTest.qWait(250)
assert not panel.property("opened") and w.property("playlist")=="Mix Tunes" and list(app.state["lists"])==["Mix Tunes"]
assert w.property("result")["total"]==1
assert not lib.renamePlaylist("Mix Tunes","Mix")
w.setProperty("playlist","")
w.updateResults(False)
# The saved queue comes back paused at the saved place.
w.closeAudio()
assert lib.enqueueSection(False)==0
lib.saveQueuePlace(0,1500)
w.setProperty("queueRestored",False)
w.restoreQueue()
wait_until(lambda: audio.property("position")>=1400)
assert w.property("song").toVariant()["fid"] and not audio.property("playing")
# Sleep timer: a short timer fades, pauses and switches itself off; End of track and Off are kept as state.
assert w.findChild(QObject,"sleepButton").property("visible")
w.setSleep(-1)
assert w.property("sleepAtEnd") and not w.property("sleepUntil")
w.setSleep(0.002)                                  # about 120 ms
assert w.property("sleepUntil")>0 and not w.property("sleepAtEnd") and w.property("sleepFade")<1
wait_until(lambda: not w.property("sleepUntil"), 5)
assert w.property("sleepFade")==1 and not audio.property("playing") and w.property("sleepLeft")==0
w.setSleep(30)
assert 29*60000<w.property("sleepLeft")<=30*60000 and w.property("sleepFade")==1
w.setSleep(0)
assert not w.property("sleepUntil") and not w.property("sleepAtEnd")
w.closeAudio()
eq=w.findChild(QObject,"eq")
eq.open()
grab("equalizer")
eq.close()
QTest.qWait(250)
w.go(1)
assert w.property("songIndex")==0
if shutil.which("ffmpeg"):
    w.openAt(0)
    QTest.qWait(700)
    video=w.findChild(QObject,"video")
    assert video.property("duration")>0 and not audio.property("playing")
    video.setProperty("position",3000)
    grab("video")
    assert video.property("position")>=2800
    # Picture-in-picture keeps the same player going in a small window, and Back returns to the viewer.
    w.enterPip()
    QTest.qWait(400)
    pip=w.findChild(QObject,"pipWindow")
    assert w.property("pipActive") and pip.property("visible") and not viewer.property("visible")
    assert video.property("source").toString() and video.property("position")>=2800, "the video goes on"
    w.returnFromPip()
    QTest.qWait(300)
    assert viewer.property("visible") and not pip.property("visible") and video.property("source").toString()
    viewer.close()
    QTest.qWait(300)
    # Reaching the end marks it watched and offers the next video in the row.
    row=w.property("result")["rows"][0]
    w.openIn([row,row],0,False)
    QTest.qWait(700)
    video.setProperty("position",video.property("duration")-150)
    up=w.findChild(QObject,"upNext")
    wait_until(lambda: up.property("running"))
    w.playNextVideo()
    QTest.qWait(300)
    assert w.property("current")==1 and not up.property("running")
    viewer.close()
    QTest.qWait(300)
    assert lib.resumeAt(row["fid"])==0
w.closeAudio()
if shutil.which("ffmpeg"):
    subprocess.run(["ffmpeg","-loglevel","error","-i",str(root/"Track 1.wav"),"-i",str(root/"Screenshot.png"),"-map","0:a","-map","1:v","-c:v","png","-disposition:v","attached_pic",str(root/"Track 2.mp3")],check=True)
    assert not lib.change("scan")
    wait_scan()
    w.reload()
    w.go(2)
    index=next(i for i,v in enumerate(lib.results) if v["ext"]=="mp3")
    w.playAt(lib.enqueue(False,index))
    wait_until(lambda: w.property("artwork"))
    assert w.property("artwork")
    grab("embedded")
    w.closeAudio()
from PySide6.QtGui import QPdfWriter
writer=QPdfWriter(str(root/"Example.pdf"))
p=QPainter(writer)
p.drawText(200,1000,"Luma PDF sample")
p.end()
del writer
assert not lib.change("scan")
wait_scan()
w.reload()
w.go(4)
idx=next(i for i,v in enumerate(lib.results) if v["ext"]=="pdf")
w.openAt(idx)
grab("pdf")
assert w.findChild(QObject,"pdf").property("pageCount")==1
viewer.close()
QTest.qWait(300)
# PDF reader: toolbar, outline, find with a count, the remembered page and Continue reading.
import docfixtures
docfixtures.pdf(root/"Atlas.pdf", pages=("First page aardvark", "Second page café", "Third page zebra"))
assert not lib.change("scan")
wait_scan()
w.reload()
w.go(4)
def open_doc(name):
    idx=next(i for i,v in enumerate(lib.results) if v["name"]==name)
    w.openAt(idx)
open_doc("Atlas.pdf")
wait_until(lambda: w.findChild(QObject,"pdfView") is not None)
pdf_view=w.findChild(QObject,"pdfView")
wait_until(lambda: pdf_view.property("pageCount")==3)
QTest.qWait(400)
outline=w.findChild(QObject,"outline")
assert outline.property("visible") and outline.property("rows")==3, outline.property("rows")
assert w.findChild(QObject,"pageCount").property("text")=="of 3"
w.findChild(QObject,"findField").setProperty("text","zebra")
wait_until(lambda: w.findChild(QObject,"finder").property("count")==1)
pdf_view.findNext(1)
QTest.qWait(500)
assert w.findChild(QObject,"findCount").property("text")=="1 of 1"
assert pdf_view.property("currentPage")==2, pdf_view.property("currentPage")
grab("pdf_find")
pdf_view.goPage(1)
QTest.qWait(400)
assert pdf_view.property("currentPage")==1
pdf_fid=pdf_view.property("fid")
viewer.close()
QTest.qWait(300)
assert lib.readingAt(pdf_fid)==1, "the page is remembered when the PDF closes"
w.go(0)
QTest.qWait(300)
shelf=next(s for s in w.property("shelves") if s["key"]=="reading")
assert [r["name"] for r in shelf["rows"]]==["Atlas.pdf"] and abs(shelf["rows"][0]["progress"]-2/3)<1e-6
w.go(4)
open_doc("Atlas.pdf")
wait_until(lambda: w.findChild(QObject,"pdfView") is not None)
pdf_view=w.findChild(QObject,"pdfView")
wait_until(lambda: pdf_view.property("pageCount")==3)
QTest.qWait(500)
assert pdf_view.property("currentPage")==1, "reopens at the remembered page"
pdf_view.setZoom(2)
QTest.qWait(300)
assert w.findChild(QObject,"zoomLevel").property("text")=="200%"
pdf_view.setZoom(1)
viewer.close()
QTest.qWait(300)
# Opened from a search hit inside the PDF: lands on the hit's page with find filled in.
lib.queue_documents()
wait_until(lambda: not lib.text_reader.busy, 30)   # CI runners read slowly
w.go(0)
w.findChild(QObject,"searchField").setProperty("text","zebra")
w.updateResults(False)
wait_until(lambda: [r["name"] for r in lib.results]==["Atlas.pdf"])
QTest.qWait(200)
w.openAt(0)
wait_until(lambda: w.findChild(QObject,"pdfView") is not None)
pdf_view=w.findChild(QObject,"pdfView")
wait_until(lambda: pdf_view.property("pageCount")==3)
QTest.qWait(600)
assert w.findChild(QObject,"findField").property("text")=="zebra"
assert pdf_view.property("currentPage")==2, pdf_view.property("currentPage")
viewer.close()
QTest.qWait(300)
w.findChild(QObject,"searchField").setProperty("text","")
w.updateResults(False)
QTest.qWait(300)
assert w.findChild(QObject,"pdfView") is None
(root/"Atlas.pdf").rename(root/"Atlas renamed.pdf")      # a closed PDF is not held open: it can be renamed
(root/"Atlas renamed.pdf").unlink()
assert not lib.change("scan")
wait_scan()
w.reload()
# Search inside documents: a card found by its contents shows the words around the match.
lib.queue_documents()
wait_until(lambda: not lib.text_reader.busy, 30)   # CI runners read slowly
w.go(0)
field=w.findChild(QObject,"searchField")
field.setProperty("text","content")
w.updateResults(False)
wait_until(lambda: [r["name"] for r in lib.results]==["Project notes.txt"])   # arrives from the search thread
QTest.qWait(300)
def items_named(item, name):
    for child in item.childItems():
        if child.objectName()==name:
            yield child
        yield from items_named(child, name)
lines=[o for o in items_named(w.contentItem(),"snippet") if o.property("visible")]
assert lines and "<b>" in lines[0].property("text") and "content" in lines[0].property("text").lower(), [o.property("text") for o in lines]
grab("search_inside")
field.setProperty("text","")
w.updateResults(False)
# Office previews: prepared off the window thread; a sheet grid with tabs, slide cards, headings and tables.
for name, writer in (("Budget.xlsx", docfixtures.xlsx), ("Deck.pptx", docfixtures.pptx), ("Report.docx", docfixtures.docx)):
    writer(root/name)
assert not lib.change("scan")
wait_scan()
w.reload()
w.go(4)
def open_preview(name):
    open_doc(name)
    wait_until(lambda: w.findChild(QObject,"docPreview") is not None)
    view=w.findChild(QObject,"docPreview")
    wait_until(lambda: view.property("kind") not in ("", "opening"))
    QTest.qWait(300)
    return view
view=open_preview("Budget.xlsx")
assert view.property("kind")=="sheets", view.property("kind")
assert w.findChild(QObject,"sheetTabs").property("count")==2
assert w.findChild(QObject,"sheetGrid").property("count")==4      # rows 1, 2, an empty 3 and the date in 4
grab("sheet")
viewer.close()
QTest.qWait(300)
assert w.findChild(QObject,"docPreview") is None
view=open_preview("Deck.pptx")
assert view.property("kind")=="slides" and w.findChild(QObject,"previewSlides").property("count")==3
notes=[o.property("text") for o in items_named(w.contentItem(),"slideNotes") if o.property("visible")]
assert any("tangerine" in n for n in notes), notes
grab("slides")
viewer.close()
QTest.qWait(300)
view=open_preview("Report.docx")
assert view.property("kind")=="flow"
heads=[o.property("text") for o in items_named(w.contentItem(),"previewHeading")]
assert "Quarterly report" in heads and "Outlook nightjar" in heads, heads
assert list(items_named(w.contentItem(),"previewTable"))
grab("document_flow")
# Open in app: asks first, then hands the file to Windows (recorded here, so no app starts).
launched=[]
lib.launch=lambda url: launched.append(url.toLocalFile()) or True
from PySide6.QtCore import QMetaObject
QMetaObject.invokeMethod(w.findChild(QObject,"openExternal"),"click")
QTest.qWait(300)
ask=w.findChild(QObject,"openAsk")
assert ask.property("visible") and ask.property("kind")=="Word document" and not launched
grab("open_in_app")
QMetaObject.invokeMethod(w.findChild(QObject,"openConfirm"),"click")
QTest.qWait(300)
assert not ask.property("visible") and [os.path.basename(p) for p in launched]==["Report.docx"], launched
assert viewer.property("visible"), "the viewer stays open"
viewer.close()
QTest.qWait(300)
# Opened from a search hit on the second sheet, the preview shows that sheet.
lib.queue_documents()
wait_until(lambda: not lib.text_reader.busy, 30)   # CI runners read slowly
w.go(0)
field.setProperty("text","zucchini")
w.updateResults(False)
wait_until(lambda: [r["name"] for r in lib.results]==["Budget.xlsx"])
QTest.qWait(200)
w.openAt(0)
wait_until(lambda: w.findChild(QObject,"docPreview") is not None)
view=w.findChild(QObject,"docPreview")
wait_until(lambda: view.property("kind")=="sheets")
QTest.qWait(200)
assert view.property("sheetIndex")==1
viewer.close()
QTest.qWait(300)
field.setProperty("text","")
w.updateResults(False)
for name in ("Budget.xlsx", "Deck.pptx", "Report.docx"):
    (root/name).unlink()                     # previews never hold the file
assert not lib.change("scan")
wait_scan()
w.reload()
# Courses: a folder of modules becomes a course with a card, a page, Continue and Keep learning on Home.
course_dir=root/"Course Atlas"
for rel in ("Module 1/Lesson 1.mp4","Module 1/Lesson 2.mp4","Module 2/Lesson 3.mp4"):
    (course_dir/rel).parent.mkdir(parents=True, exist_ok=True)
    (course_dir/rel).write_bytes(b"lesson "+rel.encode())
assert not lib.change("scan")
wait_scan()
w.reload()
w.go(0)
w.refreshShelves()
QTest.qWait(300)
learning=next(s for s in w.property("shelves") if s["key"]=="learning")
assert learning["rows"][0]["title"]=="Course Atlas" and learning["rows"][0]["name"]=="Lesson 1.mp4", learning["rows"][0]
w.go(1)
w.setVideoView("courses")
QTest.qWait(300)
cards=w.property("courseCards")
assert [c["name"] for c in cards]==["Course Atlas"], cards
assert w.findChild(QObject,"courseView").property("visible") and not w.findChild(QObject,"grid").property("visible")
grab("courses")
w.openCourse(cards[0]["id"])
QTest.qWait(300)
assert w.findChild(QObject,"courseHead").property("visible")
assert w.findChild(QObject,"courseTitle").property("text")=="Course Atlas"
assert [r["name"] for r in lib.results]==["Lesson 1.mp4","Lesson 2.mp4","Lesson 3.mp4"]
grab("course_page")
w.continueCourse()
QTest.qWait(400)
assert viewer.property("visible") and w.property("file")["name"]=="Lesson 1.mp4"
# The fake lesson cannot play: the viewer says why and offers the file's place.
problem=w.findChild(QObject,"playProblem")
wait_until(lambda: problem.property("visible"), 15)
assert "Luma" in w.findChild(QObject,"playReason").property("text"), w.findChild(QObject,"playReason").property("text")
grab("unplayable")
assert lib.nextInFolder(w.property("file")["fid"])["name"]=="Lesson 2.mp4"
# Bookmarks and notes: B and Shift+N, typing N in a note does not skip the lesson, the panel lists both.
lesson=w.property("file")["fid"]
marks=w.findChild(QObject,"marksPanel")
# Shortcuts need the window to be active; a slow runner may still be settling after the viewer opened.
w.requestActivate()
wait_until(lambda: w.isActive() and viewer.property("playingVideo"), 10)
QTest.keyClick(w,Qt.Key_B)
wait_until(lambda: len(lib.marks(lesson))>0, 5)
assert [m["kind"] for m in lib.marks(lesson)]==["bookmark"], lib.marks(lesson)
QTest.keyClick(w,Qt.Key_N,Qt.ShiftModifier)
wait_until(lambda: marks.property("typing"), 5)
assert marks.property("visible") and marks.property("typing"), "Shift+N opens the note editor"
for ch in "Nested scopes note":
    QTest.keyClick(w,ch)
QTest.keyClick(w,Qt.Key_Return,Qt.ControlModifier)
QTest.qWait(200)
assert w.property("file")["name"]=="Lesson 1.mp4", "typing N in a note must not jump to the next lesson"
assert [(m["kind"],m["text"]) for m in lib.marks(lesson)]==[("bookmark",""),("note","Nested scopes note")], lib.marks(lesson)
assert len(marks.property("rows"))==2 and not marks.property("typing"), (marks.property("rows"), marks.property("typing"), marks.property("editing"))
grab("marks")
hit=lib.query("Videos","nested scopes","","","",0,60)["rows"]
assert [r["fid"] for r in hit]==[lesson] and hit[0]["where"]=="Note 0:00", hit
for m in lib.marks(lesson):
    lib.deleteMark(m["kind"],m["id"])
# Picture-in-picture: P hands the player to a small window; Back returns it; opening another file ends it.
# The fake lesson cannot play, so the window is checked through the functions the P key and buttons call.
pip=w.findChild(QObject,"pipWindow")
video=w.findChild(QObject,"video")
w.setProperty("pipActive",True)
QMetaObject.invokeMethod(pip,"show")
QTest.qWait(200)
viewer.close()
QTest.qWait(300)
assert w.property("file")["name"]=="Lesson 1.mp4", "closing the viewer for picture-in-picture keeps the video"
w.returnFromPip()
QTest.qWait(300)
assert viewer.property("visible") and not pip.property("visible") and not w.property("pipActive")
w.setProperty("pipActive",True)
w.closePip()
QTest.qWait(200)
left=w.property("file")
left=left.toVariant() if hasattr(left,"toVariant") else left
assert not w.property("pipActive") and not (left or {}).get("fid"), "closing picture-in-picture ends the video"
assert video.property("source").toString()==""
viewer.close()
QTest.qWait(300)
lib.markWatched(cards[0]["id"],"Module 1",True)
w.refreshAfterWatched()
QTest.qWait(200)
info=w.property("courseInfo")
assert info["done"]==2 and info["next"]["name"]=="Lesson 3.mp4", info
assert "2 of 3 lessons" in w.findChild(QObject,"courseLine").property("text")
lib.markWatched(cards[0]["id"],"*",False)
# Topic chips filter the Courses view; Label this folder offers Undo.
app.state["topics"]={"Maps":["atlas"]}
w.setVideoView("courses")
QTest.qWait(300)
jsv=lambda v: v.toVariant() if hasattr(v,"toVariant") else v
assert jsv(w.property("courseTopics"))==["Maps"], jsv(w.property("courseTopics"))
w.setProperty("courseTopic","Maps")          # what a topic chip does
QTest.qWait(150)
assert w.property("courseTopic")=="Maps" and len(jsv(w.property("shownCourses")))==1
del app.state["topics"]
w.setProperty("courseTopic","")
module2=str(course_dir/"Module 2")
w.labelFolder(module2,"Unsorted")
QTest.qWait(300)
undo=w.findChild(QObject,"undoToast")
assert undo.property("visible") and "Unsorted" in undo.property("text"), undo.property("text")
assert lib.folderRule(module2)=="Unsorted"
lesson3=lambda: next(i["label"] for i in lib.by_id.values() if i["path"].endswith("Lesson 3.mp4") and "Atlas" in i["path"])
assert lesson3()=="Unsorted"
grab("undo")
QMetaObject.invokeMethod(w.findChild(QObject,"undoButton"),"clicked")
QTest.qWait(300)
assert not undo.property("visible") and lib.folderRule(module2)=="" and "rules" not in app.state
assert lesson3()=="Knowledge & Learning"
w.setVideoView("files")
assert not w.findChild(QObject,"courseView").property("visible")
shutil.rmtree(course_dir)
assert not lib.change("scan")
wait_scan()
w.reload()
w.resize(690,580)
w.go(1)
grab("narrow")
# Storage: the space report opens from the toolbar, matches the index, drills into a source and comes back.
plain=lambda v: v.toVariant() if hasattr(v,"toVariant") else v
assert w.findChild(QObject,"storageButton").property("visible")
storage_panel=w.findChild(QObject,"storagePanel")
storage_panel.open()
wait_until(lambda: (plain(storage_panel.property("report")) or {}).get("ready"), 10)
report=plain(storage_panel.property("report"))
assert report["files"]==len(app.files) and report["bytes"]==sum(r[3] for r in app.files.values()), report["files"]
assert any(r["path"]==str(root) and r["files"]>0 for r in report["roots"]), report["roots"]
assert report["largest"] and report["kinds"]
grab("storage")
storage_panel.openFolder(str(root))
QTest.qWait(300)
folder=plain(storage_panel.property("folder"))
assert folder["path"]==str(root) and folder["entries"] and folder["parent"]=="", folder.get("path")
assert w.findChild(QObject,"folderEntries").property("count")==len(folder["entries"])
sub=next((e for e in folder["entries"] if e["kind"]=="folder"), None)
if sub:
    storage_panel.openFolder(sub["path"])
    QTest.qWait(200)
    assert plain(storage_panel.property("folder"))["parent"]==str(root)
assert lib.revealFolder("C:\\Windows"), "folders outside the sources are not shown"
# Duplicates: nothing is read before Find duplicates; then two identical copies form one group.
storage_panel.close()
copies=root/"Copies"
copies.mkdir()
twin=os.urandom(200*1024)
for name in ("twin a.bin","twin b.bin"):
    (copies/name).write_bytes(twin)
(copies/"same size.bin").write_bytes(os.urandom(200*1024))
assert not lib.change("scan")
wait_scan()
w.reload()
storage_panel.open()
storage_panel.setProperty("tab","duplicates")
QTest.qWait(300)
assert not plain(storage_panel.property("dup"))["status"]["started"] and w.findChild(QObject,"findDupes").property("visible")
assert not (app.home/"dup.db").exists() or not lib.dups.known, "nothing hashed before the user asks"
lib.findDuplicates()
wait_until(lambda: plain(storage_panel.property("dup")).get("count")==1, 20)
dup=plain(storage_panel.property("dup"))
assert {c["name"] for c in dup["groups"][0]["copies"]}=={"twin a.bin","twin b.bin"} and dup["wasted"]==200*1024, dup
assert w.findChild(QObject,"dupGroups").property("count")==1
grab("duplicates")
assert (copies/"twin a.bin").read_bytes()==twin
storage_panel.setProperty("tab","health")
QTest.qWait(300)
health=plain(storage_panel.property("health"))
expected=lib.healthReport()
assert health["issues"]==expected["issues"], (health["issues"], expected["issues"])
summary=w.findChild(QObject,"healthSummary").property("text")
assert (str(expected["issues"]) in summary) if expected["issues"] else summary.startswith("Everything"), summary
grab("health")
storage_panel.close()
shutil.rmtree(copies)
assert not lib.change("scan")
wait_scan()
w.reload()
QTest.qWait(200)
w.findChild(QObject,"sources").open()
QTest.qWait(300)
assert w.findChild(QObject,"leaveOut").property("visible")
# Leave a subfolder out, write into it (live watching must ignore it), then include it again.
assert lib.change("exclude",str(nested)), "a registered folder cannot be left out"
backups=root/"Old backups"
backups.mkdir()
assert not lib.change("exclude",str(backups))
wait_scan()
w.reload()
QTest.qWait(200)
assert w.findChild(QObject,"excludeList").property("visible")
(backups/"archive notes.txt").write_text("old")
QTest.qWait(3500)
in_docs=lambda: any(r["name"]=="archive notes.txt" for r in lib.query("Documents","","","","",2,200)["rows"])
assert not in_docs(), "files in a left-out folder stay out"
grab("folders")
assert not lib.change("include",str(backups))
wait_scan()
w.reload()
QTest.qWait(200)
assert not w.findChild(QObject,"excludeList").property("visible") and in_docs()
# Pause and resume show in the scan line. (Pausing a real scan is covered by test_upgrade.py;
# this tiny library scans faster than a click, so the paused state is presented directly.)
app.status.update(busy=True,paused=True)
w.setProperty("scan",lib.status())
QTest.qWait(400)
assert w.findChild(QObject,"pauseScan").property("text")=="Resume", w.findChild(QObject,"pauseScan").property("text")
assert w.findChild(QObject,"scanLine").property("text").startswith("Paused")
app.status.update(busy=False,paused=False)
QTest.qWait(400)
assert not lib.change("remove",str(root))
wait_scan()
assert not lib.change("remove",str(nested))
wait_scan()
assert not lib.source(vid["fid"]).isValid()
assert (nested/"Course 01.mp4").read_bytes()==original
w.close()
engine.deleteLater()
QTest.qWait(100)
del engine
QTest.qWait(100)
prefs=(app.home/"ui.ini").read_text()
assert "volume=0.5" in prefs and "page=1" in prefs, prefs
lib.shutdown()
print("Desktop smoke passed")


