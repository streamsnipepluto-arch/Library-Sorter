"""Opt-in, bounded build and one-shot launch checks on disposable migration copies."""
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
from subprocess import Popen
import sys
import tempfile
import time

from duplicates import checkpoint
import migration_diagnostics as diagnostics
import migration_environment as setup
import migration_import as importer
import migration_multi as multi
import migration_prevention as prevention
import migration_provision as python
import project_backup as backup

TOOLS = {'Python':'python','Node':'node','Cargo':'cargo','NuGet':'dotnet'}
SUFFIX = {'.py':'Python','.js':'Node','.mjs':'Node','.cjs':'Node','.csproj':'NuGet'}


class Inventory(prevention.Inventory):
    def __init__(self):
        super().__init__()
        self.targets = {}
        self.size = 0

    def inspect(self,relative,folder,size,load):
        super().inspect(relative,folder,size,load)
        self.size += size
        kind = 'Cargo' if Path(relative).name=='Cargo.toml' else SUFFIX.get(Path(relative).suffix)
        if kind:
            self.targets[relative] = kind


def discover(previous,progress=lambda msg:None,cancel=None):
    inventory = Inventory()
    plan = setup.build(previous.report,progress,cancel,inventory=inventory)
    if previous.holds or plan.holds:
        raise ValueError('Resolve setup holds and validate the restored files again.')
    if not inventory.targets:
        raise ValueError('No supported Python, Node, Cargo or .NET entry found.')
    return plan,inventory


def tool_path(kind,root):
    if kind=='Python':
        return Path(sys.executable).resolve(strict=True)
    for base in os.get_exec_path():
        path = Path(base.strip('"'))/(TOOLS[kind]+('.exe' if os.name=='nt' else ''))
        if not path.is_absolute() or str(path).startswith(('//','\\\\')) or not os.access(path,os.X_OK):
            continue
        actual = path.resolve(strict=True)
        if any(p.is_relative_to(base) for p in (path,actual) for base in (root,Path.cwd())):
            continue
        if actual.is_file() and actual.stem.lower()==TOOLS[kind]:
            return actual
    raise ValueError(f'No installed {TOOLS[kind]} executable found outside the project.')


def commands(kind,entry,prepared):
    name = './'+Path(entry).name
    if kind=='Python':
        code = 'import runpy,sys;sys.path[:0]=[".","_packages"];runpy.run_path(sys.argv[1],run_name="__main__")'
        return (('Compile','-I','-S','-m','py_compile',name),('Launch','-I','-S','-B','-c',code,name))
    if kind=='Node':
        return (('Syntax','--check',name),('Launch',name))
    if kind=='Cargo':
        return (('Build','build','--locked','--offline'),('Launch','run','--locked','--offline'))
    flags = ('--locked-mode',) if prepared else ()
    return (('Restore','restore',name,'--configfile','./NuGet.Config','-p:NuGetAudit=false',*flags),
            ('Build','build',name,'--no-restore','--disable-build-servers'),
            ('Launch','run','--project',name,'--no-build','--no-restore','--no-launch-profile'))


