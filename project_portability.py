"""Static migration review for one local project or verified snapshot. No project execution."""
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import xml.etree.ElementTree as ET

from duplicates import checkpoint
import project_backup as backup
import project_intelligence as intel

FILE_LIMIT = 256 * 1024
TOTAL_LIMIT = 16 * 1024 * 1024
MAX_ENTRIES = 100_000
GENERATED = {'.venv', 'venv', 'node_modules', 'target', '__pycache__', '.vs', 'obj', 'build', 'dist'}
LOCKS = {'package-lock.json', 'npm-shrinkwrap.json', 'yarn.lock', 'pnpm-lock.yaml', 'bun.lock',
         'poetry.lock', 'uv.lock', 'pipfile.lock', 'cargo.lock', 'packages.lock.json', 'packages-lock.json'}
MANIFESTS = {'requirements.txt', 'package.json', 'pyproject.toml', 'cargo.toml', 'global.json',
             '.python-version', '.nvmrc', '.node-version'}
EXTERNAL = 'Local or external dependency · verify the referenced source and its access on the new PC.'
SECRET = 'Private settings detected · transfer secrets separately using protected storage.'
GIT_POINTER = 'Git pointer file · preserve the referenced repository and repair worktree links.'
LIMIT = 'Inspection limit reached · review remaining declarations separately.'
GAP = 'Linked, protected or unreadable entry · inspect missing files outside this scan.'


@dataclass(frozen=True)
class Report:
    source: str
    origin: str
    runtime: tuple
    dependencies: tuple
    locks: tuple
    git: tuple
    blockers: tuple
    review: tuple
    gaps: tuple
    snapshot_bytes: int | None = None
    snapshot_index: Path | None = None

    @property
    def status(self):
        if self.gaps:
            return 'Incomplete'
        if self.blockers:
            return 'Resolve first'
        return 'Review required' if self.review else 'Ready for trial'

    def handoff(self):
        sections = [('Resolve before migration', self.blockers), ('Incomplete checks', self.gaps),
                    ('Review on destination', self.review), ('Environment', self.runtime),
                    ('Declared dependencies', self.dependencies), ('Lockfiles', self.locks),
                    ('Git evidence', self.git)]
        lines = ['Library Sorter   /   05.14', 'Project migration checklist', self.origin, self.status]
        for title, values in sections:
            if values:
                lines.extend(['', title, *('• '+v for v in values)])
        lines.extend(['', 'Destination validation',
                      '1. Preserve the original and test a verified snapshot in a separate folder.',
                      '2. Install the required toolchains and recreate environments from trusted declarations.',
                      '3. Reconnect private services, repositories and assets. Review scripts before running them.',
                      '4. Build and test on the destination before retiring the original.',
                      '', 'Static evidence only. Installed versions, access and build success remain unverified.'])
        return '\n'.join(lines)


def version(value):
    """Accept only simple numeric release constraints. Exclude URLs, credentials and arbitrary text."""
    if isinstance(value, str) and re.fullmatch(r'[vV0-9.*xX~^<>=!,| +\-]{1,64}', value) and re.search('[0-9]', value):
        return value.strip()
    return ''


