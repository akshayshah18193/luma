import hashlib
import os, re, json, threading, secrets, sys, subprocess, zipfile
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.etree import ElementTree as ET

groups = {
 'Photos':'jpg jpeg png webp gif avif heic heif bmp tif tiff dng raw cr2 nef',
 'Videos':'mp4 webm mkv avi mov m4v mpg mpeg wmv flv 3gp ts mts',
 'Music':'mp3 wav m4a aac ogg opus flac wma aiff',
 'Documents':'pdf doc docx xls xlsx ppt pptx txt md csv rtf odt ods odp epub log json',
 'Archives':'zip rar 7z tar gz bz2 xz iso'}
types={x:g for g,s in groups.items() for x in s.split()}
mime=dict(zip('jpg jpeg png gif webp bmp avif mp4 webm mov m4v mp3 wav m4a aac ogg opus flac pdf'.split(),
'image/jpeg image/jpeg image/png image/gif image/webp image/bmp image/avif video/mp4 video/webm video/quicktime video/mp4 audio/mpeg audio/wav audio/mp4 audio/aac audio/ogg audio/ogg audio/flac application/pdf'.split()))
home=Path(os.getenv('LOCALAPPDATA',Path.home()))/'LumaLocal'
home.mkdir(exist_ok=True)
config=home/'library.json'
state=json.loads(config.read_text('utf8')) if config.exists() else dict(roots=[],lists={})
state.setdefault('labels',{})
state.setdefault('exclude',[])
files={}
status=dict(busy=False,count=0,errors=0,message='',paused=False)
lock=threading.Lock()
stop=threading.Event()
pause=threading.Event()      # set while a scan is paused
publish=threading.Lock()     # one writer of files and index.db at a time: full scans and live updates
delta=None                   # (before, after, upserts, removed) of the last live update, for incremental views
moves={}                     # {old fid: (new fid, old path)} found by scans, waiting for user data to follow
PROBLEM_CAP=200
problems={'folders': [], 'files': []}   # places the running full scan could not read, at most PROBLEM_CAP of each
index_path=home/'index.db'
index_mode='pending'  # pending, synced, rewrite (last save failed) or off (newer schema)


def load():
    """Show the last saved index immediately. A rescan refreshes it afterwards."""
    global files, index_mode
    import store
    try:
        files, last = store.load(index_path)
        status.update(last)
        index_mode = 'synced'
        moves.update(store.load_moves(index_path))
    except store.NewerIndex:
        index_mode = 'off'
        status['message'] = 'Index created by a newer Luma. Using a temporary index.'
    except Exception:
        index_mode = 'rewrite'
        status['message'] = 'Saved index unavailable. Rescanning.'

def save():
    tmp=config.with_suffix('.tmp')
    tmp.write_text(json.dumps(state),'utf8')
    tmp.replace(config)

SCREEN = re.compile(r'screen[ _-]?(shot|capture)|snipping tool', re.I)
SKIP = {'$recycle.bin', 'system volume information'}


def file_id(path):
    return hashlib.sha256(os.path.normcase(path).encode('utf8', 'surrogatepass')).hexdigest()[:24]


def merge(previous, found, failed, now):
    """Reuse unchanged records and keep those under unreadable folders.

    Returns the ids to write, the ids to delete and counts."""
    upserts = []
    added = 0
    for fid, record in found.items():
        old = previous.get(fid)
        if old is not None and old[:5] == record:
            found[fid] = old
        else:
            record.append(old[5] if old else now)
            upserts.append(fid)
            added += old is None
    retained = 0
    if failed:
        for fid, record in previous.items():
            if fid in found:
                continue
            folder = os.path.normcase(os.path.dirname(record[0]))
            while folder not in failed:
                parent = os.path.dirname(folder)
                if parent == folder:
                    break
                folder = parent
            else:
                found[fid] = record
                retained += 1
    removed = [fid for fid in previous if fid not in found]
    return upserts, removed, dict(added=added, changed=len(upserts) - added, removed=len(removed), retained=retained)


