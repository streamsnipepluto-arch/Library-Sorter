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
        latest = s.source and s.source not in seen
        seen.add(s.source)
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
