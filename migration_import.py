"""Inspect a 05.16 source ZIP and publish a verified copy in a fresh directory."""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import sys
import tempfile
import unicodedata
import zipfile

from duplicates import checkpoint
import destination_compatibility as compatibility
import migration_package as package
import project_backup as backup
import project_portability as portability

GUIDES = {'RESTORE.txt', 'ENVIRONMENT.txt', package.CHECKSUMS}
MAX_TOTAL = 512 * 1024**3
MAX_INDEX = 64 * 1024**2
CHUNK = 1024**2


@dataclass(frozen=True)
class Plan:
    archive: Path
    digest: str
    report: portability.Report
    files: tuple
    target: Path
    identity: tuple
    free: int
    conflict: bool
    forecast: object = None

    @property
    def ready(self):
        return not self.conflict and self.report.snapshot_bytes <= self.free


def key(name):
    return unicodedata.normalize('NFC', name).casefold()


def validate_name(name):
    backup.valid_name(name)
    parts = name.split('/')
    if (len(parts) > 128 or len(name.encode()) > 4096 or
            any(len(p.encode()) > 255 or p.casefold() in ('.git', backup.VAULT.casefold())
                or re.fullmatch(r'(?i)(con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[1-9¹²³])', p.split('.')[0].rstrip())
                for p in parts)):
        raise ValueError('Unsupported project path.')


def bound_directory(stream):
    # Builder writes a single disk with no comment and a fixed-size ZIP64 end record.
    size = stream.seek(0, os.SEEK_END)
    if size < 22:
        raise ValueError('Incomplete migration ZIP.')
    stream.seek(-22, os.SEEK_END)
    sig, disk, start, count, total, length, offset, comment = struct.unpack('<4s4H2IH',stream.read(22))
    end = size-22
    if sig != b'PK\x05\x06' or disk or start or count != total or comment:
        raise ValueError('Unsupported migration ZIP layout.')
    if size >= 98:
        stream.seek(-20-22, os.SEEK_END)
        if stream.read(4) == b'PK\x06\x07':
            end -= 76
            stream.seek(end)
            record = struct.unpack('<4sQ2H2I4Q',stream.read(56))
            if record[:2] != (b'PK\x06\x06',44) or any(record[4:6]) or record[6] != record[7]:
                raise ValueError('Invalid ZIP64 directory.')
            total, length, offset = record[7:]
    if not 4 <= total <= backup.LIMIT+3 or length > MAX_INDEX or offset+length != end:
        raise ValueError('Invalid or oversized package directory.')
    return total


def members(archive, count, cancel):
    contents, folders = {}, {}
    total = 0
    if len(archive.infolist()) != count:
        raise ValueError('Unexpected member count.')
    for info in archive.infolist():
        checkpoint(cancel)
        name = info.filename
        mode = info.external_attr >> 16
        if (name != info.orig_filename or info.is_dir() or info.flag_bits & 1
                or info.external_attr & 0x410 or stat.S_IFMT(mode) not in (0,stat.S_IFREG)
                or info.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                or (name not in GUIDES and not name.startswith('project/'))):
            raise ValueError('Expected regular files in a Library Sorter migration package.')
        validate_name(name)
        total += info.file_size
        if total > MAX_TOTAL or (name in GUIDES and info.file_size > MAX_INDEX):
            raise ValueError('Package exceeds import limits.')
        path = name
        identity = key(path)
        if identity in contents or identity in folders:
            raise ValueError('Duplicate or conflicting package member.')
        contents[identity] = name
        while '/' in path:
            path = path.rpartition('/')[0]
            identity = key(path)
            if identity in contents or folders.setdefault(identity,path) != path or len(folders) > backup.LIMIT:
                raise ValueError('Conflicting package folders.')
    names = set(contents.values())
    if not GUIDES <= names:
        raise ValueError('Missing package metadata.')
    raw = archive.read(package.CHECKSUMS).decode('utf8')
    if raw.count('\n') != count-1 or not raw.endswith('\n'):
        raise ValueError('Invalid checksum count.')
    hashes = {}
    for line in raw[:-1].split('\n'):
        checkpoint(cancel)
        digest, separator, name = line.partition('  ')
        if not separator or not re.fullmatch('[0-9a-f]{64}',digest) or name in hashes:
            raise ValueError('Malformed or duplicate checksum.')
        hashes[name] = digest
    if hashes.keys() != names-{package.CHECKSUMS}:
        raise ValueError('Checksums must cover exactly the source files and both guides.')
    return hashes


def copy_member(archive, name, digest, cancel, output=None):
    actual = sha256()
    size = 0
    with archive.open(name) as src:
        while True:
            checkpoint(cancel)
            block = src.read(CHUNK)
            if not block:
                break
            size += len(block)
            actual.update(block)
            if output is not None:
                output.write(block)
    if size != archive.getinfo(name).file_size or actual.hexdigest() != digest:
        raise ValueError('Package integrity check failed.')


