"""Offline Windows file and project organizer. Python 3.10+, standard library."""
from pathlib import Path
from dataclasses import dataclass
import sys
if sys.flags.isolated:
    sys.path.append(str(Path(__file__).resolve().parent))
import destinations, cleanup, phone, dependency_map, pipelines, media_metadata, timeline
import dependency_guard
import desktop, filing_rules, transfer_plan, live_transfer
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
    rule_match:bool=False
    event:Path|None=None
    pipeline:str=''
    hold:str=''
    media:media_metadata.Capture|None=None
    naming:timeline.Name|None=None
    partner:Path|None=None
    partner_sig:tuple|None=None
    still:media_metadata.Capture|None=None
    origin:Path|None=None
    operation:str=''
    link:destinations.Link|None=None
    @property
    def destination(self): return self.link.directory(self) if self.link else self.root/self.folder
    @property
    def dst(self): return self.destination/(self.naming.filename(self) if self.naming else self.src.name)
    @property
    def status(self): return self.result or self.hold or ('Ready' if self.folder else 'Review')

def folder_id(p):
    ensure(p)
    st=p.lstat()
    return (st.st_dev,st.st_ino)


def check_project(p,phone_row=None,phone_scan=False):
    reason=dependency_guard.folder_reason(p)
    if reason: raise ValueError(reason+' · keep dependent files together')
    for parent in (p,*p.parents):
        if parent==Path(parent.anchor): break
        personal=phone_scan or phone_row is not None
        if parent.name.casefold() in creative.RESOURCES and not (personal and parent.name.casefold()=='dcim'): raise ValueError('Select entire project instead')
        entries=list(parent.iterdir())
        if dependency_guard.boundary(entries):
            raise ValueError('Project or application marker in '+str(parent))
        if personal:
            entries,partners,hidden=phone.inspect(entries)
            if parent==p and phone_row is not None:
                if phone_row.src in hidden or partners.get(phone_row.src)!=phone_row.partner:
                    raise ValueError('Phone companions changed. Scan again.')
                if phone_row.partner and existing_signature(phone_row.partner)!=phone_row.partner_sig:
                    raise ValueError('Live Photo companion changed. Scan again.')
        if parent==p and project_reason(entries):
            raise ValueError('Project in '+str(parent))
        if creative.boundary(entries) or any(e.name.casefold() in MARKERS for e in entries):
            raise ValueError(f'Project or companion files in {parent}. Use Copy project folder.')


def transfer(row,move,journal,project=False,*,before_copy=None):
    if not project:
        if row.volume and (volumes.key(row.src)[0]!=row.volume or volumes.key(row.dst)[0]!=row.volume):
            raise ValueError('Drive changed since preview. Scan again.')
        ensure(row.src.parent)
        if row.link:
            destinations.validate(row.link,row,sys.modules[__name__],journal.db)
        if row.partner and (move or not phone.valid(row)):
            raise ValueError('Live Photo pairs require a verified Phone copy')
        if row.pipeline==cleanup.MODE:
            why=cleanup.pending(row.src,row.sig)
            if why: raise ValueError(why)
        check_project(row.src.parent,row if row.pipeline==phone.MODE else None)
    if project and move:
        raise ValueError('Project folders are copy only')
    ensure(row.src.parent)
    if stamp(row.src)!=row.sig: raise ValueError('Source changed - rescan')
    sha=digest(row.src).hex()
    if before_copy is not None: before_copy(sha)
    if not project and row.volume and volumes.key(row.src)[0]!=row.volume:
        raise ValueError('Source volume changed')
    base=row.parent if project else row.src.parent
    relative=row.dst.relative_to(base) if project else Path(row.src.name)
    recovery=base/'.LibrarySorter-Recovery'/journal.batch/relative
    if not project and row.naming:
        if row.hold or not pipelines.valid_event(row):
            raise ValueError('Invalid timeline destination')
        timeline.reserve(journal.db,row)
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
    if entry['kind']=='bin':
        import manual_bin
        if target.parent!=Path.home()/manual_bin.BIN or not manual_bin.personal(source.parent):
            raise ValueError('Unexpected bin or restore location')
        drive_transfer.vacant(source)
        rename_new(target,source)
        return 'Restored from Library Sorter bin'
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
    dirs,files=project_inventory(source,target,parent)
    return target,dirs,files,(folder_id(parent),volumes.key(parent)[0],volumes.key(source)[0])


def project_inventory(source,target,parent):
    if source==Path(source.anchor) or any(blocked(part) for part in source.parts[1:]):
        raise ValueError('Choose a local project folder outside protected or synced paths.')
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
    return dirs,files


def project_links(src,files):
    return dependency_map.inspect(src,{str(f.src.relative_to(src)):f.sig for f in files},sys.modules[__name__])


def copy_project(source,parent,plan,progress=lambda msg:None):
    target,dirs,files,parent_id=plan
    def unchanged():
        return (folder_id(parent),volumes.key(parent)[0],volumes.key(source)[0])==parent_id
    if project_plan(source,parent)!=plan: raise ValueError('Project changed. Preview again.')
    if shutil.disk_usage(parent).free<sum(f.sig[2] for f in files)+1024**3:
        raise ValueError('Keep 1 GiB free')
    with transfer_recovery.exclusive(logdir()),receipts.Receipt(logdir(),'PROJECT') as journal:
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
    if dependency_guard.boundary(entries): return 'application or repository dependency'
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


