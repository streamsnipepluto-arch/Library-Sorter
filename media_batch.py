"""Resumable manual and independently scheduled video folders. No transfer actions."""
from contextlib import closing
import json
from pathlib import Path
import time
import uuid

import archive_index
from duplicates import Cancelled,checkpoint
import media_catalog
from index_dashboard import Pace
import receipts
import scan_jobs
import scene_tags
import sorter as fs
import transfer_recovery
import video_analysis
import video_events
import volumes
from workload_schedule import IdleGate

INTERVALS = (5,15,30,60,180,360,720,1440)
PRIORITIES = ('High','Normal','Low')
INTERVAL = 15*60


class YieldToUser(Cancelled):
    """Give the worker back without losing the watch."""


class WatchGate(IdleGate):
    def check(self,interrupted,wait,heartbeat=None):
        def observe(status):
            if status.startswith('Waiting for '):
                raise YieldToUser(status)
        super().check(interrupted,wait,observe)


def set_watch(directory,expected,enabled):
    with transfer_recovery.exclusive(directory):
        primary,extras = load(directory)
        if not expected or primary!=expected:
            raise ValueError('Batch changed. Reopen the dashboard.')
        if enabled and expected['state']!='complete':
            raise ValueError('Complete a manual batch first.')
        job = dict(expected,watch=enabled,due=0,paused=False,queued=int(time.time()))
        if not enabled and job['state'] in ('waiting','running'):
            job.update(state='stopped',note='Watch disabled')
        if enabled: check_overlap(job,extras)
        store(directory,job,extras)
        return job


def due(job,now):
    return bool(job and job.get('watch') is True and job['state'] in ('complete','waiting','running')
                and not job.get('paused') and now>=job.get('due',0))


MARK = 'video-batch.json'
TASK = 'Indexing video folder'
STATES = ('running','waiting','stopped','attention','complete')
VIDEO = tuple(ext for ext,kind in media_catalog.TYPES.items() if kind=='Video')
FILTER = """ FROM catalog c LEFT JOIN scene_tags s USING(uid,pathkey,signature)
    WHERE c.uid=? AND c.pathkey>=? AND c.pathkey<? AND c.missing=0 AND c.ext IN ("""+','.join('?' for _ in VIDEO)+')'


def validate(data):
    try:
        if type(data.get('minutes',15))!=int or data.get('minutes',15) not in INTERVALS: return {}
        if data.get('priority','Normal') not in PRIORITIES or type(data.get('paused',False))!=bool: return {}
        if any(type(data.get(k,0))!=int or not 0<=data.get(k,0)<10**11 for k in ('last','queued','last_event')): return {}
        if not isinstance(data,dict) or data.get('version')!=1 or data['state'] not in STATES: return {}
        if not all(isinstance(data[k],str) for k in ('id','uid','rel','path','note')): return {}
        if type(data.get('deferred',0))!=int or data.get('deferred',0)<0: return {}
        if type(data.get('watch',False))!=bool or type(data.get('due',0))!=int or not 0<=data.get('due',0)<10**11: return {}
        if type(data['auto'])!=bool or not isinstance(data['issues'],list) or not all(isinstance(x,str) for x in data['issues']): return {}
        if not isinstance(data['identity'],list) or len(data['identity'])!=2 or not data['identity'][1]: return {}
        if not all(type(n)==int and n>=0 for n in data['identity']+[data[k] for k in ('total','new','reused','failed','skipped')]): return {}
        return data
    except (ValueError,KeyError,TypeError,AttributeError): return {}


def load(directory):
    """Accept 04.61 single jobs. Commit all related checkpoints in one atomic replacement."""
    try:
        data = json.loads((directory/MARK).read_text(encoding='utf8'))
    except FileNotFoundError: return None,[]
    except (ValueError,OSError) as exc:
        raise ValueError('Unreadable batch file. Check video-batch.json.') from exc
    if isinstance(data,dict) and data.get('version')==2 and 'primary' in data:
        primary,extras = data['primary'],data.get('folders')
    elif data is None: raise ValueError('Invalid video folder checkpoint.')
    else:
        primary,extras = data,[]
    if (not isinstance(extras,list) or (primary is not None and not validate(primary))
            or any(not validate(j) or not j.get('watch') for j in extras)):
        raise ValueError('Invalid video folder checkpoints.')
    ids = [j['id'] for j in extras]+([primary['id']] if primary else [])
    if len(set(ids))!=len(ids): raise ValueError('Duplicate video folder IDs.')
    return primary,extras


