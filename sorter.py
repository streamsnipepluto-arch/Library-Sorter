"""Offline Windows document filing tool. Python 3.10+, standard library."""
from pathlib import Path
from dataclasses import dataclass
import hashlib, json, os, queue, re, shutil, stat, threading, time, unicodedata, uuid
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

HERE = Path(__file__).absolute().parent
C = Path('C:/Library')
D = Path('D:/Library')
ROOTS = [C,D]
PERS = '01_Personal/'
ED = '02_Education/'
BIZ = '03_Business/'
STUDIO = BIZ+'01_Acme Studios/'
COLLEGE = ED+'02_City College/'
COL = '07_Collections/'
DOCS = set('pdf doc docx odt rtf txt xls xlsx ods ppt pptx odp csv tsv md pages numbers epub'.split())
BLOCK = set('windows|program files|program files (x86)|programdata|appdata|$recycle.bin|system volume information|recovery|node_modules|venv|vendor|dist|build|target|packages|obj|bin|steamapps|windowsapps|unity|github|repositories|backup|backups|dropbox|icloud drive|google drive|box sync|saved games|my games|adobe|visual studio|outlook files'.split('|'))
MARKERS = {'.git','.svn','.hg','package.json','pyproject.toml','projectsettings','pom.xml','cargo.toml','build.gradle','build.gradle.kts','go.mod','cmakelists.txt'}
CLASSES = {'CS_101':'2026_Fall','PHYS_105':'2026_Fall','MATH_201':'2026_Fall','CS_102':'2027_Spring','CS_103':'2027_Spring','PHYS_106':'2027_Spring'}
SUBS = [('syllab(?:us|i)','01_Syllabus'),('notes?|lectures?','02_Notes'),('assignments?|homework|hw','03_Assignments'),('labs?|laboratory','04_Labs'),('quiz(?:zes)?|exams?|midterms?|final exam','05_Exams'),('textbooks?','06_Textbooks'),('projects?','07_Projects')]

def structure():
    dirs=set()
    for line in (HERE/'folders.txt').read_text(encoding='utf-8').splitlines():
        if not line.strip(): continue
        base,*kids=line.split('|')
        dirs.add(base)
        dirs.update(base+'/'+k for k in kids)
    for name in list(dirs):
        if re.fullmatch('[A-Z]+_[0-9]+',name.split('/')[-1]):
            dirs.update(name+'/'+sub for _,sub in SUBS)
    for name in dirs:
        if any(not re.fullmatch('[a-zA-Z0-9_ -]+',p) or p.endswith(' ') for p in name.split('/')):
            raise ValueError('Invalid Library folder: '+name)
    return sorted(dirs)
DIRS=structure()

