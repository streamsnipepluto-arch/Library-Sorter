"""Local npm environment evidence and exact, checkout-bound recovery."""
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import tempfile

from duplicates import checkpoint
from migration_import import publish
import project_backup as backup
import worktree_actions as actions
import worktree_review as review

LOCK = 'package-lock.json'
MODULES = 'node_modules'
OTHER = ('yarn.lock','pnpm-lock.yaml','bun.lock','bun.lockb','npm-shrinkwrap.json')
REPORTS = 'Dependency environments'


def digest(value):
    return sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def runtime(cancel):
    # Read the executable as data. Never start Node from a project or load NODE_OPTIONS.
    binary = shutil.which('node')
    if not binary or not Path(binary).is_absolute():
        return ''
    path = Path(binary).resolve(strict=True)
    backup.directory(path.parent)
    backup.checked(path,False)
    return digest((platform.system(),platform.machine(),backup.stream(path,cancel)))


def read(path,limit=16*1024*1024):
    if backup.checked(path,False).st_size > limit:
        raise ValueError('Dependency metadata exceeds scan limit.')
    with path.open('rb') as handle:
        raw = handle.read(limit+1)
    if len(raw)>limit:
        raise ValueError('Dependency metadata grew during review.')
    return raw


def document(raw):
    data = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(data,dict):
        raise ValueError('Expected a JSON object.')
    return data


def packages(lock):
    records = lock.get('packages')
    if lock.get('lockfileVersion') not in (2,3) or not isinstance(records,dict):
        raise ValueError('Requires npm lockfile v2 or v3.')
    result = {}
    for name,meta in records.items():
        if not name:
            continue
        backup.valid_name(name)
        if (not name.startswith('node_modules/') or meta.get('link') or
                not isinstance(meta.get('version'),str) or
                not str(meta.get('resolved','')).startswith('https://') or
                not isinstance(meta.get('integrity'),str) or not meta['integrity']):
            raise ValueError('Local, linked or unpinned packages require manual review.')
        result[name] = (meta['version'],meta['integrity'])
    return result


@dataclass(frozen=True)
class Environment:
    row: review.Checkout
    days: int
    output: object
    lock: str = ''
    versions: tuple = ()
    key: str = ''
    issue: str = ''

    def dormant(self,days):
        return bool(self.output and not self.issue and self.row.role=='Linked' and self.days>=days)


def inspect(group,row,node,cancel=None):
    age = next((b.days for b in group.branches if b.name==row.branch),-1)
    output = next((o for o in row.generated if o.name==MODULES),None)
    path = row.path
    lock,key,versions = '','',()
    try:
        if not row.identity or backup.directory(path)!=row.identity:
            raise ValueError('Checkout unavailable or changed.')
        other = [n for n in OTHER if os.path.lexists(path/n)]
        if other:
            raise ValueError('Manual review of '+', '.join(other)+(' and '+LOCK if os.path.lexists(path/LOCK) else ''))
        if not os.path.lexists(path/LOCK):
            raise ValueError('No root npm lockfile. Rebuild manually.')
        raw = read(path/LOCK)
        lock = sha256(raw).hexdigest()
        data = document(raw)
        deps = packages(data)
        versions = tuple(sorted(deps.items()))
        manifest = read(path/'package.json',1024*1024)
        project = document(manifest)
        if project.get('workspaces') or project.get('packageManager','npm').split('@')[0]!='npm':
            raise ValueError('Workspace or other package manager. Review manually.')
        root = data['packages'].get('')
        if not isinstance(root,dict) or not deps:
            raise ValueError('Missing root or package records.')
        for field in ('dependencies','devDependencies','optionalDependencies','peerDependencies'):
            if project.get(field,{})!=root.get(field,{}):
                raise ValueError('Manifest and lockfile disagree.')
        if not node:
            raise ValueError('Node executable unavailable. Check PATH.')
        config = {n:sha256(read(path/n,1024*1024)).hexdigest()
                  for n in ('.npmrc','.node-version','.nvmrc') if os.path.lexists(path/n)}
        key = digest((node,lock,sha256(manifest).hexdigest(),config))
        if not row.branch or row.changes!='Clean' or 'Locked' in row.blockers:
            raise ValueError('Requires a clean, unlocked branch checkout.')
        if output:
            if output.issue:
                raise ValueError(output.issue)
            backup.directory(path/MODULES)
            installed = packages(document(read(path/MODULES/'.package-lock.json')))
            if (not installed or any(deps.get(n)!=v for n,v in installed.items()) or
                    any(n not in installed and not data['packages'][n].get('optional') for n in deps)):
                raise ValueError('Installed package records differ from the lockfile.')
            for name,(version,_) in installed.items():
                checkpoint(cancel)
                backup.directory(path/name)
                if document(read(path/name/'package.json',1024*1024)).get('version')!=version:
                    raise ValueError('Installed package version mismatch.')
            actions.validate_output(row,MODULES)
        elif os.path.lexists(path/MODULES):
            raise ValueError('Unmeasured dependency folder.')
        else:
            actions.validate_checkout(row)
            if review.run(path,'ls-files','--cached','-z','--',MODULES) or not review.run(path,'check-ignore','--',MODULES+'/probe'):
                raise ValueError('Tracked dependencies.')
        return Environment(row,age,output,lock,versions,key)
    except (OSError,ValueError,AttributeError,TypeError,RecursionError) as exc:
        message = str(exc) if isinstance(exc,ValueError) and not isinstance(exc,UnicodeError) else 'Unreadable dependency metadata.'
        return Environment(row,age,output,lock,versions,key,message)


