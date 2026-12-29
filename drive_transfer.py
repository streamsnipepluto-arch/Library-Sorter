"""Verified folder transfers. Publish and retire each use a local, no-replace rename."""
from dataclasses import dataclass
from pathlib import Path
import json
import os
import shutil
import stat

import receipts
import volumes

RESERVE = 1024**3


@dataclass
class Plan:
    source: Path
    target: Path
    dirs: dict
    files: dict
    source_uid: str
    target_uid: str
    parent_id: tuple
    copy_only: bool

    @property
    def size(self):
        return sum(sig[2] for sig in self.files.values())


def vacant(path):
    try: path.lstat()
    except FileNotFoundError: return
    raise FileExistsError('Path occupied. No merging or overwriting: '+str(path))


def inventory(root,fs):
    dirs,files={},{}
    stack=[root]
    while stack:
        folder=stack.pop()
        dirs[str(folder.relative_to(root))]=fs.folder_id(folder)
        for p in sorted(folder.iterdir()):
            info=p.lstat()
            if fs.unsafe(info) or fs.blocked(p.name) or p.name.casefold() in fs.MARKERS:
                raise ValueError('Excluded entry in folder: '+str(p))
            if stat.S_ISDIR(info.st_mode):
                stack.append(p)
            else:
                files[str(p.relative_to(root))]=fs.stamp(p)
    return dirs,files


def plan(source,parent,fs):
    import dependency_guard
    if source==Path(source.anchor) or Path.home().is_relative_to(source) or fs.HERE.is_relative_to(source):
        raise ValueError('Choose an ordinary data folder, not a drive, profile or app root.')
    if source.parent==Path.home() and source.name.casefold() in {
            'desktop','downloads','documents','music','pictures','videos'}:
        raise ValueError('Choose a subfolder inside this Windows user folder.')
    target,dirs,files,identity=fs.project_plan(source,parent)
    parent_id,dst,src=identity
    if src==dst: raise ValueError('Choose a different destination volume.')
    if source==Path(source.anchor)/'Library':
        raise ValueError('Select a folder inside Library.')
    protected=any(fs.blocked(p.name) for p in source.parents if p.name)
    if any(dependency_guard.file_reason(f.src) for f in files):
        protected=True
    try: fs.check_project(source)
    except ValueError: protected=True
    for folder,_ in dirs:
        if fs.project_reason(list(folder.iterdir())):
            protected=True
            break
    return Plan(source,target,{str(p.relative_to(source)):sig for p,sig in dirs},
                {str(f.src.relative_to(source)):f.sig for f in files},src,dst,parent_id,protected)


def guard(path,uid,fs):
    fs.ensure(path.parent)
    if volumes.key(path)[0]!=uid:
        raise ValueError('Volume changed: '+str(path))


def check_space(parent,size):
    if shutil.disk_usage(parent).free<size+RESERVE:
        raise ValueError('Insufficient free space. Keep at least 1 GiB free.')


def check_tree(root,manifest,uid,fs,original=False,progress=lambda msg:None):
    meter=getattr(progress,'meter',None)
    if meter:
        meter.state('Verifying source' if original else 'Verifying destination')
    guard(root,uid,fs)
    dirs,files=inventory(root,fs)
    if set(files)!=set(manifest['hashes']): raise ValueError('Incomplete transfer manifest')
    identities=manifest['source_dirs' if original else 'target_dirs']
    signatures=manifest['source_files' if original else 'target_files']
    if dirs!={p:tuple(v) for p,v in identities.items()} or files!={p:tuple(v) for p,v in signatures.items()}:
        raise ValueError('Folder contents or identity changed: '+str(root))
    for i,(rel,sha) in enumerate(manifest['hashes'].items(),1):
        progress(f'Verifying {i}/{len(files)} · {rel}')
        path=root/rel
        guard(path,uid,fs)
        if fs.digest(path).hex()!=sha or fs.stamp(path)!=files[rel]:
            raise ValueError('Changed file: '+str(path))
    if inventory(root,fs)!=(dirs,files):
        raise ValueError('Folder changed during verification.')


def stage_tree(source,stage,dirs,files,src,dst,fs,progress,expected=None):
    guard(stage,dst,fs)
    vacant(stage)
    stage.mkdir()
    for rel in sorted(dirs,key=lambda x:len(Path(x).parts)):
        if rel=='.': continue
        guard(stage/rel,dst,fs)
        (stage/rel).mkdir()
    hashes={}
    for i,(rel,sig) in enumerate(files.items(),1):
        progress(f'Copying {i}/{len(files)} · {rel}')
        a,b=source/rel,stage/rel
        guard(a,src,fs)
        guard(b,dst,fs)
        if fs.stamp(a)!=sig: raise ValueError('Source changed: '+str(a))
        sha=expected[rel] if expected is not None else fs.digest(a).hex()
        row=fs.ProjectFile(a,b,sig,stage.parent)
        if fs.apply(row,sha=sha)!='Verified copy':
            raise ValueError('Unexpected staging conflict: '+str(b))
        with b.open('rb+') as stream:
            os.fsync(stream.fileno())
        hashes[rel]=sha
    out_dirs,out_files=inventory(stage,fs)
    if set(out_dirs)!=set(dirs) or set(out_files)!=set(files):
        raise ValueError('Staging tree changed')
    manifest=dict(source_dirs=dirs,source_files=files,target_dirs=out_dirs,
                  target_files=out_files,hashes=hashes)
    check_tree(stage,manifest,dst,fs,progress=progress)
    return manifest


