"""Read-only folder graph over a drive_map.Folder hierarchy."""
from dataclasses import dataclass
from math import cos, sin, tau, sqrt
import tkinter as tk
from tkinter import ttk, messagebox

from duplicates import size_text
from hologram import BG, CYAN, DIM, GOLD
import storage

import sqlite3
import spatial

COLORS = {'Video':'#5ce4f6', 'Photos':'#82aaff', 'Audio':'#ffba76',
          '3D models':'#be9bff', '3D printing':'#72e7ae', 'Design':'#ff94c9',
          'Documents':'#e7d98b', 'Other':'#9eb7cc', 'Mixed':'#c8d9e8'}


def dominant(totals):
    top = max(totals.values(), default=0)
    winners = [k for k,v in totals.items() if v==top]
    return winners[0] if top and len(winners)==1 else 'Mixed'


@dataclass(frozen=True)
class Node:
    path: object
    size: int
    kind: str
    folder: object = None

    @property
    def label(self):
        return self.path.name or str(self.path)


def describe(entry):
    if hasattr(entry,'children'):
        return Node(entry.path,entry.size,dominant(entry.types),entry)
    return Node(entry.src,entry.sig[2],storage.category(entry.src))


class Navigation:
    def __init__(self,root):
        self.stack = []
        self.enter(root)

    def descend_to(self,target):
        # Preserve the route back to the drive when entering via a tree selection.
        for name in target.path.relative_to(self.current.path).parts:
            child = self.current.folder.children[name.casefold()]
            position = next(i for i,v in enumerate(self.entries) if v is child)
            self.activate(position)

    def enter(self,folder):
        self.current = describe(folder)
        self.entries = folder.entries()
        self.maximum = max((item.size if hasattr(item,'children') else item.sig[2]
                            for item in self.entries), default=0)
        self.index = 0
        self.visible = [describe(e) for e in self.entries]

    def activate(self,index):
        self.index = index
        child = self.visible[index]
        if child.folder is None:
            return False
        self.stack.append((self.current.folder,index))
        self.enter(child.folder)
        return True

    def up(self):
        if self.stack:
            parent,index = self.stack.pop()
            self.enter(parent)
            self.index = index


def tint(color,strength):
    return '#'+''.join(f'{round(int(BG[i:i+2],16)*(1-strength)+int(color[i:i+2],16)*strength):02x}'
                       for i in (1,3,5))


def short(name,limit):
    if len(name)<=limit:
        return name
    return name[:limit-5]+'…'+name[-4:]


