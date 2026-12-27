"""Offline Windows file and project organizer. Python 3.10+, standard library."""
from pathlib import Path
from dataclasses import dataclass
import sys
if sys.flags.isolated:
    sys.path.append(str(Path(__file__).resolve().parent))
import receipts, creative, volumes, weekly, selection, duplicates, drive_transfer, transfer_recovery, storage, dashboard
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

def ensure(p,create=False,journal=None):
    for part in [*reversed(p.parents),p]:
        if part==Path(part.anchor): continue
        try: st=part.lstat()
        except FileNotFoundError:
            if not create: raise
            key=journal.plan("mkdir",part) if journal else None
            part.mkdir()
            if journal: journal.finish(key,folder_id(part))
            st=part.lstat()
        if not stat.S_ISDIR(st.st_mode) or unsafe(st): raise ValueError('Unsafe directory: '+str(part))

def stamp(p):
    st=p.lstat()
    if unsafe(st) or not stat.S_ISREG(st.st_mode) or st.st_nlink!=1: raise ValueError('Linked, offline or protected file')
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)

def digest(p,cancel=None):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):
            if cancel is not None: duplicates.checkpoint(cancel)
            h.update(block)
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
    volume:str=''
    @property
    def dst(self): return self.root/self.folder/self.src.name
    @property
    def status(self): return self.result or ('Ready' if self.folder else 'Review')

def folder_id(p):
    ensure(p)
    st=p.lstat()
    return (st.st_dev,st.st_ino)


def check_project(p):
    for parent in (p,*p.parents):
        if parent==Path(parent.anchor): break
        if parent.name.casefold() in creative.RESOURCES: raise ValueError('Select entire project instead')
        entries=list(parent.iterdir())
        if creative.boundary(entries) or any(e.name.casefold() in MARKERS for e in entries):
            raise ValueError(f'Project or companion files in {parent}. Use Copy project folder.')


def transfer(row,move,journal,project=False):
    if not project:
        if row.volume and (volumes.key(row.src)[0]!=row.volume or volumes.key(row.dst)[0]!=row.volume):
            raise ValueError('Drive changed since preview. Scan again.')
        ensure(row.src.parent)
        check_project(row.src.parent)
    if project and move:
        raise ValueError('Project folders are copy only')
    ensure(row.src.parent)
    if stamp(row.src)!=row.sig: raise ValueError('Source changed - rescan')
    sha=digest(row.src).hex()
    if not project and row.volume and volumes.key(row.src)[0]!=row.volume:
        raise ValueError('Source volume changed')
    base=row.parent if project else row.src.parent
    relative=row.dst.relative_to(base) if project else Path(row.src.name)
    recovery=base/'.LibrarySorter-Recovery'/journal.batch/relative
    key=journal.plan('move' if move else 'copy',row.dst,row.src,row.sig,sha,str(recovery) if not move else None)
    try:
        result=apply(row,move,journal,sha)
        if result=='Same bytes - skipped':
            journal.finish(key,stamp(row.dst),state='matched',detail=result)
            return result
        if result not in ('Moved','Verified copy'):
            journal.finish(key,state='skipped',detail=result)
            return result
        sig=stamp(row.dst)
        if move and (sig!=row.sig or digest(row.dst).hex()!=sha or stamp(row.dst)!=sig):
            raise ValueError('Destination changed during operation')
        journal.finish(key,sig,detail=result)
        return result
    except Exception as ex:
        journal.finish(key,row.sig,state='uncertain',detail=str(ex))
        raise


def restore_entry(entry):
    if entry['kind'] in ('drive_move','drive_copy'):
        return drive_transfer.restore(entry,sys.modules[__name__])
    target=Path(entry['target'])
    sig=tuple(json.loads(entry['signature']))
    if entry['kind']=='mkdir':
        if folder_id(target)!=sig: raise ValueError('Folder replaced')
        target.rmdir()  # Never recursive. A new file keeps the folder in place.
        return 'Removed empty folder'
    source=Path(entry['source'])
    ensure(target.parent)
    ensure(source.parent)
    if stamp(target)!=sig or digest(target).hex()!=entry['sha256'] or stamp(target)!=sig:
        raise ValueError('Changed or replaced destination')
    if entry['kind']=='move':
        rename_new(target,source)
        return 'Restored original path'
    if entry['kind']!='copy': raise ValueError('Unknown operation')
    original=stamp(source)
    if digest(source).hex()!=entry['sha256'] or stamp(source)!=original:
        raise ValueError('Original changed, keeping copy')
    # Retain a recoverable copy without allocating another file or deleting data.
    recovery=Path(entry['recovery'])
    ensure(recovery.parent,True)
    if stamp(target)!=sig: raise ValueError('Destination changed')
    rename_new(target,recovery)
    return 'Copy retained at '+str(recovery)


