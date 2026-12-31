"""Reviewed, content-pinned source packages for a trusted private destination."""
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tempfile
from uuid import uuid4
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from duplicates import checkpoint
import project_backup as backup
import project_portability as portability

GENERATED = portability.GENERATED | {'.pytest_cache', '.mypy_cache', '.ruff_cache', '.cache',
    '.gradle', '.tox', '.next', '.nuxt', 'coverage', 'bin', 'logs', 'temp', '.idea', '.vscode'}
PRIVATE = {'.env', '.ssh', '.aws', '.azure', '.gnupg', '.docker', '.kube', '.npmrc', '.pypirc',
           '.netrc', '_netrc', 'id_rsa', 'id_ed25519', 'id_ecdsa', '.git-credentials', '.gitconfig',
           'auth.json', 'local.properties', 'nuget.config', 'gradle.properties', '.yarnrc.yml'}
ARCHIVES = ('.zip', '.7z', '.tar', '.gz', '.rar', '.tgz', '.bak', '.db', '.sqlite', '.sqlite3')
SIGNALS = re.compile(rb'-----BEGIN [A-Z0-9 ]{0,48}PRIVATE KEY-----|(?:github_pat_|gh[pousr]_|AKIA)[a-z0-9_]{16,}'
                     rb'|https?://[^/\s@]{1,256}@|(?:password|api[_-]?key|access[_-]?token|client[_-]?secret)'
                     rb"""["']?\s{0,12}[:=]\s{0,12}["']?[^\s"'$]{6}""", re.I)
CHECKSUMS = 'SHA256SUMS'
GUIDE = """Library Sorter 05.16 | Restore a project copy

1. Keep the original and verified backups. Extract this ZIP into a new private folder.
2. Check SHA256SUMS against the extracted files before using them. With GNU coreutils,
   run sha256sum -c SHA256SUMS from the extracted root. These checks detect corruption.
   Confirm the sender separately. Anyone who can replace the ZIP can replace its checksums.
3. Review ENVIRONMENT.txt and the declarations under project/. Check the destination PC.
4. Recover private settings, repository history, external assets and omitted files separately.
   Some source directories may have been excluded. Empty directories are omitted.
5. Review scripts before installing dependencies. Build and test the copy before cutover.

This unencrypted source package is not a full backup or an offline installer.
"""


@dataclass(frozen=True)
class Entry:
    name: str
    size: int
    digest: str = ''
    reason: str = ''
    executable: bool = False


@dataclass(frozen=True)
class Plan:
    report: portability.Report
    root: Path
    identity: tuple
    entries: tuple


def exclusion(leaf, folder, unity=False):
    name = leaf.casefold()
    if name in {'.git', '.svn', '.hg', backup.VAULT.casefold()}:
        return 'History or vault'
    if (name in PRIVATE or name.startswith(('.env.', '.env-', 'id_rsa.', 'id_ed25519.'))
            or name.endswith(('.pem','.key','.pfx','.p12','.jks','.keystore','.kdbx','.ppk','.env','.tfstate','.tfvars','.mobileprovision'))
            or re.search(r'secrets?|credentials?|password|service[-_]?account|token[._-]|^id_(?:ecdsa|dsa)', name)):
        return 'Private settings'
    if folder and (name in GENERATED or (unity and name in {'library','usersettings'})):
        return 'Generated folder'
    if not folder and name.endswith(ARCHIVES):
        return 'Archive or data'
    if not folder and name.endswith(('.pyc','.pyo','.log','.tmp','.pdb')):
        return 'Generated file'
    return ''


class Screen:
    def __init__(self):
        self.tail = b''
        self.flagged = False

    def write(self, block):
        if not self.flagged:
            data = self.tail + block
            lower = data.lower()
            markers = (b'-----begin', b'github_pat_', b'ghp_', b'gho_', b'ghu_', b'ghs_', b'ghr_',
                       b'akia', b'http:', b'https:', b'password', b'api', b'access', b'client')
            if any(marker in lower for marker in markers):
                self.flagged = bool(SIGNALS.search(data))
            self.tail = data[-512:]


def checked_file(root, name, digest=''):
    path = backup.object_path(root, digest) if digest else root/name
    backup.directory(path.parent)
    info = backup.checked(path, False)
    if info.st_nlink != 1 or info.st_dev != root.lstat().st_dev:
        raise ValueError('Linked files and external volumes cannot be packaged.')
    return path, info


