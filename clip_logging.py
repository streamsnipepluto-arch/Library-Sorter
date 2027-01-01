"""Local shoot notes and zero-based markers on the Source monitor's 30 fps grid."""
from contextlib import closing
import json
from uuid import uuid4

COLORS = {'None':'#eeeeee','Red':'#ff7979','Orange':'#ffae60','Yellow':'#fbd966',
          'Green':'#61d99b','Blue':'#76b7ff','Violet':'#bc96ff','Pink':'#fd93cc'}


def keywords(text):
    seen = {}
    for part in text.split(','):
        word = ' '.join(part.split())
        if word: seen.setdefault(word.casefold(),word)
    if len(seen)>100 or any(len(word)>80 for word in seen.values()):
        raise ValueError('Use up to 100 keywords of at most 80 characters each.')
    return list(seen.values())


def search_text(item,log):
    terms = [item['rel'],log.get('notes',''),*log.get('keywords',[])]
    if log.get('color','None')!='None': terms.append(log['color'])
    for m in log.get('markers',[]): terms.extend((m['name'],m['note']))
    return '\n'.join(terms).casefold()


def marker(frame,name,note='',uid=None):
    name = name.strip()
    if not name or len(name)>120 or len(note)>2000:
        raise ValueError('Use a marker name of 1–120 characters and a note of up to 2,000.')
    if type(frame)!=int or frame<0: raise ValueError('Invalid source frame.')
    return dict(id=uid or uuid4().hex,frame=frame,name=name,note=note.strip())


def normalize(log):
    color = log.get('color','None')
    notes = log.get('notes','')
    if color not in COLORS: raise ValueError('Unknown clip label.')
    if len(notes)>20000: raise ValueError('Use at most 20,000 characters for clip notes.')
    markers = [marker(m['frame'],m['name'],m['note'],m['id']) for m in log.get('markers',[])]
    if len({m['id'] for m in markers})!=len(markers): raise ValueError('Duplicate marker ID.')
    return dict(color=color,notes=notes,keywords=keywords(','.join(log.get('keywords',[]))),
                markers=sorted(markers,key=lambda m:m['frame']))


class Logs:
    def __init__(self,store):
        self.store = store
        with closing(store.connect()) as db,db:
            db.execute("""CREATE TABLE IF NOT EXISTS clip_logs(
                project TEXT, ref TEXT, data TEXT, PRIMARY KEY(project,ref))""")

    def read(self):
        with closing(self.store.connect()) as db:
            return {k:json.loads(s) for k,s in db.execute(
                'SELECT ref,data FROM clip_logs WHERE project=?',(self.store.project,))}

    def save(self,changes,previous):
        with closing(self.store.connect()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            for ref,log in changes.items():
                params = self.store.project,ref
                old = db.execute('SELECT data FROM clip_logs WHERE project=? AND ref=?',params).fetchone()
                if (json.loads(old[0]) if old else None)!=previous.get(ref):
                    raise ValueError('Clip log changed in another window. Refresh bins and try again.')
                db.execute('INSERT OR REPLACE INTO clip_logs VALUES(?,?,?)',
                           (*params,json.dumps(normalize(log))))


def neighbor(markers,frame,forward):
    if forward: return next((m for m in markers if m['frame']>frame),None)
    return next((m for m in reversed(markers) if m['frame']<frame),None)