def skipped():
    """Folders never indexed: user exclusions and Luma's own data folder (normalized case)."""
    return {os.path.normcase(p) for p in state.get('exclude', [])} | {os.path.normcase(str(home))}


def inside(key, folders):
    """True when the normalized path key is one of folders or lies beneath one."""
    return any(key == f or key.startswith(os.path.join(f, '')) for f in folders)


cancelled=threading.Event()  # Cancel, unlike closing Luma, also forgets a saved paused scan
checkpoint=None              # set by a running scan: saves where it is when it pauses, so closing Luma keeps it


def proceed(current=None):
    """Hold here while paused. False once the scan is cancelled. current is a folder being listed, which a
    saved scan lists again on resume."""
    if pause.is_set() and not stop.is_set() and checkpoint:
        checkpoint(current)
    while pause.is_set() and not stop.is_set():
        stop.wait(0.2)
    return not stop.is_set()


SCAN_STATE_VERSION = 1


def scan_state_path():
    return home / 'scan.json'


def save_scan_state(roots, skip, pending, found, seen, failed, current=None):
    """Write a paused scan's progress next to index.db: the folders still to list and the files found so far."""
    if current:
        pending = pending + [current]
        seen = seen - {os.path.normcase(current)}
    data = dict(version=SCAN_STATE_VERSION, roots=roots, skip=sorted(skip), pending=pending, found=found,
                seen=sorted(seen), failed=sorted(failed), errors=status.get('errors', 0))
    path = scan_state_path()
    try:
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data), 'utf8')
        tmp.replace(path)
    except OSError:
        pass                      # a paused scan that cannot be saved is simply scanned again next time


def drop_scan_state():
    try:
        scan_state_path().unlink()
    except OSError:
        pass


def load_scan_state():
    """A saved paused scan for the current folders and left-out folders, or None. Anything odd discards it."""
    path = scan_state_path()
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text('utf8'))
        ok = (data.get('version') == SCAN_STATE_VERSION and data.get('roots') == state['roots']
              and data.get('skip') == sorted(skipped()) and isinstance(data.get('pending'), list)
              and isinstance(data.get('found'), dict)
              and all(isinstance(p, str) for p in data['pending'])
              and all(isinstance(r, list) and len(r) == 5 for r in data['found'].values()))
        if ok:
            return data
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    drop_scan_state()
    return None


def entry_record(path, name, info):
    ext = os.path.splitext(name)[1][1:].lower()
    cat = types.get(ext, 'Other')
    if cat == 'Photos' and SCREEN.search(path):
        cat = 'Screenshots'
    return [path, cat, ext, info.st_size, int(info.st_mtime)]


def note_problem(kind, path):
    """Remember a folder or file the scan could not read, for the Storage panel's Health tab."""
    listed = problems[kind]
    if len(listed) < PROBLEM_CAP:
        listed.append(path)


def walk(top, found, seen, failed, skip, counting, pending=None):
    """Add every file under top (or under the folders in pending) to found, one directory listing at a time.
    False when cancelled."""
    import stat
    pending = [top] if pending is None else pending
    while pending:
        if not proceed():
            return False
        directory = pending.pop()
        key = os.path.normcase(directory)
        if key in seen or key in skip:
            continue
        seen.add(key)
        if counting:
            status['folders'] = len(seen)
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if (pause.is_set() or stop.is_set()) and not proceed(directory):
                        return False
                    try:
                        # Windows fills the no-follow stat from FindFirstFile.
                        info = entry.stat(follow_symlinks=False)
                        if getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                            continue
                        if stat.S_ISDIR(info.st_mode):
                            if entry.name.lower() not in SKIP:
                                pending.append(entry.path)
                            continue
                        if not stat.S_ISREG(info.st_mode):
                            continue
                        found[file_id(entry.path)] = entry_record(entry.path, entry.name, info)
                        if counting:
                            status['count'] = len(found)
                    except OSError:
                        if counting:
                            status['errors'] += 1
                            note_problem('files', entry.path)
        except FileNotFoundError:
            pass                       # removed while listing: its old records are dropped, not kept
        except OSError:
            if counting:
                status['errors'] += 1
                note_problem('folders', directory)
            failed.add(key)
    return True