def read(directory):
    try: return load(directory)[0]
    except ValueError: return {}


def store(directory,primary,extras):
    if extras:
        scan_jobs.write(directory,dict(version=2,primary=primary,folders=extras),MARK)
    elif primary:
        scan_jobs.write(directory,primary,MARK)
    else:
        (directory/MARK).unlink(missing_ok=True)


def watches(directory):
    primary,extras = load(directory)
    return ([primary] if primary and primary.get('watch') else [])+extras


def check_overlap(job,others):
    path = archive_index.key(job['rel'])+'/'
    for other in others:
        if job['uid']!=other['uid']: continue
        existing = archive_index.key(other['rel'])+'/'
        if path.startswith(existing) or existing.startswith(path):
            raise ValueError('Already covered or overlapping with '+other['path'])


def add_watch(directory,folder,priority='Normal',minutes=15):
    job = dict(choose(folder),watch=True,priority=priority,minutes=minutes,
               state='waiting',note='Waiting for idle time',queued=int(time.time()))
    if not validate(job): raise ValueError('Invalid video schedule.')
    with transfer_recovery.exclusive(directory):
        primary,extras = load(directory)
        check_overlap(job,extras+([primary] if primary and primary.get('watch') else []))
        store(directory,primary,extras+[job])
    return job


def change_watch(directory,expected,action,priority='Normal',minutes=15):
    with transfer_recovery.exclusive(directory):
        primary,extras = load(directory)
        if not expected or not expected.get('watch') or (expected!=primary and expected not in extras):
            raise ValueError('Watch changed. Refresh the list.')
        job = dict(expected)
        if action=='remove':
            if expected==primary:
                job.update(watch=False,paused=False)
                if job['state'] in ('waiting','running'): job.update(state='stopped',note='Watch disabled')
            else:
                extras.remove(expected)
                store(directory,primary,extras)
                return
        elif action=='schedule':
            job.update(priority=priority,minutes=minutes)
            if not validate(job): raise ValueError('Invalid video schedule.')
            if job.get('last') and job['state']=='complete': job['due'] = job['last']+minutes*60
        elif action=='pause': job['paused'] = True
        elif action=='resume':
            job.update(paused=False,state='waiting',note='Waiting for idle time',due=0,queued=int(time.time()))
        else: raise ValueError('Unknown watch action.')
        if expected==primary: primary = job
        else: extras[extras.index(expected)] = job
        store(directory,primary,extras)
        return job


def next_watch(jobs,mounts,now):
    # Each priority step grants a 15 minute head start. Age breaks starvation.
    def rank(j):
        since = j.get('due') or j.get('queued') or 0
        return since+PRIORITIES.index(j.get('priority','Normal'))*INTERVAL,since,j['id']
    return min((j for j in jobs if j['uid'] in mounts and due(j,now)),key=rank,default=None)


def choose(folder,auto=True):
    uid,rel = volumes.key(folder)
    if folder==Path(folder.anchor) or any(archive_index.archive_blocked(n,fs) for n in folder.parts[1:]):
        raise ValueError('Choose a local data folder outside system or synced locations.')
    identity = fs.folder_id(folder)
    if not identity[1] or volumes.resolve(uid,rel,volumes.online())!=folder:
        raise ValueError('Cannot verify the selected folder and drive.')
    return dict(version=1,id=uuid.uuid4().hex,uid=uid,rel=rel,path=str(folder),identity=list(identity),
                auto=auto,state='running',total=0,new=0,reused=0,failed=0,skipped=0,issues=[],note='Starting')


def locate(job):
    folder = volumes.resolve(job['uid'],job['rel'],volumes.online())
    if volumes.key(folder)!=(job['uid'],job['rel']) or list(fs.folder_id(folder))!=job['identity']:
        raise ValueError('Folder identity changed. Choose the original folder again.')
    return folder


