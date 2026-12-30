"""Version-bound video observations. Only derived data is written."""
import base64
from contextlib import closing
import json
import uuid

import archive_index
from duplicates import checkpoint
from media_catalog import identity
import receipts
import sorter as fs
import visual_tags

VERSION = visual_tags.VERSION+'-scenes1'
CACHE_LIMIT = 128*1024**2


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS scene_tags(
        uid TEXT,pathkey TEXT,signature TEXT,model TEXT,revision TEXT,labels TEXT,
        timeline TEXT,previews BLOB,PRIMARY KEY(uid,pathkey,signature))""")
    db.execute("""CREATE TABLE IF NOT EXISTS scene_vectors(
        uid TEXT,pathkey TEXT,signature TEXT,encoder TEXT,vectors BLOB,
        PRIMARY KEY(uid,pathkey,signature))""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS forget_scene_vectors AFTER DELETE ON scene_tags
        BEGIN DELETE FROM scene_vectors WHERE uid=OLD.uid AND pathkey=OLD.pathkey
        AND signature=OLD.signature; END""")


def pack(vector):
    import numpy as np
    v = np.asarray(vector,dtype='<f4')
    if v.shape!=(512,) or not np.isfinite(v).all() or abs(float(np.linalg.norm(v))-1)>.001:
        raise ValueError('Invalid frame representation.')
    return v.tobytes()


def labels(result):
    return ','.join(sorted({tag for f in result['frames'] for tag in f['tags'] if tag not in f['hidden']}))


def scan(directory,item,decode,engine,progress,cancel):
    if item['kind']!='Video' or item['historic'] or not item['mount']:
        raise ValueError('Select an indexed video on a connected drive.')
    checkpoint(cancel)
    path = archive_index.locate(item,fs)
    result = decode(item,progress,cancel,recognize=True)
    if 'error' in result: raise ValueError(result['error'])
    if result.get('warning'): raise ValueError(result['warning'])
    frames = result['frames']
    if not 1<=len(frames)<=48: raise ValueError('No usable video samples.')
    pictures,vectors = [],[]
    for i,frame in enumerate(frames,1):
        checkpoint(cancel)
        progress(f'Recognizing frame {i} of {len(frames)}')
        jpeg = frame.pop('jpeg')
        raw = base64.b64decode(jpeg,validate=True)
        if hasattr(engine,'classify'):
            tags,vector = engine.classify(raw)
            if vector is not None: vectors.append(pack(vector))
        else:
            tags = engine(raw)
        if tags is None: raise ValueError('Unreadable sample. No results saved.')
        pictures.append(jpeg)
        frame.update(tags=tags,hidden=[])
    payload = json.dumps(pictures).encode()
    with closing(receipts.connect(directory)) as db,db:
        schema(db)
        db.execute('BEGIN IMMEDIATE')
        used = db.execute('SELECT coalesce(sum(length(previews)),0) FROM scene_tags').fetchone()[0]
        key = identity(item)
        if not db.execute('SELECT 1 FROM catalog WHERE uid=? AND pathkey=? AND signature=? AND missing=0',key).fetchone():
            raise ValueError('The indexed version changed. Refresh the library.')
        if path!=archive_index.locate(item,fs): raise ValueError('Video location changed.')
        checkpoint(cancel)
        if not db.execute("""INSERT OR IGNORE INTO scene_tags VALUES(?,?,?,?,?,?,?,?)""",
                (*key,VERSION,uuid.uuid4().hex,labels(result),json.dumps(result),
                 payload if used+len(payload)<=CACHE_LIMIT else None)).rowcount:
            raise ValueError('Saved analysis already exists. Reopen the clip.')
        if len(vectors)==len(frames):
            db.execute('INSERT INTO scene_vectors VALUES(?,?,?,?,?)',(*key,visual_tags.REV,b''.join(vectors)))
        checkpoint(cancel)
    return len(frames)


def load(directory,item):
    with closing(receipts.connect(directory)) as db:
        row = db.execute('SELECT * FROM scene_tags WHERE uid=? AND pathkey=? AND signature=?',
                         identity(item)).fetchone()
        if not row: raise ValueError('Refresh the library to see the latest analysis.')
        return row['revision'],json.loads(row['timeline']),json.loads(row['previews'] or '[]')


def update(directory,item,revision,result):
    with closing(receipts.connect(directory)) as db,db:
        key = (*identity(item),revision)
        if result is None:
            cursor = db.execute('DELETE FROM scene_tags WHERE uid=? AND pathkey=? AND signature=? AND revision=?',key)
        else:
            cursor = db.execute("""UPDATE scene_tags SET labels=?,timeline=?,revision=?
                WHERE uid=? AND pathkey=? AND signature=? AND revision=?""",
                (labels(result),json.dumps(result),uuid.uuid4().hex,*key))
        if cursor.rowcount!=1: raise ValueError('Scene review changed. Reopen the clip.')
