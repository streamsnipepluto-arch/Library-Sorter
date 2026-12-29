"""Read-only suggestions from one Storage snapshot and dated local evidence."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk

import creative
import duplicates
import volumes
from drive_transfer import RESERVE
from duplicates import size_text


@dataclass(frozen=True)
class Suggestion:
    kind: str
    path: Path
    size: int
    reason: str
    target: str | None = None


def duplicate(group):
    """Keep only internally consistent report groups. Never use their paths for I/O."""
    if not isinstance(group,dict) or not re.fullmatch('[a-fA-F0-9]{64}',str(group.get('sha256'))):
        return
    files=group.get('files')
    if not isinstance(files,list) or len(files)<2:
        return
    paths={}
    for f in files:
        if not isinstance(f,dict) or type(f.get('size')) is not int or f['size']<=0:
            return
        if not all(isinstance(f.get(k),str) and f[k] for k in ('volume','path')):
            return
        paths.setdefault(f['volume'],Path(f['path']))
    excess=(len(files)-1)*files[0]['size']
    if (len({(f['volume'],Path(f['path'])) for f in files})==len(files)
            and len({f['size'] for f in files})==1 and group.get('extra_bytes')==excess):
        return paths,len(files),excess


def indexed(db,mounts,cancel=None):
    """Aggregate indexed projects at the outermost marker, without visiting a drive."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='catalog'").fetchone():
        return ()
    query=" FROM catalog WHERE missing=0 AND origin='Archive' AND seen>0"
    roots=set()
    markers=tuple(creative.PROJECT)
    condition=" AND ext IN ("+",".join("?" for _ in markers)+")"
    for uid,rel in db.execute("SELECT uid,rel"+query+condition,markers):
        duplicates.checkpoint(cancel)
        if uid not in mounts:
            continue
        try:
            folder=volumes.resolve(uid,rel,mounts).parent
        except ValueError:
            continue
        if folder!=mounts[uid]:
            roots.add((uid,folder))
    if not roots:
        return ()
    totals=defaultdict(int)
    oldest={}
    for uid,rel,size,seen in db.execute('SELECT uid,rel,bytes,seen'+query):
        duplicates.checkpoint(cancel)
        if uid not in mounts or size<0:
            continue
        try:
            path=volumes.resolve(uid,rel,mounts)
        except ValueError:
            continue
        for parent in reversed(path.parents):
            key=uid,parent
            if key in roots:
                totals[key]+=size
                oldest[key]=min(seen,oldest.get(key,seen))
                break
    return tuple((u,p,n,oldest[u,p]) for (u,p),n in totals.items())


def ordinary(p):
    if p==Path(p.anchor) or p==Path(p.anchor)/'Library' or Path.home().is_relative_to(p) or Path(__file__).is_relative_to(p):
        return False
    return p.parent!=Path.home() or p.name.lower() not in {
        'desktop','downloads','documents','music','pictures','videos'}


def archives(data,uid,old,protected):
    # Only complete children count as entries. An unreadable or skipped entry
    # therefore disqualifies every ancestor without hiding eligible siblings.
    entries=defaultdict(int)
    sizes=defaultdict(int)
    counts=defaultdict(int)
    for row in old:
        p=row.src.parent
        entries[p]+=1
        sizes[p]+=row.sig[2]
        counts[p]+=1
    complete=set()
    folders=[p for u,p in data.coverage if u==uid]
    ancestors={q for root in protected for q in root.parents}
    for p in sorted(folders,key=lambda p:-len(p.parts)):
        if entries[p]!=data.coverage[uid,p] or p in protected or p in ancestors:
            continue
        entries[p.parent]+=1
        sizes[p.parent]+=sizes[p]
        counts[p.parent]+=counts[p]
        if sizes[p] and ordinary(p):
            complete.add(p)
    for p in complete:
        if not any(q in complete or q in protected for q in p.parents):
            yield p,sizes[p],counts[p]


def suggest(data,uid,stats,months):
    if uid not in data.mounts:
        return []
    targets=[]
    for other in data.mounts:
        series=data.history.get(other)
        if other!=uid and series and series[-1].measured==data.measured:
            targets.append((series[-1].free,other))
    free,target=max(targets,default=(0,None))
    items=[]
    def add(kind,p,n,reason):
        items.append(Suggestion(kind,p,n,reason,target if free>=n+RESERVE else None))
    protected=set()
    for u,p,n,seen in data.projects:
        if u==uid:
            protected.add(p)
            if n and ordinary(p):
                add('Project',p,n,f'Indexed estimate · oldest record {date.fromtimestamp(seen)} · Copy only. Check external links. No space freed.')
    for p,n,count in archives(data,uid,stats['old'],protected):
        add('Archive',p,n,f'{count:,} files · Last modified ≥ {months} months ago. A verified move could free {size_text(n)}. Copy frees 0 B.')
    report=data.report or {}
    for paths,count,n in report.get('matches',()):
        if uid in paths:
            items.append(Suggestion('Duplicates',paths[uid],n,
                f"SHA-256 report {date.fromtimestamp(report['measured'])} · {count} copies on {len(paths)} drive(s). Extra bytes include possible backups. Rescan before review."))
    return sorted(items,key=lambda x:(-x.size,x.kind,str(x.path)))


