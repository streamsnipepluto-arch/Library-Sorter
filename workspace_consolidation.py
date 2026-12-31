"""Review trusted local projects. Quarantine only by exclusive, reversible sibling rename."""
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
from functools import cached_property
import json
import os
from pathlib import Path
import stat
from uuid import uuid4

import backup_dashboard
import development_discovery as discovery
from duplicates import checkpoint
import github_reconciliation as git
from migration_import import publish
import project_backup as backup

HOLD = '.library-sorter-hold-'
RECEIPTS = 'Workspace receipts'
INPUTS = {'package.json', 'package-lock.json', 'pnpm-lock.yaml', 'yarn.lock',
          'pyproject.toml', 'requirements.txt', 'poetry.lock', 'uv.lock', 'Pipfile.lock'}
GENERATED = set(backup.GENERATED) | {'venv', '.turbo', '.gradle', '.nuxt'}
VAULTS = {v.casefold() for v in backup.VAULTS}


@dataclass(frozen=True)
class Project:
    path: Path
    identity: tuple
    kind: str
    repo: str
    branch: str
    head: str
    refs: tuple
    evidence: tuple
    blockers: tuple
    files: dict
    generated: tuple
    newest: int

    @cached_property
    def key(self):
        if self.repo:
            return ('origin', self.repo)
        if self.files and self.kind == 'Project':
            return ('tree', sha256(json.dumps(sorted(self.files.items())).encode()).hexdigest())
        return ('path', str(self.path))


@dataclass(frozen=True)
class Comparison:
    candidate: Project
    primary: Project
    unique: tuple
    modified: tuple
    missing: tuple
    shared_bytes: int
    blockers: tuple


def git_info(path, cancel):
    def run(*args):
        checkpoint(cancel)
        return git.run('git', ['-C',str(path),'-c','core.fsmonitor=false',*args])

    finding = git.inspect(path, None, {}, cancel)
    common = Path(run('rev-parse','--path-format=absolute','--git-common-dir'))
    gitdir = Path(run('rev-parse','--absolute-git-dir'))
    kind = 'Independent clone'
    issues = []
    if gitdir != common:
        kind = 'Linked worktree'
    elif gitdir != path/'.git' or not stat.S_ISDIR((path/'.git').lstat().st_mode):
        kind = 'External Git directory'
    elif run('worktree','list','--porcelain','-z').count('\0\0') > 1:
        kind = 'Worktree host'
    if kind != 'Independent clone':
        issues.append(kind)
    if not finding.repo:
        issues.append('No recognized GitHub origin')
    if finding.work != 'No changes seen':
        issues.append(finding.work)
    if finding.state != 'Same tip':
        issues.append(finding.state)
    branch = run('branch','--show-current')
    head = run('rev-parse','--verify','HEAD') if branch else ''
    refs = tuple(run('for-each-ref','--format=%(refname) %(objectname)').splitlines())
    if any(r.startswith('refs/stash ') for r in refs):
        issues.append('Local stash')
    if run('rev-parse','--is-shallow-repository') != 'false':
        issues.append('Shallow history')
    if any((path/'.git'/name).exists() for name in (
            'objects/info/alternates','modules','MERGE_HEAD','rebase-apply','rebase-merge',
            'index.lock','CHERRY_PICK_HEAD','BISECT_START','sequencer','worktrees')):
        issues.append('Shared storage, submodules or Git operation')
    if (path/'.gitmodules').exists():
        issues.append('Submodule configuration')
    return (kind, finding.repo, branch, head, refs,
            (finding.work, finding.state, *finding.details), issues)