@dataclass
class ProjectFile:
    src:Path
    dst:Path
    sig:tuple
    parent:Path


def project_plan(source,parent):
    ensure(source); ensure(parent)
    target=parent/source.name
    if source==Path(source.anchor) or parent.is_relative_to(source) or target==source:
        raise ValueError('Choose a separate destination outside the source tree')
    if any(blocked(part) for part in source.parts[1:]+parent.parts[1:]):
        raise ValueError('Use local folders outside protected or synced paths')
    if os.path.lexists(target): raise ValueError('Project destination already exists. No merging.')
    dirs=[]; files=[]; stack=[source]
    while stack:
        p=stack.pop()
        ensure(p)
        dirs.append((p,folder_id(p)))
        for f in sorted(p.iterdir()):
            st=f.lstat()
            if unsafe(st) or blocked(f.name) or f.name.casefold() in MARKERS:
                raise ValueError('Unsafe or excluded project entry. No partial selection: '+str(f))
            if stat.S_ISDIR(st.st_mode): stack.append(f)
            else: files.append(ProjectFile(f,target/f.relative_to(source),stamp(f),parent))
    if not files: raise ValueError('No files in project')
    return target,dirs,files,(folder_id(parent),volumes.key(parent)[0],volumes.key(source)[0])


def copy_project(source,parent,plan,progress=lambda msg:None):
    target,dirs,files,parent_id=plan
    def unchanged():
        return (folder_id(parent),volumes.key(parent)[0],volumes.key(source)[0])==parent_id
    if project_plan(source,parent)!=plan: raise ValueError('Project changed. Preview again.')
    if shutil.disk_usage(parent).free<sum(f.sig[2] for f in files)+1024**3:
        raise ValueError('Keep 1 GiB free')
    with receipts.Receipt(logdir(),'PROJECT') as journal:
        for p,identity in dirs:
            if not unchanged() or folder_id(p)!=identity:
                raise ValueError('Project folder or drive changed')
            dst=target/p.relative_to(source)
            ensure(dst.parent)
            key=journal.plan('mkdir',dst)
            dst.mkdir()
            journal.finish(key,folder_id(dst))
        for i,row in enumerate(files,1):
            if not unchanged(): raise ValueError('Destination drive changed')
            progress(f'Project copy {i}/{len(files)}')
            if transfer(row,False,journal,True)!='Verified copy':
                raise ValueError('Unexpected conflict. Review partial copy in Receipts.')
    return f'Copied {len(files)} files. Check external links in the copied project.'


def suggestion(f,sig):
    if not sig[2]: return '', 'Empty file'
    media=creative.MEDIA.get(f.suffix[1:].lower())
    if media: return media,'Media type - check linked projects before moving'
    return classify(str(f.with_suffix('')))


def existing_signature(path):
    ensure(path.parent)
    return stamp(path)


def project_reason(entries):
    if creative.boundary(entries): return 'project or companion files - use Copy project folder'
    if any(x.name.casefold() in MARKERS or x.suffix.lower() in {
            '.sln','.uproject','.prproj','.csproj','.aep','.blend','.py','.java','.cpp','.gitignore'}
            for x in entries): return 'project'
    return ''


def selectable_children(p):
    ensure(p)
    library=Path(p.anchor)/'Library'
    if p==HERE or p==Path(p.anchor) or any(blocked(x) for x in p.parts[1:]) or (
            p.is_relative_to(library) and not p.is_relative_to(library/'00_Inbox')):
        raise ValueError('Protected folder')
    check_project(p)
    entries=list(p.iterdir())
    reason=project_reason(entries)
    if reason: raise ValueError(reason)
    children=[]
    for f in entries:
        if f in (HERE,library) or blocked(f.name) or f.name.startswith('~'): continue
        try: info=f.lstat()
        except OSError: continue
        if stat.S_ISDIR(info.st_mode) and not unsafe(info): children.append(f)
    return sorted(children,key=lambda f:f.name.casefold())


