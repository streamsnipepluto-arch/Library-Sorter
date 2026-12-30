"""Incremental project snapshots in a local, trusted, private vault."""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tempfile
from uuid import uuid4

from duplicates import checkpoint
import volumes

VAULT = 'Library Sorter Project Backups'
LIMIT = 250_000
MAX_MANIFEST = 128 * 1024 * 1024


@dataclass(frozen=True)
class File:
    name: str
    size: int
    digest: str
    mode: int
    mtime: int


@dataclass(frozen=True)
class Preview:
    source: Path
    destination: Path
    identities: tuple
    folders: tuple
    files: tuple
    new: frozenset
    free: int

    @property
    def total(self):
        return sum(f.size for f in self.files)

    @property
    def additional(self):
        return sum({f.digest: f.size for f in self.files if f.digest in self.new}.values())


def checked(path, folder=True):
    info = path.lstat()
    # Hidden entries such as .git are intentional. Reject reparse points and cloud placeholders.
    if (getattr(info, 'st_file_attributes', 0) & 0x445404 or
            not (stat.S_ISDIR if folder else stat.S_ISREG)(info.st_mode)):
        raise ValueError(f'Unsupported link, protected or non-local entry: {path}')
    return info


def directory(path):
    if not path.is_absolute() or '..' in path.parts or str(path).startswith(('\\\\', '//')):
        raise ValueError('Choose an absolute local folder.')
    uid, _ = volumes.key(path)
    for part in [*reversed(path.parents), path]:
        info = part.stat() if part == Path(path.anchor) else checked(part)
    return uid, info.st_dev, info.st_ino


def roots(source, destination):
    a, b = directory(source), directory(destination)
    if (not source.name or source == destination or source in destination.parents
            or destination in source.parents or a == b
            or any(p.casefold() == VAULT.casefold() for p in (*source.parts, *destination.parts))):
        raise ValueError('Choose separate, non-overlapping project and backup folders.')
    return a, b


def reserved(part):
    if hasattr(os.path, 'isreserved'):
        return os.path.isreserved(part)
    return PureWindowsPath(part).is_reserved()


def valid_name(name):
    if not isinstance(name, str) or any(
            not part or part in ('.', '..') or part.endswith((' ', '.'))
            or re.search(r'[\\:*?"<>|\x00-\x1f]', part) or reserved(part)
            for part in name.split('/')):
        raise ValueError('Invalid or non-portable project path.')


def stream(path, cancel, output=None):
    before = checked(path, False)
    digest = sha256()
    with path.open('rb') as src:
        if not os.path.samestat(before, os.fstat(src.fileno())):
            raise ValueError(f'File replaced while opening {path}')
        while True:
            checkpoint(cancel)
            block = src.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
            if output is not None:
                output.write(block)
    after = checked(path, False)
    if (not os.path.samestat(before, after) or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns):
        raise ValueError(f'File changed during read: {path}')
    return digest.hexdigest()


def scan(source, progress, cancel):
    folders, files, stack = [], [], [source]
    names = set()
    while stack:
        folder = stack.pop()
        checked(folder)
        for path in folder.iterdir():
            checkpoint(cancel)
            name = path.relative_to(source).as_posix()
            valid_name(name)
            if name.casefold() in names:
                raise ValueError(f'Case collision on Windows: {name}')
            names.add(name.casefold())
            if len(folders)+len(files) >= LIMIT:
                raise ValueError('Project exceeds the entry limit. Select a smaller project.')
            if stat.S_ISDIR(path.lstat().st_mode):
                checked(path)
                if path.name.casefold() == VAULT.casefold() or os.path.ismount(path):
                    raise ValueError(f'Nested backup or mount: {path}')
                folders.append(name)
                stack.append(path)
            else:
                info = checked(path, False)
                progress(f'Hashing project · {len(files)+1:,} files')
                files.append(File(name, info.st_size, stream(path, cancel),
                                  info.st_mode & 0o777, info.st_mtime_ns))
    checkpoint(cancel)
    if not files:
        raise ValueError('No project files found.')
    return tuple(sorted(folders)), tuple(sorted(files, key=lambda f: f.name))


