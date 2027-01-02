"""Owner-selected local folders for storage_api. Never creates or changes media."""
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
import hashlib
import re
import os
import stat

import volumes


class StorageError(ValueError):
    """Stable public failure code. Do not return operating system errors to readers."""


def relative(value):
    """Use canonical slash-separated names, even for a catalog moved from Windows."""
    if type(value) is not str or not value or len(value) > 4096:
        raise StorageError("invalid path")
    for part in value.split('/'):
        if (not part or part.endswith((' ', '.')) or len(part) > 255
                or any(ord(c) < 32 or c in '<>:"\\|?*' for c in part)
                or re.fullmatch(r'CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]',
                                part.split('.')[0].rstrip().upper())):
            raise StorageError("invalid path")
    return Path(value)


def _safe(info, folder, *, allow_hidden=False):
    # Same reparse, cloud, encrypted, hidden and system exclusions as the sorter.
    mask = 0x445400 if allow_hidden else 0x445406
    if (getattr(info, 'st_file_attributes', 0) & mask
            or stat.S_ISLNK(info.st_mode)
            or (folder and not stat.S_ISDIR(info.st_mode))
            or (not folder and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1))):
        raise StorageError("protected")
    return info


def folder_id(path, *, profile=False):
    for part in (*reversed(path.parents), path):
        info = _safe(part.lstat(), True, allow_hidden=profile or part == Path(path.anchor))
    return info.st_dev, info.st_ino


def local(path):
    path = Path(path)
    if (not path.is_absolute() or path.drive.startswith('\\')
            or path == Path(path.anchor)):
        raise StorageError("invalid root")
    relative(path.relative_to(path.anchor).as_posix())
    return path


def profile_identity(path, other_trees):
    identity = folder_id(path, profile=True)
    # Mapped network drives are not local storage, even with a drive letter.
    uid, _ = volumes.key(path)
    if os.name == 'nt' and other_trees and volumes.online().get(uid) != Path(path.anchor):
        raise StorageError("offline")
    resolved = path.resolve(strict=True)
    for tree in other_trees:
        if overlaps(path, tree) or overlaps(resolved, tree.resolve()):
            raise StorageError("profile overlap")
    return uid, identity


def overlaps(a, b):
    return a.is_relative_to(b) or b.is_relative_to(a)


@dataclass(frozen=True)
class Root:
    path: Path
    volume: str
    folder: str
    identity: tuple

    @classmethod
    def inspect(cls, path, protected):
        # Exclude a parent of a managed tree too. Configure a narrower sibling instead.
        if any(overlaps(path, item) for item in protected):
            raise StorageError("protected")
        try:
            uid, folder = volumes.key(path)
            if volumes.online().get(uid) != Path(path.anchor):
                raise StorageError("offline")
            identity = folder_id(path)
            if os.name == 'posix':
                uid = 'dev-' + str(identity[0])
            if any(overlaps(path.resolve(strict=True), x.resolve()) for x in protected):
                raise StorageError("protected")
            return cls(path, uid, os.path.normcase(folder), identity)
        except StorageError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise StorageError("offline") from None

    @property
    def key(self):
        # Keep the volume-relative identity when a drive letter changes.
        return self.volume, self.folder, str(self.identity[1])

    def inspect_file(self, name):
        path = self.path / relative(name)
        try:
            if folder_id(self.path) != self.identity:
                raise StorageError("changed")
            folder_id(path.parent)
            info = _safe(path.lstat(), False)
        except FileNotFoundError:
            raise StorageError("missing") from None
        except OSError:
            raise StorageError("unavailable") from None
        if info.st_dev != self.identity[0]:
            raise StorageError("protected")
        return info

    def digest(self, name, expected=None):
        """Check both the opened file and the directory entry around a streaming hash."""
        path = self.path / relative(name)
        before = stamp(self.inspect_file(name))
        if expected is not None and before != expected:
            raise StorageError("changed")
        try:
            with ExitStack() as stack:
                if os.name == 'posix':
                    # Pin the actual directory and walk without following substituted links.
                    flags = os.O_RDONLY | os.O_NOFOLLOW
                    parent = None
                    for depth, part in enumerate(path.parent.parts, 1):
                        parent = os.open(part, flags | os.O_DIRECTORY, dir_fd=parent)
                        stack.callback(os.close, parent)
                        if depth == len(self.path.parts):
                            current = os.fstat(parent)
                            if (current.st_dev, current.st_ino) != self.identity:
                                raise StorageError("changed")
                    fd = os.open(path.name, flags | os.O_NONBLOCK, dir_fd=parent)
                    stream = stack.enter_context(os.fdopen(fd, 'rb'))
                else:
                    stream = stack.enter_context(path.open('rb'))
                def opened():
                    info = _safe(os.fstat(stream.fileno()), False)
                    if info.st_dev != self.identity[0]:
                        raise StorageError("changed")
                    return stamp(info)
                if opened() != before:
                    raise StorageError("changed")
                digest = hashlib.sha256()
                for block in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(block)
                if opened() != before or stamp(self.inspect_file(name)) != before:
                    raise StorageError("changed")
            return before, digest.hexdigest()
        except OSError:
            raise StorageError("unavailable") from None


def stamp(info):
    return (str(info.st_ino), info.st_size, info.st_mtime_ns)
