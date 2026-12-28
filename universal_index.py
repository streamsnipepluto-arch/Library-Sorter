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
CACHE='whole-pc.sqlite3'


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


def scan(directory,progress,cancel=None,project=lambda entries:False):
    mounts=volumes.online()
    if not mounts:
        raise ValueError('No identifiable local drives connected. Saved indexes are unchanged.')
    skipped=[]
    with closing(connect(directory)) as db, db:
        db.executescript("""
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
            progress(f'Indexing {root} · reading names and sizes only…')
            db.execute('SAVEPOINT drive')
            try:
                totals=walk(db,uid,root,directory,progress,cancel,project)
            except PermissionError as ex:
                db.execute('ROLLBACK TO drive')
                skipped.append(f'{root} ({ex})')
                db.execute('RELEASE drive')
                continue
            db.execute('RELEASE drive')
            checkpoint(cancel)
            if volumes.identify(root)!=uid:
                raise ValueError('Drive changed. Previous index preserved.')
            db.execute('DELETE FROM items WHERE uid=? AND rowid NOT IN (SELECT id FROM seen)',(uid,))
            db.execute('DELETE FROM seen')
            db.execute('INSERT OR REPLACE INTO drives VALUES(?,?,?,?,?,?,?,?)',
                       (uid,str(root),int(time.time()),totals.files,totals.folders,
                        totals.size,totals.issues,totals.reused))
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


def walk(db,uid,root,directory,progress,cancel,project):
    device=root.lstat().st_dev
    totals=Totals()
    # Keep one iterator per depth. A finished directory already knows its subtree totals.
    def visit(path,t):
        checkpoint(cancel)
        rel=str(path.relative_to(root))
        old={r['name']:r for r in db.execute('SELECT rowid,* FROM items WHERE uid=? AND parent=?',(uid,rel))}
        def record(name,kind,size,modified,files,folders,protected,issue):
            # NTFS can represent dates outside SQLite's signed nanosecond range.
            if not -(1<<63)<=modified<(1<<63): modified='ns'+str(modified)
            values=(kind,size,modified,files,folders,int(bool(protected)),issue)
            previous=old.pop(name,None)
            if previous and tuple(previous)[4:]==values:
                key=previous['rowid']
                totals.reused+=1
            else:
                key=db.execute('INSERT OR REPLACE INTO items VALUES(?,?,?,?,?,?,?,?,?,?)',
                               (uid,rel,name,*values)).lastrowid
            db.execute('INSERT INTO seen VALUES(?)',(key,))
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
        for entry in entries:
            checkpoint(cancel)
            child=path/entry.name
            issue=''
            try:
                info=entry.stat(follow_symlinks=False)
                issue=blocked(info,device)
                if path==directory and entry.name in (CACHE,CACHE+'-journal',CACHE+'-wal',CACHE+'-shm'):
                    issue='Local index database · excluded'
            except OSError as ex:
                issue=str(ex)
            if issue:
                record(entry.name,'Skipped',0,0,0,0,False,issue)
            elif stat.S_ISDIR(info.st_mode):
                totals.folders+=1
                sub=Totals()
                yield visit(child,sub)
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
                progress(f'{root} · {totals.files:,} files · {totals.folders:,} folders · {totals.issues:,} notes')
    top=Totals()
    stack=[visit(root,top)]
    while stack:
        try: stack.append(next(stack[-1]))
        except StopIteration: stack.pop()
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