def object_path(vault, digest):
    return vault/'objects'/digest[:2]/digest


def available(vault, f, cancel):
    try:
        for folder in (vault, vault/'objects', vault/'objects'/f.digest[:2]):
            checked(folder)
        path = object_path(vault, f.digest)
        info = checked(path, False)
    except FileNotFoundError:
        return False
    if info.st_size != f.size or stream(path, cancel) != f.digest:
        raise ValueError(f'Corrupt backup object for {f.name}. Keep the vault and use a fresh destination.')
    return True


def preview(source, destination, progress=lambda msg: None, cancel=None):
    source, destination = Path(source), Path(destination)
    ids = roots(source, destination)
    folders, files = scan(source, progress, cancel)
    new = set()
    for i, f in enumerate({f.digest: f for f in files}.values()):
        checkpoint(cancel)
        progress(f'Checking existing content · {i+1:,}')
        if not available(destination/VAULT, f, cancel):
            new.add(f.digest)
    return Preview(source, destination, ids, folders, files, frozenset(new),
                   shutil.disk_usage(destination).free)


def folder_at(parent, name):
    path = parent/name
    path.mkdir(mode=0o700, exist_ok=True)
    checked(path)
    return path


def manifest(plan):
    data = dict(version=1, source=str(plan.source), folders=plan.folders,
                files=[vars(f) for f in plan.files])
    raw = json.dumps(data, separators=(',', ':')).encode()
    if len(raw) > MAX_MANIFEST:
        raise ValueError('Snapshot index too large. Select a smaller project.')
    return raw


def write_file(path, writer):
    with path.open('xb') as output:
        result = writer(output)
        output.flush()
        os.fsync(output.fileno())
    return result


def publish(part, target):
    # Windows rename and POSIX link both refuse to replace existing data.
    if os.name == 'nt':
        part.rename(target)
    else:
        os.link(part, target)
        part.unlink()


@contextmanager
def writer(vault):
    """Serialize snapshot publication and explicit retention across app instances."""
    directory(vault)
    lock = vault/'.writer-lock'
    try:
        lock.mkdir(mode=0o700)
    except FileExistsError:
        raise ValueError('Vault writer lock present. Check for an active or interrupted operation.') from None
    try:
        yield
    finally:
        lock.rmdir()


def create(plan, progress=lambda msg: None, cancel=None):
    def validate():
        if (roots(plan.source, plan.destination) != plan.identities or
                scan(plan.source, progress, cancel) != (plan.folders, plan.files)):
            raise ValueError('Project or destination changed. Preview again.')

    validate()
    raw = manifest(plan)
    if shutil.disk_usage(plan.destination).free < plan.additional + len(raw):
        raise ValueError('Insufficient free space.')
    checkpoint(cancel)
    vault = folder_at(plan.destination, VAULT)
    objects = folder_at(vault, 'objects')
    snapshots = folder_at(vault, 'snapshots')
    target_ids = tuple(directory(d) for d in (vault, objects, snapshots))
    with writer(vault), tempfile.TemporaryDirectory(dir=vault, prefix='.incomplete-') as temp:
        temp = Path(temp)
        for i, f in enumerate({f.digest: f for f in plan.files}.values()):
            checkpoint(cancel)
            progress(f'Copying and verifying · {i+1:,} objects')
            if available(vault, f, cancel):
                continue
            if f.digest not in plan.new:
                raise ValueError('Previously verified content missing. Preview again.')
            folder_at(objects, f.digest[:2])
            src = plan.source/f.name
            directory(src.parent)
            part = temp/'content'
            if write_file(part, lambda out: stream(src, cancel, out)) != f.digest:
                raise ValueError('Source changed during copy. Preview again.')
            if stream(part, cancel) != f.digest:
                raise ValueError('Copy verification failed.')
            publish(part, object_path(vault, f.digest))
        progress('Rechecking project before publication')
        validate()
        for i, f in enumerate({f.digest: f for f in plan.files}.values()):
            progress(f'Verifying snapshot · {i+1:,} objects')
            if not available(vault, f, cancel):
                raise ValueError('Backup object missing during verification.')
        if tuple(directory(d) for d in (vault, objects, snapshots)) != target_ids:
            raise ValueError('Backup folder changed during verification.')
        index = temp/'index'
        write_file(index, lambda out: out.write(raw))
        digest = sha256(raw).hexdigest()
        if stream(index, cancel) != digest:
            raise ValueError('Snapshot index verification failed.')
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        result = snapshots/f'{stamp}-{digest}.json'
        checkpoint(cancel)
        publish(index, result)
    return result


