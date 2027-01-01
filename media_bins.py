"""Project-local recording references. No media writes."""
from contextlib import closing
from pathlib import Path
import json
import os
import sqlite3
import sys

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import archive_index
import cut_mix
import sorter

FORMATS = {'.mov','.mp4','.mkv','.avi','.wav'}


def key(item):
    return item['uid'],os.path.normcase(item['rel'])


def resolve(item):
    path = archive_index.locate(item,sorter)
    root = Path(path.anchor)/item['root']
    if not path.is_relative_to(root) or sorter.folder_id(root)!=tuple(item['identity']):
        raise ValueError('Recording folder changed. Check the original folder.')
    current = cut_mix.source(path)
    if current['signature']!=item['signature'] or key(current)!=key(item):
        raise ValueError('Recording changed. Check the original file.')
    return path,current


def scan_file(path):
    sorter.ensure(path.parent)
    return cut_mix.source(path)


def scan(paths):
    pending = list(map(Path,paths))
    items = {}
    skipped = 0
    visited = set()
    while pending:
        path = pending.pop()
        if path in visited: continue
        visited.add(path)
        try:
            sorter.ensure(path.parent)
            if sorter.unsafe(path.lstat()): raise ValueError()
            if path.is_dir():
                pending.extend(path.iterdir())
            elif path.suffix.lower() in FORMATS:
                item = cut_mix.source(path)
                items[key(item)] = item
        except (OSError,ValueError):
            skipped += 1
    return dict(items=list(items.values()),skipped=skipped)


class Bins:
    def __init__(self,directory,project):
        self.path = Path(directory)/'media-bins.sqlite3'
        self.project = project
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS bins(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, name TEXT COLLATE NOCASE,
                    UNIQUE(project,name));
                CREATE TABLE IF NOT EXISTS members(
                    bin INTEGER REFERENCES bins(id) ON DELETE CASCADE,
                    uid TEXT, path TEXT, item TEXT, PRIMARY KEY(bin,uid,path));
            """)

    def connect(self):
        db = sqlite3.connect(self.path)
        db.execute('PRAGMA foreign_keys=ON')
        return db

    def read(self):
        with closing(self.connect()) as db:
            result = {}
            for n,name,item in db.execute("""SELECT id,name,item FROM bins LEFT JOIN members ON id=bin
                    WHERE project=? ORDER BY name,path""",(self.project,)):
                members = result.setdefault(n,(name,[]))[1]
                if item: members.append(json.loads(item))
            return result

    def edit(self,n=None,*,name=None,add=(),remove=(),delete=False):
        if name is not None:
            name = name.strip()
            if not 1<=len(name)<=80: raise ValueError('Enter a bin name of 1 to 80 characters.')
        with closing(self.connect()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            if n is None:
                if not name: raise ValueError('Name the new bin.')
                n = db.execute('INSERT INTO bins(project,name) VALUES(?,?)',(self.project,name)).lastrowid
            elif not db.execute('SELECT 1 FROM bins WHERE id=? AND project=?',(n,self.project)).fetchone():
                raise ValueError('Bin unavailable. Refresh the browser.')
            elif delete:
                db.execute('DELETE FROM bins WHERE id=?',(n,))
                return
            elif name:
                db.execute('UPDATE bins SET name=? WHERE id=?',(name,n))
            for item in remove:
                db.execute('DELETE FROM members WHERE bin=? AND uid=? AND path=?',(n,*key(item)))
            for item in add:
                old = db.execute('SELECT item FROM members WHERE bin=? AND uid=? AND path=?',(n,*key(item))).fetchone()
                if old:
                    if json.loads(old[0])['signature']!=item['signature']:
                        raise ValueError('Changed recording. Remove the old bin reference before importing again.')
                else:
                    db.execute('INSERT INTO members VALUES(?,?,?,?)',(n,*key(item),json.dumps(item)))
        return n


if __name__=='__main__':
    print(json.dumps(dict(done=True,**scan(json.loads(sys.stdin.readline())['paths']))))
