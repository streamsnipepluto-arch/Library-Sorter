"""Capacity history and read-only summaries of the selected standalone files."""
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import calendar
import json
import shutil
import time
import zlib

import recommendations
import creative
import duplicates
import receipts
import selection
import volumes


@dataclass(frozen=True)
class Reading:
    day: str
    total: int
    used: int
    free: int
    measured: int


@dataclass
class Snapshot:
    measured: int
    drives: dict
    mounts: dict
    history: dict
    rows: list
    notes: list
    report: object
    names: dict = field(default_factory=dict)
    coverage: dict = field(default_factory=dict)
    projects: tuple = ()
    folder_days: dict = field(default_factory=dict)


def folder_totals(rows,coverage,mounts,scope):
    # Direct children only. A missing key means unknown, never zero.
    days=defaultdict(dict)
    for uid,path in coverage:
        rel=path.relative_to(mounts[uid])
        if scope.included(uid,rel):
            days[uid][str(rel)]=0
    for row in rows:
        rel=str(row.src.parent.relative_to(mounts[row.volume]))
        if rel in days[row.volume]:
            days[row.volume][rel]+=row.sig[2]
    return days


def capacities(directory, mounts, now, notes, totals=None, folder_days=None):
    day=date.fromtimestamp(now).isoformat()
    entries=[]
    for uid,root in mounts.items():
        try:
            space=shutil.disk_usage(root)
            if volumes.identify(root)!=uid or space.total<=0:
                raise ValueError('Volume unavailable or changed')
            entries.append((uid,day,space.total,space.used,space.free,now))
        except (ValueError,OSError) as ex:
            notes.append(f'{root} | Capacity unavailable: {ex}')
    with closing(receipts.connect(directory)) as db:
        volumes.remember(db,mounts)
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS daily_space(
                uid TEXT, day TEXT, total INTEGER, used INTEGER, free INTEGER,
                measured INTEGER, PRIMARY KEY(uid,day))""")
            db.execute('''CREATE TABLE IF NOT EXISTS daily_folders(
                uid TEXT, day TEXT, payload BLOB, PRIMARY KEY(uid,day))''')
            db.executemany('INSERT OR REPLACE INTO daily_space VALUES(?,?,?,?,?,?)',entries)
            for uid,*_ in entries:
                db.execute('DELETE FROM daily_folders WHERE uid=? AND day=?',(uid,day))
                if totals and totals.get(uid):
                    payload=zlib.compress(json.dumps(totals[uid]).encode())
                    db.execute('INSERT INTO daily_folders VALUES(?,?,?)',(uid,day,payload))
        if folder_days is not None:
            for uid,d,payload in db.execute('''SELECT f.uid,f.day,f.payload FROM daily_folders f
                    JOIN (SELECT uid,max(day) AS latest FROM daily_space GROUP BY uid) s
                    ON f.uid=s.uid WHERE f.day>=date(s.latest,'-364 days')'''):
                folder_days[uid,d]=payload
        drives=dict(db.execute('SELECT uid,mount FROM volumes ORDER BY mount'))
        history=defaultdict(list)
        for uid,*values in db.execute('SELECT uid,day,total,used,free,measured FROM daily_space ORDER BY day'):
            history[uid].append(Reading(*values))
    return drives,history


def last_report(directory):
    # A cancelled or truncated scan must not become a reported zero.
    reports=[]
    for p in directory.glob('duplicates-*.jsonl'):
        try: reports.append((p.stat().st_mtime_ns,p))
        except OSError: continue
    for _,path in sorted(reports,reverse=True):
        try:
            with path.open(encoding='utf8') as stream:
                header=json.loads(stream.readline())
                if not isinstance(header,dict): continue
                if not all(type(header.get(k)) is int and header[k]>=0
                           for k in ('extra_bytes','groups','notes','candidates')): continue
                if type(header.get('include_targets')) is not bool: continue
                matches=[]
                count=0
                for count,line in enumerate(stream,1):
                    if count<=header['groups']:
                        match=recommendations.duplicate(json.loads(line))
                        if match: matches.append(match)
                if count!=header['groups']+header['notes']: continue
                return dict(header,measured=int(path.stat().st_mtime),matches=matches)
        except (ValueError,OSError,UnicodeError):
            continue
    return None


def collect(directory,paths,fs,progress,cancel=None):
    progress('Measuring connected drives…')
    mounts=volumes.online()
    pairs=[(volumes.resolve(uid,rel,mounts),mounts[uid]/'Library')
           for uid,rel in paths if uid in mounts]
    progress('Reading selected file sizes and dates…')
    coverage={}
    scope=selection.Scope.load(directory)
    rows,notes=fs.scan(pairs,progress,scope=scope,mounts=mounts,cancel=cancel,coverage=coverage)
    duplicates.checkpoint(cancel)
    for uid,rel in paths:
        if uid not in mounts: notes.append(f'{rel} | Offline source [{uid[-8:]}]')
    current=volumes.online()
    if current!=mounts:
        raise ValueError('Connected volumes changed. Refresh the dashboard.')
    now=int(time.time())
    names = {}
    with closing(receipts.connect(directory)) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='volume_names'").fetchone():
            names = dict(db.execute('SELECT uid,label FROM volume_names'))
        projects=recommendations.indexed(db,mounts,cancel)
    report=last_report(directory)
    totals=folder_totals(rows,coverage,mounts,scope)
    duplicates.checkpoint(cancel)
    folder_days={}
    drives,history=capacities(directory,mounts,now,notes,totals,folder_days)
    return Snapshot(now,drives,mounts,history,rows,notes,report,names,coverage,projects,folder_days)


def category(path):
    group=creative.MEDIA.get(path.suffix.lower()[1:])
    if not group: return 'Documents'
    return {'01_Photography':'Photos','02_Videography':'Video','05_Audio':'Audio',
            '03_Graphic Design':'Design','04_3D Modeling':'3D models',
            '05_3D Printing':'3D printing'}.get(group.split('/')[-1],'Other')


def cutoff(now,months):
    if now<=0: return 0
    current=datetime.fromtimestamp(now)
    year,month=divmod(current.year*12+current.month-1-months,12)
    day=min(current.day,calendar.monthrange(year,month+1)[1])
    limit=current.replace(year=year,month=month+1,day=day)
    # Windows can reject pre-epoch local dates. Only positive mtimes qualify.
    if limit<=datetime.fromtimestamp(0): return 0
    return limit.timestamp()


def breakdown(rows,uid,now,months):
    selected=sorted((r for r in rows if r.volume==uid),key=lambda r:(-r.sig[2],str(r.src).casefold()))
    types=Counter()
    folders=Counter()
    counts=Counter()
    old=[]
    before=cutoff(now,months)*10**9
    for row in selected:
        size=row.sig[2]
        types[category(row.src)]+=size
        folders[row.src.parent]+=size
        counts[row.src.parent]+=1
        if size>0 and 0<row.sig[3]<=before: old.append(row)
    return dict(files=selected,types=types.most_common(),total=sum(types.values()),
                folders=[(p,n,counts[p]) for p,n in folders.most_common()],
                old=old,archive=sum(r.sig[2] for r in old))


def period(series,days):
    if not series: return []
    start=date.fromisoformat(series[-1].day)-timedelta(days=days-1)
    return [point for point in series if date.fromisoformat(point.day)>=start]
