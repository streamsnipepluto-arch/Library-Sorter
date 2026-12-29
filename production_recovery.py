"""Content-verified relinking for immutable production revisions."""
from contextlib import closing
from dataclasses import dataclass,field
import json
from pathlib import Path
import re
import sqlite3

import archive_index
from duplicates import checkpoint
import production_archive
import production_projects as projects
import sorter as fs
import universal_duplicates as hashes
import universal_index
import volumes


@dataclass
class Track:
    status: str = 'Unavailable'
    digest: str = ''
    evidence: str = ''
    matches: list = field(default_factory=list)
    offline: list = field(default_factory=list)
    checked: int = 0
    limited: bool = False


def key(item):
    return item['uid'],item['rel'],json.dumps(json.loads(item['signature']))


def lookup(directory,item):
    uid,rel,sig = key(item)
    with closing(sqlite3.connect(directory/projects.DB)) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='media_hashes'").fetchone():
            row = db.execute('SELECT digest FROM media_hashes WHERE uid=? AND rel=? AND sig=?',(uid,rel,sig)).fetchone()
            if row: return row[0],'Saved SHA-256'
    path = directory/hashes.CACHE
    if path.exists():
        with closing(sqlite3.connect(path)) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='hashes'").fetchone():
                row = db.execute('SELECT sig,digest FROM hashes WHERE uid=? AND rel=?',(uid,rel)).fetchone()
                if row and json.loads(row[0])[:4]==json.loads(sig):
                    return row[1],'Duplicate scan'
    return '',''


def remember(directory,records):
    with closing(sqlite3.connect(directory/projects.DB)) as db,db:
        db.execute("""CREATE TABLE IF NOT EXISTS media_hashes(
            uid TEXT,rel TEXT,sig TEXT,digest TEXT,PRIMARY KEY(uid,rel,sig))""")
        for item,digest in records:
            db.execute('INSERT OR IGNORE INTO media_hashes VALUES(?,?,?,?)',(*key(item),digest))
            if db.execute('SELECT digest FROM media_hashes WHERE uid=? AND rel=? AND sig=?',key(item)).fetchone()[0]!=digest:
                raise ValueError('Conflicting fingerprint. Check the original recording.')


def measure(item,cancel):
    checkpoint(cancel)
    path = archive_index.locate(item,fs)
    result = fs.digest(path,cancel).hex()
    if archive_index.locate(item,fs)!=path:
        raise ValueError('Drive changed while checking media.')
    return result


def indexed(directory,sizes,cancel):
    args = ','.join('?' for _ in sizes)
    sources = [('history.sqlite3','catalog',
                f'SELECT uid,rel,NULL,bytes FROM catalog WHERE missing=0 AND bytes IN ({args})'),
               (universal_index.CACHE,'items',
                f"SELECT uid,parent,name,size FROM items WHERE kind='File' AND issue='' AND size IN ({args})")]
    for filename,table,sql in sources:
        path = directory/filename
        if not path.exists(): continue
        with closing(sqlite3.connect(path)) as db:
            if not db.execute('SELECT 1 FROM sqlite_master WHERE name=?',(table,)).fetchone(): continue
            db.set_progress_handler(lambda:int(cancel is not None and cancel.is_set()),10000)
            try:
                for uid,rel,name,size in db.execute(sql,tuple(sizes)):
                    checkpoint(cancel)
                    yield uid,Path(rel)/name if name else Path(rel),size
            except sqlite3.OperationalError:
                checkpoint(cancel)
                raise


def allowed(rel):
    if rel.anchor or not rel.parts: return False
    if any(p.casefold() in hashes.GUARDED|hashes.SKIP or p.startswith(('.','$')) or ':' in p
           or p.rstrip(' .')!=p for p in rel.parts): return False
    return True


def manual(result,index,path,cancel=None):
    data,tracks = result
    track = tracks[index]
    uid,rel = volumes.key(path)
    item = data['items'][index]
    if not track.digest or not allowed(Path(rel)) or path.suffix.casefold()!=Path(item['rel']).suffix.casefold():
        raise ValueError('Choose a local recording with the original extension and a known reference hash.')
    fs.ensure(path.parent)
    sig = fs.stamp(path)
    candidate = dict(uid=uid,rel=rel,signature=json.dumps(sig))
    if sig[2]!=json.loads(item['signature'])[2] or measure(candidate,cancel)!=track.digest:
        raise ValueError('Content differs from the recording. No links changed.')
    if candidate not in track.matches: track.matches.append(candidate)
    return result


