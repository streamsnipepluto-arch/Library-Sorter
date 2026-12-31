"""Guided migrations. Closing a case is a local sign-off, never a source deletion."""
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
from pathlib import Path
import zipfile
import zlib

import backup_dashboard
import development_discovery
from duplicates import checkpoint
import migration_health
import migration_history as history
import migration_import as importer
import migration_package as package
import project_backup as backup


@dataclass(frozen=True)
class Case:
    key: int
    source: Path
    identity: tuple
    kind: str
    snapshot: Path | None
    archive: Path | None
    digest: str | None
    copy: int | None
    closed: str | None
    revision: int


@dataclass(frozen=True)
class Stage:
    title: str
    state: str
    detail: str


@dataclass(frozen=True)
class Review:
    case: Case
    stages: tuple
    report: history.validation.Report | None = None
    omitted: tuple = ()

    @property
    def ready(self):
        return all(row.state=='Verified' for row in self.stages[:-1])

    @property
    def next_step(self):
        return next((i for i,s in enumerate(self.stages) if s.state not in ('Verified','Reported')),len(self.stages)-1)


def cases(directory):
    with history.database(directory) as db:
        return tuple(Case(key,Path(src),tuple(json.loads(identity)),kind,
                          Path(index) if index else None,Path(archive) if archive else None,
                          digest,copy,closed,revision)
                     for key,src,identity,kind,index,archive,digest,copy,closed,revision in
                     db.execute('SELECT * FROM migration_lifecycle ORDER BY id DESC'))


def start(directory,source,progress=lambda msg:None,cancel=None):
    source = Path(source)
    identity = backup.directory(source)
    if (not source.name or directory.resolve().is_relative_to(source)
            or any(p.casefold()==backup.VAULT.casefold() for p in source.parts)):
        raise ValueError('Choose a single project outside the vault and application reports.')
    inventory = development_discovery.discover(source,progress,cancel)
    project = next((p for p in inventory.projects if p.path==source),None)
    if not project or inventory.truncated or backup.directory(source)!=identity:
        raise ValueError('Select a stable project root with source files or a project marker.')
    checkpoint(cancel)
    with history.database(directory) as db:
        return db.execute('INSERT INTO migration_lifecycle(source,identity,kind) VALUES(?,?,?)',
                          (str(source),json.dumps(identity),project.kind)).lastrowid


def forget(directory,case):
    with history.database(directory) as db:
        if not db.execute('DELETE FROM migration_lifecycle WHERE id=? AND revision=?',
                          (case.key,case.revision)).rowcount:
            raise ValueError('Case changed. Refresh the lifecycle.')


def save(directory,case):
    with history.database(directory) as db:
        changed = db.execute("""UPDATE migration_lifecycle SET snapshot=?,archive=?,digest=?,copy=?,
            closed=?,revision=revision+1 WHERE id=? AND revision=?""",
            (str(case.snapshot) if case.snapshot else None,str(case.archive) if case.archive else None,
             case.digest,case.copy,case.closed,case.key,case.revision))
        if not changed.rowcount:
            raise ValueError('Case changed. Refresh the lifecycle.')
    return replace(case,revision=case.revision+1)


def protected(case,progress,cancel):
    if backup.directory(case.source)!=case.identity:
        raise ValueError('Source folder identity changed.')
    source,folders,files = backup.read_index(case.snapshot,cancel)
    vault = case.snapshot.parent.parent
    backup.roots(case.source,vault.parent)
    if Path(source)!=case.source or backup.scan(case.source,progress,cancel)!=(tuple(folders),tuple(files)):
        raise ValueError('Source and snapshot differ. Create a fresh snapshot.')
    verified = set()
    for item in files:
        checkpoint(cancel)
        if item.digest not in verified and not backup.available(vault,item,cancel):
            raise ValueError('Snapshot content unavailable. Verify the backup vault.')
        verified.add(item.digest)
    if backup.directory(case.source)!=case.identity:
        raise ValueError('Source changed during verification.')
    return {f.name:(f.size,f.digest) for f in files}


def protect(directory,case,index,progress=lambda msg:None,cancel=None):
    updated = replace(case,snapshot=Path(index),archive=None,digest=None,copy=None,closed=None)
    protected(updated,progress,cancel)
    return save(directory,updated)


def package_preview(case,progress,cancel):
    files = protected(case,progress,cancel)
    item = backup_dashboard.Snapshot(case.snapshot,str(case.source),None,len(files),
                                     sum(v[0] for v in files.values()),'Verified')
    report = package.portability.snapshot(item,progress,cancel)
    return package.preview(report,progress,cancel)


def compare_package(case,files,progress,cancel):
    if case.archive.is_relative_to(case.source) or case.archive.is_relative_to(case.snapshot.parent.parent):
        raise ValueError('Choose a package outside the source and vault.')
    digest,_,contents = importer.process(case.archive,progress,cancel)
    if case.digest and case.digest!=digest:
        raise ValueError('Package fingerprint changed.')
    if not contents or any(files.get(name)!=(size,checksum) for name,size,checksum in contents):
        raise ValueError('Packaged files differ from the protected source.')
    return digest,tuple(sorted(set(files)-{name for name,_,_ in contents}))


def attach(directory,case,archive,progress=lambda msg:None,cancel=None,*,copy=None):
    updated = replace(case,archive=Path(archive),digest=None,copy=copy,closed=None)
    digest,_ = compare_package(updated,protected(updated,progress,cancel),progress,cancel)
    updated = replace(updated,digest=digest)
    if copy is not None:
        destination(directory,updated,progress,cancel)
    return save(directory,updated)


