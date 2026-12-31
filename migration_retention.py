"""Manual cleanup of verified redundant payloads in closed migration histories."""
from dataclasses import dataclass
import os
from pathlib import Path
import time

from backup_retention import stamp
from duplicates import checkpoint
import migration_execution as repair
import migration_history as history
import migration_journal as journal
import project_backup as backup


@dataclass(frozen=True)
class Policy:
    newest: int = 1
    days: int = 30

    def __post_init__(self):
        if (type(self.newest) is not int or not 0<=self.newest<=100000
                or type(self.days) is not int or not 0<=self.days<=36500):
            raise ValueError('Invalid retention limits.')


@dataclass(frozen=True)
class Payload:
    path: Path
    version: repair.Version
    mark: tuple
    retained: Path | None
    retained_mark: tuple


@dataclass(frozen=True)
class Decision:
    receipt: history.Receipt
    reason: str
    duplicate: bool
    mark: tuple
    files: tuple

    @property
    def size(self):
        return sum(f.version.size for f in self.files)


@dataclass(frozen=True)
class Plan:
    entry: history.Entry
    policy: Policy
    observed: float
    archive_mark: tuple
    rows: tuple

    @property
    def reclaim(self):
        return sum(row.size for row in self.rows)


def check_folder(folder,device):
    if backup.directory(folder)[1]!=device or os.path.ismount(folder):
        raise ValueError('Unexpected evidence volume.')


def inspect_receipt(entry,receipt,packages,cancel):
    path = receipt.path
    folder = path.parent
    check_folder(folder,entry.identity[1])
    if folder in entry.archive.parents:
        raise ValueError('Keep the migration ZIP outside evidence folders.')
    if {p.name for p in folder.iterdir()}!={path.name,'held','before','incoming'}:
        raise ValueError('Unexpected evidence layout.')
    for part in ('held','before','incoming'):
        check_folder(folder/part,entry.identity[1])
    digest,data = journal.read(path,closed=True)
    if (data['identity']!=list(entry.identity) or data['package']!=entry.digest
            or data['root']!=entry.root.name or data['version']!=1
            or type(data['undo']) is not bool or len(data['changes'])!=receipt.count):
        raise ValueError('Receipt changed.')
    seen = set()
    files = []
    completed = path.name.startswith('completed-')
    for row in data['changes']:
        checkpoint(cancel)
        name = row['name']
        repair.importer.validate_name(name)
        key = repair.importer.key(name)
        old,new = repair.saved_version(row['before']),repair.saved_version(row['after'])
        package,local = (old,new) if data['undo'] else (new,old)
        if (key in seen or not package or packages.get(name)!=(package.digest,package.size)
                or package.mode!=(local.mode if local else 0o600)
                or (local and local.digest==package.digest)):
            raise ValueError('Invalid receipt entry.')
        seen.add(key)
        before = folder/'before'/name
        repair.expect(folder/'before',name,old,cancel)
        if completed:
            repair.expect(folder/'incoming',name,None,cancel)
            held = repair.version(folder/'held',name,cancel)
            if held is None:
                continue
            if held!=old:
                raise ValueError('Displaced file differs from backup.')
            target = folder/'held'/name
            files.append(Payload(target,held,stamp(target),before,stamp(before)))
        elif not data['undo']:
            repair.expect(folder/'held',name,None,cancel)
            staged = repair.version(folder/'incoming',name,cancel)
            if staged is None:
                continue
            if staged!=package:
                raise ValueError('Staged file differs from package.')
            target = folder/'incoming'/name
            files.append(Payload(target,staged,stamp(target),None,()))
    return digest,tuple(files)