def read_index(index, cancel=None):
    """Validate one snapshot for both dashboard review and recovery."""
    directory(index.parent)
    if (index.parent.name != 'snapshots' or index.parent.parent.name != VAULT
            or checked(index, False).st_size > MAX_MANIFEST):
        raise ValueError('Select a project snapshot.')
    checkpoint(cancel)
    with index.open('rb') as handle:
        raw = handle.read(MAX_MANIFEST + 1)
    if len(raw) > MAX_MANIFEST or not index.name.endswith('-'+sha256(raw).hexdigest()+'.json'):
        raise ValueError('Snapshot index verification failed.')
    try:
        data = json.loads(raw)
        if (not isinstance(data, dict) or type(data['version']) is not int or data['version'] != 1
                or not isinstance(data['source'], str) or not data['source']
                or not isinstance(data['folders'], list) or not isinstance(data['files'], list)
                or not data['files'] or len(data['files'])+len(data['folders']) > LIMIT):
            raise ValueError('Invalid snapshot.')
        folders, names, files = {''}, set(), []

        def register(name):
            checkpoint(cancel)
            valid_name(name)
            if name.casefold() in names or name.rpartition('/')[0] not in folders:
                raise ValueError('Duplicate path or missing parent in snapshot.')
            names.add(name.casefold())

        for name in data['folders']:
            register(name)
            folders.add(name)
        for row in data['files']:
            f = File(**row)
            register(f.name)
            if (not re.fullmatch('[0-9a-f]{64}', f.digest)
                    or any(type(n) is not int for n in (f.mode, f.mtime, f.size))
                    or not 0 <= f.mode <= 0o777 or not 0 <= f.size < 2**63):
                raise ValueError('Invalid file record.')
            files.append(f)
    except (KeyError, TypeError, RecursionError) as exc:
        raise ValueError('Malformed project snapshot.') from exc
    return data['source'], data['folders'], files


def restore(index, destination, progress=lambda msg: None, cancel=None):
    """Reconstruct checked content in a new folder. Never write into an existing tree."""
    index, destination = Path(index), Path(destination)
    vault = index.parent.parent
    identity = directory(destination)
    if vault in destination.parents or destination == vault:
        raise ValueError('Select a folder outside the vault.')
    _, folders, files = read_index(index, cancel)
    if shutil.disk_usage(destination).free < sum(f.size for f in files):
        raise ValueError('Insufficient restore space.')
    checkpoint(cancel)
    result = destination/('Recovered project '+uuid4().hex)
    with tempfile.TemporaryDirectory(dir=destination, prefix='.incomplete-') as temp:
        root = Path(temp)/'project'
        root.mkdir(mode=0o700)
        for name in folders:
            checkpoint(cancel)
            (root/name).mkdir()
        for i, f in enumerate(files):
            checkpoint(cancel)
            progress(f'Restoring and verifying · {i+1:,} of {len(files):,}')
            src = object_path(vault, f.digest)
            directory(src.parent)
            target = root/f.name
            if (checked(src, False).st_size != f.size or
                    write_file(target, lambda out: stream(src, cancel, out)) != f.digest or
                    stream(target, cancel) != f.digest):
                raise ValueError(f'Restore verification failed for {f.name}')
            os.utime(target, ns=(f.mtime, f.mtime))
            target.chmod(f.mode)
        checkpoint(cancel)
        if directory(destination) != identity:
            raise ValueError('Restore destination changed.')
        root.rename(result)
    return result
