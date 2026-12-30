"""Reviewable removals in original cut time. No media writes."""
from bisect import bisect_right
from contextlib import closing
from dataclasses import dataclass,replace
import json
import re

import dialogue_edit
import transcript_library as library


def measure(chunks,quiet):
    """Pass PCM through unchanged. Both channels must stay below -42 dBFS RMS."""
    import numpy as np
    pending = b''
    at = 0
    first = None
    step = 20*192
    for chunk in chunks:
        data = pending+chunk
        size = len(data)//step*step
        pending = data[size:]
        if size:
            frames = np.frombuffer(data[:size],dtype='<i2').reshape(-1,960,2).astype('float32')
            low = (frames**2).mean(axis=1).max(axis=1)<(32768*10**(-42/20))**2
            for silent in low:
                if silent:
                    if first is None: first = at
                elif first is not None:
                    if at-first>=800: quiet.append([first,at])
                    first = None
                at += 20
        yield chunk
    if first is not None and at-first>=800: quiet.append([first,at])


@dataclass(frozen=True)
class Suggestion:
    start: int
    end: int
    kind: str
    line: int
    context: str
    # Character positions in the original caption, independent of earlier removals.
    left: int = 0
    right: int = 0


def candidates(record,evidence):
    if not evidence or 'words' not in evidence or record.missing: return []
    words = evidence['words']
    quiet = evidence['quiet']
    result = []
    word_ends = [w[1] for w in words]
    wi = qi = 0
    for i,(a,b,text) in enumerate(record.cues):
        if i:
            prev = record.cues[i-1][1]
            while qi<len(quiet) and quiet[qi][1]<=prev: qi += 1
            k = qi
            while k<len(quiet) and quiet[k][0]<a:
                start,end = max(prev,quiet[k][0]),min(a,quiet[k][1])
                next_word = bisect_right(word_ends,start)
                if end-start>=800 and (next_word==len(words) or words[next_word][0]>=end):
                    result.append(Suggestion(start+160,end-160,'Silence',i,
                                             record.cues[i-1][2][-32:]+'  →  '+text))
                k += 1
        while wi<len(words) and words[wi][1]<=a: wi += 1
        j = wi
        while j<len(words) and words[j][0]<b: j += 1
        line = words[wi:j]
        if not line or line[0][0]!=a or line[-1][1]!=b: continue
        raw = ''.join(w[2] for w in line)
        if raw.strip()!=text: continue
        pos = -len(raw)+len(raw.lstrip())
        spans = []
        last = a
        for start,end,token in line:
            if not last<=start<end<=b: break
            last = end
            spans.append((max(0,pos),min(len(text),pos+len(token))))
            pos += len(token)
        if len(spans)!=len(line): continue
        tokens = [w[2].strip().casefold().strip('.,!?;:…“”"') for w in line]
        n = 0
        while n<len(line):
            token = tokens[n]
            size = 1
            kind = None
            if re.fullmatch(r'u+h+|u+m+|e+r+m+',token):
                kind = 'Filler'
            elif (token.endswith(('-', '—')) and len(token)>=3 and n+1<len(line)
                  and tokens[n+1].startswith(token[:-1])):
                kind = 'False start'
            else:
                for count in range(min(5,(len(line)-n)//2),0,-1):
                    phrase = tokens[n:n+count]
                    if (all(t.isalpha() for t in phrase) and
                            phrase==tokens[n+count:n+2*count]):
                        size,kind = count,'Repeat'
                        break
            if kind:
                start,end = line[n][0],line[n+size-1][1]
                left,right = spans[n][0],spans[n+size-1][1]
                if 80<=end-start<=(1200 if size==1 else 3000):
                    result.append(Suggestion(start,end,kind,i,
                        text[:left]+' ['+text[left:right].strip()+'] '+text[right:].lstrip(),left,right))
            n += size
    return sorted(result,key=lambda item:item.start)


def build(parts,record,selected):
    """Complement the checked intervals, keeping all unselected pauses and picture."""
    duration = parts[-1].end-parts[0].start
    keep,ends,removed,changes = [],[],[0],{}
    cursor = 0
    for item in sorted(selected,key=lambda x:x.start):
        a,b = item.start,item.end
        if not cursor<=a<b<=duration: raise ValueError('Invalid or overlapping cleanup intervals.')
        if cursor<a: keep.append([cursor,a,''])
        if item.kind!='Silence':
            changes.setdefault(item.line,[]).append(item)
        ends.append(b)
        removed.append(removed[-1]+b-a)
        cursor = b
    if cursor<duration: keep.append([cursor,duration,''])
    if not keep: raise ValueError('Keep at least part of the cut.')
    spans = replace(record,cues=keep,speakers=['']*len(keep))
    edit = dialogue_edit.assemble(parts,spans,list(range(len(keep))))
    edit.cues,edit.speakers = [],[]
    def shift(ms): return ms-removed[bisect_right(ends,ms)]
    for i,(a,b,text) in enumerate(record.cues):
        for item in reversed(changes.get(i,[])):
            text = text[:item.left]+text[item.right:]
        text = text.strip()
        if text and shift(a)<shift(b):
            edit.cues.append([shift(a),shift(b),text])
            edit.speakers.append(record.speakers[i])
    return edit


def connect(directory):
    db = library.connect(directory)
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS cleanup_edits(
            id INTEGER PRIMARY KEY, transcript INTEGER NOT NULL, name TEXT NOT NULL,
            checks TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP)""")
        return db
    except Exception:
        db.close()
        raise


def evidence(directory,number):
    with closing(connect(directory)) as db:
        row = db.execute('SELECT data FROM speech_timing WHERE transcript=?',(number,)).fetchone()
        return json.loads(row[0]) if row else None


def save(directory,project,source,record,name,selected,timing,transitions=None):
    name = name.strip()
    if not name.isprintable() or not 1<=len(name)<=100: raise ValueError('Enter a short edit name.')
    if not selected: raise ValueError('Check at least one suggestion.')
    with closing(connect(directory)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        latest = db.execute('SELECT MAX(id) FROM dialogue WHERE project=? AND source=?',
                            (project,source)).fetchone()[0]
        if latest!=record.id: raise ValueError('Transcript changed. Reopen the preview.')
        db.execute('INSERT OR IGNORE INTO speech_timing VALUES(?,?)',(record.id,json.dumps(timing)))
        saved = [[s.start,s.end,s.kind] for s in selected]
        if transitions: saved = dict(checks=saved,transitions=transitions)
        db.execute('INSERT INTO cleanup_edits(transcript,name,checks) VALUES(?,?,?)',
                   (record.id,name,json.dumps(saved)))


def history(directory,number):
    with closing(connect(directory)) as db:
        return db.execute("""SELECT e.id,e.name,datetime(e.created,'localtime'),e.checks
            FROM cleanup_edits e JOIN dialogue d ON d.id=e.transcript JOIN dialogue current
            ON current.id=? AND d.project=current.project AND d.source=current.source
            AND d.payload=current.payload ORDER BY e.id DESC""",(number,)).fetchall()


def restore(checks,items,options=None):
    payload = json.loads(checks)
    prefs = {}
    if isinstance(payload,dict):
        prefs = payload['transitions']
        payload = payload['checks']
    chosen = {tuple(row) for row in payload}
    indices = [i for i,s in enumerate(items) if (s.start,s.end,s.kind) in chosen]
    if len(indices)!=len(chosen): raise ValueError('Suggestions changed. Review this transcript again.')
    if options is not None:
        options.clear()
        options.update(prefs)
    return indices
