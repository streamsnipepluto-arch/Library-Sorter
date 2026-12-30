"""Read-only video coverage plus throughput for the active batch pass."""
from collections import deque
from contextlib import closing
from dataclasses import dataclass
import json
import math
import sqlite3
import time

import media_catalog
import video_analysis
import visual_tags
import volumes


@dataclass(frozen=True)
class Coverage:
    uid: str
    name: str
    online: bool
    total: int
    ready: int
    frames: int
    duration: float
    legacy: int
    unscanned: int

    @property
    def review(self):
        return self.total-self.ready-self.legacy-self.unscanned


def coverage(directory,cancel=None):
    """Count current catalog locations, including disconnected volumes, without loading image blobs."""
    path = directory/'history.sqlite3'
    if not path.is_file(): return []
    mounts = volumes.online()
    with closing(sqlite3.connect(path.absolute().as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
        if cancel is not None: db.set_progress_handler(lambda:int(cancel.is_set()),5000)
        db.execute('BEGIN')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'catalog' not in tables: return []
        def names(table,field):
            return dict(db.execute(f'SELECT uid,{field} FROM {table}')) if table in tables else {}
        labels = names('volume_names','label')
        previous = names('volumes','mount')
        scenes = 'scene_tags' in tables
        vectors = 'scene_vectors' in tables and scenes
        joins = ' LEFT JOIN scene_tags s USING(uid,pathkey,signature)' if scenes else ''
        if vectors: joins += ' LEFT JOIN scene_vectors v USING(uid,pathkey,signature)'
        info = """s.uid IS NOT NULL AS scanned, s.previews IS NOT NULL AS preview,
          CASE WHEN json_valid(s.timeline) THEN json_array_length(s.timeline,'$.frames') END AS n,
          CASE WHEN json_valid(s.timeline) THEN json_extract(s.timeline,'$.duration') END AS seconds""" if scenes else (
          '0 AS scanned,0 AS preview,NULL AS n,NULL AS seconds')
        vector = 'v.encoder=:encoder AND v.vectors IS NOT NULL' if vectors else '0'
        length = 'length(v.vectors)' if vectors else 'NULL'
        sql = f"""WITH items AS (
          SELECT c.uid,c.ext,{info},coalesce({vector},0) AS compatible,{length} AS bytes
          FROM catalog c {joins} WHERE c.missing=0 AND c.ext IN (SELECT value FROM json_each(:video))
        ), status AS (
          SELECT *,CASE
            WHEN NOT scanned AND ext IN (SELECT value FROM json_each(:supported)) THEN 'scan'
            WHEN n BETWEEN 1 AND 48 AND compatible AND bytes=n*2048 THEN 'ready'
            WHEN n BETWEEN 1 AND 48 AND NOT compatible AND preview THEN 'legacy'
            ELSE 'review' END AS state FROM items
        ) SELECT uid,count(*),sum(state='ready'),
          sum(CASE WHEN state='ready' THEN n ELSE 0 END),
          total(CASE WHEN state='ready' AND seconds>0 AND seconds<1e9 THEN seconds END),
          sum(state='legacy'),sum(state='scan') FROM status GROUP BY uid"""
        rows = db.execute(sql,dict(video=json.dumps([ext for ext,kind in media_catalog.TYPES.items() if kind=='Video']),encoder=visual_tags.REV,
                                  supported=json.dumps([ext[1:] for ext in video_analysis.VIDEO])))
        drives = []
        for uid,*counts in rows:
            mount = str(mounts.get(uid) or previous.get(uid) or '')
            name = labels.get(uid) or (mount if uid in mounts else '') or uid[-12:]
            if labels.get(uid) and uid in mounts: name += '  ·  '+mount
            drives.append(Coverage(uid,name,uid in mounts,*counts))
        return sorted(drives,key=lambda d:(not d.online,-d.total,d.name,d.uid))


class Pace:
    """Recent successful decodes. Ignore setup, reused work, failures and interrupted samples."""
    def __init__(self,clock=time.monotonic):
        self.clock = clock
        self.samples = deque(maxlen=12)

    def start(self,control):
        self.start_time = self.clock()
        self.pause = getattr(control,'pause_generation',0)

    def finish(self,control):
        elapsed = self.clock()-self.start_time
        if self.pause==getattr(control,'pause_generation',0) and elapsed>0 and math.isfinite(elapsed):
            self.samples.append(elapsed)

    def metrics(self):
        return dict(measured=len(self.samples),seconds=sum(self.samples))


def performance(job,active,paused=False,elapsed_in_clip=0):
    count,elapsed = job.get('measured',0),job.get('seconds',0)
    if (type(count)!=int or not 1<=count<=12 or type(elapsed) not in (float,int)
            or not 0<elapsed<1e12 or paused):
        return None,None
    rate = count*60/elapsed
    left = job['total']-job['new']-job['reused']-job['failed']
    eta = left*elapsed/count if active and left>0 and count>=3 and job.get('stage')=='scanning' else None
    if eta is not None:
        # Count down within a typical clip. Once overdue, do not promise a zero ETA.
        if elapsed_in_clip>=eta: eta = None
        else: eta -= min(elapsed_in_clip,elapsed/count)
    return rate,eta
