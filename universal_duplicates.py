"""Read-only comparison using an indexed shortlist and live local files."""
from contextlib import closing
from dataclasses import dataclass,field
from collections import Counter
from itertools import groupby,chain
from pathlib import Path
import hashlib
import json
from berserk_brand import TITLE
import os
import sqlite3
import stat
import time
import uuid

import dependency_guard
import deep_storage
import duplicates
import volumes

CACHE='content-fingerprints.sqlite3'
RESULT='whole-pc-matches.sqlite3'
GUARDED={'windows','program files','program files (x86)','programdata','appdata','recovery',
         'system volume information','windows.old','windowsapps'}
SKIP={'.librarysorter-bin','.librarysorter-recovery','$recycle.bin','system volume information'}


def protection(rel,project):
    parts=[p.casefold() for p in rel.parts]
    if any(p.startswith('.library-sorter-hold-') for p in parts): return 'Project quarantine'
    if any('backup' in p or p in ('filehistory','file history','windowsimagebackup','backups') for p in parts):
        return 'Backup'
    if project: return 'Project'
    if any(p in GUARDED for p in parts): return 'Managed'
    return ''


def safe(root,path):
    rel=path.relative_to(root)
    if not rel.parts or any(p in ('..','.') or ':' in p or p.casefold() in SKIP for p in rel.parts):
        raise ValueError('Excluded location')
    return rel


def signature(st):
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)


