"""Durable, explicitly started queue. Persist data only, never commands."""
from contextlib import closing,contextmanager
import json
from pathlib import Path
import sqlite3
import uuid
import time

import archive_index
from duplicates import checkpoint,Cancelled
import edit_proxies as proxies
import production_archive as archive
import production_backups as backups
import scan_jobs
import sorter as fs
import transfer_recovery
import volumes

KINDS = ('Inventory','Duplicates','Proxies','Archive','Backups')
DB = 'workloads.sqlite3'


@contextmanager
def database(directory):
    with closing(sqlite3.connect(directory/DB,timeout=2)) as db,db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('BEGIN IMMEDIATE')
        db.execute("""CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, priority INTEGER, kind TEXT, payload TEXT,
            state TEXT DEFAULT 'Pending', note TEXT DEFAULT '', created TEXT DEFAULT CURRENT_TIMESTAMP)""")
        db.execute("""CREATE TABLE IF NOT EXISTS attempts(
            run INTEGER PRIMARY KEY,job TEXT,kind TEXT,started REAL,ended REAL,state TEXT,note TEXT)""")
        yield db


def history(directory):
    with database(directory) as db:
        return [dict(r) for r in db.execute('SELECT * FROM attempts ORDER BY run DESC LIMIT 200')]


@contextmanager
def owner(directory):
    lock = directory/'queue-lock'
    fs.ensure(lock,create=True)
    with transfer_recovery.exclusive(lock):
        with database(directory) as db:
            db.execute("UPDATE jobs SET state='Interrupted' WHERE state='Running'")
            db.execute("UPDATE attempts SET state='Interrupted',note='Worker exited' WHERE state='Running'")
        yield


def recover(directory):
    try:
        with owner(directory): pass
    except ValueError: pass  # A different instance may still own the queue.


def rows(directory):
    with database(directory) as db:
        return [dict(r) for r in db.execute("""SELECT * FROM jobs ORDER BY
            CASE state WHEN 'Running' THEN 0 WHEN 'Done' THEN 2 ELSE 1 END,priority""")]


def folder(path):
    uid,rel = volumes.key(path)
    return dict(uid=uid,rel=rel,identity=list(fs.folder_id(path)))


def resolve(data):
    path = volumes.resolve(data['uid'],data['rel'],volumes.online())
    if folder(path)!=data: raise ValueError('Folder or drive changed. Review and add the job again.')
    return path


def add(directory,kind,data):
    if kind not in KINDS: raise ValueError('Unknown workload')
    token = uuid.uuid4().hex
    payload = json.dumps(data,sort_keys=True,allow_nan=False)
    with database(directory) as db:
        if db.execute("SELECT 1 FROM jobs WHERE kind=? AND payload=? AND state!='Done'",(kind,payload)).fetchone():
            raise ValueError('Already queued. Select the existing job.')
        db.execute("""INSERT INTO jobs(id,kind,payload,priority)
            SELECT ?,?,?,coalesce(max(priority),0)+1 FROM jobs""",(token,kind,payload))
    return token


def edit(directory,token,action):
    with database(directory) as db:
        jobs = list(db.execute("SELECT * FROM jobs WHERE state!='Running' ORDER BY priority"))
        current = next((r for r in jobs if r['id']==token),None)
        if not current: raise ValueError('Job changed or already running.')
        if action=='Remove':
            saved = scan_jobs.read(directory)
            if saved and saved['id']==token:
                raise ValueError('Resume or discard this scan in Command center first.')
            db.execute('DELETE FROM jobs WHERE id=?',(token,))
            db.execute('DELETE FROM attempts WHERE job=?',(token,))
        elif action=='Retry' and current['state'] in ('Failed','Interrupted'):
            db.execute("UPDATE jobs SET state='Pending' WHERE id=?",(token,))
        elif action in ('Up','Down') and current['state']!='Done':
            active = [r for r in jobs if r['state']!='Done']
            pos = active.index(current)+(1 if action=='Down' else -1)
            if 0<=pos<len(active):
                other = active[pos]
                db.executemany('UPDATE jobs SET priority=? WHERE id=?',
                    [(other['priority'],token),(current['priority'],other['id'])])


def update(directory,job,state,note):
    with database(directory) as db:
        db.execute('UPDATE jobs SET state=?,note=? WHERE id=?',(state,str(note)[:500],job['id']))
        if state!='Running':
            db.execute("UPDATE attempts SET state=?,ended=?,note=? WHERE job=? AND state='Running'",
                       (state,time.time(),str(note)[:500],job['id']))


