"""Local Git families, branch ancestry and generated storage. Never fetch or prune."""
from collections import Counter
from functools import lru_cache
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import os
from pathlib import Path
import stat

import development_discovery as discovery
from duplicates import checkpoint
import github_reconciliation as git
import project_backup as backup
from workspace_consolidation import GENERATED, HOLD, VAULTS

IDLE_DAYS = 90
OUTPUTS = GENERATED | {'dist', 'build', 'target', 'coverage', '.cache'}


def run(path, *args):
    try:
        return git.run('git', ['-C',str(path),'-c','core.fsmonitor=false',
                               '-c','core.untrackedCache=false','-c','core.hooksPath='+os.devnull,
                               '-c','core.quotePath=false',*args])
    except git.Unavailable:
        raise ValueError(f'Git {args[0]} failed in {path}. Check Git, permissions and the registered paths.') from None


def registrations(host):
    raw = run(host,'worktree','list','--porcelain','-z')
    rows = []
    for block in raw.rstrip('\0').split('\0\0'):
        fields = {}
        for token in block.split('\0'):
            name,_,value = token.partition(' ')
            fields[name] = value
        if 'worktree' not in fields or 'bare' in fields:
            raise ValueError('Expected a registered non-bare checkout.')
        rows.append(fields)
    return rows


def common(path):
    backup.directory(path)
    marker = (path/'.git').lstat()
    backup.checked(path/'.git',stat.S_ISDIR(marker.st_mode))
    if Path(run(path,'rev-parse','--show-toplevel')) != path:
        raise ValueError('Unexpected checkout root.')
    folder = Path(run(path,'rev-parse','--path-format=absolute','--git-common-dir'))
    backup.directory(folder)
    return folder


@dataclass(frozen=True)
class Output:
    name: str
    size: int
    allocated: int | None
    count: int
    contents: tuple
    issue: str = ''
    repeated: int = 0


@lru_cache(maxsize=1)
def _allocation_api():
    import ctypes
    from ctypes import wintypes
    api = ctypes.WinDLL('kernel32',use_last_error=True).GetCompressedFileSizeW
    api.argtypes = [wintypes.LPCWSTR,ctypes.POINTER(wintypes.DWORD)]
    api.restype = wintypes.DWORD
    return api


def allocation(path, info):
    """File allocation is an estimate. Never assign shared hard links to one checkout."""
    if info.st_nlink != 1:
        return None
    if os.name != 'nt':
        return getattr(info,'st_blocks',0)*512 if hasattr(info,'st_blocks') else None
    import ctypes
    from ctypes import wintypes
    high = wintypes.DWORD()
    api = _allocation_api()
    ctypes.set_last_error(0)
    low = api(str(path),ctypes.byref(high))
    if low == 0xffffffff and ctypes.get_last_error():
        return None
    return (high.value << 32) | low


def outputs(path, progress, cancel):
    """Bound discovery and hashing, including nested packages. Never traverse links."""
    stack, results, seen = [path], [], 0
    while stack:
        folder = stack.pop()
        backup.directory(folder)
        for entry in folder.iterdir():
            checkpoint(cancel)
            seen += 1
            if seen > backup.LIMIT:
                raise ValueError('Generated scan limit reached.')
            if entry.name.casefold() == '.git':
                if folder != path:
                    raise ValueError('Nested Git project.')
                continue
            info = entry.lstat()
            if not stat.S_ISDIR(info.st_mode):
                backup.checked(entry,False)
                continue
            backup.checked(entry)
            if os.path.ismount(entry) or entry.name.casefold() in VAULTS or entry.name.startswith(HOLD):
                raise ValueError('Nested mount, vault or quarantine.')
            if entry.name not in OUTPUTS:
                stack.append(entry)
                continue
            name = entry.relative_to(path).as_posix()
            progress(f'Measuring {path.name} · {name}')
            try:
                dirs,files,_,blocked = backup.inventory(entry,lambda msg:None,cancel,())
                seen += len(dirs)+len(files)+len(blocked)
                if seen > backup.LIMIT:
                    raise ValueError('Generated scan limit reached.')
                sizes = []
                for f in files:
                    checkpoint(cancel)
                    target = entry/f.name
                    sizes.append(allocation(target,backup.checked(target,False)))
                issue = ''
                if blocked or any('.git' in n.casefold().split('/') for n in [*dirs,*(f.name for f in files)]):
                    issue = 'Links, protected entries or nested Git data'
                elif None in sizes:
                    issue = 'Shared files or allocation unavailable'
                elif not files:
                    issue = 'Empty folder'
                results.append(Output(name,sum(f.size for f in files),None if issue else sum(sizes),
                                      len(files),tuple((f.digest,f.size) for f in files),issue))
            except (ValueError,OSError) as exc:
                results.append(Output(name,0,None,0,(),str(exc)))
    return tuple(sorted(results,key=lambda x:x.name))