@dataclass
class Run:
    directory:Path
    fs:object
    mounts:dict
    db:object
    cache:object
    cancel:object
    notify:object
    fresh:bool
    counts:Counter=field(default_factory=Counter)
    errors:Counter=field(default_factory=Counter)
    last:float=0
    projects:set=field(default_factory=set)
    token:str=''
    phase:str=''
    phase_start:float=0
    recheck_total:int=0

    def stage(self,message):
        self.phase=message
        self.phase_start=self.last=time.monotonic()
        self.notify(message)
        duplicates.checkpoint(self.cancel)

    def pulse(self):
        # SQLite can spend minutes sorting before yielding even one row.
        if self.phase and time.monotonic()-self.last>1:
            self.last=time.monotonic()
            detail=f'{int(self.last-self.phase_start):,} s'
            if self.phase.startswith('Rechecking'):
                detail+=f" · {self.counts['rechecked']:,} of {self.recheck_total:,} checked"
            self.notify(f'{self.phase}  {detail}')
        return int(self.cancel is not None and self.cancel.is_set())

    def tick(self):
        duplicates.checkpoint(self.cancel)
        if self.phase:
            self.pulse()
            return
        if time.monotonic()-self.last>.4:
            self.last=time.monotonic()
            self.notify(f"{self.counts['candidates']:,} candidates · {self.counts['hashed']:,} hashed · "
                        f"{duplicates.size_text(self.counts['read'])} read · {self.counts['cached']:,} cached")

    def guard(self,uid,path):
        root=self.mounts[uid]
        rel=safe(root,path)
        if path.is_relative_to(self.directory): raise ValueError('Reports excluded')
        if volumes.identify(root)!=uid: raise ValueError('Volume changed')
        for part in rel.parts[:-1]:
            root=root/part
            info=root.lstat()
            if not stat.S_ISDIR(info.st_mode) or self.fs.unsafe(info):
                raise ValueError('Protected parent')
        return rel

    def fingerprint(self,uid,path,expected=None):
        self.tick()
        info=path.lstat()
        if self.fs.unsafe(info) or info.st_nlink!=1 or not stat.S_ISREG(info.st_mode) or not info.st_ino:
            raise ValueError('Linked, protected or special file')
        sig=signature(info)
        if expected is not None and sig[2:4]!=expected: raise ValueError('File changed since index')
        key=(uid,str(path.relative_to(self.mounts[uid])))
        encoded=json.dumps(sig)
        old=self.cache.execute('SELECT sig,digest,run,cached FROM hashes WHERE uid=? AND rel=?',key).fetchone()
        if old and old[0]==encoded and (not self.fresh or old[2]==self.token):
            cached=old[2]!=self.token or bool(old[3])
            if old[2]!=self.token:
                self.cache.execute('UPDATE hashes SET run=?,cached=1 WHERE uid=? AND rel=?',(self.token,*key))
                self.counts['cached']+=1
            return old[1],cached,sig
        h=hashlib.sha256()
        with path.open('rb') as stream:
            opened=os.fstat(stream.fileno())
            if opened.st_nlink!=1 or (opened.st_ino,opened.st_size,opened.st_mtime_ns)!=(sig[1],sig[2],sig[3]):
                raise ValueError('Changed while opening')
            for block in iter(lambda:stream.read(1024*1024),b''):
                self.counts['read']+=len(block)
                self.tick()
                h.update(block)
        if signature(path.lstat())!=sig: raise ValueError('Changed during comparison')
        digest=h.hexdigest()
        self.cache.execute('INSERT OR REPLACE INTO hashes VALUES(?,?,?,?,?,0)',(*key,encoded,digest,self.token))
        self.counts['hashed']+=1
        if self.counts['hashed']%128==0: self.cache.commit()
        return digest,False,sig

    def tree(self,uid,path,check=False):
        """Include empty folders and exact names. Reject the entire tree on any gap."""
        stack=[path]
        h=hashlib.sha256()
        stamp=hashlib.sha256()
        size=files=0
        cached=project=False
        while stack:
            self.tick()
            current=stack.pop()
            self.guard(uid,current)
            st=current.lstat()
            if not stat.S_ISDIR(st.st_mode) or self.fs.unsafe(st): raise ValueError('Unsafe folder')
            entries=sorted(current.iterdir(),key=lambda p:p.name)
            project|=bool(self.fs.project_reason(entries))
            stamp.update(json.dumps([str(current.relative_to(path)),signature(st)]).encode())
            for child in entries:
                self.tick()
                safe(self.mounts[uid],child)
                if child.is_relative_to(self.directory): raise ValueError('Reports excluded')
                info=child.lstat()
                if self.fs.unsafe(info): raise ValueError('Protected child')
                name=str(child.relative_to(path))
                if stat.S_ISDIR(info.st_mode):
                    stack.append(child)
                    record=['dir',name]
                else:
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1: raise ValueError('Linked or special child')
                    files+=1
                    size+=info.st_size
                    if not check:
                        digest,reused,sig=self.fingerprint(uid,child,(info.st_size,info.st_mtime_ns))
                        cached|=reused
                        record=['file',name,info.st_size,digest]
                    else: sig=signature(info)
                    stamp.update(json.dumps([name,sig]).encode())
                if not check: h.update(json.dumps(record).encode())
            if signature(current.lstat())!=signature(st): raise ValueError('Directory changed')
        return h.hexdigest(),stamp.hexdigest(),size,files,cached,project

    def candidate(self,row):
        uid,parent,name,kind,size,modified,files,project=row
        path=self.mounts[uid]/parent/name
        rel=self.guard(uid,path)
        if kind=='Directory':
            digest,stamp,actual,count,cached,markers=self.tree(uid,path)
            if (actual,count)!=(size,files): raise ValueError('Folder changed since index')
            project=project or markers
        else:
            digest,cached,sig=self.fingerprint(uid,path,(size,modified))
            stamp=json.dumps(sig)
        if not project and self.projects:
            project=any((uid,str(p).casefold()) in self.projects for p in rel.parents)
        self.db.execute('INSERT INTO hits VALUES(?,?,?,?,?,?,?,?,?)',
                        (kind,digest,uid,str(rel),size,files,stamp,cached,protection(rel,project)))

    def recheck(self,row):
        uid=row['uid']
        path=self.mounts[uid]/row['rel']
        self.guard(uid,path)
        if row['kind']=='File':
            info=path.lstat()
            if self.fs.unsafe(info) or info.st_nlink!=1 or json.dumps(signature(info))!=row['stamp']:
                raise ValueError('File changed before final check')
        elif self.tree(uid,path,True)[1]!=row['stamp']:
            raise ValueError('Folder changed before final check')

    def failed(self,ex):
        reason=type(ex).__name__
        if isinstance(ex,ValueError) and str(ex) in REASONS: reason=str(ex)
        self.errors[reason]+=1


REASONS={'Excluded location','Reports excluded','Volume changed','Protected parent','Linked, protected or special file',
    'File changed since index','Changed while opening','Changed during comparison','Unsafe folder','Protected child',
    'Linked or special child','Directory changed','Folder changed since index','File changed before final check',
    'Folder changed before final check'}


def candidates(source,online,mode,minimum,focus):
    source.execute('CREATE TEMP TABLE online(uid TEXT PRIMARY KEY)')
    source.executemany('INSERT INTO online VALUES(?)',[(uid,) for uid in online])
    sql="""SELECT uid,parent,name,kind,size,modified,files,project FROM items NOT INDEXED
           WHERE uid IN (SELECT uid FROM online) AND issue='' AND size>0 AND size>=?"""
    args=[minimum]
    if mode!='Both':
        sql+=' AND kind=?'
        args.append(mode)
    if focus:
        sql+=' AND size=? AND files=?'
        args.extend((focus.size,focus.files))
    sql+=' ORDER BY size DESC,kind,files'
    for _,bucket in groupby(source.execute(sql,args),lambda r:(r[4],r[3],r[6])):
        first=next(bucket)
        second=next(bucket,None)
        if second is not None: yield from chain((first,second),bucket)