def classify(path):
    s=unicodedata.normalize('NFKD',path.casefold()).encode('ascii','ignore').decode()
    s=re.sub('[^a-z0-9]+',' ',s).strip()
    def has(pat): return bool(re.search(r'\b(?:'+pat+r')\b',s))
    courses=set(a.upper()+'_'+b for a,b in re.findall(r'\b(cs|math|phys) *(\d{3})\b',s))
    tags=[]
    for pat,key in [('acme(?: *studios?)?','Acme'),('sideproject','SideProject'),('freelance','Freelance'),('state university','State University'),('pokemon','Pokemon'),('yu *gi *oh','Yu-Gi-Oh'),('resume|curriculum vitae|cover letter','Career'),('city college','City College'),('transcripts?|academic records','Records'),('bank statements?|pay *stubs?|tax return|w *2|1099','Finance'),('passport|social security|birth certificate|drivers? license|medical|insurance|patient|passwords?|confidential','Private')]:
        if has(pat): tags.append(key)
    if 'Private' in tags or 'Finance' in tags or 'Records' in tags:
        return '', 'Sensitive document - review storage and access'
    if courses and 'City College' in tags: tags.remove('City College')
    if len(tags)+len(courses)>1: return '', 'Conflicting categories'
    if courses:
        course=next(iter(courses))
        terms={t for t in ('2026_Fall','2027_Spring','2025_Fall','2026_Spring') if has(t.lower().replace('_',' ')+'|'+' '.join(reversed(t.lower().split('_'))))}
        term=CLASSES.get(course)
        if course=='MATH_202' and len(terms)==1: term=next(iter(terms))
        if not term or (terms and terms!={term}) or COLLEGE+term+'/'+course not in DIRS:
            return '', 'Check course and semester'
        year,season=term.lower().split('_')
        if any(v!=season for v in re.findall(r'\b(spring|fall|winter|summer)\b',s)) or any(y!=year for y in re.findall(r'\b(20\d\d)\b',s)):
            return '', 'Check semester'
        leaf=[sub for pat,sub in SUBS if has('(?:'+pat+') *[0-9]*')]
        return COLLEGE+term+'/'+course+('/'+leaf[0] if len(leaf)==1 else ''), 'Course code and planned term'
    if not tags: return '', 'No clear match'
    k=tags[0]
    if k=='Acme':
        for pat,sub in [('invoices?|receipts?|expenses?|quotes?|budgets?','02_Financial'),('shopify|website','05_Website'),('marketing|campaigns?|social media','06_Marketing'),('brand(?:ing)?|logo','09_Branding'),('products?|catalog','04_Products'),('manufacturing|casting','03_Manufacturing'),('photo(?:graphy)?','07_Photography'),('video(?:graphy)?|shorts','08_Videography')]:
            if has(pat): return STUDIO+sub, 'Acme and topic'
        return STUDIO.rstrip('/'), 'Acme'
    return {'SideProject':BIZ+'02_SideProject','Freelance':BIZ+'03_Freelance','State University':ED+'03_State University','City College':COLLEGE.rstrip('/'),'Records':ED+'07_Academic Records','Career':PERS+'08_Career/'+('Applications' if has('cover letter') else 'Resume'),'Pokemon':COL+'01_Pokemon','Yu-Gi-Oh':COL+'02_Yu-Gi-Oh'}[k], k

def blocked(name):
    n=name.casefold()
    return n.startswith(('.','$','onedrive','icloud','google drive')) or n in BLOCK or 'backup' in n

def unsafe(st):
    # Hidden, system, reparse, offline, encrypted, recall-on-open/data-access.
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st,'st_file_attributes',0)&0x445406)

def ensure(p,create=False):
    for part in [*reversed(p.parents),p]:
        if part==Path(part.anchor): continue
        try: st=part.lstat()
        except FileNotFoundError:
            if not create: raise
            part.mkdir()
            st=part.lstat()
        if not stat.S_ISDIR(st.st_mode) or unsafe(st): raise ValueError('Unsafe directory: '+str(part))

def stamp(p):
    st=p.lstat()
    if unsafe(st) or not stat.S_ISREG(st.st_mode) or st.st_nlink!=1: raise ValueError('Linked, offline or protected file')
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''): h.update(block)
    return h.digest()

@dataclass
class Row:
    src:Path
    root:Path
    sig:tuple
    folder:str
    reason:str
    checked:bool=False
    result:str=''
    @property
    def dst(self): return self.root/self.folder/self.src.name
    @property
    def status(self): return self.result or ('Ready' if self.folder else 'Review')

def scan(pairs,progress=lambda msg:None):
    rows=[]; notes=[]; seen=set()
    for top,root in pairs:
        try:
            ensure(top)
            if top==HERE or top==Path(top.anchor) or any(blocked(x) for x in top.parts[1:]) or (top.is_relative_to(root) and not top.is_relative_to(root/'00_Inbox')):
                raise ValueError('Choose a local document folder outside Library or its Inbox')
            for ancestor in top.parents:
                if ancestor==Path(top.anchor): break
                if any((ancestor/m).exists() for m in MARKERS): raise ValueError('Inside project')
        except (OSError,ValueError) as ex:
            notes.append(str(top)+' | '+str(ex)); continue
        stack=[top]
        while stack:
            p=stack.pop()
            if p in seen: continue
            seen.add(p)
            if len(seen)%100==0: progress(f'{len(seen):,} folders   /   {len(rows):,} documents')
            try:
                ensure(p)
                entries=list(p.iterdir())
                if any(x.name.casefold() in MARKERS or x.suffix.lower() in {'.sln','.uproject','.prproj','.csproj','.aep','.blend','.py','.java','.cpp','.gitignore'} for x in entries):
                    notes.append(str(p)+' | project'); continue
                for f in entries:
                    try:
                        if f==HERE or f==root or f.name.startswith('~'): continue
                        st=f.lstat()
                        if stat.S_ISDIR(st.st_mode):
                            if blocked(f.name) or unsafe(st): notes.append(str(f)+' | excluded folder')
                            else: stack.append(f)
                        elif f.suffix[1:].lower() in DOCS:
                            sig=stamp(f)
                            folder,reason=classify(str(f.with_suffix('')))
                            if not sig[2]: folder,reason='','Empty file'
                            rows.append(Row(f,root,sig,folder,reason))
                    except (ValueError,OSError) as e: notes.append(str(f)+' | '+str(e))
            except (ValueError,OSError) as e: notes.append(str(p)+' | '+str(e))
    return sorted(rows,key=lambda r:str(r.src).casefold()),notes

