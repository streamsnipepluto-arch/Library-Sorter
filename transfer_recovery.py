"""Recovery of whole-folder transfers. Startup discovery never mutates either drive."""
from contextlib import closing, contextmanager
from pathlib import Path
import json
import os
import threading
import uuid

import receipts
import volumes


class Stopped(ValueError):
    pass


class Controls:
    def __init__(self, notify, meter=None):
        self.meter=meter
        self.notify=notify
        self.go=threading.Event()
        self.go.set()
        self.waiting=threading.Event()
        self.cancelled=threading.Event()

    def pause(self):
        self.go.clear()

    def resume(self):
        self.go.set()

    def cancel(self):
        self.cancelled.set()
        self.go.set()

    def __call__(self,message):
        if not self.go.is_set():
            if self.meter:
                previous=self.meter.phase
                self.meter.phase='Paused'
                self.meter.emit(True)
            self.notify('Paused at a safe boundary. Resume or stop and save.')
            self.waiting.set()
            self.go.wait()
            self.waiting.clear()
            if self.meter:
                self.meter.phase=previous
                self.meter.emit(True)
        if self.cancelled.is_set():
            raise Stopped('Stopped at a safe boundary. Open Recovery to resume.')
        if self.meter:
            self.meter.message(message)
        else:
            self.notify(message)


@contextmanager
def exclusive(directory):
    """One folder transfer or rollback at a time, including across app instances."""
    with (directory/'folder-transfer.lock').open('a+b') as lock:
        try:
            if os.name=='nt':
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as ex:
            raise ValueError('Another folder operation is running.') from ex
        yield


def interrupted(row,manifest):
    return (row['state'] in ('planned','uncertain') or
            (row['state']=='done' and manifest.get('phase')=='cleanup'))


def pending(directory):
    with closing(receipts.connect(directory)) as db:
        rows=db.execute("""SELECT e.*,l.src_vol,l.dst_vol FROM entries e
            JOIN locations l ON e.id=l.entry
            WHERE kind IN ('drive_move','drive_copy') AND state IN ('planned','uncertain','done')
            AND (state!='done' OR signature LIKE '%"phase": "cleanup"%')
            ORDER BY id DESC""")
        jobs=[]
        for row in rows:
            data=json.loads(row['signature'])
            if data.get('version')==107 and interrupted(row,data):
                jobs.append(dict(row,phase=data['phase']))
        return jobs


def stage_files(item,stage,data,fs,progress,checkpoint):
    import drive_transfer as dt
    src,dst=item.source_uid,item.target_uid
    dt.guard(stage,dst,fs)
    if 'stage_id' not in data:
        dt.vacant(stage)
        stage.mkdir()
        data['stage_id']=fs.folder_id(stage)
        checkpoint()
    if fs.folder_id(stage)!=tuple(data['stage_id']):
        raise ValueError('Staging folder replaced. Inspect the receipt.')
    dirs,files=dt.inventory(stage,fs)
    if not dirs.keys()<=item.dirs.keys() or not files.keys()<=item.files.keys():
        raise ValueError('Unexpected staging entries. Inspect before continuing.')
    remaining=sum(sig[2] for rel,sig in item.files.items()
                  if rel not in files or files[rel][2]!=sig[2])
    dt.check_space(stage,remaining)
    meter=getattr(progress,'meter',None)
    if meter:
        meter.resume_bytes(remaining)
    for rel in sorted(item.dirs,key=lambda x:len(Path(x).parts)):
        if rel in dirs: continue
        dt.guard(stage/rel,dst,fs)
        (stage/rel).mkdir()
    hashes={}
    for i,(rel,sig) in enumerate(item.files.items(),1):
        if meter:
            meter.state('Hashing source')
        action='File' if meter else 'Copying'
        progress(f'{action} {i}/{len(item.files)} · {rel}')
        a,b=item.source/rel,stage/rel
        dt.guard(a,src,fs)
        dt.guard(b,dst,fs)
        if fs.stamp(a)!=sig: raise ValueError('Source changed: '+str(a))
        sha=fs.digest(a).hex()
        reused=False
        if rel in files:
            if meter:
                meter.state('Checking staged file')
            if fs.stamp(b)!=files[rel]: raise ValueError('Staged file changed during resume')
            if files[rel][2]<sig[2]:
                # Preserve an interrupted file outside the published tree. Never overwrite it.
                partial=stage.parent/('.LibrarySorter-partial-'+data['batch']+'-'+uuid.uuid4().hex[:8])
                dt.vacant(partial)
                fs.rename_new(b,partial)
            elif fs.digest(b).hex()!=sha:
                raise ValueError('Staged contents conflict: '+str(b))
            else:
                reused=True
                progress(f'Reusing verified file {i}/{len(item.files)} · {rel}')
        if rel not in files or files[rel][2]<sig[2]:
            row=fs.ProjectFile(a,b,sig,stage.parent)
            options={'meter':meter} if meter else {}
            if fs.apply(row,sha=sha,**options)!='Verified copy':
                raise ValueError('Unexpected staging conflict: '+str(b))
        with b.open('rb+') as stream: os.fsync(stream.fileno())
        hashes[rel]=sha
        if meter:
            meter.verified(sig[2],reused)
    out_dirs,out_files=dt.inventory(stage,fs)
    if out_dirs.keys()!=item.dirs.keys() or out_files.keys()!=item.files.keys():
        raise ValueError('Staging tree changed')
    data.update(target_dirs=out_dirs,target_files=out_files,hashes=hashes)
    dt.check_tree(stage,data,dst,fs,progress=progress)


