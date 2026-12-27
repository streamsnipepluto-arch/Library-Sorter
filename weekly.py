"""Read-only filesystem checks for the weekly preview. Writes only to local SQLite."""
from contextlib import closing
from itertools import chain
from pathlib import Path
import filing_rules
import archive_index
import time
import hashlib
import json

import receipts
import volumes


def sources(directory, defaults):
    with closing(receipts.connect(directory)) as db:
        if not db.execute("SELECT 1 FROM settings WHERE name='sources'").fetchone():
            choices = []
            for p in defaults:
                try:
                    choices.append(volumes.key(p))
                except (ValueError,OSError):
                    continue
            save(directory,choices)
        return list(map(tuple,db.execute('SELECT uid,rel FROM sources ORDER BY rowid')))


def save(directory, choices):
    with closing(receipts.connect(directory)) as db, db:
        db.execute('DELETE FROM sources')
        db.executemany('INSERT OR IGNORE INTO sources VALUES(?,?)',choices)
        db.execute("INSERT OR REPLACE INTO settings VALUES('sources','saved')")


def catalog(directory, query=''):
    mounts = volumes.online()
    with closing(receipts.connect(directory)) as db:
        volumes.remember(db,mounts)
        drives = list(db.execute('SELECT * FROM volumes ORDER BY seen DESC'))
        items = db.execute("""SELECT dst_vol,dst_rel,batch,source FROM locations
            JOIN entries ON entry=entries.id WHERE state='done' AND kind IN ('copy','move')
            ORDER BY entry DESC""")
        results = []
        for uid,rel,batch,source in chain(receipts.folder_files(db),items):
            if query.casefold() not in (rel+' '+source+' '+batch).casefold():
                continue
            root = mounts.get(uid)
            location = str(root/rel) if root else rel
            results.append((uid,location,batch))
            if len(results)==500: break
    return drives,mounts,results


class Index:
    def __init__(self,directory,full=False):
        self.directory = directory
        self.full = full
        config=filing_rules.load(directory)
        self.preset=config.active
        self.custom=tuple(config.rules)
        self.cached = self.new = self.changed = self.filed = 0
        self.pending = []
        self.observed = []
        self.mounts = volumes.online()
        self.by_root = {root:uid for uid,root in self.mounts.items()}
        here = Path(__file__).parent
        self.rules = hashlib.sha256(b''.join((here/name).read_bytes() for name in
                         ('sorter.py','creative.py','folders.txt'))).hexdigest()

    def __enter__(self):
        self.db = receipts.connect(self.directory)
        archive_index.sync(self.db)
        volumes.remember(self.db,self.mounts)
        return self

    def flush(self):
        with self.db:
            self.db.executemany('INSERT OR REPLACE INTO scans VALUES(?,?,?,?,?,?)',self.pending)
            self.db.executemany(archive_index.UPSERT,self.observed)
        self.observed.clear()
        self.pending.clear()

    def __exit__(self,typ,exc,tb):
        try:
            if typ is None: self.flush()
        finally:
            self.db.close()

    def lookup(self,path,signature,suggest,check):
        root = Path(path.anchor)
        uid = self.by_root.get(root)
        if uid is None:
            raise ValueError('Unknown or ambiguous volume')
        rel = str(path.relative_to(root))
        self.observed.append(archive_index.record(uid,rel,signature,int(time.time()),"Preview"))
        if len(self.observed)>=500: self.flush()
        sig = json.dumps(signature)
        if not self.full:
            copies = self.db.execute("""SELECT dst_vol,dst_rel,signature FROM locations
                JOIN entries ON entries.id=entry WHERE src_vol=? AND src_rel=?
                AND original=? AND kind IN ('copy','move') AND (state='matched' OR (state='done' AND kind='copy'))""",(uid,rel,sig))
            for dest,relative,saved in copies:
                try:
                    target = volumes.resolve(dest,relative,self.mounts)
                    if check(target)==tuple(json.loads(saved)):
                        self.filed += 1
                        return None
                except (ValueError,OSError):
                    continue
        old = self.db.execute('SELECT * FROM scans WHERE uid=? AND rel=?',(uid,rel)).fetchone()
        if not self.full and old and old['sig']==sig and old['rules']==self.rules:
            self.cached += 1
            return old['folder'],old['reason']
        if old is None: self.new += 1
        elif old['sig']!=sig: self.changed += 1
        result = suggest(path,signature)
        self.pending.append((uid,rel,sig,self.rules,*result))
        if len(self.pending)>=500: self.flush()
        return result
