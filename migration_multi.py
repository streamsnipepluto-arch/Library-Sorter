"""Provision locked package assets beside a restored project, without invoking build tools."""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
import urllib.request
from uuid import uuid4
import xml.etree.ElementTree as ET
import zipfile

from duplicates import checkpoint
import migration_environment as setup
import migration_import as importer
import migration_locks as locks
import project_backup as backup

MAX_FILE = 256*1024**2
MAX_TOTAL = 2*1024**3
MAX_ENTRIES = 50000
OUTPUT = {'NuGet':'feed','Cargo':'vendor'}


@dataclass(frozen=True)
class Plan:
    report: setup.validation.Report
    lock: str
    manager: str
    packages: tuple
    target: Path
    identity: tuple
    local: Path | None

    @property
    def source(self):
        return str(self.local) if self.local else locks.REGISTRY.get(self.manager,'registry.npmjs.org')


def choices(plan):
    return tuple((s.scope+'/' if s.scope!='.' else '')+name for s in plan.steps
                 for name in s.evidence if name in locks.MANAGERS and s.state=='Prepare')


class Inventory(setup.Inventory):
    def __init__(self,lock):
        super().__init__()
        self.lock = lock.casefold()
        self.folder,_,self.leaf = self.lock.rpartition('/')
        self.text = {}

    def inspect(self,relative,folder,size,load):
        name = relative.casefold()
        parent,_,leaf = name.rpartition('/')
        if parent==self.folder and (name==self.lock or
                (self.leaf=='cargo.lock' and leaf=='cargo.toml') or
                (self.leaf=='packages.lock.json' and leaf.endswith('.csproj')) or
                (locks.MANAGERS.get(self.leaf) in locks.NODE and leaf=='package.json')):
            if not load or size>setup.portability.FILE_LIMIT or len(self.text)>=2:
                raise ValueError('Choose one manifest and lockfile of up to 256 KiB each per component.')
            self.text[name] = load().decode('utf-8-sig')
        super().inspect(relative,folder,size,load)


def preview(previous,lock,parent,local=None,progress=lambda msg:None,cancel=None):
    if previous.holds:
        raise ValueError('Resolve environment holds first.')
    inventory = Inventory(lock)
    fresh = setup.build(previous.report,progress,cancel,inventory=inventory)
    if fresh.holds or lock not in choices(fresh):
        raise ValueError('Validate a clean copy and choose an adjacent supported lockfile.')
    parent = Path(parent)
    identity = backup.directory(parent)
    if parent.is_relative_to(fresh.report.root) or any(x.casefold()==backup.VAULT.casefold() for x in parent.parts):
        raise ValueError('Choose external private storage outside the project and backup vault.')
    manager = locks.MANAGERS[lock.split('/')[-1]]
    text = inventory.text.pop(lock.casefold())
    if len(inventory.text)!=1:
        raise ValueError('Choose one adjacent manifest and lockfile.')
    packages = locks.parse(manager,text,next(iter(inventory.text.values())))
    if local is not None:
        local = Path(local)
        backup.directory(local)
        for item in packages:
            checkpoint(cancel)
            if backup.checked(local/item.filename(manager),False).st_size>MAX_FILE:
                raise ValueError('Package exceeds 256 MiB.')
    return Plan(fresh.report,lock,manager,packages,parent/(manager+'-'+uuid4().hex[:12]),identity,local)


def recheck(plan,progress,cancel):
    fresh = preview(setup.Plan(plan.report,()),plan.lock,plan.target.parent,plan.local,progress,cancel)
    if (fresh.identity!=plan.identity or fresh.manager!=plan.manager or fresh.packages!=plan.packages
            or plan.target.exists()):
        raise ValueError('Provisioning evidence or destination changed. Start again.')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError('Registry redirect declined. Use trusted local files.')


def copy(stream,path,cancel,budget,limit,algorithm='sha256'):
    digest = hashlib.new(algorithm)
    with path.open('xb') as out:
        while True:
            checkpoint(cancel)
            data = stream.read(1024*1024)
            if not data:
                break
            limit -= len(data)
            budget[0] -= len(data)
            if limit<0 or budget[0]<0:
                raise ValueError('Package size limit reached.')
            digest.update(data)
            out.write(data)
    return digest.hexdigest()


def fetch(plan,item,path,cancel,budget):
    if plan.local:
        backup.directory(plan.local)
        src = plan.local/item.filename(plan.manager)
        backup.checked(src,False)
        stream = src.open('rb')
    else:
        stream = urllib.request.build_opener(NoRedirect()).open(item.url(plan.manager),timeout=20)
    with stream:
        digest = copy(stream,path,cancel,budget,MAX_FILE,'sha256' if plan.manager=='Cargo' else 'sha512')
    if digest!=item.digest:
        raise ValueError(f'Lockfile checksum mismatch for {item.name}. Nothing published.')


