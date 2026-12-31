"""Opt-in, checksum-pinned migration file repairs and guarded reversal."""
from dataclasses import dataclass, asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile

from duplicates import checkpoint
import migration_import as importer
import migration_validation as validation
import project_backup as backup

import migration_journal as journal

PREFIX = journal.PREFIX
LIMIT = 5000


@dataclass(frozen=True)
class Version:
    digest: str
    size: int
    mode: int


@dataclass(frozen=True)
class Change:
    name: str
    before: Version | None
    after: Version | None

    @property
    def action(self):
        if not self.before:
            return 'Restore missing'
        return 'Replace changed' if self.after else 'Withdraw restored'


@dataclass(frozen=True)
class Preview:
    report: validation.Report
    identity: tuple
    changes: tuple
    undo: Path | None = None


@dataclass(frozen=True)
class Result:
    report: validation.Report
    receipt: Path
    count: int
    reversed: bool


def location(root):
    identity = backup.directory(root)
    if (not root.name or backup.directory(root.parent)[1] != identity[1]
            or any(p.casefold()==backup.VAULT.casefold() for p in root.parts)):
        raise ValueError('Choose a local restored project outside backup storage with a writable parent.')
    return identity


def parent_path(root, name, create=None):
    """Reject links, mount crossings and ambiguous spellings, including missing parents."""
    importer.validate_name(name)
    parent = root
    device = backup.directory(root)[1]
    parts = name.split('/')
    for index,part in enumerate(parts):
        path = parent/part
        try:
            info = path.lstat()
        except FileNotFoundError:
            if importer.conflict(path,None):
                raise ValueError('Conflicting path spelling. Review the project again.')
            if create is None or index == len(parts)-1:
                return False
            path.mkdir(mode=0o700)
            create.append(path)
        else:
            if index == len(parts)-1:
                return True
        if backup.checked(path).st_dev != device or os.path.ismount(path):
            raise ValueError('Nested volume detected.')
        parent = path
    return False


def version(root, name, cancel=None):
    if not parent_path(root,name):
        return None
    path = root/name
    info = backup.checked(path,False)
    if info.st_nlink != 1 or info.st_dev != root.lstat().st_dev:
        raise ValueError('Linked files cannot be repaired.')
    digest = backup.stream(path,cancel)
    mode = stat.S_IMODE(info.st_mode) & 0o777
    if os.name == 'nt':
        mode = 0o600 if mode & 0o200 else 0o400
    return Version(digest,info.st_size,mode)


def expect(root, name, wanted, cancel=None):
    if version(root,name,cancel) != wanted:
        raise ValueError(f'File changed since review. Revalidate before continuing: {name}')


def package_files(report, progress, cancel, stage=None, selected=None):
    digest, _, files = importer.process(report.archive,progress,cancel,stage,selected=selected)
    if digest != report.digest:
        raise ValueError('Package changed. Validate the original ZIP again.')
    return {name:(checksum,size) for name,size,checksum in files}


def preview(report, progress=lambda msg:None, cancel=None):
    checkpoint(cancel)
    identity = location(report.root)
    if report.declarations.blockers or any(f.state not in ('Extra','Changed','Missing') for f in report.issues):
        raise ValueError('Resolve structural conflicts, inaccessible paths and portability blockers first.')
    files = package_files(report,progress,cancel)
    changes = []
    for f in report.issues:
        checkpoint(cancel)
        if f.state == 'Extra':
            continue
        if f.name not in files:
            raise ValueError('No verified package entry for this finding.')
        before = version(report.root,f.name,cancel)
        digest,size = files[f.name]
        if (before is None) != (f.state == 'Missing') or (before and before.digest == digest):
            raise ValueError('Findings changed. Validate the project again.')
        changes.append(Change(f.name,before,Version(digest,size,before.mode if before else 0o600)))
    if not changes:
        raise ValueError('No missing or changed files to repair.')
    return Preview(report,identity,tuple(changes))


