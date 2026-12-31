"""Discover sibling repair journals without running project code or following links."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os

from duplicates import checkpoint
import project_backup as backup

PREFIX = 'Migration-repair-'


def read(path, *, closed=False):
    backup.directory(path.parent)
    info = backup.checked(path,False)
    if info.st_nlink != 1 or info.st_size > backup.MAX_MANIFEST:
        raise ValueError('Linked or oversized repair journal.')
    with path.open('rb') as stream:
        raw = stream.read(backup.MAX_MANIFEST+1)
    if len(raw)>backup.MAX_MANIFEST:
        raise ValueError('Oversized journal.')
    digest = sha256(raw).hexdigest()
    accepted = ((f'completed-{digest}.json',f'reverted-{digest}.json') if closed
                else ('pending.json',f'pending-{digest}.json'))
    if path.name not in accepted:
        raise ValueError('Repair journal checksum mismatch.')
    data = json.loads(raw)
    if not isinstance(data,dict) or not isinstance(data.get('root'),str):
        raise ValueError('Malformed journal.')
    return digest,data


def discover(root,cancel=None):
    """Surface unreadable or corrupt candidates rather than silently allowing a new writer."""
    found = []
    try:
        backup.directory(root.parent)
        with os.scandir(root.parent) as entries:
            for entry in entries:
                checkpoint(cancel)
                if not entry.name.startswith(PREFIX) or entry.name==root.name:
                    continue
                folder = root.parent/entry.name
                try:
                    backup.directory(folder)
                    for path in folder.iterdir():
                        checkpoint(cancel)
                        if path.name=='pending.json' or path.name.startswith('pending-'):
                            try:
                                _,data = read(path)
                                if data['root']!=root.name:
                                    continue
                            except (ValueError,OSError,RecursionError):
                                pass
                            found.append(path)
                except (ValueError,OSError):
                    found.append(folder)
    except (ValueError,OSError):
        return (root.parent,)
    return tuple(sorted(found))


@contextmanager
def writer(root):
    """One OS lock per project across repair and recovery. Released even on process exit."""
    key = sha256(str(backup.directory(root)).encode()).hexdigest()[:24]
    path = root.parent/('.migration-'+key+'.lock')
    try:
        handle = path.open('xb+')
    except FileExistsError:
        if backup.checked(path,False).st_nlink != 1:
            raise ValueError('Unsafe repair lock.')
        handle = path.open('r+b')
    with handle:
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError('Another repair or recovery is active. Try again later.') from exc
        yield
