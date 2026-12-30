"""Read-only suggestions for watched video versions. Approval uses the camera workflow."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass,replace
from datetime import datetime,timedelta
import json
from pathlib import Path
import re
import time

import archive_index
import creative
import duplicates
import media_metadata
import pipelines
import receipts
import shoot
import sorter as fs
import video_events
import volumes


def capture(db,query,args,progress,cancel,scheduled):
    """Enrich only uncached versions in this inventory or live event set."""
    db.execute("""CREATE TABLE IF NOT EXISTS shoot_hints(
        uid TEXT,pathkey TEXT,signature TEXT,version INTEGER,captured TEXT,camera TEXT,status TEXT,
        PRIMARY KEY(uid,pathkey))""")
    sql = ('SELECT c.uid,c.pathkey,c.rel,c.signature,c.modified,c.ext'+query+
           ' AND NOT EXISTS(SELECT 1 FROM shoot_hints h WHERE h.uid=c.uid AND h.pathkey=c.pathkey'
           ' AND h.signature=c.signature AND h.version=?) AND c.pathkey>? ORDER BY c.pathkey LIMIT 128')
    after = ''
    count = 0
    while True:
        duplicates.checkpoint(cancel)
        rows = db.execute(sql,(*args,media_metadata.VERSION,after)).fetchall()
        if not rows: break
        after = rows[-1]['pathkey']
        pending = []
        for row in rows:
            duplicates.checkpoint(cancel)
            if pipelines.TYPES.get(creative.MEDIA.get(row['ext']))!='Video': continue
            if scheduled and row['modified']>time.time()-120: continue
            try:
                path = archive_index.locate(row,fs)
                if not video_events.available(path): continue
                info = media_metadata.extract(path,json.loads(row['signature'])[2])
                if info.status=='Unavailable' or archive_index.locate(row,fs)!=path: continue
            except (OSError,ValueError,OverflowError):
                continue
            stamp = info.date if pipelines.shooting_day(info)!='Undated' else ''
            pending.append((row['uid'],row['pathkey'],row['signature'],media_metadata.VERSION,
                            stamp,info.camera,info.status))
            count += 1
            if count==1 or count%100==0: progress(f'Reading shoot details · {count:,} clips')
        with db: db.executemany('INSERT OR REPLACE INTO shoot_hints VALUES(?,?,?,?,?,?,?)',pending)
    return count


def clean(value,fallback):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]',' ',value)
    value = ' '.join(value.split())[:80].rstrip(' .')
    return value if shoot.valid_name(value) else fallback


def event(root,relative):
    for part in relative.parent.parts:
        if not re.fullmatch(r'dcim|private|video[s]?|footage|clips?|\d{3}[a-z0-9_]{4,6}|camera[ _-]?[a-z0-9]',part,re.I):
            return part
    return root.name


@dataclass(frozen=True)
class Clip:
    path: Path
    sig: tuple
    stamp: str
    status: str
    recorded: bool
    duration: float = 0.0


@dataclass(frozen=True)
class Suggestion:
    watch: str
    uid: str
    root: Path
    identity: tuple
    title: str
    camera: str
    layout: str
    clips: tuple

    @property
    def window(self):
        if not self.clips[0].stamp: return 'Undated · review'
        first,last = (datetime.fromisoformat(c.stamp) for c in (self.clips[0],self.clips[-1]))
        return first.strftime('%Y-%m-%d  %H:%M')+(' – '+last.strftime('%H:%M') if first!=last else '')


def split(job,root,rows,cancel):
    groups = defaultdict(list)
    for r in rows:
        duplicates.checkpoint(cancel)
        rel = Path(r['rel']).relative_to(job['rel'])
        if '..' in rel.parts or rel.anchor: continue
        name = clean(event(root,rel),'Shoot')
        stamp = r['captured']
        day = stamp[:10] or 'Undated'
        model = clean(r['camera'],'Unknown camera')
        # Do not assume two unidentified cameras or undated subfolders are the same.
        source = str(rel.parent) if not stamp or model=='Unknown camera' else ''
        seconds = r['duration']
        if type(seconds) not in (int,float) or not 0<seconds<=86400: seconds = 0.
        groups[name,day,model,source].append(Clip(root/rel,tuple(json.loads(r['signature'])),
                                                  stamp,r['status'],bool(r['recorded']),seconds))
    for (name,day,model,source),clips in groups.items():
        sessions = [[]]
        last = None
        for clip in sorted(clips,key=lambda c:(c.stamp,str(c.path))):
            when = datetime.fromisoformat(clip.stamp).replace(tzinfo=None) if clip.stamp else None
            if last and when-last>=timedelta(hours=3): sessions.append([])
            sessions[-1].append(clip)
            last = when
        layout = 'Convention' if re.search(r'\b(comic[ -]?con|convention|expo)\b',name,re.I) else 'Standard'
        for session in sessions:
            title = name
            if name.casefold() in ('dcim','footage','imports','inbox','camera inbox','video','videos','shoot'):
                title = 'Shoot '+day
            if len(sessions)>1: title += ' '+session[0].stamp[11:16].replace(':','')
            yield Suggestion(job['id'],job['uid'],root,tuple(job['identity']),title,model,layout,tuple(session))


def discover(directory,progress,cancel,include_recorded=False):
    import media_batch
    jobs = media_batch.watches(directory)
    result,offline = [],0
    if not (directory/'history.sqlite3').exists(): return [],0
    with closing(receipts.connect(directory)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='shoot_hints'").fetchone(): return [],0
        db.execute('CREATE TEMP TABLE copied AS SELECT l.src_vol uid,l.src_rel rel,l.original signature '
                   "FROM locations l JOIN entries e ON e.id=l.entry WHERE e.kind='copy' AND e.state='done' AND e.batch LIKE '%-CAMERA-%'")
        db.execute('CREATE INDEX copied_versions ON copied(uid,rel,signature)')
        scenes = db.execute("SELECT 1 FROM sqlite_master WHERE name='scene_tags'").fetchone()
        duration = "CASE WHEN json_valid(s.timeline) THEN json_extract(s.timeline,'$.duration') END" if scenes else "NULL"
        join = "LEFT JOIN scene_tags s USING(uid,pathkey,signature)" if scenes else ""
        for job in jobs:
            duplicates.checkpoint(cancel)
            try: root = media_batch.locate(job)
            except (ValueError,OSError):
                offline += 1
                continue
            progress('Grouping footage · '+root.name)
            prefix = archive_index.key(job['rel'])
            rows = db.execute(f"""SELECT c.rel,c.signature,h.camera,h.captured,h.status,{duration} AS duration,
                EXISTS(SELECT 1 FROM copied p WHERE p.uid=c.uid AND p.rel=c.rel AND p.signature=c.signature) recorded
                FROM catalog c JOIN shoot_hints h USING(uid,pathkey,signature) {join}
                WHERE c.uid=? AND c.pathkey>=? AND c.pathkey<? AND c.missing=0 AND h.version=?""",
                (job['uid'],prefix+'/',prefix+'0',media_metadata.VERSION))
            for group in split(job,root,rows,cancel):
                clips = tuple(c for c in group.clips if include_recorded or not c.recorded)
                if clips: result.append(replace(group,clips=clips))
    return sorted(result,key=lambda x:(x.clips[-1].stamp,x.title,x.camera),reverse=True),offline


def scope(directory,suggestion,sources,parents,title):
    import media_batch
    jobs = media_batch.watches(directory)
    from cross_camera import members
    groups = members(suggestion)
    if len(sources)!=len(groups): raise ValueError('Camera selection changed.')
    selected = {}
    for group,source in zip(groups,sources):
        job = next((j for j in jobs if j['id']==group.watch),None)
        if (not job or tuple(job['identity'])!=group.identity or media_batch.locate(job)!=group.root
                or source.path!=group.root or source.uid!=group.uid):
            raise ValueError('Watched folder changed. Refresh incoming shoots.')
        for clip in group.clips:
            if clip.path in selected or not clip.path.is_relative_to(group.root):
                raise ValueError('Overlapping or invalid camera selection.')
            selected[clip.path] = (clip.sig,source)
    for parent in parents:
        uid,rel = volumes.key(parent/title)
        for j in jobs:
            if j['uid']==uid and (Path(rel).is_relative_to(j['rel']) or Path(j['rel']).is_relative_to(rel)):
                raise ValueError('Choose destinations outside all watched folders.')
    return selected