def preview(report, progress=lambda msg: None, cancel=None):
    checkpoint(cancel)
    index = report.snapshot_index
    if report.snapshot_bytes is not None and not index:
        raise ValueError('Reopen the verified snapshot.')
    root = index.parent.parent if index else Path(report.source)
    identity = backup.directory(root)
    entries, seen = [], set()

    def add(name, folder, unity, record=None):
        checkpoint(cancel)
        backup.valid_name(name)
        key = name.casefold()
        if key in seen or len(seen) >= backup.LIMIT or len(name.encode('utf8')) > 4096:
            raise ValueError('Duplicate path or package limit reached.')
        seen.add(key)
        reason = exclusion(name.split('/')[-1], folder, unity)
        if reason:
            entries.append(Entry(name+'/' if folder else name, 0, reason=reason))
            return False
        if folder:
            return True
        path, info = checked_file(root, name, record.digest if record else '')
        screen = Screen()
        if len(entries) % 50 == 0:
            progress(f'Reviewing source files · {len(entries)+1:,}')
        digest = backup.stream(path, cancel, screen)
        if record and (info.st_size != record.size or digest != record.digest):
            raise ValueError('Snapshot content changed. Verify the backup again.')
        mode = record.mode if record else info.st_mode
        if screen.flagged:
            entries.append(Entry(name, 0, reason='Possible credential'))
        else:
            entries.append(Entry(name, info.st_size, digest, executable=bool(mode & 0o111)))
        return False

    if index:
        source, folders, files = backup.read_index(index, cancel)
        if source != report.source:
            raise ValueError('Snapshot source changed.')
        if any(exclusion(p, True) in ('History or vault', 'Private settings')
               for p in PureWindowsPath(source).parts):
            raise ValueError('Choose a project outside private settings and history.')
        unity = any(f.name.casefold() == 'projectsettings/projectversion.txt' for f in files)
        allowed = {''}
        for name in folders:
            if name.rpartition('/')[0] in allowed and add(name, True, unity):
                allowed.add(name)
        for record in files:
            if record.name.rpartition('/')[0] in allowed:
                add(record.name, False, unity, record)
    else:
        if not root.name or any(exclusion(p, True) in ('History or vault', 'Private settings') for p in root.parts):
            raise ValueError('Choose a project outside backup storage.')
        unity = any(t.startswith('Unity') for t in report.runtime)
        stack = [root]
        while stack:
            parent = stack.pop()
            backup.directory(parent)
            with os.scandir(parent) as children:
                for child in children:
                    checkpoint(cancel)
                    path = Path(child.path)
                    folder = stat.S_ISDIR(path.lstat().st_mode)
                    if add(path.relative_to(root).as_posix(), folder, unity):
                        if backup.checked(path).st_dev != identity[1] or os.path.ismount(path):
                            raise ValueError('Nested mounts cannot be packaged.')
                        stack.append(path)
    if backup.directory(root) != identity:
        raise ValueError('Project changed during review.')
    return Plan(report, root, identity, tuple(sorted(entries, key=lambda e:e.name)))


def verify(path, expected, cancel=None):
    with ZipFile(path) as archive:
        if len(archive.infolist()) != len(expected) or set(archive.namelist()) != set(expected):
            raise ValueError('Package file list changed.')
        for name, digest in expected.items():
            checkpoint(cancel)
            actual = sha256()
            with archive.open(name) as src:
                while block := src.read(1024*1024):
                    checkpoint(cancel)
                    actual.update(block)
            if actual.hexdigest() != digest:
                raise ValueError('Package checksum mismatch.')


def write_package(path, plan, files, progress, cancel):
    inventory = portability.Inventory()
    expected = {}
    with ZipFile(path, 'x', compression=ZIP_DEFLATED, allowZip64=True) as archive:
        for i, entry in enumerate(files):
            checkpoint(cancel)
            if i % 25 == 0:
                progress(f'Packaging project · {i+1:,} of {len(files):,}')
            src, info = checked_file(plan.root, entry.name, entry.digest if plan.report.snapshot_index else '')
            if info.st_size != entry.size:
                raise ValueError('Source size changed. Review the project again.')
            member = ZipInfo('project/'+entry.name)
            member.create_system = 3
            member.external_attr = (0o100755 if entry.executable else 0o100644) << 16
            member.compress_type = ZIP_DEFLATED
            member.file_size = entry.size
            with archive.open(member, 'w') as output:
                if backup.stream(src, cancel, output) != entry.digest:
                    raise ValueError('Source content changed. Review the project again.')
            expected[member.filename] = entry.digest
            inventory.inspect(entry.name, False, entry.size,
                              lambda: portability.read(src, info, entry.digest))

        def document(name, text):
            raw = text.encode('utf8')
            archive.writestr(name, raw)
            expected[name] = sha256(raw).hexdigest()

        document('RESTORE.txt', GUIDE)
        document('ENVIRONMENT.txt', inventory.report('', 'Packaged files').handoff())
        document(CHECKSUMS, ''.join(f'{digest}  {name}\n' for name,digest in expected.items()))
    progress('Verifying every ZIP member')
    verify(path, expected, cancel)


def build(plan, destination, omitted=frozenset(), progress=lambda msg:None, cancel=None):
    checkpoint(cancel)
    destination = Path(destination)
    identity = backup.directory(destination)
    if (destination.is_relative_to(plan.root) or destination.is_relative_to(Path(plan.report.source))
            or identity == plan.identity
            or any(p.casefold() == backup.VAULT.casefold() for p in destination.parts)):
        raise ValueError('Choose a folder outside the source and backup vault.')
    files = [e for e in plan.entries if not e.reason and e.name not in omitted]
    if not files:
        raise ValueError('No files selected.')
    if backup.directory(plan.root) != plan.identity:
        raise ValueError('Project location changed.')
    if shutil.disk_usage(destination).free < sum(e.size for e in files):
        raise ValueError('Allow room for the uncompressed project before building.')
    target = destination / f'Migration-{uuid4().hex}.zip'
    with tempfile.TemporaryDirectory(dir=destination, prefix='.packing-') as tmp:
        part = Path(tmp)/'package.part'
        write_package(part, plan, files, progress, cancel)
        checkpoint(cancel)
        if backup.directory(destination) != identity or backup.directory(plan.root) != plan.identity:
            raise ValueError('Location changed during packaging.')
        backup.publish(part, target)
    return target
