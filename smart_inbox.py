"""Local source metadata and inbox states. Never use stored paths as file actions."""
from contextlib import closing, contextmanager
from pathlib import Path
import json
import sqlite3

import pipelines

CACHE = 'smart-inbox.sqlite3'


@contextmanager
def database(directory):
    with closing(sqlite3.connect(directory/CACHE,timeout=4)) as db, db:
        db.execute('PRAGMA synchronous=FULL')
        db.execute('CREATE TABLE IF NOT EXISTS roots(uid TEXT,source TEXT,PRIMARY KEY(uid,source))')
        db.execute('''CREATE TABLE IF NOT EXISTS files(
            uid TEXT,source TEXT,rel TEXT,sig TEXT,state TEXT,
            PRIMARY KEY(uid,source,rel),
            FOREIGN KEY(uid,source) REFERENCES roots(uid,source) ON DELETE CASCADE)''')
        db.execute('CREATE INDEX IF NOT EXISTS queued ON files(uid,source,state)')
        db.execute('PRAGMA foreign_keys=ON')
        yield db


def prune(directory,sources):
    with database(directory) as db:
        old=set(db.execute('SELECT uid,source FROM roots'))
        db.executemany('DELETE FROM roots WHERE uid=? AND source=?',old-set(sources))


def restore(directory,key,root,changes,now):
    with database(directory) as db:
        if not db.execute('SELECT 1 FROM roots WHERE uid=? AND source=?',key).fetchone():
            return
        changes.previous={}
        for rel,encoded,state in db.execute('SELECT rel,sig,state FROM files WHERE uid=? AND source=?',key):
            suffix=Path(rel)
            if suffix.anchor or '..' in suffix.parts or not suffix.parts: continue
            path=root/suffix
            sig=tuple(json.loads(encoded))
            changes.previous[path]=sig
            if state=='ready': changes.ready[path]=sig
            elif state=='pending': changes.pending[path]=now


def record(directory,key,root,changes,current,now):
    """Store just the delta. A crash cannot publish a partially replaced baseline."""
    previous=changes.previous
    pending=set(changes.pending)
    changes.update(current,now)
    def updates():
        for path,sig in current.items():
            if previous is not None and previous.get(path)==sig and not (
                    path in pending and path in changes.ready):
                continue
            state='pending' if path in changes.pending else 'ready' if path in changes.ready else 'seen'
            yield (*key,str(path.relative_to(root)),json.dumps(sig),state)
    with database(directory) as db:
        db.execute('INSERT OR IGNORE INTO roots VALUES(?,?)',key)
        if previous is not None:
            db.executemany('DELETE FROM files WHERE uid=? AND source=? AND rel=?',
                           ((*key,str(p.relative_to(root))) for p in previous.keys()-current.keys()))
        db.executemany('INSERT OR REPLACE INTO files VALUES(?,?,?,?,?)',updates())


def dismiss(directory,sources,shown):
    # Only the exact signature under the same drive and source may be dismissed.
    def keys():
        for (uid,path),sig in shown.items():
            relative=path.relative_to(path.anchor)
            for drive,source in sources:
                if drive==uid and relative.is_relative_to(source):
                    yield uid,source,str(relative.relative_to(source)),json.dumps(sig)
    with database(directory) as db:
        db.executemany("UPDATE files SET state='seen' WHERE uid=? AND source=? AND rel=? AND sig=?",keys())


def waiting(directory,unavailable):
    if not unavailable: return 0
    with database(directory) as db:
        return sum(db.execute("SELECT COUNT(*) FROM files WHERE uid=? AND source=? AND state='ready'",
                              key).fetchone()[0] for key in unavailable)


def group(path,uid,modes):
    """Use the closest source and the pipeline's event naming convention."""
    for parent in path.parents:
        mode=modes.get((uid,parent))
        if mode is None: continue
        event=pipelines.event_root(path,parent,mode)
        return event or parent
    return path.parent
