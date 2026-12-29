"""On-demand content comparison. Reads user files and only edits staged checks."""
from collections import defaultdict
from contextlib import closing
from itertools import chain
from dataclasses import dataclass
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk

import receipts
import volumes


# Matching content can serve different catalog entries or project references.
_IMAGE = frozenset(('jpg jpeg jpe png tif tiff bmp gif webp avif heic heif dng cr2 cr3 '
                    'nef nrw arw raf rw2 orf pef srw raw svg jxl jfif ico').split())
_CARD = re.compile(r'pok[eé]mon|reverse[ _.-]*holo|holo[ _.-]*foil|(?:^|[\W_])(?:tcg|holo|reverse[ _.-]*foil)(?:[\W_]|$)',re.I)
_COPY = re.compile(r' (?:\([0-9]+\)|- copy(?: \([0-9]+\))?)$',re.I)


def image_roles(paths):
    """Only obvious same-folder copy names can qualify for automatic image cleanup."""
    images = [p for p in paths if p.suffix[1:].casefold() in _IMAGE]
    if not images:
        return False
    if len(images)!=len(paths) or any(_CARD.search(str(p)) for p in images):
        return True
    names = {(p.parent,p.suffix.casefold(),_COPY.sub('',p.stem).casefold()) for p in images}
    return len(names)!=1 or sum(not _COPY.search(p.stem) for p in images)!=1


class Cancelled(Exception):
    pass


