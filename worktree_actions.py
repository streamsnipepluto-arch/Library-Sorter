"""Explicit, one-target cleanup after a fresh, verified full snapshot."""
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import tempfile
from pathlib import Path
from uuid import uuid4

from duplicates import checkpoint
from migration_import import publish
import project_backup as backup
import quarantine
import worktree_review as review

RECEIPTS = 'Worktree receipts'
CACHES = frozenset(backup.GENERATED) | {'venv','.nuxt','.turbo'}
RETIRE = 'Retire linked worktree'
RECLAIM = 'Reclaim generated folder'


@dataclass(frozen=True)
class Plan:
    root: Path
    group: review.Family
    row: review.Checkout
    output: str
    snapshot: backup.Preview

    @property
    def action(self):
        return RECLAIM if self.output else RETIRE

    @property
    def phrase(self):
        return ('RECLAIM ' if self.output else 'RETIRE ')+self.snapshot.source.name


def current(root, group, row, progress, cancel):
    if row not in group.rows or not row.identity:
        raise ValueError('Select an inspected checkout.')
    # Do not authorize an operation from a prior observation or a cached receipt.
    fresh = review.family(group.host,root,progress,cancel,base=group.base)
    if fresh.identity != group.identity or fresh.origin != group.origin:
        raise ValueError('Repository identity changed. Rescan.')
    branch = lambda g: {b.name:b.tip for b in g.branches}
    if branch(fresh) != branch(group):
        raise ValueError('Branch tips changed. Rescan.')
    target = next((item for item in fresh.rows if item.path==row.path),None)
    normalized = replace(row,generated=tuple(replace(o,repeated=0) for o in row.generated))
    if target != normalized:
        raise ValueError('Worktree, branch or generated files changed. Rescan.')
    return target


def validate_checkout(row):
    if (not row.branch or row.changes != 'Clean' or any(reason not in (
            'Preserve repository root','Review generated folders first','Ignored files present',
            'Protected branch','No confirmed merge into integration branch','No cached ref',
            'Ahead','Behind','Diverged') for reason in row.blockers)):
        raise ValueError('Resolve Git changes, locks or incomplete checks before dependency cleanup.')


def validate_output(row, output):
    backup.valid_name(output)
    candidate = next((o for o in row.generated if o.name == output),None)
    if not candidate or candidate.issue or output.split('/')[-1] not in CACHES:
        raise ValueError('Choose a fully measured supported dependency or cache folder.')
    validate_checkout(row)
    literal = ':(literal)'+output
    if review.run(row.path,'ls-files','--cached','--others','--exclude-standard','-z','--',literal):
        raise ValueError('Contains tracked or non-ignored files. Preserve this directory.')
    if not review.run(row.path,'ls-files','--others','--ignored','--exclude-standard','-z','--',literal):
        raise ValueError('Git did not confirm ignored files.')
    return row.path/output


def preview(root, group, row, destination, progress=lambda msg:None, cancel=None, *, output=''):
    root,destination = Path(root),Path(destination)
    item = current(root,group,row,progress,cancel)
    if output:
        source = validate_output(item,output)
    else:
        if item.role!='Linked' or item.blockers or not group.base or not item.branch:
            raise ValueError('Only a clean, merged, published linked branch is eligible.')
        source = item.path
        if review.run(source,'for-each-ref','--format=%(refname)','refs/worktree','refs/bisect','refs/rewritten'):
            raise ValueError('Worktree has private Git references. Keep this checkout.')
        if any(r.path != source and (source in r.path.parents or r.path in source.parents)
               for r in group.rows):
            raise ValueError('Overlapping registered worktrees.')
        if backup.parent_workspace(source):
            raise ValueError('Nested workspace. Keep this checkout.')
        stages = review.run(source,'ls-files','--stage','-z').split('\0')
        if any(s.startswith(('160000 ','120000 ')) for s in stages):
            raise ValueError('Submodule or symbolic link present.')
        tags = review.run(source,'ls-files','-v','-z').split('\0')
        if any(s and not s.startswith('H ') for s in tags):
            raise ValueError('Sparse, hidden or unusual index entries.')
    if (source in Path.cwd().parents or source == Path.cwd() or source in Path(__file__).resolve().parents
            or os.path.ismount(source) or any(r.path==destination or r.path in destination.parents
                                              for r in group.rows)):
        raise ValueError('Choose a separate backup location and close active workspaces.')
    plan = backup.preview(source,destination,progress,cancel)
    if not output:
        tracked = {s[2:] for s in tags if s}
        if tracked != {f.name for f in plan.files if f.name!='.git'}:
            raise ValueError('The working folder differs from the tracked file set.')
    for name in (*plan.folders,*(f.name for f in plan.files)):
        if '.git' in name.casefold().split('/') and (output or name != '.git'):
            raise ValueError('Nested Git storage. Preserve the folder.')
    for f in plan.files:
        checkpoint(cancel)
        if backup.checked(source/f.name,False).st_nlink!=1:
            raise ValueError('Shared hard link. Preserve the folder.')
        if output and (Path(f.name).name.casefold().startswith('.env') or
                       Path(f.name).suffix.casefold() in ('.key','.pem','.pfx')):
            raise ValueError('Possible private settings in generated folder. Review manually.')
    if not output and not any(f.name=='.git' for f in plan.files):
        raise ValueError('Missing linked worktree marker.')
    return Plan(root,group,row,output,plan)


