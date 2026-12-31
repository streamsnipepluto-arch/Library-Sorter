"""Assess one project vault and rehearse recovery without opening original workspaces."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
import sqlite3
import tempfile

import backup_dashboard as dashboard
from duplicates import checkpoint
import project_backup as backup
import project_schedule


@dataclass(frozen=True)
class Trial:
    status: str
    message: str
    tested: datetime


@dataclass(frozen=True)
class Project:
    source: str
    coverage: str
    snapshot: dashboard.Snapshot | None
    notes: tuple
    trial: Trial | None = None

    @property
    def name(self):
        return PureWindowsPath(self.source).name or self.source

    @property
    def status(self):
        if not self.snapshot:
            return 'Unavailable'
        return self.trial.status if self.trial else 'Not tested'


@dataclass(frozen=True)
class Review:
    vault: Path
    identity: tuple
    observed: datetime
    projects: tuple
    warnings: tuple


def local_records(directory, cancel):
    """Read saved paths only. Do not refresh offline roots or touch scheduling state."""
    known = defaultdict(list)
    warnings = []
    for name, query in (
        ('project-registry.sqlite3', 'SELECT mount,rel,path,state FROM projects JOIN roots ON roots.id=projects.root'),
        (project_schedule.DB, 'SELECT source,paused FROM schedules'),
    ):
        path = directory/name
        if not path.is_file():
            continue
        try:
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=1)) as db:
                for row in db.execute(query):
                    checkpoint(cancel)
                    if name == project_schedule.DB:
                        source, paused = row
                        known[source].append('Schedule paused' if paused else 'Scheduled')
                    else:
                        mount, rel, project, state = row
                        known[str(Path(mount)/rel/project)].append('Registry · '+state)
        except sqlite3.Error:
            warnings.append(f'Could not read {name}. Project coverage is incomplete.')
    return known, warnings


def assess(directory, vault, progress=lambda msg: None, cancel=None):
    vault = Path(vault)
    identity = backup.directory(vault)
    report = dashboard.scan(vault, progress, cancel, verify=True)
    known, warnings = local_records(Path(directory), cancel)
    grouped = defaultdict(list)
    for s in report.snapshots:
        if s.source:
            grouped[s.source].append(s)
        else:
            warnings.append(f'Unreadable snapshot · {s.index.name} · {s.issue}')
    rows = []
    for source in sorted(set(known) | set(grouped)):
        checkpoint(cancel)
        snapshots = grouped[source]
        notes = list(known.get(source, ())) or ['Vault only']
        candidate = next((s for s in snapshots if s.integrity == 'Verified'), None)
        if not snapshots:
            state = 'No exact match'
            notes.append('Check other vaults, renamed paths and parent backups. No readable index matches this path.')
        elif candidate is None:
            state = 'No verified copy'
            notes.append('Preserve originals. Locate an independent backup before cleanup.')
        elif candidate != snapshots[0]:
            state = 'Older fallback'
            notes.append('The newest dated copy failed. Later edits may be missing from this recovery point.')
        elif any(not s.created or s.created > report.observed for s in snapshots):
            state = 'Check dates'
            notes.append('A snapshot has a missing or future date. Check the order before recovery.')
        elif (report.observed-candidate.created).days > 30:
            state = 'Over 30 days'
            notes.append('Check whether newer changes need a fresh backup.')
        else:
            state = 'Latest verified'
        issues = [s for s in snapshots if s.issue]
        if issues:
            notes.append(f'{len(issues)} damaged. First issue · {issues[0].index.name} · {issues[0].issue}')
        rows.append(Project(source, state, candidate, tuple(notes)))
    if backup.directory(vault) != identity:
        raise ValueError('Vault changed during review.')
    rows.sort(key=lambda r: (r.snapshot is not None, r.coverage == 'Latest verified', r.name.casefold()))
    return Review(vault, identity, report.observed, tuple(rows), tuple(warnings))


def compare(root, folders, files, progress, cancel):
    """Re-enumerate the published restore, including empty directories, after the writer closes."""
    actual_dirs, actual_files = backup.scan(root, progress, cancel)
    delta = set(folders).symmetric_difference(actual_dirs)
    if delta:
        raise ValueError('Folder mismatch · '+min(delta))
    expected = {f.name: f for f in files}
    delta = set(expected).symmetric_difference(f.name for f in actual_files)
    if delta:
        raise ValueError('File inventory mismatch · '+min(delta))
    metadata = 0
    for actual in actual_files:
        checkpoint(cancel)
        original = expected[actual.name]
        if (actual.size, actual.digest) != (original.size, original.digest):
            raise ValueError('File content mismatch · '+actual.name)
        if (actual.mode, actual.mtime) != (original.mode, original.mtime):
            metadata += 1
    message = f'Files · {len(files):,}    Folders · {len(folders):,}    Paths, sizes and SHA-256 hashes matched.'
    if metadata:
        message += f' Mode or timestamp differed for {metadata:,} file(s).'
    if '.git' in expected or any(name.endswith('/.git') for name in expected):
        message += ' Git pointer file found. Check external repository data separately.'
    return 'Review metadata' if metadata else 'Passed', message


def rehearse(review, destination, progress=lambda msg: None, cancel=None, *, selected=None):
    """One temporary restore at a time. Never invoke tools in the recovered project."""
    destination = Path(destination)
    identity = backup.directory(destination)
    if any(part.casefold() == backup.VAULT.casefold() for part in destination.parts):
        raise ValueError('Choose a private test folder outside the vault.')
    targets = [p for p in review.projects if p.snapshot and
               (selected is None or p.snapshot.index == selected)]
    if not targets:
        raise ValueError('Select a verified recovery point.')
    for p in review.projects:
        source = Path(p.source)
        if source == destination or source in destination.parents:
            raise ValueError('Choose a test folder outside the project trees.')
    results = {}
    for i, p in enumerate(targets, 1):
        checkpoint(cancel)
        if backup.directory(review.vault) != review.identity or backup.directory(destination) != identity:
            raise ValueError('Vault or test location changed. Refresh recovery readiness.')
        index = p.snapshot.index
        if index.parent != review.vault/'snapshots':
            raise ValueError('Snapshot outside reviewed vault.')

        def report(msg):
            progress(f'Test {i}/{len(targets)} · {msg}')

        # Cleanup failures must stop the batch rather than reporting a successful drill.
        with tempfile.TemporaryDirectory(prefix='.restore-test-', dir=destination) as temp:
            try:
                source, folders, files = backup.read_index(index, cancel)
                if source != p.source:
                    raise ValueError('Project identity changed.')
                root = backup.restore(index, Path(temp), report, cancel)
                report('Comparing reconstructed project')
                status, message = compare(root, folders, files, report, cancel)
            except (OSError, ValueError, OverflowError) as exc:
                status, message = 'Failed', str(exc)
        checkpoint(cancel)
        if backup.directory(review.vault) != review.identity or backup.directory(destination) != identity:
            raise ValueError('Vault or test location changed. Refresh recovery readiness.')
        results[index] = Trial(status, message, datetime.now(timezone.utc))
    return replace(review, projects=tuple(
        replace(p, trial=results[p.snapshot.index]) if p.snapshot and p.snapshot.index in results else p
        for p in review.projects))