def destination(directory,case,progress,cancel):
    entries = history.dashboard(directory,progress,cancel,only=case.copy)
    if not entries or entries[0].archive!=case.archive or entries[0].digest!=case.digest:
        raise ValueError('Select the tracked copy for this exact ZIP.')
    entry = entries[0]
    backup.roots(case.source,entry.root)
    if case.archive.is_relative_to(entry.root) or case.snapshot.is_relative_to(entry.root):
        raise ValueError('Keep the ZIP and vault outside the destination.')
    return entry


def review(directory,case,progress=lambda msg:None,cancel=None):
    checkpoint(cancel)
    steps = [Stage(title,'Waiting',hint) for title,hint in (
        ('Discovery','Check the selected source identity.'),
        ('Protection','Create a verified snapshot or choose an existing snapshot index.'),
        ('Package','Build a reviewed ZIP from the snapshot or link a tracked copy.'),
        ('Migration','Import the ZIP and track its validation report, then link the tracked copy.'),
        ('Validation','Check packaged paths and hashes against the restored folder.'),
        ('Recovery','Resolve pending operations and check repair evidence.'),
        ('Repair','Resolve file differences, incomplete checks and portability blockers.'),
        ('Retirement','Confirm external settings, omissions, restore testing, build and launch. No files are deleted.'))]
    report = None
    omitted = ()
    def result():
        return Review(case,tuple(steps),report,omitted)
    def done(i,text):
        steps[i] = Stage(steps[i].title,'Verified',text)
    def hold(i,text):
        steps[i] = Stage(steps[i].title,'Review',text)

    try:
        i = 0
        if backup.directory(case.source)!=case.identity:
            raise ValueError('Source replaced. Start a new lifecycle for the replacement.')
        done(i,f'{case.kind} · {case.source}')
        if not case.snapshot:
            return result()
        i = 1
        files = protected(case,progress,cancel)
        done(i,f'{len(files):,} files match the verified source snapshot.\n{case.snapshot}')
        if not case.archive:
            return result()
        i = 2
        _,omitted = compare_package(case,files,progress,cancel)
        done(i,f'{case.archive}\n{len(omitted):,} source files omitted. Review before retirement.')
        if not case.copy:
            from migration_handoff import active
            request,receipt = active(directory,case)
            if receipt and case.closed:
                for j in range(3,7):
                    steps[j] = Stage(steps[j].title,'Reported',
                        f'Destination reported {request["files"]:,} matching files and no unresolved findings '
                        f'at {receipt["checked"]}. This is historical evidence. The remote folder is offline.')
                done(7,f'Cross-device sign-off recorded {case.closed}. Source retained.')
            elif request:
                steps[3] = Stage('Migration','Waiting',f'Awaiting completion receipt for {request["transfer"]}. '
                                 'Return the destination JSON to this machine.')
            return result()
        i = 3
        entry = destination(directory,case,progress,cancel)
        if entry.status not in ('Available','Recovery review'):
            raise ValueError(entry.status+'. Reconnect the tracked destination.')
        done(i,str(entry.root))
        i = 4
        report = history.validate(entry,progress,cancel)
        done(i,f'{report.matched:,} of {report.expected:,} files match. {report.pending:,} dependency checks require manual review.')
        i = 5
        if report.interrupted or entry.pending:
            hold(i,'Pending work. Open validation to review interrupted recovery.')
        elif entry.warnings or list(migration_health.evidence(entry,cancel)):
            hold(i,'Review stale or damaged evidence in the migration dashboard.')
        else:
            done(i,'No pending work or damaged recovery evidence detected.')
        i = 6
        if report.issues or report.matched!=report.expected or report.declarations.blockers or report.declarations.gaps:
            hold(i,f'{len(report.issues):,} file findings. Review additions, differences and environment blockers in validation.')
        else:
            done(i,'No file repairs or portability holds outstanding.')
        if case.closed and all(s.state=='Verified' for s in steps[:-1]):
            done(7,'Retirement review recorded '+case.closed+'. Source retained.')
    except (OSError,ValueError,zipfile.BadZipFile,zlib.error) as exc:
        hold(i,str(exc))
    return result()


def close(directory,plan,progress=lambda msg:None,cancel=None,*,approved=False):
    if approved is not True or not plan.ready or plan.case.closed or not plan.report:
        raise ValueError('Complete all checks and confirm the manual tests first.')
    current = review(directory,plan.case,progress,cancel)
    if (not current.ready or current.omitted!=plan.omitted or current.stages!=plan.stages or
            replace(current.report,checked=plan.report.checked)!=plan.report):
        raise ValueError('Migration changed. Review the lifecycle again.')
    checkpoint(cancel)
    return save(directory,replace(plan.case,closed=datetime.now(timezone.utc).isoformat(timespec='seconds')))


def tracked(directory):
    with history.database(directory) as db:
        return tuple(db.execute('SELECT id,root,archive FROM copies ORDER BY id DESC'))


def imported(directory,case,plan,path,progress,cancel):
    if plan.digest!=case.digest or plan.archive!=case.archive:
        raise ValueError('Import does not match this lifecycle.')
    backup.roots(case.source,path)
    report = history.validation.validate(case.archive,path,progress,cancel,plan=plan,fingerprint=case.digest)
    checkpoint(cancel)
    history.record(directory,report,'Imported',track=True)
    with history.database(directory) as db:
        key = db.execute('SELECT id FROM copies WHERE root=? AND identity=? AND digest=?',
                         (str(path),json.dumps(report.identity),case.digest)).fetchone()
    if not key:
        raise ValueError('Copy imported. Revalidate to track the destination.')
    return save(directory,replace(case,copy=key[0],closed=None))
