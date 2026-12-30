"""Restore missing camera copies using local receipts and the original card."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import sqlite3

import card_readiness as cards
from duplicates import checkpoint,size_text
import receipts
import sorter as fs
import transfer_recovery
import volumes

RESERVE = 1024**3


@dataclass(frozen=True)
class Copy:
    src: Path
    dst: Path
    source: str
    target: str
    disk: int
    signature: tuple
    parent: tuple
    digest: str
    receipt: int


@dataclass(frozen=True)
class Plan:
    report: cards.Report
    copies: tuple
    notes: tuple
    space: tuple
    card_disks: tuple

    @property
    def ready(self):
        return bool(self.copies) and all(free>=used+RESERVE for _,used,free in self.space)

    def review(self):
        total = sum(item.signature[2] for item in self.copies)
        lines = [f'{len(self.copies):,} missing copies · {size_text(total)} total',
                 'All unresolved items from the card check are considered, regardless of filters.',
                 'Existing files stay untouched. Recovery can undo verified repairs with the original card.','']
        for root,used,free in self.space:
            status = 'Ready' if free>=used+RESERVE else 'Insufficient space'
            lines.append(f'{root} · {size_text(used)} needed · {size_text(free)} free · {status}')
        if self.space: lines.append('Keep 1 GiB free per destination volume.')
        if self.copies:
            lines.extend(['','Proposed copies'])
            for item in self.copies:
                lines.append(f'{item.src} → {item.dst} · {size_text(item.signature[2])} · disk {item.disk}')
        if self.notes: lines.extend(['','Left for review',*self.notes])
        return '\n'.join(lines)


def ledger(directory,stop):
    folders,latest = {},{}
    db = directory/'history.sqlite3'
    if not db.is_file(): return folders,latest
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=2)) as conn:
        for entry,kind,state,sig,digest,uid,rel,target,name in conn.execute("""
            SELECT e.id,e.kind,e.state,e.signature,e.sha256,l.src_vol,l.src_rel,l.dst_vol,l.dst_rel
            FROM entries e JOIN locations l ON l.entry=e.id WHERE e.batch LIKE '%-CAMERA-%'
            ORDER BY e.id"""):
            checkpoint(stop)
            if kind=='mkdir':
                folders[target,Path(name)] = tuple(json.loads(sig)) if state=='done' else None
            elif kind=='copy':
                latest[target,Path(name)] = (entry,state,uid,rel,digest)
    by_source = defaultdict(list)
    for (target,name),(entry,state,uid,rel,digest) in latest.items():
        if state=='done': by_source[uid,Path(rel)].append((target,name,digest,entry))
    return folders,by_source


def vacant(path):
    try: path.lstat()
    except FileNotFoundError: return True
    return False


def prepare(directory,report,progress,stop):
    mounts = dict(volumes.online())
    roots = {uid:Path(root) for uid,root in report.roots.items()}
    if not roots or any(mounts.get(uid)!=root or directory.is_relative_to(root) for uid,root in roots.items()):
        raise ValueError('Card changed or offline. Check cards again.')
    checkpoint(stop)
    progress('Checking disk identities and original receipts…')
    numbers = cards.disks(mounts)
    source_disks = tuple(numbers.get(uid) for uid in roots)
    if None in source_disks: raise ValueError('Cannot identify the card disks. Reconnect and check again.')
    folders,records = ledger(directory,stop)
    copies,notes = [],[]
    sizes = defaultdict(int)
    for finding in report.findings:
        checkpoint(stop)
        if finding.status=='Verified': continue
        src = Path(finding.path)
        if not finding.digest:
            notes.append(f'{src} · {finding.status}')
            continue
        progress('Checking repair options · '+src.name)
        try:
            uid,rel = volumes.key(src)
            if uid not in roots or not src.is_relative_to(roots[uid]):
                raise ValueError('Card changed')
            options = records.get((uid,Path(rel)),())
            if not options: raise ValueError('No active import receipt')
            sig = fs.existing_signature(src)
            if cards.fingerprint(src,uid,sig,stop)!=finding.digest:
                raise ValueError('Source content changed')
        except (ValueError,OSError) as exc:
            notes.append(f'{src} · {exc}')
            continue
        healthy,candidates = set(),[]
        for target,name,digest,entry in options:
            checkpoint(stop)
            if digest!=finding.digest: continue
            number = numbers.get(target)
            try:
                dst = volumes.resolve(target,name,mounts)
                if number is None or number in source_disks:
                    raise ValueError('Disk unknown or shared with a card')
                if volumes.key(dst)[0]!=target: raise ValueError('Volume changed')
                fs.ensure(dst.parent)
                if not vacant(dst):
                    existing = fs.existing_signature(dst)
                    if cards.fingerprint(dst,target,existing,stop)==digest:
                        healthy.add(number)
                    else:
                        notes.append(f'{dst} · Content mismatch, kept for review')
                    continue
                parent = fs.folder_id(dst.parent)
                if not parent[1] or folders.get((target,name.parent))!=parent:
                    raise ValueError('Original import folder unavailable or replaced')
                candidates.append(Copy(src,dst,uid,target,number,sig,parent,digest,entry))
            except (OSError,ValueError) as exc:
                notes.append(f'{src} → {name} · {exc}')
        before = len(copies)
        for item in sorted(candidates,key=lambda x:-x.receipt):
            if len(healthy)>=2 or item.disk in healthy: continue
            copies.append(item)
            healthy.add(item.disk)
            sizes[item.target] += sig[2]
        if len(copies)==before:
            notes.append(f'{src} · No eligible missing path. Check cards or preview a new backup.')
    space = tuple((mounts[t],n,shutil.disk_usage(mounts[t]).free) for t,n in sizes.items())
    return Plan(report,tuple(copies),tuple(notes),space,source_disks)


def execute(directory,plan,progress,stop):
    if not plan.ready: raise ValueError('No approved repair with sufficient free space.')
    with transfer_recovery.exclusive(directory):
        current = prepare(directory,plan.report,progress,stop)
        if not current.ready or current.copies!=plan.copies or current.card_disks!=plan.card_disks:
            raise ValueError('Repair changed. Check cards and review again.')
        checkpoint(stop)
        with receipts.Receipt(directory,'CAMERA-REPAIR') as journal:
            for n,item in enumerate(plan.copies,1):
                checkpoint(stop)
                progress(f'Verifying repair {n:,} / {len(plan.copies):,} · {item.dst.name}')
                def validate(sha):
                    checkpoint(stop)
                    if sha!=item.digest:
                        raise ValueError('Source no longer matches the approved receipt.')
                    if (volumes.key(item.src)[0]!=item.source or volumes.key(item.dst)[0]!=item.target
                            or fs.folder_id(item.dst.parent)!=item.parent or not vacant(item.dst)):
                        raise ValueError('Drive or destination changed. Inspect Recovery.')
                validate(item.digest)
                row = fs.ProjectFile(item.src,item.dst,item.signature,item.dst.parent)
                if fs.transfer(row,False,journal,project=True,before_copy=validate)!='Verified copy':
                    raise ValueError('Repair conflict. Inspect Recovery.')
        return journal.batch