def forget(directory,expected):
    with transfer_recovery.exclusive(directory):
        primary,extras = load(directory)
        if primary!=expected: raise ValueError('Batch changed. Reopen Batch index.')
        store(directory,None,extras)


def summary(job):
    return (f"{job['new']:,} new · {job['reused']:,} reused · {job['failed']:,} for review"
            f" · {job['skipped']:,} skipped entries")


def clips(db,args,cancel,query=FILTER):
    after = ''
    while True:
        checkpoint(cancel)
        rows = db.execute('SELECT c.uid,c.rel,c.pathkey,c.signature,c.ext,c.modified'+query+
            ' AND s.uid IS NULL AND c.pathkey>? ORDER BY c.pathkey LIMIT 100',(*args,after)).fetchall()
        if not rows: break
        after = rows[-1]['pathkey']
        yield from rows


def run(directory,job,previous,progress,cancel,setup,decode,*,closing_app=lambda:False,watch_pass=False,managed=False,changes=None):
    """Refresh inventory on every restart. Committed scene versions are the durable checkpoints."""
    with transfer_recovery.exclusive(directory):
        primary,extras = load(directory)
        extra = managed and previous!=primary
        if (extra and previous not in extras) or (not extra and previous!=primary):
            raise ValueError('Batch changed. Reopen Batch index.')
        if managed and (job!=previous or not job.get('watch')):
            raise ValueError('Watch changed. Reopen Watched folders.')
        if extra: slot = extras.index(previous)
        elif primary and primary.get('watch') and primary['id']!=job['id']:
            extras.append(primary)
        if changes is not None and not (managed and watch_pass and job['state']=='complete'):
            raise ValueError('A live pass requires a completed watched folder.')
        next_full = job.get('due',0)
        pace = Pace()
        job = dict(job,state='running',due=0,watch_pass=watch_pass,deferred=0,note='Refreshing folder inventory',stage='inventory',
                   new=0,reused=0,total=0,failed=0,skipped=0,issues=[],**pace.metrics())
        if changes is not None: job['note'] = 'Checking incoming footage'
        def publish(started=None):
            job.update(pace.metrics())
            if hasattr(progress,'batch'): progress.batch(dict(job,issues=list(job['issues']),started=started))
        def save():
            publish()
            if extra: extras[slot] = job
            store(directory,primary if extra else job,extras)
        save()
        try:
            checkpoint(cancel)
            folder = locate(job)
            job['path'] = str(folder)
            progress(job['note'])
            query = FILTER
            if changes is None:
                _,skipped = archive_index.index_folder(directory,folder,fs,progress,cancel,
                    (job['uid'],job['rel']),expected_folder=tuple(job['identity']))
            prefix = archive_index.key(job['rel'])
            # Slash and zero are adjacent in the BINARY ordering used for path keys.
            args = (job['uid'],prefix+'/',prefix+'0',*VIDEO)
            with closing(receipts.connect(directory)) as db:
                if changes is not None:
                    skipped = video_events.apply(db,folder,directory,job,changes,VIDEO,cancel)
                    query = FILTER+' AND c.pathkey IN (SELECT pathkey FROM arrived)'
                    if locate(job)!=folder: raise ValueError('Watch changed during event indexing.')
                scene_tags.schema(db)
                db.execute("""CREATE TABLE IF NOT EXISTS video_failures(
                    uid TEXT,pathkey TEXT,signature TEXT,reason TEXT,PRIMARY KEY(uid,pathkey))""")
                if job.get('watch'):
                    import incoming_shoots
                    incoming_shoots.capture(db,query,args,progress,cancel,watch_pass and changes is None)
                total,reused = db.execute('SELECT count(*),count(s.uid)'+query,args).fetchone()
                job.update(total=total,reused=reused,skipped=skipped,stage='scanning',note='Checking clips')
                save()
                engine = None
                last = 0
                for row in clips(db,args,cancel,query):
                    checkpoint(cancel)
                    ordinal = job['deferred']+reused+job['new']+job['failed']+1
                    name = Path(row['rel']).name
                    def report(message):
                        progress(f'{ordinal:,} / {total:,} · {name} · {message}')
                    if hasattr(progress,'work'): progress.work.sample('Video indexing',(ordinal-1)/total)
                    if locate(job)!=folder: raise ValueError('Drive mount changed. Resume the batch.')
                    job['note'] = f'{ordinal:,} / {total:,} · {name}'
                    publish()
                    if time.monotonic()-last>=2:
                        save()
                        last = time.monotonic()
                    supported = '.'+row['ext'] in video_analysis.VIDEO
                    key = row['uid'],row['pathkey'],row['signature']
                    if watch_pass:
                        try:
                            candidate = archive_index.locate(row,fs)
                            readable = video_events.available(candidate)
                        except (ValueError,OSError):
                            readable = False
                        if not readable or (changes is None and row['modified']>time.time()-120):
                            job['deferred'] += 1
                            continue
                        failure = db.execute('SELECT reason FROM video_failures WHERE uid=? AND pathkey=? AND signature=?',key).fetchone()
                        if failure:
                            job['failed'] += 1
                            if len(job['issues'])<50: job['issues'].append(f"{row['rel']} · {failure[0]}")
                            continue
                    if engine is None and supported:
                        job['stage'] = 'setup'
                        publish()
                        engine = setup(report,cancel)
                        job['stage'] = 'scanning'
                        publish()
                    try:
                        if not supported: raise ValueError('Unsupported video format')
                        mounts = volumes.online()
                        path = volumes.resolve(job['uid'],row['rel'],mounts)
                        item = dict(row,kind='Video',historic=False,mount=mounts[job['uid']])
                        if not path.is_relative_to(folder): raise ValueError('Outside selected folder')
                        pace.start(cancel)
                        publish((pace.start_time,pace.pause))
                        scene_tags.scan(directory,item,decode,engine,report,cancel)
                        pace.finish(cancel)
                        with db:
                            db.execute('DELETE FROM video_failures WHERE uid=? AND pathkey=?',key[:2])
                        job['new'] += 1
                    except (ValueError,OSError) as exc:
                        if locate(job)!=folder: raise ValueError('Drive mount changed. Resume the batch.') from exc
                        with db:
                            db.execute('INSERT OR REPLACE INTO video_failures VALUES(?,?,?,?)',(*key,str(exc)[:250]))
                        job['failed'] += 1
                        if len(job['issues'])<50: job['issues'].append(f"{row['rel']} · {str(exc)[:250]}")
                    publish()
                checkpoint(cancel)
                if locate(job)!=folder: raise ValueError('Drive mount changed. Resume the batch.')
                if total and hasattr(progress,'work'): progress.work.sample('Video indexing',1)
                job.update(state='complete',note='Finished with issues' if job['failed'] else 'Finished')
                if changes is not None:
                    job['due'] = next_full
                    job['note'] = 'Live update · '+job['note']
                    job['last_event'] = int(time.time())
                elif job.get('watch'):
                    job['last'] = int(time.time())
                    job['due'] = job['last']+job.get('minutes',15)*60
                    if job['deferred']: job['note'] += f" · {job['deferred']} recent clips deferred"
        except YieldToUser as exc:
            busy = not str(exc).startswith('Waiting for 5 minutes')
            job.update(state='waiting',note=str(exc) if busy else 'Waiting for idle time',
                       due=int(time.time())+120 if busy else 0)
        except Cancelled:
            job.update(state='running' if closing_app() and (job['auto'] or job.get('watch')) else 'stopped',note='Progress saved')
            save()
            raise
        except Exception as exc:
            checkpoint_requested = cancel is not None and getattr(cancel,'stop',cancel).is_set()
            offline = job['uid'] not in volumes.online()
            if checkpoint_requested and not closing_app():
                job.update(state='stopped',note='Progress saved')
                save()
                raise Cancelled() from exc
            job.update(state='waiting' if offline else 'attention',
                       note='Reconnect the original drive.' if offline else str(exc)[:300])
        save()
        return job
