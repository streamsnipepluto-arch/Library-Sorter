"""Content identities for camera review. Identity never grants deletion or backup credit."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
import json
import sqlite3
import os
from pathlib import Path

import archive_index
import camera_import as camera
from card_readiness import fingerprint
from duplicates import checkpoint
import media_catalog
import production_projects
import receipts
import universal_duplicates
import sorter as fs
import volumes


@dataclass(frozen=True)
class Exclusion:
    src: Path
    digest: str
    witnesses: tuple


@dataclass(frozen=True)
class Match:
    path: Path
    size: int
    digest: str
    status: str
    details: tuple
    exclusion: Exclusion | None = None


def schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS indexed_media(
          uid TEXT,pathkey TEXT,rel TEXT,digest TEXT,PRIMARY KEY(uid,pathkey));
        CREATE TABLE IF NOT EXISTS media_versions(
          uid TEXT,pathkey TEXT,signature TEXT,digest TEXT,PRIMARY KEY(uid,pathkey,signature));
        CREATE INDEX IF NOT EXISTS media_digest ON indexed_media(digest);
        CREATE INDEX IF NOT EXISTS receipt_digest ON entries(sha256)
          WHERE kind IN ('copy','move') AND state='done';
    """)


def index(directory,root,expected,progress,stop):
    uid,rel = expected
    if volumes.key(root)!=expected: raise ValueError('Drive changed. Select the folder again.')
    if rel in ("","."): raise ValueError("Choose a folder below the drive root.")
    identity = fs.folder_id(root)
    _,skipped = archive_index.index_folder(directory,root,fs,progress,stop,expected)
    prefix = archive_index.key(rel)+('/' if os.name=='nt' else os.sep)
    count = 0
    mounts = dict(volumes.online())
    with closing(receipts.connect(directory)) as db:
        schema(db)
        db.execute('CREATE TEMP TABLE measured(uid,pathkey,rel,digest,signature)')
        rows = db.execute("""SELECT pathkey,rel,signature,ext FROM catalog
            WHERE uid=? AND missing=0 AND substr(pathkey,1,?)=?""",(uid,len(prefix),prefix))
        with db:
            for key,name,signature,ext in rows:
                checkpoint(stop)
                if ext not in media_catalog.TYPES and ext not in camera.SIDECARS: continue
                path = volumes.resolve(uid,name,mounts)
                if not path.is_relative_to(root): raise ValueError('Folder changed. Index again.')
                progress(f'Fingerprinting {count+1:,} · {path.name}')
                digest = fingerprint(path,uid,tuple(json.loads(signature)),stop)
                db.execute('INSERT INTO measured VALUES(?,?,?,?,?)',(uid,key,name,digest,signature))
                count += 1
            checkpoint(stop)
            if (fs.folder_id(root)!=identity or volumes.key(root)!=expected or
                    volumes.resolve(uid,rel,volumes.online())!=root):
                raise ValueError('Drive or folder changed. Index again.')
            db.execute('DELETE FROM indexed_media WHERE uid=? AND substr(pathkey,1,?)=?',
                       (uid,len(prefix),prefix))
            db.execute('INSERT INTO indexed_media SELECT uid,pathkey,rel,digest FROM measured')
            db.execute('INSERT OR REPLACE INTO media_versions SELECT uid,pathkey,signature,digest FROM measured')
    return f'{count:,} media fingerprints · {skipped:,} skipped entries · {root}'


def locations(db,digest):
    return db.execute("""SELECT uid,rel FROM indexed_media WHERE digest=?
        UNION SELECT l.dst_vol,l.dst_rel FROM entries e JOIN locations l ON e.id=l.entry
        WHERE e.sha256=? AND e.kind IN ('copy','move') AND e.state='done'""",(digest,digest))


def prior_locations(db,directory,wanted,progress,stop):
    """Read each existing hash cache once, even for a large multi-camera batch."""
    extra = defaultdict(set)
    if not wanted: return extra
    progress('Checking saved production and duplicate scans…')
    for filename,table in ((production_projects.DB,'media_hashes'),(universal_duplicates.CACHE,'hashes')):
        path = directory/filename
        if not path.is_file(): continue
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as cache:
            if not cache.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                continue
            cache.execute('CREATE TEMP TABLE wanted(digest TEXT PRIMARY KEY)')
            cache.executemany('INSERT INTO wanted VALUES(?)',((d,) for d in wanted))
            def interrupt():
                return int(stop is not None and stop.is_set())
            cache.set_progress_handler(interrupt,50000)
            try:
                for uid,rel,digest in cache.execute(f'SELECT uid,rel,digest FROM {table} JOIN wanted USING(digest)'):
                    checkpoint(stop)
                    parts = Path(rel).parts
                    if any(archive_index.archive_blocked(x,fs) for x in parts): continue
                    extra[digest].add((uid,rel))
            except sqlite3.OperationalError:
                checkpoint(stop)
                raise
    for uid,rel,signature in db.execute("""SELECT l.dst_vol,l.dst_rel,e.signature FROM entries e
            JOIN locations l ON l.entry=e.id WHERE e.kind IN ('drive_copy','drive_move') AND e.state='done'"""):
        checkpoint(stop)
        for suffix,digest in json.loads(signature)['hashes'].items():
            checkpoint(stop)
            if digest in wanted: extra[digest].add((uid,str(Path(rel)/suffix)))
    return extra