def rename_new(a,b):
    if os.name!='nt': raise OSError('Moves require Windows')
    os.rename(a,b) # Windows refuses an existing destination.

def apply(row,move=False):
    if row.folder not in DIRS: raise ValueError('Invalid destination')
    a,b=row.src,row.dst
    ensure(a.parent)
    if stamp(a)!=row.sig: raise ValueError('Source changed - rescan')
    ensure(b.parent,True)
    if a==b: return 'Already filed'
    if a.anchor!=b.anchor or b.parent.stat().st_dev!=row.sig[0]: raise ValueError('Drive changed')
    try: b.lstat()
    except FileNotFoundError: pass
    else:
        if stamp(b)[2]==row.sig[2] and digest(a)==digest(b): return 'Same bytes - skipped'
        return 'Name conflict - skipped'
    if move:
        rename_new(a,b)
        return 'Moved'
    if shutil.disk_usage(b.parent).free < row.sig[2]+1024**3: raise ValueError('Keep 1 GiB free')
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes
        copy=ctypes.WinDLL('kernel32',use_last_error=True).CopyFileW
        copy.argtypes=[wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.BOOL]
        copy.restype=wintypes.BOOL
        if not copy(str(a),str(b),True): raise ctypes.WinError(ctypes.get_last_error())
    else:
        with a.open('rb') as src,b.open('xb') as dst: shutil.copyfileobj(src,dst)
        shutil.copystat(a,b)
    if digest(a)!=digest(b) or stamp(a)!=row.sig: raise ValueError('Verification failed - inspect copy')
    return 'Verified copy'

def reverse(row,sig):
    ensure(row.src.parent); ensure(row.dst.parent)
    if stamp(row.dst)!=sig: raise ValueError('Changed since move')
    rename_new(row.dst,row.src)
    return 'Restored'

def logdir():
    p=Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'LibrarySorter'/'Reports'
    p.mkdir(parents=True,exist_ok=True)
    return p