def check_backup(plan, index, progress, cancel):
    original = plan.snapshot
    if index.parent != original.vault/'snapshots':
        raise ValueError('Wrong snapshot location.')
    source,dirs,files = backup.read_index(index,cancel)
    if source!=str(original.source) or tuple(dirs)!=original.folders or tuple(files)!=original.files:
        raise ValueError('Snapshot does not cover the reviewed contents.')
    for n,f in enumerate({f.digest:f for f in files}.values()):
        if n%100==0:
            progress(f'Checking stored data · {n+1:,} objects')
        if not backup.available(original.vault,f,cancel):
            raise ValueError('Backup object missing. Cleanup blocked.')


def journal(folder, plan, index):
    data = dict(utc=datetime.now(timezone.utc).isoformat(),action=plan.action,
                source=str(plan.snapshot.source),host=str(plan.group.host),identity=plan.group.identity,
                branch=plan.row.branch,head=plan.row.head,base=plan.group.base,index=str(index),
                token=uuid4().hex)
    raw = json.dumps(data,sort_keys=True).encode()
    record = folder/(sha256(raw).hexdigest()+'.json')
    backup.write_file(record,lambda handle:handle.write(raw))
    if read_receipt(folder.parent,record) != json.loads(raw):
        raise ValueError('Receipt failed verification.')
    return record


def read_receipt(directory, record):
    folder = Path(directory)/RECEIPTS
    backup.directory(folder)
    if record.parent!=folder or backup.checked(record,False).st_size>1024*1024:
        raise ValueError('Select a local worktree receipt.')
    raw = record.read_bytes()
    if record.name!=sha256(raw).hexdigest()+'.json':
        raise ValueError('Receipt hash mismatch.')
    data = json.loads(raw)
    if (not isinstance(data,dict) or data.get('action') not in (RECLAIM,RETIRE)
            or not all(isinstance(data.get(k),str) and data[k] for k in
                       ('source','host','branch','head','index','utc'))
            or not isinstance(data.get('identity'),list)):
        raise ValueError('Invalid receipt.')
    return data


def receipts(directory):
    folder = Path(directory)/RECEIPTS
    if not folder.exists():
        return [],[]
    backup.directory(folder)
    result,errors = [],[]
    for path in folder.glob('*.json'):
        try:
            result.append((path,read_receipt(directory,path)))
        except (ValueError,OSError,TypeError) as exc:
            errors.append(str(exc))
    return sorted(result,key=lambda x:x[1]['utc'],reverse=True),errors


def release(plan, progress):
    """Remove only previously checked Windows file handles. Never sweep a directory."""
    source = plan.source
    for i,f in enumerate(plan.files):
        if i%100==0:
            progress(f'Reclaiming verified files · {i+1:,}/{len(plan.files):,}')
        path = source/f.name
        backup.directory(path.parent)
        info = backup.checked(path,False)
        signature = (info.st_dev,info.st_ino,f.size,f.mtime)
        with quarantine.locked(path,signature,f.digest,delete=True) as dispose:
            if backup.directory(source)!=plan.identities[0]:
                raise ValueError('Dependency directory changed.')
            dispose()
    for name in reversed(plan.folders):
        backup.directory(source/name)
        (source/name).rmdir()
    if backup.directory(source)!=plan.identities[0]:
        raise ValueError('Dependency directory changed.')
    source.rmdir()


