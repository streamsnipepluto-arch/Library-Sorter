"""Append-only rough cut revisions. No media reads are required to edit offline."""
import cut_mix
from contextlib import closing
from dataclasses import asdict,dataclass
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid

import camera_angles as angles
import cross_camera as cross
import incoming_shoots as incoming
import nle_export
import rough_cut
import shoot_alignment
import volumes

DB = 'rough-cuts.sqlite3'


@dataclass(frozen=True)
class Revision:
    project: str
    number: int
    name: str
    parent: int
    created: str
    shots: int
    pending: int


@dataclass
class State:
    bundle: object
    data: object
    cache: dict
    edits: dict
    minimum: int
    fps: str
    suffix: str
    selected: int
    mix: dict | None = None


def encode(state):
    groups = []
    for g in state.bundle.groups:
        group = asdict(g)
        group['root'] = str(g.root)
        for record in group['clips']:
            record['path'] = str(record['path'].relative_to(g.root))
        groups.append(group)
    offsets = [asdict(v) if isinstance(v,cross.Drift) else v for v in state.bundle.corrections]
    windows = list(angles.windows(state.data,include_all=True))
    decisions = []
    for i,w in enumerate(windows):
        item = dict(start=w.start,end=w.end)
        if w.start in state.edits:
            choice = state.edits[w.start]
            item['edit'] = None if choice is None else w.clips.index(choice)
        r = state.cache.get(w.start)
        if r:
            if r.window!=w: raise ValueError('Camera windows changed.')
            item['review'] = dict(rows=[{k:v for k,v in row.items() if k!='preview'} for row in r.rows],
                                  suggested=r.suggested,reason=r.reason,override=r.override)
        decisions.append(item)
    return json.dumps(dict(version=1,mix=cut_mix.validate(state.mix),groups=groups,corrections=offsets,windows=decisions,
                           minimum=state.minimum,fps=state.fps,suffix=state.suffix,selected=state.selected),
                      allow_nan=False,separators=(',',':'))


def check(condition):
    if not condition: raise ValueError('Invalid rough cut data.')


def decode(payload,online):
    try:
        obj = json.loads(payload)
        check(obj['version']==1 and obj['fps'] in nle_export.RATES and obj['suffix'] in ('.xml','.fcpxml'))
        check(type(obj['minimum'])==int and 0<=obj['minimum']<=30)
        groups = []
        for group in obj['groups']:
            root = Path(group['root'])
            check(root.is_absolute() and '..' not in root.parts)
            mount = online.get(group['uid'])
            if mount is not None: root = mount/root.relative_to(root.anchor)
            clips = []
            for c in group['clips']:
                rel = Path(c['path'])
                check(rel.name and not rel.anchor and '..' not in rel.parts)
                check(len(c['sig'])==4 and all(type(n)==int for n in c['sig']))
                c.update(path=root/rel,sig=tuple(c['sig']))
                clips.append(incoming.Clip(**c))
            group.update(root=root,identity=tuple(group['identity']),clips=tuple(clips))
            groups.append(incoming.Suggestion(**group))
        offsets = tuple(cross.Drift(**v) if isinstance(v,dict) else v for v in obj['corrections'])
        bundle = cross.Bundle(tuple(groups),offsets)
        data = shoot_alignment.align(bundle)
        windows = list(angles.windows(data,include_all=True))
        check(len(windows)==len(obj['windows']) and type(obj['selected'])==int and 0<=obj['selected']<len(windows))
        cache,edits = {},{}
        for w,entry in zip(windows,obj['windows']):
            check((entry['start'],entry['end'])==(w.start,w.end))
            def valid(i): return i is None or (type(i)==int and 0<=i<len(w.clips))
            if 'edit' in entry:
                i = entry['edit']
                check(valid(i))
                edits[w.start] = None if i is None else w.clips[i]
            if 'review' in entry:
                r = angles.Review(w,**entry['review'])
                check(len(r.rows)==len(w.clips) and valid(r.suggested) and valid(r.override))
                check(all(isinstance(row,dict) and ('error' in row or 0<=row['score']<=100) for row in r.rows))
                if r.suggested is not None: check(all('score' in row for row in r.rows))
                cache[w.start] = r
        rough_cut.assemble(windows,cache,edits,obj['minimum']*1000)
        return State(bundle,data,cache,edits,obj['minimum'],obj['fps'],obj['suffix'],obj['selected'],cut_mix.validate(obj.get('mix')))
    except (KeyError,IndexError,TypeError,ValueError,AttributeError,OverflowError) as ex:
        raise ValueError('Invalid rough cut. Try an earlier revision.') from ex


FIELDS = "project,number,name,parent,datetime(created,'localtime'),shots,pending"


def history(directory):
    path = Path(directory)/DB
    if not path.exists(): return []
    with closing(sqlite3.connect(path)) as db:
        return [Revision(*r) for r in db.execute('SELECT '+FIELDS+' FROM cuts ORDER BY id DESC')]


def load(directory,revision):
    with closing(sqlite3.connect(Path(directory)/DB)) as db:
        row = db.execute('SELECT payload,digest FROM cuts WHERE project=? AND number=?',
                         (revision.project,revision.number)).fetchone()
    if not row or hashlib.sha256(row[0].encode()).hexdigest()!=row[1]:
        raise ValueError('Missing or damaged rough cut. Try an earlier revision.')
    return decode(row[0],volumes.online())


def save(directory,name,state,parent=None):
    name = name.strip()
    if not name or not name.isprintable() or len(name)>100:
        raise ValueError('Use a project name of 1–100 printable characters.')
    payload = encode(state)
    decode(payload,{})
    parts = rough_cut.assemble(angles.windows(state.data,include_all=True),state.cache,state.edits,state.minimum*1000)
    shots = sum(bool(p.clip) for p in rough_cut.shots(parts))
    pending = sum(p.reason=='Review' for p in parts)
    project = parent.project if parent else uuid.uuid4().hex
    with closing(sqlite3.connect(Path(directory)/DB,timeout=3)) as db,db:
        db.execute("""CREATE TABLE IF NOT EXISTS cuts(
            id INTEGER PRIMARY KEY,project TEXT NOT NULL,number INTEGER NOT NULL,name TEXT NOT NULL,
            parent INTEGER NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP,shots INTEGER,pending INTEGER,
            payload TEXT NOT NULL,digest TEXT NOT NULL,UNIQUE(project,number))""")
        db.execute('BEGIN IMMEDIATE')
        if parent and not db.execute('SELECT 1 FROM cuts WHERE project=? AND number=?',
                                     (project,parent.number)).fetchone():
            raise ValueError('Original revision unavailable. Save as a new project.')
        number = db.execute('SELECT COALESCE(MAX(number),0)+1 FROM cuts WHERE project=?',(project,)).fetchone()[0]
        inserted = db.execute('''INSERT INTO cuts(project,number,name,parent,shots,pending,payload,digest)
                                 VALUES (?,?,?,?,?,?,?,?)''',
                              (project,number,name,parent.number if parent else 0,shots,pending,payload,
                               hashlib.sha256(payload.encode()).hexdigest()))
        return Revision(*db.execute('SELECT '+FIELDS+' FROM cuts WHERE id=?',(inserted.lastrowid,)).fetchone())