def newlog(prefix):
    return (logdir()/(prefix+'-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]+'.jsonl')).open('x',encoding='utf8')

def record(log,**args):
    log.write(json.dumps(args,default=str,ensure_ascii=False)+'\n')
    log.flush()

def setup(roots):
    count=0
    with newlog('folders') as log:
        for root in roots:
            for d in DIRS:
                p=root/d
                try:
                    existed=p.exists()
                    ensure(p,True)
                    record(log,path=p,status='present' if existed else 'created')
                    count+=not existed
                except (OSError,ValueError) as e:
                    record(log,path=p,error=str(e)); raise
    return f'Created {count} folders. Existing folders kept.'

def defaults():
    home=Path.home()
    paths=[home/x for x in ['Desktop','Documents','Downloads']]+[D.parent/x for x in ['Coursework','Acme Studios','Freelance']]+[r/'00_Inbox' for r in ROOTS]
    return [p for p in paths if p.is_dir() and p.drive.upper() in ('C:','D:')]

class App:
    def __init__(self,w):
        self.w=w; w.title('Library  /  Document sorter')
        w.geometry(f'{min(1180,w.winfo_screenwidth()-40)}x{min(740,w.winfo_screenheight()-85)}'); w.minsize(915,560); w.configure(bg='#f3f5f6')
        self.rows=[]; self.paths=defaults(); self.undo=[]; self.busy=False
        self.events=queue.Queue()
        style=ttk.Style()
        style.theme_use('clam')
        style.configure('.',font=('Segoe UI',10),background='#f3f5f6',foreground='#172b34')
        style.configure('TButton',padding=(9,6))
        style.configure('Accent.TButton',background='#00645b',foreground='white')
        style.map('Accent.TButton',background=[('active','#084c49')])
        style.configure('Treeview',rowheight=max(27,int(w.winfo_fpixels('0.27i'))),fieldbackground='white',background='white')
        style.map('Treeview',background=[('selected','#1c5158')],foreground=[('selected','white')])
        style.configure('Treeview.Heading',font=('Segoe UI',10,'bold'),padding=5)
        def band():
            f=ttk.Frame(w); f.pack(fill='x',padx=18,pady=5); return f
        def button(f,name,fn,accent=False):
            ttk.Button(f,text=name,command=lambda: None if self.busy else fn(),style='Accent.TButton' if accent else 'TButton').pack(side='left',padx=(0,6))
        f=band()
        ttk.Label(f,text='Document sorter',font=('Segoe UI',19,'bold')).pack(side='left',padx=(0,20))
        button(f,'Create Library folders',self.make)
        button(f,'Reports',lambda:os.startfile(logdir()))
        ttk.Label(f,text='LOCAL ONLY    /    C + D',foreground='#00645b').pack(side='right')
        f=band()
        self.sources=tk.Listbox(f,height=4,selectmode='extended',exportselection=False,font=('Segoe UI',10),relief='flat')
        self.sources.pack(side='left',expand=True,fill='both')
        sb=ttk.Scrollbar(f,command=self.sources.yview); sb.pack(side='left',fill='y')
        self.sources.config(yscrollcommand=sb.set)
        self.listpaths()
        button(f,'Add folder',self.add)
        button(f,'Remove selected',self.remove)
        button(f,'1   Preview sort',self.preview,True)
        ttk.Label(band(),text='Preview reads names and paths. Check the rows you want to file. Filters do not clear checked rows.').pack(side='left')
        f=band()
        self.query=tk.StringVar(); self.mode=tk.StringVar(value='All')
        ttk.Entry(f,textvariable=self.query,width=26).pack(side='left',padx=(0,6))
        ttk.Combobox(f,textvariable=self.mode,values=['All','Ready','Review','Checked','Results'],state='readonly',width=11).pack(side='left',padx=(0,12))
        self.mode.trace_add('write',self.show); self.query.trace_add('write',self.show)
        button(f,'Check visible matches',lambda:self.mark(True))
        button(f,'Clear all checks',lambda:self.mark(False))
        button(f,'Assign selected...',self.assign)
        f=ttk.Frame(w); f.pack(expand=True,fill='both',padx=18,pady=4)
        tree=self.tree=ttk.Treeview(f,columns=('check','state','file','folder','reason'),show='headings')
        for col,title,width in zip(tree['columns'],('File?','Status','Document','Destination folder','Reason'),(58,145,280,395,230)):
            tree.heading(col,text=title,anchor='w'); tree.column(col,width=width,minwidth=46,stretch=col in ('file','folder'))
        tree.tag_configure('Review',foreground='#965522'); tree.tag_configure('checked',background='#d5f2e9')
        y=ttk.Scrollbar(f,command=tree.yview); x=ttk.Scrollbar(f,command=tree.xview,orient='horizontal')
        tree.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        tree.grid(row=0,column=0,sticky='news'); y.grid(row=0,column=1,sticky='ns'); x.grid(row=1,column=0,sticky='ew')
        f.columnconfigure(0,weight=1); f.rowconfigure(0,weight=1)
        tree.bind('<ButtonRelease-1>',self.toggle)
        tree.bind('<space>',self.toggle)
        tree.bind('<<TreeviewSelect>>',self.detail)
        self.detailtext=tk.StringVar(value='Select a document to see its full path. Click the first column to check it.')
        ttk.Label(band(),textvariable=self.detailtext,wraplength=890,justify='left').pack(side='left')
        self.count=tk.StringVar()
        ttk.Label(band(),textvariable=self.count,font=('Segoe UI',10,'bold')).pack(side='left')
        f=band()
        button(f,'2   Copy checked + verify',lambda:self.run(False),True)
        button(f,'Move checked instead...',lambda:self.run(True))
        button(f,'Undo session moves...',self.restore)
        self.status=tk.StringVar(value='Review the source list above, then preview.')
        ttk.Label(band(),textvariable=self.status,foreground='#00645b',wraplength=920).pack(side='left')
        w.protocol('WM_DELETE_WINDOW',self.close)
        w.after(120,self.poll)
    def close(self):
        if self.busy: return messagebox.showinfo('Working','Wait for the current operation to finish.')
        if self.undo and not messagebox.askyesno('Close sorter?','Undo is available only while this window stays open. Close anyway?'): return
        self.w.destroy()
    def listpaths(self):
        self.sources.delete(0,'end')
        for p in self.paths: self.sources.insert('end',str(p))
        self.rows=[]
        if hasattr(self,'tree'): self.show()
    def add(self):
        val=filedialog.askdirectory(mustexist=True)
        if val:
            p=Path(val)
            if p.drive.upper() not in ('C:','D:') or p==Path(p.anchor):
                return messagebox.showerror('Source','Pick a folder inside C: or D:, not a whole drive.')
            if p not in self.paths: self.paths.append(p); self.listpaths()
    def remove(self):
        for i in reversed(self.sources.curselection()): self.paths.pop(i)
        self.listpaths()
    def work(self,fn):
        self.busy=True; self.status.set('Working...'); self.w.configure(cursor='watch')
        def worker():
            try: self.events.put(('done',fn()))
            except Exception as ex: self.events.put(('error',str(ex)))
        threading.Thread(target=worker).start()
    def poll(self):
        while not self.events.empty():
            k,msg=self.events.get()
            self.status.set(msg)
            if k=='progress': continue
            self.busy=False; self.w.configure(cursor=''); self.show()
            if k=='error': messagebox.showerror('Operation stopped',msg)
        self.w.after(120,self.poll)
    def progress(self,msg): self.events.put(('progress',msg))
    def make(self):
        if not all(r.parent.is_dir() for r in ROOTS): return messagebox.showerror('Drive missing','Connect both C: and D: first.')
        if messagebox.askyesno('Create folders?',f'Confirm D: is your archive drive. Create or check {len(DIRS)} folders per drive in C:\\Library and D:\\Library? No files will be sorted.'):
            self.work(lambda:setup(ROOTS))
    def preview(self):
        if not self.paths: return messagebox.showinfo('Sources','Add a folder to scan.')
        self.mode.set('All'); self.query.set('')
        pairs=[(p,C if p.drive.upper()=='C:' else D) for p in self.paths]
        def task():
            rows,notes=scan(pairs,self.progress)
            self.rows=rows
            with newlog('preview') as out:
                for n in notes: record(out,excluded=n)
                for r in rows: record(out,source=r.src,suggestion=r.dst if r.folder else None,reason=r.reason)
            return f'Preview complete. {len(notes)} exclusions or warnings in Reports. No documents changed.'
        self.work(task)
    def show(self,*_):
        if self.busy: return
        self.detailtext.set('Click the first column to check a file. Select its name to see the full path.')
        self.tree.delete(*self.tree.get_children())
        query=self.query.get().casefold(); mode=self.mode.get()
        for i,r in enumerate(self.rows):
            if mode=='Checked' and not r.checked: continue
            if mode=='Results' and not r.result: continue
            if mode in ('Ready','Review') and r.status!=mode: continue
            if query and query not in (str(r.src)+' '+r.folder+' '+r.reason).casefold(): continue
            self.tree.insert('','end',iid=str(i),values=self.values(r),tags=self.tags(r))
        self.summary()
    def values(self,r):
        return ('[x]' if r.checked else '[ ]' if r.status=='Ready' else '-',r.status,r.src.name,str(r.dst.parent) if r.folder else 'Leave in place',r.reason)
    def tags(self,r): return ('checked' if r.checked else r.status,)
    def summary(self):
        checked=[r for r in self.rows if r.checked]
        sizes='     '.join(f'{drive.drive}  {sum(r.sig[2] for r in checked if r.root==drive)/1048576:,.1f} MiB' for drive in ROOTS)
        self.count.set(f'{len(self.rows):,} documents    /    {len(self.tree.get_children()):,} visible    /    {sum(r.status=="Review" for r in self.rows):,} need review    /    {len(checked):,} checked       {sizes}')
    def detail(self,*_):
        sel=self.tree.selection()
        if self.busy or not sel: return
        r=self.rows[int(sel[0])]
        self.detailtext.set(str(r.src)+'\n'+(str(r.dst) if r.folder else r.reason))
    def toggle(self,e):
        if self.busy: return
        if e.keysym=='space': ids=self.tree.selection()
        elif self.tree.identify_column(e.x)=='#1': ids=[self.tree.identify_row(e.y)]
        else: return
        for i in ids:
            if not i: continue
            r=self.rows[int(i)]
            if r.status=='Ready':
                r.checked=not r.checked; self.tree.item(i,values=self.values(r),tags=self.tags(r))
        self.summary()
    def mark(self,value):
        for i in (self.tree.get_children() if value else range(len(self.rows))):
            r=self.rows[int(i)]
            if r.status=='Ready': r.checked=value
        self.show()
    def assign(self):
        chosen=[self.rows[int(i)] for i in self.tree.selection() if not self.rows[int(i)].result]
        if not chosen: return messagebox.showinfo('Select rows','Select one or more document names. Use Ctrl or Shift to select a group.')
        box=tk.Toplevel(self.w); box.title('Choose destination'); box.transient(self.w)
        ttk.Label(box,text=f'{len(chosen)} selected. Each stays on its original drive.').pack(padx=16,pady=12)
        cb=ttk.Combobox(box,state='readonly',values=DIRS,width=78); cb.pack(padx=16)
        def accept():
            if cb.get() not in DIRS: return
            for r in chosen: r.folder=cb.get(); r.reason='Manual selection'; r.checked=True
            box.destroy(); self.mode.set('Checked')
        ttk.Button(box,text='Assign and check',command=accept).pack(pady=14); box.grab_set()
    def run(self,move):
        batch=[r for r in self.rows if r.checked and r.status=='Ready']
        if not batch: return messagebox.showinfo('No checked documents','Check at least one suggested or manually assigned document first.')
        self.query.set(''); self.mode.set('Checked')
        action='MOVE' if move else 'COPY'
        note='Original paths will disappear. Links may break. Confirm you have a backup. Undo lasts only this session.' if move else 'Originals stay in place. Copies use additional space. No automatic cleanup.'
        if not messagebox.askyesno(action+' checked documents?',f'{action} all {len(batch)} checked documents on their current drives?\n\n{note}\n\nExisting names are skipped. Close open documents first.',default='no'): return
        self.mode.set('All')
        def task():
            ok=0
            with newlog(action) as out:
                for i,r in enumerate(batch):
                    self.progress(f'{action}    {i+1} / {len(batch)}    {r.src.name}')
                    record(out,action=action,source=r.src,target=r.dst,status='planned')
                    try:
                        r.result=apply(r,move)
                        if r.result=='Moved': self.undo.append((r,r.sig))
                        ok+=r.result in ('Moved','Verified copy')
                    except Exception as ex: r.result='Error'; r.reason=str(ex)
                    r.checked=False
                    record(out,source=r.src,target=r.dst,result=r.result,detail=r.reason)
            return f'{action} complete. {ok} successful, {len(batch)-ok} skipped or failed. See Results and Reports.'
        self.work(task)
    def restore(self):
        if not self.undo: return messagebox.showinfo('Undo','No moves to undo in this session. Copies are never deleted.')
        if not messagebox.askyesno('Restore original paths?',f'Undo all {len(self.undo)} moves from this session? Changes and collisions are skipped.',default='no'): return
        def task():
            with newlog('restore') as out:
                for i in reversed(range(len(self.undo))):
                    r,sig=self.undo[i]
                    record(out,source=r.dst,target=r.src,status='planned')
                    try:
                        r.result=reverse(r,sig); self.undo.pop(i)
                    except Exception as e: r.reason=str(e); r.result='Undo skipped'
                    record(out,source=r.dst,target=r.src,result=r.result,detail=r.reason)
            self.rows=[]
            return f'Undo complete. {len(self.undo)} unrestored. Preview again for current paths.'
        self.work(task)

if __name__=='__main__':
    win=tk.Tk()
    App(win)
    win.mainloop()
