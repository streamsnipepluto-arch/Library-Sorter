"""Read-only multi-volume scene. All paths and sizes come from one snapshot."""
from collections import Counter
from dataclasses import dataclass, field
from math import cos, sin, tau
import tkinter as tk
from tkinter import ttk, messagebox

import storage
from duplicates import size_text
from hologram import BG, CYAN, DIM, GOLD

PAGE = 6
BATCH = 100


@dataclass
class Folder:
    path: object
    size: int = 0
    count: int = 0
    children: dict = field(default_factory=dict)
    files: list = field(default_factory=list)

    types: Counter = field(default_factory=Counter)

    def entries(self):
        folders = sorted(self.children.values(), key=lambda f: (-f.size, f.path.name.casefold()))
        # Rows in storage.breakdown are already largest first.
        return folders + self.files


def hierarchy(mount, rows):
    """Aggregate each eligible file once at each ancestor. Never resolve disk paths."""
    root = Folder(mount)
    for row in rows:
        try:
            parts = row.src.relative_to(mount).parts
        except ValueError:
            continue
        if not parts or '..' in parts:
            continue
        kind = storage.category(row.src)
        node = root
        for name in parts[:-1]:
            node.types[kind] += row.sig[2]
            node.count += 1
            node.size += row.sig[2]
            key = name.casefold()
            if key not in node.children:
                node.children[key] = Folder(node.path / name)
            node = node.children[key]
        node.count += 1
        node.size += row.sig[2]
        node.types[kind] += row.sig[2]
        node.files.append(row)
    return root


@dataclass(frozen=True)
class Core:
    uid: str
    mount: str
    name: str
    online: bool
    current: bool
    reading: object

    @property
    def state(self):
        if not self.online:
            return 'Offline'
        if self.current:
            return 'Online'
        return 'Last known' if self.reading else 'No reading'

    @property
    def usage(self):
        if self.reading and self.reading.total:
            return self.reading.used / self.reading.total
        return None


def cores(snapshot, uids):
    result = []
    for uid in uids:
        history = snapshot.history.get(uid, [])
        reading = history[-1] if history else None
        online = uid in snapshot.mounts
        current = online and reading is not None and reading.measured == snapshot.measured
        mount = str(snapshot.mounts.get(uid, snapshot.drives[uid])).rstrip('/\\') or '/'
        result.append(Core(uid, mount, snapshot.names.get(uid) or uid[-8:], online, current, reading))
    return result