def draw(c,nav,width,height,space,camera,progress=1):
    c.delete('all')
    def project(point):
        x,y = camera.screen(*point)
        return width/2+x,height/2+y
    cx,cy = project((0,0))
    nodes = nav.visible
    zoom = camera.scale
    detail = zoom>=.55 or (len(nodes)<=60 and zoom>=.27)
    unit = min(48*zoom,90)
    def circle(x,y,r,fill='',edge=''):
        c.create_oval(x-r,y-r,x+r,y+r,fill=fill,outline=edge)
    def text(x,y,title,color,size=12):
        c.create_text(x,y,text=title,fill=color,anchor='center',font=('Segoe UI',-size,'bold'))
    def orb(x,y,r,color,selected,folder):
        for k,alpha in ((1.23,.06),(1.15,.13),(1.07,.25)):
            circle(x,y,r*k,tint(color,alpha))
        circle(x,y,r,tint(color,.21),color)
        for i in range(1,8):
            circle(x-r*i*.036,y-r*i*.045,r*(.9-i*.10),tint(color,.23+i*.084))
        if folder:
            c.create_oval(x-r*1.24,y-r*.32,x+r*1.24,y+r*.32,outline=color,fill='')
        if selected:
            for j in range(4):
                a = j*tau/4
                c.create_line(*[(x+1.32*r*cos(a+k*.06),y+1.32*r*sin(a+k*.06))
                                for k in range(-6,7)],fill=GOLD,width=2)
    for scale in (.62,1,1.27):
        rx,ry = 280*zoom*scale,215*zoom*scale
        c.create_oval(cx-rx,cy-ry,cx+rx,cy+ry,fill='',outline='#163043')
    for j in range(84):
        x,y = (j*149+13)%width,(j*71+17)%height
        circle(x,y,1 if j%4 else 1.4,'#275065')
    hits = []
    labels = []
    for i,point,count in space.visible(camera,width,height):
        x,y = project(point)
        if not (-130<x<width+130 and -130<y<height+130):
            continue
        if i is None:
            circle(x,y,13,'#14374c','#347f98')
            text(x,y,str(count) if count<1000 else f'{count//1000}k',CYAN,11)
            hits.append((x,y,14,None))
            continue
        node = nodes[i]
        color = COLORS[node.kind]
        x,y = cx+(x-cx)*progress,cy+(y-cy)*progress
        r = max(3,(10+32*sqrt(node.size/max(1,nav.maximum)))*min(zoom,2)*progress)
        if detail or i==nav.index:
            c.create_line(cx,cy,x,y,fill=tint(color,.20),width=4)
            c.create_line(cx,cy,x,y,fill=tint(color,.74))
        hits.append((x,y,max(7,r*1.32),i))
        labels.append((x,y,r,i))
    for x,y,r,i in labels:
        node = nodes[i]
        color = COLORS[node.kind]
        if detail:
            orb(x,y,r,color,i==nav.index,node.folder is not None)
        else:
            circle(x,y,r,color,GOLD if i==nav.index else '')
        if progress==1 and zoom>=.68:
            limit = min(22,int(10*zoom))
            text(x,y+r*1.32+10,short(node.label,limit),GOLD if i==nav.index else '#e0f2fc')
            text(x,y+r*1.32+26,size_text(node.size),color)
    if -140<cx<width+140 and -140<cy<height+140:
        if detail:
            orb(cx,cy,unit,CYAN,False,True)
            text(cx,cy,'↑' if nav.stack else '●',BG,18)
            if zoom>=.68:
                text(cx,cy+unit*1.3+12,short(nav.current.label,min(20,int(10*zoom))),CYAN)
        else:
            circle(cx,cy,max(3,unit),CYAN)
        hits.append((cx,cy,max(6,unit*1.3),-1))
    # At fit scale, reserve space for the selection first, then larger entries.
    if progress==1 and zoom<.68 and len(nodes)<=60:
        boxes=[(x-r-2,y-r-2,x+r+2,y+r+2) for x,y,r,_ in hits]
        placed=0
        for x,y,r,i in sorted(labels,key=lambda v:(v[3]!=nav.index,-nodes[v[3]].size)):
            name=short(nodes[i].label,15)
            size=size_text(nodes[i].size)
            half=max(len(name),len(size))*4+6
            gap=r*1.32+19
            positions=[(x,y+gap),(x,y-gap),(x+gap+half-13,y),(x-gap-half+13,y)]
            if i==nav.index: positions.extend([(half+8,24),(width-half-8,24)])
            for a,b in positions:
                left,top,right,bottom=a-half,b-16,a+half,b+16
                if left<0 or top<0 or right>width or bottom>height: continue
                if any(l<right and h>left and t<bottom and k>top for l,t,h,k in boxes): continue
                boxes.append((left,top,right,bottom))
                c.create_rectangle(left,top,right,bottom,fill=BG,outline='')
                text(a,b-7,name,GOLD if i==nav.index else '#e0f2fc',11)
                text(a,b+7,size,COLORS[nodes[i].kind],10)
                placed+=1
                break
            if placed>=8: break
    return hits


