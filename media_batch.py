"""One local, resumable folder inventory and scene scan. No transfer actions."""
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
import volumes
from workload_schedule import IdleGate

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
        if not expected or read(directory)!=expected:
            raise ValueError('Batch changed. Reopen the dashboard.')
        if enabled and expected['state']!='complete':
            raise ValueError('Complete a manual batch first.')
        job = dict(expected,watch=enabled,due=0)
        if not enabled and job['state'] in ('waiting','running'):
            job.update(state='stopped',note='Watch disabled')
        scan_jobs.write(directory,job,MARK)
        return job


def due(job,now):
    return bool(job and job.get('watch') is True and job['state'] in ('complete','waiting','running')
                and now>=job.get('due',0))


MARK = 'video-batch.json'
TASK = 'Indexing video folder'
STATES = ('running','waiting','stopped','attention','complete')
VIDEO = tuple(ext for ext,kind in media_catalog.TYPES.items() if kind=='Video')
FILTER = """ FROM catalog c LEFT JOIN scene_tags s USING(uid,pathkey,signature)
    WHERE c.uid=? AND c.pathkey>=? AND c.pathkey<? AND c.missing=0 AND c.ext IN ("""+','.join('?' for _ in VIDEO)+')'


def read(directory):
    try:
        data = json.loads((directory/MARK).read_text(encoding='utf8'))
        if not isinstance(data,dict) or data.get('version')!=1 or data['state'] not in STATES: return {}
        if not all(isinstance(data[k],str) for k in ('id','uid','rel','path','note')): return {}
        if type(data.get('deferred',0))!=int or data.get('deferred',0)<0: return {}
        if type(data.get('watch',False))!=bool or type(data.get('due',0))!=int or not 0<=data.get('due',0)<10**11: return {}
        if type(data['auto'])!=bool or not isinstance(data['issues'],list) or not all(isinstance(x,str) for x in data['issues']): return {}
        if not isinstance(data['identity'],list) or len(data['identity'])!=2 or not data['identity'][1]: return {}
        if not all(type(n)==int and n>=0 for n in data['identity']+[data[k] for k in ('total','new','reused','failed','skipped')]): return {}
        return data
    except FileNotFoundError: return None
    except (ValueError,KeyError,TypeError,OSError): return {}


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
        if read(directory)!=expected: raise ValueError('Batch changed. Reopen Batch index.')
        (directory/MARK).unlink()


def summary(job):
    return (f"{job['new']:,} new · {job['reused']:,} reused · {job['failed']:,} for review"
            f" · {job['skipped']:,} skipped entries")


def clips(db,args,cancel):
    after = ''
    while True:
        checkpoint(cancel)
        rows = db.execute('SELECT c.uid,c.rel,c.pathkey,c.signature,c.ext,c.modified'+FILTER+
            ' AND s.uid IS NULL AND c.pathkey>? ORDER BY c.pathkey LIMIT 100',(*args,after)).fetchall()
        if not rows: break
        after = rows[-1]['pathkey']
        yield from rows


def run(directory,job,previous,progress,cancel,setup,decode,*,closing_app=lambda:False,watch_pass=False):
    """Refresh inventory on every restart. Committed scene versions are the durable checkpoints."""
    with transfer_recovery.exclusive(directory):
        if read(directory)!=previous: raise ValueError('Batch changed. Reopen Batch index.')
        pace = Pace()
        job = dict(job,state='running',due=0,watch_pass=watch_pass,deferred=0,note='Refreshing folder inventory',stage='inventory',
                   new=0,reused=0,total=0,failed=0,skipped=0,issues=[],**pace.metrics())
        def publish(started=None):
            job.update(pace.metrics())
            if hasattr(progress,'batch'): progress.batch(dict(job,issues=list(job['issues']),started=started))
        def save():
            publish()
            scan_jobs.write(directory,job,MARK)
        save()
        try:
            checkpoint(cancel)
            folder = locate(job)
            job['path'] = str(folder)
            progress(job['note'])
            _,skipped = archive_index.index_folder(directory,folder,fs,progress,cancel,
                (job['uid'],job['rel']),expected_folder=tuple(job['identity']))
            prefix = archive_index.key(job['rel'])
            # Slash and zero are adjacent in the BINARY ordering used for path keys.
            args = (job['uid'],prefix+'/',prefix+'0',*VIDEO)
            with closing(receipts.connect(directory)) as db:
                scene_tags.schema(db)
                db.execute("""CREATE TABLE IF NOT EXISTS video_failures(
                    uid TEXT,pathkey TEXT,signature TEXT,reason TEXT,PRIMARY KEY(uid,pathkey))""")
                total,reused = db.execute('SELECT count(*),count(s.uid)'+FILTER,args).fetchone()
                job.update(total=total,reused=reused,skipped=skipped,stage='scanning',note='Checking clips')
                save()
                engine = None
                last = 0
                for row in clips(db,args,cancel):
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
                        if row['modified']>time.time()-120:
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
                if job.get('watch'):
                    job['due'] = int(time.time())+INTERVAL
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
