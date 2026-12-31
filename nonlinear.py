"""Linked picture and sound edits on an immutable rough-cut revision."""
from bisect import bisect_right
from contextlib import closing
from dataclasses import replace
from itertools import accumulate
import json
import math
from pathlib import Path
import sqlite3


class Sequence:
    """Each segment is (original shot index, inclusive in, exclusive out) in ms."""
    def __init__(self,shots,fps):
        if not shots: raise ValueError('Empty cut.')
        self.shots = tuple(shots)
        self.minimum = math.ceil(1000/float(fps))
        self.base = tuple((i,0,p.end-p.start) for i,p in enumerate(shots))
        self.undo,self.redo = [],[]
        self.set(self.base)

    def set(self,items):
        if not items: raise ValueError('Keep at least one segment.')
        for i,a,b in items:
            if not (all(type(v) is int for v in (i,a,b)) and 0<=i<len(self.base)
                    and 0<=a<b<=self.base[i][2] and b-a>=min(self.minimum,self.base[i][2])):
                raise ValueError('Keep at least one frame inside the original shot.')
        ends = tuple(accumulate((b-a for i,a,b in items),initial=0))
        if ends[-1]>2147483647: raise ValueError('Sequence exceeds playback range.')
        self.items,self.edges = tuple(items),ends

    def at(self,ms):
        return max(0,min(len(self.items)-1,bisect_right(self.edges,ms)-1))

    def change(self,items):
        if items==self.items: return
        old = self.items
        self.set(items)
        self.undo.append(old)
        del self.undo[:-80]
        self.redo.clear()

    def replay(self,forward=False):
        src,dst = (self.redo,self.undo) if forward else (self.undo,self.redo)
        if src:
            dst.append(self.items)
            self.set(src.pop())

    def splice(self,i,*pieces):
        self.change(self.items[:i]+pieces+self.items[i+1:])

    def split(self,ms):
        i = self.at(ms)
        k,a,b = self.items[i]
        cut = a+ms-self.edges[i]
        if not a<cut<b: raise ValueError('Move the playhead inside a clip.')
        self.splice(i,(k,a,cut),(k,cut,b))

    def trim(self,i,a,b):
        self.splice(i,(self.items[i][0],a,b))

    def snap(self,ms,radius):
        i = self.at(ms)
        nearest = min(self.edges[i:i+2],key=lambda t:abs(t-ms))
        return nearest if abs(nearest-ms)<=radius else ms

    def move(self,i,ms):
        """Insert before the indicated time in the pre-move timeline."""
        if not 0<=ms<=self.edges[-1]: raise ValueError('Drop inside the timeline.')
        if self.edges[i]<=ms<=self.edges[i+1]: return self.edges[i]
        j = self.at(ms)
        moving = self.items[i]
        k,a,b = self.items[j]
        cut = a+ms-self.edges[j]
        pieces = []
        for n,item in enumerate(self.items):
            if n==i: continue
            if n!=j: pieces.append(item)
            else:
                if cut>a: pieces.append((k,a,cut))
                pieces.append(moving)
                if cut<b: pieces.append((k,cut,b))
        self.change(tuple(pieces))
        return ms-(moving[2]-moving[1] if i<j else 0)

    def build(self,mix):
        parts,ranges = [],[]
        for start,(i,a,b) in zip(self.edges,self.items):
            shot = self.shots[i]
            delta = start-shot.start-a
            c = shot.clip
            if c: c = replace(c,start=c.start+delta,end=c.end+delta)
            end = start+b-a
            parts.append(replace(shot,start=start,end=end,clip=c))
            ranges.append((start,end,shot.start+a-self.shots[0].start))
        return parts,dict(mix,dialogue_ranges=ranges) if mix else None


class History:
    def __init__(self,directory,revision):
        self.path = Path(directory)/'sequences.sqlite3'
        self.key = (revision.project,revision.number)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS versions(
              project TEXT, revision INTEGER, version INTEGER, parent INTEGER,
              created TEXT DEFAULT CURRENT_TIMESTAMP, payload TEXT NOT NULL,
              PRIMARY KEY(project,revision,version))""")

    def list(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("""SELECT version,parent,datetime(created,'localtime') FROM versions
               WHERE project=? AND revision=? ORDER BY version DESC""",self.key).fetchall()

    def save(self,sequence,parent,expected):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            latest = db.execute('SELECT MAX(version) FROM versions WHERE project=? AND revision=?',self.key).fetchone()[0] or 0
            if latest!=expected: raise ValueError('Sequence changed elsewhere. Reopen the editor.')
            db.execute('INSERT INTO versions(project,revision,version,parent,payload) VALUES(?,?,?,?,?)',
                       (*self.key,latest+1,parent,json.dumps(sequence.items)))
            return latest+1

    def read(self,sequence,version):
        if not version: return sequence.base
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute('SELECT payload FROM versions WHERE project=? AND revision=? AND version=?',
                             (*self.key,version)).fetchone()
        if not row: raise ValueError('Missing sequence version.')
        return tuple(tuple(item) for item in json.loads(row[0]))
