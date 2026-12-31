"""Manual, single-project retention with whole-vault reference accounting."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil

from backup_dashboard import timestamp
from duplicates import checkpoint
import project_backup as backup
import project_schedule
import recovery_policies as policies


@dataclass(frozen=True)
class Policy:
    newest: int = 5
    days: int = 30
    duplicates_only: bool = True

    def __post_init__(self):
        if (type(self.newest) is not int or self.newest < 1 or type(self.days) is not int
                or not 0 <= self.days <= 36500 or type(self.duplicates_only) is not bool):
            raise ValueError('Keep at least one snapshot and use a valid age.')


@dataclass(frozen=True)
class Decision:
    index: Path
    created: datetime
    logical: int
    duplicate: bool
    reason: str
    remove: bool


@dataclass(frozen=True)
class Plan:
    vault: Path
    source: str
    policy: Policy
    observed: datetime
    rows: tuple
    identities: tuple
    indexes: dict
    objects: dict
    release: frozenset
    free: int = field(compare=False)
    growth: int | None = None

    @property
    def pending(self):
        return tuple(r.index for r in self.rows if r.remove)

    @property
    def reclaim(self):
        return (sum(self.indexes[p][2] for p in self.pending)
                + sum(self.objects[key][2] for key in self.release))


def stamp(path):
    info = backup.checked(path, False)
    if info.st_nlink != 1:
        raise ValueError('Linked vault files must be reviewed separately.')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def identities(vault):
    return tuple(backup.directory(d) for d in (vault, vault/'snapshots', vault/'objects'))


def inventory(vault, now):
    result = {}
    for path in (vault/'snapshots').iterdir():
        date = timestamp(path)
        if date is None or date > now:
            raise ValueError('Unexpected snapshot entry or future date. Review the vault before retention.')
        result[path] = stamp(path)
    return result


def lifecycle_pins(directory):
    # Preserve linked source snapshots even after newer backups exist.
    protected = set()
    if (directory/'migration-history.sqlite3').is_file():
        import migration_history
        with migration_history.database(directory) as db:
            protected.update(Path(path).name for path, in db.execute(
                'SELECT snapshot FROM migration_lifecycle WHERE snapshot IS NOT NULL'))
    return protected


def pins(directory):
    return lifecycle_pins(directory) | {r['filename'] for r in project_schedule.records(directory)}


def preview(directory, vault, source, policy, progress=lambda msg: None, cancel=None, *, now=None):
    vault = Path(vault)
    if vault.name != backup.VAULT or not source or not isinstance(policy, Policy):
        raise ValueError('Choose a project in a trusted backup vault.')
    floor = policies.load(directory).get(source)
    if floor:
        policy = Policy(max(floor.newest,policy.newest),max(floor.age,policy.days),policy.duplicates_only)
    now = now or datetime.now(timezone.utc)
    ids = identities(vault)
    indexes = inventory(vault, now)
    linked = lifecycle_pins(directory)
    pinned = linked | {r['filename'] for r in project_schedule.records(directory)}
    kept, candidates, objects, rows = set(), set(), {}, []
    seen = set()
    cutoff = now-timedelta(days=policy.days)
    # Attribute each object to its earliest surviving reference, across all projects.
    first_seen = {}
    for i, index in enumerate(sorted(indexes, reverse=True)):
        checkpoint(cancel)
        progress(f'Checking index {i+1:,} of {len(indexes):,}')
        date = timestamp(index)
        origin, _, files = backup.read_index(index, cancel)
        remove = False
        if source == origin:
            signature = index.stem.split('-')[1]
            duplicate = signature in seen
            seen.add(signature)
            if index.name in pinned:
                reason = 'Migration lifecycle' if index.name in linked else 'Schedule baseline'
            elif len(rows) < policy.newest:
                reason = 'Newest snapshots'
            elif date >= cutoff:
                reason = 'Within age limit'
            elif policy.duplicates_only and not duplicate:
                reason = 'Distinct version'
            else:
                reason = 'Identical newer snapshot' if duplicate else 'Expired version'
                remove = True
            rows.append(Decision(index, date, sum(f.size for f in files), duplicate, reason, remove))
        for f in files:
            checkpoint(cancel)
            key = f.digest
            if key not in objects:
                progress(f'Verifying vault · {len(objects)+1:,} unique objects')
                if not backup.available(vault, f, cancel):
                    raise ValueError('Missing backup content. Verify the vault before retention.')
                objects[key] = stamp(backup.object_path(vault, key))
            if objects[key][2] != f.size:
                raise ValueError('Inconsistent file size in snapshot.')
            first_seen[key] = date
            (candidates if remove else kept).add(key)
    if not rows:
        raise ValueError('The selected project is no longer in this vault.')
    if identities(vault) != ids or inventory(vault, now) != indexes:
        raise ValueError('Vault changed during review.')
    checkpoint(cancel)
    # Estimate 30 days from recent additions, excluding the initial baseline.
    oldest = min(timestamp(p) for p in indexes)
    start = max(oldest, now-timedelta(days=30))
    span = (now-start).total_seconds()/86400
    growth = None
    if span >= 7 and any(timestamp(p) > start for p in indexes):
        growth = round(30*(sum(objects[k][2] for k,d in first_seen.items() if d > start)
                           + sum(s[2] for p,s in indexes.items() if timestamp(p) > start))/span)
    return Plan(vault, source, policy, now, tuple(rows), ids, indexes, objects,
                frozenset(candidates-kept), shutil.disk_usage(vault).free, growth)


def apply(directory, plan, progress=lambda msg: None, cancel=None, *, approved=False):
    """Rebuild the exact preview under the writer lock, then unlink indexes before payloads."""
    if approved is not True or not plan.pending:
        raise ValueError('Confirm a nonempty retention preview first.')
    vault = plan.vault
    checkpoint(cancel)
    if identities(vault) != plan.identities:
        raise ValueError('Vault identity changed.')
    with backup.writer(vault), policies.exclusive(directory):
        fresh = preview(directory, vault, plan.source, plan.policy, progress, cancel, now=plan.observed)
        if fresh != plan:
            raise ValueError('Retention preview changed. Review the vault again.')
        for key, expected in fresh.objects.items():
            checkpoint(cancel)
            path = backup.object_path(vault, key)
            backup.checked(path.parent)
            if stamp(path) != expected:
                raise ValueError('Object changed during verification.')
        progress('Final retention checks')
        checkpoint(cancel)
        if (identities(vault) != fresh.identities or inventory(vault, plan.observed) != fresh.indexes
                or pins(directory).intersection(p.name for p in fresh.pending)):
            raise ValueError('Vault or schedule changed. Review again.')
        # No cancellation after the commit boundary. A failed index removal cannot
        # strand a retained snapshot without its payload. Never sweep unknown objects.
        remaining = fresh.indexes.copy()
        removed = released = 0
        try:
            for path in fresh.pending:
                if stamp(path) != remaining.pop(path):
                    raise ValueError('Index changed.')
                path.unlink()
                removed += 1
            if inventory(vault, plan.observed) != remaining:
                raise ValueError('Unexpected new or changed snapshot.')
            for key in sorted(fresh.release):
                path = backup.object_path(vault, key)
                backup.checked(path.parent)
                if stamp(path) != fresh.objects[key]:
                    raise ValueError('Object changed.')
                path.unlink()
                released += 1
        except (OSError, ValueError) as exc:
            raise ValueError(f'Retention interrupted after {removed} indexes and {released} objects. '
                             'Verify the vault before further cleanup.') from exc
    return removed, released
