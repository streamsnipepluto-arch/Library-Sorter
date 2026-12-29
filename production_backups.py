"""Local production backup registry. Only a fresh audit grants redundancy credit."""
from contextlib import closing
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sqlite3
import subprocess

from duplicates import checkpoint
import production_archive as archive
import production_projects as projects
import production_recovery as recovery
import transfer_recovery
import volumes


def disk_map(rows):
    result = {}
    for letter,number,bus in rows:
        if not isinstance(letter,str) or len(letter)!=1 or not letter.isalpha(): continue
        key = letter.upper()
        if key in result or type(number)!=int or number<0 or bus not in ('ATA','SATA','NVMe','USB','SAS','SD','MMC'):
            result[key] = None
        else:
            result[key] = number
    return result


def disks(mounts):
    if os.name!='nt': return {}
    # Current OS disk numbers are valid only for this observation.
    exe = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    script = """$ErrorActionPreference='Stop'
    $rows = @(Get-Partition | Where-Object { $_.DriveLetter -match '^[A-Za-z]$' } | ForEach-Object {
        $d = Get-Disk -Number $_.DiskNumber
        [pscustomobject]@{Letter=[string]$_.DriveLetter; Number=$d.Number; Bus=[string]$d.BusType}
    })
    ConvertTo-Json -InputObject $rows -Compress"""
    try:
        raw = subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',script],
                             capture_output=True,timeout=20,check=True,creationflags=subprocess.CREATE_NO_WINDOW).stdout
        mapping = disk_map((r['Letter'],r['Number'],r['Bus']) for r in json.loads(raw))
        current = volumes.online()
        return {uid:mapping.get(root.drive[:1].upper()) for uid,root in mounts.items() if current.get(uid)==root}
    except (OSError,subprocess.SubprocessError,ValueError,TypeError,KeyError):
        return {}


@dataclass(frozen=True)
class Copy:
    revision: int
    uid: str
    rel: str
    digest: str
    size: int
    verified: str
    sources: str


def connect(directory):
    db = sqlite3.connect(directory/projects.DB,timeout=4)
    db.execute("""CREATE TABLE IF NOT EXISTS production_backups(
        revision INTEGER,uid TEXT,rel TEXT,digest TEXT,size INTEGER,verified TEXT,sources TEXT,
        PRIMARY KEY(uid,rel))""")
    return db


def copies(directory,revision):
    with closing(connect(directory)) as db:
        return [Copy(*row) for row in db.execute(
            'SELECT * FROM production_backups WHERE revision=? ORDER BY digest,uid,rel',(revision,))]


def location(root):
    uid,rel = volumes.key(root)
    if volumes.resolve(uid,rel,volumes.online())!=root or any(part.startswith('.incomplete-') for part in root.parts):
        raise ValueError('Choose a completed archive on an identifiable volume.')
    return uid,os.path.normcase(rel)


def compatible(directory,revision,meta):
    data = projects.load(directory,revision)
    data.pop('proxies',None)
    if meta['snapshot']!=data or meta['revision']!=revision:
        raise ValueError('Select an archive created from this exact revision.')
    for item,rel in zip(data['items'],meta['tracks']):
        known,_ = recovery.lookup(directory,item)
        if known and known!=meta['files'][rel][1]:
            raise ValueError('Archive disagrees with a recording fingerprint. Check the production.')


def register(directory,revision,root,meta):
    compatible(directory,revision,meta)
    uid,rel = location(root)
    digest = archive.checksum(meta)
    if archive.read(root)!=meta: raise ValueError('Manifest changed.')
    with closing(connect(directory)) as db,db:
        db.execute("""INSERT INTO production_backups VALUES(?,?,?,?,?,CURRENT_TIMESTAMP,?)
                   ON CONFLICT(uid,rel) DO UPDATE SET verified=CURRENT_TIMESTAMP
                   WHERE production_backups.digest=excluded.digest""",
                   (revision,uid,rel,digest,sum(x[0] for x in meta['files'].values()),json.dumps(meta['volumes'])))
        if db.execute('SELECT changes()').fetchone()[0]!=1:
            raise ValueError('The registered manifest changed. Inspect this location.')


def add(directory,revision,root,progress,cancel):
    before = archive.identity(root)
    meta = archive.verify(root,progress,cancel)
    checkpoint(cancel)
    if archive.identity(root)!=before: raise ValueError('Archive volume changed.')
    register(directory,revision,root,meta)


def record_output(directory,revision,root,meta):
    try:
        register(directory,revision,root,meta)
    except Exception as exc:
        raise ValueError(f'Copy created at {root}. Backup registration failed. {exc}') from exc
    return root


def create(directory,revision,extras,parent,plan,progress,cancel):
    root,meta = archive.create(directory,revision,extras,parent,plan,progress,cancel,with_manifest=True)
    return record_output(directory,revision,root,meta)


