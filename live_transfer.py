"""Worker-owned transfer counters and a read-only Tk display."""
from dataclasses import dataclass
from math import cos, sin, tau, ceil
import os
import shutil
import time
import tkinter as tk

from duplicates import size_text
from hologram import BG, CYAN, GOLD, DIM
import volumes


def copy_bytes(source,target,report):
    """Keep Windows native copy semantics, including fail-if-exists."""
    if os.name=='nt':
        import ctypes as ct
        from ctypes import wintypes as wt
        callback = ct.WINFUNCTYPE(wt.DWORD,ct.c_int64,ct.c_int64,ct.c_int64,ct.c_int64,
                                  wt.DWORD,wt.DWORD,wt.HANDLE,wt.HANDLE,ct.c_void_p)
        @callback
        def update(total,done,stream_size,stream_done,number,reason,src,dst,ctx):
            # Telemetry must never cancel or replace the native copy.
            try:
                report(done)
            except Exception:
                pass
            return 0  # PROGRESS_CONTINUE
        copy=ct.WinDLL('kernel32',use_last_error=True).CopyFileExW
        copy.argtypes=[wt.LPCWSTR,wt.LPCWSTR,callback,ct.c_void_p,ct.POINTER(wt.BOOL),wt.DWORD]
        copy.restype=wt.BOOL
        if not copy(str(source),str(target),update,None,None,1):  # COPY_FILE_FAIL_IF_EXISTS
            raise ct.WinError(ct.get_last_error())
    else:
        with source.open('rb') as src,target.open('xb') as dst:
            while block:=src.read(1024**2):
                dst.write(block)
                report(dst.tell())
        shutil.copystat(source,target)


@dataclass(frozen=True)
class Frame:
    source: str
    target: str
    operation: str
    phase: str
    detail: str
    total: int
    staged: int
    reused: int
    copied: int
    speed: float
    eta: float | None
    free: tuple
    timestamp: float


class Meter:
    """One worker writes immutable snapshots. Tk reads only the latest snapshot."""
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.latest=None
        self.items=()
        self.detail=''
        self.phase='Preparing'
        self.last_byte=float('-inf')
        self.item=None
        self.index=0
        self.total=self.staged=self.reused=self.copied=self.seconds=0
        self.started=None
        self.last_sample=self.last_frame=float('-inf')
        self.free=(None,None)

    def route(self,items,move):
        self.items=items
        self.total=sum(p.size for p in items)
        self.todo=self.total
        self.begin(items[0],move,'Checking plan')

    def begin(self,item,move,phase):
        self.item=item
        if not self.items:
            self.items=(item,)
            self.total=self.todo=item.size
        self.detail=item.source.name
        self.action='MOVE' if move else 'COPY'
        self.phase=phase
        self.emit(True)

    def message(self,detail):
        self.detail=detail.split(' · ',2)[-1] if detail.startswith('Folder ') else detail
        self.emit(True)

    def state(self,phase):
        self.phase=phase
        self.emit(True)

    def resume_bytes(self,remaining):
        if len(self.items)==1:
            self.todo=remaining

    def late_resume(self):
        self.todo=0
        self.reused=self.staged=self.total
        self.emit(True)

    def start_file(self,size):
        self.file_size=size
        self.file_done=0
        self.detail=self.detail.split(' · ',1)[-1]
        self.last_byte=float('-inf')
        self.started=self.clock()
        self.state('Copying')

    def chunk(self,done):
        amount=min(self.file_size,max(self.file_done,done))
        if amount<=self.file_done:
            return
        self.last_byte=self.clock()
        self.copied+=amount-self.file_done
        self.file_done=amount
        self.emit()

    def end_file(self):
        self.chunk(self.file_size)
        self.seconds+=self.clock()-self.started
        self.started=None
        self.state('Checking copy · SHA-256')

    def verified(self,size,reused):
        self.staged+=size
        if reused:
            self.reused+=size
        self.emit(True)

    def emit(self,force=False):
        if self.item is None:
            return
        now=self.clock()
        if not force and now-self.last_frame<.09:
            return
        self.last_frame=now
        if now-self.last_sample>=1:
            values=[]
            for path,uid in [(self.item.source.parent,self.item.source_uid),
                             (self.item.target.parent,self.item.target_uid)]:
                try:
                    values.append(shutil.disk_usage(path).free if volumes.key(path)[0]==uid else None)
                except (OSError,ValueError):
                    values.append(None)
            self.free=tuple(values)
            self.last_sample=now
        elapsed=self.seconds+(now-self.started if self.started is not None else 0)
        speed=self.copied/elapsed if elapsed>=.5 and self.phase=='Copying' else 0
        eta=(self.todo-self.copied)/speed if speed and self.todo>self.copied else None
        self.latest=Frame(self.item.source.drive or self.item.source_uid[-8:],
                          self.item.target.drive or self.item.target_uid[-8:],
                          f'{self.action}   /   Folder {self.index+1} of {len(self.items)}',
                          self.phase,self.detail,self.total,self.staged,self.reused,
                          self.copied,speed,eta,self.free,self.last_byte if self.phase=='Copying' else now)


