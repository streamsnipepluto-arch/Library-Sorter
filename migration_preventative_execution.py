"""Apply one reviewed declaration change to a disposable, checksum-pinned migration."""
from collections import defaultdict
from dataclasses import dataclass, field, replace
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import tempfile
from uuid import uuid4

from duplicates import checkpoint
from migration_build_repair import Correction, read_source
import migration_import as importer
import migration_package as package
import migration_preventative as planner
import migration_prevention as prevention
import migration_validation as validation
import project_backup as backup


FILES = {'pins':'requirements.txt','lock':'package-lock.json'}


def eligible(step):
    return step.rule in FILES and step.priority=='Conflict' and not step.after


class Capture(prevention.Inventory):
    def __init__(self,name):
        super().__init__()
        self.name = name
        self.data = None

    def inspect(self,relative,folder,size,load):
        super().inspect(relative,folder,size,load)
        if relative.casefold()==self.name.casefold() and load:
            self.name,self.data = relative,load()


@dataclass(frozen=True)
class Input:
    archive: Path
    digest: str
    files: tuple
    protected: tuple
    step: planner.Step
    before: tuple
    name: str
    data: bytes = field(repr=False)
    restored: bool = False
    required: tuple = ()


def inspect(source,step,progress=lambda msg:None,cancel=None):
    checkpoint(cancel)
    if not eligible(step):
        raise ValueError('Select an independent Python pin or npm lock conflict.')
    if isinstance(source,importer.Plan):
        archive,digest = source.archive,source.digest
        protected = (source.target,)
    else:
        archive,digest = source.report.archive,source.report.digest
        protected = (source.report.root,source.folder) if source.folder else (source.report.root,)
    name = (step.scope+'/' if step.scope!='.' else '')+FILES[step.rule]
    importer.validate_name(name)
    inv = Capture(name)
    actual,_,files = importer.process(archive,progress,cancel,inventory=inv)
    if digest!=actual or not inv.data:
        raise ValueError('Migration changed or declaration unavailable. Refresh preflight.')
    forecast = prevention.assess(inv,digest,protected[0],cancel=cancel)
    if not any(s.findings==step.findings and s.scope==step.scope and s.rule==step.rule
               for s in planner.build(forecast).steps if eligible(s)):
        raise ValueError('Refresh the ZIP review and resolve prerequisite steps first.')
    if not isinstance(source,importer.Plan):
        matched,issues = validation.compare(source.report.root,files,progress,cancel)
        if issues or matched!=len(files):
            raise ValueError('Restored files changed. Validate the original migration again.')
    return Input(archive,digest,files,protected,step,forecast.rows,inv.name,inv.data,not isinstance(source,importer.Plan),
                 tuple(sorted(inv.npm.get(step.scope,{}).items())))


def choices(item):
    # Keep comments, markers, unrelated dependencies and exact line endings.
    pins = defaultdict(dict)
    lines = [line.decode('utf-8-sig' if i==0 else 'utf8') for i,line in enumerate(item.data.splitlines(True))]
    for i,line in enumerate(lines):
        if line.rstrip().endswith('\\'):
            raise ValueError('Review multiline requirements manually.')
        m = re.fullmatch(r'([a-zA-Z0-9_.-]+)\s*==\s*([0-9]{1,6}(?:\.[0-9]{1,6}){0,2})',line.strip())
        if m:
            name = re.sub('[-_.]+','-',m[1].lower())
            version = tuple(map(int,m[2].split('.')))
            version += (0,)*(3-len(version))
            pins[name].setdefault(version,[]).append(i)
    conflicts = [group for group in pins.values() if len(group)>1]
    if len(conflicts)!=1 or len(conflicts[0])>20:
        raise ValueError('Review complex pin conflicts in the source project.')
    return {lines[keep[0]].strip():{i for group in conflicts[0].values() if group!=keep for i in group}
            for keep in conflicts[0].values()}


@dataclass(frozen=True)
class Trial:
    item: Input
    change: Correction