def assets(plan,kind,entry,folder,cancel,stage=None):
    if folder is None:
        return None,0
    backup.directory(folder)
    receipt = folder/'provision.json'
    if backup.checked(receipt,False).st_size>1024**2:
        raise ValueError('Oversized provision receipt.')
    data = json.loads(receipt.read_bytes())
    scope = entry.rpartition('/')[0]
    if not isinstance(data,dict) or data.get('schema')!=1 or data.get('package_sha256')!=plan.report.digest:
        raise ValueError('Environment belongs to a different migration.')
    if kind=='Python':
        if (data.get('python')!=python.VERSION or data.get('manifest') not in python.manifests(plan)
                or data['manifest'].rpartition('/')[0]!=scope):
            raise ValueError('Choose a matching Python environment and interpreter.')
        site = 'Lib/site-packages' if os.name=='nt' else f'lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages'
        backup.directory(folder/site)
        paths = [(folder/site,'_packages')]
    else:
        lock = data.get('lock')
        managers = multi.locks.NODE if kind=='Node' else (kind,)
        if (lock not in multi.choices(plan) or lock.rpartition('/')[0]!=scope
                or data.get('manager') not in managers or multi.locks.MANAGERS[lock.split('/')[-1]]!=data['manager']):
            raise ValueError('Choose a matching package source and component.')
        names = {'Cargo':['vendor','.cargo'],'NuGet':['feed','NuGet.Config'],'Node':['node_modules']}[kind]
        paths = [(folder/name,name) for name in names]
    digest = hashlib.sha256(receipt.read_bytes())
    total = count = 0
    while paths:
        checkpoint(cancel)
        src,relative = paths.pop()
        count += 1
        if count>60000:
            raise ValueError('Too many package files.')
        importer.validate_name(relative)
        if src.is_dir():
            backup.checked(src)
            if stage:
                (stage/relative).mkdir()
            paths.extend((p,relative+'/'+p.name) for p in sorted(src.iterdir()))
        else:
            total += backup.checked(src,False).st_size
            if total>multi.MAX_TOTAL:
                raise ValueError('Package files exceed 2 GiB.')
            if stage:
                with (stage/relative).open('xb') as out:
                    sha = backup.stream(src,cancel,out)
            else:
                sha = backup.stream(src,cancel)
            digest.update(relative.encode()+b'\0'+sha.encode())
    if not total:
        raise ValueError('No prepared package files.')
    return digest.hexdigest(),total


@dataclass(frozen=True)
class Review:
    report: setup.validation.Report
    entry: str
    kind: str
    tool: Path
    tool_hash: str
    folder: Path | None
    fingerprint: str | None
    size: int
    steps: tuple
    forecast: prevention.Forecast | None = None


def preview(previous,entry,folder=None,progress=lambda msg:None,cancel=None,*,directory=None):
    plan,inventory = discover(previous,progress,cancel)
    if entry not in inventory.targets:
        raise ValueError('Choose an entry from the verified migration.')
    kind = inventory.targets[entry]
    tool = tool_path(kind,plan.report.root)
    folder = Path(folder) if folder else None
    fingerprint,size = assets(plan,kind,entry,folder,cancel)
    review = Review(plan.report,entry,kind,tool,backup.stream(tool,cancel),folder,fingerprint,
                  inventory.size+size,commands(kind,entry,bool(folder)))
    if directory is None:
        return review
    forecast = prevention.assess(inventory,plan.report.digest,plan.report.root,directory,cancel,review=review)
    return replace(review,forecast=forecast)


@dataclass(frozen=True)
class Step:
    name: str
    state: str
    code: int | None = None
    seconds: float = 0


@dataclass(frozen=True)
class Result:
    review: Review
    checked: str
    steps: tuple
    repair: diagnostics.Repair | None = None

    @property
    def report(self):
        return self.review.report

    def document(self):
        r = self.review
        return dict(schema=1,checked_utc=self.checked,package_sha256=r.report.digest,entry=r.entry,
                    tool=r.kind,tool_sha256=r.tool_hash,environment_sha256=r.fingerprint,
                    steps=[asdict(s) for s in self.steps],repair_plan=asdict(self.repair) if self.repair else None)