def scan(pairs,progress=lambda msg:None,index=None,scope=None,mounts=None,cancel=None,rules=None,coverage=None,config=None,*,observe=None,excluded=()):
    def mode_at(uid,path):
        if config:
            return next((config[uid,p] for p in (path,*path.parents) if (uid,p) in config),None)
    outputs={(l.uid,Path(l.target)) for l in destinations.links(index.db)} if index else set(excluded)
    rows=[]; notes=[]; seen=set()
    if rules is None: rules=getattr(index,"custom",())
    for top,root in pairs:
        try:
            ensure(top)
            uid=volumes.key(top)[0]
            if mounts is not None and mounts.get(uid)!=Path(top.anchor): raise ValueError("Drive changed")
            if index and index.by_root.get(Path(top.anchor))!=uid: raise ValueError("Drive changed")
            if top==HERE or top==Path(top.anchor) or any(blocked(x) for x in top.parts[1:]) or (top.is_relative_to(root) and not top.is_relative_to(root/'00_Inbox')):
                raise ValueError('Choose a local folder outside Library or its Inbox')
            if scope and scope.state(uid,top.relative_to(top.anchor))=='off': continue
            check_project(top,phone_scan=mode_at(uid,top)==phone.MODE)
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
            if outputs and any((uid,q.relative_to(q.anchor)) in outputs for q in (p,*p.parents)):
                notes.append(str(p)+' | saved destination excluded from scanning')
                continue
            seen.add(p)
            if len(seen)%100==0: progress(f'{len(seen):,} folders   /   {len(rows):,} files')
            try:
                ensure(p)
                protected=dependency_guard.folder_reason(p)
                if protected:
                    notes.append(str(p)+' | '+protected)
                    continue
                entries=list(p.iterdir())
                partners={}
                mode=mode_at(uid,p)
                loose=mode==cleanup.MODE
                if mode==phone.MODE:
                    checked,partners,hidden=phone.inspect(entries)
                    if hidden:
                        notes.append(f'{p} | {len(hidden)} edited phone assets left with AAE sidecars')
                        entries=[f for f in entries if f not in hidden]
                else:
                    checked=entries
                reason=project_reason(checked)
                if reason:
                    notes.append(str(p)+' | '+reason); continue
                if coverage is not None: coverage[uid,p]=len(entries)
                include_files=not scope or scope.included(uid,p.relative_to(p.anchor))
                for f in entries:
                    duplicates.checkpoint(cancel)
                    try:
                        if f==HERE or f==root or f.name.startswith('~'): continue
                        st=f.lstat()
                        if stat.S_ISDIR(st.st_mode):
                            if loose: continue
                            if blocked(f.name) or unsafe(st): notes.append(str(f)+' | excluded folder')
                            elif not scope or scope.state(uid,f.relative_to(f.anchor))!='off': stack.append(f)
                        elif include_files and (f.suffix[1:].lower() in DOCS or f.suffix[1:].lower() in creative.MEDIA or (loose and f.suffix[1:].lower() in cleanup.EXTRA)):
                            sig=stamp(f)
                            if observe is not None:
                                observe[f]=sig
                                continue
                            match=index.lookup(f,sig,suggestion,existing_signature) if index else suggestion(f,sig)
                            names=()
                            if match is not None and rules:
                                folder,why,names=filing_rules.decide(f,sig,match,rules,sys.modules[__name__])
                                if folder is None:
                                    notes.append(str(f)+' | excluded by '+why)
                                    continue
                                match=folder,why
                            if match is not None:
                                rows.append(Row(f,root,sig,*match,volume=uid,rule_match=bool(names),partner=partners.get(f)))
                    except (ValueError,OSError) as e:
                        if coverage is not None: coverage.pop((uid,p),None)
                        notes.append(str(f)+' | '+str(e))
            except (ValueError,OSError) as e:
                if coverage is not None: coverage.pop((uid,p),None)
                notes.append(str(p)+' | '+str(e))
    return sorted(rows,key=lambda r:str(r.src).casefold()),notes

def rename_new(a,b):
    if os.name!='nt': raise OSError('Moves require Windows')
    os.rename(a,b) # Windows refuses an existing destination.

def apply(row,move=False,journal=None,sha=None,meter=None):
    if isinstance(row,ProjectFile) and move: raise ValueError('Cannot move individual project assets')
    if not isinstance(row,ProjectFile):
        if row.partner and (move or not phone.valid(row)):
            raise ValueError('Live Photo pairs are copy only')
        if row.hold or ((row.naming or row.folder not in DIRS) and not pipelines.valid_event(row) and not phone.valid(row)):
            raise ValueError('Invalid destination or held file')
    a,b=row.src,row.dst
    ensure(a.parent)
    if stamp(a)!=row.sig: raise ValueError('Source changed - rescan')
    if not isinstance(row,ProjectFile) and row.link:
        if journal is None: raise ValueError('Saved folders require a receipt')
        destinations.validate(row.link,row,sys.modules[__name__],journal.db)
    ensure(b.parent,True,journal)
    if a==b: return 'Already filed'
    if not isinstance(row,ProjectFile) and (a.anchor!=b.anchor or b.parent.stat().st_dev!=row.sig[0]): raise ValueError('Drive changed')
    try: b.lstat()
    except FileNotFoundError: pass
    else:
        if stamp(b)[2]==row.sig[2] and (sha or digest(a).hex())==digest(b).hex(): return 'Same bytes - skipped'
        return 'Name conflict - skipped'
    if move:
        if dependency_guard.file_reason(a) or dependency_guard.live_reason(a.parent):
            raise ValueError('Application or project dependency. Move blocked.')
        rename_new(a,b)
        return 'Moved'
    if shutil.disk_usage(b.parent).free < row.sig[2]+1024**3: raise ValueError('Keep 1 GiB free')
    if meter is not None:
        meter.start_file(row.sig[2])
        live_transfer.copy_bytes(a,b,meter.chunk)
        meter.end_file()
    elif os.name=='nt':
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
    with transfer_recovery.exclusive(logdir()),receipts.Receipt(logdir(),"FOLDERS") as journal, newlog("folders") as log:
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

