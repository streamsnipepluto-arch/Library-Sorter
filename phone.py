"""Monthly routing for local phone exports. Never edit or transcode media."""
from collections import defaultdict
from datetime import date, datetime
import re

import creative

MODE='Phone'
ROOT='05_Media/10_Original Imports/Phone'
STILLS={'.heic','.heif','.jpg','.jpeg'}
SCREEN=re.compile(r'^screen[ _-]?shot(?:s)?(?:[ _-]|$)',re.I)


def inspect(entries):
    """Only relax companion detection for unambiguous still/MOV candidates.
    Keep edits and their originals out of the scan. All other project markers
    still go through the normal boundary checks.
    """
    groups=defaultdict(list)
    edits=set()
    for path in entries:
        ext=path.suffix.lower()
        stem=path.stem.casefold()
        if ext=='.aae':
            edits.update((stem,re.sub(r'^img_e(?=\d)','img_',stem)))
        elif ext[1:] in creative.MEDIA:
            groups[stem].append(path)
    hidden=set()
    partners={}
    for stem,paths in groups.items():
        if stem in edits or re.sub(r'^img_e(?=\d)','img_',stem) in edits:
            hidden.update(paths)
        elif len(paths)==2:
            a,b=paths
            if a.suffix.lower()=='.mov':
                a,b=b,a
            if a.suffix.lower() in STILLS and b.suffix.lower()=='.mov':
                partners[a]=b
                partners[b]=a
    remaining=[p for p in entries if p not in hidden and p.suffix.lower()!='.aae'
               and p.name.casefold()!='dcim' and not (p in partners and p.suffix.lower()=='.mov')]
    return remaining,partners,hidden


def category(src):
    kind=creative.MEDIA.get(src.suffix.lower()[1:])
    if kind=='05_Media/01_Photography':
        if SCREEN.match(src.stem) or src.parent.name.casefold() in ('screenshots','screen shots'):
            return 'Screenshots'
        return 'Photos'
    if kind=='05_Media/02_Videography':
        return 'Videos'
    return ''


def month(src,media):
    from pipelines import shooting_day
    day=shooting_day(media)
    if day!='Undated':
        return day[:7]
    if category(src)=='Screenshots' and (not media or media.status in ('Missing','Unsupported')):
        match=re.match(r'^screen[ _-]?shot[ _-]+(\d{4})[-_]?([01]\d)[-_]?([0-3]\d)(?!\d)',src.stem,re.I)
        if match:
            try:
                return date(*map(int,match.groups())).isoformat()[:7]
            except ValueError:
                pass
    return 'Undated'


def folder(row):
    kind='Live Photos' if row.partner else category(row.src)
    if not kind:
        return ''
    value=month(row.partner,row.still) if row.partner and row.src.suffix.lower()=='.mov' else month(row.src,row.media)
    period=value.replace('-','/')
    return f'{ROOT}/{period}/{kind}'


def valid(row):
    return (row.pipeline==MODE and not row.naming and not row.event and not row.rule_match
            and bool(row.folder) and row.folder==folder(row))


def connect(rows,hold):
    lookup={r.src:r for r in rows}
    for row in rows:
        if row.pipeline!=MODE:
            continue
        if row.partner:
            other=lookup.get(row.partner)
            if (not other or other.partner!=row.src or other.pipeline!=MODE or
                    row.rule_match or other.rule_match or not row.folder or not other.folder):
                hold(row,'Review','Possible Live Photo · missing, excluded or custom-routed companion')
                continue
            photo,video=(other,row) if row.src.suffix.lower()=='.mov' else (row,other)
            row.still=photo.media
            row.partner_sig=other.sig
            if month(photo.src,photo.media)=='Undated' or (video.media and video.media.status in ('Invalid','Conflict','Unavailable')):
                hold(row,'Review','Possible Live Photo · check capture metadata')
                continue
            if month(video.src,video.media)!='Undated':
                a,b=(datetime.fromisoformat(r.media.date) for r in (photo,video))
                if (a.tzinfo is None)!=(b.tzinfo is None):
                    a,b=a.replace(tzinfo=None),b.replace(tzinfo=None)
                if abs((a-b).total_seconds())>10:
                    hold(row,'Review','Possible Live Photo · timestamps differ by more than 10 seconds')
                    continue
        elif row.rule_match or not row.folder:
            continue
        row.folder=folder(row)
        row.reason=('Possible Live Photo · copy together' if row.partner else category(row.src) or 'Review non-phone file')
        if '/Undated/' in row.folder:
            row.reason+=' · check manually to file without a date'
        elif row.folder and not row.partner and (not row.media or row.media.status not in ('Capture','Local time')):
            row.reason+=' · date from screenshot name'


def protect_pairs(rows,hold):
    selected={r.src for r in rows if r.checked}
    for r in rows:
        if r.partner and not r.hold and r.partner not in selected:
            hold(r,'Review','Live Photo companion unavailable, duplicate or in conflict')


def summary(rows):
    items=[r for r in rows if r.pipeline==MODE and r.checked and valid(r)]
    if not items:
        return ''
    months={r.folder[len(ROOT)+1:][:7] for r in items if '/Undated/' not in r.folder}
    pairs=sum(bool(r.partner) for r in items)//2
    screens=sum(r.folder.endswith('/Screenshots') for r in items)
    return f'Phone · {len(items)} files · {len(months)} months · {pairs} possible Live Photos · {screens} screenshots'