def invoke(tool,args,cwd,work,cancel,timeout,sample=None):
    if sample is None:
        sample = diagnostics.Sample()
    env = {k:v for k,v in os.environ.items() if k.upper() in
           ('SYSTEMROOT','WINDIR','PATH','PROGRAMFILES','PROGRAMFILES(X86)','SYSTEMDRIVE',
            'USERPROFILE','HOME','RUSTUP_HOME','DOTNET_ROOT','COMSPEC','PATHEXT')}
    env.update(TEMP=str(work),TMP=str(work),TMPDIR=str(work),DOTNET_CLI_HOME=str(work),
               DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_NOLOGO='1',NUGET_PACKAGES=str(work/'nuget'),
               CARGO_NET_OFFLINE='true',CARGO_HOME=str(work/'cargo'),MSBUILDDISABLENODEREUSE='1')
    if os.name=='nt':
        # NuGet and MSBuild require profile paths even for an empty source list.
        for key in ('APPDATA','LOCALAPPDATA'):
            folder = work/key
            folder.mkdir(exist_ok=True)
            env[key] = str(folder)
    start = time.monotonic()
    with Popen([str(tool),*args],cwd=cwd,env=env,stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0,start_new_session=os.name!='nt',
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        try:
            while proc.poll() is None:
                checkpoint(cancel)
                if time.monotonic()-start>=timeout:
                    return None
                if not diagnostics.drain(proc.stdout,sample):
                    time.sleep(.01)
            # The parent has exited. Drain remaining pipe capacity without waiting for descendants.
            for _ in range(4):
                if not diagnostics.drain(proc.stdout,sample):
                    break
            return proc.returncode
        finally:
            if os.name!='nt':
                try:
                    os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
            elif proc.poll() is None:
                try:
                    subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/taskkill.exe'),
                                    '/PID',str(proc.pid),'/T','/F'],timeout=5,stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
                except (OSError,subprocess.TimeoutExpired):
                    pass
                proc.kill()


def stage_copy(review,work,progress,cancel,correction=None):
    root = work/'project'
    root.mkdir()
    digest,_,_ = importer.process(review.report.archive,progress,cancel,stage=root)
    if digest!=review.report.digest:
        raise ValueError('Migration changed during staging.')
    cwd = (root/review.entry).parent
    plan = setup.build(review.report,progress,cancel)
    if plan.holds or assets(plan,review.kind,review.entry,review.folder,cancel,cwd)[0]!=review.fingerprint:
        raise ValueError('Restored project or packages changed during staging.')
    if review.kind=='NuGet' and not review.folder:
        with (cwd/'NuGet.Config').open('x') as out:
            out.write('<configuration><packageSources><clear/></packageSources></configuration>')
    if correction:
        correction.apply(root,cancel)
    return root


def verify(review,progress=lambda msg:None,cancel=None,*,approved=False,launch=False,correction=None):
    if approved is not True or type(launch) is not bool:
        raise ValueError('Review and approve the commands before running.')
    previous = setup.Plan(review.report,())
    fresh = preview(previous,review.entry,review.folder,progress,cancel)
    if (fresh.tool,fresh.tool_hash,fresh.fingerprint,fresh.steps,fresh.kind)!=(
            review.tool,review.tool_hash,review.fingerprint,review.steps,review.kind):
        raise ValueError('Tool or package evidence changed. Review again.')
    results = []
    repair = None
    with tempfile.TemporaryDirectory(prefix='ls-check-') as temp:
        work = Path(temp).resolve()
        if work.is_relative_to(review.report.root) or shutil.disk_usage(work).free<fresh.size+64*1024**2:
            raise ValueError('Choose external temporary storage with sufficient free space.')
        root = stage_copy(review,work,progress,cancel,correction)
        cwd = (root/review.entry).parent
        for name,*args in review.steps:
            checkpoint(cancel)
            if (results and results[-1].state!='Passed') or (name=='Launch' and not launch):
                results.append(Step(name,'Not run'))
                continue
            if backup.stream(review.tool,cancel)!=review.tool_hash:
                raise ValueError('Approved executable changed.')
            progress(f'{name} · {review.entry}')
            start = time.monotonic()
            sample = diagnostics.Sample()
            code = invoke(review.tool,args,cwd,work,cancel,30 if name=='Launch' else 180,sample)
            state = 'Timed out' if code is None else 'Passed' if code==0 else 'Failed'
            results.append(Step(name,state,code,round(time.monotonic()-start,2)))
            repair = diagnostics.diagnose(review,results[-1],sample)
            del sample
    checkpoint(cancel)
    if setup.build(review.report,progress,cancel).holds:
        raise ValueError('Restored project changed. Validate it again.')
    return Result(review,datetime.now(timezone.utc).isoformat(),tuple(results),repair)
