"""Destination-specific readiness and verified progress for the ingest desk."""
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import shutil

import camera_import as camera
import duplicates
import shoot_workflow as flow
import volumes
import workload_queue as jobs


@dataclass(frozen=True)
class Destination:
    path: Path
    free: int
    needed: int
    count: int
    existing: int

    def describe(self):
        return (f'{self.count:,} new · {self.existing:,} to recheck · '
                f'{duplicates.size_text(self.needed)} needed · '
                f'{duplicates.size_text(self.free-self.needed)} left after copies')


def readiness(plan):
    rows = []
    for parent in plan.ingest.request.parents:
        copies = [f for f in plan.ingest.copies if f.parent==parent]
        needed = sum(f.sig[2] for f in copies)
        free = shutil.disk_usage(parent).free
        if needed and free<needed+1024**3:
            raise ValueError(f'Keep 1 GiB free on {parent}')
        rows.append(Destination(parent,free,needed,len(copies),
                                sum(f.parent==parent for f in plan.ingest.matches)))
    return tuple(rows)


def prepare(directory,sources,name,layout,recipe,targets,progress,stop,exclusions=(),suggestion=None):
    primary,backup,cache = targets
    if not primary or not sources: raise ValueError('Choose a camera and a primary folder.')
    if backup and backup['uid']==primary['uid']:
        raise ValueError('Choose a separate volume for backup.')
    mounts = volumes.online()
    for source in sources:
        if source.uid not in mounts or not source.path.is_relative_to(mounts[source.uid]):
            raise ValueError('Camera disconnected or remounted. Select the source again.')
    parents = tuple(jobs.resolve(t) for t in (primary,backup) if t)
    request = camera.Request(sources,parents,name,layout,exclusions,suggestion)
    plan = flow.prepare(directory,request,recipe,jobs.resolve(cache) if cache and recipe.limit else None,
                        progress,stop)
    return plan,readiness(plan)


class Meter:
    def __init__(self,plan):
        self.total = sum(f.sig[2] for f in plan.ingest.copies)
        self.files = len(plan.ingest.copies)
        self.done = (0,0)

    def verified(self,item):
        n,size = self.done
        self.done = n+1,size+item.sig[2]


def recent(directory,limit=8):
    rows = []
    for path in directory.glob('workflow-*.json'):
        try:
            if path.is_symlink(): continue
            info = path.stat()
            if info.st_size<=65536: rows.append((info.st_mtime,path))
        except OSError:
            continue
    results = []
    for stamp,path in sorted(rows,reverse=True):
        try:
            data = json.loads(path.read_text(encoding='utf8'))
            values = [data['shoot'],data['recipe']['name'],data['state']]
            if not all(isinstance(v,str) for v in values): continue
            results.append((datetime.fromtimestamp(stamp).strftime('%b %d %H:%M'),*values,path.name))
            if len(results)>=limit: break
        except (KeyError,TypeError,ValueError,OSError,OverflowError,RecursionError):
            continue
    return results
