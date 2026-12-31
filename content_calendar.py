"""Local publishing plan. Receipt references only, no copies or network calls."""
from contextlib import closing
import csv
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import re
import sqlite3
import stat
import tempfile
import uuid

STATES = ('Draft','Ready','Published')
SLOTS = ('12:00','18:00')
TARGETS = ('YouTube Shorts','Instagram Reels','TikTok')


def connect(directory):
    db = sqlite3.connect(Path(directory)/'content-calendar.sqlite3')
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS posts(
        id TEXT PRIMARY KEY, batch TEXT, number INTEGER, slot TEXT UNIQUE,
        title TEXT, description TEXT, state TEXT, assets TEXT, version INTEGER,
        UNIQUE(batch,number))""")
    return db


def signature(path):
    try:
        st = path.lstat()
        if (not stat.S_ISREG(st.st_mode) or not st.st_size or
                getattr(st,'st_file_attributes',0)&0x400): return None
        return [st.st_size,st.st_mtime_ns]
    except OSError:
        return None


def read_receipt(path):
    path = Path(path).absolute()
    if path.name!='Deliveries.csv' or not signature(path) or path.stat().st_size>2000000:
        raise ValueError('Choose a completed Deliveries.csv from Batch export.')
    groups = {}
    with path.open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            name = row.get('File') or ''
            match = re.fullmatch(r'(\d{2})-([\w-]{1,40})-\d{2}\.mp4',name)
            targets = (row.get('Platforms') or '').split(' / ')
            if not match or any(p not in TARGETS for p in targets):
                raise ValueError('Invalid batch filename or platform.')
            number = int(match[1])
            title = match[2].replace('-',' ')
            group = groups.setdefault(number,(title,[]))
            if title!=group[0] or any(set(targets)&set(a['targets']) for a in group[1]):
                raise ValueError('Conflicting platform files in this receipt.')
            subs = row.get('Subtitle files') or ''
            files = [name]+(subs.split(' / ') if subs else [])
            if any(s not in (name[:-4]+'.srt',name[:-4]+'.vtt') for s in files[1:]):
                raise ValueError('Invalid subtitle filename.')
            notes = []
            if row['Audio peak']!='No': notes.append('Audio peak')
            if int(row['Estimated lines']): notes.append('Estimated captions')
            if int(row['Tracking samples to review']): notes.append('Check tracking')
            group[1].append(dict(targets=targets,notes=notes,
                                 files={s:signature(path.parent/s) for s in files}))
    if not groups: raise ValueError('No completed deliveries in this receipt.')
    if any(not sig for _,assets in groups.values() for a in assets for sig in a['files'].values()):
        raise ValueError('Restore missing batch files before importing.')
    return groups


def check(post):
    root = Path(post['batch'])
    for asset in json.loads(post['assets']):
        cover = asset.get('cover')
        if cover and (not cover['signature'] or signature(root/cover['name'])!=cover['signature']):
            return 'Missing or changed · '+cover['name']
        for name,expected in asset['files'].items():
            if not expected or signature(root/name)!=expected:
                return 'Missing or changed · '+name
    return ''


def schedule(directory,path,start,slots=SLOTS):
    groups = read_receipt(path)
    batch = str(Path(path).absolute().parent)
    if len(slots)!=2 or slots[0]>=slots[1]: raise ValueError('Choose two increasing times.')
    count = 0
    day = start
    with closing(connect(directory)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        taken = {r[0] for r in db.execute('SELECT slot FROM posts')}
        existing = {r[0] for r in db.execute('SELECT number FROM posts WHERE batch=?',(batch,))}
        for number,(title,assets) in sorted(groups.items()):
            if number in existing: continue
            while True:
                options = [day.isoformat()+' '+t for t in slots]
                free = [s for s in options if s not in taken]
                if free and sum(s.startswith(day.isoformat()) for s in taken)<2: break
                day += timedelta(days=1)
            taken.add(free[0])
            db.execute('INSERT INTO posts VALUES(?,?,?,?,?,?,?,?,0)',
                       (uuid.uuid4().hex,batch,number,free[0],title,'','Draft',json.dumps(assets)))
            count += 1
    return count


def week(directory,start):
    with closing(connect(directory)) as db:
        return list(db.execute('SELECT * FROM posts WHERE slot>=? AND slot<? ORDER BY slot',
                               (start.isoformat(),(start+timedelta(days=7)).isoformat())))


def change(directory,post,slot,title,description,state):
    datetime.strptime(slot,'%Y-%m-%d %H:%M')
    if not title.strip() or state not in STATES: raise ValueError('Enter a title and publishing status.')
    if state=='Ready' and check(post): raise ValueError(check(post))
    with closing(connect(directory)) as db,db:
        try:
            result = db.execute('''UPDATE posts SET slot=?,title=?,description=?,state=?,version=version+1
                WHERE id=? AND version=?''',(slot,title.strip(),description,state,post['id'],post['version']))
        except sqlite3.IntegrityError:
            raise ValueError('That time is taken. Choose another slot.') from None
        if not result.rowcount: raise ValueError('Calendar changed. Refresh and try again.')


def remove(directory,post):
    with closing(connect(directory)) as db,db:
        if not db.execute('DELETE FROM posts WHERE id=? AND version=?',(post['id'],post['version'])).rowcount:
            raise ValueError('Calendar changed. Refresh and try again.')


def cell(value):
    return "'"+value if value.lstrip().startswith(('=','+','-','@')) else value


def ical(text):
    return text.replace('\\','\\\\').replace('\r','').replace('\n','\\n').replace(';','\\;').replace(',','\\,')


def fold(line):
    buf = ''
    for letter in line:
        if len((buf+letter).encode())>75:
            yield buf
            buf = ' '
        buf += letter
    yield buf


def prepare(directory,start,parent):
    import sorter
    posts = [p for p in week(directory,start) if p['state']=='Ready']
    if not posts: raise ValueError('Mark a short Ready in this week first.')
    for post in posts:
        issue = check(post)
        if issue: raise ValueError(issue)
    sorter.ensure(parent)
    root = Path(tempfile.mkdtemp(prefix='Publishing-'+start.isoformat()+'-',dir=parent))
    events = ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Berserk Studios//Library Sorter//EN']
    now = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    with (root/'Publishing.csv').open('x',encoding='utf-8-sig',newline='') as out:
        writer = csv.writer(out)
        writer.writerow(['Local time','Platform','Title','Description','Video','Subtitles','Review','Cover JPEG','Cover frame (0-based)'])
        for post in posts:
            stamp = datetime.strptime(post['slot'],'%Y-%m-%d %H:%M').strftime('%Y%m%dT%H%M00')
            events.extend(['BEGIN:VEVENT','UID:'+post['id']+'@library-sorter.local','DTSTAMP:'+now,
                           'SEQUENCE:'+str(post['version']),'DTSTART:'+stamp,'DURATION:PT15M',
                           'SUMMARY:'+ical(post['title']),'DESCRIPTION:'+ical(post['description']),'END:VEVENT'])
            for asset in json.loads(post['assets']):
                video,*subs = [str(Path(post['batch'])/name) for name in asset['files']]
                cover = asset.get('cover')
                image = str(Path(post['batch'])/cover['name']) if cover else ''
                for target in asset['targets']:
                    writer.writerow([post['slot'],target,cell(post['title']),cell(post['description']),
                                     video,' | '.join(subs),' / '.join(asset['notes']),image,cover['frame'] if cover else ''])
    events.append('END:VCALENDAR')
    with (root/'Publishing.ics').open('x',encoding='utf-8',newline='') as out:
        for line in events:
            for part in fold(line): out.write(part+'\r\n')
    return root


def set_cover(directory,post,index,frame=None,jpeg=None):
    """Attach an immutable JPEG to one render or detach without deleting it."""
    import sorter
    if post['state']=='Published': raise ValueError('Save as Draft first.')
    root = Path(post['batch'])
    sorter.ensure(root)
    assets = json.loads(post['assets'])
    asset = assets[index]
    video = next(iter(asset['files']))
    with closing(connect(directory)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute('SELECT id FROM posts WHERE id=? AND version=?',(post['id'],post['version'])).fetchone():
            raise ValueError('Calendar changed. Refresh before saving a cover.')
        if jpeg is None:
            asset.pop('cover',None)
        else:
            if signature(root/video)!=asset['files'][video]: raise ValueError('The video changed. Reimport the batch.')
            name = f'Cover-{post["number"]:02d}-{index+1:02d}-{uuid.uuid4().hex[:10]}.jpg'
            with (root/name).open('xb') as out: out.write(jpeg)
            asset['cover'] = dict(name=name,signature=signature(root/name),frame=frame)
        db.execute("UPDATE posts SET assets=?,state='Draft',version=version+1 WHERE id=?",
                   (json.dumps(assets),post['id']))
    return asset.get('cover')
