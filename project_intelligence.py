"""Local project evidence. No project code, package tools or Git commands run."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import re
import time
import xml.etree.ElementTree as ET

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None

import development_discovery as dev
from duplicates import checkpoint
import sorter as fs

FILE_LIMIT = 4 * 1024 * 1024
READ_LIMIT = 512 * 1024 * 1024
MAX_FILES = 50_000
MAX_NAMES = 250
PACKAGE = re.compile(r'(?:@[\w.-]+/)?[\w.-]{1,120}', re.ASCII)
REQUIREMENT = re.compile(r'([a-zA-Z0-9][a-zA-Z0-9._-]*)(?=\s*(?:$|[<>=!~;\[#@]))')


@dataclass
class Profile:
    path: Path
    parent: Path | None
    files: int
    latest: float | None = None
    activity: str = 'Unknown'
    dependencies: set = field(default_factory=set)
    warnings: set = field(default_factory=set)
    matches: tuple = ()
    related: tuple = ()


@dataclass(frozen=True)
class Report:
    root: Path
    profiles: tuple
    partial: bool
    skipped: tuple
    scanned_bytes: int
    inventory: dev.Inventory | None = None


def packages(name, data):
    """Return declared package names only. Never include versions, scripts or URLs."""
    text = data.decode('utf-8-sig')
    if name == 'requirements.txt':
        ecosystem, values = 'Python', text.splitlines()
    elif name.endswith('.csproj'):
        if '<!DOCTYPE' in text or '\0' in text:
            raise ValueError
        ecosystem = 'NuGet'
        values = [e.get('Include', '') for e in ET.fromstring(text).iter()
                  if e.tag.split('}')[-1] == 'PackageReference']
    elif name == 'package.json':
        obj = json.loads(text)
        ecosystem, values = 'npm', []
        for key in ('dependencies', 'devDependencies', 'peerDependencies', 'optionalDependencies'):
            values.extend(obj.get(key, {}).keys())
    elif name in ('pyproject.toml', 'cargo.toml'):
        if tomllib is None:
            raise ValueError
        obj = tomllib.loads(text)
        if name == 'cargo.toml':
            ecosystem, values = 'Cargo', []
            for key in ('dependencies', 'dev-dependencies', 'build-dependencies'):
                values.extend(obj.get(key, {}).keys())
        else:
            ecosystem = 'Python'
            values = obj.get('project', {}).get('dependencies', [])
            if not isinstance(values, list):
                raise ValueError
    else:
        return
    for value in values:
        if ecosystem == 'Python':
            match = REQUIREMENT.match(value.strip())
            if not match:
                continue
            value = re.sub('[-_.]+', '-', match[1]).lower()
        if len(value) <= 160 and PACKAGE.fullmatch(value):
            yield f'{ecosystem} · {value}'


def read(path, info):
    fs.ensure(path.parent)
    expected = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    if fs.stamp(path) != expected:
        raise ValueError
    with path.open('rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError
        data = stream.read(info.st_size + 1)
    if len(data) != info.st_size or fs.stamp(path) != expected:
        raise ValueError
    return data


def analyze(root, progress=lambda message: None, cancel=None, *, now=None, archives=False):
    inputs = defaultdict(list)
    gaps = set()
    inventory = dev.discover(root, progress, cancel, archives=archives, on_gap=gaps.add,
                             observe=lambda owner, items: inputs[owner].extend(items))
    partial = inventory.truncated or bool(gaps)
    # A skipped entry affects its enclosing project. Independent siblings remain useful.
    roots = {project.path for project in inventory.projects}
    affected = set()
    for gap in gaps:
        for ancestor in (gap, *gap.parents):
            if ancestor in roots:
                affected.add(ancestor)
                break
    now = time.time() if now is None else now
    profiles = {}
    groups = defaultdict(list)
    fingerprints = defaultdict(set)
    index = defaultdict(list)
    used = attempts = total_names = 0
    for project in inventory.projects:
        checkpoint(cancel)
        if project.kind == "ZIP candidate":
            continue
        path = project.path
        item = profiles[path] = Profile(path, project.parent, project.files)
        tree = []
        complete = True
        for file, info, source in inputs.pop(path, ()):
            checkpoint(cancel)
            if attempts % 100 == 0:
                progress(f'Project intelligence · {attempts:,} files · {used // 1048576:,} MiB')
            attempts += 1
            if attempts > MAX_FILES or info.st_size > FILE_LIMIT or used + info.st_size > READ_LIMIT:
                item.warnings.add('File or scan limit reached')
                complete = False
                continue
            used += info.st_size
            try:
                data = read(file, info)
            except (OSError, ValueError):
                item.warnings.add('Linked, changed or unreadable file')
                complete = False
                continue
            item.latest = max(item.latest or info.st_mtime, info.st_mtime)
            digest = hashlib.sha256(data).digest()
            tree.append((file.relative_to(path).as_posix(), digest))
            if source and data.strip():
                fingerprints[path].add(digest)
            name = file.name.casefold()
            if name.endswith('.csproj') or name in ('package.json', 'requirements.txt', 'pyproject.toml', 'cargo.toml'):
                if len(data) > 256 * 1024:
                    item.warnings.add('Manifest exceeds parsing limit')
                    continue
                try:
                    for dep in packages(name, data):
                        if len(item.dependencies) >= MAX_NAMES or total_names >= 100_000:
                            item.warnings.add('Dependency list limited')
                            break
                        total_names += 1
                        item.dependencies.add(dep)
                except (ValueError, TypeError, AttributeError, RecursionError, OverflowError, ET.ParseError):
                    item.warnings.add('Manifest unreadable or parser unavailable')
        if item.latest is not None:
            days = (now - item.latest) / 86400
            item.activity = ('Future date' if days < 0 else 'Recent' if days <= 30
                             else 'Quiet' if days < 180 else 'Dormant')
        if path in affected or inventory.truncated:
            item.warnings.add('Incomplete discovery')
            complete = False
        if not complete:
            item.activity = 'Incomplete'
        elif fingerprints.get(path):
            groups[tuple(sorted(tree))].append(path)
            for digest in fingerprints[path]:
                index[digest].append(path)

    progress('Comparing project evidence')
    for paths in groups.values():
        if len(paths) > 1:
            members = tuple(paths)
            for path in paths:
                profiles[path].matches = members
    for path, hashes in fingerprints.items():
        checkpoint(cancel)
        if profiles[path].activity == 'Incomplete':
            continue
        shared = Counter()
        for digest in hashes:
            owners = index[digest]
            if len(owners) <= 20:
                shared.update(owners)
        links = [(other, n) for other, n in shared.items()
                 if other != path and n >= 2 and n * 2 >= min(len(hashes), len(fingerprints[other]))
                 and not (profiles[path].matches and profiles[path].matches is profiles[other].matches)]
        profiles[path].related = tuple(sorted(links, key=lambda pair: (-pair[1], str(pair[0])))[:10])
    checkpoint(cancel)
    return Report(inventory.root, tuple(profiles.values()), partial, inventory.skipped, used, inventory)
