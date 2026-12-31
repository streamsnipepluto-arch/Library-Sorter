"""Read-only development inventory. No repository commands or archive extraction."""
from collections import Counter
from dataclasses import dataclass
import os
from pathlib import Path, PurePosixPath
import stat
import zipfile

from duplicates import checkpoint
import sorter as fs
import volumes


LANGUAGES = {
    ext: language for language, extensions in {
        'Python': 'py pyw ipynb', 'JavaScript': 'js mjs cjs jsx', 'TypeScript': 'ts tsx',
        'C#': 'cs', 'C/C++': 'c h cc cpp cxx hpp', 'Java': 'java', 'Kotlin': 'kt kts',
        'Rust': 'rs', 'Go': 'go', 'Lua': 'lua', 'GDScript': 'gd', 'Ruby': 'rb',
        'PHP': 'php', 'PowerShell': 'ps1 psm1', 'Shell': 'sh bash', 'Batch': 'bat cmd',
        'SQL': 'sql', 'HTML': 'html htm', 'CSS': 'css scss sass', 'Liquid': 'liquid',
        'Vue': 'vue', 'Svelte': 'svelte', 'Swift': 'swift', 'Dart': 'dart',
        'Shader': 'hlsl shader glsl', 'Minecraft': 'mcfunction', 'R': 'r',
    }.items() for ext in extensions.split()
}
MANIFESTS = {
    'package.json', 'pyproject.toml', 'requirements.txt', 'setup.py', 'pipfile',
    'cargo.toml', 'cmakelists.txt', 'makefile', 'pom.xml', 'build.gradle',
    'build.gradle.kts', 'go.mod', 'project.godot', 'pubspec.yaml', 'composer.json',
    'gemfile', 'pack.mcmeta', 'platformio.ini', 'dockerfile', 'global.json',
}
EXCLUDED = {
    'library sorter project backups', 'anaconda3', 'miniconda3', 'miniforge3', 'envs', 'site-packages', 'dist-packages',
    'node_modules', 'venv', 'vendor', 'target', 'build', 'dist', 'obj', 'bin',
    'coverage', 'bower_components', '__pycache__', 'appdata', 'windows', 'program files',
    'program files (x86)', 'programdata', 'system volume information', 'steamapps',
    'deriveddata', 'pods', 'image-line', 'curseforge', 'unity hub',
}
UNITY_OUTPUT = {'library', 'temp', 'logs', 'usersettings', 'builds'}
ZIP_LIMIT = 16 * 1024 * 1024
MAX_ENTRIES = 250_000


@dataclass(frozen=True)
class Project:
    path: Path
    kind: str
    evidence: tuple[str, ...]
    languages: tuple[tuple[str, int], ...]
    parent: Path | None = None

    @property
    def files(self):
        return sum(n for _, n in self.languages)


@dataclass(frozen=True)
class Inventory:
    root: Path
    projects: tuple[Project, ...]
    folders: int
    skipped: tuple[tuple[str, int], ...]
    truncated: bool


def excluded(name):
    return name.startswith(('.', '$', 'onedrive', 'icloud', 'google drive')) or name in EXCLUDED


def manifest(name):
    return name in MANIFESTS or name.endswith(('.csproj', '.sln', '.uproject', '.slnx'))


def language(name):
    if '.' in name and not name.endswith(('.min.js', '.min.css', '.map', '.d.ts')):
        return LANGUAGES.get(name.rsplit('.', 1)[1])


def project(path, kind, evidence, counts, parent):
    return Project(path, kind, tuple(sorted(evidence)),
                   tuple(sorted(counts.items(), key=lambda item: (-item[1], item[0]))), parent)


def inspect_zip(path, parent, cancel):
    counts = Counter()
    markers = set()
    with zipfile.ZipFile(path) as archive:
        for entry in archive.infolist():
            checkpoint(cancel)
            parts = PurePosixPath(entry.filename.replace('\\', '/').casefold()).parts
            if entry.is_dir() or not parts or any(excluded(p) for p in parts[:-1]):
                continue
            name = parts[-1]
            if manifest(name):
                markers.add(name)
            lang = language(name)
            if lang:
                counts[lang] += 1
    if counts or markers:
        return project(path, 'ZIP candidate', markers or {'Source extensions'}, counts, parent)


