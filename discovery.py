"""Suggest local destinations from directory names and extension counts."""
from collections import Counter, deque
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import queue
import re
import sqlite3
import stat
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import cleanup
import creative
import destinations as dest
import pipelines as pp
import receipts
import volumes

ALIASES={
    'Photos':('photos','photography','pictures','images','reference images'),
    'Videos':('videos','video','videography','movies'),
    'Audio':('audio','music','sound effects'),
    'Documents':('documents','docs'),
    '3D printing':('3d printing','3d prints','stl files'),
    '3D models':('3d models','3d modeling','3d assets'),
    'Graphic design':('graphic design','graphics'),
    'Archives':('archives','compressed files','zip files'),
    'Screenshots':('screenshots','screen shots'),
    dest.EVENTS:('camera','camera imports','event imports','shoots','events'),
    dest.PHONES:('phone','iphone','phone imports','iphone imports','camera roll')
}
NAMES={dest.words(alias):kind for kind,aliases in ALIASES.items() for alias in aliases}
LIMIT=1000
DEPTH=5
ENTRIES=30000


@dataclass(frozen=True)
class Suggestion:
    link:dest.Link
    path:Path
    reason:str

    @property
    def key(self):
        return self.link.kind,self.link.phrase


def match(name,files,mode,fs):
    label=dest.words(re.sub(r'^\d{1,3}[ ._-]+','',name))
    kind=NAMES.get(label)
    if mode in (pp.EVENT,pp.INBOX,pp.PHONE):
        wanted=dest.PHONES if mode==pp.PHONE else dest.EVENTS
        return (wanted,'','Import folder name') if kind==wanted else None
    if mode not in (pp.WEEKLY,pp.CLEANUP):
        return None
    if kind in (dest.PHONES,dest.EVENTS) or (kind=='Archives' and mode!=pp.CLEANUP):
        return None
    if kind:
        return kind,'','Folder name'
    course=re.fullmatch(r'(cs|cse|math|phys|engl|anth|chem|bio|hist|art|econ|psych|eng) (\d{2,4})(?: [a-z ]+)?',label)
    if course:
        return dest.PHRASE,' '.join(course.groups()),'Course code in folder name'
    if label in ('web development','software development','game development') or re.fullmatch(
            r'[a-z][a-z ]{1,60} (studios|productions|designs)',label):
        return dest.PHRASE,label,'Use these words in filenames'
    if len(files)<3 or not re.search('[a-z]',label):
        return None
    counts=Counter()
    for f in files:
        ext=f.suffix.lower()[1:]
        category=dest.TYPES.get(creative.MEDIA.get(ext))
        if ext in fs.DOCS:
            category='Documents'
        if ext in cleanup.ARCHIVES and mode==pp.CLEANUP:
            category='Archives'
        if category:
            counts[category]+=1
    if counts:
        kind,n=counts.most_common(1)[0]
        if n>=3 and n*5>=4*len(files):
            return kind,'',f'{n} of {len(files)} file extensions match'
    return None


