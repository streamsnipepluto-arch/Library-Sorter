"""Read-only, orthographically projected storage layers. No filesystem access."""
from dataclasses import dataclass
from datetime import datetime
from math import cos, sin, tau, hypot
import tkinter as tk
from tkinter import ttk

from duplicates import size_text

BG = '#091520'
CYAN = '#6ae4fa'
GOLD = '#ffc477'
DIM = '#99b2c6'


@dataclass(frozen=True)
class Layer:
    name: str
    share: float | None
    detail: str
    report: str

    @property
    def value(self):
        if self.share is None:
            return '—'
        if 0 < self.share < .001:
            return '<0.1%'
        if .999 < self.share < 1:
            return '>99.9%'
        return f'{self.share:.1%}'


def layers(snapshot, uid, stats, months):
    online = uid in snapshot.mounts
    history = snapshot.history.get(uid, [])
    point = history[-1] if history else None
    capacity = None
    detail = 'No capacity reading available.'
    if point and point.total:
        capacity = point.used / point.total
        prefix = 'Used' if online and point.measured == snapshot.measured else 'Last known'
        date = datetime.fromtimestamp(point.measured).strftime('%d %b %Y')
        detail = (f'{prefix} · {date}\n{size_text(point.used)} of {size_text(point.total)}'
                  f'\n{size_text(point.free)} free')
    drive = Layer('Drive usage', capacity, detail, 'Capacity history')
    count = len(stats['files'])
    old = len(stats['old'])
    type_label = 'File types'
    type_share = age_share = None
    message = ('No drive selected.' if uid is None else
               'Drive offline. Reconnect and refresh to analyze files.' if not online else
               'No eligible files. Check your scan folders.')
    types = age = message
    if online and count:
        if stats['total']:
            name, size = stats['types'][0]
            type_label = name + ' share'
            type_share = size / stats['total']
            types = (f'Largest type by size · {name}\n{size_text(size)} of {size_text(stats["total"])}'
                     f'\n{count:,} eligible files in scan')
        else:
            types = 'Scanned files contain no data.'
        age_share = old / count
        age = (f'{old:,} of {count:,} files · {size_text(stats["archive"])}\n'
               f'Modified ≥ {months} months ago.\nCheck dependencies before moving.')
    return (drive, Layer(type_label, type_share, types, 'Leading file type'),
            Layer('Archive review', age_share, age, 'Archive review'))


@dataclass(frozen=True)
class Projection:
    width: int
    height: int
    tilt: float
    spacing: float

    @property
    def scale(self):
        return min(self.width / 2.65, self.height / (2 * (1.25*self.tilt + self.spacing + .19)))

    def point(self, r, t, z):
        return (self.width/2 + self.scale*r*cos(t),
                self.height/2 + self.scale*(self.tilt*r*sin(t)-z))

    def ring(self, i):
        return 1 - .12*i, (1-i)*self.spacing

    def pick(self, x, y):
        # Top surfaces are painted last and receive clicks first.
        for i in range(3):
            radius, z = self.ring(i)
            distance = hypot((x-self.width/2)/self.scale,
                             ((y-self.height/2)/self.scale+z)/self.tilt)
            if .31 <= distance <= radius:
                return i


