import tempfile,os,threading,wave,zipfile
import ci
ci.install("check.py")      # on GitHub, a failure here also becomes a readable annotation
from pathlib import Path
with tempfile.TemporaryDirectory() as t:
 os.environ['LOCALAPPDATA']=t
 import app
 root=Path(t)/'Media'
 root.mkdir()
 for name in ['Screenshot_001.PNG','a.jpg','movie.mp4','notes.txt','test.zip','a.bin']:
    (root/name).write_bytes(b'abcdef')
 with wave.open(str(root/'song.wav'),'wb') as w:
    w.setparams((1,2,8000,0,'NONE','NONE'));w.writeframes(bytes(32000))
 with zipfile.ZipFile(root/'example.docx','w') as z:
    z.writestr('word/document.xml','<doc><p><t>Sample text</t></p></doc>')
 server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
 app.origin='http://127.0.0.1:'+str(server.server_port)
 threading.Thread(target=server.serve_forever,daemon=True).start()
 import urllib.request as u,json,time
 url=app.origin+app.key
 def post(a,v):return u.urlopen(u.Request(url+'action',json.dumps([a,v]).encode(),headers={'Origin':app.origin})).read()
 post('add',str(root))
 while app.status['busy']:time.sleep(.01)
 files=json.load(u.urlopen(url+'index'))['files']
 print([v[1] for v in files.values()])
 assert len(files)==8
 for k,v in files.items():
    if v[2]=='docx':assert json.load(u.urlopen(url+'preview/'+k))=='Sample text'
    if v[2]=='wav':assert u.urlopen(u.Request(url+'media/'+k,headers={'Range':'bytes=2-5'})).read()==Path(v[0]).read_bytes()[2:6]
 post('lists',{'Road':['song.wav']})
 assert json.loads(app.config.read_text())['lists']['Road']==['song.wav']
 print('Passed')
 fid=next(k for k,v in files.items() if v[1]=='Videos')
 post('label',[fid,'Knowledge & Learning'])
 post('scan',None)
 while app.status['busy']:time.sleep(.01)
 assert json.load(u.urlopen(url+'index'))['labels'][fid]=='Knowledge & Learning'
 assert json.loads(app.config.read_text())['labels'][fid]=='Knowledge & Learning'
 post('label',[fid,''])
 assert not app.state['labels']
 print('Classification persistence passed')
