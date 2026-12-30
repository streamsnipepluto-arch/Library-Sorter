"""Reviewed wheel installs in fresh external Python environments."""
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from uuid import uuid4
import zipfile

from duplicates import checkpoint
import migration_environment as setup
import project_backup as backup

VERSION = platform.python_version()
PIN = re.compile(r'([a-zA-Z0-9](?:[a-zA-Z0-9_.-]{0,98}[a-zA-Z0-9])?)\s*==\s*([0-9]{1,6}(?:\.[0-9]{1,6}){0,5})')
LIMIT = 250


def canonical(name):
    return re.sub(r'[-_.]+','-',name).lower()


def pins(text):
    result = {}
    for number,line in enumerate(text.splitlines(),1):
        line = re.split(r'\s+#',line,1)[0].strip()
        if not line or line.startswith('#'):
            continue
        match = PIN.fullmatch(line)
        if not match:
            raise ValueError(f'Line {number} needs manual setup. Only exact numeric name==version pins are supported.')
        name = canonical(match[1])
        if name in result or name in ('pip','setuptools','wheel') or len(result)>=LIMIT:
            raise ValueError(f'Line {number} duplicates a package, changes packaging tools or exceeds the package limit.')
        result[name] = match[2]
    if not result:
        raise ValueError('No pinned packages found.')
    return tuple(sorted(result.items()))


@dataclass(frozen=True)
class Request:
    report: setup.validation.Report
    manifest: str
    packages: tuple
    parent: Path
    identity: tuple


@dataclass(frozen=True)
class Preview:
    request: Request
    folder: Path
    wheels: tuple
    target: Path


def manifests(plan):
    return tuple((s.scope+'/' if s.scope!='.' else '')+'requirements.txt'
                 for s in plan.steps if s.title=='Python · pip' and 'requirements.txt' in s.evidence)


def request(plan,manifest,parent,progress=lambda msg:None,cancel=None):
    if plan.holds:
        raise ValueError('Resolve setup holds first.')
    inventory = setup.Inventory()
    inventory.requirements = {}
    fresh = setup.build(plan.report,progress,cancel,inventory=inventory)
    if fresh.holds or manifest not in manifests(fresh):
        raise ValueError('Validate a clean copy with a pip requirements.txt first.')
    report = fresh.report
    for tool,spec in setup.compatibility.requirements(report.declarations):
        if tool=='Python' and setup.compatibility.satisfies(tool,spec,VERSION) is not True:
            raise ValueError(f'This Python {VERSION} cannot confirm all declared Python versions.')
    parent = Path(parent)
    identity = backup.directory(parent)
    if parent.is_relative_to(report.root) or any(p.casefold()==backup.VAULT.casefold() for p in parent.parts):
        raise ValueError('Choose an environment folder outside the restored project and vault.')
    # Parse only the bytes inspected inside the verified ZIP. Never forward raw lines to pip.
    text = inventory.requirements.get(manifest.casefold())
    if text is None:
        raise ValueError('Requirements could not be verified.')
    return Request(report,manifest,pins(text),parent,identity)


def recheck(req,progress,cancel):
    current = request(setup.Plan(req.report,()),req.manifest,req.parent,progress,cancel)
    if current.packages!=req.packages or current.identity!=req.identity:
        raise ValueError('Project or destination changed. Preview again.')