def build_preview(paths,progress,cancel=None,automatic=True,full=False):
    settings=weekly.snapshot(logdir()) if automatic else None
    with weekly.Index(logdir(),full) as index:
        pairs=[(volumes.resolve(uid,rel,index.mounts),index.mounts[uid]/'Library')
               for uid,rel in paths if uid in index.mounts]
        offline=len(paths)-len(pairs)
        config=pipelines.sources(paths,index.mounts,pipelines.load(logdir())) if automatic else None
        rows,notes=scan(pairs,progress,index,selection.Scope.load(logdir()),cancel=cancel,config=config)
        media_metadata.enrich(rows,index.db,sys.modules[__name__],progress,cancel)
        for uid,rel in paths:
            if uid not in index.mounts: notes.append(f'Offline volume {uid} | {rel}')
    storage.capacities(logdir(),index.mounts,int(time.time()),notes)
    if automatic:
        pipelines.prepare(rows,config,logdir(),index.mounts,sys.modules[__name__],notes,progress,cancel)
        weekly.bind(rows,config,weekly.moves(logdir()))
        if settings!=weekly.snapshot(logdir()):
            raise ValueError('Settings changed during the scan. Run Organize my files again.')
    with newlog('organize' if automatic else 'preview') as out:
        record(out,preset=index.preset,automatic=automatic,filed=index.filed,offline=offline)
        for n in notes: record(out,excluded=n)
        for r in rows:
            record(out,source=r.src,suggestion=r.dst if r.folder else None,reason=r.reason,
                   pipeline=r.pipeline,operation=r.operation,origin=r.origin,checked=r.checked,status=r.status,event=r.event,
                   shooting_day=pipelines.shooting_day(r.media) if r.event else None,
                   media=vars(r.media) if r.media else None)
    duplicates.checkpoint(cancel)
    if automatic:
        return rows,settings,pipelines.summary(rows,index.filed,offline,notes)
    return rows,settings,f'{index.preset} · {index.new} new, {index.changed} changed, {index.cached} cached, {index.filed} already filed, {offline} offline sources. {len(notes)} notes in Reports.'


def execute_batch(batch,moving,settings,action,progress):
    planned=action=="WEEKLY"
    def task():
        with transfer_recovery.exclusive(logdir()):
            if settings is not None:
                if settings!=weekly.snapshot(logdir()):
                    raise ValueError('Filing settings changed. Run Organize my files again.')
                progress('Checking sources and destinations before starting…')
                weekly.preflight(batch,sys.modules[__name__],logdir())
            return execute()
    def execute():
        ok=0
        if planned:
            saved=weekly.moves(logdir())
            for r in batch:
                key=r.volume,r.origin.relative_to(r.origin.anchor)
                if (r.src in moving)!=(key in saved and not r.partner):
                    raise ValueError('Weekly actions changed. Run Organize my files again.')
        peers={r.src:r for r in batch if r.partner}
        with receipts.Receipt(logdir(),action) as journal, newlog(action) as out:
            for i,r in enumerate(batch):
                operation='MOVE' if r.src in moving else 'COPY'
                progress(f'{operation}    {i+1} / {len(batch)}    {r.src.name}')
                record(out,action=operation,source=r.src,target=r.dst,status='planned')
                try:
                    if r.partner:
                        peer=peers[r.partner]
                        if peer.result and peer.result!='Verified copy':
                            raise ValueError('Companion copy failed. Review the receipt.')
                        if not peer.result:
                            for item in (r,peer):
                                pipelines.check_target(item,sys.modules[__name__],None)
                                if item.hold:
                                    raise ValueError('Live Photo destination changed. Scan again.')
                    r.result=transfer(r,r.src in moving,journal)
                    ok+=r.result in ('Moved','Verified copy')
                except Exception as ex: r.result='Error'; r.reason=str(ex)
                r.checked=False
                record(out,action=operation,source=r.src,target=r.dst,result=r.result,detail=r.reason)
        return f'{action} complete. {ok} successful, {len(batch)-ok} skipped or failed. See Results and Reports.'
    return task()


