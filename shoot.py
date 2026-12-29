"""Build a fresh, receipt-backed editing workspace from a reviewed media pool."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import os
import re
import shutil

import creative
import dependency_guard
import destinations
import duplicates
import media_ratings
import pipelines
import receipts
import production_templates as layouts
import sorter as fs
import transfer_recovery
import volumes

MODES = ('Picks only','Picks or 5 stars','Picks or 4+ stars','Picks or 3+ stars','All non-rejected media')
EXTRAS = layouts.DEFAULT.extras


@dataclass(frozen=True)
class Plan:
    target: Path
    identity: tuple
    mode: str
    files: tuple
    skipped: tuple
    size: int
    template: layouts.Template
    shoot_name: str

    def review(self):
        counts = Counter(reason for _,reason in self.skipped)
        summary = ' · '.join(f'{n} {reason}' for reason,n in counts.items())
        lines = [str(self.target),self.template.name,self.mode,
                 f'{len(self.files):,} verified copies planned · {duplicates.size_text(self.size)}',
                 'Originals stay in place. No weekly moves or quarantine. Close editors before copying.',
                 *['Create folder · '+p for p in self.template.extras],summary,'']
        for item in self.files:
            lines.append(f'{item.src} → {item.dst.relative_to(self.target)}')
        if self.skipped:
            lines.extend(['','Left in place']+[f'{reason} · {path}' for path,reason in self.skipped])
        return '\n'.join(lines)


def valid_name(name):
    return (name and name==name.strip() and not fs.blocked(name) and not name.endswith('.')
            and not re.search(r'[<>:"/\\|?*\x00-\x1f]',name)
            and not re.fullmatch(r'(?:CON|AUX|NUL|PRN|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])',
                                 name.split('.')[0].rstrip(),re.I))


def identity(parent):
    return volumes.key(parent)[0],fs.folder_id(parent)


def prepare(directory,rows,parent,name,mode,cancel=None,*,template=layouts.DEFAULT):
    layouts.validate(template)
    if mode not in MODES or not valid_name(name):
        raise ValueError('Choose a valid shoot name without reserved names or path separators.')
    destinations.check_folder(parent,fs)
    folder = template.folder(name)
    if not valid_name(folder): raise ValueError("Invalid project folder name.")
    target = parent/folder
    if os.path.lexists(target): raise ValueError('Shoot folder already exists. Choose a new name.')
    dest_id = identity(parent)
    if not dest_id[1][1]: raise ValueError('Destination identity unavailable.')
    marks = media_ratings.load(directory,rows)
    files,skipped = [],[]
    used,checked = set(),{}
    minimum = (6,5,4,3,0)[MODES.index(mode)]
    for i,r in enumerate(rows):
        duplicates.checkpoint(cancel)
        stars,flag = marks.get(i,media_ratings.EMPTY)
        kind = pipelines.TYPES.get(creative.MEDIA.get(r.src.suffix[1:].lower()))
        if flag=='Reject': reason = 'rejected'
        elif not kind: reason = 'unsupported'
        elif r.partner or r.hold or r.result or dependency_guard.file_reason(r.src): reason = 'protected or paired'
        elif flag!='Pick' and stars<minimum: reason = 'outside selection'
        else: reason = ''
        if reason:
            skipped.append((r.src,reason))
            continue
        if target.is_relative_to(r.origin or r.src.parent) or target.is_relative_to(r.src.parent):
            raise ValueError('Choose a shoot destination outside the import source.')
        if not valid_name(r.src.name) or not r.volume or volumes.key(r.src)[0]!=r.volume or fs.existing_signature(r.src)!=r.sig:
            raise ValueError(f'Unsafe or changed source. Refresh the preview. {r.src}')
        group = r.src.parent,r.pipeline
        if group not in checked:
            fs.check_project(r.src.parent,phone_scan=r.pipeline==pipelines.PHONE)
            checked[group] = set()
            if r.pipeline==pipelines.PHONE:
                import phone
                _,partners,hidden = phone.inspect(list(r.src.parent.iterdir()))
                checked[group] = hidden | set(partners)
        if r.src in checked[group]:
            raise ValueError('Phone companions changed. Scan again.')
        day = pipelines.shooting_day(r.media)
        dst = target/template.route(day,kind)/r.src.name
        key = str(dst).casefold()
        if key in used:
            raise ValueError(f'Overlapping filenames on the same day. Split these into separate shoots. {dst}')
        used.add(key)
        files.append(fs.ProjectFile(r.src,dst,r.sig,parent))
    files.sort(key=lambda f:str(f.dst).casefold())
    total = sum(f.sig[2] for f in files)
    if files and shutil.disk_usage(parent).free<total+1024**3:
        raise ValueError('Insufficient space. Keep at least 1 GiB free.')
    return Plan(target,dest_id,mode,tuple(files),tuple(skipped),total,template,name)


def execute(directory,rows,plan,progress):
    parent = plan.target.parent
    with transfer_recovery.exclusive(directory):
        if not plan.files or prepare(directory,rows,parent,plan.shoot_name,plan.mode,template=plan.template)!=plan:
            raise ValueError('Shoot selection or destination changed. Preview again.')
        with receipts.Receipt(directory,'SHOOT') as journal:
            folders = {}
            def check(folder):
                if identity(parent)!=plan.identity or (folder!=parent and identity(folder)!=folders[folder]):
                    raise ValueError('Shoot destination changed. Check Recovery.')
            def create(path):
                check(path.parent)
                key = journal.plan('mkdir',path)
                path.mkdir()
                folders[path] = identity(path)
                journal.finish(key,folders[path][1])
            create(plan.target)
            def tree(relative):
                path = plan.target
                for part in relative.parts:
                    path = path/part
                    if path not in folders: create(path)
                    else: check(path)
            for extra in plan.template.extras: tree(Path(extra))
            sources = {r.src:r for r in rows}
            for i,item in enumerate(plan.files,1):
                progress(f'Copying {i:,} of {len(plan.files):,} · {item.src.name}')
                tree(item.dst.parent.relative_to(plan.target))
                check(item.dst.parent)
                if volumes.key(item.src)[0]!=sources[item.src].volume:
                    raise ValueError('Source drive changed. Check Recovery.')
                if fs.transfer(item,False,journal,project=True)!='Verified copy':
                    raise ValueError('Unexpected conflict. Check the shoot receipt in Recovery.')
    return f'Verified {len(plan.files):,} copies in {plan.target}. Originals preserved.'