def checkpoint(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled()


@dataclass(frozen=True)
class File:
    path: Path
    uid: str
    sig: tuple
    recorded: bool = False

    @property
    def size(self):
        return self.sig[2]


@dataclass(frozen=True)
class Group:
    sha256: str
    files: tuple

    @property
    def excess(self):
        return (len(self.files)-1)*self.files[0].size

    @property
    def across(self):
        return len({f.uid for f in self.files})>1


def candidates(rows, directory, mounts, signature, notes, offline, cancel=None):
    files = {r.src:File(r.src,r.volume,r.sig) for r in rows}
    with closing(receipts.connect(directory)) as db:
        targets = db.execute("""SELECT DISTINCT dst_vol,dst_rel FROM locations
            JOIN entries ON entry=entries.id WHERE kind IN ('copy','move')
            AND state IN ('done','matched')""")
        for uid,rel in chain(targets,((u,r) for u,r,_,_ in receipts.folder_files(db))):
            checkpoint(cancel)
            if uid not in mounts:
                offline.add(uid)
                continue
            try:
                path=volumes.resolve(uid,rel,mounts)
                sig=signature(path)
                files[path]=File(path,uid,sig,True)
            except (OSError,ValueError) as ex:
                notes.append(f'{rel} | {ex}')
    return files.values()


def verify(file, signature):
    if volumes.key(file.path)[0]!=file.uid or signature(file.path)!=file.sig:
        raise ValueError('File or volume changed during comparison')


def compare(files, signature, digest, notes, progress=lambda msg:None, cancel=None, *, failed=None):
    sizes=defaultdict(list)
    seen=set()
    for f in files:
        checkpoint(cancel)
        # Repeated sources and alternative paths to one file count once.
        identity=(f.uid,f.sig[1] or f.path)
        if f.size and identity not in seen:
            sizes[f.size].append(f)
            seen.add(identity)
    pending=sum(len(bucket) for bucket in sizes.values() if len(bucket)>1)
    groups=[]
    count=0
    for size,bucket in sizes.items():
        if len(bucket)<2: continue
        matches=defaultdict(list)
        for f in bucket:
            checkpoint(cancel)
            count+=1
            if count==1 or count%25==0 or size>=64*1024**2:
                progress(f'Checking {count:,} of {pending:,} candidates · {f.path.name}')
            try:
                verify(f,signature)
                sha=digest(f.path).hex()
                verify(f,signature)
                matches[sha].append(f)
            except (OSError,ValueError) as ex:
                if failed is not None: failed.add(f.path)
                notes.append(f'{f.path} | {ex}')
        for sha,items in matches.items():
            if len(items)>1: groups.append(Group(sha,tuple(items)))
    # A volume may disappear while a different size bucket is being hashed.
    confirmed=[]
    for group in groups:
        current=[]
        for f in group.files:
            checkpoint(cancel)
            try: verify(f,signature)
            except (OSError,ValueError) as ex:
                if failed is not None: failed.add(f.path)
                notes.append(f'{f.path} | {ex}')
            else: current.append(f)
        if len(current)>1: confirmed.append(Group(group.sha256,tuple(current)))
    return sorted(confirmed,key=lambda g:(-g.excess,g.sha256))


def size_text(n):
    for unit in ['B','KiB','MiB','GiB','TiB']:
        if n<1024 or unit=='TiB': return f'{n:,.2f} {unit}' if unit!='B' else f'{n} B'
        n/=1024


class Decisions:
    def __init__(self,rows):
        self.checked={(r.volume,r.src,r.sig):r for r in rows if r.checked and r.status=='Ready'}
        self.skipped=set()

    def choose(self,group,keep=None):
        for f in group.files:
            key=(f.uid,f.path,f.sig)
            if key in self.checked:
                if f==keep: self.skipped.discard(key)
                else: self.skipped.add(key)

    def apply(self):
        for key in self.skipped:
            row=self.checked[key]
            if (row.volume,row.src,row.sig)==key: row.checked=False


class Review:
    def __init__(self,parent,groups,rows,summary,changed,host=None,cancel=None):
        self.groups=groups
        self.plan=Decisions(rows)
        self.items={}
        box=self.box=host if host is not None else tk.Toplevel(parent)
        if host is None:
            box.title('Duplicate files')
            box.transient(parent)
            box.geometry(f'{min(1000,parent.winfo_screenwidth()-50)}x{min(620,parent.winfo_screenheight()-70)}')
        ttk.Label(box,text=summary,wraplength=810).pack(anchor='w',padx=14,pady=8)
        self.cross=tk.BooleanVar(value=False)
        ttk.Checkbutton(box,text='Only groups spanning multiple volumes',variable=self.cross,
                        command=self.render).pack(anchor='w',padx=14)
        pane=ttk.Frame(box)
        pane.pack(fill='both',expand=True,padx=14,pady=6)
        tree=self.tree=ttk.Treeview(pane,columns=('size','role','action'),selectmode='browse',height=6 if host is not None else 10)
        for col,title,width in [('#0','Path / group',465),('size','Size',112),
                                ('role','Location',148),('action','Current transfer',145)]:
            tree.heading(col,text=title,anchor='w')
            tree.column(col,width=width,minwidth=90,stretch=col=='#0')
        for axis in ('x','y'):
            bar=ttk.Scrollbar(pane,orient='horizontal' if axis=='x' else 'vertical',
                              command=getattr(tree,axis+'view'))
            tree.configure(**{axis+'scrollcommand':bar.set})
            bar.grid(row=int(axis=='x'),column=int(axis=='y'),sticky='ew' if axis=='x' else 'ns')
        tree.grid(row=0,column=0,sticky='nsew')
        pane.columnconfigure(0,weight=1)
        pane.rowconfigure(0,weight=1)
        ttk.Label(box,text='Select a file to uncheck its other copies, or select a group to uncheck all its files. No files will be deleted or moved.',wraplength=790).pack(anchor='w',padx=14)
        self.note=tk.StringVar()
        ttk.Label(box,textvariable=self.note).pack(anchor='w',padx=14,pady=4)
        controls=ttk.Frame(box)
        controls.pack(fill='x',padx=14,pady=10)
        def accept():
            self.plan.apply()
            if host is None: box.destroy()
            changed()
        for title,command in [('Uncheck others',lambda:self.choose(True)),
                              ('Uncheck group',lambda:self.choose(False)),
                              ('Reset',self.reset),('Cancel',cancel or box.destroy),('Apply unchecks',accept)]:
            ttk.Button(controls,text=title,command=command).pack(side='left',padx=3)
        self.render()
        if host is None:
            box.bind('<Escape>',lambda _:box.destroy())
            box.grab_set()

    def render(self):
        self.tree.delete(*self.tree.get_children())
        self.items.clear()
        shown=[g for g in self.groups if not self.cross.get() or g.across]
        for n,g in enumerate(shown,1):
            label='shared image · keep paths' if image_roles([f.path for f in g.files]) else 'identical files'
            node=self.tree.insert('','end',text=f'{n} · {len(g.files)} {label}',
                    values=(size_text(g.excess),'Multiple volumes' if g.across else 'One volume','Extra bytes'),open=n==1)
            self.items[node]=(g,None)
            for f in g.files:
                child=self.tree.insert(node,'end',text=str(f.path))
                self.items[child]=(g,f)
        self.summary=f'{len(shown)} groups · {size_text(sum(g.excess for g in shown))} extra data'
        self.refresh()

    def refresh(self):
        for item,(_,f) in self.items.items():
            if f is None: continue
            key=(f.uid,f.path,f.sig)
            state='Uncheck' if key in self.plan.skipped else 'Checked' if key in self.plan.checked else 'Outside batch'
            self.tree.item(item,values=(size_text(f.size),'Recorded target' if f.recorded else 'Source',state))
        self.note.set(f'{self.summary} · {len(self.plan.skipped)} staged unchecks across all groups')

    def choose(self,single):
        selected=self.tree.selection()
        if not selected: return self.note.set('Select a group or file first.')
        group,f=self.items[selected[0]]
        if single and f is None: return self.note.set('Expand the group and select a file first.')
        self.plan.choose(group,f if single else None)
        self.refresh()

    def reset(self):
        self.plan.skipped.clear()
        self.refresh()