def scan(directory,revision,progress=lambda msg:None,cancel=None,package=None):
    data = projects.load(directory,revision)
    items = data['items']
    manifest = production_archive.read(package) if package else None
    if manifest and manifest['snapshot']['items']!=items:
        raise ValueError('Archive track identities differ from this revision.')
    mounts = volumes.online()
    tracks,records,wanted = [],[],{}
    for i,item in enumerate(items):
        checkpoint(cancel)
        progress('Checking '+item['rel'])
        track = Track()
        tracks.append(track)
        track.digest,track.evidence = lookup(directory,item)
        if manifest:
            digest = manifest['files'][manifest['tracks'][i]][1]
            if track.digest and track.digest!=digest:
                raise ValueError('Archive disagrees with the saved fingerprint.')
            if not track.digest: track.digest,track.evidence = digest,'Archive manifest'
        if track.digest and not re.fullmatch('[0-9a-f]{64}',track.digest):
            raise ValueError('Invalid reference hash')
        try:
            actual = measure(item,cancel)
        except (ValueError,OSError):
            track.status = 'Offline or ambiguous drive' if item['uid'] not in mounts else 'Missing, replaced or unreadable'
        else:
            if not track.digest:
                track.digest,track.evidence = actual,'New baseline'
            if actual==track.digest:
                track.status = 'Verified' if track.evidence!='New baseline' else 'Baseline recorded'
                records.append((item,actual))
                continue
            track.status = 'Content changed'
        if track.digest:
            size = json.loads(item['signature'])[2]
            wanted.setdefault((size,Path(item['rel']).suffix.casefold()),[]).append(track)
    if wanted:
        progress('Searching Whole PC and archive indexes')
        seen = {(item['uid'],Path(item['rel'])) for item,_ in records}
        for uid,rel,size in indexed(directory,{s for s,_ in wanted},cancel):
            group = wanted.get((size,rel.suffix.casefold()))
            if not group or not allowed(rel) or (uid,rel) in seen: continue
            if uid not in mounts:
                for t in group:
                    if len(t.offline)<5: t.offline.append(f'{uid} / {rel}')
                continue
            if group[0].checked>=100:
                for t in group: t.limited = True
                continue
            seen.add((uid,rel))
            for t in group: t.checked+=1
            progress('Comparing '+str(rel))
            try:
                path = volumes.resolve(uid,rel,mounts)
                fs.ensure(path.parent)
                sig = fs.stamp(path)
                if sig[2]!=size: continue
                candidate = dict(uid=uid,rel=str(rel),signature=json.dumps(sig))
                digest = measure(candidate,cancel)
            except (ValueError,OSError):
                continue
            for t in group:
                if digest==t.digest: t.matches.append(candidate)
    checkpoint(cancel)
    remember(directory,records)
    from production_dashboard import record
    record(directory,revision,"media",[t.status for t in tracks])
    return data,tracks


def recover(directory,revision,result,choices,progress=lambda msg:None,cancel=None):
    data,tracks = result
    fresh = projects.load(directory,revision)
    if fresh!=data or len(tracks)!=len(data['items']) or not choices:
        raise ValueError('Run the integrity check again.')
    records = []
    for i,t in enumerate(tracks):
        checkpoint(cancel)
        item = fresh['items'][i]
        if i in choices:
            if choices[i] not in t.matches or not allowed(Path(choices[i]['rel'])):
                raise ValueError('Select a verified match.')
            item = fresh['items'][i] = choices[i]
            if 'proxies' in fresh: fresh['proxies'][i] = None
        elif t.status not in ('Verified','Baseline recorded'):
            raise ValueError('Resolve all missing tracks before saving.')
        progress('Rechecking '+item['rel'])
        if not t.digest or measure(item,cancel)!=t.digest:
            raise ValueError('Media changed after review. Check again.')
        records.append((item,t.digest))
    if len({(item['uid'],Path(item['rel'])) for item,_ in records})!=len(records):
        raise ValueError('Choose a separate recording for each track.')
    checkpoint(cancel)
    remember(directory,records)
    name = next(name for k,name,_ in projects.history(directory) if k==revision)
    checkpoint(cancel)
    return projects.save(directory,('Recovered · '+name)[:100],fresh)