def execute(plan, index, directory, phrase, progress=lambda msg:None, cancel=None):
    if not phrase or phrase != plan.phrase:
        raise ValueError('Confirmation did not match.')
    if plan.output and os.name != 'nt':
        raise ValueError('Dependency release requires native Windows file handles.')
    directory = Path(directory)
    backup.directory(directory)
    if plan.snapshot.source==directory or plan.snapshot.source in directory.parents:
        raise ValueError('Save receipts outside the target.')
    folder = backup.folder_at(directory,RECEIPTS)
    with backup.writer(folder), backup.writer(plan.snapshot.vault):
        check_backup(plan,index,progress,cancel)
        checked = preview(plan.root,plan.group,plan.row,plan.snapshot.destination,
                          progress,cancel,output=plan.output)
        if (checked.snapshot.identities!=plan.snapshot.identities or
                checked.snapshot.files!=plan.snapshot.files or checked.snapshot.folders!=plan.snapshot.folders
                or checked.snapshot.new):
            raise ValueError('Project or backup changed. Nothing removed.')
        if os.name=='nt':
            # Extra file streams must block the action before any removals.
            for f in plan.snapshot.files:
                checkpoint(cancel)
                path = plan.snapshot.source/f.name
                info = backup.checked(path,False)
                with quarantine.locked(path,(info.st_dev,info.st_ino,f.size,f.mtime),f.digest,delete=True):
                    pass
        record = journal(folder,plan,index)
        checkpoint(cancel)
        if backup.directory(plan.snapshot.source)!=plan.snapshot.identities[0]:
            raise ValueError('Target changed. Cleanup canceled.')
        try:
            if plan.output:
                release(plan.snapshot,progress)
            else:
                path = plan.row.path
                if (review.run(path,'status','--porcelain=v1','--ignored','--untracked-files=all','-z')
                        or review.run(path,'rev-parse','HEAD')!=plan.row.head
                        or review.run(path,'symbolic-ref','HEAD')!='refs/heads/'+plan.row.branch):
                    raise ValueError('Checkout changed after verification.')
                review.run(plan.group.host,'worktree','remove','--',str(path))
        except (OSError,ValueError) as exc:
            raise ValueError(f'Cleanup interrupted. Check original files and recover from {index}. '
                             f'Receipt {record}. {exc}') from exc
    return record


def recreate(directory, record, progress=lambda msg:None, cancel=None):
    """Ask Git to recreate a clean branch checkout without replaying the old .git pointer."""
    data = read_receipt(directory,record)
    if data['action']!=RETIRE:
        raise ValueError('Use Recover files for generated content.')
    source,host,index = (Path(data[k]) for k in ('source','host','index'))
    if (not source.is_absolute() or '..' in source.parts or os.path.lexists(source)
            or list(backup.directory(review.common(host)))!=data['identity']):
        raise ValueError('Original location occupied or host changed.')
    backup.directory(source.parent)
    branch = data['branch']
    review.run(host,'check-ref-format','refs/heads/'+branch)
    if review.run(host,'rev-parse','--verify','refs/heads/'+branch) != data['head']:
        raise ValueError('Branch tip changed. Recover files separately.')
    original,folders,files = backup.read_index(index,cancel)
    if original != str(source) or '.git' not in {f.name for f in files}:
        raise ValueError('Receipt and backup disagree.')
    if any('.git' in name.casefold().split('/') for name in folders):
        raise ValueError('Unexpected Git administration folder in backup.')
    # Git owns the registration and index. Restore the original bytes independently
    # of checkout filters, autocrlf and any new global Git settings.
    with tempfile.TemporaryDirectory(dir=source.parent,prefix='.worktree-recovery-') as staging:
        copy = backup.restore(index,staging,progress,cancel,omit_git_pointer=True)
        checkpoint(cancel)
        if os.path.lexists(source) or review.run(host,'rev-parse','--verify','refs/heads/'+branch)!=data['head']:
            raise ValueError('Path occupied or branch changed during recovery.')
        review.run(host,'worktree','add','--no-checkout','--',str(source),branch)
        if (review.common(source)!=host/'.git' or review.run(source,'rev-parse','HEAD')!=data['head']
                or review.run(source,'symbolic-ref','HEAD')!='refs/heads/'+branch):
            raise ValueError('Review newly created checkout and receipt before continuing.')
        identity = backup.directory(source)
        review.run(source,'read-tree',data['head'])
        for entry in copy.iterdir():
            if backup.directory(source)!=identity or entry.name.casefold()=='.git':
                raise ValueError('Unexpected destination. Review the new checkout.')
            publish(entry,source/entry.name)
    for f in files:
        if f.name!='.git' and backup.stream(source/f.name,cancel)!=f.digest:
            raise ValueError('Recovered file bytes differ. Inspect the checkout and recover separately.')
    return source
