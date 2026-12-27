"""Read-only playback of recorded capacity and selected folder sizes."""
from datetime import date, timedelta
import json
import math
from statistics import linear_regression
import tkinter as tk
from tkinter import ttk
import zlib

from duplicates import size_text

MINT='#65dfc1'
GOLD='#ffc17c'
DIM='#9cb2c9'
INK='#edf6ff'
BG='#101925'


def ordinal(point):
    return date.fromisoformat(point.day).toordinal()


def forecast(series):
    """Fit the continuous, equal-capacity tail ending at the selected reading."""
    last=series[-1]
    if last.free<=0:
        return 'No free space recorded'
    points=[]
    for p in reversed(series):
        if p.total!=last.total or ordinal(last)-ordinal(p)>=90:
            break
        points.append(p)
    if len(points)<3 or ordinal(last)-ordinal(points[-1])<14:
        return 'Forecast needs 3 readings spanning 14 days at the same capacity'
    slope,_=linear_regression([ordinal(p) for p in points],[p.used for p in points])
    if slope<=0 or last.used<=points[-1].used:
        return 'No sustained growth in this period'
    days=math.ceil(last.free/slope)
    estimate='over 10 years' if days>3652 else str(date.fromordinal(ordinal(last))+timedelta(days=days))
    return f'{size_text(slope)}/day   ·   Estimated full around {estimate}   ·   {len(points)} readings'


def delta(n):
    return ('+' if n>0 else '−' if n<0 else '')+size_text(abs(n))


def unpack(blob):
    if blob is None:
        return None
    try:
        data=json.loads(zlib.decompress(blob))
        if isinstance(data,dict) and all(type(n) is int and n>=0 for n in data.values()):
            return data
    except (ValueError,zlib.error,TypeError):
        pass
    return None


def compare(current,previous):
    if current is None:
        return []
    previous=previous or {}
    rows=[(name,n,n-previous[name] if name in previous else None) for name,n in current.items()]
    return sorted(rows,key=lambda r:(r[2] is None,-abs(r[2] or 0),-r[1],r[0]))


def positions(series,width):
    first=ordinal(series[0])
    span=ordinal(series[-1])-first
    return [68+(width-96)*(ordinal(p)-first)/span if span else width/2 for p in series]


def draw(c,width,series,index,online):
    c.delete('all')
    def text(x,y,s,color=DIM,size=12,anchor='w'):
        c.create_text(x,y,text=s,fill=color,font=('Segoe UI',-size,'bold'),anchor=anchor)
    if not series:
        text(18,35,'No saved capacity readings. Connect this drive and refresh Storage.')
        return
    p=series[index]
    text(18,19,'TIME MACHINE    /    '+p.day,MINT,14)
    text(width-18,19,('OFFLINE    /    ' if not online else '')+f'SNAPSHOT   {index+1} / {len(series)}',DIM,12,'e')
    text(18,46,f'{size_text(p.used)} used   ·   {size_text(p.free)} free   ·   {size_text(p.total)} total',INK,15)
    text(width-18,46,delta(p.used-series[index-1].used)+' since prior' if index else 'First in range',GOLD,13,'e')
    xs=positions(series,width)
    ys=[151-80*min(1,max(0,q.used/q.total)) for q in series]
    for pct in (0,25,50,75,100):
        y=151-.8*pct
        c.create_line(68,y,width-28,y,fill='#253b50')
        if pct%50==0: text(55,y,f'{pct}%',DIM,11,'e')
    for i,(x,y) in enumerate(zip(xs,ys)):
        color=MINT if i<=index else '#607995'
        if i:
            c.create_line(xs[i-1],ys[i-1],x,y,fill=color,width=2)
        if len(xs)<65:
            c.create_oval(x-2,y-2,x+2,y+2,fill=color,outline='')
    x,y=xs[index],ys[index]
    c.create_line(x,66,x,155,fill=GOLD,dash=(3,3))
    for r,color in ((8,GOLD),(4,INK)):
        c.create_oval(x-r,y-r,x+r,y+r,fill=BG if r==8 else color,outline=color)
    text(68,168,series[0].day)
    if len(series)>1: text(width-28,168,series[-1].day,DIM,12,'e')
    text(width/2,168,f'{p.used/p.total:.1%} used',MINT,13,'center')
    text(18,194,forecast(series[:index+1]),GOLD,13)


class View:
    def __init__(self,parent):
        self.frame=f=ttk.Frame(parent)
        self.series=[]
        self.index=0
        self.canvas=c=tk.Canvas(f,bg=BG,height=210,highlightthickness=0)
        c.pack(fill='x')
        c.bind('<Configure>',self.paint)
        c.bind('<Button-1>',self.scrub)
        c.bind('<B1-Motion>',self.scrub)
        nav=ttk.Frame(f)
        nav.pack(fill='x',pady=4)
        for name,step in [('‹ Earlier',-1),('Later ›',1),('Latest',None)]:
            ttk.Button(nav,text=name,command=lambda d=step:self.select(
                len(self.series)-1 if d is None else self.index+d)).pack(side='left',padx=2)
        self.caption=ttk.Label(nav)
        self.caption.pack(side='left',padx=8)
        self.detail=ttk.Label(f)
        self.detail.pack(side='bottom',anchor='w',pady=3)
        pane=ttk.Frame(f)
        pane.pack(fill='both',expand=True)
        self.tree=t=ttk.Treeview(pane,columns=('Folder relative to drive','Eligible size','Change'),show='headings',height=4)
        bar=ttk.Scrollbar(pane,command=t.yview)
        bar.pack(side='right',fill='y')
        t.configure(yscrollcommand=bar.set)
        t.pack(fill='both',expand=True)
        for col,w in zip(t['columns'],(390,130,150)):
            t.heading(col,text=col,anchor='w')
            t.column(col,width=w,stretch=w==390)
        t.bind('<<TreeviewSelect>>',self.path)

    def path(self,*_):
        ids=self.tree.selection()
        if ids:
            self.detail.configure(text=self.tree.set(ids[0],'Folder relative to drive'))

    def load(self,data,uid,series):
        self.data,self.uid,self.series=data,uid,series
        self.select(len(series)-1)

    def scrub(self,event):
        if self.series:
            xs=positions(self.series,self.canvas.winfo_width())
            i=min(range(len(xs)),key=lambda j:abs(xs[j]-event.x))
            if i!=self.index:
                self.select(i)

    def paint(self,*_):
        if hasattr(self,'data'):
            draw(self.canvas,max(640,self.canvas.winfo_width()),self.series,self.index,self.uid in self.data.mounts)

    def select(self,i):
        self.index=i=max(0,min(i,len(self.series)-1))
        self.paint()
        t=self.tree
        t.delete(*t.get_children())
        self.detail.configure(text='Drag across the chart to explore saved dates. Folder totals count eligible files directly inside each folder.')
        if not self.series:
            self.caption.configure(text='No snapshots')
            return
        def folders(j):
            return unpack(self.data.folder_days.get((self.uid,self.series[j].day)))
        now=folders(i)
        before=folders(i-1) if i else None
        rows=compare(now,before)
        for name,n,diff in rows[:200]:
            t.insert('','end',values=(name,size_text(n),'—' if diff is None else delta(diff)))
        if now is None:
            msg='Folder sizes unavailable for this date'
        elif before is None:
            msg='No prior folder snapshot in range'
        else:
            msg='Change since '+self.series[i-1].day+'   ·   — means no baseline'
        self.caption.configure(text=msg+('   ·   Top 200' if len(rows)>200 else ''))