def saved_version(row):
    if row is None:
        return None
    value = Version(**row)
    if (not isinstance(value.digest,str) or len(value.digest)!=64 or
            any(c not in '0123456789abcdef' for c in value.digest)
            or type(value.size) is not int or not 0 <= value.size <= importer.MAX_TOTAL
            or type(value.mode) is not int or not 0 <= value.mode <= 0o777):
        raise ValueError('Invalid receipt version.')
    return value


def rollback_preview(report, receipt, progress=lambda msg:None, cancel=None):
    checkpoint(cancel)
    identity = location(report.root)
    path = Path(receipt)
    history = path.parent
    if history.parent != report.root.parent or history==report.root or not history.name.startswith(PREFIX):
        raise ValueError('Choose a repair receipt beside this project.')
    backup.directory(history)
    if backup.checked(path,False).st_size > backup.MAX_MANIFEST:
        raise ValueError('Oversized repair receipt.')
    with path.open('rb') as stream:
        raw = stream.read(backup.MAX_MANIFEST+1)
    if path.name != 'completed-'+sha256(raw).hexdigest()+'.json':
        raise ValueError('Select an intact completed repair receipt.')
    files = package_files(report,progress,cancel)
    changes = []
    seen = set()
    try:
        data = json.loads(raw)
        if (data['version']!=1 or data['undo'] or tuple(data['identity']) != identity or
                data['package'] != report.digest or data['root'] != report.root.name or
                not 1 <= len(data['changes']) <= LIMIT):
            raise ValueError('Receipt does not match this project and package.')
        for row in data['changes']:
            checkpoint(cancel)
            name = row['name']
            old,new = saved_version(row['before']),saved_version(row['after'])
            if not new or files.get(name) != (new.digest,new.size) or name in seen:
                raise ValueError('Receipt file does not match this package.')
            seen.add(name)
            current = version(report.root,name,cancel)
            if current == old:
                continue
            if current != new:
                raise ValueError(f'Newer edits detected. Preserve them before rollback: {name}')
            if old:
                expect(history/'before',name,old,cancel)
            changes.append(Change(name,new,old))
    except (KeyError,TypeError,RecursionError) as exc:
        raise ValueError('Malformed repair receipt.') from exc
    if not changes:
        raise ValueError('These files are already in their pre-repair state.')
    return Preview(report,identity,tuple(changes),history)


def copy_checked(source, dest, name, expected, cancel):
    expect(source,name,expected,cancel)
    path = dest/name
    path.parent.mkdir(parents=True,exist_ok=True)
    backup.directory(path.parent)
    digest = backup.write_file(path,lambda out:backup.stream(source/name,cancel,out))
    if digest != expected.digest:
        raise ValueError('Input changed while saving repair data.')
    path.chmod(expected.mode)
    expect(dest,name,expected,cancel)


def move(source, dest, name):
    backup.directory((source/name).parent)
    backup.directory((dest/name).parent)
    importer.publish(source/name,dest/name)


def reverse(root, history, applied, created, identity):
    """Undo only our own changes. Preserve conflicting edits and all backups."""
    conflicts = []
    for item,held,published in reversed(applied):
        try:
            if location(root) != identity:
                raise ValueError
            if published:
                expect(root,item.name,item.after)
                move(root,history/'incoming',item.name)
            if held:
                move(history/'held',root,item.name)
            expect(root,item.name,item.before)
        except (OSError,ValueError):
            conflicts.append(item.name)
    for folder in reversed(created):
        try:
            if location(root)==identity:
                backup.directory(folder)
                folder.rmdir()
        except (OSError,ValueError):
            pass
    if conflicts:
        raise ValueError(f'Rollback needs manual review. Preserved edits and backups in {history}')


def execute(plan, selected, progress=lambda msg:None, cancel=None):
    checkpoint(cancel)
    with journal.writer(plan.report.root):
        if journal.discover(plan.report.root,cancel):
            raise ValueError('Review pending recovery before starting another operation.')
        return _execute(plan,selected,progress,cancel)