class Inventory:
    def __init__(self):
        self.runtime, self.dependencies, self.locks, self.git = set(), set(), set(), set()
        self.blockers, self.review, self.gaps = set(), set(), set()
        self.seen = set()
        self.budget = TOTAL_LIMIT
        self.has_git = False
        self.node = set()

    def dependency(self, kind, name, constraint=''):
        if len(self.dependencies) >= intel.MAX_NAMES:
            self.gaps.add(LIMIT)
            return
        if not isinstance(name, str) or len(name) > 160 or not intel.PACKAGE.fullmatch(name):
            self.gaps.add('Unsupported package declaration.')
            return
        self.dependencies.add(f'{kind} · {name} {version(constraint)}'.rstrip())
        if isinstance(constraint, str) and (
                PureWindowsPath(constraint).drive or '/' in constraint or '\\' in constraint
                or constraint.lower().startswith(('file:', 'link:', 'workspace:', 'git+', 'git:'))):
            self.review.add(EXTERNAL)
        elif constraint and not version(constraint):
            self.review.add('Check non-numeric versions, package aliases and custom dependency sources.')

    def python(self, lines):
        if not isinstance(lines, list):
            raise ValueError
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith('#'):
                continue
            match = intel.REQUIREMENT.match(line)
            if not match:
                self.gaps.add('Python includes, options or custom requirements need manual review.')
                continue
            spec = line[match.end():].split('#')[0].strip()
            if '@' in spec:
                self.review.add(EXTERNAL)
            if ';' in spec or '[' in spec:
                self.review.add('Check Python extras and platform-specific requirements.')
            self.dependency('Python', match[1], spec.split(';')[0])

    def parse(self, name, text):
        leaf = name.split('/')[-1]
        if name.endswith('/.git/config'):
            if re.search(r'(?im)^\s*\[remote\s', text) and re.search(r'(?im)^\s*url\s*=\s*\S', text):
                self.git.add('Remote configured · verify access on the destination.')
            else:
                self.review.add('No remote declaration found in local Git config. Preserve local history.')
            if re.search(r'(?im)^\s*(?:\[include|(?:worktree|hookspath|sshcommand)\s*=)', text):
                self.review.add('Machine-specific Git configuration · check paths, includes and hooks.')
            if re.search(r'(?i)https?://[^/\s]+@|extraheader\s*=', text):
                self.review.add(SECRET)
        elif leaf in ('.python-version', '.node-version', '.nvmrc'):
            release = version(text.strip())
            if not release:
                self.gaps.add('Runtime version file uses an unsupported alias.')
            self.runtime.add((('Python' if leaf == '.python-version' else 'Node.js')+' '+release).strip())
        elif leaf == 'requirements.txt':
            self.runtime.add('Python')
            self.python(text.splitlines())
        elif leaf in ('pyproject.toml', 'cargo.toml'):
            if not intel.tomllib:
                raise ValueError
            obj = intel.tomllib.loads(text)
            if leaf == 'pyproject.toml':
                project = obj.get('project', {})
                self.runtime.add(('Python '+version(project.get('requires-python'))).strip())
                self.python(project.get('dependencies', []))
                for extras in project.get('optional-dependencies', {}).values():
                    self.python(extras)
                if 'poetry' in obj.get('tool', {}) or project.get('dynamic'):
                    self.gaps.add('Check tool-specific or dynamic Python dependencies.')
            else:
                self.runtime.add(('Rust '+version(obj.get('package', {}).get('rust-version'))).strip())
                for key in ('dependencies', 'dev-dependencies', 'build-dependencies'):
                    for package, spec in obj.get(key, {}).items():
                        if isinstance(spec, dict):
                            if spec.keys() & {'path','git','workspace'}:
                                self.review.add(EXTERNAL)
                            spec = spec.get('version')
                        self.dependency('Cargo', package, spec)
                if obj.keys() & {'workspace','target'}:
                    self.gaps.add('Check Rust workspace and target-specific dependencies.')
        elif leaf == 'package.json':
            obj = json.loads(text)
            self.node.add(name.rsplit('/', 1)[0])
            self.runtime.add(('Node.js '+version(obj.get('engines', {}).get('node'))).strip())
            for key in ('dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies'):
                for package, spec in obj.get(key, {}).items():
                    self.dependency('npm', package, spec)
            if obj.get('workspaces'):
                self.review.add(EXTERNAL)
        elif leaf.endswith('.csproj'):
            if '<!DOCTYPE' in text or '\0' in text:
                raise ValueError
            self.runtime.add('.NET')
            self.review.add('Confirm .NET SDK, workloads and target platform support.')
            for elem in ET.fromstring(text).iter():
                tag = elem.tag.split('}')[-1]
                if tag in ('TargetFramework', 'TargetFrameworks'):
                    for target in (elem.text or '').split(';'):
                        if re.fullmatch(r'net(?:coreapp|standard)?[\d.]+(?:-windows[\d.]*)?', target):
                            self.runtime.add('.NET target '+target)
                        else:
                            self.gaps.add('Check dynamic or platform-specific .NET targets.')
                elif tag == 'PackageReference':
                    self.dependency('NuGet', elem.get('Include'), elem.get('Version'))
                elif tag in ('HintPath','ProjectReference'):
                    self.review.add(EXTERNAL)
        elif leaf == 'global.json':
            self.runtime.add(('.NET SDK '+version(json.loads(text).get('sdk', {}).get('version'))).strip())
        elif leaf == 'projectversion.txt':
            match = re.search(r'(?m)^m_EditorVersion:\s*([0-9.]+[abfp][0-9]+)\s*$', text)
            if not match:
                raise ValueError
            self.runtime.add('Unity '+match[1])
        elif leaf == 'manifest.json':
            self.runtime.add('Unity')
            for package, spec in json.loads(text).get('dependencies', {}).items():
                self.dependency('Unity', package, spec)
        elif leaf == '.gitattributes' and re.search(r'filter\s*=\s*lfs', text):
            self.git.add('Git LFS rules')
            self.review.add('Verify Git LFS objects and install Git LFS before checkout.')

    def inspect(self, relative, folder, size, load):
        name = '/'+relative.casefold()
        leaf = name.split('/')[-1]
        if name in self.seen:
            self.blockers.add('Case-colliding paths · rename conflicting entries before a Windows migration.')
        self.seen.add(name)
        try:
            backup.valid_name(relative)
        except ValueError:
            self.blockers.add('Non-portable Windows path · review reserved names and characters.')
        if len(relative) >= 220:
            self.review.add('Long relative paths · choose a short destination root.')
        if leaf == '.git':
            self.has_git = True
            self.git.add('Repository directory' if folder else 'External Git pointer')
            if not folder:
                self.blockers.add(GIT_POINTER)
        if folder:
            if leaf in GENERATED:
                self.review.add('Generated environments or output detected · rebuild them on the destination.')
            return
        if leaf in ('.npmrc','.pypirc','.netrc','.env') or leaf.startswith('.env.') or leaf.endswith(('.pfx','.pem','.key')):
            self.review.add(SECRET)
        if leaf == '.gitmodules':
            self.git.add('Submodule declarations')
            self.review.add('Check submodule repositories and credentials separately.')
        if name.endswith('/.git/objects/info/alternates'):
            self.blockers.add('Git object alternates · preserve the external object store.')
        if leaf in LOCKS:
            self.locks.add(leaf)
        if leaf == 'dockerfile':
            self.runtime.add('Container build tools')
        if leaf == 'cmakelists.txt':
            self.runtime.add('CMake and a compatible compiler')
        if not (leaf in MANIFESTS or leaf.endswith('.csproj') or leaf == '.gitattributes'
                or name.endswith(('/.git/config','/projectsettings/projectversion.txt','/packages/manifest.json'))):
            return
        if size > FILE_LIMIT or size > self.budget:
            self.gaps.add(LIMIT)
            return
        self.budget -= size
        try:
            self.parse(name, load().decode('utf-8-sig'))
        except (OSError, ValueError, TypeError, AttributeError, RecursionError, OverflowError, ET.ParseError):
            self.gaps.add('Unreadable, changed or unsupported configuration · check declarations manually.')

    def report(self, source, origin, snapshot_bytes=None, snapshot_index=None):
        node_locks = ('package-lock.json', 'npm-shrinkwrap.json', 'yarn.lock', 'pnpm-lock.yaml', 'bun.lock')
        if any(not any(folder+'/'+lock in self.seen for lock in node_locks) for folder in self.node):
            self.review.add('Node manifest without adjacent lockfile · confirm workspace or package versions.')
        if self.has_git and not any(key.endswith('/.git/config') for key in self.seen):
            self.review.add('Check local repository configuration and history before transfer.')
        if not self.has_git:
            self.review.add('No Git marker found · confirm independent backup or parent repository.')
        if not self.runtime:
            self.gaps.add('No supported toolchain declaration detected.')
        for kind in ('Python', 'Node.js', 'Unity'):
            if kind in self.runtime and any(r.startswith(kind+' ') for r in self.runtime):
                self.runtime.remove(kind)
        if self.runtime.intersection({'Python', 'Node.js', 'Rust', 'Unity', '.NET SDK'}):
            self.review.add('Confirm runtime versions on the original PC before installing tools.')
        return Report(str(source), origin, *(tuple(sorted(items)) for items in
            (self.runtime,self.dependencies,self.locks,self.git,self.blockers,self.review,self.gaps)), snapshot_bytes, snapshot_index)