def draw(canvas, view, data, active, angle):
    canvas.delete('all')
    point = view.point

    def path(radius, z, start=0, end=tau):
        n = max(2, int(120*(end-start)/tau))
        return [point(radius, start+(end-start)*k/n, z) for k in range(n+1)]

    def line(points, color, width=1):
        canvas.create_line(*points, fill=color, width=width)

    def band(r, inner, z, start, end, color):
        canvas.create_polygon(*(path(r,z,start,end)+path(inner,z,start,end)[::-1]),
                              outline='', fill=color)

    for x in range(view.width//2 % 32, view.width, 32):
        line([(x,0),(x,view.height)], '#0e202f')
    for y in range(view.height//2 % 32, view.height, 32):
        line([(0,y),(view.width,y)], '#0e202f')
    base = -view.spacing-.1
    line(path(1.12,base),'#24546b')
    for j in range(72):
        t = angle+j*tau/72
        line([point(1.15,t,base),point(1.23 if j%6==0 else 1.18,t,base)],
             '#6697af' if j%6==0 else '#235267')
    for j in range(24):
        t = angle+j*tau/24
        line([point(.26,t,-view.spacing),point(.26,t,view.spacing)], '#194962')
    for i in (2,1,0):
        r,z = view.ring(i)
        share = data[i].share
        bright,fill,shadow = ((GOLD,'#674321','#3c2a20') if i==active else
                              (CYAN,'#16506a','#102f44'))
        if share is None:
            bright,fill,shadow = '#75899e','#263648','#162333'
        half = tau/2
        canvas.create_polygon(*(path(r,z,0,half)+path(r,z-.085,0,half)[::-1]),
                              outline='',fill=shadow)
        line(path(r,z-.085,0,half),fill,2)
        for j in range(36):
            t = (j+angle%1)*half/36
            line([point(r,t,z),point(r,t,z-.085)],fill)
        band(r,.31,z,0,tau,'#0b1c2b')
        band(r,r-.19,z,0,tau,'#253749')
        start = angle+i*.95
        end = start+tau*(share or 0)
        line(path(r,z),'#577084')
        if share:
            band(r,r-.19,z,start,end,fill)
            line(path(r,z,start,end),shadow,7)
            line(path(r,z,start,end),bright,2)
            line(path(r-.19,z,start,end),bright)
            line([point(r-.19,end,z),point(r+.035,end,z)],'#f1faff',2)
        for j in range(96):
            t = start+j*tau/96
            line([point(r-.035,t,z),point(r-(.15 if j%6==0 else .075),t,z)],
                 bright if t<end else '#506a82')
        line(path(.31,z),bright)
        line(path(r-.24,z),fill)
        for j in range(12):
            t = start+j*tau/12
            line(path(.37,z,t,t+.41),bright)
            line([point(.41,t,z),point(r-.24,t,z)],fill)
    for i in range(3):
        r,z = view.ring(i)
        x,y = point(1.12,0,z)
        color = GOLD if i==active else DIM
        line([point(r,0,z),(x,y)],color)
        canvas.create_text(x+4,y,text=f'0{i+1}',anchor='w',fill=color,font=('Consolas',-12,'bold'))


class Explorer:
    def __init__(self, host, open_report):
        self.frame = tk.Frame(host,bg=BG)
        self.active = 0
        self.data = self.view = self.drag = None
        self.queued = False
        self.angle, self.tilt = -.99, .45
        content = tk.Frame(self.frame,bg=BG)
        content.place(relx=.5,rely=.5,anchor='center',relwidth=1,relheight=1)
        self.frame.bind('<Configure>',lambda e:content.place_configure(
            width=min(0,1180-e.width),height=min(0,760-e.height)))
        panel = tk.Frame(content,bg=BG)
        panel.pack(side='right',padx=16)
        self.title = tk.Label(panel,bg=BG,fg=GOLD,font=('Segoe UI',-12,'bold'))
        self.title.pack(anchor='w')
        self.value = tk.Label(panel,bg=BG,fg='#e2f7ff',font=('Segoe UI',-34,'bold'))
        self.value.pack(anchor='w')
        self.detail = tk.Label(panel,bg=BG,fg=DIM,font=('Segoe UI',-13),justify='left',
                               anchor='w',height=4,wraplength=244)
        self.detail.pack(fill='x')
        self.buttons = []
        for i in range(3):
            button = tk.Button(panel,command=lambda j=i:self.select(j),width=29,anchor='w',
                               relief='flat',bd=0,padx=10,pady=7,font=('Segoe UI',-13),
                               activebackground='#204054',activeforeground='white')
            button.pack(fill='x',pady=2)
            self.buttons.append(button)
        self.report = ttk.Button(panel,command=lambda:open_report(self.data[self.active].report))
        self.report.pack(fill='x',pady=8)
        tools = tk.Frame(content,bg=BG)
        tools.pack(side='bottom',fill='x',padx=12,pady=8)
        tk.Label(tools,text='Layer spacing',fg=DIM,bg=BG).pack(side='left')
        self.spacing = tk.Scale(tools,from_=0,to=100,orient='horizontal',showvalue=False,
                                bg=BG,troughcolor='#193d50',highlightthickness=0,bd=0,
                                sliderlength=14,length=120)
        self.spacing.set(70)
        self.spacing.pack(side='left',padx=8)
        ttk.Button(tools,text='Reset view',command=self.reset).pack(side='right')
        self.canvas = tk.Canvas(content,bg=BG,highlightthickness=0,cursor='hand2')
        self.canvas.pack(fill='both',expand=True)
        self.spacing.configure(command=self.redraw)
        self.canvas.bind('<Map>',self.redraw)
        self.canvas.bind('<Configure>',self.redraw)
        self.canvas.bind('<ButtonPress-1>',self.press)
        self.canvas.bind('<B1-Motion>',self.move)
        self.canvas.bind('<ButtonRelease-1>',self.release)

    def select(self,index):
        self.active = index
        layer = self.data[index]
        self.title.configure(text=layer.name.upper())
        self.value.configure(text=layer.value)
        self.detail.configure(text=layer.detail)
        self.report.configure(text='View '+layer.report.lower()+'  →')
        for i,(button,item) in enumerate(zip(self.buttons,self.data)):
            button.configure(text=f'0{i+1}    {item.name}   {item.value}',
                             bg='#382b20' if i==index else '#102738',
                             fg=GOLD if i==index else CYAN)
        self.redraw()

    def reset(self):
        self.angle,self.tilt = -.99,.45
        self.spacing.set(70)
        self.select(0)

    def redraw(self,*_):
        if self.data is None or not self.canvas.winfo_ismapped():
            return
        self.view = Projection(self.canvas.winfo_width(), self.canvas.winfo_height(),
                               self.tilt,.15+.004*self.spacing.get())
        draw(self.canvas,self.view,self.data,self.active,self.angle)

    def press(self,event):
        self.drag = event.x,event.y,self.angle,self.tilt

    def move(self,event):
        if self.drag:
            x,y,angle,tilt = self.drag
            self.angle = angle+(event.x-x)*.009
            self.tilt = max(.23,min(.79,tilt+(event.y-y)*.004))
            if not self.queued:
                self.queued = True
                self.canvas.after(16,self.draw_motion)

    def draw_motion(self):
        self.queued = False
        self.redraw()

    def release(self,event):
        if self.drag and self.view and hypot(event.x-self.drag[0],event.y-self.drag[1])<5:
            index = self.view.pick(event.x,event.y)
            if index is not None:
                self.select(index)
        self.drag = None
