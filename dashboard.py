"""Tk storage overview. The charts use only standard Canvas primitives."""
from datetime import date,datetime
import tkinter as tk
from tkinter import ttk
import storage
import recommendations
import time_machine
import hologram
import drive_map
import constellation
from duplicates import size_text

INK='#f2f2f2'
MUTED='#afafaf'
GREEN='#c1c1c1'
BG='#101010'
CARD='#1b1b1b'
PALETTE=['#c1c1c1','#b4b4b4','#ffffff','#b0b0b0','#afafaf','#b9b9b9','#d1d1d1','#b7b7b7']


def when(seconds):
    return datetime.fromtimestamp(seconds).strftime('%d %b %Y · %H:%M')


def draw(c,width,series,live,online,stats,report,months):
    c.delete('all')
    w=max(820,width)
    mid=int(w*.52)
    def box(x,y,x2,y2,color):
        c.create_rectangle(x,y,x2,y2,fill=color,outline='')
    def text(x,y,value,size=13,color=INK,bold=False,anchor='w'):
        c.create_text(x,y,text=value,font=('Segoe UI',-size,'bold' if bold else 'normal'),
                      fill=color,anchor=anchor)
    def bar(x,y,length,fraction,color):
        box(x,y,x+length,y+9,'#404040')
        if fraction>0: box(x,y,x+length*min(fraction,1),y+9,color)
    box(0,0,w,380,BG)
    edges=[0,int(w*.37),int(w*.69),w+12]
    for i in range(3):
        box(edges[i],0,edges[i+1]-12,124,'#313131' if i==0 else CARD)
    point=series[-1] if series else None
    title='DRIVE CAPACITY' if live else ('LAST KNOWN CAPACITY' if point else 'CAPACITY UNAVAILABLE')
    text(18,21,title,12,'#d0d0d0',True)
    if point:
        fraction=point.used/point.total
        text(18,50,size_text(point.free)+' free',23,'white',True)
        bar(18,77,edges[1]-48,fraction,'#ababab' if fraction>=.9 else '#a7a7a7')
        text(18,104,f'{fraction:.1%} used  /  {size_text(point.total)} total',13,'white')
    else:
        text(18,58,'No reading',20,'white',True)
    x=edges[1]+18
    text(x,21,'ARCHIVE REVIEW',12,MUTED,True)
    text(x,51,size_text(stats['archive']) if online else 'Offline',23,INK,True)
    text(x,82,f"{len(stats['old']):,} candidates" if online else 'Reconnect to analyze',13,GREEN,True)
    text(x,103,f'Last modified ≥ {months} months ago',12,MUTED)
    x=edges[2]+18
    text(x,21,'DUPLICATES  /  ALL SCANNED DRIVES',11,MUTED,True)
    text(x,51,size_text(report['extra_bytes']) if report else 'No scan yet',23,INK,True)
    if report:
        text(x,82,f"{report['groups']:,} groups · includes backups" if report['include_targets']
             else f"{report['groups']:,} groups · sources only",12,MUTED)
        text(x,103,when(report['measured']),12,MUTED)
    else:
        text(x,86,'Run Find duplicates to measure',12,MUTED)
    box(0,136,mid-6,380,CARD)
    box(mid+6,136,w,380,CARD)
    text(18,160,'Selected files',17,INK,True)
    text(mid-24,160,f"{len(stats['files']):,}   /   {size_text(stats['total'])}",13,MUTED,False,'e')
    text(18,184,'Eligible source files only · grouped by type',12,MUTED)
    if not stats['types']: text(18,255,'No eligible files on this drive.',14,MUTED)
    for i,(name,size) in enumerate(stats['types']):
        y=210+21*i
        text(18,y,name,12)
        bar(105,y-4,mid-242,size/max(1,stats['total']),PALETTE[i%len(PALETTE)])
        text(mid-24,y,size_text(size),12,INK,True,'e')
    x=mid+24
    text(x,160,'Used space over time',17,INK,True)
    if not point:
        text(x,247,'No saved measurements.',13,MUTED)
        return
    text(x,184,('Measured ' if live else 'Last seen ')+when(point.measured),12,MUTED)
    if len(series)==1:
        text(x,248,size_text(point.used)+' used',20,GREEN,True)
        text(x,278,'A second day of data starts the chart.',13,MUTED)
        return
    delta=point.used-series[0].used
    text(x,211,('+' if delta>0 else '−' if delta<0 else '')+size_text(abs(delta))+' since first point',13,GREEN,True)
    low=min(v.used for v in series)
    high=max(v.used for v in series)
    spread=max(high-low,1)
    left=x+93
    right=w-25
    start=date.fromisoformat(series[0].day)
    span=(date.fromisoformat(point.day)-start).days
    points=[]
    for i in range(3):
        y=237+44*i
        value=high-round(i*spread/2) if high>low else high
        if high==low and i!=1: continue
        text(x,y,size_text(value),11,MUTED)
        c.create_line(left,y,right,y,fill='#404040')
    for v in series:
        px=left+(right-left)*(date.fromisoformat(v.day)-start).days/span
        py=325-88*(v.used-low)/spread if high>low else 281
        points.extend([px,py])
    c.create_line(*points,fill=GREEN,width=2)
    for px,py in zip(points[::2],points[1::2]):
        c.create_oval(px-2.5,py-2.5,px+2.5,py+2.5,fill=GREEN,outline='')
    text(left,352,series[0].day,11,MUTED)
    text(right,352,point.day,11,MUTED,False,'e')


