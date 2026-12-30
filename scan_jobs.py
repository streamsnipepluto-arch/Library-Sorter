"""Single resumable Qt inventory or comparison. Never persist executable actions."""
from contextlib import closing
import json
import os
import tempfile
import time
import uuid

from duplicates import checkpoint
import transfer_recovery
import universal_duplicates
import universal_index as index
import volumes

MARK = 'pending-scan.json'
STAGE = index.STAGE


def read(directory):
    try:
        job = json.loads((directory/MARK).read_text(encoding='utf8'))
        if not isinstance(job,dict) or job.get('version')!=1: return {}
        args = job['args']
        if job['kind']=='compare':
            mode,minimum,fresh = args
            if (mode not in ('Both','File','Directory') or type(minimum)!=int or
                    minimum not in [n<<20 for n in (0,1,10,100,1024)] or type(fresh)!=bool): return {}
        elif job['kind']!='index' or args!=[]: return {}
        if not isinstance(job['progress'],str) or not isinstance(job['completed'],list): return {}
        if not isinstance(job['mounts'],dict) or not isinstance(job['id'],str): return {}
        if not set(job['completed']).issubset(job['mounts']): return {}
        return job
    except FileNotFoundError:
        return None
    except (ValueError,TypeError,KeyError,OSError):
        return {}


def write(directory,job,filename=MARK):
    with tempfile.NamedTemporaryFile('w',dir=directory,delete=False,encoding='utf8') as f:
        temp = directory/f.name
        try:
            json.dump(job,f)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(directory/filename)
    finally:
        temp.unlink(missing_ok=True)


def stamp(path):
    try: st = path.stat()
    except FileNotFoundError: return None
    return [st.st_ino,st.st_size,st.st_mtime_ns]


def clear_stage(directory):
    stage = directory/STAGE
    if stage.exists() and (stage.resolve()!=stage.absolute() or stage.is_symlink()):
        raise ValueError('Unexpected linked inventory workspace.')
    for suffix in ('','-journal','-wal','-shm'):
        (stage/(index.CACHE+suffix)).unlink(missing_ok=True)


def discard(directory,expected):
    with transfer_recovery.exclusive(directory):
        if read(directory)!=expected: raise ValueError('Saved scan changed. Refresh Command center.')
        clear_stage(directory)
        (directory/MARK).unlink(missing_ok=True)


def run(directory,fs,notify,cancel,kind,args=(),resume=None,*,owner_id=None):
    with transfer_recovery.exclusive(directory):
        existing = read(directory)
        mounts = volumes.online()
        roots = {uid:str(root) for uid,root in mounts.items()}
        if not roots: raise ValueError('Connect a drive first.')
        active = directory/index.CACHE
        stage = directory/STAGE
        if resume is None:
            if existing is not None: raise ValueError('Resume or discard the saved scan in Command center first.')
            if kind not in ('index','compare'): raise ValueError('Unsupported scan.')
            if kind=='compare' and not active.exists(): raise ValueError('Scan all drives first.')
            clear_stage(directory)
            job = dict(version=1,id=owner_id or uuid.uuid4().hex,kind=kind,args=list(args),mounts=roots,
                       base=stamp(active),completed=[],progress='Starting')
            write(directory,job)
        else:
            if not existing or existing!=resume: raise ValueError('Saved scan changed. Refresh Command center.')
            job = existing
            kind,args = job['kind'],job['args']
            if roots!=job['mounts'] or stamp(active)!=job.get('base'):
                raise ValueError('Drives or index changed. Reconnect the original drives or discard and start over.')
        last = 0
        def progress(message):
            nonlocal last
            job['progress'] = str(message)[:240]
            notify(message)
            if time.monotonic()-last>=3:
                write(directory,job)
                last = time.monotonic()
        def saved(uid):
            job['stage_inode'] = (stage/index.CACHE).stat().st_ino
            job['completed'].append(uid)
            write(directory,job)
        try:
            checkpoint(cancel)
            if kind=='compare':
                # Always rebuild groups and protections. Prior reads remain cached evidence.
                result = universal_duplicates.scan(directory,fs,progress,cancel,*args)
            else:
                if not job['completed']:
                    clear_stage(directory)
                    stage.mkdir(exist_ok=True)
                    if active.exists():
                        progress('Preparing a private copy of the index…')
                        with closing(index.connect(directory)) as src, closing(index.connect(stage)) as dst:
                            src.backup(dst,pages=1024,progress=lambda *_:checkpoint(cancel))
                elif (stage.resolve()!=stage.absolute() or not (stage/index.CACHE).is_file()
                      or (stage/index.CACHE).is_symlink() or (stage/index.CACHE).stat().st_nlink!=1
                      or (stage/index.CACHE).stat().st_ino!=job.get('stage_inode')):
                    raise ValueError('Incomplete workspace. Discard this scan and start again.')
                result = index.scan(directory,progress,cancel,fs.project_reason,stage=stage,
                                    completed=job['completed'],saved=saved,expected=mounts)
                checkpoint(cancel)
                if stamp(active)!=job['base']: raise ValueError('Index changed. Start a new scan.')
                (stage/index.CACHE).replace(active)
        except Exception:
            write(directory,job)
            raise
        (directory/MARK).unlink()
        return result
