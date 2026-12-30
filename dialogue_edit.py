"""Non-destructive dialogue assemblies tied to exact transcript versions."""
from bisect import bisect_right
from contextlib import closing
from dataclasses import dataclass,replace
import json

import rough_cut
import transcript_library as library


@dataclass
class Edit:
    parts: list
    cues: list
    speakers: list
    ranges: list
    audio_parts: list | None = None
    fades: tuple = ()
    picture_bundle: object = None
    framing: str = "Original"
    transcript_id: int | None = None


def assemble(parts,record,order):
    if not order: raise ValueError('Add a line to the edit first.')
    if any(type(i)!=int or not 0<=i<len(record.cues) for i in order) or len(set(order))!=len(order):
        raise ValueError('Invalid dialogue selection.')
    starts = [part.start for part in parts]
    origin = starts[0]
    out = Edit([],[],[],[],transcript_id=record.id)
    at = 0
    for i in order:
        a,b,text = record.cues[i]
        if not 0<=a<b<=parts[-1].end-origin:
            raise ValueError('Caption outside the source timeline.')
        delta = at-a-origin
        j = bisect_right(starts,origin+a)-1
        while j<len(parts) and starts[j]<origin+b:
            part = parts[j]
            clip = part.clip
            if clip: clip = replace(clip,start=clip.start+delta,end=clip.end+delta)
            out.parts.append(rough_cut.Part(max(part.start,origin+a)+delta,
                                            min(part.end,origin+b)+delta,clip,part.reason))
            j += 1
        out.ranges.append((at,at+b-a,a))
        out.cues.append([at,at+b-a,text])
        out.speakers.append(record.speakers[i])
        at += b-a
    return out


def connect(directory):
    db = library.connect(directory)
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS dialogue_edits(
            id INTEGER PRIMARY KEY, transcript INTEGER NOT NULL, name TEXT NOT NULL,
            selection TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP)""")
        db.execute('CREATE INDEX IF NOT EXISTS by_transcript ON dialogue_edits(transcript,id)')
        return db
    except Exception:
        db.close()
        raise


def save(directory,project,source,record,parts,name,order,transitions=None):
    save_batch(directory,project,source,record,parts,[(name,order,transitions)])


def save_batch(directory,project,source,record,parts,drafts):
    rows = []
    for name,order,transitions in drafts:
        name = name.strip()
        if not name.isprintable() or not 1<=len(name)<=100:
            raise ValueError('Use a name of 1–100 printable characters.')
        assemble(parts,record,order)
        data = dict(order=order,transitions=transitions) if transitions else order
        rows.append((record.id,name,json.dumps(data)))
    if not rows: raise ValueError('Check one or more drafts.')
    with closing(connect(directory)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        latest = db.execute('SELECT MAX(id) FROM dialogue WHERE project=? AND source=?',
                            (project,source)).fetchone()[0]
        if latest!=record.id: raise ValueError('The transcript changed. Reopen it before saving.')
        db.executemany('INSERT INTO dialogue_edits(transcript,name,selection) VALUES(?,?,?)',rows)


def history(directory,project,source):
    with closing(connect(directory)) as db:
        return db.execute("""SELECT e.id,e.name,e.transcript,datetime(e.created,'localtime')
            FROM dialogue_edits e JOIN dialogue d ON d.id=e.transcript
            WHERE d.project=? AND d.source=? ORDER BY e.id DESC""",(project,source)).fetchall()


def load(directory,project,source,number,current,options=None):
    with closing(connect(directory)) as db:
        row = db.execute("""SELECT e.selection,d.payload FROM dialogue_edits e
            JOIN dialogue d ON d.id=e.transcript WHERE d.project=? AND d.source=? AND e.id=?""",
            (project,source,number)).fetchone()
    if not row: raise ValueError('Saved edit unavailable.')
    order = json.loads(row[0])
    prefs = {}
    if isinstance(order,dict):
        prefs = order['transitions']
        order = order['order']
    original = json.loads(row[1])[0]
    # Corrected wording and speaker names may change. Never guess after retiming.
    by_time = {(a,b):i for i,(a,b,_) in enumerate(current.cues)}
    if (not isinstance(order,list) or not order or
            any(type(i)!=int or not 0<=i<len(original) for i in order) or len(set(order))!=len(order)):
        raise ValueError('Damaged dialogue edit.')
    try:
        restored = [by_time[tuple(original[i][:2])] for i in order]
        if options is not None:
            options.clear()
            options.update(prefs)
        return restored
    except KeyError as ex:
        raise ValueError('Caption timing changed. Restore the original transcript in History.') from ex
