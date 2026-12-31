"""Point-in-time, read-only project vault inventory. Never read the original workspace."""
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
import re
import shutil

from duplicates import checkpoint
import project_backup as backup


@dataclass(frozen=True)
class Snapshot:
    index: Path
    source: str
    created: datetime | None
    count: int
    size: int
    integrity: str
    issue: str = ''
    omitted: tuple = ()

    @property
    def project(self):
        return PureWindowsPath(self.source).name or self.source or 'Unreadable index'

    def age(self, now):
        if self.created is None:
            return 'Unknown'
        days = (now-self.created).days
        if days < 0:
            return 'Future date'
        return f'{days} days' if days != 1 else '1 day'


@dataclass(frozen=True)
class Report:
    vault: Path
    observed: datetime
    snapshots: tuple[Snapshot, ...]
    stored: int
    free: int
    vaults: tuple = ()
    warnings: tuple = ()

    @property
    def projects(self):
        return len({s.source for s in self.snapshots if s.source})

    @property
    def logical(self):
        return sum(s.size for s in self.snapshots)


def timestamp(index):
    match = re.fullmatch(r'(\d{8}T\d{12}Z)-[0-9a-f]{64}\.json', index.name)
    if match:
        try:
            return datetime.strptime(match[1], '%Y%m%dT%H%M%S%fZ').replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return None


def inspect_object(vault, digest, deep, cancel):
    path = backup.object_path(vault, digest)
    try:
        for folder in (vault/'objects', path.parent):
            backup.checked(folder)
        size = backup.checked(path, False).st_size
        if deep and backup.stream(path, cancel) != digest:
            return size, 'SHA-256 mismatch'
        return size, ''
    except FileNotFoundError:
        return 0, 'Missing object'
    except (OSError, ValueError):
        return 0, 'Unreadable or unsafe object'


def scan(location, progress=lambda msg: None, cancel=None, *, verify=False, selected=None):
    """Check index hashes and object sizes. Optionally hash selected or all payloads."""
    vault = Path(location)
    if vault.name not in backup.VAULTS:
        vault /= backup.VAULT
    folder = vault/'snapshots'
    identity = backup.directory(folder)
    indices = []
    for path in folder.iterdir():
        checkpoint(cancel)
        if path.suffix.casefold() == '.json':
            indices.append(path)
    if selected is not None and selected not in indices:
        raise ValueError('Selected snapshot disappeared. Refresh the dashboard.')
    rows, objects = [], {}
    # Check the selected snapshot first so other rows can inherit failures of shared objects.
    indices.sort(key=lambda path: path != selected)
    for i, index in enumerate(indices):
        checkpoint(cancel)
        progress(f'Reading snapshot {i+1:,} of {len(indices):,}')
        date = timestamp(index)
        try:
            coverage = []
            source, _, files = backup.read_index(index, cancel, coverage=coverage)
        except (OSError, ValueError) as exc:
            rows.append(Snapshot(index, '', date, 0, 0, 'Invalid index', str(exc)))
            continue
        deep = verify or index == selected
        damaged = 0
        first = ''
        for j, f in enumerate(files):
            checkpoint(cancel)
            if f.digest not in objects:
                if deep or j % 100 == 0:
                    progress(f'Snapshot {i+1:,}/{len(indices):,} · file {j+1:,}/{len(files):,}')
                objects[f.digest] = inspect_object(vault, f.digest, deep, cancel)
            size, error = objects[f.digest]
            if error or size != f.size:
                damaged += 1
                if not first:
                    first = (error or 'Size mismatch')+' · '+f.name
        status = 'Verified' if deep else 'Unchecked'
        if damaged:
            status = 'Damaged'
            first = f'{damaged:,} affected file(s). First issue: {first}'
        rows.append(Snapshot(index, source, date, len(files), sum(f.size for f in files), status, first, tuple(coverage)))
    checkpoint(cancel)
    if identity != backup.directory(folder):
        raise ValueError('Vault changed. Refresh the dashboard.')
    fallback = datetime.min.replace(tzinfo=timezone.utc)
    rows.sort(key=lambda s: (s.created or fallback, s.index.name), reverse=True)
    return Report(vault, datetime.now(timezone.utc), tuple(rows),
                  sum(size for size, _ in objects.values()), shutil.disk_usage(vault).free)


