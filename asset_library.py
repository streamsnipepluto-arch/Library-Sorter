"""Paged content groups across the archive catalog and saved production revisions."""
from contextlib import closing,contextmanager
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import archive_index as archive
import card_readiness
from duplicates import checkpoint
import media_catalog
import media_identity
import media_ratings
import smart_collections as smart
import production_projects as projects
import receipts
import sorter as fs
import volumes
import visual_tags
import scene_tags

PAGE = 36


def version(uid,rel,sig):
    return uid,archive.key(rel),json.dumps(json.loads(sig))


def collect(db,directory,stop):
    media_catalog.schema(db)
    visual_tags.schema(db)
    scene_tags.schema(db)
    db.create_function("visible_tags",2,visual_tags.visible)
    media_identity.schema(db)
    db.executescript("""
        CREATE TEMP TABLE formats(ext PRIMARY KEY,kind);
        CREATE TEMP TABLE links(uid,pathkey,signature,project,rel,ext,bytes);
        CREATE TEMP TABLE known(uid,pathkey,signature,digest,PRIMARY KEY(uid,pathkey,signature));
        CREATE TEMP TABLE events(digest,batch,state,rel);
        CREATE INDEX temp.by_digest ON events(digest);
    """)
    db.executemany('INSERT INTO formats VALUES(?,?)',media_catalog.TYPES.items())
    path = directory/projects.DB
    if path.is_file():
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as prod:
            tables = {r[0] for r in prod.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'revisions' in tables:
                for rev,name,payload in prod.execute('SELECT id,name,payload FROM revisions ORDER BY id DESC'):
                    checkpoint(stop)
                    for item in json.loads(payload)['items']:
                        rel = item['rel']
                        key = version(item['uid'],rel,item['signature'])
                        db.execute('INSERT INTO links VALUES(?,?,?,?,?,?,?)',
                                   (*key,f'{name} · revision {rev}',rel,Path(rel).suffix[1:].lower(),json.loads(key[2])[2]))
            if 'media_hashes' in tables:
                for uid,rel,sig,digest in prod.execute('SELECT uid,rel,sig,digest FROM media_hashes'):
                    checkpoint(stop)
                    db.execute('INSERT OR IGNORE INTO known VALUES(?,?,?,?)',(*version(uid,rel,sig),digest))
    for batch,state,kind,uid,rel,sig,digest in db.execute("""SELECT e.batch,e.state,e.kind,l.dst_vol,
            l.dst_rel,e.signature,e.sha256 FROM entries e JOIN locations l ON l.entry=e.id
            WHERE e.kind IN ('copy','move','drive_copy','drive_move') ORDER BY e.id"""):
        checkpoint(stop)
        if kind.startswith('drive_'):
            manifest = json.loads(sig) if sig else None
            if not isinstance(manifest,dict) or 'hashes' not in manifest: continue
            files = ((str(Path(rel)/suffix),json.dumps(manifest['target_files'][suffix]),sha)
                     for suffix,sha in manifest['hashes'].items())
        else: files = [(rel,sig,digest)]
        for name,signature,sha in files:
            checkpoint(stop)
            if not sha or Path(name).suffix[1:].lower() not in media_catalog.TYPES: continue
            db.execute('INSERT INTO events VALUES(?,?,?,?)',(sha,batch,state,name))
            if state=='done':
                db.execute('INSERT OR REPLACE INTO known VALUES(?,?,?,?)',(*version(uid,name,signature),sha))
    db.execute('INSERT OR REPLACE INTO known SELECT * FROM media_versions')
    db.create_function('has_tag',2,lambda tags,value:int(any(archive.fold(t.strip())==value for t in (tags or '').split(','))))
    ratings = directory/media_ratings.DB
    if ratings.is_file():
        db.execute('ATTACH DATABASE ? AS marks',(str(ratings),))
        db.execute('CREATE TEMP VIEW asset_ratings AS SELECT * FROM marks.ratings')
    else:
        db.execute('CREATE TEMP TABLE asset_ratings(uid,path,sig,stars,flag)')
    db.execute('CREATE INDEX temp.projects_by_path ON links(uid,pathkey,signature)')
    db.execute("""CREATE TEMP TABLE library AS
        WITH files AS (
          SELECT c.uid,c.pathkey,c.signature,c.rel,c.bytes,c.ext,c.modified,c.terms,0 historic
          FROM catalog c JOIN formats USING(ext) WHERE c.missing=0
          UNION ALL
          SELECT l.uid,l.pathkey,l.signature,l.rel,l.bytes,l.ext,0,fold(l.rel),1
          FROM links l WHERE NOT EXISTS(SELECT 1 FROM catalog c WHERE c.uid=l.uid AND
               c.pathkey=l.pathkey AND c.signature=l.signature AND c.missing=0)
          GROUP BY l.uid,l.pathkey,l.signature
        )
        SELECT f.*,fmt.kind,a.labels predictions,a.hidden,visible_tags(a.labels,a.hidden) suggested,
          s.labels scenes,
          v.event,v.tags,v.camera,v.capture,n.label,k.digest,coalesce(r.stars,0) stars,coalesce(r.flag,'') flag,
          coalesce(k.digest,'path:'||row_number() OVER ()) asset,
          (SELECT group_concat(project,char(10)) FROM links l WHERE l.uid=f.uid AND
             l.pathkey=f.pathkey AND l.signature=f.signature) projects
        FROM files f JOIN formats fmt ON fmt.ext=f.ext
        LEFT JOIN visual v USING(uid,pathkey,signature)
        LEFT JOIN volume_names n USING(uid)
        LEFT JOIN known k USING(uid,pathkey,signature)
        LEFT JOIN scene_tags s ON s.uid=f.uid AND s.pathkey=f.pathkey AND s.signature=f.signature
        LEFT JOIN visual_tags a ON a.uid=f.uid AND a.pathkey=f.pathkey AND a.signature=f.signature AND a.model=?
        LEFT JOIN asset_ratings r ON r.uid=f.uid AND r.path=f.rel AND r.sig=f.signature""",(visual_tags.VERSION,))
    db.execute('CREATE INDEX temp.library_groups ON library(asset)')


@contextmanager
def interruptible(directory,stop):
    with closing(receipts.connect(directory)) as db:
        if stop is not None: db.set_progress_handler(lambda:int(stop.is_set()),100000)
        try:
            yield db
        except sqlite3.OperationalError:
            checkpoint(stop)
            raise


def search(directory,query='',kind='',scope='',page=0,stop=None):
    having,args = smart.conditions(query,kind,scope)
    mounts = dict(volumes.online())
    checkpoint(stop)
    with interruptible(directory,stop) as db:
        db.create_function('online',1,lambda uid:int(uid in mounts))
        collect(db,directory,stop)
        checkpoint(stop)
        sql = """CREATE TEMP TABLE matches AS SELECT asset,max(modified) updated,
            sum(historic=0) locations,
            max(online(uid)) connected,max(projects IS NOT NULL) linked FROM library
            GROUP BY asset HAVING """+having
        db.execute(sql,args)
        total,multiple,offline = db.execute('SELECT count(*),total(locations>1),total(connected=0) FROM matches').fetchone()
        page = max(0,min(page,(total-1)//PAGE))
        items = []
        for asset, in db.execute('SELECT asset FROM matches ORDER BY updated DESC,asset LIMIT ? OFFSET ?',(PAGE,page*PAGE)):
            checkpoint(stop)
            locations = [dict(r,mount=mounts.get(r['uid'])) for r in db.execute(
                'SELECT * FROM library WHERE asset=? ORDER BY historic,online(uid) DESC,rel',(asset,))]
            jpeg = db.execute("""SELECT jpeg FROM library JOIN thumbnails USING(uid,pathkey,signature)
                    WHERE asset=? LIMIT 1""",(asset,)).fetchone()
            events = list(db.execute('SELECT batch,state,rel FROM events WHERE digest=? ORDER BY rowid DESC LIMIT 50',(asset,)))
            items.append(dict(locations=locations,jpeg=jpeg[0] if jpeg else None,events=events))
        return total,int(multiple),int(offline),page,items


def verify(directory,item,progress,stop):
    """Re-read every listed version and count Windows disk numbers only for live matches."""
    mounts = dict(volumes.online())
    disks = card_readiness.disks(mounts)
    digest = item['locations'][0]['digest']
    rows,checked = [],[]
    for location in item['locations']:
        checkpoint(stop)
        uid,rel = location['uid'],location['rel']
        if uid not in mounts:
            rows.append(f'Offline · {rel}')
            continue
        try:
            path = archive.locate(location,fs)
            progress('Verifying '+path.name)
            sig = tuple(json.loads(location['signature']))
            value = card_readiness.fingerprint(path,uid,sig,stop)
            if digest and digest!=value:
                rows.append(f'Content mismatch · {path}')
                continue
            digest = value
            checked.append((location,path,sig))
            disk = disks.get(uid)
            rows.append(f'Hash matched · disk {disk if disk is not None else "unknown"} · {path}')
        except (OSError,ValueError) as exc:
            rows.append(f'Unavailable · {rel} · {exc}')
    latest = dict(volumes.online())
    final = card_readiness.disks(latest)
    distinct = set()
    for location,path,sig in checked:
        checkpoint(stop)
        uid = location['uid']
        if latest.get(uid)!=mounts[uid] or final.get(uid)!=disks.get(uid) or archive.locate(location,fs)!=path:
            raise ValueError('Storage changed during verification. Refresh the library.')
        if final.get(uid) is not None: distinct.add(final[uid])
    checkpoint(stop)
    if checked:
        with closing(receipts.connect(directory)) as db,db:
            media_identity.schema(db)
            db.executemany('INSERT OR REPLACE INTO media_versions VALUES(?,?,?,?)',
                           [(*media_catalog.identity(loc),digest) for loc,_,_ in checked])
    header = ('Separate disks confirmed' if len(distinct)>=2 else 'Separate copies unconfirmed')
    return '\n'.join([header+' · '+datetime.now().astimezone().isoformat(timespec='seconds'),
        f'{len(checked)} files read and matched · {len(distinct)} identified disks',
        'Includes the original. Use Check cards for offload readiness. Refresh to regroup newly hashed locations.',
        digest or 'No readable copy','',*rows])