@dataclass
class Status:
    copy: Copy
    path: Path | None
    disk: int | None
    state: str
    shared: bool = False


def audit(directory,revision,progress,cancel,full=False):
    mounts = volumes.online()
    devices = disks(mounts)
    result = []
    for copy in copies(directory,revision):
        checkpoint(cancel)
        disk = devices.get(copy.uid)
        sources = json.loads(copy.sources)
        shared = copy.uid in sources or (disk is not None and any(devices.get(uid)==disk for uid in sources))
        if copy.uid not in mounts:
            result.append(Status(copy,None,None,'Offline or ambiguous',shared))
            continue
        root = volumes.resolve(copy.uid,copy.rel,mounts)
        state = 'Not rechecked'
        try:
            if location(root)!=(copy.uid,copy.rel) or archive.checksum(archive.read(root))!=copy.digest:
                raise ValueError('Registered manifest changed')
            if full:
                add(directory,revision,root,progress,cancel)
                state = 'Verified'
        except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError,RecursionError) as exc:
            state = 'Failed · '+str(exc)
        result.append(Status(copy,root,disk,state,shared))
    if full:
        current = volumes.online()
        final_devices = disks(current)
        refreshed = {(x.uid,x.rel):x for x in copies(directory,revision)}
        for s in result:
            if s.state=='Verified' and current.get(s.copy.uid)!=mounts.get(s.copy.uid):
                s.state = 'Drive changed · check again'
            if final_devices.get(s.copy.uid)!=s.disk:
                s.disk = None
            if (s.copy.uid,s.copy.rel) not in refreshed:
                s.state = 'Registration changed · check again'
            else:
                latest = refreshed[s.copy.uid,s.copy.rel]
                if latest.digest!=s.copy.digest:
                    s.state = 'Registration changed · check again'
                s.copy = latest
        checkpoint(cancel)
        from production_dashboard import record
        record(directory,revision,"backups",[(s.copy.uid,s.copy.rel,s.copy.digest,s.state,s.disk) for s in result])
    return result


def coverage(statuses):
    groups = {}
    for status in statuses:
        known = groups.setdefault(status.copy.digest,set())
        if status.state=='Verified' and status.disk is not None:
            known.add(status.disk)
    return {digest:len(numbers) for digest,numbers in groups.items()}


def preview(directory,copy,parent):
    mounts = volumes.online()
    root = volumes.resolve(copy.uid,copy.rel,mounts)
    if parent.is_relative_to(root): raise ValueError('Choose a destination outside the archive.')
    dest = archive.identity(parent)
    uid = dest[0]
    if volumes.resolve(uid,volumes.key(parent)[1],mounts)!=parent:
        raise ValueError('Destination volume unavailable or ambiguous.')
    meta = archive.read(root)
    if archive.checksum(meta)!=copy.digest: raise ValueError('Registered manifest changed.')
    compatible(directory,copy.revision,meta)
    devices = disks(mounts)
    target = devices.get(uid)
    registered = copies(directory,copy.revision)
    if not any((x.uid,x.rel,x.digest)==(copy.uid,copy.rel,copy.digest) for x in registered):
        raise ValueError('Source registration changed. Refresh backups.')
    for other in registered:
        if other.digest!=copy.digest: continue
        if other.uid==uid or (target is not None and devices.get(other.uid)==target):
            raise ValueError('This package already has a registered location on that disk. Choose another disk.')
    warning = ''
    if target is None or devices.get(copy.uid) is None:
        warning = 'Disk independence unknown. Confirm separate hardware before relying on this copy.'
    if uid in meta['volumes'] or (target is not None and any(devices.get(v)==target for v in meta['volumes'])):
        warning += ' Destination shares a disk with original material.'
    return root,archive.identity(root),dest,warning


def replicate(directory,copy,parent,plan,progress,cancel):
    with transfer_recovery.exclusive(directory):
        checkpoint(cancel)
        if preview(directory,copy,parent)!=plan: raise ValueError('Disk layout changed. Review again.')
        root,source,dest,_ = plan
        meta = archive.read(root)
        if archive.checksum(meta)!=copy.digest: raise ValueError('Registered manifest changed.')
        files = archive.inventory(root,meta,cancel)
        def recheck():
            if (archive.identity(root)!=source or archive.read(root)!=meta
                    or archive.inventory(root,meta,cancel)!=files or preview(directory,copy,parent)!=plan):
                raise ValueError('Backup source or destination changed.')
        final = archive.publish(parent,dest,meta,files,progress,cancel,recheck,'Backup')
        return record_output(directory,copy.revision,final,meta)


def forget(directory,copy):
    with transfer_recovery.exclusive(directory),closing(connect(directory)) as db,db:
        db.execute('DELETE FROM production_backups WHERE revision=? AND uid=? AND rel=? AND digest=? AND verified=?',
                   (copy.revision,copy.uid,copy.rel,copy.digest,copy.verified))
