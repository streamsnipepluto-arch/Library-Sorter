"""Read-only session suggestions from the current preview's embedded metadata."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
import re

import creative
import duplicates
import pipelines


def device(row):
    media = row.media
    if media and media.camera:
        if re.search(r'\biphone(?=\b|\d)',media.model,re.I):
            return media.camera, 'iPhone model tag'
        return media.camera, 'Embedded model' if media.model else 'Manufacturer only'
    if row.src.stem.upper().startswith('DJI_'):
        return 'Possible DJI', 'Filename only'
    return 'Unknown device', 'No device tags'


def scope(row):
    if row.event: return row.event
    top = row.origin or row.src.parent
    if not row.src.is_relative_to(top): return row.src.parent
    if row.pipeline==pipelines.PHONE: return top
    return pipelines.event_root(row.src,top,pipelines.INBOX) or top


def title(folder):
    tokens = re.findall(r'[^\W\d_]+',folder.name.casefold())
    generic = pipelines.GENERIC | {'downloads','desktop','pictures','photos','videos','input',
                                    'inbox','images','camera','media','canon','dji','iphone'}
    return folder.name if any(t not in generic for t in tokens) else ''


@dataclass(frozen=True)
class Session:
    folder: Path
    items: tuple
    start: datetime | None
    end: datetime | None

    @property
    def suggested(self):
        name = title(self.folder)
        if not self.start: return name or 'Unnamed import'
        if not name:
            models = {device(r)[1] for r in self.items if r.media and r.media.model}
            name = 'iPhone' if models=={'iPhone model tag'} else 'Shoot'
        return f'{name} · {self.start:%Y-%m-%d %H-%M}'

    @property
    def clock(self):
        if not self.start: return 'Check dates'
        offset = self.start.isoformat()[-6:] if self.start.tzinfo else 'Local'
        return f'{self.start:%H:%M}–{self.end:%H:%M}  {offset}'

    @property
    def devices(self):
        return Counter(device(r)[0] for r in self.items)

    @property
    def size(self):
        return sum(r.sig[2] for r in self.items)


def build(rows,gap=90,cancel=None):
    if gap not in (30,90,180): raise ValueError('Unsupported session gap')
    groups = defaultdict(list)
    lookup = {(r.volume,r.src):r for r in rows}
    seen = set()
    for row in rows:
        duplicates.checkpoint(cancel)
        key = row.volume,row.src
        if key in seen or creative.MEDIA.get(row.src.suffix[1:].lower()) not in pipelines.TYPES:
            continue
        items = (row,)
        other = lookup.get((row.volume,row.partner)) if row.partner else None
        if other and other.partner==row.src:
            items = (other,row) if row.src.suffix.lower()=='.mov' else (row,other)
            seen.add((other.volume,other.src))
        main = items[0]
        stamp = None
        if (pipelines.shooting_day(main.media)!='Undated'
                and not any(r.media and r.media.status in ('Invalid','Conflict','Unavailable') for r in items)
                and not (row.partner and (len(items)!=2 or any(r.hold for r in items)))):
            stamp = datetime.fromisoformat(main.media.date)
        # Preserve recorded days and never compare unrelated clock offsets.
        groups[row.volume,scope(main),stamp.date() if stamp else None,
               stamp.utcoffset() if stamp else None].append((stamp,items))
    result = []
    for (_,folder,day,_),entries in groups.items():
        duplicates.checkpoint(cancel)
        entries.sort(key=lambda e:(e[0] or datetime.min,str(e[1][0].src).casefold()))
        current = []
        start = end = None
        for stamp,items in entries:
            if day and end and stamp-end>timedelta(minutes=gap):
                result.append(Session(folder,tuple(current),start,end))
                current = []
            if not current: start = stamp
            current.extend(items)
            end = stamp
        result.append(Session(folder,tuple(current),start,end))
    return sorted(result,key=lambda s:(s.start is None,s.start.isoformat() if s.start else '',str(s.folder)))
