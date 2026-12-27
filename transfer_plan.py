"""Read-only route inspection and an explicit handoff to verified folder transfers."""
from dataclasses import dataclass, replace
from math import sin, cos, tau
from pathlib import Path
import queue
import shutil
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import dependency_map
import drive_transfer as dt
import volumes
from duplicates import size_text
from hologram import BG, CYAN, GOLD, DIM


@dataclass(frozen=True)
class Endpoint:
    path: Path
    uid: str
    identity: tuple


def endpoint(path,fs,expected=None):
    uid,_ = volumes.key(path)
    if expected is not None and uid!=expected:
        raise ValueError('Drive changed since the scan. Refresh Storage and select again.')
    identity = fs.folder_id(path)
    if volumes.key(path)[0]!=uid:
        raise ValueError('Drive changed during selection.')
    return Endpoint(path,uid,identity)


def validate(sources,dest):
    if not sources:
        raise ValueError('Add at least one complete folder.')
    names = set()
    for i,source in enumerate(sources):
        if source.uid!=sources[0].uid:
            raise ValueError('Use one source volume per plan.')
        if dest and source.uid==dest.uid:
            raise ValueError('Choose a different destination volume.')
        for other in sources[:i]:
            if source.path.is_relative_to(other.path) or other.path.is_relative_to(source.path):
                raise ValueError('Overlapping folders. Select each tree once.')
        name = source.path.name.casefold()
        if name in names:
            raise ValueError('Two folders would have the same destination name.')
        names.add(name)


@dataclass(frozen=True)
class Route:
    items: tuple
    source: object
    dest: object
    size: int
    force_copy: bool = False
    nodes: tuple = ()

    @property
    def allowed(self):
        return self.dest.free>=self.size+dt.RESERVE

    @property
    def copy_only(self):
        return self.force_copy or any(p.copy_only for p in self.items)

    def remaining(self,move):
        # Logical sizes only. Sparse files and allocation units can change actual usage.
        return (min(self.source.total,self.source.free+(self.size if move else 0)),
                self.dest.free-self.size)


def inspect(sources,dest,fs,directory):
    validate(sources,dest)
    if dest is None:
        raise ValueError('Choose a destination parent folder.')
    points = (*sources,dest)
    for point in points:
        if endpoint(point.path,fs,point.uid)!=point:
            raise ValueError('A selected folder was replaced. Select it again.')
    plans = []
    total = 0
    for source in sources:
        if directory.is_relative_to(source.path):
            raise ValueError('Cannot transfer the active receipt database.')
        item = dt.plan(source.path,dest.path,fs)
        if (item.source_uid,item.target_uid,item.dirs['.'],item.parent_id)!=(
                source.uid,dest.uid,source.identity,dest.identity):
            raise ValueError('Folder or volume changed during inspection.')
        plans.append(item)
        total += item.size
    src,dst = shutil.disk_usage(sources[0].path),shutil.disk_usage(dest.path)
    if min(src.total,dst.total)<=0:
        raise ValueError('Cannot measure volume capacity.')
    if any(endpoint(p.path,fs,p.uid)!=p for p in points):
        raise ValueError('Route changed during measurement. Preview again.')
    nodes=tuple(node for plan in plans for node in dependency_map.inspect(plan.source,plan.files,fs))
    return Route(tuple(plans),src,dst,total,nodes=nodes)


def execute(route,move,directory,fs,progress):
    if not route.allowed or (move and route.copy_only):
        raise ValueError('This action is unavailable for the reviewed plan.')
    meter=getattr(progress,'meter',None)
    if meter:
        meter.route(route.items,move)
    # Rebuild every manifest before committing even the first folder.
    for item in route.items:
        if dt.plan(item.source,item.target.parent,fs)!=item:
            raise ValueError('A folder changed after preview. Review the route again.')
    parent = route.items[0].target.parent
    dt.check_space(parent,route.size)
    count = len(route.items)
    for i,item in enumerate(route.items):
        prefix = f'Folder {i+1}/{count} · {item.source.name} · '
        try:
            progress(prefix+'Starting')
            def report(msg):
                progress(prefix+msg)
            if meter:
                meter.index=i
                report.meter=meter
            dt.execute(item,move,directory,fs,report,require_complete=True)
        except Exception as exc:
            raise ValueError(f'{i}/{count} completed. Stopped at {item.source}. '
                             f'Later folders were not started. Check Recovery. {exc}') from exc
    return f'Verified {count} folders · {size_text(route.size)}. See Recovery for individual receipts.'