class View:
    def __init__(self,parent,planner,review):
        self.planner,self.review=planner,review
        self.frame=f=ttk.Frame(parent)
        self.title=ttk.Label(f)
        self.title.pack(anchor='w',pady=8)
        self.action=ttk.Button(f,state='disabled',text='Review plan',command=self.open)
        self.action.pack(side='bottom',anchor='e',pady=6)
        self.detail=ttk.Label(f,wraplength=730,justify='left')
        self.detail.pack(side='bottom',anchor='w',pady=5)
        self.canvas=tk.Canvas(f,height=82,bg='#181818',highlightthickness=0)
        self.canvas.pack(side='bottom',fill='x',pady=6)
        self.canvas.bind('<Configure>',self.paint)
        self.current=None
        pane=ttk.Frame(f)
        pane.pack(fill='both',expand=True)
        self.tree=t=ttk.Treeview(pane,columns=('Review','Folder or file','Estimate','Destination'),show='headings',height=5)
        bar=ttk.Scrollbar(pane,command=t.yview)
        bar.pack(side='right',fill='y')
        t.configure(yscrollcommand=bar.set)
        t.pack(fill='both',expand=True)
        for col,width in zip(t['columns'],(120,270,135,195)):
            t.heading(col,text=col,anchor='w')
            t.column(col,width=width,stretch=col=='Folder or file')
        t.bind('<<TreeviewSelect>>',self.selected)

    def load(self,data,uid,stats,age):
        self.data,self.uid=data,uid
        self.items=suggest(data,uid,stats,age)
        t=self.tree
        t.delete(*t.get_children())
        # Bound widget creation while preserving each type of evidence.
        shown=defaultdict(int)
        for i,item in enumerate(self.items):
            if shown[item.kind]>=100:
                continue
            shown[item.kind]+=1
            dest=str(data.mounts[item.target]) if item.target else ('Review only' if item.kind=='Duplicates' else 'No fit')
            t.insert('','end',iid=str(i),values=(item.kind,item.path.name,size_text(item.size),dest))
        self.title.configure(text=f'{sum(shown.values())} of {len(self.items)} recommendations   /   Largest first   ·   Estimates can overlap. Review individually.')
        self.current=None
        if self.items:
            t.selection_set('0')
            self.selected()
        else:
            self.action.configure(state='disabled',text='Review plan')
            self.detail.configure(text='Reconnect this drive and refresh Storage.' if uid not in data.mounts else
                'No matches. Try a shorter age, index project folders in Archives, or run Find duplicates and refresh Storage.')
            self.paint()

    def selected(self,*_):
        selection=self.tree.selection()
        if not selection:
            return
        self.current=x=self.items[int(selection[0])]
        dup=x.kind=='Duplicates'
        enabled=self.review if dup else self.planner and x.target
        self.action.configure(text='Review duplicates' if dup else 'Review plan',state='normal' if enabled else 'disabled')
        self.detail.configure(text=str(x.path)+'\n'+x.reason)
        self.paint()

    def open(self):
        x=self.current
        if x and x.kind=='Duplicates' and self.review:
            self.review()
        elif x and self.planner and x.target:
            self.planner([x.path],self.uid,suggested=x.target,force_copy=x.kind=='Project')

    def paint(self,*_):
        c=self.canvas
        c.delete('all')
        x=self.current
        if not x:
            return
        w=c.winfo_width()
        def label(a,b,msg,color):
            c.create_text(a,b,text=msg,fill=color,anchor='w',font=('Segoe UI',-13,'bold'))
        cyan,gold='#c1c1c1','#ffffff'
        if not x.target:
            label(18,40,size_text(x.size)+(' extra across reported copies' if x.kind=='Duplicates' else
                ' required   +   1 GiB reserve   /   No other measured drive fits'),gold)
            return
        disk=self.data.history[x.target][-1]
        label(18,20,f'{self.data.mounts[self.uid]}    →    {self.data.mounts[x.target]}     /     {size_text(x.size)}',cyan)
        label(max(280,w-310),20,f'{size_text(disk.free-x.size)} free after transfer',gold)
        start=18+(w-36)*(1-disk.free/disk.total)
        end=start+(w-36)*x.size/disk.total
        for a,b,color in ((18,start,'#646464'),(start,end,gold),(end,w-18,'#3f3f3f')):
            c.create_rectangle(a,38,b,46,fill=color,outline='')
        label(18,63,'Destination    /    Used', '#b7b7b7')
        label(196,63,'Proposed',gold)
        label(300,63,'Remaining   ·   Includes 1 GiB reserve',cyan)
