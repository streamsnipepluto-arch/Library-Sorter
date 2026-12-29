"""Local, append-only production snapshots. A revision never changes media."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import archive_index
import multicam
import sorter as fs
import transfer_recovery

DB = 'production-projects.sqlite3'


def validate(data):
    def check(ok):
        if not ok: raise ValueError('Invalid production snapshot. Try an earlier revision.')
    def integer(x,lo,hi):
        check(type(x)==int and lo<=x<=hi)
    try:
        check(data['version']==1)
        n = len(data['items'])
        integer(n,2,multicam.LIMIT)
        for field in ('durations','labels','waves','favorites','items'):
            check(isinstance(data[field],list) and len(data[field])==n)
        if 'proxies' in data:
            check(isinstance(data['proxies'],list) and len(data['proxies'])==n)
            for link in data['proxies']:
                if link is not None:
                    check(isinstance(link,dict) and all(isinstance(link[k],str) for k in ('uid','rel','signature')))
        for i,item in enumerate(data['items']):
            for key in ('uid','rel','signature'):
                check(isinstance(item[key],str) and item[key])
            path = Path(item['rel'])
            check(not path.anchor and '..' not in path.parts and path.name)
            sig = json.loads(item['signature'])
            check(isinstance(sig,list) and len(sig)==4 and all(type(x)==int for x in sig))
            label = data['labels'][i]
            check(isinstance(label,str) and 0<len(label)<=512 and label.isprintable())
            duration = data['durations'][i]
            integer(duration,1,2**53)
            wave = data['waves'][i]
            check(isinstance(wave,list) and len(wave)<=800)
            for point in wave: integer(point,0,100)
            check(isinstance(data['favorites'][i],list))
            for a,b in data['favorites'][i]:
                integer(a,0,duration-1)
                integer(b,a+1,duration)
        seen = []
        check(isinstance(data['groups'],list))
        for group in data['groups']:
            check(isinstance(group,list) and group and group[0][1]==0)
            for i,start in group:
                integer(i,0,n-1)
                integer(start,-3600000,3600000)
                seen.append(i)
        check(sorted(seen)==list(range(n)))
        integer(data['group'],0,len(data['groups'])-1)
        rows = data['groups'][data['group']]
        integer(data['track'],0,len(rows)-1)
        first,last = multicam.bounds(rows,data['durations'])
        integer(data['pos'],0,last-first)
    except (IndexError,KeyError,TypeError,ValueError,AttributeError) as exc:
        raise ValueError('Invalid production snapshot. Try an earlier revision.') from exc
    return data


def unavailable(data):
    missing = []
    for item in data['items']:
        try: archive_index.locate(item,fs)
        except (OSError,ValueError) as exc:
            missing.append(f"{item['rel']} — {exc}")
    return missing


def save(directory,name,data):
    name = name.strip()
    if not name or not name.isprintable() or len(name)>100:
        raise ValueError('Use a project name of 1–100 printable characters.')
    validate(data)
    missing = unavailable(data)
    if missing: raise ValueError('Cannot save. Reconnect unchanged originals.\n'+'\n'.join(missing))
    with transfer_recovery.exclusive(directory),closing(sqlite3.connect(Path(directory)/DB,timeout=3)) as db,db:
        db.execute("""CREATE TABLE IF NOT EXISTS revisions(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
            payload TEXT NOT NULL)""")
        return db.execute('INSERT INTO revisions(name,payload) VALUES (?,?)',
                          (name,json.dumps(data,allow_nan=False))).lastrowid


def history(directory):
    path = Path(directory)/DB
    if not path.exists(): return []
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT id,name,datetime(created,'localtime') FROM revisions ORDER BY id DESC").fetchall()


def load(directory,revision):
    with closing(sqlite3.connect(Path(directory)/DB)) as db:
        row = db.execute('SELECT payload FROM revisions WHERE id=?',(revision,)).fetchone()
    if not row: raise ValueError('Project revision unavailable.')
    return validate(json.loads(row[0]))
