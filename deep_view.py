"""Read-only inspection and anonymous report preview."""
from datetime import datetime
from queue import Queue,Empty
import threading
import tkinter as tk
from tkinter import ttk,messagebox

import deep_storage as deep
import review_export
from duplicates import size_text,Cancelled


def when(stamp):
    return datetime.fromtimestamp(stamp).strftime('%Y-%m-%d %H:%M')


class View:
    def __init__(self,app,group=None):
        self.app=app
        self.directory=app.fs.logdir()
        self.cancel=threading.Event()
        self.running=False
        self.out=None
        self.stack=[]
        self.items=[]
        self.uid=None
        w=self.w=tk.Toplevel(app.w)
        w.title('Deep storage analysis')
        w.geometry(f'{min(1080,w.winfo_screenwidth()-45)}x{min(705,w.winfo_screenheight()-80)}')
        w.transient(app.w)
        w.grab_set()
        w.protocol('WM_DELETE_WINDOW',self.close)
        w.bind('<Escape>',lambda _:self.close())
        def band(side='top'):
            frame=ttk.Frame(w)
            frame.pack(side=side,fill='x',padx=14,pady=5)
            return frame
        bar=band()
        self.drive=ttk.Combobox(bar,state='disabled',width=22)
        self.group=ttk.Combobox(bar,state='disabled',width=28,values=deep.GROUPS)
        self.group.current(deep.GROUPS.index(group) if group else 0)
        for combo in (self.drive,self.group):
            combo.pack(side='left',padx=(0,6))
            combo.bind('<<ComboboxSelected>>',self.choose)
        self.back=ttk.Button(bar,text='← Back',command=self.up,state='disabled')
        self.back.pack(side='left')
        self.export=ttk.Button(bar,text='Export analysis…',state='disabled',command=self.preview)
        self.export.pack(side='right')
        self.status=ttk.Label(band(),text='Preparing analysis…',wraplength=890)
        self.status.pack(anchor='w')
        self.hint=ttk.Label(band(),wraplength=890)
        self.hint.pack(anchor='w')
        footer=band('bottom')
        self.finish=ttk.Button(footer,text='Cancel',command=self.close)
        self.finish.pack(side='right')
        self.background=ttk.Button(footer,text='Background',command=lambda:app.operations.hide_review(self))
        self.background.pack(side='right',padx=5)
        self.compare=ttk.Button(footer,text='Find copies…',state='disabled',command=self.compare_folder)
        self.compare.pack(side='right')
        self.copy=ttk.Button(footer,text='Copy saved path',state='disabled',command=self.copy_path)
        self.copy.pack(side='right',padx=8)
        self.detail=tk.StringVar()
        ttk.Entry(footer,state='readonly',textvariable=self.detail).pack(side='left',fill='x',expand=True)
        self.dupes=ttk.Label(band('bottom'),wraplength=900)
        self.dupes.pack(anchor='w')
        area=ttk.Frame(w)
        area.pack(fill='both',expand=True,padx=14)
        columns=('ID','Drive','Name','Logical size','Files','Category')
        self.table=ttk.Treeview(area,columns=columns,selectmode='browse',show='headings')
        for key,width in zip(columns,(70,75,290,115,86,195)):
            self.table.heading(key,text=key,anchor='w')
            self.table.column(key,width=width,stretch=key in ('Name','Category'))
        app.scroll_grid(area,self.table)
        self.table.bind('<<TreeviewSelect>>',self.select)
        self.table.bind('<Double-1>',self.open)
        self.table.bind('<Return>',self.open)
        self.load()

    def close(self):
        self.cancel.set()
        if self.running:
            self.app.operations.jobs['analysis'].stopping=True
            self.app.operations.render()
            self.status.configure(text='Stopping analysis…')
            return
        self.w.destroy()

    def load(self):
        self.running=True
        self.app.operations.start('analysis','Deep storage',cancel=self.close)
        q=Queue()
        def run():
            try: q.put(deep.analyze(self.directory,self.cancel,q.put))
            except Exception as ex: q.put(ex)
        def poll():
            message=None
            while True:
                try: result=q.get_nowait()
                except Empty:
                    if message: self.status.configure(text=message)
                    self.w.after(125,poll)
                    return
                if isinstance(result,str):
                    self.app.operations.progress("analysis",result)
                    message=result
                    continue
                self.running=False
                self.background.pack_forget()
                self.app.operations.finish('analysis','Cancelled' if isinstance(result,Cancelled) else
                                           'Failed' if isinstance(result,Exception) else 'Finished',
                                           result if isinstance(result,Exception) else 'Storage review ready')
                self.finish.configure(text='Close')
                if isinstance(result,Exception):
                    self.status.configure(text='Analysis cancelled.' if isinstance(result,Cancelled) else str(result))
                    return
                self.ready(result)
                return
        threading.Thread(target=run,daemon=True).start()
        self.w.after(125,poll)

    def ready(self,out):
        self.out=out
        self.drive.configure(values=['All saved drives']+[v['label'] for v in out.drives.values()],state='readonly')
        self.drive.current(0)
        self.group.configure(state='readonly')
        self.export.configure(state='normal')
        d=out.duplicate
        note=(f"Last Duplicates scan · {when(d['measured'])} · {d['groups']:,} groups · {size_text(d['extra_bytes'])} extra across scanned sources, including possible backups."
              if d else 'No complete duplicate report. Use Duplicates to compare selected sources.')
        self.dupes.configure(text='  /  '.join([note,*out.notes]))
        self.choose()

    def choose(self,*_):
        self.uid=([None]+list(self.out.drives))[self.drive.current()]
        self.stack=[]
        self.render()

    def render(self):
        self.table.delete(*self.table.get_children())
        self.detail.set('')
        self.copy.configure(state='disabled')
        self.compare.configure(state='disabled')
        self.back.configure(state='normal' if self.stack else 'disabled')
        group=self.group.get()
        if self.stack:
            parent,self.items=self.stack[-1]
            self.status.configure(text=f'{parent.name} · up to 100 largest immediate entries')
            self.hint.configure(text='Double-click a folder to go deeper. Back returns to the previous list.')
        else:
            self.items=self.out.rows(group,self.uid)
            keys=[self.uid] if self.uid else self.out.drives
            total=sum(self.out.counts[k,group] for k in keys)
            dates=[self.out.drives[k]['measured'] for k in keys]
            stamp=when(min(dates)) if min(dates)==max(dates) else f'{when(min(dates))} to {when(max(dates))}'
            self.status.configure(text=f'{len(self.items)} of {total:,} entries · Saved {stamp} · Sizes overlap across views')
            self.hint.configure(text='App comparison unavailable. Check App cleanup for scan warnings.' if group==deep.LEFT and self.out.notes else deep.HINTS[group])
        for i,a in enumerate(self.items):
            d=self.out.drives[a.uid]
            label=d['label'].split(' · ')[0]+('' if d['online'] else ' off')
            name=('›  ' if a.kind=='Directory' else '')+a.name
            self.table.insert('','end',iid=str(i),values=(self.out.code(a),label,name,
                size_text(a.size),f'{a.files:,}' if a.kind=='Directory' else '—',
                a.category+(' · project' if a.project else '')))

    def selected(self):
        ids=self.table.selection()
        if ids and int(ids[0])<len(self.items): return self.items[int(ids[0])]

    def select(self,*_):
        a=self.selected()
        self.copy.configure(state='normal' if a else 'disabled')
        self.compare.configure(state='normal' if a and a.kind=='Directory' and a.size and self.out.drives[a.uid]['online'] else 'disabled')
        self.detail.set(str(self.out.drives[a.uid]['mount'])+a.path if a else '')

    def compare_folder(self):
        import duplicate_view
        item=self.selected()
        if item and item.kind=='Directory':
            duplicate_view.View(self.app,item,self.w)

    def copy_path(self):
        if self.selected():
            self.w.clipboard_clear()
            self.w.clipboard_append(self.detail.get())

    def open(self,event):
        a=self.selected()
        if not a or a.kind!='Directory': return
        try: rows=deep.children(self.directory,a,self.out.drives[a.uid]['measured'])
        except (ValueError,OSError,deep.sqlite3.Error) as ex:
            return messagebox.showerror('Cannot inspect snapshot',str(ex),parent=self.w)
        self.stack.append((a,rows))
        self.render()

    def up(self):
        if self.stack:
            self.stack.pop()
            self.render()

    def preview(self):
        review_export.preview(self,deep_text=deep.share(self.out,self.uid))
