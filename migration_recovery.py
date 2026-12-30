"""Reconstruct interrupted repairs from verified disk states. No implicit resume."""
from dataclasses import dataclass, replace
from pathlib import Path

from duplicates import checkpoint
import migration_execution as repair
import migration_journal as journal
import project_backup as backup


@dataclass(frozen=True)
class Row:
    change: repair.Change
    state: str


@dataclass(frozen=True)
class Review:
    report: repair.validation.Report
    path: Path
    digest: str
    identity: tuple
    undo: bool
    rows: tuple

    @property
    def blocked(self):
        return any(row.state=='Conflict' for row in self.rows)


def check_journal(report,path):
    if (path.parent.parent!=report.root.parent or path.parent==report.root
            or not path.parent.name.startswith(journal.PREFIX)):
        raise ValueError('Choose a pending sibling repair journal.')
    digest,data = journal.read(path)
    if (data.get('version')!=1 or type(data.get('undo')) is not bool
            or data.get('identity')!=list(repair.location(report.root))
            or data['root']!=report.root.name or data.get('package')!=report.digest
            or not isinstance(data.get('changes'),list)
            or not 1<=len(data['changes'])<=repair.LIMIT):
        raise ValueError('Journal does not match this folder and ZIP. Preserve the history for review.')
    identity = tuple(backup.directory(folder) for folder in
                     (path.parent,*(path.parent/k for k in ('before','held','incoming'))))
    if any(key[1]!=data['identity'][1] for key in identity):
        raise ValueError('Recovery history crosses volumes.')
    return digest,data,(tuple(data['identity']),*identity)


def state(root,history,item,cancel):
    old,new = item.before,item.after
    try:
        repair.expect(history/'before',item.name,old,cancel)
        actual = tuple(repair.version(folder,item.name,cancel)
                       for folder in (root,history/'held',history/'incoming'))
    except (OSError,ValueError):
        return 'Conflict'
    if actual==(old,None,new):
        return 'Waiting'
    if actual==(new,old,None):
        return 'Applied'
    if old and new and actual==(None,old,new):
        return 'In transit'
    return 'Conflict'


def review(report,progress=lambda msg:None,cancel=None):
    checkpoint(cancel)
    paths = journal.discover(report.root,cancel)
    if len(paths)!=1 or paths!=report.interrupted:
        raise ValueError('Recovery list changed or multiple journals found. Revalidate and review manually.')
    path = paths[0]
    digest,data,identity = check_journal(report,path)
    files = repair.package_files(report,progress,cancel)
    rows = []
    seen = set()
    for i,entry in enumerate(data['changes'],1):
        checkpoint(cancel)
        progress(f'Checking interrupted files · {i:,} of {len(data["changes"]):,}')
        try:
            item = repair.Change(entry['name'],repair.saved_version(entry['before']),
                                 repair.saved_version(entry['after']))
        except (KeyError,TypeError) as exc:
            raise ValueError('Malformed recovery entry.') from exc
        repair.importer.validate_name(item.name)
        package,local = (item.before,item.after) if data['undo'] else (item.after,item.before)
        if (not package or files.get(item.name)!=(package.digest,package.size)
                or item.name in seen or package.mode!=(local.mode if local else 0o600)
                or (local and local.digest==package.digest)):
            raise ValueError('Unexpected file, mode or duplicate in recovery journal.')
        seen.add(item.name)
        rows.append(Row(item,state(report.root,path.parent,item,cancel)))
    return Review(report,path,digest,identity,data['undo'],tuple(rows))


def recover(plan,direction,progress=lambda msg:None,cancel=None):
    """Move only between recognized states. Each individual rename is restartable."""
    if direction not in ('finish','reverse') or plan.blocked:
        raise ValueError('Choose a verified recovery direction without conflicts.')
    report = plan.report
    root = report.root
    history = plan.path.parent
    finish = direction=='finish'
    target = 'Applied' if finish else 'Waiting'

    def guard():
        checkpoint(cancel)
        if repair.location(root)!=plan.identity[0] or backup.directory(history)!=plan.identity[1]:
            raise ValueError('Project or recovery location changed.')

    def verify(item,wanted):
        guard()
        if state(root,history,item,cancel)!=wanted:
            raise ValueError(f'File changed. Revalidate before recovery: {item.name}')

    with journal.writer(root):
        if review(report,progress,cancel)!=plan:
            raise ValueError('Recovery evidence changed. Revalidate before continuing.')
        order = plan.rows if finish else reversed(plan.rows)
        for i,row in enumerate(order,1):
            progress(f'Recovering files · {i:,} of {len(plan.rows):,}')
            item = row.change
            verify(item,row.state)
            if row.state==target:
                continue
            outgoing,incoming = (item.before,item.after) if finish else (item.after,item.before)
            stash,source = (('held','incoming') if finish else ('incoming','held'))
            if outgoing and row.state!='In transit':
                repair.parent_path(history/stash,item.name,[])
                verify(item,row.state)
                repair.move(root,history/stash,item.name)
                verify(item,'In transit' if incoming else target)
            if incoming:
                repair.parent_path(root,item.name,[])
                verify(item,'In transit' if outgoing else row.state)
                repair.move(history/source,root,item.name)
                verify(item,target)
        result = repair.validation.validate(report.archive,root,progress,cancel,fingerprint=report.digest)
        for row in plan.rows:
            verify(row.change,target)
        digest,_,identity = check_journal(report,plan.path)
        if digest!=plan.digest or identity!=plan.identity or result.interrupted!=(plan.path,):
            raise ValueError('Recovery history changed. Preserve all files for review.')
        receipt = history/(('completed-' if finish else 'reverted-')+digest+'.json')
        checkpoint(cancel)
        repair.importer.publish(plan.path,receipt)
        return repair.Result(replace(result,interrupted=()),receipt,len(plan.rows),plan.undo==finish)
