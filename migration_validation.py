"""Read-only validation of the published project against a checked migration package."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat
from uuid import uuid4

from duplicates import checkpoint
import destination_compatibility as compatibility
import migration_import as importer
import migration_journal as journal
import project_backup as backup
import project_portability as portability

MAX_ENTRIES = backup.LIMIT * 2
MAX_METADATA = 10000
GUIDANCE = ('Review file differences and local dependency evidence. Verify external settings, '
            'history and assets. Build, test and launch independently before retiring the original.')


@dataclass(frozen=True)
class Finding:
    name: str
    state: str
    detail: str


@dataclass(frozen=True)
class Report:
    archive: Path
    root: Path
    digest: str
    checked: str
    expected: int
    matched: int
    issues: tuple
    dependencies: tuple
    declarations: portability.Report
    interrupted: tuple = ()
    identity: tuple = ()

    @property
    def integrity(self):
        if any(f.state == 'Unchecked' for f in self.issues):
            return 'Incomplete'
        if self.matched != self.expected:
            return 'Files differ'
        return 'Review additions' if self.issues else 'Files match'

    @property
    def pending(self):
        return sum(f.state != 'Detected' for f in self.dependencies)

    def document(self):
        return dict(schema=1, checked_utc=self.checked, package_sha256=self.digest,
                    integrity=self.integrity, expected=self.expected, matched=self.matched,
                    file_findings=[asdict(f) for f in self.issues],
                    dependency_findings=[asdict(f) for f in self.dependencies],
                    declared_environment=self.declarations.runtime,
                    review=self.declarations.review, blockers=self.declarations.blockers,
                    gaps=self.declarations.gaps, build_tested=False, guidance=GUIDANCE,
                    scope='Project-root node_modules and .venv or venv metadata only. '
                          'Additional directories count once. Build and runtime checks are separate.')


def compare(root, files, progress, cancel):
    identity = backup.directory(root)
    expected = {}
    folders = set()
    for name, size, digest in files:
        checkpoint(cancel)
        expected[name] = (size, digest)
        parent = name.rpartition('/')[0]
        while parent and parent not in folders:
            folders.add(parent)
            parent = parent.rpartition('/')[0]
    findings = []
    stack = [root]
    matched = visited = 0
    unavailable = set()
    limited = False
    while stack and not limited:
        checkpoint(cancel)
        parent = stack.pop()
        try:
            if backup.directory(parent)[1] != identity[1]:
                raise ValueError
            with os.scandir(parent) as entries:
                for entry in entries:
                    checkpoint(cancel)
                    visited += 1
                    if visited > MAX_ENTRIES:
                        limited = True
                        findings.append(Finding('.', 'Unchecked', 'Entry limit reached.'))
                        break
                    if visited % 100 == 1:
                        progress(f'Verifying restored project · {visited:,} entries')
                    path = Path(entry.path)
                    name = path.relative_to(root).as_posix()
                    wanted = expected.pop(name, None)
                    try:
                        folder = stat.S_ISDIR(path.lstat().st_mode)
                        info = backup.checked(path, folder)
                        if info.st_dev != identity[1] or (folder and os.path.ismount(path)):
                            raise ValueError
                        if name in folders:
                            if folder:
                                stack.append(path)
                            else:
                                findings.append(Finding(name,'Conflict','A file occupies a required folder.'))
                        elif wanted is None:
                            findings.append(Finding(name,'Extra','Additional folder, contents omitted.' if folder
                                                    else 'Additional file. No changes made.'))
                        elif folder:
                            findings.append(Finding(name,'Conflict','A folder occupies a required file.'))
                        elif info.st_nlink != 1:
                            raise ValueError
                        elif info.st_size != wanted[0]:
                            findings.append(Finding(name,'Changed','File size differs from the ZIP.'))
                        elif backup.stream(path,cancel) != wanted[1]:
                            findings.append(Finding(name,'Changed','SHA-256 differs from the ZIP.'))
                        else:
                            matched += 1
                    except (OSError,ValueError):
                        unavailable.add(name)
                        findings.append(Finding(name,'Unchecked','Linked, changed or inaccessible entry.'))
        except (OSError,ValueError):
            name = parent.relative_to(root).as_posix()
            unavailable.add(name)
            findings.append(Finding(name,'Unchecked','Could not enumerate this folder.'))
    for name in expected:
        checkpoint(cancel)
        parent = name.rpartition('/')[0]
        while parent and parent not in unavailable:
            parent = parent.rpartition('/')[0]
        if limited or parent or '.' in unavailable:
            findings.append(Finding(name,'Unchecked','Parent scan incomplete.'))
        else:
            findings.append(Finding(name,'Missing','Packaged file absent at the exact relative path.'))
    if identity != backup.directory(root):
        raise ValueError('Restored folder changed during validation. Check the location and retry.')
    return matched, tuple(sorted(findings,key=lambda item:(item.state,item.name)))


def metadata(root, path):
    if not path.is_relative_to(root) or '..' in path.parts:
        raise ValueError
    backup.directory(path.parent)
    info = backup.checked(path,False)
    return portability.read(path,info).decode('utf-8-sig')


def canonical(name):
    return re.sub(r'[-_.]+','-',name).lower()


def python_versions(root, wanted, cancel):
    versions = {}
    remaining = MAX_METADATA
    for env in ('.venv','venv'):
        lib = root/env/'lib'
        # Windows installations normally use Lib. Avoid duplicate traversal there.
        candidates = [root/env/'Lib'/'site-packages']
        try:
            backup.directory(lib)
            with os.scandir(lib) as children:
                for child in children:
                    checkpoint(cancel)
                    remaining -= 1
                    if remaining < 0:
                        raise ValueError
                    if re.fullmatch(r'python[0-9]+\.[0-9]+',child.name):
                        candidates.append(Path(child.path)/'site-packages')
        except FileNotFoundError:
            pass
        for site in candidates:
            try:
                backup.directory(site)
                with os.scandir(site) as packages:
                    for item in packages:
                        checkpoint(cancel)
                        remaining -= 1
                        if remaining < 0:
                            raise ValueError
                        if not item.name.endswith('.dist-info'):
                            continue
                        name = canonical(item.name[:-10].rsplit('-',1)[0])
                        if name not in wanted:
                            continue
                        raw = metadata(root,Path(item.path)/'METADATA').split('\n\n',1)[0]
                        label = re.search(r'(?im)^Name:[ \t]*([a-z0-9_.-]+)\s*$',raw)
                        version = re.search(r'(?im)^Version:[ \t]*([^\s]+)',raw)
                        if not label or canonical(label[1]) != name or not version:
                            raise ValueError
                        versions.setdefault(name,set()).add(version[1])
            except FileNotFoundError:
                continue
    return versions


def version_matches(kind, spec, version):
    """Handle complete npm caret and tilde ranges without guessing partial or prerelease rules."""
    if kind == 'npm' and spec.startswith(('^','~')):
        numeric = r'(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}'
        if not all(re.fullmatch(numeric,s) for s in (spec[1:],version)):
            return None
        low = compatibility.release(spec[1:])
        actual = compatibility.release(version)
        if spec[0] == '~':
            fixed = 2
        elif low[0]:
            fixed = 1
        elif low[1]:
            fixed = 2
        else:
            fixed = 3
        return low <= actual and low[:fixed] == actual[:fixed]
    return compatibility.satisfies('Node.js' if kind == 'npm' else kind,spec,version)


def dependencies(root, declarations, cancel):
    requirements = []
    for declaration in declarations:
        kind, _, spec = declaration.partition(' · ')
        name, _, constraint = spec.partition(' ')
        requirements.append((declaration,kind,name,constraint))
    wanted = {canonical(name) for _,kind,name,_ in requirements if kind == 'Python'}
    try:
        python = python_versions(root,wanted,cancel) if wanted else {}
    except (OSError,ValueError):
        python = None
    results = []
    for label, kind, name, spec in requirements:
        checkpoint(cancel)
        try:
            if kind == 'npm':
                backup.valid_name(name)
                path = root/'node_modules'/name/'package.json'
                obj = json.loads(metadata(root,path))
                if not isinstance(obj,dict) or obj.get('name') != name:
                    raise ValueError
                versions = {obj.get('version')}
            elif kind == 'Python':
                if python is None:
                    raise ValueError
                versions = python.get(canonical(name),set())
            else:
                results.append(Finding(label,'Manual','Check this ecosystem using its native tools.'))
                continue
            if not versions:
                raise FileNotFoundError
            if len(versions) != 1:
                raise ValueError
            value = next(iter(versions))
            if not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,6}(?:\.[0-9]{1,6}){0,2}',value):
                raise ValueError
            ok = version_matches(kind,spec,value)
            state = 'Detected' if ok else 'Mismatch' if ok is False else 'Manual'
            results.append(Finding(label,state,'Local metadata version '+value))
        except FileNotFoundError:
            results.append(Finding(label,'Not detected','Check external environments or restore dependencies.'))
        except (OSError,ValueError,TypeError,RecursionError):
            results.append(Finding(label,'Manual','Ambiguous, unreadable or unsupported local metadata.'))
    return tuple(results)


def validate(archive, root, progress=lambda msg:None, cancel=None, *, plan=None, fingerprint=None, inventory=None):
    checkpoint(cancel)
    archive, root = Path(archive), Path(root)
    identity = backup.directory(root)
    if not root.name or any(p.casefold() == backup.VAULT.casefold() for p in root.parts):
        raise ValueError('Choose a restored project outside backup storage.')
    if plan is None:
        digest, declarations, files = importer.process(archive,progress,cancel,inventory=inventory)
    else:
        if archive != plan.archive or root != plan.target:
            raise ValueError('Import selection changed.')
        digest, declarations, files = plan.digest, plan.report, plan.files
    if fingerprint and fingerprint != digest:
        raise ValueError('The original ZIP changed. Select the intended package again from Storage.')
    matched, issues = compare(root,files,progress,cancel)
    progress('Checking local dependency metadata')
    evidence = dependencies(root,declarations.dependencies,cancel)
    checkpoint(cancel)
    if identity != backup.directory(root):
        raise ValueError('Project folder changed. Validate again.')
    return Report(archive,root,digest,datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  len(files),matched,issues,evidence,declarations,journal.discover(root,cancel),identity)


def save(report, folder):
    folder = Path(folder)
    backup.directory(folder)
    if folder.is_relative_to(report.root) or any(p.casefold()==backup.VAULT.casefold() for p in folder.parts):
        raise ValueError('Save outside the project and vault.')
    target = folder/f'Migration-validation-{uuid4().hex}.json'
    with target.open('x',encoding='utf8') as stream:
        json.dump(report.document(),stream,indent=2)
    return target