def _execute(plan, selected, progress, cancel):
    selected = frozenset(selected)
    items = [item for item in plan.changes if item.name in selected]
    if not 1 <= len(items) <= LIMIT or len(items)!=len(selected):
        raise ValueError('Choose 1–5,000 reviewed files.')
    report = plan.report
    root = report.root
    if location(root) != plan.identity:
        raise ValueError('Restored project location changed.')
    needed = sum(v.size for item in items for v in (item.before,item.after) if v)
    if shutil.disk_usage(root.parent).free < needed:
        raise ValueError('Insufficient free space for backup and staged files.')
    for item in items:
        expect(root,item.name,item.before,cancel)
    history = Path(tempfile.mkdtemp(prefix=PREFIX,dir=root.parent))
    for folder in ('before','held','incoming'):
        (history/folder).mkdir(mode=0o700)
    stage = history/'incoming'
    applied, created = [], []
    try:
        files = package_files(report,progress,cancel,None if plan.undo else stage,selected)
        for i,item in enumerate(items):
            checkpoint(cancel)
            progress(f'Preparing verified backups · {i+1:,} of {len(items):,}')
            original = item.before if plan.undo else item.after
            if files.get(item.name) != (original.digest,original.size):
                raise ValueError('Unrecognized repair source.')
            if item.before:
                copy_checked(root,history/'before',item.name,item.before,cancel)
                (history/'held'/item.name).parent.mkdir(parents=True,exist_ok=True)
            if item.after:
                if plan.undo:
                    copy_checked(plan.undo/'before',stage,item.name,item.after,cancel)
                else:
                    (stage/item.name).chmod(item.after.mode)
                    expect(stage,item.name,item.after,cancel)
        data = dict(version=1,identity=plan.identity,root=root.name,package=report.digest,
                    undo=bool(plan.undo),changes=[asdict(item) for item in items])
        raw = json.dumps(data,ensure_ascii=False).encode()
        if len(raw)>backup.MAX_MANIFEST:
            raise ValueError('Repair receipt too large. Choose fewer files.')
        pending = history/('pending-'+sha256(raw).hexdigest()+'.json')
        draft = history/'journal.tmp'
        backup.write_file(draft,lambda stream:stream.write(raw))
        importer.publish(draft,pending)
        for i,item in enumerate(items):
            progress(f'Applying approved files · {i+1:,} of {len(items):,}')
            checkpoint(cancel)
            if location(root)!=plan.identity:
                raise ValueError('Project location changed.')
            expect(root,item.name,item.before,cancel)
            parent_path(root,item.name,created)
            state = [item,False,False]
            applied.append(state)
            if item.before:
                move(root,history/'held',item.name)
                state[1] = True
                expect(history/'held',item.name,item.before,cancel)
            if item.after:
                move(stage,root,item.name)
                state[2] = True
            expect(root,item.name,item.after,cancel)
        progress('Revalidating published project')
        result = validation.validate(report.archive,root,progress,cancel,fingerprint=report.digest)
        for item in items:
            expect(root,item.name,item.after,cancel)
            if item.before:
                expect(history/'held',item.name,item.before,cancel)
                expect(history/'before',item.name,item.before,cancel)
        checkpoint(cancel)
        if location(root)!=plan.identity:
            raise ValueError('Project location changed during verification.')
        if backup.stream(pending,cancel) != sha256(raw).hexdigest():
            raise ValueError('Repair receipt failed verification.')
        receipt = history/('completed-'+sha256(raw).hexdigest()+'.json')
        importer.publish(pending,receipt)
        remaining = tuple(p for p in result.interrupted if p!=pending)
        return Result(replace(result,interrupted=remaining),receipt,len(items),bool(plan.undo))
    except Exception:
        reverse(root,history,applied,created,plan.identity)
        if applied and backup.stream(pending,None)==sha256(raw).hexdigest():
            importer.publish(pending,history/('reverted-'+sha256(raw).hexdigest()+'.json'))
        if not applied:
            shutil.rmtree(history,ignore_errors=True)
        raise