def scan(directory,choice,root,mode,fs,stop,progress=lambda n:None):
    uid,rel=choice
    if not root.is_absolute() or root==Path(root.anchor) or volumes.key(root)[0]!=uid:
        raise ValueError('Choose a folder on this source drive, below the drive root.')
    if root.is_relative_to(fs.HERE) or any(fs.blocked(p) for p in root.parts[1:]):
        raise ValueError('Choose a local folder outside protected locations.')
    fs.ensure(root)
    fs.check_project(root)
    with closing(receipts.connect(directory)) as db:
        used={(l.kind,l.phrase) for l in dest.links(db) if l.uid==uid and Path(l.source)==Path(rel)}
        sources={Path(r[0]) for r in db.execute('SELECT rel FROM sources WHERE uid=?',(uid,))}
    sources.add(Path(rel))
    work=deque([(root,0)])
    found=[]
    visited=skipped=total=0
    limited=deep=False
    while work and visited<LIMIT and total<ENTRIES:
        if stop.is_set(): raise InterruptedError('Discovery cancelled')
        path,level=work.popleft()
        visited+=1
        if visited%25==0: progress(visited)
        try:
            fs.ensure(path)
            entries=[]
            for p in path.iterdir():
                if stop.is_set(): raise InterruptedError('Discovery cancelled')
                total+=1
                if total>=ENTRIES:
                    limited=True
                    break
                entries.append(p)
            if limited: break
            if fs.project_reason(entries):
                skipped+=1
                continue
            files=[]
            children=[]
            for p in entries:
                if stop.is_set(): raise InterruptedError('Discovery cancelled')
                if p==fs.HERE or fs.blocked(p.name): continue
                st=p.lstat()
                if fs.unsafe(st): continue
                if stat.S_ISDIR(st.st_mode):
                    children.append(p)
                elif stat.S_ISREG(st.st_mode):
                    files.append(p)
            if level<DEPTH:
                work.extend((p,level+1) for p in sorted(children))
            elif children:
                deep=True
            if any(s.is_relative_to(path.relative_to(path.anchor)) for s in sources):
                continue
            guess=match(path.name,files,mode,fs)
            if not guess or guess[:2] in used: continue
            kind,phrase,why=guess
            link=dest.make_link(choice,kind,phrase,path,fs)
            found.append(Suggestion(link,path,why))
        except InterruptedError:
            raise
        except (ValueError,OSError):
            skipped+=1
    if stop.is_set(): raise InterruptedError('Discovery cancelled')
    found.sort(key=lambda item:(item.key,str(item.path).casefold()))
    return found,visited,skipped,limited or deep or bool(work)