def process(path, progress, cancel, stage=None, pinned=None, *, selected=None, inventory=None, modes=None):
    backup.directory(path.parent)
    info = backup.checked(path, False)
    if inventory is None:
        inventory = portability.Inventory()
    files = []
    with path.open('rb') as stream:
        if not os.path.samestat(info,os.fstat(stream.fileno())):
            raise ValueError('Package replaced while opening.')
        count = bound_directory(stream)
        stream.seek(0)
        progress('Checking package fingerprint')
        fingerprint = sha256()
        while block := stream.read(CHUNK):
            checkpoint(cancel)
            fingerprint.update(block)
        digest = fingerprint.hexdigest()
        if pinned and pinned.digest != digest:
            raise ValueError('ZIP changed after review. Inspect it again.')
        with zipfile.ZipFile(stream) as archive:
            hashes = members(archive, count, cancel)
            for i, (name, expected) in enumerate(hashes.items()):
                if i % 50 == 0:
                    progress(f'Checking migration files · {i+1:,} of {len(hashes):,}')
                if name in GUIDES:
                    copy_member(archive, name, expected, cancel)
                    continue
                relative = name[len('project/'):]
                size = archive.getinfo(name).file_size
                if modes is not None:
                    modes[relative] = bool((archive.getinfo(name).external_attr >> 16) & 0o111)
                files.append((relative, size, expected))
                if stage is None or (selected is not None and relative not in selected):
                    buffer = BytesIO() if size <= portability.FILE_LIMIT else None
                    copy_member(archive, name, expected, cancel, buffer)
                    inventory.inspect(relative, False, size, buffer.getvalue if buffer else None)
                else:
                    target = stage/relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    backup.directory(target.parent)
                    backup.write_file(target, lambda out: copy_member(archive, name, expected, cancel, out))
                    if backup.stream(target,cancel) != expected:
                        raise ValueError('Restored file failed verification.')
    after = backup.checked(path,False)
    if (not os.path.samestat(after,info) or info.st_size != after.st_size
            or info.st_mtime_ns != after.st_mtime_ns or (pinned and tuple(files) != pinned.files)):
        raise ValueError('Package changed during validation.')
    report = inventory.report(str(path), 'Migration ZIP', sum(row[1] for row in files))
    return digest, report, tuple(files)


def conflict(target, cancel):
    with os.scandir(target.parent) as entries:
        for entry in entries:
            checkpoint(cancel)
            if key(entry.name) == key(target.name):
                return True
    return False


def preview(path, folder, name, progress=lambda msg:None, cancel=None, *, directory=None):
    checkpoint(cancel)
    path, folder = Path(path), Path(folder)
    validate_name(name)
    if '/' in name or any(p.casefold() == backup.VAULT.casefold() for p in folder.parts):
        raise ValueError('Choose a single new folder name outside backup storage.')
    identity = backup.directory(folder)
    target = folder/name
    inventory = forecast = None
    if directory is not None:
        import migration_prevention as prevention
        inventory = prevention.Inventory()
    digest, report, files = process(path, progress, cancel, inventory=inventory)
    if inventory is not None:
        forecast = prevention.assess(inventory,digest,target,directory,cancel)
    return Plan(path, digest, report, files, target, identity,
                shutil.disk_usage(folder).free, conflict(target, cancel),forecast)


def publish(stage, target):
    """Never replace even an empty directory created after the last conflict check."""
    if os.name == 'nt':
        stage.rename(target)
        return
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform.startswith('linux') and hasattr(libc, 'renameat2'):
        code = libc.renameat2(-100, os.fsencode(stage), -100, os.fsencode(target), 1)
    elif sys.platform == 'darwin' and hasattr(libc, 'renamex_np'):
        code = libc.renamex_np(os.fsencode(stage), os.fsencode(target), 4)
    else:
        raise OSError('Exclusive folder publication unavailable on this system.')
    if code:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def restore(plan, progress=lambda msg:None, cancel=None):
    checkpoint(cancel)
    folder = plan.target.parent
    if not plan.ready or backup.directory(folder) != plan.identity or conflict(plan.target,cancel):
        raise ValueError('Destination changed or occupied. Review a new destination.')
    if shutil.disk_usage(folder).free < plan.report.snapshot_bytes:
        raise ValueError('Insufficient free space for project files.')
    with tempfile.TemporaryDirectory(dir=folder, prefix='.import-') as temp:
        stage = Path(temp)/'project'
        stage.mkdir(mode=0o700)
        process(plan.archive, progress, cancel, stage, plan)
        checkpoint(cancel)
        if backup.directory(folder) != plan.identity or conflict(plan.target,cancel):
            raise ValueError('Destination changed during import.')
        publish(stage, plan.target)
    return plan.target
