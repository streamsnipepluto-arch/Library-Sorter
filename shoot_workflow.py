"""Approved camera workflows. Saved presets contain choices, never executable plans."""
from dataclasses import dataclass,asdict
from pathlib import Path
import json
import uuid
import volumes

import camera_import as camera
import destinations
from duplicates import checkpoint,Cancelled
import edit_proxies
import scan_jobs
import sorter as fs
import transfer_recovery
import workload_queue as jobs

FILE = 'shoot-workflows.json'
VIDEO = {'.mov','.mp4','.m4v','.mkv','.webm','.avi','.mts','.m2ts','.mxf','.mpg','.mpeg'}


@dataclass(frozen=True)
class Recipe:
    name: str
    layout: str
    backup: bool
    limit: int

    def __post_init__(self):
        if (not all(isinstance(v,str) and 0<len(v)<=180 and v.isprintable() and v==v.strip()
                    for v in (self.name,self.layout)) or type(self.backup)!=bool or
                type(self.limit)!=int or self.limit not in (0,960,1280,1920)):
            raise ValueError('Check workflow name, template, backup and proxy size.')


PRESETS = (Recipe('Convention video','Convention',True,1280),
           Recipe('Shorts','Shorts',False,960),
           Recipe('Photography','Photography',True,0))


def load(directory):
    try:
        rows = json.loads((directory/FILE).read_text(encoding='utf8'))
        if not isinstance(rows,list): raise ValueError()
        recipes = PRESETS+tuple(Recipe(**row) for row in rows)
        if len({r.name.casefold() for r in recipes})!=len(recipes): raise ValueError()
        return recipes
    except FileNotFoundError:
        return PRESETS
    except (TypeError,ValueError) as exc:
        raise ValueError('Invalid shoot-workflows.json. Check the presets in Reports.') from exc


def change(directory,recipe,remove=False):
    with transfer_recovery.exclusive(directory):
        current = list(load(directory))
        if remove:
            if recipe in PRESETS or recipe not in current: raise ValueError('Cannot remove this workflow.')
            current.remove(recipe)
        else:
            if any(r.name.casefold()==recipe.name.casefold() for r in current):
                raise ValueError('Choose a different workflow name.')
            current.append(recipe)
        scan_jobs.write(directory,[asdict(r) for r in current[len(PRESETS):]],FILE)


@dataclass(frozen=True)
class Plan:
    recipe: Recipe
    ingest: camera.Plan
    cache: Path | None
    storage: dict | None
    videos: tuple

    def review(self):
        parts = [self.recipe.name+'   /   '+self.recipe.layout,
                 'Organize and verify camera copies. Recheck previously imported files against the card.']
        if self.cache:
            parts.append(f'ProRes Proxy · {len(self.videos)} primary clips · {self.recipe.limit} px · {self.cache/edit_proxies.FOLDER}')
            parts.append('Proxy sizes vary. A failed step leaves completed copies in place. Manage proxies in Media cache.')
        parts.extend(['',self.ingest.review()])
        if self.videos: parts.extend(['','Proxy sources',*map(str,self.videos)])
        return '\n'.join(parts)


def prepare(directory,request,recipe,cache,progress,cancel=None):
    if request.template.name!=recipe.layout: raise ValueError('Choose the workflow template again.')
    if recipe.backup and len(request.parents)!=2: raise ValueError('This workflow requires a separate backup volume.')
    plan = camera.prepare(directory,request,progress,cancel)
    files = plan.copies+plan.matches
    if not files and request.exclusions:
        raise ValueError('No eligible files remain after exclusions. Nothing will be copied. Review the scan notes.\n'+'\n'.join(plan.notes[:10]))
    if not files: raise ValueError('No eligible camera files. Check the selected folders.\n'+'\n'.join(plan.notes[:10]))
    videos = tuple(f.dst for f in files if f.parent==request.parents[0] and f.dst.suffix.lower() in VIDEO)
    if not recipe.limit or not videos: return Plan(recipe,plan,None,None,())
    if not cache: raise ValueError('Choose proxy storage.')
    destinations.check_folder(cache,fs)
    target = cache/edit_proxies.FOLDER
    for root in [s.path for s in request.sources]+[p/request.template.folder(request.name) for p in request.parents]:
        if target.is_relative_to(root) or root.is_relative_to(target):
            raise ValueError('Place proxy storage outside camera sources and imported shoots.')
    if any(volumes.key(cache)[0]==s.uid and 'dcim' in (p.lower() for p in s.path.parts)
           for s in request.sources):
        raise ValueError('Choose proxy storage off the camera card.')
    return Plan(recipe,plan,cache,jobs.folder(cache),videos)


def recheck(directory,matches,progress,cancel):
    if not matches: return
    hashes = {}
    camera.history(directory,hashes)
    for i,item in enumerate(matches,1):
        checkpoint(cancel)
        progress(f'Rechecking existing copy {i}/{len(matches)} · {item.dst.name}')
        before = fs.existing_signature(item.dst)
        expected = hashes.get(volumes.key(item.dst))
        if (fs.existing_signature(item.src)!=item.sig or
                fs.digest(item.src,cancel).hex()!=expected or fs.digest(item.dst,cancel).hex()!=expected or
                fs.existing_signature(item.src)!=item.sig or fs.existing_signature(item.dst)!=before):
            raise ValueError('Existing copy no longer matches the source. Inspect '+str(item.dst))


def run(directory,plan,progress,cancel,*,on_verified=None):
    report = 'workflow-'+uuid.uuid4().hex+'.json'
    record = dict(recipe=asdict(plan.recipe),shoot=plan.ingest.request.name,
                  destinations=list(map(str,plan.ingest.request.parents)),proxy_root=str(plan.cache or ''),
                  copies=len(plan.ingest.copies),matches=len(plan.ingest.matches),clips=len(plan.videos))
    def save(state,**fields):
        record.update(state=state,**fields)
        scan_jobs.write(directory,record,report)
    save('Checking')
    try:
        checkpoint(cancel)
        if prepare(directory,plan.ingest.request,plan.recipe,plan.cache,progress,cancel)!=plan:
            raise ValueError('Workflow changed. Review the shoot again.')
        recheck(directory,plan.ingest.matches,progress,cancel)
        checkpoint(cancel)
        if plan.ingest.copies:
            camera.execute(directory,plan.ingest,progress,cancel=cancel,
                           on_verified=on_verified,on_batch=lambda batch:save('Importing',camera_batch=batch))
        save('Copies verified')
        checkpoint(cancel)
        complete = camera.prepare(directory,plan.ingest.request,progress,cancel)
        expected = {f.dst:f for f in plan.ingest.copies+plan.ingest.matches}
        if complete.copies or {f.dst:f for f in complete.matches}!=expected:
            raise ValueError('Import changed. Review the shoot before continuing.')
        reused = 0
        if plan.videos:
            save('Generating proxies')
            items = [edit_proxies.location(p) for p in plan.videos]
            data = dict(folder=plan.storage,items=items,limit=plan.recipe.limit)
            reused = jobs.proxy_batch(directory,data,progress,cancel,lambda clip:save('Generating proxies',last_clip=clip))
        checkpoint(cancel)
        save('Complete',proxies_reused=reused)
        return (f"{plan.recipe.name} · {record['copies']} new copies · {record['matches']} rechecked · "
                f"{len(plan.videos)} proxies ready ({reused} reused)\nReport · {report}")
    except Cancelled:
        save('Stopped')
        raise
    except Exception as exc:
        save('Failed',error=str(exc))
        raise
