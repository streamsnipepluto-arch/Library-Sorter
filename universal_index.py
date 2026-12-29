"""Local metadata inventory. No sorter rows, file reads or transfer operations."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import os
import sqlite3
import stat
import time

from duplicates import checkpoint
import volumes

PAGE=60
BATCH=512
CACHE='whole-pc.sqlite3'
STAGE='pending-inventory'


def connect(directory):
    db=sqlite3.connect(directory/CACHE,timeout=2)
    db.row_factory=sqlite3.Row
    return db


@dataclass
class Totals:
    files:int=0
    folders:int=0
    size:int=0
    issues:int=0
    reused:int=0
    modified:int=0
    protected:bool=False
    issue:str=""


def scan(directory,progress,cancel=None,project=lambda entries:False,*,stage=None,completed=(),saved=None,expected=None):
    mounts=volumes.online()
    if expected is not None and mounts!=expected:
        raise ValueError('Drive list changed. Reconnect the original drives.')
    if not mounts:
        raise ValueError('No identifiable local drives connected. Saved indexes are unchanged.')
    skipped=[]
    with closing(connect(stage or directory)) as db, db:
        db.executescript("""
        PRAGMA temp_store=FILE;
        CREATE TABLE IF NOT EXISTS drives(uid TEXT PRIMARY KEY,mount,measured,files,folders,size,issues,reused);
        CREATE TABLE IF NOT EXISTS items(
            uid TEXT,parent TEXT,name TEXT,kind TEXT,size INTEGER,modified INTEGER,
            files INTEGER,folders INTEGER,project INTEGER,issue TEXT,PRIMARY KEY(uid,parent,name));
        CREATE INDEX IF NOT EXISTS browse ON items(uid,parent,kind,size DESC,name);
        CREATE INDEX IF NOT EXISTS problems ON items(uid,parent,name) WHERE issue!='';
        CREATE TEMP TABLE seen(id INTEGER PRIMARY KEY);
        BEGIN IMMEDIATE;
        """)
        for uid,root in mounts.items():
            checkpoint(cancel)
            if uid in completed:
                continue
            progress(f'Indexing {root} · reading names and sizes only…')
            # A first scan has no old rows to reconcile or remove.
            incremental=db.execute('SELECT 1 FROM items WHERE uid=? LIMIT 1',(uid,)).fetchone() is not None
            db.execute('SAVEPOINT drive')
            try:
                totals=walk(db,uid,root,directory,progress,cancel,project,incremental)
            except PermissionError as ex:
                db.execute('ROLLBACK TO drive')
                skipped.append(f'{root} ({ex})')
                db.execute('RELEASE drive')
                continue
            db.execute('RELEASE drive')
            checkpoint(cancel)
            if volumes.identify(root)!=uid:
                raise ValueError('Drive changed. Previous index preserved.')
            if incremental:
                progress(f'{root} · Reconciling removed paths · {totals.reused:,} unchanged')
                db.set_progress_handler(lambda:int(cancel is not None and cancel.is_set()),10000)
                try:
                    db.execute('DELETE FROM items WHERE uid=? AND rowid NOT IN (SELECT id FROM seen)',(uid,))
                    db.execute('DELETE FROM seen')
                except sqlite3.OperationalError:
                    checkpoint(cancel)
                    raise
                finally:
                    db.set_progress_handler(None,0)
            checkpoint(cancel)
            db.execute('INSERT OR REPLACE INTO drives VALUES(?,?,?,?,?,?,?,?)',
                       (uid,str(root),int(time.time()),totals.files,totals.folders,
                        totals.size,totals.issues,totals.reused))
            if stage:
                db.commit()
                saved(uid)
                db.execute('BEGIN IMMEDIATE')
        if volumes.online()!=mounts:
            raise ValueError('Drives changed. Previous index preserved. Please rescan.')
        checkpoint(cancel)
    return skipped


def blocked(info,device):
    if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return 'Link or reparse point · not followed'
    if os.name!='nt' and info.st_dev!=device:
        return 'Separate mount · not followed'
    if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        return 'Special entry · not opened'
    return ''


def walk(db,uid,root,directory,progress,cancel,project,incremental=True):
    device=root.lstat().st_dev
    totals=Totals()
    lookup=db.cursor()
    lookup.row_factory=None
    seen=[]
    def flush():
        if seen:
            db.executemany('INSERT INTO seen VALUES(?)',seen)
            seen.clear()

    # Keep the iterative traversal so deeply nested folders do not exhaust Python's stack.
    def visit(path,t):
        checkpoint(cancel)
        rel=str(path.relative_to(root))
        old={}
        # Range reads follow the existing binary (uid,parent,name) primary key.
        # A large deleted range must never inflate one batch of live names.
        def previous(names):
            start,end=names[0].name,names[-1].name
            rows=lookup.execute("""SELECT name,rowid,kind,size,modified,files,folders,project,issue
                FROM items WHERE uid=? AND parent=? AND name BETWEEN ? AND ? LIMIT ?""",
                (uid,rel,start,end,BATCH+1)).fetchall()
            if len(rows)>BATCH:
                checkpoint(cancel)
                keys=','.join('?' for _ in names)
                rows=lookup.execute(f"""SELECT name,rowid,kind,size,modified,files,folders,project,issue
                    FROM items WHERE uid=? AND parent=? AND name IN ({keys})""",
                    (uid,rel,*(e.name for e in names)))
            return {r[0]:r for r in rows}
        def record(name,kind,size,modified,files,folders,protected,issue):
            # NTFS can represent dates outside SQLite's signed nanosecond range.
            if not -(1<<63)<=modified<(1<<63): modified='ns'+str(modified)
            values=(kind,size,modified,files,folders,int(bool(protected)),issue)
            previous=old.pop(name,None)
            if previous and previous[2:]==values:
                key=previous[1]
                totals.reused+=1
            else:
                key=db.execute('INSERT OR REPLACE INTO items VALUES(?,?,?,?,?,?,?,?,?,?)',
                               (uid,rel,name,*values)).lastrowid
            if incremental:
                seen.append((key,))
                if len(seen)>=BATCH: flush()
            totals.issues+=bool(issue)
        try:
            info=path.lstat()
            # Use the directory's own metadata, not the parent enumeration's copy.
            t.modified=info.st_mtime_ns
            if blocked(info,device) or not stat.S_ISDIR(info.st_mode):
                raise OSError('Folder changed or became a link')
            with os.scandir(path) as stream:
                entries=[]
                for entry in stream:
                    checkpoint(cancel)
                    entries.append(entry)
        except OSError as ex:
            if path==root: raise
            t.issue=str(ex)
            return
        t.protected=project([path/e.name for e in entries]) if entries else False
        if incremental: entries.sort(key=lambda entry:entry.name,reverse=True)
        # Drop each DirEntry immediately after use, including its cached stat.
        remaining=0
        while entries:
            checkpoint(cancel)
            if incremental and not remaining:
                remaining=BATCH
                old=previous(entries[-1:-BATCH-1:-1])
            remaining-=1
            entry=entries.pop()
            issue=''
            try:
                info=entry.stat(follow_symlinks=False)
                issue=blocked(info,device)
                if path==directory and (entry.name in (STAGE,'pending-scan.json','scan-schedule.json',CACHE,
                        CACHE+'-journal',CACHE+'-wal',CACHE+'-shm') or entry.name.startswith(('smart-inbox.sqlite3','media-ratings.sqlite3','production-templates.sqlite3'))):
                    issue='Local index database · excluded'
            except OSError as ex:
                issue=str(ex)
            if issue:
                record(entry.name,'Skipped',0,0,0,0,False,issue)
            elif stat.S_ISDIR(info.st_mode):
                totals.folders+=1
                sub=Totals()
                yield visit(path/entry.name,sub)
                t.files+=sub.files
                t.size+=sub.size
                t.folders+=1+sub.folders
                record(entry.name,'Directory',sub.size,sub.modified,sub.files,sub.folders,
                       sub.protected,sub.issue)
            else:
                t.files+=1
                t.size+=info.st_size
                totals.files+=1
                record(entry.name,'File',info.st_size,info.st_mtime_ns,1,0,False,'')
            if (totals.files+totals.folders+totals.issues)%2000==0:
                progress(f'{root} · {totals.files:,} files · {totals.folders:,} folders · {totals.reused:,} unchanged · {totals.issues:,} notes')
    top=Totals()
    stack=[visit(root,top)]
    while stack:
        try: stack.append(next(stack[-1]))
        except StopIteration: stack.pop()
    flush()
    totals.size=top.size
    return totals


def drives(directory):
    if not (directory/CACHE).exists(): return []
    with closing(connect(directory)) as db:
        return db.execute('SELECT * FROM drives ORDER BY mount,uid').fetchall()


def page(directory,uid,relative,offset=0,issues=False):
    with closing(connect(directory)) as db:
        if issues:
            return db.execute("""SELECT * FROM items WHERE uid=? AND issue!=''
                ORDER BY parent,name LIMIT ? OFFSET ?""",(uid,PAGE+1,offset)).fetchall()
        return db.execute("""SELECT * FROM items WHERE uid=? AND parent=?
            ORDER BY kind,size DESC,name LIMIT ? OFFSET ?""",
            (uid,str(relative),PAGE+1,offset)).fetchall()
