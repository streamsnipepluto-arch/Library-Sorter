"""Match local scene scans to dialogue. Picture inserts never replace the sound bed."""
from bisect import bisect_right
from contextlib import closing
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import re

import archive_index
from duplicates import checkpoint
import incoming_shoots
import media_catalog
import receipts
import rough_cut
import scene_tags
import shoot_alignment
import sorter
import visual_tags
import volumes

STOP = set('the this that what when why how are with from there here then was have has for and but just like about out you your our they them can could would will going get first now into some all these those one see make made doing did does very really yeah gonna'.split())


def terms(text):
    tokens = re.findall(r'[^\W_]+',text.casefold())
    return {w[:-1] if w.endswith('s') and len(w)>4 else w for w in tokens
            if len(w)>2 and w not in STOP and not w.isnumeric()}


def fingerprint(edit):
    payload = json.dumps([edit.ranges,edit.cues],ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def targets(directory,queries,progress,cancel,encoder):
    """Use the installed visual model only. No implicit network access."""
    try:
        import numpy as np
        if encoder is None:
            folder = directory/'visual-model'/visual_tags.REV
            if not folder.is_dir(): return None
            visual_tags.prepare(folder,progress,cancel,download=False)
            encoder = visual_tags.Encoder(folder)
        vectors = []
        for i in range(0,len(queries),16):
            checkpoint(cancel)
            progress(f'Matching dialogue · {i+1} / {len(queries)}')
            vectors.extend(encoder.encode(queries[i:i+16]))
        return np.asarray(vectors,dtype='float32')
    except (ImportError,ValueError,OSError,RuntimeError):
        return None


def slot(edit,shifts,line,duration):
    a,b,_ = edit.cues[line]
    end = edit.parts[-1].end
    length = min(3000,duration,max(1200,b-a))
    if length<900 or length>end: return
    start = min(a,end-length)
    j = bisect_right(shifts,a+length//2)
    if j and shifts[j-1]>=a-300:
        start = max(0,min(shifts[j-1]-length//3,end-length))
    stop = start+length
    for part in edit.parts:
        if part.end<=start: continue
        if part.start>=stop: break
        if part.reason in ('Cutaway','Review'): return
        if 0<start-part.start<250: start = part.start
        if 0<part.end-stop<250: stop = part.end
    if stop-start<=duration: return start,stop


def suggest(directory,state,edit,progress,cancel,encoder=None):
    checkpoint(cancel)
    lines = [(i,terms(text)) for i,(_,_,text) in enumerate(edit.cues) if terms(text)]
    if not lines: return [],False
    excluded = {(g.uid,archive_index.key(c.path.relative_to(c.path.anchor)))
                for g in state.bundle.groups for c in g.clips}
    online = volumes.online()
    shifts = [a for (left,a,x),(b,_,y) in zip(edit.ranges,edit.ranges[1:])
              if a==b and x+a-left!=y]
    hits = [[] for _ in lines]
    by_term = {}
    for n,(_,words) in enumerate(lines):
        for word in words: by_term.setdefault(word,set()).add(n)
    with closing(receipts.connect(directory)) as db:
        media_catalog.schema(db)
        scene_tags.schema(db)
        vectors = targets(directory,[edit.cues[i][2][:100] for i,_ in lines],progress,cancel,encoder)
        query = """SELECT c.uid,c.rel,c.pathkey,c.signature,s.timeline,s.revision,v.vectors,m.tags AS manual
            FROM scene_tags s JOIN catalog c USING(uid,pathkey,signature)
            LEFT JOIN scene_vectors v ON v.uid=s.uid AND v.pathkey=s.pathkey
            AND v.signature=s.signature AND v.encoder=?
            LEFT JOIN visual m ON m.uid=c.uid AND m.pathkey=c.pathkey AND m.signature=c.signature
            WHERE c.missing=0 ORDER BY s.rowid"""
        used_vectors = False
        for index,row in enumerate(db.execute(query,(visual_tags.REV,))):
            checkpoint(cancel)
            if index%50==0: progress(f'Comparing indexed footage · {index+1:,}')
            if row['uid'] not in online or (row['uid'],row['pathkey']) in excluded: continue
            data = json.loads(row['timeline'])
            frames = data['frames']
            duration = int(data['duration']*1000)
            if duration<900 or not frames: continue
            scores = None
            if vectors is not None and row['vectors'] and len(row['vectors'])==2048*len(frames):
                import numpy as np
                matrix = np.frombuffer(row['vectors'],dtype='<f4').reshape(-1,512)
                if np.isfinite(matrix).all():
                    scores = vectors@matrix.T
                    used_vectors = True
            filename = terms(Path(row['rel']).stem) | terms(row['manual'] or '')
            tags = [terms(' '.join(t for t in f['tags'] if t not in f['hidden'])) for f in frames]
            relevant = set()
            for term in filename.union(*tags): relevant.update(by_term.get(term,()))
            if scores is not None: relevant.update(np.flatnonzero(scores.max(axis=1)>=.26).tolist())
            for n in sorted(relevant):
                line,words = lines[n]
                if n%128==0: checkpoint(cancel)
                best = None
                for k,frame in enumerate(frames):
                    matches = words & (filename|tags[k])
                    sim = float(scores[n,k]) if scores is not None else 0
                    if not matches and sim<.26: continue
                    score = len(matches)*.14+len(words & tags[k])*.05+max(0,sim)
                    if best and best[0]>=score: continue
                    where = slot(edit,shifts,line,duration)
                    if not where: break
                    start,end = where
                    at = round(frame['at']*1000)
                    trim = max(0,min(duration-(end-start),at-(end-start)//2))
                    reason = ', '.join(sorted(matches)) or f'Frame similarity {sim:.2f}'
                    best = score,dict(line=line,start=start,end=end,trim=trim,frame=k,
                        duration=duration,reason=reason,**{key:row[key] for key in
                        ('uid','rel','pathkey','signature','revision')})
                if best:
                    hits[n].append(best)
                    hits[n].sort(key=lambda pair:-pair[0])
                    del hits[n][5:]
    ranked = sorted((pair for group in hits for pair in group),key=lambda pair:-pair[0])
    chosen,used = [],set()
    for _,item in ranked:
        checkpoint(cancel)
        key = item['uid'],item['pathkey']
        if key in used or any(item['start']<other['end']+400 and item['end']+400>other['start']
                              for other in chosen): continue
        try:
            path = archive_index.locate(item,sorter)
            item['identity'] = list(sorter.folder_id(path.parent))
        except (OSError,ValueError): continue
        used.add(key)
        chosen.append(item)
    return sorted(chosen,key=lambda v:v['start']),used_vectors


def apply(state,edit,plan):
    if not plan: return edit
    if plan['source']!=fingerprint(edit):
        raise ValueError('Dialogue changed. Review B-roll again or clear it.')
    groups = list(state.bundle.groups)
    inserts = []
    paths = {c.path for g in groups for c in g.clips}
    for item in plan['items']:
        a,b,trim = item['start'],item['end'],item['trim']
        if not (0<=a<b<=edit.parts[-1].end and 0<=trim<=item['duration']-(b-a)
                and (not inserts or a>=inserts[-1].end)):
            raise ValueError('Invalid B-roll range. Review B-roll again.')
        path = archive_index.locate(item,sorter)
        identity = sorter.folder_id(path.parent)
        if list(identity)!=item['identity'] or path in paths:
            raise ValueError('B-roll location changed or already in use. Review the shot.')
        paths.add(path)
        clip = incoming_shoots.Clip(path,tuple(json.loads(item['signature'])),'','',False,item['duration']/1000)
        c = shoot_alignment.Clip(a-trim,a-trim+item['duration'],len(groups),path,0)
        groups.append(incoming_shoots.Suggestion('',item['uid'],path.parent,identity,'B-roll','B-roll','',(clip,)))
        inserts.append(rough_cut.Part(a,b,c,'B-roll'))
    picture = []
    i = 0
    for part in edit.parts:
        cursor = part.start
        while i<len(inserts) and inserts[i].end<=cursor: i += 1
        while i<len(inserts) and inserts[i].start<part.end:
            insert = inserts[i]
            if part.reason in ('Review','Cutaway'):
                raise ValueError('B-roll overlaps an angle change or unresolved shot. Review B-roll again.')
            if cursor<insert.start: picture.append(replace(part,start=cursor,end=insert.start))
            if insert.start>=part.start: picture.append(insert)
            cursor = insert.end
            if cursor>=part.end: break
            i += 1
        if cursor<part.end: picture.append(replace(part,start=cursor))
    bundle = replace(state.bundle,groups=tuple(groups))
    return replace(edit,parts=picture,audio_parts=edit.audio_parts or edit.parts,picture_bundle=bundle)
