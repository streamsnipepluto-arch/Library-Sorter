"""Local acceptance evidence. Only generated data enters the optional trial vault."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
import json
import os
import sys
import time

if __name__ == '__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent))

from duplicates import checkpoint
import project_backup as backup
import project_dashboard as dashboard
import project_registry as registry
import pilot_diagnostics as diagnostics


@dataclass(frozen=True)
class Row:
    path: str
    files: int
    git: str
    work: str
    issues: tuple
    hint: str = ""
    kind: str = ""


@dataclass(frozen=True)
class Report:
    rows: tuple
    summary: dict
    scope: tuple = ()

    def public(self):
        # Only controlled labels and counters. No paths, origin URLs or exception text.
        return json.dumps(self.summary,indent=2,sort_keys=True)


def drill(root, scratch, progress, cancel, phase=lambda name:None):
    scratch = Path(os.path.abspath(scratch))
    disk = backup.directory(scratch)
    local = (Path.home() if os.name=='nt' else Path(gettempdir())).resolve()
    host = backup.directory(local)
    for base in (scratch,local):
        if base==root or root in base.parents:
            raise ValueError('Choose trial folders outside the scan root.')
    payload = {'main.py':b'# offline trial\r\n','data/sample.bin':bytes(range(256))*1024,
               'data/empty':b''}
    checkpoint(cancel)
    with TemporaryDirectory(dir=local,prefix='SorterTrial-') as tmp, \
            TemporaryDirectory(dir=scratch,prefix='SorterVault-') as vault:
        folder = Path(tmp)
        src = folder/'source'
        (src/'data').mkdir(parents=True)
        (src/'empty').mkdir()
        for name,data in payload.items():
            (src/name).write_bytes(data)
        phase('preview')
        plan = backup.preview(src,Path(vault),progress,cancel)
        phase('backup')
        index = backup.create(plan,progress,cancel)
        phase('source isolation')
        src.rename(folder/'offline')
        phase('restore')
        result = backup.restore(index,folder,progress,cancel)
        phase('verification')
        actual = {p.relative_to(result).as_posix():p.read_bytes() for p in result.rglob('*') if p.is_file()}
        if actual!=payload or not (result/'empty').is_dir():
            raise ValueError('Restored trial content differs.')
        if backup.directory(scratch)!=disk or backup.directory(local)!=host:
            raise ValueError('Trial folder identity changed.')
        phase('cleanup')
    return 'verified on same volume' if disk[:2]==host[:2] else 'verified across volumes'


def run(root, progress=lambda msg:None, cancel=None, *, git=False, live=False, scratch=None,
        expected=(), previous=None, diagnose=False):
    start = time.monotonic()
    root = Path(os.path.abspath(root))
    identity = backup.directory(root)
    expected = diagnostics.expected_paths(expected)
    scope = (root,identity,git,live,Path(os.path.abspath(scratch)) if scratch is not None else None,expected)
    if previous is not None and previous.scope!=scope:
        raise ValueError('Project root or pilot settings changed. Start a new pilot.')
    if not root.name:
        raise ValueError('Select a project folder below the drive root.')
    view = dashboard.build(root,dashboard.Options(intelligence=True,git=git,live=live),progress,cancel)
    analyzed = time.monotonic()
    progress('Comparing with a second discovery pass')
    records,status = registry.collect(root,progress,cancel)
    collected = time.monotonic()
    rows = []
    for e in view.entries:
        checkpoint(cancel)
        project = e.project
        if project is None:
            continue
        rel = str(project.path.relative_to(root))
        record = records.pop(rel,None)
        issues = []
        if not record or (record[0],record[1],record[2])!=(project.kind,json.dumps(project.languages),project.files):
            issues.append('Inventory mismatch')
        if not project.files:
            issues.append('No recognized source')
        if not e.profile or e.profile.warnings or e.activity in ('Incomplete','Future date'):
            issues.append('Check scan')
        f = e.finding
        state = f.state if f else 'Unchecked'
        work = f.work if f else 'Unchecked'
        if project.kind=='Component':
            # A nested component belongs to a parent. Surface this without claiming Git coverage.
            state = 'Nested component'
        elif project.kind!='Git marker':
            issues.append('No independent Git marker')
        elif git:
            if state!='Same tip':
                issues.append('Check Git refs')
            if work!='No changes seen':
                issues.append('Check working tree')
        hint = diagnostics.source_hint(project.path,cancel) if not project.files else ''
        rows.append(Row(rel,project.files,state,work,tuple(issues),hint,project.kind))
    observed = {Path(r.path) for r in rows}
    wanted = {Path(p) for p in expected}
    tracked = {Path(r.path) for r in previous.rows} if previous else set()
    second = {Path(path) for path in records}
    for path in sorted((wanted|tracked|second)-observed):
        checkpoint(cancel)
        missing = []
        if path in wanted:
            missing.append('Missing expected project')
        elif path in tracked:
            missing.append('Missing on rescan')
        if path in second:
            missing.append('Second pass only')
        rows.append(Row(str(path),0,'Unchecked','Unchecked',tuple(missing),kind='Missing'))
    gaps = dict(view.inventory.skipped)
    reasons = Counter(reason for row in rows for reason in row.issues)
    if not observed:
        reasons['No candidates'] += 1
    if view.warning:
        reasons['GitHub unavailable'] += 1
    if view.inventory.truncated or status!='Complete' or set(gaps)-{'Excluded','Unity output'}:
        reasons['Incomplete inventory'] += 1
    checkpoint(cancel)
    reviewed = time.monotonic()
    trial_phase = 'setup'
    def mark(name):
        nonlocal trial_phase
        trial_phase = name
    try:
        trial = 'not run' if scratch is None else drill(root,scratch,progress,cancel,mark)
    except (ValueError,OSError):
        if not diagnose:
            raise
        trial = 'failed'
        reasons['Trial failed'] += 1
    if backup.directory(root)!=identity:
        raise ValueError('Project root changed during the pilot.')
    finished = time.monotonic()
    timings = dict(analysis=round(analyzed-start,4),inventory=round(collected-analyzed,4),
                   diagnostics=round(reviewed-collected,4),restore=round(finished-reviewed,4))
    complete = not any(k in reasons for k in ('Incomplete inventory','GitHub unavailable','Second pass only'))
    changes = diagnostics.compare(previous.rows,rows,complete) if previous else {}
    if previous and (previous.summary['trial']=='verified across volumes' or 'Volume changed' in previous.summary['review']) and trial!='verified across volumes':
        reasons['Volume changed'] += 1
    checkpoint(cancel)
    return Report(tuple(rows),dict(schema=2,utc=datetime.now(timezone.utc).isoformat(timespec='seconds'),
        candidates=len(observed),source_files=sum(row.files for row in rows),
        git_source=view.source,remote_only=sum(e.project is None for e in view.entries),
        git_states=dict(Counter(row.git for row in rows if row.kind!="Missing")),skipped=gaps,
        inventory='review' if reasons else 'consistent',review=dict(reasons),
        source_hints=dict(Counter(r.hint for r in rows if r.hint)),stage_seconds=timings,
        changes=changes,trial=trial,trial_failure=trial_phase if trial=="failed" else None,
        physical_acceptance='pending',seconds=round(finished-start,3)),scope)


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--git',action='store_true',help='Run Git checks on trusted checkouts only')
    parser.add_argument('--live',action='store_true',help='With --git, query owned repositories via gh')
    parser.add_argument('--trial',type=Path,help='Existing scratch folder for a generated backup and restore')
    parser.add_argument('--expect',action='append',default=[],help='Expected relative project folder (repeatable)')
    args = parser.parse_args()
    try:
        report = run(args.root,git=args.git,live=args.live,scratch=args.trial,expected=args.expect,diagnose=True)
    except (OSError,ValueError):
        print('Pilot failed. Check local folders, permissions and selected options.',file=sys.stderr)
        return 1
    print(report.public())
    if report.summary['trial']=='failed':
        return 1
    return 2 if report.summary['review'] else 0


if __name__=='__main__':
    sys.exit(main())
