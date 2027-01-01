"""Layer decisions and independent snapshots scoped to a saved sequence."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import uuid

VIDEO = ('V1','V2','V3','V4')
AUDIO = tuple(f'A{i}' for i in range(1,9))
TRACKS = VIDEO[::-1]+AUDIO


def clip(track,start,length,item,trim=0,origin=None):
    return dict(id=uuid.uuid4().hex,track=track,start=start,length=length,item=item,
                trim=trim,origin=origin,link=None,opacity=100,size=100,x=50,y=50,gain=0)


def initial(rows,mix):
    clips = []
    if mix and len(mix['dialogue_ranges'])!=len(rows): raise ValueError('Reopen the sequence.')
    for i,r in enumerate(rows):
        if not r['item'] and r['label']=='Review': raise ValueError('Resolve review windows before layering.')
        args = r['start'],r['end']-r['start'],r['item'],r.get('trim',0)
        picture = clip('V1',*args) if r['item'] else None
        if picture: clips.append(picture)
        if mix or picture:
            sound = clip('A1',*args,origin=mix['dialogue_ranges'][i][2] if mix else None)
            if picture: picture['link'],sound['link'] = sound['id'],picture['id']
            clips.append(sound)
    return dict(duration=rows[-1]['end'],clips=clips,locked=[],muted=[],solo=[],
                mix={k:v for k,v in mix.items() if k!='dialogue_ranges'} if mix else None)


def enabled(data,t):
    return t not in data['muted'] and (t in VIDEO or not data['solo'] or t in data['solo'])


def validate(d):
    if type(d['duration'])!=int or not 0<d['duration']<=2147483647: raise ValueError('Invalid duration.')
    for key in ('locked','muted','solo'):
        if set(d[key])-set(AUDIO if key=='solo' else TRACKS): raise ValueError('Invalid track setting.')
    seen = {c['id']:c for c in d['clips']}
    if len(seen)!=len(d['clips']): raise ValueError('Duplicate clip ID.')
    ends = dict.fromkeys(TRACKS,0)
    for c in sorted(d['clips'],key=lambda v:v['start']):
        t = c['track']
        if t not in TRACKS: raise ValueError('Unknown track.')
        for key,lo,hi in [('start',0,d['duration']),('length',1,d['duration']),('trim',0,2147483647),
                          ('size',1,100),('opacity',0,100),('x',0,100),('y',0,100),('gain',-60,12)]:
            if type(c[key])!=int or not lo<=c[key]<=hi: raise ValueError('Invalid '+key)
        for key in ('head','tail'):
            handle = c.get(key,0)
            if type(handle)!=int or not 0<=handle<=2147483647:
                raise ValueError('Invalid trim allowance.')
        if c.get('head',0)>c['trim']: raise ValueError('Invalid source in point.')
        if c['start']<ends[t]: raise ValueError(f'{t} already has a clip there.')
        ends[t] = c['start']+c['length']
        if ends[t]>d['duration']: raise ValueError('Clip extends past the sequence.')
        if c['origin'] is not None and (t in VIDEO or not d['mix'] or type(c['origin'])!=int or c['origin']<c.get('head',0)):
            raise ValueError('Invalid master audio mapping.')
        if c['link']:
            other = seen.get(c['link'])
            if (not other or other['link']!=c['id'] or other['track'][0]==t[0]
                or (other['start'],other['length'])!=(c['start'],c['length'])):
                raise ValueError('Link one picture and one audio clip with identical timeline bounds.')


def find(d,key):
    return next((c for c in d['clips'] if c['id']==key),None)


def allowance(part,edge,change):
    available = part.get(edge,0)+change
    if available<0:
        side = 'before' if edge=='head' else 'after'
        raise ValueError(f"{part['track']} needs {-available} ms more media {side} the clip.")
    if available: part[edge] = available
    else: part.pop(edge,None)


def offset_source(part,delta):
    part['trim'] += delta
    if part['origin'] is not None: part['origin'] += delta


def resize_group(group,edge,delta):
    """Positive delta moves the requested edge right."""
    removed = delta if edge=='head' else -delta
    for part in group:
        if part['length']-removed<34: raise ValueError('Keep at least 34 ms of each clip.')
        allowance(part,edge,removed)
        part['length'] -= removed
        if edge=='head':
            part['start'] += delta
            offset_source(part,delta)


def neighbour(data,group,side,check):
    # A cut must line up on every linked lane. Never pull in an unrelated link.
    result = []
    for part in group:
        check(part['track'])
        def adjacent(other):
            if side=='head': return other['start']+other['length']==part['start']
            return other['start']==part['start']+part['length']
        match = next((o for o in data['clips'] if o['track']==part['track'] and adjacent(o)),None)
        if not match: raise ValueError(f"Choose a touching clip on {part['track']} at the {side} edge.")
        result.append(match)
    ids = {o['id'] for o in result}
    if any(o['link'] and o['link'] not in ids for o in result):
        raise ValueError('The adjacent cut has a different linked partner. Align the links first.')
    return result


def timeline_edit(data,group,action,values,check):
    clip = group[0]
    start = clip['start']
    end = start+clip['length']
    edge = values.get('edge','tail')
    if edge not in ('head','tail'): raise ValueError('Choose an in or out edge.')
    if action=='ripple_delete':
        if data['duration']==clip['length']: raise ValueError('Keep a nonempty timeline.')
        shift = start-end
        for part in group: data['clips'].remove(part)
    else:
        if action=='trim':
            at = values['at']
            if type(at)!=int: raise ValueError('Choose a whole millisecond.')
            delta = at-(start if edge=='head' else end)
        else:
            delta = values['delta']
            if type(delta)!=int: raise ValueError('Use a whole millisecond offset.')
        if not delta: return
        if action=='slip':
            for part in group:
                allowance(part,'head',delta)
                allowance(part,'tail',-delta)
                offset_source(part,delta)
            return
        if action=='slide':
            left = neighbour(data,group,'head',check)
            right = neighbour(data,group,'tail',check)
            resize_group(left,'tail',delta)
            resize_group(right,'head',delta)
            for part in group: part['start'] += delta
            return
        if action=='roll':
            other = neighbour(data,group,edge,check)
            resize_group(other,'tail' if edge=='head' else 'head',delta)
        resize_group(group,edge,delta)
        if action!='ripple': return
        # Anchor the in point in sequence time even for a ripple head trim.
        for part in group: part['start'] = start
        shift = delta if edge=='tail' else -delta

    selected = {part['id'] for part in group}
    for part in data['clips']:
        if part['id'] in selected: continue
        if part['start']>=end:
            check(part['track'])
            part['start'] += shift
        elif part['start']+part['length']>min(end,end+shift):
            raise ValueError(f"{part['track']} crosses the ripple range. Split or move that clip first.")
    data['duration'] += shift


def marked_clips(item,info,first,stop,at,video,audio):
    """Place the half-open source frame interval at the given program frame."""
    if not video and not audio: raise ValueError('Choose a video or audio destination.')
    if video and (video not in VIDEO or not info['video']): raise ValueError('No matching video stream.')
    if audio and (audio not in AUDIO or not info['audio']): raise ValueError('No matching audio stream.')
    limit = info['length']
    if (not all(type(v)==int for v in (first,stop,at,limit))
            or not 0<=first<stop<=(limit*30+999)//1000 or at<0):
        raise ValueError('Check the source marks and program position.')
    # The compositor tests starts against fractional frame times. Round the
    # destination down and the decoder seek up so the first frame is included.
    start = at*1000//30
    trim = min(limit-1,(first*1000+29)//30)
    length = min(limit-trim,(at+stop-first)*1000//30-start)
    result = []
    for track in (video,audio):
        if track:
            part = clip(track,start,length,item,trim)
            if trim: part['head'] = trim
            if trim+length<limit: part['tail'] = limit-trim-length
            result.append(part)
    if len(result)==2:
        a,b = result
        a['link'],b['link'] = b['id'],a['id']
    return result


def place(data,clips,insert,check,*,stringout=False):
    """Splice a source range in one transactional layer edit."""
    if not clips: raise ValueError('Choose a source range.')
    start,length = clips[0]['start'],clips[0]['length']
    if stringout:
        # An append starts on the next program frame after a partial tail.
        if not insert or start>((data['duration']*30+999)//1000)*1000//30:
            raise ValueError('Invalid stringout start.')
        start = min(start,data['duration'])
        length = max(c['start']+c['length'] for c in clips)-start
    if start<0 or start>data['duration'] or length<=0: raise ValueError('Invalid placement.')
    targets = {c['track'] for c in clips}
    for c in clips:
        check(c['track'])
        if c['start']<start or (not stringout and (c['start'],c['length'])!=(start,length)):
            raise ValueError('Source ranges must agree.')
    end = start+length
    kept = []
    original = {c['id']:c for c in data['clips']}
    right_ids = {}
    for part in data['clips']:
        a = part['start']
        b = a+part['length']
        if b<=start or (not insert and (part['track'] not in targets or a>=end)):
            kept.append(part)
            continue
        check(part['track'])
        if insert and a>=start:
            part['start'] += length
            kept.append(part)
            continue
        mate = part['link']
        if not insert and mate and original[mate]['track'] not in targets:
            raise ValueError('Overwrite both linked tracks together or unlink them first.')
        cut = start if insert else end
        if b>cut:
            right = dict(part)
            skipped = cut-a
            offset_source(right,skipped)
            allowance(right,'head',skipped)
            right.update(start=end,length=b-cut)
            if a<start:
                right['id'] = right_ids.setdefault(part['id'],uuid.uuid4().hex)
                if mate: right['link'] = right_ids.setdefault(mate,uuid.uuid4().hex)
            kept.append(right)
        if a<start:
            part['length'] = start-a
            allowance(part,'tail',b-start)
            kept.append(part)
    data['clips'] = kept+deepcopy(clips)
    data['duration'] = data['duration']+length if insert else max(data['duration'],end)


class Layers:
    def __init__(self,data):
        validate(data)
        self.data = data
        self.undo,self.redo = [],[]

    def change(self,action,key=None,**values):
        d = deepcopy(self.data)
        c = find(d,key)
        def check(t):
            if t in d['locked']: raise ValueError(t+' is locked.')
        if action in ('locked','muted','solo'):
            t = values['track']
            if t in d[action]: d[action].remove(t)
            else: d[action].append(t)
        elif action=='stringout':
            place(d,values['clips'],True,check,stringout=True)
        elif action in ('insert','overwrite'):
            place(d,values['clips'],action=='insert',check)
        elif action=='add':
            for added in values['clips']:
                check(added['track'])
                d['clips'].append(deepcopy(added))
        else:
            if not c: raise ValueError('Choose a clip.')
            check(c['track'])
            mate = find(d,c['link'])
            if action=='style':
                if set(values)-{'size','opacity','x','y','gain'}: raise ValueError('Invalid style.')
                c.update(values)
            elif action=='link':
                if mate:
                    check(mate['track'])
                    mate['link'] = c['link'] = None
                else:
                    other = find(d,values['other'])
                    if not other or other['link']: raise ValueError('Choose an unlinked partner.')
                    check(other['track'])
                    c['link'],other['link'] = other['id'],key
            else:
                if mate: check(mate['track'])
                group = [c,mate] if mate else [c]
                if action=='move':
                    target = values['track']
                    check(target)
                    if target[0]!=c['track'][0]: raise ValueError('Keep video and audio on their respective tracks.')
                    c['track'] = target
                    for part in group: part['start'] = values['start']
                elif action in ('trim','ripple','ripple_delete','roll','slip','slide'):
                    timeline_edit(d,group,action,values,check)
                elif action=='remove':
                    for part in group: d['clips'].remove(part)
                elif action=='split':
                    offset = values['at']-c['start']
                    if min(offset,c['length']-offset)<34: raise ValueError('Keep at least one frame on each side.')
                    right = deepcopy(group)
                    for part in group:
                        part['length'] = offset
                        allowance(part,'tail',right[0]['length']-offset)
                    for part in right:
                        allowance(part,'head',offset)
                        part.update(id=uuid.uuid4().hex,start=values['at'],length=part['length']-offset,trim=part['trim']+offset)
                        if part['origin'] is not None: part['origin'] += offset
                    if mate: right[0]['link'],right[1]['link'] = right[1]['id'],right[0]['id']
                    d['clips'].extend(right)
                else: raise ValueError('Unknown edit.')
        validate(d)
        if d!=self.data:
            self.undo.append(self.data)
            del self.undo[:-50]
            self.redo.clear()
            self.data = d

    def replay(self,forward=False):
        src,dst = (self.redo,self.undo) if forward else (self.undo,self.redo)
        if src:
            dst.append(self.data)
            self.data = src.pop()


class Store:
    def __init__(self,directory,revision,version):
        self.path = Path(directory)/'sequences.sqlite3'
        self.key = revision.project,revision.number,version
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS layers(project TEXT,revision INTEGER,sequence INTEGER,
                number INTEGER,parent INTEGER,data TEXT,PRIMARY KEY(project,revision,sequence,number))""")

    def latest(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute('SELECT max(number) FROM layers WHERE project=? AND revision=? AND sequence=?',self.key).fetchone()[0] or 0

    def read(self,n):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute('SELECT data FROM layers WHERE project=? AND revision=? AND sequence=? AND number=?',(*self.key,n)).fetchone()
            if not row: raise ValueError('Missing layer version.')
            data = json.loads(row[0])
            validate(data)
            return data

    def save(self,data,parent,expected):
        validate(data)
        with closing(sqlite3.connect(self.path)) as db,db:
            try: db.execute('INSERT INTO layers VALUES(?,?,?,?,?,?)',(*self.key,expected+1,parent,json.dumps(data,allow_nan=False)))
            except sqlite3.IntegrityError: raise ValueError('Layers changed elsewhere. Reopen the sequence.')
        return expected+1