def ignored(relative):
    parts = relative.casefold().split('/')
    if backup.VAULT.casefold() in parts or any(p in GENERATED for p in parts[:-1]):
        return True
    if '.git' in parts[:-1]:
        return '/'.join(parts[parts.index('.git')+1:]) not in (
            'config', 'objects', 'objects/info', 'objects/info/alternates')
    return False


def read(path, info, digest=None):
    backup.directory(path.parent)
    if info.st_nlink != 1 or info.st_size > FILE_LIMIT:
        raise ValueError
    with path.open('rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError
        data = stream.read(info.st_size+1)
    after = backup.checked(path, False)
    if (len(data) != info.st_size or not os.path.samestat(info, after)
            or info.st_mtime_ns != after.st_mtime_ns or (digest and sha256(data).hexdigest() != digest)):
        raise ValueError
    return data


def local(source, progress=lambda msg: None, cancel=None):
    root = Path(source)
    identity = backup.directory(root)
    inv = Inventory()
    stack = [root]
    count = 0
    while stack:
        checkpoint(cancel)
        parent = stack.pop()
        try:
            if backup.directory(parent)[1] != identity[1]:
                inv.gaps.add(GAP)
                continue
            with os.scandir(parent) as entries:
                for entry in entries:
                    checkpoint(cancel)
                    count += 1
                    if count > MAX_ENTRIES:
                        inv.gaps.add(LIMIT)
                        stack.clear()
                        break
                    if count % 1000 == 0:
                        progress(f'Checking project entries · {count:,}')
                    path = Path(entry.path)
                    relative = path.relative_to(root).as_posix()
                    if ignored(relative):
                        continue
                    try:
                        folder = stat.S_ISDIR(path.lstat().st_mode)
                        info = backup.checked(path, folder)
                        if info.st_dev != identity[1]:
                            raise ValueError
                        inv.inspect(relative, folder, info.st_size, lambda: read(path, info))
                        if folder and entry.name.casefold() not in GENERATED:
                            stack.append(path)
                    except (OSError, ValueError):
                        inv.gaps.add(GAP)
        except (OSError, ValueError):
            inv.gaps.add(GAP)
    if backup.directory(root) != identity:
        raise ValueError('Project changed during inspection.')
    return inv.report(root, 'Local project')


def snapshot(item, progress=lambda msg: None, cancel=None):
    if item.integrity != 'Verified':
        raise ValueError('Verify the snapshot before assessing portability.')
    source, folders, files = backup.read_index(item.index, cancel)
    if source != item.source:
        raise ValueError('Snapshot source changed.')
    vault = item.index.parent.parent
    inv = Inventory()

    def load(f):
        path = backup.object_path(vault, f.digest)
        info = backup.checked(path, False)
        if info.st_size != f.size:
            raise ValueError
        return read(path, info, f.digest)

    for i, folder in enumerate(folders):
        checkpoint(cancel)
        if i >= MAX_ENTRIES:
            inv.gaps.add(LIMIT)
            break
        if not ignored(folder):
            inv.inspect(folder, True, 0, None)
    for i, f in enumerate(files, len(folders)):
        checkpoint(cancel)
        if i >= MAX_ENTRIES:
            inv.gaps.add(LIMIT)
            break
        if i % 1000 == 0:
            progress(f'Checking snapshot entries · {i:,}')
        if not ignored(f.name):
            inv.inspect(f.name, False, f.size, lambda: load(f))
    return inv.report(source, "Verified snapshot", sum(f.size for f in files), item.index)


def save(report, destination):
    from uuid import uuid4
    folder = Path(destination)
    backup.directory(folder)
    source = Path(report.source)
    if folder.is_relative_to(source) or backup.VAULT.casefold() in (p.casefold() for p in folder.parts):
        raise ValueError('Choose a folder outside the project and backup vault.')
    path = folder / f'Migration-{uuid4().hex[:10]}.txt'
    with path.open('x', encoding='utf-8') as stream:
        stream.write(report.handoff())
    return path
