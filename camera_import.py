"""Read mounted camera folders and build a reviewed, copy-only import."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import shutil
import stat

import creative
import dependency_guard
import destinations
import duplicates
import media_metadata
import pipelines
import production_templates
import receipts
import shoot
import sorter as fs
import transfer_recovery
import volumes

SIDECARS = {'aae','xmp','thm','lrv','srt','vtt'}


@dataclass(frozen=True)
class Source:
    path: Path
    uid: str
    label: str
    seconds: int = 0


def detect():
    found = []
    for uid,root in volumes.online().items():
        try:
            path = root/'DCIM'
            fs.ensure(path)
            found.append(Source(path,uid,'Card '+uid[-8:]))
        except (OSError,ValueError):
            continue
    return found


@dataclass(frozen=True)
class Request:
    sources: tuple
    parents: tuple
    name: str
    template: production_templates.Template
    exclusions: tuple = ()
    suggestion: object = None


@dataclass(frozen=True)
class Plan:
    request: Request
    folders: tuple
    copies: tuple
    matches: tuple
    notes: tuple
    timeline: tuple

    def review(self):
        title = self.request.template.folder(self.request.name)
        lines = [f'{len(self.copies):,} new copies · {duplicates.size_text(sum(f.sig[2] for f in self.copies))} · '
                 f'{len(self.matches):,} unchanged by receipt · {len(self.notes):,} scan notes',
                 'Cards stay untouched. Keep all drives connected. Undo needs unchanged originals.',
                 'Clock corrections affect sorting and names only. Check each camera against the same local clock.']
        for i,parent in enumerate(self.request.parents):
            lines.append(('Backup · ' if i else 'Primary · ')+str(parent/title))
        if len(self.request.parents)==1: lines.append('No second copy requested.')
        from cross_camera import Drift
        offsets = getattr(self.request.suggestion,'corrections',())
        for i,s in enumerate(self.request.sources):
            value = offsets[i] if offsets else None
            detail = 'Drift '+value.caption if isinstance(value,Drift) else f'{s.seconds:+d} s'
            lines.append(f'{s.label}  {detail}  ·  {s.path}')
        lines.extend(['','Capture order',*self.timeline,'','New copies'])
        lines.extend(f'{f.src} → {f.dst}' for f in self.copies)
        lines.extend('Create folder · '+str(path) for path,identity in self.folders if identity is None)
        lines.extend('Unchanged · '+str(f.dst) for f in self.matches)
        lines.extend(self.notes)
        return '\n'.join(lines)


def inventory(source,notes,cancel,branches=None):
    stack = [source.path]
    while stack:
        duplicates.checkpoint(cancel)
        folder = stack.pop()
        fs.ensure(folder)
        entries = sorted(folder.iterdir())
        if (dependency_guard.folder_reason(folder) or dependency_guard.boundary(entries)
                or any(p.suffix.lower()[1:] in creative.PROJECT-SIDECARS for p in entries)):
            notes.append(f'Protected project · {folder}')
            continue
        groups = defaultdict(list)
        for path in entries:
            duplicates.checkpoint(cancel)
            info = path.lstat()
            if fs.unsafe(info) or not shoot.valid_name(path.name):
                notes.append(f'Protected or linked · {path}')
                continue
            if stat.S_ISDIR(info.st_mode):
                if branches is None or path in branches: stack.append(path)
                continue
            ext = path.suffix[1:].lower()
            if ext in SIDECARS or creative.MEDIA.get(ext) in pipelines.TYPES:
                groups[path.stem.casefold()].append(path)
            else: notes.append(f'Unsupported · {path}')
        for paths in groups.values():
            media = [p for p in paths if p.suffix[1:].lower() not in SIDECARS]
            if not media:
                notes.append(f'Unpaired companion · {paths[0]}')
                continue
            # Prefer the still for Live Photos and RAW/JPEG groups.
            media.sort(key=lambda p: (pipelines.TYPES[creative.MEDIA[p.suffix[1:].lower()]]!='Photos',p))
            yield paths,media


def history(directory,hashes=None):
    owned,verified = {},defaultdict(set)
    if not (directory/'history.sqlite3').exists(): return owned,verified
    with closing(receipts.connect(directory)) as db:
        for r in db.execute("""SELECT e.kind,e.signature,e.sha256,l.* FROM entries e JOIN locations l ON l.entry=e.id
                               WHERE e.batch LIKE '%-CAMERA-%' AND e.state='done' ORDER BY e.id"""):
            key = r['dst_vol'],r['dst_rel']
            if r['kind']=='mkdir': owned[key] = tuple(json.loads(r['signature']))
            elif r['kind']=='copy':
                if hashes is not None: hashes[key] = r['sha256']
                verified[r['src_vol'],r['src_rel'],r['dst_vol']].add((r['original'],r['dst_rel'],r['signature']))
    return owned,verified


def prepare(directory,request,progress,cancel=None):
    sources,parents = request.sources,request.parents
    layout = production_templates.validate(request.template)
    title = layout.folder(request.name)
    if not sources or len(parents) not in (1,2) or not shoot.valid_name(request.name) or not shoot.valid_name(title):
        raise ValueError('Choose cameras, a shoot name and a destination.')
    labels = set()
    for s in sources:
        if (not shoot.valid_name(s.label) or s.label.casefold() in labels or type(s.seconds)!=int
                or abs(s.seconds)>86400):
            raise ValueError('Use unique camera names and corrections within one day.')
        labels.add(s.label.casefold())
        fs.ensure(s.path)
        if (s.path==Path(s.path.anchor) or volumes.key(s.path)[0]!=s.uid or s.path.is_relative_to(fs.HERE)
                or any(fs.blocked(p) for p in s.path.parts[1:])):
            raise ValueError(f'Protected folder or card changed · {s.path}')
        if any(s.path.is_relative_to(other.path) for other in sources if other is not s
               and (request.suggestion is None or other.path!=s.path)):
            raise ValueError('Choose non-overlapping camera folders.')
    selected = branches = None
    drift_clips = {}
    if request.suggestion is not None:
        import cross_camera
        for source,group,model in zip(sources,cross_camera.members(request.suggestion),
                                      getattr(request.suggestion,'corrections',())):
            if not isinstance(model,cross_camera.Drift): continue
            records = cross_camera.times(group)
            if source.seconds or not records:
                raise ValueError('Refresh the drift calibration.')
            for clip,(wall,zone,_) in zip(group.clips,records):
                drift_clips[clip.path] = (clip.stamp,model.at(wall-zone if model.utc else wall))
        import incoming_shoots
        selected = incoming_shoots.scope(directory,request.suggestion,sources,parents,title)
        if not selected or request.exclusions: raise ValueError('Refresh incoming shoots.')
        branches = {p for path in selected for p in path.parents}
    owned,verified = history(directory)
    folders,space,drives = {},{},set()
    for parent in parents:
        destinations.check_folder(parent,fs)
        uid = volumes.key(parent)[0]
        if uid in drives: raise ValueError('Choose a different volume for the backup.')
        drives.add(uid)
        if any((s.path.is_relative_to(parent/title) or (parent/title).is_relative_to(s.path)
                or (s.uid==uid and 'dcim' in (part.lower() for part in s.path.parts))) for s in sources):
            raise ValueError('Choose a destination outside the camera card and source folders.')
        folders[parent] = shoot.identity(parent)
        space[parent] = 0

    def include(folder):
        if folder in folders: return
        include(folder.parent)
        if os.path.lexists(folder):
            identity = shoot.identity(folder)
            if not identity[1][1] or owned.get(volumes.key(folder))!=identity[1]:
                raise ValueError(f'Existing folder is outside this import history. Choose a new shoot name. {folder}')
            folders[folder] = identity
        else: folders[folder] = None

    copies,matches,notes,timeline = [],[],[],[]
    seen = set()
    exclusions = {x.src:x for x in request.exclusions}
    scanned = set()
    for root_source in sources:
        if root_source.path in scanned: continue
        scanned.add(root_source.path)
        progress(f'Reading {root_source.label}…')
        for paths,media in inventory(root_source,notes,cancel,branches):
            s = root_source
            if selected is not None:
                import video_events
                chosen = [p for p in media if p in selected]
                if not chosen: continue
                if any(p not in chosen and pipelines.TYPES[creative.MEDIA[p.suffix[1:].lower()]]=='Video' for p in media):
                    raise ValueError('Another video shares this name. Review the folder manually.')
                s = selected[chosen[0]][1]
                if any(selected[p][1]!=s for p in chosen):
                    raise ValueError('Multiple cameras share a companion group. Review separately.')
                for path in chosen:
                    if fs.existing_signature(path)!=selected.pop(path)[0]:
                        raise ValueError('Selected footage changed. Refresh incoming shoots.')
                if any(not video_events.available(p) for p in paths):
                    raise ValueError('File still in use. Wait for the import to finish.')
            excluded = next((p for p in paths if p in exclusions),None)
            if excluded:
                import media_identity
                choice = exclusions.pop(excluded)
                media_identity.recheck(choice,s,parents,paths,cancel)
                notes.append(f'Skipped by choice · {excluded} · '+', '.join(str(p) for p,_ in choice.witnesses))
                continue
            signatures = {p:fs.existing_signature(p) for p in paths}
            when = None
            anchor = next((p for p in media if p in drift_clips),None)
            detail = ''
            for main in ([anchor] if anchor else media):
                capture = media_metadata.extract(main,signatures[main][2])
                seconds = s.seconds
                if anchor:
                    stamp,seconds = drift_clips[anchor]
                    if capture.date!=stamp or pipelines.shooting_day(capture)=='Undated':
                        raise ValueError('Capture time changed. Refresh the drift calibration.')
                    detail = f' · drift {seconds:+.3f} s'
                if pipelines.shooting_day(capture)!='Undated':
                    when = datetime.fromisoformat(capture.date).replace(tzinfo=None)+timedelta(seconds=seconds)
                    break
            day = when.date().isoformat() if when else 'Undated'
            time = when.strftime('%H%M%S') if when else 'Undated'
            kind = pipelines.TYPES[creative.MEDIA[media[0].suffix[1:].lower()]]
            timeline.append(f'{day} {time} · {s.label} · {media[0].name}{detail}')
            if len(timeline)%100==0: progress(f'Reading capture times · {len(timeline):,} groups')
            for path,sig in signatures.items():
                if volumes.key(path)[0]!=s.uid or fs.stamp(path)!=sig:
                    raise ValueError(f'Changed during scan · {path}')
                name = path.name if len(paths)>1 else f'{s.label}_{time}_{path.name}'
                relative = Path(title)/layout.route(day,kind)/s.label/path.parent.relative_to(s.path)/name
                if str(relative).casefold() in seen or len(name)>255:
                    raise ValueError(f'Conflicting or long destination · {relative}')
                seen.add(str(relative).casefold())
                for parent in parents:
                    dst = parent/relative
                    include(dst.parent)
                    file = fs.ProjectFile(path,dst,sig,parent)
                    uid,rel = volumes.key(dst)
                    previous = verified[(*volumes.key(path),uid)]
                    if os.path.lexists(dst):
                        key = (json.dumps(sig),rel,json.dumps(fs.existing_signature(dst)))
                        if key not in previous:
                            raise ValueError(f'Changed or unrelated file. No overwrite. Choose a new shoot name. {dst}')
                        matches.append(file)
                    else:
                        project = Path(volumes.key(parent/title)[1])
                        if any(Path(old).is_relative_to(project) and old!=rel for _,old,_ in previous):
                            raise ValueError(f'Previously imported under another path. Check the label, template and clock correction. {path}')
                        copies.append(file)
                        space[parent] += sig[2]
    if selected: raise ValueError('Footage unavailable or inside a protected project. Review the source.')
    if exclusions: raise ValueError('Skipped media disappeared. Compare again.')
    for parent,total in space.items():
        if total:
            for extra in layout.extras: include(parent/title/extra)
            if shutil.disk_usage(parent).free<total+1024**3:
                raise ValueError(f'Keep 1 GiB free on {parent}')
    return Plan(request,tuple(folders.items()),tuple(copies),tuple(matches),tuple(notes),tuple(sorted(timeline)))


def execute(directory,plan,progress,*,cancel=None,on_batch=None,on_verified=None):
    with transfer_recovery.exclusive(directory):
        if not plan.copies or prepare(directory,plan.request,progress,cancel)!=plan:
            raise ValueError('Import changed. Preview the cards again.')
        with receipts.Receipt(directory,'CAMERA') as journal:
            if on_batch: on_batch(journal.batch)
            folders = dict(plan.folders)
            def check(folder):
                if shoot.identity(folder)!=folders[folder]:
                    raise ValueError('Destination changed. Check Recovery.')
            for folder,identity in plan.folders:
                duplicates.checkpoint(cancel)
                if identity is not None:
                    check(folder)
                    continue
                check(folder.parent)
                key = journal.plan('mkdir',folder)
                folder.mkdir()
                folders[folder] = shoot.identity(folder)
                journal.finish(key,folders[folder][1])
            for i,item in enumerate(plan.copies,1):
                duplicates.checkpoint(cancel)
                progress(f'Verifying copy {i:,} of {len(plan.copies):,} · {item.src.name}')
                check(item.parent)
                check(item.dst.parent)
                source = next(s for s in plan.request.sources if item.src.is_relative_to(s.path))
                if volumes.key(item.src)[0]!=source.uid or fs.transfer(item,False,journal,project=True)!='Verified copy':
                    raise ValueError('Card changed or destination conflict. Check Recovery.')
                if on_verified: on_verified(item)
    return f'Verified {len(plan.copies):,} new copies · {len(plan.matches):,} unchanged. Keep your cards until reviewed.'