def draw(c,width,route,move):
    c.delete('all')
    w = max(640,width)
    def text(x,y,msg,color=DIM,size=12):
        c.create_text(x,y,text=msg,fill=color,font=('Segoe UI',-size,'bold'),anchor='center')
    def core(x,caption,usage,after,color):
        for y in [78,71,64,57]:
            c.create_oval(x-66,y-19,x+66,y+19,fill='#102537',outline='#336078')
        c.create_oval(x-66,38,x+66,76,fill='#0a1624',outline=color)
        fraction = min(1,max(0,1-after/usage.total))
        if fraction:
            c.create_line(*[(x+57*cos(tau*fraction*i/90-1.57),57+14*sin(tau*fraction*i/90-1.57))
                            for i in range(91)],width=4,fill=color)
        text(x,17,caption,color)
        text(x,57,f'{fraction:.1%}',color,11)
        text(x,118,'Now   '+size_text(usage.free)+' free')
        result = size_text(after)+' free' if after>=0 else size_text(-after)+' short'
        text(x,140,'After   '+result,color,14)
    a,b = w*.21,w*.79
    left,right = route.remaining(move)
    first = route.items[0]
    core(a,'SOURCE   /   '+(first.source.drive or first.source_uid[-8:]),route.source,left,CYAN)
    core(b,'DESTINATION   /   '+(first.target.drive or first.target_uid[-8:]),route.dest,right,
         GOLD if route.allowed else '#ff8a87')
    c.create_line(a+80,68,b-80,68,width=2,fill=CYAN)
    for x in (w*.5-16,w*.5,w*.5+16):
        c.create_line(x-5,62,x,68,x-5,74,width=2,fill=CYAN)
    text(w/2,32,'MOVE' if move else 'COPY',GOLD)
    text(w/2,48,size_text(route.size),CYAN,14)
    text(w/2,94,'Estimated usage')
    text(w/2,119,'1 GiB reserve' if route.allowed else
         'Need '+size_text(route.size+dt.RESERVE-route.dest.free)+' more',GOLD)