def persist(upserts, removed, summary, found=None):
    """Write changed rows and new moves to index.db. Callers hold publish."""
    global index_mode
    if index_mode == 'off':
        return
    import store
    try:
        store.save(index_path, files, upserts, removed, summary, full=index_mode != 'synced', moves=found)
        index_mode = 'synced'
    except Exception:
        index_mode = 'rewrite'
        status['message'] = 'Could not save the index. It will be rebuilt on the next scan.'


def follow(previous, found, upserts, removed, counts, hints=()):
    """Pair removed files with added ones that are the same file in a new place. Callers hold publish.

    A moved file keeps its first-indexed date and is counted as moved rather than new and removed.
    Returns the new moves {old fid: (new fid, old path)} and records them for Library.carry."""
    import moves as matcher
    added = [fid for fid in upserts if fid not in previous]
    pairs = matcher.match(previous, found, removed, added, hints)
    for old, new in pairs.items():
        found[new][5] = previous[old][5]
    counts['added'] -= len(pairs)
    counts['removed'] -= len(pairs)
    counts['moved'] = len(pairs)
    found_moves = {old: (new, previous[old][0]) for old, new in pairs.items()}
    matcher.compose(moves, found_moves)
    return found_moves


def take_moves():
    """Moves waiting to be applied to user data. Called on the main thread by Library.refresh."""
    with publish:
        pending = dict(moves)
        moves.clear()
    return pending


def forget_moves(done):
    """User data now follows these moves: drop them from index.db."""
    if not done or index_mode != 'synced':
        return
    import store
    try:
        with publish:
            store.forget_moves(index_path, done)
    except Exception:
        pass                          # applied twice at worst, which changes nothing


def scan(roots, resume=None):
    """Enumerate once per directory. Publish a complete snapshot only. resume continues a saved paused scan."""
    global files, delta, checkpoint
    import time
    started = time.perf_counter()
    skip = skipped()
    if resume:
        found = {fid: list(r) for fid, r in resume['found'].items()}
        seen, failed, pending = set(resume['seen']), set(resume['failed']), list(resume['pending'])
        status.update(count=len(found), errors=resume.get('errors', 0), message='', folders=len(seen), seconds=0)
    else:
        seen, found, failed, pending = set(), {}, set(), []
        status.update(count=0, errors=0, message='', folders=0, seconds=0)
        problems['folders'], problems['files'] = [], []
    try:
        if not resume:
            for root in reversed(roots):                 # the stack lists the first folder first
                try:
                    if Path(root).resolve(strict=True) != Path(root):
                        raise ValueError()
                except (OSError, ValueError, RuntimeError):
                    status['errors'] += 1
                    failed.add(os.path.normcase(root))
                    continue
                pending.append(root)
        checkpoint = lambda current: save_scan_state(roots, skip, pending, found, seen, failed, current)
        if not walk(None, found, seen, failed, skip, True, pending):
            return
        if stop.is_set():
            return
        with publish:
            now = int(time.time())
            previous = files
            upserts, removed, counts = merge(previous, found, failed, now)
            found_moves = follow(previous, found, upserts, removed, counts)
            if upserts or removed:
                files = found
                delta = None
            summary = dict(scanned=now, seconds=round(time.perf_counter() - started, 3), count=status['count'],
                           folders=status['folders'], errors=status['errors'],
                           bytes=sum(record[3] for record in files.values()), **counts)
            status.update(summary)
            persist(upserts, removed, summary, found_moves)
            if index_mode == 'synced':
                import store
                try:
                    store.save_problems(index_path, problems)
                except Exception:
                    pass              # the Health tab then shows the previous scan's list
        drop_scan_state()
    except Exception:
        status['message'] = 'Scan failed. Previous index retained.'
    finally:
        checkpoint = None
        if cancelled.is_set():
            drop_scan_state()             # a pause saved just before Cancel must not come back
        if stop.is_set():
            status['message'] = 'Cancelled. Previous index retained.'
        pause.clear()
        status['seconds'] = round(time.perf_counter() - started, 3)
        status['paused'] = False
        status['busy'] = False