def layout(items, width, height):
    if not items:
        return []
    cols = 2 if len(items)==4 else min(3,len(items))
    rows = (len(items)+cols-1)//cols
    dx,dy = width/cols,height/rows
    radius = max(1,min(dx*.37,(dy-53)*.59,185))
    return [(item,dx*(i%cols+.5+(cols-min(cols,len(items)-i//cols*cols))/2),
             dy*(i//cols+.5)-23,radius) for i,item in enumerate(items)]


def draw(canvas, items, selected, width, height):
    """Draw only on selection/resize. Return hit regions and movable link markers."""
    canvas.delete('all')
    def text(x,y,msg,color,size=12):
        canvas.create_text(x,y,text=msg,fill=color,font=('Segoe UI',-size,'bold'),anchor='center')
    if not items:
        text(width/2,height/2,'No recorded drives. Connect a local volume and refresh.',DIM)
        return [],[]
    for x in range(width//2%32,width,32):
        canvas.create_line(x,0,x,height,fill='#0e2332')
    for y in range(height//2%32,height,32):
        canvas.create_line(0,y,width,y,fill='#0e2332')

    cells = layout(items,width,height)
    markers,hits = [],[]
    online = [(x,y) for core,x,y,r in cells if core.online]
    # The central bus denotes presence only. There are no transfer routes.
    if len(online)>1:
        center = (width/2,height/2-23)
        for x,y in online:
            if (x,y)==center:
                continue
            canvas.create_line(x,y,*center,fill='#1c5268',width=4)
            canvas.create_line(x,y,*center,fill='#4598ae')
            marker = canvas.create_oval(x-2,y-2,x+2,y+2,fill=CYAN,outline='')
            markers.append((marker,(x,y),center))

    for core,x,y,r in cells:
        chosen = core.uid==selected
        color = GOLD if chosen else CYAN if core.online else '#7995ac'
        shade = '#704727' if chosen else '#155673' if core.online else '#263747'
        body = '#34291f' if chosen else '#0c2c3e' if core.online else '#142130'
        def ellipse(scale,z,fill,outline):
            canvas.create_oval(x-scale*r,y+(z-.36*scale)*r,x+scale*r,y+(z+.36*scale)*r,
                               fill=fill,outline=outline)
        def arc(scale,z,start,end,ink,weight):
            n = max(2,int(90*(end-start)/tau))
            points = [(x+r*scale*cos(start+(end-start)*j/n),
                       y+r*(z+.36*scale*sin(start+(end-start)*j/n))) for j in range(n+1)]
            canvas.create_line(*points,fill=ink,width=weight)
        ellipse(1.12,.34,'',shade)
        for z in (.30,.18,.06,-.06,-.18):
            ellipse(.96,z,body,shade)
            arc(.96,z,.20,2.94,color if z in (.30,-.18) else shade,1)
        ellipse(1,-.29,BG,color)
        ellipse(.72,-.29,body,shade)
        ellipse(.61,-.29,BG,shade)
        fraction = core.usage
        arc(.86,-.29,0,tau,'#243d50',max(3,int(r*.085)))
        if fraction:
            arc(.86,-.29,-1.57,tau*fraction-1.57,color,max(3,int(r*.085)))
        for j in range(40):
            a = tau*j/40
            canvas.create_line(x+.95*r*cos(a),y+r*(.342*sin(a)-.29),
                               x+1.05*r*cos(a),y+r*(.378*sin(a)-.29),fill=shade)
        text(x,y-.29*r,core.mount,color,max(12,min(25,int(.24*r))))
        label = core.name if len(core.name)<=14 else core.name[:13]+'…'
        text(x,y+.74*r+10,label,color)
        value = '—' if fraction is None else f'{fraction:.1%}'
        text(x,y+.74*r+29,f'{core.state}  ·  {value}',DIM)
        hits.append((core.uid,x-1.15*r,y-.72*r,x+1.15*r,y+.74*r+39))
    return hits,markers


class Map:
    def __init__(self,host,snapshot,uids,choose,focus,explore,planner=None):
        self.items = cores(snapshot,uids)
        self.choose = choose
        self.explore = explore
        self.root = None
        self.snapshot = snapshot
        self.uid = None
        self.first = 0
        self.hits,self.markers = [],[]
        self.timer = None
        self.motion = True
        self.phase = 0
        self.frame = tk.Frame(host,bg=BG)
        content = tk.Frame(self.frame,bg=BG)
        content.place(relx=.5,rely=.5,anchor='center',relwidth=1,relheight=1)
        self.frame.bind('<Configure>',lambda e:content.place_configure(
            width=min(0,1240-e.width),height=min(0,760-e.height)))
        panel = tk.Frame(content,bg=BG)
        panel.pack(side='right',fill='y',padx=12,pady=12)
        self.title = tk.Label(panel,bg=BG,fg=GOLD,font=('Segoe UI',-16,'bold'),anchor='w',wraplength=300)
        self.title.pack(fill='x')
        self.info = tk.Label(panel,bg=BG,fg=DIM,justify='left',anchor='w',wraplength=300)
        self.info.pack(fill='x',pady=5)
        actions = tk.Frame(panel,bg=BG)
        actions.pack(side='bottom',fill='x')
        self.open = ttk.Button(actions,text='Inspect rings',command=focus)
        self.open.pack(side='right')
        self.graph = ttk.Button(actions,text='Constellation  →',command=self.browse)
        self.graph.pack(side='left',fill='x',expand=True,padx=(0,5))
        self.planner = planner
        if planner:
            ttk.Button(panel,text='Plan selected folders…',command=self.plan).pack(side='bottom',fill='x',pady=4)
        self.note = tk.Label(panel,bg=BG,fg=DIM,justify='left',anchor='w',wraplength=300,height=3)
        self.note.pack(side='bottom',fill='x')
        area = ttk.Frame(panel)
        area.pack(fill='both',expand=True)
        tree = self.tree = ttk.Treeview(area,columns=('size',),selectmode='extended',height=4)
        tree.heading('#0',text='Scanned folders',anchor='w')
        tree.heading('size',text='Size',anchor='e')
        tree.column('#0',width=199)
        tree.column('size',width=100,anchor='e')
        scroll = ttk.Scrollbar(area,command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        tree.pack(side='left',fill='both',expand=True)
        tree.bind('<<TreeviewOpen>>',self.expand)
        tree.bind('<<TreeviewSelect>>',self.inspect)
        tree.bind('<Return>',self.more)
        tree.bind('<Double-1>',self.more)
        tools = tk.Frame(content,bg=BG)
        tools.pack(side='bottom',fill='x',padx=10,pady=10)
        self.pause = ttk.Button(tools,text='Pause links',command=self.toggle)
        self.pause.pack(side='right')
        self.page = tk.Label(tools,bg=BG,fg=DIM)
        if len(self.items)>PAGE:
            for name,step in [('‹',-1),('›',1)]:
                ttk.Button(tools,text=name,width=3,command=lambda n=step:self.turn(n)).pack(side='left')
        self.page.pack(side='left',padx=5)
        canvas = self.canvas = tk.Canvas(content,bg=BG,highlightthickness=0)
        canvas.pack(fill='both',expand=True)
        canvas.bind('<Configure>',self.paint)
        canvas.bind('<Map>',self.paint)
        canvas.bind('<Unmap>',self.stop)
        canvas.bind('<Destroy>',self.stop)
        canvas.bind('<Button-1>',self.click)

    def select(self,uid,stats):
        if uid==self.uid and hasattr(self,'nodes'):
            return
        self.uid = uid
        self.root = None
        self.graph.configure(state="disabled")
        self.nodes,self.pending,self.pages = {},{},{}
        self.tree.delete(*self.tree.get_children())
        self.first = next((i//PAGE*PAGE for i,c in enumerate(self.items) if c.uid==uid),0)
        self.note.configure(text='Select a row for its scanned path.')
        if uid is None:
            self.title.configure(text='No drives available')
            self.info.configure(text='Connect a volume and refresh.')
            self.open.configure(state='disabled')
        else:
            core = next(c for c in self.items if c.uid==uid)
            self.title.configure(text=f'{core.mount}   /   {core.name}')
            message = 'Capacity unavailable'
            if core.reading:
                p = core.reading
                message = f'{size_text(p.free)} free of {size_text(p.total)}'
                if not core.current:
                    message = 'Last known · '+p.day+'\n'+message
            if core.online:
                self.root = root = hierarchy(self.snapshot.mounts[uid],stats['files'])
                message += f'\n{root.count:,} scanned files · {size_text(root.size)}'
                if root.count: self.graph.configure(state='normal')
                self.populate('',root.entries())
                if not root.count:
                    self.note.configure(text='No eligible files. Review scan folders and notes.')
            else:
                message += '\nOffline · last recorded drive letter'
                self.note.configure(text='Use Archives for indexed paths or reconnect and refresh.')
            self.info.configure(text=message)
        self.paint()

    def plan(self):
        nodes = [self.nodes.get(k) for k in self.tree.selection()]
        if not nodes or any(not isinstance(n,Folder) for n in nodes):
            return messagebox.showinfo('Select folders','Select one or more whole folders. Use Ctrl for multiple folders.')
        self.planner([n.path for n in nodes],self.uid)

    def browse(self):
        selection = self.tree.selection()
        node = self.nodes.get(selection[0]) if selection else None
        self.explore(node if isinstance(node,Folder) else self.root)

    def populate(self,parent,entries,start=0):
        for node in entries[start:start+BATCH]:
            folder = isinstance(node,Folder)
            path,size = (node.path,node.size) if folder else (node.src,node.sig[2])
            key = self.tree.insert(parent,'end',text=path.name,values=(size_text(size),))
            self.nodes[key] = node
            if folder:
                self.pending[key] = self.tree.insert(key,'end',text='…')
        if start+BATCH<len(entries):
            key = self.tree.insert(parent,'end',text='More…  (Enter)')
            self.pages[key] = (parent,entries,start+BATCH)

    def more(self,event):
        key = self.tree.identify_row(event.y) if event.keysym!='Return' else self.tree.focus()
        if key in self.pages:
            args = self.pages.pop(key)
            self.tree.delete(key)
            self.populate(*args)
            return 'break'

    def expand(self,event):
        key = self.tree.focus()
        if key in self.pending:
            self.tree.delete(self.pending.pop(key))
            self.populate(key,self.nodes[key].entries())

    def inspect(self,event):
        selection = self.tree.selection()
        node = self.nodes.get(selection[0]) if selection else None
        if node:
            msg = f'{node.count:,} files · {node.path}' if isinstance(node,Folder) else str(node.src)
            self.note.configure(text=msg)

    def click(self,event):
        for uid,x,y,right,bottom in self.hits:
            if x<=event.x<=right and y<=event.y<=bottom:
                self.choose(uid)
                if self.root and self.root.count:
                    self.explore(self.root)
                return

    def turn(self,step):
        pages = (len(self.items)+PAGE-1)//PAGE
        self.choose(self.items[((self.first//PAGE+step)%pages)*PAGE].uid)

    def paint(self,*_):
        self.stop()
        if not self.canvas.winfo_ismapped():
            return
        items = self.items[self.first:self.first+PAGE]
        self.hits,self.markers = draw(self.canvas,items,self.uid,self.canvas.winfo_width(),self.canvas.winfo_height())
        count = len(self.items)
        page = f'{self.first+1}–{self.first+len(items)} / {count}' if count>PAGE else ('1 drive' if count==1 else f'{count} drives')
        self.page.configure(text=page+'   ·   Links show connectivity')
        self.pause.configure(state='normal' if self.markers else 'disabled')
        self.animate()

    def toggle(self):
        self.motion = not self.motion
        self.pause.configure(text='Pause links' if self.motion else 'Resume links')
        self.stop()
        self.animate()

    def stop(self,*_):
        if self.timer is not None:
            self.canvas.after_cancel(self.timer)
            self.timer = None

    def animate(self):
        self.timer = None
        if self.motion and self.markers and self.canvas.winfo_ismapped():
            self.phase = (self.phase+.018)%1
            for marker,(x,y),(a,b) in self.markers:
                t = .67+.33*self.phase
                px,py = x+(a-x)*t,y+(b-y)*t
                self.canvas.coords(marker,px-2,py-2,px+2,py+2)
            self.timer = self.canvas.after(50,self.animate)