def finalize(run,focus):
    db=run.db
    run.stage('Grouping equal fingerprints…')
    db.execute('CREATE INDEX by_hash ON hits(kind,digest)')
    db.execute('''CREATE TEMP TABLE repeated AS SELECT kind,digest,count(*) AS copies FROM hits
                  GROUP BY kind,digest HAVING count(*)>1''')
    db.execute('CREATE UNIQUE INDEX matches ON repeated(kind,digest)')
    db.execute('CREATE TEMP TABLE invalid(id INTEGER PRIMARY KEY)')
    run.recheck_total=db.execute('SELECT coalesce(sum(copies),0) FROM repeated').fetchone()[0]
    run.stage('Rechecking matches for changed files…')
    for row in db.execute('SELECT h.rowid,h.* FROM hits h JOIN repeated USING(kind,digest)'):
        run.tick()
        try: run.recheck(row)
        except (ValueError,OSError) as ex:
            if focus and row['uid']==focus.uid and row['rel']==str(Path(focus.parent)/focus.name):
                raise ValueError('Selected folder changed during verification. Refresh Whole PC.') from ex
            run.failed(ex)
            db.execute('INSERT INTO invalid VALUES(?)',(row['rowid'],))
        run.counts['rechecked']+=1
    run.stage('Building verified groups…')
    db.execute('DELETE FROM hits WHERE rowid IN (SELECT id FROM invalid)')
    sql="""CREATE TABLE groups AS SELECT kind,digest,size,files,count(*) AS copies,
            count(DISTINCT uid) AS drives,max(cached) AS cached,
            group_concat(DISTINCT nullif(guard,'')) AS guard,
            size*(count(*)-1) AS extra FROM hits GROUP BY kind,digest HAVING count(*)>1"""
    if focus:
        sql+=' AND max(uid=? AND rel=?)=1'
        key=str(Path(focus.parent)/focus.name)
        db.execute(sql,(focus.uid,key))
    else: db.execute(sql)
    run.stage('Saving group paths and rankings…')
    db.execute('CREATE UNIQUE INDEX matched ON groups(kind,digest)')
    db.execute('''CREATE TABLE members AS SELECT h.kind,h.digest,h.uid,h.rel,h.guard,h.cached
                  FROM hits h JOIN groups USING(kind,digest)''')
    db.execute('CREATE INDEX member_lookup ON members(kind,digest)')
    db.execute('DROP TABLE repeated')
    db.execute('CREATE INDEX ranking ON groups(kind,extra DESC)')
    return dict(db.execute("""SELECT kind,count(*) FROM groups GROUP BY kind""").fetchall())