def update(paths, renames=()):
    """Apply live changes without a full rescan.

    Each path is a file or folder that Windows reported as created, changed, renamed or removed.
    renames are (old path, new path) pairs Windows reported, used to recognize moved files.
    Files are stat'ed, folders are listed, and records under paths that no longer exist are dropped.
    Returns counts, or None when nothing changed."""
    global files, delta
    import stat
    import time
    skip = skipped()
    roots = [os.path.normcase(r) for r in state['roots']]
    found, failed, seen, scopes = {}, set(), set(), set()
    for path in sorted(set(paths)):
        key = os.path.normcase(path)
        if not inside(key, roots) or inside(key, skip):
            continue
        if any(part.lower() in SKIP for part in Path(path).parts):
            continue
        try:
            info = os.stat(path, follow_symlinks=False)
            if getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                continue
        except OSError:
            info = None                                   # removed, renamed away or locked
        scopes.add(key)
        if info is None:
            continue
        if stat.S_ISDIR(info.st_mode):
            if not walk(path, found, seen, failed, skip, False):
                return None                               # quitting: publish nothing partial
        elif stat.S_ISREG(info.st_mode):
            found[file_id(path)] = entry_record(path, os.path.basename(path), info)
    if not scopes:
        return None
    under =tuple(os.path.join(s, '') for s in scopes)
    with publish:
        previous = files
        # Old records the reported paths cover: the file itself, or anything beneath a folder.
        before = {}
        for fid, record in previous.items():
            key = os.path.normcase(record[0])
            if key in scopes or key.startswith(under):
                before[fid] = record
        for fid in found:
            if fid not in before and fid in previous:
                before[fid] = previous[fid]
        upserts, removed, counts = merge(before, found, failed, int(time.time()))
        if not upserts and not removed:
            return None
        found_moves = follow(previous, found, upserts, removed, counts, renames)
        after = dict(previous)
        for fid in removed:
            del after[fid]
        for fid in upserts:
            after[fid] = found[fid]
        files = after
        delta = (previous, after, upserts, removed)
        status['count'] = len(after)
        persist(upserts, removed, None, found_moves)
    return counts

def checked_path(fid):
    path = Path(files[fid][0])
    if not any(path.is_relative_to(root) for root in state['roots']):
        raise ValueError('Source removed')
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError('File changed')
    return path

def start():
    if status['busy']: return
    stop.clear()
    pause.clear()
    cancelled.clear()
    status.update(busy=True,count=0,errors=0,message='',paused=False,restored=False)
    resume = load_scan_state()
    if resume:                    # Luma was closed while a scan was paused: it waits, paused, where it stopped
        pause.set()
        status.update(paused=True, restored=True, count=len(resume['found']), folders=len(resume['seen']))
    threading.Thread(target=scan,args=(state['roots'][:],resume),daemon=True).start()

def set_paused(on):
    """Pause or resume a running scan. Progress so far is kept while paused, and saved so it survives closing."""
    if on and not status['busy']:
        return
    (pause.set if on else pause.clear)()
    status['paused'] = bool(on)
    if not on:
        status['restored'] = False
        drop_scan_state()        # running again: its progress lives in memory until it finishes

def cancel():
    """Cancel the running scan and forget any saved paused scan."""
    cancelled.set()
    stop.set()
    drop_scan_state()