def run(args,cwd,cancel):
    checkpoint(cancel)
    env = {k:v for k,v in os.environ.items() if k.upper() in
           ('SYSTEMROOT','WINDIR','TEMP','TMP','PROGRAMFILES','LOCALAPPDATA')}
    if 'download' in args:
        # Honor host network policy only for the explicitly approved public download.
        env.update((k,v) for k,v in os.environ.items() if k.upper() in
                   ('HTTPS_PROXY','HTTP_PROXY','NO_PROXY','REQUESTS_CA_BUNDLE','SSL_CERT_FILE'))
    env.update(PIP_CONFIG_FILE=os.devnull, PYTHONUTF8='1')
    # Wait for each installer to exit before cleanup. No shell or project working directory.
    with subprocess.Popen(args,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as child:
        try:
            for _ in range(1200):
                checkpoint(cancel)
                try:
                    code = child.wait(timeout=.25)
                    break
                except subprocess.TimeoutExpired:
                    continue
            else:
                raise TimeoutError('Provisioning step exceeded five minutes.')
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    checkpoint(cancel)
    if code:
        raise ValueError('Setup step failed. Check Python, compatible wheels, exact pins and required dependencies.')


def pip(executable):
    return [str(executable),'-I','-B','-m','pip','--isolated','--disable-pip-version-check',
            '--no-input','--no-cache-dir']


def download(req,progress=lambda msg:None,cancel=None,*,approved=False):
    if approved is not True:
        raise ValueError('Confirm sharing these package names and versions with PyPI.')
    recheck(req,progress,cancel)
    target = req.parent/('Wheels-'+uuid4().hex[:12])
    with tempfile.TemporaryDirectory(dir=req.parent) as work:
        folder = Path(work)/'wheels'
        folder.mkdir()
        path = Path(work)/'pins.txt'
        path.write_text('\n'.join(f'{n}=={v}' for n,v in req.packages),encoding='ascii')
        progress('Downloading pinned wheels from PyPI')
        run(pip(sys.executable)+['download','--only-binary=:all:','--no-deps','--index-url',
            'https://pypi.org/simple','--dest',str(folder),'-r',str(path)],work,cancel)
        result = preview(req,folder,progress,cancel)
        checkpoint(cancel)
        setup.validation.importer.publish(folder,target)
    return Preview(req,target,result.wheels,result.target)


def preview(req,folder,progress=lambda msg:None,cancel=None):
    folder = Path(folder)
    backup.directory(folder)
    if folder.is_relative_to(req.report.root):
        raise ValueError('Choose trusted wheels outside the project.')
    expected = dict(req.packages)
    found = {}
    with os.scandir(folder) as entries:
        for i,item in enumerate(entries):
            checkpoint(cancel)
            if i>=10000:
                raise ValueError('Select a smaller wheel folder.')
            parts = item.name.split('-')
            name = canonical(parts[0])
            if (name not in expected or len(parts) not in (5,6) or parts[1]!=expected[name]
                    or not re.fullmatch(r'[a-zA-Z0-9_.+-]+\.whl',item.name)):
                continue
            if name in found:
                raise ValueError(f'Multiple wheels for {name}. Select one build per package.')
            progress('Fingerprinting '+name)
            found[name] = (item.name,backup.stream(folder/item.name,cancel))
    missing = sorted(expected.keys()-found.keys())
    if missing:
        raise ValueError('Missing exact wheels for '+', '.join(missing))
    return Preview(req,folder,tuple(found[n] for n in sorted(found)),req.parent/('Python-'+uuid4().hex[:12]))


# Run with the trusted host interpreter. Never start the environment after installing wheels.
VERIFY = """
import base64, hashlib, importlib.metadata as metadata, json, pathlib, re, sys
from pip._vendor.packaging.requirements import Requirement
def key(name):
    return re.sub(r'[-_.]+','-',name).lower()
requested = json.loads(pathlib.Path('expected.json').read_text('ascii'))
installed = {}
for dist in metadata.distributions(path=[sys.argv[1]]):
    name = key(dist.metadata['Name'])
    if name in installed:
        sys.exit(1)
    installed[name] = dist
for name,version in requested.items():
    dist = installed[name]
    if dist.version!=version or not dist.files:
        sys.exit(1)
    for item in dist.files:
        path = item.locate().resolve()
        if not path.is_relative_to(pathlib.Path(sys.argv[2]).resolve()) or not path.is_file():
            sys.exit(1)
        if item.hash:
            digest = hashlib.new(item.hash.mode)
            with path.open('rb') as stream:
                for block in iter(lambda:stream.read(1024*1024),b''):
                    digest.update(block)
            if base64.urlsafe_b64encode(digest.digest()).decode().rstrip('=')!=item.hash.value:
                sys.exit(1)
    for raw in dist.requires or ():
        dep = Requirement(raw)
        if dep.marker and not dep.marker.evaluate({'extra':''}):
            continue
        if dep.url or dep.extras or installed[key(dep.name)].version not in dep.specifier:
            sys.exit(1)
"""


def install(plan,progress=lambda msg:None,cancel=None,*,approved=False):
    if approved is not True:
        raise ValueError('Review the wheel hashes and approve the installation.')
    req = plan.request
    target = plan.target
    if target.parent!=req.parent or not re.fullmatch('Python-[a-f0-9]{12}',target.name):
        raise ValueError('Invalid environment target.')
    recheck(req,progress,cancel)
    if preview(req,plan.folder,progress,cancel).wheels!=plan.wheels:
        raise ValueError('Wheels changed. Review their fingerprints again.')
    with tempfile.TemporaryDirectory(dir=req.parent) as work:
        work = Path(work)
        for filename,digest in plan.wheels:
            dest = work/filename
            if backup.write_file(dest,lambda out:backup.stream(plan.folder/filename,cancel,out))!=digest:
                raise ValueError('Wheel changed during staging.')
            with zipfile.ZipFile(dest) as wheel:
                for member in wheel.infolist():
                    backup.valid_name(member.filename.rstrip('/'))
                    leaf = member.filename.rsplit('/',1)[-1].casefold()
                    if leaf.endswith('.pth') or leaf in ('sitecustomize.py','usercustomize.py'):
                        raise ValueError('Wheel requires manual startup-hook review.')
        (work/'expected.json').write_text(json.dumps(dict(req.packages)),encoding='ascii')
        (work/'wheels.txt').write_text('\n'.join(f'./{f} --hash=sha256:{h}' for f,h in plan.wheels),encoding='ascii')
        if backup.directory(req.parent)!=req.identity:
            raise ValueError('Environment location changed.')
        checkpoint(cancel)
        target.mkdir(mode=0o700)
        created = backup.directory(target)
        try:
            progress('Creating isolated Python environment')
            run([sys.executable,'-I','-B','-m','venv','--copies',str(target)],work,cancel)
            exe = target/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
            site = target/('Lib/site-packages' if os.name=='nt' else f'lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages')
            progress('Installing approved wheels offline')
            run(pip(exe)+['install','--no-index','--no-deps','--only-binary=:all:',
                          '--require-hashes','--no-compile','-r','wheels.txt'],work,cancel)
            progress('Checking installed files, versions and required dependencies')
            run([sys.executable,'-I','-B','-c',VERIFY,str(site),str(target)],work,cancel)
            recheck(req,progress,cancel)
            checkpoint(cancel)
            if backup.directory(target)!=created:
                raise ValueError('Environment folder changed.')
            receipt = dict(schema=1,checked=datetime.now(timezone.utc).isoformat(),python=VERSION,
                           manifest=req.manifest,package_sha256=req.report.digest,packages=dict(req.packages),
                           wheels=dict(plan.wheels),build_tested=False)
            backup.write_file(target/'provision.json',lambda out:out.write(json.dumps(receipt,indent=2).encode()))
            return exe
        except BaseException:
            if backup.directory(target)==created:
                shutil.rmtree(target)
            raise