def retire(hold,target,manifest,src,dst,fs,progress):
    meter=getattr(progress,'meter',None)
    if meter:
        meter.state('Releasing originals')
    # Never recursively delete a directory. Remove only unchanged, verified pairs.
    guard(hold,src,fs)
    dirs,files=inventory(hold,fs)
    for subset,field in ((dirs,'source_dirs'),(files,'source_files')):
        if any(sig!=tuple(manifest[field].get(name,())) for name,sig in subset.items()):
            raise ValueError('Unexpected or changed entry in original holding folder')
    for i,rel in enumerate(files,1):
        sha=manifest['hashes'][rel]
        progress(f'Releasing verified original {i}/{len(manifest["hashes"])} · {rel}')
        a,b=hold/rel,target/rel
        for path,uid,field in ((b,dst,'target_files'),(a,src,'source_files')):
            guard(path,uid,fs)
            if fs.stamp(path)!=tuple(manifest[field][rel]) or fs.digest(path).hex()!=sha:
                raise ValueError('File changed during source cleanup: '+str(path))
        progress(f'Confirmed pair {i}/{len(files)} · {rel}')
        guard(b,dst,fs)
        guard(a,src,fs)
        if fs.stamp(b)!=tuple(manifest['target_files'][rel]) or fs.stamp(a)!=tuple(manifest['source_files'][rel]):
            raise ValueError('File changed before source cleanup')
        a.unlink()
    for rel in sorted(dirs,key=lambda x:len(Path(x).parts),reverse=True):
        folder=hold/rel
        guard(folder,src,fs)
        if fs.folder_id(folder)!=tuple(manifest['source_dirs'][rel]):
            raise ValueError('Original folder replaced')
        folder.rmdir()


def execute(item,move,directory,fs,progress=lambda msg:None,*,require_complete=False):
    import transfer_recovery as recovery
    source,target=item.source,item.target
    if directory.is_relative_to(source): raise ValueError('Cannot transfer the active receipt database')
    if move and item.copy_only: raise ValueError('Project or sidecar bundle is copy only.')
    with recovery.exclusive(directory),receipts.Receipt(directory,'DRIVE-MOVE' if move else 'DRIVE-COPY') as journal:
        if plan(source,target.parent,fs)!=item:
            raise ValueError('Preview changed. Select the folders again.')
        check_space(target.parent,item.size)
        manifest=dict(version=107,batch=journal.batch,phase='staging',
                      source_dirs=item.dirs,source_files=item.files,src=item.source_uid,
                      dst=item.target_uid,parent_id=item.parent_id,copy_only=item.copy_only)
        saved=target.parent/'.LibrarySorter-Recovery'/journal.batch/target.name
        key=journal.plan('drive_move' if move else 'drive_copy',target,source,
                         manifest,recovery=str(saved))
        result=recovery.attempt(item,move,journal,key,manifest,fs,progress)
        if require_complete and manifest["phase"]!="complete":
            raise ValueError(result)
        return result


def restore(entry,fs):
    source,target=Path(entry['source']),Path(entry['target'])
    recovery=Path(entry['recovery'])
    manifest=json.loads(entry['signature'])
    src,dst=manifest['src'],manifest['dst']
    guard(source,src,fs)
    guard(target,dst,fs)
    if recovery.parent.exists(): guard(recovery,dst,fs)
    vacant(recovery)
    check_tree(target,manifest,dst,fs)
    if entry['kind']=='drive_move':
        vacant(source)
        hold=source.parent/('.LibrarySorter-hold-'+entry['batch'])
        restored=False
        if os.path.lexists(hold):
            # A partial cleanup can leave a subset. Retain it for manual inspection.
            try: check_tree(hold,manifest,src,fs,True)
            except (OSError,ValueError): pass
            else:
                vacant(source)
                fs.rename_new(hold,source)
                restored=True
        if not restored:
            vacant(source)
            check_space(source.parent,sum(sig[2] for sig in manifest['target_files'].values()))
            stage=source.parent/('.LibrarySorter-restore-'+entry['batch']+'-'+os.urandom(4).hex())
            dirs,files=inventory(target,fs)
            stage_tree(target,stage,dirs,files,dst,src,fs,lambda msg:None,manifest['hashes'])
            guard(source,src,fs)
            vacant(source)
            fs.rename_new(stage,source)
    else:
        check_tree(source,manifest,src,fs,True)
    try:
        check_tree(target,manifest,dst,fs)
        fs.ensure(recovery.parent,True)
        guard(recovery,dst,fs)
        vacant(recovery)
        fs.rename_new(target,recovery)
    except (ValueError,OSError) as ex:
        if entry['kind']=='drive_copy': raise
        return f'Original restored. Destination retained at {target}: {ex}'
    return 'Verified folder retained at '+str(recovery)