def approve(directory,choice,mode,items,fs):
    if not items or len({s.key for s in items})!=len(items):
        raise ValueError('Choose one folder per match.')
    uid,rel=choice
    pp.load(directory)  # Initialize the existing pipeline table on first use.
    checked=[]
    for item in items:
        kind,phrase=item.key
        current=dest.make_link(choice,kind,phrase,item.path,fs)
        if current!=item.link:
            raise ValueError('A folder changed. Scan again.')
        checked.append(current)
    try:
        with closing(receipts.connect(directory)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            saved=db.execute('SELECT mode FROM pipelines WHERE uid=? AND rel=?',(uid,str(rel))).fetchone()
            if (saved[0] if saved else pp.WEEKLY)!=mode:
                raise ValueError('Pipeline changed. Scan again.')
            if not db.execute('SELECT 1 FROM sources WHERE uid=? AND rel=?',(uid,str(rel))).fetchone():
                raise ValueError('Source was removed. Scan again.')
            for link in checked:
                dest.put(db,link)
    except sqlite3.IntegrityError as ex:
        raise ValueError('A match was already saved. Scan again. No matches were added.') from ex


def wizard(parent,app,choice,refresh):
    fs=app.fs
    directory=fs.logdir()
    uid,rel=choice
    mode=pp.load(directory).get((uid,Path(rel)),pp.WEEKLY)
    if mode==pp.REVIEW:
        return messagebox.showinfo('Discovery','Review leaves files unassigned. Choose a filing pipeline first.',parent=parent)
    mount=volumes.online().get(uid)
    if not mount:
        return messagebox.showinfo('Discovery','Reconnect the source drive first.',parent=parent)
    box=tk.Toplevel(parent)
    box.title('Discover existing folders')
    box.transient(parent)
    box.grab_set()
    body=ttk.Frame(box,padding=14)
    body.pack(fill='both',expand=True)
    ttk.Label(body,text=f'{mode}   /   {mount/rel}',wraplength=760,font=('Segoe UI',-16,'bold')).pack(anchor='w')
    ttk.Label(body,text='Choose a folder containing your destinations. Click a suggestion to include it. Choose one location per match.',
              wraplength=760).pack(anchor='w',pady=6)
    line=ttk.Frame(body)
    line.pack(fill='x',pady=6)
    status=tk.StringVar(value='Existing matches stay in place. No files are transferred.')
    ttk.Label(line,textvariable=status,wraplength=555).pack(side='right')
    frame=ttk.Frame(body)
    frame.pack(fill='both',expand=True)
    tree=ttk.Treeview(frame,columns=('use','match','path','why'),show='headings',height=11,selectmode='browse')
    for col,title,width in [('use','Use',50),('match','Match',150),('path','Destination',345),('why','Reason',220)]:
        tree.heading(col,text=title)
        tree.column(col,width=width,stretch=col=='path')
    tree.grid(row=0,column=0,sticky='nsew')
    frame.columnconfigure(0,weight=1)
    frame.rowconfigure(0,weight=1)
    sb=ttk.Scrollbar(frame,command=tree.yview)
    sb.grid(row=0,column=1,sticky='ns')
    tree.configure(yscrollcommand=sb.set)
    detail=tk.StringVar(value='Saved folders and their contents will be excluded from future organization scans.')
    ttk.Label(body,textvariable=detail,wraplength=765).pack(anchor='w',pady=9)
    foot=ttk.Frame(body)
    foot.pack(fill='x')
    found=[]
    alternatives=Counter()
    chosen={}
    stop=threading.Event()
    messages=queue.Queue()
    pending=False
    timer=None

    def close(*args):
        stop.set()
        if timer is not None: box.after_cancel(timer)
        box.destroy()
        parent.grab_set()

    def draw(i):
        item=found[i]
        reason=item.reason if alternatives[item.key]==1 else f'{alternatives[item.key]} options · {item.reason}'
        values=('[x]' if chosen.get(item.key)==i else '[ ]',item.link.phrase or item.link.kind,
                str(item.path),reason)
        if tree.exists(str(i)): tree.item(str(i),values=values)
        else: tree.insert('','end',iid=str(i),values=values)

    def toggle(i):
        if not i or pending: return
        i=int(i)
        item=found[i]
        previous=chosen.pop(item.key,None)
        if previous!=i: chosen[item.key]=i
        if previous is not None: draw(previous)
        draw(i)
        detail.set(str(item.path)+'  ·  '+item.reason)
        save.configure(text=f'Save selected ({len(chosen)})',state='normal' if chosen else 'disabled')

    def commit():
        if pending or not chosen: return
        try:
            approve(directory,choice,mode,[found[i] for i in chosen.values()],fs)
        except (ValueError,OSError,sqlite3.Error) as ex:
            return messagebox.showerror('No matches saved',str(ex),parent=box)
        app.listpaths()
        refresh()
        app.status.set(f'{len(chosen)} matches saved. Choose Organize my files to preview.')
        close()

    def poll():
        nonlocal pending,timer
        timer=None
        if stop.is_set(): return
        while not messages.empty():
            key,data=messages.get_nowait()
            if key=='progress':
                status.set(f'{data} folders checked…')
                continue
            pending=False
            choose.configure(state='normal')
            if key=='error':
                status.set(data)
                return
            items,n,skipped,limited=data
            found.extend(items)
            alternatives.update(item.key for item in items)
            for i in range(len(found)): draw(i)
            status.set(f'{n} folders checked · {skipped} skipped · {len(found)} suggestions'+
                       (' · scan limit reached' if limited else ''))
            if not found:
                detail.set('No new matches. Try another folder or use Choose folder in My folders.')
            return
        timer=box.after(80,poll)

    def start():
        nonlocal pending,timer
        path=filedialog.askdirectory(parent=box,title='Search inside this folder',mustexist=True,initialdir=str(mount))
        if not path: return
        pending=True
        chosen.clear()
        alternatives.clear()
        found.clear()
        tree.delete(*tree.get_children())
        save.configure(state='disabled',text='Save selected (0)')
        choose.configure(state='disabled')
        status.set('Looking for folders…')
        detail.set(f'{path}  ·  Saving a destination excludes its subtree from future organization scans.')
        def worker():
            try:
                result=scan(directory,choice,Path(path),mode,fs,stop,lambda n:messages.put(('progress',n)))
                messages.put(('results',result))
            except Exception as ex:
                messages.put(('error',str(ex)))
        threading.Thread(target=worker,daemon=True).start()
        timer=box.after(80,poll)

    tree.bind('<ButtonRelease-1>',lambda e:toggle(tree.identify_row(e.y)))
    tree.bind('<space>',lambda e:toggle(tree.focus()))
    box.protocol('WM_DELETE_WINDOW',close)
    box.bind('<Escape>',close)
    choose=ttk.Button(line,text='Choose search folder…',command=start)
    choose.pack(side='left')
    save=ttk.Button(foot,text='Save selected (0)',state='disabled',style='Accent.TButton',command=commit)
    save.pack(side='left')
    ttk.Button(foot,text='Cancel',command=close).pack(side='right')