def preview(directory,key,policy=Policy(),progress=lambda msg:None,cancel=None,*,now=None):
    checkpoint(cancel)
    if not isinstance(policy,Policy):
        raise ValueError('Choose valid retention limits.')
    observed = time.time() if now is None else now
    entries = history.dashboard(directory,progress,cancel,only=key)
    if not entries or entries[0].status!='Available' or entries[0].pending or entries[0].warnings:
        raise ValueError('Resolve pending recovery, receipt warnings and unavailable paths before cleanup.')
    entry = entries[0]
    if repair.location(entry.root)!=entry.identity:
        raise ValueError('Tracked project changed.')
    archive_mark = stamp(entry.archive)
    packages = repair.package_files(entry,progress,cancel)
    seen,rows = set(),[]
    ordered = sorted(entry.receipts,key=lambda r:(stamp(r.path)[3],str(r.path)),reverse=True)
    for i,receipt in enumerate(ordered):
        progress(f'Checking recovery evidence · {i+1:,} of {len(ordered):,}')
        checkpoint(cancel)
        mark = stamp(receipt.path)
        age = observed-mark[3]/1e9
        try:
            digest,files = inspect_receipt(entry,receipt,packages,cancel)
        except (KeyError,TypeError,RecursionError) as exc:
            raise ValueError('Malformed evidence. Review manually.') from exc
        if mark!=stamp(receipt.path):
            raise ValueError('Receipt changed during verification.')
        duplicate = (receipt.kind,digest) in seen
        seen.add((receipt.kind,digest))
        if i<policy.newest:
            reason = 'Newest operation'
        elif age<policy.days*86400:
            reason = 'Within age limit'
        elif receipt.kind=='Reversed rollback':
            reason = 'Local versions protected'
        elif not files:
            reason = 'No redundant files'
        else:
            reason = ''
        rows.append(Decision(receipt,reason,duplicate,mark,() if reason else files))
    if stamp(entry.archive)!=archive_mark or journal.discover(entry.root,cancel):
        raise ValueError('Package or recovery state changed. Review again.')
    return Plan(entry,policy,observed,archive_mark,tuple(rows))


def verify(plan,row,item,cancel):
    entry = plan.entry
    folder = row.receipt.path.parent
    if (repair.location(entry.root)!=entry.identity or stamp(entry.archive)!=plan.archive_mark
            or stamp(row.receipt.path)!=row.mark):
        raise ValueError('Evidence changed since review.')
    check_folder(folder,entry.identity[1])
    for path,mark in ((item.retained,item.retained_mark),(item.path,item.mark)):
        if path is None:
            continue
        base = folder/path.relative_to(folder).parts[0]
        check_folder(base,entry.identity[1])
        repair.expect(base,path.relative_to(base).as_posix(),item.version,cancel)
        if stamp(path)!=mark:
            raise ValueError('Evidence file replaced since review.')


def apply(directory,plan,selected,progress=lambda msg:None,cancel=None,*,approved=False):
    selected = frozenset(selected)
    if approved is not True or not selected:
        raise ValueError('Select and confirm evidence cleanup first.')
    checkpoint(cancel)
    root = plan.entry.root
    with journal.writer(root):
        fresh = preview(directory,plan.entry.key,plan.policy,progress,cancel,now=plan.observed)
        if fresh!=plan:
            raise ValueError('Retention preview changed. Review again.')
        rows = [r for r in fresh.rows if r.files and r.receipt.path in selected]
        if len(rows)!=len(selected):
            raise ValueError('Selection includes protected or unreviewed evidence.')
        progress('Rechecking selected evidence')
        for row in rows:
            for item in row.files:
                verify(fresh,row,item,cancel)
        progress('Final checks before permanent cleanup')
        checkpoint(cancel)
        if journal.discover(root,cancel):
            raise ValueError('Recovery pending. Cleanup blocked.')
        removed = released = 0
        try:
            for row in rows:
                for item in row.files:
                    verify(fresh,row,item,None)
                    item.path.unlink()
                    removed += 1
                    released += item.version.size
        except (ValueError,OSError) as exc:
            raise ValueError(f'Cleanup stopped after {removed} files. Refresh and review remaining evidence.') from exc
        return removed,released