def run(item,move,journal,key,data,fs,progress):
    import drive_transfer as dt
    source,target=item.source,item.target
    src,dst=item.source_uid,item.target_uid
    stage=target.parent/('.LibrarySorter-stage-'+journal.batch)
    hold=source.parent/('.LibrarySorter-hold-'+journal.batch)
    data.update(stage=str(stage),hold=str(hold))
    def checkpoint():
        journal.finish(key,data,'planned',data['phase'])
    dt.guard(source,src,fs)
    dt.guard(target,dst,fs)
    if fs.folder_id(target.parent)!=item.parent_id:
        raise ValueError('Destination parent replaced')
    if move and item.copy_only: raise ValueError('Project or sidecar bundle is copy only.')
    meter=getattr(progress,'meter',None)
    starting_phase=data['phase']
    if meter:
        meter.begin(item,move,'Inspecting folder')
        if starting_phase!='staging':
            meter.late_resume()
    if starting_phase not in ('staging','publish','hold','cleanup'):
        raise ValueError('Unknown recovery phase')
    if starting_phase=='staging':
        if dt.plan(source,target.parent,fs)!=item:
            raise ValueError('Source tree changed. Inspect before restarting.')
        stage_files(item,stage,data,fs,progress,checkpoint)
        dt.check_tree(source,data,src,fs,True,progress)
        data['phase']='publish'
        checkpoint()
    if data['phase']=='publish':
        if meter: meter.state('Checking destination')
        progress('Checking destination before publication')
        if os.path.lexists(stage):
            dt.vacant(target)
            if starting_phase=='publish':
                dt.check_tree(stage,data,dst,fs,progress=progress)
                dt.check_tree(source,data,src,fs,True,progress)
            if meter: meter.state('Publishing')
            progress('Publishing verified folder')
            dt.guard(stage,dst,fs)
            if fs.folder_id(target.parent)!=item.parent_id: raise ValueError('Destination changed')
            fs.rename_new(stage,target)
        dt.check_tree(target,data,dst,fs,progress=progress)
        if move:
            data['phase']='hold'
            checkpoint()
        else:
            data['phase']='complete'
            journal.finish(key,data,detail='Verified copy. Original retained.')
    if data['phase']=='hold':
        if starting_phase=='hold':
            dt.check_tree(target,data,dst,fs,progress=progress)
        if os.path.lexists(source):
            dt.vacant(hold)
            dt.check_tree(source,data,src,fs,True,progress)
            if meter: meter.state('Securing original')
            progress('Securing original folder before cleanup')
            dt.guard(source,src,fs)
            dt.guard(target,dst,fs)
            if dt.inventory(source,fs)!=(item.dirs,item.files):
                raise ValueError('Source changed before retirement')
            if fs.folder_id(target)!=tuple(data['target_dirs']['.']):
                raise ValueError('Published folder replaced')
            fs.check_project(source)
            try:
                fs.rename_new(source,hold)
            except OSError:
                # If the original could not be retired, retract our own published tree.
                dt.guard(target,dst,fs)
                if os.path.lexists(source) and fs.folder_id(target)==tuple(data['target_dirs']['.']):
                    dt.vacant(stage)
                    data['phase']='publish'
                    checkpoint()
                    fs.rename_new(target,stage)
                raise
        else:
            dt.check_tree(hold,data,src,fs,True,progress)
        data['phase']='cleanup'
        journal.finish(key,data,detail='Source cleanup pending.')
    if data['phase']=='cleanup':
        try:
            dt.vacant(source)
            if starting_phase=='cleanup':
                dt.check_tree(target,data,dst,fs,progress=progress)
            if os.path.lexists(hold):
                dt.retire(hold,target,data,src,dst,fs,progress)
        except (ValueError,OSError) as ex:
            detail=f'Published. Source cleanup incomplete. Open Recovery or undo. {ex}'
            journal.finish(key,data,detail=detail)
            return detail
        data['phase']='complete'
        journal.finish(key,data,detail='Verified move complete')
    return f'Verified {len(item.files)} files at {target}. Receipt {journal.batch}'


def attempt(item,move,journal,key,data,fs,progress):
    try:
        return run(item,move,journal,key,data,fs,progress)
    except (ValueError,OSError) as ex:
        state='done' if data['phase']=='cleanup' else 'uncertain'
        journal.finish(key,data,state,str(ex))
        if isinstance(ex,Stopped): return str(ex)
        raise ValueError(f'{ex}. Open Recovery to retry receipt {journal.batch}.') from ex


def resume(directory,batch,fs,progress=lambda msg:None,*,confirm_move=False):
    import drive_transfer as dt
    with exclusive(directory),receipts.Receipt(directory,'RESUME') as journal:
        row=journal.db.execute("""SELECT * FROM entries WHERE batch=?
            AND kind IN ('drive_move','drive_copy')""",(batch,)).fetchone()
        if not row: raise ValueError('Transfer receipt not found')
        data=json.loads(row['signature'])
        if data.get('version')!=107 or not interrupted(row,data) or data.get('batch')!=batch:
            raise ValueError('Transfer already complete or not resumable')
        move=row['kind']=='drive_move'
        if move and not confirm_move:
            raise ValueError('Confirm the move before resuming source removal.')
        journal.batch=batch
        entry=volumes.remap(journal.db,row,volumes.online())
        source,target=Path(entry['source']),Path(entry['target'])
        item=dt.Plan(source,target,{p:tuple(v) for p,v in data['source_dirs'].items()},
                     {p:tuple(v) for p,v in data['source_files'].items()},
                     data['src'],data['dst'],tuple(data['parent_id']),data['copy_only'])
        return attempt(item,move,journal,row['id'],data,fs,progress)