def scan(group,progress,cancel):
    try:
        node = runtime(cancel)
    except (ValueError,OSError):
        node = ''
    rows = []
    for row in group.rows:
        checkpoint(cancel)
        progress('Comparing npm inputs · '+row.path.name)
        rows.append(inspect(group,row,node,cancel))
    return rows


def compare(a,b):
    left,right = dict(a.versions),dict(b.versions)
    if not left or not right:
        return ['Package comparison unavailable.']
    lines = []
    for name in sorted(left.keys()|right.keys()):
        x,y = left.get(name),right.get(name)
        if x!=y:
            change = 'integrity differs' if x and y and x[0]==y[0] else (
                (x[0] if x else 'absent')+' → '+(y[0] if y else 'absent'))
            lines.append(name+' · '+change)
    return [f'{len(lines):,} package differences',*lines[:100]]


def binding(group,item):
    row = item.row
    return digest((str(group.host),group.identity,str(row.path),row.identity,row.head,row.branch,item.key))


def record_path(directory,group,item):
    return Path(directory)/REPORTS/(binding(group,item)+'.json')


def guard(group,item,cancel):
    checkpoint(cancel)
    if item.issue or not item.key or inspect(group,item.row,runtime(cancel),cancel)!=item:
        raise ValueError('Environment inputs changed or unsupported. Rescan.')


def remember(directory,plan,item,index,progress,cancel):
    if directory==plan.snapshot.source or plan.snapshot.source in directory.parents:
        raise ValueError('Choose a report directory outside dependencies.')
    if plan.row!=item.row or plan.output!=MODULES or not item.output:
        raise ValueError('Wrong environment plan.')
    guard(plan.group,item,cancel)
    actions.check_backup(plan,index,progress,cancel)
    backup.directory(directory)
    folder = backup.folder_at(directory,REPORTS)
    target = record_path(directory,plan.group,item)
    payload = [target.stem,str(index)]
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        part = Path(temp)/'record'
        backup.write_file(part,lambda out:out.write(json.dumps([payload,digest(payload)]).encode()))
        os.replace(part,target)
    return index


def lookup(directory,group,item):
    path = record_path(directory,group,item)
    backup.directory(path.parent)
    try:
        (key,name),checksum = json.loads(read(path,65536))
        if key!=path.stem or not isinstance(name,str) or checksum!=digest([key,name]):
            raise ValueError
        return Path(name)
    except (ValueError,TypeError,RecursionError):
        raise ValueError('Invalid cache reference. Review the full backup dashboard.') from None


def reconstruct(root,group,item,directory,index,progress,cancel):
    if item.output or lookup(directory,group,item)!=index:
        raise ValueError('Cache selection changed or folder already exists.')
    target = item.row.path/MODULES
    actions.current(root,group,item.row,progress,cancel)
    guard(group,item,cancel)
    source,_,_ = backup.read_index(index,cancel)
    if source!=str(target):
        raise ValueError('Wrong cache source.')
    # Keep staging outside the worktree so Git can repeat its clean-tree check.
    with tempfile.TemporaryDirectory(dir=item.row.path.parent,prefix='.rebuild-') as tmp:
        stage = backup.restore(index,Path(tmp),progress,cancel)
        actions.current(root,group,item.row,progress,cancel)
        guard(group,item,cancel)
        checkpoint(cancel)
        publish(stage,target)
    return target


def free(path):
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


def movement(start,end):
    return 'unknown' if start is None or end is None else f'{end-start:+,} B'