class Explorer:
    def __init__(self,host,directory=None,planner=None):
        self.store = spatial.Layouts(directory) if directory else None
        self.views = {}
        self.drag = self.camera = None
        self.frame = tk.Frame(host,bg=BG)
        self.nav = self.timer = None
        self.hits = []
        body = tk.Frame(self.frame,bg=BG)
        body.place(relx=.5,rely=.5,anchor='center',relwidth=1,relheight=1)
        self.frame.bind('<Configure>',lambda e:body.place_configure(
            width=min(0,1260-e.width),height=min(0,780-e.height)))
        bar = tk.Frame(body,bg=BG)
        bar.pack(side='bottom',fill='x',padx=10,pady=8)
        self.up = ttk.Button(bar,text='↑ Parent',command=self.parent)
        self.up.pack(side='left')
        self.path = tk.StringVar()
        self.field = ttk.Entry(bar,textvariable=self.path,state='readonly')
        self.field.pack(side='left',fill='x',expand=True,padx=8)
        for title,action in [('−',lambda:self.zoom(.8)),('+',lambda:self.zoom(1.25)),
                             ('Fit',self.fit),('Reset layout',self.reset)]:
            ttk.Button(bar,text=title,command=action).pack(side='left',padx=2)
        panel = tk.Frame(body,bg=BG)
        panel.pack(side='right',fill='y',padx=10,pady=8)
        self.total = tk.Label(panel,fg=CYAN,bg=BG,font=('Segoe UI',-14,'bold'))
        self.total.pack(anchor='w',pady=4)
        self.planner = planner
        if planner:
            self.plan_button = ttk.Button(panel,text='Plan current folder…',command=self.plan,state='disabled')
            self.plan_button.pack(side='bottom',fill='x',pady=4)
        self.status = tk.Label(panel,fg=GOLD,bg=BG,wraplength=226,justify='left')
        self.status.pack(side='bottom',anchor='w')
        self.note = tk.Label(panel,fg=DIM,bg=BG,justify='left',wraplength=226,height=3)
        self.note.pack(side='bottom',anchor='w')
        scroll = ttk.Scrollbar(panel)
        scroll.pack(side='right',fill='y')
        self.list = tk.Listbox(panel,width=26,exportselection=False,relief='flat',
                               yscrollcommand=scroll.set,font=('Segoe UI',-13))
        self.list.pack(fill='both',expand=True)
        scroll.configure(command=self.list.yview)
        self.list.bind('<<ListboxSelect>>',self.locate)
        self.list.bind('<Return>',self.open_selected)
        self.list.bind('<Double-1>',self.open_selected)
        self.canvas = tk.Canvas(body,bg=BG,highlightthickness=0)
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',self.paint)
        self.canvas.bind('<Map>',self.paint)
        self.canvas.bind('<Unmap>',self.stop)
        self.canvas.bind('<Destroy>',self.stop)
        self.canvas.bind('<Button-1>',self.press)
        self.canvas.bind('<B1-Motion>',self.motion)
        self.canvas.bind('<ButtonRelease-1>',self.release)
        self.canvas.bind('<MouseWheel>',self.wheel)
        self.canvas.bind('<Button-4>',lambda e:self.zoom(1.15,e))
        self.canvas.bind('<Button-5>',lambda e:self.zoom(1/1.15,e))
        self.canvas.bind('<Motion>',self.hover)
        self.canvas.bind('<Leave>',lambda _:self.describe(self.nav.index) if self.nav else None)

    def load(self,root,target=None,uid=None):
        self.remember()
        self.uid = uid
        self.root = root
        self.nav = Navigation(root) if root and root.count else None
        if self.nav and target:
            self.nav.descend_to(target)
        self.refresh()

    def plan(self):
        if self.nav and self.nav.stack:
            self.planner([self.nav.current.path],self.uid)

    def remember(self):
        if self.nav and self.camera:
            self.views[self.key] = self.camera

    def refresh(self,animate=False):
        self.stop()
        self.drag = self.camera = None
        self.hits = []
        self.list.delete(0,'end')
        self.status.configure(text='')
        nav = self.nav
        if self.planner:
            self.plan_button.configure(state='normal' if nav and nav.stack else 'disabled')
        if not nav:
            self.canvas.delete('all')
            self.total.configure(text='No scanned files')
            self.note.configure(text='Choose an online drive with scanned files.')
            self.up.configure(state='disabled')
            self.path.set('')
            return
        self.key = (self.uid,str(nav.current.path.relative_to(self.root.path)).casefold())
        self.names = [('d:' if n.folder else 'f:')+n.label.casefold() for n in nav.visible]
        try:
            saved = self.store.read(self.key) if self.store else {}
        except (sqlite3.Error,OSError):
            saved = {}
            self.status.configure(text='Saved layout unavailable.')
        self.space = spatial.Space(self.names,saved)
        self.camera = self.views.get(self.key)
        if self.space.rejected:
            self.status.configure(text='Overlapping nodes were repositioned.')
        self.up.configure(state='normal' if nav.stack else 'disabled')
        self.total.configure(text=f'{nav.current.folder.count:,} eligible   /   {size_text(nav.current.size)}')
        for start in range(0,len(nav.visible),500):
            self.list.insert('end',*[('›  ' if n.folder else '·  ')+n.label for n in nav.visible[start:start+500]])
        self.highlight()
        self.paint(animate=animate)

    def highlight(self):
        i = self.nav.index
        self.list.selection_clear(0,'end')
        self.list.selection_set(i)
        self.list.activate(i)
        self.list.see(i)
        self.describe(i)

    def locate(self,event):
        choice = self.list.curselection()
        if not choice or not self.camera:
            return
        self.nav.index = i = choice[0]
        self.camera.x,self.camera.y = self.space.points[i]
        self.camera.scale = max(self.camera.scale,1)
        self.describe(i)
        self.paint()

    def open_selected(self,event):
        choice = self.list.curselection()
        if choice:
            self.activate(choice[0])
        return 'break'

    def describe(self,i):
        node = self.nav.visible[i] if i>=0 else self.nav.current
        self.path.set(str(node.path))
        self.field.xview_moveto(1)
        self.note.configure(text=(f'{size_text(node.size)} · {node.folder.count:,} files\nLargest type · {node.kind}' if node.folder else
                                  f'{node.kind}   /   {size_text(node.size)}\nFile · read only'),fg=COLORS[node.kind])

    def stop(self,*_):
        if self.timer is not None:
            self.canvas.after_cancel(self.timer)
            self.timer = None

    def paint(self,*_,animate=False):
        self.stop()
        if self.nav and self.canvas.winfo_ismapped():
            if self.camera is None:
                self.camera = self.space.fit(max(1,self.canvas.winfo_width()),max(1,self.canvas.winfo_height()))
            self.render(0 if animate and len(self.nav.visible)<120 else 8)

    def render(self,step):
        self.timer = None
        progress = 1-(1-step/8)**3
        hits = draw(self.canvas,self.nav,max(1,self.canvas.winfo_width()),
                    max(1,self.canvas.winfo_height()),self.space,self.camera,progress)
        self.hits = hits if step==8 else []
        if step<8:
            self.timer = self.canvas.after(22,self.render,step+1)

    def hit(self,event):
        for x,y,r,i in reversed(self.hits):
            if (event.x-x)**2+(event.y-y)**2<=r*r:
                return x,y,i
        return None

    def hover(self,event):
        if self.drag:
            return
        hit = self.hit(event)
        self.canvas.configure(cursor='hand2' if hit else '')
        if hit and hit[2] is not None:
            self.describe(hit[2])

    def press(self,event):
        if self.nav and self.camera:
            if self.timer is not None:
                self.paint()
            self.drag = (event.x,event.y,self.hit(event),False)

    def motion(self,event):
        if not self.drag:
            return
        x,y,hit,moved = self.drag
        dx,dy = event.x-x,event.y-y
        if not moved and dx*dx+dy*dy<25:
            return
        if hit and hit[2] is not None and hit[2]>=0:
            i = hit[2]
            if self.camera.scale<.35:
                self.status.configure(text='Zoom in to arrange nodes.')
                self.drag = x,y,hit,True
                return
            a,b = self.space.points[i]
            if not self.space.move(i,(a+dx/self.camera.scale,b+dy/self.camera.scale)):
                self.status.configure(text='Occupied · keeping last clear position')
                self.drag = x,y,hit,True
                return
            self.status.configure(text='')
            self.nav.index = i
            self.highlight()
        else:
            self.camera.x -= dx/self.camera.scale
            self.camera.y -= dy/self.camera.scale
        self.drag = event.x,event.y,hit,True
        self.paint()

    def release(self,event):
        if not self.drag:
            return
        self.motion(event)
        _,_,hit,moved = self.drag
        self.drag = None
        if not hit:
            return
        x,y,i = hit
        if moved:
            if i is not None and i>=0 and self.store and self.camera.scale>=.35:
                try:
                    self.store.put(self.key,self.names[i],self.space.points[i])
                except (sqlite3.Error,OSError):
                    self.status.configure(text='Position changed for this view only. Save failed.')
        elif i is None:
            self.camera.x,self.camera.y = self.camera.world(x-self.canvas.winfo_width()/2,y-self.canvas.winfo_height()/2)
            self.zoom(2)
        elif i==-1:
            self.parent()
        else:
            self.activate(i)

    def wheel(self,event):
        self.zoom(1.15 if event.delta>0 else 1/1.15,event)

    def zoom(self,factor,event=None):
        if self.camera and not self.drag:
            self.status.configure(text='')
            x = event.x-self.canvas.winfo_width()/2 if event else 0
            y = event.y-self.canvas.winfo_height()/2 if event else 0
            self.camera.zoom(x,y,factor)
            self.paint()

    def fit(self):
        self.camera = None
        self.status.configure(text='')
        self.paint()

    def reset(self):
        if not self.nav or not messagebox.askyesno('Reset layout?',
                'Clear saved positions in this folder? Files and other layouts stay unchanged.',
                parent=self.frame.winfo_toplevel(),default='no'):
            return
        try:
            if self.store:
                self.store.clear(self.key)
        except (sqlite3.Error,OSError):
            self.status.configure(text='Could not reset the saved layout.')
            return
        self.views.pop(self.key,None)
        self.refresh()

    def activate(self,i):
        self.remember()
        if self.nav.activate(i):
            self.refresh(True)
        else:
            self.highlight()
            self.paint()

    def parent(self):
        if self.nav.stack:
            self.remember()
            self.nav.up()
            self.refresh(True)