def scan(directory,fs,notify=lambda msg:None,cancel=None,mode='Both',minimum=0,fresh=False,focus=None):
    if mode not in ('Both','File','Directory') or minimum<0: raise ValueError('Invalid scope')
    token=uuid.uuid4().hex
    temp=directory/('matches-'+token+'.tmp')
    mounts=volumes.online()
    if focus:
        mode='Directory'
        minimum=0
        if focus.kind!='Directory' or not focus.size or focus.uid not in mounts:
            raise ValueError('Choose a nonempty folder on a connected drive.')
    try:
        with closing(deep_storage.read_db(directory)) as src, closing(sqlite3.connect(directory/CACHE)) as cache, closing(sqlite3.connect(temp)) as db:
            indexed={uid:(files,issues) for uid,files,issues in src.execute('SELECT uid,files,issues FROM drives')}
            online=set(indexed)&set(mounts)
            if not online: raise ValueError('Connect an indexed drive and refresh Whole PC.')
            if focus:
                if focus.uid not in online: raise ValueError('Refresh Deep analysis.')
                selected=src.execute('SELECT size,files FROM items WHERE uid=? AND parent=? AND name=? AND kind=? AND issue=?',
                    (focus.uid,focus.parent,focus.name,'Directory','')).fetchone()
                if selected!=(focus.size,focus.files): raise ValueError('The selected folder changed. Refresh Deep analysis.')
            db.row_factory=sqlite3.Row
            db.execute('PRAGMA temp_store=FILE')
            db.execute('CREATE TEMP TABLE hits(kind,digest,uid,rel,size,files,stamp,cached,guard,UNIQUE(uid,rel))')
            cache.execute('CREATE TABLE IF NOT EXISTS hashes(uid,rel,sig,digest,run,cached,PRIMARY KEY(uid,rel))')
            run=Run(directory,fs,mounts,db,cache,cancel,notify,fresh)
            run.token=token
            for conn in (src,db): conn.set_progress_handler(run.pulse,10000)
            run.stage('Finding equal sizes in the saved index…')
            try:
                for uid,parent,name in src.execute("SELECT uid,parent,name FROM items WHERE project=1 AND kind='Directory'"):
                    if uid in online: run.projects.add((uid,str(Path(parent)/name).casefold()))
                for row in candidates(src,online,mode,minimum,focus):
                    run.phase=''
                    run.tick()
                    run.counts['candidates']+=1
                    try: run.candidate(row)
                    except (ValueError,OSError) as ex:
                        if focus and row[:3]==(focus.uid,focus.parent,focus.name):
                            raise ValueError(f'Selected folder could not be verified. {ex}') from ex
                        run.failed(ex)
                cache.commit()
                duplicates.checkpoint(cancel)
                groups=finalize(run,focus)
                summary=dict(mode='Selected folder' if focus else mode,minimum=minimum,fresh=fresh,
                    indexed_files=sum(indexed[u][0] for u in online),offline=len(indexed)-len(online),
                    index_notes=sum(indexed[u][1] for u in online),groups=groups,counts=dict(run.counts),
                    skipped=dict(run.errors),measured=int(time.time()),
                    extra=db.execute("SELECT coalesce(sum(extra),0) FROM groups WHERE kind='File'").fetchone()[0],
                    verified=db.execute("SELECT coalesce(sum(extra),0) FROM groups WHERE kind='File' AND cached=0 AND guard IS NULL").fetchone()[0])
                db.execute('CREATE TABLE roots(uid PRIMARY KEY,mount)')
                db.executemany('INSERT INTO roots VALUES(?,?)',[(u,str(mounts[u])) for u in online])
                db.execute('CREATE TABLE summary(data)')
                db.execute('INSERT INTO summary VALUES(?)',(json.dumps(summary),))
                db.commit()
            except duplicates.Cancelled:
                # Only complete, post-read signature-checked digests enter this cache.
                cache.commit()
                raise
            except sqlite3.OperationalError:
                if cancel is not None and cancel.is_set(): cache.commit()
                duplicates.checkpoint(cancel)
                raise
            if volumes.online()!=mounts: raise ValueError('Connected drives changed. Previous results retained.')
        duplicates.checkpoint(cancel)
        temp.replace(directory/RESULT)
        return summary
    finally:
        temp.unlink(missing_ok=True)


def results(directory):
    path=directory/RESULT
    db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    return db


def summary(directory):
    if not (directory/RESULT).exists(): return None
    with closing(results(directory)) as db:
        return json.loads(db.execute('SELECT data FROM summary').fetchone()[0])


def groups(directory,kind,offset=0,limit=50):
    with closing(results(directory)) as db:
        rows = db.execute("""SELECT rowid AS id,* FROM groups WHERE kind=?
            ORDER BY extra DESC,rowid LIMIT ? OFFSET ?""",(kind,limit,offset)).fetchall()
        if kind!='File':
            return rows
        # Evaluate old snapshots at read time. A variant may be beyond the first page of paths.
        visible = []
        for row in rows:
            item = dict(row)
            if not row['guard']:
                paths = [Path(mount)/rel for mount,rel in db.execute("""SELECT mount,rel
                    FROM members JOIN roots USING(uid) WHERE kind='File' AND digest=?""",(row['digest'],))]
                if duplicates.image_roles(paths):
                    item['guard']='Shared image'
                else:
                    item['guard']=next((reason for p in paths if (reason:=dependency_guard.automatic_reason(p))),None)
            visible.append(item)
        return visible


def paths(directory,group,offset=0):
    with closing(results(directory)) as db:
        return [str(Path(mount)/rel) for mount,rel in db.execute("""SELECT mount,rel FROM members JOIN roots USING(uid)
            WHERE kind=? AND digest=? ORDER BY uid,rel LIMIT 100 OFFSET ?""",
            (group['kind'],group['digest'],offset))]


def share(directory):
    data=summary(directory)
    data['report']=TITLE+' · Duplicate review'
    data['scope']='Largest 100 groups per type. Logical file excess includes backups. Folder sizes overlap. Cached groups require fresh confirmation.'
    for kind in ('File','Directory'):
        data[kind]=[{k:r[k] for k in ('id','size','files','copies','extra','drives','cached','guard')}
                    for r in groups(directory,kind,limit=100)]
    return json.dumps(data,indent=2)