def duration(seconds):
    if seconds is None:
        return '—'
    mins,secs=divmod(ceil(seconds),60)
    hours,mins=divmod(mins,60)
    return f'{hours:d}h {mins:02d}m' if hours else f'{mins:d}m {secs:02d}s'


def draw(c,w,frame,now):
    c.delete('all')
    def text(x,y,msg,color=DIM,size=12):
        c.create_text(x,y,text=msg,fill=color,font=('Segoe UI',-size,'bold'),anchor='center')
    if frame is None:
        text(w/2,136,'Preparing verified transfer…',CYAN,16)
        return []
    fresh=now-frame.timestamp<1.5
    copying=frame.phase=='Copying' and fresh
    def core(x,title,free,color):
        for y in (107,98,89,80):
            c.create_oval(x-73,y-21,x+73,y+21,fill='#222222',outline='#585858')
        c.create_oval(x-73,50,x+73,92,fill='#141414',outline=color)
        for start in (0,tau/2):
            c.create_line(*[(x+63*cos(start+j*.1),71+16*sin(start+j*.1)) for j in range(29)],
                          fill=color,width=2)
        text(x,71,title,color,14)
        text(x,149,'Free space unavailable' if free is None else size_text(free)+' free')
    a,b=w*.17,w*.83
    core(a,frame.source,frame.free[0],CYAN)
    core(b,frame.target,frame.free[1],GOLD)
    text(a,22,'SOURCE',CYAN)
    text(b,22,'DESTINATION',GOLD)
    text(w/2,22,frame.operation)
    text(w/2,55,frame.phase if fresh or frame.phase!='Copying' else 'Awaiting copy progress',CYAN,17)
    left,right=a+86,b-86
    c.create_line(left,92,right,92,width=5,fill='#363636')
    c.create_line(left,92,right,92,width=1,fill='#8c8c8c')
    dots=[]
    if copying and frame.copied:
        for n in range(6):
            dots.append(c.create_oval(left-3,89,left+3,95,fill=CYAN,outline=''))
    rate=size_text(frame.speed)+'/s' if copying and frame.speed else '—'
    text(w/2,127,'Copy average   '+rate+'     /     Copy time left   '+duration(frame.eta if copying else None))
    done=min(frame.total,frame.copied+frame.reused)
    fraction=done/frame.total if frame.total else 0
    percent='<100%' if fraction<1 and fraction>.999 else f'{fraction:.1%}'
    text(w/2,170,f'{size_text(done)} of {size_text(frame.total)} copied or reused   ·   {percent}' if frame.total
         else 'No file bytes to copy',CYAN,14)
    c.create_line(36,192,w-36,192,fill='#3a3a3a',width=7)
    if fraction:
        c.create_line(36,192,36+(w-72)*fraction,192,fill=CYAN,width=7)
    text(w/2,217,'Staging checks passed   '+size_text(frame.staged)+'     /     Reused   '+size_text(frame.reused),GOLD)
    detail=frame.detail
    limit=max(30,int(w/9)-10)
    text(w/2,246,detail if len(detail)<=limit else detail[:limit//2]+'…'+detail[-limit//2:])
    return dots


class Panel:
    def __init__(self,host,meter):
        self.meter=meter
        self.canvas=tk.Canvas(host,bg=BG,height=266,highlightthickness=0)
        self.canvas.pack(fill='x',pady=6)
        self.timer=None
        self.key=None
        self.dots=[]
        self.canvas.bind('<Destroy>',self.stop)
        self.tick()

    def tick(self):
        now=time.monotonic()
        frame=self.meter.latest
        w=max(740,self.canvas.winfo_width())
        key=(frame,w,bool(frame and now-frame.timestamp>=1.5))
        if key!=self.key:
            self.dots=draw(self.canvas,w,frame,now)
            self.key=key
        for i,item in enumerate(self.dots):
            x=w*.17+86+(w*.66-172)*((now*.45+i/6)%1)
            self.canvas.coords(item,x-3,89,x+3,95)
        self.timer=self.canvas.after(40,self.tick)

    def stop(self,*_):
        if self.timer is not None:
            self.canvas.after_cancel(self.timer)
            self.timer=None