class App(desktop.Workspace):
    def __init__(self,w):
        self.rows=[]
        self.paths=weekly.sources(logdir(),defaults())
        self.busy=False
        self.stop_scan=threading.Event()
        self.events=queue.Queue()
        self.build(w,sys.modules[__name__])

    def close(self):
        if 'analysis' in self.operations.jobs:
            return messagebox.showinfo('Operations','A background analysis is active. Finish or cancel it in Operations before closing.')
        if self.browser and self.browser.busy:
            return messagebox.showinfo('Archives','Finish or cancel indexing before closing.')
        if self.busy: return messagebox.showinfo('Working','Wait for the current operation to finish.')
        if self.editor and self.editor.dirty() and not messagebox.askyesno('Discard draft?', 'Close without saving your rule changes?',default='no'): return
        self.w.destroy()
    def listpaths(self):
        self.plan_settings=None
        self.sources.delete(0,'end')
        self.remove_button.configure(state='disabled')
        self.pipeline_button.configure(state='disabled')
        self.operation_button.configure(state='disabled')
        mounts=volumes.online()
        scope=selection.Scope.load(logdir())
        modes=pipelines.load(logdir())
        moving=weekly.moves(logdir())
        mapped={(l.uid,Path(l.source)) for l in destinations.read(logdir())}
        for uid,rel in self.paths:
            root=mounts.get(uid)
            label=str(root/rel) if root else f'Offline [{uid[-8:]}]   {rel}'
            prefix={'on':'','partial':'[Mixed]  ','off':'[Skipped]  '}[scope.state(uid,Path(rel))]
            mode=modes.get((uid,Path(rel)),pipelines.WEEKLY)
            action='MOVE' if (uid,Path(rel)) in moving else 'Copy'
            custom='  ·  My folders' if (uid,Path(rel)) in mapped else ''
            self.sources.insert('end',f'{action}   /   {mode}{custom}   /   '+prefix+label)
        self.rows=[]
        self.previewed=False
        if hasattr(self,'storage_body'): desktop.clear(self.storage_body)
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
        selected=self.sources.curselection()
        if not selected: return
        for i in reversed(selected): self.paths.pop(i)
        weekly.save(logdir(),self.paths)
        self.listpaths()
    def configure_operation(self):
        choices=[self.paths[i] for i in self.sources.curselection()]
        if not choices: return
        box=tk.Toplevel(self.w)
        box.title('Weekly file action')
        box.transient(self.w)
        box.grab_set()
        box.bind('<Escape>',lambda _:box.destroy())
        ttk.Label(box,text=f'Organize my files · {len(choices)} selected sources',
                  font=('Segoe UI',-17,'bold')).pack(anchor='w',padx=18,pady=12)
        mounts=volumes.online()
        for uid,rel in choices[:4]:
            path=str(mounts[uid]/rel) if uid in mounts else f'Offline [{uid[-8:]}]  {rel}'
            ttk.Label(box,text=path,wraplength=430).pack(anchor='w',padx=18)
        if len(choices)>4:
            ttk.Label(box,text=f'…and {len(choices)-4} more').pack(anchor='w',padx=18)
        def save(action):
            weekly.set_action(logdir(),choices,action)
            box.destroy()
            self.listpaths()
            self.status.set(f'{action} saved. Choose Organize my files to review the plan.')
        for action,description in [
                ('Copy','Keep originals and verify the new copies. This uses additional space.'),
                ('Move','Remove originals from their old paths. Links can break. Use only for independent files with a backup. Live Photo pairs always copy.')]:
            ttk.Button(box,text='Use '+action,command=lambda a=action:save(a)).pack(anchor='w',padx=18,pady=(12,3))
            ttk.Label(box,text=description,wraplength=430).pack(anchor='w',padx=18)
        ttk.Label(box,text='Saving clears the preview. Every run requires approval.').pack(padx=18,pady=14)
        ttk.Button(box,text='Cancel',command=box.destroy).pack(anchor='e',padx=18,pady=(0,12))

    def configure_pipeline(self):
        choices=[self.paths[i] for i in self.sources.curselection()]
        if not choices: return
        box=tk.Toplevel(self.w)
        box.title('Choose how to organize')
        box.transient(self.w)
        box.grab_set()
        box.bind('<Escape>',lambda _:box.destroy())
        ttk.Label(box,text=f'Apply to {len(choices)} selected source folders',font=('Segoe UI',-17,'bold')).pack(anchor='w',padx=18,pady=12)
        def choose(mode):
            pipelines.save(logdir(),choices,mode)
            box.destroy()
            self.listpaths()
            self.status.set(f'{mode} saved. Organize my files will use these choices.')
        for mode,description in [
            (pipelines.WEEKLY,'Use your rules and the usual document and media folders.'),
            (pipelines.CLEANUP,'Loose Downloads or Desktop files only. Skip subfolders. Check installers individually.'),
            (pipelines.EVENT,'One shoot. Use the selected folder name and group by capture day. Undated files stay unchecked.'),
            (pipelines.INBOX,'Multiple shoots. Each named folder directly inside this source becomes an event. Keep nested camera folders.'),
            (pipelines.PHONE,'Local phone exports. File by year and month, separate screenshots and copy possible Live Photo pairs together.'),
            (pipelines.REVIEW,'Leave these files unchecked for manual assignment.')]:
            ttk.Button(box,text=mode,command=lambda m=mode:choose(m)).pack(anchor='w',padx=18)
            ttk.Label(box,text=description,wraplength=440).pack(anchor='w',padx=18,pady=(2,7))
        ttk.Label(box,text='Saving clears this preview. No files change.').pack(anchor='w',padx=18,pady=10)

    def pick_scope(self):
        if not self.paths: return messagebox.showinfo('Sources','Add a folder first.')
        selection.FolderPicker(self.w,self.paths,logdir(),selectable_children,self.listpaths)
    def pick_batch(self):
        batch=selection.Batch([r for r in self.rows if not pipelines.individual(r)])
        if any(pipelines.individual(r) and r.status=='Ready' for r in self.rows):
            messagebox.showinfo('Individual checks','Folder checks leave installers and undated files unchanged. Check them individually in the main list.')
            if not batch.files: return
        if not batch.files: return messagebox.showinfo('Transfer','Preview and assign destinations to files first.')
        def changed():
            self.query.set('')
            self.mode.set('Checked' if any(r.checked for r in self.rows) else 'All')
        selection.TransferPicker(self.w,batch,changed)
    def load_cleanup(self,batch=None,*,restore=False,key=None):
        import cleanup_activity as activity
        if self.busy or (restore and self.operations.blocked()): return
        directory=logdir()
        if not restore and not receipts.history(directory):
            self.cleanup_panel=activity.Dashboard(self,self.pages['Cleanup'],activity.Report([], '', [], None,None,''))
            return
        if restore:
            self.rows=[]
            self.previewed=False
            self.plan_settings=None
            self.dupe_empty('Refresh your sources after restoring files.')
            desktop.clear(self.storage_body)
            self.show()
        def task():
            note='Cleanup activity refreshed.'
            if restore:
                done,skip=receipts.undo_bin(directory,batch,self.fs.restore_entry,key)
                note=f'{done:,} restored · {skip:,} skipped. Refresh the index for a new snapshot.'
            return note,activity.load(directory,self.fs,batch)
        self.work(task,'cleanup-report',name='Restore from bin' if restore else 'Check cleanup activity')

    def clean_duplicates(self,groups=None,review_days=30,minimum=None):
        import duplicate_cleanup as dc
        if self.busy or self.operations.blocked(): return
        directory=logdir()
        if minimum is None:
            minimum=dc.MINIMUMS[self.cleanup_min.current()] << 20
        if groups is None:
            cancel=threading.Event()
            self.work(lambda:dc.prepare(directory,self.fs,self.progress,cancel,minimum),'cleanup-plan',
                      name='Duplicate cleanup preview',cancel=cancel.set)
            return
        self.rows=[]
        self.previewed=False
        self.plan_settings=None
        self.dupe_empty('Refresh the Whole PC index and duplicates after cleanup.')
        desktop.clear(self.storage_body)
        self.show()
        def task():
            try:
                batch=dc.execute(directory,groups,self.fs,self.progress,review_days,minimum)
                count=sum(len(g.copies)-1 for g in groups)
                return True,f'{count:,} duplicates in bin · Undo in Recovery · {batch}. No space freed yet.'
            except Exception as ex:
                return False,f'Cleanup stopped. Check Recovery for any files already moved. {ex}'
        self.work(task,'manual-bin',name='Duplicate cleanup')

    def start_bin(self,choices):
        if self.operations.blocked(): return
        import manual_bin
        if self.busy: return
        self.rows=[]
        self.previewed=False
        self.plan_settings=None
        self.dupe_empty('Run a new comparison after cleanup.')
        desktop.clear(self.storage_body)
        self.show()
        def task():
            try:
                batch=manual_bin.move(logdir(),choices,sys.modules[__name__],self.progress)
                return (True,f'{len(choices)} moved to bin. Undo in Recovery · {batch}. Rescan to refresh totals.')
            except Exception as ex:
                return (False,f'Cleanup stopped. Check Recovery for any files already moved. {ex}')
        self.work(task,'manual-bin')

    def index_drives(self):
        if self.operations.blocked(): return
        if self.busy or not self.whole_pc: return
        import universal_index
        cancel=threading.Event()
        self.dashboard_button.configure(text='Stop scan',command=cancel.set)
        self.work(lambda:universal_index.scan(logdir(),self.progress,cancel,project_reason),'inventory',cancel=cancel.set)

    def storage_overview(self):
        if self.busy: return
        cancel=threading.Event()
        paths=list(self.paths)
        self.dashboard_button.configure(text='Stop scan',command=cancel.set)
        self.work(lambda:storage.collect(logdir(),paths,sys.modules[__name__],self.progress,cancel),'dashboard',cancel=cancel.set)

    def find_duplicates(self):
        decision=messagebox.askyesnocancel('Compare duplicates',
            'Also check previously recorded destinations on connected drives, including project copies outside the selected folders?\n\nYes includes recorded destinations. No compares selected sources only. This scan reads file contents and writes a local report. It does not change your files.',default='no')
        if decision is None: return
        paths=list(self.paths)
        self.dupe_empty('Scanning selected sources. Cancelling leaves your transfer checks unchanged.')
        self.stop_scan.clear()
        self.duplicate_button.configure(text='Cancel scan',command=self.stop_scan.set)
        self.work(lambda:duplicate_scan(paths,logdir(),decision,self.progress,self.stop_scan),'duplicates',cancel=self.stop_scan.set)

    def work(self,fn,event='done',*,name=None,cancel=None,pause=None,control=None):
        if self.busy: return
        labels={'manual-bin':'Move to bin','inventory':'Whole PC index','dashboard':'Storage overview',
                'duplicates':'Source duplicates','dependencies':'Project links','organized':'Weekly plan'}
        self.operations.start('main',name or labels.get(event,'File operation'),cancel=cancel,pause=pause,control=control)
        self.busy=True; self.status.set('Working…'); self.indicator.pack(side='right'); self.indicator.start(14)
        def worker():
            try: self.events.put((event,fn()))
            except duplicates.Cancelled: self.events.put(('cancelled','Organization cancelled. No files transferred.' if event=='organized' else 'Scan cancelled. Checks unchanged.'))
            except Exception as ex: self.events.put(('error',str(ex)))
        threading.Thread(target=worker).start()
    def poll(self):
        while not self.events.empty():
            k,msg=self.events.get()
            if k=='reclaim':
                self.reclaim.ready(msg)
                self.status.set('Storage review complete. No files moved or deleted.')
            elif k=='purge-audit':
                self.cleanup_panel.show_audit(msg)
                self.status.set(msg.message)
            elif k=='purge-preview': self.status.set('Review eligible and blocked files. Nothing deleted yet.')
            elif k=='cleanup-report': self.status.set(msg[0])
            elif k=='manual-bin': self.status.set(msg[1])
            elif k=='cleanup-plan': self.status.set(f'{len(msg.groups):,} eligible duplicate groups · {len(msg.folders):,} folder groups for review.')
            elif k=='dependencies': self.status.set('Dependency scan finished. Review links before copying.')
            elif k=='inventory':
                self.status.set('Whole PC index saved locally. Sort selections unchanged.' if not msg else
                                'Access denied · previous records retained for '+', '.join(msg))
            elif k=='dashboard': self.status.set('Storage overview ready. Preview checks preserved.')
            else: self.status.set(msg[1] if k=='duplicates' else msg)
            if k=='progress':
                self.operations.progress('main',msg)
                continue
            outcome='Failed' if (k=='purge-audit' and msg.status!='Passed') or k=='error' or (k=='manual-bin' and not msg[0]) else 'Cancelled' if k=='cancelled' else 'Finished'
            if self.transfer_window and 'Stopped at a safe boundary' in str(msg):
                outcome='Stopped'
            self.operations.finish('main',outcome,self.status.get())
            self.transfer_window=None
            self.restore_storage_button()
            self.duplicate_button.configure(text='Find duplicates…',command=lambda:None if self.busy else self.find_duplicates())
            self.auto_button.configure(text='Organize my files',command=lambda:None if self.busy else self.preview(True))
            self.indicator.stop()
            self.indicator.pack_forget()
            self.busy=False
            self.show()
            if self.page in ('Transfers','Recovery'): self.activity(self.page)
            if k=='purge-preview':
                import quarantine
                quarantine.review(self,msg)
            elif k=='duplicates': self.duplicate_review(msg)
            elif k=='cleanup-plan':
                import duplicate_cleanup
                duplicate_cleanup.review(self,msg)
            elif self.page=='Duplicates' and k in ('cancelled','error'): self.dupe_empty('Scan stopped. Choose Find duplicates to try again.')
            if k=='cleanup-report':
                import cleanup_activity
                self.cleanup_panel=cleanup_activity.Dashboard(self,self.pages['Cleanup'],msg[1])
                if self.inventory is not None and self.whole_pc: self.inventory.refresh()
            if k=='manual-bin':
                if self.inventory is not None: self.inventory.refresh()
                if not msg[0]: messagebox.showerror('Cleanup stopped',msg[1])
                else: self.navigate('Cleanup')
            if k=='inventory': self.inventory.reload()
            if k=='dashboard':
                desktop.clear(self.storage_body)
                dashboard.Dashboard(self.w,msg,self.storage_overview,host=self.storage_body)
            if k=='dependencies':
                src,parent,plan,nodes=msg
                if nodes or plan is None:
                    viewer=dependency_map.Viewer(self.w,nodes)
                    self.w.wait_window(viewer.box)
                if plan is not None:
                    self.confirm_project(src,parent,plan)
            if k=='organized' and any(r.checked for r in self.rows):
                self.run(None,summary=msg)
            if k=='error': messagebox.showerror('Operation stopped',msg)
        self.operations.tick()
        self.w.after(120,self.poll)
    def progress(self,msg): self.events.put(('progress',msg))
    def make(self):
        if self.operations.blocked(): return
        if not all(r.parent.is_dir() for r in ROOTS): return messagebox.showerror('Drive missing','Connect both C: and D: first.')
        if messagebox.askyesno('Create folders?',f'Confirm D: is your archive drive. Create or check {len(DIRS)} folders per drive in C:\\Library and D:\\Library? No files will be sorted.'):
            self.work(lambda:setup(ROOTS),name='Create library folders')
    def preview(self,automatic=False):
        if automatic and self.operations.blocked(): return
        if not self.paths: return messagebox.showinfo('Sources','Add a folder to scan.')
        self.media_view.set(False)
        self.mode.set('All'); self.query.set('')
        self.dupe_empty('Compare the current preview to find identical files.')
        self.listpaths()
        full=False if automatic else self.full.get()
        paths=list(self.paths)
        cancel=None
        if automatic:
            self.stop_scan.clear()
            cancel=self.stop_scan
            self.auto_button.configure(text='Cancel scan',command=cancel.set)
        def task():
            self.rows,self.plan_settings,note=build_preview(paths,self.progress,cancel,automatic,full)
            self.previewed=True
            return note
        self.work(task,'organized' if automatic else 'done',name='Weekly plan' if automatic else 'Preview sort',cancel=cancel.set if cancel else None)
    def show(self,*_):
        if self.busy: return
        self.detailtext.set('Click the first column to check a file. Select its name to see the full path.')
        self.tree.delete(*self.tree.get_children())
        query=self.query.get().casefold(); mode=self.mode.get()
        details=self.media_view.get()
        self.tree.heading('folder',text='Embedded date' if details else 'Destination folder')
        self.tree.heading('reason',text='Camera / date quality' if details else 'Reason')
        for i,r in enumerate(self.rows):
            if mode=='Checked' and not r.checked: continue
            if mode in ('Copy','Move') and (r.operation!=mode or r.status!='Ready'): continue
            if mode=='Results' and not r.result: continue
            if mode=='Attention' and r.status not in ('Review','Conflict','Unchecked') and not (
                    r.status=='Ready' and pipelines.individual(r) and not r.checked): continue
            if mode=='My folders' and not r.link: continue
            if mode=='Cleanup' and r.pipeline!=cleanup.MODE: continue
            if mode=='Phone' and r.pipeline!=phone.MODE: continue
            if mode=='Events' and not r.event: continue
            if mode=='Date review' and (not r.media or r.media.status=='Capture'): continue
            if mode=='Duplicate' and r.status!='Duplicate': continue
            if mode in ('Ready','Review') and r.status!=mode: continue
            if query and query not in (str(r.src)+' '+str(r.dst)+' '+r.folder+' '+r.reason+' '+(r.media.label if r.media else '')).casefold(): continue
            self.tree.insert('','end',iid=str(i),values=self.values(r),tags=self.tags(r))
        self.summary()
    def values(self,r):
        destination=str(r.dst.parent) if r.folder else 'Leave in place'
        detail=r.reason
        if r.event and not r.link and not self.media_view.get():
            destination=str(Path(r.folder).relative_to(pipelines.EVENT_ROOT))
        if self.media_view.get():
            destination=(r.media.date or '—') if r.media else '—'
            detail=' · '.join(filter(None,(r.media.camera,r.media.status))) if r.media else '—'
        state=r.operation if r.operation and r.status=='Ready' else r.status
        return ('[x]' if r.checked else '[ ]' if r.status=='Ready' else '-',state,(r.src.name+' → '+r.dst.name if r.naming else r.src.name),destination,detail)
    def tags(self,r): return ('checked' if r.checked else r.status,)
    def summary(self):
        state=getattr(self,'review_state',None)
        if state and (state[0] is not self.rows or state[1]!=self.review_checks()):
            self.dupe_empty('Selection changed. Run Find duplicates again to review this batch.')
        if self.tree.get_children():
            self.placeholder.place_forget()
        else:
            self.placeholder.configure(text='No files match these filters.' if self.rows else
                                       'No files to show. Check your sources and run Preview sort.')
            self.placeholder.place(relx=.5,rely=.6,anchor='center')
        self.update_stats()
        checked=[r for r in self.rows if r.checked]
        self.organize_state(any(r.status=='Ready' for r in checked))
        sizes='     '.join(f'{drive.drive}  {sum(r.sig[2] for r in checked if r.root==drive)/1048576:,.1f} MiB' for drive in sorted({r.root for r in checked}))
        if self.mode.get()=='Events':
            sizes=pipelines.event_summary(self.rows)
        elif self.mode.get()=='Cleanup':
            sizes=cleanup.summary(self.rows)
        elif self.mode.get()=='Phone':
            sizes=phone.summary(self.rows)
        elif self.media_view.get():
            media=[r.media for r in self.rows if r.media]
            dated=sum(m.status in ('Capture','Local time') for m in media)
            review=sum(m.status!='Capture' for m in media)
            sizes=f'{dated:,} of {len(media):,} with capture dates   ·   {review:,} for date review'
        if checked and checked[0].operation and self.mode.get() in ('All','Checked','Move','Copy') and not self.media_view.get():
            moving=sum(r.operation=='Move' for r in checked)
            sizes=f'Move {moving:,}  ·  Copy {len(checked)-moving:,}    {sizes}'
        self.count.set(f'{len(self.tree.get_children()):,} of {len(self.rows):,} visible    /    {len(checked):,} checked across filters    {sizes}')
    def detail(self,*_):
        sel=self.tree.selection()
        if self.busy or not sel: return
        r=self.rows[int(sel[0])]
        detail=str(r.src)+'\n'+(str(r.dst) if r.folder and not r.hold else r.reason)
        if pipelines.needs_date(r) and not r.hold:
            detail+='\nCheck individually to file in Undated.'
        if r.media:
            detail+='\n'+r.media.label
        self.detailtext.set(detail)
    def toggle(self,e):
        if self.busy: return
        if e.keysym=='space': ids=self.tree.selection()
        elif self.tree.identify_column(e.x)=='#1': ids=[self.tree.identify_row(e.y)]
        else: return
        linked={r.src:(str(j),r) for j,r in enumerate(self.rows) if r.partner}
        seen=set()
        for i in ids:
            if not i or i in seen: continue
            r=self.rows[int(i)]
            if r.status=='Ready':
                if r.partner in linked:
                    j,other=linked[r.partner]
                    seen.add(j)
                    other.checked=not r.checked
                    if self.tree.exists(j):
                        self.tree.item(j,values=self.values(other),tags=self.tags(other))
                r.checked=not r.checked; self.tree.item(i,values=self.values(r),tags=self.tags(r))
        self.summary()
    def mark(self,value):
        linked={r.src:r for r in self.rows if r.partner}
        for i in (self.tree.get_children() if value else range(len(self.rows))):
            r=self.rows[int(i)]
            if r.status=='Ready' and not (value and pipelines.individual(r)):
                r.checked=value
                if r.partner in linked: linked[r.partner].checked=value
        self.show()
    def assign(self):
        chosen=[self.rows[int(i)] for i in self.tree.selection() if not self.rows[int(i)].result and not self.rows[int(i)].hold]
        if any(r.partner for r in chosen): return messagebox.showinfo('Live Photos','Keep both files together in the Phone plan.')
        if not chosen: return messagebox.showinfo('Select rows','Select one or more file names. Use Ctrl or Shift to select a group.')
        box=tk.Toplevel(self.w); box.title('Choose destination'); box.transient(self.w)
        ttk.Label(box,text=f'{len(chosen)} selected. Each stays on its original drive.').pack(padx=16,pady=12)
        cb=ttk.Combobox(box,state='readonly',values=DIRS,width=78); cb.pack(padx=16)
        def accept():
            if cb.get() not in DIRS: return
            for r in chosen:
                r.folder=cb.get()
                r.event=None
                r.naming=None
                r.link=None
                r.reason='Manual selection'
                r.checked=True
            box.destroy(); self.mode.set('Checked')
        ttk.Button(box,text='Assign and check',command=accept).pack(pady=14); box.grab_set()
    def run(self,move,summary=None):
        if self.operations.blocked(): return
        batch=[r for r in self.rows if r.checked and r.status=='Ready']
        if not batch: return messagebox.showinfo('No checked files','Check at least one suggested or manually assigned document first.')
        planned=move is None
        if planned and any(r.operation not in ('Copy','Move') or r.origin is None for r in batch):
            return messagebox.showinfo('Weekly plan','Choose Organize my files to build a weekly plan.')
        sources={r.src for r in batch}
        moving={r.src for r in batch if (r.operation=='Move' if planned else move)}
        if any(r.partner and (r.src in moving or r.partner not in sources) for r in batch):
            return messagebox.showinfo('Live Photos','Keep both files checked and use the weekly plan or Copy & verify.')
        self.query.set(''); self.mode.set('All' if summary else 'Checked')
        action='WEEKLY' if planned else 'MOVE' if move else 'COPY'
        title='Approve weekly plan?' if planned else action+' all checked files?'
        if planned and not summary:
            remaining=sum(not r.checked and not r.result for r in self.rows)
            summary=f'{len(batch):,} checked across all filters · {remaining:,} left out'
        question=weekly.approval(batch,summary) if planned else f'{action} all {len(batch)} checked files on their current drives?\n\n'
        note=''
        if not planned and any(r.operation and r.operation.upper()!=action for r in batch):
            note+='This overrides the weekly actions for all checked files this time.\n'
        if moving:
            note+='MOVE removes originals from their old paths. Links may break. Confirm you have a backup and all moved media are standalone.\n'
        if len(moving)<len(batch):
            note+='COPY keeps originals and uses additional space.\n'
        note+='Recovery uses one receipt. Existing names are skipped. Close open files first.'
        if planned:
            note+='\n\nYes runs the checked plan. No lets you edit it, then choose Review plan.'
        apps=sum(cleanup.individual(r) for r in batch)
        if apps:
            question+=f'Includes {apps} installer or executable file(s). Files are never launched.\n\n'
        named=[r for r in batch if r.naming]
        if named:
            batch.sort(key=lambda r:(timeline.group(r),r.naming.number) if r.naming else (('~',''),0))
            question+=f'{len(named)} files have timeline names, including {named[0].dst.name}.\n\n'
        if not messagebox.askyesno(title,question+note,default='no'): return
        self.mode.set('All')
        settings=self.plan_settings
        def task():
            return execute_batch(batch,moving,settings,action,self.progress)
        self.work(task,name=action.title()+" files")
    def drive_folder(self,paths=(),uid=None,**options):
        if self.operations.blocked(): return
        if self.busy or self.w.grab_current() is not None:
            return
        try:
            transfer_plan.Planner(self.w,sys.modules[__name__],self.approved_route,paths,uid,**options)
        except (OSError,ValueError) as ex:
            messagebox.showerror('Cannot start plan',str(ex))

    def approved_route(self,route,move):
        self.rows=[]
        self.previewed=False
        desktop.clear(self.storage_body)
        self.start_transfer(lambda progress:transfer_plan.execute(
            route,move,logdir(),sys.modules[__name__],progress))

    def dependencies(self):
        path=filedialog.askdirectory(title='Inspect a complete project folder',mustexist=True)
        if path:
            src=Path(path)
            def scan_links():
                _,files=project_inventory(src,src,src.parent)
                return src,None,None,project_links(src,files)
            self.work(scan_links,'dependencies')

    def project(self):
        if self.operations.blocked(): return
        src=filedialog.askdirectory(title='Choose the complete project folder',mustexist=True)
        if not src: return
        dest=filedialog.askdirectory(title='Choose a parent folder for the new copy',mustexist=True)
        if not dest: return
        src,parent=Path(src),Path(dest)
        def preview_project():
            plan=project_plan(src,parent)
            return src,parent,plan,project_links(src,plan[2])
        self.work(preview_project,'dependencies')

    def confirm_project(self,src,parent,plan):
        target,dirs,files,parent_id=plan
        if messagebox.askyesno('Copy entire project?',f'{src}\n→ {target}\n\n{len(files)} files, {len(dirs)} folders, {sum(f.sig[2] for f in files)/1048576:,.1f} MiB. Includes all file types. Close editing apps first. External links and absolute paths are not rewritten. Keep the original.',default='no'):
            self.work(lambda:copy_project(src,parent,plan,self.progress),name="Copy project")

if __name__=='__main__':
    win=tk.Tk()
    App(win)
    win.mainloop()
