"""Session-only evidence for a single vault. Never open a source path from a manifest."""
from dataclasses import dataclass, replace
from pathlib import Path

from duplicates import checkpoint
import migration_environment as environment
import project_backup as backup
import project_portability as portability
import recovery_readiness as recovery


@dataclass(frozen=True)
class Comparison:
    added: tuple
    changed: tuple
    removed: tuple
    directories: int

    @property
    def matches(self):
        return not (self.added or self.changed or self.removed or self.directories)


@dataclass(frozen=True)
class Assessment:
    project: recovery.Project
    setup: portability.Report | None
    locks: tuple = ()
    comparison: Comparison | None = None

    @property
    def checks(self):
        p, s = self.project, self.setup
        return (
            ('Snapshot hashes',30,bool(p.snapshot)),
            ('Latest within 30 days',10,p.coverage=='Latest verified'),
            ('Live file and folder match',25,bool(self.comparison and self.comparison.matches)),
            ('Temporary restore passed',20,p.status=='Passed'),
            ('Versioned runtime detected',10,bool(s and not s.gaps and s.runtime and
                 all(any(c.isdigit() for c in runtime) for runtime in s.runtime))),
            ('Adjacent lockfiles',5,bool(self.locks and all(ok for _,ok in self.locks))),
        )

    @property
    def score(self):
        return sum(weight for _,weight,passed in self.checks if passed)

    @property
    def decision(self):
        p,s = self.project,self.setup
        if not p.snapshot:
            return 'No verified copy','Critical','Locate another vault or create a verified backup before retiring the original.'
        if p.status=='Failed':
            return 'Restore failed','Critical','Preserve the original and rehearse another recovery point.'
        if self.comparison and not self.comparison.matches:
            return 'Source differs','High','Review the differences. Back up current work separately before switching copies.'
        if not s or s.blockers:
            return 'Setup blocked','High','Check missing setup evidence and external repository data.'
        if portability.EXTERNAL in s.review:
            return 'External inputs','High','Preserve linked packages, repositories and workspace inputs separately. Verify access from another PC.'
        if p.coverage!='Latest verified':
            return p.coverage,'High','Check the snapshot date and look for newer changes or damaged copies.'
        if not self.comparison:
            return 'Compare source','Unknown','Choose the original project folder to check for work missing from this snapshot.'
        if p.status!='Passed':
            return p.status,'Moderate','Run a temporary restore and check any metadata differences.'
        if s.gaps or s.review or self.score<100:
            return 'Review setup','Moderate','Confirm tool versions, dependency sources and repository access on a second machine.'
        return 'Files rehearsed','Lower','Test installation, build and launch on a separate machine before switching.'

    def details(self):
        p,s = self.project,self.setup
        lines = [p.source,'',self.decision[2],'','EVIDENCE   /   '+str(self.score)+' of 100']
        lines.extend(f'{weight if passed else 0:2}/{weight}   {name}' for name,weight,passed in self.checks)
        if self.comparison:
            c = self.comparison
            lines.extend(['','LIVE COMPARISON',f'Folder differences  {c.directories}'])
            for label,paths in [('Only in source',c.added),('Changed',c.changed),('Only in backup',c.removed)]:
                lines.append(f'{label}  {len(paths)}')
                lines.extend('  '+path for path in paths[:10])
                if len(paths)>10:
                    lines.append(f'  … and {len(paths)-10} more')
        lines.extend(['','RECOVERY POINT',p.coverage,*p.notes])
        if p.snapshot:
            snap = p.snapshot
            lines.extend([str(snap.created or 'Date unknown'),f'{snap.count:,} files',snap.index.name])
        if p.trial:
            lines.append(p.trial.status+' · '+p.trial.message)
        if s:
            lines.extend(['','REBUILD EVIDENCE',', '.join(s.runtime) or 'Runtime unknown',
                          f'{len(s.dependencies)} dependency declarations detected',
                          ', '.join(s.locks) or 'No recognized lockfile',*s.git,*s.blockers,*s.gaps,*s.review])
            lines.extend('Missing lockfile · '+name for name,ok in self.locks if not ok)
        return '\n'.join(lines)


def lock_checks(files,cancel):
    pairs = {'package.json':environment.NODE,'pyproject.toml':environment.PYTHON,
             'pipfile':('pipfile.lock',),'cargo.toml':('cargo.lock',),
             'requirements.txt':('uv.lock','poetry.lock'),'manifest.json':('packages-lock.json',)}
    names = set()
    for f in files:
        checkpoint(cancel)
        if not portability.ignored(f.name):
            names.add(f.name.casefold())
    checks = []
    for name in sorted(names):
        checkpoint(cancel)
        folder,sep,leaf = name.rpartition('/')
        if leaf=='manifest.json' and folder.split('/')[-1]!='packages':
            continue
        locks = ('packages.lock.json',) if leaf.endswith('.csproj') else pairs.get(leaf)
        if locks:
            checks.append((name,any(folder+sep+lock in names for lock in locks)))
    return tuple(checks)


@dataclass(frozen=True)
class Report:
    review: recovery.Review
    rows: tuple

    def update(self,row,review=None):
        return replace(self,review=review or self.review,
                       rows=tuple(row if r.project.source==row.project.source else r for r in self.rows))


def evaluate(review,progress=lambda msg:None,cancel=None):
    checkpoint(cancel)
    if backup.directory(review.vault)!=review.identity:
        raise ValueError('Vault changed. Refresh the assessment.')
    rows = []
    for p in review.projects:
        checkpoint(cancel)
        row = Assessment(p,None)
        if p.snapshot:
            try:
                setup = portability.snapshot(p.snapshot,progress,cancel)
                _,_,files = backup.read_index(p.snapshot.index,cancel)
                row = Assessment(p,setup,lock_checks(files,cancel))
            except (OSError,ValueError,OverflowError):
                # A vanished or changed index cannot keep its earlier verification credit.
                row = Assessment(replace(p,snapshot=None,trial=None,coverage='Recheck vault'),None)
        rows.append(row)
    if backup.directory(review.vault)!=review.identity:
        raise ValueError('Vault changed. Refresh the assessment.')
    checkpoint(cancel)
    return Report(review,tuple(rows))


def compare(report,row,chosen,progress=lambda msg:None,cancel=None):
    checkpoint(cancel)
    path = Path(chosen)
    snap = row.project.snapshot
    review = report.review
    if not snap or path!=Path(row.project.source) or snap.index.parent!=review.vault/'snapshots':
        raise ValueError('Select the exact original project folder for this snapshot.')
    identity = backup.directory(path)
    if backup.directory(review.vault)!=review.identity:
        raise ValueError('Vault changed. Refresh the assessment.')
    source,folders,files = backup.read_index(snap.index,cancel)
    if source!=row.project.source:
        raise ValueError('Snapshot source changed.')
    live_dirs,live = backup.scan(path,progress,cancel)
    if backup.directory(path)!=identity or backup.directory(review.vault)!=review.identity:
        raise ValueError('Folder changed. Repeat the assessment.')
    expected = {f.name:f.digest for f in files}
    actual = {f.name:f.digest for f in live}
    diff = Comparison(tuple(sorted(actual.keys()-expected.keys())),
                      tuple(sorted(n for n in actual.keys() & expected.keys() if actual[n]!=expected[n])),
                      tuple(sorted(expected.keys()-actual.keys())),len(set(folders)^set(live_dirs)))
    checkpoint(cancel)
    return report.update(replace(row,comparison=diff))
