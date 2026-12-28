"""Paged drive inventory with a separate manual review dialog."""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import sqlite3
import tkinter as tk
from tkinter import ttk

import constellation as graph
from duplicates import size_text
import manual_bin
import spatial
import storage
import universal_index as index
import volumes


class Inventory(graph.Explorer):
    def __init__(self,host,directory,app=None):
        self.app=app
        self.directory=directory
        self.bar=ttk.Frame(host)
        self.bar.pack(fill='x',pady=4)
        self.drive=ttk.Combobox(self.bar,state='readonly',width=24)
        self.drive.pack(side='left')
        self.drive.bind('<<ComboboxSelected>>',self.select)
        self.notes=ttk.Button(self.bar,text='Scan notes',command=self.toggle)
        self.notes.pack(side='left',padx=6)
        self.clean=ttk.Button(self.bar,text='Clean up files…',command=self.review,state='disabled')
        self.clean.pack(side='left')
        self.next=ttk.Button(self.bar,text='Next →',command=lambda:self.turn(1))
        self.next.pack(side='right')
        self.position=ttk.Label(self.bar)
        self.position.pack(side='right',padx=6)
        self.prev=ttk.Button(self.bar,text='← Previous',command=lambda:self.turn(-1))
        self.prev.pack(side='right')
        self.info=ttk.Label(host,wraplength=820)
        self.info.pack(anchor='w',pady=4)
        super().__init__(host)
        self.canvas.bind('<Leave>',lambda _:self.canvas.delete('preview'))
        self.records=[]
        self.reload()

    def reload(self):
        self.frame.pack_forget()
        self.clean.configure(state="disabled")
        self.notes.configure(state='disabled')
        self.prev.configure(state='disabled')
        self.next.configure(state='disabled')
        self.position.configure(text='')
        try:
            self.records=index.drives(self.directory)
            self.mounts=volumes.online()
        except (OSError,sqlite3.Error) as ex:
            self.info.configure(text=f'Index unavailable · {ex}')
            return
        labels=[f"{self.mounts.get(d['uid'],d['mount'])}  {d['uid'][-8:]}  "
                +('Online' if d['uid'] in self.mounts else 'Offline') for d in self.records]
        self.drive.configure(values=labels)
        if not labels:
            self.info.configure(text='Choose Scan all drives to save a local index of names, paths, sizes and dates. '
                                'Includes hidden folders and project files. No file contents are opened. '
                                'The first scan may take several minutes. You can stop it at any time.')
            return
        self.drive.current(next((i for i,d in enumerate(self.records)
                                 if d['uid']==getattr(self,'uid',None)),0))
        self.select()

    def select(self,*_):
        if not self.records: return
        d=self.data=self.records[self.drive.current()]
        self.uid=d['uid']
        self.mount=self.mounts.get(self.uid,Path(d['mount']))
        stamp=datetime.fromtimestamp(d['measured']).strftime('%Y-%m-%d %H:%M')
        self.info.configure(text=f"Saved {stamp}   /   {d['files']:,} files   /   {d['folders']:,} folders   /   "
                            f"{size_text(d['size'])} logical   /   {d['reused']:,} unchanged entries")
        self.relative=Path('.')
        self.stack=[]
        self.offset=0
        self.issues=False
        self.refresh()

    def toggle(self):
        self.issues=not self.issues
        if self.issues:
            self.saved_offset=self.offset
            self.offset=0
        else: self.offset=self.saved_offset
        self.refresh()

    def turn(self,direction):
        self.offset=max(0,self.offset+direction*index.PAGE)
        self.refresh()

    def review(self):
        if self.app and not self.app.busy and self.candidates:
            manual_bin.review(self.app,self.mount/self.relative,self.uid,self.candidates)

    def refresh(self,animate=False):
        self.candidates=[]
        self.clean.configure(state='disabled',text='Clean up files…')
        self.stop()
        self.hits=[]
        self.drag=self.camera=self.nav=None
        self.list.delete(0,'end')
        self.status.configure(text='')
        self.note.configure(text='')
        self.notes.configure(text='Back to folders' if self.issues else f"Scan notes ({self.data['issues']:,})",
                             state='normal' if self.data['issues'] else 'disabled')
        try:
            batch=index.page(self.directory,self.uid,self.relative,self.offset,self.issues)
        except sqlite3.Error as ex:
            self.frame.pack_forget()
            self.info.configure(text=f'Cannot read index · {ex}')
            return
        self.frame.pack(fill='both',expand=True)
        self.rows=batch[:index.PAGE]
        self.prev.configure(state='normal' if self.offset else 'disabled')
        self.next.configure(state='normal' if len(batch)>index.PAGE else 'disabled')
        self.position.configure(text=f'Page {1+self.offset//index.PAGE}')
        self.up.configure(state='normal' if self.stack or self.issues else 'disabled')
        here=self.mount/self.relative
        self.path.set(str(here))
        removed=set()
        if not self.issues and self.uid in self.mounts and manual_bin.personal(here):
            try:
                removed=manual_bin.in_bin(self.directory,self.uid,self.relative,self.rows)
                self.candidates=[r for r in self.rows if r['kind']=='File' and r['name'] not in removed]
            except (sqlite3.Error,OSError,ValueError):
                self.status.configure(text='Cannot check removal receipts.')
            if self.candidates: self.clean.configure(state='normal',text=f'Clean up files ({len(self.candidates)})…')
        self.removed=removed
        visible=[]
        for item in self.rows:
            path=self.mount/item['parent']/item['name']
            folder=item['kind']=='Directory'
            kind='Mixed' if folder else storage.category(path)
            if item['issue'] or (kind=='Documents' and path.suffix.lower() not in
                    ('.pdf','.doc','.docx','.txt','.xls','.xlsx','.ppt','.pptx','.rtf','.md')):
                kind='Other'
            visible.append(graph.Node(path,item['size'],kind,item if folder else None))
            prefix='! ' if item['issue'] else '◆ ' if item['project'] else '› ' if folder else '· '
            if item['name'] in removed: prefix='[Bin] '
            self.list.insert('end',prefix+item['name'])
        self.total.configure(text='Skipped paths' if self.issues else f'{len(visible)} entries on this page')
        self.key=(self.uid,str(self.relative),self.offset,self.issues)
        self.names=[str(i) for i in range(len(visible))]
        self.space=spatial.Space(self.names,{})
        self.nav=SimpleNamespace(current=graph.Node(here,0,'Mixed'),visible=visible,
                index=0 if visible else -1,maximum=max((v.size for v in visible),default=0),
                stack=self.stack or self.issues)
        if visible: self.highlight()
        else: self.note.configure(text='Empty folder')
        self.paint(animate=animate)

    def hover(self,event):
        self.canvas.delete('preview')
        if self.drag or not self.nav: return
        hit=self.hit(event)
        self.canvas.configure(cursor='hand2' if hit else '')
        if not hit or hit[2] is None or hit[2]<0: return
        node=self.nav.visible[hit[2]]
        label=f'{graph.short(node.label,42)}   /   {size_text(node.size)}'
        self.canvas.create_text(12,self.canvas.winfo_height()-10,text=label,fill=graph.CYAN,anchor='sw',
                                font=('Segoe UI',-13,'bold'),tags='preview')

    def describe(self,i):
        if i<0:
            self.path.set(str(self.mount/self.relative))
            return
        item=self.rows[i]
        node=self.nav.visible[i]
        self.path.set(str(node.path))
        self.field.xview_moveto(1)
        note='Moved to bin · rescan to refresh totals' if item['name'] in self.removed else item['issue']
        if not note and node.folder:
            note=('Project markers · ' if item['project'] else '')+f"{item['folders']:,} folders · {item['files']:,} files · {size_text(item['size'])}"
        self.note.configure(text=note or f'File · {size_text(node.size)}',
                            fg=graph.GOLD if item['issue'] else graph.CYAN)

    def activate(self,i):
        item=self.rows[i]
        if self.issues or item['kind']!='Directory' or item['issue']:
            self.nav.index=i
            self.highlight()
            self.paint()
            return
        self.stack.append((self.relative,self.offset))
        self.relative/=item['name']
        self.offset=0
        self.refresh(True)

    def parent(self):
        if self.issues: self.toggle()
        elif self.stack:
            self.relative,self.offset=self.stack.pop()
            self.refresh(True)

    def reset(self):
        if self.nav: self.refresh()
