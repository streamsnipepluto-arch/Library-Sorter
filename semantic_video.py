"""Local text-to-frame ranking for indexed scene scans. Never open originals."""
import base64
from contextlib import closing
import heapq
import json

from duplicates import checkpoint
import media_catalog
import receipts
import scene_tags
import visual_tags
import volumes

LIMIT = 50
SOURCE = """ FROM scene_tags s JOIN catalog c USING(uid,pathkey,signature)
             LEFT JOIN scene_vectors v USING(uid,pathkey,signature)
             WHERE c.missing=0 AND s.rowid>? ORDER BY s.rowid LIMIT 1"""


def backfill(db,row,frames,encoder,cancel):
    """Commit complete clips independently. Never attach an old scan to a new revision."""
    if not row['images']: return None
    pictures = json.loads(row['images'])
    if len(pictures)!=len(frames): return None
    parts = []
    for picture in pictures:
        checkpoint(cancel)
        vector = encoder.image(base64.b64decode(picture,validate=True))
        if vector is None: return None
        parts.append(scene_tags.pack(vector))
    data = b''.join(parts)
    checkpoint(cancel)
    with db:
        changed = db.execute("""INSERT OR REPLACE INTO scene_vectors
            SELECT uid,pathkey,signature,?,? FROM scene_tags WHERE rowid=? AND revision=? AND previews IS NOT NULL""",
            (visual_tags.REV,data,row['id'],row['revision'])).rowcount
    return data if changed else None


def search(directory,query,progress,cancel,*,encoder=None,all_frames=False):
    query = query.strip()
    if not query or len(query)>512: raise ValueError('Describe a shot in 1–512 characters.')
    checkpoint(cancel)
    online = set(volumes.online())
    best = []
    scanned = skipped = count = created = after = 0
    with closing(receipts.connect(directory)) as db:
        media_catalog.schema(db)
        scene_tags.schema(db)
        if not db.execute('SELECT 1'+SOURCE,(0,)).fetchone():
            return [],0,0,0
        if encoder is None:
            folder = directory/'visual-model'/visual_tags.REV
            visual_tags.prepare(folder,progress,cancel,download=False)
            encoder = visual_tags.Encoder(folder)
        try:
            import numpy as np
            target = encoder.encode([query])[0]
            scene_tags.pack(target)
        except ImportError as exc:
            raise ValueError('Run Scan scenes to set up local recognition tools.') from exc
        while True:
            checkpoint(cancel)
            row = db.execute("""SELECT s.rowid id,s.uid,s.pathkey,s.signature,c.rel,s.revision,s.timeline,
                v.vectors,CASE WHEN v.encoder IS NOT ? OR v.vectors IS NULL THEN s.previews END images,
                v.encoder"""+SOURCE,(visual_tags.REV,after)).fetchone()
            if row is None: break
            after = row['id']
            frames = json.loads(row['timeline'])['frames']
            data = row['vectors']
            if row['encoder']!=visual_tags.REV or data is None:
                progress(f'Preparing earlier scene scans · {created:,} clips indexed')
                data = backfill(db,row,frames,encoder,cancel)
                if data: created += 1
            if not data or len(data)!=len(frames)*512*4:
                skipped += 1
                continue
            vectors = np.frombuffer(data,dtype='<f4').reshape(-1,512)
            scores = vectors@target
            if not np.isfinite(scores).all():
                skipped += 1
                continue
            scanned += 1
            count += len(frames)
            if scanned==1 or scanned%100==0:
                progress(f'Searching {scanned:,} clips · {count:,} frames')
            seen = set()
            for i in sorted(range(len(frames)),key=lambda j:-scores[j]):
                frame = frames[i]
                if not all_frames and frame['scene'] in seen: continue
                seen.add(frame['scene'])
                score = float(scores[i])
                # Unique row/frame keys also make equal scores deterministic.
                key = (score,-after,-i)
                if len(best)==LIMIT and key<=best[0][:3]: break
                item = {k:row[k] for k in ('uid','pathkey','signature','rel','revision')}
                item.update(at=frame['at'],scene=frame['scene'],index=i,score=score,
                            online=row['uid'] in online,jpeg=None)
                heapq.heappush(best,(*key,item))
                if len(best)>LIMIT: heapq.heappop(best)
        results = []
        for _,neg_id,_,item in sorted(best,reverse=True):
            checkpoint(cancel)
            record = db.execute('SELECT previews FROM scene_tags WHERE rowid=? AND revision=?',
                                (-neg_id,item['revision'])).fetchone()
            if not record: continue
            if record[0]:
                item['jpeg'] = base64.b64decode(json.loads(record[0])[item['index']])
            results.append(item)
    return results,scanned,count,skipped