class Planner:
    """One modal editor. The background inspector never invokes Tk or a transfer."""
    def __init__(self,parent,fs,submit,paths=(),uid=None,*,suggested=None,force_copy=False):
        self.suggested,self.force_copy = suggested,force_copy
        self.fs,self.submit = fs,submit
        self.sources = [endpoint(path,fs,uid) for path in paths]
        self.destination = self.route = None
        self.busy = self.move = False
        self.results = queue.Queue()
        box = self.box = tk.Toplevel(parent)
        box.transient(parent)
        box.title('Library Sorter   /   Transfer plan')
        box.geometry(f'{min(920,parent.winfo_screenwidth()-40)}x{min(740,parent.winfo_screenheight()-85)}')
        box.minsize(740,555)
        box.grab_set()
        box.bind('<Escape>',lambda _:box.destroy())
        def row():
            f = ttk.Frame(box)
            f.pack(fill='x',padx=14,pady=4)
            return f
        def button(f,title,fn,side='left',accent=False):
            b = ttk.Button(f,text=title,command=fn,style='Accent.TButton' if accent else 'TButton')
            b.pack(side=side,padx=3)
            return b
        f = row()
        self.edit = [button(f,'Add folder…',self.add),button(f,'Remove',self.remove),
                     button(f,'Destination…',self.choose)]
        self.edit.append(button(f,'Preview route',self.preview,'right',True))
        self.source_list = self.listbox(row(),3)
        self.target = ttk.Label(row(),text='Choose an existing parent on another drive.')
        self.target.pack(anchor='w')
        self.chart = tk.Canvas(box,bg=BG,height=158,highlightthickness=0)
        self.chart.pack(fill='x',padx=14)
        self.chart.bind('<Configure>',lambda _:self.paint())
        f = row()
        self.copy = button(f,'Copy',lambda:self.mode(False))
        self.moving = button(f,'Move',lambda:self.mode(True))
        self.summary = ttk.Label(f)
        self.summary.pack(side='left',padx=6)
        bottom = ttk.Frame(box)
        bottom.pack(side='bottom',fill='x',padx=14,pady=8)
        self.links=button(bottom,'Dependency map',lambda:dependency_map.Viewer(self.box,self.route.nodes))
        button(bottom,'Cancel',box.destroy,'right')
        self.start = button(bottom,'Copy and verify',self.approve,'right',True)
        self.status = ttk.Label(box,wraplength=690,justify='left')
        self.status.pack(side='bottom',fill='x',padx=16,pady=4)
        self.files = self.listbox(box,4,True)
        self.invalidate()

    @staticmethod
    def listbox(parent,height,expand=False):
        area = ttk.Frame(parent)
        area.pack(fill='both',expand=expand,padx=14 if expand else 0)
        listing = tk.Listbox(area,height=height,exportselection=False)
        for axis in ('x','y'):
            bar = ttk.Scrollbar(area,orient='horizontal' if axis=='x' else 'vertical',
                                command=getattr(listing,axis+'view'))
            bar.grid(row=int(axis=='x'),column=int(axis=='y'),sticky='ew' if axis=='x' else 'ns')
            listing.configure(**{axis+'scrollcommand':bar.set})
        area.columnconfigure(0,weight=1)
        area.rowconfigure(0,weight=1)
        listing.grid(row=0,column=0,sticky='nsew')
        return listing

    def invalidate(self):
        self.route = None
        self.move = False
        self.source_list.delete(0,'end')
        for point in self.sources:
            self.source_list.insert('end',str(point.path))
        self.files.delete(0,'end')
        self.summary.configure(text='Preview required')
        self.status.configure(text='Whole folders include files outside weekly selections. Review the inventory before approving.')
        for b in [self.start,self.copy,self.moving,self.links]:
            b.configure(state='disabled')
        self.start.configure(text='Copy and verify')
        self.paint()

    def paint(self):
        width = self.chart.winfo_width()
        if self.route:
            draw(self.chart,width,self.route,self.move)
        else:
            self.chart.delete('all')
            self.chart.create_text(width/2,78,text='Inspecting folders…' if self.busy else
                'Select folders and a destination, then preview the route.',fill=CYAN)

    def pick(self,source):
        expected = None if source else self.suggested
        options = {}
        if expected is not None:
            root = volumes.online().get(expected)
            if not root:
                messagebox.showerror('Drive unavailable','Refresh Storage and select again.',parent=self.box)
                return
            options['initialdir'] = str(root)
        path = filedialog.askdirectory(parent=self.box,mustexist=True,**options,
            title='Choose a complete source folder' if source else 'Choose the destination parent')
        if not path:
            return
        try:
            point = endpoint(Path(path),self.fs,expected)
            if source:
                validate([*self.sources,point],self.destination)
                self.sources.append(point)
            else:
                if self.sources:
                    validate(self.sources,point)
                self.destination = point
                self.target.configure(text='To   '+str(point.path))
            self.invalidate()
        except (ValueError,OSError) as ex:
            messagebox.showerror('Selection unavailable',str(ex),parent=self.box)

    def add(self):
        self.pick(True)

    def choose(self):
        self.pick(False)

    def remove(self):
        selection = self.source_list.curselection()
        if selection:
            self.sources.pop(selection[0])
            self.invalidate()

    def preview(self):
        if self.busy:
            return
        self.busy = True
        self.invalidate()
        for b in self.edit:
            b.configure(state='disabled')
        sources,dest,fs,results = tuple(self.sources),self.destination,self.fs,self.results
        def worker():
            try:
                results.put(inspect(sources,dest,fs,fs.logdir()))
            except Exception as ex:
                results.put(str(ex))
        threading.Thread(target=worker,daemon=True).start()
        self.box.after(80,self.poll)

    def poll(self):
        try:
            result = self.results.get_nowait()
        except queue.Empty:
            self.box.after(80,self.poll)
            return
        self.busy = False
        for b in self.edit:
            b.configure(state='normal')
        if not isinstance(result,Route):
            self.paint()
            self.status.configure(text=result)
            return
        if self.force_copy: result = replace(result,force_copy=True)
        self.route = result
        self.links.configure(state='normal' if result.nodes else 'disabled')
        if result.nodes:
            self.files.insert('end',dependency_map.summary(result.nodes))
        self.copy.configure(state='normal')
        self.moving.configure(state='disabled' if result.copy_only else 'normal')
        count = sum(len(p.files) for p in result.items)
        folders = sum(len(p.dirs) for p in result.items)
        self.summary.configure(text=f'{len(result.items)} selected · {folders:,} folders · {count:,} files · full folder inventory')
        for item in result.items:
            self.files.insert('end',f'{item.source}  →  {item.target}')
            batch = []
            for rel in item.dirs:
                if rel!='.':
                    batch.append('    Folder    '+rel)
                if len(batch)==500:
                    self.files.insert('end',*batch)
                    batch.clear()
            for rel,sig in item.files.items():
                batch.append(f'    {size_text(sig[2])}    {rel}')
                if len(batch)==500:
                    self.files.insert('end',*batch)
                    batch.clear()
            if batch:
                self.files.insert('end',*batch)
        self.mode(False)

    def mode(self,move):
        if not self.route or (move and self.route.copy_only):
            return
        self.move = move
        self.start.configure(text='Move and verify…' if move else 'Copy and verify',
                             state='normal' if self.route.allowed else 'disabled')
        note = ('Copy only. Project or companion files detected.' if self.route.copy_only else
                'Verified originals will be removed.' if move else 'Originals stay in place.')
        if not self.route.allowed:
            note = 'Insufficient destination space including the 1 GiB reserve. '+note
        self.status.configure(text=(dependency_map.summary(self.route.nodes)+'\n' if self.route.nodes else '')+note+' Includes items outside weekly selections. Estimates use file sizes. Close editors and back up first. '
                              'External links may break. Each folder has its own receipt.')
        self.paint()

    def approve(self):
        route,move = self.route,self.move
        if not route or not route.allowed or (move and route.copy_only):
            return
        if move and not messagebox.askyesno('Remove originals after verification?',
                f'Move {len(route.items)} complete folders to {route.items[0].target.parent}? '
                'Verified originals will be removed folder by folder. Undo requires intact destinations '
                'and space on the original drive. Confirm your independent backup.',
                parent=self.box,default='no'):
            return
        self.box.destroy()
        self.submit(route,move)
