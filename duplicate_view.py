"""Whole-PC results never expose delete, move or transfer-selection controls."""
from datetime import datetime
from queue import Queue,Empty
import threading
import tkinter as tk
from tkinter import ttk,messagebox
import sqlite3

from duplicates import Cancelled,size_text
import universal_duplicates as ud
import review_export
from operations import ScanControl


class View:
    def __init__(self,app,focus=None,parent=None):
        self.directory=app.fs.logdir()
        self.manager=app.operations
        self.fs=app.fs
        self.focus=focus
        self.running=False
        self.rows=[]
        self.current=None
        self.offset=0
        self.data=None
        self.parent=parent
        w=self.w=tk.Toplevel(parent or app.w)
        w.title('Universal duplicate review')
        w.transient(parent or app.w)
        w.geometry(f'{min(1080,w.winfo_screenwidth()-40)}x{min(730,w.winfo_screenheight()-80)}')
        w.grab_set()
        w.protocol('WM_DELETE_WINDOW',self.close)
        def band(side='top'):
            frame=ttk.Frame(w)
            frame.pack(fill='x',side=side,padx=12,pady=5)
            return frame
        intro=('Compare this folder against same-size, same-count folders on indexed drives · '+focus.path if focus else
            'Compare connected Whole PC snapshots. Reads matching file sizes locally. Large scans may take hours. No files are removed.')
        ttk.Label(band(),text=intro,wraplength=860).pack(anchor='w')
        bar=band()
        self.mode=ttk.Combobox(bar,values=['Files + folders','Folders only','Files only'],width=16,state='readonly')
        self.mode.current(1 if focus else 0)
        self.minimum=ttk.Combobox(bar,values=['All nonempty','1 MiB or larger','100 MiB or larger','1 GiB or larger'],width=18,state='readonly')
        self.minimum.current(0)
        if not focus:
            self.mode.pack(side='left')
            self.minimum.pack(side='left',padx=6)
        self.fresh=tk.BooleanVar(value=bool(focus))
        self.check=ttk.Checkbutton(bar,text='Rehash all candidates',variable=self.fresh)
        self.check.pack(side='left')
        self.go=ttk.Button(bar,text='Compare folder' if focus else 'Start scan',command=self.start)
        self.go.pack(side='left',padx=6)
        self.stop=ttk.Button(bar,text='Cancel',state='disabled',command=self.cancel)
        self.stop.pack(side='left')
        self.export=ttk.Button(bar,text='Export…',state='disabled',command=self.preview)
        self.export.pack(side='right')
        status_row=band()
        self.status=ttk.Label(status_row,text='Run Whole PC first. A completed scan replaces the last review. Cached results are provisional.',wraplength=890)
        self.status.pack(side='left')
        self.background=ttk.Button(status_row,text='Background',command=lambda:self.manager.hide_review(self))
        self.pause=ttk.Button(status_row,text='Pause',command=self.toggle)
        self.details=ttk.Label(band(),text='',wraplength=890)
        self.details.pack(anchor='w')
        tools=band()
        self.kind=ttk.Combobox(tools,values=['Folder matches','File matches'],width=18,state='readonly')
        self.kind.current(0)
        self.kind.pack(side='left')
        self.kind.bind('<<ComboboxSelected>>',lambda e:self.page(0))
        self.prev=ttk.Button(tools,text='← Previous',state='disabled',command=lambda:self.page(self.offset-50))
        self.prev.pack(side='left',padx=6)
        self.next=ttk.Button(tools,text='Next →',state='disabled',command=lambda:self.page(self.offset+50))
        self.next.pack(side='left')
        self.total=ttk.Label(tools)
        self.total.pack(side='left',padx=10)
        bottom=band('bottom')
        self.more=ttk.Button(bottom,text='More paths',state='disabled',command=self.more_paths)
        self.more.pack(side='right')
        ttk.Label(bottom,text='Shared image means identical bytes may serve different paths. Keep both variants.').pack(side='left')
        self.list=tk.Text(w,height=6,wrap='char',state='disabled',font=('Consolas',-13))
        self.list.pack(side='bottom',fill='x',padx=12)
        area=ttk.Frame(w)
        area.pack(fill='both',expand=True,padx=12,pady=4)
        self.table=ttk.Treeview(area,columns=('ID','Each','Copies','Drives','Files each','Extra','Evidence','Caution'),show='headings',selectmode='browse')
        for col,width in zip(self.table['columns'],(60,105,70,70,78,110,120,175)):
            self.table.heading(col,text=col,anchor='w')
            self.table.column(col,width=width,stretch=col in ('Evidence','Caution'))
        app.scroll_grid(area,self.table)
        self.table.bind('<<TreeviewSelect>>',self.select)
        if not focus:
            try:
                saved=ud.summary(self.directory)
                if saved: self.show(saved)
            except (sqlite3.Error,ValueError): self.status.configure(text='Previous review unavailable. Start a new scan.')

    def close(self):
        if self.running:
            self.manager.hide_review(self)
            return
        self.w.destroy()
        if self.parent: self.parent.grab_set()

    def toggle(self):
        if self.running and not self.event.stop.is_set():
            self.event.toggle()
            paused=not self.event.go.is_set()
            self.pause.configure(text='Resume' if paused else 'Pause')
            self.status.configure(text='Pausing at next checkpoint…' if paused else 'Resuming…')
            self.manager.render()

    def cancel(self):
        if self.running:
            self.event.set()
            self.manager.jobs['analysis'].stopping=True
            self.manager.render()
            self.pause.configure(state='disabled')
            self.status.configure(text='Stopping scan…')

    def start(self):
        if self.running: return
        self.event=ScanControl()
        self.manager.start('analysis','Folder comparison' if self.focus else 'Whole PC duplicates',
                           cancel=self.cancel,pause=self.toggle,control=self.event)
        self.background.pack(side='right')
        self.pause.configure(text='Pause',state='normal')
        self.pause.pack(side='right',padx=6)
        self.status.configure(wraplength=640)
        self.running=True
        self.status.configure(text='Preparing indexed candidates…')
        self.details.configure(text='Any groups below are from the previous completed scan.')
        self.go.configure(state='disabled')
        self.stop.configure(state='normal')
        self.export.configure(state='disabled')
        self.check.configure(state='disabled')
        for combo in (self.minimum,self.mode): combo.configure(state='disabled')
        options=dict(mode=['Both','Directory','File'][self.mode.current()],
            minimum=[0,1<<20,100<<20,1<<30][self.minimum.current()],fresh=self.fresh.get(),focus=self.focus)
        q=Queue()
        def worker():
            try: q.put(ud.scan(self.directory,self.fs,q.put,self.event,**options))
            except Exception as ex: q.put(ex)
        def poll():
            if self.event.waiting.is_set() and not self.event.stop.is_set():
                self.status.configure(text='Paused · Resume to continue this scan.')
            while True:
                try: value=q.get_nowait()
                except Empty:
                    self.w.after(120,poll)
                    return
                if isinstance(value,str):
                    self.manager.progress('analysis',value)
                    if self.event.go.is_set() and not self.event.stop.is_set():
                        self.status.configure(text=value)
                    continue
                self.running=False
                self.background.pack_forget()
                self.pause.pack_forget()
                self.status.configure(wraplength=890)
                if isinstance(value,Exception):
                    self.manager.finish('analysis','Cancelled' if isinstance(value,Cancelled) else 'Failed',value)
                else:
                    counts=value['counts']
                    self.manager.finish('analysis','Finished',
                        f"{counts.get('hashed',0):,} hashed · {size_text(counts.get('read',0))} read · {counts.get('cached',0):,} cached")
                self.go.configure(state='normal')
                self.stop.configure(state='disabled')
                self.check.configure(state='normal')
                for combo in (self.minimum,self.mode): combo.configure(state='readonly')
                if isinstance(value,Exception):
                    self.status.configure(text='Cancelled. Previous review retained.' if isinstance(value,Cancelled) else f'Scan stopped · {value}')
                    if self.data: self.export.configure(state='normal')
                else: self.show(value)
                return
        threading.Thread(target=worker,daemon=True).start()
        self.w.after(120,poll)

    def show(self,data):
        self.data=data
        self.export.configure(state='normal')
        c=data['counts']
        when=datetime.fromtimestamp(data['measured']).strftime('%Y-%m-%d %H:%M')
        self.status.configure(text=f"{when} · {data['mode']} · minimum {size_text(data['minimum'])} · "
            f"{data['indexed_files']:,} indexed files online · {c.get('candidates',0):,} candidates · "
            f"{c.get('hashed',0):,} hashed · {c.get('cached',0):,} reused · {data['offline']} offline drives")
        note=(f"File excess {size_text(data['extra'])} including protected and cached matches · "
            f"Snapshot unflagged excess before cleanup checks {size_text(data['verified'])}. " if data['mode']!='Selected folder' and data['mode']!='Directory'
            else 'Folder sizes overlap. ')
        if data['mode']=='Selected folder' and not data['groups']:
            note=('No other indexed folder has the same size and file count. ' if not c.get('candidates') else
                  'No complete match among readable candidates. ')
        self.details.configure(text=note+f"{sum(data['skipped'].values()):,} skipped candidates · {data['index_notes']:,} index notes. "
             'See Export for skip reasons. No space is guaranteed.')
        self.kind.current(0 if data['groups'].get('Directory') or data['mode'] in ('Directory','Selected folder') else 1)
        self.page(0)

    def page(self,offset):
        if not self.data: return
        self.offset=offset
        kind='File' if self.kind.current() else 'Directory'
        n=self.data['groups'].get(kind,0)
        self.table.delete(*self.table.get_children())
        self.rows=ud.groups(self.directory,kind,offset)
        for i,r in enumerate(self.rows):
            self.table.insert('','end',iid=str(i),values=(r['id'],size_text(r['size']),r['copies'],r['drives'],
                r['files'],size_text(r['extra']),'Cached' if r['cached'] else 'SHA-256',r['guard'] or '—'))
        self.prev.configure(state='normal' if offset else 'disabled')
        self.next.configure(state='normal' if n>offset+50 else 'disabled')
        self.total.configure(text=f'{n:,} groups · page {offset//50+1}' if n else 'No matching groups in this view')
        self.select()

    def select(self,*_):
        ids=self.table.selection()
        self.current=self.rows[int(ids[0])] if ids and int(ids[0])<len(self.rows) else None
        self.position=0
        self.more_paths()

    def more_paths(self):
        r=self.current
        paths=ud.paths(self.directory,r,self.position) if r else []
        self.list.configure(state='normal')
        self.list.delete('1.0','end')
        self.list.insert('1.0','\n'.join(paths) if r else 'Select a group to see its paths.')
        self.list.configure(state='disabled')
        self.position=self.position+100 if r and self.position+100<r['copies'] else 0
        self.more.configure(state='normal' if r and r['copies']>100 else 'disabled')

    def preview(self):
        review_export.preview(self,duplicate_text=ud.share(self.directory))