def observed_stat(entry, info):
    # Windows directory enumeration may omit device, file ID and link count.
    # Resolve these at discovery time, before the later before/open/after checks.
    if not info.st_ino or not info.st_dev or not info.st_nlink:
        current = os.stat(entry.path, follow_symlinks=False)
        if (fs.unsafe(current) or not stat.S_ISREG(current.st_mode)
                or (info.st_size, info.st_mtime_ns) != (current.st_size, current.st_mtime_ns)):
            raise ValueError('Changed or unsafe input')
        return current
    return info


def discover(root, progress=lambda message: None, cancel=None, *, archives=False,
             max_entries=MAX_ENTRIES, observe=None, on_gap=None):
    """Return candidates for one local folder, with explicit coverage limits."""
    root = Path(os.path.abspath(root))
    if str(root).startswith(('\\\\', '//')):
        raise ValueError('Select a local folder.')
    if os.name == "nt":
        volumes.key(root)
    fs.ensure(root)
    stack = [(root, None)]
    records = {}
    results = []
    skipped = Counter()
    def gap(reason, directory):
        skipped[reason] += 1
        if on_gap is not None:
            on_gap(directory)

    visited = entries = 0
    truncated = False
    while stack:
        checkpoint(cancel)
        folder, parent = stack.pop()
        children, packages = [], []
        inputs = []
        counts = Counter()
        markers = set()
        git = ''
        try:
            if fs.unsafe(folder.lstat()):
                gap('Unsafe folder', folder)
                continue
            with os.scandir(folder) as items:
                visited += 1
                if visited == 1 or visited % 25 == 0:
                    progress(f'Development discovery · {visited:,} folders · {entries:,} entries')
                for entry in items:
                    checkpoint(cancel)
                    if entries >= max_entries:
                        truncated = True
                        break
                    entries += 1
                    name = entry.name.casefold()
                    if name != '.git' and excluded(name):
                        skipped['Excluded'] += 1
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        gap('Unreadable entry', folder)
                        continue
                    if name == '.git':
                        # Git for Windows commonly hides this directory. Never open it.
                        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                            gap('Unsafe marker', folder)
                        elif stat.S_ISDIR(info.st_mode):
                            git = '.git directory'
                        elif stat.S_ISREG(info.st_mode):
                            git = '.git file'
                        continue
                    if fs.unsafe(info):
                        gap('Unsafe entry', folder)
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        children.append(Path(entry.path))
                    elif stat.S_ISREG(info.st_mode):
                        if manifest(name):
                            markers.add(name)
                        lang = language(name)
                        if observe is not None and (lang or manifest(name)):
                            try:
                                inputs.append((Path(entry.path), observed_stat(entry, info), bool(lang)))
                            except (OSError, ValueError):
                                gap('Unreadable entry', folder)
                        if lang:
                            counts[lang] += 1
                        if name.endswith('.zip') and archives:
                            if info.st_size <= ZIP_LIMIT:
                                packages.append(Path(entry.path))
                            else:
                                skipped['Large ZIP'] += 1
        except OSError:
            gap('Unreadable folder', folder)
            continue
        names = {child.name.casefold() for child in children}
        unity = {'assets', 'projectsettings'} <= names
        if unity:
            markers.add('Unity')
        if {'layout', 'sections', 'templates'} <= names:
            markers.add('Shopify layout')
        if git or markers:
            if git:
                markers.add(git)
            kind = 'Git marker' if git else ('Component' if parent else 'Project')
            records[folder] = (kind, markers, counts, parent)
            parent = folder
        elif parent:
            records[parent][2].update(counts)
        elif counts:
            results.append(project(folder, 'Loose source', {'Source extensions'}, counts, None))
        if inputs:
            observe(parent or folder, inputs)
        for path in packages:
            checkpoint(cancel)
            try:
                item = inspect_zip(path, parent, cancel)
            except (OSError, ValueError, zipfile.BadZipFile, NotImplementedError, EOFError):
                skipped['Unreadable ZIP'] += 1
            else:
                if item:
                    results.append(item)
        if truncated:
            break
        for child in sorted(children, reverse=True):
            if unity and child.name.casefold() in UNITY_OUTPUT:
                skipped['Unity output'] += 1
            else:
                stack.append((child, parent))
    checkpoint(cancel)
    results.extend(project(path, *values) for path, values in records.items())
    results.sort(key=lambda item: (str(item.path).casefold(), str(item.path)))
    return Inventory(root, tuple(results), visited, tuple(sorted(skipped.items())), truncated)