def inspect(path, progress, cancel):
    identity = backup.directory(path)
    issues, generated, files = [], [], {}
    kind, repo, branch, head, refs, evidence = 'Project', '', '', '', (), ()
    try:
        (path/'.git').lstat()
    except FileNotFoundError:
        pass
    else:
        try:
            kind, repo, branch, head, refs, evidence, flags = git_info(path, cancel)
            issues.extend(flags)
        except (git.Unavailable, ValueError, OSError):
            kind = 'Git unchecked'
            issues.append('Git inspection failed or unborn branch')
    if backup.parent_workspace(path):
        issues.append('Inside another workspace')
    stack, budget, seen = [path], backup.LIMIT, 0
    modified_inputs = {}
    newest = 0
    while stack:
        folder = stack.pop()
        backup.directory(folder)
        for entry in folder.iterdir():
            checkpoint(cancel)
            seen += 1
            if seen > backup.LIMIT:
                raise ValueError('Project entry limit reached')
            if seen % 500 == 0:
                progress(f'Comparing {path.name} · {seen:,} entries')
            name = entry.relative_to(path).as_posix()
            backup.valid_name(name)
            if entry.name.casefold() == '.git':
                if folder != path or entry.name != '.git':
                    issues.append('Nested or ambiguous Git marker')
                continue
            info = entry.lstat()
            if stat.S_ISDIR(info.st_mode):
                backup.checked(entry)
                if entry.name.casefold() in VAULTS or entry.name.startswith(HOLD) or os.path.ismount(entry):
                    raise ValueError('Nested vault, quarantine or mount')
                if entry.name in GENERATED:
                    size, count, unknown = backup.estimate(entry, progress, cancel, budget)
                    budget -= count
                    generated.append((name, size, count, unknown, info.st_mtime_ns))
                    if unknown:
                        issues.append('Incomplete generated-folder estimate')
                else:
                    stack.append(entry)
            else:
                backup.checked(entry, False)
                if entry.name in INPUTS:
                    modified_inputs[folder] = max(info.st_mtime_ns, modified_inputs.get(folder,0))
                files[name] = (backup.stream(entry, cancel), info.st_size, stat.S_IMODE(info.st_mode))
                newest = max(newest, info.st_mtime_ns)
    generated = [(name,size,count,unknown,modified_inputs.get((path/name).parent,0)>mtime)
                 for name,size,count,unknown,mtime in generated]
    if not files:
        issues.append('No comparable files')
    return Project(path, identity, kind, repo, branch, head, refs, evidence,
                   tuple(dict.fromkeys(issues)), files, tuple(sorted(generated)), newest)


def scan(root, progress=lambda msg: None, cancel=None):
    root = Path(root)
    backup.directory(root)
    if any(p.casefold().startswith(HOLD) or p.casefold() in VAULTS for p in root.parts):
        raise ValueError('Choose a workspace outside quarantine and backup storage.')
    inventory = discovery.discover(root, progress, cancel)
    groups, warnings = defaultdict(list), []
    if inventory.truncated:
        warnings.append('Discovery limit reached. Scan a smaller folder.')
    warnings.extend(f'{reason} · {n}' for reason,n in inventory.skipped)
    for item in inventory.projects:
        if item.kind not in ('Git marker', 'Project'):
            continue
        progress(f'Reviewing {item.path}')
        try:
            project = inspect(item.path, progress, cancel)
        except (OSError, ValueError) as exc:
            warnings.append(f'{item.path} · {exc}')
            continue
        if item.parent or inventory.truncated or item.path == root:
            project = replace(project, blockers=project.blockers+('Nested project, scan root or partial scan',))
        groups[project.key].append(project)
    # A suggestion only. The user can designate a different primary before reviewing a pair.
    def rank(p):
        return (p.kind != 'Worktree host', p.kind in ('Linked worktree','External Git directory'), p.branch not in ('main','master'),
                -p.newest, len(p.path.parts), str(p.path))
    return tuple(tuple(sorted(group,key=rank)) for group in groups.values()), tuple(warnings)


def compare(candidate, primary):
    a, b = candidate.files, primary.files
    unique = tuple(sorted(a.keys()-b.keys()))
    missing = tuple(sorted(b.keys()-a.keys()))
    modified = tuple(sorted(k for k in a.keys() & b.keys() if a[k] != b[k]))
    shared = sum(v[1] for k,v in a.items() if b.get(k) == v)
    flags = list(candidate.blockers)
    if primary.blockers:
        flags.append('Primary needs review: '+', '.join(primary.blockers))
    if candidate.key != primary.key or candidate.identity == primary.identity or any(
            x.path in y.path.parents for x,y in ((candidate,primary),(primary,candidate))):
        flags.append('Unrelated, overlapping or identical location')
    if (candidate.branch,candidate.head,candidate.refs) != (primary.branch,primary.head,primary.refs):
        flags.append('Different branch, commit or Git refs')
    if unique or missing or modified:
        flags.append('Workspace files differ')
    return Comparison(candidate, primary, unique, modified, missing, shared, tuple(flags))


