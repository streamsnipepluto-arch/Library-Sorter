"""Project-local named ranges. The worker verifies the checked sources before assembly."""
from contextlib import closing
import json
from pathlib import Path
import sys
from uuid import uuid4

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import media_bins
import multitrack as mt


def validate(row):
    info = row['info']
    first,stop = row['first'],row['stop']
    if not row['name'].strip() or len(row['name'])>120:
        raise ValueError('Use a subclip name of 1 to 120 characters.')
    if (type(row['checked'])!=bool or not (info['video'] or info['audio']) or
            not all(type(n)==int for n in (first,stop,info['length'])) or
            not 0<=first<stop<=(info['length']*30+999)//1000):
        raise ValueError('Check the source range for '+row['name'])


def take(name,item,info,first,stop):
    row = dict(id=uuid4().hex,name=name.strip(),item=item,
               info={k:info[k] for k in ('length','video','audio')},
               first=first,stop=stop,checked=True)
    validate(row)
    return row


class Selects:
    def __init__(self,store):
        self.store = store
        with closing(store.connect()) as db,db:
            db.execute("""CREATE TABLE IF NOT EXISTS selects_list(
                project TEXT PRIMARY KEY, revision INTEGER, data TEXT)""")
        self.reload()

    def reload(self):
        with closing(self.store.connect()) as db:
            row = db.execute('SELECT revision,data FROM selects_list WHERE project=?',
                             (self.store.project,)).fetchone()
        self.revision,self.rows = (row[0],json.loads(row[1])) if row else (0,[])

    def save(self,rows):
        if len({r['id'] for r in rows})!=len(rows): raise ValueError('Duplicate subclip identity.')
        for row in rows: validate(row)
        data = json.dumps(rows,allow_nan=False)
        with closing(self.store.connect()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT revision FROM selects_list WHERE project=?',(self.store.project,)).fetchone()
            if (old[0] if old else 0)!=self.revision:
                raise ValueError('Selects changed in another window. Reload the list before editing.')
            db.execute('INSERT OR REPLACE INTO selects_list VALUES(?,?,?)',
                       (self.store.project,self.revision+1,data))
        self.revision += 1
        self.rows = json.loads(data)


def verify(rows):
    import layer_render
    checked = {}
    for n,row in enumerate(rows):
        try:
            validate(row)
            item = row['item']
            key = json.dumps(item,sort_keys=True)
            if key not in checked:
                _,current = media_bins.resolve(item)
                if current!=item: raise ValueError('Source identity changed.')
                checked[key] = layer_render.run(dict(probe=current))
            if checked[key]!=row['info']: raise ValueError('Recording properties changed.')
        except Exception as ex:
            raise ValueError(f"{row['name']} · {ex}") from ex
        if __name__=='__main__':
            print(json.dumps(dict(percent=100*(n+1)//len(rows))),flush=True)


def assemble(rows,frame,video,audio):
    """Use cumulative frame boundaries so consecutive short takes do not drift."""
    clips = []
    for row in rows:
        validate(row)
        info = row['info']
        v,a = video if info['video'] else None,audio if info['audio'] else None
        if not (v or a): raise ValueError('No enabled destination for '+row['name'])
        pair = mt.marked_clips(row['item'],info,row['first'],row['stop'],frame,v,a)
        for part in pair: part.update(subclip=row['id'],take_name=row['name'])
        clips.extend(pair)
        frame += row['stop']-row['first']
    if not clips: raise ValueError('Check at least one subclip.')
    return clips


if __name__=='__main__':
    try:
        verify(json.loads(sys.stdin.readline())['rows'])
        print(json.dumps(dict(done=True)))
    except Exception as ex:
        print(json.dumps(dict(error=str(ex))))
