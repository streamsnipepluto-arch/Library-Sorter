"""Offline metadata search. All catalog and directory reads run off the Tk thread."""
from datetime import datetime
from pathlib import Path
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import archive_index as index
import duplicates
import volumes


def stamp(ts):
    if ts is None or ts<=0: return 'Unknown'
    try: return datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M')
    except (ValueError,OSError,OverflowError): return 'Unknown'


class Browser:
    def __init__(self,parent,directory,fs,host=None,operations=None):
        self.operations=operations
        self.directory=directory
        self.fs=fs
        self.tasks=queue.Queue()
        self.busy=False
        self.count=0
        self.page=0
        self.rows=[]
        self.ids=[None]
        self.mounts={}
        self.roots=[]
        box=self.box=host if host is not None else tk.Toplevel(parent)
        if host is None:
            box.title('Library Sorter  /  Drives & archives')
            box.geometry(f'{min(1140,parent.winfo_screenwidth()-48)}x{min(760,parent.winfo_screenheight()-80)}')
            box.transient(parent)
        def band():
            frame=ttk.Frame(box)
            frame.pack(fill='x',padx=14,pady=5)
            return frame
        def btn(frame,title,fn):
            button=ttk.Button(frame,text=title,command=lambda:None if self.busy else fn())
            button.pack(side='left',padx=(0,6))
            return button
        def combo(frame,values,width):
            widget=ttk.Combobox(frame,state='readonly',width=width,values=values)
            widget.current(0)
            widget.pack(side='left',padx=(0,6))
            return widget
        def entry(frame,title,width):
            ttk.Label(frame,text=title).pack(side='left',padx=(0,4))
            widget=ttk.Entry(frame,width=width)
            widget.pack(side='left',padx=(0,8))
            widget.bind('<Return>',lambda e:self.find())
            return widget
        f=band()
        if host is None: ttk.Label(f,text='Drives & archives',font=('Segoe UI',17,'bold')).pack(side='left',padx=(0,16))
        btn(f,'Index folder…',self.add)
        btn(f,'Refresh drives',self.refresh)
        btn(f,'Name drive…',self.rename)
        self.stop=ttk.Button(f,text='Cancel indexing',state='disabled',command=lambda:self.cancel.set())
        self.stop.pack(side='right')
        f=band()
        self.saved=combo(f,['No saved archive folders'],65)
        btn(f,'Reindex selected folder',self.reindex)
        f=band()
        self.q=entry(f,'Name, path or batch',32)
        btn(f,'Search',self.find)
        btn(f,'Clear filters',self.clear)
        self.more=btn(f,'More filters',self.toggle_filters)
        f=band()
        self.drive=combo(f,['All drives'],30)
        self.status=combo(f,['All','Online','Offline','Missing','History'],10)
        self.order=combo(f,list(index.SORTS),14)
        self.advanced=f=band()
        self.ext=entry(f,'Extensions',14)
        self.minimum=entry(f,'Min MiB',9)
        self.dates=f=band()
        self.after=entry(f,'Modified from',12)
        self.before=entry(f,'through',12)
        ttk.Label(f,text='YYYY-MM-DD   ·   Separate extensions with commas').pack(side='left')
        self.note=tk.StringVar(value='Loading local index…')
        self.note_bar=band()
        self.expanded=False
        self.advanced.pack_forget()
        self.dates.pack_forget()
        ttk.Label(self.note_bar,textvariable=self.note,foreground='#c1c1c1',wraplength=880).pack(side='left')
        self.detail=tk.StringVar()
        footer=ttk.Frame(box)
        footer.pack(side='bottom',fill='x',padx=14,pady=10)
        btn(footer,'Previous',lambda:self.find(self.page-1))
        btn(footer,'Next',lambda:self.find(self.page+1))
        btn(footer,'Copy path',self.copy)
        btn(footer,'Show in folder',self.reveal)
        ttk.Label(box,textvariable=self.detail,wraplength=870,justify='left').pack(side='bottom',anchor='w',padx=14)
        self.footer=footer
        self.empty=ttk.Label(box,wraplength=680,justify='left')
        self.body=body=ttk.Frame(box)
        body.pack(expand=True,fill='both',padx=14,pady=6)
        self.tree=t=ttk.Treeview(body,show='headings',selectmode='browse',
                                 columns=('name','drive','state','size','modified','origin'))
        for col,title,width in zip(t['columns'],('File','Volume','Status','Size','Modified','Source'),
                                  (300,140,90,115,155,95)):
            t.heading(col,text=title,anchor='w')
            t.column(col,width=width,stretch=col=='name',minwidth=65)
        t.tag_configure('Offline',foreground='#ffffff')
        t.tag_configure('Missing',foreground='#b5b5b5')
        for axis in ('x','y'):
            bar=ttk.Scrollbar(body,orient='horizontal' if axis=='x' else 'vertical',command=getattr(t,axis+'view'))
            t.configure(**{axis+'scrollcommand':bar.set})
            bar.grid(row=int(axis=='x'),column=int(axis=='y'),sticky='ew' if axis=='x' else 'ns')
        t.grid(row=0,column=0,sticky='nsew')
        body.columnconfigure(0,weight=1)
        body.rowconfigure(0,weight=1)
        t.bind('<<TreeviewSelect>>',self.select)
        if host is None:
            box.protocol('WM_DELETE_WINDOW',self.close)
            box.bind('<Escape>',lambda _:self.close())
            box.grab_set()
        self.refresh()
        box.after(100,self.poll)

    def close(self):
        if self.busy:
            self.cancel.set()
            self.note.set('Waiting for the current operation to stop…')
        else: self.box.destroy()

    def run(self,fn,done,cancellable=False):
        self.busy=True
        self.cancel=threading.Event()
        if cancellable and self.operations:
            self.operations.start('archive','Archive indexing',cancel=self.cancel.set)
        if cancellable: self.stop.configure(state='normal')
        def work():
            try: self.tasks.put((done,fn()))
            except duplicates.Cancelled: self.tasks.put((None,'Cancelled. Previous folder index retained.'))
            except Exception as ex: self.tasks.put((None,str(ex)))
        threading.Thread(target=work).start()

    def poll(self):
        while not self.tasks.empty():
            done,result=self.tasks.get()
            if done=='progress':
                if self.operations: self.operations.progress("archive",result)
                self.note.set(result)
                continue
            if self.operations:
                self.operations.finish('archive','Finished' if done else 'Cancelled' if self.cancel.is_set() else 'Failed',
                                       '' if done else result)
            self.busy=False
            self.stop.configure(state='disabled')
            if done: done(result)
            else: self.note.set(result)
        self.box.after(100,self.poll)

    def refresh(self):
        if self.busy: return
        self.note.set('Checking drive identities and receipts…')
        self.run(lambda:index.inventory(self.directory),self.loaded)

    def label(self,uid):
        d=self.drives.get(uid)
        name=(d['label']+' · ') if d and d['label'] else ''
        return f"{name}{self.mounts.get(uid) or (d['mount'] if d else '?')} [{uid[-8:]}]"

    def rename(self):
        uid=self.ids[self.drive.current()]
        if not uid:
            return messagebox.showinfo('Name drive','Select a drive in the All drives filter first.',parent=self.box)
        value=simpledialog.askstring('Name drive','Local nickname for '+self.label(uid)+' (blank to clear)',
                                     initialvalue=self.drives[uid]['label'] or '',parent=self.box.winfo_toplevel())
        if value is None: return
        try: index.nickname(self.directory,uid,value)
        except ValueError as ex: return messagebox.showwarning('Name drive',str(ex),parent=self.box)
        self.refresh()

    def loaded(self,result):
        old=self.ids[self.drive.current()]
        self.drives,self.mounts,self.roots=result
        self.ids=[None,*self.drives]
        self.drive.configure(values=['All drives']+[self.label(u)+(' online' if u in self.mounts else ' offline') for u in self.drives])
        self.drive.current(self.ids.index(old) if old in self.ids else 0)
        self.saved.configure(values=[self.label(r['uid'])+' '+r['rel'] for r in self.roots] or ['No saved archive folders'])
        self.saved.current(0)
        self.find()

    def toggle_filters(self):
        self.expanded=not self.expanded
        for frame in (self.advanced,self.dates):
            if self.expanded:
                frame.pack(before=self.note_bar,fill='x',padx=14,pady=5)
            else:
                frame.pack_forget()
        self.filter_label()

    def filter_label(self):
        active=any(w.get().strip() for w in (self.ext,self.minimum,self.after,self.before))
        self.more.configure(text='Hide filters' if self.expanded else
                            'More filters • active' if active else 'More filters')

    def clear(self):
        for widget in (self.q,self.ext,self.minimum,self.after,self.before): widget.delete(0,'end')
        for widget in (self.drive,self.status,self.order): widget.current(0)
        self.find()

    def find(self,page=0):
        if self.busy or page<0 or (page and page*100>=self.count): return
        self.filter_label()
        args=(self.q.get(),self.ext.get(),self.ids[self.drive.current()],self.status.get(),
              self.minimum.get(),self.after.get(),self.before.get(),self.order.get(),page)
        self.note.set('Searching local metadata…')
        self.run(lambda:index.search(self.directory,self.mounts,*args),lambda result:self.show(page,result))

    def show(self,page,result):
        self.page=page
        self.count,self.rows=result
        self.tree.delete(*self.tree.get_children())
        for i,r in enumerate(self.rows):
            uid=r['uid']
            state='Missing' if r['missing'] else 'Online' if uid in self.mounts else 'Offline'
            self.tree.insert('','end',iid=str(i),tags=(state,),values=(
                Path(r['rel']).name,self.label(uid),state,duplicates.size_text(r['bytes']),
                stamp(r['modified']),r['origin']))
        self.note.set(f'{self.count:,} matches   ·   Page {page+1} of {max(1,(self.count+99)//100)}   ·   Online indicates drive presence. History includes missing paths.')
        if self.rows:
            self.empty.pack_forget()
            self.footer.pack(side='bottom',fill='x',padx=14,pady=10)
            self.body.pack(expand=True,fill='both',padx=14,pady=6)
            self.detail.set('Choose a file to see its path, volume identity and recorded date.')
        else:
            self.footer.pack_forget()
            self.body.pack_forget()
            self.detail.set('')
            self.empty.configure(text='No matches. Clear filters or try a shorter search.' if self.roots or self.q.get() else
                                 'Choose Index folder to save a searchable list of files. You can find them later even when the drive is disconnected.')
            self.empty.pack(anchor='w',padx=14,pady=14)

    def selected(self):
        sel=self.tree.selection()
        if sel: return self.rows[int(sel[0])]
        return None

    def path(self,r):
        uid=r['uid']
        drive=self.drives.get(uid)
        return str(self.mounts.get(uid,Path(drive['mount']) if drive else Path('.'))/r['rel'])

    def select(self,*_):
        r=self.selected()
        if r is None: return
        d=self.drives.get(r['uid'])
        self.detail.set(f"{self.label(r['uid'])}   ·   {self.path(r)}\n{r['uid']}   ·   Drive last seen {stamp(d['seen'] if d else None)}\nRecorded {stamp(r['seen'])}   {r['batch']}")

    def copy(self):
        row=self.selected()
        if row is not None:
            self.box.clipboard_clear()
            self.box.clipboard_append(self.path(row))

    def reveal(self):
        row=self.selected()
        if row is None: return
        try:
            path=index.locate(row,self.fs)
            os.startfile(str(path.parent))
        except (ValueError,OSError) as ex:
            messagebox.showwarning('Cannot verify file',str(ex),parent=self.box)

    def add(self):
        folder=filedialog.askdirectory(parent=self.box,title='Index all file types in this archive',mustexist=True)
        if folder: self.scan(Path(folder))

    def reindex(self):
        if not self.roots: return
        r=self.roots[self.saved.current()]
        try: path=volumes.resolve(r['uid'],r['rel'],volumes.online())
        except ValueError as ex: return messagebox.showwarning('Drive unavailable',str(ex),parent=self.box)
        self.scan(path,(r['uid'],r['rel']))

    def scan(self,path,expected=None):
        if not messagebox.askyesno('Save archive metadata?',f'{path}\n\nIndex all regular file types, including project files, independently of weekly folder settings? Names, paths, dates and sizes stay in the local database after disconnection. No files will be moved.',parent=self.box): return
        self.note.set('Indexing archive…')
        def finished(result):
            messagebox.showinfo('Archive updated',f'{result[0]:,} files indexed. {result[1]:,} protected or excluded entries skipped.',parent=self.box)
            self.refresh()
        self.run(lambda:index.index_folder(self.directory,path,self.fs,
            lambda msg:self.tasks.put(('progress',msg)),self.cancel,expected),finished,True)