def full_tree(path, progress, cancel):
    folders, files, _, blockers = backup.inventory(path, progress, cancel, ())
    if blockers or not files:
        raise ValueError('Incomplete tree or unsupported entry. Preserve this folder.')
    for name in folders:
        if (name.split('/')[-1].casefold() == '.git' and name != '.git') or any(
                part.startswith(HOLD) for part in name.split('/')):
            raise ValueError('Nested Git or quarantine folder.')
    for f in files:
        if f.name.split('/')[-1].casefold() == '.git' or backup.checked(path/f.name,False).st_nlink != 1:
            raise ValueError('External Git marker or hard link. Keep this project.')
    return folders, files


def fingerprint(tree):
    folders, files = tree
    return sha256(json.dumps([folders, [vars(f) for f in files]], sort_keys=True).encode()).hexdigest()


def work(tree):
    folders, files = tree
    return ([n for n in folders if n.split('/')[0] != '.git'],
            [(f.name,f.digest,f.size,f.mode) for f in files if f.name.split('/')[0] != '.git'])


@dataclass(frozen=True)
class Plan:
    pair: Comparison
    index: Path
    vault_id: tuple
    digest: str
    count: int
    size: int


def verify(pair, location, progress=lambda msg: None, cancel=None, *, pinned=None):
    """Rebuild both workspaces, including generated output. Check every backup object."""
    if pair.blockers or compare(pair.candidate,pair.primary) != pair:
        raise ValueError('Resolve project differences before quarantine.')
    a, b = pair.candidate, pair.primary
    vault = Path(location)
    if vault.name == backup.SOURCE_VAULT:
        raise ValueError('Choose a full project vault. Source-only snapshots omit files.')
    if vault.name != backup.VAULT:
        vault /= backup.VAULT
    for project in (a,b):
        path = project.path
        if (path == Path.cwd() or path in Path.cwd().parents or path in Path(__file__).resolve().parents
                or path in vault.parents or vault in path.parents or path == vault or os.path.ismount(path)
                or any(p.startswith(HOLD) or p.casefold() in VAULTS for p in path.parts)):
            raise ValueError('Active, mounted, quarantined or overlapping project.')
        if inspect(path, progress, cancel) != project:
            raise ValueError('Workspace changed. Scan again.')
    try:
        vault_id = backup.directory(vault)
        backup.directory(vault/'snapshots')
    except OSError as exc:
        raise ValueError('Full backup vault unavailable. Reconnect the drive or create a Full project backup.') from exc
    tree = full_tree(a.path, progress, cancel)
    if work(tree) != work(full_tree(b.path,progress,cancel)):
        raise ValueError('Complete working trees differ, including generated files or empty folders.')
    folders, files = tree
    indices = [pinned] if pinned else sorted((vault/'snapshots').iterdir(),reverse=True)
    for index in indices:
        checkpoint(cancel)
        if index.parent != vault/'snapshots' or not backup_dashboard.timestamp(index):
            continue
        try:
            source, dirs, records = backup.read_index(index,cancel)
        except (OSError,ValueError):
            continue
        if source != str(a.path) or tuple(dirs) != folders or tuple(records) != files:
            continue
        for n,f in enumerate({f.digest:f for f in files}.values()):
            checkpoint(cancel)
            if n % 100 == 0:
                progress(f'Verifying full backup · {n+1:,} objects')
            if not backup.available(vault,f,cancel):
                raise ValueError('Missing backup object. Keep this folder.')
        return Plan(pair,index,vault_id,fingerprint(tree),len(files),sum(f.size for f in files))
    raise ValueError('No matching full snapshot at this path. Create a current Full project backup first.')


@dataclass(frozen=True)
class Receipt:
    record: Path
    original: Path
    held: Path
    identity: tuple
    digest: str
    primary: Path
    index: Path
    created: str


