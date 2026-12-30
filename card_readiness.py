"""Point-in-time evidence for mounted camera cards. Never authorizes erasure."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass,asdict
from datetime import datetime
import sqlite3
import stat
import uuid

from duplicates import checkpoint
from production_backups import disks
import scan_jobs
import sorter as fs
import volumes


@dataclass(frozen=True)
class Finding:
    path: str
    status: str
    size: int = 0
    evidence: tuple = ()
    digest: str = ''


@dataclass(frozen=True)
class Report:
    checked: str
    roots: dict
    findings: tuple
    filename: str

    @property
    def covered(self):
        return bool(self.findings) and all(f.status=='Verified' for f in self.findings)


def inventory(root,stop):
    files,issues = {},[]
    pending = [root]
    while pending:
        checkpoint(stop)
        folder = pending.pop()
        try:
            fs.ensure(folder)
            entries = sorted(folder.iterdir())
        except (ValueError,OSError) as exc:
            issues.append(Finding(str(folder),'Cannot inventory',evidence=(str(exc),)))
            continue
        for path in entries:
            checkpoint(stop)
            try:
                attrs = path.lstat()
                if fs.unsafe(attrs):
                    raise ValueError('Protected, hidden, offline or linked entry')
                if stat.S_ISDIR(attrs.st_mode):
                    pending.append(path)
                else:
                    files[path] = fs.stamp(path)
            except (ValueError,OSError) as exc:
                issues.append(Finding(str(path),'Cannot inventory',evidence=(str(exc),)))
    return files,issues


def history(directory,uid,stop):
    result = defaultdict(set)
    path = directory/'history.sqlite3'
    if not path.exists(): return result
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        for rel,target,name,digest in db.execute("""SELECT l.src_rel,l.dst_vol,l.dst_rel,e.sha256
                FROM locations l JOIN entries e ON e.id=l.entry
                WHERE l.src_vol=? AND e.kind='copy' AND e.state='done'
                AND e.batch LIKE '%-CAMERA-%'""",(uid,)):
            checkpoint(stop)
            result[rel].add((target,name,digest))
    return result


def fingerprint(path,uid,sig,stop):
    if volumes.key(path)[0]!=uid or fs.existing_signature(path)!=sig:
        raise ValueError('File or volume changed')
    value = fs.digest(path,stop).hex()
    if fs.existing_signature(path)!=sig or volumes.key(path)[0]!=uid:
        raise ValueError('Changed during verification')
    return value


def check_file(path,uid,sig,records,mounts,numbers,sources,verified,stop):
    if not records: return Finding(str(path),'No camera receipt',sig[2])
    try:
        digest = fingerprint(path,uid,sig,stop)
    except (ValueError,OSError) as exc:
        return Finding(str(path),'Source unavailable',sig[2],(str(exc),))
    evidence,independent = [],set()
    if numbers.get(uid) is None: evidence.append('Card disk unknown')
    for target,name,expected in sorted(records):
        checkpoint(stop)
        if digest!=expected:
            evidence.append(f'Different source content · {name}')
            continue
        if target not in mounts:
            evidence.append(f'Offline or ambiguous · {target} · {name}')
            continue
        destination = volumes.resolve(target,name,mounts)
        if target in sources:
            evidence.append(f'On selected card · {destination}')
            continue
        try:
            current = fs.existing_signature(destination)
            if current[2]!=sig[2] or fingerprint(destination,target,current,stop)!=digest:
                evidence.append(f'Content mismatch · {destination}')
                continue
        except (ValueError,OSError) as exc:
            evidence.append(f'Unavailable · {destination} · {exc}')
            continue
        number = numbers.get(target)
        if number is None:
            evidence.append(f'Matching bytes, disk unknown · {destination}')
        elif number in {numbers.get(src) for src in sources}:
            evidence.append(f'Shares card disk {number} · {destination}')
        elif number in independent:
            evidence.append(f'Additional copy on disk {number} · {destination}')
        else:
            independent.add(number)
            evidence.append(f'SHA-256 match · disk {number} · {destination}')
            verified[destination] = (target,current)
    status = ('Disk identity unknown' if any(numbers.get(src) is None for src in sources) else
              'Verified' if len(independent)>=2 else 'One disk only' if independent else 'No proven copy')
    return Finding(str(path),status,sig[2],tuple(evidence),digest)


def audit(directory,selected,progress,stop):
    mounts = dict(volumes.online())
    roots = {}
    for source in selected:
        root = mounts.get(source.uid)
        if not root or source.path!=root/'DCIM' or volumes.key(source.path)[0]!=source.uid:
            raise ValueError('Choose mounted root DCIM folders only. Refresh disconnected cards.')
        fs.ensure(source.path)
        if directory.is_relative_to(root):
            raise ValueError('Reports cannot be stored on a selected card.')
        roots[source.uid] = root
    if not roots: raise ValueError('Check at least one camera card.')
    checkpoint(stop)
    progress('Identifying disks…')
    numbers = dict(disks(mounts))
    results,verified,snapshots = [],{},{}
    for uid,root in roots.items():
        progress(f'Inventorying all folders on {root}')
        files,issues = inventory(root,stop)
        snapshots[uid] = files,issues
        results.extend(issues)
        if not files: results.append(Finding(str(root),'No readable files'))
        receipts = history(directory,uid,stop)
        for i,(path,sig) in enumerate(files.items(),1):
            checkpoint(stop)
            progress(f'Checking {root} · {i:,} / {len(files):,} · {path.name}')
            records = receipts.get(str(path.relative_to(root)))
            results.append(check_file(path,uid,sig,records,mounts,numbers,roots,verified,stop))
    progress('Rechecking card contents and disk identities…')
    current = dict(volumes.online())
    final = disks(current)
    for uid in set(roots)|{target for target,_ in verified.values()}:
        if current.get(uid)!=mounts[uid] or final.get(uid)!=numbers.get(uid):
            raise ValueError('Drive mapping changed. Reconnect and check again.')
    for uid,root in roots.items():
        files,issues = inventory(root,stop)
        if (files,issues)!=snapshots[uid]:
            raise ValueError('Card contents changed. Run the check again.')
    for path,(target,sig) in verified.items():
        checkpoint(stop)
        if fs.existing_signature(path)!=sig or volumes.key(path)[0]!=target:
            raise ValueError('Copy changed. Run the check again.')
    latest = volumes.online()
    if any(latest.get(uid)!=mounts[uid] for uid in set(roots)|{t for t,_ in verified.values()}):
        raise ValueError("Drive disconnected during final checks.")
    checkpoint(stop)
    report = Report(datetime.now().astimezone().isoformat(timespec='seconds'),
                    {uid:str(root) for uid,root in roots.items()},tuple(results),
                    'card-check-'+uuid.uuid4().hex+'.json')
    scan_jobs.write(directory,dict(asdict(report),covered=report.covered),report.filename)
    return report