def scan(pairs,progress=lambda msg:None,index=None,scope=None,mounts=None,cancel=None):
    rows=[]; notes=[]; seen=set()
    for top,root in pairs:
        try:
            ensure(top)
            uid=volumes.key(top)[0]
            if mounts is not None and mounts.get(uid)!=Path(top.anchor): raise ValueError("Drive changed")
            if index and index.by_root.get(Path(top.anchor))!=uid: raise ValueError("Drive changed")
            if top==HERE or top==Path(top.anchor) or any(blocked(x) for x in top.parts[1:]) or (top.is_relative_to(root) and not top.is_relative_to(root/'00_Inbox')):
                raise ValueError('Choose a local folder outside Library or its Inbox')
            if scope and scope.state(uid,top.relative_to(top.anchor))=='off': continue
            check_project(top)
            for ancestor in top.parents:
                if ancestor==Path(top.anchor): break
                if any((ancestor/m).exists() for m in MARKERS): raise ValueError('Inside project')
        except (OSError,ValueError) as ex:
            notes.append(str(top)+' | '+str(ex)); continue
        stack=[top]
        while stack:
            duplicates.checkpoint(cancel)
            p=stack.pop()
            if p in seen: continue
            seen.add(p)
            if len(seen)%100==0: progress(f'{len(seen):,} folders   /   {len(rows):,} files')
            try:
                ensure(p)
                entries=list(p.iterdir())
                reason=project_reason(entries)
                if reason:
                    notes.append(str(p)+' | '+reason); continue
                include_files=not scope or scope.included(uid,p.relative_to(p.anchor))
                for f in entries:
                    duplicates.checkpoint(cancel)
                    try:
                        if f==HERE or f==root or f.name.startswith('~'): continue
                        st=f.lstat()
                        if stat.S_ISDIR(st.st_mode):
                            if blocked(f.name) or unsafe(st): notes.append(str(f)+' | excluded folder')
                            elif not scope or scope.state(uid,f.relative_to(f.anchor))!='off': stack.append(f)
                        elif include_files and (f.suffix[1:].lower() in DOCS or f.suffix[1:].lower() in creative.MEDIA):
                            sig=stamp(f)
                            match=index.lookup(f,sig,suggestion,existing_signature) if index else suggestion(f,sig)
                            if match is not None:
                                rows.append(Row(f,root,sig,*match,volume=uid))
                    except (ValueError,OSError) as e: notes.append(str(f)+' | '+str(e))
            except (ValueError,OSError) as e: notes.append(str(p)+' | '+str(e))
    return sorted(rows,key=lambda r:str(r.src).casefold()),notes

def rename_new(a,b):
    if os.name!='nt': raise OSError('Moves require Windows')
    os.rename(a,b) # Windows refuses an existing destination.

def apply(row,move=False,journal=None,sha=None):
    if isinstance(row,ProjectFile) and move: raise ValueError('Cannot move individual project assets')
    if not isinstance(row,ProjectFile) and row.folder not in DIRS: raise ValueError('Invalid destination')
    a,b=row.src,row.dst
    ensure(a.parent)
    if stamp(a)!=row.sig: raise ValueError('Source changed - rescan')
    ensure(b.parent,True,journal)
    if a==b: return 'Already filed'
    if not isinstance(row,ProjectFile) and (a.anchor!=b.anchor or b.parent.stat().st_dev!=row.sig[0]): raise ValueError('Drive changed')
    try: b.lstat()
    except FileNotFoundError: pass
    else:
        if stamp(b)[2]==row.sig[2] and (sha or digest(a).hex())==digest(b).hex(): return 'Same bytes - skipped'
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
    if stamp(a)!=row.sig or (sha or digest(a).hex())!=digest(b).hex(): raise ValueError('Verification failed - inspect copy')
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

