"""Local operation journal. Only the private database drives undo, never exported reports."""
from contextlib import closing
import json
import sqlite3
import time
import uuid
import volumes
from pathlib import Path


def connect(directory):
    db = sqlite3.connect(directory / 'history.sqlite3', timeout=5)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA synchronous=FULL')
    db.execute("""CREATE TABLE IF NOT EXISTS entries (
        id INTEGER PRIMARY KEY, batch TEXT, kind TEXT, source TEXT, target TEXT,
        signature TEXT, sha256 TEXT, state TEXT, detail TEXT, recovery TEXT)""")
    volumes.schema(db)
    return db


class Receipt:
    def __init__(self, directory, kind):
        self.directory = directory
        self.batch = time.strftime('%Y%m%d-%H%M%S-') + kind + '-' + uuid.uuid4().hex[:8]

    def __enter__(self):
        self.db = connect(self.directory)
        return self

    def __exit__(self, *exc):
        try:
            export(self.db, self.directory, self.batch)
        finally:
            self.db.close()

    def plan(self, kind, target, source=None, signature=None, sha='', recovery=None):
        with self.db:
            entry = self.db.execute(
                """INSERT INTO entries(batch,kind,source,target,signature,sha256,state,recovery)
                   VALUES(?,?,?,?,?,?,'planned',?)""",
                (self.batch,kind,str(source or ''),str(target),json.dumps(signature),sha,recovery)
            ).lastrowid
            volumes.register(self.db,entry,source,target,json.dumps(signature),recovery)
            return entry

    def finish(self, key, signature=None, state='done', detail=''):
        with self.db:
            self.db.execute('UPDATE entries SET signature=?,state=?,detail=? WHERE id=?',
                            (json.dumps(signature),state,detail,key))


def export(db, directory, batch):
    path = directory / (batch + '.jsonl')
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf8') as f:
        for row in db.execute('SELECT * FROM entries WHERE batch=? ORDER BY id',(batch,)):
            f.write(json.dumps(dict(row),ensure_ascii=False)+'\n')
    tmp.replace(path)


def protected_bins(directory):
    # Inspect journal paths only. Never treat a shared export as an instruction to restore.
    from collections import Counter
    import dependency_guard
    with closing(connect(directory)) as db:
        rows = db.execute("SELECT batch,source FROM entries WHERE kind='bin' AND state='done'")
        return Counter(batch for batch,source in rows if dependency_guard.automatic_reason(Path(source)))


def history(directory):
    db = connect(directory)
    try:
        return list(db.execute("""SELECT batch, sum(state='done') AS ready,
            sum(state IN ('planned','undoing','uncertain','purging')) AS uncertain,
            sum(state='undone') AS restored FROM entries GROUP BY batch ORDER BY max(id) DESC"""))
    finally:
        db.close()


def undo(directory, batch, restore):
    import transfer_recovery
    with transfer_recovery.exclusive(directory):
        return _undo(directory,batch,restore)


def undo_bin(directory,batch,restore,entry_id=None):
    """Limit dashboard undo to one bin batch or one exact entry within it."""
    import transfer_recovery
    with transfer_recovery.exclusive(directory):
        return _undo(directory,batch,restore,bin_only=True,entry_id=entry_id)


def _undo(directory,batch,restore,*,bin_only=False,entry_id=None):
    db = connect(directory)
    restored = skipped = 0
    try:
        if bin_only:
            rows=list(db.execute("""SELECT * FROM entries WHERE batch=? AND kind='bin'
                AND state IN ('done','planned','undoing','purging') AND (? IS NULL OR id=?) ORDER BY id DESC""",
                (batch,entry_id,entry_id)))
            if not rows:
                raise ValueError('No matching bin entries remain. Refresh Cleanup.')
        else:
            rows = list(db.execute("SELECT * FROM entries WHERE batch=? AND (state='done' OR (kind='bin' AND state IN ('planned','undoing','purging'))) ORDER BY (kind='mkdir'),id DESC",(batch,)))
        mounts = volumes.online()
        for row in rows:
            with db:
                if not db.execute("UPDATE entries SET state='undoing' WHERE id=? AND state=?",(row['id'],row['state'])).rowcount:
                    continue
            try:
                detail = restore(volumes.remap(db,row,mounts))
                state = 'undone'
                restored += 1
            except (ValueError, OSError) as ex:
                detail = str(ex)
                state = row['state']
                skipped += 1
            with db:
                db.execute("UPDATE entries SET state=?, detail=? WHERE id=?",(state,detail,row['id']))
        export(db,directory,batch)
        return restored, skipped
    finally:
        db.close()


def folder_files(db):
    """Yield file locations for completed folder receipts, excluding rolled-back batches."""
    for row in db.execute("""SELECT dst_vol,dst_rel,batch,source,signature FROM locations
        JOIN entries ON entry=entries.id WHERE state='done'
        AND kind IN ('drive_copy','drive_move') ORDER BY entry DESC"""):
        uid,rel,batch,source,signature=row
        for name in json.loads(signature)['hashes']:
            yield uid,str(Path(rel)/name),batch,str(Path(source)/name)
