"""Read-only filesystem checks for the weekly preview. Writes only to local SQLite."""
from contextlib import closing
from itertools import chain
from pathlib import Path
import filing_rules
import archive_index
import time
import hashlib
import json

import duplicates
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
        db.execute("""DELETE FROM move_sources WHERE NOT EXISTS (
            SELECT 1 FROM sources WHERE sources.uid=move_sources.uid AND sources.rel=move_sources.rel)""")
        db.execute("INSERT OR REPLACE INTO settings VALUES('sources','saved')")


def moves(directory):
    with closing(receipts.connect(directory)) as db:
        return {(uid,Path(rel)) for uid,rel in db.execute('SELECT uid,rel FROM move_sources')}


def set_action(directory,choices,action):
    if action not in ('Copy','Move'):
        raise ValueError('Choose Copy or Move')
    sql=('INSERT OR IGNORE INTO move_sources VALUES(?,?)' if action=='Move'
         else 'DELETE FROM move_sources WHERE uid=? AND rel=?')
    with closing(receipts.connect(directory)) as db,db:
        db.executemany(sql,[(uid,str(Path(rel))) for uid,rel in choices])


def bind(rows,configured,move_sources):
    """Bind to the same nearest source as routing. Never inherit a parent's Move."""
    for row in rows:
        row.origin=next((p for p in row.src.parents if (row.volume,p) in configured),None)
        if row.origin is None:
            raise ValueError('Missing source in weekly plan. Scan again.')
        key=row.volume,row.origin.relative_to(row.origin.anchor)
        row.operation='Move' if key in move_sources and not row.partner else 'Copy'


def snapshot(directory):
    """Compare only user settings, never volatile scan or receipt records."""
    with closing(receipts.connect(directory)) as db:
        db.execute('BEGIN')
        tables=('sources','move_sources','scan_rules','pipelines','destinations')
        return tuple(tuple(tuple(row) for row in db.execute('SELECT * FROM '+table+' ORDER BY rowid'))
                     for table in tables)+(tuple(row[0] for row in db.execute(
                         'SELECT value FROM settings WHERE name=?',(filing_rules.KEY,))),)


def preflight(batch,fs,directory):
    """Reject stale or overlapping plans before the first file is touched."""
    sources={str(r.src).casefold() for r in batch}
    targets=set()
    parents=set()
    seen=set()
    with closing(receipts.connect(directory)) as db:
        for r in batch:
            target=str(r.dst).casefold()
            if target in sources or target in targets:
                raise ValueError(f'Overlapping paths. Review the checks for {r.dst}')
            targets.add(target)
            if (volumes.key(r.src)[0]!=r.volume or volumes.key(r.dst)[0]!=r.volume
                    or fs.existing_signature(r.src)!=r.sig):
                raise ValueError(f'File or drive changed. Scan again. {r.src}')
            if r.src.parent not in parents:
                fs.check_project(r.src.parent,r if r.pipeline==fs.phone.MODE else None)
                parents.add(r.src.parent)
            if r.link:
                fs.destinations.validate(r.link,r,fs,db,seen)
            try:
                fs.ensure(r.dst.parent)
                r.dst.lstat()
            except FileNotFoundError:
                continue
            raise ValueError(f'Destination now occupied. Scan again. {r.dst}')


def approval(batch,summary):
    lines=[]
    for action in ('Move','Copy'):
        group=[r for r in batch if r.operation==action]
        if not group: continue
        size=duplicates.size_text(sum(r.sig[2] for r in group))
        unit='file' if len(group)==1 else 'files'
        lines.append(f'{action.upper()}   {len(group):,} {unit}  ·  {size}')
        counts={}
        for row in group:
            counts[row.origin]=counts.get(row.origin,0)+1
        for origin,count in list(counts.items())[:4]:
            lines.append(f'  {origin}  ({count:,})')
        if len(counts)>4:
            lines.append(f'  …and {len(counts)-4} other sources')
    targets=sorted({str(r.dst.parent) for r in batch})
    lines.extend(['','Destinations on the original drives',*targets[:3]])
    if len(targets)>3:
        lines.append(f'…and {len(targets)-3} other folders')
    pairs=sum(bool(r.partner) for r in batch)//2
    if pairs:
        lines.append(f'{pairs} possible Live Photo pair(s) will be copied together.')
    if summary:
        lines.extend(['',summary])
    return '\n'.join(lines)+'\n\n'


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