def nuget(path,item):
    with zipfile.ZipFile(path) as archive:
        entries = [x for x in archive.infolist() if x.filename.lower().endswith('.nuspec') and '/' not in x.filename]
        if len(entries)!=1 or entries[0].file_size>setup.portability.FILE_LIMIT:
            raise ValueError('Expected one bounded NuGet manifest.')
        raw = archive.read(entries[0])
        if b'<!DOCTYPE' in raw or b'\0' in raw:
            raise ValueError('Unsupported NuGet XML.')
        metadata = ET.fromstring(raw).find('{*}metadata')
        if (metadata is None or metadata.findtext('{*}id','').casefold()!=item.name.casefold()
                or metadata.findtext('{*}version')!=item.version):
            raise ValueError('NuGet identity differs from lockfile.')


def unpack(path,folder,item,cargo,cancel,budget):
    prefix = (item.name+'-'+item.version if cargo else 'package')+'/'
    files = {}
    seen = set()
    folder.mkdir(parents=True)
    with tarfile.open(path,'r|gz') as archive:
        for entry in archive:
            checkpoint(cancel)
            budget[1] -= 1
            if budget[1]<0:
                raise ValueError('Archive entry limit reached.')
            if entry.isdir() and entry.name.rstrip('/')==prefix[:-1]:
                continue
            if not entry.name.startswith(prefix) or not (entry.isdir() or entry.isfile()) or entry.issparse():
                raise ValueError('Expected regular package files without links.')
            name = entry.name[len(prefix):].rstrip('/')
            importer.validate_name(name)
            key = importer.key(name)
            if key in seen or '.cargo-checksum.json' in key.split('/') or 'node_modules' in key.split('/'):
                raise ValueError('Duplicate or reserved package path.')
            seen.add(key)
            if entry.isdir():
                continue
            dest = folder/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            with archive.extractfile(entry) as stream:
                files[name] = copy(stream,dest,cancel,budget,MAX_FILE)
            if backup.stream(dest,cancel)!=files[name]:
                raise ValueError('Staged file verification failed.')
    manifest = folder/('Cargo.toml' if cargo else 'package.json')
    if backup.checked(manifest,False).st_size>setup.portability.FILE_LIMIT:
        raise ValueError('Package manifest is too large.')
    text = manifest.read_text('utf-8-sig')
    if cargo:
        data = setup.portability.intel.tomllib.loads(text)['package']
        (folder/'.cargo-checksum.json').write_text(json.dumps(dict(files=files,package=item.digest)),encoding='utf8')
    else:
        data = json.loads(text)
    if data.get('name')!=item.name or data.get('version')!=item.version:
        raise ValueError('Package identity differs from lockfile.')
    return data


def install(plan,progress=lambda msg:None,cancel=None,*,approved=False):
    if approved is not True:
        raise ValueError('Review packages and approve the selected source first.')
    recheck(plan,progress,cancel)
    manager = plan.manager
    folder = plan.target.parent
    versions = {p.name:p.version for p in plan.packages}
    budget = [MAX_TOTAL,MAX_ENTRIES]
    with tempfile.TemporaryDirectory(dir=folder,prefix='.provision-') as work:
        stage = Path(work)/'environment'
        output = stage/OUTPUT.get(manager,'node_modules')
        output.mkdir(parents=True)
        for i,item in enumerate(plan.packages,1):
            checkpoint(cancel)
            progress(f'Checking {item.name} · {i} of {len(plan.packages)}')
            archive = Path(work)/item.filename(manager)
            fetch(plan,item,archive,cancel,budget)
            if manager=='NuGet':
                nuget(archive,item)
                archive.rename(output/archive.name)
            elif manager=='Cargo':
                unpack(archive,output/(item.name+'-'+item.version),item,True,cancel,budget)
            else:
                data = unpack(archive,output/item.name,item,False,cancel,budget)
                locks.check_node(data,versions)
        if manager=='NuGet':
            (stage/'NuGet.Config').write_text('<configuration><packageSources><clear/>'
                '<add key="Verified" value="./feed"/></packageSources></configuration>',encoding='utf8')
        if manager=='Cargo':
            (stage/'.cargo').mkdir()
            (stage/'.cargo/config.toml').write_text('[source.crates-io]\nreplace-with = "vendored"\n'
                                                  '[source.vendored]\ndirectory = "vendor"\n',encoding='utf8')
        receipt = dict(schema=1,checked=datetime.now(timezone.utc).isoformat(),manager=manager,
                       lock=plan.lock,package_sha256=plan.report.digest,source='local' if plan.local else plan.source,
                       packages=[asdict(p) for p in plan.packages],build_tested=False,scripts_run=False)
        backup.write_file(stage/'provision.json',lambda out:out.write(json.dumps(receipt,indent=2).encode()))
        recheck(plan,progress,cancel)
        checkpoint(cancel)
        importer.publish(stage,plan.target)
    return plan.target
