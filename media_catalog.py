"""Local visual metadata keyed to a specific archive file version."""
from contextlib import closing
import json
import os
from pathlib import Path

import archive_index as index
import creative
import duplicates
import media_metadata
import media_ratings
import receipts
import sorter as fs
import volumes

PAGE = 48
CACHE_LIMIT = 512*1024**2
KINDS = {'01_Photography':'Photos','02_Videography':'Video','05_Audio':'Audio'}
TYPES = {ext:KINDS[folder.split('/')[-1]] for ext,folder in creative.MEDIA.items()
         if folder.split('/')[-1] in KINDS}


def schema(db):
    index.sync(db)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS visual(
            uid TEXT,pathkey TEXT,signature TEXT,camera TEXT DEFAULT '',capture TEXT DEFAULT '',
            evidence TEXT DEFAULT '',event TEXT DEFAULT '',tags TEXT DEFAULT '',version INTEGER,
            PRIMARY KEY(uid,pathkey,signature));
        CREATE TABLE IF NOT EXISTS thumbnails(
            uid TEXT,pathkey TEXT,signature TEXT,jpeg BLOB,PRIMARY KEY(uid,pathkey,signature));
    """)
    db.create_function('fold',1,index.fold)


def identity(item):
    return item['uid'],item['pathkey'],item['signature']


def cache_folder(directory,root,decode,progress,cancel=None,*,indexed=None):
    uid,rel = volumes.key(root)
    if indexed is None:
        _,skipped = index.index_folder(directory,root,fs,progress,cancel,(uid,rel))
    else:
        if (uid,rel,fs.folder_id(root))!=indexed:
            raise ValueError('Indexed folder changed. Choose it again.')
        skipped = 0
    prefix = index.key(rel)+('/' if os.name=='nt' else os.sep)
    scanned = created = reused = unavailable = 0
    with closing(receipts.connect(directory)) as db:
        schema(db)
        with db:
            db.execute("""DELETE FROM thumbnails WHERE uid=? AND NOT EXISTS
                (SELECT 1 FROM catalog c WHERE c.uid=thumbnails.uid AND c.pathkey=thumbnails.pathkey
                 AND c.signature=thumbnails.signature AND c.missing=0)""",(uid,))
        used = db.execute('SELECT coalesce(sum(length(jpeg)),0) FROM thumbnails').fetchone()[0]
        after = ''
        while True:
            batch = db.execute("""SELECT c.*,v.version,t.jpeg IS NOT NULL AS cached FROM catalog c
                LEFT JOIN visual v USING(uid,pathkey,signature)
                LEFT JOIN thumbnails t USING(uid,pathkey,signature)
                WHERE c.uid=? AND c.missing=0 AND c.pathkey>? AND substr(c.pathkey,1,?)=?
                ORDER BY c.pathkey LIMIT 200""",(uid,after,len(prefix),prefix)).fetchall()
            if not batch: break
            after = batch[-1]['pathkey']
            for item in batch:
                duplicates.checkpoint(cancel)
                if item['ext'] not in TYPES: continue
                scanned += 1
                if scanned==1 or scanned%20==0: progress(f'Cataloging media · {scanned:,} files')
                wants = TYPES[item['ext']]!='Audio' and decode and not item['cached']
                if item['version']==media_metadata.VERSION and not wants:
                    reused += 1
                    continue
                path = volumes.resolve(uid,item['rel'],{uid:Path(root.anchor)})
                sig = tuple(json.loads(item['signature']))
                def current():
                    return volumes.key(path)[0]==uid and fs.existing_signature(path)==sig
                try:
                    if not path.is_relative_to(root) or not current(): raise ValueError()
                    info = media_metadata.extract(path,sig[2])
                    jpeg = decode(path,uid,sig) if wants and used<CACHE_LIMIT else None
                    if not current(): raise ValueError()
                except (ValueError,OSError):
                    unavailable += 1
                    continue
                key = identity(item)
                with db:
                    db.execute("""INSERT INTO visual(uid,pathkey,signature,camera,capture,evidence,version)
                        VALUES(?,?,?,?,?,?,?) ON CONFLICT(uid,pathkey,signature) DO UPDATE SET
                        camera=excluded.camera,capture=excluded.capture,evidence=excluded.evidence,version=excluded.version""",
                        (*key,info.camera,info.date,' · '.join(filter(None,(info.status,info.source))),
                         media_metadata.VERSION if info.status!='Unavailable' else None))
                    if jpeg and used+len(jpeg)<=CACHE_LIMIT:
                        db.execute('INSERT OR REPLACE INTO thumbnails VALUES(?,?,?,?)',(*key,jpeg))
                        used += len(jpeg)
                        created += 1
                    elif wants: unavailable += 1
    return (f'{scanned:,} media · {created:,} new thumbnails · {reused:,} reused records · '
            f'{unavailable:,} unavailable or uncached · {skipped:,} skipped entries')


def clear(directory):
    with closing(receipts.connect(directory)) as db:
        schema(db)
        with db:
            db.execute('DELETE FROM thumbnails')
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scene_tags'").fetchone():
                db.execute('UPDATE scene_tags SET previews=NULL WHERE previews IS NOT NULL')


def annotate(directory,items,field,value):
    if field not in ('event','tags') or not items: raise ValueError('Select media and a field.')
    value = value.strip()
    if len(value)>240 or any(ord(c)<32 for c in value): raise ValueError('Use up to 240 printable characters.')
    if field=='tags':
        value = ', '.join(dict.fromkeys(s.strip() for s in value.split(',') if s.strip()))
    with closing(receipts.connect(directory)) as db:
        schema(db)
        with db:
            for item in items:
                key = identity(item)
                if not db.execute('SELECT 1 FROM catalog WHERE uid=? AND pathkey=? AND signature=? AND missing=0',key).fetchone():
                    raise ValueError('Catalog changed. Refresh the selection.')
                db.execute('INSERT OR IGNORE INTO visual(uid,pathkey,signature) VALUES(?,?,?)',key)
                db.execute('UPDATE visual SET '+field+'=? WHERE uid=? AND pathkey=? AND signature=?',(value,*key))


def search(directory,query='',kind='',state='',minimum=0,flag='',event='',page=0,*,consume=None,sheet=False):
    mounts = volumes.online()
    with closing(receipts.connect(directory)) as db:
        schema(db)
        db.execute('CREATE TEMP TABLE formats(ext TEXT PRIMARY KEY,kind TEXT)')
        db.executemany('INSERT INTO formats VALUES(?,?)',TYPES.items())
        db.create_function('online',1,lambda uid:int(uid in mounts))
        if (directory/media_ratings.DB).exists():
            db.execute('ATTACH DATABASE ? AS marks',(str(directory/media_ratings.DB),))
            ratings = 'marks.ratings'
        else:
            db.execute('CREATE TEMP TABLE ratings(uid,path,sig,stars,flag)')
            ratings = 'ratings'
        joins = f""" FROM catalog c JOIN formats f ON c.ext=f.ext
            LEFT JOIN visual v ON c.uid=v.uid AND c.pathkey=v.pathkey AND c.signature=v.signature
            LEFT JOIN volume_names n ON c.uid=n.uid
            LEFT JOIN {ratings} r ON c.uid=r.uid AND c.rel=r.path AND c.signature=r.sig
            WHERE c.missing=0"""
        args = []
        for expr,val in [('f.kind',kind),('v.event',event),('r.flag',flag)]:
            if val:
                joins += ' AND '+expr+'=?'
                args.append(val)
        if state:
            joins += ' AND online(c.uid)=?'
            args.append(int(state=='Online'))
        if minimum:
            joins += ' AND r.stars>=?'
            args.append(minimum)
        for term in index.fold(query).split():
            joins += """ AND instr(c.terms||' '||fold(coalesce(v.camera,'')||' '||coalesce(v.capture,'')
                       ||' '||coalesce(v.event,'')||' '||coalesce(v.tags,'')||' '||coalesce(n.label,'')||' '||c.uid),?)>0"""
            args.append(term)
        fields = """SELECT c.uid,c.pathkey,c.rel,c.signature,c.bytes,f.kind,v.camera,v.capture,
                v.evidence,v.tags,v.event,n.label,coalesce(r.stars,0) stars,coalesce(r.flag,'') flag"""
        def records(cursor):
            for row in cursor:
                thumb = db.execute('SELECT jpeg FROM thumbnails WHERE uid=? AND pathkey=? AND signature=?',identity(row)).fetchone()
                yield dict(row,mount=mounts.get(row['uid']),jpeg=thumb[0] if thumb else None)
        if sheet:
            # Freeze membership and order while ratings change. Load previews one page at a time.
            order = " ORDER BY nullif(v.capture,'') IS NULL,v.capture,c.uid,c.pathkey"
            return consume(dict(r,mount=mounts.get(r['uid'])) for r in db.execute(fields+joins+order,args))
        if consume is not None:
            order = """ ORDER BY CASE r.flag WHEN 'Pick' THEN 0 WHEN 'Reject' THEN 2 ELSE 1 END,
                       coalesce(r.stars,0) DESC,v.capture DESC,c.uid,c.pathkey"""
            return consume(records(db.execute(fields+joins+order,args)))
        total = db.execute('SELECT count(*)'+joins,args).fetchone()[0]
        page = max(0,min(page,(total-1)//PAGE))
        items = list(records(db.execute(fields+joins+' ORDER BY v.capture DESC,c.uid,c.pathkey LIMIT ? OFFSET ?',
                                        (*args,PAGE,page*PAGE))))
        events = [r[0] for r in db.execute("""SELECT DISTINCT event FROM visual JOIN catalog USING(uid,pathkey,signature)
                   WHERE missing=0 AND event!='' ORDER BY event COLLATE NOCASE""")]
    return total,page,items,events

def previews(directory,items):
    """Only read thumbnails matching the reviewed versions, even after a reindex."""
    with closing(receipts.connect(directory)) as db:
        result = []
        for item in items:
            row = db.execute("""SELECT jpeg FROM thumbnails JOIN catalog USING(uid,pathkey,signature)
                                WHERE uid=? AND pathkey=? AND signature=? AND missing=0""",identity(item)).fetchone()
            result.append(row[0] if row else None)
        return result