def preview(p,ext):
    if ext in ('txt','md','csv','json','log'):
        with open(p,'rb') as f: return f.read(200000).decode('utf8','replace')
    out=[]
    with zipfile.ZipFile(p) as z:
        budget=20000000
        def xml(name):
            nonlocal budget
            budget-=z.getinfo(name).file_size
            if budget<0: raise ValueError('Large document')
            data=z.read(name)
            if b'<!DOCTYPE' in data: raise ValueError()
            return ET.fromstring(data)
        def content(node): return ''.join(t.text or '' for t in node.findall('.//{*}t'))
        names=z.namelist()
        if ext=='xlsx':
            strings=[content(t) for t in xml('xl/sharedStrings.xml')] if 'xl/sharedStrings.xml' in names else []
            for n in sorted(names):
                if re.fullmatch(r'xl/worksheets/sheet\d+.xml',n):
                    out.append(n.split('/')[-1][:-4])
                    for row in xml(n).findall('.//{*}row')[:300]:
                        cells=[]
                        for c in row[:100]:
                            v=c.findtext('{*}v') or content(c)
                            cells.append(c.get('r','')+' '+(strings[int(v)] if c.get('t')=='s' else v))
                        out.append('  |  '.join(cells))
        else:
            pages=['word/document.xml'] if ext=='docx' else sorted((n for n in names if re.fullmatch(r'ppt/slides/slide\d+.xml',n)),key=lambda n:int(re.search(r'\d+',n)[0]))
            for i,n in enumerate(pages):
                if ext=='pptx': out.append('— Slide '+str(i+1)+' —')
                out.extend(content(t) for t in xml(n).findall('.//{*}p'))
    return '\n'.join(out)[:200000]

key='/'+secrets.token_urlsafe(24)+'/'
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,data,kind='application/json',code=200):
        if not isinstance(data,bytes): data=json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type',kind)
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','SAMEORIGIN')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_POST(self):
        if self.path!=key+'action' or self.headers.get('Origin')!=origin: return self.send_error(403)
        try:
            a,v=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if a=='pick':
                return self.reply(subprocess.check_output([sys.executable,'-c',"import tkinter as t; from tkinter import filedialog; r=t.Tk(); r.withdraw(); r.attributes('-topmost',True); print(filedialog.askdirectory(parent=r))"],encoding='utf8',env=dict(os.environ,PYTHONIOENCODING='utf8')).strip())
            with lock:
                if a=='lists': state['lists']=v
                elif a=='label':
                    fid,label=v
                    if fid not in files: raise ValueError('Rescan and try again')
                    if label: state['labels'][fid]=label
                    else: state['labels'].pop(fid,None)
                elif a=='stop': stop.set()
                elif not status['busy']:
                    if a=='add':
                        p=Path(v).resolve()
                        if not v or not p.is_dir(): raise ValueError('Folder unavailable')
                        if str(p) not in state['roots']: state['roots'].append(str(p))
                    if a=='remove': state['roots'].remove(v)
                    start()
                save()
            self.reply(True)
        except Exception as e: self.reply(str(e),code=400)
    def do_GET(self):
        if not self.path.startswith(key): return self.send_error(404)
        route=self.path[len(key):]
        if not route: return self.reply(Path(__file__).with_name('index.html').read_bytes(),'text/html; charset=utf-8')
        if route=='status': return self.reply(status)
        if route=='index': return self.reply(dict(**state,files=files))
        try:
            action,id=route.split('/')
            p,cat,ext=files[id][:3]
            checked_path(id)
            if action=='preview': return self.reply(preview(p,ext))
            if action!='media' or ext not in mime: raise ValueError()
            f=open(p,'rb')
        except Exception: return self.reply('Preview unavailable. Check the drive or open the original.',code=404)
        with f:
            size=os.fstat(f.fileno()).st_size
            lo,hi=0,size-1
            r=re.fullmatch(r'bytes=(\d*)-(\d*)',self.headers.get('Range',''))
            if r:
                a,b=r.groups()
                lo=int(a) if a else max(0,size-int(b or 0))
                if a and b: hi=min(hi,int(b))
                if lo>hi: return self.send_error(416)
            f.seek(lo)
            self.send_response(206 if r else 200)
            if r: self.send_header('Content-Range',f'bytes {lo}-{hi}/{size}')
            self.send_header('Accept-Ranges','bytes')
            self.send_header('Content-Type',mime[ext])
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Length',str(hi-lo+1))
            self.end_headers()
            try:
                while lo<=hi:
                    block=f.read(min(262144,hi-lo+1))
                    if not block: break
                    self.wfile.write(block)
                    lo+=len(block)
            except OSError: pass

if __name__=='__main__':
    from desktop import main
    sys.exit(main())
