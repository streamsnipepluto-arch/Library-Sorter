"""Read-only folder graph over a drive_map.Folder hierarchy."""
from dataclasses import dataclass
from math import cos, sin, tau, sqrt
import tkinter as tk
from tkinter import ttk

from duplicates import size_text
from hologram import BG, CYAN, DIM, GOLD
import storage

PAGE = 6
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
            self.page,index = divmod(position,PAGE)
            self.activate(index)

    def enter(self,folder):
        self.current = describe(folder)
        self.entries = folder.entries()
        self.maximum = max((item.size if hasattr(item,'children') else item.sig[2]
                            for item in self.entries), default=0)
        self.page = self.index = 0

    @property
    def visible(self):
        start = self.page*PAGE
        return [describe(e) for e in self.entries[start:start+PAGE]]

    @property
    def pages(self):
        return max(1,(len(self.entries)+PAGE-1)//PAGE)

    def turn(self,step):
        self.page = (self.page+step)%self.pages
        self.index = 0

    def activate(self,index):
        self.index = index
        child = self.visible[index]
        if child.folder is None:
            return False
        self.stack.append((self.current.folder,self.page,index))
        self.enter(child.folder)
        return True

    def up(self):
        if self.stack:
            parent,page,index = self.stack.pop()
            self.enter(parent)
            self.page,self.index = page,index


def positions(width,height,n):
    """Paired arcs leave a clear column for the parent and its label."""
    if n==1:
        return [(width*.80,height*.46)]
    slots = {2:[1,4],3:[0,2,4],4:[0,2,3,5],5:[0,1,2,3,5],6:list(range(6))}
    return [(width*(.5+(-1 if i<3 else 1)*(.35 if i%3==1 else .245)),
             height*(.155+.305*(i%3))) for i in slots.get(n,[])]


def tint(color,strength):
    return '#'+''.join(f'{round(int(BG[i:i+2],16)*(1-strength)+int(color[i:i+2],16)*strength):02x}'
                       for i in (1,3,5))


def short(name,limit):
    if len(name)<=limit:
        return name
    return name[:limit-5]+'…'+name[-4:]


def draw(c,nav,width,height,progress=1):
    c.delete('all')
    cx,cy = width/2,height/2
    nodes = nav.visible
    unit = min(width/15,height/12,48)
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
        rx,ry = width*.35*scale,height*.33*scale
        c.create_oval(cx-rx,cy-ry,cx+rx,cy+ry,fill='',outline='#163043')
    for j in range(84):
        x,y = (j*149+13)%width,(j*71+17)%height
        circle(x,y,1 if j%4 else 1.4,'#275065')
    hits = []
    for i,((x,y),node) in enumerate(zip(positions(width,height,len(nodes)),nodes)):
        x,y = cx+(x-cx)*progress,cy+(y-cy)*progress
        color = COLORS[node.kind]
        r = (9+max(0,unit-9)*sqrt(node.size/max(1,nav.maximum)))*progress
        c.create_line(cx,cy,x,y,fill=tint(color,.20),width=4)
        c.create_line(cx,cy,x,y,fill=tint(color,.74))
        for t in (.55,.60):
            circle(cx+(x-cx)*t,cy+(y-cy)*t,2,color)
        hits.append((x,y,r,i))
    for x,y,r,i in hits:
        node = nodes[i]
        color = COLORS[node.kind]
        orb(x,y,r,color,i==nav.index,node.folder is not None)
        if progress==1:
            text(x,y+r*1.32+10,short(node.label,max(8,min(23,int(width/45)))),GOLD if i==nav.index else '#e0f2fc')
            text(x,y+r*1.32+26,size_text(node.size),color)
    orb(cx,cy,unit,CYAN,False,True)
    text(cx,cy,'↑' if nav.stack else '●',BG,18)
    text(cx,cy+unit*1.3+12,short(nav.current.label,max(8,min(20,int(width/45)))),CYAN)
    return [(x,y,max(19,r*1.32),i) for x,y,r,i in hits]+[(cx,cy,unit*1.3,-1)]


class Explorer:
    def __init__(self,host):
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
        self.prev = ttk.Button(bar,text='‹',width=3,command=lambda:self.turn(-1))
        self.prev.pack(side='left')
        self.page = tk.Label(bar,bg=BG,fg=DIM)
        self.page.pack(side='left',padx=6)
        self.next = ttk.Button(bar,text='›',width=3,command=lambda:self.turn(1))
        self.next.pack(side='left')
        panel = tk.Frame(body,bg=BG)
        panel.pack(side='right',padx=12)
        self.total = tk.Label(panel,fg=CYAN,bg=BG,font=('Segoe UI',-14,'bold'))
        self.total.pack(anchor='w',pady=4)
        self.buttons = []
        for i in range(PAGE):
            b = tk.Button(panel,width=31,font=('Segoe UI',-12),anchor='w',bd=0,
                          activebackground='#204054',activeforeground='white',
                          pady=6,padx=8,command=lambda j=i:self.activate(j))
            b.pack(fill='x',pady=2)
            b.bind('<FocusIn>',lambda _,j=i:self.preview(j))
            b.bind('<Enter>',lambda _,j=i:self.preview(j))
            b.bind('<Leave>',lambda _:self.preview(self.nav.index) if self.nav else None)
            self.buttons.append(b)
        self.note = tk.Label(panel,fg=DIM,bg=BG,justify='left',wraplength=255,height=3)
        self.note.pack(anchor='w')
        self.canvas = tk.Canvas(body,bg=BG,highlightthickness=0)
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',self.paint)
        self.canvas.bind('<Map>',self.paint)
        self.canvas.bind('<Unmap>',self.stop)
        self.canvas.bind('<Destroy>',self.stop)
        self.canvas.bind('<Button-1>',self.click)
        self.canvas.bind('<Motion>',self.hover)
        self.canvas.bind('<Leave>',lambda _:self.describe(self.nav.index) if self.nav else None)

    def load(self,root,target=None):
        self.nav = Navigation(root) if root and root.count else None
        if self.nav:
            if target is not None:
                self.nav.descend_to(target)
            self.refresh()
        else:
            self.stop()
            self.hits = []
            self.canvas.delete('all')
            self.total.configure(text='No scanned files')
            self.path.set('')
            self.page.configure(text='—')
            self.note.configure(text='Select an online drive with scanned files or return to All drives.')
            for b in self.buttons+[self.up,self.prev,self.next]:
                b.configure(state='disabled',text='')

    def refresh(self,animate=False):
        nav = self.nav
        self.up.configure(text='↑ Parent',state='normal' if nav.stack else 'disabled')
        for button,title in [(self.prev,'‹'),(self.next,'›')]:
            button.configure(text=title,state='normal' if nav.pages>1 else 'disabled')
        self.page.configure(text=f'{nav.page+1} / {nav.pages}')
        self.total.configure(text=f'{nav.current.folder.count:,} files   /   {size_text(nav.current.size)}')
        nodes = nav.visible
        for i,b in enumerate(self.buttons):
            if i<len(nodes):
                node = nodes[i]
                b.configure(text=('›  ' if node.folder else '·  ')+short(node.label,22),
                            bg='#243748' if i==nav.index else '#102434',
                            fg=COLORS[node.kind],state='normal')
            else:
                b.configure(text='',bg=BG,state='disabled')
        self.describe(nav.index)
        self.paint(animate=animate)

    def preview(self,index):
        if self.nav and index<len(self.nav.visible):
            self.describe(index)

    def describe(self,i):
        node = self.nav.visible[i] if i>=0 else self.nav.current
        self.path.set(str(node.path))
        self.field.xview_moveto(1)
        detail = (f'{node.folder.count:,} files · leading type by size' if node.folder else 'File · read only')
        self.note.configure(text=f'{node.kind}   /   {size_text(node.size)}\n{detail}',fg=COLORS[node.kind])

    def stop(self,*_):
        if self.timer is not None:
            self.canvas.after_cancel(self.timer)
            self.timer = None

    def paint(self,*_,animate=False):
        self.stop()
        if self.nav and self.canvas.winfo_ismapped():
            self.render(0 if animate else 8)

    def render(self,step):
        self.timer = None
        progress = 1-(1-step/8)**3
        hits = draw(self.canvas,self.nav,max(1,self.canvas.winfo_width()),
                    max(1,self.canvas.winfo_height()),progress)
        self.hits = hits if step==8 else []
        if step<8:
            self.timer = self.canvas.after(22,self.render,step+1)

    def pick(self,event):
        for x,y,r,i in self.hits:
            if (event.x-x)**2+(event.y-y)**2<=r*r or (i>=0 and abs(event.x-x)<50 and y<=event.y<=y+r+32):
                return i
        return None

    def hover(self,event):
        i = self.pick(event)
        self.canvas.configure(cursor='hand2' if i is not None else '')
        if i is not None:
            self.describe(i)

    def click(self,event):
        i = self.pick(event)
        if i==-1:
            self.parent()
        elif i is not None:
            self.activate(i)

    def activate(self,i):
        entered = self.nav.activate(i)
        self.refresh(entered)

    def parent(self):
        self.nav.up()
        self.refresh(True)

    def turn(self,step):
        self.nav.turn(step)
        self.refresh()