@dataclass(frozen=True)
class Branch:
    name: str
    tip: str
    merged: bool
    publication: str
    days: int


@dataclass(frozen=True)
class Checkout:
    path: Path
    role: str
    branch: str
    head: str
    refs: tuple
    changes: str
    generated: tuple
    blockers: tuple
    identity: tuple = ()


@dataclass(frozen=True)
class Family:
    host: Path
    origin: str
    base: str
    branches: tuple
    rows: tuple
    identity: tuple


def branches(host, base, now, cancel):
    data = run(host,'for-each-ref','--format=%(refname)%09%(objectname)%09%(committerdate:unix)',
               'refs/heads','refs/remotes/origin')
    local,remote = {},{}
    for line in data.splitlines():
        name,sha,stamp = line.split("\t")
        if name.startswith('refs/heads/'):
            local[name[11:]] = (sha,int(stamp or 0))
        else:
            remote[name.removeprefix('refs/remotes/origin/')] = sha
    if base and base not in local:
        raise ValueError('Selected local integration branch disappeared. Rescan.')
    if not base:
        base = next((k for k in ('main','master','develop') if k in local),'')
    merged = set(run(host,'for-each-ref','--merged='+local[base][0],
                     '--format=%(refname)','refs/heads').splitlines()) if base else set()
    result = []
    for name,(sha,stamp) in local.items():
        checkpoint(cancel)
        other = remote.get(name)
        status = 'No cached ref' if not other else 'Same tip'
        if other and other != sha:
            ahead,behind = map(int,run(host,'rev-list','--left-right','--count',sha+'...'+other).split())
            status = 'Diverged' if ahead and behind else 'Ahead' if ahead else 'Behind'
        result.append(Branch(name,sha,'refs/heads/'+name in merged,status,int((now-stamp)//86400)))
    return base,tuple(result)


def family(host, root, progress=lambda msg:None, cancel=None, *, base='', now=None):
    host,root = Path(host),Path(root)
    if root not in host.parents and host != root:
        raise ValueError('Host outside the chosen workspace.')
    directory = common(host)
    if directory != host/'.git':
        raise ValueError('Select a standard worktree host.')
    identity = backup.directory(directory)
    records = registrations(host)
    if Path(records[0]['worktree']) != host:
        raise ValueError('Git host path changed.')
    origin = git.identity(run(host,'remote','get-url','origin')) if 'origin' in run(host,'remote').splitlines() else ''
    base,heads = branches(host,base,now if now is not None else datetime.now(timezone.utc).timestamp(),cancel)
    by_name = {b.name:b for b in heads}
    shallow = run(host,'rev-parse','--is-shallow-repository') != 'false'
    rows = []
    for i,r in enumerate(records):
        checkpoint(cancel)
        path = Path(r['worktree'])
        ref,head = r.get('branch',''),r.get('HEAD','')
        name = ref.removeprefix('refs/heads/')
        role = 'Linked' if i else 'Host' if len(records)>1 else 'Independent'
        reasons = [] if i else ['Preserve repository root']
        if 'locked' in r:
            reasons.append('Locked')
        if 'prunable' in r:
            reasons.append('Prunable registration')
        if shallow:
            reasons.append('Shallow history')
        refs,generated,uid,changes = (),(),(),'Unchecked'
        if not name:
            reasons.append('Detached HEAD')
            if head and set(head) != {'0'}:
                refs = tuple(run(host,'for-each-ref','--contains='+head,'--format=%(refname)',
                                 'refs/heads','refs/remotes','refs/tags').splitlines())
        else:
            branch = by_name.get(name)
            if not branch or branch.tip != head:
                reasons.append('Unborn or changed branch')
            else:
                if not base or not branch.merged:
                    reasons.append('No confirmed merge into integration branch')
                if name in (base,'main','master','develop'):
                    reasons.append('Protected branch')
                if branch.publication != 'Same tip':
                    reasons.append(branch.publication)
        progress(f'Checking {path.name} · {i+1}/{len(records)}')
        try:
            if (root not in path.parents and root != path) or any(
                    p.casefold() in VAULTS or p.startswith(HOLD) for p in path.parts):
                raise ValueError('Outside selected workspace or protected storage')
            if common(path) != directory:
                raise ValueError('Different Git storage')
            uid = backup.directory(path)
            if i:
                admin = Path(run(path,'rev-parse','--absolute-git-dir'))
                backup.directory(admin)
                if admin.parent != directory/'worktrees' or backup.checked(admin/'gitdir',False).st_size>32768:
                    raise ValueError('Unexpected worktree administration path')
                pointer = Path((admin/'gitdir').read_text(encoding='utf-8').rstrip('\r\n'))
                if not pointer.is_absolute():
                    pointer = Path(os.path.abspath(admin/pointer))
                if pointer != path/'.git':
                    raise ValueError('Mismatched worktree registration')
                if (admin/'config.worktree').exists():
                    reasons.append('Private Git configuration')
            if i == 0:
                admin = directory
            if any((admin/n).exists() for n in ('MERGE_HEAD','rebase-merge','rebase-apply','CHERRY_PICK_HEAD',
                    'index.lock','BISECT_START','sequencer','REVERT_HEAD','refs/worktree','modules')):
                reasons.append('Git operation or private Git data')
            changes = run(path,'status','--porcelain=v1','-z','--untracked-files=all','--ignore-submodules=none')
            if changes:
                reasons.append('Local edits or untracked files')
            changes = 'Changes' if changes else 'Clean'
            if (path/'.gitmodules').exists():
                reasons.append('Submodule configuration')
            generated = outputs(path,progress,cancel)
            if generated:
                reasons.append('Review generated folders first')
            if run(path,'ls-files','--others','--ignored','--exclude-standard','-z'):
                reasons.append('Ignored files present')
        except (ValueError,OSError) as exc:
            reasons.append(str(exc))
            uid = ()
        rows.append(Checkout(path,role,name,head,refs,changes,generated,tuple(reasons),uid))
    return Family(host,origin,base,heads,tuple(rows),identity)


def repeated(groups):
    counts = Counter()
    for group in groups:
        for row in group.rows:
            counts.update({key for output in row.generated for key in output.contents})
    return tuple(replace(g,rows=tuple(replace(row,generated=tuple(
        replace(o,repeated=sum(size for digest,size in o.contents if counts[digest,size]>1))
        for o in row.generated)) for row in g.rows)) for g in groups)


def scan(root, progress=lambda msg:None, cancel=None):
    root = Path(root)
    backup.directory(root)
    if any(p.casefold() in VAULTS or p.startswith(HOLD) for p in root.parts):
        raise ValueError('Choose a workspace outside backups and quarantine.')
    inventory = discovery.discover(root,progress,cancel)
    notes = [f'{reason} · {count}' for reason,count in inventory.skipped]
    if inventory.truncated:
        raise ValueError('Discovery incomplete. Choose a smaller parent.')
    groups,visited = [],set()
    for project in inventory.projects:
        checkpoint(cancel)
        if project.kind != 'Git marker' or project.path in visited:
            continue
        try:
            host = common(project.path).parent
            if host in visited:
                continue
            group = family(host,root,progress,cancel)
            groups.append(group)
            visited.update(row.path for row in group.rows)
        except (ValueError,OSError) as exc:
            notes.append(f'{project.path} · {exc}')
    return repeated(groups),tuple(notes)


def storage(group):
    """Count extra logical payload across checkouts, keeping one checkout's occurrences."""
    logical = 0
    largest = Counter()
    for row in group.rows:
        occurrences = Counter(key for o in row.generated for key in o.contents)
        largest |= occurrences
        logical += sum(o.size for o in row.generated)
    return logical, logical-sum(size*n for (_,size),n in largest.items())