def prepare(item,selection):
    if item.step.rule=='pins':
        remove = choices(item)[selection]
        lines = item.data.splitlines(True)
        data = b''.join(line for i,line in enumerate(lines) if i not in remove)
        if 0 in remove and item.data.startswith(b'\xef\xbb\xbf'):
            data = b'\xef\xbb\xbf'+data
        detail = 'Keep '+selection+'\nRemove these lines\n'+'\n'.join(ascii(lines[i]) for i in sorted(remove))
    elif item.step.rule=='lock':
        path = Path(selection)
        if path.name.casefold()!='package-lock.json':
            raise ValueError('Select a trusted package-lock.json.')
        data = read_source(path)
        def unique(pairs):
            obj = dict(pairs)
            if len(obj)!=len(pairs):
                raise ValueError('Duplicate keys in lockfile.')
            return obj
        obj = json.loads(data.decode('utf-8-sig'),object_pairs_hook=unique)
        if not isinstance(obj,dict) or obj.get('lockfileVersion') not in (2,3) or not isinstance(obj.get('packages'),dict):
            raise ValueError('Expected an npm v2 or v3 lockfile.')
        if '' in obj['packages']:
            root = obj['packages']['']
            deps = root.get('dependencies') if isinstance(root,dict) else None
            if not isinstance(deps,dict) or sorted(deps.items())!=list(item.required):
                raise ValueError('The root lock declarations differ from package.json.')
        detail = 'Replace the entire lockfile. Check sources and integrity fields.\n\nORIGINAL\n'+ascii(item.data.decode('utf8'))+'\n\nPROPOSED\n'+ascii(data.decode('utf8'))
    else:
        raise ValueError('Unsupported repair.')
    if not data.strip() or data==item.data or package.SIGNALS.search(data):
        raise ValueError('Choose a different, nonempty declaration without credential signals.')
    return Trial(item,Correction(item.name,sha256(item.data).hexdigest(),data,detail))


@dataclass(frozen=True)
class Result:
    trial: Trial
    after: tuple
    digest: str
    saved: Path | None = None
    receipt: str | None = None

    @property
    def removed(self):
        return tuple(f for f in self.trial.item.before if f not in self.after)

    @property
    def added(self):
        return tuple(f for f in self.after if f not in self.trial.item.before)

    @property
    def improved(self):
        return not self.added and all(f in self.removed for f in self.trial.item.step.findings)


def execute(trial,progress=lambda msg:None,cancel=None,*,approved=False,parent=None,passed=None,on_ready=None):
    item,change = trial.item,trial.change
    if approved is not True or not eligible(item.step) or change.relative!=item.name:
        raise ValueError('Approve a reviewed change first.')
    checkpoint(cancel)
    if parent is not None:
        if not passed or passed.trial!=trial or not passed.improved:
            raise ValueError('Complete a passing trial before saving.')
        parent = Path(parent)
        identity = backup.directory(parent)
        if any(parent.is_relative_to(p) for p in item.protected) or any(
                p.casefold()==backup.VAULT.casefold() for p in parent.parts):
            raise ValueError('Choose a folder outside the migration, prepared packages and vault.')
    if item.restored:
        matched,issues = validation.compare(item.protected[0],item.files,progress,cancel)
        if issues or matched!=len(item.files):
            raise ValueError('Restored copy changed. Refresh the plan.')
    with tempfile.TemporaryDirectory(dir=parent,prefix='ls-prevent-') as tmp:
        work = Path(tmp).resolve()
        if shutil.disk_usage(work).free<2*(sum(size for _,size,_ in item.files)+len(change.data)):
            raise ValueError('Insufficient space for a disposable copy and verification ZIP.')
        root = work/'project'
        root.mkdir()
        modes = {}
        importer.process(item.archive,progress,cancel,root,item,modes=modes)
        change.apply(root,cancel)
        expected = tuple((name,len(change.data),change.digest) if name==item.name else (name,size,digest)
                         for name,size,digest in item.files)
        local = package.portability.local(root,progress,cancel)
        plan = package.preview(local,progress,cancel)
        entries = tuple(replace(e,executable=modes[e.name]) for e in plan.entries if not e.reason)
        if sorted((e.name,e.size,e.digest) for e in entries)!=sorted(expected):
            raise ValueError('Repackaging would omit or alter other files. Review the source.')
        path = package.build(replace(plan,entries=entries),work,progress=progress,cancel=cancel)
        inv = prevention.Inventory()
        digest,_,files = importer.process(path,progress,cancel,inventory=inv)
        if sorted(files)!=sorted(expected):
            raise ValueError('Rebuilt ZIP failed comparison.')
        after = prevention.assess(inv,digest,root,cancel=cancel).rows
        result = Result(trial,after,digest)
        checkpoint(cancel)
        if parent is not None:
            if not result.improved or result.after!=passed.after or backup.directory(parent)!=identity:
                raise ValueError('Trial or destination changed. Review again.')
            target = parent/f'Preventative-{uuid4().hex}.zip'
            if backup.stream(path,cancel)!=digest:
                raise ValueError('Output changed during verification.')
            checkpoint(cancel)
            if on_ready:
                on_ready(target,result)
                checkpoint(cancel)
                if backup.directory(parent)!=identity:
                    raise ValueError('Destination changed during publication.')
            backup.publish(path,target)
            return replace(result,saved=target)
        return result