def validate_source(source,mounts):
    fs.ensure(source.path)
    uid,rel = volumes.key(source.path)
    if (uid!=source.uid or volumes.resolve(uid,rel,mounts)!=source.path or source.path==mounts[uid]
            or source.path.is_relative_to(fs.HERE) or any(fs.blocked(x) for x in source.path.parts[1:])):
        raise ValueError('Choose an available camera media folder.')


def compare(directory,sources,parents,progress,stop):
    if not sources: raise ValueError('Check a camera folder first.')
    mounts = dict(volumes.online())
    incoming = defaultdict(list)
    notes = []
    for source in sources:
        validate_source(source,mounts)
        if sum(source.path.is_relative_to(s.path) for s in sources)!=1:
            raise ValueError('Choose non-overlapping sources.')
        for paths,_ in camera.inventory(source,notes,stop):
            for path in paths:
                checkpoint(stop)
                progress('Reading incoming media · '+path.name)
                sig = fs.existing_signature(path)
                digest = fingerprint(path,source.uid,sig,stop)
                incoming[digest].append((path,sig[2],len(paths)>1))
    results = []
    with closing(receipts.connect(directory)) as db:
        schema(db)
        extra = prior_locations(db,directory,incoming,progress,stop)
        for digest,items in incoming.items():
            checkpoint(stop)
            details,verified = [],{}
            offline = False
            candidates = extra[digest]
            candidates.update((uid,rel) for uid,rel in locations(db,digest))
            for uid,rel in sorted(candidates):
                checkpoint(stop)
                if uid not in mounts:
                    offline = True
                    details.append(f'Offline or ambiguous · {uid} · {rel}')
                    continue
                try:
                    path = volumes.resolve(uid,rel,mounts)
                    if any(path.is_relative_to(s.path) for s in sources): continue
                    progress('Verifying existing media · '+path.name)
                    if fingerprint(path,uid,fs.existing_signature(path),stop)!=digest:
                        raise ValueError('Content changed')
                    details.append(f'Verified · {path}')
                    verified[path] = uid
                except (OSError,ValueError) as exc:
                    details.append(f'Unverified · {rel} · {exc}')
            witnesses = []
            for parent in parents:
                pair = next(((p,u) for p,u in verified.items() if p.is_relative_to(parent)
                             and all(u!=s.uid for s in sources)),None)
                if pair: witnesses.append(pair)
            status = ('Verified' if verified else 'Offline history' if offline else
                      'Unverified' if details else 'Incoming repeat' if len(items)>1 else 'New')
            for path,size,paired in items:
                info = list(details)
                if len(items)>1:
                    info.append(f'{len(items):,} incoming paths share this identity')
                    info.extend(str(p) for p,_,_ in items[:10])
                exclusion = None
                if paired: info.append('Companion group · keep together')
                elif size and parents and len(witnesses)==len(parents):
                    exclusion = Exclusion(path,digest,tuple(witnesses))
                elif verified: info.append('Need a verified match under every selected destination to skip.')
                results.append(Match(path,size,digest,status,tuple(info),exclusion))
    checkpoint(stop)
    return tuple(results),tuple(notes)


def recheck(exclusion,source,parents,paths,stop):
    if len(paths)!=1 or paths[0]!=exclusion.src or len(exclusion.witnesses)!=len(parents):
        raise ValueError('Companion group or destinations changed. Compare again.')
    sig = fs.existing_signature(exclusion.src)
    if not sig[2] or fingerprint(exclusion.src,source.uid,sig,stop)!=exclusion.digest:
        raise ValueError('Skipped source changed. Compare again.')
    for parent,(path,uid) in zip(parents,exclusion.witnesses):
        if (uid==source.uid or not path.is_relative_to(parent) or volumes.key(parent)[0]!=uid
                or fingerprint(path,uid,fs.existing_signature(path),stop)!=exclusion.digest):
            raise ValueError('Existing media changed. Compare again.')
