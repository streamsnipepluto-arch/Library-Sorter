"""Windows recursive video events. A bounded, volatile queue backed by scheduled reconciliation."""
import ctypes as c
import os
from pathlib import Path
import struct
import threading
import time

import archive_index
import sorter as fs
import volumes

QUIET = 20
LIMIT = 4096


class Overlapped(c.Structure):
    _fields_ = [('internal',c.c_size_t),('high',c.c_size_t),('offset',c.c_uint32),
                ('upper',c.c_uint32),('event',c.c_void_p)]


def kernel():
    k = c.WinDLL('kernel32',use_last_error=True)
    p,d = c.c_void_p,c.c_uint32
    k.CreateFileW.argtypes = [c.c_wchar_p,d,d,p,d,d,p]
    k.CreateFileW.restype = p
    k.ReadDirectoryChangesW.argtypes = [p,p,d,c.c_int,d,p,p,p]
    k.GetOverlappedResult.argtypes = [p,p,p,c.c_int]
    k.CancelIoEx.argtypes = [p,p]
    k.CloseHandle.argtypes = [p]
    return k


def available(path):
    """Test for an open writer without reading file contents."""
    if os.name!='nt': return True
    k = kernel()
    handle = k.CreateFileW(str(path),0x80000000,1,None,3,0x00200000,None)
    if handle in (None,c.c_void_p(-1).value): return False
    k.CloseHandle(handle)
    return True


def parse(data):
    changes = []
    pos = 0
    while True:
        if pos+12>len(data): raise ValueError('Truncated directory notification')
        step,action,size = struct.unpack_from('<III',data,pos)
        end = pos+12+size
        if not size or end>len(data) or size%2 or (step and step<12+size):
            raise ValueError('Invalid directory notification')
        changes.append((action,data[pos+12:end].decode('utf-16-le')))
        if not step: return changes
        pos += step


class Reader:
    """One outstanding request per folder. All operations stay on the monitor thread."""
    def __init__(self,root):
        self.root = root
        self.buffer = c.create_string_buffer(65536)
        self.k = k = kernel()
        self.handle = k.CreateFileW(str(root),1,7,None,3,0x42000000,None)
        if self.handle in (None,c.c_void_p(-1).value): raise c.WinError(c.get_last_error())
        self.pending = False
        try: self.arm()
        except Exception:
            self.close()
            raise

    def arm(self):
        self.op = Overlapped()
        if not self.k.ReadDirectoryChangesW(self.handle,self.buffer,len(self.buffer),True,
                                             0x5b,None,c.byref(self.op),None):
            raise c.WinError(c.get_last_error())
        self.pending = True

    def poll(self):
        count = c.c_uint32()
        if not self.k.GetOverlappedResult(self.handle,c.byref(self.op),c.byref(count),False):
            error = c.get_last_error()
            if error==996: return []
            raise c.WinError(error)
        self.pending = False
        data = self.buffer.raw[:count.value]
        self.arm()
        if not data: raise ValueError('Directory notification overflow')
        return parse(data)

    def close(self):
        if self.handle is None: return
        if self.pending:
            self.k.CancelIoEx(self.handle,c.byref(self.op))
            self.k.GetOverlappedResult(self.handle,c.byref(self.op),c.byref(c.c_uint32()),True)
        self.k.CloseHandle(self.handle)
        self.handle = None


def eligible(name,extensions):
    rel = Path(name)
    return (not rel.anchor and '..' not in rel.parts and ':' not in name and
            rel.suffix[1:].lower() in extensions and
            not any(part.startswith(('.','$','~')) for part in rel.parts) and
            not any(archive_index.archive_blocked(part,fs) for part in rel.parts[:-1]))


def inspect(root,name,directory,uid):
    path = root/name
    if directory.is_relative_to(root) and path.is_relative_to(directory): raise ValueError('Private data')
    fs.ensure(path.parent)
    if volumes.key(path)[0]!=uid: raise ValueError('Changed drive')
    return fs.stamp(path)


class Pending:
    def __init__(self):
        self.items = {}
        self.serial = 0
        self.overflow = False

    def feed(self,events,extensions):
        for action,name in events:
            if not eligible(name,extensions): continue
            key = archive_index.key(name)
            if key not in self.items and len(self.items)>=LIMIT:
                self.overflow = True
                continue
            self.serial += 1
            self.items[key] = (name,self.serial,None,None,action in (2,4))

    def sample(self,root,directory,uid,now):
        ready = {}
        for key,(name,serial,old,since,removed) in list(self.items.items()):
            if since is not None and now-since<QUIET: continue
            try:
                sig = inspect(root,name,directory,uid)
            except FileNotFoundError:
                if not removed:
                    self.items.pop(key)
                    continue
                sig = None
            except (OSError,ValueError):
                self.items.pop(key)
                continue
            if since is None or sig!=old:
                self.items[key] = (name,serial,sig,now,removed)
            elif now-since>=QUIET and (sig is None or (sig[2] and available(root/name))):
                ready[key] = self.items[key]
        return ready