class Dashboard:
    def __init__(self,parent,snapshot,refresh,host=None):
        self.data=snapshot
        self.host=host
        self.box=box=ttk.Frame(host) if host is not None else tk.Toplevel(parent)
        if host is not None: box.pack(fill='both',expand=True)
        if host is None:
            box.title('Library Sorter  /  Storage dashboard')
            box.transient(parent)
            box.geometry(f'{min(1110,parent.winfo_screenwidth()-45)}x{min(800,parent.winfo_screenheight()-85)}')
            box.configure(bg=BG)
        head=tk.Frame(box,bg=BG)
        head.pack(fill='x',padx=0,pady=6)
        tk.Label(head,text='Volume',font=('Segoe UI',-13,'bold'),bg=BG,fg=INK).pack(side='left',padx=(0,10))
        self.uids=sorted(snapshot.drives,key=lambda u:(u not in snapshot.mounts,snapshot.drives[u]))
        def choose(values,width):
            combo=ttk.Combobox(head,width=width,values=values,state='readonly')
            combo.pack(side='left',padx=4)
            combo.current(0)
            combo.bind('<<ComboboxSelected>>',self.update)
            return combo
        labels=[f"{snapshot.drives[u]}   {u[-8:]}   {'Online' if u in snapshot.mounts else 'Offline'}" for u in self.uids]
        self.drive=choose(labels or ['No local volume'],23)
        previous=getattr(host,'selected_volume',None)
        if previous in self.uids:
            self.drive.current(self.uids.index(previous))
        self.days=choose(['90 days','30 days','365 days'],9)
        self.months=choose(['12 months','6 months','24 months'],10)
        def reload():
            self.box.destroy()
            refresh()
        if host is None: ttk.Button(head,text='Refresh',command=reload).pack(side='right')
        self.switch=ttk.Button(head,text='Reports  →',command=self.toggle)
        self.switch.pack(side='right')
        self.back=ttk.Button(head,text='All drives',command=lambda:self.display('map'))
        self.back.pack(side='right',padx=4)
        self.explorer=hologram.Explorer(box,self.show_report)
        planner=getattr(host,'plan_transfer',None)
        self.timeline=time_machine.View(box)
        if host is not None:
            host.open_timeline=lambda:self.display('time')
        else:
            ttk.Button(head,text='Time Machine',command=lambda:self.display('time')).pack(side='right')
        self.advice=recommendations.View(box,planner,getattr(host,'review_duplicates',None))
        ttk.Button(head,text='Recommendations',command=lambda:self.display('advice')).pack(side='right')
        self.graph=constellation.Explorer(box,getattr(host,'layout_directory',None),planner)
        self.scene=drive_map.Map(box,snapshot,self.uids,self.choose_drive,lambda:self.display('rings'),self.browse,planner)
        self.reports=box=ttk.Frame(self.box)
        self.previous='map'
        self.reporting=False
        self.chart=tk.Canvas(box,bg=BG,height=380,highlightthickness=0)
        box.bind('<Configure>',self.resize)
        self.chart.pack(fill='x',padx=0)
        self.chart.bind('<Configure>',lambda e:self.paint(e.width))
        nav=tk.Frame(box,bg=BG)
        nav.pack(fill='x',padx=0,pady=8)
        self.mode=ttk.Combobox(nav,values=['Largest files','Leading file type','Largest folders','Archive review','Capacity history','Scan notes'],
                               state='readonly',width=20)
        self.mode.current(0)
        self.mode.pack(side='left')
        self.mode.bind('<<ComboboxSelected>>',self.table)
        self.caption=tk.StringVar()
        tk.Label(nav,textvariable=self.caption,bg=BG,fg=MUTED,font=('Segoe UI',-12)).pack(side='left',padx=12)
        self.detail=tk.StringVar()
        tk.Label(box,textvariable=self.detail,bg=BG,fg=MUTED,font=('Segoe UI',-12),anchor='w',
                 justify='left',wraplength=820).pack(side='bottom',fill='x',padx=0,pady=7)
        pane=ttk.Frame(box)
        pane.pack(fill='both',expand=True,padx=0)
        self.grid=grid=ttk.Treeview(pane,columns=('path','category','time','size'),show='headings',height=6)
        for col,width in zip(grid['columns'],[430,130,140,120]):
            grid.column(col,width=width,minwidth=75,stretch=col=='path',anchor='e' if col=='size' else 'w')
        for axis in ('x','y'):
            bar=ttk.Scrollbar(pane,orient='horizontal' if axis=='x' else 'vertical',command=getattr(grid,axis+'view'))
            grid.configure(**{axis+'scrollcommand':bar.set})
            bar.grid(row=int(axis=='x'),column=int(axis=='y'),sticky='ew' if axis=='x' else 'ns')
        grid.grid(row=0,column=0,sticky='nsew')
        pane.columnconfigure(0,weight=1)
        pane.rowconfigure(0,weight=1)
        grid.bind('<<TreeviewSelect>>',self.selected)
        self.update()
        self.display('map')
        if host is None:
            self.box.bind('<Escape>',lambda _:self.box.destroy())
            self.box.grab_set()

    def browse(self,folder):
        self.graph.load(self.scene.root,folder,self.uid)
        self.display('folders')

    def choose_drive(self,uid):
        self.drive.current(self.uids.index(uid))
        self.update()

    def display(self,name):
        panels={'time':self.timeline.frame,'advice':self.advice.frame,'folders':self.graph.frame,'map':self.scene.frame,'rings':self.explorer.frame,'reports':self.reports}
        for panel in panels.values():
            panel.pack_forget()
        panels[name].pack(fill='both',expand=True)
        if name=='time': self.timeline.load(self.data,self.uid,self.series)
        if name=='advice': self.advice.load(self.data,self.uid,self.stats,self.age)
        self.reporting=name=='reports'
        if not self.reporting:
            self.previous=name
        self.back.configure(state='disabled' if name=='map' else 'normal')
        self.switch.configure(text={'time':'←  Timeline','advice':'←  Advice','rings':'←  Rings','folders':'←  Folders','map':'←  Map'}[self.previous]
                              if self.reporting else 'Reports  →')

    def toggle(self):
        self.display(self.previous if self.reporting else 'reports')

    def show_report(self,mode):
        self.mode.set(mode)
        self.table()
        if not self.reporting:
            self.toggle()

    def resize(self,event):
        height=max(265,min(380,event.height-230))
        if int(self.chart.cget('height'))!=height:
            self.chart.configure(height=height)
            self.paint(self.chart.winfo_width())

    def selected(self,*_):
        items=self.grid.selection()
        if items: self.detail.set(self.grid.set(items[0],'path'))

    def update(self,*_):
        self.uid=self.uids[self.drive.current()] if self.uids else None
        if self.host is not None:
            self.host.selected_volume=self.uid
        self.age=int(self.months.get().split()[0])
        self.stats=storage.breakdown(self.data.rows,self.uid,self.data.measured,self.age)
        if self.previous=='advice': self.advice.load(self.data,self.uid,self.stats,self.age)
        self.series=storage.period(self.data.history.get(self.uid,[]),int(self.days.get().split()[0]))
        if self.previous=='time': self.timeline.load(self.data,self.uid,self.series)
        drive_changed=self.scene.uid!=self.uid
        self.scene.select(self.uid,self.stats)
        if drive_changed and (self.graph.nav is not None or self.previous=='folders'):
            self.graph.load(self.scene.root if self.previous=='folders' else None,uid=self.uid)
        self.explorer.data=hologram.layers(self.data,self.uid,self.stats,self.age)
        self.explorer.select(self.explorer.active)
        self.paint(self.chart.winfo_width())
        self.table()

    def paint(self,width):
        if not hasattr(self,'series'): return
        online=self.uid in self.data.mounts
        live=online and self.series and self.series[-1].measured==self.data.measured
        draw(self.chart,width,self.series,live,online,self.stats,self.data.report,self.age)
        self.chart.scale("all",0,0,1,int(self.chart.cget("height"))/380)

    def table(self,*_):
        self.grid.delete(*self.grid.get_children())
        mode=self.mode.get()
        titles=('Path','Type','Modified','Size')
        if mode=='Capacity history':
            titles=('Date','Capacity','Free','Used')
            records=[(v.day,size_text(v.total),size_text(v.free),size_text(v.used)) for v in reversed(self.series)]
            note='Latest reading per day in the selected period'
        elif mode=='Scan notes':
            titles=('All drives · exclusions and errors','','','')
            records=[(msg,'','','') for msg in self.data.notes]
            note='Select a row to read the full message'
        elif mode=='Largest folders':
            titles=('Folder','Files','Scope','Size')
            records=[(str(p),f'{count:,}','Direct files',size_text(n)) for p,n,count in self.stats['folders'][:200]]
            note='Top 200 by direct file size · subfolders counted separately'
        else:
            old=mode=='Archive review'
            files=self.stats['old' if old else 'files']
            leading=mode=='Leading file type'
            if leading:
                name=self.stats['types'][0][0] if self.stats['total'] else None
                files=[r for r in files if storage.category(r.src)==name]
            records=[(str(r.src),storage.category(r.src),datetime.fromtimestamp(r.sig[3]/1e9).strftime('%Y-%m-%d')
                      if r.sig[3]>0 else 'Unknown',size_text(r.sig[2])) for r in files[:200]]
            note='Top 200 · modification dates do not indicate last use' if old else 'Top 200 by size · select a row for its path'
            if leading: note=f'{name} · top 200 by size'
        for col,title in zip(self.grid['columns'],titles):
            self.grid.heading(col,text=title,anchor='e' if col=='size' else 'w')
        for row in records: self.grid.insert('','end',values=row)
        self.caption.set(note if records else 'No matching entries')
        self.detail.set(f'{len(self.data.notes)} scan notes across all drives. Duplicate bytes may include intentional backups. No cleanup runs here.')