def claim(directory):
    with database(directory) as db:
        row = db.execute("SELECT * FROM jobs WHERE state IN ('Pending','Interrupted') ORDER BY priority LIMIT 1").fetchone()
        if row:
            db.execute("UPDATE jobs SET state='Running' WHERE id=?",(row['id'],))
            db.execute("INSERT INTO attempts(job,kind,started,state) VALUES (?,?,?,'Running')",
                       (row['id'],row['kind'],time.time()))
            return dict(row)


def execute(directory,job,progress,cancel):
    kind = job['kind']
    data = json.loads(job['payload'])
    if kind in ('Inventory','Duplicates'):
        scan = 'index' if kind=='Inventory' else 'compare'
        args = () if scan=='index' else ('File',data['minimum'],False)
        if args and args[1] not in (0,1<<20,10<<20,100<<20,1024<<20):
            raise ValueError('Unsupported comparison size.')
        saved = scan_jobs.read(directory)
        if saved is not None and (saved.get('id')!=job['id'] or saved.get('kind')!=scan or saved.get('args')!=list(args)):
            raise ValueError('Another scan is saved. Resume or discard it in Command center.')
        result = scan_jobs.run(directory,fs,progress,cancel,scan,args,saved,owner_id=job['id'])
        if scan=='index' and result:
            raise ValueError('Drives skipped. '+str(result))
        return 'Inventory saved' if scan=='index' else 'Comparison saved · Review in Duplicates'
    if kind=='Archive':
        root = resolve(data['folder'])
        if list(fs.stamp(root/archive.MANIFEST))!=data['manifest']:
            raise ValueError('Selected manifest changed. Review this archive.')
        meta = archive.verify(root,progress,cancel)
        if resolve(data['folder'])!=root or list(fs.stamp(root/archive.MANIFEST))!=data['manifest']: raise ValueError('Archive moved')
        return f"Verified {len(meta['files'])} files"
    if kind=='Backups':
        revision = data['revision']
        if type(revision)!=int or revision<=0: raise ValueError('Invalid revision.')
        copies = backups.audit(directory,revision,progress,cancel,True)
        count = sum(c.state=='Verified' for c in copies)
        if not copies or count!=len(copies):
            raise ValueError(f'{count} of {len(copies)} verified. Review Projects → Backups.')
        return f'{count} backups verified'
    if kind=='Proxies':
        reused = proxy_batch(directory,data,progress,cancel,lambda prefix:update(directory,job,'Running',prefix))
        return f"{len(data['items'])} proxies ready · {reused} reused"
    raise ValueError('Unsupported queue entry.')


def drain(directory,progress,cancel):
    done = failed = 0
    meter = getattr(progress,'work',None)
    with owner(directory):
        while True:
            if meter: meter.batch = (done,failed)
            checkpoint(cancel)
            job = claim(directory)
            if not job: break
            try:
                name = job['kind']
                def report(text): progress(name+' · '+str(text))
                report.work = getattr(progress,'work',None)
                if report.work: report.work.latest = None
                note = execute(directory,job,report,cancel)
            except Cancelled:
                update(directory,job,'Interrupted','Stopped at checkpoint')
                raise
            except Exception as exc:
                update(directory,job,'Failed',str(exc) or type(exc).__name__)
                failed += 1
            else:
                update(directory,job,'Done',note)
                done += 1
    return f'{done} completed · {failed} failed. See Operations for details.'


def proxy_batch(directory,data,progress,cancel,record):
    from queue_proxy import render
    items,limit = data['items'],data['limit']
    if not items or limit not in (960,1280,1920): raise ValueError('Invalid proxy batch.')
    reused = 0
    for i,item in enumerate(items,1):
        checkpoint(cancel)
        parent = resolve(data['folder'])
        source = archive_index.locate(item,fs)
        prefix = f'{i}/{len(items)} · {source.name}'
        progress(prefix)
        checkpoint(cancel)
        import media_cache
        root = parent/proxies.FOLDER/'Proxies'
        key = proxies.key(item,limit)
        if (root/(media_cache.HOLD+key)).exists():
            raise ValueError('Proxy on hold. Restore it in Media cache.')
        path = root/key/(source.stem[:70]+'_Proxy.mov')
        if path.exists() and proxies.resolve(item,proxies.location(path))==path:
            reused += 1
        else:
            def report(text): progress(prefix+' · '+text)
            report.work = getattr(progress,'work',None)
            if report.work: report.work.latest = None
            render(directory,data['folder'],item,limit,report,cancel)
        record(prefix)
    return reused