class Monitor:
    def __init__(self,directory):
        self.directory = directory
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.ready = {}
        self.info = {}
        self.readers = {}
        self.retry = {}
        self.thread = threading.Thread(target=self.loop,name='Video events',daemon=True)
        if os.name=='nt': self.thread.start()

    def snapshot(self):
        with self.lock: return dict(self.info)

    def take(self,uid):
        with self.lock: return dict(self.ready.get(uid,{}))

    def acknowledge(self,uid,items):
        with self.lock:
            if uid not in self.readers: return
            pending = self.readers[uid][1]
            for key,value in items.items():
                if pending.items.get(key)==value:
                    pending.items.pop(key)
                    self.ready.get(uid,{}).pop(key,None)

    def drop(self,key):
        with self.lock:
            entry = self.readers.pop(key,None)
            self.ready.pop(key,None)
        if entry: entry[0].close()

    def cycle(self):
        import media_batch as batch
        jobs = {j['id']:j for j in batch.watches(self.directory)
                if not j.get('paused') and j['state'] not in ('stopped','attention')}
        for key in set(self.readers)-set(jobs): self.drop(key)
        mounts = volumes.online() if jobs else {}
        info = {}
        now = time.monotonic()
        for key,j in jobs.items():
            if self.stop.is_set(): break
            if j['uid'] not in mounts:
                self.drop(key)
                continue
            if now<self.retry.get(key,0):
                info[key] = ('Scheduled',0,0)
                continue
            try:
                root = batch.locate(j)
                if key in self.readers and self.readers[key][0].root!=root: self.drop(key)
                if key not in self.readers:
                    self.readers[key] = Reader(root),Pending()
                reader,pending = self.readers[key]
                events = reader.poll()
                with self.lock:
                    pending.feed(events,batch.VIDEO)
                    ready = {k:v for k,v in self.ready.get(key,{}).items() if pending.items.get(k)==v}
                    sample = {k:v for k,v in pending.items.items() if k not in ready}
                # No GUI lock while probing external drives.
                probes = Pending()
                probes.items = dict(sample)
                ready.update(probes.sample(root,self.directory,j['uid'],now))
                with self.lock:
                    for path,old in sample.items():
                        if pending.items.get(path)!=old:
                            ready.pop(path,None)
                        elif path in probes.items: pending.items[path] = probes.items[path]
                        else: pending.items.pop(path,None)
                    ready = {k:v for k,v in ready.items() if pending.items.get(k)==v}
                    self.ready[key] = ready
                    info[key] = ('Live' if not pending.overflow else 'Catch-up',len(pending.items),len(ready))
            except (OSError,ValueError):
                self.drop(key)
                self.retry[key] = now+30
                info[key] = ('Scheduled',0,0)
        with self.lock: self.info = info

    def loop(self):
        try:
            while not self.stop.is_set():
                try: self.cycle()
                except (ValueError,OSError):
                    for key in list(self.readers): self.drop(key)
                    with self.lock: self.info = {}
                if self.stop.wait(1): break
        finally:
            for key in list(self.readers): self.drop(key)


def apply(db,root,directory,job,changes,extensions,cancel):
    """Revalidate detected versions, updating only their own catalog locations."""
    import duplicates
    uid = job['uid']
    archive_index.schema(db)
    db.execute('CREATE TEMP TABLE arrived(pathkey TEXT PRIMARY KEY)')
    skipped = 0
    with db:
        for key,(name,_,expected,_,removed) in changes.items():
            duplicates.checkpoint(cancel)
            if not eligible(name,extensions) or key!=archive_index.key(name):
                skipped += 1
                continue
            rel = str(Path(job['rel'])/name)
            try:
                sig = inspect(root,name,directory,uid)
            except FileNotFoundError:
                if removed and expected is None:
                    db.execute('UPDATE catalog SET missing=1 WHERE uid=? AND pathkey=?',(uid,archive_index.key(rel)))
                else: skipped += 1
                continue
            except (OSError,ValueError):
                skipped += 1
                continue
            if sig!=expected or not sig[2] or not available(root/name):
                skipped += 1
                continue
            db.execute(archive_index.UPSERT,archive_index.record(uid,rel,sig,int(time.time()),'Archive'))
            db.execute('INSERT OR IGNORE INTO arrived VALUES(?)',(archive_index.key(rel),))
        if volumes.key(root)!=(uid,job['rel']) or list(fs.folder_id(root))!=job['identity']:
            raise ValueError('Watched folder changed')
    return skipped
