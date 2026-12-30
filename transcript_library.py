"""Versioned local dialogue stored alongside rough cuts. No media access for searches."""
from bisect import bisect_right
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sqlite3
import unicodedata

import camera_angles
import cut_projects as cuts
from cut_playback import Sequence
import rough_cut


@dataclass(frozen=True)
class Transcript:
    id: int
    language: str
    missing: int
    cues: list
    speakers: list


def key(rows,mix):
    data = json.dumps([rows,mix],sort_keys=True,allow_nan=False,separators=(',',':'))
    return hashlib.sha256(data.encode()).hexdigest()


def assembly(state):
    windows = camera_angles.windows(state.data,include_all=True)
    return rough_cut.assemble(windows,state.cache,state.edits,state.minimum*1000)


def normalize(text):
    return ' '.join(unicodedata.normalize('NFKC',text).casefold().split())


def connect(directory):
    db = sqlite3.connect(Path(directory)/cuts.DB,timeout=3)
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS dialogue(
            id INTEGER PRIMARY KEY,project TEXT NOT NULL,revision INTEGER NOT NULL,
            source TEXT NOT NULL,language TEXT,missing INTEGER NOT NULL,
            payload TEXT NOT NULL,words TEXT NOT NULL,voices TEXT NOT NULL,
            created TEXT DEFAULT CURRENT_TIMESTAMP)""")
        db.execute('CREATE INDEX IF NOT EXISTS by_cut ON dialogue(project,source,id)')
        db.execute("CREATE TABLE IF NOT EXISTS speech_timing(transcript INTEGER PRIMARY KEY,data TEXT NOT NULL)")
        return db
    except Exception:
        db.close()
        raise


def latest(directory,project,source,before=None):
    with closing(connect(directory)) as db:
        row = db.execute("""SELECT id,language,missing,payload FROM dialogue
            WHERE project=? AND source=? AND (? IS NULL OR id<?) ORDER BY id DESC LIMIT 1""",
            (project,source,before,before)).fetchone()
        if row: return Transcript(*row[:3],*json.loads(row[3]))


def save(directory,revision,source,language,missing,cues,speakers,expected,timing=None):
    state = cuts.load(directory,revision)
    seq = Sequence(state.bundle,assembly(state))
    if source!=key(seq.rows,state.mix):
        raise ValueError('Cut or mix changed. Save this cut before attaching a transcript.')
    if not cues or len(cues)!=len(speakers): raise ValueError('Incomplete transcript.')
    last = 0
    for a,b,text in cues:
        if not (type(a)==type(b)==int and last<=a<b<=seq.duration and text.strip()):
            raise ValueError('Invalid caption timing or empty text.')
        last = b
    payload = json.dumps([cues,speakers],ensure_ascii=False)
    words = normalize(' '.join(c[2] for c in cues))
    voices = '\n'.join(map(normalize,speakers))
    with closing(connect(directory)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        current = db.execute('SELECT max(id) FROM dialogue WHERE project=? AND source=?',
                             (revision.project,source)).fetchone()[0]
        if current!=expected: raise ValueError('Transcript changed elsewhere. Reopen this preview.')
        row = db.execute("""INSERT INTO dialogue(project,revision,source,language,missing,payload,words,voices)
                         VALUES (?,?,?,?,?,?,?,?)""",
                         (revision.project,revision.number,source,language,missing,payload,words,voices))
        if isinstance(timing,int):
            db.execute('''INSERT INTO speech_timing SELECT ?,t.data FROM speech_timing t
                          JOIN dialogue d ON d.id=t.transcript WHERE d.id=? AND d.project=? AND d.source=?''',
                       (row.lastrowid,timing,revision.project,source))
        elif timing is not None:
            db.execute('INSERT INTO speech_timing VALUES(?,?)',(row.lastrowid,json.dumps(timing)))
        return Transcript(row.lastrowid,language,missing,*json.loads(payload))


def search(directory,phrase='',speaker='',offset=0,limit=100):
    """Literal phrases may span caption breaks. Results point to the first word."""
    needle,voice = normalize(phrase),normalize(speaker)
    if not (Path(directory)/cuts.DB).exists(): return []
    hits = []
    with closing(connect(directory)) as db:
        rows = db.execute("""SELECT d.id,d.project,d.revision,c.name,d.source,d.payload,d.words
            FROM dialogue d JOIN cuts c ON c.project=d.project AND c.number=d.revision
            WHERE d.id IN (SELECT max(id) FROM dialogue GROUP BY project,source)
            AND instr(d.words,?) AND instr(d.voices,?) ORDER BY d.id DESC""",(needle,voice))
        for ident,project,number,name,source,payload,words in rows:
            cues,names = json.loads(payload)
            starts = []
            cursor = 0
            for a,b,text in cues:
                starts.append(cursor)
                cursor += len(normalize(text))+1
            for i,(a,b,text) in enumerate(cues):
                if voice not in normalize(names[i]): continue
                if needle:
                    pos = words.find(needle,starts[i],starts[i]+len(normalize(text))+len(needle)-1)
                    if pos<0: continue
                    end = bisect_right(starts,pos+len(needle)-1)
                    text = ' '.join(c[2] for c in cues[i:end])
                elif not voice and i: break
                if offset:
                    offset -= 1
                    continue
                hits.append((text,names[i],name,number,a,project,source,ident))
                if len(hits)>=limit: return hits
    return hits


def versions(directory,project,source):
    with closing(connect(directory)) as db:
        return db.execute("""SELECT id,revision,datetime(created,'localtime') FROM dialogue
            WHERE project=? AND source=? ORDER BY id DESC""",(project,source)).fetchall()
