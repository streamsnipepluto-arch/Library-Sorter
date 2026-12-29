"""Persistent changes in weekly sources. No content reads or file operations."""
from pathlib import Path
import os
import threading
import time

import destinations
import duplicates
import pipelines
import selection
import volumes
import smart_inbox as inbox

STORAGE_LOCK = threading.Lock()

SETTLE = 10


class Signal:
    """One recursive Windows change signal per root. Poll if unavailable."""
    def __init__(self,root):
        self.handle = None
        if os.name!='nt': return
        import ctypes as c
        k = self.api = c.WinDLL('kernel32',use_last_error=True)
        k.FindFirstChangeNotificationW.argtypes = [c.c_wchar_p,c.c_int,c.c_uint32]
        k.FindFirstChangeNotificationW.restype = c.c_void_p
        k.FindNextChangeNotification.argtypes = [c.c_void_p]
        k.FindCloseChangeNotification.argtypes = [c.c_void_p]
        k.WaitForSingleObject.argtypes = [c.c_void_p,c.c_uint32]
        # File and folder names, sizes, last writes and creation.
        handle = k.FindFirstChangeNotificationW(str(root),True,0x5b)
        if handle and handle!=c.c_void_p(-1).value: self.handle = handle

    def changed(self):
        if self.handle is None: return False
        state = self.api.WaitForSingleObject(self.handle,0)
        if state==258: return False
        if state!=0 or not self.api.FindNextChangeNotification(self.handle): self.close()
        return True

    def close(self):
        if self.handle is not None:
            self.api.FindCloseChangeNotification(self.handle)
            self.handle = None


class Changes:
    def __init__(self):
        self.previous = None
        self.pending = {}
        self.ready = {}

    def update(self,current,now):
        if self.previous is not None:
            for path in self.previous.keys()-current.keys():
                self.pending.pop(path,None)
                self.ready.pop(path,None)
            for path,sig in current.items():
                if sig!=self.previous.get(path):
                    self.ready.pop(path,None)
                    self.pending[path] = now
                elif path in self.pending and now-self.pending[path]>=SETTLE:
                    self.ready[path] = sig
                    del self.pending[path]
        self.previous = current


class Monitor:
    def __init__(self,directory,sources,fs):
        self.directory,self.sources,self.fs = directory,tuple(sources),fs
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.latest = ('Preparing baseline…',{})
        self.initialized = False
        self.unavailable = None
        self.signals = {}
        self.history = {}
        self.due = {}
        self.dismissed = {}
        self.thread = threading.Thread(target=self.loop,daemon=True,name='Source monitor')

    def dismiss(self,shown):
        with STORAGE_LOCK, self.lock:
            inbox.dismiss(self.directory,self.sources,shown)
            self.dismissed.update(shown)
            status,current = self.latest
            self.latest = status,{k:v for k,v in current.items() if shown.get(k)!=v}

    def loop(self):
        try:
            while not self.stop.is_set():
                try: self.cycle()
                except duplicates.Cancelled: return
                except Exception as exc:
                    self.latest = ('Monitoring delayed · '+str(exc),{})
                    if self.stop.wait(15): return
                if self.stop.wait(2): return
        finally:
            for signal in self.signals.values(): signal.close()

    def cycle(self):
        fs = self.fs
        if not self.initialized:
            with STORAGE_LOCK:
                duplicates.checkpoint(self.stop)
                inbox.prune(self.directory,self.sources)
                self.initialized = True
        mounts = volumes.online()
        unavailable = set()
        now = time.monotonic()
        ready = {}
        online = pending = fallback = notes = 0
        config = None
        for key in self.sources:
            duplicates.checkpoint(self.stop)
            uid,rel = key
            try:
                root = volumes.resolve(uid,rel,mounts)
                if not Path(rel).parts or any(fs.blocked(x) for x in Path(rel).parts):
                    raise ValueError('Excluded folder')
                fs.ensure(root)
                identity = root,fs.folder_id(root)
            except (ValueError,OSError):
                unavailable.add(key)
                if key in self.signals: self.signals.pop(key).close()
                continue
            online += 1
            if key not in self.signals or self.history[key][0]!=identity:
                if key in self.signals: self.signals.pop(key).close()
                restored = Changes()
                inbox.restore(self.directory,key,root,restored,now)
                self.signals[key] = Signal(root)
                self.history[key] = identity,restored,0
                self.due[key] = now
            signal = self.signals[key]
            _,changes,issues = self.history[key]
            if signal.changed(): self.due[key] = min(self.due[key],now+2)
            fallback += int(signal.handle is None)
            if now>=self.due[key]:
                if config is None:
                    config = pipelines.sources(self.sources,mounts,pipelines.load(self.directory))
                    scope = selection.Scope.load(self.directory)
                    excluded = {(link.uid,Path(link.target)) for link in destinations.read(self.directory)}
                current = {}
                _,warnings = fs.scan([(root,mounts[uid]/'Library')],scope=scope,mounts=mounts,
                    cancel=self.stop,config=config,observe=current,excluded=excluded)
                if volumes.identify(mounts[uid])!=uid or fs.folder_id(root)!=identity[1]:
                    self.signals.pop(key).close()
                    continue
                end = time.monotonic()
                try:
                    with STORAGE_LOCK:
                        duplicates.checkpoint(self.stop)
                        inbox.record(self.directory,key,root,changes,current,end)
                except Exception:
                    self.signals.pop(key).close()
                    raise
                issues = len(warnings)
                self.history[key] = identity,changes,issues
                self.due[key] = end+(SETTLE if changes.pending else 30 if signal.handle is None else 600)
            notes += issues
            pending += len(changes.pending)
            for path,sig in changes.ready.items(): ready[uid,path] = sig
        if unavailable!=self.unavailable:
            self.waiting = inbox.waiting(self.directory,unavailable)
            self.unavailable = unavailable
        with self.lock:
            self.dismissed = {k:v for k,v in self.dismissed.items() if ready.get(k)==v}
            visible = {k:v for k,v in ready.items() if self.dismissed.get(k)!=v}
            self.latest = (f'{online} of {len(self.sources)} sources available · {pending} settling · '
                           f'{self.waiting} saved offline · {notes} scan notes · {fallback} polling',visible)


def review(result,changes):
    """Keep only unchanged observations that survived normal weekly safety checks."""
    rows,settings,note = result
    eligible = {r.src for r in rows if changes.get((r.volume,r.src))==r.sig}
    selected = [r for r in rows if r.src in eligible and (not r.partner or r.partner in eligible)]
    return selected,settings,(f'{len(selected)} inbox files in this preview. Changed again, filed, '
        'excluded or incomplete pairs are omitted. Full weekly scan summary follows.\n'+note)