def read_receipt(directory, record):
    directory, record = Path(directory), Path(record)
    if record.parent != directory/RECEIPTS:
        raise ValueError('Choose an original local workspace receipt.')
    backup.directory(record.parent)
    if backup.checked(record,False).st_size > 1024*1024:
        raise ValueError('Oversized receipt.')
    raw = record.read_bytes()
    if record.name != sha256(raw).hexdigest()+'.json':
        raise ValueError('Damaged receipt.')
    data = json.loads(raw)
    if (not isinstance(data,dict) or not isinstance(data.get('created'),str)
            or not isinstance(data.get('digest'),str) or not isinstance(data.get('identity'),list)):
        raise ValueError('Invalid receipt fields.')
    original, held = Path(data['original']), Path(data['held'])
    if (not original.is_absolute() or original.parent != held.parent or not original.name
            or '..' in original.parts or held.name != HOLD+data['token'] or len(data['token']) != 32
            or not all(c in '0123456789abcdef' for c in data['token'])):
        raise ValueError('Invalid receipt paths.')
    backup.valid_name(original.name)
    return Receipt(record,original,held,tuple(data['identity']),data['digest'],Path(data['primary']),
                   Path(data['index']),data['created'])


def receipts(directory):
    folder = Path(directory)/RECEIPTS
    try:
        backup.directory(folder)
    except FileNotFoundError:
        return [], []
    entries, errors = [], []
    for record in folder.glob('*.json'):
        try:
            entries.append(read_receipt(directory,record))
        except (OSError,ValueError,TypeError,KeyError) as exc:
            errors.append(f'{record.name} · {exc}')
    return sorted(entries,key=lambda r:r.created,reverse=True), errors


def state(receipt):
    try:
        backup.directory(receipt.original.parent)
        if os.path.lexists(receipt.held):
            if backup.directory(receipt.held) != receipt.identity:
                return 'Identity mismatch'
            return 'Conflict' if os.path.lexists(receipt.original) else 'Quarantined'
        if backup.directory(receipt.original) == receipt.identity:
            return 'Original in place'
    except (OSError,ValueError):
        pass
    return 'Missing or offline'


def quarantine(plan, directory, progress=lambda msg: None, cancel=None):
    a, b = plan.pair.candidate, plan.pair.primary
    directory = Path(directory)
    backup.directory(directory)
    if any(p.path == directory or p.path in directory.parents for p in (a,b)):
        raise ValueError('Receipts must stay outside both projects.')
    vault = plan.index.parent.parent
    if backup.directory(vault) != plan.vault_id:
        raise ValueError('Backup drive changed.')
    folder = backup.folder_at(directory,RECEIPTS)
    with backup.writer(folder), backup.writer(vault):
        if verify(plan.pair,vault,progress,cancel,pinned=plan.index) != plan:
            raise ValueError('Backup or project changed. Scan again.')
        token = uuid4().hex
        held = a.path.with_name(HOLD+token)
        data = dict(token=token,original=str(a.path),held=str(held),identity=a.identity,
                    digest=plan.digest,primary=str(b.path),index=str(plan.index),
                    created=datetime.now(timezone.utc).isoformat(timespec='seconds'))
        raw = json.dumps(data,sort_keys=True).encode()
        record = folder/(sha256(raw).hexdigest()+'.json')
        backup.write_file(record,lambda f:f.write(raw))
        receipt = read_receipt(directory,record)
        final = full_tree(a.path,progress,cancel)
        if (fingerprint(final) != plan.digest or work(full_tree(b.path,progress,cancel)) != work(final)
                or backup.directory(b.path) != b.identity or backup.directory(a.path) != a.identity
                or backup.directory(vault) != plan.vault_id):
            raise ValueError('Workspace changed before move. Scan again.')
        checkpoint(cancel)
        publish(a.path,held)
    return receipt


def restore(directory, receipt, progress=lambda msg: None, cancel=None):
    with backup.writer(Path(directory)/RECEIPTS):
        return _restore(directory, receipt, progress, cancel)


def _restore(directory, receipt, progress, cancel):
    if read_receipt(directory,receipt.record) != receipt or state(receipt) != 'Quarantined':
        raise ValueError('Receipt changed, folder unavailable or original path occupied.')
    if fingerprint(full_tree(receipt.held,progress,cancel)) != receipt.digest:
        raise ValueError('Quarantined contents changed. Preserve both copies for review.')
    checkpoint(cancel)
    if backup.directory(receipt.held) != receipt.identity:
        raise ValueError('Quarantine folder changed.')
    publish(receipt.held,receipt.original)
    return receipt.original