def newlog(prefix,directory=None):
    return ((directory or logdir())/(prefix+'-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]+'.jsonl')).open('x',encoding='utf8')

def record(log,**args):
    log.write(json.dumps(args,default=str,ensure_ascii=False)+'\n')
    log.flush()

def duplicate_scan(paths,directory,include_targets,progress=lambda msg:None,cancel=None):
    duplicates.checkpoint(cancel)
    mounts=volumes.online()
    offline={uid for uid,_ in paths if uid not in mounts}
    pairs=[(volumes.resolve(uid,rel,mounts),mounts[uid]/'Library')
           for uid,rel in paths if uid in mounts]
    rows,notes=scan(pairs,progress,scope=selection.Scope.load(directory),mounts=mounts,cancel=cancel)
    if include_targets:
        files=duplicates.candidates(rows,directory,mounts,existing_signature,notes,offline,cancel)
    else:
        files=[duplicates.File(r.src,r.volume,r.sig) for r in rows]
    hasher=digest if cancel is None else lambda path:digest(path,cancel)
    groups=duplicates.compare(files,existing_signature,hasher,notes,progress,cancel)
    duplicates.checkpoint(cancel)
    excess=sum(g.excess for g in groups)
    with newlog('duplicates',directory) as out:
        record(out,candidates=len(files),groups=len(groups),extra_bytes=excess,
               offline=sorted(offline),include_targets=include_targets,notes=len(notes))
        for group in groups:
            record(out,sha256=group.sha256,extra_bytes=group.excess,
                   files=[dict(path=f.path,volume=f.uid,size=f.size,recorded=f.recorded)
                          for f in group.files])
        for note in notes: record(out,excluded=note)
    summary=(f'{len(groups)} duplicate groups · {len(files):,} paths · {len(offline)} offline volumes · '
             f'{len(notes)} exclusions or warnings. See Reports. Extra bytes count all but one file per group, including intentional backups.')
    return groups,summary


def setup(roots):
    count=0
    with receipts.Receipt(logdir(),"FOLDERS") as journal, newlog("folders") as log:
        for root in roots:
            for d in DIRS:
                p=root/d
                try:
                    existed=p.exists()
                    ensure(p,True,journal)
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
        self.w=w; w.title('Library  /  Library Sorter')
        w.geometry(f'{min(1180,w.winfo_screenwidth()-40)}x{min(740,w.winfo_screenheight()-85)}'); w.minsize(915,560); w.configure(bg='#f3f5f6')
        self.rows=[]; self.paths=weekly.sources(logdir(),defaults()); self.busy=False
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
        ttk.Label(f,text='Library Sorter',font=('Segoe UI',16,'bold')).pack(side='left',padx=(0,10))
        self.dashboard_button=ttk.Button(f,text='Storage',style='Accent.TButton',command=lambda:None if self.busy else self.storage_overview())
        self.dashboard_button.pack(side='left',padx=(0,6))
        button(f,'Create Library folders',self.make)
        button(f,'Copy project folder...',self.project)
        button(f,'Reports',lambda:os.startfile(logdir()))
        button(f,'Drives & archives',self.archives)
        f=band()
        self.sources=tk.Listbox(f,height=4,selectmode='extended',exportselection=False,font=('Segoe UI',10),relief='flat')
        self.sources.pack(side='left',expand=True,fill='both')
        sb=ttk.Scrollbar(f,command=self.sources.yview); sb.pack(side='left',fill='y')
        self.sources.config(yscrollcommand=sb.set)
        self.listpaths()
        button(f,'Add folder',self.add)
        button(f,'Remove',self.remove)
        button(f,'Scan folders…',self.pick_scope)
        button(f,'1   Preview sort',self.preview,True)
        f=band()
        self.full=tk.BooleanVar(value=False)
        ttk.Checkbutton(f,text='Full preview (include filed copies)',variable=self.full).pack(side='left')
        button(f,'Choose files by folder…',self.pick_batch)
        self.stop_scan=threading.Event()
        self.duplicate_button=ttk.Button(f,text='Find duplicates…',command=lambda:None if self.busy else self.find_duplicates())
        self.duplicate_button.pack(side='left',padx=(0,6))
        button(f,'Transfer folder…',self.drive_folder)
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
        for col,title,width in zip(tree['columns'],('File?','Status','File','Destination folder','Reason'),(58,145,280,395,230)):
            tree.heading(col,text=title,anchor='w'); tree.column(col,width=width,minwidth=46,stretch=col in ('file','folder'))
        tree.tag_configure('Review',foreground='#965522'); tree.tag_configure('checked',background='#d5f2e9')
        y=ttk.Scrollbar(f,command=tree.yview); x=ttk.Scrollbar(f,command=tree.xview,orient='horizontal')
        tree.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        tree.grid(row=0,column=0,sticky='news'); y.grid(row=0,column=1,sticky='ns'); x.grid(row=1,column=0,sticky='ew')
        f.columnconfigure(0,weight=1); f.rowconfigure(0,weight=1)
        tree.bind('<ButtonRelease-1>',self.toggle)
        tree.bind('<space>',self.toggle)
        tree.bind('<<TreeviewSelect>>',self.detail)
        self.detailtext=tk.StringVar(value='Select a file to see its full path. Click the first column to check it.')
        ttk.Label(band(),textvariable=self.detailtext,wraplength=890,justify='left').pack(side='left')
        self.count=tk.StringVar()
        ttk.Label(band(),textvariable=self.count,font=('Segoe UI',10,'bold')).pack(side='left')
        f=band()
        button(f,'2   Copy checked + verify',lambda:self.run(False),True)
        button(f,'Move checked instead...',lambda:self.run(True))
        button(f,'Receipts & undo...',self.restore)
        button(f,'Recovery…',self.recoveries)
        self.transfer_window=None
        self.status=tk.StringVar(value='Review the source list above, then preview.')
        ttk.Label(band(),textvariable=self.status,foreground='#00645b',wraplength=920).pack(side='left')
        w.protocol('WM_DELETE_WINDOW',self.close)
        w.after(120,self.poll)
        w.after(300,lambda:self.recoveries(True))
    def close(self):
        if self.busy: return messagebox.showinfo('Working','Wait for the current operation to finish.')
        self.w.destroy()
    def listpaths(self):
        self.sources.delete(0,'end')
        mounts=volumes.online()
        scope=selection.Scope.load(logdir())
        for uid,rel in self.paths:
            root=mounts.get(uid)
            label=str(root/rel) if root else f'Offline [{uid[-8:]}]   {rel}'
            prefix={'on':'','partial':'[Mixed]  ','off':'[Skipped]  '}[scope.state(uid,Path(rel))]
            self.sources.insert('end',prefix+label)
        self.rows=[]
        if hasattr(self,'tree'): self.show()
    def add(self):
        val=filedialog.askdirectory(mustexist=True)
        if not val: return
        p=Path(val)
        try:
            if p==Path(p.anchor): raise ValueError('Choose a folder inside a local drive.')
            ensure(p)
            choice=volumes.key(p)
        except (ValueError,OSError) as ex: return messagebox.showerror('Source',str(ex))
        if choice not in self.paths:
            self.paths.append(choice)
            weekly.save(logdir(),self.paths)
            self.listpaths()
    def remove(self):
        for i in reversed(self.sources.curselection()): self.paths.pop(i)
        weekly.save(logdir(),self.paths)
        self.listpaths()
    def pick_scope(self):
        if not self.paths: return messagebox.showinfo('Sources','Add a folder first.')
        selection.FolderPicker(self.w,self.paths,logdir(),selectable_children,self.listpaths)
    def pick_batch(self):
        batch=selection.Batch(self.rows)
        if not batch.files: return messagebox.showinfo('Transfer','Preview and assign destinations to files first.')
        def changed():
            self.query.set('')
            self.mode.set('Checked' if batch.chosen else 'All')
        selection.TransferPicker(self.w,batch,changed)
    def archives(self):
        box=tk.Toplevel(self.w); box.title('Drives and archives'); box.transient(self.w)
        q=tk.StringVar()
        bar=ttk.Frame(box); bar.pack(fill='x',padx=12,pady=8)
        ttk.Label(bar,text='Search recorded paths').pack(side='left')
        search=ttk.Entry(bar,textvariable=q,width=42); search.pack(side='left',padx=8)
        view=tk.Text(box,width=100,height=24,wrap='word')
        view.pack(fill='both',expand=True,padx=12,pady=6)
        def refresh(*_):
            drives,mounts,results=weekly.catalog(logdir(),q.get())
            view.config(state='normal'); view.delete('1.0','end')
            for d in drives:
                uid=d['uid']
                status=str(mounts[uid]) if uid in mounts else 'Offline, last mounted at '+d['mount']
                seen=time.strftime('%Y-%m-%d %H:%M',time.localtime(d['seen']))
                view.insert('end',f'{uid}   {status}   Seen {seen}\n')
            view.insert('end','\nLast recorded locations, up to 500 matches. Online means drive detected, file not rechecked.\n\n')
            for uid,path,batch in results:
                state='Online' if uid in mounts else 'Offline'
                view.insert('end',f'{state} [{uid[-8:]}]   {path}\n{batch}\n\n')
            view.config(state='disabled')
        ttk.Button(bar,text='Search / refresh',command=refresh).pack(side='left')
        search.bind('<Return>',refresh); refresh()
        box.grab_set()
    def storage_overview(self):
        if self.busy: return
        cancel=threading.Event()
        paths=list(self.paths)
        self.dashboard_button.configure(text='Stop scan',command=cancel.set)
        self.work(lambda:storage.collect(logdir(),paths,sys.modules[__name__],self.progress,cancel),'dashboard')

    def find_duplicates(self):
        decision=messagebox.askyesnocancel('Compare duplicates',
            'Also check previously recorded destinations on connected drives, including project copies outside the selected folders?\n\nYes includes recorded destinations. No compares selected sources only. This scan reads file contents and writes a local report. It does not change your files.',default='no')
        if decision is None: return
        paths=list(self.paths)
        self.stop_scan.clear()
        self.duplicate_button.configure(text='Cancel scan',command=self.stop_scan.set)
        self.work(lambda:duplicate_scan(paths,logdir(),decision,self.progress,self.stop_scan),'duplicates')

    def duplicate_review(self,result):
        groups,summary=result
        def updated():
            self.query.set('')
            self.mode.set('Checked' if any(r.checked for r in self.rows) else 'All')
            self.show()
        if groups:
            duplicates.Review(self.w,groups,self.rows,summary,updated)
        else:
            messagebox.showinfo('Duplicate scan',summary)

    def work(self,fn,event='done'):
        self.busy=True; self.status.set('Working...'); self.w.configure(cursor='watch')
        def worker():
            try: self.events.put((event,fn()))
            except duplicates.Cancelled: self.events.put(('done','Scan cancelled. Checks unchanged.'))
            except Exception as ex: self.events.put(('error',str(ex)))
        threading.Thread(target=worker).start()
    def poll(self):
        while not self.events.empty():
            k,msg=self.events.get()
            if k=='dashboard': self.status.set('Storage overview ready. Preview checks preserved.')
            elif k!='drive_plan': self.status.set(msg[1] if k=='duplicates' else msg)
            if k=='progress': continue
            if self.transfer_window is not None:
                self.transfer_window.destroy()
                self.transfer_window=None
            self.dashboard_button.configure(text='Storage',command=lambda:None if self.busy else self.storage_overview())
            self.duplicate_button.configure(text='Find duplicates…',command=lambda:None if self.busy else self.find_duplicates())
            self.busy=False; self.w.configure(cursor=''); self.show()
            if k=='drive_plan': self.confirm_drive(msg)
            if k=='duplicates': self.duplicate_review(msg)
            if k=='dashboard': dashboard.Dashboard(self.w,msg,self.storage_overview)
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
        self.listpaths()
        full=self.full.get()
        def task():
            with weekly.Index(logdir(),full) as index:
                pairs=[(volumes.resolve(uid,rel,index.mounts),index.mounts[uid]/'Library')
                       for uid,rel in self.paths if uid in index.mounts]
                offline=len(self.paths)-len(pairs)
                rows,notes=scan(pairs,self.progress,index,selection.Scope.load(logdir()))
                for uid,rel in self.paths:
                    if uid not in index.mounts: notes.append(f'Offline volume {uid} | {rel}')
            storage.capacities(logdir(),index.mounts,int(time.time()),notes)
            self.rows=rows
            with newlog('preview') as out:
                for n in notes: record(out,excluded=n)
                for r in rows: record(out,source=r.src,suggestion=r.dst if r.folder else None,reason=r.reason)
            return f'{index.new} new, {index.changed} changed, {index.cached} cached, {index.filed} already filed, {offline} offline sources. {len(notes)} notes in Reports.'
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
        sizes='     '.join(f'{drive.drive}  {sum(r.sig[2] for r in checked if r.root==drive)/1048576:,.1f} MiB' for drive in sorted({r.root for r in checked}))
        self.count.set(f'{len(self.rows):,} files    /    {len(self.tree.get_children()):,} visible    /    {sum(r.status=="Review" for r in self.rows):,} need review    /    {len(checked):,} checked       {sizes}')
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
        if not chosen: return messagebox.showinfo('Select rows','Select one or more file names. Use Ctrl or Shift to select a group.')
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
        if not batch: return messagebox.showinfo('No checked files','Check at least one suggested or manually assigned document first.')
        if move and any(r.src.suffix.lower()[1:] in creative.MEDIA for r in batch):
            if not messagebox.askyesno('Standalone media only','Moving linked assets can break projects. Have you verified every selected media file is independent?',default='no'): return
        self.query.set(''); self.mode.set('Checked')
        action='MOVE' if move else 'COPY'
        note='Original paths will disappear. Links may break. Confirm you have a backup. Undo uses a saved receipt.' if move else 'Originals stay in place. Copies use additional space. No automatic cleanup.'
        if not messagebox.askyesno(action+' checked files?',f'{action} all {len(batch)} checked files on their current drives?\n\n{note}\n\nExisting names are skipped. Close open files first.',default='no'): return
        self.mode.set('All')
        def task():
            ok=0
            with receipts.Receipt(logdir(),action) as journal, newlog(action) as out:
                for i,r in enumerate(batch):
                    self.progress(f'{action}    {i+1} / {len(batch)}    {r.src.name}')
                    record(out,action=action,source=r.src,target=r.dst,status='planned')
                    try:
                        r.result=transfer(r,move,journal)
                        ok+=r.result in ('Moved','Verified copy')
                    except Exception as ex: r.result='Error'; r.reason=str(ex)
                    r.checked=False
                    record(out,source=r.src,target=r.dst,result=r.result,detail=r.reason)
            return f'{action} complete. {ok} successful, {len(batch)-ok} skipped or failed. See Results and Reports.'
        self.work(task)
    def recoveries(self,startup=False):
        if self.busy: return
        jobs=transfer_recovery.pending(logdir())
        if not jobs:
            if not startup: messagebox.showinfo('Recovery','No interrupted 01.07 folder transfers.')
            return
        box=tk.Toplevel(self.w)
        box.title('Interrupted folder transfers')
        box.transient(self.w)
        ttk.Label(box,text='Reconnect both drives, then select a receipt. Nothing resumes automatically.\nUse Receipts & undo for rollback after publication.',justify='left').pack(anchor='w',padx=14,pady=10)
        listing=tk.Listbox(box,width=88,height=8,exportselection=False)
        listing.pack(fill='both',expand=True,padx=14)
        details=tk.StringVar()
        ttk.Label(box,textvariable=details,wraplength=660,justify='left').pack(anchor='w',padx=14,pady=12)
        for job in jobs:
            listing.insert('end',f"{job['batch']}    {job['phase']}    {Path(job['source']).name}")
        def select(*_):
            if not listing.curselection(): return
            job=jobs[listing.curselection()[0]]
            mounts=volumes.online()
            missing=[uid for uid in (job['src_vol'],job['dst_vol']) if uid not in mounts]
            state='Offline: '+', '.join(missing) if missing else 'Both volumes detected'
            details.set(f"{state}\nRecorded source: {job['source']}\nRecorded destination: {job['target']}\n{job['detail'] or ''}")
        def resume():
            if not listing.curselection(): return
            job=jobs[listing.curselection()[0]]
            select()
            move=job['kind']=='drive_move'
            if move and not messagebox.askyesno('Resume verified move?',
                    f"{job['batch']}\n{job['source']}\n→ {job['target']}\nResume this move and remove remaining originals only after verification? Check your backup first.",
                    default='no',parent=box): return
            box.destroy()
            self.rows=[]
            self.start_transfer(lambda progress:transfer_recovery.resume(
                logdir(),job['batch'],sys.modules[__name__],progress,confirm_move=move))
        listing.bind('<<ListboxSelect>>',select)
        listing.selection_set(0)
        select()
        bar=ttk.Frame(box)
        bar.pack(fill='x',padx=14,pady=12)
        ttk.Button(bar,text='Refresh drives',command=select).pack(side='left')
        ttk.Button(bar,text='Resume selected…',command=resume).pack(side='left',padx=8)
        ttk.Button(bar,text='Later',command=box.destroy).pack(side='right')
        box.bind('<Escape>',lambda _:box.destroy())
        box.grab_set()

    def start_transfer(self,operation):
        box=tk.Toplevel(self.w)
        self.transfer_window=box
        box.title('Verified folder transfer')
        box.transient(self.w)
        ttk.Label(box,textvariable=self.status,width=68,wraplength=510).pack(padx=18,pady=14)
        ttk.Label(box,text='Pause and stop take effect between file operations. Keep both drives connected until the transfer stops.',wraplength=510).pack(padx=18)
        bar=ttk.Frame(box)
        bar.pack(fill='x',padx=18,pady=14)
        control=transfer_recovery.Controls(self.progress)
        def toggle():
            if control.go.is_set():
                control.pause()
                pause.config(text='Resume')
                self.status.set('Pausing at the next safe boundary…')
            else:
                control.resume()
                pause.config(text='Pause')
                self.status.set('Resuming…')
        def stop():
            control.cancel()
            pause.config(state='disabled')
            cancel.config(state='disabled')
            self.status.set('Stopping at the next safe boundary…')
        pause=ttk.Button(bar,text='Pause',command=toggle)
        pause.pack(side='left')
        cancel=ttk.Button(bar,text='Stop and save',command=stop)
        cancel.pack(side='right')
        box.protocol('WM_DELETE_WINDOW',stop)
        box.grab_set()
        self.work(lambda:operation(control))

    def drive_folder(self):
        raw=filedialog.askdirectory(title='Choose one complete folder to transfer',mustexist=True)
        if not raw: return
        dest=filedialog.askdirectory(title='Choose a parent folder on a different local drive',mustexist=True)
        if not dest: return
        source,parent=Path(raw),Path(dest)
        self.work(lambda:drive_transfer.plan(source,parent,sys.modules[__name__]),'drive_plan')

    def confirm_drive(self,item):
        self.status.set('Folder preview ready. No files changed.')
        box=tk.Toplevel(self.w)
        box.title('Transfer whole folder')
        box.transient(self.w)
        box.geometry(f'{min(820,self.w.winfo_screenwidth()-50)}x{min(580,self.w.winfo_screenheight()-80)}')
        ttk.Label(box,text=f'{item.source}\n→ {item.target}',wraplength=730).pack(anchor='w',padx=15,pady=10)
        ttk.Label(box,text=f'{len(item.files):,} files · {len(item.dirs):,} folders · {duplicates.size_text(item.size)} · Includes files outside weekly selections').pack(anchor='w',padx=15)
        area=ttk.Frame(box)
        area.pack(fill='both',expand=True,padx=15,pady=8)
        listing=tk.Listbox(area)
        scroll=ttk.Scrollbar(area,command=listing.yview)
        scroll.pack(side='right',fill='y')
        listing.configure(yscrollcommand=scroll.set)
        listing.pack(fill='both',expand=True)
        for rel,sig in item.files.items(): listing.insert('end',f'{duplicates.size_text(sig[2])}    {rel}')
        warning=('Project or companion files detected. Only Copy is available.' if item.copy_only else
                 'Move removes verified originals. Undo requires the unchanged destination and enough space on the original drive.')
        ttk.Label(box,text=warning+' Close editing apps first. External references may break. Back up important files. Only file contents and the folder tree are verified.',wraplength=730).pack(anchor='w',padx=15)
        bar=ttk.Frame(box)
        bar.pack(fill='x',padx=15,pady=12)
        def start(move):
            if move and not messagebox.askyesno('Remove originals after verification?',
                    f'Move {item.source} to {item.target}?\n\nAfter verification the source files will be removed. Keep an independent backup.',parent=box,default='no'): return
            box.destroy()
            self.rows=[]
            self.start_transfer(lambda progress:drive_transfer.execute(item,move,logdir(),sys.modules[__name__],progress))
        ttk.Button(bar,text='Copy and verify',command=lambda:start(False)).pack(side='left')
        if not item.copy_only:
            ttk.Button(bar,text='Move and verify…',command=lambda:start(True)).pack(side='left',padx=10)
        ttk.Button(bar,text='Cancel',command=box.destroy).pack(side='right')
        box.bind('<Escape>',lambda _:box.destroy())
        box.grab_set()

    def project(self):
        src=filedialog.askdirectory(title='Choose the complete project folder',mustexist=True)
        if not src: return
        dest=filedialog.askdirectory(title='Choose a parent folder for the new copy',mustexist=True)
        if not dest: return
        src,parent=Path(src),Path(dest)
        try: plan=project_plan(src,parent)
        except (ValueError,OSError) as ex: return messagebox.showerror('Cannot copy project',str(ex))
        target,dirs,files,parent_id=plan
        if messagebox.askyesno('Copy entire project?',f'{src}\n→ {target}\n\n{len(files)} files, {len(dirs)} folders, {sum(f.sig[2] for f in files)/1048576:,.1f} MiB. Includes all file types. Close editing apps first. External links and absolute paths are not rewritten. Keep the original.',default='no'):
            self.work(lambda:copy_project(src,parent,plan,self.progress))

    def restore(self):
        rows=receipts.history(logdir())
        if not rows: return messagebox.showinfo('Receipts','No recorded operations yet.')
        box=tk.Toplevel(self.w); box.title('Operation receipts'); box.transient(self.w)
        ttk.Label(box,text='Newest first    /    counts include folders. Review interrupted entries manually in Reports.').pack(pady=10)
        listing=tk.Listbox(box,width=96,height=12,exportselection=False)
        listing.pack(padx=15)
        for r in rows:
            listing.insert('end',f"{r['batch']}    {r['ready']} pending    {r['restored']} undone    {r['uncertain']} uncertain")
        def accept():
            if not listing.curselection(): return
            batch=rows[listing.curselection()[0]]['batch']
            if not messagebox.askyesno('Undo receipt?',batch+'\nRestore moves and relocate verified copies to .LibrarySorter-Recovery. Folder transfers require both drives, unchanged contents and space for restoration. Copies still occupy space. Changes and collisions are skipped.',parent=box,default='no'): return
            box.destroy()
            def task():
                done,skip=receipts.undo(logdir(),batch,restore_entry)
                self.rows=[]
                return f'{done} undone, {skip} skipped. See Reports for details and recovery paths.'
            self.work(task)
        def inspect():
            if not listing.curselection(): return
            batch=rows[listing.curselection()[0]]['batch']
            db=receipts.connect(logdir())
            try: receipts.export(db,logdir(),batch)
            finally: db.close()
            import subprocess
            subprocess.Popen(['notepad.exe',str(logdir()/(batch+'.jsonl'))])
        controls=ttk.Frame(box); controls.pack(pady=12)
        ttk.Button(controls,text='View receipt',command=inspect).pack(side='left',padx=5)
        ttk.Button(controls,text='Undo selected receipt',command=accept).pack(side='left',padx=5)
        box.grab_set()

if __name__=='__main__':
    win=tk.Tk()
    App(win)
    win.mainloop()
