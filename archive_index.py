"""Local metadata catalog keyed by persistent volume and relative path."""
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import json
import os
import stat
import time
import unicodedata

import duplicates
import receipts
import volumes


def fold(value):
    return unicodedata.normalize('NFC',str(value)).casefold().replace('\\','/')


def key(rel):
    return fold(rel) if os.name=='nt' else str(rel)


def schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS catalog(
          uid TEXT, pathkey TEXT, rel TEXT, name TEXT, ext TEXT,
          bytes INTEGER, modified REAL, signature TEXT, seen INTEGER,
          origin TEXT, missing INTEGER, terms TEXT, batch TEXT,
          PRIMARY KEY(uid,pathkey));
        CREATE INDEX IF NOT EXISTS catalog_type ON catalog(ext,bytes);
        CREATE INDEX IF NOT EXISTS catalog_date ON catalog(modified);
        CREATE INDEX IF NOT EXISTS catalog_size ON catalog(bytes);
        CREATE INDEX IF NOT EXISTS catalog_name ON catalog(name);
        CREATE TABLE IF NOT EXISTS volume_names(uid TEXT PRIMARY KEY,label TEXT);
        CREATE TABLE IF NOT EXISTS catalog_events(entry INTEGER PRIMARY KEY, state TEXT);
        CREATE TABLE IF NOT EXISTS archive_roots(uid TEXT,rel TEXT,seen INTEGER,
            PRIMARY KEY(uid,rel));
    """)


def record(uid,rel,sig,seen,origin,batch='',source=''):
    p=Path(rel)
    return (uid,key(rel),str(p),fold(p.name),fold(p.suffix.lstrip('.')),sig[2],
            sig[3]/1e9,json.dumps(sig),seen,origin,0,fold(f'{p} {source} {batch}'),batch)


UPSERT="""INSERT INTO catalog VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
    ON CONFLICT(uid,pathkey) DO UPDATE SET rel=excluded.rel,name=excluded.name,
    ext=excluded.ext,bytes=excluded.bytes,modified=excluded.modified,
    signature=excluded.signature,seen=excluded.seen,origin=excluded.origin,
    missing=0,terms=CASE WHEN catalog.signature=excluded.signature AND excluded.batch=''
        AND catalog.batch!='' THEN catalog.terms ELSE excluded.terms END,
    batch=CASE WHEN catalog.signature=excluded.signature AND excluded.batch=''
        THEN catalog.batch ELSE excluded.batch END"""


def sync(db):
    """Replay new completed receipts once, including transfers created before 01.09."""
    schema(db)
    with db:
        if not db.execute("SELECT 1 FROM settings WHERE name='catalog_seeded'").fetchone():
            # Old scan rows have no observation time. Never claim they were seen today.
            for uid,rel,sig in db.execute('SELECT uid,rel,sig FROM scans'):
                db.execute('INSERT OR IGNORE INTO catalog VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           record(uid,rel,json.loads(sig),None,'Preview'))
            db.execute("INSERT INTO settings VALUES('catalog_seeded','1')")
        pending=db.execute("""SELECT e.*,l.src_vol,l.src_rel,l.dst_vol,l.dst_rel
            FROM entries e JOIN locations l ON e.id=l.entry
            LEFT JOIN catalog_events a ON a.entry=e.id
            WHERE e.kind IN ('move','copy','drive_move','drive_copy','bin')
            AND e.state IN ('done','matched','undone') AND (a.state IS NULL OR a.state!=e.state)
            ORDER BY e.id""")
        for row in pending:
            moved=row['kind'] in ('move','drive_move','bin') and row['state']!='matched'
            undone=row['state']=='undone'
            folder=row['kind'].startswith('drive_')
            data=json.loads(row['signature'])
            files=data['target_files'] if folder else {'':data}
            try: seen=int(datetime.strptime(row['batch'][:15],'%Y%m%d-%H%M%S').timestamp())
            except ValueError: seen=None
            for suffix,sig in files.items():
                rel=Path(row['dst_rel'])/suffix
                src=Path(row['src_rel'])/suffix
                if row['kind']=='bin': pass
                elif undone:
                    db.execute('UPDATE catalog SET missing=1 WHERE uid=? AND pathkey=? AND signature=?',
                               (row['dst_vol'],key(rel),json.dumps(sig)))
                else:
                    db.execute(UPSERT,record(row['dst_vol'],rel,sig,seen,'Receipt',row['batch'],
                                            Path(row['source'])/suffix))
                if moved:
                    if undone:
                        # A restored folder copy may have new IDs. Require a fresh check.
                        db.execute('UPDATE catalog SET missing=0,seen=NULL WHERE uid=? AND pathkey=?',
                                   (row['src_vol'],key(src)))
                    else:
                        orig=data['source_files'][suffix] if folder else sig
                        db.execute('UPDATE catalog SET missing=1 WHERE uid=? AND pathkey=? AND signature=?',
                                   (row['src_vol'],key(src),json.dumps(orig)))
            db.execute('INSERT OR REPLACE INTO catalog_events VALUES(?,?)',(row['id'],row['state']))


def archive_blocked(name,fs):
    # Deliberately selected backup directories are safe for metadata-only inventory.
    n=name.casefold()
    return (n.startswith(('.','$','onedrive','icloud','google drive')) or
            n in fs.BLOCK-{'backup','backups'})


def index_folder(directory,root,fs,progress=lambda msg:None,cancel=None,expected=None,*,expected_folder=None):
    fs.ensure(root)
    uid,rel=volumes.key(root)
    if expected and expected!=(uid,rel): raise ValueError('Volume changed. Reconnect the original drive.')
    if root==Path(root.anchor) or any(archive_blocked(n,fs) for n in root.parts[1:]):
        raise ValueError('Choose a local data folder outside system or synced locations.')
    identity=fs.folder_id(root)
    if expected_folder is not None and identity!=expected_folder:
        raise ValueError("Source folder changed. Select it again.")
    mounts=volumes.online()
    if volumes.resolve(uid,rel,mounts)!=root: raise ValueError('Volume unavailable or ambiguous')
    stack=[root]
    count=skipped=0
    with closing(receipts.connect(directory)) as db:
        sync(db)
        db.execute('CREATE TEMP TABLE observed AS SELECT * FROM catalog WHERE 0')
        # Keep the previous snapshot intact on cancellation, access errors or disconnection.
        with db:
            while stack:
                duplicates.checkpoint(cancel)
                p=stack.pop()
                fs.ensure(p)
                if volumes.key(p)[0]!=uid: raise ValueError('Volume changed')
                with os.scandir(p) as entries:
                    for entry in entries:
                        duplicates.checkpoint(cancel)
                        path=Path(entry.path)
                        info=path.lstat() if os.name=='nt' else entry.stat(follow_symlinks=False)
                        if fs.unsafe(info) or entry.name.startswith(('.','$','~')):
                            skipped+=1
                        elif stat.S_ISDIR(info.st_mode):
                            if archive_blocked(entry.name,fs) or path==directory: skipped+=1
                            else: stack.append(path)
                        elif stat.S_ISREG(info.st_mode) and info.st_nlink==1:
                            sig=(info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns)
                            # Windows DirEntry.stat may return zero file identity fields.
                            if os.name=='nt' or not sig[1]: sig=fs.stamp(path)
                            relative=Path(rel)/path.relative_to(root)
                            db.execute('INSERT INTO observed VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                       record(uid,relative,sig,0,'Archive'))
                            count+=1
                            if count%500==0: progress(f'Indexing {count:,} files · {p.name}')
                        else: skipped+=1
        duplicates.checkpoint(cancel)
        if volumes.key(root)!=(uid,rel) or fs.folder_id(root)!=identity:
            raise ValueError('Folder or drive changed. Previous index preserved.')
        now=int(time.time())
        prefix=key(rel)+os.sep
        if os.name=='nt': prefix=key(rel)+'/'
        with db:
            db.execute("UPDATE catalog SET missing=1 WHERE uid=? AND substr(pathkey,1,?)=?",
                       (uid,len(prefix),prefix))
            db.execute('UPDATE observed SET seen=?',(now,))
            db.execute(UPSERT.replace('VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)','SELECT * FROM observed WHERE 1'))
            db.execute('INSERT OR REPLACE INTO archive_roots VALUES(?,?,?)',(uid,rel,now))
            db.execute('INSERT OR REPLACE INTO volumes VALUES(?,?,?)',(uid,str(mounts[uid]),now))
    return count,skipped


def nickname(directory,uid,name):
    label=name.strip()
    if len(label)>48 or any(ord(c)<32 for c in label):
        raise ValueError('Use up to 48 printable characters.')
    with closing(receipts.connect(directory)) as db, db:
        db.execute('INSERT OR REPLACE INTO volume_names VALUES(?,?)',(uid,label))


def inventory(directory):
    mounts=volumes.online()
    with closing(receipts.connect(directory)) as db:
        sync(db)
        volumes.remember(db,mounts)
        drives={r['uid']:r for r in db.execute('SELECT v.*,n.label FROM volumes v LEFT JOIN volume_names n USING(uid) ORDER BY mount,uid')}
        roots=list(db.execute('SELECT * FROM archive_roots ORDER BY seen DESC'))
        return drives,mounts,roots


SORTS={'Name':'name','Largest':'bytes DESC','Newest':'modified DESC','Oldest':'modified',
       'Last indexed':'seen DESC'}


def search(directory,mounts,query='',extensions='',uid=None,status='All',minimum='',
           after='',before='',order='Name',page=0,limit=100):
    where=[]
    args=[]
    for term in fold(query).split():
        if len(term)>=3 and term[1:3]==':/':
            where.append("uid IN (SELECT uid FROM volumes WHERE lower(substr(mount,1,2))=?)")
            args.append(term[:2])
            term=term[3:]
        where.append('instr(terms,?)>0')
        args.append(term)
    types=[fold(t.lstrip('.')) for t in extensions.replace(',',' ').split()]
    if types:
        where.append('ext IN ('+','.join('?' for _ in types)+')')
        args.extend(types)
    if uid is not None:
        where.append('uid=?')
        args.append(uid)
    if status in ('Online','Offline'):
        ids=list(mounts)
        if ids:
            where.append('uid '+('NOT ' if status=='Offline' else '')+'IN ('+','.join('?' for _ in ids)+')')
            args.extend(ids)
        elif status=='Online': where.append('0')
    if status=='Missing': where.append('missing=1')
    elif status!='History': where.append('missing=0')
    if after and before and after>before: raise ValueError('The end date must follow the start date.')
    if minimum:
        n=float(minimum)
        if not 0<=n<2**43: raise ValueError('Enter a nonnegative minimum size in MiB.')
        where.append('bytes>=?')
        args.append(n*1048576)
    for value,op in ((after,'>='),(before,'<')):
        if value:
            day=datetime.strptime(value,'%Y-%m-%d')
            if op=='<': day+=timedelta(days=1)
            where.append('modified'+op+'?')
            args.append(day.timestamp())
    sql=' FROM catalog WHERE '+(' AND '.join(where) or '1')
    with closing(receipts.connect(directory)) as db:
        count=db.execute('SELECT count(*)'+sql,args).fetchone()[0]
        rows=list(db.execute('SELECT *'+sql+' ORDER BY '+SORTS[order]+',uid,pathkey LIMIT ? OFFSET ?',
                             [*args,limit,page*limit]))
    return count,rows


def locate(row,fs):
    path=volumes.resolve(row['uid'],row['rel'],volumes.online())
    fs.ensure(path.parent)
    if volumes.key(path)[0]!=row['uid'] or fs.stamp(path)!=tuple(json.loads(row['signature'])):
        raise ValueError('File or volume changed. Reindex the containing folder.')
    return path
