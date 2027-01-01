"""Reference-bound, project-private editorial decisions and technical facts."""
from contextlib import closing,ExitStack
from fractions import Fraction
import json
from pathlib import Path
import sys
import sqlite3

if sys.flags.isolated:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
import media_bins

BUILTINS = {'Favorites':{'favorite':True},'Top picks':{'rating':4},
            'Unrated':{'unrated':True},'Unused':{'usage':'Unused'}}


def key(item):
    return json.dumps([*media_bins.key(item),json.loads(item['signature'])])


def matches(rule,row,used):
    if rule.get('label','Any') not in ('Any',row.get('color','None')): return False
    if rule.get('marked') and not row.get('markers'): return False
    if rule.get('keyword','').strip() and rule['keyword'].strip().casefold() not in {k.casefold() for k in row.get('keywords',[])}: return False
    if rule.get('favorite') and not row.get('favorite'): return False
    if rule.get('unrated') and row.get('rating'): return False
    if row.get('rating',0)<rule.get('rating',0): return False
    if rule.get('usage','Any') not in ('Any','Used' if used else 'Unused'): return False
    if rule.get('kind','Any') not in ('Any',row.get('kind')): return False
    if rule.get('camera','').casefold() not in row.get('camera','').casefold(): return False
    if rule.get('codec','').casefold() not in row.get('codec','').casefold(): return False
    if row.get('width',0)<rule.get('width',0) or row.get('height',0)<rule.get('height',0): return False
    if round(row.get('fps',0),3)<rule.get('fps',0): return False
    length = row.get('ms',0)
    if length<1000*rule.get('minimum',0): return False
    limit = rule.get('maximum',0)
    return not limit or 0<length<=1000*limit


def probe(item):
    import cut_playback
    with ExitStack() as stack:
        r = cut_playback.open_source(item,stack)
        info = r.description()
        if r.duration<=0: raise ValueError('Unknown duration')
        tags = {k.lower():v.strip() for tags in (r.track.metadata,r.container.metadata)
                for k,v in tags.items() if v.strip()}
        def tag(name):
            return tags.get('com.apple.quicktime.'+name,tags.get(name,''))[:120]
        camera = ' '.join(filter(None,(tag('make'),tag('model'))))
        info.update(camera=camera,kind='Audio' if r.mic else 'Video',
                    codec=r.track.codec_context.name,ms=round(r.duration*1000),
                    fps=float(Fraction(info.get('rate') or '0')),created=tag('creationdate') or tag('creation_time'))
        r.verify()
        return info


def summary(row):
    if not row.get('kind'): return 'Metadata unread'
    seconds = row['ms']/1000
    fields = [row.get('camera'),row['codec'].upper()]
    if row.get('width'):
        fields.extend([f"{row['width']} × {row['height']}",f"{row['fps']:.3f} fps" if row['fps'] else 'Unknown fps'])
    fields.append(f'{int(seconds//60)}:{seconds%60:06.3f}')
    if row.get('hz'): fields.append(f"{row['hz']} Hz / {row['channels']} ch")
    return ' · '.join(filter(None,fields))


class Catalog:
    def __init__(self,store):
        self.store = store
        with closing(store.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS clip_notes(
                    project TEXT, ref TEXT, rating INTEGER DEFAULT 0,
                    favorite INTEGER DEFAULT 0, facts TEXT DEFAULT '{}', PRIMARY KEY(project,ref));
                CREATE TABLE IF NOT EXISTS smart_bins(
                    project TEXT, name TEXT COLLATE NOCASE, rule TEXT, PRIMARY KEY(project,name));
            """)

    def read(self):
        with closing(self.store.connect()) as db:
            p = (self.store.project,)
            rows = {ref:dict(json.loads(facts),rating=rating,favorite=bool(fav))
                    for ref,rating,fav,facts in db.execute(
                        'SELECT ref,rating,favorite,facts FROM clip_notes WHERE project=?',p)}
            rules = {name:json.loads(rule) for name,rule in db.execute(
                'SELECT name,rule FROM smart_bins WHERE project=? ORDER BY name',p)}
            return rows,rules

    def write(self,items,*,rating=None,favorite=None,facts=None):
        if rating is not None and (type(rating)!=int or not 0<=rating<=5):
            raise ValueError('Choose zero through five stars.')
        if favorite is not None and type(favorite)!=bool: raise ValueError('Invalid favorite flag.')
        with closing(self.store.connect()) as db,db:
            for item in items:
                ref = key(item)
                params = self.store.project,ref
                db.execute('INSERT OR IGNORE INTO clip_notes(project,ref) VALUES(?,?)',params)
                db.execute("""UPDATE clip_notes SET rating=coalesce(?,rating),
                           favorite=coalesce(?,favorite), facts=coalesce(?,facts)
                           WHERE project=? AND ref=?""",
                           (rating,favorite,json.dumps(facts[ref]) if facts is not None else None,*params))

    def save(self,name,rule,old=None):
        name = name.strip()
        if not 1<=len(name)<=60: raise ValueError('Use 1 to 60 characters for the name.')
        if rule.get('maximum') and rule['maximum']<rule.get('minimum',0):
            raise ValueError('Maximum duration is below the minimum.')
        with closing(self.store.connect()) as db,db:
            if old: db.execute('DELETE FROM smart_bins WHERE project=? AND name=?',(self.store.project,old))
            try:
                db.execute('INSERT INTO smart_bins VALUES(?,?,?)',(self.store.project,name,json.dumps(rule)))
            except sqlite3.IntegrityError as ex:
                raise ValueError('Choose a different smart bin name.') from ex
        return name

    def delete(self,name):
        with closing(self.store.connect()) as db,db:
            db.execute('DELETE FROM smart_bins WHERE project=? AND name=?',(self.store.project,name))


if __name__=='__main__':
    items = json.loads(sys.stdin.readline())['items']
    facts = {}
    for i,item in enumerate(items):
        try: facts[key(item)] = probe(item)
        except Exception: pass
        if i%10==0: print(json.dumps(dict(percent=100*(i+1)//len(items))),flush=True)
    print(json.dumps(dict(done=True,facts=facts)))