def filtered(report, term='', scope='All snapshots', integrity='All checks'):
    seen = set()
    term = term.strip().casefold()
    for s in report.snapshots:
        key = (s.source, s.index.parent.parent)
        latest = s.source and key not in seen
        seen.add(key)
        if scope == 'Latest per project' and not latest:
            continue
        if scope == 'Latest over 30 days' and not (latest and s.created and
                                                   (report.observed-s.created).days > 30):
            continue
        if integrity != 'All checks' and s.integrity != integrity:
            continue
        if term and term not in (s.source+' '+s.index.name+' '+s.issue).casefold():
            continue
        yield s


def collection(location, progress=lambda msg: None, cancel=None, *, verify=False, selected=None):
    """Only the interactive dashboard combines scopes. Retention always scans one vault."""
    root = Path(location)
    explicit = root.name in backup.VAULTS
    candidates = [root] if explicit else [root/name for name in backup.VAULTS]
    reports, warnings = [], []
    try:
        backup.directory(root)
    except (ValueError, OSError) as exc:
        raise ValueError(f'Cannot open {root}. Reconnect the drive or choose a local folder. {exc}') from exc
    for vault in candidates:
        checkpoint(cancel)
        try:
            try:
                backup.checked(vault)
            except FileNotFoundError:
                if not explicit:
                    continue
                raise
            focus = selected if selected and selected.parent.parent == vault else None
            reports.append(scan(vault, progress, cancel, verify=verify, selected=focus))
            try:
                (vault/'.writer-lock').lstat()
            except FileNotFoundError:
                pass
            else:
                warnings.append(f'Writer lock in {vault}. Check for active or interrupted writes before retrying.')
        except (OSError, ValueError) as exc:
            warnings.append(f'Cannot read {vault}. Check access and the snapshots folder. {exc}')
    if not reports:
        raise ValueError('\n'.join(warnings) or
                         'No backup vault found. Choose Library Sorter Source Backups, '
                         'Library Sorter Project Backups or their immediate parent.')
    rows = [s for r in reports for s in r.snapshots]
    if selected and not any(s.index == selected for s in rows):
        raise ValueError('Selected snapshot unavailable. Refresh the dashboard. '+' '.join(warnings))
    rows.sort(key=lambda s: (s.created or datetime.min.replace(tzinfo=timezone.utc), s.index.name),
              reverse=True)
    return Report(root, datetime.now(timezone.utc), tuple(rows), sum(r.stored for r in reports),
                  reports[0].free, tuple(r.vault for r in reports), tuple(warnings))


@dataclass(frozen=True)
class Change:
    name: str
    status: str
    size: int
    index: Path


def files_for_review(index, previous=None, cancel=None):
    """Compare stored file contents by relative path, without opening the original tree."""
    source, _, files = backup.read_index(index, cancel, coverage=[])
    current = {f.name: f for f in files}
    before = {}
    if previous:
        if previous.parent != index.parent or previous == index:
            raise ValueError('Choose another snapshot in the same vault.')
        other, _, prior = backup.read_index(previous, cancel, coverage=[])
        if other != source:
            raise ValueError('Choose snapshots of the same project.')
        before = {f.name: f for f in prior}
    changes = []
    for name in sorted(before.keys() | current.keys()):
        checkpoint(cancel)
        old, new = before.get(name), current.get(name)
        if not previous:
            state = 'Included'
        elif not new:
            state = 'Deleted'
        elif not old:
            state = 'Added'
        else:
            state = 'Unchanged' if old.digest == new.digest else 'Modified'
        changes.append(Change(name, state, (new or old).size, index if new else previous))
    return changes, guidance(current)


def guidance(names):
    """Show instructions only. Never execute commands or read manifest contents."""
    hints = []
    for marker, instruction in (
        ('package-lock.json', 'Use npm ci with the recorded Node version.'),
        ('pnpm-lock.yaml', 'Use pnpm install --frozen-lockfile.'),
        ('yarn.lock', 'Use the project’s pinned Yarn version and lockfile.'),
        ('requirements.txt', 'Create a fresh Python environment and review requirements.txt before installing.'),
        ('pyproject.toml', 'Check the Python version and use the project’s locked environment.'),
        ('Cargo.lock', 'Review the Rust toolchain and build with cargo build --locked.'),
        ('go.mod', 'Review go.mod and go.sum before restoring modules.')):
        if marker in names:
            hints.append(instruction)
    if 'package.json' in names and not any(n in names for n in ('package-lock.json','pnpm-lock.yaml','yarn.lock')):
        hints.append('Check the package manager and locate the matching lockfile before installing.')
    return ' '.join(hints or ['Review project documentation for required runtimes and dependencies.'])
