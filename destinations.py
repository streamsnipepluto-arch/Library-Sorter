"""Source-specific destinations selected by the user, stored relative to a volume."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import creative
import phone
import receipts
import volumes

PHRASE='Filename phrase'
EVENTS='Event imports'
PHONES='Phone imports'
KINDS=(PHRASE,'Photos','Videos','Audio','Documents','3D printing','3D models',
       'Graphic design','Archives','Screenshots',EVENTS,PHONES)
TYPES={'05_Media/01_Photography':'Photos','05_Media/02_Videography':'Videos',
       '05_Media/05_Audio':'Audio','06_Creative/03_Graphic Design':'Graphic design',
       '06_Creative/04_3D Modeling':'3D models','06_Creative/05_3D Printing':'3D printing'}


def words(value):
    return ' '.join(re.findall(r'[^\W\d_]+|\d+',value.casefold()))


@dataclass(frozen=True)
class Link:
    uid:str
    source:str
    kind:str
    phrase:str
    target:str
    identity:str

    def path(self,root):
        return volumes.resolve(self.uid,self.target,{self.uid:Path(root.anchor)})

    def directory(self,row):
        base=self.path(row.src)
        if self.kind in (EVENTS,PHONES):
            from pipelines import EVENT_ROOT
            suffix=Path(row.folder).relative_to(EVENT_ROOT if self.kind==EVENTS else phone.ROOT)
            if '..' in suffix.parts:
                raise ValueError('Invalid import path')
            return base/suffix
        return base


def links(db):
    return [Link(*r) for r in db.execute('SELECT uid,source,kind,phrase,target,identity FROM destinations ORDER BY kind,phrase')]


def read(directory):
    with closing(receipts.connect(directory)) as db:
        return links(db)


def check_folder(path,fs):
    if (not path.is_absolute() or path==Path(path.anchor) or path.is_relative_to(fs.HERE)
            or any(fs.blocked(part) or part in ('.','..') for part in path.parts[1:])):
        raise ValueError('Choose a local folder outside protected system, backup and application paths.')
    fs.ensure(path)
    fs.check_project(path)
    if fs.project_reason(list(path.iterdir())):
        raise ValueError('Choose a folder outside a project.')
    return str(fs.folder_id(path)[1])


def make_link(choice,kind,phrase,path,fs):
    uid,source=choice
    source=str(Path(source))
    key=words(phrase) if kind==PHRASE else ''
    if kind not in KINDS or (kind==PHRASE and (not key or len(key)>96)):
        raise ValueError('Enter a filename phrase of 1 to 96 characters.')
    if not path.is_absolute() or volumes.key(path)[0]!=uid:
        raise ValueError('Choose a folder on the source drive. Use Transfers for other drives.')
    if Path(source).is_relative_to(Path(path.relative_to(path.anchor))):
        raise ValueError('The destination cannot contain or equal its source.')
    identity=check_folder(path,fs)
    target=str(path.relative_to(path.anchor))
    return Link(uid,source,kind,key,target,identity)


def put(db,link,replace=False):
    for item in db.execute('SELECT rel FROM sources WHERE uid=?',(link.uid,)):
        if Path(item[0]).is_relative_to(Path(link.target)):
            raise ValueError('The destination contains a configured source. Choose a separate folder.')
    verb='INSERT OR REPLACE' if replace else 'INSERT'
    db.execute(verb+' INTO destinations VALUES(?,?,?,?,?,?)',
               (link.uid,link.source,link.kind,link.phrase,link.target,link.identity))


def save(directory,choice,kind,phrase,path,fs):
    link=make_link(choice,kind,phrase,path,fs)
    with closing(receipts.connect(directory)) as db,db:
        put(db,link,replace=True)


def remove(directory,link):
    with closing(receipts.connect(directory)) as db,db:
        db.execute('DELETE FROM destinations WHERE uid=? AND source=? AND kind=? AND phrase=?',
                   (link.uid,link.source,link.kind,link.phrase))


def validate(link,row,fs,db=None,seen=None):
    if link.uid!=row.volume or not row.src.relative_to(row.src.anchor).is_relative_to(Path(link.source)):
        raise ValueError('Destination source changed.')
    if db is not None and link not in links(db):
        raise ValueError('Destination settings changed. Scan again.')
    base=link.path(row.src)
    if row.src.is_relative_to(base):
        raise ValueError('File is already inside a destination.')
    if seen is None:
        seen=set()
    if link not in seen:
        if volumes.key(base)[0]!=link.uid or check_folder(base,fs)!=link.identity:
            raise ValueError('Destination moved or replaced. Choose it again.')
        seen.add(link)
    # Verify any already existing event/month subfolders before adding children.
    current=base
    for part in link.directory(row).relative_to(base).parts:
        current=current/part
        if current in seen:
            continue
        try:
            fs.ensure(current)
        except FileNotFoundError:
            break
        # A Live Photos directory can already contain matched still/MOV names.
        entries=list(current.iterdir())
        if link.kind==PHONES and current.name=='Live Photos':
            entries=[p for p in entries if p.suffix.lower()!='.mov']
        if fs.project_reason(entries):
            raise ValueError('Project inside import destination.')
        seen.add(current)


def select(row,options,fs):
    if row.event:
        kind=EVENTS
    elif row.pipeline==phone.MODE:
        kind=PHONES
    else:
        ext=row.src.suffix[1:].lower()
        if ext in fs.DOCS:
            kind='Documents'
        elif row.folder=='08_Resources/12_Archives':
            kind='Archives'
        elif phone.category(row.src)=='Screenshots':
            kind='Screenshots'
        else:
            kind=TYPES.get(creative.MEDIA.get(ext))
        if not kind:
            return []
        name=' '+words(row.src.stem)+' '
        phrases=[l for l in options if l.kind==PHRASE and ' '+l.phrase+' ' in name]
        if phrases:
            return phrases
        if not row.folder:
            return []
    return [l for l in options if l.kind==kind]


def route(rows,configured,directory,fs,hold):
    routes={}
    for link in read(directory):
        routes.setdefault((link.uid,Path(link.source)),[]).append(link)
    if not routes:
        return
    seen=set()
    for row in rows:
        if row.hold or row.rule_match or not row.sig[2] or row.pipeline=='Review':
            continue
        if not row.folder and row.reason not in ('No clear match','Check course and semester',
                                                'Course unclear · assign manually or add a course rule'):
            continue
        top=next((p for p in row.src.parents if (row.volume,p) in configured),None)
        if not top:
            continue
        matches=select(row,routes.get((row.volume,top.relative_to(top.anchor)),()),fs)
        if len(matches)>1:
            hold(row,'Review','Several filename phrases match. Review the destination settings.')
        elif matches:
            link=matches[0]
            if not row.folder:
                row.folder='00_Inbox'
            try:
                validate(link,row,fs,seen=seen)
            except (OSError,ValueError) as ex:
                hold(row,'Unchecked',f'Check saved destination {link.target} · {ex}')
                continue
            row.link=link
            row.reason='My folders · '+(link.phrase or link.kind)


def editor(app):
    selected=app.sources.curselection()
    if len(selected)!=1:
        return messagebox.showinfo('My folders','Select one source folder first.')
    choice=app.paths[selected[0]]
    uid,source=choice
    fs=app.fs
    directory=fs.logdir()
    mount=volumes.online().get(uid)
    box=tk.Toplevel(app.w)
    box.title('My folders')
    box.transient(app.w)
    box.grab_set()
    box.bind('<Escape>',lambda _:box.destroy())
    body=ttk.Frame(box,padding=16)
    body.pack(fill='both',expand=True)
    title=str(mount/source) if mount else 'Offline · '+str(source)
    ttk.Label(body,text=title,wraplength=680,font=('Segoe UI',-16,'bold')).pack(anchor='w')
    ttk.Label(body,text='Choose where Organize my files sends this source’s files. Unmapped items keep their usual destinations.',
              wraplength=680).pack(anchor='w',pady=8)
    controls=ttk.Frame(body)
    controls.pack(fill='x',pady=5)
    kind=tk.StringVar(value=PHRASE)
    phrase=tk.StringVar()
    combo=ttk.Combobox(controls,values=KINDS,textvariable=kind,state='readonly',width=19)
    combo.pack(side='left')
    entry=ttk.Entry(controls,textvariable=phrase,width=29)
    entry.pack(side='left',padx=8)
    hint=tk.StringVar()
    def update(*args):
        entry.configure(state='normal' if kind.get()==PHRASE else 'disabled')
        if kind.get()==PHRASE:
            hint.set('Enter a phrase like Berserk Studios, CS 140 or web development. Phrases take priority over file types.')
        elif kind.get() in (EVENTS,PHONES):
            hint.set('Choose a parent folder. Event or Phone subfolders keep their existing date structure.')
        else:
            hint.set('Weekly and Cleanup send matching standalone files directly to this folder.')
    combo.bind('<<ComboboxSelected>>',update)
    update()
    ttk.Label(body,textvariable=hint,wraplength=680).pack(anchor='w',pady=6)
    table=ttk.Treeview(body,columns=('match','folder'),show='headings',height=8)
    for col,label,width in [('match','Match',175),('folder','Existing destination',505)]:
        table.heading(col,text=label)
        table.column(col,width=width)
    table.pack(fill='both',expand=True)
    sb=ttk.Scrollbar(body,orient='horizontal',command=table.xview)
    table.configure(xscrollcommand=sb.set)
    sb.pack(fill='x')
    items=[]
    def refresh():
        table.delete(*table.get_children())
        items[:]=[l for l in read(directory) if l.uid==uid and Path(l.source)==Path(source)]
        for i,l in enumerate(items):
            table.insert('','end',iid=str(i),values=(l.phrase or l.kind,str(mount/l.target) if mount else l.target))
    def edit(*args):
        selected=table.selection()
        if len(selected)==1:
            item=items[int(selected[0])]
            kind.set(item.kind)
            phrase.set(item.phrase)
            update()
    table.bind('<<TreeviewSelect>>',edit)
    def add():
        if kind.get()==PHRASE and not words(phrase.get()):
            entry.focus_set()
            return messagebox.showinfo('Filename phrase','Enter a phrase or select a file type first.',parent=box)
        path=filedialog.askdirectory(parent=box,mustexist=True,title='Existing destination on the source drive')
        if not path: return
        try:
            save(directory,choice,kind.get(),phrase.get(),Path(path),fs)
        except (OSError,ValueError) as ex:
            return messagebox.showerror('Cannot use folder',str(ex),parent=box)
        app.listpaths()
        refresh()
    def forget():
        for i in table.selection():
            remove(directory,items[int(i)])
        app.listpaths()
        refresh()
    ttk.Button(controls,text='Choose folder…',command=add,state='normal' if mount else 'disabled').pack(side='left')
    ttk.Label(body,text='Choosing a folder saves or replaces that match and clears the preview. Removing a match leaves files in place.',
              wraplength=680).pack(anchor='w',pady=10)
    def discover():
        import discovery
        discovery.wizard(box,app,choice,refresh)
    ttk.Button(body,text='Discover folders…',style='Accent.TButton',command=discover,
               state='normal' if mount else 'disabled').pack(side='left',padx=(0,8))
    ttk.Button(body,text='Remove selected match',command=forget).pack(side='left')
    ttk.Button(body,text='Done',command=box.destroy).pack(side='right')
    refresh()
